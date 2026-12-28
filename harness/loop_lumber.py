"""Lumber loop runner (docs/LUMBER_LOOP.md §3, §6, §12, §13).

One trip (docs/LUMBER_LOOP.md §12.5, user decision 2026-10-04) starts at home, in
Logan Wolf's house (harness/home.py, harness/data/homes.json): recall to the landing
nearest the grove (a rune of our own books from home, or a rune of the home rune
library: our own book's `library_rune` recalls into the DTF guild house first, then a
walk to the tome; places.landings) → harvest trees (each chop's logs dragged into a
trapped pouch) → recall home with our own book's home rune (its default rune when that
one lands at home, else the rune named home `rune`) → to the landing tile → set the
pouch off ourselves, open it, convert the logs to boards → store the boards in the
house's Resource Stockpile (or its secure chest). The run ends at home. No bank, no
deed creation.

Library hops (docs/LUMBER_LOOP.md §6, user decision 2026-10-07): a leg that ends
early (its trees dry or all within a creature's reach, an abort for no tree, or a
threat whose escape recall landed us home) asks the plan at home whether to carry
the logs on to the next spot from the home rune library instead of storing first
(lumber_opt.hop_choice, --hops); each leg is its own episode row (outcome 'hopped'),
and a run whose trip hopped ends after that trip.

Thieves (docs/PLAN.md "Keep thieves off the logs"; harness/pouch.py): the logs ride
in a trapped pouch (hue 38) from the chop to home, so a thief's snoop sets it
off. A pouch going off without our double-click (the explosion around us, its
sound, or its hue 38 -> 0) recalls home like a red and keeps us off the spot for
lumber_opt.THIEF_COOLDOWN_S. A player within STEAL_GUARD tiles while we chop at a
stand is a suspected thief whatever his notoriety: the runner steps KEEP_AWAY_TILES
away after a player's reaction time (an attention `thief_near` juncture); if he closes in again,
it recalls. A run starts a trip only with a live pouch (else `low_supplies`).

Harvest = Smart Harvest (user decision 2026-10-04; docs/PLAN.md "Smart Harvest
for lumber"): double-click the hatchet and answer its cursor with ourselves
(self_target); the server chops a tree within its reach that still has wood. The
tree list only chooses where to stand (next_stand); the runner stays until the
server says "You do not see any harvestable resources nearby.", then moves on.
The reach is 2 tiles (SMART_RANGE, measured from the `stand` job events: docs/NOTES.md);
every stand is still a `stand` job event.

Where: one lumber spot (--spot; harness/lumber_opt.py load_spots: the seed
spots in harness/data/lumber_spots.json plus the memory store's lumber_spots
rows), merged over the common knowledge in harness/data/loops/lumber.json
(mined from the user's demonstration: texts, captcha shape, conversion). The
overseer gets the spot, trip size and hatchet from `ctl lumber plan`.

What the loop learns lives in the harness memory store (harness/memory.py,
docs/MEMORY.md): attempts and yield per stand tile, trees out of wood (marked
when a stand says nothing nearby) or unreachable, every attempt, and one episode
row per trip, aborted trips included (outcome, why, timings, skill, hatchet, what
was still carried), which lumber_opt.py learns from. Walk memory is recorded by
the proxy.

Captcha (ANTICHEAT.md §8.8/§8.13). The real captcha is the
gump with lumber.json's id plus a text entry and the submit button. Who
answers it is the memory store's captcha mode, toggled in the viz header
(user decision 2026-10-01). "human", the default: the runner pauses and beeps
until a solve is observed in the client. "auto": captcha.solve reads the
digits from the gump layout (harness/captcha.py) and the runner answers with
the stock 0xB1; an unreadable layout or rejected answers fall back to the
human wait. The runner never replies to a gump without a reply button (the
decoys).

The runner answers no other gump, except that its Mover closes (button 0) the gump
of a moongate a route only
passes over (agent_link.Mover.close_gate_gumps). It says nothing, except "guards"
once inside a guard zone after a flight with a hostile player within 12 tiles.

Guards: jittered pacing, overall timeout, HP loss, movement stall, the agent
gate (pause/break wait, kill/budget abort), bounded retries everywhere.

Staff (speech_guard.py; docs/PLAN.md "Staff alarm on an invulnerable player in
view"): ordinary speech near us holds nothing (user decision 2026-12-14). A
mobile with a staff mark (speech_guard.staff_marks: an invulnerable player, flag
0x10, label hue 0x0B or a GM robe; each alone) coming into view raises
`gm_suspected` and the repeating staff alarm at once, a `staff_sighting` job
event on its first sighting this run, and holds the job for the overseer
(`speech_nearby`); every line that staff member says is an urgent
`staff_speech` juncture. Silent for STAFF_SILENT_S (15 s): home, store, end
the run.
When the overseer gives the all-clear (acks `speech_nearby`) while `gm_suspected`
stays open for the user, the trip ends at home (boards stored) and the run with it
(staff_wait): Dan waits for the user's ack in the house, not standing in the field
(user 2026-11-19). A run started while one is open makes no trip.

Threats (threats.py; LUMBER_LOOP.md §13): a monster close enough to flee from
gets an escape: legs of ESCAPE_RUN tiles until it gives up the chase (out of view,
or far and not closing in: it rubber-bands back to its spawn), then harvest at the
next stand out of its reach. Damage from a single creature at healthy hits
(--creature-recall-at) gets a run the same way; damage again soon after the
walk-away (--creature-rehit-s), low hits, two attackers or no escapes left recall home.
Trees within reach of a known-aggressive creature in view are left for later.
A player/red threat, or a monster that keeps pace with us stops the run. An abort
while harvesting stashes loose logs in the trapped pouch when that is safe (with
no live pouch it converts them), so carried wood is protected. A break announced
by the agent gate (break_due) ends the trip early: home, convert, store, exit 0
for `ctl break` at home.

Tracking (tracking.py; LUMBER_LOOP.md §13 "Tracking reds"): Hunting murderer
players is kept on for the whole run (at the start, after travel, between chops
whenever the server's lines or the buff say it's off; one try per --track-retry-s).
A murderer hit within --track-react-range tiles (a known PK's at any distance) at a pvp spot is a
red sighting: recall home like for a red in view. Every murderer hit is a `pk_seen` event
(source 'tracking'); only near ones count as the spot's hazard.

Run:  python harness/loop_lumber.py --spot horseshoe_bay [--trips 1] [--logs-per-trip 15]
"""
import argparse
import json
import math
import os
import re
import sys
import time
from dataclasses import replace

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
from agent_link import (Abort, Link, Mover, cheb, containers_to_open, log, not_above, reach_z,  # noqa: E402
                        serial_of)
import uomap  # noqa: E402
import pathfind  # noqa: E402
import nav  # noqa: E402
import localmap  # noqa: E402
import escape as escape_mod  # noqa: E402
import guards  # noqa: E402
from humanize import PROFILES, Human  # noqa: E402
from uo.gumps import parse_layout  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402
import ledger as ledger_mod  # noqa: E402
import threats  # noqa: E402
from speech_guard import SpeechGuard, staff_check_speech, staff_hints, what  # noqa: E402
import alerts  # noqa: E402
import lumber_opt  # noqa: E402
import travel_guard  # noqa: E402
import stationary  # noqa: E402
import places  # noqa: E402
import home as home_mod  # noqa: E402
import mount as mount_mod  # noqa: E402
import captcha  # noqa: E402
import combat  # noqa: E402
import healing  # noqa: E402
import tracking  # noqa: E402
import pouch  # noqa: E402
import aspects  # noqa: E402
import known_pks  # noqa: E402
import shelf as shelf_mod  # noqa: E402
import convert as convert_mod  # noqa: E402
import stockpile as stockpile_mod  # noqa: E402
import task_wrap  # noqa: E402
import moongate  # noqa: E402

RECALL_S = 2.0                # Recall cast time (docs/research/TRAVEL_DEATH.md)
FINISH_CHECK_S = 2.0          # how often the run looks for a `ctl stop --after-trip` request (a meta read)
# an abort away from home recalls home this many times at most, ABORT_RECALL_WAIT_S apart, before the run exits where it
# stands (live 2026-11-27 23:20:05, lumber-20261127-231800-2aed: a 36 s server freeze, "recall home after the abort:
# recall not possible: the book's gump 0x5C7DB029 didn't open", the gump came 9 s later; Dan left at witcher_206)
ABORT_RECALL_TRIES = 3
ABORT_RECALL_WAIT_S = 10.0
# Lawless regions (guards.LAWLESS_ENTER; recall is refused there). Live 2026-11-19 10:21-10:22 (mining-20261119-101907-372a,
# forge_1193_1066 by Smugglers Den): Dan dug at stands inside one, a tracked red's recall was refused ('restricted'),
# the guards were out of reach on foot, the run stopped at (1187, 1013) and Lei Fang killed him there 35 s later; the
# tile he had last walked outside it was 12 tiles away
LAWLESS_BACK_MAX = 40         # leave_lawless walks back to the last tile outside only within this many tiles
LAWLESS_STOP = "stepped into a lawless region"   # walk_to_work's answer when a step to a stand or tree crossed into one
# the agent gate's daily budget left (gate daily_remaining_s, active time) at or below which the trip winds down and
# goes home like a break: the gate refuses every action at 0, the recall home too (live 2026-11-08 22:46:40,
# mining-20261108-224015-2660: "recall home after the abort: action 0x06 refused: ERR daily agent budget exhausted",
# Dan left at forge_2426_413). The leg's end, the recall pair and the store at home take ~2 min of active time
CAP_MARGIN_S = 600.0
# the gate's next break (next_break_in_s, agent time) at or below which no trip starts: the trip would end at the break
# due right after the recall out (live 2026-11-20 19:47, lumber-20261120-194720-038a: started 11.5 min before the break,
# break due 1.5 min in, 8 boards for two recall charges); --break-soon-min sets it, 0 = off
BREAK_SOON_MIN = 15.0
# a packed hatchet's double-click only equips it (0x1D + 0x2E, no cursor: live 2026-11-20, all 12 uses after a cast in
# session 20261120_174441); after the equip, this long for a cursor before the second double-click
EQUIP_CURSOR_GRACE_S = 0.5
# An Outlands faction waypost marker's click label (live: "FACTION WP 17" at witcher_66, 6 sightings;
# "1Frozen Ruin Waypost", 17; wiki.uooutlands.com/Factions "Wayposts")
WAYPOST = re.compile(r"Waypost$|^FACTION WP \d+$", re.IGNORECASE)
NEXT_STAND_PLANS = 6          # nearest trees (straight line) whose stands next_stand() compares
RETHINK_PLANS = 3             # nearer trees (straight line) whose routes tree_rethink plans per look
# Smart Harvest's reach (Chebyshev tiles from our tile to a tree it may chop): 2, measured 2026-10-08 over 4 768
# `stand` job events (docs/NOTES.md "Reach is 2 tiles"): when the server turned us between two chops, the nearest
# map tree that way stood at 1 tile 657 times, 2 tiles 348, 3+ 15. It decides which trees a stand counts
# (next_stand) and which ones a "nothing nearby" marks out of wood (work_stand). At 1 the trees 2 tiles off that a
# stand had emptied stayed candidates, and 25 % of stands said "nothing nearby" at the first attempt; at 3, trees
# with wood would be ruled out (a 45 min replay: 1 015 stands skipped that still gave logs).
SMART_RANGE = 2
SURVEY_R = 6                  # trees within this many tiles of a stand go into its `stand` event (the measurement)
TREE_RECHECK_S = 5.0          # on the way to a tree, look this often for a nearer clear one (work_stand)
TREE_SWITCH_GAIN = 8          # ... at least this many tiles nearer than the one we walk to
LOCAL_TREES_R = 15            # trees this close to us join the candidates when the spot's are all guarded or
#                               after an escape (local_trees; user, 2026-10-05: chop the trees where we are)
TREE_DROP_COOLDOWN_S = 120.0  # a tree dropped because a zone covered it waits this long (next_stand)
# Roaming creatures boxing a grove out (user 2026-10-09, witcher_181: ants and a cougar covered ~30 trees in a row
# on 40-150-step walks, no logs for 2 min 50 s, "Dan is bouncing around too much"): no logs for ZONE_STALL_S with
# at least ZONE_STALL_DROPS trees dropped for creature zones ends the harvest like every tree guarded; and a tree
# more than ZONE_FAR_TREE tiles off is passed over while a creature in view stands within its zone + ZONE_FAR_MARGIN
# of it (taken only when no other tree is free)
ZONE_STALL_S = 90.0
ZONE_STALL_DROPS = 5
ZONE_FAR_TREE = 30
ZONE_FAR_MARGIN = 10
RECENT_ZONE_S = 60.0          # a creature that left the view keeps its zone at its last tile this long (tree_guards)
# A creature last seen at least VIEW_EDGE_R off that left the view keeps its route zone for ROUTE_ZONE_S
# (aggro_zones): we walked it out of view and may walk it back in [INFERENCE: update range 18 on
# Outlands, witcher_253's giant rat flickered at 19]; one that vanished nearer was removed. Longer
# memory only bends routes round where a creature no longer is (tree choice keeps RECENT_ZONE_S).
VIEW_EDGE_R = 15
ROUTE_ZONE_S = 10.0
DIR_NAMES = ("N", "NE", "E", "SE", "S", "SW", "W", "NW")
AT_GROVE = 10                 # tiles from the area's edge that count as being at the grove already (no travel)
LANDING_SLACK = 3             # tiles from the chosen rune's tile a recall out may land (live: on the tile) before it is wrong
HOP_MIN_HITS = 0.8            # a library hop needs at least this share of max hits (else storing at home first)
# the stash's lift waits this long after the chop's target (live 2026-10-05 10:09:30: a lift 0.47 s after the
# hatchet's double-click got "You must wait to perform another action." and the logs stayed loose)
STASH_AFTER_S = 0.8
BOOK_FULL = 10               # a runebook's charges when full (docs/NOTES.md "Storage shelves": the shelf tops it up to 10)
CHEST_REACH = 2               # tiles from the home chest to drop into it [INFERENCE: RunUO's 2-tile item reach]
# A recall home the place refuses ("Magical travel is not allowed in this location."): a public moongate within
# GATE_OUT_R tiles to GATE_OUT_DEST, a guarded town (live 2026-11-03 14:38: the Seer took Dan from the arrival gate at
# (7338, 1220) to Cambria, (1742, 2872) "under the protection of the town guards", and the recall home went from
# there), then the recall again (gate_out)
GATE_OUT_R = 12
GATE_OUT_DEST = "Cambria"
# Coloured-wood success, e.g. "You chop some dullwood logs and put them in your backpack."
# (live 2026-10-02, Terran; unmatched it counted as an unknown outcome and aborted the trip)
COLORED_CHOP = re.compile(r"You chop some [a-z]+ logs and put them in your backpack\.$")
SPEECH_POLL_S = 1.0           # while held for staff: state reads + all-clear checks
STAFF_SILENT_S = 15.0         # a staff hold with no word from him this long: home, end the run (user 2026-12-14)
THREAT_MARGIN_S = 1.0         # reaction + packet latency on top of the cast
# Self care casts (care_cast): the spell's target cursor (Greater Heal's cast delay ~1.5 s [INFERENCE: RunUO
# circle 4 casting delay]), then the heal or cure taking effect after our target answer
CARE_CURSOR_WAIT_S = 4.0
CARE_RESULT_WAIT_S = 2.5
# The same cast in a getaway (escape_heal, standing): Greater Heal's 1.25 s (Heal's 0.5 s) plus slack for its cursor, a
# moment for the hits; a disturbed cast answers with 500641 at once, so neither wait holds up the recall that follows
ESCAPE_HEAL_CURSOR_WAIT_S = 2.0
ESCAPE_HEAL_RESULT_WAIT_S = 0.6
# Dispel Field (Magery 5th circle, "An Grav"; dispel_field): a field spell on our route (Mover `dispel`; user
# 2026-10-11: "PKs will also cast walls as Jimi Hendrix did (In Sanct Ylem)"). 1.5 s cast (wiki Magery, knowledge
# #11592: 5th circle), 100 % at Magery 70; it may target the field's tile (patch 2022-02-24, knowledge #6904)
DISPEL_FIELD = combat.spell_id("dispel field")
DISPEL_CURSOR_WAIT_S = 2.5
# Wards (healing.WARDS, user 2026-10-09): their buff comes with the spell, no target cursor (live 2026-10-10)
WARD_WAIT_S = 4.0
WARD_RETRY_S = 60.0                # a ward that didn't come up (a fizzle, an unknown refusal): tried again after this
WARD_IN_EFFECT_RETRY_S = 600.0     # the server says it's in effect though our state lacks its buff (a proxy restart)
WARD_IN_EFFECT_CLILOCS = (501775, 1005417, 1005559, 502173)   # "This spell is already in effect." and kin
WARD_IN_EFFECT_TEXT = "already currently in effect"           # live 2026-10-03: "That spell is already currently in effect."
WARD_NO_SPELL_CLILOCS = (500015, 500016)                      # "You do not have that spell!": not again this run
WARD_NOT_RECOVERED_CLILOC = 502644   # "You have not yet recovered from casting a spell."
WARD_RECOVER_S = 1.5                 # between two ward casts (live 2026-10-10 15:34:35: back to back drew 502644;
#                                      the 2026-10-10 capture's 3 s gap landed both)
# the server's cooldown, e.g. Magic Reflection after it reflected a spell (live 2026-10-10 13:59:15, 14 s left)
WARD_COOLDOWN_RE = re.compile(r"You must wait another (\d+) seconds? before you may cast that again")
# Waits stay watchful (LUMBER_LOOP.md §13 "Blind waits"; live 2026-10-03, Bastet: the red came into
# view during the chop's 2.1 s aim pause and the recall went out 2.5 s after sight): every human pause
# and every wait for a server result reads the state and runs the threat checks at least this often.
# 0.2 s until 2026-10-06, when a state read cost ~60 ms (a proxy keeping 5,600 closed captcha gumps);
# a read is ~0.5 ms since, so looking every 0.05 s takes a quarter off the sight -> escape latency.
LOOK_EVERY_S = 0.05
BLIND_PAUSES = frozenset({"drag"})   # lift -> drop: nothing may come between (an item on the cursor)
TOOL_CURSOR_WAIT_S = 0.5      # a threat right after the hatchet's dclick: its cursor still comes, then is cancelled

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DATA = os.path.join(ROOT, "harness", "data")
LAYER_BACKPACK = 0x15
HATCHETS = (0x0F43, 0x0F44)
# A hatchet loses one use per successful chop and breaks at 0 ("You broke your axe.", cliloc 500499, with that
# chop's logs): hatchet 0x5D8F64ED went 1125 -> 154 uses (971) over 970 successes (live 2026-10-07/08). A trip
# carries enough uses for its quota at the fewest logs a success has given (11,398 successes since 2026-10-06:
# min and p10 5, mean 8.2): user decision 2026-10-08, after a worn lone hatchet broke 1528 logs into a trip.
HATCHET_LOGS_MIN = 5
HATCHET_LABEL_WAIT_S = 2.0   # a single click's "(N uses remaining)" label
USES_LABEL = re.compile(r"\((\d+) uses remaining\)")
LOGS = tuple(range(0x1BDD, 0x1BE3))
BOARDS = (0x1BD7,)
DROP_AUTO = 0x7FFFFFFF        # client drop-into-container auto-position (demo)
# A stash lift the server refuses (0x27; live 2026-11-07 18:19:52, mining-20261107-172756-cdaa: 0.38 s after the forge's
# smelt double-click, cliloc 500119 "You must wait to perform another action.", the 452 ingots left loose in the pack)
# is sent again after STASH_RETRY_S, up to STASH_LIFT_TRIES lifts; no drop follows a refused lift
STASH_LIFT_TRIES = 3
STASH_RETRY_S = 0.6
ESCAPE_MARGIN = 2             # an escape ends this many tiles beyond the monster's reach (flee radius or spell range)
# Hits lost within this long of a walk's step down a ledge (Mover.fell: more than pathfind.FALL_DROP_Z), with no swing,
# spell or damage packet, are the fall's (user 2026-11-02: "That is indeed fall damage"; live at forge_1173_2397 twice:
# -5 as a bare 0xA1, and "taking damage, no creature in view" recalled home both times): not a threat, the walk goes on
FALL_HIT_WINDOW_S = 2.0
ESCAPES_PER_TRIP = 8          # monster escapes per trip (runs from damage included); one more threat stops the run
ESCAPES_PER_MONSTER = 3       # escapes from one creature per trip: one that comes back a 4th time guards the grove
# A walk-away runs in legs until each creature has given up (user 2026-10-07: "if you run far enough from a
# monster it rubber bands back to its spawn point, and you can continue chopping"; how far is unmeasured on
# Outlands, so we run until it's out of view or ESCAPE_RUN off and not closing in, and log each `leash`)
CHASE_LEGS_MAX = 6            # legs of an escape before a creature still following sends us home
CHASE_MAX_MOVES = 200         # steps of an escape, all legs, before the same
LEASH_LOOK_S = 2.0            # shaken off: watch this long before chopping on (one coming back: more legs)
RECALL_ALERT_TRIES = 2        # failed recalls away from a creature before the urgent keep_running juncture
RECALL_RETRY_S = 10.0         # between recall casts while nothing is after us (run_and_recall)
KEEP_RUNNING_LOOK_S = 0.5     # how often run_and_recall looks around while nothing is after us
# Creatures we can see (user, 2026-10-05: "just not move into aggro range of mobs we can see while
# lumbering"): RunUO's monsters perceive within 10 tiles (BaseCreature rangePerception, the usual
# spawn argument) [INFERENCE for Outlands]; trees and routes keep AGGRO_R from every one in view
AGGRO_R = 13
# A melee creature on another level isn't fled from or zoned (cut_off; user 2026-11-02: "Dan is running from a
# skeleton that is on a different z-level... that was a good spot but he recalled out"; live mining-20261102-211805-d8d8
# at forge_2113_2175, 21:23-21:24: a skeleton at (2105, 2184) z 47-50 on a ledge above Dan at z 0 never left its
# tile; 6 escapes from it, then "came back after 3 escapes" recalled home): |dz| at least LEVEL_APART_Z, and no walk on
# the map from its tile to beside us within LEVEL_ROUTE_MAX steps (~3 s of its pace, the recall budget, x 3)
LEVEL_APART_Z = 16
LEVEL_ROUTE_MAX = 24
# An escape runs far, not a few steps (user, 2026-10-05: "a few steps isn't going to break aggro"):
# its goal is at least ESCAPE_RUN tiles from what we flee [INFERENCE: past perception and view]
ESCAPE_RUN = 20
# ... and each leg after it at least this many tiles from where it starts: the goal is ESCAPE_RUN from where the creature
# is, and one following at half our pace stays ~ESCAPE_RUN - legs/2 behind, so goals shrank to 1-3 steps and six legs
# (CHASE_LEGS_MAX) ran out in 31 steps, short of where a leashed creature gives up (test_loop_lumber leash after
# 35e37a9's straighter, unjittered walks; the same user rule: a few steps don't break aggro)
ESCAPE_LEG_MIN = 8
ESCAPE_LEG_MOVES = 80         # steps of one leg at most
# Escape goals on the map: tiles the walk rules reach from us within this many tiles (escape_tiles). Straight-away
# tiles alone can be rock: live 2026-10-20 10:35 at Desert Outpost all three were unstandable, no route within the
# bound, and a horse archer shot Dan from 100 to 20 hits through six disturbed recalls; the way out was 18 steps west
ESCAPE_SEARCH_R = 40
# Before a recall away from creatures, run until each attacker is this far: a 2 s cast next to them
# is disturbed, and a caster's spells reach 12 (threats.CREATURE_SPELL_RANGE)
RECALL_GAP = threats.CREATURE_SPELL_RANGE + 2
RECALL_GAP_MAX_MOVES = 60
# A pacer: a ranged creature that keeps its distance as we run (live 2026-10-08 witcher_336: a mounted gloomwood
# hunter's arrows every 2.26-2.29 s from 9-10 tiles while Dan ran 7 tiles, and 10-11 more before each recall; both
# recalls disturbed 1.07-1.23 s in, dead 7 s after the first arrow). Running gains nothing on it; Recall's cast takes
# ~2.0 s (power words to cursor 2.02 s, live 10:56:01), so run_and_recall stands and casts the moment its next shot
# lands (next_shot_gate). Two shots by one creature within PACE_WINDOW_S, the later one with us PACE_MOVED tiles
# on and it no farther off (PACE_SLACK) make it one.
PACE_WINDOW_S = 10.0
PACE_MOVED = 3
PACE_SLACK = 1
PACER_WAIT_MAX_S = 5.0        # the longest wait for a pacer's next shot before casting anyway
PACER_SHOT_FRESH_S = 0.15     # a shot this recent when the wait starts counts as its next one
DEATH_BLAME_S = 15.0          # a creature that hit us this recently is the death's cause (died)
MOUNT_FOLLOW_S = 4.0          # after the recall out, how long a following mount gets to come into reach (mount_after_recall)
# Players (option E, player_escape): one within spell range (12, threats.SPELL_WORDS_RANGE) is run from
# until PLAYER_RECALL_GAP tiles off or out of view before the recall: a mounted PK then needs ~0.6 s to
# be in range again plus his own cast, more than our 2 s Recall needs only when he has no spell held
# [INFERENCE]. The running heads for the nearest guarded place reachable on foot (guard_route; user
# 2026-10-11), legs of GUARD_LEG_STEPS route tiles, a recall cast whenever the gap is open.
PLAYER_RUN_RANGE = threats.SPELL_WORDS_RANGE
PLAYER_RECALL_GAP = threats.SPELL_WORDS_RANGE + 6
GUARD_LEG_STEPS = 40          # a guard run's leg: this many route tiles ahead (the Mover plans it like an escape leg)
GUARD_LEG_RADIUS = 1          # ... arrived within this of its tile
GUARD_ROUTE_NEAR = 30         # the spot's cached guard route serves an escape within the area's radius + this
GUARD_ROUTES_META = "lumber_guard_routes"   # the store's cache of spot guard routes (guard_route_ready)
# Faction-tagged players (faction_threat, user 2026-10-09): home only in a group, at a faction zone, within
# FACTION_NEAR tiles (12: the user's pick after the 2026-10-09 death; a mounted player covers it in ~1.2 s), or
# once he has come FACTION_CLOSING tiles nearer to us by his own moves
FACTION_NEAR = 12
FACTION_CLOSING = 3
PACK_DEPTH_MAX = 16           # container nesting bound when looking for the hatchet
FLEE_ARRIVAL_WAIT_S = 1.5     # after a flight arrives: how long its 500112 may still come (data.confirmed)
TREE_DETOUR = 3              # a route to a tree may be this many times its Chebyshev distance ...
TREE_ROUTE_MIN = 30          # ... or this many steps, whichever is more; longer: the next stand (work_stand)
WALK_HITS_MAX = 2            # hits that cost hits while walking away from a creature: this many, home (hit_verdict)
ESCAPE_DETOUR = 2            # an escape route may be this many times its goal's distance ...
ESCAPE_ROUTE_MIN = 12        # ... or this many steps; none of the goals that short: recall home (escape)
# Thieves (docs/PLAN.md "Keep thieves off the logs"; docs/research/THREATS.md §7 T3): any player this
# close while harvesting is a suspected thief (they look blue until the steal; the steal needs 1 tile)
STEAL_GUARD = 2
# Farther than this from every stand of the mining spot (an unplanned teleport with no way back, Mover.step_back) ends
# the leg at once (live 2026-11-03 14:30:12, mining-20261103-141742-4bc0: a stand walk at forge_3537_1948 stepped onto
# an unknown teleporter at (3523, 1914), out at (7338, 1220, -55); 90 stands "no route" for 110 s before the leg
# ended); from every candidate tree after a pause, a lumber leg too (away). Beyond the farthest library landing from
# its forge (61 tiles, 2026-11-03) and any escape run
AWAY_TILES = 150
KEEP_AWAY_TILES = 4           # the keep-away step ends at least this many tiles from every suspect
KEEP_AWAY_MOVES = 30          # its step bound


def h(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def self_target(st: dict, cur: dict) -> bytes:
    """Smart Harvest's answer to the hatchet's cursor: 0x6C on ourselves with combat.target_self
    (the fields `ctl act target self` sends): our serial, our tile's x/y and z as movement truth
    has them, our body as the graphic. Byte-equal to the stock client's in capture
    20261001_214649 at 23:20 and 23:47 (test_loop_lumber.py unit_capture_smart_harvest). The z is
    movement's, not the world model's self z, which said 10 there while the client sent 0."""
    return combat.target_self(cur, st["movement"]["self_serial"], st["movement"]["pos"],
                              (st["world"].get("self") or {}).get("body"))


def facing_to(a, b) -> int:
    """The direction 0..7 from tile a to tile b as RunUO's Utility.GetDirection quantizes it (a
    straight one within a 3:1 slope, else the diagonal) [INFERENCE for Outlands: RunUO's harvest
    turns the harvester to face the target; live 23:47 the turn pointed at the one tree there]."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    adx, ady = abs(dx), abs(dy)
    if adx >= ady * 3:
        return 2 if dx > 0 else 6
    if ady >= adx * 3:
        return 4 if dy > 0 else 0
    if dx > 0:
        return 3 if dy > 0 else 1
    return 5 if dy > 0 else 7


LEG_KEYS = ("leg", "kind", "method", "book", "library", "witcher_rune", "landing", "ok", "attempts", "s", "walk_s",
            "failure", "charges", "mana_used", "reagents_used")


def leg_summary(data: dict) -> dict:
    """A travel leg's job-event data reduced to the trip row's `travel` entry, plus
    `tries`: each cast's method, failure, and elapsed time ("charge", null, 2.2)."""
    out = {k: data[k] for k in LEG_KEYS if data.get(k) is not None}
    out["tries"] = [[t.get("method"), t.get("failure"), t.get("elapsed_s")] for t in data.get("tries") or []]
    return out


def pack_depth(items: dict, container: int, me: int, pack: int) -> int | None:
    """How deep an item whose container is `container` sits: 0 worn (on `me`),
    1 in the backpack, 2 in a bag in it, ... None elsewhere (a chest, the
    ground, a container the world model doesn't know)."""
    if container == me:
        return 0
    depth = 1
    while container != pack:
        ent = items.get(f"0x{container:08X}")
        if ent is None or ent.get("container") is None or depth > PACK_DEPTH_MAX:
            return None
        container = serial_of(ent["container"])
        depth += 1
    return depth


def in_hand(world: dict, item: int, me: int) -> bool:
    """Whether `item` is worn by `me` (its container is us) in a state-port world."""
    it = (world.get("items") or {}).get(f"0x{item:08X}") or {}
    return it.get("container") is not None and serial_of(it["container"]) == me


class WatchIO(escape_mod.LinkIO):
    """convert.py's IO over the runner's link: every read is the runner's own (state: the guards;
    look: the ledger, pouch and threat checks), as in its waits (wait_for)."""

    def __init__(self, loop):
        super().__init__(loop.link)
        self.loop = loop

    def poll(self):
        st = self.loop.state()
        self.loop.look(st)
        new = self.link.events[self.cursor:]
        self.cursor = len(self.link.events)
        return st, new


def row_hatchet(start: dict | None, worn_chopping: bool | None) -> dict | None:
    """The trip row's `hatchet` (lumber_opt.character's entry at the trip start) with
    `worn` as it was when the last chop's cursor came, when the trip chopped: the server
    equips a packed hatchet on the double-click, and every cast (Magic Reflection at
    home, a recall) puts it back in the pack, so at the start it is often packed
    (live 2026-10-03, trip 1: worn False at 21:43:43, in hand from the first chop at
    21:44:39 to the end). `worn_at_start` keeps the start reading."""
    if start is None or worn_chopping is None:
        return start
    return {**start, "worn": worn_chopping, "worn_at_start": start.get("worn")}


def hit_verdict(*, hits, hits_max, recall_at: float, attackers: list, players: list, escapes: int,
                since_run_s: float | None, rehit_s: float, walking: bool = False,
                can_escape: bool = True, walk_hits: int = 0) -> str | None:
    """Damage taken (LUMBER_LOOP.md §13 "Running from a creature"): why it must send
    us home (monster_stop), or None to run from it (walk out of its reach and chop on
    at a stand outside it; while already walking away: walk on). Home when a hostile
    player is in view, nothing in view or just out of it (threats.unseen_attackers) could
    have hit us, two or more creatures could have, hits are below recall_at of max, the
    walk-away has already taken
    WALK_HITS_MAX hits that cost hits (`walk_hits`, this one included: it outranges the
    walk; live 2026-10-05 a brackish water's -20, -16 on the way, then -44 during the late
    recall: home at 7/100), the attacker is next to us while we walk away (it caught up:
    live 2026-10-05 a hoarfrost's -38 at 1 tile, "walking on", dead 2 s later), it came within
    rehit_s of arriving from the last walk-away, or no escape is left (a speech hold,
    ESCAPES_PER_TRIP)."""
    if players:
        return f"taking damage with a hostile player in view ({players[0]})"
    if not attackers:
        return "taking damage, no creature in view or just out of it that could have hit us"
    if len(attackers) >= 2:
        return f"taking damage, {len(attackers)} creatures attacking"
    if hits is None or not hits_max:
        return "taking damage (hits unknown)"
    if hits < recall_at * hits_max:
        return f"taking damage, hits {hits}/{hits_max} below {recall_at:.0%}"
    if walking and walk_hits >= WALK_HITS_MAX:
        return f"hit {walk_hits} times while walking away: it outranges the walk-away"
    if walking and any(0 <= getattr(t, "distance", -1) <= 1 for t in attackers):
        return "it caught up with us while walking away"
    if walking:
        return None
    if since_run_s is not None and since_run_s <= rehit_s:
        return f"still taking damage {since_run_s:.1f} s after the walk-away"
    if not can_escape:
        return "taking damage during a speech hold: no escape"
    if escapes >= ESCAPES_PER_TRIP:
        return f"taking damage after {escapes} escapes this trip already"
    return None


class Unsafe(Abort):
    """Stop at once, without converting the carried logs first: a player or red
    threat, death, or a server restriction (captcha)."""


class Escape(Exception):
    """Monster threats to walk away from (LumberLoop.escape), then carry on; `hit`:
    the monster_hit episode when damage sent us (LumberLoop.creature_hit)."""

    def __init__(self, monsters, summary: str, hit: dict | None = None):
        super().__init__(summary)
        self.monsters = monsters      # [threats.Threat]
        self.summary = summary
        self.hit = hit


class KeepAway(Exception):
    """Players within STEAL_GUARD tiles while harvesting, suspected thieves (threats `thief`):
    step out of their reach (LumberLoop.keep_away), then carry on."""

    def __init__(self, suspects):
        super().__init__(", ".join(t.name or f"0x{t.serial:08X}" for t in suspects))
        self.suspects = suspects      # [threats.Threat]


class InGuards(Exception):
    """The server said we're under the guards' protection (cliloc 500112) during a flight."""


def alert(sound: bool = True):
    """Captcha alert sound (alerts.handoff): the human is to solve it."""
    alerts.handoff(sound)


class LumberLoop:
    # What the job harvests and carries; a subclass (loop_mining.MineLoop) sets its own
    JOB = "lumber"                  # job_event / juncture / episode / intent name
    SKILL = "Lumberjacking"         # the trip row's skill_end / skill_gain
    YIELD = LOGS                    # carried at a leg's start (carried_in)
    STASH = LOGS                    # stash() moves these into the trapped pouch
    POUCHED = LOGS + BOARDS         # a pouch holding these is the live one (log_pouch)
    CARRIED = {"logs": LOGS, "boards": BOARDS}   # the theft event's and trip row's carried counts
    HOME_DONE = "boards stored"     # what a finished trip did at home (run's log lines)
    cap_near = False                # the gate's daily budget is down to CAP_MARGIN_S (check_gate sets it)
    staff_wait = False              # all-clear given with gm_suspected still open: the trip ends at home (speech_hold)
    gate_held_s = 0.0               # seconds a paused or break gate has held our actions this run (gate_waited)

    def __init__(self, link: Link, memory: Memory, know: dict, args, base: dict | None = None):
        self.link = link
        link.on_gate_wait = self.gate_waited
        self.k = know
        self.know_base = base if base is not None else know   # loops/lumber.json before the spot: a hop's new spot
        self.args = args
        self.hops_done = 0           # library hops so far this trip (leg)
        self.deadline = self.clock() + args.timeout
        self.start_hits = None
        self.human = Human(args.human, seed=args.seed, fast=args.human_fast, log=log, sleep=self.pause)
        self.mover = Mover(link, memory, self.human, max_blocked=args.max_blocked,
                           guard=self.check_guards, doors=True, use_map=not args.no_map, dispel=self.dispel_field)
        self.still = stationary.Stationary(self.mover, self.human)
        self.memory = memory
        self.stats = {}
        self.trip_n = None
        # a creature is a threat when it's in war mode, murderer-red or known aggressive
        # (threats.Params, plus every body the store has seen hostile: travel_guard.learned_params);
        # a wandering goat isn't. A player within STEAL_GUARD tiles is `thief` (acted on while harvesting)
        self.watch = threats.Watch(travel_guard.learned_params(memory, threats.Params(steal_guard=STEAL_GUARD)))
        # players who attacked or killed us before are fled on sight (known_pks; user 2026-10-10)
        self.watch.params = replace(self.watch.params, known_pks=known_pks.keys(known_pks.load(memory)))
        self.last_threats = None
        self.seen_hostiles = set()
        self.ledger = ledger_mod.Ledger()
        self._intent = None          # last reported (kind, text, target), restored after a captcha
        self.speech = SpeechGuard()  # staff marks in view and what staff say (check_staff)
        self.pending_staff = []      # mobiles with staff marks come into view, held for at the next work-mode check
        self.mode = "work"           # "work" | "escape" (walking away) | "salvage" (converting before a stop)
        #                              | "gap" (running from a threat before a recall, or to the guards)
        self.holding = False         # in a speech hold: the overseer has control
        self.escapes = 0             # monster escapes this trip
        self.danger = {}             # serial -> ((x, y), tiles): monsters escaped from this trip and their reach;
        #                              ("was", serial) -> the same around where it was when we escaped (fixed)
        self.run_arrived = None      # time.time() when the last walk-away ended (--creature-rehit-s)
        self.walk_hits = 0           # hits that cost hits during the current walk-away (hit_verdict walk_hits)
        self.walk_goal = None        # (x, y) of the stand or tree a walk heads for (walk_to_work), for run_past
        self._lawless_store = None   # the store's lawless_points on the spot's facet (near_lawless; read once a run)
        self._lawless_cover = (None, set())   # (the point counts it was built from, tiles within LAWLESS_KEEP of them)
        self.run_past_from = {}      # creature serial -> (x, y) where run_past first weighed it
        self.ran_past = set()        # (serial, goal) pairs run_past logged
        self.cut_off_now = set()     # creature serials on another level with no way to us (cut_off), this state read
        self._cut_off = {}           # (serial, its tile, our tile) -> cut_off's verdict
        self.creature = self.new_creature_tally()   # this trip's creature cost: the episode row's `creature`
        self.avoided = set()         # (tree, creature serial) pairs logged as left alone (next_stand)
        self.recent_guards = {}      # creature serial -> (threat, (x, y), zone tiles, monotonic time last seen) (tree_guards)
        self.dropped_trees = {}      # (x, y) -> monotonic time a creature's zone made us drop the walk to it
        self.no_route = set()        # (x, y) of trees no route reached this trip (no_route_tree)
        self.switch_tree = None      # (x, y) tree_rethink switched the walk to: next_stand's next pick
        self.recalled_home = False   # an escape recall landed this trip (recall_out): trip's home_after_recall
        self.swingers = {}           # attacker serial -> time of its latest swing or spell at us since the last escape
        self._swing_scan = 0         # link.events index scanned for swings and spells on us
        self.spelled = []            # (time, caster or None) of spells on us (threats.spell_on_us) not yet dealt with
        self.hit_by = []             # serials creature_hit blamed in this threat check (the junctures' `attackers`)
        self.shots = {}              # serial -> [(time, its distance, our tile)] of ranged shots at us (pacer)
        self.attacked = {}           # serial -> (time, player?) of the latest hit blamed on it (died's cause)
        self.hatchet_worn = None     # this trip: the hatchet in hand when a chop's cursor came (trip row hatchet.worn)
        self.break_due = False       # the agent gate announced a break (break_due)
        self.task_id = os.environ.get("UO_TASK_ID")   # set by task_wrap: our `ctl stop --after-trip` request
        self.finish_requested = False  # ctl stop --after-trip asked this run to end at home (check_gate)
        self._finish_checked = 0.0   # monotonic: the last look at that request
        self.recall_book = None      # our book whose home rune lands at home: the way home and the red escape
        self.home_rune = None        # (x, y, facet) that home rune lands on (prepare_recall)
        self.home_rune_name = None   # its name when it isn't the book's default (escape.escape rune=), else None
        self.guild_shelf = False     # this trip: the guild house's shelf after the recall in (resupply_home, go_out)
        self.home = None             # this character's home (harness/home.py: landing, rune, chest), run()
        self.home_name = None        # the character's name it is keyed by
        self.books = []              # our own runebooks / rune tomes as read at the start (escape.read_book)
        self.out_landing = None      # the landing trips recall to (lumber_opt.landing_for), chosen once a run
        self.pre_stats = {}          # this trip's steps at home before it (resupply, mount), for its trip row
        self.hatchets_out = False    # the last top-up at home left us short: the shelf and chest had no more (hatchets_ready)
        self.mount_warned = False    # the missing-mount juncture went out this run
        self.out_mark = 0            # link.events index just before the last recall out (go_out)
        self.pre_trip = None         # (time, mover steps, blocked) when resupply_home began this trip
        self.aspect_hue = aspects.HARVEST_HUE   # worn armor in this hue counts as Harvest-aspected (aspect_ensure)
        self.aspect_warned = set()   # aspect problems already posted as a juncture this run
        self._attack_scan = 0        # link.events index scanned for "... is attacking you!"
        self._cast_scan = 0          # ... for harmful spell words (harmful_casts)
        self._later = []             # store writes check_threats defers until after its escape (later)
        self._checking = 0           # check_threats nesting (an escape's walk checks again): flush at 0
        self.waypost_seen = False    # this trip: a faction waypost marker noted (note_waypost)
        self.faction_first = {}      # this trip: faction-tagged serial -> its tile when first seen (faction_threat)
        self.faction_watched = set() # this trip: faction-tagged players logged as watched, not fled from
        self.zone_drops = []         # this harvest: when trees were dropped for a creature's zone since the last logs
        self.last_gain_t = time.monotonic()   # this harvest: when the last logs came (zone_stalled)
        self.far_passed = 0          # far trees by a creature next_stand last passed over (its log line)
        self.death_recorded = False  # this run's death has its juncture and job event (record_death)
        self.player_foes = set()     # serials player_escape runs from (gain_distance players=True)
        self._flee_mark = 0          # len(link.events) when the run to the guards started
        self._guard_run = False      # running to the guards (guard_leg): their 500112 ends the run (InGuards)
        self.guard_banks = guards.bank_markers(args.guard_markers)   # [((x, y), facet)] (guard_goals)
        self.spot_routes = {}        # spot id -> guards.Route from the spot to the guards (guard_route_ready)
        self.guard_summary = None    # this escape's guard route as its job events record it (guard_route)
        self.drill = False           # a --flee-drill's run to the guards (flee_drill): in_guards records it, no alarm
        self.red_flight = None       # (danger, danger_tiles, avoid) set aside while running from a player (red_flight_start)
        self.facet = know["facet"]   # the spot's facet: tree records and candidates
        self.setup_tool(args)
        self.trip_t0 = None
        self.timing = {}             # this trip's walk_out_s / chop_s / tree_walk_s / lockout_s / stationary_s
        self.travel = []             # this trip's travel legs (travel_leg): the episode row's `travel`
        self.players_seen = {}       # serial -> name of every player in view this trip (crowding, threats)
        self.reagents0 = {}          # reagent counts in the pack at the trip start (supplies used)
        self.trk = tracking.Keeper(tracking.MURDERERS, args.track_retry_s)   # our own hunt, as the server reports it
        self._trk_scan = 0           # link.events index folded into self.trk
        self.afield = False          # at the spot (after go_out, until home): a tracking hit sends us home
        self.sighted = {}            # serial -> in react range when its tracking sighting was last logged
        self.counted = set()         # hostile serials whose sighting counts as the spot's hazard (lumber_opt)
        self.escaped = set()         # serials a tracking hit already recalled us away from
        self._looking = False        # in look(): a pause inside the threat checks sleeps plainly
        self._aid_scan = 0           # link.events index SelfCare.observe has read (potion refusals)
        self._looked_t = -1e9        # monotonic time of the last threat check (check_threats)
        self._tool_sent = None       # (events mark, monotonic time) of a hatchet dclick whose cursor may still come
        self._cancelled = None       # cursor id of the last target cursor cancelled by drop_cursor
        self._sight = {}             # mobile key -> wall time it came into view (note_sightings: react_s)
        self.pops = pouch.PopWatch()   # our trapped pouches going off: ours, or a thief's (check_pouches)
        self.aid = healing.SelfCare()  # potions / a trapped pouch at any moment (flee_aid, self_care)
        self._acting = False         # a chop attempt or a self-care cast in flight: no potion in between
        self.no_reagents = set()     # spell ids the server refused for reagents this run (care_cast)
        self.ward_next: dict[int, float] = {}   # ward spell id -> monotonic time it may be tried again (ward_cast)
        self._ward_why = None        # why the wards that are down couldn't be cast, last logged (ward_ensure)
        self._pop_scan = 0           # link.events index folded into self.pops
        self._pop_since = time.time()  # pops before this run started are another run's (its own set-off)
        self._stash_due = None       # monotonic: when the last chop's stash may lift (attempt, stash_now)
        self._own_pop_until = 0.0    # monotonic: our own pouch's hit is being acknowledged until then
        self.pouches_used = 0        # this trip: trapped pouches that went off (ours and a thief's)
        self.harvesting = False      # chopping at a stand (work_stand): the keep-away is on
        self.suspects = {}           # serial -> name: players we stepped away from this trip (keep_away)
        self.escaped_from = {}       # serial -> escapes from that creature this trip (ESCAPES_PER_MONSTER)

    def setup_tool(self, args):
        """The run's harvesting tool choice (__init__): the hatchet table and --hatchet."""
        self.hatchets = lumber_opt.load_hatchets()
        self.want_hatchet = lumber_opt.parse_hatchet_spec(args.hatchet)   # --hatchet material[+quality]

    @staticmethod
    def new_creature_tally() -> dict:
        """The trip row's `creature`: escapes (walk-aways, runs from damage included), hits
        lost to creatures, whether a creature sent us home by recall and why it ended the
        trip (null when none did); runs (walk-aways after damage), hits (damage episodes),
        avoided_trees (trees left alone near a known-aggressive creature), recall_fails
        (recalls away from a creature that failed; run_and_recall ran on after each), legs
        (escape legs run in all) and shaken (creatures that gave up the chase: `leash` events)."""
        return {"escapes": 0, "hits_lost": 0, "recalled": False, "why": None,
                "runs": 0, "hits": 0, "avoided_trees": 0, "recall_fails": 0, "legs": 0, "shaken": 0}

    def doing(self, kind: str, text: str, target=None):
        """Tell the visualizer what the agent is trying to do (proxy-side only)."""
        self._intent = (kind, text, target)
        self.link.intent(text, kind, target, loop=self.JOB, trip=self.trip_n, trips=self.args.trips,
                         spot=self.k["spot"]["id"], woods=self.trip_woods())

    def trip_woods(self) -> dict:
        """This trip's logs by wood: frozen when converting starts (stats["woods"]), else the logs in the pack now."""
        return self.stats.get("woods") or self.ledger.summary(kind="log")

    # ------------------------------------------------------------ the agent gate's waits
    def gate_waited(self, waited: float):
        """The agent gate (the user's pause, a break) held an action for `waited` s. The run carries on (user
        2026-12-26: "They can carry on and wait until I unpause"), and the wait isn't the job's time: clock() stands
        still for it (field time, the timeout, the trip row's phases, which the planners learn from). Live
        2026-12-26 13:46:44 (mining-20261226-134322-b23b): a pause of over 27 min 3 min into the digging counted as
        field time."""
        self.gate_held_s += waited
        self.stats["gate_wait_s"] = round(self.stats.get("gate_wait_s", 0.0) + waited, 1)
        self.forget_baselines()

    def forget_baselines(self):
        """What changed on us while the gate was closed was the user's play: the pack, the pouches and the hits are
        compared from the next state read on. Live 2026-12-26 14:48:14 (mining-20261226-134322-b23b): the reagents
        the user spent during a pause were posted as suspected theft; a pack he emptied would have read as our death
        (ledger's mass vanish), a pouch he popped as a thief's."""
        self.ledger.forget()
        self.pops.live, self._pop_since = None, time.time()
        self.watch.acknowledge()
        self.watch.hits = []
        self.start_hits = None

    def clock(self) -> float:
        """Monotonic seconds less the agent gate's waits: the job's own time."""
        return time.monotonic() - self.gate_held_s

    def held_s(self) -> float:
        """This leg's seconds in speech holds and gate waits (chopped leaves them out)."""
        return self.stats.get("speech_wait_s", 0.0) + self.stats.get("gate_wait_s", 0.0)

    def moved_in_pause(self, held: float, at) -> bool:
        """The gate held an action since gate_held_s was `held`, and we're no longer on tile `at`: the user moved us."""
        return self.gate_held_s != held and tuple(self.link.pos(self.link.state())[:2]) != tuple(at)

    def away(self, stands: list) -> str | None:
        """Why we're no longer at the spot: farther than AWAY_TILES from every stand or tree (a teleport, the user's
        own travel during a pause); else None."""
        here = self.link.pos(self.link.state())
        near = min((cheb(here, (s["x"], s["y"])) for s in stands), default=None)
        if near is None or near <= AWAY_TILES:
            return None
        return f"at {tuple(here[:2])}, {near} tiles from the spot's nearest stand (teleported away)"

    # ------------------------------------------------------------ guards
    def check_guards(self, st: dict):
        relaxed = self.mode in ("salvage", "gap")
        if self.mode in ("gap", "escape"):
            self.flee_aid(st)        # before the stalled check: a paralysis is popped before rejected steps end the run
        elif self.mode == "work" and self.care_ok(st) and self.flee_aid(st) \
                and (hold := self.aid.ready_at() - time.monotonic()) > 0:
            time.sleep(hold)         # whatever we send next (a hatchet, a book, a lift) clears the action delay
        if not relaxed and self.clock() > self.deadline:
            raise Abort(f"overall timeout ({self.args.timeout}s)")
        mv = st["movement"]
        if mv["stalled"]:
            raise Abort(f"movement stalled ({mv['rejects_in_row']} walks rejected in a row)")
        self.check_gate(st)
        # The ledger first: a thief's grab and his notoriety change arrive together (live
        # 2026-10-03: 10 mandrake root gone 75 ms after "Caputo Wood" turned grey next to us),
        # and the threat check raises into the escape, so a loss read after it is never booked.
        self.check_ledger(st)
        self.check_pouches(st)       # before the threat check: our own pouch's hit is no attack
        self.check_threats(st)
        self.pending_staff += self.staff_in_view(st)
        self.check_staff(st)
        hits = st["world"]["self"].get("hits")
        if hits is not None:
            if self.start_hits is None:
                self.start_hits = hits
            elif hits < self.start_hits and not relaxed:
                raise Abort(f"hit points dropped ({self.start_hits} -> {hits}); stopping")

    def _where(self, st):
        pos = st["movement"]["pos"] or [None, None]
        return {"facet": st["world"]["self"].get("map"), "x": pos[0], "y": pos[1]}

    def check_gate(self, st):
        """The agent gate's break_due (harness/agent_gate.py, docs/OVERSEER.md):
        stop harvesting and finish this trip at home, so the overseer can
        start the break there (`ctl break`). The same for `ctl stop --after-trip`
        (task_wrap.finish_requested for our UO_TASK_ID, read every FINISH_CHECK_S)."""
        gate = st.get("gate") or {}
        if gate.get("break_due_at") is not None and not self.break_due:
            self.break_due = True
            left = gate.get("break_starts_in_s")
            log("break due" + (f" (it starts in {left:.0f} s)" if left is not None else "")
                + ": ending the trip at home")
        left = gate.get("daily_remaining_s")
        if left is not None and left <= CAP_MARGIN_S and not self.cap_near:
            self.cap_near = True
            log(f"daily cap near ({left / 60:.0f} min of agent time left): ending the trip at home")
        if self.task_id and not self.finish_requested and time.monotonic() - self._finish_checked >= FINISH_CHECK_S:
            self._finish_checked = time.monotonic()
            if task_wrap.finish_requested(self.memory, self.task_id):
                self.finish_requested = True
                log("stop requested (ctl stop --after-trip): ending the trip at home")

    @property
    def ending(self) -> str | None:
        """Why this trip winds down early and the run ends at home after it: "break due" (the
        agent gate), "stop requested" (ctl stop --after-trip), "daily cap near" (the gate's daily budget down to
        CAP_MARGIN_S) or "possible staff open" (staff_wait); None to carry on. Either way: stop harvesting, home,
        convert, store, exit 0 (docs/LUMBER_LOOP.md §13)."""
        return ("break due" if self.break_due else "stop requested" if self.finish_requested
                else "daily cap near" if self.cap_near else "possible staff open" if self.staff_wait else None)

    # ------------------------------------------------------------ watchful waits
    def look(self, st=None):
        """The threat side of a state read (the main tick's ledger + check_threats,
        tracking included) for the waits in between: a threat raises from here as it
        would from check_guards. Inside the threat checks (a pause during their own
        walk) it does nothing."""
        if self._looking:
            return
        self._looking = True
        try:
            st = st or self.link.state()
            self.check_ledger(st)
            self.check_pouches(st)
            self.check_threats(st, escape=not self.holding)
        finally:
            self._looking = False

    def pause(self, seconds: float, kind: str):
        """Human.sleep: spend a human pause (`kind`) reading the state and checking for
        threats every LOOK_EVERY_S and once more at its end, right before the action
        it delays (live 2026-10-03: Bastet came into view during the chop's aim pause;
        a plain sleep there sent the recall 2.5 s after sight). A threat ends the pause
        at once by raising. A drag (BLIND_PAUSES) sleeps plainly."""
        if kind in BLIND_PAUSES or self._looking:
            time.sleep(seconds)
            return
        t0 = time.monotonic()
        end = t0 + seconds
        while True:
            now = time.monotonic()
            if now >= end or now - self._looked_t >= LOOK_EVERY_S:
                try:
                    self.look()
                except (Abort, Escape):
                    log(f"the {kind} pause cut short {now - t0:.2f} s into its {seconds:.2f} s")
                    raise
            now = time.monotonic()
            if now >= end:
                return
            time.sleep(min(LOOK_EVERY_S, end - now))

    def wait_for(self, pred, timeout: float):
        """link.wait for a server result with the threat checks on every read (look)."""
        return self.link.wait(lambda s: self.look(s) or pred(s), timeout)

    def drop_cursor(self) -> bool:
        """Before an escape: cancel a target cursor that is up (the chop's, the log
        target's, any other) with the client's Esc (0x6C cancel, as loop_hunt does;
        the proxy clears the client's copy), so the escape's double-click never goes
        out under our own cursor and no target is answered after the threat. A hatchet
        double-click whose cursor hasn't come yet gets up to TOOL_CURSOR_WAIT_S for it.
        True when a cursor was cancelled."""
        if self._tool_sent is not None:
            mark, sent = self._tool_sent
            self._tool_sent = None
            left = sent + TOOL_CURSOR_WAIT_S - time.monotonic()
            if left > 0 and self.cursor(mark) is None and self.real_captcha(mark) is None:
                self.link.wait(lambda s: self.cursor(mark) is not None, left, poll=0.03)
        cur = ((self.link.last or {}).get("world") or {}).get("target") or {}
        if not cur.get("active") or cur.get("cursor_id") is None or cur["cursor_id"] == self._cancelled:
            return False
        self.link.act(actions.target_cancel(cur["cursor_id"], cur.get("target_type") or 0,
                                            cur.get("cursor_type") or 0))
        self._cancelled = cur["cursor_id"]
        log(f"target cursor 0x{cur['cursor_id']:08X} cancelled (Esc) for the escape")
        return True

    def note_sightings(self, st):
        """Keep {mobile key: wall time first in view} for the mobiles in view: on the first
        read that shows one, its `seen_t` (the proxy's time of the latest packet about it,
        so at most one read interval late), else now; dropped when it leaves the view."""
        now, prev = time.time(), self._sight
        self._sight = {k: prev.get(k) or min(now, m.get("seen_t") or now)
                       for k, m in (st["world"].get("mobiles") or {}).items()}

    def sight_t(self, worst, swung: dict) -> float | None:
        """Wall time the threat was first seen: the worst threat or a swinger coming
        into view (note_sightings), or the first swing at us; None when none of them is
        known (a tracking hit beyond the view)."""
        serials = ([worst.serial] if worst is not None else []) + list(swung)
        ts = [self._sight[k] for k in (f"0x{s:08X}" for s in serials) if k in self._sight]
        ts += list(swung.values())
        return min(ts) if ts else None

    # ------------------------------------------------------------ threats
    def swung_at_us(self, st) -> dict:
        """{attacker serial: time} of 0x2F swings at us, and of spells on us whose
        effect names the caster (threats.spell_on_us), since the last escape, within
        the threat window (an escape clears the ones that caused it). Every spell on
        us, caster named or not, also goes to `spelled` until creature_hit deals with it."""
        me, ev, ts = self.self_serial(st), self.link.events, self.link.event_t
        for i in range(self._swing_scan, len(ev)):
            if ev[i].get("ev") == "swing" and ev[i].get("defender") == me:
                self.swingers[ev[i]["attacker"]] = ts[i]
                continue
            landed, caster = threats.spell_on_us(ev[i], me)
            if landed:
                self.spelled.append((ts[i], caster))
                if caster is not None:
                    self.swingers[caster] = ts[i]
                    e = ev[i]
                    if e.get("x") is not None and e.get("tx") is not None:   # a moving effect: where both stood
                        self.shots.setdefault(caster, []).append(
                            (ts[i], cheb((e["x"], e["y"]), (e["tx"], e["ty"])), (e["tx"], e["ty"])))
        self._swing_scan = len(ev)
        lo = time.time() - self.watch.params.damage_window_s
        self.spelled = [s for s in self.spelled if s[0] >= lo]
        return {s: t for s, t in self.swingers.items() if t >= lo}

    def check_threats(self, st, escape: bool = True):
        """_check_threats, then the store writes it deferred (later): a sighting's job event cost
        0.26 s before the escape (SQLite commit beside the proxy's own writer; measured 2026-10-06 in
        red_aim: 0x20 -> cursor cancel 0.28 s, 0.02 s without the write), so the escape goes first.
        The escape's own walk checks again (nested): only the outermost check writes, once it's over."""
        self._checking += 1
        try:
            self._check_threats(st, escape)
        finally:
            self._checking -= 1
            if self._checking == 0:
                self.flush_later()

    def later(self, fn):
        """A store write that waits until this threat check (and any escape it starts) is over."""
        self._later.append(fn)

    def flush_later(self):
        due, self._later = self._later, []
        for fn in due:
            fn()

    def flee_aid(self, st, standing: bool = False, frozen_hint: bool = False) -> bool:
        """One potion or pouch (healing.SelfCare, docs/LUMBER_LOOP.md §13 "Healing on the run" and "Self
        care") when one is due: a live trapped pouch when paralyzed, a cure potion when poisoned, a heal
        potion when hurt and off cooldown, a refresh or strength potion. Potions are declared to the ledger
        (spent, not stolen) and the pouch to PopWatch (own_pop) before the double-click; a `flee_aid` job
        event is deferred (later). `standing`: before or between recall casts. True when something was used."""
        me = st["world"]["self"]
        now = time.monotonic()
        ev = self.link.events
        self.aid.observe(ev[self._aid_scan:], now)        # a refusal's own wait (live 2026-10-11: "wait 1 second")
        self._aid_scan = len(ev)
        aid = self.aid.choose(st["world"], self.self_serial(st), now, frozen_hint)
        if aid is None:
            return False
        if aid.kind == "pouch":
            self.own_pop(aid.serial)
        else:
            self.ledger.expect(("spent", aid.graphic, 1))
        self.link.act(actions.dclick(aid.serial))
        self.aid.used(aid, now)
        frozen = bool((me.get("stats") or {}).get("flags", 0) & healing.FLAG_FROZEN)
        what = "self care" if self.mode == "work" and not standing else "flight aid"
        log(f"{what}: {aid.kind} ({aid.why}; hits {me.get('hits')}/{me.get('hits_max')}, "
            f"stam {me.get('stam')}/{me.get('stam_max')}{', standing' if standing else ''})")
        data = {"kind": aid.kind, "why": aid.why, "item": f"0x{aid.serial:08X}",
                "hits": me.get("hits"), "hits_max": me.get("hits_max"), "stam": me.get("stam"),
                "stam_max": me.get("stam_max"), "poisoned": me.get("poisoned"), "frozen": frozen or frozen_hint,
                "standing": standing, "mode": self.mode, "trip": self.trip_n, "spot": self.k["spot"]["id"]}
        self.later(lambda data=data, where=self._where(st): self.memory.job_event(self.JOB, "flee_aid", data, **where))
        return True

    def care_ok(self, st) -> bool:
        """A potion may go now outside a getaway: no speech hold (we send nothing then), no chop attempt
        or self-care cast in flight, no hatchet use awaiting its cursor, no target cursor up."""
        return not (self.holding or self._acting or self._tool_sent is not None
                    or (st["world"].get("target") or {}).get("active"))

    def self_care(self, st):
        """Between chops (attempt, before the hatchet's use; the user's Razor 'PK Getaway' script without
        its moongates, 2026-10-07): a potion when one is due (flee_aid: cure, heal off cooldown, refresh,
        strength, from anywhere in the pack); else the spell healing.care_spell picks (Cure while poisoned,
        Heal or Greater Heal from 15 missing), keeping Recall's mana for the way home. A getaway casts only
        right before its recall casts (escape_heal). The hatchet's double-click waits out the action delay."""
        if not self.care_ok(st):
            return
        if self.flee_aid(st):
            if (hold := self.aid.ready_at() - time.monotonic()) > 0:
                time.sleep(hold)
            return
        c = healing.care_spell(st["world"], self.self_serial(st), combat.spell_mana(escape_mod.RECALL),
                               self.no_reagents)
        if c.kind == "spell":
            self.care_cast(st, c)
        else:
            self.ward_ensure("between chops", st, once=True)

    def care_cast(self, st, c, standing: bool = False) -> bool:
        """Cast `c.spell` (Cure, Heal or Greater Heal) on ourselves: 0xFF sub 4, then the cursor answered
        with us (combat.target_self), as the script's `cast` + `hotkey 'Target Self'`. Its reagents are
        declared to the ledger first (spent, not stolen; none with a spellstone). A cast that brings no
        cursor (fizzle, the server's refusal) is let go; 'more reagents needed' stops that spell for the
        run. The cast puts the hatchet in the pack: use_hatchet's double-click equips it again.
        `standing`: in a getaway, before its recall cast (escape_heal): plain waits (no threat checks: we are
        inside the escape's), ESCAPE_HEAL_CURSOR_WAIT_S / ESCAPE_HEAL_RESULT_WAIT_S, and the `flee_aid` event
        also for a cast that didn't land (`failure`: escape.FAIL_CLILOCS' name, e.g. 'disturbed')."""
        sid, me0 = c.spell, dict(st["world"]["self"])      # before the cast: what it is judged by
        name = combat.MAGERY_SPELLS[sid - 1]
        what = "flight aid" if standing else "self care"
        wait = self.link.wait if standing else self.wait_for
        self._acting = True

        def record(failure=None):
            now = (self.link.last or st)["world"]["self"]
            data = {"kind": "spell", "spell": name, "why": c.why, "hits": me0.get("hits"),
                    "hits_after": now.get("hits"), "hits_max": now.get("hits_max"), "mana": me0.get("mana"),
                    "poisoned": me0.get("poisoned"), "standing": standing, "mode": self.mode, "trip": self.trip_n,
                    "spot": self.k["spot"]["id"]}
            if standing:
                data["failure"] = failure
            self.later(lambda data=data, where=self._where(st):
                       self.memory.job_event(self.JOB, "flee_aid", data, **where))
        try:
            mark = len(self.link.events)
            self.link.act(actions.cast_spell(sid))
            wait(lambda s: self.cursor(mark) is not None
                 or any(e.get("ev") == "cliloc" for e in self.link.events[mark:]),
                 ESCAPE_HEAL_CURSOR_WAIT_S if standing else CARE_CURSOR_WAIT_S)
            cur = self.cursor(mark)
            if cur is None:
                if combat.no_reagents_answer(self.link.events[mark:]):
                    self.no_reagents.add(sid)
                heard = [e.get("cliloc") for e in self.link.events[mark:] if e.get("ev") == "cliloc"]
                log(f"{what}: {name} brought no target cursor (clilocs {heard})")
                if standing:
                    record(next((escape_mod.FAIL_CLILOCS[h] for h in heard if h in escape_mod.FAIL_CLILOCS),
                                "no cursor"))
                return False
            st = self.link.last or self.link.state()
            if not combat.reagents(st["world"], self.self_serial(st))[1]:
                self.ledger.expect(*[("spent", g, 1) for g in combat.SPELL_REAGENTS[sid]])
            self.link.act(combat.target_self(cur, self.self_serial(st), self.link.pos(st),
                                             st["world"]["self"].get("body")))
            hits0 = me0.get("hits") or 0
            wait(lambda s: (s["world"]["self"].get("hits") or 0) > hits0
                 or (sid == healing.CURE and not s["world"]["self"].get("poisoned"))
                 or combat.no_reagents_answer(self.link.events[mark:]),
                 ESCAPE_HEAL_RESULT_WAIT_S if standing else CARE_RESULT_WAIT_S)
            if combat.no_reagents_answer(self.link.events[mark:]):
                self.no_reagents.add(sid)
                log(f"{what}: the server wants more reagents for {name}; not casting it again this run")
                if standing:
                    record("reagents")
                return False
            now = self.link.last["world"]["self"]
            log(f"{what}: {name} ({c.why}; hits {me0.get('hits')} -> {now.get('hits')}/{now.get('hits_max')}, "
                f"mana {me0.get('mana')} -> {now.get('mana')}{', standing' if standing else ''})")
            record()
            return True
        finally:
            self._acting = False

    def escape_heal(self, st, a):
        """Right before a getaway's recall cast (user 2026-10-11, after Dan's hits went 63 -> 41 -> 24 -> 4 with
        100 mana unused while 12 recall casts were disturbed): below healing.ESCAPE_HEAL_BELOW of max hits with
        no heal potion to drink now (SelfCare.heal_ready: none, or its clock running; one that can go is
        recall_out's flee_aid), a heal spell first (healing.escape_spell): Heal, the 0.5 s cast, when pressed (a
        player we run from within PLAYER_RUN_RANGE, or a hits drop within ESCAPE_HEAL_QUIET_S), else Greater
        Heal; Recall's mana and reagents kept. One cast, standing (care_cast); disturbed or refused, the recall
        goes all the same (escape.escape waits out a 502644). True when it healed."""
        world, me = st["world"], self.self_serial(st)
        now = time.monotonic()
        self.aid.observe(self.link.events[self._aid_scan:], now)
        self._aid_scan = len(self.link.events)
        if self.aid.heal_ready(world, me, now):
            return False
        drop = healing.last_drop_t(self.watch.hits)
        near = [t for t in a.threats if t.serial in self.player_foes and 0 <= t.distance <= PLAYER_RUN_RANGE]
        pressed = bool(near) or (drop is not None and time.time() - drop <= healing.ESCAPE_HEAL_QUIET_S)
        c = healing.escape_spell(world, me, pressed=pressed, reserve=combat.spell_mana(escape_mod.RECALL),
                                 blocked=self.no_reagents)
        if c.kind != "spell":
            if c.missing and "not below" not in c.why:
                log(f"flight aid: no heal spell ({c.why})")
            return False
        mode, self.mode = self.mode, "gap"
        try:
            return self.care_cast(st, c, standing=True)
        finally:
            self.mode = mode

    def dispel_field(self, serial: int, item: dict) -> bool:
        """The Mover's `dispel` (agent_link.Mover): a spell field (Wall of Stone, an energy / poison / fire field)
        cuts the route with no way round (user 2026-10-11: "PKs will also cast walls as Jimi Hendrix did (In
        Sanct Ylem) which we can dispel with the spell Dispel Field"). Cast Dispel Field (DISPEL_FIELD, 5th
        circle, 14 mana, "An Grav") and answer its cursor with the field item (its tile and graphic), keeping
        Recall's mana and reagents (healing.recall_safe_lack: a second black pearl); its reagents are declared to
        the ledger. A `dispel` job event. True when the target went out (the Mover then looks for the field to go).
        Paced by hand, not a script's tick (user 2026-10-11: "that isn't something Razor could script"): a 'read'
        reaction (seeing the wall block the way) before the cast, an 'aim' pause (finding the wall's tile with the
        cursor) before the target; a field gone meanwhile gets its cursor cancelled, no target."""
        st = self.link.last or self.link.state()
        world, me = st["world"], self.self_serial(st)
        mana = (world.get("self") or {}).get("mana") or 0
        reserve = combat.spell_mana(escape_mod.RECALL)
        counts, stone = combat.reagents(world, me)
        lack = healing.recall_safe_lack(counts, stone, DISPEL_FIELD)
        at = (item.get("x"), item.get("y"))
        why = ("the server wants more reagents" if DISPEL_FIELD in self.no_reagents
               else f"mana {mana}, Recall keeps {reserve}" if mana - reserve < combat.spell_mana(DISPEL_FIELD)
               else f"too few {', '.join(lack)}" if lack else None)
        data = {"serial": f"0x{serial:08X}", "graphic": item.get("graphic"), "at": list(at), "mana": mana,
                "mode": self.mode, "trip": self.trip_n, "spot": self.k["spot"]["id"]}

        def record(ok, failure):
            self.later(lambda: self.memory.job_event(self.JOB, "dispel", {**data, "ok": ok, "failure": failure},
                                                     **self._where(st)))
            if not self._checking:
                self.flush_later()
        if why is not None:
            log(f"dispel field at {at}: not cast ({why})")
            record(False, why)
            return False
        self._acting = True
        try:
            self.human.wait("read")                  # noticing the wall in the way and deciding to dispel it
            mark = len(self.link.events)
            self.link.act(actions.cast_spell(DISPEL_FIELD))
            self.link.wait(lambda s: self.cursor(mark) is not None
                           or any(e.get("ev") == "cliloc" for e in self.link.events[mark:]), DISPEL_CURSOR_WAIT_S)
            cur = self.cursor(mark)
            if cur is None:
                heard = [e.get("cliloc") for e in self.link.events[mark:] if e.get("ev") == "cliloc"]
                if combat.no_reagents_answer(self.link.events[mark:]):
                    self.no_reagents.add(DISPEL_FIELD)
                failure = next((escape_mod.FAIL_CLILOCS[h] for h in heard if h in escape_mod.FAIL_CLILOCS), "no cursor")
                log(f"dispel field at {at}: no target cursor ({failure}; clilocs {heard})")
                record(False, failure)
                return False
            self.human.wait("aim")                   # the cursor onto the wall's tile, by hand
            if f"0x{serial:08X}" not in (self.link.state()["world"].get("items") or {}):
                self.drop_cursor()
                log(f"dispel field at {at}: the field went before the target; cursor cancelled")
                record(False, "field gone before the target")
                return True
            if not stone:
                self.ledger.expect(*[("spent", g, 1) for g in combat.SPELL_REAGENTS[DISPEL_FIELD]])
            self.link.act(actions.target_object(cur["cursor_id"], serial, at[0], at[1], item.get("z") or 0,
                                                item.get("graphic") or 0, cur.get("cursor_type") or 0))
            log(f"dispel field: An Grav at the field 0x{serial:08X} at {at} (mana {mana})")
            record(True, None)
            return True
        finally:
            self._acting = False

    def ward_ensure(self, where: str, st=None, once: bool = False):
        """Keep the wards up (healing.WARDS; user 2026-10-09: Magic Reflection, which bounces a player's opening
        spell, and Reactive Armor): a ward that's down is cast (ward_cast) when Recall's mana and reagents stay
        (healing.ward_due). Heading out (at home, before go_out): every ward that's down; between chops
        (self_care, when no heal is due; `once`): one per chop. Why a ward can't go is logged when it changes."""
        st = st or self.link.state()
        cast = False
        while True:
            now = time.monotonic()
            blocked = {sid for sid, t in self.ward_next.items() if t > now} | self.no_reagents
            c = healing.ward_due(st["world"], self.self_serial(st), time.time(),
                                 combat.spell_mana(escape_mod.RECALL), blocked)
            if c.kind != "spell":
                if c.why != self._ward_why and c.why != "wards up":
                    log(f"wards ({where}): not cast: {c.why}")
                self._ward_why = c.why
                return
            self._ward_why = None
            if cast:                     # the server's cast recovery after the last one (live 2026-10-10 15:34:35:
                self.pause(WARD_RECOVER_S, "ward")                    # 502644 when the second came at once)
                st = self.link.state()
            self.ward_cast(st, c, where)
            cast = True
            if once:
                return
            st = self.link.state()

    def ward_cast(self, st, c, where: str) -> bool:
        """Cast the ward `c.spell` (0xFF sub 4, no target cursor) and wait for its buff. Its reagents are
        declared to the ledger first (spent, not stolen; none with a spellstone). No buff: 'more reagents'
        or 'You do not have that spell!' stop it for the run, 'already in effect' (our state lost the buff)
        waits WARD_IN_EFFECT_RETRY_S, the server's cooldown ("You must wait another N seconds before you may
        cast that again.") N s and a second, "You have not yet recovered from casting a spell." (502644)
        WARD_RECOVER_S, anything else (a fizzle, a disturbed cast) WARD_RETRY_S. The cast
        puts the hatchet in the pack: use_hatchet's double-click equips it again. Each cast is a `ward` job event."""
        sid, me = c.spell, self.self_serial(st)
        name, mana0 = combat.MAGERY_SPELLS[sid - 1], st["world"]["self"].get("mana")

        def answer(events) -> str | None:
            for e in events:
                t = e.get("text") or ""
                if combat.no_reagents_answer([e]):
                    return "no reagents"
                if e.get("ev") == "cliloc" and e.get("cliloc") in WARD_NO_SPELL_CLILOCS:
                    return "not in the spellbook"
                if (e.get("ev") == "cliloc" and e.get("cliloc") in WARD_IN_EFFECT_CLILOCS) or WARD_IN_EFFECT_TEXT in t:
                    return "already in effect"
                if e.get("ev") == "cliloc" and e.get("cliloc") == 502632:          # "The spell fizzles."
                    return "fizzled"
                if e.get("ev") == "cliloc" and e.get("cliloc") == WARD_NOT_RECOVERED_CLILOC:
                    return "not recovered"
                if m := WARD_COOLDOWN_RE.search(t):
                    return f"cooldown {m.group(1)} s"
            return None

        self._acting = True
        try:
            if not combat.reagents(st["world"], me)[1]:
                self.ledger.expect(*[("spent", g, 1) for g in combat.SPELL_REAGENTS[sid]])
            mark = len(self.link.events)
            self.link.act(actions.cast_spell(sid))
            self.wait_for(lambda s: healing.ward_up(s["world"], me, sid, time.time())
                          or answer(self.link.events[mark:]) is not None, WARD_WAIT_S)
            st = self.link.last or self.link.state()
            up = healing.ward_up(st["world"], me, sid, time.time())
            why = None if up else (answer(self.link.events[mark:]) or "no buff")
            if why in ("no reagents", "not in the spellbook"):
                self.ward_next[sid] = math.inf
            elif why is not None and (m := re.fullmatch(r"cooldown (\d+) s", why)):
                self.ward_next[sid] = time.monotonic() + int(m.group(1)) + 1
            elif why == "not recovered":
                self.ward_next[sid] = time.monotonic() + WARD_RECOVER_S
            elif why is not None:
                self.ward_next[sid] = time.monotonic() + (WARD_IN_EFFECT_RETRY_S if why == "already in effect"
                                                          else WARD_RETRY_S)
            mana = st["world"]["self"].get("mana")
            log(f"ward ({where}): {name} {'up' if up else f'not up ({why})'}; mana {mana0} -> {mana}")
            data = {"spell": name, "where": where, "ok": up, "why": why, "mana": mana0, "mana_after": mana,
                    "mode": self.mode, "trip": self.trip_n, "spot": self.k["spot"]["id"]}
            self.later(lambda data=data, at=self._where(st): self.memory.job_event(self.JOB, "ward", data, **at))
            return up
        finally:
            self._acting = False

    def _check_threats(self, st, escape: bool = True):
        """threats.py over every state read. Hostile players are logged once each
        (pk_seen). A flee-level threat posts an urgent `threat` juncture whose
        data.action says what follows:
          - a red in view, a flee-level player, a non-creature swinging at us, or a
            player named in "... is attacking you!": 'recall' when a recall book is
            ready (recall_out: escape to its home rune, then stop), else 'abort'
            at once (Unsafe)
          - chopping at a stand, a player of any notoriety within STEAL_GUARD tiles
            (threats `thief`): thief_near (KeepAway: step out of reach; one we already
            stepped away from, closing in again: recall, thief_out)
          - damage taken (a hits drop; Outlands names no attacker) or a spell landing
            on us (threats.spell_on_us: its effect on us or the server's line, e.g.
            "Magic reflect removed.", no hits lost): creature_hit runs from one
            creature at healthy hits ('escape' with data.hit), else 'recall' home or
            'abort' (monster_stop)
          - only creatures (in flee range, or swinging at us): 'escape' (Escape:
            walk away and carry on, LumberLoop.escape), at most ESCAPES_PER_TRIP
            times a trip and never during a speech hold (escape=False); else 'abort'.
        While escaping, creatures are what we're walking away from (players still stop
        the run, damage only when creature_hit says so); while converting before a stop, only
        players and death count. A player threat sends us running toward the nearest guarded place
        reachable on foot with recall casts in between (player_escape), or, with no recall book, to
        the guards only (flee_to_guards); while running (mode 'gap') only death, the hits on the way
        (flight_hit) and the guards' 500112 count. Tracking hits are read here too
        (check_tracking): a near murderer hit is a red out of view."""
        self._looked_t = time.monotonic()
        self.hit_by = []
        self.track_observe(st)
        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        self.last_threats = a
        self.note_sightings(st)
        self.cut_off_now = {t.serial for t in a.threats if self.may_come(t) and self.cut_off(st, t)}
        self.aggro_zones(st)
        if a.dead:
            self.died(st, "ghost body")
        if self.mode == "gap":                 # running before a recall (gain_distance) or to the guards (guard_leg)
            self.flight_hit(st, a, "gap")       # still booked on the trip row (live 2026-10-06: -72, row said 0)
            if self._guard_run and self.guards_entered(self._flee_mark):
                raise InGuards()
            return
        field = self.field_players(st, a)      # faction tags and precasts: hostile out at a pvp spot
        for t in a.threats:
            if t.hostile and t.player and t.serial not in self.seen_hostiles:
                self.seen_hostiles.add(t.serial)
                data = {**t.to_dict(), "source": "view", "counted": t.serial not in self.counted}
                self.counted.add(t.serial)
                self.later(lambda data=data, where=self._where(st):
                           self.memory.job_event(self.JOB, "pk_seen", data, **where))
            if t.player and t.distance >= 0:
                self.players_seen[t.serial] = t.name
        by_serial = {t.serial: t for t in a.threats}
        swung = self.swung_at_us(st)
        players = [t for t in a.flee if t.kind != "monster"]
        # A red in view is in reach whatever the ETA says (docs/PLAN.md "Red sighting":
        # Bastet's first hit came 4.6 s after sight, the straight-line ETA said 0.6 s).
        players += [t for t in a.threats if t.player and t.kind == "red" and t.distance >= 0
                    and t not in players]
        named = self.attacked_by_players(st, a, "attacked us")
        players += [t for t in named if t not in players]
        players += [t for t in field if t not in players]
        # a creature that swung at us and has left the view is still a creature, not a player
        # (Watch.monsters); one never seen is read as a player, the safe side
        aggressors = [s for s in swung
                      if (by_serial[s].kind != "monster" if s in by_serial else s not in self.watch.monsters)]
        monsters = [t for t in a.flee if t.kind == "monster" and t.serial not in self.cut_off_now]
        monsters += [by_serial[s] for s in swung if s not in aggressors and s in by_serial
                     and s not in {t.serial for t in monsters}]
        for s in [*aggressors, *(t.serial for t in named)]:    # died's cause: players who went for us
            self.attacked[s] = (time.time(), True)
        for t in (by_serial[s] for s in aggressors if s in by_serial and by_serial[s].player):
            self.mark_pk(st, t.name, t.serial, "attacked us")
        if players or aggressors:
            worst = players[0] if players else None
            if self.on_home_rune(st):
                why = "at home, on the way-home rune's tile: no recall"   # threat_stop stops here
            elif self.recall_book is not None:  # toward the guards with recalls in between; back only dead
                why = self.player_escape(st, a, worst, swung, players, aggressors)
            else:
                why = "no recall book"
                if self.k["pvp"]:
                    self.flee_to_guards(st, a, worst, swung, why)
            self.threat_stop(st, a, worst, swung, Unsafe, why)
        self.check_tracking(st, a, swung)
        if self.mode == "salvage":
            return
        if self.harvesting and self.mode == "work" and a.thieves:
            self.thief_near(st, a, step=escape)
        if a.damage["lost"] > 0 or a.damage["damage_events"] > 0 or self.spelled:
            self.creature_hit(st, a, swung, monsters, escape)
        if monsters and self.at_home(st):       # in the house (home.at_home): a creature outside can't get at us
            monsters = [t for t in monsters if t.serial in swung]   # (user 2026-10-22); one swinging at us still counts
        monsters = self.run_past(st, monsters, swung)
        if not monsters or self.mode == "escape":
            return
        if not escape:
            self.monster_stop(st, a, monsters[0], swung, "speech hold: no escape")
        if self.escapes >= ESCAPES_PER_TRIP:
            self.monster_stop(st, a, monsters[0], swung, f"{self.escapes} escapes this trip already")
        # one we already ran from is on us again: run from it again, as far as it takes to shake it off (user
        # 2026-10-07), but a 4th time it guards the grove: home (live 2026-10-05, witcher_23: an air dragon
        # followed two escapes, then breathed twice from 9 tiles; a breath on the way still counts as a hit)
        back = next((t for t in monsters if self.escaped_from.get(t.serial, 0) >= ESCAPES_PER_MONSTER), None)
        if back is not None:
            self.monster_stop(st, a, back, swung, f"{back.name or f'0x{back.serial:08X}'} came back after "
                                                  f"{self.escaped_from[back.serial]} escapes")
        raise Escape(monsters, self.post_threat(st, a, monsters[0], swung, "escape"))

    def run_past(self, st, monsters: list, swung) -> list:
        """The monsters still to flee from. A weak animal (threats.Params.run_past_names) in flee range is run past
        on a walk to a stand or tree (walk_to_work's goal) when we ride, it hasn't swung at us, and the goal is at
        least ESCAPE_RUN tiles (where an escape would end) both from where it is and from where run_past first saw
        it: it gives up the chase before we get there (user 2026-11-01: "we can run past weak animal mobs like 'a
        cougar' rather than recalling away"; live mining-20261101-202640-6e00: a cougar by the way to the stands
        drew 3 escapes in 15 s, then a recall home). A hit still goes to creature_hit first; at the goal (digging,
        chopping) one in flee range is fled from as before. Each one is logged and a `run_past` job event once
        per goal."""
        goal = self.walk_goal
        if goal is None or self.mode != "work" or not monsters or not mount_mod.mounted(st):
            return monsters
        names, mobs = self.watch.params.run_past_names, st["world"]["mobiles"]
        keep = []
        for t in monsters:
            m = mobs.get(f"0x{t.serial:08X}") or {}
            if (t.name or "").lower() not in names or t.serial in swung or m.get("x") is None:
                keep.append(t)
                continue
            now = (m["x"], m["y"])
            first = self.run_past_from.setdefault(t.serial, now)
            gap = min(cheb(goal, now), cheb(goal, first))
            if gap < ESCAPE_RUN:
                keep.append(t)
                continue
            if (t.serial, goal) not in self.ran_past:
                self.ran_past.add((t.serial, goal))
                log(f"running past {t.name} at {t.distance} tiles: the goal {goal[0]},{goal[1]} is {gap} tiles "
                    f"from it (>= {ESCAPE_RUN})")
                data = {"serial": f"0x{t.serial:08X}", "name": t.name, "body": t.body, "distance": t.distance,
                        "at": list(now), "first": list(first), "goal": list(goal), "gap": gap}
                self.later(lambda data=data, where=self._where(st):
                           self.memory.job_event(self.JOB, "run_past", data, **where))
        return keep

    def walk_to_work(self, goal, radius: int, label: str, stop=None, **kw):
        """mover.walk_to a stand or tree, the goal known to run_past while walking. Never into a lawless region (recall
        is refused there): standing in one, out of it first (leave_lawless); a step into one ends the walk, walks back
        out and returns LAWLESS_STOP + " at (x, y)", so the caller passes the goal over (near_lawless keeps the ones
        round it out from then on)."""
        self.walk_goal = tuple(goal[:2])
        try:
            if self.mover.lawless:
                self.leave_lawless(f"{label}: standing in a lawless region")
            inside = self.mover.lawless             # still in one (no way out known): walk on as before

            def stop_(st):
                if self.mover.lawless and not inside:
                    return LAWLESS_STOP
                return stop(st) if stop is not None else None
            why = self.mover.walk_to(lambda: goal, radius, label, stop=stop_, **kw)
            if why == LAWLESS_STOP:
                here = tuple(self.link.pos(self.link.state())[:2])
                why = f"{LAWLESS_STOP} at {here}"
                self.leave_lawless(f"{label}: {why} (recall is refused there)")
            return why
        finally:
            self.walk_goal = None

    def near_lawless(self, xy) -> bool:
        """`xy` within guards.LAWLESS_KEEP tiles of a tile known inside a lawless region: this run's (Mover.lawless_tiles)
        or the store's (lawless_points, read once a run)."""
        if self._lawless_store is None:
            self._lawless_store = self.memory.lawless_points(self.facet)
        key = (len(self._lawless_store), len(self.mover.lawless_tiles))
        if key != self._lawless_cover[0]:
            k = guards.LAWLESS_KEEP
            self._lawless_cover = (key, {(x + dx, y + dy) for x, y in self._lawless_store | self.mover.lawless_tiles
                                         for dx in range(-k, k + 1) for dy in range(-k, k + 1)})
        return tuple(xy[:2]) in self._lawless_cover[1]

    def leave_lawless(self, why: str, urgent: bool = False) -> bool:
        """Out of the lawless region we stand in (Mover.lawless): back to the last tile walked outside it
        (Mover.lawful_tile) when it is within LAWLESS_BACK_MAX tiles, until the server says we left. `urgent`: a flight
        before a recall (mode 'gap': no threat stops it, running). True when out (or never in)."""
        m = self.mover
        if not m.lawless:
            return True
        st = self.link.state()
        here = tuple(self.link.pos(st)[:2])
        back = m.lawful_tile
        if back is None or back[1] != st["world"]["self"].get("map") or cheb(here, back[0]) > LAWLESS_BACK_MAX:
            log(f"{why}; no way out of the lawless region known from {here}"
                + (f" (the last tile outside, {back[0]}, is farther than {LAWLESS_BACK_MAX})" if back else ""))
            return False
        log(f"{why}; out of the lawless region: back to {back[0]}, {cheb(here, back[0])} tiles")
        mode = self.mode
        if urgent:
            self.mode = "gap"
        try:
            m.walk_to(lambda: back[0], 0, "out of the lawless region", urgent=urgent,
                      stop=lambda s: "out" if not m.lawless else None, max_moves=3 * LAWLESS_BACK_MAX)
        except Unsafe:
            raise
        except Abort as x:
            log(f"out of the lawless region: {str(x).split(': ', 1)[-1]}")
        finally:
            self.mode = mode
        here = tuple(self.link.pos(self.link.state())[:2])
        log(f"out of the lawless region at {here}" if not m.lawless else f"still in the lawless region at {here}")
        return not m.lawless

    def creature_hit(self, st, a, swung, monsters, escape: bool):
        """Damage taken (LUMBER_LOOP.md §13 "Running from a creature"). Who hit us is
        inferred (threats.hit_attackers); hit_verdict says whether it sends us home
        (monster_stop: recall when far from home). Otherwise the damage is dealt with
        (Watch.acknowledge) and we run: Escape with the episode, so escape() walks out
        of the attacker's reach (a ranged one's, CREATURE_SPELL_RANGE + margin) and the
        harvest goes on at a stand outside it. While already walking away, we walk on.
        Each episode is a `monster_hit` job event; a sole attacker teaches its body
        (travel_guard.learn_hit: aggressive, and ranged when nothing was adjacent). With
        no candidate within its assumed reach, a creature we walked away from this trip
        that is still in view is taken to outrange it (its distance is learned as reach).
        A spell landing on us (swung_at_us: `spelled`) is a hit like a hits drop, even
        when Magic Reflection took it and no hits were lost; a caster its effect names
        is in `swung`, an unnamed one is found like a ranged hit. With no candidate in view,
        a creature that just left it is one (threats.unseen_attackers, at its last tile; user
        2026-10-08: move out of its range, heal and carry on, not recall)."""
        if self.fall_hit(st, a, swung):
            return
        spells, self.spelled = len(self.spelled), []
        attackers, ranged, unseen = self.blame(st, a, swung)
        me = st["world"]["self"]
        hits, hmax = me.get("hits"), me.get("hits_max")
        walking = self.mode == "escape"
        lost = a.damage["lost"]
        if walking and lost > 0:
            self.walk_hits += 1
        since_run = None if self.run_arrived is None else round(time.time() - self.run_arrived, 1)
        players = [t.name or f"0x{t.serial:08X}" for t in a.threats if t.player and t.hostile and t.distance >= 0]
        why = hit_verdict(hits=hits, hits_max=hmax, recall_at=self.args.creature_recall_at, attackers=attackers,
                          players=players, escapes=self.escapes, since_run_s=since_run,
                          rehit_s=self.args.creature_rehit_s, walking=walking, can_escape=escape,
                          walk_hits=self.walk_hits if walking else 0)
        worst = attackers[0] if attackers else (monsters[0] if monsters else None)
        self.creature["hits"] += 1
        self.creature["hits_lost"] += lost
        hit = self.hit_row(st, a, attackers, ranged, unseen, spells, worst=worst,
                           walking=walking, since_run_s=since_run)
        if why:
            recalled = self.creature["recalled"]
            try:
                self.monster_stop(st, a, worst, swung, why)
            finally:
                hit.update(action="recall" if self.creature["recalled"] and not recalled else "stop", why=why)
                self.memory.job_event(self.JOB, "monster_hit", hit, **self._where(st))
        hit["action"] = "walk_on" if walking else "run"
        self.memory.job_event(self.JOB, "monster_hit", hit, **self._where(st))
        if len(attackers) == 1:
            self.watch.params = travel_guard.learn_hit(self.watch.params, worst.body, worst.distance, 1)
        self.watch.acknowledge()
        self.start_hits = hits                    # the drop is dealt with (check_guards' HP guard)
        what = (f"{worst.name or f'0x{worst.serial:08X}'} at {worst.distance} tiles"
                f"{' (ranged)' if ranged else ''}{' (out of view)' if hit['unseen'] else ''}")
        if walking:
            log(f"hit again while walking away (-{lost}, {hits}/{hmax}{', a spell' if spells else ''}) by {what}; "
                f"walking on")
            return
        self.creature["runs"] += 1
        desc = f"{'spell' if spells and not lost else 'hit'} by {what}: -{lost}, {hits}/{hmax}"
        raise Escape(attackers, self.post_threat(st, a, worst, swung, "escape", desc, extra={"hit": hit}), hit=hit)

    def fall_hit(self, st, a, swung) -> bool:
        """Hits lost to a fall (FALL_HIT_WINDOW_S of the Mover's last fall, no swing, spell or damage packet): logged,
        a `fall` job event, dealt with (Watch.acknowledge); True. Else False (creature_hit goes on)."""
        fell = self.mover.fell
        lost = a.damage["lost"]
        if (fell is None or time.monotonic() - fell[0] > FALL_HIT_WINDOW_S or lost <= 0 or swung or self.spelled
                or a.damage["damage_events"]):
            return False
        self.mover.fell = None
        me = st["world"]["self"]
        log(f"fall damage: -{lost} ({me.get('hits')}/{me.get('hits_max')}) dropping {fell[2]} z onto {fell[1]}; "
            f"walking on")
        data = {"tile": list(fell[1]), "drop_z": fell[2], "lost": lost, "hits": me.get("hits"), "trip": self.trip_n,
                "spot": self.k["spot"]["id"]}
        self.later(lambda data=data, where=self._where(st): self.memory.job_event(self.JOB, "fall", data, **where))
        self.watch.acknowledge()
        self.start_hits = me.get("hits")
        return True

    def blame(self, st, a, swung) -> tuple[list, bool, bool]:
        """(attackers, ranged, unseen) for damage just taken: threats.hit_attackers; else a creature
        we escaped from this trip still in view; else one that just left the view
        (threats.unseen_attackers). Each is noted in `attacked` (died's cause) and `hit_by`."""
        attackers, ranged = threats.hit_attackers(a, self.watch.params, swung)
        if not attackers:
            attackers = [t for t in a.threats if t.serial in self.danger and t.kind == "monster"
                         and 0 <= t.distance <= self.watch.params.max_range]
        unseen = not attackers
        if unseen:
            attackers = threats.unseen_attackers(st, self.watch.params, monsters=self.watch.monsters)
        self.hit_by = [t.serial for t in attackers]
        now = time.time()
        for t in attackers:
            self.attacked[t.serial] = (now, bool(t.player))
        return attackers, ranged, unseen and bool(attackers)

    def hit_row(self, st, a, attackers, ranged, unseen, spells, *, worst, walking, since_run_s) -> dict:
        """A `monster_hit` job event's data (LUMBER_LOOP.md §13 "Recorded"; `action` added by the caller)."""
        me = st["world"]["self"]
        row = {"body": worst.body if worst else None, "name": worst.name if worst else None,
               "serial": f"0x{worst.serial:08X}" if worst else None, "distance": worst.distance if worst else None,
               "hits_lost": a.damage["lost"], "trip": self.trip_n, "spot": self.k["spot"]["id"],
               "hits": me.get("hits"), "hits_max": me.get("hits_max"), "damage_events": a.damage["damage_events"],
               "spells": spells, "attackers": len(attackers), "attacker_serials": [f"0x{t.serial:08X}" for t in attackers],
               "ranged": ranged if attackers else None, "aggression": worst.aggression if worst else None,
               "escapes": self.escapes, "walking": walking, "since_run_s": since_run_s, "unseen": unseen}
        if worst is not None:
            row["reach"] = threats.creature_reach(worst.body, self.watch.params, ranged=ranged)
        return row

    def flight_hit(self, st, a, action: str, known=None, where_st=None):
        """Damage taken on the way home: running out of reach before a recall ('gap', gain_distance)
        or during the recall's casts ('recall', run_and_recall). Nothing decides anything here: the
        recall goes on. A `monster_hit` row (action `action`) per episode, blamed as creature_hit
        does (or on `known`: the pacer, when the recall landed and the field is out of view), booked
        on the trip row, at `where_st`'s place (default st's); the damage is dealt with (live
        2026-10-08: two of the five hits that killed Dan had a row, the threat snapshots said lost 0)."""
        swung = self.swung_at_us(st)
        spells, self.spelled = len(self.spelled), []
        lost = a.damage["lost"]
        if lost <= 0 and not spells:
            return
        if known:
            attackers, ranged, unseen = list(known), True, False
            self.hit_by = [t.serial for t in attackers]
            for t in attackers:
                self.attacked[t.serial] = (time.time(), bool(t.player))
        else:
            attackers, ranged, unseen = self.blame(st, a, swung)
        self.creature["hits"] += 1
        self.creature["hits_lost"] += max(0, lost)
        row = self.hit_row(st, a, attackers, ranged, unseen, spells, worst=attackers[0] if attackers else None,
                           walking=True, since_run_s=None)
        write = (lambda row=row, where=self._where(where_st or st):
                 self.memory.job_event(self.JOB, "monster_hit", {**row, "action": action}, **where))
        if self._checking:
            self.later(write)
        else:
            write()
        self.watch.acknowledge(hits=st["world"]["self"].get("hits"))

    def pacer(self, st, a):
        """A ranged creature in view that keeps its distance as we run (PACE_*): its last two shots at
        us (self.shots, moving effects naming it) within PACE_WINDOW_S, the later with us PACE_MOVED
        tiles on and it no more than PACE_SLACK farther off. (its threat, seconds between the shots) or None."""
        self.swung_at_us(st)                      # the shots up to this read
        now, by = time.time(), {t.serial: t for t in a.threats}
        for s in list(self.shots):
            shots = [x for x in self.shots[s] if now - x[0] <= PACE_WINDOW_S]
            if not shots:
                del self.shots[s]
                continue
            self.shots[s] = shots
            t = by.get(s)
            if t is None or t.kind != "monster" or t.distance < 0 or len(shots) < 2:
                continue
            (t0, d0, p0), (t1, d1, p1) = shots[-2], shots[-1]
            if cheb(p0, p1) >= PACE_MOVED and d1 <= d0 + PACE_SLACK:
                return t, t1 - t0
        return None

    def crowd_besides(self, a, swung, pacer) -> list:
        """Names of the other hostile creatures after us besides `pacer`: within RECALL_GAP, or swinging or
        casting at us (`swung`). With any, a pacer's stand-and-cast (run_and_recall) would stand among them."""
        out = []
        for t in a.threats:
            if t.serial == pacer.serial or t.kind != "monster":
                continue
            if (t.hostile and 0 <= t.distance < RECALL_GAP) or t.serial in swung:
                out.append(self.threat_name(t))
        return out

    def next_shot_gate(self, st, pacer, interval: float):
        """escape.recall's press gate against a pacer: with the book open, wait for its next shot at us to
        land (its moving effect at us; one that landed PACER_SHOT_FRESH_S before the wait counts), at most
        min(PACER_WAIT_MAX_S, 1.5 × its interval), then return: the cast starts in its quiet interval."""
        me = self.self_serial(st)
        wait = min(PACER_WAIT_MAX_S, 1.5 * interval)

        def gate():
            t0, since = time.monotonic(), time.time() - PACER_SHOT_FRESH_S
            first = len(self.link.events)

            def landed(_):
                ev, ts = self.link.events, self.link.event_t
                return any(ts[i] >= since and threats.spell_on_us(ev[i], me) == (True, pacer.serial)
                           for i in range(max(0, first - 20), len(ev)))
            got = self.link.wait(landed, wait, poll=0.01, full=False)
            log(f"{self.threat_name(pacer)}'s shot landed {time.monotonic() - t0:.2f} s into the wait: casting"
                if got is not None else f"no shot from {self.threat_name(pacer)} in {wait:.1f} s: casting anyway")
        return gate

    def attacked_by_players(self, st, a, why: str) -> list:
        """Players named in a "<name> is attacking you!" since the last check: the
        server's notice that a player made us their target (live 2026-10-02, 1.8 s
        before Bastet's first hit; the attacker sends no 0x2F swing). Returns those in view; every
        one named is marked a known PK (`why`), in view or not (live 2026-10-14: lxl's line came as
        the escape recall landed, he was out of view, and the mark was lost)."""
        ev = self.link.events
        names = set()
        for i in range(self._attack_scan, len(ev)):
            text = ev[i].get("text") or ""
            if ev[i].get("ev") == "speech_heard" and text.endswith(" is attacking you!"):
                names.add(text[: -len(" is attacking you!")])
        self._attack_scan = len(ev)
        if not names:
            return []
        keys = {threats.pk_key(n) for n in names}
        seen = [t for t in a.threats if t.player and threats.pk_key(t.name) in keys] if a else []
        for t in seen:
            self.mark_pk(st, t.name, t.serial, why)
        for name in names:
            key = threats.pk_key(name)
            if key and not any(threats.pk_key(t.name) == key for t in seen):
                serial = next((s for s, n in self.players_seen.items() if threats.pk_key(n) == key), None)
                self.mark_pk(st, name, serial, why)
        return seen

    def mark_pk(self, st, name: str | None, serial: int | None, why: str):
        """A player who went for us is a known PK from now on (known_pks; user 2026-10-10): fled on sight in this
        run (threats.Params.known_pks) and in every later one (a `pk` mark in the store, by name; the serial too
        when known)."""
        key = threats.pk_key(name)
        have = self.watch.params.known_pks
        if (not key or key in have) and (serial is None or serial in have):
            return
        add = ({serial} if serial is not None else set()) | ({key} if key else set())
        self.watch.params = replace(self.watch.params, known_pks=have | add)
        if not key:
            return
        log(f"known PK from now on: {name} ({why})")
        data = {"name": name, "serial": serial, "why": f"{why} ({self.k['spot']['id']}, trip {self.trip_n})"}

        def write(data=data, where=self._where(st)):
            known_pks.mark(self.memory, data["name"], data["serial"], data["why"], "runner", **where)
        if self._checking:
            self.later(write)
        else:
            write()

    def harmful_casts(self, st) -> dict:
        """{caster serial: spell} for each harmful spell's power words (threats.harmful_spell) said
        by someone else since the last check (speech type 10)."""
        ev, me = self.link.events, self.self_serial(st)
        out = {}
        for i in range(self._cast_scan, len(ev)):
            e = ev[i]
            if e.get("ev") == "speech_heard" and e.get("type") == 10 and e.get("serial") != me \
                    and (spell := threats.harmful_spell(e.get("text"))):
                out[e["serial"]] = spell
        self._cast_scan = len(ev)
        return out

    def field_players(self, st, a) -> list:
        """Out at a pvp spot (afield), players that send us home before any flag (user, 2026-10-06,
        after run 16's death at witcher_66): one who says a harmful spell's power words within
        threats.SPELL_WORDS_RANGE (a precast held for us: the words came 5-7 s before the attack),
        and a player with an Outlands faction tag (faction_threat: since 2026-10-08 only in a group,
        at a faction zone, near or closing in). Not one of our guild or faction (threats.friendly).
        Each is marked hostile with the why (pk_seen, the threat juncture) and recalled from at once
        like a red. The spell words are read every check, so ones said at home don't count later. A
        faction waypost marker in view marks the spot (note_waypost)."""
        casts = self.harmful_casts(st)
        if not (self.afield and self.k["pvp"]):
            return []
        self.note_waypost(st)
        me = st["world"].get("self") or {}
        here = tuple(self.link.pos(st)[:2])
        mobs = st["world"].get("mobiles") or {}
        tagged = [t for t in a.threats if t.player and t.distance >= 0 and t.faction and not threats.friendly(t, me)]
        out = []
        for t in a.threats:
            if not t.player or t.distance < 0 or threats.friendly(t, me):
                continue
            if t.serial in casts and t.distance <= threats.SPELL_WORDS_RANGE:
                t.reason = f"said the words of {casts[t.serial]} {t.distance} tiles off (a precast)"
            elif t.faction and (why := self.faction_threat(t, tagged, mobs, here)):
                t.reason = f"faction tag [{t.faction}] at {t.distance} tiles: {why}"
            else:
                continue
            t.hostile, t.action = True, "flee"
            t.evidence.append(t.reason)
            out.append(t)
        return out

    def faction_threat(self, t, tagged: list, mobs: dict, here) -> str | None:
        """Why a faction-tagged player (not ours) sends us home, or None: we watch him (user,
        2026-10-09: "we're recalling away from blues too much": 8 recalls since 2026-10-06, each a lone
        blue at 12-18 tiles, none of them attacked). Home when two or more tagged players are in view
        (the witcher_66 death: five tagged players by a faction waypost, one walked up to 2 tiles), the
        spot is a faction zone (a waypost seen this trip or before), he is within FACTION_NEAR tiles, or
        he has come FACTION_CLOSING tiles nearer to where we stand since first seen (his own moves)."""
        m = mobs.get(f"0x{t.serial:08X}") or {}
        pos = (m["x"], m["y"]) if m.get("x") is not None else None
        first = self.faction_first.setdefault(t.serial, pos)
        if len(tagged) >= 2:
            return f"{len(tagged)} faction-tagged players in view"
        if self.waypost_seen or self.k["spot"].get("faction_zone"):
            return "at a faction zone"
        if t.distance <= FACTION_NEAR:
            return f"within {FACTION_NEAR} tiles"
        if first is not None and pos is not None and cheb(first, here) - cheb(pos, here) >= FACTION_CLOSING:
            return f"closing in ({cheb(first, here)} -> {cheb(pos, here)} tiles)"
        if t.serial not in self.faction_watched:
            self.faction_watched.add(t.serial)
            log(f"watching {t.name or f'0x{t.serial:08X}'} [{t.faction}] at {t.distance} tiles (faction tag, alone)")
        return None

    def note_waypost(self, st):
        """A faction waypost marker in view (its click label, e.g. "FACTION WP 17", "1Frozen Ruin
        Waypost"): the first one this trip marks the spot `faction_zone` (lumber_opt ranks it as
        more hostile, FACTION_ZONE_PRIOR) and is a `faction_waypost` job event."""
        if self.waypost_seen:
            return
        world = st["world"]
        labels = world.get("labels") or {}
        for key, m in (world.get("mobiles") or {}).items():
            label = labels.get(key) or ""
            if m.get("x") is None or not WAYPOST.search(label):
                continue
            self.waypost_seen = True
            spot = self.k["spot"]["id"]
            data = {"label": label, "serial": key, "x": m["x"], "y": m["y"], "spot": spot, "trip": self.trip_n}
            log(f"faction waypost {label!r} at ({m['x']}, {m['y']}): spot {spot} marked a faction zone")
            zone = {"label": label, "x": m["x"], "y": m["y"], "t": round(time.time())}
            where = self._where(st)

            def write():
                self.memory.job_event(self.JOB, "faction_waypost", data, **where)
                self.remember_faction_zone(spot, zone)
            self.later(write)                  # after this check's escape (check_threats)
            return

    def remember_faction_zone(self, spot: str, zone: dict):
        """The spot's store row gets `faction_zone` (note_waypost)."""
        row = next((r for r in self.memory.lumber_spot_rows() if r["id"] == spot), None)
        self.memory.lumber_spot_put(spot, row["status"] if row else "active",
                                    {**(row["data"] if row else {}), "faction_zone": zone},
                                    row["source"] if row else "runner", row["reason"] if row else None)

    # ------------------------------------------------------------ tracking reds
    def track_observe(self, st):
        """Fold the world events since the last call into our hunt's state (tracking.Keeper)."""
        ev = self.link.events
        self.trk.observe(st["world"], ev[self._trk_scan:], self.self_serial(st), time.monotonic())
        self._trk_scan = len(ev)

    def check_tracking(self, st, a, swung):
        """New Tracking hits (world.tracking.hits since the run started). A hit while
        hunting murderer players is a red within tracking range, maybe beyond the view:
        a `pk_seen` job event (source 'tracking'; per red: the first hit, and the first
        one within --track-react-range). Within that range (Chebyshev to the arrow, else
        the "N spaces" line), or a known PK at any distance (user 2026-10-14, after Thugnificent,
        known since 10-10, was tracked at 97 tiles, logged only, and killed Dan 45 s later), at a pvp
        spot while out at it, the red escape: recall home (recall_out, reason 'tracking: <name> N
        spaces'), else run to the guards, then stop. Farther hits are logged only: at high skill
        Tracking finds reds sitting in their houses far away. A red we already recalled away from
        doesn't trigger again."""
        pos = st["movement"].get("pos")
        for hit in self.trk.new_hits(st["world"], pos[:2] if pos else None):
            if not hit["murderer"]:
                continue
            d, serial = hit["distance"], hit["serial"]
            near = d is not None and d <= self.args.track_react_range
            kp, key = self.watch.params.known_pks, threats.pk_key(hit["name"])
            known = serial in kp or bool(key and key in kp)
            react = (near or known) and self.k["pvp"] and self.afield and serial not in self.escaped
            self.track_sighting(st, hit, near, react)
            if not react:
                continue
            self.escaped.add(serial)
            name = hit["name"] or f"0x{serial:08X}"
            why = f"tracking: {'known PK ' if known else ''}{name} {d} spaces"
            p = self.watch.params
            worst = threats.Threat(serial=serial, name=hit["name"], body=None, notoriety=6, kind="red", player=True,
                                   evidence=[f"Tracking hit while hunting {tracking.MURDERERS}"], hostile=True,
                                   distance=d, s_per_tile=p.mounted_s_per_tile, strike_range=p.player_strike_range,
                                   eta_s=round(max(0, d - p.player_strike_range) * p.mounted_s_per_tile, 1),
                                   action="flee", reason=why)
            log(f"TRACKING: red {name} {d} tiles away (arrow at {hit['x']},{hit['y']}); escaping")
            fail = self.recall_out(st, a, worst, swung, why=why) if self.recall_book is not None else "no recall book"
            self.flee_to_guards(st, a, worst, swung, f"{why}; {fail}")
            self.threat_stop(st, a, worst, swung, Unsafe, f"{why}; {fail}")

    def track_sighting(self, st, hit, near: bool, react: bool):
        """A tracked red as a `pk_seen` job event, the in-view sighting's sibling: source
        'tracking', name, serial, arrow x/y/z, distance, in_range, react, and `counted`:
        whether lumber_opt counts it as the spot's hazard (within range and not already
        counted from a sighting of the same serial this run, in view or tracked)."""
        serial = hit["serial"]
        prev = self.sighted.get(serial)
        if prev is not None and (prev or not near):
            return
        self.sighted[serial] = near
        counted = near and serial not in self.counted
        if counted:
            self.counted.add(serial)
        data = {"source": "tracking", "serial": serial, "name": hit["name"], "kind": "red", "player": True,
                "hostile": True, "x": hit["x"], "y": hit["y"], "z": hit["z"], "distance": hit["distance"],
                "spaces": hit["spaces"], "mode": hit["mode"], "in_range": near, "react": react,
                "react_range": self.args.track_react_range, "counted": counted, "trip": self.trip_n}
        self.later(lambda data=data, where=self._where(st):
                   self.memory.job_event(self.JOB, "pk_seen", data, **where))
        log(f"tracking: red {hit['name'] or f'0x{serial:08X}'} {hit['distance']} tiles away"
            + ("" if near else " (a known PK: escaping)" if react
               else f" (beyond {self.args.track_react_range}: logged only)"))

    def track_ensure(self, where: str):
        """Keep Hunting murderer players on (--track reds): when the server's lines or
        the buff say it's off or on another mode, the stock sequence (tracking.hunt:
        UseSkill only without the gump, the mode arrows, Begin) at the human's pace,
        between chops, at most one try per --track-retry-s. Another skill's cooldown
        (500118) waits for the next try; no Tracking skill is logged once and recorded,
        and the run carries on without. Each try is a `tracking` job event."""
        if self.args.track == "off" or self.trk.unavailable:
            return
        st = self.link.state()
        self.track_observe(st)
        now = time.monotonic()
        if not self.trk.due(now):
            return
        sk = tracking.skill(st["world"])
        if sk is not None and sk <= 0:
            self.track_unavailable(where, "no Tracking skill (0.0)")
            return
        self.trk.last_try = now
        self.trk.attempts += 1
        was = f"on ({self.trk.mode})" if self.trk.on else "off"
        log(f"tracking ({where}): Hunting is {was}; turning on Hunting {tracking.MURDERERS}")
        resume = self._intent
        self.doing("track", f"Tracking: hunting {tracking.MURDERERS}")
        try:
            res = tracking.hunt(escape_mod.LinkIO(self.link), tracking.MURDERERS, self.human,
                                hunting=self.trk.on, busy_tries=1)
        except tracking.NoTracking as e:
            self.track_unavailable(where, str(e))
            return
        except tracking.TrackError as e:
            res = {"ok": False, "clicks": [], "error": str(e)}
        finally:
            if resume is not None:
                self.doing(*resume)
        self.track_observe(self.link.state())
        if not res["ok"]:
            log(f"tracking: not on ({res.get('error') or 'the server did not confirm'}); "
                f"next try in {self.args.track_retry_s:.0f} s")
        self.memory.job_event(self.JOB, "tracking", {"where": where, "ok": res["ok"], "clicks": res["clicks"],
                                                     "error": res.get("error"), "skill": sk, "trip": self.trip_n},
                              **self._where(st))

    def track_unavailable(self, where: str, why: str):
        self.trk.unavailable = why
        log(f"tracking unavailable ({why}); lumbering without it")
        st = self.link.state()
        self.memory.job_event(self.JOB, "tracking", {"where": where, "ok": False, "unavailable": why,
                                                     "skill": tracking.skill(st["world"]), "trip": self.trip_n},
                              **self._where(st))

    def read_books(self, st) -> list[dict]:
        """Our own runebooks and rune tomes, read once at the start like a player leafing
        through them (escape.read_book: title, default rune, charges, every rune's
        landing tile) and remembered in the store for `ctl lumber plan`
        (places.remember_book, keyed by the character). An unreadable one is skipped."""
        books = []
        for serial, kind in escape_mod.find_books(st["world"], self.self_serial(st)):
            try:
                # the main page first; the tome's detail pages only for a row whose tile isn't remembered
                io = escape_mod.LinkIO(self.link)
                book = escape_mod.read_book(io, serial, wait=lambda: self.human.wait("read"), tiles=False)
                if kind == "runetome" and places.missing_tiles(self.memory, self.home_name, book):
                    book = escape_mod.read_book(io, serial, wait=lambda: self.human.wait("read"))
            except escape_mod.RecallError as e:
                log(f"{kind} 0x{serial:08X} not read: {e}")
                continue
            places.remember_book(self.memory, self.home_name, book)
            book = next((b for b in places.known_books(self.memory, self.home_name) if b["serial"] == book["serial"]),
                        book)
            books.append(book)
            log(f"{kind} 0x{serial:08X} {book.get('title') or ''!r}: {len(book['runes'])} rune(s), "
                f"{book['charges']} charge(s), default {book.get('default_name')!r}")
        return books

    @staticmethod
    def default_rune(book: dict) -> dict | None:
        """The rune a book recalls to without a name: its default, else its only rune (escape.recall)."""
        i = book.get("default")
        if i is None and len(book["runes"]) == 1:
            i = book["runes"][0]["i"]
        return next((r for r in book["runes"] if r["i"] == i), None) if i is not None else None

    def lands_home(self, rune: dict | None) -> bool:
        """A book's rune (read_book's {name, x, y, facet}) lands at home (home.at_home: in the house)."""
        return rune is not None and rune.get("x") is not None \
            and home_mod.at_home((rune["x"], rune["y"]), rune.get("facet") or 0, self.home)

    def prepare_recall(self, st) -> int:
        """The way home, which is also the red escape (escape.py; homes.json, contract 2026-10-21): our own
        book with a charge or a castable Recall whose default rune lands at home (home.at_home: in the house;
        the fastest, and the spell on the book while it recharges only goes to the default), else one holding
        the rune named home `rune` ("Logan's House") that lands at home: its name (home_rune_name) goes with
        every recall home (escape.escape `rune=`). Every trip comes home by it, so no run starts without one."""
        me = self.self_serial(st)
        can_cast = escape_mod.can_cast_recall(st["world"], me, (st["world"].get("self") or {}).get("mana"))
        want = self.home.get("rune")
        why = "no runebook or rune tome in the backpack"
        usable = []
        for book in self.books:
            if book["charges"] <= 0 and not can_cast:
                why = f"{book['kind']} {book['serial']}: no charges and Recall can't be cast (mana/reagents)"
            else:
                usable.append(book)
        for book in usable:                       # its default rune first
            rune = self.default_rune(book)
            if self.lands_home(rune):
                log(f"way home ready: {book['kind']} {book['serial']}, its default rune {rune['name']!r} "
                    f"({rune['x']},{rune['y']}), {book['charges']} charge(s)")
                self.home_rune, self.home_rune_name = (rune["x"], rune["y"], rune.get("facet") or 0), None
                return int(book["serial"], 16)
            if rune is None:
                why = f"{book['kind']} {book['serial']} has no default rune"
            elif rune.get("x") is None:
                why = f"{book['kind']} {book['serial']}: its default rune {rune['name']!r} shows no tile"
            else:
                why = (f"{book['kind']} {book['serial']}: its default rune {rune['name']!r} lands at "
                       f"{rune['x']},{rune['y']}, not at home ({tuple(self.home['landing'][:2])})")
        for book in usable:                       # else the home rune by name
            rune = next((r for r in book["runes"] if want and escape_mod.rune_matches(r.get("name") or "", want)),
                        None)
            if self.lands_home(rune):
                log(f"way home ready: {book['kind']} {book['serial']}, the rune {rune['name']!r} by name "
                    f"({rune['x']},{rune['y']}; its default rune doesn't land at home), {book['charges']} charge(s)")
                self.home_rune, self.home_rune_name = (rune["x"], rune["y"], rune.get("facet") or 0), rune["name"]
                return int(book["serial"], 16)
            if rune is not None:
                why += (f"; {book['kind']} {book['serial']}: its rune {rune['name']!r} lands at "
                        f"{rune.get('x')},{rune.get('y')}, not at home")
        raise Abort(f"no way home ({why}): a trip needs our own runebook or rune tome whose default rune, or the "
                    f"rune named {want!r}, lands at home")

    def on_home_rune(self, st) -> bool:
        """So near the way-home rune's tile that a recall wouldn't move us (escape.JUMP_TILES: it would
        read as no arrival and recast until the budget is spent)."""
        if self.home_rune is None or self.facet_now(st) != self.home_rune[2]:
            return False
        return cheb(self.link.pos(st), self.home_rune[:2]) <= escape_mod.JUMP_TILES

    def aspect_ensure(self, where: str):
        """Head out in a suit of Harvest aspect armor (user, 2026-10-04; docs/NOTES.md
        "Aspects"). Passive first: the six armor layers worn in the aspect's hue (the
        server re-sends each piece in it on activation; a piece that left the
        character since, e.g. dropped or stored, came back in its own hue). Only when a
        piece isn't, the Aspect Mastery menu like a player (aspects.activate: armor,
        Harvest, Activate twice; 5 Arcane Essence, nothing when the server says the
        armor already has it, which then teaches the suit's hue). A missing piece, a
        failed activation or essence below the menu's warning level is logged, posted
        once per run (`low_supplies`, attention) and the trip goes on without. The
        trip row's `harvest_aspect` says what was found and done."""
        if self.args.harvest_aspect == "off":
            self.stats["harvest_aspect"] = {"ok": None, "action": "off"}
            return
        st = self.link.state()
        suit = aspects.suit(st["world"], self.self_serial(st), self.aspect_hue)
        rec = {"ok": suit["ok"], "action": "none", "missing": suit["missing"], "plain": suit["plain"]}
        self.stats["harvest_aspect"] = rec
        if suit["ok"]:
            self.aspect_read(rec)
            return
        if suit["missing"]:
            rec["action"] = "missing"
            self.aspect_problem(st, "missing", f"not wearing a full armor suit for the Harvest aspect: no "
                                f"{', '.join(suit['missing'])}", suit)
            return
        log(f"harvest aspect ({where}): {', '.join(suit['plain'])} without it; activating")
        resume = self._intent
        self.doing("aspect", "Activating the Harvest aspect on the armor")
        try:
            res = aspects.activate(escape_mod.LinkIO(self.link), "armor", self.human, "harvest")
        except aspects.AspectError as e:
            res = {"ok": False, "already": False, "error": str(e), "texts": []}
        finally:
            if resume is not None:
                self.doing(*resume)
        hues = {p["hue"] for p in suit["pieces"]}
        if res.get("already") and len(hues) == 1:
            self.aspect_hue = hues.pop()     # the suit has the aspect in a hue of its own (Manage Hues)
        rec.update(ok=res["ok"], action="already" if res.get("already") else "activated" if res["ok"] else "failed",
                   charges=res.get("charges"), error=res.get("error"))
        st = self.link.state()
        self.memory.job_event(self.JOB, "aspect", {"where": where, "trip": self.trip_n, **rec,
                                                   "texts": res.get("texts"), "aspect_hue": self.aspect_hue},
                              **self._where(st))
        if not res["ok"]:
            self.aspect_problem(st, "failed", f"Harvest aspect not activated: {res.get('error')}", suit)
            return
        log(f"harvest aspect: {'already on' if res.get('already') else 'activated'}; "
            f"{res.get('charges')} Arcane Essence charges")
        self.aspect_read(rec)
        low = res.get("warn_below") or 50
        if res.get("charges") is not None and res["charges"] < low:
            self.aspect_problem(st, "essence", f"Arcane Essence low: {res['charges']} charges (warning below {low}); "
                                "at 0 every aspect is lost", suit, item="arcane essence",
                                have=res["charges"], need=low)

    def aspect_read(self, rec: dict):
        """Record the armor aspect's tier and experience in the trip row (`harvest_aspect.armor`
        {aspect, tier, xp, xp_max, active_tier}, `charges`): the Aspect Mastery menu read and
        closed like a player (aspects.read, ~6 s at home). Its procs double a success's logs and
        grow with it, so lumber_opt can tie logs per success to it (OPTIMIZER.md). Only with the
        suit worn in the aspect; a failed read is noted (`read_error`) and the trip goes on."""
        if self.args.aspect_read == "off":
            return
        resume = self._intent
        self.doing("aspect", "Checking the Harvest aspect's progress")
        try:
            menu = aspects.read(escape_mod.LinkIO(self.link), self.human)
        except aspects.AspectError as e:
            rec["read_error"] = str(e)
            log(f"harvest aspect: menu not read ({e})")
            return
        finally:
            if resume is not None:
                self.doing(*resume)
        sec = (menu.get("sections") or {}).get("armor") or {}
        rec["armor"] = {k: sec.get(k) for k in ("aspect", "tier", "xp", "xp_max", "active_tier")}
        rec["charges"] = menu.get("charges")
        log(f"harvest aspect: armor {sec.get('aspect')} tier {sec.get('tier')}, {sec.get('xp')}/{sec.get('xp_max')} xp")

    def aspect_problem(self, st, key: str, text: str, suit: dict, item: str = "harvest aspect armor",
                       have=None, need=None):
        """Log an aspect problem; the first of its kind this run is also a `low_supplies`
        juncture (attention) for the overseer."""
        log(f"harvest aspect: {text}")
        if key in self.aspect_warned:
            return
        self.aspect_warned.add(key)
        self.memory.juncture(self.JOB, "low_supplies", text, "attention",
                             {"item": item, "have": have, "need": need, "why": key, "trip": self.trip_n,
                              "missing": suit["missing"], "plain": suit["plain"], "pieces": suit["pieces"],
                              "how": "ctl act aspect activate armor harvest (all six armor pieces worn)"})

    def monster_stop(self, st, a, worst, swung, why: str):
        """A creature ends the run: under attack or with monsters closing in there is no
        time to convert logs (live 2026-10-03, witcher_291: 85 -> 40 hits during a 12 s
        conversion, then the run exited in the field and the overseer's recall landed at
        15/100). So: with a book, unless a recall wouldn't move us (on_home_rune: on the
        way-home rune's tile), run_and_recall (it returns only when we died); else run out of
        reach while anything is after us (run_clear). Then stop without converting (Unsafe).
        The trip row's `creature` gets the why and whether the recall landed."""
        self.creature["why"] = why
        if self.recall_book is not None and not self.on_home_rune(st):
            self.run_and_recall(st, a, worst, swung, why)
            why = f"{why}; died while running from it"
        else:
            self.run_clear(st, a, swung)
        st = self.link.state()
        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        self.threat_stop(st, a, worst, swung, Unsafe, why)

    def run_clear(self, st, a, swung):
        """No recall to make: run out of reach (gain_distance) until nothing is after us, we
        die, or there is nowhere left to run."""
        while not a.dead:
            steps = self.mover.steps
            if not self.gain_distance(st, a, swung) or self.mover.steps == steps:
                return
            st = self.link.state()
            a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)

    def run_and_recall(self, st, a, worst, swung, why: str | None, players: bool = False) -> str | None:
        """Run out of reach (gain_distance), cast Recall once, and again: until a recall lands
        (recall_out raises Unsafe) or we die (returns None). Never standing still with a creature
        after us (user, 2026-10-05: "we're on a horse and can outrun any mob in the overworld. If
        we fail to recall, we should just run away", even on an island with recall failing and a
        demon chasing). With something after us: run, then one cast, then run again. With
        nothing within RECALL_GAP: escape.escape's own recasting (its budget, standing); when
        that gave up, the next try RECALL_RETRY_S later (mana comes back), running whenever
        something comes after us meanwhile. After RECALL_ALERT_TRIES failed recalls an urgent
        `threat` juncture (action 'keep_running') asks the overseer to find out why; it stops
        the task when it must (ctl stop).
        `players` (player_escape): from the players in player_foes, PLAYER_RECALL_GAP, a pk
        escape; one cast per try (never escape.escape's standing recasts: live 2026-10-09 a mounted red
        disturbed six standing casts in 8 s and Dan died). The running heads for the nearest guarded place
        reachable on foot (guard_route; user 2026-10-11: "ideally we'd run towards the nearest guard zone no
        matter how far away it is. Unless we're trapped on an island in which case our only choice is to
        recall"): legs along its route (guard_leg), a leg ending early when the gap opens (gap_clear), and a
        cast only with the gap open; a failed cast is followed by a whole leg; arriving there ends it
        (in_guards). A leg that can't go (a player we run from nearer its tile than we are, no short way)
        is a run away (gain_distance) and a cast instead. No route (an island, no guarded place known, a
        search undecided): a run before each cast, until a recall lands or we die. At low hits a heal spell
        may go right before a cast (escape_heal).
        A pacer (a ranged creature keeping its distance as we run: pacer) isn't run from: the book
        opens and the cast starts the moment its next shot lands (next_shot_gate), each recast
        too. Hits taken on the way and during the casts are monster_hit rows (flight_hit)."""
        fails, gave_up = 0, None
        if players:
            self.red_flight_start()
        route = self.guard_route(st, worst) if players else None
        t0 = time.monotonic()
        if route is not None:
            self._guard_run, self._flee_mark = True, len(self.link.events)
            self.doing("flee", f"Running to the guards from {self.threat_name(worst)}")
        try:
            while not a.dead:
                pace = None if players else self.pacer(st, a)
                if pace is not None and (crowd := self.crowd_besides(a, swung, pace[0])):
                    # live 2026-10-20 13:14:49 (Prevalia Cemetary Crypt): standing to cast between a remnant's shots
                    # with another 1 tile off, the cast was disturbed and a 5 s wait for the next shot ended in death
                    log(f"{self.threat_name(pace[0])} keeps its distance, but {', '.join(crowd)} "
                        f"{'is' if len(crowd) == 1 else 'are'} after us too: running first")
                    pace = None
                blocked = None
                if route is not None:
                    blocked = self.guard_leg(st, worst, swung, route, t0, why or "ran to the guards between recalls",
                                             fails, stop=None if self.gap_clear(st) else self.gap_clear)
                    if blocked is not None:
                        log(f"to the guards: {blocked}; running away before the cast instead")
                    ran = blocked is None or self.gain_distance(st, a, swung, players=True)
                elif pace is None:
                    ran = self.gain_distance(st, a, swung, players=players)
                else:
                    ran = False
                    log(f"{self.threat_name(pace[0])} keeps its distance ({pace[0].distance} tiles, a shot every "
                        f"{pace[1]:.2f} s): no running; recalling the moment its next shot lands")
                st = self.link.state()
                a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                if a.dead:
                    return None
                if route is not None and blocked is None and not self.gap_clear(st):
                    continue                                 # still within reach: on toward the guards, no cast
                if route is None and pace is None and not ran and gave_up is not None \
                        and time.monotonic() - gave_up < RECALL_RETRY_S:
                    time.sleep(KEEP_RUNNING_LOOK_S)          # nothing after us: watch until the next try
                    st = self.link.state()
                    a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                    continue
                if players and self.escape_heal(st, a):
                    st = self.link.state()
                try:
                    fail = self.recall_out(st, a, worst, swung, pk=players, why=why,
                                           attempts=1 if ran or players else None,
                                           gate=None if pace is None else self.next_shot_gate(st, *pace))
                except Unsafe:
                    if not players:
                        self.creature["recalled"] = True
                        home = self.link.state()           # the hits taken while it cast (the pacer's, waited for)
                        self.flight_hit(home, self.watch.update(home, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S),
                                        "recall", known=[pace[0]] if pace is not None else None, where_st=st)
                    raise
                if not players:
                    st = self.link.state()
                    self.flight_hit(st, self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S),
                                    "recall")
                if not ran:
                    gave_up = time.monotonic()
                fails += 1
                log(f"{fail}; running on" + (" toward the guards" if route is not None else ""))
                if not players:
                    self.creature["recall_fails"] = fails
                    if fails == RECALL_ALERT_TRIES:
                        pos = tuple(self.link.pos(self.link.state())[:2])
                        self.memory.juncture(self.JOB, "threat", f"Recall failing ({fail}) with "
                                             f"{self.threat_name(worst)} after us at {pos}: still running from it",
                                             "urgent",
                                             {"action": "keep_running", "why": why, "failure": fail, "fails": fails,
                                              "pos": list(pos), "trip": self.trip_n, "spot": self.k["spot"]["id"],
                                              "threat": worst.to_dict() if worst else None})
                st = self.link.state()
                a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
            return None
        except InGuards:                                     # the guards' 500112 while running away instead
            self.in_guards(worst, swung, why or "ran to the guards between recalls", t0, True,
                           {"route": self.guard_summary, "casts": fails})
        finally:
            self._guard_run = False
            if players:
                self.red_flight_end()

    def red_flight_start(self):
        """Running from a player (user 2026-11-02: "During a run from a red, the maximum danger comes from the red, so
        we shouldn't replan the route around other dangers"; the first flee drill bent twice near the guards for
        nothing but sheep, farmers and crows): the Mover's creature zones, remembered danger tiles and avoid tiles are
        set aside until red_flight_end, and aggro_zones adds none meanwhile. Hits on the way still count (flight_hit)."""
        if self.red_flight is None:
            m = self.mover
            self.red_flight = (m.danger, m.danger_tiles, m.avoid)
            m.danger, m.danger_tiles, m.avoid = {}, set(), {}

    def red_flight_end(self):
        """The creature zones and tiles red_flight_start set aside, back (aggro_zones refreshes them on the next read)."""
        if self.red_flight is not None:
            self.mover.danger, self.mover.danger_tiles, self.mover.avoid = self.red_flight
            self.red_flight = None

    def gap_clear(self, s) -> str | None:
        """'clear' when every player we run from (player_foes) is PLAYER_RECALL_GAP tiles off or out of view in
        state `s` (a guard leg's `stop`: the gap is open for a recall cast), else None."""
        pos = self.link.pos(s)[:2]
        ms = s["world"]["mobiles"]
        return "clear" if all(cheb(pos, (m["x"], m["y"])) >= PLAYER_RECALL_GAP
                              for m in (ms.get(f"0x{f:08X}") or {} for f in self.player_foes)
                              if m.get("x") is not None) else None

    def player_escape(self, st, a, worst, swung, players: list, aggressors: list) -> str:
        """Away from players (option E, user 2026-10-06, after run 5's death at witcher_162: a red
        mage's Energy Bolts disturbed three standing recalls in a row, the first 1.26 s into the cast;
        you can't move while casting). One of them within PLAYER_RUN_RANGE (spell range): run first,
        toward the nearest guarded place reachable on foot, and cast once PLAYER_RECALL_GAP tiles off or
        out of view, and run on after a disturbed cast (run_and_recall, players). None that near: one
        cast at once, standing (recall_out); if it fails, the same run-then-cast (user 2026-10-09: "so we
        don't stand still getting wailed on", after mauna kea came from 18 tiles and disturbed six
        standing casts). A recall that lands or the guards end it (Unsafe); returns only when we died
        (why)."""
        self.player_foes = {t.serial for t in players} | set(aggressors)
        self.guard_summary = None
        near = [t for t in a.threats if t.serial in self.player_foes and 0 <= t.distance <= PLAYER_RUN_RANGE]
        if not near:
            if self.escape_heal(st, a):
                st = self.link.state()
            fail = self.recall_out(st, a, worst, swung, attempts=1)
            st = self.link.state()
            a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
            if a.dead:
                return fail
            log(f"{fail}; running before the next cast")
        else:
            log(f"{self.threat_name(near[0])} within {near[0].distance} tiles (spell range): running before the "
                f"recall")
        self.drop_cursor()                       # no target answered after the threat, none up while we run
        return self.run_and_recall(st, a, worst, swung, None, players=True) or "died while running from players"

    def guard_goals(self, st, worst) -> list:
        """The guarded places on our facet (guards.flee_goals: learned guard points, bank markers), nearest
        first, steering away from `worst` when it is near."""
        me = tuple(self.link.pos(st)[:2])
        facet = st["world"]["self"].get("map") or 0
        attacker = None
        if worst is not None:
            m = st["world"]["mobiles"].get(f"0x{worst.serial:08X}")
            if m and m.get("x") is not None:
                attacker = (m["x"], m["y"])
        return guards.flee_goals(self.memory.guard_points(facet), self.guard_banks, facet, me, attacker)

    def guard_route(self, st, worst):
        """The way on foot from here to the nearest guarded place for a run to the guards (guards.Route), or None:
        none known (guard_goals), an island (every tile reachable on foot searched, none guarded: recall is the
        only way out), or undecided within the search budget. Near the spot (its area's radius + GUARD_ROUTE_NEAR
        from its centre) the route planned before the trip (guard_route_ready) answers at once; elsewhere
        guards.plan_route plans from here on the Mover's map (ground items, locked doors) within
        FLEE_ROUTE_ESCAPE_EXPAND (~1 s), or a straight line without map data (guards.straight_route). Logged;
        `guard_summary` keeps it for the escape's job events (recall, guard_flight)."""
        pos = self.link.pos(st)
        here = tuple(pos[:2])
        goals = self.guard_goals(st, worst)
        if not goals:
            self.guard_summary = {"status": "none known"}
            log("to the guards: no guarded place known on this facet; running away and recalling")
            return None
        area = self.k["harvest"]["area"]
        route = self.spot_routes.get(self.k["spot"]["id"])
        if route is None or cheb(here, area["center"]) > int(area.get("radius") or 0) + GUARD_ROUTE_NEAR:
            walk = self.mover.walk_map(st)
            route = guards.plan_route(walk, pos[:3], goals) if walk is not None else guards.straight_route(here, goals)
        self.guard_summary = route.summary()
        if route.path:
            log(f"to the guards: {route.steps} steps to {route.goal[0]} ({route.status}, {route.source}, "
                f"{route.expanded} expansions in {route.elapsed_s:.2f} s); recalling whenever the gap opens")
            return route
        what = ("an island: no guarded place reachable on foot" if route.status == "island"
                else f"no way found within {route.expanded} expansions")
        log(f"to the guards: {what} ({route.source}, {route.elapsed_s:.2f} s); running away and recalling")
        return None

    def guard_route_ready(self):
        """Before a trip leaves home (harvest_trip, with the wards; here nothing hunts us): the way from the spot's
        centre (guards.stand_tile) to the nearest guarded place on foot (guards.plan_route, FLEE_ROUTE_PREP_EXPAND:
        up to ~7 s cold, enough to call Nusero Island an island), from the store's cache (meta GUARD_ROUTES_META,
        keyed by facet, spot, centre and the guarded places known: the map doesn't change) or planned and cached.
        An escape near the spot then knows at once whether and where to run (guard_route). Not without map data."""
        facet, spot = self.k["facet"], self.k["spot"]["id"]
        if self.args.no_map or facet not in pathfind.MAP_FACETS:
            return
        center = tuple(self.k["harvest"]["area"]["center"])
        goals = guards.flee_goals(self.memory.guard_points(facet), self.guard_banks, facet, center, None)
        if not goals:
            return
        key = f"{facet}:{spot}:{center[0]},{center[1]}:{guards.goals_key(goals)}"
        try:
            cached = json.loads(task_wrap.meta_get(self.memory, GUARD_ROUTES_META) or "{}").get(key)
        except ValueError:
            cached = None
        if cached is not None:
            route = guards.Route.from_json(cached)
        else:
            walk = pathfind.Walk(uomap.UoMap(facet))
            start = guards.stand_tile(walk, center)
            route = guards.plan_route(walk, start, goals, guards.FLEE_ROUTE_PREP_EXPAND) if start \
                else guards.Route("undecided")
            route.source = "spot"
            task_wrap.meta_update_json(self.memory, GUARD_ROUTES_META,
                                       lambda cur: ({**(cur or {}), key: route.to_json()}, None), {})
        self.spot_routes[spot] = route
        log(f"guard route from {spot}: {route.status}"
            + (f", {route.steps} steps to {route.goal[0]}" if route.path else "")
            + (" (cached)" if cached is not None else f" ({route.expanded} expansions in {route.elapsed_s:.1f} s)"))

    def guard_leg(self, st, worst, swung, route, t0, why: str, fails: int, stop=None) -> str | None:
        """One leg of the run to the guards along `route` (guards.Route): to the route tile GUARD_LEG_STEPS past
        the one to join from here (guards.join), the guarded place itself on the last leg; urgent, mode 'gap' (hits
        on the way are flight_hit rows; the guards' 500112 ends the run), bounded like an escape route
        (ESCAPE_DETOUR). `stop(state)` (gap_clear) ends it early. None when it ran; why not when it couldn't (a
        player we run from within guards.ATTACKER_NEAR and nearer that tile than we are: steering away, as
        guards.flee_goals does; no short way there; no step taken): the caller runs away instead. Arrived (the
        place reached, or the 500112 on the way): in_guards (raises Unsafe)."""
        here = tuple(self.link.pos(st)[:2])
        path, last = route.path, len(route.path) - 1
        k = guards.ahead(path, guards.join(path, here), GUARD_LEG_STEPS)
        target = tuple(path[k])
        ms = st["world"]["mobiles"]
        for f in self.player_foes:
            m = ms.get(f"0x{f:08X}") or {}
            if m.get("x") is not None and cheb(here, (m["x"], m["y"])) <= guards.ATTACKER_NEAR \
                    and cheb(target, (m["x"], m["y"])) < cheb(target, here):
                return f"0x{f:08X} at ({m['x']}, {m['y']}) is nearer {target} than we are"
        goal_fn = nav.any_of([route.goal]) if k == last else nav.within(target, GUARD_LEG_RADIUS)
        how = {"route": self.guard_summary, "casts": fails}
        mode, self.mode = self.mode, "gap"
        before = self.mover.steps
        try:
            got = self.mover.walk_to(None, 0, "to the guards", goal_fn=goal_fn, urgent=True, stop=stop,
                                     max_route=max(ESCAPE_ROUTE_MIN, ESCAPE_DETOUR * cheb(here, target)))
        except InGuards:
            self.mode = mode
            self.in_guards(worst, swung, why, t0, True, how)
        except Unsafe:
            raise
        except Abort as x:
            return str(x).split(": ", 1)[-1]
        finally:
            self.mode = mode
        if got is None and k == last:
            confirmed = self.link.wait(lambda s: self.guards_entered(self._flee_mark), FLEE_ARRIVAL_WAIT_S) is not None
            self.in_guards(worst, swung, why, t0, confirmed, how)
        if got is None and self.mover.steps == before:
            return f"no step toward {target}"
        return None

    @staticmethod
    def threat_name(t) -> str:
        return "a creature" if t is None else (t.name or f"0x{t.serial:08X}")

    def gain_distance(self, st, a, swung, players: bool = False) -> bool:
        """Before a recall away from creatures: run (urgent: no pauses, running while
        stamina allows) until each creature after us (hostile ones in view within
        RECALL_GAP, and those swinging or casting at us) is RECALL_GAP tiles off or out of
        view, at most RECALL_GAP_MAX_MOVES steps in all, toward escape_tiles' goals (ESCAPE_RUN
        from where they are), new goals from where they are now each time one is reached and
        they followed (live 2026-10-05, Prevalia Gate: the first goal reached, the ratmen 9 tiles
        behind, the recall came there and cost 34 hits). Only death interrupts it (mode 'gap').
        True when it walked. Live 2026-10-05: a recall cast with a brackish water hitting lost 44
        hits in 2.2 s, and a hoarfrost caught up with a short walk-away and killed Dan.
        `players`: from the players player_escape named (player_foes) instead, PLAYER_RECALL_GAP."""
        gap = PLAYER_RECALL_GAP if players else RECALL_GAP
        if players:
            foes = {t.serial for t in a.threats if t.serial in self.player_foes and 0 <= t.distance < gap}
        else:
            foes = {t.serial for t in a.threats if t.kind == "monster" and t.hostile and 0 <= t.distance < gap}
            foes |= {s for s in swung if (by := next((t for t in a.threats if t.serial == s), None)) is not None
                     and by.kind == "monster"}
        who = "player(s)" if players else "creature(s)"

        def where(s) -> list:
            ms = s["world"]["mobiles"]
            return [(m["x"], m["y"]) for m in (ms.get(f"0x{f:08X}") or {} for f in foes) if m.get("x") is not None]
        if not where(st):
            return False

        def hostiles(s) -> list:
            """Every hostile creature in view, not only the ones after us: the run steers away from them all
            (live 2026-10-20 13:14:42, Prevalia Cemetary Crypt: running 14 tiles from the 2 cursed remnants after
            us led 44 steps south into 2 more, and Dan died there)."""
            if players:
                return []
            now = self.watch.update(s, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
            ms = s["world"]["mobiles"]
            return [(m["x"], m["y"]) for t in now.threats if t.kind == "monster" and t.hostile and t.distance >= 0
                    for m in [ms.get(f"0x{t.serial:08X}") or {}] if m.get("x") is not None]

        def clear(s):
            pos = self.link.pos(s)[:2]
            return all(cheb(pos, xy) >= gap for xy in where(s)) and "clear"
        log(f"out of reach before the recall: running {gap} tiles from {len(foes)} {who}")
        mode, self.mode = self.mode, "gap"
        start = self.mover.steps
        try:
            while not clear(st) and self.mover.steps - start < RECALL_GAP_MAX_MOVES:
                left, before = RECALL_GAP_MAX_MOVES - (self.mover.steps - start), self.mover.steps
                here = tuple(self.link.pos(st)[:2])
                after = where(st)
                every = after + [xy for xy in hostiles(st) if xy not in after]
                # away from them all first; then away from the ones after us (a crowd on every side leaves no tile
                # clear of them all, or none with a route)
                goals = self.escape_tiles(st, every)
                if len(every) > len(after):
                    goals += [g for g in self.escape_tiles(st, after) if g not in goals]
                failed = []
                for goal in goals:
                    # bounded like an escape route: an unbounded search stood us still for 8 s while a
                    # snow elemental took 72 hits (live 2026-10-06 witcher_23), then offered 161 steps
                    max_route = max(ESCAPE_ROUTE_MIN, ESCAPE_DETOUR * cheb(here, goal))
                    try:
                        self.mover.walk_to(lambda: goal, 1, "out of reach", max_moves=left, urgent=True,
                                           stop=lambda s: clear(s) or (self.mover.steps > before
                                                                       and self.goal_met(goal, foes)),
                                           max_route=max_route)
                        break
                    except Abort as x:
                        if "no route" not in str(x) and "detour" not in str(x):
                            log(f"out of reach: {str(x).split(': ', 1)[-1]}; recalling from here")
                            return True
                        failed.append(f"{goal}: {str(x).split(': ', 1)[-1]}")
                if self.mover.steps == before:          # nowhere to go from here
                    log(f"out of reach: no way out from {here} ({len(goals)} goal(s)"
                        + (f", e.g. {failed[0]}" if failed else "") + ")")
                    break
                st = self.link.state()
        finally:
            self.mode = mode
        log("out of reach: " + ("clear" if clear(self.link.state()) else
                                f"still within {gap} tiles after {self.mover.steps - start} steps") + "; recalling")
        return True

    def recall_out(self, st, a, worst, swung, pk: bool = True, why: str | None = None,
                   what: str | None = None, attempts: int | None = None, gate=None) -> str:
        """Recall home by our book's home rune at once (escape.escape with home_rune_name: recasts as soon as the
        server takes a cast again, until it lands or escape.ESCAPE_BUDGET_S is spent),
        before any bookkeeping, then stop: the `threat` juncture (action 'recall') and
        an urgent `pk_escape` juncture when it landed (`pk`; a creature escape posts
        an urgent `threat` juncture instead). Returns why it failed; the caller then
        stops the plain way (threat_stop). A target cursor that is up is cancelled
        first (drop_cursor); the `recall` job event's `react_s` is first sight
        (sight_t) -> the escape's first packet (the book's double-click), and
        `cursor_cancelled` whether a cursor had to go first. `what` names the threat when no
        mobile does (post_threat), e.g. a trapped pouch going off with nobody in view. `attempts`:
        casts before giving up (escape.escape; None: until its budget is spent). `gate`: escape.escape's,
        right before each casting press (next_shot_gate against a pacer)."""
        cancelled = self.drop_cursor()
        sight, pressed = self.sight_t(worst, swung), time.time()
        react = round(pressed - sight, 2) if sight is not None else None
        log(("recalling out" if self.home_rune_name is None else f"recalling out by {self.home_rune_name!r}")
            + (f": {react} s after first sight" if react is not None else ""))
        # a cure / pouch / heal now if one is due, and the book's double-click not within the server's
        # action delay of it or of a drink just made on the run (healing.USE_GAP_S)
        self.flee_aid(self.link.state(), standing=True)
        if (hold := self.aid.ready_at() - time.monotonic()) > 0:
            time.sleep(hold)

        def between(s, last):
            used = self.flee_aid(s, standing=True, frozen_hint=last["failure"] == "frozen")
            return self.aid.ready_at() if used else None

        def cast():
            return escape_mod.escape(escape_mod.LinkIO(self.link), self.recall_book, log=log, attempts=attempts,
                                     between=between, gate=gate, rune=self.home_rune_name)
        left = None
        try:
            res = cast()
            # refused in a lawless region: out of it, then again (LAWLESS_BACK_MAX; the 2026-11-19 death)
            if not res["ok"] and res["failure"] == "restricted" and self.mover.lawless:
                left = self.leave_lawless(f"recall refused in a lawless region ({res['attempts']} cast(s))",
                                          urgent=True)
                if left:
                    res = cast()
        except escape_mod.RecallError as e:
            return f"recall not possible: {e}"
        if self._checking == 0:              # not inside a threat check (an abort's way home): its writes now
            self.flush_later()
        data = {**res, "trip": self.trip_n, "spot": self.k["spot"]["id"], "book": f"0x{self.recall_book:08X}",
                "threat": worst.to_dict() if worst else None, "attackers": self.attacker_list(swung),
                "cause": "player" if pk else "creature", "react_s": react, "cursor_cancelled": cancelled}
        if why:
            data["why"] = why
        if left is not None:
            data["left_lawless"] = left              # refused in a lawless region; this cast is from outside it
        if pk and self.guard_summary is not None:
            data["guards"] = self.guard_summary      # the way to the guards this escape found (guard_route)
        self.memory.job_event(self.JOB, "recall", data, **self._where(st))
        self.travel.append(leg_summary({"leg": "escape", "s": res["elapsed_s"], **data}))
        if not res["ok"]:
            return f"recall failed after {res['attempts']} cast(s): {res['failure']}"
        # What the pack lost on the way out (a thief's grab arrives with his flag change and
        # the run ends here): casts spent their reagents, anything else is suspected theft.
        self.expect_casts(res)
        self.note_book_charge(res)
        try:
            self.check_ledger(self.link.state())
        except Abort:
            pass
        summary = self.post_threat(st, a, worst, swung, "recall", why, what=what)
        self.memory.juncture(self.JOB, "pk_escape" if pk else "threat",
                             f"Recalled away from {summary} ({res['kind']} {res['method']}, "
                             f"{res['press_to_arrival_s']} s); stopped", "urgent", data)
        self.recalled_home = True        # trip(): home_after_recall, to the landing to convert and store
        raise Unsafe(f"threat: {summary}" + (f" ({why})" if why else "")
                     + f"; escaped by recall to {tuple(res['to'])} in {res['elapsed_s']} s")

    def guards_entered(self, since: int) -> bool:
        """The server's "You are now under the protection of the town guards." since
        link.events[since]."""
        return any(e.get("ev") == "cliloc" and e.get("cliloc") == guards.ENTER_CLILOC
                   for e in self.link.events[since:])

    def flee_to_guards(self, st, a, worst, swung, why):
        """No recall to make (`why`: no recall book, or a tracked red's recall failed): run to the nearest guarded
        place reachable on foot, any distance (guard_route; legs of guard_leg, mode 'gap'), until we stand on it
        or the server says we're under the guards' protection (cliloc 500112) on the way. The notice lags and
        skips crossings (guards.py), so arriving counts without it; `confirmed` says whether it came. There:
        "guards" and the recall home when a book can (in_guards; else an urgent `pk_escape` juncture there), then
        Unsafe. Returns (after logging why) only when the flight failed or we died; the caller then stops the plain
        way."""
        self.drop_cursor()
        if a.dead:
            return
        if worst is not None:
            self.player_foes = self.player_foes | {worst.serial}
        route = self.guard_route(st, worst)
        if route is None:
            return
        t0 = time.monotonic()
        self._guard_run, self._flee_mark = True, len(self.link.events)
        self.red_flight_start()
        self.doing("flee", f"Running to the guards from {worst.name if worst else 'an attacker'}")
        log(f"guard flight ({why})")
        try:
            while True:
                blocked = self.guard_leg(st, worst, swung, route, t0, why, 0)
                if blocked is not None:
                    log(f"guard flight failed: {blocked}")
                    return
                st = self.link.state()
                if self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S).dead:
                    return
        finally:
            self._guard_run = False
            self.red_flight_end()

    def flee_drill(self):
        """--flee-drill (user 2026-11-02: "Is there a `ctl` command that triggers an escape to a guard zone? It would be
        cool to watch it live"): the run to the guards with nobody after us, as a player escape makes it. Out to the
        spot as a trip goes (mounted, by its landing), on to --flee-from when given, then legs along the guard route
        (guard_route, guard_leg: urgent, no walk pauses, potions on the run) until the server's 500112 or the place
        itself, where in_guards says "guards" and recalls home. No recall casts on the way: nobody to open a gap from.
        No guarded place reachable on foot, or a leg that can't go: home by the book. The run ends at home."""
        self.trip_n = 1
        self.guarded(self.mount_home)
        self.guard_route_ready()
        self.guarded(self.go_out)
        self.afield = True
        if self.args.flee_from:
            xy = tuple(self.args.flee_from)
            self.doing("to_start", f"To the flee drill's start {xy}", xy)
            self.guarded(lambda: self.mover.walk_to(lambda: xy, 0, "to the flee drill's start"))
        st = self.link.state()
        self.player_foes, self.guard_summary = set(), None
        route = self.guard_route(st, None)
        if route is None:
            log("flee drill: no guarded place to run to from here; recalling home")
            self.go_home()
            return
        t0 = time.monotonic()
        self._guard_run, self._flee_mark, self.drill = True, len(self.link.events), True
        self.red_flight_start()
        self.doing("flee", f"Flee drill: running to the guards at {route.goal[0]}", route.goal[0])
        log(f"flee drill from {tuple(self.link.pos(st)[:2])}")
        try:
            while True:
                blocked = self.guard_leg(st, None, set(), route, t0, "flee drill", 0)
                if blocked is not None:
                    log(f"flee drill: {blocked}; recalling home")
                    self.go_home()
                    return
                st = self.link.state()
        except Unsafe as e:                  # in_guards: there, "guards", home
            log(f"flee drill done: {e}")
        finally:
            self._guard_run, self.drill = False, False
            self.red_flight_end()

    def in_guards(self, worst, swung, why, t0, confirmed: bool, extra: dict | None = None):
        """At a guarded place after a flight: say "guards" (the guards come for a criminal or murderer near us), then
        the recall home (user 2026-11-02: "when our character reaches a guard zone he should say 'guards' and then
        recall home"; until then the run stopped there). A `guard_flight` job event, then recall_out (its landing: a
        `pk_escape` juncture, Unsafe); a recall that fails leaves us there: a `pk_escape` juncture, Unsafe. A flee
        drill (flee_drill): a `flee_drill` job event and the plain recall home (go_home), no juncture. `extra`: more
        event data (guard_leg: the route, the recall casts made on the way)."""
        self._guard_run = False              # there: the recall's state reads don't look for the 500112 again
        st = self.link.state()
        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        pos = self.link.pos(st)
        near = [t for t in a.threats if t.player and t.hostile and 0 <= t.distance <= guards.ATTACKER_NEAR]
        self.link.act(actions.say_unicode("guards"))
        log(f"in the guards at {tuple(pos[:2])}: said \"guards\""
            + (f" ({near[0].name or f'0x{near[0].serial:08X}'} {near[0].distance} tiles off)" if near else ""))
        data = {"method": "guards", "recall_failure": why, "to": list(pos[:2]), "confirmed": confirmed,
                "flight_s": round(time.monotonic() - t0, 2), "called_guards": True, "near": bool(near),
                "threat": worst.to_dict() if worst else None,
                "attackers": self.attacker_list(swung), **(extra or {})}
        if self.drill:
            self.memory.job_event(self.JOB, "flee_drill", data, **self._where(st))
            self.go_home()
            raise Unsafe(f"in the guards at {tuple(pos[:2])} after {data['flight_s']} s; recalled home")
        self.memory.job_event(self.JOB, "guard_flight", data, **self._where(st))
        fail = self.recall_out(st, a, worst, swung, pk=True, why=f"in the guards at {tuple(pos[:2])}")
        summary = self.post_threat(st, a, worst, swung, "guards")
        self.memory.juncture(self.JOB, "pk_escape",
                             f"Fled into the guards from {summary} ({data['flight_s']} s); the recall home failed "
                             f"({fail}); stopped there", "urgent", {**data, "recall_home": fail})
        raise Unsafe(f"threat: {summary}; fled into the guards at {tuple(pos[:2])}; recall home failed: {fail}")

    def attacker_list(self, swung) -> list:
        """The junctures' and job events' `attackers`: those swinging or casting at us
        (swung) and the ones creature_hit blamed for the damage in this check (hit_by),
        so the list matches its "N creatures attacking" (juncture 222 had [] for 2)."""
        return [f"0x{s:08X}" for s in dict.fromkeys([*swung, *self.hit_by])]

    def post_threat(self, st, a, worst, swung, action, why=None, extra=None, what=None) -> str:
        """The urgent `threat` juncture + `flee` job event (`extra` merged into its
        data, e.g. the monster_hit episode as `hit`); returns the summary (`what` when no
        mobile names the threat). `data.threat` is the threat the summary names: a red
        found by Tracking is out of view, so it isn't in the assessment's `threats`
        (juncture 508, 2026-10-07). A target cursor still up is cancelled (drop_cursor): an
        escape walks off, a stop leaves."""
        self.drop_cursor()
        if worst is not None:
            summary = (f"{worst.kind} {worst.name or f'0x{worst.serial:08X}'} at {worst.distance} tiles "
                       f"(ETA {worst.eta_s:.1f} s)")
        elif swung:
            summary = "attacked by " + ", ".join(f"0x{s:08X}" for s in swung)
        else:
            summary = what or "taking damage"
        data = {**a.to_dict(), "threat": worst.to_dict() if worst else None, "action": action,
                "attackers": self.attacker_list(swung), **(extra or {})}
        if why:
            data["why"] = why
        what = "escaping" if action == "escape" else "stopping"
        self.memory.juncture(self.JOB, "threat", f"Threat: {summary}; {what}" + (f" ({why})" if why else ""),
                             "urgent", data)
        self.memory.job_event(self.JOB, "flee", data, **self._where(st))
        return summary

    def threat_stop(self, st, a, worst, swung, cls, why=None, what=None):
        """Stop on a threat: the `threat` juncture (post_threat), then `cls`. A death inside the escape
        (escape.escape ends with 'dead', no threat check after it) is recorded first (live 2026-10-09
        witcher_193: six disturbed casts, dead, and no `death` event: the jobs page said 0 deaths to PKs)."""
        if threats.is_dead(self.link.state()):
            self.record_death(self.link.last, "ghost body (died while escaping)")
        summary = self.post_threat(st, a, worst, swung, "abort", why, what=what)
        raise cls(f"threat: {summary}" + (f" ({why})" if why else "") + "; stopping")

    def check_ledger(self, st):
        """ledger.py over every state read: unexplained pack losses are
        reported as suspected theft (the loop carries on); death stops. The theft
        event carries `carried`: the logs and boards in the pack just before the
        loss (the ledger's previous snapshot), so a theft's share of the load is known."""
        before = self.ledger.items
        d = self.ledger.observe(st)
        if d.death:
            self.died(st, d.death_reason or "pack emptied")
        if d.theft_suspected:
            lost = d.unexplained_losses
            n = sum(e.get("amount") or 1 for e in lost)
            what = ", ".join(sorted({e.get("wood") or f"0x{e['graphic']:04X}" for e in lost}))
            carried = None if before is None else {
                k: sum(r["amount"] for r in before.values() if r["graphic"] in g) for k, g in self.CARRIED.items()}
            self.memory.juncture(self.JOB, "theft_suspected", f"{n} item(s) left the pack unexplained: {what}",
                                 "attention", d.to_dict())
            self.memory.job_event(self.JOB, "theft", {"amount": n, "items": lost, "carried": carried},
                                  **self._where(st))
            log(f"pack lost {n} item(s) without a cause ({what}); suspected theft, carrying on")

    # ------------------------------------------------------------ thieves
    def check_pouches(self, st):
        """pouch.PopWatch over every state read (docs/PLAN.md "Keep thieves off the logs").
        Our own pouch going off (we double-clicked it to open it, unpack) costs a hit: that
        drop is acknowledged (threats.Watch.acknowledge, the HP guard's start_hits) on every
        read for pouch.OWN_POP_S after our click or its signals. A pouch of ours going off (hue 38 ->
        0) that we never clicked is a thief at our logs (pouch.thief_pops: an explosion or its
        sound near us alone is someone else's pouch): pouch_alarm. Counts this trip's spent
        pouches (pouches_used)."""
        ev, ts = self.link.events, self.link.event_t
        new = [(t, e) for t, e in zip(ts[self._pop_scan:], ev[self._pop_scan:])
               if t is None or t >= self._pop_since]
        self._pop_scan = len(ev)
        try:
            pack = self.backpack(st)
        except Abort:
            pack = None
        pos = st["movement"]["pos"]
        pops = self.pops.observe(st["world"], pack, tuple(pos[:2]) if pos else None, new, time.time())
        self.pouches_used += sum(1 for p in pops if p["signal"] == "hue")
        if any(p["own"] for p in pops):
            self._own_pop_until = time.monotonic() + pouch.OWN_POP_S
        if time.monotonic() < self._own_pop_until:
            hits = (st["world"].get("self") or {}).get("hits")
            self.watch.acknowledge(hits=hits)
            if hits is not None and self.start_hits is not None and hits < self.start_hits:
                log(f"our trapped pouch took {self.start_hits - hits} hit(s); not an attack")
                self.start_hits = hits
        alarm = pouch.thief_pops(pops)
        if alarm and not self._guard_run:
            self.pouch_alarm(st, alarm)

    def pouch_alarm(self, st, pops):
        """A trapped pouch in our pack went off without our double-click: a thief snooped
        it (docs/NOTES.md "A trapped pouch popped by its owner": the explosion shows on us).
        Leave like for a red (thief_out), naming the nearest player within STEAL_GUARD tiles
        as the suspect (a snoop needs 1 tile; none in view: a hidden thief)."""
        a = self.last_threats or self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        near = sorted((t for t in a.threats if t.player and 0 <= t.distance <= STEAL_GUARD),
                      key=lambda t: t.distance)
        worst = near[0] if near else None
        sig = ", ".join(sorted({p["signal"] for p in pops}))
        who = (f"{worst.name or f'0x{worst.serial:08X}'} at {worst.distance} tiles" if worst
               else f"nobody within {STEAL_GUARD} tiles in view (hidden?)")
        self.thief_out(st, a, worst, "pouch_pop", f"trapped pouch went off without our double-click ({sig}); {who}",
                       {"signals": pops})

    def thief_near(self, st, a, step: bool = True):
        """Players within STEAL_GUARD tiles while harvesting (threats `thief`; THREATS.md §7 T3:
        thieves look blue until the steal, which needs 1 tile). One we already stepped away
        from this trip closing in again: recall (thief_out). Anyone else: KeepAway, which
        harvest_trip answers with keep_away. During a speech hold (`step` False) nothing is
        sent for a newcomer: the overseer has the speaker."""
        back = [t for t in a.thieves if t.serial in self.suspects]
        if back:
            t = back[0]
            self.thief_out(st, a, t, "closed_again", f"suspected thief {t.name or f'0x{t.serial:08X}'} "
                                                     f"closed to {t.distance} tiles again")
        if step:
            raise KeepAway(a.thieves)

    def thief_out(self, st, a, worst, trigger: str, why: str, extra: dict | None = None):
        """Leave a thief at our logs: away from home with a recall book, recall home by its home
        rune (recall_out: the threat + pk_escape junctures), else stop where we are (Unsafe).
        With a suspect in view: one standing cast; if it doesn't land, run from him and cast
        between runs (run_and_recall, players), as player_escape does (user 2026-10-10: the blue
        gorilkaenjoyer closed to 2 tiles again at witcher_105, attacked 0.6 s into the recall, and
        disturbed five standing casts in 9 s: Dan died). Either way a `thief` job event (trigger
        'pouch_pop' or 'closed_again', action 'recall' or 'abort') keeps the spot out of
        `lumber plan` for THIEF_COOLDOWN_S (lumber_opt; THREATS.md §7 T3/T4)."""
        recall = self.afield and self.recall_book is not None
        self.guard_summary = None
        data = {"trigger": trigger, "action": "recall" if recall else "abort", "why": why,
                "suspect": worst.to_dict() if worst else None, "trip": self.trip_n,
                "spot": self.k["spot"]["id"], **(extra or {})}
        self.memory.job_event(self.JOB, "thief", data, **self._where(st))
        self.stats["thief"] = trigger
        log(f"THIEF: {why}")
        what = None if worst else "a thief at our trapped pouch"
        if recall:
            fail = self.recall_out(st, a, worst, {}, why=why, what=what, attempts=1 if worst else None)
            st = self.link.state()
            a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
            if worst is not None and not a.dead:
                log(f"{fail}; running from {self.threat_name(worst)} before the next cast")
                self.player_foes = {worst.serial}
                self.drop_cursor()
                fail = self.run_and_recall(st, a, worst, {}, why, players=True) or "died while running from a thief"
            why = f"{why}; {fail}"
        self.threat_stop(st, a, worst, {}, Unsafe, why, what=what)

    def keep_away(self, e: KeepAway):
        """Step out of the suspects' reach (THREATS.md §7 T3): after a player's reaction time
        (the 'read' pause, which still watches for threats), walk to a tile at least
        KEEP_AWAY_TILES from each of them, then carry on harvesting at a stand out of their
        reach (out_of_reach: they stay in self.danger for the trip, and routes bend around
        them). One step beats the 5 s steal cooldown where a 2 s recall would still leave
        them in reach. An attention `thief_near` juncture and a `thief` job event (action
        'keep_away') name them. Still in steal range after the walk (they followed): recall."""
        st = self.link.state()
        mobs = st["world"]["mobiles"]
        self.drop_cursor()
        here = tuple(self.link.pos(st)[:2])
        centers = []
        for t in e.suspects:
            self.suspects[t.serial] = t.name
            m = mobs.get(f"0x{t.serial:08X}") or {}
            if m.get("x") is not None:
                centers.append((m["x"], m["y"]))
                zone = ((m["x"], m["y"]), KEEP_AWAY_TILES)
                self.danger[t.serial] = zone
                self.mover.danger[("thief", t.serial)] = zone
        names = ", ".join(f"{t.kind} {t.name or f'0x{t.serial:08X}'} at {t.distance} tiles" for t in e.suspects)
        data = {"trigger": "near", "action": "keep_away", "suspects": [t.to_dict() for t in e.suspects],
                "from": list(here), "trip": self.trip_n, "spot": self.k["spot"]["id"]}
        self.memory.job_event(self.JOB, "thief", data, **self._where(st))
        self.memory.juncture(self.JOB, "thief_near", f"Suspected thief while harvesting: {names}; stepping away",
                             "attention", data)
        self.stats["keep_aways"] = self.stats.get("keep_aways", 0) + 1
        log(f"KEEP AWAY: {names}; stepping out of reach")
        self.mode = "escape"
        try:
            self.doing("escape", f"Stepping away from {e}", here)
            self.human.wait("read")
            if centers:
                self.mover.walk_to(None, 0, "away from a suspected thief", max_moves=KEEP_AWAY_MOVES,
                                   goal_fn=nav.beyond(centers, KEEP_AWAY_TILES - 1))
        finally:
            self.mode = "work"
        st = self.link.state()
        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        self.last_threats = a
        back = [t for t in a.thieves if t.serial in self.suspects]
        if back:
            self.thief_out(st, a, back[0], "closed_again", f"suspected thief {back[0].name or f'0x{back[0].serial:08X}'} "
                                                          f"followed to {back[0].distance} tiles")
        log(f"stepped away to {tuple(self.link.pos(st)[:2])}; carrying on")

    def check_staff(self, st):
        """Staff checks hand control to the overseer (docs/PLAN.md): ordinary speech holds nothing, while
        a staff mark / known staff name in view holds in work mode (staff_hold), and any line from a sighted
        staff member or a speech-detected AFK check (known staff name, AFK-check question / spin request, GM
        body, staff marks) raises gm_suspected + audible alarm + urgent staff_speech in any mode and holds in
        work mode."""
        if self.mode == "work" and self.pending_staff:
            who, self.pending_staff = self.pending_staff, []
            self.staff_hold(who, st)
            return
        said = self.staff_said(st)
        if said:
            if self.mode == "work":
                self.staff_hold(said, st)
            else:
                self.pending_staff += said

    def staff_said(self, st) -> list[dict]:
        """Lines said by a staff member sighted this run (SpeechGuard.sighted), or any speaker whose line
        matches a staff check (speech_guard.staff_check_speech: known staff name, AFK-check question / spin
        request, GM body, staff marks). Each raises gm_suspected + audible alarm if not open, remembers the
        speaker for follow-up lines, and posts an urgent `staff_speech` juncture (forwarded urgently to
        Telegram) and job event."""
        said = []
        for w in self.speech.scan(st["world"], self.link.events, self.link.event_t):
            if w["serial"] in self.speech.sighted or staff_check_speech(w):
                self.speech.sighted.add(w["serial"])
                said.append(w)
        if said:
            self.suspect_staff(said, st)
        for w in said:
            name = w["label"] or w["name"] or w["serial"]
            log(f"STAFF SAID: {name}: {w['text']!r}")
            data = {"task": self.JOB, "trip": self.trip_n, "holding": self.holding, "speaker": w, **self._where(st)}
            self.memory.juncture(self.JOB, "staff_speech", f"{name} said {w['text']!r}"[:300], "urgent", data)
            self.memory.job_event(self.JOB, "staff_speech", data, **self._where(st))
        return said

    def staff_in_view(self, st):
        """Mobiles with staff marks come into view (SpeechGuard.sightings): a `staff_sighting`
        job event on each one's first sighting this run, and gm_suspected with the staff
        alarm at once (suspect_staff: one per open alarm) whatever the mode. They are
        held for in work mode (check_staff -> staff_hold)."""
        seen = self.speech.sightings(st["world"])
        for w in seen:
            log(f"STAFF IN VIEW: {w['label'] or w['name'] or w['serial']} (body {w['body']}, hue {w['hue']}, "
                f"at {w['x']},{w['y']})")
            if w.pop("first"):
                self.memory.job_event(self.JOB, "staff_sighting", {**w, "trip": self.trip_n, "mode": self.mode},
                                      **self._where(st))
        if seen:
            self.suspect_staff(seen, st)
        return seen

    def staff_hold(self, who, st):
        """Send nothing while staff may be watching (user decision 2026-12-14). `who` are the sightings
        (staff_in_view: gm_suspected and the staff alarm are already up). The overseer gets an urgent
        `speech_nearby` hold, and a `staff_speech` juncture for every line a staff member says (staff_said): it
        answers and does what he asks (ctl allows `act say` and `single_click` while a task holds; it stops the
        task when complying takes more). Silent for STAFF_SILENT_S since the hold began: the hold ends by itself
        (`staff_silent`) and the trip ends at home with the boards stored, the run with it (staff_wait). Once he
        has spoken the hold lasts until the overseer's all-clear (acks `speech_nearby`): with gm_suspected still
        open the trip ends at home the same way; after the user's ack it resumes in place. Threats and death still
        end the job. At the end a `speech_clear` job event keeps the lines and how the hold ended."""
        first = who[0]
        name = first["label"] or first["name"] or first["serial"]
        log(f"STAFF HOLD: {name} {what(first)}; pausing for the overseer")
        resume = self._intent
        spoke = any(w.get("type") != "sighting" for w in who)
        self.doing("speech", f"Paused: {name} {what(first)} (possible staff); waiting for the overseer")
        data = {"hold": True, "task": self.JOB, "trip": self.trip_n, "speakers": who, **self._where(st)}
        summary = (f"{name} {what(first)} nearby; harvesting paused until the all-clear (ack)"
                   + ("" if spoke else f", home if silent {STAFF_SILENT_S:.0f} s"))[:300]
        jid = self.memory.juncture(self.JOB, "speech_nearby", summary, "urgent", data)
        self.memory.job_event(self.JOB, "speech_hold", data, **self._where(st))
        if not self.suspect_staff(who, st):
            alert(not self.args.quiet)
        t0, heard, lines = time.monotonic(), {w["serial"] for w in who}, list(who)
        silent = False
        gms = set()                                  # gm_suspected juncture ids seen open during the hold
        self.holding = True
        try:
            said0 = self.staff_said(st)
            if said0:
                lines += said0
                spoke = True
            while True:
                gms.update(alerts.open_gm(self.memory))
                self.pause(SPEECH_POLL_S, "speech_hold")   # threats + ledger (look, escape=False) meanwhile
                st = self.link.last                         # the pause's last read
                seen = self.staff_in_view(st)
                said = self.staff_said(st)
                heard.update(w["serial"] for w in seen)
                lines += seen + said
                spoke = spoke or bool(said)
                alerts.staff_alarm_due(self.memory, not self.args.quiet)
                j = self.memory.junctures(after_id=jid - 1, limit=1)
                if j and j[0]["acked_t"] is not None:
                    if not alerts.open_gm(self.memory):
                        break
                    # the overseer has dealt with the speaker; the staff alarm waits for the user: wait at home
                    self.staff_wait = True
                    break
                if not spoke and time.monotonic() - t0 >= STAFF_SILENT_S:
                    # nobody to answer: don't stand in front of a GM; home, store, end the run
                    silent = self.staff_wait = True
                    self.memory.juncture_ack(jid)
                    break
        finally:
            self.holding = False
        waited = time.monotonic() - t0
        self.deadline += waited                      # the pause isn't the job's time
        gm = [{"id": g["id"], "source": g["source"], "summary": g["summary"]}
              for g in self.memory.junctures(after_id=min(gms) - 1, limit=max(gms) - min(gms) + 1)
              if g["id"] in gms] if gms else []
        self.memory.job_event(self.JOB, "speech_clear",
                              {"juncture": jid, "waited_s": round(waited, 1), "gm_suspected": gm, "lines": lines,
                               "staff_spoke": spoke, "staff_silent": silent, "staff_wait": self.staff_wait},
                              **self._where(st))
        self.speech.clear(heard)
        self.stats["speech_holds"] = self.stats.get("speech_holds", 0) + 1
        self.stats["speech_wait_s"] = self.stats.get("speech_wait_s", 0.0) + waited
        if silent:
            log(f"{name} said nothing for {STAFF_SILENT_S:.0f} s: ending the trip at home and the run with it")
        elif self.staff_wait:
            log(f"all-clear after {waited:.0f} s with gm_suspected {alerts.open_gm(self.memory)} still open: "
                f"ending the trip at home to wait for the user's ack")
        else:
            log(f"all-clear after {waited:.0f} s; resuming")
        self.human.wait("read")
        if resume is not None:
            self.doing(*resume)

    def suspect_staff(self, who, st) -> bool:
        """Raise gm_suspected (urgent, staff alarm) for speakers with staff hints,
        unless one is already open. True when one is open afterwards."""
        hinted = [w for w in who if staff_hints(w)]
        if hinted and not alerts.open_gm(self.memory):
            w = hinted[0]
            name = w["label"] or w["name"] or w["serial"]
            log(f"POSSIBLE STAFF: {name} ({', '.join(staff_hints(w))}); staff alarm")
            alerts.post_gm(self.memory, self.JOB, f"{name}: {', '.join(staff_hints(w))}",
                           {"task": self.JOB, "trip": self.trip_n, "speakers": hinted, **self._where(st)},
                           not self.args.quiet)
        return bool(alerts.open_gm(self.memory))

    def died(self, st, reason):
        """A death: record_death, then stop (Unsafe)."""
        cause = self.record_death(st, reason)
        raise Unsafe(f"died ({cause}): {reason}")

    def record_death(self, st, reason) -> str:
        """The `death` juncture and job event with its cause, once a run (the jobs page counts deaths from
        these). Whoever hit us within DEATH_BLAME_S says it (`attacked`: a player among them "pk", else
        "mob"; live 2026-10-08 a gloomwood hunter's arrows killed Dan and an unlabelled grey body at 18
        tiles made it "pk"); with no hit blamed, a hostile player in view still makes it "pk"."""
        a = self.last_threats
        now = time.time()
        for t in self.attacked_by_players(st, a, "killed us"):   # "… is attacking you!" heard inside the escape
            self.attacked[t.serial] = (now, True)
        recent = [p for t, p in self.attacked.values() if now - t <= DEATH_BLAME_S]
        players = [t for t in (a.threats if a else []) if t.hostile and t.player]
        cause = ("pk" if any(recent) else "mob" if recent else
                 "pk" if players else "mob" if a and a.under_attack else "unknown")
        if self.death_recorded:
            return cause
        self.death_recorded = True
        data = {"reason": reason, "cause": cause, "threats": a.to_dict() if a else None}
        self.memory.juncture(self.JOB, "death", f"Died ({cause}): {reason}", "urgent", data)
        self.memory.job_event(self.JOB, "death", data, **self._where(st))
        return cause

    def state(self):
        st = self.link.state()
        self.check_guards(st)
        return st

    # ------------------------------------------------------------ world lookups
    def self_serial(self, st) -> int:
        return st["movement"]["self_serial"]

    def item(self, st, serial):
        return st["world"]["items"].get(f"0x{serial:08X}")

    def backpack(self, st) -> int:
        me = self.self_serial(st)
        for key, it in st["world"]["items"].items():
            if it.get("layer") == LAYER_BACKPACK and it.get("container") is not None \
                    and serial_of(it["container"]) == me:
                return serial_of(key)
        raise Abort("backpack not known to the world model")

    def in_pack(self, st, graphics, top: bool = False):
        """[(serial, item)] of `graphics` in the backpack at any depth (logs in the trapped
        pouch are carried), or only lying directly in it (`top`)."""
        pack = self.backpack(st)
        inside = ledger_mod.pack_items(st, pack)
        return [(serial_of(k), it) for k, it in st["world"]["items"].items()
                if it.get("graphic") in graphics and it.get("container") is not None
                and (serial_of(it["container"]) == pack if top else serial_of(k) in inside)]

    def count(self, st, graphics) -> int:
        return sum(it.get("amount") or 1 for _, it in self.in_pack(st, graphics))

    def log_pouch(self, st) -> int | None:
        """The live trapped pouch for the wood: the one already holding some (one pouch a
        trip), else the shallowest; None without one."""
        pack = self.backpack(st)
        held = pouch.holding(st["world"], pack, self.POUCHED)
        live = held or pouch.live(st["world"], pack)
        return live[0] if live else None

    def held(self, st, container, graphics) -> int:
        return sum(it.get("amount") or 1 for _, it in pouch.contents(st["world"], container, graphics))

    def hatchet(self, st, want=None) -> int:
        """The hatchet with the best tool bonus by its material (lumber_opt.hatchet_kind: the hue;
        the shelf hands out GM coloured ones, user 2026-10-05), worn first among equals, else the
        shallowest in the backpack or in a bag in it (any depth); with `want`
        (lumber_opt.parse_hatchet_spec, --hatchet) only one of that material and quality.
        use_hatchet opens the bags on the way like a player."""
        me, pack, items = self.self_serial(st), self.backpack(st), st["world"]["items"]
        best = None
        for key, it in items.items():
            if it.get("graphic") in HATCHETS and it.get("container") is not None:
                kind = lumber_opt.hatchet_kind(it, self.hatchets)
                if want is not None and not lumber_opt.matches(kind, want):
                    continue
                depth = pack_depth(items, serial_of(it["container"]), me, pack)
                rank = (-kind["tool_bonus"], depth)
                if depth is not None and (best is None or rank < best[0]):
                    best = (rank, serial_of(key))
        if best is None:
            what = "hatchet" if want is None else "+".join(w for w in want if w) + " hatchet"
            raise Abort(f"no {what} worn, in the backpack or in a bag in it")
        return best[1]

    def carried_hatchets(self, st) -> list:
        """[(serial, item, depth)] of the hatchets we wear or carry (any bag depth) that the run may use
        (--hatchet), as hatchet() would pick from."""
        me, pack, items = self.self_serial(st), self.backpack(st), st["world"]["items"]
        out = []
        for key, it in items.items():
            if it.get("graphic") in HATCHETS and it.get("container") is not None:
                if self.want_hatchet is not None and not lumber_opt.matches(
                        lumber_opt.hatchet_kind(it, self.hatchets), self.want_hatchet):
                    continue
                depth = pack_depth(items, serial_of(it["container"]), me, pack)
                if depth is not None:
                    out.append((serial_of(key), it, depth))
        return out

    def hatchet_uses(self, st, only=None) -> dict:
        """{serial: (uses, how)} for each carried hatchet (only those in `only`, when given): a single click
        on it (worn or in the backpack itself, where a player sees it) brings the server's "(N uses
        remaining)" label ('label'); else the newest such label on record ('seen'), else its kind's full
        uses ('assumed': the shelf hands out full ones)."""
        out = {}
        for serial, it, depth in self.carried_hatchets(st):
            if only is not None and serial not in only:
                continue
            n, how = None, None
            if depth <= 1:
                mark = len(self.link.events)
                self.human.wait("use")
                self.link.act(actions.single_click(serial))

                def label(_s, serial=serial, mark=mark):
                    return any(e.get("ev") == "speech_heard" and e.get("serial") == serial
                               and USES_LABEL.search(e.get("text") or "") for e in self.link.events[mark:])
                if self.link.wait(label, HATCHET_LABEL_WAIT_S) is not None:
                    e = next(e for e in reversed(self.link.events[mark:]) if e.get("ev") == "speech_heard"
                             and e.get("serial") == serial and USES_LABEL.search(e.get("text") or ""))
                    n, how = int(USES_LABEL.search(e["text"])[1]), "label"
            if n is None and (seen := self.memory.uses_seen(serial)) is not None:
                n, how = seen["n"], "seen"
            if n is None:
                n, how = lumber_opt.hatchet_kind(it, self.hatchets)["uses"], "assumed"
            out[serial] = (n, how)
        return out

    @staticmethod
    def uses_needed(logs: int) -> int:
        """Hatchet uses `logs` more logs may take at the fewest logs per successful chop (HATCHET_LOGS_MIN)."""
        return math.ceil(max(0, logs) / HATCHET_LOGS_MIN)

    def hatchets_ready(self, at_home: bool):
        """Before a trip, at home (user, 2026-10-08): the hatchets we carry hold the uses the trip's quota
        may take (uses_needed). Short and at home: first the house chest's hatchets (hatchets_from_chest),
        then more from the house's shelf (user 2026-10-31): every carried hatchet goes into the chest, so
        the shelf's Resupply hands out the loadout's hatchets again, and the chest's best come back out
        while still short. Each round must gain uses, else it stops (live 2026-10-31,
        lumber-20261031-220115-8cb4: a 2000-use quota, fresh hatchets of 1875 and a one-hatchet loadout;
        swapping full for full without taking the parked one back emptied the shelf into the chest). Still
        short: an attention `low_supplies` juncture (item 'hatchet uses') and the trip goes on (a hatchet
        that breaks hands the chopping to the next one); none at all: Abort, no trip. The trip row's
        `hatchets`."""
        need = self.uses_needed(self.args.logs_per_trip)
        uses = self.hatchet_uses(self.state())
        rec = {"need": need, "uses": {f"0x{s:08X}": n for s, (n, _) in uses.items()},
               "how": {f"0x{s:08X}": how for s, (_, how) in uses.items()}, "swapped": [], "from_chest": []}

        def total():
            return sum(n for n, _ in uses.values())

        def from_chest():
            rec["from_chest"] += self.hatchets_from_chest(need, uses)
            rec["uses"].update({f"0x{s:08X}": n for s, (n, _) in uses.items()})
            rec["how"].update({f"0x{s:08X}": how for s, (_, how) in uses.items()})

        if total() < need and at_home:
            from_chest()
        while total() < need and at_home and uses and self.args.resupply != "off":
            had, st = total(), self.link.state()
            log(f"hatchets: {had} uses for the {need} the trip may take; "
                f"{len(uses)} hatchet(s) into the chest for the loadout's from the shelf")
            self.to_chest([(s, self.item(st, s) or {}) for s in uses], "hatchet")
            rec["swapped"] += [{"serial": f"0x{s:08X}", "uses": n} for s, (n, _) in uses.items()]
            self.resupply_here("home")
            uses = self.hatchet_uses(self.state())
            from_chest()
            if total() <= had:                          # the shelf gave none, or none better than the one put away
                break
        have = sum(n for n, _ in uses.values())
        rec["have"] = have
        if at_home:
            self.hatchets_out = have < need
        self.pre_stats["hatchets"] = rec
        if have >= need:
            log(f"hatchets: {have} uses carried for the {need} the trip may take "
                f"({', '.join(f'0x{s:08X} {n} ({how})' for s, (n, how) in uses.items())})")
            return
        how = "stock GM hatchets on the shelf, or raise the loadout's hatchet count"
        if have <= 0:
            self.memory.juncture(self.JOB, "low_supplies", "No hatchet carried, none on the shelf or in the chest: "
                                 "no trip", "attention", {"item": "hatchet uses", "have": 0, "need": need,
                                                          "trip": self.trip_n, "how": how})
            raise Abort("no hatchet carried, and none on the shelf or in the chest: no trip")
        log(f"hatchets: only {have} uses carried for the {need} the trip may take; going anyway")
        self.memory.juncture(self.JOB, "low_supplies", f"Hatchets hold {have} uses, the trip may take {need}: "
                             "it goes on, and stops when the last one breaks", "attention",
                             {"item": "hatchet uses", "have": have, "need": need, "trip": self.trip_n, "how": how})

    def hatchets_from_chest(self, need: int, uses: dict) -> list:
        """The house chest's hatchets (--hatchet's kind) into the pack, the most uses first (the newest
        "(N uses remaining)" label on record, else the kind's full uses), one at a time, each read by a
        click once carried, until the carried ones (`uses`, updated in place) hold `need` or the chest has
        none left. Returns [{serial, uses}] taken."""
        chest, where = home_mod.chest_serial(self.home), tuple(self.home["chest"]["pos"][:2])
        name = self.home["chest"].get("name") or "chest"
        if self.wait_for(lambda s: self.item(s, chest) is not None, 3.0) is None:
            log(f"hatchets: the {name} isn't in view; none taken from it")
            return []
        if cheb(self.link.pos(self.link.state()), where) > CHEST_REACH:
            self.mover.walk_to(lambda: where, 1, f"to the {name}")
        self.open_for((chest, True))
        taken, tried = [], set()
        while sum(n for n, _ in uses.values()) < need:
            st = self.link.state()
            spares = []
            for key, it in st["world"]["items"].items():
                s = serial_of(key)
                if it.get("graphic") not in HATCHETS or s in tried or serial_of(it.get("container") or "0") != chest:
                    continue
                kind = lumber_opt.hatchet_kind(it, self.hatchets)
                if self.want_hatchet is not None and not lumber_opt.matches(kind, self.want_hatchet):
                    continue
                seen = self.memory.uses_seen(s)
                spares.append((seen["n"] if seen is not None else kind["uses"], s))
            if not spares:
                break
            est, s = max(spares)
            tried.add(s)
            pack = self.backpack(st)
            log(f"hatchets: {sum(n for n, _ in uses.values())} uses for the {need} the trip may take: "
                f"0x{s:08X} (~{est} uses) out of the {name}")
            self.human.wait("use")
            self.link.act(actions.lift(s, 1))
            self.human.wait("drag")
            self.link.act(actions.drop(s, DROP_AUTO, DROP_AUTO, 0, 0, pack))
            if self.wait_for(lambda st2: s in ledger_mod.pack_items(st2, pack), 4.0) is None:
                log(f"hatchets: 0x{s:08X} did not come into the backpack")
                continue
            uses.update(self.hatchet_uses(self.state(), only={s}))
            taken.append({"serial": f"0x{s:08X}", "uses": uses.get(s, (est,))[0]})
        return taken

    def snapshot(self, st) -> dict:
        """Who works this trip and with what (lumber_opt.character): the optimizer
        rescales each trip's chopping to the skill and tool bonus of the day."""
        ch = lumber_opt.character(st["world"], self.self_serial(st), self.hatchets)
        try:
            serial = f"0x{self.hatchet(st, self.want_hatchet):08X}"
        except Abort:
            serial = None
        return {"character": {"serial": ch["serial"], "name": ch["name"]}, "skill": ch["skill"],
                "mounted": ch["mounted"], "buffs": ch["buffs"],
                "hatchet": next((h for h in ch["hatchets"] if h["serial"] == serial), None)}

    # ------------------------------------------------------------ event scans
    def since(self, mark):
        return self.link.events[mark:]

    def heard(self, mark, text=None, cliloc=None):
        for ev in self.since(mark):
            if text is not None and ev.get("ev") == "speech_heard" and ev.get("text") == text:
                return ev
            if cliloc is not None and ev.get("ev") == "cliloc" and ev.get("cliloc") == cliloc:
                return ev
        return None

    def gump(self, mark, gump_id):
        for ev in self.since(mark):
            if ev.get("ev") == "gump_open" and ev.get("gump_id") == gump_id:
                return ev
        return None

    def real_captcha(self, mark):
        """The real captcha: lumber.json's gump id with the text entry and a
        reply button besides Guide (the submit id is random per captcha).
        Decoys (same words, no buttons) never match."""
        cap = self.k["captcha"]
        for i, ev in enumerate(self.since(mark)):
            if ev.get("ev") == "gump_open" and ev.get("gump_id") == h(cap["gump_id"]):
                lay = parse_layout(ev.get("layout", ""))
                if cap["answer_entry_id"] in lay["entries"] \
                        and any(b != cap["guide_button"] for b in lay["buttons"]):
                    return mark + i
        return None

    def cursor(self, mark):
        for ev in self.since(mark):
            if ev.get("ev") == "target":
                return ev
        return None

    # ------------------------------------------------------------ captcha
    def captcha_handoff(self, idx):
        """Who answers is the memory store's captcha mode (Memory.captcha_mode,
        toggled in the viz header), read when the captcha opens and on every
        poll while waiting.

        human (the default): pause + beep until a solve is observed in the client.
        auto: captcha_auto answers from the layout. Unreadable layouts and
        repeated strikes fall back to the human wait; switching to auto during
        the wait hands the newest captcha to the solver."""
        cap = self.k["captcha"]
        self.stats["captchas"] = self.stats.get("captchas", 0) + 1
        t0 = time.monotonic()
        resume = self._intent
        auto_failed = False
        if self.memory.captcha_mode() == "auto":
            if self.captcha_auto(idx):
                self.captcha_done(t0, resume, "auto")
                return
            auto_failed = True
        why = "auto-solve did not answer it" if auto_failed else "captcha mode: human"
        log(f"CAPTCHA up: agent paused, waiting for the solve in the client ({why})")
        paused = "Captcha up — paused until it is solved"
        self.doing("captcha", paused)
        jid = self.memory.juncture(self.JOB, "captcha", f"Captcha up; agent paused until solved ({why})",
                                   "urgent", {"trip": self.trip_n, "mode": "auto" if auto_failed else "human"})
        alert(not self.args.quiet)
        next_beep = t0 + self.args.captcha_beep_s
        while True:
            self.link.state()
            if self.heard(idx, text=cap["ok_text"]):
                self.memory.juncture_ack(jid)          # solved; nothing left for the overseer
                self.captcha_done(t0, resume, "human")
                return
            if not auto_failed and self.memory.captcha_mode() == "auto":
                log("captcha mode switched to auto while waiting")
                if self.captcha_auto(self.last_real_captcha(idx)):
                    self.memory.juncture_ack(jid)
                    self.captcha_done(t0, resume, "auto")
                    return
                auto_failed = True
                self.doing("captcha", paused)
            now = time.monotonic()
            if now - t0 > self.args.captcha_timeout:
                raise Unsafe(f"captcha not solved within {self.args.captcha_timeout:.0f} s")
            if now >= next_beep:
                alert(not self.args.quiet)
                next_beep = now + self.args.captcha_beep_s
            self.pause(0.5, "captcha_wait")

    def captcha_done(self, t0, resume, how):
        waited = time.monotonic() - t0
        self.stats["captcha_wait_s"] = self.stats.get("captcha_wait_s", 0.0) + waited
        log(f"captcha solved in {waited:.0f} s ({how}); resuming")
        self.human.wait("read")
        if resume is not None:
            self.doing(*resume)

    def last_real_captcha(self, idx):
        """The newest real captcha at or after idx (a wrong answer re-opens one)."""
        while (nxt := self.real_captcha(idx + 1)) is not None:
            idx = nxt
        return idx

    def answered(self, idx):
        """A solve heard or a 0xB1 for the captcha at idx since it opened (the
        human may answer while the solver waits; never answer a gump twice)."""
        ev = self.link.events[idx]
        return self.heard(idx, text=self.k["captcha"]["ok_text"]) is not None or any(
            e.get("ev") == "gump_response" and e.get("serial") == ev.get("serial")
            and e.get("gump_id") == ev.get("gump_id") for e in self.since(idx + 1))

    def captcha_auto(self, idx) -> bool:
        """captcha.solve reads the digits from the gump layout (harness/captcha.py,
        ANTICHEAT.md §8.8) and the runner answers with the stock 0xB1 after a
        human-plausible delay. A wrong answer costs a strike (the server re-opens
        a fresh captcha). True once solved; False when the layout is unreadable,
        the strikes run out or the client answered first (the caller waits for
        the solve)."""
        cap = self.k["captcha"]
        strikes = 0
        while strikes <= self.args.captcha_max_strikes:
            ev = self.link.events[idx]
            digits = captcha.solve(ev.get("layout", ""))
            submit = captcha.submit_button(ev.get("layout", ""), cap["guide_button"])
            if digits is None or submit is None:
                log(f"captcha auto-solve gave up: "
                    f"{'no submit button' if submit is None else 'layout unreadable or a digit under the margin'}")
                return False
            self.doing("captcha", "Solving the captcha")
            self.human.wait("captcha")
            self.link.state()
            if self.answered(idx):
                log("captcha answered in the client meanwhile; not sending")
                return False
            mark = len(self.link.events)
            self.link.act(actions.gump_reply(ev["serial"], h(cap["gump_id"]), submit,
                                             ev.get("layout", ""), ev.get("lines") or [],
                                             texts={cap["answer_entry_id"]: digits}))
            log(f"captcha answered {digits!r} (auto-solved from the layout)")
            end = time.monotonic() + 12.0
            while time.monotonic() < end:
                self.link.state()
                if self.heard(mark, text=cap["ok_text"]):
                    return True
                nxt = self.real_captcha(mark)
                if nxt is not None:            # rejected: a fresh captcha opened
                    strikes += 1
                    log(f"captcha answer rejected (strike {strikes})")
                    idx = nxt
                    break
                self.pause(0.3, "captcha_wait")
            else:
                raise Unsafe("captcha answer got no server reply within 12 s")
        return False

    # ------------------------------------------------------------ using the hatchet
    def use_hatchet(self, kind: str = "use", hesitate: bool = True):
        """dclick the hatchet after a `kind` pause; returns the target-cursor event
        (captchas handled). A hatchet in the pack is reached like a player would: the
        containers on the way that the server hasn't opened yet are opened first,
        outermost first (agent_link.containers_to_open, ANTICHEAT.md closed containers).
        Outside the harvest cycle (`hesitate`) the human now and then hesitates: cancels
        the cursor (stock Esc packet) and uses the hatchet again. When the cursor comes,
        whether the hatchet is now in hand is noted for the trip row (hatchet_worn): the
        server equips a packed hatchet on the double-click, and every spell cast puts it
        back in the pack (LUMBER_LOOP.md §13, session 20261003_213125). That double-click
        brings no cursor (live 2026-11-20): once the hatchet is in hand, it is used again."""
        for attempt in range(2):
            self.human.wait(kind)
            st = self.state()
            hatchet = self.hatchet(st, self.want_hatchet)
            closed = containers_to_open(st["world"], hatchet)
            if closed:
                self.link.open_containers(closed, self.human)
            me = self.self_serial(st)
            packed = not in_hand(st["world"], hatchet, me)
            mark = self._dclick_hatchet(hatchet, me, packed)
            if packed and self.cursor(mark) is None and self.real_captcha(mark) is None \
                    and in_hand((self.link.last or st)["world"], hatchet, me):
                log("the hatchet went from the pack to the hand without a cursor; using it again")
                self.human.wait(kind)
                mark = self._dclick_hatchet(hatchet, me, False)
            cap = self.real_captcha(mark)
            if cap is not None:
                self.captcha_handoff(cap)
                return None
            cur = self.cursor(mark)
            if cur is not None:
                st = self.link.last or st
                self.hatchet_worn = in_hand(st["world"], hatchet, self.self_serial(st))
            if cur is None or attempt == 1 or not hesitate or not self.human.hesitate():
                return cur
            log("(hesitating: cancelling the cursor)")
            self.human.wait("aim")
            self.link.act(actions.target_cancel(cur["cursor_id"], cur["target_type"], cur["cursor_type"]))
        return None

    def _dclick_hatchet(self, hatchet: int, me: int, packed: bool) -> int:
        """One double-click of `hatchet`; the event mark its cursor or captcha comes after. From the pack (`packed`)
        the server may only equip it, with no cursor: the wait ends once it is in hand and no cursor followed within
        EQUIP_CURSOR_GRACE_S, so use_hatchet double-clicks again at once instead of after the 4 s wait."""
        mark = len(self.link.events)
        self._tool_sent = (mark, time.monotonic())     # a threat before its cursor comes: drop_cursor waits
        self.link.act(actions.dclick(hatchet))
        st = self.wait_for(lambda s: self.cursor(mark) or self.real_captcha(mark) is not None
                           or (packed and in_hand(s["world"], hatchet, me)), 4.0)
        if st is not None and self.cursor(mark) is None and self.real_captcha(mark) is None:
            self.wait_for(lambda s: self.cursor(mark) or self.real_captcha(mark) is not None, EQUIP_CURSOR_GRACE_S)
        self._tool_sent = None
        return mark

    # ------------------------------------------------------------ harvesting
    def outcome(self, mark):
        """The server's answer to an attempt since events[mark]: success (logs), fail
        (500495), depleted (500488/500493 not enough wood), nothing_near (Smart Harvest:
        "You do not see any harvestable resources nearby.", with "You cannot produce any
        wood from that." over our head: nothing within its reach has wood, move to the next
        stand), no_harvest ("Harvesting is not allowed in this area.": this stand is in a
        no-harvest area), lockout (travel lockout seconds); None while none came."""
        hv, lock = self.k["harvest"], self.k["travel_lockout"]
        for ev in self.since(mark):
            e = ev.get("ev")
            if e == "speech_heard":
                t = ev.get("text") or ""
                if t == hv["success_text"] or COLORED_CHOP.match(t):
                    return ("success", 0)
                if t in hv["nothing_near_texts"]:
                    return ("nothing_near", 0)
                if t in hv["no_harvest_texts"]:
                    return ("no_harvest", 0)
                if t.startswith(lock["text_prefix"]):
                    digits = [int(w) for w in t.split() if w.isdigit()]
                    return ("lockout", digits[0] if digits else lock["seconds"])
            elif e == "cliloc":
                n = ev.get("cliloc")
                if n == hv["fail_cliloc"]:
                    return ("fail", 0)
                if n in hv["depleted_clilocs"]:
                    return ("depleted", 0)
        return None

    def attempt(self):
        """One Smart Harvest attempt at a Razor script's pace (humanize SCRIPT_MEDIAN; user
        decision 2026-10-04): use the hatchet ~0.2 s after the last reply and answer its
        cursor with ourselves at once (self_target); the server chops a tree within its
        reach that still has wood → (outcome, logs gained). While the server works (~4.2 s
        live), the last chop's loose logs go into the trapped pouch (stash; STASH_AFTER_S after
        the target: a lift sooner after the hatchet's use is refused), so the drag costs no time
        between chops; a reply quicker than that stashes after it."""
        self._stash_due = None                       # this chop's stash covers anything left loose
        st = self.state()
        before = self.count(st, LOGS)
        self.self_care(st)
        self._acting = True                          # no potion between the hatchet's use and the reply
        try:
            return self._chop(before)
        finally:
            self._acting = False

    def _chop(self, before: int):
        """attempt() from the hatchet's use to the server's reply."""
        cur = self.use_hatchet("chop_use", hesitate=False)
        if cur is None:
            return ("captcha", 0)
        self.human.wait("chop_aim")
        st = self.state()
        mark = len(self.link.events)
        self.link.act(self_target(st, cur))
        stash_at = time.monotonic() + STASH_AFTER_S   # the server's action delay after the hatchet's use
        stashed = False
        end = time.monotonic() + self.args.attempt_timeout
        while time.monotonic() < end:
            self.state()
            cap = self.real_captcha(mark)
            if cap is not None:
                self.captcha_handoff(cap)
                mark = cap + 1               # the server finishes the attempt after the answer
                end = time.monotonic() + self.args.attempt_timeout
                continue
            out = self.outcome(mark)
            if out is not None:
                gained = 0
                if out[0] == "success":
                    st = self.wait_for(lambda s: self.count(s, LOGS) > before, 3.0)
                    gained = max(self.count(st or self.link.state(), LOGS) - before, 0)
                if not stashed:              # a quick reply: stash_due drags after it's recorded,
                    self._stash_due = stash_at   # past the server's action delay
                return ("success", gained) if out[0] == "success" else out
            if not stashed and time.monotonic() >= stash_at:
                stashed = True
                self.stash()
                continue
            time.sleep(0.15)
        return ("none", 0)

    def candidate_trees(self, st):
        """Seed trees (the spot's) plus trees found on the map in the spot's
        area, minus what harvest memory rules out (regrowth window --regrow-min),
        nearest first with human noise; at most --max-trees (0 = all). Smart
        Harvest picks the tree itself: the list decides where to stand (next_stand)."""
        area = self.k["harvest"].get("area")
        walk = self.mover.walk_map(st)
        if area and walk is not None:
            trees = lumber_opt.area_trees(walk.m, area, self.k["harvest"]["trees"])
        else:
            trees = [{**t, "seed": True} for t in self.k["harvest"]["trees"]]
        now = time.time()
        trees = [t for t in trees if self.memory.harvest_available(
            self.facet, t["x"], t["y"], t["z"], self.args.regrow_min * 60, now)]
        pos = st["movement"]["pos"]
        trees.sort(key=lambda t: cheb(pos, (t["x"], t["y"])) * self.human.rng.uniform(1.0, 1.6))
        return trees[: self.args.max_trees] if self.args.max_trees > 0 else trees

    def add_local_trees(self, trees: list) -> int:
        """Trees on the map within LOCAL_TREES_R of where we stand that aren't candidates yet
        (harvest memory still allows them) join `trees`: after an escape we stand somewhere
        else, and when every tree of the spot waits on a creature, the ones around us may
        not (user, 2026-10-05: "he ran away from the mob and ended up right next to some
        other trees but wasn't chopping them"). Not those within the reach of a creature we
        escaped from this trip (out_of_reach): harvest_trip skips them for the rest of the
        trip, and re-adding them looped (live 2026-10-16 witcher_48,
        lumber-20261016-113013-5c88: the same 4 trees added and skipped ~12 000 times in 10
        min while Dan stood still). Returns how many joined."""
        st = self.state()
        walk = self.mover.walk_map(st)
        if walk is None:
            return 0
        x, y = self.link.pos(st)[:2]
        r = LOCAL_TREES_R
        have = {(t["x"], t["y"]) for t in trees}
        now = time.time()
        new = [{"x": tx, "y": ty, "z": tz, "graphic": f"0x{g:04X}"}
               for tx, ty, tz, g in walk.m.find_trees(x - r, y - r, x + r, y + r)
               if (tx, ty) not in have and (tx, ty) not in self.no_route and self.out_of_reach(tx, ty)
               and self.memory.harvest_available(self.facet, tx, ty, tz, self.args.regrow_min * 60, now)]
        if new:
            trees.extend(new)
            log(f"{len(new)} tree(s) within {r} tiles of {(x, y)} join the candidates")
        return len(new)

    def harvest_trip(self) -> int:
        """Smart-Harvest at stands by the candidate trees until the quota. A monster
        escape (Escape -> self.escape) or a suspected thief (KeepAway -> self.keep_away)
        leaves the current stand; harvesting resumes at the next stand out of the reach
        of every monster escaped from and every player stepped away from. Each chop's
        logs go into the trapped pouch (stash).
        A break announced by the gate (self.break_due) ends the harvest. Running
        out of trees before the quota marks the trip `dry` (lumber_opt keeps
        the spot out of the plan until the trees regrow)."""
        tally = {"gained": 0, "attempts": 0, "successes": 0, "unknown": 0}
        try:
            if self.ending:
                log(f"{self.ending}: no harvesting this trip")
                return 0
            self.aspect_ensure("heading out")
            self.ward_ensure("heading out")
            self.guard_route_ready()
            self.go_out()
            self.afield = True
            self.track_ensure("at the spot")
            trees = self.candidate_trees(self.state())
            if not trees:
                self.stats["dry"] = True
                raise Abort("no harvestable tree available (all depleted, unreachable or ruled out)")
            self.zone_drops, self.last_gain_t = [], self.clock()
            held = self.gate_held_s
            while trees and tally["gained"] < self.args.logs_per_trip and not self.ending:
                if self.gate_held_s != held:
                    held = self.gate_held_s
                    if (why := self.away(trees)) is not None:
                        self.stats["away"] = why
                        log(f"{why}; ending the harvest at {tally['gained']} logs")
                        break
                if (why := self.zone_stalled()) is not None:
                    self.stats["creature_blocked"] = True
                    log(f"{why}; ending the harvest at {tally['gained']} logs")
                    break
                tree = self.next_stand(trees)
                if tree is None and self.add_local_trees(trees):
                    tree = self.next_stand(trees)
                if tree is None:
                    self.stats["creature_blocked"] = True
                    log(f"every tree left ({len(trees)}) is within reach of an aggressive creature in view; "
                        f"ending the harvest at {tally['gained']} logs")
                    break
                if not self.out_of_reach(tree["x"], tree["y"]):
                    log(f"tree {tree['x']},{tree['y']}: within reach of a monster or a suspected thief we "
                        f"backed away from; skipping")
                    continue
                gained = tally["gained"]
                try:
                    self.work_stand(tree, trees, tally)
                except Escape as e:
                    self.escape(e)
                    self.add_local_trees(trees)
                except KeepAway as e:
                    self.keep_away(e)
                if tally["gained"] > gained:
                    self.zone_drops, self.last_gain_t = [], self.clock()
            if self.ending:
                log(f"{self.ending}: stopping the harvest at {tally['gained']} logs; going home to convert and store")
            elif not trees and tally["gained"] < self.args.logs_per_trip:
                self.stats["dry"] = True
                log(f"the area ran dry at {tally['gained']} logs (every candidate tree out of wood or tried); "
                    f"going home")
            return tally["gained"]
        finally:
            self.harvesting = False
            self.stats.update(attempts=tally["attempts"], successes=tally["successes"], logs=tally["gained"])

    def zone_stalled(self, now: float | None = None) -> str | None:
        """Why roaming creatures have boxed the grove out (ZONE_STALL_S, ZONE_STALL_DROPS): no logs for that
        long while that many trees were dropped because a creature's zone came over them; else None."""
        now = self.clock() if now is None else now
        idle = now - self.last_gain_t
        if idle >= ZONE_STALL_S and len(self.zone_drops) >= ZONE_STALL_DROPS:
            return (f"no logs for {idle:.0f} s while creature zones covered {len(self.zone_drops)} trees on the way: "
                    f"the creatures here keep the trees out of reach")
        return None

    def next_stand(self, trees: list) -> dict | None:
        """Remove and return the tree to stand by next (Smart Harvest then picks the tree
        it chops within SMART_RANGE of where we stand): among the NEXT_STAND_PLANS nearest
        by straight line, the one whose planned walk costs least per candidate tree within
        SMART_RANGE of the stand it ends on, with a little human noise. Planned walks, not
        straight lines: on 2026-10-02 (Terran) the start-order list sent the runner on
        80-90 step loops round a ridge between trees on both sides of a road while trees
        3-6 steps away waited. Trees within reach of a known-aggressive creature in view
        (tree_guards) wait in the list while it is around; None when every tree left does."""
        st = self.link.state()
        pos = self.link.pos(st)
        trees.sort(key=lambda t: cheb(pos, (t["x"], t["y"])))
        guards = self.tree_guards(st)
        in_view = {g[0].serial for g in self.tree_guards(st, recent=False)}
        free, later = [], []
        for t in trees:
            g = next((g for g in guards if cheb(g[1], (t["x"], t["y"])) <= g[2]), None)
            if g is None:
                free.append(t)
                continue
            if not any(cheb(h[1], (t["x"], t["y"])) <= h[2] for h in guards if h[0].serial in in_view):
                later.append(t)            # only a creature that has left the view guards it
            if ((t["x"], t["y"]), g[0].serial) not in self.avoided:
                self.avoided.add(((t["x"], t["y"]), g[0].serial))
                self.creature["avoided_trees"] += 1
                log(f"tree {t['x']},{t['y']}: within {g[2]} tiles of {g[0].name or f'0x{g[0].serial:08X}'} "
                    f"at {g[1]} ({g[0].aggression}); choosing a tree away from it")
        now = time.monotonic()
        waiting = lambda t: now - self.dropped_trees.get((t["x"], t["y"]), -1e9) < TREE_DROP_COOLDOWN_S  # noqa: E731
        # trees a zone made us drop a moment ago wait their cooldown whatever else is left (live witcher_48: a
        # fallback to them alternated two covered trees twice a second); then those only a creature now out
        # of view guards
        free = [t for t in free if not waiting(t)] or [t for t in later if not waiting(t)]
        # far trees by a roaming creature in view (ZONE_FAR_TREE): its zone tends to cover them on the way
        roam = [g for g in guards if g[0].serial in in_view]
        near = [t for t in free if cheb(pos, (t["x"], t["y"])) <= ZONE_FAR_TREE
                or not any(cheb(g[1], (t["x"], t["y"])) <= g[2] + ZONE_FAR_MARGIN for g in roam)]
        passed = len(free) - len(near) if near else 0
        if passed != getattr(self, "far_passed", 0):
            self.far_passed = passed
            if passed:
                log(f"{passed} tree(s) over {ZONE_FAR_TREE} tiles off by a creature in view passed over")
        free = near or free
        if not free:
            return None
        switch, self.switch_tree = self.switch_tree, None
        best = next((i for i, t in enumerate(free) if (t["x"], t["y"]) == switch), None)
        if best is not None:                       # tree_rethink planned the way there already
            trees.remove(free[best])
            return free[best]
        best, best_cost = None, None
        for i, t in enumerate(free[:NEXT_STAND_PLANS]):
            path, _ = self.mover.plan(st, nav.within((t["x"], t["y"]), 1, self.tree_z_ok(t)),
                                      max_steps=self.tree_route_max(pos, t))
            if path is None:
                self.no_route_tree(t, trees)
                continue
            stand = tuple(t["stand"]) if "stand" in t else path[-1]
            n = sum(1 for o in trees if cheb(stand, (o["x"], o["y"])) <= SMART_RANGE)
            c = len(path) * self.human.rng.uniform(1.0, 1.15) / max(n, 1)
            if best_cost is None or c < best_cost:
                best, best_cost = i, c
        if best is None:                           # no way to any of the nearest: the next ones
            return self.next_stand(trees)
        trees.remove(free[best])
        return free[best]

    def tree_route_max(self, pos, t) -> int:
        """The longest route to tree `t` from `pos` worth walking (work_stand's max_route): longer
        is a detour, and the planner stops looking past it (fast; live 2026-10-05, Norse
        Settlement: nine unbounded 7 s searches while a norse bear rider closed in)."""
        return max(TREE_ROUTE_MIN, TREE_DETOUR * cheb(pos, (t["x"], t["y"])))

    def no_route_tree(self, t, trees: list):
        """No route of acceptable length (tree_route_max) reaches tree `t` from here (a cliff,
        water, a long way round): it leaves the trip's candidates and add_local_trees doesn't
        bring it back."""
        xy = (t["x"], t["y"])
        self.no_route.add(xy)
        if t in trees:
            trees.remove(t)
        log(f"tree {xy[0]},{xy[1]}: no route there short enough; leaving it")

    def tree_guards(self, st, recent: bool = True) -> list:
        """[(threat, (x, y), tiles)]: every creature that may come for us (may_aggro: not a pet, a
        passive body or name; user, 2026-10-05: never move into aggro range of a mob we can see)
        with its zone, aggro_r: its trees wait while it is around, and routes bend around it
        (aggro_zones, out-of-view ones too). One in view now at its tile; with `recent`, one seen within
        RECENT_ZONE_S that has left the view at its last tile (next_stand takes trees only those
        guard when nothing else is left; live 2026-10-05, witcher_267: two norse bear riders
        patrolling in and out of view had Dan pick trees, then drop them as the zone came back,
        2.5 min of back and forth)."""
        a = self.last_threats
        mobs = st["world"]["mobiles"]
        now = time.monotonic()
        out = []
        for t in (a.threats if a else []):
            m = mobs.get(f"0x{t.serial:08X}") or {}
            if self.may_aggro(t) and 0 <= t.distance <= self.watch.params.max_range and m.get("x") is not None:
                g = (t, (m["x"], m["y"]), self.aggro_r(t))
                out.append(g)
                self.recent_guards[t.serial] = (*g, now)
        if not recent:
            return out
        here = {g[0].serial for g in out}
        for s, (t, xy, r, seen) in list(self.recent_guards.items()):
            if now - seen > RECENT_ZONE_S:
                del self.recent_guards[s]
            elif s not in here:
                out.append((t, xy, r))
        return out

    def may_aggro(self, t) -> bool:
        """A creature that may come for us (may_come) and isn't cut off on another level (cut_off)."""
        return self.may_come(t) and t.serial not in self.cut_off_now

    def may_come(self, t) -> bool:
        """A monster that isn't a pet (the "(tame)" / "(bonded)" line) or of a passive body or name
        (threats.Params). Hostile ones (war mode, learned bodies, notoriety 6) of course; idle ones
        too, since they turn when we come near."""
        p = self.watch.params
        return t.kind == "monster" and (t.hostile or (
            "pet" not in (t.aggression or "") and t.body not in p.passive_bodies
            and (t.name or "").lower() not in p.passive_names))

    def cut_off(self, st, t) -> bool:
        """A melee creature on another level: |dz| at least LEVEL_APART_Z and the map has no walk from its tile to
        beside us within LEVEL_ROUTE_MAX steps. It can't get at us, so it is neither fled from nor zoned (a hit or a
        swing at us still counts: creature_hit, swung). A ranged one (reach > 1) shoots across levels: never cut off.
        Cached per its tile and ours; logged once per creature."""
        if t.reach > 1:
            return False
        m = st["world"]["mobiles"].get(f"0x{t.serial:08X}") or {}
        pos = st["movement"].get("pos")
        if m.get("z") is None or not pos or len(pos) < 3 or abs(m["z"] - pos[2]) < LEVEL_APART_Z:
            return False
        key = (t.serial, m["x"], m["y"], m["z"], pos[0], pos[1], pos[2])
        if key not in self._cut_off:
            if len(self._cut_off) > 5000:
                self._cut_off.clear()
            walk = self.mover.walk_map(st)
            beside = nav.within((pos[0], pos[1]), 1, lambda z: abs(z - pos[2]) < LEVEL_APART_Z)   # on our level
            cut = walk is not None and pathfind.plan(walk, (m["x"], m["y"], m["z"]), beside,
                                                      max_steps=LEVEL_ROUTE_MAX) is None
            if cut and not any(k[0] == t.serial and v for k, v in self._cut_off.items()):
                log(f"{t.name or f'0x{t.serial:08X}'} at ({m['x']}, {m['y']}, z {m['z']}) is on another level (we "
                    f"stand at z {pos[2]}) with no way to us within {LEVEL_ROUTE_MAX} steps: not fled from")
            self._cut_off[key] = cut
        return self._cut_off[key]

    def aggro_r(self, t) -> int:
        """Tiles around a creature we stay out of: zone_r, at least AGGRO_R."""
        return max(self.zone_r(t), AGGRO_R)

    def aggro_zones(self, st):
        """The Mover's ("seen", serial) danger zones: the tree_guards of this state read, and for
        ROUTE_ZONE_S those that left the view from VIEW_EDGE_R or farther, at their last tile, so
        every walk bends around them; a new or moved one asks for a replan. Out-of-view ones stay because the view
        edge moves with us: live 2026-10-05 (witcher_253) a giant rat 19 tiles off came into view
        three tiles west and left it three tiles east, and the walk swung between the two for
        11 replans until it was boxed in. A zone we already stand in shrinks to just inside where
        we stand: no going round it, but no closer either (live 2026-10-05: leaving it out let a
        walk from the Prevalia Gate landing pass 2 tiles from a ratman 6 tiles off; keeping it
        whole, a creature at our heels bent an escape back and forth)."""
        if self.red_flight is not None:      # running from a player: no creature zones (red_flight_start)
            return
        here = tuple(self.link.pos(st)[:2])
        in_view = {g[0].serial for g in self.tree_guards(st, recent=False)}
        now = time.monotonic()
        # one gone from view near us was removed (despawned, hidden, dead), not left behind by our move
        guards = [g for g in self.tree_guards(st) if g[0].serial in in_view or (
            g[0].distance >= VIEW_EDGE_R and now - self.recent_guards[g[0].serial][3] <= ROUTE_ZONE_S)]
        old = {k: v for k, v in self.mover.danger.items() if isinstance(k, tuple) and k[0] == "seen"}
        zones = {}
        for t, xy, r in guards:
            k, d = ("seen", t.serial), cheb(here, xy)
            prev = old.get(k)
            if d > r:
                z = r
            elif prev is not None and tuple(prev[0]) == tuple(xy):
                # the creature stood still: its shrunk zone stays as it was, or each step in would shrink
                # it a tile more (live 2026-10-05, Sacred Pools: from a landing 6 tiles from a headless
                # the route crept to 4, it came at 3 and caught us); depth costs still lead us out
                z = prev[1]
            else:
                z = min(r, d - 1)
            if z >= 0:
                zones[k] = (xy, z)
        for k in old.keys() - zones.keys():
            del self.mover.danger[k]
        for k, (xy, r) in zones.items():
            prev = old.get(k)
            self.mover.danger[k] = (xy, r)
            if prev is None or cheb(prev[0], xy) >= travel_guard.MOVED_REPLAN:
                self.mover.replan_requested = True

    def tree_rethink(self, spot, trees: list, z_ok=None):
        """walk_to's `stop` on the way to the tree at `spot`: the walk ends (its reason returned)
        as soon as a creature's zone covers that tree (live 2026-10-05: an air dragon came back
        into view by the tree, and the walk replanned round it and went on to that tree), and,
        looked at every TREE_RECHECK_S with the trees around us as candidates (add_local_trees),
        when a clear candidate's planned route is TREE_SWITCH_GAIN steps shorter than the one left
        to `spot` (user, 2026-10-05: staying away from a creature, Dan kept heading for the same
        tree, 2 min and 123 replans round an air dragon, past trees he could chop). That tree is
        next_stand's next pick (switch_tree). Planned routes, not straight lines: live witcher_98
        a tree 5 tiles off up a cliff no route reaches was "nearer" 13 times in 2 min while
        next_stand, finding no way there, sent us back to the far trees each time."""
        last = [time.monotonic()]

        def stop(st):
            guards = self.tree_guards(st)
            guarded = lambda xy: any(cheb(g[1], xy) <= g[2] for g in guards)   # noqa: E731
            if any(cheb(g[1], spot) <= g[2] for g in self.tree_guards(st, recent=False)):
                return "a creature's zone covers it now"
            now = time.monotonic()
            if now - last[0] < TREE_RECHECK_S:
                return None
            last[0] = now
            self.add_local_trees(trees)
            here = tuple(self.link.pos(st)[:2])
            left = cheb(here, spot)
            near = sorted((t for t in trees
                           if (t["x"], t["y"]) not in self.no_route
                           and cheb(here, (t["x"], t["y"])) + TREE_SWITCH_GAIN <= left
                           and not guarded((t["x"], t["y"])) and self.out_of_reach(t["x"], t["y"])),
                          key=lambda t: cheb(here, (t["x"], t["y"])))[:RETHINK_PLANS]
            if not near:
                return None
            route, _ = self.mover.plan(st, nav.within(spot, 1, z_ok),
                                       max_steps=self.tree_route_max(here, {"x": spot[0], "y": spot[1]}))
            for t in near:
                xy = (t["x"], t["y"])
                path, _ = self.mover.plan(st, nav.within(xy, 1, self.tree_z_ok(t)),
                                          max_steps=self.tree_route_max(here, t))
                if path is None:
                    self.no_route_tree(t, trees)
                elif route is None or len(path) + TREE_SWITCH_GAIN <= len(route):
                    self.switch_tree = xy
                    return f"tree {xy[0]},{xy[1]} is nearer and clear ({len(path) - 1} steps)"
            return None
        return stop

    def boxed_in(self, why: str):
        """A walk replanned round creatures on every side without getting nearer (Mover's
        DANGER_STALL_REPLANS; user, 2026-10-05, witcher_137: "He needs to recall home and mark this
        place unworkable"): the spot is disabled in the store (lumber_opt plans no more trips there;
        `ctl lumber spot set <id> --status active` brings it back), an attention `stuck` juncture
        says so, and monster_stop runs out of reach and recalls home."""
        st = self.link.state()
        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
        guards = sorted(self.tree_guards(st, recent=False), key=lambda g: cheb(self.link.pos(st), g[1]))
        spot_id = self.k["spot"]["id"]
        reason = (f"boxed in by creatures on all sides ({len(guards)} in view: "
                  f"{', '.join(sorted({g[0].name or f'0x{g[0].serial:08X}' for g in guards})) or 'none named'}); "
                  f"unworkable (runner, {time.strftime('%Y-%m-%d %H:%M')})")
        row = next((r for r in self.memory.lumber_spot_rows() if r["id"] == spot_id), None)
        self.memory.lumber_spot_put(spot_id, "disabled", row["data"] if row else {},
                                    row["source"] if row else "runner", reason)
        pos = list(self.link.pos(st)[:2])
        log(f"{why}: spot {spot_id} disabled ({reason}); recalling home")
        self.memory.juncture(self.JOB, "stuck", f"Boxed in by creatures at {spot_id} {tuple(pos)}: spot disabled, "
                             f"recalling home", "attention",
                             {"pos": pos, "reason": why, "spot": spot_id, "disabled": True, "trip": self.trip_n,
                              "creatures": [{"serial": f"0x{g[0].serial:08X}", "name": g[0].name, "at": list(g[1]),
                                             "zone": g[2]} for g in guards]})
        self.monster_stop(st, a, guards[0][0] if guards else None, {}, why)

    def zone_r(self, t) -> int:
        """Tiles around a creature that are out of bounds: its reach (a ranged one's at
        least CREATURE_SPELL_RANGE, threats.creature_reach) or its flee radius, whichever
        is more, plus ESCAPE_MARGIN."""
        return max(t.flee_radius, threats.creature_reach(t.body, self.watch.params)) + ESCAPE_MARGIN

    def work_stand(self, tree, trees, tally):
        """Walk next to `tree` (next_stand) and Smart-Harvest there until the server says
        nothing within its reach has wood (or not enough wood), the quota is met, a break
        is due or --max-attempts-per-stand; tally (gained/attempts/successes/unknown) is
        the trip's. Attempts are recorded on the stand tile (the server doesn't say which
        tree it chopped). On "nothing nearby" the trees within SMART_RANGE of the stand
        (this one and those left in the trip's `trees`) are marked `nothing_near` for the
        regrowth window and leave the list. Each stand is a `stand` job event with what
        measuring Smart Harvest's reach and choice needs: the stand tile, the trees within
        SURVEY_R (offset, distance, graphic), attempts, successes, logs, the direction the
        server turned us per chop (faced), how the stay ended and how long it took."""
        label = f"tree {tree['x']},{tree['y']}"
        spot = (tree["x"], tree["y"])
        quota = f"{tally['gained']}/{self.args.logs_per_trip} logs"
        self.doing("to_tree", f"Heading to the trees at {spot[0]},{spot[1]} ({quota})", spot)
        z_ok = self.tree_z_ok(tree)
        walk0, held = self.clock(), self.gate_held_s
        here = tuple(self.link.pos(self.link.state())[:2])
        # live 2026-10-05 (witcher_58, near death): mobiles cut the way 28 tiles to a tree and the
        # planner sent us on a 255-step detour through the wilds into a fen daemon and a brackish water
        max_route = self.tree_route_max(here, tree)
        rethink = self.tree_rethink(spot, trees, z_ok)
        try:
            if "stand" in tree:
                why = self.walk_to_work(tree["stand"], 0, f"to {label}", z_ok=z_ok, max_route=max_route, stop=rethink)
            else:
                why = self.walk_to_work((tree["x"], tree["y"]), 1, f"to {label}", z_ok=z_ok, max_route=max_route,
                                        stop=rethink)
            if why and why.startswith(LAWLESS_STOP):
                trees[:] = [t for t in trees if not self.near_lawless((t["x"], t["y"]))]
                log(f"{label}: {why}; the trees round it passed over, {len(trees)} left")
                return
            if why:
                trees.append(tree)               # still a candidate, for later or from elsewhere
                if why.startswith("a creature's zone"):
                    self.dropped_trees[spot] = time.monotonic()
                    self.zone_drops.append(time.monotonic())
                log(f"{label}: {why}; choosing the next stand from here")
                return
        except Abort as e:
            if "detour" in str(e):
                log(f"{label}: {str(e).split(': ', 1)[-1]}; trying the next stand")
                return
            if "going round in circles" in str(e):
                # Mover's WALK_REVISITS: the walk swung round moving creatures' zones. The tree is passed over for the
                # trip and chopping goes on at the next stand, as the mining runner does with its stands; the drop feeds
                # zone_stalled. Live 2026-11-21 13:34:25 (lumber-20261121-133029-7ab0, witcher_260 by polar bears and a
                # garou): it aborted the whole trip at 187 logs.
                self.no_route.add(spot)
                self.zone_drops.append(time.monotonic())
                log(f"{label}: {str(e).split(': ', 1)[-1]}; passing it over, trying the next stand")
                return
            if "boxed in" in str(e):
                self.boxed_in(str(e).split(": ", 1)[-1])
            if "no route" not in str(e):
                raise
            if self.gate_held_s != held:         # paused on the way: from where the user left us, not the tree's fault
                trees.append(tree)
                log(f"{label}: no route after a pause; choosing the next stand from here")
                return
            self.memory.harvest_record(self.facet, tree["x"], tree["y"], tree["z"], h(tree["graphic"]), "unreachable")
            log(f"{label}: unreachable; trying the next stand")
            return
        finally:
            if self.timing.get("walk_out_s") is not None:      # the first walk is the walk out
                self.timing["tree_walk_s"] += self.clock() - walk0
        x, y, z = self.link.pos(self.link.state())[:3]
        stand = (x, y)
        near = sorted((t for t in [tree, *trees] if cheb(stand, (t["x"], t["y"])) <= SURVEY_R),
                      key=lambda t: cheb(stand, (t["x"], t["y"])))
        reach = [t for t in near if cheb(stand, (t["x"], t["y"])) <= SMART_RANGE]
        rec = {"trip": self.trip_n, "spot": self.k["spot"]["id"], "stand": [x, y, z], "anchor": list(spot),
               "range": SMART_RANGE,
               "trees": [[t["x"] - x, t["y"] - y, cheb(stand, (t["x"], t["y"])), t["graphic"]] for t in near],
               "attempts": 0, "successes": 0, "logs": 0, "faced": [], "end": None}
        where = f"stand {x},{y}"
        log(f"{where}: {len(reach)} candidate tree(s) within {SMART_RANGE}, "
            f"{len(near)} within {SURVEY_R}: {[tuple(t[:3]) for t in rec['trees']]}")
        t_stand, held = self.clock(), self.gate_held_s
        self.harvesting = True       # the keep-away is on while we stand and chop (a thief comes to us)
        try:
            while rec["attempts"] < self.args.max_attempts_per_stand and tally["gained"] < self.args.logs_per_trip \
                    and not self.ending:
                self.track_ensure("between chops")
                if self.unstick(stand):
                    continue
                self.doing("chop", f"Chopping by {x},{y} ({tally['gained']}/{self.args.logs_per_trip} logs)", stand)
                if self.timing.get("walk_out_s") is None:
                    self.timing["walk_out_s"] = time.time() - self.trip_t0 - self.stats.get("gate_wait_s", 0.0)
                c0, w0 = time.monotonic(), self.held_s()
                out, n = self.attempt()
                self.chopped(c0, w0)
                if self.moved_in_pause(held, stand):     # the reply is another place's, not this stand's
                    rec["end"] = "moved"
                    trees.append(tree)
                    log(f"{where}: moved during the pause; choosing the next stand from here")
                    self.stash_now()
                    return
                held = self.gate_held_s
                if out != "none":
                    tally["unknown"] = 0                 # the abort counts unknowns in a row
                if out in ("success", "fail"):
                    rec["attempts"] += 1
                    tally["attempts"] += 1
                    self.memory.harvest_record(self.facet, x, y, z, None, out, n)
                    faced = ((self.link.last or {}).get("world", {}).get("self") or {}).get("direction")
                    rec["faced"].append(faced)
                    if out == "success":
                        rec["successes"] += 1
                        rec["logs"] += n
                        tally["successes"] += 1
                        tally["gained"] += n
                    log(f"{where}: {f'+{n} logs' if out == 'success' else 'fail'} "
                        f"({tally['gained']}/{self.args.logs_per_trip}); {self.faced_text(stand, faced, near)}")
                    if self._stash_due is not None:      # the reply beat the stash: drag them now
                        c0, w0 = time.monotonic(), self.held_s()
                        self.stash_now()
                        self.chopped(c0, w0)
                elif out in ("nothing_near", "depleted", "no_harvest"):
                    rec["end"] = out
                    if out == "depleted":           # the server's pick ran out; which one it was is unknown
                        log(f"{where}: not enough wood here; next stand")
                        self.stash_now()
                        return
                    # no_harvest (live 2026-10-13 witcher_26: a stand 3 tiles from one that gave 894 logs):
                    # the trees in reach are ruled out for good, the run goes on at the next stand
                    for t in reach:
                        self.memory.harvest_record(self.facet, t["x"], t["y"], t["z"], h(t["graphic"]), out)
                        if t in trees:
                            trees.remove(t)
                    if out == "no_harvest":
                        log(f"{where}: harvesting is not allowed in this area; {len(reach)} tree(s) within "
                            f"{SMART_RANGE} ruled out for good; next stand")
                    else:
                        log(f"{where}: nothing nearby has wood after {rec['attempts']} attempt(s), {rec['logs']} "
                            f"logs; {len(reach)} tree(s) within {SMART_RANGE} marked out of wood; next stand")
                    self.stash_now()
                    return
                elif out == "lockout":
                    wait = n + self.human.rng.uniform(1.0, 3.0)
                    log(f"travel lockout reported: waiting {wait:.0f} s")
                    self.doing("lockout", f"Waiting out the travel lockout ({wait:.0f} s)", stand)
                    self.pause(wait, "lockout")
                    self.timing["lockout_s"] += wait     # travel's cost, not the field's (lumber_opt.trip_obs)
                    continue
                elif out == "none":
                    tally["unknown"] += 1
                    log(f"{where}: no recognised outcome ({tally['unknown']} in a row)")
                    if tally["unknown"] > 3:
                        raise Abort("harvest attempts keep ending without a known outcome")
            self.stash_now()                   # the last chop's logs (each chop stashes the one before)
            rec["end"] = ("break" if self.break_due else "stop" if self.finish_requested
                          else "staff" if self.staff_wait
                          else "quota" if tally["gained"] >= self.args.logs_per_trip
                          else "max_attempts")
        except BaseException as e:
            rec["end"] = rec["end"] or f"interrupted: {type(e).__name__}: {e}"[:200]
            raise
        finally:
            self.harvesting = False
            rec["s"] = round(self.clock() - t_stand, 1)
            self.memory.job_event(self.JOB, "stand", rec, facet=self.facet, x=x, y=y)

    @staticmethod
    def faced_text(stand, faced, near) -> str:
        """Where the server turned us for a chop, and the trees around the stand in that
        direction (facing_to): the measurement of which tree Smart Harvest picks."""
        if faced is None:
            return "facing unknown"
        hit = [(t["x"], t["y"]) for t in near if (t["x"], t["y"]) != stand
               and facing_to(stand, (t["x"], t["y"])) == faced]
        return f"facing {DIR_NAMES[faced & 7]}: trees that way {hit or 'none known'}"

    def unstick(self, stand) -> bool:
        """Outlands' Stationary Penalty (stationary.py) stops harvesting until we walk
        (patch 2025-01-25, docs/research/THREATS.md T4; wiki Mining). It comes at once
        after a recall (go_out lands next to the spot) and after 301-315 s without a
        step (a long tree, a speech hold or a captcha). Before each chop: when it is
        on, walk it off (its steps + 1, out and back to the stand tile); before it
        comes, reposition 2-4 steps out and back. True when it walked; the trip's
        episode row counts `stationary_clears` / `repositions` and their `stationary_s`."""
        t0 = time.monotonic()
        kind = self.still.handle(self.link.state(), stand, True, self.doing)
        if kind is None:
            return False
        key = "stationary_clears" if kind == "penalty" else "repositions"
        self.stats[key] = self.stats.get(key, 0) + 1
        self.timing["stationary_s"] += time.monotonic() - t0
        return True

    def chopped(self, c0: float, wait0: float):
        """Count the time since c0 as chopping (attempts, captchas, the pause
        between attempts), minus the speech holds and gate waits in it (held_s; they scale
        with time, not with attempts; lumber_opt rescales chopping to the success chance)."""
        held = self.held_s() - wait0
        self.timing["chop_s"] += max(0.0, time.monotonic() - c0 - held)

    # ------------------------------------------------------------ escaping monsters
    def guarded(self, fn):
        """fn(), run again after each monster escape (ESCAPES_PER_TRIP bounds it)."""
        while True:
            try:
                return fn()
            except Escape as e:
                self.escape(e)

    def danger_zones(self, escaped_only: bool = False) -> list:
        """[((x, y), tiles)]: the reach (zone_r) of every monster escaped from this trip and the keep-away of every
        player stepped away from (self.danger), at its live position when in view (kept), and where a monster was when
        we escaped. `escaped_only`: the escaped monsters' zones alone (self.escaped_from), not the players'."""
        mobs = ((self.link.last or {}).get("world") or {}).get("mobiles") or {}
        out = []
        for key, (pos, tiles) in list(self.danger.items()):
            m = (mobs.get(f"0x{key:08X}") or {}) if isinstance(key, int) else {}
            if m.get("x") is not None:
                pos = (m["x"], m["y"])
                self.danger[key] = (pos, tiles)
            if escaped_only and (key[1] if isinstance(key, tuple) else key) not in self.escaped_from:
                continue
            out.append((tuple(pos), tiles))
        return out

    def out_of_reach(self, x, y) -> bool:
        """(x, y) is beyond every zone of danger_zones."""
        return all(cheb(pos, (x, y)) > tiles for pos, tiles in self.danger_zones())

    def escape(self, e: Escape):
        """Run from e's monsters until each has given up the chase (user 2026-10-07: "if you run far
        enough from a monster it rubber bands back to its spawn point, and you can continue chopping").
        In legs: each to a tile at least ESCAPE_RUN tiles from where they are now and out of every zone
        (escape_tiles: theirs, zone_r, and the aggro zones of the other creatures in view; user,
        2026-10-05: a few steps don't break aggro), then chase_check. One still in flee range (a ranged
        one within its reach) kept pace: stop ('it kept coming'; monster_stop runs RECALL_GAP away before
        the recall). One still following but falling behind: another leg from where it is now, up to
        CHASE_LEGS_MAX legs and CHASE_MAX_MOVES steps (then home). All out of view, or ESCAPE_RUN off and
        not closing in: shaken off; we watch LEASH_LOOK_S (one coming back: more legs) and chop on. Each
        shaken creature is a `leash` job event (how, legs, steps, seconds, where it was and was last
        seen). The zones stay for the rest of the trip, around each creature (where it last chased us)
        and around where it was when we fled. One that hit us from out of view (threats.unseen_attackers) is
        fled from its last-seen tile; it is shaken off 'out of view all along' after the first leg."""
        st = self.link.state()
        mobs, left = st["world"]["mobiles"], st["world"].get("last_seen") or {}
        self.escapes += 1
        self.stats["escapes"] = self.stats.get("escapes", 0) + 1
        self.creature["escapes"] += 1
        fled, start, last, unseen = {}, {}, {}, set()
        for t in e.monsters:
            self.escaped_from[t.serial] = self.escaped_from.get(t.serial, 0) + 1
            fled[t.serial] = t
            key = f"0x{t.serial:08X}"
            m = mobs.get(key) or {}
            if m.get("x") is None and (left.get(key) or {}).get("why") in ("range", "delete"):
                m = left[key]
                unseen.add(t.serial)
            if m.get("x") is not None:
                start[t.serial] = last[t.serial] = (m["x"], m["y"])
                zone = ((m["x"], m["y"]), self.zone_r(t))
                self.danger[t.serial] = self.danger[("was", t.serial)] = zone
                self.mover.danger[t.serial] = self.mover.danger[("was", t.serial)] = zone   # routes bend around
                travel_guard.record(self.memory, st, t, (m["x"], m["y"]), job=self.JOB)
        names = ", ".join(t.name or f"0x{t.serial:08X}" for t in e.monsters)
        run_from = list(start.values())
        log(f"ESCAPE {self.escapes}/{ESCAPES_PER_TRIP}: {e.summary}")
        self.mode, self.walk_hits = "escape", 0
        t0, steps0, legs, dist, gone = time.monotonic(), self.mover.steps, 0, {}, {}
        try:
            while True:
                goals = (legs and self.escape_tiles(st, run_from, ESCAPE_LEG_MIN)) or self.escape_tiles(st, run_from)
                if not goals:
                    self.monster_stop(st, self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S),
                                      e.monsters[0], {}, "nowhere clear to run to")
                legs += 1
                log(f"escape leg {legs}: backing away from {names} to {goals[0]}")
                self.escape_leg(st, goals, names, e.monsters[0],
                                last if legs == 1 else {t.serial: last[t.serial] for t in following if t.serial in last})
                st = self.link.state()
                a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                kept, following, gone = self.chase_check(st, a, fled, dist, last)
                if not kept and not following:
                    self.pause(LEASH_LOOK_S, "escape_look")      # watching before going back to work
                    st = self.link.state()
                    a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                    kept, following, gone = self.chase_check(st, a, fled, dist, last)
                    if not kept and not following:
                        break
                self.last_threats = a
                if kept:
                    self.monster_stop(st, a, kept[0], {}, "it kept coming after the escape")
                steps = self.mover.steps - steps0
                if legs >= CHASE_LEGS_MAX or steps >= CHASE_MAX_MOVES:
                    self.monster_stop(st, a, following[0], {}, f"still after us after {legs} escape legs "
                                                                f"({steps} steps)")
                run_from = [last[t.serial] for t in following if t.serial in last]
                names = ", ".join(self.threat_name(t) for t in following)
                for t in following:
                    if t.serial in last:
                        zone = (last[t.serial], self.zone_r(t))
                        self.danger[t.serial] = self.mover.danger[t.serial] = zone
                log("escape: " + ", ".join(f"{self.threat_name(t)} still following at {t.distance} tiles"
                                           for t in following) + "; running on")
        finally:
            self.mode = "work"
        self.last_threats = a
        self.swingers.clear()                # the swings that caused this escape are dealt with
        secs, steps = round(time.monotonic() - t0, 1), self.mover.steps - steps0
        here = tuple(st["movement"]["pos"][:2])
        self.creature["legs"] += legs
        self.creature["shaken"] += len(gone)
        for s, how in gone.items():
            t = fled[s]
            if ("was", s) in self.danger:    # it went back where it came from: its zone too, not where it chased us
                self.danger[s] = self.mover.danger[s] = self.danger[("was", s)]
            # nor does its last chasing tile guard trees (tree_guards' RECENT_ZONE_S): out of view, or seen
            # ESCAPE_RUN off and not closing in (tree_guards takes it again from its tile now when it is in range)
            self.recent_guards.pop(s, None)
            self.mover.danger.pop(("seen", s), None)
            if how == "out of view":
                if s in unseen:              # it hit us from out of view: no leash measured
                    how = gone[s] = "out of view all along"
            self.memory.job_event(self.JOB, "leash", {
                "serial": f"0x{s:08X}", "name": t.name, "body": t.body, "how": how, "legs": legs, "steps": steps,
                "seconds": secs, "from": list(start[s]) if s in start else None,
                "last_seen": list(last[s]) if s in last else None, "us": list(here),
                "escape": self.escaped_from.get(s), "trip": self.trip_n, "spot": self.k["spot"]["id"]},
                **self._where(st))
        self.run_arrived = time.time()
        names = ", ".join(self.threat_name(t) for t in fled.values())
        log(f"escaped to {here}: shook off {names} after {legs} leg(s), {steps} steps, {secs} s "
            f"({'; '.join(gone.values())}); carrying on")

    def goal_met(self, goal, fled) -> str | None:
        """Why a flight to `goal` must aim elsewhere: a creature not in `fled` (what we run from) keeps it in its
        aggro zone (the Mover's "seen" ones). They come into view on the way; the goal was clear of what was in view
        when it was picked. Live 2026-12-27 13:18 (forge_1439_2436): running from a troll, three idle ettins came into
        view 16-17 tiles ahead, each by the leg's goal; the walk replanned round them and went on to it, 3, 4 and 1
        tiles from them, and the woken second one hit Dan for 29."""
        for key, (xy, r) in self.mover.danger.items():
            if isinstance(key, tuple) and key[0] == "seen" and key[1] not in fled and cheb(goal, xy) <= r:
                return f"a creature by it at {tuple(xy)}"
        return None

    def escape_leg(self, st, goals, names, worst, fled: dict):
        """One escape leg, away from `fled` ({serial: its last tile}): the first of `goals` with a short way there (no
        pauses: user, 2026-10-05); no goal reachable: home ('no short way out of its reach'). A creature that comes
        into view by the goal (goal_met): the leg ends there when all we fled was in view at its start and none is now,
        else new goals from where we are, the same leg, ESCAPE_LEG_MOVES steps in all. Live 2026-12-27 14:02:54-14:03:00
        (forge_299_1722): a mongbat that never moved was out of view after 11 steps; 8 new goals led Dan 56 more, 3
        tiles past an idle primordial."""
        def in_view(s) -> set:
            return {k for k in fled if (s["world"]["mobiles"].get(f"0x{k:08X}") or {}).get("x") is not None}
        start, shaken = self.mover.steps, bool(fled) and in_view(st) == set(fled)
        while True:
            here, step0 = tuple(st["movement"]["pos"][:2]), self.mover.steps
            met = None
            for i, goal in enumerate(goals):
                self.doing("escape", f"Backing away from {names}", goal)
                # live 2026-10-05 (witcher_149, a death): a goal 4 tiles away took a 36-step route round a
                # building and through a door; the hoarfrost caught us on it
                max_route = max(ESCAPE_ROUTE_MIN, ESCAPE_DETOUR * cheb(here, goal))
                try:
                    # (after a step at least, so each new aim is nearer the leg's end)
                    met = self.mover.walk_to(lambda: goal, 1, "escape",
                                             max_moves=ESCAPE_LEG_MOVES - (step0 - start), max_route=max_route,
                                             urgent=True,
                                             stop=lambda s: self.mover.steps > step0 and self.goal_met(goal, fled))
                    break
                except Abort as x:
                    if "no route" not in str(x) and "detour" not in str(x):
                        raise
                    if i == len(goals) - 1:
                        st = self.link.state()
                        a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                        self.monster_stop(st, a, worst, {}, "no short way out of its reach")
                    log(f"escape: {str(x).split(': ', 1)[-1]}; trying another way")
            if not met or self.mover.steps - start >= ESCAPE_LEG_MOVES:
                return
            st = self.link.state()
            if shaken and not in_view(st):
                log(f"escape: {met}; {names} is out of view: no farther")
                return
            mobs = st["world"]["mobiles"]
            run_from = [(m["x"], m["y"]) if (m := mobs.get(f"0x{s:08X}") or {}).get("x") is not None else xy
                        for s, xy in fled.items()]
            goals = self.escape_tiles(st, run_from, ESCAPE_LEG_MIN) or self.escape_tiles(st, run_from)
            if not goals:
                a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
                self.monster_stop(st, a, worst, {}, "nowhere clear to run to")
            log(f"escape: {met}; backing away from {names} to {goals[0]} instead")

    def chase_check(self, st, a, fled: dict, dist: dict, last: dict):
        """After an escape leg: (kept, following, gone). `kept`: creatures we fled still in flee range,
        or ranged ones within their reach (they keep pace). `following`: ones still in view within
        ESCAPE_RUN or closer than at the last check, and any other creature now in flee range (it joins
        `fled`). `gone`: serial -> how it gave up ("out of view", "N tiles off, not closing in").
        `dist` / `last`: each one's distance and position at the last check (updated)."""
        by = {t.serial: t for t in a.threats}
        mobs = st["world"]["mobiles"]
        new = [t for t in a.flee if t.kind == "monster" and t.serial not in fled]
        for t in new:
            fled[t.serial] = t
        kept, following, gone = [], list(new), {}
        for s in fled:
            t = by.get(s)
            m = mobs.get(f"0x{s:08X}") or {}
            if t is None or t.distance < 0:
                gone[s] = "out of view"
                continue
            if m.get("x") is not None:
                last[s] = (m["x"], m["y"])
            prev, dist[s] = dist.get(s), t.distance
            if t in new:
                continue
            if t in a.flee or (t.reach > self.watch.params.monster_strike_range and t.distance <= t.reach):
                kept.append(t)
            elif t.distance < ESCAPE_RUN - 1 or (prev is not None and t.distance < prev):
                following.append(t)          # (a leg ends within 1 tile of its goal, ESCAPE_RUN off)
            else:
                gone[s] = f"{t.distance} tiles off, not closing in"
        return kept, following, gone

    def escape_tiles(self, st, run_from=(), min_leg: int = 0) -> list:
        """Escape goals, best first, each at least ESCAPE_RUN tiles from each of `run_from` and out of every
        zone (the runner's escaped-from monsters, the Mover's: aggro zones of the creatures in view, thieves).
        "Away" sums the unit vectors from every zone centre and every `run_from` point (the players of a pk
        escape: until 2026-10-11 only creature zones counted, so with a player alone the direction fell back
        to due east whichever side he came from).
        On the map: the tiles the walk rules reach from us within ESCAPE_SEARCH_R (localmap.steps, z-aware),
        in reach of a bounded escape route (ESCAPE_ROUTE_MIN / ESCAPE_DETOUR), the fewest steps first: the
        best not toward them (within 90 degrees of straight away), the best within 60, the best anywhere. Only when no
        goal is reached round the zones of the creatures in view, one past them. Without a map: up to
        two tiles walked before (walk memory) within 60 degrees of away, nearest first; then the first such
        tile straight away and 45 degrees to either side. `min_leg`: goals at least this many tiles from us."""
        pos = tuple(st["movement"]["pos"][:2])
        zones = list(self.danger.values())
        seen = [z for k, z in self.mover.danger.items() if isinstance(k, tuple) and k[0] == "seen"]
        avoid = zones + seen

        def clear(t):
            return (cheb(t, pos) >= min_leg and all(cheb(t, z) > r for z, r in avoid)
                    and all(cheb(t, p) >= ESCAPE_RUN for p in run_from))
        vx = vy = 0.0
        for zx, zy in [z for z, _ in zones] + [tuple(p[:2]) for p in run_from]:
            n = math.hypot(pos[0] - zx, pos[1] - zy) or 1.0
            vx, vy = vx + (pos[0] - zx) / n, vy + (pos[1] - zy) / n
        if vx == vy == 0.0:
            vx = 1.0
        vn = math.hypot(vx, vy)

        def away(t) -> float:                         # cosine between (t - pos) and straight away
            d = math.hypot(t[0] - pos[0], t[1] - pos[1])
            return ((t[0] - pos[0]) * vx + (t[1] - pos[1]) * vy) / (d * vn) if d else -1.0
        walk = self.mover.walk_map(st)
        if walk is not None:
            z = st["movement"]["pos"][2]
            held = {(cx + dx, cy + dy) for (cx, cy), r in seen for dx in range(-r, r + 1) for dy in range(-r, r + 1)}
            for closed in ((held, None) if held else (None,)):
                steps = localmap.steps(walk, (pos[0], pos[1], int(z or 0)), radius=ESCAPE_SEARCH_R, avoid=closed)
                cands = [t for t, n in steps.items()
                         if n <= max(ESCAPE_ROUTE_MIN, ESCAPE_DETOUR * cheb(pos, t)) and clear(t)]
                if cands:
                    break
            goals = []
            for floor in (0.0, 0.5, -1.0):
                best = min((t for t in cands if t not in goals and away(t) >= floor),
                           key=lambda t: (steps[t], -away(t)), default=None)
                if best is not None:
                    goals.append(best)
            return goals
        known = []
        for t in self.mover.mem_for(st["world"]["self"].get("map")).tiles:
            if t != pos and cheb(t, pos) <= 40 and clear(t) and away(t) >= 0.5:
                known.append(t)
        goals = sorted(known, key=lambda t: cheb(t, pos))[:2]
        for deg in (0, 45, -45):
            c, s = math.cos(math.radians(deg)), math.sin(math.radians(deg))
            ux, uy = (vx * c - vy * s) / vn, (vx * s + vy * c) / vn
            for k in range(1, 80):
                t = (pos[0] + round(ux * k), pos[1] + round(uy * k))
                if clear(t):
                    if t not in goals:
                        goals.append(t)
                    break
        return goals

    # ------------------------------------------------------------ the trapped pouch
    def stash_now(self):
        """stash, past the server's action delay when the last chop's reply came before attempt()
        could stash (_stash_due: a lift sooner after the hatchet's use is refused)."""
        if self._stash_due is not None:
            time.sleep(max(0.0, self._stash_due - time.monotonic()))
            self._stash_due = None
        return self.stash()

    def stash(self, graphics=None) -> int:
        """Drag the wood lying directly in the backpack (a chop's new logs) into the trapped
        pouch (log_pouch; docs/PLAN.md "Keep thieves off the logs"), with the stock lift and
        drop at a player's pace: the drop onto the pouch's icon in the open backpack, as the
        store drops into the chest. The ledger knows the drag (ledger "moving"). A stack
        not seen in the pouch within 3 s stays where it is (the next chop tries again).
        Returns the units moved; none without a live pouch (pouch_ready starts no trip
        without one)."""
        graphics = self.STASH if graphics is None else graphics
        st = self.state()
        loose = self.in_pack(st, graphics, top=True)
        p = self.log_pouch(st) if loose else None
        if p is None:
            return 0
        self.open_for((p, False))
        moved = 0
        for serial, it in loose:
            amount = it.get("amount") or 1
            before = self.held(self.link.last or st, p, graphics)
            self.human.wait("use")
            self.ledger.expect(("moving", serial, p))
            for attempt in range(1, STASH_LIFT_TRIES + 1):
                mark = len(self.link.events)
                self.link.act(actions.lift(serial, amount))
                self.human.wait("drag")
                self.link.state()                   # no guard check mid-drag; the 0x27 comes ~0.04 s after the lift
                if not any(e.get("ev") == "lift_reject" for e in self.link.events[mark:]):
                    break
                heard = [e.get("cliloc") for e in self.link.events[mark:] if e.get("ev") == "cliloc"]
                last = attempt == STASH_LIFT_TRIES
                log(f"stash: the lift of {amount} of 0x{serial:08X} was refused (clilocs {heard}); "
                    + ("leaving it" if last else f"trying again in {STASH_RETRY_S:g} s"))
                if not last:
                    time.sleep(STASH_RETRY_S)
            else:
                continue
            self.link.act(actions.drop(serial, DROP_AUTO, DROP_AUTO, 0, 0, p))
            if self.wait_for(lambda s: self.held(s, p, graphics) >= before + amount, 3.0) is None:
                log(f"stash: {amount} of 0x{serial:08X} not seen in the trapped pouch 0x{p:08X}; leaving it")
                continue
            moved += amount
        if moved:
            self.stats["stashed"] = self.stats.get("stashed", 0) + moved
            log(f"stashed {moved} in the trapped pouch 0x{p:08X}")
        return moved

    def unpack(self, graphics):
        """Set off, ourselves, every live trapped pouch holding `graphics` (convert.unpack: the
        next double-click opens it). Our pop costs a hit and is no alarm (own_pop). Abort when
        one doesn't go off."""
        try:
            convert_mod.unpack(WatchIO(self), self.human, graphics, open_for=self.open_for,
                               on_pop=self.own_pop, log=log)
        except convert_mod.ConvertError as e:
            raise Abort(str(e))

    def own_pop(self, p: int):
        """Our double-click on the live pouch `p` goes out now: its pop is ours (check_pouches:
        pouch.PopWatch, and the hit it costs is acknowledged for pouch.OWN_POP_S)."""
        self.pops.own_pop(p, time.time())
        self._own_pop_until = time.monotonic() + pouch.OWN_POP_S

    def pouch_ready(self, st):
        """A trip carries its logs in a live trapped pouch, and uses one up (unpack, at
        home). Checked after resupply_home topped the loadout up from the shelf: still
        none (the shelves had none), an attention `low_supplies` juncture (item 'trapped pouch')
        and the run stops before the trip; the overseer tells the user, or buys some at a
        provisioner (`ctl act buy <provisioner> trapped pouch --amount N`; Errol, 25 gp). With the guild
        house's shelf due on the way out (guild_shelf) the check waits for it (go_out asks again there)."""
        pp = pouch.pack_pouches(st["world"], self.backpack(st))
        live = [s for s, p in pp.items() if p["live"]]
        if live:
            return
        if self.guild_shelf:
            log("no live trapped pouch from the house shelf: the guild house's shelf on the way out may have some")
            return
        data = {"item": "trapped pouch", "have": 0, "need": 1, "carry": pouch.CARRY,
                "spent_in_pack": len(pp), "graphic": f"0x{pouch.POUCH_GRAPHIC:04X}", "hue": pouch.TRAPPED_HUE,
                "how": "a provisioner sells Trapped Pouch (25 gp, Errol): ctl act buy <provisioner serial> "
                       f"trapped pouch --amount {pouch.CARRY}"}
        self.memory.juncture(self.JOB, "low_supplies", "No trapped pouch (hue 38) in the pack for the logs; "
                             "buy some at a provisioner", "attention", data)
        raise Abort("no trapped pouch for the logs (low_supplies): buy Trapped Pouches at a provisioner")

    # ------------------------------------------------------------ converting
    def convert(self):
        """Every log stack in the pack into boards (at home, before storing): convert.py,
        the flow `ctl act convert` runs too. The trapped pouch holding them is set off first
        (own_pop) and opened on the way (open_for), the logs targeted with the hatchet's cursor
        (use_hatchet: captchas, hesitation), one try per stack plus convert.CONVERT_RETRIES; each
        stack is declared consumed to the ledger before its target. Abort on what it couldn't do."""
        def converting(serial, it):
            if "woods" not in self.stats:           # this trip's logs by wood type (ledger.py, woods.json)
                self.stats["woods"] = self.ledger.summary(kind="log")
            self.doing("convert", f"Making boards from {it.get('amount') or 1} logs")

        res = convert_mod.convert(WatchIO(self), self.human, use_hatchet=self.use_hatchet, open_for=self.open_for,
                                  ok_text=self.k["convert"]["ok_text"], on_pop=self.own_pop, on_stack=converting,
                                  on_target=lambda s: self.ledger.expect(("consumed", s)), log=log)
        if not res["ok"]:
            raise Abort(res["error"])

    def open_for(self, *needs):
        """Open what the client must show first (agent_link.containers_to_open;
        needs are (serial, itself) pairs), like a player opening the bag."""
        world, todo = self.link.state()["world"], []
        for serial, itself in needs:
            todo += [s for s in containers_to_open(world, serial, itself) if s not in todo]
        if todo:
            self.link.open_containers(todo, self.human)

    def tree_z_ok(self, tree):
        """Stand on the tree's level (not in a cave under it); map planner only."""
        if not self.mover.use_map:
            return None
        it = uomap.tiledata().item(h(tree["graphic"]))
        return reach_z(tree["z"], it.height if it else 0)

    # ------------------------------------------------------------ home (harness/home.py)
    @staticmethod
    def facet_now(st) -> int | None:
        return (st["world"].get("self") or {}).get("map")

    def at_home(self, st) -> bool:
        """In the house: within home.HOME_R tiles of the home landing on its facet (home.at_home)."""
        return self.home is not None and home_mod.at_home(self.link.pos(st), self.facet_now(st), self.home)

    def find_home(self, st) -> dict:
        """This character's home (harness/home.py, --homes) by its name in the world model."""
        name = (st["world"].get("self") or {}).get("name")
        found = home_mod.for_character(name, self.args.homes)
        if found is None:
            raise Abort(f"no home for {name!r} in {self.args.homes}: every trip starts and ends there (the "
                        f"landing our book's home rune recalls to, the house's stockpile, chest and shelf)")
        self.home_name = name
        lr = home_mod.library_rune(found)
        log(f"home of {name}: landing {tuple(found['landing'][:2])} (facet {found['facet']}), home rune "
            f"{found.get('rune')!r}, library {found.get('library') or 'none'} by the rune "
            + (f"{lr['name']!r} ({tuple(lr['landing'][:2])})" if lr else "none")
            + f", chest {found['chest']['serial']}")
        return found

    def resupply_home(self):
        """Before each trip, at home (user, 2026-10-05; docs/NOTES.md "Storage shelves"): the
        loadout topped up from the house's Storage Shelf (shelf.resupply, the same flow as `ctl act
        resupply`). When that leaves something out ("No resupply: …" or nothing available), or our way-home
        book holds fewer than BOOK_FULL charges (user 2026-10-11, after the book ran down to 0 over five runs:
        the guild house's shelf holds recall scrolls, which top a book up when the character's loadout enables
        it, user 2026-10-12), the guild house's shelf too, right after the recall into the guild house when
        the trip's landing is a library row (guild_shelf; go_out); a trip out by our own book's rune doesn't
        pass the guild house, and the guild shelf is skipped (contract 2026-10-21 §4). A shelf that fails is
        logged and passed over: pouch_ready still decides whether the trip can go. What each shelf gave and
        lacked goes into the trip row (`resupply`). The hatchets' uses are checked against the trip's quota
        (hatchets_ready: at home, where a worn one can be swapped for a fresh one)."""
        self.guild_shelf = False
        st = self.state()
        if self.args.resupply == "off" or not self.at_home(st):
            if self.args.resupply != "off":
                log("resupply: not at home; the run goes on with what we carry")
            self.hatchets_ready(at_home=False)
            return
        res = self.resupply_here("home")
        if res is not None:
            self.pre_stats["resupply"] = [res]
        self.hatchets_ready(at_home=True)
        charges = self.book_charges()
        short = res is None or res.get("error") or res["missing"] or res["partial"] or res["none_available"]
        low = charges is not None and charges < BOOK_FULL
        if not short and not low:
            return
        why = (f"the way-home book holds {charges} charge(s)" if low else "the house shelf left something out")
        row = self.landing()
        if row is not None and row["source"] == "library":
            self.guild_shelf = True
            log(f"resupply: {why}; the guild house's shelf after the recall into it")
        else:
            log(f"resupply: {why}; the guild house's shelf is skipped (the trip goes out by our own book's rune)")

    def book_charges(self) -> int | None:
        """The way-home book's charges: as read at the run's start (read_books), less the charge each recall by
        it took since (note_book_charge), BOOK_FULL after the guild house's shelf; None when there's no such book."""
        book = next((b for b in self.books if int(b["serial"], 16) == self.recall_book), None) \
            if self.recall_book is not None else None
        return None if book is None else book.get("charges")

    def note_book_charge(self, res: dict):
        """A recall by one of our book's charges landed: the book holds one fewer (the row's `charges` is the
        count before the use)."""
        if res.get("ok") and res.get("method") == "charge" and res.get("charges") is not None:
            for b in self.books:
                if self.recall_book is not None and int(b["serial"], 16) == self.recall_book:
                    b["charges"] = max(0, res["charges"] - 1)

    def mount_home(self):
        """Ride out (user, 2026-10-05; docs/NOTES.md "Our mount"): at home before each trip, not
        riding, our pet within reach (mount.find_own: the one remembered for this character, else
        the pet whose menu offers "Release") gets the stock double-click. The DTF guild house and our
        house (user 2026-10-21: it "auto stashes mounts" like the guild house) send a ridden mount to rest
        when we recall into them ("Your mount finds a quiet place to rest safely.") and give it back when we
        recall out ("Your mount returns.", live): a remembered mount that isn't in view at home is resting,
        and the trip rides from the landing (`resting`; mount_after_recall checks it came back).
        A ghost is a `low_supplies` juncture (item 'mount', once a run: a healer or a stable master revives
        it) and the trip goes on foot. The trip row's `mount` says what happened."""
        if self.args.mount == "off":
            return
        st = self.state()
        if mount_mod.mounted(st) or not self.at_home(st):
            return
        io = escape_mod.LinkIO(self.link)
        known = mount_mod.remembered(self.memory, self.home_name)
        found = mount_mod.find_own(io, self.human, st, known)
        if found is None and known is not None:
            log(f"mount: 0x{known:08X} isn't in view at home: resting; it comes back when we recall out")
            self.pre_stats["mount"] = {"pet": f"0x{known:08X}", "mounted": False, "resting": True}
            return
        rec = {"pet": None if found is None else f"0x{found[0]:08X}", "mounted": False}
        if found is None or found[1].get("dead"):
            if found is not None:
                self.own_pet(found[0], found[1].get("name"))
            rec["why"] = ("no pet of ours in reach" if found is None
                          else "a ghost (a healer or a stable master revives it)")
            log(f"mount: {rec['why']}; the trip goes on foot")
            if found is not None:
                self.mount_missing(found[0], rec["why"])
            self.pre_stats["mount"] = rec
            return
        pet, m = found
        self.own_pet(pet, m.get("name"))
        self.doing("mount", f"Mounting {m.get('name') or 'our pet'}")
        got = mount_mod.try_mount(io, self.human, pet)
        rec["mounted"] = got == "riding"
        if got == "refused":                 # following us, not ridden in: the guild house won't let us (live 2026-10-08)
            rec["deferred"] = True
            log(f"mount: 0x{pet:08X} can't be ridden here ({mount_mod.REFUSED!r}); mounting after the recall out")
        else:
            log(f"mount: {'riding' if rec['mounted'] else 'no mount after the double-click on'} 0x{pet:08X}")
        self.pre_stats["mount"] = rec

    def own_pet(self, pet: int, name: str | None):
        """Remember `pet` as this character's mount; from now on it is never a threat or an
        attacker (threats.Params.own_pets; live 2026-10-13 the resting horse was blamed for a spell)."""
        mount_mod.remember(self.memory, self.home_name, pet, name)
        self.watch.params = replace(self.watch.params, own_pets=self.watch.params.own_pets | {pet})

    def mount_missing(self, pet: int, why: str):
        """A remembered mount we can't ride: an attention `low_supplies` juncture (item 'mount'), once a run."""
        if self.mount_warned:
            return
        self.mount_warned = True
        self.memory.juncture(self.JOB, "low_supplies", f"Our mount 0x{pet:08X} can't be ridden ({why}); the "
                             "trips go on foot", "attention",
                             {"item": "mount", "pet": f"0x{pet:08X}", "why": why,
                              "how": "find it, or have a healer or a stable master revive its ghost; then act mount"})

    def mount_after_recall(self):
        """After the recall out: our remembered mount is under us again. Our house and the guild house
        rest it when we recall into them, and give it back on the recall out ("Your mount
        returns.", live 2026-10-05). One that followed us instead (the house refused it:
        mount_home's `deferred`; live 2026-10-08 after a death the horse walked with Dan, and the
        whole trip went on foot) gets the double-click here once it's in reach (mount.mount_up).
        One that came back and was sent to rest again since (an escape off the landing walked us into a
        place that rests mounts: live 2026-11-28 witcher_181, mount.rests_now) is `resting`: the server
        gives it back when we walk out, so no double-click and no juncture.
        The trip row's `mount.mounted` says whether we ride; a juncture when we still don't."""
        known = mount_mod.remembered(self.memory, self.home_name)
        if self.args.mount == "off" or known is None:
            return
        end = time.time() + 2.0
        while not mount_mod.mounted(self.state()) and time.time() < end:
            time.sleep(0.1)
        rec = self.stats.setdefault("mount", {"pet": f"0x{known:08X}"})
        rec["mounted"] = mount_mod.mounted(self.state())
        if not rec["mounted"] and mount_mod.rests_now(self.since(self.out_mark)):
            rec["resting"] = True
            log(f"mount: resting where we stand ({mount_mod.RESTS!r} since the recall out); it comes back as we "
                "walk out of here")
            return
        if not rec["mounted"]:
            self.doing("mount", "Mounting our pet")
            io, end = escape_mod.LinkIO(self.link), time.time() + MOUNT_FOLLOW_S
            while True:                       # a follower comes along a moment after the jump
                got = mount_mod.mount_up(io, self.human, known)
                if got.get("mounted") or got.get("pet") is not None or time.time() >= end:
                    break
                time.sleep(0.5)
            rec["mounted"] = bool(got.get("mounted"))
            if rec["mounted"]:
                rec["mounted_at_landing"] = True
                log(f"mount: riding {got.get('pet')} from the landing (it followed us out)")
            else:
                rec["why"] = got.get("why")
                log(f"mount: not riding after the recall out ({got.get('why')})")
                self.mount_missing(known, f"it didn't come back after the recall out ({got.get('why')})")
            return
        log("mount: riding after the recall out")

    def resupply_here(self, where: str, restock: bool = False) -> dict | None:
        """shelf.resupply from the nearest usable storage shelf in view (None: no shelf here). With
        `restock`, first the shelf's Restock with our backpack (the user's routine, 2026-10-05):
        every pack item may leave, so each is declared to the ledger."""
        st = self.state()
        found = shelf_mod.find_shelves(st)
        if not found:
            log(f"resupply: no storage shelf in view ({where})")
            return None
        if restock:
            for s in shelf_mod.carried(st):
                self.ledger.expect(("moved_out", s))    # into our own shelf: not theft
        self.doing("resupply", f"{'Restocking and resupplying' if restock else 'Resupplying'} from the storage "
                               f"shelf ({where})")
        t0 = time.monotonic()
        try:
            res = shelf_mod.resupply(escape_mod.LinkIO(self.link), self.human, walk=self.walk_to_item,
                                     restock=restock)
        except shelf_mod.ShelfError as e:
            log(f"resupply ({where}): {e}")
            return {"where": where, "error": str(e), "s": round(time.monotonic() - t0, 1)}
        got = shelf_mod.summary(res["added"])
        log((f"restocked ({where}): {'; '.join(res['restocked']) or 'no answer'}; " if restock else "")
            + f"resupplied ({where}) from {res['shelf']}: {got}"
            + (f"; the shelf lacks {', '.join(res['missing'])}" if res["missing"] else "")
            + (f"; only part of {', '.join(res['partial'])}" if res["partial"] else "")
            + ("; it had nothing to give" if res["none_available"] else ""))
        return {"where": where, "shelf": res["shelf"], "s": round(time.monotonic() - t0, 1),
                "added": [{"name": x["name"], "amount": x["amount"], "graphic": x["graphic"], "hue": x["hue"]}
                          for x in res["added"]],
                "missing": res["missing"], "partial": res["partial"], "none_available": res["none_available"],
                **({"restocked": res["restocked"], "gone": len(res["gone"])} if restock else {}),
                **({} if res["ok"] else {"error": res.get("error")})}

    def walk_to_item(self, serial: int, rng: int):
        """shelf.resupply's walker: within `rng` of a ground item (guarded Mover)."""
        it = self.link.state()["world"]["items"].get(f"0x{serial:08X}") or {}
        if it.get("x") is None:
            raise Abort(f"the item 0x{serial:08X} isn't in view")
        xy = (it["x"], it["y"])
        self.mover.walk_to(lambda: xy, rng, "to the storage shelf")

    def landing(self) -> dict | None:
        """The landing trips recall to, chosen once a run (lumber_opt.landing_for, as `ctl lumber
        plan` shows it): the rune nearest the grove of our home's rune library (home.libraries)
        and our own books, the 'Bad Places' tomes' left out, with a walking route from it into the grove.
        Routes are planned on the map with the Mover's planner (lumber_opt.make_route_fn) and
        cached in the store (lumber_opt.landing_routes); without a map (--no-map) only cached
        answers count and an unknown route counts as there."""
        if self.out_landing is None:
            spot = {**self.k["spot"], "area": self.k["harvest"]["area"]}
            walk = self.mover.walkers.get(self.facet) if self.mover.use_map else None
            routes, new = lumber_opt.landing_routes(self.memory), {}
            ok = lumber_opt.make_route_ok(lumber_opt.make_route_fn(walk) if walk is not None else None, routes, new)
            self.out_landing = lumber_opt.landing_for(spot, self.home, self.books, route_ok=ok,
                                                      bad=lumber_opt.bad_landings(self.memory))
            lumber_opt.save_landing_routes(self.memory, new)
        return self.out_landing

    def go_out(self):
        """Out to the grove (docs/LUMBER_LOOP.md §12.5, user decision 2026-10-04: recall as close
        to it as we can). Unless we stand at the grove already (its area + AT_GROVE) or no farther
        from it than the landing (then the harvest walks), recall to the landing (landing): a rune
        library's row by recalling into the library's house first with our own book's `library_rune`
        (to_library_house; the guild shelf there when resupply_home flagged it: guild_resupply), then
        walking to the tome that holds the row and recalling from it (escape: one of its charges, else
        our own spell); a rune of our own book from home. The 60 s harvest lockout
        after it is waited out by the first chop (outcome 'lockout'). Every attempt is a
        `travel` job event (travel_leg, leg 'out' with the landing), a failed walk or recall too.
        Once out (afield, set the moment the recall lands) it does nothing: harvest_trip runs
        again after an escape (guarded), and an escape at the landing must not send us back to
        the home library (live 2026-10-05 Wintertop: "to the rune library: no route", a death)."""
        if self.afield:
            log("already out at the spot (after an escape): no travel")
            # an escape at the landing comes before mount_after_recall (live 2026-11-02 mining-20261102-183117-94bd:
            # a ratman at 7 tiles as the recall landed; the server put Dan on his mount 5 ms after the landing, but
            # the leg row said mounted False and the Seer read the leg as on foot): check and record it now
            self.mount_after_recall()
            return
        st = self.state()
        area = self.k["harvest"]["area"]
        pos = self.link.pos(st) if self.facet_now(st) == self.facet else None
        if pos is not None and lumber_opt.area_dist(area, pos) <= AT_GROVE:
            self.guild_resupply(False)
            return
        here = None if pos is None else lumber_opt.landing_dist(area, pos)
        row = self.landing()
        if row is None:
            raise Abort(f"no landing for spot {self.k['spot']['id']}: no rune of the rune library "
                        f"({', '.join(home_mod.libraries(self.home)) or 'none'}) or of our own books lands near it "
                        f"with a walking route into it")
        if here is not None and here <= row["dist"]:
            log(f"the grove is {here} tiles away, no landing nearer ({row['name']!r}: {row['dist']}); walking")
            self.guild_resupply(False)
            return
        library = row["source"] == "library"
        landing = {k: row.get(k) for k in ("source", "library", "tome", "book", "name", "x", "y")}
        leg = {"leg": "out", "landing": landing, "library": row.get("library"),
               "book": row["tome"] if library else row["book"], "witcher_rune": row.get("witcher")}
        where = f"the {row['library']} rune library" if library else f"our {row.get('kind') or 'book'} {row['book']}"
        if library:
            lib = places.library(row["library"])
            self.to_library_house(row, lib)
            self.guild_resupply(True)
        t0 = time.monotonic()
        if library:
            tome_xy = tuple(row["tome_pos"][:2])
            tome_z = row["tome_pos"][2] if len(row["tome_pos"]) > 2 else None
            self.doing("to_library", f"Walking to the {lib['name']}", tome_xy)
            try:     # on the shelves' floor, not the one above them (live 2026-10-19: "That cannot be seen.")
                self.mover.walk_to(lambda: tome_xy, lib["use_range"] - 1, "to the rune library",
                                   z_ok=not_above(tome_z) if tome_z is not None else None)
                if self.wait_for(lambda s: row["tome"] in s["world"]["items"], 3.0) is None:
                    raise Abort(f"the tome {row['tome']} holding {row['name']!r} isn't at the {lib['name']} "
                                f"({tome_xy})")
            except Abort as e:
                self.travel_leg(leg, t0, failure=f"walk: {e}")
                raise
            leg["walk_s"] = round(time.monotonic() - t0, 1)
        self.doing("recall_out", f"Recalling to {row['name']}", (row["x"], row["y"]))
        self.human.wait("use")
        before = self.supplies_now(self.link.state())
        self.out_mark = len(self.link.events)    # mount_after_recall: the mount messages since this recall
        try:
            res = escape_mod.escape(escape_mod.LinkIO(self.link), int(leg["book"], 16), attempts=2, log=log,
                                    rune=row["name"], entry=row.get("entry"))
        except escape_mod.RecallError as e:
            self.travel_leg(leg, t0, failure=f"recall: {e}")
            raise Abort(f"recall to {row['name']!r} from {where} not possible: {e}")
        self.travel_leg(leg, t0, res, before)
        if not res["ok"]:
            if res["failure"] in ("blocked", "unmarked", "restricted"):
                # the rune can't take us there (live 2026-10-05: DTF "Kaern's Manor", "That location is
                # blocked." twice): passed over from now on, like a landing that puts us elsewhere
                lumber_opt.mark_bad_landing(self.memory, row, self.facet, None, why=res["failure"])
            raise Abort(f"recall to {row['name']!r} from {where} failed: {res['failure']}")
        to = tuple(res["to"][:2]) if res.get("to") else None
        if to is None or cheb(to, (row["x"], row["y"])) > LANDING_SLACK:
            why = (f"the recall to {row['name']!r} from {where} landed at {to}, not by its tile "
                   f"({row['x']},{row['y']})")
            if to is not None:                   # passed over from now on (plans, runs): lumber_opt.bad_landings
                lumber_opt.mark_bad_landing(self.memory, row, self.facet, to)
            log(f"{why}: recalling home; no more trips by this landing")
            try:
                self.go_home()
            except Abort as e:
                why += f"; {e}"
            raise Abort(why)
        self.afield = True                       # out: an escape from here on harvests on, not travels again
        self.mount_after_recall()
        log(f"recalled to {row['name']!r} from {where} at {to} ({res['method']}; "
            f"{row['dist']} tiles from the grove)")

    def library_book(self, name: str) -> int | None:
        """Our own book holding the rune `name` (escape.rune_matches): the way-home book first."""
        has = [int(b["serial"], 16) for b in self.books
               if any(escape_mod.rune_matches(r.get("name") or "", name) for r in b["runes"])]
        return self.recall_book if self.recall_book in has else (has[0] if has else None)

    def to_library_house(self, row: dict, lib: dict):
        """The first leg out by a library row (contract 2026-10-21 §3): from home into the house of the rune
        library holding it (the DTF guild house) by our own book's `library_rune` (home.library_rune, by name),
        unless we stand in that library already (places.library_at). A `travel` job event (leg 'to_library');
        a recall that lands farther than LANDING_SLACK from the library rune's landing aborts. The guild house
        rests a ridden mount here and gives it back on the recall out (mount_after_recall then)."""
        lr = home_mod.library_rune(self.home)
        if lr is None:
            raise Abort(f"the landing {row['name']!r} is a row of the {lib['name']}, and our home has no "
                        f"`library_rune` (homes.json) to recall into its house")
        st = self.state()
        at = places.library_at(self.link.pos(st), self.facet_now(st))
        if at is not None and at["id"] == row["library"]:
            log(f"at the {lib['name']} already: no recall into it")
            return
        name, (lx, ly) = lr["name"], lr["landing"][:2]
        book = self.library_book(name)
        if book is None:
            raise Abort(f"none of our books holds the rune {name!r} into the {lib['name']}'s house (homes.json "
                        f"library_rune)")
        leg = {"leg": "to_library", "book": f"0x{book:08X}", "library": row["library"],
               "landing": {"source": "own", "book": f"0x{book:08X}", "name": name, "x": lx, "y": ly}}
        self.doing("to_library", f"Recalling to the {lib['name']} by {name!r}", (lx, ly))
        self.human.wait("use")
        t0, before = time.monotonic(), self.supplies_now(st)
        try:
            res = escape_mod.escape(escape_mod.LinkIO(self.link), book, attempts=3, log=log, rune=name)
        except escape_mod.RecallError as e:
            self.travel_leg(leg, t0, failure=f"recall: {e}")
            raise Abort(f"recall into the {lib['name']} by {name!r} not possible: {e}")
        self.travel_leg(leg, t0, res, before)
        self.note_book_charge(res)
        if not res["ok"]:
            raise Abort(f"recall into the {lib['name']} by {name!r} failed: {res['failure']}")
        st = self.link.state()
        pos = self.link.pos(st)
        if self.facet_now(st) != lib["facet"] or cheb(pos, (lx, ly)) > LANDING_SLACK:
            raise Abort(f"the recall by {name!r} landed at {tuple(pos[:2])} (facet {self.facet_now(st)}), not by "
                        f"its landing ({lx},{ly}) in the {lib['name']}")
        log(f"in the {lib['name']} at {tuple(pos[:2])} by {name!r} ({res['method']})")

    def guild_resupply(self, here: bool):
        """resupply_home's guild shelf when it flagged one (guild_shelf): `here` (in the guild house after
        to_library_house) the shelf in view, which also tops our way-home book up from its recall scrolls;
        the trip row's `resupply` gets it. Then the trapped pouch check pouch_ready waited for."""
        if not self.guild_shelf:
            return
        self.guild_shelf = False
        if here:
            res = self.resupply_here("guild")
            if res is not None:
                self.stats.setdefault("resupply", []).append(res)
                for b in self.books:               # the guild shelf tops the book up from its scrolls
                    if self.recall_book is not None and int(b["serial"], 16) == self.recall_book:
                        b["charges"] = max(b["charges"], BOOK_FULL)    # [INFERENCE: its scrolls didn't run out]
        self.pouch_ready(self.link.state())

    def go_home(self):
        """Home by our own book's home rune (prepare_recall: its default, else by the name home_rune_name),
        unless at home already (home.at_home: in the house; come_home walks to the landing tile). A recall the
        place refuses ('restricted') goes out of the lawless region we stand in first (leave_lawless), else through a
        moongate in view to a town (gate_out), then again. A `travel` job event (leg 'home') per recall; a recall that
        lands anywhere but home aborts. Either way we're no longer out at the spot (afield)."""
        st = self.link.state()
        if self.at_home(st):
            self.afield = False
            return
        for gated in (False, True):
            self.doing("recall_home", "Recalling home" + (f" by {self.home_rune_name!r}" if self.home_rune_name else ""))
            self.human.wait("use")
            leg, t0 = {"leg": "home", "book": f"0x{self.recall_book:08X}"}, time.monotonic()
            before = self.supplies_now(self.link.state())
            try:
                res = escape_mod.escape(escape_mod.LinkIO(self.link), self.recall_book, attempts=3, log=log,
                                        rune=self.home_rune_name)
            except escape_mod.RecallError as e:
                self.travel_leg(leg, t0, failure=f"recall: {e}")
                raise Abort(f"recall home not possible: {e}")
            self.travel_leg(leg, t0, res, before)
            self.note_book_charge(res)
            if res["ok"] or gated or res["failure"] != "restricted":
                break
            if not (self.mover.lawless and self.leave_lawless("recall home refused in a lawless region")) \
                    and not self.gate_out():
                break
        if not res["ok"]:
            raise Abort(f"recall home failed: {res['failure']}"
                        + (f" (at {tuple(self.link.pos(self.link.state())[:2])})" if res["failure"] == "restricted"
                           else ""))
        self.afield = False
        st = self.link.state()
        if not self.at_home(st):
            raise Abort(f"the recall home landed at {tuple(self.link.pos(st)[:2])} (facet {self.facet_now(st)}), "
                        f"not by home {tuple(self.home['landing'][:2])}")

    def gate_out(self) -> bool:
        """The recall home was refused here: through the nearest moongate within GATE_OUT_R tiles to GATE_OUT_DEST
        (on its tile or beside it: a double-click opens its menu; else the walk onto it), moongate.travel. A
        `gate_out` job event. True when the gate moved us."""
        st = self.link.state()
        here = tuple(self.link.pos(st)[:2])
        gates = sorted((cheb(here, (it["x"], it["y"])), (it["x"], it["y"]), serial_of(k))
                       for k, it in st["world"]["items"].items()
                       if it.get("container") is None and it.get("x") is not None
                       and cheb(here, (it["x"], it["y"])) <= GATE_OUT_R and self.mover.moongate_item(it))
        if not gates:
            log(f"recall home refused at {here} and no moongate within {GATE_OUT_R} tiles")
            return False
        dist, gate, serial = gates[0]
        log(f"recall home refused at {here}: through the moongate at {gate} to {GATE_OUT_DEST}, then the recall again")
        self.doing("gate_out", f"Through the moongate to {GATE_OUT_DEST} (no recall here)", gate)
        mark = len(self.link.events)
        try:
            if dist <= 1:
                self.human.wait("use")
                self.link.act(actions.dclick(serial))
            else:
                self.mover.walk_to(lambda: gate, 0, "onto the moongate", gate=gate)
            out = moongate.travel(self.link, self.human, GATE_OUT_DEST, since=mark, log=log)
        except (Abort, moongate.GateError) as e:
            log(f"the moongate at {gate}: {e}")
            out = {"ok": False, "from": list(here), "dest": GATE_OUT_DEST, "error": str(e)}
        st = self.link.state()
        self.memory.job_event(self.JOB, "gate_out", {**out, "gate": list(gate), "trip": self.trip_n}, **self._where(st))
        return out["ok"]

    def supplies_now(self, st) -> dict:
        """Mana and reagents in the pack now (travel legs: what a recall cost)."""
        counts, _ = combat.reagents(st["world"], self.self_serial(st))
        return {"mana": (st["world"].get("self") or {}).get("mana"),
                "reagents": {combat.REAGENTS[g]: n for g, n in counts.items()}}

    def travel_leg(self, leg: dict, t0: float, res: dict | None = None, before: dict | None = None,
                   failure: str | None = None):
        """One travel leg (out to the landing, home by our book): a `travel` job
        event with the trip, the spot, the book, how long it took (`s`, the walk to the
        library included, `walk_s`), escape.escape's result (method, every try, the
        charges the book showed) or why it couldn't be tried, and the mana and reagents
        it cost; its summary goes into the trip row's `travel`."""
        st = self.link.state()
        data = {**leg, "trip": self.trip_n, "spot": self.k["spot"]["id"], "s": round(time.monotonic() - t0, 1)}
        if res is not None:
            self.expect_casts(res)
            data.update({k: v for k, v in res.items() if k not in data})
        else:
            data.update(ok=False, failure=failure, attempts=0, tries=[])
        if before is not None:
            after = self.supplies_now(st)
            if before["mana"] is not None and after["mana"] is not None:
                data["mana_used"] = before["mana"] - after["mana"]
            used = {k: n - after["reagents"].get(k, 0) for k, n in before["reagents"].items()}
            data["reagents_used"] = {k: n for k, n in used.items() if n > 0}
        self.memory.job_event(self.JOB, "travel", data, **self._where(st))
        self.travel.append(leg_summary(data))

    def expect_casts(self, res: dict):
        """Recall casts by spell (from the book's gump, or the spell on the book) spend one of each
        recall reagent: tell the ledger, so they don't read as theft (live 2026-10-05: a spell on the
        book's reagents became a theft_suspected juncture)."""
        casts = sum(1 for t in res.get("tries") or []
                    if t.get("method") in escape_mod.SPELL_METHODS and t.get("failure") not in escape_mod.NOT_CAST)
        if casts:
            self.ledger.expect(*[("spent", g, casts) for g in combat.SPELL_REAGENTS[escape_mod.RECALL]])

    def come_home(self):
        """The way home (the trip row's phase `to_room`, its persisted name): home by our book's home rune
        (go_home), then, standing beyond reach of the stockpile, chest and shelf (stockpile.STOCKPILE_RANGE:
        each within 2 tiles of the landing, dropoff.RANGE), a walk to the landing tile (facet 0: the map).
        Converting and storing happen there, at home."""
        self.go_home()
        self.track_ensure("home")
        st = self.state()
        landing = tuple(self.home["landing"][:2])
        if cheb(self.link.pos(st), landing) > stockpile_mod.STOCKPILE_RANGE:
            self.doing("to_room", "Walking home to the landing", landing)
            self.mover.walk_to(lambda: landing, 0, "to the home landing")

    def store(self) -> int:
        """Every board stack in the pack into the house's Resource Stockpile (home.stockpile; user,
        2026-10-05: "It is where we will now drop off all our boards"; stockpile.deposit: one Add
        Items and one target per pouch holding boards, else per stack; a live trapped pouch is taken
        from as it is, live), else into the house's secure chest (home.chest; a live pouch holding
        boards is set off first there, unpack). Then,
        with the house's storage shelf in view, its Restock with our backpack and Resupply (the
        user's routine, 2026-10-05: the shelf takes the spent pouches and whatever else of the
        pack it may hold, and we keep exactly the loadout; the trip row's `restock`); without
        one, the spent pouches we set off, now empty, into the chest so they don't pile up in
        the pack. The chest is opened first like a player would (open_for: the double-click,
        the server's 0x24); each item is declared to the ledger, lifted and dropped into it at
        the auto position (put_away; live 2026-10-04: `ctl act drop` of a stack into this
        chest). A walk to the chest or the stockpile is only needed when we stand beyond reach."""
        pile = self.home.get("stockpile")
        if pile is None:
            self.unpack(BOARDS)
        stacks = self.in_pack(self.state(), BOARDS)
        stored = 0
        if stacks and pile is not None:
            stored = self.to_stockpile(pile, stacks)
        elif stacks:
            stored = self.to_chest(stacks)
        st = self.state()
        if self.args.resupply != "off" and shelf_mod.find_shelves(st):
            self.stats["restock"] = self.resupply_here("home", restock=True)
        else:
            spent = self.spent_pouches(st)     # the pouch the boards were in is empty only now
            if spent:
                self.to_chest([(s, {"amount": 1}) for s in spent], "spent trapped pouch")
        return stored

    def to_chest(self, items: list, what: str = "board stack") -> int:
        """`items` [(serial, item)] into the house's secure chest (open_for, put_away). Returns the
        boards stored (booked in the trip row)."""
        chest, where = home_mod.chest_serial(self.home), tuple(self.home["chest"]["pos"][:2])
        name = self.home["chest"].get("name") or "chest"
        if self.wait_for(lambda s: self.item(s, chest) is not None, 3.0) is None:
            raise Abort(f"the {name} {self.home['chest']['serial']} isn't in view at home")
        if cheb(self.link.pos(self.link.state()), where) > CHEST_REACH:
            self.doing("store", f"Going to the {name}", where)
            self.mover.walk_to(lambda: where, 1, f"to the {name}")
        self.open_for((chest, True), *[(serial, False) for serial, _ in items])
        stored = 0
        for serial, it in items:
            amount = it.get("amount") or 1
            if what == "board stack":
                self.doing("store", f"Storing {amount} boards in the {name}", where)
            self.put_away(serial, amount, chest, what)
            stored += amount
        log(f"stored {stored} {'boards' if what == 'board stack' else what + '(s)'} in the {name}")
        if what != "board stack":
            return 0
        self.stats["stored"] = self.stats.get("stored", 0) + stored
        return stored

    def to_stockpile(self, pile: dict, stacks: list) -> int:
        """The board stacks into the home's Resource Stockpile (stockpile.deposit; one target for
        each pouch holding boards, stockpile.targets, user 2026-10-05), declared to the ledger
        first. Returns the boards added (those that left the pack); a target it didn't take aborts
        the run with the rest still in the pack."""
        serial, where = int(pile["serial"], 16), tuple(pile["pos"][:2])
        if self.wait_for(lambda s: self.item(s, serial) is not None, 3.0) is None:
            raise Abort(f"the resource stockpile {pile['serial']} isn't in view at home")
        if cheb(self.link.pos(self.link.state()), where) > stockpile_mod.STOCKPILE_RANGE:
            self.doing("store", "Going to the resource stockpile", where)
            self.mover.walk_to(lambda: where, stockpile_mod.STOCKPILE_RANGE, "to the resource stockpile")
        total = sum(it.get("amount") or 1 for _, it in stacks)
        self.doing("store", f"Adding {total} boards to the resource stockpile", where)
        for s, _ in stacks:
            self.ledger.expect(("moved_out", s))     # into our own stockpile: not theft
        st = self.state()
        aims = stockpile_mod.targets(st["world"], [s for s, _ in stacks], self.backpack(st))
        try:
            res = stockpile_mod.deposit(escape_mod.LinkIO(self.link), self.human, serial, aims)
        except stockpile_mod.StockpileError as e:
            raise Abort(f"resource stockpile: {e}")
        left = sum(it.get("amount") or 1 for _, it in self.in_pack(self.state(), BOARDS))
        added = total - left                          # only what the server took left the pack
        self.stats["stored"] = self.stats.get("stored", 0) + added     # a stop below still counts these
        self.stats["stockpiled"] = self.stats.get("stockpiled", 0) + added   # the Jobs page's "boards stored"
        log(f"added {added} boards to the resource stockpile ({sum(a['items'] for a in res['added'])} stack(s), "
            f"{len(res['added'])} target(s))")
        if not res["ok"]:
            raise Abort(f"resource stockpile: {res['error']}; {left} board(s) left in the pack")
        return added

    def spent_pouches(self, st) -> list[int]:
        """Trapped pouches we set off ourselves this run, gone off and empty."""
        return [s for s, p in pouch.pack_pouches(st["world"], self.backpack(st)).items()
                if s in self.pops.own and not p["live"] and not pouch.contents(st["world"], s)]

    def put_away(self, serial: int, amount: int, chest: int, what: str):
        """Lift `serial` out of the pack and drop it into the open chest (declared to the ledger)."""
        self.human.wait("use")
        self.ledger.expect(("moved_out", serial))    # into our own chest: not theft
        self.link.act(actions.lift(serial, amount))
        self.human.wait("drag")
        self.link.act(actions.drop(serial, DROP_AUTO, DROP_AUTO, 0, 0, chest))
        pack = self.backpack(self.link.state())
        if self.wait_for(lambda s: serial not in ledger_mod.pack_items(s, pack), 4.0) is None:
            raise Abort(f"{what} 0x{serial:08X} did not leave the backpack")

    # ------------------------------------------------------------ trips
    def episode(self, row):
        self.memory.episode(self.JOB, row)

    def trip(self, n) -> bool:
        """One trip from home to home: a leg at the run's spot, and, when a leg ends early (its
        trees ran dry or all wait on creatures, or a threat recalled us home) with less carried
        than the plan would risk, more legs at other spots by the home rune library without
        storing at home in between (library hops, docs/LUMBER_LOOP.md §6, user decision 2026-10-07; at most
        --hops). Each leg is one episode row of its spot (leg). Returns whether it hopped: the
        run then ends after this trip and the overseer plans the next."""
        hops = 0
        while True:
            hop = self.leg(n, hops)
            if hop is None:
                return hops > 0
            hops += 1
            self.hop_to(hop)

    def leg(self, n, hops: int) -> dict | None:
        """One leg of trip n: from home out to the grove (go_out) and harvest (logs into the trapped
        pouch) -> home to the landing (come_home, phase 'to_room') -> convert (the pouch set off and
        opened) -> store the boards in the house's stockpile or chest; or, ended early, home and on to the
        next spot (try_hop: returns the hop, storing waits for a later leg). The run ends at home.
        A monster escape in any phase is followed by that phase again
        (the harvest goes on at the next stand out of reach); an abort while harvesting
        stashes the loose logs in the pouch first when that's safe (salvage). Every leg
        leaves an episode row, an aborted one too (outcome 'aborted' + why; 'hopped' when it
        went on to another spot): leaving those out would flatter exactly the spots where trips
        get cut short."""
        self.stats = dict(self.pre_stats)
        self.pre_stats = {}
        self.trip_n = n
        self.escapes, self.danger, self.escaped_from = 0, {}, {}
        self.mover.danger = {}
        self.run_arrived, self.creature, self.avoided = None, self.new_creature_tally(), set()
        self.recent_guards, self.dropped_trees, self.no_route, self.switch_tree = {}, {}, set(), None
        self.recalled_home, self.waypost_seen = False, False
        self.faction_first, self.faction_watched = {}, set()
        self.hops_done = hops
        # the trip began with resupply_home (run): its time and steps are the trip's overhead too
        t0, s0, b0 = self.pre_trip or (time.time(), self.mover.steps, self.mover.blocked_count)
        self.pre_trip = None
        self.trip_t0 = t0
        self.timing = {"walk_out_s": None, "chop_s": 0.0, "tree_walk_s": 0.0, "lockout_s": 0.0, "stationary_s": 0.0}
        self.travel, self.players_seen, self.hatchet_worn = [], {}, None
        self.suspects, self.pouches_used = {}, 0
        self.trk.reset()
        phases = {}
        st = self.link.state()
        snap = self.snapshot(st)
        self.reagents0 = self.supplies_now(st)["reagents"]
        woods0 = self.ledger.summary(kind="log")          # carried in: an earlier leg's logs are its own
        carried_in = self.count(st, self.YIELD)
        outcome, why, hop = "aborted", None, None

        def timed(name, fn, retry=True):
            t = self.clock()                    # a pause of the agent gate isn't the phase's time
            try:
                return self.guarded(fn) if retry else fn()
            finally:
                phases[name] = round(phases.get(name, 0.0) + self.clock() - t, 1)

        try:
            try:
                timed("harvest", self.harvest_trip)
                early = self.ended_early()
                if early:
                    hop = self.try_hop(early, timed, recall=True)
            except Unsafe as e:
                if self.recalled_home and self.at_home(self.link.state()):
                    hop = self.try_hop(str(e), timed, recall=False)
                    if hop is None:
                        self.home_after_recall(e, timed)
                if hop is None:
                    raise
            except Abort as e:
                self.salvage(e)
                if self.stats.get("dry") and self.unsafe_stop(e) is None:
                    hop = self.try_hop(str(e), timed, recall=True)
                    if hop is None and self.at_home(self.link.state()):
                        self.home_after_recall(e, timed)
                if hop is None:
                    self.home_on_abort(e, timed)
                    raise
            if hop is not None:
                outcome, why = "hopped", hop["why"]
                return hop

            def home_phase():               # convert at home: the logs stay in the pouch until then
                timed("to_room", self.come_home, retry=False)
                timed("convert", self.convert, retry=False)
                timed("store", self.store, retry=False)
            self.guarded(home_phase)        # an escape on the way: home again
            outcome = "stored"
        except BaseException as e:
            why = str(e) if isinstance(e, Abort) else f"{type(e).__name__}: {e}"
            raise
        finally:
            if self.break_due:
                self.stats["break_due"] = True
            if self.finish_requested:
                self.stats["stop_requested"] = True
            if self.staff_wait:
                self.stats["staff_wait"] = True
            woods = self.stats.get("woods") or (self.ledger.summary(kind="log") if outcome == "hopped" else None)
            if woods is not None:           # this leg's logs by wood: what it carried in isn't its own
                woods = {w: n - woods0.get(w, 0) for w, n in woods.items() if n - woods0.get(w, 0) > 0}
            row = {"loop": self.JOB, "spot": self.k["spot"]["id"], "trip": n, "outcome": outcome, "why": why,
                   "t_start": round(t0, 1), "t_end": round(time.time(), 1), "phases_s": phases,
                   **{k: None if v is None else round(v, 1) for k, v in self.timing.items()},
                   "steps": self.mover.steps - s0, "blocked": self.mover.blocked_count - b0,
                   "doors_opened": self.mover.doors_opened,
                   "human_session": dict(self.human.stats), **snap,
                   **self.leg_row(snap), "carried_end": self.carried(),
                   **self.trip_end(snap), "tracking": self.trk.tally(), "creature": dict(self.creature),
                   **self.stats, "leg": hops + 1, "carried_in": carried_in}
            if woods is not None:
                row["woods"] = woods
            if hop is not None:
                row["hop"] = {k: hop.get(k) for k in ("spot", "logs_per_trip", "carried", "gain_logs", "mode")}
                if "carried_ore" in hop:                 # the mining runner's raw ore carried on
                    row["hop"]["carried_ore"] = hop["carried_ore"]
            self.episode(row)
            log(f"trip {n} leg {hops + 1} {outcome}: {row}")
        self.doing("trip_done", self.trip_done_text(n))
        return None

    def leg_row(self, snap) -> dict:
        """The trip row's tool entry (leg): the hatchet at the start and whether it was in hand chopping."""
        return {"hatchet": row_hatchet(snap["hatchet"], self.hatchet_worn)}

    def trip_done_text(self, n) -> str:
        """The visualizer's line when a trip ends at home (leg)."""
        return f"Trip {n} done: {self.stats.get('logs', 0)} logs, {self.stats.get('stored', 0)} boards stored"

    def ended_early(self) -> str | None:
        """Why the harvest ended before its quota with no break due (a library hop may follow), or None."""
        if self.ending or self.stats.get("logs", 0) >= self.args.logs_per_trip:
            return None
        if self.stats.get("dry"):
            return f"the area ran dry at {self.stats.get('logs', 0)} logs"
        if self.stats.get("creature_blocked"):
            return f"every tree left was within a creature's reach at {self.stats.get('logs', 0)} logs"
        return None

    def hop_blocked(self, st) -> str | None:
        """Why no library hop may follow this leg, or None: --hops used up, a break due, the agent
        gate closed, possible staff, a speech hold, no way home, dead or hurt (below HOP_MIN_HITS
        of max), or no live trapped pouch to carry the logs in."""
        me = st["world"].get("self") or {}
        gate = (self.link.last or {}).get("gate") or {}
        hits, hits_max = me.get("hits"), me.get("hits_max")
        if self.hops_done >= self.args.hops:
            return f"--hops {self.args.hops} used"
        if self.ending:
            return self.ending
        if gate.get("blocked"):
            return f"agent gate closed ({gate.get('reason')})"
        if alerts.open_gm(self.memory):
            return "possible staff nearby (gm_suspected open)"
        if self.holding:
            return "speech hold"
        if self.recall_book is None:
            return "no recall book"
        if me.get("dead"):
            return "dead"
        if hits is not None and hits_max and hits < HOP_MIN_HITS * hits_max:
            return f"hurt ({hits}/{hits_max} hits)"
        if self.log_pouch(st) is None:
            return "no live trapped pouch for the logs"
        return None

    def try_hop(self, reason: str, timed, recall: bool) -> dict | None:
        """The leg ended early (`reason`): home (recall: by our book, else an escape recall already
        landed us there), then ask the plan (lumber_opt.plan_from_store with what we carry; hop_choice)
        whether to go on to another spot from the rune library. The hop, or None: storing as before
        (hop_blocked, the recall home failed, or storing first is worth more). hop_blocked is asked
        again after the plan: a spell cast before an escape recall can land at home (live 2026-10-06,
        -31 0.4 s after the landing), and the plan takes seconds. The decision runs like storing
        (home_after_recall): settled first and in mode 'salvage', where only players and death count,
        so a creature or a spell that followed us home doesn't stop the run at the landing (live
        2026-10-13 a resting horse blamed for a spell crashed `lumber-20261013-161548-a508`; 2026-10-14
        lxl's reflected spell stopped `lumber-20261014-112045-b23a` there with 1201 logs carried). A
        `hop` job event either way."""
        why_not = self.hop_blocked(self.link.state())
        if why_not is None and recall:
            try:
                timed("hop_home", self.go_home, retry=False)
            except Abort as x:
                why_not = f"recall home: {x}"
        if why_not is not None:
            log(f"no library hop ({reason}): {why_not}")
            return None
        self.settle_at_home()
        mode, self.mode = self.mode, "salvage"
        try:
            st = self.link.state()
            carried = self.count(st, LOGS)
            self.doing("hop_plan", f"Home with {carried} logs: another spot, or store first?")
            out = lumber_opt.plan_from_store(self.memory, st["world"], self.self_serial(st), self.link.pos(st),
                                             self.facet_now(st), seeds_path=self.args.spots, carried=carried,
                                             hop_from=self.k["spot"]["id"], home=self.home)
            st = self.link.state()
            hop = out.get("hop")
            why_not = self.hop_blocked(st) or (None if hop else (out.get("hop_why") or out.get("error")))
            if why_not is None:                     # the leg's quota in hatchet uses (hatchets_ready's rule)
                have, need = sum(n for n, _ in self.hatchet_uses(st).values()), self.uses_needed(hop["logs_per_trip"])
                if have < need and (not self.hatchets_out or have <= 0):
                    why_not = f"the hatchets hold {have} uses, the hop's quota may take {need}: storing first"
                elif have < need:
                    # home's top-up already came up short this run (live 2026-11-21 16:57-17:03: three runs ended at
                    # home on tracked reds instead of hopping, the shelf out of hatchets): storing first gains none
                    log(f"hatchets: {have} uses for the hop's {need}; the house had no more at the last top-up: "
                        f"hopping anyway")
        finally:
            self.mode = mode
        data = {"trip": self.trip_n, "from": self.k["spot"]["id"], "reason": reason, "carried": carried,
                "hop": hop if why_not is None else None, "why_not": why_not}
        self.memory.job_event(self.JOB, "hop", data, **self._where(st))
        if why_not is not None:
            log(f"no library hop ({reason}): {why_not}")
            return None
        self.settle_at_home()
        log(f"library hop ({reason}): on to {hop['spot']} with {carried} logs, quota {hop['logs_per_trip']} "
            f"(worth {hop['gain_logs']} logs more than storing first)")
        return {**hop, "why": reason}

    def hop_to(self, hop: dict):
        """The run's spot becomes the hop's (its area, trees, PvP flag; lumber_opt.spot_knowledge over
        the common knowledge): its landing, quota and timeout; per-spot threat memory starts over."""
        spot = lumber_opt.load_spots(self.memory, self.args.spots)[hop["spot"]]
        self.k = lumber_opt.spot_knowledge(self.know_base, spot)
        self.facet = self.k["facet"]
        self.out_landing = None
        self.args.logs_per_trip = hop["logs_per_trip"]
        self.deadline = max(self.deadline, self.clock() + hop["timeout_s"])
        self.afield = False
        self.escaped, self.counted, self.sighted = set(), set(), {}
        self.faction_first, self.faction_watched, self.waypost_seen = {}, set(), False
        self.doing("hop", f"Going on to {spot.get('name') or hop['spot']} with {hop['carried']} logs")

    def settle_at_home(self):
        """Home after a recall: the hits it cost are dealt with (check_guards' "hit points dropped"
        counts from here), and whoever swung or cast at us stayed behind."""
        hits = self.link.state()["world"]["self"].get("hits")
        self.watch.acknowledge(hits=hits)
        self.start_hits = hits
        self.swingers.clear()
        self.spelled.clear()

    def home_on_abort(self, e: Abort, timed):
        """A plain abort (not a threat stop) that leaves us away from home, alive, with the
        recall book: recall home, then to the landing, convert and store (home_after_recall), so a run
        never ends standing in the field (live 2026-10-06, lumber-20261006-101348-70b3: a world
        save delayed the recall out past the arrival wait, the retry needed the tome left behind,
        and the run exited at the landing; a snow elemental killed Dan 15 s later). Recall
        failures are logged; the abort stands either way. A failed recall is tried again ABORT_RECALL_WAIT_S later,
        ABORT_RECALL_TRIES in all (a server freeze outlasting the book's gump wait)."""
        st = self.link.state()
        if self.recall_book is None or self.at_home(st) or (st["world"].get("self") or {}).get("dead"):
            return
        log(f"aborting away from home ({e}): recalling home first")
        for n in range(1, ABORT_RECALL_TRIES + 1):
            a = self.watch.update(st, recall_s=RECALL_S, margin_s=THREAT_MARGIN_S)
            try:
                fail = self.recall_out(st, a, None, {}, pk=False, why=f"abort away from home: {e}",
                                       what="an abort in the field")
            except Unsafe as u:
                self.home_after_recall(u, timed)
                return
            except Abort as x:
                fail = str(x)
            if n == ABORT_RECALL_TRIES:
                log(f"recall home after the abort: {fail}")
                return
            log(f"recall home after the abort: {fail}; again in {ABORT_RECALL_WAIT_S:.0f} s ({n}/{ABORT_RECALL_TRIES})")
            time.sleep(ABORT_RECALL_WAIT_S)
            st = self.link.state()
            if self.at_home(st) or (st["world"].get("self") or {}).get("dead"):
                return

    def home_after_recall(self, e: Abort, timed):
        """An escape recall (a creature's or a player's, recall_out) landed us home: the danger
        stayed behind, so to the landing, convert and store as a finished trip would, then
        the stop goes on (Seer6, 2026-10-05: boxed-in and red-sighting recalls left run after run
        at the landing, ~1380 logs unconverted). It runs in mode 'salvage' (only players and death
        count): a spell cast before the recall can still land on us at home (live 2026-10-06,
        lumber-20261006-111829-94a3: a PK's Explosion went off on Dan 0.4 s after the landing,
        -31), and that must not keep us from storing. A failure here is logged and the stop stands
        either way. Also the storing after a leg whose library hop didn't happen (try_hop)."""
        log(f"home ({e}); to the landing to convert and store before stopping")
        self.settle_at_home()
        mode, self.mode = self.mode, "salvage"
        try:
            timed("to_room", self.come_home, retry=False)
            timed("convert", self.convert, retry=False)
            timed("store", self.store, retry=False)
        except (Abort, Escape) as e2:
            log(f"after the recall home: {e2}")
        finally:
            self.mode = mode

    def trip_end(self, snap: dict) -> dict:
        """The rest of the trip row (docs/LUMBER_LOOP.md "What the optimizer learns
        from"): Lumberjacking at the end and the gain, the weight carried, the travel
        legs and their time, the supplies used (library and own book charges, recall
        casts, reagents gone from the pack), the players seen (crowding) and the uses
        left on the hatchet as last seen in its label."""
        out = {"travel": self.travel, "travel_s": round(sum(leg.get("s") or 0.0 for leg in self.travel), 1),
               "players_seen": len(self.players_seen),
               "players": sorted({n for n in self.players_seen.values() if n})[:10]}
        tries = [(leg, t) for leg in self.travel for t in leg["tries"]]

        def by_library(leg):                # out by a rune library's tome (its charges), not our own book
            return leg["leg"] == "out" and (leg.get("landing") or {}).get("source") == "library"
        out["supplies"] = {
            # a charge is spent when the recall lands [INFERENCE: RunUO takes it in the spell's effect]
            "library_charges": sum(1 for leg, t in tries if t[0] == "charge" and t[1] is None and by_library(leg)),
            "own_charges": sum(1 for leg, t in tries if t[0] == "charge" and t[1] is None and not by_library(leg)),
            "recall_casts": sum(1 for _, t in tries if t[0] in escape_mod.SPELL_METHODS),
            "trapped_pouches": self.pouches_used}
        hatchet = (snap.get("hatchet") or {}).get("serial")
        try:
            st = self.link.state()
            me = st["world"].get("self") or {}
            skill = lumber_opt.skill_value(me, self.SKILL)
            out["skill_end"] = skill
            if skill is not None and snap.get("skill") is not None:
                out["skill_gain"] = round(skill - snap["skill"], 1)
            out["weight_end"] = me.get("weight")
            now = self.supplies_now(st)["reagents"]
            out["supplies"]["reagents_used"] = {k: n - now.get(k, 0) for k, n in self.reagents0.items()
                                                if n - now.get(k, 0) > 0}
        except (OSError, ValueError, KeyError, Abort):
            pass
        if hatchet is not None:      # the newest "(N uses remaining)" label of it (clicked by anyone)
            out["hatchet_uses_seen"] = self.memory.uses_seen(int(hatchet, 16))
        return out

    def carried(self) -> dict | None:
        """Logs and boards left in the backpack (what a death now would lose)."""
        try:
            st = self.link.state()
            return {k: self.count(st, g) for k, g in self.CARRIED.items()}
        except (OSError, ValueError, KeyError, Abort):
            return None

    def salvage(self, e: Abort):
        """Carried wood stays protected: before a harvest abort ends the run, the loose
        logs go into the trapped pouch (stash), or, with no live pouch left, the logs are
        converted to boards as before; unless stopping at once is safer (unsafe_stop).
        Only players and death interrupt it (mode 'salvage': no timeout, HP,
        creature or speech checks); a failure is logged, not raised."""
        why = self.unsafe_stop(e)
        if why:
            log(f"stopping at once, logs not converted: {why}")
            return
        try:
            st = self.link.state()
            if not self.in_pack(st, LOGS):
                return
            self.mode = "salvage"
            if self.log_pouch(st) is not None:
                log(f"keeping the carried logs in the trapped pouch before stopping ({e})")
                self.stash_now()
                return
            log(f"converting the carried logs before stopping ({e})")
            self.convert()
        except Abort as x:
            log(f"could not stash or convert the carried logs: {x}")
        finally:
            self.mode = "work"

    def unsafe_stop(self, e: Abort) -> str | None:
        """Why the run must stop without converting first, or None: a player/red
        threat, death or a captcha restriction (Unsafe), the agent gate closed
        (kill, daily budget), an open gm_suspected juncture, or a speech hold
        (the overseer has control)."""
        if isinstance(e, Unsafe):
            return str(e)
        gate = (self.link.last or {}).get("gate") or {}
        if gate.get("blocked"):
            return f"agent gate closed ({gate.get('reason')})"
        if alerts.open_gm(self.memory):
            return "possible staff nearby (gm_suspected open)"
        if self.holding:
            return "speech hold: the overseer has control"
        return None

    def run(self):
        st = self.link.wait(lambda s: s["movement"]["pos"] is not None
                            and s["movement"]["self_serial"] is not None, 5.0)
        if st is None:
            raise Abort("proxy has no player position yet (log in first)")
        self.memory.char_serial = int(st["movement"]["self_serial"])   # tags our rows; scopes our reads
        st = self.link.wait(lambda s: (s["world"].get("self") or {}).get("name"), 5.0)
        if st is None:
            raise Abort("the proxy doesn't know the character's name yet (it keys the home: harness/data/homes.json)")
        self.home = self.find_home(st)          # before the first threat check: at home it ignores creatures outside
        self.guarded(lambda: self.check_guards(self.link.state()))
        if not self.at_home(st):                # at home resupply_home's hatchets_ready tops up from the shelf/chest first
            self.hatchet(st, self.want_hatchet)
        self.books = self.read_books(st)
        self.recall_book = self.prepare_recall(self.link.state())
        self.guarded(lambda: self.track_ensure("start"))   # its human pauses watch for threats (pause)
        # routes bend around where hostile creatures were seen lately (travel_guard)
        self.mover.danger_tiles = travel_guard.remembered_tiles(self.memory, self.facet, self.link.pos(st)[:2])
        if self.args.flee_drill:
            self.flee_drill()
            self.doing("done", "Flee drill done; waiting at home")
            return
        for n in range(1, self.args.trips + 1):
            if not self.staff_wait and alerts.open_gm(self.memory):   # the user hasn't acked it: no trip out
                self.staff_wait = True
            if self.ending:                          # asked between trips: no new one
                log(f"{self.ending}: no trip {n}; waiting at home")
                self.doing("done", f"Stopped before trip {n} ({self.ending}); waiting at home")
                return
            st = self.link.state()
            soon = (st.get("gate") or {}).get("next_break_in_s")
            if soon is not None and 0 < self.args.break_soon_min and soon <= self.args.break_soon_min * 60 \
                    and self.at_home(st):
                self.break_due = True                # a trip now would turn back at the break due right away
                log(f"break due in {soon / 60:.0f} min: too soon for trip {n}; stopping for the break first "
                    f"(ctl break), then run again")
                self.doing("break_due", f"Break due in {soon / 60:.0f} min: no trip {n}; waiting at home for the break")
                return
            self.trip_n = n                          # intents from here on are this trip's
            self.pre_trip = (time.time(), self.mover.steps, self.mover.blocked_count)
            self.guarded(self.resupply_home)    # the loadout from the storage shelf at home; no hatchet: no trip
            self.guarded(self.mount_home)       # ride out on our pet
            self.guarded(lambda: self.pouch_ready(self.link.state()))  # a trip uses a trapped pouch up: none left, no trip
            hopped = self.trip(n)
            if self.break_due:
                log(f"break due: {self.HOME_DONE} after trip {n}; stopping for the break (ctl break)")
                self.doing("break_due", f"Break due: {self.HOME_DONE}; waiting at home for the break")
                return
            if self.finish_requested:
                log(f"stop requested: {self.HOME_DONE} after trip {n}; the run ends here, at home")
                self.doing("done", f"Stop requested: {self.HOME_DONE} after trip {n}; waiting at home")
                return
            if self.staff_wait:
                log(f"possible staff open: {self.HOME_DONE} after trip {n}; the run ends here, at home, until the "
                    f"user acks gm_suspected")
                self.doing("done", f"Possible staff: {self.HOME_DONE} after trip {n}; waiting at home for the user")
                return
            if self.cap_near:
                log(f"daily cap near: {self.HOME_DONE} after trip {n}; the run ends here, at home")
                self.doing("done", f"Daily cap near: {self.HOME_DONE} after trip {n}; waiting at home")
                return
            if hopped and n < self.args.trips:
                # the trip moved on to other spots: the run's own trips no longer fit; the overseer plans afresh
                log(f"trip {n} hopped to {self.k['spot']['id']}: the run ends here, at home")
                self.doing("done", f"Finished after trip {n} (library hops); waiting at home")
                return
        log(f"loop complete: {self.args.trips} trip(s); waiting at home")
        self.doing("done", f"Finished: {self.args.trips} trip(s); waiting at home")


def stop_intent(loop, text):
    """Last words for the visualizer; the proxy may already be gone."""
    try:
        loop.doing("stopped", text[:200])
    except (OSError, ValueError, Abort):
        pass


def common_args(ap):
    """The arguments every harvest runner built on LumberLoop takes (lumber, loop_mining.py); main()
    and loop_mining.main add their own (--spots, --loop, quota and tool options)."""
    ap.add_argument("--spot", required=True,
                    help="spot id (`ctl lumber spots` / `ctl mining spots`)")
    ap.add_argument("--witcher", default=places.WITCHER, help="Witcher rune table (tests: a simulated library)")
    ap.add_argument("--libraries", default=places.LIBRARIES, help="rune library table (tests: a simulated library)")
    ap.add_argument("--homes", default=home_mod.HOMES,
                    help="homes by character name: landing, home rune, library rune, chest (tests: a simulated home)")
    ap.add_argument("--trips", type=int, default=1)
    ap.add_argument("--flee-drill", action="store_true",
                    help="no harvest: out to --spot as a trip goes, then the run to the nearest guarded place as from "
                         "a player (urgent legs, potions on the run), 'guards' there and the recall home (flee_drill)")
    ap.add_argument("--flee-from", type=int, nargs=2, metavar=("X", "Y"),
                    help="with --flee-drill: walk to this tile at the spot first and run from there")
    ap.add_argument("--hops", type=int, default=3,
                    help="hops per trip to another spot when a leg ends early; 0 = never")
    ap.add_argument("--max-attempts-per-stand", type=int, default=60,
                    help="Smart Harvest attempts at one stand before moving on even though the server still "
                         "chops (a stay normally ends at 'nothing nearby'; Stationary Penalty repositions "
                         "happen in between)")
    ap.add_argument("--attempt-timeout", type=float, default=10.0)
    ap.add_argument("--human", choices=sorted(PROFILES), default="normal",
                    help="human-texture profile (humanize.py); 'off' for deterministic tests")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--no-map", action="store_true",
                    help="plan on walk memory only (offline tests against simulated worlds)")
    ap.add_argument("--guard-markers", default=guards.MARKERS,
                    help="the client's Banks_and_Healers.xml: its bank markers are guarded places for a run to the "
                         "guards (offline tests point it at their own file)")
    ap.add_argument("--human-fast", type=float, default=1.0,
                    help="scale human delays (offline tests of the normal profile only)")
    ap.add_argument("--captcha-timeout", type=float, default=600.0)
    ap.add_argument("--captcha-max-strikes", type=int, default=2,
                    help="wrong auto-solve answers tolerated before the pause + beep fallback")
    ap.add_argument("--captcha-beep-s", type=float, default=30.0)
    ap.add_argument("--quiet", action="store_true", help="no handoff sound (tests)")
    ap.add_argument("--harvest-aspect", choices=("ensure", "off"), default="ensure",
                    help="before heading out each trip, make sure the six worn armor pieces carry the Harvest "
                         "aspect (its hue); activate it through the [aspect menu when one doesn't (5 Arcane "
                         "Essence); a missing piece or failure is a low_supplies juncture, the trip goes on")
    ap.add_argument("--aspect-read", choices=("trip", "off"), default="trip",
                    help="with the Harvest suit worn, read the [aspect menu before each trip and record the armor "
                         "aspect's tier and xp in the trip row (lumber_opt ties logs per success to it)")
    ap.add_argument("--resupply", choices=("on", "off"), default="on",
                    help="before each trip at home, top up the loadout from the house's storage shelf (shelf.py); "
                         "the guild house's on the way out by a library row when the house's lacks something")
    ap.add_argument("--break-soon-min", type=float, default=BREAK_SOON_MIN,
                    help="start no trip when the agent gate's next break is due within this many minutes (agent "
                         "time): the run ends at home for `ctl break` instead; 0 = off")
    ap.add_argument("--mount", choices=("on", "off"), default="on",
                    help="before each trip at home, ride our pet (mount.py): the one remembered, else the pet "
                         "whose menu offers Release; a ghost needs a healer or a stable master")
    ap.add_argument("--track", choices=("reds", "off"), default="reds",
                    help="keep Tracking's Hunting mode on murderer players all run (tracking.py); murderer hits "
                         "within --track-react-range at a pvp spot send us home like a red in view")
    ap.add_argument("--track-react-range", type=int, default=100,
                    help="tiles (Chebyshev to the tracking arrow) within which a tracked red triggers the escape "
                         "(a known PK triggers it at any distance); farther ones (reds in their houses) are logged "
                         "only. 100 since 2026-10-14 (user, after Thugnificent was tracked at 97 and killed Dan: of 75 "
                         "hits beyond 80 on record, 7 at 81-99 tiles came into view within 2 min); 80 before (user "
                         "decision 2026-10-03, after a mounted red covered 55 tiles in ~5.5 s; back to 80 on "
                         "2026-10-09 after a day at 60: red "
                         "'mauna kea' was tracked at 68 tiles, logged only, and killed Dan 10 s later)")
    ap.add_argument("--track-retry-s", type=float, default=30.0,
                    help="at most one try to turn Hunting back on per this many seconds")
    ap.add_argument("--creature-recall-at", type=float, default=0.6,
                    help="damage from a creature with hits at or above this fraction of max: walk out of its reach "
                         "and chop on; below it (or two attackers, a re-hit soon after the walk-away, no escapes "
                         "left): recall home (LUMBER_LOOP.md §13 'Running from a creature')")
    ap.add_argument("--creature-rehit-s", type=float, default=10.0,
                    help="damage within this many seconds of arriving from a walk-away sends us home")
    ap.add_argument("--timeout", type=float, default=3600.0)
    ap.add_argument("--max-blocked", type=int, default=20)
    ap.add_argument("--control-port", type=int, default=25941)
    ap.add_argument("--state-port", type=int, default=25942)
    ap.add_argument("--char", default=None,
                    help="character selector (name or 0xSERIAL); required by the proxy when several "
                         "characters are logged in")
    ap.add_argument("--memory", default=DEFAULT_DB,
                    help="harness memory (SQLite, docs/MEMORY.md): walk memory, harvest nodes, episodes")


def run_loop(args, loop_cls, load_spots, spot_knowledge):
    """Run `loop_cls` (LumberLoop or a subclass) at args.spot: the common knowledge (--loop), the
    spot from `load_spots` made into the runner's knowledge by `spot_knowledge`; exits 0 or 1."""
    with open(args.loop, encoding="utf-8") as f:
        base = json.load(f)
    know = base
    memory = Memory(args.memory)
    places.use(args.witcher, args.libraries)
    spots = load_spots(memory, args.spots)
    spot = spots.get(args.spot)
    why = None
    if spot is None:
        why = f"unknown spot {args.spot!r}; known: {', '.join(sorted(spots))}"
    elif spot["status"] == "disabled":
        why = f"spot {args.spot} is disabled" + (f": {spot['reason']}" if spot.get("reason") else "")
    else:
        try:
            know = spot_knowledge(base, spot)
        except ValueError as e:
            why = str(e)
    if why:
        log(f"ABORTED: {why}")
        memory.close()
        sys.exit(1)
    link = Link(args.control_port, args.state_port, char=args.char)
    loop = loop_cls(link, memory, know, args, base)
    code = 0
    try:
        loop.run()
    except Abort as e:
        log(f"ABORTED: {e}")
        code = 1
        stop_intent(loop, f"Stopped: {e}")
    except BaseException as e:
        stop_intent(loop, f"Crashed: {type(e).__name__}: {e}")
        raise
    finally:
        memory.close()
    sys.exit(code)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    common_args(ap)
    ap.add_argument("--spots", default=lumber_opt.SEEDS, help="seed spot file (tests)")
    ap.add_argument("--logs-per-trip", type=int, default=15)
    ap.add_argument("--hatchet", default=None,
                    help="use only a hatchet of this material[+quality], e.g. copper or copper+exceptional "
                         "(harness/data/hatchets.json); default: the worn one, else the shallowest in the pack")
    ap.add_argument("--max-trees", type=int, default=0, help="candidate trees per trip (0 = every one in the area)")
    ap.add_argument("--regrow-min", type=float, default=lumber_opt.REGROW_DEFAULT_MIN,
                    help="skip a tree for this long after it ran dry or a stand by it said nothing nearby "
                         "(`ctl lumber plan` passes the "
                         "estimate from harvest memory)")
    ap.add_argument("--loop", default=os.path.join(DATA, "loops", "lumber.json"),
                    help="common lumber knowledge (texts, captcha, conversion); the spot adds the venue")
    run_loop(ap.parse_args(), LumberLoop, lumber_opt.load_spots, lumber_opt.spot_knowledge)


if __name__ == "__main__":
    main()
