"""The simulated ocean for the fishing runner (docs/SIM.md "The ocean").

`OceanWorld` is the server's side of one voyage: Prom Night on the real water of `map0.uoo` with its two seams,
Fishing Spots, what the nets bring up, sea monsters, NPC ships with cannons, passing player ships, Dockmasters, the
Spyglass and the ship's gumps. It speaks packets (sim/packets.py) and sits behind `sim.link.SimLink`, so the runner
under test is the unmodified `loop_fishing.FishingLoop` on the client's own world model. Numbers: harness/data/sim/
ocean.json. Time is virtual (sim/clock.py); the world runs on a heap of timed events, so open water costs little.

The voyage starts aboard at sea off a dock and ends with `VoyageOver` when the ship is docked, sunk or boarded. With `land`
docking puts Logan ashore beside the Dockmaster (at the guild house inside it, to be left by Eject), who launches the ship again
after `relaunch_s`. His walks are jumps (`walk_ashore`); anything else he does on land is not simulated (ocean_run ends the
voyage when he goes home).
"""
from __future__ import annotations

import functools
import heapq
import json
import math
import os
import random
import struct

import numpy as np

import boat_dock
import dockmasters
import fishing_combat as fc
import fishing_spot as fs
import ocean_nav
from hull import hull_tiles
from ocean_nav import (CELL, DIR_DELTAS, SOUTH_Y, WRAP_EAST_X, WRAP_HEIGHT, WRAP_NORTH_Y, WRAP_SOUTH_Y, WRAP_WEST_X, WRAP_WIDTH,
                       far_side, ocean_cheb, ocean_offset, wrap_dx, wrap_dy, wrap_x, wrap_y)
from sim import packets as P

DATA = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "data", "sim", "ocean.json")
VIEW_R = 18                 # the client's view range (S2C 0xC8)
SHIP_VIEW_R = 24            # ship multis show from farther out (captures: first seen 20-29 tiles off)
DOCK_GUMP = 0xC3F338D5
DOCK_MENU_CLILOC = 3006328
GUILD_STEPS = (4140, 1453)  # where Eject puts him, out of the guild house
DOCK_BUTTON_R = 16          # "That dockmaster is too far away." beyond it: crates went from 10-16 tiles (one refusal at 14)
NET, CORPSE, GOLD, DOUBLOON = 0x0DCA, 0x2006, 0x0EED, 0x0F33
FILLET = 0x1E1C
STACKS = frozenset({GOLD, DOUBLOON, NET, FILLET, 0x1E1E, 0x09CC, 0x44D1, 0x44D3, 0x0E21, 0x0F0C, 0x0F07, 0x0F0B, 0x0F09,
                    0x0F08, 0x0F06})
WEIGHT = {GOLD: 0.002, DOUBLOON: 0.002, NET: 1.0, FILLET: 0.1}
COMMANDS = {"[Forward": 0, "[ForwardRight": 1, "[Right": 2, "[BackwardRight": 3, "[Backward": 4, "[BackwardLeft": 5,
            "[Left": 6, "[ForwardLeft": 7}
COMPASS = ("North", "Northeast", "East", "Southeast", "South", "Southwest", "West", "Northwest")
HATCH = {0: 0x3EAE, 2: 0x3E65, 4: 0x3EB9, 6: 0x3E93}
TOWNS = ("Prevalia", "Cambria", "Andaria", "Terran", "Outpost", "Riverrun", "Horseshoe Bay", "Anchor's Rest",
         "Southreach Inn", "Shelter Island", "Old Jhelom", "Corpse Creek")


class VoyageOver(BaseException):
    """The voyage's end (`why`: docked, ship_sunk, timeout). BaseException: the runner's handlers let it through."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


def load(path: str = DATA) -> dict:
    with open(path, encoding="utf-8") as f:
        return json.load(f)


@functools.lru_cache(maxsize=None)
def hull(multi: int) -> tuple[np.ndarray, np.ndarray, frozenset]:
    """A ship multi's hull tiles round its origin: (dx, dy, {(dx, dy)})."""
    tiles = hull_tiles(multi)
    a = np.array(sorted(tiles), dtype=np.int64)
    return a[:, 0], a[:, 1], tiles


def sail(x: int, y: int, dx: int, dy: int) -> tuple[int, int]:
    """A ship's tile after a step of (dx, dy): over a seam it changes sides and gains no tile (x 4699 -> 31, 30 -> 4698; y
    30 -> 6111, 6112 -> 31: 18 crossings in the captures)."""
    nx, ny = wrap_x(x + dx), wrap_y(y + dy)
    return nx if nx == x + dx else nx - dx, ny if ny == y + dy else ny - dy


def cheb(ax, ay, bx, by) -> float:
    return ocean_cheb((ax, ay), (bx, by))


def view_dist(ax, ay, bx, by) -> float:
    """How far off a thing is as the server shows things, the Spyglass too: nothing is seen across a seam."""
    return max(abs(bx - ax), abs(by - ay))


def compass(ax, ay, bx, by) -> int:
    dx, dy = ocean_offset((ax, ay), (bx, by))
    return int((math.degrees(math.atan2(dx, -dy)) % 360 + 22.5) // 45) % 8


def rotate(dx: int, dy: int, facing: int) -> tuple[int, int]:
    """A deck offset given facing north, on a ship facing `facing`."""
    return {0: (dx, dy), 2: (-dy, dx), 4: (-dx, -dy), 6: (dy, -dx)}[facing & 6]


def multi_packet(serial: int, graphic: int, x: int, y: int) -> bytes:
    """0xF3 of a ship: data type 2 (a multi) at z -5."""
    p = bytearray(P.ground_item(serial, graphic, 1, x, y, -5))
    p[3] = 2
    return bytes(p)


def boat_move(serial, cs, moving, facing, x, y, entities) -> bytes:
    body = struct.pack(">IBBBIIiH", serial, cs & 0xFF, moving & 7, facing & 7, x, y, -5, len(entities))
    return P.var(0xF6, body + b"".join(struct.pack(">IIIi", s, ex, ey, ez) for s, ex, ey, ez in entities))


def quest_arrow(aid: int, serial: int, x: int, y: int, text: str) -> bytes:
    return P.var(0xFF, P.u32(0x1A) + b"\x00" + P.u16(aid) + b"\x00\x03" + P.u16(0) + P.u32(serial) + P.u32(x) + P.u32(y)
                 + P.i32(-5) + text.encode() + b"\x00")


def quest_arrow_cancel(aid: int) -> bytes:
    return P.var(0xFF, P.u32(0x1A) + b"\x01" + P.u16(aid))


def popup(serial: int, entries) -> bytes:
    return P.var(0xBF, P.u16(0x14) + P.u16(2) + P.u32(serial) + bytes([len(entries)])
                 + b"".join(P.u32(c) + P.u16(i) + P.u16(0) for c, i in entries))


def skills(values: dict[int, int]) -> bytes:
    return P.var(0x3A, b"\x00" + b"".join(P.u16(i + 1) + P.u16(v) + P.u16(v) + b"\x00" for i, v in values.items()) + b"\x00\x00")


def cooldown_text(s: float) -> str:
    s = max(1, int(math.ceil(s)))
    return f"{s // 60}m {s % 60}s" if s >= 60 else f"{s}s"


class Ship:
    """Any ship but ours."""
    __slots__ = ("serial", "name", "kind", "multi", "x", "y", "facing", "cs", "balls", "hostile", "engaged", "crew", "seen",
                 "next_fire", "token", "radius", "hue", "until", "heading", "hunter", "infamy", "fx", "fy", "aim", "board_t", "leave_t", "salvo", "guns", "slowed")

    def __init__(self, serial, name, kind, multi, x, y, facing, cs):
        self.serial, self.name, self.kind, self.multi = serial, name, kind, multi
        self.x, self.y, self.facing, self.cs = x, y, facing, cs
        self.balls, self.hostile, self.engaged, self.crew, self.seen = 0, False, False, [], False
        self.next_fire = 0.0
        self.token, self.radius, self.hue, self.until, self.heading = 0, 0, 2102, None, None
        self.hunter, self.infamy, self.leave_t, self.salvo, self.guns, self.slowed = None, 0, None, 0, 0, 0.0
        self.fx, self.fy = float(x), float(y)

    @property
    def graphic(self) -> int:
        return self.multi + (self.facing >> 1)


class Spot:
    __slots__ = ("serial", "x", "y", "props", "left", "spawned", "castaway", "seen", "throws")

    def __init__(self, serial, x, y, props, left, castaway):
        self.serial, self.x, self.y, self.props, self.left = serial, x, y, props, left
        self.spawned, self.castaway, self.seen, self.throws = False, castaway, False, 0


class Mob:
    """A monster. Aboard: `off` is its deck offset facing north; in the water: a place of its own."""
    __slots__ = ("serial", "kind", "spec", "hits", "x", "y", "off", "swing_t", "chew_t", "t0")

    def __init__(self, serial, kind, spec, x, y, off, t):
        self.serial, self.kind, self.spec, self.hits = serial, kind, spec, float(spec["hits"])
        self.x, self.y, self.off, self.t0 = x, y, off, t
        self.swing_t, self.chew_t = t + 2.0, t + 4.0


class Player:
    """Logan, with the fields SimLink reads."""
    def __init__(self, serial, hits):
        self.serial, self.hits, self.hits_max = serial, float(hits), hits
        self.x = self.y = self.d = 0
        self.z = -2
        self.off = (0, 2)
        self.name, self.body, self.dead = "Logan Wolf", 400, False


class OceanWorld:
    # every walkable deck tile facing north but the mast (loop_fishing.FishingLoop._CANONICAL_DECK_N, live 20261231)
    DECK = ((0, -4), (0, -3), (0, -2), (-1, -1), (0, -1), (1, -1), (-1, 0), (1, 0), (-1, 1), (0, 1), (1, 1), (-1, 2), (0, 2),
            (1, 2), (0, 3), (0, 4))

    def __init__(self, sc: dict, seed: int = 0, *, start: tuple[int, int] | None = None, hunters_per_hour: float = 0.0,
                 ocean_map=None, land: bool = False):
        self.sc, self.seed, self.rng = sc, seed, random.Random(seed)
        self.land, self.ashore, self.docked_t = land, None, -1e9     # the dock whose Dockmaster keeps the ship, since when
        self.indoors = False                # in the guild house
        self.launched = False               # the ship is, and he has not embarked yet
        self.om = ocean_map or ocean_nav.OceanMap.load()
        self.water = self.om.tiles
        self.t = 0.0
        self.out: list[bytes] = []
        self.heap: list = []
        self.n = 0
        self._next_serial = 0x40100000
        self._gump_serial = 0x09000000
        self.m = {k: 0 for k in (
            "throws", "spots", "small", "large", "crab", "lobster", "unique", "spawns", "kills", "serpents", "nets_dropped",
            "nets_banked", "nets_looted", "gold", "doubloons", "crates", "castaways", "contracts", "net_breaks", "spyglasses",
            "scans", "repairs", "volleys", "balls", "hull_lost", "sails_lost", "guns_lost", "hits_lost", "blocked", "tiles",
            "turns", "commands", "heal_potions", "bandages", "npc_engaged", "player_contacts", "hunters", "hunter_volleys", "sargassos", "board_tries", "boarded", "swings", "relaunches",
            "castaways_home", "seam_crossings", "far_s")}
        self.m.update(min_hull=1.0, min_hits=1.0, docked=False, deaths=0, sunk=False, sunk_by=None, skill_sum=0.0, hull_lost_to={},
                      hits_lost_to={}, kills_by={})
        sh, me = sc["ship"], sc["logan"]
        self.player = Player(me["serial"], me["hits"])
        self.pack, self.hold = me["pack"], sh["hold"]
        self.items: dict[int, dict] = {}
        self.opened: set[int] = set()
        self.mobs: dict[int, Mob] = {}
        self.corpses: dict[int, dict] = {}
        self.gumps: dict[int, tuple[int, float]] = {}   # gump id -> (serial open now, when)
        # the ship
        self.x = self.y = 0
        self.facing, self.rel, self.ship_token = 2, None, 0
        self.still_since = 0.0
        self.turning = False
        self.g = {k: float(v) for k, v in sh["max"].items()}
        self.last_combat = -1e9
        self.in_fray = False
        self.repair = None                  # (part, done at)
        self.repair_ready_t = 0.0
        self.fortune_until = self.fortune_ready = 0.0
        self.shows_sargasso = False
        self.weed: dict[tuple[int, int], float] = {}        # Sargasso seaweed -> till when
        self.slowed = 0.0                       # we are, till then
        self.hotbars: set[int] = set()
        # Logan
        self.war = False
        self.target = None
        self.swing_t = 0.0
        self.use_t = self.lift_t = -1e9
        self.potion_t = self.holy_t = -1e9
        self.bandage_until = None
        self.cursor = None                  # (id, what, item)
        self.held = None
        self.throw_t = -1e9
        # the Spyglass
        self.spying = False
        self.scan_t = -1e9
        self.spy_rows: list = []
        self.arrow = None
        self.spy_serial = None
        self.castaways: dict[int, dict] = {}
        self._contacts: dict[int, float] = {}
        self._kit()
        self._place(start)
        self._populate(hunters_per_hour)
        self.near: list[Ship] = []
        self.near_spots: list[Spot] = []
        self.dock = None
        self.at(0.0, self._slow)
        self.at(0.0, self._look)
        self.at(3.0, self._bars)
        self.at(1.0, self._second)
        self.at(self.rng.uniform(*sh["crew_repair"]["every_s"]), self._crew_repair)

    # ------------------------------------------------------------ plumbing
    def at(self, t: float, fn, *args):
        self.n += 1
        heapq.heappush(self.heap, (t, self.n, fn, args))

    def after(self, dt: float, fn, *args):
        self.at(self.t + dt, fn, *args)

    def run_until(self, t: float):
        while self.heap and self.heap[0][0] <= t:
            due, _, fn, args = heapq.heappop(self.heap)
            self.t = max(self.t, due)
            fn(*args)
        self.t = max(self.t, t)

    def send(self, *pkts):
        self.out.extend(pkts)

    def drain(self) -> list[bytes]:
        out, self.out = self.out, []
        return out

    def _ev(self, ev, /, **f):
        pass

    def intent(self, kind, text):
        pass

    def pets(self):
        return []

    def serial(self) -> int:
        self._next_serial += 1
        return self._next_serial

    def _sys(self, text: str):
        self.send(P.system_text(text))

    def _gump(self, gid: int, layout: str, lines) -> int:
        self._gump_serial += 1
        self.gumps[gid] = (self._gump_serial, self.t)
        self.send(P.gump(self._gump_serial, gid, layout, lines))
        return self._gump_serial

    # ------------------------------------------------------------ setting up
    def _item(self, graphic, amount=1, cont=None, hue=0, name=None, **extra) -> int:
        s = self.serial()
        self.items[s] = {"g": graphic, "n": amount, "c": cont, "hue": hue, "name": name, **extra}
        return s

    def _kit(self):
        f, s = self.sc["fisher"], self.sc["logan"]["supplies"]
        pk = self.pack
        for g, k in ((0x0E21, "bandage"), (0x0F0C, "heal"), (0x0F07, "cure"), (0x0F0B, "refresh"), (0x0F09, "strength"),
                     (0x0F08, "agility"), (0x0F06, "resist")):
            self._item(g, s[k], pk)
        for _ in range(s["repair_kits"]):
            self._item(0x649E, 1, pk, name="ship repair kit")
        self._item(0x70D5, s["food"], pk, name="fish feast")
        self._item(0x0F9F, 1, pk, name="scissors")
        n = f["net"]
        bonus, uses = f["leathers"][n["leather"]]
        self.net_bonus = bonus + 4 * n["exceptional"] + 8 * n["mastercrafted"]
        uses += 50 + 25 * n["exceptional"] + 25 * n["mastercrafted"]
        for _ in range(n["count"]):
            self._item(NET, 1, pk, name=f"{'exceptional ' * n['exceptional']}{n['leather']} fishing net", uses=uses)
        g = f["spyglass"]
        reach, uses = f["metals"][g["metal"]]
        self.spy_r = round(f["spy_base"] + reach + 10 * g["exceptional"] + 10 * g["mastercrafted"] + f["spy_ship"])
        uses += 50 + 25 * g["exceptional"] + 25 * g["mastercrafted"]
        for _ in range(g["count"]):
            self._item(0x14F5, 1, pk, name=f"{'exceptional ' * g['exceptional']}{g['metal']} spyglass", uses=uses)
        self.spy_pr = round((f["spy_base"] + reach + 10 * g["exceptional"] + 10 * g["mastercrafted"] + f["spy_ship"]) / 2)
        self.trident = self.serial()

    def _place(self, start):
        if start is None:
            start = self.om.approach_point((4156, 1419), min_clearance=3, max_radius=60) or (4200, 1400)
        self.x, self.y = int(start[0]), int(start[1])
        for f in (2, 0, 4, 6):
            if self._hull_free(self.x, self.y, f):
                self.facing = f
                break
        else:
            raise ValueError(f"no room for the ship at {start}")
        self._carry()

    def _sea(self, clearance: int, away: float = 0.0, rng=None, far: bool = False) -> tuple[int, int]:
        rng, cells = rng or self.rng, self._cells(clearance, far)
        while True:
            cy, cx = cells[rng.randrange(len(cells))]
            x, y = self.om.to_world(int(cx), int(cy))
            if cheb(x, y, self.x, self.y) >= away:
                return x + rng.randrange(-1, 2), y + rng.randrange(-1, 2)

    @functools.lru_cache(maxsize=8)
    def _cells(self, clearance: int, far: bool) -> np.ndarray:
        """Water of our side, or of the `far` one (ocean_nav.SOUTH_Y)."""
        c = self.om.clearance
        a = np.argwhere(c >= clearance)
        lo, hi = (SOUTH_Y // CELL, WRAP_SOUTH_Y // CELL - 1) if far else (24, 990)
        return a[(a[:, 0] > lo) & (a[:, 0] < hi) & (a[:, 1] > WRAP_WEST_X // 4) & (a[:, 1] < WRAP_EAST_X // 4 - 1)]

    def _populate(self, hunters_per_hour: float):
        sp, np_, ps = self.sc["spots"], self.sc["npc_ships"], self.sc["player_ships"]
        self.spots = [self._new_spot() for _ in range(sp["count"])]
        names = np_["names"]
        weights = [n[2] for n in names]
        self.ships: list[Ship] = []

        def npc_ships(n: int, rng, far: bool):
            for fac, size, _w in rng.choices(names, weights, k=n):
                z = np_["sizes"][size]
                x, y = self._sea(4, 40, rng, far)
                s = Ship(self.serial(), f"a {fac} {size}" if size in ("carrack", "galleon", "longship") else f"a {size} {fac} ship",
                         "npc", z["multi"], x, y, rng.randrange(4) * 2, rng.randint(*z["cs"]))
                s.balls, s.hostile = z["balls"], fac not in np_["passive"]
                s.crew = [(self.serial(), f"a {fac} captain"), (self.serial(), f"a {fac} crewman")]
                self.ships.append(s)
        npc_ships(np_["count"], self.rng, False)
        self.players: list[Ship] = []
        if ps["per_hour"]:
            self.after(self.rng.expovariate(ps["per_hour"] / 3600.0), self._player_ship)
        if hunters_per_hour:
            self.after(self.rng.expovariate(hunters_per_hour / 3600.0), self._hunter, hunters_per_hour)
        self.docks = []
        for d in dockmasters.load_dockmasters(None):
            if d.get("facet") == 0 and not d.get("hidden"):
                self.docks.append({"id": d["id"], "name": d["name"], "x": int(d["x"]), "y": int(d["y"]), "serial": self.serial(),
                                   "seen": False})
        # the far side, by chances of its own: a seed's voyage on our side is what it was without one
        rng = random.Random(f"far side {self.seed}")
        self.spots += [self._new_spot(rng=rng, far=True) for _ in range(sp["count_far"])]
        npc_ships(np_["count_far"], rng, True)
        self.by_serial = {s.serial: s for s in self.ships}
        self._xy = np.array([(s.x, s.y) for s in self.ships], dtype=np.float64).reshape(-1, 2)

    def _new_spot(self, away: float = 0.0, rng=None, far: bool = False) -> Spot:
        sp, rng = self.sc["spots"], rng or self.rng
        x, y = self._sea(4, away, rng, far)
        props = [(self.serial(), x + dx, y + dy, g, z) for dx, dy, g, z in rng.choice(sp["props"])]
        return Spot(self.serial(), x, y, props, sp["throws"], rng.random() < sp["castaway_p"])

    def login_packets(self) -> list[bytes]:
        pl = self.player
        self.send(P.login(pl.serial, pl.body, pl.x, pl.y, pl.z), P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d),
                  P.name(pl.serial, pl.name), P.equip(self.pack, 0x0E75, 0x15, pl.serial),
                  P.equip(self.trident, fc.TRIDENT_GRAPHIC, 0x02, pl.serial),
                  skills({18: int(self.sc["fisher"]["fishing"] * 10), 51: 1200, 27: 1200, 17: 800, 1: 800}),
                  P.mana(pl.serial, 100, 100), P.stam(pl.serial, 100, 100))
        self._hits()
        self._weigh()
        self._show_ship()
        self.hotbars = {fc.GUMP_SHIP_STATUS, fc.GUMP_SHIP_ABILITIES}
        self._bar_status()
        self._bar_abilities()
        return []

    # ------------------------------------------------------------ our ship
    def _hull_free(self, x: int, y: int, facing: int) -> bool:
        dx, dy, tiles = hull(self.sc["ship"]["multi"] + (facing >> 1))
        xs, ys = x + dx, y + dy
        seam = (xs >= WRAP_EAST_X) | (xs < WRAP_WEST_X - 1)
        ok = self.water[ys, np.clip(xs, 0, self.water.shape[1] - 1)] | seam     # (the rows past the other seam show what lies over it)
        if not ok.all():
            return False
        for s in getattr(self, "near", ()):
            if cheb(x, y, s.x, s.y) < 18:
                ox, oy = ocean_offset((x, y), (s.x, s.y))
                if any((ox + a, oy + b) in tiles for a, b in hull(s.graphic)[2]):
                    return False
        for sp in getattr(self, "near_spots", ()):
            if cheb(x, y, sp.x, sp.y) < 14 and any(ocean_offset((x, y), (px, py)) in tiles for _s, px, py, _g, _z in sp.props):
                return False
        return True

    def _into_us(self, x: int, y: int, multi: int) -> bool:
        """Whether another ship's hull at (x, y) would lie over ours."""
        if cheb(x, y, self.x, self.y) > 24:
            return False
        ours = hull(self.sc["ship"]["multi"] + (self.facing >> 1))[2]
        ox, oy = ocean_offset((self.x, self.y), (x, y))
        return any((ox + a, oy + b) in ours for a, b in hull(multi)[2])

    def _carry(self):
        """Logan and the boarders stand where the ship has taken them: over the seam too they stay beside its origin, and
        cross when it does (0 of 1,648 live steps there had anyone on the other side)."""
        pl = self.player
        ox, oy = rotate(*pl.off, self.facing)
        pl.x, pl.y = self.x + ox, self.y + oy
        for m in self.mobs.values():
            if m.off is not None:
                ox, oy = rotate(*m.off, self.facing)
                m.x, m.y = self.x + ox, self.y + oy
        for c in self.corpses.values():
            if c["off"] is not None:
                ox, oy = rotate(*c["off"], self.facing)
                c["x"], c["y"] = self.x + ox, self.y + oy

    def _aboard(self) -> list:
        sh, pl = self.sc["ship"], self.player
        ents = [(pl.serial, pl.x, pl.y, -2)]
        for _n, ser, dx, dy in sh["crew"]:
            ox, oy = rotate(dx, dy, self.facing)
            ents.append((ser, self.x + ox, self.y + oy, -2))
        ox, oy = rotate(0, -4, self.facing)
        ents.append((self.hold, self.x + ox, self.y + oy, -5))
        ents += [(m.serial, m.x, m.y, -2) for m in self.mobs.values() if m.off is not None]
        ents += [(s, c["x"], c["y"], -2) for s, c in self.corpses.items() if c["off"] is not None]
        for i, (s, c) in enumerate(self.castaways.items()):
            if c["aboard"]:
                ox, oy = rotate(0, 3 + i % 2, self.facing)
                c["x"], c["y"] = self.x + ox, self.y + oy
                ents.append((s, c["x"], c["y"], -2))
        return ents

    def _show_ship(self):
        """The ship as the server sends it afresh: its multi, the hatch, the crew, and everyone's new tile."""
        sh, pl = self.sc["ship"], self.player
        self.send(multi_packet(sh["serial"], sh["multi"] + (self.facing >> 1), self.x, self.y))
        ox, oy = rotate(0, -4, self.facing)
        self.send(P.ground_item(self.hold, HATCH[self.facing], 1, self.x + ox, self.y + oy, -5),
                  P.names([(self.hold, "ship's hold")]))
        for n, ser, dx, dy in sh["crew"]:
            ox, oy = rotate(dx, dy, self.facing)
            self.send(P.mobile(ser, 400, self.x + ox, self.y + oy, -2, noto=2), P.name(ser, n))
        self.send(P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d, flags=0x40 if self.war else 0))
        for m in self.mobs.values():
            if m.off is not None:
                self.send(P.move(m.serial, m.x, m.y, -2))

    def _speed_cs(self) -> int:
        sh = self.sc["ship"]
        cs = sh["fwd_cs"] if self.rel in (0, 1, 7) else sh["strafe_cs"]
        return round(cs / (1 - sh["sail_damage_slow"] * (1 - self.g["sails"] / sh["max"]["sails"])))

    def _command(self, text: str):
        self.m["commands"] += 1
        if text == "[Embark" and self.launched:
            self._embark()
        if self.ashore is not None:
            return
        if text == "[Stop":
            self._halt()
        elif text in ("[TurnLeft", "[TurnRight"):
            self.after(self.rng.uniform(*self.sc["ship"]["turn_s"]), self._turn, 2 if text == "[TurnRight" else -2)
        elif text in COMMANDS:
            self.ship_token += 1
            self.rel = COMMANDS[text]
            self.after(self.rng.uniform(*self.sc["ship"]["cmd_lag_s"]), self._step, self.ship_token)
        elif text == "[Holylight":
            self._holylight()
        elif text in ("[ShipHotbars", "[AbilitiesHotbar"):
            self.hotbars |= {fc.GUMP_SHIP_STATUS} if text == "[ShipHotbars" else {fc.GUMP_SHIP_ABILITIES}
            self._bar_status()
            self._bar_abilities()

    def _halt(self):
        if self.rel is not None:
            self.rel = None
            self.still_since = self.t
        self.ship_token += 1

    def _turn(self, by: int):
        f = (self.facing + by) % 8
        if not self._hull_free(self.x, self.y, f):
            self.m["blocked"] += 1
            return
        self.facing = f
        self.m["turns"] += 1
        self._carry()
        self.send(P.delete(self.sc["ship"]["serial"]))
        self._show_ship()

    def _step(self, token: int):
        if token != self.ship_token or self.rel is None or self.m["sunk"]:
            return
        d = (self.facing + self.rel) % 8
        dx, dy = DIR_DELTAS[d]
        x, y = sail(self.x, self.y, dx, dy)
        if not self._hull_free(x, y, self.facing):
            self.m["blocked"] += 1          # the server says nothing (no such line in any capture): the ship lies still
            self._halt()
            return
        if max(abs(x - self.x), abs(y - self.y)) > 1000:
            # over a seam: what is in view there is sent afresh, the client has dropped it all
            self.m["seam_crossings"] += abs(y - self.y) > 1000
            for o in (*self.near, *self.near_spots):
                o.seen = False
            if self.dock is not None:
                self.dock["seen"] = False
        self.x, self.y = x, y
        self.m["tiles"] += 1
        self._carry()
        if self._in_weed(x, y, self.sc["ship"]["multi"] + (self.facing >> 1)):
            self.slowed = self.t + self.sc["sargasso"]["slow_s"]
        cs = self._speed_cs()
        if self.t < self.slowed:
            cs = round(cs / (1 - self.sc["sargasso"]["slow"]))
        self.send(boat_move(self.sc["ship"]["serial"], cs, d, self.facing, x, y, self._aboard()))
        self.after(cs * 0.01 + self.sc["ship"]["step_extra_s"], self._step, token)

    def _enter_fray(self):
        self.last_combat, self.in_fray = self.t, True

    def hurt_ship(self, part: str, n: float, by: str):
        if self.ashore is not None:
            return
        n = min(n, self.g[part])
        self.g[part] -= n
        self.m[f"{part}_lost"] += n
        self._enter_fray()
        if part == "hull":
            self.m["hull_lost_to"][by] = self.m["hull_lost_to"].get(by, 0) + round(n)
            self.m["min_hull"] = min(self.m["min_hull"], self.g["hull"] / self.sc["ship"]["max"]["hull"])
            if self.g["hull"] <= 0 and not self.m["sunk"]:
                self.m["sunk"], self.m["sunk_by"] = True, by
                self._sys("Your ship has been sunk.")
                self.send(P.delete(self.sc["ship"]["serial"]))
                raise VoyageOver("ship_sunk")

    # ------------------------------------------------------------ gumps of the ship
    def _bars(self):
        if self.ashore is not None:
            self.after(3.0, self._bars)
            return
        if fc.GUMP_SHIP_STATUS in self.hotbars:
            self._bar_status()
        if fc.GUMP_SHIP_ABILITIES in self.hotbars:
            self._bar_abilities()
        self.after(3.0, self._bars)

    def _bar_status(self):
        top = self.sc["ship"]["max"]
        v = []
        for k in ("hull", "sails", "guns"):
            v += [k.capitalize(), f"{round(self.g[k])}/{top[k]}", f"{round(100 * self.g[k] / top[k])}%"]
        self._gump(fc.GUMP_SHIP_STATUS, "".join(f"{{ text 40 {10 + 20 * i} 149 {i} }}" for i in range(10)),
                   [self.sc["ship"]["name"], *v])

    def _cooldown(self) -> float:
        """Seconds of repair cooldown left: dropped with the fray (know 17464)."""
        if self.t - self.last_combat >= self.sc["ship"]["fray_s"]:
            return 0.0
        return max(0.0, self.repair_ready_t - self.t)

    def _bar_abilities(self):
        cd = self._cooldown() if self.repair is None else 0.0
        fort = self.fortune_ready - self.t
        lines = ["No Ability Installed", "Sargasso" if self.shows_sargasso else "Mariner's Fortune", "Ready" if fort <= 0 else cooldown_text(fort),
                 "Ready" if cd <= 0 else cooldown_text(cd)]
        btn = "{ button 32 232 2151 2154 1 0 7 }" if fort <= 0 else "{ button 32 232 9721 9724 1 0 7 }"
        self._gump(fc.GUMP_SHIP_ABILITIES, "{ text 70 150 2404 0 }{ text 70 193 2404 0 }" + btn
                   + "{ text 70 226 2606 1 }{ text 113 245 2655 2 }{ button 68 249 2223 2223 1 0 8 }{ button 89 249 2224 2224 1 0 9 }{ text 70 279 2404 0 }{ button 246 200 9909 9909 1 0 14 }"
                     "{ button 276 195 2151 2154 1 0 15 }{ button 313 200 9903 9903 1 0 16 }{ text 267 286 2655 3 }"
                     "{ button 272 254 2151 2154 1 0 13 }", lines)

    def _kit_gump(self):
        sh = self.sc["ship"]
        lines = []
        for k in ("hull", "sails", "guns"):
            lines += [k.capitalize(), f"{round(self.g[k])}/{sh['max'][k]} ({100 * self.g[k] / sh['max'][k]:.1f}%)", "Repair Amount",
                      f"{round(sh['repair_pct'][k] * sh['max'][k])}"]
        lay = "{ button 35 140 2151 2154 1 0 2 }{ button 35 193 2151 2154 1 0 3 }{ button 35 241 2151 2154 1 0 4 }"
        if self.repair is not None:
            lines.append("Repairs Underway")
        elif self._cooldown() > 0:
            n = len(lines)
            lines += ["Repair Cooldown", cooldown_text(self._cooldown()), "Fray Remaining",
                      cooldown_text(sh["fray_s"] - (self.t - self.last_combat))]
            lay += f"{{ text 93 291 149 {n} }}{{ text 128 313 149 {n + 1} }}{{ text 263 291 149 {n + 2} }}{{ text 299 313 149 {n + 3} }}"
        else:
            lines.append("Ready for Repairs")
        self._gump(fc.GUMP_REPAIR_KIT, lay, lines)

    def _repair_done(self, part: str):
        sh = self.sc["ship"]
        if self.repair is None:
            return
        self.repair = None
        self.g[part] = min(sh["max"][part], self.g[part] + sh["repair_pct"][part] * sh["max"][part])
        self.repair_ready_t = self.t + sh["repair_cooldown_s"]
        self.m["repairs"] += 1
        self._sys(f"{part.capitalize()} repaired!")

    def _crew_repair(self):
        cr = self.sc["ship"]["crew_repair"]
        part = self.rng.choice(("hull", "sails", "guns"))
        top = self.sc["ship"]["max"][part]
        if self.ashore is None:                 # (docked she stays as she is: user's test 2027-01-01)
            self.g[part] = min(top, self.g[part] + cr[part] * top)
        self.after(self.rng.uniform(*cr["every_s"]), self._crew_repair)

    # ------------------------------------------------------------ C2S
    def c2s(self, p: bytes):
        pid = p[0]
        ser = int.from_bytes(p[1:5], "big") if len(p) >= 5 else 0
        if pid == 0x03:
            self._say(p[8:].split(b"\0")[0].decode("latin1"))
        elif pid == 0x06:
            self._dclick(ser)
        elif pid == 0x02:
            self._walk(p)
        elif pid == 0x05:
            self.target = ser
        elif pid == 0x07:
            self._lift(ser, int.from_bytes(p[5:7], "big"))
        elif pid == 0x08:
            self._drop(ser, int.from_bytes(p[18:22], "big"))
        elif pid == 0x09:
            self._click(ser)
        elif pid == 0x6C:
            self._targeted(int.from_bytes(p[2:6], "big"), int.from_bytes(p[7:11], "big"),
                           (int.from_bytes(p[11:15], "big"), int.from_bytes(p[15:19], "big")))
        elif pid == 0x72:
            self.war = bool(p[1])
            self.send(P.warmode(self.war))
        elif pid == 0xB1:
            self._reply(int.from_bytes(p[3:7], "big"), int.from_bytes(p[7:11], "big"), int.from_bytes(p[11:15], "big"))
        elif pid == 0xBF:
            sub = int.from_bytes(p[3:5], "big")
            if sub == 0x13:
                self._popup(int.from_bytes(p[5:9], "big"))
            elif sub == 0x15 and int.from_bytes(p[5:9], "big") == self.player.serial and self.indoors:
                self.indoors = False
                self.walk_ashore(GUILD_STEPS)
            elif sub == 0x15 and self._dock_by(int.from_bytes(p[5:9], "big")):
                self.after(0.05, self._dock_gump)
        elif pid == 0xFF and p[3:7] == b"\0\0\0\x09":
            n = int.from_bytes(p[8:10], "big")
            asked = [int.from_bytes(p[10 + 4 * i:14 + 4 * i], "big") for i in range(n)]
            named = [(s, self._name_of(self.items[s])) for s in asked if s in self.items]
            if named:
                self.send(P.names(named))

    @staticmethod
    def _name_of(it: dict) -> str:
        name = it["name"] or {GOLD: "gold coin", DOUBLOON: "doubloon", FILLET: "raw fish fillet"}.get(it["g"], "fish")
        return f"{name} : {it['n']}" if it["n"] > 1 else name

    def _say(self, text: str):
        if text.startswith("["):
            self._command(text)
        elif "i will take thee" in text.lower():
            self._take_castaway()

    def _busy(self) -> bool:
        """The server's 0.5 s between item uses (cliloc 500119)."""
        if self.t - self.use_t < 0.5:
            self.send(P.cliloc(500119))
            return True
        self.use_t = self.t
        return False

    def _dclick(self, ser: int):
        sp = next((s for s in self.near_spots if any(p[0] == ser for p in s.props)), None)
        if sp is not None:
            if not self._busy():            # a net is an item use too: 24 of 24 items used within 0.45 s of one were refused live
                self._throw(sp, ser)
            return
        if self._dock_by(ser):
            self._dock_gump()
            return
        if ser in (self.pack, self.hold) or ser in self.corpses:
            self._open(ser)
            return
        it = self.items.get(ser)
        if it is None or it["c"] != self.pack or self._busy():
            return
        g, lo = it["g"], self.sc["logan"]
        if g == 0x14F5:
            self._use_spyglass(ser)
        elif g == 0x649E:
            self._kit_gump()
        elif g in (0x0E21, 0x0F9F):
            self.cursor = (self.serial(), "bandage" if g == 0x0E21 else "cut", ser)
            self.send(P.cursor(self.cursor[0], 2 if g == 0x0E21 else 0))
        elif g == 0x0F0C:
            left = lo["potion_s"] - (self.t - self.potion_t)
            if left > 0:
                self._sys(f"You must wait {math.ceil(left)} seconds before using another healing potion.")
                return
            self.potion_t = self.t
            self._spend(ser)
            self.m["heal_potions"] += 1
            self._heal(self.rng.uniform(*lo["potion_heal"]))
        elif g in (0x0F07, 0x0F0B):
            self._spend(ser)
        elif g in (0x0F09, 0x0F08, 0x0F06, 0x70D5):
            title, icon = {0x0F09: ("Strength", 1047), 0x0F08: ("Agility", 1048), 0x0F06: ("Magic Resist", 1049),
                           0x70D5: ("Food Satisfaction", 1050)}[g]
            self._spend(ser)
            self.send(P.buff(self.player.serial, icon, 0, title, ""))
            self.after(1200.0, lambda: self.send(P.buff_remove(self.player.serial, icon)))

    def _spend(self, ser: int, n: int = 1):
        it = self.items[ser]
        it["n"] -= n
        if it["n"] <= 0:
            del self.items[ser]
            self.send(P.delete(ser))
        elif it["c"] in self.opened:
            self._show(ser)
        self._weigh()

    def _show(self, ser: int):
        it = self.items[ser]
        self.send(P.contained(ser, it["g"], it["n"], it["c"], hue=it["hue"]))

    def _open(self, ser: int):
        pl = self.player
        if ser in self.corpses:
            c = self.corpses[ser]
            if cheb(pl.x, pl.y, c["x"], c["y"]) > 2:
                self._sys("That is too far away.")
                return
        elif ser == self.hold:
            ox, oy = rotate(0, -4, self.facing)
            if cheb(pl.x, pl.y, self.x + ox, self.y + oy) > 2:
                self._sys("That is too far away.")
                return
        self.opened.add(ser)
        self.send(P.open_container(ser, 0x3C))
        for s, it in self.items.items():
            if it["c"] == ser:
                self._show(s)

    def _click(self, ser: int):
        ca = self.castaways.get(ser)
        if ca is not None:
            self.send(P.says(ser, ca["name"], f"{ca['name']} the castaway", kind=6), P.says(ser, ca["name"], f"({ca['town']})"))

    def _targeted(self, cid: int, ser: int, at: tuple[int, int]):
        if self.cursor is None or cid != self.cursor[0]:
            return
        _, what, item = self.cursor
        self.cursor = None
        if what == "ship":
            self._launch(at)
            return
        if item not in self.items:
            return
        if what == "bandage":
            if ser == self.player.serial and self.bandage_until is None:
                self._spend(item)
                self.m["bandages"] += 1
                self.bandage_until = self.t + self.sc["logan"]["bandage_s"]
                self.send(P.cliloc(500956))
                self.at(self.bandage_until, self._bandaged)
        elif ser in self.items and self.items[ser]["g"] in self.sc["spots"]["unique_graphics"]:
            del self.items[ser]
            self.send(P.delete(ser))
            self._give(FILLET, self.rng.randint(4, 12), self.pack)

    def _bandaged(self):
        self.bandage_until = None
        if not self.player.dead:
            self._heal(self.rng.uniform(*self.sc["logan"]["bandage_heal"]))
            self._sys("You finish applying the bandages.")

    def _holylight(self):
        lo = self.sc["logan"]
        if self.t - self.holy_t >= lo["holylight_s"]:
            self.holy_t = self.t
            self._heal(self.rng.uniform(*lo["holylight_heal"]))
            self._sys("Holy Symbols Remaining: 50")

    # ------------------------------------------------------------ Logan
    def _hits(self):
        pl = self.player
        self.send(P.hits(pl.serial, max(0, round(pl.hits)), pl.hits_max))

    def _heal(self, n: float):
        pl = self.player
        if not pl.dead:
            pl.hits = min(pl.hits_max, pl.hits + n)
            self._hits()

    def hurt(self, n: float, by: str):
        pl = self.player
        if pl.dead or n <= 0 or self.ashore is not None:
            return
        n = min(n, pl.hits)
        pl.hits -= n
        self.m["min_hits"] = min(self.m["min_hits"], pl.hits / pl.hits_max)
        self.m["hits_lost"] += n
        self.m["hits_lost_to"][by] = self.m["hits_lost_to"].get(by, 0) + round(n, 1)
        self._hits()
        if round(pl.hits) <= 0:
            pl.hits, pl.dead, pl.body = 0.0, True, 0x192
            self.m["deaths"] += 1
            self.m["killed_by"] = by
            self.send(b"\x2c\x00", P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1))

    def _walk(self, p: bytes):
        pl = self.player
        seq, d = p[2], p[1] & 7
        if d != pl.d:
            pl.d = d
            self.send(P.confirm_walk(seq))
            return
        dx, dy = DIR_DELTAS[d]
        to = (int(wrap_dx(self.x, pl.x)) + dx, int(wrap_dy(self.y, pl.y)) + dy)
        off = rotate(*to, (8 - self.facing) % 8)
        if off not in self.DECK or any(m.off == off for m in self.mobs.values()):
            self.send(P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))
            return
        pl.off = off
        self._carry()
        if self.repair is not None:
            self.repair = None              # a repair fails when the player moves (know 11877)
            self._sys("You have moved and your repair attempt fails.")
        self.send(P.confirm_walk(seq))

    def _weigh(self):
        lo, pl = self.sc["logan"], self.player
        w = lo["kit_weight"] + sum(it.get("w", WEIGHT.get(it["g"], 0.0)) * it["n"] for it in self.items.values() if it["c"] == self.pack)
        self.send(P.status(pl.serial, pl.name, round(pl.hits), pl.hits_max, 100, 100, 100, 100, 0, int(w), lo["weight_max"]))

    # ------------------------------------------------------------ items
    def _give(self, g: int, n: int, cont: int, hue: int = 0, name: str | None = None, **extra) -> int:
        """`n` of `g` into `cont`, onto a stack there when it stacks."""
        if g in STACKS and "uses" not in extra:
            for s, it in self.items.items():
                if it["c"] == cont and it["g"] == g and it["hue"] == hue and "uses" not in it:
                    it["n"] += n
                    if cont in self.opened or cont == self.pack:
                        self._show(s)
                    if cont == self.pack:
                        self._weigh()
                    return s
        s = self._item(g, n, cont, hue, name, **extra)
        if cont in self.opened or cont == self.pack:
            self._show(s)
        if cont == self.pack:
            self._weigh()
        return s

    def _lift(self, ser: int, n: int):
        it = self.items.get(ser)
        if it is None or self.t - self.lift_t < 0.65:
            self.after(0.05, self.send, b"\x27\x05" if it is not None else b"\x27\x00")
            return
        self.lift_t = self.t
        self.held = ser

    def _drop(self, ser: int, cont: int):
        it = self.items.get(ser)
        if it is None or self.held != ser:
            return
        self.held = None
        src = it["c"]
        if cont == self.hold and sum(1 for i in self.items.values() if i["c"] == self.hold) >= self.sc["ship"]["hold_cap"]:
            self._sys("That container cannot hold more items.")
            self.after(0.08, self._show, ser)
            return
        if it["g"] == NET and "uses" not in it and src in self.corpses:
            self.m["nets_looted"] += it["n"]
        if src in self.corpses:
            for k, g in (("gold", GOLD), ("doubloons", DOUBLOON)):
                if it["g"] == g:
                    self.m[k] += it["n"]
        into = None
        if it["g"] in STACKS and "uses" not in it:
            into = next((s for s, o in self.items.items() if s != ser and o["c"] == cont and o["g"] == it["g"] and o["hue"] == it["hue"]
                         and "uses" not in o), None)
        if into is not None:
            self.items[into]["n"] += it["n"]
            del self.items[ser]
            self.send(P.delete(ser))
            self._show(into)
        else:
            it["c"] = cont
            self._show(ser)
        self._weigh()

    # ------------------------------------------------------------ fishing
    def spot_skill(self) -> float:
        f = self.sc["fisher"]
        return (f["fishing"] + f["links"] + f["harvest_tier"] + 3 + f["ship_skill"] + self.net_bonus
                + (f["fortune_skill"] if self.t < self.fortune_until else 0.0))

    def _throw(self, sp: Spot, prop: int):
        cfg, pl = self.sc["spots"], self.player
        px, py = next((q[1], q[2]) for q in sp.props if q[0] == prop)
        if cheb(pl.x, pl.y, px, py) > cfg["range"]:
            self._sys("You must be closer to that fishing spot to use it.")
            return
        if self.t - self.throw_t < cfg["refuse_s"]:
            self._sys("Someone is currently fishing that spot and you must wait a few moments.")
            return
        net = next((s for s, it in self.items.items() if it["g"] == NET and it["c"] == self.pack and "uses" in it), None)
        if net is None:
            self._sys("You do not have a fishing net.")
            return
        self.throw_t = self.t
        self.after(self.rng.uniform(*cfg["outcome_s"]), self._outcome, sp, net, self.spot_skill())

    def _outcome(self, sp: Spot, net: int, skill: float):
        cfg, r = self.sc["spots"], self.rng.random()
        if sp.left <= 0:
            return
        sp.left -= 1
        sp.throws += 1
        self.m["throws"] += 1
        self.m["skill_sum"] += skill
        small = min(0.6, max(0.0, cfg["small_slope"] * (cfg["small_zero"] - skill)))
        spawn, unique = cfg["spawn_p"], cfg["unique_p"] * skill / cfg["unique_at"]
        if sp.castaway and not sp.spawned and sp.throws >= cfg["castaway_spawn_by"]:
            r = 0.0
        if r < spawn:
            self._spawn(sp)
        elif r < spawn + small:
            self._catch("small", "You catch a fish.")
        elif r < spawn + small + unique:
            self.m["unique"] += 1
            self._sys("You have caught something unique.")
            w = self.rng.triangular(*cfg["unique_weight"], cfg["unique_weight"][0])
            self._give(self.rng.choice(cfg["unique_graphics"]), 1, self.pack, name="Lionfish", w=round(w, 1))
        else:
            k = self.rng.choice(("large", "crab", "lobster"))
            self._catch(k, f"You catch a {'large fish' if k == 'large' else k}.")
        it = self.items.get(net)
        if it is not None:
            it["uses"] -= 1
            if it["uses"] <= 0:
                del self.items[net]
                self.m["net_breaks"] += 1
                self.send(P.delete(net))
                self._sys("Your fishing net has broken.")
        if sp.left == 0:
            self._sys("You have completely fished out that location.")
            self.m["spots"] += 1
            for q in sp.props:
                self.send(P.delete(q[0]))
            for s in [s for s, c in self.castaways.items() if c["spot"] is sp and not c["aboard"]]:
                del self.castaways[s]
                self.send(P.delete(s))
            self.spots.remove(sp)
            if sp in self.near_spots:
                self.near_spots.remove(sp)
            self.after(self.rng.uniform(*cfg["respawn_s"]), lambda: self.spots.append(self._new_spot(away=60)))

    def _catch(self, kind: str, text: str):
        cfg = self.sc["spots"]
        self.m[kind] += 1
        self._sys(text)
        self._give(cfg["catch_graphics"][kind], 1, self.pack, w=cfg["catch_weight"][kind])

    def _spawn(self, sp: Spot):
        sp.spawned = True
        tab = self.sc["spawns"]["table"]
        kind, n, _ = self.rng.choices(tab, [r[2] for r in tab])[0]
        self.m["spawns"] += 1
        self._sys("Something emerges from the water!")
        for _ in range(n):
            self.add_mob(kind)

    def add_mob(self, kind: str) -> Mob:
        spec = self.sc["spawns"]["kinds"][kind]
        off, x, y = None, self.x, self.y
        if spec.get("water"):
            tiles = hull(self.sc["ship"]["multi"] + (self.facing >> 1))[2]
            ring = [(dx, dy) for dx in range(-7, 8) for dy in range(-7, 8) if (dx, dy) not in tiles and min(
                max(abs(dx - a), abs(dy - b)) for a, b in tiles) in (1, 2)
                and self.water[wrap_y(self.y + dy), min(max(wrap_x(self.x + dx), 0), 4735)]]
            dx, dy = self.rng.choice(ring or [(4, 4)])
            x, y = wrap_x(self.x + dx), wrap_y(self.y + dy)
        else:
            taken = {m.off for m in self.mobs.values()} | {self.player.off}
            off = self.rng.choice([o for o in self.DECK if o not in taken] or [(0, 4)])
        m = Mob(self.serial(), kind, spec, x, y, off, self.t)
        self.mobs[m.serial] = m
        self._carry()
        self.send(P.mobile(m.serial, spec["body"], m.x, m.y, -5 if off is None else -2, noto=3, flags=0x40), P.name(m.serial, f"a {kind}"),
                  P.hits(m.serial, 100, 100))
        return m

    def hurt_mob(self, m: Mob, n: float):
        m.hits -= n
        self._enter_fray()
        if m.hits > 0:
            self.send(P.hits(m.serial, max(1, math.ceil(100 * m.hits / m.spec["hits"])), 100))
            return
        del self.mobs[m.serial]
        self.m["kills"] += 1
        self.m["kills_by"][m.kind] = self.m["kills_by"].get(m.kind, 0) + 1
        c = self.serial()
        self.corpses[c] = {"x": m.x, "y": m.y, "off": m.off}
        gold = max(1, round(m.spec["gold"] * self.rng.uniform(0.85, 1.15)))
        self._item(GOLD, gold, c)
        self._item(DOUBLOON, gold, c)
        if m.kind == "sea serpent":
            self.m["serpents"] += 1
        if self.rng.random() < m.spec.get("net_p", 0.0):
            self.m["nets_dropped"] += 1
            self._item(NET, 1, c, hue=self.rng.choice((2795, 2814, 2839, 2851, 2871, 2880)), name="special fishing net")
        self.send(P.display_death(m.serial, c), P.ground_item(c, CORPSE, m.spec["body"], m.x, m.y, -5 if m.off is None else -2),
                  P.corpse_flags(c, m.serial, f"a {m.kind} corpse"), P.delete(m.serial))
        if self.target == m.serial:
            self.target = None
        self.after(420.0, self._rot, c)

    def _rot(self, c: int):
        if self.corpses.pop(c, None) is not None:
            for s in [s for s, it in self.items.items() if it["c"] == c]:
                del self.items[s]
            self.send(P.delete(c))

    # ------------------------------------------------------------ once a second: fights, crews, the seam of things
    def _second(self):
        self.after(1.0, self._second)
        pl, lo = self.player, self.sc["logan"]
        if pl.dead:
            return
        self.m["far_s"] += far_side(self.y)
        if self.in_fray and self.ashore is None and self.t - self.last_combat >= self.sc["ship"]["fray_s"]:
            self.in_fray = False
            self._sys("We're clear of the fray!")
            if fc.GUMP_SHIP_ABILITIES in self.hotbars:
                self._bar_abilities()
        if self.t % lo["regen_s"] < 1.0 and pl.hits < pl.hits_max:
            self._heal(1)
        for m in list(self.mobs.values()):
            if m.off is None:
                far = cheb(m.x, m.y, self.x, self.y)
                if far > 30:
                    del self.mobs[m.serial]
                    self.send(P.delete(m.serial))
                    continue
                if far > 7:
                    i = compass(m.x, m.y, self.x, self.y)
                    m.x, m.y = wrap_x(m.x + 3 * DIR_DELTAS[i][0]), wrap_y(m.y + 3 * DIR_DELTAS[i][1])
                    self.send(P.move(m.serial, m.x, m.y, -5))
            if self.t >= m.swing_t and cheb(m.x, m.y, pl.x, pl.y) <= (10 if m.off is not None else 12):
                m.swing_t = self.t + 2.5        # this tick is every 1 s, so a swing each 3 s, half of them hits
                if self.rng.random() < 0.5:
                    self.hurt(self.rng.gammavariate(3.0, 2.6 * m.spec["dps"]), m.kind)    # 57-68 hits a spawn live
            chew = m.spec.get("chew")
            if chew and self.t >= m.chew_t:
                m.chew_t = self.t + chew[1]
                self.send(P.says(m.serial, f"a {m.kind}", "*chews on the ship*"))
                self.hurt_ship("hull", chew[0] * self.rng.uniform(0.7, 1.3), m.kind)
        for deck, dps in ((True, lo["crew_dps_deck"]), (False, lo["crew_dps_water"])):
            m = next((m for m in self.mobs.values() if (m.off is not None) == deck), None)
            if m is not None:
                self.hurt_mob(m, dps * self.rng.uniform(0.5, 1.5))
        if self.war and self.target in self.mobs and self.t >= self.swing_t:
            m = self.mobs[self.target]
            if cheb(pl.x, pl.y, m.x, m.y) <= lo["reach"]:
                self.swing_t = max(self.swing_t + lo["swing_s"], self.t)
                self.m["swings"] += 1
                self.send(b"\x2f\x00" + P.u32(pl.serial) + P.u32(m.serial))
                if self.rng.random() < lo["hit_p"]:
                    self.hurt_mob(m, max(50.0, self.rng.gauss(*lo["hit"])))

    # ------------------------------------------------------------ what is round us
    def _slow(self):
        """Every second: which ships, spots and docks are near enough to matter."""
        self.after(1.0, self._slow)
        size = np.array((WRAP_WIDTH, WRAP_HEIGHT))
        d = np.abs((self._xy - (self.x, self.y) + size / 2) % size - size / 2).max(axis=1)
        near = [self.ships[i] for i in np.nonzero(d <= 60)[0]]
        near += [s for s in self.players if cheb(s.x, s.y, self.x, self.y) <= 60]
        for s in self.near:
            if s not in near:
                self._unsee(s)
        self.near = near
        self.near_spots = [s for s in self.spots if cheb(s.x, s.y, self.x, self.y) <= 40]
        self.dock = next((k for k in self.docks if cheb(k["x"], k["y"], self.x, self.y) <= 40), None)
        for s in self.near:
            if s.kind == "npc" and self.ashore is None:
                self._npc_mind(s)

    def _look(self):
        """Every quarter second: what comes into and goes out of view."""
        self.after(0.25, self._look)
        pl = self.player
        for s in self.near:
            r = view_dist(s.x, s.y, pl.x, pl.y)
            if r <= SHIP_VIEW_R and not s.seen:
                s.seen = True
                self.send(multi_packet(s.serial, s.graphic, s.x, s.y))
                for i, (ser, name) in enumerate(s.crew):
                    player = s.kind != "npc"
                    self.send(P.mobile(ser, 400, s.x, s.y + i, -2, noto=5 if player else 3, flags=0x20 if player else 0), P.name(ser, name))
            elif r > SHIP_VIEW_R + 6 and s.seen:
                self._unsee(s)
        for sp in self.near_spots:
            r = view_dist(sp.x, sp.y, pl.x, pl.y)
            if r <= VIEW_R and not sp.seen:
                sp.seen = True
                for ser, x, y, g, z in sp.props:
                    self.send(P.ground_item(ser, g, 1, x, y, z))
                if sp.castaway:
                    have = next((s for s, c in self.castaways.items() if c["spot"] is sp), None) or self._new_castaway(sp)
                    c = self.castaways[have]
                    if not c["aboard"]:
                        self.send(P.mobile(have, 400, c["x"], c["y"], -5, noto=7), P.name(have, c["name"]),
                                  P.says(have, c["name"], f"{c['name']} the castaway", kind=6))
            elif r > VIEW_R + 2 and sp.seen:
                sp.seen = False
                self.send(*(P.delete(q[0]) for q in sp.props))
        for s in [s for s, c in self.corpses.items() if c["off"] is None and cheb(c["x"], c["y"], pl.x, pl.y) > VIEW_R + 4]:
            self._rot(s)
        k = self.dock
        if k is not None:
            r = view_dist(k["x"], k["y"], pl.x, pl.y)
            if r <= VIEW_R and not k["seen"]:
                k["seen"] = True
                self.send(P.mobile(k["serial"], 400, k["x"], k["y"], 0, noto=7), P.name(k["serial"], "Marlow"),
                          P.says(k["serial"], "Marlow", "Marlow the dockmaster", kind=6))
            elif r > VIEW_R + 2 and k["seen"]:
                k["seen"] = False
                self.send(P.delete(k["serial"]))
            if r <= 14:
                self._castaways_home(lambda town: town not in fs.CASTAWAY_LANDINGS and town.lower() in k["name"].lower())
        self._castaways_home(lambda town: any(cheb(self.x, self.y, *at) <= 6 for at in fs.CASTAWAY_LANDINGS.get(town, ())))

    def _unsee(self, s: Ship):
        if s.seen:
            s.seen = False
            self.send(P.delete(s.serial), *(P.delete(ser) for ser, _ in s.crew))

    def _moved(self, s: Ship, d: int):
        if s.seen:
            self.send(boat_move(s.serial, s.cs, d, s.facing, s.x, s.y,
                                [(ser, s.x, s.y + i, -2) for i, (ser, _) in enumerate(s.crew)]))

    def _sail(self, s: Ship, d: int) -> bool:
        """One tile of another ship in direction `d`, its bow brought round to it; False when land or a hull is there."""
        x, y = sail(s.x, s.y, *DIR_DELTAS[d])
        f = d if d % 2 == 0 else s.facing
        if not self.om.is_sailable(x, y, 2) or self._into_us(x, y, s.multi + (f >> 1)):
            return False
        s.x, s.y = x, y
        if f != s.facing:
            s.facing = f
            if s.seen:
                self.send(P.delete(s.serial), multi_packet(s.serial, s.graphic, x, y))
        self._moved(s, d)
        return True

    # ------------------------------------------------------------ NPC ships
    def _npc_mind(self, s: Ship):
        cfg = self.sc["npc_ships"]
        r = cheb(s.x, s.y, self.x, self.y)
        if s.hostile and not s.engaged and r <= cfg["engage_r"]:
            s.engaged = True
            s.token += 1
            s.next_fire = self.t + self.rng.uniform(1.0, 6.0)
            self.m["npc_engaged"] += 1
            self.after(0.5, self._npc_sail, s, s.token)
        elif s.engaged and r > cfg["leash_r"]:
            s.engaged = False
            s.token += 1
            return
        if not s.engaged:
            return
        if r <= cfg["fire_range"] and self.t >= s.next_fire:
            s.next_fire = self.t + self.rng.uniform(*cfg["reload_s"])
            self._volley(s)
        if r <= cfg["crew_range"]:
            self.hurt(self.rng.uniform(0, 2 * cfg["crew_dps"]), "npc crew")

    def _npc_sail(self, s: Ship, token: int):
        if token != s.token or not s.engaged:
            return
        cfg = self.sc["npc_ships"]
        r = cheb(s.x, s.y, self.x, self.y)
        if r > cfg["keep_r"] and self.rng.random() < cfg["duty"]:
            d = compass(s.x, s.y, self.x, self.y)
            if self.rng.random() > cfg["closer_p"]:
                d = (d + self.rng.choice((2, 3, 5, 6))) % 8
            if self._sail(s, d):
                self._xy[self.ships.index(s)] = (s.x, s.y)
        self.after(s.cs * 0.01 + 0.02, self._npc_sail, s, token)

    def _volley(self, s: Ship):
        cfg = self.sc["npc_ships"]
        self.m["volleys"] += 1
        self.m["balls"] += s.balls
        self.send(P.effect(0, 0, 0, 0xE73, s.x, s.y, -2, self.x, self.y, -2, hue=2493))
        loss = {}
        for _ in range(s.balls):
            if self.rng.random() < cfg["ball_hit_p"]:
                part = self.rng.choice(("hull", "sails", "guns"))
                loss[part] = loss.get(part, 0.0) + cfg["ball_damage"] * self.rng.uniform(0.5, 1.5)
        self._enter_fray()
        for part, n in loss.items():
            self.hurt_ship(part, n, "cannon")

    # ------------------------------------------------------------ player ships
    def _player_ship(self):
        ps = self.sc["player_ships"]
        self.after(self.rng.expovariate(ps["per_hour"] / 3600.0), self._player_ship)
        name, size, wake, cs, _ = self.rng.choices(ps["types"], [t[4] for t in ps["types"]])[0]
        radius = round(max(50, self.spy_pr * wake))
        s = self._at_rim(name, size, cs, radius)
        if s is None:
            return
        s.hue = ps["hue"]
        if self.rng.random() < ps["still_p"]:
            s.fx, s.fy = self._inside(radius * self.rng.uniform(0.6, 0.95))
            s.x, s.y = wrap_x(round(s.fx)), wrap_y(round(s.fy))
            s.until = self.t + self.rng.uniform(*ps["stay_s"])
        else:
            a = math.atan2(wrap_dy(s.y, self.y), wrap_dx(s.x, self.x)) + self.rng.uniform(-0.9, 0.9)
            s.heading, s.until = a, self.t + 2.2 * radius * (cs * 0.01 + 0.02)
        self.players.append(s)
        self.after(1.0, self._player_sail, s)

    def _inside(self, r: float) -> tuple[float, float]:
        a = self.rng.uniform(0, 2 * math.pi)
        return self.x + r * math.cos(a), self.y + r * math.sin(a)

    def _at_rim(self, name, size, cs, radius) -> Ship | None:
        for _ in range(30):
            x, y = self._inside(radius + 4)
            x, y = wrap_x(round(x)), wrap_y(round(y))
            if self.om.is_sailable(x, y, 3):
                s = Ship(self.serial(), name, "player", self.sc["npc_ships"]["sizes"][size]["multi"], x, y, 0, cs)
                s.radius = radius
                s.crew = [(self.serial(), "Corvin")]
                return s
        return None

    def _player_sail(self, s: Ship):
        if s not in self.players:
            return
        if self.t >= s.until:
            self.players.remove(s)
            self._unsee(s)
            return
        if s.heading is not None:
            n = 1.0 / (s.cs * 0.01 + 0.02)
            s.fx, s.fy = s.fx + n * math.cos(s.heading), s.fy + n * math.sin(s.heading)
            x, y = wrap_x(round(s.fx)), wrap_y(round(s.fy))
            if not self.om.is_sailable(x, y, 2) or cheb(x, y, self.x, self.y) < 18:
                s.heading += 0.8            # round the land, or round us
                s.fx, s.fy = float(s.x), float(s.y)
            else:
                d = compass(s.x, s.y, x, y)
                s.x, s.y = x, y
                self._moved(s, d)
        self.after(1.0, self._player_sail, s)

    def _hunter(self, per_hour: float):
        h = self.sc["hunters"]
        self.after(self.rng.expovariate(per_hour / 3600.0), self._hunter, per_hour)
        self.add_hunter(*self.rng.choice(h["types"]))

    def add_hunter(self, name, size, wake, cs, infamy) -> Ship | None:
        """A player ship that hunts us: it comes from the rim of its own Spyglass's reach, fires alongside, and gives up
        after a while without a shot."""
        h = self.sc["hunters"]
        s = self._at_rim(name, size, cs, h["sight"])
        if s is None:
            return None
        s.hunter, s.infamy = self.t, infamy
        s.aim = h["aims"][h["aim"] or self.rng.choice(sorted(h["aims"]))]
        s.board_t, s.salvo, s.guns = 0.0, self.rng.randrange(2), h["guns_a_side"][size]
        s.radius = round(max(50, self.spy_pr * wake) + 10 * infamy)
        s.hue = self.sc["player_ships"]["infamous_hue" if infamy >= 30 else "hue"]
        self.m["hunters"] += 1
        self.players.append(s)
        self._hunt(s)
        return s

    def _hunt(self, s: Ship):
        h = self.sc["hunters"]
        r = cheb(s.x, s.y, self.x, self.y)
        if s not in self.players:
            return
        if self.ashore is not None and s.leave_t is None:
            s.leave_t = self.t + self.rng.uniform(*h["leave_s"])
        if self.t - s.hunter > h["give_up_s"] or r > 2.5 * h["sight"] or self.ashore is not None and self.t >= s.leave_t:
            self.players.remove(s)
            self._unsee(s)
            return
        if self.ashore is not None:
            self.after(1.0, self._hunt, s)          # she lies off the dock and watches
            return
        s.leave_t = None
        if r <= h["fire_range"]:
            self.hurt(h["logan_dps"] * (s.cs * 0.01 + 0.02), "hunter")
            if self.t >= s.next_fire:
                s.hunter = self.t
                self.m["hunter_volleys"] += 1
                if h["fire"] == "salvo":
                    v = h["salvos"]
                    s.next_fire = self.t + self.rng.uniform(*v["every_s"])
                    fall, s.salvo = v["fall"][s.salvo % len(v["fall"])], s.salvo + 1
                    for i in range(v["volleys"]):
                        self.after(i * v["lasts_s"] / v["volleys"], self._salvo, s, fall, s.guns / v["guns"] / v["volleys"])
                else:
                    s.next_fire = self.t + h["reload_s"]
                    for part, share in zip(("hull", "sails", "guns"), s.aim):
                        self.hurt_ship(part, share * h["volley"] * self.rng.uniform(0.6, 1.4), "hunter")
        if r <= h["board_r"] and self.t >= s.board_t:
            top = self.sc["ship"]["max"]
            low = min(self.g[k] / top[k] for k in ("sails", "guns"))
            if low < h["board_below"]:
                s.board_t = self.t + h["board_s"]
                self.m["board_tries"] += 1
                if self.rng.random() < 1.0 - low / h["board_below"]:
                    self.m["boarded"] = True
                    raise VoyageOver("boarded")     # Logan can't fight a crew of player killers: the run is lost (user)
        if r > 8:
            d = compass(s.x, s.y, self.x, self.y)
            for turn in (0, 1, -1, 2, -2, 3, -3):
                if self._sail(s, (d + turn) % 8):
                    break
        if self._in_weed(s.x, s.y, s.graphic):
            s.slowed = self.t + self.sc["sargasso"]["slow_s"]
        self.after((s.cs * 0.01 + 0.02) / (1 - self.sc["sargasso"]["slow"] * (self.t < s.slowed)), self._hunt, s)

    def _salvo(self, s: Ship, fall: dict, share: float):
        """One of the volleys of an ability: out of her reach it falls in the water."""
        if s in self.players and cheb(s.x, s.y, self.x, self.y) <= self.sc["hunters"]["fire_range"]:
            for part, n in fall.items():
                self.hurt_ship(part, n * share * self.rng.uniform(0.6, 1.4), "hunter")

    def _sargasso(self):
        w = self.sc["sargasso"]
        her = min((s for s in self.near if cheb(s.x, s.y, self.x, self.y) <= w["reach"]),
                  key=lambda s: cheb(s.x, s.y, self.x, self.y), default=None)
        if her is None or self.t < self.fortune_ready:
            return
        self.fortune_ready = self.t + self.sc["fisher"]["fortune_cooldown_s"]
        self.m["sargassos"] += 1
        for _ in range(w["tiles_a_gun"] * w["guns_a_side"]):
            at = wrap_x(her.x + self.rng.randint(-w["radius"], w["radius"])), wrap_y(her.y + self.rng.randint(-w["radius"], w["radius"]))
            self.weed[at] = self.t + w["lasts_s"]
            ser = self.serial()
            self.send(P.ground_item(ser, 0xB8AB, 1, *at, -5))
            self.after(w["lasts_s"], lambda s=ser: self.send(P.delete(s)))

    def _in_weed(self, x, y, graphic) -> bool:
        if not self.weed:
            return False
        self.weed = {at: t for at, t in self.weed.items() if t > self.t}
        tiles = hull(graphic)[2]
        return any(ocean_offset((x, y), at) in tiles for at in self.weed)

    # ------------------------------------------------------------ the Spyglass
    def _use_spyglass(self, ser: int):
        if self.t - self.scan_t >= 6.0:
            self._scan(ser)
        else:
            self._spy_gump()

    def _auto_scan(self):
        if not self.spying:
            return
        ser = next((s for s, it in self.items.items() if it["g"] == 0x14F5 and it["c"] == self.pack), None)
        if ser is None:
            self.spying = False
            self._sys("You do not have a spyglass in your backpack.")
            return
        self._scan(ser)
        self.after(6.01, self._auto_scan)

    def _scan(self, ser: int):
        self.scan_t = self.t
        self.m["scans"] += 1
        pl = self.player
        r, rows = self.spy_r, []
        d = np.abs(self._xy - (pl.x, pl.y)).max(axis=1)
        rows += [(int(d[i]), self.ships[i].name, 2102, 5363, self.ships[i]) for i in np.nonzero(d <= r)[0]]
        for sp in self.spots:
            k = view_dist(pl.x, pl.y, sp.x, sp.y)
            if k <= r:
                rows.append((int(k), "a fishing spot", 2603, 28837, sp))
        for s in self.players:
            k = view_dist(pl.x, pl.y, s.x, s.y)
            if k <= s.radius:
                rows.append((int(k), s.name, s.hue, 5363, s))
                if s.serial not in self._contacts:
                    self.m["player_contacts"] += 1
                self._contacts[s.serial] = self.t
        rows.sort(key=lambda q: q[0])
        self.spy_rows = [(k, n, h, i, o, COMPASS[compass(pl.x, pl.y, o.x, o.y)]) for k, n, h, i, o in rows[:8]]
        self._sys("You search with your spyglass.")
        it = self.items[ser]
        it["uses"] -= 1
        if it["uses"] <= 0:
            del self.items[ser]
            self.m["spyglasses"] += 1
            self.send(P.delete(ser))
            self._sys("You have worn out your spyglass.")
        self._spy_gump()

    def _spy_gump(self):
        lines, lay = [], []
        for i, (k, name, hue, icon, _o, way) in enumerate(self.spy_rows):
            y = 45 + 50 * i
            lay.append(f"{{ tilepic 33 {y + 6} 5365 }}{{ button 71 {y + 8} 2118 2117 1 0 {100 + i} }}{{ tilepic 82 {y + 7} 5357 }}"
                       f"{{ button 116 {y + 8} 2118 2117 1 0 {200 + i} }}{{ tilepichue 145 {y} {icon} {hue} }}"
                       f"{{ text 197 {y - 5} {hue} {len(lines)} }}{{ text 197 {y + 15} {hue} {len(lines) + 1} }}")
            lines += [name, f"{k} Tiles {way}"]
        n = len(lines)
        lines += ["Search Radius", "Player", str(self.spy_pr), "Other", str(self.spy_r), "Continuous Search"]
        lay += [f"{{ text 60 {470 + 10 * i} 149 {n + i} }}" for i in range(6)]
        art = "2154 2151" if self.spying else "2151 2154"
        lay.append(f"{{ button 221 508 {art} 1 0 12 }}")
        self.spy_serial = self._gump(fs.GUMP_SPYGLASS, "".join(lay), lines)

    def _reply(self, serial: int, gid: int, button: int):
        open_now = self.gumps.get(gid)
        if open_now is None or open_now[0] != serial or button == 0:
            return                                  # an older gump's button: the server lets it drop (live 22:00:51)
        if gid == fs.GUMP_SPYGLASS:
            if button == 12:
                self.spying = not self.spying
                if self.spying:
                    self.at(max(self.t, self.scan_t + 6.01), self._auto_scan)
                self._spy_gump()
            elif 100 <= button < 100 + len(self.spy_rows):
                o = self.spy_rows[button - 100]
                if self.arrow is not None:
                    self.send(quest_arrow_cancel(self.arrow))
                self.arrow = (self.arrow or 0) % 60000 + 1
                label = "A Fishing Spot" if o[3] == 28837 else o[1]
                self.send(quest_arrow(self.arrow, self.player.serial, o[4].x, o[4].y, f"[Spyglass] {label}"))
                self._spy_gump()
        elif gid == fc.GUMP_SHIP_ABILITIES and button in (8, 9):
            self.shows_sargasso = not self.shows_sargasso
            self._bar_abilities()
        elif gid == fc.GUMP_SHIP_ABILITIES and button == 7:
            if self.shows_sargasso:
                self._sargasso()
            elif self.t >= self.fortune_ready:
                f = self.sc["fisher"]
                self.fortune_until, self.fortune_ready = self.t + f["fortune_s"], self.t + f["fortune_cooldown_s"]
                self._sys("Using mariner's fortune!")
            self._bar_abilities()
        elif gid == fc.GUMP_REPAIR_KIT and button in (2, 3, 4):
            part = {2: "hull", 3: "sails", 4: "guns"}[button]
            kit = next((s for s, it in self.items.items() if it["g"] == 0x649E and it["c"] == self.pack), None)
            if self.repair is None and self._cooldown() <= 0 and kit is not None:
                self._spend(kit)
                self.repair = part
                self.after(self.rng.uniform(*self.sc["ship"]["repair_work_s"]), self._repair_done, part)
        elif gid == DOCK_GUMP:
            self._dock_button(button)

    # ------------------------------------------------------------ Dockmasters and castaways
    def _dock_by(self, ser: int) -> bool:
        k = self.dock
        return k is not None and k["serial"] == ser and cheb(k["x"], k["y"], self.player.x, self.player.y) <= VIEW_R

    def _popup(self, ser: int):
        if self._dock_by(ser):
            self.after(0.08, self.send, popup(ser, [(3006123, 0), (DOCK_MENU_CLILOC, 1)]))
        elif ser == self.player.serial and self.ashore is not None:
            self.after(0.08, self.send, popup(ser, [(3006123, 0), (3006145, 1)] + [(boat_dock.CLILOC_EJECT, 2)] * self.indoors))

    def _dock_gump(self):
        if self.ashore is not None:
            self._gump(DOCK_GUMP, "{ button 39 90 4011 4013 1 0 10 }{ text 80 90 149 0 }{ button 39 515 4011 4013 1 0 6 }",
                       [self.sc["ship"]["name"], "Dockmaster", "Docked Ships on Account", "Infamy", "0", "Add Ship Deed to Dock"])
            return
        self._gump(DOCK_GUMP, "{ button 39 515 4011 4013 1 0 6 }{ button 241 515 4020 4022 1 0 7 }{ button 369 515 4029 4031 1 0 8 }",
                   ["Guide", "Dockmaster", "Docked Ships on Account", "Infamy", "0", "Add Ship Deed to Dock", "Dock Ship", "Shipping Crate"])

    def _dock_button(self, button: int):
        k, sh = self.dock, self.sc["ship"]
        if k is not None and button == 10 and self.ashore is not None:
            self.send(P.close_gump(DOCK_GUMP))
            left = sh["relaunch_s"] - (self.t - self.docked_t)
            if left > 0:                            # live 20270101_140933
                self._sys("You have been onboard another ship too recently to launch another ship. You must wait another "
                          f"{math.ceil(left)} seconds before you may do so.")
            else:
                self.cursor = (self.serial(), "ship", 0)
                self.send(P.cursor(self.cursor[0], 0, 1))
            return
        if k is None or button not in (7, 8) or self.ashore is not None:
            return
        if cheb(k["x"], k["y"], self.player.x, self.player.y) > DOCK_BUTTON_R:
            self._sys("That dockmaster is too far away.")
            return
        need = sh["stationary_combat_s"] if self.t - self.last_combat < sh["fray_s"] else sh["stationary_s"]
        left = need - (self.t - self.still_since) if self.rel is None else need
        if left > 0:
            what = "use this feature" if button == 8 else "dock"
            self._sys(f"The ship has not been stationary long enough to {what}. You must wait {math.ceil(left)} seconds.")
            self._dock_gump()
            return
        if button == 7:
            self.m["docked"] = True
            self.m["contracts"] += sum(1 for c in self.castaways.values() if c.get("home"))
            if not self.land:
                raise VoyageOver("docked")
            self._go_ashore(k)
            return
        held = [s for s, it in self.items.items() if it["c"] == self.hold]
        if not held:
            self._sys("Your ship's hold does not have any items capable of being transported to your house.")
        else:
            self.m["crates"] += 1
            for s in held:
                it = self.items.pop(s)
                if it["g"] == NET:
                    self.m["nets_banked"] += it["n"]
                self.send(P.delete(s))
            self._sys("You pay 250 gold to have your ship's hold contents transported to your house. The shipping crate is now at "
                      "your house's shipping crate tile location (3574, 3251, 6).")
        self._dock_gump()

    def _go_ashore(self, k: dict):
        """The ship is docked: what was aboard is gone, the Hold's things with it (user's test 2027-01-01), and Logan stands by
        the Dockmaster. The server closes the ship's hotbars and the Spyglass with it (15 of 15 dockings in the captures)."""
        sh, pl = self.sc["ship"], self.player
        self._halt()
        self.ashore, self.docked_t = k, self.t
        self.in_fray = False
        self.m["castaways_home"] = self.m["castaways"]      # their contracts are out of the sea's reach
        self.repair, self.spying = None, False
        self.hotbars = set()
        self.send(*map(P.close_gump, (fc.GUMP_SHIP_STATUS, fc.GUMP_SHIP_ABILITIES, fs.GUMP_SPYGLASS)))
        gone = [sh["serial"], self.hold, *(ser for _n, ser, _dx, _dy in sh["crew"]), *self.mobs,
                *(s for s, c in self.castaways.items() if c["aboard"]), *(s for s, c in self.corpses.items() if c["off"] is not None),
                *(s for s, it in self.items.items() if it["c"] == self.hold)]
        for s in gone:
            for of in (self.mobs, self.castaways, self.corpses, self.items):
                of.pop(s, None)
        self.opened.discard(self.hold)
        for s in self.near:
            s.engaged = False
            s.token += 1
        self.indoors = k["id"] == "allied_dtf_gh"
        pl.x, pl.y, pl.z = k["x"], k["y"], 6 if self.indoors else 0
        self.send(*map(P.delete, gone), P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d))
        if k["id"] in self.sc["docks"]["guarded"]:
            self.send(P.cliloc(500112))
        self._sys("You dock the ship at the dockmaster. You may now access this ship in the future at any dockmaster.")
        self._dock_gump()

    def walk_ashore(self, to: tuple[int, int]):
        """Logan on land is at `to`. What his client drops for it is sent again when he is back (_look)."""
        pl = self.player
        pl.x, pl.y, pl.z = int(to[0]), int(to[1]), 0
        self.send(P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d))
        k = self.dock
        if k is not None and view_dist(k["x"], k["y"], pl.x, pl.y) > VIEW_R:
            k["seen"] = False
        for s in self.near:
            if view_dist(s.x, s.y, pl.x, pl.y) > SHIP_VIEW_R:
                self._unsee(s)

    def _launch(self, at: tuple[int, int]):
        """The ship lies where it was asked for, or by the nearest water with room for it, as it was docked. Logan stays where he
        is till he embarks (live: every launch)."""
        was, pl = (self.x, self.y), self.player
        shore = pl.x, pl.y
        for spot in (self.om.approach_point(at, min_clearance=3, max_radius=30), was):
            try:
                self._place(spot or was)
                break
            except ValueError:
                continue
        else:
            self._sys("You cannot place the ship at that location.")
            return
        self.launched, self.still_since = True, self.t
        self.m["docked"] = False
        self.m["relaunches"] += 1
        pl.x, pl.y = shore
        self._show_ship()
        self._sys("You launch the ship.")

    def _embark(self):
        pl = self.player
        self.launched, self.ashore, pl.z = False, None, -2
        self._carry()
        self.send(P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d))

    def _new_castaway(self, sp: Spot) -> int:
        s = self.serial()
        x, y = sp.x + 1, sp.y
        self.castaways[s] = {"name": self.rng.choice(("Franklin", "Nona", "Kelsey", "Abey")), "town": self.rng.choice(TOWNS), "x": x,
                             "y": y, "spot": sp, "aboard": False}
        return s

    def _take_castaway(self):
        pl = self.player
        for s, c in self.castaways.items():
            if c["aboard"] or c.get("home") or cheb(c["x"], c["y"], pl.x, pl.y) > 8:
                continue
            if not c["spot"].spawned:
                self._sys("Danger still lurks in the water and you must fish and uncover it first before you may do that.")
                return
            c["aboard"] = True
            self._carry()
            self._aboard()                      # gives it a deck tile
            self.send(P.move(s, c["x"], c["y"], -2), P.says(s, c["name"], f"I thank thee! Let us return to {c['town']}!"))
            return

    def _castaways_home(self, here):
        """In the town's guard zone, where it is known; the towns else at their docks, a guess. No dock did it live."""
        for s, c in list(self.castaways.items()):
            if c["aboard"] and here(c["town"]):
                self.m["castaways"] += 1
                del self.castaways[s]
                self.send(P.says(s, c["name"], "Thank the gods, I've arrived home!"), P.delete(s))
                self._sys("1 Crew Contracts added to pending salvage")
