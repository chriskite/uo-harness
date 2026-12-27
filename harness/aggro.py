"""Aggro management for the pets runner (`loop_hunt.py --pets`; docs/HUNT_LOOP.md "Aggro").

User 2026-10-13: "positioning and managing aggro is the number one most important thing in dungeon
PvM in Outlands ... not pull too many mobs at once, not let super dangerous mobs like a vampire
consort aggro on us while we're alone, break line of sight strategically". His answers to the
follow-up questions decide the rules here:

- **A weighted pull budget** ("weighted by danger"): a monster's weight grows with its wiki
  difficulty, (difficulty - 50) / 40 clamped to 0.25-3 (a vampire bat 0.43, a shadow minion 0.53, a
  shade wolf 0.92, a nightstalker 1.8, a shadowguard 2.05, the countess 2.4). While the pets fight
  monsters worth E, an advance that would wake more (W: idle monsters that would see us within
  AGGRO_R + WAKE_MARGIN) stops when E + W > --pull-budget. With nothing fighting, a pack is pulled
  whole: it has to be fought some time, and alone it is (Logan at the nightstalker room's edge,
  20261013_204518: three wolves and the stalker came in stages; the knight only 1.5 min later).
- **Never aggro a vampiric consort** (--never-aggro; user: only the consort; the elder vampire and
  the elder vampire countess since 2026-10-15): its sight within AGGRO_R + NEVER_MARGIN is a no-go
  area for the patrol and the routes (crawl.Crawl.observe), and it is never pulled. One that comes
  for us anyway is fought like any other monster on us; until 2026-10-24 it was run from until it
  gave up ("I run until the consort leashes and I'm in an area that I can manage"; user 2026-10-24:
  remove the running; docs/HUNT_LOOP.md "Aggro").
- **Line of sight while fighting** ("situational": between two rooms with the pets fighting in
  room A, stay out of sight of room B; "if it's easy to stand out of LoS of a caster like the
  banshee while still being able to heal our pets, all else being equal it's better"): a care action
  picks a tile within two steps that keeps the pets within vet range and scores fewer idle monsters
  that would see us (weighted) and fewer casters in war mode with sight of us (`stand_score`).

Line of sight is los.Sight (ServUO Map.LineOfSight, checked on the first trip's 61 target answers),
z from the map surface (the world model's own mobile z is often stale). AGGRO_R is the simulator's
10 [INFERENCE: the trip's war-mode switches came 1-13 tiles from us, median 7].
"""
from __future__ import annotations

import glob
import json
import os
import re
import time

import combat
import los
from agent_link import cheb, serial_of

# The aggro range, per creature type, as the captures measured it (each harness/data/sim scenario's `aggro_observed`,
# docs/SIM.md "Monster mechanics audit"): 210 of 211 war-mode flips came with the nearest of us 1-10 tiles off, and
# 102 idle monsters had one of us in our line of sight at 11-13 tiles for over 5 s without waking (none within
# 10). The shadow minion and the calamity had 13 until 2026-10-29: in their 161 wakes one of us was within 10 before
# every flip (docs/NOTES.md "Shooters' and casters' first target"). The user first put it at "12 or 13", then
# (2026-10-15, a shadowguard at 14 and a reanimated knight idle at 7-13 tiles): "aggro range smaller than 14 tiles".
AGGRO_R = 10                  # a type the captures don't list
AGGRO_MAX = 13                # --never-aggro sight is kept beyond this (the farthest range once measured; kept as a margin)
SCENARIO_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sim")
_RANGES = None
_REACH = None
_SHOT = None
_BLIND = None
_HOLDS = None
_STILL = None
_WAKE_FLOOR = None


def scenarios() -> list[dict]:
    """Every simulator scenario (harness/data/sim/<name>.json, not its _kb / _observed / _loot files): the dungeons
    known."""
    out = []
    for path in sorted(glob.glob(os.path.join(SCENARIO_DIR, "*.json"))):
        if path.endswith(("_kb.json", "_observed.json", "_loot.json")):
            continue
        try:
            with open(path, encoding="utf-8") as f:
                out.append(json.load(f))
        except (OSError, ValueError):
            continue
    return out


def aggro_range(kind: str) -> int:
    """Tiles within which an idle monster of `kind` wakes to one of us it sees (`aggro_observed`), else AGGRO_R."""
    global _RANGES
    if _RANGES is None:
        _RANGES = {k: int(v["range"]) for sc in scenarios() for k, v in (sc.get("aggro_observed") or {}).items()
                   if isinstance(v, dict) and v.get("range")}
    return _RANGES.get(kind, AGGRO_R)


def melee_reach(kind: str) -> int:
    """Tiles from which a monster of `kind` lands its swings (`melee_observed.<type>.reach`: the giant pincer crab's 2,
    docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-30 18:29"), else 1."""
    global _REACH
    if _REACH is None:
        _REACH = {k: int(v["reach"]) for sc in scenarios() for k, v in (sc.get("melee_observed") or {}).items()
                  if isinstance(v, dict) and v.get("reach")}
    return _REACH.get(kind, 1)


def shot_reach(kind: str, default: int) -> int:
    """Tiles from which a caster or ranged monster of `kind` lands its spells or shots: `default` (tamer.CASTER_R,
    RANGED_R), or its measured `ranged_observed.<type>.range` where that is farther. Live 2026-12-14 14:55:29-43
    (hunt-20261214-145316-4913) four cover walks "out of its shot" ended 13 off a witch harpy (CASTER_R 12), its spells
    on Logan there 35, 33, 31; its bolts left for one of us 14 off 8 times (docs/NOTES.md "Mount Petram: the witch
    harpy's burst (2026-12-14)"). Never nearer than `default`: a measured 10 or 11 (the corpse purger's, the drowned
    mariner's) is what one capture saw, not a promise. Since the evening of 2026-12-14 also its `all_r` where that is
    farther: the reach of a spell that goes at every one of us at once whoever it is cast at (Mount Petram's witch
    harpies hit Logan 7 times at 15-16 tiles 18:43:57-18:44:45 with the runner 'keeping out of the reach' 14; the volt
    wisp at 16-17 three times: docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan
    (2026-12-14)"). Since 2026-12-15 also the `radius` of a `specials` burst round itself on each of us in its sight
    (`sight`): the same spell at all of us at once, as an area hit's reach no fight stands out of (the burning ash
    tree's volley, 15: live 2026-12-15 21:33:45-57, hunt-20261215-204214-a552, Logan stood 12-14 off one, its CASTER_R
    12 believed, 100 -> 11; docs/NOTES.md "Inferno: the boiler's cast and the burning ash tree's volley (2026-12-15)")."""
    global _SHOT
    if _SHOT is None:
        _SHOT = {}
        for sc in scenarios():
            for k, v in (sc.get("ranged_observed") or {}).items():
                if isinstance(v, dict) and (r := max(v.get("range") or 0, v.get("all_r") or 0)):
                    _SHOT[k] = max(int(r), _SHOT.get(k, 0))
            for k, sps in (sc.get("specials") or {}).items():
                for sp in sps if isinstance(sps, list) else ():
                    if isinstance(sp, dict) and sp.get("kind") == "burst" and sp.get("sight") \
                            and sp.get("center") != "target" and sp.get("radius"):
                        _SHOT[k] = max(int(sp["radius"]), _SHOT.get(k, 0))
    return max(default, _SHOT.get(kind, 0))


_ROOT = None


def shot_holds(kind: str) -> bool:
    """Whether a shot of `kind` holds us where we stand (`ranged_observed.<type>.shock.hold_s`: the volt wisp's shock,
    "You have been shocked and cannot move!" for 3.1 s, then its next spell 3.4 s after the first; live 2026-12-14
    18:48:00.97-05.0 it held Logan by the pets 11 off it through two shocks and two spells, 100 -> 2, the leave "held in
    place": docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan (2026-12-14)"). A walk
    into such a shot can't walk out of it again before the next."""
    global _HOLDS
    if _HOLDS is None:
        _HOLDS = {k for sc in scenarios() for k, v in (sc.get("ranged_observed") or {}).items()
                  if isinstance(v, dict) and ((v.get("shock") or {}).get("hold_s") or 0) > 0}
    return kind in _HOLDS


def root_reach(kind: str) -> int:
    """Tiles from which `kind` roots one of us at random (a `specials` burst with a `root` and a `reach` of 3 or more):
    the arctic arachnid's web, 10 (winterlands.json). 0 for none. Live 2026-12-23 01:03:43.9-56.5
    (hunt-20261222-233635-3153, Winterlands): '*spins web*' from ~10 off, "You are entangled in an icy web." 1.2 s later,
    the arachnid walked up while no pet was on it and its bites (50-60 a swing, kb) took Logan 87 -> 0 in 7 s where he
    stood held."""
    global _ROOT
    if _ROOT is None:
        _ROOT = {}
        for sc in scenarios():
            for k, sps in (sc.get("specials") or {}).items():
                for sp in sps if isinstance(sps, list) else ():
                    if isinstance(sp, dict) and sp.get("root") and (sp.get("reach") or 0) >= 3:
                        _ROOT[k] = max(int(sp["reach"]), _ROOT.get(k, 0))
    return _ROOT.get(kind, 0)


def still_area(kind: str) -> bool:
    """Whether `kind` never moves (a scenario's `still_observed`) and hits each of us in its sight at once (a `specials`
    burst round itself with `sight`, shot_reach's): out of its sight is out of its reach wherever the pets are, and it
    never comes after us. The burning ash tree: no step by any of 17 in the captures; its volley put no number on one of
    us out of its sight (0 of 9; docs/NOTES.md "Inferno: the boiler's cast and the burning ash tree's volley
    (2026-12-15)")."""
    global _STILL
    if _STILL is None:
        _STILL = {k for sc in scenarios() for k, sps in (sc.get("specials") or {}).items()
                  if k in (sc.get("still_observed") or {}) and isinstance(sps, list)
                  and any(isinstance(sp, dict) and sp.get("kind") == "burst" and sp.get("sight")
                          and sp.get("center") != "target" for sp in sps)}
    return kind in _STILL


def shot_sight(kind: str) -> bool:
    """Whether our map's line of sight keeps a shot of `kind` off us: False for a type whose numbers landed where our
    map has no sight of us from it (`ranged_observed.<type>.sight` false: the witch harpy, 13 of its 48 numbers on Logan
    in four captures, five at (5712, 2808) on Mount Petram level 3, where the cover of 2026-12-14 13:58:47 took him "out
    of its shot" and its bolt hit him 3 s later; docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)")."""
    global _BLIND
    if _BLIND is None:
        _BLIND = {k for sc in scenarios() for k, v in (sc.get("ranged_observed") or {}).items()
                  if isinstance(v, dict) and v.get("sight") is False}
    return kind not in _BLIND


def wake_floor(kind: str | None) -> float | None:
    """The shortest time from one of us coming into an idle monster's range and sight to its war flag, for a type of a
    dungeon whose own wakes are measured: its scenario's `defaults.wake_s` low end (Tidal Tomb 1.9 s: 48 live wakes,
    p5 1.97; the Mausoleum 1.6), else None. A scenario without its own takes the one it inherits from."""
    global _WAKE_FLOOR
    if _WAKE_FLOOR is None:
        scs = {sc.get("name"): sc for sc in scenarios()}
        _WAKE_FLOOR = {}
        for sc in scs.values():
            src = sc
            while not (src.get("defaults") or {}).get("wake_s") and (src.get("inherit") or {}).get("from") in scs \
                    and "defaults" in ((src.get("inherit") or {}).get("keys") or ()):
                src = scs[src["inherit"]["from"]]
            lo = ((src.get("defaults") or {}).get("wake_s") or [None])[0]
            if lo is None:
                continue
            kinds = {s.get("key") for s in sc.get("spawns") or ()} | set(sc.get("aggro_observed") or ()) \
                | set(sc.get("melee_observed") or ())
            for k in kinds:
                if isinstance(k, str):
                    _WAKE_FLOOR[k] = min(float(lo), _WAKE_FLOOR.get(k, 1e9))
    return _WAKE_FLOOR.get(kind)


WAKE_MARGIN = 2               # the next steps, and the pets a tile or two behind us
# first_on_us's "a pet nearer": None, by Chebyshev (since 2026-10-15); a number, that many tiles Euclidean (the measured
# choice of the nearest at the wake, 2026-10-29). The step-in (tamer.Team.step_back) uses STEP_IN_GAP 1.0 either way;
# the walks' stops, the stand scores and the back-off keep the Chebyshev rule (docs/SIM.md "The step-in")
FIRST_GAP = None
NEVER_MARGIN = 3
WAR = 0x40
# A monster seen in war mode within WAR_HOLD_S counts as awake (View `war`): its flag drops for a moment on a pet's
# death or a target switch. Live 2026-12-12 16:25:13.146-13.768 (hunt-20261212-161224-46a8, Tidal Tomb level 3) a greater
# frenzyfin's dropped for 0.62 s when LayMore died; the duck read it as idle ("the idle greater frenzyfin ... 3 off")
# and it killed Logan 3 s later (docs/NOTES.md "Tidal Tomb level 3: first live run"). Capture 20261212_135714, the
# monsters' off -> on gaps within 20 s with a pet within 3 at the drop (989): median 0.47 s, 75 % within 1.31 s, 201
# over 2 s, 161 over 3 s (the long tail: woken again, not a flicker). 2.0 s is Tidal Tomb's shortest wake (wake_floor
# 1.9 s): a monster idle no longer than that can't have taken a new first target by the wake rule anyway
WAR_HOLD_S = 2.0
# An awake monster with no target yet (in war mode or within WAR_HOLD_S of it, not seen fighting us or a pet, no live
# pet within AWAKE_ENGAGED_R of it: just woke, or lost its target) takes the nearest of us it sees as an idle one does at
# its wake (P5): View.awake_first counts those that would see us on a tile before a pet, by weight, in stand_score with
# the idle ones. Its target can't be seen, so a shooter or caster on a pet from afar counts too (no pet in melee on it:
# Team.pet_attackers takes only those within PET_NEAR of a hurt pet). Run review hunt-20261217-170930-113f finding 1
# (c): live 2026-12-17 17:12:43 the stand-off walked Logan to 10 off a silicite that had just gone to war mode, the pets
# 11 off it; it cast at him (docs/NOTES.md "Cavernam: the stand-off nearer an awake silicite than the pets"). False:
# idle ones only, as before
AWAKE_FIRST = True
AWAKE_ENGAGED_R = 1
# user 2026-10-15 after the eleventh live run (the elder vampire countess froze both pets and killed Logan): "I
# suppose the runner can avoid the elder vampires for now". The consort, avoided from 2026-10-13, no longer
# ("we don't need to avoid any mob specifically", 2026-10-15)
# The spectral pontiff (Shadowspire level 2) since 2026-11-15, after Logan's death to one (hunt-20261115-215726-37e5):
# "handling pontiffs is beyond what the runner will be capable of, it should just avoid them"
# The greater earth elemental (Time Dungeon) since 2026-12-23 (playbook P25: a creature the reviews show killing Logan
# whatever he does is boxed off until someone finds the way): its ground slam was the damage review's top row five
# nights running (809 an hour on Logan over the runner's 1.3 h there, 6 runner deaths in 1.4 h), and every keep tried
# (its own 4, its whole cone between cues, the wake as its cue) left it there. Simulator, level 1 under the live lags,
# 96 runs seed 17: runs with a Logan death 39 -> 11, on Logan 1,554 -> 636 an hour, value banked 111,749 -> 118,251 an
# hour, pet deaths 15.8 -> 4.2 an hour (docs/SIM.md "Time Dungeon: the earth elementals never pulled (nightly
# 2026-12-23)"). One that wakes on us anyway is fought as before
# The winter tendrils (Cavernam level 4) since 2026-12-24 (P25 too): their pulse, every 3.2 s in one packet with its cue,
# hits Logan within 8 of one 20 of 21 times for 26-50, and the vet supplies reach 5 from a pet beside it: three of his
# four deaths by hand there (2026-12-16 21:16:31, 2026-12-23 21:30:38 and 21:46:00). 24 runs of level 4 seed 17: runs with
# a death 7 -> 1, on Logan 2,876 -> 882 an hour, value 182k -> 189k a game hour (docs/SIM.md "Cavernam: the winter
# tendrils never pulled (nightly 2026-12-24)")
NEVER_AGGRO = ("elder vampire", "elder vampire countess", "spectral pontiff", "greater earth elemental",
               "winter tendrils")
# ...and an awake one is run from, never fought (tamer.Team.flee): the user "I also get away from pontiffs, that big
# purple ball attack does I think target everyone it can see and is very high damage". Live 22:05:29-40: its orb (sound
# 0x5D3, 0.5 s after each damaging spell) burst 38-43 on Logan and 47-89 on each pet within 6 of its victim; its spells
# reached 1-11 tiles, a lightning once 20-21; it stood still in war mode, no chase (docs/NOTES.md "Shadowspire
# Cathedral: level 2 live ..."). FLEE_R: its sight of any of us within this is a flight
FLEE = frozenset(("spectral pontiff",))
FLEE_R = 21
# A giant astral zoa's spell stacks Backlash on its victims, a 0.3 chance a stack to fizzle each spellcast for 30 s:
# the phoenix fizzled 54 % of its casts under it and the fight took 111 s against 47 (docs/NOTES.md "Backlash"). User
# 2026-10-27: "Maybe we should just avoid it when our pet team relies on caster(s)": --avoid-backlash puts these into
# the never-aggro set when every attack pet of the team casts (tamer.casters_only).
BACKLASH_TYPES = ("giant astral zoa",)
CASTER_AI = frozenset(("mage", "meleemage"))
_KB = None


def eucl(a, b) -> float:
    """The Euclidean distance on the map (RunUO GetDistanceToSqrt: a monster's nearest)."""
    return ((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2) ** 0.5


def type_key(name: str | None) -> str:
    return re.sub(r"^(a|an|the)\s+", "", (name or "").strip().lower())


# the server's emotes for a monster's state, not for something coming: never a number's cue (damage_review), never the
# runner's warning (tamer.unknown_emote). '*enraged*': Time Dungeon's greater headless at its first damage, +25 % melee
# damage and swing speed for 30 s, no hit of its own (2026-12-18, both Time captures: 35, the numbers 0.3-4 s after
# each its slams' and swings', none at the emote; its swings in time.json `melee_observed` are enraged ones)
STATE_EMOTES = ("*looks calmed*", "*looks furious*", "*potion stuck*", "*parries spell*", "*regens*", "*entangled*",
                "*looks confused*", "*staggers*", "*barding break ended*", "*enraged*",
                "*looks violently ill*",   # poisoned (the widows' lethal poison; 1,426 in the store since 2026-12-11)
                # Aegis Keep (docs/NOTES.md "Aegis Keep: levels 1-4 by hand"; know #17305, #17307-#17310, #17313,
                # #17325, #17334): the blood creatures' self-buffs eating the floor blood (0 numbers on ours in 17), the
                # aegis knight's states, the sinewseeker's devour (0 of 7), the rider's dismount (its mount, no hit)
                "*blood frenzy*", "*blood rage*", "*blood potency*", "*blood healing*", "*blood expertise*",
                "*readies sword and shield*", "*deflects*", "*dismounted*", "*devours corpse*")
_EMOTE_NAME = re.compile(r"\s[A-Z].*(?=\*$)")


def emote_key(text: str | None) -> str | None:
    """A creature's emote as the tables of emotes key it (tamer's seen list, sim/default_scan.py): a capitalised word
    names its victim ('*entraps <a pet's name>*') and is replaced by '<name>' to the emote's end, so no pet's or
    player's name is kept. None for what is no emote, and for one with a digit in it: a timer the client's overlay shows
    ('*discord 1m 8s*')."""
    text = text or ""
    if len(text) < 3 or not (text.startswith("*") and text.endswith("*")) or any(ch.isdigit() for ch in text):
        return None
    return _EMOTE_NAME.sub(" <name>", text)


def creatures() -> dict:
    """The wiki's creature stats of every scenario's dungeon (each one's evidence.kb file: mausoleum_kb.json,
    tidal_tomb_kb.json, ...), {} without them."""
    global _KB
    if _KB is None:
        _KB = {}
        for sc in scenarios():
            kb = (sc.get("evidence") or {}).get("kb")
            if not kb:
                continue
            try:
                with open(os.path.join(SCENARIO_DIR, kb), encoding="utf-8") as f:
                    _KB.update(json.load(f).get("creatures") or {})
            except OSError:
                continue
    return _KB


def weight(kind: str) -> float:
    """A monster's share of the pull budget, from its wiki difficulty (1.0 when unknown)."""
    d = (creatures().get(kind) or {}).get("difficulty")
    return 1.0 if d is None else min(3.0, max(0.25, (d - 50.0) / 40.0))


def caster(kind: str) -> bool:
    return (creatures().get(kind) or {}).get("ai") in CASTER_AI


def ranged(kind: str) -> bool:
    """The wiki's ranged AI (corpse purger, calamity, eldritch experiment, muddled vampire hunter): its melee is a
    ranged attack (the purger's Corpse Barrage up to 12 tiles; a calamity cast from 13)."""
    return (creatures().get(kind) or {}).get("ai") == "ranged"


def melee(kind: str) -> bool:
    """A monster that comes to swing at us: not shy, not a mage or ranged AI (an unknown kind counts as one)."""
    return not shy(kind) and (creatures().get(kind) or {}).get("ai") not in SHY_AI


# Monsters that shoot or cast from where they stand, whose wake we put on the pets (tamer.Team.step_back, back_off,
# patrol_pull): about 2 s after one of us comes into their range and sight (never under 1.5 s) they take the nearest of
# us in their sight then, not the first seen (measured 2026-10-29, docs/NOTES.md "Shooters' and casters' first target"),
# and their attack reaches us wherever the pets stand. The corpse purger (user 2026-10-17: "We're frequently getting
# diseased by the corpse purgers"; its barrage diseases: docs/NOTES.md "Corpse purger diseases"); the blightmare since
# 2026-10-21 (a mage that stood at its spot and cast at Logan from 10-12 with its Spellblight disease in both live
# deaths to it, 10-19 19:55 and 10-21 18:21;
# docs/NOTES.md "Dead in a blightmare's reach again"); since 2026-10-26 the casters that stand and cast (user 2026-10-26
# "I keep the pets between me and mobs so mobs aggro on the pets ... I avoid being sighted by hostiles", his fight in
# the reanimator's room with "All Patrol" from out of sight and no damage, against two deaths there where they saw Logan
# first: docs/NOTES.md "How the user plays the casters and purgers").
# Since 2026-10-26 by the wiki's AI rather than by name (user: Tidal Tomb's drowned mariners, soulcatchers and zoas
# are "conceptually similar to the ranger attackers and casters in Mausoleum 3"; "treat them the same"): a mage or
# ranged AI from SHY_MIN_DIFFICULTY up (the weak casters, a familiar 21 and a reanimator zealot 50, die before they
# matter [INFERENCE]), plus SHY_EXTRA (the shadowguard: a meleemage that casts from its spot, on the user's list).
# On the Mausoleum that keeps the old seven and adds the calamity (it cast at Logan from 13), the fleshweaver and the
# muddled vampire hunter; on Tidal Tomb the drowned mariner and buccaneer, the soulcatcher and every zoa.
# Shadowspire's four spraying gargoyles since 2026-11-09 (meleemages whose spray reaches 12; user after the first live
# run: "we keep taking the first shot to the face from crimson gargoyles, iron gargoyles"; its capture: 6 of 7 gargoyle
# wakes took Logan first, Logan alone at 10 with the pets a tile behind; docs/NOTES.md "Shadowspire Cathedral: the
# first live run"). Simulator, level 1, 48 runs a side: damage on Logan an hour 1,368 -> 886, the gargoyles' 737 -> 349,
# runs with a death 2 -> 0.
SHY_AI = frozenset(("mage", "ranged"))
SHY_MIN_DIFFICULTY = 60.0
# Mount Petram's watcher and broken idols since 2026-12-13 (mages of difficulty 45 and 37 that stand on their spots round
# level 1's north strip and cast and volley from 5-12 tiles; live 20:17:08 Logan waited 8 s for the pets 5-11 tiles
# from all four, 100 -> 0: docs/NOTES.md "Mount Petram: dead to the idols at level 1's strip").
SHY_EXTRA = frozenset(("shadowguard", "mud gargoyle", "golden gargoyle", "iron gargoyle", "crimson gargoyle",
                       "watcher idol", "broken idol"))


def shy(kind: str) -> bool:
    if kind in SHY_EXTRA:
        return True
    c = creatures().get(kind) or {}
    return c.get("ai") in SHY_AI and (c.get("difficulty") or 0.0) >= SHY_MIN_DIFFICULTY


def stealthy(kind: str) -> bool:
    """The wiki marks it a stealther (Vanish, Backstab): the Mausoleum's nightstalker, shade wolf, consort."""
    return bool((creatures().get(kind) or {}).get("stealth"))


_VANISHES = None


def comes_back(kind: str) -> bool:
    """A kind that goes out of the client's world in a fight and comes back into it: the wiki's stealthers (stealthy), and
    those a scenario gives a special that hides it (`hidden_s`: a vanish, a blink, a dive, a dematerialize) or a dig. One no
    wiki file knows counts as one."""
    global _VANISHES
    if _VANISHES is None:
        _VANISHES = {k for sc in scenarios() for k, sps in (sc.get("specials") or {}).items()
                     for sp in (sps if isinstance(sps, list) else ()) if "hidden_s" in sp or sp.get("dig")}
    return kind in _VANISHES or stealthy(kind) or kind not in creatures()


# Backspawn (user 2026-10-15: "We know nightstalkers spawn in that room though. When a mob respawns behind you we
# call it backspawn. A human knows not to stand out in the open when stealth mobs are going to respawn there";
# live 20261015_171928 18:40:10 an unseen nightstalker hit Logan -58 from 2 tiles, the side away from the pets):
# a tile within BACKSPAWN_R of a stealther's spawn spot, in its sight, with no pet nearer the spot than the tile,
# scores as if that monster stood there idle. A corpse purger's or blightmare's spot too since 2026-10-26, within its
# reach (BACKSPAWN_SHY_R; user: "I move to spots where if a mob respawns (like the dreaded blightmare) I won't be
# standing in its sight"). Not the other shy casters' spots: with the shadowguards' and banshees' too, the simulator lost
# 8 % gold and doubled the deaths against the purger's and the blightmare's alone (98 runs a side).
BACKSPAWN_R = 7
BACKSPAWN_SHY_R = 12          # tamer.CASTER_R: a purger's or a blightmare's respawn shoots or casts from there
SHOOTERS = ("corpse purger", "blightmare")   # the shy ones before 2026-10-26: their shot rules (tamer.Team.to_pet), spots
RESPAWN_SHY = SHOOTERS
BACKSPAWN_OFF = ()            # stealthers whose spawn spots aren't kept out of at all (the shade wolf's: a test variant)

# The closed area (user 2026-10-31 after the Maus 3 death at 11:57:22, a hidden vampiric consort's -46 and bleed 2 tiles
# from her spawn spot (5243, 633), 3 ahead of the pets: "I'm not going to stand unguarded near where the vampiric
# consort spawns since her stealth backstab + bleed is deadly"; "getting hit by a weaker stealther like the shade wolf
# isn't a huge deal compared to 'forgotten soul and consort are on Logan at the same time' which spells death
# probably"): a tile within STEALTH_CLOSED_R of a live spawn spot of a STEALTH_CLOSED type is closed to Logan unless a
# pet stands within STEALTH_GUARD_R of it or nearer the spot than it (View.stealth_closed). The reach measured by
# sim/stealth_scan.py over 43 Mausoleum captures (docs/NOTES.md "Maus 3 near-deaths 2026-10-31"): of the bites by a
# stealther coming out of hiding within 3 of its known spot the victims stood 1-4 from it (the consort's 8: 2-4; the
# nightstalker's 12: 1-4; the shade wolf's 60: 1-5, 5 once), the 11:57 bite 2; so 4 and a tile's margin. The shade
# wolf and the nightstalker keep the soft backspawn rule (stand_score) only.
STEALTH_CLOSED = ("vampiric consort",)
STEALTH_CLOSED_R = 5
STEALTH_GUARD_R = 1
STEALTH_CLOSED_COST = 100.0   # View.stand_score: a closed tile as a --never-aggro monster's sight


def respawn_r(kind: str) -> int | None:
    """How far a monster respawning at its spot reaches us (the backspawn rule), or None: not one we keep out of."""
    if kind in BACKSPAWN_OFF:
        return None
    return BACKSPAWN_SHY_R if kind in RESPAWN_SHY else BACKSPAWN_R if stealthy(kind) else None


class View:
    """The hostile monsters in view for one state read, with line of sight from tiles.
    `h` is the HuntLoop (mover, team roster, dead set, --never-aggro)."""

    def __init__(self, h, st):
        self.h, self.st = h, st
        self.pos = tuple(h.pos(st)[:3])
        mv = h.mover
        self.walk = mv.walk_map(st)
        self.sight = los.sight_for(mv.walkers, st["world"]["self"].get("map")) if self.walk is not None else None
        self.wall_sight = None           # sees(strict): built on first use
        # (shooter serial, its (x, y), our (x, y)) a shot of its hit us on though our sight model said no (tamer.Team
        # shot_watch): tamer.shot_sees counts them in its shot
        self.shot_seen = getattr(h.team, "shot_seen", frozenset()) if h.team is not None else frozenset()
        pets = set(h.team.roster) if h.team is not None else set()
        never = set(getattr(h.args, "never_aggro", None) or NEVER_AGGRO)
        world, me = st["world"], h.me(st)
        self.attacking = {serial_of(a["serial"]) for a in h.attackers(st)}
        if h.team is not None:
            self.attacking |= h.team.pet_attackers(st)
        self.mobs = []
        self.pets = [(p["x"], p["y"]) for p in h.team.pets(st) if not p["dead"]] if h.team is not None else []
        seen = getattr(h.team, "war_seen", None) if h.team is not None else None    # serial -> last seen in war mode
        now = time.monotonic()
        self.spawns = list(getattr(h.team, "backspawn", {}).items()) if h.team is not None else []
        live = getattr(h.team, "spot_live", None) if h.team is not None else None
        self.closed = [(tuple(spot[:2]), kind) for spot, kind in self.spawns
                       if kind in STEALTH_CLOSED and (live is None or live(spot))]
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s == me or s in pets or s in h.dead or mob.get("x") is None:
                continue
            if not combat.attackable(world, key)[0]:
                continue
            name = (world.get("labels") or {}).get(key) or mob.get("name")
            kind = type_key(name)
            x, y = mob["x"], mob["y"]
            z = los.surface_z(self.walk, x, y, mob.get("z") or 0) if self.walk is not None else (mob.get("z") or 0)
            war = bool((mob.get("flags") or 0) & WAR)
            if seen is not None:
                if war:
                    seen[s] = now
                else:
                    war = now - seen.get(s, -1e9) < WAR_HOLD_S
            self.mobs.append({"serial": s, "kind": kind, "pos": (x, y, z), "war": war,
                              "weight": weight(kind), "caster": caster(kind), "never": kind in never,
                              "ranged": ranged(kind), "shy": shy(kind), "r": aggro_range(kind)})

    def z_at(self, tile) -> int:
        if len(tile) > 2:
            return tile[2]
        return los.surface_z(self.walk, tile[0], tile[1], self.pos[2]) if self.walk is not None else self.pos[2]

    def sees(self, m: dict, tile, r: int, strict: bool = False) -> bool:
        """Whether monster `m` would see a mobile on `tile` within `r` tiles. `strict`: a Wall-flagged static
        blocks too (los.Sight walls; the hold's sight)."""
        if cheb(m["pos"], tile) > r:
            return False
        if self.sight is None:
            return True
        sight = self.sight
        if strict:
            if self.wall_sight is None:
                self.wall_sight = los.sight_for(self.h.mover.walkers, self.st["world"]["self"].get("map"), walls=True)
            sight = self.wall_sight or sight
        return sight.can_see(m["pos"], (tile[0], tile[1], self.z_at(tile)))

    def we_see(self, m: dict, tile, r: int) -> bool:
        """Whether we, standing on `tile`, see monster `m` within `r` by the server's rule: Map.LineOfSight from
        us to it (a target's check, RunUO `from.InLOS(target)`; the line isn't symmetric at the ends, so not
        `sees`, which is its sight of us)."""
        if cheb(m["pos"], tile) > r:
            return False
        if self.sight is None:
            return True
        return self.sight.can_see((tile[0], tile[1], self.z_at(tile)), m["pos"])

    def engaged(self, r: int = 8) -> list[dict]:
        """Monsters in war mode fighting us or the pets (or within `r`): what the pets fight now."""
        return [m for m in self.mobs if m["war"] and (m["serial"] in self.attacking or cheb(m["pos"], self.pos) <= r)]

    def wakes(self, tile, margin: int = WAKE_MARGIN, strict: bool = False) -> list[dict]:
        """Idle monsters that would wake to us on `tile` (their aggro range and sight, plus `margin`)."""
        return [m for m in self.mobs if not m["war"] and not m["never"] and self.sees(m, tile, m["r"] + margin, strict)]

    def _before_pet(self, m: dict, tile, margin: int, gap: float | None) -> bool:
        """No live pet nearer monster `m` than `tile` in its sight (first_on_us's test)."""
        if gap is None:
            return not any(cheb(m["pos"], p) < cheb(m["pos"], tile) and self.sees(m, p, m["r"] + margin)
                           for p in self.pets)
        d = eucl(m["pos"], tile)
        return not any(d - eucl(m["pos"], p) >= gap and self.sees(m, p, m["r"] + margin) for p in self.pets)

    def awake_first(self, tile, margin: int = 1, ignore=()) -> list[dict]:
        """Awake monsters with no target yet (AWAKE_FIRST: in war mode, not fighting us or a pet, no live pet within
        AWAKE_ENGAGED_R of it) that would take us on `tile` rather than a pet: first_on_us's test (its aggro range and
        sight plus `margin`, no pet nearer) for those (but `ignore`, serials). [] with AWAKE_FIRST off."""
        if not AWAKE_FIRST:
            return []
        return [m for m in self.mobs if m["war"] and not m["never"] and m["serial"] not in self.attacking
                and m["serial"] not in ignore and not any(cheb(m["pos"], p) <= AWAKE_ENGAGED_R for p in self.pets)
                and self.sees(m, tile, m["r"] + margin) and self._before_pet(m, tile, margin, FIRST_GAP)]

    def first_on_us(self, tile, margin: int = 1, gap: float | None = None) -> list[dict]:
        """Idle monsters that would take us on `tile` rather than a pet: in their aggro range and sight, and no pet
        nearer them in it (user 2026-10-15: "Any mob that 'sees' Logan before it sees a pet is going to aggro on him
        directly and that's pretty much a death sentence with this build"; stand out of the sight of monsters that
        haven't aggroed on a pet, or with the tank between). Nearer: by Chebyshev (FIRST_GAP None, the rule since
        2026-10-15), or `gap` (default FIRST_GAP) tiles or more Euclidean: measured 2026-10-29, a shy monster takes the
        nearest of us in its sight at the end of its wake delay, a near tie under a tile Logan 2 in 3 when he is the
        slightly nearer (docs/NOTES.md "Shooters' and casters' first target")."""
        gap = FIRST_GAP if gap is None else gap
        return [m for m in self.wakes(tile, margin) if self._before_pet(m, tile, margin, gap)]

    def never_near(self, tile, margin: int = NEVER_MARGIN) -> list[dict]:
        """--never-aggro monsters, idle, that would see us on `tile`."""
        return [m for m in self.mobs if m["never"] and not m["war"] and self.sees(m, tile, AGGRO_MAX + margin)]

    def stand_score(self, tile, ignore=()) -> float:
        """Lower is better: idle monsters that would see us there before a pet (first_on_us, by weight), a
        --never-aggro one above all, and awake ones with no target yet as the idle (awake_score), then casters and
        ranged monsters in war mode with sight of us (but those in `ignore`, serials). A tile the closed area takes
        (stealth_closed) costs STEALTH_CLOSED_COST, as a --never-aggro one's sight: every tile picker that ranks by this
        (the reposition, off the tank, the stand-off, the loot and vet tiles, the retreat, the cover, the bard's step)
        takes it only when no open tile is left."""
        casters = sum(1 for m in self.mobs if m["war"] and (m["caster"] or m["ranged"]) and m["serial"] not in ignore
                      and self.sees(m, tile, los.MAX_DISTANCE))
        return self.fresh_score(tile) + self.awake_score(tile, ignore) + 1.0 * casters

    def awake_score(self, tile, ignore=()) -> float:
        """stand_score's awake monsters with no target yet that would take us on `tile` first (awake_first), weighed
        as fresh_score weighs the idle."""
        return 10.0 * sum(m["weight"] for m in self.awake_first(tile, margin=1, ignore=ignore))

    def fresh_score(self, tile) -> float:
        """stand_score without the monsters in war mode: what a fresh monster on us there would weigh."""
        idle = sum(m["weight"] for m in self.first_on_us(tile, margin=1))
        never = len(self.never_near(tile))
        back = sum(weight(kind) for _, kind in self.backspawn_exposed(tile))
        closed = STEALTH_CLOSED_COST if self.stealth_closed(tile) else 0.0
        return 100.0 * never + 10.0 * (idle + back) + closed

    def backspawn_exposed(self, tile) -> list:
        """[(spot, kind)]: stealthers' and shy monsters' spawn spots (Team.backspawn) within their reach (respawn_r) of
        `tile` that see it, with no pet nearer the spot than the tile."""
        out = []
        for spot, kind in self.spawns:
            r = respawn_r(kind)
            if r is None:
                continue
            d = cheb(spot, tile)
            if d > r or any(cheb(spot, p) < d for p in self.pets):
                continue
            m = {"pos": (spot[0], spot[1], self.z_at(spot[:2]))}
            if self.sees(m, tile, r):
                out.append((spot, kind))
        return out

    def stealth_closed(self, tile, pets=None):
        """The closed area's verdict on `tile` (STEALTH_CLOSED_R): (spot, kind, distance) of the nearest live
        STEALTH_CLOSED spawn spot (Team.backspawn, Team.spot_live) within STEALTH_CLOSED_R of it with no pet (`pets`,
        default the live pets' tiles now) within STEALTH_GUARD_R of it or nearer the spot than it, else None. By
        tiles, not sight: a hidden one walks round to its victim (live 11:57:17 the consort came out a tile from Logan,
        2 from her spot)."""
        if not self.closed:
            return None
        pets = self.pets if pets is None else pets
        best = None
        for spot, kind in self.closed:
            d = cheb(spot, tile)
            if d > STEALTH_CLOSED_R or (best is not None and d >= best[2]):
                continue
            if any(cheb(p, tile) <= STEALTH_GUARD_R or cheb(p, spot) < d for p in pets):
                continue
            best = (spot, kind, d)
        return best

    def overpull(self, budget: float, theirs=()) -> str | None:
        """Why advancing from here pulls too much (module docstring; `theirs`: serials in someone else's fight, none of
        what we fight), else None. Nothing fighting: idle
        monsters worth more than the budget that would all wake to us here ("at once": the crawl then
        patrols elsewhere; sim fight1949: two apparitions, or two banshees, seeing the same tile woke together
        and the second cast at or blinked onto Logan while the pets held the first)."""
        never = self.never_near(self.pos)
        if never:
            return f"a {never[0]['kind']} would see us"
        fighting = [m for m in self.engaged() if m["serial"] not in theirs]
        w = sum(m["weight"] for m in self.wakes(self.pos))
        if not fighting:
            n = len(self.wakes(self.pos))
            return f"would wake {n} worth {w:.1f} at once (budget {budget:g})" if n > 1 and w > budget else None
        e = sum(m["weight"] for m in fighting)
        if w > 0 and e + w > budget:
            return f"would wake {w:.1f} more onto {e:.1f} (budget {budget:g})"
        return None
