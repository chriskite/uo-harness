"""What is where on the ocean round our ship, and who means harm (docs/FISHING_AI.md §4.1): the new fishing runner's
picture of the water, also shown on the viz Live page while anyone sails.

A Spyglass row gives a contact's distance exactly (Chebyshev tiles) and its bearing as one of eight compass words, 22.5
degrees either side (docs/NOTES.md "The ocean simulator: what its numbers come from"). One row therefore puts the
contact on a known line some 0.8 x its distance long; the next, from elsewhere, on another. `Track` keeps a cloud of
places and velocities that fit every row so far: a thing that lies still is pinned within a few searches by our own
sailing, a moving one shows its course. Ships in view are exact (world.boats).

The Spyglass sees over no seam (docs/NOTES.md "The seam"): a search shows and rules out only what lies on our side of it. What was
seen before a crossing is kept as what has not been looked at since.

`OceanBelief.update(world, now)` takes state-port snapshots and sends nothing.
"""
from __future__ import annotations

import itertools
import math
import re
from dataclasses import dataclass

import numpy as np

import fishing_spot as fs
import hull as hull_mod
from ocean_nav import OCEAN_X_MAX, SOUTH_Y, WRAP_HEIGHT, WRAP_WIDTH, OceanMap, ocean_cheb, ocean_offset, wrap_x, wrap_y

PARTICLES = 160
SECTOR = math.radians(22.5 + 1.0)       # half a compass word's width, with a tile's rounding
DIST_SIGMA = 1.0                        # tiles: a still contact's distance is exact but for our own step meanwhile
MAX_SPEED = 7.5                         # tiles/s: the 6.5 cap with a speed ability (know 11872)
MOVED_TILES = 2.5                       # a place that would have to move this far between rows wasn't lying still
SCAN_GAP_S = 6.01
FORGET_S = {"fishing_spot": 900.0, "npc_ship": 900.0, "player": 45.0}   # unseen this long, a track is dropped
MOVING_UNSEEN_S = 45.0                  # unseen this long, a moving place is no knowledge: only what lay still is kept
STILL_P = {"fishing_spot": 1.0, "npc_ship": 0.9, "player": 0.35}    # NPC ships lie still until someone comes near
COURSE_CHANGE_P = 0.12                  # share of a moving cloud put on a new course each search
SEEN_R = 18                             # a ship this near is in view (S2C 0xC8)
CLOUD_SENT = 24

WAKE = {"small": 0.50, "medium": 0.75, "large": 1.00, "carrack": 1.50, "galleon": 2.00, "longship": 2.00,
        "ship of the line": 2.50}              # know 11871; a small ship first showing at 50 tiles bears it out (17487)
SPEED_TPS = {"small": 6.25, "medium": 5.56, "large": 5.0, "carrack": 4.55, "galleon": 4.17, "longship": 3.85,
             "ship of the line": 3.52}         # know 11871, without upgrades
MIN_PLAYER_RADIUS = 50                  # know 4863
INFAMY_TILES = 10                       # know 12535: each point of Infamy shows a ship this much farther off
RED_INFAMY = 30
RENEW_S = 2400.0                        # searched water shows other spots this much later: in five captures 0.1 new ones a
                                        # sector up to 20 min after, 0.5 from then on, and half the spots left alone were gone

# Crews that never fired on us (5 ships, 213 s within 26 tiles: docs/NOTES.md "Who fires on us at sea"). Every other
# crew is taken for hostile, tradesmen too: 47 of their shots landed on us.
PASSIVE_CREWS = re.compile(r"\bfish(?:ing|erman|ermen)\b", re.I)

# Player-ship tiers (docs/FISHING_AI.md §2, policy 1)
SIZES = ("small", "medium", "large")
CHASER_HULLS = ("small", "medium")
CHASER_R = 75.0
CLOSE_R = 65.0
CPA_TILES = 30.0                        # an approach that passes nearer than this is a closing one
CPA_S = 18.0
CPA_SHARE = 0.5                         # of the cloud's weight


def hull_class(name: str) -> str | None:
    """The hull in a Spyglass row's name ("a medium norse ship", "orc reaver galleon", "a large dragon ship")."""
    n = name.lower()
    for k in ("ship of the line", "galleon", "carrack", "longship", "small", "medium", "large"):
        if re.search(rf"\b{k}\b", n):
            return k
    return None


def is_passive_npc(name: str) -> bool:
    return PASSIVE_CREWS.search(name) is not None


def infamy_floor(distance: float, player_radius: float | None, name: str) -> int:
    """The least Infamy that explains a player ship's row at `distance`: 0 when none is needed or the hull or our radius
    is unknown."""
    k = hull_class(name)
    if player_radius is None or k is None:
        return 0
    return max(0, math.ceil((distance - max(MIN_PLAYER_RADIUS, player_radius * WAKE[k])) / INFAMY_TILES))


def _round(d, size: float):
    return np.where(d > size / 2, d - size, np.where(d < -size / 2, d + size, d))


def _offsets(ox: float, oy: float, x, y):
    """(dx, dy) from the origin to each place, the short way round the ocean."""
    return _round(x - ox, WRAP_WIDTH), _round(y - oy, WRAP_HEIGHT)


@dataclass
class Sight:
    """One contact as a search showed it."""
    kind: str                   # fishing_spot | npc_ship | player_unknown | player_infamous | player_friendly | boss
    name: str
    distance: int
    bearing: float              # radians, x east and y south


@dataclass
class Track:
    id: int
    kind: str
    name: str
    t: float                    # the cloud's time
    seen_t: float               # last in a search or in view
    first_t: float
    x: np.ndarray
    y: np.ndarray
    vx: np.ndarray
    vy: np.ndarray
    w: np.ndarray
    distance: float = 0.0       # the last reading
    range_rate: float | None = None   # tiles/s between the last two readings, our own sailing in it
    rows: int = 1
    serial: int | None = None   # in view: its multi
    infamy: int = 0             # the least that explains its farthest row
    _sums: tuple = (None, None, None, (0.0, 0.0), 0.0)      # the arrays `_measure` last saw, and what it made of them

    @property
    def group(self) -> str:
        return "player" if self.kind.startswith("player_") else self.kind

    def _measure(self) -> tuple:
        """Middle and spread, asked several times a tick and new only when a search gave the cloud new arrays."""
        if not (self._sums[0] is self.x and self._sums[1] is self.y and self._sums[2] is self.w):
            i = int(np.argmax(self.w))
            x0, y0 = float(self.x[i]), float(self.y[i])
            dx, dy = _offsets(x0, y0, self.x, self.y)
            ys = np.where(np.abs(self.y - y0) > WRAP_HEIGHT / 2, y0 + dy, self.y)
            mx, my = wrap_x(x0 + float(np.sum(self.w * dx))), wrap_y(float(np.sum(self.w * ys)))
            dx, dy = _offsets(mx, my, self.x, self.y)
            self._sums = self.x, self.y, self.w, (mx, my), float(math.sqrt(np.sum(self.w * (dx * dx + dy * dy))))
        return self._sums

    def mean(self) -> tuple[float, float]:
        """The cloud's middle (across the seam too)."""
        return self._measure()[3]

    def velocity(self) -> tuple[float, float]:
        return float(np.sum(self.w * self.vx)), float(np.sum(self.w * self.vy))

    def spread(self) -> float:
        """Root mean square distance of the cloud from its middle, in tiles."""
        return self._measure()[4]

    def still_share(self) -> float:
        return float(np.sum(self.w[(self.vx == 0) & (self.vy == 0)]))

    def closing_share(self, pos, vel, within_s: float = 60.0, tiles: float = CPA_TILES) -> tuple[float, float, float]:
        """(share of the cloud that passes within `tiles` of us inside `within_s`, its mean closest approach, the mean
        time to it), both ships holding their courses."""
        dx, dy = _offsets(pos[0], pos[1], self.x, self.y)
        rx, ry = self.vx - vel[0], self.vy - vel[1]
        vv = rx * rx + ry * ry
        t = np.clip(np.where(vv > 1e-6, -(dx * rx + dy * ry) / np.maximum(vv, 1e-6), 0.0), 0.0, within_s)
        d = np.hypot(dx + rx * t, dy + ry * t)
        # a ship already near but sailing off is not closing
        near = (d <= tiles) & (t > 0)
        return float(np.sum(self.w[near])), float(np.sum(self.w * d)), float(np.sum(self.w * t))


@dataclass
class Threat:
    track: Track
    tier: str                   # evade | watch | hostile_npc | passive_npc | friendly
    why: str
    closing: float = 0.0
    cpa: float = 0.0
    cpa_s: float = 0.0


class Coverage:
    """When each 16-tile square of our side of the ocean was last searched, and how near the search reached. The far side, which
    is not fished (ocean_nav.SOUTH_Y), is no part of it."""
    CELL = 16

    def __init__(self):
        self.h, self.w = -(-SOUTH_Y // self.CELL), -(-OCEAN_X_MAX // self.CELL)
        self.swept = np.full((self.h, self.w), -np.inf)
        self.looked = np.zeros((self.h, self.w), dtype=np.float32)     # how often, a look sooner than RENEW_S counting less

    def _shown(self, origin, radius: float) -> tuple[slice, slice]:
        """The squares a search from `origin` shows."""
        n, cx, cy = int(radius // self.CELL), int(origin[0] // self.CELL), int(origin[1] // self.CELL)
        return slice(min(max(0, cy - n), self.h), min(self.h, cy + n + 1)), slice(max(0, cx - n), min(self.w, cx + n + 1))

    def sweep(self, origin, radius: float, now: float):
        """A search from `origin` that would have shown anything within `radius`."""
        at = self._shown(origin, radius)
        self.looked[at] += np.minimum(now - self.swept[at], RENEW_S) / RENEW_S
        self.swept[at] = now

    def age(self, x: float, y: float, now: float) -> float:
        """Seconds since (x, y) was searched; inf: never."""
        cx, cy = int(wrap_x(x) // self.CELL), int(wrap_y(y) // self.CELL)
        return now - float(self.swept[cy, cx]) if 0 <= cy < self.h and 0 <= cx < self.w else math.inf

    def fresh(self, origin, radius: float, now: float, stale_s: float = 300.0, worth: np.ndarray | None = None) -> float:
        """The share of a search's squares from `origin` that it would show and that were not searched within `stale_s`, each
        counted by its `worth` when given. At a seam it shows one side only."""
        at = self._shown(origin, radius)
        new = now - self.swept[at] > stale_s
        return float(np.sum(new if worth is None else new * worth[at])) / (2 * int(radius // self.CELL) + 1) ** 2


class OceanBelief:
    def __init__(self, om: OceanMap, seed: int = 0):
        self.om = om
        self.rng = np.random.default_rng(seed)
        self.tracks: dict[int, Track] = {}
        self.coverage = Coverage()
        self.player_radius: int | None = None
        self.other_radius: int | None = None
        self.pos: tuple[float, float] | None = None
        self.vel = (0.0, 0.0)
        self._pos_log: list[tuple[float, float, float]] = []
        self._scan_t: float | None = None
        self._page: tuple[tuple, tuple[float, float], float] | None = None      # the last search's rows, from where, when
        self._ids = itertools.count(1)

    # ------------------------------------------------------------ input
    def update(self, world: dict, now: float, own_ship: int | None = None) -> bool:
        """Take in a state snapshot. -> True when it held a search not seen before."""
        s = world.get("self") or {}
        if s.get("x") is None or s.get("y") is None:
            return False
        self._note_us(float(s["x"]), float(s["y"]), now)
        self._ships_in_view(world, now, own_ship)
        scan = world.get("spyglass_scan") or {}
        t = scan.get("t")
        gump = fs.find_spyglass_gump(world)
        fresh = t is not None and t != self._scan_t and gump is not None and scan.get("x") is not None
        if fresh:
            self._scan_t = t
            spy = fs.parse_spyglass_gump(gump)
            self.player_radius, self.other_radius = spy.player_radius, spy.other_radius
            sights = [Sight(r.kind, r.name, r.distance, fs.COMPASS_ANGLES[r.direction.lower()])
                      for r in spy.rows if r.direction.lower() in fs.COMPASS_ANGLES]
            origin = float(scan["x"]), float(scan["y"])
            # the page is sent again with its old rows on every click on it (Track, Continuous Search): the same rows from
            # another place are no search made there. One or two rows can stay the same through a real search, though: a
            # ship that keeps up with us, or a contact far to one side (distances go by the larger axis)
            page = tuple((s.kind, s.name, s.distance, s.bearing) for s in sights)
            again = False
            if page and self._page is not None and page == self._page[0]:
                _, was, at = self._page
                moved = max(abs(origin[0] - was[0]), abs(origin[1] - was[1]))      # (as it sees: over a seam is far off)
                again = moved >= 2 and not (len(page) <= 2 and t - at >= SCAN_GAP_S - 0.3 and moved < 1000)
            if again:
                fresh = False
            else:
                self._page = page, origin, t
                self.scan(sights, origin, t, full=len(spy.rows) >= 8)
        self._forget(now)
        return fresh

    def _note_us(self, x: float, y: float, now: float):
        log = self._pos_log
        if log and now <= log[-1][0]:
            return
        log.append((now, x, y))
        while len(log) > 2 and now - log[1][0] >= 2.0:
            log.pop(0)
        self.pos = (x, y)
        t0, x0, y0 = log[0]
        dt = now - t0
        dx, dy = ocean_offset((x0, y0), (x, y))
        v = (dx / dt, dy / dt) if dt > 0.2 else self.vel
        self.vel = v if math.hypot(*v) <= 2 * MAX_SPEED else (0.0, 0.0)      # a recall is no sailing

    def _ships_in_view(self, world: dict, now: float, own_ship: int | None):
        """The ships in view, exactly: a track of theirs (by serial, else the nearest cloud that holds them) is set to
        their place and course."""
        ok = f"0x{own_ship:08X}" if own_ship is not None else None
        me = (world.get("self") or {}).get("serial")
        boats = world.get("boats") or {}
        shown = set()
        for k, it in (world.get("items") or {}).items():
            g = it.get("graphic")
            if it.get("data_type") != 2 or g is None or g >= hull_mod.SHIP_MULTI_MAX or k == ok:
                continue
            b = boats.get(k) or {}
            if me is not None and me in (b.get("passengers") or ()):
                continue
            x, y = (b or it).get("x"), (b or it).get("y")
            if x is None or y is None or (ok is None and self.pos is not None and ocean_cheb(self.pos, (x, y)) <= 6):
                continue
            serial = int(k, 16)
            shown.add(serial)
            tr = next((t for t in self.tracks.values() if t.serial == serial), None) or self._cloud_at(x, y, g)
            if tr is None:
                continue                            # no search has named it yet: hull.HullRoom keeps us off it
            tr.serial = serial
            v = (0.0, 0.0)
            sp, mv, at = b.get("speed"), b.get("moving"), b.get("t")
            if sp and mv is not None and at is not None and now - at < 1.5:
                # (the ship's last step: the speed byte's hundredths and 0.02 s a tile)
                d = ((0, -1), (1, -1), (1, 0), (1, 1), (0, 1), (-1, 1), (-1, 0), (-1, -1))[int(mv) & 7]
                v = d[0] / (sp / 100 + 0.02), d[1] / (sp / 100 + 0.02)
            self._pin(tr, float(x), float(y), v, now)
        for t in self.tracks.values():
            if t.serial is not None and t.serial not in shown:
                t.serial = None
                if t.kind == "npc_ship":
                    # out of view is out of its leash: most likely it lies where it was last seen, whatever its last step
                    still = self.rng.random(len(t.x)) < STILL_P["npc_ship"]
                    t.vx, t.vy = np.where(still, 0.0, t.vx), np.where(still, 0.0, t.vy)

    def _cloud_at(self, x: float, y: float, multi: int) -> Track | None:
        """The nearest track that may be the ship `multi` at a place: one of its size (docs/BOATING.md: eight graphics a
        size from the small ones up; what lies beyond the large ones is only known to be none of them)."""
        size = SIZES[multi // 8] if multi // 8 < len(SIZES) else None
        best, best_d = None, 12.0
        for t in self.tracks.values():
            if t.serial is None and t.kind != "fishing_spot":
                k = hull_class(t.name)
                if k is not None and (k if k in SIZES else None) != size:
                    continue
                dx, dy = _offsets(x, y, t.x, t.y)
                d = float(np.min(np.maximum(np.abs(dx), np.abs(dy))))
                if d < best_d:
                    best, best_d = t, d
        return best

    def _pin(self, t: Track, x: float, y: float, v, now: float):
        n = len(t.x)
        t.x, t.y = np.full(n, x), np.full(n, y)
        t.vx, t.vy = np.full(n, v[0]), np.full(n, v[1])
        t.w = np.full(n, 1.0 / n)
        t.t = t.seen_t = now
        t.distance = ocean_cheb(self.pos, (x, y))

    # ------------------------------------------------------------ a search
    def scan(self, sights: list[Sight], origin: tuple[float, float], t: float, full: bool = False):
        """One search made at `origin`. `full`: its page held eight rows, so nothing beyond the last is ruled out."""
        reach = min(self.other_radius or math.inf, (sights[-1].distance - 1) if full and sights else math.inf)
        if math.isfinite(reach):
            self.coverage.sweep(origin, reach, t)
        clouds = {k: self._ahead(tr, t) for k, tr in self.tracks.items()}
        pairs = []
        for i, s in enumerate(sights):
            for k, tr in self.tracks.items():
                if tr.name == s.name and tr.group == ("player" if s.kind.startswith("player_") else s.kind):
                    c = self._misfit(clouds[k], tr, s, origin, t)
                    if c is not None:
                        pairs.append((c, i, k))
        pairs.sort()
        rows_left, taken = set(range(len(sights))), set()
        for _, i, k in pairs:
            if i in rows_left and k not in taken:
                rows_left.discard(i)
                taken.add(k)
                self._see(self.tracks[k], clouds[k], sights[i], origin, t)
        for k, tr in list(self.tracks.items()):
            if k not in taken and not self._missed(tr, clouds[k], origin, t, reach):
                del self.tracks[k]
        for i in sorted(rows_left):
            tr = self._new(sights[i], origin, t)
            self.tracks[tr.id] = tr

    def _ahead(self, tr: Track, t: float):
        """The cloud carried to time `t`."""
        dt = max(0.0, t - tr.t)
        return self.om.place(tr.x + tr.vx * dt, tr.y + tr.vy * dt)

    def _misfit(self, cloud, tr: Track, s: Sight, origin, t: float) -> float | None:
        """How badly a row fits a track, or None when the contact can't have got there."""
        dx, dy = cloud[0] - origin[0], cloud[1] - origin[1]
        off = np.abs(np.maximum(np.abs(dx), np.abs(dy)) - s.distance)
        turn = np.abs((np.arctan2(dy, dx) - s.bearing + math.pi) % (2 * math.pi) - math.pi)
        side = np.maximum(0.0, turn - SECTOR) * np.maximum(s.distance, 1)
        best = float(np.min(np.hypot(off, side)))
        dt = max(SCAN_GAP_S, t - tr.t)
        reach = 3.0 if tr.kind == "fishing_spot" else (2 * MAX_SPEED) * min(dt, 2 * SCAN_GAP_S) + 6.0
        return best if best <= reach else None

    def _ring(self, s: Sight, origin, n: int):
        """`n` places at the row's distance within its compass word, on water this side of the seams."""
        d = float(s.distance)
        keep_x, keep_y = [], []
        for _ in range(4):
            a = s.bearing + self.rng.uniform(-SECTOR, SECTOR, 2 * n)
            c, sn = np.cos(a), np.sin(a)
            k = d / np.maximum(np.abs(c), np.abs(sn))
            x, y = np.round(origin[0] + c * k), np.round(origin[1] + sn * k)
            px, py = self.om.place(x, y)
            ok = self._water(x, y) & (px == x) & (py == y)
            keep_x.append(x[ok])
            keep_y.append(y[ok])
            if sum(map(len, keep_x)) >= n:
                break
        x, y = np.concatenate(keep_x), np.concatenate(keep_y)
        if len(x) == 0:                             # a compass word all land: a contact in a harbour the grid misses
            a = s.bearing + self.rng.uniform(-SECTOR, SECTOR, n)
            k = d / np.maximum(np.abs(np.cos(a)), np.abs(np.sin(a)))
            return self.om.place(origin[0] + np.cos(a) * k, origin[1] + np.sin(a) * k)
        pick = self.rng.integers(0, len(x), n) if len(x) < n else slice(0, n)
        return x[pick], y[pick]

    def _water(self, x, y):
        cell = self.om.cell
        cx = np.clip(x.astype(np.int64) // cell, 0, self.om.w - 1)
        cy = np.clip(y.astype(np.int64) // cell, 0, self.om.h - 1)
        return self.om.clearance[cy, cx] > 0

    def _speeds(self, group: str, name: str, n: int):
        """A cloud's first velocities: still, or under way on any course."""
        still = self.rng.random(n) < STILL_P.get(group, 1.0)
        top = min(MAX_SPEED, SPEED_TPS.get(hull_class(name) or "", 5.0) * 1.15)
        v, a = self.rng.uniform(0.6 * top, top, n), self.rng.uniform(-math.pi, math.pi, n)
        return np.where(still, 0.0, v * np.cos(a)), np.where(still, 0.0, v * np.sin(a))

    def _new(self, s: Sight, origin, t: float) -> Track:
        x, y = self._ring(s, origin, PARTICLES)
        tr = Track(next(self._ids), s.kind, s.name, t, t, t, x, y, np.zeros(PARTICLES), np.zeros(PARTICLES),
                   np.full(PARTICLES, 1.0 / PARTICLES), distance=s.distance)
        tr.vx, tr.vy = self._speeds(tr.group, s.name, PARTICLES)
        self._note_infamy(tr, s)
        return tr

    def _note_infamy(self, tr: Track, s: Sight):
        if tr.group == "player":
            tr.kind = s.kind
            tr.infamy = max(tr.infamy, infamy_floor(s.distance, self.player_radius, s.name))
            if s.kind == "player_infamous":
                tr.infamy = max(tr.infamy, RED_INFAMY)

    def _see(self, tr: Track, cloud, s: Sight, origin, t: float):
        """Weigh the cloud by a row, and draw it again where the row leaves too little of it."""
        if tr.serial is not None:
            # in view its place and course are exact: a row read against a cloud set this instant gave it hundreds of
            # tiles a second
            tr.rows += 1
            self._note_infamy(tr, s)
            return
        dt = max(t - tr.t, 1e-3)
        px, py = cloud
        vx, vy = tr.vx.copy(), tr.vy.copy()
        n = len(px)
        moving = (vx != 0) | (vy != 0)
        if tr.group != "fishing_spot":
            turn = moving & (self.rng.random(n) < COURSE_CHANGE_P)
            if turn.any():
                nvx, nvy = self._speeds(tr.group, tr.name, n)
                px, py = self.om.place(np.where(turn, tr.x + nvx * dt, px), np.where(turn, tr.y + nvy * dt, py))
                vx, vy = np.where(turn, nvx, vx), np.where(turn, nvy, vy)
        dx, dy = px - origin[0], py - origin[1]
        off = s.distance - np.maximum(np.abs(dx), np.abs(dy))
        # a moving place may be out by its course's error: put it on the ring, along the way from us, and weigh it by
        # how far that shifted it
        sigma = np.where((vx != 0) | (vy != 0), 1.0 + 0.9 * min(dt, 30.0), DIST_SIGMA)
        w = tr.w * np.exp(-0.5 * (off / sigma) ** 2)
        scale = s.distance / np.maximum(np.maximum(np.abs(dx), np.abs(dy)), 1.0)
        shift = (vx != 0) | (vy != 0)
        nx, ny = np.where(shift, dx * scale, dx), np.where(shift, dy * scale, dy)
        turn = np.abs((np.arctan2(ny, nx) - s.bearing + math.pi) % (2 * math.pi) - math.pi)
        w *= np.exp(-0.5 * (np.maximum(0.0, turn - SECTOR) * s.distance / 2.0) ** 2)
        x, y = self.om.place(origin[0] + nx, origin[1] + ny)
        w *= np.where(self._water(x, y), 1.0, 0.02)
        # the velocity that took it there
        mx, my = _offsets(0.0, 0.0, x - tr.x, y - tr.y)
        vx, vy = np.where(shift, 0.5 * vx + 0.5 * mx / dt, vx), np.where(shift, 0.5 * vy + 0.5 * my / dt, vy)
        fast = np.hypot(vx, vy) > MAX_SPEED
        w[fast] *= 0.05
        total = float(w.sum())
        if total < 1e-4:
            # no place fits: it moved as no cloud of ours did. Anew on the row's line, under way
            x, y = self._ring(s, origin, n)
            mx, my = _offsets(0.0, 0.0, x - tr.x, y - tr.y)
            vx, vy = mx / dt, my / dt
            v = np.hypot(vx, vy)
            w = np.where(v <= MAX_SPEED, 1.0, np.exp(-((v - MAX_SPEED) ** 2)))
            k = np.minimum(1.0, MAX_SPEED / np.maximum(v, 1e-6))
            vx, vy = vx * k, vy * k
            still = v * dt < MOVED_TILES
            vx, vy = np.where(still, 0.0, vx), np.where(still, 0.0, vy)
            total = float(w.sum())
            if total <= 0:
                w, total = np.ones(n), float(n)
        w = w / total
        if 1.0 / float(np.sum(w * w)) < n / 2:
            pick = np.searchsorted(np.cumsum(w), (self.rng.random() + np.arange(n)) / n).clip(0, n - 1)
            x, y, vx, vy = x[pick], y[pick], vx[pick], vy[pick]
            w = np.full(n, 1.0 / n)
            # twins spread a little: a still one by under a tile, along its line
            move = (vx != 0) | (vy != 0)
            x = x + np.where(move, self.rng.normal(0, 1.0, n), self.rng.normal(0, 0.35, n))
            y = y + np.where(move, self.rng.normal(0, 1.0, n), self.rng.normal(0, 0.35, n))
            x, y = self.om.place(x, y)
            vx = np.where(move, vx + self.rng.normal(0, 0.35, n), 0.0)
            vy = np.where(move, vy + self.rng.normal(0, 0.35, n), 0.0)
        tr.range_rate = (s.distance - tr.distance) / dt
        tr.x, tr.y, tr.vx, tr.vy, tr.w = x, y, vx, vy, w
        tr.t = tr.seen_t = t
        tr.distance = s.distance
        tr.rows += 1
        self._note_infamy(tr, s)

    def _missed(self, tr: Track, cloud, origin, t: float, reach: float) -> bool:
        """A search without this track: its places that the search would have shown are ruled out, none of those over a seam.
        -> False when that is all of them (fished out, sunk, or not there)."""
        if tr.serial is not None:
            # (a ship in view that a search of its water does not name is another than we took it for)
            return float(np.max(np.maximum(*map(np.abs, _offsets(*origin, tr.x, tr.y))))) > min(reach, MIN_PLAYER_RADIUS) - 2
        r = reach
        if tr.group == "player":
            k = hull_class(tr.name)
            own = max(MIN_PLAYER_RADIUS, (self.player_radius or 0) * WAKE.get(k or "", 1.0))
            r = min(r, own)
        hidden = np.maximum(np.abs(cloud[0] - origin[0]), np.abs(cloud[1] - origin[1])) > r - 2
        left = float(np.sum(tr.w[hidden]))
        if left < 0.05:
            return False
        tr.w = np.where(hidden, tr.w, 0.0) / left
        return True

    def _forget(self, now: float):
        for k, tr in list(self.tracks.items()):
            unseen = now - tr.seen_t
            if unseen > FORGET_S.get(tr.group, 60.0):
                del self.tracks[k]
            elif unseen > MOVING_UNSEEN_S:
                still = (tr.vx == 0) & (tr.vy == 0)
                left = float(np.sum(tr.w[still]))
                if left < 0.5:
                    del self.tracks[k]
                elif left < 1.0:
                    tr.w = np.where(still, tr.w, 0.0) / left

    # ------------------------------------------------------------ what it means for us
    def assess(self, tr: Track) -> Threat | None:
        """Who it is to us. None for what is no ship."""
        if tr.kind == "npc_ship":
            return Threat(tr, *(("passive_npc", "its crew never fires") if is_passive_npc(tr.name) else ("hostile_npc", "")))
        if tr.kind == "player_friendly":
            return Threat(tr, "friendly", "")
        if tr.group != "player" or self.pos is None:
            return None
        share, cpa, cpa_s = tr.closing_share(self.pos, self.vel)
        k = hull_class(tr.name)
        why = None
        if tr.kind == "player_infamous":
            why = "red"
        elif tr.infamy > 0:
            why = f"shown {tr.distance:.0f} tiles off: Infamy {tr.infamy} or more"
        elif tr.distance <= CLOSE_R:
            why = f"{tr.distance:.0f} tiles off"
        elif k in CHASER_HULLS and tr.distance <= CHASER_R:
            why = f"a {k} hull {tr.distance:.0f} tiles off"
        elif tr.rows >= 3 and share >= CPA_SHARE and cpa_s <= CPA_S:
            why = f"closing, {cpa_s:.0f} s off"
        return Threat(tr, "evade" if why else "watch", why or "", share, cpa, cpa_s)

    def threats(self) -> list[Threat]:
        return [a for a in map(self.assess, self.tracks.values()) if a is not None]

    def spots(self) -> list[Track]:
        return [t for t in self.tracks.values() if t.kind == "fishing_spot"]

    def to_json(self, now: float) -> dict:
        """The Live page's tracks (viz/src/types.ts BeliefTrack)."""
        out = []
        for tr in self.tracks.values():
            x, y = self._ahead(tr, now)
            carried = Track(tr.id, tr.kind, tr.name, now, tr.seen_t, tr.first_t, x, y, tr.vx, tr.vy, tr.w)
            m, v, a = carried.mean(), tr.velocity(), self.assess(tr)
            top = np.argsort(-tr.w)[:: max(1, len(tr.w) // CLOUD_SENT)][:CLOUD_SENT]
            out.append({
                "id": tr.id, "kind": tr.kind, "name": tr.name, "pos": [round(m[0], 1), round(m[1], 1)],
                "vel": [round(v[0], 2), round(v[1], 2)], "spread": round(carried.spread(), 1),
                "still": round(tr.still_share(), 2), "distance": round(tr.distance), "rows": tr.rows,
                "range_rate": None if tr.range_rate is None else round(tr.range_rate, 1),
                "age_s": round(now - tr.seen_t, 1), "in_view": tr.serial is not None,
                "tier": a.tier if a else None, "why": a.why if a else "", "infamy": tr.infamy,
                "cpa": round(a.cpa) if a and tr.group == "player" else None,
                "cpa_s": round(a.cpa_s) if a and tr.group == "player" else None,
                "cloud": [[int(x[i]), int(y[i])] for i in top if tr.w[i] > 0] if tr.serial is None else [],
            })
        return {"t": round(now, 2), "player_radius": self.player_radius, "other_radius": self.other_radius, "tracks": out}
