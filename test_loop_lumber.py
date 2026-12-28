"""Offline end-to-end test of the lumber loop runner (harness/loop_lumber.py).

A simulated server behind the real proxy, with the packet shapes and texts of the
demonstration capture (logs/session_20260929_204225) and of the live houses (Logan Wolf's house and the DTF
guild house, contract 2026-10-21):

- home (docs/LUMBER_LOOP.md §12.5): the character (CHAR_NAME, a test homes file) starts in its house on facet 0,
  on the home landing (HOME_RUNE_POS), the secure chest, the house's storage shelf, its Resource Stockpile and
  forge within reach of it; drops into the open chest are counted (boards merge like RunUO)
- our runebook (the captured layout, three runes, as Outland Dan's): "Sim Woods" (BOOK_RUNE_POS, by the trees of
  the main run), the default "DTF Loot Chest" (GUILD_POS, the guild house: it does NOT land at home) and the home
  rune "Logan's House" (the home landing, or `home_rune_pos`), which the runner recalls home with by name
- the guild house (GUILD_POS, more than places.AT_LIBRARY from home): the home rune library (one tome at
  TOME_POS, rune 286 by the library trees) and its storage shelves (one secured against us); a trip out by the
  library recalls into it with the book's "DTF Loot Chest" first; it rests a ridden mount on the way in and gives
  it back on the recall out
- hatchet dclick → cliloc 1010018 + cursor; the runner answers it with itself (Smart Harvest; the
  stock client's bytes, capture 20261001_214649) and the server chops the nearest tree with wood
  within SIM_RANGE, else says "You do not see any harvestable resources nearby." + "You cannot
  produce any wood from that." over our head (the runner moves to the next stand); a decoy
  "Captcha" gump (no buttons) on every attempt and a real captcha (gump id 1, entry 2, Guide
  button 1 + a submit button whose id isn't the demo's) on the first two: the first a captured
  solver-readable layout (the runner answers it itself) at the dry tree, whose answer is the
  'nothing nearby', the second unreadable (pause + beep fallback), then fail/success results;
  the dry tree never has wood, the good one runs out after GOOD_VISIT attempts per visit
- log stack target → "You shape the logs into boards." (1:1)
- a closed town door west of the home landing that opens on the stock open-door request and swings
  shut once the agent is past it
- a moongate on each tile west of that door, so every walk between it and home steps on one: like Shelter's
  player-cast gates (session 20261001_191355) it opens the renounce-Young prompt before the step's confirm and
  never closes it; the agent must close it (button 0)

The main run: two trips from the house, each out by the runebook's "Sim Woods" rune to the trees, home by
"Logan's House" (by name: the default rune lands in the guild house), which in this run lands outside the town
door 5 tiles from the landing, so the walk to the landing tile crosses the door and a gate; convert, store in
the chest. The "human" answers the unreadable (fallback) captcha through the client connection.

More runs on the same simulator (LUMBER_LOOP.md §13), each with its own proxy:
- skirmish: the hatchet in a bag in the pack; 'a great hart' in war mode 4 tiles from the tree
  fighting a player (0x2F both ways) is no threat (passive body); a creature that swings at the agent makes
  it escape and harvest the next tree out of reach; the same creature then hunts it down there
  (a second escape; it keeps at our heels: kept coming, recall home, the logs stored there)
- leash: at the library spot a war-mode creature at the first chop follows at half our pace and snaps back to its
  spawn 10 tiles out: escape legs until it gave up (a `leash` event), then chop on at the far tree; stored, exit 0
- break: the agent gate (pre-written budget file) announces a break mid-harvest; the trip ends
  at home with the carried and new logs stored as boards, exit 0
- stop_after_trip: `ctl stop --after-trip`'s request (meta task_finish for our UO_TASK_ID) mid-harvest: the
  harvest stops, home, the carried and new logs stored as boards, exit 0 at home, no trip 2
- library: into the guild house by our runebook's "DTF Loot Chest", out by the home library's tome (the landing
  nearest the grove), home with our runebook's "Logan's House", store; twice
- tracking reds: the library trip with the Tracking gump, buff and arrows as captured; Hunting
  murderers before going out, back on after the recall out stops it, a far red logged, a near one
  recalled from
- gazer_run / gazer_rehit (LUMBER_LOOP.md §13 "Running from a creature"): at the library spot a gazer
  casts from 10 tiles; the runner walks out of its 12-tile reach and chops on (stores), or, when it
  outranges the walk-away and hits again, recalls home without converting
- gazer_reflect: the same gazer's first spell is taken by Magic Reflection (the server's "Magic reflect
  removed." and the 0xC0 0x37B9 on us, no hits lost; live 2026-10-03 witcher_280): the runner runs at
  that spell, before any damage, and stores
- unseen_caster (live 2026-10-08 witcher_86): a gargoyle 26 tiles west, past the view range, is pruned at once and
  its Flamestrike lands 1 s later: it is the attacker at its last tile; the runner walks out of its reach and stores
- wary: a war-mode creature by the nearest tree: the farther tree first, the near one once it has gone
- red_aim (§13 "Blind waits"): at the library spot a red comes into view while the chop's cursor is up
  (--human normal): the cursor is cancelled and the recall home pressed within REACT_MAX_S of sight, no chop target
- flee_aid (§13 "Healing on the run"): at the library spot a red's spells leave us at 55 hits, poisoned and
  paralyzed (steps refused): a trapped pouch pops the paralysis, a cure, then a heal potion on the run; the book's
  double-click never within 0.5 s of them; no potion read as stolen
- escape_heal (§13 "Self care", user 2026-10-11): a red's spells leave us at 55, a heal potion on the run, his next at
  40 with its clock running: a heal spell (Greater Heal with the gap open, Heal when pressed) after the run, then the
  recall, which lands
- guard_run (§13 "A player in view", user 2026-10-11): a red at our heels, a learned guard point 270 tiles off: the
  run goes there in legs (no cast while he's within the gap), the town's 500112, "guards" called, guard_flight
- pk_island: the same chase with no guarded place to run to: run away, then the recall, as before
- work_heal (§13 "Self care between chops"): we set out poisoned at 60 hits with the potions in a bag in the pack
  (Dan's, live 2026-10-07): a cure, then a heal potion between chops, drunk by serial from the bag (Razor's
  findtype/potion); the hatchet's double-click never within 0.5 s of a drink; no potion read as stolen
- work_spell (§13 "Self care"): no potions, poisoned at 50 hits, Magery and reagents: Cure, Greater Heal, Heal
  between chops (none below 15 missing), each cursor answered with ourselves; reagents read as spent
- staff_in_view (docs/PLAN.md "Staff alarm on an invulnerable player in view"): a vendor (notoriety 7, no
  player flag) next to us mid-harvest raises nothing; an invulnerable player (notoriety 7 + 0x20, robed) coming
  into view raises one gm_suspected + staff alarm, a staff_sighting with its gear, and holds the job; he says
  nothing for 15 s: the runner ends the hold itself, home, boards stored, the run ends
- staff_speaks: a grey staff member like Owyn (notoriety 3, flags 0x38: the 0x10 mark) comes into view and speaks:
  a staff_speech juncture with his line, the hold lasts past 15 s until the overseer's all-clear, then home
Plus unit checks of hatchet() (worn, else the shallowest in the pack's bags) and hit_verdict(), and
unit_capture_*: the runner's threat and trip-row pieces on packets captured live in session
20261003_213125 (the witcher_280 gazer larva, juncture 222, trip 1's hatchet, buffs and the named players),
and unit_capture_smart_harvest: the runner's self-target 0x6C byte-equal to the stock client's in session
20261001_214649 (23:20 and 23:47), and its 'nothing nearby' answer mapped by outcome().
Named scenarios run alone: `python test_loop_lumber.py gazer_run wary`.

Run: python test_loop_lumber.py   (~1.7 min; free private ports and a private temp log dir, removed when all
pass; safe while the live proxy or other tests run). Two or more scenarios run as parallel child processes
(`python test_loop_lumber.py <name>` each, at most LOOP_TEST_JOBS at a time, default the CPU count - 2 (at least
8): they mostly wait on the runner's pacing, and all of it stays off two CPUs for the game, cpu_budget;
LOOP_TEST_JOBS=1 runs them in this process one after another): each has its own ports and temp dir. Serially the
suite took ~10 min (2026-10-04); main
(two trips, the human profile, the town wall learned from walk denials) is the critical path at ~100 s.
"""
import asyncio
import datetime
import json
import os
import re
import subprocess
import sys
import tempfile
import time

ROOT = os.path.dirname(os.path.abspath(__file__))
PY = sys.executable
sys.path.insert(0, f"{ROOT}/harness")

import actions  # noqa: E402
import escape  # noqa: E402
import healing  # noqa: E402
import guards  # noqa: E402
import known_pks  # noqa: E402
import combat  # noqa: E402
import task_wrap  # noqa: E402
import memory  # noqa: E402
import nav  # noqa: E402
import stockpile as stockpile_mod  # noqa: E402
from uo.packets import packet_length, C2S_OVERRIDES  # noqa: E402
from uo.s2c import encode_packet  # noqa: E402
from world.parsers import parse_packet  # noqa: E402
import viz_feed  # noqa: E402

# every process of one run (the parallel scenario children inherit it) logs under this private dir, removed
# at the end of a passing run
LOGDIR = os.environ.get("LOOP_TEST_LOGDIR") or tempfile.mkdtemp(prefix="logs_test_loop_")
OWN_LOGDIR = "LOOP_TEST_LOGDIR" not in os.environ
os.environ["LOOP_TEST_LOGDIR"] = LOGDIR
C2S_KEY, S2C_KEY = 0x0F, 0x5A
PRELUDE = bytes([0xFF, 0x00, 0x0D] + [0] * 7 + [0x0C, S2C_KEY, C2S_KEY])
SELF, BACKPACK, HATCHET = 0x00094375, 0x44ADA059, 0x44ADB57A
SPARE_HATCHET, SHELF_HATCHETS = 0x44ADB57B, (0x44ADB590, 0x44ADB591)   # a second hatchet in the pack; the shelf's
CHEST_HATCHET = 0x44ADB5A0                               # a spare lying in the house chest
HATCHET_USES = 1375                                      # an exceptional gold one's (hatchets.json), as handed out
START = (100, 200)                                       # the main run's trees around it; BOOK_RUNE_POS lands here
GOOD_TREE = {"x": 111, "y": 200, "z": 0, "graphic": "0x0CE0", "stand": [110, 200]}
DRY_TREE = {"x": 105, "y": 194, "z": 0, "graphic": "0x0CE0", "stand": [105, 195]}
# home (docs/LUMBER_LOOP.md §12.5; harness/home.py): Logan Wolf's house on facet 0 east of the town door, its landing,
# and everything a trip ends with within reach of it (live 2026-10-21: chest 1 tile off, shelf, stockpile 2, forge 3)
CHAR_NAME = "Testwood"                                   # the test homes file's key (the world model's self name)
HOME_RUNE_POS = (125, 205)                                # the home landing: where "Logan's House" lands
HOME_RUNE_NAME = "Logan's House"                          # our runebook's home rune (homes `rune`), not its default
DOOR_RUNE_POS = (120, 201)                                # main: "Logan's House" lands outside the town door, 5 off
CHEST, CHEST_POS = 0x4AE0DD2C, (125, 204)                 # the secure paragon chest, 1 tile from the landing
BOOK_RUNE_POS = START                                     # our runebook's rune "Sim Woods"
# the DTF guild house (live: Dan's default rune "DTF Loot Chest" lands there, 2026-10-21): the home rune library
# and the guild's stocked storage shelves, more than places.AT_LIBRARY (20) from home
GUILD_RUNE_NAME, GUILD_POS = "DTF Loot Chest", (160, 212)  # our runebook's default rune: the guild house's landing
# storage shelves (docs/NOTES.md "Storage shelves", live 2026-10-04/05): the house's, and two on one tile by the
# guild house's landing, the first secured against us; the loadout wants 3 trapped pouches
HOUSE_SHELF, HOUSE_SHELF_POS = 0x6CEB65CD, (123, 203)
SECURED_SHELF, GUILD_SHELF, GUILD_SHELF_POS = 0x40050A3B, 0x40B84C55, (159, 210)
SHELF_POUCHES = (0x44ADD101, 0x44ADD102, 0x44ADD103)      # what a shelf hands out, in this order
LOADOUT_POUCHES = 3
# the house's Resource Stockpile (live 2026-10-21: 2 tiles from the landing): its menu, the
# Add Items button (2) with the server's prompt and a cursor; a targeted stack "You add 1 item(s) ..."
STOCKPILE, STOCKPILE_POS, STOCKPILE_GUMP = 0x62645C82, (124, 203), 0x6ECE2ABE
HOME_FORGE, HOME_FORGE_POS = 0x56372DCC, (124, 208)       # the house's forge (live serial, 3 tiles off, 2026-10-21)
STOCKPILE_LAYOUT = ("{ resizepic 18 25 11571 666 535 }{ text 305 16 2655 1 }{ button 93 53 2118 2118 1 0 100 }"
                    "{ button 96 508 2151 2154 1 0 2 }{ button 589 516 2118 2117 1 0 12 }{ text 610 513 149 3 }")
with open(f"{ROOT}/harness/testdata/shelf_gumps.json", encoding="utf-8") as _f:
    SHELF_GUMP = json.load(_f)["dtf"]                     # the live Storage Shelf gump (DTF guild house)
DOOR = (122, 200)                                        # a closed town door
WALLS = {(122, y) for y in range(180, 236)} - {DOOR}     # long enough that going round costs more than the door
GATES = {(121, y) for y in (199, 200, 201)}              # every route through the door crosses one
RENOUNCE_ID = 0xE2544541                                 # the renounce-Young prompt (20261001_191355)
RENOUNCE_LAYOUT = ("{ resizepic 28 23 11571 401 501 }{ button 22 24 2094 2095 1 0 1 }"
                   "{ text 64 45 2655 0 18 0 1 0 0 0 }{ button 60 460 247 248 1 0 2 }"
                   "{ button 300 460 241 242 1 0 3 }")
LOGS_PER_SUCCESS = 3
STOLEN = 2                                               # a pickpocket's take, once (the loop must carry on)
# trapped pouches (docs/PLAN.md "Keep thieves off the logs"): hue-38 pouches in the pack, as Errol sells them
POUCHES = (0x44ADD001, 0x44ADD002, 0x44ADD003)
LOG_G, BOARD_G, POUCH_G = 0x1BDD, 0x1BD7, 0x0E79
THIEF, THIEF_NAME = 0x0073C056, "Caputo Wood"            # a blue who walks up to steal (live 2026-10-03)
PASSERBY = 0x0000ABCD                                    # a player who walks up and says hello mid-harvest: no hold
GREETING = "hail! good trees here?"
STAFF_ACK_S = 20.0                                       # staff_speaks: the overseer's all-clear (past STAFF_SILENT_S)
STAFF_LINE = "hello there, how is the chopping going?"   # staff_speaks: what the staff member says
HIDDEN = 0x0000BEEF                                      # main: speaks, never on screen: no staff mark, no hold
GM_SEEN, VENDOR_NEAR = 0x0000D00D, 0x00000B8E             # staff_in_view: notoriety 7 with / without the player flag
GM_ROBE = 0x40000D01                                     # staff_in_view: what the invulnerable player wears
GOOD_VISIT = 6                                           # attempts before the good tree runs dry
SIM_RANGE = 2                                            # the simulated server's Smart Harvest reach
NOTHING_NEAR = ("You do not see any harvestable resources nearby.", "You cannot produce any wood from that.")
DD = nav.DIR_DELTA
FAILURES = []
# skirmish scenario (LUMBER_LOOP.md §13: monsters fighting others, escapes, convert on abort)
BAG = 0x44ADC0DE                                         # the hatchet sits in this bag inside the backpack
# skirmish: the attacker 3 tiles east of the good tree's stand; escapes run ESCAPE_RUN (20) tiles, so west (the
# town wall lies east); the far tree beyond the attacker's aggro zone (AGGRO_R) from where it stood
FAR_TREE = {"x": 80, "y": 214, "z": 0, "graphic": "0x0CE0", "stand": [80, 213]}
FIGHTER, OTHER, ATTACKER = 0x0000F161, 0x0000A0A0, 0x0000BA75
FIGHTER_POS, OTHER_POS = (113, 204), (114, 204)          # 4 tiles from the good tree's stand: in flee range (8)
ATTACKER_POS = (113, 200)                                 # 3 tiles east of the good tree's stand
# break scenario
INITIAL_LOGS = 5                                          # logs carried from an earlier trip
BREAK_AFTER_S = 10.0                                      # agent-active seconds left before the break is due
# library scenario (docs/research/WORLD_LOCATIONS.md): a Witcher-style spot reached from the home rune
# library's tome (the landing nearest the grove) in the guild house, home by our runebook's "Logan's House"
TOME, RUNEBOOK = 0x546ACD06, 0x44ADB00C
LIB_START, TOME_POS = (163, 211), (163, 212)              # the home library, in the guild house 3 tiles from its landing
RUNE_POS = (40, 250)                                      # where the tome's rune "286" puts us
LIB_TREE = {"x": 40, "y": 253, "z": 0, "graphic": "0x0CE0", "stand": [40, 252]}
with open(f"{ROOT}/harness/testdata/escape_gumps.json", encoding="utf-8") as _f:
    _G = json.load(_f)
TOME_GUMP, BOOK_GUMP = _G["runetome_main_witcher_276"], _G["runebook_charges"]   # captured layouts
LOCKOUT_S = 2                                             # the travel lockout the simulated server reports
# tracking scenario (LUMBER_LOOP.md §13 "Tracking reds"): the Tracking gump as captured live (20261001_214649)
with open(f"{ROOT}/harness/testdata/tracking_gump.json", encoding="utf-8") as _f:
    TRACK_GUMP = json.load(_f)
TRACK_ID = 0xFE5C638B
TRACK_MODES = ("criminal players", "innocent players", "friendly players", "aggressive creatures",
               "passive creatures", "townsfolk", "all players", "all hostile players",
               "enemy players", "murderer players")
RED, RED_NAME = 0x0009E217, "Lord Red"                    # a murderer the hunt finds, never in view
RED_FAR, RED_NEAR = 130, 55                               # tiles from us at the two hits (react range 100; Bastet 10-03: 55)
# creature runs (LUMBER_LOOP.md §13 "Running from a creature"): a gazer (body 22, ranged) casts at us from 10
# tiles at the library spot; a war-mode creature stands by the nearest tree on Shelter
GAZER, GAZER_BODY, GAZER_DMG, GAZER_CAST_S = 0x0000CA5E, 22, 10, 2.5
# unseen_caster (live 2026-10-08, witcher_86): a gargoyle past the view range; its Flamestrike lands on us
CASTER, CASTER_BODY, CASTER_DMG, CASTER_OFF = 0x0000CA57, 4, 27, 26
# pacer (live 2026-10-08, witcher_336): a mounted archer keeps 10 tiles off as we run and shoots every 2.26 s; a shot
# landing while our recall casts disturbs it
ARCHER, ARCHER_BODY, ARCHER_DMG, ARCHER_DIST, ARCHER_S = 0x0000A7C3, 0x30, 12, 10, 2.26
# south of the gazer's zone (20 tiles from it)
LIB_FAR_TREE = {"x": 46, "y": 272, "z": 0, "graphic": "0x0CE0", "stand": [46, 271]}
# landing_escape (live 2026-10-05 Wintertop): a war-mode creature 6 tiles south of the library rune's landing,
# in view the moment we land; the grove (radius 2) lies 12 south of the landing, so the walk-away north ends
# farther from it than the landing and beyond AT_GROVE: the old code then set out for the home library again
LANDER, LANDER_POS = 0x0000A1A1, (40, 256)
LANDER_SPOT = {"area": {"center": [40, 262], "radius": 2}, "pvp": True}
# ghost_horse (live 2026-10-05, docs/NOTES.md "Our mount"): Outland Dan's bonded horse died with him and its ghost
# followed him home; a healer or a stable master revives it. Our pet's menu offers Release (cliloc 3006322)
HORSE, HORSE_BODY, MOUNT_ITEM = 0x0154FE11, 0xE4, 0x4816EF0E
PET_POPUP = (bytes.fromhex("bf0024001400020154fe1103") + bytes.fromhex("000f4a1700000000")      # 0 Animal Lore
             + bytes.fromhex("002ddf6a00010000") + bytes.fromhex("002ddf7200090000"))       # 1 Kill, 9 Release
WARY, WARY_POS = 0x0000BA76, (113, 201)                    # 2 tiles from the good tree, 13 from the start
WEST_TREE = {"x": 86, "y": 200, "z": 0, "graphic": "0x0CE0", "stand": [87, 200]}      # 13 steps west; good: 10
# leash (LUMBER_LOOP.md §13 "Run until it gives up", user 2026-10-07: run far enough and a monster rubber-bands
# back to its spawn): at the library spot a war-mode creature shows up 5 tiles north of the tree's stand at the
# first chop and walks after us a tile every LEASH_STEP_S (half our running pace) until LEASH_R tiles from its
# spawn, farther than one ESCAPE_RUN leg takes us (live, an orc caught up 3 s after a single walk-away): then it
# snaps back to its spawn (peace). The far tree lies south, outside its zone, and home is a recall
LEASHER, LEASH_SPAWN, LEASH_R, LEASH_STEP_S = 0x0000BA77, (40, 247), 25, 0.4
# red_aim (LUMBER_LOOP.md §13 "Blind waits"; live 2026-10-03, Bastet came into view during the chop's aim pause)
BASTET, RED_AIM_S, REACT_MAX_S = 0x0009BA57, 0.02, 0.5   # a red, in view this long after the chop's cursor
# (the aim is a script's ~0.1 s since 2026-10-04, humanize SCRIPT_MEDIAN; the live aim pause was 2.1 s)
# faction / precast (live 2026-10-06 witcher_66): a guildmate / a blue healing himself, then CALM_S later the foe
GUILDY, FOE, WAYPOST_MOB, CALM_S = 0x0050CE5C, 0x00447976, 0x000D8F4D, 2.0
# flee_aid (LUMBER_LOOP.md §13 "Healing on the run"): Outland Dan's potions in the pack (ctl status 2026-10-06), the red's
# hit (hits to PK_HITS, poisoned, paralyzed) PK_HURT_S after he comes into view; a heal potion gives HEAL_POT_HP
CURE_G, HEAL_G, REFRESH_G = 0x0F07, 0x0F0C, 0x0F0B
POTIONS = {0x44ADE001: CURE_G, 0x44ADE002: HEAL_G, 0x44ADE003: REFRESH_G}
PK_HURT_S, PK_HITS, HEAL_POT_HP = 0.3, 55, 30
# work_spell (LUMBER_LOOP.md §13 "Self care"): reagents in a bag; a cast's cursor comes SPELL_CAST_S after the request;
# Heal / Greater Heal give these hits (Magery 80.2: Heal 8-10, Greater Heal 32-40 by the wiki's per-100 rates)
SPELL_REGS, SPELL_CAST_S = 0x44ADF001, 0.3
SPELL_HP = {combat.spell_id("heal"): 9, combat.spell_id("greater heal"): 30}
# escape_heal (user 2026-10-11, after Dan's death at witcher_180: hits 63 -> 41 -> 24 -> 4 with 100 mana unused): at
# the library spot the red's first spells leave us at PK_HITS, a heal potion goes on the run, and HURT_AGAIN_S after it
# the next ones leave us at ESCAPE_HITS with the potion's clock running: a heal spell before the recall
ESCAPE_HITS, HURT_AGAIN_S = 40, 0.5
# guard_run / pk_island (user 2026-10-11: "run towards the nearest guard zone no matter how far away it is"): a red at
# our heels from the library spot; a learned guard point GUARD_RUN_DIST tiles south of the landing (past the old
# 250-tile cap), whose town's 500112 comes within GUARD_ZONE_R of it
GUARD_RUN_DIST, GUARD_ZONE_R = 270, 4
GUARD_PT = (RUNE_POS[0], RUNE_POS[1] + GUARD_RUN_DIST)
SIM_CAST_RECOVER_S = 1.0          # a cast request this soon after the last one: 502644, refused [INFERENCE: the length]
# every tree of the simulated world, whichever the scenario's spot lists (they stand far apart)
SIM_TREES = [(t["x"], t["y"]) for t in (GOOD_TREE, DRY_TREE, FAR_TREE, LIB_TREE, LIB_FAR_TREE, WEST_TREE)]


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def u16(v):
    return (v & 0xFFFF).to_bytes(2, "big")


def u32(v):
    return (v & 0xFFFFFFFF).to_bytes(4, "big")


def var(pid, body):
    return bytes([pid]) + u16(3 + len(body)) + body


def login_pkt(pos):
    body = u32(SELF) + bytes(4) + u32(0x190) + u32(pos[0]) + u32(pos[1]) + u32(0) + bytes([0x80])
    return b"\x1b" + body + bytes(42 - len(body))


def map_change(facet):
    """0xBF sub 8 as live (bf0006000800, 20261004_162411)."""
    return bytes.fromhex("bf00060008") + bytes([facet])


def status_pkt(name):
    """0x11 MobileStatus for us, the captured one (Hackworth, 20261003_213125) with our serial and name:
    the world model's self name keys the home (harness/home.py)."""
    pkt = bytearray(bytes.fromhex(next(h for _, h in CAP_WITCHER if h.startswith("11"))))
    pkt[3:7] = u32(SELF)
    pkt[7:37] = name.encode().ljust(30, b"\x00")
    return bytes(pkt)


def label_pkt(serial, name, text):
    """0x1C type 6: the server's answer to a single click (the click label), as live (Chase, 162411)."""
    return var(0x1C, u32(serial) + u16(0x190) + b"\x06" + u16(0x35) + u16(3)
               + name.encode().ljust(30, b"\x00") + text.encode() + b"\x00")


BOOK_PAGE3 = ("{ page 3 }{ button 125 14 2205 2205 0 2 0 }{ button 393 14 2206 2206 0 4 0 }"
              "{ button 130 65 2103 2104 1 0 14 }{ croppedtext 145 60 115 17 0 5 }")


def book_gump(charges=10, home_at=HOME_RUNE_POS):
    """Our runebook (as Outland Dan's, live 2026-10-21): the captured layout and texts with three runes, entry 0
    'Sim Woods' (BOOK_RUNE_POS), the default entry 1 'DTF Loot Chest' (GUILD_POS: the default doesn't land at
    home) and entry 2 "Logan's House" (`home_at`), drawn on page 3 like entry 0 on page 2 (its name, sextant lines,
    the set-default, recall and gate buttons 16-18); their sextant lines as the server prints them; `charges`."""
    lines = list(BOOK_GUMP["lines"])
    lines[1], lines[4] = str(charges), "Sim Woods"
    lines[6:10] = [*escape.tile_to_sextant(*BOOK_RUNE_POS), *escape.tile_to_sextant(*GUILD_POS)]
    lines += [GUILD_RUNE_NAME, HOME_RUNE_NAME, *escape.tile_to_sextant(*home_at)]      # 10, 11, 12, 13
    layout = BOOK_GUMP["layout"]
    assert BOOK_PAGE3 in layout and "{ croppedtext 145 90 115 17 0 5 }" in layout
    page3 = ("{ page 3 }{ button 125 14 2205 2205 0 2 0 }{ button 393 14 2206 2206 0 4 0 }"
             "{ button 130 65 2103 2104 1 0 14 }{ text 135 80 0 12 18 0 1 0 0 0 }{ text 135 95 0 13 18 0 1 0 0 0 }"
             "{ button 135 115 2437 2438 1 0 15 }{ button 160 20 2361 2361 1 0 16 }"
             "{ button 135 140 2271 2271 1 0 17 }{ button 205 140 2291 2291 1 0 18 }"
             "{ croppedtext 145 60 115 17 81 11 }")
    layout = (layout.replace("{ croppedtext 305 60 115 17 81 4 }", "{ croppedtext 305 60 115 17 81 10 }")
              .replace("{ croppedtext 145 90 115 17 0 5 }", "{ croppedtext 145 90 115 17 81 11 }")
              .replace(BOOK_PAGE3, page3))
    return layout, lines


def seed_pkt(token):
    return bytes.fromhex("bf001d0001") + u32(token) + bytes(20)


def self_at(x, y, d, flags=0x20):   # 0x20 V10 for the player (teleport anchor), facing d like a real server's
    return b"\x20" + u32(SELF) + u32(0x190) + b"\x01\x83\xea" + bytes([flags]) + u32(x) + u32(y) + b"\x00\x00" \
        + bytes([d]) + u32(0)


def poison_pkt(on):
    """0x17 health-bar flag for us, type 1 (poisoned), as Outlands sends it (session_20261003_170434:
    17000c0020f1270001000105 / ...0100)."""
    return b"\x17\x00\x0c" + u32(SELF) + b"\x00\x01\x00\x01" + bytes([5 if on else 0])


def mobile_pkt(serial, x, y):
    return b"\x20" + u32(serial) + u32(0x191) + b"\x07\x03\xf1\x02" + u32(x) + u32(y) + b"\x00\x00\x03" + u32(0)


def creature_pkt(serial, body, x, y, noto=3, flags=0x40):
    """0x20 MobileUpdate for a creature (Outlands layout, world/layouts.py): war mode by default."""
    return (b"\x20" + u32(serial) + u32(body) + bytes([noto]) + u16(0) + bytes([flags])
            + u32(x) + u32(y) + b"\x00\x00\x00" + u32(0))


def swing(attacker, defender):
    return b"\x2f\x00" + u32(attacker) + u32(defender)


def hits_pkt(hits, hits_max=100):
    """0xA1 UpdateHitpoints for us: Outlands shows damage only as a hits drop (docs/NOTES.md)."""
    return b"\xa1" + u32(SELF) + u16(hits_max) + u16(hits)


def effect_on_self(graphic, x, y):
    """0xC0 HuedEffect, Outlands 52-byte form (world/layouts.py), fixed on us (type 3) at (x, y):
    Magic Reflection taking a spell is 0x37B9 (live 2026-10-03 22:17:32)."""
    at = u32(x) + u32(y) + u32(0)
    return (b"\xc0\x03" + u32(SELF) + u32(SELF) + u32(graphic) + at + at + b"\x0a\x05" + u16(0) + b"\x01\x00"
            + u32(0) + u32(0))


def arrow_at_self(src, sx, sy, x, y):
    """0xC0 HuedEffect, Outlands 52-byte form, moving (type 0) from `src` at (sx, sy) to us at (x, y): an
    arrow, 0x0F42 (live 2026-10-08 11:45:19.594, a gloomwood hunter's)."""
    return (b"\xc0\x00" + u32(src) + u32(SELF) + u32(0x0F42) + u32(sx) + u32(sy) + u32(0) + u32(x) + u32(y) + u32(0)
            + b"\x0a\x05" + u16(0) + b"\x01\x00" + u32(0) + u32(0))


def equip(item, graphic, layer, parent=SELF, hue=0):
    return b"\x2e" + u32(item) + u32(graphic) + u32(0) + bytes([layer]) + u32(parent) + u16(hue)


def contained(serial, graphic, amount, container, x=50, y=60, hue=0):
    return b"\x25" + u32(serial) + u32(graphic) + b"\x00" + u16(amount) + u16(x) + u16(y) + b"\x00" \
        + u32(container) + u16(hue) + u32(0)


def pop_flush(x, y, pouch, hits=None, left=None):
    """A trapped pouch in our pack going off, as captured (20261004_113229 2:31): the sound on our tile,
    the five 0x36BD location explosions around it (RunUO MagicTrap), the pouch re-sent with hue 0; the
    owner's pop also takes a hit ("-1" over us, 0xA1) and says how many trapped pouches are left."""
    def boom(dx, dy, dz=0):
        at = u32(x + dx) + u32(y + dy) + u32(50 + dz)
        return b"\xc0\x02" + bytes(8) + u32(0x36BD) + at + at + b"\x0a\x0f\x00\x00\x01\x00" + bytes(8)
    pk = [b"\x54\x01\x03\x07\x00\x00" + u32(x) + u32(y) + u32(50)]
    pk += [boom(-1, 0), boom(1, 0), boom(0, -1), boom(0, 1), boom(1, 1, 11)]
    if hits is not None:
        pk = [player_says(SELF, "Hackworth", "-1"), hits_pkt(hits)] + pk
    if left is not None:
        pk.append(sys_text(f"You now have {left} trapped pouches remaining."))
    pk.append(contained(pouch, POUCH_G, 1, BACKPACK, x=40 + 10 * (POUCHES + SHELF_POUCHES).index(pouch), hue=0))
    return pk


def ground_item(serial, graphic, x, y, z):
    return b"\xf3\x00\x01\x00" + u32(serial) + u32(graphic) + b"\x00" + u16(1) + b"\x00\x00" \
        + u32(x) + u32(y) + u32(z) + b"\x00" + u16(0) + u32(0) + u16(0)


def delete(serial):
    return b"\x1d" + u32(serial)


def sys_text(text):
    return var(0x1C, u32(0xFFFFFFFF) + b"\xff\xff\x00" + u16(0x3B2) + u16(3)
               + b"System".ljust(30, b"\x00") + text.encode() + b"\x00")


def player_update(serial, x, y, noto=1, flags=0x20):
    """0x20 MobileUpdate (Outlands layout, as captured in 123206): a human with the player
    flag 0x20, notoriety 1 (a blue player; 6: a red); Owyn, staff: notoriety 3, flags 0x38."""
    return (b"\x20" + u32(serial) + u32(0x190) + bytes([noto]) + u16(0x83EA) + bytes([flags]) + u32(x) + u32(y)
            + b"\x00\x00\x02" + u32(0))


def player_says(serial, name, text, hue=0x3B2, kind=0):
    """0x1C speech from `serial`: type 0 (said; also the title lines under a click label) or 10 (spell words)."""
    return var(0x1C, u32(serial) + u16(0x190) + bytes([kind]) + u16(hue) + u16(3)
               + name.encode().ljust(30, b"\x00") + text.encode() + b"\x00")



def cliloc(number):
    return var(0xC1, u32(0xFFFFFFFF) + b"\xff\xff\x00" + u16(0x3B2) + u16(3) + u32(number)
               + b"System".ljust(30, b"\x00") + b"\x00\x00")


def cursor(cid, target_type=1):
    return b"\x6c" + bytes([target_type]) + u32(cid) + b"\x00" + bytes(20)


def gump(serial, gump_id, layout, lines=()):
    body = u32(serial) + u32(gump_id) + u32(50) + u32(50) + u16(len(layout)) + layout.encode()
    body += u16(len(lines)) + b"".join(u16(len(t.encode("utf-16-be"))) + t.encode("utf-16-be") for t in lines)
    return var(0xB0, body)


def buttons(ids):
    return "".join(f"{{ button 10 {20 * i} 2094 2095 1 0 {b} }}" for i, b in enumerate(ids))


def hunting_buff(on):
    """0xFF sub 8 / 9: the Tracking Hunting buff (icon 173) on / off self, as captured live
    (20261001_214649 at 21:47:30 / 21:48:11, our serial swapped in)."""
    if on:
        return bytes.fromhex("ff003900000008") + u32(SELF) + bytes.fromhex(
            "00ad11ac00020000000000010000000000000000000000000000000cadf5e333000010eff4000000000000000000")
    return bytes.fromhex("ff000d00000009") + u32(SELF) + bytes.fromhex("00ad")


def ward_buff(icon, on):
    """0xFF sub 8 / 9: a ward's buff (healing.WARDS icon) on / off self, laid out as the Hunting buff above, titled
    (live 2026-10-10 Magic Reflection / Reactive Armor came with an empty title and a cliloc; status names both)."""
    if not on:
        return bytes.fromhex("ff000d00000009") + u32(SELF) + u16(icon)
    body = (u32(8) + u32(SELF) + u16(icon) + u16(0x7559) + bytes.fromhex("000200000000") + u16(1) + bytes(12)
            + bytes.fromhex("0000000cadf5e333") + f"ward {icon}".encode() + b"\x00" + bytes(9))
    return b"\xff" + u16(3 + len(body)) + body


def arrow_set(arrow_id, serial, x, y, z, text):
    """0xFF sub 0x1A mode 0, the hunt's arrow (live: `ff 0034 0000001a 00 0000 00 03 0000 <serial> <x> <y>
    <z> "[Hunting] <name>"`)."""
    body = u32(0x1A) + b"\x00" + u16(arrow_id) + b"\x00\x03" + u16(0) + u32(serial) + u32(x) + u32(y) \
        + u32(z) + text.encode() + b"\x00"
    return b"\xff" + u16(3 + len(body)) + body


def arrow_cancel(arrow_id):
    return bytes.fromhex("ff000a0000001a01") + u16(arrow_id)


def skills_pkt(tracking, magery=0):
    """0x3A full skill list (type 0, ids 1-based, 0-terminated) with Tracking (38) at `tracking` tenths:
    0 for a character without the skill (the runner then never tries it); Magery (25) at `magery` (work_spell)."""
    mag = u16(25 + 1) + u16(magery) + u16(magery) + b"\x00" if magery else b""
    return var(0x3A, b"\x00" + mag + u16(38 + 1) + u16(tracking) + u16(tracking) + b"\x00" + u16(0))


def mana_pkt(mana, mana_max=100):
    """0xA2 UpdateMana for us."""
    return b"\xa2" + u32(SELF) + u16(mana_max) + u16(mana)


CAPTCHA_SUBMIT = 843        # random per captcha on the server (demo 594, live 843); never 594 here
# a real captured captcha layout (session 20260929_204225, accepted answer "326"),
# with the demo's submit button id swapped for CAPTCHA_SUBMIT
_cap_sample = next(s for s in json.load(open(os.path.join(ROOT, "harness", "data", "captcha_samples.json")))
                   if s["tag"] == "20260929_204225")
REAL_CAPTCHA_LAYOUT = _cap_sample["layout"].replace("{ button 222 248 247 249 1 0 594 }",
                                                    f"{{ button 222 248 247 249 1 0 {CAPTCHA_SUBMIT} }}")
REAL_CAPTCHA_ANSWER = "326"
# captcha-shaped but unreadable (no digit dots): the solver refuses it and the
# runner falls back to pause + beep
UNREADABLE_CAPTCHA_LAYOUT = ("{ resizepic 27 25 11571 391 278 }{ button 21 19 2094 2095 1 0 1 }"
                             "{ tilepic 84 150 572 }{ textentrylimited 163 251 40 20 2655 2 2 3 }"
                             f"{{ button 222 248 247 249 1 0 {CAPTCHA_SUBMIT} }}")
DECOY_LAYOUT = ("{ nomove }{ noclose }{ nodispose }{ noresize }{ page 0 }{ page 1 }"
                "{ croppedtext -324 -203 1 1 0 0 }{ croppedtext -393 -158 1 1 0 1 }")


class World:
    def __init__(self, scenario="home"):
        self.scenario = scenario          # "home" (the main run), "skirmish", "break", "library", "tracking",
        #                                   "gazer" (a ranged creature hits once), "wary" (an aggressive creature
        #                                   by a tree), "red_aim" (a red comes into view during the aim pause),
        #                                   "thief" (a blue walks up while we chop, then follows us),
        #                                   "pouch_pop" (a hidden thief sets our trapped pouch off) or
        #                                   "staff" (a vendor next to us, then an invulnerable player in view)
        self.scripted = scenario == "home"  # captchas, the passer-by's speech, the pickpocket
        self.library = scenario in ("library", "tracking", "gazer", "red_aim", "thief", "pouch_pop", "landing_monster",
                                    "ghost_horse", "faction", "precast", "flee_aid", "leash", "escape_heal", "pk_chase")
        #                                   the library spot (pvp), black pearls in the pack
        self.facet, self.pos = 0, list(HOME_RUNE_POS)   # every run starts in the house, on the home landing
        self.home_rune_pos = HOME_RUNE_POS               # where "Logan's House" lands (main: DOOR_RUNE_POS)
        self.facing = 0
        self.writer = None
        self.c2s = []
        self.c2s_t = []                                     # wall time each C2S packet arrived
        self.spoke_at = None
        self.cid = 0x58B00
        self.cursor_for = None
        self.gump_serial = 0x245000
        self.decoys = set()
        self.decoy_replies = 0
        self.captcha_shown = 0
        self.captcha_answers = 0
        self.captcha_open = None
        self.captcha_auto = False         # trip-1 captcha is solver-readable
        self.auto_answers = []            # the texts the agent's solver submitted
        self.pending_attempt = None       # the attempt's result, sent once the captcha is answered
        self.good_n = 0
        self.stacks = {}                  # log/board stacks in the pack: serial -> [graphic, amount, container]
        self.next_stack = 0x45000001
        self.stolen = 0
        self.chest_stack = None           # (serial, amount): the boards in the home chest
        self.stockpile = None             # {"boards": n, "adds": [stack serials], "gumps": set, "closed": n}: none
        self.home_forge = False           # a forge in the house (the mining runner smelts there; homes `forge`)
        self.pile_cursor = None           # the cursor id Add Items gave
        self.pouch_hue = {p: 38 for p in POUCHES}   # trapped pouches in the pack (hue 38 live, 0 gone off)
        self.pops = []                    # (pouch, time, 'us' | 'thief')
        self.stashed = []                 # (stack serial, amount, pouch) per drop of logs/boards into a pouch
        self.chest_items = []             # other items dropped into the chest (spent pouches): (serial, hue)
        self.chest_axes = {}              # hatchets lying in the chest: serial -> uses left
        self.chest_axes_locked = False    # hatchet_chest_refused: a hatchet lifted out of the chest won't drop
        self.chest_opens = 0              # the chest double-clicked (opened) within reach at home
        self.shelf_stock = None           # {"home": n, "guild": n} trapped pouches per shelf; None: no shelves
        self.book_charges = 10            # our runebook's charges as its gump shows them (resupply_book: 3)
        self.horse = None                 # our bonded horse off the mount: {"dead": bool}; None: no horse
        self.mounted = False              # riding it (the mount item on layer 0x19)
        self.mount_rested = 0             # times the guild house sent the ridden mount to rest
        self.mount_resting = False        # it rests now (no mount item); a recall out of the guild house returns it
        self.no_ride_home = False         # horse_follows: riding refused within 10 tiles of the home landing (live
        #                                   2026-10-08, the DTF guild house); the following horse comes along a recall out
        self.rest_off_landing = False     # landing_rests_mount: a ridden mount rests on any step off the library rune's
        #                                   landing within 30 tiles (live 2026-11-28 witcher_181: the escape's walk)
        self.horse_menus = 0              # context menus asked for on it
        self.horse_dclicks = []           # per double-click on it: was it a ghost then
        self.shelf_gumps = {}             # shelf gump serial -> "home" | "guild", open
        self.shelf_seen = False           # the guild house's shelves sent (in update range, facet 0)
        self.home_seen = False            # the house's items sent (in update range, facet 0)
        self.resupplies = []              # (shelf, pouches given) per Resupply press
        self.shelf_presses = []           # every button pressed on a shelf gump
        self.restock_cursor = None        # (cursor id, shelf) Restock gave
        self.restocks = []                # (shelf, targeted serial) per Restock answer
        self.shelf_pouches = []           # spent pouches the shelves took
        self.secured_tries = 0            # double-clicks on the shelf secured against us
        self.recalls_book = []            # recalls to our runebook's 'Sim Woods' rune
        self.recalls_guild = []           # recalls into the guild house by its default 'DTF Loot Chest'
        self.thief_pos = None             # thief: where the blue stands
        self.thief_at = []                # thief: every place he stepped next to us
        self.thief_followed = False       # thief: he came back next to us at the next stand
        self.converts_refused = 0         # log stacks targeted inside a live trapped pouch (never opened)
        self.lifted = None
        self.door_open = False
        self.open_door_reqs = 0
        self.drops_refused = 0
        self.harvested = 0
        self.good_left = GOOD_VISIT       # chops the trees with wood give before 'nothing nearby' (per visit)
        self.self_targets = []            # Smart Harvest answers: (our tile, the packet == the stock client's)
        self.location_answers = 0         # chop cursors answered with a location (per-tree targeting): none now
        self.nothing_near_at = []         # our tile at each 'nothing nearby'
        self.no_harvest_trees = set()     # no_harvest: trees in a no-harvest area (the server refuses within reach)
        self.no_harvest_at = []           # our tile at each refusal
        self.chopped = []                 # (tree tile, time) of every chop the server made
        self.doors_opened = 0
        self.containers_opened = []                          # 0x06 on the backpack (and the bag), in order
        self.gate_gumps = {}              # renounce-prompt serial -> buttons the agent/client replied
        self.attacker_pos = None          # skirmish: the creature that goes for the agent
        self.chase = False                # skirmish: the attacker follows the agent step for step
        self.leash_pos = None             # leash: the creature's tile while in view
        self.leash_chasing = False        # ... walking after us (leash_chase)
        self.leash_t = None               # ... when it snapped back to its spawn
        self.late_blast = False           # red_aim: a PK's Explosion goes off on us 0.4 s after the recall home lands
        self.attacker_swings = 0
        self.far_attempts = 0             # skirmish: harvest attempts at the far tree
        self.book_gumps, self.tome_gumps = set(), set()   # library scenario: gumps we sent
        self.recalls_out, self.recalls_home, self.tome_far = [], [], 0
        self.tome_seen = False
        self.home_disturbed = 1 if scenario == "red_aim" else 0   # the first recall home is disturbed
        self.lockout_due = False          # library: the first chop after a recall out meets the travel lockout
        self.lockouts = 0
        # tracking: the server's hunt (mode = index into TRACK_MODES; the proxy hasn't heard it yet)
        self.tracking = scenario == "tracking"
        self.hunt = {"mode": TRACK_MODES.index("passive creatures"), "on": False}
        self.track_gumps = set()
        self.track_c2s = []               # (time, what): skill uses ("use") and gump buttons (int)
        self.hunt_dropped_t = None        # when the recall out stopped the hunt
        self.arrow_id = 0
        self.red_hits = []                # (distance, sent while hunting murderers)
        # gazer: our hits (sent as 0xA1) and the creature's spell range in the simulation (12: what the runner
        # assumes; larger: it outranges the walk-away)
        self.hits = {"work_heal": 60, "work_spell": 50}.get(scenario, 100)
        self.gazer_pos, self.gazer_range = None, 12
        self.gazer_hits = []              # (time, our distance from it) per cast that hit
        self.reflect = False              # gazer_reflect: Magic Reflection is up and takes the next spell
        self.reflected = []               # (time, our distance from it) per spell Magic Reflection took
        self.hatchet_left = {HATCHET: HATCHET_USES}   # uses per hatchet we carry; a success spends one, 0 breaks it
        self.active_hatchet = HATCHET                 # the one double-clicked last
        self.loadout_hatchets = 0                     # hatchets the shelves' Resupply tops up to (the loadout's count)
        self.shelf_hatchets = {"home": 0, "guild": 0}   # fresh hatchets in each shelf's stock
        self.hatchet_clicks = []                      # (serial, uses) per single click on a hatchet
        self.broke = []                               # hatchets that broke
        self.lone = None                  # faction_lone: 'stay' / 'close' (lone_foe) instead of the faction scene
        self.unseen_caster = False        # unseen_caster: instead of the gazer, a caster past the view range strikes once
        self.caster_hits = []             # unseen_caster: times its Flamestrike landed
        self.archer = False               # pacer: instead of the gazer, an archer that keeps its distance
        self.archer_pos, self.archer_shots = None, []   # where it stands; times its shots landed
        self.cast_handles = []            # a home recall casting: its scheduled jump & co (a shot cancels them)
        self.disturbed = 0                # home recalls a shot disturbed
        self.wary_left_t = None           # wary: when the creature by the near tree left view
        self.wary_flags = 0x40            # wary: its 0x20 flags (war mode; 0: idle, idle_mob)
        self.wary_late = False            # zone_on_way: the creature isn't there at first; it shows up as we come
        self.wary_shown = False           # zone_on_way: it has come into view
        self.carried = []                 # convert_stacks: (log graphic, amount) stacks in the pack at login
        self.no_cursor_once = False       # convert_stacks: the first hatchet use at home brings no cursor
        self.door_seen = False            # the door and gates go out on facet 0 in update range, then again
        self.red_due = False              # red_aim: the red is on its way (RED_AIM_S after the chop's cursor)
        self.red_t = None                 # red_aim: when the red's 0x20 went out (faction/precast: the foe's tag / words)
        self.calm_t = None                # faction/precast: when the guildmate / the healer showed up
        self.foe_pos = None               # red_aim/faction/precast: where the foe stands (static)
        self.book_dists = []              # ... our distance to him at each runebook double-click
        self.vendor_t = None              # staff: when the vendor's 0x20 went out
        self.gm_t = None                  # staff: when the invulnerable player's 0x20 went out
        self.gm_says = False              # staff: a grey staff member (flag 0x10) who speaks, instead
        # flee_aid: our potions (serial -> [graphic, amount]), the red's hit, and what the runner used
        self.potions = ({s: [g, 5] for s, g in POTIONS.items()} if scenario in ("flee_aid", "work_heal")
                        else {0x44ADE002: [HEAL_G, 5]} if scenario == "escape_heal" else {})
        # work_heal / work_spell: Dan's potions and reagents sit in a bag
        self.potion_box = BAG if scenario in ("work_heal", "work_spell") else BACKPACK
        self.frozen, self.poisoned = False, scenario in ("work_heal", "work_spell")
        self.hurt_t = self.unfrozen_t = None
        self.hurt_again_t = None          # escape_heal: when the red's second spells left us at ESCAPE_HITS
        self.aid_clicks = []              # (time, "cure" | "heal" | "refresh" | "pouch", frozen then)
        # work_spell / wards / escape_heal: Magery 80.2 and mana 100 (Outland Dan), reagents (in the bag for
        # work_spell); the casts and their targets; the wards up on us (work_spell, escape_heal: both, from the start)
        self.magery = 802 if scenario in ("work_spell", "wards", "escape_heal") else 0
        self.mana = 100
        self.regs = ({SPELL_REGS + i: [g, 10] for i, g in enumerate(sorted(combat.REAGENTS))}
                     if scenario in ("work_spell", "wards", "escape_heal") else {})
        self.wards = set(healing.WARDS.values()) if scenario in ("work_spell", "escape_heal") else set()
        self.ward_casts = []              # (time, spell id, landed) per ward cast
        self.ward_cooldown = scenario == "wards"   # the first Magic Reflection meets its cooldown (live 2026-10-10)
        self.casts = []                   # (time, spell id) per cast request
        self.spell_cursor = None          # (cursor id, spell id) while a spell's cursor is up
        self.spells_landed = []           # (time, spell id) per spell answered with ourselves
        self.steps = []                   # (time, accepted) per walk request after the hit
        # pk_chase: the red keeps at our heels (our last tile) from his sighting until a recall jumps us away; the
        # guard zone (GUARD_PT, guard_run: set by the scenario) answers the step into it with 500112; "guards" said
        self.pk_chase = False
        self.chase_steps = 0              # our accepted steps while he chased
        self.guard_zone = None
        self.guard_entered = None         # (time, our tile) of the 500112
        self.guards_called = []           # (time, our tile) per "guards" said
        self.login_extra = []             # more login packets after the runebook (test_loop_mining: the pickaxe)

    # ---- where we are; the pack's wood and trapped pouches ----
    @property
    def at_home_landing(self):
        """At home on the landing: facet 0, within reach (2) of the home landing tile (the runner's come_home)."""
        return self.facet == 0 and self.cheb(HOME_RUNE_POS) <= 2

    @property
    def in_house(self):
        """In the house: facet 0, within home.HOME_R (6) of the home landing."""
        return self.facet == 0 and self.cheb(HOME_RUNE_POS) <= 6

    @property
    def logs(self):
        return sum(n for g, n, _ in self.stacks.values() if g == LOG_G)

    @property
    def pack_boards(self):
        return {s: n for s, (g, n, _) in self.stacks.items() if g == BOARD_G}

    def stack_pkt(self, serial):
        g, n, c = self.stacks[serial]
        return contained(serial, g, n, c)

    def add_wood(self, graphic, amount, container):
        """RunUO TryDropItem: onto the container's stack of the same graphic, else a new stack."""
        s = next((k for k, (g, _, c) in self.stacks.items() if g == graphic and c == container), None)
        if s is None:
            s, self.next_stack = self.next_stack, self.next_stack + 1
            self.stacks[s] = [graphic, 0, container]
        self.stacks[s][1] += amount
        return s

    def pouch_pkt(self, p):
        return contained(p, POUCH_G, 1, BACKPACK, x=40 + 10 * (POUCHES + SHELF_POUCHES).index(p),
                         hue=self.pouch_hue[p])

    def pouch_goes_off(self, p, by):
        """Our double-click on a live pouch ('us': a hit, back a moment later as hits regenerate, and the
        "remaining" line) or a thief's snoop."""
        self.pouch_hue[p] = 0
        self.pops.append((p, time.time(), by))
        if by == "us":
            left = sum(1 for h in self.pouch_hue.values() if h == 38)
            self.later(0.05, pop_flush(*self.pos, p, hits=self.hits - 1, left=left))
            # back as hits regenerate: the hits then (a heal potion may have come in between)
            asyncio.get_running_loop().call_later(1.5, lambda: self.send(hits_pkt(self.hits)))
        else:
            self.later(0.05, pop_flush(*self.pos, p))

    def steal(self):
        """The pickpocket takes STOLEN logs from the biggest log stack (in the trapped pouch, which never
        went off: Kataleon's case, docs/PLAN.md), unannounced."""
        s = max((k for k, (g, _, _) in self.stacks.items() if g == LOG_G), key=lambda k: self.stacks[k][1])
        self.stacks[s][1] -= STOLEN
        self.stolen += STOLEN
        self.send(self.stack_pkt(s))

    def send(self, pkt):
        self.writer.write(encode_packet(pkt, S2C_KEY))

    def later(self, delay, pkts):
        async def go():
            await asyncio.sleep(delay)
            for p in pkts:
                self.send(p)
            await self.writer.drain()
        asyncio.get_running_loop().create_task(go())

    def next_gump(self):
        self.gump_serial += 1
        return self.gump_serial

    def cheb(self, p):
        return max(abs(self.pos[0] - p[0]), abs(self.pos[1] - p[1]))

    def update_view(self):
        """On facet 0 the house's items come into view within the server's update range (18) and leave
        the client's beyond its view range (24, ClassicUO MAX_VIEW_RANGE), as the proxy's world
        model prunes them; so they are sent again on the way back. The library tome, the guild house's
        shelves, the town door and its gates the same way."""
        if self.facet != 0:
            return
        for flag, d, pkts in (("home_seen", self.cheb(HOME_RUNE_POS), self.home_item_pkts),
                              ("tome_seen", self.cheb(TOME_POS), lambda: [ground_item(TOME, 0x71AF, *TOME_POS, 0)]),
                              ("door_seen", self.cheb(DOOR), self.door_pkts),
                              ("shelf_seen", self.cheb(GUILD_SHELF_POS), self.guild_shelf_pkts)):
            if d <= 18 and not getattr(self, flag):
                setattr(self, flag, True)
                for p in pkts():
                    self.send(p)
            elif d > 24:
                setattr(self, flag, False)

    def home_item_pkts(self):
        """The house's chest, storage shelf, Resource Stockpile and forge (the scenario's), by the landing."""
        out = [ground_item(CHEST, 0x0E40, *CHEST_POS, 2)]                         # the secure chest
        if self.shelf_stock is not None:
            out.append(ground_item(HOUSE_SHELF, 0xAFC5, *HOUSE_SHELF_POS, 2))     # "storage shelf" (live)
        if self.stockpile is not None:
            out.append(ground_item(STOCKPILE, 0x59FA, *STOCKPILE_POS, 2))         # "a resource stockpile" (live)
        if self.home_forge:
            out.append(ground_item(HOME_FORGE, 0x0FB1, *HOME_FORGE_POS, 2))       # "forge" (live)
        return out

    def guild_shelf_pkts(self):
        if self.shelf_stock is None:
            return []
        return [ground_item(SECURED_SHELF, 0xDC38, *GUILD_SHELF_POS, 0),     # "spring storage shelf" (live)
                ground_item(GUILD_SHELF, 0xDC38, *GUILD_SHELF_POS, 0)]

    def shelf_gump(self, which):
        self.shelf_gumps[self.next_gump()] = which
        self.send(gump(self.gump_serial, 0xC0B1026D, SHELF_GUMP["layout"], SHELF_GUMP["lines"]))

    def resupply(self, which):
        """The loadout's trapped pouches and hatchets topped up from this shelf's stock, the server's lines as live."""
        need = max(0, LOADOUT_POUCHES - sum(1 for h in self.pouch_hue.values() if h == 38))
        give = min(need, self.shelf_stock[which])
        self.shelf_stock[which] -= give
        fresh = [s for s in SHELF_POUCHES if s not in self.pouch_hue][:give]
        for s in fresh:
            self.pouch_hue[s] = 38
            self.send(self.pouch_pkt(s))
        want_axes = max(0, self.loadout_hatchets - len(self.hatchet_left))
        axes = min(want_axes, self.shelf_hatchets[which])
        gone = set(self.broke) | {c for c, _ in self.chest_items}
        new = [s for s in SHELF_HATCHETS if s not in self.hatchet_left and s not in gone][:axes]
        for s in new:
            self.shelf_hatchets[which] -= 1
            self.hatchet_left[s] = HATCHET_USES
            self.send(contained(s, 0x0F44, 1, BACKPACK))
        self.resupplies.append((which, len(fresh)))
        if not need and not want_axes:                  # nothing wanted (live 2026-10-11: "resupplied (room): nothing")
            self.send(sys_text("Resupply complete."))
        elif not fresh and not new:
            self.send(sys_text("Unable to resupply: no items available."))
        elif len(fresh) < need:
            self.send(sys_text("No resupply: Trapped Pouch"))
        self.shelf_gump(which)

    def restock_target(self, which, f):
        """Restock's cursor answered (the user's routine: our backpack): the shelf takes every pouch in the pack,
        live trapped ones back into its stock, the spent ones as plain pouches; "N items were added." (live), the
        shelf's gump again."""
        self.restocks.append((which, f["serial"]))
        took = 0
        if f["serial"] == BACKPACK:
            for s in [s for s in self.pouch_hue if not any(c == s for _, _, c in self.stacks.values())]:
                if self.pouch_hue.pop(s) == 38:
                    self.shelf_stock[which] += 1
                else:
                    self.shelf_pouches.append(s)
                self.send(delete(s))
                took += 1
        self.send(sys_text(f"{took} items were added." if took else
                           "That container does not contain any items that may be added."))
        self.shelf_gump(which)

    def door_pkts(self):
        return [ground_item(0x40005CE3, 0x06AD, *DOOR, 0)] + [      # the town door (demo art), blue moongates
            ground_item(0x40006000 + i, 0x0F6C, gx, gy, 0) for i, (gx, gy) in enumerate(sorted(GATES))]

    def teleport(self, x, y):
        self.pos = [x, y]
        self.send(self_at(x, y, self.facing))
        self.update_view()

    def recall_to(self, dest, log):
        """Kal Ort Por, then the jump about 2.1 s later (live 2026-10-02/03). Out (the library's
        rune or our book's): the travel lockout comes; at the library rune a player chops nearby
        (crowding). Into the guild house (our book's default rune) or home: each rests a ridden mount (our
        house auto-stashes mounts like the guild house, user 2026-10-21)."""
        log.append(dest)
        self.send(sys_text("Kal Ort Por"))
        handles = [asyncio.get_running_loop().call_later(2.1, self.jump, *dest)]
        if log is self.recalls_guild:
            if self.mounted:                           # live: the guild house sends a ridden mount to rest
                asyncio.get_running_loop().call_later(2.15, self.mount_rests)
        elif log is not self.recalls_home:
            self.lockout_due = True
            if dest == RUNE_POS:
                self.later(2.3, [player_update(OTHER, LIB_TREE["x"] + 4, LIB_TREE["y"])])
            if dest == RUNE_POS and self.scenario == "landing_monster":   # one waits at the landing (live Wintertop)
                self.later(2.1, [creature_pkt(LANDER, 0x27, *LANDER_POS)])
            if self.tracking and self.hunt["on"]:      # the hunt stops on landing (simulated: live ones don't)
                asyncio.get_running_loop().call_later(2.2, self.drop_hunt)
            if self.mount_resting:                     # live: "Your mount returns." as we leave the guild house
                asyncio.get_running_loop().call_later(2.15, self.mount_returns)
            elif self.no_ride_home and self.horse is not None and not self.mounted:   # it follows us out
                asyncio.get_running_loop().call_later(2.2, self.send_horse)
        else:
            if self.mounted:                           # our house sends a ridden mount to rest too (user 2026-10-21)
                asyncio.get_running_loop().call_later(2.15, self.mount_rests)
            if self.chase:                             # a creature at our heels stays behind (a recall jumps)
                handles.append(asyncio.get_running_loop().call_later(2.1, self.attacker_left))
            if self.pk_chase:                          # ... and so does a chasing red
                handles.append(asyncio.get_running_loop().call_later(2.1, self.pk_left))
            if self.late_blast:                        # red_aim: the PK's Explosion goes off on us at home
                handles.append(asyncio.get_running_loop().call_later(2.5, self.blast))
            self.cast_handles = handles

    def jump(self, x, y):
        """The recall's cast completed (no shot can disturb it now): the jump."""
        self.cast_handles = []
        self.teleport(x, y)

    def blast(self):
        """A PK's Explosion detonating on us 0.4 s after the recall landed (live 2026-10-06 11:38:55): the effect on
        us, the explosion sound on our tile, -31; no pouch of ours goes off."""
        self.hits -= 31
        self.send(effect_on_self(0x36BD, *self.pos))
        self.send(b"\x54\x01\x03\x07\x00\x00" + u32(self.pos[0]) + u32(self.pos[1]) + u32(0))
        self.send(hits_pkt(self.hits))

    def attacker_left(self):
        self.chase, self.attacker_pos = False, None
        self.send(delete(ATTACKER))

    def mount_rests(self):
        """'Your mount finds a quiet place to rest safely.' (live 2026-10-05: into the DTF guild house by a
        recall; our house the same, user 2026-10-21): the mount item goes until we leave the house (the recall out)."""
        self.mounted, self.mount_resting, self.mount_rested = False, True, self.mount_rested + 1
        self.send(delete(MOUNT_ITEM))
        self.send(sys_text("Your mount finds a quiet place to rest safely."))

    def mount_returns(self):
        self.mounted, self.mount_resting = True, False
        self.send(equip(MOUNT_ITEM, 0x3EA1, 0x19))
        self.send(sys_text("Your mount returns."))

    def send_horse(self):
        """Our horse following us, a tile off (with the ghost flag, 0xBF sub 0x19, when it's dead); not while
        we ride it or it rests in a house."""
        if self.horse is None or self.mounted or self.mount_resting:
            return
        self.send(creature_pkt(HORSE, HORSE_BODY, self.pos[0] + 1, self.pos[1], noto=2, flags=0))
        if self.horse["dead"]:
            self.send(bytes.fromhex("bf000b001900") + u32(HORSE) + b"\x01")

    def stockpile_gump(self):
        """The Resource Stockpile's menu (a fresh serial each time, as live), the board count on its line."""
        self.stockpile["gumps"].add(self.next_gump())
        self.send(gump(self.gump_serial, STOCKPILE_GUMP, STOCKPILE_LAYOUT,
                       ["Guide", "Resource Stockpile", str(self.stockpile["boards"]), "Settings"]))

    def stockpile_target(self, f):
        """Add Items' cursor answered: a board stack in the pack goes in, or every board stack in a targeted
        pouch ("You add N item(s) ...", live 2026-10-05; the stacks deleted, the menu again); anything else, or
        ourselves, is refused here."""
        s = f["serial"]
        if f["target_type"] == 0 and s in self.pouch_hue:
            inside = [b for b, (g, _, c) in self.stacks.items() if g == BOARD_G and c == s]
        elif f["target_type"] == 0 and s in self.stacks and self.stacks[s][0] == BOARD_G:
            inside = [s]
        else:
            inside = []
        if inside:
            for b in inside:
                self.stockpile["boards"] += self.stacks.pop(b)[1]
                self.send(delete(b))
            self.stockpile["adds"].append(s)
            self.send(sys_text(f"You add {len(inside)} item(s) to the Resource Stockpile."))
        else:
            self.stockpile["refused"].append(s)
            self.send(sys_text("You cannot add that to the Resource Stockpile."))
        self.stockpile_gump()

    def field_mobiles(self):
        """Mobiles standing in the field, sent at login (12 tiles west of the home landing, in view):
        skirmish's 'great hart' in war mode fighting a player (knowledge #89), wary's war-mode creature
        by the near tree (until it has wandered off)."""
        if self.scenario == "skirmish":
            self.send(creature_pkt(FIGHTER, 0xEA, *FIGHTER_POS))
            self.send(player_update(OTHER, *OTHER_POS))
        if self.scenario == "wary" and self.wary_left_t is None and (not self.wary_late or self.wary_shown):
            self.send(creature_pkt(WARY, 0x27, *WARY_POS, flags=self.wary_flags))

    # ---- tracking (live 20261001_214649: docs/NOTES.md "Tracking") ----
    def tracking_gump(self):
        """The server (re)sends the Tracking gump; its Begin/Stop text follows the hunt."""
        self.track_gumps.add(self.next_gump())
        on = self.hunt["on"]
        self.send(gump(self.gump_serial, TRACK_ID, TRACK_GUMP["layout_hunting" if on else "layout_idle"],
                       TRACK_GUMP["lines_hunting" if on else "lines_idle"]))

    def hunt_switch(self, on):
        self.hunt["on"] = on
        self.send(player_says(SELF, "Hackworth", "You begin hunting." if on else "You stop hunting."))
        self.send(hunting_buff(on))

    def drop_hunt(self):
        self.hunt_dropped_t = time.time()
        self.hunt_switch(False)

    def red_hit(self, dist):
        """A Tracking hit on the red `dist` tiles east of us, never sent as a mobile: the
        "Now tracking" line, the old arrow cancelled, the new one set (live order). Only a
        hunt on murderers finds him."""
        murderers = self.hunt["on"] and TRACK_MODES[self.hunt["mode"]] == "murderer players"
        self.red_hits.append((dist, murderers))
        if not murderers:
            return
        pk = [sys_text(f"Now tracking: {RED_NAME} ({dist} spaces to target)")]
        if self.arrow_id:
            pk.append(arrow_cancel(self.arrow_id - 1))
        pk.append(arrow_set(self.arrow_id, RED, self.pos[0] + dist, self.pos[1], 0, f"[Hunting] {RED_NAME}"))
        self.arrow_id += 1
        self.later(0.2, pk)

    # ---- harvest ----
    def smart_harvest(self):
        """The hatchet's cursor answered with ourselves (Smart Harvest): the server chops the
        nearest tree with wood within SIM_RANGE of us (the dry tree never has any; the others
        share good_left chops per visit), else says nothing nearby has wood: the system line,
        then our own overhead line (capture 20261001_214649), and the wood regrows for the
        next visit. The first two attempts of the scripted run raise the real captcha first
        and answer after the solve (the capture's 23:20 attempt: captcha, then 'nothing nearby')."""
        if self.lockout_due:
            self.lockout_due = False
            self.lockouts += 1
            self.later(0.3, [sys_text(f"You have recently traveled and must wait {LOCKOUT_S} seconds "
                                      "before you may begin harvesting.")])
            return
        if self.scenario == "thief" and self.thief_pos is not None and not self.thief_followed \
                and self.cheb(self.thief_pos) > 2:      # he follows us to the next stand
            self.thief_followed = True
            asyncio.get_running_loop().call_later(0.2, self.thief_appears)
        self.decoys.add(self.next_gump())
        self.send(gump(self.gump_serial, 0x50000000 + self.gump_serial, DECOY_LAYOUT,
                       ["Captcha", "Guide", "Type the Value", "Click when complete"]))
        if any(self.cheb(t) <= SIM_RANGE for t in self.no_harvest_trees):   # live 2026-10-13 witcher_26
            self.no_harvest_at.append(tuple(self.pos))
            self.later(0.3, [sys_text("Harvesting is not allowed in this area.")])
            return
        near = sorted((self.cheb(t), t) for t in SIM_TREES
                      if t != (DRY_TREE["x"], DRY_TREE["y"]) and self.cheb(t) <= SIM_RANGE)
        if near and self.good_left > 0:
            tree = near[0][1]
            self.good_left -= 1
            self.chopped.append((tree, time.time()))
            if self.scenario == "wards" and len(self.chopped) == 3:   # a hit used up the Reactive Armor
                self.wards.discard(healing.WARDS[combat.spell_id("reactive armor")])
                self.send(ward_buff(healing.WARDS[combat.spell_id("reactive armor")], False))
            if tree == (FAR_TREE["x"], FAR_TREE["y"]):
                self.far_attempts += 1
            then = self.result
        else:
            then = self.nothing_near
        if self.scripted and self.captcha_shown < 2:
            self.captcha_shown += 1
            self.captcha_open = self.next_gump()
            self.captcha_auto = self.captcha_shown == 1     # the first: auto-solved; the second: fallback
            lay = REAL_CAPTCHA_LAYOUT if self.captcha_auto else UNREADABLE_CAPTCHA_LAYOUT
            self.send(gump(self.captcha_open, 0x00000001, lay, ["Guide", "Captcha", "", "Type The Value"]))
            self.pending_attempt = then
            return
        then()

    def nothing_near(self):
        self.nothing_near_at.append(tuple(self.pos))
        if self.good_left == 0:                          # out of wood; regrown for the next visit
            self.good_left = GOOD_VISIT
            if self.scripted and not self.stolen:
                # main: a pickpocket lifts part of the logs out of the trapped pouch, unannounced, once no chop
                # is in flight (a grab landing with a chop's logs would hide in its count; until 2026-12-14 the
                # speech hold kept the runner idle around it)
                asyncio.get_running_loop().call_later(1.0, self.steal)
        self.later(0.3, [sys_text(NOTHING_NEAR[0]), player_says(SELF, "Hackworth", NOTHING_NEAR[1])])

    def result(self):
        self.good_n += 1
        if self.scenario == "wary" and self.good_n == 1:   # the creature by the near tree wanders off
            self.wary_left_t = time.time() + 0.3
            # it walks off out of view (its last tile far from our routes), then is gone
            self.later(0.3, [creature_pkt(WARY, 0x27, WARY_POS[0], WARY_POS[1] + 60, flags=self.wary_flags),
                             delete(WARY)])
        if self.tracking and self.good_n in (2, 4):   # mid-chop: the hunt finds the red far, then near
            self.red_hit(RED_FAR if self.good_n == 2 else RED_NEAR)
        if self.good_n % 2 == 1:
            self.later(0.3, [cliloc(500495)])
            return
        s = self.add_wood(LOG_G, LOGS_PER_SUCCESS, BACKPACK)     # new logs lie in the pack (AddToBackpack)
        self.harvested += LOGS_PER_SUCCESS
        self.later(0.3, [self.stack_pkt(s), sys_text("You chop some logs and put them in your backpack.")])
        h = self.active_hatchet
        if h in self.hatchet_left:                    # a success spends a use; the last one breaks it (live 21:36:09)
            self.hatchet_left[h] -= 1
            if self.hatchet_left[h] <= 0:
                del self.hatchet_left[h]
                self.broke.append(h)
                self.later(0.3, [delete(h), cliloc(500499)])
        if not self.scripted:
            if self.scenario == "skirmish" and self.good_n == 2:      # a creature goes for the agent
                asyncio.get_running_loop().call_later(0.5, self.attacker_appears, ATTACKER_POS, False)
            elif self.scenario == "skirmish" and self.good_n == 4:    # ... and later hunts it down
                asyncio.get_running_loop().call_later(0.5, self.attacker_appears, None, True)
            elif getattr(self, "chaser", False) and self.good_n == 2:  # a creature hunts us at a far spot
                asyncio.get_running_loop().call_later(0.5, self.attacker_appears, None, True)
                # ... and a pickpocket's grab lands in the same moment (live 2026-10-03: 10 mandrake
                # root gone 75 ms after the thief's flag change; the run fled before booking it)
                self.later(0.5, [delete(0x44ADB0FF)])
            elif self.scenario == "gazer" and self.good_n == 2 and self.gazer_pos is None:
                asyncio.get_running_loop().call_later(0.5, self.caster_leaves if self.unseen_caster
                                                      else self.archer_appears if self.archer else self.gazer_appears)
            elif self.scenario == "staff" and self.good_n == 2:     # a vendor steps next to us: nothing
                self.vendor_t = time.time() + 0.3
                self.later(0.3, [mobile_pkt(VENDOR_NEAR, self.pos[0] + 1, self.pos[1])])
            elif self.scenario == "staff" and self.good_n == 4 and self.gm_says == "afk":
                # hidden / unmarked GM asks Secretman's AFK check questions (no on-sight staff marks)
                self.gm_t = time.time() + 0.5
                self.later(0.5, [player_says(HIDDEN, "Secretman",
                                             "Could you both spin around for me at the same time please", hue=0x35)])
                self.later(3.0, [player_says(HIDDEN, "Secretman", "what script are you using?", hue=0x35)])
            elif self.scenario == "staff" and self.good_n == 4 and self.gm_says:   # grey staff like Owyn, who speaks
                self.gm_t = time.time() + 0.5
                self.later(0.5, [player_update(GM_SEEN, self.pos[0] + 5, self.pos[1], noto=3, flags=0x38)])
                self.later(2.5, [player_says(GM_SEEN, "Owyn", STAFF_LINE, hue=0x5B)])
            elif self.scenario == "staff" and self.good_n == 4:     # an invulnerable player comes into view
                self.gm_t = time.time() + 0.5                      # (its robe first: worn when it shows)
                self.later(0.5, [equip(GM_ROBE, 0x204F, 0x16, GM_SEEN, 0x0481),
                                 player_update(GM_SEEN, self.pos[0] + 5, self.pos[1], noto=7)])
            return
        if self.good_n == 2:                 # a player walks up (3 tiles: outside the steal guard) and speaks:
            self.spoke_at = time.time() + 1.0                     # nothing holds (no speech check since 2026-12-14)
            self.later(0.5, [player_update(PASSERBY, self.pos[0] + 3, self.pos[1])])
            self.later(1.0, [player_says(PASSERBY, "Vorn", GREETING)])
            # someone the client can't see speaks: no staff mark in view, so nothing either
            self.later(2.0, [player_says(HIDDEN, "Ann", "what are you up to?")])
            self.later(12.0, [delete(PASSERBY)])                    # he walks on

    def thief_appears(self):
        """thief: Caputo Wood (a blue, live 2026-10-03) steps next to us."""
        self.thief_pos = (self.pos[0] + 1, self.pos[1])
        self.thief_at.append(self.thief_pos)
        self.send(player_update(THIEF, *self.thief_pos))

    def attacker_appears(self, pos, chase):
        """The attacker comes into view at pos (None: next to the agent, then at its heels)."""
        self.attacker_pos = pos or (self.pos[0] + 1, self.pos[1])
        self.chase = chase
        self.send(creature_pkt(ATTACKER, 0x27, *self.attacker_pos))

    async def leash_chase(self):
        """leash: a step toward us every LEASH_STEP_S (half our running pace), whether we move or not, until
        LEASH_R tiles from its spawn: then it snaps back there in peace mode and stays (the user's live
        observation, 2026-10-07; RunUO-style leash [INFERENCE]). Next to us it just stands."""
        while self.leash_chasing and not self.writer.is_closing():
            await asyncio.sleep(LEASH_STEP_S)
            if self.facet != 0:
                return
            x, y = self.leash_pos
            nxt = (x + (self.pos[0] > x) - (self.pos[0] < x), y + (self.pos[1] > y) - (self.pos[1] < y))
            if nxt == tuple(self.pos):
                continue
            if max(abs(nxt[0] - LEASH_SPAWN[0]), abs(nxt[1] - LEASH_SPAWN[1])) >= LEASH_R:
                self.leash_pos, self.leash_chasing, self.leash_t = LEASH_SPAWN, False, time.time()
                self.send(creature_pkt(LEASHER, 0x27, *LEASH_SPAWN, flags=0))
                return
            self.leash_pos = nxt
            self.send(creature_pkt(LEASHER, 0x27, *nxt))

    def red_appears(self):
        """red_aim: a red player comes into view 8 tiles east (Bastet, live 2026-10-03: 10 spaces)."""
        self.red_t = time.time()
        self.foe_pos = (self.pos[0] + 8, self.pos[1])
        self.send(player_update(BASTET, *self.foe_pos, noto=6))

    def pk_attacks(self):
        """flee_aid: the red comes into view (red_appears), PK_HURT_S later his spells land: hits to PK_HITS
        (0xA1), poisoned (0x17 for us) and paralyzed (our 0x20 with flag 0x01: 0x21); steps are refused
        until a trapped pouch of ours goes off."""
        self.red_appears()
        asyncio.get_running_loop().call_later(PK_HURT_S, self.pk_hurts)

    def pk_hurts(self):
        self.hurt_t, self.hits, self.poisoned, self.frozen = time.time(), PK_HITS, True, True
        self.send(hits_pkt(self.hits))
        self.send(poison_pkt(True))
        self.send(self_at(*self.pos, self.facing, flags=0x21))

    def pk_strikes(self):
        """escape_heal: the red comes into view (red_appears), PK_HURT_S later his spells leave us at PK_HITS (no
        poison, no paralysis); our heal potion's drink brings his next ones (drink, hurt_again)."""
        self.red_appears()

        def hurt():
            self.hurt_t, self.hits = time.time(), PK_HITS
            self.send(hits_pkt(self.hits))
        asyncio.get_running_loop().call_later(PK_HURT_S, hurt)

    def hurt_again(self):
        self.hurt_again_t, self.hits = time.time(), ESCAPE_HITS
        self.send(hits_pkt(self.hits))

    def pk_chases(self):
        """pk_chase: the red comes into view (red_appears) and from then on stands on the tile we step off, at our
        heels (the 16:43 run: Jimii Hendrix kept within 18 tiles for a minute); no damage."""
        self.red_appears()
        self.pk_chase = True

    def pk_left(self):
        self.pk_chase, self.foe_pos = False, None
        self.send(delete(BASTET))

    def unfreeze(self):
        """Our 0x20 without the frozen flag: steps are taken again."""
        self.frozen, self.unfrozen_t = False, time.time()
        self.send(self_at(*self.pos, self.facing))

    def drink(self, serial):
        """A potion double-clicked [INFERENCE: RunUO BasePotion]: cure clears the poison, heal (not while
        poisoned: RunUO BaseHealPotion, cliloc 1005000) gives HEAL_POT_HP; one less in the stack when it worked."""
        g, n = self.potions[serial]
        kind = {CURE_G: "cure", HEAL_G: "heal", REFRESH_G: "refresh"}[g]
        self.aid_clicks.append((time.time(), kind, self.frozen))
        if kind == "cure" and self.poisoned:
            self.poisoned = False
            self.send(poison_pkt(False))
        elif kind == "heal" and not self.poisoned and self.hits < 100:
            self.hits = min(100, self.hits + HEAL_POT_HP)
            self.send(hits_pkt(self.hits))
            if self.scenario == "escape_heal" and self.hurt_again_t is None:   # his next spells, the clock running
                self.hurt_again_t = -1.0
                asyncio.get_running_loop().call_later(HURT_AGAIN_S, self.hurt_again)
        elif kind == "heal":
            self.send(cliloc(1005000))                  # "You can not heal yourself in your current state."
            return
        elif kind == "cure":
            return
        self.potions[serial][1] = n - 1
        self.send(contained(serial, g, n - 1, self.potion_box) if n > 1 else delete(serial))

    def cast_spell(self, sid):
        """A cast request (0xFF sub 4): the spell's target cursor SPELL_CAST_S later [INFERENCE: RunUO casts the
        spell, then sends its target]; a ward (healing.WARDS) lands then without one (ward_lands)."""
        self.casts.append((time.time(), sid))
        if sid in healing.WARDS:
            if len(self.casts) > 1 and self.casts[-1][0] - self.casts[-2][0] < SIM_CAST_RECOVER_S:
                self.ward_casts.append((time.time(), sid, False))    # live 2026-10-10 15:34:35, back to back
                self.send(cliloc(502644))                             # "You have not yet recovered from casting a spell."
                return
            asyncio.get_running_loop().call_later(SPELL_CAST_S, self.ward_lands, sid)
            return
        self.cid += 1
        cid = self.cid

        def up():
            self.spell_cursor = (cid, sid)
            self.send(cursor(cid, 0))
        asyncio.get_running_loop().call_later(SPELL_CAST_S, up)

    def spend(self, sid):
        """The spell's mana and one of each of its reagents (combat.SPELL_REAGENTS)."""
        self.mana -= combat.spell_mana(sid)
        self.send(mana_pkt(self.mana))
        for g in combat.SPELL_REAGENTS[sid]:
            s = next(s for s, (rg, _) in self.regs.items() if rg == g)
            self.regs[s][1] -= 1
            self.send(contained(s, g, self.regs[s][1], self.potion_box))

    def ward_lands(self, sid):
        """A ward cast: up already, the server's refusal at no cost (live 2026-10-03); wards' first Magic Reflection
        meets the cooldown left from a reflect, refused at no cost (live 2026-10-10 13:59:15); else spent and its
        buff on us."""
        icon = healing.WARDS[sid]
        cooling = self.ward_cooldown and sid == combat.spell_id("magic reflection")
        landed = icon not in self.wards and not cooling
        self.ward_casts.append((time.time(), sid, landed))
        if cooling:
            self.ward_cooldown = False
            self.send(sys_text("You must wait another 2 seconds before you may cast that again."))
            return
        if not landed:
            self.send(sys_text("That spell is already currently in effect."))
            return
        self.spend(sid)
        self.wards.add(icon)
        self.send(ward_buff(icon, True))

    def spell_lands(self, sid):
        """The cursor answered with ourselves: its mana and reagents spent (spend), then Cure clears the poison,
        Heal / Greater Heal give SPELL_HP (nothing while poisoned: RunUO, cliloc 1005000)."""
        self.spells_landed.append((time.time(), sid))
        self.spend(sid)
        if sid == combat.spell_id("cure"):
            self.poisoned = False
            self.send(poison_pkt(False))
        elif self.poisoned:
            self.send(cliloc(1005000))
        else:
            self.hits = min(100, self.hits + SPELL_HP[sid])
            self.send(hits_pkt(self.hits))

    def faction_appears(self):
        """faction (live 2026-10-06 witcher_66): our own guild tag; a guildmate whose guild is in a faction
        (his tag "[Cambria]", ours none: we don't take part), 4 tiles off; the faction waypost marker
        "FACTION WP 17" 9 tiles off. CALM_S later a Cambria faction player of another guild 10 tiles off
        (Bee Loga: still blue). The title lines come as the server's answer to the client's click on sight."""
        if self.lone is not None:
            self.lone_foe()
            return
        x, y = self.pos
        self.calm_t = time.time()
        self.send(player_says(SELF, CHAR_NAME, "[Farm Around Find Out, DTF]", hue=690))
        self.send(player_update(GUILDY, x + 4, y))
        self.send(player_says(GUILDY, "Proud Momma", "Banner Captain [Cambria]", hue=50))
        self.send(player_says(GUILDY, "Proud Momma", "[Proud Momma, DTF]", hue=690))
        self.send(mobile_pkt(WAYPOST_MOB, x - 9, y))
        self.send(label_pkt(WAYPOST_MOB, "FACTION WP 17", "FACTION WP 17"))
        asyncio.get_running_loop().call_later(CALM_S, self.foe_tagged)

    def foe_tagged(self):
        x, y = self.pos
        self.foe_pos = (x + 10, y)
        self.send(player_update(FOE, *self.foe_pos))
        self.red_t = time.time()
        self.send(player_says(FOE, "Bee Loga", "Elite Mercenary [Cambria]", hue=50))
        self.send(player_says(FOE, "Bee Loga", "[Officer, LoK]", hue=690))

    def lone_foe(self):
        """faction_lone (user 2026-10-09: 8 recalls from lone faction-tagged blues at 12-18 tiles, none attacked): no
        guildmate, no waypost; a Cambria-tagged blue 16 tiles off. lone 'stay': he stays there; 'close': 2 s later he
        stands 3 tiles nearer (13 off: still beyond FACTION_NEAR)."""
        x, y = self.pos
        self.calm_t = self.red_t = time.time()
        self.foe_pos = (x + 16, y)
        self.send(player_update(FOE, *self.foe_pos))
        self.send(player_says(FOE, "Bee Loga", "Elite Mercenary [Cambria]", hue=50))
        if self.lone == "close":
            def nearer():
                self.foe_pos = (self.foe_pos[0] - 3, self.foe_pos[1])
                self.send(player_update(FOE, *self.foe_pos))
            asyncio.get_running_loop().call_later(2.0, nearer)

    def precast_appears(self):
        """precast (live 2026-10-06 witcher_66: "Vas Ort Flam" 5.2 s before the attack): a blue healing
        himself 6 tiles off ("In Vas Mani", not harmful), then CALM_S later a blue 5 tiles off says
        Explosion's words. Neither carries a tag."""
        x, y = self.pos
        self.calm_t = time.time()
        self.send(player_update(GUILDY, x + 6, y))
        self.send(player_says(GUILDY, "Healer", "In Vas Mani", hue=690, kind=10))
        asyncio.get_running_loop().call_later(CALM_S, self.foe_casts)

    def foe_casts(self):
        x, y = self.pos
        self.foe_pos = (x + 5, y)
        self.send(player_update(FOE, *self.foe_pos))
        self.red_t = time.time()
        self.send(player_says(FOE, "Bee Loga", "Vas Ort Flam", hue=690, kind=10))

    def gazer_appears(self):
        """A gazer comes into view 10 tiles west of us, not in war mode (its aggression unknown to
        the runner), and casts at us every GAZER_CAST_S while we're within its range (no line of sight)."""
        self.gazer_pos = (self.pos[0] - 10, self.pos[1])
        self.send(creature_pkt(GAZER, GAZER_BODY, *self.gazer_pos, flags=0))
        asyncio.get_running_loop().create_task(self.gazer_casts())

    def caster_leaves(self):
        """unseen_caster (live 2026-10-08, witcher_86): a gargoyle CASTER_OFF tiles west, past the client's view range
        (24 here, 18 live), shows and is pruned at once (an S2C 0xC8 view range prunes, World.ProcessDeletes); 1.0 s
        later its Flamestrike lands: the 0xC0 0x3709 on us and CASTER_DMG off our hits."""
        self.gazer_pos = (self.pos[0] - CASTER_OFF, self.pos[1])
        self.send(creature_pkt(CASTER, CASTER_BODY, *self.gazer_pos, flags=0))
        self.send(bytes([0xC8, 24]))
        asyncio.get_running_loop().call_later(1.0, self.caster_strikes)

    def caster_strikes(self):
        self.hits -= CASTER_DMG
        self.caster_hits.append(time.time())
        self.send(effect_on_self(0x3709, *self.pos))
        self.send(hits_pkt(self.hits))

    def archer_appears(self):
        """pacer: an archer comes into view ARCHER_DIST tiles west of us in war mode and shoots every ARCHER_S."""
        self.gazer_pos = self.archer_pos = (self.pos[0] - ARCHER_DIST, self.pos[1])
        self.send(creature_pkt(ARCHER, ARCHER_BODY, *self.archer_pos))
        asyncio.get_running_loop().create_task(self.archer_shoots())

    async def archer_shoots(self):
        """It keeps ARCHER_DIST tiles off however far we run (mounted, live 2026-10-08): before each shot it stands
        that far west of us again. A shot landing while a home recall casts disturbs it (cliloc 500641, the jump
        cancelled). It stops once we are home (out of its reach)."""
        await asyncio.sleep(0.8)
        while not self.writer.is_closing() and self.facet == 0 and self.cheb(self.archer_pos) <= 40:
            self.archer_pos = (self.pos[0] - ARCHER_DIST, self.pos[1])
            self.send(creature_pkt(ARCHER, ARCHER_BODY, *self.archer_pos))
            self.hits -= ARCHER_DMG
            self.archer_shots.append(time.time())
            self.send(arrow_at_self(ARCHER, *self.archer_pos, *self.pos))
            self.send(hits_pkt(self.hits))
            if self.cast_handles:
                for h in self.cast_handles:
                    h.cancel()
                self.cast_handles = []
                self.disturbed += 1
                self.send(cliloc(500641))
            await self.writer.drain()
            await asyncio.sleep(ARCHER_S)

    async def gazer_casts(self):
        await asyncio.sleep(0.8)
        while not self.writer.is_closing():
            d = self.cheb(self.gazer_pos)
            if d <= self.gazer_range and self.reflect:
                # Magic Reflection takes it (live 22:17:32.136): the System line and 0x37B9 on us, no 0xA1
                self.reflect = False
                self.reflected.append((time.time(), d))
                self.send(sys_text("Magic reflect removed."))
                self.send(effect_on_self(0x37B9, *self.pos))
                await self.writer.drain()
            elif d <= self.gazer_range and self.hits > GAZER_DMG:
                self.hits -= GAZER_DMG
                self.gazer_hits.append((time.time(), d))
                self.send(hits_pkt(self.hits))
                await self.writer.drain()
            await asyncio.sleep(GAZER_CAST_S)

    def convert(self, serial):
        """The log stack targeted, wherever it lies (in the opened pouch), becomes boards in the same
        container [INFERENCE: RunUO ScissorHelper]; a trapped pouch that never went off can't be seen
        into, so its logs can't be targeted (refused)."""
        if serial not in self.stacks or self.stacks[serial][0] not in range(0x1BDD, 0x1BE3):
            return
        g, n, c = self.stacks.pop(serial)
        if self.pouch_hue.get(c) == 38:
            self.stacks[serial] = [g, n, c]
            self.converts_refused += 1
            return
        b = self.add_wood(BOARD_G, n, c)
        self.later(0.2, [delete(serial), self.stack_pkt(b), sys_text("You shape the logs into boards.")])

    # ---- packets ----
    def on_packet(self, p):
        self.c2s.append(p)
        self.c2s_t.append(time.time())
        pid = p[0]
        if pid == 0x02 and self.hurt_t is not None:
            self.steps.append((time.time(), not self.frozen))
        if pid == 0x02 and self.frozen:                  # paralyzed: "You are frozen and can not move." (RunUO 500111)
            self.send(b"\x21" + bytes([p[2]]) + u32(self.pos[0]) + u32(self.pos[1]) + bytes([self.facing]) + u32(0))
            self.send(cliloc(500111))
        elif pid == 0x02:
            seq, d = p[2], p[1] & 7
            if d != self.facing:
                self.facing = d
                self.send(bytes([0x22, seq, 0x01]))
                return
            nx, ny = self.pos[0] + DD[d][0], self.pos[1] + DD[d][1]
            blocked = self.facet == 0 and ((nx, ny) in WALLS or ((nx, ny) == DOOR and not self.door_open))
            if blocked:
                self.send(b"\x21" + bytes([seq]) + u32(self.pos[0]) + u32(self.pos[1])
                          + bytes([self.facing]) + u32(0))
                return
            old, self.pos = tuple(self.pos), [nx, ny]
            if self.facet == 0 and (nx, ny) in GATES:    # the gate's gump comes before the confirm
                self.gate_gumps[self.next_gump()] = []
                self.send(gump(self.gump_serial, RENOUNCE_ID, RENOUNCE_LAYOUT,
                               ["Young Player Status", "Guide",
                                "Leaving Shelter Island will cause you to renounce your"]))
            if self.door_open and self.cheb(DOOR) > 2:   # the door swings shut behind the agent
                self.door_open = False
            self.send(bytes([0x22, seq, 0x01]))
            self.update_view()
            if self.rest_off_landing and self.mounted and tuple(self.pos) != RUNE_POS and self.cheb(RUNE_POS) <= 30:
                self.mount_rests()                       # live: "Your mount finds a quiet place to rest safely."
            if self.wary_late and not self.wary_shown and self.facet == 0 and self.pos[0] >= 103 \
                    and abs(self.pos[1] - 200) <= 3:     # zone_on_way: it comes into view by the near tree
                self.wary_shown = True
                self.send(creature_pkt(WARY, 0x27, *WARY_POS, flags=self.wary_flags))
            if self.chase:                               # the attacker keeps at the agent's heels
                self.attacker_pos = old
                self.send(creature_pkt(ATTACKER, 0x27, *old))
            if self.pk_chase:                            # pk_chase: the red too
                self.chase_steps += 1
                self.foe_pos = old
                self.send(player_update(BASTET, *old, noto=6))
            if self.guard_zone is not None and self.guard_entered is None and self.cheb(self.guard_zone) <= GUARD_ZONE_R:
                self.guard_entered = (time.time(), tuple(self.pos))
                self.send(cliloc(500112))                # "You are now under the protection of the town guards."
        elif pid == 0x12 and p[3] == 0x58:
            self.open_door_reqs += 1
            if self.facet == 0 and self.cheb(DOOR) <= 1:
                self.door_open = True
                self.doors_opened += 1
                self.send(cliloc(500024))
        elif pid == 0x12 and p[3] == 0x24 and p[4:-1] == b"38 0":  # UseSkill Tracking
            self.track_c2s.append((time.time(), "use"))
            if self.tracking:
                self.send(cliloc(1011350))               # "What do you wish to track?"
                self.tracking_gump()
        elif pid == 0x09 and int.from_bytes(p[1:5], "big") in self.hatchet_left:   # its "(N uses remaining)" label
            s = int.from_bytes(p[1:5], "big")
            self.hatchet_clicks.append((s, self.hatchet_left[s]))
            self.later(0.05, [label_pkt(s, "", f"({self.hatchet_left[s]} uses remaining)")])
        elif pid == 0xBF and p[3:5] == b"\x00\x13":    # context menu request (right-click)
            if int.from_bytes(p[5:9], "big") == HORSE and self.horse is not None and not self.mounted:
                self.horse_menus += 1
                self.later(0.06, [PET_POPUP])
        elif p == actions.say_unicode("guards", hue=actions.CUO_SPEECH_HUE):   # guard_run: the guards called on the red
            self.guards_called.append((time.time(), tuple(self.pos)))
        elif pid == 0x06:
            serial = int.from_bytes(p[1:5], "big")
            if serial == HORSE and self.horse is not None and not self.mounted \
                    and self.no_ride_home and self.facet == 0 and self.cheb(HOME_RUNE_POS) <= 10:
                self.horse_dclicks.append("refused")
                self.send(sys_text("Your mount refuses to let you ride it while in this area."))
            elif serial == HORSE and self.horse is not None and not self.mounted:
                self.horse_dclicks.append(self.horse["dead"])
                if not self.horse["dead"]:                 # up on it: the mobile goes, the mount item comes
                    self.mounted = True
                    self.send(delete(HORSE))
                    self.send(equip(MOUNT_ITEM, 0x3EA1, 0x19))
            elif serial in self.hatchet_left and self.no_cursor_once and self.in_house:
                self.no_cursor_once = False              # convert_stacks: this use brings no cursor
            elif serial in self.hatchet_left:
                self.active_hatchet = serial
                self.cid += 1
                self.cursor_for = self.cid
                self.send(cliloc(1010018))
                self.send(cursor(self.cid))
                if self.scenario == "leash" and self.leash_pos is None and self.cheb(LIB_TREE["stand"]) <= 1:
                    self.leash_pos, self.leash_chasing = LEASH_SPAWN, True
                    self.send(creature_pkt(LEASHER, 0x27, *LEASH_SPAWN))
                    asyncio.get_running_loop().create_task(self.leash_chase())
                if self.scenario in ("red_aim", "faction", "precast", "flee_aid", "escape_heal", "pk_chase") \
                        and not self.red_due and self.cheb(RUNE_POS) <= 5:
                    self.red_due = True
                    act = {"red_aim": self.red_appears, "faction": self.faction_appears,
                           "precast": self.precast_appears, "flee_aid": self.pk_attacks,
                           "escape_heal": self.pk_strikes, "pk_chase": self.pk_chases}[self.scenario]
                    asyncio.get_running_loop().call_later(RED_AIM_S, act)
            elif serial == STOCKPILE and self.stockpile is not None and self.in_house \
                    and self.cheb(STOCKPILE_POS) <= 2:
                self.stockpile_gump()
            elif serial == CHEST and self.in_house and self.cheb(CHEST_POS) <= 2:
                self.chest_opens += 1
                self.send(b"\x24" + u32(CHEST) + bytes.fromhex("0000003c007d"))
                if self.chest_stack:
                    self.send(contained(self.chest_stack[0], BOARD_G, self.chest_stack[1], CHEST))
                for s in self.chest_axes:
                    self.send(contained(s, 0x0F44, 1, CHEST))
            elif serial in (BACKPACK, BAG):
                self.containers_opened.append(serial)
                self.send(b"\x24" + u32(serial) + bytes.fromhex("0000003c007d"))   # as captured (204225)
            elif serial in self.potions:
                self.drink(serial)
            elif serial in self.pouch_hue:               # live: it goes off (no 0x24); gone off: it opens
                if self.pouch_hue[serial] == 38:
                    if self.scenario == "flee_aid":
                        self.aid_clicks.append((time.time(), "pouch", self.frozen))
                    if self.frozen:                      # its damage breaks the paralysis (pop_flush first)
                        asyncio.get_running_loop().call_later(0.08, self.unfreeze)
                    self.pouch_goes_off(serial, "us")
                else:
                    self.containers_opened.append(serial)
                    self.send(b"\x24" + u32(serial) + bytes.fromhex("0000003c007d"))
            elif serial == HOUSE_SHELF and self.shelf_stock is not None and self.in_house \
                    and self.cheb(HOUSE_SHELF_POS) <= 2:
                self.shelf_gump("home")
            elif serial == SECURED_SHELF and self.shelf_stock is not None and self.facet == 0 \
                    and self.cheb(GUILD_SHELF_POS) <= 2:
                self.secured_tries += 1
                self.send(cliloc(501647))                # "That is secure."
            elif serial == GUILD_SHELF and self.shelf_stock is not None and self.facet == 0 \
                    and self.cheb(GUILD_SHELF_POS) <= 2:
                self.shelf_gump("guild")
            elif serial == TOME:                         # a locked-down tome opens within 2 tiles only
                if self.cheb(TOME_POS) > 2:
                    self.tome_far += 1
                    return
                self.tome_gumps.add(self.next_gump())
                self.send(gump(self.gump_serial, 0x09F5976B, TOME_GUMP["layout"], TOME_GUMP["lines"]))
            elif serial == RUNEBOOK:
                if self.foe_pos is not None:                # faction/precast/red_aim: how far the foe was
                    self.book_dists.append(self.cheb(self.foe_pos))
                self.book_gumps.add(self.next_gump())
                self.send(gump(self.gump_serial, 0x5C7DB029, *book_gump(self.book_charges, self.home_rune_pos)))
        elif pid == 0xFF and p[3:7] == u32(4):                 # a spell cast (0xFF sub 4)
            self.cast_spell(int.from_bytes(p[8:10], "big"))
        elif pid == 0x6C:
            f = parse_packet("c2s", p)
            if self.spell_cursor is not None and f["cursor_id"] == self.spell_cursor[0]:
                sid, self.spell_cursor = self.spell_cursor[1], None
                if f["target_type"] == 0 and f["serial"] == SELF:
                    self.spell_lands(sid)
                return
            if f["cursor_id"] == self.pile_cursor and self.pile_cursor is not None:
                self.pile_cursor = self.cursor_for = None
                self.stockpile_target(f)
                return
            if self.restock_cursor is not None and f["cursor_id"] == self.restock_cursor[0]:
                which, self.restock_cursor, self.cursor_for = self.restock_cursor[1], None, None
                self.restock_target(which, f)
                return
            if f["cursor_id"] != self.cursor_for:
                return
            self.cursor_for = None
            if f["target_type"] == 0 and f["serial"] == SELF:
                # the stock client's self-target: our serial, our tile, our body (z: the proxy's movement z)
                ok = p == actions.target_object(f["cursor_id"], SELF, self.pos[0], self.pos[1], f["z"], 0x190, 0)
                self.self_targets.append((tuple(self.pos), ok))
                self.smart_harvest()
            elif f["target_type"] == 0:
                self.convert(f["serial"])
            elif f["x"] != 0x7FFFFFFF:                   # not a cancel: a location answer
                self.location_answers += 1
        elif pid == 0xB1:
            f = parse_packet("c2s", p)
            if f["serial"] in (self.stockpile or {}).get("gumps", ()):
                self.stockpile["gumps"].discard(f["serial"])
                if f["button_id"] == 2:                  # Add Items: the server's prompt and a cursor
                    self.send(sys_text(stockpile_mod.ADD_PROMPT + ". Target yourself to add all valid items "
                                       "in your backpack."))
                    self.cid += 1
                    self.pile_cursor = self.cursor_for = self.cid
                    self.send(cursor(self.cid, 0))
                else:
                    self.stockpile["closed"] += 1
            elif f["serial"] in self.decoys:
                self.decoy_replies += 1
            elif f["serial"] in self.tome_gumps and f["button_id"] == 110:     # row 10: "286 - Midlands ..."
                self.recall_to(RUNE_POS, self.recalls_out)
            elif f["serial"] in self.shelf_gumps:
                which = self.shelf_gumps.pop(f["serial"])
                self.shelf_presses.append(f["button_id"])
                if f["button_id"] == 7:                                        # Resupply
                    self.resupply(which)
                elif f["button_id"] == 1000:                                   # Restock: a cursor (live)
                    self.send(sys_text("Which container do you wish to restock this container from? (you may "
                                       "target yourself or a nearby friendly pack animal)"))
                    self.cid += 1
                    self.restock_cursor = (self.cid, which)
                    self.cursor_for = self.cid
                    self.send(cursor(self.cid, 0))
            elif f["serial"] in self.book_gumps and f["button_id"] == 2:       # entry 0 'Sim Woods', a charge
                self.recall_to(BOOK_RUNE_POS, self.recalls_book)
            elif f["serial"] in self.book_gumps and f["button_id"] == 8:       # default entry 1 'DTF Loot Chest'
                self.recall_to(GUILD_POS, self.recalls_guild)
            elif f["serial"] in self.book_gumps and f["button_id"] == 14:      # entry 2 "Logan's House", a charge
                if self.home_disturbed == 0:                                   # the first one is disturbed
                    self.home_disturbed += 1
                    self.send(sys_text("Kal Ort Por"))
                    self.later(0.5, [cliloc(500641)])
                    return
                self.recall_to(self.home_rune_pos, self.recalls_home)
            elif f["serial"] in self.gate_gumps:
                self.gate_gumps[f["serial"]].append(f["button_id"])
            elif f["serial"] in self.track_gumps:
                self.track_c2s.append((time.time(), f["button_id"]))
                n = len(TRACK_MODES)
                if f["button_id"] in (7, 8):
                    self.hunt["mode"] = (self.hunt["mode"] + (1 if f["button_id"] == 8 else -1)) % n
                    self.send(sys_text(f"You will now hunt {TRACK_MODES[self.hunt['mode']]}."))
                elif f["button_id"] == 6:
                    self.hunt_switch(not self.hunt["on"])
                if f["button_id"]:
                    self.tracking_gump()
            elif f["serial"] == self.captcha_open and f["button_id"] == CAPTCHA_SUBMIT:
                text = next((t["text"] for t in f.get("texts", []) if t["id"] == 2), "")
                if self.captcha_auto:
                    self.auto_answers.append(text)
                    if text != REAL_CAPTCHA_ANSWER:      # wrong: strike, fresh captcha opens
                        self.captcha_open = self.next_gump()
                        self.send(gump(self.captcha_open, 0x00000001, REAL_CAPTCHA_LAYOUT,
                                       ["Guide", "Captcha", "", "Type The Value"]))
                        return
                self.captcha_answers += 1
                self.captcha_open = None
                self.send(sys_text("Captcha successful."))
                if self.pending_attempt:
                    then, self.pending_attempt = self.pending_attempt, None
                    then()
        elif pid == 0x07:
            self.lifted = parse_packet("c2s", p)
            self.send(delete(self.lifted["serial"]))     # out of our view while on the cursor (live 113229)
        elif pid == 0x08:
            f = parse_packet("c2s", p)
            lf, self.lifted = self.lifted, None
            s, dest = f["serial"], f["container"]
            in_chest = dest == CHEST and self.in_house and self.cheb(CHEST_POS) <= 2
            if lf is None or lf["serial"] != s:
                self.drops_refused += 1
            elif in_chest and s in self.stacks and self.stacks[s][0] == BOARD_G:
                amount = self.stacks.pop(s)[1]
                if self.chest_stack is None:
                    self.chest_stack = (s, amount)
                    self.send(contained(s, BOARD_G, amount, CHEST))
                else:                                    # RunUO stacks with the existing pile
                    self.chest_stack = (self.chest_stack[0], self.chest_stack[1] + amount)
                    self.send(contained(self.chest_stack[0], BOARD_G, self.chest_stack[1], CHEST))
                return
            elif in_chest and s in self.hatchet_left:    # a worn hatchet put away
                self.chest_axes[s] = self.hatchet_left.pop(s)
                self.chest_items.append((s, self.chest_axes[s]))
                self.send(contained(s, 0x0F44, 1, CHEST))
                return
            elif (dest == BACKPACK and s in self.chest_axes and not self.chest_axes_locked
                  and self.in_house and self.cheb(CHEST_POS) <= 2):   # a hatchet out of the chest
                self.hatchet_left[s] = self.chest_axes.pop(s)
                self.chest_items = [(c, v) for c, v in self.chest_items if c != s]
                self.send(contained(s, 0x0F44, 1, BACKPACK))
                return
            elif in_chest and s in self.pouch_hue:       # a spent pouch put away
                self.chest_items.append((s, self.pouch_hue.pop(s)))
                self.send(contained(s, POUCH_G, 1, CHEST))
                return
            elif dest in self.pouch_hue and s in self.stacks:   # wood dropped onto a pouch: into it,
                g, n, _ = self.stacks.pop(s)                     # onto its stack of that wood (RunUO TryDropItem)
                if any(g2 == g and c2 == dest for g2, _, c2 in self.stacks.values()):
                    into = self.add_wood(g, n, dest)
                else:
                    into, self.stacks[s] = s, [g, n, dest]
                self.stashed.append((s, n, dest))
                self.send(self.stack_pkt(into))
                if self.scenario == "pouch_pop" and not self.pops:       # a hidden thief snoops it a bit later
                    asyncio.get_running_loop().call_later(1.0, self.pouch_goes_off, dest, "thief")
                if self.scenario == "thief" and self.thief_pos is None:  # a blue walks up next to us
                    asyncio.get_running_loop().call_later(0.5, self.thief_appears)
                return
            else:
                self.drops_refused += 1
            if s in self.stacks:                         # refused: it bounces back where it was
                self.send(self.stack_pkt(s))
            elif s in self.pouch_hue:
                self.send(self.pouch_pkt(s))

    async def handle(self, reader, writer):
        await reader.readexactly(5)
        self.writer = writer
        writer.write(PRELUDE)
        self.send(login_pkt(self.pos))
        for token in (5, 6, 7, 8):
            self.send(seed_pkt(token))
        self.send(map_change(0))                                 # logged out in the house
        self.send(status_pkt(CHAR_NAME))                         # our name: it keys the home
        self.send(equip(BACKPACK, 0x0E75, 0x15))
        self.send(skills_pkt(600 if self.tracking else 0, self.magery))   # Tracking 60 (Hackworth's) or none
        self.send(mana_pkt(self.mana))
        for icon in sorted(self.wards):                         # work_spell: the wards up from the start
            self.send(ward_buff(icon, True))
        if self.scenario == "skirmish":                         # the hatchet is in a bag in the pack
            self.send(contained(BAG, 0x0E76, 1, BACKPACK))
            self.send(contained(HATCHET, 0x0F44, 1, BAG))
            asyncio.get_running_loop().create_task(self.combat())
        else:
            self.send(equip(HATCHET, 0x0F44, 0x02))
        for s in self.hatchet_left:                             # spare hatchets lie in the pack
            if s != HATCHET:
                self.send(contained(s, 0x0F44, 1, BACKPACK))
        self.send(contained(RUNEBOOK, 0x22C5, 1, BACKPACK))     # the way out and home
        for pkt in self.login_extra:
            self.send(pkt)
        if self.library:
            self.send(contained(0x44ADB0FF, 0x0F7A, 10, BACKPACK))   # black pearl: charges spend none
        for pch in self.pouch_hue:                              # the trapped pouches (hue 38)
            self.send(self.pouch_pkt(pch))
        if self.potion_box != BACKPACK:                         # work_heal: the bag the potions sit in
            self.send(contained(self.potion_box, 0x0E76, 1, BACKPACK))
        for s, (g, n) in self.potions.items():                 # flee_aid / work_heal: cure, heal, refresh potions
            self.send(contained(s, g, n, self.potion_box, x=60 + 10 * list(POTIONS).index(s)))
        for s, (g, n) in self.regs.items():                    # work_spell: the reagents in the bag
            self.send(contained(s, g, n, self.potion_box))
        if self.scenario == "break":                            # logs carried from an earlier trip
            self.send(self.stack_pkt(self.add_wood(LOG_G, INITIAL_LOGS, BACKPACK)))
        for g, n in self.carried:                              # convert_stacks: logs of other woods carried
            self.send(self.stack_pkt(self.add_wood(g, n, BACKPACK)))
        self.send(hits_pkt(self.hits))                          # our hits: the runner reads damage from them
        if self.poisoned:                                       # work_heal: poisoned before we set out
            self.send(poison_pkt(True))
        self.update_view()                                       # the house's items, the town door
        self.field_mobiles()
        self.send_horse()
        await writer.drain()
        buf = bytearray()
        while True:
            d = await reader.read(65536)
            if not d:
                break
            buf += bytes(b ^ C2S_KEY for b in d)
            while buf:
                n = packet_length(bytes(buf), overrides=C2S_OVERRIDES)
                if n <= 0 or n > len(buf):
                    break
                self.on_packet(bytes(buf[:n]))
                del buf[:n]
            await writer.drain()

    async def combat(self):
        """Skirmish: the hart and the player trade blows (0x2F both ways) every second;
        the attacker, once there, swings at the agent while within 3 tiles."""
        while not self.writer.is_closing():
            await asyncio.sleep(1.0)
            self.send(swing(FIGHTER, OTHER))
            self.send(swing(OTHER, FIGHTER))
            if self.attacker_pos is not None and self.cheb(self.attacker_pos) <= 3:
                self.attacker_swings += 1
                self.send(swing(ATTACKER, SELF))
            await self.writer.drain()


def write_spot(path, trees=(GOOD_TREE, DRY_TREE), more=(), **extra):
    """The simulator's spot 'sim' (lumber_opt spot format, a --spots file): its trees around START, no
    hostile player actions there (extra fields override); `more`: further spots (whole dicts). The area's
    edge lies beyond AT_GROVE from the home landing, so a trip recalls out (our runebook's 'Sim Woods').
    The common knowledge is the committed loops/lumber.json."""
    spot = {"id": "sim", "name": "simulated trees", "facet": 0,
            "area": {"center": list(START), "radius": 12}, "trees": list(trees), "pvp": False, **extra}
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"spots": [spot, *more]}, f)


def write_witcher(path):
    """A Witcher table with the one rune the simulated library holds (286)."""
    with open(path, "w", encoding="utf-8") as f:
        json.dump({"runes": [{"id": "286", "name": "Midlands Ruins 1 (South)", "x": RUNE_POS[0], "y": RUNE_POS[1]}]}, f)


def write_libraries(path):
    """The home rune library (places.py format), in the guild house: one tome at TOME_POS, its row 10 '286 -
    Midlands Ruins 1 (South)' landing at RUNE_POS (the captured tome page; its other rows are left out)."""
    doc = {"libraries": [{"id": "simhome", "name": "Sim Rune Library", "facet": 0, "stand": list(LIB_START),
                          "use_range": 2, "access": "guild",
                          "tomes": [{"serial": f"0x{TOME:08X}", "title": "276-301", "pos": [*TOME_POS, 0],
                                     "rows": [{"name": "286 - Midlands Ruins 1 (South)",
                                               "x": RUNE_POS[0], "y": RUNE_POS[1]}]}]}]}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def write_homes(path, stockpile=False, forge=False):
    """The test character's home (harness/home.py format, as Outland Dan's): the simulated landing, the home rune
    "Logan's House" (our book's default doesn't land at home), the home library and the rune into its house
    (`library_rune` "DTF Loot Chest"), the chest; with `stockpile`, the house's Resource Stockpile; with `forge`,
    its forge."""
    home = {"landing": [*HOME_RUNE_POS, 0], "facet": 0, "rune": HOME_RUNE_NAME, "library": "simhome",
            "library_rune": {"name": GUILD_RUNE_NAME, "landing": [*GUILD_POS, 0]},
            "chest": {"serial": f"0x{CHEST:08X}", "name": "paragon chest (drake)", "pos": [*CHEST_POS, 2]}}
    if stockpile:
        home["stockpile"] = {"serial": f"0x{STOCKPILE:08X}", "pos": [*STOCKPILE_POS, 2]}
    if forge:
        home["forge"] = {"serial": f"0x{HOME_FORGE:08X}", "name": "forge", "pos": [*HOME_FORGE_POS, 2]}
    doc = {"homes": {CHAR_NAME: home}}
    with open(path, "w", encoding="utf-8") as f:
        json.dump(doc, f)


def write_world_files(tmp, trees=(GOOD_TREE, DRY_TREE), spot_extra=None, stockpile=False, more_spots=(),
                      routes=None, banks=(), forge=False) -> dict:
    """The runner's simulated data files in `tmp`: spots, Witcher table, rune libraries, homes, memory db, bank
    markers (`banks`: [(x, y)] on facet 0, Banks_and_Healers.xml's format; none by default, so no run depends
    on the install's file); `routes` ({lumber_opt.route_key: tiles}) pre-seeds the db's landing-route cache (the
    planner's route check plans on the real map otherwise, where the simulated landings mean nothing)."""
    paths = {n: os.path.join(tmp, f"{n}.json") for n in ("spots", "witcher", "libraries", "homes")}
    paths["db"] = os.path.join(tmp, "harness.db")
    paths["markers"] = os.path.join(tmp, "Banks_and_Healers.xml")
    write_spot(paths["spots"], trees, more_spots, **(spot_extra or {}))
    write_witcher(paths["witcher"])
    write_libraries(paths["libraries"])
    write_homes(paths["homes"], stockpile, forge)
    with open(paths["markers"], "w", encoding="utf-8") as f:
        f.write("<Pack>" + "".join(f'<Marker Name="Sim Bank {i}" X="{x}" Y="{y}" Facet="0" Icon="BANK" />'
                                   for i, (x, y) in enumerate(banks)) + "</Pack>")
    if routes:
        mem = memory.Memory(paths["db"])
        lumber_opt.save_landing_routes(mem, routes)
        mem.close()
    return paths


def runner_files(paths) -> list:
    return ["--spot", "sim", "--spots", paths["spots"], "--witcher", paths["witcher"],
            "--libraries", paths["libraries"], "--homes", paths["homes"], "--memory", paths["db"],
            "--guard-markers", paths["markers"]]


def free_ports(n) -> list:
    """n distinct TCP ports nothing listens on at 127.0.0.1, drawn at random below the OS's ephemeral ranges
    (Windows 49152+, Linux 32768+): no outgoing connection or port-0 bind of a concurrent test takes one before
    the proxy binds it. Should another test pick the same one anyway, start_proxy retries on new ports."""
    import random
    import socket
    held = []
    try:
        while len(held) < n:
            s = socket.socket()
            try:
                s.bind(("127.0.0.1", random.randint(20000, 32000)))
            except OSError:
                s.close()
                continue
            held.append(s)
        return [s.getsockname()[1] for s in held]
    finally:
        for s in held:
            s.close()


async def start_server(world):
    """The simulated server for `world` on a port the OS picks; returns (server, port)."""
    server = await asyncio.start_server(world.handle, "127.0.0.1", 0)
    return server, server.sockets[0].getsockname()[1]


async def start_proxy(upstream, logdir, db):
    """The real proxy in front of the simulated server's port `upstream` on free ports; returns
    (process, (listen, control, state)) once it listens (its startup line: the control and state ports are
    bound before it), on new ports if it couldn't bind these. Its output is drained (and dropped) after."""
    for _ in range(5):
        ports = free_ports(3)
        proc = await asyncio.create_subprocess_exec(
            PY, "-u", f"{ROOT}/harness/proxy.py", "--listen-port", str(ports[0]),
            "--upstream-host", "127.0.0.1", "--upstream-port", str(upstream),
            "--control-port", str(ports[1]), "--state-port", str(ports[2]), "--logdir", logdir,
            "--memory-db", db,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)

        async def listening():
            while line := await proc.stdout.readline():
                if line.startswith(b"[proxy] listening on"):
                    return True
            return False
        try:
            up = await asyncio.wait_for(listening(), timeout=120)
        except asyncio.TimeoutError:
            up = False
        if up:
            async def drain():
                while await proc.stdout.read(65536):
                    pass
            proc.drainer = asyncio.create_task(drain())
            PROXIES.append(proc)
            return proc, ports
        kill_proxy(proc)
        await proc.wait()
    raise RuntimeError("the proxy never came up")


PROXIES = []                                             # started this process; reaped by run_async


def kill_proxy(proc):
    """Terminates the proxy without waiting for it (run_async reaps it once the scenario is over)."""
    if proc.returncode is None:
        try:
            proc.terminate()
        except ProcessLookupError:
            pass


def seed_town_wall(db):
    """The town wall as walk memory knows it: every move into a WALLS tile denied (live, the map planner has the wall).
    The simulator has no map, so without this the walk-memory planner probed the 55-tile wall a tile at a time on the
    walk home and the circling rule (bea355e: a tile stood on 3 times) ended it; the zig-zag routes before 35e37a9
    found the door by luck."""
    t, rows = time.time(), []
    for w in WALLS:
        for d in range(8):
            n = nav.step(w, (d + 4) % 8)                 # the neighbour whose move `d` enters w
            if n not in WALLS and n != DOOR:
                rows.append((0, n[0], n[1], memory.UNKNOWN_Z, d, 0, t))
    con = memory.connect(db)
    memory._upsert_walk(con.cursor(), rows)
    con.commit()
    con.close()


async def main():
    logdir = os.path.join(LOGDIR, "main")
    os.makedirs(logdir, exist_ok=True)
    tmp = tempfile.mkdtemp(dir=LOGDIR)
    paths = write_world_files(tmp)
    # captcha mode `auto` (the viz toggle; the default is `human`): trip 1's readable captcha is
    # the solver's, trip 2's unreadable one falls back to the human wait
    store = memory.Memory(paths["db"])
    store.set_captcha_mode("auto")
    store.close()
    seed_town_wall(paths["db"])

    world = World()
    world.home_rune_pos = DOOR_RUNE_POS               # "Logan's House" lands outside the town door: a walk home
    server, upstream = await start_server(world)
    proxy, (proxy_port, control_port, state_port) = await start_proxy(upstream, logdir, paths["db"])
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
        writer.write(bytes.fromhex("ef0000000c"))
        await writer.drain()

        async def drain_client():
            while await reader.read(65536):
                pass

        async def human():
            """Answers the fallback (unreadable) captcha through the client. The
            trip-1 captcha is solver-readable: the agent must answer it itself."""
            while True:
                await asyncio.sleep(0.2)
                if world.captcha_open is not None and not world.captcha_auto:
                    await asyncio.sleep(1.0)
                    pkt = actions.gump_response(world.captcha_open, 0x00000001, CAPTCHA_SUBMIT,
                                                text_entries=[(2, "326")])
                    writer.write(bytes(b ^ C2S_KEY for b in pkt))
                    await writer.drain()
                    await asyncio.sleep(0.5)

        drainer = asyncio.create_task(drain_client())
        solver = asyncio.create_task(human())
        await asyncio.sleep(0.5)
        runner = await asyncio.create_subprocess_exec(
            PY, f"{ROOT}/harness/loop_lumber.py", "--trips", "2", "--logs-per-trip", "100",
            "--regrow-min", "0.05",
            "--control-port", str(control_port), "--state-port", str(state_port),
            *runner_files(paths),
            "--human", "normal", "--seed", "11", "--human-fast", "0.25", "--timeout", "300", "--quiet",
            # --no-map: walk memory only, and the town wall (21 tiles) is unknown; per-plan route
            # noise can send the agent along it, learning one denied edge per try (up to 3 a tile)
            "--no-map", "--max-blocked", "80",
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        out, _ = await asyncio.wait_for(runner.communicate(), timeout=360)
        text = out.decode(errors="replace")
        print("---- runner output ----\n" + text + "-----------------------")
        bad_intents = [state_req(state_port, {"op": "intent", "intent": b})
                       for b in ({"text": ""}, {"text": 5}, ["not", "a", "dict"], {"text": "x" * 201})]
        live_hist = state_req(state_port, {"op": "state", "since": 0, "snapshot": False}).get("intents") or []
        solver.cancel()
        writer.close()
        drainer.cancel()

        await asyncio.sleep(1.0)                        # proxy memory writer: batched commits
        store = memory.Memory(paths["db"])
        rows = store.episodes("lumber")
        dry_node = store.harvest_node(0, DRY_TREE["x"], DRY_TREE["y"], DRY_TREE["z"]) or {}
        good_node = store.harvest_node(0, GOOD_TREE["x"], GOOD_TREE["y"], GOOD_TREE["z"]) or {}
        walked = store.walk_memory(0)
        speech = [p for p in world.c2s if p[0] == 0xAD]
        log = [json.loads(l) for f in os.listdir(logdir) if f.endswith(".jsonl")
               for l in open(os.path.join(logdir, f), encoding="utf-8")]
        srcs = {e.get("src") for e in log if e.get("dir") == "c2s"}
        b1_client = [e for e in log if e.get("dir") == "c2s" and e.get("id") == "0xB1" and e.get("src") == "client"]
        b1_agent = [e for e in log if e.get("dir") == "c2s" and e.get("id") == "0xB1" and e.get("src") == "agent"]

        check("runner exited 0", runner.returncode == 0, str(runner.returncode))
        check("two trips completed", "loop complete: 2 trip(s)" in text)
        check("two captchas shown (trip 1 readable, trip 2 unreadable), two answers",
              world.captcha_shown == 2 and world.captcha_answers == 2,
              f"{world.captcha_shown} shown, {world.captcha_answers} answered")
        check("trip 1 captcha auto-solved by the agent: stock 0xB1, correct digits, random submit id",
              world.auto_answers == ["326"]
              and "captcha answered '326' (auto-solved from the layout)" in text
              and len([e for e in b1_agent]) >= 1, f"{world.auto_answers}")
        check("the client answers only the unreadable (fallback) captcha",
              len(b1_client) == 1, str(len(b1_client)))
        check("trip 2 captcha fell back to pause + beep",
              text.count("CAPTCHA up: agent paused") == 1
              and sum(r.get("captchas", 0) for r in rows) == 2, str([r.get("captchas") for r in rows]))
        caps = [j for j in store.junctures() if j["kind"] == "captcha"]
        check("captcha juncture only for the fallback (urgent), acked once solved",
              len(caps) == 1 and caps[0]["severity"] == "urgent" and caps[0]["acked_t"] is not None, str(caps))
        alarms = [j for j in store.junctures() if j["kind"] in ("threat", "death")]
        thefts = [j for j in store.junctures() if j["kind"] == "theft_suspected"]
        tev = [e for e in store.job_events("lumber") if e["kind"] == "theft"]
        check("no false threat/death alarms (conversion and storing declared to the ledger)",
              not alarms, str(alarms)[:300])
        check("the pickpocket: one theft_suspected juncture + one theft job event with the stolen amount",
              len(thefts) == 1 and len(tev) == 1 and tev[0]["data"]["amount"] == STOLEN,
              f"{len(thefts)} junctures, {[e['data'].get('amount') for e in tev]}")
        check("the loop carried on after the theft (both trips complete)", "loop complete: 2 trip(s)" in text)
        staffish = [j for j in store.junctures() if j["kind"] in ("speech_nearby", "gm_suspected", "staff_speech")]
        check("a player speaking mid-harvest and a hidden speaker hold nothing and raise no staff alarm (no speech "
              "check since 2026-12-14: only a staff mark in view does)",
              world.spoke_at is not None and not staffish and sum(r.get("speech_holds", 0) for r in rows) == 0,
              str(staffish))
        check("trip rows carry logs by wood type; the pack's logs at conversion (after the theft)",
              all("ordinary" in (r.get("woods") or {}) for r in rows)
              and sum(sum(r["woods"].values()) for r in rows) == sum(r["logs"] for r in rows) - STOLEN,
              str([(r.get("logs"), r.get("woods")) for r in rows]))
        check("decoy gumps were shown and never answered",
              len(world.decoys) >= 4 and world.decoy_replies == 0, f"{len(world.decoys)} decoys")
        b1_gate = [e for e in b1_agent if int(e["hex"][6:14], 16) in world.gate_gumps]
        b1_book = [e for e in b1_agent if int(e["hex"][6:14], 16) in world.book_gumps]
        check("agent gump replies = the auto-solved captcha + the moongate prompts it closed + our runebook "
              "(read once and closed, one recall out and one home a trip, trip 1's home cast disturbed once)",
              len(b1_agent) - len(b1_gate) - len(b1_book) == 1 and len(b1_book) == 6,
              f"{len(b1_agent)} agent replies, {len(b1_gate)} to gates, {len(b1_book)} book")
        closes = [e for e in log if e.get("ev") == "gump_close_client"]
        check("every moongate prompt the route opened was closed once, with button 0 (the stock right-click), "
              "and the client's copy closed by the proxy",
              len(world.gate_gumps) >= 2 and all(v == [0] for v in world.gate_gumps.values())
              and len(b1_gate) == len(world.gate_gumps) and len(closes) == len(b1_agent),
              f"{world.gate_gumps} client closes {len(closes)}")
        check("each trip came home by the runebook's \"Logan's House\" by name (its default rune lands in the guild "
              "house: never pressed), walked to the landing tile through the town door; the run ends there",
              world.recalls_home == [DOOR_RUNE_POS] * 2 and world.recalls_guild == []
              and "the rune \"Logan's House\" by name" in text and world.at_home_landing
              and "waiting at home" in text,
              f"home {world.recalls_home} guild {world.recalls_guild} at {world.pos} facet {world.facet}")
        check("out by our runebook's 'Sim Woods' rune (the landing nearest the grove): no library recall",
              world.recalls_book == [BOOK_RUNE_POS, BOOK_RUNE_POS] and world.recalls_out == [],
              f"{world.recalls_book} {world.recalls_out}")
        trav = [e["data"] for e in store.job_events("lumber") if e["kind"] == "travel"]
        check("each trip's travel legs: out naming the landing (our book's rune, its tile), home by our book",
              [(d["leg"], (d.get("landing") or {}).get("source"), (d.get("landing") or {}).get("name"), d["book"])
               for d in trav] == [("out", "book", "Sim Woods", f"0x{RUNEBOOK:08X}"),
                                  ("home", None, None, f"0x{RUNEBOOK:08X}")] * 2
              and all((d["landing"]["x"], d["landing"]["y"]) == BOOK_RUNE_POS for d in trav if d["leg"] == "out")
              and all(d["ok"] for d in trav), str(trav)[:600])
        check("every harvested log not stolen ended in the home chest as boards; no drop refused",
              world.chest_stack is not None and world.harvested == 2 * 3 * LOGS_PER_SUCCESS
              and world.chest_stack[1] == world.harvested - world.stolen and world.drops_refused == 0,
              f"chest {world.chest_stack}, harvested {world.harvested}, stolen {world.stolen}, "
              f"refused {world.drops_refused}")
        check("nothing left in the backpack", world.logs == 0 and not world.pack_boards)
        stash_to = {d for _, _, d in world.stashed}
        check("every chop's logs were dragged into a trapped pouch (one pouch a trip), never a log converted "
              "inside a live one",
              world.stashed and stash_to == {POUCHES[0], POUCHES[1]}
              and sum(n for _, n, _ in world.stashed) >= world.harvested and world.converts_refused == 0,
              f"{world.stashed} refused {world.converts_refused}")
        check("at home each trip set its own pouch off (a double-click: a hit, no alarm), opened it, converted "
              "there; the spent pouch went into the chest",
              [(p, by) for p, _, by in world.pops] == [(POUCHES[0], "us"), (POUCHES[1], "us")]
              and world.chest_items == [(POUCHES[0], 0), (POUCHES[1], 0)]
              and text.count("set off our trapped pouch") == 2 and text.count("not an attack") >= 1
              and not [e for e in store.job_events("lumber") if e["kind"] == "thief"],
              f"{world.pops} chest {world.chest_items}")
        check("each trip row counts the trapped pouch it used", [(r.get("supplies") or {}).get("trapped_pouches")
                                                                 for r in rows] == [1, 1], str([r.get("supplies")
                                                                                               for r in rows]))
        dry_stand, good_stand = tuple(DRY_TREE["stand"]), tuple(GOOD_TREE["stand"])
        check("every chop cursor answered with ourselves (Smart Harvest): our serial, tile and body, the stock "
              "client's bytes; never a location",
              len(world.self_targets) >= 14 and all(ok for _, ok in world.self_targets)
              and world.location_answers == 0, f"{world.self_targets[:4]} locations {world.location_answers}")
        check("'nothing nearby' at the dry tree once per trip, and at the good tree when its wood ran out; each "
              "time the runner moved on (at the dry stand per visit: the travel lockout after the recall out, "
              "then one self-target)",
              sorted(world.nothing_near_at) == sorted([dry_stand, good_stand, good_stand, dry_stand])
              and world.lockouts == 2 and sum(1 for p, _ in world.self_targets if p == dry_stand) == 2 + 2
              and {p for p, _ in world.self_targets} == {dry_stand, good_stand},
              f"{world.nothing_near_at} {[p for p, _ in world.self_targets]}")
        att = store.con.execute("SELECT x, y, outcome, amount FROM harvest_attempts ORDER BY t").fetchall()
        chops = [a for a in att if a[2] in ("success", "fail")]
        marks = {(a[0], a[1]) for a in att if a[2] == "nothing_near"}
        check("harvest memory (store): every attempt on the stand tile (the server doesn't say which tree), the "
              "trees by a 'nothing nearby' marked out of wood, nothing recorded per tree",
              chops and {(a[0], a[1]) for a in chops} == {good_stand} and sum(a[3] for a in chops) == world.harvested
              and sum(1 for a in chops if a[2] == "success") == 6
              and marks == {(DRY_TREE["x"], DRY_TREE["y"]), (GOOD_TREE["x"], GOOD_TREE["y"])}
              and dry_node.get("depleted_at") is not None and good_node.get("depleted_at") is not None
              and not any(a[2] in ("depleted", "not_tree") for a in att), f"{att[:12]} {dry_node} {good_node}")
        stands = [e["data"] for e in store.job_events("lumber") if e["kind"] == "stand"]
        by_tile = {tuple(s["stand"][:2]): s for s in stands}
        want = {dry_stand: (0, [0, -1, 1, DRY_TREE["graphic"]]), good_stand: (GOOD_VISIT, [1, 0, 1, GOOD_TREE["graphic"]])}
        check("one `stand` job event per stand (the reach measurement): tile, trees around it with offsets, "
              "attempts, logs, the facing per chop, ended by 'nothing nearby'",
              sorted((tuple(s["stand"][:2]), s["trip"]) for s in stands)
              == sorted([(dry_stand, 1), (good_stand, 1), (good_stand, 2), (dry_stand, 2)])
              and all(s["end"] == "nothing_near" and s["range"] == 2 and len(s["faced"]) == s["attempts"]
                      and s["s"] >= 0 and s["attempts"] == want[tuple(s["stand"][:2])][0]
                      and want[tuple(s["stand"][:2])][1] in s["trees"] for s in stands)
              and sum(s["logs"] for s in stands) == sum(r["logs"] for r in rows) and len(by_tile) == 2,
              str(stands)[:900])
        check("walk memory (store): the proxy recorded the agent's walks, the door crossing on the walk home included",
              ((DOOR[0] - 1, DOOR[1]), DOOR) in walked.edges and len(walked.edges) >= 7, str(walked.stats()))
        check("open-door requests only next to a door, like the client's auto-open (never at plain walls)",
              world.open_door_reqs == world.doors_opened, f"{world.open_door_reqs} requests, "
              f"{world.doors_opened} opened")
        check("the town door opened on each of the 2 crossings (the walk home each trip)",
              world.doors_opened >= 2, str(world.doors_opened))
        check("like a player, the agent opened the backpack once before dragging the logs, each trip's spent "
              "pouch once to convert in it, and the chest once a trip (out of view on the trip, it closes)",
              [c for c in world.containers_opened if c != BACKPACK] == [POUCHES[0], POUCHES[1]]
              and world.containers_opened.count(BACKPACK) == 1
              and text.count(f"opening container 0x{BACKPACK:08X}") == 1 and world.chest_opens == 2,
              f"{world.containers_opened} chest opens {world.chest_opens}")
        check("the agent says nothing (no 'room', no 'bank')", speech == [], str([p.hex() for p in speech]))
        check("two episode rows with logs and stored boards, none stockpiled (this home has only the chest); a dry "
              "trip asked about a library hop first (the `hop_home` phase, docs/LUMBER_LOOP.md §6: no other spot here)",
              len(rows) == 2 and all(r.get("logs", 0) >= 6 and r.get("stored", 0) >= 6 and "stockpiled" not in r
                                     and set(r["phases_s"]) - ({"hop_home"} if r.get("dry") else set())
                                     == {"harvest", "to_room", "convert", "store"}
                                     for r in rows), str(rows))
        check("trip rows say where, how it ended and with what: spot sim, stored, the worn iron hatchet, "
              "the walk out and the chopping inside the harvest time, nothing carried at the end",
              all(r.get("spot") == "sim" and r.get("outcome") == "stored" and r.get("why") is None
                  and (r.get("hatchet") or {}).get("material") == "iron" and r["hatchet"].get("worn")
                  and 0 < r["walk_out_s"] < r["phases_s"]["harvest"]
                  and 0 < r["chop_s"] < r["phases_s"]["harvest"] - r["walk_out_s"]
                  and r.get("carried_end") == {"logs": 0, "boards": 0} for r in rows),
              str([{k: r.get(k) for k in ("spot", "outcome", "hatchet", "walk_out_s", "chop_s", "phases_s",
                                          "carried_end")} for r in rows]))
        check("every C2S packet came from the client or the agent (none from the proxy)",
              srcs <= {"client", "agent"}, str(srcs))
        intents = [e["intent"] for e in log if e.get("ev") == "agent_intent"]
        kinds = [i["kind"] for i in intents if i]
        check("malformed intents rejected by the proxy (and not recorded)",
              all(not r["ok"] for r in bad_intents) and all(i and i.get("text") for i in intents),
              str(bad_intents))
        phase = ["recall_out", "to_tree", "chop", "recall_home", "to_room", "convert", "store", "trip_done"]
        for n in (1, 2):
            seq = [i["kind"] for i in intents if i and i.get("trip") == n]
            check(f"trip {n}: intents follow the loop's phases in order",
                  is_subsequence(phase, seq), str(dedupe(seq)))
        cap = [k for k, i in enumerate(intents) if i and i["kind"] == "captcha"]
        check("captcha intent shown per captcha, then the previous intent restored",
              len(cap) == 2 and all(0 < k < len(intents) - 1
                                    and intents[k + 1]["text"] == intents[k - 1]["text"] for k in cap), str(cap))
        check("heading/chopping intents carry the tree as target",
              all(i.get("target") for i in intents if i and i["kind"] in ("to_tree", "chop")))
        check("last intent: finished, lumber loop, 2 trips",
              intents and intents[-1]["kind"] == "done" and intents[-1]["loop"] == "lumber"
              and intents[-1]["trips"] == 2, str(intents[-1:]))
        tag = next(f for f in os.listdir(logdir) if f.endswith(".jsonl"))[len("session_"):-len(".jsonl")]
        drv = viz_feed.ReplayDriver(tag, logdir)
        drv.run_to_end()
        replayed = drv.query(0)
        got = replayed.get("intent") or {}
        check("a replay of the capture reproduces the final intent (viz replay)",
              {k: got.get(k) for k in ("kind", "text", "trips")}
              == {k: intents[-1].get(k) for k in ("kind", "text", "trips")}, str(got))
        key = lambda i: tuple(json.dumps(i.get(k)) for k in ("kind", "target", "loop", "trip"))  # noqa: E731
        check("intent history: repeated updates of one step merged (one entry per step)",
              0 < len(live_hist) < len(intents)
              and all(key(a) != key(b) for a, b in zip(live_hist, live_hist[1:])),
              f"{len(live_hist)} entries for {len(intents)} updates")
        check("intent history: every past step closed with until >= since, the current one open",
              all(h.get("until", -1) >= h["since"] for h in live_hist[:-1]) and "until" not in live_hist[-1]
              and live_hist[-1]["text"] == intents[-1]["text"], str(live_hist[-2:]))
        check("intent history: merged chop entry shows the latest count and keeps its start",
              any(h["kind"] == "chop" and h["text"].endswith("logs)") and h["until"] > h["since"]
                  for h in live_hist[:-1]))
        check("intent history reproduced by the replay",
              [(h["kind"], h["text"]) for h in replayed.get("intents", [])]
              == [(h["kind"], h["text"]) for h in live_hist], str(len(replayed.get("intents", []))))
    finally:
        kill_proxy(proxy)
        server.close()


async def run_scenario(world, tag, trees, runner_args, budget=None, spot_extra=None, during=None,
                       more_spots=(), routes=None, prepare=None, banks=(), script="harness/loop_lumber.py",
                       spots_doc=None):
    """The real proxy in front of `world` on free private ports (logdir
    LOGDIR/<tag>, an optional pre-written agent gate file), then the runner with
    runner_args; `during(db)`, a coroutine function, runs alongside it (a test
    overseer); `prepare(db)` writes to the store before anything starts; `banks`: the bank markers the runner
    reads (write_world_files); `script`: the runner (test_loop_mining: harness/loop_mining.py); `spots_doc`: the
    --spots file's whole document instead of the lumber spot 'sim'. Returns (runner output, exit code, memory
    store, capture rows)."""
    logdir = os.path.join(LOGDIR, tag)
    os.makedirs(logdir, exist_ok=True)
    if budget is not None:
        with open(os.path.join(logdir, "agent_budget.json"), "w", encoding="utf-8") as f:
            json.dump(budget, f)
    paths = write_world_files(tempfile.mkdtemp(dir=LOGDIR), trees, spot_extra, stockpile=world.stockpile is not None,
                              more_spots=more_spots, routes=routes, banks=banks, forge=world.home_forge)
    if spots_doc is not None:
        with open(paths["spots"], "w", encoding="utf-8") as f:
            json.dump(spots_doc, f)
    db = paths["db"]
    if prepare is not None:                             # the store as an earlier run left it
        prepare(db)
    server, upstream = await start_server(world)
    proxy, (proxy_port, control, state) = await start_proxy(upstream, logdir, db)
    try:
        reader, writer = await asyncio.open_connection("127.0.0.1", proxy_port)
        writer.write(bytes.fromhex("ef0000000c"))
        await writer.drain()

        async def drain_client():
            while await reader.read(65536):
                pass
        drainer = asyncio.create_task(drain_client())
        await asyncio.sleep(0.5)
        runner = await asyncio.create_subprocess_exec(
            PY, f"{ROOT}/{script}", "--control-port", str(control), "--state-port", str(state),
            *runner_files(paths), "--timeout", "300",
            "--quiet", "--no-map", "--max-blocked", "80",
            *runner_args,
            stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        side = asyncio.create_task(during(db)) if during is not None else None
        out, _ = await asyncio.wait_for(runner.communicate(), timeout=360)
        if side is not None:
            side.cancel()
        text = out.decode(errors="replace")
        print(f"---- runner output ({tag}) ----\n" + text + "-----------------------")
        writer.close()
        drainer.cancel()
        await asyncio.sleep(1.0)                        # proxy memory writer: batched commits
        rows = [json.loads(line) for f in os.listdir(logdir) if f.endswith(".jsonl")
                for line in open(os.path.join(logdir, f), encoding="utf-8")]
        return text, runner.returncode, memory.Memory(db), rows
    finally:
        kill_proxy(proxy)
        server.close()


async def skirmish():
    """LUMBER_LOOP.md §13: the hatchet in a bag in the pack; 'a great hart' in war mode
    4 tiles from the tree, fighting a player (knowledge #89); a creature that goes for
    the agent (escape ESCAPE_RUN tiles, then the next tree out of its reach); the same creature
    hunting it down at that tree: a second escape (user 2026-10-07: run until it gives up), but it
    keeps at our heels (still in flee range after the leg: it keeps pace), so run RECALL_GAP away,
    recall home, no conversion (live 2026-10-05 an air dragon followed two escapes and killed Dan)."""
    print("\n== skirmish: hatchet in a bag, a hart fighting a player, a creature that goes for us ==")
    world = World("skirmish")
    text, code, store, _ = await run_scenario(world, "skirmish", [GOOD_TREE, FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    dclicks = [int.from_bytes(p[1:5], "big") for p in world.c2s if p[0] == 0x06]
    check("hatchet in a bag in the pack: backpack, then the bag opened (once each), before the first hatchet use",
          world.containers_opened[:2] == [BACKPACK, BAG] and HATCHET in dclicks
          and dclicks.index(BACKPACK) < dclicks.index(BAG) < dclicks.index(HATCHET), str(dclicks[:6]))
    threat_js = [j for j in store.junctures() if j["kind"] == "threat"]
    acts = [j["data"].get("action") for j in threat_js if "threats" in j["data"]]
    check("threat junctures (urgent): escape, escape again (it came back), recall (it kept coming), then "
          "'Recalled away'",
          acts == ["escape", "escape", "recall"] and "Recalled away" in threat_js[-1]["summary"]
          and all(j["severity"] == "urgent" for j in threat_js),
          str([(j["summary"], j["data"].get("action")) for j in threat_js]))
    with_threats = [j for j in threat_js if "threats" in j["data"]]
    hart = [next((t for t in j["data"]["threats"] if t["serial"] == FIGHTER), {}) for j in with_threats]
    check("every threat was the attacker; the hart fighting the player (in flee range, war mode) wasn't a "
          "threat (a passive body in war mode is fighting someone else, threats.py)",
          with_threats and all(j["data"]["threats"][0]["serial"] == ATTACKER for j in with_threats)
          and hart[0].get("action") in ("watch", "ignore") and not hart[0].get("hostile")
          and hart[0].get("distance", 99) <= hart[0].get("flee_radius", 0), str(hart[:1]))
    m = re.search(r"escaped to \((\d+), (\d+)\)", text)
    to = (int(m[1]), int(m[2])) if m else None
    check("first escape: ran from the attacker, away from it, at least ESCAPE_RUN (20) tiles (a few steps don't "
          "break aggro; user 2026-10-05)",
          to is not None and to[0] < GOOD_TREE["stand"][0]
          and max(abs(to[0] - ATTACKER_POS[0]), abs(to[1] - ATTACKER_POS[1])) >= 19, str(to))
    far = [s for s in stand_events(store) if s["anchor"] == [FAR_TREE["x"], FAR_TREE["y"]]]
    check("resumed at a stand by the next tree out of the attacker's reach and harvested there",
          world.far_attempts >= 2 and sum(s["successes"] for s in far) >= 1, f"{world.far_attempts} attempts, {far}")
    check("the attacker came back and kept at our heels through the second escape: the run stopped (exit 1)",
          code == 1 and "kept coming after the escape" in text and world.attacker_swings >= 1,
          f"exit {code}, {world.attacker_swings} swings")
    check("a creature at our heels: no 10 s log conversion next to it (live 2026-10-03: 85 -> 40 hits while "
          "converting); first a run RECALL_GAP away (user 2026-10-05: a few steps don't break aggro), then the "
          "recall home by \"Logan's House\"; there, on the landing, the logs converted and stored (Seer6 2026-10-05: "
          "they stayed logs)",
          world.logs == 0 and world.harvested > 0 and world.chest_stack == (world.chest_stack or (0, 0))[:1]
          + (world.harvested,) and world.at_home_landing
          and world.recalls_home == [HOME_RUNE_POS] and "out of reach before the recall" in text
          and text.index("out of reach before the recall") < text.index("recalling out by \"Logan's House\"")
          < text.index("to the landing to convert and store")
          and "converting the carried logs before stopping" not in text,
          f"logs {world.logs}, chest {world.chest_stack}, harvested {world.harvested}, home {world.recalls_home} "
          f"at {world.pos}")
    eps = store.episodes("lumber")
    check("the stopped trip still left its episode row: aborted, why, the logs it got, now stored; the hatchet "
          "from the bag",
          len(eps) == 1 and eps[0].get("outcome") == "aborted" and "kept coming" in (eps[0].get("why") or "")
          and eps[0].get("logs") == world.harvested and eps[0].get("stored") == world.harvested
          and eps[0].get("carried_end") == {"logs": 0, "boards": 0}
          and (eps[0].get("hatchet") or {}).get("worn") is False
          and {"harvest", "to_room", "convert", "store"} <= set(eps[0]["phases_s"]),
          str(eps)[:600])
    store.close()


async def leash():
    """User 2026-10-07: "If you run far enough from a monster it 'rubber bands' back to its spawn point, and you can
    continue chopping." At the first chop a war-mode creature shows up 5 tiles off; it follows at half our pace and
    snaps back to its spawn LEASH_R tiles out. The runner runs in legs until it has given up, records a `leash` job
    event, and chops on at the west tree, out of its zone: the trip stores, exit 0, no recall away from it."""
    print("\n== leash: a creature chases, falls behind and snaps back to its spawn -> shake it off, chop on ==")
    world = World("leash")
    text, code, store, _ = await run_scenario(world, "leash", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    check("the creature came at the first chop, chased us and snapped back to its spawn",
          world.leash_t is not None, text[-800:])
    lev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "leash"]
    check("one escape, shaken off: a `leash` event with how, legs, steps and where it was",
          len(lev) == 1 and lev[0]["serial"] == f"0x{LEASHER:08X}" and lev[0]["legs"] >= 1 and lev[0]["steps"] >= 10
          and lev[0]["from"] is not None and lev[0]["how"] and "shook off" in text, str(lev))
    far = [t for x, t in world.chopped if x == (LIB_FAR_TREE["x"], LIB_FAR_TREE["y"])]
    check("chopped on at the far tree, out of its zone, after it gave up",
          world.leash_t is not None and far and max(far) > world.leash_t, str(world.chopped)[:400])
    eps = store.episodes("lumber")
    cr = (eps[0].get("creature") or {}) if eps else {}
    check("stored, exit 0, no recall away from it; the trip row: 1 escape, its legs, 1 shaken off",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and cr.get("escapes") == 1
          and not cr.get("recalled") and cr.get("shaken") == 1 and cr.get("legs", 0) >= 1,
          f"exit {code} {cr}\n{text[-800:]}")
    store.close()


async def stop_after_trip():
    """`ctl stop --after-trip` (user 2026-10-07, after a plain stop killed a run mid-store and left 561 boards in the
    pack): the request (meta task_finish naming our UO_TASK_ID) arrives mid-harvest; the run stops harvesting, goes
    home, converts and stores the carried and new logs, and exits 0 at home without starting trip 2."""
    print("\n== stop after trip: a graceful stop mid-harvest -> home, convert, store, exit 0 ==")
    world = World("break")
    task_id = "lumber-sim-stop"
    asked = []

    async def overseer(db):
        while world.harvested < 1:
            await asyncio.sleep(0.2)
        m = memory.Memory(db)
        task_wrap.meta_set(m, task_wrap.finish_key(task_id), json.dumps({"task_id": task_id, "t": time.time()}))
        m.close()
        asked.append(time.time())
    os.environ["UO_TASK_ID"] = task_id
    try:
        text, code, store, _ = await run_scenario(world, "stop_after_trip", [GOOD_TREE, DRY_TREE],
                                                  ["--trips", "2", "--logs-per-trip", "100", "--human", "off"],
                                                  during=overseer)
    finally:
        os.environ.pop("UO_TASK_ID", None)
    eps = store.episodes("lumber")
    check("asked mid-harvest: the harvest stopped early (the good tree still had wood)",
          asked and "stop requested: stopping the harvest" in text and world.good_left > 0,
          f"asked {asked} good_left {world.good_left}")
    check("one trip, 'stop requested: boards stored', exit 0 at home, episode row marked stop_requested",
          code == 0 and "stop requested: boards stored after trip 1" in text and len(eps) == 1
          and eps[0].get("stop_requested") is True and not eps[0].get("break_due") and world.at_home_landing
          and {"harvest", "to_room", "convert", "store"} <= set(eps[0]["phases_s"]),
          f"exit {code}, {len(eps)} episodes, at {world.pos} facet {world.facet}\n{text[-600:]}")
    check("carried and new logs became boards in the chest; nothing left in the pack",
          world.logs == 0 and world.chest_stack is not None
          and world.chest_stack[1] == INITIAL_LOGS + world.harvested,
          f"logs {world.logs} chest {world.chest_stack} harvested {world.harvested}")
    store.close()


async def break_due():
    """docs/OVERSEER.md break_due: the agent gate announces a break mid-harvest; the
    trip ends early at home (carried and new logs stored in the chest as boards), exit 0."""
    print("\n== break due: stop harvesting, convert, store, exit 0 ==")
    world = World("break")
    budget = {"day": datetime.date.today().isoformat(), "active_today_s": 0.0,
              "since_break_s": 7200.0 - BREAK_AFTER_S, "next_break_after_s": 7200.0,
              "break_until": None, "break_due_at": None, "last_active": None,
              "paused": False, "killed": False}
    text, code, store, _ = await run_scenario(world, "break", [GOOD_TREE, DRY_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off",
                                               "--break-soon-min", "0"],
                                              budget=budget)
    eps = store.episodes("lumber")
    check("one trip, 'break due: boards stored', exit 0 (for ctl break) at home, episode row marked break_due",
          code == 0 and "break due: boards stored" in text and "loop complete" not in text
          and len(eps) == 1 and eps[0].get("break_due") is True and world.at_home_landing
          and set(eps[0]["phases_s"]) == {"harvest", "to_room", "convert", "store"},
          f"exit {code}, {len(eps)} episodes, at {world.pos} facet {world.facet}")
    check("the harvest stopped early (the good tree still had wood)",
          "break due: stopping the harvest" in text and world.good_left > 0, str(world.good_left))
    check("carried and new logs became boards in the chest; nothing left in the pack",
          world.chest_stack is not None and world.chest_stack[1] == INITIAL_LOGS + world.harvested
          and world.logs == 0 and not world.pack_boards and world.recalls_home == [HOME_RUNE_POS],
          f"chest {world.chest_stack}, harvested {world.harvested}")
    check("no threat juncture", not [j for j in store.junctures() if j["kind"] == "threat"])
    store.close()


async def break_soon():
    """Live 2026-11-20 19:47 (lumber-20261120-194720-038a): a run started 11.5 min before the break went out, the
    break came due 1.5 min into the harvest and the trip brought 8 boards for two recall charges. With the gate's next
    break within --break-soon-min the run makes no trip: it ends at home, exit 0, for `ctl break`."""
    print("\n== break soon: no trip out right before a break ==")
    world = World("break")
    budget = {"day": datetime.date.today().isoformat(), "active_today_s": 0.0,
              "since_break_s": 7200.0 - BREAK_AFTER_S, "next_break_after_s": 7200.0,
              "break_until": None, "break_due_at": None, "last_active": None,
              "paused": False, "killed": False}
    text, code, store, _ = await run_scenario(world, "break_soon", [GOOD_TREE, DRY_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off"],
                                              budget=budget)
    check("no trip: 'too soon for trip 1', exit 0 at home, no recall out, no episode",
          code == 0 and "too soon for trip 1" in text and not store.episodes("lumber") and world.at_home_landing
          and world.harvested == 0 and world.recalls_home == [],
          f"exit {code}, harvested {world.harvested}, recalls home {world.recalls_home}\n{text[-600:]}")
    store.close()


async def no_harvest():
    """User 2026-10-13 (witcher_26: "Harvesting is not allowed in this area." four times at one stand, and the run
    aborted 3 tiles from a stand that had given 894 logs): the refusal rules that stand's trees out for good and the
    trip goes on at the next stand; it chops there and stores (exit 0), and never comes back to the refused one."""
    print("\n== no-harvest area: the refused stand's trees ruled out, the trip goes on and stores ==")
    world = World("no_harvest")
    world.no_harvest_trees = {(DRY_TREE["x"], DRY_TREE["y"])}
    text, code, store, _ = await run_scenario(world, "no_harvest", [GOOD_TREE, DRY_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"])
    eps = store.episodes("lumber")
    node = store.harvest_node(0, DRY_TREE["x"], DRY_TREE["y"], DRY_TREE["z"]) or {}
    check("one refusal at the dry tree's stand; its tree ruled out for good (not_tree); never a 'no recognised "
          "outcome'", len(world.no_harvest_at) == 1 and node.get("not_tree") == 1
          and "harvesting is not allowed in this area" in text and "no recognised outcome" not in text,
          f"refused at {world.no_harvest_at} node {node}\n{text[-600:]}")
    check("the trip chopped on at the good tree and stored (exit 0)",
          code == 0 and [e["outcome"] for e in eps] == ["stored"] and world.harvested > 0,
          f"exit {code} {[(e['outcome'], e.get('why')) for e in eps]} harvested {world.harvested}")
    store.close()


async def library():
    """docs/research/WORLD_LOCATIONS.md, LUMBER_LOOP.md §12.5: a grove whose nearest landing is the home
    rune library's rune 286. Each trip: from the house into the guild house by our runebook's "DTF Loot Chest" (a
    charge; contract 2026-10-21), walk to the library tome, recall to rune 286 with one of its charges, wait out
    the travel lockout, chop (a player chops nearby), recall home with the runebook's "Logan's House" by name
    (trip 1's first cast is disturbed), convert, store. The travel legs (with the landing) and supplies are
    recorded."""
    print("\n== library: into the guild house, out by its library's tome, home by our runebook; twice ==")
    world = World("library")
    spot = LIB_SPOT
    text, code, store, _ = await run_scenario(world, "library", [LIB_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=spot)
    eps = store.episodes("lumber")
    trav = [e for e in store.job_events("lumber") if e["kind"] == "travel"]
    check("two trips stored, exit 0", code == 0 and "loop complete: 2 trip(s)" in text
          and [e.get("outcome") for e in eps] == ["stored", "stored"], f"exit {code}, {[e.get('outcome') for e in eps]}")
    check("each trip recalled out from the tome's row for rune 286 (gem 110), standing within its 2 tiles; "
          "never by our book's 'Sim Woods' (farther from the grove)",
          world.recalls_out == [RUNE_POS, RUNE_POS] and world.tome_far == 0 and world.recalls_book == [],
          f"{world.recalls_out} far {world.tome_far} book {world.recalls_book}")
    check("each trip recalled into the guild house by the runebook's default 'DTF Loot Chest' first, and home with "
          "its \"Logan's House\" (a charge each); it ends at home on the landing",
          world.recalls_guild == [GUILD_POS, GUILD_POS] and world.recalls_home == [HOME_RUNE_POS, HOME_RUNE_POS]
          and world.at_home_landing,
          f"guild {world.recalls_guild} home {world.recalls_home} at {world.pos}")
    check("everything harvested ended in the chest", world.harvested > 0 and world.chest_stack is not None
          and world.chest_stack[1] == world.harvested and world.logs == 0, f"{world.chest_stack} {world.harvested}")
    check("the travels are job events (into the guild house, out, home, twice, all landed) and the walk out "
          "includes the recalls",
          [e["data"]["leg"] for e in trav] == ["to_library", "out", "home"] * 2 and all(e["data"]["ok"] for e in trav)
          and all(e["walk_out_s"] and e["walk_out_s"] > 2 for e in eps),
          f"{[(e['data'].get('leg'), e['data'].get('to'), e['data'].get('ok')) for e in trav]} "
          f"{[e.get('walk_out_s') for e in eps]}")
    guild = [e["data"] for e in trav if e["data"]["leg"] == "to_library"]
    check("the guild house leg: our runebook, its 'DTF Loot Chest' landing, the library it serves",
          [(d["trip"], d["book"], d["library"], d["landing"]["name"], (d["landing"]["x"], d["landing"]["y"]))
           for d in guild] == [(n, f"0x{RUNEBOOK:08X}", "simhome", GUILD_RUNE_NAME, GUILD_POS) for n in (1, 2)]
          and "in the Sim Rune Library at" in text, str(guild)[:600])
    out = [e["data"] for e in trav if e["data"]["leg"] == "out"]
    home = [e["data"] for e in trav if e["data"]["leg"] == "home"]
    check("each travel event names its trip, spot, book, Witcher rune and the landing (the library row), and "
          "what it cost",
          [(d["trip"], d["spot"], d["book"], d.get("witcher_rune"), d["landing"]["source"], d["landing"]["library"],
            d["landing"]["name"], (d["landing"]["x"], d["landing"]["y"])) for d in out]
          == [(n, "sim", f"0x{TOME:08X}", "286", "library", "simhome", "286 - Midlands Ruins 1 (South)", RUNE_POS)
              for n in (1, 2)]
          and [(d["trip"], d["book"]) for d in home] == [(1, f"0x{RUNEBOOK:08X}"), (2, f"0x{RUNEBOOK:08X}")]
          and all(d["walk_s"] is not None and d["s"] >= d["walk_s"] and isinstance(d["charges"], int)
                  and d["reagents_used"] == {} for d in out),
          str(out)[:600])
    check("a disturbed recall home is recorded: two casts, the first failed, then it landed",
          [[(t["method"], t["ok"], t["failure"]) for t in d["tries"]] for d in home]
          == [[("charge", False, "disturbed"), ("charge", True, None)], [("charge", True, None)]]
          and home[0]["attempts"] == 2 and home[0]["ok"], str(home)[:600])
    rows_ok = len(eps) == 2 and all(
        [leg["leg"] for leg in e["travel"]] == ["to_library", "out", "home"] and e["travel_s"] > 2
        and e["supplies"] == {"library_charges": 1, "own_charges": 2, "recall_casts": 0, "trapped_pouches": 1,
                              "reagents_used": {}}
        and e["lockout_s"] >= LOCKOUT_S and e["players_seen"] >= 1 and "skill_end" in e and "weight_end" in e
        for e in eps)
    check("the trip rows carry the travel legs and their time, the lockout waited, the supplies (a library "
          "charge, two own charges: into the guild house and home; the disturbed cast spent none), the player seen "
          "and the end snapshot",
          rows_ok and world.lockouts == 2 and eps[0]["travel"][2]["tries"][0][1] == "disturbed",
          str([{k: e.get(k) for k in ("travel", "travel_s", "supplies", "lockout_s", "players_seen", "skill_end")}
               for e in eps])[:900])
    tev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "tracking"]
    check("Tracking 0 in the skill list: never tried (no skill use, no click), logged and recorded once",
          world.track_c2s == [] and text.count("tracking unavailable") == 1 and len(tev) == 1
          and tev[0]["unavailable"].startswith("no Tracking skill")
          and all(e["tracking"].get("unavailable") for e in eps), f"{world.track_c2s} {tev}")
    store.close()


async def track_reds():
    """LUMBER_LOOP.md §13 "Tracking reds": the library trip with the Tracking gump, buff and arrows
    as captured live. Hunting murderers starts before going out; the recall out stops it (simulated)
    and the runner turns it back on; mid-chop the hunt finds a red 130 tiles off (logged, no escape),
    then 55 tiles off (the red escape: recall home with our runebook, stop)."""
    print("\n== tracking reds: hunt murderers all run; a far red is logged, a near one sends us home ==")
    import lumber_opt
    world = World("tracking")
    spot = LIB_SPOT
    text, code, store, _ = await run_scenario(world, "tracking", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05", "--track-retry-s", "1"], spot_extra=spot)
    tome_t = next((t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(TOME)), None)
    uses = [t for t, w in world.track_c2s if w == "use"]
    btns = [w for _, w in world.track_c2s if w != "use"]
    begins = [t for t, w in world.track_c2s if w == 6]
    check("Hunting murderers began before going out: the stock UseSkill 38, one step to learn the mode, the short "
          "way on to murderers (4 more), Begin, all before the tome was used",
          tome_t is not None and len(uses) == 1 and uses[0] < tome_t and btns[:6] == [8, 8, 8, 8, 8, 6]
          and begins[0] < tome_t, f"{world.track_c2s} tome at {tome_t}")
    check("the hunt the recall out stopped was turned back on (Begin on the open gump: no skill use), and no "
          "other tracking click in the whole run",
          world.hunt_dropped_t is not None and len(begins) == 2 and begins[1] > world.hunt_dropped_t
          and btns == [8, 8, 8, 8, 8, 6, 6] and len(uses) == 1 and world.hunt["on"],
          f"{world.track_c2s} dropped {world.hunt_dropped_t}")
    check("both mid-chop hits found the red while hunting murderers",
          world.red_hits == [(RED_FAR, True), (RED_NEAR, True)], str(world.red_hits))
    seen = [e["data"] for e in store.job_events("lumber") if e["kind"] == "pk_seen"]
    far = [d for d in seen if d.get("source") == "tracking" and d.get("distance") == RED_FAR]
    near = [d for d in seen if d.get("source") == "tracking" and d.get("distance") == RED_NEAR]
    check("the far hit (130 tiles): a pk_seen event from tracking with the name, serial and arrow, logged only "
          "(beyond the react range 100: no escape, not counted as hazard)",
          len(far) == 1 and far[0]["serial"] == RED and far[0]["name"] == RED_NAME
          and far[0]["x"] == LIB_TREE["stand"][0] + RED_FAR and not far[0]["in_range"] and not far[0]["react"]
          and not far[0]["counted"] and far[0]["spaces"] == RED_FAR and far[0]["mode"] == "murderer players"
          and "logged only" in text, str(far))
    check("the near hit (55 tiles, where Bastet was tracked before his third kill): a second pk_seen for the "
          "same red, in range, reacted, counted",
          len(near) == 1 and near[0]["serial"] == RED and near[0]["in_range"] and near[0]["react"]
          and near[0]["counted"] and len(seen) == 2, str(seen))
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the near hit sent us home: one escape recall with our runebook (the disturbed cast retried), "
          f"reason 'tracking: Lord Red {RED_NEAR} spaces', the red as the threat",
          world.recalls_home == [HOME_RUNE_POS] and len(rec) == 1 and rec[0]["ok"]
          and rec[0]["why"] == f"tracking: {RED_NAME} {RED_NEAR} spaces" and rec[0]["threat"]["serial"] == RED
          and rec[0]["threat"]["kind"] == "red" and rec[0]["attempts"] == 2, str(rec)[:600])
    js = {j["kind"]: j for j in store.junctures()}
    check("urgent threat (action recall, the tracking reason) and pk_escape junctures; the run stopped (exit 1)",
          code == 1 and js.get("threat", {}).get("data", {}).get("action") == "recall"
          and f"tracking: {RED_NAME} {RED_NEAR} spaces" in js["threat"]["summary"] and "pk_escape" in js
          and "escaped by recall" in text, f"exit {code} {[(j['kind'], j['summary']) for j in js.values()]}")
    flee = [e["data"] for e in store.job_events("lumber") if e["kind"] == "flee"]
    check("the threat juncture and its flee event name the tracked red (out of view, so not in the assessment's "
          "threats; live 2026-10-07 juncture 508 listed only the town NPCs in view)",
          (js.get("threat", {}).get("data", {}).get("threat") or {}).get("serial") == RED
          and js["threat"]["data"]["threat"]["name"] == RED_NAME and js["threat"]["data"]["threat"]["kind"] == "red"
          and len(flee) == 1 and (flee[0].get("threat") or {}).get("serial") == RED,
          str(js.get("threat", {}).get("data", {}).get("threat"))[:300])
    eps = store.episodes("lumber")
    tr = (eps[0].get("tracking") or {}) if eps else {}
    check("the trip row has the hunt's coverage: on part of the time (off after the recall until turned back "
          "on), 2 hits, both on murderers, 1 try",
          len(eps) == 1 and tr.get("hits") == 2 and tr.get("murderer_hits") == 2 and tr.get("attempts") == 1
          and 0 < tr.get("on_frac", 0) < 1 and tr["on_s"] > 0 and tr["off_s"] > 0, str(tr))
    sightings = lumber_opt.store_inputs(store)["sightings"]
    t_near = next(e["t"] for e in store.job_events("lumber") if e["kind"] == "pk_seen" and e["data"]["react"])
    check("lumber_opt's hazard counts the near tracked red once, not the far one",
          sightings == [t_near], str(sightings))
    store.close()


async def track_known_pk():
    """User 2026-10-14 (Thugnificent, a known PK since 10-10, was tracked at 97 tiles, logged only, and killed Dan
    45 s later): a known PK found by the hunt triggers the red escape at any distance. The tracking trip with Lord
    Red marked a known PK before the run: the first hit, 130 tiles off (beyond the react range), sends us home."""
    print("\n== tracking a known PK: the far hit sends us home ==")
    world = World("tracking")

    def marked(db):
        store = memory.Memory(db)
        known_pks.mark(store, "Red", None, "attacked us (an earlier run)")    # by name: the label adds "Lord "
        store.close()
    text, code, store, _ = await run_scenario(world, "track_known_pk", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05", "--track-retry-s", "1"], spot_extra=LIB_SPOT,
                                              prepare=marked)
    seen = [e["data"] for e in store.job_events("lumber") if e["kind"] == "pk_seen" and e["data"].get("source")
            == "tracking"]
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the far hit (130 tiles, beyond 100) reacted: out of range, not counted as hazard, but a known PK",
          len(seen) == 1 and seen[0]["distance"] == RED_FAR and not seen[0]["in_range"] and seen[0]["react"]
          and not seen[0]["counted"] and "(a known PK: escaping)" in text, str(seen))
    check(f"one escape recall home, reason 'tracking: known PK {RED_NAME} {RED_FAR} spaces'; the run stopped (exit 1)",
          world.recalls_home == [HOME_RUNE_POS] and rec and rec[-1]["ok"]
          and rec[-1]["why"] == f"tracking: known PK {RED_NAME} {RED_FAR} spaces" and code == 1,
          f"exit {code} {str(rec)[:400]}")
    store.close()



async def library_chased():
    """A creature hunts us down at a library-rune spot (live 2026-10-03, witcher_291: the
    runner converted logs for 12 s under attack, 85 -> 40 hits, then exited in the field).
    Now: escape on foot, it keeps coming -> recall home with our own book at once, no
    conversion, an urgent threat juncture (not pk_escape), exit 1 at home."""
    print("\n== library, chased: a creature keeps coming at a far spot: recall home first, no conversion ==")
    world = World("library")
    world.chaser = True
    spot = LIB_SPOT
    text, code, store, _ = await run_scenario(world, "library_chased", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=spot)
    js = [j for j in store.junctures() if j["source"] == "lumber" and j["severity"] == "urgent"]
    check("it kept coming: recalled home with our runebook at once (the escape recall), exit 1",
          code == 1 and "kept coming after the escape" in text and world.recalls_home
          and world.recalls_home[-1] == HOME_RUNE_POS and "escaped by recall" in text,
          f"exit {code}, home {world.recalls_home}\n{text[-600:]}")
    check("no 10 s log conversion before leaving; home, on the landing, converted and stored there",
          "converting the carried logs before stopping" not in text and world.at_home_landing
          and world.logs == 0 and world.chest_stack is not None and world.chest_stack[1] == world.harvested > 0,
          f"logs {world.logs} chest {world.chest_stack} harvested {world.harvested} at {world.pos}")
    check("an urgent threat juncture says it recalled away (a creature: not a pk_escape)",
          any(j["kind"] == "threat" and "Recalled away" in j["summary"] for j in js)
          and not any(j["kind"] == "pk_escape" for j in js), str([(j["kind"], j["summary"]) for j in js]))
    thefts = [e for e in store.job_events("lumber") if e["kind"] == "theft"]
    pearls = [e for e in thefts if any(it.get("graphic") == 0x0F7A for it in e["data"].get("items") or [])]
    check("the pack loss in the same moment as the flight is booked: a theft job event and a "
          "theft_suspected juncture for the black pearls, even though the run ended in the escape; the event "
          "carries the load just before the loss (the chop's logs, no boards)",
          pearls and pearls[0]["data"].get("carried") == {"logs": LOGS_PER_SUCCESS, "boards": 0}
          and any(j["kind"] == "theft_suspected" for j in store.junctures()),
          str([e["data"] for e in thefts])[:400])
    eps = store.episodes("lumber")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    cr = (eps[0].get("creature") or {}) if eps else {}
    check("the trip row books the creature's cost: one escape, recalled, why; the recall events say a creature",
          cr.get("escapes") == 1 and cr.get("recalled") is True and "kept coming" in (cr.get("why") or "")
          and [d.get("cause") for d in rec] == ["creature", "creature"], f"{cr} {[d.get('cause') for d in rec]}")
    check("the first home recall (disturbed) was one cast, then 'running on' and another that landed; no stop "
          "in the field between them",
          [(d["ok"], d["attempts"]) for d in rec] == [(False, 1), (True, 1)] and cr.get("recall_fails") == 1
          and "disturbed; running on" in text, f"{[(d['ok'], d['attempts']) for d in rec]} {cr}")
    store.close()


# the library spot: a pvp grove by the home library's rune 286 (the landing nearest it), 85 tiles from home
LIB_SPOT = {"area": {"center": [LIB_TREE["x"], LIB_TREE["y"]], "radius": 10}, "pvp": True}
# the gazer's: wider, so the walk-away stays in it
GAZER_SPOT = {"area": {"center": [LIB_TREE["x"], LIB_TREE["y"]], "radius": 20}, "pvp": True}


async def gazer_run():
    """LUMBER_LOOP.md §13 "Running from a creature" (live 2026-10-03: a gazer hit us 4 s after a
    melee-sized walk-away and the trip was recalled home). A gazer (ranged body 22, not in war mode)
    casts at us from 10 tiles mid-chop, once: the runner walks out of its spell range (12) + margin,
    chops on at the far tree, and the trip banks: no recall away, no stop."""
    print("\n== gazer, run: a ranged creature hits once -> walk out of its reach, chop on, bank ==")
    world = World("gazer")
    text, code, store, _ = await run_scenario(world, "gazer_run", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    eps = store.episodes("lumber")
    hits = [e["data"] for e in store.job_events("lumber") if e["kind"] == "monster_hit"]
    check("the trip stored its boards at home, exit 0 (no recall away, no stop)",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and world.at_home_landing
          and not [e for e in store.job_events("lumber") if e["kind"] == "recall"],
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]}\n{text[-800:]}")
    check("the first damage is a monster_hit: the gazer, 10 tiles off, ranged, the only attacker, a run",
          hits and hits[0]["body"] == GAZER_BODY and hits[0]["distance"] == 10 and hits[0]["hits_lost"] == GAZER_DMG
          and hits[0]["ranged"] is True and hits[0]["attackers"] == 1 and hits[0]["action"] == "run"
          and hits[0]["trip"] == 1 and hits[0]["spot"] == "sim" and hits[0]["reach"] == 12, str(hits)[:600])
    m = re.search(r"escaped to \((\d+), (\d+)\)", text)
    to = (int(m[1]), int(m[2])) if m else None
    check("walked out of the spell range (12) + margin, not just the melee flee radius (8)",
          to is not None and world.gazer_pos is not None and world.cheb(world.gazer_pos) > 12
          and max(abs(to[0] - world.gazer_pos[0]), abs(to[1] - world.gazer_pos[1])) > 12, f"{to} {world.gazer_pos}")
    far = [s for s in stand_events(store) if s["anchor"] == [LIB_FAR_TREE["x"], LIB_FAR_TREE["y"]]]
    check("chopped on at a stand by the far tree, outside the gazer's reach; everything in the chest",
          sum(s["successes"] for s in far) >= 1 and world.chest_stack is not None
          and world.chest_stack[1] == world.harvested and world.logs == 0, f"{far} chest {world.chest_stack}")
    check("no hit after the walk-away: at most one more cast landed while walking (walk_on)",
          1 <= len(world.gazer_hits) <= 2 and [h["action"] for h in hits] == ["run", "walk_on"][:len(hits)]
          and len(hits) == len(world.gazer_hits), f"{world.gazer_hits} {[h['action'] for h in hits]}")
    js = [j for j in store.junctures() if j["kind"] == "threat"]
    check("one urgent threat juncture: action escape, with the hit",
          len(js) == 1 and js[0]["data"].get("action") == "escape"
          and (js[0]["data"].get("hit") or {}).get("body") == GAZER_BODY, str([(j["summary"], j["data"].get("action")) for j in js]))
    cr = (eps[0].get("creature") or {}) if eps else {}
    check("the trip row's creature cost: 1 escape (a run), the hits lost, not recalled, no why",
          cr.get("escapes") == 1 and cr.get("runs") == 1 and cr.get("hits_lost") == 100 - world.hits
          and cr.get("recalled") is False and cr.get("why") is None, str(cr))
    store.close()


async def landing_escape():
    """Live 2026-10-05 (Wintertop, a death): a war-mode creature waits by the landing; the runner backs away
    from it at once, then must harvest on out there. It used to run harvest_trip again from the top after the
    escape and set out for the home rune library from the field ("to the rune library: no route"), aborting."""
    print("\n== a creature at the landing: escape on arrival, then harvest on (no trip back to the library) ==")
    world = World("landing_monster")
    text, code, store, _ = await run_scenario(world, "landing_escape", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LANDER_SPOT)
    eps = store.episodes("lumber")
    check("escaped from the creature at the landing, then 'already out at the spot': no second travel, one "
          "recall out, no walk back to the tome",
          "ESCAPE 1/" in text and "already out at the spot" in text and world.recalls_out == [RUNE_POS]
          and "to the rune library: no route" not in text, f"{world.recalls_out}\n{text[-900:]}")
    check("the trip went on out there and ended at home (exit 0), not an abort",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"],
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]}")
    store.close()


async def horse_follows():
    """Live 2026-10-08: after a death the horse followed Dan home on foot instead of resting in the guild house; the
    runner's double-click there got "Your mount refuses to let you ride it while in this area." and, after the recall
    out, it only waited for a resting mount to return: the whole trip went on foot with the horse beside Dan. Here
    the house refuses riding (as the guild house did) and the horse follows the recall out: the runner mounts it at
    the landing. The house shelf lacks the pouches, so the guild house's shelf gives them on the way out."""
    print("\n== horse follows: riding refused at home, mounted at the landing after the recall out ==")
    world = World("ghost_horse")
    world.horse = {"dead": False}
    world.no_ride_home = True
    world.pouch_hue = {}                               # the house shelf lacks the pouches: the guild house's has them
    world.shelf_stock = {"home": 0, "guild": 3}

    def remembered(db):                               # an earlier run knew the horse as ours (live: own_mounts)
        import mount as mount_mod
        mem = memory.Memory(db)
        mount_mod.remember(mem, CHAR_NAME, HORSE, "a horse")
        mem.close()
    text, code, store, _ = await run_scenario(world, "horse_follows", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT, prepare=remembered)
    eps = store.episodes("lumber")
    check("refused at home, then one double-click at the landing: riding out there",
          world.horse_dclicks == ["refused", False] and "from the landing (it followed us out)" in text,
          f"dclicks {world.horse_dclicks}\n{text[-900:]}")
    check("the trip stored (exit 0); no 'mount can't be ridden' juncture",
          code == 0 and [e["outcome"] for e in eps] == ["stored"]
          and not any(j["data"].get("item") == "mount" for j in store.junctures()),
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]}")
    store.close()


async def landing_rests_mount():
    """Live 2026-11-28 15:43:53-15:44:09 (lumber-20261128-154330-2216, witcher_181): the recall out gave Dan his
    horse back ("Your mount returns."), a creature by the landing sent him off at once, and 5 s into the escape's walk
    the server rested the horse ("Your mount finds a quiet place to rest safely.") until he walked out 11 s later.
    mount_after_recall, run after the escape, found no pet in reach and posted a `low_supplies` mount juncture. A
    mount rested since the recall out is `resting`: no double-click, no juncture."""
    print("\n== the mount rests where the landing's escape took us: resting, no mount juncture ==")
    world = World("landing_monster")
    world.horse = {"dead": False}
    world.mount_resting = True                         # resting at home: the recall out gives it back
    world.rest_off_landing = True

    def remembered(db):
        import mount as mount_mod
        mem = memory.Memory(db)
        mount_mod.remember(mem, CHAR_NAME, HORSE, "a horse")
        mem.close()
    text, code, store, _ = await run_scenario(world, "landing_rests_mount", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LANDER_SPOT, prepare=remembered)
    eps = store.episodes("lumber")
    check("rested off the landing after the escape: 'resting where we stand', no double-click, no mount juncture",
          "ESCAPE 1/" in text and world.mount_rested >= 1 and "mount: resting where we stand" in text
          and world.horse_dclicks == [] and not any(j["data"].get("item") == "mount" for j in store.junctures()),
          f"rested {world.mount_rested} dclicks {world.horse_dclicks} "
          f"{[j['data'] for j in store.junctures() if j['data'].get('item') == 'mount']}\n{text[-900:]}")
    check("the trip stored (exit 0); its row's mount: resting",
          code == 0 and [e["outcome"] for e in eps] == ["stored"] and (eps[0].get("mount") or {}).get("resting") is True,
          f"exit {code} {[(e.get('outcome'), e.get('why'), e.get('mount')) for e in eps]}")
    store.close()


async def ghost_horse():
    """Live 2026-10-05 (docs/NOTES.md "Our mount"): our bonded horse's ghost follows us home. Its menu offers Release
    (ours); a ghost can't be ridden and nothing at home revives it (contract 2026-10-21 §6; the rental room did): one
    attention low_supplies juncture (item 'mount': a healer or a stable master revives it), no double-click on the
    ghost, and the trip goes on foot and stores."""
    print("\n== our horse is a ghost: a mount juncture (healer / stable master), the trip goes on foot ==")
    world = World("ghost_horse")
    world.horse = {"dead": True}
    text, code, store, _ = await run_scenario(world, "ghost_horse", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    mj = [j for j in store.junctures() if j["data"].get("item") == "mount"]
    check("its menu asked once (ours: Release), no double-click on the ghost; one attention mount juncture naming "
          "the ghost and who revives it",
          world.horse_menus == 1 and world.horse_dclicks == [] and len(mj) == 1 and mj[0]["severity"] == "attention"
          and "a ghost (a healer or a stable master revives it)" in mj[0]["data"]["why"]
          and "healer or a stable master" in mj[0]["data"]["how"],
          f"menus {world.horse_menus} dclicks {world.horse_dclicks} {mj}")
    check("the trip went on foot and stored (exit 0); its row's mount: not riding",
          code == 0 and [e["outcome"] for e in eps] == ["stored"]
          and (eps[0].get("mount") or {}).get("pet") == "0x0154FE11" and eps[0]["mount"].get("mounted") is False
          and not world.mounted and world.at_home_landing,
          f"exit {code} {[(e.get('outcome'), e.get('why'), e.get('mount')) for e in eps]}\n{text[-600:]}")
    store.close()


async def hatchet_swap():
    """User 2026-10-08 (a worn lone hatchet broke 1528 logs into a trip): before a trip the runner reads its hatchets'
    uses (single clicks: "(N uses remaining)") and needs the quota's worth at 5 logs a success. A hatchet with 10 uses
    for a 100-log trip (20 needed): into the house chest, and the house shelf's Resupply gives the loadout's fresh one;
    the trip chops with it and stores."""
    print("\n== hatchet swap: too few uses for the trip -> the worn one into the chest, a fresh one from the shelf ==")
    world = World("library")
    world.shelf_stock = {"home": 0, "guild": 0}
    world.hatchet_left = {HATCHET: 10}
    world.loadout_hatchets, world.shelf_hatchets = 1, {"home": 1, "guild": 0}
    text, code, store, _ = await run_scenario(world, "hatchet_swap", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    hk = (eps[0].get("hatchets") or {}) if eps else {}
    fresh = SHELF_HATCHETS[0]
    check("the worn hatchet (10 uses) went into the chest; the shelf gave a fresh one (1375), read by a click",
          (HATCHET, 10) in world.chest_items and fresh in world.hatchet_left and (HATCHET, 10) in world.hatchet_clicks
          and (fresh, HATCHET_USES) in world.hatchet_clicks, f"chest {world.chest_items} clicks {world.hatchet_clicks}")
    check("the trip row: 20 uses needed, the swap, 1375 carried; chopped with the fresh one and stored (exit 0)",
          hk.get("need") == 20 and hk.get("have") == HATCHET_USES and hk.get("swapped") == [
              {"serial": f"0x{HATCHET:08X}", "uses": 10}] and world.hatchet_left[fresh] < HATCHET_USES
          and code == 0 and [e["outcome"] for e in eps] == ["stored"],
          f"exit {code} {hk} left {world.hatchet_left}\n{text[-700:]}")
    store.close()


async def hatchet_back():
    """Live 2026-10-11 (lumber-20261011-194604-aa35): the lone hatchet, short of the trip's uses, went into the chest for
    a fresh one; the shelf had none ("Unable to resupply: no items available.") and the trip went out without a
    hatchet. Now the shelf out of hatchets brings the chest's back: the worn one returns to the pack and the trip goes
    with it (a low_supplies juncture for the shortfall)."""
    print("\n== hatchet back: the shelf has none -> the hatchet just put away comes back out of the chest ==")
    world = World("library")
    world.shelf_stock = {"home": 0, "guild": 0}
    world.hatchet_left = {HATCHET: 10}
    world.loadout_hatchets, world.shelf_hatchets = 1, {"home": 0, "guild": 0}
    text, code, store, _ = await run_scenario(world, "hatchet_back", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "200", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    hk = (eps[0].get("hatchets") or {}) if eps else {}
    low = [j["data"] for j in store.junctures() if j["data"].get("item") == "hatchet uses"]
    check("the worn one into the chest, the shelf had none, the worn one back out of the chest into the pack",
          hk.get("swapped") == [{"serial": f"0x{HATCHET:08X}", "uses": 10}]
          and hk.get("from_chest") == [{"serial": f"0x{HATCHET:08X}", "uses": 10}] and not world.chest_axes,
          f"{hk} chest {world.chest_axes}\n{text[-700:]}")
    check("the trip went with it: chopped (a use spent, or it broke)",
          bool(eps) and (world.hatchet_left.get(HATCHET, 10) < 10 or HATCHET in world.broke),
          f"left {world.hatchet_left} broke {world.broke}")
    check("a low_supplies juncture: 10 uses carried for the 40 the trip may take",
          [(d["have"], d["need"]) for d in low] == [(10, 40)], str(low))
    store.close()


async def hatchet_chest():
    """The shelf out of hatchets, a spare in the house chest: the chest is read first (since 2026-10-31), its
    hatchets come into the pack, the most uses first, until the trip's quota is covered; the trip chops and stores."""
    print("\n== hatchet chest: the shelf has none -> a spare from the chest covers the trip ==")
    world = World("library")
    world.shelf_stock = {"home": 0, "guild": 0}
    world.hatchet_left = {HATCHET: 10}
    world.chest_axes = {CHEST_HATCHET: HATCHET_USES}
    world.loadout_hatchets, world.shelf_hatchets = 1, {"home": 0, "guild": 0}
    text, code, store, _ = await run_scenario(world, "hatchet_chest", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    hk = (eps[0].get("hatchets") or {}) if eps else {}
    check("the chest's spare (1375 uses) came into the pack and covered the 20; the trip stored (exit 0)",
          CHEST_HATCHET in world.hatchet_left and {"serial": f"0x{CHEST_HATCHET:08X}", "uses": HATCHET_USES}
          in (hk.get("from_chest") or []) and hk.get("have", 0) >= 20 and code == 0
          and [e["outcome"] for e in eps] == ["stored"],
          f"exit {code} {hk} chest {world.chest_axes}\n{text[-700:]}")
    check("no low_supplies juncture about hatchets",
          not any(j["data"].get("item") == "hatchet uses" for j in store.junctures()))
    store.close()


async def hatchet_none():
    """No hatchet can be had (the shelf has none, the one put away won't come back out of the chest): no trip. The run
    stops at home (exit 1) with a low_supplies juncture instead of recalling out without a hatchet."""
    print("\n== hatchet none: no hatchet anywhere -> no trip, the run ends at home ==")
    world = World("library")
    world.shelf_stock = {"home": 0, "guild": 0}
    world.hatchet_left = {HATCHET: 10}
    world.chest_axes_locked = True
    world.loadout_hatchets, world.shelf_hatchets = 1, {"home": 0, "guild": 0}
    text, code, store, _ = await run_scenario(world, "hatchet_none", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    low = [j["data"] for j in store.junctures() if j["data"].get("item") == "hatchet uses"]
    check("no trip: exit 1 'no hatchet carried', still at home on the landing (no recall), no episode",
          code == 1 and "no hatchet carried" in text and world.at_home_landing and not world.recalls_guild
          and not store.episodes("lumber"), f"exit {code} at {world.pos} facet {world.facet}\n{text[-700:]}")
    check("a low_supplies juncture with 0 uses", [d["have"] for d in low] == [0], str(low))
    store.close()


async def hatchet_breaks():
    """A hatchet breaking mid-trip ("You broke your axe.") with a spare in the pack: the uses check counts both (2 +
    1375 for the 20 a 100-log trip needs), the worn one breaks on its 2nd success and the chopping goes on with the
    spare; the trip stores (live 2026-10-08 the lone hatchet broke and the run aborted)."""
    print("\n== hatchet breaks: the spare takes over, the trip goes on ==")
    world = World("library")
    world.hatchet_left = {HATCHET: 2, SPARE_HATCHET: HATCHET_USES}
    text, code, store, _ = await run_scenario(world, "hatchet_breaks", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    check("the worn one broke; the spare chopped on; the trip stored (exit 0), no juncture about hatchets",
          world.broke == [HATCHET] and world.hatchet_left.get(SPARE_HATCHET, HATCHET_USES) < HATCHET_USES
          and code == 0 and [e["outcome"] for e in eps] == ["stored"]
          and not any(j["data"].get("item") == "hatchet uses" for j in store.junctures()),
          f"exit {code} broke {world.broke} left {world.hatchet_left}\n{text[-700:]}")
    store.close()


async def gazer_rehit():
    """The same gazer outranges the walk-away (it casts from 20 tiles in this simulation): it hits again while
    we watch after the leg (the escape's LEASH_LOOK_S), so its reach is learned as that distance and it 'kept
    coming' -> recall home at once, no conversion, exit 1."""
    print("\n== gazer, re-hit: still hit after the escape leg -> recall home, no conversion ==")
    world = World("gazer")
    world.gazer_range = 20
    text, code, store, _ = await run_scenario(world, "gazer_rehit", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    hits = [e["data"] for e in store.job_events("lumber") if e["kind"] == "monster_hit"]
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("first hit: a run; a second hit during the escape (walking on), then home: 'it kept coming'",
          hits and hits[0]["action"] == "run" and len(hits) >= 2 and hits[1]["walking"]
          and "kept coming" in text, str([(h["action"], h.get("why"), h["since_run_s"]) for h in hits]))
    check("recalled home with our book (the escape recall, cause creature), exit 1",
          code == 1 and world.recalls_home == [HOME_RUNE_POS] and len(rec) == 1 and rec[0]["ok"]
          and rec[0]["cause"] == "creature" and "escaped by recall" in text,
          f"exit {code} home {world.recalls_home} {str(rec)[:300]}\n{text[-600:]}")
    check("no conversion in the field; home, on the landing, converted and stored there",
          "converting the carried logs before stopping" not in text and world.at_home_landing
          and world.logs == 0 and world.chest_stack is not None and world.chest_stack[1] == world.harvested > 0,
          f"logs {world.logs} chest {world.chest_stack} harvested {world.harvested} at {world.pos}")
    js = [j for j in store.junctures() if j["source"] == "lumber" and j["severity"] == "urgent"]
    check("urgent threat juncture 'Recalled away' (a creature: no pk_escape)",
          any(j["kind"] == "threat" and "Recalled away" in j["summary"] for j in js)
          and not any(j["kind"] == "pk_escape" for j in js), str([(j["kind"], j["summary"]) for j in js]))
    eps = store.episodes("lumber")
    cr = (eps[0].get("creature") or {}) if eps else {}
    check("the trip row: aborted; creature escapes 1, hits lost, recalled, why",
          len(eps) == 1 and eps[0]["outcome"] == "aborted" and cr.get("escapes") == 1
          and cr.get("hits_lost", 0) >= 2 * GAZER_DMG and cr.get("recalled") is True
          and "kept coming" in (cr.get("why") or ""), str(cr))
    store.close()


async def gazer_reflect():
    """LUMBER_LOOP.md §13 "Spells on us" (live 2026-10-03 witcher_280: a gazer larva's first spell was
    taken by Magic Reflection, the runner kept it on 'watch' and reacted only to the next one's -14,
    7.75 s after first sight). The same gazer's first spell lands on Magic Reflection: the server's
    "Magic reflect removed." and the 0xC0 0x37B9 on us, no hits lost. The runner runs at that spell (a
    monster_hit with spells, 0 hits lost), out of the gazer's reach, before any damage; the trip banks."""
    print("\n== gazer, reflected: a spell that costs no hits is an attack -> walk out of its reach, bank ==")
    world = World("gazer")
    world.reflect = True
    text, code, store, _ = await run_scenario(world, "gazer_reflect", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    eps = store.episodes("lumber")
    hits = [e["data"] for e in store.job_events("lumber") if e["kind"] == "monster_hit"]
    check("Magic Reflection took the first spell", len(world.reflected) == 1, str(world.reflected))
    check("the trip stored its boards at home, exit 0 (no recall away, no stop)",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and world.at_home_landing
          and not [e for e in store.job_events("lumber") if e["kind"] == "recall"],
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]}\n{text[-800:]}")
    check("the spell is a monster_hit: the gazer, 10 tiles off, ranged, the only attacker, no hits lost, a run",
          hits and hits[0]["body"] == GAZER_BODY and hits[0]["distance"] == 10 and hits[0]["hits_lost"] == 0
          and hits[0]["spells"] >= 1 and hits[0]["ranged"] is True and hits[0]["attackers"] == 1
          and hits[0]["action"] == "run", str(hits)[:600])
    check("it ran at the spell, before any damage: at most one more cast landed while walking (walk_on)",
          len(world.gazer_hits) <= 1 and [h["action"] for h in hits] == ["run", "walk_on"][:len(hits)]
          and len(hits) == 1 + len(world.gazer_hits), f"{world.gazer_hits} {[h['action'] for h in hits]}")
    js = [j for j in store.junctures() if j["kind"] == "threat"]
    check("the threat juncture: action escape, the spell's hit, and `attackers` names the gazer",
          len(js) == 1 and js[0]["data"].get("action") == "escape"
          and js[0]["data"].get("attackers") == [f"0x{GAZER:08X}"]
          and (js[0]["data"].get("hit") or {}).get("spells", 0) >= 1, str([(j["summary"], j["data"].get("attackers"))
                                                                          for j in js]))
    check("the juncture says it was a spell, -0", js and "spell by" in js[0]["summary"] and ": -0," in js[0]["summary"],
          str([j["summary"] for j in js]))
    store.close()


async def unseen_caster():
    """Live 2026-10-08 (witcher_86, juncture 536): a gargoyle cast from just past the view edge; its Flamestrike
    (-27) landed 1.1 s after the world model pruned it, nothing in view could have hit us, and the runner recalled
    home. User: move out of its range, heal and carry on. Here a gargoyle shows CASTER_OFF tiles west, past the view
    range, is pruned at once, and its Flamestrike lands 1 s later: it is the attacker (threats.unseen_attackers);
    the runner walks out of its reach from its last tile, chops on at the far tree and stores. No recall."""
    print("\n== unseen caster: a spell from a creature just out of view -> walk out of its reach, chop on ==")
    world = World("gazer")
    world.unseen_caster = True
    text, code, store, _ = await run_scenario(world, "unseen_caster", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    eps = store.episodes("lumber")
    hits = [e["data"] for e in store.job_events("lumber") if e["kind"] == "monster_hit"]
    leash = [e["data"] for e in store.job_events("lumber") if e["kind"] == "leash"]
    check("the Flamestrike landed once", len(world.caster_hits) == 1, str(world.caster_hits))
    check("the trip stored its boards at home, exit 0 (no recall away, no stop)",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and world.at_home_landing
          and not [e for e in store.job_events("lumber") if e["kind"] == "recall"],
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]}\n{text[-800:]}")
    check("the hit is the gargoyle's, out of view at its last tile (26 off), ranged, the only attacker, a run; the "
          "-27 after it while walking (walk_on)",
          hits and hits[0]["serial"] == f"0x{CASTER:08X}" and hits[0]["body"] == CASTER_BODY and hits[0]["unseen"]
          and hits[0]["distance"] == CASTER_OFF and hits[0]["ranged"] is True and hits[0]["attackers"] == 1
          and [h["action"] for h in hits] == ["run", "walk_on"][:len(hits)]
          and sum(h["hits_lost"] for h in hits) == CASTER_DMG, str(hits)[:900])
    m = re.search(r"escaped to \((\d+), (\d+)\)", text)
    to = (int(m[1]), int(m[2])) if m else None
    check("walked out of its learned reach (the 26 tiles it hit from) from its last tile; shaken off 'out of view all "
          "along' (no leash measured)",
          to is not None and max(abs(to[0] - world.gazer_pos[0]), abs(to[1] - world.gazer_pos[1])) > CASTER_OFF
          and [lv["how"] for lv in leash] == ["out of view all along"],
          f"{to} {world.gazer_pos} {[lv.get('how') for lv in leash]}")
    far = [s for s in stand_events(store) if s["anchor"] == [LIB_FAR_TREE["x"], LIB_FAR_TREE["y"]]]
    check("chopped on at the far tree, outside its reach; everything in the chest",
          sum(s["successes"] for s in far) >= 1 and world.chest_stack is not None
          and world.chest_stack[1] == world.harvested and world.logs == 0, f"{far} chest {world.chest_stack}")
    store.close()


async def pacer():
    """Live 2026-10-08 (witcher_336, a death): a mounted gloomwood hunter kept 9-10 tiles off as Dan ran and shot
    every 2.26 s; each recall, cast ~1 s after an arrow, was disturbed by the next, and running 14 tiles first
    gained nothing. Here an archer keeps ARCHER_DIST tiles off and shoots every ARCHER_S; a shot during a home
    recall's cast disturbs it. Once it has shot twice with us moved on (a pacer), the runner stops running and
    presses the recall the moment its next arrow lands: the cast completes before the next one."""
    print("\n== pacer: a ranged creature that keeps its distance -> recall timed right after its shot ==")
    world = World("gazer")
    world.archer = True
    world.home_disturbed = 1                         # no scripted disturbance: only the archer's arrows disturb
    text, code, store, _ = await run_scenario(world, "pacer", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    hits = [e["data"] for e in store.job_events("lumber") if e["kind"] == "monster_hit"]
    check("it was taken for a pacer: no running before the recall, the press timed on its shot",
          "keeps its distance" in text and "shot landed" in text, text[-1500:])
    check("home by recall (exit 1, the trip aborted); the timed cast landed at once, no arrow disturbed it",
          code == 1 and world.recalls_home == [HOME_RUNE_POS] and world.disturbed == 0
          and rec and rec[-1]["ok"] and [t["failure"] for t in rec[-1]["tries"]] == [None],
          f"exit {code} home {world.recalls_home} disturbed {world.disturbed} {[(r['ok'], r['tries']) for r in rec]}")
    check("every arrow is a monster_hit row blamed on the archer, those during the recall too (action 'recall')",
          len(hits) >= len(world.archer_shots) - 1 and "recall" in [h["action"] for h in hits]
          and all(h["attacker_serials"] == [f"0x{ARCHER:08X}"] for h in hits),
          f"{len(world.archer_shots)} shots {[(h['action'], h['hits_lost'], h['attacker_serials']) for h in hits]}")
    store.close()


async def wary():
    """A war-mode creature (known aggressive) stands 2 tiles from the nearest tree, 13 from us: that
    tree waits while it is around; the runner chops the farther west tree first, comes back to the
    near one once the creature has gone, and banks. No damage, no escape."""
    print("\n== wary: an aggressive creature by the nearest tree -> chop one away from it first ==")
    world = World("wary")
    text, code, store, _ = await run_scenario(world, "wary", [GOOD_TREE, WEST_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    targets = world.chopped                              # (tree the server chopped, time)
    good = (GOOD_TREE["x"], GOOD_TREE["y"])
    check("the first tree chopped is the west one, not the nearer tree by the creature",
          targets and targets[0][0] == (WEST_TREE["x"], WEST_TREE["y"])
          and "choosing a tree away from it" in text, str([x for x, _ in targets][:4]))
    check("the near tree was chopped only after the creature had gone",
          world.wary_left_t is not None and any(x == good for x, _ in targets)
          and all(t > world.wary_left_t for x, t in targets if x == good), str(targets)[:400])
    eps = store.episodes("lumber")
    cr = (eps[0].get("creature") or {}) if eps else {}
    check("stored, exit 0; no threat juncture, no escape; the trip row counts the tree left alone",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and world.chest_stack is not None
          and not [j for j in store.junctures() if j["kind"] == "threat"]
          and cr.get("escapes") == 0 and cr.get("avoided_trees", 0) >= 1, f"exit {code} {cr}\n{text[-600:]}")
    store.close()


async def idle_mob():
    """User 2026-10-05: never move into aggro range of a creature we can see. The wary scenario's creature, idle (no
    war mode, its aggression unknown): the tree 2 tiles from it waits all the same (AGGRO_R), the west tree first,
    the near one only after it has gone. No threat, no escape."""
    print("\n== an idle creature by the nearest tree -> chop one away from it first ==")
    world = World("wary")
    world.wary_flags = 0
    text, code, store, _ = await run_scenario(world, "idle_mob", [GOOD_TREE, WEST_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    targets = world.chopped
    good = (GOOD_TREE["x"], GOOD_TREE["y"])
    check("the idle creature's tree waited: the west tree first, the near one only after it had gone",
          targets and targets[0][0] == (WEST_TREE["x"], WEST_TREE["y"]) and "choosing a tree away from it" in text
          and world.wary_left_t is not None and all(t > world.wary_left_t for x, t in targets if x == good),
          str([x for x, _ in targets][:4]))
    eps = store.episodes("lumber")
    check("stored, exit 0; no threat juncture, no escape",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"]
          and not [j for j in store.junctures() if j["kind"] == "threat"], f"exit {code}\n{text[-600:]}")
    store.close()


async def zone_on_way():
    """Live 2026-10-05 (witcher_23): an air dragon came back into view by the tree we were walking to; the walk
    replanned round it and went on to that tree, and it found us there. Now: the idle creature shows up by the
    near tree while we walk to it; the walk ends ("a creature's zone covers it now") and the west tree comes first."""
    print("\n== a creature shows up by the tree we walk to -> drop it, chop away from it ==")
    world = World("wary")
    world.wary_flags, world.wary_late = 0, True
    text, code, store, _ = await run_scenario(world, "zone_on_way", [GOOD_TREE, WEST_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    targets = world.chopped
    check("it showed up on the way; the walk to the near tree ended, the west tree was chopped first",
          world.wary_shown and "a creature's zone covers it now" in text
          and targets and targets[0][0] == (WEST_TREE["x"], WEST_TREE["y"]), str([x for x, _ in targets][:4]))
    eps = store.episodes("lumber")
    check("stored, exit 0; no threat juncture",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"]
          and not [j for j in store.junctures() if j["kind"] == "threat"], f"exit {code}\n{text[-600:]}")
    store.close()


async def red_aim():
    """LUMBER_LOOP.md §13 "Blind waits" (live 2026-10-03: Bastet came into view during the chop's 2.1 s
    aim pause; the runner answered the cursor, then recalled 2.5 s after sight and was hit out of the
    cast). Since 2026-10-04 the aim is a script's ~0.1 s (humanize SCRIPT_MEDIAN), so a red comes into
    view RED_AIM_S after the chop's cursor, while it is up (normal profile, full pace): whichever read
    sees him first (the cursor's wait or the aim pause), the cursor goes with the stock 0x6C cancel and no
    chop target is answered after him. Since 2026-10-06 (option E) a red within spell range (8 tiles) is
    run from first: the first step away within REACT_MAX_S of sight, the book only PLAYER_RECALL_GAP off."""
    print("\n== red while the chop cursor is up: cancel it, run out of his spell range, recall ==")
    world = World("red_aim")
    world.late_blast = True                       # live 2026-10-06: the PK's Explosion went off on us at home
    spot = LIB_SPOT
    text, code, store, rows = await run_scenario(world, "red_aim", [LIB_TREE],
                                                 ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                                  "--seed", "5", "--regrow-min", "0.05"], spot_extra=spot)
    red = world.red_t
    after = [(p, t) for p, t in zip(world.c2s, world.c2s_t) if red is not None and t >= red]
    targets = [(parse_packet("c2s", p), t) for p, t in after if p[0] == 0x6C]
    cancels = [t for f, t in targets if f["x"] == 0x7FFFFFFF]
    answers = [f for f, t in targets if f["x"] != 0x7FFFFFFF]
    step = next((t for p, t in after if p[0] == 0x02), None)
    lat = None if step is None else round(step - red, 3)
    check("the red came into view (RED_AIM_S after the chop's cursor)", red is not None, text[-800:])
    check("the chop cursor was cancelled (stock 0x6C cancel, once) before the first step away, and no chop target "
          "was answered after the red appeared",
          len(cancels) == 1 and step is not None and cancels[0] < step and answers == [],
          f"cancels {cancels} answers {answers} step {step}")
    check(f"the run away started within {REACT_MAX_S} s of the red's 0x20 (simulator clock): {lat} s",
          lat is not None and lat <= REACT_MAX_S, str(lat))
    check(f"the book was only pressed {PLAYER_RECALL_GAP}+ tiles from the red (option E)",
          world.book_dists and min(world.book_dists) >= PLAYER_RECALL_GAP, str(world.book_dists))
    check("the proxy cleared the client's copy of the cursor (fabricated S2C cancel)",
          any(r.get("ev") == "target_cancel_client" for r in rows))
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the recall events: the last landed home, the red as the threat",
          world.recalls_home == [HOME_RUNE_POS] and rec and rec[-1]["ok"]
          and rec[-1]["threat"]["serial"] == BASTET and rec[-1]["threat"]["kind"] == "red", str(rec)[:600])
    check("the run stopped after the escape (exit 1, pk_escape juncture)",
          code == 1 and "escaped by recall" in text
          and any(j["kind"] == "pk_escape" for j in store.junctures()), f"exit {code}")
    check("the PK's Explosion landing on us at home (-31, its sound on our tile, no pouch of ours gone off) neither "
          "kept us from storing nor read as a thief: to the landing, stored",
          world.hits == 69 and world.at_home_landing and "THIEF" not in text and "after the recall home" not in text,
          f"hits {world.hits} at {world.pos}\n{text[-600:]}")
    print(f"  sim latency: red 0x20 -> cancel {round(cancels[0] - red, 3) if cancels else None} s, "
          f"-> first step {lat} s; book at {world.book_dists} tiles")
    store.close()


async def field_foe(tag, title, foe_why, calm_who):
    """faction / precast (user, 2026-10-06, after run 16's death at witcher_66): at the library spot (pvp)
    someone harmless shows up first (calm_who), CALM_S later the foe within spell range: the run away
    starts within REACT_MAX_S of the foe's tag / words (option E), the book only PLAYER_RECALL_GAP off;
    nothing for the harmless one; the foe in the recall event and a pk_seen sighting. Returns (world,
    store, text) for the scenario's own checks."""
    print(f"\n== {title} ==")
    world = World(tag)
    text, code, store, _ = await run_scenario(world, tag, [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                               "--seed", "5", "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    calm, foe = world.calm_t, world.red_t
    sent = [(p, t) for p, t in zip(world.c2s, world.c2s_t) if calm is not None and t >= calm]
    books = [t for p, t in sent if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)]
    step = next((t for p, t in sent if p[0] == 0x02 and foe is not None and t >= foe), None)
    lat = None if step is None else round(step - foe, 3)
    check(f"{tag}: nothing for {calm_who}; the run away started within {REACT_MAX_S} s of the foe ({lat} s), "
          f"the book only {PLAYER_RECALL_GAP}+ tiles from him",
          foe is not None and books and books[0] >= foe and lat is not None and lat <= REACT_MAX_S
          and world.book_dists and min(world.book_dists) >= PLAYER_RECALL_GAP,
          f"calm {calm} foe {foe} step {step} books {books} at {world.book_dists}")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    seen = [e["data"] for e in store.job_events("lumber") if e["kind"] == "pk_seen"]
    check(f"{tag}: the recall that landed names the foe and why ({foe_why}); one pk_seen sighting, the foe's",
          rec and rec[-1]["ok"] and rec[-1]["threat"]["serial"] == FOE and foe_why in rec[-1]["threat"]["reason"]
          and [s["serial"] for s in seen] == [FOE], f"{str(rec)[:400]} seen {[s['serial'] for s in seen]}")
    check(f"{tag}: the run stopped after the escape (exit 1, pk_escape), at home",
          code == 1 and any(j["kind"] == "pk_escape" for j in store.junctures()) and world.at_home_landing,
          f"exit {code} at {world.pos}")
    return world, store, text


async def faction():
    world, store, text = await field_foe("faction", "a faction-tagged player in view at a pvp spot: recall at once",
                                         "faction tag [Cambria]", "a guildmate with a faction tag")
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "faction_waypost"]
    row = next((r for r in store.lumber_spot_rows() if r["id"] == "sim"), None)
    check("the faction waypost marker in view: a faction_waypost event, the spot marked a faction zone (lumber_opt)",
          len(ev) == 1 and ev[0]["label"] == "FACTION WP 17" and row is not None
          and (row["data"].get("faction_zone") or {}).get("label") == "FACTION WP 17" and row["status"] == "active",
          f"{ev} {row}")
    store.close()


async def faction_lone():
    """User 2026-10-09 ("we're recalling away from blues too much"): a lone faction-tagged blue 16 tiles off, no
    waypost, no group, isn't fled from: watched, the trip chops on and stores. The same blue coming 3 tiles nearer
    is: home ("closing in")."""
    print("\n== faction, lone: a tagged blue far off is watched; one closing in is fled from ==")
    for mode in ("stay", "close"):
        world = World("faction")
        world.lone = mode
        text, code, store, _ = await run_scenario(world, f"faction_lone_{mode}", [LIB_TREE],
                                                  ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                                   "--seed", "5", "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
        rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall" and e["data"].get("threat")]
        if mode == "stay":
            check("a lone tagged blue at 16 tiles: watched (logged once), no recall from him, the trip stored (exit 0)",
                  world.red_t is not None and "[Cambria] at 16 tiles (faction tag, alone)" in text and not rec
                  and code == 0 and [e["outcome"] for e in store.episodes("lumber")] == ["stored"],
                  f"exit {code} rec {str(rec)[:300]}\n{text[-900:]}")
        else:
            check("the same blue 3 tiles nearer by his own moves: recalled from, 'closing in'",
                  rec and rec[-1]["ok"] and rec[-1]["threat"]["serial"] == FOE
                  and "closing in" in rec[-1]["threat"]["reason"], f"exit {code} {str(rec)[:400]}\n{text[-900:]}")
        store.close()


async def known_pk():
    """User 2026-10-10 (after the blue gorilkaenjoyer killed Dan): known PKs are fled on sight. faction_lone 'stay''s
    blue, 16 tiles off and only watched there, was marked by an earlier run with his serial (the simulator sends his
    name only as speech, no click label; name matching is test_threats' test_known_pks): recalled from on sight,
    the reason "known PK"."""
    print("\n== known PK: a blue who attacked us before is recalled from on sight, 16 tiles off ==")

    def marked(db):
        store = memory.Memory(db)
        known_pks.mark(store, "Bee Loga", FOE, "attacked us (an earlier run)")
        store.close()
    world = World("faction")
    world.lone = "stay"
    text, code, store, _ = await run_scenario(world, "known_pk", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                               "--seed", "5", "--regrow-min", "0.05"], spot_extra=LIB_SPOT,
                                              prepare=marked)
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall" and e["data"].get("threat")]
    check("recalled from Bee Loga at 16 tiles as a known PK",
          rec and rec[-1]["ok"] and rec[-1]["threat"]["serial"] == FOE and "known PK" in rec[-1]["threat"]["reason"]
          and rec[-1]["threat"]["distance"] >= 15, f"exit {code} {str(rec)[:400]}\n{text[-900:]}")
    store.close()


async def precast():
    _, store, _ = await field_foe("precast", "a player saying a harmful spell's words near us: recall at once",
                                  "Explosion", "a blue healing himself")
    store.close()


async def flee_aid():
    """LUMBER_LOOP.md §13 "Healing on the run" (user request 2026-10-06, the Razor 'PK Getaway' script): at the
    library spot a red comes into view within spell range and PK_HURT_S later his spells land: hits 100 -> 55,
    poisoned (0x17 for us), paralyzed (our 0x20 flags 0x21, steps refused). Running from him the runner pops a
    live trapped pouch (it breaks the paralysis), drinks a cure, then a heal potion; the book's double-click never
    within 0.5 s of a potion or pouch click (the server's action delay); the recall home lands (the first is
    disturbed and recast); no potion read as stolen."""
    print("\n== flight aid: paralyzed, poisoned, hurt by a red: pouch, cure, heal on the run; then the recall ==")
    world = World("flee_aid")
    text, code, store, _ = await run_scenario(world, "flee_aid", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                               "--seed", "5", "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    hurt = world.hurt_t
    clicks = world.aid_clicks
    kinds = [k for _, k, _ in clicks]
    books = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)
             and hurt is not None and t >= hurt]
    check("the red's spells landed (hits 55, poisoned, paralyzed)", hurt is not None, text[-800:])
    pouch_t = next((t for t, k, frozen in clicks if k == "pouch" and frozen), None)
    moved = [t for t, ok in world.steps if ok and world.unfrozen_t is not None and t > world.unfrozen_t
             and (not books or t < books[0])]
    check("a live trapped pouch double-clicked while paralyzed, and the run went on afterwards (steps taken)",
          pouch_t is not None and world.unfrozen_t is not None and len(moved) >= 2,
          f"clicks {kinds} unfrozen {world.unfrozen_t} steps after {len(moved)} refused "
          f"{sum(1 for _, ok in world.steps if not ok)}")
    check("the cure before the heal (a heal potion does nothing while poisoned); no heal refused",
          "cure" in kinds and "heal" in kinds and kinds.index("cure") < kinds.index("heal") and not world.poisoned
          and "You can not heal" not in text, str(kinds))
    heal_t = next((t for t, k, _ in clicks if k == "heal"), None)
    check("the heal potion drunk on the run, before the first book double-click",
          heal_t is not None and books and heal_t < books[0], f"heal {heal_t} books {books}")
    gaps = []
    for b in books:
        before = [t for t, _, _ in clicks if t <= b]
        gaps.append(round(b - before[-1], 3) if before else None)
    check("every runebook double-click 0.5 s or more after the last potion/pouch click before it",
          books and all(g is None or g >= 0.5 for g in gaps), f"gaps {gaps}")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the recall home landed (the red as the threat)", world.recalls_home == [HOME_RUNE_POS] and rec
          and rec[-1]["ok"] and rec[-1]["threat"]["serial"] == BASTET, str(rec)[:600])
    junc = [j["kind"] for j in store.junctures()]
    check("no theft_suspected: the potions drunk were declared to the ledger; the pk_escape juncture",
          "theft_suspected" not in junc and "pk_escape" in junc and "THIEF" not in text, str(junc))
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "flee_aid"]
    check("flee_aid job events: pouch (frozen), cure (poisoned), heal (running), with hits and stamina",
          [e["kind"] for e in ev][:3] == ["pouch", "cure", "heal"] and ev[0]["frozen"] and ev[1]["poisoned"]
          and not ev[2]["standing"] and ev[2]["hits"] is not None and ev[2]["hits_max"] == 100
          and all(k in ev[0] for k in ("stam", "stam_max", "trip", "spot", "why")), str(ev)[:800])
    check("potions spent: one cure, one heal", [n for _, n in world.potions.values()] == [4, 4, 5],
          str(world.potions))
    check("the run stopped after the escape (exit 1), at home", code == 1 and world.at_home_landing,
          f"exit {code} at {world.pos}")
    print(f"  sim: hurt -> {[(k, round(t - hurt, 2), f) for t, k, f in clicks] if hurt else None}; book gaps {gaps}")
    store.close()


async def escape_heal():
    """User 2026-10-11 (Dan's death at witcher_180: hits 63 -> 41 -> 24 -> 4 with 100 mana unused while 12 recall casts
    were disturbed): at the library spot a red comes into view within spell range and his spells leave us at 55; a
    heal potion goes on the run, and his next spells leave us at 40 with the potion's clock running. Before the recall
    cast that follows the run: a heal spell (Greater Heal with the gap open, Heal when pressed: escape_heal), its
    cursor answered with ourselves; then the recall, which lands; Recall's mana kept; the reagents read as spent."""
    print("\n== escape heal: low hits, the heal potion cooling -> a heal spell after the run, then the recall ==")
    world = World("escape_heal")
    text, code, store, _ = await run_scenario(world, "escape_heal", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "normal",
                                               "--seed", "5", "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    heal, gheal = combat.spell_id("heal"), combat.spell_id("greater heal")
    again = world.hurt_again_t
    check("the red's spells landed twice: 55, the heal potion, then 40", world.hurt_t is not None and again
          and again > 0 and [k for _, k, _ in world.aid_clicks][:1] == ["heal"]
          and world.aid_clicks[0][0] < again, f"{world.aid_clicks} {again}\n{text[-800:]}")
    books = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)
             and again and t >= again]
    casts = [(t, s) for t, s in world.casts if s in (heal, gheal) and again and t >= again]
    landed = [(t, s) for t, s in world.spells_landed if s in (heal, gheal)]
    ran = [t for t, ok in world.steps if ok and again and again <= t and (not casts or t < casts[0][0])]
    check("a heal spell cast after the run (steps after the second hit), before the book's double-click, and landed",
          len(casts) == 1 and books and casts[0][0] < books[0] and len(ran) >= 3
          and [s for _, s in landed] == [casts[0][1]], f"casts {casts} books {books} steps {len(ran)}")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the recall still goes, and lands home (the red as the threat)", world.recalls_home == [HOME_RUNE_POS]
          and rec and rec[-1]["ok"] and rec[-1]["threat"]["serial"] == BASTET, str(rec)[:600])
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "flee_aid" and e["data"]["kind"] == "spell"]
    rule = ev and (ev[0]["spell"] == "Greater Heal") == ("gap open" in ev[0]["why"]) \
        and (ev[0]["spell"] == "Heal") == ("pressed" in ev[0]["why"])
    check("a flee_aid 'spell' event: standing, mode 'gap', 40 hits -> healed, the spell the rule names",
          len(ev) == 1 and ev[0]["standing"] and ev[0]["mode"] == "gap" and ev[0]["hits"] == ESCAPE_HITS
          and ev[0]["hits_after"] > ESCAPE_HITS and ev[0]["failure"] is None and rule, str(ev))
    check("Recall's mana kept: no more than one heal's mana spent", world.mana >= 100 - combat.spell_mana(gheal),
          str(world.mana))
    junc = [j["kind"] for j in store.junctures()]
    check("no theft_suspected (the reagents were declared); the pk_escape juncture; exit 1 at home",
          "theft_suspected" not in junc and "pk_escape" in junc and code == 1 and world.at_home_landing,
          f"{junc} exit {code} at {world.pos}")
    print(f"  sim: second hit -> {[(round(t - again, 2), s) for t, s in casts] if again else None}, "
          f"book {round(books[0] - again, 2) if books and again else None}; {ev[0]['why'] if ev else None}")
    store.close()


async def guard_run():
    """User 2026-10-11: "ideally we'd run towards the nearest guard zone no matter how far away it is". At the library
    spot a red comes into view 8 tiles off and stays at our heels; a guard point learned earlier lies GUARD_RUN_DIST
    tiles south (past the old 250-tile cap; no map in the simulator: the straight line, as walk memory plans). The
    runner runs there in legs, never casting while he's within the gap, until the town's 500112; "guards" on him;
    a guard_flight event (its route, no casts), then the recall home (user 2026-11-02, 3d2497f: "when our character
    reaches a guard zone he should say 'guards' and then recall home"), the pk_escape juncture, exit 1."""
    print("\n== guard run: a red at our heels, a guarded place 270 tiles off -> run there, call the guards ==")
    world = World("pk_chase")
    world.guard_zone = GUARD_PT

    def guard_point(db):
        mem = memory.Memory(db)
        mem.guard_point_record(0, *GUARD_PT)
        mem.close()
    text, code, store, _ = await run_scenario(world, "guard_run", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT, prepare=guard_point)
    seen = world.red_t
    called = world.guards_called[0][0] if world.guards_called else float("inf")
    books = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)
             and seen and seen <= t < called]
    check("the red came and chased; more than 250 steps run with him at our heels",
          seen is not None and world.chase_steps > 250, f"steps {world.chase_steps}\n{text[-1500:]}")
    check("the town's 500112 came at its edge", world.guard_entered is not None
          and max(abs(world.guard_entered[1][0] - GUARD_PT[0]),
                  abs(world.guard_entered[1][1] - GUARD_PT[1])) <= GUARD_ZONE_R + 1, str(world.guard_entered))
    check("no recall cast with him within the gap all the way there", books == [], str(books))
    check("'guards' called on him once, there", len(world.guards_called) == 1
          and max(abs(world.guards_called[0][1][0] - GUARD_PT[0]),
                  abs(world.guards_called[0][1][1] - GUARD_PT[1])) <= GUARD_ZONE_R + 1, str(world.guards_called))
    gf = [e["data"] for e in store.job_events("lumber") if e["kind"] == "guard_flight"]
    check("a guard_flight event: confirmed, guards called, the route (unmapped: no map here, past 250 steps), no casts",
          len(gf) == 1 and gf[0]["confirmed"] and gf[0]["called_guards"] and gf[0]["route"]["status"] == "unmapped"
          and gf[0]["route"]["steps"] > 250 and gf[0]["route"]["goal"] == list(GUARD_PT) and gf[0]["casts"] == 0,
          str(gf)[:600])
    junc = [j["kind"] for j in store.junctures()]
    check("then the recall home: the pk_escape juncture, exit 1, home",
          "pk_escape" in junc and code == 1 and world.recalls_home == [HOME_RUNE_POS] and "in the guards at" in text,
          f"{junc} exit {code} home {world.recalls_home}")
    store.close()


async def pk_island():
    """User 2026-10-11: "Unless we're trapped on an island in which case our only choice is to recall." The guard_run
    scene with no guarded place to run to (none learned, no bank marker; the simulator has no map, so water can't be
    modelled here: test_guards' plan_route checks and unit_guard_route cover the island answer itself): today's
    run away and recall: a run with him at our heels, then the cast, which lands home."""
    print("\n== pk island: a red at our heels, no guarded place -> run away, then recall ==")
    world = World("pk_chase")
    text, code, store, _ = await run_scenario(world, "pk_island", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=LIB_SPOT)
    seen = world.red_t
    books = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)
             and seen and t >= seen]
    check("the red came and chased; a run first (steps with him at our heels), then the book", seen is not None
          and world.chase_steps >= 10 and books, f"steps {world.chase_steps} books {books}\n{text[-1500:]}")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("the recall lands home; its event says no guarded place was known", world.recalls_home == [HOME_RUNE_POS]
          and rec and rec[-1]["ok"] and rec[-1].get("guards") == {"status": "none known"}, str(rec)[:600])
    check("no guard flight, no 500112, nobody called", world.guard_entered is None and world.guards_called == []
          and not any(e["kind"] == "guard_flight" for e in store.job_events("lumber"))
          and "no guarded place known" in text, "")
    check("exit 1 at home", code == 1 and world.at_home_landing, f"exit {code} at {world.pos}")
    store.close()


async def work_heal():
    """LUMBER_LOOP.md §13 "Self care" (user 2026-10-07, after their Razor heal script and Dan's hit at witcher_20:
    75/100 and never healed, his potions in a bag the flight aid couldn't see). We set out poisoned at 60 hits with
    every potion in a bag in the pack: the runner drinks a cure, then a heal potion (40 missing: a potion heals ~35,
    user 2026-10-11), by serial from the bag, at the first state reads (any moment, not only in a getaway); the
    hatchet's double-click comes 0.5 s or more after each drink; the trip stores, no theft. No second heal potion
    afterwards: 10 missing is below what a potion heals."""
    print("\n== self care: poisoned at 60 hits, potions in a bag -> cure, then heal ==")
    world = World("work_heal")
    text, code, store, _ = await run_scenario(world, "work_heal", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    clicks = world.aid_clicks
    kinds = [k for _, k, _ in clicks]
    check("a cure, then a heal potion (poisoned first; 60 + 30), both from the bag; no second one at 10 missing",
          kinds == ["cure", "heal"] and not world.poisoned and world.hits == 90,
          f"{kinds} poisoned {world.poisoned} hits {world.hits}")
    hatchet = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(HATCHET)]
    gaps = [round(min(h - t for h in hatchet if h > t), 3) for t, _, _ in clicks if any(h > t for h in hatchet)]
    check("each drink came before a hatchet use, which waited 0.5 s or more after it (the server's action delay)",
          len(gaps) == len(clicks) and all(g >= 0.5 for g in gaps), f"gaps {gaps}")
    check("potions spent: one cure, one heal, both from the bag", [n for _, n in world.potions.values()] == [4, 4, 5],
          str(world.potions))
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "flee_aid"]
    junc = [j["kind"] for j in store.junctures()]
    check("flee_aid events cure, heal in work mode; 'self care' logged; no theft_suspected",
          [e["kind"] for e in ev][:2] == ["cure", "heal"] and all(e["mode"] == "work" for e in ev)
          and "self care: heal" in text and "theft_suspected" not in junc, f"{ev} {junc}")
    eps = store.episodes("lumber")
    check("stored, exit 0", code == 0 and [e.get("outcome") for e in eps] == ["stored"], f"exit {code}\n{text[-600:]}")
    store.close()


async def work_spell():
    """LUMBER_LOOP.md §13 "Self care" (user 2026-10-07: heal like the 'PK Getaway' script, recall instead of its
    moongates): no potions, poisoned at 50 hits, Magery 80.2, mana 100, reagents in a bag. Between chops: Cure, then
    Greater Heal (50 missing), then Heal (20 missing), then nothing below 15 missing; each spell's cursor answered with
    ourselves before the next hatchet use; the reagents read as spent, not stolen; the trip stores."""
    print("\n== self care by spell: poisoned at 50 hits, no potions -> Cure, Greater Heal, Heal between chops ==")
    world = World("work_spell")
    text, code, store, _ = await run_scenario(world, "work_spell", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    cure, heal, gheal = combat.spell_id("cure"), combat.spell_id("heal"), combat.spell_id("greater heal")
    landed = [s for _, s in world.spells_landed]
    check("Cure, then Greater Heal (50 missing), then Heal (20 missing); no spell below 15 missing (89/100)",
          landed == [cure, gheal, heal] and [s for _, s in world.casts] == landed and world.hits == 89
          and not world.poisoned and world.mana == 100 - 6 - 11 - 4, f"{landed} hits {world.hits} mana {world.mana}")
    hatchet = [t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(HATCHET)]
    spans = list(zip([t for t, _ in world.casts], [t for t, _ in world.spells_landed]))
    check("no hatchet use between a cast and its target answer; a hatchet use after each",
          spans and all(not any(a < h < b for h in hatchet) and any(h > b for h in hatchet) for a, b in spans),
          f"spans {spans}")
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "flee_aid"]
    junc = [j["kind"] for j in store.junctures()]
    check("flee_aid spell events Cure, Greater Heal, Heal in work mode; no theft_suspected for the reagents",
          [e.get("spell") for e in ev] == ["Cure", "Greater Heal", "Heal"] and all(e["mode"] == "work" for e in ev)
          and "theft_suspected" not in junc, f"{[(e.get('kind'), e.get('spell')) for e in ev]} {junc}")
    eps = store.episodes("lumber")
    check("stored, exit 0", code == 0 and [e.get("outcome") for e in eps] == ["stored"], f"exit {code}\n{text[-600:]}")
    store.close()


async def wards():
    """LUMBER_LOOP.md §13 "Wards" (user 2026-10-09): Magic Reflection and Reactive Armor kept up while lumbering.
    Dan with neither ward, reagents and mana 100. At home before the recall out: Magic Reflection meets the server's
    cooldown ("You must wait another 2 seconds…", live 2026-10-10 after a reflect), Reactive Armor lands after the
    cast recovery pause (the simulator refuses a cast within SIM_CAST_RECOVER_S of the last, as 502644 live); the
    first chop's self care casts Magic Reflection once the cooldown is over (not WARD_RETRY_S later); the third
    chop's hit uses up the Reactive Armor, and it is cast again between chops; the reagents read as spent, not
    stolen; the trip stores."""
    print("\n== wards: Magic Reflection + Reactive Armor before heading out, Reactive Armor again once it's gone ==")
    world = World("wards")
    text, code, store, _ = await run_scenario(world, "wards", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    mr, ra = combat.spell_id("magic reflection"), combat.spell_id("reactive armor")
    casts = [(sid, landed) for _, sid, landed in world.ward_casts]
    check("Magic Reflection refused (cooldown), Reactive Armor landed, Magic Reflection landed, all before the first "
          "chop; Reactive Armor once more after the third chop",
          casts == [(mr, False), (ra, True), (mr, True), (ra, True)]
          and all(t < world.chopped[0][1] for t, _, _ in world.ward_casts[:3])
          and world.ward_casts[3][0] > world.chopped[2][1],
          f"{casts} casts {[round(t, 2) for t, _, _ in world.ward_casts]} "
          f"chops {[round(t, 2) for _, t in world.chopped[:3]]}")
    check("mana spent on the three casts that landed only (14 + 4 + 4); one of each reagent per landed cast",
          world.mana == 100 - 14 - 4 - 4
          and {combat.REAGENTS[g]: n for g, n in world.regs.values()}
          == {"garlic": 7, "spiders' silk": 7, "sulfurous ash": 8, "mandrake root": 9, "black pearl": 10,
              "blood moss": 10, "ginseng": 10, "nightshade": 10}, f"mana {world.mana} regs {world.regs}")
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "ward"]
    junc = [j["kind"] for j in store.junctures()]
    check("ward events: the cooldown read as 'cooldown 2 s' heading out, then up; no theft_suspected for the reagents",
          [(e["spell"], e["where"], e["ok"], e["why"]) for e in ev]
          == [("Magic Reflection", "heading out", False, "cooldown 2 s"),
              ("Reactive Armor", "heading out", True, None), ("Magic Reflection", "between chops", True, None),
              ("Reactive Armor", "between chops", True, None)] and "theft_suspected" not in junc, f"{ev} {junc}")
    eps = store.episodes("lumber")
    check("stored, exit 0", code == 0 and [e.get("outcome") for e in eps] == ["stored"], f"exit {code}\n{text[-600:]}")
    store.close()


async def thief_keep_away():
    """docs/PLAN.md "Keep thieves off the logs" (THREATS.md §7 T3): at the library spot a blue player
    (Caputo Wood, live 2026-10-03) steps next to us while we chop: the runner steps out of his reach after a
    reaction pause (thief_near juncture, a `thief` keep_away event) and chops on at a stand away from him; he
    follows and stands next to us again: recall home (pk_escape, a `thief` closed_again event), exit 1."""
    print("\n== thief: a blue next to us while chopping -> step away; he closes again -> recall ==")
    import lumber_opt
    world = World("thief")
    text, code, store, _ = await run_scenario(world, "thief", [LIB_TREE, LIB_FAR_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    ev = [e for e in store.job_events("lumber") if e["kind"] == "thief"]
    near = [j for j in store.junctures() if j["kind"] == "thief_near"]
    first = ev[0]["data"] if ev else {}
    check("he came within the steal guard while we chopped: an attention thief_near juncture naming him, a "
          "`thief` job event (trigger near, action keep_away) with where we stood",
          len(near) == 1 and near[0]["severity"] == "attention" and f"0x{THIEF:08X}" in near[0]["summary"]
          and first.get("trigger") == "near" and first.get("action") == "keep_away"
          and first["suspects"][0]["serial"] == THIEF and first["suspects"][0]["kind"] == "blue",
          f"{[(j['kind'], j['summary']) for j in near]} {ev[:1]}")
    m = re.search(r"stepped away to \((\d+), (\d+)\)", text)
    to = (int(m[1]), int(m[2])) if m else None
    him = world.thief_at[0] if world.thief_at else (0, 0)
    check("stepped to at least 4 tiles from him (one step beats the 5 s steal cooldown), then chopped on at "
          "the far stand",
          to is not None and max(abs(to[0] - him[0]), abs(to[1] - him[1])) >= 4
          and any(s["anchor"] == [LIB_FAR_TREE["x"], LIB_FAR_TREE["y"]] for s in stand_events(store)),
          f"him {him} -> {to}")
    rec = [e["data"] for e in store.job_events("lumber") if e["kind"] == "recall"]
    check("he followed and stood next to us again: one standing cast (disturbed here), then a run from him and a "
          "cast that landed home (user 2026-10-10: never standing recasts next to him); a `thief` event "
          "(closed_again, recall), an urgent pk_escape juncture; exit 1",
          code == 1 and world.thief_followed and len(ev) == 2 and ev[1]["data"]["trigger"] == "closed_again"
          and ev[1]["data"]["action"] == "recall" and world.recalls_home == [HOME_RUNE_POS]
          and [r["attempts"] for r in rec] == [1, 1] and not rec[0]["ok"] and rec[1]["ok"]
          and rec[1]["threat"]["serial"] == THIEF and "running from 0x0073C056 before the next cast" in text
          and any(j["kind"] == "pk_escape" for j in store.junctures()) and "escaped by recall" in text,
          f"exit {code} {[e['data'].get('trigger') for e in ev]} home {world.recalls_home} "
          f"rec {[(r['attempts'], r['ok']) for r in rec]}\n{text[-600:]}")
    check("the logs stayed in the trapped pouch (never set off in the field); home by the recall, on the landing, "
          "converted and stored there",
          world.stashed and world.at_home_landing and world.logs == 0 and world.chest_stack is not None
          and world.chest_stack[1] == world.harvested > 0 and all(by == "us" for _, _, by in world.pops),
          f"pops {world.pops} logs {world.logs} harvested {world.harvested} chest {world.chest_stack} "
          f"at {world.pos}")
    inp = lumber_opt.store_inputs(store)
    check("lumber_opt reads the thief events (the recall one puts the spot on THIEF_COOLDOWN_S)",
          [e["data"]["action"] for e in inp["events"] if e["kind"] == "thief"] == ["keep_away", "recall"],
          str([e["kind"] for e in inp["events"]]))
    store.close()


async def pouch_pop():
    """A hidden thief snoops our trapped pouch at the library spot: the sound and the explosions around us and
    the pouch's hue 38 -> 0, with no double-click of ours (docs/NOTES.md "A trapped pouch popped by its
    owner"): recall home like for a red, a `thief` pouch_pop event, exit 1."""
    print("\n== pouch pop: our trapped pouch goes off without our double-click -> recall ==")
    world = World("pouch_pop")
    text, code, store, _ = await run_scenario(world, "pouch_pop", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off",
                                               "--regrow-min", "0.05"], spot_extra=GAZER_SPOT)
    pop_t = world.pops[0][1] if world.pops else None
    book = next((t for p, t in zip(world.c2s, world.c2s_t) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)
                 and pop_t is not None and t >= pop_t), None)
    ev = [e["data"] for e in store.job_events("lumber") if e["kind"] == "thief"]
    pouch_clicks = [i for i, p in enumerate(world.c2s) if p[0] == 0x06 and p[1:5] == u32(POUCHES[0])]
    book_clicks = [i for i, p in enumerate(world.c2s) if p[0] == 0x06 and p[1:5] == u32(RUNEBOOK)]
    check("the thief's pop (no double-click of ours on the pouch before the recall home; at home one opens "
          "it to convert) recalled us home within 1.5 s: a `thief` event (pouch_pop, recall) with the signals, "
          "no player in view",
          [(p, by) for p, _, by in world.pops] == [(POUCHES[0], "thief")]
          and book_clicks and all(i > book_clicks[-1] for i in pouch_clicks)
          and book is not None and book - pop_t < 1.5
          and len(ev) == 1 and ev[0]["trigger"] == "pouch_pop" and ev[0]["action"] == "recall"
          and {s["signal"] for s in ev[0]["signals"]} == {"sound", "explosion", "hue"}
          and not any(s["own"] for s in ev[0]["signals"]) and ev[0]["suspect"] is None,
          f"pops {world.pops} book {book} {str(ev)[:500]}\n{text[-600:]}")
    js = [j for j in store.junctures() if j["source"] == "lumber" and j["severity"] == "urgent"]
    check("urgent threat (action recall, 'a thief at our trapped pouch') and pk_escape junctures; exit 1",
          code == 1 and world.recalls_home == [HOME_RUNE_POS] and "escaped by recall" in text
          and any(j["kind"] == "pk_escape" for j in js)
          and any(j["kind"] == "threat" and "a thief at our trapped pouch" in j["summary"] for j in js),
          str([(j["kind"], j["summary"]) for j in js]))
    store.close()


async def no_pouch():
    """No trapped pouch in the pack and none on the house shelf: the trip would go out by our own book's 'Sim Woods',
    which doesn't pass the guild house, so its shelf is skipped (contract 2026-10-21 §4); then a `low_supplies`
    juncture (item 'trapped pouch'), no trip, still at home, exit 1."""
    print("\n== no trapped pouch, none on the house shelf: low_supplies, no trip, still at home ==")
    world = World("home")
    world.scripted = False
    world.pouch_hue = {}
    world.shelf_stock = {"home": 0, "guild": 3}
    text, code, store, _ = await run_scenario(world, "no_pouch", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "100", "--human", "off"])
    low = [j for j in store.junctures() if j["kind"] == "low_supplies"]
    check("a low_supplies juncture for the trapped pouch, no trip row, nothing sent to chop, exit 1",
          code == 1 and len(low) == 1 and low[0]["data"]["item"] == "trapped pouch"
          and low[0]["severity"] == "attention" and store.episodes("lumber") == [] and not world.self_targets,
          f"exit {code} {low}\n{text[-400:]}")
    check("the house shelf tried (only Resupply and close pressed), the guild house's skipped for an own-book "
          "trip; no recall, still at home",
          world.resupplies == [("home", 0)] and world.secured_tries == 0
          and set(world.shelf_presses) == {7, 0} and world.at_home_landing and not world.recalls_guild
          and not world.recalls_book and "the guild house's shelf is skipped" in text,
          f"{world.resupplies} secured {world.secured_tries} presses {world.shelf_presses} at {world.pos}")
    store.close()


async def convert_stacks():
    """Live 2026-10-05 (lumber-20261005-164216-2557): 4 log stacks came home (other woods, and logs earlier aborted
    trips left), one hatchet use brought no cursor, and the 4-try convert loop aborted with a 9-log stack left and
    nothing stored. Now one try per stack plus CONVERT_RETRIES: every stack becomes boards, all go into the chest."""
    print("\n== several log stacks and a hatchet use without a cursor: everything converted and stored ==")
    world = World("home")
    world.scripted = False
    world.carried = [(0x1BDE, 7), (0x1BDF, 5), (0x1BE0, 3)]
    world.no_cursor_once = True
    text, code, store, _ = await run_scenario(world, "convert_stacks", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "10", "--human", "off"])
    check("the use without a cursor was tried again; 4 stacks converted; exit 0",
          code == 0 and not world.no_cursor_once and "the hatchet brought no cursor" in text
          and text.count("logs to boards") == 4, f"exit {code}\n{text[-800:]}")
    check("every log went into the chest as boards: 15 carried + this trip's",
          world.chest_stack is not None and world.chest_stack[1] == 15 + world.harvested and world.logs == 0,
          f"chest {world.chest_stack}, harvested {world.harvested}, logs {world.logs}")
    store.close()


async def stockpile_store():
    """User 2026-10-05: the boards now go into the Resource Stockpile at home (live: its menu, Add Items, one
    target per pouch holding boards, else per stack). Carried boards and logs of another wood in the pack and this
    trip's logs in the pouch come home as a loose stack and a pouch of boards: two targets, the menu closed once at
    the end; then the house shelf's
    Restock with our backpack and Resupply (the user's routine): the spent pouch goes into the shelf; no theft
    suspected; the row counts them."""
    print("\n== the boards into the house's Resource Stockpile, one Add Items per stack; then Restock + Resupply ==")
    world = World("home")
    world.scripted = False
    world.carried = [(0x1BDE, 7), (BOARD_G, 4)]
    world.stockpile = {"boards": 0, "adds": [], "refused": [], "gumps": set(), "closed": 0}
    world.shelf_stock = {"home": 0, "guild": 0}
    text, code, store, _ = await run_scenario(world, "stockpile_store", [GOOD_TREE],
                                              ["--trips", "1", "--logs-per-trip", "10", "--human", "off"])
    pile = world.stockpile
    pouch_used = world.stashed[0][2] if world.stashed else None
    check("every board went into the stockpile: the loose stack in the pack on its own, the pouch's boards by "
          "targeting the pouch (user 2026-10-05), nothing refused, none in the chest",
          code == 0 and pile["boards"] == 11 + world.harvested and len(pile["adds"]) == 2 and not pile["refused"]
          and pouch_used in pile["adds"] and world.chest_stack is None and world.logs == 0,
          f"exit {code} pile {pile} pouch {pouch_used} chest {world.chest_stack} harvested {world.harvested}\n"
          f"{text[-800:]}")
    check("its menu was closed once, at the end (each add brings it back)",
          pile["closed"] == 1 and not pile["gumps"], str(pile))
    eps = store.episodes("lumber")
    check("the row stored them all and stockpiled them all (the Jobs page's boards stored); no theft suspected "
          "(the Restock below took pack items too)",
          len(eps) == 1 and eps[0]["outcome"] == "stored" and eps[0].get("stored") == pile["boards"]
          and eps[0].get("stockpiled") == pile["boards"]
          and not [j for j in store.junctures() if j["kind"] == "theft_suspected"],
          f"{[(e.get('outcome'), e.get('stored'), e.get('stockpiled')) for e in eps]}\n{text[-600:]}")
    rs = (eps[0].get("restock") or {}) if eps else {}
    check("then the house shelf's Restock with our backpack (the user's routine) took the spent pouch and the two "
          "live ones, and Resupply gave two back (all it had): nothing into the chest; the row's `restock`",
          world.restocks == [("home", BACKPACK)] and len(world.shelf_pouches) == 1 and not world.chest_items
          and world.resupplies[-1] == ("home", 2) and rs.get("restocked") == ["3 items were added."]
          and rs.get("missing") == ["Trapped Pouch"],
          f"restocks {world.restocks} shelf {world.shelf_pouches} chest {world.chest_items} "
          f"resupplies {world.resupplies} row {rs}")
    store.close()


async def resupply():
    """No trapped pouch in the pack; the house shelf has none, the guild house's has 3: the trip goes out by the
    library, so right after the recall into the guild house its shelf's Resupply gives 3 (the pouch check waits for
    it), the trip goes, its row says what each shelf gave."""
    print("\n== resupply: the house shelf is empty, the guild house's gives the trapped pouches, the trip goes ==")
    world = World("library")
    world.pouch_hue = {}
    world.shelf_stock = {"home": 0, "guild": 3}
    text, code, store, _ = await run_scenario(world, "resupply", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "10", "--human", "off"],
                                              spot_extra=LIB_SPOT)
    eps = store.episodes("lumber")
    res = (eps[0].get("resupply") or []) if eps else []
    check("the house shelf gave nothing, the guild house's (past the secured one) gave 3 trapped pouches, after the "
          "recall into the guild house and before the recall out",
          world.resupplies[:2] == [("home", 0), ("guild", 3)] and world.secured_tries == 1
          and world.recalls_guild == [GUILD_POS] and "the guild house's shelf after the recall into it" in text,
          f"{world.resupplies} secured {world.secured_tries} guild {world.recalls_guild}")
    check("the trip went and stored (exit 0, outcome stored) with a resupplied pouch; at the end the house shelf's "
          "Restock took the spent one (none into the chest)",
          code == 0 and len(eps) == 1 and eps[0]["outcome"] == "stored"
          and world.shelf_pouches and world.shelf_pouches[0] in SHELF_POUCHES and not world.chest_items,
          f"exit {code} {[(e.get('outcome'), e.get('why')) for e in eps]} shelf {world.shelf_pouches} "
          f"chest {world.chest_items}\n{text[-600:]}")
    check("the trip row's resupply: the house's none_available, the guild house's 3 pouches (hue 38)",
          [r["where"] for r in res] == ["home", "guild"] and res[0]["none_available"] and res[0]["added"] == []
          and [(a["amount"], a["hue"]) for a in res[1]["added"]] == [(1, 38)] * 3 and res[1]["missing"] == [],
          str(res)[:600])
    store.close()


async def resupply_book():
    """User 2026-10-11 ("Recalls should be available on the guild shelf"): the house shelf gives everything else but
    holds no recall scrolls, so our book read 3 charges at the start: on the trip out by the library the guild house's
    shelf too (it recharges books), right after the recall into it. With a full book (the `resupply` scenario's other
    runs) the house shelf is enough."""
    print("\n== resupply: the book short of charges -> the guild house's shelf too ==")
    world = World("library")
    world.book_charges = 3
    world.shelf_stock = {"home": 3, "guild": 3}
    text, code, store, _ = await run_scenario(world, "resupply_book", [LIB_TREE],
                                              ["--trips", "1", "--logs-per-trip", "10", "--human", "off"],
                                              spot_extra=LIB_SPOT)
    check("the house shelf, then the guild house's for the book's 3 charges; the trip stored",
          [w for w, _ in world.resupplies[:2]] == ["home", "guild"]
          and "the way-home book holds 3 charge(s)" in text and code == 0,
          f"{world.resupplies} exit {code}\n{text[-600:]}")
    store.close()


def staff_quiet(world, hold) -> list[str]:
    """What the runner sent from 0.3 s into the staff hold until it was acked (by the overseer or itself)."""
    return [p.hex() for p, t in zip(world.c2s, world.c2s_t) if hold["t"] + 0.3 < t < hold["acked_t"]]


async def staff_in_view():
    """docs/PLAN.md "Staff alarm on an invulnerable player in view": mid-harvest a vendor (notoriety 7, no
    player flag) steps next to us: nothing. Then an invulnerable player (notoriety 7 + player flag 0x20,
    wearing a robe) comes into view 5 tiles off and stays: one urgent gm_suspected (staff alarm) and one
    speech_nearby hold for it, a staff_sighting job event with what it looks like. He says nothing and nobody
    answers the hold: after STAFF_SILENT_S (15 s, user 2026-12-14) the runner ends the hold itself, nothing sent
    until then; the trip ends at home with its boards stored and the run with it; no trip 2. gm_suspected stays
    open for the user."""
    import loop_lumber
    print("\n== staff in view: a vendor next to us is nothing; a silent invulnerable player: home after 15 s ==")
    world = World("staff")
    # one tree, as before (the walk home from GOOD_TREE crosses the door)
    text, code, store, _ = await run_scenario(world, "staff_in_view", [GOOD_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off"])
    gm_key, vendor_key = f"0x{GM_SEEN:08X}", f"0x{VENDOR_NEAR:08X}"
    js = store.junctures()
    gms = [j for j in js if j["kind"] == "gm_suspected"]
    holds = [j for j in js if j["kind"] == "speech_nearby"]
    check("the vendor stepped next to us before the invulnerable player came: no juncture names it, none came "
          "before the invulnerable player, no thief_near",
          world.vendor_t is not None and world.gm_t is not None and world.vendor_t < world.gm_t
          and not any(vendor_key in json.dumps(j["data"]) or vendor_key in j["summary"] for j in js)
          and all(j["t"] >= world.gm_t for j in js if j["kind"] in ("gm_suspected", "speech_nearby", "thief_near"))
          and not [j for j in js if j["kind"] == "thief_near"],
          f"vendor {world.vendor_t} gm {world.gm_t} {[(j['kind'], j['summary']) for j in js]}")
    g = gms[0] if gms else {}
    check("one urgent gm_suspected from the runner for the invulnerable player, raised on sight (< 3 s), left open",
          len(gms) == 1 and g["source"] == "lumber" and g["severity"] == "urgent"
          and g["data"]["speakers"][0]["serial"] == gm_key and "invulnerable player" in g["summary"]
          and g["t"] - world.gm_t < 3.0 and g["acked_t"] is None, str(gms))
    h = holds[0] if holds else {}
    sp = (h.get("data") or {}).get("speakers") or [{}]
    check("one urgent speech_nearby hold for it (a sighting: no text), saying it is in view",
          len(holds) == 1 and h["severity"] == "urgent" and h["data"].get("hold") is True
          and sp[0].get("serial") == gm_key and sp[0].get("type") == "sighting" and sp[0].get("text") is None
          and "is in view (invulnerable player" in h["summary"] and h["t"] - world.gm_t < 3.0, str(holds))
    silent_s = loop_lumber.STAFF_SILENT_S
    held_s = (h["acked_t"] - h["t"]) if h.get("acked_t") else None
    check(f"he said nothing: the runner acked its own hold {silent_s:.0f} s in (no overseer), nothing sent until then",
          held_s is not None and silent_s <= held_s < silent_s + 3.0 and staff_quiet(world, h) == []
          and not [j for j in js if j["kind"] == "staff_speech"],
          f"held {held_s} sent {staff_quiet(world, h)[:5] if held_s else None}")
    sights = [e for e in store.job_events("lumber") if e["kind"] == "staff_sighting"]
    s = sights[0]["data"] if sights else {}
    check("one staff_sighting job event (the vendor none): serial, body, hue, notoriety, flags, position, "
          "the robe it wears",
          len(sights) == 1 and s["serial"] == gm_key and (s["body"], s["hue"], s["notoriety"], s["flags"])
          == ("0x0190", 0x83EA, 7, "0x20") and s["x"] is not None and s["y"] is not None
          and [(w["serial"], w["layer"], w["graphic"], w["hue"]) for w in s["worn"]]
          == [(f"0x{GM_ROBE:08X}", 0x16, 0x204F, 0x0481)] and s["trip"] == 1, str(sights))
    eps = store.episodes("lumber")
    clears = [e["data"] for e in store.job_events("lumber") if e["kind"] == "speech_clear"]
    check("it stayed in view and raised nothing more; the silence ended the trip at home with the boards stored, "
          "the run with it (no trip 2), exit 0",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and eps[0].get("staff_wait") is True
          and "said nothing for 15 s: ending the trip at home" in text
          and "possible staff open: stopping the harvest" in text
          and "possible staff open: boards stored after trip 1; the run ends here" in text and world.at_home_landing
          and [(c.get("staff_wait"), c.get("staff_silent"), c.get("staff_spoke")) for c in clears]
          == [(True, True, False)]
          and sum(r.get("speech_holds", 0) for r in eps) == 1 and text.count("STAFF IN VIEW") == 1,
          f"exit {code} {[(e.get('outcome'), e.get('speech_holds'), e.get('staff_wait')) for e in eps]}"
          f"\n{text[-600:]}")
    store.close()


async def staff_speaks():
    """User 2026-12-14: a grey staff member like Owyn (notoriety 3, flags 0x38: the 0x10 mark, no robe) comes into
    view mid-harvest and speaks 2 s later: gm_suspected and the hold on sight, one urgent staff_speech juncture with
    his line for the overseer (who answers and complies), and the hold lasts past STAFF_SILENT_S until the test
    overseer's all-clear at STAFF_ACK_S, nothing sent until then. gm_suspected still open: the trip ends at home,
    boards stored, the run with it."""
    import loop_lumber
    print("\n== staff speaks: a grey staff member's line wakes the overseer; the hold waits for its all-clear ==")
    world = World("staff")
    world.gm_says = True

    async def overseer(db):
        """Acks the hold STAFF_ACK_S after it appears; leaves gm_suspected open (the user's)."""
        store = memory.Memory(db)
        try:
            while True:
                await asyncio.sleep(0.2)
                row = store.con.execute("SELECT id, t FROM junctures WHERE kind='speech_nearby' "
                                        "AND acked_t IS NULL").fetchone()
                if row:
                    await asyncio.sleep(max(0.0, row[1] + STAFF_ACK_S - time.time()))
                    store.juncture_ack(row[0])
                    return
        finally:
            store.close()

    text, code, store, _ = await run_scenario(world, "staff_speaks", [GOOD_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off"],
                                              during=overseer)
    gm_key = f"0x{GM_SEEN:08X}"
    js = store.junctures()
    gms = [j for j in js if j["kind"] == "gm_suspected"]
    holds = [j for j in js if j["kind"] == "speech_nearby"]
    said = [j for j in js if j["kind"] == "staff_speech"]
    check("grey with flag 0x10 (notoriety 3): one urgent gm_suspected and one hold on sight (< 3 s)",
          len(gms) == 1 and len(holds) == 1 and "ignore-mobiles flag 0x10" in gms[0]["summary"]
          and gms[0]["acked_t"] is None and holds[0]["t"] - world.gm_t < 3.0
          and (holds[0]["data"]["speakers"][0]["serial"], holds[0]["data"]["speakers"][0]["notoriety"])
          == (gm_key, 3), str([(j["kind"], j["summary"]) for j in js]))
    s = said[0] if said else {}
    check("his line: one urgent staff_speech juncture for the overseer, the text and speaker, while holding",
          len(said) == 1 and s["severity"] == "urgent" and STAFF_LINE in s["summary"]
          and s["data"]["speaker"]["serial"] == gm_key and s["data"]["speaker"]["text"] == STAFF_LINE
          and s["data"]["holding"] is True and holds[0]["t"] <= s["t"], str(said))
    h = holds[0] if holds else {}
    held_s = (h["acked_t"] - h["t"]) if h.get("acked_t") else None
    check(f"he spoke: the hold lasted past {loop_lumber.STAFF_SILENT_S:.0f} s until the overseer's all-clear "
          f"({STAFF_ACK_S:.0f} s), nothing sent until then",
          held_s is not None and held_s >= STAFF_ACK_S - 0.5 and staff_quiet(world, h) == [],
          f"held {held_s} sent {staff_quiet(world, h)[:5] if held_s else None}")
    eps = store.episodes("lumber")
    clears = [e["data"] for e in store.job_events("lumber") if e["kind"] == "speech_clear"]
    check("the all-clear with the alarm open ended the trip at home with the boards stored, the run with it, exit 0",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and eps[0].get("staff_wait") is True
          and "still open: ending the trip at home" in text and world.at_home_landing
          and [(c.get("staff_wait"), c.get("staff_silent"), c.get("staff_spoke")) for c in clears]
          == [(True, False, True)]
          and [e["kind"] for e in store.job_events("lumber") if e["kind"] == "staff_speech"] == ["staff_speech"],
          f"exit {code} {[(e.get('outcome'), e.get('staff_wait')) for e in eps]}\n{text[-600:]}")
    store.close()


async def staff_afk_check():
    """User 2026-12-27: Secretman (hidden, no on-sight staff marks) asks to spin around and what script we use:
    gm_suspected (urgent, audible alarm + Telegram) and speech_nearby hold on speech, urgent staff_speech for
    both lines, and the hold waits past STAFF_SILENT_S until the overseer's all-clear (spoke=True from the start),
    nothing sent until then, then ends the trip at home with boards stored."""
    import loop_lumber
    print("\n== staff AFK check: hidden Secretman asks to spin and what script -> alarm, hold, staff_speech ==")
    world = World("staff")
    world.gm_says = "afk"

    async def overseer(db):
        store = memory.Memory(db)
        try:
            while True:
                await asyncio.sleep(0.2)
                row = store.con.execute("SELECT id, t FROM junctures WHERE kind='speech_nearby' "
                                        "AND acked_t IS NULL").fetchone()
                if row:
                    await asyncio.sleep(max(0.0, row[1] + STAFF_ACK_S - time.time()))
                    store.juncture_ack(row[0])
                    return
        finally:
            store.close()

    text, code, store, _ = await run_scenario(world, "staff_afk_check", [GOOD_TREE],
                                              ["--trips", "2", "--logs-per-trip", "100", "--human", "off"],
                                              during=overseer)
    hkey = f"0x{HIDDEN:08X}"
    js = store.junctures()
    gms = [j for j in js if j["kind"] == "gm_suspected"]
    holds = [j for j in js if j["kind"] == "speech_nearby"]
    said = [j for j in js if j["kind"] == "staff_speech"]
    check("hidden Secretman's AFK check: one urgent gm_suspected and one speech_nearby hold (< 3 s)",
          len(gms) == 1 and len(holds) == 1 and gms[0]["severity"] == "urgent" and gms[0]["acked_t"] is None
          and "Secretman" in gms[0]["summary"] and holds[0]["t"] - world.gm_t < 3.0,
          str([(j["kind"], j["summary"]) for j in js]))
    check("both of his lines posted as urgent staff_speech junctures",
          len(said) == 2 and all(s["severity"] == "urgent" for s in said)
          and all(s["data"]["speaker"]["serial"] == hkey for s in said)
          and "spin around" in said[0]["summary"] and "what script" in said[1]["summary"], str(said))
    h = holds[0] if holds else {}
    held_s = (h["acked_t"] - h["t"]) if h.get("acked_t") else None
    check(f"speech-triggered hold lasted past {loop_lumber.STAFF_SILENT_S:.0f} s until overseer ack ({STAFF_ACK_S:.0f} s), "
          "nothing sent during the hold",
          held_s is not None and held_s >= STAFF_ACK_S - 0.5 and staff_quiet(world, h) == [],
          f"held {held_s} sent {staff_quiet(world, h)[:5] if held_s else None}")
    eps = store.episodes("lumber")
    clears = [e["data"] for e in store.job_events("lumber") if e["kind"] == "speech_clear"]
    check("ended the trip at home with boards stored, exit 0, staff_spoke True / staff_silent False",
          code == 0 and [e.get("outcome") for e in eps] == ["stored"] and eps[0].get("staff_wait") is True
          and world.at_home_landing
          and [(c.get("staff_wait"), c.get("staff_silent"), c.get("staff_spoke")) for c in clears]
          == [(True, False, True)],
          f"exit {code} {[(e.get('outcome'), e.get('staff_wait')) for e in eps]}\n{text[-600:]}")
    store.close()


# hop scenario (docs/PLAN.md "hop through the rune library", user decision 2026-10-07): a second spot by the home
# library's rune 286, no hazards; the planner's landing-route cache pre-seeded (its route check plans on the real
# map, where these simulated tiles mean nothing): both landings reach both groves
HOP_SPOT = {"id": "sim2", "name": "simulated trees by rune 286", "facet": 0,
            "area": {"center": [LIB_TREE["x"], LIB_TREE["y"]], "radius": 10}, "trees": [LIB_TREE], "pvp": False}


def hop_routes() -> dict:
    return {lumber_opt.route_key({"x": lx, "y": ly}, s): max(1, lumber_opt.area_dist(s["area"], (lx, ly)))
            for s in ({"area": {"center": list(START), "radius": 12}}, HOP_SPOT)
            for (lx, ly) in (BOOK_RUNE_POS, RUNE_POS)}


async def hop():
    """docs/PLAN.md "Next: hop through the rune library": the 'sim' leg runs dry short of its quota with the logs
    in the pouch; home by "Logan's House", the plan (carried, hop_from 'sim') sends us on to 'sim2' (the only other
    eligible spot) instead of storing: leg 1's row 'hopped', then into the guild house by 'DTF Loot Chest', the walk
    to the home library's tome, its rune 286 out, chop, home by our book and storing once, both legs' logs stored.
    Alongside, --hops 0: the dry leg goes home and stores as before (one 'stored' row, no hop)."""
    print("\n== hop: a dry leg goes on from the home rune library to the next spot, storing once at the end ==")
    world, off = World("hop"), World("hop")
    args, routes = ["--trips", "1", "--logs-per-trip", "100", "--human", "off"], hop_routes()
    (text, code, store, _), (otext, ocode, ostore, _) = await asyncio.gather(
        run_scenario(world, "hop", [GOOD_TREE, DRY_TREE], args, more_spots=[HOP_SPOT], routes=routes),
        run_scenario(off, "hop_off", [GOOD_TREE, DRY_TREE], args + ["--hops", "0"], more_spots=[HOP_SPOT],
                     routes=routes))
    eps = store.episodes("lumber")
    brief = [{k: e.get(k) for k in ("spot", "leg", "outcome", "why", "dry", "logs", "carried_in", "hop", "stored",
                                     "woods")} for e in eps]
    check("exit 0; two lumber rows for the one trip", code == 0 and len(eps) == 2,
          f"exit {code} {brief}\n{text[-1200:]}")
    one, two = (eps + [{}, {}])[:2]
    check("leg 1 at 'sim': hopped, dry, nothing carried in, some logs of its own (woods), its hop to 'sim2'",
          one.get("spot") == "sim" and one.get("leg") == 1 and one.get("outcome") == "hopped" and one.get("dry") is True
          and one.get("carried_in") == 0 and (one.get("logs") or 0) > 0
          and sum((one.get("woods") or {}).values()) == one.get("logs")
          and (one.get("hop") or {}).get("spot") == "sim2" and (one["hop"].get("gain_logs") or 0) > 0
          and one["hop"].get("carried") == one.get("logs"), str(brief[:1]))
    check("leg 2 at 'sim2': stored, leg 2, carrying leg 1's logs in (not counted in its own woods)",
          two.get("spot") == "sim2" and two.get("leg") == 2 and two.get("outcome") == "stored"
          and two.get("carried_in") == one.get("logs") and (two.get("logs") or 0) > 0
          and ("woods" not in two or sum(two["woods"].values()) == two["logs"]), str(brief[1:]))
    check("storing once (at the end): no convert or store between the legs",
          not {"convert", "store"} & set(one.get("phases_s") or {})
          and {"to_room", "convert", "store"} <= set(two.get("phases_s") or {}) and world.at_home_landing,
          f"{one.get('phases_s')} {two.get('phases_s')} at {world.pos}")
    check("both legs' logs became boards in the chest, nothing left in the pack",
          world.chest_stack is not None and world.chest_stack[1] == one.get("logs", 0) + two.get("logs", 0)
          == world.harvested and world.logs == 0 and two.get("stored") == world.harvested,
          f"chest {world.chest_stack}, harvested {world.harvested}, logs {world.logs}, stored {two.get('stored')}")
    trav = [e["data"] for e in store.job_events("lumber") if e["kind"] == "travel"]
    outs = [(d["spot"], d["book"], (d.get("landing") or {}).get("source")) for d in trav if d["leg"] == "out"]
    check("out to 'sim' by our book's 'Sim Woods', home by its \"Logan's House\" after the dry leg, into the guild "
          "house by 'DTF Loot Chest', out to 'sim2' by the home library's tome (landing source 'library', rune 286), "
          "home by our book",
          world.recalls_book == [BOOK_RUNE_POS] and world.recalls_out == [RUNE_POS] and world.tome_far == 0
          and world.recalls_home == [HOME_RUNE_POS, HOME_RUNE_POS] and world.recalls_guild == [GUILD_POS]
          and len(outs) == 2 and outs[0][0] == "sim" and outs[1] == ("sim2", f"0x{TOME:08X}", "library"),
          f"book {world.recalls_book} out {world.recalls_out} home {world.recalls_home} guild {world.recalls_guild} "
          f"travel {outs}")
    hops = [e["data"] for e in store.job_events("lumber") if e["kind"] == "hop"]
    check("a `hop` job event from 'sim' with the hop to 'sim2' and the logs carried",
          any(h["from"] == "sim" and (h.get("hop") or {}).get("spot") == "sim2" and h["carried"] == one.get("logs")
              and h["why_not"] is None for h in hops), str(hops)[:800])
    oeps = ostore.episodes("lumber")
    check("--hops 0: the dry leg goes home and stores as before: one 'stored' row (dry, leg 1, no hop), "
          "every log in the chest, no hop job event with a hop",
          ocode == 0 and len(oeps) == 1 and oeps[0].get("outcome") == "stored" and oeps[0].get("dry") is True
          and oeps[0].get("leg") == 1 and "hop" not in oeps[0] and off.recalls_out == []
          and off.recalls_home == [HOME_RUNE_POS] and off.at_home_landing
          and off.chest_stack is not None and off.chest_stack[1] == off.harvested > 0
          and not any(e["data"].get("hop") for e in ostore.job_events("lumber") if e["kind"] == "hop"),
          f"exit {ocode} {[(e.get('outcome'), e.get('dry'), e.get('leg'), e.get('hop')) for e in oeps]} "
          f"home {off.recalls_home} chest {off.chest_stack}\n{otext[-800:]}")
    store.close()
    ostore.close()


def unit_hit_verdict():
    """loop_lumber.hit_verdict: when creature damage sends us home instead of a run."""
    print("\n== hit_verdict: run from one creature at healthy hits, else home ==")
    import loop_lumber
    gz = object()

    def v(**kw):
        base = dict(hits=70, hits_max=100, recall_at=0.6, attackers=[gz], players=[], escapes=0,
                    since_run_s=None, rehit_s=10.0)
        return loop_lumber.hit_verdict(**{**base, **kw})
    check("one creature, hits 70/100: run", v() is None)
    check("hits exactly at the threshold (60/100): run; one below: home",
          v(hits=60) is None and "below 60%" in (v(hits=59) or ""))
    check("two creatures could have hit: home", "2 creatures" in (v(attackers=[gz, gz]) or ""))
    check("nothing in view could have: home", "no creature" in (v(attackers=[]) or ""))
    check("a hostile player in view: home", "hostile player" in (v(players=["Bastet"]) or ""))
    check("again 10 s after arriving from a walk-away: home; 11 s: a new run",
          "still taking damage" in (v(since_run_s=10.0) or "") and v(since_run_s=11.0) is None)
    check("while walking away: walk on after one hit that cost hits (even right after the last arrival); low hits "
          "still home",
          v(walking=True, since_run_s=1.0, walk_hits=1) is None and v(walking=True, hits=50) is not None)
    check("a second hit that cost hits on the same walk-away: home (it outranges the walk; live brackish water)",
          "while walking away" in (v(walking=True, walk_hits=2) or "") and v(walk_hits=2) is None)
    near, far = SimpleNamespace(distance=1), SimpleNamespace(distance=9)
    check("hit by a creature next to us while walking away: home (it caught up; live hoarfrost, a death); one "
          "farther off: walk on; next to us while chopping: a run",
          "caught up" in (v(walking=True, walk_hits=1, attackers=[near]) or "")
          and v(walking=True, walk_hits=1, attackers=[far]) is None and v(attackers=[near]) is None)
    check("escapes used up or a speech hold: home",
          "escapes" in (v(escapes=loop_lumber.ESCAPES_PER_TRIP) or "") and "speech hold" in (v(can_escape=False) or ""))


def unit_tree_rethink():
    """tree_rethink switches to a nearer tree only along a planned route, and next_stand then takes that tree (live
    witcher_98, lumber-20261005-181911-a999: a tree 5 tiles off up a cliff was "nearer and clear" 13 times in 2 min
    while next_stand, finding no route there, sent Dan back to the far trees each time)."""
    print("\n== tree_rethink: nearer by planned route, and next_stand takes the tree it switched to ==")
    import types
    import loop_lumber
    far, cliff, near = {"x": 40, "y": 0}, {"x": 5, "y": 0}, {"x": 8, "y": 2}
    cluster = [{"x": 41, "y": 1}, {"x": 39, "y": 1}, {"x": 40, "y": 2}]
    routes = {(40, 0): 41, (41, 1): 42, (39, 1): 40, (40, 2): 41, (8, 2): 30}   # tiles of each planned path
    plans = []

    def plan(st, goal, max_steps=None):
        plans.append(goal.center)
        n = routes.get(goal.center)
        return (None if n is None or (max_steps is not None and n - 1 > max_steps)
                else [(i, 0) for i in range(n)]), None
    fake = SimpleNamespace(
        tree_guards=lambda st, recent=True: [], add_local_trees=lambda trees: 0, out_of_reach=lambda x, y: True,
        tree_z_ok=lambda t: None, link=SimpleNamespace(pos=lambda st: (0, 0, 0), state=lambda: {}),
        mover=SimpleNamespace(plan=plan), no_route=set(), switch_tree=None, dropped_trees={}, avoided=set(),
        creature={"avoided_trees": 0}, human=SimpleNamespace(rng=SimpleNamespace(uniform=lambda a, b: 1.0)))
    for name in ("tree_rethink", "next_stand", "no_route_tree", "tree_route_max"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    recheck, loop_lumber.TREE_RECHECK_S = loop_lumber.TREE_RECHECK_S, 0
    try:
        trees = [cliff, *cluster]
        why = fake.tree_rethink((40, 0), trees)({})
        check("a nearer tree no route reaches: walk on, and it leaves the candidates for the trip",
              why is None and cliff not in trees and (5, 0) in fake.no_route, repr(why))
        plans.clear()
        check("asked again: no plan for it", fake.tree_rethink((40, 0), trees)({}) is None and (5, 0) not in plans)
        trees.append(near)
        why = fake.tree_rethink((40, 0), trees)({}) or ""
        check("a nearer tree with a route 11 steps shorter: switch", "8,2 is nearer and clear (29 steps)" in why, why)
        pick = fake.next_stand(trees)
        check("next_stand takes the tree switched to, though the far cluster costs less per tree",
              pick is near and near not in trees and fake.switch_tree is None, repr(pick))
        trees.append(near)
        check("without a switch it takes the cluster", fake.next_stand(trees) in cluster)
        routes[(8, 2)] = 36
        check("a nearer tree whose route is only 5 steps shorter: walk on",
              fake.tree_rethink((40, 0), [near, *cluster])({}) is None)
    finally:
        loop_lumber.TREE_RECHECK_S = recheck


def unit_local_trees_spin():
    """Live 2026-10-16 (witcher_48, lumber-20261016-113013-5c88, 11:43:31-11:53:11): every tree left lay within the
    reach of a creature escaped from; harvest_trip skipped them (next_stand drops each), the list ran empty and
    add_local_trees put the same 4 back, ~12 000 times in 10 min with Dan standing still. Now the trees in an escaped
    creature's reach don't rejoin: the harvest ends as 'creature_blocked' (a hop or home), the 4 trees tried once."""
    print("\n== add_local_trees: trees in an escaped creature's reach don't rejoin (no busy loop) ==")
    import types
    import loop_lumber
    covered = [(1783, 1066), (1782, 1070), (1782, 1065), (1784, 1067)]          # the live ones, near the bear
    trees = lambda: [{"x": x, "y": y, "z": 0, "graphic": "0x0CD8"} for x, y in covered]  # noqa: E731
    tries, adds = [], [0]
    st = {"movement": {"pos": [1772, 1072, 0, 0]}, "world": {"mobiles": {}}}

    class Walk:
        class m:
            @staticmethod
            def find_trees(x0, y0, x1, y1):
                return [(x, y, 0, 0x0CD8) for x, y in covered]
    fake = loop_fake(
        ending=None, harvesting=True, stats={}, afield=False, facet=0, no_route=set(), switch_tree=None,
        # 1763,1070: dropped a moment ago when a zone covered it (live L2812), waiting its cooldown in the list
        dropped_trees={(1763, 1070): time.monotonic()}, avoided=set(), creature={"avoided_trees": 0}, far_passed=0,
        danger={0x00ABCDEF: ((1781, 1068), 6)},                 # a black bear escaped from: zone 6 at its last tile
        escaped_from={0x00ABCDEF},
        args=SimpleNamespace(logs_per_trip=10000, regrow_min=70, max_trees=0),
        link=SimpleNamespace(state=lambda: st, pos=lambda s=None: st["movement"]["pos"], last=st),
        mover=SimpleNamespace(walk_map=lambda s: Walk,
                              plan=lambda s, goal, max_steps=None: ([(1772, 1072), (1781, 1066)], None)),
        human=SimpleNamespace(rng=__import__("random").Random(1)),
        memory=SimpleNamespace(harvest_available=lambda *a: True),
        tree_guards=lambda s, recent=True: [], tree_z_ok=lambda t: None, state=lambda: st,
        aspect_ensure=lambda w: None, ward_ensure=lambda w: None, guard_route_ready=lambda: None,
        go_out=lambda: None, track_ensure=lambda w: None,
        candidate_trees=lambda s: [*trees(), {"x": 1763, "y": 1070, "z": 0, "graphic": "0x0CD8"}],
        work_stand=lambda tree, ts, tally: tries.append(("chopped", tree["x"], tree["y"])))
    for m in ("harvest_trip", "next_stand", "out_of_reach", "zone_stalled", "tree_route_max", "no_route_tree",
              "danger_zones"):
        setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
    real_add = types.MethodType(loop_lumber.LumberLoop.add_local_trees, fake)

    def add(ts):
        adds[0] += 1
        if adds[0] > 50:
            raise RuntimeError("busy loop: add_local_trees called 50 times without a chop")
        return real_add(ts)
    fake.add_local_trees = add
    try:
        gained, err = fake.harvest_trip(), None
    except RuntimeError as e:
        gained, err = None, str(e)
    check("the harvest ends at once as creature_blocked: nothing chopped, the 4 covered trees never rejoin",
          err is None and gained == 0 and fake.stats.get("creature_blocked") and not tries and adds[0] == 1,
          f"err {err} gained {gained} stats {fake.stats} adds {adds[0]} tries {tries}")


def unit_zone_stall():
    """User 2026-10-09 (witcher_181, lumber-20261009-164104-18ea 16:58:39-17:01:28: ~30 trees dropped for roaming ants'
    and a cougar's zones on 40-150-step walks, no logs for 2 min 50 s). zone_stalled ends the harvest after ZONE_STALL_S
    without logs and ZONE_STALL_DROPS zone drops; next_stand passes over trees beyond ZONE_FAR_TREE with a creature in
    view within its zone + ZONE_FAR_MARGIN of them, unless nothing else is free."""
    print("\n== creatures boxing the grove out: the stall rule, far trees by a roaming creature ==")
    import types
    import loop_lumber
    fake = loop_fake(zone_drops=[], last_gain_t=1000.0)
    stalled = types.MethodType(loop_lumber.LumberLoop.zone_stalled, fake)
    fake.zone_drops = [1001.0] * 5
    check("89 s without logs, 5 zone drops: go on", stalled(1089.0) is None)
    fake.zone_drops = [1001.0] * 4
    check("90 s, 4 drops: go on (a quiet spell is no stall)", stalled(1090.0) is None)
    fake.zone_drops = [1001.0] * 5
    why = stalled(1090.0) or ""
    check("90 s, 5 drops: end the harvest", "no logs for 90 s" in why and "covered 5 trees" in why, why)

    ant = SimpleNamespace(serial=0x77, name="a giant black ant", aggression="default")
    guard = [(ant, (60, 0), 13)]                              # in view, zone 13 around (60, 0)

    def plan(st, goal, max_steps=None):
        return [(i, 0) for i in range(max(goal.center[0], 2))], None
    fake = SimpleNamespace(
        tree_guards=lambda st, recent=True: guard, link=SimpleNamespace(pos=lambda st: (0, 0, 0), state=lambda: {}),
        mover=SimpleNamespace(plan=plan), switch_tree=None, dropped_trees={}, avoided=set(),
        creature={"avoided_trees": 0}, tree_z_ok=lambda t: None, no_route=set(),
        human=SimpleNamespace(rng=SimpleNamespace(uniform=lambda a, b: 1.0)))
    for name in ("next_stand", "no_route_tree", "tree_route_max"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    far, mid, safe = {"x": 80, "y": 0}, {"x": 40, "y": 0}, {"x": 50, "y": 40}
    check("a tree 80 off within the ant's zone + 10 (20 from it) and one 40 off (20 from it): both passed over for "
          "one 50 off far from it, though its walk is longer", fake.next_stand([far, mid, safe]) is safe)
    check("only trees by the ant left: taken anyway (the stall rule ends it if they keep getting covered)",
          fake.next_stand([far, mid]) is mid)


def unit_tree_walk_circles():
    """Live 2026-11-21 13:34:25 (lumber-20261121-133029-7ab0, witcher_260): the walk to tree 1568,668 replanned round
    polar bears' and a garou's moving zones until it stood on (1580, 692) 3 times (Mover WALK_REVISITS) and the whole
    trip aborted at 187 logs. Now work_stand passes that tree over for the trip (a zone drop for zone_stalled) and
    harvest_trip goes on at the next stand."""
    print("\n== a walk to a tree going round in circles: that tree passed over, the harvest goes on ==")
    import agent_link
    import loop_lumber

    def walk(goal, radius, label, **kw):
        raise agent_link.WalkFailed(f"{label}: going round in circles (stood on (1580, 692) 3 times in 30 steps)")
    fake = loop_fake(
        doing=lambda *a: None, tree_z_ok=lambda t: None, tree_route_max=lambda pos, t: 30,
        tree_rethink=lambda spot, trees, z_ok: None, walk_to_work=walk, no_route=set(), zone_drops=[],
        timing={}, link=SimpleNamespace(pos=lambda st: (1580, 696, 0), state=lambda: {}),
        args=SimpleNamespace(logs_per_trip=10000))
    tree, other = {"x": 1568, "y": 668, "z": 0, "graphic": "0x0CD8"}, {"x": 1600, "y": 700, "z": 0, "graphic": "0x0CD8"}
    trees = [other]
    try:
        loop_lumber.LumberLoop.work_stand(fake, tree, trees, {"gained": 187})
        err = None
    except loop_lumber.Abort as e:
        err = str(e)
    check("no abort; the tree leaves the trip (no_route), the others stay, one zone drop counted",
          err is None and (1568, 668) in fake.no_route and trees == [other] and len(fake.zone_drops) == 1,
          f"err {err} no_route {fake.no_route} trees {trees} drops {fake.zone_drops}")


def unit_smart_range():
    """Smart Harvest reaches 2 tiles (docs/NOTES.md "Reach is 2 tiles", 2026-10-08): a 'nothing nearby' marks every
    candidate within 2 of the stand out of wood, not just the adjacent ones (at 1, the trees 2 off that a stand had
    emptied stayed candidates and a quarter of all stands said 'nothing nearby' at the first attempt), and nothing
    3 off; next_stand counts the trees within 2 of a stand."""
    print("\n== SMART_RANGE 2: 'nothing nearby' marks the trees within 2 of the stand; next_stand counts them ==")
    import types
    import loop_lumber
    anchor = {"x": 11, "y": 10, "z": 0, "graphic": "0x0CE0"}
    two, three = {"x": 12, "y": 12, "z": 0, "graphic": "0x0CE0"}, {"x": 13, "y": 10, "z": 0, "graphic": "0x0CE0"}
    marks, events = [], []
    fake = loop_fake(
        doing=lambda *a: None, tree_z_ok=lambda t: None, tree_rethink=lambda *a: None, walk_to_work=lambda *a, **kw: None,
        link=SimpleNamespace(pos=lambda st: (10, 10, 0), state=lambda: {}, last={}),
        mover=SimpleNamespace(walk_to=lambda *a, **kw: None), timing={"walk_out_s": 1.0, "tree_walk_s": 0.0},
        trip_n=1, k={"spot": {"id": "s"}}, harvesting=False, ending=None, break_due=False, finish_requested=False,
        args=SimpleNamespace(max_attempts_per_stand=60, logs_per_trip=500), track_ensure=lambda *a: None,
        unstick=lambda stand: False, stats={}, attempt=lambda: ("nothing_near", 0), chopped=lambda *a: None,
        stash_now=lambda: None, facet=0,
        memory=SimpleNamespace(harvest_record=lambda f, x, y, z, g, out, n=0: marks.append(((x, y), out)),
                               job_event=lambda job, kind, rec, **kw: events.append(rec)))
    for name in ("work_stand", "tree_route_max"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    trees = [two, three]
    fake.work_stand(anchor, trees, {"gained": 0, "attempts": 0, "successes": 0, "unknown": 0})
    check("the tree 2 off is marked out of wood and leaves the trip's list with the anchor; the one 3 off stays",
          sorted(marks) == [((11, 10), "nothing_near"), ((12, 12), "nothing_near")] and trees == [three]
          and events[0]["range"] == 2 and events[0]["end"] == "nothing_near", f"{marks} {trees} {events}")

    lone = {"x": 5, "y": 0, "stand": [5, 1]}
    cluster = [{"x": 20, "y": 0, "stand": [20, 1]}, {"x": 22, "y": 2, "stand": [23, 2]},
               {"x": 18, "y": 3, "stand": [17, 3]}]
    routes = {(5, 0): 10, (20, 0): 25, (22, 2): 60, (18, 3): 60}
    fake = SimpleNamespace(
        tree_guards=lambda st, recent=True: [], tree_z_ok=lambda t: None,
        link=SimpleNamespace(pos=lambda st: (0, 0, 0), state=lambda: {}),
        mover=SimpleNamespace(plan=lambda st, goal, max_steps=None: ([(i, 0) for i in range(routes[goal.center])], None)),
        no_route=set(), switch_tree=None, dropped_trees={}, avoided=set(), creature={"avoided_trees": 0},
        human=SimpleNamespace(rng=SimpleNamespace(uniform=lambda a, b: 1.0)))
    for name in ("next_stand", "no_route_tree", "tree_route_max"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    pick = fake.next_stand([lone, *cluster])
    check("next_stand: a 25-step walk to a stand with 3 trees within 2 beats a 10-step walk to a lone tree",
          pick is cluster[0], repr(pick))


def unit_home_on_abort():
    """Live 2026-10-06 (lumber-20261006-101348-70b3): the run aborted with Dan already at a hot landing and exited
    there; a snow elemental killed him 15 s later. A plain abort away from home now recalls home and stores first;
    at home, dead, or without a book it does nothing."""
    print("\n== an abort away from home: recall home, then convert and store; never left standing in the field ==")
    import loop_lumber
    calls = []

    def recall_out(st, a, worst, swung, pk=True, why=None, what=None, attempts=None):
        calls.append(("recall", pk, why))
        raise loop_lumber.Unsafe("escaped by recall to (3575, 3251)")
    state = {"world": {"self": {"dead": False}}}
    home = [False]
    fake = SimpleNamespace(
        recall_book=0x49865F8F, link=SimpleNamespace(state=lambda: state), at_home=lambda st: home[0],
        watch=SimpleNamespace(update=lambda st, **kw: SimpleNamespace(dead=False)), recall_out=recall_out,
        home_after_recall=lambda e, timed: calls.append(("store", str(e))))
    loop_lumber.LumberLoop.home_on_abort(fake, loop_lumber.Abort("recall to 'X' not possible"), None)
    check("away from home: one recall (a creature-style one, not pk), then the home phase (convert, store)",
          [c[0] for c in calls] == ["recall", "store"] and calls[0][1] is False and "abort away from home" in calls[0][2],
          str(calls))
    calls.clear()
    home[0] = True
    loop_lumber.LumberLoop.home_on_abort(fake, loop_lumber.Abort("x"), None)
    home[0], state["world"]["self"]["dead"] = False, True
    loop_lumber.LumberLoop.home_on_abort(fake, loop_lumber.Abort("x"), None)
    check("at home, or dead: nothing", calls == [], str(calls))
    # live 2026-11-27 23:20:05 (lumber-20261127-231800-2aed): a server freeze outlasted the book's gump wait and the
    # run exited in the field; a failed recall is tried again (ABORT_RECALL_TRIES in all) before giving up
    home[0], state["world"]["self"]["dead"] = False, False
    fails = ["recall not possible: the book's gump 0x5C7DB029 didn't open"]

    def flaky(st, a, worst, swung, pk=True, why=None, what=None, attempts=None):
        calls.append(("recall", pk, why))
        if fails:
            return fails.pop()
        raise loop_lumber.Unsafe("escaped by recall to (3575, 3251)")
    fake.recall_out = flaky
    wait_s, loop_lumber.ABORT_RECALL_WAIT_S = loop_lumber.ABORT_RECALL_WAIT_S, 0.0
    try:
        loop_lumber.LumberLoop.home_on_abort(fake, loop_lumber.Abort("movement stalled"), None)
        check("a recall that failed (the gump never opened) is tried again, then the home phase",
              [c[0] for c in calls] == ["recall", "recall", "store"], str(calls))
        calls.clear()
        fake.recall_out = lambda *a_, **k: calls.append(("recall",)) or "recall failed after 3 cast(s): fizzled"
        loop_lumber.LumberLoop.home_on_abort(fake, loop_lumber.Abort("movement stalled"), None)
        check(f"a recall that keeps failing: {loop_lumber.ABORT_RECALL_TRIES} tries in all, then the abort stands",
              calls == [("recall",)] * loop_lumber.ABORT_RECALL_TRIES, str(calls))
    finally:
        loop_lumber.ABORT_RECALL_WAIT_S = wait_s


def unit_zone_view_edge():
    """Live 2026-10-05 (witcher_253): a giant rat at the edge of view came into view three tiles west and left it three
    tiles east; its zone came and went with it and the walk swung between the two until boxed in. A creature that
    leaves the view from its edge keeps its zone for routes at its last tile for ROUTE_ZONE_S, without asking for a
    replan; one that vanished nearby (despawned, hidden) leaves none."""
    print("\n== a creature walked out of view keeps its route zone for ROUTE_ZONE_S ==")
    import types
    import loop_lumber
    rat = SimpleNamespace(serial=0x222, name="a giant rat", body=0xD7, kind="monster", hostile=False,
                          aggression="default", distance=17, flee_radius=8)
    mover = SimpleNamespace(danger={}, replan_requested=False)
    fake = SimpleNamespace(last_threats=SimpleNamespace(threats=[rat]), recent_guards={}, mover=mover,
                           watch=threats.Watch(), link=SimpleNamespace(pos=lambda st: (100, 100, 0, 0)),
                           red_flight=None, cut_off_now=set())
    for name in ("tree_guards", "may_aggro", "may_come", "aggro_r", "zone_r", "aggro_zones"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    seen = {"world": {"mobiles": {"0x00000222": {"x": 117, "y": 100}}}}
    gone = {"world": {"mobiles": {}}}
    fake.aggro_zones(seen)
    check("in view: its zone, and a replan for the new zone", mover.danger.get(("seen", 0x222)) == ((117, 100), 13)
          and mover.replan_requested, str(mover.danger))
    mover.replan_requested = False
    fake.aggro_zones(gone)
    check("out of view: the zone stays at its last tile, no replan",
          mover.danger.get(("seen", 0x222)) == ((117, 100), 13) and not mover.replan_requested, str(mover.danger))
    t, xy, r, _ = fake.recent_guards[0x222]
    fake.recent_guards[0x222] = (t, xy, r, time.monotonic() - loop_lumber.ROUTE_ZONE_S - 1)
    fake.aggro_zones(gone)
    check("after ROUTE_ZONE_S: gone", ("seen", 0x222) not in mover.danger, str(mover.danger))
    near = SimpleNamespace(serial=0x223, name="a wolf", body=0xE1, kind="monster", hostile=False,
                           aggression="default", distance=6, flee_radius=8)
    fake.last_threats = SimpleNamespace(threats=[near])
    fake.aggro_zones({"world": {"mobiles": {"0x00000223": {"x": 106, "y": 100}}}})
    fake.last_threats = SimpleNamespace(threats=[])
    fake.aggro_zones(gone)
    check("one that vanished 6 tiles off (despawned, hidden: not walked out of view) leaves no route zone",
          ("seen", 0x223) not in mover.danger, str(mover.danger))
    # live 2026-10-05 (Sacred Pools): landed 6 tiles from a headless; the zone shrank to 5, then a tile more per step in
    head = SimpleNamespace(serial=0x224, name="a headless", body=0x1F, kind="monster", hostile=False,
                           aggression="default", distance=6, flee_radius=8)
    fake.last_threats = SimpleNamespace(threats=[head])
    at = [(100, 100)]
    fake.link = SimpleNamespace(pos=lambda st: (*at[0], 0, 0))
    hl = {"world": {"mobiles": {"0x00000224": {"x": 106, "y": 100}}}}
    fake.aggro_zones(hl)
    first = mover.danger.get(("seen", 0x224))
    at[0] = (101, 100)                                   # a step toward it (5 tiles): it didn't move
    fake.aggro_zones(hl)
    check("a zone we stand in shrinks to just inside us once, not a tile more per step in",
          first == ((106, 100), 5) and mover.danger.get(("seen", 0x224)) == ((106, 100), 5), str(mover.danger))


def unit_boxed_in():
    """User 2026-10-05 (witcher_137, surrounded by mobs on all sides): "He needs to recall home and mark this place
    unworkable". boxed_in disables the spot in the store (lumber_opt plans no trip there), tells the overseer, and
    hands over to monster_stop (run out of reach, recall home)."""
    print("\n== boxed in by creatures: the spot disabled, the overseer told, home by monster_stop ==")
    import loop_lumber
    import lumber_opt
    mem = memory.Memory(os.path.join(tempfile.mkdtemp(), "m.db"))
    stops = []
    wolf = SimpleNamespace(serial=0x111, name="a dire wolf", distance=6)
    fake = loop_fake(
        link=SimpleNamespace(state=lambda: {}, pos=lambda st: (100, 100, 0, 0)),
        watch=SimpleNamespace(update=lambda st, **kw: SimpleNamespace(dead=False)),
        tree_guards=lambda st, recent=True: [(wolf, (106, 100), 13)], k={"spot": {"id": "witcher_137"}},
        memory=mem, trip_n=1, monster_stop=lambda st, a, worst, swung, why: stops.append((worst, why)))
    loop_lumber.LumberLoop.boxed_in(fake, "boxed in by creatures (11 replans round them without getting nearer)")
    row = next((r for r in mem.lumber_spot_rows() if r["id"] == "witcher_137"), None)
    check("the spot is disabled with the reason (out of the planner's picks)",
          row is not None and row["status"] == "disabled" and "boxed in" in (row["reason"] or "")
          and "a dire wolf" in (row["reason"] or "")
          and lumber_opt.load_spots(mem).get("witcher_137", {}).get("status") == "disabled", str(row))
    js = [j for j in mem.junctures() if j["kind"] == "stuck"]
    check("an attention `stuck` juncture says the spot is disabled, with the creatures",
          len(js) == 1 and js[0]["severity"] == "attention" and js[0]["data"]["disabled"] is True
          and js[0]["data"]["creatures"][0]["name"] == "a dire wolf", str(js))
    check("then monster_stop with the nearest creature: out of reach and recall home",
          stops == [(wolf, "boxed in by creatures (11 replans round them without getting nearer)")], str(stops))
    mem.close()


def unit_death_cause():
    """died's cause (the planner's PK vs creature hazards read it: lumber_opt.death_cause): live 2026-10-08 a
    gloomwood hunter's arrows killed Dan while an unlabelled grey body stood 18 tiles off, and it said 'pk'.
    Whoever hit us within DEATH_BLAME_S decides; only with no hit blamed does a hostile player in view."""
    import loop_lumber
    import types
    print("\n== death cause: who hit us, not who was in view ==")
    grey = SimpleNamespace(serial=0x7196E8, hostile=True, player=True)

    def fake_loop(attacked, rows, ghost=False, seen=(grey,), events=(), marks=None):
        fake = loop_fake(attacked=attacked, last_threats=SimpleNamespace(
            threats=list(seen), under_attack=True, to_dict=lambda: {}), death_recorded=False,
            memory=SimpleNamespace(juncture=lambda *a: None, job_event=lambda job, kind, data, **kw:
                                   (rows if job == "lumber" else marks if marks is not None else []).append(data)),
            _where=lambda st: {}, post_threat=lambda *a, **kw: "red X at 18 tiles", _attack_scan=0, _checking=0,
            watch=SimpleNamespace(params=threats.Params()), k={"spot": {"id": "sim"}}, trip_n=1)
        last = {"world": {"self": {"stats": {"graphic": 0x192 if ghost else 0x190}}}, "movement": {}}
        fake.link = SimpleNamespace(state=lambda: last, last=last, events=list(events))
        for m in ("record_death", "attacked_by_players", "mark_pk"):
            setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
        return fake

    def cause(attacked, **kw):
        rows = []
        try:
            loop_lumber.LumberLoop.died(fake_loop(attacked, rows, **kw), {}, "ghost body")
        except loop_lumber.Unsafe:
            pass
        return rows[0]["cause"]
    now = time.time()
    check("a creature's arrows killed us, a grey body in view: mob", cause({0x71F989: (now - 1, False)}) == "mob")
    check("a player hit us: pk", cause({0x71F989: (now - 1, False), 0x1234: (now - 2, True)}) == "pk")
    check("the creature's hit was long ago: the player in view makes it pk",
          cause({0x71F989: (now - loop_lumber.DEATH_BLAME_S - 1, False)}) == "pk")
    # live 2026-10-10 (witcher_105): the blue gorilkaenjoyer attacked inside the thief recall; no threat check ran
    # between his "… is attacking you!" and the death, and it said 'unknown'
    blue = threats.Threat(serial=0x6A2E, name="gorilkaenjoyer", body=400, notoriety=1, kind="blue", player=True)
    marks = []
    check("a player named in '… is attacking you!' heard inside the escape: pk, and he is a known PK from now on",
          cause({}, seen=(blue,), events=[{"ev": "speech_heard", "text": "gorilkaenjoyer is attacking you!"}],
                marks=marks) == "pk"
          and [(m["name"], m["serial"]) for m in marks] == [("gorilkaenjoyer", 0x6A2E)], str(marks))
    # live 2026-10-09 (witcher_193): the escape's six casts ended 'dead' and threat_stop stopped the run with no
    # death event, so the jobs page counted 0 deaths to PKs
    rows = []
    fake = fake_loop({}, rows, ghost=True)
    try:
        loop_lumber.LumberLoop.threat_stop(fake, {}, None, None, {}, loop_lumber.Unsafe, "recall failed: dead")
    except loop_lumber.Unsafe:
        pass
    check("a threat stop as a ghost records the death itself (pk: a red in view)", [r["cause"] for r in rows] == ["pk"],
          str(rows))
    try:
        loop_lumber.LumberLoop.died(fake, {}, "ghost body")
    except loop_lumber.Unsafe:
        pass
    check("... once: died() after it adds no second record", len(rows) == 1, str(rows))


def unit_run_and_recall():
    """run_and_recall never stops in the field (user, 2026-10-05: "If we fail to recall, we should just run away"):
    run, one cast, run again; with nothing after us, a stand-and-recast try, the next one RECALL_RETRY_S later
    unless something comes after us; the overseer hears of it after RECALL_ALERT_TRIES failures; only a recall that
    lands or death ends it. From players (user 2026-10-11): legs toward the guards, a cast only with the gap open
    and a heal spell's chance right before it; a leg that can't go is a run away and a cast; no route (an island):
    run-then-cast as for creatures."""
    print("\n== run_and_recall: run, cast, run again until a recall lands; the overseer told after 2 failures ==")
    import types
    import loop_lumber
    log_, juncs = [], []
    after_us = [True, True, False, False, True]       # gain_distance: something within RECALL_GAP before each try
    outcome = {"casts": 0, "land_at": 4, "die_at": None, "pk": []}
    state = {"dead": False}

    def gain_distance(st, a, swung, players=False):
        ran = after_us.pop(0) if after_us else False
        log_.append("run" if ran else "look")
        return ran

    def recall_out(st, a, worst, swung, pk=True, why=None, what=None, attempts=None, gate=None):
        outcome["casts"] += 1
        outcome["pk"].append(pk)
        log_.append(f"cast:{attempts}")
        if outcome["casts"] == outcome["land_at"]:
            raise loop_lumber.Unsafe("escaped by recall")
        if outcome["casts"] == outcome["die_at"]:
            state["dead"] = True
        return "recall failed after 1 cast(s): disturbed"
    fake = loop_fake(
        gain_distance=gain_distance, recall_out=recall_out, creature={"recalled": False, "recall_fails": 0},
        link=SimpleNamespace(state=lambda: {}, pos=lambda st: (5, 6, 0, 0), events=[]),
        watch=SimpleNamespace(update=lambda st, **kw: SimpleNamespace(dead=state["dead"])),
        memory=SimpleNamespace(juncture=lambda *a: juncs.append(a)), trip_n=1, k={"spot": {"id": "sim"}},
        pacer=lambda st, a: None, flight_hit=lambda *a, **kw: None, guard_route=lambda st, w: route[0],
        escape_heal=lambda st, a: log_.append("heal"), doing=lambda *a: None, _guard_run=False, _flee_mark=0,
        guard_summary=None, red_flight_start=lambda: None, red_flight_end=lambda: None)
    route = [None]
    fake.threat_name = loop_lumber.LumberLoop.threat_name
    fake.run_and_recall = types.MethodType(loop_lumber.LumberLoop.run_and_recall, fake)
    retry, look = loop_lumber.RECALL_RETRY_S, loop_lumber.KEEP_RUNNING_LOOK_S
    loop_lumber.RECALL_RETRY_S, loop_lumber.KEEP_RUNNING_LOOK_S = 5.0, 0.05
    try:
        landed = False
        try:
            fake.run_and_recall({}, SimpleNamespace(dead=False), None, {}, "it followed us")
        except loop_lumber.Unsafe:
            landed = True
        check("a run before each one-cast try while something is after us; with nothing after us a stand-and-recast "
              "try, then a look-around (no cast) until something came after us again: a run, a cast that landed",
              landed and log_ == ["run", "cast:1", "run", "cast:1", "look", "cast:None", "look", "run", "cast:1"]
              and fake.creature["recalled"] is True and fake.creature["recall_fails"] == 3, str(log_))
        check("one urgent keep_running threat juncture, after the second failure",
              len(juncs) == 1 and juncs[0][1] == "threat" and juncs[0][3] == "urgent"
              and juncs[0][4]["action"] == "keep_running" and juncs[0][4]["fails"] == 2, str(juncs))
        log_.clear(), juncs.clear()
        after_us[:] = [True, True, True]
        outcome.update(casts=0, land_at=None, die_at=3)
        fake.creature["recalled"] = False
        fake.run_and_recall({}, SimpleNamespace(dead=False), None, {}, "it followed us")
        check("death ends it (the caller then stops)", outcome["casts"] == 3 and not fake.creature["recalled"],
              str(log_))
        # players, a guarded place reachable on foot: legs toward it; the gap (gap_clear) before each leg and after it
        log_.clear(), juncs.clear()
        state["dead"] = False
        fake.creature.update(recalled=False, recall_fails=0)
        route[0] = guards.Route("reached", [(5, 6), (300, 6)], ((300, 6), 2))
        gaps = [None, None, None, None, None, "clear", None, "clear", "clear"]   # he caught up again after cast 1
        legs = [None, None, None, "0x00106357 at (9, 6) is nearer (45, 6) than we are", None]
        fake.gap_clear = lambda s: gaps.pop(0) if gaps else "clear"

        def guard_leg(st, worst, swung, rt, t0, why, fails, stop=None):
            log_.append("leg:" + ("to the gap" if stop is not None else "whole"))
            return legs.pop(0) if legs else None
        fake.guard_leg = guard_leg
        after_us[:] = [True]
        outcome.update(casts=0, land_at=3, die_at=None, pk=[])
        landed = False
        try:
            fake.run_and_recall({}, SimpleNamespace(dead=False), None, {}, None, players=True)
        except loop_lumber.Unsafe:
            landed = True
        check("players, a guarded place reachable on foot: legs toward it, no cast while he is within the gap; once "
              "it opens a heal spell's chance, then one pk cast; a leg he stands in the way of: a run away and a cast; "
              "after a failed cast with the gap open a whole leg before the next; no keep_running juncture",
              landed and log_ == ["leg:to the gap", "leg:to the gap", "leg:to the gap", "heal", "cast:1",
                                  "leg:to the gap", "run", "heal", "cast:1", "leg:whole", "heal", "cast:1"]
              and outcome["pk"] == [True] * 3 and juncs == [] and fake.creature["recall_fails"] == 0
              and fake._guard_run is False, f"{log_} {outcome} {juncs}")
        # live 2026-10-09 (witcher_193, mauna kea): no guarded place within 250 tiles; six standing casts disturbed.
        # Now: none reachable on foot (an island), or none known
        log_.clear()
        route[0] = None
        after_us[:] = [True, False, True, True, True]          # the second look finds nobody near: cast standing
        outcome.update(casts=0, land_at=5, die_at=None, pk=[])
        landed = False
        try:
            fake.run_and_recall({}, SimpleNamespace(dead=False), None, {}, None, players=True)
        except loop_lumber.Unsafe:
            landed = True
        check("players, no guarded place reachable (an island): never a standing multi-cast (one cast per try), a run "
              "before each while he is near, a heal spell's chance before each cast, until one lands",
              landed and log_ == ["run", "heal", "cast:1", "look", "heal", "cast:1", "run", "heal", "cast:1",
                                  "run", "heal", "cast:1", "run", "heal", "cast:1"], str(log_))
    finally:
        loop_lumber.RECALL_RETRY_S, loop_lumber.KEEP_RUNNING_LOOK_S = retry, look


class CastLink:
    """A link for the cast methods' unit checks: `answer(pkt, link)` gives the server's events for each packet sent;
    waits look once at the state (nothing sleeps)."""

    def __init__(self, st, answer):
        self.last, self.answer, self.events, self.sent = st, answer, [], []

    def state(self):
        return self.last

    def pos(self, st=None):
        return (st or self.last)["movement"]["pos"]

    def act(self, pkt):
        self.sent.append(pkt)
        self.events += self.answer(pkt, self)

    def wait(self, pred, timeout, poll=0.05, full=True):
        return self.last if pred(self.last) else None


def cast_fake(st, answer, **kw):
    """A LumberLoop stand-in with the real cast methods bound (escape_heal, care_cast, dispel_field) over a CastLink.
    `timeline`: its human pauses ("wait", kind), packets ("pkt", id) and cursor cancels ("cancel",) in order."""
    import types
    import loop_lumber
    rows, expected, timeline = [], [], []
    link = CastLink(st, answer)
    act = link.act

    def act_logged(pkt):
        timeline.append(("pkt", pkt[0]))
        act(pkt)
    link.act = act_logged
    fake = loop_fake(
        link=link, aid=healing.SelfCare(), _aid_scan=0, watch=SimpleNamespace(hits=[]),
        player_foes=set(), no_reagents=set(), mode="work", trip_n=1, k={"spot": {"id": "sim"}}, _acting=False,
        _later=[], _checking=0, ledger=SimpleNamespace(expect=lambda *a: expected.extend(a)),
        memory=SimpleNamespace(job_event=lambda job, kind, data, **w: rows.append((kind, data))),
        human=SimpleNamespace(wait=lambda kind: timeline.append(("wait", kind))),
        drop_cursor=lambda: timeline.append(("cancel",)),
        _where=lambda st: {}, rows=rows, expected=expected, timeline=timeline, **kw)
    for m in ("escape_heal", "care_cast", "dispel_field", "cursor", "since", "self_serial", "later", "flush_later"):
        setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
    return fake


def dan_state(hits=41, mana=100, pearls=3, heal_potion=True):
    """Outland Dan mid-getaway: Magery 80.2, reagents in the pack (3 of each, `pearls` black pearls), a heal potion."""
    items = {f"0x{BACKPACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{SELF:08X}"}}
    for i, g in enumerate(sorted(combat.REAGENTS)):
        items[f"0x{SPELL_REGS + i:08X}"] = {"graphic": g, "amount": pearls if g == 0x0F7A else 3,
                                            "container": f"0x{BACKPACK:08X}"}
    if heal_potion:
        items["0x44ADE002"] = {"graphic": HEAL_G, "amount": 5, "container": f"0x{BACKPACK:08X}"}
    return {"world": {"self": {"hits": hits, "hits_max": 100, "mana": mana, "body": 0x190,
                               "skills": {str(healing.MAGERY_SKILL_ID): {"value": 802}}},
                      "items": items, "mobiles": {}, "buffs": {}},
            "movement": {"self_serial": SELF, "pos": [4241, 812, 0, 0]}}


def unit_escape_heal():
    """escape_heal (user 2026-10-11: "GHeal takes longer to cast than mini-heal (In Mani) so mini-heals are harder to
    interrupt"; Dan's hits 63 -> 41 -> 24 -> 4 with 100 mana unused): right before a getaway's recall cast, below 60 %
    with the heal potion's clock running, Greater Heal when the gap is open, Heal when pressed (a foe within spell
    range, a hit just now); a cast its cursor answered with ourselves, a flee_aid 'spell' event standing in mode 'gap';
    a heal potion that can go now is left to recall_out's flee_aid; a disturbed cast returns at once."""
    print("\n== escape_heal: Greater Heal with the gap open, Heal when pressed, the recall either way ==")
    import loop_lumber
    heal, gheal = healing.HEAL, healing.GREATER_HEAL

    def server(pkt, link):
        if pkt[0] == 0xFF:                                   # the cast: its cursor
            return [{"ev": "target", "cursor_id": 0x5A0, "cursor_type": 0}]
        if pkt[0] == 0x6C:                                   # answered with us: +30
            link.last["world"]["self"]["hits"] += 30
        return []
    now = time.monotonic()
    fake = cast_fake(dan_state(), server)
    fake.aid.used(healing.Aid("heal", 0x44ADE002, HEAL_G, "x"), now - 2.0)          # the potion drunk 2 s ago
    fake.watch.hits = [(time.time() - 5.0, 63), (time.time() - 4.9, 41)]             # the last hit 4.9 s ago
    ok = fake.escape_heal(fake.link.last, SimpleNamespace(threats=[]))
    cur = {"cursor_id": 0x5A0, "cursor_type": 0}
    check("gap open, potion cooling: Greater Heal cast, its cursor answered with ourselves, +30",
          ok and fake.link.sent == [actions.cast_spell(gheal), combat.target_self(cur, SELF, [4241, 812, 0, 0], 0x190)]
          and fake.link.last["world"]["self"]["hits"] == 71, str(fake.link.sent))
    fake.flush_later()                                       # care_cast's event is deferred (later), as in a threat check
    ev = [d for k, d in fake.rows if k == "flee_aid"]
    check("a flee_aid 'spell' event: standing, mode 'gap', Greater Heal, hits 41 -> 71, no failure; reagents spent",
          len(ev) == 1 and ev[0]["kind"] == "spell" and ev[0]["spell"] == "Greater Heal" and ev[0]["standing"]
          and ev[0]["mode"] == "gap" and ev[0]["hits"] == 41 and ev[0]["hits_after"] == 71 and ev[0]["failure"] is None
          and len(fake.expected) == 4 and fake.mode == "work", str(ev))
    fake = cast_fake(dan_state(), server)
    fake.aid.used(healing.Aid("heal", 0x44ADE002, HEAL_G, "x"), now - 2.0)
    fake.player_foes = {0x106357}
    red = SimpleNamespace(serial=0x106357, distance=9)
    fake.escape_heal(fake.link.last, SimpleNamespace(threats=[red]))
    check("the red 9 tiles off (spell range): Heal, the 0.5 s cast", fake.link.sent[:1] == [actions.cast_spell(heal)],
          str(fake.link.sent))
    fake = cast_fake(dan_state(), server)
    fake.aid.used(healing.Aid("heal", 0x44ADE002, HEAL_G, "x"), now - 2.0)
    fake.watch.hits = [(time.time() - 1.0, 63), (time.time() - 0.5, 41)]
    fake.escape_heal(fake.link.last, SimpleNamespace(threats=[]))
    check("hit 0.5 s ago, nobody in view: Heal", fake.link.sent[:1] == [actions.cast_spell(heal)], str(fake.link.sent))
    fake = cast_fake(dan_state(), server)
    check("the heal potion can go now: no spell (recall_out's flee_aid drinks it)",
          not fake.escape_heal(fake.link.last, SimpleNamespace(threats=[])) and fake.link.sent == [])
    fake = cast_fake(dan_state(hits=70, heal_potion=False), server)
    check("70/100: no spell", not fake.escape_heal(fake.link.last, SimpleNamespace(threats=[])) and fake.link.sent == [])
    fake = cast_fake(dan_state(heal_potion=False),
                     lambda pkt, link: [{"ev": "cliloc", "cliloc": 500641}] if pkt[0] == 0xFF else [])
    t0 = time.monotonic()
    ok = fake.escape_heal(fake.link.last, SimpleNamespace(threats=[]))
    fake.flush_later()
    ev = [d for k, d in fake.rows if k == "flee_aid"]
    check("disturbed (500641): back at once, no target sent, the event says 'disturbed', no reagents expected",
          not ok and len(fake.link.sent) == 1 and time.monotonic() - t0 < 0.5 and ev and ev[0]["failure"] == "disturbed"
          and fake.expected == [], f"{fake.link.sent} {ev}")
    check("ESCAPE_HEAL_CURSOR_WAIT_S covers Greater Heal's 1.25 s", loop_lumber.ESCAPE_HEAL_CURSOR_WAIT_S > 1.27)


def unit_hop_salvage():
    """try_hop after an escape recall decides like storing (home_after_recall): settled first, in mode 'salvage'
    (only players and death count). Live 2026-10-13 a resting horse blamed for a spell crashed
    lumber-20261013-161548-a508 at the landing; 2026-10-14 lxl's reflected spell was counted as 'taking damage, no
    creature in view' during the hop's hatchet clicks and stopped lumber-20261014-112045-b23a there with 1201 logs
    carried. Here the hatchets' clicks stand for the threat check: outside 'salvage' they stop the run like that."""
    print("\n== try_hop: the decision settled and in 'salvage': a leftover spell can't stop the run at the landing ==")
    import types
    import loop_lumber
    events, steps = [], []
    st = {"world": {"self": {"hits": 100, "hits_max": 100}}, "movement": {"pos": [4134, 1429, 6, 0]}}
    fake = loop_fake(mode="work")

    def clicks(s):
        steps.append(("clicks", fake.mode))
        if fake.mode != "salvage":                  # what _check_threats did with the reflected spell (work mode)
            raise loop_lumber.Unsafe("threat: taking damage (taking damage, no creature in view or just out of it "
                                     "that could have hit us); stopping")
        return {0x41CAB6B7: (2481, "label")}

    def plan(*a, **kw):
        steps.append(("plan", fake.mode))
        return {"hop": {"spot": "witcher_1", "logs_per_trip": 5000, "gain_logs": 40}}
    fake.__dict__.update(
        link=SimpleNamespace(state=lambda: st, pos=lambda s: s["movement"]["pos"]), hop_blocked=lambda s: None,
        count=lambda s, g: 888, doing=lambda *a: None, self_serial=lambda s: 1, facet_now=lambda s: 0,
        args=SimpleNamespace(spots=None), k={"spot": {"id": "witcher_256"}}, home={}, trip_n=1,
        hatchet_uses=clicks, uses_needed=lambda logs: 1000, _where=lambda s: {},
        memory=SimpleNamespace(job_event=lambda job, kind, data, **w: events.append((kind, data))),
        settle_at_home=lambda: steps.append(("settled", fake.mode)))
    fake.try_hop = types.MethodType(loop_lumber.LumberLoop.try_hop, fake)
    saved = loop_lumber.lumber_opt.plan_from_store
    loop_lumber.lumber_opt.plan_from_store = plan
    try:
        out = fake.try_hop("threat: red lxl at 18 tiles", None, recall=False)
    finally:
        loop_lumber.lumber_opt.plan_from_store = saved
    check("settled before the plan; the plan and the clicks in 'salvage'; the hop goes (settled again); 'work' after",
          out is not None and out["spot"] == "witcher_1" and fake.mode == "work"
          and steps == [("settled", "work"), ("plan", "salvage"), ("clicks", "salvage"), ("settled", "work")],
          f"{out} {steps} mode {fake.mode}")


def unit_hop_hatchets_out():
    """Live 2026-11-21 16:57-17:03 (lumber-20261121-164853-6cb7, -165828-3741, -170233-888b): the house shelf was out of
    hatchets, so every run started short (~1540 uses for 2000) and each tracked red ended it at home, 'storing first'
    for a top-up that couldn't come. Short hatchets still refuse a hop while home may have more; after a top-up at
    home came up short this run (hatchets_out) the hop goes on; with no uses left it never does."""
    print("\n== try_hop with short hatchets: store first only when home may have more ==")
    import types
    import loop_lumber
    st = {"world": {"self": {"hits": 100, "hits_max": 100}}, "movement": {"pos": [3575, 3251, 6, 0]}}
    uses = {0x456F90A1: (1540, "label")}
    fake = loop_fake(mode="work")
    fake.__dict__.update(
        link=SimpleNamespace(state=lambda: st, pos=lambda s: s["movement"]["pos"]), hop_blocked=lambda s: None,
        count=lambda s, g: 300, doing=lambda *a: None, self_serial=lambda s: 1, facet_now=lambda s: 0,
        args=SimpleNamespace(spots=None), k={"spot": {"id": "witcher_57"}}, home={}, trip_n=1,
        hatchet_uses=lambda s: uses, uses_needed=lambda logs: 2000, _where=lambda s: {},
        memory=SimpleNamespace(job_event=lambda job, kind, data, **w: None), settle_at_home=lambda: None)
    fake.try_hop = types.MethodType(loop_lumber.LumberLoop.try_hop, fake)
    saved = loop_lumber.lumber_opt.plan_from_store
    loop_lumber.lumber_opt.plan_from_store = lambda *a, **kw: {
        "hop": {"spot": "witcher_116", "logs_per_trip": 10000, "gain_logs": 60}}
    try:
        fake.hatchets_out = False
        first = fake.try_hop("threat: red Dobner at 99 tiles", None, recall=False)
        fake.hatchets_out = True
        second = fake.try_hop("threat: red Dobner at 99 tiles", None, recall=False)
        uses[0x456F90A1] = (0, "label")
        third = fake.try_hop("threat: red Dobner at 99 tiles", None, recall=False)
    finally:
        loop_lumber.lumber_opt.plan_from_store = saved
    check("home may have more: store first; home had none: hop on; no uses left: store",
          first is None and second is not None and second["spot"] == "witcher_116" and third is None,
          f"{first} {second} {third}")


def unit_named_attacker():
    """'<name> is attacking you!' marks the player a known PK even when he isn't in view (live 2026-10-14: lxl's
    line came as the escape recall landed; only players in view were marked, so he wasn't). His serial comes from
    the players seen this run when one matches."""
    print("\n== '<name> is attacking you!': a known PK, in view or not ==")
    import types
    import loop_lumber
    marks = []
    seen = threats.Threat(serial=0x500, name="Lord Saisho Hakai", body=0x190, notoriety=3, kind="blue", player=True,
                          evidence=[], distance=5)
    fake = SimpleNamespace(
        link=SimpleNamespace(events=[{"ev": "speech_heard", "text": "lxl is attacking you!"},
                                     {"ev": "speech_heard", "text": "Saisho Hakai is attacking you!"},
                                     {"ev": "speech_heard", "text": "Thugnificent is attacking you!"}]),
        _attack_scan=0, players_seen={0x001BCCFD: "lxl", 0x500: "Lord Saisho Hakai"},
        watch=SimpleNamespace(params=threats.Params()), k={"spot": {"id": "witcher_256"}}, trip_n=1,
        _where=lambda st: {}, _checking=0,
        memory=SimpleNamespace(job_event=lambda job, kind, data, **w: marks.append((data["name"], data["serial"]))))
    for m in ("attacked_by_players", "mark_pk"):
        setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
    got = fake.attacked_by_players({}, SimpleNamespace(threats=[seen]), "attacked us")
    check("returns the one in view; marks all three: the one in view with his serial, lxl out of view with the serial "
          "seen earlier this run, Thugnificent (never seen) by name",
          [t.serial for t in got] == [0x500] and sorted(marks, key=lambda m: m[0]) == sorted(
              [("Lord Saisho Hakai", 0x500), ("lxl", 0x001BCCFD), ("Thugnificent", None)], key=lambda m: m[0])
          and {"lxl", 0x001BCCFD, "thugnificent", "saisho hakai", 0x500} <= fake.watch.params.known_pks,
          f"{got} {marks} {sorted(map(str, fake.watch.params.known_pks))}")
    fake.link.events.append({"ev": "speech_heard", "text": "Bee Loga is attacking you!"})
    check("record_death's call with no assessment (a=None): nobody returned, the name still marked",
          fake.attacked_by_players({}, None, "killed us") == [] and marks[-1] == ("Bee Loga", None), str(marks))


def unit_no_harvest():
    """User 2026-10-13 (witcher_26, lumber-20261013-152138-72a9): "Harvesting is not allowed in this area." at a stand
    3 tiles from one that gave 894 logs ended the run after four 'no recognised outcome's. Now it is an outcome
    (lumber.json no_harvest_texts): the trees within reach are ruled out for good (memory: no_harvest, like not_tree)
    and leave the trip's list; the run goes on at the next stand."""
    print("\n== 'Harvesting is not allowed in this area.': ruled out for good, the next stand ==")
    import types
    import loop_lumber
    from memory import Memory
    know = json.load(open(f"{ROOT}/harness/data/loops/lumber.json", encoding="utf-8"))
    evs = [{"ev": "cliloc", "serial": 0xFFFFFFFF, "cliloc": 1010018},
           {"ev": "speech_heard", "serial": 0xFFFFFFFF, "name": "System", "text": "Harvesting is not allowed in this area."}]
    check("outcome(): the live lines -> no_harvest",
          LumberLoop.outcome(SimpleNamespace(k=know, since=lambda m: evs[m:]), 0) == ("no_harvest", 0))
    anchor = {"x": 2144, "y": 576, "z": 0, "graphic": "0x0CE0"}
    near, far = {"x": 2146, "y": 577, "z": 0, "graphic": "0x0CE0"}, {"x": 2149, "y": 575, "z": 0, "graphic": "0x0CE0"}
    mem = Memory(os.path.join(tempfile.mkdtemp(), "h.db"))
    events = []
    fake = loop_fake(
        doing=lambda *a: None, tree_z_ok=lambda t: None, tree_rethink=lambda *a: None,
        link=SimpleNamespace(pos=lambda st: (2145, 575, 0), state=lambda: {}, last={}),
        mover=SimpleNamespace(walk_to=lambda *a, **kw: None), walk_to_work=lambda *a, **kw: None,
        timing={"walk_out_s": 1.0, "tree_walk_s": 0.0},
        trip_n=1, k={"spot": {"id": "witcher_26"}}, harvesting=False, ending=None, break_due=False,
        finish_requested=False, args=SimpleNamespace(max_attempts_per_stand=60, logs_per_trip=500),
        track_ensure=lambda *a: None, unstick=lambda stand: False, stats={}, attempt=lambda: ("no_harvest", 0),
        chopped=lambda *a: None, stash_now=lambda: None, facet=0,
        memory=SimpleNamespace(harvest_record=mem.harvest_record,
                               job_event=lambda job, kind, rec, **kw: events.append(rec)))
    for name in ("work_stand", "tree_route_max"):
        setattr(fake, name, types.MethodType(getattr(loop_lumber.LumberLoop, name), fake))
    trees = [near, far]
    tally = {"gained": 0, "attempts": 0, "successes": 0, "unknown": 0}
    fake.work_stand(anchor, trees, tally)          # returns (next stand) instead of Abort
    check("the stand ends 'no_harvest' at once; the trees within 2 leave the trip's list, the one 4 off stays",
          events and events[0]["end"] == "no_harvest" and events[0]["attempts"] == 0 and trees == [far]
          and tally["unknown"] == 0, f"{events} {trees} {tally}")
    check("memory: both trees within 2 ruled out for good (not available even a year on); the far one untouched",
          not mem.harvest_available(0, 2144, 576, 0, 60, time.time() + 365 * 86400)
          and not mem.harvest_available(0, 2146, 577, 0, 60, time.time() + 365 * 86400)
          and mem.harvest_available(0, 2149, 575, 0, 60, time.time()))
    mem.close()


def unit_dispel_field():
    """dispel_field, the Mover's `dispel` (user 2026-10-11: "PKs will also cast walls as Jimi Hendrix did (In Sanct
    Ylem) which we can dispel with the spell Dispel Field"): the cast (0xFF sub 4, spell 34), its cursor answered with
    the field item (0x6C on its serial, tile and graphic), reagents declared, a `dispel` event; paced by hand (user:
    "that isn't something Razor could script"): a 'read' reaction before the cast, an 'aim' pause before the target;
    a wall gone during the aim gets the cursor cancelled, no target; not cast when it would eat into Recall's 11 mana
    or Recall's black pearl; a cast without a cursor reports False."""
    print("\n== dispel_field: An Grav at the wall by hand, Recall's mana and pearl kept ==")
    import loop_lumber
    wall = {"x": 4187, "y": 799, "z": 0, "graphic": 0x4D1B}
    field = 0x40F00001

    def walled(**kw):
        st = dan_state(**kw)
        st["world"]["items"][f"0x{field:08X}"] = dict(wall)
        return st

    def server(pkt, link):
        return [{"ev": "target", "cursor_id": 0x5A1, "cursor_type": 0}] if pkt[0] == 0xFF else []
    fake = cast_fake(walled(mana=40), server)
    ok = fake.dispel_field(field, wall)
    check("40 mana, 3 pearls: cast Dispel Field, target the wall item",
          ok and fake.link.sent == [actions.cast_spell(loop_lumber.DISPEL_FIELD),
                                    actions.target_object(0x5A1, field, 4187, 799, 0, 0x4D1B, 0)],
          str(fake.link.sent))
    check("by hand: a 'read' reaction before the cast, an 'aim' pause before the target",
          fake.timeline == [("wait", "read"), ("pkt", 0xFF), ("wait", "aim"), ("pkt", 0x6C)], str(fake.timeline))
    gone = cast_fake(dan_state(mana=40), server)        # the wall's item isn't in view by the end of the aim
    check("the wall went during the aim: the cursor cancelled, no target, True (the way is open)",
          gone.dispel_field(field, wall) and gone.timeline == [("wait", "read"), ("pkt", 0xFF), ("wait", "aim"),
                                                              ("cancel",)], str(gone.timeline))
    rows = [d for k, d in fake.rows if k == "dispel"]
    check("its reagents declared spent; a dispel event (ok, the field's serial and tile)",
          sorted(g for _, g, _ in fake.expected) == sorted(combat.SPELL_REAGENTS[loop_lumber.DISPEL_FIELD])
          and rows and rows[0]["ok"] and rows[0]["serial"] == f"0x{field:08X}" and rows[0]["at"] == [4187, 799],
          f"{fake.expected} {rows}")
    fake = cast_fake(dan_state(mana=24), server)
    check("24 mana: Recall's 11 kept, Dispel Field's 14 don't fit: not cast",
          not fake.dispel_field(field, wall) and fake.link.sent == [])
    fake = cast_fake(dan_state(pearls=1), server)
    check("one black pearl (Recall's): not cast",
          not fake.dispel_field(field, wall) and fake.link.sent == []
          and "black pearl" in [d for k, d in fake.rows if k == "dispel"][0]["failure"], str(fake.rows))
    fake = cast_fake(dan_state(), lambda pkt, link: [{"ev": "cliloc", "cliloc": 500641}] if pkt[0] == 0xFF else [])
    check("disturbed: no cursor, False, nothing targeted", not fake.dispel_field(field, wall)
          and len(fake.link.sent) == 1 and fake.expected == [])


def unit_guard_route():
    """guard_route (user 2026-10-11: "run towards the nearest guard zone no matter how far away it is. Unless we're
    trapped on an island"): near the spot the route planned before the trip answers at once (an island: None, so
    run-and-recall); away from it a plan from where we stand on the Mover's map; no map: a straight line; none known:
    None."""
    print("\n== guard_route: the spot's route, an island, a plan from here, no map, none known ==")
    import types
    import loop_lumber

    class Grid:
        DX, DY = (0, 1, 1, 1, 0, -1, -1, -1), (-1, -1, 0, 1, 1, 1, 0, -1)

        def can_walk(self, x, y, z, d):
            n = (x + self.DX[d], y + self.DY[d])
            return (*n, 0) if 0 <= n[0] < 400 and 0 <= n[1] < 60 else None
    walk = [Grid()]
    here = [(10, 10)]
    fake = SimpleNamespace(
        link=SimpleNamespace(pos=lambda st: (*here[0], 0, 0)), memory=SimpleNamespace(guard_points=lambda f: {(300, 20)}),
        guard_banks=[], k={"spot": {"id": "sim"}, "harvest": {"area": {"center": [10, 10], "radius": 5}}},
        spot_routes={}, mover=SimpleNamespace(walk_map=lambda st: walk[0]), guard_summary=None)
    for m in ("guard_route", "guard_goals"):
        setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
    st = {"world": {"self": {"map": 0}, "mobiles": {}}}
    fake.spot_routes["sim"] = guards.Route("island", expanded=125046, source="spot")
    check("by the spot, its route says island: None (run away and recall)", fake.guard_route(st, None) is None
          and fake.guard_summary["status"] == "island" and fake.guard_summary["source"] == "spot", fake.guard_summary)
    fake.spot_routes["sim"] = guards.Route("reached", [(10, 10), (300, 20)], ((300, 20), 0), source="spot")
    r = fake.guard_route(st, None)
    check("by the spot, its route: used as it is", r is fake.spot_routes["sim"], str(r))
    here[0] = (100, 30)
    r = fake.guard_route(st, None)
    check("far from the spot: planned from here on the map, no distance cap (200 tiles)",
          r is not None and r.source == "escape" and r.status == "reached" and r.path[0] == (100, 30)
          and r.goal == ((300, 20), 0), str(r and r.summary()))
    walk[0] = None
    r = fake.guard_route(st, None)
    check("no map data: the straight line ('unmapped')", r is not None and r.status == "unmapped", str(r and r.summary()))
    fake.memory = SimpleNamespace(guard_points=lambda f: set())
    check("no guarded place known: None", fake.guard_route(st, None) is None
          and fake.guard_summary == {"status": "none known"}, fake.guard_summary)


def unit_escape_direction():
    """escape_tiles runs away from the players of a pk escape (run_from), not only from creature zones (live
    2026-10-11: with a player alone it fell back to due east, whichever side he came from)."""
    print("\n== escape_tiles: away from the player, whichever side he is on ==")
    import types
    import loop_lumber
    fake = SimpleNamespace(danger={}, mover=SimpleNamespace(danger={}, walk_map=lambda s: None,
                                                            mem_for=lambda f: SimpleNamespace(tiles=set())))
    fake.escape_tiles = types.MethodType(loop_lumber.LumberLoop.escape_tiles, fake)
    st = {"movement": {"pos": [100, 100, 0, 0]}, "world": {"self": {"map": 0}}}
    east = fake.escape_tiles(st, [(104, 100)])
    west = fake.escape_tiles(st, [(96, 100)])
    check("a player 4 tiles east: the goals lie west; 4 tiles west: east",
          east and all(g[0] < 100 for g in east) and west and all(g[0] > 100 for g in west), f"{east} {west}")


def unit_escape_walkable():
    """On the map the escape goals are tiles the walk reaches, fewest steps first (live 2026-10-20 10:35, Desert
    Outpost: the three straight-away goals were rock, no route within the bound, Dan stood under a horse archer's
    arrows through six disturbed recalls, 100 to 20 hits; the way out was 18 steps west)."""
    print("\n== escape_tiles on the map: walkable goals when straight away is rock ==")
    import types
    import loop_lumber
    # a creature 8 tiles north; south of us is rock; a passage runs west along y 100, then south along x 60
    open_ = {(x, 100) for x in range(60, 101)} | {(60, y) for y in range(100, 141)}

    class Walk:
        def can_walk(self, x, y, z, d):
            nx, ny = x + (0, 1, 1, 1, 0, -1, -1, -1)[d], y + (-1, -1, 0, 1, 1, 1, 0, -1)[d]
            return (nx, ny, 0) if (nx, ny) in open_ else None
    fake = SimpleNamespace(danger={}, mover=SimpleNamespace(danger={}, walk_map=lambda s: Walk(),
                                                            mem_for=lambda f: SimpleNamespace(tiles=set())))
    fake.escape_tiles = types.MethodType(loop_lumber.LumberLoop.escape_tiles, fake)
    st = {"movement": {"pos": [100, 100, 0, 0]}, "world": {"self": {"map": 0}}}
    goals = fake.escape_tiles(st, [(100, 92)])
    check("every goal is walkable and ESCAPE_RUN off; the first the nearest on foot not toward it, (80, 100)",
          goals and all(g in open_ and loop_lumber.cheb(g, (100, 92)) >= loop_lumber.ESCAPE_RUN for g in goals)
          and goals[0] == (80, 100), str(goals))
    # live 2026-12-27 14:02:57 (forge_299_1722): the new goal lay past an idle primordial, and Dan ran by it at 3 tiles
    open_ = {(x, 100) for x in range(60, 101)} | {(100, y) for y in range(70, 101)}
    fake.mover.danger = {("seen", 1): ((90, 100), 5)}         # holds the passage west; the way north is longer
    goals = fake.escape_tiles(st, [(108, 100)])
    check("a creature holding the nearer way: the goal lies up the free one, (100, 80)", goals[:1] == [(100, 80)],
          str(goals))
    open_ = {(x, 100) for x in range(60, 101)}
    goals = fake.escape_tiles(st, [(108, 100)])
    check("...no other way: past it all the same", goals[:1] == [(84, 100)], str(goals))


def unit_escape_met():
    """Live 2026-12-27 13:18 (mining-20261227-131426-1432, forge_1439_2436): fleeing a troll, Dan ran up to three idle
    ettins that came into view by each leg's goal, and one hit him for 29. A leg aims elsewhere once a creature it
    doesn't flee holds its goal; the ones it flees don't turn it."""
    print("\n== an escape leg whose goal turns out to have a creature by it aims elsewhere ==")
    import types
    import loop_lumber
    cheb = loop_lumber.cheb
    troll, ettin = 0x5E25A3, 0x91A5

    def leg(ettin_at, troll_zone=False, chases=True):
        """A walk from (100, 100), the troll 8 east: tiles walked, goals. The ettin shows within 17 tiles of us; a troll
        that doesn't chase leaves our view with the first step."""
        pos, trail, goals = [100, 100, 0, 0], [], []
        st = {"movement": {"pos": pos}, "world": {"self": {"map": 0}, "mobiles": {
            f"0x{troll:08X}": {"x": 108, "y": 100}}}}
        mover = SimpleNamespace(danger={}, steps=0)

        class Open:
            def can_walk(self, x, y, z, d):
                nx, ny = x + (0, 1, 1, 1, 0, -1, -1, -1)[d], y + (-1, -1, 0, 1, 1, 1, 0, -1)[d]
                return (nx, ny, 0) if 40 <= nx <= 160 and 40 <= ny <= 160 else None

        def walk_to(center, radius, label, max_moves=None, stop=None, **kw):
            goals.append(center())
            while cheb(pos[:2], center()) > radius:
                if why := stop(st):
                    return why
                for i in (0, 1):
                    pos[i] += (center()[i] > pos[i]) - (center()[i] < pos[i])
                mover.steps += 1
                trail.append(tuple(pos[:2]))
                if not chases:
                    st["world"]["mobiles"].clear()
                if cheb(pos[:2], ettin_at) <= 17:
                    mover.danger[("seen", ettin)] = (ettin_at, 13)
                if troll_zone:
                    mover.danger[("seen", troll)] = (tuple(goals[0]), 13)
            return None
        mover.walk_to, mover.walk_map = walk_to, lambda s: Open()
        fake = SimpleNamespace(mover=mover, danger={}, link=SimpleNamespace(state=lambda: st), doing=lambda *a: None)
        for m in ("escape_leg", "escape_tiles", "goal_met"):
            setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
        fled = {troll: (108, 100)}
        fake.escape_leg(st, fake.escape_tiles(st, list(fled.values())), "a troll", None, fled)
        return trail, goals
    clear_trail, clear_goals = leg((300, 300))
    goal = clear_goals[0]
    by = (goal[0] - 6, goal[1])                       # idle, 6 tiles past the first goal, out of view at the start
    trail, goals = leg(by)
    check("no creature by the goal: one goal, reached", len(clear_goals) == 1 and cheb(clear_trail[-1], goal) <= 1,
          str(clear_goals))
    check("an ettin comes into view by it: another goal, out of its zone and ESCAPE_RUN from the troll, reached",
          len(goals) == 2 and cheb(goals[1], by) > 13 and cheb(goals[1], (108, 100)) >= loop_lumber.ESCAPE_RUN
          and cheb(trail[-1], goals[1]) <= 1, f"{by} {goals} {trail}")
    check("the fled troll's own zone over the goal doesn't turn the leg", len(leg((300, 300), True)[1]) == 1)
    trail, goals = leg(by, chases=False)
    check("the troll out of view by then: the leg ends where the ettin shows, no new goal",
          len(goals) == 1 and cheb(trail[-1], by) == 17, f"{goals} {trail}")


def unit_escape_crowd():
    """Live 2026-10-20 13:14 (Prevalia Cemetary Crypt, a death): the run out of reach steered away from the 2 cursed
    remnants after us only and went into 2 more; then, one remnant keeping its distance, the runner stood to cast
    between its shots with another 1 tile off. Now the run steers away from every hostile in view, and a pacer's
    stand-and-cast waits for no shot while other creatures are after us."""
    print("\n== escape in a crowd: away from every hostile in view; no pacer wait among others ==")
    import types
    import loop_lumber

    def mob(serial, distance, hostile=True):
        return SimpleNamespace(serial=serial, kind="monster", hostile=hostile, distance=distance, name=f"m{serial}")
    pacer_t, near_t, far_t = mob(1, 12), mob(2, 1), mob(3, 30)
    # run_and_recall: a pacer alone stands and casts on its shot; with another within RECALL_GAP it runs first
    log_ = []
    fake = loop_fake(
        gain_distance=lambda st, a, swung, players=False: log_.append("run") or True,
        recall_out=lambda *a, **kw: (_ for _ in ()).throw(loop_lumber.Unsafe("escaped by recall")),
        creature={"recalled": False, "recall_fails": 0},
        link=SimpleNamespace(state=lambda: {}, pos=lambda st: (5, 6, 0, 0), events=[]),
        watch=SimpleNamespace(update=lambda st, **kw: SimpleNamespace(dead=False, threats=[])),
        memory=SimpleNamespace(juncture=lambda *a: None), trip_n=1, k={"spot": {"id": "sim"}},
        pacer=lambda st, a: (pacer_t, 4.85), next_shot_gate=lambda st, t, i: None,
        flight_hit=lambda *a, **kw: None, guard_route=lambda st, w: None, escape_heal=lambda st, a: None,
        doing=lambda *a: None, _guard_run=False, _flee_mark=0, guard_summary=None)
    fake.threat_name = loop_lumber.LumberLoop.threat_name
    for m in ("run_and_recall", "crowd_besides"):
        setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
    ran = {}
    for label, threats in (("alone", [pacer_t, far_t]), ("crowd", [pacer_t, near_t, far_t])):
        log_.clear()
        try:
            fake.run_and_recall({}, SimpleNamespace(dead=False, threats=threats), pacer_t, {}, "it shoots")
        except loop_lumber.Unsafe:
            pass
        ran[label] = list(log_)
    check("a pacer alone (another creature 30 tiles off): no run before the timed cast; with another 1 tile off: a "
          "run first", ran == {"alone": [], "crowd": ["run"]}, str(ran))
    # gain_distance: the goals are asked away from every hostile in view, the ones after us first
    asked = []
    st = {"world": {"mobiles": {f"0x{s:08X}": {"x": x, "y": y} for s, x, y in ((1, 100, 112), (2, 100, 101),
                                                                                (3, 100, 130))}},
          "movement": {"pos": [100, 100, 0, 0]}}
    g = loop_fake(link=SimpleNamespace(state=lambda: st, pos=lambda s: s["movement"]["pos"]),
                  watch=SimpleNamespace(update=lambda s, **kw: SimpleNamespace(threats=[pacer_t, near_t, far_t])),
                  mover=SimpleNamespace(steps=0), mode="work",
                  escape_tiles=lambda s, run_from: asked.append(list(run_from)) or [])
    g.gain_distance = types.MethodType(loop_lumber.LumberLoop.gain_distance, g)
    g.gain_distance(st, SimpleNamespace(threats=[pacer_t, near_t, far_t]), {})
    check("the run's goals are asked away from all three (the 2 after us first), then from those 2 alone",
          asked[:2] == [[(100, 112), (100, 101), (100, 130)], [(100, 112), (100, 101)]], str(asked))


def unit_thief_out():
    """thief_out (live 2026-10-10 witcher_105: the blue gorilkaenjoyer closed to 2 tiles again, attacked 0.6 s into the
    recall and disturbed five standing casts; Dan died): one standing cast; one that doesn't land is followed by the
    player escape's run-then-cast (run_and_recall, players) away from the suspect, never by standing recasts. A
    pouch going off with nobody in view keeps escape.escape's own recasting."""
    print("\n== thief_out: one standing cast, then run from the suspect and cast between runs ==")
    import types
    import loop_lumber
    calls = []
    landed = {"first": False}

    def recall_out(st, a, worst, swung, pk=True, why=None, what=None, attempts=None, gate=None):
        calls.append(("cast", attempts))
        if landed["first"]:
            raise loop_lumber.Unsafe("escaped by recall")
        return "recall failed after 1 cast(s): disturbed"

    def run_and_recall(st, a, worst, swung, why, players=False):
        calls.append(("run_and_recall", players, sorted(fake.player_foes)))
        raise loop_lumber.Unsafe("escaped by recall")

    def threat_stop(st, a, worst, swung, exc, why, what=None):
        calls.append(("stop", why))
        raise exc(why)
    fake = loop_fake(
        afield=True, recall_book=1, trip_n=1, k={"spot": {"id": "sim"}}, stats={}, player_foes=set(),
        memory=SimpleNamespace(job_event=lambda *a, **kw: None), _where=lambda st: {},
        link=SimpleNamespace(state=lambda: {}), watch=SimpleNamespace(update=lambda st, **kw: SimpleNamespace(dead=False)),
        recall_out=recall_out, run_and_recall=run_and_recall, threat_stop=threat_stop, drop_cursor=lambda: None,
        threat_name=loop_lumber.LumberLoop.threat_name)
    fake.thief_out = types.MethodType(loop_lumber.LumberLoop.thief_out, fake)
    thief = threats.Threat(serial=0x6A2E, name="gorilkaenjoyer", body=400, notoriety=1, kind="blue", player=True)
    for first, want in ((False, [("cast", 1), ("run_and_recall", True, [0x6A2E])]), (True, [("cast", 1)])):
        calls.clear()
        landed["first"] = first
        try:
            fake.thief_out({}, SimpleNamespace(dead=False), thief, "closed_again", "closed to 2 tiles again")
        except loop_lumber.Unsafe:
            pass
        check(f"suspect in view, first cast {'lands' if first else 'disturbed'}: {want}", calls == want, str(calls))
    calls.clear()
    landed["first"] = False
    try:
        fake.thief_out({}, SimpleNamespace(dead=False), None, "pouch_pop", "our pouch went off")
    except loop_lumber.Unsafe:
        pass
    check("nobody in view (a pouch went off): escape.escape's own recasting, no run, then the stop",
          [c[0] for c in calls] == ["cast", "stop"] and calls[0] == ("cast", None), str(calls))


def unit_hatchet():
    """loop_lumber hatchet(): the best tool bonus by material (hue; the shelf hands out GM coloured ones, user
    2026-10-05), worn first among equals, then the shallowest in the pack; never the bank box."""
    print("\n== hatchet(): the best material, worn first among equals, else the shallowest in the backpack's bags ==")
    import loop_lumber
    import lumber_opt
    from agent_link import Abort
    inner, bankbox = 0x44ADC0DF, 0x40000B0B                 # a bank box worn by us (layer 0x1D): outside the pack
    base = {BACKPACK: {"graphic": 0x0E75, "layer": 0x15, "container": SELF},
            BAG: {"graphic": 0x0E76, "container": BACKPACK},
            inner: {"graphic": 0x0E76, "container": BAG},
            bankbox: {"graphic": 0x0E7C, "layer": 0x1D, "container": SELF}}
    hatchets = {"worn": (0x4001, SELF), "bag": (0x4002, BAG), "inner": (0x4003, inner), "bank": (0x4004, bankbox)}
    loop = loop_lumber.LumberLoop.__new__(loop_lumber.LumberLoop)
    loop.hatchets = lumber_opt.load_hatchets()
    bronze, copper, valorite = 2418, 2413, 2219              # hatchets.json hues (bronze seen live 2026-10-05)

    def pick(*which, hue=None):
        hue = hue or {}
        items = {**base, **{hatchets[w][0]: {"graphic": 0x0F43, "container": hatchets[w][1], "hue": hue.get(w, 0)}
                            for w in which}}
        st = {"movement": {"self_serial": SELF},
              "world": {"items": {f"0x{s:08X}": dict(it, container=f"0x{it['container']:08X}")
                                  for s, it in items.items()}}}
        try:
            return loop.hatchet(st)
        except Abort:
            return None
    check("same material: worn beats any in the pack", pick("inner", "bag", "worn", "bank") == hatchets["worn"][0])
    check("the shallowest bag wins", pick("inner", "bag", "bank") == hatchets["bag"][0])
    check("found at any depth", pick("inner", "bank") == hatchets["inner"][0])
    check("one in the bank box doesn't count", pick("bank") is None)
    check("a bronze one in a bag beats a worn iron one; copper deeper loses to bronze shallower",
          pick("worn", "bag", hue={"bag": bronze}) == hatchets["bag"][0]
          and pick("bag", "inner", hue={"bag": bronze, "inner": copper}) == hatchets["bag"][0])
    check("a valorite one in the bank box still doesn't count",
          pick("worn", "bank", hue={"bank": valorite}) == hatchets["worn"][0])


def unit_recall_reagents():
    """A recall cast by the spell on the book spends Recall's reagents like one from the gump: the ledger must not
    call them theft (live 2026-10-05, run lumber-20261005-124519-d565: theft_suspected for 1 black pearl, blood
    moss and mandrake root right after the escape's spell_on_book recall)."""
    print("\n== expect_casts: reagents spent by spell and spell_on_book recalls aren't theft ==")
    import combat
    import ledger as ledger_mod
    import loop_lumber
    regs = combat.SPELL_REAGENTS[loop_lumber.escape_mod.RECALL]

    def state(n):
        items = {f"0x{BACKPACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{SELF:08X}"},
                 **{f"0x4000{i:04X}": {"graphic": g, "amount": n, "container": f"0x{BACKPACK:08X}"}
                    for i, g in enumerate(regs)}}
        return {"movement": {"self_serial": SELF}, "world": {"items": items, "self": {"serial": f"0x{SELF:08X}"}}}
    for method in ("spell", "spell_on_book"):
        loop = loop_lumber.LumberLoop.__new__(loop_lumber.LumberLoop)
        loop.ledger = ledger_mod.Ledger()
        loop.ledger.observe(state(10))
        loop.expect_casts({"tries": [{"method": "charge", "failure": "disturbed"},
                                     {"method": method, "failure": None}]})
        d = loop.ledger.observe(state(9))
        check(f"one {method} recall: one of each reagent spent, no theft", not d.theft_suspected,
              str(d.unexplained_losses))


# unit_capture_*: packets captured live in session 20261003_213125 (Hackworth 0x0020F127; offsets in s):
#   CAP_WITCHER      witcher_280 (Nusero Island SW) from 22:17:28.0: the recall's arrival, a starling, a
#                    cougar, an eagle, a gazer larva and a raven in view; at +4.136 the larva's spell on
#                    Magic Reflection ("Magic reflect removed.", 0xC0 0x37B9 on us, its bolt reflected onto
#                    it); at +7.869 its next spell (0x374A, "Spell siphon active."), "-14" at +8.391
#   CAP_TRIP1_START  before trip 1 at Horseshoe Bay (from 21:43:43): Hackworth's 0x78 (hatchet 0x5957DE03 in
#                    hand), the Magic Reflection cast moving it to the pack (0x1D + 0x25), the Magic
#                    Reflection and Tracking Hunting buffs
#   CAP_TRIP1_CHOP   the first chop's double-click (21:44:39): 0x1D + 0x2E, in hand again
#   CAP_HB_PLAYERS   'a stinky mongbat' / 'a wet mongbat' at the HB bank (21:43:00)
from types import SimpleNamespace  # noqa: E402
import lumber_opt  # noqa: E402
import threats  # noqa: E402
from loop_lumber import LumberLoop, PLAYER_RECALL_GAP, hit_verdict, in_hand, row_hatchet  # noqa: E402
from uo import cliloc as cliloc_mod  # noqa: E402  (the simulator's cliloc() builds packets)
from world.runtime import WorldRuntime  # noqa: E402


def loop_fake(**kw):
    """A SimpleNamespace standing in for a LumberLoop in the unit tests, with the class's job hooks (JOB,
    CARRIED, STASH, ...: loop_mining.MineLoop overrides them) that its methods read from self."""
    hooks = ("JOB", "SKILL", "YIELD", "STASH", "POUCHED", "CARRIED", "HOME_DONE", "gate_held_s")
    fake = SimpleNamespace(**{k: getattr(LumberLoop, k) for k in hooks})
    for name in ("clock", "held_s", "gate_waited", "moved_in_pause", "away"):
        setattr(fake, name, getattr(LumberLoop, name).__get__(fake))
    fake.__dict__.update(kw)
    return fake


def unit_moved_in_pause():
    """User 2026-12-26: a lumber run waits out a pause and carries on. The first chop after it answers for wherever the
    user left us: it marks no tree at the old stand, and far from the grove the harvest ends (home) with no tree
    recorded unreachable."""
    print("\n== moved by hand during a pause: no tree marked, the harvest ends when we're far from the grove ==")
    import loop_lumber
    here, marks, events = [10, 10, 0], [], []

    def fake_loop(**kw):
        fake = loop_fake(**{**dict(
            doing=lambda *a: None, tree_z_ok=lambda t: None, tree_rethink=lambda *a: None,
            walk_to_work=lambda *a, **k: None, link=SimpleNamespace(pos=lambda st: tuple(here), state=lambda: {}, last={}),
            timing={"walk_out_s": 1.0, "tree_walk_s": 0.0, "chop_s": 0.0}, trip_n=1, k={"spot": {"id": "s"}},
            harvesting=False, ending=None, break_due=False, finish_requested=False, no_route=set(),
            args=SimpleNamespace(max_attempts_per_stand=60, logs_per_trip=500), track_ensure=lambda *a: None,
            unstick=lambda stand: False, stats={}, stash_now=lambda: None, facet=0, state=lambda: {},
            aspect_ensure=lambda w: None, ward_ensure=lambda w: None, guard_route_ready=lambda: None,
            go_out=lambda: None, out_of_reach=lambda x, y: True, next_stand=lambda ts: ts.pop(0) if ts else None,
            add_local_trees=lambda ts: False, tree_route_max=lambda pos, t: 30, forget_baselines=lambda: None,
            memory=SimpleNamespace(harvest_record=lambda f, x, y, z, g, out, n=0: marks.append(((x, y), out)),
                                   job_event=lambda job, kind, rec, **k: events.append(rec))), **kw})
        for name in ("harvest_trip", "work_stand", "chopped", "zone_stalled"):
            setattr(fake, name, getattr(LumberLoop, name).__get__(fake))
        return fake

    def trees():
        return [{"x": 11, "y": 10, "z": 0, "graphic": "0x0CE0"}, {"x": 12, "y": 12, "z": 0, "graphic": "0x0CE0"}]

    def moved_chop():
        here[:] = [3575, 3251, 6]
        fake.gate_waited(600.0)
        return ("nothing_near", 0)
    fake = fake_loop(attempt=moved_chop, candidate_trees=lambda st: trees())
    fake.harvest_trip()
    check("moved home in the pause: no tree marked, the stand ends 'moved', the harvest ends as away, not dry",
          marks == [] and [e["end"] for e in events] == ["moved"] and "tiles from the spot" in fake.stats.get("away", "")
          and not fake.stats.get("dry"), f"{marks} {events} {fake.stats}")

    here[:] = [10, 10, 0]

    def lost_walk(*a, **k):
        here[:] = [3575, 3251, 6]
        fake.gate_waited(600.0)
        raise loop_lumber.Abort("to tree 11,10: no route")
    fake = fake_loop(walk_to_work=lost_walk, candidate_trees=lambda st: trees())
    fake.harvest_trip()
    check("moved home in a pause on the way to a tree: 'no route' isn't recorded against the tree, the harvest ends",
          marks == [] and "tiles from the spot" in fake.stats.get("away", ""), f"{marks} {fake.stats}")

    here[:] = [10, 10, 0]
    events.clear()

    def paused_chop():
        if not fake.gate_held_s:
            fake.gate_waited(600.0)
        return ("nothing_near", 0)
    fake = fake_loop(attempt=paused_chop, candidate_trees=lambda st: trees())
    fake.harvest_trip()
    check("a pause without moving: the reply counts, the trees within reach are marked, the area is dry",
          sorted(marks) == [((11, 10), "nothing_near"), ((12, 12), "nothing_near")] and fake.stats.get("dry"),
          f"{marks} {fake.stats}")


CAP_ME = 0x0020F127
CAP_LARVA, CAP_COUGAR, CAP_RAVEN = 0x0042E6DB, 0x0007031B, 0x00904470
CAP_HATCHET = 0x5957DE03
CAP_STINKY, CAP_WET = 0x003D56E5, 0x003DB217
CAP_TREE_TILE = (335, 2050)        # trip 2's log: "to tree 334,2051: arrived at (335, 2050)"
CAP_HB_BANK = (2008, 2222)         # Sun the banker's bank, where trip 1 started
CAP_RECALL_S, CAP_MARGIN_S = 2.0, 1.0  # loop_lumber RECALL_S, THREAT_MARGIN_S
CAP_RECALL_AT = 0.6                # loop_lumber --creature-recall-at default
CAP_REHIT_S = 10.0                 # loop_lumber --creature-rehit-s default
CAP_WITCHER = [
    (-2760.918, "1b0020f1270000000000000190000000c30000068d000000018600ffffffff000000000a00080000000000"),
    (-28.661, "11005b0020f1274861636b776f727468000000000000000000000000000000000000000000006400640005000064002600570026002600570057000000000000000f023a0100000005000000000000000000000002000800000000"),
    (0.655, "770020f1270000014e000007fa0000000581"),
    (0.657, "20001b08c6000000060308400000000160000007eb0000030000000c"),
    (0.657, "78000b001b08c600000000"),
    (0.657, "200007031b000000d603096e0000000146000007f600000400000005"),
    (0.657, "78000b0007031b00000000"),
    (0.657, "20006bcfd200000005030000000000014f000007f100000600000005"),
    (0.657, "78000b006bcfd200000000"),
    (0.657, "200042e6db0000030a0300000000000145000007fa00000200000005"),
    (0.657, "78000b0042e6db00000000"),
    (0.657, "2000904470000000060309010000000155000008010000020000000c"),
    (0.657, "78000b0090447000000000"),
    (0.658, "200020f127000001900183ea200000014e000007fa00008100000005"),
    (0.726, "1c0037001b08c600060603b200036120737461726c696e6700000000000000000000000000000000000000006120737461726c696e6700"),
    (0.726, "11002b001b08c66120737461726c696e670000000000000000000000000000000000000000006400640000"),
    (0.726, "1c00350007031b00d60603b200036120636f75676172000000000000000000000000000000000000000000006120636f7567617200"),
    (0.726, "11002b0007031b6120636f7567617200000000000000000000000000000000000000000000006400640000"),
    (0.726, "1c0035006bcfd200050603b20003616e206561676c6500000000000000000000000000000000000000000000616e206561676c6500"),
    (0.727, "11002b006bcfd2616e206561676c6500000000000000000000000000000000000000000000006400640000"),
    (0.727, "1c003a0042e6db030a0603b20003612067617a6572206c617276610000000000000000000000000000000000612067617a6572206c6172766100"),
    (0.727, "11002b0042e6db612067617a6572206c617276610000000000000000000000000000000000006400640000"),
    (0.727, "1c00340090447000060603b200036120726176656e00000000000000000000000000000000000000000000006120726176656e00"),
    (0.727, "11002b009044706120726176656e0000000000000000000000000000000000000000000000006400640000"),
    (1.722, "770007031b00000146000007f70000000504"),
    (1.925, "770090447000000156000008010000000a02"),
    (2.039, "770007031b00000146000007f80000000504"),
    (2.039, "77006bcfd20000014f000007f00000000500"),
    (2.392, "200042e6db0000030a0400004000000145000007fa00000300000005"),
    (2.392, "770042e6db00000145000007fa0000000503"),
    (2.392, "200020f127000001900183ea200000014f000007fe0000830000000a"),
    (3.389, "1d006bcfd2"),
    (4.136, "ae005effffffffffff0003b20003454e550053797374656d000000000000000000000000000000000000000000000000004d00610067006900630020007200650066006c006500630074002000720065006d006f007600650064002e0000"),
    (4.136, "c0030020f1270020f127000037b90000014f000008020000000c0000014f000008020000000c0a05000001000000000000000000"),
    (4.136, "c0010042e6db0042e6db0000000000000145000007fa0000000500000145000007fa000000050000000000000000000000000000"),
    (4.385, "770007031b00000146000007f90000000504"),
    (4.389, "a10042e6db00640063"),
    (4.755, "770007031b00000146000007fa0000000504"),
    (4.788, "1d5957de03"),
    (4.79, "11005b0020f1274861636b776f7274680000000000000000000000000000000000000000000064006400050000640026005700260026004e0057000000000000000c023a0100000005000000000000000000000011002000000000"),
    (4.79, "2e5957de0300000f4400000020020020f1270000"),
    (7.041, "770090447000000157000008010000000a02"),
    (7.097, "770007031b00000147000007fb0000000503"),
    (7.097, "770007031b00000147000007fb0000000503"),
    (7.869, "c0030042e6db0042e6db0000374a00000145000007fa0000000500000145000007fa000000050a0f000001000000000000000000"),
    (7.869, "c0030020f1270020f1270000374a0000014f000008020000000c0000014f000008020000000c0a0f000001000000000000000000"),
    (7.869, "ae005c0020f12701900003b20003454e55004861636b776f727468000000000000000000000000000000000000000000002a005300700065006c006c00200053006900700068006f006e0020004100630074006900760065002a0000"),
    (7.869, "ae005affffffffffff0003b20003454e550053797374656d000000000000000000000000000000000000000000000000005300700065006c006c00200073006900700068006f006e0020006100630074006900760065002e0000"),
    (8.391, "ae00380020f12701900003b20003454e55004861636b776f727468000000000000000000000000000000000000000000002d003100340000"),
    (8.393, "a10020f12700640056"),
]
CAP_TRIP1_START = [
    (-735.918, "1b0020f1270000000000000190000000c30000068d000000018600ffffffff000000000a00080000000000"),
    (-140.098, "7800650020f1274b6aa30500000e75150000000002004b6aa30600001517050002000000204b6aa3070000152e180002000000204b6aa3080000170f030000000000205957de0300000f44020000000000207f7c37630000203c0b04550000000000000000"),
    (-25.496, "1d5957de03"),
    (-25.486, "255957de0300000f44020001005b005a004b6aa305000000000020"),
    (-23.981, "ff0039000000080020f127008a755900000000000000010000000000000000000000000000000cb83507d700000fefc0000000000000000000"),
    (6.17, "ff0039000000080020f12700ad11ac00020000000000010000000000000000000000000000000cb8357d9e000010eff4000000000000000000"),
]
CAP_TRIP1_CHOP = [
    (56.11, "1d5957de03"),
    (56.115, "2e5957de0300000f4400000020020020f1270000"),
]
CAP_HB_PLAYERS = [
    (-42.677, "20003d56e5000001900183ea20000007cd000008ad00008200000012"),
    (-42.677, "780074003d56e556e205b600000e7515000000000200549e001100003e9f1907360000000056e205b7000015170500020000002056e205b8000015391800020000002056e205b90000170f030000000000206758e79100000a222a0000000000207f0aa06b0000203b0b044e0000000000000000"),
    (-42.602, "1c003d003d56e50190060059000361207374696e6b79206d6f6e67626174000000000000000000000000000061207374696e6b79206d6f6e6762617400"),
    (-42.463, "20003db217000001900183ea20000007ce000008ab00008200000012"),
    (-42.463, "780056003db217570b20b000000e751500000000020056814e1400003ea01907120000000056d4167f000013ce07000000000020570b20b200001539180002000000207f0933a30000203b0b044e0000000000000000"),
    (-42.358, "1c003a003db217019006005900036120776574206d6f6e6762617400000000000000000000000000000000006120776574206d6f6e6762617400"),
]



def _eq(name, got, want):
    check(name, got == want, "" if got == want else f"(got {got!r}, want {want!r})")


class CaptureFeed:
    """A WorldRuntime fed captured S2C packets on their own clock, keeping each
    event's time like the proxy's event envelopes."""

    def __init__(self):
        self.now = None
        self.rt = WorldRuntime(clock=lambda: self.now)
        self.events = []        # [(t, event)]

    def feed(self, rows, until=None):
        for t, hexpkt in rows:
            if until is not None and t > until:
                continue
            self.now = t
            n = len(self.rt.events)
            self.rt.feed_packet("s2c", bytes.fromhex(hexpkt))
            self.events += [(t, ev) for ev in self.rt.events[n:]]
        return self

    def state(self, pos, since=None):
        """A state-port response: movement truth (pos), the world snapshot, and the
        events from `since` on."""
        evs = [(t, ev) for t, ev in self.events if since is None or t >= since]
        return {"movement": {"pos": [*pos, 0, 0], "self_serial": CAP_ME},
                "world": self.rt.state.snapshot(),
                "events": [{"seq": i, "t": t, "origin": "world", "data": ev} for i, (t, ev) in enumerate(evs)]}


def _threat(a, serial):
    return next(t for t in a.threats if t.serial == serial)


def _verdict(a, attackers, since_run_s=None):
    return hit_verdict(hits=a.damage["hits"], hits_max=a.damage["hits_max"], recall_at=CAP_RECALL_AT,
                       attackers=attackers,
                       players=[], escapes=0, since_run_s=since_run_s, rehit_s=CAP_REHIT_S)


def unit_capture_spell_witcher():
    print("\n== witcher_280: the larva's spell on Magic Reflection is an attack (gap: 7.75 s to react) ==")
    w = threats.Watch()
    f = CaptureFeed().feed(CAP_WITCHER, until=4.0)
    a = w.update(f.state(CAP_TREE_TILE), recall_s=CAP_RECALL_S, margin_s=CAP_MARGIN_S, now=4.0)
    larva = _threat(a, CAP_LARVA)
    _eq("before the spell: the war-mode larva 10 tiles off is only watched (ETA 3.6 s > 3.0 s)",
       (larva.distance, larva.aggression, larva.action, a.under_attack), (10, "war mode", "watch", False))
    f.feed(CAP_WITCHER, until=4.2)
    spells = [(t, threats.spell_on_us(ev, CAP_ME)) for t, ev in f.events if t > 4.0]
    _eq("4.136: the System line and the 0x37B9 effect on us are spells on us; the reflected bolt on the "
       "larva is not", [s for t, s in spells if s[0]], [(True, None), (True, None)])
    st = f.state(CAP_TREE_TILE, since=4.0)
    a = w.update(st, recall_s=CAP_RECALL_S, margin_s=CAP_MARGIN_S, now=4.2)
    _eq("4.2: under attack with no hits lost (Magic Reflection took it), 2 spell events",
       (a.under_attack, a.damage["lost"], a.damage["spells"]), (True, 0, 2))
    attackers, ranged = threats.hit_attackers(a, w.params)
    _eq("who cast it: the larva alone, from afar (the cougar at 9, aggression unknown, isn't blamed)",
       ([t.serial for t in attackers], ranged), ([CAP_LARVA], True))
    _eq("one attacker at 100/100: run (walk out of its reach) at 4.14 s, not the recall at the -14 (8.39 s)",
        _verdict(a, attackers), None)


def unit_capture_juncture_222():
    print("\n== juncture 222: '2 creatures attacking' while attackers was [] ==")
    w = threats.Watch()
    f = CaptureFeed().feed(CAP_WITCHER, until=4.2)
    w.update(f.state(CAP_TREE_TILE), recall_s=CAP_RECALL_S, margin_s=CAP_MARGIN_S, now=4.2)
    w.acknowledge(now=4.2)                      # the first spell is dealt with: the walk-away
    f.feed([r for r in CAP_WITCHER if r[0] > 4.2], until=8.4)
    a = w.update(f.state(CAP_TREE_TILE, since=4.2), recall_s=CAP_RECALL_S, margin_s=CAP_MARGIN_S, now=8.4)
    _eq("8.4: -14 and the second spell", (a.damage["lost"], a.damage["spells"]), (14, 2))
    _eq("the cougar 8 tiles off is 'passive creature (default)', the raven a passive body",
       (_threat(a, CAP_COUGAR).distance, _threat(a, CAP_COUGAR).reason, _threat(a, CAP_RAVEN).reason),
       (8, "passive creature (default)", "passive creature (passive body)"))
    attackers, ranged = threats.hit_attackers(a, w.params)
    _eq("the hit's attackers: the larva only (before: larva + cougar, '2 creatures attacking')",
       [t.serial for t in attackers], [CAP_LARVA])
    _eq("so the verdict is the re-hit soon after the walk-away (4.2 s), still a recall home",
       _verdict(a, attackers, since_run_s=4.2), "still taking damage 4.2 s after the walk-away")
    loop = SimpleNamespace(hit_by=[t.serial for t in attackers])
    _eq("the juncture's `attackers` lists who creature_hit blamed (no 0x2F swings on Outlands)",
       LumberLoop.attacker_list(loop, {}), ["0x0042E6DB"])
    _eq("swingers and blamed ones together, once each",
       LumberLoop.attacker_list(SimpleNamespace(hit_by=[CAP_LARVA]), {CAP_LARVA: 1.0, 0x500: 2.0}),
       ["0x0042E6DB", "0x00000500"])


def unit_capture_hatchet():
    print("\n== trip 1: hatchet 'worn: False' while chopping worked ==")
    f = CaptureFeed().feed(CAP_TRIP1_START)
    world = f.state(CAP_HB_BANK)["world"]
    ch = lumber_opt.character(world, CAP_ME, lumber_opt.load_hatchets())
    start = next(hh for hh in ch["hatchets"] if hh["serial"] == f"0x{CAP_HATCHET:08X}")
    _eq("at the trip start the Magic Reflection cast had put it in the pack (0x1D + 0x25)",
       (start["worn"], in_hand(world, CAP_HATCHET, CAP_ME)), (False, False))
    f.feed(CAP_TRIP1_CHOP)
    world = f.state(CAP_HB_BANK)["world"]
    _eq("the first chop's double-click: the server equips it (0x1D + 0x2E layer 2 on us)",
       in_hand(world, CAP_HATCHET, CAP_ME), True)
    row = row_hatchet(start, True)
    _eq("the trip row records it in hand while chopping, the start reading kept",
       (row["worn"], row["worn_at_start"], row["serial"]), (True, False, f"0x{CAP_HATCHET:08X}"))
    _eq("a trip that never chopped keeps the start reading", row_hatchet(start, None), start)
    _eq("no hatchet: nothing to record", row_hatchet(None, True), None)


def unit_hatchet_from_pack():
    """Live 2026-11-20 (session 20261120_174441, all 12 hatchet uses after a cast): the double-click of a packed
    hatchet only equips it (0x1D + 0x2E, no cursor). use_hatchet waited 4 s and returned None (a chop counted as
    'captcha', convert logged 'the hatchet brought no cursor; trying again'); now it double-clicks once more as soon as
    the hatchet is in hand and returns that cursor."""
    print("\n== use_hatchet: a packed hatchet's double-click equips it, the second brings the cursor ==")
    import types
    import loop_lumber
    key, pack = f"0x{HATCHET:08X}", f"0x{BACKPACK:08X}"

    def fake_for(where, answers=True):
        st = dan_state()
        st["world"]["items"][key] = {"graphic": 0x0F44, "container": where}
        st["world"]["containers"] = [BACKPACK]

        def server(pkt, link):
            it = link.last["world"]["items"][key]
            if pkt != actions.dclick(HATCHET) or not answers:
                return []
            if it["container"] == pack:                      # live: equipped, no cursor
                it["container"], it["layer"] = f"0x{SELF:08X}", 0x02
                return []
            return [{"ev": "target", "cursor_id": 0x77, "target_type": 0, "cursor_type": 0}]
        fake = cast_fake(st, server, want_hatchet=None, hatchet_worn=None, _tool_sent=None)
        fake.human.hesitate = lambda: False
        fake.hatchet = lambda _st, _want: HATCHET
        fake.state = lambda: fake.link.last
        fake.real_captcha = lambda _mark: None
        fake.look = lambda _st=None: None
        fake.link.open_containers = lambda _c, _h: None
        for m in ("use_hatchet", "_dclick_hatchet", "wait_for"):
            setattr(fake, m, types.MethodType(getattr(loop_lumber.LumberLoop, m), fake))
        return fake
    fake = fake_for(pack)
    cur = fake.use_hatchet("chop_use", hesitate=False)
    check("packed: two double-clicks, the second's cursor returned, the hatchet noted in hand",
          cur is not None and cur["cursor_id"] == 0x77 and fake.link.sent == [actions.dclick(HATCHET)] * 2
          and fake.hatchet_worn is True and fake.timeline.count(("wait", "chop_use")) == 2,
          f"{cur} {fake.link.sent} {fake.timeline}")
    fake = fake_for(f"0x{SELF:08X}")
    cur = fake.use_hatchet("chop_use", hesitate=False)
    check("in hand: one double-click, its cursor", cur is not None and fake.link.sent == [actions.dclick(HATCHET)],
          str(fake.link.sent))
    fake = fake_for(pack, answers=False)
    check("packed and the server silent: None after one double-click (no blind second one)",
          fake.use_hatchet("chop_use", hesitate=False) is None and fake.link.sent == [actions.dclick(HATCHET)],
          str(fake.link.sent))


def unit_capture_buffs():
    print("\n== trip row buffs: names, not cliloc ids ==")
    world = CaptureFeed().feed(CAP_TRIP1_START).state(CAP_HB_BANK)["world"]
    ch = lumber_opt.character(world, CAP_ME, lumber_opt.load_hatchets())
    if not os.path.exists(cliloc_mod.CLILOC_PATH):
        _eq("no Cliloc.enu here: the numbers", ch["buffs"], ["1044416", "1110004"])
        return
    _eq("Magic Reflection and Tracking Hunting (empty titles, clilocs 1044416 / 1110004)",
       ch["buffs"], ["Magic Reflection", "Tracking Hunting"])
    _eq("a titled buff keeps its title", lumber_opt.buff_name(277, {"title": "Stationary Penalty"}),
       "Stationary Penalty")


def unit_capture_named_players():
    print("\n== 'a stinky mongbat' / 'a wet mongbat' at the HB bank are players, not pets ==")
    f = CaptureFeed().feed(CAP_TRIP1_START).feed(CAP_HB_PLAYERS)
    st = f.state(CAP_HB_BANK)
    a = threats.assess(st, recall_s=CAP_RECALL_S, margin_s=CAP_MARGIN_S, now=0.0)
    got = [(_threat(a, s).name, _threat(a, s).kind, _threat(a, s).player) for s in (CAP_STINKY, CAP_WET)]
    _eq("human body 0x190, player flag 0x20, notoriety 1: blue players", got,
       [("a stinky mongbat", "blue", True), ("a wet mongbat", "blue", True)])
    items = st["world"]["items"].values()
    worn = {s: {it.get("layer") for it in items if it.get("container") == f"0x{s:08X}"} for s in (CAP_STINKY, CAP_WET)}
    check("each wears a backpack (0x15) and rides a mount (0x19), no pet line: a player's character",
          all({0x15, 0x19} <= v for v in worn.values())
          and not any(st["world"]["mobiles"][f"0x{s:08X}"].get("pet") for s in (CAP_STINKY, CAP_WET)), worn)


SH_TAG = "20261001_214649"   # Hackworth, human-driven; Smart Harvest self-targets at 23:20 and 23:47 (docs/NOTES.md)


def unit_capture_smart_harvest():
    """The runner's cursor answer (loop_lumber.self_target, from the state port's state and the
    cursor event) against the stock client's self-targets in the capture, replayed through the
    proxy's own SessionTap; and outcome() on what the server said after each."""
    print("\n== Smart Harvest: our self-target is the stock client's packet; 'nothing nearby' maps to move on ==")
    import loop_lumber
    know = json.load(open(f"{ROOT}/harness/data/loops/lumber.json", encoding="utf-8"))
    drv = viz_feed.ReplayDriver(SH_TAG, f"{ROOT}/logs")
    evs, seen, cursor = [], [], 0
    while drv.position < len(drv.items):
        t, kind, a, b = drv.items[drv.position]
        if kind == "c2s" and a == "client" and b[0] == 0x6C and b[1] == 0:
            st = drv.tap.state(1 << 62)
            if int.from_bytes(b[7:11], "big") == st["movement"]["self_serial"]:
                cur = next(e for e in reversed(evs) if e.get("ev") == "target")
                seen.append((t - drv.t0, b, loop_lumber.self_target(st, cur), len(evs), st))
        drv._advance(None, 1)
        tap = drv.tap
        evs += [env["data"] for env in tap.events[max(cursor - tap.events_base, 0):]]
        cursor = tap.events_base + len(tap.events)
    _eq("the client's self-targets: 23:20 at (1918,2612) and 23:47 at (1905,2616)",
        [(f"{int(o // 60)}:{int(o % 60):02d}", parse_packet("c2s", c)["x"], parse_packet("c2s", c)["y"])
         for o, c, *_ in seen], [("23:20", 1918, 2612), ("23:47", 1905, 2616)])
    for o, client, ours, _, st in seen:
        f = parse_packet("c2s", ours)
        check(f"{int(o // 60)}:{int(o % 60):02d}: ours == the client's, byte for byte "
              f"(type 0, serial 0x{f['serial']:08X}, x/y {f['x']},{f['y']}, z {f['z']}, graphic 0x{f['graphic']:04X})",
              ours == client and f["target_type"] == 0 and f["serial"] == 0x0020F127 and f["graphic"] == 0x0190,
              f"\n    client {client.hex()}\n    ours   {ours.hex()}")
    _eq("z comes from movement truth (0 there), not the world model's self z (10)",
        [(st["movement"]["pos"][2], st["world"]["self"]["z"]) for *_, st in seen], [(0, 10), (0, 10)])
    loop = SimpleNamespace(k=know, since=lambda m: evs[m:m + 3000])
    _eq("outcome(): 23:20 (captcha, solved, then 'nothing nearby') -> nothing_near; 23:47 -> fail (500495)",
        [LumberLoop.outcome(loop, mark) for *_, mark, _ in seen], [("nothing_near", 0), ("fail", 0)])
    said = [e for e in evs[seen[0][3]:] if e.get("ev") == "speech_heard" and e.get("text") in NOTHING_NEAR][:2]
    _eq("after 23:20 both 'nothing nearby' lines, as lumber.json has them: the system line, then ours overhead",
        [(e["text"], e["serial"]) for e in said], [(NOTHING_NEAR[0], 0xFFFFFFFF), (NOTHING_NEAR[1], 0x0020F127)])
    _eq("lumber.json's texts are the simulator's", tuple(know["harvest"]["nothing_near_texts"]), NOTHING_NEAR)
    _eq("facing_to quantizes like RunUO GetDirection (23:47: the one tree, SE of us)",
        [loop_lumber.facing_to((1905, 2616), b) for b in ((1906, 2617), (1905, 2610), (1908, 2617), (1906, 2619))],
        [3, 0, 2, 4])


def stand_events(store):
    """The runner's `stand` job events (one per stand: the Smart Harvest reach measurement)."""
    return [e["data"] for e in store.job_events("lumber") if e["kind"] == "stand"]


def state_req(port, req):
    import socket
    with socket.create_connection(("127.0.0.1", port), timeout=5) as s:
        s.sendall((json.dumps(req) + "\n").encode())
        return json.loads(s.makefile("rb").readline())


def dedupe(seq):
    return [k for i, k in enumerate(seq) if i == 0 or seq[i - 1] != k]


def is_subsequence(want, seq):
    it = iter(seq)
    return all(any(k == w for k in it) for w in want)


LAUNCH_GAP_S = 0.25    # between the first wave's launches: 30 proxies + runners starting at once saturate
                       # all cores for seconds, which starves timing checks of tests running alongside


def run_parallel(names, jobs):
    """Each async scenario in its own `python test_loop_lumber.py <name>` (they already have private
    ports and temp dirs), at most `jobs` at a time, the first wave LAUNCH_GAP_S apart; output printed
    per scenario in list order. Returns the names whose child failed."""
    import concurrent.futures

    def one(k, name):
        if k < jobs:
            time.sleep(k * LAUNCH_GAP_S)
        t = time.time()
        p = subprocess.run([PY, os.path.abspath(__file__), name], capture_output=True, text=True,
                           encoding="utf-8", errors="replace", cwd=ROOT)
        return name, p.returncode, p.stdout + p.stderr, time.time() - t

    failed = []
    with concurrent.futures.ThreadPoolExecutor(jobs) as pool:
        for name, code, out, secs in pool.map(one, range(len(names)), names):
            print(out.rstrip().removesuffix("ALL PASS").rstrip())
            print(f"-- {name}: {'ok' if code == 0 else f'FAILED (exit {code})'} in {secs:.0f} s")
            if code != 0:
                failed.append(name)
    return failed


async def run_async(fn):
    """Runs scenario `fn`, then, as asyncio.run's shutdown would, cancels what it left running (the simulated
    world's tasks) and reaps its proxies (killed as it ended) so their logs can be removed."""
    try:
        await fn()
    finally:
        tasks = [t for t in asyncio.all_tasks() if t is not asyncio.current_task()]
        for t in tasks:
            t.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
        for p in PROXIES:
            kill_proxy(p)
            await p.wait()
        PROXIES.clear()


if __name__ == "__main__":
    runs = [main, skirmish, leash, break_due, break_soon, no_harvest, stop_after_trip, library, library_chased,
            track_reds, track_known_pk, gazer_run, gazer_rehit, gazer_reflect, unseen_caster, pacer,
            wary, idle_mob, zone_on_way, red_aim, faction, precast, flee_aid, escape_heal, guard_run, pk_island,
            work_heal, work_spell, thief_keep_away,
            pouch_pop, faction_lone, known_pk, wards,
            no_pouch,
            resupply, resupply_book,
            convert_stacks,
            landing_escape, stockpile_store,
            ghost_horse, horse_follows, landing_rests_mount, hatchet_swap, hatchet_back, hatchet_chest, hatchet_none,
            hatchet_breaks,
            staff_in_view, staff_speaks, staff_afk_check,
            hop,
            unit_hatchet, unit_hit_verdict, unit_recall_reagents, unit_tree_rethink, unit_smart_range,
            unit_run_and_recall, unit_escape_heal, unit_dispel_field, unit_guard_route, unit_escape_direction,
            unit_escape_walkable, unit_escape_met, unit_escape_crowd,
            unit_hop_salvage, unit_hop_hatchets_out, unit_named_attacker, unit_no_harvest,
            unit_thief_out, unit_boxed_in,
            unit_death_cause, unit_local_trees_spin, unit_zone_stall, unit_tree_walk_circles,
            unit_zone_view_edge, unit_home_on_abort, unit_moved_in_pause,
            unit_capture_spell_witcher, unit_capture_juncture_222,
            unit_capture_hatchet, unit_capture_buffs, unit_capture_named_players, unit_capture_smart_harvest,
            unit_hatchet_from_pack]
    pick = set(sys.argv[1:])                 # optional: scenario names to run alone, e.g. `gazer_run wary`
    import cpu_budget
    cpu_budget.limit()                       # the scenarios (child processes) inherit it: off the game's chiplet
    chosen = [fn for fn in runs if not pick or fn.__name__ in pick]
    scenarios = [fn.__name__ for fn in chosen if asyncio.iscoroutinefunction(fn)]
    jobs = int(os.environ.get("LOOP_TEST_JOBS") or max(8, cpu_budget.workers()))
    if len(scenarios) > 1 and jobs > 1:      # each in its own process, several at once
        FAILURES.extend(f"scenario {n}" for n in run_parallel(scenarios, jobs))
        chosen = [fn for fn in chosen if not asyncio.iscoroutinefunction(fn)]
    for fn in chosen:
        if asyncio.iscoroutinefunction(fn):
            asyncio.run(run_async(fn))
        else:
            fn()
    if OWN_LOGDIR:                           # keep the logs of a failed run for inspection
        if FAILURES:
            print(f"\nlogs kept in {LOGDIR}")
        else:
            import shutil
            shutil.rmtree(LOGDIR, ignore_errors=True)
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILURES: {FAILURES}"))
    sys.exit(0 if not FAILURES else 1)
