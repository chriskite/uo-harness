"""Closed-loop ship helm controller (docs/FISHING_LOOP.md §7).

Translates world waypoints into Outlands ship `[`-steering commands (`[Forward`, `[ForwardLeft`,
`[ForwardRight`, `[Left`, `[Right`, `[Backward`, `[BackwardLeft`, `[BackwardRight`,
`[TurnLeft`, `[TurnRight`, `[Stop`) using live `S2C 0xF6` feedback (`world.boats[own_ship]`).

Key invariants:
- Forward speed (~6.23 tiles/s on Prom Night) is ~2x strafe/reverse speed (~3.05 tiles/s), so
  long legs (>= TURN_LEG_TILES) turn the bow when shore clearance allows (>= TURN_CLEARANCE_TILES).
- Never spams identical steering commands while the ship is already moving in the desired direction.
- Detects blocked/stalled motion (> STALL_S with no position change), stops cleanly, records a
  temporary ocean Hazard ahead of the hull, backs off, and signals the caller to replan.
- With the hull's room given (`hull.HullRoom`), never sends a move or a turn the water has no room
  for: a way shut ahead is slid past at 45 degrees, or counts as a stall at once.
- In water too tight for that, threads the hull through: a path of single tiles and turns
  (`HullRoom.thread`) followed until it is clear.
- Remembers each direction the water refused while the hull lies where it was refused, and tries
  another: a hull between a ship and the shore has a way out that is neither ahead nor abeam.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

import actions
from hull import HullRoom
from ocean_nav import DIR_DELTAS, Hazard, ocean_cheb, ocean_dir, ocean_dist, ocean_offset

TURN_LEG_TILES = 18.0             # prefer turning bow toward waypoint on legs at least this long
TURN_CLEARANCE_TILES = 12         # minimum shore clearance (tiles) before rotating a 5x12 hull
TURN_WAIT_S = 1.1                 # wait after [TurnLeft/[TurnRight for facing update before [Forward
STALL_S = 1.6                     # seconds commanded moving with 0 tile progress -> blocked/stalled
BLOCK_TTL_S = 60.0                # how long a temporary stall obstacle stays in nav hazards
CMD_REPEAT_S = 8.0                # re-assert active move command if server stopped silently after this long
STOP_CONFIRM_S = 0.6              # stationary time confirming [Stop took effect
BACKOFF_REFUSED_S = 0.8           # a backoff with no tile gained this long after its command is refused too
                                  # (the first step comes 0.23 s after a command, a strafe tile each 0.33 s)
SLIDE_ROOM = 3                    # a 45-degree slide past what is ahead needs this many tiles of room
THREAD_AHEAD = (22.0, 32.0, 42.0, 12.0)   # how far along the route a thread aims, the first that can be reached
THREAD_OFF = 2                    # tiles off its thread at which the hull plans a new one
THREAD_RETRY_S = 2.0              # no thread found: not looked for again this soon (a failed search takes ~60 ms)
REFUSED_TTL_S = 15.0              # a refused direction is tried again after this long: what blocked it may have sailed

# Relative direction offset ((desired_dir - facing) % 8) -> Outlands steering command
_REL_CMD = {
    0: "[Forward",
    1: "[ForwardRight",
    2: "[Right",
    3: "[BackwardRight",
    4: "[Backward",
    5: "[BackwardLeft",
    6: "[Left",
    7: "[ForwardLeft",
}

_MOVE_CMDS = frozenset(_REL_CMD.values())
_CMD_TO_REL = {v: k for k, v in _REL_CMD.items()}
_IMPACT_PHRASES = (
    "you impact",
    "run aground",
    "ar, we've stopped",
    "cannot move",
    "something is blocking",
)


def relative_command(
    facing: int,
    desired_dir: int,
    *,
    leg_tiles: float = 0.0,
    can_turn: bool = True,
) -> str:
    """Choose the best Outlands steering command to move in `desired_dir` (0..7)
    from hull `facing` (0=N, 2=E, 4=S, 6=W)."""
    f = facing & 6
    rel = (desired_dir - f) & 7
    if can_turn and leg_tiles >= TURN_LEG_TILES and rel in (2, 3, 4, 5, 6):
        # Turn the shorter way toward desired_dir (4 = 180 deg -> arbitrary TurnRight)
        return "[TurnRight" if rel in (2, 3, 4) else "[TurnLeft"
    return _REL_CMD[rel]


def boat_speed_tps(boat: dict | None) -> float:
    """Approximate ship speed in tiles/second from `world.boats[s].speed` (centiseconds/tile)."""
    if not boat:
        return 0.0
    sp = boat.get("speed")
    if not sp or sp <= 0:
        return 0.0
    return 100.0 / float(sp)


@dataclass
class HelmAction:
    """Outcome of one `BoatHelm.step()` tick."""
    command: str | None = None    # Outlands `[`-command to send, or None if no change needed
    arrived: bool = False         # True once stopped within arrival_r of waypoint
    stalled: bool = False         # True when a stall was just detected (caller should replan A*)
    waiting_turn: bool = False    # True while waiting for a turn packet to confirm


class BoatHelm:
    """Stateful closed-loop ship helm driven by `world.boats[own_ship]` snapshots."""

    def __init__(self, *, stall_s: float = STALL_S, block_ttl_s: float = BLOCK_TTL_S):
        self.stall_s = stall_s
        self.block_ttl_s = block_ttl_s
        self.active_cmd: str | None = None
        self.cmd_t: float = 0.0
        self.last_pos: tuple[int, int] | None = None
        self.last_facing: int | None = None
        self.last_move_t: float = 0.0
        self.turn_sent_t: float | None = None
        self.turn_from_facing: int | None = None
        self.backoff_until: float = 0.0
        self.backoff_cmd: str | None = None
        self.backoff_s: float = 0.0
        self.stall_count: int = 0
        self.last_stall_pos: tuple[int, int] | None = None
        self.last_stall_t: float = 0.0
        self._impact_pending: bool = False
        # World directions (0..7) refused with the hull where it lies now -> when to believe it no more
        self._refused: dict[int, float] = {}
        self._hull: HullRoom | None = None       # the room round the hull, this step's
        self._thread: list[tuple[int, int, int]] = []    # (x, y, facing) after each step of the way through
        self._thread_none_t: float = -math.inf   # when no thread was found last
        # Temporary blocked obstacles: [(expires_t, Hazard), ...]
        self._blocked: list[tuple[float, Hazard]] = []

    def reset(self):
        """Start a new leg: no command in flight, no backoff, and a fresh stall count (callers
        reset after abandoning a leg at the stall limit, and the next leg gets its own budget).
        What the helm learned about the water stays: the hull's last position, the directions
        refused there and the temporary blocked obstacles, which the next route must still avoid."""
        self.active_cmd = None
        self.cmd_t = 0.0
        self.turn_sent_t = None
        self.turn_from_facing = None
        self.backoff_until = 0.0
        self.backoff_cmd = None
        self.stall_count = 0
        self.last_stall_pos = None
        self.last_stall_t = 0.0
        self._impact_pending = False
        self._thread = []

    def observe(self, events: list[dict], pos: tuple[int, int] | None, facing: int, now: float | None = None) -> bool:
        """Watch server messages for immediate collision / aground feedback ('You impact...',
        'Ar, we've stopped', etc.) so the helm reacts on the same tick instead of waiting STALL_S."""
        t = time.monotonic() if now is None else now
        hit = False
        for ev in events:
            if ev.get("ev") != "speech_heard":
                continue
            txt = (ev.get("text") or "").lower()
            if any(p in txt for p in _IMPACT_PHRASES):
                hit = True
                break
        if hit and pos is not None and self.active_cmd in _MOVE_CMDS:
            rel = _CMD_TO_REL.get(self.active_cmd, 0)
            move_dir = ((facing & 6) + rel) & 7
            dx, dy = DIR_DELTAS[move_dir]
            hx, hy = pos[0] + dx * 5, pos[1] + dy * 5
            self._blocked.append((t + self.block_ttl_s, Hazard(hx, hy, radius=7.5, weight=150.0, hard=True, kind="blocked")))
            self._impact_pending = True
        return hit

    def blocked_hazards(self, now: float | None = None) -> list[Hazard]:
        t = time.monotonic() if now is None else now
        self._blocked = [(exp, hz) for exp, hz in self._blocked if exp > t]
        return [hz for _, hz in self._blocked]

    def _refuse(self, cmd: str, facing: int, now: float):
        if cmd in _MOVE_CMDS:
            self._refused[((facing & 6) + _CMD_TO_REL[cmd]) & 7] = now + REFUSED_TTL_S

    def _is_refused(self, cmd: str, facing: int, now: float) -> bool:
        if cmd not in _MOVE_CMDS:
            return False
        d = ((facing & 6) + _CMD_TO_REL[cmd]) & 7
        return self._refused.get(d, now) > now or (self._hull is not None and self._hull.room(facing, d, 1) == 0)

    def _turn_ok(self, cmd: str, facing: int) -> bool:
        to = (facing + (2 if cmd == "[TurnRight" else -2)) & 6
        drift = ((facing & 6) + _CMD_TO_REL[self.active_cmd]) & 7 if self.active_cmd in _MOVE_CMDS else None
        return self._hull.can_turn(facing, to, drift)

    def _plan_thread(self, pos: tuple[int, int], facing: int, legs, now: float) -> bool:
        """A way through to a point on the route ahead (`legs`: its waypoints from here on)."""
        self._thread = []
        if self._hull is None or not legs or now - self._thread_none_t < THREAD_RETRY_S:
            return False
        tried = set()
        for ahead in THREAD_AHEAD:
            a, left, goal = (float(pos[0]), float(pos[1])), ahead, None
            for b in legs:
                dx, dy = ocean_offset(a, b)
                n = math.hypot(dx, dy)
                if n >= left:
                    goal = (a[0] + dx * left / n, a[1] + dy * left / n)
                    break
                left -= n
                a = (float(b[0]), float(b[1]))
            goal = goal or a
            key = (round(goal[0]), round(goal[1]))
            if key in tried:
                continue
            tried.add(key)
            path = self._hull.thread(facing, goal)
            if path:
                self._thread = path
                return True
        self._thread_none_t = now
        return False

    def _follow_thread(self, pos: tuple[int, int], facing: int, legs, now: float) -> HelmAction | None:
        """The next command along the thread; None when it is done or lost (the caller steers by the waypoint)."""
        f = facing & 6
        here = None
        for i in range(len(self._thread) - 1, -1, -1):
            x, y, pf = self._thread[i]
            if pf == f and ocean_offset(pos, (x, y)) == (0, 0):      # (x 31 and 4699 are one place, and so are y 31 and 6112)
                here = i
                break
        if here is not None:
            self._thread = self._thread[here + 1:]
        elif self._thread:
            x, y, _ = self._thread[0]
            if ocean_cheb(pos, (x, y)) > THREAD_OFF and not self._plan_thread(pos, facing, legs, now):
                return None
        if not self._thread:
            return None
        x, y, pf = self._thread[0]
        if ocean_offset(pos, (x, y)) != (0, 0):
            d = ocean_dir(pos, (x, y))
            if self._refused.get(d, now) > now or self._hull.room(f, d, 1) == 0:
                # a ship has come into the way, or the water is not what we took it for
                if not self._plan_thread(pos, facing, legs, now):
                    return None
                return self._follow_thread(pos, facing, legs, now) if self._thread[0][:2] != (x, y) else None
            cmd = _REL_CMD[(d - f) & 7]
        elif pf != f:
            if self.active_cmd in _MOVE_CMDS:
                return HelmAction(command=self._issue("[Stop", now))      # a ship under way turns into the next berth
            cmd = "[TurnRight" if (pf - f) % 8 == 2 else "[TurnLeft"
        else:
            self._thread = self._thread[1:]
            return self._follow_thread(pos, facing, legs, now)
        return HelmAction(command=self._issue(cmd, now)) if cmd != self.active_cmd else HelmAction()

    def _way_out(self, facing: int, now: float, side_clearances: tuple[int, int] | None, first: str | None = None) -> str | None:
        """The move to pull clear with: `first` unless it is refused here, else the direction with room and farthest
        from every refused one, on the side with more open water. None when all eight are refused."""
        if first is not None and not self._is_refused(first, facing, now):
            return first
        bad = [d for d in range(8) if self._is_refused(_REL_CMD[(d - (facing & 6)) & 7], facing, now)]
        left, right = side_clearances or (0, 0)

        def merit(cmd: str) -> tuple[int, int, int]:
            rel = _CMD_TO_REL[cmd]
            d = ((facing & 6) + rel) & 7
            room = right if rel in (1, 2, 3) else left if rel in (5, 6, 7) else max(left, right)
            run = self._hull.room(facing, d, 4) if self._hull is not None else 0
            return run, min((min((d - b) % 8, (b - d) % 8) for b in bad), default=4), room
        free = [c for c in _REL_CMD.values() if not self._is_refused(c, facing, now)]
        return max(free, key=merit, default=None)

    def _issue(self, cmd: str, now: float) -> str:
        self.active_cmd = cmd
        self.cmd_t = now
        if cmd in ("[TurnLeft", "[TurnRight"):
            self.turn_sent_t = now
            self.turn_from_facing = self.last_facing
        elif cmd == "[Stop":
            self.turn_sent_t = None
        return cmd

    def _note_boat(self, pos: tuple[int, int], facing: int, now: float):
        if pos != self.last_pos or facing != self.last_facing:
            self._refused.clear()
        if self.last_pos is None or pos != self.last_pos:
            self.last_pos = pos
            self.last_move_t = now
            if self.stall_count > 0 and now >= self.backoff_until:
                far_enough = self.last_stall_pos is None or ocean_dist(pos, self.last_stall_pos) >= 8.0
                if far_enough or (now - self.last_stall_t) >= 8.0:
                    self.stall_count = 0
                    self.last_stall_pos = None
        if self.turn_sent_t is not None and self.turn_from_facing is not None and facing != self.turn_from_facing:
            # Server confirmed the turn via 0xF3 / 0xF6
            self.turn_sent_t = None
            self.active_cmd = None
        self.last_facing = facing

    def stop(self, now: float | None = None) -> str | None:
        t = time.monotonic() if now is None else now
        if self.active_cmd == "[Stop":
            return None
        return self._issue("[Stop", t)

    def is_stationary(self, now: float | None = None, hold_s: float = STOP_CONFIRM_S) -> bool:
        t = time.monotonic() if now is None else now
        return self.active_cmd in (None, "[Stop") and (t - self.last_move_t) >= hold_s

    def step(
        self,
        pos: tuple[int, int],
        facing: int,
        waypoint: tuple[float, float],
        *,
        arrival_r: float = 4.0,
        speed_tps: float = 0.0,
        shore_clearance_tiles: int = 16,
        side_clearances: tuple[int, int] | None = None,
        is_final: bool = True,
        allow_wrap: bool = True,
        hull: HullRoom | None = None,
        legs: list[tuple[int, int]] | None = None,
        now: float | None = None,
    ) -> HelmAction:
        """Decide the next helm action for moving from `(pos, facing)` toward `waypoint`. `hull`: the room round
        the ship where it lies now; without it the clearances alone say whether to turn. `legs`: the route's
        waypoints from `waypoint` on, for a way through tight water."""
        t = time.monotonic() if now is None else now
        self._hull = hull
        self._note_boat(pos, facing, t)

        # 1. Active backoff / lateral unstick recovery after a stall or collision
        if self.backoff_cmd and self.active_cmd == self.backoff_cmd and self.last_move_t <= self.cmd_t \
                and t - self.cmd_t >= BACKOFF_REFUSED_S:
            # the way out is refused as well: the next one
            self._refuse(self.backoff_cmd, facing, t)
            self.backoff_cmd = self._way_out(facing, t, side_clearances)
            if self.backoff_cmd is None:
                self._refused.clear()
                return HelmAction(command=self._issue("[Stop", t))
            self.backoff_until = t + self.backoff_s
            return HelmAction(command=self._issue(self.backoff_cmd, t))
        if t < self.backoff_until and self.backoff_cmd:
            if self.active_cmd != self.backoff_cmd:
                self.backoff_until = t + self.backoff_s
                return HelmAction(command=self._issue(self.backoff_cmd, t))
            return HelmAction()
        if self.backoff_cmd and t >= self.backoff_until:
            self.backoff_cmd = None
            return HelmAction(command=self._issue("[Stop", t))

        # 2. Arrival check: ONLY brake with [Stop on the final destination (`is_final=True`),
        #    never stop-start on intermediate route waypoints!
        dist = ocean_dist(pos, waypoint, allow_wrap=allow_wrap)
        if is_final:
            brake_margin = 2.0 if (self.active_cmd == "[Forward" and speed_tps >= 4.5) else 0.0
            if dist <= arrival_r + brake_margin:
                if self.active_cmd not in (None, "[Stop"):
                    return HelmAction(command=self._issue("[Stop", t), arrived=False)
                return HelmAction(arrived=(dist <= arrival_r + 1.0))

        # 3. Wait briefly for an in-flight turn to confirm
        turn_refused = False
        if self.turn_sent_t is not None:
            if (t - self.turn_sent_t) < TURN_WAIT_S:
                return HelmAction(waiting_turn=True)
            # Turn timed out (probably blocked by shoreline/obstacle while rotating): that is a
            # stall. Counting it stops the bow turning here (step 5 strafes instead, until the
            # ship has moved clear) and lets a hull that can neither turn nor move reach the
            # caller's stall limit; re-sending the turn would repeat it forever, uncounted.
            self.turn_sent_t = None
            self.active_cmd = None
            self.stall_count += 1
            self.last_stall_pos = pos
            self.last_stall_t = t
            turn_refused = True

        # 4. Where to: along the thread while in tight water, else the command toward the waypoint, a 45-degree
        #    slide when it is shut, a thread when that is shut too
        stuck = (self.active_cmd in _MOVE_CMDS and (t - self.cmd_t) >= self.stall_s
                 and (t - self.last_move_t) >= self.stall_s)
        if self._thread and hull is not None and not self._impact_pending and not stuck and not turn_refused:
            act = self._follow_thread(pos, facing, legs, t)
            if act is not None:
                return act
        self._thread = []
        desired_dir = ocean_dir(pos, waypoint, allow_wrap=allow_wrap)
        can_turn = (hull is not None or shore_clearance_tiles >= TURN_CLEARANCE_TILES) and self.stall_count == 0
        want = relative_command(facing, desired_dir, leg_tiles=dist, can_turn=can_turn)
        if hull is not None and want not in _MOVE_CMDS and not self._turn_ok(want, facing):
            # (dead astern either way round will do)
            other = "[TurnLeft" if want == "[TurnRight" else "[TurnRight"
            astern = ((desired_dir - (facing & 6)) & 7) == 4
            want = (other if astern and self._turn_ok(other, facing)
                    else relative_command(facing, desired_dir, leg_tiles=dist, can_turn=False))
        shut = False
        if hull is not None and self._is_refused(want, facing, t):
            slides = [(hull.room(facing, d), d) for d in ((desired_dir + 1) & 7, (desired_dir - 1) & 7)]
            run, d = max(slides)
            if run >= SLIDE_ROOM and self._refused.get(d, t) <= t:
                want = _REL_CMD[(d - (facing & 6)) & 7]
            elif not stuck and not self._impact_pending and self._plan_thread(pos, facing, legs, t):
                act = self._follow_thread(pos, facing, legs, t)
                if act is not None:
                    return act
                shut = True
            else:
                shut = True
            if shut:
                self.active_cmd = want

        # 5. Detect immediate impact or stall while commanded to move
        if self._impact_pending or stuck or shut:
            was_impact = self._impact_pending
            self._impact_pending = False
            self.stall_count += 1
            self.last_stall_pos = pos
            self.last_stall_t = t
            if not was_impact:
                rel = _CMD_TO_REL.get(self.active_cmd or "[Forward", 0)
                move_dir = ((facing & 6) + rel) & 7
                dx, dy = DIR_DELTAS[move_dir]
                hx, hy = pos[0] + dx * 5, pos[1] + dy * 5
                self._blocked.append((t + self.block_ttl_s, Hazard(hx, hy, radius=7.5, weight=150.0, hard=True, kind="blocked")))
            self._refuse(self.active_cmd or "[Forward", facing, t)
            # First bump: pull clear opposite to the blocked move; repeated bumps: strafe laterally
            # toward whichever perpendicular side has more open water so we slide around Fishing Spots/boats,
            # a little farther each time. A way refused here already is not tried again.
            if self.stall_count >= 2:
                if side_clearances is not None and side_clearances[0] != side_clearances[1]:
                    first = "[Left" if side_clearances[0] > side_clearances[1] else "[Right"
                else:
                    first = "[Left" if (self.stall_count % 2 == 0) else "[Right"
                self.backoff_s = min(1.4 + 0.6 * (self.stall_count - 2), 4.0)
            else:
                first = "[Backward" if self.active_cmd in ("[Forward", "[ForwardLeft", "[ForwardRight") else "[Forward"
                self.backoff_s = 1.1
            self.backoff_cmd = self._way_out(facing, t, side_clearances, first)
            self.backoff_until = t + self.backoff_s
            self.last_move_t = t
            return HelmAction(command=self._issue("[Stop", t), stalled=True)

        # 6. Steer
        if self._is_refused(want, facing, t):
            want = self._way_out(facing, t, side_clearances) or want

        if want != self.active_cmd:
            return HelmAction(command=self._issue(want, t), stalled=turn_refused)
        if want in _MOVE_CMDS and (t - self.cmd_t) >= CMD_REPEAT_S and (t - self.last_move_t) >= 1.0:
            return HelmAction(command=self._issue(want, t))
        return HelmAction()


def send_cmd(io, cmd: str) -> None:
    """Send a stock Outlands ship steering command via C2S 0x03 ASCII speech (matches Razor hotkeys)."""
    io.send(actions.say_ascii(cmd))
