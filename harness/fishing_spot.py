"""Fishing Spot discovery, net throwing, corpse looting, exotic fish cutting, Hold dumping & Castaways.

Pure state-snapshot helpers + lightweight state machines (docs/FISHING_LOOP.md §8, §9 & §11),
matching the user's `Minimum Viable Pooner` Razor scripts and grounded in captures
`20261230_181501` and `20261230_205751`.
"""
from __future__ import annotations

import math
import re
from dataclasses import dataclass

import boat_alarm
import combat
import healing
from ocean_nav import WRAP_EAST_X, WRAP_NORTH_Y, WRAP_SOUTH_Y, WRAP_WEST_X, Hazard, ocean_dist

# Gump IDs
GUMP_SPYGLASS = boat_alarm.GUMP_SPYGLASS       # 0xAC42384C
SPYGLASS_SPOT_ICON = 28837
SPYGLASS_SHIP_ICON = boat_alarm.SPYGLASS_SHIP_ICON  # 5363
SPYGLASS_NPC_HUE = boat_alarm.SPYGLASS_NPC_HUE      # 2102

# Item graphics (verified in 20261230_181501, 205751, and Minimum Viable Pooner scripts)
SPYGLASS_GRAPHIC = 0x14F5            # 5365
NET_GRAPHIC = 0x0DCA                 # 3530 (both crafted leather nets & special fishing nets; name/hue differs)
HOLD_HATCH_GRAPHIC = 0x3EB9
HOLD_HATCH_GRAPHICS = frozenset({0x3E65, 0x3E93, 0x3EAE, 0x3EB9})  # E / W / N / S ship hold hatches
SCISSORS_GRAPHIC = 0x0F9F            # 3999 (Cut Exotic Fish.razor)
GOLD_GRAPHIC = combat.GOLD_GRAPHIC   # 0x0EED
DOUBLOON_GRAPHIC = 0x0F33
REPAIR_KIT_GRAPHIC = 0x649E
BANDAGE_GRAPHIC = 0x0E21
SHIP_RUNE_GRAPHIC = 0x1F14
HARPOON_GRAPHIC = 0x79C1             # 31169
TRIDENT_GRAPHIC = 0x79C4             # 31172
FISH_CODEX_GRAPHIC = 0x2E78
ROPE_GRAPHIC = 0x14FA
FOOD_TRAY_GRAPHIC = 0x70D5
RAW_FISH_FILLET_GRAPHIC = 0x1E1C
RAW_FISH_STEAK_GRAPHIC = 0x097A
# Whole regular raw fish that carve in-place into fillets (0x1E1C) or steaks (0x097A) on double-click (0x06) in backpack
# Verified live 20261231_121419 (0x09CC raw large fish -> 0x1E1C raw fish fillet; 0x1E1E raw fish -> 0x097A raw fish steak)
CARVABLE_FISH_GRAPHICS = frozenset({0x09CC, 0x09CD, 0x09CE, 0x09CF, 0x1E1E})
RAW_FISH_GRAPHICS = frozenset({
    0x097A,                          # raw fish steaks
    0x09CC, 0x09CD, 0x09CE, 0x09CF,  # whole raw fish / raw large fish
    0x1E1C, 0x1E1D, 0x1E1E,          # raw fish fillets / whole raw fish
    0x44D1, 0x44D2, 0x44D3, 0x44D4,  # raw crabs / raw lobsters
})

# Explicit allowlist of sea-fishing & sea-monster loot graphics safe to dump into Ship's Hold
# (matches `Minimum Viable Pooner - Dump Loot to Hold.razor`; NEVER touches kit/bags/weapons/satchel!)
HOLD_LOOT_GRAPHICS = (
    RAW_FISH_GRAPHICS
    | frozenset({
        GOLD_GRAPHIC, DOUBLOON_GRAPHIC,
        0x099F, 0x14EC, 0x14ED,               # message in a bottle / treasure maps & SOS
        0x1081, 0x1BF2, 0x0F3F, 0x1BFB,       # leather / ingots / arrows / bolts
        0x0F10, 0x0F13, 0x0F15, 0x0F16, 0x0F19, 0x0F21, 0x0F25, 0x0F26, 0x0F2D,  # gems
        0x5736, 0x5740, 0x5F72, 0xB103,       # seeds, orbs, research materials, cores/extracts
    })
    | frozenset(range(0x1F2D, 0x1F6D))        # spell scrolls (7981..8044)
    | frozenset(range(0x11202, 0x1120E))      # resource maps (tiledata 'fishing map' .. 'skinning map'; homes.json to_chest)
)

# Clickable Fishing Spot water item graphics (verified across 20261230_181501, 205751, 233551 & MVP Pooner)
FISHING_SPOT_GRAPHICS = frozenset({
    0x70B9, 0x70C1,                       # floating baskets
    0x7094,                               # swordfish / school
    0x3421, 0x3426, 0x3486, 0x348E, 0x34AC, 0x34B0,  # water ripples / rocks
    0x683B, 0x683E, 0x683F,               # marsh foliage / seaweed
    0x6BF5, 0x6BF9,                       # submerged rowboats (both orientations!)
    0x99AF, 0x99B1, 0x9A0A,               # mushroom / coral / reef formations
    0x0E77, 0x1444,                       # floating barrels / wrecks
    0x64A2, 0x64A9, 0x4988, 0x7105,       # fishing spot props from captures & MVP Pooner
    0x0A56, 0x10B5, 0x4FCF, 0x72E2,       # bedroll / horn / wreck props seen clicked in 181501/205751
})

# Exact exotic/aquarium fish graphics from `Minimum Viable Pooner - Cut Exotic Fish.razor`
EXOTIC_FISH_GRAPHICS = frozenset({
    15106, 15108, 15124, 17157, 17606,
    28819, 28820, 28821, 28822, 28823, 28825, 28826, 28828, 28829, 28830,
    28833, 28835, 28836, 28837, 28838, 28839, 28840, 28841, 28842, 28843, 28845,
    44209, 44218, 44221, 44227, 44248, 44251, 44260,
    47231, 47232, 47233, 47234, 47235, 47236, 47237, 47238, 47240, 47241, 47243,
    47245, 47246, 47247, 47249, 47251, 47252, 47253, 47254, 47255, 47256, 47257,
    47258, 47259, 47262, 47263, 47267, 47268, 47271, 47283, 47284, 47285,
})

# Kit graphics NEVER dumped to the Ship's Hold
KIT_GRAPHICS = frozenset({
    SPYGLASS_GRAPHIC,
    REPAIR_KIT_GRAPHIC,
    SCISSORS_GRAPHIC,
    BANDAGE_GRAPHIC,
    SHIP_RUNE_GRAPHIC,
    HARPOON_GRAPHIC,
    TRIDENT_GRAPHIC,
    FISH_CODEX_GRAPHIC,
    ROPE_GRAPHIC,
    FOOD_TRAY_GRAPHIC,
    healing.HEAL_POTION_GRAPHIC,
    healing.CURE_POTION_GRAPHIC,
    healing.REFRESH_POTION_GRAPHIC,
    healing.STRENGTH_POTION_GRAPHIC,
    0x0F08,   # agility potion
    0x0F06,   # magic resist potion
    0x0E79,   # trapped pouch
    0x22C5,   # runebook
    0x9F6B,   # rune tome (fallback graphic)
    0x0EFA,   # spellbook / rune tome
})

# Compass sector angles on top-down UO facet (+x East, +y South)
COMPASS_ANGLES = {
    "north": -math.pi / 2.0,
    "northeast": -math.pi / 4.0,
    "east": 0.0,
    "southeast": math.pi / 4.0,
    "south": math.pi / 2.0,
    "southwest": 3.0 * math.pi / 4.0,
    "west": math.pi,
    "northwest": -3.0 * math.pi / 4.0,
}

_TOKEN_RE = re.compile(r"\{\s*([^}]+?)\s*\}")
_DIST_RE = re.compile(r"(\d+)\s+Tiles?\s+([A-Za-z]+)", re.I)
_HOLD_CAP_RE = re.compile(r"\[(\d+)/(\d+)\s+items\]", re.I)
_TOWN_RE = re.compile(r"\(([^)]+)\)")
_RADIUS_PLAYER_RE = re.compile(r"Player(?:\s*Ships?)?\s*:?\s*\n?\s*(\d+)", re.I)
_RADIUS_OTHER_RE = re.compile(r"Other\s*:?\s*\n?\s*(\d+)", re.I)


def gump_id_int(gump: dict) -> int | None:
    """Parse `gump['gump_id']` whether hex string ('0xAC42384C' from StateStore.snapshot) or int."""
    gid = gump.get("gump_id")
    if isinstance(gid, int):
        return gid
    if isinstance(gid, str):
        try:
            return int(gid, 0)
        except ValueError:
            return None
    return None

# The shortest gap between two net throws the server takes: a double-click up to 3.52 s after the throw before it
# was answered "Someone is currently fishing that spot and you must wait a few moments." (3,019 refused clicks in
# captures 20261230_181501, _205751, _215327, _233551; the latest at 3.50, 3.50, 3.52 and 3.50 s), none later.
# The throws keep that gap flat, with no humanized delay: players throw nets from Razor scripts (user 2026-12-31).
THROW_CADENCE_S = 3.55
BUSY_BACKOFF_S = 0.65       # "Someone is currently fishing" / "You must wait to perform"
FISHING_RANGE = 12          # verified 4..12 tiles in 20261230_181501
CORPSE_LOOT_RANGE = 6       # verified 1..6 tiles on water/deck in 20261230_181501


# ---------------------------------------------------------------- Spyglass parsing
@dataclass(frozen=True)
class SpyglassRow:
    row_idx: int
    kind: str               # "fishing_spot" | "npc_ship" | "player_unknown" | "player_friendly" | "player_infamous" | "boss"
    name: str
    distance: int
    direction: str
    icon: int
    hue: int
    track_button: int       # 100 + row_idx
    map_button: int         # 200 + row_idx

    def est_pos(self, origin: tuple[float, float]) -> tuple[float, float]:
        """The middle of the row's compass sector at its distance, which is the larger of the two axes' (Chebyshev):
        live 20261231 23:41 a ship lying at x 3950 read 118, 146, 149, 151 and 153 tiles from x 4070, 4096, 4099,
        4101 and 4103, whether it was due west or 130 tiles north as well. So 'Northwest' at 100 is 100 each way. Never over
        a seam, which the Spyglass doesn't see across (docs/NOTES.md "The seam"): a middle past one is at it."""
        ang = COMPASS_ANGLES.get(self.direction.lower(), 0.0)
        dx, dy = math.cos(ang), math.sin(ang)
        k = self.distance / max(abs(dx), abs(dy))
        return (min(max(origin[0] + dx * k, WRAP_WEST_X - 2), WRAP_EAST_X - 1),
                min(max(origin[1] + dy * k, WRAP_NORTH_Y - 2), WRAP_SOUTH_Y - 1))


@dataclass
class SpyglassParsed:
    serial: int
    continuous: bool
    player_radius: int | None
    other_radius: int | None
    rows: list[SpyglassRow]
    toggle_continuous_button: int = 12


def _classify_spy_row(icon: int, hue: int) -> str:
    if icon == SPYGLASS_SPOT_ICON:
        return "fishing_spot"
    if icon == SPYGLASS_SHIP_ICON:
        if hue == SPYGLASS_NPC_HUE:
            return "npc_ship"
        if hue in boat_alarm.FRIENDLY_HUES:
            return "player_friendly"
        if hue in boat_alarm.INFAMOUS_HUES:
            return "player_infamous"
        return "player_unknown"
    return "boss"


def find_spyglass_gump(world: dict) -> dict | None:
    """Return the latest open Spyglass gump (0xAC42384C) in `world['gumps']`, or None."""
    for g in reversed(world.get("gumps") or ()):
        if g.get("open") and gump_id_int(g) == GUMP_SPYGLASS:
            return g
    return None


def parse_spyglass_gump(gump: dict) -> SpyglassParsed:
    """Parse Spyglass gump `0xAC42384C` rows, radii, and Continuous Search flag."""
    layout = gump.get("layout") or ""
    lines = gump.get("lines") or []
    joined = "\n".join(lines)
    continuous = "continuous search: on" in joined.lower() or "stop continuous" in joined.lower()
    mp = _RADIUS_PLAYER_RE.search(joined)
    mo = _RADIUS_OTHER_RE.search(joined)
    player_r = int(mp.group(1)) if mp else None
    other_r = int(mo.group(1)) if mo else None

    pics: list[tuple[int, int]] = []
    texts: list[tuple[int, int, str]] = []
    buttons: list[tuple[int, int]] = []
    for tok in _TOKEN_RE.findall(layout):
        parts = tok.split()
        if not parts:
            continue
        cmd = parts[0].lower()
        try:
            if cmd in ("tilepic", "tilepichue") and len(parts) >= 4:
                py, icon = int(parts[2]), int(parts[3])
                # Skip per-row Track spyglass icon (5365) and Map scroll icon (5357)
                if icon not in (SPYGLASS_GRAPHIC, 5357):
                    pics.append((py, icon))
            elif cmd == "text" and len(parts) >= 5:
                idx = int(parts[4])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[3]), lines[idx]))
            elif cmd == "croppedtext" and len(parts) >= 7:
                idx = int(parts[6])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[5]), lines[idx]))
            elif cmd == "button" and len(parts) >= 8:
                art_up = int(parts[3])
                bid = int(parts[7])
                buttons.append((int(parts[2]), bid))
                if bid == 12 and art_up in (2154, 211):
                    continuous = True
        except ValueError:
            continue

    rows: list[SpyglassRow] = []
    row_idx = 0
    for py, icon in sorted(pics, key=lambda p: p[0]):
        if icon == SPYGLASS_GRAPHIC:  # header spyglass icon
            continue
        near = [(ty, hue, txt) for ty, hue, txt in texts if abs(ty - py) <= 20]
        if not near:
            continue
        name = None
        hue = SPYGLASS_NPC_HUE
        dist = None
        direction = None
        for _, h, txt in sorted(near, key=lambda r: r[0]):
            dm = _DIST_RE.search(txt)
            if dm:
                dist = int(dm.group(1))
                direction = dm.group(2)
            elif "search" not in txt.lower() and "tiles" not in txt.lower() and name is None:
                name = txt.strip()
                hue = h
        if name is None or dist is None or direction is None:
            continue
        # Match actual track/map buttons on this row when present, else standard 100+i / 200+i
        row_btns = [bid for by, bid in buttons if abs(by - py) <= 22]
        track_btn = next((b for b in row_btns if 100 <= b < 200), 100 + row_idx)
        map_btn = next((b for b in row_btns if 200 <= b < 300), 200 + row_idx)
        rows.append(SpyglassRow(
            row_idx=row_idx,
            kind=_classify_spy_row(icon, hue),
            name=name,
            distance=dist,
            direction=direction,
            icon=icon,
            hue=hue,
            track_button=track_btn,
            map_button=map_btn,
        ))
        row_idx += 1

    return SpyglassParsed(
        serial=combat._serial(gump["serial"]),
        continuous=continuous,
        player_radius=player_r,
        other_radius=other_r,
        rows=rows,
    )


def spyglass_hazards(spy: SpyglassParsed, origin: tuple[float, float]) -> tuple[list[Hazard], list[tuple[float, float]]]:
    """Convert Spyglass ship rows into `(ocean_hazards, player_threat_positions)`."""
    hazards: list[Hazard] = []
    threats: list[tuple[float, float]] = []
    for r in spy.rows:
        if r.kind == "npc_ship" and r.distance <= 130:
            ex, ey = r.est_pos(origin)
            hazards.append(Hazard(ex, ey, radius=28.0, weight=45.0, hard=False, kind="npc_ship"))
        elif r.kind in ("player_unknown", "player_infamous"):
            ex, ey = r.est_pos(origin)
            threats.append((ex, ey))
            hazards.append(Hazard(ex, ey, radius=100.0, weight=120.0, hard=False, kind=r.kind))
    return hazards, threats


def pick_fishing_spot(
    spy: SpyglassParsed,
    origin: tuple[float, float],
    *,
    recent_spots: list[tuple[float, float]] = (),
    recent_radius: float = 28.0,
    ship_hazards: list[Hazard] = (),
    toward: tuple[float, float] | None = None,
    max_detour: float = 95.0,
    max_backtrack: float = 25.0,
) -> SpyglassRow | None:
    """Pick the best Fishing Spot row from a Spyglass scan, skipping recently fished spots
    and spots sitting right on top of a hostile NPC/player ship. When `toward` is given, only
    considers spots roughly along the way to `toward` (detour overhead <= `max_detour` and
    remaining distance <= current distance + `max_backtrack`)."""
    best = None
    best_score = math.inf
    d_now = ocean_dist(origin, toward) if toward is not None else 0.0
    for r in spy.rows:
        if r.kind != "fishing_spot":
            continue
        est = r.est_pos(origin)
        if any(ocean_dist(est, prev) <= recent_radius for prev in recent_spots):
            continue
        # Skip spots sitting near a hostile NPC ship or an active/remembered player ship
        blocked_by_ship = False
        hz_pen = 0.0
        for hz in ship_hazards:
            if hz.kind.startswith("player_"):
                d = ocean_dist(est, (hz.x, hz.y))
                if d < 100.0:
                    blocked_by_ship = True
                    break
                if d < hz.radius + 15.0:
                    hz_pen += 250.0
            elif hz.kind in ("npc_ship", "ship_hull"):
                d = ocean_dist(est, (hz.x, hz.y))
                if d < 20.0:
                    blocked_by_ship = True
                    break
                if d < hz.radius + 20.0:
                    hz_pen += 60.0
        if blocked_by_ship:
            continue
        if toward is not None:
            d_rem = ocean_dist(est, toward)
            extra = r.distance + d_rem - d_now
            if extra > max_detour or d_rem > d_now + max_backtrack:
                continue
            score = extra + 0.35 * r.distance + hz_pen
        else:
            score = r.distance + hz_pen
        if score < best_score:
            best_score = score
            best = r
    return best


# ---------------------------------------------------------------- Spot throwing
PROP_R = 8                        # a spot's props lie within 4 tiles of its middle in every capture


def find_spot_target(
    world: dict,
    ref_pos: tuple[float, float],
    *,
    max_range: int = FISHING_RANGE,
    spot_pos: tuple[float, float] | None = None,
) -> tuple[int, dict] | None:
    """Find the closest clickable Fishing Spot ground item within `max_range` tiles.

    Prefers known `FISHING_SPOT_GRAPHICS` (or items labeled 'fishing spot'), with `spot_pos`, from the Spyglass tracking
    arrow, those within PROP_R of it (live 20270101 16:07: a barrel on a houseboat's deck, 17 tiles from the spot, was clicked
    18 times, "That is too far away."), and then falls back to any non-ship-passenger, non-corpse
    ground item within 2 tiles of `spot_pos` so unseen prop variants are never skipped."""
    items = world.get("items") or {}
    labels = world.get("labels") or {}
    best = None
    best_d = max_range + 1
    for k, it in items.items():
        if it.get("container") is not None or it.get("data_type") == 2:
            continue
        gr = it.get("graphic")
        lbl = (it.get("name") or labels.get(k) or "").lower()
        if gr not in FISHING_SPOT_GRAPHICS and "fishing spot" not in lbl:
            continue
        x, y, z = it.get("x"), it.get("y"), it.get("z")
        if x is None or y is None or (z is not None and z > 3):
            continue
        if spot_pos is not None and max(abs(x - spot_pos[0]), abs(y - spot_pos[1])) > PROP_R:
            continue
        d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
        if d <= max_range and d < best_d:
            best_d = d
            best = (combat._serial(k), it)
    if best is not None or spot_pos is None:
        return best

    # Fallback: pick any non-passenger, non-corpse ground item sitting right on the tracked spot tile
    ship_parts: set[str] = set()
    for b in (world.get("boats") or {}).values():
        ship_parts.update(b.get("passengers") or ())
    sx, sy = spot_pos
    fb_best = None
    fb_key = None
    for k, it in items.items():
        if k in ship_parts or it.get("container") is not None or it.get("data_type") == 2:
            continue
        if it.get("graphic") == combat.CORPSE_GRAPHIC:
            continue
        x, y, z = it.get("x"), it.get("y"), it.get("z")
        if x is None or y is None or (z is not None and z > 20):
            continue
        if max(abs(x - sx), abs(y - sy)) > 2:
            continue
        d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
        if d > max_range:
            continue
        # Prefer water-level props (z <= 3) closest to exact spot_pos
        rank = (0 if (z is None or z <= 3) else 1, max(abs(x - sx), abs(y - sy)), d)
        if fb_key is None or rank < fb_key:
            fb_key = rank
            fb_best = (combat._serial(k), it)
    return fb_best


@dataclass
class ThrowStep:
    dclick_serial: int | None = None
    fished_out: bool = False
    need_closer: bool = False
    net_broke: bool = False
    monster_emerged: bool = False


class SpotFisher:
    """Manages net-throwing cadence and server feedback at one Fishing Spot. A throw follows the last by
    `cadence_s` (the shortest gap the server takes)."""

    def __init__(self, *, cadence_s: float = THROW_CADENCE_S):
        self.cadence_s = cadence_s
        self.next_throw_t: float = 0.0
        self.throws: int = 0
        self.fished_out: bool = False
        self.need_closer: bool = False
        self.monster_emerged: bool = False
        self.net_breaks: int = 0

    def reset(self):
        self.next_throw_t = 0.0
        self.throws = 0
        self.fished_out = False
        self.need_closer = False
        self.monster_emerged = False

    def observe(self, events: list[dict], now: float) -> ThrowStep:
        step = ThrowStep()
        for ev in events:
            if ev.get("ev") != "speech_heard":
                continue
            txt = (ev.get("text") or "").lower()
            if "completely fished out" in txt:
                self.fished_out = True
                step.fished_out = True
            elif "must be closer" in txt or "too far away from that location" in txt:
                self.need_closer = True
                step.need_closer = True
            elif "currently fishing that spot" in txt or "must wait to perform" in txt:
                self.next_throw_t = max(self.next_throw_t, now + BUSY_BACKOFF_S)
            elif "fishing net has broken" in txt:
                self.net_breaks += 1
                step.net_broke = True
            elif "emerges from the water" in txt:
                self.monster_emerged = True
                step.monster_emerged = True
        return step

    def next_throw(
        self,
        world: dict,
        ref_pos: tuple[float, float],
        now: float,
        *,
        spot_pos: tuple[float, float] | None = None,
    ) -> int | None:
        """Return Fishing Spot item serial to double-click now, or None while waiting."""
        if self.fished_out or now < self.next_throw_t:
            return None
        hit = find_spot_target(world, ref_pos, spot_pos=spot_pos)
        if hit is None:
            return None
        self.next_throw_t = now + self.cadence_s
        self.throws += 1
        self.need_closer = False
        return hit[0]


# ---------------------------------------------------------------- Nets, loot, exotic fish & Hold
def _item_name(world: dict, serial_key: str, item: dict) -> str:
    """The item's name as the server gave it (an item query's answer, else a single-click label), lowercase;
    '' while it has none: the server names an item only when asked (actions.item_query)."""
    return (item.get("name") or (world.get("labels") or {}).get(serial_key) or "").lower()


def is_special_fishing_net(world: dict, serial_key: str, item: dict) -> bool:
    """True for single-use Special Fishing Nets (dropped by sea serpents), False for crafted fishing nets.

    A named net is special when its name says so ('special fishing net', 'special fishing net : 3'); every other
    name is a crafted net ('fishing net', 'exceptional leather fishing net', 'exceptional bronzehide fishing net':
    memory store `names` events, sessions 20261230_*). Hue tells nothing: a crafted net takes its leather's hue.
    A net with no name yet is special only as a stack (crafted nets hold uses and never stack); a single one is
    not classed special before it is named (unnamed_loot)."""
    if item.get("graphic") != NET_GRAPHIC:
        return False
    nm = _item_name(world, serial_key, item)
    if nm:
        return "special" in nm
    return (item.get("amount") or 1) > 1


def is_crafted_leather_net(world: dict, serial_key: str, item: dict) -> bool:
    """True for reusable crafted fishing nets: every 0x0DCA net is_special_fishing_net doesn't take (a single
    net with no name yet is taken for crafted until its name says otherwise: unnamed_loot asks for it)."""
    if item.get("graphic") != NET_GRAPHIC:
        return False
    return not is_special_fishing_net(world, serial_key, item)


def unnamed_loot(world: dict, me: int, hold_serial: int | None = None) -> list[int]:
    """Serials (sorted) of the items whose class needs a name the world model doesn't have yet: single fishing
    nets in the backpack at any bag depth or directly in the Ship's Hold (special or crafted:
    is_special_fishing_net; the world model holds a bag's items only once the bag was opened, and the shelf's
    resupply puts Logan's nets in a bag in his pack: live 20261231_213615), and whatever
    else lies in the backpack's top level outside the kit and the loot graphics (plan_hold_dump moves it only when
    its name reads 'unidentified'). Send them through actions.item_query, a few at a time as the client does
    (dropoff.NAME_BATCH), and wait for the names before counting nets or planning a Hold dump: until then
    count_special_nets misses a lone unnamed special net and plan_hold_dump leaves unnamed gear in the pack.
    One pass over the world's items."""
    items = world.get("items") or {}
    labels = world.get("labels") or {}
    pack = combat.backpack(items, me)
    pk = f"0x{pack:08X}" if pack is not None else None
    hk = f"0x{hold_serial:08X}" if hold_serial is not None else None
    out: list[int] = []
    if pack is not None:
        out.extend(combat._serial(k) for k, it in combat.pack_items(items, pack)
                   if it.get("graphic") == NET_GRAPHIC and it.get("container") != pk
                   and (it.get("amount") or 1) <= 1 and not (it.get("name") or labels.get(k)))
    for k, it in items.items():
        where = it.get("container")
        if where is None or where not in (pk, hk) or it.get("name") or labels.get(k):
            continue
        g = it.get("graphic")
        if g == NET_GRAPHIC:
            if (it.get("amount") or 1) <= 1:
                out.append(combat._serial(k))
        elif (where == pk and g is not None and g not in KIT_GRAPHICS and g not in HOLD_LOOT_GRAPHICS
              and g not in EXOTIC_FISH_GRAPHICS):
            out.append(combat._serial(k))
    return sorted(out)


def count_special_nets(world: dict, me: int, hold_serial: int | None = None) -> int:
    """Total Special Fishing Nets across backpack and Ship's Hold (drives the 8-net bank trigger)."""
    items = world.get("items") or {}
    total = 0
    containers = []
    pack = combat.backpack(items, me)
    if pack is not None:
        containers.append(pack)
    if hold_serial is not None:
        containers.append(hold_serial)
    seen: set[str] = set()
    for cid in containers:
        for k, it in combat.pack_items(items, cid):
            if k in seen:
                continue
            seen.add(k)
            if is_special_fishing_net(world, k, it):
                total += int(it.get("amount") or 1)
    return total


def count_leather_nets(world: dict, me: int) -> int:
    """Crafted fishing nets in the backpack at any bag depth (is_crafted_leather_net), whatever their leather or
    hue. A single net with no name yet counts as crafted until unnamed_loot's query names it. Live 20261231: the
    four nets the shelf had put in a bag were not counted, and the voyage went home for nets with them aboard."""
    items = world.get("items") or {}
    pack = combat.backpack(items, me)
    if pack is None:
        return 0
    return sum(1 for k, it in combat.pack_items(items, pack) if is_crafted_leather_net(world, k, it))


def _is_hold_item(world: dict, serial_key: str, item: dict) -> bool:
    if item.get("graphic") in HOLD_HATCH_GRAPHICS:
        return True
    lbl = (item.get("name") or (world.get("labels") or {}).get(serial_key) or "").lower()
    return "ship's hold" in lbl


def find_hold(world: dict, own_ship_serial: int | None, ref_pos: tuple[float, float] | None) -> int | None:
    """Locate our ship's Hold hatch (N/E/S/W graphics or label \"ship's hold\") from `world['boats']`
    passengers or within 10 tiles of `ref_pos`."""
    items = world.get("items") or {}
    if own_ship_serial is not None:
        b = (world.get("boats") or {}).get(f"0x{own_ship_serial:08X}")
        for ps in (b or {}).get("passengers") or ():
            it = items.get(ps)
            if it and _is_hold_item(world, ps, it):
                return combat._serial(ps)
    if ref_pos is None:
        return None
    best = None
    best_d = 11
    for k, it in items.items():
        if it.get("container") is not None or not _is_hold_item(world, k, it):
            continue
        x, y = it.get("x"), it.get("y")
        if x is not None and y is not None:
            d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
            if d < best_d:
                best_d = d
                best = combat._serial(k)
    return best


def hold_item_count(world: dict, hold_serial: int) -> tuple[int, int]:
    """Return `(item_count, cap)` for the Ship's Hold from its label `[N/125 items]` or loaded items."""
    hk = f"0x{hold_serial:08X}"
    it = (world.get("items") or {}).get(hk) or {}
    lbl = it.get("name") or (world.get("labels") or {}).get(hk) or ""
    m = _HOLD_CAP_RE.search(lbl)
    if m:
        return int(m.group(1)), int(m.group(2))
    loaded = sum(1 for _, x in combat.pack_items(world.get("items") or {}, hold_serial))
    return loaded, 125


def find_sea_corpses(world: dict, ref_pos: tuple[float, float], *, max_range: int = CORPSE_LOOT_RANGE) -> list[int]:
    """Non-human sea-monster corpses (`0x2006`) within `max_range` tiles, closest first."""
    out = []
    for k, it in (world.get("items") or {}).items():
        if it.get("container") is not None or it.get("graphic") != combat.CORPSE_GRAPHIC:
            continue
        if combat.human_corpse(it):
            continue
        x, y = it.get("x"), it.get("y")
        if x is None or y is None:
            continue
        d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
        if d <= max_range:
            out.append((d, combat._serial(k)))
    out.sort()
    return [s for _, s in out]


def plan_corpse_loot(world: dict, corpse_serial: int) -> list[tuple[int, int]]:
    """Ordered `[(item_serial, amount), ...]` to loot from an opened sea-monster corpse.
    Prioritizes Special Fishing Nets (0x0DCA), Doubloons (0x0F33), Gold (0x0EED), then rest."""
    ck = f"0x{corpse_serial:08X}"
    scored: list[tuple[int, int, int]] = []
    for k, it in (world.get("items") or {}).items():
        if it.get("container") != ck:
            continue
        g = it.get("graphic")
        amt = int(it.get("amount") or 1)
        if g == NET_GRAPHIC:
            prio = 0
        elif g == DOUBLOON_GRAPHIC:
            prio = 1
        elif g == GOLD_GRAPHIC:
            prio = 2
        else:
            prio = 3
        scored.append((prio, combat._serial(k), amt))
    scored.sort()
    return [(ser, amt) for _, ser, amt in scored]


def find_scissors(world: dict, me: int) -> int | None:
    hits = healing.in_pack(world, me, SCISSORS_GRAPHIC)
    return hits[0][0] if hits else None


def find_exotic_fish(world: dict, me: int) -> list[int]:
    """Serials of cuttable exotic/aquarium fish in the backpack (Cut Exotic Fish.razor graphics)."""
    items = world.get("items") or {}
    pack = combat.backpack(items, me)
    if pack is None:
        return []
    out = []
    for k, it in combat.pack_items(items, pack):
        if it.get("graphic") in EXOTIC_FISH_GRAPHICS:
            out.append(combat._serial(k))
    return sorted(out)


def plan_hold_dump(
    world: dict,
    me: int,
    hold_serial: int,
    *,
    loot_bag_serial: int | None = None,
    looted_serials: set[int] | frozenset[int] = frozenset(),
    include_exotic_fish: bool = False,
) -> list[tuple[int, int, int]]:
    """Plan `[(item_serial, amount, dest_container), ...]` moves from backpack top-level
    into the Ship's Hold using an EXPLICIT allowlist (matching `Dump Loot to Hold.razor`).

    Only moves: Special Fishing Nets, fish/crabs/lobsters/fillets, gold, doubloons, gems,
    scrolls, maps/MIBs, explicitly `unidentified` gear, and items recorded in `looted_serials`
    from sea-monster corpses this run. Never touches bags, satchels, weapons, spellbooks, or kit.

    `unidentified` and a single net's kind are read from the item's name: an item the server hasn't named yet
    (unnamed_loot) is left where it is, so ask for the names first.
    """
    items = world.get("items") or {}
    pack = combat.backpack(items, me)
    if pack is None:
        return []
    pk = f"0x{pack:08X}"
    moves: list[tuple[int, int, int]] = []
    for k, it in items.items():
        if it.get("container") != pk:
            continue
        g = it.get("graphic")
        if g is None or g in KIT_GRAPHICS:
            continue
        ser = combat._serial(k)
        is_unid = "unidentified" in _item_name(world, k, it)
        allowed = (
            is_special_fishing_net(world, k, it)
            or g in HOLD_LOOT_GRAPHICS
            or (include_exotic_fish and g in EXOTIC_FISH_GRAPHICS)
            or is_unid
            or (ser in looted_serials)
        )
        if not allowed:
            continue
        amt = int(it.get("amount") or 1)
        dest = (loot_bag_serial or hold_serial) if is_unid else hold_serial
        moves.append((ser, amt, dest))
    # Prioritize Special Fishing Nets, doubloons, gold first
    def _prio(mv):
        it = items.get(f"0x{mv[0]:08X}") or {}
        g = it.get("graphic")
        if g == NET_GRAPHIC:
            return 0
        if g == DOUBLOON_GRAPHIC:
            return 1
        if g == GOLD_GRAPHIC:
            return 2
        return 3
    moves.sort(key=lambda mv: (_prio(mv), mv[0]))
    return moves


# ---------------------------------------------------------------- Castaway rescue
CASTAWAY_TOWNS = (
    "Corpse Creek",
    "Horseshoe Bay",
    "Anchor's Rest",
    "Shelter Island",
    "Southreach Inn",
    "Sunken City",
    "Old Jhelom",
    "Prevalia",
    "Andaria",
    "Cambria",
    "Terran",
    "Outpost",
    "Riverrun",
)


# Where a Castaway goes home: water inside the town's guard zone, a few tiles past the line it was crossed at. Each of
# the four rescues at lawful towns on record (ship's tracks of 2026-12-30 to 2027-01-01) ended as the ship crossed it; the
# Dockmaster's context menu completed none (live 20270101 01:12:46-01:13:36, Terran: opened a dozen times from 8 tiles).
# Terran's and Anchor's Rest's lie 120-130 tiles from the dock. The zones are not in the client data. [INFERENCE] for the
# towns marked so: the reachable water nearest to the town's bank or to a tile known to be guarded.
CASTAWAY_LANDINGS: dict[str, tuple[tuple[int, int], ...]] = {
    "Terran": ((660, 1426), (659, 1549)),               # the second 14 tiles west of the dock (live 20270101 19:16:11)
    "Anchor's Rest": ((3790, 577),),
    "Shelter Island": ((1943, 2645),),
    "Prevalia": ((2020, 1636),),
    "Horseshoe Bay": ((2025, 2139), (2033, 2170)),      # [INFERENCE]
    "Outpost": ((3069, 600), (3092, 573)),              # [INFERENCE]
    "Andaria": ((2247, 773), (2213, 455)),              # [INFERENCE]
    "Cambria": ((1837, 3164), (1796, 2871)),            # [INFERENCE]
}
CASTAWAY_GUESSED = {"Horseshoe Bay", "Outpost", "Andaria", "Cambria"}       # nobody seen going home there yet (castaways.Places learns)


def parse_castaway_town(text: str | None) -> str | None:
    """Extract a Castaway's destination town from a single-click label or speech line
    (e.g. 'Kelsey the castaway (Prevalia)' or 'Please take me to Horseshoe Bay!')."""
    if not text:
        return None
    tm = _TOWN_RE.search(text)
    if tm:
        cand = tm.group(1).strip()
        if cand and "castaway" not in cand.lower():
            return cand
    low = text.lower()
    for town in CASTAWAY_TOWNS:
        if town.lower() in low:
            return town
    return None


def is_lawless_town(town: str | None) -> bool:
    """True for lawless castaway destinations we intentionally skip (Corpse Creek)."""
    return bool(town and "corpse creek" in town.lower())


@dataclass(frozen=True)
class CastawayInfo:
    serial: int
    name: str
    town: str | None
    x: int
    y: int
    aboard: bool


def find_castaways(
    world: dict,
    ref_pos: tuple[float, float] | None,
    *,
    own_ship_serial: int | None = None,
) -> list[CastawayInfo]:
    """Find all Castaway NPCs aboard our ship or in view at a Fishing Spot (aboard first, then closest)."""
    passengers: set[str] = set()
    if own_ship_serial is not None:
        b = (world.get("boats") or {}).get(f"0x{own_ship_serial:08X}")
        passengers.update((b or {}).get("passengers") or ())

    out: list[CastawayInfo] = []
    for k, m in (world.get("mobiles") or {}).items():
        if m.get("notoriety") != 7:
            continue
        lbl = (world.get("labels") or {}).get(k) or m.get("name") or ""
        if "castaway" not in lbl.lower():
            continue
        x, y = m.get("x"), m.get("y")
        if x is None or y is None:
            continue
        aboard = k in passengers
        town = parse_castaway_town(lbl) or parse_castaway_town(m.get("name"))
        out.append(CastawayInfo(
            serial=combat._serial(k),
            name=m.get("name") or lbl,
            town=town,
            x=int(x),
            y=int(y),
            aboard=aboard,
        ))
    out.sort(key=lambda c: (
        0 if c.aboard else 1,
        max(abs(c.x - ref_pos[0]), abs(c.y - ref_pos[1])) if ref_pos is not None else 0,
    ))
    return out


def find_castaway(
    world: dict,
    ref_pos: tuple[float, float] | None,
    *,
    own_ship_serial: int | None = None,
) -> CastawayInfo | None:
    """Find the highest-priority Castaway NPC aboard our ship or in view at a Fishing Spot."""
    hits = find_castaways(world, ref_pos, own_ship_serial=own_ship_serial)
    return hits[0] if hits else None
