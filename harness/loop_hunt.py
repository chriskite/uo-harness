"""Hunt loop runner: fight monsters at one spot, heal, loot, leave when hurt (docs/HUNT_LOOP.md).

Built for New Player Dungeon mongbats (user decision 2026-10-01: thresholds are task
arguments). The character stands on --fight-spot (default: --spot, the NPD exit tile)
and fights what comes; leaving is war mode off, a walk back to --spot, one step in
--exit-dir onto the exit teleporter.

A fight spot away from the exit (user request 2026-10-03: deeper in the NPD than the
crowded entrance): each visit walks there with the Mover; the pull range, the corpse
range and the idle return are measured from it. The Mover never routes over a known
teleporter tile (memory `teleporters`, learned by walking onto one; the runner adds
the tile one --exit-dir step from --spot for the session), so the walks avoid the NPD
arrival tile (5536,530), itself an exit teleporter. The walk out under attack takes
time and nothing heals on it, so --leave-at is raised by --leave-per-step per step of
the planned route back to --spot (measured on arrival each visit), at most to
--heal-at - LEAVE_HEAL_GAP (heals still go out above it) and never below --leave-at;
a survival leave from a fight spot runs (Mover urgent: no pauses or sidesteps).

Targets come only from the live world model (world.mobiles holds what the stock
client still has: dead and out-of-range mobiles are pruned, docs/WORLDMODEL.md) and
pass the same monsters-only guard as `ctl act attack` (combat.attackable:
threats.identify monster, notoriety 3-6, on screen). A mob attacking us
(attackers(), below) comes first, the one with the lowest hits; otherwise the nearest
within --pull-range of the fight spot. The state is re-read right before every cast and
every target answer; a target that is no longer live is never targeted (the cursor
is cancelled with the stock Esc packet instead; ANTICHEAT.md §10 A12).

Packets are the stock client's (combat.py): war mode on (0x72), 0x34 unless a status
request is outstanding, 0x05; spells are 0xFF sub 4 then 0x6C; loot is 0x06 on the
corpse, then 0x07 lift + 0x08 drop per item, gold first; war mode off when nothing
is near. Pacing comes from humanize.Human. A blue corpse (0xDEAD notoriety 1: another
player's kill) gets nothing; a refused open stops the loot (docs/HUNT_LOOP.md "Loot rights").

Rules (all CLI arguments): heal below --heal-at (healing.py: a heal potion whenever
one can be drunk, else Heal or Greater Heal by the missing hits, Greater Heal from
--gheal-min-missing); the attack spell while mana >= --mana-reserve + its cost and
its reagents (or a spellstone) are in the backpack (combat.can_cast), else melee;
leave below --leave-at (plus a fight spot's route margin), or below --leave-multi-at
with two or more attackers, or when a hostile player comes close. Outside, rest (Heal
/ Greater Heal when one can be cast, no potions; else natural regeneration) to
--rest-to and go back in
(--rest-to 0: stop after leaving). The run ends outside (an idle character in the
NPD gets killed). A spell the server answers with "More reagents are needed for
this spell." (cliloc 502630: our reagent count was wrong) isn't cast again until
the next visit.

Attackers (attackers()): a mob whose 0x2F swing at us is recent; but Outlands has
never sent one (threats.py docstring), so live also: the mob our own latest swing
is at (the server turns us on whoever attacks us: live 2026-10-03 our character
swung at a mongbat that hit it while the runner was engaged on a frog 12 tiles
off), and a war-mode creature adjacent to us while we took "-N" damage within
SWING_RECENT_S.

Pinned targets (live 2026-10-03): a target engaged at 12 tiles (--pull-range above
10; no spell beyond SPELL_RANGE, no walking to melee) kept the runner idle for 2.5
min; a harpy at 10 tiles answered every Lightning with "Target cannot be seen."
for over a minute. One rule for both: an engaged target that is neither adjacent
nor took damage for PIN_S is dropped and skipped for SKIP_S unless it attacks us.
--pull-range is capped at SPELL_RANGE.

Weapon (live 2026-10-03): the item on layer 1/2 at the start is kept in hand. Each
Lightning cast moved Shackleworth's prismatic staff (an arcane staff; wiki Arcane:
casting while wielding one needs Arcane, Magery and Wrestling 80) into the pack. So
with an arcane staff and any of those skills below 80, or once a cast of ours put the
weapon away: no attack spell (melee with it), and inside no heal spell while a heal
potion is in the pack (wait for its cooldown). Whenever the weapon is in the pack it
is put back on with the stock drag `ctl act equip` sends (combat.equip_packets), also
after the rest outside before going back in.

Stationary Penalty (Outlands debuff, stationary.py; user request 2026-10-03): it comes
301-315 s after our last step (measured), at login and after a recall, and asks for
5 steps. When it is on, the runner walks it off at once, mid-fight too (the steps it
asks for + 1, out and back to the fight spot, never over a known teleporter tile);
before it comes it repositions 2-4 steps out and back (--reposition-s). Leaving to
survive comes first. Episode rows count `stationary_clears` and `repositions`.

Guards: overall timeout, movement stall, the agent gate (a pause ends the run: GatePaused; a break is waited out),
death (`death` juncture, stop; a death to monsters only is recorded for the next run's corpse run, docs/HUNT_LOOP.md
"The corpse run"). No speech
hold (user 2026-10-15: "GMs don't check attendance for dungeon crawling and stopping
because a player speaks will definitely get us killed"). Junctures: `threat` when leaving,
`low_supplies` when neither a potion nor a castable heal spell (mana, reagents) is
there, `death`. Job events and one episode row per visit (kills, gold, xp, hits
lost) go to the memory store. An error that ends the run while we stand alive inside a dungeon that allows no recall
escapes home first (on_error, escape_home: the first level's gold moongate, the hunt level's --leave-gate, a middle
level's remaining --enter-via teleporters and the gate; an `escape` juncture), then exits 1; --go-home takes the same
way out and nothing else (docs/HUNT_LOOP.md "An error inside the dungeon escapes home").

Crawl (--crawl, crawl.py; docs/HUNT_LOOP.md "Crawl"): instead of one fight spot, patrol
the floor's waypoints (the pull range, corpse range and Stationary Penalty walks are
measured from where we stand), fight what comes within reach, go one zone deeper (zones:
internal depth bands of route distance from the exit, numbered from 1, on the one dungeon
level entered) only once the zone before is known and the next one's predicted
risk is acceptable, avoid creature types too strong or too slow for us (no pulls, Mover
danger zones), move on from depleted areas; --leave-at grows with the route steps back
to the exit from wherever we are. Every engagement is a `fight` job event (both modes):
the crawl's model starts from them next run.

Recall in, recall out (--enter-recall / --leave-recall; docs/HUNT_LOOP.md "Recall in, recall
out"; user request 2026-10-03, Urukton Bluffs): start anywhere, recall to a rune
(escape.escape: the same retry rules as the red escape), hunt at the arrival (the spot,
the fight spot and the recall spot default to it), and leave by recalling to the book's
default rune instead of walking to an exit teleporter. A hostile player close, a red in
view or "X is attacking you!" recalls at once: every state read, human pause and server
wait checks for it (look / pause / wait_for, as loop_lumber), a target cursor up is
cancelled first. A recall refused where we stand (dungeons: only near a golden gate) walks
to --recall-spot and recalls from there. At home: deposit the pack's gold in the bank
(--bank-gold), rest, wait out --pk-wait after a hostile player, recall back in.

Pets (--pets, tamer.py; docs/HUNT_LOOP.md "Pets"; learned from Logan Wolf's Mausoleum trip
2026-10-12): the pet team fights, the character never turns war mode on nor casts. Pets on
"All Guard Me" (said at every arrival and after every kill) engage what comes into aggro range;
a target they haven't engaged is approached and waited for, never pulled with an aggressive act
(user 2026-10-12). At a target the pets fight: Discordance, Provocation of another mob in the
fight, Peacemaking; "All Kill" only at a mob already on us that the pets leave alone. Veterinary
supplies keep the pets (and us, at 25 %) up; heal potions as above, no heal spell without Magery;
a retreat from a mob next to us below --retreat-at. "All Follow Me" before every recall or walk
out; a pet dead, too hurt or gone leaves, and a run never goes back in with a pet down. Nothing
ever releases or transfers a pet (tamer.irreversible).

Soul jars (--soul-jars, default on; soul_jar.py; docs/HUNT_LOOP.md "Soul jars"; user request 2026-10-17): with
an empty soul jar in the pack and an eerie corpse of the Field of Souls event in view, nothing attacking us, walk
within 2 tiles and double-click the jar (its bags opened first); mid-fight only a corpse that needs no step. With
pets the walk waits and stops as a patrol does (the pets fighting or lagging, the hold and the pull budget). One
try per corpse; a `soul_jar` job event.

Winterlands (--winterlands normal|hard, --tickets N; winterlands.py; docs/HUNT_LOOP.md "Winterlands"; user
2026-12-18): a ticket from the pack or the house chest, the recall to the Prevalia bank, the train conductor's menu into
the instance, the crawl over its island; every mysterious gift within 8 opened; another player's monster ours unless
an ally fights it; no leave but the session's end, then home, the drop-off, the next ticket. Hard: no hoary wyrm pulled.

Run:  python harness/loop_hunt.py [--kills 5] [--enter] [--fight-spot X Y | --crawl] [--spell lightning]
      python harness/loop_hunt.py --enter-recall BOOK --enter-rune NAME --leave-recall BOOK --bank-gold 1
      python harness/loop_hunt.py --pets --leave-recall BOOK --crawl      # standing in the hunting area
"""
from dataclasses import dataclass, replace
import argparse
import collections
import contextlib
import datetime
import json
import math
import os
import re
import signal
import sys
import threading
import time
import traceback

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
import aggro  # noqa: E402
import aspects  # noqa: E402
import charsel  # noqa: E402
import combat  # noqa: E402
import crawl  # noqa: E402
import dropoff  # noqa: E402
import shelf  # noqa: E402
import repair  # noqa: E402
import home as home_mod  # noqa: E402
import hunt_return  # noqa: E402
import escape as escape_mod  # noqa: E402
import healing  # noqa: E402
import localmap  # noqa: E402
import los  # noqa: E402
import nav  # noqa: E402
import pathfind  # noqa: E402
import regear as regear_mod  # noqa: E402
import healer  # noqa: E402
import moongate  # noqa: E402
import greet  # noqa: E402
import oxygen  # noqa: E402
import pouch  # noqa: E402
import hands_off  # noqa: E402
import known_pks  # noqa: E402
import lag as lag_mod  # noqa: E402
import threats  # noqa: E402
import soul_jar  # noqa: E402
import winterlands  # noqa: E402
import mount as mount_mod  # noqa: E402
import stationary  # noqa: E402
import tamer  # noqa: E402
import task_wrap  # noqa: E402
from agent_link import spin as spin_in_place  # noqa: E402
from agent_link import (Abort, GatePaused, Link, Mover, WalkFailed, WalkShut, bank_opened, cheb,  # noqa: E402
                        containers_to_open, find_banker, log, same_floor, serial_of)
from humanize import PROFILES, Human  # noqa: E402
from room import labelled_button  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402

ROPE_GRAPHIC = 0x14FA         # an adventurer's rope (a stack of 15 in Logan's pack, 20261014_173858)
ROPE_R = 9                    # live jumps 7, 9, 10 tiles; an 11-tile target was refused: one short
PLANNED = ("info", "return")   # leaves with no threat behind them: the planned end, taking the loot home
# Arcane Essence (--armor-aspect): the drain follows damage dealt, the pets' included, not time (docs/research/DISCORD_KB.md),
# so it is projected per kill from the last home reading (HuntLoop.essence_leave). Live hunt-20261105-185811-1dd8, Logan's
# Command aspect with five pets on Maus: 4.8, 4.5, 5.2, 5.3 a kill over four visits (119/25, 36/8, 94/18, 96/18).
ESSENCE_PER_KILL = 5.0        # the rate until the run has measured its own from two home readings (essence_rate)
ESSENCE_LEAVE_KILLS = 5       # leave the dungeon below this many kills' worth (the walk out is fought and burns some)
ESSENCE_MIN_KILLS = 10        # no trip in with less than this many kills' worth on top of the leave margin
# Under this many trips' need at home the refill is asked for (a low_supplies juncture) and the run goes on, and the rate
# measured is kept in the store for the next run at the same place (essence_kept): live hunt-20261225-151014-e2c3 finding
# 5: in with 186 at "75 a trip", 142 used on 17 kills (8.4 each: Tidal Tomb 3 costs 7-8.5, Winterlands 4-5), the shift
# stopped at home at 44, 11 min down; the next run began at 5.0 again (P0). 1: neither, as before
ESSENCE_TRIPS = 2
ESSENCE_KEPT_S = 14 * 86400.0  # ...the rate from this long back
ESSENCE_KEPT_KILLS = 100       # ...its last kills, this many
# Veterinary supplies (--pets): the pets' only heal, counted in the pack. Live hunt-20261208-175504-fd50 (Tidal Tomb 2) went
# 140, 100, 49, 14 at its four recalls in (147 uses over 130 kills, the Mausoleum's shelf out of them) and hunted on
# with none left at 18:55; Logan's runs since 2026-12-05 used 0.6-1.8 a kill.
VET_PER_KILL = 1.5            # the rate until the run has VET_RATE_KILLS kills of its own (vet_rate)
VET_RATE_KILLS = 20
VET_LEAVE_KILLS = 5           # leave the dungeon below this many kills' worth (the walk out is fought and uses some)
VET_MIN_KILLS = 10            # no trip in with less than this many kills' worth on top of the leave margin
POTION_PER_KILL = 0.2         # heal potions drunk a kill until the run has VET_RATE_KILLS kills (live 2026-12-11: 36 in 241)
POTION_FLOOR = 8              # leave the dungeon under this many heal potions, or under VET_LEAVE_KILLS kills' worth
# XP farming (--xp-farm, user 2026-12-12): no gold looted, home only for a full pack, supplies or a leave rule. The shelf's
# loadout (~45 heal potions, ~140 vet supplies) lasts ~110 kills, ~40 min on Tidal Tomb 2; the user: "withdraw more vet
# supplies and GHeal potions than the usual loadout". These are what the pack is topped up to after the drop-off
# (--carry-vet / --carry-heal), [INFERENCE] about 2 h at the live rates (1.0-1.5 vet and ~0.15 potions a kill, ~165 kills/h).
XP_CARRY_VET = 400
XP_CARRY_HEAL = 90
CARRY_PROBE = 10              # a top-up's first take: its weight a unit, before the rest is sized to the pack's room
CARRY_ROOM = 150              # stones the top-up leaves free under the limit for the loot (an XP visit's items)
# The winter amulet event (user 2026-12-12: "farm a dungeon until it gets an amulet drop"): the server tells us over our
# own head, live 2026-12-12 17:54:29 on Tidal Tomb (serial ours, type 0, hue 946): "You have received a winter amulet! It
# has been placed in your backpack." (its item "tidal tomb winter amulet", graphic 6289). --until-amulet ends the run on it.
AMULET_TEXT = "You have received a winter amulet"
# The drop's clicked name is "<dungeon> winter amulet" ("tidal tomb winter amulet", "mausoleum winter amulet": status
# 2026-12-13); the tiledata's is "winter amulet". One per dungeon (user 2026-12-13: "once we have an amulet for a dungeon
# another will not drop"): --until-amulet with the run's dungeon's already ours goes nowhere (held_amulet).
AMULET_NAME = "winter amulet"
FINISH_CHECK_S = 2.0          # how often the run looks for a `ctl stop --after-trip` request (a meta read)
# The agent gate's breaks (harness/agent_gate.py) are taken at home, never in a dungeon (user 2026-12-20: "you can't
# take a break inside a dungeon, fix that"; live 14:42:42 hunt-20261220-143706-71c4: the break started by itself in
# Tidal Tomb level 3 with a sea serpent engaged, nothing sent for 4.5 min). Its break_due winds the visit down like a
# stop request (out with the pets, home), and at home the run starts the break itself, waits it out and goes back in.
# One due within BREAK_SOON_S of agent time is taken at home before a visit rather than met inside it (a Winterlands
# session can't be left: 15 min, plus the way there).
BREAK_SOON_S = 25 * 60.0
BREAK_POLL_S = 5.0
SONGS_AT_HOME = True          # HuntLoop.songs_at_home (a switch for the simulator)
# The agent gate's daily budget (agent_gate.DAILY_CAP_S): once it is spent the gate refuses every act wherever Logan
# stands (live 2026-12-20 23:49:55, hunt-20261220-233448-da5c: "walk refused: ERR daily agent budget exhausted (14 h)"
# on Aegis Keep level 3 mid-visit, the escape refused too, Logan left standing in the dungeon till midnight). A visit
# winds down (out with the pets, home) with under BUDGET_LEAVE_S left, and none starts with under BUDGET_SOON_S left
# (a Winterlands session can't be left: 15 min plus the way there and back)
BUDGET_LEAVE_S = 12 * 60.0
BUDGET_SOON_S = 25 * 60.0
STOP_POLL_S = 0.5             # how often watch_stop looks for a `ctl stop` (its own store connection)
ROPE_COOLDOWN_S = 5.3         # knowledge #13325: 5 s from the use (unless PvP flagged), a margin
ROPE_RETRY_S = 2.0            # after a try that found no landing or got no cursor
ROPE_WAIT_S = 1.5             # live: the cursor 0.1 s after "[Rope", the jump ~1 s after the answer
ROPE_REFUSED = (501942, 500237, 500446)   # "That location is blocked." (live 13:40:52.9), "Target cannot be seen.", too far
ROPE_CALM_S = 3.0             # a flight's rope only when no player has hit or attacked us this long (rope_worth)
# A rope used while a player is attacking us starts a 2-minute cooldown (live: "You must wait another 2m before you
# may use this again while in combat." 0.84 s after a jump 2.4 s after "Chaos Agent is attacking you!", 2026-10-19
# 19:59:10; "... another 1m 50s ..." 9.8 s after a jump 6.2 s after "Druidx is attacking you!", 2026-10-22 20:00:58.9;
# a jump 0.3 s before the attack line started none). The refusal names what is left (ROPE_COMBAT_RE)
ROPE_COMBAT_COOLDOWN_S = 120.0
ROPE_COMBAT_RE = re.compile(r"You must wait another (?:(\d+)m)?\s*(?:(\d+)s)? before you may use this again "
                            r"while in combat\.")
ROPE_COMBAT_AFTER_S = 20.0    # ...a player's "... is attacking you!" this recent counts as that combat [INFERENCE]
HAMSTRING_ICON = 53           # "Can Only Walk and Cannot Regain Stamina", 3 s from a player's hit, stamina 0: the rope
#                               went out and jumped during one (live 2026-10-19 19:59:09.2, docs/NOTES.md "Hinder")
# A red who hurts from afar (user 2026-10-22: "expand caster to include ranged weapons like the bow, since being near
# them for a second while roping is no worse than being a few tiles away"): harmful spell words from him this recent
# (live 22:03 Flat Lander "Corp Por" x3 and "Por Ort Grav", nothing in his hands), or a bow or crossbow in his hands
# (Druidx, 20:00:56 and 22:03:02: bow animation 18 and arrows 0x0F42 at Logan), or nothing in them
RANGED_WORDS_S = 10.0
ARCHERY_GRAPHICS = frozenset({0x13B1, 0x13B2, 0x0F4F, 0x0F50, 0x13FC, 0x13FD, 0x26C2, 0x26CC, 0x26C3, 0x26CD,
                              0x27A5, 0x27F0, 0x2D1E, 0x2D2A, 0x2D1F, 0x2D2B})   # bows, crossbows (tiledata)
GATE_LEGS_MAX = 30           # walk legs of a planned walk out to the leave gate (a fight or a pet wait between legs)
SWING_RECENT_S = 10.0         # a mob whose last swing at us is this recent is attacking us
SHOT_AT_US = True             # ...and one whose last shot (a moving effect from it onto us, 0xC0) is, though its creature
#                               data say it neither shoots nor casts (shot_from; those that do have their own reach below).
#                               Six captures 2026-12-19..24: a boreal outrider's harpoon 0x257B at Logan 12 times from
#                               7-10, 12 hits of 11-31 and a bleed, 'melee' by its data then. For every shooter: 192
#                               simulated Winterlands sessions, 3 -> 5 with a death, no points
SHOT_CYCLE_S = 4.5            # ...its war flag off, only this long after it: the flag reads off between shots 3.3-3.5 s
#                               apart, and one pacified is on nobody
CASTER_REACH = 10            # a caster in war mode this close while we take damage is attacking us (SPELL_RANGE; 12, as
#                              the blightmare cast live 2026-10-19 19:54:43, cost the sim 12 more pet-death runs in 144 by
#                              sending the pets at casters farther off: the reposition reads casters to 12, tamer.CASTER_R)
RANGED_REACH = 13            # ...a ranged one (aggro.ranged): the purger's barrage reaches 12, a calamity cast from 13
PIN_S = 15.0                  # an engaged target neither adjacent nor hurt this long is dropped...
SKIP_S = 60.0                 # ...and not picked again for this long (unless it attacks us)
LOOSE_R = 1                  # a monster this close attacking us that the pets aren't fighting becomes the target (pick_target)
CHASE_R = 3                  # a war-mode monster this close while a hit on us is this recent (tamer.HIT_ON_US_S) is on us
#                              though not beside us: no loot walk (chaser)
LOST_ALIVE_S = 30.0           # an engaged target that left the view alive (0x1D, no death): its death this soon counts
GATE_POTION_WAIT_S = 1.5      # hurt beside the leave gate: a heal potion due this soon is drunk before the click
GATE_CLICK_TRIES = 3          # the gate's double-click again after 500119 (an item use just before it)...
GATE_CLICK_WAIT_S = 0.6       # ...as read this long after each (the refusal came 0.07 s after the click live)
# the gate's double-click answered "That is too far away." from beside it a floor below (live 2026-12-05 17:33:00,
# Maus 2's west gate: its item at z 15, Logan at (5372, 748, -15) after a walk along the lower hall; the menu came from
# (5372, 749, 15) on every other leave): up beside it within this height of its item, then the click again
GATE_USE_DZ = 10
DRINK_TRIES = 2               # a heal potion's double-click again after 500119 (live 2026-10-29 12:36:47.56: 0.26 s after the
#                              vet supplies' click, refused; counted as drunk, no potion again at 56-23 hits, dead at 55.1)
DRINK_ANSWER_S = 2.0          # a heal potion's answer looked for this long after its double-click (live 2026-11/12: 0.046 s
#                              median, p90 0.073, n 2728 of the runner's; mid-walk 0.046, max 0.142, n 247)
DRINK_ANSWERS = {healing.CLILOC_HEALED, healing.CLILOC_FULL_HEALTH, tamer.CLILOC_ACTION_WAIT}   # ...these, or a wait
GATE_THROUGH_R = 30          # a jump from beside the leave gate to this far from it: through the gate (live 20261017 16:38:56)
GATE_DASH_R = 8              # attacked on a planned walk out this close to the leave gate: through it, no stand (live 19:04)
GATE_DASH_HIT_S = 2.0        # ...on the fought leave a hit this recent counts as attacked (leave_fought)
GATE_IDLE_COST = 10          # several --leave-gate: an idle monster whose aggro range and sight take in a tile of a gate's
#                              way adds this many steps to it (way_danger; the leave picks the easiest gate, pick_gate)...
GATE_IDLE_WEIGHTED = True    # ...for each unit of its pull weight (aggro.weight: Time Dungeon's elementals 3.0, 30 steps;
#                              a fought walk out fights each one it passes); False: GATE_IDLE_COST whatever it is
GATE_AWAKE_COST = 20         # ...an awake one this many (it comes on: the pets' fight on the way, or ours)
GATE_SWITCH = True           # a planned (fought) leave with several --leave-gate: an idle monster that comes into view on
#                              the way ahead prices the gates again, and the walk turns to another one GATE_SWITCH_STEPS
#                              cheaper (gate_switch; live 2026-12-18 10:36 and 19:37, Time Dungeon level 1: the walk
#                              from the south part to (7354, 1212) met the earth elemental by the platform's only
#                              approach, out of view at the leave's start)...
GATE_SWITCH_STEPS = 10       # ...cheaper by this many steps (route steps plus way_danger) than the rest of this one's way
GATE_SWITCH_MAX = 2          # ...at most this many turns a leave
GATE_REROUTE_STEPS = 20      # ...and when a new plan of the walk out's route is this many steps longer than the rest of the
#                              last one's (an awake monster's keep-out, a block), the gates are priced again the same way,
#                              unless the pets are fighting: their fight first, its keep-out goes with it (live 2026-12-18
#                              21:22:21, hunt-20261218-210505-c482: an awake apostate scout's reach made the 51-step way to
#                              (7354, 1212) 154 steps, (7338, 1220) ~72 off, and no gate was priced again)
# A planned leave fights its way to the gate (user 2026-11-03, after the 23:33 death on Maus 3's walk out: "If we're not
# fleeing a red it sure seems like we should just fight as normal to the gate. We die so often when the runner 'walks
# out'."; docs/NOTES.md "Ensnared on the walk out"): the whole walk to the tile beside the gate is a fought leg
# (walk_in_fought: what's in reach pulled and killed, the shy ones' first sight backed off from, the pets sent first and
# healed and with us before each advance), up to GATE_FOUGHT_S, never while short of oxygen (leave_air); a leave rule
# that isn't a planned one (a hostile player, our hits, a pet) ends it and that leave goes on as it would anyway (the
# flight, the run); after GATE_FOUGHT_S or short of oxygen, the plain walk with its stops. From 2026-11-01 only the last
# 30 route steps were fought (Tidal Tomb level 2's gate pocket, docs/NOTES.md "Tidal Tomb level 2: the gate pocket's
# crossfire")
GATE_FOUGHT_S = 600.0         # 0: no fought leg (the plain walk)
# Crawling, a planned end due (the loot to take home, --kills, a stop request, supplies running low) more than
# crawl.HOME_R route steps from the way out: the hunt goes on toward it and the leave starts inside HOME_R (hunt_home;
# user 2026-12-14). The fought leg above ends after GATE_FOUGHT_S and walks the rest: simulator, Ossuary level 3, 9 of
# 15 time-up leaves from over 120 steps died (crawl.HOME_R's note).
HOME_MAX_S = 1200.0           # ...at most this long, then the leave from where we stand [INFERENCE: 300 steps at
#                               crawl.HOME_S_PER_STEP]
HOME_STALL_S = 20.0           # ...or once nothing nearer the way out has been there to patrol to for this long
# The pack's weight leave and the way home (live hunt-20261219-144506-d5fc 15:10-15:15, TT 3: the pack past the gold-room
# leave on an oxygen leg, ten kills on the leg and the hunt home after it, seven piles left). Simulator, TT 3 live-like
# (`--level 3 --at-hunt`, 192 runs), the three off / on: runs with a death 9 / 7, value an hour 113,259 / 120,193,
# damage on Logan an hour 621 / 580, pet deaths 84 / 68 (docs/SIM.md "Tidal Tomb: room in the pack for one kill's gold")
OXY_WEIGHT_BAIL = True        # the oxygen leg stops short once the pack's weight leave is due and the gate's fought walk
#                              ends inside the air (oxygen_bail, gate_in_air): the tick's oxygen_return leaves for air
HOME_WEIGHT_RUSH = True       # hunting home with the pack full for gold (return_reason's weight_due "full"): no seek, no
#                              wait at the waypoints (Crawl.rush), no 'All Patrol' pull: only what is on us, the pets or
#                              in reach (live 15:13-15:15: two kills on the hunt home, their gold left)
LEAVE_WEIGHT_RUSH = True      # ...and the leave walk (leave_fought, whatever the leave's reason: V* too) once the pack has
#                              no room for one kill's gold (gold_full): no 'All Patrol' pull, and the pull takes only
#                              an idle monster within LEAVE_RUSH_R of the route on to the gate (leave_rush); what is on
#                              us or the pets is fought, the pets finish what they have (run review
#                              hunt-20261219-161551-c22a finding 3: Aegis 3, 16:40:09-31, past one kill's gold at
#                              434/450 a doppelganger 8 off pulled, a chaos knight's ~1,191 gold left). Simulator, Aegis
#                              32 runs seed 17 PACK_WEIGHT (60,450), off / on: level 3 value/h 123,837 / 126,465, level 4
#                              99,647 / 101,286, runs with a death 19 / 19 (docs/SIM.md "Aegis Keep")
LEAVE_RUSH_R = 3              # ...the route's reach: an idle monster this near a tile of it ahead is in the walk's way
LEAVE_RUSH_KILLS = 3          # ...with no gold_room from the store: this visit's gold a kill once it has this many kills
GOLD_ROOM_HOME_KILLS = 0.02   # the gold-room leave keeps room for this many more kills a route step beyond crawl.HOME_R
#                              (home_kills), each at the gold GOLD_PILE_Q (0.9) of the kills here stay under, 0 off. Not
#                              the kills a step themselves (live TT 3 0.048): a pile on the way home is about half that
#                              gold. Live 84 ways home 2026-12-22 to 25: 6.3 kills, ~110 stones' worth; this keeps ~90 at
#                              200 steps, 0.07 ~220: home at 245/450 and 128/450 on 2026-12-25, other players having
#                              emptied the way (docs/HUNT_LOOP.md "The way home's kills")
HOME_AGAIN_KILLS = 0          # at the hunt home's end, its reason lapsed (the way had fewer monsters than it kept room for)
#                              and the pack with room for more than this many kills' gold: the hunt goes on, once a visit
#                              (home_again; P0, P18; 0: the leave all the same). Live hunt-20261225-153133-56f1 finding 2:
#                              15:40:14 and 15:57:36 out at 245 and 128 of 450 stones, 120 steps from the way out, both with
#                              GOLD_ROOM_HOME_KILLS 0.07. Off: with 0.02 it fires on 2 of 184 trips (docs/SIM.md "Tidal
#                              Tomb: other players on every level")
LEAVE_OXY_MARGIN_S = 60.0     # under water the fought leg ends once the gate's route at OXY_STEP_S a step would end
#                              less than this before the deprivation (live 2026-11-10 10:44:06-10:47:16: from 531 s
#                              under water 2.5 min of fighting and 148-step detours, the deprivation 66 steps short)
FLOOR_DETOUR = 4              # a target in reach: a walk to beside it at most this many steps longer than the beeline...
FLOOR_Z_TOL = 10              # ...ending within this of its surface z (live: a vampire on a ledge 20 above, 11 steps round)
GOLD_RESERVE = 0              # --gold-reserve's default (stones kept for items; 0 off): docs/HUNT_LOOP.md "Gold kept off
#                               the pack for items" (off: the simulator's banked an hour 72.9k -> 50.1k with 60)
GOLD_CUT_MIN_S = 120.0        # --gold-reserve: the items' minutes before their rate may send us home
LOOT_WEIGHT_MARGIN = 10       # stones kept free below the weight limit: overloaded, we can't run (live 475/450), and
#                              at it plus one we can't move at all ("You are carrying too much weight and are unable to
#                              move (462/450)", live 2026-10-28 20:09-20:11)
HEAL_IN_PLACE_FLOOR = 0.15    # --heal-in-place: below this share the hits leave fires even with a heal coming
HEAL_SOON_S = 3.0             # --heal-in-place: a heal potion ready this soon is a heal coming
DAMAGE_TEXT = re.compile(r"^-\d+$")   # Outlands' overhead damage number ("-25"), no 0x0B live
CAST_CURSOR_WAIT_S = 4.0      # a spell's cursor comes after its cast delay
SPELL_RANGE = 10              # [INFERENCE] RunUO spell range (12 pre-ML, 10 ML)
SPELL_BLOCK_S = 10.0          # after "too far away" / "cannot be seen": melee only for this long
# A flight from hostile players (leave_by_gate's flee_out; live 2026-10-21 10:35:05-13, hunt-20261021-102636-fdda: two
# reds came down the corridor (5243, 708) -> south, the only way from Maus 3's east wing to the leave gate; the rope
# jumped Logan 9 tiles north onto their tile column, (5244, 716) beside Ticket Tongje, and the walk went on north past
# them: dead 8 s after the leave at (5244, 710))
RED_RECENT_S = 20.0           # a hostile player out of view still counts where last seen this long (hostile_spots)
RED_ZONE_R = 6                # ...the Mover's danger zone round each: the flight's routes bend round them
FLEE_IDLE_R = 0               # >0: a flight's routes keep this far off each idle monster in view where they can (Mover
#                               zones 'idle:<serial>'; review hunt-20261216-084456-552f: the flight passed 1 off an idle
#                               sand muck, which woke). Off: at 3, sim/fight0857.py 4 -> 6 dead of 24 and fight1921.py
#                               22 -> 24 (docs/SIM.md "The Ossuary: red players")
LEAVE_IDLE_R = 12             # a leave's walked legs (--leave-via, to the gate; planned or hurt) swing this far round each
#                               idle monster seen on them where a short way round lets them (leave_zones; 0: off).
#                               Simulator, Tidal Tomb 3, 288 paired seeds: damage on Logan on the leaves 9,543 -> 1,868
LEAVE_SEEN_R = 12             # ...one no longer in view though its tile is this near is gone, not out of view
POUCH_PARALYZE = True         # a Paralyze on us (buff PARALYZE_ICON): set off a live trapped pouch in the pack, its hit
#                               breaks it (pop_pouch; the 2026-12-14 19:21 death held 5.6 s by one)
PARALYZE_ICON = 135           # the Paralyze buff ("You cannot move!"; agent_link.HOLD_ICONS)
ROPE_CLEAR = True             # a flight's rope lands where no idle monster sees it within its aggro range and no nearer
ROPE_AWAKE_R = 3              # ...than this to an awake one, and off its route only while the route passes them
#                               (rope_jump; the same review: a landing 2 off an idle fiery leaper, 9 tiles farther from
#                               the gate)
ROPE_AWAKE_CLOSE_R = 0        # ...nor nearer than we stand to an awake melee monster within this of the landing (12): it
#                               closes on it within the rope's cooldown (run review hunt-20261219-133617-976d finding 1:
#                               live 2026-12-19 13:51:10 the rope landed 4 off an ironscale grouper awake 12 off us and
#                               walking in, -17 two steps on; 0 to keep only the ROPE_AWAKE_R rule)
# Whose fight a monster is beyond melee reach (fighters: an ally's, a hands-off player's or a stranger's): a shot either
# way within RANGED_S (the world's `shots`: 265 player -> monster arrows and bolts in capture 20261221_081633), or a damage
# spell fixed on it CAST_STRIKE_S or less after one of them within CAST_R began a cast [INFERENCE: a lightning or a
# flamestrike lands ~1-2 s after its cast starts]. A hands-off player's pet: the creature beside him (PET_OWNER_R) in
# PET_OWNER_SHARE of its once-a-second notes over PET_OWNER_KEEP_S, PET_OWNER_MIN notes across PET_OWNER_SPAN_S
# (hands_off_pets; the server names no owner)
RANGED_S = 8.0
CAST_STRIKE_S = 3.0
CAST_R = 12
PET_OWNER_R = 5
PET_OWNER_KEEP_S = 60.0
PET_OWNER_MIN = 8
PET_OWNER_SPAN_S = 10.0
PET_OWNER_SHARE = 0.75
# The pets called off a monster that is theirs (call_off): a live pet in war mode this close to it is on it; once per
# CALL_OFF_REPEAT_S a monster; with no other monster to send them at, a walk of up to CALL_OFF_MOVES steps
# CALL_OFF_AWAY_R off it on 'All Follow Me'
WL_FINISH_OURS = True         # --winterlands: one we fought before the ally came is ours to finish (we_started)
CALL_OFF_R = 2
CALL_OFF_REPEAT_S = 8.0
CALL_OFF_AWAY_R = 8
CALL_OFF_MOVES = 12
# ...but not one whose hit lands on everyone near it (Team.area_r: the winter storm) while that takes Logan: ours to fight
# too until this long after its last one (leave_to_them). Called off, the pets came back to him with it: live 2026-12-25
# 12:28:20-12:29:12 (hunt-20261225-113638-d3eb) six call-offs from two storms an ally had fought and an outrider, no 'All
# Kill' at them, the storms 2 off him for 10 s wherever he stepped, 13 strikes, dead through a potion. 0: off
THEIRS_STRIKE_S = 10.0
# A flight with no hostile player tracked (hostile_spots: the reds a level away after the leave's teleporter, FLEE_FORGET
# below) and a monster on us or coming (HuntLoop.coming): 'All Guard Me' and on, no stop (flight_guard; P5, P7); 'All
# Follow Me' once a hostile player is tracked again, and beside the gate so they come through (the same review's finding
# 1: 13:51:11-24 the flight across Tidal Tomb level 2 walked into an awake ironscale grouper and an ocean bedrock with
# the pets on follow, 17 + 35 + 19 + 32 on Logan, his low 48/100). Off with FLEE_FORGET and ROPE_AWAKE_CLOSE_R: the
# simulator's red batches can't judge them (its reds rarely leave us alone a level down; red-flight deaths 8 -> 8 of 64
# runs), docs/NIGHTLY_TODO.md `flight-guard-a-level-down`; test_sim `test_tidal_flight_guard` sets them on
FLIGHT_GUARD = False
FLIGHT_GUARD_CALM_S = 3.0     # ...'All Follow Me' again this long after the last monster on us or coming (WALK_IN_CALM_S)
FLIGHT_FOLLOW_R = 8           # ...and this close to the gate, none from there on (the pets with us through it; GATE_DASH_R)
FLIGHT_GUARD_LEASH = 10       # ...and with a live pet this far off, while it still hears the command (tamer.COMMAND_R 12)
FLIGHT_REGROUP_S = 8.0        # ...beside the gate after a guard, still no hostile player tracked and nothing on us: up to
#                               this long for the pets within tamer.FOLLOW_R of it before the gate (flight_regroup)
# ...the spots of hostile players out of view dropped at each teleporter a flight goes through (walk_in_rush): they are
# on the level behind (live 13:51:11 "281 -> 282 tiles from the nearest hostile player"); one who follows through comes
# into view and counts again
FLEE_FORGET = False
# a flight's leg to a teleporter (walk_in_rush: --leave-via, the walk in's --enter-via) with a hostile player known goes as
# the leg to a gate does (flee_out: away from him first when the way passes him, ropes); False: the plain walk of before
# 2026-12-27, which knew nothing of him (docs/NOTES.md "Tidal Tomb level 3: dead to a red on the way to the teleporter up")
FLEE_TELEPORTER = True
RED_PASS_R = SPELL_RANGE      # a route to the gate that comes this close to one, nearer than we stand, passes it...
RED_RUN_TPS = 5               # ...and as many more tiles a second it has been out of view (running: a step every 0.2 s)
# ...when he can also cut it off: be within RED_REACH_R of one of its tiles before we step there (cut_step). His pace
# against ours, live 2026-11-09 12:57:17.4-26.3 (Shadowspire level 1, Lord Crafty Pants after Logan, the capture's
# replay): 46 tiles in 8.9 s, Logan 37 in 8.6 s, running and two Teleports (10 and 9 tiles)
RED_REACH_R = 1               # on us or across the way (a melee hit, a hamstring, his body in a corridor)
RED_CHASE_K = 1.2             # his tiles for each of our steps over a chase past one jump
RED_JUMP_R = 10               # ...or one Teleport / rope this far (live 9 jumps of 7-10 on Maus 3; 9 and 10 at 12:57)
RED_JUMP_STEPS = 5            # ...for its ~1.0 s stand: 5 of our steps (a step 0.2 s)
GATE_USE_STEPS = 3            # beside the gate, its double-click and menu (~0.6 s: live 12:23:55 the flight's arrival and
#                               Totem in the same second; the simulator's 0.7 s): one on the way this few steps before
#                               we're beside it is on us there anyway, whichever gate
FLEE_FAR_R = 22               # a flee tile this far from every hostile player is far enough (past the 18-tile view)
FLEE_SEARCH_R = 24            # flee tiles: those the walk rules reach within this square (localmap.steps)...
FLEE_DETOUR = 2               # ...in at most this many times their distance in steps (not round a wall to another room)
FLEE_GAIN = 2                 # a flee leg only toward a tile at least this much farther from the nearest hostile player
# A blocked flight (flee_out: no route to the gate, cover_tile has nothing better) standing in an area hit's reach
# (tamer.Team.area_zone: an awake shooter's hit on the pet it targets and everyone beside it) steps out of it to a tile
# within this many steps (flight_area_step), and cover_tile ranks the tiles by that depth after the hostile players'
# sight. Simulator 2026-12-12, test_tidal_blocked_flight seed 2 (sim/fight1649.py): from 20.2 s Logan stood "nowhere
# better in reach" at (6947, 2061), 1 off both pets on a drowned mariner and a soulcatcher, -36, -32, -29, dead at 25.7 s
FLIGHT_AREA = True
FLIGHT_AREA_STEPS = 4
FLEE_LEG_STEPS = 6            # steps of a flight's leg before the way to the gate is looked at again
FLEE_MAX_S = 60.0             # flee legs this long at most; then to the gate past them, round them as the zones allow
FLEE_HOLD_S = 0.5             # far enough and the way still passes them: a look again after this
FLEE_LEGS_MAX = 200           # legs, ropes and looks of a flight at most (flee_out)
RED_UNSEEN_S = 1.0            # a hostile player last seen longer ago than this is out of view (note_hostiles, every check)
FLEE_NEAR_FAILS = 6           # failed walks toward the gate a flight tries again from (refused steps expire) before it ends
# The flight blocked (flee_out: no route to any gate, a spell field across the way or refused steps, no other gate's way
# open and clear of them; user 2026-11-30, after the field across Tidal Tomb level 2's way to the crimson gate with TAZZY
# on Logan: "when escape is blocked, the runner should have the pets attack the player attacking us and keep running
# from him and healing")
ATTACKER_LAWFUL_S = 120.0     # a gray player (notoriety 4) named in '<name> is attacking you!' this recently is ours to
#                               fight back (live 2026-11-30 16:49:55.58 TAZZY turned from 1 to 4 with the line)
#                               [INFERENCE: RunUO's aggressor entries last 2 min after the last aggressive act]
BLOCKED_KILL_S = 8.0          # 'All Kill' at him again no sooner than this once the pets took it and drifted off him
# Heat of Battle (patch 2020-09-28, knowledge 8074: a hostile act on a red, gray or orange player starts a 30 s timer, a
# criminal one 2 min; wiki: it bars every moongate and recall; user 2026-11-30: "we can't gate out while we have 'heat
# of battle' from attacking a player"): our 'All Kill' at him, and while the pets are on him their hits (hob_mark)
# [INFERENCE: whether a follower's hit counts as its owner's act is unrecorded; counted, the longer lock]
HOB_S = 30.0
HOB_RETRY_S = 5.0             # a gate refused for it ("Wouldst thou flee during the heat of battle??"): kite this long more
HOB_GATE_TRIES = 4
HOB_REGROUP_S = 6.0           # 'All Follow Me' this long before it's over (the pets with us at the gate)
BLOCKED_KILL_LEFT_S = 0.0     # 'All Kill' while blocked only with a field this long or more yet to go (field_left)
FIELD_LIFE_S = {0x4D1B: 10.0,  # a field's life by its art [INFERENCE: RunUO's Wall of Stone 10 s; ...
                0x3735: 31.0}  # Inferno's lava pool (agent_link.FIELD_GRAPHICS): 30-31 s live, n=19 that stayed in view;
FIELD_LIFE_DEFAULT_S = 30.0   # ... its Energy Field (15 + Magery.Fixed / 5) / 7 s at GM; live 2026-11-30 17.4 s+ in view]
NO_LOS_CLILOCS = (500446, 500237)   # "That is too far away." / "Target cannot be seen."
CORPSE_WAIT_S = 4.0           # a dead mob's corpse item shows up within this
CORPSE_SPARES_KEY = "corpse_spares"   # store meta, per character: serials of the armor a corpse run took back (spare_armor)
CORPSE_RUN_KEY = "corpse_run"  # store meta, per character (charsel.meta_key): the death a corpse run goes back to
MOONGATES_KEY = "moongates"    # store meta, per dungeon ("moongates:<name>"): moongates seen there outside the data
CORPSE_RUN_S = 900.0          # ...given up this long after the death (user 2026-12-13: "more than 15 mins since
#                               death"; a player corpse lasts ~15 min, docs/research/TRAVEL_DEATH.md §3.3)
CORPSE_HOPS = 4               # a corpse on another floor: at most this many known teleporters to it, or back (floor_route)
BONES_GRAPHIC = 0x0ECD        # our corpse's serial came back as bones 11.7-18 min after the death (20261014_221341)
LOOT_ITEMS_S = 14 * 86400.0   # the store's `loot` events read for the items our loots took (loot_items): a drop-off that
                              # failed leaves loot in the pouch for a later run's
LOOT_DEFER_S = 1.0            # a corpse in an area hitter's reach (tamer.Team.loot_tile): looked at again this soon
LOOT_HELD_MAX_S = 120.0       # ...and left after this long held so: the leave rules and a wind-down wait for the queue to
#                               empty (tick), so a corpse in the shot of a shooter that stays awake held the run there
#                               (live 2026-11-22 20:07:22-20:17:21, hunt-20261122-190724-5bf4: a drowned mariner's corpse
#                               in a soulcatcher's shot; `ctl stop --after-trip` never left)
# Between a corpse's items (loot, loot_unsafe): something on us, a chaser, or (--pets) the tile we loot from no longer
# clear by the loot walk's own rule (tamer.Team.loot_tile: an awake monster beside us or in its keep, an area hit's reach,
# a shy one's shot) stops the loot; the corpse goes back to the head of the queue, the rest of it taken once the tile is
# clear again (P3, P7). Live 2026-12-16 02:01:20-31 (hunt-20261216-014104-377b, Inferno level 2): a lesser molten daemon
# woke 2 off the corpse at 02:01:21, Logan looted on until 02:01:27 beside it, its melee 26 and its shot 27 walking off.
# Off: its batches (96 runs seed 17, against off) had Ossuary level 3 runs with a death 6 -> 10 (Inferno level 2 0 -> 0, pet
# deaths 28 -> 25, on Logan 740 -> 826 an hour): docs/NOTES.md "Review findings left by the nightly (2026-12-16)".
LOOT_AWAKE_STOP = False
CONTAINER_WAIT_S = 3.0
# Kills whose corpse never holds anything: never walked to or opened. The pincer crab is brooded by a dungeon-nest crab
# mid-fight (docs/SIM.md "Tidal Tomb"); user 2026-10-28: "its corpse cannot be looted, but the runner keeps stopping for
# a while trying to loot them". All 245 opened through 2026-10-28 were empty (0x3C of 0 items, then the full
# CONTAINER_WAIT_S wait: ~4-5 s a corpse, live 22:08:47-22:08:56)
EMPTY_CORPSES = frozenset({"pincer crab"})
LOOT_DETOUR_STEPS = 8         # a loot walk round an area hit's reach: at most twice the distance plus this many steps
# A corpse of ours beyond the loot range (the pull range + LOOT_RANGE, twice it on the crawl), most often by our own
# stand-off or step aside, is walked back to while the way there is at most this many route steps, LOOT_BACK_TRIES walks;
# kept queued while an awake hitter would reach the pets by it (HuntLoop.loot_back). 0: left for good, as before. Live
# 2026-12-26 07:53:46 (hunt-20261226-075135-c3cb, run review finding 2) "corpse at (6859, 2066) is too far (15 tiles) to
# loot; leaving it", 4 s after our stand-off led Logan off it from 3 tiles. 19 left so 2026-12-23 to -26, all 11-17 off.
# ~1,040 gold a corpse against ~10 s there and back at 24 (playbook P0).
LOOT_BACK_STEPS = 24
LOOT_BACK_TRIES = 2
# --winterlands: a reindeer is walked to only with no awake monster's swing or area hit (tamer.Team.no_pet_reach) + this
# many tiles over its spot, and not while Team.approach_unsafe holds (reindeer_near; live 2026-12-21 21:11:20 death)
REINDEER_CLEAR_X = 1
# --winterlands: the south band (winterlands.SOUTH_BOX) a second --crawl-prefer camp beside the workshop, and the
# poorest pay (winterlands.LOW_PAY) pulled only when nothing else is in reach (switches for the simulator)
WL_SOUTH_CAMP = True
WL_SKIP_LOW_PAY = True
# --winterlands: a kill pays the kind's full score x (our damage share) squared (know #17418: 317 shared kills, mean
# error 0.004; half its damage pays a quarter). So a monster under WL_SHARED_MIN_FRAC of its hits that no number of ours
# has hit (HuntLoop.hurt_t: the overhead numbers are only ours and the pets') and that isn't on us or the pets is
# passed over, and of the rest one untouched (full hits, or ours already) is pulled before one somebody else has hurt
# (user 2026-12-21: "pass on mobs below 66% that aren't attacking us or the pets and that we haven't damaged, and prefer
# untouched mobs")
WL_SHARED_MIN_FRAC = 0.66
WL_PREFER_UNTOUCHED = True
# --winterlands: a mysterious gift only with no awake monster within this of it or of us (HuntLoop.gift_fight; three
# deaths on 2026-12-22 to a trap's hit and bleed on top of a fight, overruling the user's "go for gifts during fights up
# to 16 tiles" of 2026-12-21 on Logan's deaths: AGENTS.md "Logan's deaths and the gold decide")
WL_GIFT_CALM_R = 14
# ...awake counting one seen in war mode, hurt by us or our song's within WL_GIFT_WAR_S (HuntLoop.lately_awake): Peacemaking
# takes the war flag off a monster the pets go on fighting. Live 2026-12-24 12:49:11 (hunt-20261224-124544-11ae finding 2)
# and 15:12:45, 15:06:06 (hunt-20261224-150253-9531 finding 3) "to the mysterious gift" 1-4 off such a storm or serpent:
# 100 -> 35 in 1.2 s, 47, 102. Asked again on the walk and before the double-click (open_gift; hunt-20261224-175004-a7d8
# finding 3: 3 of 9 traps opened with a monster woken on the way), a gift held then up to WL_GIFT_WALKS walks
WL_GIFT_WAR_S = 5.0
WL_GIFT_WALKS = 3
WL_GIFT_RECHECK = True        # a switch for the simulator (both)
# ...and none with another player within this of it: his to open, his trap's bleed on us (live 2026-12-24 14:43:57 and
# 14:46:06, hunt-20261224-143106-ff17 finding 2: 104 and 114, "That gift has already been resolved")
WL_GIFT_PLAYER_R = 2
# ...nor one another player is coming for: within WL_GIFT_RIVAL_R of it, two tiles or more nearer than a second ago, there no
# later than we could have it open (HuntLoop.gift_rival; WL_GIFT_CLICK_S for our click). One held for another player with us
# within WL_GIFT_OFF_R - 1 of it on our walk: off it, his trap's hit takes everyone beside it; and no pause between the
# walk's end and the double-click. Live 2026-12-25 12:45:50-51.65 (hunt-20261225-123925-8a79 finding 4) Logan 1 off a gift
# within the second, a mounted blue player back at it in one more, -55 as the pause ended ("not opened, another player
# within 2"), 100 -> 45, the pets hit too. Playbook P16, P1
WL_GIFT_RIVAL = True          # a switch for the simulator
WL_GIFT_RIVAL_R = 12
WL_GIFT_CLICK_S = 0.5
WL_GIFT_OFF_R = 3
# --winterlands: no patrol sets off or goes on while no fight may be opened (Team.approach_unsafe: bleeding out, or hurt with
# the heal potion on its cooldown): by the pets, with the vet supplies, till it is over. Live 2026-12-24 15:07:58
# (hunt-20261224-150253-9531 finding 1) a crystal's bleed on him, 66 steps of patrol past two awake engineers, 100 -> 23, the
# first vet supplies 16 s later; the potion went down 0.4 s before the last tick
WL_PATROL_UNSAFE = True       # a switch for the simulator
# The tile we loot from (Team.loot_tile) is looked at again on the way there (Team.loot_reached): the fight moves meanwhile.
# Live 2026-12-24 17:17:27 (hunt-20261224-162139-9c0d finding 3) 17 steps to (6854, 2054), "out of the area hits' reach",
# the pets by then on a combustive zoa 3 from it: -32, a scorch 4 s later; 00:09:45 (hunt-20261223-232703-2cd5 finding 4) 9
# steps to a tile a voidfin came up beside on his first: 2 s on, its spin -38
LOOT_REJUDGE = True           # a switch for the simulator
# The patrol runs on from waypoint to waypoint inside one tick (crawl.CHAIN, since 2026-12-19) and looked at no clock but the
# survival rules': on a level with nothing in view the run's time, a stop asked for, a break or the budget due, the loot due
# home and the air waited for the next monster, the pets on 'All Follow Me' for 'All Guard Me' (test_pets_stuck_off_fight:
# 33 s and on). test_sim test_patrol_due, an empty Mausoleum 1, --timeout 60: 180 s past it, then "overall timeout (60s +
# 180s to leave)", an error inside the dungeon (nightly 2026-12-26; six tests of test_sim ran into it from the day it was
# built). P19: the walk stops when the next thing to do isn't the walk
PATROL_DUE = True             # a switch for the simulator
# A target gone from the client's world alive (lost_alive) holds the next patrol tamer.FIGHT_LINGER_S 8 s when its kind
# comes back (aggro.comes_back: a blink, a vanish, a dive, a dig), any other this long, or while the pets fight (vanish_wait);
# tamer.FIGHT_LINGER_S: 8 s for every kind, as before. Live 2026-12-25 19:54:21-29 (hunt-20261225-190814-f004,
# Winterlands): a winterlands enforcer walked off out of view, 8 s stood on (6708, 240); 17:00:11 a worker the same. Of the
# month's 53 such targets of these kinds 25 were named again within 3 s, 9 later, 19 never. The tree spirit of run review
# hunt-20261226-072755-35ad finding 4 does blink (354 of 360 back, most in 3-8 s) and keeps the 8 s. Playbook P19. Off, as
# tamer.DIP_LATE_S; built for 3.0
LOST_HOLD_S = tamer.FIGHT_LINGER_S
# A vet channel begun between the steps of a crawl patrol or a fought leg, the walk going on, for a pet in the supplies'
# reach under the standing care's share with no fight on (tamer.CALM_HEAL_AT) and nothing awake near (playbook P3, P17: they
# don't root him). Live 2026-12-26 08:23:04 (hunt-20261226-081758-9dad finding 1, Tidal Tomb 3) the colossal scourgeon's
# Pressure let go on the patrol, 3 x 67 on each pet: 56 and 70 %, 6 s of running with both 1-2 behind him and no channel, the
# first heal 16 s after; 08:25:41 again, 6.5 s, then 5 s of standing for it
VET_ON_PATROL = True          # a switch for the simulator
# --winterlands' gold (HuntLoop.wl_loot_ok): a corpse within WL_LOOT_R looted while a pet is on our target at WL_LOOT_FRAC
# of its hits or more (a kill there takes the pets 13-19 s: the user's Normal run and the runner's), one in reach at any
# calm moment; one WL_LOOT_DROP_R behind or WL_LOOT_STALE_S old is left
WL_LOOT_R = 6
WL_LOOT_FRAC = 0.3
WL_LOOT_DROP_R = 14
WL_LOOT_STALE_S = 120.0
WL_LOOT_ITEMS_FRAC = 0.15     # a corpse's items after its gold while the pets' target has this much left (wl_loot_hurry)
# --winterlands: an item priced this much or more (hunt_return.price) is looted first, gold or fight or not, and a
# corpse seen holding one is walked back to and kept in the queue (wl_loot_ok; user 2026-12-20: "When there's a loot
# item worth more than 3k on a corpse in winterlands we should loot it as a priority; I went back to get a chromatic
# core")
WL_LOOT_PRIORITY_GP = 3000
# Loot rights go to whoever did the most damage; opening another player's kill is refused
# (captures 20261003_113952/_123614/_125556: all 35 refused opens were blue corpses, all 90
# opened ones grey). The 0xFF sub 0xDEAD notoriety is on the corpse item (world model).
BLUE = 1                      # notoriety "innocent": a corpse someone else has the loot rights to
LOOT_REFUSED = re.compile(r"players cannot commit aggressive actions|you may not loot this corpse", re.I)
POLL_S = 0.4
TELEPORT_TRIES = 3            # turn, step (+ one retry) onto a teleporter
TELEPORT_WAIT_S = 1.0         # a confirmed step onto a teleporter: the move follows within this
# A teleporter step refused with a mobile on its tile is no fault of the teleporter (live 2026-11-10 23:01:08.83,
# hunt-20261110-224149-29c6: a bottomfeeder on Tidal Tomb's (6718, 1984), Logan at 24/25 stamina; a shove needs full,
# docs/SIM.md "Shoving and stamina"); HuntLoop.teleport, onto
TELE_SHOVES = 2               # ... below full stamina: a stamina potion, else the regen, and the step again (a shove)
TELE_STAM_WAIT_S = 2.5        # ... no potion: wait this long for full stamina (a point back every 2.04 s)
TELE_CLEAR_FIGHTS = 2         # ... still refused with a monster on it: the pets at it until the tile is free
#                               (walk_in_fight's `clear`), then the step again; this many fights
ONE_WAY_MOVES = 120           # onto a one-way teleporter from the wrong side or height: the aimed walk's moves (onto)
WALK_IN_PETS_S = 20.0         # --enter-via: after 'All Follow Me', how much longer to wait for the pets (a teleporter, a lag)
# A leave that isn't to survive (PLANNED: the time, the loot home, a walk's trouble; or one for a pet's sake with Logan
# not hurt) with a live pet out of view or beyond WALK_IN_LAG_R: back to the pets first, then their fight's end with the
# vet supplies, up to GATHER_S; then the leave without it, logged and a `pet_left_behind` juncture (HuntLoop.gather_pets).
# User 2026-10-31 after the 19:14:58 leave left Bussin and AlaFlambe fighting out of view: "you should fix whatever is
# causing us to leave the pets behind"
GATHER_S = 90.0
GATHER_HURT = False           # a leave for our own hits gathers too (the simulator's arm, docs/SIM.md: it cost lives)
# A survival leave (severity attention: our hits, a pet's sake) with a melee monster on us: the pets on guard fight it
# off first, the tick's fight meanwhile, then 'All Follow Me' and the walk (HuntLoop.leave_hold). It follows at our pace,
# so a walk out takes it along with the pets called off it. Live 2026-12-20 12:21:38-49 (hunt-20261220-115911-f669,
# Tidal Tomb level 3): the hits leave at 1/100 (38 after the vet supplies' finish), 'All Follow Me' with a greater
# frenzyfin 2 off and the pets at 96 and 77 %; it followed 2-7 off until the user's own 'All Guard Me' 4 s later, then
# the pets did 1297 to it in a second (user: "let the pets fight the attacking mobs").
LEAVE_HOLD = True
LEAVE_HOLD_X = 1              # one in war mode this far past its reach (Team.no_pet_reach) of us holds the leave...
LEAVE_HOLD_S = 30.0           # ...at most this long from the hold's start, then the leave
WALK_IN_LAG_R = 8             # --enter-via: a pet farther than this (or out of view) stops the walk until it catches up
WALK_IN_ARRIVED_R = 3         # --enter-via: this close to a teleporter's known arrival, we are through it (walk_in_through)
WALK_IN_QUIET_S = 5.0         # --enter-via: first wait this long for a lagging pet without a word (it is on follow)
WALK_IN_FIGHT_S = 90.0        # --enter-via: attacked on the way, stand this long at most while the guarding pets take it
WALK_IN_CALM_S = 4.0          # ...until nothing attacks us and no hit has come for this long
# ...and no awake melee monster (war mode, no caster or shooter: an area peace's pacified ones too) within its melee
# reach (aggro.melee_reach, at least 1) + WALK_ON_MARGIN of us (melee_beside): 'All Follow Me' calls the pets off it and
# it walks on with us. Run review hunt-20261219-182310-3522 finding 3: live 2026-12-19 18:59:08 (Tidal Tomb level 1)
# the stand ended 7 s after a bottomfeeder's grip with it and a dungeon-nest crab pacified 3-5 off and a pincer crab
# coming; 'All Follow Me', and 6 s on "attacked on the way in" by the three again
WALK_ON_HOLD = True
WALK_ON_MARGIN = 0
# A leg of the walk in with no route from where we stand, not one ground items in view shut (agent_link.WalkShut: that is
# waited out, GATE_SHUT_WAIT_S below), taken while safe (walk_in_safe: hits, nothing on us or the pets, no hostile
# player): planned again in place WALK_IN_NO_ROUTE_TRIES times WALK_IN_NO_ROUTE_WAIT_S apart before the way counts as
# shut (walk_in_no_route); shut, the planned leave by the first level's gold moongate (walk_in_shut_leave, walk_in_end),
# not the error's escape and the run's end (P18, P19). Live 2026-12-16 02:18:11, 02:24:29, 02:29:41 (Inferno level 1,
# 100/100): a portcullis lowered across the gateway corridor (7585-7591, 2103) cut the way to (7588, 2100), and each
# "no route" ended its run. Not a step back to where the route was: the portcullis is out of view from there (the view's
# 18 tiles), so the plan from there runs through it again.
WALK_IN_NO_ROUTE_TRIES = 3
WALK_IN_NO_ROUTE_WAIT_S = 5.0
WALK_IN_SAFE_HITS = 0.8       # ...safe: our hits at least this share of the max
WALK_IN_SHUT_MAX = 2          # ...the way in shut on this many visits in a row: the run ends at home (ready_to_go_back)
COMING_R = 10                 # a planned walk out stops (and its stand goes on) for a monster in war mode this close coming
#                               at us (HuntLoop.coming): tamer.HOLD_R, the hunt's "letting it come" (live 2026-10-28
#                               22:53:04.5: the lowtide scavenger went to war mode 10 tiles off; the walk met it 3 steps on)
COMING_S = 5.0                # ...while it came nearer within this long (tamer.HOLD_S: one that stops coming is passed over)
# The walk in's legs stop for such a monster coming at us too (walk_in_stop; P5, P15): the pets guard and take it
# (walk_in_fight's stand, `coming`), or the dash within TELE_DASH_R of the teleporter when nothing awake stands by the
# way ahead (dash_blocker). Not while deprived of oxygen (no stand under water then), and not a planned leave's
# --leave-via legs: on Tidal Tomb level 3's supplies leaves that stand cost lives (docs/SIM.md "Tidal Tomb: the transit
# walks"). Run review hunt-20261219-133617-976d finding 2: live 2026-12-19
# 13:37:24.6-29 the walk to Tidal Tomb level 1's teleporter (6609, 2060) went on past a pincer crab awake 1 off Logan
# onto an idle bottomfeeder that woke and gripped him, the pets on follow behind: 'attacked on the way in' only after
# the first number, 100 -> 63. Off with LEAD_IN and LEAD_KILL: Tidal Tomb level 3's batches (144 runs) went 35 -> 42
# runs with a Logan death with it (41 with the leads too), docs/SIM.md "Tidal Tomb: the transit walks",
# docs/NIGHTLY_TODO.md `walk-in-pets-first`; test_sim `test_tidal_transit_pets_first` sets them on
WALK_IN_COMING = False
# The pets first by an idle melee monster (HuntLoop.idle_ahead, lead_pets; live 2026-10-30 18:29:25.9-34.9: the planned
# walk to level 2's gate took Logan, the pets on follow 1-3 behind, 2 tiles past an idle giant pincer crab; it struck
# from 2, pinched him in place 6 s, and a drowned mariner and a voidfin killed him in the hold. docs/NOTES.md "Tidal
# Tomb: level 2 death 2026-10-30 18:29"): a planned walk whose next LEAD_LOOK route tiles come within such a monster's
# reach (aggro.melee_reach) plus LEAD_MARGIN, in its sight, with us in front there and its wake going on, stops and steps
# back (tamer.Team.step_plan, up to LEAD_STEPS steps and turns) so a pet is the nearest of us in its sight, then holds up
# to LEAD_HOLD_S for its wake
LEAD = True
LEAD_LOOK = 6
LEAD_MARGIN = 1
LEAD_MIN_REACH = 1            # monsters whose reach is this or more (aggro.melee_reach)
LEAD_IN = False               # on the walk in's legs too (walk_in_stop): off, the walk in had no stand for what wakes
#                               (docs/SIM.md "Tidal Tomb: the pets first by an idle melee monster"); WALK_IN_COMING is
#                               that stand (run review hunt-20261219-133617-976d finding 2: the walk went onto an idle
#                               bottomfeeder, Logan in front; docs/SIM.md "Tidal Tomb: the transit walks")
# ...but on a walk in's leg within TELE_DASH_R route steps of its teleporter (walk_in_stop; P5, P6): live 2026-12-17
# 13:26:05-08 (hunt-20261217-131528-d3a1, run review finding 3) the walk to Cavernam level 2's teleporter (5979, 765) went
# on into an idle frigid hornbeast 4 tiles from it, Logan in front, and shoved at it: it woke on him, -19 and its frost
# blast on his tile -19 (the pets -16 each). And at a monster whose hit lands round the one it takes (tamer.
# TARGET_AREA_FAR's keep of 2+: the hornbeast's blast within 1 of its target, one 0.4-2.7 s after its wake) the pets are
# told to stay and Logan steps that far from them before its wake, then holds till its first hit is past (tamer.
# FIRST_HIT_S), 'All Follow Me' and on (lead_apart; the step-in's apart). docs/SIM.md "Cavernam: the frigid hornbeast's
# frost blast (nightly 2026-12-18)"
LEAD_TELE = True
# ...and on a planned leave's --leave-via legs, the whole way, by a monster whose reach is this or more (0: off; P5, P6):
# live 2026-12-27 19:35:53 (hunt-20261227-191651-c8d6 finding 4) the leave with a full pack ran along y 2189 onto an idle
# tidal sea serpent (reach 3) at (7186, 2190), some 40 steps from the teleporter, the pets 3 behind: -26 as it woke.
# Off: at 2 on Tidal Tomb 3, 96 paired seeds, runs with a Logan death 9 -> 10, value an hour 177,459 -> 174,164, damage on
# him 331 -> 335 an hour (docs/SIM.md "Tidal Tomb: the run review of 2026-12-27")
LEAD_LEAVE_REACH = 0
LEAD_STEPS = 4                # tamer.STEP_IN_WALK
LEAD_CLOSE_S = 2.0            # no step-back tile with a pet more than a tile off: this long for them to close up (a tile
#                               each 0.21 s on follow), then planned again
# The hold's eyes: a hit due on our tile and an awake area hitter's reach stepped off in it (HuntLoop.lead_wait). Live
# 2026-12-20 to 24 the hold read only attackers and our hits: 10 of the 20 digs on Logan on Tidal Tomb level 1 came up on
# him standing in one, heard 1.5-2.0 s before (run reviews hunt-20261224-001353-5d2f finding 2, hunt-20261223-232703-2cd5
# finding 3), and an oozing noughtilus walked up to 2 off him and oozed (00:16:16, -19; 14:38:41, -19)
LEAD_EYES = True              # a switch for the simulator
# ...and no 'All Kill' at one no pet sees: they ignore it (sim.world PETS_NEED_SIGHT's evidence) and Logan stood 3-6 s as
# its bait: 19 of the 137 'All Kill' leads of 2026-12-20 to 24 ended with it on him, no pet seeing it in any of the 19.
# 'All Guard Me' instead, and the walk's fight from its wake on (lead_pets)
LEAD_GUARD = True             # a switch for the simulator
# The hold behind an 'All Kill' ends too on a hit on us and on another awake monster coming, not on an attacker known alone:
# live 2026-12-19 18:24:58-25:08 (hunt-20261219-182310-3522) a noughtilus ahead, a bottomfeeder and a nest crab awake
# behind; replayed on the pets-first walk the feeder walked up during the 6 s hold, bit, gripped and fed on Logan, 100 to 44,
# no 'All Guard Me' till the hold ran out (its war flag comes up to 1.9 s late; P1, P7)
LEAD_HEAR = True              # a switch for the simulator
LEAD_HOLD_S = 6.0             # the wake's 1.9-2.55 s in the simulator (live p90 3.2 s for the shy ones), a margin
# No step-back tile (the pets on follow trail us, out of its range while we are in it): 'All Kill' at it from where we
# stopped, short of its reach, and held up to LEAD_HOLD_S for the pets on it (Team.engaged), instead of walking on into
# it (P5: "patrol the pets into them"). Run review hunt-20261219-133617-976d finding 2: live 13:37:28 the walk went on
# onto an idle bottomfeeder in the corridor north of (6646, 2026), its grip and feeds on Logan (41 in 5 numbers, held)
LEAD_KILL = False
# WALK_IN_COMING, LEAD_IN and LEAD_KILL on for the walk in's legs to these teleporters alone (HuntLoop.pets_first_leg;
# P5, P6, P7, P21): run review hunt-20261219-182310-3522 finding 2: live 2026-12-19 18:24-19:46 each of the six walks
# across Tidal Tomb level 1 to (6609, 2060), Logan in front on 'All Follow Me', woke the oozing noughtilus at about
# (6644, 2050) and the crab, bottomfeeder and pincer crab nest at about (6640, 2018) on him: level 1 765 s of the run's
# 6486 s in the dungeon and ~660 of its 1908 on Logan; the same nest in hunt-20261219-203304-a3c8 (20:49:37, 100 -> 20
# in 5 s) and hunt-20261219-211737-e1ca (21:20:48, all of its 94 on Logan). Level 3 batches (seeds 17-160) with it on
# this leg alone: runs with a Logan death 33 -> 33, value an hour +0.9 %, damage on Logan on level 1 20,887 -> 4,546 and
# level 1 deaths 5 -> 0 (docs/SIM.md "Tidal Tomb: level 1's leg pets first"); off: ()
PETS_FIRST_VIA: tuple = ((6609, 2060),)
IDLE_AHEAD = "idle ahead"     # idle_ahead's stop reason
RED_ON_WAY = "a hostile player on the way"   # several --leave-gate: a planned walk's stop (red_on_way), the gate again
COMMAND_R_GO = 8              # wait_pets/fetch_pet: a pet out of a command's reach is walked to this close first
TELE_DASH_R = 15             # --enter-via: attacked this many route steps or fewer from the teleporter walked to: on and
#                               through it, no stand (live 2026-10-20 22:57:15: attacked again 13 steps from 5522,637, the
#                               route's 12 to the tile before it and the step on; the stand there was killing Logan until
#                               the user walked him through. 13 plus a 2-step margin, ~3 s running against a stand of up
#                               to WALK_IN_FIGHT_S; GATE_DASH_R's rule for the leave gate)
SHOT_AT = "shot at"           # walk_in_stop's stop on the way in: an awake shy shooter's shot reaches us (Team.shot_here)
SONG_DUE = "a song due"       # ...and its last: a barding song to play with nothing else going on (tamer.SONGS_ON_WALK)
GUARD_FOLLOW_STEPS = 6        # walk_in_guarded: 'All Follow Me' this many route steps from the teleporter; a shot nearer
#                               goes the dash's way, no guard. Tuned in sim/fight2017.py over 2-12 and a follow on the
#                               pets' first hit on a shooter (Team.engaged: 0.6 s after the guard, the casters hit from
#                               where they stand), Challenger week (docs/SIM.md "Mount Petram: the pets guard on the walk
#                               to the strip")
GUARD_WAIT_S = 0.0            # walk_in_guarded: beside the teleporter, at most this long for both live pets within
#                               tamer.FOLLOW_R of it, then through without the one still off (pet_left_behind's way).
#                               1.5, 3 and 5 s each cost Logan 10-30 more hits a pass in the idols' shots (a death in 24
#                               seeds of the 20:17 layout) and brought no pet through that 0 s left behind (0 of 24 each)
DASH_CLEAR_R = 1              # ...unless a monster in war mode not beside us stands within this of the way still ahead:
#                               then the fight there (dash_blocker; live 2026-11-02 16:28; the live layout's replay
#                               sim/fight1627.py, the grip on: deaths 22 -> 5 of 24; "round" them found no way 23 of 24)
# ...or an idle one that grips: live 2026-12-25 00:54:02-05 (hunt-20261225-001254-9dd0) a noughtilus waking 13 steps from
# Tidal Tomb level 1's teleporter sent Logan past the bottomfeeder asleep beside it: bitten, gripped, fed on (15 + 32)
DASH_IDLE_GRIP = True
WALK_FOUGHT_S = 1200.0        # --fight-via: a fought leg not at its teleporter after this long aborts (the escape)
# A walk in's leg whose way ground items shut (agent_link.WalkShut: Inferno level 1's gateway portcullis, down across
# (7585-7591, 2103) from 02:17:55 on 2026-12-16, three runs ended "no route" and the escape; at 01:43 two of its seven
# pieces were up and Logan and the other players went through; other players turned back at it too, Chumber 02:18:08):
# waited out where we stand up to GATE_SHUT_WAIT_S, the way tried again every GATE_SHUT_POLL_S (the fought leg: its tick
# between); still shut, the leave by the gold moongate as for the run's end (walk_in_shut_leave, walk_in_end), the rest
# and back in (ready_to_go_back; WALK_IN_SHUT_MAX above counts it), never the error's escape. [INFERENCE: how long it
# stays down; at least 12 min that night]
GATE_SHUT_WAIT_S = 120.0
GATE_SHUT_POLL_S = 3.0
# Tidal Tomb's oxygen (oxygen.py, docs/HUNT_LOOP.md "Oxygen"; user 2026-10-28: "I would prefer it just fight normally to
# the easiest oxygen refill to get to"): from OXY_MIN_S under water, a leg to the easiest refill in our underwater box
# once our time under reaches the deprivation (732 s) - OXY_MARGIN_S - the leg's estimate: its route steps x OXY_STEP_S.
# The leg is a fought one (walk_in_fought), never a leave's walk: the walk across level 2 killed every simulated level 3
# run before --fight-via (2026-10-26). "Easiest": route steps + OXY_MOB_STEPS for each monster in view within OXY_MOB_R
# of the route. A refill farther than a leg can walk before the deprivation from OXY_MIN_S gets its leg from OXY_MIN_S
# (2026-11-12; it was out of reach, no leg at all, and live the crawl hunted level 2's NW corner ~170 steps from the
# stairs, deprived). Level 2's west strip is no refill at all (its `skip` in the scenario: runs with a death 12 -> 19 of
# 48 with it); its arrival stairs are (2026-10-29: deprived runs 36 -> 4 of 48, deaths 14 -> 11; docs/SIM.md "Oxygen:
# the refill legs"), and its north strip down to level 3's arrival dolphin (user 2026-11-12).
OXY_MIN_S = 300.0             # no refill leg before this long under water
OXY_MARGIN_S = 120.0          # the leg's estimate is to end this long before the deprivation
OXY_STEP_S = 3.0              # seconds a route step of a fought leg (simulator 2026-10-28, 119 legs: median 2.2, 75th 3.0)
OXY_MOB_STEPS = 25           # a monster in view near the route costs as many route steps
OXY_MOB_R = 6                 # ... within this many tiles of a tile of it
OXY_PLAN_S = 15.0             # the refills' routes are planned again this often (a map route each)
OXY_RETRY_S = 120.0           # a leg that failed (walk_in_fought's Abort) is tried again after this long
OXY_DRY_S = 2.0               # on dry ground after the hop up: this long, then back down (live 8 s up and down)
OXY_DOLPHIN_WAIT_S = 12.0     # by a dolphin: its refill line within this (every ~5.25 s), else one step closer, then give up
OXY_LEG_STEP_S = 2.2          # a leg's pace for its cost in oxygen_return: the store's refilled legs (live 2026-12-08:
OXY_LEG_PRIOR_STEPS = 100     # 233, 1.3 s a step) with this prior worth this many route steps (simulator median 2.2)
RETURN_KINDS = hunt_return.MODEL_KINDS + ("oxygen",)    # the hunt job events a visit's start reads (start_visit)
WALK_IN_UP = True            # --enter-via: ... past the first teleporter back up through it when that is the nearest way out
#                              not past them (HuntLoop.walk_in_up); a switch for the simulator. The death of 2026-12-24
#                              02:34:32 replayed with the red's own path (test_sim test_walk_in_red_back_up)
WALK_IN_UP_K = 1.25          # ...the deeper level's gate counted this much longer: its way goes through monsters nobody has
#                              cleared, the way back up is the one we just walked (P12)
WALK_IN_UP_R = 3             # ...a hostile player this near is on us whichever way we run: his being by that way too is no reason
GOLD_GATE_STEPS = 120        # --enter-via: a hostile player on the walk in: flee to a gold moongate this many route steps
#                               off at most and recall home (walk_in_threat; user 2026-10-22 after Botan's kill: "Flee to a
#                               gold gate, recall home"); none that near (past the first teleporter: gold gates are on a
#                               dungeon's first level only): on through the teleporters at flight pace, then the leave gate
# An error that would end the run with us alive inside a dungeon that allows no recall (on_error; user 2026-10-24, after
# hunt-20261024-000844-30b5 aborted on Maus 2 at 00:40:32 and a calamity killed Logan standing there at 01:10:48: "Overseers
# should escape from the dungeon and return home when there is an erroneous stoppage like that"): the way out first
# (escape_home). A way that fails (a walk's no route, the gate's menu, a recall) is looked for again from where it left
# us this often, ESCAPE_RETRY_S apart: a mobile or door that cut the route has moved by then, a level further on has its
# own way
ESCAPE_TRIES = 3
ESCAPE_RETRY_S = 5.0
# The escape's walk to a gold moongate (escape_by_gold_gate): it ends on the first tile the recall is allowed from
# (escape.recall_forbidden: within 2 of the gate), not beside the gate; and with monsters on us or one in war mode coming
# at us (coming, the planned walk out's stop) and no hostile player tracked, the pets take them before the walk goes on and
# before the recall (walk_in_fight, the fight between the escape's tries), ESCAPE_GATE_FIGHTS times at most (P7, P15).
# Live 2026-12-16 02:25:41-02:26:08 (hunt-20261216-022057-429d,
# Inferno level 1): Logan stood 27 s at (7598, 2167), 2 off the gate and in the recall's reach, "to the moongate: route
# 1 steps" three times with no step, while a flamehound that came in already angry swung on him 47 (100 -> 63), the pets
# beside him on 'All Follow Me' and no 'All Kill'
ESCAPE_RECALL_REACH = True
ESCAPE_GATE_FIGHTS = 2
# After a death, the ghost home (ghost_home; user 2026-11-29: "when we die on a run, the runner should extract our ghost
# from the dungeon (either via ghost gate, crimson gate, yellow gate) and resurrect at Totem. Then when it has enough mana
# it should recall home ... resurrect the pets at Totem too if they're dead"). healer.py has the healer's two gumps.
GHOST_GATE_TRIES = 4          # moongates stepped onto (no menu, none with --gate-dest) before the ghost run gives up
GHOST_GATE_SEE_R = 12         # a known gate's tile this close with no moongate on it: not there (a ghost is sent them
#                               within the view range, 18; live a death gate 15 tiles off at the death 2026-11-29)
GHOST_FIELD_WAIT_S = 20.0     # no moongate in reach with spell fields in view: the most the ghost waits for them to fall
#                               (live 2026-12-13 02:19:42: SoulHak's Wall of Stone 2 s after the death, "no moongate in
#                               reach of (5216, 669)", the ghost left there; FIELD_LIFE_S 10 s)
GHOST_HEALER_R = 1            # the walk to the healer's spot ends this close (the offer comes on the way, 4 off)
GHOST_RES_TRIES = 3           # walks into the healer's range for an offer (each after a walk away: ghost_away)
GHOST_AWAY = 8                # ...that far from the healer first (live 17:19:00-02: 9 tiles off and back brought the pets')
GHOST_OFFER_GAP_S = 2.0       # ...and back no sooner than this after the walk off began: a healer offers nobody within
#                               2 s of his last offer (live Totem: 4 steps into Jacinda's range 0.16-1.26 s after one got
#                               none; docs/NOTES.md "Jacinda's offer, measured")
GHOST_TOWN_MOVES = 120        # a walk in the town (Totem's landings are 6-27 route steps from Jacinda)
GHOST_GUMP_WAIT_S = 3.0       # an offer after the walk stopped; a toggle's gump sent again (live 0.05 s)
GHOST_RES_WAIT_S = 8.0        # Accept -> the body a living one (live 0.04 s; ctl.RESURRECT_WAIT_S)
GHOST_PET_RES_WAIT_S = 5.0    # the pets' Accept -> them alive (live 0.04 s)
GHOST_MANA_WAIT_S = 300.0     # after the resurrection (mana 10, ~0.4 a second live) for escape.RECALL_MANA
SPIN_CALM_R = 8               # no spin with an ally while a monster in war mode is this near (spin_calm)
PET_BUSY_R = 2                # a pet in war mode this close to a monster in war mode is fighting it (patrol_hold)
WL_CONDUCTOR_R = 2            # --winterlands: within this of the train conductor for his menu
WL_GUMP_WAIT_S = 4.0          # ... for each of his two menus
WL_ENTER_WAIT_S = 10.0        # ... for the teleport into the instance after the instance's button
WL_PULL_RANGE = 12            # ... targets from this far (pets: 8)
WL_PULL_BUDGET = 6.0          # ... --pull-budget (3)
WL_PET_LAG_R = 12             # ... a pet farther than this holds the patrol (WALK_IN_LAG_R 8): they keep up, mounted too
WL_GHOST_MOVES = 400          # ... the ghost's walk to the wandering healer (the island is 276 route steps across)
WL_OPEN_R = 3                 # ... the run out of the station: this close to its open spot
WL_RES_CLEAR_R = 8            # ... no resurrection with an awake monster this close to the healer (winterlands_ghost)
WL_RES_CLEAR_S = 45.0         # ... waited out this long at most, a ghost off her (monsters leave a ghost alone)
JAR_DEFER_S = tamer.AT_ONCE_S  # --pets: an eerie corpse whose walk stopped on the pull budget waits this long (past the
#                               "no other way on" memory, so the retry stops at the same place again); a hold ("letting
#                               it come") only until our next kill, and one within soul_jar.FILL_WALK_R not at all
WALK_FAIL_MAX = 3             # failed walks inside the hunt carried on from (walk_failed) before the leave home...
WALK_FAIL_WINDOW_S = 300.0    # ...within this long
HARD_TIMEOUT_GRACE_S = 180.0  # past --timeout the runner leaves; past this too it aborts
GOTO_Z_TOL = 10               # ctl.GOTO_Z_TOL
# Arcane staves (wiki Arcane: "Players with at least 80 skill in Arcane, Wrestling, and
# Magery can continue to cast spells while wielding an Arcane Staff"). 31038 = Outlands'
# "prismatic staff": live 2026-10-03 (capture 20261003_113952) each Lightning cast by
# Shackleworth (Arcane 60, Magery 60, Wrestling 80) moved it from layer 2 into the pack
# (0x1D + 0x25 ~50 ms after the 0xFF cast request, no message)
ARCANE_STAFF_GRAPHICS = frozenset({31038})
ARCANE_CAST_SKILLS = {8: "Arcane", 25: "Magery", 43: "Wrestling"}   # skill ids (skills.mul)
ARCANE_CAST_MIN = 80.0
LEAVE_HEAL_GAP = 0.05         # a fight spot's raised leave-at stays this far below --heal-at
NPD_SPOT = (5535, 529)        # --spot's default without recall: the NPD exit tile
# Recall mode's threat checks (loop_lumber's pattern): every human pause and every wait for a
# server result reads the state at least this often; a drag (lift -> drop) sleeps plainly.
LOOK_EVERY_S = 0.2
BLIND_PAUSES = frozenset({"drag"})
# "<name> is attacking you!": the server's notice that a player made us their target (live
# 2026-10-02/03, 4 of 4 in the store from Bastet / Rasta Brazil, overhead from our own serial;
# never from a monster in all the NPD hunts), before the first hit and even when hidden.
ATTACKED_BY = " is attacking you!"
# Time Dungeon's time rift (docs/NOTES.md "Time Dungeon: a time rift's iron automaton (live 2026-12-18 23:16)"; know
# "Time Dungeon: time rift"): RIFT_TEAR_TEXT overhead on the player it opens around, 1.93 s later two monsters (an iron
# or bronze automaton and another, a skeletal lord) 2-3 tiles from that tile, each with RIFT_EMERGE_TEXT over it. Live
# 23:16:03-16 they killed both pets in 3.4 s and Logan 100 -> 0 in 3.2 s. User 2026-12-18: "when that time rift thing
# happens and the iron automaton spawns the runner should just run away to the gate" (rift_threat). Only Time Dungeon
# says either line: no other dungeon's play changes.
RIFT_TEAR_TEXT = "*The barrier between times starts to tear around you...*"
RIFT_EMERGE_TEXT = "*Emerges from another time!*"
RECALL_WALK_MAX = 60          # a recall refused farther than this from --recall-spot doesn't walk there
RECALL_SPOT_RANGE = 1         # walk this close to --recall-spot before recalling from there
REFUSED_NEAR = 2              # a recall refused within this many tiles of here: walk first
BANK_RANGE = 3                # say "bank" this close to the banker (RunUO speech range 12)
BANKER_SEARCH = 18            # tiles around us whose human NPCs are clicked to find a banker
BANKER_CLICKS = 12
NO_WALK_FAILURES = ("dead", "mana", "reagents")   # a refused recall the walk to --recall-spot can't help
# The run counters each intent carries as `tally` (doing): the ones the viz's Hunt job pane shows. Not all of
# `totals`: tamer.Team counts open-ended names into it (bard_*, <effect>_ok/_fail, song, vet, ...), and the proxy
# drops a tally of more than proxy.INTENT_WOODS_MAX (32) entries whole (live 2026-10-25: the pane lost its rates
# and "This run" when a Mausoleum pet run reached 33 counters)
INTENT_TALLY = ("kills", "lost_kills", "gold", "banked", "xp", "hits_lost", "heals", "potions", "visits", "leaves")


class PlayerThreat(Exception):
    """Recall mode: a hostile player showed up during a wait or a walk; the hunt loop
    leaves by recall at once (HuntLoop.look)."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


class WinterlandsDeath(Exception):
    """--winterlands: dead in a session (died); the hunt loop takes the ghost to the wandering healer and goes on
    (HuntLoop.winterlands_ghost)."""


class WalkInFled(Exception):
    """A hostile player (walk_in_leave), the run's end or a shut way (walk_in_end) on the walk in sent us home by a gold
    moongate's recall; enter_by_recall goes back in once ready_to_go_back allows (never after the run's end)."""

    def __init__(self, why: str):
        super().__init__(why)
        self.why = why


class WalkInOver(Exception):
    """The run's end asked for on the walk in (walk_in_over), or the way on shut (walk_in_shut_leave), with a gold
    moongate in reach: `way` is gold_gate_way's; walk_in turns back to it (walk_in_end)."""

    def __init__(self, why: str, way):
        super().__init__(why)
        self.why, self.way = why, way


@dataclass
class Sip:
    """A heal potion drunk on the move (HuntLoop.drink_on_the_move): its hotkey press and its answer are looked at by the
    walk's guard between steps (sip_tick), so no step waits for either."""
    serial: int                  # the potion
    hits: int | None             # our hits and hits_max when it was decided (its log line's "A -> B")
    top: int | None
    due: float                   # monotonic time its double-click goes out (the hotkey press; a retry after 500119)
    prev: float | None           # the potion clock before it (PotionClock.last): back on an answer that drank nothing
    sent: float | None = None    # monotonic time the double-click went out; None while it waits for `due`
    mark: int = 0                # len(link.events) then: its answer is looked for after it
    tries: int = 0               # double-clicks so far (DRINK_TRIES)


class TeleporterOccupied(Abort):
    """The step onto a teleporter refused with a mobile (`serial`) on its tile (HuntLoop.teleport): not the teleporter's
    fault, a fight for the tile (onto)."""

    def __init__(self, why: str, serial: int):
        super().__init__(why)
        self.serial = serial


def key_of(serial: int) -> str:
    return f"0x{serial:08X}"


def seg_point(a, b, p) -> tuple[int, int]:
    """The tile of the straight way from `a` to `b` nearest `p` (HuntLoop.lure_weight)."""
    dx, dy = b[0] - a[0], b[1] - a[1]
    n = dx * dx + dy * dy
    u = 0.0 if n == 0 else max(0.0, min(1.0, ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / n))
    return round(a[0] + u * dx), round(a[1] + u * dy)


def hostile_player(t) -> bool:
    """A player the hunt runs from: a red, or a known PK (known_pks) whatever his notoriety but an ally's."""
    return t.player and (t.kind == "red" or (t.reason or "").startswith("known PK"))


def weight_max(me: dict):
    """The world model's self `stats.weight_max` (the 0x11 status), None until it came. Not a top-level key: the loot
    guards read `me["weight_max"]` until 2026-10-28 and never fired (Logan looted to 462/450 on a leave, stuck)."""
    return (me.get("stats") or {}).get("weight_max")


def held_weight(items: dict, key: str, it: dict, depth: int = 0) -> float:
    """Stones `it` adds to the pack with what it holds as the world model knows it (a bag of ours: the vet supplies,
    the potions; combat.item_weight each)."""
    inner = sum(held_weight(items, k, x, depth + 1) for k, x in items.items()
                if depth < 8 and x.get("container") is not None and serial_of(x["container"]) == serial_of(key))
    return combat.item_weight(it) + inner


def corpse_run_order(inside: dict, items: dict, value=None) -> list:
    """(key, item) pairs of our own corpse (combat.corpse_contents) in the order the corpse run takes them (user
    2026-12-13: "loots as much as it can from the corpse, prioritizing the weapon and crook"): the crook, then what the
    hands hold (tiledata or worn layer 0x01/0x02: the weapon, the spellbook), instruments (tamer.INSTRUMENT_GRAPHICS),
    armor (aspects.ARMOR_LAYERS), then the rest, gold included. Within each, the lightest for its value first
    (`value(item)` -> gp or None, gold its coins; held_weight per gp), unpriced ones after, lightest first. Hair, beard
    and the like (regear.SKIP_LAYERS) are never lifted."""
    import uomap
    td = uomap.tiledata()

    def layer(it):
        t = td.item(it.get("graphic") or 0)
        return (t.layer if t is not None else 0) or it.get("layer") or 0

    def rank(it):
        lay = layer(it)
        if regear_mod.is_crook(it):
            return 0
        if lay in regear_mod.HAND_LAYERS:
            return 1
        if it.get("graphic") in tamer.INSTRUMENT_GRAPHICS:
            return 2
        return 3 if lay in aspects.ARMOR_LAYERS else 4

    def key(kv):
        k, it = kv
        w, n = held_weight(items, k, it), it.get("amount") or 1
        if it.get("graphic") == combat.GOLD_GRAPHIC:
            gp = n
        else:
            each = value(it) if value is not None else None
            gp = each * n if each else None
        return rank(it), not gp, w / gp if gp else w, serial_of(k)
    return sorted(((k, it) for k, it in inside.items() if layer(it) not in regear_mod.SKIP_LAYERS), key=key)


def to_local_midnight() -> float:
    """Seconds to the next local midnight, when the agent gate's daily budget reopens (agent_gate)."""
    now = datetime.datetime.now()
    return (datetime.datetime.combine(now.date() + datetime.timedelta(days=1), datetime.time()) - now).total_seconds()


class HuntLoop:
    def __init__(self, link: Link, memory: Memory, args):
        style_defaults(args)
        self.link = link
        self.memory = memory
        self.args = args
        self.t0 = time.monotonic()
        self.started = round(time.time(), 1)     # the run's start (epoch s), for the viz's Hunt job pane
        self.human = Human(args.human, seed=args.seed, fast=args.human_fast, log=log,
                           sleep=self.pause if args.leave_recall else None)
        self.mover = Mover(link, memory, self.human, max_blocked=args.max_blocked,
                           guard=self.check_guards, doors=True, use_map=not args.no_map)
        recall_mode = args.leave_recall is not None or args.enter_recall is not None
        # the exit tile (leaving starts here); recall mode: the arrival, set on the first recall in
        spot = args.spot or (None if recall_mode else NPD_SPOT)
        self.spot = tuple(spot) if spot else None
        self.fight_spot = tuple(args.fight_spot) if args.fight_spot else self.spot
        self.recall_spot = tuple(args.recall_spot) if args.recall_spot else self.spot
        self.refused_from = []                   # tiles where the recall home was refused (this run)
        self.fleeing = False                     # recall mode: leaving; the threat checks are off
        self.walking_out = False                 # on the walk to --leave-gate: heal potions between steps
        self.pk_flight = False                   # walking out from a hostile player: no bard skill on the way
        self.walk_out_fought = False             # a planned walk to --leave-gate: it stops for what comes (walk_in_fight)
        self.walk_fighting = False               # in walk_in_fight: its own order, no drink_on_the_run
        self.walk_hits, self.walk_hurt_t = None, -1e9    # walk_hurt's (walk_in_fight); a walk in or out sets them again
        self.coming_seen = {}                    # serial -> (monotonic time it was last nearer, its least distance)
        self.flight_guarded = False              # flight_guard's 'All Guard Me' went out on this flight
        self.flight_guard_t = -1e9               # ...the last time something was on us or coming while it held
        self.flight_guard_used = False           # ...it went out on this leave's flight (flight_regroup)
        self.led = {}                            # serial -> "led" / "passed": idle_ahead's monsters done on this walk
        self.ahead = None                        # idle_ahead's find for lead_pets
        self.lead_label = "the walk"             # the planned walk idle_ahead looks along (its log's words)
        self.walking_in = False                  # on the walk in (walk_in): the hostile-player checks are on (look)
        self.walk_in_t = 0.0                     # ...since (tamer.Team.song_due: the songs the visit starts with)
        self.walk_in_over_seen = False           # walk_in_over looked for a gold moongate on this walk in's end
        self.left_level = False                  # this leave went up through --leave-via teleporters (leave_up)
        self.walk_in_red = None                  # why a hostile player on the walk in sent us on to the leave gate
        self.escaping = False                    # the escape home after an error or --go-home: no overall timeout
        self.fought_end = None                   # in a --fight-via leg (walk_in_fought) until then: its own time limit
        self.fought_s = 0.0                      # time spent in fought legs: not counted by the overall timeout's guard
        self.home_since = None                   # hunting home (hunt_home) since this monotonic time, else None
        self.weight_due = None                   # the last return_reason's weight: "full", "home" (return_reason)
        self.walk_rush = False                   # the leave walk with no room for one kill's gold (leave_rush)
        self.walk_way = None                     # ...its route on to the gate, (x, y) tiles (leave_rush, pick_target)
        self.walk_past = set()                   # ...the idle monsters it walked past, logged once a walk
        self.home_reason = None                  # the return reason a hunt home goes on for (tick: it stands till the leave)
        self.home_steps = None                   # ...the fewest route steps from the way out we have stood at in it
        self.home_over = False                   # ...done this visit: the planned leave starts where we stand
        self.home_turned = False                 # ...and once hunted on from its end this visit (home_again)
        ox = None if args.no_oxygen else oxygen.load()
        self.oxy = oxygen.Clock(ox) if ox else None   # Tidal Tomb's oxygen clock (oxygen.py; --no-oxygen: none)
        self.oxy_site = None                     # the refill the last plan chose (oxygen_site), and when
        self.oxy_plan_t = -1e9
        self.oxy_retry_t = -1e9                  # no refill leg before this (a failed one)
        self.oxy_why = None                      # why the last refill leg stopped short (oxygen_bail)
        self.oxy_leg_pace = OXY_LEG_STEP_S       # s a route step of a refilled leg (start_visit, from the store)
        self.oxy_gate_plan = (-1e9, None)        # oxygen_return: when the easiest gate's route was planned, its steps
        self.leave_air_plan = (-1e9, None)       # leave_air: when the gate's route was last planned, and its steps
        self.leave_short_air = None              # why this leave's fought leg ended for the air: no looting on the way
        self.escape_tried = False                # escape_home ran: an error after it ends the run where it stands
        self.walk_in_shut = 0                    # visits in a row whose walk in found the way shut (walk_in_no_route)
        self.halt = None                         # why an error ends the run without the escape (a death)
        self.ghost = False                       # the ghost run home after a death (ghost_home): the guards are off
        self.rope_next = 0.0                     # --rope: the next rope jump not before
        self.rope_refused = set()                # --rope: (x, y) landings the server refused this run
        self.hob_until = 0.0                     # monotonic end of our Heat of Battle as we count it (hob_mark)
        self.field_seen = {}                     # (x, y, graphic) of a spell field -> monotonic time first seen
        self.hostile_seen = {}                   # serial -> ((x, y), monotonic time, name) of hostile players (hostile_spots)
        self._drinking = False
        self._looking = False                    # in look(): a pause inside the threat checks sleeps plainly
        self._looked_t = -1e9
        self.attack_scan = 0                     # "... is attacking you!" scan cursor into link.events
        self.rift_scan = 0                       # rift_threat's scan cursor into link.events
        self.rift = None                         # this visit's time rift: {"t", "spawns": {serial: name}} (rift_threat)
        self.pk_scan = 0                         # the same lines' cursor for the known-PK marks (mark_attackers)
        self.attacked_t = {}                     # threats.pk_key(name) -> monotonic time of his last attack line on us
        self.pk_left_t = None                    # monotonic time of the last leave from a hostile player
        self.out_steps = 0                       # route steps from the fight spot back to the spot (per visit)
        self.leave_gates = [tuple(g) for g in args.leave_gate or []]   # --leave-gate's moongates (repeatable)
        self.leave_gate = self.leave_gates[0] if self.leave_gates else None   # the one the leave walks to (pick_gate)
        self.gate_no_dest = set()                # leave gates whose menu had no --gate-dest row: the next one instead
        self.off_steps = {}                      # gate -> route steps on its level from the --leave-via arrival
        self.leave_at = args.leave_at            # --leave-at plus the route margin (leave_margin)
        self.spell = combat.spell_id(args.spell)
        if self.spell is None:
            raise Abort(f"unknown spell {args.spell!r}")
        self.words = args.target_name.lower().split()
        # players who attacked us before are hostile on sight, whatever their notoriety (known_pks, user 2026-11-30)
        self.watch = threats.Watch(threats.Params(flee_on_attack=False,
                                                  known_pks=known_pks.keys(known_pks.load(memory))))
        # named players whose fights we leave alone, as an ally's (hands_off; user 2026-12-21: "Sylvester [COOL]")
        self.hands_off = frozenset(hands_off.load(memory))
        self.theirs = set()          # serials a hands-off player was seen fighting (ally_seen): not ours while not on us
        self.theirs_hit = {}         # ...serial -> monotonic of its last hit round itself on us (THEIRS_STRIKE_S)
        self.ours_first = set()      # --winterlands: serials we fought before an ally came to them (we_started): ours
        self.pet_notes = {}          # creature serial -> deque of (monotonic, (player serial, name) | None): hands_off_pets
        self.pet_owners = {}         # ...the last reading: {pet serial: owner name}
        self.pet_owner_t = -1e9
        self.call_off_t = {}         # serial -> monotonic of the last call-off from it (call_off)
        self.call_off_hold = None    # ...the one we walked the pets off on follow, until it fights none of us (call_off)
        self.ev_upto = 0             # kill/death scan cursor into link.events
        self.run_t0 = time.time()    # the run's start (link.event_t's clock): the first scan skips older events
        self.essence = None          # the last home Arcane Essence reading {have, kills (totals' then)}: check_aspect
        self.essence_drop = [0, 0]   # essence spent and kills between consecutive home readings, pooled (essence_rate)
        self.essence_kept = None     # the last runs' essence a kill here (essence_recall), 0.0: none in the store
        self.essence_asked = False   # the refill is asked for (check_aspect, ESSENCE_TRIPS); again once it was refilled
        self.essence_reverted = False   # the server's revert line heard since that reading (aspects.REVERT_TEXT)
        self.essence_posted = False  # this visit's arcane-essence low_supplies juncture is posted
        self.vet_posted = False      # this visit's veterinary-supplies low_supplies juncture is posted
        self.dead = set()            # serials the server reported dead (0xFF sub 0xDEAD)
        self.corpse_of = {}          # dead mobile serial -> its corpse serial (0xDEAD)
        self.lost_alive = {}         # serial -> (last-seen mob dict, monotonic time): engaged, then gone alive (0x1D)
        self.overweight = False      # the last loot stopped at the weight limit: no more looting until it drops
        self.potion_posted = False   # this visit's heal-potion low_supplies juncture is posted
        self.gold_no_room = None     # our weight when a gold pile had no room in the pack: the leave (return_reason)
        self.gold_cut = None         # (monotonic, gp carried) when --gold-reserve first left gold this visit
        self.cycle = None            # (monotonic, gp carried) at the recall in: the load's start (--gold-reserve)
        self.loot_keep = tuple(w.lower() for w in (args.loot_keep or ()))
        self.corpses = []            # [{mob, name, x, y, t}] kills to loot
        self.chase_said = None       # the chaser (chase_hold) the 'not looting yet' line was written for
        self.looted = set()          # corpse serials handled (looted or refused)
        self.lift_ok_t = -1e9        # monotonic time of our last lift the server took (loot: combat.LIFT_GAP_S)
        # the loot bag (--loot-bag; auto: setup reads the store's setting, else pouch.AUTO), None: the pack
        self.loot_bag_want, self.loot_bag_why = (pouch.AUTO, "any live trapped pouch") \
            if (args.loot_bag or "auto").lower() == "auto" else self.loot_bag_setting()   # auto: setup reads the store
        self.loot_bag_cur = None     # pouch.AUTO: the pouch in use (loot_bag), kept while it stays live in the pack
        self.loot_bags_noted = []    # the containers our loot went into (pouch.remember_loot_bag), oldest first
        # serials our loots took (the store's `loot` events of LOOT_ITEMS_S at the run's start, then the run's own): a
        # looted instrument is loot, the others are ours (dropoff.bag_loot, tamer.pack_instrument)
        self.loot_items: set[int] = set()
        self.loot_bag_said = None    # the loot_bag line last written (its changes only)
        self.jar_tried = set()       # eerie corpse serials a soul jar was tried at (fill_soul_jar): never again
        self.jar_later = {}          # eerie corpse serial -> (monotonic time before which its walk isn't tried, why)
        self.wl = winterlands.WinterLog()   # --winterlands: the session clock and score (winterlands_over)
        self.wl_fed = 0              # link.events fed to it
        self.wl_on = False           # this visit is a Winterlands session (in, or just ejected)
        self.wl_over = None          # its leave once it ended, kept until the visit ends (end_visit)
        self.wl_last = None          # its last WinterLog.status
        self.wl_played = 0           # sessions played to their end (--tickets)
        self.gift_tried = set()      # mysterious gift serial keys double-clicked or given up (open_gift): never again
        self.reindeer_tried = set()  # reindeer mount serial keys tried (ride_reindeer): never again
        self.pen_empty = False       # --winterlands: the reindeer pen found with none to ride this session (pen_step)
        self.reindeer_held = None    # --winterlands: why the last reindeer in reach wasn't walked to (reindeer_near), logged once
        self.gift_held = None        # --winterlands: why the nearest gift wasn't walked to (gift_near), logged once
        self.gift_walks = collections.Counter()    # gift serial key -> its walks broken off (WL_GIFT_WALKS)
        self.walk_fails = []         # monotonic times of the failed walks the hunt carried on from (walk_failed)
        self.walk_trouble = None     # why the hunt goes home: walks kept failing (walk_failed)
        self.engaged = None          # serial we last sent 0x05 for
        self.engaged_mob = None      # its latest world dict
        self.resent_adjacent = False
        self.spell_block = {}        # serial -> monotonic time until spells at it are skipped
        self.no_reagents = set()     # spell ids the server refused for reagents this visit (502630)
        self.skip = {}               # serial -> monotonic time until pick_target passes it over (pinned)
        self.shut_t = None           # (label, monotonic) a walk in's leg first found its way shut (shut_wait)
        self.ally_fought = {}        # serial -> the ally seen fighting it (ally_seen): not our target, its corpse not ours
        self.floor_seen = {}         # serial -> (its tile, our tile, on our floor?) (on_our_floor's cache)
        self.progress_t = 0.0        # monotonic: the engaged target was last adjacent or hurt
        self.hurt_t = {}             # serial -> monotonic time of its latest damage (event or "-N")
        # --winterlands: the pets do the killing ('All Kill' reaches the view, tamer.WL_KILL_R), so the pull range isn't
        # Logan's spells' (simulator 2026-12-19: WL_PULL_RANGE 12 cut to 10 here, "a target in reach" only at 10)
        if args.pull_range > SPELL_RANGE and not args.winterlands:
            log(f"--pull-range {args.pull_range} is beyond spell range: using {SPELL_RANGE}")
            args.pull_range = SPELL_RANGE
        self.prev_hits = None
        self.prices = memory.prices()   # loot:<name> rows: the carried value (hunt_return)
        self.return_model = None        # hunt_return.model for this visit (start_visit)
        self.gold_room = 0              # stones kept for one kill's gold here (start_visit: the model's gold_pile), 0 off
        self.store_t0 = None            # time.time of read_store (the run's start): the store's rows before it read then
        self.store_visits, self.store_events = [], []   # read_store's hunt visit rows and RETURN_KINDS events
        self.prior_fights = None        # read_store's crawl.prior_fights (new_crawl), None: not read
        self.floor_ahead = None         # read_store's crawl.floor_ahead (Crawl.setup takes it), None: none built
        self.return_floor = 0           # gp carried when the visit started (what a drop-off didn't take: return_reason)
        self.visit_t0, self.visit_w0 = None, 0  # the visit's start (monotonic) and our weight then (oxygen_return)
        self.in_t = None                # monotonic start of the recall in (enter_by_recall): the next visit's in_s
        self.low_posted = False
        self.potions = healing.PotionClock()
        self.sip = None              # a heal potion on its way between steps (Sip: drink_on_the_move, sip_tick)
        self.shot_from = {}          # serial -> monotonic of its last shot onto us (Team.update; attackers)
        self.pouch_due = None        # monotonic: a Paralyze on us seen, the pouch's double-click then (pop_pouch)
        self.pouch_none_said = False  # "no trapped pouch" logged (once a run)
        self.refresh_t = -1e9        # monotonic time of our last stamina potion (refresh_potion)
        self.cure_t = -1e9           # ... of our last cure potion (cure)
        self.mover.refresh = self.refresh_potion
        self.mover.unload = self.drop_gold
        self.mover.no_idle = self.no_idle
        self.visit_n = 0
        self.visit = None            # this visit's counters (episode row)
        self.totals = {"kills": 0, "lost_kills": 0, "gold": 0, "xp": 0, "hits_lost": 0, "casts": 0, "heals": 0,
                       "potions": 0, "leaves": 0, "visits": 0, "stationary_clears": 0, "repositions": 0,
                       "banked": 0}
        self.still = stationary.Stationary(self.mover, self.human, args.reposition_s)
        self.left_why = None         # (why, severity) of the last leave
        self.gather = None           # gather_pets: {"t0", "gave_up"} while a leave waits for the pets
        self.leave_held = None       # leave_hold: {"t0"[, "over"]} while a survival leave waits for the pets' fight
        self.wipe_regroup = None     # {"visit", "reason", "nd", "over"}: a losing fight's fall back (Team.wipe_fallback)
        self.gathering_leave = False  # leave_by_recall: a leave gather_pets covers, the pets not given up: the walk
        #                               out calls itself off for a pet apart (leave_by_one_gate), back to them
        self.weapon = None           # the item on layer 1/2 at the start: kept in hand (rearm)
        self.cast_disarms = False    # a cast of ours put the weapon in the pack (seen this run)
        self.potion_wait_logged = False
        self.corpse_run = None       # the death record (CORPSE_RUN_KEY) this run walks back to (corpse_start)
        self.corpse_checked = False  # corpse_start looked at the store's record this run
        self.stranded = None         # corpse_return: no way back to the hunt's floor, the leave (tick) out by a moongate
        self.finish_requested = False  # ctl stop --after-trip asked this run to end at home (finished)
        self.break_due = False         # the agent gate announced its break: the visit winds down to take it at home
        self.budget_low = False        # the daily budget nearly spent: the visit winds down, the run ends at home
        self.amulet = None           # the server's winter-amulet line, once heard (on_amulet; --until-amulet: finished)
        self._finish_checked = 0.0     # monotonic: the last look at that request
        self.rearm_failed = None     # why the last re-equip couldn't be planned (logged once)
        self.fight_rec = None        # the engagement in progress: a `fight` job event when it ends
        self.patrolling = False      # a crawl patrol walk is under way (check_guards may stop it)
        self.crawl = None
        self.aspect_menu = None      # check_aspect's last Aspect Mastery menu (save_outfit: the aspects' hues)
        self.gates_learned = {}      # dungeon name -> the store's learned moongates there (learned_gates)
        self.gates_checked = set()   # (facet, x, y, ghost) of moongates in view already looked up (learn_gates)
        self.team = tamer.Team(self) if args.pets else None   # --pets: the pet team fights (tamer.py)
        self.lag = lag_mod.LagGuard()  # the proxy's round trips (movement.lag): hold while lagged (lag_watch)
        self.lag_leaving = False     # lag_leave fired: it holds, a monster near or not, until the lag clears
        self.greet = greet.Greeter(self.human)   # the spins we owe allies (ally_spin)

    # ------------------------------------------------------------ reporting
    def doing(self, kind: str, text: str, target=None, serial=None):
        """Tell the visualizer what the agent is trying to do (proxy-side only), with the visit
        number as the trip, the run's headline totals so far (`tally`, INTENT_TALLY) and when the run began."""
        self.link.intent(text, kind, target, loop="hunt",
                         target_serial=key_of(serial) if serial is not None else None,
                         trip=self.visit_n or None,
                         tally={k: int(self.totals.get(k, 0)) for k in INTENT_TALLY},
                         started=self.started)

    def _where(self, st):
        pos = st["movement"]["pos"] or [None, None]
        return {"facet": st["world"]["self"].get("map"), "x": pos[0], "y": pos[1]}

    def count(self, what, n=1):
        self.totals[what] = self.totals.get(what, 0) + n
        if self.visit is not None:
            self.visit[what] = self.visit.get(what, 0) + n

    # ------------------------------------------------------------ guards
    def check_guards(self, st: dict) -> bool:
        """The checks every state read and every step of a walk runs (Mover guard). True when one acted (a potion, the
        vet supplies, an area peace on the way out: seconds may have gone by, `st` is old)."""
        if self.args.timeout > 0 and not self.escaping and self.fought_end is None \
                and time.monotonic() - self.t0 - self.fought_s > self.args.timeout + HARD_TIMEOUT_GRACE_S:
            raise Abort(f"overall timeout ({self.args.timeout:.0f}s + {HARD_TIMEOUT_GRACE_S:.0f}s to leave)")
        mv = st["movement"]
        if mv["stalled"]:
            raise Abort(f"movement stalled ({mv['rejects_in_row']} walks rejected in a row)")
        if self.ghost:
            return False      # the ghost run home (ghost_home): a ghost drinks nothing and flees nobody; nothing hurts it
        if threats.is_dead(st) or st["world"]["self"].get("dead"):
            self.died(st, "ghost body")
        self.track(st)
        if self.team is not None:
            self.team.spray_watch(st)     # a wind-up mid-walk for its stop (Team.spray_stop); the cones for routes
        self.look(st)
        self.sip_tick()
        self.pop_pouch(st)                  # a Paralyze first: nothing else moves us while it holds
        self.drink_on_the_move(st)          # before drink_on_the_run's cure and vet supplies: the heal potion first
        self.vet_on_the_move(st)
        self.greet.see(st, self.link.events, self.link.event_t)
        return self.drink_on_the_run(st) or (self.mover.walks > 0 and self.ally_spin(st))

    # ------------------------------------------------------------ spins with allies
    def spin_calm(self, st) -> bool:
        """Whether we may stand and spin for a second: not fleeing, leaving or fighting, nothing on us or the pets, no
        monster in war mode within SPIN_CALM_R, our hits above the heal's threshold, free to move, no lag."""
        if self.ghost or self.escaping or self.fleeing or self.walking_out or self.pk_flight or self.walk_fighting \
                or self.lag.on or self.paralyzed(st) or self.mover.held(st):
            return False
        world, pos = st["world"], self.pos(st)
        if world["self"].get("hits") is not None and self.frac(world["self"]) < self.heal_at_now():
            return False
        if self.attackers(st) or (self.team is not None and self.team.view(st).engaged()):
            return False
        return not any((m.get("flags") or 0) & aggro.WAR and m.get("x") is not None
                       and cheb(pos, (m["x"], m["y"])) <= SPIN_CALM_R and combat.attackable(world, key)[0]
                       for key, m in world["mobiles"].items())

    def ally_spin(self, st) -> bool:
        """The spin we owe an ally (greet.Greeter: their first time within greet.GREET_R this run, or a spin of theirs),
        once a person's reaction has passed and it is calm (spin_calm); until then it waits. Standing (tick, rest,
        wait_pk) and between the steps of a walk (check_guards). A hit, a swing or a spell on us, or "... is attacking
        you!", cuts it short. True when we spun (a second has gone by: `st` is old)."""
        who = self.greet.ready(st)
        if who is None or not self.spin_calm(st):
            return False
        me, mark = self.me(st), len(self.link.events)

        def cut() -> str | None:
            for e in self.link.events[mark:]:
                kind = e.get("ev")
                if (kind == "damage" and serial_of(e["serial"]) == me) \
                        or (kind == "swing" and serial_of(e["defender"]) == me) or threats.spell_on_us(e, me)[0] \
                        or (kind == "speech_heard" and (e.get("text") or "").endswith(ATTACKED_BY)):
                    return "under attack"
            return None
        reply = who["why"] == "reply"
        self.doing("greet", f"Spinning back at {who['name']}" if reply else f"Spinning hello to {who['name']}",
                   serial=who["serial"])
        res = spin_in_place(self.link, self.human, direction=who["direction"] or self.human.rng.choice(("cw", "ccw")),
                            cut=cut)
        log(f"{'spun back at' if reply else 'spun hello to'} {who['name']} ({res['direction']}, {res['turned']} turns)"
            + (f"; cut short: {res['stopped']}" if not res["ok"] else ""))
        self.memory.job_event("hunt", "ally_spin", {**who, "serial": key_of(who["serial"]), "ok": res["ok"],
                                                    "direction": res["direction"], "stopped": res["stopped"]},
                              **self._where(st))
        if res["ok"]:
            self.count("ally_spins")
            self.greet.spun(st)
        else:
            self.greet.cut_short()
        return True

    def spin_before_recall(self):
        """At home, before the recall in: a spin owed to an ally here goes out first, its reaction waited for. No state
        is read with none owed."""
        if (due := self.greet.next_due()) is not None:
            time.sleep(max(0.0, due - time.monotonic()))
            self.ally_spin(self.state())

    def paralyzed(self, st) -> bool:
        """A Paralyze on us: its buff (PARALYZE_ICON) before the end the server gave it."""
        buffs = (st["world"].get("buffs") or {}).get(f"0x{self.me(st):08X}") or {}
        b = buffs.get(str(PARALYZE_ICON)) or buffs.get(PARALYZE_ICON)
        return b is not None and b.get("ends_t") is not None and b["ends_t"] > time.time()

    def pop_pouch(self, st):
        """A Paralyze on us (paralyzed): a live trapped pouch in the pack (pouch.TRAPPED_HUE) double-clicked a hotkey's
        reaction after it was seen; its blast's hit breaks the Paralyze (knowledge #1260 "Opening a trapped (red) pouch
        deals 1 HP damage, which interrupts and removes the Paralyze effect", #9808, #16854: "can help escape players
        casting Paralyze"; the user's own 'PK Getaway' Razor script pops one, healing.SelfCare). Again every
        healing.RETRY_S['pouch'] while it holds (an item use just before: 500119). Live 2026-12-14 19:21:08.37-14.38
        Baltic Playboy's An Ex Por held Logan 6.0 s on level 2 while three reds readied their spells, and they landed
        together when the first broke it (docs/NOTES.md "The Ossuary: dead to three reds on level 2"); the replay
        (sim/fight1921.py, 24 seeds) with three pouches: 22 -> 19 dead, paralyzed 86 -> 25 s in all."""
        if not POUCH_PARALYZE or not self.paralyzed(st):
            self.pouch_due = None
            return
        now = time.monotonic()
        if self.pouch_due is None:
            self.pouch_due = now + self.human.reaction("hotkey")
        if now < self.pouch_due:
            return
        # the loot bag (a live trapped pouch too, the user's: docs/HUNT_LOOP.md "Loot") last: its trap guards the loot
        bag = self.loot_bag(st)
        live = sorted(healing.in_pack(st["world"], self.me(st), pouch.POUCH_GRAPHIC, pouch.TRAPPED_HUE),
                      key=lambda it: serial_of(it[0]) == bag)
        if not live:
            if not self.pouch_none_said:
                self.pouch_none_said = True
                log("paralyzed: no live trapped pouch in the pack to break it; waiting it out")
            self.pouch_due = now + 1e9
            return
        self.pouch_due = now + healing.RETRY_S["pouch"]
        self.link.act(actions.dclick(serial_of(live[0][0])))
        self.count("pouch_pops")
        log(f"paralyzed: set off the trapped pouch 0x{serial_of(live[0][0]):08X} to break it ({len(live) - 1} left)")
        self.memory.job_event("hunt", "pouch", {"left": len(live) - 1}, **self._where(st))

    def drink_on_the_move(self, st):
        """Every walk (Mover.walks: the dash, the guarded walk in, the walk out and a red's flight, a patrol, a fight's
        step away, ...), between steps: hurt below heal_at_now with a heal potion ready, one goes out without stopping
        the walk (Sip). The hotkey press (Human.reaction "hotkey") and the answer are looked at by later guard calls
        (sip_tick), so the next step goes out on time. The potion clock counts it from the decision (no second one
        meanwhile), as drink() then answers it. User 2026-12-14: "'Potion stop'? You don't have to stop to drink
        potions." Live 2026-11-01..12-14 (docs/NOTES.md "Heal potions on the move"): the user's own double-clicks
        between his running steps, 316, the steps 0.201 s apart round them (median: the run cadence) and the next one
        accepted as often as any; the answer 0.046 s after the click (median, n 247 mid-walk, max 0.142). While it is
        out no other item goes out (cure, Team.vet): the server's item-use delay would refuse the second click (500119),
        and the potion is the one that can't wait."""
        if self.sip is not None or not self.mover.walks:
            return
        me = st["world"]["self"]
        if me.get("hits") is None or not me.get("hits_max") or self.frac(me) >= self.heal_at_now() \
                or self.mover.held(st):
            return                        # held, the server refuses a potion (HELD_NO_USE_TEXT): the stand's heal
        now = time.monotonic()
        if not self.potions.ready(now) or not (pots := healing.heal_potions(st["world"], self.me(st))):
            return
        self.doing("heal", f"Drinking a heal potion on the move ({me.get('hits')}/{me.get('hits_max')} hits)")
        self.sip = Sip(serial_of(pots[0][0]), me.get("hits"), me.get("hits_max"),
                       now + self.human.reaction("hotkey"), self.potions.last)
        self.potions.started(now)

    def vet_on_the_move(self, st):
        """A crawl patrol's walk or a fought leg's (not its stand to fight), between steps: a vet channel for a pet in the
        supplies' reach below tamer.CALM_HEAL_AT, dead or poisoned, with nothing awake near (aggro.View.engaged), without
        stopping the walk (VET_ON_PATROL; Team.vet `moving`). The pets keep up on guard, and patrol_hold stops the walk for
        one left behind, as on every patrol."""
        team = self.team
        if team is None:
            return
        if team.vet_press is not None:
            team.vet_press_tick(st)
            return
        if not VET_ON_PATROL or not self.mover.walks or self.pk_flight or time.monotonic() < team.vet_busy_until \
                or not (self.patrolling or (team.leg is not None and not self.walk_fighting)):
            return
        if any(p["dist"] <= team.a.vet_range and (p["dead"] or p["poisoned"] or p["frac"] < tamer.CALM_HEAL_AT)
               for p in team.pets(st)) and not team.view(st).engaged():
            team.vet(st, calm=True, moving=True)

    def sip_tick(self) -> bool | None:
        """The pending Sip's step: its double-click once due; its answer once heard (or DRINK_ANSWER_S without one), as
        drink() reads it: "You must wait to perform another action." -> the click again USE_RETRY_S later
        (DRINK_TRIES in all); else the potion clock and log lines as drink()'s (drink_answer). True / False when it
        ended now (healed or not), None while it is out or none is."""
        sip = self.sip
        if sip is None:
            return None
        now = time.monotonic()
        if sip.sent is None:
            if now >= sip.due:
                sip.mark, sip.sent, sip.tries = len(self.link.events), now, sip.tries + 1
                self.link.act(actions.dclick(sip.serial))
            return None
        if not self.drink_answered(sip.mark) and now - sip.sent < DRINK_ANSWER_S:
            return None
        heard, wait = self.drink_heard(sip.mark)
        if tamer.CLILOC_ACTION_WAIT in heard and healing.CLILOC_HEALED not in heard and sip.tries < DRINK_TRIES:
            log(f"heal potion: 'You must wait to perform another action.' (an item use just before); clicking it "
                f"again in {tamer.USE_RETRY_S:g} s")
            sip.sent, sip.due = None, now + tamer.USE_RETRY_S
            return None
        self.sip = None
        self.potions.last = sip.prev
        return self.drink_answer(sip.hits, sip.top, heard, wait, now)

    def sip_settle(self) -> bool | None:
        """Standing (heal): the pending Sip to its end, as drink() blocks: True when it healed, None when none was out."""
        done = None
        while (sip := self.sip) is not None:
            if sip.sent is None:
                time.sleep(max(0.0, sip.due - time.monotonic()))
            else:
                self.wait_for(lambda s: self.drink_answered(sip.mark),
                              max(0.0, sip.sent + DRINK_ANSWER_S - time.monotonic()))
            done = self.sip_tick()
        return done

    def drink_on_the_run(self, st) -> bool:
        """On the walk out to --leave-gate, a red's flight included (Mover guard, between steps; the heal potion is
        drink_on_the_move's, as on every walk): (--pets) the vet supplies on
        us when no channel runs and no heal potion is on its way (user 2026-10-13: banshees catch real players on the
        way to the gate too; 'I just run and heal and hope for the best, with pets guarding'; 2026-10-15: "It needs to
        heal on the run when fleeing a red"; 2026-10-17, after
        a flight from an elder vampire countess took Logan from 87 to 11 diseased with no heal: "We absolutely must
        vet while fleeing": a channel whenever we are hurt at all, not only below --heal-at). A step doesn't stop the
        channel healing us: it only shortens the reach to the pets to 1 (live 20261014_221341 22:35:50-55 Logan
        walked 2 tiles mid-channel and its finish still healed him and resurrected GraveRobber; 20261017
        16:38:43.97-49.21 begun, 25 steps, +32). True when something went out.
        Not while a planned walk out stands to fight (walk_fighting: walk_in_fight's own order, the retreat before the
        vet supplies on a pet), and the area peace only on a walk that goes on through what attacks it (not
        walk_out_fought): live 2026-10-28 22:53:08.8-14.6 a planned walk out played it 1 tile from a lowtide scavenger
        (-11, -33, -12 meanwhile, the pets on follow) and stopped to fight anyway; 22:53:17.6-20.7 this guard drank and
        started the vet supplies on Bussin (89 %) at 29 then 6 hits before walk_in_fight's retreat, which then read the
        hits from before both ("at 31/100") and came after Logan's death."""
        if not self.walking_out or self._drinking or self.walk_fighting:
            return False
        me = st["world"]["self"]
        self._drinking = True
        try:
            if self.team is not None and not self.pk_flight and not self.walk_out_fought \
                    and self.team.area_peace(st, walking_out=True):
                return True               # through monsters on the way out: a 2 s peace on them (Team.area_peace)
            #                               (not from a red: live 20261017_133304 13:40:56 it stopped 1.5 s to play
            #                               while Tugarin zmey's Explosions landed, -32 more, dead 2 s later)
            acted = self.cure(st)
            if me.get("hits") is None or me.get("hits_max") is None or me["hits"] >= me["hits_max"]:
                return acted
            if self.team is not None and time.monotonic() >= self.team.vet_busy_until:
                acted = self.team.vet(self.link.state(), us_below=1.0) or acted
            return acted
        finally:
            self._drinking = False

    # ------------------------------------------------------------ recall mode: watchful waits
    def look(self, st=None):
        """Recall mode, during a visit and on the walk in: a hostile player (player_threat) raises
        PlayerThreat from any state read, human pause or server wait, so the recall
        goes out at once (loop_lumber's look). Nothing while leaving (fleeing), at home
        or inside the check itself; without --leave-recall it does nothing. Live 2026-10-22 18:52:33-18:53:48
        (hunt-20261022-185159-c0c5): the red Botan in view on the walk in's first level 44 s before "Botan is
        attacking you!", no check until Maus 3; the pets guarded, Area Peace twice, the vet in place: dead."""
        if self.args.leave_recall is None or self._looking or self.fleeing \
                or (self.visit is None and not self.walking_in) or (self.args.winterlands and self.visit is not None):
            return None                  # --winterlands: no player can harm us there (ctl know get 17286)
        self._looking = True
        try:
            self._looked_t = time.monotonic()
            why = self.player_threat(st or self.link.state())
        finally:
            self._looking = False
        if why:
            raise PlayerThreat(why)
        return None

    def pause(self, seconds: float, kind: str):
        """Human.sleep in recall mode: spend a human pause (`kind`) reading the state
        and checking for hostile players every LOOK_EVERY_S and once more at its end,
        right before the action it delays (loop_lumber.pause: live 2026-10-03 Bastet came
        into view during an aim pause). A drag (BLIND_PAUSES) sleeps plainly."""
        if kind in BLIND_PAUSES or self._looking or self.fleeing or (self.visit is None and not self.walking_in):
            time.sleep(seconds)
            return
        t0 = time.monotonic()
        end = t0 + seconds
        while True:
            now = time.monotonic()
            if now >= end or now - self._looked_t >= LOOK_EVERY_S:
                try:
                    self.look()
                except PlayerThreat:
                    log(f"the {kind} pause cut short {now - t0:.2f} s into its {seconds:.2f} s")
                    raise
            now = time.monotonic()
            if now >= end:
                return
            time.sleep(min(LOOK_EVERY_S, end - now))

    def wait_for(self, pred, timeout: float):
        """link.wait for a server result with the hostile-player check on every read (look)."""
        return self.link.wait(lambda s: self.look(s) or pred(s), timeout)

    def drop_cursor(self) -> bool:
        """Before a recall: cancel a target cursor that is up (a spell's) with the
        client's Esc (0x6C cancel), so the book's double-click never goes out under our
        own cursor. True when one was cancelled."""
        cur = ((self.link.last or {}).get("world") or {}).get("target") or {}
        if not cur.get("active") or cur.get("cursor_id") is None:
            return False
        self.cancel(cur)
        log(f"target cursor 0x{cur['cursor_id']:08X} cancelled (Esc) for the recall")
        return True

    def attacked_by(self) -> list[str]:
        """Names in "<name> is attacking you!" since the last call (ATTACKED_BY)."""
        ev, names = self.link.events, []
        for e in ev[self.attack_scan:]:
            text = e.get("text") or ""
            if e.get("ev") == "speech_heard" and text.endswith(ATTACKED_BY):
                names.append(text[: -len(ATTACKED_BY)])
        self.attack_scan = len(ev)
        return names

    def player_threat(self, st) -> str | None:
        """Why a hostile player makes us leave now, else None: a red player within spell range; recall mode also a
        red anywhere in view (Bastet struck 4.6 s after sight, docs/PLAN.md "Red sighting") and a player named in
        "... is attacking you!" (seen or not: Bastet attacked hidden). Greys and oranges are no leave (user
        2026-10-15: "I don't think we need to escape from a gray player. Only reds."). Every hostile player seen is
        noted where it stands (note_hostiles: the flight runs from it even once it is out of view)."""
        a = self.watch.update(st, recall_s=0.0, margin_s=0.0)
        self.note_hostiles(st, a)
        # one first seen unlabeled waits the label grace (threats.Params.label_grace_s, Watch's "awaiting label"):
        # live 20261015_210709 21:28:21 a tormented soul (human body, notoriety 3) came into view 12 tiles off
        # before its name, was taken for a grey player and the run left; its name came the same second
        pk = [t for t in a.threats if hostile_player(t) and 0 <= t.distance <= self.watch.params.player_strike_range
              and "awaiting label" not in (t.reason or "")]
        if pk:
            t = pk[0]
            return f"hostile player {t.name or hex(t.serial)} ({t.kind}) at {t.distance} tiles"
        if self.args.leave_recall is None:
            return None
        reds = sorted((t for t in a.threats if hostile_player(t) and t.distance >= 0),
                      key=lambda t: t.distance)
        if reds:
            t = reds[0]
            return f"red player {t.name or hex(t.serial)} in view at {t.distance} tiles"
        names = self.attacked_by()
        if names:
            return f"{names[0]} is attacking us (server notice)"
        return None

    def rift_threat(self, st) -> str | None:
        """Why a time rift makes us leave now (RIFT_TEAR_TEXT on us, a monster's RIFT_EMERGE_TEXT), else None. Once one
        is heard it holds for the rest of the visit: the leave runs to the gate and is never called off as healed
        (leave_called_off), its spawns VeryFast behind us. The pets come on 'All Follow Me', no gathering (gathers)."""
        ev = self.link.events
        for e in ev[self.rift_scan:]:
            if e.get("ev") != "speech_heard":
                continue
            text = (e.get("text") or "").strip()
            if text == RIFT_TEAR_TEXT or text == RIFT_EMERGE_TEXT:
                if self.rift is None:
                    self.rift = {"t": time.monotonic(), "spawns": {}}
                if text == RIFT_EMERGE_TEXT and (s := e.get("serial")) is not None:
                    self.rift["spawns"][int(s, 16) if isinstance(s, str) else s] = e.get("name") or "a monster"
        self.rift_scan = len(ev)
        if self.rift is None:
            return None
        here, mobs = self.pos(st), st["world"]["mobiles"]
        seen = sorted((cheb(here, (m["x"], m["y"])), s, name) for s, name in self.rift["spawns"].items()
                      if (m := mobs.get(key_of(s))) is not None and m.get("x") is not None)
        if seen:
            return "a time rift spawned " + ", ".join(f"{name} 0x{s:08X} {d} off" for d, s, name in seen)
        if self.rift["spawns"]:
            return f"a time rift spawned {', '.join(self.rift['spawns'].values())}"
        return "a time rift tears open around us"

    def patrol_stop(self, st):
        """The crawl's patrol walk stops here (Mover.walk_to `stop`) when there is
        something to do: crawl.Crawl.interrupt, on the deaths and damage seen so far; --pets: an
        advance that would pull too much (tamer.Team.pull_check), or the pets fighting or left behind
        (patrol_hold); an eerie corpse to fill a soul jar at."""
        self.scan_events(st)
        if self.lag_watch(st):
            return f"lag: {self.lag.describe()}"
        if self.home_since is not None:
            # hunting home: a walk runs on from waypoint to waypoint (Crawl.chain) without a tick, so its end and its
            # reach are looked at here too. Live hunt-20261224-132939-b452 14:07:37: 10 tiles from the exit teleporter,
            # he ran a lap of 15 waypoints and left from the same tile 57 s later
            self.crawl.bound = self.out_bound(st)
            steps = self.crawl.route_steps(self.pos(st))
            if steps is not None and steps <= crawl.HOME_R:
                return f"hunting home: {steps} route steps from the way out"
        if why := self.crawl.interrupt(st) or (self.team.pull_check(st) or self.patrol_hold(st) or self.loot_back_due(st)
                                               if self.team is not None else None):
            return why
        if self.args.winterlands and (self.reindeer_near(st) is not None or self.gift_near(st) is not None):
            # the tick takes them up (combat_step: ride_reindeer, open_gift); the patrol walked past both until
            # 2026-12-20 (user: "reindeer mounts just standing there", "ignoring gifts on the ground at full health")
            return "a reindeer or a gift in reach"
        return "an eerie corpse to fill a soul jar at" if self.soul_corpse(st) is not None else None

    def patrol_hold(self, st) -> str | None:
        """--pets: why not to patrol now (the crawl waits, or goes back to the pets): a pet fighting (pets_busy)
        or one more than WALK_IN_LAG_R off or out of view (pets_lagging). User 2026-10-17, after Logan walked
        off on a 101-step patrol at 17:11:55 while the pets fought a tormented soul: "he should check that his
        pets are not currently fighting something before starting a patrol, and check during a patrol that his
        pets are still near him"."""
        if self.team is None:
            return None
        if self.args.winterlands and (ghost := next((p for p in self.team.pets(st) if p["dead"]), None)) is not None:
            # no leave there for a pet's death: no patrol till the vet supplies raise it (Team.to_pet, vet; pick_target
            # pulls nothing meanwhile)
            return f"{ghost['name']}'s ghost to raise ({ghost['dist']} off)"
        if WL_PATROL_UNSAFE and self.args.winterlands and (why := self.team.approach_unsafe(st, patrol=True)) is not None:
            return "bleeding out" if why.startswith("bleeding") else "hurt with no heal potion ready"
        return self.pets_busy(st) or self.pets_lagging(st) or self.team.stuck_wait(st) or self.team.order_out(st)

    def lag_watch(self, st) -> bool:
        """The lag guard (lag.LagGuard) on the proxy's round trips (movement.lag: none from a proxy that predates it):
        True while it is on. A player who sees two seconds of lag takes no new fight and walks nowhere he needn't (user
        2026-12-16, Logan dead on Ossuary 3 at 20:09:35 under 2 s of lag: docs/HUNT_LOOP.md "Lag")."""
        flip = self.lag.update(st["movement"].get("lag"), time.monotonic())
        if flip == "on":
            log(f"lag: {self.lag.describe()}; holding: no new pull, no patrol, no corpse walk, the pets on guard")
            self.count("lag_holds")
        elif flip == "off":
            self.lag_leaving = False
            log(f"lag: cleared ({self.lag.describe()}) after {self.lag.lasted:.0f} s, at worst {self.lag.peak} ms; "
                f"going on")
        return self.lag.on

    def lag_leave(self, st) -> str | None:
        """Why to leave for the lag: on for lag.LEAVE_S with a monster within lag.NEAR_R (monster_near); once it fired,
        until the lag clears, so the walk out isn't called off when the monsters fall behind. None otherwise."""
        if not self.lag_watch(st) or (held := self.lag.held(time.monotonic())) < lag_mod.LEAVE_S:
            return None
        near = self.monster_near(st, lag_mod.NEAR_R)
        if near is None and not self.lag_leaving:
            return None
        self.lag_leaving = True
        return f"lag: {self.lag.describe()} for {held:.0f} s" + (f" with {near} near" if near else "")

    def monster_near(self, st, r: int) -> str | None:
        """The nearest monster within r (no pet, attackable, threats.identify's "monster"): "<name> <d> off", or None."""
        world, me, pos = st["world"], self.me(st), self.pos(st)
        labels = world.get("labels") or {}
        near = [(cheb(pos, (m["x"], m["y"])), labels.get(k) or m.get("name") or "a monster")
                for k, m in world["mobiles"].items()
                if serial_of(k) != me and serial_of(k) not in self.dead and m.get("x") is not None
                and not m.get("pet") and m.get("notoriety") in combat.ATTACKABLE_NOTORIETY
                and cheb(pos, (m["x"], m["y"])) <= r and threats.identify(m, labels.get(k))[0] == "monster"]
        if not near:
            return None
        d, name = min(near)
        return f"{name} {d} off"

    def lag_hold(self, st) -> bool:
        """The tick's hold while lagged, nothing to fight: the pets on guard, no walk. True when it held."""
        if not self.lag.on:
            return False
        if self.team is not None and self.team.guard_needed and self.team.guard():
            return True
        self.doing("hold", f"Holding for the lag: {self.lag.describe()}")
        time.sleep(POLL_S)
        return True

    def pets_busy(self, st) -> str | None:
        """A live pet fighting: a monster on a pet (Team.pet_attackers: in war mode beside a pet hurt lately),
        or a pet in war mode within PET_BUSY_R of a monster in war mode (war_foes) on the pet's floor (pet_reaches),
        not one on another player or his pets (Team.elsewhere) that no pet of ours swings at: live 2026-10-24
        19:01:21-19:02:07 "GraveRobber is fighting" stopped the patrol beside a purger on Gix's boreal faerie wyrm,
        nine times; guarding pets keep war mode on. Not one on a ledge or floor the pets can't reach (on_our_floor):
        live 2026-10-19 19:34-19:35 an insane reanimator at z 30 hit GraveRobber at z 5 below it. A pet a floor above
        or below the monster isn't fighting it (pets_locked): live 2026-11-15 14:19:29-14:26 (hunt-20261115-131045-6072,
        Ossuary level 2) the three pets stood on a wall top at (5627, 1284, 0), 1 tile and 20 z off a black cat at
        (5627, 1283, -20), war mode on, no hit either way; "SlipAndSlide is fighting" held the patrol 6.5 min.
        Or a monster in war mode the pets are on (Team.engaged: hurt within ENGAGED_S, a live pet within PET_REACH) with a
        pet in war mode on its floor: the casters fight from where they stand, up to 12 off. Live 2026-12-13 00:08:48-54
        (hunt-20261212-235847-e6e2, Maus 3) Bussin and AlaFlambe cast at a master reanimator from 4 off (its hits 100 ->
        73), none of this held, and the stuck pet's 'All Follow Me' (Team.rejoin) called them off it for a 73-step
        patrol. Their own hits on it (Team.pets_hurt) show they reach it whatever the floors look like: neither our floor
        (war_foes: on_our_floor) nor the pet's (pet_reaches) drops it then. Live 2026-12-18 21:09:41-59
        (hunt-20261218-210505-c482, Time Dungeon level 1) the pets cast at an apostate scout up a land slope at (7384,
        1199, -5) from (7380, 1206, -26), 7 off, 21 z below and 9 steps' walk from it, a number on it every second (100 ->
        55); Logan 9 off them at (7371, 1206, -30), 18 steps from it: both floor checks dropped it and the stuck pet's
        'All Follow Me' called them off it."""
        if self.team is None:
            return None

        def reach(s) -> bool:
            m = st["world"]["mobiles"].get(f"0x{s:08X}")
            return m is not None and m.get("x") is not None and self.on_our_floor(st, s, m)
        if any(reach(s) for s in self.team.pet_attackers(st)):
            return "the pets are fighting"
        foes = self.war_foes(st)
        for p in self.team.pets(st):
            if not p["dead"] and p["war"] and any(cheb((p["x"], p["y"]), (m["x"], m["y"])) <= PET_BUSY_R
                                                  and self.pet_reaches(st, p, m) for _, m in foes):
                return f"{p['name']} is fighting"
        for s, m in foes:
            if (p := self.pet_on(st, s, m)) is not None:
                return f"{p['name']} is fighting the {aggro.type_key(m.get('name')) or 'monster'} " \
                       f"{cheb((p['x'], p['y']), (m['x'], m['y']))} off"
        return None

    def pet_on(self, st, serial: int, mob: dict) -> dict | None:
        """The live pet in war mode on `mob`'s floor within PET_REACH of it while the pets are on it (Team.engaged: hurt
        within ENGAGED_S, a pet within PET_REACH), else None; `mob` in war mode (war_foes). A ranged fight
        Team.pet_attackers (a monster beside a hurt pet) misses: the casting pets stand up to 12 off (pets_busy). With the
        pets' hits on it (Team.pets_hurt) any floor: they reach it."""
        hit = self.team.pets_hurt(st, serial)
        if not hit and not self.team.engaged(st, serial):
            return None
        return next((p for p in self.team.pets(st) if not p["dead"] and p["war"]
                     and cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= tamer.PET_REACH
                     and (hit or self.pet_reaches(st, p, mob))), None)

    def war_foes(self, st) -> list[tuple[int, dict]]:
        """[(serial, mobile)]: the monsters in war mode in reach of us (on_our_floor) or with the pets' hits on them
        (Team.pets_hurt) that may be fighting our pets: not one on another player or his pets (Team.elsewhere) that no
        pet of ours swings at (pets_busy)."""
        world = st["world"]
        now = time.time()
        ours = {serial_of(sw["defender"]) for a, sw in (world.get("swings") or {}).items()
                if serial_of(a) in self.team.roster and sw.get("defender") is not None
                and now - (sw.get("t") or 0) <= SWING_RECENT_S}
        return [(serial_of(k), m) for k, m in world["mobiles"].items()
                if m.get("x") is not None and not m.get("pet") and serial_of(k) not in self.team.roster
                and serial_of(k) not in self.dead and (m.get("flags") or 0) & threats.FLAG_WARMODE
                and m.get("notoriety") in combat.ATTACKABLE_NOTORIETY
                and (self.on_our_floor(st, serial_of(k), m) or self.team.pets_hurt(st, serial_of(k)))
                and (serial_of(k) in ours or self.team.elsewhere(st, m, serial_of(k)) is None)]

    def pet_reaches(self, st, pet: dict, mob: dict) -> bool:
        """`pet` (a Team.pets row) on `mob`'s floor: the map surface under the pet (nearest its z) within FLOOR_Z_TOL
        of the one under `mob`. True without map data or a z."""
        walk = self.mover.walk_map(st)
        if walk is None or pet.get("z") is None:
            return True
        return abs(los.surface_z(walk, pet["x"], pet["y"], pet["z"])
                   - los.surface_z(walk, mob["x"], mob["y"], mob.get("z") or 0)) <= FLOOR_Z_TOL

    def pets_locked(self, st) -> list[tuple[dict, dict]]:
        """[(pet, monster)]: a live pet in war mode within PET_BUSY_R of monsters in war mode (war_foes), all of them a
        floor above or below it (pet_reaches) and none with the pets' hits on it (Team.pets_hurt): locked on one it can't
        reach (pets_busy; Team.unlock calls it off)."""
        if self.team is None:
            return []
        foes = self.war_foes(st)
        out = []
        for p in self.team.pets(st):
            near = [(s, m) for s, m in foes if cheb((p["x"], p["y"]), (m["x"], m["y"])) <= PET_BUSY_R]
            if not p["dead"] and p["war"] and near \
                    and not any(self.pet_reaches(st, p, m) or self.team.pets_hurt(st, s) for s, m in near):
                out.append((p, near[0][1]))
        return out

    def track(self, st):
        """Hits lost (the visit's, the engagement's, the crawl zone's) and, crawling, the
        zone's time and the creatures in view (crawl.Crawl.account)."""
        hits, lost = st["world"]["self"].get("hits"), 0
        if hits is not None:
            if self.prev_hits is not None and hits < self.prev_hits:
                lost = self.prev_hits - hits
                self.count("hits_lost", lost)
                if self.fight_rec is not None:
                    self.fight_rec["hits"] += lost
            self.prev_hits = hits
        if self.crawl is not None and self.visit is not None:
            self.crawl.account(st, lost)

    def died(self, st, reason):
        """A `death` juncture and job event, then Abort. Cause "pk" with a hostile player in view, one seen within
        RED_RECENT_S (hostile_seen) or "… is attacking you!" over us that long (live 2026-10-22 18:53:48 Botan
        killed Logan beside him and the juncture said "unknown": no player in view by the ghost's first read)."""
        a = self.watch.update(st, recall_s=0.0, margin_s=0.0)
        players = [t for t in a.threats if t.hostile and t.player]
        now = time.monotonic()
        recent = [n for _, t, n in self.hostile_seen.values() if now - t <= RED_RECENT_S] \
            + [t[: -len(ATTACKED_BY)] for t in self.lines_over_us(st, RED_RECENT_S) if t.endswith(ATTACKED_BY)]
        cause = "pk" if players or recent else ("mob" if self.attackers(st) or a.under_attack else "unknown")
        data = {"reason": reason, "cause": cause, "attackers": self.attackers(st), "threats": a.to_dict(),
                "players_recent": sorted(set(recent))}
        winter = bool(self.args.winterlands) and self.visit is not None and not self.ghost
        if self.halt != "dead" and not winter:   # once: a read after the Abort sees the ghost again (on_error's)
            self.corpse_record(st, cause)        # a Winterlands corpse holds nothing: all is blessed there
        self.halt = "dead"
        self.memory.juncture("hunt", "death", f"Died ({cause}): {reason}", "urgent", data)
        self.memory.job_event("hunt", "death", data, **self._where(st))
        if winter:
            raise WinterlandsDeath(f"died ({cause}): {reason}")
        raise Abort(f"died ({cause}): {reason}")

    # ------------------------------------------------------------ the corpse run (docs/HUNT_LOOP.md "The corpse run")
    def corpse_key(self) -> str:
        return charsel.meta_key(CORPSE_RUN_KEY, self.memory.char_serial)

    def corpse_record(self, st, cause):
        """At a death: a death to monsters (cause "mob") leaves the record the next run's corpse run goes back to
        (CORPSE_RUN_KEY: the tile, facet, epoch time, our corpse's serial when the server has sent it, the dungeon and
        the run's spot); any other death clears it (user 2026-12-13: "not worth doing if we die to a red; they'll
        probably have already taken our good stuff"). One record: a new death replaces the old."""
        if cause != "mob":
            task_wrap.meta_set(self.memory, self.corpse_key(), None)
            log(f"corpse run: none ({'a red at the death' if cause == 'pk' else 'the cause of the death unknown'})")
            return
        pos, facet = self.pos(st), st["world"]["self"].get("map")
        corpse = self.own_corpse(st, (pos[0], pos[1]))
        d = escape_mod.dungeon_at(pos, facet)
        rec = {"x": pos[0], "y": pos[1], "z": pos[2] if len(pos) > 2 else None, "facet": facet,
               "t": round(time.time(), 1), "corpse": key_of(corpse[0]) if corpse else None,
               "dungeon": d.get("name") if d else None, "spot": list(self.spot) if self.spot else None, "cause": cause}
        task_wrap.meta_set(self.memory, self.corpse_key(), json.dumps(rec))
        log(f"corpse run: recorded the death at ({rec['x']}, {rec['y']}) in {rec['dungeon'] or 'an unknown place'}"
            + (f", our corpse {rec['corpse']}" if rec["corpse"] else ", our corpse not seen yet"))

    def own_corpse(self, st, tile, serial=None) -> tuple[int, dict] | None:
        """(serial, item) of our own corpse on the ground (a corpse or its bones), strictly, the first of: the recorded
        `serial`; one the server's 0xDEAD names us the owner of (`owner`; live it comes each time the corpse comes into
        view), the nearest `tile`; a human-bodied one on `tile` or beside it named for us ("the remains of Logan Wolf",
        live) with no 0xDEAD seen. Never one whose 0xDEAD names someone else (ANTICHEAT.md rule 17)."""
        me, name = self.me(st), (st["world"]["self"].get("name") or "").strip().lower()
        best = None                          # ((rank, tiles from `tile`), serial, item)
        for k, it in st["world"]["items"].items():
            if it.get("container") is not None or it.get("graphic") not in (combat.CORPSE_GRAPHIC, BONES_GRAPHIC):
                continue
            s, owner, rank = serial_of(k), it.get("owner"), None
            if owner is not None and serial_of(owner) != me:
                continue                     # 0xDEAD names someone else: never
            d = cheb((it["x"], it["y"]), tile) if tile is not None and it.get("x") is not None else 1 << 16
            if s == serial:
                rank = 0                     # the recorded one (an earlier death's corpse may lie about too)
            elif owner is not None:
                rank = 1
            elif d <= 1 and it.get("amount") in threats.HUMAN_BODIES and name \
                    and re.fullmatch(rf"(the remains of )?{re.escape(name)}", (it.get("name") or "").strip().lower()):
                rank = 2
            if rank is not None and (best is None or (rank, d) < best[0]):
                best = ((rank, d), s, it)
        return best[1:] if best is not None else None

    def corpse_age(self) -> float:
        return time.time() - self.corpse_run["t"]

    def corpse_clear(self, line: str, outcome: str, st=None, **data):
        """The record used up (single use): taken, given up or gone. A `corpse_run` job event."""
        rec, self.corpse_run = self.corpse_run, None
        if self.crawl is not None:
            self.crawl.goal = None
        task_wrap.meta_set(self.memory, self.corpse_key(), None)
        log(f"corpse run: {line}")
        st = st or self.state()
        self.memory.job_event("hunt", "corpse_run", {"outcome": outcome, "record": rec, **data}, **self._where(st))

    def corpse_start(self, st):
        """The store's record taken up once a run (the walk in's start, else the first tick inside) when the death was in
        this dungeon (`dungeon` and `facet`), whatever its floor (user 2026-12-13: "It should do a corpse run no matter
        what floor the corpse is on"), and younger than CORPSE_RUN_S: a floor the walk in passes is taken on the way
        (corpse_on_way), the crawl's on the hunt (corpse_step), any other by the known teleporters (corpse_away). One
        older is given up and cleared; one of another dungeon or facet is left for a run there."""
        self.corpse_checked = True
        raw = task_wrap.meta_get(self.memory, self.corpse_key())
        if not raw:
            return
        rec = json.loads(raw)
        self.corpse_run = rec
        mins = self.corpse_age() / 60
        if self.corpse_age() >= CORPSE_RUN_S:
            self.corpse_clear(f"given up: {mins:.0f} min since the death", "expired", st)
            return
        facet = st["world"]["self"].get("map")
        # the run's dungeon, not where we stand: the walk in starts at the recall's landing outside (live 2026-12-16
        # 14:35:47, hunt-20261216-143248-b5b5: "the death at (5671, 1067) (the Ossuary) isn't in this dungeon" at the
        # Ossuary's outside landing (1213, 2816), the record never looked at again)
        d = self.run_dungeon(st)
        tile = (rec["x"], rec["y"])
        here = d.get("name") if d else None
        crawling = self.args.crawl or self.args.crawl_loop
        if not crawling or (rec.get("facet") or 0) != (facet or 0) or rec.get("dungeon") != here:
            self.corpse_run = None
            log(f"corpse run: the death at {tile} ({rec.get('dungeon') or 'unknown place'}) isn't in this "
                + ("dungeon" if crawling else "run (no crawl)") + "; not now")
            return
        log(f"corpse run: to our corpse at {tile} first, {mins:.1f} min since the death"
            + (f" ({rec['corpse']})" if rec.get("corpse") else "") + ", fighting on the way")

    def run_dungeon(self, st) -> dict | None:
        """The run's dungeon (escape.dungeon_at): the one we stand in, else the one the first --leave-gate / --enter-via
        lies in (outside, at the recall's landing, the run's own); None for a run with neither in a known dungeon."""
        facet = st["world"]["self"].get("map")
        for p in [self.pos(st), *(self.args.leave_gate or []), *(self.args.enter_via or [])]:
            if p is not None and (d := escape_mod.dungeon_at(p, facet)) is not None:
                return d
        return None

    def corpse_on_way(self, tele):
        """The walk in's leg to the teleporter `tele` (walk_in_legs): our corpse on the floor we stand on (a route to
        it from here; the planner never crosses a teleporter) is fought to and looted first (corpse_fetch), with the
        age rule; then the leg. Live 2026-12-13 20:17:08 (hunt-20261213-201609-79f4, a Mount Petram level 3 run) Logan
        died on level 1 beside its strip, on the walk in."""
        st = self.state()
        tile = (self.corpse_run["x"], self.corpse_run["y"])
        if self.corpse_age() >= CORPSE_RUN_S:
            self.corpse_clear(f"given up: {self.corpse_age() / 60:.0f} min since the death", "expired", st)
            return
        if self.mover.plan(st, nav.within(tile, 1), mobiles=False)[0] is None:
            return
        log(f"corpse run: our corpse at {tile} lies on this floor, before the teleporter at {tele[0]},{tele[1]}: "
            f"to it first")
        self.corpse_fetch()
        if self.team is not None:
            self.team.follow()

    def corpse_fetch(self):
        """Our corpse off the crawl's floor (corpse_on_way, corpse_away): fought to as a --fight-via leg is
        (walk_in_fought: what's in reach killed, the shy ones' rules, the pets with us), given up past CORPSE_RUN_S on
        the way or when the leg can't get there; at it, looted (corpse_there)."""
        rec = self.corpse_run
        tile = (rec["x"], rec["y"])
        label = f"corpse run: to our corpse at {tile[0]},{tile[1]}"
        self.walk_hits, self.walk_hurt_t = None, -1e9      # walk_hurt's, as walk_in_legs sets them

        def late(_s):
            return f"{self.corpse_age() / 60:.0f} min since the death" if self.corpse_age() >= CORPSE_RUN_S else None
        try:
            there = self.walk_in_fought(label, tile, kind="loot", bail=late)
        except Abort as e:
            if self.halt == "dead" or not str(e).startswith(label):
                raise
            self.corpse_clear(f"given up: {str(e)[len(label) + 2:]}", "no_route")
            return
        if not there:
            self.corpse_clear(f"given up: {self.corpse_age() / 60:.0f} min since the death", "expired")
            return
        self.corpse_there(self.state(), tile)

    def corpse_away(self, st) -> bool:
        """Our corpse on a floor neither the walk in passed nor the crawl's (one deeper, or off the run's way): through
        the known teleporters of this dungeon to its floor (floor_route; each leg fought through, corpse_hops), the
        corpse fought to and looted (corpse_fetch), then back to the crawl's floor the same way and the hunt goes on;
        no way back: out by the nearest moongate (corpse_return). True: it acted."""
        tile = (self.corpse_run["x"], self.corpse_run["y"])
        here = tuple(self.pos(st)[:2])
        hops = self.floor_route(st, tile)
        if not hops:
            self.corpse_clear(f"given up: no way from {here} to its floor by the known teleporters", "no_route", st)
            return True
        log(f"corpse run: our corpse at {tile} lies on another floor: through the teleporter(s) at "
            + ", ".join(f"{t[0]},{t[1]}" for t in hops))
        try:
            self.corpse_hops(hops)
            self.corpse_fetch()
        except Abort as e:
            if self.halt == "dead" or not str(e).startswith("corpse run"):
                raise
            if self.corpse_run is not None:
                self.corpse_clear(f"given up: {e}", "no_route")
        self.corpse_return()
        return True

    def floor_route(self, st, goal, r: int = 1) -> list | None:
        """The known teleporters of the dungeon we stand in (Mover.landings: the seeds, the store's, this session's)
        to step through, in order, from here to a floor with a route to within `r` of `goal`: [] when ours has one,
        None when none does within CORPSE_HOPS. Breadth first over the landings, each tried once."""
        facet = st["world"]["self"].get("map")
        here = tuple(self.pos(st)[:3])
        d = escape_mod.dungeon_at(here, facet)
        if d is None:
            return [] if self.mover.plan(st, nav.within(goal, r), mobiles=False)[0] is not None else None
        lands = {t: tuple(to[1:4]) for t, to in self.mover.landings(facet).items()
                 if (to[0] or 0) == (facet or 0) and None not in to[1:4] and escape_mod.dungeon_at(t, facet) is d}

        def at(p):
            return {**st, "movement": {**st["movement"], "pos": list(p)}}
        frontier, seen = [(here, [])], [here]
        for _ in range(CORPSE_HOPS + 1):
            nxt = []
            for p, hops in frontier:
                s = at(p)
                if self.mover.plan(s, nav.within(goal, r), mobiles=False)[0] is not None:
                    return hops
                for t, land in lands.items():
                    if t in hops or any(cheb(land, q) <= 2 for q in seen):
                        continue
                    if self.mover.plan(s, nav.within(t, 0), mobiles=False)[0] is None:
                        continue
                    seen.append(land)
                    nxt.append((land, hops + [t]))
            frontier = nxt
        return None

    def corpse_hops(self, hops, way: str = "to"):
        """Through each known teleporter of `hops` (floor_route) in turn: to beside it fought through (walk_in_fought),
        the pets with us (wait_pets: never through one without them), the step onto it (onto). Abort when a leg can't."""
        self.walk_hits, self.walk_hurt_t = None, -1e9      # walk_hurt's, as walk_in_legs sets them
        for tile in hops:
            label = f"corpse run: {'back ' if way == 'back' else ''}to the teleporter at {tile[0]},{tile[1]}"
            path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
            if not path:
                raise Abort(f"{label}: no route onto it")
            if len(path) >= 2 and not self.walk_in_fought(label, tuple(path[-2]), kind="enter"):
                raise Abort(f"{label}: stopped short")
            if self.team is not None and not self.team.together(self.link.state(), at=tile[:2]):
                self.wait_pets(label, tile[:2])
            self.onto(tile, label)
            if self.team is not None:
                self.team.landed(self.state(), "in")

    def corpse_return(self):
        """After corpse_away: back on the crawl's floor (by the known teleporters, corpse_hops) and the hunt goes on; no
        way back planned (or its legs failing): the run's leave (`stranded`, tick) by the nearest moongate known in the
        dungeon or in view (put first among the leave gates)."""
        st = self.state()
        floor = self.crawl.floor if self.crawl is not None else None
        on = lambda s: floor is None or floor.nearest(self.pos(s)) is not None    # noqa: E731
        if on(st):
            return
        hops = self.floor_route(st, self.spot)
        if hops:
            log("corpse run: back to the hunt's floor through the teleporter(s) at "
                + ", ".join(f"{t[0]},{t[1]}" for t in hops))
            try:
                self.corpse_hops(hops, "back")
            except Abort as e:
                if self.halt == "dead" or not str(e).startswith("corpse run"):
                    raise
                log(f"{e}")
            st = self.state()
            if on(st):
                log(f"corpse run: back on the hunt's floor at {tuple(self.pos(st)[:2])}; hunting on")
                return
        here, facet = tuple(self.pos(st)[:2]), st["world"]["self"].get("map")
        seen = [(it["x"], it["y"]) for it in (st["world"].get("items") or {}).values()
                if it.get("graphic") in moongate.GATE_GRAPHICS and not it.get("container") and it.get("x") is not None]
        best = None
        for g in dict.fromkeys([*seen, *self.known_gates(here, facet, False), *self.leave_gates]):
            path, _ = self.mover.plan(st, nav.within(g, 0), mobiles=False)
            if path and (best is None or len(path) < best[1]):
                best = (g, len(path))
        why = f"corpse run: no way back to the hunt's floor from {here} by the known teleporters"
        if best is not None:
            if best[0] in self.leave_gates:
                self.leave_gates.remove(best[0])
            self.leave_gates.insert(0, best[0])
            why += f"; out by the nearest moongate, {best[0]} ({best[1] - 1} steps)"
        log(why)
        self.stranded = why

    def corpse_step(self, st) -> bool:
        """The tick's corpse run, ahead of the crawl's patrol (the tick gives it up past CORPSE_RUN_S): the patrol walk
        to our corpse's tile (Crawl.to_goal: the patrol's stops and holds; the tick's fights, heals and loot come
        first); within LOOT_RANGE of it, our corpse looted (corpse_there), or "the corpse is gone" when it isn't there.
        Off the crawl's floor: corpse_away. True when it did something."""
        rec = self.corpse_run
        tile = (rec["x"], rec["y"])
        if self.crawl.floor is None or self.crawl.floor.nearest(tile) is None:
            return self.corpse_away(st)
        found = self.own_corpse(st, tile, serial_of(rec["corpse"]) if rec.get("corpse") else None)
        if found is not None and found[1].get("x") is not None:
            tile = (found[1]["x"], found[1]["y"])
        if cheb(self.pos(st), tile) > combat.LOOT_RANGE:
            self.crawl.goal = tile
            label = f"to our corpse at {tile[0]},{tile[1]}"
            try:
                self.crawl.to_goal(st, 1, label)
            except Abort as e:
                if "no route" not in str(e):
                    raise
                self.corpse_clear(f"given up: {e}", "no_route")
            return True
        self.corpse_there(st, tile, found)
        return True

    def corpse_there(self, st, tile, found=None):
        """Within LOOT_RANGE of our corpse's tile: our corpse (own_corpse; CORPSE_WAIT_S for it to show) looted
        (loot_own), else "the corpse is gone"."""
        rec = self.corpse_run
        if found is None:
            found = self.own_corpse(st, tile, serial_of(rec["corpse"]) if rec.get("corpse") else None)
        if found is None:
            st = self.wait_for(lambda s: self.own_corpse(s, tile, serial_of(rec["corpse"]) if rec.get("corpse")
                                                         else None) is not None, CORPSE_WAIT_S) or self.state()
            found = self.own_corpse(st, tile, serial_of(rec["corpse"]) if rec.get("corpse") else None)
        if found is None:
            self.corpse_clear("the corpse is gone", "gone", st)
            return
        self.loot_own(*found)

    def loot_own(self, corpse: int, it: dict):
        """Our own corpse (own_corpse's strict match), opened and looted into the backpack: everything that fits under
        the weight limit less LOOT_WEIGHT_MARGIN, in corpse_run_order (the crook, the other hand items: the weapon, the
        spellbook; then instruments, armor, the rest), an item too heavy left for the next one that fits (user
        2026-12-13: "It should not loot itself over the weight limit"). Then the record is cleared and the hunt goes
        on."""
        st = self.state()
        name = it.get("name") or "our corpse"
        self.doing("loot", f"Looting our corpse ({self.corpse_age() / 60:.0f} min since the death)",
                   (it["x"], it["y"]), corpse)
        pack = self.backpack(st)
        self.open_for((pack, True))
        self.human.wait("use")
        mark = len(self.link.events)
        self.link.act(actions.dclick(corpse))

        def answered(s):
            a = self.open_answer(mark, corpse)
            return a is not None and (a != "open" or bool(combat.corpse_contents(s["world"], corpse)))
        st = self.wait_for(answered, CONTAINER_WAIT_S) or self.state()
        answer = self.open_answer(mark, corpse)
        if answer != "open":
            self.corpse_clear(f"opening {name} {'got no answer' if answer is None else f'refused ({answer!r})'}; "
                              f"leaving it", "refused", st)
            return
        world = st["world"]
        items = corpse_run_order(combat.corpse_contents(world, corpse), world["items"],
                                 lambda x: hunt_return.price(x, self.prices))
        taken, left, rejects, stop = [], [], 0, False
        armor = []                          # the armor taken back: spare once the re-gear dressed us (spare_armor)
        opened = set()                      # bags of ours that didn't come whole: their contents went on the list
        n = -1
        while n + 1 < len(items):
            n += 1
            k, x = items[n]
            what = combat.item_name(x) or f"0x{x.get('graphic') or 0:04X}"
            if stop:
                left += [(combat.item_name(y) or "item", "a leave rule") for _, y in items[n:]]
                break
            st = self.state()
            me = st["world"]["self"]
            if self.leave_reason(st):
                stop = True
                left.append((what, "a leave rule"))
                continue
            if me.get("hits") is not None and self.frac(me) < self.heal_at_now() and self.heal(st):
                me = self.state()["world"]["self"]
            wmax, stones = weight_max(me), held_weight(world["items"], k, x)
            if me.get("weight") is not None and wmax and me["weight"] + stones > wmax - LOOT_WEIGHT_MARGIN:
                left.append((what, f"weight {me['weight']}/{wmax}, ~{stones:.0f} stones"))
                continue
            got = self.grab(k, x, pack)
            if got == "taken":
                taken.append(what + (f" x{x['amount']}" if (x.get("amount") or 1) > 1 else ""))
                if regear_mod.tile_layer(x.get("graphic")) in aspects.ARMOR_LAYERS:
                    armor.append(serial_of(k))
            elif got == "stop":
                stop = True
                left.append((what, "a leave rule"))
            elif (inner := self.open_own_bag(k, x, opened)) is not None:
                # a bag that won't come whole (the server sent it back: "That container cannot hold more ...", the
                # pack's item cap counting what's in it; live hunt-20261222-091902-e773 09:29:05, the bag with the
                # trapped pouches and the visit's gold left on the corpse): what's in it, one by one, gold first
                items[n + 1:n + 1] = inner
                left.append((what, "the server sent it back; what's in it taken one by one"))
            else:
                rejects += got == "rejected"
                left.append((what, "lift rejected" if got == "rejected" else "it didn't come (the server sent it back)"))
        st = self.state()
        if armor:
            key = charsel.meta_key(CORPSE_SPARES_KEY, self.memory.char_serial)
            had = json.loads(task_wrap.meta_get(self.memory, key) or "[]")
            task_wrap.meta_set(self.memory, key, json.dumps(sorted(set(had) | set(armor))))
        log(f"corpse run: took {len(taken)} item(s) from {name}: {', '.join(taken) or 'nothing'}")
        if left:
            log(f"corpse run: left {len(left)}: " + ", ".join(f"{w} ({why})" for w, why in left))
        self.corpse_clear(f"looted ({len(taken)} taken, {len(left)} left); hunting on", "looted", st,
                          corpse=key_of(corpse), taken=taken, left=[list(x) for x in left], lift_rejects=rejects)

    def open_own_bag(self, k, x, opened: set) -> list | None:
        """A container of ours on our corpse that didn't come whole (grab: rejected or sent back): opened (once,
        pouch.open_container, as the client does: a trapped pouch goes off on the first double-click) and its contents in
        corpse_run_order, for loot_own to take one by one; None for anything else, or nothing in it."""
        import uomap
        s = serial_of(k)
        t = uomap.tiledata().item(x.get("graphic") or 0)
        if s in opened or t is None or not t.flags & uomap.TileFlag.CONTAINER:
            return None
        opened.add(s)
        what = combat.item_name(x) or f"0x{x.get('graphic') or 0:04X}"
        if why := pouch.open_container(escape_mod.LinkIO(self.link), self.human, self.link.state()["world"], s,
                                       log=log):
            log(f"corpse run: {what} didn't come whole and won't open ({why})")
            return None
        world = self.state()["world"]
        inner = corpse_run_order(combat.corpse_contents(world, s), world["items"],
                                 lambda y: hunt_return.price(y, self.prices))
        log(f"corpse run: {what} didn't come whole (the server sent it back): taking its {len(inner)} item(s) "
            f"one by one")
        return inner or None

    def state(self):
        st = self.link.state()
        if self.check_guards(st):
            # a guard acted (a potion, the vet supplies, an area peace: seconds): what follows decides on now, not on
            # the read before it (live 2026-10-28 22:53:22 "retreating ... at 31/100 hits", read at 17.6 before the
            # guard's potion and vet supplies; Logan was at 6 by then and dead at 21.93)
            st = self.link.state()
        self.scan_events(st)
        self.learn_gates(st)
        return st

    def learned_gates(self, dungeon: str) -> dict:
        """The moongates the store learned in `dungeon` (learn_gates): (x, y) -> {at, hue, serial, ghost, t}."""
        got = self.gates_learned.get(dungeon)
        if got is None:
            raw = task_wrap.meta_get(self.memory, f"{MOONGATES_KEY}:{dungeon}")
            got = self.gates_learned[dungeon] = {tuple(r["at"][:2]): r for r in json.loads(raw)} if raw else {}
        return got

    def known_gates(self, pos, facet, ghost: bool) -> list[tuple[int, int]]:
        """Every moongate known in the dungeon `pos` stands in, any hue and level: the data's (escape.dungeon_gates:
        the scenarios' and the captures', harness/sim/gate_scan.py) and the store's (learn_gates); a death gate (sent
        only to the dead) only for a `ghost`. [] outside every known dungeon."""
        d = escape_mod.dungeon_at(pos, facet)
        if d is None:
            return []
        learned = [t for t, r in self.learned_gates(d["name"]).items() if ghost or not r["ghost"]]
        return list(dict.fromkeys([*escape_mod.dungeon_gates(pos, facet, ghost), *learned]))

    def learn_gates(self, st):
        """A moongate in view inside a known dungeon that neither the data (escape.dungeon_gates) nor the store knows:
        remembered in the store (MOONGATES_KEY, per dungeon: tile, z, hue, serial, seen only as a ghost), for the ghost's
        way out next time (ghost_gate_way, known_gates; user 2026-12-14: "The runner should just take the nearest gate
        out when dead, including ghost gates"). A learned ghost-only one seen alive: no longer a ghost's only. Hue 0
        moongates are a player's Gate Travel (short-lived, gate_scan): left out."""
        facet, ghost = st["world"]["self"].get("map"), self.is_dead(st)
        for key, it in (st["world"].get("items") or {}).items():
            if it.get("graphic") not in moongate.GATE_GRAPHICS or it.get("container") or it.get("x") is None \
                    or not it.get("hue"):
                continue
            tile = (it["x"], it["y"])
            if (facet, *tile, ghost) in self.gates_checked:
                continue
            self.gates_checked.add((facet, *tile, ghost))
            d = escape_mod.dungeon_at(tile, facet)
            if d is None or tile in escape_mod.dungeon_gates(tile, facet, ghost=ghost):
                continue
            learned = self.learned_gates(d["name"])
            if tile in learned and (ghost or not learned[tile]["ghost"]):
                continue
            learned[tile] = {"at": [*tile, it.get("z")], "hue": it.get("hue"), "serial": key, "ghost": ghost,
                             "t": round(time.time(), 1)}
            task_wrap.meta_set(self.memory, f"{MOONGATES_KEY}:{d['name']}", json.dumps(list(learned.values())))
            log(f"moongates: learned the one at {tile} in {d['name']} (hue {it.get('hue')}, {key}"
                f"{', seen as a ghost' if ghost else ''})")

    # ------------------------------------------------------------ world lookups
    def me(self, st) -> int:
        return st["movement"]["self_serial"]

    def pos(self, st):
        return self.link.pos(st)

    def frac(self, d: dict, cur="hits", top="hits_max") -> float:
        c, m = d.get(cur), d.get(top)
        return c / m if c is not None and m else 1.0

    def at_hunt(self, st) -> bool:
        if self.spot is None:
            return False
        if self.crawl is not None and self.crawl.floor is not None and self.pos(st) in self.crawl.floor:
            return True
        return min(cheb(self.pos(st), self.spot), cheb(self.pos(st), self.fight_spot)) <= combat.VIEW_RANGE

    def anchor(self, st):
        """Where the pull range, the corpse range and Stationary Penalty walks are measured
        from: where we stand when crawling or before the first arrival (walk_in_fight: no
        fight spot yet), else the fight spot."""
        if self.crawl is not None or self.fight_spot is None:
            return tuple(self.pos(st)[:2])
        return self.fight_spot

    def wanted(self, world, key, mob) -> bool:
        text = ((world.get("labels") or {}).get(key) or mob.get("name") or "").lower()
        return bool(text) and all(w in text for w in self.words)

    def live_target(self, st, serial, spell_range=None):
        """(mob, why not): `serial` is live in the world model, not reported dead,
        passes the attack guard and is on screen (within spell_range if given)."""
        world, key = st["world"], key_of(serial)
        mob = world["mobiles"].get(key)
        if mob is None or serial in self.dead:
            return None, "no longer in the client's world"
        ok, why = combat.attackable(world, key)
        if not ok:
            return None, why
        d = cheb(self.pos(st), (mob["x"], mob["y"]))
        if d > (spell_range if spell_range is not None else combat.VIEW_RANGE):
            return None, f"{d} tiles away"
        return mob, ""

    def attackers(self, st) -> list[dict]:
        """Live mobiles attacking us within SWING_RECENT_S (module docstring): a 0x2F
        swing at us (world.swings), the mob our own latest swing is at while it is within CHASE_R, or a war-mode
        creature within its melee reach of us (aggro.melee_reach: 1, the frenzyfin's 2) while we take damage. `how`
        says which; `reach` is its melee reach."""
        world, me = st["world"], self.me(st)
        labels = world.get("labels") or {}
        now, pos, found = time.time(), self.pos(st), {}
        for att, sw in (world.get("swings") or {}).items():
            a, d, age = serial_of(att), serial_of(sw.get("defender")), now - (sw.get("t") or 0)
            if age > SWING_RECENT_S:
                continue
            if d == me and a != me:
                found.setdefault(a, ("swings at us", age))
            elif a == me and d != me and (m := world["mobiles"].get(key_of(d))) is not None \
                    and m.get("x") is not None and cheb(pos, (m["x"], m["y"])) <= CHASE_R:
                # not one we walked away from: live 2026-11-24 14:22:45.26 (hunt-20261124-135129-ffbb) Logan's swings
                # at a toxic zoa beside him at 14:22:37 kept it "on us" 15 tiles off, the target and 'All Kill' at it,
                # while a frenzyfin hit him from 2
                found.setdefault(d, ("our own swing is at it", age))
        for s, t in self.shot_from.items() if SHOT_AT_US else ():
            # live 2026-12-24 22:09:14-26 (hunt-20261224-215418-906b): a boreal outrider's harpoons from 8 tiles, 100 -> 11,
            # it on "neither the pets nor us" till dropped (user: "Logan stood there getting attacked ... and did not 'All
            # Guard Me'")
            mob, age = world["mobiles"].get(key_of(s)), time.monotonic() - t
            kind = aggro.type_key(labels.get(key_of(s)) or (mob or {}).get("name"))
            if mob is not None and mob.get("x") is not None and not mob.get("pet") \
                    and not aggro.ranged(kind) and not aggro.caster(kind) \
                    and age <= (SWING_RECENT_S if (mob.get("flags") or 0) & threats.FLAG_WARMODE else SHOT_CYCLE_S) \
                    and mob.get("notoriety") in combat.ATTACKABLE_NOTORIETY \
                    and cheb(pos, (mob["x"], mob["y"])) <= RANGED_REACH \
                    and threats.identify(mob, labels.get(key_of(s)))[0] == "monster":
                found.setdefault(s, ("shoots at us", age))
        hurt = self.hurt_t.get(me)
        if hurt is not None and time.monotonic() - hurt <= SWING_RECENT_S:
            for key, mob in world["mobiles"].items():
                s = serial_of(key)
                if s == me or mob.get("x") is None or not (mob.get("flags") or 0) & threats.FLAG_WARMODE \
                        or mob.get("pet") or mob.get("notoriety") not in combat.ATTACKABLE_NOTORIETY:
                    continue
                # a pet (ours or anyone's) in war mode beside us is fighting for someone, not at us. Within its melee
                # reach, not only beside us: live 2026-11-24 14:22:43.65-49.51 a frenzyfin's swings from 2 tiles
                # (-16 -24 -22 -13) never made it "on us", its pass-over stood and Logan died (docs/NOTES.md "Tidal
                # Tomb level 2: dead to a frenzyfin from 2 tiles")
                d = cheb(pos, (mob["x"], mob["y"]))
                if d <= max(1, aggro.melee_reach(aggro.type_key(labels.get(key) or mob.get("name")))) \
                        and threats.identify(mob, labels.get(key))[0] == "monster":
                    found.setdefault(s, ("war mode, adjacent while we take damage" if d <= 1 else
                                         "war mode, in its melee reach while we take damage", time.monotonic() - hurt))
            if not found:
                # nothing swinging at us or beside us: a caster in war mode in its spell reach is (live
                # 20261015_171928 19:49:58-50:22 a banshee 5 tiles off, -21..-28 every 3.3 s, never a swing), and a
                # ranged monster in its reach (live 20261017 15:43:14: a corpse purger's barrage from 10 tiles, -23
                # -28 and a disease, and the patrol walked on for 5 s, its 82 steps, until the first disease tick)
                for key, mob in world["mobiles"].items():
                    s = serial_of(key)
                    if s == me or mob.get("x") is None or not (mob.get("flags") or 0) & threats.FLAG_WARMODE \
                            or mob.get("pet") or mob.get("notoriety") not in combat.ATTACKABLE_NOTORIETY:
                        continue
                    kind = aggro.type_key(labels.get(key) or mob.get("name"))
                    reach = RANGED_REACH if aggro.ranged(kind) else CASTER_REACH if aggro.caster(kind) else -1
                    if cheb(pos, (mob["x"], mob["y"])) <= reach and threats.identify(mob, labels.get(key))[0] == "monster":
                        found.setdefault(s, (f"a {'ranged monster' if reach == RANGED_REACH else 'caster'} in war mode "
                                             f"in reach while we take damage", time.monotonic() - hurt))
        out = []
        for s, (how, age) in found.items():
            key = key_of(s)
            mob = world["mobiles"].get(key)
            if mob is None or mob.get("x") is None or s in self.dead:
                continue
            out.append({"serial": key, "name": labels.get(key) or mob.get("name"), "how": how,
                        "dist": cheb(pos, (mob["x"], mob["y"])), "hits": [mob.get("hits"), mob.get("hits_max")],
                        "last_swing_age_s": round(age, 1),
                        "reach": max(1, aggro.melee_reach(aggro.type_key(labels.get(key) or mob.get("name"))))})
        return sorted(out, key=lambda a: a["dist"])

    def chaser(self, st) -> dict | None:
        """A war-mode monster within CHASE_R while a hit on us is within tamer.HIT_ON_US_S: on us though attackers()
        reads no swing and it isn't beside us (we stepped off it). Live 2026-11-17 14:52:44-49
        (hunt-20261117-133539-5af1): a vampire bat biting Logan, no 0x2F; a duck took him 2 tiles off it, attackers()
        came back empty, and the loot walk went 6 steps with it biting behind (62 -> 26 hits), dead at the corpse."""
        world, me, pos = st["world"], self.me(st), self.pos(st)
        hurt = self.hurt_t.get(me)
        if hurt is None or time.monotonic() - hurt > tamer.HIT_ON_US_S or pos is None:
            return None
        labels = world.get("labels") or {}
        near = [(cheb(pos, (m["x"], m["y"])), k, m) for k, m in world["mobiles"].items()
                if serial_of(k) != me and serial_of(k) not in self.dead and m.get("x") is not None
                and (m.get("flags") or 0) & threats.FLAG_WARMODE and not m.get("pet")
                and m.get("notoriety") in combat.ATTACKABLE_NOTORIETY and cheb(pos, (m["x"], m["y"])) <= CHASE_R
                and threats.identify(m, labels.get(k))[0] == "monster"]
        if not near:
            return None
        d, k, m = min(near, key=lambda n: n[0])
        return {"serial": k, "name": labels.get(k) or m.get("name"), "dist": d}

    def chase_hold(self, st) -> bool:
        """No loot while a chaser is on us (chaser): True, the line written once a monster."""
        ch = self.chaser(st)
        if ch is None:
            self.chase_said = None
            return False
        if self.chase_said != ch["serial"]:
            log(f"not looting yet: {ch['name'] or 'a monster'} {ch['serial']} in war mode {ch['dist']} off, "
                f"a hit on us {time.monotonic() - self.hurt_t[self.me(st)]:.1f} s ago")
            self.chase_said = ch["serial"]
        return True

    def pick_target(self, st, pull: bool = True):
        """The serial to fight now, or None: a monster beside us (LOOSE_R, or within its melee reach) attacking us that
        the pets aren't fighting while the current one isn't on us; else keep the current one while it's valid and
        nothing else is attacking us; else an attacker with the lowest hits; else (pull) the nearest within --pull-range
        of the anchor (the fight spot; crawling, us). A target dropped as pinned is passed over until its skip ends,
        unless it attacks us; crawling, so is a creature type the crawl avoids (too strong or too slow for us)."""
        world, me, pos = st["world"], self.me(st), self.pos(st)
        if pull and self.args.winterlands and self.team is not None and any(p["dead"] for p in self.team.pets(st)):
            # a pet's ghost in view: nothing new pulled till the vet supplies raise it (no leave there for a pet's
            # death: simulator 2026-12-19 seed 24, FlUOrencePugh's ghost left behind on the next 'All Kill' and Logan
            # fought on with one pet, then none, dead 8 times)
            pull = False
        atts = self.attackers(st)
        on_us = {serial_of(a["serial"]) for a in atts}
        beside = {serial_of(a["serial"]) for a in atts if a["dist"] <= max(LOOSE_R, a["reach"])}
        attacking = set(on_us)
        if self.team is not None:
            attacking |= self.team.pet_attackers(st)
        mono = time.monotonic()
        cands = []
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s == me or mob.get("x") is None or not self.wanted(world, key, mob):
                continue
            kind = aggro.type_key((world.get("labels") or {}).get(key) or mob.get("name"))
            if kind in aggro.FLEE:
                continue                        # never fought, even on us: Team.flee takes us out of its sight
            if s not in attacking and self.team is not None and self.team.flee_near(st, mob):
                continue                        # its fight would bring the pets into a pontiff's sight (it woke so)
            if self.skip.get(s, 0) > mono:
                if s not in attacking and not (self.team is not None and (mob.get("flags") or 0) & threats.FLAG_WARMODE
                                               and self.team.elsewhere(st, mob, s) is None
                                               and self.pet_on(st, s, mob) is not None):
                    continue
                # on us or the pets now: the pass-over is void. Kept, Team.kill_order_over read every 'All Kill' at it
                # as dropped a second later and sent 'All Guard Me' (simulator, Ossuary level 3, seed 13: a jackal
                # spirit passed over "it can't see us", on Logan 6 s later, the pets called off it for 60 s, dead).
                # The pets on it from range count (pet_on): live 2026-12-13 00:08:48-54 a master reanimator passed over
                # at 00:08:42 woke on them and they cast at it from 4 off, never our target, and the crawl called them
                # off it (sim/fight0337.py 0848)
                del self.skip[s]
                if s not in attacking:
                    log(f"the pets are on the passed-over {kind or 'monster'} 0x{s:08X}: its pass-over ends; ours to fight")
            # only what we could attack: our own pets, players and allies' pets aren't targets anyway (live 2026-11-11
            # 10:57:55 "leaving Clicquot 0x000DF914 to a decaying dragon (an ally is fighting it)": a guildmate's
            # dragon fighting beside our pets)
            if combat.attackable(world, key)[0] and (who := self.ally_fight(st, mob, s)) is not None:
                self.ally_seen(s, mob, who)     # its corpse is theirs whoever ends up killing it (loot)
            if self.leave_to_them(s):
                # an ally's or a hands-off player's fight, seen now or before: never our target, not even on us or the
                # pets (user 2026-12-21: "for allies and named players let's call off even if they come attack our
                # mob"); call_off takes the pets off it. Unless its hits round itself take us (THEIRS_STRIKE_S)
                continue
            if self.crawl is not None and s not in attacking and s != self.engaged \
                    and self.crawl.avoid(st, key, mob):
                continue
            if s not in attacking and aggro.type_key((world.get("labels") or {}).get(key) or mob.get("name")) \
                    in (self.args.never_aggro or aggro.NEVER_AGGRO):
                continue
            if self.args.winterlands and kind in winterlands.NO_SCORE:
                # pays no score (a brood that dies with its maker): never ours, not even on us; its maker is (Team.all_kill
                # sends the pets at the maker; user 2026-12-20: "don't target the tentacles, only the wintergrip")
                # (simulator 2026-12-19 seed 21: 14 s on a transfixed copy after its mirror ice died)
                continue
            if self.live_target(st, s)[0] is None:
                continue
            if s not in on_us and not self.on_our_floor(st, s, mob):
                # a monster on a ledge or floor the pets can't reach isn't a target, even one hitting a pet from there
                # (live 2026-10-19 19:34:43-35:50: an insane reanimator at z 30 over GraveRobber at z 5 on the walk in,
                # picked, dropped as pinned and picked again every 15 s while the walk stood its whole 90 s)
                continue
            cands.append((s, mob))
        if self.team is not None and self.engaged not in on_us and (
                loose := [(s, m) for s, m in cands if s in beside and not self.team.engaged(st, s)]):
            # the pets on one monster while another chews on us: it becomes the target, so Team.fight's "All Kill" at a
            # mob on us they leave alone sends them at it (simulator level 2, 144 runs: 7 of 24 deaths a fin alone on
            # Logan, the pets at full hits 5-10 off on a zoa, the target kept because it fought the pets)
            s, m = min(loose, key=lambda sm: cheb(pos, (sm[1]["x"], sm[1]["y"])))
            if self.engaged is not None and s != self.engaged:
                log(f"{m.get('name') or 'a monster'} 0x{s:08X} on us and the pets on 0x{self.engaged:08X}: "
                    "it is the target now")
            return s
        if pull and self.engaged is not None and any(s == self.engaged for s, _ in cands) \
                and (self.engaged in attacking or not attacking):
            return self.engaged
        att = [(s, m) for s, m in cands if s in attacking]
        if att:
            if any(s == self.engaged for s, _ in att):
                return self.engaged
            return min(att, key=lambda sm: (self.frac(sm[1]), cheb(pos, (sm[1]["x"], sm[1]["y"]))))[0]
        if not pull:
            return None
        anchor = self.anchor(st)
        near = [(s, m) for s, m in cands if (d := cheb(anchor, (m["x"], m["y"]))) <= self.args.pull_range
                or (self.args.winterlands and self.team is not None and d <= self.team.kill_r(m)
                    and self.team.shy_far(st, s, m))]
        if self.args.winterlands and near and self.team is not None:
            # --winterlands pulls at once ('All Kill', no walk up first): only one we see, or the server answers "Target
            # cannot be seen." (live 2026-12-19 23:23:18-23:24:14, hunt-20261219-231747-fc08: six 'All Kill's at
            # workshop monsters behind its walls, our sight model blocked on every one; user: "it keeps all killing
            # things it can't see"). The patrol walks on until one is in sight
            near = [(s, m) for s, m in near if s == self.engaged or self.team.seen(st, s)]
        if self.args.winterlands and near:
            # another player's leftovers pay our share squared (wl_leftover); on us or the pets they were taken above
            near = [(s, m) for s, m in near if not self.wl_leftover(s, m)]
            if WL_PREFER_UNTOUCHED and near:
                near = [(s, m) for s, m in near if not self.wl_leftover(s, m, 1.0)] or near
        if self.args.winterlands and WL_SKIP_LOW_PAY and near:
            # the poorest pay a second (winterlands.LOW_PAY) only when nothing else is in reach; on us or the pets they
            # were taken above (att)
            labels = world.get("labels") or {}
            better = [(s, m) for s, m in near if s == self.engaged or aggro.type_key(
                labels.get(f"0x{s:08X}") or m.get("name")) not in winterlands.LOW_PAY]
            near = better or near
        if self.walk_rush and near:
            near = [(s, m) for s, m in near if self.in_way(st, s, m)]     # the leave walk, no room for its gold
        return min(near, key=lambda sm: cheb(pos, (sm[1]["x"], sm[1]["y"])))[0] if near else None

    def wl_leftover(self, serial: int, mob: dict, under: float = WL_SHARED_MIN_FRAC) -> bool:
        """--winterlands: `mob` is under `under` of its hits with no number of ours on it (hurt_t: the overhead numbers
        are only ours and the pets') and isn't our target: somebody else's fight, paying our damage share squared
        (WL_SHARED_MIN_FRAC). Not pulled, nor patrolled toward (Crawl.seek); one on us or the pets is still fought."""
        return bool(self.args.winterlands) and serial != self.engaged and serial not in self.hurt_t \
            and self.frac(mob) < under

    def left_alone(self, st, serial: int, mob: dict) -> bool:
        """`mob` is no target of ours by choice (pick_target): somebody else's leftovers (wl_leftover), an ally's or a
        hands-off player's (leave_to_them), or in a fight with another player (Team.elsewhere)."""
        return serial != self.engaged and (
            self.wl_leftover(serial, mob) or self.leave_to_them(serial)
            or (self.team is not None and self.team.elsewhere(st, mob, serial) is not None))

    def in_way(self, st, serial: int, mob: dict) -> bool:
        """The leave walk's rush (leave_rush): `mob` (idle, not on us or the pets) is within LEAVE_RUSH_R of a tile of
        the route on to the gate from the tile of it nearest us (walk_way), so the walk meets it anyway; True with no
        route known. One that isn't is walked past (logged once a walk)."""
        way = self.walk_way
        if not way:
            return True
        here, p = tuple(self.pos(st)[:2]), (mob["x"], mob["y"])
        i = min(range(len(way)), key=lambda k: cheb(way[k], here))
        if any(cheb(t, p) <= LEAVE_RUSH_R for t in way[i:]):
            return True
        if serial not in self.walk_past:
            self.walk_past.add(serial)
            log(f"walking past {mob.get('name') or 'a monster'} 0x{serial:08X} at {cheb(here, p)} tiles, off the way "
                f"to the gate: no room for its gold")
            self.count("leave_rush_past")
        return False

    def fighters(self, st, mob: dict, serial: int | None = None, traded: bool = True):
        """The mobiles not ours (no monster ruled out: the caller says whom it wants) `mob` is in a fight with, as
        [(key, mobile)]: in war mode, each within tamer.ELSEWHERE_R of it, the nearest first; then (`serial` given and
        `traded`), whatever its war flag, those it traded blows with within RANGED_S at any distance: a shot (the
        world's `shots`) or a swing (`swings`) either way, or a damage spell fixed on it (`struck`: lightning,
        flamestrike, explosion) CAST_STRIKE_S or less after one within CAST_R of it began a cast (`casts`); the ones it
        shot last first (not while our pets fight it, Team.pets_fight: a zoa's volley at them hits a passer-by). The one reading for allies (ally_fight) and strangers (Team.elsewhere_at): an
        archer 9-12 off a giant astral zoa was nobody's fight, and Logan died to it (live 2026-12-24 19:35:55,
        hunt-20261224-192936-0025; user 2026-12-21: "tell if a listed player or their pets are damaging a mob from
        range > 2")."""
        if mob.get("x") is None:
            return []
        world = st["world"]
        mobiles, here = world["mobiles"], (mob["x"], mob["y"])
        ours = {self.me(st)} | (set(self.team.roster) if self.team is not None else set())
        out = []
        if (mob.get("flags") or 0) & threats.FLAG_WARMODE:
            near = sorted((d, k) for k, o in mobiles.items() if o.get("x") is not None
                          and (d := cheb((o["x"], o["y"]), here)) <= tamer.ELSEWHERE_R)
            out = [k for _, k in near]
        if traded and serial is not None:
            now, key = time.time(), key_of(serial)
            shots, swings = world.get("shots") or {}, world.get("swings") or {}
            if self.team is None or not self.team.pets_fight(st, serial):
                its = sorted(((by[key], t) for t, by in shots.items() if key in by), reverse=True)
                out += [t for at, t in its if now - at <= RANGED_S]
            if (sw := swings.get(key)) is not None and now - (sw.get("t") or 0) <= RANGED_S:
                out.append(sw.get("defender"))
            out += [src for src, t in (shots.get(key) or {}).items() if now - t <= RANGED_S]
            out += [a for a, sw in swings.items() if sw.get("defender") == key and now - (sw.get("t") or 0) <= RANGED_S]
            struck = (world.get("struck") or {}).get(key)
            if struck is not None and now - struck <= RANGED_S:
                out += [src for src, t in (world.get("casts") or {}).items() if 0 <= struck - t <= CAST_STRIKE_S
                        and (o := mobiles.get(src)) is not None and o.get("x") is not None
                        and cheb((o["x"], o["y"]), here) <= CAST_R]
        return [(k, o) for k in dict.fromkeys(out) if (o := mobiles.get(k)) is not None and o.get("x") is not None
                and serial_of(k) not in ours and not o.get("dead")]

    def ally_fight(self, st, mob: dict, serial: int | None = None) -> str | None:
        """The name of an ally fighting `mob` (threats.ally: green to us, or our guild's tag; or an ally's pet; or a
        hands-off player, `self.hands_off`, or his pet, `hands_off_pets`), by `fighters`. None when no ally is on it, or
        we were on it first under --winterlands (we_started). Our own pets never count."""
        world = st["world"]
        labels, me = world.get("labels") or {}, world["self"]
        owners = self.hands_off_pets(st) if self.hands_off else {}

        def whose(key, o) -> str | None:
            s = serial_of(key)
            name = labels.get(key) or o.get("name")
            player = threats.identify(o, labels.get(key))[1]
            if self.hands_off and hands_off.key(name) in self.hands_off:
                return name if player else None
            if s in owners:
                return f"{owners[s]}'s {name or 'pet'}"
            return (name or key) if threats.ally(o, me) and (player or o.get("pet")) else None
        who = next((who for key, o in self.fighters(st, mob, serial) if (who := whose(key, o)) is not None), None)
        return None if who is not None and self.we_started(serial, mob, who) else who

    def we_started(self, serial: int | None, mob: dict, who: str) -> bool:
        """--winterlands: `serial` was ours before the ally `who` was seen on it: our 'All Kill' went at it or the pets
        fought it. We finish it, its corpse is ours; one an ally had first stays his (user 2026-12-25: "finish monsters he
        started"; the points there go by damage). Not for a hands-off player (hands_off), nor in a dungeon."""
        if not WL_FINISH_OURS or not self.args.winterlands or serial is None or self.team is None \
                or hands_off.key(who.split("'s ", 1)[0]) in self.hands_off or serial in self.ally_fought:
            return False
        if serial not in self.ours_first:
            if serial not in self.team.kill_t and serial not in self.team.fought:
                return False
            self.ours_first.add(serial)
            self.count("finished_ours")
            log(f"{who} joins our fight with {mob.get('name') or 'it'} 0x{serial:08X}: ours first, we finish it")
        return True

    def hands_off_pets(self, st) -> dict:
        """{pet serial: owner name}: the tame, bonded or summoned creatures (not ours) that keep to one hands-off player.
        The world names no owner (labels say only "(bonded)", "(tame)", "(summoned)"; no tooltips on this server), so
        it's read from who it stays beside: once a second each such creature's nearest hands-off player within
        PET_OWNER_R (or none) is noted; the owner is the one beside it in PET_OWNER_SHARE of its notes over the last
        PET_OWNER_KEEP_S, with PET_OWNER_MIN notes at least PET_OWNER_SPAN_S apart end to end."""
        now = time.monotonic()
        if now - self.pet_owner_t < 1.0:
            return self.pet_owners
        self.pet_owner_t = now
        world = st["world"]
        labels, mobiles = world.get("labels") or {}, world["mobiles"]
        ours = {self.me(st)} | (set(self.team.roster) if self.team is not None else set())
        listed = [(serial_of(k), labels.get(k) or o.get("name"), (o["x"], o["y"])) for k, o in mobiles.items()
                  if o.get("x") is not None and hands_off.key(labels.get(k) or o.get("name")) in self.hands_off
                  and threats.identify(o, labels.get(k))[1]]
        for k, o in mobiles.items():
            s = serial_of(k)
            if not o.get("pet") or s in ours or o.get("x") is None:
                continue
            near = [(cheb(p, (o["x"], o["y"])), ps, n) for ps, n, p in listed]
            near = [x for x in near if x[0] <= PET_OWNER_R]
            notes = self.pet_notes.setdefault(s, collections.deque())
            notes.append((now, min(near)[1:] if near else None))
            while notes and now - notes[0][0] > PET_OWNER_KEEP_S:
                notes.popleft()
        for s in [s for s, n in self.pet_notes.items() if not n or now - n[-1][0] > PET_OWNER_KEEP_S]:
            del self.pet_notes[s]
        out = {}
        for s, notes in self.pet_notes.items():
            if len(notes) < PET_OWNER_MIN or notes[-1][0] - notes[0][0] < PET_OWNER_SPAN_S:
                continue
            who = collections.Counter(n for _, n in notes if n is not None).most_common(1)
            if who and who[0][1] >= PET_OWNER_SHARE * len(notes):
                out[s] = who[0][0][1]
        self.pet_owners = out
        return out

    def ally_seen(self, serial: int, mob: dict, who: str) -> None:
        """An ally is fighting `serial` (user 2026-10-28: no kill stealing from DTF or an allied guild): remembered in
        `ally_fought`, so it is never our target while they fight it and its corpse is never looted (loot)."""
        off = hands_off.key(who.split("'s ", 1)[0]) in self.hands_off     # "Sylvester" or "Sylvester's a dragon"
        if serial not in self.ally_fought:
            log(f"leaving {mob.get('name') or 'it'} 0x{serial:08X} to {who} "
                f"({'a hands-off player is fighting it' if off else 'an ally is fighting it'})")
        self.ally_fought[serial] = who
        self.theirs.add(serial)

    def leave_to_them(self, serial: int) -> bool:
        """An ally's or a hands-off player's monster (`theirs`) that isn't hitting us with everyone near it
        (THEIRS_STRIKE_S)."""
        return serial in self.theirs and time.monotonic() - self.theirs_hit.get(serial, -1e9) >= THEIRS_STRIKE_S

    def theirs_strikes(self, st) -> None:
        """theirs_hit: each of `theirs` in war mode whose hit on everyone near it reaches us (Team.strikes_us), with a hit
        on us within tamer.HIT_ON_US_S."""
        now, world = time.monotonic(), st["world"]
        if not THEIRS_STRIKE_S or now - self.hurt_t.get(self.me(st), -1e9) > tamer.HIT_ON_US_S:
            return
        for s in self.theirs:
            if s not in self.dead and self.team.strikes_us(st, s):
                if self.leave_to_them(s):
                    log(f"the {(world['mobiles'][key_of(s)].get('name') or 'monster')} 0x{s:08X} "
                        f"({self.ally_fought.get(s, 'another player')}'s fight) hits us with everyone near it: ours too "
                        f"till {THEIRS_STRIKE_S:.0f} s after its last hit")
                    self.count("theirs_strikes")
                self.theirs_hit[s] = now

    def call_off(self, st) -> bool:
        """The pets off a monster that is an ally's or a hands-off player's fight (`theirs`), ours first or not (user
        2026-12-21: "call off even if they come attack our mob"): a live pet in war mode within CALL_OFF_R of it, at most
        once per CALL_OFF_REPEAT_S a monster. 'All Guard Me' won't take the pets off a monster they attack (user), so
        'All Kill' at another monster we may fight (pick_target), else 'All Follow Me' and a walk of up to
        CALL_OFF_MOVES steps CALL_OFF_AWAY_R from it, stopped once no pet is near it; the pets stay on follow (guarding
        pets fight back a monster on them) until it fights none of us any more (`call_off_hold`), then 'All Guard Me'.
        True when it acted."""
        if self.team is None or not self.theirs:
            return False
        self.theirs_strikes(st)
        world, now = st["world"], time.monotonic()
        pets = [p for p in self.team.pets(st) if not p["dead"]]
        if (h := self.call_off_hold) is not None:
            mob = world["mobiles"].get(f"0x{h:08X}")
            on_us = {serial_of(a["serial"]) for a in self.attackers(st)}
            if not self.leave_to_them(h):
                self.call_off_hold = None       # ours to fight now (theirs_strikes): the 'All Kill' that follows
            elif mob is None or mob.get("x") is None or h in self.dead or (
                    h not in self.team.pet_attackers(st) and h not in on_us):
                self.call_off_hold = None
                log(f"0x{h:08X} fights none of us now (their fight): 'All Guard Me'")
                self.team.guard()
        for s in list(self.theirs):
            mob = world["mobiles"].get(f"0x{s:08X}")
            if mob is None or mob.get("x") is None or s in self.dead:
                continue
            tile = (mob["x"], mob["y"])
            if not self.leave_to_them(s) \
                    or tamer.THEIRS_ON_US and any(serial_of(a["serial"]) == s for a in self.attackers(st)):
                continue                  # hitting Logan: the pets keep it till it is off him (P7)
            if not any(p["war"] and cheb((p["x"], p["y"]), tile) <= CALL_OFF_R for p in pets) \
                    or now - self.call_off_t.get(s, -1e9) < CALL_OFF_REPEAT_S:
                continue
            self.call_off_t[s] = now
            self.count("call_offs")
            who, name = self.ally_fought.get(s, "another player"), mob.get("name") or "a monster"
            if self.engaged == s:
                self.disengage("theirs")
            alt = self.pick_target(st, pull=True)
            if alt is not None:
                log(f"calling the pets off {name} 0x{s:08X} ({who}'s fight): 'All Kill' at 0x{alt:08X}")
                self.call_off_hold = None
                self.team.all_kill(alt)
                return True
            log(f"calling the pets off {name} 0x{s:08X} ({who}'s fight): 'All Follow Me' and away from it")
            self.team.follow("info", wait=False)

            def clear(s2) -> bool:
                return all(cheb((p["x"], p["y"]), tile) > CALL_OFF_R + 1 for p in self.team.pets(s2) if not p["dead"])
            try:
                self.mover.walk_to(None, 0, "away from their fight", goal_fn=nav.beyond([tile], CALL_OFF_AWAY_R),
                                   urgent=True, max_moves=CALL_OFF_MOVES, mobile_wait=0,
                                   stop=lambda s2: "the pets off it" if clear(s2) else None)
            except (WalkFailed, Abort) as e:
                log(f"away from their fight: {e}")
            self.call_off_hold = s
            return True
        return False

    def on_our_floor(self, st, serial: int, mob: dict) -> bool:
        """At our height (its map surface within FLOOR_Z_TOL of our z), or else a short walk reaches a tile beside
        `mob` at its height: at most FLOOR_DETOUR steps more than its straight-line distance. A monster on a ledge
        or floor above or below, reached only by a long way round, isn't a target in reach (user 2026-10-17: "it
        doesn't understand the z-levels put the creatures out of sight above it"; live 21:10-21:11 a vampire at
        (5200, 648, 45) one tile from Logan at (5200, 647, 25), 11 steps away by the stairs: picked, passed over as
        out of sight, picked again 60 s later, holding the waypoint meanwhile). True without map data. Cached per
        (its tile, our tile).
        """
        pos = self.pos(st)
        key = ((mob["x"], mob["y"], mob.get("z")), tuple(pos[:3]))
        seen = self.floor_seen.get(serial)
        if seen is not None and seen[0] == key:
            return seen[1]
        walk = self.mover.walk_map(st)
        if walk is None:
            return True
        z = los.surface_z(walk, mob["x"], mob["y"], mob.get("z") or 0)
        if abs(z - pos[2]) <= FLOOR_Z_TOL:
            ok = True                   # our height: the same-floor rules as before (a detour round a wall is fine)
        else:
            goal = nav.within((mob["x"], mob["y"]), 1, lambda sz: abs(sz - z) <= FLOOR_Z_TOL)
            facet = st["world"]["self"].get("map")
            budget = max(0, cheb(pos, (mob["x"], mob["y"])) - 1) + FLOOR_DETOUR
            ok = pathfind.plan(walk, pos[:3], goal, occupied=self.mover.teleporter_walls(facet), max_steps=budget,
                               one_way=self.mover.one_way(facet)) is not None
        self.floor_seen[serial] = (key, ok)
        return ok

    def floor_z_ok(self, st, mob: dict):
        """A Mover z_ok standing on `mob`'s floor (within FLOOR_Z_TOL of its map surface), or None without map data."""
        walk = self.mover.walk_map(st)
        if walk is None:
            return None
        z = los.surface_z(walk, mob["x"], mob["y"], mob.get("z") or 0)
        return lambda sz: abs(sz - z) <= FLOOR_Z_TOL

    def worn(self, st, serial) -> bool:
        it = st["world"]["items"].get(key_of(serial)) or {}
        return it.get("container") is not None and serial_of(it["container"]) == self.me(st) and bool(it.get("layer"))

    def worn_weapon(self, st):
        """The item we hold on layer 1 (one-handed) or 2 (two-handed), or None."""
        me = self.me(st)
        return next((serial_of(k) for k, it in st["world"]["items"].items()
                     if it.get("layer") in (combat.LAYER_ONE_HANDED, combat.LAYER_TWO_HANDED)
                     and it.get("container") is not None and serial_of(it["container"]) == me), None)

    def casting_disarms(self, st) -> str | None:
        """Why a cast would put the start weapon in the pack, or None: a cast did so
        this run, or it's an arcane staff and Arcane, Magery or Wrestling is below 80
        (unknown skills count as below)."""
        if self.weapon is None:
            return None
        if self.cast_disarms:
            return "a cast put the weapon in the pack"
        w = st["world"]["items"].get(key_of(self.weapon)) or {}
        if w.get("graphic") not in ARCANE_STAFF_GRAPHICS:
            return None
        skills = st["world"]["self"].get("skills") or {}
        low = [f"{name} {(skills.get(str(sid)) or {}).get('value', 0) / 10:g}"
               for sid, name in ARCANE_CAST_SKILLS.items()
               if ((skills.get(str(sid)) or {}).get("value") or 0) / 10 < ARCANE_CAST_MIN]
        return f"arcane staff with {', '.join(low)} (below {ARCANE_CAST_MIN:g})" if low else None

    def rearm(self, st) -> bool:
        """Put the start weapon back on when it's in the pack: the same stock drag as
        `ctl act equip` (combat.equip_packets: 0x07 lift, human drag pause, 0x13)."""
        if self.weapon is None or self.worn(st, self.weapon):
            return False
        try:
            lift, equip = combat.equip_packets(st["world"], self.me(st), self.weapon)
        except ValueError as e:
            if str(e) != self.rearm_failed:
                self.rearm_failed = str(e)
                log(f"can't re-equip the weapon: {e}")
            return False
        name = (st["world"]["items"].get(key_of(self.weapon)) or {}).get("name") or "the weapon"
        self.doing("equip", f"Equipping {name}")
        self.open_for((self.weapon, False))
        self.human.wait("use")
        self.link.act(lift)
        self.human.wait("drag")
        self.link.act(equip)
        ok = self.wait_for(lambda s: self.worn(s, self.weapon), 3.0) is not None
        log(f"re-equipped {name} 0x{self.weapon:08X}" if ok else f"{name} 0x{self.weapon:08X}: equip not confirmed")
        return True

    def backpack(self, st) -> int:
        pack = combat.backpack(st["world"]["items"], self.me(st))
        if pack is None:
            raise Abort("backpack not known to the world model")
        return pack

    def loot_bag_setting(self) -> tuple[int | str | None, str]:
        """--loot-bag: a serial; `pack` (None: the backpack's root, as before 2026-12-16); `auto` (the default): the
        store's setting (`ctl lootbag set`), else pouch.AUTO, any live trapped pouch (pouch.loot_bag_setting).
        -> (setting, why)."""
        val = (self.args.loot_bag or "auto").strip().lower()
        if val == "pack":
            return None, "--loot-bag pack"
        if val != "auto":
            return int(val, 0), "--loot-bag"
        return pouch.loot_bag_setting(self.memory, self.memory.char_serial)

    def loot_bag(self, st) -> int | None:
        """The loot bag now (pouch.loot_into), None when the loot lands in the backpack's root. With pouch.AUTO the
        pouch in use while it stays live in the pack, else the next live one (user 2026-12-16: "pick any trapped pouch,
        it won't be the same one after we pop it and resupply them from the shelf"); a change logged once."""
        pack = combat.backpack(st["world"]["items"], self.me(st))
        if pack is None:
            return None
        into = pouch.loot_into(st["world"], pack, self.loot_bag_want, self.loot_bag_cur)
        if into != pack:
            self.loot_bag_cur = into
        if self.loot_bag_want is not None and into != self.loot_bag_said:
            self.loot_bag_said = into
            log(f"loot bag now: {pouch.describe(self.loot_bag_want, into, pack, self.loot_bag_why)}")
        return None if into == pack else into

    def loot_into(self, st) -> int:
        """Where a loot drop goes now: the loot bag (loot_bag), else the backpack. Noted as holding loot
        (pouch.remember_loot_bag) for the carried value and the drop-off after it is popped."""
        bag = self.loot_bag(st)
        if bag is None:
            return self.backpack(st)
        if not self.loot_bags_noted or self.loot_bags_noted[-1] != bag:
            self.loot_bags_noted = pouch.remember_loot_bag(self.memory, self.memory.char_serial, bag)
        return bag

    def loot_bags(self, st) -> list[int]:
        """Every container in the pack holding our loot (pouch.loot_bags): the noted ones and the bag in use."""
        pack = combat.backpack(st["world"]["items"], self.me(st))
        if pack is None:
            return []
        return pouch.loot_bags(st["world"], pack, self.loot_bags_noted, self.loot_bag(st))

    def pack_gold(self, st) -> int:
        """Gold in the backpack at any bag depth (piles merge, so serials change)."""
        return self.pack_amount(st, combat.GOLD_GRAPHIC)

    def pack_amount(self, st, graphic) -> int:
        """How many of `graphic` the backpack holds at any bag depth."""
        return sum(it.get("amount") or 1 for _, it in self.pack_items(st, graphic))

    def pack_items(self, st, graphic) -> list:
        """[(serial, item)] of `graphic` in the backpack at any bag depth."""
        items, pack = st["world"]["items"], self.backpack(st)
        out = []
        for k, it in items.items():
            if it.get("graphic") != graphic:
                continue
            c, depth = it.get("container"), 0
            while c is not None and serial_of(c) != pack and depth < 8:
                c, depth = (items.get(key_of(serial_of(c))) or {}).get("container"), depth + 1
            if c is not None and serial_of(c) == pack:
                out.append((serial_of(k), it))
        return out

    # ------------------------------------------------------------ events
    def scan_events(self, st):
        """Deaths, and our target leaving the world model. On Outlands an in-view kill is
        S2C 0xAF + 0x1D + 0xFF sub 0xDEAD at once (capture 20261001_214649): `prune` (why dead,
        from the 0xAF) of our target is the kill, and `mobile_death` names its corpse; a 0x1D
        (`delete`) of it with neither in the same batch is a live mobile leaving the view: a shade
        wolf's stealth mid-fight comes back 3.5-6 s later (docs/NOTES.md, 20261012_210013), so it is
        not a kill (counted as one, the simulator's runner logged 15 % more kills than it made); a
        death of it that follows counts then. A serial in a mobile_death is never targeted again."""
        start = self.ev_upto
        if start == 0:
            # the first scan gets the proxy's whole event ring (since=0): older play's lines are not this run's (live
            # 20:59:08 hunt-20261216-205906-e960: the Ossuary amulet's line of 20:49:38 ended a Cavernam run at once)
            et = self.link.event_t
            while start < len(et) and et[start] < self.run_t0:
                start += 1
        new = self.link.events[start:]
        died = {serial_of(e["serial"]) for e in new if e.get("ev") == "mobile_death"
                or (e.get("ev") == "prune" and e.get("why") == "dead")}
        for ev in new:
            kind = ev.get("ev")
            if kind == "mobile_death":
                s = serial_of(ev["serial"])
                self.dead.add(s)
                if ev.get("corpse") is not None:
                    self.corpse_of[s] = serial_of(ev["corpse"])
                lost = self.lost_alive.pop(s, None)
                if s == self.engaged:
                    self.on_kill(st, s)
                elif self.team is not None and (mob := self.team.fought_mob(s)) is not None:
                    self.on_kill(st, s, mob)
                elif lost is not None and time.monotonic() - lost[1] <= LOST_ALIVE_S:
                    self.on_kill(st, s, lost[0])
            elif kind in ("delete", "prune") and self.engaged is not None \
                    and serial_of(ev["serial"]) == self.engaged:
                why = ev.get("why", "delete")
                if why == "dead" or self.engaged in died or self.engaged in self.dead:
                    self.on_kill(st, self.engaged)
                else:
                    log(f"target 0x{self.engaged:08X} left the client's world ({why}); not a kill")
                    if why == "delete":
                        self.lost_alive[self.engaged] = (self.engaged_mob or {}, time.monotonic())
                        if self.team is not None and not self.team.stepped_off(st, self.engaged):
                            self.team.guard_needed = True   # its aggro cleared: the pets back on guard
                    self.disengage("lost")
            elif kind == "speech_heard" and (ev.get("text") or "").startswith(aspects.REVERT_TEXT):
                self.essence_reverted = True
                log(f"the server: {ev.get('text')!r}")
            elif kind == "speech_heard" and (ev.get("text") or "").startswith(AMULET_TEXT) \
                    and serial_of(ev.get("serial") or 0) in (self.me(st), 0xFFFFFFFF):
                self.on_amulet(st, ev["text"])   # over our head or the system's; a player saying it is not ours
            elif combat.damage_amount(ev) is not None and ev.get("serial") is not None:
                self.hurt_t[serial_of(ev["serial"])] = time.monotonic()
        if self.oxy is not None and (pos := self.pos(st)) is not None:
            self.oxy.update(tuple(pos[:2]), new, time.monotonic(), st["world"]["self"].get("map") or 0)
        self.ev_upto = len(self.link.events)

    def on_amulet(self, st, text):
        """The server's winter-amulet line (AMULET_TEXT): logged, a job event and an info juncture (the Seer tells the
        user); --until-amulet: finished from now on, the run winds down and ends at home."""
        if self.amulet is not None:
            return
        self.amulet = text
        log(f"the server: {text!r}" + ("; --until-amulet: winding down, out with the pets, home, then done"
                                       if self.args.until_amulet else ""))
        data = {"text": text, "visit": self.visit_n, "kills": self.totals["kills"]}
        self.memory.job_event("hunt", "amulet", data, **self._where(st))
        self.memory.juncture("hunt", "amulet", f"A winter amulet dropped: {text}", "info", data)

    def held_amulet(self, st) -> str | None:
        """The name of this run's dungeon's winter amulet when we hold it (in the pack at any bag depth, or worn), else
        None. The dungeon: the one (escape.dungeon_at) we stand in, else the first --leave-gate / --enter-via lies in;
        the amulet's: its clicked name less AMULET_NAME within the dungeon's name less "the" or around it (an amulet
        not yet clicked, tiledata "winter amulet" alone, is no one's)."""
        dungeon = self.run_dungeon(st)
        if dungeon is None:
            return None
        where = dungeon.get("name", "").lower().removeprefix("the ")
        items, me, pack = st["world"]["items"], self.me(st), self.backpack(st)
        for it in items.values():
            name = (it.get("name") or "").lower()
            core = name.removesuffix(AMULET_NAME).strip()
            if not name.endswith(AMULET_NAME) or not core or (core not in where and where not in core):
                continue
            c, depth = it.get("container"), 0
            while c is not None and serial_of(c) not in (pack, me) and depth < 8:
                c, depth = (items.get(key_of(serial_of(c))) or {}).get("container"), depth + 1
            if c is not None:
                return it.get("name")
        return None

    def on_kill(self, st, serial, mob=None):
        """A kill of ours: the engaged target, or (--pets) another mob the pets were fighting (`mob`:
        its last-seen world dict)."""
        engaged = mob is None
        mob = (self.engaged_mob or {}) if engaged else mob
        name = mob.get("name") or "a monster"
        self.lost_alive.pop(serial, None)        # its 0xDEAD after this 0xAF is the same kill
        self.count("kills")
        log(f"killed {name} 0x{serial:08X} (kill {self.totals['kills']}"
            f"{'/' + str(self.args.kills) if self.args.kills else ''})")
        self.memory.job_event("hunt", "kill", {"serial": key_of(serial), "name": name,
                                               "hits_max": mob.get("hits_max"), "visit": self.visit_n},
                              **self._where(st))
        if self.args.loot and aggro.type_key(name) in EMPTY_CORPSES:
            self.kill_value({"name": name, "x": mob.get("x"), "y": mob.get("y")}, 0)
        elif self.args.loot:
            self.corpses.append({"mob": serial, "name": name, "x": mob.get("x"), "y": mob.get("y"),
                                 "t": time.monotonic()})
        if self.crawl is not None and mob.get("x") is not None:
            self.crawl.on_kill((mob["x"], mob["y"]))
        if self.team is not None:
            self.team.on_kill(serial)
        held = [s for s, (_, why) in self.jar_later.items() if why.endswith("letting it come")]
        for s in held:
            # what the walk let come came (the pets fight what comes on) and died: try the corpse again. Not the kill of
            # the very monster the hold named (pull_check names no serial), but a retry whose stop still finds one
            # holding stops and defers again, one stop per kill at most. Live 2026-10-20 23:02:03-23:04:10
            # (hunt-20261020-225836-002b): the vampire bat held for died at 23:02:15, the corpse waited out its 120 s,
            # and the user filled the jar by hand
            log(f"an eerie corpse's walk waited for: {self.jar_later.pop(s)[1]}; a kill since: trying it again")
        if engaged:
            self.disengage("kill")

    def disengage(self, outcome: str = "ended"):
        """Stop fighting the engaged target; its engagement ends with `outcome` (kill,
        lost, dropped, switched, fled, ended)."""
        if self.fight_rec is not None:
            self.end_fight(outcome)
        self.engaged, self.engaged_mob, self.resent_adjacent = None, None, False

    def end_fight(self, outcome: str):
        """One `fight` job event per engagement (both modes): time from the first attack,
        hits we lost meanwhile, the outcome; the crawl's model learns from it now and,
        through the store, next run (crawl.load_prior joins the loot's gold)."""
        r, self.fight_rec = self.fight_rec, None
        fight_s = round(time.monotonic() - r["t0"], 1)
        st = self.link.last
        data = {"serial": key_of(r["serial"]), "name": r["name"], "body": r["body"], "fight_s": fight_s,
                "hits_lost": r["hits"], "outcome": outcome, "visit": self.visit_n,
                "mode": "crawl" if self.crawl is not None else "spot"}
        if self.crawl is not None:
            data["zone"] = self.crawl.zone_at(r["at"])
            self.crawl.model.add_fight(r["name"], fight_s if outcome == "kill" else None, r["hits"], outcome)
        self.memory.job_event("hunt", "fight", data, **(self._where(st) if st else {}))

    # ------------------------------------------------------------ actions
    def war_mode(self, st, on: bool) -> bool:
        """The stock Tab toggle: nothing is sent when war mode already is `on`."""
        if bool(st["world"]["self"].get("warmode")) == on:
            return False
        self.link.act(actions.war_mode(on))
        self.wait_for(lambda s: bool(s["world"]["self"].get("warmode")) == on, 3.0)
        return True

    def attack(self, serial) -> bool:
        st = self.state()
        mob, why = self.live_target(st, serial)
        if mob is None:
            log(f"not attacking 0x{serial:08X}: {why}")
            return False
        if self.war_mode(st, True):
            self.human.wait("hotkey")
            st = self.state()
            mob, why = self.live_target(st, serial)
            if mob is None:
                log(f"not attacking 0x{serial:08X}: {why}")
                return False
        if stationary.steps_left(st["world"]):
            # it came on during the wait (we first hurt the target): the next tick walks it off first (unstick)
            log(f"not attacking 0x{serial:08X}: the Stationary Penalty is on")
            return False
        name = mob.get("name") or key_of(serial)
        self.doing("attack", f"Attacking {name}", (mob["x"], mob["y"]), serial)
        for pkt in combat.attack_packets(st["world"], serial):
            self.link.act(pkt)
        if self.engaged != serial:
            log(f"attacking {name} 0x{serial:08X} at {cheb(self.pos(st), (mob['x'], mob['y']))} tiles "
                f"(hits {mob.get('hits')}/{mob.get('hits_max')})")
        self.engage(st, serial, mob)
        return True

    def engage(self, st, serial, mob):
        """`serial` is the engaged target from now; a new one starts its `fight` record."""
        name = mob.get("name") or key_of(serial)
        if self.engaged != serial:
            self.progress_t = time.monotonic()
        if self.fight_rec is None or self.fight_rec["serial"] != serial:
            if self.fight_rec is not None:
                self.end_fight("switched")
            self.fight_rec = {"serial": serial, "name": name, "body": mob.get("graphic"), "t0": time.monotonic(),
                              "hits": 0, "at": tuple(self.pos(st)[:2])}
        self.engaged, self.engaged_mob = serial, mob

    def await_cursor(self, mark):
        """The spell's target cursor (world.target) once a `target` event follows
        `mark`; None on a cliloc instead (fizzle, no mana, not recovered) or timeout."""
        end = time.monotonic() + CAST_CURSOR_WAIT_S
        while time.monotonic() < end:
            st = self.state()
            evs = self.link.events[mark:]
            cur = st["world"].get("target") or {}
            if any(e.get("ev") == "target" for e in evs) and cur.get("active") and cur.get("cursor_id") is not None:
                return cur
            heard = [e.get("cliloc") for e in evs if e.get("ev") == "cliloc"]
            if heard:
                log(f"cast answered with cliloc {heard}")
                return None
            time.sleep(0.1)
        return None

    def cast(self, sid, what: str):
        """0xFF sub 4; the target cursor or None. A 'more reagents needed' answer
        (cliloc 502630) stops casting `sid` until the next visit; the server checks
        reagents again at the target answer (refused_after)."""
        mark = len(self.link.events)
        armed = self.weapon is not None and self.worn(self.link.last or self.state(), self.weapon)
        self.link.act(actions.cast_spell(sid))
        self.count("casts")
        cur = self.await_cursor(mark)
        if cur is None:
            log(f"{combat.MAGERY_SPELLS[sid - 1]} at {what}: no target cursor")
            self.refused_after(sid, mark)
        if armed and not self.cast_disarms and not self.worn(self.link.last, self.weapon):
            self.cast_disarms = True
            log(f"casting put the weapon 0x{self.weapon:08X} in the pack: no attack spell from now on")
        return cur

    def refused_after(self, sid: int, mark: int) -> bool:
        """The server's 'more reagents needed' among the events since `mark`: block
        `sid` for the visit. It comes after the target answer for a spellstone the
        server won't take (live 2026-10-03: 17 Greater Heals logged as heals)."""
        if not combat.no_reagents_answer(self.link.events[mark:]):
            return False
        self.no_reagents.add(sid)
        log(f"the server wants more reagents for {combat.MAGERY_SPELLS[sid - 1]}: "
            f"not casting it again this visit")
        return True

    def spell_ok(self, st, sid: int, reserve: int = 0) -> bool:
        """`sid` can be paid for with `reserve` mana left over (combat.can_cast) and the
        server hasn't refused it for reagents this visit."""
        mana = st["world"]["self"].get("mana") or 0
        return sid not in self.no_reagents and combat.can_cast(st["world"], self.me(st), sid, mana - reserve)

    def cancel(self, cur):
        self.link.act(actions.target_cancel(cur["cursor_id"], cur.get("target_type") or 0, cur.get("cursor_type") or 0))

    def cursor_still(self, st, cur) -> bool:
        now = st["world"].get("target") or {}
        return bool(now.get("active")) and now.get("cursor_id") == cur["cursor_id"]

    def cast_at(self, serial) -> bool | None:
        """The attack spell at `serial`: state re-read right before the cast and
        right before the target answer; a target gone meanwhile gets the cursor
        cancelled, never a 0x6C at it. True when cast; None when dropped because the
        leave rule fired while aiming (the caller leaves at once); else False."""
        st = self.state()
        mob, why = self.live_target(st, serial, SPELL_RANGE)
        if mob is None:
            return False
        name = mob.get("name") or key_of(serial)
        self.doing("cast", f"Casting {combat.MAGERY_SPELLS[self.spell - 1]} at {name}", (mob["x"], mob["y"]), serial)
        cur = self.cast(self.spell, name)
        if cur is None:
            return False
        self.human.wait("hotkey_aim")
        st = self.state()
        mob, why = self.live_target(st, serial, SPELL_RANGE)
        if not self.cursor_still(st, cur):
            log("the spell's cursor went away before the target answer")
            return False
        if mob is None:
            log(f"target 0x{serial:08X} {why} before the spell landed: cancelling the cursor")
            self.cancel(cur)
            return False
        if self.leave_reason(st):
            log("the leave rule fired while aiming: cancelling the cursor")
            self.cancel(cur)
            return None
        mark = len(self.link.events)
        self.link.act(combat.target_mobile(cur, serial, mob))
        got = self.wait_for(lambda s: any(e.get("ev") == "cliloc" or (e.get("ev") == "damage"
                                                                      and serial_of(e["serial"]) == serial)
                                           for e in self.link.events[mark:]), 1.5)
        if got is not None:
            heard = [e.get("cliloc") for e in self.link.events[mark:] if e.get("ev") == "cliloc"]
            if any(c in NO_LOS_CLILOCS for c in heard):
                log(f"spell at 0x{serial:08X}: cliloc {heard}; melee only for {SPELL_BLOCK_S:.0f} s")
                self.spell_block[serial] = time.monotonic() + SPELL_BLOCK_S
            if self.refused_after(self.spell, mark):
                return False
        return True

    def heal(self, st, potions: bool = True) -> bool:
        """One heal on self by healing.choose: a heal potion whenever one can be drunk
        (`potions`), else Heal or Greater Heal by the missing hits, if it can be cast
        (mana, reagents or a spellstone, not refused this visit). When nothing is
        possible, one low_supplies juncture per visit."""
        if self.sip is not None:
            if self.sip_settle():
                return True                   # the one on its way healed (drink_on_the_move)
            st = self.link.state()
        world, me = st["world"], st["world"]["self"]
        ready = potions and self.potions.ready(time.monotonic())
        choice = healing.choose(world, self.me(st), ready, self.args.gheal_min_missing, self.no_reagents)
        if choice.kind == "potion":
            if self.drink(st, serial_of(choice.potion)):
                return True
            st = self.state()
            world, me = st["world"], st["world"]["self"]
            choice = healing.choose(world, self.me(st), False, self.args.gheal_min_missing, self.no_reagents)
        if self.team is not None and healing.magery(me) <= 0:
            return False                          # no Magery: the vet supplies heal us too (Team.vet)
        if choice.kind == "spell" and self.at_hunt(st) and healing.heal_potions(world, self.me(st)) \
                and (why := self.casting_disarms(st)):
            if not self.potion_wait_logged:
                self.potion_wait_logged = True
                log(f"waiting for the potion cooldown rather than casting ({why})")
            return False
        if choice.kind == "spell":
            return self.heal_spell(st, choice.spell)
        if choice.missing > 0 and not self.low_posted:
            self.low_posted = True
            potions = sum(it.get("amount") or 1 for _, it in healing.heal_potions(world, self.me(st)))
            data = {"item": "heal", "have": {"mana": me.get("mana"), "potions": potions},
                    "need": {"mana": combat.spell_mana(healing.HEAL),
                             "reagents": combat.missing_reagents(world, self.me(st), healing.HEAL)},
                    "hits": [me.get("hits"), me.get("hits_max")], "why": choice.why}
            self.memory.juncture("hunt", "low_supplies",
                                 f"No heal possible at {me.get('hits')}/{me.get('hits_max')} hits: {choice.why}",
                                 "attention", data)
            log(f"low supplies: {choice.why}")
        return False

    def drink(self, st, serial: int) -> bool:
        """Drink the heal potion `serial` as the user's Razor "Drink Heal Potion" hotkey does: one double-click
        on it wherever it sits in the pack, no bag opened (ANTICHEAT.md "Exception: potions ... like Razor";
        user 2026-10-15: "I don't click potions in a satchel I use a Razor hotkey"; live 20261015_171928 the
        satchel's opening cost 3 s at 41-54 hits). True when it healed; a 'wait' refusal (healing.potion_wait:
        the wait Outlands names, or cliloc 500235) sets the potion clock to it and returns False so the caller
        casts instead. "You are already at full health." (healing.CLILOC_FULL_HEALTH: a heal landed between the
        choice and the click) drinks nothing and leaves the clock where it was (ServUO BaseHealPotion: the lock is taken
        only on a drink; live 2026-10-25 00:38:38.9 a vet finish took Logan 72 -> 100 just before the click, the clock
        counted a drink, and at 65 and 45 hits no potion was tried until he died 6 s later). "You must wait to perform
        another action." (tamer.CLILOC_ACTION_WAIT: an item use just before, the server's action delay) drinks nothing
        either: the click again USE_RETRY_S later, DRINK_TRIES in all, and the clock where it was (live 2026-10-29
        12:36:47.56 the potion 0.26 s after the vet supplies' click was refused, logged "heal potion: 56 -> 56 hits" and
        counted as drunk; no potion went out again before the death 7.6 s later, at 23 hits for one)."""
        me = st["world"]["self"]
        self.doing("heal", f"Drinking a heal potion ({me.get('hits')}/{me.get('hits_max')} hits)")
        self.human.wait("hotkey")                     # the user's Razor "Drink Heal Potion" hotkey
        for n in range(1, DRINK_TRIES + 1):
            mark = len(self.link.events)
            self.link.act(actions.dclick(serial))
            self.wait_for(lambda s: self.drink_answered(mark), DRINK_ANSWER_S)
            heard, wait = self.drink_heard(mark)
            if tamer.CLILOC_ACTION_WAIT not in heard or healing.CLILOC_HEALED in heard:
                break
            if n < DRINK_TRIES:
                log(f"heal potion: 'You must wait to perform another action.' (an item use just before); clicking it "
                    f"again in {tamer.USE_RETRY_S:g} s")
                time.sleep(tamer.USE_RETRY_S)
        return self.drink_answer(me.get("hits"), me.get("hits_max"), heard, wait, time.monotonic())

    def drink_heard(self, mark: int) -> tuple[set, float | None]:
        """A heal potion's answer in the events since its double-click (`mark`): the clilocs heard, and the wait a
        refusal names (healing.potion_wait) or None."""
        evs = self.link.events[mark:]
        return ({e.get("cliloc") for e in evs if e.get("ev") == "cliloc"},
                next((w for e in evs if (w := healing.potion_wait(e)) is not None), None))

    def drink_answered(self, mark: int) -> bool:
        """The heal potion clicked at `mark` has its answer (DRINK_ANSWERS, or a wait named: healing.potion_wait)."""
        return any((e.get("ev") == "cliloc" and e.get("cliloc") in DRINK_ANSWERS) or healing.potion_wait(e) is not None
                   for e in self.link.events[mark:])

    def drink_answer(self, hits0, top, heard: set, wait: float | None, now: float) -> bool:
        """drink()'s and sip_tick's accounting of a heal potion's answer (drink_heard), decided at `hits0`/`top` hits:
        the potion clock, the count and the log line. True when it healed."""
        hits = self.link.last["world"]["self"].get("hits")
        if healing.CLILOC_FULL_HEALTH in heard and healing.CLILOC_HEALED not in heard:
            log(f"heal potion not drunk: already at full health ({hits0} -> {hits} hits before the click)")
            return False
        if tamer.CLILOC_ACTION_WAIT in heard and healing.CLILOC_HEALED not in heard:
            log(f"heal potion not drunk: 'You must wait to perform another action.' {DRINK_TRIES} times "
                f"({hits}/{top} hits); the potion clock as it was")
            return False
        self.potions.started(now)
        if wait is not None:
            self.potions.refused(now, wait)
            log(f"heal potion refused: {wait:g} s to wait ({hits0}/{top} hits)")
            return False
        self.count("potions")
        log(f"heal potion: {hits0} -> {hits} hits")
        return healing.CLILOC_HEALED in heard or (hits or 0) > (hits0 or 0)

    def cure(self, st) -> bool:
        """Poisoned (world.self.poisoned: the server's 0x17 about us) and a cure potion (healing.CURE_POTION_GRAPHIC) in
        the pack: one double-click on it wherever it sits, as drink(); not within healing.RETRY_S["cure"] of the last
        try. User 2026-10-26: "the runner seems not to use cure potions when Logan is poisoned"; live 22:31:09-49 on
        Tidal Tomb level 1 he stayed poisoned 40 s until the user drank one (cliloc 500231 "You feel cured of
        poison!", the flag off). True when the potion went out."""
        world = st["world"]
        now = time.monotonic()
        if not world["self"].get("poisoned") or now - self.cure_t < healing.RETRY_S["cure"] or self.sip is not None:
            return False                  # a heal potion on its way first (drink_on_the_move)
        pots = healing.in_pack(world, self.me(st), healing.CURE_POTION_GRAPHIC)
        if not pots:
            return False
        self.cure_t = now
        me = world["self"]
        self.doing("heal", f"Drinking a cure potion (poisoned, {me.get('hits')}/{me.get('hits_max')} hits)")
        self.human.wait("hotkey")
        self.link.act(actions.dclick(pots[0][0]))
        got = self.link.wait(lambda s: not s["world"]["self"].get("poisoned"), 1.5)
        self.count("cures")
        log("cure potion: " + ("cured" if got is not None else "still poisoned"))
        return True

    def refresh_potion(self) -> bool:
        """A stamina potion (healing.REFRESH_POTION_GRAPHIC, Total Refresh) for a shove the server refused at
        low stamina (Mover.refresh; user 2026-10-15: "We carry stamina potions so if we get stamina limited and
        need to shove we can drink a pot"): one double-click wherever it sits, as drink(). Not within
        healing.RETRY_S["refresh"] of the last. True when stamina rose."""
        now = time.monotonic()
        st = self.link.state()
        me = st["world"]["self"]
        pots = healing.in_pack(st["world"], self.me(st), healing.REFRESH_POTION_GRAPHIC)
        if not pots or now - self.refresh_t < healing.RETRY_S["refresh"]:
            return False
        self.refresh_t = now
        stam = me.get("stam") or 0
        self.human.wait("hotkey")
        self.link.act(actions.dclick(pots[0][0]))
        got = self.link.wait(lambda s: (s["world"]["self"].get("stam") or 0) > stam, 1.5)
        if got is not None:
            self.count("potions")
        return got is not None

    def heal_spell(self, st, sid: int) -> bool:
        """Heal or Greater Heal on self: cast, then answer the cursor with self."""
        me = st["world"]["self"]
        name = combat.MAGERY_SPELLS[sid - 1]
        self.doing("heal", f"Casting {name} on myself ({me.get('hits')}/{me.get('hits_max')} hits)")
        cur = self.cast(sid, "myself")
        if cur is None:
            return False
        self.human.wait("hotkey_aim")
        st = self.state()
        if not self.cursor_still(st, cur):
            return False
        mark = len(self.link.events)
        self.link.act(combat.target_self(cur, self.me(st), self.pos(st), st["world"]["self"].get("body")))
        self.wait_for(lambda s: (s["world"]["self"].get("hits") or 0) > (me.get("hits") or 0)
                      or combat.no_reagents_answer(self.link.events[mark:]), 2.0)
        if self.refused_after(sid, mark):
            return False
        self.count("heals")
        log(f"{name.lower()}: {me.get('hits')} -> {self.link.last['world']['self'].get('hits')} hits")
        return True

    def open_for(self, *needs):
        """Open what the client must show first (containers_to_open), like a player."""
        world, todo = self.link.state()["world"], []
        for serial, itself in needs:
            todo += [s for s in containers_to_open(world, serial, itself) if s not in todo]
        if todo:
            self.link.open_containers(todo, self.human)

    def loot_next(self, st=None, held=None):
        """The first queued kill to loot now: one waiting for an area hitter (Team.loot_tile) is passed over until its
        LOOT_DEFER_S is up, so the fight goes on meanwhile; --winterlands (with `st`): only one wl_loot_ok allows; not one
        `held(c)`. None when there is none."""
        now = time.monotonic()
        return next((c for c in list(self.corpses) if c.get("defer_until", 0.0) <= now
                     and (st is None or not self.args.winterlands or self.wl_loot_ok(st, c))
                     and not (held is not None and held(c))), None)

    def stay_by(self, c: dict) -> bool:
        """A tick stood by corpse `c`, which our vet channel holds (loot_channel). True."""
        if not c.get("channel_said"):
            c["channel_said"] = True
            log(f"staying by {c['name']}'s corpse at ({c['x']}, {c['y']}): the vet channel first")
            self.count("loot_channel_holds")
        self.doing("vet", f"The vet channel, then {c['name']}'s corpse")
        time.sleep(POLL_S)
        return True

    def loot_channel(self, st) -> tuple[dict | None, dict | None]:
        """(the kill to loot now, the one that waits for our vet channel: Team.dip's, Team.vet_corpse). With
        tamer.VET_CORPSE_AT a corpse the channel holds doesn't hold the others, and it is named so combat_step waits by
        it; without, as before: the first corpse or none."""
        t = self.team
        if t is None:
            return self.loot_next(st), None
        if not tamer.VET_CORPSE_AT:
            c = None if t.dipping else self.loot_next(st)
            return (None if c is not None and t.vet_corpse(st, c) else c), None
        if not t.dipping and (c := self.loot_next(st, lambda c: t.vet_corpse(st, c))) is not None:
            return c, None
        c = self.loot_next(st)
        return None, c if c is not None and (not t.dipping or t.corpse_waits(c)) else None

    def wl_loot_hurry(self, st) -> str | None:
        """--winterlands, between a corpse's items after its gold: why to stop looting now (the pets' target below
        WL_LOOT_ITEMS_FRAC, its kill and the next pull due; or no fight and a monster to pull), else None."""
        if self.engaged is not None:
            mob = st["world"]["mobiles"].get(key_of(self.engaged))
            if mob is not None and mob.get("hits") is not None and self.frac(mob) < WL_LOOT_ITEMS_FRAC:
                return f"the pets' target at {self.frac(mob):.0%}"
            return None
        if self.pick_target(st) is not None:
            return "a monster to pull"
        return None

    def wl_prize(self, it: dict) -> bool:
        """An item worth WL_LOOT_PRIORITY_GP or more by the price table."""
        gp = hunt_return.price(it, self.prices) if self.prices else None
        return gp is not None and gp >= WL_LOOT_PRIORITY_GP

    def wl_prize_on(self, st, c) -> str | None:
        """The name of a WL_LOOT_PRIORITY_GP item seen on corpse `c` (opened before, its contents known), else None."""
        if c.get("corpse") is None:
            return None
        for it in combat.corpse_contents(st["world"], c["corpse"]).values():
            if self.wl_prize(it) and combat.worth_looting(it, self.loot_keep):
                return combat.item_name(it)
        return None

    def wl_loot_ok(self, st, c) -> bool:
        """--winterlands: loot corpse `c` now only when it costs the score nothing: in reach (combat.LOOT_RANGE, no
        walk), or within WL_LOOT_R while a pet is on our target (within tamer.ALONE_R of it) at WL_LOOT_FRAC of its
        hits or more, so the pets' fight outlasts the loot. One left WL_LOOT_DROP_R behind or older than WL_LOOT_STALE_S
        leaves the queue (the patrol went on; the hunt never walks back for gold there)."""
        if c.get("x") is None:
            return False
        pos = self.pos(st)
        d = cheb(pos, (c["x"], c["y"]))
        if (prize := self.wl_prize_on(st, c)) is not None:
            if not c.get("prize_logged"):
                c["prize_logged"] = True
                log(f"{c['name']}'s corpse at ({c['x']}, {c['y']}) holds a {prize} (worth "
                    f"{WL_LOOT_PRIORITY_GP}+): looting it first, {d} off")
            return not self.attackers(st)     # walked back for, but not with a monster on us
        if d > WL_LOOT_DROP_R or time.monotonic() - c["t"] > WL_LOOT_STALE_S:
            self.corpses.remove(c)
            self.count("wl_loot_left")
            return False
        if d <= combat.LOOT_RANGE:
            return True
        if d > WL_LOOT_R or self.team is None or self.engaged is None:
            return False
        mob = st["world"]["mobiles"].get(key_of(self.engaged))
        if mob is None or mob.get("x") is None or self.frac(mob) < WL_LOOT_FRAC:
            return False
        return any(not p["dead"] and cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= tamer.ALONE_R
                   for p in self.team.pets(st))

    def loot_back(self, st, c, spot) -> str | None:
        """LOOT_BACK_STEPS, for the corpse `c` at `spot` beyond the loot range: "go" (walk back to it), "wait" (kept
        queued: an awake hitter would reach the pets by it, Team.hitter_there), None: left. Only where the range is
        measured from us (the crawl, a fought leg), with no leave rule on, not on an oxygen leg nor in Winterlands."""
        t = self.team
        if not LOOT_BACK_STEPS or t is None or self.args.winterlands \
                or (self.crawl is None and self.fight_spot is not None) or self.walk_rush \
                or (self.crawl is not None and self.crawl.rush) or (t.leg or "").startswith("oxygen") \
                or c.get("backs", 0) >= LOOT_BACK_TRIES or self.leave_reason(st) is not None:
            return None
        path, _ = self.mover.plan(st, nav.within(spot, combat.LOOT_RANGE), mobiles=False, max_steps=LOOT_BACK_STEPS)
        if path is None or len(path) - 1 > LOOT_BACK_STEPS:
            return None
        if (kind := t.hitter_there(st, spot)) is not None:
            now = time.monotonic()
            if now - c.setdefault("deferred_t", now) >= LOOT_HELD_MAX_S:
                return None
            c["back_wait"] = True
            if c.get("deferred") != kind:
                log(f"not looting {c['name']} yet: {len(path) - 1} steps back to the corpse at {spot}, the awake {kind} "
                    f"would reach the pets by it")
            c["deferred"] = kind
            return "wait"
        c["backs"] = c.get("backs", 0) + 1
        self.count("loot_backs")
        log(f"back to the corpse of {c['name']} at {spot}: {len(path) - 1} steps")
        return "go"

    def loot_back_due(self, st) -> str | None:
        """A walk's stop for a corpse loot_back keeps queued: no awake hitter by it any more (dead, gone or out of view), so
        loot takes it up, or leaves it with the way back too long."""
        now = time.monotonic()
        c = next((c for c in self.corpses if c.get("back_wait") and c.get("defer_until", 0.0) <= now
                  and self.team.hitter_there(st, (c["x"], c["y"])) is None), None)
        return None if c is None else f"the corpse of {c['name']} at {(c['x'], c['y'])} is clear"

    def loot(self, c) -> None:
        """Loot one corpse like `ctl act loot`: refuse human corpses and blue ones (another
        player's kill: loot rights go to the most damage), walk within LOOT_RANGE (--pets, an area hitter in war mode
        in view: to a tile clear of its reach, routed round it, or the corpse kept queued while every tile within
        LOOT_RANGE of it is in reach: Team.loot_tile, loot_next), open the
        backpack and the corpse at once (a refusal stops it: open_answer; not again when the client's Auto Open Corpses
        opened it: client_opened), then, a "find" pause after, lift + drop each item
        into the loot bag (loot_into: the user's trapped loot pouch, closed, as his grid loot's "Set loot bag" does;
        else the backpack), gold first, stopping at the weight limit. An item counts as taken
        once it lies there (or merged into a pile there), never on a lift reject.
        Lifts go combat.LIFT_GAP_S apart at least (after the human drag pause); one the server refuses
        with "You must wait another moment ..." is tried again once the gap is over (combat.LIFT_TRIES
        in all). Before each item and each retry: a heal below --heal-at, and stop when a leave rule
        fires (live 2026-10-03 hits fell 64 -> 49 of 84 during one loot and the runner left without
        drinking)."""
        st = self.state()
        if c.get("corpse") is None:  # 0xDEAD names it; else the corpse that appeared on its tile
            c["corpse"] = self.corpse_of.get(c["mob"]) or next(
                (serial_of(k) for k, it in st["world"]["items"].items()
                 if it.get("graphic") == combat.CORPSE_GRAPHIC and it.get("container") is None
                 and serial_of(k) not in self.looted
                 and c["x"] is not None and cheb((it["x"], it["y"]), (c["x"], c["y"])) <= 1), None)
        me = st["world"]["self"]
        wmax = weight_max(me)
        w = me.get("weight")
        if self.overweight and w is not None and wmax and w >= wmax - LOOT_WEIGHT_MARGIN:
            # full: another corpse gives nothing. A gold pile that found no room is no reason: the lighter items
            # behind it still fit (the item loop below; live 2026-12-19 13:48-13:50 hunt-20261219-133617-976d, TT 3
            # at 413/450 after "no room for gold coin (~34 stones)": five corpses not looted on the way out, their
            # items with them)
            self.corpses.remove(c)
            if c.get("corpse") is not None:
                self.looted.add(c["corpse"])
            log(f"weight {w}/{wmax}: not looting {c['name']}")
            return
        self.overweight = False
        corpse = st["world"]["items"].get(key_of(c["corpse"])) if c["corpse"] is not None else None
        if corpse is None and c.get("back_wait"):
            log(f"the corpse of {c['name']} at {(c['x'], c['y'])} is out of view; leaving it")
            self.corpses.remove(c)
            return
        c.pop("back_wait", None)              # loot_back's again if it still waits
        if corpse is None:
            if time.monotonic() - c["t"] > CORPSE_WAIT_S:
                log(f"no corpse seen for {c['name']}; nothing to loot")
                self.corpses.remove(c)
                self.kill_value(c, 0)
            else:
                time.sleep(POLL_S)
            return
        loot_at = None
        if self.team is not None and corpse.get("container") is None and corpse.get("x") is not None \
                and cheb(self.pos(st), (corpse["x"], corpse["y"])) > combat.LOOT_RANGE \
                and (leave := self.leave_reason(st)) is not None and leave[1] not in PLANNED:
            # a leave rule first, the walk to the corpse never (live hunt-20261222-084608-5b36 09:17:42, TT 3: "pets
            # wiped twice ... leaving a losing fight" and "to the corpse: route 21 steps" in the same second, 84 -> 40
            # on the way, dead 6 s later); kept queued, as a held one is
            if c.get("deferred") != "a leave rule":
                log(f"not looting {corpse.get('name') or c['name']} yet: a leave rule ({leave[0]})")
            c["deferred"], c["defer_until"] = "a leave rule", time.monotonic() + LOOT_DEFER_S
            return
        if self.team is not None and corpse.get("container") is None and corpse.get("x") is not None:
            loot_at, why = self.team.loot_tile(st, (corpse["x"], corpse["y"]))
            if why:
                # kept queued (others race us to loot): tried again after LOOT_DEFER_S, at once safe (loot_next); left
                # after LOOT_HELD_MAX_S held
                now = time.monotonic()
                held = now - c.setdefault("deferred_t", now)
                if held >= LOOT_HELD_MAX_S:
                    self.corpses.remove(c)
                    self.looted.add(c["corpse"])
                    self.count("loot_held_left")
                    log(f"not looting {corpse.get('name') or c['name']}: held {held:.0f} s ({why}); leaving it")
                    return
                if c.get("deferred") != why:
                    log(f"not looting {corpse.get('name') or c['name']} yet: {why}"
                        + ("" if why.endswith("till the pets are clear")
                           else "; waiting for the pets to stand by" if "'s spawn spot" in why
                           else "; waiting for the area hitter to die or go"))
                c["deferred"], c["defer_until"] = why, now + LOOT_DEFER_S
                return
        deferred = c.pop("deferred", None)
        self.corpses.remove(c)
        self.looted.add(c["corpse"])
        if corpse.get("graphic") != combat.CORPSE_GRAPHIC or corpse.get("container") is not None:
            log(f"0x{c['corpse']:08X} isn't a corpse on the ground; not looting")
            return
        if combat.human_corpse(corpse) and self.corpse_of.get(c["mob"]) != c["corpse"]:
            # the server's 0xDEAD names the corpse of the monster we killed: that one is a monster's whatever its body
            # (live 2026-10-17 22:21:37 a forgotten soul, a human body, its corpse unnamed yet, left with its loot)
            log(f"0x{c['corpse']:08X} ({corpse.get('name')}) is a human corpse: not looted")
            return
        name = corpse.get("name") or c["name"]
        if corpse.get("notoriety") == BLUE:
            log(f"corpse of {name} is someone else's kill (blue): not looted")
            self.refused(c, "blue", st)
            return
        if (who := self.ally_fought.get(c["mob"])) is not None:
            # an ally's kill isn't ours to loot even when the server lets us (user 2026-10-28: "Even if we don't damage
            # a mob an ally kills, we can loot the corpse, but we shouldn't as that is rude")
            log(f"corpse of {name}: {who} (an ally) was fighting it; not looted")
            self.refused(c, "ally", st)
            return
        spot = (corpse["x"], corpse["y"])
        # A crawl fights where it meets things and the target may die well away from where we
        # stand (spells reach 10 tiles, mobs flee), so it walks up to twice the pull range for
        # its own kill (live 14:26:37: a mongbat dead 12 tiles away was left with its gold).
        reach = self.args.pull_range * (2 if self.crawl is not None else 1) + combat.LOOT_RANGE
        far = cheb(self.anchor(st), spot) > reach
        if far:
            c["deferred"] = deferred
            back = self.loot_back(st, c, spot)
            if back == "wait":
                self.looted.discard(c["corpse"])
                c["defer_until"] = time.monotonic() + LOOT_DEFER_S
                self.corpses.append(c)
                return
            if back is None:
                log(f"corpse at {spot} is too far ({cheb(self.anchor(st), spot)} tiles) to loot; leaving it")
                return
        self.doing("loot", f"Looting {name}", spot, c["corpse"])
        if loot_at is not None or cheb(self.pos(st), spot) > combat.LOOT_RANGE:
            goal, r = (loot_at[:2], 0) if loot_at is not None else (spot, 1)
            if loot_at is not None:
                log(f"to the corpse: looting from {loot_at[:2]}, {cheb(loot_at, spot)} from it, out of the area hits' reach")
            # at most twice the distance plus LOOT_DETOUR_STEPS: round an area hit's reach when that is a short detour
            # (the reach among the Mover's danger zones); unbounded it planned 117-123-step detours to corpses 7 tiles
            # off (sim seeds 18-22), and after a refused shove one walked 119 steps away from the pets through two
            # rooms and died there (sim 2026-10-21, seed 1019)
            bound = 2 * cheb(self.pos(st), goal) + LOOT_DETOUR_STEPS
            # a sprayer's wind-up with us in its cone ends the walk (Team.spray_stop): out of it first, the corpse after;
            # so does a step into an idle monster's range and sight ahead of the pets (Team.front_stop: the pets first),
            # and a hit on us (live 2026-11-17 14:52:45, hunt-20261117-133539-5af1: a vampire bat bit Logan 62 -> 26 on
            # the 6 steps to a corpse and killed him there)
            hits0 = st["world"]["self"].get("hits")
            judged = LOOT_REJUDGE and loot_at is not None and self.team is not None \
                and self.team.loot_reached(st, goal) is None

            def stop(s):
                h = s["world"]["self"].get("hits")
                if hits0 is not None and h is not None and h < hits0:
                    return f"hit on the way, {hits0} -> {h} hits"
                if judged and (now_in := self.team.loot_reached(s, goal)) is not None:
                    return f"{now_in} the tile we'd loot from"
                if far and (now_in := self.team.pull_check(s)) is not None:
                    return now_in             # the longer way back: an advance's stops
                return (self.team.spray_stop(s) or self.team.front_stop(s)) if self.team is not None else None
            try:
                try:
                    with self.team.around_areas(st, melee=True) if self.team is not None \
                            else contextlib.nullcontext() as round_:
                        why = self.mover.walk_to(lambda: goal, r, "to the corpse", max_route=bound, stop=stop)
                except WalkFailed as e:
                    if not round_ or not str(e).startswith("to the corpse: no route within"):
                        raise
                    # through the reach
                    why = self.mover.walk_to(lambda: goal, r, "to the corpse", max_route=bound, stop=stop)
            except Abort as e:
                if not str(e).startswith("to the corpse"):
                    raise
                log(f"corpse of {name} at {spot}: {e}; leaving it")   # e.g. on a ledge (sim: 21 runs ended here)
                return
            if why:
                # kept queued for the wave (Team.spray_stop: we stood in or beside its cone) or the monster ahead
                # (Team.front_stop), then the walk again
                log(f"to the corpse: stopped ({why}); looting it after")
                self.looted.discard(c["corpse"])
                c["defer_until"] = time.monotonic() + tamer.SPRAY_WARN_S
                self.corpses.insert(0, c)
                return
            st = self.state()
        pack = self.backpack(st)
        gold0, sgold0 = self.pack_gold(st), st["world"]["self"].get("gold")
        self.open_for((pack, True))
        st = self.state()
        if not self.client_opened(st, c["corpse"]):
            # at once on arrival, no "use" pause: the user's client opens a corpse on the step that brings it in reach
            # (Auto Open Corpses, range 2: 14 of his 18 loots 0-0.2 s after the step, live 2026-12-16 20261216_203857;
            # TODO loot-faster)
            mark = len(self.link.events)
            self.link.act(actions.dclick(c["corpse"]))

            def answered(s):    # a refusal, or the 0x24 and its contents (they may lag it: an empty corpse waits)
                a = self.open_answer(mark, c["corpse"])
                return a is not None and (a != "open" or bool(combat.corpse_contents(s["world"], c["corpse"])))
            st = self.wait_for(answered, CONTAINER_WAIT_S) or self.state()
            answer = self.open_answer(mark, c["corpse"])
            if answer not in (None, "open"):
                log(f"opening the corpse of {name} refused ({answer!r}): not looted")
                self.refused(c, answer, st)
                return
        inside = combat.corpse_contents(st["world"], c["corpse"])
        into = self.loot_into(st)
        # Mastery-chain XP of a kill = the creature's gold value x our damage share
        # (wiki Experience_Gain); solo, the gold the corpse holds is that value [INFERENCE].
        xp = sum(it.get("amount") or 1 for it in inside.values() if it.get("graphic") == combat.GOLD_GRAPHIC)
        if "xp" in c:
            xp = c["xp"]                  # opened before and stopped (loot_unsafe): its gold counted then
        else:
            c["xp"] = xp
            self.count("xp", xp)
        taken, rejects = [], 0
        items = combat.loot_order(inside)
        if self.args.winterlands:
            items = [x for x in items if self.wl_prize(x[1])] + [x for x in items if not self.wl_prize(x[1])]
        if self.args.xp_farm:
            # the XP is the kill's, looted or not; the pack's room goes to the items (user 2026-12-12)
            items = [(k, it) for k, it in items if it.get("graphic") != combat.GOLD_GRAPHIC]
        if not self.args.loot_all:
            skipped = [combat.item_name(it) for _, it in items if not combat.worth_looting(it, self.loot_keep)]
            items = [(k, it) for k, it in items if combat.worth_looting(it, self.loot_keep)]
            if skipped:
                log(f"leaving {len(skipped)} item(s) of no value to us: {', '.join(sorted(set(skipped))[:6])}")
        stop, unsafe, first, loot_t0 = False, None, True, time.monotonic()
        for k, it in items[: self.args.loot_max]:
            if stop:
                break
            st = self.state()
            if self.team is not None and self.team.out_of_pops(st, near=(spot, combat.LOOT_RANGE)):
                st = self.state()          # a grouper's bubble beside us: out of its reach first, the corpse kept in reach
            me = st["world"]["self"]
            if self.leave_reason(st):
                log("a leave rule fired while looting: leaving the rest")
                break
            if LOOT_AWAKE_STOP and (unsafe := self.loot_unsafe(st, spot)) is not None:
                break
            if self.team is not None and (unsafe := self.team.pet_died_since(st, loot_t0)) is not None:
                break
            if self.team is not None:
                # a ground mark due with us in its reach: off it now, the rest after (live 2026-12-21 13:53:06-08,
                # hunt-20261221-134827-15b9: a shardling's crystal shard wound up on our corpse tile mid-loot, the
                # step off began after the last item and its shards bled Logan 26 a tick on the way; dead 13 s later)
                self.team.update(st)
                if (due := self.team.mark_due(self.pos(st))) is not None:
                    unsafe = f"{tamer.GROUND_MARKS[due[1]][6]} lands on {due[0]} in {due[2]:.1f} s"
                    break
            if self.args.winterlands and it.get("graphic") != combat.GOLD_GRAPHIC and not self.wl_prize(it) \
                    and (hurry := self.wl_loot_hurry(st)) is not None:
                # the items only while there's time (user 2026-12-19: "have him take loot items too (e.g. aspect cores)
                # if there's time"): gold goes first (combat.loot_order), the rest stays when the fight wants us
                log(f"leaving the rest of {c['name']}'s items: {hurry}")
                break
            if me.get("hits") is not None and self.frac(me) < self.heal_at_now() and self.heal(st):
                me = self.state()["world"]["self"]
            wmax = weight_max(me)
            if self.args.gold_reserve and it.get("graphic") == combat.GOLD_GRAPHIC and not self.args.xp_farm \
                    and me.get("weight") is not None and wmax and self.args.leave_recall is not None \
                    and me["weight"] + combat.item_weight(it) > wmax - LOOT_WEIGHT_MARGIN - self.args.gold_reserve:
                if self.gold_cut is None:
                    self.gold_cut = (time.monotonic(),
                                     hunt_return.carried(st, self.prices, self.loot_bags(st))["total"])
                    log(f"weight {me['weight']}/{wmax}: keeping {self.args.gold_reserve} stones for items "
                        f"(--gold-reserve): gold stays on the corpses from here")
                continue
            if me.get("weight") is not None and wmax \
                    and me["weight"] + combat.item_weight(it) > wmax - LOOT_WEIGHT_MARGIN:
                log(f"weight {me['weight']}/{wmax}: no room for {combat.item_name(it)} "
                    f"(~{combat.item_weight(it):.0f} stones); leaving it")
                # the gold first (loot_order) not fitting is no reason to leave the lighter items behind: live
                # 2026-12-18 21:22:14 (hunt-20261218-210505-c482, Time 1) a greater air elemental's arcane aspect core
                # (8k, 1 stone) stayed on its corpse behind 28 stones of gold at 427/450; the user looted it by hand
                if it.get("graphic") == combat.GOLD_GRAPHIC:
                    self.gold_no_room = me["weight"]
                if me["weight"] >= wmax - LOOT_WEIGHT_MARGIN:
                    self.overweight = True
                    break
                continue
            got, first = self.grab(k, it, into, first), False
            if got == "taken":
                taken.append({"serial": k, "graphic": f"0x{it.get('graphic') or 0:04X}", "amount": it.get("amount"),
                              **({"name": it["name"]} if it.get("name") else {})})
            elif got == "rejected":
                rejects += 1
            elif got == "stop":
                stop = True
        st = self.state()
        gained = max(self.pack_gold(st) - gold0,
                     (st["world"]["self"].get("gold") or 0) - (sgold0 or 0) if sgold0 is not None else 0)
        self.count("gold", gained)
        taken = c.pop("taken", []) + taken
        gained += c.pop("gained", 0)
        rejects += c.pop("rejects", 0)
        if unsafe is not None:
            # the rest once the tile is clear again: back at the head of the queue, looked at after LOOT_DEFER_S (the
            # tick's care steps us off meanwhile); the kill's gold and its `loot` event once it is done
            c.update(taken=taken, gained=gained, rejects=rejects, defer_until=time.monotonic() + LOOT_DEFER_S)
            self.looted.discard(c["corpse"])
            self.corpses.insert(0, c)
            self.count("loot_stops")
            log(f"looting {name} stopped after {len(taken)} item(s): {unsafe}; the rest once it is clear")
            return
        self.kill_value(c, gained, spot, taken)
        self.loot_items |= {serial_of(i["serial"]) for i in taken if i.get("serial")}
        log(f"looted {len(taken)} item(s) from {name}: +{gained} gold, ~{xp} xp"
            + (f" ({rejects} lift(s) rejected)" if rejects else ""))
        self.memory.job_event("hunt", "loot", {"corpse": key_of(c["corpse"]), "mob": key_of(c["mob"]),
                                               "name": c["name"], "gold": gained, "xp": xp, "items": taken,
                                               "lift_rejects": rejects, "visit": self.visit_n}, **self._where(st))

    def loot_unsafe(self, st, spot) -> str | None:
        """Why a loot stops between the corpse's items (LOOT_AWAKE_STOP), else None: something on us (attackers), a
        chaser (one in war mode beside us that hit us lately), or (--pets) the tile we loot from no longer clear by the
        loot walk's own rule (Team.loot_tile: an awake monster within SPACING_R or its keep, an area hit's reach, a shy
        one's shot, with a clear tile elsewhere or none), or a TELEGRAPHED wind-up with us in its reach (Team.windup_on_us:
        the tick's windup_step goes first; live 2026-12-16 05:45:03, hunt-20261216-050641-e6a7, a firestorm's '*charges*'
        came mid-loot, the step went after the last item and the landing hit -27). P1, P3 (don't linger in reach to
        loot), P7."""
        if atts := self.attackers(st):
            return f"{atts[0]['name'] or 'a monster'} on us"
        if (ch := self.chaser(st)) is not None:
            return f"{ch['name'] or 'a monster'} in war mode {ch['dist']} off, a hit on us lately"
        if self.team is None:
            return None
        self.team.update(st)
        if hot := self.team.windup_on_us(st):
            return f"a {tamer.TELEGRAPHED[hot[0][4]][0]} wound up with us in its reach"
        tile, why = self.team.loot_tile(st, spot)
        if why:
            return why
        if tile is not None and tuple(tile[:2]) != tuple(self.pos(st)[:2]):
            return f"this tile no longer clear (one that is: {tuple(tile[:2])})"
        return None

    def grab(self, k, it, into, first: bool = False) -> str:
        """One item lifted out of an open corpse and dropped into container `into` (loot: the loot bag or the backpack;
        loot_own: the backpack, where the re-gear looks): the client's lift and drop back to back, x and y 0x7FFFFFFF
        (combat.grab_packets). "taken" once it lies in `into` (or merged into a pile in the pack), never on a lift
        reject; "unseen" when neither came within
        CONTAINER_WAIT_S; "rejected"; "stop" when a leave rule fired between tries. Lifts go combat.LIFT_GAP_S apart at
        least (after the human drag pause; `first`, the corpse's first item: humanize's "find" instead, the gump read,
        as the user's first lift comes 1.27 s after his corpse's open, n 18, TODO loot-faster); one the server refuses
        with "You must wait another moment ..." is tried again once the gap is over (combat.LIFT_TRIES in all; one
        refused for the action before it, combat.lift_action_refused, a gap after the refusal), a heal below --heal-at
        before each retry."""
        s, graphic = serial_of(k), it.get("graphic")
        for attempt in range(1, combat.LIFT_TRIES + 1):
            self.human.wait("find" if first and attempt == 1 else "drag")
            if (gap := self.lift_ok_t + combat.LIFT_GAP_S - time.monotonic()) > 0:
                time.sleep(gap)                  # the server's gap between lifts (combat.LIFT_GAP_S)
            st = self.state()
            before, lift_mark = self.pack_amount(st, graphic), len(self.link.events)

            def landed(st2):
                now = st2["world"]["items"].get(k)
                if now is not None:
                    return now.get("container") is not None and serial_of(now["container"]) == into
                return self.pack_amount(st2, graphic) > before    # merged into a pile in the pack

            def rejected():
                return any(e.get("ev") == "lift_reject" for e in self.link.events[lift_mark:])
            sent = time.monotonic()
            for pkt in combat.grab_packets(s, it.get("amount") or 1, into):
                self.link.act(pkt)
            st2 = self.wait_for(lambda st2: rejected() or landed(st2), CONTAINER_WAIT_S)
            if not rejected():
                # Anchor lift pacing to completion time when the server confirms landing (under the V13
                # 200 ms holdback window a lift sent slightly early executes when the prior delay ends).
                self.lift_ok_t = time.monotonic() if st2 is not None else sent
                return "taken" if st2 is not None else "unseen"
            if not combat.lift_wait_refused(self.link.events[lift_mark:]) or attempt == combat.LIFT_TRIES:
                log(f"lift of 0x{s:08X} rejected: not taken")
                return "rejected"
            if combat.lift_action_refused(self.link.events[lift_mark:]):
                self.lift_ok_t = time.monotonic()    # that action went through just now
            log(f"lift of 0x{s:08X}: 'You must wait another moment'; trying again in "
                f"{max(0.0, self.lift_ok_t + combat.LIFT_GAP_S - time.monotonic()):.1f} s")
            st = self.state()
            if self.leave_reason(st):
                log("a leave rule fired while looting: leaving the rest")
                return "stop"
            me = st["world"]["self"]
            if me.get("hits") is not None and self.frac(me) < self.args.heal_at:
                self.heal(st)
        return "rejected"

    @staticmethod
    def client_opened(st, corpse: int) -> bool:
        """Whether the corpse is open already with its contents known, by the client's Auto Open Corpses (Logan's
        profile, range 2) or our own open of an earlier pass (loot_unsafe): then no second double-click (live
        2026-12-16: 426 of the runner's 428 loots in the window followed the client's own open of that corpse, 1.42 s
        median before ours). An open with no contents seen yet is opened again (its answer waits for them)."""
        world = st["world"]
        return (corpse in {serial_of(s) for s in world.get("containers") or []}
                and bool(combat.corpse_contents(world, corpse)))

    def open_answer(self, mark, corpse):
        """The server's answer to our corpse double-click, from the events after `mark`:
        "open" (its 0x24), the refusal text ("Players cannot commit aggressive actions in
        that location." / "You may not loot this corpse.", live as 0xAE system text), or
        None while there is neither."""
        for ev in self.link.events[mark:]:
            kind = ev.get("ev")
            if kind == "container_open" and serial_of(ev.get("serial") or 0) == corpse:
                return "open"
            if kind in ("speech_heard", "cliloc") and LOOT_REFUSED.search(ev.get("text") or ""):
                return ev["text"]
        return None

    def refused(self, c, why, st):
        """A corpse that isn't ours to loot (blue, or our open refused): someone else did the
        most damage, so the kill was theirs. Its kill credit is taken back (kills - 1,
        lost_kills + 1); no xp, gold or gold-model sample (the 0 gold isn't the creature's:
        the `loot` event's `refused` keeps crawl.load_prior from learning it)."""
        self.count("kills", -1)
        self.count("lost_kills")
        self.memory.job_event("hunt", "loot", {"corpse": key_of(c["corpse"]), "mob": key_of(c["mob"]),
                                               "name": c["name"], "gold": 0, "xp": 0, "items": [],
                                               "refused": why, "visit": self.visit_n}, **self._where(st))

    def drop_gold(self, st) -> bool:
        """Mover.unload: over the weight limit (Mover.overloaded) every step is denied, so drop gold at our feet, the
        largest pile's, enough to come to weight_max with a stone to spare (combat.GOLD_WEIGHT_PER a coin), as the user
        asked 2026-10-28 after Logan stood at 462/450 on a Tidal Tomb leave with 40k gold on him. True once the pack
        holds less gold than before (the Mover then plans again and sheds more if the server still refuses).
        A pile at any depth: the loot's is in the closed loot bag (loot_into). A pile the client shows without opening a
        live trapped pouch goes first (largest first); one only behind one (the loot bag's) is lifted through its gump
        as the user opens it, the trap going off on the first double-click (pouch.open_container: a hit)."""
        me = st["world"]["self"]
        wmax, w = weight_max(me), me.get("weight")
        items = st["world"]["items"]

        def trapped_on_way(p):
            return any((items.get(key_of(c)) or {}).get("graphic") == pouch.POUCH_GRAPHIC
                       and (items.get(key_of(c)) or {}).get("hue") == pouch.TRAPPED_HUE
                       for c in containers_to_open(st["world"], p[0]))
        piles = sorted(self.pack_items(st, combat.GOLD_GRAPHIC),
                       key=lambda p: (trapped_on_way(p), -(p[1].get("amount") or 1)))
        if not piles or not wmax or w is None:
            log(f"overweight ({w}/{wmax}): no gold in the pack to drop")
            return False
        s, it = piles[0]
        n = min(it.get("amount") or 1, max(1, math.ceil((max(w - wmax, 0) + 1) / combat.GOLD_WEIGHT_PER)))
        x, y, z = self.pos(st)[:3]
        log(f"overweight ({w}/{wmax}): dropping {n} gold at our feet so we can move")
        self.doing("unload", f"Too heavy to move: dropping {n} gold")
        for c in containers_to_open(st["world"], s):       # the pile's gump first, as the client shows it
            if why := pouch.open_container(escape_mod.LinkIO(self.link), self.human, self.link.state()["world"], c,
                                           log=log):
                log(f"overweight: {why}; can't reach the gold")
                return False
        before = self.pack_gold(st)
        self.human.wait("drag")
        if (gap := self.lift_ok_t + combat.LIFT_GAP_S - time.monotonic()) > 0:
            time.sleep(gap)
        mark, sent = len(self.link.events), time.monotonic()
        self.link.act(actions.lift(s, n))
        self.link.act(actions.drop(s, x, y, z))
        st2 = self.wait_for(lambda s2: self.pack_gold(s2) < before
                            or any(e.get("ev") == "lift_reject" for e in self.link.events[mark:]), CONTAINER_WAIT_S)
        dropped = before - self.pack_gold(st2 or self.state())
        if dropped <= 0:
            log(f"overweight: the drop of {n} gold didn't leave the pack")
            return False
        self.lift_ok_t = sent
        self.wait_for(lambda s2: (s2["world"]["self"].get("weight") or 0) < w, CONTAINER_WAIT_S)
        me2 = self.state()["world"]["self"]
        log(f"dropped {dropped} gold: weight {me2.get('weight')}/{wmax}")
        self.count("gold_dropped", dropped)
        self.memory.job_event("hunt", "gold_dropped", {"gold": dropped, "weight": [w, me2.get("weight")],
                                                       "weight_max": wmax, "visit": self.visit_n}, **self._where(st))
        return True

    def kill_value(self, c, gold, at=None, taken=()):
        """Crawling: a kill's gold and the items `taken` (the loot event's, priced as hunt_return.loot_item_gp) for the
        model (0 when its corpse never showed: a pet or player took it), its gold for the zone it lay in."""
        if self.crawl is None:
            return
        items = big = 0.0
        for it in taken:
            if it["graphic"] != f"0x{combat.GOLD_GRAPHIC:04X}":
                gp, _ = hunt_return.loot_item_gp(it, {}, self.prices)
                items += gp
                big += gp if gp >= crawl.BIG_GP * (it.get("amount") or 1) else 0.0
        self.crawl.model.add_value(c["name"], gold, items, big)
        if at is not None or c.get("x") is not None:
            self.crawl.on_gold(at or (c["x"], c["y"]), gold)

    # ------------------------------------------------------------ soul jars (Field of Souls)
    def soul_corpse(self, st, walk: bool = True):
        """(serial, item) of the eerie corpse to fill a soul jar at now, or None (--soul-jars; soul_jar.py): an
        empty soul jar in the pack and an eerie corpse in view on our floor that we haven't tried, the nearest.
        Without `walk` (a fight is on), and with the pets fighting or behind (patrol_hold), only one within
        soul_jar.FILL_WALK_R, where no step is needed; one whose walk stopped on the pull budget waits JAR_DEFER_S
        unless within soul_jar.FILL_WALK_R (live 2026-10-20 23:03:21: deferred, Logan looted one tile from it)."""
        if not self.args.soul_jars:
            return None
        world = st["world"]
        now = time.monotonic()
        found = [(s, it) for s, it in soul_jar.eerie_corpses(world) if s not in self.jar_tried]
        if not found or not soul_jar.empty_jars(world, self.me(st)):
            return None
        pos = self.pos(st)
        walk = walk and self.patrol_hold(st) is None
        found = [(s, it) for s, it in found if same_floor(it.get("z") or 0)(pos[2])
                 and ((walk and self.jar_later.get(s, (0.0, ""))[0] <= now)
                      or cheb(pos, (it["x"], it["y"])) <= soul_jar.FILL_WALK_R)]
        return min(found, key=lambda f: cheb(pos, (f[1]["x"], f[1]["y"])), default=None)

    def fill_soul_jar(self, serial: int, it: dict) -> None:
        """Fill an empty soul jar at the eerie corpse `serial` (user request 2026-10-17): walk within
        soul_jar.FILL_WALK_R of it, open the jar's bags like a player, double-click the jar and wait for a filled jar
        in the pack. One try per corpse (jar_tried), filled or not. A `soul_jar` job event. The walk stops when
        something attacks us, a leave rule fires or the corpse goes, and --pets, like a patrol (patrol_stop), when the
        pets fight or fall behind or a step would pull more than the budget (Team.pull_check; the corpse then waits
        JAR_DEFER_S): the next tick decides again. Live 2026-10-20 18:22:07 (hunt-20261020-181726-433a) the walk went
        16 steps alone, the pets left fighting a shadowguard, into an idle vampire countess, a corpsebride and a
        vampire bat by the corpse: 100 -> 0 in 20 s."""
        spot = (it["x"], it["y"])
        st = self.state()
        self.doing("soul_jar", f"Filling a soul jar at the eerie corpse at {spot[0]},{spot[1]}", spot, serial)
        if cheb(self.pos(st), spot) > soul_jar.FILL_WALK_R:
            log(f"an eerie corpse at {spot}, {cheb(self.pos(st), spot)} tiles off: walking over to fill a soul jar")

            def stop(s):
                if key_of(serial) not in s["world"]["items"]:
                    return "the eerie corpse is gone"
                self.scan_events(s)
                if self.attackers(s):
                    return "under attack"
                if self.leave_reason(s):
                    return "a leave rule"
                if self.team is None:
                    return None
                if why := self.patrol_hold(s):
                    return why
                if why := self.team.pull_check(s):
                    self.jar_later[serial] = (time.monotonic() + JAR_DEFER_S, why)
                    return f"{why}; the corpse waits {JAR_DEFER_S:.0f} s"
                return None
            try:
                # bounded like a loot walk: the corpse 18 tiles off by a 143-step way round left the view on the way,
                # "the eerie corpse is gone", and was walked to again every 3 s for 2 minutes (simulator 2026-10-24)
                why = self.mover.walk_to(lambda: spot, soul_jar.FILL_WALK_R, "to the eerie corpse",
                                         z_ok=same_floor(it.get("z") or 0), stop=stop,
                                         max_route=2 * cheb(self.pos(st), spot) + LOOT_DETOUR_STEPS)
            except Abort as e:
                if not str(e).startswith("to the eerie corpse"):
                    raise
                log(f"eerie corpse at {spot}: {e}; leaving it")
                self.jar_tried.add(serial)
                return
            if why:
                log(f"walk to the eerie corpse stopped: {why}")
                return
            st = self.state()
        me = self.me(st)
        jars = soul_jar.empty_jars(st["world"], me)
        if key_of(serial) not in st["world"]["items"] or not jars:
            log("the eerie corpse is gone" if jars else "no empty soul jar left")
            return
        jar = jars[0][0]
        self.open_for((jar, False))
        self.human.wait("use")
        before = {s for s, _ in soul_jar.filled_jars(self.state()["world"], me)}
        mark = len(self.link.events)
        self.jar_tried.add(serial)
        self.link.act(actions.dclick(jar))
        st2 = self.wait_for(lambda s: any(f not in before for f, _ in soul_jar.filled_jars(s["world"], me)),
                            soul_jar.FILL_WAIT_S)
        heard = self.link.events[mark:]
        data = {"corpse": key_of(serial), "at": [spot[0], spot[1], it.get("z")], "jar": key_of(jar),
                "spirit": soul_jar.spirit_name(heard), "visit": self.visit_n}
        if st2 is None:
            said = soul_jar.system_lines(heard)
            log(f"no filled soul jar at the eerie corpse at {spot}"
                + (f"; the server: {' | '.join(said[:3])}" if said else ""))
            self.memory.job_event("hunt", "soul_jar", {**data, "filled": False, "heard": said[:3]},
                                  **self._where(self.state()))
            return
        new = next(f for f, _ in soul_jar.filled_jars(st2["world"], me) if f not in before)
        self.count("soul_jars")
        log(f"soul jar filled (0x{new:08X}, the spirit of {data['spirit'] or 'an unknown soul'}): it decays in 60 "
            "minutes unless taken to an Occult Merchant (Prevalia or Corpse Creek)")
        self.memory.job_event("hunt", "soul_jar", {**data, "filled": True, "filled_jar": key_of(new)},
                              **self._where(st2))

    # ------------------------------------------------------------ Winterlands (event 2026-12-19 to 12-26)
    def wl_feed(self, st) -> None:
        """winterlands.WinterLog fed the link's events since the last feed and our position."""
        events = self.link.events
        new, self.wl_fed = events[self.wl_fed:], len(events)
        pos = self.pos(st)
        self.wl.feed(new, time.monotonic(), (pos[0], pos[1], st["world"]["self"].get("map") or 0), me=self.me(st))

    def winterlands_over(self, st):
        """--winterlands, in a visit: its one leave, ("the Winterlands session is over ...", "return") once the session
        has ended (the server's end line, or out of the island: winterlands.WinterLog; the ejection put us and the pets
        by the Prevalia bank), else None, kept until the visit ends. Nothing else sends us out (survival_reason,
        supplies_leave, return_reason): everything we carry is blessed inside, no player can harm us, and the ticket
        buys the 15 minutes whatever we do (docs/PLAN.md "Winterlands")."""
        if self.wl_over is not None:
            return self.wl_over
        self.wl_feed(st)
        s = self.wl.status(time.monotonic())
        if s is not None:
            self.wl_on, self.wl_last = True, s
            return None
        if not self.wl_on:
            return None
        self.wl_played += 1
        last = self.wl_last or {}
        data = {"instance": last.get("instance"), "gained": last.get("gained"), "paid": last.get("paid"),
                "score": self.wl.score, "kills": self.totals["kills"], "session": self.wl_played}
        log(f"Winterlands session {self.wl_played} over ({last.get('instance')}): {last.get('gained', 0)} points from "
            f"{last.get('paid', 0)} paid kills, event score {self.wl.score}")
        self.memory.job_event("hunt", "winterlands_session", data, **self._where(st))
        self.wl_over = (f"the Winterlands session is over: {last.get('gained', 0)} points", "return")
        return self.wl_over

    def winterlands_ticket(self) -> None:
        """--winterlands, at home before the recall to the conductor: a ticket in the pack, or one taken out of the
        house chest (homes.json `chest`, where the drop-off puts them). None in either: Abort, the run ends at home."""
        st = self.state()
        if winterlands.tickets(st["world"], self.me(st)) or self.pack_amount(st, winterlands.TICKET_GRAPHIC):
            return
        me_name = (st["world"].get("self") or {}).get("name")
        home = home_mod.for_character(me_name)
        facet = (st["world"].get("self") or {}).get("map")
        if not home or not home.get("chest") or not home_mod.at_home(self.pos(st), facet, home):
            raise Abort("--winterlands: no Winterlands ticket in the pack, and not at home by the chest")
        chest = int(home["chest"]["serial"], 16)
        landing = tuple(home["landing"][:2])
        if tuple(self.pos(st)[:2]) != landing:
            self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
        self.doing("store", "Taking a Winterlands ticket out of the chest")
        pack = combat.backpack(st["world"]["items"], self.me(st))

        def ticket(s):
            return next(((k, it) for k, it in s["world"]["items"].items()
                         if it.get("container") is not None and serial_of(it["container"]) == chest
                         and (it.get("graphic") == winterlands.TICKET_GRAPHIC
                              or winterlands.TICKET.search(it.get("name") or ""))), None)
        self.human.wait("use")
        self.link.act(actions.dclick(chest))
        st = self.wait_for(lambda s: ticket(s) is not None, CONTAINER_WAIT_S)
        if st is None:
            raise Abort("--winterlands: no Winterlands ticket in the pack or the house chest")
        k, it = ticket(st)
        if self.grab(k, {**it, "amount": 1}, pack, first=True) != "taken":
            raise Abort(f"--winterlands: the ticket {k} wouldn't come out of the chest")
        log(f"took a Winterlands ticket out of the chest ({int(it.get('amount') or 1) - 1} left there)")

    def conductor(self, st) -> int:
        """Serial of the train conductor by the Prevalia bank: the mobile there whose label or name says so, else the
        serial he had (winterlands.CONDUCTOR)."""
        c = winterlands.CONDUCTOR
        labels = st["world"].get("labels") or {}
        for key, m in st["world"]["mobiles"].items():
            text = (labels.get(key) or m.get("name") or "").lower()
            if c["name"] in text and m.get("x") is not None and cheb(c["pos"], (m["x"], m["y"])) <= combat.VIEW_RANGE:
                return serial_of(key)
        if key_of(c["serial"]) in st["world"]["mobiles"]:
            return c["serial"]
        raise Abort(f"--winterlands: no train conductor by {c['pos']}")

    def wait_gump(self, mark: int, gump_id: int):
        """The gump `gump_id` opened since link.events[mark] (the last), else None after WL_GUMP_WAIT_S."""
        def opened():
            return [e for e in self.link.events[mark:] if e.get("ev") == "gump_open"
                    and serial_of(e.get("gump_id")) == gump_id]
        self.wait_for(lambda s: bool(opened()), WL_GUMP_WAIT_S)
        got = opened()
        return got[-1] if got else None

    def winterlands_enter(self) -> None:
        """From the Prevalia bank into --winterlands' instance (user's first run, capture 20261219_115610): walk to the
        train conductor, double-click him, his menu's 'Enter Winterlands' (button 3), then the instance's (1 Normal,
        2 Hard); in once our position is on that copy of the island (the server takes the ticket, the pets come with
        us). Three tries; then Abort."""
        c, want = winterlands.CONDUCTOR, self.args.winterlands
        self.doing("enter", f"To the train conductor for the {want} Winterlands", c["pos"])
        self.mover.walk_to(lambda: c["pos"], WL_CONDUCTOR_R, "to the train conductor")
        serial = self.conductor(self.state())
        said = []
        for attempt in range(1, 4):
            self.human.wait("use")
            mark = len(self.link.events)
            self.link.act(actions.dclick(serial))
            menu = self.wait_gump(mark, c["gump_id"])
            if menu is not None:
                self.human.wait("menu")
                mark = len(self.link.events)
                self.link.act(actions.gump_reply(serial_of(menu["serial"]), c["gump_id"], c["enter_button"],
                                                 menu.get("layout") or "", menu.get("lines") or []))
                pick = self.wait_gump(mark, c["gump_id"])
                if pick is not None:
                    counts = [ln for ln in pick.get("lines") or [] if "Players Inside" in ln]
                    self.human.wait("menu")
                    mark = len(self.link.events)
                    self.link.act(actions.gump_reply(serial_of(pick["serial"]), c["gump_id"],
                                                     c["instance_button"][want], pick.get("layout") or "",
                                                     pick.get("lines") or []))
                    st = self.wait_for(lambda s: (winterlands.to_frame(*self.pos(s)[:2]) or (None,))[0] == want,
                                       WL_ENTER_WAIT_S)
                    if st is not None:
                        self.wl_feed(st)
                        self.wl_on, self.wl_over = True, None
                        log(f"in the {want} Winterlands at {tuple(self.pos(st)[:2])} (players inside, normal/hard: "
                            f"{', '.join(counts) or '?'})")
                        self.winterlands_run_out(want)
                        return
            said = [e.get("text") for e in self.link.events[mark:] if e.get("ev") == "speech_heard"
                    and e.get("serial") in (None, 0, 0xFFFFFFFF, self.me(self.state()))][-3:]
            log(f"the train conductor: no way in (try {attempt})" + (f"; the server: {' | '.join(said)}" if said else ""))
        raise Abort("--winterlands: the train conductor didn't let us in" + (f" ({' | '.join(said)})" if said else ""))

    def winterlands_run_out(self, instance: str) -> None:
        """--winterlands, just in: out of the station into the open first (user 2026-12-19 16:44: "The runner is just
        standing on the entry train wasting time. The first thing it should do is run out into the open area before
        hunting"). Every player lands on the platform, so what spawns there is fought over; his own sessions ran
        straight off it, west or south (winterlands.OPEN_SPOTS). Each session the next of them, the pets still on 'All
        Follow Me' from the recall; the hunt (its spot, the crawl's start) begins where the walk ends. Not riding, the
        south one: the reindeer pen is the patrol's first goal (pen_step)."""
        self.pen_empty = False
        n = 1 if not mount_mod.mounted(self.state()) else self.wl_played % len(winterlands.OPEN_SPOTS)
        spot = winterlands.in_instance(winterlands.OPEN_SPOTS[n], instance)
        self.doing("enter", f"Out of the station to the open snow at {spot}", spot)

        def met(s):
            # the hunt begins where the first monster off the platform comes within WL_KILL_R or one hits us, not in
            # its midst with the pets a tile behind (simulator 2026-12-19 seed 24, the live 17:31 death's layout: the
            # west spot by two tree spirits and two tundra shamans, dead 9 s after the walk's end)
            if self.attackers(s):
                return "something on us"
            if self.team is None:
                return None
            here = self.pos(s)
            for m in self.team.view(s).mobs:
                fr = winterlands.to_frame(m["pos"][0], m["pos"][1])
                if not m["never"] and cheb(m["pos"], here) <= tamer.WL_KILL_R \
                        and not (fr and winterlands.in_station(fr[1:])):
                    return f"a {m['kind']} {cheb(m['pos'], here)} off"
            return None
        try:
            why = self.mover.walk_to(lambda: spot, WL_OPEN_R, "out of the station", stop=met)
            if why:
                log(f"out of the station: {why}; hunting from here")
        except WalkFailed as e:
            log(f"out of the station: {e}; hunting from here")
        if self.team is not None:
            self.team.arrived()           # the pets came on 'All Follow Me' and guard no more: 'All Guard Me' now
            self.team.guard()

    def gift_near(self, st):
        """--winterlands: (serial key, item) of the mysterious gift to open now, the nearest within winterlands.GIFT_R
        (a fight on or not) not tried yet, while Logan would outlive the worst trap seen with his heal potions
        (winterlands.gift_unsafe; user 2026-12-21: "open gifts as long as we can survive whatever the strongest trap
        we've seen so far would do to us"); else None. A trap's bleed killed Logan when a second gift followed it at 82
        hits with the potion on its cooldown (2026-12-19 14:35:43, docs/PLAN.md "Winterlands")."""
        if not self.args.winterlands:
            return None
        world = st["world"]
        have = self.potion_count(st)
        due = max(0.0, (self.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic())
        where = winterlands.to_frame(*self.pos(st)[:2])
        if winterlands.gift_unsafe(world, self.me(st), where[0] if where else "normal", due if have else None, have,
                                   self.heal_at_now()) is not None:
            return None
        got = winterlands.gifts(world, self.pos(st), self.gift_tried)
        held = None
        for _, k, it in got:
            if (why := self.gift_unclear(st, (it["x"], it["y"]))) is None:
                self.gift_held = None
                return k, it
            held = held or f"mysterious gift at ({it['x']}, {it['y']}): not now, {why}"
        if held is not None and held != self.gift_held:
            log(held)
        self.gift_held = held
        return None

    def gift_unclear(self, st, spot) -> str | None:
        """Why no gift at `spot` now: a fight on (gift_fight), a monster there (walk_unclear) or another player at it."""
        return self.gift_fight(st, spot) or self.walk_unclear(st, spot) or self.gift_player(st, spot)

    def gift_player(self, st, spot) -> str | None:
        """Another player within WL_GIFT_PLAYER_R of a gift at `spot` opens it, and its trap's bleed is on us too."""
        if not WL_GIFT_RECHECK:
            return None
        me, labels = self.me(st), st["world"].get("labels") or {}
        for k, m in st["world"]["mobiles"].items():
            if serial_of(k) != me and m.get("x") is not None and not m.get("dead") \
                    and cheb((m["x"], m["y"]), spot) <= WL_GIFT_PLAYER_R and threats.identify(m, labels.get(k))[1]:
                return f"another player within {WL_GIFT_PLAYER_R} of it"
        return self.gift_rival(st, spot)

    def gift_rival(self, st, spot) -> str | None:
        """Another player on his way to a gift at `spot`, there no later than we could have it open (WL_GIFT_RIVAL)."""
        if not WL_GIFT_RIVAL or self.team is None:
            return None
        me, labels, now = self.me(st), st["world"].get("labels") or {}, time.time()
        then = next((h for h in reversed(self.team.pos_hist) if now - h[0] >= 1.0), None)
        if then is None or now - then[0] > 3.0:
            return None
        steps = max(0, cheb(tuple(self.pos(st)[:2]), spot) - 1)
        ours = steps * (0.1 if mount_mod.mounted(st) else 0.2) + WL_GIFT_CLICK_S
        for k, m in st["world"]["mobiles"].items():
            s = serial_of(k)
            if s == me or m.get("x") is None or m.get("dead") or s not in then[2]:
                continue
            d = cheb((m["x"], m["y"]), spot)
            nearer = cheb(then[2][s], spot) - d
            if d <= WL_GIFT_RIVAL_R and nearer >= 2 and (d - 1) * (now - then[0]) / nearer <= ours \
                    and threats.identify(m, labels.get(k))[1]:
                return "another player on his way to it"
        return None

    def gift_off(self, st, spot) -> None:
        """Off a gift at `spot` that another player opens: WL_GIFT_OFF_R from it (WL_GIFT_RIVAL)."""
        if not WL_GIFT_RIVAL or self.team is None or cheb(tuple(self.pos(st)[:2]), spot) >= WL_GIFT_OFF_R \
                or self.gift_player(st, spot) is None:
            return
        label = "off another player's gift"
        try:
            self.mover.walk_to(None, 0, label, goal_fn=tamer.ClearOf({tuple(spot): WL_GIFT_OFF_R}), urgent=True,
                               max_moves=6, max_route=6, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")

    def lately_awake(self, s: int, m: dict) -> bool:
        """The monster `m` (serial `s`) in war mode, or in the fight still without its flag (WL_GIFT_WAR_S)."""
        if (m.get("flags") or 0) & threats.FLAG_WARMODE:
            return True
        if not WL_GIFT_RECHECK or self.team is None:
            return False
        now = time.monotonic()
        return max(self.hurt_t.get(s, -1e9), self.team.war_seen.get(s, -1e9)) > now - WL_GIFT_WAR_S \
            or (self.team.effects.get(s) or {}).get("calm", 0) > now

    def gift_fight(self, st, spot) -> str | None:
        """Why a gift at `spot` waits for the fight to end (WL_GIFT_CALM_R): an awake monster (war mode, attackable, not
        ours) within WL_GIFT_CALM_R of it or of us. A trap's hit and bleed on top of a fight's hits killed Logan three
        times on 2026-12-22 (12:31:14 two enforcers, 17:37:52 a wintergrip, a shardling and a snow serpent on the bleed,
        17:41:13 a wintergrip's -54 from 12 off on the gift's tile; hunt-20261222-120246-7977, -171559-6994)."""
        world, me, pos = st["world"], self.me(st), tuple(self.pos(st)[:2])
        roster = set(self.team.roster) if self.team is not None else set()
        labels = world.get("labels") or {}
        for k, m in world["mobiles"].items():
            s = serial_of(k)
            if s == me or s in roster or s in self.dead or m.get("x") is None or m.get("pet") \
                    or not self.lately_awake(s, m) or not combat.attackable(world, k)[0]:
                continue
            d = min(cheb((m["x"], m["y"]), spot), cheb((m["x"], m["y"]), pos))
            if d <= WL_GIFT_CALM_R:
                # no distance in it: gift_near logs a held gift once per reason (live 17:56:53-55, five lines in 2 s)
                return (f"a fight on: an awake {aggro.type_key(labels.get(k) or m.get('name')) or 'monster'} within "
                        f"{WL_GIFT_CALM_R}")
        return None

    def res_clear(self, spot) -> None:
        """--winterlands, a ghost: not resurrected into a monster's swings. While an awake hostile stands within
        WL_RES_CLEAR_R of the healer's `spot` (up to WL_RES_CLEAR_S), the ghost waits GHOST_AWAY off her: monsters
        leave a ghost alone and go back to their spot. Simulator 2026-12-19 seed 24: a tree spirit stood by Kineta
        and Logan, resurrected beside it with both pets dead, died 13 more times there in 9 minutes."""
        t0 = time.monotonic()
        said = False
        while time.monotonic() - t0 < WL_RES_CLEAR_S:
            st = self.link.state()
            near = [m for k, m in st["world"]["mobiles"].items()
                    if m.get("x") is not None and (m.get("flags") or 0) & threats.FLAG_WARMODE
                    and cheb((m["x"], m["y"]), spot) <= WL_RES_CLEAR_R and combat.attackable(st["world"], k)[0]
                    and not m.get("pet") and (self.team is None or serial_of(k) not in self.team.roster)]
            if not near:
                return
            if not said:
                said = True
                log(f"ghost: {len(near)} awake monster(s) by the healer ({', '.join(m.get('name') or '?' for m in near[:3])}); "
                    f"waiting off her for them to leave")
                if cheb(tuple(self.pos(st)[:2]), spot) < GHOST_AWAY:
                    self.ghost_away(spot, {}, "ghost: off the healer while it is busy")
            self.doing("wait", "Dead: waiting for the monsters by the healer to leave", spot)
            time.sleep(1.0)
        log(f"ghost: monsters still by the healer after {WL_RES_CLEAR_S:.0f} s; going in all the same")

    def winterlands_ghost(self, why: str) -> None:
        """--winterlands, dead in a session (user 2026-12-19: "observe how I resurrected at the healer, the winterlands
        run should do that when it dies instead of exiting"; his ghost walked 57 s from (6681, 214) to Kineta the
        wandering healer at (6789, 142), Accept on her offer, alive): the ghost to the wandering healer
        (winterlands.healer_at, the same frame tile in both copies), the walk stopped at her resurrection offer, Accept
        (walk_for_offer, as ghost_resurrect), GHOST_RES_TRIES walks; alive, the visit goes on, the pets (alive or
        dead: the vet supplies raise them, Team.care) called back. Ejected as a ghost (a death in the session's last
        minute): Abort. A `winterlands_ghost` job event."""
        st = self.link.state()
        where = winterlands.to_frame(*self.pos(st)[:2])
        if where is None:
            raise Abort(f"{why}; a ghost outside the Winterlands island")
        spot = winterlands.healer_at(where[0])
        t0 = time.monotonic()
        self.disengage("died")
        self.ghost = self.escaping = True
        saved = (self.mover.danger, self.mover.avoid, self.mover.danger_tiles)
        self.mover.danger, self.mover.avoid, self.mover.danger_tiles = {}, {}, set()
        log(f"ghost: {why} at {tuple(self.pos(st)[:2])}: to the wandering healer at {spot}")
        alive = False
        try:
            if self.team is not None:
                self.team.follow()
            for n in range(GHOST_RES_TRIES):
                if winterlands.to_frame(*self.pos(self.link.state())[:2]) is None:
                    raise Abort(f"{why}; ejected from the Winterlands a ghost")
                if n:
                    self.ghost_away(spot, {}, "ghost: off the healer")
                self.res_clear(spot)
                self.doing("leave", f"Dead: the ghost to the wandering healer at {spot[0]},{spot[1]}", spot)
                g = self.walk_for_offer(spot, healer.RESURRECT_GUMP_ID, "ghost: to the wandering healer",
                                        max_moves=WL_GHOST_MOVES)
                if g is None:
                    log(f"ghost: no resurrection offer by {spot} (walk {n + 1} of {GHOST_RES_TRIES})")
                    continue
                self.press(g, labelled_button(g, "Accept") or healer.RESURRECT_ACCEPT)
                if self.link.wait(lambda s: not self.is_dead(s), GHOST_RES_WAIT_S) is not None:
                    alive = True
                    break
                log(f"ghost: Accept didn't resurrect us (walk {n + 1} of {GHOST_RES_TRIES})")
        finally:
            self.ghost = self.escaping = False
            self.mover.danger, self.mover.avoid, self.mover.danger_tiles = saved
        st = self.link.state()
        data = {"why": why, "healer": list(spot), "alive": alive, "ghost_s": round(time.monotonic() - t0, 1)}
        self.memory.job_event("hunt", "winterlands_ghost", data, **self._where(st))
        if not alive:
            raise Abort(f"{why}; no resurrection by the wandering healer at {spot}")
        self.halt = None
        self.count("winterlands_resurrections")
        log(f"ghost: resurrected at {tuple(self.pos(st)[:2])} after {data['ghost_s']} s; on with the session")
        self.regear_field()
        if self.team is not None:
            self.team.guard_t = -1e9
            self.team.rejoin(self.state())

    def regear_field(self):
        """--regear (--pets), alive again away from home (winterlands_ghost): the outfit, the spellbook in hand and the
        aspects back from the pack (regear.regear_field; user 2026-12-20: "the runner needs to re-aspect Logan's armor
        after he gets ressed"). A step that can't is logged and the session goes on: there is no home to fetch from."""
        if not self.args.regear or self.team is None:
            return
        st = self.state()
        plan = regear_mod.plan_for(st, self.memory, None, bards=self.team.bards(), pets=self.team.roster or None)
        t0 = time.monotonic()
        try:
            out = regear_mod.regear_field(escape_mod.LinkIO(self.link), self.human, plan, log=log)
        except regear_mod.RegearError as e:
            log(f"re-gear after the resurrection: {e}; on with the session")
            self.memory.job_event("hunt", "regear", {"ok": False, "field": True, "done": e.done, "error": str(e),
                                                     "elapsed_s": round(time.monotonic() - t0, 1)},
                                  **self._where(self.state()))
            return
        self.weapon = self.worn_weapon(self.state())
        if out["done"]:
            log(f"re-gear after the resurrection ({time.monotonic() - t0:.0f} s): {len(out['done'])} step(s)")
        self.memory.job_event("hunt", "regear", {"ok": True, "field": True, "done": out["done"],
                                                 "elapsed_s": round(time.monotonic() - t0, 1)},
                              **self._where(self.state()))

    def pen_step(self, st) -> bool:
        """--winterlands, not riding: the patrol walk to the reindeer pen at the south tip (winterlands.REINDEER_PEN,
        Crawl.to_goal: the patrol's stops and holds, the tick's fights on the way first, a reindeer in reach ridden by
        the tick: reindeer_near), ahead of the crawl's waypoints. Within PEN_R with none to ride (or no route), not
        again this session (pen_empty). True when it walked."""
        if not self.args.winterlands or self.crawl is None or self.pen_empty or mount_mod.mounted(st):
            return False
        pos = self.pos(st)
        where = winterlands.to_frame(*pos[:2])
        if where is None:
            return False
        pen = winterlands.in_instance(winterlands.REINDEER_PEN, where[0])
        if cheb(pos, pen) <= winterlands.PEN_R:
            self.pen_empty = True
            log(f"reindeer pen at {pen}: none to ride; on with the hunt")
            self.memory.job_event("hunt", "reindeer_pen", {"at": list(pen), "result": "empty"}, **self._where(st))
            return False
        self.crawl.goal = pen
        try:
            self.crawl.to_goal(st, winterlands.PEN_R, f"to the reindeer pen at {pen[0]},{pen[1]}")
        except Abort as e:
            if "no route" not in str(e):
                raise
            self.pen_empty = True
            log(f"reindeer pen at {pen}: {e}; on with the hunt")
            return False
        return True

    def reindeer_near(self, st):
        """--winterlands, not riding: (serial key, mobile) of the reindeer mount a boreal outrider left within
        winterlands.REINDEER_R, not tried yet, the nearest; else None. Riding doubles the pace between fights for the
        rest of the session, and the pets keep up (the user's Normal run, `ctl know get 17367`)."""
        if not self.args.winterlands or mount_mod.mounted(st):
            return None
        got = winterlands.reindeers(st["world"], self.pos(st), self.reindeer_tried)
        if not got:
            return None
        # not into a fight for it (live 2026-12-21 21:11:09, hunt-20261221-210522-3022: a 13-step walk mid-fight to a
        # reindeer 1 tile from an awake winter storm, a boreal outrider's harpoons from 4-6 and the shardling's bleed on
        # us: 100 -> 82 -> 54, the potion, 54 -> 20 -> dead at 21:11:20): none while we mustn't approach a target
        # (Team.approach_unsafe: a bleed or hurt with no potion), none standing in an awake monster's reach
        why = self.team.approach_unsafe(st) if self.team is not None else None
        if why is None:
            for _, k, m in got:
                if (why := self.walk_unclear(st, (m["x"], m["y"]))) is None:
                    self.reindeer_held = None
                    return k, m
        if why != self.reindeer_held:
            log(f"reindeer at ({got[0][2]['x']}, {got[0][2]['y']}): not now, {why}")
        self.reindeer_held = why
        return None

    def walk_unclear(self, st, spot) -> str | None:
        """Why a reindeer or a gift at `spot` is no walk now: an awake monster (war mode, attackable, not ours) whose
        swing or area hit (tamer.Team.no_pet_reach) + REINDEER_CLEAR_X reaches the spot, or an awake shy caster whose
        shot does (tamer.shot_sees: run review hunt-20261221-223719-7293 finding 1, 23:08:10 "to the mysterious gift:
        arrived at (6741, 204)" 8 off an awake wintergrip, its bolt -47); else None."""
        world, me = st["world"], self.me(st)
        labels = world.get("labels") or {}
        roster = set(self.team.roster) if self.team is not None else set()
        for k, m in world["mobiles"].items():
            s = serial_of(k)
            if s == me or s in roster or s in self.dead or m.get("x") is None or m.get("pet") \
                    or not (m.get("flags") or 0) & threats.FLAG_WARMODE or not combat.attackable(world, k)[0]:
                continue
            kind = aggro.type_key(labels.get(k) or m.get("name"))
            if cheb((m["x"], m["y"]), spot) <= tamer.Team.no_pet_reach(kind) + REINDEER_CLEAR_X:
                return f"an awake {kind or 'monster'} {cheb((m['x'], m['y']), spot)} off it"
        if self.team is not None:
            v = self.team.view(st)
            for o in v.mobs:
                if o["war"] and o["shy"] and tamer.shot_sees(v, o, spot):
                    return f"in an awake {o['kind']}'s shot {cheb(o['pos'], spot)} off"
            # nor where an idle monster would see us before a pet and wake onto us there (live 12:31:03-14,
            # hunt-20261222-120246-7977: a 14-step walk to a gift 10 off the pets, two winterlands enforcers woke beside
            # it with the trap's bleed on us, 100 -> 4 in 4 s, dead)
            if first := v.first_on_us(spot, margin=1):
                o = first[0]
                return f"an idle {o['kind']} {cheb(o['pos'], spot)} off it would wake on us there before a pet"
        return None

    def ride_reindeer(self, k: str, m: dict) -> None:
        """Beside the reindeer `k` (the walk stops once it's gone) and the stock double-click on it, as on our own
        mount (mount.try_mount); again from beside where it stands now, up to winterlands.REINDEER_TRIES (live
        2026-12-20 00:23:38, hunt-20261220-001523-cb8c: "That is too far away." from a tile beside it, and no second
        try). Then it is tried (reindeer_tried). A `reindeer` job event."""
        self.doing("mount", f"Mounting a reindeer at {m['x']},{m['y']}", (m["x"], m["y"]), serial_of(k))
        out, spot = "gone", (m["x"], m["y"])
        for _ in range(winterlands.REINDEER_TRIES):
            st = self.state()
            cur = st["world"]["mobiles"].get(k)
            if cur is None or cur.get("x") is None:
                out = "gone"
                break
            spot = (cur["x"], cur["y"])
            if cheb(self.pos(st), spot) > 1:
                why = self.mover.walk_to(lambda: spot, 1, "to the reindeer",
                                         stop=lambda s: None if k in s["world"]["mobiles"] else "the reindeer is gone",
                                         max_route=2 * cheb(self.pos(st), spot) + LOOT_DETOUR_STEPS)
                if why:
                    log(f"walk to the reindeer at {spot} stopped: {why}")
                    out = "gone" if "gone" in why else "stopped"
                    break
            out = mount_mod.try_mount(escape_mod.LinkIO(self.link), self.human, serial_of(k), 2.0)
            if out == "riding" or mount_mod.mounted(self.state()):
                out = "riding"
                break
        self.reindeer_tried.add(k)
        if out == "riding":
            self.count("reindeer_rides")
        log(f"reindeer at {spot}: {out}")
        self.memory.job_event("hunt", "reindeer", {"reindeer": k, "at": list(spot), "result": out},
                              **self._where(self.state()))

    def open_gift(self, k: str, it: dict) -> None:
        """Walk beside the gift `k` (stopped when it goes, a leave rule fires, a ground mark is due on the way or it is no
        gift to open now: gift_unclear, asked again before the double-click), double-click it and log what the server says
        in the next 2 s; one try per gift (gift_tried), WL_GIFT_WALKS walks. A `gift` job event."""
        spot = (it["x"], it["y"])
        self.gift_tried.add(k)

        def unclear(s):
            why = (self.gift_unclear(s, spot) or (self.team.spray_stop(s) if self.team is not None else None)) \
                if WL_GIFT_RECHECK else None
            if why:                                    # held again (gift_near) till it is clear
                self.gift_walks[k] += 1
                if self.gift_walks[k] < WL_GIFT_WALKS:
                    self.gift_tried.discard(k)
            return why
        self.doing("gift", f"Opening a mysterious gift at {spot[0]},{spot[1]}", spot, serial_of(k))
        st = self.state()
        walked = cheb(self.pos(st), spot) > 1
        if walked:
            def stop(s):
                if k not in s["world"]["items"]:
                    return "the gift is gone"
                if self.leave_reason(s):
                    return "a leave rule"
                return unclear(s)
            why = self.mover.walk_to(lambda: spot, 1, "to the mysterious gift", stop=stop,
                                     max_route=2 * cheb(self.pos(st), spot) + LOOT_DETOUR_STEPS)
            if why:
                log(f"walk to the mysterious gift at {spot} stopped: {why}")
                self.gift_off(self.state(), spot)
                return
        if not (WL_GIFT_RIVAL and walked):
            self.human.wait("use")
        if why := unclear(self.state()):
            log(f"mysterious gift at {spot}: not opened, {why}")
            self.gift_off(self.state(), spot)
            return
        mark = len(self.link.events)
        self.link.act(actions.dclick(serial_of(k)))
        me = self.me(self.state())
        self.wait_for(lambda s: k not in s["world"]["items"], 2.0)
        time.sleep(0.5)
        heard = [e.get("text") for e in self.link.events[mark:] if e.get("ev") == "speech_heard"
                 and e.get("serial") in (None, 0, 0xFFFFFFFF, me) and not re.fullmatch(r"[-+]\d+", e.get("text") or "")]
        self.count("gifts")
        log(f"mysterious gift at {spot}: {' | '.join(heard[:3]) or 'nothing said'}")
        self.memory.job_event("hunt", "gift", {"gift": k, "at": list(spot), "graphic": it.get("graphic"),
                                               "heard": heard[:5], "trap": winterlands.GIFT_TRAP in heard},
                              **self._where(self.state()))

    # ------------------------------------------------------------ leaving / entering
    def leave_reason(self, st):
        """(why, severity) when the rules say leave now, else None: the survival rules (survival_reason), then the
        supplies running out (supplies_leave), not while the hunt goes home (hunt_home: every walk, loot and bard
        skill asks here whether to break off, and the hunt home is a hunt; the tick asks supplies_leave itself)."""
        return self.survival_reason(st) or (None if self.home_since is not None else self.supplies_leave(st))

    def supplies_leave(self, st):
        """(why, "return") when the Arcane Essence, the vet supplies or the heal potions run out (essence_leave,
        vet_leave, potion_leave: planned, the loot taken home), else None."""
        if self.args.winterlands:
            return None                  # a session is 15 minutes whatever we carry (winterlands_over)
        return self.essence_leave() or self.vet_leave(st) or self.potion_leave(st)

    def survival_reason(self, st):
        """A hostile player
        (player_threat; urgent: without --leave-recall no going back in), two or more
        attackers below --leave-multi-at, below --leave-at plus the fight spot's route
        margin (leave_margin); --pets: a pet dead, too hurt or gone (tamer.Team.leave_reason).
        --heal-in-place (a long way out, user 2026-10-13: leave less, heal in place): the
        two-attacker rule only below --leave-at too, and no route margin.
        --winterlands, in a visit: only the session's end (winterlands_over)."""
        if self.args.winterlands and self.visit is not None:
            return self.winterlands_over(st)
        me = st["world"]["self"]
        pk = self.player_threat(st)
        if pk:
            return pk, "urgent"
        if (why := self.rift_threat(st)) is not None:
            return why, "attention"
        if self.team is not None and (why := self.team.leave_reason(st)):
            return why
        if (why := self.lag_leave(st)) is not None:
            return why, "attention"
        if me.get("hits") is None:
            return None
        f, att = self.frac(me), self.attackers(st)
        if self.args.heal_in_place and f >= HEAL_IN_PLACE_FLOOR and self.heal_coming(st):
            # user 2026-10-15 (live 20261015_171928 17:53:31, out at 20/100 with a potion ready, pets left behind):
            # "Logan didn't need to run and leave there, he could have just bandaged himself and positioned a
            # little better": with a heal on its way, heal and reposition; leave when none is
            return None
        multi = min(self.args.leave_multi_at, self.leave_at) if self.args.heal_in_place else self.args.leave_multi_at
        if len(att) >= 2 and f < multi:
            return (f"{len(att)} attackers and hits {me['hits']}/{me['hits_max']} below "
                    f"{multi:.0%}"), "attention"
        if f < self.leave_at:
            out = f" (--leave-at + {self.out_steps} steps out)" if self.leave_at != self.args.leave_at else ""
            return f"hits {me['hits']}/{me['hits_max']} below {self.leave_at:.0%}{out}", "attention"
        return None

    def essence_rate(self) -> float:
        """Arcane Essence a kill: the run's own (the drops between consecutive home readings over the kills between,
        pooled), else the last runs' here (essence_kept), else ESSENCE_PER_KILL."""
        drop, kills = self.essence_drop
        return drop / kills if kills and drop > 0 else self.essence_kept or ESSENCE_PER_KILL

    def essence_place(self) -> str:
        """Where the essence goes, for the rate kept between runs: the rune in, or the Winterlands."""
        return "winterlands" if self.args.winterlands else self.args.enter_rune or ""

    def essence_recall(self):
        """The last runs' essence a kill at this place, from the store (`essence` events), into `essence_kept`; read once
        a run."""
        if self.essence_kept is not None or ESSENCE_TRIPS <= 1:
            return
        used = kills = 0
        for e in reversed(self.memory.job_events("hunt", time.time() - ESSENCE_KEPT_S,
                                                 char_serial=self.memory.char_serial, kinds=("essence",))):
            d = e["data"]
            if d.get("place") == self.essence_place() and kills < ESSENCE_KEPT_KILLS:
                used, kills = used + d.get("used", 0), kills + d.get("kills", 0)
        self.essence_kept = used / kills if kills and used > 0 else 0.0

    def essence_reading(self, have: int):
        """A home reading of the Aspect Mastery menu (check_aspect): the drop since the last one goes into the rate (a
        rise, essence bought or added, doesn't), and the projection starts again from it."""
        k = self.totals["kills"]
        if self.essence is not None and (kills := k - self.essence["kills"]) > 0 \
                and (drop := self.essence["have"] - have) > 0:
            self.essence_drop[0] += drop
            self.essence_drop[1] += kills
            if ESSENCE_TRIPS > 1:
                self.memory.job_event("hunt", "essence", {"place": self.essence_place(), "used": drop, "kills": kills,
                                                          "have": have})
        self.essence, self.essence_reverted = {"have": have, "kills": k}, False

    def essence_leave(self):
        """--armor-aspect: (why, "return") when the projected Arcane Essence (the home reading - essence_rate x the
        kills since) is under ESSENCE_LEAVE_KILLS kills' worth, or the server's revert line was heard; one
        low_supplies juncture (item `arcane essence`) a visit. Live hunt-20261105-185811-1dd8 went in at 20 and ran
        dry mid-visit (the 0 reverts the aspect: aspects.armor_check)."""
        if not self.args.armor_aspect or self.essence is None:
            return None
        have, kills, rate = self.essence["have"], self.totals["kills"] - self.essence["kills"], self.essence_rate()
        proj = have - rate * kills
        if self.essence_reverted:
            why = f"the aspect reverted, no Arcane Essence left ({have} at home, {kills} kills since)"
        elif proj < ESSENCE_LEAVE_KILLS * rate:
            why = (f"Arcane Essence about {max(proj, 0):.0f} left ({have} at home - {rate:.1f} x {kills} kills), "
                   f"under {ESSENCE_LEAVE_KILLS} kills' worth ({ESSENCE_LEAVE_KILLS * rate:.0f})")
        else:
            return None
        if not self.essence_posted:
            self.essence_posted = True
            self.memory.juncture("hunt", "low_supplies", f"Leaving the hunt: {why}", "attention",
                                 {"item": "arcane essence", "have": have, "projected": round(proj, 1),
                                  "rate": round(rate, 2), "kills": kills, "reverted": self.essence_reverted})
            log(f"low supplies: {why}")
        return why, "return"

    def vet_count(self, st) -> int:
        """Veterinary supplies in the pack, every stack at any bag depth."""
        return sum(it.get("amount") or 1
                   for _, it in healing.in_pack(st["world"], self.me(st), tamer.VET_SUPPLIES_GRAPHIC))

    def vet_rate(self) -> float:
        """Vet supplies used a kill: the run's own (every use, the rests' included) from VET_RATE_KILLS kills on, else
        VET_PER_KILL."""
        k = self.totals["kills"]
        return self.totals.get("vet", 0) / k if k >= VET_RATE_KILLS else VET_PER_KILL

    def vet_leave(self, st):
        """--pets: (why, "return") when the vet supplies in the pack are under VET_LEAVE_KILLS kills' worth at vet_rate;
        one low_supplies juncture (item `veterinary supplies`) a visit. Live hunt-20261208-175504-fd50 hunted Tidal
        Tomb 2 on with none left (18:55:00, "No veterinary supplies left")."""
        if self.team is None:
            return None
        have, rate = self.vet_count(st), self.vet_rate()
        floor = VET_LEAVE_KILLS * rate
        if have >= floor:
            return None
        why = f"vet supplies {have} left, under {VET_LEAVE_KILLS} kills' worth ({floor:.0f} at {rate:.2f} a kill)"
        if not self.vet_posted:
            self.vet_posted = True
            self.memory.juncture("hunt", "low_supplies", f"Leaving the hunt: {why}", "attention",
                                 {"item": "veterinary supplies", "have": have, "rate": round(rate, 2)})
            log(f"low supplies: {why}")
        return why, "return"

    def potion_count(self, st) -> int:
        """Heal potions (healing.HEAL_POTION_GRAPHIC) in the pack, every stack at any bag depth."""
        return sum(it.get("amount") or 1
                   for _, it in healing.in_pack(st["world"], self.me(st), healing.HEAL_POTION_GRAPHIC))

    def potion_rate(self) -> float:
        """Heal potions drunk a kill: the run's own from VET_RATE_KILLS kills on, else POTION_PER_KILL. The tally's
        `potions` counts Total Refresh drinks too: the rate errs high, the leave early."""
        k = self.totals["kills"]
        return self.totals.get("potions", 0) / k if k >= VET_RATE_KILLS else POTION_PER_KILL

    def potion_floor(self) -> float:
        return max(POTION_FLOOR, VET_LEAVE_KILLS * self.potion_rate())

    def potion_leave(self, st):
        """(why, "return") when the heal potions in the pack are under potion_floor; one low_supplies juncture (item
        `heal potions`) a visit. XP farming's long visits run them down (user 2026-12-12: "of course it needs to go home
        to resupply once it runs low")."""
        if not self.args.carry_heal:
            return None           # only with a top-up (XP farming): the loadout's 45 outlast a gold visit
        have, floor = self.potion_count(st), self.potion_floor()
        if have >= floor:
            return None
        why = f"heal potions {have} left, under {floor:.0f}"
        if not self.potion_posted:
            self.potion_posted = True
            self.memory.juncture("hunt", "low_supplies", f"Leaving the hunt: {why}", "attention",
                                 {"item": "heal potions", "have": have, "rate": round(self.potion_rate(), 3)})
            log(f"low supplies: {why}")
        return why, "return"

    def heal_coming(self, st) -> bool:
        """--heal-in-place: a heal potion ready within HEAL_SOON_S, or (--pets) a vet channel running or one
        that can start now, supplies in the pack (its finish heals us too: live 20261015_171928 19:49:47 the
        two-attacker leave at 37/100 went 1 s before the vet channel that took him to 100 on the way out)."""
        world = st["world"]
        if healing.heal_potions(world, self.me(st)):
            due = (self.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic()
            if due <= HEAL_SOON_S:
                return True
        if self.team is None:
            return False
        return time.monotonic() < self.team.vet_busy_until \
            or bool(healing.in_pack(world, self.me(st), tamer.VET_SUPPLIES_GRAPHIC))

    def leave_called_off(self, st, severity) -> str | None:
        """On the way out after a hurt leave (severity attention): why to call it off, Logan back at
        --heal-at with no leave rule firing any more (user 2026-10-15, live 20261015_171928 18:57:20-40:
        out at 8/100, healed on the run to 98 by the gate, and then he waited there for the pets in a
        banshee's sight: "There's no point in running to the gate when he's fully healed")."""
        me = st["world"]["self"]
        if self.left_level:
            return None     # off the hunt level by --leave-via: on to the gate (sim 2026-10-25: else the hunt went on a level up)
        if self.wipe_regroup is not None and self.wipe_regroup["over"] is not None \
                and self.wipe_regroup["nd"].get("falls", 0) >= tamer.WIPE_FALLBACK_LEGS:
            return None     # a losing fight's leave after its fall backs (Team.wipe_fallback): the group may be out of
            #                 view now, the fight is still lost (sim 2026-12-22, Time 1: 'healed to 100/100; back to the
            #                 pets', the leave again, a loop to the run's timeout)
        if severity != "attention" or me.get("hits") is None or self.frac(me) < self.args.heal_at:
            return None
        return None if self.leave_reason(st) else f"healed to {me['hits']}/{me['hits_max']}"

    def leave(self, st, why, severity) -> str | None:
        """War mode off, back to the spot (running, Mover urgent, when it's a survival
        leave from a separate fight spot), the step onto the exit teleporter. A
        `threat` juncture unless it's the planned end (severity info). "called off" when
        leave_called_off stopped it on the way to the moongate."""
        self.left_why = (why, severity)
        if self.args.leave_recall is not None:
            return self.leave_by_recall(st, why, severity)
        data = {"why": why, "hits": [st["world"]["self"].get("hits"), st["world"]["self"].get("hits_max")],
                "attackers": self.attackers(st), "visit": self.visit_n, "kills": self.totals["kills"],
                "route_steps": self.out_steps}
        if severity != "info":
            self.memory.juncture("hunt", "threat", f"Leaving the hunt: {why}", severity, data)
        self.memory.job_event("hunt", "leave", data, **self._where(st))
        log(f"LEAVING: {why}")
        self.count("leaves")
        self.disengage("fled" if severity != "info" else "ended")
        if self.crawl is not None:
            self.crawl.on_leave(self.pos(st), severity != "info")
        self.doing("leave", f"Leaving: {why}", self.spot)
        if self.war_mode(st, False):
            self.human.wait("hotkey")
        if self.team is not None:
            self.team.follow(severity)
        self.mover.walk_to(lambda: self.spot, 0, "to the exit", max_moves=max(250, 3 * self.out_steps),
                           urgent=severity != "info" and (self.crawl is not None or self.fight_spot != self.spot))
        self.teleport(self.args.exit_dir, "the exit")
        if self.team is not None:
            self.team.landed(self.state(), "out")
        self.end_visit(why)

    def teleport(self, d, what):
        """Step in direction d onto a teleporter (a turn first if not facing it). Some
        deny the step and then move you (the NPD exit, live 2026-09-30), others may
        confirm it and move you right after. A step refused with a mobile on the tile (on_tile) is not the
        teleporter: below full stamina (a shove needs it) a stamina potion, else up to TELE_STAM_WAIT_S for the regen,
        and the step again, TELE_SHOVES times; then TeleporterOccupied (onto fights for the tile). Live 2026-11-10
        23:01:08.83 (hunt-20261110-224149-29c6): a bottomfeeder on Tidal Tomb's (6718, 1984) and Logan at 24/25; "no
        teleport after 3 steps", and the escape's two more tries of it, while it gripped and fed on him (docs/NOTES.md
        "Tidal Tomb: dead at the teleporter down, gripped"). A hold (a grip, a net) with nothing on the tile: waited
        out, the step again."""
        tries = shoves = holds = 0
        again = False
        while tries < TELEPORT_TRIES:
            here = tuple(self.pos(self.link.state())[:2])
            on_it = self.on_tile(self.link.state(), nav.step(here, d))
            self.mover.pace(True)
            out = self.mover.step(d, run=True)
            if out == "moved":
                st = self.link.state()
                here = tuple(self.pos(st)[:2])
                # a one-way tile (a seed's rule: Shadowspire's and Mount Petram's strips) never fires on the step onto
                # it, only on the move from it: no TELEPORT_WAIT_S for a teleport that doesn't come (below)
                if (again or self.mover.one_way(st["world"]["self"].get("map")).get(here) is None) \
                        and self.link.wait(lambda s: cheb(self.pos(s), here) > 1, TELEPORT_WAIT_S) is not None:
                    out = "teleported"
            if out == "teleported":
                log(f"{what}: teleported to {self.pos(self.link.state())[:3]}")
                return
            if out == "moved":
                st = self.link.state()
                pos = self.pos(st)
                rule = self.mover.one_way(st["world"]["self"].get("map")).get(tuple(pos[:2]))
                if rule is not None and not again:
                    # Shadowspire's strips fire on a move request from their tile, not on the step onto it (live, all
                    # 17 crossings in five captures; 2026-11-15 21:33:06 the runner stood 2 s on (5132, 2653) after
                    # the step and nothing came): the step again from it, the way it fires, at once. It waited
                    # TELEPORT_WAIT_S first until 2026-12-14: on Mount Petram's north strip that second stood in the
                    # idols' volleys and beside what followed us (sim/fight2133.py, 200 seeds: deaths 4 -> 0, runs under
                    # 50 hits 75 -> 1; docs/NOTES.md "Mount Petram: dead dashing past an amber elemental")
                    again = True
                    d = pathfind.fire_dir(rule, d)
                    log(f"{what}: on it at {tuple(pos[:3])}, no teleport on the step onto it; the move from it "
                        f"(direction {d}) fires it")
                    continue
                raise Abort(f"{what}: the step in direction {d} moved without a teleport")
            st = self.link.state()
            if out == "blocked" and on_it is not None:
                serial, name = on_it
                me = st["world"]["self"]
                stam, top = me.get("stam"), me.get("stam_max")
                if shoves < TELE_SHOVES and stam is not None and top and not self.mover.held(st):
                    shoves += 1                  # at full by now (the regen since the step), or a potion, or the wait
                    if stam >= top or self.refresh_potion() or self.link.wait(
                            lambda s: (s["world"]["self"].get("stam") or 0) >= top, TELE_STAM_WAIT_S) is not None:
                        log(f"{what}: the step refused with {name} on it at stamina {stam}/{top}; again at full "
                            f"(a shove)")
                        continue
                raise TeleporterOccupied(f"{what}: the step onto it refused with {name} 0x{serial:08X} on it (stamina "
                                         f"{me.get('stam')}/{top})", serial)
            if out == "blocked" and holds < TELEPORT_TRIES and self.mover.held(st):
                holds += 1
                self.mover.wait_held(what)
                continue
            tries += 1
        raise Abort(f"{what}: no teleport after {TELEPORT_TRIES} steps in direction {d}")

    def on_tile(self, st, tile) -> tuple[int, str] | None:
        """(serial, name) of a live mobile standing on `tile`, not us and not our pets (they never block our step:
        docs/SIM.md "Shoving and stamina"), else None."""
        me, labels = self.me(st), st["world"].get("labels") or {}
        ours = set(self.team.roster) if self.team is not None else set()
        for key, m in st["world"]["mobiles"].items():
            s = serial_of(key)
            if s != me and s not in ours and not m.get("dead") and m.get("x") is not None \
                    and (m["x"], m["y"]) == tuple(tile[:2]):
                return s, labels.get(key) or m.get("name") or key
        return None

    def onto(self, tile, label: str):
        """The step from beside the teleporter `tile` onto it (_onto). Refused with a monster on its tile
        (TeleporterOccupied): the pets at it until the tile is free (walk_in_fight's `clear`: potions, vet supplies,
        the stand-off meanwhile), back beside it and the step again, TELE_CLEAR_FIGHTS times; not with a hostile
        player in view (a red's flight stands for no fight) nor without pets, and not for a player or another's pet on
        it."""
        for n in range(TELE_CLEAR_FIGHTS + 1):
            try:
                self._onto(tile, label)
                return
            except TeleporterOccupied as e:
                st = self.state()
                mob, _ = self.live_target(st, e.serial)
                label_of = (st["world"].get("labels") or {}).get(key_of(e.serial))
                if n == TELE_CLEAR_FIGHTS or self.team is None or mob is None or mob.get("pet") \
                        or threats.identify(mob, label_of)[0] != "monster" or self.player_threat(st):
                    raise
                log(f"{e}; the pets at it, then the step again")
                self.walk_in_fight(label, clear=tuple(tile[:2]))
                path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
                near = tuple(path[-2]) if path and len(path) >= 2 else None
                if near is None:
                    raise Abort(f"{label}: no route onto it")
                self.mover.walk_to(lambda: near, 0, label, urgent=True)

    def _onto(self, tile, label: str):
        """The step from beside the teleporter `tile` onto it (teleport). A one-way one (Mover.one_way: Shadowspire's
        strips) whose step from here wouldn't fire (the walk beside it ended at another height: level 2's landing is
        over its floor, the strip under its stair): a walk aimed at it instead, which the planner ends by its firing
        step (sim 2026-11-08: "the step in direction 3 moved without a teleport" from the landing at z 33). Already on
        it: a one-way one's firing move from here, a plain one off it and back on (onto_teleporter). Live 2026-11-26
        22:38:45 (hunt-20261126-223609-9e1c) Logan stood on Mount Petram's (5571, 2879) after three moves NW that
        didn't fire, and the escape's walk "to the teleporter at 5571,2879: no route onto it" ended the run there."""
        st = self.link.state()
        here = self.pos(st)
        facet = st["world"]["self"].get("map")
        what = f"the teleporter at {tile[0]},{tile[1]}"
        rule = self.mover.one_way(facet).get(tuple(tile[:2]))
        if tuple(here[:2]) == tuple(tile[:2]):
            if rule is None:
                self.onto_teleporter(label, tuple(tile[:2]))
                return
            log(f"{label}: on {what} at {tuple(here[:3])}; the move from it fires it")
            self.teleport(pathfind.fire_dir(rule, here[3] if len(here) > 3 and here[3] is not None else 0), what)
            return
        d = nav.direction(tuple(here[:2]), tuple(tile[:2]))
        if rule is not None:
            walk = self.mover.walk_map(st)
            land = walk.can_walk(here[0], here[1], here[2], d) if walk is not None else None
            if land is None or tuple(land[:2]) != tuple(tile[:2]) or not pathfind.fires(rule, d, land[2]):
                log(f"{label}: {what} is one-way and the step from {tuple(here[:3])} wouldn't fire; by a route onto it "
                    f"the way it does")
                n0 = self.mover.teleports
                self.mover.walk_to(lambda: tuple(tile[:2]), 0, label, max_moves=ONE_WAY_MOVES)
                if self.mover.teleports > n0:
                    log(f"{what}: teleported to {self.pos(self.link.state())[:3]}")
                    return
                st = self.link.state()
                pos = self.pos(st)
                if tuple(pos[:2]) != tuple(tile[:2]):
                    raise Abort(f"{label}: no teleport onto the one-way {what}")
                # on it: the move from it fires it (pathfind.fires); teleport's step from the tile
                self.teleport(pathfind.fire_dir(rule, pos[3] if len(pos) > 3 else d), what)
                return
        self.teleport(d, what)

    # ------------------------------------------------------------ recall in, recall out
    def recall(self, book: int, rune: str | None, urgent: bool, leg: str) -> dict:
        """One recall leg with escape.escape (charges first, else the spell; a disturbed
        cast recast as soon as the server takes it): a survival leave keeps on until it
        lands or the escape budget is spent, a planned leg tries 3 casts. A `travel` job
        event either way (leg in / home)."""
        armed = self.weapon is not None and self.worn(self.link.state(), self.weapon)
        try:
            res = escape_mod.escape(escape_mod.LinkIO(self.link), book, rune=rune, log=log,
                                    attempts=None if urgent else 3)
        except escape_mod.RecallError as e:
            res = {"ok": False, "failure": "unusable", "error": str(e), "attempts": 0, "tries": []}
        if armed and not self.cast_disarms and not self.worn(self.link.state(), self.weapon):
            # live 2026-10-03: the recall in (a tome charge, Kal Ort Por) put Shackleworth's
            # prismatic staff in the pack, like his Lightning casts
            self.cast_disarms = True
            log(f"the recall put the weapon 0x{self.weapon:08X} in the pack: no attack spell from now on")
        st = self.link.state()
        self.memory.job_event("hunt", "travel", {"leg": leg, "book": key_of(book), "want_rune": rune,
                                                 "visit": self.visit_n, **res}, **self._where(st))
        return res

    def walk_to_recall_spot(self, urgent: bool):
        self.doing("leave", f"Walking to the recall spot {self.recall_spot[0]},{self.recall_spot[1]}",
                   self.recall_spot)
        self.mover.walk_to(lambda: self.recall_spot, RECALL_SPOT_RANGE, "to the recall spot",
                           max_moves=max(250, 3 * self.out_steps), urgent=urgent)

    def recall_home(self, urgent: bool) -> dict:
        """Recall to --leave-recall's default rune from where we stand. Refused there
        (Outlands dungeons allow it only near a golden gate; escape's 'restricted', or no
        arrival): walk to --recall-spot and recall from there; once refused near here,
        walk there first. The result carries `refused` (the first try) and `walked_first`."""
        here = tuple(self.pos(self.link.state())[:2])
        walked_first = False
        if self.recall_spot is not None and cheb(here, self.recall_spot) > RECALL_SPOT_RANGE \
                and any(cheb(here, t) <= REFUSED_NEAR for t in self.refused_from):
            log(f"recall was refused near {here} before: walking to the recall spot {self.recall_spot} first")
            self.walk_to_recall_spot(urgent)
            walked_first = True
        res = self.recall(self.args.leave_recall, None, urgent, "home")
        here = tuple(self.pos(self.link.state())[:2])
        # "That location is blocked." is the rune's landing, not where we stand; from another region (the town
        # the moongate took us to) the recall spot is no walk at all (live 20261015_204514 21:06:26 at Totem:
        # "to the recall spot: no route")
        if not res["ok"] and res["failure"] not in NO_WALK_FAILURES + ("unusable", "blocked") \
                and self.recall_spot is not None and RECALL_SPOT_RANGE < cheb(here, self.recall_spot) <= RECALL_WALK_MAX:
            self.refused_from.append(here)
            log(f"recall home from {here} failed ({res['failure']}): walking to the recall spot {self.recall_spot}")
            first = res
            self.walk_to_recall_spot(urgent)
            res = self.recall(self.args.leave_recall, None, urgent, "home")
            res["refused"] = {"from": list(here), "failure": first["failure"], "attempts": first.get("attempts")}
        res["walked_first"] = walked_first
        return res

    def rope_ready_now(self, st) -> bool:
        """--rope: an Adventurer's Rope in the pack, its cooldown over and no hold on us (held_now)."""
        return bool(self.args.rope) and time.monotonic() >= self.rope_next \
            and bool(healing.in_pack(st["world"], self.me(st), ROPE_GRAPHIC)) and not self.held_now(st)

    def held_now(self, st) -> bool:
        """A hold on us: Hinder, Entangle or Paralyze (agent_link.HOLD_ICONS) before the end the server gave it, or a
        transfix (Mover.held). No rope then (user 2026-10-22: "I'm sure the 'hold' conditions don't let us rope";
        docs/NOTES.md "Hinder, Hamstring and the rope")."""
        return self.mover.held(st)

    def rope_worth(self, st) -> bool:
        """A flight's rope (rope_ready_now) only while no player is on us (player_calm); or hamstrung (user
        2026-10-22: with a walk's pace only, the rope even while they hit us); or when every hostile player is a ranged
        one (ranged_fight: next to him for the rope's second is no worse than a few tiles off)."""
        return self.rope_ready_now(st) and (self.player_calm(st) or self.hamstrung(st) or self.ranged_fight(st))

    def ranged_fight(self, st) -> bool:
        """Every hostile player the flight runs from (hostile_spots) is a ranged one (ranged_player), and there is one."""
        spots = self.hostile_spots(st)
        return bool(spots) and all(self.ranged_player(st, s) for s in spots)

    def ranged_player(self, st, serial: int) -> bool:
        """A hostile player who hurts from afar: harmful spell words from him within RANGED_WORDS_S
        (threats.harmful_spell), or, in view, a bow or crossbow in his hands (ARCHERY_GRAPHICS, or a tiledata name
        ending in "bow") or nothing in them (a caster: live 22:03 Flat Lander, a mastery chain, leather and a wizard's
        hat, three Energy Bolts and a Lightning)."""
        now = time.time()
        ev, et = self.link.events, self.link.event_t
        for i in range(len(ev) - 1, -1, -1):
            if now - et[i] > RANGED_WORDS_S:
                break
            e = ev[i]
            if e.get("ev") == "speech_heard" and serial_of(e.get("serial") or 0) == serial \
                    and threats.harmful_spell(e.get("text")):
                return True
        world = st["world"]
        if key_of(serial) not in world["mobiles"]:
            return False
        hands = [it for it in world["items"].values()
                 if it.get("layer") in (combat.LAYER_ONE_HANDED, combat.LAYER_TWO_HANDED)
                 and it.get("container") is not None and serial_of(it["container"]) == serial]
        return not hands or any(it.get("graphic") in ARCHERY_GRAPHICS or combat.item_name(it).endswith("bow")
                                for it in hands)

    def hamstrung(self, st) -> bool:
        """Hamstring (buff HAMSTRING_ICON) on us and not past the end the server gave it; without an end (no TimeSync
        yet) while our stamina is at most 1 (it sets stamina to 0 for its 3 s). The buff stays after it ends until the
        server removes it, so its presence alone isn't enough (docs/NOTES.md "Hinder, Hamstring and the rope")."""
        buffs = (st["world"].get("buffs") or {}).get(f"0x{self.me(st):08X}") or {}
        b = buffs.get(str(HAMSTRING_ICON)) or buffs.get(HAMSTRING_ICON)
        if b is None:
            return False
        if b.get("ends_t") is not None:
            return b["ends_t"] > time.time()
        stam = st["world"]["self"].get("stam")
        return stam is not None and stam <= 1

    def player_calm(self, st) -> bool:
        """No player on us: the rope's cast stands us ~1 s (user 2026-10-17: "ropes are useful for getting through
        groups of mobs or getting a lead on a red while they're not currently hitting us ... if a red is already on
        top of us its not good to just stand there and wait for the rope cast to resolve"). On us: '<name> is
        attacking you!' from a player, or a damage number over us while a red stands within spell range, in the
        last ROPE_CALM_S."""
        a = self.watch.update(st, recall_s=0.0, margin_s=0.0)
        players = [t for t in a.threats if t.player]
        names = {(t.name or "").lower() for t in players}
        hostile_sers = {t.serial for t in players if hostile_player(t)}
        red_near = any(hostile_player(t) and 0 <= t.distance <= self.watch.params.player_strike_range for t in players)
        for text in self.lines_over_us(st, ROPE_CALM_S):
            if text.endswith(ATTACKED_BY) and (text[: -len(ATTACKED_BY)].lower() in names
                                               or not text[0].islower()):   # a player, seen or not ("a shade wolf" isn't)
                return False
            if red_near and DAMAGE_TEXT.match(text):
                return False
        if red_near or hostile_sers:
            me, now = self.me(st), time.time()
            ev, et = self.link.events, self.link.event_t
            for i in range(len(ev) - 1, -1, -1):
                if now - et[i] > ROPE_CALM_S:
                    break
                e = ev[i]
                if e.get("ev") == "damage" and serial_of(e.get("serial") or 0) == me and combat.damage_amount(e):
                    if red_near or (e.get("source") and serial_of(e["source"]) in hostile_sers):
                        return False
        return True

    def lines_over_us(self, st, within_s: float) -> list[str]:
        """The overhead texts over us (speech_heard on our serial) of the last `within_s`, newest first."""
        me, now = self.me(st), time.time()
        ev, et, out = self.link.events, self.link.event_t, []
        for i in range(len(ev) - 1, -1, -1):
            if now - et[i] > within_s:
                break
            e = ev[i]
            if e.get("ev") == "speech_heard" and serial_of(e.get("serial") or 0) == me:
                out.append(e.get("text") or "")
        return out

    def hostile_in_view(self, st) -> bool:
        """A hostile player (hostile_player: a red, a known PK) in view now (note_hostiles keeps his spot too)."""
        a = self.watch.update(st, recall_s=0.0, margin_s=0.0)
        self.note_hostiles(st, a)
        return any(hostile_player(t) and t.distance >= 0 for t in a.threats)

    def hostile_spots(self, st) -> dict:
        """{serial: (x, y)} of the hostile players a flight runs from (note_hostiles): one out of view counts where
        it was last seen for RED_RECENT_S (hostile_seen)."""
        self.note_hostiles(st, self.watch.update(st, recall_s=0.0, margin_s=0.0))
        now = time.monotonic()
        for s, (_, t, _) in list(self.hostile_seen.items()):
            if now - t > RED_RECENT_S:
                del self.hostile_seen[s]
        return {s: xy for s, (xy, _, _) in self.hostile_seen.items()}

    def note_hostiles(self, st, a):
        """hostile_seen: where the red players (and known PKs) in view stand now, and players in view named in
        '<name> is attacking you!' within RED_RECENT_S. On every hostile-player check (player_threat), not only on the
        flight: live 2026-10-21 17:37:09.9 the red I Make Bodies came into view 18 tiles off, the leave fired, he
        stepped out of view at 17:37:10.9 before the flight's first look, and the flight ran up the gate's way into
        him. Every player named in such a line is a known PK from now on (mark_attackers)."""
        self.mark_attackers(a)
        players = [t for t in a.threats if t.player and t.distance >= 0]
        if not players:
            return
        named = {t[: -len(ATTACKED_BY)].lower() for t in self.lines_over_us(st, RED_RECENT_S) if t.endswith(ATTACKED_BY)} \
            if any(not hostile_player(t) for t in players) else set()
        mobs, now = st["world"]["mobiles"], time.monotonic()
        for t in players:
            if hostile_player(t) or (t.name or "").lower() in named:
                m = mobs.get(f"0x{t.serial:08X}") or {}
                if m.get("x") is not None:
                    self.hostile_seen[t.serial] = ((m["x"], m["y"]), now, t.name or f"0x{t.serial:X}")

    def mark_attackers(self, a):
        """A player named in '<name> is attacking you!' is a known PK from now on (known_pks; user 2026-11-30, after
        TAZZY and Tazo Corleone went for Logan on Tidal Tomb level 2): hostile on sight in this run and every later one,
        the lumber runner's flee list too. A monster's line ("a shade wolf is attacking you!") starts lowercase; a name
        a monster in view bears is skipped too. The serial when he's in view, else the last seen with that name
        (hostile_seen). Each such line's time goes to attacked_t (lawful_attackers: the pets may fight him back)."""
        ev, names = self.link.events, []
        for e in ev[self.pk_scan:]:
            text = e.get("text") or ""
            if e.get("ev") == "speech_heard" and text.endswith(ATTACKED_BY) and not text[0].islower():
                names.append(text[: -len(ATTACKED_BY)])
        self.pk_scan = len(ev)
        have = self.watch.params.known_pks
        for name in dict.fromkeys(names):
            key = threats.pk_key(name)
            if not key or any(not t.player and threats.pk_key(t.name) == key for t in a.threats):
                continue
            self.attacked_t[key] = time.monotonic()
            serial = next((t.serial for t in a.threats if t.player and threats.pk_key(t.name) == key), None)
            if serial is None:
                serial = next((s for s, (_, _, n) in self.hostile_seen.items() if threats.pk_key(n) == key), None)
            if key in have and (serial is None or serial in have):
                continue
            have = have | {key} | ({serial} if serial is not None else set())
            self.watch.params = replace(self.watch.params, known_pks=have)
            log(f"known PK from now on: {name} (attacked us)")
            st = self.link.last or {}
            where = self._where(st) if st.get("movement") else {}
            known_pks.mark(self.memory, name, serial, f"attacked us (hunt, visit {self.visit_n})", "runner", **where)

    def hostile_zones(self, spots: dict, st=None):
        """The Mover's danger zones (keys 'red:<serial>', RED_ZONE_R) round `spots`: a flight's routes bend round
        them (Mover.danger_cost), a moved one asks for a replan; the ones not in `spots` go. With them, given the state
        `st`, a zone of FLEE_IDLE_R round each idle monster in view (keys 'idle:<serial>'; none the crawl's zones price
        already, no --never-aggro one): the flight's routes keep off them where they can (review
        hunt-20261216-084456-552f, Ossuary 3 08:57: the flight passed 1 off an idle sand muck, which woke on him); the
        ones awake or gone go, and all of them with the flight's end ({})."""
        mv = self.mover
        for k in [k for k in mv.danger if k.startswith("red:") and int(k[4:], 16) not in spots]:
            del mv.danger[k]
        for s, xy in spots.items():
            k, old = f"red:{s:08X}", mv.danger.get(f"red:{s:08X}")
            if old is None or cheb(old[0], xy) >= 2:
                mv.danger[k] = (xy, RED_ZONE_R)
                mv.replan_requested = True
        idle = {}
        if spots and st is not None and FLEE_IDLE_R > 0:
            v = self.team.view(st) if self.team is not None else aggro.View(self, st)
            idle = {f"idle:{m['serial']:08X}": tuple(m["pos"][:2]) for m in v.mobs
                    if not m["war"] and not m["never"] and f"crawl:{m['serial']:08X}" not in mv.danger}
        for k in [k for k in mv.danger if k.startswith("idle:") and k not in idle]:
            del mv.danger[k]
        for k, xy in idle.items():
            old = mv.danger.get(k)
            if old is None or old[0] != xy:
                mv.danger[k] = (xy, FLEE_IDLE_R)
                mv.replan_requested = True

    def leave_zones(self, st):
        """A leave's walked leg, on each step (walk_in_stop, leave_by_one_gate, walk_in_rush): a zone of LEAVE_IDLE_R
        round each idle monster on it (Mover.aside), so the route swings round one it would wake beside us (P2, P6; run
        review hunt-20261224-141006-5bb5 finding 1, Tidal Tomb 3: 1-2 tiles past a giant astral zoa idle at (7157, 2195)
        in a passage 20 wide, -43 and -42 on two leaves of that run, -40 and -36 on two of the next). Never stops the
        walk. One out of view keeps its zone to the leg's end (dropped with it, the route turned back toward it: round
        in circles, 7 of 96 leaves), one awake or gone from near us loses it. And one round each awake melee monster in
        another player's fight (Team.theirs_aside). `st` None: the leg's end, all gone."""
        aside = self.mover.aside
        if st is None or LEAVE_IDLE_R <= 0:
            aside.clear()
            return
        v = self.team.view(st) if self.team is not None else aggro.View(self, st)
        idle = {m["serial"]: tuple(m["pos"][:2]) for m in v.mobs if not m["war"] and not m["never"]}
        seen = {m["serial"] for m in v.mobs}
        for s in [s for s, (xy, _) in aside.items() if not isinstance(s, str) and s not in idle
                  and (s in seen or cheb(xy, v.pos) <= LEAVE_SEEN_R)]:
            del aside[s]
        for s, xy in idle.items():
            if s not in aside or cheb(aside[s][0], xy) >= 2:
                aside[s] = (xy, LEAVE_IDLE_R)
                self.mover.replan_requested = True
        if self.team is not None:
            self.team.theirs_aside(st, v)

    def passes_hostile(self, path, spots: dict, here, aged: bool = True):
        """The serial of a hostile player the route `path` passes (comes within RED_PASS_R of, nearer than we
        stand now) and that can cut it off there (cut_step: be on one of its tiles before we are), else None. One out of
        view since `age` s may be anywhere it could have run meanwhile: RED_RUN_TPS tiles a second more (live
        17:37:10.9-13.3 I Make Bodies walked 9 tiles out of view, onto the gate's way); not `aged`: where it was last
        seen (last_seen_way). The cut-off since 2026-11-09:
        before, a route toward one counted whoever got there first (live 12:57:11, Shadowspire level 1: the rope landed
        Logan 6 steps from the crimson gate with the red Lord Crafty Pants 8 from it; "the way to (5157, 2647) passes
        them" sent the flight to the golden gate 167 steps north, and the red ran and teleported after him: dead 21 s
        later, 80 steps on)."""
        now = time.monotonic()
        for s, xy in spots.items():
            age = now - self.hostile_seen.get(s, (xy, now))[1] if aged else 0.0
            r = RED_PASS_R + int(age * RED_RUN_TPS)
            if path and len(path) > 1 and min(cheb(t, xy) for t in path[1:]) < min(cheb(here, xy), r) \
                    and self.cut_step(path, xy, age) is not None:
                return s
        return None

    def out_of_view(self, spots: dict) -> bool:
        """Every hostile player of `spots` out of view: last seen (note_hostiles, on every check) over RED_UNSEEN_S
        ago."""
        now = time.monotonic()
        return bool(spots) and all(now - self.hostile_seen.get(s, (None, now))[1] > RED_UNSEEN_S for s in spots)

    def last_seen_way(self, st, spots: dict, gates):
        """(gate, the tile beside it) of the easiest of `gates` (route steps plus the walk's danger, way_danger, as
        pick_gate weighs them) whose way passes none of `spots` where they were last seen (passes_hostile with no run
        since: a red out of view could be anywhere RED_RUN_TPS takes him, so every way passes him a few seconds on);
        None when each way does. The flight's hold far from them (flee_out) takes it while they're out of view."""
        here, view, best = tuple(self.pos(st)[:2]), None, None
        for g in gates:
            if g in self.gate_no_dest:
                continue
            path, _ = self.mover.plan(st, nav.within(g, 0), mobiles=False)
            if not path or len(path) < 2 or self.passes_hostile(path[:-1], spots, here, aged=False) is not None:
                continue
            if view is None:
                view = self.team.view(st) if self.team is not None else aggro.View(self, st)
            cost = len(path) - 1 + self.way_danger(path, view)
            if best is None or cost < best[0]:
                best = (cost, g, tuple(path[-2]))
        return None if best is None else best[1:]

    @staticmethod
    def cut_step(path, xy, age: float = 0.0) -> int | None:
        """The first step of the route `path` (path[0] where we stand) that a hostile player at `xy`, out of view for
        `age` s, can be within RED_REACH_R of before we step there, else None: his steps there the fewer of running (a
        tile for each of our steps: both 0.2 s) and a Teleport or rope (RED_JUMP_R tiles for RED_JUMP_STEPS), then
        RED_CHASE_K tiles a step beyond it (a chase's pace with more of them, live 12:57:17-26)."""
        ahead = age * RED_RUN_TPS
        for i, t in enumerate(path[1:], 1):
            d = max(0.0, cheb(t, xy) - RED_REACH_R - ahead)
            if min(d, RED_JUMP_STEPS + max(0.0, d - RED_JUMP_R) / RED_CHASE_K) < i:
                return i
        return None

    def exposed(self, path, spots: dict) -> int:
        """Steps of the route `path` (to beside a gate) from the first any of `spots` can cut off (cut_step) to its end,
        less the GATE_USE_STEPS one coming that late is on us beside the gate anyway; 0 when none can sooner."""
        now, cuts = time.monotonic(), []
        for s, xy in spots.items():
            if (i := self.cut_step(path, xy, now - self.hostile_seen.get(s, (xy, now))[1])) is not None:
                cuts.append(i)
        return max(0, len(path) - min(cuts) - GATE_USE_STEPS) if cuts else 0

    def flee_tile(self, st, spots: dict, failed=()):
        """The tile to run to from `spots`: of those the walk rules reach within FLEE_SEARCH_R in at most
        FLEE_DETOUR times their distance (no mobile on it, no known teleporter, not `failed`: walks there that
        failed), the farthest from the nearest of them (up to FLEE_FAR_R), the fewest steps on a tie; None without
        one FLEE_GAIN farther than here (cornered, or far enough already)."""
        walk = self.mover.walk_map(st)
        if walk is None or not spots:
            return None
        x, y, z = self.pos(st)[:3]

        def far(t) -> int:
            return min(FLEE_FAR_R, *(cheb(t, xy) for xy in spots.values()))
        steps = localmap.steps(walk, (x, y, los.surface_z(walk, x, y, z)), radius=FLEE_SEARCH_R)
        skip = self.mover.occupied(st) | self.mover.teleporter_tiles(st["world"]["self"].get("map")) | set(failed)
        best = max(((far(t), -n, t) for t, n in steps.items()
                    if n <= FLEE_DETOUR * cheb((x, y), t) and t not in skip), default=None)
        return best[2] if best is not None and best[0] >= far((x, y)) + FLEE_GAIN else None

    def dead_end(self, st, tile, near, spots: dict, others=()) -> bool:
        """Whether running to `tile` (flee_tile's) leaves the way to `near` (beside the gate) still passing `spots`
        (passes_hostile from there, the routes bent round them as the flight's are): every way out passes them, so
        running away only corners us (user 2026-10-22, after the 20:01:02 death in Maus 3's east wing: "Away first
        only outside dead ends"; Druidx came down the wing's only corridor and the flight ran ahead of him to its
        south-west end, 156 steps from the gate, then back toward him). `others`: the other leave gates (several
        --leave-gate): a dead end only when the way to beside each of them passes them too."""
        mv = st["movement"]
        at = {**st, "movement": {**mv, "pos": [tile[0], tile[1], tile[2] if len(tile) > 2 else mv["pos"][2],
                                               *mv["pos"][3:]]}}
        for goal in (nav.within(near, 0), *(nav.within(g, 1) for g in others)):
            path, _ = self.mover.plan(at, goal, mobiles=False)
            if path is not None and self.passes_hostile(path, spots, tuple(tile[:2])) is None:
                return False
        return True

    def sight_count(self, st, spots: dict, sight, z: int):
        """seen(t) -> how many of the hostile players at `spots` see the tile t (x, y, z): within SPELL_WORDS_RANGE,
        eye to eye (their z from the world model, else `z`; `sight`: los.sight_for's, its ground items the last
        walk_map's, so a Wall of Stone blocks it)."""
        mobs = st["world"]["mobiles"]
        eyes = [(xy[0], xy[1], ((mobs.get(key_of(s)) or {}).get("z") or z) + los.EYE) for s, xy in spots.items()]

        def seen(t) -> int:
            return sum(1 for e in eyes if cheb(e, t) <= threats.SPELL_WORDS_RANGE
                       and sight.point_blocked(e, (t[0], t[1], t[2] + los.EYE)) is None)
        return seen

    def cover_tile(self, st, spots: dict, failed=()):
        """No route to the gate in a flight (a red's Wall of Stone across the only corridor: live 2026-10-30
        23:43:31-36 Logan stood 4.7 s in three casters' spells "looking again" and died; a field across Tidal Tomb level
        2's way to the crimson gate, live 2026-11-30 16:49:59-16:50:11 with TAZZY on Logan): the tile to wait in
        meanwhile. Of the tiles the walk rules reach within FLEE_SEARCH_R in at most FLEE_DETOUR times their distance
        (no mobile on it, no known teleporter, not `failed`, none where idle monsters worth more than --pull-budget
        would wake to us): from ranged ones (ranged_fight) the one fewest of them see (sight_count), then the least
        idle monsters' weight that would wake to us there (aggro.View.wakes), then the most that would wake to him
        first on his way after us (lure_weight), then the fewest steps (the least of the way in their sight), then the
        farthest from the nearest of them; from melee ones, whose reach is their distance, the least waking to us, the
        most to him, then the farthest from the nearest of them (up to FLEE_FAR_R), the fewest steps. -> ((x, y), seen
        here, seen there, the monsters on his way there), or None when none beats here: fewer seeing it, or as many
        and fewer waking to us, or as many and more to him, or FLEE_GAIN farther."""
        walk = self.mover.walk_map(st)
        sight = los.sight_for(self.mover.walkers, st["world"]["self"].get("map")) if walk is not None else None
        if sight is None or not spots:
            return None
        x, y, z = self.pos(st)[:3]
        here = (x, y, los.surface_z(walk, x, y, z))
        ranged = self.ranged_fight(st)
        seen = self.sight_count(st, spots, sight, here[2]) if ranged else (lambda t: 0)
        zone = self.team.area_zone(st) if self.team is not None and FLIGHT_AREA else {}

        def depth(t) -> int:
            return tamer.Team.zone_depth(zone, t) if zone else 0
        v = self.team.view(st) if self.team is not None else aggro.View(self, st)
        idle = [m for m in v.mobs if not m["war"] and not m["never"]]
        foe = min(spots.values(), key=lambda p: cheb(p, here))
        budget = self.args.pull_budget

        def far(t) -> int:
            return min(FLEE_FAR_R, *(cheb(t, xy) for xy in spots.values()))

        def wake(t3) -> float:
            return sum(m["weight"] for m in idle if v.sees(m, t3, m["r"] + 1))
        skip = self.mover.occupied(st) | self.mover.teleporter_tiles(st["world"]["self"].get("map")) \
            | {tuple(t[:2]) for t in failed}
        best = None
        for t, n in localmap.steps(walk, here, radius=FLEE_SEARCH_R).items():
            if n > FLEE_DETOUR * cheb(here, t) or t in skip:
                continue
            t3 = (t[0], t[1], los.surface_z(walk, t[0], t[1], here[2]))
            w = wake(t3)
            if budget > 0 and w > budget:
                continue
            lure = self.lure_weight(v, idle, here, t3, foe)[0] if idle else 0.0
            key = (seen(t3), depth(t3), w, -lure, n, -far(t)) if ranged else (0, depth(t3), w, -lure, -far(t), n)
            if best is None or key < best[0]:
                best = (key, t3)
        if best is None:
            return None
        n0, d0, w0 = seen(here), depth(here), wake(here)
        l0 = self.lure_weight(v, idle, here, here, foe)[0] if idle else 0.0
        n1, d1, w1, l1 = best[0][0], best[0][1], best[0][2], -best[0][3]
        if n1 < n0 or (n1 == n0 and (d1 < d0 or (d1 == d0 and (w1 < w0 or (w1 == w0 and (
                l1 > l0 or far(best[1]) >= far(here) + FLEE_GAIN)))))):
            return best[1][:2], n0, n1, self.lure_weight(v, idle, here, best[1], foe)[1]
        return None

    def flight_area_step(self, st, spots: dict, failed: set) -> bool:
        """A blocked flight's stand (flee_out, cover_tile none better) in an area hit's reach (tamer.Team.area_zone):
        to the tile within FLIGHT_AREA_STEPS steps the least deep in it, then the fewest hostile players see
        (sight_count, from ranged ones), the fewest steps; none less deep: False. True when we walked."""
        if self.team is None or not FLIGHT_AREA:
            return False
        zone = self.team.area_zone(st)
        walk = self.mover.walk_map(st) if zone else None
        if walk is None:
            return False
        x, y, z = self.pos(st)[:3]
        here = (x, y, los.surface_z(walk, x, y, z))
        d0 = tamer.Team.zone_depth(zone, here)
        if not d0:
            return False
        sight = los.sight_for(self.mover.walkers, st["world"]["self"].get("map")) if spots else None
        seen = self.sight_count(st, spots, sight, here[2]) if sight is not None and self.ranged_fight(st) \
            else (lambda t: 0)
        skip = self.mover.occupied(st) | self.mover.teleporter_tiles(st["world"]["self"].get("map")) \
            | {tuple(t[:2]) for t in failed}
        best = None
        for t, n in localmap.steps(walk, here, radius=FLIGHT_AREA_STEPS).items():
            if n == 0 or n > FLIGHT_AREA_STEPS or t in skip:
                continue
            t3 = (t[0], t[1], los.surface_z(walk, t[0], t[1], here[2]))
            key = (tamer.Team.zone_depth(zone, t3), seen(t3), n)
            if best is None or key < best[0]:
                best = (key, t3)
        if best is None or best[0][0] >= d0:
            return False
        (d1, _, n), to = best
        log(f"to the moongate: blocked, {d0} into an area hit's reach here; to {to[:2]}, {n} step(s), "
            + (f"{d1} into it" if d1 else "out of it"))
        try:
            self.mover.walk_to(lambda: to[:2], 0, "out of the area hits", urgent=True,
                               max_moves=2 * FLIGHT_AREA_STEPS, max_route=2 * FLIGHT_AREA_STEPS)
        except WalkFailed as e:
            log(f"out of the area hits: {e}")
            failed.add(to[:2])
            return False
        return True

    @staticmethod
    def lure_weight(v, idle: list, here, tile, foe) -> tuple[float, list]:
        """(weight, kinds) of the idle monsters (aggro.View mobs) that a hostile player at `foe` coming after us to
        `tile` would wake on first, 'him first in its eyes' as tamer's pets-first walks put a pet there (user
        2026-11-30: "a common tactic is to try to get mobs to aggro onto the attacker and not us"): his straight way
        from `foe` to `tile` comes within its aggro range in its sight, while neither our way from `here` (straight,
        a tile of margin) nor `tile` does, and he isn't in its range already (then it would be on him, or isn't for
        him). The simulator's monsters take the nearest of us they see (sim/world.py), as the wake rules here."""
        w, kinds = 0.0, []
        for m in idle:
            mp, r = m["pos"], m["r"]
            if cheb(mp, foe) <= r or cheb(mp, tile) <= r + 1 or cheb(seg_point(here, tile, mp), mp) <= r + 1:
                continue
            c = seg_point(foe, tile, mp)
            if cheb(c, mp) <= r and v.sees(m, c, r):
                w += m["weight"]
                kinds.append(m["kind"])
        return w, kinds

    def field_cut(self, st, near):
        """The spell field (Mover.fields: a Wall of Stone too, tiledata "wall of stone" 0x4D1B) the way to `near`
        runs into with the fields taken away: what alone makes its no route (it goes: a Wall of Stone in 10 s
        [INFERENCE: RunUO's]), else None."""
        fields = self.mover.fields(st)
        if not fields:
            return None
        now = time.monotonic()
        for it in fields.values():
            self.field_seen.setdefault((it["x"], it["y"], it.get("graphic")), now)
        path, _ = self.mover.plan(st, nav.within(near, 0), mobiles=False, through_fields=True)
        on = self.mover.fields_on(path, fields) if path else []
        return on[0][1] if on else None

    def field_left(self, field) -> float:
        """Seconds the spell field `field` (field_cut's item) has yet to stand by its art's life (FIELD_LIFE_S) from
        when we first saw it (field_seen) [INFERENCE: lives by RunUO's spells; it may have been up before we saw it]."""
        key = (field["x"], field["y"], field.get("graphic"))
        life = FIELD_LIFE_S.get(field.get("graphic"), FIELD_LIFE_DEFAULT_S)
        return self.field_seen.get(key, time.monotonic()) + life - time.monotonic()

    def hob_mark(self, st=None):
        """Our Heat of Battle from now (HOB_S): an 'All Kill' at a player answered, or the pets on one (Team.kill_order
        a hostile player's serial: their hits) [INFERENCE: a follower's hit counted as ours, the longer lock]."""
        self.hob_until = max(self.hob_until, time.monotonic() + HOB_S)

    def hob_left(self, st) -> float:
        """Seconds of Heat of Battle on us yet: as we count it (hob_mark, the pets still on a player refreshing it), or
        a buff on us titled so ("The Heat of Battle flag is now a visible buff", wiki) [INFERENCE: its title and icon
        never seen on Logan]."""
        team = self.team
        if team is not None and team.kill_order is not None and team.kill_order in self.hostile_seen:
            self.hob_mark(st)
        left = self.hob_until - time.monotonic()
        for b in ((st["world"].get("buffs") or {}).get(key_of(self.me(st))) or {}).values():
            if "heat of battle" in (b.get("title") or "").lower() and not b.get("expired"):
                ends = b.get("ends_t")
                left = max(left, HOB_S if ends is None else ends - time.time())
        return max(0.0, left)

    def open_gate(self, st, gate, gates=(), choose=None):
        """(gate, the tile beside it) of another gate than `gate` whose way is open now (no spell field across it) and
        passes none of the hostile players (passes_hostile), the fewest steps of it they can cut off first (exposed),
        then the cheapest; None without one. `gates` (several --leave-gate): from gate_ways; else `choose`'s pick (the
        walk in's gold gates, gold_gate_way: no field's way) when it's another gate, clear of them and open. A field
        across this gate's way is waited out only with no such gate (flee_out's blocked): it lasts (live 2026-11-30 the
        field across Tidal Tomb level 2's way stood 17.4 s+ in view; RunUO's Energy Field ~30 s [INFERENCE]) while the
        attacker is on us."""
        if gates:
            ways = [w for w in self.gate_ways(st, self.hostile_spots(st), skip={gate})
                    if w["path"] and w["near"] is not None and not w["field"] and w["passes"] is None]
            w = min(ways, key=lambda w: (w["exposed"], w["cost"]), default=None)
            return None if w is None else (w["gate"], w["near"])
        if choose is not None and (alt := choose(st)) is not None and alt[0] != gate and alt[2] \
                and self.mover.plan(st, nav.within(alt[1], 0), mobiles=False)[0]:
            return alt[0], alt[1]
        return None

    def lawful_attackers(self, st, serial: int | None = None) -> list:
        """[(serial, name, distance, mob)], nearest first, of the hostile players (hostile_seen) in view now and in our
        sight that the pets may fight: a red (notoriety 6), or a gray (4) named in '<name> is attacking you!' within
        ATTACKER_LAWFUL_S (attacked_t: we're the lawful defenders; live TAZZY turned 1 -> 4 with his line). Never a
        blue (1), a green ally (2) nor a known PK who hasn't attacked us now. `serial`: only that one."""
        world, now, out = st["world"], time.monotonic(), []
        here = self.pos(st)
        walk = self.mover.walk_map(st)
        sight = los.sight_for(self.mover.walkers, world["self"].get("map")) if walk is not None else None
        for s, (_, t, name) in self.hostile_seen.items():
            if (serial is not None and s != serial) or now - t > RED_UNSEEN_S:
                continue
            mob = world["mobiles"].get(key_of(s)) or {}
            if mob.get("x") is None or s in self.dead:
                continue
            noto = mob.get("notoriety")
            if noto != 6 and not (noto == 4 and now - self.attacked_t.get(threats.pk_key(mob.get("name") or name), -1e9)
                                  <= ATTACKER_LAWFUL_S):
                continue
            d = cheb(here, (mob["x"], mob["y"]))
            if d > combat.VIEW_RANGE:
                continue
            if sight is not None:
                eye = (here[0], here[1], los.surface_z(walk, here[0], here[1], here[2]) + los.EYE)
                him = (mob["x"], mob["y"], los.surface_z(walk, mob["x"], mob["y"], mob.get("z") or here[2]) + los.EYE)
                if sight.point_blocked(eye, him) is not None:
                    continue
            out.append((s, mob.get("name") or name, d, mob))
        return sorted(out, key=lambda a: a[2])

    def pets_on_attacker(self, st, left: float | None = None) -> bool:
        """While the flight is blocked (flee_out): 'All Kill' at the nearest lawful attacker (lawful_attackers) in view
        and sight (user 2026-11-30: "when escape is blocked, the runner should have the pets attack the player attacking
        us and keep running from him and healing"). Not with the field across the way due to go within
        BLOCKED_KILL_LEFT_S (`left`, field_left): the order starts our Heat of Battle (hob_mark: no moongate till 30 s
        after the pets' last hit on him). Once: again only when the order is over (Team.kill_order_over: he left the
        view, then back) after tamer.KILL_AFTER_S, or BLOCKED_KILL_S after the last with no pet within 2 of him (they
        drifted back to us); never while a 'cannot be seen' answer holds (Team.kill_unseen). True when it went out."""
        team = self.team
        if team is None or (left is not None and left < BLOCKED_KILL_LEFT_S):
            return False
        team.kill_order_over(st)
        foes = self.lawful_attackers(st)
        if not foes:
            return False
        s, name, d, mob = foes[0]
        now = time.monotonic()
        since = now - team.kill_t.get(s, -1e9)
        if team.kill_order == s:
            if since < BLOCKED_KILL_S or any(cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= 2
                                             for p in team.pets(st) if not p["dead"]):
                return False
            again = "again: the pets off him"
        elif since < tamer.KILL_AFTER_S:
            return False
        else:
            again = "attacked us"
        if team.kill_unseen(st, s, now):
            return False
        log(f"the pets on {name} at {d} tiles ({again}); no moongate till {HOB_S:.0f} s after their last hit on him "
            f"(heat of battle)")
        team.all_kill(s, player=True)
        if team.kill_order == s:
            self.hob_mark(st)
        return True

    def flight_guard(self, st, spots: dict, gate):
        """A flight's every step (flee_out's stop; FLIGHT_GUARD): no hostile player tracked (`spots`, hostile_spots: the
        reds a level away after the leave's teleporter, forget_behind) and a monster on us (attackers) or coming at us
        (coming): 'All Guard Me' once and on at the flight's pace, no stop: the guarding pets meet what closes on us
        (P5, P7; walk_in_guarded's way for shooters on the walk in). Not while the pets are on an 'All Kill' (the
        blocked flight's pets_on_attacker). A hostile player tracked again: 'All Follow Me' (flight_guard_end; a guard
        would put the pets on him, the heat of battle locks the gates). Run review hunt-20261219-133617-976d finding
        1: live 2026-12-19 13:51:11-24 across Tidal Tomb level 2 from a red a level up, the pets on follow 1-3 behind
        Logan, an ironscale grouper and an ocean bedrock took him first: 17, 35, 19, 32. The guard ends ('All Follow Me',
        so they come along and through the gate) FLIGHT_GUARD_CALM_S after the last monster on us or coming, and within
        FLIGHT_FOLLOW_R of the `gate`, and before a live pet is out of a command's reach (FLIGHT_GUARD_LEASH): on guard
        they stayed on their fight while Logan went through, 'All Follow Me' from 17 tiles unheard (simulator). No rope
        while it holds (flee_out): a jump leaves the pets behind; flight_regroup waits for them beside the gate."""
        if not FLIGHT_GUARD or self.team is None:
            return
        if spots:
            self.flight_guard_end("a hostile player tracked again")
            return
        if self.team.kill_order is not None:
            return
        near_gate = cheb(self.pos(st), gate) <= FLIGHT_FOLLOW_R
        on = self.attackers(st)
        who = f"{on[0]['name'] or 'a monster'} on us" if on else self.coming(st)
        now = time.monotonic()
        if self.flight_guarded:
            far = [p for p in self.team.pets(st) if not p["dead"] and p["dist"] > FLIGHT_GUARD_LEASH]
            if who is not None:
                self.flight_guard_t = now
            elif now - self.flight_guard_t > FLIGHT_GUARD_CALM_S:
                self.flight_guard_end(f"nothing on us or coming for {FLIGHT_GUARD_CALM_S:.0f} s")
            if self.flight_guarded and far:
                self.flight_guard_end(f"{far[0]['name']} {far[0]['dist']} tiles off")
            if self.flight_guarded and near_gate:
                self.flight_guard_end(f"{FLIGHT_FOLLOW_R} or fewer tiles from the gate")
            return
        if who is None or near_gate:
            return
        self.flight_guarded, self.flight_guard_t, self.flight_guard_used = True, now, True
        log(f"to the moongate: {who}, no hostile player tracked; the pets guard, walking on")
        self.doing("leave", "Something on us on the way out: the pets guard, walking on")
        self.count("flight_guards")
        self.team.guard_t = -1e9
        self.team.guard()

    def flight_guard_end(self, why: str):
        """flight_guard's guard over (`why`): 'All Follow Me' so the pets come along (and through the gate)."""
        if not self.flight_guarded:
            return
        self.flight_guarded = False
        if self.team is not None and not self.team.on_follow:
            log(f"to the moongate: {why}; 'All Follow Me'")
            self.team.follow("urgent", wait=False)

    def flight_regroup(self, gate, label: str = "to the moongate"):
        """Beside the gate after a flight with a pet not beside it: up to FLIGHT_REGROUP_S for every pet within
        tamer.FOLLOW_R of it (Team.together), on 'All Follow Me' (said again to one now within its reach), while no
        hostile player is in view, none is on us and no monster is either; then the gate, the pets in view coming
        through. Beside the gate the way out is one step: a hostile player seen at the edge of view is 18 tiles off.
        Until 2026-12-21 only after a flight that guarded on the way, and a remembered hostile player out of view cut it
        short: live 10:33:54 (hunt-20261221-095202-332d, Aegis Keep 3) Lews Asmadi attacked, the flight with a rope
        jump left FlUOrencePugh behind, the PK out of view 70 tiles back, and the run ended for the lost pet.
        Beside a --leave-via teleporter on a flight's walk (walk_in_rush, `label` its leg) too: live 09:43:48
        (hunt-20261222-091902-e773, TT 3) the losing fight's leave stepped onto 7161,2221 with no look back and
        FlUOrencePugh stayed on level 3."""
        if self.team is None:
            return
        guarded, self.flight_guard_used = self.flight_guard_used, False
        st = self.link.state()
        if self.team.together(st, at=gate[:2]):
            return
        log(f"{label}: {'the pets guarded on the way, ' if guarded else ''}no hostile player in view; up to "
            f"{FLIGHT_REGROUP_S:.0f} s for them beside it ({self.pets_lagging(st) or 'not all beside it'})")
        self.doing("leave", "Waiting a moment for the pets at the gate")
        end, said = time.monotonic() + FLIGHT_REGROUP_S, False
        why = f"not all beside it after {FLIGHT_REGROUP_S:.0f} s"
        while time.monotonic() < end:
            st = self.state()
            if self.team.together(st, at=gate[:2]):
                why = None
                break
            if self.hostile_in_view(st) or not self.player_calm(st):
                why = "a hostile player"
                break
            if self.attackers(st):
                why = "something on us"
                break
            if not said and not self.team.on_follow and all(
                    p["dist"] <= tamer.COMMAND_R for p in self.team.pets(st) if not p["dead"]):
                said = True
                self.team.follow("urgent", wait=False)
            time.sleep(POLL_S)
        log(f"{label}: the pets beside it" if why is None else f"{label}: {why}; through, the pets in view follow")

    def flee_hold(self, seconds: float):
        """A flight's stand of `seconds` (flee_out's looks again) that reads the state every 0.1 s, so the guards run
        meanwhile (check_guards: drink_on_the_move's potion, drink_on_the_run's vet supplies), not a blind sleep."""
        end = time.monotonic() + seconds
        while (left := end - time.monotonic()) > 0:
            time.sleep(min(0.1, left))
            self.state()

    def rope_jump(self, goal, spots: dict | None = None, off_route: bool = True) -> bool:
        """One Adventurer's Rope jump toward `goal` (Logan's escapes: '[Rope', then the ground target;
        jumps of 7-10 tiles, an 11-tile target refused): the farthest tile of the route there within ROPE_R
        that is in sight, 4 or more tiles off, its z walked along the route (a ledge's z beside it would
        strand us). From hostile players (`spots`, hostile_spots) only a landing farther from every one of them
        than we stand: none on the route, with `off_route` the one of the tiles we could walk to within ROPE_R farthest
        from the nearest of them (live 2026-10-21 10:35:06: the route to the gate ran past two reds and the rope landed
        Logan beside one of them; flee_out passes `off_route` only when they can cut the way off: in the 2026-11-09
        race test a rope off the route jumped away from a gate 6 steps off and left its way theirs to cut off). The
        cursor answered with Esc when a player turned on us meanwhile (player_calm;
        live 10:35:06.07 "Ticket Tongje is attacking you!" between the cursor and our target). True when we
        landed. Knowledge #13325: a Teleport by the spell's rules, 5 s cooldown from the use; followers on Follow
        come along (#5141)."""
        st = self.link.state()
        if not self.rope_ready_now(st):
            return False
        self.rope_next = time.monotonic() + ROPE_RETRY_S
        path, walk = self.mover.plan(st, nav.within(goal, 0), mobiles=False)
        sight = los.sight_for(self.mover.walkers, st["world"]["self"].get("map")) if walk is not None else None
        if sight is None or not (path or spots):
            return False
        # in our sight as a ground target is checked: from our eye (z from the map's surface where we stand, not the
        # world model's z, which lags) to the tile's ground (as the "All Patrol" clicks: 8 of 8 agreed with the
        # server). Live 2026-10-19 10:29:20.6: (5208, 698) from (5207, 689), eye to eye clear by a stale z, "Target
        # cannot be seen." (500237): ~1 s standing (hindered) 2 tiles from the red Malito
        x0, y0, zw = self.pos(st)[:3]
        pos = (x0, y0, los.surface_z(walk, x0, y0, zw))
        eye = (x0, y0, pos[2] + los.EYE)
        occupied = self.mover.occupied(st)      # live 13:40:52.9 "That location is blocked." (a summon on it)
        spots = spots or {}
        tele = self.mover.teleporter_tiles(st["world"]["self"].get("map"))   # never onto one (the Mover's walls too)
        # every one of them ranged (ranged_fight; user 2026-10-22): a landing beside one is no worse than a few tiles
        # off, so out of their sight first, then along the way, then the farthest from them
        ranged = bool(spots) and self.ranged_fight(st)
        # no landing an idle monster sees within its aggro range, none within ROPE_AWAKE_R of an awake one (review
        # hunt-20261216-084456-552f, Ossuary 3 08:57:42: the off-route rope landed 2 off an idle fiery leaper, which
        # woke with a cave bat; a landing is a stand among them for the rope's cooldown)
        v = self.team.view(st) if self.team is not None else aggro.View(self, st)
        idle = [m for m in v.mobs if not m["war"]]
        awake = [m["pos"] for m in v.mobs if m["war"]]
        # the awake ones that close on a landing within the rope's cooldown: melee (not shy), no fight elsewhere
        closing = [m["pos"] for m in v.mobs if m["war"] and not m["shy"] and ROPE_AWAKE_CLOSE_R > 0
                   and (self.team is None or not self.team.elsewhere(st, st["world"]["mobiles"].get(
                       key_of(m["serial"])) or {}, m["serial"]))]

        def quiet(t) -> bool:
            return not ROPE_CLEAR or (not any(cheb(xy, t) <= ROPE_AWAKE_R for xy in awake)
                                      and not any(cheb(xy, t) <= ROPE_AWAKE_CLOSE_R and cheb(xy, t) < cheb(pos, xy)
                                                  for xy in closing)
                                      and not any(v.sees(m, t, m["r"]) for m in idle))

        def ok(t) -> bool:
            # from melee ones: no landing nearer to one than we stand unless it stays out of his spell range (a route
            # round them at a distance is clear; until 2026-11-02 the rope then found no landing on it and jumped back
            # into the dead end: test_sim test_red_out_of_view with the turn-aware planner); a landing a click names
            # (tamer.ground_at: the floor static over the land, as the client names it; live 2026-11-09 12:23:33-53 four
            # ropes at graphic 0 on Shadowspire level 1, its land at -75 under the floor, each refused 500237)
            return cheb(pos, t) >= 4 and sight.point_blocked(eye, t) is None and t[:2] not in occupied \
                and t[:2] not in self.rope_refused and t[:2] not in tele \
                and (ranged or all(cheb(t, xy) > min(cheb(pos, xy), RED_PASS_R) for xy in spots.values())) \
                and tamer.ground_at(walk, *t[:3]) is not None and quiet(t)
        best, cur, on_route = None, pos, []
        for t in path[1:] if path else ():
            if cheb(pos, t) > ROPE_R:
                break
            cur = walk.can_walk(cur[0], cur[1], cur[2], nav.direction(cur[:2], t[:2]))
            if cur is None or cur[:2] != tuple(t[:2]):
                break
            if ok(cur):
                best = cur
                on_route.append(cur)
        hidden = ""
        if ranged:
            seen_by = self.sight_count(st, spots, sight, pos[2])
            # along the way only, the least seen first: ranking every tile in reach "out of their sight first" landed
            # Logan back in the dead end and behind them (sim/fight2001.py: 7 of 24 dead that way, 0 without ranged ropes)
            best = min(enumerate(on_route), default=(0, None), key=lambda it: (seen_by(it[1]), -it[0]))[1]
        elif best is None and spots and off_route \
                and (not ROPE_CLEAR or not path or self.passes_hostile(path, spots, pos[:2]) is not None):
            # off the route only while it passes them: a way they don't pass is the one to rope along (the same review:
            # the off-route landing was 9 tiles farther from the gate, and the walk came back past the red)
            steps = localmap.steps(walk, pos, radius=ROPE_R)
            cands = [(t[0], t[1], los.surface_z(walk, t[0], t[1], pos[2])) for t, n in steps.items()
                     if n <= FLEE_DETOUR * cheb(pos, t)]
            best = max((t for t in cands if ok(t)), default=None,
                       key=lambda t: (min(cheb(t, xy) for xy in spots.values()), -cheb(t, goal)))
        if best is None:
            if spots:
                log("rope: no landing in reach " + ("in sight" if ranged else "farther from the hostile player(s)"))
            return False
        if ranged:
            n = seen_by(best)
            hidden = (", out of their sight" if n == 0 else f", in sight of {n}") + " (ranged)"
        # in combat with a player when the rope goes out: its 2-minute cooldown starts (ROPE_COMBAT_COOLDOWN_S)
        fighting = any(t.endswith(ATTACKED_BY) and not t[0].islower()
                       for t in self.lines_over_us(st, ROPE_COMBAT_AFTER_S))
        mark = len(self.link.events)
        self.link.act(actions.say_ascii("[Rope"))

        def combat_wait():
            return next((m for e in self.link.events[mark:] if e.get("ev") == "speech_heard"
                         and (m := ROPE_COMBAT_RE.search(e.get("text") or ""))), None)
        # an item use just before (a potion, the vet supplies) makes it "You must wait to perform another action."
        # (500119): no cursor comes; live 2026-10-18 21:14:26.1-27.1 the flight stood the whole ROPE_WAIT_S for it
        if self.link.wait(lambda s: combat_wait() is not None
                          or any(e.get("ev") == "target" or (e.get("ev") == "cliloc"
                                                             and e.get("cliloc") == tamer.CLILOC_ACTION_WAIT)
                                 for e in self.link.events[mark:]), ROPE_WAIT_S) is None \
                or not (self.link.state()["world"].get("target") or {}).get("active"):
            if (m := combat_wait()) is not None:
                left = 60 * int(m.group(1) or 0) + int(m.group(2) or 0)
                self.rope_next = time.monotonic() + left
                log(f"rope: its combat cooldown, {left} s left (\"{m.group(0)}\")")
                return False
            log("rope: no target cursor")
            return False
        cur = self.link.state()["world"]["target"]
        self.human.wait("hotkey_aim")
        if self.pk_flight and not self.player_calm(self.link.state()) and not self.hamstrung(self.link.state()) \
                and not ranged:
            self.cancel(cur)
            log("rope: a player turned on us before the target went out: cursor cancelled (Esc), running on")
            return False
        gz, graphic = tamer.ground_at(walk, *best[:3])
        self.link.act(actions.target_xyz(cur["cursor_id"], best[0], best[1], gz, graphic, cur.get("cursor_type") or 0))
        mark = len(self.link.events)
        landed = self.link.wait(lambda s: cheb(s["movement"]["pos"], best) <= 1
                                or any(e.get("ev") == "cliloc" and e.get("cliloc") in ROPE_REFUSED
                                       for e in self.link.events[mark:]), ROPE_WAIT_S) is not None \
            and cheb(self.pos(self.link.state()), best) <= 1
        refused = next((e.get("cliloc") for e in self.link.events[mark:]
                        if e.get("ev") == "cliloc" and e.get("cliloc") in ROPE_REFUSED), None)
        if refused is not None:
            # never that landing again this run (live 10:29:07.6 (5227, 653, 22), the top of a stack of statics:
            # "That location is blocked." with no mobile or item on it [INFERENCE: the server's fit check there])
            self.rope_refused.add(tuple(best[:2]))
        self.rope_next = time.monotonic() + (ROPE_COMBAT_COOLDOWN_S if fighting and landed else ROPE_COOLDOWN_S)
        self.count("ropes" if landed else "rope_misses")
        away = ""
        if spots:
            away = (f", {min(cheb(pos, xy) for xy in spots.values())} -> "
                    f"{min(cheb(best, xy) for xy in spots.values())} tiles from the nearest hostile player{hidden}")
        log(f"rope to {best[:2]} ({cheb(pos, best)} tiles{away}): " + ("landed" if landed else
                                                                       f"no jump (cliloc {refused})" if refused else
                                                                       "no jump")
            + (f"; in combat with a player: the next not for {ROPE_COMBAT_COOLDOWN_S:.0f} s" if fighting and landed
               else ""))
        return landed

    def gate_ways(self, st, spots: dict | None = None, skip=(), seen=()) -> list[dict]:
        """Each --leave-gate's way from where we stand (none `skip`ped, none whose menu lacked --gate-dest), in the order
        given: {gate, path (None: no route), near (the tile beside it the walk goes to; None standing on it), steps,
        danger (way_danger, in steps), cost (steps + danger), field (a route only through a spell field), passes (a
        hostile player of `spots` it passes and can cut it off at, passes_hostile, else None), exposed (its steps from
        the first any of them can cut off, exposed: 0 when none can), via}. A gate on another level (no route from here)
        with --leave-via and this leave still on the hunt level: its way runs onto the --leave-via teleporter still
        ahead (teleporter_route): `path` to that tile, `via` its index, `near` None, its steps plus the gate level's
        (off_level_steps); the danger, passes and exposed of the leg on this level only (Maus 2: its own crimson gate
        in the west complex, or on down through (5522, 637) to Maus 3's). `seen`: idle monsters (aggro.View's) out of
        view now, priced where they were last seen as those in view are (gate_switch)."""
        here = tuple(self.pos(st)[:2])
        view, out, via = None, [], None
        for g in self.leave_gates:
            if g in skip or g in self.gate_no_dest:
                continue
            path, _ = self.mover.plan(st, nav.within(g, 0), mobiles=False)
            field = not path
            if field:
                path, _ = self.mover.plan(st, nav.within(g, 0), mobiles=False, through_fields=True)
            k, off = None, 0
            if not path and self.args.leave_via and not self.left_level:
                if via is None:
                    via = self.teleporter_route(st, [tuple(t) for t in self.args.leave_via]) or False
                if via:
                    (k, path), field, off = via, False, self.off_level_steps(st, g) or 0
            if not path:
                out.append({"gate": g, "path": None})
                continue
            if view is None:
                view = self.team.view(st) if self.team is not None else aggro.View(self, st)
            danger = self.way_danger(path, view, seen)
            way = path[:-1] if len(path) >= 2 and k is None else path   # to beside it: the step onto it takes us through
            steps = len(path) - 1 + off
            out.append({"gate": g, "path": path, "near": tuple(path[-2]) if len(path) >= 2 and k is None else None,
                        "steps": steps, "danger": danger, "cost": steps + danger, "field": field,
                        "passes": self.passes_hostile(way, spots, here) if spots else None,
                        "exposed": self.exposed(way, spots) if spots else 0, "via": k})
        return out

    def off_level_steps(self, st, gate) -> int | None:
        """Route steps by the map on the gate's level from the last --leave-via teleporter's known arrival (the store's
        teleporters) to `gate`, once per gate (Maus 3's crimson gate from the stairs' foot (5199, 737): 37). None: no
        arrival known, no map or no route."""
        if gate in self.off_steps:
            return self.off_steps[gate]
        n = None
        facet = st["world"]["self"].get("map")
        tiles = [tuple(t) for t in self.args.leave_via or []]
        dest = self.memory.teleporters(facet).get(tiles[-1][:2]) if tiles else None
        walk = self.mover.walk_map(st) if dest is not None and None not in dest[1:4] else None
        if walk is not None:
            path = pathfind.plan(walk, dest[1:4], nav.within(gate, 0),
                                 occupied=self.mover.teleporter_walls(facet) - {tuple(gate)})
            n = len(path) - 1 if path else None
        self.off_steps[gate] = n
        return n

    def way_danger(self, path, view, seen=()) -> float:
        """The walk's danger on the route `path` in steps (gate_ways): what the Mover's soft zones add to its tiles
        (Mover.danger_cost, the planner's own weights: a red's zone, an awake shooter's reach and an avoided monster's
        from the crawl, a spray's tiles, --crawl-avoid boxes), and for each monster in view (aggro.View, not
        --never-aggro, none the crawl's zones price already) whose aggro range takes in a tile of it in its sight,
        GATE_AWAKE_COST when awake, GATE_IDLE_COST (a unit of its weight) when idle; so is each of `seen`, out of view."""
        mv, tiles = self.mover, path[1:]
        cost = sum(mv.danger_cost(t) - 1.0 for t in tiles) if mv.danger or mv.danger_tiles or mv.avoid else 0.0
        for m in (*view.mobs, *seen):
            if m["never"] or f"crawl:{m['serial']:08X}" in mv.danger:
                continue
            if self.on_way(m, tiles, view):
                cost += GATE_AWAKE_COST if m["war"] else GATE_IDLE_COST * (m["weight"] if GATE_IDLE_WEIGHTED else 1.0)
        return round(cost, 1)

    @staticmethod
    def on_way(m, tiles, view) -> bool:
        """Whether monster `m` (aggro.View's) takes in a tile of `tiles` in its aggro range and sight."""
        r = m["r"]
        return any(cheb(m["pos"], t) <= r and view.sees(m, t, r) for t in tiles)

    def pick_gate(self, st, spots: dict | None = None, skip=()) -> tuple[dict | None, str]:
        """The easiest of several --leave-gate from where we stand (gate_ways; user 2026-10-31: "if its time to leave it
        could leave by the easiest gate to get to"): first one whose way passes none of `spots` (the hostile players a
        flight runs from), then the fewest steps of it any of them can cut off (exposed; since 2026-11-09: a red who
        chases is on the long way before the end, live 12:57 on Shadowspire level 1), then one not only through a spell
        field, then the least cost (route steps plus the walk's danger). -> (its way, or None when none has a route; the
        choice for the log, 'the easiest of 3 (34 steps; (6652, 2095) 96, (6642, 2062) 71 cut off 40 before it)')."""
        return self.gate_pick(self.gate_ways(st, spots, skip))

    def gate_pick(self, ways: list[dict]) -> tuple[dict | None, str]:
        """pick_gate's choice from gate_ways' `ways`."""
        go = [w for w in ways if w["path"]]

        def said(w, unit=""):
            if not w["path"]:
                return "no route"
            return (f"{w['steps']}{unit}" + (f" +{w['danger']:g} danger" if w["danger"] else "")
                    + (" past them" if w["passes"] is not None else "")
                    + (f" cut off {w['exposed']} before it" if w.get("exposed") else "")
                    + (" through a field" if w["field"] else ""))
        if not go:
            return None, f"no route to any of {len(ways)} ({', '.join(str(w['gate']) for w in ways)})"
        best = min(go, key=lambda w: (w["exposed"], w["passes"] is not None, w["field"], w["cost"]))
        others = ", ".join(f"{w['gate']} {said(w)}" for w in ways if w is not best)
        return best, f"the easiest of {len(ways)} ({said(best, ' steps')}" + (f"; {others})" if others else ")")

    def gate_switch(self, st, cur: dict, known: dict) -> str | None:
        """leave_fought's turn to another --leave-gate (GATE_SWITCH): an idle monster in view not in `known` (serial ->
        aggro.View's monster: the ones seen idle since the leave's pick, where last seen; each new one added, one seen
        awake dropped) whose aggro range and sight take in a tile of the walk's route ahead (Mover.route) prices the
        gates again from here (gate_ways, the ones of `known` out of view now where they were last seen), and when
        another one's way costs GATE_SWITCH_STEPS less than the rest of this one's, `cur` (gate, near, switches) turns
        to it. -> the walk's stop ('to the moongate at (x, y) instead'), else None. Live 2026-12-18 19:37:00-07
        (hunt-20261218-193328-f9ed, Time Dungeon level 1): from (7379, 1253) the 81-step walk to (7354, 1212) went up the
        corridor past the idle earth elemental at (7393, 1221) by the platform's only approach, out of view at the
        leave's start; it woke on Logan with an air elemental awake beside it, 40/100 when the user took over."""
        if cur["switches"] >= GATE_SWITCH_MAX:
            return None
        v = self.team.view(st) if self.team is not None else aggro.View(self, st)
        for m in v.mobs:
            if m["war"]:
                known.pop(m["serial"], None)
        new = [m for m in v.mobs if not m["war"] and not m["never"] and m["serial"] not in known]
        if not new:
            return None
        known.update((m["serial"], m) for m in new)
        route, here = self.mover.route or [], tuple(self.pos(st)[:2])
        ahead = route[route.index(here) + 1:] if here in route else route
        seen = next((m for m in new if self.on_way(m, ahead, v)), None)
        if seen is None:
            return None
        return self.gate_turn(st, cur, known, v, f"the idle {seen['kind'] or 'monster'} 0x{seen['serial']:08X} at "
                                                 f"{seen['pos'][:2]} on its way ahead")

    def gate_reroute(self, st, cur: dict, known: dict) -> str | None:
        """leave_fought's other turn (GATE_SWITCH): a new plan of the walk's route (Mover.route) GATE_REROUTE_STEPS
        longer than the rest of the last one's prices the gates again (gate_turn), unless the pets are fighting
        (pets_busy: the walk's stops hold for their fight, and the keep-out of what they fight goes with it; the length
        before the detour kept till then). `cur["route"]`/`cur["left"]`: the last plan seen and its steps left. -> the
        walk's stop, else None."""
        route, here = self.mover.route, tuple(self.pos(st)[:2])
        if not route or here not in route:
            return None
        left = len(route) - 1 - route.index(here)
        if route is cur["route"] or cur["left"] is None or left < cur["left"] + GATE_REROUTE_STEPS:
            cur["route"], cur["left"] = route, left
            return None
        if self.pets_busy(st) is not None:
            return None
        before, cur["route"], cur["left"] = cur["left"], route, left
        if cur["switches"] >= GATE_SWITCH_MAX:
            return None
        v = self.team.view(st) if self.team is not None else aggro.View(self, st)
        return self.gate_turn(st, cur, known, v, f"its way planned again {before} -> {left} steps")

    def gate_turn(self, st, cur: dict, known: dict, v, why: str) -> str | None:
        """gate_switch's and gate_reroute's pricing: the gates from here (gate_ways, the idle ones of `known` out of view
        now where they were last seen); another whose way costs GATE_SWITCH_STEPS less than the rest of this one's
        turns `cur` (gate, near, switches) to it, logged with `why`. -> the walk's stop ('to the moongate at (x, y)
        instead'), else None."""
        inview = {m["serial"] for m in v.mobs}
        ways = self.gate_ways(st, seen=[m for s, m in known.items() if s not in inview and s not in self.dead])
        now = next((w for w in ways if w["gate"] == cur["gate"]), None)
        best, pick = self.gate_pick(ways)
        if best is None or best["gate"] == cur["gate"] or best["near"] is None or best["field"] \
                or (now is not None and now["path"] and best["cost"] > now["cost"] - GATE_SWITCH_STEPS):
            return None
        old = cur["gate"]
        cur.update(gate=best["gate"], near=best["near"], switches=cur["switches"] + 1, route=None, left=None)
        self.leave_gate = best["gate"]
        self.count("leave_gate_switches")
        log(f"to the moongate at {old}: {why}; to the one at {best['gate']} instead, {pick}")
        return f"to the moongate at {best['gate']} instead"

    def gate_choice(self, st):
        """flee_out's `choose` with several --leave-gate: (gate, the tile beside it, its way clear of the hostile
        players, the steps of its way to beside it they can cut off: exposed) of pick_gate's choice from them, else
        None."""
        spots = self.hostile_spots(st)
        w, _ = self.pick_gate(st, spots)
        return None if w is None or w["near"] is None else (w["gate"], w["near"], w["passes"] is None, w["exposed"])

    def red_on_way(self, st, known: set) -> str | None:
        """A planned or hurt walk's stop to the leave gate with several --leave-gate: a hostile player we didn't know of
        (`known`, kept here) that the walk's route ahead passes (passes_hostile) -> 'a hostile player on the way: ...',
        and the leave chooses its gate again (leave_by_one_gate)."""
        spots = self.hostile_spots(st)
        new = spots.keys() - known
        if not new:
            return None
        known |= new
        route, here = self.mover.route or [], tuple(self.pos(st)[:2])
        try:
            ahead = route[route.index(here):]
        except ValueError:
            ahead = [here, *route]
        s = self.passes_hostile(ahead, {k: spots[k] for k in new}, here)
        if s is None:
            return None
        who = self.hostile_seen[s][2] if s in self.hostile_seen else f"0x{s:X}"
        return f"{RED_ON_WAY}: {who} at {spots[s]}"

    def leave_by_gate(self, severity: str, picked: bool = False) -> dict:
        """leave_by_one_gate; when the gate's menu has no --gate-dest row (moongate.NoDestination: the golden gate
        0x4003D7B7's menu never opened live), the next easiest of several --leave-gate, until none is left. The result
        also has the gate walked to (`gate`) and the walk's steps and seconds (`walk_steps`, `walk_s`)."""
        s0, t0 = self.mover.steps, time.monotonic()
        while True:
            out = self.leave_by_one_gate(severity, picked)
            left = [g for g in self.leave_gates if g not in self.gate_no_dest]
            if out.get("no_dest"):
                log(f"the moongate at {tuple(out['gate'])}: no {self.args.gate_dest!r} on its menu; "
                    + (f"to the next easiest of {len(left)}" if left else "no other leave gate"))
            if not out.get("no_dest") or not left:
                return {**out, "gate": list(self.leave_gate), "walk_steps": self.mover.steps - s0,
                        "walk_s": round(time.monotonic() - t0, 1)}
            picked = False

    def leave_by_one_gate(self, severity: str, picked: bool = False) -> dict:
        """--leave-gate: walk to the moongate with the pets on 'All Follow Me' (user 2026-10-17, after the
        time-up walk out of 15:43:52 left them fighting behind on guard: "all follow me to run out, not all
        guard"), then beside it 'All Follow Me' again (tamer.follow: a hurt leave doesn't wait) so they come
        through, a double-click on the gate from that tile (live 20261013_204518; the step onto it when its
        item isn't in view) and the travel to --gate-dest (moongate.travel). A planned leave (PLANNED) with the pets
        fights its way to the tile beside the gate as the hunt fights (leave_fought, walk_in_fought; user 2026-11-03: "If
        we're not fleeing a red it sure seems like we should just fight as normal to the gate"); stopped short (under
        water, GATE_FOUGHT_S), it walks as the walk-in does (walk_in_stop): attacked, the pets guard until it's over
        (walk_in_fight); a pet lagging, a wait for it (wait_pets; once it doesn't come, the walk goes on and waits beside
        the gate); an idle melee monster by the way ahead with us in front, the pets first (idle_ahead, lead_pets). A
        leave rule that isn't a planned one firing in the fight (leave_fought) makes the rest that leave's walk.
        From a hostile player (severity urgent), as Logan fled reds three times (20261013_173449,
        20261014_170144, _173858): flee_out, away from them first when the way passes them, Adventurer's Rope
        jumps whenever one is worth it (rope_jump).
        Several --leave-gate: the easiest (pick_gate; `picked`: leave_by_recall chose it already), chosen again when
        its way is blocked, or a hostile player we didn't know of comes onto it (a planned walk's stop; the flight's
        flee_out with gate_choice), the dead end judged against them all.
        -> {ok, from, to, dest, elapsed_s[, error][, no_dest, gate: its menu lacked --gate-dest]}."""
        urgent = severity not in PLANNED
        flee = severity == "urgent"
        several = len(self.leave_gates) > 1
        self.left_level = False
        if self.args.leave_via:
            try:
                picked = self.leave_up(severity) or picked
            except Abort as e:
                self.left_level = False
                return {"ok": False, "from": list(self.pos(self.link.state())[:2]), "error": str(e),
                        "dest": self.args.gate_dest}
        if several and (not picked or self.left_level or self.leave_gate in self.gate_no_dest):
            way, pick = self.pick_gate(self.link.state(), self.hostile_spots(self.link.state()) if flee else None)
            if way is not None:
                self.leave_gate = way["gate"]
            elif self.leave_gate in self.gate_no_dest:
                return {"ok": False, "from": list(self.pos(self.link.state())[:2]), "dest": self.args.gate_dest,
                        "error": f"no other leave gate in reach: {pick}"}
            log(f"to the moongate at {self.leave_gate}: {pick}")
        gate = self.leave_gate
        self.doing("leave", f"Walking to the moongate at {gate[0]},{gate[1]}", gate)
        self.walking_out, self.pk_flight, self.walk_out_fought = True, flee, severity in PLANNED
        self.coming_seen, self.led, self.lead_label = {}, {}, "to the moongate"
        t_walk = time.monotonic()
        jump = {"last": tuple(self.pos(self.link.state())[:2]), "through": False}
        dash = False                    # attacked near the gate on a planned walk out: through it at once
        near = None                     # the tile beside the gate the walk goes to (with the pets)
        reds = set()                    # several gates: the hostile players a planned walk's stop knows of

        def through(s) -> bool:
            """From within 2 of a leave gate to more than GATE_THROUGH_R from it between two reads: through it (a
            step moves one tile). Not the distance alone: a leave from deep in the level starts farther than
            that (live 18:28:24, the hits leave at (5261, 652), 58 tiles off, read as through at once and
            recalled in the dungeon until the escape budget ran out)."""
            here = tuple(self.pos(s)[:2])
            jump["through"] |= any(cheb(jump["last"], g) <= 2 and cheb(here, g) > GATE_THROUGH_R
                                   for g in self.leave_gates)
            jump["last"] = here
            return jump["through"]
        try:
            if self.team is not None:
                self.walk_hits, self.walk_hurt_t = None, -1e9
                path, _ = self.mover.plan(self.link.state(), nav.within(gate, 0), mobiles=False)
                if not path and (way := self.mover.teleporter_way(self.link.state(), nav.within(gate, 0))) is not None \
                        and self.mover.through_teleporter(way, "to the moongate", urgent):
                    # a side room whose way back is a known teleporter (Maus 3's mini-boss room): through it, then the
                    # fought walk from its far side (as the escape's out_of_room)
                    path, _ = self.mover.plan(self.link.state(), nav.within(gate, 0), mobiles=False)
                if not path:
                    # a field across the way now (a red's Wall of Stone, live 2026-10-30 23:43:31): beside the gate as
                    # the way runs once it goes; the flight takes cover meanwhile (flee_out)
                    path, _ = self.mover.plan(self.link.state(), nav.within(gate, 0), mobiles=False,
                                              through_fields=True)
                near = tuple(path[-2]) if path and len(path) >= 2 else None
                if severity in PLANNED and near is not None and GATE_FOUGHT_S > 0:
                    # the hunt's fighting to beside the gate; its end says 'All Follow Me' (walk_in_fought)
                    severity, dash, gate, near = self.leave_fought(gate, near, severity, through)
                    urgent, flee = severity not in PLANNED, severity == "urgent"
                    self.pk_flight, self.walk_out_fought = flee, severity in PLANNED
                    if dash:
                        near = None                 # no walk on: onto the gate at its macro's pace (below)
                else:
                    self.team.follow(severity, wait=flee)
                lag = {"wait": severity in PLANNED}

                def stop(s):
                    if through(s):
                        return "through the gate"
                    self.leave_zones(s)
                    if severity not in PLANNED:
                        self.team.update(s)         # our speech heard back since (Team.heard_command)
                        if said := self.team.user_said(t_walk):
                            # the pets told to fight by hand on the way out: not on without them (the leave holds while
                            # they fight, leave_hold)
                            return f"the pets told \"{said}\" by hand"
                        return self.leave_called_off(s, severity) or (self.red_on_way(s, reds) if several else None)
                    if several and (why := self.red_on_way(s, reds)):
                        return why
                    if self.walk_hurt(s) or self.attackers(s):
                        return "under attack"
                    if who := self.coming(s):
                        return f"coming: {who}"
                    if lag["wait"] and (why := self.pets_lagging(s)):
                        return why
                    return self.idle_ahead(s)
                if flee:
                    if near is not None:
                        self.flight_guard_used = False
                        gate, near = self.flee_out(gate, near, through, choose=self.gate_choice if several else None,
                                                   gates=self.leave_gates if several else ())
                        self.leave_gate = gate
                        if not through(self.link.state()):
                            self.flight_regroup(gate)
                else:
                    for _ in range(GATE_LEGS_MAX):
                        if near is None or cheb(self.pos(self.link.state()), gate) <= 1:
                            break
                        try:
                            why = self.mover.walk_to(lambda: near, 0, "to the moongate", urgent=urgent,
                                                     max_moves=max(250, 3 * self.out_steps), stop=stop)
                        except WalkFailed as e:
                            # its way blocked: the next easiest gate (several --leave-gate), else as before
                            way, pick = self.pick_gate(self.link.state(), skip={gate}) if several else (None, "")
                            if way is None or way["near"] is None:
                                raise
                            log(f"to the moongate at {gate}: {e}; to the one at {way['gate']} instead, {pick}")
                            gate, near = way["gate"], way["near"]
                            self.leave_gate = gate
                            continue
                        if why == "through the gate" or through(self.link.state()):
                            break
                        if why and why.startswith(RED_ON_WAY):
                            st = self.link.state()
                            way, pick = self.pick_gate(st, self.hostile_spots(st))
                            if way is not None and way["near"] is not None and way["gate"] != gate \
                                    and way["passes"] is None:
                                log(f"to the moongate at {gate}: {why}; to the one at {way['gate']} instead, {pick}")
                                gate, near = way["gate"], way["near"]
                                self.leave_gate = gate
                            else:
                                log(f"to the moongate at {gate}: {why}; no gate's way clear of them ({pick}): on")
                            continue
                        if why and severity in PLANNED:
                            coming = why[len("coming: "):] if why.startswith("coming: ") else None
                            if (why == "under attack" or coming) \
                                    and (d := cheb(self.pos(self.link.state()), gate)) <= GATE_DASH_R:
                                # live 2026-10-17 19:04:15: attacked 2 tiles from the gate, the pets guarded and Logan
                                # stood in an apparition's hits there, dead 3.5 s later (user: "We were at the gate
                                # and Logan just stood there dying instead of going through")
                                log(f"to the moongate: {f'{coming} coming' if coming else 'attacked'} {d} tiles from "
                                    f"it; through it now")
                                dash = True
                                break
                            if why == "under attack" or coming:
                                self.walk_in_fight("to the moongate", "out", coming=coming)
                            elif why.startswith(IDLE_AHEAD):
                                self.lead_pets("to the moongate")
                            elif not self.wait_pets("to the moongate", None, required=False):
                                if self.gathering_leave:
                                    # back to the pets (gather_pets) rather than on without them (user 2026-10-31)
                                    lagging = self.pets_lagging(self.link.state())
                                    return {"ok": False, "from": list(self.pos(self.link.state())[:2]),
                                            "called_off": f"the pets aren't with us ({lagging})",
                                            "dest": self.args.gate_dest}
                                lag["wait"] = False
                            continue
                        if why:
                            return {"ok": False, "called_off": why, "from": list(self.pos(self.link.state())[:2]),
                                    "dest": self.args.gate_dest}
                        break
                if (out := self.through_gate(gate, t_walk, through)) is not None:
                    return out
                if (why := self.leave_called_off(self.link.state(), severity)):
                    return {"ok": False, "called_off": why, "from": list(self.pos(self.link.state())[:2]),
                            "dest": self.args.gate_dest}
                me = self.link.state()["world"]["self"]
                hurt = severity not in PLANNED and me.get("hits") is not None and self.frac(me) < self.args.heal_at
                if not flee:          # fleeing: "All Follow Me" went out at the start of the run here
                    self.team.follow(severity, wait=not (hurt or dash))   # hurt or attacked: through now, pets or not
                    if self.gathering_leave and not dash and (apart := self.pets_apart(self.link.state())):
                        return {"ok": False, "from": list(self.pos(self.link.state())[:2]),
                                "called_off": f"the pets aren't with us at the gate ({', '.join(t for _, t in apart)})",
                                "dest": self.args.gate_dest}
            def reflee(g, n):
                g, n = self.flee_out(g, n, through, choose=self.gate_choice if several else None,
                                     gates=self.leave_gates if several else ())
                self.leave_gate = g
                return g, n
            return self.use_gate(gate, near, urgent or dash, reflee if flee and near is not None else None)
        except moongate.NoDestination as e:
            # several --leave-gate: the next one (leave_by_gate); the menu is closed again
            self.gate_no_dest.add(self.leave_gate)
            return {"ok": False, "from": list(self.pos(self.link.state())[:2]), "error": str(e),
                    "dest": self.args.gate_dest, "no_dest": True, "gate": list(self.leave_gate)}
        except (Abort, moongate.GateError) as e:
            if (out := self.through_gate(self.leave_gate, t_walk, through)) is not None:
                return out
            return {"ok": False, "from": list(self.pos(self.link.state())[:2]), "error": str(e),
                    "dest": self.args.gate_dest}
        finally:
            self.leave_zones(None)
            self.walking_out = self.pk_flight = self.left_level = self.walk_out_fought = False
            self.leave_short_air = None

    def use_gate(self, gate, near, fast: bool, reflee=None) -> dict:
        """Through the moongate `gate` from beside it (or onto it when its item isn't in view) to --gate-dest: a potion
        first when one is due within GATE_POTION_WAIT_S and we're hurt, a double-click at the user's gate macro pace
        (again on 'You must wait to perform another action.'; up beside it when it is on another floor), then its menu's
        row (moongate.travel). The heat of battle (our pets' fight with a player locks every gate): `reflee(gate, near)`
        runs from them again and returns the (gate, beside it) to try next; None: raised. -> moongate.travel's result.
        Raises moongate.NoDestination, moongate.GateError, Abort."""
        for attempt in range(HOB_GATE_TRIES):
            mark = len(self.link.events)
            st = self.link.state()
            me = st["world"]["self"]
            due = (self.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic()
            if me.get("hits") is not None and self.frac(me) < self.args.heal_at and 0 < due <= GATE_POTION_WAIT_S \
                    and healing.heal_potions(st["world"], self.me(st)):
                time.sleep(due)    # live 20261015_115604 12:53:42-43.5: due 0.4 s after the gate's click, dead at 43
            st = self.state()                                # its guards: a potion if one is due
            serial = moongate.gate_at(st, gate)
            if serial is not None and cheb(self.pos(st), gate) <= 1:
                self.human.wait("gate_macro")         # the user's gate macro, planned leave or not
                up = False
                for _ in range(GATE_CLICK_TRIES):
                    # an item use just before (the guards' vet supplies on the run, a potion) makes the server
                    # answer 500119 "You must wait to perform another action." and send no menu: again once it's
                    # over (live 2026-10-19 10:19:32.55 the vet, 32.75 the gate refused, the run aborted beside it,
                    # Logan dying)
                    mark = len(self.link.events)
                    self.link.act(actions.dclick(serial))
                    self.wait_for(lambda s: moongate.answered(self.link, mark), GATE_CLICK_WAIT_S)
                    st = self.link.state()
                    if not up and any(e.get("ev") == "cliloc" and e.get("cliloc") in tamer.NO_LOS_CLILOCS
                                      for e in self.link.events[mark:]) \
                            and (gz := moongate.gate_z(st, gate)) is not None:
                        # beside it on another floor (GATE_USE_DZ): up beside it at its height, then again
                        up = True
                        log(f"the moongate: too far from {tuple(self.pos(st)[:3])}, its item at z {gz}; "
                            f"up beside it")
                        self.mover.walk_to(lambda: gate, 1, "beside the moongate", gate=gate, urgent=fast,
                                           z_ok=lambda z: abs(z - gz) <= GATE_USE_DZ,
                                           max_moves=max(250, 3 * self.out_steps))
                        continue
                    if not any(e.get("ev") == "cliloc" and e.get("cliloc") == tamer.CLILOC_ACTION_WAIT
                               for e in self.link.events[mark:]):
                        break
                    log("the moongate: 'You must wait to perform another action.'; clicking it again")
                    time.sleep(tamer.USE_RETRY_S)
            else:
                self.mover.walk_to(lambda: gate, 0, "onto the moongate", gate=gate, urgent=fast,
                                   max_moves=max(250, 3 * self.out_steps))
            # a leave to survive: the gate's menu at the user's macro pace (live 20261015_210709 21:57:21-25.4 the
            # red's flight took 4.2 s from the gate's tile to Totem: a second "All Follow Me", the reader's pauses;
            # the user: "My macro gets me out basically instantly")
            try:
                return moongate.travel(self.link, self.human, self.args.gate_dest, since=mark, log=log, urgent=True)
            except moongate.HeatOfBattle as e:
                # our pets' fight with a player (the blocked flight, pets_on_attacker) locks every gate 30 s after
                # (patch 2020-09-28): not the gate failing; away from him till it's over, then the gate again
                if reflee is None or attempt == HOB_GATE_TRIES - 1:
                    raise
                self.hob_until = max(self.hob_until, time.monotonic() + HOB_RETRY_S)
                log(f"the moongate: {e}; away from them till the heat of battle is over, then again")
                gate, near = reflee(gate, near)
        raise AssertionError("unreachable: the last heat-of-battle try re-raises")

    def leave_fought(self, gate, near, severity: str, through) -> tuple[str, bool, tuple, tuple]:
        """A planned leave's way to `near` (beside the gate) fought as the hunt fights (walk_in_fought: the pets on guard,
        what's in reach pulled and killed, the back-off from a shy one's first sight, 'All Patrol' at one, the pets healed
        and with us before each advance, the loot). User 2026-11-03, after the 23:33 death on Maus 3's walk out (the plain
        walk took Logan, the pets on follow behind him, 3-4 tiles past an idle shadowguard; it woke on him and ensnared
        him twice; docs/NOTES.md "Ensnared on the walk out"): "If we're not fleeing a red it sure seems like we should
        just fight as normal to the gate. We die so often when the runner 'walks out'." Stops short under water when
        short of oxygen (leave_air), after GATE_FOUGHT_S, or on a leave rule that isn't a planned one (leave_reason: a hostile
        player, our hits, a pet): the walk on is that leave's. Attacked or hit within GATE_DASH_R of the gate: through it
        now (live 2026-10-17 19:04:15, user: "We were at the gate and Logan just stood there dying instead of going
        through"). `through(st)`: leave_by_one_gate's jump watch, read on every step (a gate gone through on the way ends
        the leg; its last tile kept current). Several --leave-gate: an idle monster that comes into view on the way
        ahead may turn the walk to another (gate_switch, GATE_SWITCH). -> (the severity the rest of the walk goes on
        with, the dash through the gate, the gate walked to and the tile beside it)."""
        t_end = time.monotonic() + GATE_FOUGHT_S
        self.leave_air_plan = (-1e9, None)
        out = {"to": None, "dash": False}
        cur = {"gate": gate, "near": near, "switches": 0, "route": None, "left": None}
        known = None              # several gates: the monsters seen idle since the pick, by serial (gate_switch)
        if GATE_SWITCH and len([g for g in self.leave_gates if g not in self.gate_no_dest]) > 1:
            st = self.link.state()
            v = self.team.view(st) if self.team is not None else aggro.View(self, st)
            known = {m["serial"]: m for m in v.mobs if not m["war"] and not m["never"]}

        def bail(s):
            if through(s):
                return "through the gate"
            if (why := self.leave_air(s, cur["near"])) is not None:
                return why
            if time.monotonic() > t_end:
                return f"{GATE_FOUGHT_S:.0f} s of fighting"
            if (reason := self.leave_reason(s)) is not None and reason[1] not in PLANNED:
                out["to"] = reason
                return f"a leave rule fired ({reason[0]})"
            if (d := cheb(self.pos(s), cur["gate"])) <= GATE_DASH_R \
                    and (self.attackers(s) or time.monotonic() - self.walk_hurt_t <= GATE_DASH_HIT_S):
                out["dash"] = True
                return f"attacked {d} tiles from it; through it now"
            return None
        def step_stop(s):
            # every step, not only between legs: live 2026-12-05 23:51:42 (hunt-20261205-233808-7375, Petram 3) four reds
            # came into view 16 tiles ahead, mounted; the 55-step leg went 8 more steps toward them and the rule fired only
            # when Maleficcarum's attack stopped it at 1 tile, dead 6 s later
            if through(s):
                return "through the gate"
            reason = self.leave_reason(s)
            if reason is not None and reason[1] not in PLANNED:
                return f"a leave rule ({reason[0]})"
            if known is None:
                return None
            return self.gate_switch(s, cur, known) or self.gate_reroute(s, cur, known)
        self.walk_in_fought("to the moongate", near, kind="leave", bail=bail, walk_stop=step_stop,
                            follow_wait=lambda s: not out["dash"] and self.leave_reason(s) is None,
                            goal=lambda: cur["near"])
        if out["to"] is None:
            return severity, out["dash"], cur["gate"], cur["near"]
        why, severity = out["to"]
        self.count("leaves_fought_switched")
        log(f"to the moongate: {why}; the rest of the way as {'a flight' if severity == 'urgent' else 'that leave'}")
        return severity, False, cur["gate"], cur["near"]

    def leave_air(self, st, near) -> str | None:
        """leave_fought's reason to stop short for the air under water (user 2026-11-10, live 10:44-10:49 on Tidal Tomb's
        level 2: "Logan has oxygen deprivation and needs to leave but the runner is still hunting"): deprived, or the
        route to `near` (planned again every OXY_PLAN_S) at a fought leg's pace, OXY_STEP_S a step, ending less than
        LEAVE_OXY_MARGIN_S before the deprivation. Kept in leave_short_air: the rest of the walk out loots nothing
        (_walk_in_fight)."""
        if self.oxy is None:
            return None
        now = time.monotonic()
        el = self.oxy.elapsed(now)
        if el is None:
            return None
        why = None
        if self.oxy.deprived(now):
            why = "deprived of oxygen"
        else:
            if now - self.leave_air_plan[0] >= OXY_PLAN_S:
                path, _ = self.mover.plan(st, nav.within(near, 0), mobiles=False)
                self.leave_air_plan = (now, len(path) - 1 if path else None)
            steps = self.leave_air_plan[1]
            if steps is not None and el >= self.oxy.limit_s - LEAVE_OXY_MARGIN_S - steps * OXY_STEP_S:
                why = f"short of oxygen ({el:.0f} s under water, {steps} steps to go)"
        if why is not None:
            self.leave_short_air = why
        return why

    def leave_up(self, severity: str) -> bool:
        """--leave-via: the leave gate on another level than the hunt's, above it (Tidal Tomb's level 3, its crimson gate
        on level 2; user 2026-10-25: "We can leave lvl 3 by going back to the crimson gate on lvl 2, as I did"; live
        11:35:19 Logan stepped S onto (7161, 2221) and walked to the gate at (6897, 1992)) or below it (Maus 2: on down
        through (5522, 637) to Maus 3's crimson gate). While the walk rules reach no route to the gate from here (the
        planner never routes over a teleporter), onto the --leave-via teleporter still ahead that they reach first
        (escape_teleporter), and the rest in order: planned, as the walk in goes (walk_in_legs: the pets on 'All Follow
        Me', a fight or a lagging pet stops it); a hurt leave or a hostile player, at flight pace (walk_in_rush). Abort
        when neither the gate nor a --leave-via teleporter is in reach. Several --leave-gate, on this level and the
        other (since 2026-12-05: Maus 2's own crimson gate in its west complex and Maus 3's below): the easiest of them
        all (pick_gate; gate_ways prices one on the other level by its teleporter leg and the steps beyond); on this
        level, it is the leave's gate -> True (picked; none walked); on the other, through the teleporters, and the
        leave picks again there. -> False when it didn't pick."""
        gates = [g for g in self.leave_gates if g not in self.gate_no_dest] or [self.leave_gate]
        what = f"the moongate at {gates[0][0]},{gates[0][1]}" if len(gates) == 1 else \
            f"the moongates at {', '.join(f'{g[0]},{g[1]}' for g in gates)}"
        st = self.link.state()
        tiles = [tuple(t) for t in self.args.leave_via]
        if len(gates) > 1:
            w, pick = self.pick_gate(st, self.hostile_spots(st) if severity == "urgent" else None)
            if w is None:
                raise Abort(f"to {what}: {pick} from {tuple(self.pos(st)[:2])}, nor onto a --leave-via teleporter")
            self.leave_gate = w["gate"]
            if w["via"] is None:
                log(f"to the moongate at {self.leave_gate}: {pick}")
                return True
            k, what = w["via"], f"the moongate at {w['gate'][0]},{w['gate'][1]}"
            log(f"to {what}: on another level, {pick}; through the teleporters from {tiles[k][0]},{tiles[k][1]}")
        else:
            if any(self.mover.plan(st, nav.within(g, 0), mobiles=False)[0] for g in gates):
                return False
            k = self.escape_teleporter(st, tiles)
            if k is None:
                raise Abort(f"to {what}: no route to it nor onto a --leave-via teleporter from "
                            f"{tuple(self.pos(st)[:2])}")
            log(f"to {what}: on another level, through the teleporters from {tiles[k][0]},{tiles[k][1]}")
        try:
            if severity in PLANNED:
                self.walk_in_legs(tiles[k:], kind="leave")
            else:
                self.walk_in_rush(tiles[k:], "Leaving")
                self.fleeing = True                  # walk_in_rush turns the threat checks back on at its end
        finally:
            self.leave_zones(None)
        self.left_level = True                       # off the hunt level: a healed leave goes on to the gate
        st = self.link.state()
        if not any(self.mover.plan(st, nav.within(g, 0), mobiles=False)[0] for g in gates):
            raise Abort(f"to {what}: no route to it from {tuple(self.pos(st)[:2])} after the --leave-via teleporters")
        return False

    def flee_out(self, gate, near, through, choose=None, gates=(), head="to the moongate", teleporter=False):
        """The flight from hostile players to beside the leave gate (`near`; leave_by_gate, severity urgent): their
        danger zones on the Mover (hostile_zones: the routes bend round them), a look at the way every
        FLEE_LEG_STEPS while any is known (hostile_spots), and at once when one we didn't know of comes into view.
        When the route passes one (passes_hostile), a leg away from them first (flee_tile), from far enough a look
        again after FLEE_HOLD_S (with all of them out of view, instead the easiest way to any gate clear of where they
        were last seen, last_seen_way, kept while they stay unseen: live 2026-11-10 22:33:09 the stand among level 2's
        monsters), and only cornered, or after FLEE_MAX_S of it, the way past them as the zones bend
        it. A rope jump whenever one is worth it, never landing nearer them (rope_jump). Live 2026-10-21 10:35:05-13
        the only way from Maus 3's east wing ran up the corridor two reds came down: the rope landed Logan beside
        one and the walk went on past them; 17:37:13-22 the red of the leave was out of view at the flight's start
        and two came back along the gate's way while the walk ran on toward them with no look. `choose` (the walk in's
        gold moongates, gold_gate_way; several --leave-gate, gate_choice): at each leg while one is known, another gate
        whose way passes none of them when this one's does (live 2026-10-22 Botan ran from (5610, 677) to beside the
        gold gate at (5588, 717)).
        No route to the gate (a red's Wall of Stone across the only way, field_cut; refused steps) never stands us in
        their sight: the leg goes to cover_tile's tile meanwhile and looks again from there (live 2026-10-30
        23:43:31-36 six looks on one tile in three casters' spells, dead); a field that cuts it doesn't count against
        FLEE_NEAR_FAILS (it goes). Refused steps with `choose`: another gate when it picks one; a field: another gate
        whose way is open and clear of them (open_gate). With none the flight is blocked (user 2026-11-30, after a
        field across Tidal Tomb level 2's way with TAZZY on Logan: "the runner should have the pets attack the player
        attacking us and keep running from him and healing"): said once, the pets on the attacker (pets_on_attacker)
        while cover_tile's legs keep us from him, its tiles chosen to put idle monsters on his way after us
        (lure_weight), the guards on every hold (flee_hold); once the way is open again (or the gate reached) "All
        Follow Me" so the pets come through with us. `gates` (several --leave-gate): a dead end only when the way to
        every one of them passes them (dead_end's `others`).
        `teleporter`: `gate` is a teleporter to step onto, not a moongate (walk_in_rush, `head` its label in the log): no
        heat of battle keeps us from it, and its walk swings round the idle monsters (leave_zones) as it did before.
        -> (gate, beside it) of the gate the flight ended at."""
        t_end = time.monotonic() + FLEE_MAX_S
        leg = {"start": 0, "known": set(), "past": False}
        said, failed, blocked = [None], set(), set()     # blocked: gates whose walk failed (refused steps)
        stuck = {"why": None, "at": None, "item": None}   # the flight blocked: why (said once), the field (its tile)

        def stop(s):
            if through(s):
                return "through the gate"
            spots = self.hostile_spots(s)
            self.hostile_zones(spots, s)
            if teleporter:
                self.leave_zones(s)
            self.flight_guard(s, spots, gate)
            if not self.flight_guarded and (not leg["past"] or self.ranged_fight(s)) and self.rope_worth(s):
                return "a rope is worth it"
            if spots.keys() - leg["known"]:
                return "a hostile player in view"
            return "a look again" if spots and self.mover.steps - leg["start"] >= FLEE_LEG_STEPS else None

        def say(line):
            if line != said[0]:
                said[0] = line
                log(line)
        near_fails, cover = 0, None
        unseen = [None]     # (gate, beside it) taken by a way clear of where they were last seen, while they're unseen

        def unstick(why):
            """Blocked no more: 'All Follow Me' (the pets on 'All Kill' come through the gate only following us; no
            more fighting him: the heat of battle runs from here, hob_mark)."""
            if stuck["why"] is None:
                return
            stuck["why"] = None
            log(f"{head}: {why}; 'All Follow Me', on to the gate")
            if self.team is not None:
                if self.team.kill_order is not None and self.team.kill_order in self.hostile_seen:
                    self.hob_mark()
                self.team.follow("urgent", wait=False)
                self.team.kill_order = None

        def opened(s) -> bool:
            """The way blocked by a field open again: a route with the field's tile in view (out of view a field isn't
            in the client's world, so every plan from there passes it)."""
            return cheb(self.pos(s), stuck["at"]) <= combat.VIEW_RANGE \
                and bool(self.mover.plan(s, nav.within(near, 0), mobiles=False)[0])
        hob_said = [False]
        try:
            for _ in range(FLEE_LEGS_MAX):
                st = self.link.state()
                here = tuple(self.pos(st)[:2])
                if through(st):
                    return gate, near
                spots = self.hostile_spots(st)
                self.hostile_zones(spots, st)
                if stuck["why"] is not None:
                    if stuck["at"] is not None and opened(st):
                        unstick(f"the way from {here} is open again")
                    elif cover is None:
                        # not on the way to a cover tile (cover_tile): out of their spells first, then the order (its
                        # cursor and aim stand us ~1 s; test_sim test_red_walled)
                        if not self.pets_on_attacker(st, self.field_left(stuck["item"]) if stuck["item"] else None) \
                                and self.team is not None and self.team.kill_order is None and self.attackers(st):
                            # no player of ours to fight (gone, dead, unseen) and monsters on us while we wait: the
                            # pets guard (Team.guard, its own pace); 'All Follow Me' again once the way opens
                            self.team.guard()
                hob = self.hob_left(st) if stuck["why"] is None and not teleporter else 0.0
                if hob > 0:
                    # the gate refuses us till it's over ("Wouldst thou flee during the heat of battle??"; user
                    # 2026-11-30: "we can't gate out while we have 'heat of battle' from attacking a player"): away
                    # from him meanwhile, never fighting him; with no one in view, beside the gate
                    if not hob_said[0]:
                        hob_said[0] = True
                        log(f"{head}: the heat of battle on us {hob:.0f} s more (our pets on a player): no "
                            f"moongate till it's over; away from them meanwhile")
                    if self.team is not None and hob <= HOB_REGROUP_S:
                        if not self.team.on_follow:
                            # its last seconds: the pets back with us for the gate (a guard's fight left behind took a
                            # pet off the gate in 9 of 24 sim/fight1649 runs)
                            self.team.follow("urgent", wait=False)
                    elif not spots and self.team is not None and self.attackers(st):
                        # no player in view these RED_RECENT_S: the pets guard us from what's on us (a guard's fight
                        # with a player would be ours again: only with none about)
                        self.team.guard()
                    found = self.cover_tile(st, spots, failed) if spots else None
                    to = found[0] if found is not None else near if not spots and here != tuple(near[:2]) else None
                    if to is None:
                        self.flee_hold(min(hob, 1.0))
                        continue
                    leg["start"], leg["known"] = self.mover.steps, set(spots)
                    try:
                        self.mover.walk_to(lambda: to, 0, "away till the heat of battle is over" if found else
                                           head, urgent=True, max_moves=max(250, 3 * self.out_steps),
                                           stop=stop)
                    except WalkFailed as e:
                        log(f"away till the heat of battle is over: {e}")
                        failed.add(to)
                        self.flee_hold(min(hob, 1.0))
                    continue
                if hob_said[0]:
                    hob_said[0] = False
                    log(f"{head}: the heat of battle over; on to the gate")
                    if self.team is not None and not self.team.on_follow:
                        self.team.follow("urgent", wait=False)
                if cheb(here, gate) <= 1:
                    unstick(f"beside the gate at {here}")
                    return gate, near
                if unseen[0] is not None and (unseen[0][0] != gate or not self.out_of_view(spots)):
                    unseen[0] = None
                if spots and unseen[0] is None and choose is not None and (alt := choose(st)) is not None \
                        and alt[0] != gate:
                    path, _ = self.mover.plan(st, nav.within(near, 0), mobiles=False)
                    passes = self.passes_hostile(path, spots, here) is not None
                    cut = self.exposed(path, spots) if path else 0
                    if (alt[3], not alt[2]) < (cut, passes):     # fewer steps of it a red can cut off (exposed)
                        why = f"is cut off {cut} steps before it" if cut else "passes them"
                        say(f"{head}: the way to {gate} {why}; to the one at {alt[0]} instead"
                            + (f" (cut off {alt[3]} before it)" if alt[3] else ""))
                        gate, near = alt[0], alt[1]
                        unstick(f"to the one at {gate}")
                goal, label = near, head
                leg["past"] = False
                shelter, cover = cover, None
                off_route = False                 # a rope off the route only when it's cut off (rope_jump)
                if spots and unseen[0] is None:
                    path, _ = self.mover.plan(st, nav.within(near, 0), mobiles=False)
                    s = self.passes_hostile(path, spots, here)
                    if s is not None and self.exposed(path, spots) == 0:
                        say(f"{head}: {len(path) - 1} steps, there before "
                            f"{self.hostile_seen[s][2] if s in self.hostile_seen else f'0x{s:X}'} can cut it off")
                    elif s is not None:
                        off_route = True
                        xy, fleeing = spots[s], time.monotonic() < t_end
                        who = self.hostile_seen[s][2] if s in self.hostile_seen else f"0x{s:X}"
                        tile = self.flee_tile(st, spots, failed) if fleeing else None
                        if tile is not None and self.dead_end(st, tile, near, spots, [
                                g for g in gates if g != gate and g not in self.gate_no_dest]):
                            # no rope from melee ones: it lands only farther off, back into the dead end (fight2001);
                            # from ranged ones it may land along the way, past them (rope_jump, ranged_fight)
                            leg["past"] = True
                            say(f"{head}: the way passes {who} at {xy} ({cheb(here, xy)} tiles off) and every "
                                f"way from here does (a dead end): past them at once, round them as far as the way "
                                f"allows")
                        elif tile is not None:
                            goal, label = tile, "away from them"
                            say(f"{head}: the way passes {who} at {xy} ({cheb(here, xy)} tiles off): away "
                                f"from them first, toward {tile}")
                        elif fleeing and min(cheb(here, p) for p in spots.values()) >= FLEE_FAR_R:
                            # far from them, and they're out of view: a way clear of where they were last seen, not
                            # a stand (live 2026-11-10 22:33:09-22 on Tidal Tomb level 2: 13 s "looking again" at
                            # (6852, 2012), a scourgeon on him 100 -> 46 and its Pressure, until Silent Assassin came
                            # back and chased him into the gate pocket, dead; their run since makes every way pass
                            # them a few seconds on, so the stand lasted till they came)
                            alt = self.last_seen_way(st, spots, gates or (gate,)) if self.out_of_view(spots) else None
                            if alt is None:
                                say(f"{head}: the way passes {who} at {xy}; {FLEE_FAR_R}+ tiles from them "
                                    f"here, looking again")
                                self.flee_hold(FLEE_HOLD_S)
                                continue
                            say(f"{head}: the way passes {who} at {xy}, out of view; "
                                + (f"to the one at {alt[0]} instead" if alt[0] != gate else "on")
                                + ", its way clear of where they were last seen")
                            gate, near = unseen[0] = alt
                            goal, off_route = near, False
                        else:
                            say(f"{head}: no way round {who} at {xy} ({cheb(here, xy)} tiles off) "
                                f"{'left' if fleeing else f'after {FLEE_MAX_S:.0f} s'}: past them, round them as "
                                f"far as the way allows")
                    elif shelter is not None and path is None:
                        goal, label = shelter
                if not self.flight_guarded and (not leg["past"] or self.ranged_fight(st)) and self.rope_worth(st) \
                        and self.rope_jump(goal, spots, off_route=off_route):
                    continue
                leg["start"], leg["known"] = self.mover.steps, set(spots)
                try:
                    why = self.mover.walk_to(lambda: goal, 0, label, urgent=True,
                                             max_moves=max(250, 3 * self.out_steps), stop=stop)
                except WalkFailed as e:
                    if goal == near:
                        st = self.link.state()
                        field = self.field_cut(st, near)
                        if field is not None and (alt := self.open_gate(st, gate, gates, choose)) is not None:
                            say(f"{head}: {e}: a {combat.item_name(field) or 'field'} at ({field['x']}, "
                                f"{field['y']}) cuts the way; to the one at {alt[0]} instead, its way open and clear "
                                f"of them")
                            gate, near = alt
                            unstick(f"to the one at {gate}")
                            continue
                        if field is None and choose is not None and (alt := choose(st)) is not None \
                                and alt[0] != gate and alt[0] not in blocked:
                            blocked.add(gate)
                            say(f"{head}: {e}; to the one at {alt[0]} instead")
                            gate, near = alt[0], alt[1]
                            unstick(f"to the one at {gate}")
                            continue
                        if field is None:
                            # live 2026-10-22 22:03:06: "no route from (5223, 657)" on a stair with Flat Lander on it
                            # ended the run there, Logan alive at 50/100 and no potion or vet more; the refused steps
                            # expire
                            near_fails += 1
                            if near_fails > FLEE_NEAR_FAILS:
                                raise
                            why = f"{e}; looking again ({near_fails} of {FLEE_NEAR_FAILS})"
                        else:
                            # live 2026-10-30 23:43:31.19 Silent Assassin's Wall of Stone across the east wing's only
                            # corridor west: no route; it goes, so no count against the flight
                            why = (f"{e}: a {combat.item_name(field) or 'field'} at ({field['x']}, {field['y']}) cuts "
                                   f"the way; looking again till it goes")
                        if stuck["why"] is None:
                            # blocked: no other gate either; the pets on him while we keep from him (live 2026-11-30
                            # 16:49:59-16:50:11 the pets only followed Logan's cover legs until the user took over)
                            stuck["at"] = (field["x"], field["y"]) if field is not None else None
                            stuck["why"] = (f"a {combat.item_name(field) or 'field'} at ({field['x']}, {field['y']}) "
                                            f"across the way to {gate}" if field is not None else f"no route to {gate}")
                            foes = self.lawful_attackers(st)
                            left = self.field_left(field) if field is not None else None
                            plan = ("away from them, the pets not on him: it goes before the heat of battle would"
                                    if left is not None and left < BLOCKED_KILL_LEFT_S else
                                    f"the pets on {foes[0][1]}, away from him meanwhile" if foes else
                                    "away from them meanwhile, the pets on the one attacking us once in sight")
                            log(f"{head}: blocked ({stuck['why']}"
                                + ("" if left is None else f", ~{left:.0f} s to go")
                                + f"; no other gate's way open and clear of them): {plan}")
                        stuck["item"] = field
                        # never standing in their spells meanwhile (live 23:43:32-36 6 looks in 4.7 s, dead): the tile
                        # in reach fewest of them see, else farther from them (cover_tile)
                        found = self.cover_tile(st, self.hostile_spots(st), failed)
                        if found is not None:
                            tile, n0, n1, lured = found
                            what = "out of their sight" if n1 == 0 else \
                                "out of the sight of more of them" if n1 < n0 else "away from them"
                            cover = (tile, what)
                            log(f"{why}; {what} meanwhile, toward {tile} (seen by {n0} -> {n1}"
                                + (f"; {', '.join(lured)} on his way after us" if lured else "") + ")")
                            continue
                        if self.flight_area_step(st, self.hostile_spots(st), failed):
                            continue
                        if field is None:
                            log(f"{why}; nowhere better in reach")
                        else:
                            say(f"{why}; nowhere better in reach")
                        self.pets_on_attacker(st, self.field_left(field) if field is not None else None)
                        self.flee_hold(FLEE_HOLD_S)
                        continue
                    log(f"away from them: {e}")
                    failed.add(goal)
                    continue
                if goal == near and stuck["why"] is not None and (stuck["at"] is None or opened(self.link.state())):
                    unstick(f"the way from {here} is open again")
                if why == "through the gate" or (not why and goal == near
                                                     and (teleporter or self.hob_left(self.link.state()) <= 0)):
                    return gate, near
            unstick("the flight's legs spent")
            return gate, near
        finally:
            self.hostile_zones({})
            self.flight_guard_end("at the gate")

    def through_gate(self, gate, t_walk: float, through) -> dict | None:
        """The walk to the leave gate went through it (`through`: a jump from beside it to more than
        GATE_THROUGH_R away): moongate.travel's success, else None. Live 20261017 16:38:56.8 the hurt walk
        stepped onto the gate's tile (5203, 703) and came out at Totem; the walk's stop then read "healed to
        93/100" there, called the leave off, and the run went back to hunting at Totem, the pets in the
        Mausoleum."""
        st = self.link.state()
        here = self.pos(st)
        if not through(st):
            return None
        log(f"to the moongate: through it on the way, at {tuple(here[:2])}")
        return {"ok": True, "from": list(gate), "to": list(here[:3]), "dest": self.args.gate_dest,
                "elapsed_s": round(time.monotonic() - t_walk, 2), "walked_through": True}

    def leave_by_recall(self, st, why, severity):
        """Leave by recalling to --leave-recall's default rune (recall_home), at once and
        before any bookkeeping: a target cursor up is cancelled first (drop_cursor), no
        war mode toggle or walk unless the planned end (severity info). With --leave-gate the
        moongate first (no recall in a dungeon but near a gold gate), then the recall from where
        it took us. Then the usual `threat` juncture and `leave` event (with the recall), the
        visit row, and at home the bank (--bank-gold). A gate or recall that doesn't land stops
        the run."""
        t_fire, pos = time.monotonic(), self.pos(st)
        data = {"why": why, "hits": [st["world"]["self"].get("hits"), st["world"]["self"].get("hits_max")],
                "attackers": self.attackers(st), "visit": self.visit_n, "kills": self.totals["kills"],
                "route_steps": self.out_steps}
        picked = False
        if len(self.leave_gates) > 1 and severity in PLANNED:
            # the easiest gate from here (user 2026-10-31: "if its time to leave it could leave by the easiest gate to
            # get to"), in the LEAVING line; a leave to survive first drops the cursor and disengages, leave_by_gate
            # chooses after (three routes planned take ~0.2 s on Tidal Tomb level 1), as it does a level up
            # (--leave-via: none in reach yet)
            way, pick = self.pick_gate(st)
            if way is not None:
                self.leave_gate, picked = way["gate"], True
                data["gate_choice"] = pick
        log(f"LEAVING by the moongate at {self.leave_gate}: {why}; {data['gate_choice']}" if picked else
            f"LEAVING by {'the moongate' if self.leave_gates else 'recall'}: {why}")
        self.fleeing = True
        self.gathering_leave = self.gathers(st, severity) and not (self.gather or {}).get("gave_up")
        try:
            cancelled = self.drop_cursor()
            self.disengage("fled" if severity not in PLANNED else "ended")
            self.doing("leave", f"Leaving: {why}", self.leave_gate if self.leave_gates else self.recall_spot)
            if severity in PLANNED and self.war_mode(st, False):
                self.human.wait("hotkey")
            if self.team is not None and not self.leave_gates:
                self.team.follow(severity)
            data["react_s"] = round(time.monotonic() - t_fire, 2)
            gate = None
            if self.leave_gates:
                gate = data["gate"] = self.leave_by_gate(severity, picked)
                if gate.get("called_off"):
                    log(f"leave called off at {tuple(gate['from'])}: {gate['called_off']}; back to the pets")
                    self.memory.job_event("hunt", "leave_called_off", {**data, "called_off": gate["called_off"]},
                                          **self._where(self.state()))
                    self.left_why = None
                    if self.team is not None and self.team.user_said(t_fire) is None:
                        # the pets on "All Follow Me" since the leave fight nothing: guard again at once, past the
                        # guard's 8 s (live hunt-20261021-091743-38b6 09:49:34 called off, the countess on us, no
                        # "All Guard Me" until her kill at 09:49:53; user 2026-10-21); told to fight by hand, they are
                        # on it (leave_hold): no command over the user's
                        self.team.guard_t = -1e9
                        self.team.guard()
                        self.team.rejoin(self.state())
                    return "called off"
                if gate["ok"] and self.team is not None:
                    self.team.landed(self.state(), "gate")
            res = self.recall_home(severity not in PLANNED) if gate is None or gate["ok"] else \
                {"ok": False, "failure": f"moongate: {gate.get('error')}"}
        finally:
            self.fleeing = self.gathering_leave = False
        data.update(cursor_cancelled=cancelled,
                    recall={k: res.get(k) for k in ("ok", "method", "from", "to", "elapsed_s", "attempts",
                                                    "failure", "refused", "walked_first")})
        if res["ok"]:
            data["out_s"] = round(time.monotonic() - t_fire, 1)     # the way out: the return's T (hunt_return)
        if severity not in PLANNED:
            # the way out the leave took: with --leave-gate the moongate, the recall only after it from where the gate
            # put us (live hunt-20261223-232703-2cd5 23:37:47 left by the moongate, the juncture said "by recall")
            way = f"the moongate at {tuple(self.leave_gate)}" if self.leave_gates else "recall"
            self.memory.juncture("hunt", "threat", f"Leaving the hunt by {way}: {why}"
                                 + ("" if res["ok"] else f" (recall failed: {res['failure']})"), severity, data)
        self.memory.job_event("hunt", "leave", data, **self._where(st))
        self.count("leaves")
        if self.crawl is not None:
            self.crawl.on_leave(pos, severity not in PLANNED)
        if severity == "urgent":
            self.pk_left_t = time.monotonic()
        self.end_visit(why)
        if not res["ok"]:
            # dead on the way out: the death juncture first (live 2026-10-22 22:03:06 "recall home failed (moongate: to
            # the moongate: no route from (5223, 657))" with Logan dead beside Flat Lander and no `death` posted)
            st = self.link.state()
            if threats.is_dead(st) or st["world"]["self"].get("dead"):
                self.died(st, f"ghost body (leaving: {why})")
            raise Abort(f"recall home failed ({res['failure']}) after: {why}")
        self.home_landed(res)

    def home_landed(self, res: dict | None):
        """Home after a recall (`res`: its result; None: we were home already, --go-home): the weapon back in hand,
        the pets' landing check, then the bank (--bank-gold) and the drop-off (--drop-off)."""
        if res is not None:
            log(f"recalled home to {tuple(res['to'])} ({res['method']}, {res['elapsed_s']} s)")
            self.rearm(self.state())            # a recall knocks an arcane staff into the pack
            if self.team is not None:
                self.team.landed(self.state(), "home")
        if self.args.bank_gold:
            self.bank()
        if self.args.drop_off:
            self.drop_off()

    def drop_off(self):
        """--drop-off, home after a recall (Logan Wolf's default rune lands in the house): at home (home.at_home)
        walk to the homes.json `landing` tile and run the drop-off there (dropoff.run: the user's Razor 'New Drop
        Off', then homes.json `dropoff.to_chest` items into the chest). The run goes back in from the house. A
        drop-off that can't run (not at home, an item out of reach, a container that won't open) ends the run there
        with the load (Abort: task_failed at home, a `dropoff` job event either way): going back in with it carries
        home's whole take into the dungeon again (live 2026-10-21 22:32:36-22:32:40: 25.5k gp back to Maus Near 2
        after "a treasure map tome … isn't in view within 2 tiles"; the user paused the gate and took him home)."""
        st = self.state()
        home = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        if not home or not home.get("dropoff"):
            return
        bags = self.loot_bags(st)
        before, t0 = hunt_return.carried(st, self.prices, bags), time.monotonic()
        self.doing("store", "Dropping off the loot at home")
        try:
            pos = self.pos(st)
            facet = (st["world"].get("self") or {}).get("map")
            if not home_mod.at_home(pos, facet, home):
                raise dropoff.DropoffError(f"not at home ({tuple(pos[:2])} facet {facet}; the house is at "
                                           f"{tuple(home['landing'][:2])} facet {home['facet']})")
            landing = tuple(home["landing"][:2])
            if tuple(self.pos(self.state())[:2]) != landing:
                self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
            plan = home["dropoff"]
            if self.args.winterlands and not self.finished() and plan.get("to_chest"):
                # sessions left: the tickets stay in the pack for them (user 2026-12-20: "it needs to not do that between
                # consecutive Winterlands sessions"; live 00:31:26 the drop-off put the 4 left into the chest)
                tc = plan["to_chest"]
                plan = {**plan, "to_chest": {
                    **tc, "names": [n for n in tc.get("names") or () if not winterlands.TICKET.search(n)],
                    "graphics": [g for g in tc.get("graphics") or ()
                                 if str(g).lower() != f"0x{winterlands.TICKET_GRAPHIC:04x}"]}}
            out = dropoff.run(escape_mod.LinkIO(self.link), self.human, plan, bags=bags,
                              looted=self.loot_items)
        except (dropoff.DropoffError, Abort) as e:
            self.memory.job_event("hunt", "dropoff", {"ok": False, "error": str(e), "carried": before,
                                                      "elapsed_s": round(time.monotonic() - t0, 1)},
                                  **self._where(self.state()))
            raise Abort(f"drop-off failed at home with {before['total']} gp carried: {e}") from e
        after = hunt_return.carried(self.state(), self.prices, bags)
        # gold and the items' priced value apart: an XP-farm visit carries no gold, only items (live 2026-12-12 16:10:00
        # "56280 gp carried" read as gold by the Seer)
        log(f"drop-off: {before['total']} gp carried (gold {before['gold']}, items {before['items_gp']}) -> "
            f"{after['total']} (" + "; ".join(
            f"{s['name'].split(' [')[0]}: {' / '.join(s['lines']) or '-'}" for s in out["steps"]) + ")"
            + (f"; into the chest: {', '.join(f'{c['amount']} {c['name']}' for c in out['chest'])}"
               if out["chest"] else "")
            + (f"; opened the loot bag {', '.join(out['opened'])} for them" if out.get("opened") else ""))
        if out.get("error"):          # the run goes on with what stayed in the pack; the Seer tells the user
            log(f"drop-off incomplete: {out['error']}")
        self.totals["banked"] += max(0, before["gold"] - after["gold"])   # into the deposit safe (jobs.banked_gold)
        self.memory.job_event("hunt", "dropoff", {"ok": out["ok"], "error": out.get("error"), "carried": before,
                                                  "left": after, "chest": out["chest"],
                                                  "elapsed_s": round(time.monotonic() - t0, 1)},
                              **self._where(self.state()))

    def repair_gear(self):
        """--repair, before each recall in: at home (home.at_home) with a homes.json `repair_bench`, double-click it
        (repair.run; from the landing tile when the bench is out of reach), which repairs every worn item and every
        item in the pack: the armor, the instruments' uses (user 2026-10-27: "double click the repair bench before
        each trip into a dungeon to repair our equipment (instrument and armor)"). Away from home: no bench, a log
        line. An empty bench: a low_supplies juncture (item `repair bench charges`) and the run ends at home, like
        the other pre-trip checks (an instrument at 0 uses is lost: live 2026-10-25 17:24:23 the only one broke on
        Maus 3). A bench that doesn't answer ends the run there too. A `repair` job event either way. True when the
        bench answered (everything worn and in the pack at full: shelve_spares may go on)."""
        if not self.args.repair:
            return False
        st = self.state()
        home = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        if not home or not home.get("repair_bench"):
            return False
        bench = home["repair_bench"]
        pos, facet = self.pos(st), (st["world"].get("self") or {}).get("map")
        if not home_mod.at_home(pos, facet, home):
            log(f"repair: not at home ({tuple(pos[:2])} facet {facet}): going in without the house's repair bench")
            return False
        self.doing("equip", "Repairing the gear at the repair bench")
        t0 = time.monotonic()
        try:
            if max(abs(bench["pos"][0] - pos[0]), abs(bench["pos"][1] - pos[1])) > repair.RANGE:
                landing = tuple(home["landing"][:2])
                self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
            out = repair.run(escape_mod.LinkIO(self.link), self.human, bench)
        except (repair.RepairError, Abort) as e:
            self.memory.job_event("hunt", "repair", {"ok": False, "error": str(e),
                                                     "elapsed_s": round(time.monotonic() - t0, 1)},
                                  **self._where(self.state()))
            raise Abort(f"repair bench: {e}; not going in (--no-repair to go without)") from e
        self.memory.job_event("hunt", "repair", {"ok": out["ok"], "repaired": out["repaired"], "line": out["line"],
                                                 "elapsed_s": round(time.monotonic() - t0, 1)},
                              **self._where(self.state()))
        log(f"repair bench: {out['line']}")
        if out["empty"]:
            self.memory.juncture("hunt", "low_supplies", "The repair bench is out of charges: not going in",
                                 "attention", {"item": "repair bench charges", "bench": bench["serial"]})
            raise Abort("the repair bench is out of charges (a repair kit on it adds uses): not going in "
                        "(--no-repair to go without)")
        return True

    def spare_armor(self, st) -> list[int]:
        """The armor a corpse run took back (loot_own: CORPSE_SPARES_KEY) still in the pack (any bag depth, not worn),
        once the re-gear dressed us from the shelf (user 2026-12-16: "After a corpse run the runner needs to repair the
        gear in the backpack and restock it to the supply shelf. Right now the platemail set is sitting in our
        backpack"). Only those: other armor in the pack is the user's kit (live 16:42:27 the Kasa 0x4097783F was taken
        for a spare). None while a layer of the saved suit (regear.armor_layers) is empty: the re-gear wants that
        piece; none with no outfit saved. Serials no longer in the pack drop off the record."""
        key = charsel.meta_key(CORPSE_SPARES_KEY, self.memory.char_serial)
        took = set(json.loads(task_wrap.meta_get(self.memory, key) or "[]"))
        if not took:
            return []
        here = {s for s, _ in regear_mod._pack_items(st)}
        if took - here:
            task_wrap.meta_set(self.memory, key, json.dumps(sorted(took & here)) if took & here else None)
        on = regear_mod.worn(st)
        suit = regear_mod.armor_layers(regear_mod.load_outfit(self.memory, self.me(st)))
        if not suit or any(layer not in on for layer in suit):
            return []
        return sorted(took & here)

    def shelve_spares(self):
        """After the repair bench repaired everything (repair_gear True), onto the home's storage shelf, each dragged
        and dropped onto it (shelf.restock_item; user 2026-12-16: "Full durability (i.e. it has been repaired) armor
        single pieces can just be dragged and dropped onto the shelf"; the Restock cursor wants a container): each crook other than the one known
        active (regear.CROOK_KEY; none when no crook is known active: which one is spare is unknown then), and the
        spare armor (spare_armor: the corpse run's suit). A refusal is logged and the item stays in the pack; the run
        goes on."""
        st = self.state()
        spares = []
        if self.team is not None:
            active = regear_mod.load_crook(self.memory, self.me(st))
            have = regear_mod.crooks(st)
            if active is not None and regear_mod._id(active) in have:
                spares = [(s, "crook") for s in have if s != regear_mod._id(active)]
        spares += [(s, "armor") for s in self.spare_armor(st)]
        if not spares:
            return
        home = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        serial = regear_mod.plan_for(st, self.memory, home)["shelf"] if home else None
        if serial is None:
            log("spare crooks: no storage shelf at home (homes.json dropoff); left in the pack")
            return
        landing = tuple(home["landing"][:2])
        if tuple(self.pos(st)[:2]) != landing:
            self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
        for s, what in spares:
            self.doing("store", f"The spare {what} 0x{s:08X} onto the shelf")
            try:
                out = shelf.restock_item(escape_mod.LinkIO(self.link), self.human, serial, s)
            except shelf.ShelfError as e:
                log(f"spare {what} 0x{s:08X}: the shelf: {e}; left in the pack")
                continue
            log(f"spare {what} 0x{s:08X} onto the storage shelf: " + ("; ".join(out["restocked"]) or "no line")
                + ("" if out["ok"] else "; still in the pack"))
            self.memory.job_event("hunt", "shelve", {"item": f"0x{s:08X}", "ok": out["ok"],
                                                     "lines": out["restocked"]}, **self._where(self.state()))

    def return_reason(self, st):
        """(why, "return") when the carried value reaches V* (hunt_return: r, h and the trip from this place's visits,
        --return-at auto) or --return-at N gold, or the pack is within LOOT_WEIGHT_MARGIN of full, or a gold pile had no
        room in it (gold_no_room, until we are lighter), or the room left is under one kill's gold here (gold_room; with
        GOLD_ROOM_HOME_KILLS, and the kills expected on the way home: home_kills); else None. `weight_due` when the reason
        is the pack's weight: "full" (no room for one kill's gold: hunt_home's rush), "home" (room for one, not for the
        kills on the way home too); else None. Only between fights (tick)."""
        self.weight_due = None
        if self.args.leave_recall is None or self.args.return_at == "off" or self.args.winterlands:
            return None
        me = st["world"]["self"]
        wmax, w = weight_max(me), me.get("weight") or 0
        if self.args.xp_farm:     # no gold: a full pack only
            if wmax and w >= wmax - LOOT_WEIGHT_MARGIN:
                self.weight_due = "full"
                return f"taking the loot home: the pack is full ({w}/{wmax} stones)", "return"
            return None
        if self.gold_no_room is not None and w < self.gold_no_room:
            self.gold_no_room = None      # lighter since (the drop-off)
        if wmax and w >= wmax - LOOT_WEIGHT_MARGIN:
            self.weight_due = "full"
            return f"taking the loot home: the pack is full ({me.get('weight')}/{wmax} stones)", "return"
        if wmax and self.gold_no_room is not None:
            # live 2026-11-12 11:10-11:12 (hunt-20261112-102724-f592): 435/450, every corpse's gold left behind
            self.weight_due = "full"
            return f"taking the loot home: no room for gold ({w}/{wmax} stones)", "return"
        if wmax and self.gold_room:
            more, steps = self.home_kills(st)
            need = math.ceil(self.gold_room * (1 + more))
            if w + need > wmax - LOOT_WEIGHT_MARGIN:
                # the next kill's gold wouldn't fit: its time spent for nothing (P0, P18). Run review
                # hunt-20261219-130056-6097: TT 3 at 437/450, 11 stones of room, a greater razorfin's ~2,900 gold (29
                # stones) left on its corpse, the leave only after it
                self.weight_due = "full" if w + self.gold_room > wmax - LOOT_WEIGHT_MARGIN else "home"
                home = f" and ~{more:.1f} more on the {steps} route steps home" if more else ""
                return (f"taking the loot home: room for {max(0, wmax - LOOT_WEIGHT_MARGIN - w)} stones of gold, under "
                        f"one kill's here{home} ({need} stones, {(self.return_model or {}).get('gold_pile')} gold a "
                        f"kill) ({w}/{wmax} stones)", "return")
        c = hunt_return.carried(st, self.prices, self.loot_bags(st))
        m = self.return_model or {}
        if self.gold_cut is not None and self.visit_t0 is not None:
            # the marginal value theorem: stay while the items alone bring more a minute than this load has since the
            # recall in (the walk in's gold too) with the way home and the drop-off still to come; GOLD_CUT_MIN_S of
            # items first, so one corpse's luck doesn't decide it
            now = time.monotonic()
            since = (now - self.gold_cut[0]) / 60.0
            if since * 60.0 >= GOLD_CUT_MIN_S:
                rate = (c["total"] - self.gold_cut[1]) / since
                trip = m.get("trip") or {}
                t0, floor, rest = (*self.cycle, trip.get("out", 0) + trip.get("dropoff", 0)) if self.cycle \
                    else (self.visit_t0, self.return_floor, m.get("trip_min") or 0)
                avg = (c["total"] - floor) / ((now - t0) / 60.0 + rest)
                if rate < avg:
                    return (f"taking the loot home: the items alone {rate:.0f} gp/min since the gold stopped "
                            f"({since:.1f} min), under the visit's {avg:.0f} gp/min with the trip", "return")
        target = m.get("v_star") if self.args.return_at == "auto" else int(self.args.return_at)
        # what this visit added: a load the drop-off couldn't take (no room, an error, --no-drop-off) would send us
        # home again at once, every visit (simulator: the 16k the scenario starts with)
        if not target or c["total"] - self.return_floor < target:
            return None
        how = (f"V* {target} from {m['r']:.0f} gold/min, a death every {1 / m['h']:.0f} min on the level, "
               f"{m['trip_min']:g} min out and back" if self.args.return_at == "auto" else f"--return-at {target}")
        floor = f", {self.return_floor} of it from before this visit" if self.return_floor else ""
        return (f"taking the loot home: {c['total']} gp carried (gold {c['gold']}, items {c['items_gp']}{floor}) "
                f">= {how}", "return")

    def enter_by_recall(self) -> bool:
        """recall_in; a hostile player on the walk in that sent us home by a gold moongate (WalkInFled): back in
        once ready_to_go_back allows. False when the run ends at home meanwhile."""
        while True:
            try:
                self.recall_in()
                return True
            except WalkInFled as e:
                if not self.ready_to_go_back(e.why, "urgent"):
                    return False

    def recall_in(self):
        """Recall to --enter-recall's rune --enter-rune (its default without one), then the walk in (--enter-via).
        The first arrival is the hunt: --spot, --fight-spot and --recall-spot default to it."""
        book, rune = self.args.enter_recall, self.args.enter_rune
        if self.args.winterlands:
            self.winterlands_ticket()
        self.regear()
        self.check_pouch()
        repaired = self.repair_gear()
        if repaired:
            self.shelve_spares()
        self.top_up()
        self.check_aspect()
        self.check_instrument()
        self.check_vet()
        self.check_potions()
        self.check_charges()
        self.save_outfit()
        self.spin_before_recall()
        if self.team is not None:
            self.team.follow()
        self.doing("enter", f"Recalling to {rune or 'the default rune'}")
        self.in_t = time.monotonic()        # the way in: the return's T (hunt_return), the visit row's in_s
        self.cycle = (self.in_t, hunt_return.carried(self.link.state(), self.prices,
                                                     self.loot_bags(self.link.state()))["total"])
        self.human.wait("use")
        res = self.recall(book, rune, False, "in")
        if not res["ok"]:
            raise Abort(f"recall to {rune or 'the default rune'} failed: {res['failure']} {res.get('error') or ''}")
        log(f"recalled to {rune or 'the default rune'} at {tuple(self.pos(self.link.state())[:2])} "
            f"({res['method']}, {res['elapsed_s']} s)")
        self.attack_scan = len(self.link.events)     # "... is attacking you!" from before the recall is old news
        if self.args.enter_via:
            self.walk_in([tuple(t) for t in self.args.enter_via])
        if self.args.winterlands:
            self.winterlands_enter()
        arrival = tuple(self.pos(self.link.state())[:2])
        if self.spot is None:
            self.spot = arrival
            self.fight_spot = self.fight_spot or arrival
            self.recall_spot = self.recall_spot or arrival
            log(f"the hunt: arrival {arrival}, fight spot {self.fight_spot}, recall spot {self.recall_spot}")
        if not self.at_hunt(self.state()):
            raise Abort(f"the recall put us at {arrival}, not near the spot {self.spot}")
        self.rearm(self.state())            # the recall knocked an arcane staff into the pack: before any attack
        if self.team is not None:
            self.team.landed(self.state(), "in")

    def regear_home(self, st) -> dict | None:
        """The character's home when --regear (--pets) runs there and we stand in it (by `st`, the state given), else
        None. The callers ask it of the last read first (Link.last): away from home no state is read for the re-gear
        (a read is a step of the simulator's clock: its runs must not change)."""
        if not self.args.regear or self.team is None or st is None:
            return None
        home = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        if not home or not home_mod.at_home(self.pos(st), (st["world"].get("self") or {}).get("map"), home):
            return None
        return home

    def regear_recall(self, rune: str | None) -> dict:
        """The re-gear's stable trip: out with --enter-recall's book to `rune`, home (None) by --leave-recall's
        default rune."""
        if rune is None:
            return self.recall(self.args.leave_recall, None, False, "home")
        return self.recall(self.args.enter_recall, rune, False, "stable")

    def regear_walk(self, tile, within: int):
        self.mover.walk_to(lambda: tuple(tile), within, "to the stablemaster")

    def regear(self):
        """--regear (default on with --pets; user 2026-12-13: "a shift effectively ends when Logan dies"), at home before
        each recall in, ahead of the repair bench and the kit checks so they then pass: when regear.needs finds
        something missing (the saved outfit's items in the pack, an empty armor layer, a crook in hand, no spellbook in
        hand, an aspect's hue off, no instrument, a crook in the backpack root, pets not here or dead), regear.regear
        puts it right (docs/HUNT_LOOP.md "The re-gear at home"); nothing missing: nothing opened or sent. A step that
        leaves the kit short ends the run at home: a low_supplies juncture naming the item (pets: pet_left_behind) and
        Abort. The weapon kept in hand (rearm) becomes what the hands hold afterwards (the spellbook, not the crook)."""
        if self.regear_home(getattr(self.link, "last", None)) is None:
            return
        st = self.state()
        home = self.regear_home(st)
        if home is None:
            return
        plan = regear_mod.plan_for(st, self.memory, home, bards=self.team.bards(), pets=self.team.roster or None)
        # the user's aspect on the book or the armor (another hue than the saved one) is the one to put back after a
        # death from now on: saved, never overwritten (user 2026-12-15, docs/HUNT_LOOP.md "The re-gear at home")
        kept = regear_mod.adopt(st, plan["outfit"])
        if kept:
            log(f"re-gear at home: {'; '.join(kept)}")
            if regear_mod.save_outfit(self.memory, self.me(st), plan["outfit"]):
                log(f"re-gear: the outfit saved: {regear_mod.summary(plan['outfit'])}")
        need = regear_mod.needs(st, plan)
        if not need:
            return
        log(f"re-gear at home: {'; '.join(need)}")
        self.doing("equip", "Re-gearing at home")
        t0 = time.monotonic()
        landing = tuple(home["landing"][:2])
        if tuple(self.pos(st)[:2]) != landing:     # the vault and the shelf are within reach of the landing tile
            self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
        try:
            out = regear_mod.regear(escape_mod.LinkIO(self.link), self.human, plan, log=log,
                                    recall=self.regear_recall, walk=self.regear_walk)
        except regear_mod.RegearError as e:
            self.regear_failed(e, need, t0, "not going in")
        st = self.state()
        regear_mod.save_crook(self.memory, self.me(st), out.get("crook"))
        self.weapon = self.worn_weapon(st)
        self.memory.job_event("hunt", "regear", {"ok": True, "needs": need, "done": out["done"],
                                                 "elapsed_s": round(time.monotonic() - t0, 1)}, **self._where(st))
        log(f"re-gear done ({time.monotonic() - t0:.0f} s): {len(out['done'])} step(s)")

    def regear_failed(self, e, need: list, t0: float, then: str):
        """A re-gear step left the kit short: its job event, the juncture (pets: pet_left_behind, else low_supplies
        naming the item) and Abort."""
        st = self.state()
        self.memory.job_event("hunt", "regear", {"ok": False, "needs": need, "done": e.done, "error": str(e),
                                                 "item": e.item, "elapsed_s": round(time.monotonic() - t0, 1)},
                              **self._where(st))
        if e.pets:
            self.memory.juncture("hunt", "pet_left_behind", f"Re-gear: {e}; {then}", "urgent",
                                 {"why": str(e), "leg": "regear"})
        else:
            self.memory.juncture("hunt", "low_supplies", f"Re-gear: {e}; {then}", "attention",
                                 {"item": e.item or "kit", "why": str(e)})
        raise Abort(f"re-gear: {e}; {then} (--no-regear to go without)") from e

    def stable_first(self, st) -> bool:
        """--regear at a run's start at home (setup, before the roster is claimed): the saved roster's pets not in
        view are retrieved from the stablemaster first (regear.fetch_pets), so the team claims them. A failure is
        logged (a pet_left_behind juncture) and the run goes on with the pets in view (the roster may be another
        one now). True when the trip was tried (the caller reads the state again).
        A pet beside us that isn't the saved roster's (tamed, or a not-yet-tagged one tamer.untagged_near would look
        at) means the user brought another team for this run (user 2026-12-18: "it's supposed to go with whatever pets
        I have with Logan"): no trip then, the saved roster's stay where they are (live hunt-20261218-234847-ee7b
        fetched Bussin and AlaFlambe from the stable with ScarletUOhansson and FlUOrencePugh beside him, and left them
        loose at the guild house). Part of the saved roster beside us and none else (one pet back after a death): the
        rest is fetched."""
        if self.args.go_home or self.args.enter_recall is None or self.is_dead(st):
            return False
        home = self.regear_home(st)
        if home is None:
            return False
        plan = regear_mod.plan_for(st, self.memory, home, bards=False)
        gone = regear_mod.missing_pets(st, plan["pets"]) if regear_mod.backpack(st) is not None else []
        if not gone:
            return False
        pos = self.pos(st)
        saved = {serial_of(p["serial"]) for p in plan["pets"]}
        other = [s for s in [*tamer.resolve(st["world"], pos, [], ())[0], *tamer.untagged_near(st["world"], pos)]
                 if s not in saved]
        if other:
            log("re-gear at the start: the pets beside us are this run's; not fetching the saved roster's "
                + ", ".join(p.get("name") or p["serial"] for p in gone) + " from the stable")
            return False
        need = ["pets not here: " + ", ".join(p.get("name") or p["serial"] for p in gone)]
        log(f"re-gear at the start: {need[0]}")
        self.doing("equip", "Fetching the pets from the stablemaster")
        t0 = time.monotonic()
        try:
            out = regear_mod.fetch_pets(escape_mod.LinkIO(self.link), self.human, plan, log=log,
                                        recall=self.regear_recall, walk=self.regear_walk)
        except regear_mod.RegearError as e:
            self.memory.job_event("hunt", "regear", {"ok": False, "needs": need, "done": e.done, "error": str(e),
                                                     "elapsed_s": round(time.monotonic() - t0, 1)},
                                  **self._where(self.state()))
            self.memory.juncture("hunt", "pet_left_behind", f"Re-gear at the start: {e}", "attention",
                                 {"why": str(e), "leg": "start"})
            log(f"re-gear at the start: {e}; going on with the pets in view")
            return True
        self.memory.job_event("hunt", "regear", {"ok": True, "needs": need, "done": out["done"],
                                                 "elapsed_s": round(time.monotonic() - t0, 1)},
                              **self._where(self.state()))
        return True

    def save_outfit(self):
        """--regear, at home with the kit whole after the checks (the armor aspect on: check_aspect passed; an
        instrument when the bard skills are on; the spellbook in hand): the outfit for the re-gear (regear.outfit_of:
        worn layers, armor, the aspects' hues from check_aspect's menu, the spellbook, the bag, the run's pets) into
        the store's meta, logged when it changed."""
        if self.regear_home(getattr(self.link, "last", None)) is None \
                or (self.args.armor_aspect and self.aspect_menu is None):
            return
        st = self.state()
        if self.regear_home(st) is None:
            return
        on, items = regear_mod.worn(st), st["world"]["items"]
        held = items.get(key_of(on[combat.LAYER_ONE_HANDED])) or {} if combat.LAYER_ONE_HANDED in on else {}
        if not regear_mod.is_spellbook(held) or (self.team.bards() and self.team.instrument(st) is None):
            return
        secs = (self.aspect_menu or {}).get("sections") or {}
        outfit = regear_mod.outfit_of(st, armor_hue=(secs.get("armor") or {}).get("hue"),
                                      book_hue=(secs.get("spellbook") or {}).get("hue"), pets=self.team.roster,
                                      book_aspect=(secs.get("spellbook") or {}).get("aspect"))
        # a plain book (its aspect ran out, or off after a death): its last aspect stays the one to put back
        old = (regear_mod.load_outfit(self.memory, self.me(st)) or {}).get("spellbook") or {}
        if outfit["spellbook"]["hue"] is None and old.get("serial") == outfit["spellbook"]["serial"]:
            outfit["spellbook"].update(hue=old.get("hue"), aspect=old.get("aspect"))
        if regear_mod.save_outfit(self.memory, self.me(st), outfit):
            log(f"re-gear: the outfit saved: {regear_mod.summary(outfit)}")

    def check_instrument(self):
        """--pets with a bard skill or song on: no recall in without an instrument in the pack (a low_supplies
        juncture, the run ends at home). Live 2026-10-25 17:24:23 Logan's only one, a durable psaltery, broke at a
        Discordance on Maus 3 and the visit went on with no bard skill, area peace in a jam included (user's play
        rules); the Seer: "low_supplies for instrument only fires once the run is inside"."""
        if self.team is None or not self.team.bards() or self.team.instrument(self.state()) is not None:
            return
        self.memory.juncture("hunt", "low_supplies", "No instrument in the pack: not going in", "attention",
                             {"item": "instrument"})
        raise Abort("no instrument in the pack: not going in (the bard skills and songs need one; "
                    "--no-discord --no-peace --no-provoke --no-songs to go without)")

    def check_pouch(self):
        """--pouch-check (on by default; user 2026-12-24: "refuse to enter a dungeon when Logan has no live trapped pouch
        in his pack"): no recall into a dungeon without one (pouch.live, any depth): it breaks a Paralyze (pop_pouch).
        None after the drop-off: one storage shelf Resupply at home, then a low_supplies juncture (item `trapped pouch`)
        and the run ends there. Not for --winterlands, which is no dungeon."""
        if not self.args.pouch_check or self.args.winterlands:
            return

        def has():
            st = self.state()
            return bool(pouch.live(st["world"], self.backpack(st)))
        if has():
            return
        why = "no live trapped pouch in the pack"
        st = self.state()
        me = st["world"].get("self") or {}
        home = home_mod.for_character(me.get("name"))
        serial = next((int(s["serial"], 16) for s in ((home or {}).get("dropoff") or {}).get("steps") or []
                       if "storage shelf" in (s.get("name") or "")), None)
        if serial is not None and home_mod.at_home(self.pos(st), me.get("map"), home):
            self.doing("store", "Taking trapped pouches from the shelf")
            landing = tuple(home["landing"][:2])
            if tuple(self.pos(st)[:2]) != landing:
                self.mover.walk_to(lambda: landing, 0, "to the home landing tile")
            try:
                res = shelf.resupply(escape_mod.LinkIO(self.link), self.human, serial)
                got = "; ".join(res["lines"]) or "no line"
            except shelf.ShelfError as e:
                got = str(e)
            log(f"trapped pouches: none live in the pack; the storage shelf's Resupply: {got}")
            if has():
                return
            why += ", and the storage shelf's Resupply brought none"
        self.memory.juncture("hunt", "low_supplies", f"Trapped pouches: {why}; not going in", "attention",
                             {"item": "trapped pouch", "have": 0, "need": 1})
        raise Abort(f"trapped pouches: {why}; not going in (--no-pouch-check to go without)")

    def check_vet(self):
        """--pets: no recall in under VET_MIN_KILLS + VET_LEAVE_KILLS kills' worth of vet supplies at vet_rate (a
        low_supplies juncture, item `veterinary supplies`; the run ends at home). Live hunt-20261208-175504-fd50 went
        in at 18:47:52 with 14 (the drop-off's Resupply: the shelf had none) and ran out 7 minutes later."""
        if self.team is None:
            return
        have, rate = self.vet_count(self.state()), self.vet_rate()
        trip = VET_MIN_KILLS + VET_LEAVE_KILLS
        need = trip * rate
        log(f"vet supplies: {have} (a trip needs {need:.0f}: {trip} kills x {rate:.2f})")
        if have >= need:
            return
        why = f"vet supplies {have}, under the {need:.0f} a trip needs ({trip} kills x {rate:.2f})"
        self.memory.juncture("hunt", "low_supplies", f"{why}: not going in", "attention",
                             {"item": "veterinary supplies", "have": have, "need": round(need, 1),
                              "rate": round(rate, 2)})
        raise Abort(f"{why}: not going in")

    def check_potions(self):
        """No recall in under potion_floor + VET_MIN_KILLS kills' worth of heal potions (a low_supplies juncture, item
        `heal potions`; the run ends at home). Only with --carry-heal, as potion_leave."""
        if not self.args.carry_heal:
            return
        have, rate = self.potion_count(self.state()), self.potion_rate()
        need = self.potion_floor() + VET_MIN_KILLS * rate
        if have >= need:
            return
        why = f"heal potions {have}, under the {need:.0f} a trip needs"
        self.memory.juncture("hunt", "low_supplies", f"{why}: not going in", "attention",
                             {"item": "heal potions", "have": have, "need": round(need, 1)})
        raise Abort(f"{why}: not going in")

    def top_up(self):
        """--carry-vet / --carry-heal (XP farming's defaults XP_CARRY_VET, XP_CARRY_HEAL), at home before each recall
        in: take what the pack lacks of each out of the house's storage shelf (shelf.retrieve, beyond the loadout the
        drop-off's Resupply gave), CARRY_PROBE first to learn its weight a unit, then the rest as far as the pack keeps
        CARRY_ROOM stones free. Away from home, no homes.json shelf, or the shelf short or silent: a log line and a
        `topup` job event, and the trip goes with what it has (the supply leaves send it home sooner)."""
        want = [(n, g, name) for n, g, name in ((self.args.carry_vet, tamer.VET_SUPPLIES_GRAPHIC, "vet supplies"),
                                                (self.args.carry_heal, healing.HEAL_POTION_GRAPHIC, "heal potions"))
                if n]
        if not want:
            return
        st = self.state()
        home = home_mod.for_character((st["world"].get("self") or {}).get("name"))
        facet = (st["world"].get("self") or {}).get("map")
        if not home or not home_mod.at_home(self.pos(st), facet, home):
            return
        shelf_serial = next((int(s["serial"], 16) for s in (home.get("dropoff") or {}).get("steps") or []
                             if "storage shelf" in (s.get("name") or "")), None)
        if shelf_serial is None:
            log("top-up: no storage shelf in homes.json's drop-off; going with what the pack holds")
            return
        io = escape_mod.LinkIO(self.link)
        for target, graphic, name in want:
            st = self.state()
            have = self.pack_amount(st, graphic)
            if have >= target:
                continue
            self.doing("store", f"Taking {name} from the shelf ({have} of {target})")
            w0 = st["world"]["self"].get("weight")
            took, err = 0, None
            try:
                res = shelf.retrieve(io, self.human, shelf_serial, graphic, min(CARRY_PROBE, target - have))
                took, err = res["got"], res.get("error")
                st = self.state()
                w1, wmax = st["world"]["self"].get("weight"), weight_max(st["world"]["self"])
                rest = target - have - took
                if took and rest > 0 and err is None and w0 is not None and w1 is not None and wmax:
                    unit = max(w1 - w0, 0) / took
                    room = wmax - CARRY_ROOM - w1
                    n = rest if unit <= 0 else min(rest, int(room / unit))
                    if n > 0:
                        res = shelf.retrieve(io, self.human, shelf_serial, graphic, n)
                        took += res["got"]
                        err = res.get("error")
                    elif room <= 0:
                        err = f"the pack at {w1}/{wmax} stones keeps {CARRY_ROOM} free for the loot"
            except shelf.ShelfError as e:
                err = str(e)
            st = self.state()
            now = self.pack_amount(st, graphic)
            log(f"top-up: {name} {have} -> {now} (target {target}; {took} from the shelf 0x{shelf_serial:08X}; "
                f"weight {st['world']['self'].get('weight')}/{weight_max(st['world']['self'])})"
                + (f": {err}" if err else ""))
            self.memory.job_event("hunt", "topup", {"item": name, "have": have, "now": now, "target": target,
                                                    "took": took, "error": err}, **self._where(st))

    def check_aspect(self):
        """--armor-aspect: no recall in without the armor aspect on (user 2026-10-25: "make the runner check aspect
        before a trip and refuse to leave home without it"). The Aspect Mastery menu read ("[aspect", one gump:
        aspects.read) for the essence and the armor section's aspect hue, then the worn pieces (aspects.armor_check).
        Off: a low_supplies juncture (item `armor aspect`) and the run ends at home. Live 2026-10-25 21:16:06 the
        Arcane Essence ran out mid-run ("Your aspect items revert to normal"), Logan's platemail went back to its own
        hue, and the runs went on for two hours without the Command aspect's armor and pet bonuses. The reading is
        kept (essence_reading: the rate and the dungeon's projection, essence_leave); on, but under
        ESSENCE_MIN_KILLS + ESSENCE_LEAVE_KILLS kills' worth at essence_rate: a low_supplies juncture (item
        `arcane essence`) and the run ends at home (live hunt-20261105-185811-1dd8 went in at 20 and ran dry). Enough for
        this trip but not for ESSENCE_TRIPS: the juncture once (`going_in` true), and in."""
        if not self.args.armor_aspect:
            return
        self.human.wait("read")
        try:
            menu = aspects.read(escape_mod.LinkIO(self.link), self.human)
        except aspects.AspectError as e:
            raise Abort(f"the Aspect Mastery menu can't be read: {e}; not going in (--no-armor-aspect to go without)")
        self.aspect_menu = menu
        st = self.state()
        res = aspects.armor_check(menu, st["world"], self.me(st))
        if res["charges"] is not None:
            self.essence_reading(res["charges"])
        if res["ok"]:
            self.essence_recall()
            rate = self.essence_rate()
            trip = ESSENCE_MIN_KILLS + ESSENCE_LEAVE_KILLS
            need = trip * rate
            log(f"armor aspect: {res['aspect']} on {', '.join(res['aspected'])}; {res['charges']} Arcane Essence "
                f"(a trip needs {need:.0f}: {trip} kills x {rate:.1f})")
            if res["charges"] >= ESSENCE_TRIPS * need:
                self.essence_asked = False
                return
            if res["charges"] >= need:
                if not self.essence_asked:
                    self.essence_asked = True
                    why = (f"Arcane Essence {res['charges']}: enough for this trip, not for the next ({need:.0f} a trip: "
                           f"{trip} kills x {rate:.1f})")
                    log(f"low supplies: {why}")
                    self.memory.juncture("hunt", "low_supplies", f"{why}; going in", "attention",
                                         {"item": "arcane essence", "have": res["charges"], "need": round(need, 1),
                                          "rate": round(rate, 2), "going_in": True})
                return
            why = f"Arcane Essence {res['charges']}, under the {need:.0f} a trip needs ({trip} kills x {rate:.1f})"
            self.memory.juncture("hunt", "low_supplies", f"{why}: not going in", "attention",
                                 {"item": "arcane essence", "have": res["charges"], "need": round(need, 1),
                                  "rate": round(rate, 2)})
            raise Abort(f"{why}: not going in (--no-armor-aspect to go without)")
        self.memory.juncture("hunt", "low_supplies", f"Armor aspect off: {res['why']}; not going in", "attention",
                             {"item": "armor aspect", "aspect": res["aspect"], "charges": res["charges"],
                              "plain": res["plain"]})
        raise Abort(f"armor aspect off: {res['why']}; not going in (--no-armor-aspect to go without)")

    def check_charges(self):
        """No recall in without the way home: --enter-recall's and --leave-recall's books read (escape.check_ready, one
        glance each) and a charge for every recall the visit needs (in, and home from the leave), unless Recall can
        be cast (mana and reagents). Short: a low_supplies juncture (item `recall charges`), the run ends at home.
        Live 2026-10-25 17:53:38 the recall home took the tome's last charge and the recall in failed on the spell
        ("reagents") at home; one charge fewer and the home recall would have failed at Totem with the loot."""
        need = {}
        for book in (self.args.enter_recall, self.args.leave_recall):
            if book is not None:
                need[book] = need.get(book, 0) + 1
        for book, n in need.items():
            self.human.wait("read")
            try:
                info = escape_mod.check_ready(escape_mod.LinkIO(self.link), book)
            except escape_mod.RecallError as e:
                raise Abort(f"the book 0x{book:08X} can't be read: {e}; not going in")
            if info["can_cast"] or info["charges"] >= n:
                log(f"{info['kind']} 0x{book:08X}: {info['charges']} recall charge(s)"
                    + (", Recall castable" if info["can_cast"] else ""))
                continue
            self.memory.juncture("hunt", "low_supplies",
                                 f"{info['charges']} recall charge(s) on 0x{book:08X}, {n} needed: not going in",
                                 "attention", {"item": "recall charges", "book": key_of(book),
                                               "charges": info["charges"], "needed": n})
            raise Abort(f"{info['kind']} 0x{book:08X} has {info['charges']} recall charge(s) and Recall can't be "
                        f"cast (mana/reagents): not going in (the way in and home need {n})")

    def resume_inside(self, st):
        """Started inside the dungeon (no recall from here: escape.recall_forbidden) and away from --spot. Live
        2026-10-18 21:29:58: a restart on Maus 3 48 tiles from --spot tried to recall in ("unusable no recall from
        (5209, 689)"). The hunt is the last --enter-via teleporter's known arrival unless --spot says otherwise;
        when the crawl's floor from here holds it, we're on the hunt level: hunt from here. Else the walk in from
        the first --enter-via teleporter we can reach."""
        facet = st["world"]["self"].get("map") or 0
        tiles = [tuple(t) for t in (self.args.enter_via or [])]
        dest = self.memory.teleporters(facet).get(tiles[-1][:2]) if tiles else None
        if self.spot is None and dest is not None:
            arrival = tuple(dest[1:3])
            self.spot, self.fight_spot = arrival, self.fight_spot or arrival
            self.recall_spot = self.recall_spot or arrival
        if self.spot is not None and (self.args.crawl or self.args.crawl_loop):
            c = self.new_crawl()
            try:
                c.setup(st)
            except ValueError as e:
                log(f"crawl: {e}")
            else:
                near = c.floor.nearest(self.spot) if c.floor is not None else None
                if near is not None and cheb(near, self.spot) <= WALK_IN_ARRIVED_R:
                    self.crawl = c
                    log(f"started inside, on the hunt level (the crawl floor from {self.pos(st)[:2]} holds "
                        f"{self.spot}): hunting from here")
                    return
        for k, tile in enumerate(tiles):
            if self.mover.plan(st, nav.within(tile[:2], 0), mobiles=False)[0]:
                log(f"started inside the dungeon at {self.pos(st)[:2]}: the walk in from the teleporter at "
                    f"{tile[0]},{tile[1]}")
                self.walk_in(tiles[k:])
                if self.spot is None:
                    here = tuple(self.pos(self.link.state())[:2])
                    self.spot, self.fight_spot = here, self.fight_spot or here
                    self.recall_spot = self.recall_spot or here
                return
        raise Abort(f"started inside the dungeon at {self.pos(st)[:2]}: not on the hunt level and no --enter-via "
                    f"teleporter in reach (no recall from here)")

    def walk_in(self, tiles):
        """After the recall in (a dungeon lets us recall only beside a gold moongate: user 2026-10-13):
        onto each --enter-via teleporter in order, the pets on 'All Follow Me' the whole way, said once
        before the first leg, as the user does (capture 20261013_204518: "All Guard Me" before the recall,
        "All Follow Me" 8 s after landing, four teleporters, the next "All Guard Me" on the fight level;
        live 22:20:56 a guard said at the landing set them fighting there while Logan walked off alone).
        A pet falling behind (WALK_IN_LAG_R, or out of view) stops the walk: 'All Follow Me' again and
        WALK_IN_PETS_S for it to come; something attacking us or our hits falling stops it too, and the
        pets guard until it's over (walk_in_fight), unless we are within TELE_DASH_R route steps of the
        teleporter: then on and through it (walk_in_dash). Before each step onto a teleporter, every pet within
        reach of it: caution only (user 2026-10-20: on Outlands pets on 'All Follow Me' come through with us while
        in view). The guard comes on the fight level (landed, then care).
        --songs: a song due before each leg and in the walk's quiet stretches (walk_in_stop's SONG_DUE), every one with
        under tamer.SONG_VISIT_RENEW_S left (live 20261013_204518: all three went up on the first level and on the way
        in).
        A hostile player on the way (look, as on the hunt level: player_threat) ends the walk: walk_in_threat.
        The run's end asked for on the way (`ctl stop --after-trip`, --timeout) with a gold moongate in reach: back to it
        and home (walk_in_over, walk_in_end)."""
        self.walking_in, self.walk_in_i, self.walk_in_over_seen = True, 0, False
        self.walk_in_t = time.monotonic()
        if not self.corpse_checked:
            self.corpse_start(self.link.last or self.link.state())   # our corpse on a floor of the way in (corpse_on_way)
        try:
            try:
                self.walk_in_legs(tiles)
                self.walk_in_shut = 0
            except WalkInOver as e:
                self.walk_in_end(e.why, *e.way[:2])
        except PlayerThreat as e:
            self.walking_in = False
            self.walk_in_threat(e.why, tiles)
        finally:
            self.walking_in = False

    def walk_in_over(self, st) -> None:
        """On the walk in, the run's end asked for (finished: `ctl stop --after-trip`; --timeout): WalkInOver with the
        way to the gold moongate gold_gate_way finds within GOLD_GATE_STEPS (the first level's), looked for once a walk
        in; none (past the first teleporter) or no --leave-recall: on through, the wind-down on the hunt level. A
        stop/bail for the walk in's legs (never stops them otherwise). Live 2026-12-06 19:47:55-19:51:48
        (hunt-20261206-165604-605f, Tidal Tomb level 2, a break due at 19:57): the stop came on level 1's fought leg,
        which never read it, and was taken only on level 2."""
        if not self.walking_in or self.walk_in_over_seen or self.args.leave_recall is None \
                or not (self.finished() or self.timed_out()):
            return None
        self.walk_in_over_seen = True
        why = self.finish_why() if self.finished() else "time is up"
        if (way := self.gold_gate_way(st)) is None:
            log(f"walk in: {why}; no gold moongate within {GOLD_GATE_STEPS} steps: on through the teleporters, the "
                f"wind-down on the hunt level")
            return None
        raise WalkInOver(why, way)

    def walk_in_end(self, why, gate, near):
        """WalkInOver: back to beside the gold moongate `gate` (`near`) fought through as a walk in's leg
        (walk_in_fought: the pets on guard, what's in reach killed, a hostile player still PlayerThreat), the recall home
        from there (escape.recall_forbidden allows it only beside a gold gate), the `leave` event, the drop-off
        (home_landed); then WalkInFled, after which ready_to_go_back ends the run at home (the run's end) or goes back in
        (a shut way, walk_in_shut_leave). A recall that doesn't land stops the run."""
        st = self.link.state()
        log(f"LEAVING the walk in by the gold moongate at {gate}: {why}")
        self.doing("leave", f"Back to the gold moongate at {gate[0]},{gate[1]}: {why}", gate)
        data = {"why": why, "visit": self.visit_n, "kills": self.totals["kills"], "walk_in": True,
                "gold_gate": list(gate)}
        self.walk_in_fought(f"to the gold moongate at {gate[0]},{gate[1]}", near, kind="leave")
        res = self.recall(self.args.leave_recall, None, True, "home")
        data["recall"] = {k: res.get(k) for k in ("ok", "method", "from", "to", "elapsed_s", "attempts", "failure")}
        self.memory.job_event("hunt", "leave", data, **self._where(st))
        self.count("leaves")
        if not res["ok"]:
            raise Abort(f"recall home from the gold moongate failed ({res['failure']}) after: {why}")
        self.home_landed(res)
        raise WalkInFled(why)

    def walk_in_threat(self, why, tiles):
        """A hostile player on the walk in (user 2026-10-22, after Botan's kill on the second level, 18:53:48): a gold
        moongate within GOLD_GATE_STEPS (the first level's) whose way doesn't pass them if one does: the flight there
        and the recall home (walk_in_leave, WalkInFled); past the first teleporter, any moongate for the living that
        near and nearer than the next teleporter (a deeper level's crimson ones; live hunt-20261224-001353-5d2f
        02:34:32, Tidal Tomb level 2, KOR KimSatgat 3 off: the flight ran for the teleporter 171 steps off with a crimson
        gate 88 off, dead 18 s later); nearer than each of the two whose way doesn't pass them (the crimson gate's counted
        WALK_IN_UP_K longer), back up through the teleporter we came by to the gold moongate there (walk_in_up: at that
        moment 103 steps, the crimson gate's 90 past him); none, or one that won't take us: on through the rest at flight
        pace (walk_in_rush), then on the hunt level the leave by the gate at once (to_spot)."""
        st = self.link.state()
        log(f"walk in: {why}")
        way = self.gold_gate_way(st)
        if way is not None:
            self.walk_in_leave(why, *way[:2])
        way = self.gold_gate_way(st, living=True) if self.args.gate_dest else None
        to_gate = self.mover.plan(st, nav.within(way[0], 1), mobiles=False)[0] if way is not None else None
        to_tele, _ = self.mover.plan(st, nav.within(tiles[self.walk_in_i], 1), mobiles=False)
        up, spots, here = self.walk_in_up(st, tiles), self.hostile_spots(st), tuple(self.pos(st)[:2])
        if up is not None and all(up[1] < k * (len(p) - 1) for p, k in ((to_gate, WALK_IN_UP_K), (to_tele, 1.0))
                                  if p and self.passes_hostile(p, spots, here) is None):
            log(f"walk in: back up through the teleporter at {up[0][0]},{up[0][1]}, {up[1]} steps to the gold moongate at "
                f"{up[2]} there")
            self.walk_in_rush([up[0]])
            if (back := self.gold_gate_way(self.link.state())) is not None:
                self.walk_in_leave(why, *back[:2])
            self.walk_in_i -= 1                 # no way to it from there after all: down again and on
            way = None
        if way is not None and to_gate and to_tele and len(to_tele) <= len(to_gate):
            way = None                  # the teleporter is nearer (Mausoleum 2: 51 steps, its gate 83)
        if way is not None:
            self.walk_in_leave(why, *way[:2], living=True)      # returns only when the gate won't take us
        else:
            log(f"walk in: no moongate within {GOLD_GATE_STEPS} steps and nearer than the teleporter; on through the "
                f"teleporters at flight pace, then the leave gate")
        self.walk_in_rush(tiles[self.walk_in_i:])
        self.walk_in_red = f"{why}, on the walk in"

    def walk_in_up(self, st, tiles):
        """(the teleporter back up, the steps through it to beside a gold moongate on the level above, that moongate) of
        the fewest steps, at most GOLD_GATE_STEPS, past the walk in's first teleporter: the known one that puts us
        beside the --enter-via tile we came by. None without one, with a hostile player standing on it, or when he can
        cut its way off before us (passes_hostile) and isn't on us already (WALK_IN_UP_R: no way is clear of him)."""
        if not WALK_IN_UP or not self.walk_in_i:
            return None
        facet, here, came = st["world"]["self"].get("map"), tuple(self.pos(st)[:2]), tuple(tiles[self.walk_in_i - 1][:2])
        spots, best = self.hostile_spots(st), None
        for t, to in self.mover.landings(facet).items():
            if None in to[1:4] or (to[0] or 0) != (facet or 0) or cheb(to[1:3], came) > WALK_IN_ARRIVED_R \
                    or cheb(here, t) > GOLD_GATE_STEPS or t in spots.values():
                continue
            path, _ = self.mover.plan(st, nav.within(t, 0), mobiles=False)
            if not path or (self.passes_hostile(path, spots, here) is not None
                            and min(cheb(here, xy) for xy in spots.values()) > WALK_IN_UP_R):
                continue
            above = {**st, "movement": {**st["movement"], "pos": list(to[1:4])}}
            for g in escape_mod.gold_gates(tuple(to[1:3]), facet)[0]:
                on, _ = self.mover.plan(above, nav.within(g, 1), mobiles=False)
                n = len(path) + len(on) - 2 if on else None
                if n is not None and n <= GOLD_GATE_STEPS and (best is None or n < best[1]):
                    best = (t, n, g)
        return best

    def gold_gate_way(self, st, quiet: bool = False, living: bool = False):
        """(gate, the tile beside it to run to, its way clear, the steps of it a hostile player can cut off: exposed) of
        the gold moongate of the dungeon we stand in within GOLD_GATE_STEPS route steps (escape.gold_gates): one whose
        way passes no hostile player (passes_hostile) first, then the fewest steps they can cut off, then the nearest;
        None without one. `quiet`: no log line (flee_out's look at every leg). `living`: every moongate known that takes
        the living (known_gates, the --leave-gate ones), the crimson ones of the deeper levels too: a way through a
        gate only, no recall beside those."""
        here, facet = tuple(self.pos(st)[:2]), st["world"]["self"].get("map")
        gates = [g for g in dict.fromkeys([*self.known_gates(here, facet, False), *self.leave_gates])
                 if g not in self.gate_no_dest] if living else escape_mod.gold_gates(here, facet)[0]
        spots, best, seen = self.hostile_spots(st), None, []
        for g in gates:
            path, _ = self.mover.plan(st, nav.within(g, 1), mobiles=False)
            if not path or len(path) - 1 > GOLD_GATE_STEPS:
                seen.append(f"{g} {'no route' if not path else f'{len(path) - 1} steps'}")
                continue
            passes = self.passes_hostile(path, spots, here)
            exposed = self.exposed(path, spots) if spots else 0
            seen.append(f"{g} {len(path) - 1} steps" + (" past them" if passes is not None else "")
                        + (f" cut off {exposed} before it" if exposed else ""))
            key = (passes is not None, exposed, len(path))
            if best is None or key < best[0]:
                best = (key, g, tuple(path[-1]))
        if gates and not quiet:
            log(f"walk in: {'moongates' if living else 'gold moongates'} from {here}: {'; '.join(seen)}")
        return None if best is None else (best[1], best[2], not best[0][0], best[0][1])

    def walk_in_leave(self, why, gate, near, living: bool = False):
        """From a hostile player on the walk in's first level: "All Follow Me" (no wait), the flight to beside the
        gold moongate `gate` (flee_out: away from them first when the way passes them, rope jumps, potions and vet
        supplies on the run, no bard skill), through it to --gate-dest and the recall home from there (gold_gate_out;
        the recall beside it, which a dungeon allows only there, escape.recall_forbidden, only when the gate won't
        take us), the `threat` juncture and `leave` event, the drop-off; then WalkInFled. A recall that doesn't land
        stops the run. `living`: a deeper level's gate (gold_gate_way), no recall beside it: one that won't take us
        returns, and the caller goes on through the teleporters."""
        st = self.link.state()
        t_fire = time.monotonic()
        data = {"why": why, "hits": [st["world"]["self"].get("hits"), st["world"]["self"].get("hits_max")],
                "attackers": self.attackers(st), "visit": self.visit_n, "kills": self.totals["kills"],
                "walk_in": True, "gold_gate": list(gate)}
        kind = "moongate" if living else "gold moongate"
        log(f"LEAVING the walk in by the {kind} at {gate}: {why}")
        self.fleeing = self.walking_out = self.pk_flight = True
        try:
            cancelled = self.drop_cursor()
            self.disengage("fled")
            self.doing("leave", f"Fleeing to the {kind} at {gate[0]},{gate[1]}: {why}", gate)
            if self.team is not None:
                self.team.follow("urgent", wait=False)
            data["react_s"] = round(time.monotonic() - t_fire, 2)
            choose = lambda s: self.gold_gate_way(s, quiet=True, living=living)  # noqa: E731
            try:
                gate, near = self.flee_out(gate, near, lambda s: False, choose=choose)
            except WalkFailed as e:
                log(f"to the {kind}: {e}")
            data["gate"] = self.gold_gate_out(gate, near, choose, living)
            if living and not data["gate"]["ok"]:
                return
            res = self.recall_home(True) if data["gate"]["ok"] else self.recall(self.args.leave_recall, None, True, "home")
        finally:
            self.fleeing = self.walking_out = self.pk_flight = False
        data.update(cursor_cancelled=cancelled,
                    recall={k: res.get(k) for k in ("ok", "method", "from", "to", "elapsed_s", "attempts",
                                                    "failure")})
        if res["ok"]:
            data["out_s"] = round(time.monotonic() - t_fire, 1)
        how = f"through a {kind} to {self.args.gate_dest}" if data["gate"].get("ok") else "a gold moongate's recall"
        self.memory.juncture("hunt", "threat", f"Leaving the walk in by {how}: {why}"
                             + ("" if res["ok"] else f" (recall failed: {res['failure']})"), "urgent", data)
        self.memory.job_event("hunt", "leave", data, **self._where(st))
        self.count("leaves")
        self.pk_left_t = time.monotonic()
        if not res["ok"]:
            raise Abort(f"recall home after the {kind} failed ({res['failure']}) after: {why}")
        self.home_landed(res)
        raise WalkInFled(why)

    def gold_gate_out(self, gate, near, choose, living: bool = False) -> dict:
        """From a hostile player on the walk in, beside the gold moongate `gate`: through it to --gate-dest (use_gate;
        the recall home from there), not the recall beside it (user 2026-12-15, after the flight from Lady Apocrypha on
        Inferno level 1 at 23:02 ended in a 2.57 s recall cast at the gate: "Recalling at the gold gate when running from
        a red gives them an extra 2.5s to attack and interrupt the recall cast, the runner should just use the gate to
        escape"). The heat of battle: away from them again (flee_out with `choose`), then the gate. A gate that won't
        take us (no --gate-dest, no such row, no menu): {"ok": False, "error"}, and the caller's recall beside it.
        -> use_gate's result, or that."""
        if not self.args.gate_dest:
            return {"ok": False, "error": "no --gate-dest"}

        def reflee(g, n):
            return self.flee_out(g, n, lambda s: False, choose=choose)
        try:
            res = self.use_gate(gate, near, True, reflee if near is not None else None)
        except (moongate.NoDestination, moongate.GateError, Abort) as e:
            log(f"the moongate at {gate}: {e}; on through the teleporters instead" if living else
                f"the gold moongate at {gate}: {e}; the recall beside it instead")
            return {"ok": False, "error": str(e), "gate": list(gate)}
        if res.get("ok") and self.team is not None:
            self.team.landed(self.state(), "gate")
        return {**res, "gate": list(gate)}

    def walk_in_rush(self, tiles, what: str = "From a hostile player"):
        """From a hostile player past the walk in's first level (no gold moongate there; the user 2026-10-22: "Dash
        on to Maus 3, crimson gate"): the rest of the --enter-via teleporters at flight pace, "All Follow Me" with
        no wait for the pets, no stop for attackers, potions and vet supplies on the run (drink_on_the_move,
        drink_on_the_run), no bard
        skill; the threat checks off meanwhile (fleeing). `what`: why, for the visualizer (escape_home's way out)."""
        self.fleeing = self.walking_out = self.pk_flight = True
        try:
            self.drop_cursor()
            self.disengage("fled")
            if self.team is not None:
                self.team.follow("urgent", wait=False)
            i = 0
            while (i := self.walk_in_through(tiles, i)) < len(tiles):
                tile = tiles[i]
                label = f"to the teleporter at {tile[0]},{tile[1]}"
                self.doing("leave", f"{what}: through the teleporter at {tile[0]},{tile[1]}", tile)
                path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
                # standing on it already (a firing move that didn't fire): _onto sends the one that does
                near = tuple(path[-2]) if path and len(path) >= 2 else tuple(tile[:2]) if path else None
                if near is None:
                    raise Abort(f"{label}: no route onto it")
                if not self.rush_to(tile, near, label):
                    self.flight_regroup(tile, label)
                    self.onto(tile, label)
                if self.team is not None:
                    self.team.landed(self.state(), "in", leaving=True)
                if FLEE_FORGET:
                    self.forget_behind(label)
                i += 1
        finally:
            self.fleeing = self.walking_out = self.pk_flight = False

    def rush_to(self, tile, near, label: str) -> bool:
        """walk_in_rush's walk to `near`, beside the teleporter `tile`: with a hostile player known (hostile_spots; one
        who comes into view on the way too) the gate's flight (flee_out, FLEE_TELEPORTER): never toward him, a rope
        when one is worth it. Live 2026-12-27 19:55:13-25 (hunt-20261227-191651-c8d6, Tidal Tomb level 3) the plain walk
        turned back into the red 12 tiles behind when the razorfin on the short way died: dead 30 steps from the
        teleporter up. -> True when a step took us through it on the way."""
        jump = {"last": tuple(self.pos(self.link.state())[:2]), "through": False}

        def through(s) -> bool:
            here = tuple(self.pos(s)[:2])
            jump["through"] |= cheb(jump["last"], here) > GATE_THROUGH_R
            jump["last"] = here
            return jump["through"]

        def stop(s):
            self.leave_zones(s)
            return "a hostile player in view" if FLEE_TELEPORTER and self.hostile_spots(s) else None
        if not (FLEE_TELEPORTER and self.hostile_spots(self.link.state())) \
                and not self.mover.walk_to(lambda: near, 0, label, urgent=True, stop=stop):
            return False
        self.flee_out(tuple(tile[:2]), near, through, head=label, teleporter=True)
        return through(self.link.state())

    def forget_behind(self, label):
        """Through a teleporter in a flight (walk_in_rush; FLEE_FORGET): the hostile players out of view dropped from
        hostile_seen, they are on the level behind; one in view now (he came through with us) stays."""
        st = self.link.state()
        mobs = st["world"]["mobiles"]
        gone = [s for s in self.hostile_seen if key_of(s) not in mobs]
        for s in gone:
            log(f"{label}: {self.hostile_seen[s][2]} last seen at {self.hostile_seen[s][0]}, on the level behind: "
                f"not fled from here")
            del self.hostile_seen[s]

    # ------------------------------------------------------------ the escape home (an error inside, --go-home)
    def no_escape(self) -> str | None:
        """Why an error ends the run where we stand (on_error) instead of after the escape home, else None: the escape
        ran already (the error is its own), a death (halt), no --leave-recall to recall home with, dead, or not inside a
        dungeon that allows no recall where we stand (escape.recall_forbidden)."""
        if self.escape_tried:
            return "the escape home ran already"
        if self.halt is not None:
            return self.halt
        if self.args.leave_recall is None:
            return "no --leave-recall"
        try:
            st = self.link.state()
        except Exception as e:  # noqa: BLE001 - the proxy gone: nothing to escape with
            return f"no state ({e})"
        if threats.is_dead(st) or st["world"]["self"].get("dead"):
            return "dead"
        pos = st["movement"]["pos"]
        if pos is None or not escape_mod.recall_forbidden(pos, st["world"]["self"].get("map")):
            return "not inside a dungeon that forbids recall"
        return None

    def on_error(self, e: Exception) -> int:
        """The run ends on an error (an Abort or WalkFailed reaching the top, or a crash): exit code 1. Alive inside a
        dungeon that allows no recall (no_escape), the way out and home first (escape_home, then home_landed: the
        drop-off as after a leave): live 2026-10-24 the walk in's "no route from (5507, 691)" at 00:40:32 left Logan
        alive on Maus 2 with no runner, and a calamity killed him there at 01:10:48. An `escape` juncture says how it
        went (attention once home, urgent when he is still inside); the wrapper's task_failed follows with the last
        'ABORTED:' line, which names the error and the escape. A death, a pause of the agent gate (GatePaused) and
        `ctl stop` (KeyboardInterrupt) never escape (halt; main). A crash with no escape is raised again, as before."""
        what = str(e) if isinstance(e, Abort) else f"{type(e).__name__}: {e}"
        if self.halt == "dead" and self.ghost_wanted():
            end = self.ghost_end(self.ghost_home(what))
            log(f"ABORTED: {what} ({end})")
            stop_intent(self, f"Stopped: {what} ({end})")
            return 1
        if self.no_escape() is not None:
            if not isinstance(e, Abort):
                raise e
            log(f"ABORTED: {what}")
            stop_intent(self, f"Stopped: {what}")
            return 1
        if not isinstance(e, Abort):
            traceback.print_exc(file=sys.stdout)
        here = tuple(self.pos(self.link.state())[:3])
        log(f"ERROR inside the dungeon at {here}: {what}; escaping home")
        try:
            res = self.escape_home(what)
        except Exception as x:  # noqa: BLE001 - the escape's own crash: reported, not escaped again
            traceback.print_exc(file=sys.stdout)
            res = {"ok": False, "failure": f"{type(x).__name__}: {x}", "from": list(here)}
        if res["ok"]:
            note = ""
            try:
                self.home_landed(res)
            except Abort as x:
                note = f"; at home: {x}"
            end = f"escaped home by {res['way']}{note}"
            log(f"escaped home after: {what} (by {res['way']}{note})")
            self.memory.juncture("hunt", "escape", f"Escaped home after an error inside the dungeon: {what} "
                                 f"(by {res['way']}{note})"[:300], "attention",
                                 {"error": what, "ok": True, "way": res["way"], "from": res["from"],
                                  "to": res.get("to"), "at_home": note[len("; at home: "):] or None})
        else:
            try:
                at = list(self.pos(self.link.state())[:3])
            except Exception:  # noqa: BLE001 - the proxy gone
                at = None
            end = f"escape failed: {res['failure']}"
            if self.halt == "dead" and self.ghost_wanted():
                end += f"; {self.ghost_end(self.ghost_home(what))}"
            log(f"escape failed: {res['failure']}")
            self.memory.juncture("hunt", "escape", f"Escape home failed after an error inside the dungeon: {what}; "
                                 f"{res['failure']}; Logan still inside at {at}"[:300], "urgent",
                                 {"error": what, "ok": False, "failure": res["failure"], "from": res.get("from"),
                                  "at": at, "way": res.get("way")})
        log(f"ABORTED: {what} ({end})")
        stop_intent(self, f"Stopped: {what} ({end})")
        return 1

    def escape_home(self, why: str) -> dict:
        """Out of a dungeon that allows no recall where we stand, and the recall home (on_error, --go-home): the way out
        the level has (escape_once), looked for again from where a failed one left us, ESCAPE_TRIES ways at most;
        between them, with something on us or a hold on us (and pets, no hostile player in view), the walk-in fight
        first (walk_in_fight) instead of the wait (live 2026-11-10 23:01:15-21: 5 s stood gripped and fed on by a
        bottomfeeder and hit by a flying manta between two tries of the same teleporter step, dead at the third). The
        threat checks off (fleeing) and the overall timeout too (escaping); a red on the way: the flights of the leaves
        (flee_out). An `escape` job event. -> the recall's result with `way`, `from`, `ways` (each try) and
        `escape_s`; `ok` False with `failure` when we are still inside."""
        self.escape_tried = self.escaping = True
        t0 = time.monotonic()
        st = self.link.state()
        start = list(self.pos(st)[:3])
        self.walking_in = False
        res, way, ways = {"ok": False, "failure": "not tried"}, None, []
        self.fleeing = True
        try:
            self.drop_cursor()
            self.disengage("ended")
            for n in range(ESCAPE_TRIES):
                if n:
                    try:
                        st = self.state()
                        if self.team is not None and (self.attackers(st) or self.mover.held(st)) \
                                and not self.player_threat(st):
                            log(f"escape: attacked; fighting before looking for the way out again (try {n + 1} of "
                                f"{ESCAPE_TRIES})")
                            self.walk_in_fight("escape", way="out")
                        else:
                            log(f"escape: looking for the way out again in {ESCAPE_RETRY_S:g} s (try {n + 1} of "
                                f"{ESCAPE_TRIES})")
                            time.sleep(ESCAPE_RETRY_S)
                    except Abort as e:                   # a death meanwhile (died): this try's failure
                        res = {"ok": False, "failure": str(e)}
                        ways.append({"way": None, "ok": False, "failure": str(e)})
                        break
                way, res = self.escape_once()
                ways.append({"way": way, "ok": res["ok"], "failure": res.get("failure")})
                if res["ok"] or self.halt is not None:
                    break
                log(f"escape: {way or 'no way out'}: {res.get('failure')}")
        finally:
            self.fleeing = False
        out = {**res, "why": why, "way": way, "from": start, "ways": ways,
               "escape_s": round(time.monotonic() - t0, 1)}
        st = self.link.state()
        self.memory.job_event("hunt", "escape", {k: out.get(k) for k in ("why", "ok", "way", "from", "to", "method",
                                                                          "failure", "ways", "escape_s")},
                              **self._where(st))
        return out

    def escape_once(self):
        """One way out from where we stand -> (way, the recall home's result). By evidence (docs/PLAN.md "Escape home
        after an error"): the planner never routes over a teleporter, so each level has the ways it can walk:
        - a recall allowed here (a try before got us out, or beside a gold moongate): the recall;
        - the first level, a gold moongate within GOLD_GATE_STEPS (gold_gate_way): the walk-in leave's flight to it,
          the pets' wait beside it, the recall home (escape_by_gold_gate);
        - the hunt level (a route to --leave-gate): the leave by the gate to --gate-dest, the recall from there
          (escape_by_leave_gate);
        - a hunt level below the gate's (Tidal Tomb's level 3): a route onto a --leave-via teleporter, the leave by the
          gate through them (leave_by_gate's leave_up);
        - a middle level (Maus 2): no route to a gold moongate (no teleporter back to the first level is known) but one
          to an --enter-via teleporter still ahead: on through them at flight pace (walk_in_rush, the nearest by route
          first), then the leave gate. That is the walk in's own way, the one walk_in_threat takes from a red there.
        An Abort on the way (no route, a teleporter that didn't take us, a death) is this try's failure."""
        way = None
        self.fleeing = True                          # a walk_in_rush of a try before turned the threat checks on again
        try:
            st = self.state()
            here, facet = tuple(self.pos(st)[:2]), st["world"]["self"].get("map")
            gate = self.leave_gate
            if not escape_mod.recall_forbidden(here, facet):
                way = f"the recall from {here}"
                log(f"escape: a recall is allowed at {here}: home")
                if self.team is not None:
                    self.team.follow()
                return way, self.recall_home(True)
            gold, _ = escape_mod.gold_gates(here, facet)
            if self.out_of_room([*gold, *self.leave_gates, *(self.args.leave_via or []), *(self.args.enter_via or [])],
                                "escape", urgent=True):
                st = self.state()                    # a side room's door taken: the way out from its far side
                here = tuple(self.pos(st)[:2])
            if (g := self.gold_gate_way(st, quiet=True)) is not None:
                way = f"the gold moongate at {g[0][0]},{g[0][1]}"
                log(f"escape: {way} is within {GOLD_GATE_STEPS} steps: there, and the recall home")
                return way, self.escape_by_gold_gate(g[0], g[1])
            up = [tuple(t) for t in self.args.leave_via or []]
            if gate is not None and len(self.leave_gates) > 1:
                w, pick = self.pick_gate(st, self.hostile_spots(st))     # the easiest of them in reach
                if w is not None:
                    self.leave_gate = gate = w["gate"]
                    if w["via"] is None:
                        way = f"the leave gate at {gate[0]},{gate[1]}"
                        log(f"escape: {way} is in reach, {pick}: through it to {self.args.gate_dest}, and the recall "
                            f"home")
                    else:
                        k = w["via"]
                        way = (f"the --leave-via teleporters from {up[k][0]},{up[k][1]} and the leave gate at "
                               f"{gate[0]},{gate[1]}")
                        log(f"escape: the leave gate is on another level, {pick}: {way}, and the recall home")
                    return way, self.escape_by_leave_gate(picked=True)
            elif gate is not None and self.mover.plan(st, nav.within(gate, 0), mobiles=False)[0]:
                way = f"the leave gate at {gate[0]},{gate[1]}"
                log(f"escape: {way} is in reach: through it to {self.args.gate_dest}, and the recall home")
                return way, self.escape_by_leave_gate()
            if gate is not None and (k := self.escape_teleporter(st, up)) is not None:
                way = f"the --leave-via teleporters from {up[k][0]},{up[k][1]} and the leave gate at {gate[0]},{gate[1]}"
                log(f"escape: the leave gate is on another level: {way}, and the recall home")
                return way, self.escape_by_leave_gate()          # leave_by_gate's leave_up takes the teleporters
            tiles = [tuple(t) for t in self.args.enter_via or []]
            k = self.escape_teleporter(st, tiles)
            if k is not None and gate is not None:
                way = f"the teleporters from {tiles[k][0]},{tiles[k][1]} and the leave gate"
                log(f"escape: no gold moongate within {GOLD_GATE_STEPS} steps of {here} and no route to the leave "
                    f"gate: on through {way}, and the recall home")
                self.walk_in_rush(tiles[k:], "Escaping home")
                self.fleeing = True                  # walk_in_rush turns the threat checks back on at its end
                return way, self.escape_by_leave_gate()
            return None, {"ok": False, "failure": f"no way out from {here}: no gold moongate within {GOLD_GATE_STEPS} "
                                                  f"steps, " + ("no route to the leave gate or an --enter-via "
                                                                "teleporter" if gate else "no --leave-gate")}
        except Abort as e:
            return way, {"ok": False, "failure": str(e)}

    def out_of_room(self, goals, label: str, urgent: bool = False) -> bool:
        """No route from where we stand to any of `goals` ((x, y) tiles) but one through a known teleporter
        (Mover.teleporter_way): a side room whose way back is its door, Maus 3's mini-boss room. Through it first, so
        the escape's choice of way and its walks start where their routes run (escape_once; leave_by_one_gate takes the
        same step when its own plan to the gate finds no route). Live
        2026-11-04 21:36:27-49 (hunt-20261104-213625-eb1f): the --go-home run in that room at (5242, 587), no route to
        the leave gate; the custodian killed him there. True when it took us through. Each goal is planned to alone: a
        goal that is a teleporter (an --enter-via or --leave-via tile) is a wall to an any_of plan (Mover.plan), so a
        plan to all of them at once found no route from Maus 2's east room once its arrival tile (5507, 693) was known
        as a teleporter (live 2026-12-05 15:54:50), and the escape stepped onto it into the pocket at (5507, 696)."""
        st = self.link.state()
        tiles = list(dict.fromkeys(tuple(g[:2]) for g in goals))
        if not tiles or any(self.mover.plan(st, nav.within(t, 0), mobiles=False)[0] is not None for t in tiles) \
                or (way := self.mover.teleporter_way(st, nav.any_of([(t, 0) for t in tiles]))) is None:
            return False
        return self.mover.through_teleporter(way, label, urgent)

    def escape_teleporter(self, st, tiles) -> int | None:
        """The index of the --enter-via teleporter still ahead (walk_in_through: past the ones whose known arrival we
        stand at) that the walk rules reach by the shortest route from here, else None. From (5507, 691) on Maus 2 the
        simulator routes 57 steps to 5522,637 and 417 round to 5507,701 (whose teleporters lead back to here)."""
        best = self.teleporter_route(st, tiles)
        return None if best is None else best[0]

    def teleporter_route(self, st, tiles):
        """escape_teleporter's choice with its route: (index, path to that tile), else None."""
        best = None
        for k in range(self.walk_in_through(tiles, 0), len(tiles)):
            path, _ = self.mover.plan(st, nav.within(tiles[k][:2], 0), mobiles=False)
            if path and (best is None or len(path) < len(best[1])):
                best = (k, path)
        return best

    def no_pet_exit(self, st, cap: int):
        """tamer.Team.no_pet_flee's way off this ground within `cap` route steps: (kind, tile, steps) of the nearest of
        the --leave-gate moongates ("gate": the leave goes by it) and, on the walk in, its next --enter-via teleporter
        still ahead ("teleporter": through it, walk_in_through), else None."""
        pos = tuple(self.pos(st)[:2])
        cands = [("gate", tuple(g[:2])) for g in self.leave_gates]
        if self.walking_in and self.args.enter_via:
            tiles = [tuple(t[:2]) for t in self.args.enter_via]
            if (k := self.walk_in_through(tiles, 0)) < len(tiles):
                cands.append(("teleporter", tiles[k]))
        best = None
        for kind, tile in cands:
            if cheb(pos, tile) > cap:
                continue
            path, _ = self.mover.plan(st, nav.within(tile, 0), mobiles=False)
            if path and len(path) - 1 <= cap and (best is None or len(path) - 1 < best[2]):
                best = (kind, tile, len(path) - 1)
        return best

    def no_pet_hop(self, tile, label: str):
        """tamer.Team.no_pet_flee through the teleporter `tile`: beside it (urgent, no wait for the pets: their ghosts
        follow on 'All Follow Me'), then the step onto it (onto)."""
        path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
        if not path:
            raise Abort(f"{label}: no route onto the teleporter at {tile}")
        if len(path) >= 2:
            near = tuple(path[-2])
            self.mover.walk_to(lambda: near, 0, label, urgent=True, max_moves=2 * len(path), mobile_wait=0)
        self.onto(tile, label)

    def escape_by_gold_gate(self, gate, near) -> dict:
        """The escape from the first level: "All Follow Me", the walk-in leave's flight to beside the gold moongate
        `gate` (flee_out: a red's danger zones and ropes when one shows up; another gold gate when his way passes it),
        'All Follow Me' again beside it so the pets come along, the recall home (allowed only there). The flight ends
        in the recall's reach (ESCAPE_RECALL_REACH); monsters on us with no hostile player tracked: the pets take them
        first (walk_in_fight; ESCAPE_GATE_FIGHTS), then on, and the recall with nothing on us (P7)."""
        self.doing("leave", f"Escaping home: to the gold moongate at {gate[0]},{gate[1]}", gate)
        if self.team is not None:
            self.team.follow(wait=False)
        fights = [0]

        def reach(s) -> bool:
            return ESCAPE_RECALL_REACH and escape_mod.recall_forbidden(self.pos(s), s["world"]["self"].get("map")) is None

        def fight_first(s) -> str | None:
            if self.team is None or fights[0] >= ESCAPE_GATE_FIGHTS or self.hostile_spots(s):
                return None
            if atts := self.attackers(s):
                return f"{atts[0]['name'] or 'a monster'} on us"
            return self.coming(s)
        self.walking_out = True
        try:
            while True:
                self.flee_out(gate, near, lambda s: reach(s) or fight_first(s),
                              choose=lambda s: self.gold_gate_way(s, quiet=True))
                st = self.state()
                if not (why := fight_first(st)):
                    break
                fights[0] += 1
                at = tuple(self.pos(st)[:2])
                log(f"escape: {why} at {at} on the way to the gold moongate at {gate}; the pets take it first "
                    f"({fights[0]} of {ESCAPE_GATE_FIGHTS})")
                self.walking_out = False
                self.walk_in_fight("escape", way="out", coming=None if self.attackers(st) else why)
                self.walking_out = True
                if (g := self.gold_gate_way(self.state(), quiet=True)) is not None:
                    gate, near = g[0], g[1]
        finally:
            self.walking_out = False
        if self.team is not None:
            self.team.follow()
        return self.recall(self.args.leave_recall, None, True, "home")

    def escape_by_leave_gate(self, picked: bool = False) -> dict:
        """The escape from the hunt level: the leave by --leave-gate (leave_by_gate: planned, the pets on 'All Follow
        Me' waited for and the attackers fought as on the time-up walk out; a red's flight when one is in view; several
        gates: the easiest, `picked` by escape_once already), then the recall home from --gate-dest."""
        severity = "urgent" if self.player_threat(self.state()) else "info"
        gate = self.leave_by_gate(severity, picked)
        if not gate["ok"]:
            return {"ok": False, "failure": f"moongate: {gate.get('error') or gate.get('called_off') or 'not through'}"}
        if self.team is not None:
            self.team.landed(self.state(), "gate")
        return self.recall_home(True)

    # ------------------------------------------------------------ after a death: the ghost home
    def ghost_wanted(self) -> bool:
        """The ghost run home after a death: on unless --no-ghost-home; it needs --gate-dest (the healer's town) and
        --leave-recall (the recall home from there)."""
        return not self.args.no_ghost_home and self.args.leave_recall is not None and bool(self.args.gate_dest)

    @staticmethod
    def ghost_end(res: dict) -> str:
        """The ghost run's outcome for the run's last line ('ABORTED: ...')."""
        if not res["ok"]:
            return f"ghost home failed at the {res['stage']}: {res.get('failure')}"
        pets = f"; pets resurrected: {', '.join(res['pets_resurrected'])}" if res["pets_resurrected"] else ""
        dead = [p for p in res["pets_dead"] if p not in res["pets_resurrected"]]
        return (f"the ghost out by the moongate at {tuple(res['gate'])}, resurrected at {res['dest']}{pets}"
                + (f"; still dead: {', '.join(dead)}" if dead else "") + "; home")

    @staticmethod
    def is_dead(st) -> bool:
        return bool(threats.is_dead(st) or st["world"]["self"].get("dead"))

    def ghost_home(self, why: str) -> dict:
        """After a death (died: halt "dead"; on_error), the way home the user asked for (2026-11-29): the ghost out of
        the dungeon by the nearest moongate to --gate-dest (ghost_out), the healer's resurrection there
        (ghost_resurrect), his offer for the dead pets (ghost_pets), the wait for the recall's mana and the recall home
        with --leave-recall (ghost_recall). The guards are off meanwhile (check_guards: a ghost drinks nothing and
        flees nobody; nothing hurts it), the monsters' danger zones too (the routes go straight). A `ghost_home` job
        event and juncture (attention home, urgent otherwise). -> {ok, why, from, gate, to, dest, resurrected,
        pets_dead, pets_resurrected, home, stage, ghost_s[, failure]}."""
        self.ghost = self.escaping = self.fleeing = True
        self.mover.danger, self.mover.avoid, self.mover.danger_tiles = {}, {}, set()
        t0 = time.monotonic()
        st = self.link.state()
        out = {"ok": False, "why": why, "from": list(self.pos(st)[:3]), "gate": None, "to": None,
               "dest": self.args.gate_dest, "resurrected": False, "pets_dead": [], "pets_resurrected": [],
               "home": False, "stage": "gate"}
        log(f"ghost: dead at {tuple(out['from'])}: out by the nearest moongate to {self.args.gate_dest}, the healer "
            f"there, then home")
        try:
            self.ghost_out(out)
            out["stage"] = "healer"
            self.ghost_resurrect(out)
            out["stage"] = "pets"
            self.ghost_pets(out)
            out["stage"] = "recall home"
            self.ghost_recall(out)
            out["ok"] = True
        except (Abort, WalkFailed, moongate.GateError) as e:
            out["failure"] = str(e)
            log(f"ghost: stopped at the {out['stage']}: {e}")
        out["ghost_s"] = round(time.monotonic() - t0, 1)
        st = self.link.state()
        at = list(self.pos(st)[:3])
        self.memory.job_event("hunt", "ghost_home", out, **self._where(st))
        if out["ok"]:
            self.memory.juncture("hunt", "ghost_home", f"Home after the death: {self.ghost_end(out)}"[:300],
                                 "attention", out)
        else:
            self.memory.juncture("hunt", "ghost_home", f"Ghost run home stopped at the {out['stage']}: "
                                 f"{out.get('failure')}; {'a ghost' if self.is_dead(st) else 'alive'} at {at}"[:300],
                                 "urgent", {**out, "at": at})
        return out

    def ghost_out(self, out: dict):
        """The ghost out of the dungeon to --gate-dest: 'All Follow Me' and Team.follow's wait for the pets (a bonded
        ghost follows us anyway; a live pet may not obey a dead master [INFERENCE: never seen]: on without it), then the
        nearest moongate by route (ghost_gate_way; user 2026-12-14: "The runner should just take the nearest gate out
        when dead, including ghost gates"): one in view (a death gate too: wiki Moongates: "Seen only by dead players";
        live 0x40049EB9, hue 2825, on Tidal Tomb level 2 at the death 2026-11-29 15:28:02), any known in the dungeon
        (known_gates: the data's and the store's, any hue) or a --leave-gate; none in reach, the --leave-via teleporters
        up first. A known one not there when its tile comes within GHOST_GATE_SEE_R (ghost_gate_gone): the next nearest.
        Beside it the pets again, then onto it (a ghost's step opens the menu: docs/NOTES.md "Corpse run" 2026-10-03,
        2026-10-14), else a double-click on it, and moongate.travel to --gate-dest. A gate with no menu or no
        --gate-dest on it: the next nearest, GHOST_GATE_TRIES of them. A Report Murder gump up meanwhile: declined
        (decline_report)."""
        dest = self.args.gate_dest
        if self.team is not None:
            self.team.follow()
        self.decline_report()
        tried, tries = set(), 0
        while tries < GHOST_GATE_TRIES:
            st = self.link.state()
            way = self.ghost_gate_way(st, tried)
            if way is None and (fields := self.mover.fields(st)):
                left = max(self.field_left(it) for it in fields.values())
                wait_s = min(max(left, 0.0) + 2.0, GHOST_FIELD_WAIT_S)
                log(f"ghost: no moongate in reach with {len(fields)} spell field(s) in view (a Wall of Stone): "
                    f"waiting up to {wait_s:.0f} s for them to fall")
                self.link.wait(lambda s: not self.mover.fields(s), wait_s)
                st = self.link.state()
                way = self.ghost_gate_way(st, tried)
            if way is None and self.args.leave_via and not self.left_level:
                tiles = [tuple(t) for t in self.args.leave_via]
                if (k := self.escape_teleporter(st, tiles)) is not None:
                    log(f"ghost: no moongate in reach: up through the teleporters from {tiles[k][0]},{tiles[k][1]}")
                    for tile in tiles[k:]:
                        self.ghost_teleporter(tile)
                    self.left_level = True
                    st = self.link.state()
                    way = self.ghost_gate_way(st, tried)
            if way is None:
                raise Abort(f"no moongate in reach of {tuple(self.pos(st)[:2])}"
                            + (f" (tried {sorted(tried)})" if tried else ""))
            gate, steps, n = way
            tried.add(gate)
            log(f"ghost: to the moongate at {gate}: {steps} steps, the nearest of {n}")
            self.doing("leave", f"Dead: the ghost to the moongate at {gate[0]},{gate[1]}", gate)
            gone = self.mover.walk_to(lambda: gate, 1, "ghost: to the moongate", gate=gate, max_moves=max(250, 3 * steps),
                                      stop=lambda s: self.ghost_gate_gone(s, gate))
            if gone:
                log(f"ghost: the moongate at {gate}: {gone}; the next nearest")
                continue
            tries += 1
            if self.team is not None:
                self.team.follow()                 # within FOLLOW_R: they come through with us
            mark = len(self.link.events)
            self.mover.walk_to(lambda: gate, 0, "ghost: onto the moongate", gate=gate, max_moves=10)
            try:
                try:
                    res = moongate.travel(self.link, self.human, dest, since=mark, log=log)
                except moongate.NoDestination:
                    raise
                except moongate.GateError as e:
                    serial = moongate.gate_at(self.link.state(), gate)
                    if serial is None:
                        raise
                    log(f"ghost: the moongate at {gate}: {e}; double-clicking it")
                    mark = len(self.link.events)
                    self.link.act(actions.dclick(serial))
                    res = moongate.travel(self.link, self.human, dest, since=mark, log=log)
            except moongate.GateError as e:
                log(f"ghost: the moongate at {gate}: {e}; the next nearest")
                continue
            if not res["ok"]:
                log(f"ghost: the moongate at {gate}: {res.get('error')}; the next nearest")
                continue
            out["gate"], out["to"] = list(gate), res["to"]
            self.decline_report()
            return
        raise Abort(f"no moongate took us to {dest} ({len(tried)} tried: {sorted(tried)})")

    def ghost_gate_way(self, st, tried) -> tuple | None:
        """The nearest moongate by route not in `tried` -> (its tile, route steps, how many there were), else None,
        among the moongate items in view (moongate.GATE_GRAPHICS; a ghost is sent the death gates too), every moongate
        known in the dungeon we stand in (known_gates: any hue, any level; one on another level has no route) and the
        --leave-gate ones. One search to the nearest of them all (nav.any_of). The death gates in view are learned first
        (learn_gates)."""
        self.learn_gates(st)
        here, facet = tuple(self.pos(st)[:2]), st["world"]["self"].get("map")
        seen = [(it["x"], it["y"]) for it in (st["world"].get("items") or {}).values()
                if it.get("graphic") in moongate.GATE_GRAPHICS and not it.get("container") and it.get("x") is not None]
        gates = list(dict.fromkeys([*seen, *self.known_gates(here, facet, True), *self.leave_gates]))
        left = [g for g in gates if g not in tried]
        if not left:
            return None
        path, _ = self.mover.plan(st, nav.any_of((g, 0) for g in left), mobiles=False)
        return None if not path else (tuple(path[-1]), len(path) - 1, len(gates))

    def ghost_gate_gone(self, st, gate) -> str | None:
        """ghost_out's walk to `gate`: why it stops, the gate not there (a known one: a death gate not sent this time,
        a gate moved), its tile within GHOST_GATE_SEE_R and no moongate item on it; else None."""
        d = cheb(self.pos(st)[:2], gate)
        if d <= GHOST_GATE_SEE_R and moongate.gate_at(st, gate) is None:
            return f"none there, its tile {d} tiles off in view"
        return None

    def ghost_teleporter(self, tile):
        """A --leave-via teleporter for the ghost: beside it, then the step onto it (_onto)."""
        label = f"ghost: to the teleporter at {tile[0]},{tile[1]}"
        path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
        if not path:
            raise Abort(f"{label}: no route onto it")
        if len(path) >= 2:
            near = tuple(path[-2])
            self.mover.walk_to(lambda: near, 0, label)
        self._onto(tile, label)

    def ghost_resurrect(self, out: dict):
        """At --gate-dest: to its healer (healer.HEALERS), the walk stopped the moment his resurrection offer opens (a
        step after it makes Accept fail), Accept, alive. No offer, or Accept refused: away (ghost_away) and back,
        GHOST_RES_TRIES walks."""
        spots = healer.HEALERS.get(self.args.gate_dest)
        if not spots:
            raise Abort(f"no healer known at {self.args.gate_dest!r} (healer.HEALERS)")
        spot = spots[0]
        for n in range(GHOST_RES_TRIES):
            if n:
                self.ghost_away(spot, out, "ghost: off the healer")
            self.doing("leave", f"Dead: the ghost to the healer at {spot[0]},{spot[1]}", spot)
            g = self.walk_for_offer(spot, healer.RESURRECT_GUMP_ID, "ghost: to the healer")
            if g is None:
                log(f"ghost: no resurrection offer by the healer's spot {spot} (walk {n + 1} of {GHOST_RES_TRIES})")
                continue
            mark = len(self.link.events)
            self.press(g, labelled_button(g, "Accept") or healer.RESURRECT_ACCEPT)
            if self.link.wait(lambda s: not self.is_dead(s), GHOST_RES_WAIT_S) is not None:
                st = self.link.state()
                me = st["world"]["self"]
                out["resurrected"] = True
                log(f"ghost: resurrected at {tuple(self.pos(st)[:3])}: hits {me.get('hits')}/{me.get('hits_max')}, "
                    f"mana {me.get('mana')}")
                return
            far = any(e.get("ev") == "speech_heard" and e.get("text") == healer.TEXT_MOVED_TOO_FAR
                      for e in self.link.events[mark:])
            log("ghost: Accept didn't resurrect us" + (f" ('{healer.TEXT_MOVED_TOO_FAR}')" if far else "")
                + f" (walk {n + 1} of {GHOST_RES_TRIES})")
        raise Abort(f"no resurrection by the healer at {spot} after {GHOST_RES_TRIES} walks")

    def ghost_pets(self, out: dict):
        """Alive at the healer: the dead pets in view resurrected by his offer ("Resurrect Followers", sent as we move
        into his range with dead pets: ghost_away and back), every pet's toggle pressed, then Accept. Pets still dead
        after GHOST_RES_TRIES walks: on home anyway, named in the result (pets_dead)."""
        if self.team is None:
            return
        dead = {p["serial"]: p["name"] for p in self.team.pets(self.link.state()) if p["dead"]}
        out["pets_dead"] = sorted(dead.values())
        if not dead:
            log("ghost: no dead pet with us")
            return
        spot = healer.HEALERS[self.args.gate_dest][0]
        self.team.follow()

        def still_dead(s) -> list[str]:
            return sorted(p["name"] for p in self.team.pets(s) if p["serial"] in dead and p["dead"])
        for n in range(GHOST_RES_TRIES):
            self.ghost_away(spot, out, "off the healer for the pets' offer")
            self.doing("leave", f"To the healer for the pets ({', '.join(out['pets_dead'])})", spot)
            g = self.walk_for_offer(spot, healer.PET_RES_GUMP_ID, "to the healer for the pets")
            if g is None:
                log(f"ghost: no offer for the pets by the healer's spot {spot} (walk {n + 1} of {GHOST_RES_TRIES})")
                continue
            for b in healer.pet_toggles(g):
                if moongate.selected(g, b):
                    continue
                mark = len(self.link.events)
                self.press(g, b)
                if self.link.wait(lambda s: healer.opened_since(self.link, healer.PET_RES_GUMP_ID, mark),
                                  GHOST_GUMP_WAIT_S) is None:
                    break
                g = healer.opened_since(self.link, healer.PET_RES_GUMP_ID, mark)
            self.press(g, labelled_button(g, "Accept") or healer.PET_RES_ACCEPT)
            if self.link.wait(lambda s: not still_dead(s), GHOST_PET_RES_WAIT_S) is not None:
                out["pets_resurrected"] = sorted(dead.values())
                log(f"ghost: the healer resurrected {', '.join(out['pets_resurrected'])}")
                return
            log(f"ghost: the pets' Accept left {', '.join(still_dead(self.link.state()))} dead "
                f"(walk {n + 1} of {GHOST_RES_TRIES})")
        gone = still_dead(self.link.state())
        out["pets_resurrected"] = sorted(v for v in dead.values() if v not in gone)
        log(f"ghost: {', '.join(gone)} still dead after {GHOST_RES_TRIES} walks: on home")

    def ghost_recall(self, out: dict):
        """Mana for the recall (escape.RECALL_MANA; a tome charge costs it too: docs/NOTES.md), 'All Follow Me', the
        recall home with --leave-recall, then home as after a leave (home_landed: its drop-off's refusal noted)."""
        need = escape_mod.RECALL_MANA
        mana = self.link.state()["world"]["self"].get("mana") or 0
        if mana < need:
            log(f"ghost: mana {mana}: waiting for {need} to recall home")
            self.doing("rest", f"Waiting for the mana to recall home ({mana}/{need})")
            if self.link.wait(lambda s: (s["world"]["self"].get("mana") or 0) >= need, GHOST_MANA_WAIT_S) is None:
                raise Abort(f"no {need} mana for the recall home after {GHOST_MANA_WAIT_S:.0f} s")
        if self.team is not None:
            self.team.follow()
        res = self.recall_home(False)
        if not res["ok"]:
            raise Abort(f"the recall home failed ({res['failure']})")
        out["home"] = True
        try:
            self.home_landed(res)
        except Abort as e:
            out["at_home"] = str(e)
            log(f"ghost: home: {e}")

    def walk_for_offer(self, spot, gump_id: int, label: str, max_moves: int = GHOST_TOWN_MOVES) -> dict | None:
        """To within GHOST_HEALER_R of the healer's `spot`, stopped the moment gump `gump_id` opens (the healer's
        offer on our step into his range 4, from any side; steps after it can void the resurrection) -> the open gump,
        else None."""
        mark = len(self.link.events)
        self.mover.walk_to(lambda: spot, GHOST_HEALER_R, label, max_moves=max_moves,
                           stop=lambda s: "offered" if healer.opened_since(self.link, gump_id, mark) else None)
        self.link.wait(lambda s: healer.opened_since(self.link, gump_id, mark), GHOST_GUMP_WAIT_S)
        return healer.opened_since(self.link, gump_id, mark)

    def ghost_away(self, spot, out: dict, label: str):
        """GHOST_AWAY or more from the healer's `spot`, and GHOST_OFFER_GAP_S or more since this began: his offers come
        only on a step into his range 4 from a tile out of it, from any side (his sight isn't needed), and not within 2 s
        of his last one to anyone (docs/NOTES.md "Jacinda's offer, measured": 75 live steps into Jacinda's range at
        Totem). The way off: on the gate landing's side, the way we came in (the resurrection's offer came on it), the
        landing itself when it is that far; else (no landing, or no route there) as far east of him. Totem's nearest
        landings (3857, 2878) and (3859, 2890) are 5 and 7 off Jacinda: off and back is 3 steps each way, and in the
        simulator 2026-12-14 the pets' walk back came within 2 s of the resurrection's offer and got none."""
        t0 = time.monotonic()
        st = self.link.state()
        if cheb(tuple(self.pos(st)[:2]), spot) < GHOST_AWAY:
            land = tuple(out["to"][:2]) if out.get("to") else None
            ways = []
            if land is not None and land != spot:
                dx, dy = land[0] - spot[0], land[1] - spot[1]
                k = max(GHOST_AWAY / max(abs(dx), abs(dy)), 1.0)
                ways.append((spot[0] + round(dx * k), spot[1] + round(dy * k)))
            # east of him, else any other side a route reaches (the Winterlands' Kineta: east of her is the station's
            # platform, no route; simulator 2026-12-19 seed 17 "ghost: off the healer: no route from (6790, 141)")
            ways += [(spot[0] + dx * GHOST_AWAY, spot[1] + dy * GHOST_AWAY)
                     for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1), (1, 1), (-1, 1), (1, -1), (-1, -1))]
            away = next((w for w in ways if self.mover.plan(st, nav.within(w, 1), mobiles=False)[0]), ways[-1])
            self.mover.walk_to(lambda: away, 1, label, max_moves=GHOST_TOWN_MOVES)
        left = GHOST_OFFER_GAP_S - (time.monotonic() - t0)
        if left > 0:
            time.sleep(left)

    def press(self, g: dict, button: int):
        """A reply to gump row `g` with `button`, after a reading pause."""
        self.human.wait("menu")
        self.link.act(actions.gump_reply(serial_of(g["serial"]), serial_of(g["gump_id"]), button,
                                         g.get("layout") or "", g.get("lines") or []))

    def decline_report(self):
        """Every open "Report Murder" gump (a death by players) declined (user 2026-10-10: always decline)."""
        for g in self.link.state()["world"].get("gumps") or []:
            if g.get("open") and serial_of(g["gump_id"]) == healer.REPORT_MURDER_GUMP_ID:
                log("ghost: the Report Murder gump: Decline")
                self.press(g, healer.REPORT_MURDER_DECLINE)

    def go_home(self):
        """--go-home (the Seer, after a run left Logan somewhere): no hunting. Inside a dungeon that allows no recall,
        the escape's way out and the recall home (escape_home); elsewhere the recall home with --leave-recall; at home
        already, neither. Then home as after a leave (home_landed: the bank, the drop-off). Abort when he isn't home."""
        st = self.setup(pets_required=False)
        here, facet = tuple(self.pos(st)[:2]), st["world"]["self"].get("map")
        house = home_mod.for_character(st["world"]["self"].get("name"))
        self.doing("leave", "Going home (--go-home)")
        if escape_mod.recall_forbidden(here, facet):
            log(f"--go-home: inside the dungeon at {here}: the way out, then home")
            res = self.escape_home("--go-home")
            if not res["ok"]:
                raise Abort(f"--go-home: escape failed: {res['failure']}")
        elif house and home_mod.at_home(here, facet, house):
            log(f"--go-home: at home already ({here})")
            res = None
        else:
            log(f"--go-home: at {here}: the recall home")
            if self.team is not None:
                self.team.follow()
            res = self.recall_home(True)
            if not res["ok"]:
                raise Abort(f"--go-home: recall home failed ({res['failure']})")
        self.escaping = True                         # no overall timeout at home either
        self.home_landed(res)
        log(f"--go-home: home at {tuple(self.pos(self.link.state())[:3])}")
        self.doing("done", "Home (--go-home)")

    def walk_in_legs(self, tiles, kind: str = "enter"):
        """walk_in's legs, one --enter-via teleporter each; `kind` "leave": the --leave-via ones up to the leave gate
        (leave_up), no song on the way."""
        self.walk_hits, self.walk_hurt_t, self.coming_seen = None, -1e9, {}
        if self.team is not None:
            self.team.follow()
        i, tries = 0, 0                         # tries: the leg's plans again after no route (walk_in_no_route)
        while (i := self.walk_in_through(tiles, i)) < len(tiles):
            self.walk_in_i = i                  # the leg a hostile player cut short: walk_in_rush goes on from it
            self.shut_t = None
            tile = tiles[i]
            label = f"to the teleporter at {tile[0]},{tile[1]}"
            self.doing(kind, f"Walking to the teleporter at {tile[0]},{tile[1]}", tile)
            if kind == "enter":
                self.walk_in_over(self.link.state())
                if self.corpse_run is not None:
                    self.corpse_on_way(tile)
            if self.team is not None and kind == "enter":
                self.team.song(self.state())
            try:
                # the tile the route onto it steps from: a teleporter on stairs is entered from one side only
                # (the Mausoleum's at 5554,700: from 5554,701 northwards, the step denied and then the move); a way
                # ground items shut (a lowered portcullis): the map's, its walk waits for it to open (shut_wait)
                st = self.link.state()
                path = self.mover.plan(st, nav.within(tile, 0), mobiles=False)[0] \
                    or self.mover.plan(st, nav.within(tile, 0), mobiles=False, items=False)[0]
                # standing on it already (a firing move that didn't fire): _onto sends the one that does
                near = tuple(path[-2]) if path and len(path) >= 2 else tuple(tile[:2]) if path else None
                if near is None:
                    raise Abort(f"{label}: no route onto it")
                dash = False
                self.led, self.lead_label = {}, label
                if kind == "enter" and tuple(tile[:2]) in {tuple(t) for t in self.args.fight_via or []}:
                    self.walk_in_fought(label, near, bail=self.walk_in_over, walk_stop=self.walk_in_over, shut_out=True)
                stop = (lambda s: self.walk_in_stop(s, tile)) if kind == "enter" else self.walk_in_stop
                while why := self.walk_leg(label, near, stop, shut_out=kind == "enter"):
                    st = self.link.state()
                    if why in ("under attack", SHOT_AT) and kind == "enter" and (shy := self.guard_shooters(st)) \
                            and (n := self.steps_to(st, tile)) is not None and n <= TELE_DASH_R:
                        if n > GUARD_FOLLOW_STEPS:
                            if self.walk_in_guarded(label, near, tile, shy):
                                dash = True
                                break
                            continue         # held on the way: the pets fought it (walk_in_fight); walk on
                        if why == SHOT_AT:   # a shot, no hit yet: the dash now (a hit or an attacker: the dash below)
                            log(f"{label}: the {', '.join(sorted({m['kind'] for m in shy}))} shooting at us {n} steps "
                                f"from it; through it now")
                            if self.walk_in_dash(label, near):
                                dash = True
                                break
                            continue
                    if why == SHOT_AT:
                        continue             # its shot no longer reaches us: walk on
                    if why == SONG_DUE:
                        self.team.song(self.state())
                        continue
                    coming = why[len("coming: "):] if why.startswith("coming: ") else None
                    if why == "under attack" or coming:
                        st = self.link.state()
                        path, _ = self.mover.plan(st, nav.within(tile, 0), mobiles=False)
                        what = f"{coming} coming" if coming else "attacked"
                        if path and len(path) - 1 <= TELE_DASH_R:
                            if (blocker := self.dash_blocker(st, path)) is None:
                                log(f"{label}: {what} {len(path) - 1} steps from it; through it now")
                                if self.walk_in_dash(label, near):
                                    dash = True
                                    break
                                continue             # held on the way: the pets fought it (walk_in_dash); walk on
                            log(f"{label}: {what} {len(path) - 1} steps from it; no dash: the way there passes "
                                f"{blocker}")
                        self.walk_in_fight(label, coming=coming)
                    elif why.startswith(IDLE_AHEAD):
                        self.lead_pets(label, apart=kind == "enter",
                                       kill=kind == "enter" and (LEAD_KILL or self.pets_first_leg(tile)))
                    else:
                        self.wait_pets(label, None)
                if not dash and self.team is not None and not self.team.together(self.link.state(), at=tile[:2]):
                    self.wait_pets(label, tile[:2])
                self.onto(tile, label)
            except Abort as e:
                if self.walk_in_through(tiles, i) == i:
                    if kind == "enter" and "no route" in str(e) and self.walk_in_no_route(label, e, tries):
                        tries += 1
                        continue             # the same leg planned again from here
                    raise
                log(f"{label}: {e}; but we are through it already (at its arrival)")
            if self.team is not None:
                self.team.landed(self.state(), "in", leaving=kind == "leave")
            i, tries = i + 1, 0

    def walk_in_no_route(self, label, e, tries: int) -> bool:
        """A walk in's leg found no route (`e`; `tries` plans again so far on this leg), where it stands (P18: what can
        be waited out isn't left for; P19: nor waited on for long). Safe (walk_in_safe): WALK_IN_NO_ROUTE_WAIT_S standing,
        then True (the caller plans the leg again), WALK_IN_NO_ROUTE_TRIES times; after them the way is shut: WalkInOver
        to the gold moongate gold_gate_way finds (walk_in_end: home, then back in on the next visit; WALK_IN_SHUT_MAX
        visits in a row and the run ends at home, ready_to_go_back). False (the caller raises `e`: on_error's escape, as
        before): not safe, or no longer safe while waiting, or shut with no gold moongate in reach or no
        --leave-recall."""
        st = self.link.state()
        if (unsafe := self.walk_in_safe(st)) is not None:
            log(f"{e}; not safe to wait here ({unsafe})")
            return False
        if tries < WALK_IN_NO_ROUTE_TRIES:
            log(f"{e}; safe here: planning again in {WALK_IN_NO_ROUTE_WAIT_S:.0f} s "
                f"({tries + 1}/{WALK_IN_NO_ROUTE_TRIES})")
            self.doing("enter", f"No way on to the teleporter: waiting {WALK_IN_NO_ROUTE_WAIT_S:.0f} s")
            end = time.monotonic() + WALK_IN_NO_ROUTE_WAIT_S
            while time.monotonic() < end:
                time.sleep(0.5)
                if (unsafe := self.walk_in_safe(self.link.state())) is not None:
                    log(f"{label}: no longer safe waiting for a way ({unsafe})")
                    return False
            return True
        self.walk_in_shut_leave(f"the way is shut ({e}; the same after {tries} more plans "
                                f"{WALK_IN_NO_ROUTE_WAIT_S:.0f} s apart)")
        return False

    def walk_in_shut_leave(self, why: str):
        """The walk in's way shut for good (walk_in_no_route's plans again, shut_wait's GATE_SHUT_WAIT_S): WalkInOver to
        the gold moongate gold_gate_way finds (walk_in_end: home, back in on the next visit), the visit counted towards
        WALK_IN_SHUT_MAX (ready_to_go_back). Returns (the caller's error and its escape) with no --leave-recall or no gold
        moongate in reach."""
        if self.args.leave_recall is None or (way := self.gold_gate_way(self.link.state())) is None:
            return
        self.walk_in_shut += 1
        raise WalkInOver(why, way)

    def walk_in_safe(self, st) -> str | None:
        """Why standing here isn't safe on the walk in (walk_in_no_route), None when it is: our hits under
        WALK_IN_SAFE_HITS of the max, something on us, the pets fighting or one down, a hostile player in view or on us."""
        me = st["world"]["self"]
        hits, hmax = me.get("hits"), me.get("hits_max")
        if hits is not None and hmax and hits < WALK_IN_SAFE_HITS * hmax:
            return f"hits {hits}/{hmax}"
        if attackers := self.attackers(st):
            return f"{len(attackers)} on us"
        if self.team is not None and ((busy := self.pets_busy(st)) is not None or (busy := self.team.down(st))):
            return busy
        if self.hostile_spots(st) or not self.player_calm(st):
            return "a hostile player"
        return None

    def walk_leg(self, label, near, stop, shut_out: bool) -> str | None:
        """A walk in's leg's walk_to `near`: a way ground items shut (WalkShut) waited out (shut_wait); stop's reason,
        else None when there."""
        while True:
            try:
                why = self.mover.walk_to(lambda: near, 0, label, stop=stop)
            except WalkShut as e:
                if why := self.shut_wait(label, e, shut_out, stop):
                    return why
                continue
            if why is None:
                self.shut_open(label)
            return why

    def shut_wait(self, label, e: WalkShut, out: bool, stop=None, poll: float = GATE_SHUT_POLL_S) -> str | None:
        """A walk in's leg whose way ground items shut (WalkShut: Inferno level 1's gateway portcullis): standing where
        the walk stopped, `poll` seconds (`stop(st)`'s reason if it fires meanwhile, else None: try the way again).
        Shut GATE_SHUT_WAIT_S since the leg first found it so: the leave by the gold moongate (walk_in_shut_leave) when
        `out` (the walk in's legs: the rest at home and back in after) and one is in reach with --leave-recall, else the
        walk's error as before."""
        now = time.monotonic()
        if self.shut_t is None or self.shut_t[0] != label:
            self.shut_t = (label, now)
            log(f"{label}: the way is shut ({e.what}); waiting up to {GATE_SHUT_WAIT_S:.0f} s for it to open")
            self.count("ways_shut")
        elif now - self.shut_t[1] > GATE_SHUT_WAIT_S:
            self.shut_t = None
            why = f"{label}: the way still shut after {GATE_SHUT_WAIT_S:.0f} s ({e.what})"
            if out:
                self.walk_in_shut_leave(why)
            raise Abort(why)
        self.doing("hold", f"Waiting for the way to open: {e.what}")
        end = now + poll
        while time.monotonic() < end:
            st = self.state()
            if stop is not None and (why := stop(st)):
                return why
            time.sleep(POLL_S)
        return None

    def shut_open(self, label):
        """A leg's walk shut_wait waited for got there: its log line."""
        if self.shut_t is not None and self.shut_t[0] == label:
            log(f"{label}: the way is open again after {time.monotonic() - self.shut_t[1]:.0f} s")
            self.shut_t = None

    def walk_in_through(self, tiles, i: int) -> int:
        """The index of the first --enter-via teleporter from `i` on still ahead: past every one whose known
        arrival (the store's teleporters) we stand within WALK_IN_ARRIVED_R of. Live 2026-10-18 21:05:41-43: under
        attack 3 tiles from the last one, the step off the tank went onto its neighbour (5522, 636), also a
        teleporter, and put us on Maus 3 at (5199, 736); the walk on to it then aborted, "no route from (5199, 736)"."""
        st = self.link.state()
        facet = st["world"]["self"].get("map") or 0
        pos = tuple(self.pos(st)[:2])
        known = self.memory.teleporters(facet)
        for j in range(len(tiles) - 1, i - 1, -1):
            dest = known.get(tuple(tiles[j][:2]))
            if dest is not None and (dest[0] or 0) == facet and cheb(pos, dest[1:3]) <= WALK_IN_ARRIVED_R:
                return j + 1
        return i

    def dash_blocker(self, st, path) -> str | None:
        """walk_in's dash: a monster in war mode, or an idle gripper (DASH_IDLE_GRIP), within DASH_CLEAR_R of a tile of the
        way still ahead (`path`, from
        where we stand), not one already beside us -> "the <kind> at (x, y)", else None. Dashing past it is walking
        into it: live 2026-11-02 16:27:58-28:07 (hunt-20261102-142649-1bdb) "attacked 11 steps from it; through it now"
        on Tidal Tomb level 1 went in among a dungeon-nest crab, a lowtide scavenger and a bottomfeeder by the
        teleporter; the bottomfeeder's grip held him 2.6 s among them, 74 -> 0 (docs/NOTES.md "Tidal Tomb: dead
        dashing for the teleporter"). An idle gripper (tamer.GRIPPERS) there the same (DASH_IDLE_GRIP): it wakes on
        Logan in front and holds him a step short; the stand first, then the walk's lead sends the pets at it."""
        ahead = [tuple(t[:2]) for t in path[1:]]
        idle = [(c, kind) for c, kind in self.war_monsters(st, war=False) if kind in tamer.GRIPPERS] \
            if DASH_IDLE_GRIP else []
        for c, kind in self.war_monsters(st) + idle:
            if any(cheb(c, t) <= DASH_CLEAR_R for t in ahead):
                return f"the {kind} at {c}"
        return None

    def war_monsters(self, st, war: bool = True) -> list:
        """[((x, y), kind)] of the monsters in war mode (`war` False: the idle ones) in view, our pets, the dead and those
        already beside us (a dash leaves those behind) left out."""
        here = tuple(self.pos(st)[:2])
        world = st["world"]
        labels = world.get("labels") or {}
        pets = set(self.team.roster) if self.team is not None else set()
        out = []
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in pets or s in self.dead or mob.get("x") is None or mob.get("pet") \
                    or bool((mob.get("flags") or 0) & threats.FLAG_WARMODE) != war \
                    or threats.identify(mob, labels.get(key))[0] != "monster" or cheb((mob["x"], mob["y"]), here) <= 1:
                continue
            out.append(((mob["x"], mob["y"]), aggro.type_key(labels.get(key) or mob.get("name"))))
        return out

    def walk_in_stop(self, st, tile=None) -> str | None:
        """walk_in's stop: something attacking us or our hits falling (a calamity casts from 13 tiles,
        beyond CASTER_REACH: simulator seeds 15 and 16 died to one walking on), else (the walk in's legs: the teleporter
        `tile`) an awake shy shooter's shot reaching us (Team.shot_here) within TELE_DASH_R route steps of it (SHOT_AT),
        else (the walk in's legs) a monster in war mode coming at us (coming; WALK_IN_COMING or pets_first_leg, not
        deprived of oxygen) -> "coming: <kind> in war mode N tiles off", else a lagging pet, else (the walk in's legs:
        LEAD_IN or pets_first_leg, LEAD_TELE; a leave's: of reach LEAD_LEAVE_REACH or more) an idle melee monster by the
        way ahead with us in front (idle_ahead), else (the walk in's legs) a barding song due (SONG_DUE). The run's end
        asked for: walk_in_over."""
        self.walk_in_over(st)
        if tile is None:
            self.leave_zones(st)
        if self.team is not None and (self.walk_hurt(st) or self.attackers(st)):
            return "under attack"
        if tile is not None and self.team is not None and self.team.shot_here(st) \
                and (n := self.steps_to(st, tile)) is not None and n <= TELE_DASH_R:
            return SHOT_AT
        first = self.pets_first_leg(tile)
        if (WALK_IN_COMING or first) and tile is not None and self.oxygen_floor() is None and (who := self.coming(st)):
            return f"coming: {who}"
        lead = tile is not None and (LEAD_IN or first or LEAD_TELE and (n := self.steps_to(st, tile)) is not None
                                     and n <= TELE_DASH_R)
        if why := self.pets_lagging(st) or (self.idle_ahead(st) if lead else None):
            return why
        if tile is None and LEAD_LEAVE_REACH > 0 and (why := self.idle_ahead(st, LEAD_LEAVE_REACH)):
            return why
        return SONG_DUE if tamer.SONGS_ON_WALK and tile is not None and self.team is not None \
            and self.team.song_due(st) is not None else None

    @staticmethod
    def pets_first_leg(tile) -> bool:
        """The walk in's leg to the teleporter `tile` walked pets first (PETS_FIRST_VIA): the coming stop, the lead and
        its 'All Kill' on it whatever WALK_IN_COMING, LEAD_IN and LEAD_KILL say."""
        return tile is not None and tuple(tile[:2]) in {tuple(t[:2]) for t in PETS_FIRST_VIA}

    def guard_shooters(self, st) -> list[dict]:
        """walk_in_guarded's case: the awake shy shooters (aggro.shy: aggro.SHY_EXTRA, the ranged and caster shy kinds)
        whose shot reaches us (Team.shot_here), with nothing but such shooters on us (attackers): a melee monster on us
        goes today's way (the dash within TELE_DASH_R, else walk_in_fight). [] otherwise."""
        if self.team is None:
            return []
        if any(not aggro.shy(aggro.type_key(a["name"])) for a in self.attackers(st)):
            return []
        return self.team.shot_here(st)

    def steps_to(self, st, tile) -> int | None:
        """Route steps from where we stand onto `tile`: the walk's planned route (Mover.route, ending beside it) when we
        stand on it, else a plan; None with no route."""
        route, here = getattr(self.mover, "route", None), tuple(self.pos(st)[:2])
        if route and here in route and cheb(route[-1], tile) <= 1:
            return len(route) - route.index(here) - (route[-1] == tuple(tile[:2]))
        path, _ = self.mover.plan(st, nav.within(tile, 0), mobiles=False)
        return len(path) - 1 if path else None

    def walk_in_guarded(self, label, near, tile, shy) -> bool:
        """On the walk in to an --enter-via teleporter, an awake shy shooter's shot reaching us (guard_shooters: the
        idols round Mount Petram level 1's strip): 'All Guard Me' (Team.say spaces it past the speech throttle) and on
        to `near`, the tile its step goes from, at flight pace (no stand: walk_in_fight's is what not to do here); a
        ready heal potion below --heal-at on the way. The guarding pets go at the shooters, which then shoot the
        nearest of us to them. 'All Follow Me' GUARD_FOLLOW_STEPS route steps from the teleporter (walk_in_legs takes a
        shot nearer than that the dash's way, no guard). Beside it: through once both live pets are within
        tamer.FOLLOW_R of it (Team.together),
        else at most GUARD_WAIT_S for them, out of the shot when a tile is (Team.cover), then through anyway: on 'All
        Follow Me' a pet in view comes through with us; one left behind is claimed later, Logan dead isn't.
        User 2026-12-14; live 2026-12-14 00:32:25-37 (hunt-20261214-003132-87b9): the walk on follow with the pets
        behind him, three idols' volleys all on Logan, 100 -> 30 through the strip (docs/NOTES.md "Mount Petram: the
        four live strip passes of 2026-12-14"). Held on the way (Mover.held): walk_in_dash's way, walk_in_fight and
        False. True when beside the teleporter, ready for the step."""
        kinds = ", ".join(sorted({m["kind"] for m in shy}))
        log(f"{label}: the {kinds} shooting at us on the way in; the pets guard, walking on")
        self.doing("enter", "Shot at on the way in: the pets guard, walking on")
        self.count("guard_walks")
        self.team.guard_t = -1e9
        self.team.guard()
        follow = False

        def stop(s):
            nonlocal follow
            if self.mover.held(s):
                return "held"
            if not follow and (n := self.steps_to(s, tile)) is not None and n <= GUARD_FOLLOW_STEPS:
                follow = True
                return "follow"
            return None
        while why := self.mover.walk_to(lambda: near, 0, label, urgent=True, stop=stop):
            if why == "held":
                log(f"{label}: held on the way; the pets take what's on us")
                self.walk_in_fight(label)
                self.team.follow(wait=False)
                return False
            n = self.steps_to(self.link.state(), tile)        # "follow"
            log(f"{label}: the pets guarded the way; 'All Follow Me' {n} steps from it")
            self.team.follow(wait=False)
        if not follow:
            log(f"{label}: the pets guarded the way; 'All Follow Me' beside it")
            self.team.follow(wait=False)
        self.walk_in_gather(label, near, tile)
        return True

    def walk_in_gather(self, label, near, tile):
        """walk_in_guarded's last wait beside the teleporter `tile`: up to GUARD_WAIT_S for both live pets within
        tamer.FOLLOW_R of it (Team.together; a dead one goes through as a ghost or is claimed later), a heal potion
        below --heal-at meanwhile, one walk out of the shot (Team.cover) when it reaches us here; then back to `near`."""
        st = self.state()
        if self.team.together(st, at=tile[:2]):
            return
        end, moved = time.monotonic() + GUARD_WAIT_S, False
        if GUARD_WAIT_S > 0:
            log(f"{label}: waiting up to {GUARD_WAIT_S:.1f} s for the pets "
                f"({self.pets_lagging(st) or 'not all beside it'})")
            self.doing("enter", "Waiting a moment for the pets")
        while time.monotonic() < end:
            st = self.state()
            if self.team.together(st, at=tile[:2]):
                break
            me = st["world"]["self"]
            if me.get("hits") is not None and self.frac(me) < self.args.heal_at and self.heal(st):
                continue
            if not moved and self.team.shot_here(st) and self.team.cover(st):
                moved = True
                continue
            time.sleep(POLL_S)
        else:
            log(f"{label}: the pets not all within {tamer.FOLLOW_R} of it"
                + (f" after {GUARD_WAIT_S:.1f} s" if GUARD_WAIT_S > 0 else "")
                + f" ({self.pets_lagging(self.link.state()) or 'not all beside it'}); through, they follow in view")
        if moved and tuple(self.pos(self.link.state())[:2]) != tuple(near):
            self.mover.walk_to(lambda: near, 0, label, urgent=True)

    def walk_in_dash(self, label, near) -> bool:
        """Attacked within TELE_DASH_R route steps of the teleporter (walk_in): 'All Follow Me' without waiting for the
        pets and on to `near`, the tile its step goes from, at flight pace (no pause, no stop for the attackers);
        a ready heal potion below --heal-at on the way. walk_in then steps through without waiting for the pets
        beside it: on 'All Follow Me' they come through with us while in view (user 2026-10-20); one left behind
        can be claimed from the stablemaster, Logan dead can't. Live 2026-10-20 22:57:15-31
        (hunt-20261020-223926-1d18): attacked 13 steps from 5522,637, the pets guarded and Logan stood in an
        abomination's, a devourer beetle's and an insane reanimator's hits (potions at 60 and 62, the vet at 56)
        until the user walked him through (user: "Logan was dying to a mob instead of running to Maus 3").
        Held in place on the way (Mover.held: a bottomfeeder's grip, a net): the dash is over, the pets on follow
        would let it all hit us; walk_in_fight ('All Guard Me' and the fight order) instead, and False (walk_in walks
        on after). Live 2026-11-02 16:28:02-07 (hunt-20261102-142649-1bdb): gripped 4 from the teleporter among a
        bottomfeeder, a lowtide scavenger and two crabs, the pets following, 74 -> 0 in 2.6 s held (docs/NOTES.md
        "Tidal Tomb: dead dashing for the teleporter"). The potion goes out on the move (drink_on_the_move), no stop:
        live 2026-12-14 21:33:55.58-57.01 (hunt-20261214-212535-2d8f) the dash's potion stop at 77 beside an amber
        elemental 4 steps from Mount Petram's north strip held Logan 1.52 s in its shards (-32, radius 2) and a broken
        idol's volley, dead on the strip (docs/NOTES.md "Mount Petram: dead dashing past an amber elemental (2026-12-14
        21:33)"). True when at `near`."""
        self.doing("enter", "Attacked near the teleporter: through it now")
        self.team.follow(wait=False)
        why = self.mover.walk_to(lambda: near, 0, label, urgent=True,
                                 stop=lambda s: "held" if self.mover.held(s) else None)
        if why == "held":
            log(f"{label}: held on the dash; the pets take what's on us")
            self.walk_in_fight(label)
            self.team.follow(wait=False)
            return False
        return True

    def no_idle(self, st) -> bool:
        """Mover.no_idle: no walk pause or sidestep while walking out or with a monster in war mode in view (live
        2026-10-17 19:04:08-15: a ~7 s look-around pause 2 tiles from the leave gate while an apparition in war
        mode came 6 tiles onto Logan; dead 3.5 s after its first hit). The runner never sets Mover.danger, the
        lumber guards' zones that already stopped these pauses."""
        if self.walking_out:
            return True
        world = st["world"]
        return any((m.get("flags") or 0) & aggro.WAR and combat.attackable(world, key)[0]
                   for key, m in world["mobiles"].items())

    def walk_hurt(self, st) -> bool:
        """Our hits fell since the last look (walk_in: `walk_hits`, `walk_hurt_t`)."""
        hits = st["world"]["self"].get("hits")
        fell = hits is not None and self.walk_hits is not None and hits < self.walk_hits
        self.walk_hits = hits
        if fell:
            self.walk_hurt_t = time.monotonic()
        return fell

    def coming(self, st, but: int | None = None) -> str | None:
        """A planned walk out's stop (leave_by_gate) and what keeps its stand going (walk_in_fight): a monster in war
        mode within COMING_R that sees us, fights no one else (Team.elsewhere) and comes on (not aggro.shy: it shoots from
        where it stands), while it comes nearer (nearer than ever within the last COMING_S) -> "<kind> in war mode N
        tiles off", the nearest, else None. Live 2026-10-28 22:53:04.5-09.2 (hunt-20261028-222328-f677): the time-up
        walk's route ran north-east up a lowtide scavenger's way, in war mode from 10 tiles; three steps took Logan
        beside it with the pets on follow behind him, and he died there 12.7 s later. `but`: not this one."""
        if self.team is None:
            return None
        v, world, now = self.team.view(st), st["world"], time.monotonic()
        best = None
        for m in v.mobs:
            d = cheb(m["pos"], v.pos)
            if not m["war"] or m["shy"] or m["serial"] == but or d > COMING_R or not v.sees(m, v.pos, COMING_R) \
                    or self.team.elsewhere(st, world["mobiles"].get(key_of(m["serial"])) or {}, m["serial"]):
                continue
            t, least = self.coming_seen.get(m["serial"], (now, d))
            if d < least:
                t, least = now, d
            self.coming_seen[m["serial"]] = (t, least)
            if now - t <= COMING_S and (best is None or d < best[0]):
                best = (d, m["kind"])
        return f"{best[1]} in war mode {best[0]} tiles off" if best else None

    def pets_lagging(self, st) -> str | None:
        """A pet of the roster out of view or farther than WALK_IN_LAG_R."""
        if self.team is None:
            return None
        pets = {p["serial"]: p for p in self.team.pets(st)}
        if tamer.PET_LAG_LOOK and self.args.winterlands:
            self.team.pet_look(st)
        r = WL_PET_LAG_R if self.args.winterlands and self.visit is not None and not self.team.pet_waiting() \
            else WALK_IN_LAG_R            # waiting for one on its way (Team.pet_coming): till it is near again
        for s, name in self.team.roster.items():
            p = pets.get(s)
            if p is None:
                return f"{name} out of view"
            if p["dist"] > r:
                return f"{name} {p['dist']} tiles off"
        self.team.pet_wait = None         # all near: the wait is over, from here on by WL_PET_LAG_R again
        return None

    def pets_apart(self, st) -> list[tuple]:
        """The live pets of the roster out of view or farther than WALK_IN_LAG_R -> [(serial, "Bussin out of view" /
        "AlaFlambe 12 tiles off")]; a ghost in view, or one out of view since its death (Team.dead_since), isn't one."""
        if self.team is None:
            return []
        pets, out = {p["serial"]: p for p in self.team.pets(st)}, []
        for s, name in self.team.roster.items():
            p = pets.get(s)
            if p is None:
                if s not in self.team.dead_since:
                    out.append((s, f"{name} out of view"))
            elif not p["dead"] and p["dist"] > WALK_IN_LAG_R:
                out.append((s, f"{name} {p['dist']} tiles off"))
        return out

    def gathers(self, st, severity) -> bool:
        """gather_pets' leaves: PLANNED ones and one for a pet's sake (attention, Logan at --heal-at or more with nothing
        on him); a leave for our own hits only with GATHER_HURT; never a hostile player's (urgent) nor a time rift's
        (rift_threat: its spawns kill the pets in seconds where they stand; they come on 'All Follow Me')."""
        if self.team is None or severity == "urgent" or self.rift is not None:
            return False
        if severity in PLANNED or GATHER_HURT:
            return True
        me = st["world"]["self"]
        return not self.attackers(st) and me.get("hits") is not None and self.frac(me) >= self.args.heal_at

    def gather_stop(self, s) -> str | None:
        """gather_pets' walk back stops for a hostile player, an attacker on us or our hits below --heal-at."""
        if self.player_threat(s):
            return "a hostile player"
        if self.attackers(s):
            return "under attack"
        me = s["world"]["self"]
        return "hurt" if me.get("hits") is not None and self.frac(me) < self.args.heal_at else None

    def leave_hold(self, st, reason) -> bool:
        """LEAVE_HOLD: hold a survival leave of severity attention (our hits, a pet's sake; not a hostile player's flight
        nor a time rift's) while the pets fight what would follow us out: an awake melee monster within its reach +
        LEAVE_HOLD_X of us, not pacified, with a live pet in view (Team.melee_near); or, while the pets fight (pets_busy),
        a pet command other than 'All Follow Me' said by hand within LEAVE_HOLD_S (Team.user_said: the walk out stops for
        it). True while held: the tick runs its fight (combat_step, no pull: 'All Guard Me' with one on us, a potion, the
        vet supplies, peace, the stand-off and the retreat). Over when neither holds any more or LEAVE_HOLD_S after its
        start (once a leave: `over`, then the leave); healed past the leave rule meanwhile, the reason goes and so does
        the leave. Logged "holding the leave (<why>): <what>; the pets on it first"."""
        why, severity = reason
        if not LEAVE_HOLD or self.team is None or severity != "attention" or self.rift is not None:
            return False
        lh, now = self.leave_held, time.monotonic()
        if lh is not None and lh.get("over"):
            return False
        what = None
        if on := self.team.melee_near(st, LEAVE_HOLD_X):
            what = f"the {on[0]['kind']} 0x{on[0]['serial']:08X} {cheb(on[0]['pos'], self.pos(st))} off"
        elif (said := self.team.user_said(now - LEAVE_HOLD_S)) and (busy := self.pets_busy(st)):
            what = f"the pets told \"{said}\" by hand, {busy}"
        if what is None:
            if lh is not None:
                log(f"leave held {now - lh['t0']:.0f} s: nothing on us now; leaving")
                lh["over"] = True
            return False
        if lh is None:
            lh = self.leave_held = {"t0": now}
            self.count("leave_holds")
            log(f"holding the leave ({why}): {what}; the pets on it first")
        elif now - lh["t0"] > LEAVE_HOLD_S:
            log(f"leave held {LEAVE_HOLD_S:.0f} s: {what} still; leaving")
            lh["over"] = True
            return False
        self.doing("hold", f"Holding the leave: {what}")
        return True

    def gather_pets(self, st, reason) -> str | None:
        """Before a leave that isn't to survive (gathers): a live pet apart (pets_apart) -> back toward it (Team.rejoin,
        route-bounded; "walked"); back with them and a pet fighting (pets_busy) -> "fight": the tick holds the leave with
        the care only (care_step: vet supplies, heal, stand-off), no target taken up, no patrol. The pets apart all in view
        and fighting -> "fight" too, from where we stand: the walk back would go into their fight, which the fight's own
        rules kept us out of (the stand-off from an area hit on its target, 12 off). Live 2026-12-11 00:28:43
        (hunt-20261210-223923-2dbf, Tidal Tomb level 2): the stop's "done: Bussin at 12; back to the pets before leaving"
        walked Logan from his stand-off to 4 off Bussin on a combustive zoa; its scorch, then a frenzyfin, dead in 15 s.
        The walk back's own stop (gather_stop: a hostile player, a monster on us, hurt) -> "held": the tick's whole fight
        and care this time, the leave held; before, the stopped walk counted as "walked" and the tick ended there, so 3 s
        of "back to Bussin" ticks at 21-57 hits went by with no heal and no fight (the same run, 00:28:55-58).
        Pets near from the start (no gather begun): the leave as before. Up to GATHER_S from the first such leave (at time
        up, not past --timeout + 60 s). Out of time, no way back to the pet within the bound (Team.rejoin_why) or nowhere
        to look for it: the leave goes without it, logged
        ("leaving without the pets (Bussin out of view): ...") with a `pet_left_behind` juncture (attention); None: leave
        now. Live 2026-10-31 19:14:58 (hunt-20261031-184304-5745): the V* leave walked off 31 tiles from the pets fighting
        out of view, "the pets aren't within 3 tiles after 20 s; going on"; they died there, then Logan (docs/NOTES.md
        "Tidal Tomb level 2: the leave without the pets")."""
        why, severity = reason
        if not self.gathers(st, severity):
            return None
        apart = self.pets_apart(st)
        busy = None if apart or self.gather is None else self.pets_busy(st)   # their fight, once we came back to it
        if not apart and not busy:
            return None
        now = time.monotonic()
        g = self.gather
        if g is None:
            g = self.gather = {"t0": now, "gave_up": False}
            self.count("gathers")
            log(f"{why}: {', '.join(t for _, t in apart) or busy}; back to the pets before leaving")
        if g["gave_up"]:
            return None
        cause = None
        if now - g["t0"] > GATHER_S:
            cause = f"not with us after {GATHER_S:.0f} s"
        elif (self.finished() or self.timed_out()) and self.timed_out(60.0):
            cause = "a minute past the run's time"
        if cause is None and not apart:
            return "fight"
        if cause is None and (stop := self.gather_stop(st)):
            self.doing("hold", f"Back for the pets before leaving: {stop} first")
            return "held"
        if cause is None and (busy := self.pets_busy(st)) \
                and not ({s for s, _ in apart} - {p["serial"] for p in self.team.pets(st)}):
            if not g.get("waited"):
                g["waited"] = True
                log(f"{why}: {busy}, {', '.join(t for _, t in apart)}; waiting out of their fight, then back to them")
            return "fight"
        if cause is None:
            self.doing("leave", "Going back for the pets before leaving")
            moved = self.team.rejoin(st, only={s for s, _ in apart}, stop=self.gather_stop)
            if self.team.rejoin_why:
                cause = self.team.rejoin_why
            elif moved or now < self.team.follow_until:
                if not moved:
                    time.sleep(POLL_S)            # 'All Follow Me' said: they come
                return "walked"
            else:
                cause = "not in view where it was last seen"
        if not apart:
            log(f"leaving: the pets' fight ({busy}) {cause}")
            g["gave_up"] = True
            return None
        names = ", ".join(t for _, t in apart)
        log(f"leaving without the pets ({names}): {cause}")
        self.count("left_pets")
        self.memory.juncture("hunt", "pet_left_behind", f"Leaving without the pets ({why}): {names}: {cause}",
                             "attention", {"leg": "leave", "why": why, "apart": [t for _, t in apart], "cause": cause,
                                           "pets": self.team.summary()["pets"]})
        g["gave_up"] = True
        return None

    def idle_ahead(self, st, min_reach: int = LEAD_MIN_REACH) -> str | None:
        """A planned walk's stop (leave_by_gate's, walk_in_stop): an idle melee monster (aggro.melee) whose reach
        (aggro.melee_reach: the giant pincer crab's 2, else 1) plus LEAD_MARGIN covers one of the walk's next LEAD_LOOK
        route tiles (Mover.route) in its sight, with us in front there (the pets followed step by step, tamer.follow: none
        as near it), while one of us is in its aggro range and sight now (its wake goes on: the step-in's model, the
        simulator's) -> "idle ahead: ...", the nearest such tile's monster kept in `ahead` for lead_pets. The next tile
        in its reach plus margin with no wake going on yet: passed (logged), today's walk. A monster led for or passed
        isn't looked at again on this walk (`led`). Not while deprived of oxygen (oxygen_floor)."""
        if not LEAD or self.team is None or self.oxygen_floor() is not None:
            return None
        route = getattr(self.mover, "route", None)
        if not route:
            return None
        v = self.team.view(st)
        here = tuple(v.pos[:2])
        try:
            ahead = route[route.index(here) + 1:][:LEAD_LOOK]
        except ValueError:
            return None              # off the planned route: the walk plans again
        best = None
        for m in v.mobs:
            if m["war"] or m["never"] or m["serial"] in self.led or not aggro.melee(m["kind"]):
                continue
            reach = aggro.melee_reach(m["kind"])
            if reach < min_reach:
                continue
            reach += LEAD_MARGIN
            if cheb(m["pos"], here) > reach + len(ahead):
                continue
            pets, k = list(v.pets), None
            for i, t in enumerate(ahead):
                pets = tamer.follow(pets, t)
                if cheb(m["pos"], t) <= reach and v.sees(m, t, reach):
                    k = i
                    break
            if k is None or (best is not None and k >= best[0]):
                continue
            d = cheb(m["pos"], ahead[k])
            if any(cheb(m["pos"], p) <= d and v.sees(m, p, m["r"]) for p in pets):
                continue                 # a pet as near it there: it takes the pet
            if not (v.sees(m, v.pos, m["r"]) or any(v.sees(m, p, m["r"]) for p in v.pets)):
                if k == 0:
                    self.led[m["serial"]] = "passed"
                    log(f"{self.lead_label}: the idle {m['kind']} 0x{m['serial']:08X} at {m['pos'][:2]} reaches our "
                        f"next step {ahead[0]} (reach {reach - LEAD_MARGIN}) and none of us is in its range and sight "
                        f"yet; walking on")
                continue
            best = (k, m, reach - LEAD_MARGIN)
        if best is None:
            return None
        k, m, reach = best
        self.ahead = {"m": m, "k": k, "reach": reach}
        return f"{IDLE_AHEAD}: the {m['kind']} 0x{m['serial']:08X} at {m['pos'][:2]}, step {k + 1}"

    def lead_pets(self, label, apart: bool = False, kill: bool = False):
        """idle_ahead's stop: let the pets go first. The step-back tile (tamer.Team.step_plan, up to LEAD_STEPS steps and
        turns: a pet the nearest of us in its range and sight there, by STEP_IN_GAP, Logan out of its reach plus
        LEAD_MARGIN; not into another idle monster's range and sight that doesn't see us here). None with a pet more than
        a tile off: held up to LEAD_CLOSE_S for them to close up on follow, then planned again. Stepped to
        (Team.step_tiles), then held up to LEAD_HOLD_S for its wake (war mode), its leaving the view, an attack on us or a
        hit; the walk then goes on and its stops take what's awake (coming, attackers: walk_in_fight). Still no tile (the
        pets lagging or dead, other idle monsters' sight): today's walk past it, but `kill` (the walk in's with LEAD_KILL
        or on a pets_first_leg): the pets at it from where we stopped. `apart` (the walk in's): apart from the pets for
        its first hit where that lands round the one it takes (lead_apart)."""
        a, self.ahead = self.ahead, None
        if a is None:
            return
        serial, reach = a["m"]["serial"], a["reach"]
        key = f"0x{serial:08X}"
        self.led[serial] = "led"
        st = self.link.state()
        hits0 = st["world"]["self"].get("hits")

        def done(s):
            mob = s["world"]["mobiles"].get(key)
            hits = s["world"]["self"].get("hits")
            return mob is None or bool((mob.get("flags") or 0) & aggro.WAR) or bool(self.attackers(s)) \
                or (hits is not None and hits0 is not None and hits < hits0)

        def plan_from(s):
            v = self.team.view(s)
            m = next((o for o in v.mobs if o["serial"] == serial), None)
            pets = [(p["name"], (p["x"], p["y"])) for p in self.team.pets(s) if not p["dead"]]
            if m is None or m["war"] or not pets or v.walk is None:
                return v, m, pets, None
            seen = {o["serial"] for o in v.wakes(v.pos, margin=0)}          # those that see us here already
            plan = self.team.step_plan(s, v, m, v.pos, pets, LEAD_STEPS, allow=seen)
            return v, m, pets, plan if plan is None or cheb(plan[0], m["pos"]) > reach + LEAD_MARGIN else None
        v, m, pets, plan = plan_from(st)
        if m is None or m["war"]:
            return
        head = (f"{label}: the idle {m['kind']} 0x{serial:08X} at {m['pos'][:2]} reaches step {a['k'] + 1} of the "
                f"route (reach {reach}) with us in front")
        if plan is None and any(p["dist"] > 1 for p in self.team.pets(st) if not p["dead"]):
            log(f"{head}; stopping at {tuple(v.pos[:2])} for the pets to close up")
            self.doing("hold", f"Letting the pets close up by the {m['kind']}", tuple(v.pos[:2]), serial)
            t0 = time.monotonic()
            s = self.lead_wait(lambda s: done(s) or all(p["dist"] <= 1 for p in self.team.pets(s) if not p["dead"]),
                               LEAD_CLOSE_S)
            st = self.link.state()
            if s is not None and done(s):
                self.lead_end(label, m["kind"], st, key, time.monotonic() - t0, None)
                return
            v, m, pets, plan = plan_from(st)
            if m is None or m["war"]:
                return
        if plan is None:
            self.count("lead_none")
            why = f"no tile within {LEAD_STEPS} steps where a pet is the nearest of us to it " \
                  f"({'no pet alive in view' if not pets else 'pets ' + ', '.join(f'{n} {p}' for n, p in pets)})"
            if kill and pets and self.team.kill_order is not None and self.team.kill_order_over(st):
                # an earlier lead's 'All Kill' target dead or gone on the walk: no fight tick cleared it (Team.care),
                # and it held this one's 'All Kill' back (live 2026-12-21 18:55:57: the noughtilus's, the bottomfeeder
                # walked onto and its grip)
                self.team.guard_needed = True
            if kill and LEAD_GUARD and pets and not any(cheb(p, m["pos"]) <= 1 or v.we_see(m, p, combat.VIEW_RANGE)
                                                        for _n, p in pets):
                log(f"{head}; {why}, none seeing it (they ignore 'All Kill'): 'All Guard Me', here till it comes")
                self.doing("hold", f"The pets on guard for the {m['kind']} ahead", tuple(v.pos[:2]), serial)
                self.count("lead_guards")
                self.team.guard_t = -1e9
                self.team.guard()
                t0 = time.monotonic()
                st = self.lead_wait(done, LEAD_HOLD_S)
                self.lead_end(label, m["kind"], st, key, time.monotonic() - t0, None)
                if st is not None and (key in st["world"]["mobiles"] or self.attackers(st)):
                    self.walk_in_fight(label, coming=m["kind"])
                else:
                    self.team.follow()
                return
            if not (kill and pets and self.team.kill_order is None):
                log(f"{head}; {why}; walking on")
                return
            # its wake on us is going on (idle_ahead's trigger) and on follow the pets trail us: they go at it first
            # from here while we hold short of its reach (LEAD_KILL)
            log(f"{head}; {why}; the pets at it from here ('All Kill'), holding short of it")
            self.doing("hold", f"Sending the pets at the {m['kind']} ahead", tuple(v.pos[:2]), serial)
            self.count("lead_kills")
            self.team.all_kill(serial)
            hits1, other = self.link.state()["world"]["self"].get("hits") or 0, None

            def over(s):
                nonlocal other
                if self.attackers(s) or key not in s["world"]["mobiles"]:
                    return True
                if not LEAD_HEAR:
                    return False
                other = self.coming(s, but=serial)
                return other is not None or (s["world"]["self"].get("hits") or 0) < hits1
            st = self.lead_wait(over, LEAD_HOLD_S)
            log(f"{label}: " + (f"{other} coming" if other is not None and st is not None else f"the {m['kind']} " + (
                "on us" if st is not None and self.attackers(st) else "still up after "
                f"{LEAD_HOLD_S:.0f} s" if st is None else "gone" if key not in st["world"]["mobiles"] else
                "still up, a hit on us")))
            return
        tile, path, pet, gap = plan
        self.count("leads")
        log(f"{head}; stopping at {tuple(v.pos[:2])} for the pets to lead: back to {tile[:2]} in {len(path)} steps, "
            + (f"out of its sight, {pet} in it" if gap is None else f"{pet} nearer by {gap:.1f}"))
        self.doing("hold", f"Letting the pets go first by the {m['kind']}", tile[:2], serial)
        if path:
            self.team.step_tiles(path, None)
        apart = self.lead_apart(label, m, serial) if apart else None
        t0 = time.monotonic()
        st = self.lead_wait(done, LEAD_HOLD_S)
        self.lead_end(label, m["kind"], st, key, time.monotonic() - t0, pet)
        if apart is not None:
            mob = None if st is None else st["world"]["mobiles"].get(key)
            if mob is not None and (mob.get("flags") or 0) & aggro.WAR and not self.attackers(st):
                hits1 = st["world"]["self"].get("hits")
                wake_s = tamer.FIRST_HIT_S.get(m["kind"], 0.0)
                log(f"{label}: holding {wake_s:.1f} s apart from the pets for the {m['kind']}'s first hit on the one "
                    f"it takes")
                self.link.wait(lambda s: bool(self.attackers(s)) or (s["world"]["self"].get("hits") or 0) < (hits1 or 0),
                               wake_s)
            self.team.follow("info", wait=False)

    def lead_wait(self, pred, seconds: float):
        """lead_pets' link.wait with his eyes open (LEAD_EYES; P1): each state it reads goes through Team.update, and a hit
        due on our tile (a wind-up, a dig's mark: Team.landing, windup_on_us, digs) or an awake area hitter within its
        reach of us (Team.area_zone: the oozing noughtilus's ooze, 2) is stepped off as in a fight (Team.windup_step,
        stand_off), then the hold goes on for the rest of its time."""
        end, team = time.monotonic() + seconds, self.team
        hot = False

        def look(s):
            nonlocal hot
            hot = False
            if pred(s):
                return True
            team.update(s)
            pos = self.pos(s)
            hot = bool(team.digs) or team.landing(s, pos) or bool(team.windup_on_us(s)) \
                or any(cheb(pos, t) < r for t, r in team.area_zone(s).items())
            return hot
        while True:
            st = self.link.wait(look if LEAD_EYES else pred, max(0.0, end - time.monotonic()))
            if st is None or not hot:
                return st
            if time.monotonic() >= end:
                return None
            if not (team.windup_step(st) or team.stand_off(st)):
                time.sleep(0.1)

    def lead_apart(self, label, m, serial) -> dict | None:
        """lead_pets at a monster whose hit lands on everyone within a tile or more of the one it takes (tamer.
        TARGET_AREA_FAR's keep of 2+; the pets on follow keep within a tile of us, so its first hit on the pet it wakes
        on lands on us too): 'All Stay', then Logan that far from each of them out of its sight (tamer.Team.apart, the
        step-in's). -> the apart's state when he stepped; None otherwise (no such hit, no tile: the pets back on
        follow)."""
        keep = (tamer.TARGET_AREA_FAR.get(m["kind"]) or (0, 0))[1]
        if self.team is None or keep < 2:
            return None
        st = self.link.state()
        v = self.team.view(st)
        pets = [(p["x"], p["y"]) for p in self.team.pets(st) if not p["dead"]]
        if v.walk is None or not pets:
            return None
        near = min(cheb(m["pos"], p) for p in pets)
        zone, fire = self.team.charge_zone(st), self.team.fire_tiles(st)
        best = None
        for t, k in self.team.tiles_within(v, tamer.APART_STEPS).items():
            # `keep` from each pet, a pet still the nearest of us to it, into no idle one's eyes
            if any(cheb(t, p) < keep for p in pets) or cheb(t, m["pos"]) <= near or t[:2] in zone or t[:2] in fire \
                    or v.never_near(t) or v.first_on_us(t, margin=1):
                continue
            if best is None or k < best[1]:
                best = (t, k)
        if best is None or best[1] == 0:
            log(f"{label}: no tile {keep}+ from the pets within {tamer.APART_STEPS} steps for the {m['kind']}'s hit on "
                f"the one it takes")
            return None
        tile = best[0][:2]
        self.team.say("all stay")
        log(f"{label}: {keep}+ from the pets for the {m['kind']}'s hit on the one it takes: to {tile}, {best[1]} step(s)")
        try:
            self.mover.walk_to(lambda: tile, 0, f"{label}: apart from the pets", urgent=True,
                               max_moves=2 * tamer.APART_STEPS, max_route=2 * tamer.APART_STEPS, mobile_wait=0)
        except Abort as e:
            log(f"{label}: {e}")
        return {"tile": tile, "keep": keep}

    @staticmethod
    def lead_end(label, kind, st, key, dt, pet):
        """lead_pets' hold over (`st` None: it ran out): logged."""
        mob = None if st is None else st["world"]["mobiles"].get(key)
        if st is None:
            log(f"{label}: the {kind} still idle after {LEAD_HOLD_S:.0f} s; walking on")
        elif mob is None:
            log(f"{label}: the {kind} gone from view after {dt:.1f} s; walking on")
        elif (mob.get("flags") or 0) & aggro.WAR:
            log(f"{label}: the {kind} awake after {dt:.1f} s" + (f", {pet} the nearest of us to it" if pet else ""))
        else:
            log(f"{label}: attacked or hit after {dt:.1f} s holding for the {kind}")

    def wait_pets(self, label, at, required: bool = True) -> bool:
        """Up to WALK_IN_QUIET_S for every pet within FOLLOW_R of us (of the teleporter `at` when given):
        on follow they catch up by themselves (the user said 'All Follow Me' once for four teleporters);
        then 'All Follow Me' again and WALK_IN_PETS_S more, else Abort: never through a teleporter
        without them. A pet in view beyond COMMAND_R doesn't hear it: first to within COMMAND_R_GO of it (not beside a
        teleporter: `at` None; fetch_pet). `required` False (the walk out to the gate): False instead; the walk then
        calls itself off back to the pets (gather_pets' leaves) or goes on without them. True when they came. Attacked
        or hurt meanwhile: the walk's fight (walk_in_fight), then the wait from its start (_wait_together)."""
        log(f"{label}: waiting for the pets ({self.pets_lagging(self.link.state()) or 'not all beside it'})")
        self.doing("enter" if required else "leave", "Waiting for the pets to catch up")
        if self._wait_together(label, at, WALK_IN_QUIET_S, "in" if required else "out"):
            return True
        if at is None:
            self.fetch_pet(label)
        self.team.follow(wait=False)
        if not self._wait_together(label, at, WALK_IN_PETS_S, "in" if required else "out"):
            if not required:
                log(f"{label}: the pets aren't within {tamer.FOLLOW_R} tiles after {WALK_IN_PETS_S:.0f} s; going on")
                return False
            raise Abort(f"{label}: the pets aren't within {tamer.FOLLOW_R} tiles "
                        f"{'of it' if at else 'of us'} after {WALK_IN_PETS_S:.0f} s; not going on without them")
        return True

    def _wait_together(self, label, at, seconds: float, way: str) -> bool:
        """Up to `seconds` for Team.together; a hit on us or an attacker ends it for walk_in_fight (which ends on
        'All Follow Me'), then the wait starts over; still attacked after the fight (it ran out, WALK_IN_FIGHT_S): False
        now (the caller's own way on). Simulator 2026-10-26 (tidal_tomb seed 3, the leave at time up): 'waiting for
        the pets' with both 9 tiles off, an oozing noughtilus took Logan from 100 to dead in 18 s, no potion, before
        'the pets aren't within 3 tiles after 20 s; going on'.
        An awake shy monster's shot on us (Team.shot_here: a caster or shooter standing on its spot) ends it too, once a
        wait: the walk's fight then, whose care steps out of the shot (Team.cover), not a stand beside the teleporter in
        it till the first hit lands. Live 2026-12-13 20:16:58-20:17:08 (hunt-20261213-201609-79f4, Mount Petram level 1):
        "waiting for the pets (Bussin at 9)" at (5518, 2782) with four idols awake 5-11 tiles off, the first hit 2 s on,
        then 8 s in their casts and volleys, 100 -> 0 (docs/NOTES.md "Mount Petram: dead to the idols at level 1's
        strip")."""
        self.walk_hits = None
        shot_seen = False
        while True:
            st = self.link.wait(lambda s: self.team.together(s, at=at) or self.walk_hurt(s) or bool(self.attackers(s))
                                or (not shot_seen and bool(self.team.shot_here(s))), seconds)
            if st is None:
                return False
            if self.team.together(st, at=at):
                return True
            shot = None
            if not shot_seen and not self.attackers(st) and (shy := self.team.shot_here(st)):
                shot_seen = True
                shot = "the " + ", ".join(sorted({m["kind"] for m in shy}))
            self.walk_in_fight(label, way, shot=shot)
            st = self.state()
            if self.attackers(st):
                return self.team.together(st, at=at)
            self.walk_hits = None

    def fetch_pet(self, label):
        """The nearest pet in view farther than COMMAND_R: walk to within COMMAND_R_GO of it (re-aimed as it moves) so
        the next 'All Follow Me' reaches it; a walk that fails or meets an attacker on us ends it. Live 2026-10-24
        18:26:46-18:27:50 (hunt-20261024-173530-0ca1): on the walk in's first level 'All Guard Me' sent GraveRobber 17
        tiles off after a reanimator apprentice, then a corpse eater; three 'All Follow Me' from 17 tiles left him
        fighting (AlaFlambe at 6 came at once), the walk aborted and the escape home left him there."""
        st = self.link.state()
        far = [p for p in self.team.pets(st) if not p["dead"] and p["dist"] > tamer.COMMAND_R]
        if not far:
            return
        p = min(far, key=lambda p: p["dist"])
        serial, last = p["serial"], (p["x"], p["y"])

        def center():
            nonlocal last
            q = next((q for q in self.team.pets(self.link.state()) if q["serial"] == serial), None)
            if q is not None:
                last = (q["x"], q["y"])
            return last
        log(f"{label}: {p['name']} at {p['dist']}, beyond a command's reach ({tamer.COMMAND_R}); going within "
            f"{COMMAND_R_GO} of it")
        self.doing("enter", f"Going back for {p['name']}", last)
        try:
            why = self.mover.walk_to(center, COMMAND_R_GO, f"{label}: to {p['name']}", max_moves=2 * p["dist"],
                                     stop=lambda s: "under attack" if self.attackers(s) else None)
            if why:
                log(f"{label}: to {p['name']}: stopped ({why})")
        except (WalkFailed, Abort) as e:
            log(f"{label}: to {p['name']}: {e}")

    def walk_in_fight(self, label, way: str = "in", coming: str | None = None, clear=None, shot: str | None = None):
        """Attacked on the way in (or out, `way`, a planned walk to the gate): 'All Guard Me' and the fight
        tick's order until nothing attacks us and no hit came for WALK_IN_CALM_S (up to WALK_IN_FIGHT_S): out
        of an area hit, a potion below --heal-at, the team's care (vet supplies, retreat, off the tank), the
        pets at what's on us (Team.fight: bard skills, "All Kill" on one they leave alone), then our kills
        looted; then 'All Follow Me' and walk on. Live 22:33:39 the care alone left Logan standing among the
        mobs, dying (the user took over); on follow the pets would let it hit us all the way. `coming` (the walk out's
        stop, HuntLoop.coming): no attack yet, a monster in war mode coming at us; on the way out the stand goes on while
        one comes (live 2026-10-28 22:53:04-09: the walk out went 3 steps up a lowtide scavenger's way, the pets on
        follow behind Logan; dead 12.7 s later). drink_on_the_run stays out of it (walk_fighting): its vet supplies
        came before this order's retreat (live 22:53:17.6-21.1; the potion is drink_on_the_move's, on any walk, and
        holds no step). `clear` (onto: a teleporter's (x, y) whose
        step a monster on it refused): what stands on it is the target, and the fight ends once the tile is free,
        whatever else is on us (the step through it leaves them behind). `shot` (_wait_together): no attack yet, those
        awake shy monsters' shot reaching us where we wait."""
        self.walk_fighting = True
        try:
            self._walk_in_fight(label, way, coming, clear, shot)
        finally:
            self.walk_fighting = False

    def _walk_in_fight(self, label, way: str, coming: str | None, clear=None, shot: str | None = None):
        if clear is not None:
            log(f"{label}: something on the teleporter's tile {clear}; the pets guard and take it")
        elif shot is not None:
            log(f"{label}: {shot} awake and shooting at us here on the way {way}; the pets guard, out of its shot")
        else:
            log(f"{label}: {f'{coming} coming' if coming else 'attacked'} on the way {way}; the pets guard")
        self.doing("enter" if way == "in" else "leave", f"{'Something coming' if coming else 'Attacked'} on the way "
                                                        f"{way}: the pets take it")
        if LEAD_EYES:
            st = self.link.state()
            self.team.update(st)
            if self.team.landing(st, self.pos(st)):      # a hit due on our tile: off it before the command
                _ = self.team.windup_step(st) or self.team.stand_off(st)
        self.team.guard_t = -1e9
        self.team.guard()
        end = time.monotonic() + WALK_IN_FIGHT_S
        # the way out's stand ends WALK_IN_CALM_S after the last monster coming too, not the moment one stops closing in:
        # sim 2026-12-13 (test_tidal_leave_crab seed 20) a duck off a soulcatcher put a giant pincer crab 4 off one tile
        # farther, `coming` went None and the stand ended with 'All Follow Me' 0.6 s after its 'All Guard Me'; the pets
        # left the crab, which came on and pinched Logan 4 times. Until the commands were spaced (tamer.SAY_GAP_S) the
        # server's speech throttle had dropped that follow
        coming_t = time.monotonic() if coming else -1e9
        held_for = None
        while time.monotonic() < end:
            st = self.state()
            on_it = self.on_tile(st, clear) if clear is not None else None
            if clear is not None and on_it is None:
                log(f"{label}: the teleporter's tile {clear} is free")
                break
            self.walk_hurt(st)
            attackers = self.attackers(st)
            me = st["world"]["self"]
            if not self.team.potion_first(st) and (self.team.no_pet_flee(st) or self.team.stand_off(st)):
                continue
            if self.cure(st):
                continue
            if me.get("hits") is not None and self.frac(me) < self.heal_at_now() and self.heal(st):
                self.human.wait("hotkey")
                continue
            if self.team.care(st):
                continue
            target = on_it[0] if on_it is not None and self.live_target(st, on_it[0])[0] is not None \
                else self.pick_target(st, pull=False)
            if target is not None:
                self.fight(target)
                continue
            if (way == "out" or coming) and self.coming(st):
                coming_t = time.monotonic()
            if clear is None and not attackers and time.monotonic() - self.walk_hurt_t > WALK_IN_CALM_S \
                    and time.monotonic() - coming_t > WALK_IN_CALM_S:
                if WALK_ON_HOLD and (near := self.melee_beside(st)) is not None:
                    if near != held_for:
                        held_for = near
                        log(f"{label}: no walk on yet: {near}")
                    time.sleep(0.3)
                    continue
                # short of oxygen on the way out: the corpses stay (user 2026-11-10: "needs to leave")
                if not (way == "out" and self.leave_short_air) and (c := self.loot_next()) is not None:
                    self.loot(c)
                    continue
                break
            time.sleep(0.3)
        self.disengage("ended")
        self.team.follow()

    def melee_beside(self, st) -> str | None:
        """walk_in_fight's hold (WALK_ON_HOLD): the nearest awake melee monster (aggro.View: war mode, no caster or
        shooter) within its melee reach (at least 1) + WALK_ON_MARGIN of us -> "the <kind> 0x… awake N off", else None."""
        if self.team is None:
            return None
        v = self.team.view(st)
        best = None
        for m in v.mobs:
            d = cheb(m["pos"], v.pos)
            if m["war"] and not m["caster"] and not m["ranged"] \
                    and d <= max(1, aggro.melee_reach(m["kind"])) + WALK_ON_MARGIN and (best is None or d < best[0]):
                best = (d, m)
        return None if best is None else f"the {best[1]['kind']} 0x{best[1]['serial']:08X} awake {best[0]} off"

    def fought_stop(self, st) -> str | None:
        """walk_in_fought's stop: something on us or our hits falling, a monster in reach to pull (pick_target), an
        advance that would pull too much or into a shy one's sight (Team.pull_check), the pets fighting or left behind
        (patrol_hold): the crawl patrol's stops without its seek and waypoints."""
        self.scan_events(st)
        if self.walk_hurt(st) or self.attackers(st):
            return "under attack"
        if self.pick_target(st) is not None:
            return "a target in reach"
        if self.team is None:
            return None
        return self.team.pull_check(st) or self.patrol_hold(st) or self.loot_back_due(st)

    def walk_in_fought(self, label, near, kind: str | None = None, bail=None, follow_wait=None, walk_stop=None,
                       shut_out: bool = False, goal=None) -> bool:
        """--fight-via: the leg to this teleporter fought through as on the hunt level, not walked (user 2026-10-26:
        "in TT we'll always have to fight in 2 in order to get to 3"; simulator 2026-10-26: all 8 level 3 runs died on
        the walk across level 2, at its arrival among the drowned mariners and soulcatchers). The pets on 'All Guard
        Me'; each round the tick's fighting (combat_step: what's in reach pulled and killed, the back-off from a shy
        one's first sight, 'All Patrol' at one, the hold for what sees us), the pets healed and with us, then on toward
        `near` (the tile before the teleporter, before the leave gate on a planned leave: leave_fought; a refill:
        oxygen_leg) until fought_stop (or `walk_stop(st)` first, on every step). Abort when not there after WALK_FOUGHT_S
        (the run's overall timeout guard doesn't count a fought leg's time: fought_end, fought_s). `kind`: the viz
        intent's (else "enter" or "leave" by the label); `bail(st)`: a reason to stop short (False back), checked each
        round. True when there. A shy monster backed off from tamer.BACK_OFF_REPEAT times in the leg with no kill between
        gets the pass by it (Team.pass_by), else is gone on past, the pets on guard (Team.back_off: the leg must arrive);
        an awake one covered from tamer.COVER_LEG_REPEAT times is gone on past the same way (Team.cover_leg_over).
        At the end 'All Follow Me', waiting for the pets when `follow_wait(st)` (default: no leave rule fires).
        A way ground items shut (WalkShut): shut_wait between the rounds (`shut_out`: the walk in's leave by the gold
        moongate once it stays shut). `goal()`: the tile to go to now instead of `near` (leave_fought's turn to another
        gate)."""
        goal = goal or (lambda: near)
        log(f"{label}: fought through")
        if self.team is not None:
            self.team.leg, self.team.backed, self.team.faced, self.team.passing = label, {}, {}, None
            self.team.covered = {}
            self.team.guard_t = -1e9
            self.team.guard()
        end = self.fought_end = time.monotonic() + WALK_FOUGHT_S
        held = None                                    # the tile the last walk stopped on, out of a shot (Team.shot_ahead)
        try:
            while True:
                if time.monotonic() > end:
                    raise Abort(f"{label}: not there after {WALK_FOUGHT_S:.0f} s of fighting")
                st = self.state()
                if bail is not None and (why := bail(st)):
                    log(f"{label}: {why}; stopping short")
                    return False
                if kind == "leave":
                    self.walk_rush = self.leave_rush(st, goal())
                self.walk_hurt(st)
                if self.combat_step(st, self.attackers(st), False):
                    continue
                if self.team is not None and self.team.busy_healing(st):
                    self.doing("vet", "Healing up before moving on")
                    time.sleep(POLL_S)
                    continue
                if self.team is not None and (why := self.patrol_hold(st)):
                    # as the crawl patrol (Crawl.idle): fighting, wait; left behind, back to them (Team.rejoin). Not
                    # wait_pets: its 'All Follow Me' pulls them off what they fight and aborts when they don't come
                    # (simulator 2026-10-26: 3 of 16 fought legs ended "pets not all within reach")
                    if self.pets_busy(st) is None and self.team.rejoin(st):
                        continue
                    self.doing("hold", f"Waiting for the pets ({why})")
                    time.sleep(POLL_S)
                    continue
                if cheb(self.pos(st), goal()) == 0:
                    self.shut_open(label)
                    return True
                self.doing(kind or ("enter" if label.startswith("to the teleporter") else "leave"),
                           f"Fighting through, {label}", goal())
                stop = lambda s: (walk_stop is not None and walk_stop(s)) or self.fought_stop(s)  # noqa: E731
                if self.team is not None:
                    if why := self.team.shot_hold_on(st, held):
                        self.doing("hold", f"Holding: {why}", tuple(self.pos(st)[:2]))
                        time.sleep(POLL_S)
                        continue
                    held = self.team.shot_held = None
                    self.team.leg_round(st)            # the routes round the shy ones backed off from
                try:
                    self.mover.walk_to(goal, 0, label, stop=stop)
                    held = self.team.shot_held if self.team is not None else None
                except WalkShut as e:
                    self.shut_wait(label, e, shut_out, stop)       # the round's fighting again on its stop
                    continue
        finally:
            self.fought_s += time.monotonic() - (end - WALK_FOUGHT_S)
            self.fought_end = None
            self.walk_rush, self.walk_way, self.walk_past = False, None, set()
            self.disengage("ended")
            if self.team is not None:
                self.team.leg, self.team.backed, self.team.faced, self.team.passing = None, {}, {}, None
                self.team.covered = {}
                self.mover.avoid.pop("leg_kept", None)
                # no wait for the pets when a leave rule fires (a bail for it: its own 'All Follow Me' and pace)
                st = self.link.state()
                self.team.follow(wait=follow_wait(st) if follow_wait is not None else self.leave_reason(st) is None)

    # ------------------------------------------------------------ oxygen (Tidal Tomb's levels 2+)
    def oxygen_floor(self) -> float | None:
        """The deprivation's floor share (0.66) while we are deprived under water, else None (oxygen.Clock)."""
        return self.oxy.floor if self.oxy is not None and self.oxy.deprived(time.monotonic()) else None

    def heal_at_now(self) -> float:
        """--heal-at, but deprived of oxygen never above the deprivation's floor: its drain takes back every hit healed
        above it, 5 every 6 s (a potion's 25-45 gone in 30-50 s)."""
        floor = self.oxygen_floor()
        return self.args.heal_at if floor is None else min(self.args.heal_at, floor)

    def oxygen_site(self, st) -> dict | None:
        """The easiest refill in our underwater box (oxygen.sites): a hop's teleporter up (the route onto it, `near` the
        tile its step goes from) or a dolphin (the route to within oxygen.DOLPHIN_STAND_R of it), by route steps plus
        OXY_MOB_STEPS for each attackable monster in view within OXY_MOB_R of a route tile: the ground to fight across,
        not the distance (user 2026-10-28). None when no refill there has a route. One farther than a leg can walk
        before the deprivation counts too (its leg is due from OXY_MIN_S): until 2026-11-12 it was out of reach, and
        the crawl on Tidal Tomb's level 2 hunted ~170 steps from the arrival stairs with no leg at all (live
        hunt-20261112-102724-f592 visits 2 and 3, deprived; user: "Logan is oxygen deprived")."""
        pos = tuple(self.pos(st)[:2])
        box = oxygen.box_of(self.oxy.ox, pos, st["world"]["self"].get("map") or 0)
        if box is None:
            return None
        world = st["world"]
        mobs = [(m["x"], m["y"]) for k, m in world["mobiles"].items()
                if m.get("x") is not None and combat.attackable(world, k)[0]]
        best = None
        for s in oxygen.sites(self.oxy.ox):
            if s["box"] != box:
                continue
            r = 0 if s["kind"] == "hop" else oxygen.DOLPHIN_STAND_R
            if s["kind"] == "dolphin" and cheb(pos, s["tile"]) <= r:
                path = [pos]
            else:
                path, _ = self.mover.plan(st, nav.within(s["tile"], r), mobiles=False)
                if not path or (s["kind"] == "hop" and len(path) < 2):
                    continue
            n = sum(1 for m in mobs if any(cheb(m, p) <= OXY_MOB_R for p in path))
            site = {**s, "near": tuple(path[-2] if s["kind"] == "hop" else path[-1]), "steps": len(path) - 1,
                    "mobs": n, "cost": len(path) - 1 + OXY_MOB_STEPS * n}
            if best is None or site["cost"] < best["cost"]:
                best = site
        return best

    def oxygen_due(self, st) -> dict | None:
        """The refill to go to now (oxygen_site), else None: under water OXY_MIN_S or longer and past the deprivation
        less OXY_MARGIN_S and the leg's estimate (its route steps x OXY_STEP_S); no leg before oxy_retry_t."""
        if self.oxy is None:
            return None
        now = time.monotonic()
        el = self.oxy.elapsed(now)
        if el is None or el < OXY_MIN_S or now < self.oxy_retry_t:
            return None
        if now - self.oxy_plan_t >= OXY_PLAN_S:
            self.oxy_site, self.oxy_plan_t = self.oxygen_site(st), now
        s = self.oxy_site
        if s is None or el < self.oxy.limit_s - OXY_MARGIN_S - s["steps"] * OXY_STEP_S:
            return None
        return s

    def oxygen_return(self, st):
        """(why, "return") instead of the oxygen leg due now (oxygen_due) when the visit's own leave is near: the trip
        home refills the air too (user 2026-12-08: "should have been taking the moongate home due to having so much
        gold and loot, but instead has been fighting its way back to the stairs"; live hunt-20261208-222850-7335 fought
        127 s to the stairs at 31.6k gold and left on a full pack 32 s after the refill). The visit's leave is
        `left` minutes off: the pack full at the visit's own rate in stones a minute (wmax - LOOT_WEIGHT_MARGIN), or V*
        at r gold a minute, the sooner. The leave goes only when that comes before the leg of L minutes would end (its
        route steps at the store's pace of refilled legs, a prior of OXY_LEG_STEP_S: oxy_leg_pace): the leg would be
        walked for nothing. User 2026-12-12: "There's no reason to go all the way home for air in Tidal Tomb"; until then
        the rule left when left < L x added / (r x T), per minute banked, a near tie that took 18 leaves in four runs at
        255-421 stones, 0.7-8.9 min before the pack was full (docs/NOTES.md "Tidal Tomb level 2: home for air with half a
        pack"). Between fights only (the
        tick's return_reason place), and only when the easiest gate's route (pick_gate) at a fought leg's pace, OXY_STEP_S
        a step, ends LEAVE_OXY_MARGIN_S before the deprivation as leave_air asks (simulator without pack weight 2026-12-08:
        a leave from 538 s under water 88 steps off was deprived on the way); else the leg. None without --leave-recall,
        the return rule, or a carried value."""
        if self.args.leave_recall is None or self.args.return_at == "off" or self.visit_t0 is None \
                or self.args.xp_farm:
            return None           # XP farming: the leg (the gate home for air instead lost XP: docs/SIM.md "XP farming")
        site = self.oxygen_due(st)
        m = self.return_model or {}
        r = m.get("r")
        if site is None or not r:
            return None
        added = hunt_return.carried(st, self.prices, self.loot_bags(st))["total"] - self.return_floor
        if added <= 0:
            return None
        me = st["world"]["self"]
        wmax, w = weight_max(me), me.get("weight") or 0
        mins = (time.monotonic() - self.visit_t0) / 60.0
        target = m.get("v_star") if self.args.return_at == "auto" else int(self.args.return_at)
        lefts = []
        if target:
            lefts.append((max(0.0, target - added) / r, f"V* {target}" if self.args.return_at == "auto"
                          else f"--return-at {target}"))
        if self.weight_due:          # the tick's return_reason just now: the pack's weight leave is due
            lefts.append((0.0, f"the pack full for gold: {w}/{wmax} stones"))
        elif wmax and mins >= 1.0 and w > self.visit_w0:
            room = max(0, wmax - LOOT_WEIGHT_MARGIN - self.gold_room - w)
            lefts.append((room / ((w - self.visit_w0) / mins), f"the pack full: {w}/{wmax} stones"))
        if not lefts:
            return None
        left, what = min(lefts)
        leg = site["steps"] * self.oxy_leg_pace / 60.0
        if left >= leg:
            return None      # the leg ends before the visit's own leave: the leg
        el = self.oxy.elapsed(time.monotonic()) or 0.0
        if (gsteps := self.gate_in_air(st)) is None:
            return None      # the gate farther than the air lasts at a fought pace (leave_air's margin): the leg
        return (f"taking the loot home for air: {el:.0f} s under water, the refill {site['steps']} steps off (~{leg:.1f} "
                f"min), the gate {gsteps}; the visit's leave ~{left:.1f} min off ({what}), before the leg would end; "
                f"{added} gp carried", "return")

    def gate_in_air(self, st) -> int | None:
        """The easiest gate's route steps (pick_gate, planned again after OXY_PLAN_S) when a fought walk there, OXY_STEP_S
        a step, ends LEAVE_OXY_MARGIN_S before the deprivation as leave_air asks; else None."""
        now = time.monotonic()
        if now - self.oxy_gate_plan[0] >= OXY_PLAN_S:
            way, _ = self.pick_gate(st)
            self.oxy_gate_plan = (now, len(way["path"]) - 1 if way else None)
        gsteps = self.oxy_gate_plan[1]
        el = self.oxy.elapsed(now) or 0.0
        if gsteps is None or el + gsteps * OXY_STEP_S > self.oxy.limit_s - LEAVE_OXY_MARGIN_S:
            return None
        return gsteps

    def oxygen_bail(self, st) -> str | None:
        """oxygen_leg's reason to stop short (kept in oxy_why): a leave rule, the hunt's failed walks, the run's end (the
        tick takes it); with OXY_WEIGHT_BAIL, the pack's weight leave due (return_reason's weight_due) and the gate within
        the air (gate_in_air: the tick's oxygen_return then leaves for air). The weight leave coming due on the leg is
        logged once a leg either way (live hunt-20261219-144506-d5fc 15:10:53: 420/450 on the leg, the leave only at the
        refill 2.5 min later)."""
        why = None
        if (reason := self.leave_reason(st)) is not None:
            why = f"a leave ({reason[0]})"
        elif self.walk_trouble is not None:
            why = self.walk_trouble
        elif self.finished() or self.timed_out():
            why = "the run's time is up"
        elif not self.attackers(st) and (rr := self.return_reason(st)) is not None and self.weight_due:
            gsteps = self.gate_in_air(st) if OXY_WEIGHT_BAIL else None
            if not self.oxy_weight_said:
                self.oxy_weight_said = True
                log(f"oxygen: {rr[0]}; " + (f"the gate {gsteps} steps off within the air: leaving the leg for it"
                                            if gsteps is not None else "the refill first, the leave after it"))
            if gsteps is not None:
                why = f"the pack's weight leave, the gate {gsteps} steps off within the air"
        self.oxy_why = why
        return why

    def oxygen_leg(self, st, site):
        """Fight our way to the easiest refill and take it (user 2026-10-28: "I would prefer it just fight normally to
        the easiest oxygen refill to get to"): walk_in_fought to it (the pets on guard, what's in reach fought, the
        leave rules on: oxygen_bail), then up the hop and back down (oxygen_hop) or the dolphin's refill
        (oxygen_dolphin). A failed leg (Abort) hunts on and tries again after OXY_RETRY_S. An `oxygen` job event."""
        t0 = time.monotonic()
        site = self.oxygen_site(st) or site
        el = self.oxy.elapsed(t0) or 0.0
        refills = self.oxy.refills
        what = ("the teleporter down to the dolphin" if site.get("dolphin") else "the teleporter up") \
            if site["kind"] == "hop" else "the dolphin"
        label = f"oxygen: to {what} at {site['tile'][0]},{site['tile'][1]}"
        log(f"{label}: {el:.0f} s under water; {site['steps']} route steps, {site['mobs']} monsters in view near it")
        self.oxy_weight_said = False
        self.count("oxygen_legs")
        outcome = "stopped"
        self.walk_hits, self.walk_hurt_t = None, -1e9    # walk_hurt's baseline (set by walk_in_legs on the way in)
        try:
            if not self.walk_in_fought(label, site["near"], kind="oxygen", bail=self.oxygen_bail):
                outcome = f"stopped short: {self.oxy_why}"
            else:
                (self.oxygen_hop if site["kind"] == "hop" else self.oxygen_dolphin)(label, site)
                outcome = "refilled" if self.oxy.refills > refills else "not refilled"
        except Abort as e:
            outcome = f"failed: {e}"
            log(f"{label}: {e}; hunting on from here")
        finally:
            if outcome != "refilled" and not (self.oxy_why or "").startswith("the pack's weight leave"):
                self.oxy_retry_t = time.monotonic() + OXY_RETRY_S    # the weight bail: the tick leaves for air at once
            self.oxy_plan_t = -1e9
            if self.team is not None:
                self.team.guard_needed = True
            if self.crawl is not None:
                self.crawl.wp, self.crawl.arrived_t = None, None
            st2 = self.link.state()
            self.memory.job_event("hunt", "oxygen", {
                "refill": site["kind"], "tile": list(site["tile"]), "under_s": round(el, 1), "steps": site["steps"],
                "mobs": site["mobs"], "s": round(time.monotonic() - t0, 1), "outcome": outcome, "visit": self.visit_n,
                "hits": [st2["world"]["self"].get("hits"), st2["world"]["self"].get("hits_max")]}, **self._where(st2))
            log(f"{label}: {outcome} after {time.monotonic() - t0:.0f} s")

    def oxygen_hop(self, label, site):
        """Up the hop's teleporter to dry ground with the pets, OXY_DRY_S there, back down by its `back` teleporter
        (live 2026-10-24 11:13:31-39: up from level 2's west strip, down again 8 s later, the gump full). A hop with a
        `dolphin` (level 2's north strip down to level 3's arrival; user 2026-11-12) waits there for that dolphin's
        refill (oxygen_dolphin) instead, and takes the way back whatever came of it: the hunt's floor and its leave
        gates are this side."""
        self.onto_teleporter(label, site["tile"])
        st = self.state()                                # the clock sees where we landed (dry ground: a refill)
        if self.team is not None:
            self.team.landed(st, "oxygen over")
        try:
            if site.get("dolphin"):
                self.oxygen_dolphin(label, {**site, "tile": site["dolphin"]})
            else:
                self.doing("oxygen", "A breath on dry ground", site["back"])
                time.sleep(OXY_DRY_S)
        finally:
            self.onto_teleporter(f"{label}: back", site["back"])
            st = self.state()
            if self.team is not None:
                self.team.landed(st, "oxygen back")

    def onto_teleporter(self, label, tile):
        """From near it onto the teleporter `tile` with the pets beside it (walk_in_legs' last steps). Standing on it
        (a hop lands on its way back): a step off to a free tile first."""
        st = self.link.state()
        here = tuple(self.pos(st)[:2])
        if here == tuple(tile):
            tps = self.mover.teleporter_tiles(st["world"]["self"].get("map") or 0)
            for dx, dy in ((0, -1), (0, 1), (-1, 0), (1, 0), (-1, -1), (1, -1), (-1, 1), (1, 1)):
                off = (here[0] + dx, here[1] + dy)
                path, _ = self.mover.plan(st, nav.within(off, 0), mobiles=False)
                if off not in tps and path and len(path) == 2:
                    self.mover.walk_to(lambda: off, 0, f"{label}: off the teleporter")
                    break
            else:
                raise Abort(f"{label}: no free tile beside the teleporter at {tile}")
        path, _ = self.mover.plan(self.link.state(), nav.within(tile, 0), mobiles=False)
        if not path or len(path) < 2:
            raise Abort(f"{label}: no route onto the teleporter at {tile}")
        near = tuple(path[-2])
        self.mover.walk_to(lambda: near, 0, label)
        if self.team is not None and not self.team.together(self.link.state(), at=tile[:2]):
            self.wait_pets(label, tile[:2])
        self.onto(tile, label)

    def oxygen_dolphin(self, label, site):
        """Within oxygen.DOLPHIN_STAND_R of the dolphin: fight what comes until its refill line (every ~5.25 s); none in
        OXY_DOLPHIN_WAIT_S, within 4 of it and the same wait again, then Abort."""
        refills = self.oxy.refills
        for closer in (False, True):
            if closer:
                path, _ = self.mover.plan(self.link.state(), nav.within(site["tile"], 4), mobiles=False)
                if not path:
                    break
                if not self.walk_in_fought(f"{label} (closer)", tuple(path[-1]), kind="oxygen", bail=self.oxygen_bail):
                    return
            end = time.monotonic() + OXY_DOLPHIN_WAIT_S
            while time.monotonic() < end:
                st = self.state()
                if self.oxy.refills > refills or self.oxygen_bail(st):
                    return
                if self.combat_step(st, self.attackers(st), False):
                    continue
                self.doing("oxygen", "Waiting for the dolphin's refill", site["tile"])
                time.sleep(POLL_S)
        raise Abort(f"{label}: no refill from the dolphin in {2 * OXY_DOLPHIN_WAIT_S:.0f} s")

    def wait_pk(self):
        """After leaving from a hostile player: stay home until --pk-wait has passed, or a `ctl stop --after-trip`
        (finished) ends the run here (live 2026-11-01 hunt-20261101-103630-fadc sat out all 596 s of it)."""
        if self.pk_left_t is None:
            return
        end = self.pk_left_t + self.args.pk_wait
        if self.args.timeout > 0:
            end = min(end, self.t0 + self.args.timeout)               # never past --timeout
        if time.monotonic() < end:
            log(f"a hostile player at the hunt: waiting {end - time.monotonic():.0f} s more before going back")
        while time.monotonic() < end and not self.finished():
            self.ally_spin(self.state())
            self.doing("wait", f"Waiting before going back ({end - time.monotonic():.0f} s; a hostile player "
                               f"was at the hunt)")
            time.sleep(min(2.0, max(0.0, end - time.monotonic())))
        self.pk_left_t = None

    # ------------------------------------------------------------ the bank
    def bank(self):
        """At home after a recall: when the pack holds --bank-gold gold or more, find a
        banker (a known "the banker" label, else click the human NPCs near us, like
        errand_bank), walk within BANK_RANGE, say "bank" and drag every gold pile from the
        pack into the bank box right after it opened (no step between: moving closes it in
        RunUO). A `bank` job event with the amount and the gold coins the box holds after."""
        st = self.state()
        gold = sum(it.get("amount") or 1 for _, it in self.pack_items(st, combat.GOLD_GRAPHIC))
        if gold < self.args.bank_gold:
            log(f"{gold} gold in the pack, below --bank-gold {self.args.bank_gold}: not banking")
            return
        self.doing("find_banker", "Looking for a banker")
        serial, label, bpos = find_banker(self.link, self.human, BANKER_SEARCH, BANKER_CLICKS, log)

        def where():
            m = self.link.state()["world"]["mobiles"].get(key_of(serial)) or {}
            return (m["x"], m["y"]) if m.get("x") is not None else tuple(bpos)
        z = (self.link.state()["world"]["mobiles"].get(key_of(serial)) or {}).get("z")
        self.doing("to_bank", f"Going to {label}", where())
        self.mover.walk_to(where, BANK_RANGE, "to the banker", z_ok=same_floor(z) if z is not None else None)
        self.doing("open_bank", "Opening the bank box", where())
        self.human.wait("speak")
        mark = len(self.link.events)
        self.link.act(actions.say_unicode("bank"))
        st = self.link.wait(lambda s: bank_opened(s["world"], self.me(s), self.link.events[mark:]) is not None, 5.0)
        if st is None:
            raise Abort(f"the bank box did not open ({label} at {where()})")
        box = bank_opened(st["world"], self.me(st), self.link.events[mark:])
        stored, piles = 0, self.pack_items(st, combat.GOLD_GRAPHIC)
        if piles:   # the bank gump is open from the speech; the pack and bags may still need opening
            self.open_for(*[(s, False) for s, _ in piles])
        for s, it in piles:
            amount = it.get("amount") or 1
            self.doing("store", f"Banking {amount} gold", where())
            self.human.wait("use")
            self.link.act(actions.lift(s, amount))
            self.human.wait("drag")
            self.link.act(actions.drop(s, combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, box))
            if self.link.wait(lambda s2: s not in {x for x, _ in self.pack_items(s2, combat.GOLD_GRAPHIC)},
                              4.0) is None:
                raise Abort(f"gold pile 0x{s:08X} did not leave the backpack")
            stored += amount
        st = self.state()
        box_gold = sum(it.get("amount") or 1 for it in st["world"]["items"].values()
                       if it.get("graphic") == combat.GOLD_GRAPHIC and it.get("container") is not None
                       and serial_of(it["container"]) == box)
        self.totals["banked"] += stored
        log(f"banked {stored} gold ({self.totals['banked']} this run); the bank box holds {box_gold} gold coins")
        self.memory.job_event("hunt", "bank", {"amount": stored, "piles": len(piles), "box_gold": box_gold,
                                               "banked_run": self.totals["banked"], "visit": self.visit_n},
                              **self._where(st))

    def enter(self):
        ex, ey, ez = self.args.entry
        if self.team is not None:
            self.team.follow()
        self.doing("enter", f"Going to the entrance at {ex},{ey}", (ex, ey))
        self.mover.walk_to(lambda: (ex, ey), 0, "to the entrance", z_ok=lambda z: abs(z - ez) <= GOTO_Z_TOL)
        self.teleport(self.args.entry_dir, "the entrance")
        st = self.state()
        if self.team is not None:
            self.team.landed(st, "in")
        if not self.at_hunt(st):
            raise Abort(f"the entrance put us at {self.pos(st)[:2]}, not near the spot {self.spot}")

    def rest(self) -> bool:
        """Outside: heal with Heal / Greater Heal when one can be cast (healing.choose
        without potions: out of the fight regenerating mana is free, potions cost gold),
        else wait for natural regeneration, to --rest-to hits and --mana-reserve mana.
        --pets: the pets too, to --pet-heal-at with the vet supplies (no heal spell without
        Magery). False when that takes longer than --rest-timeout. True at once in recall mode when the run is over
        (`ctl stop --after-trip`, --kills): it ends at home, so nothing to rest for."""
        end = time.monotonic() + self.args.rest_timeout
        while True:
            st = self.state()
            me = st["world"]["self"]
            need_mana = min(self.args.mana_reserve, me.get("mana_max") or 0)
            pets_ok = self.team is None or self.team.rested(st)
            if self.frac(me) >= self.args.rest_to and (me.get("mana") or 0) >= need_mana and pets_ok:
                log(f"rested: hits {me.get('hits')}/{me.get('hits_max')}, mana {me.get('mana')}")
                return True
            if self.args.leave_recall is not None and self.finished():
                log("the run is over: not resting")
                return True
            if time.monotonic() > end:
                log(f"rest: still {me.get('hits')}/{me.get('hits_max')} hits, mana {me.get('mana')}"
                    + ("" if pets_ok else ", pets hurt") + f" after {self.args.rest_timeout:.0f} s")
                return False
            if self.team is not None and self.team.vet(st):
                continue
            if self.ally_spin(st):
                continue
            if self.frac(me) < self.args.rest_to and not (self.team is not None and healing.magery(me) <= 0) \
                    and healing.choose(st["world"], self.me(st), False, self.args.gheal_min_missing,
                                       self.no_reagents).kind == "spell":
                self.heal(st, potions=False)
                self.human.wait("read")
                continue
            self.doing("rest", f"Resting ({me.get('hits')}/{me.get('hits_max')} hits, mana {me.get('mana')})")
            time.sleep(2.0)

    # ------------------------------------------------------------ visits
    def start_visit(self, st):
        self.visit_n += 1
        self.count("visits")
        self.low_posted = False
        self.essence_posted = False
        self.vet_posted = False
        self.potion_posted = False
        self.gather = None
        self.no_reagents.clear()
        self.attack_scan = len(self.link.events)     # "... is attacking you!" from before this visit is old news
        self.rift_scan, self.rift = len(self.link.events), None     # a rift of the visit before is behind us
        if self.args.leave_recall is None:
            # the step from the spot in --exit-dir is the exit teleporter: never route over it
            self.mover.teleporter_tiles(st["world"]["self"].get("map")).add(nav.step(self.spot, self.args.exit_dir))
        if self.team is None and (lack := combat.missing_reagents(st["world"], self.me(st), self.spell)):
            log(f"{combat.MAGERY_SPELLS[self.spell - 1]}: no {', '.join(lack)} and no spellstone: melee only")
        self.home_since, self.home_steps, self.home_over = None, None, False
        self.weight_due, self.home_reason, self.home_turned = None, None, False
        self.visit = {"loop": "hunt", "visit": self.visit_n, "t_start": round(time.time(), 1),
                      "spot": list(self.spot), "fight_spot": list(self.fight_spot),
                      **({"style": "pets"} if self.team is not None else
                         {"spell": combat.MAGERY_SPELLS[self.spell - 1]}),
                      "hits_start": st["world"]["self"].get("hits"), "kills": 0, "lost_kills": 0, "gold": 0, "xp": 0,
                      "hits_lost": 0, "casts": 0, "heals": 0, "stationary_clears": 0, "repositions": 0}
        if self.in_t is not None:
            self.visit["in_s"] = round(time.monotonic() - self.in_t, 1)
            self.in_t = None
        if self.args.leave_recall is not None and self.args.return_at != "off":
            self.visit_t0, self.visit_w0 = time.monotonic(), st["world"]["self"].get("weight") or 0
            self.return_floor = hunt_return.carried(st, self.prices, self.loot_bags(st))["total"]
            self.gold_cut = None
            if self.store_t0 is None:           # a visit begun without run() (the simulator's fight scripts)
                self.read_store(st)
            # the store's rows from before the run (read_store) and the run's own since: never the whole store here
            evs = self.store_events + self.memory.job_events("hunt", self.store_t0, char_serial=self.me(st),
                                                             kinds=RETURN_KINDS)
            self.return_model = m = hunt_return.model(
                self.store_visits + self.memory.episodes("hunt", since=self.store_t0), evs, self.spot,
                st["world"]["self"].get("map"), prices=self.prices)
            # room kept for one kill's gold (return_reason): none when no gold is looted (--xp-farm) or the gold stops
            # short of the pack for items (--gold-reserve: its own leave, gold_cut)
            self.gold_room = 0 if self.args.xp_farm or self.args.gold_reserve \
                else math.ceil(m["gold_pile"] * combat.GOLD_WEIGHT_PER)
            wmax = weight_max(st["world"]["self"])
            pack = None
            if self.gold_room and wmax and self.args.return_at == "auto":
                # V* capped at what the pack holds: its gold to the gold-room leave, and the items in the model's share
                # of the value (live 13:05:41 V* 102,780 gp where ~38k gold filled the pack)
                gold = max(0, wmax - LOOT_WEIGHT_MARGIN - self.gold_room - self.visit_w0) / combat.GOLD_WEIGHT_PER
                total = m["r"] * m["minutes"]
                cap = int(gold * total / (total - m["items"]) if m["minutes"] >= 5 and total > m["items"] else gold)
                if cap < m["v_star"]:
                    pack = f"; V* capped at {cap} from {m['v_star']}: the pack holds ~{gold:.0f} gold more"
                    m["v_star"] = cap
            if self.oxy is not None:
                # live hunt-20261208-235747-b362 00:06:35: at the simulator's 2.2 s a step a 102-step leg was "~3.7 min"
                # and the visit left at 16k gold; the store's 233 live legs went at 1.3
                legs = [e["data"] for e in evs if e["kind"] == "oxygen" and e["data"].get("outcome") == "refilled"
                        and e["data"].get("steps")]
                self.oxy_leg_pace = (sum(d["s"] for d in legs) + OXY_LEG_STEP_S * OXY_LEG_PRIOR_STEPS) \
                    / (sum(d["steps"] for d in legs) + OXY_LEG_PRIOR_STEPS)
            log(f"return threshold: home once this visit adds {m['v_star']} gp (V* = r sqrt(2T/h): {m['r']:.0f} gp/min, "
                f"{m['items']} of {m['r'] * m['minutes']:.0f} in items; "
                f"a death every {1 / m['h']:.0f} min here: {m['encounters']} player encounter(s), {m['pk_deaths']} fatal, "
                f"{m['deaths'] - m['pk_deaths']} monster death(s) in {m['minutes']:.0f} min; trip {m['trip_min']:.1f} min: "
                f"out {m['trip']['out']:.1f}, drop-off {m['trip']['dropoff']:.1f}, in {m['trip']['in']:.1f})"
                if self.args.return_at == "auto" and not self.args.xp_farm else
                "XP farming: no gold looted; home for a full pack, low supplies or a leave rule"
                if self.args.xp_farm else f"return threshold: home once this visit adds {self.args.return_at} gp")
            if self.gold_room and wmax:
                log(f"return threshold: home too once the pack has room for less than one kill's gold here, at "
                    f"{wmax - LOOT_WEIGHT_MARGIN - self.gold_room + 1}/{wmax} stones ({hunt_return.GOLD_PILE_Q:.0%} of "
                    f"{m['gold_piles']} kills here brought {m['gold_pile']} gold or less: {self.gold_room} stones)"
                    f"{pack or ''}")

    def read_store(self, st):
        """The store's reads of the visits' start, made once at the run's start, before the recall in (docs/HUNT_LOOP.md
        "The visit's start"; live 2026-12-16 the first visit's start read the store for 13-27 s while Logan and the pets
        stood on the teleporter's landing, unguarded): the return threshold's visit rows and events since
        hunt_return.LIVE_SINCE (start_visit adds the run's own), the crawl's fights (new_crawl) and, when we know where
        the last --enter-via teleporter lands us, the floor from there (Crawl.setup)."""
        self.store_t0, t0 = time.time(), time.monotonic()
        took = []                                    # "what s": the log line's phases

        def phase(what, since):
            took.append(f"{what} {time.monotonic() - since:.1f}")
            return time.monotonic()
        t1 = t0
        if self.args.leave_recall is not None and self.args.return_at != "off":
            since = hunt_return.LIVE_SINCE
            self.store_visits = self.memory.episodes("hunt", since=since, until=self.store_t0)
            self.store_events = self.memory.job_events("hunt", since, self.store_t0, char_serial=self.me(st),
                                                       kinds=RETURN_KINDS)
            t1 = phase("visits", t1)
        if (self.args.crawl or self.args.crawl_loop) and self.crawl is None:
            self.prior_fights = crawl.prior_fights(self.memory.con)
            t1 = phase("fights", t1)
            via = self.args.enter_via
            landing = self.mover.landings(st["world"]["self"].get("map")).get(tuple(via[-1][:2])) if via else None
            if landing is not None and not self.at_hunt(st):
                self.floor_ahead = crawl.floor_ahead(self.mover, landing, self.spot or tuple(landing[1:3]))
                phase("floor", t1)
        log(f"the store, read before the way in: {len(self.store_visits)} visit(s) and {len(self.store_events)} event(s) "
            f"for the return threshold" + (f", {len(self.prior_fights)} fight(s) for the crawl" if self.prior_fights
                                           is not None else "")
            + (f", the floor from {self.floor_ahead['start']}" if self.floor_ahead is not None else "")
            + f" ({time.monotonic() - t0:.1f} s" + (f": {', '.join(took)}" if took else "") + ")")

    def new_crawl(self) -> crawl.Crawl:
        """The crawl from the spot: its model from the store (crawl.load_prior), the fights read at the run's start."""
        return crawl.Crawl(self, crawl.load_prior(self.memory.con, self.spot, self.prior_fights))

    def end_visit(self, why):
        if self.visit is None:
            return
        row = {**self.visit, "t_end": round(time.time(), 1), "ended": why,
               "human_session": dict(self.human.stats)}
        if self.crawl is not None and self.crawl.floor is not None:
            row["crawl"] = self.crawl.summary()
        if self.team is not None:
            row["pets"] = self.team.summary()["pets"]
        self.memory.episode("hunt", row)
        log(f"visit {self.visit_n} done: {row}")
        self.visit = None
        self.wl_on, self.wl_over = False, None

    def finished(self) -> bool:
        """--kills reached, or `ctl stop --after-trip` (task_wrap.finish_requested for our UO_TASK_ID, read every
        FINISH_CHECK_S; user 2026-10-17, loot piling up: "didn't know there wasn't a way to finish gracefully"):
        the run then winds down as at time up (the fights on us, our kills looted, the way out with the pets, no
        going back in) and exits 0 at home."""
        if self.args.kills and self.totals["kills"] >= self.args.kills:
            return True
        if self.args.until_amulet and self.amulet is not None:
            return True
        if self.args.winterlands and self.args.tickets and self.wl_played >= self.args.tickets:
            return True
        if self.finish_requested:
            return True
        task_id = os.environ.get("UO_TASK_ID")
        if task_id and time.monotonic() - self._finish_checked >= FINISH_CHECK_S:
            self._finish_checked = time.monotonic()
            if task_wrap.finish_requested(self.memory, task_id):
                self.finish_requested = True
                log("stop requested: winding down, out with the pets, home, then done")
        return self.finish_requested

    def songs_at_home(self) -> None:
        """Before a visit with no walk in to sing on (tamer.SONGS_ON_WALK; the Winterlands), at home: every barding song
        with under tamer.SONG_VISIT_RENEW_S left sung again (Team.song; SONG_ORDER, the provocation song first), within
        SONG_HOME_WAIT_S: the visit starts with them up (user 2026-12-20: "song of provocation ... should be effectively
        mandatory for hunt runs")."""
        if self.team is None or not getattr(self.args, "songs", False) or not SONGS_AT_HOME \
                or (tamer.SONGS_ON_WALK and self.args.enter_via):
            return
        t0, tried = time.monotonic(), {}
        while time.monotonic() - t0 < tamer.SONG_HOME_WAIT_S:
            st = self.state()
            now = time.monotonic()
            due = [s for s in tamer.SONG_ORDER if tried.get(s, 0) < 2
                   and self.team.song_left(st, s, now) < tamer.SONG_VISIT_RENEW_S]
            if not due or self.team.no_instrument:
                return
            wait = max(self.team.song_ready, self.team.skill_ready) - now
            if wait > 0:
                time.sleep(min(wait, 1.0))
                continue
            tried[due[0]] = tried.get(due[0], 0) + 1   # twice each at most ("no target cursor", the gap's "wait" once)
            self.team.song(st, only=(due[0],), renew_s=tamer.SONG_VISIT_RENEW_S)

    def budget_left(self, st) -> float | None:
        """Seconds of the agent gate's daily budget left (its daily_remaining_s), None when the state has no gate. The
        budget reopens at local midnight (agent_gate) and active time runs no faster than the clock: with more left than
        the time to midnight it can't close today, so what's left is the time to midnight plus the new day's cap (live
        2026-12-21 23:17: 49 min left, midnight 43 min off; the 25 min rule would have ended the Winterlands tickets
        at 23:41 for nothing)."""
        gate = st.get("gate") or {}
        left = gate.get("daily_remaining_s")
        if left is None:
            return None
        to_midnight = to_local_midnight()
        if left > to_midnight and gate.get("daily_cap_s"):
            return to_midnight + float(gate["daily_cap_s"])
        return float(left)

    def budget_watch(self, st) -> bool:
        """Under BUDGET_LEAVE_S of the daily budget left: True, logged once; the visit winds down to end at home."""
        left = self.budget_left(st)
        if left is None or left >= BUDGET_LEAVE_S:
            return False
        if not self.budget_low:
            self.budget_low = True
            log(f"the agent's daily budget has {left / 60:.0f} min left: winding down, out with the pets, home before "
                f"it is spent")
        return True

    def vanish_wait(self, st) -> bool:
        """A target that left the client's world alive (lost_alive) and isn't back may still come back at us or the pets: for
        tamer.FIGHT_LINGER_S when its kind does (aggro.comes_back) or the pets fight on, else for LOST_HOLD_S."""
        now, world = time.monotonic(), st["world"]["mobiles"]
        gone = [(now - t, mob) for s, (mob, t) in self.lost_alive.items()
                if now - t < tamer.FIGHT_LINGER_S and key_of(s) not in world]
        return any(age < LOST_HOLD_S or aggro.comes_back(aggro.type_key(mob.get("name"))) for age, mob in gone) \
            or bool(gone) and self.pets_busy(st) is not None

    def patrol_due(self, st) -> str | None:
        """PATROL_DUE: what the tick would take up with nothing in view (the run winding down, the pets on 'All Follow Me'
        or off guard, the loot due home, the air running out), for Crawl.chain: a patrol runs on from waypoint to waypoint
        inside one tick."""
        if not PATROL_DUE:
            return None
        if not (self.args.winterlands and self.visit is not None):     # its session ends itself (tick)
            if self.timed_out():
                return "the run's time is up"
            if self.home_since is not None:
                return None                      # hunting home for one of the rest: patrol_stop has its end
            if self.finished() or self.break_watch(st) or self.budget_watch(st):
                return "the run winds down"
        if self.team is not None and (self.team.guard_needed or self.team.follow_called):
            return "the pets are due 'All Guard Me'"
        if self.return_reason(st) is not None:
            return "the loot is due home"
        return "the air is due" if self.oxygen_due(st) is not None else None

    def break_watch(self, st) -> bool:
        """The agent gate's break is due (its break_due_at, BREAK_GRACE_S before it starts by itself): True, logged once;
        the visit winds down to take it at home (BREAK_SOON_S' rule)."""
        gate = st.get("gate") or {}
        if gate.get("break_due_at") is not None and not self.break_due:
            self.break_due = True
            left = gate.get("break_starts_in_s")
            log("break due" + (f" (it starts by itself in {left:.0f} s)" if left is not None else "")
                + ": winding down, out with the pets, the break at home, then back in")
        return self.break_due

    def break_at_home(self, st) -> bool:
        """At home before a visit: the gate's break when it is due (break_watch) or due within BREAK_SOON_S, started
        now (the gate's "break" action) and waited out; True when one was taken."""
        gate = st.get("gate") or {}
        soon = gate.get("next_break_in_s")
        if not (self.break_due or gate.get("break_due_at") is not None
                or (soon is not None and soon <= BREAK_SOON_S)):
            return False
        why = "break due" if self.break_due or gate.get("break_due_at") is not None \
            else f"break due in {soon / 60:.0f} min of agent time"
        g = self.link.gate("break")
        until = g.get("break_until")
        log(f"{why}: taking it here at home" + (f", {until - time.time():.0f} s" if until else ""))
        self.memory.job_event("hunt", "break", {"why": why, "until": until}, **self._where(st))
        while True:
            self.doing("break", "On the agent gate's break at home")
            g = self.link.gate()
            if not g.get("break_until") or g.get("state") not in ("break",):
                break
            time.sleep(BREAK_POLL_S)
        self.break_due = False
        log("break over: going on")
        return True

    def finish_why(self) -> str:
        """The leave's reason when finished(): "done", or why it is (the amulet)."""
        return "done: a winter amulet dropped" if self.args.until_amulet and self.amulet is not None else "done"

    def timed_out(self, extra: float = 0.0) -> bool:
        """Past --timeout (the whole run's, from its start, every visit together); never without one."""
        return self.args.timeout > 0 and time.monotonic() - self.t0 > self.args.timeout + extra

    def walks_out(self) -> bool:
        """A planned leave walks to a way out on the floor: a --leave-gate moongate, or without --leave-recall the exit
        teleporter. A recall from where we stand doesn't."""
        return bool(self.leave_gates) or self.args.leave_recall is None

    def hunt_home(self, st, why: str) -> bool:
        """A planned end is due (`why`: --kills, the amulet or a stop request; the loot to take home; the Arcane Essence,
        the vet supplies or the heal potions running low). Crawling toward a
        way out we walk to (walks_out), more than crawl.HOME_R route steps from it: True, and the hunt goes on toward
        it (out_bound: the patrol only to waypoints nearer it than we have stood), every rule of the hunt in force,
        where the leave's fought leg would walk the rest unfought after GATE_FOUGHT_S. False when the leave starts
        now: inside HOME_R, after HOME_MAX_S, with nothing nearer the way out to patrol to for HOME_STALL_S, or once
        this visit has hunted home already."""
        c = self.crawl
        if c is None or c.floor is None or self.home_over or not self.walks_out():
            return False
        steps = c.route_steps(self.pos(st))
        if steps is None or (self.home_since is None and steps <= crawl.HOME_R):
            return False
        now = time.monotonic()
        if self.home_since is None:
            self.home_since, self.home_steps = now, steps
            self.count("hunts_home")
            log(f"hunting home: {why}; {steps} route steps from the way out: the hunt goes on toward it, the leave "
                f"from within {crawl.HOME_R}")
            return True
        over = (f"{steps} route steps from the way out" if steps <= crawl.HOME_R else
                f"{HOME_MAX_S:.0f} s of it, still {steps} steps off" if now - self.home_since > HOME_MAX_S else
                f"nothing nearer it to patrol to, {steps} steps off"
                if c.nothing_t is not None and now - c.nothing_t > HOME_STALL_S else None)
        if over is None:
            return True
        log(f"hunting home: {over} after {now - self.home_since:.0f} s; leaving now")
        self.home_since, self.home_over = None, True
        return False

    def loot_home(self, st):
        """The tick's leave for the loot, between fights: return_reason's, or None while hunting home for it (hunt_home:
        the loot goes home from nearer the way out). A hunt home for the loot goes on to its end (inside HOME_R, its
        time, nothing to patrol to) though its reason lapses: the gold-room leave's kills kept for the way home shrink
        as it nears (home_kills). Until 2026-12-19 hunt_home wasn't asked again then, and the simulator stood near the
        way out for 40+ min (GOLD_ROOM_HOME_KILLS 0.02, three of 64 runs to --timeout)."""
        reason = self.return_reason(st)
        lapsed = reason is None and self.home_since is not None
        if lapsed:
            reason = self.home_reason
        if reason is not None and self.hunt_home(st, reason[0]):
            self.home_reason = reason
            return None
        if lapsed and HOME_AGAIN_KILLS and self.home_again(st):
            return None
        return reason

    def home_again(self, st) -> bool:
        """HOME_AGAIN_KILLS: the hunt home over, its reason lapsed on an emptied way, room in the pack for more than that
        many kills' gold: the hunt goes on, once a visit (the next hunt home ends in the leave)."""
        me = st["world"]["self"]
        wmax, w = weight_max(me), me.get("weight") or 0
        if not (wmax and self.gold_room) or self.home_turned \
                or wmax - LOOT_WEIGHT_MARGIN - w <= HOME_AGAIN_KILLS * self.gold_room:
            return False
        self.home_turned, self.home_over, self.home_reason = True, False, None
        self.count("home_again")
        log(f"hunting on: the way home was empty, {w}/{wmax} stones, room for more than {HOME_AGAIN_KILLS} kills' gold")
        return True

    def home_rush(self, st) -> bool:
        """HOME_WEIGHT_RUSH: hunting home (hunt_home) with the pack's weight the reason (weight_due) -> True: the crawl
        neither seeks nor waits at its waypoints (Crawl.rush) and no 'All Patrol' pull goes (combat_step): what is on
        us, on the pets or in reach is fought, nothing else taken on, its gold no longer fitting (P0, P18). Logged once
        it starts."""
        rush = bool(HOME_WEIGHT_RUSH and self.home_since is not None and self.weight_due == "full")
        if rush and not self.crawl.rush:
            w = st["world"]["self"].get("weight")
            log(f"hunting home with the pack full for gold ({w}/{weight_max(st['world']['self'])} stones): no seeking, "
                f"no waiting at the waypoints, no pull; fighting only what is on us, the pets or in reach")
            self.count("home_rush")
        return rush

    def gold_full(self, st) -> bool:
        """No room in the pack for one kill's gold here (return_reason's weight_due "full", read on its own): within
        LOOT_WEIGHT_MARGIN of full, a gold pile left for no room since we were last lighter (gold_no_room), or the room
        left under gold_room; with no gold_room from the store (a place with no loot events yet: live Aegis 3
        2026-12-19), this visit's gold a kill once it has LEAVE_RUSH_KILLS kills. Never with no gold looted (--xp-farm)
        or the gold stopped short of the pack (--gold-reserve)."""
        me = st["world"]["self"]
        wmax, w = weight_max(me), me.get("weight") or 0
        if not wmax:
            return False
        if w >= wmax - LOOT_WEIGHT_MARGIN or (self.gold_no_room is not None and w >= self.gold_no_room):
            return True
        pile = self.gold_room
        if not pile and not (self.args.xp_farm or self.args.gold_reserve) and self.visit is not None \
                and self.visit.get("kills", 0) >= LEAVE_RUSH_KILLS:
            pile = math.ceil(self.visit.get("gold", 0) / self.visit["kills"] * combat.GOLD_WEIGHT_PER)
        return bool(pile) and w + pile > wmax - LOOT_WEIGHT_MARGIN

    def leave_rush(self, st, goal) -> bool:
        """HOME_WEIGHT_RUSH on the leave walk (LEAVE_WEIGHT_RUSH; walk_in_fought's leave legs, whatever the leave's
        reason): the pack without room for one kill's gold (gold_full) -> True: no 'All Patrol' pull (combat_step) and
        the pull takes only an idle monster in the way to `goal` (pick_target, in_way: the route planned here, kept in
        walk_way while we stay on it); what is on us or the pets is fought as ever (P0, P18). Logged once a walk."""
        if not (HOME_WEIGHT_RUSH and LEAVE_WEIGHT_RUSH and self.gold_full(st)):
            return False
        here = tuple(self.pos(st)[:2])
        if not self.walk_way or min(cheb(t, here) for t in self.walk_way) > LEAVE_RUSH_R:
            path = self.mover.plan(st, nav.within(goal, 0), mobiles=False)[0]
            self.walk_way = [tuple(t[:2]) for t in path] if path else None
        if not self.walk_rush:
            me = st["world"]["self"]
            log(f"leaving with the pack full for gold ({me.get('weight')}/{weight_max(me)} stones): no pull; fighting "
                f"only what is on us, the pets or in the way to the gate")
            self.count("leave_rush")
        return True

    def home_kills(self, st) -> tuple[float, int | None]:
        """(the kills expected on the way home, our route steps to the way out): GOLD_ROOM_HOME_KILLS a step beyond
        crawl.HOME_R, where the hunt home ends (hunt_home); (0, None) when off, not crawling or the leave doesn't walk."""
        c = self.crawl
        if not GOLD_ROOM_HOME_KILLS or c is None or c.floor is None or not self.walks_out():
            return 0.0, None
        steps = c.route_steps(self.pos(st))
        if steps is None:
            return 0.0, None
        return GOLD_ROOM_HOME_KILLS * max(0, steps - crawl.HOME_R), steps

    def out_bound(self, st) -> int | None:
        """Crawl.bound for now: the most route steps from the way out a waypoint may be for the patrol to go there,
        None for any (always, when the leave doesn't walk: walks_out). A run with --timeout: what the time left covers
        at crawl.HOME_S_PER_STEP a step, never under crawl.HOME_R, so its last minutes are hunted by the way out.
        Hunting home (hunt_home): under the fewest steps from it we have stood at since."""
        if not self.walks_out():
            return None
        b = None
        if self.args.timeout > 0:
            b = max(crawl.HOME_R, int((self.t0 + self.args.timeout - time.monotonic()) / crawl.HOME_S_PER_STEP))
        if self.home_since is not None:
            steps = self.crawl.route_steps(self.pos(st))
            if steps is not None:
                self.home_steps = min(self.home_steps, steps)
            b = self.home_steps - 1 if b is None else min(b, self.home_steps - 1)
        return b

    def fight(self, serial):
        """One round against `serial`: attack it (once, and once more when it first
        comes adjacent), then the attack spell while it can be cast with the mana
        reserve kept, else melee. A target pinned beyond reach (neither adjacent nor
        hurt for PIN_S) is dropped and skipped for SKIP_S."""
        if self.team is not None:
            self.team.fight(serial)
            return
        st = self.state()
        mob, why = self.live_target(st, serial)
        if mob is None:
            return
        dist = cheb(self.pos(st), (mob["x"], mob["y"]))
        if self.engaged != serial:
            self.resent_adjacent = dist <= 1
            if not self.attack(serial):
                time.sleep(POLL_S)
            return
        self.engaged_mob = mob
        now = time.monotonic()
        self.progress_t = max(self.progress_t, self.hurt_t.get(serial, 0.0), now if dist <= 1 else 0.0)
        if now - self.progress_t > PIN_S:
            log(f"dropping {mob.get('name') or key_of(serial)} 0x{serial:08X}: {dist} tiles away and not hurt "
                f"for {PIN_S:.0f} s; skipping it for {SKIP_S:.0f} s")
            self.skip[serial] = now + SKIP_S
            self.disengage("dropped")
            return
        if not self.resent_adjacent and dist <= 1:
            self.resent_adjacent = True
            self.human.wait("hotkey")
            self.attack(serial)
            return
        if stationary.steps_left(st["world"]):
            return                        # the penalty is on: unstick walks it off before any attack
        if dist <= SPELL_RANGE and self.spell_block.get(serial, 0) < now and not self.casting_disarms(st) \
                and self.spell_ok(st, self.spell, reserve=self.args.mana_reserve):
            done = self.cast_at(serial)
            if done:
                self.human.wait("hotkey")
            if done or done is None:
                return
        time.sleep(POLL_S)

    def go_back(self, reason) -> bool:
        """After leaving: rest and go back in, or stop (ready_to_go_back). Recall mode: recall back in
        (--enter-recall); False when the time is up meanwhile (the run ends at home)."""
        why, severity = reason
        if not self.ready_to_go_back(why, severity):
            return False
        if self.args.leave_recall is None:
            self.rearm(self.state())
            self.enter()
        elif not self.enter_by_recall():
            return False
        self.start_visit(self.state())
        self.to_spot()
        return True

    def ready_to_go_back(self, why, severity) -> bool:
        """After leaving (or a walk in a hostile player cut short, WalkInFled): rest, and in recall mode wait out
        --pk-wait after a hostile player. Abort when we may not go back (a pet down, a hostile player without
        --leave-recall, --rest-to 0, the rest takes too long, no --enter-recall); False when the time is up
        meanwhile (the run ends at home)."""
        if self.walk_in_shut >= WALK_IN_SHUT_MAX:
            raise Abort(f"left the walk in ({why}); not going back in: the way in was shut {self.walk_in_shut} visits "
                        f"in a row")
        recall = self.args.leave_recall is not None
        if self.team is not None and (down := self.team.down(self.state())):
            self.memory.juncture("hunt", "pet_down", f"Not going back in: {down}", "attention",
                                 {"why": down, "left": why, "pets": self.team.summary()["pets"]})
            raise Abort(f"left the hunt ({why}); not going back in: {down}")
        if recall and (self.finished() or self.timed_out()):
            log("the run is over (--kills / --timeout): not resting or going back in")
            return False
        if recall and (left := self.budget_left(self.state())) is not None and left < BUDGET_SOON_S:
            log(f"the agent's daily budget has {left / 60:.0f} min left: the run ends here at home")
            return False
        if recall:
            self.break_at_home(self.state())
            self.songs_at_home()
        if (severity == "urgent" and not recall) or self.args.rest_to <= 0 or not self.rest():
            raise Abort(f"left the hunt ({why}); not going back in")
        if self.wait_lag() and (self.finished() or self.timed_out()):
            log("the run is over (--kills / --timeout) while the lag lasted: not going back in")
            return False
        if recall:
            if self.args.enter_recall is None:
                raise Abort(f"left the hunt ({why}); no --enter-recall to go back in")
            if not (self.finished() or self.timed_out()):
                self.wait_pk()
            if self.finished() or self.timed_out():
                log("the run is over (--kills / --timeout): not going back in")
                return False
        return True

    def wait_lag(self) -> bool:
        """Out of the dungeon: while lagged (lag_watch), wait for the lag to clear before going back in; the run's end
        (--kills, --timeout) ends the wait. True when it waited."""
        if not self.lag_watch(self.state()):
            return False
        log(f"lag: waiting here for it to clear before going back in ({self.lag.describe()})")
        while self.lag_watch(self.state()) and not (self.finished() or self.timed_out()):
            self.doing("wait", f"Waiting for the lag to clear: {self.lag.describe()}")
            time.sleep(lag_mod.WAIT_POLL_S)
        return True

    def to_spot(self):
        """Walk to the fight spot (the Mover avoids known teleporter tiles), then set
        this visit's leave margin. Crawling: build the floor once (crawl.Crawl.setup);
        the patrol starts from where we stand. A hostile player on the walk in that sent us on through the
        teleporters (walk_in_rush): PlayerThreat here, so the visit's first act is the leave by the gate (hunt)."""
        if self.crawl is not None:
            try:
                self.crawl.setup(self.state())
            except ValueError as e:
                raise Abort(f"crawl: {e}")
            self.leave_margin(self.state())
        if (why := self.walk_in_red) is not None:
            self.walk_in_red = None
            raise PlayerThreat(why)
        if self.crawl is not None:
            return
        self.doing("to_spot", f"Heading to the hunting spot {self.fight_spot[0]},{self.fight_spot[1]}", self.fight_spot)
        self.mover.walk_to(lambda: self.fight_spot, 0, "to the spot")
        self.leave_margin(self.state())

    def leave_margin(self, st):
        """--leave-at raised by --leave-per-step per step of the planned route from the
        fight spot back to --spot (recall mode: to --recall-spot, where a refused recall
        walks; --leave-gate: to that moongate, the nearest by route of several; Chebyshev distance when no route is
        planned), at most to --heal-at - LEAVE_HEAL_GAP and never below --leave-at. 0 steps when the
        fight spot is that tile. Crawling: the floor's route steps from where we stand, every tick."""
        steps = 0
        outs = self.leave_gates or [self.recall_spot if self.args.leave_recall is not None else self.spot]
        out = outs[0]
        if self.crawl is not None:
            steps = self.crawl.route_steps(self.pos(st)) or 0
        elif self.fight_spot not in outs:
            ways = []
            for o in outs:
                path, _ = self.mover.plan(st, nav.within(o, 0), mobiles=False)
                ways.append((len(path) - 1 if path else cheb(self.pos(st), o), o))
            steps, out = min(ways)
        a = self.args
        raw = a.leave_at + (0.0 if a.heal_in_place else a.leave_per_step) * steps
        cap = max(a.leave_at, a.heal_at - LEAVE_HEAL_GAP)
        self.out_steps, self.leave_at = steps, min(raw, cap)
        if steps and self.crawl is None:
            log(f"fight spot {self.fight_spot}: {steps} steps back to {out}; leaving below "
                f"{self.leave_at:.0%} (--leave-at {a.leave_at:.0%} + {a.leave_per_step:g} x {steps}"
                + (f", capped at --heal-at - {LEAVE_HEAL_GAP:g})" if raw > cap else ")"))
        if self.visit is not None:
            self.visit.update(route_steps=steps, leave_at=round(self.leave_at, 3))

    def unstick(self, st, attackers) -> bool:
        """Outlands' Stationary Penalty (stationary.py; "All damage is reduced to 1"):
        when it is on, walk it off at once, mid-fight too (the steps it asks for + 1,
        out and back to the fight spot); before it comes (301-315 s without a step,
        measured), reposition: 2-4 steps out and back once nothing is on us after a
        draw in [0.8, 1] x --reposition-s, or regardless at --reposition-s. True when
        it walked. Leaving to survive comes before this (hunt order)."""
        kind = self.still.handle(st, self.anchor(st), not attackers and self.engaged is None, self.doing)
        if kind is None:
            return False
        self.count("stationary_clears" if kind == "penalty" else "repositions")
        return True

    def hunt(self):
        """Fight at the fight spot (crawling: patrol the floor) until --kills or --timeout
        (then finish the fights on us, loot and leave), a death or a stop. Recall mode: a
        hostile player seen during any wait or walk (PlayerThreat) leaves at once."""
        self.start_visit(self.state())
        try:
            self.to_spot()
        except PlayerThreat as e:
            self.leave(self.link.last or self.link.state(), e.why, "urgent")
        while True:
            try:
                if self.tick():
                    return
            except PlayerThreat as e:
                self.leave(self.link.last or self.link.state(), e.why, "urgent")
            except WalkFailed as e:
                self.walk_failed(e)
            except WinterlandsDeath as e:
                self.winterlands_ghost(str(e))

    def walk_failed(self, e: WalkFailed) -> None:
        """A walk inside the hunt failed (Mover: no route, blocked, boxed in, ...): Logan stands where he was, so the
        ticks go on from there (fight, heal, vet) rather than ending the run in the dungeon. Live 2026-10-20 19:23:30 a
        retreat's "too many blocked moves" ended the run on Maus 3 and Logan and both pets died standing by 19:30.
        More than WALK_FAIL_MAX within WALK_FAIL_WINDOW_S: something keeps him from moving here; the planned leave
        home (`walk_trouble`, an info leave: the run ends at home)."""
        if self.visit is None:
            raise e
        now = time.monotonic()
        self.walk_fails = [t for t in self.walk_fails if now - t < WALK_FAIL_WINDOW_S] + [now]
        log(f"a walk failed: {e}; carrying on from here ({len(self.walk_fails)} in {WALK_FAIL_WINDOW_S:.0f} s)")
        if len(self.walk_fails) > WALK_FAIL_MAX and self.walk_trouble is None:
            self.walk_trouble = f"{len(self.walk_fails)} failed walks in {WALK_FAIL_WINDOW_S:.0f} s (last: {e})"

    def tick(self) -> bool:
        """One decision (docs/HUNT_LOOP.md "What it does"); True when the run is over."""
        st = self.state()
        if self.visit is None:                      # left to survive (recall mode)
            return not self.go_back(self.left_why)
        if self.crawl is not None:
            self.leave_margin(st)
            if not self.corpse_checked:
                self.corpse_start(st)                   # the first tick inside: a death record to go back to
            elif self.corpse_run is not None and self.corpse_age() >= CORPSE_RUN_S:
                self.corpse_clear(f"given up: {self.corpse_age() / 60:.0f} min since the death", "expired", st)
        attackers = self.attackers(st)
        winding = self.finished() or self.timed_out() or self.break_watch(st) or self.budget_watch(st)
        if winding and self.args.winterlands and self.visit is not None:
            # --winterlands: no way out but the session's end (no recall inside, no gate: winterlands_over), so a stop
            # request, --kills or --timeout plays the session on to its ejection and the run ends at home after it
            # (ready_to_go_back). Live 2026-12-20 00:05:41 (hunt-20261219-235642-dccf): `ctl stop --after-trip`
            # mid-session, "LEAVING by recall: done", the recall refused inside, the escape found no way out, ABORTED
            # with Logan left standing in the session (user: "the runner tried to recall home out of Winterlands")
            winding = False
        if self.home_since is not None and self.timed_out():
            self.home_since, self.home_over = None, True    # --timeout is up meanwhile: its leave, from here
        if winding and not self.timed_out() and self.hunt_home(st, self.finish_why()):
            winding = False                                 # done, but far from the way out: the hunt goes on toward it
        reason = self.survival_reason(st)
        if self.team is not None and tamer.WIPE_FALLBACK:
            # pets wiped twice at a group still awake: a fall back to safer ground and a regroup there, the fight
            # without a pull meanwhile (the vet supplies raise and heal the pets), then the hunt goes on with the pets on
            # guard; the group after us falls back again, the leave only past tamer.WIPE_FALLBACK_LEGS of those
            # (Team.wipe_fallback_due, regroup_over, leave_reason; user 2026-12-23). Another survival reason (a hostile
            # player, our hits) goes first.
            wr = self.wipe_regroup
            if wr is not None and (wr["visit"] != self.visit_n or wr["nd"] is not self.team.no_dip):
                wr = self.wipe_regroup = None           # a new visit, or the no dip over (the pets healed, 45 s up)
            if reason is None and self.team.wipe_fallback_due(st):
                self.team.wipe_fallback(st)
                self.wipe_regroup = {"visit": self.visit_n, "nd": self.team.no_dip, "over": None}
                return False
            if wr is not None and reason is None and wr["over"] is None:
                wr["over"] = self.team.regroup_over(st, wr["nd"])
                if wr["over"] is None:
                    if not self.combat_step(st, attackers, True):
                        self.doing("vet", "Regrouping: raising and healing the pets")
                        time.sleep(POLL_S)
                    return False
        if reason is None and (low := self.supplies_leave(st)) is not None \
                and (self.timed_out() or not self.hunt_home(st, low[0])):
            reason = low                                    # low supplies: home now, unless far from the way out
        if reason is None and self.walk_trouble is not None:
            reason = (self.walk_trouble, "info")
        if reason is None and self.stranded is not None:
            reason = (self.stranded, "info")
        if reason is None and winding and ((not attackers and not self.corpses) or self.timed_out(60.0)):
            reason = (self.finish_why() if self.finished() else "time is up" if self.timed_out()
                      else "the daily budget nearly spent" if self.budget_low else "break due", "info")
        if reason is None and not winding and not attackers and self.engaged is None and not self.corpses:
            reason = self.loot_home(st) or self.oxygen_return(st)
        if self.crawl is not None:
            self.crawl.bound = self.out_bound(st)
            self.crawl.rush = self.home_rush(st)
        if reason is None and self.gather is not None and not self.pets_apart(st) and not self.pets_busy(st):
            self.gather = None                  # together again with no leave due: a later leave starts its own
        if reason is None:
            self.leave_held = None
        elif self.leave_hold(st, reason):
            if not self.combat_step(st, attackers, True):
                time.sleep(POLL_S)
            return False
        if reason is not None and (how := self.gather_pets(st, reason)) is not None:
            if how == "held":                   # the walk back stopped for a monster on us or our hits: those first
                if not self.combat_step(st, attackers, True):
                    time.sleep(POLL_S)
            elif how == "fight" and not self.care_step(st):
                self.doing("hold", "Waiting for the pets' fight to end before leaving")
                time.sleep(POLL_S)
            return False
        if reason is not None:
            self.leave_held = None
            if self.leave(st, *reason) == "called off":
                return False
            self.gather = self.wipe_regroup = None
            if reason[1] == "info":
                return True
            return not self.go_back(reason)
        if self.ally_spin(st):
            return False
        if self.combat_step(st, attackers, winding):
            return False
        if self.team is not None and self.crawl is not None and self.team.busy_healing(st):
            self.doing("vet", "Healing up before moving on")
            time.sleep(POLL_S)
            return False
        if self.team is not None and self.crawl is not None and self.vanish_wait(st):
            # live 20261015_115604 12:08:53: the patrol walked on toward the gravebug the moment an apparition
            # blinked out; it came back on the gravebug's tile 0.6 s later and hit Logan. Once it is back in view the
            # fight takes it up (pick_target) and there's nothing left to wait for (simulator 2026-10-24: the full
            # FIGHT_LINGER_S after every blink, 2.3 % of the game time once the step off the tank no longer filled it)
            self.doing("hold", "Waiting for a monster that blinked out to come back")
            time.sleep(POLL_S)
            return False
        if (site := self.oxygen_due(st)) is not None:
            self.oxygen_leg(st, site)
            return False
        if self.lag_hold(st):
            return False
        if self.corpse_run is not None and self.crawl is not None and self.corpse_step(st):
            return False
        if self.pen_step(st):
            return False
        if self.crawl is not None:
            self.crawl.idle(st)
            return False
        if cheb(self.pos(st), self.fight_spot) > 0:
            if self.team is not None and (why := self.team.spray_wait(st)):
                self.doing("hold", why)               # the walk back would go into its reach (Team.spray_wait)
                time.sleep(POLL_S)
                return False
            if self.team is not None and any(cheb(self.fight_spot, t) < r for t, r in self.team.area_zone(st).items()):
                # the spot lies in an area hit's reach (Team.area_zone: the stand-off took us out of it): not back in.
                # Simulator, test_sim test_cavernam_shards_keep: stand-off, back to the spot 1 off the pets, stand-off,
                # every 2 s, and the silicite's shards landed on a return
                self.doing("hold", "The spot lies in an area hit's reach: holding out of it")
                time.sleep(POLL_S)
                return False
            self.mover.walk_to(lambda: self.fight_spot, 0, "back to the spot")
        what = self.args.target_name.strip() or "monsters"
        self.doing("wait", f"Hunting for {what} at {self.fight_spot[0]},{self.fight_spot[1]} "
                           f"({self.totals['kills']} killed)", self.fight_spot)
        time.sleep(POLL_S)
        return False

    def care_step(self, st) -> bool:
        """combat_step's care part only, for a leave held while the pets fight (gather_pets "fight"): out of a wound-up
        execution's reach (Team.windup_step), out of an area hit,
        a cure, a heal, the pets' care (vet supplies, spacing); no target taken up. Simulator 2026-10-31 (Mausoleum, 0.2
        min, test_sim `test_armor`'s run): with the whole combat_step a held time-up leave took up the apparition the
        crawl had passed over, and Logan died in 6 s; the leave as before walked out alive."""
        me = st["world"]["self"]
        if self.team.windup_step(st):
            return True
        if self.team.guard_raised(st):
            return True
        if not self.team.potion_first(st) and (self.team.no_pet_flee(st) or self.team.stand_off(st)):
            return True
        if self.cure(st):
            return True
        if me.get("hits") is not None and self.frac(me) < self.heal_at_now() and self.heal(st):
            self.human.wait("hotkey")
            return True
        return self.team.care(st)

    def combat_step(self, st, attackers, winding: bool) -> bool:
        """The tick's fighting, in its order: out of a wound-up execution's reach (Team.windup_step), the weapon back in
        hand, 'All Guard Me' for a pet just raised (Team.guard_raised),
        out of an area hit, a cure, a heal, the pets' care,
        unstuck, an eerie corpse, the loot, the pets on 'All Patrol', the step-in's hold, a target and its fight, then
        (nothing to fight) the step-in or back-off from a shy monster's first sight, 'All Patrol' at one, the hold for one
        that sees us. True when it did something (one decision). Shared by the tick and a fought leg of the walk in
        (walk_in_fought)."""
        me = st["world"]["self"]
        if self.team is not None and self.team.windup_step(st):
            return True                   # out of a wound-up execution's reach before anything else: ~2 s to its hit
        if self.rearm(st):
            return True
        if self.team is not None and self.team.guard_raised(st):
            return True                   # before any step: on follow the pets come into the area hits with us
        if self.team is not None and not self.team.potion_first(st) \
                and (self.team.no_pet_flee(st) or self.team.stand_off(st)):
            return True                   # out of an area hit first (no live pet: out of a melee monster's reach first,
            #                               Team.no_pet_flee), unless a potion is ready: it goes at once
        if self.cure(st):
            return True
        if me.get("hits") is not None and self.frac(me) < self.heal_at_now() and self.heal(st):
            self.human.wait("hotkey")
            return True
        if self.team is not None and self.team.care(st):
            return True
        if self.unstick(st, attackers):
            return True
        if not attackers and (eerie := self.soul_corpse(st, walk=self.engaged is None)) is not None:
            self.fill_soul_jar(*eerie)     # before looting: other players race us to an eerie corpse
            return True
        if (deer := self.reindeer_near(st)) is not None:
            self.ride_reindeer(*deer)      # mid-fight too: it stands 2-5 s
            return True
        if (gift := self.gift_near(st)) is not None:
            self.open_gift(*gift)          # mid-fight too: other players take a gift left 3 s
            return True
        c, channel_c = self.loot_channel(st) if not attackers else (None, None)
        if c is not None and not self.chase_hold(st) and not (self.lag.on and (c["x"] is None or cheb(
                    self.pos(st), (c["x"], c["y"])) > combat.LOOT_RANGE)):
            self.loot(c)                  # lagged: only a corpse in reach, no walk to one (lag_watch)
            return True
        if channel_c is not None and self.team.vet_calm(st) and self.pick_target(st, pull=False) is None:
            return self.stay_by(channel_c)    # its pets on their way to us, nothing about: no 'All Patrol' meanwhile
        if self.team is not None and self.team.patrol_watch(st):
            return True                   # the pets on "All Patrol" at a purger: we stand, then 'All Guard Me'
        if self.team is not None and self.team.step_in_watch(st):
            return True                   # stepped back from an idle shy monster: we hold till its first act lands
        if self.call_off(st):
            return True                   # the pets were on an ally's or a hands-off player's monster
        target = self.pick_target(st, pull=not winding and not self.lag.on)
        if target is not None:
            if target != self.engaged and self.engaged is not None:
                log(f"switching target to 0x{target:08X}")
                self.disengage("switched")
            self.fight(target)
            return True
        if self.engaged is not None:
            self.disengage()
        if self.war_mode(st, False):
            log("nothing near: war mode off")
            self.human.wait("hotkey")
        if self.team is not None and self.team.back_off(st):
            return True                   # a corpse purger would see us before the pets: back behind them
        if self.lag.on:
            return False                  # lagged: no step in, no pull (lag_watch); the tick holds (lag_hold)
        if self.team is not None and self.team.front(st):
            return True                   # one that comes on would take us first: in and back behind the pets
        if self.team is not None and not winding and not (self.crawl is not None and self.crawl.rush) \
                and not self.walk_rush and self.team.patrol_pull(st):
            return True                   # an idle purger in reach: the pets sent to wake it ("All Patrol")
        if self.team is not None and (why := self.team.hold_reason(st)):
            if self.team.pull_spot(st):
                return True
            self.doing("hold", f"Holding: {why}")
            time.sleep(POLL_S)
            return True
        return channel_c is not None and self.stay_by(channel_c)

    def setup(self, pets_required: bool = True):
        """The run's start: our position and serial from the proxy, the weapon kept in hand, the pet roster (--pets;
        without `pets_required`, --go-home, no pet in view goes on without the team). -> the state."""
        st = self.link.wait(lambda s: s["movement"]["pos"] is not None
                            and s["movement"]["self_serial"] is not None, 5.0)
        if st is None:
            raise Abort("proxy has no player position yet (log in first)")
        self.memory.char_serial = int(st["movement"]["self_serial"])   # tags our rows; scopes our reads
        self.loot_bag_want, self.loot_bag_why = self.loot_bag_setting()    # auto: the character is known now
        self.loot_bags_noted = pouch.noted_loot_bags(self.memory, self.memory.char_serial)
        self.loot_bag_cur = self.loot_bags_noted[-1] if self.loot_bags_noted else None
        self.loot_items = {serial_of(i["serial"]) for e in self.memory.job_events(
            "hunt", time.time() - LOOT_ITEMS_S, char_serial=self.memory.char_serial, kinds=("loot",))
            for i in (e.get("data") or {}).get("items") or [] if i.get("serial")}
        pack, into = combat.backpack(st["world"]["items"], self.me(st)), None
        if pack is not None:
            into = self.loot_bag_said = pouch.loot_into(st["world"], pack, self.loot_bag_want, self.loot_bag_cur)
            if into != pack:
                self.loot_bag_cur = into
        if self.loot_bag_want == pouch.AUTO:
            log("loot bag: any live trapped pouch, now "
                + (f"0x{into:08X}" if into not in (None, pack) else "none known (the backpack)"))
        else:
            log("loot bag: " + (self.loot_bag_why if pack is None
                                else pouch.describe(self.loot_bag_want, into, pack, self.loot_bag_why)))
        # a run started as a ghost (the go-home run after a death) dies at the first guarded read (check_guards: died,
        # then on_error's ghost run), and the ghost run's pet resurrection needs the roster: unguarded until it is in
        # (live 2026-12-13 02:21:22 "ghost: no dead pet with us" with both pets dead beside him)
        ghost_start = self.is_dead(st)
        if not ghost_start:
            st = self.state()
        self.weapon = self.worn_weapon(st)
        if self.weapon is not None:
            w = st["world"]["items"].get(key_of(self.weapon)) or {}
            d = self.casting_disarms(st)
            log(f"weapon: {w.get('name') or 'graphic ' + str(w.get('graphic'))} 0x{self.weapon:08X}"
                + (f"; {d}: no attack spell, potions before heal spells inside" if d else ""))
        if self.team is not None:
            if pets_required and self.stable_first(st):
                st = self.state()
            try:
                self.team.setup(st)
            except Abort as e:
                if pets_required:
                    raise
                log(f"{e}; going on without the pets")
                self.team = None
        if self.team is not None and self.args.avoid_backlash \
                and tamer.casters_only(st["world"]["self"].get("name"), self.team.roster):
            never = tuple(self.args.never_aggro or aggro.NEVER_AGGRO)
            self.args.never_aggro = never + tuple(k for k in aggro.BACKLASH_TYPES if k not in never)
            log(f"every attack pet casts: never pulling {', '.join(aggro.BACKLASH_TYPES)} (its Backlash fizzles their "
                f"spells; --no-avoid-backlash to fight it)")
        return self.state() if ghost_start else st

    def run(self):
        st = self.setup()
        if self.args.until_amulet and (held := self.held_amulet(st)) is not None:
            # one per dungeon (AMULET_NAME): at home not in; inside, the wind-down of a drop (finished) out and home
            if escape_mod.dungeon_at(self.pos(st), st["world"]["self"].get("map")) is None:
                raise Abort(f"--until-amulet: the {held} is ours already and the dungeon drops no other: "
                            f"not going in (a dungeon without its amulet, or no --until-amulet)")
            self.amulet = held
            log(f"--until-amulet: the {held} is ours already: out with the pets, home, then done")
        self.read_store(st)
        entered = True                          # False: a hostile player on the walk in sent us home, the run is over
        if self.args.winterlands and self.spot is None \
                and (where := winterlands.to_frame(*self.pos(st)[:2], st["world"]["self"].get("map") or 0)):
            # started inside a session (the user handed it back, 2026-12-19 16:44): its ticket is spent, the hunt is
            # here (below); WinterLog opens the session by our position and the server's lines end it
            log(f"started inside the {where[0]} Winterlands: hunting from here")
            if winterlands.in_station(where[1:]):
                self.winterlands_run_out(where[0])      # on the platform (the user's handback, the simulator's start)
                st = self.state()
        elif self.args.enter_recall is not None and not self.at_hunt(st) \
                and escape_mod.recall_forbidden(self.pos(st), st["world"]["self"].get("map")):
            try:
                self.resume_inside(st)            # no recall from here: started inside the dungeon
            except WalkInFled as e:
                entered = self.ready_to_go_back(e.why, "urgent") and self.enter_by_recall()
            st = self.state()
        elif self.args.enter_recall is not None and not self.at_hunt(st):
            if self.team is not None and self.args.rest_to > 0 and not self.team.rested(st) and not self.rest():
                # started at home with hurt pets (live 2026-11-10 22:39, after a death: Clicquot 13 %, Borealish 17 %,
                # below --pet-leave-at): the rest between visits first (rest: the vet supplies to --pet-heal-at)
                raise Abort(f"the pets aren't healed after {self.args.rest_timeout:.0f} s of rest: not going in")
            if (left := self.budget_left(st)) is not None and left < BUDGET_SOON_S:
                raise Abort(f"the agent's daily budget has {left / 60:.0f} min left: not going in")
            self.break_at_home(st)
            self.songs_at_home()
            entered = self.enter_by_recall()
            st = self.state()
        elif self.args.enter and not self.at_hunt(st):
            self.enter()
            st = self.state()
        if entered:
            if self.spot is None:                   # --leave-recall, started at the hunt: here it is
                here = tuple(self.pos(st)[:2])
                self.spot, self.fight_spot = here, self.fight_spot or here
                self.recall_spot = self.recall_spot or here
            if not self.at_hunt(st):
                raise Abort(f"not near the hunting spot {self.spot} (at {self.pos(st)[:2]}); use --enter"
                            + (" or --enter-recall" if self.args.leave_recall is not None else ""))
            if (self.args.crawl or self.args.crawl_loop) and self.crawl is None:
                self.crawl = self.new_crawl()
            self.hunt()
        t = self.totals
        log(f"hunt complete: {t['kills']} kill(s) ({t['lost_kills']} more lost to others' loot rights), "
            f"{t['gold']} gold, ~{t['xp']} xp, {t['hits_lost']} hits lost, "
            f"{t['leaves']} leave(s), {t['banked']} gold banked; "
            + ("home" if self.args.leave_recall is not None else "outside"))
        self.doing("done", f"Finished: {t['kills']} kill(s), {t['gold']} gold, ~{t['xp']} xp"
                           + (", a winter amulet" if self.amulet is not None else ""))


def stop_intent(loop, text):
    """Last words for the visualizer; the proxy may already be gone."""
    try:
        loop.doing("stopped", text[:200])
    except (OSError, ValueError, Abort):
        pass


# Thresholds that differ by fighting style; None on the command line means the style's own.
# Mage (the NPD mongbat runs): as before. Pets (Logan Wolf's Mausoleum trip, 2026-10-12): he drank
# at 58-81 % hits, fell to 35 % once (a bleed) and backed off; the pets engage what comes, so any
# monster is a target and the pull reaches the bard range. And no lingering in a cleared area
# (user 2026-10-13: respawns run on a timer, humans move straight on to the next pack; his crawl
# 20261013_204518 fought 595 of 764 s): the simulated zone crawl spent 30 % of its time on the
# level waiting out --crawl-depleted-s 90 at cleared waypoints. Moving on at once took the crawl deeper and
# into the countess rooms more often, and its deaths from 0.40 to 1.25 a game hour, 46 of 54 on the walk to
# the gate after a leave at 35 %; leaving at 50 % (and a zone opened only below 20 hits lost a minute, a rule
# gone since 2026-12-14: crawl.py "Zones", "Reach") brought them to 0.54 with 89,000 gold a game hour against
# 77,000 before (docs/SIM.md, 98 x 60 min).
STYLE_DEFAULTS = {
    "mage": {"heal_at": 0.75, "leave_at": 0.60, "leave_multi_at": 0.80, "pull_range": 3, "target_name": "mongbat",
             "crawl_dwell": 6.0, "crawl_depleted_s": 90.0, "crawl_avoid_types": True, "loot_all": True},
    "pets": {"heal_at": 0.80, "leave_at": 0.50, "leave_multi_at": 0.55, "pull_range": 8, "target_name": "",
             "crawl_dwell": 1.5, "crawl_depleted_s": 5.0, "crawl_avoid_types": False, "loot_all": False},
}


def winterlands_args(args):
    """--winterlands' implied arguments: the crawl over its island's land (--crawl-box unless given), the Prevalia
    bank's rune unless --enter-rune names another, and on hard the hoary wyrm never pulled (user 2026-12-19: "Let's
    skip the hoary wyrms on the hard instance"; its winter storm killed both pets 7 times, `ctl know get 17355`)."""
    args.crawl = True
    if not args.crawl_box:
        args.crawl_box = [list(winterlands.crawl_box(args.winterlands))]
    # camp Santa's workshop (user 2026-12-19: "a target rich environment in the southwest part of the Winterlands area, a
    # Santa's workshop themed compound")
    if not args.crawl_prefer:
        args.crawl_prefer = [list(winterlands.workshop_box(args.winterlands))]
        if WL_SOUTH_CAMP:                 # the south band its second camp (winterlands.SOUTH_BOX)
            args.crawl_prefer.append(list(winterlands.frame_box(winterlands.SOUTH_BOX, args.winterlands)))
    # never patrol the station (user 2026-12-19: "there are no mobs in there, it should not patrol in there")
    args.crawl_avoid = (args.crawl_avoid or []) + [list(winterlands.station_box(args.winterlands))]
    # play fast (user 2026-12-19: "Play more aggressively we gotta go fast"; the first session scored 23.5 points a
    # second against the user's 47): no hold for a monster to come on, targets from farther, bigger pulls, no corpse
    # walks (the score is the kill's, the train items come to the pack by themselves); tamer.Team.fight sends the pets
    # at once (WL_KILL_R) and the patrol waits for pets only beyond WL_PET_LAG_R
    args.hold_first_sight = False
    # looted only in the time the pets' fight leaves us (HuntLoop.wl_loot_ok; user 2026-12-19: "there is time where
    # Logan is not busy when he could be looting gold in Winterlands and lose no time"), gold first and the items while
    # there's time (wl_loot_hurry: "have him take loot items too (e.g. aspect cores) if there's time"); the event's items
    # and tickets come to the pack by themselves
    args.loot = True
    # no look-over at a waypoint and no wait for more where one came (user 2026-12-19: "Hunt where you hunt", the
    # coach's finding: 181 of 528 s from a kill to the next target, a 5 s "depleted" wait after most kills and a 1-2 s
    # glance at each waypoint, 16:53-16:57, hunt-20261219-164906-e860)
    if args.crawl_dwell is None:
        args.crawl_dwell = 0.0
    if args.crawl_depleted_s is None:
        args.crawl_depleted_s = 0.0
    if args.pull_range is None:
        args.pull_range = WL_PULL_RANGE
    if args.pull_budget == 3.0:
        args.pull_budget = WL_PULL_BUDGET
    if args.enter_rune is None:
        args.enter_rune = winterlands.TOWNS["prevalia"]["rune"]
    if args.winterlands == "hard":
        never = tuple(args.never_aggro or aggro.NEVER_AGGRO)
        args.never_aggro = never + tuple(k for k in ("hoary wyrm",) if k not in never)


def style_defaults(args):
    """Fill the style-dependent arguments left unset (None) with STYLE_DEFAULTS; --xp-farm's supply top-up."""
    for k, v in STYLE_DEFAULTS["pets" if getattr(args, "pets", False) else "mage"].items():
        if getattr(args, k, None) is None:
            setattr(args, k, v)
    if getattr(args, "xp_farm", False):
        if getattr(args, "carry_vet", None) is None and getattr(args, "pets", False):
            args.carry_vet = XP_CARRY_VET
        if getattr(args, "carry_heal", None) is None:
            args.carry_heal = XP_CARRY_HEAL



def arg_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--spot", type=int, nargs=2, default=None, metavar=("X", "Y"),
                    help="the exit spot: leaving walks here, then steps --exit-dir (default: the NPD exit tile "
                         "5535 529; with --enter-recall the arrival, with only --leave-recall where we start)")
    ap.add_argument("--fight-spot", type=int, nargs=2, default=None, metavar=("X", "Y"),
                    help="the tile to fight on (default: --spot); pull range, corpses and the idle return "
                         "are measured from it")
    ap.add_argument("--crawl", action="store_true",
                    help="patrol the dungeon floor instead of one fight spot (crawl.py; docs/HUNT_LOOP.md 'Crawl')")
    ap.add_argument("--crawl-loop", action="store_true",
                    help="crawl: walk the floor's waypoints round in a loop (nearest next by route), on to the next "
                         "once an area is cleared (implies --crawl)")
    ap.add_argument("--crawl-avoid", type=int, nargs=4, action="append", default=None,
                    metavar=("X0", "Y0", "X1", "Y1"),
                    help="crawl: never patrol into this box (repeat), nor pull a monster standing in it; routes keep "
                         "out of it where they can (the Mausoleum's nightstalker room: 5170 690 5188 718, user "
                         "2026-10-13)")
    ap.add_argument("--crawl-box", type=int, nargs=4, action="append", default=None,
                    metavar=("X0", "Y0", "X1", "Y1"),
                    help="crawl: patrol only inside these boxes (repeat): every floor tile outside all of them is "
                         "as a --crawl-avoid box's (no waypoint, no pull, routes keep out where they can; Time "
                         "Dungeon's level 1: the part the user played, docs/HUNT_LOOP.md 'Crawl')")
    ap.add_argument("--crawl-prefer", type=int, nargs=4, action="append", default=None,
                    metavar=("X0", "Y0", "X1", "Y1"),
                    help="crawl: the waypoints in these boxes (repeat) come before every other, and one depleted there "
                         "rests crawl.PREFER_REST_S, not 10 min: a camp where the spawn is dense (--winterlands: "
                         "Santa's workshop, winterlands.WORKSHOP_BOX)")
    ap.add_argument("--crawl-dwell", type=float, default=None,
                    help="crawl: seconds a waypoint is looked over when nothing shows up (x 0.6-1.4; default 6, --pets 1.5)")
    ap.add_argument("--crawl-depleted-s", type=float, default=None,
                    help="crawl: an area where targets came is depleted after this long without one: move on "
                         "(default 90, --pets 5)")
    ap.add_argument("--crawl-max-leaves", type=int, default=2,
                    help="crawl: survival leaves from a zone in one run that close it until the run ends")
    ap.add_argument("--crawl-max-hits", type=float, default=0.5,
                    help="crawl: avoid creature types costing more than this share of our max hits per fight")
    ap.add_argument("--crawl-max-fight-s", type=float, default=180.0,
                    help="crawl: avoid creature types whose kills take longer than this (estimated)")
    ap.add_argument("--exit-dir", type=int, default=4, choices=range(8),
                    help="the step from the spot onto the exit teleporter (default 4 = south)")
    ap.add_argument("--enter", action="store_true",
                    help="start outside: walk to --entry and step --entry-dir to teleport in")
    ap.add_argument("--entry", type=int, nargs=3, default=[1912, 2557, -20], metavar=("X", "Y", "Z"),
                    help="the tile before the entrance teleporter (default: the NPD entrance)")
    ap.add_argument("--entry-dir", type=int, default=0, choices=range(8))
    ap.add_argument("--enter-recall", type=lambda v: int(v, 0), default=None, metavar="BOOK",
                    help="start anywhere: recall with this runebook / rune tome (serial, e.g. 0x57C3DEB6) to "
                         "--enter-rune and hunt at the arrival; also how the runner goes back in")
    ap.add_argument("--enter-rune", default=None, metavar="NAME",
                    help="the rune tome row to recall to (its name, e.g. 'Urukton Bluffs'; default: the "
                         "book's default rune)")
    ap.add_argument("--leave-recall", type=lambda v: int(v, 0), default=None, metavar="BOOK",
                    help="leave by recalling to this book's default rune (home) instead of walking to an exit "
                         "teleporter; a hostile player close, a red in view or 'X is attacking you!' recalls at once")
    ap.add_argument("--recall-spot", type=int, nargs=2, default=None, metavar=("X", "Y"),
                    help="where to walk and recall from when the recall home is refused where we stand "
                         "(dungeons: near a golden gate; default: the arrival / --spot)")
    ap.add_argument("--enter-via", type=int, nargs=2, action="append", default=None, metavar=("X", "Y"),
                    help="after --enter-recall's arrival, step onto these teleporters in order (repeat) to reach "
                         "the hunting level; the last arrival is the hunt (the Mausoleum: 5554 700, 5507 701, 5507 696, 5522 637)")
    ap.add_argument("--fight-via", type=int, nargs=2, action="append", default=None, metavar=("X", "Y"),
                    help="the --enter-via teleporters (repeat) whose leg is fought through as on the hunt level rather "
                         "than walked: the pets on guard, what's in reach pulled and killed, the shy shooters' first "
                         "sight kept on the pets, then on (Tidal Tomb's level 2 on the way to 3: 6884 1929)")
    ap.add_argument("--no-oxygen", action="store_true",
                    help="no oxygen rule under water (Tidal Tomb's levels 2+, oxygen.py): no refill legs, --heal-at as "
                         "given while deprived (the simulator's 'off' arm)")
    ap.add_argument("--leave-gate", type=int, nargs=2, action="append", default=None, metavar=("X", "Y"),
                    help="leave by this moongate on the hunting level (dungeons allow no recall except near a "
                         "gold gate, never near a red one: user 2026-10-13), to --gate-dest, then --leave-recall "
                         "home from there; on another level, reached by --leave-via. Repeat for several, each with "
                         "--gate-dest on its menu: the leave takes the easiest from where we stand (the fewest route "
                         "steps, the walk's danger added; a red's flight, one whose way passes none); with "
                         "--leave-via they may be on the hunting level and the one it leads to (Maus 2: 5371 748 "
                         "and 5203 703 on Maus 3), the other level's priced by the teleporter leg and the steps "
                         "beyond")
    ap.add_argument("--leave-via", type=int, nargs=2, action="append", default=None, metavar=("X", "Y"),
                    help="the teleporters (in order, repeat) from the hunting level to --leave-gate's level, up or "
                         "down, stepped onto before the walk to the gate when the gate isn't reachable from where we "
                         "stand (Tidal Tomb's level 3: 7161 2221, its crimson gate 6897 1992 on level 2; Maus 2: "
                         "5522 637, down to Maus 3's crimson gate 5203 703)")
    ap.add_argument("--gate-dest", default=None, metavar="NAME",
                    help="--leave-gate's destination on its 'Moongate Destinations' menu (e.g. Totem)")
    ap.add_argument("--bank-gold", type=int, default=0, metavar="N",
                    help="after recalling home: with N gold or more in the pack, bank it all (0 = off)")
    ap.add_argument("--return-at", default="auto", metavar="auto|off|GOLD",
                    help="recall mode: take the loot home once the carried value (gold + loot:<name> prices) reaches "
                         "V* = r sqrt(2T/h) (auto; hunt_return), a fixed gold value, or never (off); a full pack always")
    ap.add_argument("--gold-reserve", type=int, default=GOLD_RESERVE, metavar="STONES",
                    help="stones of the pack kept for items (user 2026-12-19: 'stop looting gold earlier to leave more "
                         "carrying weight available for loot ... stay longer'): gold that would eat into them stays on "
                         "the corpses, the visit goes on for the items and leaves once their gold a minute since the "
                         "gold stopped is under the visit's own with the trip (or a full pack, V*); 0: off")
    ap.add_argument("--xp-farm", action="store_true",
                    help="XP farming (user 2026-12-12): no gold looted (the kill's XP comes either way), only items; "
                         "home for a full pack, low supplies (vet supplies, heal potions, essence) or a leave rule, "
                         "never for gold or air; the pack topped up from the house shelf (--carry-vet, --carry-heal)")
    ap.add_argument("--until-amulet", action="store_true",
                    help="the winter amulet event (user 2026-12-12): end the run once the server says 'You have "
                         "received a winter amulet!' (the drop is in the pack): the wind-down of --kills, out with "
                         "the pets, home, then done. The dungeon's amulet held already (one per dungeon): refused at "
                         "home, out and home from inside")
    ap.add_argument("--carry-vet", type=int, default=None, metavar="N",
                    help="at home before each recall in, top the vet supplies up to N from the house's storage shelf "
                         f"beyond the loadout (--xp-farm: {XP_CARRY_VET})")
    ap.add_argument("--carry-heal", type=int, default=None, metavar="N",
                    help=f"... and the heal potions to N (--xp-farm: {XP_CARRY_HEAL})")
    ap.add_argument("--drop-off", action=argparse.BooleanOptionalAction, default=True,
                    help="home after a recall: walk to the house's landing tile and run its drop-off (homes.json "
                         "dropoff), then back in from there")
    ap.add_argument("--pk-wait", type=float, default=600.0,
                    help="recall mode: after leaving from a hostile player, stay home this many seconds "
                         "before recalling back in")
    ap.add_argument("--heal-at", type=float, default=None,
                    help="heal below this share of hits: a heal potion if one can be drunk, else a spell "
                         "(default 0.75; --pets 0.80)")
    ap.add_argument("--gheal-min-missing", type=int, default=None,
                    help="missing hits from which the spell is Greater Heal, not Heal (default: the mana "
                         "break-even for your Magery, healing.gheal_break_even: 19 at Magery 60)")
    ap.add_argument("--leave-at", type=float, default=None,
                    help="leave below this share of hits (default 0.60; --pets 0.50)")
    ap.add_argument("--leave-per-step", type=float, default=0.004,
                    help="--leave-at is raised by this per step of the route from --fight-spot back to "
                         "--spot, at most to --heal-at - 0.05 (the walk out under attack)")
    ap.add_argument("--heal-in-place", action="store_true",
                    help="a long way out (a dungeon's moongate): leave only below --leave-at (no route margin; "
                         "two attackers only below it too) and for a pet only when the vet supplies are out; "
                         "until then heal where we stand (user 2026-10-13)")
    ap.add_argument("--leave-multi-at", type=float, default=None,
                    help="leave below this share of hits when two or more mobs are attacking (default 0.80; "
                         "--pets 0.55)")
    ap.add_argument("--mana-reserve", type=int, default=22,
                    help="mana kept for heals: the attack spell only above this plus its cost")
    ap.add_argument("--spell", default="lightning", help="attack spell (Magery name or 1-64)")
    ap.add_argument("--target-name", default=None,
                    help="words the monster's name must contain (default 'mongbat'; --pets: any monster)")
    ap.add_argument("--pull-range", type=int, default=None,
                    help=f"engage mobs within this many tiles of the spot (at most {SPELL_RANGE}; default 3, "
                         f"--pets 8)")
    ap.add_argument("--pets", action="store_true",
                    help="fight with the pet team, never with war mode or spells (tamer.py; docs/HUNT_LOOP.md 'Pets')")
    ap.add_argument("--pet", action="append", default=None, metavar="NAME|SERIAL",
                    help="--pets: one of our pets (repeat for each); default: the ones remembered for this "
                         "character, else the tamed pets next to us")
    ap.add_argument("--pet-heal-at", type=float, default=0.95,
                    help="--pets: veterinary supplies when a pet in range is below this share of hits")
    ap.add_argument("--standoff-vet-at", type=float, default=0.7,
                    help="--pets: a pet fighting a monster with an area Charge (nightstalker) gets the vet "
                         "supplies only below this share of hits while --vet-range is under 3: we stand 3 tiles "
                         "off that fight and step in to heal [INFERENCE: the threshold]")
    ap.add_argument("--pet-leave-at", type=float, default=0.20,
                    help="--pets: leave when a pet is below this share of hits")
    ap.add_argument("--vet-range", type=int, default=tamer.VET_RANGE,
                    help="--pets: tiles the veterinary supplies reach (2; the Healer's Codex 'Without Borders' "
                         "perk adds 1/2/3)")
    ap.add_argument("--retreat-at", type=float, default=0.55,
                    help="--pets: below this share of hits with a mob next to us, back off and let the pets hold it")
    ap.add_argument("--discord", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: Discordance on the target the pets fight")
    ap.add_argument("--peace", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: Peacemaking on the target the pets fight (after the discord)")
    ap.add_argument("--provoke", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: Provocation of another mob in the fight")
    ap.add_argument("--pull-budget", type=float, default=3.0,
                    help="--pets: while the pets fight monsters worth E, don't advance where more would wake "
                         "(W) when E + W is above this; weights from the wiki difficulty (aggro.weight: a bat "
                         "0.4, a nightstalker 1.8); 0 = off (user 2026-10-13: 'weighted by danger')")
    ap.add_argument("--never-aggro", action="append", default=None, metavar="TYPE",
                    help="--pets: a creature type (no article) never to wake while alone: its sight is no-go and "
                         "it is never pulled; one that attacks us or the pets is fought (repeat; default "
                         "aggro.NEVER_AGGRO: the elder vampire and the elder vampire countess, user 2026-10-15; the "
                         "spectral pontiff; the greater earth elemental since 2026-12-23)")
    ap.add_argument("--avoid-backlash", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: when every attack pet casts (data/sim/tamer/<character>.json), add aggro.BACKLASH_TYPES "
                         "(the giant astral zoa: its Backlash fizzles spells) to the never-aggro set (user 2026-10-27: "
                         "'Maybe we should just avoid it when our pet team relies on caster(s)')")
    ap.add_argument("--crawl-avoid-types", action=argparse.BooleanOptionalAction, default=None,
                    help="crawl: avoid creature types the store's fights say cost too much (--crawl-max-hits, "
                         "--crawl-max-fight-s) or were fled from (default on, --pets off: user 2026-10-15)")
    ap.add_argument("--rope", action=argparse.BooleanOptionalAction, default=True,
                    help="fleeing a hostile player by --leave-gate: 'All Follow Me' at once and an Adventurer's "
                         "Rope jump toward the gate whenever one is ready, as Logan fled reds")
    ap.add_argument("--patrol-pull", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: wake an idle corpse purger or blightmare with 'All Patrol' at a tile beside it while "
                         "we stand out of its sight, so its shots go to the pets; 'All Guard Me' once they're on it "
                         "(user 2026-10-18, docs/NOTES.md 'All Patrol'). On by default since 2026-10-22 (user: \"stay "
                         "out of their aggro range and patrol the pets into them\"; with Team.cover and the rest of "
                         "docs/NOTES.md 'Half the deaths in the simulator')")
    ap.add_argument("--hold-first-sight", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets, nothing fighting: stop where an idle monster first sees us within its aggro "
                         "range and let it come (up to tamer.HOLD_S 5 s each), as Logan at the nightstalker room's edge")
    ap.add_argument("--reposition", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: in a fight, step to a nearby tile that keeps the pets in vet range with fewer "
                         "idle monsters and casters able to see us (aggro.View.stand_score)")
    ap.add_argument("--songs", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets: keep the three barding songs up (a bard skill at the ground: less damage taken, "
                         "more healing, more damage for 15 min; user 2026-10-13)")
    ap.add_argument("--kills", type=int, default=0, help="stop after this many kills (0 = no limit)")
    ap.add_argument("--timeout", type=float, default=0.0,
                    help="seconds from the run's start (all its visits): then finish the fight and leave; 0 (the "
                         "default, user 2026-10-17: the return rule takes the loot home) = no limit, the run ends "
                         "by --kills, `ctl stop --after-trip` or a leave rule that doesn't go back in")
    ap.add_argument("--rest-to", type=float, default=0.95,
                    help="after leaving, rest to this share of hits and go back in (0 = stop after leaving)")
    ap.add_argument("--rest-timeout", type=float, default=900.0)
    ap.add_argument("--reposition-s", type=float, default=stationary.REPOSITION_S,
                    help="no step for this long: walk 2-4 steps out and back before the Stationary Penalty "
                         "(applied after 300 s without a step); with nothing on us from 0.8-1x of it")
    ap.add_argument("--loot", action=argparse.BooleanOptionalAction, default=True)
    ap.add_argument("--loot-max", type=int, default=25, help="items taken per corpse")
    ap.add_argument("--loot-bag", default="auto", metavar="SERIAL|auto|pack",
                    help="where the loot goes: auto (default): the store's setting (`ctl lootbag set`), else any live "
                         "trapped pouch in the pack (the one in use while it stays live, then the next); a serial "
                         "(while it is in the pack); pack: the backpack's root. Your corpse run's gear always goes to "
                         "the backpack")
    ap.add_argument("--loot-all", action=argparse.BooleanOptionalAction, default=None,
                    help="take every item (default on; --pets off: all but reagents, spell scrolls and worn items "
                         "other than jewellery, combat.worth_looting; user 2026-10-15)")
    ap.add_argument("--loot-keep", action="append", default=None, metavar="WORD",
                    help="without --loot-all: also take items whose name has this word, whatever they are (repeat)")
    ap.add_argument("--armor-aspect", action=argparse.BooleanOptionalAction, default=True,
                    help="no recall in without the worn armor's aspect on and Arcane Essence left (the Aspect Mastery "
                         "menu read at home before each trip, HuntLoop.check_aspect; user 2026-10-25)")
    ap.add_argument("--repair", action=argparse.BooleanOptionalAction, default=True,
                    help="before each recall in from home: double-click the house's repair bench (homes.json "
                         "repair_bench; HuntLoop.repair_gear): worn gear and the pack's instruments repaired; an empty "
                         "bench ends the run at home (user 2026-10-27)")
    ap.add_argument("--regear", action=argparse.BooleanOptionalAction, default=True,
                    help="--pets, at home before each recall in: put back what is missing (harness/regear.py; user "
                         "2026-12-13): the saved outfit and armor on, the crook into the bag and the spellbook in "
                         "hand, the armor and spellbook aspects, an instrument from the magic item vault, a new "
                         "crook activated, pets left behind fetched from the stablemaster (also at the run's start), "
                         "dead pets resurrected and healed to full; nothing missing, nothing done. A step that leaves "
                         "the kit short ends the run at home (a low_supplies juncture)")
    ap.add_argument("--pouch-check", action=argparse.BooleanOptionalAction, default=True,
                    help="no recall into a dungeon without a live trapped pouch in the pack: one storage shelf Resupply "
                         "at home, then the run ends there (HuntLoop.check_pouch; user 2026-12-24)")
    ap.add_argument("--soul-jars", action=argparse.BooleanOptionalAction, default=True,
                    help="Field of Souls: with an empty soul jar in the pack, walk to an eerie corpse in view and "
                         "fill the jar there (soul_jar.py; user 2026-10-17)")
    ap.add_argument("--winterlands", choices=("normal", "hard"), default=None,
                    help="the Winterlands event (docs/PLAN.md 'Winterlands'): --enter-recall's rune is the Prevalia "
                         "bank ('Prev Bank'); a ticket from the pack or the house chest, the train conductor's menu "
                         "into this instance, the crawl over its island (--crawl, --crawl-box its land), every gift "
                         "in reach opened, other players' monsters fought (allies' not), no leave but the session's "
                         "end; then home, the drop-off, the next ticket. hard: hoary wyrms never pulled (user "
                         "2026-12-19)")
    ap.add_argument("--tickets", type=int, default=0,
                    help="--winterlands: sessions to play (0: every ticket we have)")
    ap.add_argument("--human", choices=sorted(PROFILES), default="normal",
                    help="human-texture profile (humanize.py); 'off' for deterministic tests")
    ap.add_argument("--seed", type=int, default=None)
    ap.add_argument("--human-fast", type=float, default=1.0,
                    help="scale human delays (offline tests of the normal profile only)")
    ap.add_argument("--no-map", action="store_true",
                    help="plan on walk memory only (offline tests against simulated worlds)")
    ap.add_argument("--max-blocked", type=int, default=20)
    ap.add_argument("--control-port", type=int, default=25941)
    ap.add_argument("--state-port", type=int, default=25942)
    ap.add_argument("--char", default=None,
                    help="character selector (name or 0xSERIAL); required by the proxy when several "
                         "characters are logged in")
    ap.add_argument("--memory", default=DEFAULT_DB,
                    help="harness memory (SQLite, docs/MEMORY.md): walk memory, junctures, episodes")
    ap.add_argument("--go-home", action="store_true",
                    help="no hunting: from wherever we stand, home (the Seer after a run left the character out). "
                         "Inside a dungeon that allows no recall, the way out an error's escape takes (the first "
                         "level's gold moongate, the hunt level's --leave-gate, a middle level's remaining --enter-via "
                         "teleporters, then the gate); elsewhere the recall with --leave-recall; then the drop-off. "
                         "Give it the hunt's own arguments")
    ap.add_argument("--no-ghost-home", action="store_true",
                    help="after a death, end the run where the ghost stands. Default (user 2026-11-29): the ghost "
                         "out by the nearest moongate (a death gate, a gold gate, a --leave-gate) to --gate-dest, the "
                         "healer's resurrection there and his for the dead pets, then the recall home with "
                         "--leave-recall once the mana allows")
    return ap


def main():
    ap = arg_parser()
    args = ap.parse_args()
    if args.crawl_loop:
        args.crawl = True
    if args.crawl and args.fight_spot:
        ap.error("--crawl patrols the floor: no --fight-spot with it")
    if args.enter_recall is not None and args.leave_recall is None:
        ap.error("--enter-recall needs --leave-recall (the way out)")
    if args.enter and args.enter_recall is not None:
        ap.error("--enter walks to an entrance; --enter-recall recalls in: one of them")
    if args.bank_gold and args.leave_recall is None:
        ap.error("--bank-gold banks at home after a recall: it needs --leave-recall")
    if args.enter_rune and args.enter_recall is None:
        ap.error("--enter-rune names a rune of --enter-recall's book")
    if args.pet and not args.pets:
        ap.error("--pet names a pet of the team: it needs --pets")
    if args.leave_gate and (args.leave_recall is None or not args.gate_dest):
        ap.error("--leave-gate travels to --gate-dest, then recalls home with --leave-recall: give both")
    if args.leave_gate and len({tuple(g) for g in args.leave_gate}) < len(args.leave_gate):
        ap.error("--leave-gate: a moongate given twice")
    if args.enter_via and args.enter_recall is None:
        ap.error("--enter-via walks the teleporters after --enter-recall's arrival")
    if args.fight_via and not {tuple(t) for t in args.fight_via} <= {tuple(t) for t in args.enter_via or []}:
        ap.error("--fight-via names --enter-via teleporters: give each as --enter-via too")
    if args.go_home and args.leave_recall is None:
        ap.error("--go-home recalls home with --leave-recall: give it")
    if args.winterlands:
        if args.enter_recall is None or not args.pets:
            ap.error("--winterlands recalls to the Prevalia bank with --enter-recall (and --leave-recall) and fights "
                     "with --pets")
        winterlands_args(args)

    memory = Memory(args.memory)
    link = Link(args.control_port, args.state_port, char=args.char)
    link.end_on_pause = True                 # the user took over: the run ends (agent_link.GatePaused)
    loop = HuntLoop(link, memory, args)
    watch_stop(args.memory)
    code = 1
    try:
        code = run_loop(loop)
    except GatePaused as e:
        log(f"stopped: {e}")
        code = 1
        stop_intent(loop, "Stopped: the agent gate was paused")
    except KeyboardInterrupt:
        log("stopped (ctl stop)")
        code = 1
        stop_intent(loop, "Stopped")
    except BaseException as e:
        stop_intent(loop, f"Crashed: {type(e).__name__}: {e}")
        raise
    finally:
        loop.end_visit("stopped")
        memory.close()
    sys.exit(code)


def run_loop(loop) -> int:
    """The run (--go-home: HuntLoop.go_home) and its exit code: 0 when it ended as planned; an error (Abort, WalkFailed,
    a crash) goes to HuntLoop.on_error, which escapes home first when it left us alive inside a dungeon that allows no
    recall. GatePaused (the user took over) and KeyboardInterrupt (`ctl stop`) are BaseExceptions: main ends on them."""
    try:
        (loop.go_home if loop.args.go_home else loop.run)()
        return 0
    except Exception as e:  # noqa: BLE001 - every error ends the run; on_error decides about the escape
        return loop.on_error(e)


def watch_stop(db):
    """Under task_wrap (UO_TASK_ID): a thread that interrupts the main thread (KeyboardInterrupt, even in a
    sleep or the agent gate's wait) once `ctl stop` asks to stop this task, so the visit row is written
    (main's finally) before the wrapper's terminate: live 2026-10-17 the 15:41 and 16:17 visits (25 min, 22.7k
    gold) were lost to stops, the store's model never saw them. The wrapper waits task_wrap.SELF_STOP_S."""
    task_id = os.environ.get("UO_TASK_ID")
    if not task_id:
        return

    def poll():
        mem = Memory(db)
        try:
            while not task_wrap.stop_requested(mem, task_id):
                time.sleep(STOP_POLL_S)
        finally:
            mem.close()
        signal.raise_signal(signal.SIGINT)   # wakes a sleep on Windows too (_thread.interrupt_main doesn't)
    threading.Thread(target=poll, name="watch_stop", daemon=True).start()


if __name__ == "__main__":
    main()
