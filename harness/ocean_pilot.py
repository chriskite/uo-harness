"""The new fishing runner's helm (docs/FISHING_AI.md §4.3): which ship command to give now.

Every tick it plays the ten moving commands forward over the next few seconds on the hull's exact room (hull.HullRoom), each
followed by a second one, and gives the one that gets the ship soonest to its waypoint: seconds sailed, seconds still to
go from where it ends, seconds within reach of hostile ships. What it goes by (docs/NOTES.md, 46,000 live steps):

- The bow's three directions are twice as fast as the other five, and a diagonal tile takes as long as a straight one:
  whatever lies within 45 degrees of the bow is reached at full speed, without a turn.
- A new command costs about 0.22 s before the first tile. [Stop takes effect at once.
- A turn takes 0.55 s, the ship sailing on meanwhile, and then on in the same direction relative to its bow.
- A ship whose way is blocked lies still and is told nothing.

Where no such look ahead gets on (a pocket, a gap between pilings) it follows `HullRoom.thread` tile by tile.
"""
from __future__ import annotations

import math
import random
from collections import deque
from dataclasses import dataclass, field

from boat_ctl import HelmAction, _CMD_TO_REL, _REL_CMD
from hull import AHEAD_S, ASTERN_S, NEAR_TILES, HullRoom, hull_tiles
from ocean_nav import DIR_DELTAS, Hazard, ocean_cheb, ocean_dir, ocean_offset

CMD_LAG_S = 0.22                  # from a command to its first tile
TURN_S = 0.55                     # from a turn to the new facing
TURN_COST_S = 0.7                 # what a quarter turn costs in the time still to go
HOLDS_S = (0.55, 1.6)             # a first command is held this long before the second: whichever is better
HAND_GAP_S, HAND_SPREAD = 0.5, 0.45       # the least time between two steering commands is drawn anew for each (log-normal: its
HAND_MIN_S, HAND_MAX_S = 0.18, 1.3        # middle and spread; HAND_HASTE_S: the middle with a hostile ship near). The user's 1,137 by hand: 1 % within 0.1 s, 5 % 0.26, 10 % 0.47,
                                  # 25 % 0.8, half 1.5. By the loop's ticks alone a quarter of ours came 0.26 s apart, and some at once
HAND_HASTE_S, HASTE_R = 0.3, 30.0
HORIZON_S = 4.5
ENDS_S = (2.6, 3.5)               # the second command may end here too: played only to the end, a turn sooner than that
                                  # would be worth waiting for
SWITCH_S = 0.3                    # what another plan than the one in hand has to gain
INERTIA = 0.1                     # and in a flight this share of what the plan in hand still takes, a minute of it at most (user
                                  # 2027-01-01: "choice inertia, where another choice has to be some percentage better for us to
                                  # switch to it"). Lost of 312 simulated fights at 0 / 5 / 10 / 20 / 50 %: 5, 6, 2, 26, 35
SHUT_S = 4.0                      # a way that runs into something costs this
STALL_S = 1.1                     # a command with no tile sailed this long after it was refused
AWAY_S = 1.0
TRY_AFTER_S = 1.5                 # with no tile to go to by what we know for this long, the server is asked: it may know better
ADRIFT_S = 0.5                    # no tile sailed for this long as a turn comes round: something stopped the ship meanwhile
TURN_WAIT_S = 1.2                 # a turn not seen by then was refused
REFUSED_TTL_S = 15.0              # a refusal is believed this long: what blocked it may have sailed
SHUT_S = 120.0                    # and the tiles the step would have added to those under her, for solid (`_note_shut`)
BEEN_POSES = 40                   # but for those she lay over on her last tiles
STOP_CONFIRM_S = 0.6
OPEN_TILES = 34                   # with this much water on every side and nothing in it, nothing is in the way
FOE_R = 24.0                      # an NPC ship goes for us from here on (know: docs/NOTES.md "NPC cannons reach 21 tiles")
BESET_R = 16                      # a hostile hull this near may shut the way out any moment: the exact way first
FOE_COST = 0.4                    # seconds a second within a hostile ship's reach costs, twice that alongside, and no more
                                  # for two of them: always under 1, or the ship would wait where its route passes one
PASS_R = 8                        # a waypoint this near is reached, the next one steered for
AHEAD_TILES = 44                  # waypoints are looked at this far along: past what HORIZON_S sails, or the end of the
                                  # last of them would be a reason to wait
BLOCKED_S = 120.0
NEARLY_TILES = 4.0
NEW_WAY_S = 3.0                   # so much farther to go all at once is another route
IDLE_S, IDLE_GAIN_S = 4.0, 1.0    # under way this long and this little nearer, the look ahead is going round in circles:
                                  # land beyond its horizon is news every other tick. A thread is exact, and kept to
WAKE_S = 3.0                      # what waking a hostile ship costs, once, on the way played ahead or on the rest of it
WAKE_SPARE = 2.0                  # kept that many tiles out of it where there is room: a command takes a tile or two to tell
LEAST_GAIN_S = 1.2                # a look ahead that gets less nearer than this is a pocket: thread it
THREAD_AHEAD = (24.0, 34.0, 44.0, 12.0)
THREAD_OFF = 2
THREAD_RETRY_S = 2.0
TURNS = {"[TurnRight": 2, "[TurnLeft": -2}


@dataclass(frozen=True)
class Foe:
    """A hostile ship whose place is known: where it is and its tiles a second."""
    x: float
    y: float
    vx: float = 0.0
    vy: float = 0.0
    name: str = ""
    spread: float = 0.0             # tiles its place may be out by


@dataclass
class Look:
    """What the last step weighed, for the Live page."""
    command: str | None = None
    chosen: list = field(default_factory=list)          # (x, y) along the chosen way
    rejected: list = field(default_factory=list)        # the same of the first commands that lost


def time_to(dx: float, dy: float, facing: int, slow: float = 1.0) -> float:
    """Seconds to sail (dx, dy) tiles in open water from facing `facing`, turning where that is quicker. `slow`: how many
    times as long as AHEAD_S and ASTERN_S a tile takes; a turn takes as long as ever."""
    best = math.inf
    for quarter in range(4):
        f = (facing + 2 * quarter) & 6
        ux, uy = DIR_DELTAS[f]
        ahead, side = dx * ux + dy * uy, abs(dx * uy) + abs(dy * ux)
        if ahead >= side:
            t = ahead * AHEAD_S
        elif ahead > 0:
            t = ahead * AHEAD_S + (side - ahead) * ASTERN_S
        else:
            t = max(-ahead, side) * ASTERN_S
        best = min(best, t * slow + TURN_COST_S * min(quarter, 4 - quarter))
    return best


def _nearest(a, way, x: float, y: float) -> float:
    """How near (x, y) a route from `a` along `way` passes, in Chebyshev tiles (looked at every other tile)."""
    best = max(abs(a[0] - x), abs(a[1] - y))
    for b in way:
        dx, dy = b[0] - a[0], b[1] - a[1]
        n = max(1, int(max(abs(dx), abs(dy)) // 2))
        best = min(best, min(max(abs(a[0] + dx * i / n - x), abs(a[1] + dy * i / n - y)) for i in range(1, n + 1)))
        a = b
    return best


def _enters(x: float, y: float, way, fx: float, fy: float, r: float) -> bool:
    """Whether a route from (x, y) along `way` comes within `r` Chebyshev tiles of (fx, fy), starting outside."""
    if abs(fx - x) <= r and abs(fy - y) <= r:
        return False
    for bx, by, _ in way:
        lo, hi = 0.0, 1.0
        for a, b, f in ((x, bx, fx), (y, by, fy)):
            d = b - a
            if d == 0:
                if abs(f - a) > r:
                    break
                continue
            t0, t1 = (f - r - a) / d, (f + r - a) / d
            lo, hi = max(lo, min(t0, t1)), min(hi, max(t0, t1))
            if lo > hi:
                break
        else:
            return True
        x, y = bx, by
    return False


class Pilot:
    """One ship's helm. `step` is asked every tick while under way."""

    def __init__(self):
        self.active_cmd: str | None = None
        self.cmd_t = -math.inf
        self.stall_count = 0
        self.boxed_t: float | None = None       # since when there has been no tile to move to
        self.look = Look()
        self.fled = False                       # running from a player ship: a plan in hand is not given up for a trifle
        self._try: str | None = None            # a command under way that nothing we know of has room for
        self._tried: dict[tuple, float] = {}    # such a command the server refused here -> not again before. No word on the way once one opens
        self._came: int | None = None           # the world direction of the last tile sailed
        self._pos: tuple[int, int] | None = None
        self._facing: int | None = None
        self._asked_t = -math.inf
        self._moved_t = -math.inf
        self._rel: int | None = None            # the direction under way, relative to the bow; None: stopped
        self._turn_t: float | None = None
        self._refused: dict[tuple, float] = {}  # (x, y, facing, command) -> believed until
        self._shut: dict[tuple[int, int], float] = {}   # tile -> taken for solid until
        self._been: deque[tuple[int, int, int]] = deque(maxlen=BEEN_POSES)       # (x, y, facing) she lay at
        self._balked: int | None = None         # the world direction of a step just refused
        # the plan in hand: the command, until when, and the one after it. The time is fixed when the plan is made: a
        # turn that is always half a second away is never made
        self._plan: tuple[str, float, str] | None = None
        self._thread: list[tuple[int, int, int]] = []   # from the last place the ship was at on it
        self._thread_none_t = -math.inf
        self._best: tuple = (None, math.inf, 0.0)       # (goal, the least seconds to go to it yet, since when)
        self._as_near = None                    # a goal the hull got no nearer to than NEARLY_TILES short
        self._blocked: list[tuple[float, Hazard]] = []
        self._stall_at: tuple[tuple[int, int], float] | None = None
        self._haste = False
        self._hand_t = -math.inf                # no other steering command sooner, but a [Stop
        self.slow = 1.0                         # how many times as long as AHEAD_S a tile takes us: damaged Sails

    # ------------------------------------------------------------ what the tick asks of a helm
    def reset(self):
        """Another leg, or someone else had the helm: nothing is under way as far as we know."""
        self.active_cmd = self._rel = self._turn_t = None
        self.cmd_t = -math.inf
        self.stall_count = 0
        self._thread = []
        self._plan = None

    def observe(self, events, pos, facing, now=None) -> bool:
        """No message tells of a blocked ship (docs/NOTES.md): the position does, in `step`."""
        return False

    def blocked_hazards(self, now: float) -> list[Hazard]:
        """Waypoints the hull had no way to: a route planned now goes another way."""
        self._blocked = [b for b in self._blocked if b[0] > now]
        return [hz for _, hz in self._blocked]

    def stop(self, now: float) -> str | None:
        self._thread = []
        self._plan = None
        self.look = Look("[Stop")
        return None if self.active_cmd == "[Stop" else self._issue("[Stop", now)

    def is_stationary(self, now: float) -> bool:
        return self._rel is None and now - max(self._moved_t, self.cmd_t) >= STOP_CONFIRM_S

    def _issue(self, cmd: str, now: float) -> str | None:
        """`cmd` as under way from now on. None, and nothing changed: too soon after the last one for a hand; what is best is
        looked at again next tick."""
        if cmd != "[Stop" and now < self._hand_t:
            return None
        self._hand_t = now + min(max((HAND_HASTE_S if self._haste else HAND_GAP_S) * math.exp(random.gauss(0.0, HAND_SPREAD)),
                                     HAND_MIN_S), HAND_MAX_S)
        self.cmd_t = now
        if cmd in TURNS:
            self._turn_t = now                  # the ship sails on meanwhile: what it was told before still holds
        else:
            self._rel = _CMD_TO_REL.get(cmd)
            self._turn_t = None
        self.active_cmd = cmd
        return cmd

    # ------------------------------------------------------------ a tick
    def step(self, pos, facing: int, legs, *, arrival_r: float, final: bool, room: HullRoom | None, foes=(),
             open_water: bool = False, now: float) -> HelmAction:
        """The command for a ship at `pos` bound along `legs` (waypoints from the next one on). `final`: the next one is
        the last, and the ship stops within `arrival_r` tiles of it. `open_water`: nothing solid within OPEN_TILES."""
        facing &= 6
        if now - self._asked_t > AWAY_S:
            # someone else had the ship meanwhile (a stop to fish, loot, board): what was under way then says nothing now
            self._turn_t, self._plan, self._best, self.boxed_t = None, None, (None, math.inf, now), None
        self._asked_t = now
        self._note(pos, facing, now)
        self._haste = any(ocean_cheb(pos, (f.x, f.y)) <= HASTE_R for f in foes)
        goal = legs[0]
        gx, gy = ocean_offset(pos, goal)
        if final and max(abs(gx), abs(gy)) <= arrival_r + (NEARLY_TILES if goal == self._as_near else 0):
            if self._rel is not None:
                return HelmAction(command=self.stop(now))
            return HelmAction(arrived=True)
        stalled = self._watch(pos, facing, now)
        if room is not None:
            self._note_shut(pos, facing, room, now)
        if self._turn_t is not None:
            return HelmAction(waiting_turn=True, stalled=stalled)
        cmd = self._next(pos, facing, legs, arrival_r, room, foes, open_water, now,
                         beset=any(ocean_cheb(pos, (f.x, f.y)) <= BESET_R for f in foes))
        if cmd is None:
            if not stalled:
                self._count_stall(pos, now)
            return HelmAction(command=self.stop(now), stalled=True)
        if cmd == "[Stop" and self._rel is None:
            return HelmAction(stalled=stalled)
        if cmd not in ("[Stop", self._try):
            self.boxed_t = self._try = None
        if cmd in TURNS or _CMD_TO_REL.get(cmd) != self._rel:
            return HelmAction(command=self._issue(cmd, now), stalled=stalled)
        return HelmAction(stalled=stalled)

    def _note(self, pos, facing: int, now: float):
        if facing != self._facing:
            if self._turn_t is not None and self._facing is not None:
                self._turn_t = None
                if now - self._moved_t > ADRIFT_S and pos == self._pos:
                    self._rel = None
                self._moved_t = now
                self.cmd_t = now
                # under way through the turn: the ship goes on in the same direction relative to its bow
                self.active_cmd = _REL_CMD[self._rel] if self._rel is not None else None
            self._facing = facing
        if pos != self._pos:
            if self._pos is not None:
                dx, dy = ocean_offset(self._pos, pos)
                if dx or dy:                    # (x 31 and 4699 are one place, and so are y 31 and 6112)
                    self._came = DIR_DELTAS.index(((dx > 0) - (dx < 0), (dy > 0) - (dy < 0)))
            self._pos, self._moved_t = pos, now
            if self._stall_at is not None and (ocean_cheb(pos, self._stall_at[0]) >= 8 or now - self._stall_at[1] >= 8.0):
                self._stall_at, self.stall_count = None, 0

    def _watch(self, pos, facing: int, now: float) -> bool:
        """Whether a command was just found refused: nothing tells us but the ship lying still."""
        if self._turn_t is not None:
            if now - self._turn_t < TURN_WAIT_S:
                return False
            self._refuse(pos, facing, self.active_cmd, now)
            self._turn_t = None
            self.active_cmd = _REL_CMD[self._rel] if self._rel is not None else None
        elif self._rel is not None and now - max(self.cmd_t, self._moved_t) >= STALL_S:
            if self._try is not None:           # no stall: nothing said it would go
                self._tried[(*pos, facing, self._try)] = now + REFUSED_TTL_S
                self._rel = self.active_cmd = self._try = None
                return False
            self._refuse(pos, facing, _REL_CMD[self._rel], now)
            self._balked = (facing + self._rel) & 7
            self._rel = self.active_cmd = None
        else:
            return False
        self._thread = []
        self._plan = None
        self._count_stall(pos, now)
        return True

    def _note_shut(self, pos, facing: int, room: HullRoom, now: float):
        """Something the map has as water stopped her, and only one of the tiles she would have come over can have: none of them is sailed
        at again for a while. Live 2027-01-02 11:59:43-12:00:18 a wave at 3905,1368 refused her three ways past it, each tried anew from
        a tile or two back, for 35 s."""
        if not self._been or self._been[-1] != (*pos, facing):
            self._been.append((*pos, facing))
        d, self._balked = self._balked, None
        if d is not None:
            dx, dy = DIR_DELTAS[d]
            tiles = {(pos[0] + dx + a, pos[1] + dy + b) for a, b in hull_tiles(room.multi + (facing >> 1))}
            for x, y, f in self._been:
                tiles -= {(x + a, y + b) for a, b in hull_tiles(room.multi + (f >> 1))}
            self._shut.update(dict.fromkeys(tiles, now + SHUT_S))
        if self._shut:
            self._shut = {xy: t for xy, t in self._shut.items() if t > now}
            for x, y in self._shut:
                room.block(x, y, ((0, 0),))

    def _count_stall(self, pos, now: float):
        self.stall_count += 1
        self._stall_at = (pos, now)

    def _refuse(self, pos, facing: int, cmd: str | None, now: float):
        self._refused = {k: t for k, t in self._refused.items() if t > now}
        if cmd is not None:
            self._refused[(pos[0], pos[1], facing, cmd)] = now + REFUSED_TTL_S

    def _shut_here(self, pos, facing: int, cmd: str, now: float) -> bool:
        return self._refused.get((pos[0], pos[1], facing, cmd), -math.inf) > now

    # ------------------------------------------------------------ which command
    def _next(self, pos, facing, legs, arrival_r: float, room, foes, open_water: bool, now: float,
              beset: bool = False) -> str | None:
        if self._thread:
            cmd = self._along_thread(pos, facing, legs, arrival_r, room, now)
            if cmd is not None:
                self._best = (*self._best[:2], now)     # (a thread may lead away first)
                self._look_along(pos, cmd)
                return cmd
        free = None
        if room is not None and not (open_water and not room.solid):
            free = room.free()
        # the waypoints ahead as offsets, each with the seconds of sailing from it to the last of them
        way = []
        for b in legs:
            way.append(ocean_offset(pos, b))
            if max(abs(way[-1][0]), abs(way[-1][1])) >= AHEAD_TILES:
                break
        near = arrival_r if len(way) == len(legs) else 0.0      # the last of them is where the ship stops
        rest = [0.0] * len(way)
        for i in range(len(way) - 2, -1, -1):
            rest[i] = rest[i + 1] + AHEAD_S * self.slow * max(abs(way[i + 1][0] - way[i][0]), abs(way[i + 1][1] - way[i][1]))
        ahead = [(x, y, r) for (x, y), r in zip(way, rest)]
        if beset and free is not None and self._plan_thread(pos, facing, legs, arrival_r, room, now):
            cmd = self._along_thread(pos, facing, legs, arrival_r, room, now)
            if cmd is not None:
                self._look_along(pos, cmd)
                return cmd
        near_foes = [(*ocean_offset(pos, (f.x, f.y)), f.vx, f.vy) for f in foes if ocean_cheb(pos, (f.x, f.y)) <= 60]
        foes = []
        for fx, fy, vx, vy in near_foes:
            # one that lies still and not within reach of it is best left asleep, with a tile or two to spare unless the
            # route has less
            asleep = vx == vy == 0 and max(abs(fx), abs(fy)) > FOE_R
            foes.append((fx, fy, vx, vy, max(FOE_R, min(FOE_R + WAKE_SPARE, _nearest((0, 0), way, fx, fy) - 1)) if asleep else 0.0))
        plan = self._plan
        if plan is not None and now >= plan[1]:
            plan = self._plan = plan[2], math.inf, plan[2]
        best, ways = None, {}
        for cmd in (*_CMD_TO_REL, *TURNS):
            if self._shut_here(pos, facing, cmd, now):
                continue
            c, hold, then, track = self._weigh(cmd, facing, ahead, near, free, foes)
            if plan is not None and cmd == plan[0]:
                kept = self._weigh(cmd, facing, ahead, near, free, foes, (min(plan[1] - now, HOLDS_S[-1]),), plan[2])[:3]
                stay = max(SWITCH_S, INERTIA * min(kept[0], 60.0)) if self.fled else SWITCH_S
                if kept[0] - stay < c:
                    c, hold, then = kept[0] - stay, kept[1], kept[2]
            ways[cmd] = track
            if best is None or c < best[0]:
                best = c, cmd, hold, then
        cost, cmd, hold, then = best or (math.inf, None, 0.0, None)
        first_s = time_to(*way[0], facing, self.slow)
        still = max(0.0, first_s + rest[0] - near * AHEAD_S * self.slow)
        idle = self._idle(legs, first_s, now)
        if idle and room is not None:
            free = room.free()
        wakes = WAKE_S * sum(_enters(0, 0, ahead, fx, fy, r) for fx, fy, _, _, r in foes if r)     # (no pocket's fault)
        if free is not None and (cmd is None or idle or cost > still + wakes + HORIZON_S * 0.5) and still > LEAST_GAIN_S \
                and self._plan_thread(pos, facing, legs, arrival_r, room, now):
            cmd2 = self._along_thread(pos, facing, legs, arrival_r, room, now)
            if cmd2 is not None:
                self._look_along(pos, cmd2)
                return cmd2
        self.boxed_t = (self.boxed_t or now) if cost == math.inf else None
        if cost == math.inf:
            return self._try_anyway(pos, facing, now) or "[Stop"        # not one tile to go: lie still, and look again next tick
        if idle and free is not None and len(legs) == 1:
            near_by = room.thread(facing, legs[0], arrival_r + NEARLY_TILES, slow=self.slow)
            if near_by is not None:                 # as near as the hull gets: that is there, as far as sailing goes
                self._as_near, self._thread = legs[0], [(*pos, facing), *near_by]
                return self._along_thread(pos, facing, legs, arrival_r, room, now) or "[Stop"
        if idle and free is not None and not self._thread:
            # nearly in place, and no thread to anywhere on the route: the route leads where the hull can't go
            self._blocked.append((now + BLOCKED_S, Hazard(*legs[0], radius=5.0, weight=200.0, hard=True, kind="blocked")))
            return None
        self._plan = (cmd, now + hold, then) if cmd is not None and then not in (None, cmd) else (
            (cmd, math.inf, cmd) if cmd is not None else None)
        if cmd in TURNS:
            self._plan = None
        self.look = Look(cmd, [(pos[0] + x, pos[1] + y) for x, y in ways.get(cmd, ())],
                         [[(pos[0] + x, pos[1] + y) for x, y in w] for k, w in ways.items() if k != cmd and len(w) > 1])
        return cmd

    def _try_anyway(self, pos, facing: int, now: float) -> str | None:
        """No move fits by the map and the hulls in view, and one of them is wrong as likely as not: each direction is tried, the
        way she came first, and the server refuses what it must (live 2027-01-01 21:10:29-21:14:25: she lay "boxed in" for four
        minutes without a word, till the user said `[Backward` under a carrack's guns, and off she went)."""
        if now - self.boxed_t < TRY_AFTER_S:
            self._tried = {k: t for k, t in self._tried.items() if t > now}
            return None
        if self._try is not None and _CMD_TO_REL[self._try] == self._rel:
            return self._try                        # she goes, or it is not known yet
        back = (facing if self._came is None else self._came) + 4
        for off in (0, 1, -1, 2, -2, 3, -3, 4):
            cmd = _REL_CMD[(back + off - facing) & 7]
            if self._tried.get((*pos, facing, cmd), -math.inf) <= now and not self._shut_here(pos, facing, cmd, now):
                self._try = cmd
                self.look = Look(cmd, [pos])
                return cmd
        self._try = None
        return None

    def _look_along(self, pos, cmd: str):
        self.look = Look(cmd, [pos, *((x, y) for x, y, _ in self._thread)])

    def _idle(self, legs, first_s: float, now: float) -> bool:
        """Whether the ship has come no nearer to the end of its way for IDLE_S than it once was."""
        left = first_s + AHEAD_S * self.slow * sum(ocean_cheb(a, b) for a, b in zip(legs, legs[1:]))
        goal, best, since = self._best
        if goal != legs[-1] or left <= best - IDLE_GAIN_S or left > best + NEW_WAY_S:
            self._best = legs[-1], left, now
            return False
        if now - since < IDLE_S:
            return False
        self._best = goal, best, now
        return True

    def _weigh(self, cmd: str, facing: int, ahead, near: float, free, foes, holds=HOLDS_S,
               only: str | None = None) -> tuple[float, float, str | None, list]:
        """`cmd`, held for one of `holds` seconds, and the best command after it (or `only` that one): the seconds to
        the last of the waypoints `ahead`, the hold, the second command, the way the first takes."""
        last = len(ahead) - 1
        slow, ahead_s, astern_s = self.slow, AHEAD_S * self.slow, ASTERN_S * self.slow
        best = math.inf
        track = [(0, 0)]
        asleep = [(fx, fy, r) for fx, fy, _, _, r in foes if r]

        def to_go(x, y, f, k) -> float:
            gx, gy, rest = ahead[k]
            # (a ship the way still leads to will wake too, or putting that off would seem to save it)
            wakes = sum(_enters(x, y, ahead[k:], fx, fy, r) for fx, fy, r in asleep) if asleep else 0
            return time_to(gx - x, gy - y, f, slow) + rest + WAKE_S * wakes

        def sail(x, y, f, rel, t, until, risk, k, track):
            """The ship on in `rel` until the time is up or something is in the way."""
            nonlocal best
            dx, dy = DIR_DELTAS[(f + rel) & 7]
            dt = ahead_s if rel in (0, 1, 7) else astern_s
            ends = [e for e in ENDS_S if e >= t] if track is None else []
            while t + dt <= until:
                if free is not None and not free[f >> 1, y + dy + NEAR_TILES, x + dx + NEAR_TILES]:
                    return x, y, t, risk, k, True
                x, y, t = x + dx, y + dy, t + dt
                nearest = math.inf
                for fx, fy, vx, vy, wake_r in foes:
                    d = max(abs(fx + vx * t - x), abs(fy + vy * t - y))
                    if d <= wake_r < max(abs(fx - x + dx), abs(fy - y + dy)):
                        risk += WAKE_S              # the tile that wakes it
                    nearest = min(nearest, d)
                if nearest <= FOE_R:
                    risk += dt * FOE_COST * (2.0 - nearest / FOE_R)
                while k < last and max(abs(ahead[k][0] - x), abs(ahead[k][1] - y)) <= PASS_R:
                    k += 1
                if track is not None:
                    track.append((x, y))
                if ends and t >= ends[0]:
                    ends.pop(0)
                    best = min(best, t + risk + to_go(x, y, f, k))
                if near and k == last:              # the ship may stop anywhere near its berth
                    gx, gy, _ = ahead[k]
                    off = max(abs(gx - x), abs(gy - y))
                    if off <= near:
                        best = min(best, t + risk)
                    elif off <= PASS_R:             # (farther off it would be a way round the risks still ahead)
                        best = min(best, t + risk + CMD_LAG_S + max(0.0, to_go(x, y, f, k) - near * ahead_s))
            return x, y, t, risk, k, False

        x = y = k = 0
        t, f, rel, risk, shut = 0.0, facing, self._rel, 0.0, False
        if cmd in TURNS:
            drift = (0, 0)
            if rel is not None:
                drift = DIR_DELTAS[(f + rel) & 7]
                x, y, t, risk, k, shut = sail(x, y, f, rel, t, TURN_S, risk, k, track)
            f = (f + TURNS[cmd]) & 6
            if free is not None and not (free[f >> 1, y + NEAR_TILES, x + NEAR_TILES] and (
                    shut or free[f >> 1, y + drift[1] + NEAR_TILES, x + drift[0] + NEAR_TILES])):
                return math.inf, 0.0, None, track       # (it may be a tile farther on by then)
            t = TURN_S
            if rel is None or shut:
                rel, t, shut = 0, t + CMD_LAG_S, False
        else:
            new = _CMD_TO_REL[cmd]
            t = 0.0 if new == rel else CMD_LAG_S
            rel = new
        if free is None and not foes:
            x, y, t, risk, k, _ = sail(x, y, f, rel, t, HOLDS_S[-1], risk, k, track)
            return min(best, t + risk + to_go(x, y, f, k)), HOLDS_S[-1], None, track
        best, pick = math.inf, (holds[-1], cmd)
        for hold in holds:
            if not shut:
                x, y, t, risk, k, shut = sail(x, y, f, rel, t, max(hold, t + 0.01), risk, k, track)
                if shut and len(track) < 2:
                    return math.inf, 0.0, None, track
            # the second command: on as before, or any other way
            for then, r2 in _CMD_TO_REL.items():
                if (only is not None and then != only) or (shut and r2 == rel):
                    continue
                before = best
                x2, y2, t2, risk2, k2, shut2 = sail(x, y, f, r2, t + (0.0 if r2 == rel else CMD_LAG_S), HORIZON_S, risk, k, None)
                best = min(best, t2 + risk2 + to_go(x2, y2, f, k2) + (SHUT_S if shut2 else 0.0))
                if best < before:
                    pick = hold, then
            for then, by in TURNS.items():
                f2 = (f + by) & 6
                if (only is not None and then != only) or (
                        free is not None and not free[f2 >> 1, y + NEAR_TILES, x + NEAR_TILES]):
                    continue
                before = best
                x2, y2, t2, risk2, k2, shut2 = sail(x, y, f2, 0, t + TURN_COST_S, HORIZON_S, risk, k, None)
                best = min(best, t2 + risk2 + to_go(x2, y2, f2, k2) + (SHUT_S if shut2 else 0.0))
                if best < before:
                    pick = hold, then
            if shut:
                break
        return best, *pick, track

    # ------------------------------------------------------------ tight water
    def _plan_thread(self, pos, facing: int, legs, arrival_r: float, room: HullRoom, now: float) -> bool:
        """A way through to a point on the route ahead, tile by tile."""
        self._thread = []
        if now - self._thread_none_t < THREAD_RETRY_S:
            return False
        tried = set()
        for ahead in THREAD_AHEAD:
            a, left, goal = (float(pos[0]), float(pos[1])), ahead, None
            for b in legs:
                dx, dy = ocean_offset(a, b)
                n = math.hypot(dx, dy)
                if n >= left:
                    goal = a[0] + dx * left / n, a[1] + dy * left / n
                    break
                left -= n
                a = (float(b[0]), float(b[1]))
            goal = goal or a
            key = round(goal[0]), round(goal[1])
            if key in tried:
                continue
            tried.add(key)
            last = key == (round(legs[-1][0]), round(legs[-1][1]))
            path = room.thread(facing, goal, max(1.0, min(3.0, arrival_r)) if last else 3.0, slow=self.slow)
            if path:
                self._thread = [(*pos, facing), *path]
                return True
        self._thread_none_t = now
        return False

    def _along_thread(self, pos, facing: int, legs, arrival_r: float, room, now: float, again: bool = True) -> str | None:
        """The next command along the thread; None when it is done or lost."""
        if room is None:
            self._thread = []
            return None
        here = next((i for i in range(len(self._thread) - 1, -1, -1)
                     if self._thread[i][2] == facing and ocean_offset(pos, self._thread[i]) == (0, 0)), None)
        if here is not None:
            self._thread = self._thread[here:]
            ahead = self._thread[1:]
        else:
            # a tile past a bend: on to the farthest step a straight line from here leads to, never back to the bend. Off
            # it at its end: it is done
            on = 1
            x, y, f = self._thread[-1]
            if f == facing and ocean_cheb(pos, (x, y)) <= THREAD_OFF:
                on = len(self._thread)
            for i, (x, y, f) in enumerate(self._thread[on:on + 2 * THREAD_OFF + 2], on):
                if f != facing:
                    break
                dx, dy = map(abs, ocean_offset(pos, (x, y)))
                n = int(max(dx, dy))
                if 0 < n <= THREAD_OFF and min(dx, dy) in (0, n) and room.room(facing, ocean_dir(pos, (x, y)), n) >= n:
                    on = i
            ahead = self._thread[on:]
        if not ahead:
            self._thread = []
            return None
        x, y, f = ahead[0]
        off = ocean_cheb(pos, (x, y))
        cmd = None
        if off == 0:
            if self._rel is not None:
                return "[Stop"                      # a ship under way would turn in the next berth
            cmd = "[TurnRight" if (f - facing) % 8 == 2 else "[TurnLeft"
        elif off <= THREAD_OFF:
            d = ocean_dir(pos, (x, y))
            if room.room(facing, d, 1):
                cmd = _REL_CMD[(d - facing) & 7]
        if cmd is not None and not self._shut_here(pos, facing, cmd, now):
            return cmd
        # off the thread, or something has come into its way
        if again and self._plan_thread(pos, facing, legs, arrival_r, room, now):
            return self._along_thread(pos, facing, legs, arrival_r, room, now, again=False)
        self._thread = []
        return None
