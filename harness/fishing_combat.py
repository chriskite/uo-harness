"""Sea-monster combat, MVP Pooner sustain/buffs, weapon auto-equip & Ship Repair Kit (docs/FISHING_LOOP.md §3.5).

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
BANDAGE_TIMEOUT_S = 12.0
ACTION_GAP_S = healing.USE_GAP_S     # 0.55 s server action delay
STAT_POTION_RECHECK_S = 120.0        # fallback timer if server buff title is blank
FOOD_RECHECK_S = 600.0
COMBAT_RANGE = 14
HUMAN_BODY_GRAPHICS = frozenset({0x0190, 0x0191, 0x0192, 0x0193, 0x025D, 0x025E})
NPC_CREW_WORDS = (
    "captain", "crew", "pirate", "raider", "norse", "druid", "tradesman",
    "merchant", "explorer", "corsair", "marauder", "reaver", "sailor",
    "boatswain", "quartermaster", "fisherman",
)

_GAUGE_RE = re.compile(r"(\d+)\s*/\s*(\d+)(?:\s*\(([\d.]+)%\))?")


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


def pick_sea_target(
    world: dict,
    me: int,
    *,
    own_ship_serial: int | None = None,
    max_range: int = COMBAT_RANGE,
) -> tuple[int, dict, str] | None:
    """Choose the highest-priority attackable sea monster within `max_range` tiles.
    Returns `(serial, mobile_dict, label)` or None. Never targets players, own crew, or Castaways."""
    s = world.get("self") or {}
    sx, sy = s.get("x"), s.get("y")
    if sx is None or sy is None:
        return None
    own_passengers: set[str] = set()
    if own_ship_serial is not None:
        b = (world.get("boats") or {}).get(f"0x{own_ship_serial:08X}")
        own_passengers.update((b or {}).get("passengers") or ())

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
        lbl = (world.get("labels") or {}).get(k) or m.get("name") or ""
        low = lbl.lower()
        if "castaway" in low or any(w in low for w in NPC_CREW_WORDS):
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
        ok_atk, _ = combat.attackable(world, k)
        if not ok_atk:
            continue
        hp = m.get("hits")
        hp_max = m.get("hits_max")
        hp_pct = (hp / hp_max) if (hp is not None and hp_max) else 1.0
        rank = (_sea_target_priority(lbl), 0 if k in own_passengers else 1, hp_pct, dist)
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
    """True if a fishing weapon (or any weapon) is worn on layer 0x01 or 0x02."""
    mk = f"0x{me:08X}"
    for it in (world.get("items") or {}).values():
        if it.get("container") == mk and it.get("layer") in (combat.LAYER_ONE_HANDED, combat.LAYER_TWO_HANDED):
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
        self.bandaging_until: float = 0.0
        self.last_drink: dict[str, float] = {}

    def observe(self, events: list[dict], now: float):
        for ev in events:
            w = healing.potion_wait(ev)
            if w is not None:
                self.potions.refused(now, w)
            if ev.get("ev") != "speech_heard":
                continue
            txt = (ev.get("text") or "").lower()
            if "holy symbols remaining:" in txt:
                self.holy_light_ready_t = max(self.holy_light_ready_t, now + HOLY_LIGHT_CD_S)
            elif "begin applying the bandages" in txt:
                self.bandaging_until = now + BANDAGE_TIMEOUT_S
            elif any(p in txt for p in (
                "finish applying the bandages",
                "heal what little damage",
                "you apply the bandages",
                "did not survive",
                "not damaged enough",
            )):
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
        if missing_hp > 0 and now >= self.bandaging_until and self._can_retry("bandage", now, 1.5):
            bands = healing.in_pack(world, me, BANDAGE_GRAPHIC)
            if bands:
                self.last_action_t = self.last_drink["bandage"] = now
                self.bandaging_until = now + BANDAGE_TIMEOUT_S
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


def parse_ship_status(world: dict) -> ShipIntegrity:
    """Read Hull / Sails / Guns % and repair readiness from Ship Hotbars 0x492824C5 & 0x69C42589."""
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
    alines = (abil_g or {}).get("lines") or []
    rep_status = next(
        (ln.strip() for ln in alines if ln.strip().lower() == "ready" or re.fullmatch(r"\d+[ms](\s+\d+s)?", ln.strip())),
        None,
    )
    return ShipIntegrity(
        hull_pct=_parse_pct(slines, "Hull"),
        sails_pct=_parse_pct(slines, "Sails"),
        guns_pct=_parse_pct(slines, "Guns"),
        repair_ready=(rep_status is not None and rep_status.lower() == "ready"),
        repair_status=rep_status,
    )


def find_ready_ship_ability(world: dict, keyword: str = "mariner's fortune") -> tuple[dict, int] | None:
    """If Ship Abilities Hotbar (`0x69C42589`) shows ability `keyword` as `Ready`, return `(gump, button_id)`."""
    g = None
    for cand in reversed(world.get("gumps") or ()):
        if cand.get("open") and fishing_spot.gump_id_int(cand) == GUMP_SHIP_ABILITIES:
            g = cand
            break
    if g is None:
        return None
    layout = g.get("layout") or ""
    lines = list(g.get("lines") or ())
    buttons: list[tuple[int, int]] = []
    texts: list[tuple[int, str]] = []
    for tok in re.findall(r"\{\s*([^}]+?)\s*\}", layout):
        parts = tok.split()
        if not parts:
            continue
        cmd = parts[0].lower()
        try:
            if cmd == "button" and len(parts) >= 8:
                buttons.append((int(parts[2]), int(parts[7])))
            elif cmd == "text" and len(parts) >= 5:
                idx = int(parts[4])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), lines[idx]))
        except ValueError:
            continue
    kw = keyword.lower()
    for ty, txt in texts:
        if kw not in txt.lower():
            continue
        if not any(0 <= (sy - ty) <= 35 and "ready" in stxt.lower() for sy, stxt in texts):
            continue
        near_btn = min(((abs(by - ty), bid) for by, bid in buttons if abs(by - ty) <= 24), default=None)
        if near_btn is not None:
            return g, near_btn[1]
    return None


def plan_ship_repair(
    world: dict,
    me: int,
    *,
    hull_at: float = 85.0,
    sails_at: float = 75.0,
    guns_at: float = 75.0,
) -> tuple[str, bytes] | None:
    """If the ship needs repair and is ready, return `(what, packet)` to either click the
    open Repair Kit gump (0x4BCB6173) or open a `ship repair kit` (0x649E) / hotbar button 13."""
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

    # If Repair Kit gump 0x4BCB6173 is already open and ready -> press repair button!
    for g in reversed(world.get("gumps") or ()):
        if g.get("open") and fishing_spot.gump_id_int(g) == GUMP_REPAIR_KIT:
            joined = " ".join(g.get("lines") or []).lower()
            if "ready for repairs" in joined:
                pkt = actions.gump_reply(
                    combat._serial(g["serial"]), GUMP_REPAIR_KIT, want_btn,
                    g.get("layout") or "", g.get("lines") or (),
                )
                return f"repair_{want_name}", pkt
            return None  # on combat/repair cooldown

    if not status.repair_ready:
        return None
    kits = healing.in_pack(world, me, REPAIR_KIT_GRAPHIC)
    if not kits:
        return None
    return f"open_repair_kit_{want_name}", actions.dclick(kits[0][0])


def emergency_hull_retreat(world: dict, me: int, *, hull_floor: float = 45.0) -> bool:
    """True when Hull is critically low and cannot be repaired right now -> sprint to nearest dock."""
    status = parse_ship_status(world)
    if status.hull_pct is None or status.hull_pct >= hull_floor:
        return False
    has_kit = bool(healing.in_pack(world, me, REPAIR_KIT_GRAPHIC))
    return (not status.repair_ready) or (not has_kit)
