"""Closed-loop ship helm controller (docs/FISHING_LOOP.md §3.2).

Translates world waypoints into Outlands ship `[`-steering commands (`[Forward`, `[ForwardLeft`,
`[ForwardRight`, `[Left`, `[Right`, `[Backward`, `[BackwardLeft`, `[BackwardRight`,
`[TurnLeft`, `[TurnRight`, `[Stop`) using live `S2C 0xF6` feedback (`world.boats[own_ship]`).

Key invariants:
- Forward speed (~6.23 tiles/s on Prom Night) is ~2x strafe/reverse speed (~3.05 tiles/s), so
  long legs (>= TURN_LEG_TILES) turn the bow when shore clearance allows (>= TURN_CLEARANCE_TILES).
- Never spams identical steering commands while the ship is already moving in the desired direction.
- Detects blocked/stalled motion (> STALL_S with no position change), stops cleanly, records a
  temporary ocean Hazard ahead of the hull, backs off, and signals the caller to replan.
"""
from __future__ import annotations

import math
import time
from dataclasses import dataclass

import actions
from ocean_nav import DIR_DELTAS, Hazard, ocean_dir, ocean_dist

TURN_LEG_TILES = 18.0             # prefer turning bow toward waypoint on legs at least this long
TURN_CLEARANCE_TILES = 12         # minimum shore clearance (tiles) before rotating a 5x12 hull
TURN_WAIT_S = 1.1                 # wait after [TurnLeft/[TurnRight for facing update before [Forward
STALL_S = 1.6                     # seconds commanded moving with 0 tile progress -> blocked/stalled
BLOCK_TTL_S = 60.0                # how long a temporary stall obstacle stays in nav hazards
CMD_REPEAT_S = 8.0                # re-assert active move command if server stopped silently after this long
STOP_CONFIRM_S = 0.6              # stationary time confirming [Stop took effect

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
        self.stall_count: int = 0
        self.last_stall_pos: tuple[int, int] | None = None
        self.last_stall_t: float = 0.0
        self._impact_pending: bool = False
        # Temporary blocked obstacles: [(expires_t, Hazard), ...]
        self._blocked: list[tuple[float, Hazard]] = []

    def reset(self):
        """Start a new leg: no command in flight, no backoff, and a fresh stall count (callers
        reset after abandoning a leg at the stall limit, and the next leg gets its own budget).
        What the helm learned about the water stays: the hull's last position and the temporary
        blocked obstacles, which the next route must still avoid."""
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
        now: float | None = None,
    ) -> HelmAction:
        """Decide the next helm action for moving from `(pos, facing)` toward `waypoint`."""
        t = time.monotonic() if now is None else now
        self._note_boat(pos, facing, t)

        # 1. Active backoff / lateral unstick recovery after a stall or collision
        if t < self.backoff_until and self.backoff_cmd:
            if self.active_cmd != self.backoff_cmd:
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

        # 4. Detect immediate impact or stall while commanded to move
        timed_stall = (
            self.active_cmd in _MOVE_CMDS
            and (t - self.cmd_t) >= self.stall_s
            and (t - self.last_move_t) >= self.stall_s
        )
        if self._impact_pending or timed_stall:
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
            # First bump: pull clear opposite to the blocked move; repeated bumps: strafe laterally
            # toward whichever perpendicular side has more open water so we slide around Fishing Spots/boats!
            if self.stall_count >= 2:
                if side_clearances is not None and side_clearances[0] != side_clearances[1]:
                    self.backoff_cmd = "[Left" if side_clearances[0] > side_clearances[1] else "[Right"
                else:
                    self.backoff_cmd = "[Left" if (self.stall_count % 2 == 0) else "[Right"
                self.backoff_until = t + 1.4
            else:
                self.backoff_cmd = "[Backward" if self.active_cmd in ("[Forward", "[ForwardLeft", "[ForwardRight") else "[Forward"
                self.backoff_until = t + 1.1
            self.last_move_t = t
            return HelmAction(command=self._issue("[Stop", t), stalled=True)

        # 5. Compute desired steering command
        desired_dir = ocean_dir(pos, waypoint, allow_wrap=allow_wrap)
        can_turn = shore_clearance_tiles >= TURN_CLEARANCE_TILES and self.stall_count == 0
        want = relative_command(facing, desired_dir, leg_tiles=dist, can_turn=can_turn)

        if want != self.active_cmd:
            return HelmAction(command=self._issue(want, t), stalled=turn_refused)
        if want in _MOVE_CMDS and (t - self.cmd_t) >= CMD_REPEAT_S and (t - self.last_move_t) >= 1.0:
            return HelmAction(command=self._issue(want, t))
        return HelmAction()


def send_cmd(io, cmd: str) -> None:
    """Send a stock Outlands ship steering command via C2S 0x03 ASCII speech (matches Razor hotkeys)."""
    io.send(actions.say_ascii(cmd))
