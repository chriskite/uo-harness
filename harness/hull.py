"""Where a ship's hull fits: its tiles (the client's multi.mul) against open water, other hulls and Fishing Spot props.

These are the server's own collision rules as far as the captures can tell: over 49,731 live steps our hull never lay
over another hull or a spot's props and lay on land twice (docs/NOTES.md "The ocean simulator: what its numbers come
from"). A blocked ship gets no message, so working it out beats bumping into things.
"""
from __future__ import annotations

import heapq
import math

import numpy as np

import uomap
from ocean_nav import DIR_DELTAS, WRAP_EAST_X, WRAP_WEST_X, WRAP_WIDTH, OceanMap, wrap_dx

SHIP_MULTI_MAX = 0x60             # ship multis lie below this graphic (stilt houses and the rest above)
NEAR_TILES = 48                   # hulls and props farther from our ship than this are left out
ROOM_MAX = 8                      # tiles ahead `room` looks
AHEAD_S, ASTERN_S = 0.172, 0.332  # seconds a tile: the bow's three directions, and the other five
TURN_S = 1.0                      # seconds a quarter turn costs `thread`: stopped first, 0.55 s, then off again
THREAD_MAX = 20_000               # (place, facing) states `thread` may visit (~60 ms)

_HULLS: dict[int, frozenset] = {}


def hull_tiles(multi_id: int) -> frozenset:
    """The (dx, dy) tiles ship multi `multi_id` covers around its own tile (the client's multi.mul, read once). Its
    drawn pieces leave out the mast, the hatch and the boarding planks (items of their own): every row and column is
    filled between its ends."""
    hull = _HULLS.get(multi_id)
    if hull is None:
        tiles = {(dx, dy) for dx, dy, _dz, _g in uomap.multi_components(multi_id)}
        for axis in (0, 1):
            ends: dict[int, tuple[int, int]] = {}
            for t in tiles:
                lo, hi = ends.get(t[axis], (t[1 - axis], t[1 - axis]))
                ends[t[axis]] = min(lo, t[1 - axis]), max(hi, t[1 - axis])
            tiles |= {(k, v) if axis == 0 else (v, k) for k, (lo, hi) in ends.items() for v in range(lo, hi + 1)}
        hull = _HULLS[multi_id] = frozenset(tiles)
    return hull


def other_ship_hulls(world: dict, me: int, own_ship_serial: int | None) -> list[tuple[int, int, frozenset]]:
    """(x, y, hull tiles) of every ship in the world model but ours: the 0xF3 multis, also one that has sent no
    0xF6 yet and so has no passenger list. Ours is `own_ship_serial`, else the ship that carries `me`, else the
    one whose hull is under us. One pass over the world's items."""
    boats = world.get("boats") or {}
    s = world.get("self") or {}
    mk = f"0x{me:08X}"
    ok = f"0x{own_ship_serial:08X}" if own_ship_serial is not None else None
    out: list[tuple[int, int, frozenset]] = []
    for k, it in (world.get("items") or {}).items():
        g = it.get("graphic")
        if it.get("data_type") != 2 or g is None or g >= SHIP_MULTI_MAX:
            continue
        b = boats.get(k)
        x, y = (b or it).get("x"), (b or it).get("y")
        if x is None or y is None:
            continue
        hull = hull_tiles(g)
        if k == ok or (ok is None and ((b is not None and mk in (b.get("passengers") or ()))
                                       or ((s.get("x") or 0) - x, (s.get("y") or 0) - y) in hull)):
            continue
        out.append((x, y, hull))
    return out


class HullRoom:
    """Our ship's room to move and turn, from one reading of the world."""

    def __init__(self, om: OceanMap, multi: int, pos: tuple[int, int], hulls, props=()):
        """`multi`: our ship's graphic, any facing. `hulls`: `other_ship_hulls`. `props`: tiles of things in the water."""
        self.om = om
        self.multi = multi & ~3
        self.pos = pos
        self._mask: np.ndarray | None = None
        # the solid tiles, as offsets from `pos` the short way round the ocean
        self.solid: set[tuple[int, int]] = set()
        for x, y, tiles in hulls:
            self.block(x, y, tiles)
        for x, y in props:
            ox, oy = int(wrap_dx(pos[0], x)), int(y - pos[1])
            if max(abs(ox), abs(oy)) <= NEAR_TILES:
                self.solid.add((ox, oy))

    def block(self, x: int, y: int, tiles) -> None:
        """`tiles` round (x, y) are solid too (before the first `fits`)."""
        ox, oy = int(wrap_dx(self.pos[0], x)), int(y - self.pos[1])
        if max(abs(ox), abs(oy)) <= NEAR_TILES:
            self.solid.update((ox + dx, oy + dy) for dx, dy in tiles)

    def fits(self, dx: int, dy: int, facing: int) -> bool:
        """Whether the hull, facing `facing`, can lie `(dx, dy)` tiles from `pos`."""
        tiles = hull_tiles(self.multi + ((facing & 6) >> 1))
        if self.solid and any((dx + a, dy + b) in self.solid for a, b in tiles):
            return False
        x, y = self.pos[0] + dx, self.pos[1] + dy
        if self.om.clearance_tiles(x, y) >= 12:
            return True
        water = self.om.tiles
        h, w = water.shape
        for a, b in tiles:
            tx, ty = x + a, y + b
            if tx >= WRAP_EAST_X:
                tx -= WRAP_WIDTH
            elif tx < WRAP_WEST_X - 2 and self.om.wraps:
                tx += WRAP_WIDTH
            if not (0 <= tx < w and 0 <= ty < h and water[ty, tx]):
                return False
        return True

    def room(self, facing: int, d: int, most: int = ROOM_MAX) -> int:
        """Tiles the ship can sail in world direction `d` keeping its facing, up to `most`."""
        dx, dy = DIR_DELTAS[d & 7]
        for n in range(1, most + 1):
            if not self.fits(dx * n, dy * n, facing):
                return n - 1
        return most

    def free(self) -> np.ndarray:
        """`fits` for every place within NEAR_TILES and each facing: [facing / 2, dy + NEAR_TILES, dx + NEAR_TILES]."""
        if self._mask is None:
            self._mask = self._free()
        return self._mask

    def _free(self) -> np.ndarray:
        reach = 12                                  # past the longest hull's end
        r = NEAR_TILES + reach
        n = 2 * r + 1
        water = self.om.tiles
        h, w = water.shape
        ys, xs = np.arange(self.pos[1] - r, self.pos[1] + r + 1), np.arange(self.pos[0] - r, self.pos[0] + r + 1)
        if self.om.wraps:
            xs = np.where(xs >= WRAP_EAST_X, xs - WRAP_WIDTH, np.where(xs < WRAP_WEST_X - 2, xs + WRAP_WIDTH, xs))
        inside = ((ys >= 0) & (ys < h))[:, None] & ((xs >= 0) & (xs < w))[None, :]
        bad = ~(water[np.ix_(np.clip(ys, 0, h - 1), np.clip(xs, 0, w - 1))] & inside)
        for dx, dy in self.solid:
            if abs(dx) <= r and abs(dy) <= r:
                bad[dy + r, dx + r] = True
        m = 2 * NEAR_TILES + 1
        out = np.ones((4, m, m), dtype=np.bool_)
        for f in range(4):
            for a, b in hull_tiles(self.multi + f):
                out[f] &= ~bad[reach + b:reach + b + m, reach + a:reach + a + m]
        assert n == m + 2 * reach
        return out

    def thread(self, facing: int, goal: tuple[float, float], reach: float = 3.0, *,
               slow: float = 1.0) -> list[tuple[int, int, int]] | None:
        """The quickest way for the hull to within `reach` tiles of `goal`, a tile or a quarter turn a step: the
        (x, y, facing) after each, or None. For water too tight for the 4-tile route alone: between pilings, past a
        ship in a cove's mouth. `slow`: how many times as long as AHEAD_S and ASTERN_S a tile takes."""
        gx, gy = wrap_dx(self.pos[0], goal[0]), goal[1] - self.pos[1]
        if max(abs(gx), abs(gy)) > NEAR_TILES - 2:
            return None
        free = self.free()
        ahead_s, astern_s = AHEAD_S * slow, ASTERN_S * slow
        o, size = NEAR_TILES, 2 * NEAR_TILES + 1
        start = (0, 0, (facing & 6) >> 1)
        cost = {start: 0.0}
        came: dict[tuple, tuple] = {}
        heap = [(math.hypot(gx, gy) * ahead_s, 0.0, start)]
        end = None
        while heap and len(came) < THREAD_MAX:
            _, c, s = heapq.heappop(heap)
            if c > cost[s]:
                continue
            x, y, f = s
            if math.hypot(gx - x, gy - y) <= reach:
                end = s
                break
            steps = [((x + DIR_DELTAS[d][0], y + DIR_DELTAS[d][1], f), ahead_s if (d - 2 * f) % 8 in (0, 1, 7) else astern_s)
                     for d in range(8)]
            steps += [((x, y, (f + 1) % 4), TURN_S), ((x, y, (f - 1) % 4), TURN_S)]
            for t, dc in steps:
                if not (0 <= t[0] + o < size and 0 <= t[1] + o < size) or not free[t[2], t[1] + o, t[0] + o]:
                    continue
                nc = c + dc
                if nc < cost.get(t, math.inf):
                    cost[t], came[t] = nc, s
                    heapq.heappush(heap, (nc + math.hypot(gx - t[0], gy - t[1]) * ahead_s, nc, t))
        if end is None:
            return None
        path = []
        while end != start:
            path.append(end)
            end = came[end]
        path.reverse()
        out = []
        for dx, dy, f in path:
            x = self.pos[0] + dx
            if self.om.wraps:
                x = x - WRAP_WIDTH if x >= WRAP_EAST_X else x + WRAP_WIDTH if x < WRAP_WEST_X - 2 else x
            out.append((x, self.pos[1] + dy, 2 * f))
        return out

    def can_turn(self, facing: int, to: int, drift: int | None = None) -> bool:
        """Whether the hull can come round to facing `to`. `drift`: the world direction it is under way in; a turn
        takes 0.55 s and the ship sails on meanwhile, up to 4 tiles."""
        if not self.fits(0, 0, to):
            return False
        if drift is None:
            return True
        dx, dy = DIR_DELTAS[drift & 7]
        return all(self.fits(dx * n, dy * n, to) for n in (2, 4))
