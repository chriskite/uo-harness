"""Ocean navigability grid, A* router on the torus the sea is, ship avoidance & patrol (docs/FISHING_LOOP.md §6).

Built on Outlands' read-only `map0.uoo` + tiledata (`harness/uomap.py`). Samples the entire
ocean (x in [0, 4736), y in [0, 6144)) at 4x4-tile resolution, accounts for both
ocean land tiles (WET, z=-5) and bay/pier water statics (WET, z=-5) minus blocking statics
(piers, rocks, pilings), and caches the uint8 Chebyshev shore-clearance grid in `logs/` so
subsequent loads take ~15 ms.

East-West ocean wrap: verified live in session 20261230_181501 (4699 -> 31 at y=325,
width ~4668 tiles). North-South: a ship at y 30 bound north is next at y 6111, one at y 6112 bound
south at y 31 (six crossings, live 20270101_182223; docs/NOTES.md "The seam"), 6081 tiles round.
Shortest deltas, A* heuristics, and seam edges all wrap transparently.

Our side and the far side: every dock, every guard zone and all we fish lie north of SOUTH_Y. The
open water from there to the seam (`far_side`) is only passed through: a route takes it when that is
cheaper by more than FAR_COST and SEAM_COST, an escape when it gains.

Routing is two-level. A graph of 16-tile blocks (one node per connected piece of water in a
block, built and cached with the grid) carries a cost-to-goal field (numpy, a few ms, kept per
goal); the 4-tile A* follows the cheapest block path inside a corridor, with the field as its
heuristic, so a cross-ocean route expands a few thousand cells instead of flooding every bay
that faces the goal. The graph's components answer "can the ship get there at all"
(`OceanMap.reachable`) by table lookup.
"""
from __future__ import annotations

import contextlib
import heapq
import math
import os
from dataclasses import dataclass

import numpy as np

import uomap

CELL = 4                          # tiles per nav cell (4x4 = 16 tiles)
OCEAN_X_MAX = 4736                # 592 * 8 (east water edge ends at x=4733)
OCEAN_Y_MAX = 6144                # 768 * 8, the whole facet: south of y 4128 all of it is open water, every row
SOUTH_Y = 4128                    # the far side begins here (our side: Winter Harbor y=108 through Tidal Tomb y=3727+)
WRAP_WEST_X = 32                  # verified live wrap landing x=31
WRAP_EAST_X = 4700                # verified live wrap trigger x=4699
WRAP_WIDTH = WRAP_EAST_X - WRAP_WEST_X   # 4668 tiles
WRAP_THRESHOLD = WRAP_WIDTH // 2         # 2334 tiles
WRAP_NORTH_Y = 32                 # the same north and south: y 31 and 6112 are one place, and so are 30 and 6111
WRAP_SOUTH_Y = 6113
WRAP_HEIGHT = WRAP_SOUTH_Y - WRAP_NORTH_Y   # 6081 tiles

CLEARANCE_CAP = 63                # max stored clearance in cells (63 * 4 = 252 tiles)
HULL_ROOM = 4                     # of a cell's 16 tiles (OceanMap.for_hull)
CACHE_VERSION = 5                 # 2: adds the routing graph; 4: the far side and the seam to it

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
DEFAULT_CACHE = os.environ.get("UO_OCEAN_GRID") or os.path.join(ROOT, "logs", "ocean_grid_f0.npz")
DEFAULT_TILES_CACHE = os.path.join(ROOT, "logs", "ocean_tiles_f0.npz")

# 8-way neighbor deltas in compass order (0=N, 1=NE, ..., 7=NW)
DIR_DELTAS = (
    (0, -1), (1, -1), (1, 0), (1, 1),
    (0, 1), (-1, 1), (-1, 0), (-1, -1),
)
_SQRT2 = math.sqrt(2.0)

RELAX_CELLS = 5                   # within this many cells of a route's start/goal, clearance 1 is free
SHORE_COST = 0.65                 # extra step cost per cell of clearance missing below `prefer_clearance`
NARROW_COST = 6.0                 # extra step cost of a cell tighter than `min_clearance` away from both ends
FAR_COST = 0.1                    # extra step cost on the far side: no dock to run to, and the Spyglass has not seen it before
SEAM_COST = 8.0                   # extra cost of crossing to or from it, 5.5 s of sailing: what was in view is gone and no search
                                  # has shown what lies there (one every 6 s), and the Hold has to be opened again
SEAM_MARGIN = 3                   # the rows this near the seam on either side cost like a shore's: a ship sent along it strays over
                                  # it and back (the helm keeps within some tiles of its route), so a route keeps off it or crosses
H_WEIGHT = 1.2                    # weighted A*: real-map routes cost a median 1.4% over optimal (p90 6%)
ROUTE_MAX_EXPANSIONS = 40_000     # twice the costliest real-map search (cross-ocean under heavy hazards);
                                  # a search that fails anyway spends it in ~130 ms (~280 ms with four hazards)
COARSE = 4                        # nav cells per routing block side (16 tiles)
CORRIDOR_BLOCKS = 2               # the fine search first stays within this many blocks of the block path
_FIELD_MARGIN = 12.0 * COARSE     # how far past the start the block field is settled before it stops
_FIELD_CACHE = 8                  # block fields kept (one per recent goal; ~500 KB each on the real map)
_DEAD_CACHE = 256                 # failed (start-cell, goal-cell) searches remembered
_POCKET_CELLS = 160               # bound on the floods that find a hazard-covered goal's rim or a walled-in end (~1 ms)
_POCKET_REACH = 16                # a hard hazard this many cells from an end can wall it into such a pocket
_EVADE_KEEP_FRAC = 0.75           # an escape may close to this fraction of each threat's distance, no nearer
_EVADE_FLOOD_CELLS = 1200         # bound on the last-resort escape flood (~3 ms)
_EVADE_TRIES = 6                  # escape candidates routed before giving up
_EVADE_ROUTE_EXPANSIONS = 4_000   # an escape route is short: ten times what one needs, ~15 ms if it fails
_EVADE_FAR_TILES = 20.0           # an escape that ends on the far side has to gain this much more
_HOME_IN = 40                     # a ship on the far side is sent this far over the border to ours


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


def wrap_dy(y0: float, y1: float, allow_wrap: bool = True) -> float:
    """Shortest signed Y delta from y0 to y1, accounting for the North-South ocean wrap."""
    dy = y1 - y0
    if allow_wrap:
        if dy > WRAP_HEIGHT / 2:
            dy -= WRAP_HEIGHT
        elif dy < -WRAP_HEIGHT / 2:
            dy += WRAP_HEIGHT
    return dy


def ocean_offset(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> tuple[float, float]:
    """(dx, dy) from `a` to `b`, each the short way round the ocean."""
    return wrap_dx(a[0], b[0], allow_wrap), wrap_dy(a[1], b[1], allow_wrap)


def wrap_x(x):
    """`x` (a number or an array) on the side of the seam the server keeps it: 30 to 4699."""
    return x + WRAP_WIDTH * ((x < WRAP_WEST_X - 2) * 1 - (x >= WRAP_EAST_X))


def wrap_y(y):
    """`y` on the side of the seam the server keeps it: 30 to 6112."""
    return y + WRAP_HEIGHT * ((y < WRAP_NORTH_Y - 2) * 1 - (y >= WRAP_SOUTH_Y))


def far_side(y: float) -> bool:
    """South of everything we sail for (SOUTH_Y): water to pass through, not to fish."""
    return y >= SOUTH_Y


def ocean_dist(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> float:
    """Shortest Euclidean tile distance between two ocean points."""
    return math.hypot(wrap_dx(a[0], b[0], allow_wrap), wrap_dy(a[1], b[1], allow_wrap))


def ocean_cheb(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> float:
    """The larger of the two axes' distances between two ocean points, as the server measures ranges."""
    return max(abs(wrap_dx(a[0], b[0], allow_wrap)), abs(wrap_dy(a[1], b[1], allow_wrap)))


def ocean_dir(a: tuple[float, float], b: tuple[float, float], allow_wrap: bool = True) -> int:
    """Shortest 8-way compass direction (0=N..7=NW) from `a` to `b`."""
    dx, dy = ocean_offset(a, b, allow_wrap)
    if dx == 0 and dy == 0:
        return 0
    deg = (math.degrees(math.atan2(dy, dx)) + 90.0) % 360.0
    return int((deg + 22.5) // 45.0) % 8


def _chebyshev_clearance(sailable: np.ndarray, cap: int = CLEARANCE_CAP) -> np.ndarray:
    """Exact Chebyshev distance (in cells, capped at `cap`) to nearest non-sailable cell.
    Two-pass O(H*W) DP over the boolean grid (top-left -> bottom-right, then reverse)."""
    h, w = sailable.shape
    dist = np.where(sailable, cap, 0).astype(np.uint8)
    # Border rows are treated as boundaries (on the real map they lie past the north-south seam)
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


@dataclass(frozen=True)
class _Graph:
    """Routing graph over 16-tile blocks. A node is one connected piece of water inside a block
    (a pier or sandbar that splits a block makes two), and two nodes are joined when a ship can
    step from a cell of one to a cell of the other, so a path of nodes is always a path of cells:
    the block level never promises a passage the 4-tile search cannot sail. Node 0 is "no water"."""
    node_of: np.ndarray           # (h, w) int32: node of each nav cell
    adj: np.ndarray               # (n, K) int32: neighbour nodes, padded with 0
    diag: np.ndarray              # (n, K) bool: that neighbour's block is diagonally adjacent
    best: np.ndarray              # (n,) uint8: best shore clearance among the node's cells
    cx: np.ndarray                # (n,) float32: block centre, in nav cells
    cy: np.ndarray
    comp: np.ndarray              # (n,) int32: connected-water label (equal = a ship can sail between them)

    FIELDS = ("node_of", "adj", "diag", "best", "cx", "cy", "comp")


def _build_graph(clearance: np.ndarray, wrap_west_cx: int, wrap_east_cx: int, wrap: bool = True,
                 seam_rows: tuple[int, int] | None = None) -> _Graph:
    """`seam_rows`: the nav rows of the North-South seam, on a map that has one."""
    f = COARSE
    h, w = clearance.shape
    bh, bw = -(-h // f), -(-w // f)
    depth = np.zeros((bh * f, bw * f), dtype=np.uint8)
    depth[:h, :w] = clearance
    if wrap:
        # Past the seam columns a ship is carried to the far side: water no route can use
        depth[:, :wrap_west_cx] = 0
        depth[:, wrap_east_cx + 1:] = 0
    north, south = seam_rows if wrap and seam_rows else (-1, bh * f)
    depth[:max(north, 0)] = 0
    depth[south + 1:] = 0
    water = depth > 0

    # Pieces of water inside each block: every cell takes the smallest in-block cell index it
    # connects to. Only blocks that mix water and land can hold more than one piece.
    tiles = water.reshape(bh, f, bw, f).transpose(0, 2, 1, 3).reshape(bh * bw, f, f)
    mixed = np.flatnonzero(tiles.any(axis=(1, 2)) & ~tiles.all(axis=(1, 2)))
    sub = tiles[mixed]
    land = f * f
    lab = np.full((len(mixed), f + 2, f + 2), land, dtype=np.int64)
    inner = lab[:, 1:-1, 1:-1]
    inner[sub] = np.broadcast_to(np.arange(land).reshape(f, f), sub.shape)[sub]
    while True:
        low = inner.copy()
        for dx, dy in DIR_DELTAS:
            np.minimum(low, lab[:, 1 + dy:1 + dy + f, 1 + dx:1 + dx + f], out=low)
        low[~sub] = land
        if (low == inner).all():
            break
        inner[...] = low
    piece = np.zeros((bh * bw, f, f), dtype=np.int64)
    piece[mixed] = inner
    key = np.arange(bh * bw, dtype=np.int64)[:, None, None] * (land + 1) + piece
    key = key.reshape(bh, bw, f, f).transpose(0, 2, 1, 3).reshape(bh * f, bw * f)
    wy, wx = np.nonzero(water)
    uniq, inv = np.unique(key[wy, wx], return_inverse=True)
    n = len(uniq) + 1
    node_of = np.zeros(water.shape, dtype=np.int32)
    node_of[wy, wx] = inv + 1
    block = uniq // (land + 1)
    cx = np.zeros(n, dtype=np.float32)
    cy = np.zeros(n, dtype=np.float32)
    cx[1:] = (block % bw) * f + (f - 1) / 2.0
    cy[1:] = (block // bw) * f + (f - 1) / 2.0
    best = np.zeros(n, dtype=np.uint8)
    np.maximum.at(best, inv + 1, depth[wy, wx])

    # Joined nodes: the same steps the fine search takes, those over the seams included
    a = node_of[wy, wx].astype(np.int64)
    pairs, diagonal = [], []
    for dx, dy in DIR_DELTAS:
        ny = wy + dy
        nx = wx + dx
        if wrap and dx > 0:
            nx = np.where(wx >= wrap_east_cx, wrap_west_cx, nx)
        elif wrap and dx < 0:
            nx = np.where(wx <= wrap_west_cx, wrap_east_cx, nx)
        if dy > 0:
            ny = np.where(wy >= south, north, ny)
        elif dy < 0:
            ny = np.where(wy <= north, south, ny)
        ok = np.flatnonzero((ny >= 0) & (ny < water.shape[0]) & (nx >= 0) & (nx < water.shape[1]))
        b = node_of[ny[ok], nx[ok]].astype(np.int64)
        cross = (b != 0) & (b != a[ok])
        ok, b = ok[cross], b[cross]
        slant = (wy[ok] // f != ny[ok] // f) & (wx[ok] // f != nx[ok] // f)
        pairs += [a[ok] * n + b, b * n + a[ok]]
        diagonal += [slant, slant]
    edge, first = np.unique(np.concatenate(pairs), return_index=True)
    src, dst = edge // n, edge % n
    count = np.bincount(src, minlength=n)
    slot = np.arange(len(src)) - np.repeat(np.cumsum(count) - count, count)
    adj = np.zeros((n, max(1, int(count.max(initial=0)))), dtype=np.int32)
    adj[src, slot] = dst
    diag = np.zeros(adj.shape, dtype=np.bool_)
    diag[src, slot] = np.concatenate(diagonal)[first]

    comp = np.zeros(n, dtype=np.int32)
    rest = np.arange(1, n)
    label = 0
    while rest.size:
        label += 1
        front = rest[:1]
        while front.size:
            comp[front] = label
            nb = np.unique(adj[front])
            front = nb[(nb != 0) & (comp[nb] == 0)]
        rest = rest[comp[rest] == 0]
    return _Graph(np.ascontiguousarray(node_of[:h, :w]), adj, diag, best, cx, cy, comp)


def build_clearance_grid(root: str | None = None, cache_path: str | None = DEFAULT_CACHE) -> np.ndarray:
    """Load or build the 4x4-tile Chebyshev shore-clearance grid for facet 0 (`map0.uoo`)."""
    return _load_grids(root, cache_path)[0]


def water_tiles(m: uomap.UoMap) -> np.ndarray:
    """Facet 0's open water by tile, `[y, x]` over OCEAN_Y_MAX x OCEAN_X_MAX: wet land or wet statics at z -5 with
    nothing solid at ship height. The rows past the north-south seam, which no ship's middle comes to, show what lies
    across it: a hull at the seam reaches over them."""
    td = m.tiledata
    wet_land = np.zeros(max(16384, td.land_count), dtype=np.bool_)
    for lid in range(td.land_count):
        lt = td.land(lid)
        if lt is not None and (lt.flags & uomap.WET):
            wet_land[lid] = True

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
        # however high: no ship passes under a bridge (live 2027-01-02 12:07:36: stopped under the Outpost's, its walls at z 58-92;
        # of 377,000 tiles our hulls have lain over none had anything solid above it)
        is_blk = np.isin(sg, g_block) & (sz >= -10)
        water[sy[is_blk], sx[is_blk]] = False
    water[:WRAP_NORTH_Y - 2] = water[WRAP_HEIGHT:WRAP_HEIGHT + WRAP_NORTH_Y - 2]
    water[WRAP_SOUTH_Y:] = water[WRAP_NORTH_Y:OCEAN_Y_MAX - WRAP_HEIGHT]
    return water


def _load_grids(root: str | None, cache_path: str | None) -> tuple[np.ndarray, _Graph]:
    """The shore-clearance grid and its routing graph, from the cache or built from the map."""
    root = root or uomap.INSTALL
    map_file = os.path.join(root, "map0.uoo")
    st = os.stat(map_file)
    sig = (CACHE_VERSION, int(st.st_size), int(st.st_mtime), CELL, OCEAN_X_MAX, OCEAN_Y_MAX)

    if cache_path and os.path.exists(cache_path):
        try:
            # Closed before a rebuild replaces the file (an open handle blocks os.replace on Windows)
            with np.load(cache_path) as z:
                if tuple(int(v) for v in z["sig"]) == sig:
                    return z["clearance"].astype(np.uint8, copy=False), _Graph(*(z[name] for name in _Graph.FIELDS))
        except Exception:
            pass

    m = uomap.UoMap(0, root)
    try:
        water = water_tiles(m)
        cell_h = OCEAN_Y_MAX // CELL
        cell_w = OCEAN_X_MAX // CELL
        sailable = water.reshape(cell_h, CELL, cell_w, CELL).all(axis=(1, 3))
        clearance = _chebyshev_clearance(sailable)
        graph = _build_graph(clearance, WRAP_WEST_X // CELL, WRAP_EAST_X // CELL,
                             seam_rows=(WRAP_NORTH_Y // CELL, WRAP_SOUTH_Y // CELL))
    finally:
        m.close()

    if cache_path:
        _save_cache(cache_path, clearance, graph, sig)
    return clearance, graph


def _save_cache(cache_path: str, clearance: np.ndarray, graph: _Graph, sig: tuple) -> None:
    _write_npz(cache_path, clearance=clearance, sig=np.array(sig, dtype=np.int64),
               **{name: getattr(graph, name) for name in _Graph.FIELDS})


def _write_npz(cache_path: str, **arrays) -> None:
    """Write a cache through a temp file. A cache that cannot be written (folder read-only,
    file held open by another process) is rebuilt next time; nothing is left behind."""
    tmp = cache_path + f".tmp.{os.getpid()}.npz"
    try:
        os.makedirs(os.path.dirname(os.path.abspath(cache_path)), exist_ok=True)
        np.savez_compressed(tmp, **arrays)
        os.replace(tmp, cache_path)
    except OSError:
        with contextlib.suppress(OSError):
            os.remove(tmp)


def load_tiles(root: str | None = None, cache_path: str | None = DEFAULT_TILES_CACHE) -> np.ndarray:
    """`water_tiles` of the install's map, from the cache (bit-packed, ~20 ms) or built (~1.3 s)."""
    root = root or uomap.INSTALL
    st = os.stat(os.path.join(root, "map0.uoo"))
    sig = np.array((CACHE_VERSION, int(st.st_size), int(st.st_mtime), OCEAN_X_MAX, OCEAN_Y_MAX), dtype=np.int64)
    if cache_path and os.path.exists(cache_path):
        try:
            with np.load(cache_path) as z:
                if np.array_equal(z["sig"], sig):
                    return np.unpackbits(z["bits"], axis=1).astype(np.bool_)
        except Exception:
            pass
    m = uomap.UoMap(0, root)
    try:
        water = water_tiles(m)
    finally:
        m.close()
    if cache_path:
        _write_npz(cache_path, bits=np.packbits(water, axis=1), sig=sig)
    return water


class OceanMap:
    """Ocean navigability query & A* router over a 4x4-tile shore-clearance grid."""

    def __init__(self, clearance: np.ndarray, *, cell: int = CELL,
                 wrap_west_x: int = WRAP_WEST_X, wrap_east_x: int = WRAP_EAST_X,
                 graph: _Graph | None = None):
        self.clearance = np.ascontiguousarray(clearance)
        self._depth = memoryview(self.clearance.ravel())    # clearance by cell key, as plain ints
        self.h, self.w = clearance.shape
        self.cell = cell
        self.wrap_west_cx = max(0, min(self.w - 1, wrap_west_x // cell))
        self.wrap_east_cx = max(0, min(self.w - 1, wrap_east_x // cell))
        self.wrap_width_cells = max(1, self.wrap_east_cx - self.wrap_west_cx)
        # a grid that reaches over the North-South seam has one; the smaller ones of tests end north and south
        self.wraps_ns = self.h * cell > WRAP_SOUTH_Y
        self.north_cy, self.south_cy = (WRAP_NORTH_Y // cell, WRAP_SOUTH_Y // cell) if self.wraps_ns else (0, self.h - 1)
        self.wrap_height_cells = self.south_cy - self.north_cy
        self.far_cy = SOUTH_Y // cell if self.wraps_ns else self.h
        # Routing graph by allow_wrap; built on first use when not given (only tests ask for
        # the one without the seam)
        self._graphs: dict[bool, _Graph] = {} if graph is None else {True: graph}
        self._edges: dict[bool, np.ndarray] = {}        # `_edge_cost` by allow_wrap
        self._rows: dict[float, tuple[list[float], np.ndarray]] = {}    # `_row_costs` by far_cost
        self._fields: dict[tuple, tuple[np.ndarray, float, np.ndarray]] = {}   # goal -> (cost-to-goal, settled-up-to, node cost)
        self._dead: dict[tuple, None] = {}       # searches known to fail (see `route`)
        self._escape: tuple | None = None        # last `evasion_route` question and its answer
        self._tiles: np.ndarray | None = None
        self._tiles_root: str | None = None      # the install whose map `tiles` reads; None: a synthetic grid
        self.wraps = wrap_east_x == WRAP_EAST_X

    @classmethod
    def load(cls, root: str | None = None, cache_path: str | None = DEFAULT_CACHE) -> "OceanMap":
        clearance, graph = _load_grids(root, cache_path)
        om = cls(clearance, graph=graph)
        om._tiles_root = root or uomap.INSTALL
        return om

    def for_hull(self, multi: int, hulls, cache_dir: str | None = os.path.join(ROOT, "logs")) -> "OceanMap":
        """This map for one ship: a cell with less than HULL_ROOM places for its hull, whichever way it faces, is shore (a
        gap under a pier the router would send it through; no dock gets out of reach by it). `hulls`: its (dx, dy) tiles for each facing; `multi` names them in the cache (built in ~2 s)."""
        path = None
        if cache_dir is not None and self._tiles_root is not None:
            path = os.path.join(cache_dir, f"ocean_hull_{multi:x}.npz")
            st = os.stat(os.path.join(self._tiles_root, "map0.uoo"))
            sig = np.array((CACHE_VERSION, HULL_ROOM, int(st.st_size), int(st.st_mtime), self.w, self.h), dtype=np.int64)
            if os.path.exists(path):
                try:
                    with np.load(path) as z:
                        if np.array_equal(z["sig"], sig):
                            return self._with(z["clearance"].astype(np.uint8, copy=False),
                                              _Graph(*(z[name] for name in _Graph.FIELDS)))
                except Exception:
                    pass
        water = self.tiles
        h, w = water.shape
        c = self.cell
        room = np.zeros((self.h, self.w), dtype=np.bool_)
        for hull in hulls:
            here = np.ones((h, w), dtype=np.bool_)
            for dx, dy in hull:
                y0, y1, x0, x1 = max(0, -dy), min(h, h - dy), max(0, -dx), min(w, w - dx)
                here[y0:y1, x0:x1] &= water[y0 + dy:y1 + dy, x0 + dx:x1 + dx]
                here[:y0] = here[y1:] = False
                here[:, :x0] = here[:, x1:] = False
            room |= here[:self.h * c, :self.w * c].reshape(self.h, c, self.w, c).sum(axis=(1, 3)) >= HULL_ROOM
        clearance = np.where(room, self.clearance, 0).astype(np.uint8)
        graph = _build_graph(clearance, self.wrap_west_cx, self.wrap_east_cx, seam_rows=self._seam_rows())
        if path is not None:
            _write_npz(path, clearance=clearance, sig=sig, **{name: getattr(graph, name) for name in _Graph.FIELDS})
        return self._with(clearance, graph)

    def _seam_rows(self) -> tuple[int, int] | None:
        return (self.north_cy, self.south_cy) if self.wraps_ns else None

    def _with(self, clearance: np.ndarray, graph: _Graph) -> "OceanMap":
        """Another clearance grid over the same tiles."""
        om = OceanMap(clearance, cell=self.cell, wrap_west_x=self.wrap_west_cx * self.cell,
                      wrap_east_x=self.wrap_east_cx * self.cell, graph=graph)
        om._tiles, om._tiles_root, om.wraps = self._tiles, self._tiles_root, self.wraps
        return om

    @property
    def tiles(self) -> np.ndarray:
        """Open water by tile, `[y, x]` (`water_tiles`), read on first use."""
        if self._tiles is None:
            self._tiles = (load_tiles(self._tiles_root) if self._tiles_root is not None
                           else np.kron(self.clearance > 0, np.ones((self.cell, self.cell), dtype=np.bool_)))
        return self._tiles

    @classmethod
    def from_sailable(cls, sailable: np.ndarray, *, cell: int = CELL,
                      wrap_west_x: int = 0, wrap_east_x: int | None = None) -> "OceanMap":
        """Build directly from a boolean cell grid (offline synthetic tests)."""
        cl = _chebyshev_clearance(np.asarray(sailable, dtype=np.bool_))
        if wrap_east_x is None:
            wrap_east_x = (cl.shape[1] - 1) * cell
        return cls(cl, cell=cell, wrap_west_x=wrap_west_x, wrap_east_x=wrap_east_x)

    def place(self, x, y):
        """(x, y), numbers or arrays, as the server has it: a point past a seam lies on the other side."""
        return wrap_x(x) if self.wraps else x, wrap_y(y) if self.wraps_ns else y

    def to_cell(self, x: float, y: float) -> tuple[int, int]:
        cx, cy = int(x) // self.cell, int(y) // self.cell
        if 0 <= cx < self.w and 0 <= cy < self.h:
            return cx, cy
        x, y = self.place(x, y)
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
            y0, y1 = max(self.north_cy, tcy - r_cells), min(self.south_cy, tcy + r_cells)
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
            y0, y1 = max(self.north_cy, tcy - r_cells), min(self.south_cy, tcy + r_cells)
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

    def _snap_cells(self, start, goal, min_clearance: int, allow_wrap: bool = True) -> tuple[int, int, int, int] | None:
        """Start and goal nav cells, moved onto the nearest water when standing on a pier/edge
        and, with the seams open, into the cells between their edges (a ship just carried
        across lands a tile outside them; nothing sails to a point beyond them)."""
        sx, sy = self.to_cell(start[0], start[1])
        gx, gy = self.to_cell(goal[0], goal[1])
        if allow_wrap:
            sx = max(self.wrap_west_cx, min(self.wrap_east_cx, sx))
            gx = max(self.wrap_west_cx, min(self.wrap_east_cx, gx))
            sy = max(self.north_cy, min(self.south_cy, sy))
            gy = max(self.north_cy, min(self.south_cy, gy))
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
        return sx, sy, gx, gy

    def _graph(self, allow_wrap: bool = True) -> _Graph:
        graph = self._graphs.get(allow_wrap)
        if graph is None:
            graph = self._graphs[allow_wrap] = _build_graph(
                self.clearance, self.wrap_west_cx, self.wrap_east_cx, allow_wrap, self._seam_rows())
        return graph

    def _edge_cost(self, allow_wrap: bool) -> np.ndarray:
        """(n, K) float32 beside `_Graph.adj`: a diagonal step's extra way, and SEAM_COST over the North-South seam."""
        cost = self._edges.get(allow_wrap)
        if cost is None:
            graph = self._graph(allow_wrap)
            cost = np.where(graph.diag, np.float32(COARSE * (_SQRT2 - 1.0)), np.float32(0.0))
            if self.wraps_ns and allow_wrap:
                over = np.abs(graph.cy[graph.adj] - graph.cy[:, None]) > self.h / 2
                cost[over & (graph.adj != 0)] += np.float32(SEAM_COST)
            self._edges[allow_wrap] = cost
        return cost

    def _row_costs(self, far_cost: float) -> tuple[list[float], np.ndarray]:
        """What a step into each nav row costs for lying on the far side or by the seam, and the same for each row of
        blocks, by its cheapest."""
        costs = self._rows.get(far_cost)
        if costs is None:
            rows = np.arange(self.h)
            by_seam = np.maximum(SEAM_MARGIN - np.minimum(np.abs(rows - self.north_cy), np.abs(rows - self.south_cy)), 0)
            cost = (SHORE_COST * by_seam * self.wraps_ns + far_cost * (rows >= self.far_cy)).tolist()
            blocks = [min(cost[max(y, self.north_cy):min(y + COARSE, self.south_cy + 1)], default=0.0)
                      for y in range(0, self.h, COARSE)]
            costs = self._rows[far_cost] = cost, np.array(blocks, dtype=np.float32)
        return costs

    def reachable(self, start: tuple[float, float], goal: tuple[float, float]) -> bool:
        """True when water connects `start` to `goal`, i.e. `route` finds a path unless hard
        hazards seal it. A label lookup: cheap enough to ask for every candidate dock."""
        cells = self._snap_cells(start, goal, 2)
        if cells is None:
            return False
        sx, sy, gx, gy = cells
        graph = self._graph()
        return bool(graph.comp[graph.node_of[sy, sx]] == graph.comp[graph.node_of[gy, gx]])

    def _circles(self, hazards, allow_wrap: bool = True) -> list[tuple]:
        """(cx, cy, radius, radius squared, weight, hard) of each hazard in cells; one that reaches over a seam is there
        on the other side too, so that whoever measures from a cell to it has nothing to wrap."""
        cell, out = self.cell, []
        for hz in hazards:
            cx, cy, r = hz.x / cell, hz.y / cell, hz.radius / cell
            xs, ys = [cx], [cy]
            if allow_wrap:
                if cx - r <= self.wrap_west_cx:
                    xs.append(cx + self.wrap_width_cells)
                if cx + r >= self.wrap_east_cx:
                    xs.append(cx - self.wrap_width_cells)
                if self.wraps_ns:
                    if cy - r <= self.north_cy:
                        ys.append(cy + WRAP_HEIGHT / cell)
                    if cy + r >= self.south_cy:
                        ys.append(cy - WRAP_HEIGHT / cell)
            out += [(x, y, r, r * r, hz.weight, hz.hard) for x in xs for y in ys]
        return out

    def _over_edge(self, cx: int, cy: int, dx: int, dy: int, allow_wrap: bool) -> tuple[int, int] | None:
        """The cell one step from a cell at the edge of the sea: across the seam, or None where the map ends."""
        nx, ny = cx + dx, cy + dy
        if allow_wrap:
            if cx >= self.wrap_east_cx and dx > 0:
                nx = self.wrap_west_cx
            elif cx <= self.wrap_west_cx and dx < 0:
                nx = self.wrap_east_cx
            if self.wraps_ns:
                if cy >= self.south_cy and dy > 0:
                    ny = self.north_cy
                elif cy <= self.north_cy and dy < 0:
                    ny = self.south_cy
        return (nx, ny) if 0 <= nx < self.w and 0 <= ny < self.h else None

    def _hard_cover(self, hazards, start: tuple[int, int] | None, allow_wrap: bool = True):
        """`covered(nx, ny)`: the nav cell lies inside a hard hazard, by the rule the route search
        applies (cell index against the hazard circle; the two cells round the `start` cell are
        exempt, so a ship lying against a hull can still leave; no `start`, no exemption)."""
        circles = [(cx, cy, r2) for cx, cy, _, r2, _, _ in self._circles([hz for hz in hazards if hz.hard], allow_wrap)]
        sx, sy = start if start is not None else (-9, -9)

        def covered(nx: int, ny: int) -> bool:
            if max(abs(nx - sx), abs(ny - sy)) <= 2:
                return False
            for hcx, hcy, hr2 in circles:
                hdx, hdy = hcx - nx, hcy - ny
                if hdx * hdx + hdy * hdy <= hr2:
                    return True
            return False

        return covered

    def _water_steps(self, ck: int, allow_wrap: bool) -> list[int]:
        """Keys of the water cells one step from cell `ck`, those over the seams included."""
        w = self.w
        cy, cx = divmod(ck, w)
        out = []
        for dx, dy in DIR_DELTAS:
            at = self._over_edge(cx, cy, dx, dy, allow_wrap)
            if at is not None and self._depth[at[1] * w + at[0]]:
                out.append(at[1] * w + at[0])
        return out

    def _free_rim(self, goal_k: int, covered, allow_wrap: bool) -> set[int]:
        """The free cells bordering the hard-hazard-covered water that holds the goal: the nearest
        a ship can get to a goal another hull is moored over, from whichever side it comes."""
        w = self.w
        seen = {goal_k}
        front = [goal_k]
        rim: set[int] = set()
        while front and len(seen) <= _POCKET_CELLS:
            nxt = []
            for ck in front:
                for nk in self._water_steps(ck, allow_wrap):
                    if nk in seen:
                        continue
                    seen.add(nk)
                    if covered(nk % w, nk // w):
                        nxt.append(nk)
                    else:
                        rim.add(nk)
            front = nxt
        return rim

    def _walled_in(self, seeds: set[int], targets: set[int], covered, allow_wrap: bool) -> bool:
        """True when hard hazards wall `seeds` into a pocket of at most `_POCKET_CELLS` cells
        that holds no target: proof, in about a millisecond, that no route joins them."""
        w = self.w
        seen = set(seeds)
        front = list(seeds)
        while front:
            nxt = []
            for ck in front:
                for nk in self._water_steps(ck, allow_wrap):
                    if nk in seen:
                        continue
                    if nk in targets:
                        return False
                    seen.add(nk)
                    if not covered(nk % w, nk // w):
                        nxt.append(nk)
            if len(seen) > _POCKET_CELLS:
                return False
            front = nxt
        return True

    def _goal_field(self, graph: _Graph, start_n: int, goal_n: int, gx: int, gy: int, min_clearance: int,
                    prefer_clearance: int, allow_wrap: bool, far_cost: float, soft: list[tuple], soft_sig: tuple,
                    ) -> tuple[np.ndarray, np.ndarray]:
        """Cost-to-goal per routing-graph node: the A* heuristic, whole and cut down to a
        corridor around the cheapest block path from the start (inf elsewhere).

        A node costs what its best cell costs, so the field is a lower-bound-ish guide that knows
        the continents, the shore cost, the narrow channels and the `soft` hazard zones
        (cx, cy, radius, weight in cells). Settled outward from the goal only until it is
        `_FIELD_MARGIN` past the start (nodes beyond hold that bound), and kept per goal and
        hazard picture so replans and retries reuse it."""
        f = COARSE
        adj = graph.adj
        edge = self._edge_cost(allow_wrap)
        key = (gx, gy, max(1, min_clearance), prefer_clearance, allow_wrap, far_cost, soft_sig)
        hit = self._fields.get(key)
        if hit is not None and float(hit[0][start_n]) + _FIELD_MARGIN <= hit[1]:
            dist, _, cost_in = hit
        else:
            step = 1.0 + SHORE_COST * np.maximum(prefer_clearance - graph.best.astype(np.float32), 0.0)
            step += self._row_costs(far_cost)[1][graph.cy.astype(np.int32) // f]
            wrap_w = self.wrap_width_cells
            if min_clearance > 1:
                # Tight blocks cost extra, except the ones holding the goal's free zone (no narrows at the north-south seam)
                gdx = np.abs(graph.cx - gx)
                if allow_wrap:
                    gdx = np.where(gdx > wrap_w // 2, np.abs(gdx - wrap_w), gdx)
                reach = RELAX_CELLS + (f - 1) / 2.0
                step[(graph.best < min_clearance) & ((gdx > reach) | (np.abs(graph.cy - gy) > reach))] += NARROW_COST
            for hcx, hcy, hr, hweight in soft:
                # A hazard zone costs a block what it costs at the block's centre: the zones
                # weigh 45-140 a cell, so a strict lower bound (the block's cheapest cell) would
                # be hundreds short across a zone.
                d = np.hypot(graph.cx - hcx, graph.cy - hcy)
                step += hweight * np.where(d <= hr, 0.25 + 0.75 * (1.0 - d / max(hr, 1e-6)), 0.0)
            cost_in = (f * step).astype(np.float32)
            cost_in[0] = np.inf
            dist = np.full(len(cost_in), np.inf, dtype=np.float32)
            dist[0] = -np.inf           # the padding node is never "improved" while relaxing
            dist[goal_n] = 0.0
            pending = np.array([goal_n], dtype=np.int64)
            queued = np.zeros(len(cost_in), dtype=np.bool_)
            queued[goal_n] = True
            last = np.zeros(len(cost_in), dtype=np.int64)
            settled = math.inf
            # Delta-stepping Dijkstra: any improvement must leave a pending node, which costs at
            # least the cheapest pending node's own cost, so every pending node nearer than that
            # to the nearest one is final and they relax together in one numpy pass (a handful
            # of passes across a heavy hazard zone, not one per node). Sailing towards the goal
            # a step pays for the block it enters, so stepping back out from the goal each
            # neighbour is charged the settled node's cost, not its own.
            while pending.size:
                dp = dist[pending]
                lo = float(dp.min())
                if lo > float(dist[start_n]) + _FIELD_MARGIN:
                    settled = lo
                    np.minimum(dist, np.float32(lo), out=dist)
                    break
                near = dp < lo + float(cost_in[pending].min())
                front = pending[near]
                nb = adj[front]
                cand = (dp[near] + cost_in[front])[:, None] + edge[front]
                better = cand < dist[nb]
                nb = nb[better]
                np.minimum.at(dist, nb, cand[better])
                # Newly reached nodes join the queue once (each keeps its last mention here)
                nb = nb[~queued[nb]]
                mention = np.arange(nb.size)
                last[nb] = mention
                nb = nb[last[nb] == mention]
                queued[nb] = True
                pending = np.concatenate((pending[~near], nb))
            dist[0] = np.inf
            self._fields.pop(key, None)
            self._fields[key] = (dist, settled, cost_in)
            if len(self._fields) > _FIELD_CACHE:
                del self._fields[next(iter(self._fields))]

        # The cheapest block path: from the start, step to the neighbour the field was built through
        path = [start_n]
        b = start_n
        while b != goal_n:
            nb = adj[b]
            b = int(nb[np.argmin(dist[nb] + cost_in[nb] + edge[b])])
            path.append(b)
        lane = np.array(path, dtype=np.int64)
        for _ in range(CORRIDOR_BLOCKS):
            lane = np.unique(np.concatenate((lane, adj[lane].ravel())))
        corridor = np.full(len(dist), np.inf, dtype=np.float32)
        corridor[lane] = dist[lane]
        return dist, corridor

    def route(
        self,
        start: tuple[float, float],
        goal: tuple[float, float],
        *,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
        min_clearance: int = 2,
        prefer_clearance: int = 4,
        allow_wrap: bool = True,
        far_cost: float = FAR_COST,
        max_expansions: int = ROUTE_MAX_EXPANSIONS,
        simplify: bool = True,
    ) -> list[tuple[int, int]] | None:
        """Compute an A* ocean path from `start` to `goal` (list of world (x, y) waypoints).

        - Keeps ship clearance: water tighter than `min_clearance` cells costs `NARROW_COST`
          a cell (free within 20 tiles of start/goal, so tight dockmaster approaches and coastal
          spots connect), which buys a long way round in wider water but still takes a one-cell
          channel when that is the only way or the detour is far worse. A goal that only narrow
          water reaches is therefore routed in this one call, at any `min_clearance`.
        - Crosses the seams where that is the cheaper way when `allow_wrap=True`, the North-South one
          at SEAM_COST (and SEAM_MARGIN's) and with `far_cost` a cell beyond it, so that a near tie stays
          on our side.
        - Penalizes or blocks cells inside `hazards` (NPC ships, player ships, blocked tiles).
        - A goal inside a hard hazard (another hull moored over a dock's approach) is not given
          up: the route ends on the nearest free water bordering that hazard instead. The caller
          sees it in the last waypoint, which is then not the goal's cell.
        - Returns `None` if unreachable. Unconnected water, and a start or goal that hard hazards
          wall into a small pocket, are answered without a search; a search that fails anyway
          (hard hazards sealing a wider way, or `max_expansions` spent) is remembered for its
          start cell, goal cell and hazards, so asking again every tick costs a dict lookup.
        """
        cells = self._snap_cells(start, goal, min_clearance, allow_wrap)
        if cells is None:
            return None
        sx, sy, gx, gy = cells
        if (sx, sy) == (gx, gy):
            return [self.to_world(gx, gy)]
        graph = self._graph(allow_wrap)
        start_n, goal_n = int(graph.node_of[sy, sx]), int(graph.node_of[gy, gx])
        if graph.comp[start_n] != graph.comp[goal_n]:
            return None

        w = self.w
        start_k = sy * w + sx
        goal_k = gy * w + gx
        hz_specs = self._circles(hazards, allow_wrap)

        # Only hard hazards can make a goal unreachable; soft ones only spend the budget
        hard_sig = tuple(sorted((hz.x, hz.y, hz.radius) for hz in hazards if hz.hard))
        soft_sig = tuple(sorted((hz.x, hz.y, hz.radius, hz.weight) for hz in hazards if not hz.hard))
        sealed_key = (start_k, goal_k, allow_wrap, hard_sig)
        spent_key = sealed_key + (soft_sig, min_clearance, prefer_clearance, far_cost, max_expansions)
        if sealed_key in self._dead or spent_key in self._dead:
            return None

        ends = {goal_k}
        if hard_sig:
            covered = self._hard_cover(hazards, (sx, sy), allow_wrap)
            if covered(gx, gy):
                ends = self._free_rim(goal_k, covered, allow_wrap)
                if start_k in ends:
                    return [self.to_world(sx, sy)]

            def hard_near(cx: int, cy: int) -> bool:
                return any(hhard and math.hypot(hcx - cx, hcy - cy) - hr <= _POCKET_REACH
                           for hcx, hcy, hr, _, _, hhard in hz_specs)

            if not ends or (
                hard_near(gx, gy) and self._walled_in(ends, {start_k}, covered, allow_wrap)
            ) or (
                hard_near(sx, sy) and self._walled_in({start_k}, ends, covered, allow_wrap)
            ):
                self._dead[sealed_key] = None
                if len(self._dead) > _DEAD_CACHE:
                    del self._dead[next(iter(self._dead))]
                return None

        soft = [(hcx, hcy, hr, hweight) for hcx, hcy, hr, _, hweight, hhard in hz_specs if not hhard]
        field, corridor = self._goal_field(
            graph, start_n, goal_n, gx, gy, min_clearance, prefer_clearance, allow_wrap, far_cost, soft, soft_sig)
        node_at = memoryview(graph.node_of.ravel())

        w_west, w_east, n_edge, s_edge = self.wrap_west_cx, self.wrap_east_cx, self.north_cy, self.south_cy
        if not allow_wrap:
            w_west, w_east = 0, w - 1
        row_cost, over_edge = self._row_costs(far_cost)[0], self._over_edge
        relax_r = RELAX_CELLS
        inf = math.inf
        wrap_w, wrap_h = self.wrap_width_cells, self.wrap_height_cells
        half_w = wrap_w // 2 if allow_wrap else inf
        half_h = wrap_h // 2 if allow_wrap and self.wraps_ns else inf
        cl_flat = self._depth

        def search(guide: np.ndarray, budget: int) -> tuple[list[tuple[int, int]] | None, int, bool]:
            """Weighted A* over the cells whose block `guide` prices: (path cells or None,
            expansions used, True when every reachable cell was tried)."""
            guide_at = memoryview(guide)

            def heur(cx: int, cy: int, ck: int) -> float:
                # Block cost-to-goal (knows the continents, the shore cost and the hazard zones),
                # never less than the wrap-aware octile distance (exact inside the goal's own
                # block and in open water). The weight is the same with or without hazards.
                c = guide_at[node_at[ck]]
                if c == inf:
                    return inf
                adx, ady = abs(gx - cx), abs(gy - cy)
                if adx > half_w:
                    adx = abs(wrap_w - adx)
                if ady > half_h:
                    ady = abs(wrap_h - ady)
                octile = (ady + 0.41421356 * adx) if adx < ady else (adx + 0.41421356 * ady)
                return (c if c > octile else octile) * H_WEIGHT

            open_heap: list[tuple[float, float, int]] = [(heur(sx, sy, start_k), 0.0, start_k)]
            g_score: dict[int, float] = {start_k: 0.0}
            came_from: dict[int, int] = {}
            done: set[int] = set()
            expansions = 0

            while open_heap and expansions < budget:
                _, cur_g, ck = heapq.heappop(open_heap)
                # Each cell is expanded once: under a heavy hazard zone the block costs are
                # coarse enough that re-opening cells would multiply the work for a few percent
                if ck in done:
                    continue
                done.add(ck)
                if ck in ends:
                    path_cells = []
                    cur = ck
                    while True:
                        path_cells.append((cur % w, cur // w))
                        if cur == start_k:
                            break
                        cur = came_from[cur]
                    path_cells.reverse()
                    return path_cells, expansions, False

                cy, cx = divmod(ck, w)
                expansions += 1
                edge = cx <= w_west or cx >= w_east or cy <= n_edge or cy >= s_edge
                for dx, dy in DIR_DELTAS:
                    if edge:
                        at = over_edge(cx, cy, dx, dy, allow_wrap)
                        if at is None:
                            continue
                        nx, ny = at
                    else:
                        nx, ny = cx + dx, cy + dy
                    nk = ny * w + nx
                    cl = cl_flat[nk]
                    if cl == 0 or nk in done:
                        continue
                    step_cost = (_SQRT2 if (dx != 0 and dy != 0) else 1.0) + row_cost[ny]
                    if cl < prefer_clearance:
                        step_cost += (prefer_clearance - cl) * SHORE_COST
                    if cl < min_clearance and not (
                        max(abs(nx - sx), abs(ny - sy)) <= relax_r
                        or max(abs(nx - gx), abs(ny - gy)) <= relax_r
                    ):
                        step_cost += NARROW_COST
                    if edge and abs(ny - cy) > 1:
                        step_cost += SEAM_COST

                    if hz_specs:
                        blocked = False
                        for hcx, hcy, hr, hr2, hweight, hhard in hz_specs:
                            hdx = hcx - nx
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
                    if ng < g_score.get(nk, inf):
                        toward = heur(nx, ny, nk)
                        if toward == inf:
                            continue
                        g_score[nk] = ng
                        came_from[nk] = ck
                        heapq.heappush(open_heap, (ng + toward, ng, nk))
            return None, expansions, not open_heap

        # Inside the corridor first: the block path already goes round the continents and the
        # hazard zones, and a search held to it cannot flood open water however far the block
        # costs are off under a heavy zone. Only when something the graph cannot see (a hull,
        # a fishing spot, a blocked tile) cuts the corridor is the whole map searched.
        path_cells, used, dry = search(corridor, max_expansions)
        if path_cells is None:
            path_cells, _, dry = search(field, max_expansions - used)
        if path_cells is None:
            # Heap ran dry: every cell the start can reach was tried, so no soft hazard, budget or
            # clearance preference changes the answer. Budget spent: true only for these exact inputs.
            self._dead[sealed_key if dry else spent_key] = None
            if len(self._dead) > _DEAD_CACHE:
                del self._dead[next(iter(self._dead))]
            return None
        world_pts = [self.to_world(px, py) for px, py in path_cells]
        return self._simplify_path(world_pts) if simplify else world_pts

    def _simplify_path(self, pts: list[tuple[int, int]], *, max_leg: int = 32) -> list[tuple[int, int]]:
        """Compress collinear cell runs into steering waypoints spaced <= max_leg tiles apart,
        always keeping direction bends and the two ends of a step over a seam."""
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
            if any(abs(b[0] - a[0]) > WRAP_THRESHOLD or abs(b[1] - a[1]) > WRAP_THRESHOLD for a, b in ((prev, cur), (cur, nxt))):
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
        """Where `evasion_route` ends: an escape waypoint up to `dist` tiles away from the
        player-ship `threats`, or None when boxed in. To sail there follow `evasion_route`'s
        legs: a route planned afresh to this point knows the threat only as a cost and may pass it."""
        legs = self.evasion_route(pos, threats, hazards=hazards, dist=dist, min_clearance=min_clearance)
        return legs[-1] if legs else None

    def evasion_route(
        self,
        pos: tuple[float, float],
        threats: list[tuple[float, float]],
        *,
        hazards: tuple[Hazard, ...] | list[Hazard] = (),
        dist: int = 180,
        min_clearance: int = 3,
    ) -> list[tuple[int, int]] | None:
        """Waypoints (the shape `route` returns) of an escape from the player-ship `threats`.

        Where to: open water first, straight rays at `min_clearance`. Near a coast those all hit
        the shore within 64 tiles, so the search steps down (rays in tighter water with shorter
        runs, then any water the ship can sail to within `dist`) rather than leave the ship where
        the threat found it. The end is water, clear of hard hazards, and at least two cells
        farther from the nearest threat than the ship is now.

        How: every leg, from the ship's own position on, stays at least 0.75x as far from EACH
        threat as the ship is from that threat now, and outside every hard hazard. An end whose
        route cannot is dropped for the next best.

        None means boxed in by those rules: no such water within reach. With threats on several
        sides that can happen with water still open, when all of it lies past a closer pass of
        one of them."""
        if not threats:
            return None
        cell = self.cell
        sx, sy = self.to_cell(pos[0], pos[1])
        if self._depth[sy * self.w + sx] == 0:
            ap = self.approach_point(pos, min_clearance=1, max_radius=16)
            if ap is None:
                return None
            sx, sy = self.to_cell(ap[0], ap[1])
        threats = [(th[0], th[1]) for th in threats]
        asked = (sx, sy, tuple(threats), tuple(hazards), dist, min_clearance)
        if self._escape is not None and self._escape[0] == asked:
            return list(self._escape[1]) if self._escape[1] else None

        start_d = [ocean_dist(pos, th) for th in threats]
        keep = [_EVADE_KEEP_FRAC * d for d in start_d]
        # Each threat as a hard no-go circle, a little wider than the rule so a leg between two
        # allowed cells cannot dip inside it: the rays, the flood and the route search then all
        # refuse the same water. The route search lets a ship out of a hard hazard it lies in;
        # the weight makes that a last resort here, and the ends are picked without it.
        no_go = [
            Hazard(th[0], th[1], radius=k + min(cell, 0.5 * (d - k)), weight=1e6, hard=True, kind="threat")
            for th, d, k in zip(threats, start_d, keep)
        ]
        barred = list(hazards) + no_go
        too_near = self._hard_cover(no_go, None)
        in_hull = self._hard_cover(hazards, (sx, sy))

        def covered(nx: int, ny: int) -> bool:
            return too_near(nx, ny) or in_hull(nx, ny)

        answer = None
        ends = self._evasion_ends(pos, (sx, sy), threats, hazards, covered, dist, min_clearance, min(start_d))
        for tried, end in enumerate(ends):
            if tried >= _EVADE_TRIES:
                break
            legs = self.route(pos, end, hazards=barred, max_expansions=_EVADE_ROUTE_EXPANSIONS)
            if legs and legs[-1] == end and self._legs_keep(pos, legs, threats, keep):
                answer = legs
                break
        self._escape = (asked, answer)
        return list(answer) if answer else None

    @staticmethod
    def _legs_keep(pos, legs, threats, keep) -> bool:
        """True when the ship's track (its position, then each waypoint after the start cell's)
        never comes nearer a threat than that threat's `keep`."""
        track = [pos] + (legs[1:] if len(legs) > 1 else legs)
        for a, b in zip(track, track[1:]):
            dx, dy = ocean_offset(a, b)
            n = max(1, int(math.hypot(dx, dy) // 2))
            for i in range(n + 1):
                p = (a[0] + dx * i / n, a[1] + dy * i / n)
                if any(ocean_dist(p, th) < k for th, k in zip(threats, keep)):
                    return False
        return True

    def _evasion_ends(self, pos, start_c, threats, hazards, covered, dist: int, min_clearance: int,
                      start_nearest: float):
        """Escape end points (cell centres), best first, each stage only as the one before runs out."""
        cell = self.cell
        stages = [(min_clearance, 16, 64)]
        if min_clearance > 2:
            stages.append((2, cell, 48))
        if min_clearance > 1:
            stages.append((1, cell, 32))
        seen = set()
        for clearance_cells, step, min_run in stages:
            for end in self._evasion_rays(pos, threats, hazards, covered, dist, clearance_cells * cell, step,
                                          min_run, start_nearest):
                if end not in seen:
                    seen.add(end)
                    yield end
        for end in self._evasion_flood(start_c, threats, hazards, covered, dist, start_nearest):
            if end not in seen:
                yield end

    @staticmethod
    def _evasion_score(cand, nearest_threat: float, start_nearest: float, room_tiles: float, hazards) -> float:
        """Distance from the nearest threat + gained separation + open-water room, less a penalty
        for ending near NPC ship hazards or on the far side."""
        hz_pen = _EVADE_FAR_TILES * far_side(cand[1])
        for hz in hazards:
            hd = ocean_dist(cand, (hz.x, hz.y))
            if hd < hz.radius * 1.5:
                hz_pen += (hz.radius * 1.5 - hd) * 2.0
        return nearest_threat + 0.8 * (nearest_threat - start_nearest) + 0.5 * min(room_tiles, 80) - hz_pen

    def _evasion_rays(self, pos, threats, hazards, covered, dist: int, clearance_tiles: int, step: int,
                      min_run: int, start_nearest: float) -> list[tuple[int, int]]:
        """Ends of the 16 straight escape rays probed every `step` tiles, best score first. A ray
        ends where the water gets tighter than `clearance_tiles` or `covered` (a hard hazard, or
        too near a threat), and counts only if it ran `min_run` tiles first (or the full `dist`)."""
        w = self.w
        need = start_nearest + 2 * self.cell
        scores: dict[tuple[int, int], float] = {}
        for k in range(16):
            ang = k * (math.pi / 8.0)
            ux, uy = math.cos(ang), math.sin(ang)
            min_ray_cl = CLEARANCE_CAP * self.cell
            blocked_early = False
            end = None
            ran = 0
            for run in range(step, dist + 1, step):
                px = pos[0] + ux * run
                if px > self.wrap_east_cx * self.cell:
                    px -= self.wrap_width_cells * self.cell
                elif px < self.wrap_west_cx * self.cell:
                    px += self.wrap_width_cells * self.cell
                py = pos[1] + uy * run
                if self.wraps_ns:
                    py = wrap_y(py)
                elif py < 64 or py >= (self.h - 4) * self.cell:
                    blocked_early = True
                    break
                cx, cy = self.to_cell(px, py)
                cl = self._depth[cy * w + cx] * self.cell
                if cl < clearance_tiles or covered(cx, cy):
                    blocked_early = True
                    break
                if cl < min_ray_cl:
                    min_ray_cl = cl
                end, ran = (cx, cy), run
            if end is None or (blocked_early and ran < min_run):
                continue
            cand = self.to_world(end[0], end[1])
            nearest_threat = min(ocean_dist(cand, th) for th in threats)
            if nearest_threat < need:
                continue
            score = self._evasion_score(cand, nearest_threat, start_nearest, min_ray_cl, hazards)
            if score > scores.get(cand, -math.inf):
                scores[cand] = score
        return sorted(scores, key=scores.get, reverse=True)

    def _evasion_flood(self, start_c, threats, hazards, covered, dist: int,
                       start_nearest: float) -> list[tuple[int, int]]:
        """Last resort in a strait or harbour: breadth-first over the water the ship can actually
        sail (any clearance, nothing `covered`), at most `dist` tiles of steps and
        `_EVADE_FLOOD_CELLS` cells. The best-scoring cells that gain at least two cells of
        separation, best first."""
        cell = self.cell
        w = self.w
        need = start_nearest + 2 * cell
        start_k = start_c[1] * w + start_c[0]
        seen = {start_k}
        front = [start_k]
        gains = []
        budget = _EVADE_FLOOD_CELLS
        for _ in range(max(2, dist // cell)):
            nxt = []
            for ck in front:
                for nk in self._water_steps(ck, True):
                    if nk in seen:
                        continue
                    seen.add(nk)
                    ny, nx = divmod(nk, w)
                    if covered(nx, ny):
                        continue
                    nxt.append(nk)
                    at = (nx * cell + cell // 2, ny * cell + cell // 2)
                    nearest_threat = min(ocean_dist(at, th) for th in threats)
                    if nearest_threat >= need:
                        room = self._depth[nk] * cell
                        gains.append((self._evasion_score(at, nearest_threat, start_nearest, room, ()), at,
                                      nearest_threat, room))
            budget -= len(front)
            if not nxt or budget <= 0:
                break
            front = nxt
        # The hazard penalty only lowers a score: price it for the leaders alone
        leaders = {
            at: self._evasion_score(at, nearest_threat, start_nearest, room, hazards)
            for _, at, nearest_threat, room in heapq.nlargest(8, gains)
        }
        return sorted(leaders, key=leaders.get, reverse=True)

    def ways_home(self, pos: tuple[float, float]) -> list[tuple[int, int]]:
        """From the far side: places on ours just over each of its two borders that water leads to, the nearest first."""
        out = []
        for y in (SOUTH_Y - _HOME_IN, WRAP_NORTH_Y + _HOME_IN):
            for off in range(0, 513, 64):
                for x in {pos[0] - off, pos[0] + off}:
                    at = self.to_world(*self.to_cell(*self.place(x, y)))
                    if self.is_sailable(*at, 3) and self.reachable(pos, at):
                        out.append(at)
        return sorted(out, key=lambda at: ocean_dist(pos, at))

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
        sweeps fresh water for Fishing Spots; from the far side, which is not fished, the way back to ours."""
        if far_side(pos[1]):
            return next(iter(self.ways_home(pos)), None)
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
