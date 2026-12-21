"""Load a simulator scenario (harness/data/sim/<name>.json) and build the World's creature specs
from the wiki stats (<name>_kb.json) and the capture's observations (<name>_observed.json)
(docs/SIM.md "Scenario").

Per creature type, in this order of evidence:
- hits, difficulty, gold value, AI, speed category, spell damage: the wiki (knowledge ids in _kb);
- melee damage per hit: the capture's attributed hits (`swing.damage_per_swing`, else
  `damage_to_pets`) when n >= MIN_N, as (p10, p90, median); else the wiki melee x `kb_melee_to_pet`;
  that is what a pet takes. On the player: `melee_player`, the wiki melee x `player_melee_k`, before his
  armor (World._melee_on; docs/SIM.md "Player armor");
- swing period: the capture's median when n >= MIN_N and >= MIN_SWING_S (shorter periods there are
  poison/bleed ticks, the calibration notes), else `defaults.swing_s`;
- chase step: the wiki speed category -> `defaults.speed_step_s`;
- spells (AI mage/meleemage, or ranged): the wiki spell damage x `ranged_kb_factor` every
  `ranged_every_s` within `ranged_range` [INFERENCE: none attributable on the trip]; each cast stands
  `cast_s` (its 0x6E animation `cast_action` first), flies `flight_s` (the 0xC0 `effect`, or none) and is
  lost when the target is out of range or sight at its release: `ranged_observed.<type>` from
  sim/cast_scan.py, else `defaults.ranged_cast_s` / `ranged_flight_s` / `ranged_cast_action` / `ranged_effect`;
- gold: the wiki gold value x 0.9-1.15 (the trip's lifted medians sat within that);
- specials: the scenario's `specials` table;
- `melee_observed` / `ranged_observed`: the scenario's own measured overrides (each with its note),
  over all of the above; `aggro_observed.<type>.range`: the type's measured aggro range (else
  `defaults.aggro_range`);
- armor and magic resist: the wiki's (what the pets' hits meet, sim/pets.py); `ref` in a `melee_observed` entry
  (`melee_ref`), a `ranged_observed` one or a special: the pet its numbers were measured on (else
  `defaults.pet_ref`); `reach` in a `melee_observed` entry: its swings land that many tiles off (`melee_reach`, else 1).

`player_armor(sc)` resolves the player's AR, aspect and tier from `player.armor`; `load` puts the character's Mastery
Chain in (sim/chain.apply) and builds Logan's pets last (sim/pets.select: the scenario's `tamer` block). The barding
numbers come from the effective barding skill (`bard_eff`: skill + instrument quality + the chain's Effective Barding;
docs/SIM.md "Barding from the effective skill"): `bard_chance`, `bard_secs`, `song_share`. `select_level` hunts another of the
dungeon's levels (the runner block's `levels`, run.py --level).

The weekly status: a scenario's data (its `_observed.json` and its override blocks) is a normal week's, whatever week
its captures were (sim/calibrate.py divides each capture's numbers by its week's factors, `calibration.weeks`).
`load(name, week=...)` multiplies them back for the week's Challenger or Sanctuary dungeon (WEEKS): melee, spells,
measured shots, specials, hits and gold.
"""
from __future__ import annotations

import json
import math
import os

from sim import armor, chain, pets

HERE = os.path.dirname(os.path.abspath(__file__))
DATA = os.path.join(os.path.dirname(HERE), "data", "sim")
MIN_N = 3
MIN_SWING_S = 1.5
STILL_STEP_S = 1e9            # the step of a type in `still_observed`: never
# The dungeon's weekly status (run.py --week; docs/NOTES.md "Nightly sim review"): each Friday night reset one core
# dungeon becomes the Challenger dungeon (knowledge #12657, #16459: creatures upscaled like a Paragon, gold
# recalculated) and one the Sanctuary dungeon; entering either prints "You are entering a challenger dungeon." /
# "You are entering a sanctuary dungeon." over the player. Each factor is the week's number over a normal week's:
# scenario data is a normal week's (calibrate divides each capture's measured numbers by its week's factors) and
# load(week=) multiplies it back. The factors are the measured ones: Cavernam's Challenger week (docs/NOTES.md
# "Upscaled creatures": hits, gold, melee) and the Ossuary's Sanctuary week (0.65 x the wiki gold, docs/NOTES.md "The
# Ossuary was the week's Sanctuary dungeon") [INFERENCE: the same in every dungeon]. `spell_x`: spell damage (a mage's
# `ranged` from the wiki's `spell_damage`, a measured `ranged_observed` cast, a shock), from Mount Petram's witch harpies
# 2026-12-14 (sim/harpy_scan.py: the pets' median 16 in a normal week, 21-24 in the Challenger one; Logan 23-26 against
# 29.5-32; docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)") [INFERENCE: every caster's]; a measured
# shot of an `ai` "ranged" type takes `melee_x`. `special_x`: a special's damage numbers (SPECIAL_DAMAGE), Mount
# Petram's measured Challenger/normal ratios: the amber elemental's shards 1.5 (sim/fight2133.py), the broodguard's 1.5
# and the 12-14 special at ~1.5 (petram.json specials notes) [INFERENCE: every special's]
WEEKS = {"normal": {}, "challenger": {"hits_x": 1.5, "gold_x": 1.6, "melee_x": 1.7, "spell_x": 1.3, "special_x": 1.5},
         "sanctuary": {"gold_x": 0.65}}
# a special's keys holding damage numbers (at any depth: `bleed.tick_pet`, `moves[].barrels.damage_player`): the week's
# `special_x` scales them; every other key (count, ticks, radius, every_s, a summon pool's weights) stays
SPECIAL_DAMAGE = frozenset(("damage", "damage_pet", "damage_player", "damage_provoked", "pet_damage", "tick", "tick_pet",
                            "tick_player", "strike_pet", "strike_player", "collide_pet", "collide_player",
                            "first_player"))


def _scale_damage(v, x: float):
    if isinstance(v, bool):
        return v
    if isinstance(v, (int, float)):
        return v * x
    if isinstance(v, list):
        return [_scale_damage(e, x) for e in v]
    if isinstance(v, dict):
        return {k: _scale_damage(e, x) for k, e in v.items()}
    return v


def _scale_nested(v, x: float):
    if isinstance(v, dict):
        return {k: _scale_damage(e, x) if k in SPECIAL_DAMAGE else _scale_nested(e, x) for k, e in v.items()}
    if isinstance(v, list):
        return [_scale_nested(e, x) for e in v]
    return v


def scale_special(sp: dict, x: float) -> dict:
    """Special `sp` with every number under a SPECIAL_DAMAGE key (at any depth) times `x`; `sp` itself at x 1."""
    return sp if x == 1.0 else _scale_nested(sp, x)


def _stat(d: dict | None):
    if not d or (d.get("n") or 0) < MIN_N or d.get("p10") is None:
        return None
    return [d["p10"], d["p90"], d["median"]]


def creature_spec(key: str, kb: dict, obs: dict | None, sc: dict) -> dict:
    df = sc["defaults"]
    obs = obs or {}
    sw = obs.get("swing") or {}
    up = WEEKS[sc.get("week", "normal")]        # load(week=): the week's factors over the data's normal week
    melee = _stat(sw.get("damage_per_swing")) or _stat(obs.get("damage_to_pets"))
    src = {"melee": "capture" if melee else "wiki x kb_melee_to_pet"}
    if melee is None and kb.get("melee_damage"):
        lo, hi = kb["melee_damage"]
        f = df["kb_melee_to_pet"]
        melee = [lo * f, hi * f, (lo + hi) / 2 * f]
    period = (sw.get("period_s") or {})
    swing = period["median"] if (period.get("n") or 0) >= MIN_N and period["median"] >= MIN_SWING_S else df["swing_s"]
    src["swing_s"] = "capture" if swing != df["swing_s"] else "default"
    mo = sc.get("melee_observed", {}).get(key)
    if mo is not None:
        melee, swing = mo.get("melee", melee), mo.get("swing_s", swing)
        if "melee" in mo:
            src["melee"] = "melee_observed"
    if melee is not None and up.get("melee_x", 1.0) != 1.0:
        melee = [v * up["melee_x"] for v in melee]
    ai = kb.get("ai") or "melee"
    ranged = None
    if ai in ("mage", "meleemage") and kb.get("spell_damage"):
        lo, hi = kb["spell_damage"]
        f = df["ranged_kb_factor"] * up.get("spell_x", 1.0)
        ranged = {"range": df["ranged_range"], "damage": [lo * f, hi * f], "every_s": df["ranged_every_s"], "keep": 1}
    elif ai == "ranged" and melee:
        ranged = {"range": df["ranged_range"] - 2, "damage": melee[:2], "every_s": swing, "keep": 4}
    if (seen := sc.get("ranged_observed", {}).get(key)) is not None and seen.get("none"):
        ranged = None     # no shot of its own live: its numbers are a special's (the burning ash tree's volley)
    elif seen is not None:
        # a measured shot: a ranged type's arrows follow its melee, a caster's spells the spell damage
        sx = up.get("melee_x" if ai == "ranged" else "spell_x", 1.0)
        seen = {k: v for k, v in seen.items() if k not in ("note", "cast_note")}
        if sx != 1.0:
            seen.update({k: [v * sx for v in seen[k]] for k in ("damage", "damage_player") if seen.get(k) is not None})
        # a type the wiki gives no spells (the Winterlands' tundra shaman, wintergrip, black ice): the engine's cadence
        ranged = {**(ranged or {"range": df["ranged_range"], "keep": 1, "every_s": df["ranged_every_s"]}), **seen}
    if ranged is not None and ranged.get("shock") and up.get("spell_x", 1.0) != 1.0:
        # the volt wisp's shock (DamageMax x 1.0, knowledge #14486) follows the week's spell damage: its numbers are a
        # normal week's, the Challenger week's measured over spell_x (docs/NOTES.md "Mount Petram: the volt wisp's
        # burst and the day's shots on Logan (2026-12-14)")
        ranged["shock"] = {**ranged["shock"], **{k: [v * up["spell_x"] for v in ranged["shock"][k]]
                                                 for k in ("damage", "damage_player")}}
    if ranged is not None:
        ranged.setdefault("cast_s", df["ranged_cast_s"])
        ranged.setdefault("flight_s", df["ranged_flight_s"])
        ranged.setdefault("cast_action", df["ranged_cast_action"])
        ranged.setdefault("effect", df["ranged_effect"])
    gold = (kb.get("gold_value") or 0) * up.get("gold_x", 1.0)
    gold_seen = (sc.get("gold_observed", {}).get(key) or {}).get("gold")   # measured live over the kb's (wiki's) value
    if gold_seen is not None and up.get("gold_x", 1.0) != 1.0:
        gold_seen = [round(v * up["gold_x"]) for v in gold_seen] if isinstance(gold_seen, list) \
            else round(gold_seen * up["gold_x"])
    noto = 3
    graphics = (obs.get("graphics") or [kb.get("graphic")])
    return {"key": key, "name": kb.get("name") or f"a {key}", "body": graphics[0] if graphics and graphics[0] else 400,
            "notoriety": noto, "hits": round((kb.get("hits") or 1000) * up.get("hits_x", 1.0)), "difficulty": kb.get("difficulty"),
            "melee": melee if ai != "mage" else None, "swing_s": swing, "hit_chance": df["hit_chance"],
            "armor": kb.get("armor") or 0, "magic_resist": kb.get("magic_resist") or 0,
            # the wiki's "Poison Resist" ("75%"): its chance to resist each tick of a pet's poison (World._effects)
            "poison_resist": float(str(kb.get("poison_resist") or "0").rstrip("%")) / 100.0,
            "melee_ref": (mo or {}).get("ref"), "melee_reach": (mo or {}).get("reach", 1),
            # `area_r`: each swing lands on every other one of ours within area_r of it too, Logan's numbers its
            # `area_player` (measured on him, his armor in them) [the chaos knight's]
            "melee_area_r": (mo or {}).get("area_r"),
            "melee_area_player": [v * up.get("melee_x", 1.0) for v in mo["area_player"]]
            if (mo or {}).get("area_player") else None,
            "melee_player": [kb["melee_damage"][0] * df["player_melee_k"] * up.get("melee_x", 1.0),
                             kb["melee_damage"][1] * df["player_melee_k"] * up.get("melee_x", 1.0)]
            if ai != "mage" and kb.get("melee_damage") else None,
            # one the captures never saw step (`still_observed`: the burning ash tree) stays on its tile
            "step_s": STILL_STEP_S if key in (sc.get("still_observed") or {}) else
            df["speed_step_s"].get(kb.get("speed") or "Medium", df["speed_step_s"]["Medium"]),
            "aggro_range": (sc.get("aggro_observed", {}).get(key) or {}).get("range", df["aggro_range"]),
            "ranged": ranged, "gold": gold_seen if gold_seen is not None else [round(gold * 0.9), round(gold * 1.15)],
            "specials": [scale_special(s, up.get("special_x", 1.0)) for s in sc.get("specials", {}).get(key, [])],
            "source": src,
            # kb `flags` (the 0x77 flags it shows live: 0x08 the yellow bar, blessed: no hit lands; 0x01 frozen: never
            # steps) and `passive` (a type seen never to act: it never takes a target)
            "flags": kb.get("flags") or 0, "passive": bool(kb.get("passive")),
            "size_per_player": next((s["per_player"] for s in sc.get("specials", {}).get(key, []) if s["kind"] == "size"),
                                    None)}


def _read(name: str, data_dir: str) -> dict:
    with open(os.path.join(data_dir, f"{name}.json"), encoding="utf-8") as f:
        sc = json.load(f)
    inh = sc.get("inherit")
    if inh:
        # the character's blocks another scenario holds (Logan's pets, pack, bard, vet, potions, engine defaults):
        # a key the scenario lacks is the base's; a dict both have is the base's updated by the scenario's
        base = _read(inh["from"], data_dir)
        for k in inh["keys"]:
            if k not in base:
                raise ValueError(f"scenario {name}: inherit key {k!r} not in {inh['from']}")
            if k not in sc:
                sc[k] = base[k]
            elif isinstance(sc[k], dict) and isinstance(base[k], dict):
                sc[k] = {**base[k], **sc[k]}
    return sc


def load(name: str = "mausoleum", data_dir: str = DATA, week: str = "normal") -> dict:
    """Scenario `name` with its creature specs, Logan's chain and pets. `week`: the dungeon's weekly status (a key of
    WEEKS); the scenario's numbers are a normal week's, scaled by the week's factors. ValueError for another week."""
    if week not in WEEKS:
        raise ValueError(f"no week {week!r} (one of: {', '.join(WEEKS)})")
    sc = _read(name, data_dir)
    sc["week"] = week
    with open(os.path.join(data_dir, sc["evidence"]["kb"]), encoding="utf-8") as f:
        kb = json.load(f)
    obs_path = os.path.join(data_dir, sc["evidence"]["observed"])
    obs = {}
    if os.path.exists(obs_path):
        with open(obs_path, encoding="utf-8") as f:
            obs = json.load(f)
    loot_path = os.path.join(data_dir, f"{name}_loot.json")
    if os.path.exists(loot_path):
        # the corpses' loot items from the runner's live kills (sim/value_scan.py --loot-table; World._loot)
        with open(loot_path, encoding="utf-8") as f:
            sc["loot"] = json.load(f)
    check_event(sc)
    keys = spawn_types(sc)
    missing = [k for k in keys if k not in kb["creatures"]]
    if missing:
        raise ValueError(f"scenario {name}: no wiki stats for {missing}")
    sc["creatures"] = {k: creature_spec(k, kb["creatures"][k], (obs.get("creatures") or {}).get(k), sc) for k in keys}
    for sp in sc["spawns"]:
        sp.setdefault("respawn_s", sc["defaults"]["respawn_s"])
    play(sc, sc["bard"]["instrument"])
    sc["bard"]["d"] = bard_difficulty(sc["bard"], data_dir)
    if "tamer" in sc:
        chain.apply(sc)                  # the character's own chain; run.py re-applies for --links
        pets.select(sc)                  # Logan's pets (sim/pets.py); run.py re-selects for --team / --bestiary
    return sc


# a scenario `event` (the Winterlands holiday event, World "Winterlands"; docs/SIM.md "Winterlands"): its kind and the
# keys the world reads (each block's own keys: World._wl_*)
EVENT_KINDS = ("winterlands",)
EVENT_KEYS = {"offsets": (), "box": (), "arrival": (), "session_s": (), "ejected_to": (),
              "conductor": ("name", "serial", "at", "gump_id", "enter_button", "instance_button", "menu_layout",
                            "menu_lines", "pick_layout", "pick_lines"),
              "ticket": ("graphic", "name", "pack"), "lines": ("start", "left", "left_at_s", "end"),
              "score": ("default", "start")}
EVENT_GIFT_KEYS = ("per_min", "near_r", "lifetime_s", "graphics", "outcomes")


def check_event(sc: dict) -> None:
    """ValueError when the scenario's `event` lacks a key the world reads or names an unknown kind; none: nothing."""
    ev = sc.get("event")
    if ev is None:
        return
    if ev.get("kind") not in EVENT_KINDS:
        raise ValueError(f"scenario {sc['name']}: event kind {ev.get('kind')!r} (one of: {', '.join(EVENT_KINDS)})")
    missing = [k for k in EVENT_KEYS if k not in ev] + [f"{b}.{k}" for b, ks in EVENT_KEYS.items() if b in ev
                                                       for k in ks if k not in ev[b]]
    if "gifts" in ev:
        missing += [f"gifts.{k}" for k in EVENT_GIFT_KEYS if k not in ev["gifts"]]
    missing += [f"offsets.{k}" for k in ev.get("conductor", {}).get("instance_button", {})
                if k not in ev.get("offsets", {})]
    if missing:
        raise ValueError(f"scenario {sc['name']}: event lacks {', '.join(missing)}")


def spawn_types(sc: dict) -> list[str]:
    """The creature types scenario `sc` (raw or loaded) puts in its world: the spawns' and the ones a special brings in
    (a nest crab's broodling, a boss's waves, a time rift's: `rift.keys`, a rider's mount: a `dismount`'s `spawn`),
    sorted."""
    sps = [sp for sps in (sc.get("specials") or {}).values() if isinstance(sps, list) for sp in sps]
    return sorted({s["key"] for s in sc.get("spawns") or []} | {sp["key"] for sp in sps if sp.get("key")}
                  | {sp["spawn"] for sp in sps if sp.get("spawn")}
                  | set((sc.get("rift") or {}).get("keys", []))
                  | {k for sp in sps for mv in sp.get("moves", []) for k in (mv.get("summon") or {}).get("pool", {})})


def play(sc: dict, name: str) -> None:
    """Logan plays an instrument of quality `name` (a key of `bard.instrument_bonus`): its bonus is part of his effective
    barding skill (bard_eff). load does it for the scenario's `bard.instrument`, run.py --instrument for another.
    ValueError for a quality not there."""
    have = sc["bard"]["instrument_bonus"]
    if name not in have:
        raise ValueError(f"no instrument quality {name!r} (one of: {', '.join(have)})")
    sc["bard"]["instrument"] = name


LEVEL_RUNNER_KEYS = ("enter_via", "fight_via", "leave_gates", "leave_via", "crawl_avoid", "crawl_box")


def levels(sc: dict) -> list[dict]:
    """The dungeon's levels a run can hunt (the runner block's `levels`): each {name, note, default?, area?, start?,
    enter_via?, fight_via?, leave_gates?, leave_via?, crawl_avoid?, crawl_box?, timeout?, others?, reds?}."""
    return (sc.get("runner") or {}).get("levels") or []


def select_level(sc: dict, name: str | None) -> None:
    """Hunt the level `name` (run.py --level): its `area` (the per-hour numbers' box), its arrival `start` (where
    --at-hunt starts), the ways in and out it names (`enter_via`, `fight_via`, `leave_gates`, `leave_via`: run.py's
    runner defaults) and its `crawl_avoid` and `crawl_box` boxes instead of the scenario's, a key it
    lacks staying the scenario's; its `timeout` (the runner's --timeout in seconds instead of run.py's --minutes; 0:
    none, as the live runs there); its `others` keys over the
    scenario's `others` block (the level's own crowd: Shadowspire's level 2), its `reds` keys over the scenario's `reds`
    (the reds' fight level, walk-in levels and landing there: the Ossuary's level 2); and its own live `trip` (run.py --compare),
    none if it has none: the scenario's trip is the default level's. None: as it is. ValueError for a level the scenario
    hasn't."""
    if not name:
        return
    lv = next((v for v in levels(sc) if v["name"] == name), None)
    if lv is None:
        have = ", ".join(v["name"] for v in levels(sc)) or "none"
        raise ValueError(f"scenario {sc['name']} has no level {name!r} (levels: {have})")
    if "area" in lv:
        sc["area"] = list(lv["area"])
    if "start" in lv:
        sc["player"]["start"] = list(lv["start"])
    for k in LEVEL_RUNNER_KEYS:
        if k in lv:
            sc["runner"][k] = [list(p) for p in lv[k]]
    if "timeout" in lv:
        sc["runner"]["timeout"] = lv["timeout"]
    if "others" in lv and "others" in sc:
        sc["others"] = {**sc["others"], **lv["others"]}
    if "reds" in lv and "reds" in sc:
        sc["reds"] = {**sc["reds"], **lv["reds"]}
    if not lv.get("default"):
        sc["trip"] = dict(lv.get("trip") or {})


def bard_difficulty(b: dict, data_dir: str = DATA) -> dict:
    """{skill: {type: d}, "median": {skill: d}} for World._bard: the live fit (`b["difficulty"]`, sim/bard_scan.py, the
    runner's hunt logs), then the scenario's own fit of the user's hand play (`b["capture_d"]` {skill: {type: d}}), then
    the Guide's chances for the types neither has (`b["guide"]` {type: [chance, E]}: d = E - 100 x chance)."""
    with open(os.path.join(data_dir, b["difficulty"]), encoding="utf-8") as f:
        fit = json.load(f)["kinds"]
    out = {"median": {k: v["median_d"] for k, v in fit.items()}}
    for kind, v in fit.items():
        d = {ty: e["d"] for ty, e in v["types"].items()}
        for ty, cd in ((b.get("capture_d") or {}).get(kind) or {}).items():
            d.setdefault(ty, cd)
        for ty, (p, e) in (b.get("guide") or {}).items():
            d.setdefault(ty, e - 100.0 * p)
        out[kind] = d
    return out


def player_armor(sc: dict) -> dict:
    """The player's armor from `player.armor` (docs/SIM.md "Player armor"): {ar, aspect, tier}. `ar`: the block's
    own `ar` when set (run.py --armor), else the suit's (armor.suit_ar); aspect and tier: the suit's (the Command
    tier sets the pets' follower damage and resistance, sim/pets.build_pet; run.py --aspect-tier)."""
    a = sc["player"]["armor"]
    suit = a["suit"]
    aspect, tier = suit.get("aspect"), suit.get("aspect_tier")
    ar = a["ar"] if a.get("ar") is not None else armor.suit_ar(suit)
    return {"ar": ar, "aspect": aspect, "tier": tier}


def bard_eff(sc: dict) -> float:
    """Logan's effective barding skill: his skill (tamer barding) + the instrument's quality + the Mastery Chain's
    Effective Barding links (docs/SIM.md "Barding from the effective skill")."""
    b = sc["bard"]
    return b["skill"] + b["instrument_bonus"][b["instrument"]] + sc["chain"]["totals"]["effective_barding"]


def bard_chance(sc: dict, kind: str, key: str, e: float, partner: str | None = None) -> float:
    """A bard skill's chance at a creature of type `key` with effective skill `e` (bard_eff + any barded bonus):
    max((e - d) / 100, min_chance_factor x e / 100), at most 1 (knowledge #8530/#5239); d from bard_difficulty, else
    the skill's median. A Provocation of `key` onto `partner` with `bard.provoke_d`: d is the mean of the two creatures'
    Discordance d plus its `offset` (bard.provoke_d note: the live answers fit that, not a per-type provoke d)."""
    b = sc["bard"]
    pd = b.get("provoke_d")
    if kind == "provoke" and pd:
        ds = [b["d"]["discord"].get(k, b["d"]["median"]["discord"]) for k in (key, partner or key)]
        d = sum(ds) / len(ds) + pd["offset"]
    else:
        d = b["d"][kind].get(key, b["d"]["median"][kind])
    return min(1.0, max((e - d) / 100.0, b["min_chance_factor"] * e / 100.0))


def bard_secs(sc: dict, kind: str, e: float) -> int:
    """A success's seconds at effective skill `e`: ceil(seconds_per_100 x e / 100 x (1 + the chain's Barding Effect
    Durations)); live 2,957 of 2,979 answers (bard.seconds_note)."""
    base = sc["bard"]["seconds_per_100"][kind]
    return math.ceil(base * e / 100.0 * (1 + sc["chain"]["totals"]["barding_durations"]) - 1e-9)


def song_share(sc: dict) -> float:
    """A barding song's bonus share: song_per_100 x bard_eff / 100 (live 15.0-18.4 %, bard.song_note)."""
    return sc["bard"]["song_per_100"] * bard_eff(sc) / 100.0
