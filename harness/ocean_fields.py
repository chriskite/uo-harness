"""Who is where first on the ocean, for getting away from a player ship (docs/FISHING_AI.md §4.4).

On the router's graph of 16-tile blocks of connected water (ocean_nav._Graph) a flood gives the way to sail from one
place to every other, round the land and over the seams: a diagonal block takes as long as a straight one, so each layer
of the flood is one block further. Flooded from every ship after us it says when the first of them has a block under her
guns; flooded from us, only through blocks we get to before that, it is the water we keep out of their guns in. An escape
stays in it as long as there is any, and a way is worth as much as the time it keeps us out of their guns if we sail on
and on: a bay or a fjord ends, however deep it is.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ocean_belief import SPEED_TPS, hull_class
from ocean_nav import COARSE, WRAP_HEIGHT, WRAP_WIDTH, OceanMap, ocean_cheb, ocean_offset

BLOCK_TILES = COARSE * 4
GUN_R = 14.0                      # a hunter this near has caught us (its guns; sim hunters fire from 12)
TOP_TPS = 6.5                     # the fastest a ship goes but for a few seconds (know 11872)
UPGRADED = 1.15                   # how much faster than its class a player's ship may be, [INFERENCE]
UNDER_WAY = 0.8                   # a step slower than this share of its class is no ship at full sail (one going sideways)
OPEN_AHEAD_S = 75.0               # escapes end about this far on; planned again as the picture changes
ENOUGH_S = 240.0                  # out of their guns this long is as good as for ever
DOCKING_S = 12.0                  # the ship lies still this long at the Dockmaster before she is docked, 10 s of it his
                                  # rule in combat (know 11892)
KEEP_DOCK_S = 10.0                # what another dock has to gain over the one we are running for
KEEP_END_S, END_R = 15.0, 96.0    # and another way over open water than to within so many tiles of the last end: turning
                                  # about in front of her costs the gap
FAR_END_S = 15.0                  # a way over open water that ends on the far side (ocean_nav.SOUTH_Y) is worth this much less: no
                                  # dock there to run to next, and the way back. Over the seam it goes where that gains more
SLOWER = 0.95                     # of our speed: one that goes faster is not lost at sea, a turn or a shore lets her close
FAR = np.float32(1e9)
KEPT = 48                         # floods kept: the docks' and the spots' about (360 KB each)


def chase_tps(name: str, step_tps: float = 0.0) -> float:
    """What to expect of a player ship, in tiles a second by the larger axis: her own step (`step_tps`, read in view)
    when she goes at full sail, else her hull's (ocean_belief.SPEED_TPS). How fast she seems from afar is no guide: a
    galleon at 4.6 read as 6.4, and the ship ran for a dock from it."""
    k = hull_class(name)
    if step_tps and step_tps >= UNDER_WAY * SPEED_TPS.get(k or "", TOP_TPS):
        return step_tps
    return min(TOP_TPS, SPEED_TPS[k] * UPGRADED) if k in SPEED_TPS else TOP_TPS


@dataclass(frozen=True)
class Chaser:
    x: float
    y: float
    tps: float                    # tiles a second it may do


@dataclass
class Escape:
    kind: str                     # dock | open
    points: list[tuple[int, int]]  # the way, a point every few blocks, its end last
    margin_s: float               # by how much we are ahead where it is closest; under 0: caught on the way
    eta_s: float
    lasts_s: float = 0.0          # how long it keeps us out of their guns, sailing on past its end
    dock: dict | None = None
    fire_s: float = 0.0           # how long of it we are in their guns' reach


class Waters:
    """Floods over one OceanMap's block graph."""

    def __init__(self, om: OceanMap):
        self.om = om
        self.g = om._graph()
        self._from: dict[tuple[int, bool], np.ndarray] = {}     # (node, `dear`) -> blocks from it to every node, the last KEPT of them
        self._x, self._y = self.g.cx * om.cell, self.g.cy * om.cell
        self._mention = np.zeros(len(self.g.adj), dtype=np.int32)       # `blocks`: each node's last place in a layer
        self._last: tuple[int, np.ndarray] | None = None        # the last plan's own node and its `_theirs`
        self._tie: dict[int, tuple[int, int]] = {}  # node -> a water cell of it

    def node(self, x: float, y: float) -> int:
        """The node a place lies in, or the nearest one within three cells; 0: no water there."""
        cx, cy = self.om.to_cell(x, y)
        n = int(self.g.node_of[cy, cx])
        if n:
            return n
        h, w = self.g.node_of.shape
        box = self.g.node_of[max(0, cy - 3):min(h, cy + 4), max(0, cx - 3):min(w, cx + 4)]
        near = np.argwhere(box)
        if not len(near):
            return 0
        ny, nx = near[np.argmin(np.abs(near - (min(cy, 3), min(cx, 3))).max(axis=1))]
        return int(box[ny, nx])

    def blocks(self, start: int, *, theirs: np.ndarray | None = None, off: np.ndarray | None = None,
               tile_s: float = 0.0, most: int = 100_000, dear: bool = False) -> np.ndarray:
        """Blocks from node `start` to every node (FAR: not to be reached). With `theirs`, only through nodes we get to
        before those seconds are up, `off` tiles from us as the crow flies. `dear`: each on the far side counts twice."""
        adj = self.g.adj
        out = np.full(len(adj), FAR, dtype=np.float32)
        if start == 0:
            return out
        out[0], out[start] = -1, 0                  # (node 0, the padding, is never reached)
        front, n, last = np.array([start]), 0, self._mention
        held = front[:0]                            # far nodes of the layer before, which lead on a layer late
        while (front.size or held.size) and n < most:
            n += 1
            if dear:
                far = self.g.cy[front] >= self.om.far_cy
                front, held = np.concatenate((front[~far], held)), front[far]
            nb = adj[front].ravel()
            nb = nb[out[nb] == FAR]
            if theirs is not None:
                nb = nb[theirs[nb] > np.maximum(off[nb], BLOCK_TILES * (n - 0.5)) * tile_s]
            if not nb.size and not held.size:
                break
            out[nb] = n
            mention = np.arange(nb.size, dtype=np.int32)
            last[nb] = mention
            front = nb[last[nb] == mention]         # each node once, without a sort
        out[0] = FAR
        return out

    def _off(self, x: float, y: float) -> np.ndarray:
        """Tiles from a place to every node's middle as the crow flies, by the larger axis."""
        dx, dy = np.abs(self._x - x), np.abs(self._y - y)
        return np.maximum(np.minimum(dx, np.abs(WRAP_WIDTH - dx)) if self.om.wraps else dx,
                          np.minimum(dy, np.abs(WRAP_HEIGHT - dy)) if self.om.wraps_ns else dy)

    def _theirs(self, start: int, chasers, reach: float = GUN_R) -> np.ndarray:
        """Seconds until the first of `chasers` has each node within `reach`, under her guns."""
        out = np.full(len(self.g.adj), np.inf, dtype=np.float32)
        for c in chasers:
            way, n = self._off(c.x, c.y), self.node(c.x, c.y)
            # (a guess that lies on land, or on a lake, is somewhere near there on our water: as the crow flies, then)
            if n and self.g.comp[n] == self.g.comp[start]:
                way = np.maximum(way, (self.blocks(n) - 1) * BLOCK_TILES)
            out = np.minimum(out, np.maximum(0.0, way - reach) / c.tps)
        self._last = start, out
        return out

    def under_fire(self, pos, legs, tile_s: float) -> tuple[float, float]:
        """(seconds of sailing `legs` from `pos` under the guns of the last plan's chasers, minus the seconds we are ahead
        of them where that is least): of two routes the lesser is the better."""
        start, theirs = self._last
        a, t, fire, lead = (float(pos[0]), float(pos[1])), 0.0, 0.0, np.inf
        for b in legs:
            dx, dy = ocean_offset(a, b, self.om.wraps)
            n = max(1, int(max(abs(dx), abs(dy)) // 8))
            step = max(abs(dx), abs(dy)) / n * tile_s
            for i in range(1, n + 1):
                t += step
                k = self.node(*self.om.place(a[0] + dx * i / n, a[1] + dy * i / n))
                if k not in (0, start):
                    lead = min(lead, float(theirs[k]) - t)
                    fire += step * bool(theirs[k] < t)
            a = (float(b[0]), float(b[1]))
        return fire, -lead

    def _down(self, n: int, blocks: np.ndarray, theirs: np.ndarray) -> list[int]:
        """Nodes from `n` to where `blocks` are counted from, each a block nearer: of several the one they reach last."""
        way = [n]
        while blocks[n] > 0:
            nb = self.g.adj[n]
            nb = nb[(nb != 0) & (blocks[nb] == blocks[n] - 1)]
            n = int(nb[np.argmax(theirs[nb])])
            way.append(n)
        return way

    def _points(self, way: list[int], every: int = 5) -> list[tuple[int, int]]:
        picks = [*way[every::every], way[-1]] if len(way) > 1 else way
        out = []
        for n in picks:
            at = self._at(n)
            if not out or ocean_cheb(out[-1], at) > BLOCK_TILES:
                out.append(at)
        return out

    def _at(self, n: int) -> tuple[int, int]:
        """The deepest water of a node."""
        cell = self._tie.get(n)
        if cell is None:
            bx, by = int(self.g.cx[n] // COARSE) * COARSE, int(self.g.cy[n] // COARSE) * COARSE
            here = self.g.node_of[by:by + COARSE, bx:bx + COARSE] == n
            deep = np.where(here, self.om.clearance[by:by + COARSE, bx:bx + COARSE], 0)
            dy, dx = np.unravel_index(int(np.argmax(deep)), deep.shape)
            cell = self._tie[n] = self.om.to_world(bx + int(dx), by + int(dy))
        return cell

    def _flood(self, n: int, dear: bool = False) -> np.ndarray:
        """Blocks from everywhere to node `n`, kept: for the places asked about again, a dock or a spot."""
        flood = self._from.pop((n, dear), None)
        if flood is None:
            flood = self.blocks(n, dear=dear)
            while len(self._from) >= KEPT:
                del self._from[next(iter(self._from))]
        self._from[n, dear] = flood
        return flood

    def sail_s(self, a, b, tile_s: float, dear: bool = False) -> float:
        """Seconds from place `a` to `b` round the land; inf: no way. `b`'s flood is kept: give the place that stays. `dear`:
        by the way a route takes that prices the far side at twice its length (loop_ocean.UNFISHED_COST), and at that price."""
        way = float(self._flood(self.node(*b), dear)[self.node(*a)])
        if way >= FAR:
            return float("inf")
        # (the blocks say nothing of where in them the two lie: a block less than that is no detour)
        return max(ocean_cheb(a, b), (way - 1) * BLOCK_TILES) * tile_s

    # ------------------------------------------------------------ the two ways out
    def flee(self, pos, chasers, docks, *, tile_s: float, avoid=(), on: Escape | None = None) -> Escape | None:
        """Open water from ships slower than ours, where we outlast them there; else the dock with the least fire on the
        way, where the ship is docked and all is safe. However long that way is: asking for a hull good for the fire on it,
        and running for open water otherwise, lost half as many ships again (docs/FISHING_AI.md, Phase 4). `on`: the flight
        we are on."""
        slower = all(c.tps * tile_s <= SLOWER for c in chasers)
        away = self.open_water(pos, chasers, tile_s=tile_s, avoid=avoid, on=on)
        if slower and (away is None or away.lasts_s < ENOUGH_S) and any(ocean_cheb(pos, (c.x, c.y)) <= GUN_R + BLOCK_TILES for c in chasers):
            # under the guns of a slower ship already there is no water we have to ourselves, but what is away from her: each
            # second of it is a gain, where a dock is a minute under fire (live 2027-01-01 21:14:25; user: open water from slow ones)
            away = self.open_water(pos, chasers, tile_s=tile_s, avoid=avoid, on=on, gun_r=0.0) or away
        if away is not None and away.lasts_s >= ENOUGH_S and slower:
            return away
        return self.harbour(pos, chasers, docks, tile_s=tile_s, on=on) or away

    def harbour(self, pos, chasers, docks, *, tile_s: float, on: Escape | None = None) -> Escape | None:
        """The dock we get to with the least time under fire, the nearer the better. `docks`: (record, berth). The way
        keeps out of their guns as long as it can and is the shortest from there on: a ship that has caught one no faster
        than she is stays alongside."""
        start = self.node(*pos)
        if start == 0:
            return None
        theirs, off, block_s = self._theirs(start, chasers), self._off(*pos), BLOCK_TILES * tile_s
        ours = self.blocks(start, theirs=theirs, off=off, tile_s=tile_s)
        got = np.flatnonzero(ours < FAR)
        best, pick = np.inf, None
        for dock, berth in sorted(docks, key=lambda d: ocean_cheb(pos, d[1])):
            kept = KEEP_DOCK_S if on is not None and dock is on.dock else 0.0
            if 0.2 * tile_s * ocean_cheb(pos, berth) - kept >= best:
                continue
            n = self.node(*berth)
            if n == 0 or self.g.comp[n] != self.g.comp[start]:
                continue
            left = self._flood(n)
            # from each block of ours: the rest of the way under fire, and the docking
            fire = np.where(left[got] > 0, left[got] * block_s + DOCKING_S,
                            np.maximum(0.0, DOCKING_S - (theirs[n] - max(off[n], ours[n] * BLOCK_TILES) * tile_s)))
            s = fire + 0.2 * (ours[got] + left[got]) * block_s - kept
            i = int(np.argmin(s))
            if s[i] < best:
                best, pick = float(s[i]), (dock, berth, left, int(got[i]))
        if pick is None:
            return None
        dock, berth, left, out = pick
        way = self._down(out, ours, theirs)[::-1] + self._down(out, left, theirs)[1:]
        lead = self._lead(way, theirs, off, tile_s)
        return Escape("dock", [*self._points(way)[:-1], (int(berth[0]), int(berth[1]))], float(lead.min()),
                      max(len(way) - 1, 0) * block_s, dock=dock, fire_s=block_s * int(np.count_nonzero(lead < 0)))

    @staticmethod
    def _lead(way: list[int], theirs: np.ndarray, off: np.ndarray, tile_s: float) -> np.ndarray:
        """Seconds we are ahead of their guns at each node of a way but the one we lie in, which is no race."""
        if len(way) == 1:
            return theirs[way]
        on = np.array(way[1:])
        return theirs[on] - np.maximum(off[on], BLOCK_TILES * (np.arange(1, len(way)) - 0.5)) * tile_s

    def open_water(self, pos, chasers, *, tile_s: float, avoid=(), on: Escape | None = None, gun_r: float = GUN_R) -> Escape | None:
        """The way to where we stay ahead longest with the most of our own water beyond. `avoid`: (x, y, radius) of
        other ships to keep clear of at its end. None: nowhere we are first."""
        start = self.node(*pos)
        if start == 0:
            return None
        theirs, off, block_s = self._theirs(start, chasers, gun_r), self._off(*pos), BLOCK_TILES * tile_s
        reach = self.blocks(start, theirs=theirs, off=off, tile_s=tile_s, most=int(ENOUGH_S / block_s) + 1)
        got = np.flatnonzero(reach < FAR)
        if len(got) < 2:
            return None
        # how long we last through each block: till they are there, or through the best block farther on
        lasts = np.zeros(len(reach), dtype=np.float32)
        lasts[got] = np.minimum(theirs[got], ENOUGH_S)
        by_layer = got[np.argsort(-reach[got], kind="stable")]
        cuts = np.flatnonzero(np.diff(reach[by_layer])) + 1
        for layer in np.split(by_layer, cuts)[1:]:
            nb = self.g.adj[layer]
            beyond = np.where((nb != 0) & (reach[nb] == reach[layer][:, None] + 1), lasts[nb], 0.0).max(axis=1)
            lasts[layer] = np.maximum(lasts[layer], beyond)
        # the end: about OPEN_AHEAD_S on, or as far as there is
        k = min(float(reach[got].max()), max(1.0, OPEN_AHEAD_S // block_s))
        ends = got[reach[got] == k]
        ahead = theirs[ends] - k * block_s
        score = lasts[ends] + 0.5 * np.minimum(ahead, 40.0) + 0.1 * self.g.best[ends]
        score -= FAR_END_S * (self.g.cy[ends] >= self.om.far_cy)
        for x, y, r in avoid:
            score -= 40.0 * (self._off(x, y)[ends] < r)
        if on is not None and on.kind == "open":
            score += KEEP_END_S * (self._off(*on.points[-1])[ends] <= END_R)
        best = None
        for i in np.argsort(-score)[:12]:
            n = int(ends[i])
            way = self._down(n, reach, theirs)[::-1]
            margin = float(self._lead(way, theirs, off, tile_s).min())
            s = float(score[i]) + min(margin, 20.0)
            if best is None or s > best[0]:
                best = s, Escape("open", self._points(way), margin, k * block_s, float(lasts[n]))
        return best[1]
