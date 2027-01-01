"""Who is where first on the ocean, for getting away from a player ship (docs/FISHING_AI.md §4.4).

On the router's graph of 16-tile blocks of connected water (ocean_nav._Graph) a flood gives the seconds to sail from one
place to every other, round the land and over the seam: a diagonal block takes as long as a straight one, so each layer
of the flood is one block further. Flooded from us and from every ship after us, each at its own speed, it splits the
ocean into water we reach first and water they do. An escape stays in ours the whole way. A way is worth as much as the
time it keeps us out of their guns if we sail on and on: a bay or a fjord ends, however deep it is.
"""
from __future__ import annotations

from dataclasses import dataclass

import numpy as np

from ocean_belief import SPEED_TPS, hull_class
from ocean_nav import COARSE, WRAP_WIDTH, OceanMap, ocean_cheb

BLOCK_TILES = COARSE * 4
GUN_R = 14.0                      # a hunter this near has caught us (its guns; sim hunters fire from 12)
TOP_TPS = 6.5                     # the fastest a ship goes but for a few seconds (know 11872)
UPGRADED = 1.15                   # how much faster than its class a player's ship may be, [INFERENCE]
OPEN_AHEAD_S = 75.0               # escapes end about this far on; planned again as the picture changes
ENOUGH_S = 240.0                  # out of their guns this long is as good as for ever
FAR = np.float32(1e9)
KEPT = 48                         # floods kept: the docks' and the spots' about (220 KB each)


def chase_tps(name: str, seen_tps: float = 0.0) -> float:
    """What to expect of a player ship by its hull (ocean_belief.SPEED_TPS), or faster when it was seen to be."""
    k = hull_class(name)
    return min(TOP_TPS, max(SPEED_TPS[k] * UPGRADED, seen_tps)) if k in SPEED_TPS else TOP_TPS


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
        self._from: dict[int, np.ndarray] = {}      # node -> blocks from it to every node, the last KEPT of them
        self._tie: dict[int, tuple[int, int]] = {}  # node -> a water cell of it

    def node(self, x: float, y: float) -> int:
        """The node a place lies in, or the nearest one within two cells; 0: no water there."""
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

    def blocks(self, start: int, allowed: np.ndarray | None = None, most: int = 100_000) -> np.ndarray:
        """Blocks from node `start` to every node (FAR: not to be reached), through `allowed` nodes only."""
        adj = self.g.adj
        out = np.full(len(adj), FAR, dtype=np.float32)
        if start == 0:
            return out
        out[start] = 0
        front, n = np.array([start]), 0
        while front.size and n < most:
            n += 1
            nb = adj[front].ravel()
            nb = nb[nb != 0]
            nb = nb[out[nb] == FAR]
            if allowed is not None:
                nb = nb[allowed[nb]]
            if not nb.size:
                break
            out[nb] = n
            front = np.unique(nb)
        return out

    def _race(self, pos, chasers, tile_s: float) -> tuple[np.ndarray, np.ndarray]:
        """(seconds for us to every node, seconds we are ahead of the first of them there)."""
        ours = self.blocks(self.node(*pos)) * (BLOCK_TILES * tile_s)
        ahead = np.full(len(ours), np.inf, dtype=np.float32)
        for c in chasers:
            n = self.node(c.x, c.y)
            if n:
                way = self.blocks(n) * BLOCK_TILES
            else:                                   # a guess that lies on land: as the crow flies, then
                cell, wide = self.om.cell, WRAP_WIDTH if self.om.wraps else np.inf
                dx = np.abs(self.g.cx * cell - c.x)
                way = np.maximum(np.minimum(dx, np.abs(wide - dx)), np.abs(self.g.cy * cell - c.y))
            theirs = np.maximum(0.0, way - GUN_R) / c.tps
            ahead = np.minimum(ahead, theirs - ours)
        return ours, ahead

    def _way(self, start: int, ours: np.ndarray, end: int) -> list[int]:
        """Nodes from `start` to `end`, each a block nearer to us than the next."""
        way, n = [end], end
        while n != start:
            nb = self.g.adj[n]
            nb = nb[nb != 0]
            best = nb[np.argmin(ours[nb])]
            if ours[best] >= ours[n]:
                break
            n = int(best)
            way.append(n)
        return way[::-1]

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

    def sail_s(self, a, b, tile_s: float) -> float:
        """Seconds from place `a` to `b` round the land; inf: no way. `b`'s flood is kept: give the place that stays."""
        n = self.node(*b)
        flood = self._from.pop(n, None)
        if flood is None:
            flood = self.blocks(n)
            while len(self._from) >= KEPT:
                del self._from[next(iter(self._from))]
        self._from[n] = flood
        way = float(flood[self.node(*a)])
        if way >= FAR:
            return float("inf")
        # (the blocks say nothing of where in them the two lie: a block less than that is no detour)
        return max(ocean_cheb(a, b), (way - 1) * BLOCK_TILES) * tile_s

    # ------------------------------------------------------------ the two ways out
    def flee(self, pos, chasers, docks, *, tile_s: float, avoid=()) -> Escape | None:
        """Open water where we outlast them there; else the dock with the least fire on the way, where the ship is docked
        and all is safe. However long that way is: of 200 hunted voyages in the simulator 19 lost the ship so, 30 where the
        hull had to be good for the fire on it and the ship ran for open water otherwise."""
        away = self.open_water(pos, chasers, tile_s=tile_s, avoid=avoid)
        if away is not None and away.lasts_s >= ENOUGH_S:
            return away
        return self.harbour(pos, chasers, docks, tile_s=tile_s) or away

    def harbour(self, pos, chasers, docks, *, tile_s: float) -> Escape | None:
        """The dock we get to with the least time under fire, the nearer the better. `docks`: (record, berth)."""
        ours, ahead = self._race(pos, chasers, tile_s)
        start, best = self.node(*pos), None
        block_s = BLOCK_TILES * tile_s
        for dock, berth in docks:
            n = self.node(*berth)
            if n == 0 or ours[n] >= 1e8 or (best is not None and 0.2 * ours[n] >= best[0]):
                continue
            way = self._way(start, ours, n)
            # (the block we lie in is no race: whoever is near is ahead there by its guns' reach)
            lead = ahead[way[1:]] if len(way) > 1 else ahead[[n]]
            fire = block_s * int(np.count_nonzero(lead < 0))
            s = fire + 0.2 * float(ours[n])
            if best is None or s < best[0]:
                best = s, Escape("dock", [*self._points(way)[:-1], (int(berth[0]), int(berth[1]))], float(lead.min()),
                                 float(ours[n]), dock=dock, fire_s=fire)
        return best[1] if best is not None else None

    def open_water(self, pos, chasers, *, tile_s: float, avoid=()) -> Escape | None:
        """The way to where we stay ahead longest with the most of our own water beyond. `avoid`: (x, y, radius) of
        other ships to keep clear of at its end. None: nowhere we are first."""
        ours, ahead = self._race(pos, chasers, tile_s)
        start = self.node(*pos)
        if start == 0:
            return None
        block_s = BLOCK_TILES * tile_s
        mine = (ahead > 0) & (ours < 1e8)
        mine[start] = True
        reach = self.blocks(start, allowed=mine, most=int(ENOUGH_S / block_s) + 1)
        got = np.flatnonzero(reach < FAR)
        if len(got) < 2:
            return None
        # how long we last through each block: till they are there, or through the best block farther on
        lasts = np.zeros(len(reach), dtype=np.float32)
        lasts[got] = np.minimum(ours[got] + ahead[got], ENOUGH_S)
        by_layer = got[np.argsort(-reach[got], kind="stable")]
        cuts = np.flatnonzero(np.diff(reach[by_layer])) + 1
        for layer in np.split(by_layer, cuts)[1:]:
            nb = self.g.adj[layer]
            on = np.where((nb != 0) & (reach[nb] == reach[layer][:, None] + 1), lasts[nb], 0.0).max(axis=1)
            lasts[layer] = np.maximum(lasts[layer], on)
        # the end: about OPEN_AHEAD_S on, or as far as there is
        k = min(float(reach[got].max()), max(1.0, OPEN_AHEAD_S // block_s))
        ends = got[reach[got] == k]
        score = lasts[ends] + 0.5 * np.minimum(ahead[ends], 40.0) + 0.1 * self.g.best[ends]
        for x, y, r in avoid:
            bx, by = self.g.cx[ends] * self.om.cell, self.g.cy[ends] * self.om.cell
            score -= 40.0 * (np.maximum(np.abs(bx - x), np.abs(by - y)) < r)
        best = None
        for i in np.argsort(-score)[:12]:
            n = int(ends[i])
            way = self._way(start, reach, n)
            margin = float(np.min(ahead[way[1:]]))
            s = float(score[i]) + min(margin, 20.0)
            if best is None or s > best[0]:
                best = s, Escape("open", self._points(way), margin, float(ours[n]), float(lasts[n]))
        return best[1]
