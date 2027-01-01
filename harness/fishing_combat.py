"""Sea-monster combat, MVP Pooner sustain/buffs, weapon auto-equip & Ship Repair Kit (docs/FISHING_LOOP.md §10).

Pure decision helpers + lightweight state trackers operating on state-port `world` snapshots
so they work identically in `loop_fishing.py` and offline tests.
"""
from __future__ import annotations

import re
from dataclasses import dataclass

import actions
import combat
import fishing_spot
import healing
import uomap

# Ship hotbar & repair gump IDs (docs/BOATING.md §3.2)
GUMP_SHIP_STATUS = 0x492824C5
GUMP_SHIP_ABILITIES = 0x69C42589
GUMP_SHIP_CREW = 0x66B1ACF3
GUMP_REPAIR_KIT = 0x4BCB6173

REPAIR_BTN_HULL = 2
REPAIR_BTN_SAILS = 3
REPAIR_BTN_GUNS = 4
ABILITIES_BTN_REPAIR = 13

# MVP Pooner item graphics
HARPOON_GRAPHIC = 0x79C1             # 31169
TRIDENT_GRAPHIC = 0x79C4             # 31172
WEAPON_GRAPHICS = (TRIDENT_GRAPHIC, HARPOON_GRAPHIC)
BANDAGE_GRAPHIC = 0x0E21
REPAIR_KIT_GRAPHIC = 0x649E
FOOD_TRAY_GRAPHICS = (0x70D5, 0x0991, 0x0992)
AGILITY_POTION_GRAPHIC = 0x0F08      # Blue Potion
RESIST_POTION_GRAPHIC = 0x0F06       # Black Potion (Magic Resist)

# Thresholds matching `Minimum Viable Pooner - Spyglass and Fish.razor`
HEAL_POT_MISSING = 30
HOLY_LIGHT_MISSING = 50
HOLY_LIGHT_CD_S = 31.0
HOLY_LIGHT_MIN_CHIV = 95.0
CHIVALRY_SKILL_ID = 51
REFRESH_STAM_MISSING = 5
BANDAGE_TIMEOUT_S = 12.0             # a bandage takes 10.0 s from its begin line to its end line (live 20261230_181501, n=40)
BANDAGE_RETRY_S = 1.5                # a bandage's double-click again when nothing confirmed the first
# What the server says about a bandage (live 20261230_181501): 0xC1 clilocs for the cursor's prompt, the begin
# (41 of 41, each with a 10 s 'Triage' buff) and a refusal; the end comes as plain speech (BoaterSustain.observe)
CLILOC_BANDAGE_BEGIN = 500956        # "You begin applying the bandages."
CLILOC_NOT_DAMAGED = 500955          # "That being is not damaged!"
CLILOC_ACTION_WAIT = combat.CLILOC_ACTION_WAIT   # "You must wait to perform another action.": the click was dropped
ACTION_GAP_S = healing.USE_GAP_S     # 0.55 s server action delay
STAT_POTION_RECHECK_S = 120.0        # fallback timer if server buff title is blank
FOOD_RECHECK_S = 600.0
# How far the Trident/Harpoon reaches at sea, Chebyshev tiles: of Logan's 1,157 swings aboard (S2C 0x2F, captures
# 20261230_181501, _205751, _215327, _233551) 26 landed at 10 tiles, 35 at 9 and none farther.
WEAPON_REACH = 10
# How far out a sea monster is picked: the reach plus the 4 tiles a walk along the 9-tile deck can close. A target
# beyond WEAPON_REACH can't be hit from where Logan stands: the runner has to close on it (or wait for it to come).
COMBAT_RANGE = WEAPON_REACH + 4
HUMAN_BODY_GRAPHICS = frozenset({0x0190, 0x0191, 0x0192, 0x0193, 0x025D, 0x025E})
# Words of an NPC ship crew's name: the ranks, and the factions that sail (docs/BOATING.md §3.5: raider, norse, vile,
# ossuarian, lizardman, drow, pirate, submerged, explorer, tradesman, fisherman). Matched as whole words
# (_NPC_CREW_RE): "drow" must not take the "drowned dead" a fishing spot spawns.
NPC_CREW_WORDS = (
    "captain", "crew", "pirate", "raider", "norse", "druid", "tradesman",
    "merchant", "explorer", "corsair", "marauder", "reaver", "sailor",
    "boatswain", "quartermaster", "fisherman",
    "vile", "ossuarian", "lizardman", "drow", "submerged",
)
_NPC_CREW_RE = re.compile(
    r"(?<![a-z])(?:" + "|".join(map(re.escape, NPC_CREW_WORDS)) + r")(?:s|man|men|member|members)?(?![a-z])")

_GAUGE_RE = re.compile(r"(\d+)\s*/\s*(\d+)(?:\s*\(([\d.]+)%\))?")
_LAYOUT_TOKEN_RE = re.compile(r"\{\s*([^}]+?)\s*\}")
_COOLDOWN_RE = re.compile(r"(?:(\d+)m)?\s*(?:(\d+)s)?")

# Abilities & Repair hotbar 0x69C42589 as the server lays it out (harness/testdata/ship_gumps.json): an ability's
# name at (70, y), its status at (70, y + 19), its button at (32, y + 6), the slots 43 px apart; the Ship Repair
# button 13 at (272, 254) with its status at (267..285, 286), centred under it.
ABILITY_STATUS_DY = 26               # an ability's status: the text this far below its name at most, in its column
ABILITY_COLUMN_DX = 4
# The status can stand right of the name's x: live 2026-12-31 the hotbar had two small buttons (8, 9) under the
# name at (68, y + 23) and (89, y + 23) and the status beside them at (113, y + 19). The repair column starts at 234.
ABILITY_STATUS_DX = 60
ABILITY_BUTTON_DY = 14               # its button: left of the name, within this of its row
REPAIR_STATUS_PX = 48                # the repair's status: the text nearest button 13 within this in x and in y (the
#                                      rule of viz/src/boating.ts parseShipRepairStatus, so the HUD and the runner agree)
# A repair's work, from its button to "<Part> repaired!": 10.3-11.1 s live (20261230_181501, n=7). The kit gump
# reads 'Repairs Underway' for that long while the hotbar goes on reading 'Ready'.
REPAIR_WORK_S = 11.5
# The server re-sends the hotbars every 3.0 s (median 3.01 s, p95 3.05 s over 6,829 refreshes in four captures):
# a repair's cooldown shows on the hotbar up to this long after the repair lands.
HOTBAR_REFRESH_S = 3.0
REPAIR_HOLD_S = REPAIR_WORK_S + HOTBAR_REFRESH_S   # no kit this long after a repair's button: its work, then the hotbar's word
# Ship multis are the 0xF3 multi graphics below this (stilt houses start there: loop_fishing._in_view_ship_hazards);
# a ship's deck stands 3 above its multi's z -5 (every crewman and boarder in the captures at z -2).
SHIP_MULTI_MAX = 0x60
DECK_Z = -2


# ---------------------------------------------------------------- Sea-monster targeting
def _sea_target_priority(name: str) -> int:
    """Lower number = higher priority: termites chew the hull directly, sea serpents drop Special Nets."""
    low = name.lower()
    if "termite" in low:
        return 0
    if "sea serpent" in low:
        return 1
    if any(w in low for w in ("leaper", "crawler", "daemon", "kraken", "crab", "elemental")):
        return 2
    return 3


def is_npc_crew_name(name: str) -> bool:
    """True when `name` reads as an NPC ship's crew (NPC_CREW_WORDS, whole words)."""
    return _NPC_CREW_RE.search(name.lower()) is not None


def _ship_passengers(world: dict, me: int, own_ship_serial: int | None) -> tuple[set[str], set[str]]:
    """(ours, others): the serial keys riding our ship and those riding any other ship (`world["boats"]`: each
    ship's passengers as of its last 0xF6). Ours is `own_ship_serial`, else the ship that carries `me`."""
    mk = f"0x{me:08X}"
    ok = f"0x{own_ship_serial:08X}" if own_ship_serial is not None else None
    ours: set[str] = set()
    others: set[str] = set()
    for bk, b in (world.get("boats") or {}).items():
        riders = b.get("passengers") or ()
        if bk == ok or (ok is None and mk in riders):
            ours.update(riders)
        else:
            others.update(riders)
    return ours, others - ours


_HULLS: dict[int, frozenset] = {}


def _hull_tiles(multi_id: int) -> frozenset:
    """The (dx, dy) tiles ship multi `multi_id` covers around its own tile (the client's multi.mul, read once)."""
    hull = _HULLS.get(multi_id)
    if hull is None:
        hull = _HULLS[multi_id] = frozenset((dx, dy) for dx, dy, _dz, _g in uomap.multi_components(multi_id))
    return hull


def _other_ship_hulls(world: dict, me: int, own_ship_serial: int | None) -> list[tuple[int, int, frozenset]]:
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
        hull = _hull_tiles(g)
        if k == ok or (ok is None and ((b is not None and mk in (b.get("passengers") or ()))
                                       or ((s.get("x") or 0) - x, (s.get("y") or 0) - y) in hull)):
            continue
        out.append((x, y, hull))
    return out


def pick_sea_target(
    world: dict,
    me: int,
    *,
    own_ship_serial: int | None = None,
    max_range: int = COMBAT_RANGE,
) -> tuple[int, dict, str] | None:
    """Choose the highest-priority attackable sea monster within `max_range` tiles: one the weapon reaches
    (WEAPON_REACH) before one it doesn't, then termites, sea serpents, the rest.
    Returns `(serial, mobile_dict, label)` or None. Never targets players, own crew, Castaways, or anything riding
    another ship: an NPC ship's crew is monster-bodied as often as human (live 20261230_233551: 'a jackal spirit'
    0x0187 and 'a blood daemon' 0x0009 among another ship's 0xF6 passengers). A ship that hasn't moved in view
    has no passenger list: whoever stands at deck height on its hull's tiles rides it (_other_ship_hulls)."""
    s = world.get("self") or {}
    sx, sy = s.get("x"), s.get("y")
    if sx is None or sy is None:
        return None
    own_passengers, other_passengers = _ship_passengers(world, me, own_ship_serial)
    other_hulls = None

    best = None
    best_rank = None
    for k, m in (world.get("mobiles") or {}).items():
        ser = combat._serial(k)
        if ser == me:
            continue
        if m.get("notoriety") in (1, 2, 7):
            continue
        # Never target another player (flag 0x20), humanoid NPC ship crew (0x0190/0x0191), or Castaways
        if (m.get("flags") or 0) & 0x20:
            continue
        if (m.get("graphic") or 0) in HUMAN_BODY_GRAPHICS:
            continue
        if k in other_passengers:
            continue
        lbl = (world.get("labels") or {}).get(k) or m.get("name") or ""
        if "castaway" in lbl.lower() or is_npc_crew_name(lbl):
            continue
        # Skip non-combat crew carried on own ship (notoriety 2 already excluded above)
        if k in own_passengers and m.get("notoriety") not in combat.ATTACKABLE_NOTORIETY:
            continue
        x, y, z = m.get("x"), m.get("y"), m.get("z")
        if x is None or y is None:
            continue
        # Ignore coastal land mobs (z >= 0 off our ship; sea monsters are at z=-5 and boarders on deck are z=-2)
        if k not in own_passengers and z is not None and int(z) >= 0:
            continue
        dist = max(abs(x - sx), abs(y - sy))
        if dist > max_range:
            continue
        if k not in own_passengers and z is not None and int(z) == DECK_Z:
            if other_hulls is None:
                other_hulls = _other_ship_hulls(world, me, own_ship_serial)
            if any((x - hx, y - hy) in hull for hx, hy, hull in other_hulls):
                continue
        ok_atk, _ = combat.attackable(world, k)
        if not ok_atk:
            continue
        hp = m.get("hits")
        hp_max = m.get("hits_max")
        hp_pct = (hp / hp_max) if (hp is not None and hp_max) else 1.0
        rank = (0 if dist <= WEAPON_REACH else 1, _sea_target_priority(lbl),
                0 if k in own_passengers else 1, hp_pct, dist)
        if best_rank is None or rank < best_rank:
            best_rank = rank
            best = (ser, m, lbl or k)
    return best


def attack_sequence(world: dict, target_serial: int) -> list[bytes]:
    """Packets to engage `target_serial` (enables war mode if off, then stock status+attack)."""
    pkts: list[bytes] = []
    if not (world.get("self") or {}).get("warmode"):
        pkts.append(actions.war_mode(True))
    pkts.extend(combat.attack_packets(world, target_serial))
    return pkts


# ---------------------------------------------------------------- Weapon auto-equip
def has_weapon_equipped(world: dict, me: int) -> bool:
    """True if a fishing weapon (WEAPON_GRAPHICS: Trident, Harpoon) is in hand. Whatever else a hand layer holds is
    not one: a spellbook wears on layer 0x01, a shield or a torch on 0x02 (tiledata), the Trident on 0x02 (live)."""
    mk = f"0x{me:08X}"
    for it in (world.get("items") or {}).values():
        if (it.get("container") == mk and it.get("graphic") in WEAPON_GRAPHICS
                and it.get("layer") in (combat.LAYER_ONE_HANDED, combat.LAYER_TWO_HANDED)):
            return True
    return False


def find_fishing_weapon_in_pack(world: dict, me: int) -> int | None:
    """Return serial of a Trident (0x79C4) or Harpoon (0x79C1) in backpack, accepting either."""
    for g in WEAPON_GRAPHICS:
        hits = healing.in_pack(world, me, g)
        if hits:
            return hits[0][0]
    return None


# ---------------------------------------------------------------- MVP Pooner Sustain & Buffs
def _chivalry(me_dict: dict) -> float:
    sk = (me_dict.get("skills") or {}).get(str(CHIVALRY_SKILL_ID)) or {}
    return (sk.get("value") or 0) / 10.0


def _has_buff_title(world: dict, me: int, keyword: str) -> bool:
    buffs = (world.get("buffs") or {}).get(f"0x{me:08X}") or {}
    kw = keyword.lower()
    for b in buffs.values():
        if kw in (b.get("title") or "").lower():
            return True
    return False


@dataclass(frozen=True)
class SustainAction:
    kind: str               # "cure" | "heal_pot" | "holy_light" | "bandage" | "equip_weapon" | "refresh" | "food" | "strength" | "agility" | "resist"
    packets: tuple[bytes, ...]
    note: str
    needs_self_target: bool = False  # True for bandage (wait for 0x6C cursor then target self)


class BoaterSustain:
    """Ports `Minimum Viable Pooner - Spyglass and Fish.razor` sustain, weapon & buff loop."""

    def __init__(self):
        self.potions = healing.PotionClock()
        self.last_action_t: float = -1e9
        self.holy_light_ready_t: float = 0.0
        # Bandaging: no other bandage before `bandaging_until`. It starts only once the bandage is being applied
        # (the server's begin line, or the runner's confirm_bandage); a double-click alone leaves `bandage_sent_t`.
        self.bandaging_until: float = 0.0
        self.bandage_sent_t: float | None = None
        self.last_drink: dict[str, float] = {}

    @property
    def bandage_pending(self) -> bool:
        """A bandage was double-clicked and nothing has confirmed or cancelled it yet."""
        return self.bandage_sent_t is not None

    def confirm_bandage(self, now: float):
        """The runner answered the bandage's cursor with Logan: the bandage is being applied."""
        self.bandage_sent_t = None
        self.bandaging_until = now + BANDAGE_TIMEOUT_S

    def cancel_bandage(self):
        """The bandage's double-click came to nothing (no cursor, or the click refused): the next step may click
        again as soon as the action gap allows."""
        self.bandage_sent_t = None
        self.bandaging_until = 0.0
        self.last_drink.pop("bandage", None)

    def observe(self, events: list[dict], now: float):
        for ev in events:
            w = healing.potion_wait(ev)
            if w is not None:
                self.potions.refused(now, w)
            if ev.get("ev") == "cliloc":
                n = ev.get("cliloc")
                if n == CLILOC_BANDAGE_BEGIN:
                    self.confirm_bandage(now)
                elif n == CLILOC_NOT_DAMAGED or (n == CLILOC_ACTION_WAIT and self.bandage_pending):
                    self.cancel_bandage()
                continue
            if ev.get("ev") != "speech_heard":
                continue
            txt = (ev.get("text") or "").lower()
            if "holy symbols remaining:" in txt:
                self.holy_light_ready_t = max(self.holy_light_ready_t, now + HOLY_LIGHT_CD_S)
            elif any(p in txt for p in (
                "finish applying the bandages",
                "heal what little damage",
                "you apply the bandages",
                "did not survive",
                "not damaged enough",
            )):
                self.bandage_sent_t = None
                self.bandaging_until = 0.0

    def _ready_gap(self, now: float) -> bool:
        return (now - self.last_action_t) >= ACTION_GAP_S

    def _can_retry(self, kind: str, now: float, cd: float) -> bool:
        return (now - self.last_drink.get(kind, -1e9)) >= cd

    def step(self, world: dict, me: int, now: float) -> SustainAction | None:
        """Choose at most one sustain/buff/equip action for this tick, or None."""
        if not self._ready_gap(now):
            return None
        s = world.get("self") or {}
        if s.get("dead"):
            return None
        hits, hits_max = s.get("hits"), s.get("hits_max")
        stam, stam_max = s.get("stam"), s.get("stam_max")
        missing_hp = (hits_max - hits) if (hits is not None and hits_max) else 0
        missing_stam = (stam_max - stam) if (stam is not None and stam_max) else 0

        # 1. Poison -> Orange Cure Potion
        if s.get("poisoned") and self._can_retry("cure", now, 1.5):
            pots = healing.in_pack(world, me, healing.CURE_POTION_GRAPHIC)
            if pots:
                self.last_action_t = self.last_drink["cure"] = now
                return SustainAction("cure", (actions.dclick(pots[0][0]),), "poisoned -> cure potion")

        # 2. Heal Potion (Yellow) when missing >= 30 HP
        if missing_hp >= HEAL_POT_MISSING and self.potions.ready(now):
            pots = healing.in_pack(world, me, healing.HEAL_POTION_GRAPHIC)
            if pots:
                self.last_action_t = now
                self.potions.started(now)
                return SustainAction("heal_pot", (actions.dclick(pots[0][0]),), f"hp -{missing_hp} -> heal potion")

        # 3. [Holylight (Chivalry > 95) when missing >= 50 HP
        if missing_hp >= HOLY_LIGHT_MISSING and _chivalry(s) >= HOLY_LIGHT_MIN_CHIV and now >= self.holy_light_ready_t:
            self.last_action_t = now
            self.holy_light_ready_t = now + 3.0  # short guard until server confirms 31s
            return SustainAction("holy_light", (actions.say_ascii("[Holylight"),), f"hp -{missing_hp} -> [Holylight")

        # 4. Bandage Self when hurt & not already bandaging
        if missing_hp > 0 and now >= self.bandaging_until and self._can_retry("bandage", now, BANDAGE_RETRY_S):
            bands = healing.in_pack(world, me, BANDAGE_GRAPHIC)
            if bands:
                self.last_action_t = self.last_drink["bandage"] = self.bandage_sent_t = now
                return SustainAction("bandage", (actions.dclick(bands[0][0]),), f"hp -{missing_hp} -> bandage self", needs_self_target=True)

        # 5. Re-equip Trident or Harpoon if hands empty
        if not has_weapon_equipped(world, me) and self._can_retry("equip_weapon", now, 2.0):
            wser = find_fishing_weapon_in_pack(world, me)
            if wser is not None:
                self.last_action_t = self.last_drink["equip_weapon"] = now
                return SustainAction("equip_weapon", (actions.dclick(wser),), f"equip weapon 0x{wser:08X}")

        # 6. Refresh Potion (Red) when stam missing >= 5
        if missing_stam >= REFRESH_STAM_MISSING and self._can_retry("refresh", now, 3.0):
            pots = healing.in_pack(world, me, healing.REFRESH_POTION_GRAPHIC)
            if pots:
                self.last_action_t = self.last_drink["refresh"] = now
                return SustainAction("refresh", (actions.dclick(pots[0][0]),), f"stam -{missing_stam} -> refresh potion")

        # 7. Food tray (fish feast)
        if not _has_buff_title(world, me, "food") and self._can_retry("food", now, FOOD_RECHECK_S):
            for fg in FOOD_TRAY_GRAPHICS:
                food = healing.in_pack(world, me, fg)
                if food:
                    self.last_action_t = self.last_drink["food"] = now
                    return SustainAction("food", (actions.dclick(food[0][0]),), "eat food tray")

        # 8. Stat potions (Strength White, Agility Blue, Magic Resist Black)
        for kind, graphic, kw in (
            ("strength", healing.STRENGTH_POTION_GRAPHIC, "strength"),
            ("agility", AGILITY_POTION_GRAPHIC, "agility"),
            ("resist", RESIST_POTION_GRAPHIC, "resist"),
        ):
            if not _has_buff_title(world, me, kw) and self._can_retry(kind, now, STAT_POTION_RECHECK_S):
                pots = healing.in_pack(world, me, graphic)
                if pots:
                    self.last_action_t = self.last_drink[kind] = now
                    return SustainAction(kind, (actions.dclick(pots[0][0]),), f"drink {kind} potion")

        return None


# ---------------------------------------------------------------- Ship status & repair
@dataclass(frozen=True)
class ShipIntegrity:
    hull_pct: float | None = None
    sails_pct: float | None = None
    guns_pct: float | None = None
    repair_ready: bool = False
    repair_status: str | None = None


def _parse_pct(lines: list[str], label: str) -> float | None:
    low = label.lower()
    for i, ln in enumerate(lines):
        if ln.strip().lower() == low and i + 1 < len(lines):
            m = _GAUGE_RE.search(lines[i + 1])
            if m:
                if m.group(3) is not None:
                    return float(m.group(3))
                cur, mx = int(m.group(1)), int(m.group(2))
                return (100.0 * cur / mx) if mx > 0 else None
    return None


def _gump_controls(gump: dict) -> tuple[list[tuple[int, int, str]], list[tuple[int, int, int]]]:
    """(texts, buttons) of a gump's layout: each `text` as (x, y, its line), each `button` as (x, y, id). The lines
    are interned (one 'Ready' line serves every control that reads Ready), so a control's text is the line its own
    token indexes, never a line found by its place in `lines`."""
    lines = gump.get("lines") or ()
    texts: list[tuple[int, int, str]] = []
    buttons: list[tuple[int, int, int]] = []
    for tok in _LAYOUT_TOKEN_RE.findall(gump.get("layout") or ""):
        parts = tok.split()
        try:
            if parts[0] == "button" and len(parts) >= 8:
                buttons.append((int(parts[1]), int(parts[2]), int(parts[7])))
            elif parts[0] == "text" and len(parts) >= 5:
                idx = int(parts[4])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[1]), int(parts[2]), lines[idx]))
        except ValueError:
            continue
    return texts, buttons


def _open_gump(world: dict, gump_id: int) -> dict | None:
    """The newest open gump of `gump_id` (the server's gump serials only grow)."""
    for g in reversed(world.get("gumps") or ()):
        if g.get("open") and fishing_spot.gump_id_int(g) == gump_id:
            return g
    return None


def _repair_status(abil_gump: dict) -> str | None:
    """The Ship Repair control's status on the Abilities hotbar ('Ready' or its cooldown, e.g. '2m 26s'): the text
    laid out at repair button 13. An ability's status in the left column is never it."""
    texts, buttons = _gump_controls(abil_gump)
    at = next(((x, y) for x, y, bid in buttons if bid == ABILITIES_BTN_REPAIR), None)
    if at is None:
        return None
    bx, by = at
    near = [(abs(tx - bx) + abs(ty - by), txt) for tx, ty, txt in texts
            if abs(tx - bx) <= REPAIR_STATUS_PX and abs(ty - by) <= REPAIR_STATUS_PX]
    return min(near)[1].strip() if near else None


def cooldown_seconds(text: str) -> float | None:
    """Seconds of a hotbar/kit cooldown as the server writes it ('2m 26s', '3m', '58s'), None for anything else."""
    m = _COOLDOWN_RE.fullmatch(text.strip())
    if m is None or (m.group(1) is None and m.group(2) is None):
        return None
    return 60.0 * int(m.group(1) or 0) + int(m.group(2) or 0)


def parse_ship_status(world: dict) -> ShipIntegrity:
    """Read Hull / Sails / Guns % from Ship Hotbar 0x492824C5 and the Ship Repair status from the repair
    control of hotbar 0x69C42589 (_repair_status)."""
    status_g = None
    abil_g = None
    for g in reversed(world.get("gumps") or ()):
        if not g.get("open"):
            continue
        gid = fishing_spot.gump_id_int(g)
        if gid == GUMP_SHIP_STATUS and status_g is None:
            status_g = g
        elif gid == GUMP_SHIP_ABILITIES and abil_g is None:
            abil_g = g
    slines = (status_g or {}).get("lines") or []
    rep_status = _repair_status(abil_g) if abil_g is not None else None
    return ShipIntegrity(
        hull_pct=_parse_pct(slines, "Hull"),
        sails_pct=_parse_pct(slines, "Sails"),
        guns_pct=_parse_pct(slines, "Guns"),
        repair_ready=(rep_status is not None and rep_status.lower() == "ready"),
        repair_status=rep_status,
    )


def find_ready_ship_ability(world: dict, keyword: str = "mariner's fortune") -> tuple[dict, int] | None:
    """If Ship Abilities Hotbar (`0x69C42589`) shows ability `keyword` as `Ready`, return `(gump, button_id)`.
    The ability's status is the text under its own name in its own column, its button the one on its row: the
    Ship Repair status and button 13 in the right column are never taken for it."""
    g = _open_gump(world, GUMP_SHIP_ABILITIES)
    if g is None:
        return None
    texts, buttons = _gump_controls(g)
    kw = keyword.lower()
    for tx, ty, txt in texts:
        if kw not in txt.lower():
            continue
        status = min(((sy - ty, stxt) for sx, sy, stxt in texts
                      if -ABILITY_COLUMN_DX <= sx - tx <= ABILITY_STATUS_DX and 0 < sy - ty <= ABILITY_STATUS_DY),
                     default=None)
        if status is None or status[1].strip().lower() != "ready":
            continue
        btn = min(((abs(by - ty), bid) for bx, by, bid in buttons
                   if bx < tx and abs(by - ty) <= ABILITY_BUTTON_DY), default=None)
        if btn is not None:
            return g, btn[1]
    return None


@dataclass
class RepairClock:
    """What plan_ship_repair remembers between calls: no kit is opened before `retry_t`. `working`: the hold is
    a repair at work (its hit points are on their way: the button just pressed, or a kit gump that read 'Repairs
    Underway'); otherwise it is a cooldown a kit gump stated, and no repair can be had until it is over."""
    retry_t: float = 0.0
    working: bool = False

    def holding(self, now: float) -> bool:
        return now < self.retry_t


def _kit_times(gump: dict) -> tuple[float | None, float | None]:
    """(Repair Cooldown, Fray Remaining) seconds of a Repair Kit gump on cooldown: each label's time is the text
    laid out under it (label at (93 | 263, 291), its time at (128 | 299, 313)); None for one it doesn't show."""
    texts, _ = _gump_controls(gump)

    def under(label: str) -> float | None:
        at = next(((x, y) for x, y, txt in texts if txt.strip().lower() == label), None)
        if at is None:
            return None
        near = [(ty - at[1], cooldown_seconds(txt)) for tx, ty, txt in texts
                if 0 < ty - at[1] <= 40 and abs(tx - at[0]) <= 60 and cooldown_seconds(txt) is not None]
        return min(near)[1] if near else None

    return under("repair cooldown"), under("fray remaining")


def _kit_wait(gump: dict) -> tuple[float, bool]:
    """(seconds, working) until a Repair Kit gump that isn't 'Ready for Repairs' will be. On cooldown: the sooner
    of its 'Repair Cooldown' and its 'Fray Remaining', for the server drops what is left of the cooldown when the
    fray ends (the hotbar went from '2m 14s', '1m 29s', '1m 17s', '55s', '47s' and '30s' straight to Ready in
    captures 20261230_181501, _215327 and _233551; know 5740). 'Repairs Underway' states no time: a repair's work
    and the hotbar's next refresh."""
    cooldown, fray = _kit_times(gump)
    waits = [w for w in (cooldown, fray) if w is not None]
    if waits:
        return min(waits), False
    return REPAIR_HOLD_S, True


def plan_ship_repair(
    world: dict,
    me: int,
    *,
    hull_at: float = 85.0,
    sails_at: float = 75.0,
    guns_at: float = 75.0,
    clock: RepairClock | None = None,
    now: float | None = None,
) -> tuple[str, bytes] | None:
    """If the ship needs repair, return `(what, packet)`: `repair_<part>` presses the part's button on an open
    Repair Kit gump (0x4BCB6173) that reads 'Ready for Repairs'; `close_repair_kit` closes one that doesn't (button
    0, as the client's right-click does: the server never refreshes or closes that gump, so left open it would
    stand for the kit's state for the rest of the voyage); `open_repair_kit_<part>` double-clicks a `ship repair
    kit` (0x649E) when the hotbar's repair control reads Ready.

    With `clock` (the runner's, one per voyage) and `now`, no kit is opened while a repair is at work or before
    the wait a closed kit gump stated (_kit_wait): the hotbar reads 'Ready' all through a repair's ~11 s and up
    to one refresh after it, so without them the kit is opened and closed again every call until the repair
    lands. Pass the same `clock` and `now` to emergency_hull_retreat."""
    status = parse_ship_status(world)
    # Decide target subsystem: Hull > Sails > Guns
    want_btn = None
    want_name = None
    if status.hull_pct is not None and status.hull_pct < hull_at:
        want_btn, want_name = REPAIR_BTN_HULL, "hull"
    elif status.sails_pct is not None and status.sails_pct < sails_at:
        want_btn, want_name = REPAIR_BTN_SAILS, "sails"
    elif status.guns_pct is not None and status.guns_pct < guns_at:
        want_btn, want_name = REPAIR_BTN_GUNS, "guns"
    if want_btn is None:
        return None

    timed = clock is not None and now is not None
    g = _open_gump(world, GUMP_REPAIR_KIT)
    if g is not None:
        serial, layout, lines = combat._serial(g["serial"]), g.get("layout") or "", g.get("lines") or ()
        if any(ln.strip().lower() == "ready for repairs" for ln in lines):
            if timed:
                clock.retry_t, clock.working = now + REPAIR_HOLD_S, True
            return f"repair_{want_name}", actions.gump_reply(serial, GUMP_REPAIR_KIT, want_btn, layout, lines)
        if timed:
            wait, clock.working = _kit_wait(g)
            clock.retry_t = now + wait
        return "close_repair_kit", actions.gump_reply(serial, GUMP_REPAIR_KIT, 0, layout, lines)

    if timed and clock.holding(now):
        return None
    if not status.repair_ready:
        return None
    kits = healing.in_pack(world, me, REPAIR_KIT_GRAPHIC)
    if not kits:
        return None
    return f"open_repair_kit_{want_name}", actions.dclick(kits[0][0])


def emergency_hull_retreat(
    world: dict,
    me: int,
    *,
    hull_floor: float = 45.0,
    clock: RepairClock | None = None,
    now: float | None = None,
) -> bool:
    """True when Hull is critically low and cannot be repaired right now -> sprint to nearest dock.

    `clock`, `now`: plan_ship_repair's. While the clock holds the kit back for a cooldown no repair can be had,
    whatever the hotbar reads (it reads 'Ready' until its next refresh after a repair lands); while it holds for a
    repair at work the hit points are on their way, and that is no reason to run for a dock: the hotbar's word
    stands (Ready through the work, the cooldown once it has landed)."""
    status = parse_ship_status(world)
    if status.hull_pct is None or status.hull_pct >= hull_floor:
        return False
    if not healing.in_pack(world, me, REPAIR_KIT_GRAPHIC):
        return True
    if clock is not None and now is not None and clock.holding(now) and not clock.working:
        return True
    return not status.repair_ready
