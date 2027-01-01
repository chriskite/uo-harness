"""The simulated server: one dungeon level on the real Outlands map, its monsters, our character and
pets, and the mechanics the hunt runner meets there (docs/SIM.md).

It speaks to the client side only in packets: `c2s(pkt)` takes a client packet at the current game
time, `run_until(t)` advances the world, `drain()` returns the S2C packets to feed the client's
world model (sim.link.SimLink does both). Geometry is the server's truth: walking by
`pathfind.Walk.can_walk` on the install's map files (z from the map), line of sight by `los.Sight`
(validated 61/61 against the live server's answers, docs/NOTES.md).

Every number comes from the scenario (harness/data/sim/<name>.json), each with its evidence or an
[INFERENCE] mark there. What is modelled:

- **Monsters**: idle near their spawn; once one of us or our live pets is within their aggro range
  and in sight (re-checked every THINK_S), after a wake delay, go for the nearest of us they see (a
  pet on a tie); chase by a greedy step toward the
  target with an A* fallback; melee when adjacent (swing period, hit chance, damage) or ranged/spell
  when in range and sight; their numbers are those measured on a reference pet (scenario `defaults.pet_ref` or the
  entry's `ref`: each pet takes them through its own armor, resist and perks, sim/pets.taken_factor) or on Logan
  (`_taken_x`); threat decides whom they hit: damage taken from each attacker (x the
  pet's `threat_x`, a tank's draw) plus our aggressive acts (a bard skill at it, "All Kill" at it:
  user 2026-10-12, aggro then goes to the character) while no pet has hurt it yet; a leash home when
  the target is far or unseen; specials per type as measured live (docs/SIM.md "Monster mechanics
  audit"): bleeds (the bound soul's on everyone within a tile), the Charge (called, then the jump),
  the vampire countess' transfixed copies of our pets, the apparition's blink with its area hit, the
  banshee's dematerialize, the shade wolf's and nightstalker's Vanish, the corpsebride's wail, the
  vampires' feed, the daemon's bone burst, disease, poison, life drain; respawn after `respawn_s`, a
  respawned vampiric consort hidden at its spawn till it bites the nearest of us within 3 (`lurk`, _lurk).
- **Pets**: follow / guard / kill / stay by our pet commands ("All Guard Me": attack what attacks us
  or the pets; "All Kill": the target, then back to following; guarding stops at a recall);
  Logan's team (sim/pets.py: each pet's Guide stats at its level, its abilities, the Taming Bestiary's perks; run.py
  --team / --bestiary), melee or spells; bonded: a ghost at 0 hits (0xBF sub 0x19) that follows; the gravebug
  devours a corpse nearby to heal.
- **Bard skills**: use -> prompt + cursor (first "What instrument shall you play?" and a cursor for one
  when the instrument last played is gone from the pack, `World.played`); the target in range and sight, else cliloc 500446/500237;
  success by the scenario's rates; discord (damage dealt down, taken up), peace (no move, no attack;
  a Barding Break chance each second, then immunity), provoke (two monsters fight); the cooldowns
  and refusal texts the live server sends.
- **Veterinary supplies** (the wiki's heal formula with the Healer's Codex, sim/pets.py), **heal potions, the
  Stationary Penalty, corpses and loot, the rune tome
- **Other players** (scenario `others`, off unless `enabled`; docs/SIM.md "Other players"): blue
  players (human body, flags 0x20, a player's name), some with a pet or summon, who arrive on the
  level, run between spawn areas, fight the monsters near them at a measured damage rate and leave;
  monsters take them as targets by the same first-sight and threat rules as us. Their kills' corpses
  are blue (0xFF sub 0xDEAD notoriety 1) and an open of one is refused. They never die [INFERENCE].
- **Red players** (scenario `reds`, off unless `enabled`, `run.py --reds`; `World.add_red` places one; the model and
  its evidence: sim/reds.py, docs/SIM.md "Red players"): player killers who recall in by the first level's gold gates,
  run the teleporters down, find us by Tracking, fight by their kit (mage, melee, archer) under a player's rules
  (cast times, range and sight at targeting, Hamstring, Paralyze, the PvP flag on our rope and potions), disturb our
  recall, and follow us through teleporters but not moongates. Monsters take them as targets; the pets leave them be.
- **Winterlands** (the holiday event, scenario `event` of kind winterlands, read only when present; docs/SIM.md
  "Winterlands"): the train conductor by the Prevalia bank, his menu and instance gumps, the ticket a pick takes, the
  15-minute session (its lines over us, the ejection of us and the pets to the bank), the event score line after each
  of our kills (the instance's points per kind), the mysterious gifts near us and their outcomes.

Not modelled: chat or trades with players, the Society job, item durability, skill gains.
"""
from __future__ import annotations

import collections
import math
import random
import re
import types
from dataclasses import dataclass, field, replace

import combat
import aggro
import dungeon_day
import escape
import los
import nav
import pathfind
import pouch
import soul_jar
import tamer
import uomap
from agent_link import HELD_END_TEXT, HELD_SILENCED_TEXT, HELD_TEXT
from sim import packets as P
from sim import armor
from sim import pets as pet_rules
from sim.reds import Reds
from sim.scenario import bard_chance, bard_eff, bard_secs, player_armor, song_share

VIEW = 18                 # the client's view range (combat.VIEW_RANGE)
COMMAND_R = 14            # a pet takes a spoken command this far from us [INFERENCE: 71 'All Follow Me' with a pet 7+ off in
#                           25 captures to 2026-10-24: from 11-13 tiles 9 of 15 were beside us 3 s later, from 15-17 none
#                           of 7 (live 18:26:51-18:27:28 GraveRobber at 17 fought on through three while AlaFlambe at 6
#                           came); tamer.COMMAND_R]
LOOT_ITEMS = True         # the corpses carry the loot items of the scenario's `loot` table (World._loot) beside their
#                           gold; False (`--set sim.world.LOOT_ITEMS=False`): gold only, as every batch before 2026-12-16
PACK_WEIGHT = None        # (base, max) stones: the pack weighs base + 0.01 a gold coin carried since the last landing
#                           home (docs/NOTES.md "gold ~0.01 stone a coin"), sent in a 0x11 status; None: no weight (the
#                           runner's weight rules off). --set sim.world.PACK_WEIGHT=(100,450): Logan's Tidal Tomb level 2
#                           visits left on a full pack at 30-37k gold (live 2026-12-08, docs/SIM.md "Tidal Tomb")
RESUPPLY = None           # {loadout kind: amount}: at each landing home the pack's stacks of those kinds are set to the
#                           amount (live the drop-off's shelf Resupply, and XP farming's top-up: loop_hunt --carry-vet /
#                           --carry-heal); None: never refilled. --set "sim.world.RESUPPLY={'vet':400,'heal_potion':90}"
UNSEEN_FILL = True        # run.py: a scenario with `unseen_fill` keeps each spawn with a `fill` up that share of the time though
#                           no other player is shown (`others` off): the level's other hunters, out of our view. A switch
#                           for the batches (--set sim.world.UNSEEN_FILL=False: every spawn up at the start, as before)
POUCHES = 0               # live trapped pouches (pouch 0x0E79, hue 38) in Logan's pack at the start beside the loot bag
#                           (LOOT_BAG): not in his live loadout (docs/SIM.md "The Ossuary: red players"); a double-click
#                           sets one off, its 1 hit breaks a Paralyze (knowledge #1260, #9808). --set sim.world.POUCHES=3
TICK_S = 0.1              # world step
_NUMBER = re.compile(r"^[+-]\d+$")  # an overhead damage/heal number: the trace has it as hurt/heal, not as a `say`
THINK_S = 0.5             # a monster/pet re-decides its target this often (RunUO AI ~0.5-1 s) [INFERENCE]
LEASH = 24                # a monster chasing beyond this from home gives up [INFERENCE]
LOST_S = 8.0              # ...or after its target was out of sight this long [INFERENCE]
TANK_DRAW_R = 3           # a guarding Tank this much beyond a waking monster's range can still draw it (_think)
SWITCH_X = 1.1            # a monster changes target when another's threat passes its target's by this factor
RETARGET_P = 0.05         # a monster on a pet turns to the player nearer it, this chance a think (docs/SIM.md "Parity
#                           with the live runs": live Logan took 16 % of our side's damage, the simulator 8 %; of the
#                           attributed hits by type his share was 0.03-0.23 live against 0.00-0.05). With the spawn
#                           spread and wander, 144 runs each: 0 gave his damage 0.75x and deaths 1.2 an hour, 0.05
#                           0.84x and 1.1, 0.1 0.95x and 1.8, 0.15 0.99x and 2.0 (live 0.6, its interval to 1.3): the
#                           simulator's deaths rise faster with his damage than live [INFERENCE: the mechanism, the
#                           server's re-acquire of the nearest]
SHOT_AT_PLAYER_P = 0.2    # a monster shooting at a pet sends a shot at the player in its reach and sight instead: live
#                           his share of the casters' attributed hits was the purger's 0.23, the shadowguard's 0.18, the
#                           banshee's 0.17, the minion's 0.12 (41 visits), simulated 0.00-0.05. 288 runs each: 0 gave
#                           his damage 0.63x and potions 0.64x, 0.1 0.83x and 0.83x, 0.2 0.99x and 1.02x, deaths 0.9-1.1
#                           an hour throughout (live 0.6, its interval to 1.3) [INFERENCE: the mechanism]
# Shooters and casters (aggro.shy) from idle (docs/NOTES.md "Shooters' and casters' first target: the delay and the
# nearest (2026-10-29)", 602 live wakes): at the end of the wake delay (`defaults.wake_s`, `wake_tail`) the nearest of
# us in its sight within SHY_SIGHT, Euclidean; under NEAR_TIE apart Logan with TIE_LOGAN_P when he is the slightly
# nearer (live 71 / 35), TIE_PET_P when a pet is or they are equal (17 / 18, 4 / 4); no Tank draw (a pet a tile or more
# nearer took it 47 of 49). Once on one of us it turns to the nearest of us in its sight when that one is a tile or more
# nearer (or its target is out of its sight), a think's chance by who it leaves and takes: from Logan to a pet
# RETARGET_FROM_LOGAN_P, from a pet to another RETARGET_FROM_PET_P, from a pet to Logan RETARGET_TO_LOGAN_P. Live 159
# of 322 switched, 112 to the new nearest: Logan to a pet closing in 101 (of 175 first on Logan), a median 3.9 s after
# the first act; pet to pet 9, pet to Logan 2 (of 189 first on a pet). The other monsters keep the threat, the Tank draw
# and RETARGET_P below.
SHY_SIGHT = 14.0
NEAR_TIE = 1.0
TIE_LOGAN_P = 2 / 3
TIE_PET_P = 0.5
RETARGET_FROM_LOGAN_P = 0.4
RETARGET_FROM_PET_P = 0.08
RETARGET_TO_LOGAN_P = 0.01
WAKE_REC_S = 30.0         # a shy monster's wake record keeps its acts and switches this long (wake_scan's 30 s)
REGEN_S = 4.0             # hits regenerate 1 per this out of combat (player and pets) [INFERENCE]
# A guarding pet waits beside us for a monster coming at us: it takes one on us only once that one is within
# GUARD_ENGAGE_R of the one of us it goes for, or has that one within its spell's range (a caster, sight or not), or
# after it was hurt by us. Live 2026-11-27 (Petram level 3, 79 contacts after a war flip): the monster flipped 10
# tiles from Logan (median), walked 8 to us in 5.6 s, the pet that met it had moved 0 tiles in 53 of 79 (median 0),
# and met it 3 from Logan (median; 2-4 for 61). Tidal Tomb 2026-10-27 (86): flip 7, contact 2 from Logan, the pet 2
# tiles. Before, a guarding pet ran at a monster the moment it picked one of us, up to 14 off: the simulator met them
# 7 from Logan. A pet whose species has its own `guard_engage_r` (Logan's widows: 11) runs at one that near itself at once, as
# they do live (docs/SIM.md "The widows run at what wakes (nightly 2026-12-28)"). GUARD_CHARGE False: as the others.
GUARD_ENGAGE_R = 2
GUARD_CHARGE = True
# The server ignores a speech within this of the last one it took, "Ignoring speech request (speech throttle)." (22
# captures 2026-12-04 to 12-13: 98 of 98 within 0.50 s of the last taken one ignored, every one 0.51 s or more taken but
# one at 0.36; live 2026-12-13 20:16:53.60 an "All Follow Me" 0.27 s after "All Guard Me" ignored, the pets left
# guarding into the idols on Mount Petram level 1: docs/NOTES.md "Mount Petram: dead to the idols at level 1's strip")
SPEECH_THROTTLE_S = 0.5
SPEECH_THROTTLE_TEXT = "Ignoring speech request (speech throttle)."
# Stamina (live, Logan's 25 on Maus 3, sim/shove_scan.py over the captures 2026-10-13..21, docs/SIM.md "Shoving and
# stamina"): a step into any live mobile's tile goes through at full stamina only, with "You shove something out of the
# way." and SHOVE_STAM less (83 of 83 shoves into monsters with that cliloc: 25 -> 15); below full it is refused (monsters
# at full stamina 202 confirmed, 1 refused; below, 250 refused); a point less every STEP_STAM_EVERY steps on foot (1,464 of
# 3,393 intervals between those drops, most since 10-18; 19 before 10-17 [INFERENCE: a server change]); a point back
# every STAM_REGEN_S (+1 changes q10-q90 1.98-2.07 s, n=4,255)
SHOVE_STAM = 10
SHOVE_CLILOC, SHOVE_HIDDEN_CLILOC = 1019042, 1019043      # "...something out of the way." / "...something invisible..."
STEP_STAM_EVERY = 15
STAM_REGEN_S = 2.04
PATROL_TAKE_R = 3         # pets on "All Patrol" attack a monster this close to the spot on arrival (live demo 2026-10-18)
CORPSE_DECAY_S = 420.0    # [INFERENCE] RunUO monster corpses ~7 min
PLAYER_CORPSE_DECAY_S = 900.0   # [INFERENCE] a player's corpse ~15 min (docs/research/TRAVEL_DEATH.md §3.3); live
#                                 our corpse's serial was a corpse 11.7 min after the death, bones by 18 (capture
#                                 20261014_221341)
PLAYER_CORPSE_NAME = "the remains of {}"   # live 0xFF sub 0xDEAD of Logan's corpse (20261014_221341 22:17:57.76)
PLAYER_CORPSE_NOTO = 2                     # ...its notoriety there
BLESSED_KINDS = frozenset({"tome"})        # kit kinds kept in the pack at a death [INFERENCE: blessed; live 2026-10-14
#                                            the recall home after the resurrection, NOTES "Logan Wolf's death ..."]
ACTION_DELAY_S = 0.5      # item uses this close together: cliloc 500119 (RunUO ActionDelay) [INFERENCE]
GATE_USE_DZ = 20         # a moongate's double-click from more than this far above or below its item: 500446 (live dz 30)
RECALL_S = 1.9            # power words -> arrival (live 1.95-2.09 s, escape.RECALL_CAST_S)
PENALTY_STILL_S = 300.0   # Stationary Penalty after this without a step (live, stationary.py)
PENALTY_STEPS = 5
TELEPORT_DIRS = range(8)
BACKPACK_GUMP = 0x3C
BAG_GUMP = 0x3D
POUCH_GUMP = 0x3C         # live 20261214_103906 8597.23: a pouch's 0x24
# The loot bag (docs/HUNT_LOOP.md "Loot"): a trapped pouch (graphic 0x0E79, hue 38) in the pack, the user's serial of
# 20261214_103906, below every other pouch's (_item_serial), so the runner's `--loot-bag auto` (any live trapped pouch,
# by serial) takes it first. A drop into any pouch in the pack needs no open (the client's grid loot drops into it
# closed; the server answers with the 0x25); its first double-click sets the trap off (the pouch re-sent
# with hue 0, "You now have N trapped pouches remaining."; -1 hit on Logan, which breaks a Paralyze), the next opens it.
LOOT_BAG = 0x45AB0DB0
TRAPPED_POUCH_LINE = "You now have 3 trapped pouches remaining."
CORPSE_GUMP = 0x09
TOME_ROW_BUTTON0 = 100    # the tome's rows: 100 + row index (test_loop_hunt's layout, escape parses it)
GHOST_BODY = 0x192
# The ghost run home (docs/SIM.md "The ghost run home"; capture 20261129_120128, the user's ghost walk to a healer at
# Prevalia 17:17-17:19): the scenario's `death_gates` (sent only to a ghost), the captures' death gates of its dungeon
# (escape.captured_gates: seen only as a ghost) it doesn't list, and `healers` (their two offers)
RES_GUMP, RES_ACCEPT = 0xB04C9A31, 1          # "Resurrection": Accept 1, Decline 2 (live 17:18:11.94)
RES_LINES = ["Resurrection", "Do you wish to resurrect at this time?", "Accept", "Decline"]
TEXT_RES_MOVED = "You have moved too far from your original location to be resurrected."   # docs/NOTES.md 1468
# Accept from farther than this off the tile the gump opened on: TEXT_RES_MOVED and nothing else (docs/NOTES.md 1468: "any
# step after it opens makes Accept fail"). But live the server tolerates 3 at least: 70 resurrections by Jacinda at Totem
# Accepted 0 (24), 1 (37), 2 (7) and 3 (2) tiles off the offer's tile, refused once from 5 (2026-10-03 20:43:00; docs/
# NOTES.md "Jacinda's offer, measured") [INFERENCE: 0 keeps the notes' rule, so the runner must stop on the gump]
RES_MOVE_R = 0
# A healer's offer (either) no sooner than this after his last one to anyone (live Totem: the 4 steps into Jacinda's range
# with no offer, of 75, came 0.16-1.26 s after her offer to another player's ghost, the 0x376A effect on it, or to ours;
# docs/NOTES.md "Jacinda's offer, measured") [INFERENCE: 2 s, RunUO BaseHealer.ResurrectDelay; the pets' offer too]
HEALER_OFFER_GAP_S = 2.0
RES_MANA = 10             # our mana at the resurrection (live 17:18:13.62: body 0x190, hits 100/100, mana 10)
HEALER_FX = 14186         # the healer's offer: this effect on us with each gump (live 0xC0 type 3, speed 10, duration 16)
PET_RES_GUMP = 0x4C1DAFEB  # "Resurrect Followers": a toggle per dead pet from PET_RES_TOGGLE0, Guide 1, Accept 2, Decline 3
PET_RES_TOGGLE0, PET_RES_ACCEPT = 10, 2
PET_RES_LINES = ["Resurrect Followers", "An offer has been made to", "resurrect these followers", "Guide", "Accept",
                 "Decline"]
PET_RES_ROW_DY = 106      # the toggles' rows (live: y 173 and 279)
PET_RES_HITS = 0.10       # a pet the healer raised: this share of its max hits (live 17:19:05.43, both pets 10/100)
TEXT_PETS_TENDED = "I shall tend to thy creatures."   # the healer's line at the pets' Accept (live)
HEALER_LABEL_HUE = 53     # live: '<name> the healer', 0x1C kind 6
LIVE_PETS_OBEY_GHOST = False   # a live pet takes a ghost master's spoken command [INFERENCE: never observed; ghost pets
#                                follow a dead master anyway (live 17:17:32 both 1-2 tiles behind the walking ghost)]
# Mana: back a point every MANA_REGEN_S while alive (live after the resurrection 10 -> 18 -> 27 -> 38 in 28 / 47 / 69 s:
# ~0.4 a second) [INFERENCE: the same rate before a death; nothing else here spends mana]; a tome charge recall needs
# RECALL_MANA and spends it at its arrival (docs/NOTES.md "Mana": 74 -> 63), below it NO_MANA_CLILOC "Insufficient mana
# for this spell." and no cast (RunUO Spell.Cast: before the power words)
MANA_REGEN_S = 2.46
RECALL_MANA = escape.RECALL_MANA
NO_MANA_CLILOC = 502625
ROW_HUES = (63, 2655)     # the default row's text hue, other rows'
ON_HIT = {"bleed", "bleed_area", "poison", "drain", "disease", "pressure", "ensnare", "shock"}   # specials rolled on a
# monster's hit ("ensnare" on its spell's only)
TIMED = {"charge", "transfix", "vanish", "wail", "burst", "blink", "feed", "ooze", "brood",
         "large_swing", "spray", "rope", "bubbles", "rotation", "mixture", "traps", "dive"}   # ...used on a cooldown while it fights
# ("dematerialize" fires from `hurt`: a banshee hit with it ready)
UNPREVENTABLE = {"oxygen", "spike trap", "blood trap", "gift trap", "gift bleed"}  # damage no song, discord or penalty
# changes (Tidal Tomb's oxygen deprivation; the Ossuary's spike traps: 5 a tick live, under Discordance too; Time
# Dungeon's blood traps: 40 a tick on Logan live, under Discordance; Winterlands' gift traps: their measured numbers)
# a monster's damage kind -> how a pet takes it (sim/pets.taken_factor): physical through its armor, spell through its
# magic resist, true through neither (the area hits), tick (Tolerance, Immunize), none (oxygen)
DTYPE = {"melee": "physical", "feed": "physical", "charge": "physical", "transfix": "physical", "spell": "spell",
         "drain": "spell", "wail": "true", "ooze": "true", "burst": "true", "spray": "true", "bubble": "true", "mixture": "true",
         "pinch": "true", "poison": "tick", "bleed": "tick", "disease": "tick", "pressure": "none", "oxygen": "none",
         "other": "none", "spike trap": "none", "blood trap": "none", "gift trap": "none", "gift bleed": "none"}
PET_OFFSETS = ((1, 0), (0, 1), (-1, 0), (0, -1), (1, 1))   # the pets' tiles beside the player at the start, in team order
TEXT_OXYGEN_REFILLED = "Your oxygen is refilled."   # live, a Recovery Dolphin's refill (20261024_225113 11:30:57)
GATE_GUMP = 0xE0E675B8    # "Moongate Destinations" (docs/NOTES.md "Moongate gumps")
SONGS = ("discord", "peace", "provoke")
TEXT_SONG_WAIT = "You must wait a few moments before performing another barding song."
TEXT_ROPE_PROMPT = "Where do you wish to traverse to?"
ROPE_R = 10
ROPE_COOLDOWN_S = 5.0
# A rope used while we are flagged in PvP (a player's harmful act or damage on us within PVP_FLAG_S; the flag is set on
# both sides) starts a 2-minute cooldown on it, refused with "You must wait another 1m 50s before you may use this
# again while in combat." (live 2026-10-19 19:59:10 and 2026-10-22 20:00:58.9, docs/NOTES.md "Hinder, Hamstring and the
# rope"; wiki Adventurer's Rope, knowledge #13326), and our followers don't come along a rope then (patch #5163)
ROPE_COMBAT_COOLDOWN_S = 120.0
PVP_FLAG_S = 60.0         # the PvP flag's PvM restrictions last 60 s (patch 2021-10-02, knowledge #7333)
ROPE_LAND_S = 0.8         # the rope's target answered -> on the landing tile (live 2026-10-21 10:35:06.54 -> 07.33)
# A red's Wall of Stone (In Sanct Ylem): live 2026-10-30 23:43:30.69 Silent Assassin's words, 31.19 three 0x4D1B "wall of
# stone" items (tiledata Wall|Impassable|NoShoot) across Maus 3's east wing corridor at (5254, 652-654), still up at
# Logan's death 5 s later (docs/NOTES.md "Walled in the east wing"); its life [INFERENCE: RunUO's WallOfStoneSpell, 10 s]
WALL_OF_STONE_GRAPHIC = 0x4D1B
WALL_OF_STONE_S = 10.0
# An energy field across a corridor: live 2026-11-30 16:49:59.15 five 0x3956 items at (6932, 2056-2060) on Tidal Tomb
# level 2, the way to the crimson gate (6913, 2071), with TAZZY on Logan 23 tiles east of it (no words seen for it: its
# caster unseen [INFERENCE]); the same serials still there out of view and back at 16:50:15-16.55 (17.4 s+); its life
# [INFERENCE: RunUO's EnergyFieldSpell, (15 + Magery.Fixed / 5) / 7 s, ~30 s at GM Magery] (sim/fight1649.py)
ENERGY_FIELD_GRAPHIC = 0x3956
ENERGY_FIELD_S = 30.0
# Our pets' damage on a player (a red, or a gray who attacked us, on 'All Kill': the blocked flight): wiki Animal
# Taming "Follower PvP Damage Caps": melee at most 10 a control slot over 3 s to one player; ranged and spells at most 7
# a slot over 3 s, and only within 8 tiles
PET_PVP_MELEE = 10.0
PET_PVP_RANGED = 7.0
PET_PVP_WINDOW_S = 3.0
PET_PVP_RANGE = 8
# Heat of Battle (patch 2020-09-28, knowledge 8074-8075; wiki Heat of Battle): a hostile act of ours on a red, gray or
# orange player starts a 30 s timer (a criminal one 2 min, at most 5 min) in which every moongate, recall and inn room
# is refused, RunUO's "Wouldst thou flee during the heat of battle??" (HOB_CLILOC). Ours: 'All Kill' answered with such a
# player, and each hit of our pets on him (HOB_BY_PETS) [INFERENCE: whether a follower's hit is its owner's act is
# unrecorded; counted, the longer lock]
HOB_S = 30.0
HOB_BY_PETS = True
HOB_CLILOC = 1005564
OTHERS = ("other", "otherpet")   # Mob kinds of other players and their pets (never ours: not in `team()`)
FLAG_PLAYER = 0x20               # live: every other player's 0x20/0x77 carries it (threats.FLAG_PLAYER_HINT)
FLAG_BLESSED = 0x08              # the yellow bar (threats.FLAG_YELLOW_BAR): a kb `flags` with it takes no damage
FLAG_FROZEN = 0x01               # ...with this too it never steps (live: Inferno's demolition oxen, flags 0x09)
ATTACKED_TEXT = " is attacking you!"   # the server's line over us when a player makes us its target (loop_hunt.ATTACKED_BY)
ARROW_GRAPHIC = 0xF42      # another player's bow shot, S2C 0xC0 type 0 (265 arrows and bolts in capture 20261221_081633)
# Our side of a red's specials (docs/NOTES.md "Hinder, Hamstring and the rope"; the reds themselves: sim/reds.py)
HAMSTRING_ICON, HAMSTRING_GUMP = 53, 4523      # "Can Only Walk and Cannot Regain Stamina": 3 s at stamina 0
HAMSTRING_STEP_S = 0.38   # hamstrung, a step at a walk's pace only: live confirms ~0.41 s apart
PARALYZE_ICON = 135      # "You cannot move!" (live 2026-10-21 10:35:06.66, Ticket Tongje); its buff's text unrecorded
FROZEN_CLILOC = 500111    # "You are frozen and cannot move." on a step while paralyzed (live 2026-10-21 10:35:08)
# A giant pincer crab's pinch (`pinch` in its pressure special; docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-30
# 18:29"): Entangle, buff 20 'Unable to Move' (cliloc 1110024) for 6 s, every step refused; items and skills go on
ENTANGLE_ICON, ENTANGLE_GUMP = 20, 4544   # live f1 4544, its cliloc 1110024 (the sim's buff carries the text instead)
HINDER_ICON, HINDER_GUMP = 19, 4543       # 'Unable to Move or Take Actions' (cliloc 1110023): live on each victim of a
#                                           knockback or a stun in Time Dungeon (docs/NOTES.md "Time Dungeon: level 1 by hand")
DISTURB_CLILOC = 500641   # our cast disturbed by damage (docs/research/SPELL_INTERRUPTS.md: every player hit breaks it)
TEXT_NOT_YOURS = "You may not loot this corpse."   # live answer to opening another's kill (docs/HUNT_LOOP.md)
HELD_NO_USE_TEXT = "You cannot use items while in this state."   # live 2026-10-20 19:23:27.13, transfixed
LIFT_GAP_S = 0.5         # the server's gap between lifts it takes (combat.LIFT_GAP_S's evidence: refused up to ~0.5 s)
# Winterlands (scenario `event`): the live server's lines, capture 20261219_115610. Over our head: a gift's outcome
# (14:35:31.24 'The gift is a trap!', 14:39:05.18 '... event score!', 14:06:37.36 '... temporary damage bonus!'); System:
# the trap's bleed (14:35:31.24, with its first number), the bonus (14:06:37.36, its share), the score after each kill
# and a score gift ('You increase your [EventScore by 1,613. Current score is 2,287', thousands with commas, no closing
# bracket)
WL_GIFT_LINES = {"trap": "The gift is a trap!", "score": "The gift contains event score!",
                 "damage_bonus": "The gift contains a temporary damage bonus!"}
WL_BLEED_TEXT = "Shard fragments cause you to bleed!"
WL_BONUS_TEXT = "You and your followers receive a {pct:.1f}% damage bonus in Winterlands for the remainder of your session."
WL_SCORE_TEXT = "You increase your [EventScore by {n:,}. Current score is {total:,}"
WL_NO_TICKET_TEXT = "You need a Winterlands ticket to enter."   # [INFERENCE: never seen live, Logan always had one]
# the trap's bleed: buff 21 'Damage Every 3 Seconds' (cliloc 3006343, live f1 30017) on us and each pet it reached, a
# timer a tick to come (live 14:35:31.24: five of 18 on Logan, 17 and 19 on the widows beside him)
DOT_ICON, DOT_GUMP = 21, 30017


def cheb(a, b) -> int:
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def tile_dir(a, b) -> int:
    return nav.direction(tuple(a[:2]), tuple(b[:2]))


class _ShotGoal(nav.within):
    """Goal predicate for `World._step_to_shot`: within `radius` of the target and in its sight from the tile's
    surface (pathfind.plan passes (x, y); nav.within's heuristic keeps the search small)."""

    __slots__ = ("sight", "at")

    def __init__(self, sight, at, radius: int):
        super().__init__(at, radius)
        self.sight, self.at = sight, at

    def __call__(self, t) -> bool:
        if not super().__call__(t):
            return False
        return self.sight.can_see((t[0], t[1], los.surface_z(self.sight.walk, t[0], t[1], self.at[2])), self.at)


@dataclass
class Mob:
    serial: int
    kind: str                 # "player", "pet", "monster"
    key: str                  # creature type key (scenario `creatures` / `pets`)
    name: str
    body: int
    x: int
    y: int
    z: int
    d: int = 0
    hits: float = 100.0
    hits_max: float = 100.0
    noto: int = 3
    spec: dict = field(default_factory=dict)
    warmode: bool = False
    alive: bool = True
    ghost: bool = False
    target: int | None = None
    threat: dict = field(default_factory=dict)
    damage_by: dict = field(default_factory=dict)   # serial -> damage dealt to us (loot rights, credit)
    next_think: float = 0.0
    next_step: float = 0.0
    next_swing: float = 0.0
    swing_from: float | None = None   # its first swing since its war flag came on (a spray's `after_swing_s`)
    seen_target_t: float = 0.0
    home: tuple = (0, 0, 0)
    spawn: int | None = None
    discord_until: float = 0.0
    calm_until: float = 0.0       # pacified until
    immune_until: float = 0.0     # barding break immunity (peace/provoke)
    provoke: tuple | None = None  # (onto serial, until)
    barded: bool = False          # a bard skill of ours went at it (Discordance, Peacemaking, either of a provoked pair)
    aggro_t: float | None = None  # the first tick it fought one of us (its target the player or a pet): bard_lat
    bard_t: float | None = None   # our first bard skill at it, answered or not: bard_lat
    poison_until: float = 0.0
    poison_next: float = 0.0
    bleed_until: float = 0.0      # 0: not bleeding
    bleed_next: float = 0.0
    bleed: tuple = ((8, 10), 3.0)  # (tick damage range, seconds between ticks) of the bleed running
    expires: float | None = None  # a summoned monster (transfixed copy) vanishes then
    held_until: float = 0.0       # a transfixed pet stands still and doesn't fight until then
    ar: float = 0.0               # the player's armor rating (scenario `player.armor`, sim/armor.py)
    hidden_until: float = 0.0     # stealthed (Vanish) until then: unseen, unhittable; 0: visible
    blink_to: int | tuple | None = None   # an apparition's blink: back on this mobile's tile when hidden_until ends; a
    #                                       nest crab's Dig: on this (x, y, z), its target's tile at the dig
    relocate: tuple | None = None  # a banshee's dematerialize: (min, max) tiles from here when hidden_until ends
    lurk: dict | None = None      # a respawned stealther hidden at its spawn (special `lurk`; World._lurk) until it bites
    backstab: dict | None = None  # a vanish's `backstab`: its first swing after it comes back (the sinewseeker's)
    dismounted: bool = False      # a `dismount` special done (the aegis bloodrider's): its `mounted` specials no more
    rage_n: int = 0               # an `on_hurt` burst's uses this life (the rage daemon's `grow`)
    charge_at: tuple | None = None  # a Charge called ('*charges*'): (landing time, target serial, the special)
    feed: list | None = None      # a vampire's feed: [next time, ticks left (None: still attempting), target, special]
    pulse: list | None = None     # an ooze aura under way: [next burst time, bursts left, special]
    brood_at: tuple | None = None  # a nest crab's dig: (time its broodling emerges, special)
    brood_n: int = 0              # broodlings it has called in its life (a brood's `total`: the burn victim's five fragments)
    dig: tuple | None = None      # ...with its Dig (`surface_s`): (time it comes up, its target, that one's tile at the emote)
    dig_land: tuple | None = None  # a burst's `dig` under way (the radiant burrowbug's Fiery Dig): (time it goes under,
    #                                None once under; the landing tile, where the burst comes up)
    swing_at: tuple | None = None  # a large swing called: (time it lands, target serial, special)
    dive_at: tuple | None = None  # a voidfin's dive called after its spin (special `dive`): (time it goes under, special)
    surface: dict | None = None   # ...under: its `dive` special, beside its target with its strike when hidden_until ends
    spray: dict | None = None     # an ocean bedrock's spray under way (_spray_step): origin, axis, wave start, hits
    backlash: list = field(default_factory=list)   # astral zoas' Backlash stacks on one of us: [[expiry, fizzle chance]]
    pressure: dict | None = None  # Pressure stacks on one of us: {"due": resolve time, "hits": [damage per stack]}
    bleed_stacks: list = field(default_factory=list)   # stacked bleeds: [[next tick, ticks left, tick, every_s, kind,
    #                                                    caster type, the song on the pets' ticks]]
    shocks: list = field(default_factory=list)         # a mechanical minion's charges: [[next tick, ticks left, tile, special]]
    festering: list = field(default_factory=list)      # Festering Wound stacks: [[expiry, heal cut]]
    marks: list = field(default_factory=list)          # Glowmark stacks: [[expiry, extra threat share]]
    susceptible: list = field(default_factory=list)    # a combustive zoa's scorch stacks: [[expiry, extra damage share, from]]
    crippled: list = field(default_factory=list)       # Defense Reduction stacks: [[expiry, share]] (_cripple)
    seen_since: float | None = None   # idle with one of us in its range and sight: it takes a target at this time
    seen_onset: float | None = None   # ...since when (the wake's onset: one of us came into its range and sight)
    wake_rec: dict | None = None      # a shy monster's wake record (metrics `wakes`; sim/wake_scan.py --sim)
    diseases: list = field(default_factory=list)   # [[next tick time, ticks left, damage, every_s]]: they stack
    pet_poisons: list = field(default_factory=list)  # a monster's poisons by our pets: [[next tick, ticks left,
    #                                                  damage, every_s, pet serial]], one a pet (sim/pets.py `poison`)
    web_t: float = -1e9           # a monster's last Web (a pet's hinder; its next one's chance cut within repeat_s)
    cd: dict = field(default_factory=dict)   # ability -> next time it is ready
    mode: str = "follow"          # pets: follow, guard, kill, stay, patrol
    kill: int | None = None
    patrol: tuple | None = None   # pets on "All Patrol": the (x, y) clicked
    last_hurt_t: float = -1e9
    path: list = field(default_factory=list)
    stuck: int = 0
    owner: int | None = None      # another player's pet: its player's serial; a player: its pet's
    dps: float = 0.0              # another player's (and its pet's) damage per second on its target
    leave_t: float = 0.0          # another player leaves the level after this
    dest: tuple | None = None     # ... runs to this spawn area next
    linger_until: float = 0.0     # ... stands about it until then
    casts: list = field(default_factory=list)   # a red player's spells on their way to us: [landing time, spell]
    rs: dict = field(default_factory=dict)      # a red player's state (sim/reds.py)
    cast: list | None = None      # a ranged cast under way (monster or pet): [release time, target serial, start time]
    hurt_by: dict = field(default_factory=dict)   # a pet: monster serial -> the last time it hurt it (sim/pets.py)
    res_t: float = -1e9           # a pet's last resurrection (Adrenaline)
    surge_until: float = 0.0      # a pet's Spellsurge waits for its next cast until then
    swoop_until: float = 0.0      # a pet's Swoop: its next attack's bonus until then
    shield_until: float = 0.0     # a pet's Earth Shield is up until then
    dom: dict = field(default_factory=dict)       # a pet's Dominance: target serial -> [hits, time of the first]
    cripple: float = 0.0          # a monster's damage cut by a pet's Soak ...
    cripple_until: float = 0.0    # ... until then
    hex: float = 0.0              # a monster's magic resist off by a pet's hex (Dreamlull) ...
    hex_until: float = 0.0        # ... until then
    hex_by: int | None = None     # ... the pet whose hex it is (Punishment at its end)
    hinder_until: float = 0.0     # a monster hindered (no step, swing or cast) until then
    hindered: dict = field(default_factory=dict)  # a pet: target serial -> its last hinder on it (Opportunity)
    rooted_until: float = 0.0     # one of us entangled (a giant pincer crab's pinch, `pinch`): no step until then
    root_icon: int = ENTANGLE_ICON  # ...the buff icon of that hold on Logan (a knockback's or stun's: HINDER_ICON)
    stun_until: float = 0.0       # a pet stunned (a skeletal lord's heavy attack, a knockback's hold): no swing or cast
    knock: dict | None = None     # a knockback under way (_knock_step): direction, tiles left, next step time, rider
    accuracy: list = field(default_factory=list)   # accuracy-cut stacks on a pet (a soldier's bash): [[expiry, cut]]
    buff_until: float = 0.0       # a monster's self-buff after a special (an apostate soldier's bash) until then ...
    buff: dict = field(default_factory=dict)     # ... {swing_x, armor}
    pierce: tuple = (0.0, 0)      # Logan's armor cut by a spike trap's or a chaotic swing's pierce: (until, AR off)
    sized: set = field(default_factory=set)   # a boss: the players whose damage grew it (its `size` special)

    @property
    def pos(self):
        return (self.x, self.y, self.z)

    def pct(self) -> int:
        return max(0, min(100, int(round(100 * self.hits / self.hits_max)))) if self.hits_max else 0


def _octant(src, dst, facing: int) -> int:
    """The direction 0..7 from `src` to `dst` as ServUO's Utility.GetDirection reads it (|dx| >= 3|dy|: east or west,
    |dy| >= 3|dx|: north or south, else the diagonal); `facing` on the same tile. A knockback's way (World._knock: live
    69 of 70 pushes along it, docs/NOTES.md "Time Dungeon: level 1 by hand")."""
    dx, dy = dst[0] - src[0], dst[1] - src[1]
    if not dx and not dy:
        return facing
    sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
    if abs(dx) >= 3 * abs(dy):
        sy = 0
    elif abs(dy) >= 3 * abs(dx):
        sx = 0
    return nav.DIR_DELTA.index((sx, sy))


_NO_MOBS = types.MappingProxyType({})


class MobTable(dict):
    """World.mobs, serial -> Mob, with the mobs of each kind beside it (`of`), each in the table's own order, so a
    per-kind scan doesn't walk every monster. A Mob's kind never changes."""

    def __init__(self):
        super().__init__()
        self.kinds = {}                       # kind -> {serial: Mob}

    def of(self, kind):
        return self.kinds.get(kind, _NO_MOBS)

    def __setitem__(self, serial, m):
        old = self.get(serial)
        super().__setitem__(serial, m)
        if old is not None and old.kind != m.kind:
            self.kinds = {}
            for s, o in self.items():
                self.kinds.setdefault(o.kind, {})[s] = o
        else:
            self.kinds.setdefault(m.kind, {})[serial] = m

    def __delitem__(self, serial):
        m = self[serial]
        super().__delitem__(serial)
        del self.kinds[m.kind][serial]

    def pop(self, serial, *default):
        if serial in self:
            m = self[serial]
            del self[serial]
            return m
        if default:
            return default[0]
        raise KeyError(serial)

    def clear(self):
        super().clear()
        self.kinds.clear()

    def _unsupported(self, *a, **k):
        raise TypeError("MobTable: set and delete mobs one at a time")

    update = setdefault = popitem = __ior__ = _unsupported


# A pet whose own tile has no line of sight to an 'All Kill''s target ignores the order and keeps its mode (know #17408,
# Winterlands, n=3). Tidal Tomb level 1, captures 20261220_113238 and 20261223_211309 (nightly 2026-12-24): of the walk
# in's 47 'All Kill' the pets with the line went within 0.22-0.74 s, those without it (the singing noughtilus from
# (6632, 2024) and (6634, 2022), the oozing one from (6646, 2020) and (6644, 2019)) stood where they were, 7 of 7, their
# war flag on for 0.07 s; and all 19 of the 137 that ended with the monster on Logan since 2026-12-20 had no pet seeing it
PETS_NEED_SIGHT = True        # a switch


class World:
    def __init__(self, scenario: dict, seed: int = 0, walkers: pathfind.Walkers | None = None):
        self.sc = scenario
        self.seed = seed
        self.rng = random.Random(seed)
        self.t = 0.0
        self.out: list[bytes] = []
        self.facet = scenario.get("facet", 0)
        self.walkers = walkers or pathfind.Walkers()
        self.walk = self.walkers.get(self.facet)
        if self.walk is None:
            raise ValueError(f"no map geometry for facet {self.facet} (install files missing?)")
        self.sight = los.Sight(self.walk)
        self.mobs: MobTable = MobTable()
        self.items: dict[int, dict] = {}      # serial -> {graphic, amount, container, x, y, z, kind, ...}
        self.viewing: set[int] = set()
        self.viewing_items: set[int] = set()
        self.met: set[int] = set()            # monsters shown to us once (metrics "met")
        self.next_serial = 0x00300000
        self.next_item = 0x60000000
        self.cid = 0x00400000
        self.pending = None                   # the target cursor up: {"kind", "cid", ...}
        self.lift_ok_t = -1e9                 # the last lift taken (LIFT_GAP_S)
        self.speech_t = -1e9                  # the last speech the server took (SPEECH_THROTTLE_S)
        self.pack_stones = 0.0                # stones in the pack from corpses beyond the gold model (_drop, _status)
        self.loot_stones = [0.0, 0.0]         # stones of the loot items taken, and of those banked (_drop, _land)
        self.corpse_n = 0                     # monster corpses so far: the n-th one's items draw from their own seed
        self.metrics = {"kills": 0, "kills_by": {}, "player_damage_taken": 0.0, "pet_damage_taken": {},
                        "team_damage": 0.0, "vet_uses": 0, "potions": 0, "bard": {}, "steps": 0, "denied_steps": 0,
                        "recalls": 0, "deaths": 0, "pet_deaths": [], "gold_looted": 0, "gold_banked": 0,
                        "items_looted_gp": 0, "items_banked_gp": 0, "violations": [],
                        "aggressive_acts": 0, "kill_commands": 0, "guard_commands": 0, "follow_commands": 0,
                        "patrol_commands": 0, "silenced": 0, "speech_throttled": 0, "lift_waits": 0, "shoves": 0,
                        "refresh_potions": 0,
                        "stam_below_s": 0.0, "fights": [], "hunt_s": 0.0, "pets_left": []}
        # the Arcane Essence (scenario player.essence {charges, per_kill}; none: not modelled): each of our kills spends
        # per_kill (the drain follows the damage dealt, pets' included: live 4.5-5.3 a kill), the server's revert line at 0
        ess = scenario["player"].get("essence")
        self.essence = {"charges": float(ess["charges"]), "per_kill": float(ess["per_kill"])} if ess else None
        self.left_pets = set()                # serials of pets a moongate or a recall left (pets_left)
        oth = scenario.get("others") or {}
        self.others_on = bool(oth.get("enabled"))
        self.unseen_on = self.others_on or bool(scenario.get("unseen_on"))   # run.py, by the scenario's `unseen_fill`
        self.orng = random.Random(seed * 7919 + 17)  # the other players' own draws: the rest of the world's stay put
        self.wrng = random.Random(seed * 104729 + 3)  # spawn spread and idle wander: the rest of the world's stay put
        self.next_other_t = None              # the next other player's arrival on the level
        self.crowd = oth                      # the `others` block in force: with `by_level` our level's (_crowd_level)
        self.crowds, self.crowd_on = {}, None   # its levels' blocks, and the level whose players are there
        self.engaged_fn = None                # sim.run: the runner's engaged target (metrics only)
        self.others_in_view = {}              # other player serial -> time it came into our view
        self.poison_shown = False             # the player's poison flag as last sent (_poison_flag)
        if self.others_on:
            self.metrics.update({"others_arrived": 0, "others_kills": 0, "others_kills_in_view": 0, "others_view_s": {},
                                 "others_dwell": [], "others_by_level": {},
                                 "kill_on_others": 0, "blue_corpse_opens": 0, "wait_on_others_s": 0.0,
                                 "wait_on_others_mobs": 0, "others_kills_unseen": 0,
                                 "kill_on_allies": 0, "ally_corpse_opens": 0})
        ee = scenario.get("eerie") or {}
        self.eerie_on = bool(ee.get("enabled"))     # the Field of Souls' eerie corpses (off by default)
        self.erng = random.Random(seed * 104729 + 5)  # their own draws: the rest of the world's stay put
        self.next_eerie_t = self.erng.expovariate(ee["per_h"] / 3600.0) if self.eerie_on else None
        self._waited_on = set()
        self.other_serials = set()            # every other player's and pet's serial (loot rights after they left)
        self.skill_ready = 0.0
        self.calm_ready = 0.0
        self.song_ready = 0.0
        self.songs = {}                       # barding song -> until
        self.rope_ready = 0.0
        self.rope_combat_until = 0.0          # the rope's combat cooldown (ROPE_COMBAT_COOLDOWN_S)
        self.attacked_by_player_t = -1e9      # the last "... is attacking you!" a red said over us
        self.pvp_t = -1e9                     # the last harmful act or damage of a player on us (PVP_FLAG_S)
        self.hamstrung_until = 0.0            # Hamstring on us until then (hamstring_player)
        self.hamstring_immune_until = 0.0
        self.stam_before = None               # our stamina when hamstrung (back at its end)
        self.paralyzed_until = 0.0            # a player's Paralyze on us until then, or damage (paralyze_player)
        self.recall_start_t = None            # our recall's power words (a disturbance's recovery)
        self.cast_recover_until = 0.0         # a disturbed cast's recovery (SPELL_INTERRUPTS.md)
        self.rope_landing = None              # (time, (x, y, z)): a rope's jump on its way (ROPE_LAND_S)
        self.last_use_t = -1e9
        self.potion_ready = 0.0
        self.vet_end = None                   # the running vet channel's finish time
        self.heals_due = []                   # (time, Mob, amount, source): Overheal's ticks, a devour's later ticks
        self.hob_until = 0.0                  # Heat of Battle on us until (HOB_S): no moongate, no recall
        self.pet_pvp = {}                     # (pet serial, player serial) -> [(time, damage)]: PET_PVP_* windows
        self.medic_until = {}                 # serial -> the end of the codex's Combat Medic / Immunize window
        self.last_step_t = 0.0
        self.steps_taken = 0                  # our confirmed steps: a stamina point every STEP_STAM_EVERY of them
        self.stam_next = None                 # when our stamina regains its next point (STAM_REGEN_S), below max
        self.penalty = 0
        self.under_s = 0.0                    # scenario `oxygen`: seconds under water since it was last refilled
        self.oxygen_due = None                # ... the next deprivation hit, once deprived
        self.dolphin_due = None               # scenario `oxygen.dolphins`: their next refill tick
        self.oxygen_gump_due = None           # scenario `oxygen.gump`: the next 'Oxygen' gump (under water only)
        self.oxygen_warned = set()            # ... stages whose `warn` line went out since the last refill
        self.bubble_throws = []               # clearwater groupers' bubbles in the air: (land time, grouper serial, tile, special)
        self.mixture_due = []                 # embalmers' mixtures: (time, embalmer serial, tiles, special, "land" | "ignite")
        self.bubble_hit_t = {}                # serial -> time a bubble last hit it (one hit a volley)
        self.pool_tiles = {}                  # (x, y) -> a pool's block: the lava pools' tiles (_death_pool), a burst's
        #                                       `pool` rider's (the boiler's boiling pools, the ash tree's fire: _pool_drop)
        self.pool_next = None                 # (time, damage key) of Logan's next tick while he stands in one (_pool_tick)
        self.gump_n = 0x7700
        self.gate_n = 0x7800                  # moongate menus' serials
        self.gate_gump = None                 # (serial, gate, picked destination) of the menu up
        self.gate_last = scenario.get("player", {}).get("gate_last")   # the menu opens with it selected
        self.healer_n = 0x7900                # the healers' gumps' serials
        self.res_offer = None                 # the resurrection gump up: (serial, the tile it opened on, healer serial)
        self.pet_res_offer = None             # the pets' one: {serial, healer, pets (serials, toggle order), selected}
        self.healer_free = {}                 # healer serial -> the time his next offer may come (HEALER_OFFER_GAP_S)
        self.mana_next = None                 # when our mana regains its next point (MANA_REGEN_S), below max
        self.doomed = None                    # a test's death to come (doom): (time, tile, radius, the pets too)
        self.death_gates = set()              # serials of the moongates only a ghost sees (scenario `death_gates`)
        self.healers = []                     # the healer Mobs (scenario `healers`)
        self.recall_at = None                 # (arrival time, destination row)
        self.spawn_due = []                   # (time, spawn index)
        self.player_log = []                  # (time, source, damage (a heal < 0), hits after, kind, cheb to the hitter,
        #                                       the hitter's target was him: False a hit on another of ours he stood in): 15 s
        self.level_hits = []                  # (time, source, damage) of every number on the player on the level (run.py bursts)
        self.pet_logs = {}                    # pet serial -> [(time, source, damage (a heal < 0), cheb to us)]: 15 s
        self.intent_log = collections.deque() # (time, kind, text): the runner's intents (SimLink.intent), the last 15 s
        self.flights = []                     # ranged attacks released, on their way: (land time, attacker Mob, victim serial)
        self.delayed = []                     # bursts due later: (time, attacker serial, special, target serial)
        self.rolls = []                       # packed snows rolling (a burst's `roll`, _roll_step)
        self.fx_due = []                      # telegraph effects sent later: (time, attacker serial, [packets])
        self.art_due = []                     # a burst's mark art put down later: (time, special, tiles, its landing)
        self.boss_due = []                    # a boss's rotation in hand (_boss_due): (time, what, boss serial, special, tile)
        self.trace = None                     # the sim/trace.Tracer recording this run, or None
        self.reds = Reds(self, seed, TICK_S)  # red players (sim/reds.py; arrivals only with the scenario's `reds` on)
        # Winterlands (scenario `event`, kind winterlands; None in every other scenario): the conductor, the session up
        # (`wl`: its row in `wl_rows`, with its own `_t0`, `_left` lines to come and `_bonus`), the event score's running
        # total, the conductor's gump up ((serial, "menu" | "pick")), the next gift, a gift trap's bleed on us
        self.event = scenario.get("event")
        self.wl = None
        self.wl_rows: list[dict] = []
        self.wl_score = self.event["score"]["start"] if self.event else 0
        self.wl_gump = None
        self.wl_n = 0x7A00                    # the conductor's gumps' serials
        self.wl_gift_t = None
        self.wl_due = None                    # the instance whose session starts at the next tick (a start inside one)
        self.wl_dot = None                    # {next, left, tick, tick_pet, every, pets}
        self.wl_conductor = None
        self.grng = random.Random(seed * 104729 + 11)   # the gifts' own draws: the rest of the world's stay put
        self._build()
        self.reds.start()

    # ------------------------------------------------------------ setup
    def _serial(self) -> int:
        self.next_serial += 1
        return self.next_serial

    def _item_serial(self) -> int:
        self.next_item += 1
        return self.next_item

    def stand_z(self, x, y, near_z=0) -> int:
        """The surface z to stand on at (x, y) nearest `near_z` (the map's walkable surfaces)."""
        return los.surface_z(self.walk, x, y, near_z)

    def _build(self):
        sc = self.sc
        p = sc["player"]
        x, y = p["start"][:2]
        z = self.stand_z(x, y, p["start"][2] if len(p["start"]) > 2 else 0)
        self.player = Mob(p["serial"], "player", "player", p["name"], p["body"], x, y, z,
                          hits=p["hits"], hits_max=p["hits"], noto=1, spec=p)
        self.player.stam, self.player.stam_max = p.get("stam", 25), p.get("stam", 25)
        self.player.mana, self.player.mana_max = p.get("mana", 100), p.get("mana", 100)
        self.player.ar = player_armor(sc)["ar"]
        self.links = sc["chain"]["totals"]     # the Mastery Chain's (sim/chain.py)
        self.bard_e = bard_eff(sc)             # effective barding: skill + instrument + links
        self.song_x = song_share(sc)
        self.mobs[self.player.serial] = self.player
        self.codex = pet_rules.codex_numbers(sc["vet"]["codex"], pet_rules.load_tamer(sc["tamer"]["character"]))
        for i, pet in enumerate(sc["pets"]):
            dx, dy = PET_OFFSETS[i % len(PET_OFFSETS)]
            px, py = x + dx, y + dy
            m = Mob(pet["serial"], "pet", pet["key"], pet["name"], pet["body"], px, py, self.stand_z(px, py, z),
                    hits=pet["hits"], hits_max=pet["hits"], noto=2, spec=pet, mode="follow")
            self.mobs[m.serial] = m
        lo = sc["loadout"]
        self.backpack = lo["backpack"]
        self.items[self.backpack] = {"graphic": 0x0E75, "amount": 1, "layer": 0x15, "owner": self.player.serial}
        for it in lo["items"]:
            self.items[it["serial"]] = {"graphic": it["graphic"], "amount": it.get("amount", 1),
                                        "container": it.get("container", self.backpack), "kind": it.get("kind")}
        self.supply = {it["kind"]: (it["serial"], it["graphic"], it.get("container", self.backpack))
                       for it in lo["items"] if it.get("kind")}       # RESUPPLY's stacks
        for _ in range(POUCHES):
            self.items[self._item_serial()] = {"graphic": pouch.POUCH_GRAPHIC, "amount": 1, "container": self.backpack,
                                               "kind": "pouch", "hue": pouch.TRAPPED_HUE}
        if self.eerie_on and self.sc["eerie"].get("jars"):
            self.items[self._item_serial()] = {"graphic": soul_jar.EMPTY_JAR_GRAPHIC, "amount": self.sc["eerie"]["jars"],
                                               "container": self.backpack, "kind": "soul_jar"}
        # the instrument last played (the server's): a bard skill without it in the pack asks for one first
        self.played = next((s for s, it in self.items.items() if it.get("kind") == "instrument"), None)
        self.gold_pile = lo.get("gold_serial", self._item_serial())
        self.items[self.gold_pile] = {"graphic": combat.GOLD_GRAPHIC, "amount": lo.get("gold", 0),
                                      "container": self.backpack, "kind": "gold"}
        self.items[LOOT_BAG] = {"graphic": 0x0E79, "amount": 1, "container": self.backpack, "kind": "pouch", "hue": 38}
        self.bag_gold = {}                    # pouch serial -> the gold pile in it, once loot gold went in
        # spike traps (the scenario's `traps`, _spike_trap): (x, y) -> its block; Logan's step onto one sets it off
        tr = sc.get("traps")
        self.traps = {tuple(t[:2]): tr for t in tr["tiles"]} if tr else {}
        self.trap_due = []                    # a scout's traps on their way: (time, "set" | "mark", ...) (_trap_due)
        # Time Dungeon's blood traps (the scenario's `blood_traps`, _blood_set / _blood_due): each patch's pools shown as
        # ground art in view (kind "decor"), its hidden trigger tiles (within `trigger_r` of a pool); `on`: the tile it went
        # off on and when its pulses run, else None
        self.blood = []
        bt = sc.get("blood_traps")
        for patch in (bt or {}).get("patches", []):
            for g, x, y in patch["pools"]:
                self.items[self._item_serial()] = {"kind": "decor", "graphic": g, "hue": bt["pool_hue"], "x": x, "y": y,
                                                   "z": self.stand_z(x, y, sc["player"]["start"][2])}
            r = bt["trigger_r"]
            tiles = {(x + dx, y + dy) for _, x, y in patch["pools"] for dx in range(-r, r + 1) for dy in range(-r, r + 1)}
            self.blood.append({"tiles": tiles, "on": None, "next": 0.0, "until": 0.0})
        self.gates = {}                       # (x, y) -> the scenario's gate row: stepping on opens its menu
        # the death gates: sent only while we are a ghost (_view), deleted at the resurrection (_resurrect); the
        # captures' of the scenario's dungeon too, with the menu of its first death gate, else its first gate
        # [INFERENCE: no death gate's menu was opened live]
        death = list(sc.get("death_gates", []))
        listed = {tuple(g["at"][:2]) for g in sc.get("gates", []) + death}
        rows = next((g["destinations"] for g in death + sc.get("gates", [])), None)
        if sc.get("dungeon") and rows is not None:
            death += [{"name": g["name"], "serial": int(g["serials"][0], 16), "at": g["at"], "graphic": g["graphic"],
                       "hue": g["hue"], "destinations": rows} for g in escape.captured_gates(sc["dungeon"]["name"])
                      if not g["seen_alive"] and tuple(g["at"][:2]) not in listed]
        for g in sc.get("gates", []) + [{**g, "ghost_only": True} for g in death]:
            x, y = g["at"][:2]
            s = g.get("serial") or self._item_serial()
            self.items[s] = {"kind": "gate", "graphic": g.get("graphic", 0x0F6C), "x": x, "y": y,
                             "z": self.stand_z(x, y, g["at"][2] if len(g["at"]) > 2 else 0), "name": g.get("name"),
                             "hue": g.get("hue", 0)}
            self.gates[(x, y)] = g
            if g.get("ghost_only"):
                self.death_gates.add(s)
        self.spawns = []
        for s in sc["spawns"]:
            self.spawns.append({**s, "mob": None})
        for i, s in enumerate(self.spawns):
            if s.get("first_s"):
                # not up from the start: a type seen once in hours of play comes at its rate (Time Dungeon's greater
                # gazer and silver bear, docs/SIM.md "Time Dungeon: the hand play of 2026-12-23 (nightly 2026-12-24)")
                self.spawn_due.append((self.t + self.rng.uniform(*s["first_s"]), i))
            else:
                self._spawn(i)
        if self.others_on:
            self._others_setup()
        elif self.unseen_on:
            self._unseen_start(None)
        for i, h in enumerate(sc.get("healers", [])):
            # a town healer (its offers: _healer_offers); serials of their own, so the monsters' stay as they were
            x, y = h["at"][:2]
            m = Mob(0x00200001 + i, "healer", "healer", h["name"], h.get("body", 0x190), x, y,
                    self.stand_z(x, y, h["at"][2] if len(h["at"]) > 2 else 0), noto=h.get("noto", 7), spec=h)
            self.mobs[m.serial] = m
            self.healers.append(m)
        if self.event is not None:
            self._wl_build()

    def _spawn(self, i, respawn: bool = False):
        sp = self.spawns[i]
        spec = self.sc["creatures"][sp["key"]]
        x, y = sp["at"][:2]
        z = self.stand_z(x, y, sp["at"][2] if len(sp["at"]) > 2 else 0)
        tiles = self._spawn_tiles(i, (x, y, z))
        if tiles:
            x, y, z = self.wrng.choice(tiles)
        if self._occupied(x, y):
            free = [(x + dx, y + dy) for dx, dy in nav.DIR_DELTA if not self._occupied(x + dx, y + dy)]
            if not free:
                self.spawn_due.append((self.t + 5.0, i))
                return
            x, y = free[0]
        lo, hi = spec["hits"] if isinstance(spec["hits"], list) else (spec["hits"], spec["hits"])
        hp = self.rng.randint(int(lo), int(hi))
        m = Mob(self._serial(), "monster", sp["key"], spec["name"], spec["body"], x, y, z, hits=hp, hits_max=hp,
                noto=spec.get("notoriety", 3), spec=spec, home=(x, y, z), spawn=i)
        m.next_think = self.t + self.rng.uniform(0, THINK_S)
        lurk = next((s for s in spec.get("specials", []) if s["kind"] == "lurk"), None)
        if lurk is not None and respawn:
            m.lurk, m.hidden_until = lurk, float("inf")       # hidden from its spawn (World._lurk)
            self.count("lurkers", sp["key"])
        self.mobs[m.serial] = m
        sp["mob"] = m.serial
        self._ev("spawn", m=m.serial, key=sp["key"])
        if sp.get("say"):
            self._view()
            self._overhead(m, sp["say"])              # a time rift's spawn (time_rift)

    def _spawn_tiles(self, i, at) -> list:
        """The tiles a spawn puts its monster on: walkable, within `defaults.spawn_spread` of its point and in sight
        of it (cached). Live idle first sightings stood a median 3 tiles from their spawn's point (q75 4, q90 6;
        1,037 sightings, 41 visits, 2026-10-20); the simulator's stood on it [INFERENCE: a spawner's home range]."""
        sp = self.spawns[i]
        if "_tiles" not in sp:
            d = self.sc["defaults"].get("spawn_spread", 0)
            r = min(sp.get("spread", d), d)              # a spawn's own (the elder vampires stand put), never wider
            out = []
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    tx, ty = at[0] + dx, at[1] + dy
                    tz = self.stand_z(tx, ty, at[2])
                    if any(self.walk.can_walk(tx, ty, tz, d) for d in range(8)) \
                            and self.sight.can_see((tx, ty, tz), at):
                        out.append((tx, ty, tz))
            sp["_tiles"] = out
        return sp["_tiles"]

    # ------------------------------------------------------------ other players (scenario `others`)
    def others(self) -> list:
        """Other players and their pets on the level (none unless the scenario's `others` is enabled)."""
        return [m for m in self.mobs.values() if m.kind in OTHERS] if self.others_on else []

    def _oroll(self, r) -> float:
        if len(r) >= 3:
            return self.orng.triangular(r[0], r[1], min(max(r[2], r[0]), r[1]))
        return self.orng.uniform(r[0], r[1])

    def _others_setup(self):
        """The level's other players (`_crowd`), and with `others.by_level` the level's we stand on (`_crowd_level`)."""
        o = self.sc["others"]
        self.next_other_serial = o.get("serial0", 0x00200000)
        self.crowds = {k: {**{n: v for n, v in o.items() if n != "by_level"}, "level": k, **lv}
                       for k, lv in (o.get("by_level") or {}).items()} if o["arrive_per_h"] > 0 else {}
        if self.crowds:
            self._crowd_level()
            self._unseen_start(o.get("unseen", {}).get("start_fill", 1.0))
            return
        self._crowd(o, self.sc.get("area"))
        if self.other_spots:
            self._unseen_start(o.get("unseen", {}).get("start_fill", 1.0))

    def _crowd_level(self):
        """`others.by_level` ({level: its `area` and own numbers over the block's}): the crowd of the level we stand on,
        there as if it always had been when we come onto it; the last level's gone, as nobody sees them (what the
        hunters do out of our view is each spawn's `fill`)."""
        pl = self.player
        now = next((k for k, c in self.crowds.items() if c["area"][0] <= pl.x <= c["area"][2]
                    and c["area"][1] <= pl.y <= c["area"][3]), None)
        if now == self.crowd_on:
            return
        for m in list(self.mobs.of("other").values()):
            self._other_gone(m)
        self.crowd_on, self.next_other_t, self.other_spots = now, None, []
        if now is not None:
            self._crowd(self.crowds[now], self.crowds[now]["area"])

    def _crowd(self, o: dict, a):
        """The players of block `o` already in box `a` (Poisson, arrival rate x mean stay), then the first arrival."""
        self.crowd = o
        self.other_spots = [tuple(s["at"]) for s in self.sc["spawns"]
                            if not a or (a[0] <= s["at"][0] <= a[2] and a[1] <= s["at"][1] <= a[3])]
        if not self.other_spots:
            return
        rate = o["arrive_per_h"] / 3600.0
        st = o["stay_s"]
        mean = (st[0] + st[1] + (st[2] if len(st) > 2 else (st[0] + st[1]) / 2)) / 3
        n, p, lim = 0, self.orng.random(), math.exp(-rate * mean)
        while p > lim:
            n += 1
            p *= self.orng.random()
        for _ in range(n):
            self._other_arrive(stay=self.orng.random() * self._oroll(st))
        self.next_other_t = self.t + self.orng.expovariate(rate) if rate > 0 else None

    def _unseen_start(self, fill: float | None):
        """The spawns the level's other hunters have down at the start: each up at its own `fill`, else at `fill` (None:
        up)."""
        for i, sp in enumerate(self.spawns):
            m, f = self.mobs.get(sp["mob"]), sp.get("fill", fill)
            if m is not None and f is not None and self.orng.random() >= f and not m.spec.get("passive"):
                self._unseen_kill(m, due=self.orng.uniform(0, self._respawn_s(i)[1]))

    def _respawn_s(self, i) -> list:
        return self.spawns[i].get("respawn_s", self.sc.get("respawn_s", [240, 360]))

    def _unseen_tick(self):
        """Once a second: each idle spawned monster out of our view goes to the level's other hunters at
        1 / `others.unseen.life_s` a second (scenario note); a spawn with its own `fill` (the measured share of its time
        it is up) at the rate that keeps it there: fill / (1 - fill) x its mean respawn. With no `life_s` or `others` off
        those spawns alone (`unseen_on`)."""
        life = self.sc["others"].get("unseen", {}).get("life_s") if self.others_on else None
        if not life and self.others_on and not self.sc.get("unseen_on"):
            return
        pl = self.player
        for m in [m for m in self.mobs.values() if m.kind == "monster" and m.alive and m.spawn is not None
                  and m.target is None and not m.warmode and not m.spec.get("passive") and cheb(m.pos, pl.pos) > VIEW]:
            fill = self.spawns[m.spawn].get("fill")
            if fill is None and not life:
                continue
            mine = life if fill is None else fill / max(1.0 - fill, 1e-6) * sum(self._respawn_s(m.spawn)) / 2
            if self.orng.random() < 1.0 / mine:
                self._unseen_kill(m)

    def _unseen_kill(self, m: Mob, due: float | None = None):
        """A spawn's monster gone out of our view (no corpse we'd see), its respawn timer started (or `due` from now)."""
        lo_s, hi_s = self._respawn_s(m.spawn)
        self.spawn_due.append((self.t + (self.orng.uniform(lo_s, hi_s) if due is None else due), m.spawn))
        self.viewing.discard(m.serial)
        del self.mobs[m.serial]
        self.count("others_kills_unseen")

    def _other_serial(self) -> int:
        self.next_other_serial += 1
        self.other_serials.add(self.next_other_serial)
        return self.next_other_serial

    def _free_beside(self, x, y, z):
        if not self._occupied(x, y):
            return x, y
        for dx, dy in nav.DIR_DELTA:
            if not self._occupied(x + dx, y + dy) and self.walk.can_walk(x, y, z, nav.direction((x, y), (x + dx, y + dy))):
                return x + dx, y + dy
        return None

    def _other_arrive(self, stay=None):
        """Another player comes onto the level at a spawn area out of our view (with its pet, by `pet_share`)."""
        o, r, pl = self.crowd, self.orng, self.player
        spots = [s for s in self.other_spots if cheb(s, pl.pos) > VIEW + 2] or self.other_spots
        sx, sy, sz = r.choice(spots)
        z = self.stand_z(sx, sy, sz)
        at = self._free_beside(sx, sy, z)
        if at is None:
            return
        pk = r.choices(o["pets"], weights=[p.get("w", 1) for p in o["pets"]])[0] \
            if r.random() < o.get("pet_share", 0.0) else None
        self.add_other(at[0], at[1], z, pet=pk, stay=stay if stay is not None else self._oroll(o["stay_s"]))

    def add_other(self, x, y, z, name=None, pet=None, stay=None, dps=None, noto=None) -> Mob:
        """Another player at (x, y, z) (and `pet`, a scenario `others.pets` row, beside it); `stay` seconds on the
        level, `dps` its damage rate (else drawn), `noto` its notoriety to us (else the scenario's; 2: an ally, green,
        of our guild or alliance: its kills' corpses are ours to open too [INFERENCE: the user 2026-10-28, "we can loot
        the corpse, but we shouldn't"])."""
        o, r = self.crowd, self.orng
        used = {m.name for m in self.mobs.values() if m.kind == "other"}
        name = name or r.choice([n for n in o["names"] if n not in used] or o["names"])
        hp = o.get("hits", 1000)
        m = Mob(self._other_serial(), "other", "other player", name, r.choice(o.get("bodies", [0x190])), x, y, z,
                hits=hp, hits_max=hp, noto=o.get("notoriety", 1) if noto is None else noto, spec=o)
        m.dps = self._oroll(o["dps"]) if dps is None else dps
        m.leave_t = self.t + (stay if stay is not None else self._oroll(o["stay_s"]))
        m.next_think = self.t + r.uniform(0, THINK_S)
        self.mobs[m.serial] = m
        beside = self._free_beside(x, y, z) if pet is not None else None
        if beside is not None:
            php = pet.get("hits", 2000)
            p = Mob(self._other_serial(), "otherpet", pet["name"], pet["name"], pet["body"], beside[0], beside[1], z,
                    hits=php, hits_max=php, noto=m.noto, spec=pet)
            p.owner, m.owner = m.serial, p.serial
            self.mobs[p.serial] = p
        self.metrics["others_arrived"] += 1
        self._view()
        return m

    def _other_gone(self, m: Mob):
        """Another player (and its pet) leaves the level: gone from the world, out of every monster's mind."""
        for s in (m.serial, m.owner):
            x = self.mobs.get(s)
            if x is None or x.kind not in OTHERS:
                continue
            if s in self.viewing:
                self.send(P.delete(s))
                self.viewing.discard(s)
            for mob in self.mobs.values():
                if mob.target == s:
                    mob.target = None
                mob.threat.pop(s, None)
            del self.mobs[s]

    def _other(self, m: Mob):
        """Another player: fight the monster it picked (`_other_think`), else run between spawn areas, standing
        about each a while; once its stay is up, off out of our view and gone."""
        t, o = self.t, self.crowd
        if t >= m.next_think:
            m.next_think = t + THINK_S
            self._other_think(m)
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if tgt is not None and tgt.alive:
            self._warm(m, True)
            if tgt.hidden_until:
                return
            d = cheb(m.pos, tgt.pos)
            if d <= o["reach"] and self.can_see(m, tgt):
                if t >= m.next_swing:
                    m.next_swing = self._due(m.next_swing, o["every_s"])
                    share = 1.0 - o["pet_part"] if m.owner in self.mobs else 1.0
                    if d > 1 and (m.serial in self.viewing or tgt.serial in self.viewing):
                        # his arrow, as live (0xF42): what HuntLoop.fighters reads his fight by beyond 2 tiles
                        self.send(P.effect(0, m.serial, tgt.serial, ARROW_GRAPHIC, m.x, m.y, m.z, tgt.x, tgt.y, tgt.z, 18, 1))
                    self.hurt(tgt, m.dps * o["every_s"] * share * self.orng.uniform(0.8, 1.2), m, "other")
            elif t >= m.next_step:
                m.next_step = self._due(m.next_step, o["step_s"])
                self._step_toward(m, tgt.pos, 1)
            return
        m.target = None
        self._warm(m, False)
        pl = self.player
        if t >= m.leave_t:
            if cheb(m.pos, pl.pos) > VIEW:
                self._other_gone(m)
                return
            if m.dest is None or cheb(m.dest, pl.pos) <= VIEW + 2:
                far = [s for s in self.other_spots if cheb(s, pl.pos) > VIEW + 2]
                m.dest = self.orng.choice(far) if far else None
                m.linger_until = 0.0
        if m.linger_until > t:
            return
        if m.dest is None:
            near = [s for s in self.other_spots if 3 < cheb(s, m.pos) <= o.get("roam_r", 40)] or self.other_spots
            m.dest = self.orng.choice(near)
        if t < m.next_step:
            return
        m.next_step = self._due(m.next_step, o["step_s"])
        if cheb(m.pos, m.dest) <= 1:
            m.dest, m.linger_until = None, t + self._oroll(o["linger_s"])
        elif not self._step_toward(m, m.dest, 1):
            m.cd["lost"] = m.cd.get("lost", 0) + 1
            if m.cd["lost"] >= 6:                    # no way there: another spot
                m.dest, m.cd["lost"] = None, 0
        else:
            m.cd["lost"] = 0

    def _other_think(self, m: Mob):
        """Another player's target: a monster on it or its pet, else (while its stay lasts) the nearest one within
        `engage_r` in its sight that isn't fighting our party [INFERENCE: they don't take ours]. One out of our view whose
        spawn has a `fill` is left to `_unseen_tick`: the share counts their kills there already (`unseen_on`)."""
        o = self.crowd
        cur = self.mobs.get(m.target) if m.target is not None else None
        if cur is not None and cur.alive and cheb(cur.pos, m.pos) <= LEASH:
            return
        mine, team = {m.serial, m.owner} - {None}, {x.serial for x in self.team()}   # no pet: an idle one isn't on him
        near = [x for x in self.mobs.values() if x.kind == "monster" and x.alive and not x.hidden_until
                and x.expires is None and not x.spec.get("passive") and cheb(x.pos, m.pos) <= o["engage_r"]]
        pick = [x for x in near if x.target in mine]
        if not pick and self.t < m.leave_t:
            counted, pl = self.sc.get("unseen_on"), self.player
            pick = [x for x in near if x.target not in team and self.can_see(m, x)
                    and not (counted and x.spawn is not None and self.spawns[x.spawn].get("fill") is not None
                             and cheb(x.pos, pl.pos) > VIEW)]
        m.target = min(pick, key=lambda x: cheb(x.pos, m.pos)).serial if pick else None

    def _other_pet(self, m: Mob):
        """Another player's pet: on its player's target (or a monster on itself), else at its player's side."""
        t, o = self.t, self.crowd
        owner = self.mobs.get(m.owner)
        if owner is None:
            self._other_gone(m)
            return
        tgt = self.mobs.get(owner.target) if owner.target is not None else None
        if tgt is None or not tgt.alive or tgt.hidden_until:
            tgt = next((x for x in self.mobs.values() if x.kind == "monster" and x.alive and x.target == m.serial
                        and not x.hidden_until), None)
        if tgt is not None:
            self._warm(m, True)
            if cheb(m.pos, tgt.pos) <= 1:
                if t >= m.next_swing:
                    m.next_swing = self._due(m.next_swing, o["every_s"])
                    self.hurt(tgt, owner.dps * o["every_s"] * o["pet_part"] * self.orng.uniform(0.8, 1.2), m, "other")
            elif t >= m.next_step:
                m.next_step = self._due(m.next_step, o["step_s"])
                self._step_toward(m, tgt.pos, 1)
            return
        self._warm(m, False)
        if t >= m.next_step and cheb(m.pos, owner.pos) > 1:
            m.next_step = self._due(m.next_step, o["step_s"])
            self._step_toward(m, owner.pos, 1)

    # ------------------------------------------------------------ red players (sim/reds.py; module docstring)
    def add_red(self, x, y, z=None, name="Ticket Tongje", spec=None, route=(), kit="mage", noto=6) -> Mob:
        """A red player at (x, y) (z: the surface nearest ours) that attacks us on sight and knows where we are, with
        the scenario's `reds.kits[kit]` numbers (`spec` over them); `route`: (x, y, seconds) tiles it walks first, each
        that long after the last (a live red's own path), before it comes at us. `noto` 1: a blue who turns gray (4)
        with his attack line (live TAZZY, 2026-11-30 16:49:55.58)."""
        return self.reds.add(x, y, z, name=name, kit=kit, spec=spec, route=route, attacker=True, noto=noto)

    def time_rift(self, spawns, tear: bool = True):
        """Time Dungeon's time rift (scenario `rift`; docs/SIM.md "Time Dungeon: the time rift"): its tear line over us
        now (`tear`; live 10:36 none came, the rift opened 11-13 off), then `rift.warn_s` later each of `spawns` ((key,
        (x, y)) pairs) on its tile with the emerge line over it; they hunt as the level's monsters do, never respawning.
        The scenario fires none by itself (no rate yet: n=2)."""
        r = self.sc["rift"]
        if tear:
            self._overhead(self.player, r["tear_text"])
        for key, (x, y) in spawns:
            self.spawns.append({"key": key, "at": [x, y, self.player.z], "respawn_s": [1e9, 1e9], "spread": 0,
                                "say": r["emerge_text"], "mob": None})
            self.spawn_due.append((self.t + r["warn_s"], len(self.spawns) - 1))

    def _pet_pvp_cap(self, pet: Mob, victim: Mob, amount: float, kind: str) -> float:
        """`amount` of pet `pet`'s `kind` on the player `victim` within Outlands' follower PvP caps (PET_PVP_*): what
        the window's room left takes; a ranged one or a spell beyond PET_PVP_RANGE none."""
        melee = kind == "melee"
        if not melee and cheb(pet.pos, victim.pos) > PET_PVP_RANGE:
            return 0.0
        cap = (PET_PVP_MELEE if melee else PET_PVP_RANGED) * pet.spec.get("slots", 1)
        win = [e for e in self.pet_pvp.get((pet.serial, victim.serial), []) if self.t - e[0] < PET_PVP_WINDOW_S]
        amount = min(amount, cap - sum(n for _, n in win))
        if amount > 0:
            win.append((self.t, amount))
        self.pet_pvp[(pet.serial, victim.serial)] = win
        return amount

    def add_wall(self, tiles, life_s: float = WALL_OF_STONE_S, graphic: int = WALL_OF_STONE_GRAPHIC):
        """A Wall of Stone on `tiles` for `life_s` (a red's In Sanct Ylem; the live-death replay sim/fight2343.py):
        ground items shown in view as live, on the world's walk ground (_wall_ground), so they refuse our steps, the
        pets', a rope's landing and sight (NoShoot). The reds' own walk graph (sim/reds.py Graph) is the map's alone:
        they would pass through it [INFERENCE: none needed to in the replay]."""
        for x, y in tiles:
            self.items[self._item_serial()] = {"kind": "wall", "graphic": graphic, "x": x, "y": y,
                                               "z": self.stand_z(x, y, self.player.z), "until": self.t + life_s}
        self._wall_ground()
        self._view()

    def _wall_ground(self):
        """The walls standing (add_wall) as the walk's ground items (pathfind.Walk.set_ground: steps and sight)."""
        ground = {}
        for it in self.items.values():
            if it.get("kind") == "wall":
                ground.setdefault((it["x"], it["y"]), []).append((it["graphic"], it["z"]))
        self.walk.set_ground(ground)

    def flagged(self) -> bool:
        """We are flagged in PvP: a player's harmful act or damage on us within PVP_FLAG_S."""
        return self.t - max(self.pvp_t, self.attacked_by_player_t) <= PVP_FLAG_S

    def hamstring_player(self, seconds: float, immune_s: float) -> bool:
        """A player's Hamstring on us (wiki Hamstring, knowledge #14382-14390; live 3 times, docs/NOTES.md "Hinder,
        Hamstring and the rope"): "Their attack hamstrings you!", buff 53, stamina 0 for `seconds` (a walk's pace
        only, no regen), then "You are no longer hamstrung." and the stamina it had; immune `immune_s` after. False
        while immune."""
        pl = self.player
        if pl.ghost or self.t < self.hamstring_immune_until or self.hamstrung_until > self.t:
            return False
        self.hamstrung_until = self.t + seconds
        self.hamstring_immune_until = self.t + seconds + immune_s
        self.stam_before = pl.stam
        pl.stam = 0
        self._sys("Their attack hamstrings you!")
        self.send(P.buff(pl.serial, HAMSTRING_ICON, HAMSTRING_GUMP, "Hamstrung",
                         "Can Only Walk and Cannot Regain Stamina", seconds),
                  P.stam(pl.serial, 0, pl.stam_max))
        return True

    def paralyze_player(self, seconds: float):
        """A player's Paralyze on us: "You cannot move!", buff 135, every step refused with FROZEN_CLILOC until
        `seconds` pass or damage breaks it (live 2026-10-21 10:35:06.66, broken by a hit 3.5 s in; wiki Magery)."""
        pl = self.player
        if pl.ghost:
            return
        self.paralyzed_until = self.t + seconds
        self._sys("You cannot move!")
        # with its end after a TimeSync, as the entangle's (_root): the runner's Mover.held reads it and waits, as live
        # (2026-12-14 19:21:08 "held in place; waiting it out"); without the end it stepped into refusals
        self.send(P.time_sync(int(self.t * 1000)), P.buff(pl.serial, PARALYZE_ICON, 0, "Paralyze", "You are paralyzed.",
                                                          seconds, end_ms=int(self.paralyzed_until * 1000)))

    def _unparalyze(self):
        self.paralyzed_until = 0.0
        self.send(P.buff_remove(self.player.serial, PARALYZE_ICON))

    def _others_sample(self):
        """Once a second: players in our view while we're on the level (`others_view_s`: count -> seconds, their
        in-view stays `others_dwell`), and the runner's engaged target while it fights another player and no one
        of ours has hurt it (`wait_on_others_s`)."""
        pl, a, mt = self.player, self.sc.get("area"), self.metrics
        here = not pl.ghost and a and a[0] <= pl.x <= a[2] and a[1] <= pl.y <= a[3]
        if self.crowd_on is not None and not pl.ghost:
            n = sum(1 for m in self.mobs.of("other").values() if cheb(m.pos, pl.pos) <= VIEW)
            row = mt["others_by_level"].setdefault(self.crowd_on, {})     # {players in view: seconds} a level
            row[n] = row.get(n, 0) + 1
        seen = {m.serial for m in self.mobs.values() if m.kind == "other" and cheb(m.pos, pl.pos) <= VIEW} if here else set()
        if here:
            mt["others_view_s"][len(seen)] = mt["others_view_s"].get(len(seen), 0) + 1
        for s in list(self.others_in_view):
            if s not in seen:
                mt["others_dwell"].append(round(self.t - self.others_in_view.pop(s), 1))
        for s in seen - set(self.others_in_view):
            self.others_in_view[s] = self.t
        e = self.engaged_fn() if self.engaged_fn is not None else None
        mob = self.mobs.get(e) if e is not None else None
        if mob is not None and mob.kind == "monster" and mob.target in self.mobs \
                and self.mobs[mob.target].kind in OTHERS:
            ours = {x.serial for x in self.team()} | {p.serial for p in self.pets()}
            if not any(s in ours for s in mob.damage_by):
                mt["wait_on_others_s"] += 1.0
                if e not in self._waited_on:
                    self._waited_on.add(e)
                    mt["wait_on_others_mobs"] += 1

    def login_packets(self) -> list[bytes]:
        """What the server sends at login: our character, pack contents, pets and the view."""
        pl = self.player
        out = [P.login(pl.serial, pl.body, pl.x, pl.y, pl.z),
               P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d),
               P.equip(self.backpack, 0x0E75, 0x15, pl.serial)]
        for s, it in self.items.items():
            if it.get("container") is not None:
                out.append(P.contained(s, it["graphic"], it["amount"], it["container"], hue=it.get("hue", 0)))
        named = [(s, it["name"]) for s, it in self.items.items() if it.get("container") is not None and it.get("name")]
        if named:
            out.append(P.names(named))       # the pack's named items (the Winterlands tickets: winterlands.tickets)
        out += [P.name(pl.serial, pl.name),          # live the 0x11 status names us; the runner reads world.self.name
                P.hits(pl.serial, int(pl.hits), int(pl.hits_max)), P.mana(pl.serial, pl.mana, pl.mana_max),
                P.stam(pl.serial, pl.stam, pl.stam_max)] + self._status()
        self.out += out
        self.last_step_t = self.t
        self._view()
        return []

    def _status(self) -> list[bytes]:
        """The 0x11 status with the pack's weight (PACK_WEIGHT), else none."""
        if PACK_WEIGHT is None:
            return []
        pl, (base, top) = self.player, PACK_WEIGHT
        w = base + (self.metrics["gold_looted"] - self.metrics["gold_banked"]) // 100 + int(self.pack_stones) \
            + int(self.loot_stones[0] - self.loot_stones[1])
        return [P.status(pl.serial, pl.name, int(pl.hits), int(pl.hits_max), pl.stam, pl.stam_max, pl.mana,
                         pl.mana_max, self._pack_gold(), w, top)]

    def _pack_gold(self) -> int:
        """Gold in the pack at any depth (the status bar's): the pack's pile and the pouches' while they are in it."""
        return self.items[self.gold_pile]["amount"] + sum(
            self.items[g]["amount"] for b, g in self.bag_gold.items()
            if g in self.items and (self.items.get(b) or {}).get("container") == self.backpack)

    # ------------------------------------------------------------ helpers
    def send(self, *pkts):
        self.out.extend(pkts)

    def drain(self) -> list[bytes]:
        out, self.out = self.out, []
        return out

    def _occupied(self, x, y, but=None) -> bool:
        for m in self.mobs.values():
            if m.x == x and m.y == y and m.alive and not m.ghost and m.serial != but:
                return True
        return False

    def _in_view(self, m) -> bool:
        pl = self.player
        return -VIEW <= m.x - pl.x <= VIEW and -VIEW <= m.y - pl.y <= VIEW

    def _flags(self, m: Mob, war: bool) -> int:
        """Its 0x20/0x78 flags: war mode, the player flag, and a monster's kb `flags` (the gateway pack animals' yellow bar
        0x08, the oxen's frozen 0x01), as live (docs/SIM.md "Inferno: the yellow-bar pack animals by level 1's
        gateway")."""
        return (0x40 if war else 0) | (FLAG_PLAYER if m.kind in ("other", "red") else 0) \
            | (m.spec.get("flags", 0) if m.kind == "monster" else 0)

    def _show(self, m: Mob):
        flags = self._flags(m, m.warmode)
        body = GHOST_BODY if m.ghost and m.kind == "player" else m.body
        self.send(P.mobile(m.serial, body, m.x, m.y, m.z, noto=m.noto, flags=flags, d=m.d),
                  P.name(m.serial, m.name), P.hits(m.serial, m.pct(), 100))
        if m.kind == "pet":
            self.send(P.says(m.serial, m.name, "(bonded)", kind=0, hue=946, body=m.body))   # its click label's line
        elif m.kind == "otherpet":
            # live, other players' pets: "(bonded)" 6308, "(summoned)" 2128, "(tame)" 20 sightings (docs/NOTES.md)
            self.send(P.says(m.serial, m.name, m.spec.get("tag", "(bonded)"), kind=0, hue=946, body=m.body))
        elif m.kind in ("healer", "npc"):
            # live: '<name> the healer', kind 6, hue 53 (capture 20261129_120128, Prevalia's healers); 'Gaston the train
            # conductor' the same way (capture 20261219_115610 13:19:20.63)
            self.send(P.says(m.serial, m.name, f"{m.name} {m.spec.get('title', '')}".strip(), kind=6,
                             hue=HEALER_LABEL_HUE, body=m.body))
        elif m.kind == "monster" and m.serial not in self.met:
            # the monsters we meet on the hunting level, by type (sim/parity.py against the captures' first sightings)
            self.met.add(m.serial)
            if self._on_level():
                self.count("met", m.key)
        if m.kind == "pet" and m.ghost:
            self.send(P.pet_dead(m.serial))
        elif m.kind == "red":
            self.reds.show(m)

    def _view(self):
        px, py = self.player.x, self.player.y
        for s, m in self.mobs.items():
            if s == self.player.serial:
                continue
            near = (m.alive or m.ghost) and -VIEW <= m.x - px <= VIEW and -VIEW <= m.y - py <= VIEW and not m.hidden_until
            if near and s not in self.viewing:
                self.viewing.add(s)
                self._show(m)
            elif not near and s in self.viewing:
                self.viewing.discard(s)
                if not self._in_view(m):
                    # out of range: the server's 0x1D, as live (2026-10-21 17:37:10.92 the red I Make Bodies stepping
                    # to 19 tiles, 17:37:13.63 Botan); the client model would keep it at its last tile to 24
                    self.send(P.delete(s))
        for s, it in self.items.items():
            if it.get("kind") in ("corpse", "gate", "fire", "eerie", "eerie_fx", "bubble", "wall", "mud", "pool", "mixture",
                                  "decor", "gift"):
                near = cheb((it["x"], it["y"]), self.player.pos) <= VIEW and (self.player.ghost or s not in self.death_gates)
                if near and s not in self.viewing_items:
                    self.viewing_items.add(s)
                    if it["kind"] == "eerie" and not it.get("seen"):
                        it["seen"] = True
                        self.count("eerie_seen")
                    if it["kind"] in ("gate", "fire", "eerie", "eerie_fx", "bubble", "wall", "mud", "pool", "mixture",
                                      "decor", "gift"):
                        self.send(P.ground_item(s, it["graphic"], 1, it["x"], it["y"], it["z"], hue=it.get("hue", 0)))
                    else:
                        self.send(P.ground_item(s, combat.CORPSE_GRAPHIC, it["body"], it["x"], it["y"], it["z"]),
                                  P.corpse_flags(s, it["owner"], it["name"], it["noto"]))
                elif not near:
                    self.viewing_items.discard(s)

    def _moved(self, m: Mob):
        if m.serial in self.viewing and self._in_view(m):
            self.send(P.move(m.serial, m.x, m.y, m.z, m.d))
        self._view()

    def _warm(self, m: Mob, on: bool):
        if m.warmode != on:
            m.warmode = on
            m.swing_from = None
            if on and m.kind == "monster":
                for p in self.pets():                 # a pet that runs at what wakes sees it at once (GUARD_CHARGE)
                    if p.spec.get("guard_engage_r"):
                        p.next_think = min(p.next_think, self.t)
            if m.serial in self.viewing:
                self.send(P.mobile(m.serial, m.body, m.x, m.y, m.z, noto=m.noto, flags=self._flags(m, on), d=m.d))

    def _overhead(self, m: Mob, text: str, kind=0):
        if self.trace is not None and not _NUMBER.match(text):
            self._ev("say", m=m.serial, text=text, sk=kind)
        if m.serial == self.player.serial or m.serial in self.viewing:
            self.send(P.says(m.serial, m.name, text, kind=kind, body=m.body))

    def _sys(self, text):
        self._ev("sys", text=text)
        self.send(P.system_text(text))

    def _ev(self, ev: str, /, **f):
        """A trace event (sim/trace.py) when a tracer records this run."""
        if self.trace is not None:
            self.trace.event(self.t, ev, f)

    def can_see(self, a: Mob, b: Mob) -> bool:
        return self.sight.can_see(a.pos, b.pos)

    def pets(self):
        return list(self.mobs.of("pet").values())

    def team(self):
        return [self.player] + [p for p in self.pets() if p.alive and not p.ghost]

    def _due(self, due: float, period: float) -> float:
        """A timer's next fire time: `period` after the last one when that was due within a tick
        (the cadence survives the TICK_S grid: a 0.21 s step stays 0.21 s), else after now."""
        return max(due, self.t - TICK_S) + period

    def roll(self, r) -> float:
        """A value from (lo, hi) uniformly, or (lo, hi, mode) triangularly."""
        if len(r) >= 3:
            return self.rng.triangular(r[0], r[1], min(max(r[2], r[0]), r[1]))
        return self.rng.uniform(r[0], r[1])

    def count(self, key, sub=None, n=1):
        if sub is None:
            self.metrics[key] = self.metrics.get(key, 0) + n
        else:
            d = self.metrics.setdefault(key, {})
            d[sub] = d.get(sub, 0) + n

    # ------------------------------------------------------------ damage
    def hurt(self, victim: Mob, amount: float, by: Mob | None, kind="melee", song_pets=True, dtype=None, ref=None,
             src=None):
        """`amount` of `kind` on `victim` from `by`. A pet takes a monster's number (measured on the reference pet
        `ref`, default the scenario's) through its own mitigation (DTYPE, or `dtype`; sim/pets.taken_factor). `src`: the
        type a tick with no `by` came from (a stacked bleed's caster), for player_damage_kind ('bleed: barbed prowler')."""
        if not victim.alive or victim.ghost or amount <= 0 or victim.spec.get("flags", 0) & FLAG_BLESSED:
            return                           # a blessed one: no hit lands (live: the pets on it 15 s, no fight)
        if self.wl is not None and self.wl["_bonus"] and by is not None and by.kind in ("player", "pet"):
            amount *= 1 + self.wl["_bonus"]  # a Winterlands gift's damage bonus, for the rest of the session
        if by is not None and by.kind in ("player", "pet") and self.penalty:
            amount = 1                       # Stationary Penalty: our and our followers' damage is 1
        if victim.discord_until > self.t and by is not None and by.kind != "monster":
            amount *= 1 + self.sc["bard"]["discord_taken"]
        if victim.susceptible and by is not None:
            # a combustive zoa's scorch: 'you become more susceptible to damage from them', a share a stack on what the
            # zoas do to it, every stack's time refreshed by the next scorch (docs/NOTES.md "Tidal Tomb: the zoas'
            # lightning, the scorch's susceptibility, the shooters' hits")
            victim.susceptible = [s for s in victim.susceptible if s[0] > self.t]
            amount *= 1 + sum(v for _, v, keys in victim.susceptible if by.key in keys or "*" in keys)
        if victim.crippled and kind in ("poison", "disease"):
            amount *= 1 + self._cripple(victim)
        if victim.kind == "monster" and by is not None and by.kind in ("player", "pet") and self.links["damage_to_barded"] \
                and (victim.discord_until > self.t or victim.calm_until > self.t or victim.provoke):
            amount *= 1 + self.links["damage_to_barded"]   # the chain's Damage to Barded Creatures
        if by is not None and by.provoke and victim.kind == "monster":
            amount *= self.sc["bard"].get("provoke_x", 1.0)
        if by is not None and by.discord_until > self.t:
            # `discord_dealt_pets` {type: share}: what a discord takes off a type's numbers on a pet where live shows another
            # than the wiki's (Tidal Tomb level 3's: nothing)
            bard = self.sc["bard"]
            amount *= 1 - (bard.get("discord_dealt_pets", {}).get(by.key, bard["discord_dealt"]) if victim.kind == "pet"
                           else bard["discord_dealt"])
        if victim.kind in ("player", "pet") and (by is None or by.kind == "monster") \
                and (song_pets or victim.kind == "player") and kind not in UNPREVENTABLE:
            amount *= 1 - self.song("discord")      # also on bleeds and area hits (patch 2022-08-26)
        if by is not None and by.kind == "monster" and by.cripple_until > self.t:
            amount *= 1 - by.cripple                 # a pet's Soak on it
        if victim.kind == "pet":
            f = pet_rules.taken_factor(victim.spec, self._pet_ctx(victim, by), dtype or DTYPE.get(kind, "true"), self.rng,
                                       self.sc["pet_ref"][pet_rules.ref_key(ref)],
                                       by is not None and by.target == victim.serial)
            if f <= 0:
                return                               # Tolerance: the tick ignored
            amount *= f
        elif victim.kind == "player" and kind not in UNPREVENTABLE:
            # the Healer's Codex on Logan as his own patient, and the chain's damage resistances
            lk = self.links
            typed = {"physical": lk["physical_damage_resistance"], "spell": lk["spell_damage_resistance"]}
            amount *= 1 - self._patient_dr(victim) - lk["damage_resistance"] - typed.get(DTYPE.get(kind), 0.0)
        if victim.kind == "monster" and by is not None and by.kind in ("player", "pet"):
            amount *= 1 + self.song("provoke")
        if victim.kind == "monster" and by is not None and by.kind != "monster" and victim.spec.get("size_per_player"):
            self._size_up(victim, by)
        if victim.kind == "red" and by is not None and by.kind == "pet":
            amount = self._pet_pvp_cap(by, victim, amount, kind)
            if amount <= 0:
                return
            if HOB_BY_PETS:
                self.hob_until = max(self.hob_until, self.t + HOB_S)
        n = max(1, int(round(amount)))
        victim.hits -= n
        self._ev("hurt", v=victim.serial, by=by.serial if by is not None else None, n=n, kind=kind, h=int(victim.hits))
        victim.last_hurt_t = self.t
        if victim.kind == "pet" and by is not None and by.kind == "monster":
            victim.hurt_by[by.serial] = self.t       # Cornered, Aggression
        if victim.calm_until > self.t and by is not None and by.kind == "pet" and kind == "melee" \
                and self.rng.random() < self.sc["bard"].get("peace_struck_break", 0.0):
            victim.calm_until = 0.0                  # pacified and struck: back at its target, no Barding Break of its own
        if by is not None:
            victim.damage_by[by.serial] = victim.damage_by.get(by.serial, 0) + n
            if victim.kind == "monster":
                w = by.spec.get("threat_x", 1.0) if by.kind == "pet" else 1.0
                if by.marks:
                    # a lighthouse shellpod's Glowmark on the attacker: the buff's 'Draws Additional Aggro', 25 % a stack
                    # (no effect measurable in the captures: the tank held anyway)
                    by.marks = [k for k in by.marks if k[0] > self.t]
                    w *= 1.0 + sum(v for _, v in by.marks)
                victim.threat[by.serial] = victim.threat.get(by.serial, 0) + n * w
                self.metrics["team_damage"] += n if by.kind in ("player", "pet") else 0
        if victim.kind == "player" and self._on_level():
            self.metrics["player_damage_taken"] += n
            self.count("player_damage_by", by.key if by is not None else kind, n)
            self.count("player_damage_kind", f"{kind}: {by.key}" if by is not None   # 'charge: bullvore'
                       else f"{kind}: {src}" if src else kind, n)
            self.level_hits.append((self.t, by.key if by is not None else kind, n))
        elif victim.kind == "player":
            self.count("player_damage_off", self._transit(), n)
            what = by.key if by is not None else src
            self.count("player_damage_off_kind", f"{self._transit()}: {kind}" + (f": {what}" if what else ""), n)
        if victim.kind == "player":
            self.player_log.append((self.t, by.key if by is not None else kind, n, int(victim.hits), kind,
                                    cheb(by.pos, victim.pos) if by is not None else None,
                                    by.target == victim.serial if by is not None else None))
            self.player_log = [e for e in self.player_log if self.t - e[0] <= 15.0]
        elif victim.kind == "pet":
            self._pet_log(victim, by.key if by is not None else kind, n)
            if self._on_level():
                self.count("pet_damage_taken", victim.name, n)
                self.count("pet_damage_by", by.key if by is not None else kind, n)
        elif victim.kind == "monster" and by is not None and by.kind == "pet" and self._on_level():
            self.count("pet_damage_dealt", by.name, n)   # its hits, Spellburn, abilities (not its disease's ticks)
        if victim.kind not in OTHERS + ("red",) and (by is None or by.kind not in OTHERS):
            self._overhead(victim, f"-{n}")      # live: no "-N" over another player's fight (20261019_095934 10:11)
        if victim.kind == "player":
            self.send(P.hits(victim.serial, max(0, int(victim.hits)), int(victim.hits_max)))
            if self.paralyzed_until:
                self._unparalyze()               # damage breaks a paralyze (live 10:35:06.66 -> 10.12)
            if by is not None and by.kind == "red":
                self.pvp_t = self.t
                if self.recall_at is not None:   # a player's hit breaks our cast (SPELL_INTERRUPTS.md: 3 of 3)
                    e = self.t - (self.recall_start_t or self.t)
                    self.recall_at = None
                    self.cast_recover_until = self.t + max(0.2, 1 - math.sqrt(max(0.0, e) / 2.0))
                    self.send(P.cliloc(DISTURB_CLILOC))
                    self.reds.m["disturbed_recalls"] += 1
        elif victim.serial in self.viewing:
            self.send(P.hits(victim.serial, victim.pct(), 100))
        if victim.kind == "red" and victim.rs.get("cast") is not None:
            victim.rs["cast"] = None                 # a hit disturbs its cast (RunUO Spell.OnCasterHurt)
            victim.rs["cast_ready"] = self.t + 0.5
        if victim.kind == "red" and any(p.serial in victim.damage_by for p in self.pets()):
            # under our pets ('All Kill' in a blocked flight): his potion and Greater Heal, a flight when low, and dead
            # at 0 (sim/reds.py; live one red of ~50 appearances died); a monster's hits alone as before
            if victim.hits <= 0:
                self.reds.died(victim, by)
            else:
                self.reds.hurt(victim)
        elif victim.kind in OTHERS + ("red",):
            if victim.hits < victim.hits_max * 0.25:
                victim.hits = victim.hits_max    # they heal themselves and never die here [INFERENCE]
        elif victim.hits <= 0:
            self.die(victim, by)
        elif victim.kind == "monster" and by is not None and by.kind in ("player", "pet") + OTHERS:
            sp = next((s for s in victim.spec.get("specials", []) if s["kind"] == "dematerialize"), None)
            if sp is not None and not victim.hidden_until and self.t >= victim.cd.get("dematerialize", 0.0):
                self._dematerialize(victim, sp)
            for sp in victim.spec.get("specials", []):
                if sp["kind"] == "dismount" and not victim.dismounted \
                        and victim.hits <= sp["at_hits"] * victim.hits_max:
                    self._dismount(victim, sp)
                elif sp["kind"] == "burst" and sp.get("on_hurt") and not victim.hidden_until:
                    self._on_hurt_burst(victim, sp)

    def heal(self, m: Mob, amount: float, source: str = ""):
        if not m.alive or m.ghost:
            return
        if m.kind in ("player", "pet"):
            amount *= 1 + self.song("peace")
        if m.kind == "player":
            amount *= 1 + self.links["healing_received"]   # the chain's Healing Received
        if m.kind == "pet":
            amount *= pet_rules.heal_mult(m.spec)   # the bestiary's healing perks (Mending, Swarm, Menagerie)
        if m.festering and source != "devour":
            # a biolumen shellpod's Festering Wound: the buff's 5 % a stack (the captures can't size it: the gravebug's
            # devour heals looked uncut, the vet's 0.93 +/- 0.04 under ~3.3 stacks; docs/NOTES.md)
            m.festering = [f for f in m.festering if f[0] > self.t]
            amount *= max(0.0, 1.0 - sum(v for _, v in m.festering))
        n = int(round(min(amount, m.hits_max - m.hits)))
        m.hits += n
        if m.kind == "pet" and n > 0:
            self._pet_log(m, source or "other", -n)
        elif m.kind == "player" and n > 0:
            self.player_log.append((self.t, source or "other", -n, int(m.hits), "heal", None, None))
        self._ev("heal", m=m.serial, n=n, h=int(m.hits))
        self._overhead(m, f"+{n}")
        if m.kind == "player":
            self.send(P.hits(m.serial, int(m.hits), int(m.hits_max)))
        elif m.serial in self.viewing:
            self.send(P.hits(m.serial, m.pct(), 100))

    def _pet_log(self, m: Mob, source: str, n: int):
        """A pet's hurt (`n` > 0) or heal (`n` < 0) and our distance from it, kept 15 s for its death's readout (die)."""
        log = self.pet_logs.setdefault(m.serial, [])
        log.append((self.t, source, n, cheb(m.pos, self.player.pos)))
        while self.t - log[0][0] > 15.0:
            log.pop(0)

    def intent(self, kind: str | None, text: str):
        """The runner's intent (SimLink.intent), kept 15 s for a pet death's readout (die)."""
        self.intent_log.append((self.t, kind, text))
        while self.t - self.intent_log[0][0] > 15.0:
            self.intent_log.popleft()

    def die(self, m: Mob, by: Mob | None):
        self._ev("die", m=m.serial, by=by.serial if by is not None else None)
        self._cancel_cast(m, "gone")
        m.diseases, m.pressure, m.backlash, m.bleed_stacks, m.festering, m.marks = [], None, [], [], [], []
        m.susceptible, m.crippled, m.pet_poisons = [], [], []
        if m.kind == "player":
            m.hits, m.ghost = 0, True
            self.metrics["deaths"] += 1
            if self.wl is not None:
                self.wl["deaths"] += 1
            # its readout: who hurt him with what in the last 15 s (each hit: seconds before the death, source, kind,
            # damage (a heal < 0), hits after, his distance to the hitter, whether he was the hitter's target),
            # `bystander_15s` the damage of hits aimed at another of ours (a pet on his tile or beside him), the
            # monsters on our side then, the pets, what the runner said it was doing (SimLink.intent)
            by_src, healed, beside = {}, {}, {}
            for _, k, n, _h, _kind, _d, aimed in self.player_log:
                d = by_src if n > 0 else healed
                d[k] = d.get(k, 0) + abs(n)
                if n > 0 and aimed is False:
                    beside[k] = beside.get(k, 0) + n
            doing = {}
            for t, kind, _ in self.intent_log:
                if self.t - t <= 15.0:
                    doing[kind] = doing.get(kind, 0) + 1
            team = {o.serial for o in self.team()}
            self.metrics.setdefault("death_causes", []).append(
                {"t": round(self.t, 1), "at": list(m.pos), "last_15s": by_src, "healed_15s": healed,
                 "bystander_15s": beside,
                 "from_hits": max((h + n for _, _, n, h, _k, _d, _a in self.player_log if n > 0), default=0),
                 "hits": [[round(t - self.t, 1), k, kind, n, h, d, a] for t, k, n, h, kind, d, a in self.player_log],
                 "fighting": sorted([o.key, cheb(o.pos, m.pos), o.target == m.serial, self.can_see(o, m)]
                                    for o in self.mobs.values() if o.kind == "monster" and o.alive and o.target in team
                                    and cheb(o.pos, m.pos) <= 14),
                 "pets": {p.name: "dead" if p.ghost else [p.pct(), cheb(p.pos, m.pos)] for p in self.pets()},
                 "doing_15s": doing,
                 "intents": [[round(t - self.t, 1), kind, text] for t, kind, text in list(self.intent_log)[-12:]]})
            # live (capture 20261129_120128): the ghost's body, hits 0, mana 0; the death gates in view come with it
            m.mana, self.res_offer, self.pet_res_offer = 0, None, None
            self._player_corpse()
            self.send(P.hits(m.serial, 0, int(m.hits_max)), P.mana(m.serial, 0, m.mana_max),
                      P.mobile(m.serial, GHOST_BODY, m.x, m.y, m.z, noto=1, d=m.d))
            self._view()
            return
        if m.kind == "pet":
            m.hits, m.ghost, m.target, m.mode = 0, True, None, "follow"
            m.hurt_by, m.dom, m.surge_until, m.swoop_until, m.shield_until = {}, {}, 0.0, 0.0, 0.0
            # its readout: who hurt it and what healed it in the last 15 s, where it and we stood (and our distance at each
            # hit), whether the vet supplies reached it, who fought it, the other pets, what the runner said it was doing
            # (SimLink.intent)
            log = [e for e in self.pet_logs.pop(m.serial, []) if self.t - e[0] <= 15.0]
            hurt, healed = {}, {}
            for _, k, n, _d in log:
                d = hurt if n > 0 else healed
                d[k] = d.get(k, 0) + abs(n)
            dists = [d for _, _, n, d in log if n > 0]
            doing = {}
            for t, kind, _ in self.intent_log:
                if self.t - t <= 15.0:
                    doing[kind] = doing.get(kind, 0) + 1
            pl = self.player
            self.metrics["pet_deaths"].append({
                "t": round(self.t, 1), "pet": m.name, "at": list(m.pos), "logan_at": list(pl.pos),
                "dist": cheb(m.pos, pl.pos), "vet_reach": cheb(m.pos, pl.pos) <= self.sc["vet"]["range"],
                "dist_hit": [min(dists), max(dists)] if dists else None,
                "last_15s": hurt, "healed_15s": healed,
                "fighting": sorted(o.key for o in self.mobs.values() if o.target == m.serial and o.alive),
                "pets": {p.name: "dead" if p.ghost else [p.pct(), cheb(p.pos, pl.pos)] for p in self.pets() if p is not m},
                "doing_15s": doing, "doing": self.intent_log[-1][2] if self.intent_log else None})
            if m.serial in self.viewing:
                self.send(P.hits(m.serial, 0, 100), P.pet_dead(m.serial))
            for o in self.mobs.values():
                if o.target == m.serial:
                    o.target = None
                o.threat.pop(m.serial, None)
            return
        m.alive = False
        corpse = self._item_serial()
        ours = sum(v for s, v in m.damage_by.items() if s in {t.serial for t in self.team()} or
                   (s in self.mobs and self.mobs[s].kind == "pet"))
        noto = 3 if ours * 2 >= sum(m.damage_by.values()) else 1
        theirs = sum(v for s, v in m.damage_by.items() if s in self.other_serials)   # another player's, here or gone
        others = noto == 1 and theirs > ours
        allies = sum(v for s, v in m.damage_by.items() if s in self.mobs and self.mobs[s].kind in OTHERS
                     and self.mobs[s].noto == 2)
        ally = others and allies * 2 >= theirs     # an ally's kill: grey to us, the open allowed (add_other `noto`)
        if ally:
            noto, others = 3, False
        self.items[corpse] = {"kind": "corpse", "x": m.x, "y": m.y, "z": m.z, "body": m.body, "owner": m.serial,
                              "name": f"{m.name} corpse", "noto": noto, "t": self.t, "others": others, "ally": ally}
        lo, hi = m.spec.get("gold", [0, 0])
        gold = round(self.rng.randint(int(lo), int(hi)) * (1 + self.links["gold_drop"])) if hi else 0
        if gold:
            g = self._item_serial()
            self.items[g] = {"graphic": combat.GOLD_GRAPHIC, "amount": gold, "container": corpse, "kind": "gold"}
        self._loot(corpse, m)
        if not others and not ally:
            # mastery-chain XP: the creature's gold value x our damage share (docs/NOTES.md "Experience"), looted or not
            self.metrics["xp"] = self.metrics.get("xp", 0) + round(gold * ours / max(1, sum(m.damage_by.values())))
        if m.serial in self.viewing:
            self.send(P.display_death(m.serial, corpse), P.delete(m.serial))
        self.viewing.discard(m.serial)
        if not others or cheb(m.pos, self.player.pos) <= VIEW:   # another's kill out of view: `_view` shows it later
            self.viewing_items.add(corpse)
            self.send(P.ground_item(corpse, combat.CORPSE_GRAPHIC, m.body, m.x, m.y, m.z),
                      P.corpse_flags(corpse, m.serial, f"{m.name} corpse", noto))
        if self.wl is not None and m.expires is None and ours > 0:
            self._wl_kill(m, ours, theirs, others)
        if others or ally:
            self.count("others_kills")                   # another player's kill: blue to us, not ours
            if cheb(m.pos, self.player.pos) <= VIEW and not self.player.ghost:
                self.count("others_kills_in_view")
        elif m.expires is None:                       # a transfixed copy is no kill (kills_by still shows it)
            self.metrics["kills"] += 1
            if not m.barded:
                self.count("kills_unbarded")             # ours with no bard skill at it (run.py summaries)
            # (kind, its first fight with us, our first bard skill at it, its death, its serial): run.py's bard_latency
            self.metrics.setdefault("bard_lat", []).append((m.key, m.aggro_t, m.bard_t, round(self.t, 2), m.serial))
            if self.essence is not None and self.essence["charges"] > 0:
                self.essence["charges"] = max(0.0, self.essence["charges"] - self.essence["per_kill"])
                if not self.essence["charges"]:
                    self._sys("Your aspect items revert to normal (no arcane essence remaining).")
        self.count("kills_by", m.key)
        self.metrics["fights"].append({"key": m.key, "t": round(self.t, 1), "hits": m.hits_max,
                                       "damage_by": {self.mobs[s].name if s in self.mobs else hex(s): v
                                                     for s, v in m.damage_by.items()}})
        for o in self.mobs.values():
            if o.target == m.serial:
                o.target = None
            if o.kill == m.serial:
                o.kill, o.mode = None, "follow"     # "All Kill": back to the owner after the kill
            if o.provoke and o.provoke[0] == m.serial:
                o.provoke = None
        for sp in m.spec.get("specials", []):
            if sp["kind"] == "death_brood":
                # an apophite spirit's spirit asps (patch 2020-11-21, knowledge #7925): `count` on free tiles beside it,
                # on its target, gone `lifetime_s` later with no loot (not a kill: `expires`)
                for _ in range(sp["count"]):
                    self._emerge(m, sp)
            elif sp["kind"] == "death_pool":
                self._death_pool(m, sp)
        # a boss's summons die with it (Marinerbane's deep dwellers: 43 of the 51 seen alive in its room died in the
        # boss's death tick over three kills, nothing came for the other 8; docs/NOTES.md "Tidal Tomb: Marinerbane's room")
        for o in [o for o in self.mobs.values() if o.alive and o.kind == "monster" and o.spec.get("with_summoner")
                  and o.spec.get("summoner") == m.serial]:
            self.die(o, None)
        if m.spawn is not None:
            lo_s, hi_s = self._respawn_s(m.spawn)
            self.spawn_due.append((self.t + self.rng.uniform(lo_s, hi_s), m.spawn))
        del self.mobs[m.serial]

    # ------------------------------------------------------------ movement
    def _step_toward(self, m: Mob, goal, radius: int) -> bool:
        """One step of `m` toward within `radius` of goal (x, y): greedy, else an A* route (cached)."""
        if cheb(m.pos, goal) <= radius or m.rooted_until > self.t:
            m.path = []
            return False
        if m.path:
            nxt = m.path.pop(0)
            if not self._blocked(m, nxt[0], nxt[1]) and cheb(nxt, m.pos) == 1:
                self._place(m, nxt)
                return True
            m.path = []
        here = cheb(m.pos, goal)
        best = None
        for d in TELEPORT_DIRS:
            to = self.walk.can_walk(m.x, m.y, m.z, d)
            if to is None or self._blocked(m, to[0], to[1]):
                continue
            score = (cheb(to, goal), math.hypot(to[0] - goal[0], to[1] - goal[1]))
            if best is None or score < best[0]:
                best = (score, to, d)
        if best is not None and best[0][0] < here:
            self._place(m, best[1], best[2])
            m.stuck = 0
            return True
        m.stuck += 1
        if m.stuck >= 2:
            occ = {(o.x, o.y) for o in self.mobs.values() if o.alive and not o.ghost and o.serial != m.serial
                   and not self._passes(m, o)}
            path = pathfind.plan(self.walk, m.pos, nav.within(goal, radius), occupied=occ - {tuple(goal[:2])},
                                 max_expand=4000, max_steps=40)
            m.stuck = 0
            if path and len(path) > 1:
                m.path = [tuple(p) for p in path[2:]]
                self._place(m, tuple(path[1]))
                return True
        return False

    @staticmethod
    def _passes(m: Mob, o: Mob) -> bool:
        """`m` walks through `o`: our pets through each other and us. Live (capture 20261012_210013, 1,300 s with both
        pets in view) GraveRobber and AlaFlambe stood on one tile 54 % of the time and a pet on Logan's 25 %; before
        2026-10-28 they blocked each other here, and on the Ossuary's one-wide ramp (5889, 1321-1329) the phoenix waited
        behind the gravebug behind Logan until the walk in gave up (6 of 8 runs)."""
        return m.kind == "pet" and o.kind in ("pet", "player")

    def _blocked(self, m: Mob, x, y) -> bool:
        return any(o.alive and not o.ghost and o.x == x and o.y == y and o.serial != m.serial and not self._passes(m, o)
                   for o in self.mobs.values())

    def _place(self, m: Mob, to, d=None):
        m.d = tile_dir(m.pos, to) if d is None else d
        m.x, m.y, m.z = to[0], to[1], to[2]
        self._moved(m)

    def _teleport(self, m: Mob, to):
        old = m.pos
        m.x, m.y = to[0], to[1]
        m.z = self.stand_z(to[0], to[1], to[2] if len(to) > 2 else 0)
        m.path = []
        if m.kind == "player":
            self.send(P.mobile(m.serial, GHOST_BODY if m.ghost else m.body, m.x, m.y, m.z, noto=1, d=m.d))
        self._view()
        if m.kind == "player":
            self._healer_offers(old)

    # ------------------------------------------------------------ the world's clock
    def run_until(self, t: float):
        while self.t + TICK_S <= t + 1e-9:
            self.t += TICK_S
            self._tick()

    def _tick(self):
        t = self.t
        if self.doomed is not None and not self.player.ghost:
            dt, tile, r, with_pets = self.doomed
            if (dt is not None and t >= dt) or (tile is not None and cheb(self.player.pos, tile) <= r):
                self.doomed = None
                for m in [p for p in self.pets() if with_pets and p.alive and not p.ghost] + [self.player]:
                    self.die(m, None)
        if self.recall_at and t >= self.recall_at[0]:
            _, dest = self.recall_at
            self.recall_at = None
            pl = self.player
            if not pl.ghost:                     # died during the cast: no arrival
                pl.mana = max(0, pl.mana - RECALL_MANA)   # spent at the cast's end (RunUO CheckSequence)
                self.send(P.mana(pl.serial, pl.mana, pl.mana_max))
                self._land(dest)
        if self.vet_end and t >= self.vet_end:
            self._vet_finish()
        if self.heals_due and any(h[0] <= t for h in self.heals_due):
            due = [h for h in self.heals_due if h[0] <= t]
            self.heals_due = [h for h in self.heals_due if h[0] > t]
            for _, m, amount, source in due:
                self.heal(m, amount, source)
        if self.rope_landing and t >= self.rope_landing[0]:
            _, to = self.rope_landing
            self.rope_landing = None
            self._rope_land(to)
        for due, i in [x for x in self.spawn_due if x[0] <= t]:
            self.spawn_due.remove((due, i))
            self._spawn(i, respawn=True)
        for s, it in list(self.items.items()):
            if it.get("kind") == "corpse" and t - it["t"] > it.get("decay_s", CORPSE_DECAY_S):
                self._remove_corpse(s)
            elif it.get("kind") in ("fire", "bubble", "wall", "mud", "pool", "mixture", "spikes", "art", "gift") \
                    and t >= it["until"]:
                del self.items[s]
                if it["kind"] == "pool" and not any(o.get("kind") == "pool" and (o["x"], o["y"]) == (it["x"], it["y"])
                                                    for o in self.items.values()):
                    self.pool_tiles.pop((it["x"], it["y"]), None)       # no later pool lies on the tile
                if s in self.viewing_items or it["kind"] == "wall":
                    # a wall out of our view stays in the client model to its 24-tile prune (the simulator sends no
                    # 0xC8; live the client dropped the field at 19 tiles): gone with it, not kept stale
                    self.viewing_items.discard(s)
                    self.send(P.delete(s))
                if it["kind"] == "bubble":
                    self._bubble_pop(it)
                elif it["kind"] == "wall":
                    self._wall_ground()
        if self.trap_due:
            self._trap_due()
        if self.blood:
            self._blood_due()
        if self.bubble_throws:
            for b in [b for b in self.bubble_throws if b[0] <= t]:
                self.bubble_throws.remove(b)
                self._bubble_land(*b[1:])
        if self.mixture_due:
            for b in [b for b in self.mixture_due if b[0] <= t]:
                self.mixture_due.remove(b)
                (self._mixture_land if b[4] == "land" else self._mixture_ignite)(*b[1:4])
        if not self.penalty and t - self.last_step_t >= PENALTY_STILL_S:
            self._apply_penalty()
        if self.player.held_until and t >= self.player.held_until:
            self.player.held_until = 0.0
            self._sys(HELD_END_TEXT)
        if self.player.rooted_until and t >= self.player.rooted_until and self.player.knock is None:
            self.player.rooted_until = 0.0
            self.send(P.buff_remove(self.player.serial, self.player.root_icon))
            self.player.root_icon = ENTANGLE_ICON
        for o in [o for o in self.team() if o.knock is not None and t >= o.knock["next"] - 1e-6]:
            self._knock_step(o)
        if self.hamstrung_until and t >= self.hamstrung_until:
            self.hamstrung_until = 0.0
            pl = self.player
            if not pl.ghost:
                pl.stam = max(pl.stam, self.stam_before or 0)
                self._sys("You are no longer hamstrung.")
                self.send(P.buff_remove(pl.serial, HAMSTRING_ICON), P.stam(pl.serial, pl.stam, pl.stam_max))
        if self.paralyzed_until and t >= self.paralyzed_until:
            self._unparalyze()
        self.reds.tick()
        self._oxygen()
        if self.event is not None:
            self._wl_tick()
        pl = self.player
        near_others = []
        if self.others_on:
            if self.next_other_t is not None and t >= self.next_other_t:
                self._other_arrive()
                self.next_other_t = t + self.orng.expovariate(self.crowd["arrive_per_h"] / 3600.0)
            near_others = [(o.x, o.y) for k in OTHERS for o in self.mobs.of(k).values()]
        near_others += [(o.x, o.y) for o in self.mobs.of("red").values() if not o.hidden_until]
        if self.delayed:
            due = [b for b in self.delayed if b[0] <= t + 1e-6]       # a hit due this tick lands on it
            if due:
                self.delayed = [b for b in self.delayed if b[0] > t + 1e-6]
                for _due, ms, sp, ts in due:
                    m = self.mobs.get(ms)
                    if m is not None and m.alive and sp.get("dig") and m.dig_land is not None:
                        self._dig_up(m)                                   # up on its landing tile, the hit with it
                    if m is not None and m.alive and not m.hidden_until and (m.calm_until <= t or sp.get("while_calm")):
                        if isinstance(ts, tuple) and ts[0] == "aim":
                            # an `aim_s` one's throw: onto the tile its target stands on now, if still in its reach
                            # (landing within this tick: at once)
                            on = self._burst_target(m, sp, self.mobs.get(ts[1]))
                            land = None if on is None else _due + sp.get("flight_tile_s", 0.0) * cheb(m.pos, on.pos)
                            if land is not None and land <= t + 1e-6:
                                self._burst(m, sp, at=((on.x, on.y),))
                            elif land is not None:
                                self.delayed.append((land, ms, sp, ((on.x, on.y),)))
                        elif isinstance(ts, tuple):
                            self._burst(m, sp, at=ts)                     # a telegraphed one: on its named tiles
                        else:
                            self._burst(m, sp, self.mobs.get(ts))
        if self.rolls:
            self._roll_step()
        if self.fx_due:
            due = [f for f in self.fx_due if f[0] <= t + 1e-6]
            if due:
                self.fx_due = [f for f in self.fx_due if f[0] > t + 1e-6]
                for _due, ms, pkts in due:
                    if ms in self.viewing:
                        for pkt in pkts:
                            self.send(pkt)
        if self.art_due:
            due = [a for a in self.art_due if a[0] <= t + 1e-6]
            if due:
                self.art_due = [a for a in self.art_due if a[0] > t + 1e-6]
                for _due, sp, tiles, land in due:
                    self._burst_art(sp, tiles, until=land)
        if self.boss_due:
            due = [b for b in self.boss_due if b[0] <= t + 1e-6]
            if due:
                self.boss_due = [b for b in self.boss_due if b[0] > t + 1e-6]
                for b in due:
                    self._boss_due(*b[1:])
        if self.flights:
            landed = [f for f in self.flights if f[0] <= t]
            if landed:
                self.flights = [f for f in self.flights if f[0] > t]
                for f in landed:
                    self._impact(f)
        far = 2 * VIEW
        for m in list(self.mobs.values()):
            if m.kind == "monster" and m.target is None and not (
                    m.poison_until or m.pressure is not None or m.bleed_until or m.bleed_stacks or m.diseases
                    or m.pet_poisons or m.calm_until or m.provoke or m.hex_until):
                # nothing for _effects (each of its branches needs one of these), and _monster runs only on a
                # monster with a target, within 2 * VIEW of us or within 14 of another player
                dx, dy = m.x - pl.x, m.y - pl.y
                if dx > far or dx < -far or dy > far or dy < -far:
                    mx, my = m.x, m.y
                    for ox, oy in near_others:
                        if -14 <= ox - mx <= 14 and -14 <= oy - my <= 14:
                            break
                    else:
                        continue
            if m.serial not in self.mobs:
                continue
            self._effects(m)
            if m.kind == "monster" and m.alive:
                if cheb(m.pos, pl.pos) <= 2 * VIEW or m.target is not None \
                        or any(cheb(o, m.pos) <= 14 for o in near_others):
                    self._monster(m)
                    if m.target is not None and m.target in self.mobs and self.mobs[m.target].kind == "red" \
                            and not pl.ghost and cheb(m.pos, pl.pos) <= VIEW:
                        self.reds.m["monster_on_red_s"] += TICK_S      # live: in our view, a monster on a red was rare
            elif m.kind == "pet":
                self._pet(m)
            elif m.kind == "other":
                self._other(m)
            elif m.kind == "otherpet":
                self._other_pet(m)
            elif m.kind == "red":
                self.reds.act(m)
        if self.others_on and int(round(t / TICK_S)) % 10 == 0:
            if self.crowds:
                self._crowd_level()
            self._others_sample()
        if self.unseen_on and int(round(t / TICK_S)) % 10 == 0:
            self._unseen_tick()
        if self.eerie_on:
            self._eerie_tick()
        if not pl.ghost and not self._on_level():
            self.count("off_s", self._transit(), TICK_S)
        if not pl.ghost and self._on_level():
            self.metrics["hunt_s"] += TICK_S
            for name, b in (self.sc.get("places") or {}).items():
                if b[0] <= pl.x <= b[2] and b[1] <= pl.y <= b[3]:
                    ps = self.metrics.setdefault("place_s", {})
                    ps[name] = ps.get(name, 0.0) + TICK_S
            if pl.stam < pl.stam_max:
                self.metrics["stam_below_s"] += TICK_S      # live 22 % of the time on the level (shove_scan)
            # the bard skills' reach on the fight: monster-seconds on us or a pet, and of those the ones not discorded and
            # the ones under no bard effect at all (docs/SIM.md "Discord or provoke first")
            team = {o.serial for o in self.team()}
            for o in self.mobs.values():
                if o.target is not None and o.kind == "monster" and o.alive and o.target in team:
                    mt = self.metrics
                    mt["on_us_s"] = mt.get("on_us_s", 0.0) + TICK_S
                    if o.aggro_t is None:
                        o.aggro_t = round(t, 2)
                    if o.discord_until <= t:
                        mt["on_us_undiscorded_s"] = mt.get("on_us_undiscorded_s", 0.0) + TICK_S
                        if o.calm_until <= t and not o.provoke:
                            mt["on_us_unbarded_s"] = mt.get("on_us_unbarded_s", 0.0) + TICK_S
        if not pl.ghost and t - pl.last_hurt_t > 10 and pl.hits < pl.hits_max and int(t / TICK_S) % int(REGEN_S / TICK_S) == 0:
            pl.hits += 1
            self.send(P.hits(pl.serial, int(pl.hits), int(pl.hits_max)))
        if pl.ghost or pl.stam >= pl.stam_max or self.hamstrung_until > t:
            self.stam_next = None
        elif self.stam_next is None:
            self.stam_next = t + STAM_REGEN_S
        elif t >= self.stam_next:
            pl.stam += 1
            self.stam_next = None if pl.stam >= pl.stam_max else self.stam_next + STAM_REGEN_S
            self.send(P.stam(pl.serial, pl.stam, pl.stam_max))
        if pl.ghost or pl.mana >= pl.mana_max:
            self.mana_next = None
        elif self.mana_next is None:
            self.mana_next = t + MANA_REGEN_S
        elif t >= self.mana_next:
            pl.mana += 1
            self.mana_next = None if pl.mana >= pl.mana_max else self.mana_next + MANA_REGEN_S
            self.send(P.mana(pl.serial, pl.mana, pl.mana_max))
        if self.trace is not None:
            self.trace.tick(self)

    def _underwater(self, m: Mob) -> bool:
        return any(b[0] <= m.x <= b[2] and b[1] <= m.y <= b[3] for b in (self.sc.get("oxygen") or {}).get("underwater", ()))

    def _oxygen(self):
        """Tidal Tomb's oxygen (scenario `oxygen`, knowledge #4641-4645, the live numbers in its note): our time under
        water (its levels 2+) adds up and a step out of it refills it; from a stage's `after_s` on, every `every_s`, we
        lose `player` hits and each pet `pet_pct` of its max, never below `above` of the max (unpreventable: no song
        cuts it), with the stage's `text` to us on each hit on us. A Recovery Dolphin (`dolphins`) refills it on its
        tick every `dolphin_every_s` when we stand within `dolphin_r` of it, with the live line "Your oxygen is
        refilled.". The live 'Oxygen' gump goes out every `gump.every_s` under water (_oxygen_gump); the buff icons
        aren't sent."""
        ox = self.sc.get("oxygen")
        if not ox:
            return
        pl = self.player
        if pl.ghost or not self._underwater(pl):
            self.under_s, self.oxygen_due, self.oxygen_warned = 0.0, None, set()
            return
        if ox.get("dolphins"):
            if self.dolphin_due is None:
                self.dolphin_due = self.t + self.rng.uniform(0.0, ox["dolphin_every_s"])   # its phase: unknown
            if self.t >= self.dolphin_due:
                self.dolphin_due = self._due(self.dolphin_due, ox["dolphin_every_s"])
                if any(cheb(pl.pos, tuple(d["at"][:2])) <= ox["dolphin_r"] for d in ox["dolphins"]):
                    self.under_s, self.oxygen_due, self.oxygen_warned = 0.0, None, set()
                    self.count("dolphin_refills")
                    self._sys(TEXT_OXYGEN_REFILLED)
                    self._oxygen_gump(ox)
                    return
        self.under_s += TICK_S
        self.count("underwater_s", n=TICK_S)
        self._oxygen_gump(ox)
        for s in ox["stages"]:
            # live the stage's warning came 6 s (one hit's gap) before its first hit (session 192: +24.1 s, +30.1 s)
            if s.get("warn") and s["name"] not in self.oxygen_warned and self.under_s >= s["after_s"] - ox["every_s"]:
                self.oxygen_warned.add(s["name"])
                self._sys(s["warn"])
        stage = next((s for s in reversed(ox["stages"]) if self.under_s >= s["after_s"]), None)
        if stage is None:
            return
        if self.oxygen_due is None:
            self.oxygen_due = self.t        # live the first hit came with the bar's last step (2026-10-24 20:04:23)
        if self.t < self.oxygen_due:
            return
        self.oxygen_due = self._due(self.oxygen_due, ox["every_s"])
        # a hit never takes one below the stage's floor (live: Logan -5 x8 then -2, a tidal mantis -32 x5, -7, -1 x3)
        floor = stage["above"] * pl.hits_max
        if pl.hits > floor:
            n = min(stage["player"], pl.hits - floor)
            self.hurt(pl, n, None, "oxygen")
            self.count("oxygen_damage", "player", max(1, round(n)))
            if stage.get("text"):
                self._sys(stage["text"])
        for p in self.pets():
            floor = stage["above"] * p.hits_max
            if p.alive and not p.ghost and p.hits > floor:
                n = min(stage["pet_pct"] * p.hits_max, p.hits - floor)
                self.hurt(p, n, None, "oxygen")
                self.count("oxygen_damage", p.name, max(1, round(n)))

    def _oxygen_gump(self, ox: dict):
        """The server's 'Oxygen' gump every `gump.every_s` under water, the old one closed first, as live (scenario
        `oxygen.gump`): the second bar (y 64) loses its first art `first_step_s` under, then one every `step_s` down to
        `empty`; the first bar (y 50) its first with the deprivation's first hit, then one a `step_s` [INFERENCE: its
        pace]. Read by the runner's oxygen clock."""
        gp = ox.get("gump")
        if not gp or (self.oxygen_gump_due is not None and self.t < self.oxygen_gump_due):
            return
        self.oxygen_gump_due = self.t + gp["every_s"]
        steps = 0 if self.under_s < gp["first_step_s"] else 1 + int((self.under_s - gp["first_step_s"]) // gp["step_s"])
        second = max(gp["empty"], gp["full"] - steps)
        past = self.under_s - ox["stages"][0]["after_s"]
        first = gp["full"] if past < 0 else max(gp["empty"], gp["full"] - 1 - int(past // gp["step_s"]))
        layout = ("{ resizepic 13 13 11571 117 85 }{ checkertrans 16 16 108 77 }{ text 50 26 2655 0 18 0 1 0 0 0 }"
                  f"{{ tilepic 17 39 50284 }}{{ tilepichue 58 50 {first} 2904 }}{{ tilepichue 58 64 {second} 2904 }}")
        self.send(P.close_gump(gp["id"]))
        self.send(P.gump(self.player.serial, gp["id"], layout, ["Oxygen"]))

    def _transit(self) -> str:
        """Off the hunting level: the scenario's `transit` box we stand in (Tidal Tomb's "level 1", "level 2": the walks
        in and out across them), else "elsewhere"; the damage and time there are counted apart (run.py)."""
        pl = self.player
        return next((k for k, b in (self.sc.get("transit") or {}).items()
                     if b[0] <= pl.x <= b[2] and b[1] <= pl.y <= b[3]), "elsewhere")

    def _on_level(self) -> bool:
        """Whether we stand on the hunting level (scenario `area`): the time and the damage counted per hour on it,
        as the live visits are."""
        a, pl = self.sc.get("area"), self.player
        return not a or (a[0] <= pl.x <= a[2] and a[1] <= pl.y <= a[3])

    def _effects(self, m: Mob):
        t = self.t      # a new effect field goes into _tick's skip test too (a monster without one is skipped there)
        if m.poison_until > t and t >= m.poison_next:
            m.poison_next = t + m.spec.get("_poison_every", 2.0)
            self.hurt(m, m.spec.get("_poison_dmg", 4), None, "poison")
        if m.pressure is not None and t >= m.pressure["due"]:
            # all the stacks at once, one number each (live 30.0-30.15 s after the first, n=11; docs/NOTES.md "Pressure")
            hits, m.pressure = m.pressure["hits"], None
            for n in hits:
                if m.alive and not m.ghost:
                    # `damage_pet` as seen live, under his Song of Discordance: not cut by it again
                    self.hurt(m, n, None, "pressure", song_pets=False)
        if m.kind == "player":
            self._poison_flag()
            self._pool_tick(m)
        if m.bleed_until and t >= m.bleed_next:
            self.hurt(m, self.roll(m.bleed[0]), None, "bleed")
            m.bleed_next += m.bleed[1]
            if m.bleed_next > m.bleed_until + 1e-6:
                m.bleed_until = 0.0
                if m.kind == "player":
                    self._sys("You are no longer bleeding.")
        for bs in list(m.bleed_stacks):
            # stacked bleeds (the fish's spins, the buccaneer's): 5 ticks 3.0 s apart each, side by side, no refresh
            if t >= bs[0]:
                self.hurt(m, bs[2], None, bs[4], src=bs[5], song_pets=bs[6])
                bs[0], bs[1] = bs[0] + bs[3], bs[1] - 1
                if bs[1] <= 0 and bs in m.bleed_stacks:
                    m.bleed_stacks.remove(bs)
                    if not m.bleed_stacks and not m.bleed_until and m.kind == "player":
                        self._sys("You are no longer bleeding.")
        for sh in list(m.shocks):
            if m.pos[:2] != sh[2] or not m.alive or m.ghost:
                m.shocks.remove(sh)
            elif t >= sh[0]:
                sh[0], sh[1] = sh[0] + sh[3]["every_s"], sh[1] - 1
                if sh[1] <= 0:
                    m.shocks.remove(sh)
                self.hurt(m, self.roll(sh[3]["damage_player"]), None, "shock")
        for dz in list(m.diseases):
            if t >= dz[0]:
                if len(dz) > 4:
                    self._pet_disease_tick(m, dz[4], dz[2])
                else:
                    self.hurt(m, dz[2], None, "disease")
                dz[0], dz[1] = dz[0] + dz[3], dz[1] - 1
                if dz[1] <= 0 and dz in m.diseases:     # the hit above may have cleared them (a death)
                    m.diseases.remove(dz)
                    if not m.diseases and m.kind == "player":
                        self._sys("You are no longer diseased.")
        for pz in list(m.pet_poisons):
            # a pet's poison: each tick against the monster's poison resistance, a chance to resist it (wiki
            # Poisoning #11286: checked a tick)
            if t >= pz[0]:
                if self.rng.random() >= m.spec.get("poison_resist", 0.0):
                    self.hurt(m, pz[2], None, "poison")
                pz[0], pz[1] = pz[0] + pz[3], pz[1] - 1
                if pz[1] <= 0 and pz in m.pet_poisons:
                    m.pet_poisons.remove(pz)
        if (m.calm_until > t or m.provoke) and int(t / TICK_S) % int(1.0 / TICK_S) == 0:
            diff = m.spec.get("difficulty") or 100
            bx = (self.sc["bard"].get("break_x") or {}).get("provoke" if m.provoke else "peace", 1.0)
            if self.rng.random() < bx * diff / 100.0 / 100.0:     # (difficulty / 100) % per second (patch 2020-04-07)
                if self.rng.random() < self.links["break_ignore"]:
                    self._sys(f"Barding break avoided for {m.name}")     # the chain's Break Ignore (live text)
                    self.count("bard", "break_avoided")
                else:
                    m.calm_until = 0.0
                    m.provoke = None
                    m.immune_until = t + diff / 10.0
                    self._overhead(m, "*Barding Break*")
                    self._act(m, self.sc["bard"]["break_threat"], count=False)
        if m.provoke and m.provoke[1] <= t:
            m.provoke = None
        if m.hex_until and t >= m.hex_until:
            by = self.mobs.get(m.hex_by)
            m.hex, m.hex_until, m.hex_by = 0.0, 0.0, None
            if by is not None and by.alive and not by.ghost:
                self.hurt(m, pet_rules.punishment(by.spec), by, "punishment")   # 0 without the perk: nothing

    # ------------------------------------------------------------ monsters
    def _monster(self, m: Mob):
        t = self.t
        if m.expires is not None and t >= m.expires:
            self._vanish(m)
            return
        if m.dig_land is not None and m.dig_land[0] is not None and t >= m.dig_land[0]:
            # a dig's going under: gone from view (0x1D), unhittable, till its burst brings it up (_dig_up)
            m.dig_land = (None, m.dig_land[1])
            m.hidden_until = float("inf")
            self._cancel_cast(m, "hidden")
            if m.serial in self.viewing:
                self.send(P.delete(m.serial))
                self.viewing.discard(m.serial)
        if m.hidden_until:
            if m.lurk is not None and self._lurk(m):
                m.hidden_until, m.lurk = t, None         # beside its victim: out now, the bite at once
                self.count("lurk_bites", m.key)
            if t < m.hidden_until:
                return
            m.hidden_until, m.next_swing = 0.0, t       # out of stealth: back on its target, a swing at once
            tile = m.blink_to if isinstance(m.blink_to, tuple) else None
            to = self.mobs.get(m.blink_to) if m.blink_to is not None and tile is None else None
            m.blink_to = None
            if tile is not None or to is not None and to.alive and not to.ghost:
                self._teleport(m, tile or to.pos)        # live: onto its target's own tile (a Dig: where it stood) ...
                for sp in m.spec.get("specials", []):
                    if sp["kind"] == "burst" and sp.get("on_blink"):
                        self._burst(m, sp)               # ... and its area hit at that instant
            elif m.relocate is not None:
                self._teleport(m, self._relocate_tile(m, m.relocate))
            m.relocate = None
            if m.surface is not None:
                self._surface(m)
            self._view()
            if m.surface is not None:
                self._surface_strike(m)
        if m.charge_at is not None and t >= m.charge_at[0]:
            _, s, sp = m.charge_at
            m.charge_at = None
            to = self.mobs.get(s)
            if to is not None and to.alive and not to.ghost and cheb(m.pos, to.pos) <= sp.get("range", 12):
                self._charge(m, to, sp)
        if m.feed is not None and t >= m.feed[0]:
            self._feed_step(m)
        if m.pulse is not None and t >= m.pulse[0]:
            self._pulse_step(m)
        if m.brood_at is not None and t >= m.brood_at[0]:
            _, sp = m.brood_at
            m.brood_at = None
            if sum(1 for o in self.mobs.values() if o.alive and o.kind == "monster"
                   and o.spec.get("summoner") == m.serial) < sp.get("max", 1):
                self._emerge(m, sp)
            if m.dig is not None:
                # its Dig: under now (0x1D), up at m.dig[0] with its on_blink burst on the tile its target stands on now
                # (as it goes under, not at the emote: nightly 2026-12-24, 127 of 135 digs; the burst's `lock_note`)
                on = self.mobs.get(m.dig[1])
                tile = on.pos if on is not None and on.alive and not on.ghost else m.dig[2]
                m.hidden_until, m.blink_to = max(m.dig[0], t + 0.05), tile
                m.dig = None
                if m.serial in self.viewing:
                    self.send(P.delete(m.serial))
                    self.viewing.discard(m.serial)
                return
        if m.swing_at is not None and t >= m.swing_at[0]:
            self._large_swing(m)
        if m.dive_at is not None and t >= m.dive_at[0]:
            self._dive(m)
            return
        if m.spray is not None and t >= m.spray["t0"]:
            self._spray_step(m)
        if m.hinder_until > t:
            return                               # hindered (Dreamlull): rooted and stunned, its timers run on
        if m.calm_until > t:
            self._cancel_cast(m, "peace")
            self._warm(m, False)
            calm = [sp for sp in m.spec.get("specials", []) if sp.get("while_calm")]
            if calm and m.aggro_t is not None:
                # the greater corpser's fumes go on while it is pacified (live 8 casts in its calm windows): on a pet in
                # reach whatever its target
                self._abilities(m, None, {"specials": calm})
            return
        if t >= m.next_think:
            m.next_think = t + THINK_S
            self._think(m)
            if m.target is None and (m.seen_since is not None or any(
                    cheb(o.pos, m.pos) <= m.spec["aggro_range"] for o in self.team())):
                # idle with one of us in its range: the onset and the wake to the tick (wake_scan's change points)
                m.next_think = t + TICK_S
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if tgt is None or not tgt.alive or tgt.ghost:
            m.target = None
            self._cancel_cast(m, "target")
            self._warm(m, False)
            if cheb(m.pos, m.home) > 2 and t >= m.next_step:
                m.next_step = self._due(m.next_step, m.spec["step_s"] * 2)
                self._step_toward(m, m.home, 1)
                return
            if m.hits < m.hits_max and int(t / TICK_S) % int(REGEN_S / TICK_S) == 0:
                m.hits = min(m.hits_max, m.hits + max(1, m.hits_max * 0.01))
            if m.expires is None and not m.spec.get("flags", 0) & FLAG_FROZEN \
                    and self.wrng.random() < self.sc["defaults"].get("wander_per_s", 0.0) * TICK_S:
                for d in self.wrng.sample(range(8), 8):         # the first open way within 2 of home
                    to = self.walk.can_walk(m.x, m.y, m.z, d)
                    if to is not None and cheb(to, m.home) <= 2 and not self._occupied(to[0], to[1], m.serial):
                        self._place(m, to, d)
                        break
            return
        self._warm(m, True)
        if m.cast is None:
            self._abilities(m, tgt, m.spec)
        if m.serial in self.mobs and tgt.alive and not tgt.ghost:
            self._attack(m, tgt, m.spec)

    def lurk_now(self, m: Mob):
        """`m` hidden at its tile as a respawned lurker of its type (special `lurk`; a replay's or a test's layout)."""
        m.lurk = next(s for s in m.spec.get("specials", []) if s["kind"] == "lurk")
        m.hidden_until, m.home, m.target, m.threat = float("inf"), m.pos, None, {}
        self._warm(m, False)
        if m.serial in self.viewing:
            self.send(P.delete(m.serial))
            self.viewing.discard(m.serial)

    def _lurk(self, m: Mob) -> bool:
        """A respawned stealther hidden at its spawn (special `lurk`: the vampiric consort, live 2026-10-31 11:57:17):
        unseen and unhittable, it takes the nearest of us or another player's within `r` in its sight (a pet on a tie),
        walks to it hidden at its own pace and comes out beside it (True: the caller shows it, its swing at once with
        the type's on-hit specials, the consort's bleed). A victim past `r` + `leash` of its spawn is let go: it waits
        where it stands."""
        sp, t = m.lurk, self.t
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if tgt is not None and (not tgt.alive or tgt.ghost or tgt.hidden_until
                                or cheb(tgt.pos, m.home) > sp["r"] + sp.get("leash", 6)):
            m.target, tgt = None, None
        if tgt is None:
            near = [o for o in self.team() + self.others() if o.alive and not o.ghost and not o.hidden_until
                    and cheb(o.pos, m.pos) <= sp["r"] and self.can_see(m, o)]
            if not near:
                return False
            tgt = min(near, key=lambda o: (cheb(o.pos, m.pos), o.kind in ("player", "other", "red")))
            m.target, m.seen_target_t = tgt.serial, t
            m.threat[tgt.serial] = m.threat.get(tgt.serial, 0) + 1
        if cheb(m.pos, tgt.pos) <= 1:
            return True
        if t >= m.next_step:
            m.next_step = self._due(m.next_step, m.spec["step_s"])
            self._step_toward(m, tgt.pos, 1)
        return False

    def _vanish(self, m: Mob):
        """A summoned monster's time is up (a transfixed copy): gone without a corpse."""
        if m.serial in self.viewing:
            self.send(P.delete(m.serial))
        self.viewing.discard(m.serial)
        for o in self.mobs.values():
            if o.target == m.serial:
                o.target = None
            if o.kill == m.serial:
                o.kill, o.mode = None, "follow"
        del self.mobs[m.serial]

    def _think(self, m: Mob):
        """Pick the target: a provoked monster's victim; a transfixed copy: us; else the highest threat in
        sight (damage taken, our aggressive acts before the pets hurt it); else, once one of us is within
        its aggro range and in sight, a guarding pet near us (the trip: all 11 monsters we hadn't acted
        on went to a pet first, docs/NOTES.md), or the nearest of us when no pet guards nearby. Other players
        and their pets are candidates by the same rules (`others`)."""
        t = self.t
        if m.spec.get("passive"):
            m.target = None                          # never takes a target (kb `passive`: the gateway's pack animals)
            return
        if m.provoke and m.provoke[0] in self.mobs:
            m.target = m.provoke[0]
            return
        if m.spec.get("random_target"):
            # a transfixed copy: live, its 10 attributed hits went 4 to Logan, 6 to the pets; never its
            # original, which stands transfixed (2026-10-13: the copy walked 6 tiles to the phoenix)
            team = [o for o in self.team() if o.serial != m.spec.get("copy_of")]
            near = [o for o in team if cheb(o.pos, m.pos) <= 3] or team
            m.target = self.rng.choice(near).serial if near else None
            return
        cur = self.mobs.get(m.target) if m.target is not None else None
        held = set()
        if any(sp["kind"] == "transfix" for sp in m.spec.get("specials", [])):
            # live (41 visits, 2026-10-20): of the countesses' 47 hits on us while a copy of the gravebug was up, 2
            # went to the held gravebug, 28 to the phoenix, 17 to Logan (the gravebug free: 107 of 134 on it)
            held = {o.spec["copy_of"] for o in self.mobs.values() if o.spec.get("copy_of") and o.alive}
            if m.target in held:
                m.target, cur = None, None
        if cur is not None and (cheb(m.pos, m.home) > LEASH or (t - m.seen_target_t > LOST_S)):
            m.target, m.threat = None, {}
            return
        if cur is not None and self.can_see(m, cur):
            m.seen_target_t = t
        reds = [o for o in self.reds.mobs() if not o.hidden_until]       # players too (sim/reds.py)
        cands = [o for o in self.team() + self.others() + reds if cheb(o.pos, m.pos) <= max(m.spec["aggro_range"], 12)
                 and o.serial not in held and not o.ghost]       # a ghost (we, dead) is no one's target
        if m.key in self.sc["defaults"].get("pets_first", ()):
            # scenario defaults pets_first_note: the Tank, else a pet, over Logan
            ours = [o for o in cands if o.kind == "pet" and not o.ghost]
            keep = [o for o in ours if o.spec.get("threat_x", 1.0) >= 2.0] or ours
            if keep:
                cands = keep + [o for o in cands if o.kind in OTHERS + ("red",)]
                if cur is not None and cur.serial not in {o.serial for o in cands}:
                    m.target, cur = None, None
        live = {o.serial: o for o in cands}
        threat = {s: v for s, v in m.threat.items() if s in live}
        pl = self.player
        shy = aggro.shy(m.key) and m.kind == "monster"
        if shy and cur is not None:
            self._retarget_near(m, cur, held)
            return
        if RETARGET_P and cur is not None and cur.kind == "pet" and pl.serial in live and not pl.ghost \
                and cheb(pl.pos, m.pos) < cheb(cur.pos, m.pos) and self.can_see(m, pl) and self.rng.random() < RETARGET_P:
            m.threat[pl.serial] = max(m.threat.get(pl.serial, 0), threat.get(cur.serial, 0) * SWITCH_X + 1)
            m.target, m.seen_target_t = pl.serial, t
            return
        if threat:
            best = max(threat, key=threat.get)
            if best != m.target and (cur is None or threat[best] > threat.get(m.target, 0) * SWITCH_X):
                m.target, m.seen_target_t = best, t
            return
        if cur is not None:
            return
        near = [o for o in cands if cheb(o.pos, m.pos) <= m.spec["aggro_range"] and self.can_see(m, o)]
        if not near:
            m.seen_since = m.seen_onset = None
            return
        wake = self.sc["defaults"].get("wake_s")
        if wake and not (held and m.warmode):   # a countess in a fight turns from a held pet at once [INFERENCE]
            # live: war mode 1.6-3.2 s after one of us came into its sight (scenario defaults wake_note)
            if m.seen_since is None:
                m.seen_since, m.seen_onset = t + self._wake_delay(), t
            if t < m.seen_since:
                return
        m.seen_since = None
        if shy:
            o = self._nearest_pick(m, held)
            if o is not None:
                self._wake_record(m, o)
                m.target, m.seen_target_t = o.serial, t
                m.threat[o.serial] = m.threat.get(o.serial, 0) + 1
                return
        # whichever of us it sees first, the nearest seen, a pet on a tie (user 2026-10-15: "Any mob that
        # 'sees' Logan before it sees a pet is going to aggro on him directly"); before, any guarding pet
        # within guard_draw_r 6 of the player drew it, seen or not
        o = min(near, key=lambda o: (cheb(o.pos, m.pos), o.kind in ("player", "other", "red"),
                                     -o.spec.get("threat_x", 1.0)))
        if o.kind == "player" or (o.kind == "pet" and o.spec.get("threat_x", 1.0) < 2.0):
            # but live the gravebug took the first contact in 61 of the 99 wakes where Logan was the nearest seen; the
            # rule above alone gave it 29 % (docs/SIM.md "Parity with the live runs"; the user's call 2026-10-20 to
            # follow the data): a guarding Tank that the monster sees within its range + TANK_DRAW_R (the pets trail
            # us 1-3 tiles) draws it at the wake with `defaults.tank_draw`, fitted to that 61 %. The phoenix nearest
            # too: live its first victim was the gravebug 74 % and the phoenix 7 % (58 wakes, 2026-10-20)
            tanks = [p for p in cands if p.kind == "pet" and p.mode == "guard" and p.spec.get("threat_x", 1.0) >= 2.0
                     and cheb(p.pos, m.pos) <= m.spec["aggro_range"] + TANK_DRAW_R and self.can_see(m, p)]
            if tanks and self.rng.random() < self.sc["defaults"].get("tank_draw", 0.0):
                o = min(tanks, key=lambda p: cheb(p.pos, m.pos))
        m.target, m.seen_target_t = o.serial, t
        m.threat[o.serial] = m.threat.get(o.serial, 0) + 1

    def _wake_delay(self) -> float:
        """An idle monster's wake delay: `defaults.wake_s` [lo, hi] uniform, else with `wake_tail.p` from
        `wake_tail.s` (docs/NOTES.md "Shooters' and casters' first target": sight held to the war flag p5 1.66, p50
        2.12, p90 3.19, a tail to ~4.4; Tidal Tomb's p5 1.97, p50 2.34)."""
        df = self.sc["defaults"]
        tail = df.get("wake_tail")
        if tail and self.rng.random() < tail["p"]:
            return self.rng.uniform(*tail["s"])
        return self.rng.uniform(*df["wake_s"])

    def _eyes(self, m: Mob, held=()) -> list:
        """[(Euclidean distance, mobile)]: those of us (and other players, reds) in `m`'s sight within SHY_SIGHT,
        nearest first, a pet before Logan on a tie."""
        reds = [o for o in self.reds.mobs() if not o.hidden_until]
        out = []
        for o in self.team() + self.others() + reds:
            if o.ghost or o.serial in held or cheb(o.pos, m.pos) > SHY_SIGHT:
                continue
            d = math.hypot(o.x - m.x, o.y - m.y)
            if d <= SHY_SIGHT and self.can_see(m, o):
                out.append((d, o))
        out.sort(key=lambda e: (e[0], e[1].kind == "player"))
        return out

    def _nearest_pick(self, m: Mob, held=()) -> Mob | None:
        """A shy monster's first target at the end of its wake delay (SHY_SIGHT, NEAR_TIE, TIE_LOGAN_P, TIE_PET_P)."""
        eyes = self._eyes(m, held)
        if not eyes:
            return None
        d0, o = eyes[0]
        pl = self.player
        if o.kind == "player":
            pet = next((e for e in eyes[1:] if e[1].kind == "pet"), None)
            if pet is not None and pet[0] - d0 < NEAR_TIE and self.rng.random() >= TIE_LOGAN_P:
                return pet[1]
        elif o.kind == "pet":
            me = next((e for e in eyes[1:] if e[1] is pl), None)
            if me is not None and me[0] - d0 < NEAR_TIE and self.rng.random() < TIE_PET_P:
                return pl
        return o

    def _retarget_near(self, m: Mob, cur: Mob, held=()):
        """A shy monster on `cur` turns to the nearest of us in its sight when that one is NEAR_TIE or more nearer than
        `cur` (or `cur` is out of its sight), a think's chance RETARGET_FROM_LOGAN_P, RETARGET_FROM_PET_P or
        RETARGET_TO_LOGAN_P."""
        eyes = self._eyes(m, held)
        if not eyes or eyes[0][1] is cur:
            return
        d, o = eyes[0]
        dc = next((e[0] for e in eyes if e[1] is cur), None)
        pl = self.player
        p = RETARGET_TO_LOGAN_P if o is pl else RETARGET_FROM_LOGAN_P if cur is pl else RETARGET_FROM_PET_P
        if (dc is not None and dc - d < NEAR_TIE) or self.rng.random() >= p:
            return
        if m.wake_rec is not None and self.t - m.wake_rec["flip"] <= WAKE_REC_S:
            m.wake_rec["sw"].append([round(self.t, 2), self._who(cur), self._who(o)])
        self.count("retargets_near", f"{self._who(cur, pets='pet')}->{self._who(o, pets='pet')}")
        m.target, m.seen_target_t = o.serial, self.t

    def _who(self, o: Mob, pets: str | None = None) -> str:
        return "logan" if o is self.player else (pets or o.name) if o.kind == "pet" else o.kind

    def _wake_record(self, m: Mob, o: Mob):
        """The wake of shy monster `m` onto `o`, as sim/wake_scan.py --sim reads it (metrics `wakes`): its onset and
        flip, each of us within SHY_SIGHT then (Euclidean distance, in its sight), its acts' victims and its switches
        for WAKE_REC_S."""
        at = {}
        for x in self.team():
            d = math.hypot(x.x - m.x, x.y - m.y)
            if d <= SHY_SIGHT:
                at[self._who(x)] = [round(d, 2), self.can_see(m, x)]
        m.wake_rec = {"kind": m.key, "place": self.sc.get("name"), "on": round(m.seen_onset, 2)
                      if m.seen_onset is not None else None, "flip": round(self.t, 2), "at": at, "target": self._who(o),
                      "acts": [], "sw": []}
        self.metrics.setdefault("wakes", []).append(m.wake_rec)
        m.seen_onset = None

    def _wake_act(self, m: Mob, victim: Mob, t: float):
        """An act of a recorded shy monster (_wake_record) landing on `victim` at `t`."""
        r = m.wake_rec
        if r is not None and t - r["flip"] <= WAKE_REC_S and len(r["acts"]) < 24:
            r["acts"].append([round(t, 2), self._who(victim)])

    def _attack(self, m: Mob, tgt: Mob, spec: dict):
        """Swing or cast at `tgt` when in reach and sight, else close in."""
        t = self.t
        if m.cast is not None:                   # standing to cast: no step, no swing until it is let go
            if t >= m.cast[0]:
                self._release(m, spec["ranged"])
            return
        ranged = spec.get("ranged")
        d = cheb(m.pos, tgt.pos)
        if ranged and d <= ranged["range"] and self._shot_sees(m, tgt, ranged):
            if ranged.get("first_s") and "shot" not in m.cd:
                # its first shot a while into the fight, with `first_early`'s `p` `s` after the war flag (as a burst's)
                early = ranged.get("first_early")
                m.cd["shot"] = t + self.rng.uniform(*(early["s"] if early and self.rng.random() < early["p"]
                                                      else ranged["first_s"]))
            if t >= m.next_swing and t >= m.cd.get("shot", 0.0):
                m.next_swing = self._due(m.next_swing, ranged["every_s"] * self.rng.uniform(0.85, 1.15))
                self._cast(m, tgt, ranged)
                if m.cast is not None:
                    return
            if d <= ranged.get("keep", ranged["range"]) or not spec.get("melee"):
                return
        if d <= spec.get("melee_reach", 1) and abs(m.z - tgt.z) <= 15 and (d <= 1 or self.can_see(m, tgt)):
            # a reach of 2 (melee_observed `reach`: the giant pincer crab's pinches landed 2 tiles off 29 of 52 times;
            # the frenzyfin's, scourgeon's and ironscale grouper's swings, docs/NOTES.md "Tidal Tomb level 2: dead to a
            # frenzyfin from 2 tiles") swings from there and stands there: after a swing from 2 the next came from 2
            # again, the monster unmoved, 258 of 282 times for the crab, 26 of 29 for the frenzyfin (30 captures)
            self._face(m, tgt)
            if t >= m.next_swing and spec.get("melee"):
                buff_x = m.buff.get("swing_x", 1.0) if m.buff_until > t else 1.0    # a soldier's after its bash
                m.next_swing = self._due(m.next_swing, spec["swing_s"] * buff_x * self.rng.uniform(0.9, 1.1))
                if m.swing_from is None:
                    m.swing_from = t
                hit = self.rng.random() < spec.get("hit_chance", 0.8) + self._cripple(tgt) \
                    - (tgt.spec.get("defense", 0.0) if tgt.kind == "pet" else 0.0)
                self._ev("swing", by=m.serial, v=tgt.serial, hit=hit)
                if m.wake_rec is not None:
                    self._wake_act(m, tgt, t)
                bs, m.backstab = m.backstab, None
                if hit:
                    # its first swing back out of a vanish (`backstab`: the sinewseeker's 2-2.5 x and a sure bleed,
                    # 3 of 3 live; docs/NOTES.md "Aegis Keep: levels 1-4 by hand")
                    self.hurt(tgt, self._melee_on(tgt, spec) * (bs["damage_x"] if bs else 1.0), m,
                              ref=spec.get("melee_ref"))
                    if bs and bs.get("bleed"):
                        self._bleed_stack(tgt, bs["bleed"], m.key)
                    self._specials(m, tgt, spec)
                if spec.get("melee_area_r"):
                    self._area_swing(m, tgt, spec)
            if d <= 1 or spec.get("melee_reach", 1) > 1:
                return
        if t >= m.next_step and not any(sp["kind"] == "hold" for sp in spec.get("specials", [])):
            # a `hold` special: it never steps after its target (the spectral pontiff stood on its tile through both
            # live fights, docs/NOTES.md "Shadowspire Cathedral: level 2 live, ...")
            m.next_step = self._due(m.next_step, spec["step_s"])
            self._step_toward(m, tgt.pos, 1)

    def _area_swing(self, m: Mob, tgt: Mob, spec: dict):
        """A swing's area (melee_observed `area_r`): every other one of ours within area_r of the monster and in its
        sight, each its own roll, takes a swing's number too, whether its target's roll hit or not: the chaos knight's,
        live (level 3, 2026-12-19/21) Logan 27 of 29 times 2 off a swing that landed a number, 5 of 5 at 1, 0 of 173 at
        3; Logan's numbers `melee_area_player`, a pet's its melee (docs/SIM.md "Aegis Keep: the chaos knight's swing,
        the blood daemons' casts at Logan (nightly 2026-12-21)")."""
        r = spec["melee_area_r"]
        for o in self.team():
            if o is tgt or not o.alive or o.ghost or cheb(o.pos, m.pos) > r or abs(m.z - o.z) > 15 \
                    or not (cheb(o.pos, m.pos) <= 1 or self.can_see(m, o)):
                continue
            if self.rng.random() >= spec.get("hit_chance", 0.8) + self._cripple(o) \
                    - (o.spec.get("defense", 0.0) if o.kind == "pet" else 0.0):
                continue
            n = self.roll(spec["melee_area_player"]) if o.kind == "player" and spec.get("melee_area_player") \
                else self._melee_on(o, spec)
            self.hurt(o, n, m, ref=spec.get("melee_ref"))

    def _cripple(self, o: Mob) -> float:
        """The Defense Reduction on one of us (a burst's `debuff` "cripple", the aquamarine smallshell's claw): added to a
        monster's chance to hit it, and the share its poison and disease ticks grow by (knowledge #6488: "An 8% Cripple
        Effect ... a 50% chance to hit the creature will now have a 58% chance")."""
        return sum(v for exp, v in o.crippled if exp > self.t)

    def _shot_sees(self, m: Mob, o: Mob, ranged: dict) -> bool:
        """Whether monster `m`'s ranged attack reaches `o` by sight: our map's line of sight, or always for a type whose
        numbers landed where our map has none of us (`ranged` `sight` false: the witch harpy's, 13 of its 48 numbers
        on Logan in four captures, five at (5712, 2808) on Mount Petram level 3's slope; docs/NOTES.md "Mount Petram:
        the witch harpy's burst (2026-12-14)")."""
        return ranged.get("sight", True) is False or self.can_see(m, o)

    def _melee_on(self, tgt: Mob, spec: dict) -> float:
        """One monster melee hit on `tgt`. On the player: `melee_player` (the wiki melee x `player_melee_k`, uniform)
        less his armor, a uniform share of AR/300 to AR/150 (sim/armor.py; docs/SIM.md "Player armor"). On a pet the
        type's `melee` numbers, measured on the reference pet (`hurt` takes them through this pet's armor). A type with
        no wiki melee (no `melee_player`: the Winterlands gripping tentacle and slush water) hits him its `melee`
        numbers as measured (live the slush water's 5-7 on him, n=3, inside its 5-9 on the pets)."""
        if tgt.kind == "player" and spec.get("melee_player") is None:
            return self.roll(spec["melee"])
        if tgt.kind == "player":
            ar = tgt.ar - (tgt.pierce[1] if tgt.pierce[0] > self.t else 0)   # a pierce (_set_trap_hit, _specials)
            return self.rng.uniform(*spec["melee_player"]) * armor.taken(ar, self.rng)
        return self.roll(spec["melee"])

    def _taken_x(self, tgt: Mob, kind: str) -> float:
        """A monster's spell and feed numbers are a pet's (the reference pet's, sim/pets.py); Logan takes
        `damage_to_player_x` of a spell and `feed_to_player_x` of a feed tick (scenario notes). His melee: `_melee_on`."""
        if tgt.kind == "player":
            d = self.sc["defaults"]
            return d["feed_to_player_x"] if kind == "feed" else d["damage_to_player_x"]
        return 1.0

    def _cast(self, m: Mob, tgt: Mob, ranged: dict):
        """A ranged attack begins: its animation, then `cast_s` standing (scenario `cast_s`, measured by
        sim/cast_scan.py) before `_release`; at once when the type has no cast time."""
        t = self.t
        cs = ranged.get("cast_s")
        end = t + (self.roll(cs) if cs and cs[1] > 0 else 0.0)
        mk = ranged.get("mark")
        if mk:
            tgt = self._shot_victim(m, tgt, ranged)
        m.cast = [end, tgt.serial, t]
        if m.serial in self.viewing:
            self.send(P.animation(m.serial, ranged.get("cast_action") or 0))
        if mk:
            # `mark`: the spell names its target's tile now, an effect onto it `lag_s` after the animation, and lands
            # there at the cast's end on each of us within `area_r` of that tile, wherever its target went (the
            # soulcatcher's, docs/NOTES.md "Tidal Tomb: the soulcatcher marks its target's tile (nightly 2026-12-26)")
            m.cast.append((tgt.x, tgt.y))
            self.fx_due.append((t + mk["lag_s"], m.serial, [
                P.effect(0, 0, 0, mk["graphic"], m.x, m.y, m.z, tgt.x, tgt.y, tgt.z, speed=4, hue=mk["hue"])]))
        self._ev("cast", by=m.serial, v=tgt.serial, end=round(end, 2), action=ranged.get("cast_action"), spell=None)
        if end <= t:
            self._release(m, ranged)

    def _release(self, m: Mob, ranged: dict):
        """A cast's end: lost when its target is gone, out of `range` (`release_r`: the reach then, where stepping out of
        `range` doesn't lose it) or out of sight then (the next one `every_s` later), else on its way: the 0xC0 effect,
        landing `flight_s` later (`_impact`). Damage taken while casting never breaks it."""
        t, s, tile = self.t, m.cast[1], m.cast[3] if len(m.cast) > 3 else None
        m.cast = None
        victim = self.mobs.get(s)
        if tile is not None:
            self._mark_land(m, ranged, victim, tile)
            return
        why = ("gone" if victim is None or not victim.alive or victim.ghost
               else "range" if cheb(m.pos, victim.pos) > ranged.get("release_r", ranged["range"])
               else "sight" if not self._shot_sees(m, victim, ranged) else None)
        if why is not None:
            self._ev("cast_lost", by=m.serial, v=s, why=why)
            m.next_swing = t + ranged["every_s"] * self.rng.uniform(0.85, 1.15)
            return
        if m.kind == "pet" and self._fizzles(m):
            m.next_swing = max(m.next_swing, t)                 # live the next cast came on the usual 1.6 s
            return
        if (lp := ranged.get("land_p")) is not None and m.kind == "monster" and self.rng.random() >= lp:
            # `land_p`: the share of its casts that land a spell on us at all (Mount Petram's casters: live a shot on Logan
            # every 16-49 s he stood in an awake one's reach, two in a row 3.4 s apart now and then; docs/NOTES.md "Mount
            # Petram: the volt wisp's burst and the day's shots on Logan (2026-12-14)") [INFERENCE: the rest at others,
            # its curses and heals, broken]
            self._ev("cast_lost", by=m.serial, v=s, why="none on us")
            return
        pl = self.player
        victim = self._shot_victim(m, victim, ranged)
        fl = ranged.get("flight_s")
        land = t + (self.roll(fl) if fl and fl[1] > 0 else 0.0)
        if m.wake_rec is not None:
            self._wake_act(m, victim, land)
        e = ranged.get("effect")
        # `all_r`: the spell goes at every one of us within all_r of the caster at once, an effect at each (Mount
        # Petram's casters, docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan
        # (2026-12-14)"); `_impact` lands it on each
        at = [victim] + ([o for o in self._in_all_r(m, ranged) if o is not victim] if ranged.get("all_r") else [])
        for o in at:
            if e and (m.serial in self.viewing or o.serial in self.viewing or o is pl or m is pl):
                # [INFERENCE] the live server's broadcast range; the runner reacts only to effects on us
                self.send(P.effect(0, m.serial, o.serial, e["graphic"], m.x, m.y, m.z, o.x, o.y, o.z,
                                   e["speed"], e["duration"], 0, e["explode"], e["hue"], e["render"]))
        if (sh := ranged.get("shock")) and m.kind == "monster":
            # the volt wisp's shock at the effects' instant, on each of them at `chance`: its own number and on Logan a
            # hold of `hold_s` ("You have been shocked and cannot move!"; live 0.5 s before the spell lands)
            for o in at:
                if o.kind in ("player", "pet") and o.alive and not o.ghost and self.rng.random() < sh["chance"]:
                    self.count("shocks", "logan" if o is pl else "pet")
                    self.hurt(o, self.roll(sh["damage_player" if o is pl else "damage"]), m, "spell", ref=ranged.get("ref"))
                    if o is pl and o.alive and not o.ghost and sh.get("hold_s"):
                        self._root(o, sh["hold_s"], sh.get("text"))     # none: a second number only (the bonfire wisp's)
        self._ev("release", by=m.serial, v=victim.serial, land=round(land, 2), g=e["graphic"] if e else None,
                 x=m.x, y=m.y, z=m.z, spell=None)
        if land <= t:
            self._impact((land, m, victim.serial))
        else:
            self.flights.append((land, m, victim.serial))

    def _shot_victim(self, m: Mob, victim: Mob, ranged: dict) -> Mob:
        """Whom a shot at `victim` goes at: a monster's at a pet now and then at Logan in its reach and sight instead."""
        pl = self.player
        p = ranged.get("at_player_p", SHOT_AT_PLAYER_P)   # a type's own measured share (the Tidal Tomb shooters')
        if m.kind == "monster" and p and victim.kind == "pet" and pl.alive and not pl.ghost \
                and cheb(m.pos, pl.pos) <= ranged["range"] and self._shot_sees(m, pl, ranged) \
                and self.rng.random() < p:
            return pl
        return victim

    def _mark_land(self, m: Mob, ranged: dict, victim: Mob | None, tile: tuple):
        """A marked spell (`ranged` `mark`) lands on its `tile`: a number on each of us within `area_r` of it."""
        if m.wake_rec is not None and victim is not None:
            self._wake_act(m, victim, self.t)
        self._ev("release", by=m.serial, v=victim.serial if victim is not None else None, land=round(self.t, 2), g=None,
                 x=m.x, y=m.y, z=m.z, spell=None)
        if ranged.get("hit_chance") is not None and self.rng.random() >= ranged["hit_chance"]:
            return
        for o in self.team():
            if cheb(o.pos, tile) <= ranged["area_r"]:
                self.hurt(o, self._shot_damage(ranged, o), m, "spell", ref=ranged.get("ref"))

    def _impact(self, f):
        """A released ranged attack lands (its attacker may have died since): the spell's damage, and a
        monster's on-hit specials and fire."""
        _, m, s = f
        victim = self.mobs.get(s)
        if victim is None or not victim.alive or victim.ghost:
            return
        ranged = m.spec["ranged"]
        if m.kind == "pet":
            self._pet_spell(m, victim)
            return
        if ranged.get("hit_chance") is not None and self.rng.random() >= ranged["hit_chance"]:
            return                                   # a miss: no number on anyone (the drowned mariner's 0x7D1 shots)
        if victim.kind == "player" and (hp := ranged.get("hit_chance_player")) is not None and self.rng.random() >= hp:
            return                                   # none on Logan (the greater air elemental's volley: 2 of 5 live)
        self.hurt(victim, self._shot_damage(ranged, victim), m, "spell", ref=ranged.get("ref"))
        pd = ranged.get("pool")
        if pd and self.rng.random() < pd.get("chance", 1.0):
            # `pool`: the burst's rider on a ranged attack, a fire field on its victim's tile (the ossuarian pyromancer's
            # fireball: a field 0x398C / 0x3996 hue 0x0B17 there 0.5 s after the 0x36D4, 37 of 51 live; docs/SIM.md "The
            # Ossuary: the pyromancer's fire field (nightly 2026-12-17)")
            self._pool_drop(m, pd, victim.pos[:2])
        self._specials(m, victim, m.spec, spell=True)
        for sp in m.spec.get("specials", []):
            if sp["kind"] == "fire_mark":
                self._fire_mark(victim, sp)
        if ranged.get("all_r"):
            for o in self._in_all_r(m, ranged):
                if o is not victim:
                    self.hurt(o, self._shot_damage(ranged, o), m, "spell", ref=ranged.get("ref"))
        if ranged.get("area_r"):
            # `area_r`: the spell lands on every one of our side within area_r of its victim and the caster's reach
            # too, sight or not (live 2026-10-25 00:38:37.7-44.7, harness/sim/fight0038.py: a shadowguard's fireball and
            # a lightning on Logan and all three pets at once, Logan behind a wall from both by our map; Tidal Tomb's
            # drowned mariner and soulcatcher: on everyone within 1 of their target)
            for o in [self.player] + self.pets():
                if o is victim or not o.alive or o.ghost or cheb(o.pos, victim.pos) > ranged["area_r"] \
                        or cheb(o.pos, m.pos) > ranged["range"]:
                    continue
                self.hurt(o, self._shot_damage(ranged, o), m, "spell", ref=ranged.get("ref"))
        vo = ranged.get("volley")
        if vo and self.rng.random() < vo["chance"]:
            # `volley`: at `chance` a cast lands on every one of our side within `radius` of its victim too, in the
            # caster's reach and sight (the spectral pontiff's fireball volleys, docs/NOTES.md "Shadowspire Cathedral:
            # level 2 live, ..."); its on-hit specials (the orb) follow the victim's hit alone, as live one orb a volley.
            # `sight` false: behind a wall of our map too (Aegis Keep's blood sorcerer, docs/SIM.md "Aegis Keep: the
            # blood sorcerer's fireball volley (nightly 2026-12-24)")
            for o in [self.player] + self.pets():
                if o is victim or not o.alive or o.ghost or cheb(o.pos, victim.pos) > vo["radius"] \
                        or cheb(o.pos, m.pos) > ranged["range"] \
                        or not (vo.get("sight") is False or self._shot_sees(m, o, ranged)):
                    continue
                self.hurt(o, self._shot_damage(ranged, o), m, "spell", ref=ranged.get("ref"))

    def _in_all_r(self, m: Mob, ranged: dict) -> list:
        """Those of our side (the player and his pets) alive within the caster's `all_r`, sight or not: Mount Petram's
        witch harpy, volt wisp, broodwitch, fen daemon and cultist send their spell at every one of us there at once
        (sim/shot_scan.py: 86 of 106 live shots at us went at all three of us, Logan targeted 1-17 tiles from them, 23
        times where our map has no sight; docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on
        Logan (2026-12-14)")."""
        return [o for o in [self.player] + self.pets()
                if o.alive and not o.ghost and cheb(o.pos, m.pos) <= ranged["all_r"]]

    def _shot_damage(self, ranged: dict, o: Mob) -> float:
        """A ranged attack's number on `o`: Logan's own measured numbers (`damage_player`) where the type has them,
        else the pets' `damage` (x `_taken_x` on him)."""
        if o.kind == "player" and ranged.get("damage_player"):
            return self.roll(ranged["damage_player"])
        return self.roll(ranged["damage"]) * self._taken_x(o, "spell")

    def _cancel_cast(self, m: Mob, why: str):
        """A cast under way stops (pacified, no target, hidden, transfixed, dead): nothing is let go."""
        if m.cast is not None:
            self._ev("cast_lost", by=m.serial, v=m.cast[1], why=why)
            m.cast = None

    def _specials(self, m: Mob, tgt: Mob, spec: dict, spell: bool = False):
        """On-hit specials (scenario `specials`; the timed ones are `_abilities`). `spell`: a ranged attack's landing
        (`_impact`), the only hit an `ensnare` rolls on."""
        for sp in spec.get("specials", []):
            kind = sp["kind"]
            if kind == "burst" and sp.get("on_hit"):
                # the spectral pontiff's orb (docs/NOTES.md "Shadowspire Cathedral: level 2 live, ..."): every damaging
                # hit of its is followed `delay_s` later by a throw at its victim's tile, landing `flight_tile_s` a tile
                # of the throw later on each of us within `radius` of that tile (`_burst` at=: no sight from it)
                self.delayed.append((self.t + sp["delay_s"] + sp.get("flight_tile_s", 0.0) * cheb(m.pos, tgt.pos),
                                     m.serial, sp, ((tgt.x, tgt.y),)))
                continue
            chance = sp.get("pet_chance", sp.get("chance", 0)) if tgt.kind == "pet" else sp.get("chance", 0)
            if kind not in ON_HIT or (kind == "ensnare" and not spell) or self.rng.random() >= chance:
                continue
            if kind == "bleed" and sp.get("stack"):
                self._bleed_stack(tgt, sp, m.key)
                if (pc := sp.get("pierce")) and tgt.kind == "player" and tgt.alive and not tgt.ghost:
                    # the chaos warrior's chaotic swing (docs/NOTES.md "Aegis Keep: dead dashing for the level 3
                    # teleporter"): each hit cuts his armor by `armor` more for `seconds` (live buff 11, 15 a stack,
                    # 30 s, stacked to 4); here the cut running grows and its clock restarts
                    cut = tgt.pierce[1] if tgt.pierce[0] > self.t else 0
                    tgt.pierce = (self.t + pc["seconds"], cut + pc["armor"])
            elif kind == "bleed" and not tgt.bleed_until:
                self._start_bleed(tgt, sp)
                if tgt.kind == "player":
                    self._sys("The creature strikes ferociously, causing you to bleed!")
            elif kind == "bleed_area":
                # the trip's bound souls: meleeing the gravebug, they bled Logan a tile off too
                # ("They begin to draw blood from you!" with an opening -23/-32) [INFERENCE: an area]
                for o in self.team():
                    if cheb(o.pos, m.pos) <= sp.get("radius", 1) and not o.bleed_until:
                        if o.kind == "player":
                            self._sys("They begin to draw blood from you!")
                        self.hurt(o, self.roll(sp["opener"]), m, "bleed")
                        self._start_bleed(o, sp)
            elif kind == "poison":
                self._poison(tgt, sp)
            elif kind == "pressure":
                self._pressure(tgt, sp)
                if sp.get("pinch"):
                    self._pinch(m, tgt, sp["pinch"])
            elif kind == "drain":
                self.hurt(tgt, sp.get("damage", 8), m, "drain")
                self.heal(m, sp.get("damage", 8))
            elif kind == "disease":
                # corpse purger (20261014_221341 22:33:53): "You have contracted a foul disease!", then -21
                # every 5 s, 4 times; a second infection 4 s later ran beside the first
                tgt.diseases.append([self.t + sp["every_s"], sp["ticks"], sp["tick"], sp["every_s"]])
                if tgt.kind == "player":
                    self._sys("You have contracted a foul disease!")
            elif kind == "shock":
                self._shock(tgt, sp)
            elif kind == "ensnare":
                # a shadowguard's spell (docs/NOTES.md "Ensnared on the walk out"): "You have been ensnared and
                # diseased!", Entangle (buff 20) for `hold_s`, '*looks violently ill*' over the victim, and a disease
                # of `ticks` every `every_s` beside any running
                self._root(tgt, sp["hold_s"], sp["text"])
                self._overhead(tgt, tamer.TEXT_POISONED)
                self._disease(tgt, {**sp, "text": None})

    def _shock(self, o: Mob, sp: dict):
        """A mechanical minion's charge on `o`: `text` over it, then on Logan `ticks` of `damage_player` every `every_s`
        while he stands on this tile (tamer.TEXT_SHOCK's evidence); no number of its own on a pet."""
        self._overhead(o, sp["text"])
        if o.kind == "player":
            o.shocks.append([self.t, sp["ticks"], o.pos[:2], sp])

    def _pressure(self, o: Mob, sp: dict):
        """A Pressure stack on `o` (`damage_pet` / `damage_player` each, `seconds` after its first stack every stack
        resolves at once: live 30.0-30.15 s, n=11; a dead pet loses them). Applied by a hit (kind "pressure") or with a
        burst (its `pressure` block)."""
        if not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        n = self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"])
        if o.pressure is None:
            o.pressure = {"due": self.t + sp.get("seconds", 30.0), "hits": []}
        o.pressure["hits"].append(n)
        self.count("pressure_stacks", o.name)

    def _pinch(self, m: Mob, o: Mob, sp: dict):
        """A giant pincer crab's pinch with its Pressure stack (the special's `pinch` block; docs/NOTES.md "Tidal Tomb:
        level 2 death 2026-10-30 18:29"): a number of its own (`damage_pet` / `damage_player`) and Entangle on `o` for
        `hold_s` from this pinch on (a second one 3.4 s in: 9.4 s in all), no step meanwhile. On Logan `text`, the buff
        with its end (a TimeSync first: the runner's Mover.held reads the end, as live) and every step refused."""
        if not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        self.hurt(o, self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"]), m, "pinch", ref=sp.get("ref"))
        if not o.alive or o.ghost:
            return
        self._root(o, sp["hold_s"], sp["text"])
        self.count("pinches", o.name)

    def _root(self, o: Mob, hold_s: float, text: str | None, emote: str | None = None, icon: int = ENTANGLE_ICON):
        """Entangle on one of us: no step for `hold_s` (`rooted_until`). On Logan `text`, the buff with its end (a
        TimeSync first: the runner's Mover.held reads the end, as live); `emote` over the victim (the net's
        '*entangled*'). `icon` HINDER_ICON: Time Dungeon's knockbacks and stuns ('Unable to Move or Take Actions')."""
        o.rooted_until = max(o.rooted_until, self.t + hold_s)
        if emote:
            self._overhead(o, emote)
        if o.kind == "player":
            if text:
                self._sys(text)
            if o.root_icon != icon:
                self.send(P.buff_remove(o.serial, o.root_icon))
            o.root_icon = icon
            title = "Unable to Move or Take Actions" if icon == HINDER_ICON else "Unable to Move"
            ms = int(self.t * 1000)
            self.send(P.time_sync(ms), P.buff(o.serial, icon, HINDER_GUMP if icon == HINDER_ICON else ENTANGLE_GUMP,
                                              title, title, 1.0, end_ms=int(o.rooted_until * 1000)))

    def _val(self, v) -> float:
        """A number as it is, a range rolled (`roll`)."""
        return self.roll(v) if isinstance(v, (list, tuple)) else float(v)

    def _knock(self, o: Mob, m: Mob, kb: dict):
        """A knockback rider (Time Dungeon: the greater headless's and the greater earth elemental's slams, the greater
        air elemental's gust, the apostate soldier's bash; docs/NOTES.md "Time Dungeon: level 1 by hand"): `o` pushed
        `tiles` (Logan `player_tiles` when given) straight away from `m` (ServUO's octant from its tile to o's; on its
        tile, its facing), the first tile with the hit and one every `step_s` after. Mobiles don't block (live both
        pets pushed onto Logan's tile); a tile it can't stand on ends the push, with `collide_pet` / `collide_player`
        once it moved `collide_min` tiles or more. `o` is held from the hit for `hold_s` plus `hold_tile_s` a tile
        pushed, never less than the push (Hinder, icon 19: Logan's steps denied; a pet neither steps nor fights); `text`
        to Logan with the hit. One push at a time (patch 2025-04-28, knowledge #4946)."""
        if o.knock is not None or not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        n = kb.get("player_tiles", kb["tiles"]) if o.kind == "player" else kb["tiles"]
        if o.kind == "player" and kb.get("text"):
            self._sys(kb["text"])
        o.knock = {"d": _octant(m.pos, o.pos, m.d), "left": n, "moved": 0, "next": self.t, "t0": self.t, "kb": kb,
                   "by": m.serial}
        self.count("knockback", "us" if o.kind == "player" else "pets")
        self._knock_step(o)

    def _knock_step(self, o: Mob):
        """One tile of a knockback under way (`_knock`); its end sets the hold."""
        k = o.knock
        kb = k["kb"]
        if not o.alive or o.ghost:
            o.knock = None
            return
        to = self.walk.can_walk(o.x, o.y, o.z, k["d"]) if k["left"] > 0 else None
        if not to:
            o.knock = None
            dmg = kb.get("collide_player" if o.kind == "player" else "collide_pet")
            if k["left"] > 0 and dmg and k["moved"] >= kb.get("collide_min", 0):
                self.hurt(o, self._val(dmg), self.mobs.get(k["by"]), "knockback")
                self.count("knockback", "walls")
        else:
            o.x, o.y, o.z = to
            o.path = []
            k["moved"] += 1
            k["left"] -= 1
            self.count("knockback", "tiles")
            if o.kind == "player":
                self.send(P.move(o.serial, o.x, o.y, o.z, o.d))     # live a 0x77 on his own serial a tile
                self._view()
            else:
                self._moved(o)
            if k["left"] > 0:
                k["next"] = self.t + self._val(kb.get("step_s", 0.1))
                hold = self.t + 0.2
            else:
                o.knock = None
        if o.knock is None:
            hold = max(self.t, k["t0"] + self._val(kb.get("hold_s", 0.5)) + kb.get("hold_tile_s", 0.0) * k["moved"])
        if o.kind == "pet":
            o.stun_until = max(o.stun_until, hold)
            o.rooted_until = max(o.rooted_until, hold)
        elif o.alive and not o.ghost:
            o.rooted_until = 0.0 if o.knock is None else o.rooted_until   # the hold's end set anew at the push's end
            self._root(o, hold - self.t, None, icon=HINDER_ICON)

    def _stun(self, o: Mob, sp: dict):
        """A stun rider (the skeletal lord's heavy attack: live 'Unable to Move or Take Actions' 2.6-3.0 s on each pet it
        hit, their next attack 2.7-3.2 s later, a hit meanwhile didn't end it): a pet neither steps nor fights for
        `hold_s`; Logan can't step (Hinder, icon 19) [INFERENCE: never seen on him]."""
        if not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        secs = self._val(sp["hold_s"])
        if o.kind == "pet":
            o.stun_until = max(o.stun_until, self.t + secs)
            o.rooted_until = max(o.rooted_until, self.t + secs)
            self._cancel_cast(o, "held")
        else:
            self._root(o, secs, sp.get("text"), icon=HINDER_ICON)
        self.count("stuns", o.name)

    def _poison(self, o: Mob, sp: dict, emote: bool = True):
        """A poison on `o` (on-hit `poison`, a burst's `poison` rider: the greater corpser's fumes): `damage_player` /
        `damage_pet` (else `damage`, 4) every `every_s` for `seconds`, not over one running; TEXT_POISONED over it, the
        cue the runner's cure reads."""
        if not o.alive or o.ghost or o.poison_until > self.t:
            return
        every = sp.get("every_s", 2.0)
        o.poison_until, o.poison_next = self.t + sp.get("seconds", 12), self.t + every
        dmg = sp.get("damage_player" if o.kind == "player" else "damage_pet", sp.get("damage", 4))
        o.spec = {**o.spec, "_poison_dmg": dmg, "_poison_every": every}
        if emote:
            self._overhead(o, tamer.TEXT_POISONED)
        self.count("poisoned", o.name)

    def _disease(self, o: Mob, sp: dict):
        """A disease on `o` from a burst: `ticks` of `tick_pet` / `tick_player` every `every_s`, beside any running
        (the purger's way); `text` on Logan (the anubite's 'You have been struck by an ancient blight!')."""
        if not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        tick = self.roll(sp["tick_player" if o.kind == "player" else "tick_pet"])
        o.diseases.append([self.t + sp["every_s"], sp["ticks"], tick, sp["every_s"]])
        if o.kind == "player" and sp.get("text"):
            self._sys(sp["text"])
        self.count("diseases", o.name)

    def _bleed_stack(self, o: Mob, sp: dict, src: str | None = None):
        """A stacked bleed on `o`: `tick_pet` / `tick_player` (else `tick`) every `every_s` for `seconds`, beside any
        running one (live the fins' and the buccaneer's: each application its own 5 ticks 3.0 s apart, 15 s, no
        refresh; docs/NOTES.md "Five more Tidal Tomb specials"); `text` on Logan. `src`: its caster's type (hurt)."""
        if not o.alive or o.ghost or o.kind not in ("player", "pet"):
            return
        tick = self.roll(sp.get("tick_player" if o.kind == "player" else "tick_pet", sp.get("tick")))
        every = sp.get("every_s", 3.0)
        # `song_pets` false: the pets' ticks as seen, no Song of Discordance cut (the rage daemon's: 43-48 with the song
        # at 0 % and at 19.1 % alike, docs/NOTES.md "Aegis Keep: levels 1-4 by hand")
        o.bleed_stacks.append([self.t + every, max(1, int(round(sp.get("seconds", 15.0) / every))), tick, every,
                               sp.get("kind", "bleed"), src, sp.get("song_pets", True)])
        if o.kind == "player" and sp.get("text"):
            self._sys(sp["text"])
        self.count("bleed_stacks", o.name)

    def _burst_art(self, sp: dict, at: tuple, until: float | None = None):
        """A burst's ground art (`art`: graphic, hue) on each tile of `at` with its first landing there, kept till its
        last `repeat` is past (+ `art.s`): the silicite's 0x6DFF hue 2450 put down with its first crash on the tile it
        lands round (docs/NOTES.md "Cavernam: the silicite's shards land where its target stood"; how long it stays
        [INFERENCE: not measured]). `until`: put down ahead of the hit (`art.mark_s`, art_due), kept till that landing."""
        art = sp["art"]
        for x, y in at:
            if any(it.get("kind") == "art" and (it["x"], it["y"]) == (x, y) and it["graphic"] == art["graphic"]
                   for it in self.items.values()):
                continue
            s = self._item_serial()
            z = self.stand_z(x, y, self.player.z)
            self.items[s] = {"kind": "art", "graphic": art["graphic"], "hue": art["hue"], "x": x, "y": y, "z": z,
                             "until": until if until is not None else
                             self.t + (sp.get("repeat", 1) - 1) * sp.get("repeat_s", 0.0) + art.get("s", 0.5)}
            if cheb((x, y), self.player.pos) <= VIEW:
                self.viewing_items.add(s)
                self.send(P.ground_item(s, art["graphic"], 1, x, y, z, hue=art["hue"]))

    def _spike_trap(self, pl: Mob, tr: dict):
        """Logan stepped onto a spike trap (the scenario's `traps`; live 2026-12-15 and 12-16, Ossuary level 3, 17
        trap lines): the spikes' art (`art`) for `art_s` at `art_offset` east and south of his tile, `art_dz` up, then
        `text`, then a stacked bleed (`bleed`: 5 every 3.0 s, 5 ticks). Players only (the pets crossed trap tiles
        behind him with no line and no number); the living only [INFERENCE: ServUO's traps skip the dead]."""
        off, z = tr["art_offset"], pl.z + tr["art_dz"]
        for g in tr["art"]:
            s = self._item_serial()
            self.items[s] = {"kind": "spikes", "graphic": g, "x": pl.x + off, "y": pl.y + off, "z": z,
                             "until": self.t + tr["art_s"]}
            self.viewing_items.add(s)
            self.send(P.ground_item(s, g, 1, pl.x + off, pl.y + off, z))
        self._sys(tr["text"])
        self._bleed_stack(pl, tr["bleed"])
        self.count("spike_traps", "set off")

    def _blood_set(self, pl: Mob, patch: dict):
        """Logan stepped onto a blood trap's hidden tile (the scenario's `blood_traps`; live 2026-12-18 21:32:57.84 at
        (7391, 1238), 2026-12-12 14:25:25.01 another player at (7474, 1253)): its first pulse `first_s` after, then every
        `every_s` for `active_s` (_blood_due); one going stays on till then."""
        bt = self.sc["blood_traps"]
        if patch["on"] is not None and self.t < patch["until"]:
            return
        patch["on"] = (pl.x, pl.y)
        patch["next"] = self.t + bt["first_s"]
        patch["until"] = self.t + bt["active_s"]
        self.count("blood_traps", "set off")

    def _blood_due(self):
        """A blood trap's pulse: on each of ours within `radius` of the tile it went off on, a stacked bleed (`bleed`,
        kind "blood trap") and the art (`art`: graphic, hue, `offset` east and south of the victim, for `s`)."""
        bt = self.sc["blood_traps"]
        for patch in self.blood:
            if patch["on"] is None or self.t + 1e-6 < patch["next"]:
                continue
            if self.t >= patch["until"]:
                patch["on"] = None
                continue
            patch["next"] += bt["every_s"]
            art, off = bt["art"], bt["art"]["offset"]
            for o in [o for o in self.team() if o.alive and not o.ghost and cheb(o.pos, patch["on"]) <= bt["radius"]]:
                self._bleed_stack(o, {**bt["bleed"], "kind": "blood trap"})
                s = self._item_serial()
                self.items[s] = {"kind": "art", "graphic": art["graphic"], "hue": art["hue"], "x": o.x + off,
                                 "y": o.y + off, "z": o.z, "until": self.t + art["s"]}
                if cheb((o.x + off, o.y + off), self.player.pos) <= VIEW:
                    self.viewing_items.add(s)
                    self.send(P.ground_item(s, art["graphic"], 1, o.x + off, o.y + off, o.z, hue=art["hue"]))
                self.count("blood_traps", o.name)

    def _trap_due(self):
        """The scouts' traps on their way (`trap_due`, the `traps` kind; docs/NOTES.md "Time Dungeon: level 1 by hand",
        live 4 casts): at `delay_s` after the emote `count` traps on standable tiles `scatter` (Chebyshev) from the tile
        of the one of us nearest it at the cast, never that tile; each shows its `marker`s in turn (0x0F3F hue 1109 for
        1.05 s, then hue 2406 for 0.47 s), then nothing: hidden till Logan steps onto it or `lifetime_s` is up."""
        t = self.t
        for e in [e for e in self.trap_due if e[0] <= t + 1e-6]:
            self.trap_due.remove(e)
            if e[1] == "mark":
                _, _, tile, marks = e
                g = marks[0]
                s = self._item_serial()
                self.items[s] = {"kind": "art", "graphic": g["graphic"], "hue": g["hue"], "x": tile[0], "y": tile[1],
                                 "z": tile[2], "until": t + g["s"]}
                if cheb(tile, self.player.pos) <= VIEW:
                    self.viewing_items.add(s)
                    self.send(P.ground_item(s, g["graphic"], 1, tile[0], tile[1], tile[2], hue=g["hue"]))
                if len(marks) > 1:
                    self.trap_due.append((t + g["s"], "mark", tile, marks[1:]))
                continue
            _, _, key, (ax, ay, az), sp = e
            lo, hi = sp.get("scatter", (1, 2))
            ring = [(ax + dx, ay + dy) for dx in range(-hi, hi + 1) for dy in range(-hi, hi + 1)
                    if lo <= max(abs(dx), abs(dy)) <= hi and (ax + dx, ay + dy) not in self.traps]
            self.rng.shuffle(ring)
            n, put = self.rng.randint(*sp.get("count", (1, 1))), 0
            for x, y in ring:
                if put >= n:
                    break
                z = self.stand_z(x, y, az)
                if abs(z - az) > 10 or not any(self.walk.can_walk(x, y, z, d) for d in range(8)):
                    continue
                self.traps[(x, y)] = {"set": sp["hit"], "until": t + self.rng.uniform(*sp["lifetime_s"]), "by": key}
                self.trap_due.append((t, "mark", (x, y, z), sp.get("marker") or []))
                put += 1
            self.count("trap_sets", "traps", put)

    def _set_trap_hit(self, pl: Mob, tile: tuple, tr: dict):
        """Logan stepped onto a scout's trap (`traps` kind; live 2026-12-17 21:21:54.77, n=1): spent; its `texts` to him,
        the spikes' art on its tile, and on each of us within `radius` of it the opener (`damage_player` /
        `damage_pet`, no song: kind "spike trap"), a stacked `bleed` and the `pierce` (his armor rating less `armor`
        for `seconds`; on a pet `pet_x` more damage taken for that long [INFERENCE: the pets' armor cut as the
        crushing fist's, +9 %]). The pets set none off (live both crossed one first with nothing)."""
        del self.traps[tile]
        if self.t >= tr["until"]:
            return                                                  # its time was up: nothing (live one stepped on later)
        h = tr["set"]
        for text in h.get("texts", []):
            self._sys(text)
        art = h.get("art")
        if art:
            s = self._item_serial()
            self.items[s] = {"kind": "spikes", "graphic": art["graphics"][0], "x": tile[0], "y": tile[1], "z": pl.z,
                             "until": self.t + art["s"]}
            self.viewing_items.add(s)
            self.send(P.ground_item(s, art["graphics"][0], 1, tile[0], tile[1], pl.z))
        pc = h.get("pierce") or {}
        for o in [o for o in self.team() if cheb(o.pos, tile) <= h.get("radius", 0)]:
            self.hurt(o, self._val(h["damage_player" if o.kind == "player" else "damage_pet"]), None, "spike trap")
            if not o.alive or o.ghost:
                continue
            if h.get("bleed"):
                self._bleed_stack(o, {**h["bleed"], "kind": "spike trap"}, tr.get("by"))
            if pc and o.kind == "player":
                o.pierce = (self.t + pc["seconds"], pc["armor"])
            elif pc:
                o.susceptible = [s for s in o.susceptible if s[0] > self.t] + [[self.t + pc["seconds"], pc["pet_x"],
                                                                               ("*",)]]
        self.count("spike_traps", "scout's set off")

    def _start_bleed(self, o: Mob, sp: dict):
        """A bleed: `tick` damage every `every_s` for `seconds` (the trip: 8-10 every 3 s, 5 ticks, then
        "You are no longer bleeding.")."""
        if not o.alive or o.ghost:
            return
        every = sp.get("every_s", 3.0)
        o.bleed = (sp.get("tick", [8, 10]), every)
        o.bleed_until, o.bleed_next = self.t + sp.get("seconds", 15.0), self.t + every

    def _fire_mark(self, tgt: Mob, sp: dict):
        """A forgotten soul's spell hit: fire (0x6D70) on the tile of whom it hit, `lifetime_s` (capture
        20261014_210020: 7 of them, 5.4-5.7 s, each at the instant of the hit; none hurt anyone on or beside
        it, so no damage here)."""
        s = self._item_serial()
        self.items[s] = {"kind": "fire", "graphic": sp["graphic"], "x": tgt.x, "y": tgt.y, "z": tgt.z,
                         "until": self.t + self.rng.uniform(*sp["lifetime_s"])}
        if cheb(tgt.pos, self.player.pos) <= VIEW:
            self.viewing_items.add(s)
            self.send(P.ground_item(s, sp["graphic"], 1, tgt.x, tgt.y, tgt.z))
        self.count("fire_marks", "on us" if tgt.kind == "player" else tgt.name)

    def _bubble_tile(self, m: Mob, sp: dict):
        """Where one of a grouper's bubbles lands: a standable tile at Chebyshev distance d from it, d drawn by `ring_w`
        (live, from the throw's origin a tile off the grouper: 0 7, 1 40, 2 90, 3 89, 4 61 of 287 throws), or None."""
        rng = self.rng
        for _ in range(8):
            d = rng.choices(range(len(sp["ring_w"])), weights=sp["ring_w"])[0]
            ring = [(dx, dy) for dx in range(-d, d + 1) for dy in range(-d, d + 1) if max(abs(dx), abs(dy)) == d]
            dx, dy = rng.choice(ring)
            x, y = m.x + dx, m.y + dy
            z = self.stand_z(x, y, m.z)
            if abs(z - m.z) <= 10 and any(self.walk.can_walk(x, y, z, k) for k in range(8)):
                return x, y, z
        return None

    def _bubble_land(self, ms: int, tile: tuple, sp: dict):
        """A thrown bubble lands: a ground item (`graphic`, `hue`) that pops `lifetime_s` later (_bubble_pop)."""
        s = self._item_serial()
        x, y, z = tile
        self.items[s] = {"kind": "bubble", "graphic": sp["graphic"], "hue": sp["hue"], "x": x, "y": y, "z": z,
                         "until": self.t + self.rng.uniform(*sp["lifetime_s"]), "by": ms, "sp": sp}
        if cheb((x, y), self.player.pos) <= VIEW:
            self.viewing_items.add(s)
            self.send(P.ground_item(s, sp["graphic"], 1, x, y, z, hue=sp["hue"]))
        self.count("bubbles", "thrown")

    def _mixture_land(self, ms: int, tiles: tuple, sp: dict):
        """An embalmer's mixture lands: a puddle (`graphic` + 0-5, `hue`) on each of `tiles`, gone `lifetime_s` later;
        with `ignite` `chance` it catches fire `after_s` after the emote (_mixture_ignite)."""
        for x, y, z in tiles:
            s = self._item_serial()
            g = sp["graphic"] + self.rng.randrange(6)
            self.items[s] = {"kind": "mixture", "graphic": g, "hue": sp["hue"], "x": x, "y": y, "z": z,
                             "until": self.t + sp["lifetime_s"], "by": ms}
            if cheb((x, y), self.player.pos) <= VIEW:
                self.viewing_items.add(s)
                self.send(P.ground_item(s, g, 1, x, y, z, hue=sp["hue"]))
        self.count("mixture", "thrown")

    def _mixture_ignite(self, ms: int, tiles: tuple, sp: dict):
        """A mixture's puddles catch fire all at once (live, mostly just after the phoenix's fire there): each of us on
        one of their tiles takes `damage_player` / `damage_pet` (null: none; live the pets on them 2 of 27)."""
        on = {(x, y) for x, y, _z in tiles}
        m = self.mobs.get(ms)
        for o in self.team():
            dmg = sp["ignite"].get("damage_player" if o.kind == "player" else "damage_pet")
            if dmg is None or o.pos[:2] not in on:
                continue
            before = o.hits
            self.hurt(o, self.roll(dmg), m if m is not None and m.alive else None, "mixture", ref=sp.get("ref"))
            who = "us" if o.kind == "player" else "pets"
            self.count("mixture", f"hits_{who}")
            self.count("mixture", f"damage_{who}", round(before - max(o.hits, 0)))
        self.count("mixture", "ignited")

    def _mud_drop(self, o: Mob, md: dict):
        """One puddle of a mud gargoyle's spray (Shadowspire Cathedral, docs/NOTES.md "Shadowspire Cathedral: seven visits
        by hand"): a ground item (`graphic`, `hue`) on a standable tile within `radius` of victim `o`, gone `lifetime_s`
        later; Logan stepping onto it is rooted (_mud_step)."""
        rng, r = self.rng, md["radius"]
        for _ in range(8):
            x, y = o.x + rng.randint(-r, r), o.y + rng.randint(-r, r)
            z = self.stand_z(x, y, o.z)
            if abs(z - o.z) <= 10 and any(self.walk.can_walk(x, y, z, k) for k in range(8)):
                s = self._item_serial()
                self.items[s] = {"kind": "mud", "graphic": md["graphic"], "hue": md["hue"], "x": x, "y": y, "z": z,
                                 "until": self.t + rng.uniform(*md["lifetime_s"]), "sp": md}
                if cheb((x, y), self.player.pos) <= VIEW:
                    self.viewing_items.add(s)
                    self.send(P.ground_item(s, md["graphic"], 1, x, y, z, hue=md["hue"]))
                self.count("mud", "puddles")
                return

    def _death_pool(self, m: Mob, sp: dict):
        """A lava elemental's death (Inferno; docs/NOTES.md "Inferno: dead in a lava pool"): `count` of the standable
        tiles within `radius` of where it died become a pool for `lifetime_s`, each with two ground items as live (the
        hued art `graphic` / `hue`, and the `glow` the runner reads as a field, agent_link.FIELD_GRAPHICS). Logan on a
        pool tile takes `first_player` `first_s` after he came onto it and `tick_player` every `every_s` after
        (_pool_tick); the pets take nothing (live 17.7 pet seconds on pool tiles, no tick)."""
        rng, r = self.rng, sp["radius"]
        tiles = []
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                x, y = m.x + dx, m.y + dy
                z = self.stand_z(x, y, m.z)
                if abs(z - m.z) <= 10 and any(self.walk.can_walk(x, y, z, k) for k in range(8)):
                    tiles.append((x, y, z))
        until = self.t + rng.uniform(*sp["lifetime_s"])
        self._pool_put(sp, rng.sample(tiles, min(len(tiles), rng.randint(*sp["count"]))), until,
                       ((sp["graphic"], sp["hue"]), (sp["glow"], 0)))
        self.count("pools", "made")

    def _pool_drop(self, m: Mob, pd: dict, c: tuple):
        """A burst's or a ranged attack's `pool` rider: for `lifetime_s` the standable tile `c` and, with `count`,
        `count` - 1 more within `radius` of it become pool tiles, each with a ground item (`graphic`, `hue`) as live;
        Logan on one takes its ticks (_pool_tick), set down as `m`'s. The boiler's boiling pools (3 round where its cast
        lands, one on its target's tile), the burning ash tree's fire (under one of us its volley hit) and the ossuarian
        pyromancer's fire field (under its fireball's victim)."""
        rng, r = self.rng, pd.get("radius", 0)
        z0 = self.stand_z(c[0], c[1], m.z)
        tiles = [(c[0], c[1], z0)]
        for _ in range(8 * pd.get("count", 1)):
            if len(tiles) >= pd.get("count", 1):
                break
            x, y = c[0] + rng.randint(-r, r), c[1] + rng.randint(-r, r)
            z = self.stand_z(x, y, z0)
            if (x, y) not in [t[:2] for t in tiles] and abs(z - z0) <= 10 \
                    and any(self.walk.can_walk(x, y, z, k) for k in range(8)):
                tiles.append((x, y, z))
        self._pool_put({**pd, "owner": m.serial}, tiles, self.t + rng.uniform(*pd["lifetime_s"]),
                       ((pd["graphic"], pd["hue"]),))
        self.count("pools", m.key)

    def _pool_put(self, sp: dict, tiles: list, until: float, art: tuple):
        """Pool tiles `tiles` [(x, y, z)] of block `sp` till `until`, an item of each (graphic, hue) of `art` on each."""
        for x, y, z in tiles:
            self.pool_tiles[(x, y)] = sp
            for graphic, hue in art:
                s = self._item_serial()
                self.items[s] = {"kind": "pool", "graphic": graphic, "hue": hue, "x": x, "y": y, "z": z, "until": until}
                if cheb((x, y), self.player.pos) <= VIEW:
                    self.viewing_items.add(s)
                    self.send(P.ground_item(s, graphic, 1, x, y, z, hue=hue))

    def _pool_tick(self, pl: Mob):
        """Logan on a pool tile (_death_pool, _pool_drop): the first number `first_s` after he came onto one, then one
        every `every_s` while he stands on one; off them the count starts over. A burst's pool's ticks are its owner's
        (`owner`: player_damage_by), a lava pool's "pool"."""
        sp = self.pool_tiles.get((pl.x, pl.y)) if self.pool_tiles else None
        if sp is None or pl.ghost or not pl.alive:
            self.pool_next = None
            return
        if self.pool_next is None:
            self.pool_next = (self.t + sp["first_s"], "first_player")
        elif self.t >= self.pool_next[0]:
            self.hurt(pl, self.roll(sp[self.pool_next[1]]), self.mobs.get(sp.get("owner")), "pool")
            self.count("pools", "ticks")
            self.pool_next = (self.pool_next[0] + sp["every_s"], "tick_player")

    def _mud_step(self):
        """Logan stepped onto a mud puddle: Entangle for its `hold_s` with its `text`, at its `chance` a step (live 8 of
        16 steps onto one)."""
        pl = self.player
        md = next((it["sp"] for it in self.items.values() if it.get("kind") == "mud" and (it["x"], it["y"]) == pl.pos[:2]),
                  None)
        if md is not None and self.rng.random() < md["chance"]:
            self._root(pl, md["hold_s"], md["text"])
            self.count("mud", "entangled")

    def _bubble_pop(self, it: dict):
        """A bubble pops: each of us within `radius` of it not hit by a bubble in the last `immune_s` (live: none of 50
        within 2.5 s of a hit) takes `damage_player` / `damage_pet` with `chance`[distance]."""
        sp, m = it["sp"], self.mobs.get(it["by"])
        for o in self.team():
            d = cheb((it["x"], it["y"]), o.pos)
            if d > sp["radius"] or self.t - self.bubble_hit_t.get(o.serial, -1e9) < sp["immune_s"] \
                    or self.rng.random() >= sp["chance"][d]:
                continue
            self.bubble_hit_t[o.serial] = self.t
            before = o.hits
            self.hurt(o, self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"]),
                      m if m is not None and m.alive else None, "bubble", ref=sp.get("ref"))
            who = "us" if o.kind == "player" else "pets"
            self.count("bubbles", f"hits_{who}")
            self.count("bubbles", f"damage_{who}", round(before - max(o.hits, 0)))

    def _abilities(self, m: Mob, tgt: Mob, spec: dict):
        """Timed specials while fighting (scenario `specials`, each with its evidence): the Charge, the
        transfix, the wail, the bursts, the Vanish, the apparition's blink, the vampires' feed; Tidal Tomb's ooze aura,
        the nest crab's brood and the lowtide scavenger's large swing."""
        t = self.t
        for sp in spec.get("specials", []):
            kind = sp["kind"]
            key = sp.get("id", kind)                     # a burst's `id`: its own cooldown (a type with two bursts)
            if kind not in TIMED or t < m.cd.get(key, 0.0):
                continue
            if kind == "charge":
                if m.charge_at is not None or cheb(m.pos, tgt.pos) > sp.get("range", 12) or not self.can_see(m, tgt) \
                        or (sp.get("mounted") and m.dismounted):
                    continue
                # live: '*charges*', then the jump and its hit 0.8-1.1 s later (scenario note)
                m.cd[kind] = t + sp["cooldown_s"] * self.rng.uniform(0.9, 1.1)
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                self._overhead(m, "*charges*")
                m.charge_at = (t + self.rng.uniform(*sp.get("delay_s", (0.0, 0.0))), tgt.serial, sp)
            elif kind == "dive":
                # the kelpdwellers' (docs/NOTES.md "Tidal Tomb: the kelpdwellers dive"): on its own clock, `every_s` from dive
                # to dive; a dive `after` a burst (the voidfins') is called by it (_burst)
                if sp.get("after"):
                    continue
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                m.dive_at = (t, sp)
                self._dive(m)
                return
            elif kind == "transfix":
                m.cd[kind] = t + sp["every_s"] * self.rng.uniform(0.9, 1.1)
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                self._overhead(m, "*attempts to transfix*")
                pets = [p for p in self.pets() if p.alive and not p.ghost and p.held_until <= t
                        and cheb(p.pos, m.pos) <= sp.get("range", 12)]
                pl, share = self.player, sp.get("player_share", 0.0)
                me_ok = share > 0 and not pl.ghost and pl.held_until <= t and cheb(pl.pos, m.pos) <= sp.get("range", 12)
                if (pets or me_ok) and self.rng.random() < sp["chance"]:
                    if me_ok and (not pets or self.rng.random() < share):
                        self.transfix_player(self.rng.uniform(*sp["player_s"]))
                    else:
                        self._transfix(self.rng.choice(pets), sp, m)
            elif kind == "wail":
                # corpsebride: an area hit 0.4 s after the emote (scenario note)
                m.cd[kind] = t + sp["every_s"] * self.rng.uniform(0.99, 1.01)
                self._ev("ability", by=m.serial, kind=kind, v=None)
                self._overhead(m, "*wails*")
                near, far = sp.get("radius", 1), sp.get("far_r", 0)
                for o in self.team():
                    d = cheb(o.pos, m.pos)
                    p = sp.get("near_chance", 1.0) if d <= near else sp.get("far_chance", 0.0) if d <= far else 0.0
                    if p and self.rng.random() < p:
                        dmg = sp.get("damage_player" if o.kind == "player" else "damage_pet", sp.get("damage"))
                        self.hurt(o, self.roll(dmg), m, "wail", ref=sp.get("ref"))
            elif kind == "traps":
                # an apostate scout's '*sets spike traps*' (_trap_set): hidden traps round the one of us nearest it
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                near = [o for o in self.team() if cheb(o.pos, m.pos) <= sp.get("reach", 12)]
                if not near:
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                on = min(near, key=lambda o: (cheb(o.pos, m.pos), o.kind != "pet"))
                self._ev("ability", by=m.serial, kind=kind, v=on.serial)
                self._overhead(m, sp["text"])
                m.rooted_until = max(m.rooted_until, t + sp.get("still_s", 0.0))
                if sp.get("action") is not None and m.serial in self.viewing:
                    self.send(P.animation(m.serial, sp["action"]))
                self.trap_due.append((t + sp.get("delay_s", 0.0), "set", m.key, on.pos, sp))
            elif kind == "burst":
                if sp.get("on_blink") or sp.get("on_hit") or sp.get("on_hurt"):
                    continue                             # the apparition's: only where its blink lands; the orb: on a
                    #                                      hit; the rage daemon's: when hurt (_on_hurt_burst)
                # reanimated daemon (20261014_221341): bones around it out to ~5 tiles, one hit on each of us
                if key not in m.cd:
                    # `first_early`: with its `p` the first one comes `s` after the war flag instead (the idols' volley:
                    # a third at the wake, docs/SIM.md "Mount Petram: the strip pass's parity")
                    early = sp.get("first_early")
                    m.cd[key] = t + self.rng.uniform(*(early["s"] if early and self.rng.random() < early["p"]
                                                       else sp["first_s"]))
                    continue
                if sp.get("homing") and self._burst_target(m, sp, tgt) is None:
                    continue                             # a homing one goes off once its target is in reach and sight
                picks = sp.get("target") in ("player", "random") or sp.get("prefer_unpoisoned")
                if picks:
                    # one that picks its own victim at the cue (the corpser's fumes, the air elemental's spell on
                    # Logan, the bloodskipper's breath) goes off once there is one in its reach
                    aim = self._burst_target(m, sp, None if sp.get("prefer_unpoisoned") or sp.get("target") == "random"
                                             else tgt)
                    if aim is None:
                        continue
                m.cd[key] = t + sp["every_s"] * self.rng.uniform(0.9, 1.1)
                if sp.get("text"):
                    self._overhead(m, sp["text"])        # the Ossuary's: its emote, the hit `delay_s` later
                if sp.get("still"):
                    # no step of its own until the hit (the executioner's wind-up: none of 67 moved live)
                    m.rooted_until = max(m.rooted_until, t + sp.get("delay_s", 0.0))
                if sp.get("action") is not None and m.serial in self.viewing:
                    # Cavernam's: no emote, only its cast animation (the silicite's action 12, the charoite's 11)
                    self.send(P.animation(m.serial, sp["action"], frames=sp.get("frames", 5)))
                if sp.get("roll"):
                    self._roll(m, sp, tgt)
                elif sp.get("telegraph_s"):
                    # the combustive zoas' scorch: its wind-up names its target's tile 3-4 s ahead, and it lands
                    # there on everyone of ours within its radius then (docs/NOTES.md "Tidal Tomb: the combustive
                    # zoas' spells"); the blightwalker's blight: `pieces` of gore onto tiles within `scatter` of its
                    # target's, bursting on each of us within its radius of any (docs/NOTES.md "The Ossuary: the
                    # blightwalker's disease (2026-12-15)")
                    on = self._burst_target(m, sp, tgt)
                    if on is not None:
                        self._ev("ability", by=m.serial, kind="windup", v=on.serial)
                        fx = sp.get("telegraph_effect") or {}
                        sc = fx.get("scatter", 0)
                        tiles = tuple((on.x + self.rng.randint(-sc, sc), on.y + self.rng.randint(-sc, sc))
                                      for _ in range(fx.get("pieces", 1))) if sc else ((on.x, on.y),)
                        # `flight_tile_s`: the landing later by that a tile from it (the anubite's spray); `aim`
                        # "center": the hit on those within its radius of its target's tile, the pieces only drawn
                        # round it (the anubite's: 0 of ours 2 off its target blighted)
                        hit_at = ((on.x, on.y),) if fx.get("aim") == "center" else tiles
                        land = t + self.rng.uniform(*sp["telegraph_s"]) + sp.get("flight_tile_s", 0.0) * cheb(m.pos, on.pos)
                        self.delayed.append((land, m.serial, sp, hit_at))
                        if (sp.get("art") or {}).get("mark_s"):
                            # an item on the landing tile till the hit (`art.mark_s` before it): the Winterlands
                            # shardling's crystal shard from its cue, the kobold engineer's ticking device 1.0-1.8 s
                            # after its emote (harness/data/sim/winterlands.json), read live as a ground mark
                            # (tamer.ITEM_MARKS)
                            self.art_due.append((max(t, land - self.rng.uniform(*sp["art"]["mark_s"])), sp, hit_at, land))
                        if sp.get("dig"):
                            # a dig (the radiant burrowbug's Fiery Dig, docs/NOTES.md "The Ossuary: the radiant
                            # burrowbug's Fiery Dig"): it stands `under_s`, goes under (0x1D) and comes up on the tile
                            # its target stood on at the emote with the hit (the delayed burst: _dig_up)
                            under = t + self.rng.uniform(*sp["dig"]["under_s"])
                            m.dig_land = (under, hit_at[0])
                            m.rooted_until = max(m.rooted_until, under)
                        if fx and m.serial in self.viewing:
                            # live: from (it + offset) to (the tile + offset) (the scorch's 1, the gore's 0), no
                            # source or target, 15 over its z; `lag_s` after the emote (the anubite's: 0.18-0.25 s)
                            k = fx.get("offset", 1)
                            pkts = [P.effect(0, 0, 0, fx["graphic"], m.x + k, m.y + k, m.z + 15, x + k, y + k,
                                             on.z + 15, speed=2, hue=fx["hue"]) for x, y in tiles]
                            if fx.get("lag_s"):
                                self.fx_due.append((t + fx["lag_s"], m.serial, pkts))
                            else:
                                for pkt in pkts:
                                    self.send(pkt)
                elif sp.get("cue_tile"):
                    # the silicite's shards: each crash round the tile its target stood on at the cast, wherever that one
                    # walks after (live, 573 of 576 of ours hit at a crash if and only if within 2 of that tile; its
                    # target walking off spared; docs/NOTES.md "Cavernam: the silicite's shards land where its target
                    # stood (2026-12-17)"); none once it is dead (the dispatch)
                    on = self._burst_target(m, sp, tgt)
                    if on is not None and sp.get("aim_s"):
                        # `aim_s`: the tile is its target's that long after the cue, the landing `flight_tile_s` a
                        # tile from it later (the frigid hornbeast's frost: thrown at 0.45-0.54 s, docs/SIM.md
                        # "Cavernam: the frigid hornbeast's frost blast"); the delayed list's ("aim", serial)
                        self.delayed.append((t + sp["aim_s"], m.serial, sp, ("aim", on.serial)))
                    elif on is not None:
                        at, pl = ((on.x, on.y),), self.player
                        if sp.get("stray_player") and pl.alive and not pl.ghost and cheb(m.pos, pl.pos) <= sp["reach"] \
                                and self.rng.random() < sp["stray_player"]:
                            # its tiles fall near every one of ours in its reach, now and then on Logan's own (the blood
                            # sorcerer's bloodstorm)
                            at += ((pl.x, pl.y),)
                        for i in range(sp.get("repeat", 1)):
                            self.delayed.append((t + sp.get("delay_s", 0.0) + i * sp.get("repeat_s", 0.0), m.serial,
                                                 sp, at))
                elif sp.get("delay_s") or sp.get("repeat"):
                    # `repeat` hits `repeat_s` apart (a hierarch's channelled fire): each one checks its reach then;
                    # `flight_tile_s` later by that a tile from its target (the firebrand's bomb). One that picks its
                    # own victim (`target` "player", `prefer_unpoisoned`) picks it at the cue
                    aim = aim if picks else tgt
                    fly = sp.get("flight_tile_s", 0.0) * cheb(m.pos, aim.pos)
                    for i in range(sp.get("repeat", 1)):
                        self.delayed.append((t + sp.get("delay_s", 0.0) + fly + i * sp.get("repeat_s", 0.0), m.serial,
                                             sp, aim.serial))
                else:
                    self._burst(m, sp, tgt)
                dive = next((d for d in spec.get("specials", []) if d["kind"] == "dive" and d.get("after") == key), None)
                if dive is not None and m.dive_at is None and self.rng.random() < dive.get("chance", 1.0):
                    m.dive_at = (t + self.rng.uniform(*dive["delay_s"]), dive)
            elif kind == "vanish":
                if kind not in m.cd:                     # the first one comes a while into the fight
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["cooldown_s"])
                self._ev("ability", by=m.serial, kind=kind, v=None)
                m.hidden_until = t + self.rng.uniform(*sp["hidden_s"])
                m.backstab = sp.get("backstab")
                if m.serial in self.viewing:
                    self.send(P.delete(m.serial))
                    self.viewing.discard(m.serial)
                return
            elif kind == "blink":
                # an apparition (scenario note): every ~8 s from its waking, gone a moment, back on its target's
                # tile with its area hit, whether the target was beside it or across the room
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                if cheb(m.pos, tgt.pos) > sp.get("range", 12):
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["cooldown_s"])
                on = tgt
                if sp.get("player_p") is not None:
                    # the Winterlands' tree spirit: beside Logan `player_p` of the time, else beside a pet, whomever it fights
                    near = [o for o in self.team() if o.alive and not o.ghost and cheb(o.pos, m.pos) <= sp.get("range", 12)]
                    me = [o for o in near if o is self.player]
                    pick = me if me and self.rng.random() < sp["player_p"] else [o for o in near if o is not self.player]
                    on = self.rng.choice(pick or near or [tgt])
                self._ev("ability", by=m.serial, kind=kind, v=on.serial)
                if sp.get("text", "*phases*"):
                    self._overhead(m, sp.get("text", "*phases*"))
                m.hidden_until, m.blink_to = t + self.rng.uniform(*sp["hidden_s"]), on.serial
                if m.serial in self.viewing:
                    self.send(P.delete(m.serial))
                    self.viewing.discard(m.serial)
                return
            elif kind == "feed":
                # a vampire beside its target: '*attempts to feed*', then maybe '*feeds*' and quick ticks on it
                if m.feed is not None or cheb(m.pos, tgt.pos) > 1:
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                self._overhead(m, "*attempts to feed*")
                m.feed = [t + self.rng.uniform(*sp["delay_s"]), None, tgt.serial, sp]
            elif kind == "ooze":
                # an oozing noughtilus (Tidal Tomb scenario note): its Ooze Aura, 4 bursts 0.3 s apart on
                # everyone within 2 tiles, every ~7-12 s from a while into the fight
                if kind not in m.cd:
                    early = sp.get("first_early")        # as a burst's (the greater frenzyfin's '*frenzies*')
                    m.cd[kind] = t + self.rng.uniform(*(early["s"] if early and self.rng.random() < early["p"]
                                                        else sp["first_s"]))
                    continue
                if m.pulse is not None or not any(cheb(o.pos, m.pos) <= sp["radius"] for o in self.team()):
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=None)
                if sp.get("text"):
                    self._overhead(m, sp["text"])        # the frenzyfins' '*frenzies*' (live: the rounds after it)
                m.pulse = [t + sp.get("delay_s", 0.0), sp["bursts"], sp]
            elif kind == "brood":
                # a dungeon-nest crab (Tidal Tomb scenario note): '*digs*', and a pincer crab '*emerges*'
                # beside it 0.5 s later and joins the fight, up to `max` of its own. With `surface_s` (its Dig) it digs
                # whatever its broodlings, goes under at the emerge and comes up on its target's tile that long after
                # the dig, its `on_blink` burst on each of us within reach there
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    if sp.get("chance") is not None and self.rng.random() >= sp["chance"]:
                        m.cd[kind] = float("inf")        # `chance`: the share of its kind that call any (the frozen dead)
                    continue
                if m.brood_at is not None or (not sp.get("surface_s") and sum(
                        1 for o in self.mobs.values() if o.alive and o.kind == "monster"
                        and o.spec.get("summoner") == m.serial) >= sp.get("max", 1)):
                    continue
                if sp.get("total") is not None and m.brood_n >= sp["total"]:
                    continue                             # `total`: that many in its life (Inferno's burn victim: 5 of 5, n=4)
                m.brood_n += 1
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=None)
                if sp.get("cue", "*digs*"):
                    self._overhead(m, sp.get("cue", "*digs*"))   # the Ossuary's summoners show none ("cue": "")
                m.brood_at = (t + sp.get("delay_s", 0.5), sp)
                if sp.get("surface_s"):
                    # up on the tile its target stands on as it goes under (`delay_s` from now), wherever that one walks
                    # after (the burst's `lock_note`); that one gone by then: where it stands now
                    m.dig = (t + self.rng.uniform(*sp["surface_s"]), tgt.serial, tgt.pos)
                    self.count("dig", "digs")
            elif kind == "large_swing":
                # a lowtide scavenger (Tidal Tomb scenario note): '*takes large swing*', 0.5 s later a hit on its
                # target beside it, and often a pincer crab '*emerges*' beside it then
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                if m.swing_at is not None or cheb(m.pos, tgt.pos) > 1:
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                self._overhead(m, "*takes large swing*")
                m.swing_at = (t + sp.get("delay_s", 0.5), tgt.serial, sp)
            elif kind == "rope":
                # a drowned swashbuckler (Tidal Tomb scenario note): '*adventurers rope*' with its target 2+ tiles off,
                # then on its target's tile 0.41-0.43 s later; no hit of its own, its swings go on
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                d = cheb(m.pos, tgt.pos)
                if m.charge_at is not None or d < sp["range_min"] or d > sp["range_max"] or not self.can_see(m, tgt):
                    continue
                m.cd[kind] = t + sp["cooldown_s"]
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                if m.serial in self.viewing:
                    self.send(P.animation(m.serial, sp.get("action", 9)))
                self._overhead(m, sp["text"])
                m.charge_at = (t + self.rng.uniform(*sp["delay_s"]), tgt.serial, sp)
            elif kind == "spray":
                # an ocean bedrock (Tidal Tomb scenario note): animation 18, 0.71 s later a wave down its 90-degree
                # frontal cone, one tile ring a 0.1 s, aimed at what it fights; a white wyrm's chill breath (Cavernam):
                # action 4 (the wyrmling's 5), 1.33 s later, 6 tiles, a ring a 0.05 s
                after = sp.get("after_swing_s")
                if after and (cheb(m.pos, tgt.pos) > 1 or m.swing_from is None):
                    continue                 # the greater headless's: only at what stands beside it, from its first swing on
                if after and m.cd.get(key + " swing") != m.swing_from:
                    m.cd[key + " swing"] = m.swing_from           # (since its war flag; its cooldown runs on through a peace)
                    m.cd[key] = max(m.cd.get(key, 0.0), m.swing_from + self.rng.uniform(*after))
                    continue
                if key not in m.cd:
                    m.cd[key] = t + self.rng.uniform(*sp["first_s"])
                    continue
                if m.spray is not None:
                    continue
                m.cd[key] = t + self.rng.uniform(*sp["every_s"])
                if sp.get("alt") and self.rng.random() < sp["alt"]["p"]:
                    # the greater headless's cleave: on its slam's turn now and then (live 3 of 43), its own shape
                    sp = {**sp, **{k: v for k, v in sp["alt"].items() if k != "p"}, "alt": None}
                self._face(m, tgt)
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                if m.serial in self.viewing:
                    self.send(P.animation(m.serial, sp.get("action", 18), frames=sp.get("frames", 8)))
                if sp.get("text"):
                    self._overhead(m, sp["text"])        # Time Dungeon's: its emote with the animation (live)
                if sp.get("still"):
                    # no step of its own till its last ring (live the earth elemental's 42 of 42, the headless's 1.0 s)
                    m.rooted_until = max(m.rooted_until, t + sp.get("still_s", sp["telegraph_s"]
                                                                    + sp["ring_s"] * (sp["radius"] - 1)))
                only = m.provoke[0] if m.provoke and m.provoke[0] in self.mobs else None
                # a `width` one (the crag daemon's wave) goes down a band along the line to its target's tile
                aim = (tgt.x - m.x, tgt.y - m.y) if (tgt.x, tgt.y) != (m.x, m.y) else nav.DIR_DELTA[m.d]
                m.spray = {"t0": t + sp["telegraph_s"], "c": m.pos, "d": m.d, "aim": aim, "sp": sp, "hit": set(),
                           "only": only}
                self.count("spray", "sprays")
                m.next_swing = max(m.next_swing, t + sp.get("swing_delay_s", 0.0))
            elif kind == "bubbles":
                # a clearwater grouper (Tidal Tomb scenario note): a volley of `count` bubbles `throw_s` apart onto tiles
                # round it (`ring_w`: the share at each distance), each popping `lifetime_s` after it lands (_bubble_pop)
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                for i in range(sp["count"]):
                    tile = self._bubble_tile(m, sp)
                    if tile is not None:
                        self.bubble_throws.append((t + i * sp["throw_s"] + sp.get("flight_s", 0.0), m.serial, tile, sp))
            elif kind == "mixture":
                # an ossuarian embalmer (Ossuary scenario note): its emote, then `count` puddles on standable tiles within
                # `radius` of a tile within 1 of its target, `land_s` later; with `ignite` `chance` they catch fire
                if kind not in m.cd:
                    m.cd[kind] = t + self.rng.uniform(*sp["first_s"])
                    continue
                m.cd[kind] = t + self.rng.uniform(*sp["every_s"])
                self._ev("ability", by=m.serial, kind=kind, v=tgt.serial)
                self._overhead(m, sp["text"])
                cx, cy, r = tgt.x + self.rng.randint(-1, 1), tgt.y + self.rng.randint(-1, 1), sp["radius"]
                spots = [(cx + dx, cy + dy) for dx in range(-r, r + 1) for dy in range(-r, r + 1)]
                tiles, n = [], self.rng.randint(*sp["count"])
                for x, y in self.rng.sample(spots, len(spots)):
                    z = self.stand_z(x, y, tgt.z)
                    if abs(z - tgt.z) <= 10 and any(self.walk.can_walk(x, y, z, k) for k in range(8)):
                        tiles.append((x, y, z))
                        if len(tiles) >= n:
                            break
                self.mixture_due.append((t + self.rng.uniform(*sp["land_s"]), m.serial, tuple(tiles), sp, "land"))
                ig = sp.get("ignite")
                if ig and self.rng.random() < ig["chance"]:
                    self.mixture_due.append((t + self.rng.uniform(*ig["after_s"]), m.serial, tuple(tiles), sp, "ignite"))
            elif kind == "rotation":
                # a boss's one timer (Marinerbane, Tidal Tomb scenario note): a move every `every_s` from `first_s` into
                # its fight, drawn by weight `w` among the `moves` whose `after_s` (since its first) has come: its emote,
                # then a wave of summons (`summon`), a barrage (`barrels`) or nothing more seen (the emote alone)
                if "rotation_t0" not in m.cd:
                    m.cd["rotation_t0"] = t
                    m.cd[key] = t + self.rng.uniform(*sp["first_s"])
                    continue
                m.cd[key] = t + self.rng.uniform(*sp["every_s"])
                since = t - m.cd["rotation_t0"]
                moves = [mv for mv in sp["moves"] if since >= mv.get("after_s", 0.0)]
                mv = self.rng.choices(moves, weights=[mv["w"] for mv in moves])[0]
                self._ev("ability", by=m.serial, kind=mv["id"], v=tgt.serial)
                self._overhead(m, mv["text"])
                self.count("boss_moves", mv["id"])
                if mv.get("summon"):
                    self.boss_due.append((t + self.rng.uniform(*mv["summon"]["delay_s"]), "wave", m.serial,
                                          mv["summon"], None))
                if mv.get("barrels"):
                    b, at = mv["barrels"], t
                    for _ in range(self.rng.randint(*b["count"])):
                        self.boss_due.append((at, "throw", m.serial, b, None))
                        at += self.rng.uniform(*b["throw_s"])

    def _boss_due(self, what: str, ms: int, sp: dict, tile):
        """A boss's rotation move comes due (_abilities "rotation"): a wave of summons, a barrel thrown, a barrel's blast.
        A dead boss's waves and throws in hand don't come [INFERENCE]; a barrel in the air lands all the same."""
        m = self.mobs.get(ms)
        if what == "boom":
            self._barrel_boom(m if m is not None and m.alive else None, sp, tile)
        elif m is not None and m.alive:
            if what == "wave":
                self._summon_wave(m, sp)
            else:
                self._barrel_throw(m, sp)

    def _summon_wave(self, m: Mob, sp: dict):
        """A boss's wave (`summon`): `count` monsters drawn by weight from `pool` on free tiles 1 to `radius` from it in
        its sight (live Marinerbane's deep dwellers 1-12 tiles off), each on its target at once and dying with it."""
        keys = list(sp["pool"])
        weights = [sp["pool"][k] for k in keys]
        for _ in range(self.rng.randint(*sp["count"])):
            tile = self._relocate_tile(m, (1, sp["radius"]))
            if tile == m.pos:
                continue
            key = self.rng.choices(keys, weights=weights)[0]
            self._add_summon(m, {"key": key, "text": sp.get("text", "")}, tile, with_summoner=True)
            self.count("boss_summons", key)

    def _barrel_throw(self, m: Mob, sp: dict):
        """One of a barrage's barrels: at one of us within `range` in its sight, picked at random; it bursts on that
        tile `flight_s` later (_barrel_boom)."""
        team = [o for o in self.team() if cheb(o.pos, m.pos) <= sp["range"] and self.can_see(m, o)]
        if not team:
            return
        tile = self.rng.choice(team).pos
        self.boss_due.append((self.t + self.rng.uniform(*sp["flight_s"]), "boom", m.serial, sp, tile))
        self.count("barrels", "thrown")

    def _barrel_boom(self, m: Mob | None, sp: dict, tile):
        """A barrel bursts: `damage_player` / `damage_pet` on each of us within `radius` of its tile (live 0, 3 and 4
        tiles hit, none of 11 at 5-10)."""
        for o in self.team():
            if cheb(o.pos, tile) > sp["radius"]:
                continue
            before = o.hits
            self.hurt(o, self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"]), m, "barrel",
                      ref=sp.get("ref"))
            who = "us" if o.kind == "player" else "pets"
            self.count("barrels", f"hits_{who}")
            self.count("barrels", f"damage_{who}", round(before - max(o.hits, 0)))

    def _size_up(self, m: Mob, by: Mob):
        """A boss's '*Increases in Size*' (`size_per_player`): the first damage from each player (a pet's is its
        owner's) adds that many hits (patch notes 2025-01-25, knowledge #5121: a mini boss 40,000 a damaging player;
        live Marinerbane said it 7, 11 and 10 times in its three fights, most in its first 15 s)."""
        who = self.player.serial if by.kind in ("player", "pet") else (by.owner if by.kind == "otherpet" else by.serial)
        if who in m.sized:
            return
        m.sized.add(who)
        m.hits += m.spec["size_per_player"]
        m.hits_max += m.spec["size_per_player"]
        self._overhead(m, "*Increases in Size*")
        self.count("boss_size", m.name)

    def _pulse_step(self, m: Mob):
        """One burst of an ooze aura under way: a hit on each of us within `radius` (the song cuts it as any
        creature damage), the next `burst_s` later."""
        when, left, sp = m.pulse
        for o in self.team():
            if cheb(o.pos, m.pos) <= sp["radius"]:
                self.hurt(o, self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"]), m, "ooze",
                          dtype=sp.get("damage_type"), ref=sp.get("ref"))
        m.pulse = [self._due(when, sp["burst_s"]), left - 1, sp] if left > 1 and m.serial in self.mobs else None

    def _face(self, m: Mob, tgt: Mob):
        """`m` turns toward `tgt` (a swing, a spray: live the bedrock's 0x77 direction pointed at its combatant)."""
        d = nav.facing(m.pos, tgt.pos)
        if d != m.d:
            m.d = d
            if m.serial in self.viewing and self._in_view(m):
                self.send(P.move(m.serial, m.x, m.y, m.z, m.d))

    def _spray_step(self, m: Mob):
        """An ocean bedrock's spray (a white wyrm's chill breath) under way: ring k (Chebyshev k from where it stood)
        of its 90-degree cone along its facing (nav.in_cone; with a `width`, the crag daemon's wave, of its band along
        the line to its target's tile, nav.in_band) is reached `ring_s` x (k - 1) after the wave starts;
        whoever of us stands on a reached tile in its sight then (within a tick of it: the wyrm's rings are 0.05 s
        apart, a tick 0.1 s) takes `damage_player` / `damage_pet`. Provoked, it sprays only the monster it was set on
        (`damage_provoked`, as measured, less the provocation's own multiplier `hurt` applies; else `damage_pet`)."""
        s, t = m.spray, self.t
        sp = s["sp"]
        c, d, r, ring = s["c"], s["d"], sp["radius"], sp["ring_s"]
        window = max(ring, TICK_S)
        if s["only"] is not None:
            o = self.mobs.get(s["only"])
            victims = [o] if o is not None and o.alive else []
        else:
            victims = self.team()
        for o in victims:
            if o.serial in s["hit"]:
                continue
            dx, dy = o.x - c[0], o.y - c[1]
            at = s["t0"] + ring * (max(abs(dx), abs(dy)) - 1)
            # `pad`: each tile that many past the cone's edge too, up to `pad_r` off it (the black ice's shards)
            inside = nav.in_band(s["aim"], dx, dy, r, sp["width"]) if sp.get("width") \
                else (dx, dy) in nav.cone_tiles(d, r, sp.get("pad", 0), sp.get("pad_r"))
            # `near_r`: the earth elemental's slam also lands round itself, whatever its facing (live 27 of 27 within 2)
            inside = inside or max(abs(dx), abs(dy)) <= sp.get("near_r", -1)
            # `wide`: out of that, within its `r` a chance `p` once a wave (the slams: live 3-4 off out of the cone Logan
            # hit 7 of 21 by the earth elemental, 9 of 32 by the headless; docs/SIM.md "Time Dungeon: the slams round
            # the slammer")
            wide = sp.get("wide")
            if not inside and wide and max(abs(dx), abs(dy)) <= wide["r"] and at <= t < at + window \
                    and o.serial not in s.setdefault("spared", set()):
                inside = self.rng.random() < wide["p"]
                if not inside:
                    s["spared"].add(o.serial)
            # `sight` false: through walls too (the earth elemental's slam: live 7 of 7 of ours in its shape out of its
            # sight by the map hit)
            if not inside or not at <= t < at + window or (sp.get("sight", True) and not self.can_see(m, o)):
                continue
            s["hit"].add(o.serial)
            if o.kind == "monster":
                dmg = self.roll(sp["damage_provoked"]) / max(1.0, self.sc["bard"].get("provoke_x", 1.0)) \
                    if sp.get("damage_provoked") else self.roll(sp["damage_pet"])
            else:
                dmg = self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"])
            before = o.hits
            self.hurt(o, dmg, m, "spray", ref=sp.get("ref"))
            if o.kind != "monster":
                who = "us" if o.kind == "player" else "pets"
                self.count("spray", f"hits_{who}")
                self.count("spray", f"damage_{who}", round(before - max(o.hits, 0)))
                if sp.get("knockback") and o.alive and not o.ghost:
                    self._knock(o, m, sp["knockback"])
        if t >= s["t0"] + ring * (r - 1):
            m.spray = None

    def _large_swing(self, m: Mob):
        """A large swing lands, if its target is still beside it: on each of us within `radius` of the target's tile (live
        everyone within 1 of the tile it faces, its target's: docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out"),
        `damage_player` on the player (measured on Logan; without it one of its melee hits) and `damage` on a pet
        (measured on the gravebug, as the type's melee); then a `brood` broodling with its chance, up to its `max` of
        the scavenger's own."""
        _, s, sp = m.swing_at
        m.swing_at = None
        tgt = self.mobs.get(s)
        if tgt is not None and tgt.alive and not tgt.ghost and cheb(m.pos, tgt.pos) <= 1 and m.calm_until <= self.t:
            team = self.team()
            for o in [o for o in team if cheb(o.pos, tgt.pos) <= sp.get("radius", 0)] if tgt in team else [tgt]:
                if o.kind == "player":
                    dmg = self.roll(sp["damage_player"]) if sp.get("damage_player") else self._melee_on(o, m.spec)
                else:
                    dmg = self.roll(sp["damage"])
                before = o.hits
                self.hurt(o, dmg, m, "melee")
                if o in team:
                    who = "us" if o.kind == "player" else "pets"
                    self.count("large_swing", f"hits_{who}")
                    self.count("large_swing", f"damage_{who}", round(before - max(o.hits, 0)))
        b = sp.get("brood")
        if b and m.alive and self.rng.random() < b["chance"] and sum(
                1 for o in self.mobs.values() if o.alive and o.kind == "monster"
                and o.spec.get("summoner") == m.serial) < b.get("max", 1):
            self._emerge(m, b)

    def _emerge(self, m: Mob, sp: dict):
        """A broodling (a nest crab's dig, a scavenger's large swing, an apophite spirit's death): a `key` monster on a
        free tile beside it (_add_summon)."""
        free = [(m.x + dx, m.y + dy) for dx, dy in nav.DIR_DELTA if not self._occupied(m.x + dx, m.y + dy)]
        tiles = [(x, y, self.stand_z(x, y, m.z)) for x, y in free]
        tiles = [p for p in tiles if abs(p[2] - m.z) <= 10 and any(self.walk.can_walk(*p, d) for d in range(8))]
        if not tiles:
            return
        # `with_summoner`: it dies with `m` (the corpus's parts: all at once with it, live 5 and 7 deaths in one packet)
        self._add_summon(m, sp, self.rng.choice(tiles), with_summoner=sp.get("with_summoner", False))
        self.count("broodlings", sp["key"])

    def _add_summon(self, m: Mob, sp: dict, tile: tuple, with_summoner: bool = False) -> Mob:
        """`m`'s summon on `tile` -> it: a `key` monster on its target at once; no spawn of its own (no respawn), a kill as
        any monster's unless `lifetime_s` (then it vanishes after that, no kill); `text` its emote (default '*emerges*',
        "" none); `with_summoner`: it dies when `m` dies (die)."""
        spec = {**self.sc["creatures"][sp["key"]], "summoner": m.serial, "with_summoner": with_summoner}
        x, y, z = tile
        hp = int(spec["hits"][0] if isinstance(spec["hits"], list) else spec["hits"])
        c = Mob(self._serial(), "monster", sp["key"], spec["name"], spec["body"], x, y, z, hits=hp, hits_max=hp,
                noto=spec.get("notoriety", 3), spec=spec, home=(x, y, z))
        c.target, c.next_think = m.target, self.t + THINK_S
        if sp.get("lifetime_s"):
            c.expires = self.t + self.rng.uniform(*sp["lifetime_s"])
        self.mobs[c.serial] = c
        self._view()
        if sp.get("text", "*emerges*"):
            self._overhead(c, sp.get("text", "*emerges*"))
        return c

    def _burst_target(self, m: Mob, sp: dict, tgt: Mob | None):
        """The one of us a `center` "target" burst centres on: its target, within `reach` and its sight; `target`
        "pet": a pet always, its target when that is a pet, else the pet of ours nearest it in reach and sight (live, the
        combustive zoas' scorch, lightning and volley: never centred on Logan, 0 of 174 scorches, even while its single
        spells were on him; 96 of 146 scorches on the pet nearest it). `target_sight` false: its target needn't be in its
        sight, only in reach (the hierarch's channelled ticks: 20 of 257 on targets our map had out of its sight;
        docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)"). Another player or
        their pet (OTHERS) it fights is a target too: its hit lands on each of us within the radius of that one (live
        2026-12-16 22:38:52, a silicite another player fought: Logan 2 off it, its shards -19). None: no burst."""
        team = self.team()
        sight = sp.get("target_sight", True)

        def ok(o):
            return (o in team or (o.kind in OTHERS and o.alive)) and cheb(m.pos, o.pos) <= sp["reach"] \
                and (not sight or self.can_see(m, o))
        if sp.get("target") == "player":
            # the greater air elemental's fireball and lightning: on Logan whatever it fights (6 of 6 live)
            return self.player if self.player in team and ok(self.player) else None
        if sp.get("target") == "random":
            # the bloodskipper's Blood Breath: any one of ours in its reach and sight whatever it fights (live on Logan 5
            # off while it fought a pet); at its landing the one picked at the cue
            if tgt is not None and tgt in team and ok(tgt):
                return tgt
            near = [o for o in team if ok(o)]
            return self.rng.choice(near) if near else None
        if sp.get("prefer_unpoisoned"):
            # the greater corpser's fumes: a pet of ours in reach, an unpoisoned one first (live 5 of 5), whatever it
            # fights (ours 11-12 off while it fought another player's), never Logan (0 of 26)
            if tgt is not None and tgt.kind == "pet" and ok(tgt):
                return tgt                       # at its landing: the pet picked at the cue
            pets = [o for o in team if o.kind == "pet" and ok(o)]
            clean = [o for o in pets if o.poison_until <= self.t]
            return self.rng.choice(clean or pets) if pets else None
        if sp.get("target") == "pet" and (tgt is None or tgt.kind != "pet" or not ok(tgt)):
            pets = [o for o in team if o.kind == "pet" and ok(o)]
            return min(pets, key=lambda o: cheb(m.pos, o.pos)) if pets else None
        if sp.get("at_player_p") and self.player in team and ok(self.player) and self.rng.random() < sp["at_player_p"]:
            # now and then Logan instead of the pet it fights (the drowned buccaneer's hook: alone on him 8 off, the pets
            # 1 and 4 from him spared, 2 of its 58 with him in its reach and sight)
            return self.player
        return tgt if tgt is not None and ok(tgt) else None

    def _burst(self, m: Mob, sp: dict, tgt: Mob | None = None, at: tuple | None = None):
        """One area hit on each of us within `radius`, or on `targets` of us there picked at random (`song_pets`
        false: the pets' share isn't cut by the Song of Discordance, as the apparition's live). `center` "target": on
        its target (one of us within `reach`; `target` "pet": _burst_target) and each of us within `radius` of that one,
        not round itself (the astral zoas' spell); `at` ((x, y), ...): on each of us within `radius` of any of those
        tiles (a telegraphed burst's named tiles, `telegraph_s`). `damage_pet` / `damage_player` null: no number on a pet / on
        Logan (a debuff or bleed only, or its numbers already in the type's swings: the biolumen shellpod's barrage on a
        pet beside it); `numbers` of them on each victim (the shellpod's barrage: two on Logan); `min_r`: none of us
        nearer its centre than that (the stoneshaper's far ticks, 3-11 tiles off it); `sight` (round itself): only those
        of us in its sight (the burning ash tree's volley: 0 of 9 of ours out of it hit, 103 of 114 in it).
        A `bleed` rider: a stacked bleed on each victim (`_bleed_stack`); a `disease` one (`_disease`, the anubite's
        blight); a `root` one (`_root`, the ossuarian hunters' net: no step for `hold_s`); a `mud` one (`_mud_drop`, the
        mud gargoyle's spray: a puddle near each victim that may root Logan when he steps into it); a `pool` one
        (_pool_drop: ground that burns Logan standing on it after, round its centre or under each victim). A `debuff`, a
        stack of `per_stack` for `duration_s` on each victim: "backlash" a fizzle chance (`_fizzles`), "festering" a heal cut
        (`heal`), "glowmark" extra threat drawn (`hurt`), "susceptible" more damage taken from the `from` types (`hurt`;
        each stack's time refreshed by the next, the combustive zoas' scorch), "cripple" less defense (`_cripple`)."""
        if at is not None:
            hit = [o for o in self.team() if any(cheb(o.pos, a) <= sp["radius"] for a in at)]
            if sp.get("art") and not sp["art"].get("mark_s"):
                self._burst_art(sp, at)           # (a `mark_s` one's lay there from before the hit: art_due)
        elif sp.get("center") == "target":
            # `homing` (the idols' volley): its bolts fly at the target it went off at (reach and sight checked then,
            # _abilities) and land on it wherever it is, while it is still in view (not through a teleporter)
            tgt = (tgt if tgt in self.team() and cheb(m.pos, tgt.pos) <= VIEW else None) if sp.get("homing") \
                else self._burst_target(m, sp, tgt)
            if tgt is None:
                return
            hit = [o for o in self.team() if cheb(o.pos, tgt.pos) <= sp["radius"]]
        else:
            hit = [o for o in self.team() if cheb(o.pos, m.pos) <= sp["radius"]
                   and (not sp.get("sight") or self.can_see(m, o))]
            if sp.get("provoke_only") and m.provoke:
                hit = []                         # provoked: on its provoke target alone (the curdler's scream, 2 of 2)
        if sp.get("min_r"):
            cs = at if at is not None else [tgt.pos if sp.get("center") == "target" else m.pos]
            hit = [o for o in hit if min(cheb(o.pos, c) for c in cs) >= sp["min_r"]]
        self._ev("ability", by=m.serial, kind="burst", v=None)
        if sp.get("targets") and len(hit) > sp["targets"]:
            hit = self.rng.sample(hit, sp["targets"])
        if sp.get("chance") is not None or sp.get("chance_player") is not None:
            # each one in reach hit with `chance`; Logan with `chance_player` if given (the ankheg's dig: the pets 33
            # of 34, Logan 10 of 17 within 3 of them)
            hit = [o for o in hit if self.rng.random() < (sp.get("chance_player", sp.get("chance", 1.0))
                                                           if o.kind == "player" else sp.get("chance", 1.0))]
        db = sp.get("debuff") or {}
        pd = sp.get("pool")
        if sp.get("self_buff") and hit:
            # the apostate soldier after its bash: faster swings and more armor for a while (its own buffs, live)
            m.buff_until, m.buff = self.t + sp["self_buff"]["duration_s"], sp["self_buff"]
        if pd and pd.get("at") == "center":
            # the boiler's boiling pools: put down where its cast lands whoever it hits, one on its centre's tile
            c = at[0] if at is not None else (tgt.x, tgt.y) if sp.get("center") == "target" else m.pos[:2]
            self._pool_drop(m, pd, c)
        for o in hit:
            dmg = sp.get("damage_player" if o.kind == "player" else "damage_pet")
            for _ in range(sp.get("numbers", 1) if dmg is not None else 0):
                before = o.hits
                self.hurt(o, self.roll(dmg), m, "burst",
                          song_pets=sp.get("song_pets", True), dtype=sp.get("damage_type"), ref=sp.get("ref"))
                if sp.get("count"):              # run.py's totals for it (the nest crab's dig): hits and damage
                    who = "us" if o.kind == "player" else "pets"
                    self.count(sp["count"], f"hits_{who}")
                    self.count(sp["count"], f"damage_{who}", round(before - max(o.hits, 0)))
                if not o.alive or o.ghost:
                    break
            if not o.alive or o.ghost:
                continue
            if sp.get("pressure") and ("chance" not in sp["pressure"] or self.rng.random() < sp["pressure"]["chance"]):
                self._pressure(o, sp["pressure"])
            if sp.get("bleed") and self.rng.random() < sp["bleed"].get("chance", 1.0):
                self._bleed_stack(o, sp["bleed"], m.key)
            if sp.get("disease"):
                self._disease(o, sp["disease"])
            if sp.get("root"):
                self._root(o, sp["root"]["hold_s"], sp["root"].get("text"), sp["root"].get("emote"))
            if sp.get("mud"):
                self._mud_drop(o, sp["mud"])
            if sp.get("poison"):
                self._poison(o, sp["poison"])
            if sp.get("stun"):
                self._stun(o, sp["stun"])
            if sp.get("knockback"):
                self._knock(o, m, sp["knockback"])
            if sp.get("accuracy"):
                ac = sp["accuracy"]
                o.accuracy = [a for a in o.accuracy if a[0] > self.t] + [[self.t + ac["duration_s"], ac["per_stack"]]]
            if pd and pd.get("at") == "victim" and self.rng.random() < pd.get("chance", 1.0):
                self._pool_drop(m, pd, o.pos[:2])
            if db:
                stack = [self.t + db["duration_s"], db["per_stack"]]
                if db["kind"] == "backlash":
                    o.backlash = [b for b in o.backlash if b[0] > self.t] + [stack]
                elif db["kind"] == "festering":
                    o.festering = [b for b in o.festering if b[0] > self.t] + [stack]
                elif db["kind"] == "glowmark":
                    o.marks = [b for b in o.marks if b[0] > self.t] + [stack]
                elif db["kind"] == "cripple":
                    o.crippled = [b for b in o.crippled if b[0] > self.t] + [stack]
                elif db["kind"] == "susceptible":
                    o.susceptible = [[stack[0], v, keys] for exp, v, keys in o.susceptible if exp > self.t] \
                        + [stack + [tuple(db["from"])]]
                if o.kind == "player" and db.get("text"):
                    self._sys(db["text"])
                self.count(db["kind"], o.name)

    def _roll(self, m: Mob, sp: dict, tgt: Mob):
        """A burst's `roll` (the packed snow's '*packs snow*', docs/SIM.md "Winterlands: the packed snow's roll"): from its
        tile down the line to the tile its target stands on at the cue, `delay_s` after it, `flight_tile_s` a tile."""
        on = self._burst_target(m, sp, tgt)
        if on is None:
            return
        n = max(cheb(m.pos, on.pos), 1)
        path = [(round(m.x + (on.x - m.x) * i / n), round(m.y + (on.y - m.y) * i / n)) for i in range(n + 1)]
        self._ev("ability", by=m.serial, kind="roll", v=on.serial)
        start = self.t + sp["delay_s"]
        m.rooted_until = max(m.rooted_until, start)
        self.rolls.append({"m": m.serial, "sp": sp, "path": path, "to": on.pos, "t0": start, "done": set(),
                           "back": self.t + max(self.rng.uniform(*sp["roll"]["back_s"]),
                                                sp["delay_s"] + n * sp["flight_tile_s"])})

    def _roll_step(self):
        """The rolls under way: gone from view as it starts, each of ours on a tile of its line as it passes bowled over, one
        beside it (1 off) with `roll.edge_p`, once a roll; up again on the line's last tile at `back`. None from one
        dead, calmed or gone before it starts."""
        t, keep = self.t, []
        for r in self.rolls:
            m, sp = self.mobs.get(r["m"]), r["sp"]
            if m is None or not m.alive or (t < r["t0"] and m.calm_until > t):
                continue
            if t >= r["t0"] - 1e-6:
                if not m.hidden_until:
                    m.hidden_until = float("inf")
                    if m.serial in self.viewing:
                        self.send(P.delete(m.serial))
                        self.viewing.discard(m.serial)
                i = int((t - r["t0"] + 1e-6) / sp["flight_tile_s"])
                for o in self.team():
                    if o.serial in r["done"]:
                        continue
                    d = min(cheb(o.pos, p) for p in r["path"][max(0, i - 1):i + 1] or r["path"][-1:])
                    if i > len(r["path"]) or d > sp["radius"]:
                        continue
                    if d and (o.serial, "edge") in r["done"]:
                        continue
                    if d and self.rng.random() >= sp["roll"]["edge_p"]:
                        r["done"].add((o.serial, "edge"))        # spared beside it: only its own tile hits now
                        continue
                    r["done"].add(o.serial)
                    if o.kind == "player":
                        self._sys(sp["roll"]["line"])
                    self.hurt(o, self.roll(sp["damage_player" if o.kind == "player" else "damage_pet"]), m, "burst",
                              dtype=sp.get("damage_type"), ref=sp.get("ref"))
                if t >= r["back"]:
                    x, y = r["path"][-1]
                    self._teleport(m, (x, y, r["to"][2]))
                    m.hidden_until, m.next_swing = 0.0, max(m.next_swing, t)
                    self._moved(m)
                    continue
            keep.append(r)
        self.rolls = keep

    def _dig_up(self, m: Mob):
        """A dig's landing (`dig_land`): up on the tile its target stood on at the emote (live 7 of 7, on a pet or
        beside it), a swing at once. The delayed burst then hits each of us within its radius of that tile."""
        tile = m.dig_land[1]
        m.dig_land = None
        m.hidden_until, m.next_swing = 0.0, self.t
        self._teleport(m, (tile[0], tile[1], m.z))
        self._moved(m)

    def _fizzles(self, m: Mob) -> bool:
        """A pet's cast under Backlash fizzles: each live stack rolls its own chance (live, AlaFlambe 54 of 140 casts
        under it, 52.4 expected so, 0 of 2,480 without): no damage, no proc; the 0x3735 sparkle on it."""
        live = [v for exp, v in m.backlash if exp > self.t]
        m.backlash = [b for b in m.backlash if b[0] > self.t]
        if not live:
            return False
        keep = 1.0
        for v in live:
            keep *= 1.0 - v
        if self.rng.random() < keep:
            return False
        self._ev("fizzle", by=m.serial)
        self.count("fizzles", m.name)
        if m.serial in self.viewing:
            self.send(P.effect(3, m.serial, m.serial, 0x3735, m.x, m.y, m.z, m.x, m.y, m.z, 10, 30, 0, 0, 0, 0))
        return True

    def _dismount(self, m: Mob, sp: dict):
        """A rider's `dismount` (Aegis Keep's aegis bloodrider; docs/NOTES.md "Aegis Keep: levels 1-4 by hand"): at
        `at_hits` of its hits its `text` and `action`, its mount (`spawn`, a monster of its own) on its tile, aggressive
        `spawn_wake_s` later (its target taken then), the rider's `mounted` specials (its Charge) never again. Once a
        life."""
        m.dismounted = True
        self._ev("ability", by=m.serial, kind="dismount", v=None)
        self._overhead(m, sp["text"])
        if sp.get("action") is not None and m.serial in self.viewing:
            self.send(P.animation(m.serial, sp["action"], frames=sp.get("frames", 5)))
        mount = self._add_summon(m, {"key": sp["spawn"], "text": ""}, (m.x, m.y, m.z))
        mount.target, mount.next_think = None, self.t + self.rng.uniform(*sp.get("spawn_wake_s", (0.0, 0.0)))
        self.count("dismounts", m.key)

    def _on_hurt_burst(self, m: Mob, sp: dict):
        """A burst set off by damage it takes (`on_hurt`: {chance, min_gap_s}; the rage daemon's '*rage grows*', live
        36 of 49 in the packet of a number on it, at most one a 1.1 s, on while pacified; docs/NOTES.md "Aegis Keep:
        levels 1-4 by hand"): its `text` and `action` now, the burst `delay_s` later (while_calm). `grow`: its bleed's
        ticks x (1 + per_stack x (uses this life - 1)), the uses capped at `max_stacks`."""
        key, t = sp.get("id", "burst"), self.t
        if t < m.cd.get(key, 0.0) or self.rng.random() >= sp["on_hurt"]["chance"]:
            return
        m.cd[key] = t + sp["on_hurt"]["min_gap_s"]
        m.rage_n += 1
        self._ev("ability", by=m.serial, kind="burst", v=None)
        if sp.get("text"):
            self._overhead(m, sp["text"])
        if sp.get("action") is not None and m.serial in self.viewing:
            self.send(P.animation(m.serial, sp["action"], frames=sp.get("frames", 5)))
        g = sp.get("grow")
        if g and sp.get("bleed"):
            x = 1.0 + g["per_stack"] * (min(m.rage_n, g["max_stacks"]) - 1)
            b = sp["bleed"]
            sp = {**sp, "bleed": {**b, **{k: [v * x for v in b[k]] for k in ("tick_pet", "tick_player") if b.get(k)}}}
        self.delayed.append((t + sp.get("delay_s", 0.0), m.serial, sp, None))

    def _dematerialize(self, m: Mob, sp: dict):
        """A banshee hurt with the ability ready: '*dematerializes*', gone for a moment, back `jump` tiles
        from where it was, its target kept (scenario note)."""
        t = self.t
        self._cancel_cast(m, "hidden")
        self._ev("ability", by=m.serial, kind="dematerialize", v=m.target)
        m.cd["dematerialize"] = t + self.rng.uniform(*sp["cooldown_s"])
        self._overhead(m, "*dematerializes*")
        m.hidden_until, m.relocate = t + self.rng.uniform(*sp["hidden_s"]), tuple(sp["jump"])
        if m.serial in self.viewing:
            self.send(P.delete(m.serial))
            self.viewing.discard(m.serial)

    def _relocate_tile(self, m: Mob, jump) -> tuple:
        """A free floor tile `jump` (lo, hi) tiles from `m` in its sight, else where it stands [INFERENCE: random]."""
        lo, hi = jump
        for _ in range(60):
            dx, dy = self.rng.randint(-hi, hi), self.rng.randint(-hi, hi)
            if max(abs(dx), abs(dy)) < lo:
                continue
            x, y = m.x + dx, m.y + dy
            z = self.stand_z(x, y, m.z)
            if abs(z - m.z) > 20 or self._occupied(x, y, m.serial) \
                    or not any(self.walk.can_walk(x, y, z, d) for d in TELEPORT_DIRS) \
                    or not self.sight.can_see(m.pos, (x, y, z)):
                continue
            return (x, y, z)
        return m.pos

    def _dive(self, m: Mob):
        """A voidfin's dive (special `dive`, called `delay_s` after its `after` burst, the spin; a kelpdweller's by its own
        clock, _abilities): under at once (0x1D,
        its target kept), unseen and unhittable for `hidden_s`; the pets on it hold where they stand (_pet). Live
        (docs/NOTES.md "Tidal Tomb: the voidfin's dive"): 0x90A, ~0.5 s, sound 0x657 and the 0x1D, ~2.9 s under."""
        sp = m.dive_at[1]
        m.dive_at = None
        self._cancel_cast(m, "hidden")
        self._ev("ability", by=m.serial, kind="dive", v=m.target)
        self.count("dives", m.key)
        tail = sp.get("hidden_tail")              # (share, lo, hi): the longer ones, else `hidden_s` uniform
        secs = self.rng.uniform(*tail[1:]) if tail and self.rng.random() < tail[0] else self.rng.uniform(*sp["hidden_s"])
        m.hidden_until, m.surface = self.t + secs, sp
        if m.serial in self.viewing:
            self.send(P.delete(m.serial))
            self.viewing.discard(m.serial)

    def _surface(self, m: Mob):
        """The dive's end: up on a free floor tile `land_r` (rounded) from its target in the target's sight, the
        nearest such to where it went under (live median 2 from both), else where it went under. The spin's timer
        starts again (`spin_s`: live return -> spin 4.3 s median). With `travel_r`, never farther than that from where
        it went under (live 0-7 tiles, median 2, n=62, capture 20261219_115610): a target that got farther away meanwhile
        sees it up on the tile within that swim nearest to it, out of its strike's reach."""
        sp = m.surface
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if sp.get("after"):
            m.cd[sp["after"]] = self.t + self.roll(sp["spin_s"])
        if tgt is None or not tgt.alive or tgt.ghost:
            return
        r = max(1, int(round(self.roll(sp["land_r"]))))
        cap = sp.get("travel_r")

        def free(x, y, near_z):
            z = self.stand_z(x, y, near_z)
            if abs(z - near_z) > 15 or self._occupied(x, y, m.serial) \
                    or not any(self.walk.can_walk(x, y, z, d) for d in TELEPORT_DIRS):
                return None
            return z
        best = None
        for dx in range(-r, r + 1):
            for dy in range(-r, r + 1):
                if max(abs(dx), abs(dy)) != r:
                    continue
                x, y = tgt.x + dx, tgt.y + dy
                if cap is not None and cheb((x, y), m.pos) > cap:
                    continue
                z = free(x, y, tgt.z)
                if z is None or not self.sight.can_see(tgt.pos, (x, y, z)):
                    continue
                k = (cheb((x, y), m.pos), self.rng.random())
                if best is None or k < best[0]:
                    best = (k, (x, y, z))
        if best is None and cap is not None and cheb(m.pos, tgt.pos) > cap + r:
            for dx in range(-cap, cap + 1):
                for dy in range(-cap, cap + 1):
                    x, y = m.x + dx, m.y + dy
                    z = free(x, y, m.z)
                    if z is None or not self.sight.can_see(m.pos, (x, y, z)):
                        continue
                    k = (cheb((x, y), tgt.pos), self.rng.random())
                    if best is None or k < best[0]:
                        best = (k, (x, y, z))
        if best is not None:
            self._teleport(m, best[1])
            self._face(m, tgt)

    def _surface_strike(self, m: Mob):
        """...and its strike at once on its target, one number (`strike_pet` / `strike_player`, as taken live; `strike_chance`
        of them hit), from up to `strike_r` off; its plain melee is none (live no 0x2F from a voidfin in 506 stretches)."""
        sp, m.surface = m.surface, None
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if tgt is None or not tgt.alive or tgt.ghost or cheb(m.pos, tgt.pos) > sp.get("strike_r", 2):
            return
        if m.serial in self.viewing and sp.get("action") is not None:
            self.send(P.animation(m.serial, sp["action"]))
        if m.spec.get("swing_s"):
            m.next_swing = self.t + m.spec["swing_s"]        # it is this blow; the next one a swing later
        self._ev("ability", by=m.serial, kind="surface", v=tgt.serial)
        if self.rng.random() >= sp.get("strike_chance", 1.0):
            return
        self.hurt(tgt, self.roll(sp["strike_player" if tgt.kind == "player" else "strike_pet"]), m, "melee",
                  ref=sp.get("ref"))

    def _feed_step(self, m: Mob):
        """A feed under way: the attempt's outcome, then its ticks 0.5 s apart on the target. On Logan (`grip`): the
        grip's text and a hold for the ticks (_root; live 2026-11-02 16:28:02.11 a bottomfeeder's "The creature grips you
        and begins to feed!" with an "Unable to Move" buff on Logan, 2.6 s held among its fellows, docs/NOTES.md "Tidal
        Tomb: dead dashing for the teleporter")."""
        t = self.t
        when, left, s, sp = m.feed
        tgt = self.mobs.get(s) or (self.player if s == self.player.serial else None)
        if tgt is None or not tgt.alive or tgt.ghost or cheb(m.pos, tgt.pos) > 1:
            m.feed = None
            return
        if left is None:
            if self.rng.random() >= sp["chance"]:
                m.feed = None
                return
            self._overhead(m, "*feeds*")
            ticks = self.rng.randint(*sp["ticks"])
            m.feed = [t + sp.get("first_tick_s", 0.7), ticks, s, sp]
            if tgt.kind == "player" and sp.get("grip"):
                self._root(tgt, sp.get("first_tick_s", 0.7) + ticks * sp.get("tick_s", 0.5), sp["grip"])
            return
        self.hurt(tgt, self.roll(sp["tick"]) * self._taken_x(tgt, "feed"), m, "feed", ref=sp.get("ref"))
        m.feed = [self._due(when, sp.get("tick_s", 0.5)), left - 1, s, sp] if left > 1 else None

    def _charge(self, m: Mob, tgt: Mob, sp: dict):
        """Charge (knowledge #14625: teleports up to 12 tiles, hits up to 3 targets within 1 tile; live the
        jump onto or beside its target 1.0 s after '*charges*', each of us within a tile hit at once). A rope (no
        `damage`): the jump beside its target only. `onto` (Inferno, live 2026-12-15: 24 of 27 landings on its target's
        tile): onto its target's tile. `radius` (the colossal blazing beetle's 3): on its target and each of us within
        that of its target's tile instead of within 1 of the landing."""
        self._ev("ability", by=m.serial, kind="charge_land", v=tgt.serial)
        if sp.get("onto") and m.pos[:2] != tgt.pos[:2]:
            self._teleport(m, (tgt.x, tgt.y, tgt.z))
            self._moved(m)
        elif cheb(m.pos, tgt.pos) > 1:
            spots = [(tgt.x + dx, tgt.y + dy) for dx, dy in nav.DIR_DELTA
                     if not self._occupied(tgt.x + dx, tgt.y + dy)
                     and self.walk.can_walk(tgt.x, tgt.y, tgt.z, nav.direction((tgt.x, tgt.y), (tgt.x + dx, tgt.y + dy)))]
            if not spots:
                return
            to = min(spots, key=lambda p: cheb(p, m.pos))
            self._teleport(m, (to[0], to[1], tgt.z))
            self._moved(m)
        if sp.get("damage") is None:
            return                               # a rope: the landing only
        c, r = (tgt.pos, sp["radius"]) if sp.get("radius") else (m.pos, 1)
        hit = [tgt] + [o for o in self.team() if o is not tgt and cheb(o.pos, c) <= r]
        for o in hit[:sp.get("targets", 3)]:
            if o is tgt or cheb(o.pos, c) <= r:
                dmg = sp.get("damage_player", sp["damage"]) if o.kind == "player" else sp["damage"]
                self.hurt(o, self.roll(dmg), m, "charge", ref=sp.get("ref"))

    def transfix_player(self, seconds: float):
        """The vampire countess' transfix on us (live 2026-10-17 15:27:03 and 2026-10-20 19:23:23.04, Logan): the
        system line HELD_TEXT, every step denied and no item use for 11.1 s (both), then HELD_END_TEXT."""
        self._ev("ability", by=None, kind="transfix_hit", v=self.player.serial)
        self.player.held_until = self.t + seconds
        self._sys(HELD_TEXT)
        self.count("transfixed", self.player.name)

    def _transfix(self, pet: Mob, sp: dict, by: Mob):
        """The vampire countess' transfix: a hostile copy of one of our pets, named as the pet, on its
        tile, while the pet itself stands transfixed (no step, no swing) until the copy vanishes, after a
        hit on it at once. Live (scenario note): 9.9-11.0 s each; a copy walks and swings at the monsters'
        pace (`copy_step_s`, `swing_s`), not its pet's; a second one can come while the first is up (on
        the other pet)."""
        self._ev("ability", by=by.serial, kind="transfix_hit", v=pet.serial)
        spec = {"name": pet.name, "body": pet.body, "melee": sp["melee"], "swing_s": sp["swing_s"],
                "hit_chance": sp.get("hit_chance", 0.9), "step_s": sp.get("copy_step_s", pet.spec.get("step_s", 0.21)),
                "aggro_range": 12, "gold": [0, 0], "difficulty": sp.get("difficulty", 100.0),
                "melee_player": sp["melee_player"],
                "specials": [], "random_target": True, "copy_of": pet.serial, "summoner": by.serial}
        x, y, z = pet.pos
        hp = sp["hits"]
        c = Mob(self._serial(), "monster", "transfixed copy", pet.name, pet.body, x, y, z, hits=hp, hits_max=hp,
                noto=3, spec=spec, home=(x, y, z))
        c.expires = self.t + self.rng.uniform(*sp["lifetime_s"])
        c.next_think = self.t + self.rng.uniform(*sp.get("wake_s", (0.0, 0.0)))
        pet.held_until, pet.target = c.expires, None
        self.mobs[c.serial] = c
        self._view()
        self._overhead(c, "*transfixed*")
        if sp.get("pet_damage"):
            self.hurt(pet, self.roll(sp["pet_damage"]), by, "transfix")
        self.count("transfixed", pet.name)

    # ------------------------------------------------------------ pets
    def _pet(self, m: Mob):
        t = self.t
        owner = self.player
        follow = m.spec.get("follow", 1)
        if m.ghost or not m.alive:
            if t >= m.next_step and cheb(m.pos, owner.pos) > follow + 1:
                m.next_step = self._due(m.next_step, m.spec["step_s"])
                self._step_toward(m, owner.pos, follow + 1)
            return
        if m.held_until > t and any(o.spec.get("copy_of") == m.serial for o in self.mobs.values()):
            m.target = None                      # transfixed: live, no step and no attack animation
            self._cancel_cast(m, "held")
            return
        if m.stun_until > t:
            self._cancel_cast(m, "held")         # stunned or knocked back (Time Dungeon): its target kept
            return
        dv = next((a for a in m.spec.get("abilities", []) if a["name"] == "Devour"), None)
        if dv and m.hits < m.hits_max and t >= m.cd.get("Devour", 0.0):
            # live (3 captures): '*devours corpse*' every 15.0-15.2 s while a corpse is near, 60 of 67 times
            # mid-fight, then '+N' three times 0.5 s apart: its share of max hits (the Guide's Devour) x its healing perks
            c = next((s for s, it in self.items.items() if it.get("kind") == "corpse"
                      and cheb((it["x"], it["y"]), m.pos) <= dv["range"]), None)
            if c is not None:
                m.cd["Devour"] = t + pet_rules.cooldown(m.spec, dv["cooldown_s"])
                self._overhead(m, "*devours corpse*")
                tick = dv["heal_pct"] * m.hits_max / dv["ticks"]
                self.heal(m, tick, "devour")
                self.heals_due += [(t + k * dv["tick_s"], m, tick, "devour") for k in range(1, dv["ticks"])]
                self._swoop(m)
        if t >= m.next_think:
            m.next_think = t + THINK_S
            self._pet_think(m)
        tgt = self.mobs.get(m.target) if m.target is not None else None
        if tgt is not None and tgt.alive and tgt.hidden_until and (tgt.blink_to is not None or tgt.surface is not None) \
                and m.mode != "follow":
            return                               # its target blinked or dove: it holds (live 20261017_110506: the
            #                                      gravebug moved 0-1 tiles in the 1.6 s after 15 of 20 '*phases*'; a
            #                                      voidfin's dive: the pets 4 from its dive tile mid-dive, median)
        if tgt is not None and tgt.alive and not tgt.hidden_until and cheb(owner.pos, tgt.pos) <= m.spec.get("leash", 14):
            self._warm(m, True)
            self._pet_cooldowns(m, tgt)
            if tgt.serial in self.mobs and tgt.alive:
                self._pet_attack(m, tgt)
        else:
            m.target = None
            self._cancel_cast(m, "target")
            self._warm(m, False)
            if m.mode == "patrol" and m.patrol is not None:
                # live: they run to the spot and stay about it until called back (17:57:37-45)
                if t >= m.next_step and cheb(m.pos, m.patrol) > 0:
                    m.next_step = self._due(m.next_step, m.spec["step_s"])
                    self._step_toward(m, m.patrol, 0)
            elif m.mode != "stay" and t >= m.next_step and cheb(m.pos, owner.pos) > follow:
                m.next_step = self._due(m.next_step, m.spec["step_s"])
                self._step_toward(m, owner.pos, follow)
            if m.hits < m.hits_max and t - m.last_hurt_t > 10 and int(t / TICK_S) % int(REGEN_S / TICK_S) == 0:
                m.hits = min(m.hits_max, m.hits + 1)

    def _pet_think(self, m: Mob):
        """Guard: the nearest monster fighting us or the pets once it has closed in (`_closing`, GUARD_ENGAGE_R), one
        within its own `guard_engage_r` at once, or one hurt by us lately; kill: the given target; follow/stay: none (a monster hitting the pet itself is still fought
        back)."""
        owner = self.player
        if m.mode == "kill" and m.kill in self.mobs:
            m.target = m.kill
            return
        team = {o.serial for o in self.team()}
        hurt = lambda o: self.t - max(o.last_hurt_t, 0) < 5 and any(s in team for s in o.damage_by)
        on_us = [o for o in self.mobs.values() if o.kind == "monster" and o.alive and not o.hidden_until
                 and (o.target in team or hurt(o)) and cheb(o.pos, owner.pos) <= m.spec.get("leash", 14)]
        if m.mode == "guard":
            # it waits for one coming at us till it closes in (GUARD_ENGAGE_R); one hurt by us it takes at once
            run = (m.spec.get("guard_engage_r") or 0) if GUARD_CHARGE else 0
            near = [o for o in on_us if hurt(o) or cheb(o.pos, m.pos) <= run or self._closing(o)]
            if near and m.target not in {o.serial for o in near}:
                m.target = min(near, key=lambda o: (o.target != owner.serial, cheb(o.pos, owner.pos))).serial
            return
        if m.mode == "follow":
            m.target = None                      # following: it comes along, whatever hits it [INFERENCE]
            return
        if m.mode == "patrol" and m.patrol is not None and m.target is None:
            # live demo 2026-10-18: on arrival they attacked an idle monster 1-3 tiles from the spot (5 of 5); a caster
            # with a `patrol_take` takes it on the way once that close to it: live AlaFlambe's first cast after the
            # runner's 'All Patrol' came 6 from the monster (median, n=80), 4 from the spot (docs/SIM.md "Pets: where
            # they fight from")
            take = (m.spec.get("ranged") or {}).get("patrol_take")
            arrived = cheb(m.pos, m.patrol) <= 1
            near = [o for o in self.mobs.values() if o.kind == "monster" and o.alive and not o.hidden_until
                    and not o.spec.get("passive")
                    and cheb(o.pos, m.patrol) <= PATROL_TAKE_R and (arrived or take and cheb(o.pos, m.pos) <= take)
                    and self.can_see(m, o)] if arrived or take else []
            if near:
                m.target = min(near, key=lambda o: cheb(o.pos, m.pos)).serial
                return
        mine = [o for o in on_us if o.target == m.serial]
        if mine and m.target is None:
            m.target = min(mine, key=lambda o: cheb(o.pos, m.pos)).serial

    def _closing(self, o: Mob) -> bool:
        """A monster on one of us that a guarding pet takes on (GUARD_ENGAGE_R): within that of its target, or a caster
        with its target within its spell's range."""
        tgt = self.mobs.get(o.target)
        if tgt is None:
            return False
        d = cheb(o.pos, tgt.pos)
        ranged = o.spec.get("ranged")
        return d <= max(GUARD_ENGAGE_R, o.spec.get("melee_reach", 1)) or bool(ranged) and d <= ranged["range"]

    def _pet_attack(self, m: Mob, tgt: Mob):
        t = self.t
        if m.cast is not None:                   # standing to cast
            if t >= m.cast[0]:
                self._release(m, m.spec["ranged"])
            return
        spec = m.spec
        ranged = spec.get("ranged")
        d = cheb(m.pos, tgt.pos)
        if ranged and d <= ranged["range"] and self.can_see(m, tgt):
            if t >= m.next_swing:
                m.next_swing = self._due(m.next_swing, ranged["every_s"] * self.rng.uniform(0.85, 1.15))
                self._cast(m, tgt, ranged)
            # it holds where it has the shot: live in fights the phoenix stood 3+ tiles from Logan 57 % of the time
            # (one-second samples, 41 visits, 2026-10-20); kept within follow + 1 of him it was 11 %, and a charge
            # at it landed beside him (Logan within a tile of a charge's landing 17 % against the live 8 %)
            return
        if ranged and not spec.get("melee"):
            if t >= m.next_step:
                m.next_step = self._due(m.next_step, spec["step_s"])
                self._step_to_shot(m, tgt, ranged["range"])
            return
        if d <= 1:
            if spec.get("melee") and t >= m.next_swing:
                m.next_swing = self._due(m.next_swing, spec["swing_s"] * self.rng.uniform(0.9, 1.1))
                ctx = self._pet_ctx(m, tgt)
                m.accuracy = [a for a in m.accuracy if a[0] > t]       # a soldier's bash: its Accuracy Reduction
                # `defaults.pet_hit_x` {type: x}: the share of that chance a type leaves a melee pet, where live shows less
                # than the model's 0.95 (Tidal Tomb level 3's)
                hit = self.rng.random() < pet_rules.hit_chance(spec, ctx, tgt.target == m.serial) \
                    * (1.0 - sum(a[1] for a in m.accuracy)) * self.sc["defaults"].get("pet_hit_x", {}).get(tgt.key, 1.0)
                self._ev("swing", by=m.serial, v=tgt.serial, hit=hit)
                if hit:
                    self._pet_melee(m, tgt, ctx)
            return
        if t >= m.next_step:
            m.next_step = self._due(m.next_step, spec["step_s"])
            self._step_toward(m, tgt.pos, 1)

    def _pet_ctx(self, m: Mob, tgt: Mob | None = None) -> pet_rules.HitCtx:
        """What pet `m`'s perks see now (sim/pets.HitCtx), against `tgt` (its target, or the monster hitting it)."""
        t, pl = self.t, self.player
        recent = sum(1 for at in m.hurt_by.values() if t - at <= pet_rules.HURT_S)
        dom = m.dom.get(tgt.serial) if tgt is not None else None
        return pet_rules.HitCtx(
            hurt_10s=recent > 0, enemies_10s=min(3, recent), hp_frac=m.hits / m.hits_max if m.hits_max else 1.0,
            dist=cheb(m.pos, tgt.pos) if tgt is not None else 1,
            tamer_within_2=tgt is not None and not pl.ghost and cheb(m.pos, tgt.pos) <= pet_rules.NEAR_TARGET_R
            and cheb(pl.pos, tgt.pos) <= pet_rules.NEAR_TARGET_R,
            target_bleeding=tgt is not None and tgt.bleed_until > t,
            target_poisoned=tgt is not None and (tgt.poison_until > t or bool(tgt.pet_poisons)),
            target_web_t=tgt.web_t if tgt is not None else -1e9,
            target_diseased=tgt is not None and bool(tgt.diseases),
            afflicted=m.bleed_until > t or m.poison_until > t or bool(m.diseases), poisoned=m.poison_until > t,
            after_res=t - m.res_t <= pet_rules.AFTER_RES_S,
            tanks_alive=sum(1 for p in self.pets() if p.alive and not p.ghost and p.spec.get("class") == "tank"),
            aggroed_on_it=tgt is not None and tgt.target == m.serial,
            channel=self.vet_end is not None and cheb(m.pos, pl.pos) <= self.sc["vet"]["range"],
            medic=self.medic_until.get(m.serial, 0.0) > t, immunized=self.medic_until.get(m.serial, 0.0) > t,
            shield=m.shield_until > t, swoop=m.swoop_until > t, surge=m.surge_until > t,
            dom_hits=dom[0] if dom is not None and t - dom[1] <= pet_rules.DOMINANCE_RESET_S else 0,
            target_hex=tgt.hex if tgt is not None and tgt.hex_until > t else 0.0,
            hinder_10s=tgt is not None and t - m.hindered.get(tgt.serial, -1e9) <= pet_rules.OPPORTUNITY_S, now=t)

    def _patient_dr(self, m: Mob) -> float:
        """Logan as his own patient: the codex's Triage while a channel runs (doubled below 33 % hits), Combat Medic
        after one."""
        cx = self.codex
        d = cx["triage"] * (2 if m.hits < m.hits_max * pet_rules.TRIAGE_LOW else 1) if self.vet_end is not None else 0.0
        return d + (cx["combat_medic"] if self.medic_until.get(m.serial, 0.0) > self.t else 0.0)

    def _pet_melee(self, m: Mob, tgt: Mob, ctx: pet_rules.HitCtx):
        """A pet's melee hit landed: its numbers (sim/pets.melee_numbers) and their effects; Swoop spent, Dominance
        counted."""
        tspec = tgt.spec
        if tgt.buff_until > self.t and tgt.buff.get("armor"):
            tspec = {**tspec, "armor": (tspec.get("armor") or 0) + tgt.buff["armor"]}   # a soldier's after its bash
        nums, eff = pet_rules.melee_numbers(m.spec, tspec, ctx, self.rng)
        m.swoop_until = 0.0
        if "Dominance" in m.spec["pv"]:
            e = m.dom.get(tgt.serial)
            if e is None or self.t - e[1] > pet_rules.DOMINANCE_RESET_S:
                m.dom[tgt.serial] = [1, self.t]
            else:
                e[0] += 1
        for amount, _ in nums:
            self.hurt(tgt, amount, m)
        self._pet_effects(m, tgt, eff)

    def _pet_spell(self, m: Mob, victim: Mob):
        """A pet's cast landed (`_impact`): its numbers (sim/pets.spell_numbers, a Spellsurge waiting spent) and their
        effects."""
        ctx = self._pet_ctx(m, victim)
        nums, eff = pet_rules.spell_numbers(m.spec, victim.spec, ctx, self.rng)
        m.swoop_until = 0.0
        if ctx.surge:
            m.surge_until = 0.0
        for amount, _ in nums:
            if victim.serial not in self.mobs:
                break
            self.hurt(victim, amount, m, "spell")
        self._pet_effects(m, victim, eff)

    def _pet_disease_tick(self, tgt: Mob, pet: int, tick: float):
        """A tick of pet `pet`'s disease on `tgt`: the pet's own number, with its perks' damage bonus as it stands now
        (Opportunity's while it hindered the target), the Song of Provocation and a discord, unarmored (live, Tidal Tomb
        2026-12-23: 137-240 and 340-470 of ScarletUOhansson's, docs/SIM.md "The widows' damage against live")."""
        m = self.mobs.get(pet)
        if m is None:
            self.hurt(tgt, tick, None, "disease")
            return
        self.hurt(tgt, tick * (1 + pet_rules.damage_bonus(m.spec, self._pet_ctx(m, tgt))), m, "disease")

    def _pet_effects(self, m: Mob, tgt: Mob, eff: list):
        """A pet attack's effects (sim/pets.melee_numbers / spell_numbers): its heals (Metabolism, Feed, Carrion), a
        Spellsurge armed; on the target: Disease (its ticks as a monster's disease; Toxic's two at once), its poison (one
        running a pet, not refreshed [INFERENCE]), Bleed, Soak's cripple, Dreamlull's hex and hinder, Web's hinder (a
        cast under way lost); Trample's numbers on up to 2 other monsters near it."""
        t = self.t
        for kind, p in eff:
            if kind == "heal":
                self.heal(m, p["share"] * m.hits_max)
            elif kind == "surge":
                m.surge_until = t + p["window_s"]
            elif tgt.serial not in self.mobs or not tgt.alive:
                continue
            elif kind == "disease":
                ticks = p["ticks"]
                if p["double"]:
                    # Toxic: the first tick twice at once with the hit, the rest 5 s apart (live: 5, 10 and 15 s later)
                    for _ in range(2):
                        self._pet_disease_tick(tgt, m.serial, p["tick"])
                    ticks -= 1
                if ticks > 0 and tgt.serial in self.mobs:
                    tgt.diseases.append([t + p["every_s"], ticks, p["tick"], p["every_s"], m.serial])
            elif kind == "poison":
                if not any(pz[4] == m.serial for pz in tgt.pet_poisons):
                    tgt.pet_poisons.append([t + p["every_s"], p["ticks"], p["tick"], p["every_s"], m.serial])
                    self.count("pet_poisons", m.name)
            elif kind == "web":
                tgt.hinder_until = max(tgt.hinder_until, t + p["hinder_s"])
                tgt.web_t = m.hindered[tgt.serial] = t
                self._cancel_cast(tgt, "hinder")
                self._ev("ability", by=m.serial, kind="web", v=tgt.serial)
            elif kind == "bleed":
                if not tgt.bleed_until:
                    tgt.bleed = ((p["tick"], p["tick"]), p["every_s"])
                    tgt.bleed_until, tgt.bleed_next = t + p["seconds"], t + p["every_s"]
            elif kind == "soak":
                tgt.cripple, tgt.cripple_until = p["cripple"], t + p["seconds"]
            elif kind == "dreamlull":
                if tgt.hex_until <= t or p["hex"] >= tgt.hex:   # not stackable (Buff Bar #13536): the larger kept
                    tgt.hex, tgt.hex_until, tgt.hex_by = p["hex"], t + p["seconds"], m.serial
                tgt.hinder_until = max(tgt.hinder_until, t + p["hinder_s"])
                m.hindered[tgt.serial] = t
                self._cancel_cast(tgt, "hinder")
                self._ev("ability", by=m.serial, kind="dreamlull", v=tgt.serial)
            elif kind == "trample":
                near = sorted((o for o in self.mobs.values() if o.kind == "monster" and o.alive and o is not tgt
                               and not o.hidden_until and cheb(o.pos, tgt.pos) <= pet_rules.NEAR_TARGET_R),
                              key=lambda o: cheb(o.pos, tgt.pos))
                for o in near[:pet_rules.TRAMPLE_TARGETS]:
                    self.hurt(o, p["amount"] * pet_rules.physical_mitigation(m.spec, o.spec, self.rng), m)

    def _pet_cooldowns(self, m: Mob, tgt: Mob):
        """A fighting pet's cooldown abilities (sim/pets.py), each when its cooldown is over: Epic Barrage and Earth
        Breath on its target within their range and in sight, Earth Shield on itself; each use arms Swoop."""
        t = self.t
        for ab in m.spec.get("abilities", []):
            if ab["type"] != "cooldown" or ab["name"] == "Devour" or t < m.cd.get(ab["name"], 0.0):
                continue
            if ab["name"] == "Earth Shield":
                m.shield_until = t + ab["seconds"]
            elif "mult" in ab:
                if cheb(m.pos, tgt.pos) > ab["range"] or not self.can_see(m, tgt):
                    continue
                ctx = replace(self._pet_ctx(m, tgt), swoop=False)
                for amount, label in pet_rules.ability_numbers(m.spec, ab, tgt.spec, ctx, self.rng):
                    if tgt.serial not in self.mobs:
                        break
                    self.hurt(tgt, amount, m, label)
            else:
                continue
            m.cd[ab["name"]] = t + pet_rules.cooldown(m.spec, ab["cooldown_s"])
            self._ev("ability", by=m.serial, kind=ab["name"], v=tgt.serial)
            self._swoop(m)

    def _swoop(self, m: Mob):
        if "Swoop" in m.spec.get("pv", {}) and m.spec["has"]["cooldown"]:
            m.swoop_until = self.t + pet_rules.SWOOP_S

    def _step_to_shot(self, m: Mob, tgt: Mob, rng: int):
        """A ranged pet without a shot: a step on the way to the nearest tile within `rng` of its target that sees
        it. Live the phoenix went 10+ s without an attack in 1.5 % of the gravebug's fighting time (14 of 948 s an
        hour, 35 visits, 2026-10-20); stepping straight at the target, the simulator's stood 25 % of its targeting
        time behind a pillar or the gravebug in a gap, 2 tiles off and blind, while the gravebug fought alone."""
        if m.path:
            nxt = m.path.pop(0)
            if not self._occupied(nxt[0], nxt[1], m.serial) and cheb(nxt, m.pos) == 1:
                self._place(m, nxt)
                return
            m.path = []
        occ = {(o.x, o.y) for o in self.mobs.values() if o.alive and not o.ghost and o.serial != m.serial}
        path = pathfind.plan(self.walk, m.pos, _ShotGoal(self.sight, tgt.pos, rng), occupied=occ,
                             max_expand=4000, max_steps=40)
        if path and len(path) > 1:
            m.path = [tuple(p) for p in path[2:]]
            self._place(m, tuple(path[1]))

    # ------------------------------------------------------------ client packets
    def c2s(self, p: bytes, seq: int | None = None):
        pid = p[0]
        if pid == 0x02:
            self._walk(p)
        elif pid == 0xAD:
            self._speech(p)
        elif pid == 0x03 and p[8:].split(b"\x00", 1)[0].decode("ascii", "replace").strip().lower() == "[rope":
            self._rope()
        elif pid == 0x12 and len(p) > 4 and p[3] == 0x24:
            self._skill(int(p[4:-1].decode("ascii").split()[0]))
        elif pid == 0x6C:
            self._target(p)
        elif pid == 0x06:
            self._dclick(int.from_bytes(p[1:5], "big"))
        elif pid == 0x07:
            self._lift(int.from_bytes(p[1:5], "big"), int.from_bytes(p[5:7], "big"))
        elif pid == 0x08:
            self._drop(p)
        elif pid == 0xB1:
            self._gump_reply(p)
        elif pid == 0x72:
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "war mode"})
            self.send(P.warmode(bool(p[1])))
        elif pid == 0x05:
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "attack",
                                               "serial": hex(int.from_bytes(p[1:5], "big"))})
        elif pid == 0xBF and p[3:5] == b"\x00\x15":
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "context menu pick"})
        elif pid == 0xFF and p[3:7] == b"\x00\x00\x00\x04":
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "spell"})
        elif pid == 0x09:
            s = int.from_bytes(p[1:5], "big")
            m = self.mobs.get(s)
            if m is not None:
                self.send(P.says(s, m.name, m.name, kind=6, body=m.body))

    # walking
    def _walk(self, p):
        pl = self.player
        seq, d = p[2], p[1] & 7
        if pl.held_until > self.t or pl.rooted_until > self.t or self.rope_landing is not None:
            # transfixed, entangled (live 2026-10-30 18:29:29.18: the step after the pinch denied), or a rope's jump on
            # its way. A ghost walks (live 2026-11-29 17:17-17:18, the user's ghost to the healer at Prevalia)
            self.send(P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))
            return
        if self.paralyzed_until > self.t:
            self.send(P.cliloc(FROZEN_CLILOC), P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))
            return
        if self.hamstrung_until > self.t and self.t - self.last_step_t < HAMSTRING_STEP_S:
            self.send(P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))      # hamstrung: a walk's pace only
            return
        if d != pl.d:
            pl.d = d
            self.send(P.confirm_walk(seq))
            return
        # a one-way strip (`dirs` / `z`: Shadowspire's) fires on a move request from its tile, the way it fires: live all
        # 17 crossings in five captures, the step onto it confirmed and the next one from it denied with the move to the
        # other level (docs/NOTES.md "Shadowspire Cathedral: seven visits by hand", "The strips fire one way")
        tp = next((tp for tp in self.sc.get("teleporters", []) if ("dirs" in tp or "z" in tp)
                   and tuple(tp["from"][:2]) == (pl.x, pl.y)
                   and ("dirs" not in tp or d in tp["dirs"]) and ("z" not in tp or tp["z"][0] <= pl.z <= tp["z"][1])),
                  None)
        if tp is not None:
            self.send(P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))
            self.reds.player_teleported((pl.x, pl.y))
            self._move_party(tp["to"], follow_r=VIEW)
            self._view()
            return
        to = self.walk.can_walk(pl.x, pl.y, pl.z, d)
        # our own pets never block (the captures since 10-13: steps into GraveRobber's or AlaFlambe's tile went through
        # 1,257 of 1,278 times, 244 of 255 below full stamina, 14 with a shove's cliloc) [INFERENCE: the owner walks
        # through, or the pet steps aside first]
        # a ghost walks through every mobile [INFERENCE: ServUO Mobile.CanMoveOver, the dead move over anyone]
        blocker = None if to is None or pl.ghost else next((m for m in self.mobs.values() if m.alive and not m.ghost
                                                            and m.kind != "pet" and (m.x, m.y) == to[:2]
                                                            and m.serial != pl.serial), None)
        if to is None or (blocker is not None and pl.stam < pl.stam_max):
            self.metrics["denied_steps"] += 1
            self.send(P.deny_walk(seq, pl.x, pl.y, pl.z, pl.d))
            return
        if blocker is not None:
            # a shove (user 2026-10-22: "in Outlands I can run through mobs when I have full stamina, and they block me
            # when I don't"): live the cliloc, the confirm, then 0xA3 with SHOVE_STAM less
            self.metrics["shoves"] += 1
            by = self.metrics.setdefault("shoves_by", {})
            k = "player" if blocker.kind in ("other", "red") else blocker.key
            by[k] = by.get(k, 0) + 1
            self.send(P.cliloc(SHOVE_HIDDEN_CLILOC if blocker.hidden_until > self.t else SHOVE_CLILOC))
        old = pl.pos
        pl.x, pl.y, pl.z = to
        if self.blood and not pl.ghost:
            for patch in self.blood:
                if (pl.x, pl.y) in patch["tiles"]:
                    self._blood_set(pl, patch)
        if self.traps and not pl.ghost and (tr := self.traps.get((pl.x, pl.y))) is not None:
            if tr.get("set"):
                self._set_trap_hit(pl, (pl.x, pl.y), tr)     # a scout's: one use, till its time is up
            else:
                self._spike_trap(pl, tr)     # live the art and the line came before the step's confirm
        self.send(P.confirm_walk(seq))
        self.metrics["steps"] += 1
        self.steps_taken += 1
        lost = (SHOVE_STAM if blocker is not None else 0) + (1 if self.steps_taken % STEP_STAM_EVERY == 0 else 0)
        if lost:
            pl.stam = max(0, pl.stam - lost)
            if self.stam_next is None:
                self.stam_next = self.t + STAM_REGEN_S
            self.send(P.stam(pl.serial, pl.stam, pl.stam_max))
        self.last_step_t = self.t
        if self.penalty:
            self.penalty -= 1
            self.send(P.penalty_buff(pl.serial, self.penalty) if self.penalty else P.penalty_remove(pl.serial))
        self._mud_step()
        # an ordinary teleporter fires on the step onto it (the strips above on the move from them)
        tp = next((tp for tp in self.sc.get("teleporters", []) if "dirs" not in tp and "z" not in tp
                   and tuple(tp["from"][:2]) == (pl.x, pl.y)), None)
        if tp is not None:
            self.reds.player_teleported((pl.x, pl.y))
            self._move_party(tp["to"], follow_r=VIEW)
        gate = self.gates.get((pl.x, pl.y))
        if gate is not None and (pl.ghost or not gate.get("ghost_only")):
            self._gate_menu(gate)       # a ghost's too: live it walks onto a gate for its menu (docs/NOTES.md 1465)
        self._view()
        if tp is None:
            self._healer_offers(old)

    # speech: pet commands
    def _speech(self, p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        self._ev("speech", text=text)
        if tamer.irreversible(text):
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "release/transfer speech",
                                               "text": text})
            return
        if self.t - self.speech_t < SPEECH_THROTTLE_S:
            self.metrics["speech_throttled"] += 1
            self._sys(SPEECH_THROTTLE_TEXT)
            return
        self.speech_t = self.t
        if self.player.held_until > self.t:
            # transfixed: live 2026-10-17 15:27:06.20 and 2026-10-21 09:49:20.89, 0.04-0.05 s after a pet command,
            # and the pets didn't take it (09:49:20 "All Follow Me": they fought on at the countess on "All Kill")
            self.metrics["silenced"] += 1
            self._sys(HELD_SILENCED_TEXT)
            return
        pl = self.player
        # the server sends our speech back to us (capture 20261220_113238: the 0xAE from our serial 43 ms after the 0xAD;
        # tamer.Team.heard_command tells its own commands from ones said by hand so)
        self.send(P.says(pl.serial, pl.name, text))
        # a ghost's command reaches its ghost pets (they follow it anyway), its live ones only with LIVE_PETS_OBEY_GHOST
        pets = [m for m in self.pets() if cheb(m.pos, pl.pos) <= COMMAND_R
                and ((m.ghost or (LIVE_PETS_OBEY_GHOST and m.alive)) if pl.ghost else (m.alive and not m.ghost))]
        if text == "all guard me":
            self.metrics["guard_commands"] += 1
            for m in pets:
                m.mode, m.kill, m.patrol = "guard", None, None
        elif text == "all follow me":
            self.metrics["follow_commands"] += 1
            for m in pets:
                m.mode, m.kill, m.target, m.patrol = "follow", None, None, None
        elif text in ("all stop", "all stay"):
            for m in pets:
                m.mode, m.kill, m.target, m.patrol = "stay", None, None, None
        elif text == "all kill":
            self.metrics["kill_commands"] += 1
            self._cursor({"kind": "kill"})
        elif text == "all patrol":
            # live 2026-10-18 17:55:57: a location cursor at once, then this line
            self.metrics["patrol_commands"] += 1
            self._cursor({"kind": "patrol"}, cursor_type=0, target_type=1)
            self._sys("Click on the location where you wish your followers to patrol.")

    def _cursor(self, pending, cursor_type=1, target_type=0):
        self.cid += 1
        self.pending = {**pending, "cid": self.cid}
        self.send(P.cursor(self.cid, cursor_type, target_type))

    # bard skills
    def _skill(self, sid):
        t = self.t
        skill = {tamer.SKILL_DISCORD: "discord", tamer.SKILL_PEACE: "peace", tamer.SKILL_PROVO: "provoke"}.get(sid)
        if skill is None:
            return
        if t < self.skill_ready:
            self.send(P.cliloc(tamer.CLILOC_SKILL_WAIT))
            return
        if skill != "discord" and t < self.calm_ready:
            self._sys(tamer.TEXT_CALM_WAIT)
            return
        prompt = {"discord": "What do you wish to discord? (you may target yourself for an area effect or the "
                             "ground for a group effect)",
                  "peace": "What do you wish to pacify? (you may target yourself for an area effect or the ground "
                           "for a group effect)",
                  "provoke": "What do you wish to incite? (you may target the ground for a group effect)"}[skill]
        if self.played not in self.items:
            # live 20261015_171928 after the 18:40 death (the lute left on the corpse): "What instrument shall
            # you play?" and a cursor before every skill; the skill's own prompt only after one is picked
            self.send(P.cliloc(tamer.CLILOC_PICK_INSTRUMENT))
            self._cursor({"kind": "instrument", "sid": sid})
            return
        self.skill_ready = t + 1.0
        self._sys(prompt)
        self._cursor({"kind": skill})

    def _ground_point(self, f: dict):
        """Where a ground target answer points: graphic 0 is the land at its own height (RunUO LandTarget), whatever z
        the answer carries: the same as the answer's where the land is the floor (live: every Mausoleum song), out of
        sight where a floor stands over it: the invalid land 0x244 (los.INVALID_LAND), or valid land under a raised
        floor; else the static of that graphic at that z on the tile (its top), None when there is none or another
        static stands on its top (no answer). Live 2026-10-26 21:52-21:54 (Tidal Tomb level 1, its land the invalid 0x244
        at z -100 under the floor statics): every song at a tile beside Logan with graphic 0 got 500237 "Target cannot be
        seen." (the same tiles at his z are in sight); the user's own songs there named the floor static (0x8C62 at -18,
        0x50B1 at -16) and played; 22:08:16-38 three named the stone block 0x71E/0x71F under the pavers and got no answer
        at all [INFERENCE: the server drops a static that isn't the tile's top]. Live 2026-10-27 01:04:42-01:05:22 (level
        1's ledge: land at z 19 under the stone 0x71E, the floor 0x51E at 24): four songs at graphic 0, z 24, the same."""
        x, y, z, g = f.get("x"), f.get("y"), f.get("z") or 0, f.get("graphic") or 0
        if not g:
            cell = self.walk.m.land(x, y)
            return (x, y, z) if cell is None else (x, y, cell[1])
        statics = list(self.walk.m.statics(x, y) or ())
        for s in statics:
            if s.graphic == g and s.z == z:
                it = self.walk.td.item(g)
                h = 0 if it is None else (it.height // 2 if it.flags & uomap.BRIDGE else it.height)
                if any(o.z >= z + h and o is not s and o.z - (z + h) < pathfind.DEFAULT_BLOCK_HEIGHT for o in statics) \
                        and h > 0:
                    return None
                return (x, y, z + h)
        return None

    def _song(self, kind: str):
        """A barding song: the bard skill at the ground (knowledge #11233/#11234: 15 min, 10 s between songs,
        independent of the skill timer); its share from the effective barding skill (scenario.song_share), printed cut
        to a tenth (live 16.9 % at E 113)."""
        t, b = self.t, self.sc["bard"]
        if t < self.song_ready:
            self._sys(TEXT_SONG_WAIT)
            return
        self.song_ready = t + b.get("song_gap_s", 10.0)
        self.songs[kind] = t + b.get("song_s", 900.0)
        self._ev("song", kind=kind, until=round(self.songs[kind], 2))
        self.count("songs", kind)
        x = math.floor(1000 * self.song_x + 1e-6) / 10
        self._sys("You are now under the effect of a Song of " + {
            "discord": f"Discordance ({x}% reduced damage from creatures for 15 minutes).",
            "peace": f"Peacemaking ({x}% healing amounts for 15 minutes).",
            "provoke": f"Provocation (+{x}% damage against creatures for 15 minutes)."}[kind])

    def song(self, kind: str) -> float:
        """The song's bonus share while it runs, else 0."""
        return self.song_x if self.songs.get(kind, 0.0) > self.t else 0.0

    def _target(self, p):
        from world.parsers import parse_packet
        f = parse_packet("c2s", p)
        pend, self.pending = self.pending, None
        if pend is None or f.get("cursor_id") != pend["cid"]:
            return
        if pend["kind"] == "patrol":
            # live: a tile out of our sight is "Target cannot be seen." and nothing happens (3 of 8); the point is the
            # ground answer's (_ground_point: graphic 0 is the land at its own height). Live Tidal Tomb level 2
            # 2026-10-28/29 (captures 20261028_182147, 20261029_100942), 20 ground clicks at graphic 0: 14 patrols "cannot
            # be seen", every one at a floor over the land (0x1DB/0x244 at -128 under the stone and floor statics) and the
            # land out of our eye's sight; of the 6 answered, 5 with the land in sight. The floor's top was in sight for
            # all 20
            x, y = f.get("x"), f.get("y")
            if f.get("target_type") != 1 or x is None or x == 0x7FFFFFFF:
                return
            pl = self.player
            point = self._ground_point(f)
            if point is None or self.sight.point_blocked((pl.x, pl.y, pl.z + los.EYE), point) is not None:
                self.send(P.cliloc(500237))
                return
            for m in self.pets():
                if m.alive and not m.ghost:
                    m.mode, m.kill, m.patrol = "patrol", None, (x, y)
            return
        if pend["kind"] == "rope":
            self._rope_target(pend, f)
            return
        if pend["kind"] == "instrument":
            it = self.items.get(f.get("serial") or 0)
            if it is None or it.get("graphic") not in tamer.INSTRUMENT_GRAPHICS:
                self.send(P.cliloc(500619))            # "That is not a musical instrument."
                return
            self.played = f["serial"]
            self._skill(pend["sid"])
            return
        if f.get("target_type") == 1 and pend["kind"] in SONGS and f.get("x") != 0x7FFFFFFF:
            point = self._ground_point(f)
            if point is None:
                return                                   # no such static there: the server drops the answer
            pl = self.player
            if self.sight.point_blocked((pl.x, pl.y, pl.z + los.EYE), point) is not None:
                self.send(P.cliloc(500237))
                return
            self._song(pend["kind"])
            return
        serial = f.get("serial") or 0
        if pend["kind"] == "peace" and serial == self.player.serial:
            self._area_peace()
            return
        tgt = self.mobs.get(serial)
        if tgt is not None and tgt.kind == "pet":
            self.metrics["violations"].append({"t": round(self.t, 1), "what": f"{pend['kind']} at our pet"})
        if tgt is not None and pend["kind"] == "kill" and tgt.kind in OTHERS + ("red",) and tgt.alive \
                and not (tgt.kind == "red" and tgt.noto in (4, 6)):
            self.metrics["violations"].append({"t": round(self.t, 1), "what": "'All Kill' at an innocent player"})
            return
        if tgt is None or not tgt.alive or tgt.kind not in ("monster", "red") \
                or (tgt.kind == "red" and pend["kind"] != "kill"):
            return
        pl = self.player
        # 'All Kill' reaches the view (VIEW), the bard skills the bard range: live 2026-10-12 to 11-01 (every capture,
        # Logan's 'All Kill' and its target answer) 101 of 133 at 13-18 tiles were taken, 20 "That is too far away."
        # (500446; 5 at 3-6 tiles too [INFERENCE: not the range alone]), 12 "Target cannot be seen."; docs/SIM.md
        if cheb(pl.pos, tgt.pos) > (VIEW if pend["kind"] == "kill" else self.sc["bard"]["range"]):
            self.send(P.cliloc(500446))
            return
        if not self.can_see(pl, tgt):
            self.send(P.cliloc(500237))
            return
        kind = pend["kind"]
        if kind == "kill":
            if tgt.target in self.mobs and self.mobs[tgt.target].kind in OTHERS:
                self.count("kill_on_others")         # "All Kill" at a monster fighting another player
                if self.mobs[tgt.target].noto == 2:
                    self.count("kill_on_allies")     # ... an ally (user 2026-10-28: never)
            for m in self.pets():
                if not m.alive or m.ghost:
                    continue
                if PETS_NEED_SIGHT and cheb(m.pos, tgt.pos) > 1 and not self.can_see(m, tgt):
                    self.metrics["kill_unseen"] = self.metrics.get("kill_unseen", 0) + 1
                    continue
                m.mode, m.kill, m.target = "kill", serial, serial
            if tgt.kind == "red":
                # a red (or a gray who attacked us) under our pets (the blocked flight, HuntLoop.pets_on_attacker): their
                # damage on him capped as Outlands caps a follower's on players (hurt, PET_PVP_*)
                self.count("kill_on_reds")
                self.hob_until = max(self.hob_until, self.t + HOB_S)
            else:
                self._act(tgt, self.sc["bard"]["act_threat"])
            return
        if kind == "provoke" and "first" not in pend:
            self._sys(tamer.TEXT_INCITE_SECOND)
            self._cursor({"kind": "provoke", "first": serial})
            return
        self._bard(kind, tgt, self.mobs.get(pend.get("first")) if kind == "provoke" else None)

    def _act(self, m: Mob, amount: float, count=True):
        """An aggressive act of ours at `m` (a bard skill, "All Kill", a Barding Break): threat on us,
        but only while no pet has hurt it yet. The trip: of 14 monsters our act reached after the
        pets had damaged them none hit Logan; of 7 it reached first, 3 did (docs/NOTES.md)."""
        pets = {p.serial for p in self.pets()}
        if not any(s in pets for s in m.damage_by):
            m.threat[self.player.serial] = m.threat.get(self.player.serial, 0) + amount
        if count:
            self.metrics["aggressive_acts"] += 1

    def _area_peace(self):
        """Peacemaking targeted on ourselves (wiki Peacemaking "Area Peacemaking"): a check per non-tamed
        creature within 8 tiles, 2 s pacified each; the usual cooldowns (live 20261015_171928 17:22:01: the text
        below, then the calm wait)."""
        t, b, pl = self.t, self.sc["bard"], self.player
        self.skill_ready = t + tamer.SKILL_GAP_S
        hit = 0
        for m in self.mobs.values():
            if m.kind != "monster" or not m.alive or m.hidden_until or cheb(m.pos, pl.pos) > tamer.AREA_PEACE_R \
                    or m.immune_until > t:
                continue
            if self.rng.random() < bard_chance(self.sc, "peace", m.key, self.bard_e):
                m.calm_until = max(m.calm_until, t + 2.0)
                hit += 1
        self.count("bard", "area_peace_ok" if hit else "area_peace_fail")
        self._ev("bard", skill="area_peace", v=None, ok=hit)
        if hit:
            self.calm_ready = t + tamer.CALM_SUCCESS_S
            self._sys(tamer.TEXT_AREA_PEACE_OK)
        else:
            self._sys("You fail to pacify your opponent. You estimate the task to be fairly reasonable.")

    def _barded(self, m: Mob, kind: str) -> bool:
        """Already under a bard effect of ours for `kind`'s +25 (knowledge #11223: a Discordance on a pacified or
        provoked creature; live, Peacemaking on a discorded one too, and a Provocation with either creature barded:
        bard.seconds_note)."""
        if m.calm_until > self.t or m.provoke:
            return True
        return kind != "discord" and m.discord_until > self.t

    def _bard(self, kind, tgt: Mob, first: Mob | None):
        t, b, pl = self.t, self.sc["bard"], self.player
        target = first if kind == "provoke" else tgt
        if target is None:
            return
        for m in (target, tgt):
            if m is not None:
                m.barded = True
                if m.bard_t is None:
                    m.bard_t = round(t, 2)
        if kind != "discord" and (target.immune_until > t or (kind == "provoke" and tgt.immune_until > t)):
            # live: the next use went through 1.1-3 s after such an answer (13 of them): no 5 s skill timer, only the
            # prompt's 1 s (docs/NOTES.md "Bard rates and cooldowns live")
            self._sys(tamer.TEXT_IMMUNE)
            return
        self._act(target, b["act_threat"])
        diff = target.spec.get("difficulty") or 100.0
        barded = self._barded(target, kind) or (kind == "provoke" and self._barded(tgt, kind))
        e = self.bard_e + (b["barded_bonus"] if barded else 0.0)
        # the +25 lengthens a barded target's Discordance but doesn't raise its chance (live 34 of 47 on provoked
        # creatures: 33.7 expected without the bonus, 44.0 with); a Provocation's d is the pair's (bard.provoke_d)
        p = bard_chance(self.sc, kind, target.key, self.bard_e if kind == "discord" else e,
                        partner=tgt.key if kind == "provoke" else None)
        self.skill_ready = t + tamer.SKILL_GAP_S
        word = {"discord": "discord your opponent", "peace": "pacify your opponent",
                "provoke": "incite anger amongst your opponents"}[kind]
        if diff >= b.get("beyond_difficulty", 1e9):
            self._sys(f"You fail to {word}. You estimate the task to be beyond your skill.")
            self.count("bard", f"{kind}_beyond")
            self._ev("bard", skill=kind, v=target.serial, ok=False)
            return
        if self.rng.random() >= p:
            # a failed incite draws no more than any failed bard act (act_threat above): live the incited creature newly
            # hit Logan after 1 of 132 failed provocations, against 26 of 1,032 failed discords
            self._sys(f"You fail to {word}. You estimate the task to be fairly reasonable.")
            self.count("bard", f"{kind}_fail")
            self._ev("bard", skill=kind, v=target.serial, ok=False)
            return
        self.count("bard", f"{kind}_ok")
        self._ev("bard", skill=kind, v=target.serial, ok=True)
        secs = bard_secs(self.sc, kind, e)
        shown = f"{secs // 60}m{(' %ds' % (secs % 60)) if secs % 60 else ''}" if secs >= 60 else f"{secs}s"
        if kind == "discord":
            target.discord_until = t + secs
            self._sys(f"You play successfully, disrupting your opponent and weakening them significantly. ({shown})")
        elif kind == "peace":
            target.calm_until, target.target = t + secs, None
            self.calm_ready = t + tamer.CALM_SUCCESS_S
            self._sys(f"You play successfully, pacifying your target. ({shown})")
        else:
            first.provoke, tgt.provoke = (tgt.serial, t + secs), (first.serial, t + secs)
            first.target, tgt.target = tgt.serial, first.serial
            self.calm_ready = t + tamer.CALM_SUCCESS_S
            self._sys(f"You play successfully, provoking your targets. ({shown})")

    # items: vet supplies, potions, tome, containers, corpses
    def _dclick(self, s):
        it = self.items.get(s)
        pl = self.player
        if s == self.backpack:
            self._open(s, BACKPACK_GUMP)
            return
        if self.wl_conductor is not None and s == self.wl_conductor.serial:
            self._wl_menu()
            return
        if it is None:
            return
        kind = it.get("kind")
        if kind == "corpse":
            if cheb((it["x"], it["y"]), pl.pos) > 2:
                self.send(P.cliloc(500446))
                return
            if it.get("others"):
                # another player's kill (blue): live "You may not loot this corpse." (docs/HUNT_LOOP.md "Loot rights")
                self.count("blue_corpse_opens")
                self._sys(TEXT_NOT_YOURS)
                return
            if it.get("ally"):
                self.count("ally_corpse_opens")      # an ally's kill: the server lets us, the user doesn't
            if it.get("human") and it["owner"] != pl.serial:
                self.count("human_corpse_opens")     # another player's: the server lets us (a criminal act), never ours
            self._open(s, CORPSE_GUMP)
            return
        if kind == "bag":
            self._open(s, BAG_GUMP)
            return
        if kind == "pouch":
            if it.get("hue") == 38:
                it["hue"] = 0
                self.count("pouch_pops")
                self.send(P.contained(s, it["graphic"], 1, it["container"], hue=0))
                self._sys(TRAPPED_POUCH_LINE)
                self.hurt(pl, 1, None, "pouch")    # live -1; its damage breaks a Paralyze (knowledge #1260, #9808)
            else:
                self._open(s, POUCH_GUMP)
            return
        if pl.held_until > self.t:
            self._sys(HELD_NO_USE_TEXT)           # transfixed: potions and vet refused (live, 3 tries)
            return
        if kind == "gate" and s in self.death_gates and not pl.ghost:
            return                                # a death gate: the living don't have it (never sent to them)
        if kind == "gate":
            # live 20:58:44 (20261013_204518): double-clicked from a tile away, the menu at once; from a floor below it,
            # "That is too far away." (live 2026-12-05 17:33:00: Maus 2's west gate at z 15, Logan at z -15; the menu
            # at z 15) [INFERENCE: the height allowed, GATE_USE_DZ]
            if cheb((it["x"], it["y"]), pl.pos) > 1 or abs(pl.z - it["z"]) > GATE_USE_DZ:
                self.send(P.cliloc(500446))
                return
            if self.t - self.last_use_t < ACTION_DELAY_S:
                # live 2026-10-19 10:19:32.55-32.82: the vet supplies, then the gate 0.2 s later: 500119, no menu
                self.send(P.cliloc(tamer.CLILOC_ACTION_WAIT))
                return
            self.last_use_t = self.t
            self._gate_menu(self.gates[(it["x"], it["y"])])
            return
        if self.t - self.last_use_t < ACTION_DELAY_S:
            self.send(P.cliloc(tamer.CLILOC_ACTION_WAIT))
            return
        self.last_use_t = self.t
        if kind == "vet":
            self._vet(s)
        elif kind == "heal_potion":
            self._drink(s)
        elif kind == "refresh_potion":
            self._refresh(s)
        elif kind == "cure_potion":
            self._cure(s)
        elif kind == "soul_jar":
            self._fill_jar(s)
        elif kind == "gift":
            self._wl_open(s)
        elif kind == "tome":
            self.gump_n += 1
            rows = self.sc["recall"]["rows"]
            layout = ("{ gumppic 10 10 116 }{ text 165 29 2655 0 18 0 1 0 0 0 }{ text 97 59 2655 1 18 0 1 0 0 0 }"
                      "{ button 185 55 9721 9724 1 0 3 }{ gumppic 364 32 2271 }{ text 429 32 2655 2 18 0 1 0 0 0 }")
            for i, _row in enumerate(rows):
                y = 96 + 24 * i
                layout += (f"{{ button 88 {y} 2118 2117 1 0 {TOME_ROW_BUTTON0 + i} }}"
                           f"{{ button 109 {y - 2} 210 211 1 0 {200 + i} }}"
                           f"{{ text 133 {y - 1} {ROW_HUES[0] if i == 0 else ROW_HUES[1]} {3 + i} 18 0 1 0 0 0 }}")
            lines = ["A rune tome", "Manage Runes", f"{it.get('charges', 30)}/50"] + [r["name"] for r in rows]
            self.send(P.gump(self.gump_n, escape.RUNETOME_GUMP, layout, lines))

    def eerie_corpse(self, x, y, spirit="Karin Winckel", art=0xB202, z=None, until=None) -> int:
        """An eerie corpse on the ground at (x, y) (soul_jar.py: "dead" art, then its eerie whispers a few serials
        on, beside it), on the surface nearest `z` (else ours), gone at `until` (else never); the corpse's serial."""
        s = self._item_serial()
        z = self.stand_z(x, y, self.player.z if z is None else z)
        self.items[s] = {"kind": "eerie", "graphic": art, "x": x, "y": y, "z": z, "spirit": spirit, "until": until}
        self.next_item += 6                                          # the blood and bones pieces, not simulated
        w = self._item_serial()
        self.items[w] = {"kind": "eerie_fx", "graphic": soul_jar.WHISPERS_GRAPHIC, "x": x + 1, "y": y, "z": z,
                         "corpse": s}
        self._view()
        return s

    def _remove_eerie(self, corpse):
        """An eerie corpse and its pieces gone (its time up, or another player filled a jar at it)."""
        for c in [corpse, *(c for c, it in self.items.items() if it.get("corpse") == corpse)]:
            self.items.pop(c, None)
            if c in self.viewing_items:
                self.viewing_items.discard(c)
                self.send(P.delete(c))

    def _eerie_tick(self):
        """The Field of Souls' eerie corpses on the level (the scenario's `eerie`): one at a free spot of `spots` at
        `per_h` an hour, each gone after `lifetime_s`; another player within soul_jar.FILL_WALK_R of one fills his
        jar there [INFERENCE: players race for them, NOTES "Field of Souls"]."""
        ee, t = self.sc["eerie"], self.t
        for s, it in list(self.items.items()):
            if it.get("kind") != "eerie":
                continue
            if it.get("until") is not None and t >= it["until"] or any(
                    cheb((it["x"], it["y"]), o.pos) <= soul_jar.FILL_WALK_R for o in self.mobs.values()
                    if o.kind == "other"):
                self._remove_eerie(s)
        if t < self.next_eerie_t:
            return
        self.next_eerie_t = t + self.erng.expovariate(ee["per_h"] / 3600.0)
        taken = {(it["x"], it["y"]) for it in self.items.values() if it.get("kind") == "eerie"}
        free = [p for p in ee["spots"] if tuple(p[:2]) not in taken]
        if free:
            x, y, z = self.erng.choice(free)
            self.eerie_corpse(x, y, spirit=self.erng.choice(ee["spirits"]), z=z, until=t + self._eroll(ee["lifetime_s"]))
            self.count("eerie_spawned")

    def _eroll(self, r) -> float:
        return self.erng.triangular(r[0], r[1], r[2]) if len(r) >= 3 else self.erng.uniform(r[0], r[1])

    def _fill_jar(self, s):
        """An empty soul jar double-clicked (live 20261017_151814 15:47:16.9, one flush): within
        soul_jar.FILL_RANGE of an eerie corpse the jar and the corpse go, "spirit energy" names the soul, the
        server's line, a filled jar (a new serial) in the pack. Out of range: no answer here (the live one unseen)."""
        pl = self.player
        corpse = next((c for c, it in self.items.items() if it.get("kind") == "eerie"
                       and cheb((it["x"], it["y"]), pl.pos) <= soul_jar.FILL_RANGE), None)
        if corpse is None:
            return
        spirit = self.items.pop(corpse)["spirit"]
        pieces = [c for c, it in self.items.items() if it.get("corpse") == corpse]
        for c in [corpse, *pieces]:
            self.items.pop(c, None)
            self.viewing_items.discard(c)
        self._consume(s)
        filled = self._item_serial()
        self.items[filled] = {"graphic": soul_jar.FILLED_JAR_GRAPHIC, "amount": 1, "container": self.backpack,
                              "kind": "filled_jar"}
        self.send(P.says(self._item_serial(), "spirit energy", f"'My name was {spirit}....'", hue=946, body=0xA428),
                  P.system_text(soul_jar.FILLED_TEXT), *(P.delete(c) for c in [*pieces, corpse]),
                  P.contained(filled, soul_jar.FILLED_JAR_GRAPHIC, 1, self.backpack))
        self.count("soul_jars")

    def _open(self, s, gump):
        self.send(P.open_container(s, gump))
        named = []
        for c, it in self.items.items():
            if it.get("container") == s:
                self.send(P.contained(c, it["graphic"], it["amount"], s, hue=it.get("hue") or 0))
                if it.get("name"):
                    named.append((c, it["name"]))
        if named:
            self.send(P.names(named))             # the client's names of the loot items (hunt_return.price's keys)

    def _loot(self, corpse, m):
        """The loot items on a monster's corpse (the scenario's `loot`, sim/value_scan.py --loot-table, from the
        runner's live kills): the level's big drops (alike for every type), then its type's items under BIG_GP a piece
        (a type with fewer than 30 live kills: the level's), each in with its share of the live kills, at its mean
        amount. None without a `loot` table, on a level it hasn't, or with LOOT_ITEMS off. The n-th corpse draws from
        its own seed, so two runs of one seed give their n-th kills the same big drops whatever came between."""
        tab = (self.sc.get("loot") or {}).get("levels") or {}
        if not tab or not LOOT_ITEMS:
            return
        p = dungeon_day.place_of(m.x, m.y, self.facet)
        lv = tab.get(p[2]) if p is not None and p[0] == self.sc.get("name") else None
        if lv is None:
            return
        self.corpse_n += 1
        r = random.Random(self.seed * 1_000_003 + self.corpse_n)
        for row in lv["big"] + (lv["types"].get(m.key) or {"items": lv["pool"]})["items"]:
            if r.random() < row["p"]:
                self.items[self._item_serial()] = {
                    "graphic": row["graphic"], "amount": max(1, round(row["amount"])), "container": corpse,
                    "kind": "loot", "hue": row["hue"], "gp": row["gp"], **({"name": row["name"]} if row["name"] else {})}

    def _consume(self, s, n=1):
        it = self.items[s]
        it["amount"] -= n
        if it["amount"] <= 0:
            del self.items[s]
            self.send(P.delete(s))
        else:
            self.send(P.contained(s, it["graphic"], it["amount"], it["container"]))

    def _vet(self, s):
        pl, v = self.player, self.sc["vet"]
        if self.vet_end is not None:
            # live 2026-10-18 21:14:30.9 and 33.9, a channel running: this line, not 500119
            self._sys(tamer.TEXT_ITEM_WAIT)
            return
        # somebody to heal within the supplies' reach at the click, us or a hurt pet: live 2026-10-22 to 12-23 (15 captures;
        # docs/NOTES.md "Vet channels and steps") with Logan whole and every hurt pet 6+ off refused 105 of 108 times, with
        # him hurt begun 319 of 319 whatever the pets' distance. Until 2026-12-26 a hurt pet 3 beyond it did
        need = [m for m in self.pets() if (m.ghost or (m.alive and (m.hits < m.hits_max or m.poison_until > self.t)))
                and cheb(m.pos, pl.pos) <= v["range"]]
        if not need and pl.hits >= pl.hits_max and pl.poison_until <= self.t:
            self._sys(tamer.TEXT_VET_NEEDLESS)
            return
        self._sys(tamer.TEXT_VET_BEGIN)
        self.metrics["vet_uses"] += 1
        self._consume(s)
        self.vet_end = self.t + self.rng.uniform(*v["channel_s"])
        self._ev("vet", phase="start", end=round(self.vet_end, 2))

    def _vet_finish(self):
        """A channel's end: heals every hurt pet within range of us then (and us), or 'too far' with none in range.
        Moving during the channel doesn't shorten the range: live, of 128 channels with steps of ours in them, 126
        finished and healed, 44 of those with the nearest pet 2-8 tiles off (2026-10-20, 35 visits); before, a step
        cut the range to 1 [INFERENCE of the first build] and the simulator's runner got 'too far' 30 times an hour
        (live 0.6). A pet in range that is whole again by the finish (a devour, its regeneration) gets the finish line
        and no heal: live 373 channels since 10-17 23:08, none 'too far'; the simulator said 'too far' for those (93
        of its 111 in 1,417 channels)."""
        pl, v, cx = self.player, self.sc["vet"], self.codex
        self.vet_end = None
        self._ev("vet", phase="end", end=round(self.t, 2))
        rng = v["range"]
        ghosts = [m for m in self.pets() if m.ghost and cheb(m.pos, pl.pos) <= rng]
        near = [m for m in self.pets() if m.alive and not m.ghost and cheb(m.pos, pl.pos) <= rng]
        patients = [m for m in near if m.hits < m.hits_max or m.poison_until > self.t]
        hurt_self = pl.hits < pl.hits_max or pl.poison_until > self.t
        if not near and not hurt_self and not ghosts:
            self._sys(tamer.TEXT_VET_FAR)
            return
        for m in ghosts:
            # the res chance and hits (scenario vet note) x the codex's Specialist and Without Borders, its Critical Care
            cc = m.spec.get("pv", {}).get("Critical Care", {})
            if self.rng.random() < min(1.0, v["res_chance"] * (1 + cx["chance"]) * (1 + cc.get("res_chance", 0.0))):
                # live 20261014_221341 22:35:55.1: the line, 0xBF sub 0x19 alive, 31 %, then this channel's heal
                m.ghost, m.mode, m.res_t = False, "follow", self.t
                m.hits = m.hits_max * (v["res_hits"] + cc.get("res_hits", 0.0))
                self._sys(tamer.TEXT_VET_RES)
                self.send(P.pet_dead(m.serial, False), P.hits(m.serial, m.pct(), 100))
                self.count("pet_res", m.name)
                patients.append(m)
        self._sys(tamer.TEXT_VET_FINISH)
        for m in patients:
            m.poison_until = 0
            amount = pet_rules.vet_heal(v["skill"], cx, len(patients), self.rng)
            self.heal(m, amount, "vet")
            self._overheal(m, amount)
        if hurt_self:
            pl.poison_until = 0
            # flagged in PvP the supplies healed Logan 15-22 (median 18, n 8) against 5-39 (29, n 129) otherwise
            # (docs/NOTES.md "Red players met live"; no rule found for it)
            amount = self.roll(v["heal_self_pvp"] if self.flagged() and v.get("heal_self_pvp") else v["heal_self"])
            self.heal(pl, amount, "vet")
            self._overheal(pl, amount)
        if cx["combat_medic"] or cx["immunize"]:
            for m in patients + ([pl] if hurt_self else []):
                self.medic_until[m.serial] = self.t + cx["window_s"]

    def _overheal(self, m: Mob, amount: float):
        """The codex's Overheal: its share of a finish's heal (before the song and the perks) in 3 ticks a second
        apart [INFERENCE: the cadence; live 2026-10-14 22:35:56.17 a '+4' over the gravebug 1.06 s after a finish]."""
        if self.codex["overheal"]:
            self.heals_due += [(self.t + k, m, amount * self.codex["overheal"] / 3, "") for k in (1, 2, 3)]

    def _drink(self, s):
        pl, pot = self.player, self.sc["potions"]
        if self.t < self.potion_ready:
            wait = max(1, int(math.ceil(self.potion_ready - self.t)))
            self._overhead(pl, f"You must wait {wait} second{'s' if wait > 1 else ''} before using another "
                               f"healing potion.")
            self._ev("potion", kind="heal", ok=False, n=0)
            return
        if pl.hits >= pl.hits_max:
            self.send(P.cliloc(1049547))
            self._ev("potion", kind="heal", ok=False, n=0)
            return
        self.potion_ready = self.t + pot["cooldown_s"]
        self.metrics["potions"] += 1
        self._sys("You drink a healing potion.")
        # flagged in PvP a heal potion heals 15-25 (patch 2025-06-06, knowledge #4909); Logan's: 21-29, median 24 (n 10)
        n = int(round(self.roll(pot["heal_pvp"]))) if self.flagged() and pot.get("heal_pvp") else self.rng.randint(*pot["heal"])
        self._ev("potion", kind="heal", ok=True, n=n)
        self.send(P.cliloc(1008158, str(n).encode("utf-16-le")))
        self.heal(pl, n, "potion")
        if self.rng.random() < pot.get("satchel_save", 0.0):
            self._sys("Potion satchel used.")
        else:
            self._consume(s)

    def _refresh(self, s):
        """A Total Refresh: stamina to full (live 15-17 -> 25 at once). At full it isn't drunk [INFERENCE: ServUO's
        RefreshPotion, cliloc 500767 "You decide against drinking this potion, as you are already at full stamina."]."""
        pl = self.player
        if pl.stam >= pl.stam_max:
            self.send(P.cliloc(500767))
            self._ev("potion", kind="refresh", ok=False, n=0)
            return
        self.metrics["refresh_potions"] += 1
        pl.stam = pl.stam_max
        self.send(P.stam(pl.serial, pl.stam, pl.stam_max))
        self._consume(s)
        self._ev("potion", kind="refresh", ok=True, n=pl.stam_max)

    def _cure(self, s):
        """A cure potion: poisoned, cured at once ("You feel cured of poison!", cliloc 500231, and the 0x17 flag off: live
        2026-10-26 22:31:49 on Logan); not poisoned, not drunk [INFERENCE: ServUO's CurePotion, cliloc 1042000 "You
        decide against drinking this potion, as you are not poisoned."]. No cooldown of its own [INFERENCE]."""
        pl = self.player
        if pl.poison_until <= self.t:
            self.send(P.cliloc(1042000))
            self._ev("potion", kind="cure", ok=False, n=0)
            return
        pl.poison_until = 0.0
        self.metrics["cure_potions"] = self.metrics.get("cure_potions", 0) + 1
        self.send(P.cliloc(500231))
        self._poison_flag()
        self._consume(s)
        self._ev("potion", kind="cure", ok=True, n=0)

    def _poison_flag(self):
        """The player's poison health-bar flag (0x17 type 1) whenever it changes: on with a poison, off when it ends,
        a cure potion or the vet supplies cure it (live: the server's 0x17 about Logan, world.self.poisoned)."""
        pl = self.player
        on = pl.poison_until > self.t
        if on != self.poison_shown:
            self.poison_shown = on
            self.send(P.poisoned(pl.serial, 3 if on else 0))

    def _lift(self, s, amount):
        it = self.items.get(s)
        corpse = self.items.get(it.get("container")) if it else None
        if it is None or corpse is None or corpse.get("kind") != "corpse" \
                or cheb((corpse["x"], corpse["y"]), self.player.pos) > 2 or corpse.get("others"):
            self.send(b"\x27\x05")
            return
        if self.t - self.lift_ok_t < LIFT_GAP_S:
            # live (the store, 144 times): the text, then 0x27 05, 0.04-0.05 s after a lift within ~0.5 s of the last taken
            self.metrics["lift_waits"] += 1
            self._sys(combat.TEXT_LIFT_WAIT)
            self.send(b"\x27\x05")
            return
        self.lift_ok_t = self.t
        self.lifted = s

    def _drop(self, p):
        """A lifted corpse item dropped into the backpack or a pouch in it (the loot bag; closed: the server takes it and
        sends the 0x25, live 20261214_103906 503 drops)."""
        s = int.from_bytes(p[1:5], "big")
        cont = int.from_bytes(p[18:22], "big") if len(p) >= 22 else None
        box = self.items.get(cont) or {}
        bag_ok = box.get("kind") == "pouch" and box.get("container") == self.backpack
        if getattr(self, "lifted", None) != s or (cont != self.backpack and not bag_ok):
            return
        self.lifted = None
        if bag_ok:
            self.metrics["loot_bag_drops"] = self.metrics.get("loot_bag_drops", 0) + 1
            self.count("loot_bag_pouches", f"0x{cont:08X}")
        it = self.items[s]
        own = (self.items.get(it.get("container")) or {}).get("owner") == self.player.serial
        if own:
            # out of our own corpse (the corpse run): ours again, not loot (gold_looted); its stones count (_status), a
            # loot item's already in loot_stones
            self.metrics["own_corpse_items"] = self.metrics.get("own_corpse_items", 0) + 1
            if it.get("kind") != "loot":
                self.pack_stones += self._stones(s)
        elif it.get("kind") == "loot":
            self.metrics["items_looted_gp"] += it["gp"] * it["amount"]
            self.loot_stones[0] += self._stones(s)
        if it.get("kind") == "gold":
            if cont == self.backpack:
                pile = self.gold_pile
            else:
                if self.bag_gold.get(cont) not in self.items:
                    self.bag_gold[cont] = self._item_serial()
                    self.items[self.bag_gold[cont]] = {"graphic": combat.GOLD_GRAPHIC, "amount": 0, "container": cont,
                                                       "kind": "gold"}
                pile = self.bag_gold[cont]
            self.items[pile]["amount"] += it["amount"]
            if not own:
                self.metrics["gold_looted"] += it["amount"]
            del self.items[s]
            self.send(P.delete(s), P.contained(pile, combat.GOLD_GRAPHIC, self.items[pile]["amount"], cont),
                      *self._status())
        else:
            it["container"] = cont
            self.send(P.delete(s), P.contained(s, it["graphic"], it["amount"], cont), *self._status())

    def _stones(self, s) -> float:
        """Stones of item `s` and what it holds (combat.item_weight each)."""
        it = self.items[s]
        return combat.item_weight(it) + sum(self._stones(c) for c, x in list(self.items.items())
                                            if x.get("container") == s)

    def _player_corpse(self) -> int:
        """Our death: our corpse on the death tile (0xF3 graphic 0x2006, amount our body, and the 0xDEAD naming us its
        owner, "the remains of <name>": live 20261014_221341 22:17:57.76) holding the pack's kit but the blessed kinds
        (BLESSED_KINDS), bags with what they hold; it decays after PLAYER_CORPSE_DECAY_S. The gold pile goes with it and
        an empty one stands for the pack's. -> its serial."""
        pl = self.player
        corpse = self.player_corpse((pl.x, pl.y), [], z=pl.z)
        # in a Winterlands session everything is blessed (know 17286): the pack keeps it all (before, the runner came
        # back from Kineta with no vet supplies and its pets' ghosts were never raised: seed 24, 2026-12-19)
        blessed_all = (self.sc.get("event") or {}).get("kind") == "winterlands" and self._wl_where(pl.pos) is not None
        moved = [] if blessed_all else [s for s, it in self.items.items() if it.get("container") == self.backpack
                                        and it.get("kind") not in BLESSED_KINDS]
        for s in moved:
            it = self.items[s]
            it["container"] = corpse
            self.send(P.contained(s, it["graphic"], it["amount"], corpse))
        if self.gold_pile in moved:
            self.gold_pile = self._item_serial()
            self.items[self.gold_pile] = {"graphic": combat.GOLD_GRAPHIC, "amount": 0, "container": self.backpack,
                                          "kind": "gold"}
        return corpse

    def player_corpse(self, tile, kit, age_s: float = 0.0, z=None, owner=None, name=None) -> int:
        """A player's corpse on `tile` (on the surface nearest `z`, else ours), `age_s` old: ours by default ("the
        remains of <our name>", the corpse run's), else `owner`'s named "the remains of `name`" (another player's:
        never ours to loot, ANTICHEAT.md rule 17). `kit`: [{graphic, amount}] put in it. It decays after
        PLAYER_CORPSE_DECAY_S. -> its serial."""
        pl = self.player
        x, y = tile[:2]
        z = self.stand_z(x, y, pl.z if z is None else z)
        owner = pl.serial if owner is None else owner
        corpse = self._item_serial()
        self.items[corpse] = {"kind": "corpse", "x": x, "y": y, "z": z, "owner": owner, "human": True,
                              "body": pl.body if owner == pl.serial else 0x190,
                              "name": PLAYER_CORPSE_NAME.format(pl.name if owner == pl.serial else name),
                              "noto": PLAYER_CORPSE_NOTO, "t": self.t - age_s, "others": False, "ally": False,
                              "decay_s": PLAYER_CORPSE_DECAY_S}
        for it in kit:
            self.items[self._item_serial()] = {
                "graphic": it["graphic"], "amount": it.get("amount", 1), "container": corpse,
                "kind": it.get("kind") or ("gold" if it["graphic"] == combat.GOLD_GRAPHIC else None)}
        if cheb((x, y), pl.pos) <= VIEW:
            self.viewing_items.add(corpse)
            it = self.items[corpse]
            self.send(P.ground_item(corpse, combat.CORPSE_GRAPHIC, it["body"], x, y, z),
                      P.corpse_flags(corpse, owner, it["name"], it["noto"]))
        return corpse

    def _remove_corpse(self, s):
        for c in [c for c, it in self.items.items() if it.get("container") == s]:
            del self.items[c]
        del self.items[s]
        self.viewing_items.discard(s)
        self.send(P.delete(s))

    # recall
    def _gump_reply(self, p):
        from world.parsers import parse_packet
        f = parse_packet("c2s", p)
        if self.gate_gump is not None and f.get("serial") == self.gate_gump[0]:
            self._gate_reply(f.get("button_id", 0))
            return
        if self.res_offer is not None and f.get("serial") == self.res_offer[0]:
            self._res_reply(f.get("button_id", 0))
            return
        if self.pet_res_offer is not None and f.get("serial") == self.pet_res_offer["serial"]:
            self._pet_res_reply(f.get("button_id", 0))
            return
        if self.wl_gump is not None and f.get("serial") == self.wl_gump[0]:
            self._wl_reply(f.get("button_id", 0))
            return
        if f.get("serial") != self.gump_n:
            return
        row = f.get("button_id", 0) - TOME_ROW_BUTTON0
        rows = self.sc["recall"]["rows"]
        if not 0 <= row < len(rows) or self.recall_at is not None:
            return
        if self.t < self.cast_recover_until:
            self.send(P.cliloc(502644))     # "You have not yet recovered from casting a spell." (SPELL_INTERRUPTS.md)
            return
        pl = self.player
        if pl.mana < RECALL_MANA:
            self.send(P.cliloc(NO_MANA_CLILOC))   # "Insufficient mana for this spell.": no words, no cast
            self.count("recall_no_mana")
            return
        self.metrics.setdefault("recall_casts", []).append({"t": round(self.t, 1), "mana": pl.mana,
                                                            "dest": rows[row].get("name"), "at": list(pl.pos)})
        self._overhead(self.player, "Kal Ort Por", kind=10)
        if self.hob_until > self.t:
            self.send(P.cliloc(HOB_CLILOC))       # RunUO RecallSpell.CheckCast: SpellHelper.CheckCombat
            self.count("hob_refused")
            return
        if not self.recall_allowed(self.player.pos):
            # live 2026-10-17 18:28:35 and 2026-11-04 21:36:28.11 (a tome charge recall in the Mausoleum, 0.05 s after
            # the button): a System line, no cliloc
            self.send(P.system_text("Magical travel from inside a dungeon is only possible near golden moongates."))
            return
        self.recall_at = (self.t + RECALL_S, rows[row])
        self.recall_start_t = self.t
        self._ev("recall", phase="cast", dest=rows[row].get("name"))

    def recall_allowed(self, pos) -> bool:
        """Outside the dungeon, or within `recall_r` of one of its gold moongates (user 2026-10-13: a
        dungeon allows recall only near a gold gate, never near a red one; the radius 2 is his
        conservative guess)."""
        d = self.sc.get("dungeon")
        if not d:
            return True
        if not escape.in_boxes(pos, d["boxes"]):
            return True
        return any(cheb(pos, g) <= d.get("recall_r", 2) for g in d.get("gold_gates", []))

    def _move_party(self, to, follow_r: int | None = None, pets: list | None = None):
        """Us to `to`, and our live pets within pet_range of us with us (a recall, a moongate, a
        teleporter: ServUO TeleportPets [INFERENCE: the range]); `follow_r` (a teleporter) also those on Follow
        this close (user 2026-10-20: on Outlands pets on "All Follow Me" come through a teleporter with Logan
        while in visual range); `pets`: these pets instead (the Winterlands conductor's and the session's end). They
        default to Follow: a transition stops guarding (wiki, #11539/#11561). What fought us there stays behind."""
        pl = self.player
        r = self.sc["recall"].get("pet_range", 3)
        came = pets if pets is not None else [
            m for m in self.pets() if cheb(m.pos, pl.pos) <= r
            or (follow_r is not None and m.mode == "follow" and cheb(m.pos, pl.pos) <= follow_r)]
        if follow_r is None:
            # a moongate or a recall away from a live pet: the batch's `pets_left` (run.py), once until it is with us again
            left = [m for m in self.pets() if m.alive and not m.ghost and m not in came and m.serial not in self.left_pets]
            if left:
                self.metrics["pets_left"].append({"t": round(self.t, 1),
                                                  "pets": {m.name: cheb(m.pos, pl.pos) for m in left}})
            self.left_pets = (self.left_pets | {m.serial for m in left}) - {m.serial for m in came}
        self._teleport(pl, to)
        self._place_beside(came)
        for m in came:
            m.target, m.kill, m.mode = None, None, "follow"
        for o in self.mobs.values():
            if o.kind == "monster" and o.target in {pl.serial} | {m.serial for m in came}:
                o.target, o.threat = None, {}
        self._view()
        for m in came:
            if m.serial in self.viewing:
                self._show(m)

    def _place_beside(self, pets):
        """Pets on tiles beside us that we could step onto and they could step back from."""
        pl = self.player

        def both_ways(t):
            back = t and self.walk.can_walk(t[0], t[1], t[2], nav.direction(t[:2], pl.pos[:2]))
            return t if back and back[:2] == pl.pos[:2] and not self._occupied(t[0], t[1]) else None
        spots = [t for d in (2, 4, 6, 0, 3, 5, 7, 1)
                 if (t := both_ways(self.walk.can_walk(pl.x, pl.y, pl.z, d)))] or [pl.pos]
        for i, m in enumerate(pets):
            m.x, m.y, m.z = spots[i % len(spots)]
            m.path = []

    # Adventurer's Rope ("[Rope"; knowledge #13325: a Teleport, 5 s cooldown; followers on Follow within
    # 12 come along, patch 2025-01-25 #5141). Live: jumps of 7, 9 and 10 tiles, an 11-tile target refused
    # (20261013_173449, 20261014_170144, _173858).
    def _rope(self):
        rope = next((s for s, it in self.items.items() if it.get("kind") == "rope" and it.get("amount", 0) > 0), None)
        if rope is None or self.t < self.rope_ready:
            return                                       # [INFERENCE] the server's answers then weren't captured
        if self.t < self.rope_combat_until:
            left = int(self.rope_combat_until - self.t + 0.999)
            m, s = divmod(left, 60)
            self._sys(f"You must wait another {f'{m}m' if m else ''}{' ' if m and s else ''}{f'{s}s' if s else ''} "
                      f"before you may use this again while in combat.")
            return
        if self.flagged():
            self.rope_combat_until = self.t + ROPE_COMBAT_COOLDOWN_S
        self._sys(TEXT_ROPE_PROMPT)
        self._cursor({"kind": "rope", "item": rope})

    def _rope_target(self, pend, f):
        pl = self.player
        x, y = f.get("x"), f.get("y")
        self.rope_ready = self.t + ROPE_COOLDOWN_S
        if x is None or x == 0x7FFFFFFF:
            return
        z = self.stand_z(x, y, f.get("z") or pl.z)
        # live 2026-10-19 10:29:07.6 and 20.6: "That location is blocked." (501942) and "Target cannot be seen."
        # (500237), each followed by a denied step; sight as for a ground target, our eye to the tile's ground
        if cheb(pl.pos, (x, y)) > ROPE_R:
            self.send(P.cliloc(500446))
            return
        if not self.walk.objects(x, y) or self._occupied(x, y):
            self.send(P.cliloc(501942))
            return
        # the point the answer names (_ground_point: graphic 0 the land at its own height; live 2026-11-09 12:23:33-53
        # four ropes at graphic 0 on Shadowspire level 1, its land at -75 under the floor, each 500237)
        point = self._ground_point(f)
        if point is None:
            return
        if self.sight.point_blocked((pl.x, pl.y, pl.z + los.EYE), point) is not None:
            self.send(P.cliloc(500237))
            return
        it = self.items[pend["item"]]
        it["amount"] = it.get("amount", 1) - 1
        self.count("ropes")
        self.rope_landing = (self.t + ROPE_LAND_S, (x, y, z))

    def _rope_land(self, to):
        """The rope's jump lands (ROPE_LAND_S after the target): us there, our followers on Follow beside us (none
        while we are flagged in PvP: knowledge #5163)."""
        pl = self.player
        if pl.ghost:
            return
        came = [] if self.flagged() else [m for m in self.pets() if m.alive and m.mode == "follow"
                                           and cheb(m.pos, pl.pos) <= 12]
        self._teleport(pl, to)
        self._place_beside(came)
        self._view()
        for m in came:
            if m.serial in self.viewing:
                self._show(m)

    def _land(self, dest):
        self.metrics["recalls"] += 1
        self._move_party(dest["at"])
        self._apply_penalty()
        self._ev("recall", phase="land", dest=dest.get("name"))
        if dest is self.sc["recall"]["rows"][0] and not self.player.ghost:
            # home: what we carried is banked (live the drop-off takes it; run.py adds --no-drop-off, the simulator
            # has no house), so a later death loses only what came after (docs/SIM.md "Red players": Gold banked)
            self.metrics["gold_banked"] = self.metrics["gold_looted"]
            self.metrics["items_banked_gp"] = self.metrics["items_looted_gp"]    # the loot items too (World._loot)
            self.loot_stones[1] = self.loot_stones[0]
            if (self.items.get(LOOT_BAG) or {}).get("hue") == 0:
                # the shelf's trapped pouches: one popped on the trip replaced (HuntLoop.check_pouch goes nowhere without)
                self.items[LOOT_BAG] = {**self.items[LOOT_BAG], "hue": pouch.TRAPPED_HUE}
                self.send(P.contained(LOOT_BAG, pouch.POUCH_GRAPHIC, 1, self.backpack, hue=pouch.TRAPPED_HUE))
            for kind, n in (RESUPPLY or {}).items():
                if kind in self.supply:
                    s, graphic, c = self.supply[kind]
                    self.items[s] = {**self.items.get(s, {}), "graphic": graphic, "amount": n, "container": c,
                                     "kind": kind}
                    self.send(P.contained(s, graphic, n, c))
            self.send(*self._status())

    # moongates: the "Moongate Destinations" menu (docs/NOTES.md "Moongate gumps"; live 21:31:00)
    def _gate_layout(self, gate, picked=None):
        rows = gate["destinations"]
        parts = ["{ resizepic 20 23 11571 236 560 }{ gumppic 48 18 2446 }{ text 75 19 2655 0 18 0 1 0 0 0 }",
                 "{ button 53 546 4005 4007 1 0 2 }{ text 95 547 63 1 18 0 1 0 0 0 }"]
        for i in range(len(rows)):
            y = 52 + 35 * i
            art = "9724 9721" if i == picked else "9721 9724"   # live: the selected row's radio art swapped
            parts.append(f"{{ button 39 {y} {art} 1 0 {10 + i} }}{{ text 75 {y + 3} 2603 {2 + i} 18 0 1 0 0 0 }}")
        return "".join(parts), ["Moongate Destinations", "Travel to Destination"] + [r["name"] for r in rows]

    def _gate_menu(self, gate, picked=None):
        """The menu; it opens with our last destination selected (live, both captures). In the heat of battle
        (hob_until) none: HOB_CLILOC (RunUO Moongate.CheckTravel)."""
        if picked is None and self.hob_until > self.t and not self.player.ghost:
            self.send(P.cliloc(HOB_CLILOC))
            self.count("hob_refused")
            return
        if picked is None:
            picked = next((i for i, r in enumerate(gate["destinations"]) if r["name"] == self.gate_last), None)
        self.gate_n += 1
        layout, lines = self._gate_layout(gate, picked)
        self.gate_gump = (self.gate_n, gate, picked)
        self.send(P.gump(self.gate_n, GATE_GUMP, layout, lines))

    def _gate_reply(self, button: int):
        _, gate, picked = self.gate_gump
        self.gate_gump = None
        rows = gate["destinations"]
        if 10 <= button < 10 + len(rows):
            self._gate_menu(gate, button - 10)          # live: the menu comes back with the pick
        elif button == 2 and picked is not None and cheb(self.player.pos, tuple(gate["at"][:2])) <= 1:
            to = rows[picked].get("at")
            if to is not None:
                self.metrics["gate_travels"] = self.metrics.get("gate_travels", 0) + 1
                self.gate_last = rows[picked]["name"]
                ghost = self.player.ghost
                self._move_party(to)
                self._apply_penalty()                   # live: at once after a moongate (stationary.py)
                self.metrics.setdefault("gate_log", []).append(
                    {"t": round(self.t, 1), "gate": list(gate["at"][:2]), "dest": rows[picked]["name"],
                     "ghost": ghost, "death_gate": bool(gate.get("ghost_only")),
                     "pets": {p.name: "dead" if p.ghost else "alive" for p in self.pets()
                              if cheb(p.pos, self.player.pos) <= 3}})

    def _apply_penalty(self):
        self.penalty = PENALTY_STEPS
        self.send(P.penalty_buff(self.player.serial, PENALTY_STEPS))
        self._sys("A stationary penalty is in effect (must move 5 tiles to remove).")

    # a test's death at a chosen moment or place
    def doom(self, t: float | None = None, tile=None, r: int = 0, pets: bool = False):
        """We die (with `pets`, our live pets with us) at game time `t` or on coming within `r` of `tile`, whichever
        comes first (_tick; World.die, as a monster's last hit would)."""
        self.doomed = (t, tuple(tile[:2]) if tile is not None else None, r, pets)

    # the healers (scenario `healers`; docs/SIM.md "The ghost run home"): their two offers
    def _fx(self, m: Mob):
        """The healer's effect on `m` with an offer and a resurrection (live 0xC0 type 3, 14186, speed 10, 16)."""
        self.send(P.effect(3, m.serial, m.serial, HEALER_FX, m.x, m.y, m.z, m.x, m.y, m.z, speed=10, duration=16,
                           fixed_dir=1))

    def _healer_offers(self, old):
        """Our move from `old` into a healer's `range` (Chebyshev, from a tile out of it), HEALER_OFFER_GAP_S or more
        after his last offer: a ghost gets the resurrection gump; the living with a dead bonded pet within the healer's
        `pet_range` of us the pets' one. His sight isn't asked: live at Totem 29 of Jacinda's 71 offers came on tiles our
        map puts out of her sight, behind her hut's walls (docs/NOTES.md "Jacinda's offer, measured")."""
        pl = self.player
        for h in self.healers:
            r = h.spec.get("range", 4)
            if cheb(pl.pos, h.pos) > r or cheb(old, h.pos) <= r or self.t < self.healer_free.get(h.serial, 0.0):
                continue
            if pl.ghost:
                self.healer_free[h.serial] = self.t + HEALER_OFFER_GAP_S
                self.healer_n += 1
                self.res_offer = (self.healer_n, (pl.x, pl.y), h.serial)
                layout = ("{ page 0 }{ resizepic 0 0 2600 400 300 }{ text 150 30 2655 0 18 0 1 0 0 0 }"
                          "{ text 60 80 2655 1 18 0 1 0 0 0 }"
                          "{ button 60 220 4005 4007 1 0 1 }{ text 95 221 2655 2 18 0 1 0 0 0 }"
                          "{ button 220 220 4005 4007 1 0 2 }{ text 255 221 2655 3 18 0 1 0 0 0 }")
                self._fx(pl)
                self.send(P.gump(self.healer_n, RES_GUMP, layout, RES_LINES))
                self._ev("healer", offer="resurrect", healer=h.serial)
            else:
                dead = [p for p in self.pets() if p.ghost and cheb(p.pos, pl.pos) <= h.spec.get("pet_range", 12)]
                if dead:
                    self.healer_free[h.serial] = self.t + HEALER_OFFER_GAP_S
                    self._fx(pl)
                    self._pet_res_gump(h.serial, [p.serial for p in dead], set())
                    self._ev("healer", offer="pets", healer=h.serial)
            return

    def _pet_res_gump(self, healer: int, pets: list, selected: set):
        """"Resurrect Followers": the live layout's buttons, a toggle per dead pet (ids from PET_RES_TOGGLE0, `selected`
        drawn 9724 9721), Guide 1, Accept 2, Decline 3; a new serial each time, as live [INFERENCE: the texts' places,
        the background]."""
        self.healer_n += 1
        self.pet_res_offer = {"serial": self.healer_n, "healer": healer, "pets": list(pets), "selected": set(selected)}
        parts = ["{ page 0 }{ resizepic 0 0 9200 340 " + str(200 + PET_RES_ROW_DY * len(pets)) + " }",
                 "{ button 23 18 2094 2095 1 0 1 }{ text 58 18 2655 3 18 0 1 0 0 0 }",
                 "{ text 110 20 2655 0 18 0 1 0 0 0 }{ text 60 45 2655 1 18 0 1 0 0 0 }{ text 60 65 2655 2 18 0 1 0 0 0 }",
                 "{ button 135 95 2151 2151 1 0 2 }{ text 170 96 2655 4 18 0 1 0 0 0 }",
                 "{ button 246 95 9721 9721 1 0 3 }{ text 281 96 2655 5 18 0 1 0 0 0 }"]
        for i in range(len(pets)):
            art = "9724 9721" if i in selected else "9721 9724"
            parts.append(f"{{ button 52 {173 + PET_RES_ROW_DY * i} {art} 1 0 {PET_RES_TOGGLE0 + i} }}")
        self.send(P.gump(self.healer_n, PET_RES_GUMP, "".join(parts), PET_RES_LINES))

    def _res_reply(self, button: int):
        _, tile, healer = self.res_offer
        self.res_offer = None
        pl = self.player
        if button != RES_ACCEPT or not pl.ghost:
            return                                   # Decline, closed: nothing
        if cheb(pl.pos, tile) > RES_MOVE_R:
            self._sys(TEXT_RES_MOVED)
            self.count("res_moved")
            return
        self._resurrect(self.mobs.get(healer))

    def _resurrect(self, healer: Mob | None):
        """Alive again where we stand (live 17:18:13.62): body, full hits, RES_MANA mana; the death gates deleted (0x1D);
        the pets stay ghosts."""
        pl = self.player
        pl.ghost, pl.hits, pl.mana = False, pl.hits_max, RES_MANA
        self.mana_next = None
        self.send(P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1, d=pl.d),
                  P.hits(pl.serial, int(pl.hits), int(pl.hits_max)), P.mana(pl.serial, pl.mana, pl.mana_max))
        self._fx(pl)
        for s in sorted(self.death_gates & self.viewing_items):
            self.viewing_items.discard(s)
            self.send(P.delete(s))
        self.metrics.setdefault("resurrections", []).append(
            {"t": round(self.t, 1), "at": list(pl.pos), "healer": healer.name if healer else None, "mana": pl.mana})
        self._ev("healer", res="player")
        self._view()

    def _pet_res_reply(self, button: int):
        off = self.pet_res_offer
        self.pet_res_offer = None
        i = button - PET_RES_TOGGLE0
        if 0 <= i < len(off["pets"]):
            # live 17:19:03.76 / 04.29: each press re-sent with that toggle drawn selected [INFERENCE: a second press
            # unselects it]
            self._pet_res_gump(off["healer"], off["pets"], off["selected"] ^ {i})
            return
        if button != PET_RES_ACCEPT:
            return                                   # Guide, Decline, closed: nothing [INFERENCE: the Guide's page]
        pets = [self.mobs[off["pets"][k]] for k in sorted(off["selected"]) if off["pets"][k] in self.mobs]
        pets = [m for m in pets if m.ghost]
        if not pets or self.player.ghost:
            return                                   # Accept with none selected: nothing
        h = self.mobs.get(off["healer"])
        if h is not None:
            self._overhead(h, TEXT_PETS_TENDED)
        for m in pets:
            # live 17:19:05.43: each pet 0xA1 10/100, 0xBF sub 0x19 alive, the effect on it
            m.ghost, m.mode, m.res_t, m.target, m.kill = False, "follow", self.t, None, None
            m.hits = max(1.0, m.hits_max * PET_RES_HITS)
            self.send(P.hits(m.serial, m.pct(), 100), P.pet_dead(m.serial, False))
            self._fx(m)
            self.count("healer_pet_res", m.name)

    # ------------------------------------------------------------ Winterlands (scenario `event`, kind winterlands)
    def _wl_build(self):
        """The train conductor at his tile (kind "npc": no fight, no offer; his click label 'Gaston the train
        conductor'), the pack's tickets (`ticket.pack`: one stack, named as live), and a session at the first tick when
        we start inside an instance (run.py --at-hunt: on the platform, its ticket spent)."""
        ev = self.event
        c = ev["conductor"]
        x, y = c["at"][:2]
        m = Mob(c["serial"], "npc", "conductor", c["name"], c.get("body", 0x190), x, y,
                self.stand_z(x, y, c["at"][2] if len(c["at"]) > 2 else 0), noto=c.get("noto", 7), spec=c)
        self.mobs[m.serial] = m
        self.wl_conductor = m
        tk = ev["ticket"]
        if tk.get("pack"):
            self.items[self._item_serial()] = {"graphic": tk["graphic"], "amount": int(tk["pack"]),
                                               "container": self.backpack, "kind": "ticket", "name": tk["name"]}
        self.wl_due = self._wl_where(self.player.pos)

    def _wl_where(self, pos) -> str | None:
        """The instance (an `offsets` key) whose copy of the island (`box`, the Normal copy's, inclusive) holds `pos`."""
        x0, y0, x1, y1 = self.event["box"]
        for name, (dx, dy) in self.event["offsets"].items():
            if x0 <= pos[0] - dx <= x1 and y0 <= pos[1] - dy <= y1:
                return name
        return None

    def _wl_roll(self, v) -> float:
        """A number as it is, a [lo, hi] range drawn from the gifts' own draws (integers: an integer)."""
        if not isinstance(v, (list, tuple)):
            return v
        if all(isinstance(e, int) for e in v):
            return self.grng.randint(v[0], v[1])
        return self.grng.uniform(v[0], v[1])

    def _wl_menu(self):
        """The conductor double-clicked: his menu within `use_r` of him, else "That is too far away."."""
        pl = self.player
        if pl.ghost:
            return
        if cheb(pl.pos, self.wl_conductor.pos) > self.wl_conductor.spec.get("use_r", 3):
            self.send(P.cliloc(500446))
            return
        self._wl_gump("menu")

    def _wl_gump(self, stage: str):
        """His gump of `stage` ("menu": 'Enter Winterlands' among its buttons; "pick": the instances with their 'N Players
        Inside' lines), both the live gump id, each a new serial (live 13:19:32.17 and 13:19:34.60)."""
        c = self.wl_conductor.spec
        self.wl_n += 1
        self.wl_gump = (self.wl_n, stage)
        self.send(P.gump(self.wl_n, c["gump_id"], c[f"{stage}_layout"], c[f"{stage}_lines"]))

    def _wl_reply(self, button: int):
        """The menu's `enter_button`: the pick. The pick's instance button within `use_r` of him: a ticket from the pack
        (none: WL_NO_TICKET_TEXT over us), us and the pets within `pets_r` of us to the instance's arrival (`arrival` +
        its `offsets`), the session started. Anything else closes it."""
        _, stage = self.wl_gump
        self.wl_gump = None
        c = self.wl_conductor.spec
        if stage == "menu":
            if button == c["enter_button"]:
                self._wl_gump("pick")
            return
        inst = next((k for k, b in c["instance_button"].items() if b == button), None)
        pl = self.player
        if inst is None or pl.ghost or self.wl is not None:
            return
        if cheb(pl.pos, self.wl_conductor.pos) > c.get("use_r", 3):
            self.send(P.cliloc(500446))
            return
        tk = next((s for s, it in self.items.items() if it.get("kind") == "ticket" and it.get("container") is not None
                   and it.get("amount", 0) > 0), None)
        if tk is None:
            self._overhead(pl, WL_NO_TICKET_TEXT)
            self.count("wl_refused")
            return
        self._consume(tk)
        dx, dy = self.event["offsets"][inst]
        ax, ay, az = self.event["arrival"]
        pets = [p for p in self.pets() if cheb(p.pos, pl.pos) <= c.get("pets_r", 12)]
        self._move_party((ax + dx, ay + dy, az), pets=pets)
        self._wl_start(inst)

    def _wl_start(self, inst: str):
        """A session in `inst`: the start line over us; its row (wl_rows: instance, start and end in game seconds,
        points, paid kills, deaths, gifts by outcome)."""
        self.wl = {"instance": inst, "start_s": round(self.t, 1), "end_s": None, "points": 0, "kills_paid": 0,
                   "deaths": 0, "gifts": {}, "_t0": self.t, "_bonus": 0.0,
                   "_left": sorted(tuple(x) for x in self.event["lines"]["left_at_s"])}
        self.wl_rows.append(self.wl)
        self._overhead(self.player, self.event["lines"]["start"])
        g = self.event.get("gifts")
        self.wl_gift_t = self.t + self.grng.expovariate(g["per_min"] / 60.0) if g and g.get("per_min") else None
        self._ev("winterlands", phase="start", instance=inst)

    def _wl_tick(self):
        if self.wl_due is not None:
            inst, self.wl_due = self.wl_due, None
            self._wl_start(inst)
        if self.wl_dot is not None and self.t >= self.wl_dot["next"] - 1e-6:
            self._wl_bleed_tick()
        s = self.wl
        if s is None:
            return
        lines, pl = self.event["lines"], self.player
        el = self.t - s["_t0"]
        while s["_left"] and el >= s["_left"][0][0] - 1e-6:
            self._overhead(pl, lines["left"].format(n=s["_left"].pop(0)[1]))
        if el >= self.event["session_s"] - 1e-6:
            self._wl_end()
        elif self.wl_gift_t is not None and self.t >= self.wl_gift_t:
            g = self.event["gifts"]
            self.wl_gift_t = self.t + self.grng.expovariate(g["per_min"] / 60.0)
            if not pl.ghost:
                self._wl_gift_drop()

    def _wl_end(self):
        """The session's time up: the end line over us, us and every pet on the island to `ejected_to` (live 13:34:28.50,
        a ghost too), its gifts gone, its row closed."""
        s, pl = self.wl, self.player
        self._overhead(pl, self.event["lines"]["end"])
        pets = [p for p in self.pets() if self._wl_where(p.pos) is not None]
        self._move_party(tuple(self.event["ejected_to"]), pets=pets)
        for g in [g for g, it in self.items.items() if it.get("kind") == "gift"]:
            self._wl_gift_gone(g)
        s["end_s"] = round(self.t, 1)
        self.wl = None
        self.wl_gift_t = None
        self._ev("winterlands", phase="end", points=s["points"])

    def _wl_pay(self, n: int, kill: bool):
        """The score line (System) for `n` points, the running total from `score.start`."""
        self.wl_score += n
        self._sys(WL_SCORE_TEXT.format(n=n, total=self.wl_score))
        self.wl["points"] += n
        if kill:
            self.wl["kills_paid"] += 1

    def _wl_kill(self, m: Mob, ours: float, theirs: float, others: bool):
        """Our side's kill (or one we hurt) in the session: its kind's points in the instance (`score.<instance>`, else
        `score.default`); `score.shared` "damage": times our side's share of the damage against other players', squared
        (live 317 shared kills fit full x share^2 with a mean error of 0.004, know #17418), else the full points for our
        kills only. A 0-point kind: no line."""
        sc = self.event["score"]
        pts = (sc.get(self.wl["instance"]) or {}).get(m.key, sc["default"])
        share = (ours / (ours + theirs)) ** 2 if sc.get("shared") == "damage" else (0.0 if others else 1.0)
        n = int(round(pts * share))
        if n > 0:
            self._wl_pay(n, kill=True)

    def gift(self, x, y, z=None, until=None) -> int:
        """A mysterious gift on the ground at (x, y) (one of `gifts.graphics`), gone at `until` (else its lifetime from
        now); its serial."""
        g = self.event["gifts"]
        s = self._item_serial()
        z = self.stand_z(x, y, self.player.z if z is None else z)
        if until is None:
            life = self._wl_roll(g["lifetime_s"])
            if g.get("taken_per_s"):                # another player opens it first at this rate a second
                life = min(life, self.grng.expovariate(g["taken_per_s"]))
            until = self.t + life
        self.items[s] = {"kind": "gift", "graphic": self.grng.choice(g["graphics"]), "x": x, "y": y, "z": z,
                         "until": until}
        self.count("wl_gifts", "dropped")
        self._view()
        return s

    def _wl_gift_drop(self):
        """A gift `near_r` tiles from us on a walkable tile at about our height (12 draws, else none) [INFERENCE: where a
        courier puts it; live they landed 2-6 off]."""
        g, pl = self.event["gifts"], self.player
        rings = g.get("near_w")                    # [[lo, hi, weight], ...]: how far off they are first seen
        for _ in range(12):
            d = self.grng.randint(*(self.grng.choices(rings, weights=[r[2] for r in rings])[0][:2] if rings
                                    else g["near_r"]))
            k = self.grng.randint(-d, d)           # a tile on the ring d tiles off (Chebyshev), its side drawn
            dx, dy = self.grng.choice(((k, -d), (k, d), (-d, k), (d, k)))
            x, y = pl.x + dx, pl.y + dy
            z = self.stand_z(x, y, pl.z)
            if abs(z - pl.z) <= 10 and any(self.walk.can_walk(x, y, z, dd) for dd in range(8)):
                self.gift(x, y, z)
                return

    def _wl_gift_gone(self, s):
        del self.items[s]
        if s in self.viewing_items:
            self.viewing_items.discard(s)
            self.send(P.delete(s))

    def _wl_open(self, s):
        """A gift double-clicked within `use_r`: gone, and one of `outcomes` by its `p` (its line over us): a trap's
        `damage` on us (and at `bleed_p` its bleed first, _wl_bleed), a score gift's `points`, a damage bonus's `x` on
        our and the pets' damage for the rest of the session."""
        g, pl, it = self.event["gifts"], self.player, self.items[s]
        if cheb((it["x"], it["y"]), pl.pos) > g.get("use_r", 2):
            self.send(P.cliloc(500446))
            return
        self._wl_gift_gone(s)
        outs = g["outcomes"]                       # (a kind may have more than one row: the trap's big and small hits)
        r = self.grng.random() * sum(o["p"] for o in outs)
        o = outs[-1]
        for c in outs:
            r -= c["p"]
            if r < 0:
                o = c
                break
        kind = o["kind"]
        self.count("wl_gifts", kind)
        if self.wl is not None:
            self.wl["gifts"][kind] = self.wl["gifts"].get(kind, 0) + 1
        self._overhead(pl, WL_GIFT_LINES[kind])
        if kind == "trap":
            if o.get("bleed") and self.grng.random() < o.get("bleed_p", 0.0):
                self._wl_bleed(o["bleed"])
            self.hurt(pl, self._wl_roll(o["damage"]), None, "gift trap")
        elif kind == "score" and self.wl is not None:
            self._wl_pay(int(o["points"]), kill=False)
        elif kind == "damage_bonus" and self.wl is not None:
            self.wl["_bonus"] = o["x"]
            self._sys(WL_BONUS_TEXT.format(pct=o["x"] * 100))

    def _wl_bleed(self, b: dict):
        """A trap's bleed (live 14:35:31.24): its line, `ticks` of `tick` every `every_s` on us and `tick_pet` on each
        live pet within `pets_r` of us, buff DOT_ICON on us till its last; a new one replaces the one on."""
        pl = self.player
        every = b.get("every_s", 3.0)
        pets = [p.serial for p in self.pets() if p.alive and not p.ghost and cheb(p.pos, pl.pos) <= b.get("pets_r", 0)] \
            if b.get("pets_r") else []
        self.wl_dot = {"next": self.t + every, "left": int(self._wl_roll(b["ticks"])), "tick": b["tick"],
                       "tick_pet": b.get("tick_pet", b["tick"]), "every": every, "pets": pets}
        self._sys(WL_BLEED_TEXT)
        self.send(P.buff(pl.serial, DOT_ICON, DOT_GUMP, "Bleed", "Damage Every 3 Seconds", float(self._wl_roll(b["tick"]))))

    def _wl_bleed_tick(self):
        d, pl = self.wl_dot, self.player
        if not pl.ghost:
            self.hurt(pl, self._wl_roll(d["tick"]), None, "gift bleed")
            for s in d["pets"]:
                p = self.mobs.get(s)
                if p is not None and p.alive and not p.ghost:
                    self.hurt(p, self._wl_roll(d["tick_pet"]), None, "gift bleed")
        d["left"] -= 1
        d["next"] += d["every"]
        if d["left"] <= 0 or pl.ghost:
            self.wl_dot = None
            self.send(P.buff_remove(pl.serial, DOT_ICON))

    def event_summary(self) -> dict | None:
        """The Winterlands sessions so far (run.py's event fields): their rows (a session still on: its end now, `open`),
        the score, the gifts by outcome, the tickets left; None without an `event`."""
        if self.event is None:
            return None
        rows = [{k: v for k, v in r.items() if not k.startswith("_")}
                | ({"end_s": round(self.t, 1), "open": True} if r["end_s"] is None else {}) for r in self.wl_rows]
        return {"sessions": rows, "score": self.wl_score, "gifts": dict(self.metrics.get("wl_gifts", {})),
                "tickets_left": sum(it.get("amount", 0) for it in self.items.values() if it.get("kind") == "ticket"),
                "refused": self.metrics.get("wl_refused", 0)}
