"""Ocean navigability grid, East-West wrap A* router, ship avoidance & patrol (docs/FISHING_LOOP.md §3.1).

Built on Outlands' read-only `map0.uoo` + tiledata (`harness/uomap.py`). Samples the entire
playable ocean (x in [0, 4736), y in [0, 4128)) at 4x4-tile resolution, accounts for both
ocean land tiles (WET, z=-5) and bay/pier water statics (WET, z=-5) minus blocking statics
(piers, rocks, pilings), and caches the uint8 Chebyshev shore-clearance grid in `logs/` so
subsequent loads take ~15 ms.

East-West ocean wrap: verified live in session 20261230_181501 (4699 -> 31 at y=325,
width ~4668 tiles). Shortest deltas, A* heuristics, and seam edges all wrap transparently.
"""
from __future__ import annotations

import heapq
import math
import os
from dataclasses import dataclass

import numpy as np

import uomap

CELL = 4                          # tiles per nav cell (4x4 = 16 tiles)
OCEAN_X_MAX = 4736                # 592 * 8 (east water edge ends at x=4733)
OCEAN_Y_MAX = 4128                # 516 * 8 (covers Winter Harbor y=108 through Tidal Tomb y=3727+)
WRAP_WEST_X = 32                  # verified live wrap landing x=31
WRAP_EAST_X = 4700                # verified live wrap trigger x=4699
WRAP_WIDTH = WRAP_EAST_X - WRAP_WEST_X   # 4668 tiles
WRAP_THRESHOLD = WRAP_WIDTH // 2         # 2334 tiles

CLEARANCE_CAP = 63                # max stored clearance in cells (63 * 4 = 252 tiles)
CACHE_VERSION = 1

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_CACHE = os.path.join(ROOT, "logs", "ocean_grid_f0.npz")

# 8-way neighbor deltas in compass order (0=N, 1=NE, ..., 7=NW)
DIR_DELTAS = (
    (0, -1), (1, -1), (1, 0), (1, 1),
    (0, 1), (-1, 1), (-1, 0), (-1, -1),
)
_SQRT2 = math.sqrt(2.0)


@dataclass(frozen=True)
class Hazard:
    """Dynamic ocean repulsion zone (NPC ship, player ship, or temporary blocked spot)."""
    x: float
    y: float
    radius: float                 # tiles
    weight: float = 30.0          # extra cost per cell inside radius (peak at center)
    hard: bool = False            # if True, cells inside radius are impassable (except near start)
    kind: str = "npc_ship"


def wrap_dx(x0: float, x1: float, allow_wrap: bool = True) -> float:
    """Shortest signed X delta from x0 to x1, accounting for East-West ocean wrap."""
    dx = x1 - x0
    if allow_wrap:
        if dx > WRAP_THRESHOLD:
            dx -= WRAP_WIDTH
        elif dx < -WRAP_THRESHOLD:
            dx += WRAP_WIDTH
    return dx


def ocean_dist(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> float:
    """Shortest Euclidean tile distance between two ocean points."""
    return math.hypot(wrap_dx(a[0], b[0], allow_wrap), b[1] - a[1])


def ocean_dir(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> int:
    """Shortest 8-way compass direction (0=N..7=NW) from `a` to `b`."""
    dx = wrap_dx(a[0], b[0], allow_wrap)
    dy = b[1] - a[1]
    if dx == 0 and dy == 0:
        return 0
    deg = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
    return int((deg + 22.5) // 45.0) % 8


def _chebyshev_clearance(sailable: np.ndarray, cap: int = CLEARANCE_CAP) -> np.ndarray:
    """Exact Chebyshev distance (in cells, capped at `cap`) to nearest non-sailable cell.
    Two-pass O(H*W) DP over the boolean grid (top-left -> bottom-right, then reverse)."""
    h, w = sailable.shape
    dist = np.where(sailable, cap, 0).astype(np.uint8)
    # Border rows are treated as boundaries (top/bottom edges of ocean)
    dist[0, :] = np.minimum(dist[0, :], 1)
    dist[-1, :] = np.minimum(dist[-1, :], 1)
    # Forward pass
    for y in range(1, h):
        row = dist[y]
        prev = dist[y - 1]
        # min with north, NW, NE
        np.minimum(row, prev + 1, out=row)
        np.minimum(row[1:], prev[:-1] + 1, out=row[1:])
        np.minimum(row[:-1], prev[1:] + 1, out=row[:-1])
        # Propagate west -> east along row (pure Python only where needed? vectorized via roll?
        # Left-to-right scan on 1D is fast with a tight loop over small cap, or 1D pass).
        # Using a bounded pass of `cap` shifts is slow; row-wise min with left neighbor is exact
        # in one sweep — do it via fast list/array view only on rows that contain obstacles!
        if row.min() < cap:
            cur = row.tolist()
            for x in range(1, w):
                v = cur[x - 1] + 1
                if v < cur[x]:
                    cur[x] = v
            row[:] = cur
    # Backward pass
    for y in range(h - 2, -1, -1):
        row = dist[y]
        nxt = dist[y + 1]
        np.minimum(row, nxt + 1, out=row)
        np.minimum(row[1:], nxt[:-1] + 1, out=row[1:])
        np.minimum(row[:-1], nxt[1:] + 1, out=row[:-1])
        if row.min() < cap:
            cur = row.tolist()
            for x in range(w - 2, -1, -1):
                v = cur[x + 1] + 1
                if v < cur[x]:
                    cur[x] = v
            row[:] = cur
    return dist


def build_clearance_grid(root: str | None = None, cache_path: str | None = DEFAULT_CACHE) -> np.ndarray:
    """Load or build the 4x4-tile Chebyshev shore-clearance grid for facet 0 (`map0.uoo`)."""
    root = root or uomap.INSTALL
    map_file = os.path.join(root, "map0.uoo")
    st = os.stat(map_file)
    sig = (CACHE_VERSION, int(st.st_size), int(st.st_mtime), CELL, OCEAN_X_MAX, OCEAN_Y_MAX)

    if cache_path and os.path.exists(cache_path):
        try:
            z = np.load(cache_path)
            if tuple(int(v) for v in z["sig"]) == sig:
                return z["clearance"].astype(np.uint8, copy=False)
        except Exception:
            pass

    m = uomap.UoMap(0, root)
    try:
        td = m.tiledata
        wet_land = np.zeros(max(16384, td.land_count), dtype=np.bool_)
        for lid in range(td.land_count):
            lt = td.land(lid)
            if lt is not None and (lt.flags & uomap.WET):
                wet_land[lid] = True

        w_blk = OCEAN_X_MAX // 8
        h_blk = OCEAN_Y_MAX // 8
        ids, zs = m.land_rows(0, h_blk)
        ids = ids[:, :OCEAN_X_MAX]
        zs = zs[:, :OCEAN_X_MAX]
        water = (zs == -5) & wet_land[np.minimum(ids, len(wet_land) - 1)]

        sx, sy, sz, sg, _ = m.statics_rows(0, h_blk)
        in_x = sx < OCEAN_X_MAX
        sx, sy, sz, sg = sx[in_x], sy[in_x], sz[in_x], sg[in_x]
        g_wet = []
        g_block = []
        for g in np.unique(sg):
            gi = int(g)
            it = td.item(gi)
            if it is None:
                continue
            if it.flags & uomap.WET:
                g_wet.append(gi)
            elif it.flags & (uomap.IMPASSABLE | uomap.SURFACE | uomap.WALL | uomap.BRIDGE):
                g_block.append(gi)
        if g_wet:
            is_wet = np.isin(sg, g_wet) & (sz == -5)
            water[sy[is_wet], sx[is_wet]] = True
        if g_block:
            is_blk = np.isin(sg, g_block) & (sz >= -10) & (sz <= 20)
            water[sy[is_blk], sx[is_blk]] = False

        cell_h = OCEAN_Y_MAX // CELL
        cell_w = OCEAN_X_MAX // CELL
        sailable = water.reshape(cell_h, CELL, cell_w, CELL).all(axis=(1, 3))
        clearance = _chebyshev_clearance(sailable)
    finally:
        m.close()

    if cache_path:
        try:
            os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
            tmp = cache_path + f".tmp.{os.getpid()}.npz"
            np.savez_compressed(tmp, clearance=clearance, sig=np.array(sig, dtype=np.int64))
            os.replace(tmp, cache_path)
        except OSError:
            pass
    return clearance


class OceanMap:
    """Ocean navigability query & A* router over a 4x4-tile shore-clearance grid."""

    def __init__(self, clearance: np.ndarray, *, cell: int = CELL,
                 wrap_west_x: int = WRAP_WEST_X, wrap_east_x: int = WRAP_EAST_X):
        self.clearance = clearance
        self.h, self.w = clearance.shape
        self.cell = cell
        self.wrap_west_cx = max(0, min(self.w - 1, wrap_west_x // cell))
        self.wrap_east_cx = max(0, min(self.w - 1, wrap_east_x // cell))
        self.wrap_width_cells = max(1, self.wrap_east_cx - self.wrap_west_cx)

    @classmethod
    def load(cls, root: str | None = None, cache_path: str | None = DEFAULT_CACHE) -> "OceanMap":
        return cls(build_clearance_grid(root=root, cache_path=cache_path))

    @classmethod
    def from_sailable(cls, sailable: np.ndarray, *, cell: int = CELL,
                      wrap_west_x: int = 0, wrap_east_x: int | None = None) -> "OceanMap":
        """Build directly from a boolean cell grid (offline synthetic tests)."""
        cl = _chebyshev_clearance(np.asarray(sailable, dtype=np.bool_))
        if wrap_east_x is None:
            wrap_east_x = (cl.shape[1] - 1) * cell
        return cls(cl, cell=cell, wrap_west_x=wrap_west_x, wrap_east_x=wrap_east_x)

    def to_cell(self, x: float, y: float) -> tuple[int, int]:
        cx = max(0, min(self.w - 1, int(x) // self.cell))
        cy = max(0, min(self.h - 1, int(y) // self.cell))
        return cx, cy

    def to_world(self, cx: int, cy: int) -> tuple[int, int]:
        return cx * self.cell + self.cell // 2, cy * self.cell + self.cell // 2

    def clearance_tiles(self, x: float, y: float) -> int:
        cx, cy = self.to_cell(x, y)
        return int(self.clearance[cy, cx]) * self.cell

    def is_sailable(self, x: float, y: float, min_clearance_cells: int = 1) -> bool:
        cx, cy = self.to_cell(x, y)
        return int(self.clearance[cy, cx]) >= min_clearance_cells

    def approach_point(
        self,
        target: tuple[float, float],
        *,
        min_clearance: int = 2,
        max_radius: int = 24,
        prefer_from: tuple[float, float] | None = None,
    ) -> tuple[int, int] | None:
        """Find the nearest sailable water tile within `max_radius` tiles of a coastal
        Dockmaster or Fishing Spot. Falls back to `min_clearance=1` if no wider water fits."""
        tcx, tcy = self.to_cell(target[0], target[1])
        r_cells = max(1, (max_radius + self.cell - 1) // self.cell)
        for req in (min_clearance, 1) if min_clearance > 1 else (1,):
            best = None
            best_score = None
            y0, y1 = max(0, tcy - r_cells), min(self.h - 1, tcy + r_cells)
            x0, x1 = max(0, tcx - r_cells), min(self.w - 1, tcx + r_cells)
            for cy in range(y0, y1 + 1):
                row = self.clearance[cy]
                for cx in range(x0, x1 + 1):
                    cl = int(row[cx])
                    if cl < req:
                        continue
                    wx, wy = self.to_world(cx, cy)
                    d = math.hypot(wx - target[0], wy - target[1])
                    if d > max_radius:
                        continue
                    # Prefer close to target, slightly favoring deeper clearance and closer to approach origin
                    score = d - min(cl, 4) * 0.75
                    if prefer_from is not None:
                        score += 0.05 * ocean_dist(prefer_from, (wx, wy))
                    if best_score is None or score < best_score:
                        best_score = score
                        best = (wx, wy)
            if best is not None:
                return best
        return None

    def spot_standoff_point(
        self,
        target: tuple[float, float],
        *,
        min_dist: float = 6.5,
        max_dist: float = 10.5,
        ideal_dist: float = 7.5,
        min_clearance: int = 2,
        prefer_from: tuple[float, float] | None = None,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
    ) -> tuple[int, int] | None:
        """Pick the best sailable standoff tile on a ring `[min_dist, max_dist]` around `target`
        (e.g. a solid 3x3 Fishing Spot or a water corpse) so a 5x13 ship stops cleanly beside it
        without ramming its props, steering clear of shorelines and hazards."""
        tcx, tcy = self.to_cell(target[0], target[1])
        r_cells = max(2, (int(math.ceil(max_dist)) + self.cell - 1) // self.cell + 1)
        for req in (min_clearance, 1) if min_clearance > 1 else (1,):
            best = None
            best_score = None
            y0, y1 = max(0, tcy - r_cells), min(self.h - 1, tcy + r_cells)
            x0, x1 = max(0, tcx - r_cells), min(self.w - 1, tcx + r_cells)
            for cy in range(y0, y1 + 1):
                row = self.clearance[cy]
                for cx in range(x0, x1 + 1):
                    cl = int(row[cx])
                    if cl < req:
                        continue
                    wx, wy = self.to_world(cx, cy)
                    d = ocean_dist(target, (wx, wy))
                    if d < min_dist or d > max_dist:
                        continue
                    blocked = False
                    haz_pen = 0.0
                    for hz in hazards:
                        hd = ocean_dist((wx, wy), (hz.x, hz.y))
                        if hd <= hz.radius:
                            if hz.hard:
                                blocked = True
                                break
                            haz_pen += hz.weight * (1.0 - hd / max(hz.radius, 1.0))
                    if blocked:
                        continue
                    score = abs(d - ideal_dist) * 1.5 - min(cl, 4) * 0.6 + haz_pen
                    if prefer_from is not None:
                        score += 0.12 * ocean_dist(prefer_from, (wx, wy))
                    if best_score is None or score < best_score:
                        best_score = score
                        best = (wx, wy)
            if best is not None:
                return best
        return None

    def _cell_dx(self, ax: int, bx: int, allow_wrap: bool) -> int:
        dx = bx - ax
        if allow_wrap:
            half = self.wrap_width_cells // 2
            if dx > half:
                dx -= self.wrap_width_cells
            elif dx < -half:
                dx += self.wrap_width_cells
        return dx

    def route(
        self,
        start: tuple[float, float],
        goal: tuple[float, float],
        *,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
        min_clearance: int = 2,
        prefer_clearance: int = 4,
        allow_wrap: bool = True,
        max_expansions: int = 120_000,
        simplify: bool = True,
    ) -> list[tuple[int, int]] | None:
        """Compute an A* ocean path from `start` to `goal` (list of world (x, y) waypoints).

        - Respects ship clearance (`min_clearance` cells, relaxing to 1 cell within 20 tiles
          of start/goal so tight dockmaster approaches and coastal spots always connect).
        - Handles East-West ocean wrap seamlessly when `allow_wrap=True`.
        - Penalizes or blocks cells inside `hazards` (NPC ships, player ships, blocked tiles).
        - Returns `None` if unreachable within `max_expansions`.
        """
        sx, sy = self.to_cell(start[0], start[1])
        gx, gy = self.to_cell(goal[0], goal[1])

        # Snap start/goal onto nearest sailable cell if standing right on a pier/edge
        if self.clearance[sy, sx] == 0:
            ap = self.approach_point(start, min_clearance=1, max_radius=16)
            if ap is None:
                return None
            sx, sy = self.to_cell(ap[0], ap[1])
        if self.clearance[gy, gx] == 0:
            ap = self.approach_point(goal, min_clearance=min_clearance, max_radius=24, prefer_from=start)
            if ap is None:
                return None
            gx, gy = self.to_cell(ap[0], ap[1])

        if (sx, sy) == (gx, gy):
            return [self.to_world(gx, gy)]

        # Precompute hazard cell specs for fast inner-loop lookup
        cell = self.cell
        hz_specs = []
        for hz in hazards:
            hcx = hz.x / cell
            hcy = hz.y / cell
            hr = hz.radius / cell
            hz_specs.append((hcx, hcy, hr, hr * hr, hz.weight, hz.hard))

        clearance = self.clearance
        w, h = self.w, self.h
        w_west, w_east = self.wrap_west_cx, self.wrap_east_cx
        relax_r = 20 // cell

        wrap_w = self.wrap_width_cells
        half_w = wrap_w // 2
        straight_cells = math.hypot(self._cell_dx(sx, gx, allow_wrap), gy - sy)
        # Weighted A* (1.25 on long trans-ocean routes, 1.05 on short tactical routes) keeps
        # 2,500+ tile cross-continent routes under ~60 ms while preserving clean detours.
        h_weight = 1.25 if (straight_cells > 60 and not hz_specs) else 1.08

        def heur(cx: int, cy: int) -> float:
            dx = gx - cx
            if allow_wrap:
                if dx > half_w:
                    dx -= wrap_w
                elif dx < -half_w:
                    dx += wrap_w
            adx = -dx if dx < 0 else dx
            ady = gy - cy
            if ady < 0:
                ady = -ady
            return (ady + 0.41421356 * adx) if adx < ady else (adx + 0.41421356 * ady)

        start_k = sy * w + sx
        goal_k = gy * w + gx
        open_heap: list[tuple[float, float, int]] = [(heur(sx, sy) * h_weight, 0.0, start_k)]
        g_score: dict[int, float] = {start_k: 0.0}
        came_from: dict[int, int] = {}
        cl_flat = clearance.ravel()
        expansions = 0

        while open_heap and expansions < max_expansions:
            _, cur_g, ck = heapq.heappop(open_heap)
            if cur_g > g_score.get(ck, math.inf) + 1e-9:
                continue
            if ck == goal_k:
                path_cells = []
                cur = goal_k
                while True:
                    path_cells.append((cur % w, cur // w))
                    if cur == start_k:
                        break
                    cur = came_from[cur]
                path_cells.reverse()
                world_pts = [self.to_world(px, py) for px, py in path_cells]
                return self._simplify_path(world_pts, allow_wrap=allow_wrap) if simplify else world_pts

            cy, cx = divmod(ck, w)
            expansions += 1
            for dx, dy in DIR_DELTAS:
                ny = cy + dy
                if ny < 0 or ny >= h:
                    continue
                nx = cx + dx
                if allow_wrap:
                    if cx >= w_east and dx > 0:
                        nx = w_west
                    elif cx <= w_west and dx < 0:
                        nx = w_east
                if nx < 0 or nx >= w:
                    continue
                nk = ny * w + nx
                cl = int(cl_flat[nk])
                if cl == 0:
                    continue
                if cl < min_clearance:
                    near_end = (
                        max(abs(nx - sx), abs(ny - sy)) <= relax_r
                        or max(abs(nx - gx), abs(ny - gy)) <= relax_r
                    )
                    if not near_end:
                        continue

                step_cost = _SQRT2 if (dx != 0 and dy != 0) else 1.0
                if cl < prefer_clearance:
                    step_cost += (prefer_clearance - cl) * 0.65

                if hz_specs:
                    blocked = False
                    for hcx, hcy, hr, hr2, hweight, hhard in hz_specs:
                        hdx = hcx - nx
                        if allow_wrap:
                            if hdx > half_w:
                                hdx -= wrap_w
                            elif hdx < -half_w:
                                hdx += wrap_w
                        if abs(hdx) > hr:
                            continue
                        hdy = hcy - ny
                        if abs(hdy) > hr:
                            continue
                        d2 = hdx * hdx + hdy * hdy
                        if d2 <= hr2:
                            if hhard and max(abs(nx - sx), abs(ny - sy)) > 2:
                                blocked = True
                                break
                            frac = 1.0 - math.sqrt(d2) / max(hr, 1e-6)
                            step_cost += hweight * (0.25 + 0.75 * frac)
                    if blocked:
                        continue

                ng = cur_g + step_cost
                if ng < g_score.get(nk, math.inf):
                    g_score[nk] = ng
                    came_from[nk] = ck
                    heapq.heappush(open_heap, (ng + heur(nx, ny) * h_weight, ng, nk))
        return None

    def _simplify_path(self, pts: list[tuple[int, int]], *, allow_wrap: bool = True, max_leg: int = 32) -> list[tuple[int, int]]:
        """Compress collinear cell runs into steering waypoints spaced <= max_leg tiles apart,
        always keeping direction bends and East-West wrap seam transitions."""
        if len(pts) <= 2:
            return pts
        out = [pts[0]]
        last_dir = None
        last_kept = pts[0]
        for i in range(1, len(pts) - 1):
            prev = pts[i - 1]
            cur = pts[i]
            nxt = pts[i + 1]
            # Always keep wrap seam points explicitly so helm steers cleanly across the edge
            if abs(cur[0] - prev[0]) > WRAP_THRESHOLD or abs(nxt[0] - cur[0]) > WRAP_THRESHOLD:
                if out[-1] != cur:
                    out.append(cur)
                last_kept = cur
                last_dir = None
                continue
            d1 = (cur[0] - prev[0], cur[1] - prev[1])
            d2 = (nxt[0] - cur[0], nxt[1] - cur[1])
            leg = math.hypot(cur[0] - last_kept[0], cur[1] - last_kept[1])
            if d1 != d2 or leg >= max_leg or last_dir is None:
                out.append(cur)
                last_kept = cur
                last_dir = d2
        if out[-1] != pts[-1]:
            out.append(pts[-1])
        return out

    def evasion_waypoint(
        self,
        pos: tuple[float, float],
        threats: list[tuple[float, float]],
        *,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
        dist: int = 180,
        min_clearance: int = 3,
    ) -> tuple[int, int] | None:
        """Pick an open-ocean escape waypoint ~`dist` tiles away from all player-ship `threats`,
        avoiding dead-end shorelines, islands, and NPC ship hazards."""
        if not threats:
            return None
        best = None
        best_score = -math.inf
        for k in range(16):
            ang = k * (math.pi / 8.0)
            ux, uy = math.cos(ang), math.sin(ang)
            # Probe ray in 16-tile steps to ensure we don't flee straight into land/bay
            min_ray_cl = CLEARANCE_CAP * self.cell
            blocked_early = False
            tx, ty = pos[0], pos[1]
            for step in range(16, dist + 1, 16):
                px = pos[0] + ux * step
                if px > self.wrap_east_cx * self.cell:
                    px -= self.wrap_width_cells * self.cell
                elif px < self.wrap_west_cx * self.cell:
                    px += self.wrap_width_cells * self.cell
                py = pos[1] + uy * step
                if py < 64 or py >= (self.h - 4) * self.cell:
                    blocked_early = True
                    break
                cl = self.clearance_tiles(px, py)
                if cl < min_clearance * self.cell:
                    blocked_early = True
                    break
                if cl < min_ray_cl:
                    min_ray_cl = cl
                tx, ty = px, py
            if blocked_early and ocean_dist(pos, (tx, ty)) < 64:
                continue
            cand = (int(round(tx)), int(round(ty)))
            # Score: maximize distance from nearest threat + gained separation + open-water room
            nearest_threat = min(ocean_dist(cand, th) for th in threats)
            start_nearest = min(ocean_dist(pos, th) for th in threats)
            gain = nearest_threat - start_nearest
            # Penalize running through NPC ship hazards
            hz_pen = 0.0
            for hz in hazards:
                hd = ocean_dist(cand, (hz.x, hz.y))
                if hd < hz.radius * 1.5:
                    hz_pen += (hz.radius * 1.5 - hd) * 2.0
            score = nearest_threat + 0.8 * gain + 0.5 * min(min_ray_cl, 80) - hz_pen
            if score > best_score:
                best_score = score
                best = cand
        return best

    def patrol_waypoint(
        self,
        pos: tuple[float, float],
        visited: list[tuple[float, float]] = (),
        *,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
        min_clearance: int = 6,
        min_dist: int = 180,
        max_dist: int = 420,
    ) -> tuple[int, int] | None:
        """Choose an open-ocean patrol waypoint away from recently visited cells so Spyglass
        sweeps fresh water for Fishing Spots."""
        best = None
        best_score = -math.inf
        y_lo, y_hi = 140, min(3920, (self.h - 10) * self.cell)
        for k in range(16):
            ang = k * (math.pi / 8.0)
            for radius in (min_dist, (min_dist + max_dist) // 2, max_dist):
                px = pos[0] + math.cos(ang) * radius
                if px > self.wrap_east_cx * self.cell:
                    px -= self.wrap_width_cells * self.cell
                elif px < self.wrap_west_cx * self.cell:
                    px += self.wrap_width_cells * self.cell
                py = pos[1] + math.sin(ang) * radius
                if py < y_lo or py > y_hi:
                    continue
                cl = self.clearance_tiles(px, py)
                if cl < min_clearance * self.cell:
                    continue
                cand = (int(round(px)), int(round(py)))
                if any(ocean_dist(cand, (hz.x, hz.y)) < hz.radius * 1.2 for hz in hazards):
                    continue
                novelty = min((ocean_dist(cand, v) for v in visited), default=400.0)
                score = min(novelty, 450.0) + 0.35 * min(cl, 96) - 0.1 * abs(radius - 260)
                if score > best_score:
                    best_score = score
                    best = cand
        return best
