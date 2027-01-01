"""Fighting with a pet team for the hunt runner (`loop_hunt.py --pets`; docs/HUNT_LOOP.md "Pets").

Learned from Logan Wolf's Mausoleum trip (capture 20261012_210013, 21:16-21:31: 25 kills, Society
job "Kill 25,000 Gold Worth" 290 -> 24,243 in 14 min; docs/NOTES.md "Logan Wolf's tamer fighting"):
a tribard tamer (Taming, Lore, Veterinary, Herding 120; Peacemaking, Discordance, Provocation 80;
Tactics 18) with a bonded phoenix (4 control slots) and a bonded gravebug (1 slot, the tank). He never
turned war mode on or swung: the pets do the killing, he keeps them alive and makes the fights easier.

- **Pets guard, the character never starts the fight** (user, 2026-10-12): a mob aggroes on what
  comes into its aggro range and line of sight; pets on "All Guard Me" engage it before it engages
  us. An aggressive act of ours (Discordance, "All Kill") makes the mob aggro on the character. So
  a target the pets haven't engaged is only approached (to APPROACH_R) and waited for, and passed over
  when it can't see us there (`unseen`); the bard skills go only at a target the pets are already
  fighting (`engaged`), and "All Kill" only at a mob already attacking us that the pets leave alone for
  KILL_AFTER_S (its aggro is on us anyway; a corpse purger or blightmare at once), one swinging on us with no pet
  within ALONE_R of it at once (`alone_kill`), one already fighting someone else, or one fighting one pet alone while
  the other stands out of it (`lone_fight`).
- **"All Guard Me"** at every arrival (guarding stops at a recall or dungeon level transition:
  wiki Animal Taming, Pet Commands) and after every kill (26 times for 25 kills on the trip; pets
  told "All Kill" go back to the owner after the kill, knowledge #2073); at once (past GUARD_REPEAT_S)
  when a pet comes out of a vampire countess' transfix with something on us (`held_pets`, user 2026-10-21:
  the aggro back on the tank), when a leave is called off (loop_hunt: the pets on "All Follow Me" since), and
  once an 'All Kill' target is dropped, passed over or gone (`kill_order_over`: 'All Kill' ended their guarding).
  "All Follow Me" before every recall or walk out (user directive 2026-10-11, knowledge #17043: a pet was
  left behind), waiting up to FOLLOW_WAIT_S for the pets to come within FOLLOW_R. Transfixed ourselves,
  we are silenced: a command waits the hold out (`say`).
- **Pet commands are Razor-shaped speech** (actions.razor_say: hue 0x03B1, double NUL; every pet
  command in Logan Wolf's captures; "All Patrol" his recorded macro's hue 0x0239, COMMAND_HUES) and only the
  phrases in COMMANDS. Nothing here or in `ctl` ever
  says or picks anything that releases or transfers a pet (`irreversible`; user 2026-10-12: "make
  sure we don't release my pets on accident").
- **Bard skills** (0x12 type 0x24 "<id> 0", then the target cursor, Razor-fast live: median 0.23 s
  discord, 0.44 s peace): Discordance first (trip: 18 of 30 succeeded, at 1-9 tiles; "(1m)" or
  "(1m 15s)"), then Provocation when another mob is fighting near (2 of 4: the other mob onto a
  second other, or onto our target), then Peacemaking on the target (8 of 14; "(38s)": it stops
  attacking the pets while they kill it). Cooldowns (wiki Peacemaking): a bard skill every
  SKILL_GAP_S (alternating peace/provoke and discord), peace/provoke CALM_SUCCESS_S after a
  success; the server's "You must wait a few moments to use another skill." (cliloc 500118) moves
  the clock. A pacified or provoked creature may suffer a Barding Break (wiki Musicianship): immune
  to peace and provocation for a while ("That target is currently under a barding break effect.").
  "beyond your skill" stops that skill on that creature type for the run.
- **Barding songs** (`--songs`, user 2026-10-13: "I forgot to buff us with our bard songs"): the same
  skill at the ground plays a song on us and the pets for SONG_S (knowledge #11233/#11234; live
  20261013_173449 all three printed 15.0 %): Discordance less damage taken from creatures, Peacemaking
  more healing received, Provocation more damage against creatures. SONG_GAP_S between songs, apart
  from the skill timer ("You must wait a few moments before performing another barding song." 3.8 s
  after one, live). Kept up whenever no other care action is due (fights included, as the user sang
  them), each again SONG_RENEW_S before it ends.
- **Veterinary supplies** (graphic 0x6496, a stack in a bag; one double-click, no target): heals
  every friendly follower within VET_RANGE and the player at 25 % (patch 2023-08-14), a channel of
  5.0-5.3 s on the trip (43 uses) ended by "You finish using veterinary supplies."; the range check
  is at the finish ("You are too far away from any of your followers to heal them." with the pets
  3-4 tiles off then), heals landed at 0-2 tiles. Bandaging range is 2 only after 5 s stationary,
  1 otherwise (wiki Veterinary): no step during a channel. The Healer's Codex "Without Borders"
  perk adds 1/2/3 tiles (knowledge #11343): `--vet-range`. Used whenever a pet in range is below
  --pet-heal-at or poisoned ("*looks violently ill*" over it), or we are hurt with no heal potion
  ready; a hurt pet out of range is walked to when nothing is on us: next to it (1 tile) without the perk, with it
  to a tile within --vet-range - 1 of it, off the tank and out of an area hit's reach as far as that allows (vet_tile;
  stand_off's step in to heal the tank uses the same tile).
- **Self care**: heal potions as the hunt runner drinks them (Logan's are in a potion satchel in a
  bag: healing.heal_potions searches every bag), no heal spell without Magery. A retreat when a mob
  next to us has us below --retreat-at: run until RETREAT_R tiles from every attacker and let the
  pets hold it (live 21:27:50 a bleed took Logan 72 -> 35 hits; he ran 18 tiles while drinking).
- **Leaving** (besides the hunt runner's rules): a pet dead (a bonded ghost: world `dead`), a pet
  below --pet-leave-at, or a pet out of view for PET_MISSING_S. Not going back in with a pet down.
"""
from __future__ import annotations

import collections
import contextlib
import dataclasses
import json
import math
import os
import re
import time

import actions
import agent_link
import aggro
import combat
import healing
import los
import nav
import pathfind
import winterlands
from agent_link import Abort, cheb, log, serial_of

SKILL_PEACE, SKILL_DISCORD, SKILL_PROVO = 9, 15, 22          # skills.mul ids (the 0x12 type 0x24 text)
SKILL_NAMES = {SKILL_PEACE: "Peacemaking", SKILL_DISCORD: "Discordance", SKILL_PROVO: "Provocation"}
VET_SUPPLIES_GRAPHIC = 0x6496
VET_RANGE = 2                 # tiles (wiki Veterinary Supplies, measured on the trip); --vet-range
VET_BUSY_S = 6.5              # a channel the finish line never closed is over after this (measured 5.0-5.3 s)
VET_IDLE_S = 3.0              # "do not require healing": don't press again for this long
USE_RETRY_S = 0.6             # cliloc 500119 "You must wait to perform another action."
CALM_HEAL_AT = 0.80           # no fight on (aggro.View.engaged): a pet above this share is no reason to vet or wait before
                              # moving on; the next fight's vets (--pet-heal-at) top it up (user 2026-10-24: "waiting to
                              # heal before moving on when a pet is just missing a few HP")
TEXT_VET_BEGIN = "You begin using veterinary supplies."
TEXT_VET_FINISH = "You finish using veterinary supplies."
TEXT_VET_NEEDLESS = "You or your nearby followers do not require healing."
TEXT_VET_FAR = "You are too far away from any of your followers to heal them."
# A channel still running (his own Razor vet loop's, live 2026-10-18 21:14:29.1-34.3: the runner's tries at 30.8 and
# 33.8 got this and each waited out the 1.5 s reply timeout, standing in a red's flight)
TEXT_ITEM_WAIT = "You must wait a few moments before you may use this item again."
# A bonded pet's ghost within reach at a channel's finish comes back (live 20261014_221341: GraveRobber died
# 22:35:53.1, 3.1 s into a channel begun before; at its finish, 2.0 s later, this line, the 0xBF sub 0x19 alive
# flag and 31 % hits, then the heal to 65 %; no gump; Logan ran with "All Follow Me" meanwhile, the ghost
# following). Knowledge #11547: pets can be resurrected with 80 Veterinary skill.
TEXT_VET_RES = "You are able to resurrect your follower."
RES_TRY_S = 30.0              # a ghost in view is vetted this long after the death before the pet's death is a leave
CLILOC_ACTION_WAIT = 500119
CLILOC_SKILL_WAIT = 500118    # "You must wait a few moments to use another skill."
CLILOC_PICK_INSTRUMENT = 500617   # "What instrument shall you play?": the one last played is gone
CLILOC_INSTRUMENT_BROKE = 502079  # "You broke your instrument trying to play it." (live 2026-10-25 17:24:23 at a
#                                   Discordance, then the 0x1D of Logan's durable psaltery 0x672A0FE1: worn out)
# lute, lap harp, standing harp, drum, tambourines (Logan's pack, live 20261015_171928: 0xEB3 his lute, 0xE9C,
# 0xE9E, 0xEB2 the lap harp after the 18:40 death), the psaltery 0x4E2A (his "durable exceedingly melodious psaltery",
# status 2026-10-25), the bamboo flute 0x2805 ("supremely melodious bamboo flute", status 2026-10-25 17:29), the shawm
# 0x4E2E ("supremely melodious shawm", user 2026-10-26 18:43: "the shawm is an instrument"; the run at 18:41 refused to
# go in with it as his only one), the vielle 0x4E30 ("durable exceedingly melodious Vielle" 0x4404D491, the run at
# 2026-10-31 14:41:43 refused to go in with it as his only one), the hurdy-gurdy 0x4E28 ("exceedingly melodious
# hurdy-gurdy" 0x5B26F971, the run at 2026-11-10 22:40:39 refused to go in with it as his only one). Outlands has more
# instrument art than these: Team.instrument takes an item by its name (INSTRUMENT_NAME) as well ("drums" plural, the
# sackbut of 2026-10-24 too)
INSTRUMENT_GRAPHICS = (0x0EB3, 0x0EB4, 0x0EB2, 0x0EB1, 0x0E9C, 0x0E9D, 0x0E9E, 0x4E2A, 0x2805, 0x4E2E, 0x4E30, 0x4E28,
                       0x4E26)   # 0x4E26 the 'supremely melodious gemshorn' (live 2026-12-16 21:37, in a trapped pouch)
INSTRUMENT_NAME = re.compile(r"\b(lute|harp|drums?|tambourine|psaltery|flute|bagpipes?|shawm|sackbut|vielle|"
                             r"hurdy[- ]gurdy|gemshorn|melodious)\b", re.I)   # "hurdy gurdy" in the status 2026-11-11,
# "hurdy-gurdy" 11-10; "melodious": every instrument tier's name (the vault's "supremely melodious ...")
NO_LOS_CLILOCS = (500446, 500237)   # "That is too far away." / "Target cannot be seen."
BARD_RANGE = 10               # [INFERENCE] successes seen at 1-9 tiles
SKILL_GAP_S = 5.0             # wiki Peacemaking; live: 5.0 s from the target answer for every skill, ok or fail
CALM_SUCCESS_S = 10.5         # peace/provoke after a peace/provoke success (wiki Peacemaking); live 10.4-10.6 s
SKILL_RETRY_S = 1.0
BREAK_IMMUNE_S = 20.0         # [INFERENCE] a Barding Break lasts CreatureDifficulty / 10 s (patch 2020-04-07)
LOS_BLOCK_S = 10.0
CURSOR_WAIT_S = 2.0           # live: the cursor follows a skill use or "All Kill" within 0.05-0.07 s
ANSWER_WAIT_S = 1.5
ENGAGED_S = 10.0              # a target hurt this recently, a pet within PET_REACH: the pets are on it
PET_REACH = 12                # the phoenix's Epic Barrage reaches 12 tiles (patch 2022-03-16); the gravebug melees
PET_NEAR = 1                  # a war-mode monster this close to a pet that took damage is fighting it
KILL_AFTER_S = 4.0            # a mob attacking us that the pets haven't hurt for this long: "All Kill"
KILL_AFTER_BUSY_S = 0.0       # ...while the pets fight another monster: at once (fight; simulator level 2, 2026-10-29)
ELSEWHERE_R = 2               # a monster in war mode this close to another player or a pet not ours fights them (elsewhere)
ELSEWHERE_RANGED = True       # ...and one that trades shots, spells or swings with one from further off (HuntLoop.fighters)
# ...and, from its first sight, an awake one with a hit round its target (TARGET_AREA_FAR) that our pets don't fight, with
# another player (or a pet not ours) in its reach and sight, nearer it than each of us when first seen so, till he leaves
# its reach or it takes one of us (Team.their_sight): live
# 2026-12-26 09:47:37-50 (hunt-20261226-093631-e5ea, run review finding 2) an astral zoa fought a blue player 4 off it and
# no shot of its was seen yet, so Logan stood 6 off him for 11.5 s; "their fight" came with its volley at them both, -33.
# Nor does a monster on someone else count as our fight against the pull budget (pull_check): "would wake 0.4 more onto
# 5.3" was his razorfin and his zoa. Playbook P16, P2. A switch for the simulator, together with SHOT_STOP: alone, the walk
# goes on into the volley round him.
THEIRS_SIGHT = True
KILL_REPEAT_S = 12.0
KILL_IDLE_S = 2.0             # ...and this long after an 'All Kill', something on us (or a new one held back) and every live
KILL_IDLE_R = 2               #    pet standing within this of us, no blow between them and it since: it didn't take, and 'All
#                               Kill' ended their guarding: 'All Guard Me' at once (Team.kill_idle)
IDLE_PETS_GUARD = True        # ...before any step, one we just stepped off too (Team.idle_pets)
KILL_ANSWER_S = 0.6           # an 'All Kill' answered "cannot be seen" within this of its target answer (all_kill)
KILL_NO_CURSOR_S = 3.0        # ...one that got no target cursor said again this long after
IDLE_PET_S = 5.0              # a live pet out of war mode this long near a fight the other pet is in: "All Kill"
# a monster fighting one live pet alone this long, the other pet out of it within our call and nothing on us: "All Kill"
# at it (lone_fight; live 2026-11-01 11:53:33-11:55:32, hunt-20261101-114614-f76c: GraveRobber 2 min alone on a drowned
# mariner up a slope 13 off, AlaFlambe on guard beside Logan, no 'All Kill': not our target, pick_target's floor rule)
LONE_FIGHT_S = 3.0
# Below --heal-at, a monster swinging on us (within its melee reach: aggro.melee_reach) with no live pet within this of
# it, not hurt by the pets: 'All Kill' at it at once, after the retreat, before the cover, the duck and the vet supplies
# on us
# (alone_kill). Live 2026-12-14 13:18:24-31 (hunt-20261214-125733-04ed, Mount Petram level 3): a terathan broodguard
# swung on Logan from 2 for 8 s, the pets on guard 7 and 12 off it on a volt wisp; Logan's own swings at it (the
# server's) hurt it, Team.engaged read that as the pets' fight, no 'All Kill' went and a Discordance and a vet channel
# on himself came instead, 90 -> 12 (docs/NOTES.md "Mount Petram: alone with a broodguard"). Guarding, the pets don't
# turn from their fight to it. A melee pet on it stands within 1-2
ALONE_R = 3
# A grip on Logan (a scenario special's `grip` line: Tidal Tomb's bottomfeeder, "The creature grips you and begins to
# feed!", its feed ticks on him while he is held): 'All Kill' at the gripper at once (grip_kill), before the area peace,
# the retreat and any step: the monster on Logan goes back onto the pets (playbook P7). Run review
# hunt-20261219-182310-3522 finding 3: live 2026-12-19 18:58:58.8-19:01 (Tidal Tomb level 1) a potion and an area peace
# answered the grip, the pets on 'All Guard Me' and no 'All Kill' at it; 16 of 16 feed ticks in the run on Logan (136).
# The gripper: the nearest of the line's kinds within GRIP_R (its feed reaches 1, but a step off the tank or the
# stand-off may have taken Logan 2-3 off it by the time the fight tick reads the line: simulator, 2 of 4 seeds), else
# the nearest monster within 1
GRIP_KILL = True              # a switch for the simulator
GRIP_S = 8.0                  # the grip line this recent is answered (once): the fight tick reaches care 2-4 s after it
GRIP_R = 4
# ...and the gripper kept GRIP_KEEP_R off as an area hitter (Team.area_r: round it and the pet beside it; the stand-off,
# the spacing and the walks keep out): its feed reaches 1, so 2 off it is out of its grip. Run review
# hunt-20261219-203304-a3c8 finding 5: live 2026-12-19 20:50:35 a grip and a lowtide scavenger's large swing, 24/100;
# the bottomfeeder's feed 81 that run, all 8 numbers taken gripped. 0: off
GRIP_KEEP_R = 0


GRIPPERS = {kind: sp["grip"] for sc in aggro.scenarios() for kind, sps in (sc.get("specials") or {}).items()
            for sp in (sps if isinstance(sps, list) else ()) if isinstance(sp, dict) and sp.get("grip")}
#                               creature type -> its grip line
PIN_S = 15.0                  # loop_hunt's rule: a target neither fighting the pets nor us this long is dropped...
SKIP_S = 60.0                 # ...and passed over this long
GUARD_REPEAT_S = 8.0
# A mechanical minion's charge (Winterlands): this over its victim, then up to 4 numbers of 16-18 on Logan 0.58 s apart, on
# the tile he stands on: a step off it ends them, beside the minion too (9 charges on him 2026-12-19..24, 10 with the
# second at his death, replayed: every step off the tile the last number; standing, all 4, the minion 4 off by then).
# Over a pet beside him it can take him too, with no emote over him (12:52:46.52-48.25 that death)
TEXT_SHOCK = "*mechanical charge*"
SHOCK_S = 1.9                 # its last number this long after the emote (3 x 0.58 s, a margin)
SHOCK_NEAR_S = 0.5            # a number on us this soon after the emote over a pet (live 0.02 s): we are its victim too
SHOCK_STEPS = 2               # Team.shock_step: a tile within this many steps
TEXT_TRANSFIXED = "*transfixed*"   # over a countess' hostile copy of a pet, named as the pet, on its tile: the pet held
PET_HELD_MAX_S = 12.0         # the pet free when its copy is gone (0x1D), at most this long: live copies 9.9-11.1 s (n=31;
#                               hunt-20261021-091743-38b6 10.1-11.1 s, n=6)
HIT_ON_US_S = 5.0             # a hit on us this recent: something is on us (free_pets; the countess' swings, 3.38 s apart)
# --winterlands: an awake monster no pet is on this close to us is coming at us: the pets go at it before it lands a hit
# (Team.wl_on_us_kill). Live 2026-12-19 22:24:00-22 (hunt-20261219-221815-f2ba): a slush in war mode came on from 15
# tiles while the pets fought an enforcer and a miscreant; "keeping off the tank" walked Logan toward it, it hit him
# 100 -> 50 from 22:24:16, and 'All Kill' went at it only at 22:24:22 (user: "standing there getting killed by a mob
# and not having the pets attack it")
WL_INCOMING_R = 4
# ...and one this close that comes on by its own steps (WL_CLOSING_BY tiles nearer us within WL_CLOSING_S, Team.closing) with
# no pet nearer it than we are: the order takes ~1 s from the click to the first bite and they walk 2 tiles a second, so
# at 4 off it came with the bite. Live 2026-12-24 12:52:37-48 (hunt-20261224-124544-11ae finding 1) a mechanical minion
# walked up from 13 off in 5 s while the pets fought 4 off him, 'All Kill' at 4 off with its bite: dead; the same with a
# slush (100 -> 24) and a black ice (-> 30) in hunt-20261224-110650-07a4 finding 3. An order at one that is only coming
# doesn't take the pets off another such one they were sent at within WL_KILL_RETRY_S (hunt-20261224-124544-11ae finding
# 3: six orders in 10 s to and fro between an overseer and a worker, neither coming)
WL_CLOSING_R = 8              # 0: off (a switch for the simulator, the to and fro's too)
WL_CLOSING_BY = 2
WL_CLOSING_S = 1.5
WL_KILL_RETRY_S = 3.0         # --winterlands: an 'All Kill' no pet took, again this soon (Team.wl_kill_due) ...
WL_KILL_TRIES = 3             # ... at most this many within KILL_REPEAT_S
WL_KILL_RETRY_TILE_S = 0.4    # ... plus this a tile the nearest pet still has to go to it
# --winterlands: before an 'All Kill', no live pet sees its target -> up to this many steps to a tile that sees it with
# the tiles round it (where the pets on guard stand), then the command (Team.pet_sight_step). Live 2026-12-20
# hunt-20261220-003701-ceb2 at Santa's workshop: 00:43:48-57 three 'All Kill' at an overseer at (6732, 220) from
# (6728, 226), each taken by the server (no "Target cannot be seen.": we saw it past the log walls), the pets a tile
# off at (6729, 226) behind the wall at (6730, 224) never moved; 00:44:31 and 00:44:47 the same at (6716, 219) from
# (6728, 223) and (6722, 227), the pets' lines blocked at (6726, 223) and (6721, 224). User: "standing behind walls
# and columns and trying to all kill things it can't see". 0: off
WL_SIGHT_STEPS = 4
WL_SIGHT_WAIT_S = 2.0         # ...then up to this long for a pet's tile to see it (they follow on guard)
# ...neither for one on us or coming at us that no pet is on (free_threats): 'All Guard Me' and a step to the pets' far side
# (behind_pets); and the wait, with an 'All Kill''s for its cursor and its answer, ends on a number on us, a mechanical
# charge (stepped off with the cursor up) or the target awake within SIGHT_NEAR_R: no tick runs meanwhile, so no potion and no
# shock_step (playbook P7, P1). Live 2026-12-25 12:47:49-52 (hunt-20261225-123925-8a79): a mechanical minion coming at
# Logan 3 off, two steps "so the pets see it" away from them, 2 s waited there through its charge, 100 -> 11
SIGHT_COMING = True           # a switch for the simulator
SIGHT_NEAR_R = 3
# ...and no 'All Kill' at all when still no pet sees it (all_kill; one hitting us gets 'All Guard Me' instead), not tried
# again for WL_PET_UNSEEN_S (user 2026-12-20 21:5x: "I had to keep manually 'All Guard Me'ing since it keeps all killing
# things the pets can't see"; hunt-20261220-212737-ca6e 21:52:19-21:53:36: 'All Kill' after "still no pet sees" and
# "no tile ... lets them", six hand guards in 7 min)
WL_PET_SIGHT_ONLY = True
WL_PET_UNSEEN_S = 4.0
WL_PETS_FOE_GUARD = True      # --winterlands: one already fighting the pets (Team.on_pets) gets 'All Guard Me', not 'All Kill'
STRIKE_KILL = True            # ...but one an ally fought whose hit on everyone near it reaches us (Team.their_strike: the winter
#                               storm) 'All Kill' at once: called off it the pets are on guard by us and bring it along (live
#                               2026-12-25 12:28:57-12:29:12, hunt-20261225-113638-d3eb, dead). At every such monster, 384
#                               simulated sessions: runs with a Logan death 16 -> 23, points level; not kept
# --winterlands: a monster hitting us is held only with a live pet within this of it (free_threats; ALONE_R 3 for the
# ones coming at us). Live 01:24:47-01:25:15 hunt-20261220-005701-ddc2: a winterlands enforcer carved Logan from 1 off
# for 28 s (bleed 117 of the 290 that killed him) while the pets fought a minion and a worker 2-3 off it: one 'All
# Kill' at it at 01:24:48, the next 23 s later
WL_HELD_R = 1
WL_ROOT_KEEP = True           # --winterlands: back off beyond an awake rooter's reach (the arachnid's web) none of the pets
#                               is on (wl_root_keep; live 2026-12-23 01:03 death)
WL_ROOT_MARGIN = 2            # ...to its reach + this
WL_ROOT_KEEP_REPEAT_S = 4.0   # ...not again within this
ON_US_GUARD = True            # Team.on_us_guard (dungeons): 'All Guard Me' for a monster hitting us with no pet beside it
WL_ON_US_GUARD = True         # ...and in Winterlands for one hitting us from its melee reach (the spacing walks on)
WL_KILL_R = 12                # --winterlands: a target this close gets 'All Kill' at once (Team.fight): the whole pull
#                               range (loop_hunt.WL_PULL_RANGE); at 10 one at 11 went through front's step-in, 5 s
#                               (live 2026-12-19 16:47:03-08); front, front_stop and step_back are off there
# ...and a shy caster (aggro.shy: the wintergrip) our 'All Kill' went at: Logan stays where the cover puts him while the
# pets run at it, no step toward it and no pass-over (Team.kill_wait, up to SPRAY_VIEW_S). Our order wakes it, and an
# awake one was walked up to: the approach left the cover, stopped for "an awake wintergrip would see us" (the target
# itself), passed it over for 60 s and called the pets back. Live 2026-12-23 22:51 to 2026-12-25 00:05, eight Winterlands
# runs: 39 of its 49 pulls, its bolt (22-27) on Logan after most (hunt-20261224-175004-a7d8 finding 1: 8 of 8, 204)
WL_KILL_WAIT = True           # a switch for the simulator
# ...and ordered from outside its shot, before it is awake: an idle shy target is taken from SHY_ORDER_R off
# (HuntLoop.pick_target), and one whose shot reaches us where we stand gets the order after up to SHY_BACK_STEPS back to a
# tile past its reach that sees it, else with a step out of its sight up to SHY_COVER_STEPS off begun with the order
# (Team.shy_back). Its spell begins ~1 s after the order wakes it, 13 off at most, and lands up to 17 off wherever we step
# then (winterlands.json release_r). Live 2026-12-25 (hunt-20261225-190814-f004 finding 3, -123925-8a79 2, -125526-0afa 3,
# -164730-17c5 2): 'All Kill' from 12 off, a bolt of 22-27 3-5 s later, on the covered tile too, in 7 of 11 pulls and 5 of 10,
# 107-331 an hour on Logan. An 'All Kill' is taken at 13-18 tiles (101 of 133 live, sim/world.py _target). Playbook P10, P2
# Off: 48 simulated sessions, the wintergrip on Logan 51 -> 91 an hour; its order called back by an 'All Guard Me' owed from
# the last kill, that fixed (fight, kill_wait): 97 (+23 a run, standard error 6). Why isn't known (docs/SIM.md)
SHY_ORDER = False
SHY_ORDER_R = 16
SHY_BACK_STEPS = 5
SHY_COVER_STEPS = 2
# approach_unsafe: no walk up to a target while a bleed's ticks left (DOT_BUFF_ICONS' end, one every 3 s, this much each:
# the Winterlands shardling's ice shards 26-32, the enforcer's 8-12) would leave us under APPROACH_FLOOR hits. The buff
# carries a timer a tick with its value, so those are counted (dot_ticks) and the 30 only stands in for a buff without
# them: live 2026-12-26 07:34:48-57 (hunt-20261226-072755-35ad) nine seconds held at 100 hits for an enforcer's four of 12
DOT_BUFF_ICONS = frozenset((21,))      # 'Damage Every 3 Seconds' (winterlands.DOT_ICONS, damage_review.DOT_ICONS)
APPROACH_BLEED_TICK = 30
# ...for the patrol with no monster awake within PATROL_BLEED_CLEAR_R the ticks left are this bleed's own as seen (bleed_tick;
# APPROACH_BLEED_TICK until two came) and the heal potions count as for a gift (winterlands.outlives). Live 2026-12-25
# 13:18:16-33 (hunt-20261225-125526-0afa finding 6) 17 s standing on a gift trap's ticks of 17 with nothing within 14,
# 17:14:33-46 and 17:17:21-34 (hunt-20261225-164730-17c5 finding 3) 13 s each on 16-18. Playbook P19, P17
PATROL_BLEED = True           # a switch for the simulator
PATROL_BLEED_CLEAR_R = 14
APPROACH_FLOOR = 40
APPROACH_R = 6                # [INFERENCE] aggro range: a target the pets haven't engaged is approached to this
APPROACH_MOVES = 10
# ...by a way of at most twice its distance + this, else the target is passed over: the first APPROACH_MOVES of a long way
# round lead off the pets to what they can't reach either (playbook P5, P6). Live 2026-12-25 20:01:24
# (hunt-20261225-190814-f004): a mirror ice 12 off, "route 36 steps", 14 off the pets beside a tree spirit, 100 -> 58, 39 s
# lost. 0: off
APPROACH_DETOUR_STEPS = 4
WALK_TO_PET_S = 5.0
# No walk to a hurt pet while we're below --heal-at ourselves (Team.to_pet; P1 our life first, pet deaths don't decide;
# user 2026-12-16): live 2026-12-22 17:04:56 (hunt-20261222-164001-8c07, Winterlands) "to a hurt pet: route 30 steps" at
# 67/100 past an awake winter wolfrider, its volley and shots 67 -> 21, the potion, the walk back to the pets 69 -> 0
TO_PET_HURT_HOLD = True
# to_pet: a route to a hurt pet longer than twice its distance and this is a detour, not walked (live 2026-10-31
# 19:14:53, hunt-20261031-184304-5745: "route 156 steps" for AlaFlambe ~16 off round a combustive zoa's reach; its 18
# moves took Logan to (6861, 2025), farther from the pets than before)
TO_PET_DETOUR_STEPS = 10
# ...nor one that with the channel at its end outlasts the pet at the rate it lost hits over the last PET_RATE_S (Team.
# pet_lasts): live 2026-12-25 02:30:49-55 (hunt-20261225-012423-c37b, Tidal Tomb level 2) 21 steps round the fight, past a
# drowned mariner and a razorfin, for FlUOrencePugh at 13 %, 64 % six seconds before; both pets dead on the way, Logan 3 s after
TO_PET_LASTS = True           # (a switch for the simulator)
# ...two of a zoa's casts and more: they come 5.0-5.6 s apart (live 2026-12-25 15:15:13-31, hunt-20261225-151014-e2c3,
# Tidal Tomb level 3: over 5.0 s the same 21 steps to the giant astral zoa's target were "too late" at :19 with two hits
# in it and walked at :24 with one; the pets vetted first at 10 % and 22 %). 5.0: as before
PET_RATE_S = 10.0
# ...and the walk to a pet losing hits (pet_rate) begins while the walk still fits: its threshold is raised by what the
# pet loses on the way (its planned route, DIP_TILE_S a step), to --pet-heal-at at most (playbook P17, P19). Live the
# same fight: 72 % from 15:15:14 to :19 with 21 steps to go and --standoff-vet-at 70 %, nothing done. (a switch)
TO_PET_AHEAD = True
TO_PET_AHEAD_S = 2.0          # ...and its channel begins on arrival, within this, above --standoff-vet-at too (heal_at)
# The walk to a live pet with a fight on (`calm` off) from this share of hits down, not --pet-heal-at's 95 %, which stays
# for a channel begun where we stand (playbook P8: no rush in till it has lost about 25 %; P19). Live 2026-12-25
# (hunt-20261225-160834-3511) 15 of 44 such walks that ended in a channel were for a pet at 90 % or more, 16:40:20 from
# out of the scourgeon's sight for one at 94 % to where a voidfin then came up. 1.0: as before
TO_PET_WALK_AT = 0.80
# Something on us holds the walk to a hurt pet (to_pet's `busy`), but not a caster or ranged monster HuntLoop.attackers
# only guesses at (in war mode in its reach while a number on us is under 10 s old) with us out of its shot at --heal-at
# or more: live 2026-12-25 18:48:37-47 (hunt-20261225-180559-ba32, Tidal Tomb level 2) one spell, the potion, 100/100 out
# of the mariner's sight 12 off, and no walk for 10 s while four monsters took the pets 7 off 78 -> 38 %; both dead 10 s
# later (playbook P3, P8). (a switch for the simulator)
TO_PET_GUESSED = True
# With no vet tile within the pet's distance + SPACING_R steps, to_pet looks for one as far as it walks at most (2 x the
# distance + TO_PET_DETOUR_STEPS), and the walk's moves go as far, not VIEW_RANGE's 18: pet_too_late judges the time
# (playbook P3, P17). Live 2026-12-26 09:11:24-47 (hunt-20261226-084514-34cc, Tidal Tomb 3) FlUOrencePugh 9 off at 60 %,
# "no tile in the vet supplies' reach of it", the way round a step longer than the 12 looked at: 23 s unvetted, dead;
# 09:39:20-35 (hunt-20261226-093631-e5ea) the same at 62 %, vetted at 26 %. Not a much longer way for a slightly better tile
# (vet_tile `nearest`: 13 steps, not 21 past the razorfin). (a switch for the simulator)
TO_PET_TILE_ROUND = True
REJOIN_DETOUR_STEPS = 10      # rejoin's walk back to the pets: the same bound (2 x the distance + this)
REJOIN_LEVEL_DZ = 10          # rejoin: a pet more than this above or below us is on another level (a bridge): the walk ends on it
FOLLOW_R = 3                  # mount.PET_RANGE: a following pet stays this close
# "All Follow Me" before a recall: how long to wait for the pets to come within FOLLOW_R, by the leave's
# severity. A hostile player: not at all. Our own hits low: no standing wait (the simulator, docs/SIM.md:
# a 3 s wait at ~45 % hits killed us in 8 of 16 runs, a bleed finishing us during the cast) but a fall back
# (FALLBACK_*): run from the attackers while the pets come, as Logan Wolf did at 35 % (21:27:52), since a
# recall without waiting left a pet behind in 12 of 16. Leaving for a pet while we are fine (follow()
# upgrades "attention" to "info" then) and planned leaves: 10 s.
FOLLOW_WAIT_S = {"urgent": 0.0, "attention": 0.0, "info": 10.0}
# follow(): no second 'All Follow Me' while our last pet command is one said this recently and every pet is with us
# (user 2026-11-17: "Why does the runner say 'All Follow Me' twice before leaving through the crimson gate? More than
# once is a waste of time"; walk_in_fought's end and the gate's own follow 1 s apart, a hotkey pause each)
FOLLOW_FRESH_S = 15.0
# A pet hears a command this far, with a margin [INFERENCE: 71 'All Follow Me' with a pet 7+ off in 25 captures to
# 2026-10-24: from 11-13 tiles 9 of 15 were beside us 3 s later, from 15-17 none of 7; live 18:26:51-18:27:28 GraveRobber
# at 17 fought on through three while AlaFlambe at 6 came; the simulator's sim.world.COMMAND_R is 14]
COMMAND_R = 12
# --winterlands: with no live pet within this (the farthest one takes a command, sim.world.COMMAND_R) no 'All Kill' and no
# pull: back to them first (Team.heard). Live 2026-12-26 07:25:52-07:26:19 (hunt-20261226-071931-1884): the step out of a
# black ice's cone left the pets 23 off at it; four 'All Kill's got no cursor, 2 s each, the walk toward the next target
# took Logan alone to an arctic arachnid 6 off, its web and bites 100 -> 0. 0: off
WL_UNHEARD_R = 14
# rejoin: the pet walked back to stands on the tile it stood on at our last walk back, this recently, within COMMAND_R,
# no fight of ours there (HuntLoop.pets_busy): 'All Follow Me' instead of another walk (live 2026-10-24 21:40:56-21:41:30
# the three pets stood locked in war mode on a reanimated daemon on another player's beetle, 9-10 off it with no attack;
# 'All Guard Me' doesn't call them off; seven walks back in 34 s between the patrol and the reposition)
STUCK_REJOIN_S = 30.0
STUCK_FOLLOW_S = 10.0         # ...then no walk back while they come, and 'All Guard Me' once with us or after this long
# rejoin, by what the pet did while we left it (pet_look; playbook P0, P19). Beyond COMMAND_R on a tile it hasn't moved off
# for PET_STAND_S: one walk back, 'All Follow Me' on arrival, no patrol till it moves (stuck_wait); the rule above asks for
# COMMAND_R before the walk and --winterlands stops the patrol only at 13. Coming (a step nearer us within PET_WAIT_S), no
# awake monster near: we wait where we stand till it is within loop_hunt.WALK_IN_LAG_R or has come no nearer for
# PET_WAIT_S; a mounted Logan goes no faster than they do by it. Live 2026-12-25 17:52:13-48 (hunt-20261225-164730-17c5):
# ScarletUOhansson on (6701, 238), Logan 15 times to and fro between (6688, 238) and (6697, 238); 19:32:32-44
# (hunt-20261225-190814-f004, on a reindeer): 6-9 steps back to pets on their way, 130 stops, 7 % of the run
PET_LAG_LOOK = True           # a switch for the simulator
PET_STAND_S = 1.0
PET_WAIT_S = 1.5
PET_WAIT_CLEAR_R = 8          # ...no wait with a monster in war mode this near
LOCKED_S = 8.0               # a pet locked on a monster a floor above or below it this long on one tile: 'All Follow Me' (unlock)
# A monster beside us that no live pet reaches (a floor above or below them all) with a pet within TO_FLOOR_R on another
# floor than ours: onto that pet's floor beside it, the monster after us (to_floor; simulator, Ossuary level 3's two-layer
# room at x 5619-5638, y 1116-1141, z 0 and 20: in the corridor deaths' last 30 s a monster stood beside Logan with no pet
# on its floor 247 of the 346 s it did, the pets 1-2 tiles off under or over it)
TO_FLOOR_R = 8
TO_FLOOR_S = 4.0              # ...not again sooner (a walk the monster cut short, a route refused)
# ...by a route of at most 2 x the pet's distance + this: the way between the floors is a ramp or stairs round (level
# 3's room: (5623, 1135) south, (5619, 1115-1110) north; the rejoin's REJOIN_DETOUR_STEPS refused 96 of a batch's 153
# walks, "no route within 12-16 steps")
TO_FLOOR_DETOUR_STEPS = 24
FALLBACK_R = 4                # run until this far from every attacker...
FALLBACK_MOVES = 10           # ...at most this many steps...
FALLBACK_S = 4.0              # ...or this long, stopping as soon as every pet is within FOLLOW_R
PET_MISSING_S = 30.0
RETREAT_R = 7
RETREAT_REPEAT_S = 15.0
RETREAT_DRY = False           # Team.retreat_from with no heal potion ready: farther (off: docs/SIM.md "The Ossuary:
#                              four run-review rules (2026-12-16)")
RETREAT_DRY_X = 2             # ...from one in war mode this far past its melee reach (P2: a number from 2-3 off)
RETREAT_PACK = 7              # the retreat off the rest of the awake pack too (playbook P7, P9, P12; run review
#                              hunt-20261220-184514-4214 finding 1): its tile this many off every other monster in war
#                              mode, reached with no step within a tile of its swing (0: the attackers on us alone).
#                              4: the 18:52:12 layout still went round the pack to its far side, 8 of 16 seeds dead, as
#                              with 0; 7: back down the cleared hall, 0 (docs/SIM.md "Time Dungeon: the retreat through
#                              the apostate pack (nightly 2026-12-24)")
# Pets wiped twice at one group (playbook P9, P26; run review hunt-20261218-234847-ee7b finding 2): no dip into that
# group's reach for a channel's finish till the pets are healed (Team.wiped, no_dip_end). Live 2026-12-19 on Tidal Tomb
# level 3 at a greater frenzyfin + giant combustive zoa pair FlUOrencePugh died 4 times in 30 s at 00:52 while Logan
# dipped into the zoa's reach ("2 into an area hit's reach") for every channel's finish: about 140 on him in three
# minutes. The pets fight on, on guard: a dead pet's ghost comes back to us by itself and a channel raises it here, the
# live one keeps cycling back into the fight (user 2026-12-20, knowledge #17409). Until 2026-12-20 this was a regroup,
# 'All Follow Me' and a walk 12+ off the group: live 12:20:55-12:21:21 (hunt-20261220-115911-f669, Tidal Tomb level 3)
# five of them in 26 s at a giant toxic zoa and a greater voidfin, each ended within 3 s by the zoa's shot on Logan,
# each 'All Guard Me' after it sending a half-healed pet back to die, and the pets still on follow when a greater
# frenzyfin walked in at 12:21:33 and took Logan to 1 hit (docs/NOTES.md "Tidal Tomb level 3: 1 hit with the pets on
# follow").
NO_DIP_WIPED = True           # the rule (a switch for the simulator)
WIPE_WINDOW_S = 60.0          # a second pet death at the same group this soon after the first starts it...
WIPE_GROUP_R = 10             # ...the group: the monsters in war mode this close to the dead pet (the zoas cast from range)
NO_DIP_MAX_S = 45.0           # dips again after this long whatever the pets' hits
# ...and the visit left (Team.leave_reason) while LEAVE_WIPED_N or more of that group are still awake: a fight the team
# is losing (playbook P9, P26). Live 2026-12-20 Time Dungeon level 1, Clicquot and Borealish: 18:22:47 wiped twice at
# three greater earth elementals, Logan dead at 18:23:29; 18:44:13 wiped twice at an apostate captain, soldier and two
# mages, dead at 18:44:25 (docs/NOTES.md "Time Dungeon: dead with a greater earth elemental on him")
LEAVE_WIPED = True
LEAVE_WIPED_N = 2
# ...but first a fall back to safer ground and a regroup there (Team.wipe_fallback; user 2026-12-22, after the 11:22 leave
# on Tidal Tomb level 3 ran 220 steps past the level's monsters with FlUOrencePugh left behind: "the more sane thing to
# do in that situation would have been to fall back somewhere safer and regroup (res/heal the pets) before continuing
# on"): to no_pet_tile's tile NO_PET_R off each of the group still awake (our trail first), the pets on 'All Follow
# Me', then the vet supplies raise and heal them there for up to WIPE_FALLBACK_HOLD_S while nothing comes; then the hunt
# goes on there, the pets on guard, no dip into the group's reach till they are healed (no_dip). Not a leave (user
# 2026-12-23, after a 23:37 Tidal Tomb 3 leave: "I thought we fixed it so the runner didn't try to leave the entire
# dungeon just because pets died a couple of times, it was supposed to just regroup somewhere safe if possible and keep
# ressing the pets and sending them to fight mobs via 'All Guard Me'"). The group following us there with a pet up again:
# the pets on guard and the fight goes on there (regroup_over). With none up: another fall back (wipe_fallback_due); the
# leave (LEAVE_WIPED) only once WIPE_FALLBACK_LEGS of them were followed so, still no pet up. Until 2026-12-24 a pet up
# made no difference: live 14:28:18-23 (hunt-20261224-141006-5bb5, Tidal Tomb 3) both pets raised at 14:28:19, a giant
# kelpdweller 9 off ended three regroups in 4 s, 'All Follow Me' over each, then the leave 133 steps past the level's
# monsters (user: "it successfully falls back from a fight and gets the pets ressed, and then runs out past every mob")
WIPE_FALLBACK = True
WIPE_FALLBACK_HOLD_S = 45.0
WIPE_FALLBACK_LEGS = 3
TRAIL_N = 400                 # our last tiles walked (Team.trail): the ground cleared behind us (no_pet_tile)
TRAIL_NEAR = 1                # a tile this close to one of them is on it
# No live pet and a melee monster coming on (playbook P7, P9, P12, P26: alone, a tamer doesn't trade blows). Live
# 2026-12-19 21:15:06-16.70 on Tidal Tomb level 2 (hunt-20261219-203304-a3c8, docs/NOTES.md "Tidal Tomb: dead on level 2
# with both pets down"): both pets dead at a combustive zoa and two voidfins, the ghosts not raised under attack, and the
# stand-off's 4-6 step walks kept Logan 1-3 off the voidfins: their strikes as they came up (-17, -26, -20) and their
# spins (-20, -19), 100 -> 0 in 5 s. A player peaces it and gets out of its reach first: 12+ off, the cleared ground first
# (Team.no_pet_tile), or through the moongate or the walk's next teleporter when nearer; raises the pets there; leaves
# when it keeps coming (Team.no_pet_flee). On since 2026-12-19 (docs/SIM.md "... dead with both pets down").
NO_PET_FLEE = True            # the rule (a switch for the simulator)
NO_PET_X = 2                  # one in war mode this far past its reach (its swing, or the area hit round it: AREA_R)
NO_PET_R = 12                 # ...the walk: to a tile this far from each of them (the zoas' scorch reaches 12)
NO_PET_LEGS = 3               # ...this many walks off it with no pet raised between, then the leave (leave_reason)
NO_PET_EXIT_STEPS = 12        # a --leave-gate moongate or the walk in's next teleporter this near and nearer: by it
NO_PET_REPEAT_S = 1.0         # ...a walk no sooner than this after the last
NO_PET_PEACE = True           # ...Peacemaking on the nearest first (P26), once a walk
# ...and with the pets alive but none within a command's hearing (PET_AWAY_R) for PET_AWAY_S: Peacemaking on what is on
# Logan, then to them when the way there is clear of it, else out of its reach (Team.away_flee; playbook P7, P26). Not in
# Winterlands (Team.heard). Live 2026-12-26 07:26:12-19 (hunt-20261226-071931-1884, run review finding 2) both pets fought
# 23 tiles off, out of view, no pet was dead so no rule fired, and the monster that woke on him took 100 -> 0 in 5 s with
# no skill tried and no step made. PET_AWAY_S: a pet trailing on a walk or through a teleporter is back by then.
# Off: 192 runs of Tidal Tomb 3 never had it fire (docs/NIGHTLY_TODO.md reviews-20261226-morning), so nothing shows its worth
PET_AWAY = False
PET_AWAY_R = 14               # sim.world.COMMAND_R, the farthest a pet takes a command (WL_UNHEARD_R)
PET_AWAY_S = 3.0
PET_AWAY_NEARER = 4           # the walk to them ends in COMMAND_R of one in view, by its last tile, or at least this much nearer
# ...and the pack that killed them is counted whatever its war flag says now (Team.no_pet_near; P6, P7, P12): every monster
# seen in war mode this lately is awake to the walk, and no step of it goes nearer a monster in the reach it would come at
# us or shoot us from than we stand now, nor into an idle one's sight; no tile NO_PET_R off on this side of them: the
# farthest there is; a pet raised ends the walk. Live 2026-12-25 18:48:59 (hunt-20261225-180559-ba32, Tidal Tomb level 2):
# the drowned mariner and the soulcatcher had just gone idle, "out of its reach to (6854, 2079), 12+ off, out of every
# awake monster's reach" was 27 steps past both and a biolumen shellpod with the just-raised pets behind him: 140 on Logan
# and two more pet deaths in 30 s. 0: only those in war mode now, the melee ones' reach alone kept (as before)
NO_PET_FOUGHT_S = 30.0
NO_PET_GAIN = 2               # ...the farthest tile on this side is walked to only this much farther off them than here
NO_PET_SLACK = 2              # ...no such way: one of NO_PET_R steps at most that comes this much nearer them on it, beside none
#                               (18:48:59: the way back to the landing went round a wall end 2 off the frenzyfin, 4 off then)
FLEE_STEPS = 16              # Team.flee: a tile out of an awake pontiff's sight within this many steps
FLEE_REPEAT_S = 2.0          # ...looked for again this often while it sees one of us
POISON_S = 10.0               # "*looks violently ill*" over a pet: poisoned for this long (vet supplies cure)
OWN_PETS_KEY = "own_pets"     # memory-store meta: {character: [{serial, name}], ...}
LOOK_MAX = 6                  # setup: untagged mobiles beside us single-clicked for their pet line, at most
LOOK_WAIT_S = 2.0             # and how long their lines may take (a click label came in 0.04-0.06 s live)
FOUGHT_S = 60.0              # a mob the pets fought that dies within this is our kill (its corpse looted)
# Monsters with an area Charge (knowledge #14625: it teleports up to 12 tiles next to its target and hits
# up to 3 within 1 tile; live 21:21:14 a nightstalker's Charge hit the gravebug -37 and Logan -42 at once).
# More are learnt from a "*charges*" over a creature.
CHARGERS = {"nightstalker", "reanimated knight",   # the knight: '*charges*' 3 times live, once -32 on Logan (20261014_173858)
            # Inferno's (data/sim/inferno.json `specials`, from captures 20261214_162905 and 20261215_170803)
            "bullvore", "searing bullvore", "firestorm", "hellhound", "embear", "infernal knight",
            # Aegis Keep's (data/sim/aegis.json: onto its target's tile 0.50 s after '*charges*', know #17333)
            "aegis bloodrider"}
TEXT_CHARGES = "*charges*"
CHARGE_SAFE_R = 3             # tiles from a charger and from a pet beside it: clear of where its Charge lands
# Other monsters whose hit lands on everyone near them: tiles to keep from them and the pet beside them.
# Apparition (live 20261015_090607 and _115604, test shard): its hit lands on everyone within 2 of it at once
# (action 6, ~8.8 s apart): Logan -46/-47/-48 at 0-1 and -39 at 2 (12:02:06, with the gravebug -37), the
# pets -36/-38; none on a pet at 3-5. Stand 3 off.
# Reanimated daemon (20261014_221341): its bone burst hit Logan at 5 tiles (-39/-49) and both pets (94-107).
# Since 2026-10-26 (docs/NOTES.md "How the user plays the casters and purgers"): the corpse purger's barrage lands on
# the ground round its target's tile (spread 2; 933 volleys: 38-45 % hit 0-1 from the centre, 5-16 % at 2+) and its
# disease stacks; the master reanimator's chain lightning jumps from its target to everyone near, through walls (user)
# [INFERENCE: the 3]. Their zone is round them and the pet beside them (area_zone), as the daemon's.
# Oozing noughtilus (Tidal Tomb, capture 20261024_102346): its Ooze Aura, 4 bursts 0.3 s apart on everyone within 2
# of it every 7-12 s (Logan 4-7 each, twice its greater poison); user 2026-10-26: "We should not stand next to oozing
# noughtiluses, they do AOE poison bursts". Stand 3 off, as from the apparition.
# Since 2026-10-28 every area hitter is treated alike (user: "we should treat all these 'area hitters' the same and
# avoid standing in their range"): to the hand-set ones below, every type whose hit lands on everyone within `radius`
# of itself in the simulator's scenarios (the measured specials: burst, ooze, wail, bleed_area; not one centred on its
# target) adds radius + 1: the fins' spins (2: razorfin, voidfin, frenzyfin, greater
# razorfin and frenzyfin), the colossal scourgeon's sweep (2), the tidal sea serpent's burst (3), the buccaneer's bleed
# (5 since 2026-12-19: live 15:10:05 its hook bled Logan 5 off, hunt-20261219-144506-d5fc; 1 before, a guess), the
# corpsebride's wail (2), the bound soul's bleed (1) and, since 2026-11-07, the mummy's curse (1: a 6-tick
# disease on everyone within 1 of it, live level 2 2026-11-06). (The Ossuary's deathbringer's rain of death was here
# until 2026-12-16 at radius 4, then 5: it lands round its target, TARGET_EMOTES and TARGET_AREA below.) A hit
# reaching beyond AREA_MAX_R (the phantasm's lament 12, the spectral terror's 11) can't be stood out of in a fight: the
# caster rules keep us from those. Since 2026-10-28 22:53 (Logan dead on Tidal Tomb level 1
# beside both, docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out") also a hit on everyone within `radius` of its
# target beside it or of where it comes up on its target's tile, as the zone is round it and the pet beside it (the
# one it fights): the lowtide scavenger's large swing (radius 1: 306 of 314 of us within 1 of the tile it faces hit, 0
# of 137 elsewhere within 3) and the dungeon-nest crab's Dig (an on_blink burst, radius 1: 316 of 317 within 1 of where
# it came up, 4 of 48 at 2), both 2; the apparition's blink 3, as its hand value.
AREA_MAX_R = 5
_AREA_HAND = {"apparition": 3, "reanimated daemon": 6, "corpse purger": 3, "master reanimator": 3, "oozing noughtilus": 3}


def _area_r() -> dict:
    out = dict(_AREA_HAND)
    for sc in aggro.scenarios():
        specials = sc.get("specials") or {}
        for kind, sps in specials.items():
            for sp in sps if isinstance(sps, list) else ():
                r = sp.get("radius")
                if (sp["kind"] in ("burst", "ooze", "wail", "bleed_area") and sp.get("center") != "target"
                        or sp["kind"] == "large_swing") and r is not None and r <= AREA_MAX_R:
                    # `keep_r`: farther than a tile past it where the live walks end nearer than they mean to (the winter storm)
                    out[kind] = max(out.get(kind, 0), r + 1, sp.get("keep_r", 0))
    return out


def _divers() -> dict:
    """{creature type: tiles from where it went under that it comes up and strikes within} (the scenarios' `dive`
    specials, the voidfins': it swims up to `travel_r` and strikes from `strike_r`)."""
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if sp["kind"] == "dive":
                    out[kind] = max(out.get(kind, 0), sp.get("travel_r", 7) + sp.get("strike_r", 2))
    return out


# A diver that put a number on Logan is under: it comes up at him again in ~3 s (playbook P1, P3). For DIVER_UNDER_S from
# its dive no step in for a channel's finish (dip) and no walk to a pet that ends within its swim and strike (DIVERS: 9) of
# the tile it went under on, and a walk off it over ground no nearer any monster's reach or sight (Team.diver_off). Live
# 2026-12-25 16:40:22-27 (hunt-20261225-160834-3511, Tidal Tomb level 2): a voidfin came up 2 off him, -50, its spin -28,
# under at (6907, 2056); 1.8 s later "dip: (6908, 2055)" at 57 hits for a pet at 81 %, 1 off that tile; up again, -28: 29
# left. Only on its own strike on Logan (two wider tries did worse: docs/NOTES.md "Tidal Tomb level 2: dead to an unseen
# voidfin")
DIVER_STRUCK = True           # a switch for the simulator
DIVERS = _divers()
DIVER_HIT = 16                # a number this big on Logan with one this near is its strike or spin (17-50, 19-41)
DIVER_HIT_R = 3               # ...2, and a step of ours
DIVER_HIT_S = 8.0             # ...it dives at most this long after it (its spin comes 3-6 s after its strike, the dive with it)
DIVER_UNDER_S = 5.0           # under 2.7-3.1 s, a third of the times up to 5
DIVER_STEPS = 12              # the walk off it: at most this far
# Peacemaking before Discordance at the target when we stand in the reach of its hit round itself and the stand-off has no
# way out of it (stand_off's "staying"; Team.bard_target; playbook P1, P12). Live 2026-12-25 15:11:08-13
# (hunt-20261225-151014-e2c3, and -35 on the same tile in hunt-20261218-234847-ee7b): Tidal Tomb level 2's arrival, eight
# tiles all within 2 of a razorfin at (6835, 2081) in the pocket's mouth: Discordance at :10, its spin at :13.4, 62 with
# the bleed. A pacified fin doesn't spin: 0 spins in 639 s of 110 Peacemakings (capture 20261224_105200; one each 7.7 s
# else); its Barding Break came after 0.1-19 s (n=41, median 2.7), the next spin 0.4-9 s after that (median 1.6)
PINNED_PEACE = True           # a switch for the simulator
PINNED_S = 2.0                # ...the stand-off's "staying" this recent
AREA_R = _area_r()


def _area_hits() -> tuple:
    """(creature type -> tiles its hit round itself reaches: AREA_R's scenarios without the keep; the types whose such hit
    goes on while pacified, `while_calm`)."""
    reach, calm = {}, set()
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                r = sp.get("radius")
                if sp["kind"] in ("burst", "ooze", "wail", "bleed_area") and sp.get("center") != "target" \
                        and r is not None and r <= AREA_MAX_R:
                    reach[kind] = max(reach.get(kind, 0), r)
                    if sp.get("while_calm"):
                        calm.add(kind)
    return reach, frozenset(calm)


AREA_HIT_R, CALM_HITS = _area_hits()
# A type of CALM_HITS (the winter storm, the rage daemon, the sanguine effigy) keeps its zone while our song holds it, or for
# CALM_ZONE_S after its war flag went (Team.still_hits: area_zone, zone_hitters, strikes_us, the patrol's danger zones), and
# the pets on such a pacified one aren't sent off it to clear a loot walk (loot_past): Peacemaking takes the flag, not the
# hit. Live 2026-12-25 12:51:22-29 (hunt-20261225-123925-8a79 finding 3) a winter storm pacified, the pets sent at a worker
# 12 off, the loot walk 3 off the storm, "out of the area hits' reach": -12, -10, -11, -8. Playbook P2, P3
CALM_ZONE = True              # a switch for the simulator
CALM_ZONE_S = 5.0
# ...and every other type's area hit, round itself or round its target, for aggro.WAR_HOLD_S after its flag went (Team.awake;
# playbook P1, P2): the flag drops between casts (docs/NOTES.md "Tidal Tomb: ..., the zone held through a dropped flag").
# Live 2026-12-27 20:14:14 (hunt-20261227-195643-72a9) a giant astral zoa's was off for 0.4 s as the cover from its shot
# was planned: "to (7170, 2186), 7 steps, out of its shot", 2 off the pets it burst 2 s later, -43. A switch for the simulator
ZONE_WAR_HOLD = True
# ...and Peacemaking goes at another monster on the pets before one of CALM_HITS (bard_target): run review
# hunt-20261225-125526-0afa finding 5, 18 of 32 tries at winter storms, which went on striking (13:21:27). Playbook P20
CALM_HITS_LAST = True         # a switch for the simulator
# stand_off's stay to heal a pet in an area hit's reach wider than --vet-range (keep 6, the supplies 5) holds outside the hit
# itself (AREA_HIT_R) or for a pet under TO_PET_CASTER_AT: struck where we stand for one at 75 % or more we step off, mid-
# channel too, to a tile in the supplies' reach out of the hit, else out of its zone. Live 2026-12-25 13:20:21-27
# (hunt-20261225-125526-0afa finding 1) the storm shifted from 5 to 4 off Logan's channel for a pet at 93 %: -13, -13, -18,
# -14; 13:07:55-13:08:01 the same at 94 %: -15, -11, -10. Playbook P3, P8
STAY_STRUCK = True            # a switch for the simulator
# The far ring of such a hit (a special's `far_r` hit at `far_chance` AREA_FAR_MIN or more): round the monster's own
# tile, far_r + 1 (area_zone; its pets' tiles keep AREA_R, so the spacing still finds a tile in vet range). The
# corpsebride's wail: 47 of 61 of us at 3-4 tiles hit (mausoleum.json), 5. Live 2026-10-31 11:23:30.74 and :39.05 its wail
# hit Logan from 4 tiles both times (-21, -21), standing 3+ off it as AREA_R had it (docs/NOTES.md "Maus 3 near-deaths").
AREA_FAR_MIN = 0.5


def _area_far() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                far = sp.get("far_r")
                if kind in AREA_R and far is not None and far + 1 <= AREA_MAX_R \
                        and (sp.get("far_chance") or 0.0) >= AREA_FAR_MIN:
                    out[kind] = max(out.get(kind, 0), far + 1, AREA_R[kind])
    return out


AREA_FAR = _area_far()
# A hit on its target, one of us up to `reach` off, and on everyone within `radius` of that one (a scenario `burst` with
# `center` "target" and a radius): the astral zoas' spell and the combustive zoas' scorch. Its reach is round the pet it
# targets, not round itself, and its sight of us doesn't matter (docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-29
# 12:36"): the scorch landed on a pet of ours 89 of 89 times, 1-12 tiles from the zoa, and hit 157 of 168 of us within 3
# of that pet, 0 of 181 at 4+. Live 2026-10-29 12:36:47-55 Logan stood 8 from a combustive zoa, out of its sight ("out of
# its shot", the caster rule), 3 from the pets it fought 10 off: two scorches (-44, -45) and its lightning, dead. So each
# live pet within `reach` of one in war mode is an area zone of `radius` + 1 (area_zone): the stand-off keeps us off it.
# Since 2026-10-29 evening (docs/NOTES.md "Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the shooters'
# hits") also a ranged attack landing on everyone within `area_r` of its victim (a scenario `ranged_observed` entry): the
# drowned mariner's shot and the soulcatcher's spell on everyone within 1 of their target (159 of 161 and 98 of 106 of us
# there hit, 0 of 132 and 0 of 242 at 2+), 2 off the pets within 11 of them. Only a hit coming at least every
# TARGET_AREA_EVERY_S: the zoas' lightning (on everyone within 4 of its target, one every 22-87 s) widened their zones
# to 5 in the simulator and cost more than it saved (level 2, 144 runs: runs with a death 24 -> 33, pet deaths 223 ->
# 271, docs/SIM.md "Tidal Tomb: the zoas' lightning, ...").
# A special that says `"area_keep": true` is in it whatever its period: Cavernam's silicite's Silica Shards (every 15.9 s,
# three crashes within 2 of its target, each a 5-tick bleed) killed Logan in every simulator death on level 3 (6 and 3
# of 96, 2026-12-16), live he was hit 4 of 4 crashes 1 off the pets and spared 12 of 12 at 3-4 (docs/NOTES.md
# "Cavernam: the silicite's shards (2026-12-17)").
TARGET_AREA_EVERY_S = 15.0


def _target_area(far: bool = False) -> dict:
    out = {}

    def add(kind, reach, radius):
        old = out.get(kind, (0, 0))
        out[kind] = (max(old[0], reach), max(old[1], radius + 1))
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                # not one that lands on Logan whatever it fights (`target` "player": the greater air elemental's
                # storm): no pet's tile names where it lands (PLAYER_AREA)
                if sp["kind"] == "burst" and sp.get("center") == "target" and (sp.get("radius") or 0) >= 1 \
                        and sp.get("target") != "player" \
                        and (far or sp.get("every_s", 0.0) <= TARGET_AREA_EVERY_S or sp.get("area_keep")):
                    add(kind, sp["reach"], sp["radius"])
        for kind, ro in (sc.get("ranged_observed") or {}).items():
            # its period on us: a cast lands on us `land_p` of the time (the crag daemon's spells every 3.5 s, 0.12 of
            # them at us: one every ~29 s, not a TARGET_AREA hit; cavernam.json `ranged_observed."crag daemon"`)
            if (ro.get("area_r") or 0) >= 1 \
                    and (far or ro.get("every_s", 0.0) / (ro.get("land_p") or 1.0) <= TARGET_AREA_EVERY_S):
                add(kind, ro["range"], ro["area_r"])
    return out


TARGET_AREA = _target_area()   # {kind: (reach, tiles to keep from each pet within that reach of it)}
# A hit round itself too wide to stand out of and vet from (beyond AREA_MAX_R and --vet-range) that comes on a clock with
# its cue at the hit (a special with `"clock_keep": true`): Aegis Keep's blood curdler, '*bloodcurdle*' and its numbers in
# one packet on every one of ours within 12 of it, every 7.53-7.79 s (docs/NOTES.md "Aegis Keep: levels 1-4 by hand";
# know #17347): 12 of Logan's 12 hits from it at 3-12, a third of his damage on level 4. Playbook P2, P8, P17: stand where
# it can't reach and play its clock. While one is awake its tile is a zone of radius + 1 (target_zone: the stand-off, the
# bard step and the reposition keep out of it; the dip's zone, dip_zone), no walk to a hurt pet in it (to_pet), and the vet
# channel for a pet in it is begun only within CLOCK_BEGIN_S after a scream, from out of its reach too (vet_needed,
# clock_hold), so the dip's step in for the finish and the walk back out fall in the 7.5 s before the next (dip). A switch
# for the simulator, **off**: Aegis Keep level 4, 32 runs seed 17, `--vet-range 5` (docs/SIM.md "Aegis Keep: the
# curdler's clock"): on, 17 runs with a Logan death, 212k banked an hour, the scream on Logan 2,413 an hour; off, 15,
# 249k, 2,386. In the level's corridors no tile 13 off is within the stand-off's reach most of the time, so it walks him
# about without keeping him out, and the vet holds cost the pets. test_sim `test_aegis_curdler_keep` (the rule on: in
# open floor it does keep him out).
CLOCK_KEEP = False
CLOCK_BEGIN_S = 0.5
# Kinds the clock rule keeps on for whatever CLOCK_KEEP says: the Winterlands hoary wyrm's winter storm, '*creates
# winter storm*' then 8 ticks 0.25 s apart from 1.3-1.8 s on every one of ours within 10+ of it (live 2026-12-20
# 15:13-15:14, hunt-20261220-151301-872e: 30 ticks, 583 on Logan at 4-10, 8-12 a tick, ~85 a storm of his 100; know
# #17355 on Hard), in the open east-tip nests where a tile out of its reach is always near (user: "Logan is standing
# too close to the hoary wyrm's storm ability"). Its channel window opens when the storm is over (a special's
# `clock_after_s`), not at the cue.
CLOCK_KEEP_KINDS = frozenset({"hoary wyrm"})
# ...the channel from out of its reach only where the server begins one (Team.can_begin): with us DIP_BEGIN_SHORT hits short
# or a hurt pet in the supplies' reach. With Logan whole and every hurt pet farther it answers "You or your nearby followers
# do not require healing." (docs/NOTES.md "Vet channels and steps": 105 of 108), and the window went by with the supplies
# not tried again for VET_IDLE_S
CLOCK_CAN_BEGIN = True        # a switch for the simulator


def _clock_area() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if sp.get("clock_keep") and sp["kind"] == "burst" and sp.get("center") != "target":
                    out[kind] = (sp["radius"] + 1, sp.get("text"), sp["every_s"], sp.get("clock_after_s", 0.0))
    return out


CLOCK_AREA = _clock_area()     # {kind: (tiles to keep from it, its cue emote, its period, its window's start after it)}
# A hit on Logan whatever it fights and on each of ours within `radius` of him (a scenario `burst`, `center` "target",
# `target` "player", a radius): Time Dungeon's greater air elemental's storm, a fireball at Logan and one at each of ours
# within 4 of him at once (7 of 7 live, Bussin 8 off him and 3 off it spared: know "greater air elemental: storm").
# While an awake one has us within its reach, each live pet is an area zone of radius + 1 (target_zone): the pets kept
# out of what lands round us (playbook P8). Not as a TARGET_AREA entry (its keep off the pets in its reach whoever it
# fights, the step-in's apart, the patrol's eye): that cost value (docs/SIM.md "Time Dungeon", "The air elemental's
# storm (2026-12-18)": seed 17, 48 runs, 15 runs with a Logan death, 116,612 an hour against 16 and 119,498 without).
# This: seeds 17 and 117, 96 runs, 33 runs with a Logan death against 38, 118,640 an hour against 112,492, on Logan
# 1,438 an hour against 1,456; the air elemental in the last 15 s of 3 deaths against 11. test_sim
# `test_time_storm_keep`. A switch for the simulator.
PLAYER_AREA_ON = True
PLAYER_AREA = {kind: (sp["reach"], sp["radius"] + 1) for sc in aggro.scenarios()
               for kind, sps in (sc.get("specials") or {}).items() for sp in (sps if isinstance(sps, list) else ())
               if sp["kind"] == "burst" and sp.get("center") == "target" and sp.get("target") == "player"
               and (sp.get("radius") or 0) >= 1}
# Another player's monster with a target-centred area hit (TARGET_AREA_FAR, every cadence): the one it fights and its own
# tile are zones of its radius + 1 while it fights them (Team.target_zone; playbook P16)
THEIRS_KEEP = True            # a switch for the simulator
# ...and no keep round our pets for it (target_zone's TARGET_AREA part) while it does nothing to us: no pet of ours fights
# it, it isn't on us, and no shot of its went at one of ours within RANGED_S (Team.theirs_alone; playbook P16, P0). Live
# 2026-12-26 07:53:42-46 (hunt-20261226-075135-c3cb, run review finding 2) a combustive zoa 6 off a blue player it fought,
# 12 off our pets: "an area hit's reach came over the tile we'd loot from" 3 tiles short of a corpse, and three steps off
# our own pets, who follow, took Logan 15 off it. A switch for the simulator.
THEIRS_PETS_FREE = True
# An awake melee monster in another player's fight is a zone of its keep (melee_zone's: its reach + MELEE_MARGIN) that the
# walks swing round for a few steps (Mover.aside, set by pull_check; theirs_aside; playbook P2, P16: past their fight, not
# through what their monster hits). Live 2026-12-27 20:09:37-40 (hunt-20261227-195643-72a9, Tidal Tomb level 2) the walk on
# went between a frenzyfin a blue player fought and a razorfin his vampire fought, 1 off both: the razorfin's spin -22 and
# 50 of bleed. A switch for the simulator
THEIRS_ASIDE = True
# A hit centred on its target with no radius (a scenario `burst`, `center` "target", `radius` 0, a number on Logan) still
# lands on everyone on its target's own tile (the simulator's World._burst: within 0 of it), and a pet on guard that
# casts from where it stands fights from our tile or one beside it. Simulator, Ossuary level 3 (seed 3109 of block
# 3101, 00:10:36.7-38.9): two hierarchs 10 and 11 off channelled their ancient fire at AlaFlambe on Logan's tile, 12
# ticks of 9-16 on him in 2.2 s, 100 -> 0 through a potion (the death's readout: `bystander_15s` 136 of 136). Live the
# channel's numbers on a second victim came "beside the first" (ossuary.json `specials.hierarch`; Logan's two, 13 and 12,
# among them [INFERENCE]). So each live pet within the reach of an awake one is a zone of 1, its own tile (target_zone):
# the stand-off steps off it. Only a hit cast from TARGET_TILE_MIN_REACH or farther: a melee special's target is the
# tank, which the spacing keeps us SPACING_R off already. Batches of 160 (docs/SIM.md "The Ossuary: level 3 against
# Maus 3"): seed blocks 2001-2701 22 runs with a death without it, 14 with; blocks 3001-3701 (under GATE_FOUGHT_S 1800)
# 15 and 17: a batch's spread is ~4. test_sim `test_target_tile`.
# A bleed with no number of its own counts (2026-12-18): Cavernam's winterweed's '*plants winter seeds*', a 5-tick
# bleed on each of ours on its target's tile at the emote that follows them off it (live 2026-12-17 16:30:59, Logan on
# the pets' tile 4 off it: 63; 114 of 116 of ours on that tile bled, Logan 0 of 46 1 off it). Off the pets' tile while
# an awake one has them in its reach 10 (docs/SIM.md "Cavernam: the winterweed's winter seeds (nightly 2026-12-18)";
# test_sim `test_cavernam_winter_seeds`).
TARGET_TILE_ON = True         # a switch for the simulator
TARGET_TILE_MIN_REACH = 2


def _target_tile() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if sp["kind"] == "burst" and sp.get("center") == "target" and not sp.get("radius") \
                        and (sp.get("damage_player") is not None or sp.get("bleed")) \
                        and sp.get("reach", 0) >= TARGET_TILE_MIN_REACH:
                    out[kind] = max(out.get(kind, 0), sp["reach"])
    return out


TARGET_TILE = _target_tile()   # {kind: reach}: types not in TARGET_AREA whose hit lands on its target's tile alone
# A hit announced by an emote that lands, a moment later, on its target (one of us up to `reach` off) and on everyone
# within `radius` of that one (a scenario `burst`: `center` "target", a radius, a '*...*' `text`, a delay, a number or a
# disease on us): the anubite's '*exhales*' (radius 1) and the ossuarian firebrand's '*ignites*' (a bomb, radius 2;
# docs/NOTES.md "The Ossuary: the anubite's blight, the firebrand's bomb, the pyromancer's fire (2026-12-15)": 0.59 s
# beside it to 1.41 s from 10, 0.5 s + 0.08 s a tile; of ours within 2 of where it burst 27 of 32 hit, at 3+ 0 of 16).
# Its target can't be told at the emote, and it is a pet most often: from the emote till the hit is past (window: the
# delay, the flight from its reach, TARGET_EMOTE_MARGIN_S) each live pet within its reach is an area zone of radius + 1
# (target_emote_tiles; area_zone), and the stand-off steps off them at once as for an apparition's '*phases*'.
# The ossuarian deathbringer's '*begins rain of death*' too (radius 2, 2.25 s; user 2026-12-16: "For sure rain of death
# lands on its target, not at the deathbringer"; docs/NOTES.md "The Ossuary: the deathbringer's rain of death lands on
# its target (2026-12-16)": 40 rains in 15 captures, on a pet of ours 15 times, never on Logan; of ours within 2 of
# where that pet stood at the landing 33 of 33 hit, at 3-6 0 of 13; it follows the pet). Live 2026-12-16 08:52:42
# (hunt-20261216-084456-552f) Logan held 6 off the deathbringer and 1 off the pets it rained on: -36 and the bleed. The
# step goes ahead of a potion (potion_first: the landing first), so mid step-in hold and before the vet and bard skills.
# If Logan is its target the rain follows him: no step gets out of that.
# The hierarch's '*channels ancient fire*' too (radius 2, its six ticks 0.5 s apart from ~1.0 s: the window to the
# last; docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)": of ours 2 off its
# target 59 of 62 hit a tick, 3 off 2 of 79; live 14:31:21-24 Logan 2 off the pets it took, six ticks, 100 -> 0). Its
# ticks follow its target and land where our map has it out of the hierarch's sight, so out of its sight is no way
# out: 3+ off the one it takes is. With Logan its target (no pet in its reach) nothing gets out of it.
# Playbook P1 ("a monster announcing something"), P8 ("don't share the pet's hits"); live 2026-12-15 17:21:34
# (hunt-20261215-171318-3fd4) Logan 0 and the pets 1 off where the firebrand's bomb burst: -40, -31, -28 (run review,
# finding 2). A burst with neither number nor disease (the hunters' net) isn't one. Only a special that says
# `"emote_step": true` (the anubite's; user 2026-12-15: off outside the Ossuary until measured there, so Mount Petram's
# ankheg and Shadowspire's gargans are left out). Not the firebrand's: simulator, Ossuary level 3, 320 runs (docs/SIM.md
# "The Ossuary: the anubite's blight on its target, the firebrand's bomb"), with its step runs with a death 26, without
# 20 (the hierarchs' 14 and 9), for 9 % less of its damage on Logan: the pets on guard follow him off, so the step mostly
# moves him, pets and all.
# The same for a hit cued by an animation (a special with an `action` and `"action_step": true`, keyed ("action", n)):
# the boiler's cast, action 4, 1.27-1.36 s to its landing on the pet it fights and each of us within 2 (docs/NOTES.md
# "Inferno: the boiler's cast and the burning ash tree's volley (2026-12-15)"; run review hunt-20261215-235554-940b,
# finding 1: 12 opening casts with the pets 0-1 off him, one step taken). Its pets are kept off him by AREA_KILL, so the
# step leaves them where they fight. Read from the animations (spray_watch).
TARGET_EMOTE = True           # a switch for the simulator
TARGET_ACTION = True          # ...the animation-cued ones (a switch for the simulator)
TARGET_EMOTE_MARGIN_S = 0.3


def _target_emotes() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                text = sp.get("text") or ""
                if sp.get("action_step") and sp.get("action") is not None:
                    text = ("action", sp["action"])
                elif not text.startswith("*") or not sp.get("emote_step"):
                    continue
                if sp["kind"] != "burst" or sp.get("center") != "target" or (sp.get("radius") or 0) < 1:
                    continue
                tel = sp.get("telegraph_s") or 0.0
                lead = sp.get("delay_s") or (max(tel) if isinstance(tel, list) else tel)
                hurts = sp.get("damage_player") is not None or sp.get("damage_pet") is not None \
                    or sp.get("disease") or sp.get("bleed")
                if not lead or not hurts:
                    continue
                # a channel's last tick (`repeat` hits `repeat_s` apart: the hierarch's six) ends its window
                window = lead + (sp.get("repeat", 1) - 1) * sp.get("repeat_s", 0.0) \
                    + sp.get("flight_tile_s", 0.0) * sp["reach"] + TARGET_EMOTE_MARGIN_S
                old = out.setdefault(text, {}).get(kind, (0, 0, 0.0))
                out[text][kind] = (max(old[0], sp["reach"]), max(old[1], sp["radius"] + 1), max(old[2], window))
    return out


TARGET_EMOTES = _target_emotes()   # {emote or ("action", n): {kind: (reach, tiles to keep from each pet in it, seconds)}}
# ...of those, the ones whose target can be Logan as well as a pet (a special that says `"target_self": true`): his own
# tile within its reach is kept as the pets' are (target_emote_tiles), so the stand-off steps him off it. The Winterlands
# packed snow's '*packs snow*' from 10 tiles onto Logan, 1.64 s to 'You are bowled over!', -44 (harness/data/sim/
# winterlands.json; live 2026-12-19 16:51:21, hunt-20261219-164906-e860).
TARGET_SELF = {(sp.get("text"), kind) for sc in aggro.scenarios() for kind, sps in (sc.get("specials") or {}).items()
               for sp in (sps if isinstance(sps, list) else ()) if sp.get("target_self")
               and kind in TARGET_EMOTES.get(sp.get("text"), {})}
# Of those, a hit that lands round the tile its target stood on at the cue and stays there however that one walks (a
# special that says `"cue_tile": true`): Cavernam's silicite's Silica Shards (docs/NOTES.md "Cavernam: the silicite's
# shards land where its target stood (2026-12-17)": of ours at each of its three crashes hit if and only if within 2 of
# that tile 573 of 576 times in three captures; its target 8 times Logan, live 2026-12-17 14:11:51 (hunt-20261217-140603-
# d0ce) 6 off it and 3 off the pets, standing still: three crashes and their bleeds on him). Its target can't be told at
# the cue, so at its first frame the tiles of each of ours within its reach, Logan's own and each live pet's, are
# kept `keep` off till the window ends (cue_tiles; target_emote_tiles), not the pets' tiles as they move: Logan steps
# 3+ off where he stood, and no walk takes him back onto it while its crashes fall.
CUE_TILE = True               # a switch for the simulator
CUE_TILES = {(("action", sp["action"]), kind) for sc in aggro.scenarios()
             for kind, sps in (sc.get("specials") or {}).items() for sp in (sps if isinstance(sps, list) else ())
             if sp.get("cue_tile") and sp.get("action") is not None
             and kind in TARGET_EMOTES.get(("action", sp["action"]), {})}
# ...those tiles as ours stood at its first frame's event time and up to CUE_TILE_BACK_S before it (Team.pos_hist), not
# where we stand when the tick reads the cue: the runner reads an animation 0.05-1.94 s after it came (median 1.37,
# sim.link.ANIM_LAG_S), and a walk under way goes on meanwhile; the stand-off then kept 3 off the tile we had walked to
# and stood 2 off the one the crashes fell round. And the server takes its target's tile before its frame reaches us:
# live 2026-12-17 the shards' art lay 1-2 tiles back along Logan's walk from his tile at the first frame at 13:36:17.98,
# 14:00:18.52 and 16:36:27.50 (capture 20261217_130323). Nightly 2026-12-18 replay of the day's 10 casts on Logan under
# the live lag (docs/SIM.md "Cavernam: the day's shards and barb swarms replayed (nightly 2026-12-18)"). A switch for
# the simulator (False: the tiles as the cue is read).
CUE_TILE_THEN = True
CUE_TILE_BACK_S = 0.6
# ...and no walk but the stand-off's while its window runs with us within `keep` of a tile it holds (Team.cue_wait, in
# spray_wait): the stand-off took us 3 off it and the crawl's patrol toward the silicite stepped back within 2 between
# its crashes, the stand-off out again, every 0.8 s (the same replay: 47 of its 321 hits on Logan were a later crash
# after a walk back in). A switch for the simulator.
CUE_WAIT = True
# A bard skill's cursor (Team._aim) or a song's isn't answered with a hit due on our tile (Team.landing: a CUE_TILES
# cast's held tiles, a target emote's, an unknown emote's, a blink's, a wave's): Esc, and the stand-off's step the same
# tick. Live 2026-12-17 19:13:39.700 (hunt-20261217-184831-d91d, capture 20261217_130323): the silicite's first frame
# 6 off on Logan, its Discordance (0x12) out 21 ms after it, the cue read ('winds up ... ours among them' at :39), the
# cursor answered at 40.299 all the same, its answer at 40.343, the first step at 41.109: the first crash at 41.246 on
# his tile, -14 and its bleed. A switch for the simulator.
BARD_LANDING = True
# The channellers: types with a target-centred burst of `repeat` 2+ (the hierarch's channelled fire), its reach
CHANNELLERS = {kind: sp["reach"] for sc in aggro.scenarios() for kind, sps in (sc.get("specials") or {}).items()
               for sp in (sps if isinstance(sps, list) else ()) if sp["kind"] == "burst"
               and sp.get("center") == "target" and sp.get("repeat", 1) > 1}
# The dip (Team.dip; user 2026-10-26: "you can walk up to the injured pet right as a vet supply tick is about to land,
# you don't have to hang out next to a reanimated demon very long"): the vet supplies heal who is within --vet-range of
# us at the channel's finish, wherever we stood or stepped during it (docs/NOTES.md "Vet channels and steps": 126 of 128
# live channels with steps in them healed). So where an area hit's reach round a pet is wider than --vet-range we stand
# out of all of it, begin the channel from there, step into --vet-range for its finish and out again.
# TARGET_AREA_FAR: TARGET_AREA with every such hit, the rare ones too (the zoas' lightning within 4 of its target and
# volley within 6: keep 7): the zone we stand out of with the dip. Without it that zone cost more than it saved (above:
# we stood in it to vet all the same). Simulator, Tidal Tomb level 2, 144 runs, before: 297 an hour on Logan from the
# zoas' hits on a pet, 163 of it 4 tiles from that pet (the lightning's and the volley's reach, TARGET_AREA's keep).
DIP = True
TARGET_AREA_FAR = _target_area(far=True)
# ...and of those, seconds from its war flag by which its first such hit has landed (`first_s` + the delay or the
# telegraph + the flight from its reach + TARGET_EMOTE_MARGIN_S): the step-in's apart holds the pets on 'All Stay' that
# long after the wake (Team.apart, step_in_watch), for a type only TARGET_AREA_FAR has (the hunters' net: 1.5 + 1.3 s)


def _first_hit_s() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if not isinstance(sp, dict) or sp.get("kind") != "burst" or sp.get("center") != "target" \
                        or sp.get("target") == "player" or (sp.get("radius") or 0) < 1 or not sp.get("first_s"):
                    continue
                tel = sp.get("telegraph_s") or 0.0
                lead = sp.get("delay_s") or (max(tel) if isinstance(tel, list) else tel)
                s = max(sp["first_s"]) + lead + sp.get("flight_tile_s", 0.0) * sp["reach"] + TARGET_EMOTE_MARGIN_S
                out[kind] = max(out.get(kind, 0.0), s)
    return out


FIRST_HIT_S = _first_hit_s()
DIP_OUT_STEPS = 6             # out of that reach between a channel's begin and its finish when a clear tile is this near
#                               (and in_time: 6 out and 6 back at DIP_TILE_S take 3.4 s of the 3.6 after the begin). 4 until
#                               2026-12-26: live 2026-12-25 15:17:53-15:18:06 (hunt-20261225-151014-e2c3) and 16:32:19-25
#                               (hunt-20261225-160834-3511) the clear tile at a giant zoa was 6 and 5 off, Logan stood the
#                               channels out 5 off the pet in its volley's reach: -31, -36 (playbook P2, P3, P8)
DIP_OUT_MARGIN_S = 0.6        # ...and the steps out and back leave this long before the step in is due
# With Logan himself short of hits the channel begins from out of that reach, the pet within the dip's steps (begin_out),
# not after a walk in: the server begins one for us or for a hurt pet within the supplies' reach, whoever is there at the
# finish is healed (docs/NOTES.md "Vet channels and steps": with him whole and every hurt pet 6+ off it answered "You or
# your nearby followers do not require healing." 105 times of 108, with him hurt and every pet 6+ off "You begin" 28 of
# 28). Not for the walks in of 2026-12-25 15:17:50, 16:28:23 and 16:32:18 (-31, -33, -36): he was at 100/100 at each, and
# DIP_OUT_STEPS is their rule (playbook P2, P3, P8)
DIP_BEGIN_OUT = True          # a switch for the simulator
DIP_BEGIN_SHORT = 6           # ...this many hits short at least, as all of the 28 (one whole again by the click is refused)
# The dip's clock, from the first live run (docs/NOTES.md "Tidal Tomb level 2: the pets-first rules' first live run",
# 2026-11-12: 5 of the 8 dips of 3+ steps came after the finish): 185 channels ran 4.88-5.28 s from "You begin" to
# their end line (median 5.16, p5 5.03); a walk request took 201 ms when it moved and 214 ms when it only turned (a
# request in a new direction turns first: 23 % of the requests in walks of 4+, 0.28 s a tile moved); the dip's first
# request went out 0.07 s (median of 19, 0.16 at most) after the time its log line names, reckoned from the begin line:
# the reply's read and the walk's plan together. Its 2-step dips, a turn in each, stood on their tile 4.86-4.91 s after
# the begin line, 0.13 s before the shortest of their channels
VET_CHANNEL_S = 4.85          # a channel's shortest, on our clock
# Logan's hits before the pets' comfort (Team.vet; playbook P3, P17; run review hunt-20261216-134533-0090, finding 3):
# while a number landed on him within VET_US_FIRST_S or a hit announced onto his tile is due (Team.landing: a
# hierarch's channel, a bomb, a charge), no vet channel on a live pet at VET_US_FIRST_AT or more, so the item-use slot
# stays free for his heal potion. Live 14:31:21.80 a vet on Bussin at 92 % with Logan 85 -> 70 under a channel, 23.0
# "heal potion refused" at 53/100, dead 0.9 s later; 14:00:37 a vet on Bussin at 87 %, then "You must wait to perform
# another action." at 45/100, down to 9. A dead pet, or one under it, still gets the channel.
VET_US_FIRST = True           # a switch for the simulator
VET_US_FIRST_S = 1.5
VET_US_FIRST_AT = 0.75        # P3's "around < 75 %"
DIP_REQ_S = 0.21              # a walk request of the dip's planned route, a step or a turn (walk_requests)
DIP_TILE_S = 0.28             # ...a tile moved where the route isn't planned yet (stand_off's steps out and back)
DIP_START_S = 0.15            # the walk's start: its plan and the first request
DIP_LEAD_S = 0.4              # on the dip's tile this long before the channel's shortest finish
DIP_WAIT_S = 1.5              # ...and nothing else begun this long before the step in (a bard skill's answer takes ~1 s)
DIP_STEPS = 8                 # the dip's tile within this many steps
DIP_BACK_S = 10.0             # after the finish back to the tile we stepped in from, when it is still clear, this long after
DIP_OVER = 0.1                # the dip steps in for a pet this far above its vet threshold too (healed since the begin)
# No step in that would come more than this after the channel's shortest finish, but for a pet dead, poisoned or under
# --standoff-vet-at (the next channel begins from there): live 2026-12-26 07:50:18 (hunt-20261226-073718-ee66 finding 2,
# Winterlands) eight steps back for a pet at 91 % with nothing awake, "a walk of 2.5 s ... (-0.2 s before the channel's
# finish)", lost, the same way forward again (playbook P3, P19). The slack: a channel's median is 5.16 s against
# VET_CHANNEL_S's 4.85. Of 970 live dips (November and December's logs, the last of each channel) those up to 0.4 s late
# by their own line ended "too far from every pet" 9 times of 49, the later ones 59 of 102. None: off, walked however late.
# Off: at 0.4 (the slack measured above) 192 pairs of Tidal Tomb 3 had runs with a Logan death 6 -> 7, the value and the
# damage on him within the noise (2027-01-01, docs/NIGHTLY_TODO.md reviews-20261226-morning)
DIP_LATE_S = None
# The dip for a pet that went out of --vet-range in mid-channel, no wide hit round it (NIGHTLY_TODO vet-channel-out-of-
# reach): the pets the channel was begun for (Team.vet_for) and still under their threshold. Live 2026-12-24 (hunt-
# 20261224-202436-f8d4) 14 of 309 channels ended "too far from every pet at the finish", 5 for a pet at 20-57 %. And no
# walk to a corpse beyond their reach while it runs (Team.vet_corpse). A switch for the simulator
DIP_FAR = True
# ...but with no fight on and the pets this near on guard they come along to it, and the channel heals them on the way (live
# 2026-12-26 07:59:34-39, hunt-20261226-075135-c3cb: it finished on the patrol 8 tiles on, both pets 2 off him, 100 %);
# the ones still on their way to us: no patrol nor pull meanwhile (HuntLoop.combat_step). Before, he stood out the channel
# (07:57:04-13) or patrolled off and lost the corpse (07:59:32, a giant combustive zoa's ~2,800 gold). 0: off
VET_CORPSE_COME = 3
# ...and only for a pet that needs it now (dead, poisoned or under this share of its hits; one above it waits for the next
# channel), the next corpse looted meanwhile, and Logan waits for the channel instead of walking off from his own kill
# (HuntLoop.combat_step), VET_CORPSE_HOLD_S a corpse at most (P0, P19). Live hunt-20261225-153133-56f1 finding 1: 15:34:24 a
# channel for FlUOrencePugh at 79 %, two corpses 7 off him left for a 139-step leg ("too far (14 tiles) to loot"); 15:56:24
# for ScarletUOhansson at 89 %, a giant astral zoa's for a 118-step patrol. A switch for the simulator (0: as before)
VET_CORPSE_AT = 0.75
VET_CORPSE_HOLD_S = 12.0      # two channels [INFERENCE]
DIP_MARGIN = False            # the dip's tile within --vet-range - 1 of the pets first, then the least deep (as vet_tile's
#                               margin: a step of a pet's before the finish keeps it in reach). Live 2026-12-19 13:44:41-43
#                               (hunt-20261219-133617-976d, run review finding 3) "dip: (7155, 2137), ..., 5 from
#                               ScarletUOhansson, FlUOrencePugh", a second dip as they moved, then "vet supplies: too far
#                               from every pet at the finish": a channel paid for nothing, two walks into the giant
#                               combustive zoa's reach. Off: in the simulator the channels lost after a dip went 28 of 457
#                               -> 25 of 510, but runs with a death 25 -> 29 (Tidal Tomb level 3 80 runs 25 -> 23, level 2
#                               48 runs 0 -> 6) and damage on Logan up on both (docs/SIM.md "Tidal Tomb: the walk back to
#                               the pets out of a zoa's shot (2026-12-19)"; docs/NIGHTLY_TODO.md dip-edge-lost). A switch
#                               for the simulator
# A shy monster fighting the pets whose shots go at us this rarely or less (a scenario `ranged_observed` `at_player_p`,
# measured) doesn't shoot us: the shot rules (shy_on_us: the cover, to_pet's hold, the spacing's and the vet tile's
# shot) leave it out while a live pet of ours in war mode stands nearer it than we do. Live 2026-10-31 18:04:36-18:05:03
# (hunt-20261031-171847-d9b0, docs/NOTES.md "Tidal Tomb level 2: dead between two zoas") "AlaFlambe (90 %) is only in
# reach from the astral zoa's shot; staying out of it" held Logan 11 off the pets while she went 90 -> 19 % unvetted;
# the zoas' spells land on a pet and those near it (their volley within 6, astral 3, lightning 4, scorch 3; Logan never
# struck alone in 10 captures), their single spell on him 2 times of 64. The plain zoas and the soulcatcher (0.03) fall
# under it, the drowned mariner (0.05) not.
AT_US_MIN_P = 0.04


def _at_pets() -> frozenset:
    out = set()
    for sc in aggro.scenarios():
        for kind, ro in (sc.get("ranged_observed") or {}).items():
            if ro.get("at_player_p") is not None and ro["at_player_p"] < AT_US_MIN_P:
                out.add(kind)
    return frozenset(out)


AT_PETS = _at_pets()


def dot_ticks(buff: dict, now: float, tick: float = APPROACH_BLEED_TICK) -> tuple:
    """The hits each tick to come of a damage-over-time buff takes: the values of its timers still to run (one a tick;
    `ends_t` is the last one's end), `tick` every 3 s till its end when it came without them; () once over."""
    end = buff.get("ends_t")
    if not end or end <= now:
        return ()
    timers = [(t["end"], t["value"]) for t in buff.get("timers") or () if t.get("end") and t.get("value")]
    if not timers:
        return (tick,) * math.ceil((end - now) / 3.0)
    last = max(e for e, _ in timers)
    return tuple(v for e, v in sorted(timers) if end - (last - e) / 1000 > now)


# A melee monster that hits its target from range too, its number at once: no emote, no delay, nothing marked to step out of
# (a scenario `burst` on its target alone; Tidal Tomb's two shellpods, a barrage of two numbers up to 8 off about every 8 s,
# the first 0.4-5.6 s after they wake). aggro.shy leaves them out, rightly (they come on, the purger's rules would keep
# Logan off a pet or a corpse), so they were let come like a crab. Live 2026-12-25 (hunt-20261225-180559-ba32 finding 2,
# 118 of the run's 380): 18:51:39 "holding here: lighthouse shellpod in sight at 10 tiles: letting it come", awake 8 off
# at :43, 20 + 20 with both pets at 100 %; 18:49:43 17 + 17; 18:21:52 to a hurt pet on a tile "8 off the awake biolumen
# shellpod", 22 + 22. Playbook P2, P5: not held for (hold_reason); one awake that no pet fights: the pets sent at it, then
# out of its reach or sight (Team.far_out); the vet tile and the stand-off's out of it where one is (far_at). Off: in the
# arena of its live tiles it halves the barrages on Logan, but over whole runs (Tidal Tomb level 3 with level 2 on the way,
# 48 paired seeds) the shellpods' damage on him doubled, +44 a run (95 % +22 to +66): docs/SIM.md "Tidal Tomb: four
# run-review rules (nightly 2026-12-26)"
FAR_HIT_KEEP = False          # a switch for the simulator
FAR_HIT_REACH = 5             # from this reach on
FAR_OUT_REPEAT = 2            # far_out's walks from one with no kill between


def _far_hits() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if sp.get("kind") == "burst" and sp.get("center") == "target" and sp.get("damage_player") \
                        and not sp.get("radius") and not any(sp.get(k) for k in ("target", "text", "delay_s", "telegraph_s")) \
                        and sp.get("reach", 0) >= FAR_HIT_REACH \
                        and not (aggro.shy(kind) or aggro.caster(kind) or aggro.ranged(kind)):
                    out[kind] = max(out.get(kind, 0), sp["reach"])
    return out


FAR_HITS = _far_hits()        # {kind: its reach}


def shot_r(m: dict) -> int:
    """The reach of a caster's or ranged monster's shot (an aggro.View mob): CASTER_R or RANGED_R, farther for a type
    measured farther (aggro.shot_reach)."""
    return aggro.shot_reach(m["kind"], CASTER_R if m["caster"] else RANGED_R)


def sight_tile(tiles: dict, sees, around, ok=lambda t: True):
    """Team.pet_sight_step's tile: of `tiles` ({(x, y, z): steps}, our own left out) one that `ok` allows, from which
    we see the target (`sees`(tile)) and the fewest of its walkable neighbours (`around`(tile): where the pets on guard
    stand round us) don't, each such blind neighbour weighed as 2 steps; None when every tile that sees it has only
    blind neighbours."""
    best = None
    for t, k in tiles.items():
        if k == 0 or not ok(t) or not sees(t):
            continue
        ns = list(around(t))
        blind = sum(1 for n in ns if not sees(n))
        if not ns or blind == len(ns):
            continue
        c = (2 * blind + k, k)
        if best is None or c < best[0]:
            best = (c, t)
    return None if best is None else best[1]


def shot_sees(v, m: dict, tile) -> bool:
    """Whether the shot of `m` (an aggro.View mob) reaches `tile`: within shot_r and in its sight, or within shot_r
    alone for a type our map's sight doesn't keep off us (aggro.shot_sight: the witch harpy); or where a shot of its
    from its tile hit us there (View.shot_seen, Team.shot_watch)."""
    if m.get("seen_only"):        # SHOT_SEEN_SHY's not-shy one: as far as it hit us from, its sight or not (ours is wrong)
        return any(p[0] == m["serial"] and (p[2] == tuple(tile[:2]) or cheb(m["pos"], tile) <= cheb(p[1], p[2]))
                   for p in v.shot_seen)
    if (m["serial"], tuple(m["pos"][:2]), tuple(tile[:2])) in v.shot_seen:
        return True
    if m.get("near") is not None and cheb(m["pos"], tile) <= m["near"]:
        return True               # loot_shooters': this near, in its shot whatever our map's sight says
    r = shot_r(m)
    return v.sees(m, tile, r) if aggro.shot_sight(m["kind"]) else cheb(m["pos"], tile) <= r


def comes_casting(m: dict) -> bool:
    """A caster (an aggro.View mob) that walks at us as it casts: a meleemage by its creature data, not a shy one."""
    return not m["shy"] and (aggro.creatures().get(m["kind"]) or {}).get("ai") == "meleemage"


def closer(v, m: dict, n: int) -> tuple:
    """Where monster `m` (an aggro.View mob) stands after `n` steps at us (v.pos) by the walkable tiles: each the step
    straight at us, else one beside it (pathfind.Walk.can_walk); short of us by a tile. (x, y, z)."""
    cache = v.__dict__.setdefault("_closer", {})
    key = (m["serial"], tuple(m["pos"]), n)
    if key in cache:
        return cache[key]
    p, goal = tuple(m["pos"]), v.pos
    for _ in range(n if v.walk is not None else 0):
        if cheb(p, goal) <= 1:
            break
        d = nav.facing(p[:2], goal[:2])
        nxt = next((q for dd in (d, (d + 1) % 8, (d + 7) % 8) if (q := v.walk.can_walk(p[0], p[1], p[2], dd))
                    is not None), None)
        if nxt is None:
            break
        p = nxt
    cache[key] = p
    return p


def trail(p, t, follow: int = 1) -> tuple:
    """Where a pet at `p` on guard or follow stops when we walk to `t`: it keeps within `follow` tiles of us (the
    simulator's pets, follow 1: their one-tile moves 0.21 s apart, ours 0.2 s), stepping straight at us. (x, y)."""
    x, y = p[0], p[1]
    while cheb((x, y), t) > follow:
        x += (t[0] > x) - (t[0] < x)
        y += (t[1] > y) - (t[1] < y)
    return x, y


def follow(pets: list, t, follow_r: int = 1) -> list:
    """The pets (x, y) after one step of ours onto `t`: each more than `follow_r` off steps once straight at us (pets
    on guard or follow step 0.21 s apart, we run 0.2 s a step: a step each)."""
    out = []
    for x, y in pets:
        if cheb((x, y), t) > follow_r:
            x += (t[0] > x) - (t[0] < x)
            y += (t[1] > y) - (t[1] < y)
        out.append((x, y))
    return out


def route(parents: dict, tile) -> list:
    """The tiles from a tiles_within search's origin (left out) to `tile`, by its `parents`."""
    out = []
    while tile in parents:
        out.append(tile)
        tile = parents[tile]
    return out[::-1]


def turns(origin, path, facing: int | None = -1) -> int:
    """Turns along `path` from `origin`: a step in a new direction first turns us (RunUO Mobile.Move). `facing`: our
    direction at `origin` (-1 unknown: the first step counts one; None: it counts none)."""
    n, last, prev = 0, facing, origin
    for t in path:
        d = nav.direction(tuple(prev[:2]), tuple(t[:2]))
        if last is not None and d != last:
            n += 1
        last, prev = d, t
    return n


STANDOFF_MOVES = 6
STANDOFF_REPEAT_S = 2.0
# The stand-off's way there, not its tile alone (Team.standoff_way): none longer than X times the straight distance + STEPS,
# none by a tile where an idle monster would see us before a pet that wouldn't here nor there; the next best tile instead,
# up to TRIES, else that tile all the same (we stay only in a black ice's cone: Team.standoff_stays; playbook P5, P6). Not
# with a hit due on us. Live 2026-12-25 13:15:17-20
# (hunt-20261225-125526-0afa): off a black ice from (6778, 268) to (6767, 274), 11 off, by 22 steps that began north,
# toward an idle winter wolfrider at (6776, 259): 100 -> 42 in 1.4 s
STANDOFF_ROUTE = True         # a switch for the simulator
STANDOFF_ROUTE_X = 1.5
STANDOFF_ROUTE_STEPS = 3
STANDOFF_ROUTE_TRIES = 4
# A spray or a ground mark due on us with no tile within STANDOFF_MOVES clear of every area hit's reach: off that hit
# alone (Team.landing_zone: its cone, its mark's reach + 1), not the walk to a tile clear of them all refused and tried
# again every tick under it. Run review hunt-20261219-182310-3522 finding 1: live 2026-12-19 19:39:16-20 on Tidal Tomb
# level 3 "stand-off cut short: out of charge reach: no route within 6 steps from (7144, 2131)" 13 times, Logan still 2
# off a giant combustive zoa's scorch wind-up on the pets' tile (their volley's reach 7 round them on follow beside
# him), the scorch -43 3.8 s later (playbook P1). Off until 2026-12-24 (a run more with a death in two simulator batches of
# three, docs/SIM.md "Tidal Tomb level 3: the regroup past the zoa's reach"); on with the astral mark, which has the same
# loop (test_standoff_follow_hops: 94 refusals in 4 s, 3 off the mark): 2 of 384 paired runs differ, none in a death
STANDOFF_HIT_ONLY = True
# With it off, the walk clear of them all is tried once: refused ("no route within"), the hit due alone is stepped off from the next
# tick on for as long as it may take to land, and a stand-off with no way at all leaves the tick to the rest of care. Run
# review hunt-20261223-152505-36b8 finding 3: live 2026-12-23 16:14:23-27 on Tidal Tomb level 2 the same refusal 52 times
# in 4 s, Logan on (6852, 2049) 2 off a scorch wind-up on (6853, 2047): the scorch -35, its burn -33, 38/100 (P1, P19)
STANDOFF_STUCK_S = 6.0
# The stand-off and the cover agree (standoff_tile, shallow_tile: cover_shot, each tile judged as the cover would from
# it): no tile in an awake shy monster's shot, which the cover walks us back out of, while a clear one out of it is in
# reach; none, and here out of it: we stay (a shallower tile out of it, shallow_tile, else here). Live 2026-12-12
# 13:42:03-17 (hunt-20261212-124900-4632, Tidal Tomb level 2): the stand-off out of the volley's reach round the pets to
# (6848, 2011), in an awake astral zoa's shot ("seen by 0 idle before a pet and 1 shooter(s) in war mode"), the cover
# back to (6849, 2014), four round trips in 8 s, -34 twice on the stand-off's tile, LayMore and Logan dead (docs/NOTES.md
# "Tidal Tomb level 2: dead in a cover/stand-off shuttle by an astral zoa"). A switch for the simulator
STANDOFF_UNSHOT = True
STANDOFF_COVER_REPEAT = 3     # ...and a cover walk out of a shot within STANDOFF_COVER_S of a stand-off walk this many times
#                               with no kill between (shuttle_note): no stand-off walk but off a landing until a kill or
#                               those shooters are gone (shuttle_hold); live again 2026-12-12 17:15:03-13
#                               (hunt-20261212-164558-d271): 'stand-off to (6839, 2012)' and 'cover: the astral zoa shoots us
#                               here; to (6842, 2014)', three rounds in 10 s inside an oxygen leg (COVER_LEG_REPEAT ended it)
# With every clear tile in some awake shy one's shot and here too, any of them was as good as here, though here only a
# soulcatcher's (at us 3 times of 100: AT_PETS) reaches and there a drowned mariner's no pet is on: no stand-off tile, nor a
# way to one, that more of the shooters no pet fights reach than here (Team.loose_shot); none: we stay in the cover. Live
# 2026-12-25 02:49:57-50:12 (hunt-20261225-023259-8ea5, Tidal Tomb level 2): from the cover on (6871, 2017) to (6875, 2020)
# in the mariner's shot and back, three rounds, 32 there, 28 and 36 half way, then 26 and a combustive zoa's bolt: dead
STANDOFF_LOOSE = True         # (a switch for the simulator)
STANDOFF_COVER_S = 10.0       # ...the longest gap between two walks of one run of rounds
# A stand-off walk begun with the pets on 'All Follow Me', one within 2 of us in the zone (it comes along with the walk),
# STANDOFF_HOPS times in a row, each within STANDOFF_HOP_S of the last and no kill between: no stand-off walk but off a
# landing until we are out of the zone or no pet in it is beside us, a kill, or STANDOFF_HOP_S with no walk (hop_hold).
# And with the pets on 'All Follow Me' and 'All Guard Me' due, one of them beside us in the zone: 'All Guard Me' before
# the walk (they bring the zone round them along).
# Live 2026-12-12 18:34:51-18:35:17 (hunt-20261212-164558-d271, Tidal Tomb level 2): the pets on 'All Follow Me' since
# 18:34:43 ("'All Guard Me' due" at :46, never said: the stand-off took every tick), an awake astral zoa at (6841, 2000)
# keeping 7+ off them; 14 stand-off hops in 26 s round it, 1 and 2 off it twice, the pets 1 behind each time; 100 -> 12
STANDOFF_HOPS = 4
STANDOFF_HOP_S = 10.0
STANDOFF_FOLLOW_GUARD = True  # ...the 'All Guard Me' first (a switch for the simulator)
# An awake monster whose hit lands on the pet it targets and everyone near that pet (TARGET_AREA: the boiler's cast, 2
# round its target) with live pets on guard beside us in its reach not fighting it (out of war mode, it not engaged):
# guarding, they wait by us till it closes in and follow every stand-off walk, so its zone comes along and its first
# casts land on us too. 'All Kill' at it first (area_kill): the pets go and fight it where it is, and the stand-off keeps
# us its keep off them, the vet supplies reaching from there (--vet-range 5 > 3); 'All Guard Me' after its kill
# (on_kill) or once it is dropped (kill_order_over). Live 2026-12-15 (capture 20261215_170803): Logan within 1 of the pet
# the boiler cast at hit 17 of 20, at 3+ 0 of 18; 652 on him over hunt-20261215-204214-a552 (run review, finding 2).
# Simulator before (Inferno level 2, 8 of the seeds worst for it): 35 of its 137 casts on Logan, 17 of them with both
# pets on guard 1 off him, out of war mode, the boiler 3-12 off coming on (docs/SIM.md "Inferno"). Only at a melee one
# (aggro.melee): guarding pets take a caster or shooter on at once, and with the zoas, mariners and soulcatchers in it
# Tidal Tomb level 2 (96 runs) went from 0 runs with a death to 4, the pets sent off from Logan 329 times. And only one
# whose keep is past STEP_IN_AREA_MAX (FRONT_AREA's: 2 round its target and more): with the anubite's 1 in it, Ossuary
# level 3 (96 runs) 6 runs with a death -> 9 for 49 'All Kill's (its '*exhales*' has the emote step). A switch for the
# simulator
AREA_KILL = True
# The stand-off's shallower tile (shallow_tile: no clear tile in reach) takes at most this many steps for each tile of
# depth it gains, by a route never deeper in the zone than here nor nearer an area hitter than here (and the walk's
# Mover routes round both); none: we stay. Live 2026-12-12 19:46:06-09 (hunt-20261212-192913-259c, Tidal Tomb level
# 2): "to (6839, 2003), 4 into an area hit's reach (here 5)", 6 steps for 1, by (6839, 2007) and (6839, 2006) beside
# Bussin, the awake astral zoa's target, and 2 off the zoa: -42 on the way (100 -> 58). The walk before it, 1 step for
# 1 (6 -> 5), stays allowed
STANDOFF_SHALLOW_STEPS = 2
# A melee monster on us within its reach (HuntLoop.attackers' `reach`; melee_zone keeps the others): the stand-off's tile
# only farther from it than here, one with a live pet between it and the tile first, its route never nearer it than its
# reach + 1 or than here (standoff_keep, around_fights); the retreat below --retreat-at backs off from one within its
# reach, not only beside us (retreat_from). Live 2026-12-12 16:25:15-16 (hunt-20261212-161224-46a8, Tidal Tomb level 3):
# a greater frenzyfin (reach 2) on Logan from (7155, 2143), 100 -> 35 by its swing and spin; "stand-off to (7151, 2136):
# 6 step(s)" past it toward the giant combustive zoa, then "shallower in an area hit's reach" to (7157, 2138); it
# followed and swung from 2, dead 2.7 s after its first hit on him (docs/NOTES.md "Tidal Tomb level 3: first live run").
# A switch for the simulator (the retreat's reach is not)
STANDOFF_AWAY = True
# An apparition's blink (docs/SIM.md audit, n=56): "*phases*" over it, gone (0x1D), then back 1.1-1.6 s later on its
# target's own tile with its area hit (radius 2). So on the emote, a pet it was fighting is where the hit lands: step
# AREA_R off that pet at once (user 2026-10-17: "when an apparition vanishes we know its going to pop out on the
# player/pet it was aggro'd on ... right now we just wait there to get hit for like -47"). One on us lands on us
# wherever we go: nothing to step from.
TEXT_BLINK = "*phases*"
BLINK_S = 2.0                 # the landing's tile stays a zone this long after the emote (lands 1.1-1.6 s later)
BLINK_TARGET_R = 2            # its target when no swing names it: the nearest pet or us within this of it
# Telegraphed melee specials: the emote over a monster -> (the special, its reach, seconds from the emote to the hit). The
# hit lands on the one of us within its reach then; the monster stands on its tile through the wind-up. With us within
# its reach: a step out of it at once (Team.windup_step), ahead of the potion, the bard skills (their cursor cancelled:
# _aim) and the vet supplies, mid-channel too; its tile an area zone (area_zone) till the hit. The ossuarian
# executioner's '*prepares execution*' (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2"):
# 1.98-2.05 s later on the one beside it, Logan 36-50 and a bleed; none of 67 wind-ups moved; live 2026-12-13
# 17:59:50-18:00:05 Logan stood beside it through two (-46, -50) and died to their bleeds; 2026-11-06 23:38:00 and
# 00:11:58 he stepped 2 off during one and took nothing. Only types with that evidence here.
# A jump (the last field, its reach; 0: none) lands the hit round whichever of us it fights instead: '*charges*' (the
# Outlands Charge, knowledge #14625: a jump of up to 12 tiles onto or beside its target, up to 3 within 1 of the
# landing hit). Its target unknown, each live pet within the jump of it is a landing tile till CHARGE_LAND_S: a step
# 2+ off every one of them (a pet's tile at reach 1), behind them from the charger (windup_step); ours never is (one
# on us lands on us wherever we go). Live 2026-12-15 20:47:44.76 (hunt-20261215-204214-a552, Inferno level 2): a
# firestorm 10 off said '*charges*', 1.01 s later it stood on the pets' tile (7930, 2286): AlaFlambe -27, Bussin -21,
# Logan -28 one off them; that run's charges on Logan 13 + 4 + 1 numbers (firestorm, bullvore, hellhound), 7 of 13, 3
# of 4 and 1 of 1 with him standing still (docs/NOTES.md "Inferno: the first live level 2 run (2026-12-15)"). Every
# '*charges*' alike: the Mausoleum's nightstalker and reanimated knight too [INFERENCE: the same Charge by the wiki
# rows; their landings never measured against the pets].
CHARGE_LAND_S = 1.2           # '*charges*' -> its landing: 1.01 s live (above); scenario delay_s 1.01-1.06 (Inferno),
#                               0.99-1.09 (Petram, n=11); + a margin
CHARGE_JUMP = 12              # ...from up to this far (knowledge #14625; every scenario's charge `range`)
CHARGE_KEEP = True            # ...and before any cue, while a charger is in war mode (area_zone): 2+ off each live pet
#                               within its jump. The step on the cue comes too late live: hunt-20261215-235554-940b's 12
#                               '*charges*' with a step, the step 0.33-1.84 s after the emote (median 1.15), its landing
#                               1.00-1.14 s after; 7 on Logan, each with the step's tile 2 off the pets (docs/NOTES.md
#                               "Inferno: the charge step comes after the landing (2026-12-16)")
# Time Dungeon's skeletal lord: '*prepares heavy attack*', it stands, 1.11-1.21 s later a hit on each of us within 1
# of it, a 2.6-3.0 s stun and a bleed with it (docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)", 6 casts)
TELEGRAPHED = {"*prepares execution*": ("execution", 1, 2.01, 0),
               TEXT_CHARGES: ("charge", 1, CHARGE_LAND_S, CHARGE_JUMP),
               "*prepares heavy attack*": ("heavy attack", 1, 1.25, 0)}


def _charge_r() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if sp["kind"] == "charge" and sp.get("radius"):
                    out[kind] = max(out.get(kind, 0), sp["radius"])
    return out


# A Charge whose hit reaches farther round its target than TELEGRAPHED's 1 (a scenario `charge` with a `radius`): the
# Ossuary's colossal blazing beetle, its Fiery Charge on each of us within 3 of the pet it jumps at (docs/NOTES.md "The
# Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)": of ours 2 off that pet 3 of 3 hit, 3 off 4
# of 5, 4+ off 0 of 13; live hunt-20261216-134533-0090 7 charges on Logan, 213, 5 of them 3 off the pets). Such a type
# is a charger from the start (Team.chargers), and the keep round each pet in its jump (CHARGE_KEEP) and the step on
# its cue (windup_hits) are its radius + 1.
CHARGE_R = _charge_r()        # {kind: tiles round its target its Charge hits}


def pet_keep(kind: str) -> int:
    """Tiles to keep from each pet a monster of `kind` may hit round (TARGET_AREA's keep, TARGET_AREA_FAR's with
    PET_KEEP_FAR, a CHARGE_R charger's radius + 1), 0 for none: the front walk and the step-in go only at one
    keeping STEP_IN_AREA_MAX or less (live 2026-12-16 14:43:53, hunt-20261216-144044-ce82: "front at the colossal
    blazing beetle ... 5 steps", Logan 1 off the pets at its wake, its charge 0.6 s later onto them, -50 at 2 off).
    Live 2026-12-16 21:59:31 (hunt-20261216-213850-725a, Cavernam level 3, run review finding 2) "front at the frigid
    archfiend ... 5 steps to (6035, 950), Bussin nearer by 1.1": its chill (every 15.3 s, past TARGET_AREA_EVERY_S, so
    not in TARGET_AREA) landed on Bussin 5 s later, Logan 1 off him -32; PET_KEEP_FAR stops that walk but cost more,
    FRONT_KEEP (TARGET_AREA_FAR's keep for the archfiend alone) stops it since the nightly of 2026-12-18.
    A band sprayer's (SPRAY_BAND) wave runs its SPRAY_R down the line through the pet it takes: the front's tile, a tile
    behind the pets, is on that line at the wake, and its first wave comes 0.6-2.5 s after its war flag, sooner than
    the live step out (docs/NOTES.md "Cavernam: the crag daemon's first wave"): the pets go alone ('All Patrol'), Logan
    off its line to them (sprayers)."""
    area = TARGET_AREA_FAR if PET_KEEP_FAR or kind in FRONT_KEEP else TARGET_AREA
    return max((area.get(kind) or (0, 0))[1], CHARGE_R[kind] + 1 if kind in CHARGE_R else 0,
               SPRAY_R[kind] if BAND_KEEP and kind in SPRAY_WAKE else 0)


# Off (2026-12-17): on, the front walk went at none of Cavernam's silicites (their shards every 15.9 s) and archfiends,
# the pets went alone ('All Patrol'), and Logan died more to the silicites' shards: simulator, Cavernam level 3, 96 runs
# seed 113, runs with a Logan death 3 -> 12 (all silicite), value an hour 176,197 -> 165,183 (seed 17: 4 -> 7); off, 3
# and 175,989
# (docs/NIGHTLY_TODO.md "archfiend-front-keep"). Again (nightly 2026-12-17), with level 3's archfiend spawns and the
# silicite's `area_keep`, so on it changes the archfiend alone: 96 runs seed 113, the archfiend on Logan 143 -> 78 an
# hour, all on him 579 -> 536, value 204,908 -> 202,687 an hour, runs with a Logan death 1 -> 2 (both silicite): still
# off
PET_KEEP_FAR = False          # pet_keep reads every target-centred hit (TARGET_AREA_FAR); a switch for the simulator
# The types PET_KEEP_FAR's off spares that pet_keep still reads TARGET_AREA_FAR for (nightly 2026-12-18,
# docs/NIGHTLY_TODO.md "archfiend-front-keep" Decide): Cavernam's frigid archfiend, its chill (radius 2 round the pet it
# takes, every 15.3 s): live 2026-12-17 12 chills on Logan (303 hits) on a front walk's end tile 1-2 off the pets, after
# 10 of the 21 walks at it (9 of the 13 with a pet "nearer by 1.0-1.4"), 4 the night before; the silicite's shards stay
# in TARGET_AREA by their `area_keep`. Simulator, Cavernam level 3, 96 runs, () -> this: seed 17 runs with a Logan death
# 0 -> 0, the chill on him 103 -> 34 an hour, all on him 304 -> 269; seed 113 0 -> 0, 113 -> 29, 323 -> 250; under the
# live lag 0 -> 0, 106 -> 33 (docs/NOTES.md "Cavernam: no front walk at a frigid archfiend ..."). A switch for the
# simulator: () is the runner before.
FRONT_KEEP = ("frigid archfiend",)


def heard_age(et: float) -> float:
    """Seconds since an event's arrival at the proxy (its envelope time `et`, wall clock; 0: none): a wind-up's clock
    runs from there, not from the tick that reads it (live the step on a '*charges*' went out 0.3-1.8 s after it)."""
    return max(0.0, time.time() - et) if et else 0.0


WINDUP_STEP = True            # a switch for the simulator
WINDUP_STEPS = 3              # the step out goes this far at most (it stands still: one step from beside it does)
SWING_FRESH_S = 10.0          # a swing this recent names its target (world.swings)
# The ocean bedrock's spray (docs/NOTES.md "The ocean bedrock's spray"): animation action 18 on it, 0.69-0.76 s later a
# wave down its 90-degree frontal cone (nav.in_cone) of SPRAY_R tiles along its facing, aimed at what it fights, 29-48
# on Logan whenever he stood in it (6 of 6, 0 of 20 outside). The user (2026-10-26): "I stand behind the ocean bedrock
# so it doesn't do its spray attack on me": the cone is an area zone (area_zone) while it is awake and neither pacified
# nor provoked onto a live monster (provoked it sprays only that one: 11 of ours in its waves untouched).
# The white wyrm's and white wyrmling's chill breath (docs/NOTES.md "Cavernam: the white wyrms' chill breath"; 14
# breaths in captures 20261216_203857 and 20261031_170158) the same: its animation (the wyrm's action 4, the
# wyrmling's 5), 1.31-1.37 s later ice art in rings 0.05 s apart down its 90-degree cone 6 tiles along its facing, at
# what it fights; each of us in it hit (Logan 6 of 6, 27-39; 0 of 4 at 7). It breathes from range (the pets 5-6 off it
# at all 7 breaths that hit them), so its cone also points at each live pet within SPRAY_AIM_R of it, not only beside.
# The crag daemon's wave (docs/NOTES.md "Cavernam: the crag daemon's wave"; capture 20261216_203857, 23 waves; playbook
# P1, P2, P8) the same but for its shape: its action 13, rings 0.1 s apart from 0.76 s, 12 tiles down a band along the
# line to what it fights (nav.in_band, 1 tile either side of the line near it, 3 at 11-12: SPRAY_BAND, here a tile
# wider and longer, P2), not a cone: Logan 12 of 16 in it hit, 0 of 7 outside. Live 2026-12-16 21:51:11, 22:41:34,
# 22:54:34 (hunt-20261216-213850-725a, run review finding 1) Logan stood on the line 3-6 off it, 1 off the pets it hit,
# -53, -33, -40 (100 -> 34): a third of the damage on him that run. It aims from range: at each live pet within
# SPRAY_AIM_R of it, so standing beside the pets or behind them on its line is in it, and the tiles to the side are not.
# The walking avalanche's wave (docs/NOTES.md "Cavernam: the walking avalanche's wave"; capture 20261216_203857 and
# 20261031_170158, 15 waves; nightly 2026-12-17, the damage review's 'new' "An avalanche carries you off your feet!")
# the crag daemon's shape again: its action 6, art in rings 0.05 s apart from 0.61 s (ring 12 at 1.18 s) down a band
# along the line to what it fights, 1.4 tiles either side 1-4 out, 2.2 at 5-8, 2.7 at 9-12; ours on its art hit 20 of
# 21. Live 21:45:56, 21:46:12, 22:56:09 Logan 1 off the pets 3-4 down its line -47, -34, -40; 22:10:37 3 behind it not.
# Time Dungeon's greater headless and greater earth elemental slam the ground down the same 90-degree cone at what they
# fight (docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)"; playbook P1, P2, P8): the headless 4 tiles,
# '*slams the ground*' with its action 5 (12 frames), its hit 0.50-0.66 s later (Logan in it 3 of 3 hit, out of it 0 of
# 23; 4 tiles of knockback and a hold with it); the earth elemental 12 tiles and everyone within 2 of it,
# '*raises fists for a ground slam*' with its action 6 (10 frames: its crushing fist's is 8, a swing's 7), 0.73-1.09 s
# later (Logan in it within 11 hit 13 of 15, out of it 2 of 12: half of his damage there, 789 of 1,573, every time
# 1-6 behind the pets on its line). A wind-up's animation may need its frame count to be told from the type's other
# moves: (action, frames). The earth elemental's first slam comes 0.30-1.15 s after its war flag at the pets 7-11 off
# (16 of 19), sooner than a step on the cue: it keeps off its line before it wakes as a band sprayer does (SPRAY_WAKE).
# The earth elemental's reach is 12, not 11 (docs/NOTES.md "Time Dungeon: first live run (2026-12-18)"; know "greater
# earth elemental: ground slam reach"): both captures, 56 slams, in its facing cone 12 off 6 of 7 of ours hit (live
# 2026-12-18 10:36:27 -72 on the tile the step-out out of its 11 chose, 12 off), 13 off 1 of 6 and 14 off 1 of 3,
# those two walking away from it; a cone along its facing, not a circle (out of it 3-12 off the pets 2 of 15).
# The Winterlands black ice's ice shards the same (docs/NOTES.md "Winterlands: the black ice's shards, the shardling's
# crystal, the kobold's device (2026-12-20)"; data/sim/winterlands.json `specials."black ice"`; 12 waves in captures
# 20261219_115610 and 20261219_230549): its action 5 (10 frames), 0.6 s later ice art down its 90-degree cone at what it
# fights, from range too (the pets 9 off hit); 'Ice shards pierce your armor!' on Logan 6 of 6 in it at 5-10 off it, 61-86,
# each time 4-5 behind the pets on its line; out of it spared 5 of 5. Live 2026-12-19 23:22:41-59 (hunt-20261219-231747-fc08)
# three in 17 s on the same tile, 71, 78, 86, and 2026-12-20 00:10:22 (hunt-20261220-001523-cb8c) 74. User 2026-12-20:
# "keep Logan out of range of the AOE attacks of the black ice".
# The black ice's reach 15, not 12: run review hunt-20261221-223719-7293 finding 2, 23:21:27 'Ice shards pierce your
# armor!' -71 (100 -> 29) with it 14 off (P2: the farthest it hit one of us plus a tile). 18 since 2026-12-22: live
# hunt-20261222-164001-8c07 16:55:39 -69 with it 17 off, on the tile the step out of its cone (15) chose, and a second
# -69 at 17:04:48; the session's death followed at 17:05:15. 22 since 2026-12-25 (docs/SIM.md "Winterlands: the black
# ice's second wave"): its ice in 75 waves of nine captures ran up to 22 tiles from it, past the client's view (18)
SPRAY_R = {"ocean bedrock": 8, "white wyrm": 6, "white wyrmling": 6, "crag daemon": 13, "walking avalanche": 13,
           "greater headless": 4, "greater earth elemental": 12, "black ice": 22}
SPRAY_PAD = {"black ice": (1, 7)}  # its hit reaches (this many) tiles past its cone's edge up to (this) off it: live 10 of 11
#                               of Logan there within 6 (+ 1, P2), 0 of 6 farther (nav.cone_tiles; the scenario's `pad`)
# ...and the kinds kept off from our 'All Kill' at one on, before it wakes: its cone toward where the pets will stand by
# it (pet_end), Logan out of it by the fewest steps while they run there; never walked up to with the pets sent already
# (Team.fight). The black ice's first wave comes 1.0-1.5 s after its war flag, its hit 0.6-0.9 s after its cue, sooner
# than a step-out of more than 2 steps: live 2026-12-23 01:07:21-24 (hunt-20261222-233635-3153) 'All Kill' at one 6 off,
# Logan 1 behind the pets, the stand-off at its wake 5 steps across its cone, -70 on the third; 14:44:40
# (hunt-20261223-140109-e67f) "toward a target" 6 steps up to one 12 off the pets were sent at, -73 (P2, P5)
SPRAY_ORDER = frozenset(("black ice",))
SPRAY_ORDER_S = 2.5           # ...the pets on their way that long after the order; then its facing and where they stand
# ...one asleep gets its 'All Kill' from this far (or a tile nearer), not from WL_KILL_R 12 (Team.ice_near; playbook P1, P2):
# the pets are on it by its first wave and the way out of its cone is 3-4 steps, not 9-12. Live 2026-12-25 19:32:06
# (hunt-20261225-190814-f004 finding 1): ordered 12 off, -69, 100 -> 31; 13 of 21 such orders cost him 60-87 within 5 s.
# The 18 live layouts replayed: 16 hit him, 9 with this, 1339 -> 690 damage. 0: off
ICE_ORDER_R = 7
ICE_ORDER_STEPS = 8           # ...by a walk of at most this many steps
SPRAY_VIEW_S = 10.0           # ...and the order stands this long with it out of view because we stepped back past its cone
# ...and an awake one that left our view (we past 18 off it) is still there for the longest gap between its waves: its
# cone kept from where we last saw it (Team.spray_seen), not once its tile is in our view without it. Live 2026-12-24
# 22:22:37 (hunt-20261224-215418-906b) the second wave 8.2 s after the first took 75 on the tile he had stepped out to,
# 19 off it, no cone kept there any more
SPRAY_CYCLE_S = {"black ice": 10.5}
# ...and the step out of its cone takes a tile out of its sight before one in it up to this many steps nearer (on a wave
# already wound up: of two as near only). A tile in the cone out of its sight is no shelter here: no capture shows one spared there
SPRAY_SIGHT_STEPS = 2
SPRAY_ACTION = {"ocean bedrock": 18, "white wyrm": 4, "white wyrmling": 5, "crag daemon": 13,
                "walking avalanche": 6, "greater headless": (5, 12),
                "greater earth elemental": (6, 10), "black ice": (5, 10)}   # its wind-up's animation (action, or (action, frames))
SPRAY_AIM_R = {"white wyrm": 6, "white wyrmling": 6, "crag daemon": 12,
               "walking avalanche": 12, "greater earth elemental": 12,
               "black ice": 12}   # pets this close set an axis (else 1: beside it)
# ...and its hit lands round itself too: its own tile a zone of this (area_zone; the step-out on a cue, slam_landings).
# The slams of Time Dungeon land within 4 of the slammer out of its cone too, a third of the time (nightly 2026-12-21,
# docs/SIM.md "Time Dungeon: the slams round the slammer"; four captures replayed): Logan out of the headless's cone
# 2-4 off hit 10 of 33 (5-8 off 0 of 28; 10 of his 18 headless slam numbers; live 2026-12-18 23:10:35 "keeping off the
# tank" stood him 4 off one, -58), so its own 4 is kept. Out of the earth elemental's cone and its own 2: 3 off 5 of
# 11, 4 off 2 of 10 (live 2026-12-20 18:23:12, 18:36:37, 18:37:37, 18:38:19: -58, -53, -43, -40), but its own 4 kept
# (5) put more of its slam on Logan in the lag batch, not less (48 runs: 875 -> 983 an hour, runs with a death 21 -> 28,
# pet deaths 21.3 -> 32.2 an hour): its 2 stays (docs/SIM.md)
SPRAY_NEAR = {"greater earth elemental": 3, "greater headless": 5}
SPRAY_BAND = {"crag daemon": (2.0, 0.2),
              "walking avalanche": (2.0, 0.2)}   # a band (nav.in_band width), not a 90-degree cone: the measured 1.0 + 1 (P2)
BAND_KEEP = True              # no front walk at a SPRAY_BAND one, the pets sent to it, its band before it wakes and while
#                               pacified (pet_keep, sprayers, spray_cone); a switch for the simulator
SPRAY_WARN_S = 1.7            # after its wind-up: the bedrock's last ring lands 0.71 + 0.7 s later, the wyrm's 1.57-1.62 s
SPRAY_WARN = {"crag daemon": 2.0,   # ...a kind's own: the crag daemon's ring 12 at 1.86 s
              "greater headless": 1.0, "greater earth elemental": 1.4}   # the slams' hits and their pushes past
# A band sprayer's first wave comes 0.63-2.47 s after its war flag (12 first waves, capture 20261216_203857; know
# #17254 "crag daemon: its first wave at the wake"), down the line to what it woke on, usually the pets. Its clock
# (spray_clock): from the war flag we see till its wind-up (SPRAY_ACTION, then SPRAY_WARN till the wave is past), at
# most SPRAY_FIRST_S + its SPRAY_WARN; one the pets are patrolling at before it wakes. The walk back to the pets
# (rejoin) goes round every awake sprayer's cone (sprayers) to a tile within its reach of the pet out of them; with no
# such way it holds its tile while one of them is on its clock (P1: a monster winding up, leave first; P8). Live
# 2026-12-17 19:38:33 (hunt-20261217-184831-d91d, run review finding 2): 'All Patrol' sent the pets at a crag daemon
# 12 off, the stand-off put Logan 14 off it on its line, it woke at 33.12, and in that second "back to the pets: route
# 5 steps" walked him up its line through them; its first wave 1.55 s after its action 13, -44 (100 -> 56)
SPRAY_FIRST_S = 2.5
SPRAY_WAKE = set(SPRAY_BAND)  # the kinds whose first wave comes at the wake (above): kept off before it wakes
# ...and the kinds whose cone is kept only from their cue (SPRAY_ACTION) till the wave is past (SPRAY_WARN), not the
# whole time they are awake: the earth elemental's cone (11, now 12) covers every tile within the vet supplies' reach of
# the pets it fights, so the stand-off out of it left them unhealed. Simulator, Time Dungeon level 1, 24 runs seed 17
# (docs/SIM.md "Time Dungeon"): its cone kept all fight long (and before its wake, as SPRAY_WAKE) runs with a death
# 19 (pet deaths 23.2 an hour); 48 runs: not kept 22 (on Logan 2,104 an hour), from its cue only 24 (1,660), from its
# cue and its first 7 tiles between cues (SPRAY_IDLE_R) 14 (1,405; with the air volley sparing Logan, against 15 and
# 1,585 for the cue alone). Its whole 12 between cues along its facing alone (2026-12-18 evening, with SLAM_WAKE and the
# slam's apart, the slam through walls; docs/SIM.md "Time Dungeon: the slam still found Logan"): 56 of 144 runs with a
# death against 61 with the first 7 on 41f51fe, but 65 against 51 with no slam rule once the storm's PLAYER_AREA came
# (8f63e40): kept at 7
SPRAY_CUE_ONLY = {"greater earth elemental"}
SPRAY_IDLE_R = {"greater earth elemental": 7}   # ...and between its cues its cone this long only (none: no cone)
# Its wake is its cue (docs/NOTES.md "Time Dungeon: the slam still found Logan (live 2026-12-18 19:34-19:36)"): its
# first slam comes SLAM_WAKE s after its war flag (16 of 19), at the pets coming on 7-11 off, and the front leaves Logan a
# tile behind them on its line. Live 19:34:23, 19:35:47 and 19:36:21 the step-out on that first slam's cue walked 4 steps
# and its hit (1.0 s after the cue at 12) found him on the way, -45, -58, -74; out of its sight was no shelter (through
# walls: the slam's `sight` false). From the war flag we see its whole cone is due (spray_t, spray_due), the step-out
# goes then (standoff_tile `spray`), its hit judged from the soonest cue (spray_cue, slam_landings)
SLAM_WAKE = {"greater earth elemental": (0.3, 1.15)}
SLAM_WAKE_CUE = True          # a switch for the simulator
# The slams' knockbacks (docs/NOTES.md "Time Dungeon: first live run (2026-12-18)"): the hit pushes each of us this many
# tiles straight away from the slammer (ServUO's octant: knock_tile). A step out of a slam's cone on its cue
# (standoff_tile `spray`) judges where the hit would leave us, not only the tile it walks to: the tile of its route we
# stand on when the hit reaches it (SPRAY_HIT_S: its first numbers after the cue and the time a tile farther, the
# earth elemental's 0.785 + 0.023 s a tile, n=77; a step a SLAM_STEP_S), when that one is in the cone
# SPRAY_LAG tiles longer (the server's tile a step behind ours walking away: 13-14 off hit 2 of 9), pushed on by the
# knockback, by the idle monsters' eyes there (stand_score, first_on_us), no worse than here's; a tile out of the cone
# in time before every one the hit lands on. Live 2026-12-18 10:36:26 (hunt-20261218-103324-4782):
# from 9 off the slammer the step-out walked 3 steps to (7393, 1233), 12 off it, hit there -72 and pushed to
# (7391, 1235), 10 off a second, idle earth elemental at (7390, 1245); it woke and the pets died under the two
SPRAY_KNOCK = {"greater headless": 4, "greater earth elemental": 2}
SPRAY_HIT_S = {"greater headless": (0.5, 0.0), "greater earth elemental": (0.785, 0.023)}   # (after the cue, a tile)
SPRAY_LAG = 1
STANDOFF_CONE_MOVES = 12      # standoff_tile: in an awake sprayer's cone with no clear tile nearer, one this many steps off
#                               (toward or past a melee monster too) beats staying; 0: off (docs/NOTES.md "Winterlands:
#                               staying in the black ice's cone (live 2026-12-22/23)")
SLAM_STEP_S = 0.3             # a step of a step-out from a cue: live 10:36:26 the runner's 3 at 0.34, 0.52 and 0.93 s
KNOCK_LANDING = True          # a switch for the simulator
# A monster of a whole --pull-budget's weight (aggro.weight 3.0: the earth elementals, difficulty 225) idle beside the
# fight: the stand-offs keep it this much farther than the others (its aggro range + 1 + 2 before a pet: first_on_us
# `margin`), a tie-break after the idle eyes at the margin of 1, and on a slam's cue before the fewest steps. A player
# keeps well clear of a second earth elemental while the pets fight the first (user 2026-12-18: "it really must only
# pull 1 at a time"); live 10:36:26 the step-out stood Logan 12 off one, its range 10 + 1 counting nothing
STANDOFF_HEAVY = (3.0, 3)


def knock_tile(walk, src, tile, n: int, facing: int = 0):
    """Where a knockback of `n` tiles from `src` leaves a mobile on `tile` ((x, y, z)): pushed straight away from
    `src` by ServUO's Utility.GetDirection (|dx| >= 3|dy|: east or west, |dy| >= 3|dx|: north or south, else the
    diagonal; `facing` on its tile; sim.world._octant) a tile at a time while `walk` (pathfind.Walk) lets it."""
    dx, dy = tile[0] - src[0], tile[1] - src[1]
    if not dx and not dy:
        d = facing & 7
    else:
        sx, sy = (dx > 0) - (dx < 0), (dy > 0) - (dy < 0)
        if abs(dx) >= 3 * abs(dy):
            sy = 0
        elif abs(dy) >= 3 * abs(dx):
            sx = 0
        d = nav.DIR_DELTA.index((sx, sy))
    for _ in range(n):
        nxt = walk.can_walk(tile[0], tile[1], tile[2], d)
        if nxt is None:
            break
        tile = nxt
    return tile


def slam_shape(c, kind: str, aims, t) -> bool:
    """Tile `t` in the slam of a `kind` sprayer at `c` aimed at any of `aims` (tiles): its 90-degree cone toward each,
    SPRAY_LAG longer than its SPRAY_R (the server's tile a step behind ours), or within its own ring (SPRAY_NEAR)."""
    dx, dy = t[0] - c[0], t[1] - c[1]
    if max(abs(dx), abs(dy)) < SPRAY_NEAR.get(kind, 0):
        return True
    r = SPRAY_R[kind] + SPRAY_LAG
    return any(nav.in_cone(nav.facing(tuple(c[:2]), tuple(a[:2])), dx, dy, r) for a in aims if tuple(a[:2]) != tuple(c[:2]))


def spray_cue(kind: str, ev: dict) -> bool:
    """An animation event `ev` is a sprayer's wind-up (SPRAY_ACTION: its action, and its frames where they're given)."""
    want = SPRAY_ACTION.get(kind)
    if want is None:
        return False
    act, frames = want if isinstance(want, tuple) else (want, None)
    return ev.get("action") == act and (frames is None or ev.get("frames") == frames)


REJOIN_SPRAY = True           # a switch for the simulator
# The walk back to the pets (rejoin) waits while a hit due within seconds (landing_zone: a ground mark, a wound-up hit)
# covers the pet's tile or the straight way to it, and stops for one that comes on the way (rejoin_landing; P1). Live
# 2026-12-24 22:48:01 (hunt-20261224-215418-906b) it went back past a shardling's crystal he had just stepped 7 off; its
# shards 1.3 s later, 130 by their bleed, lowest 23 (docs/HUNT_LOOP.md)
REJOIN_MARK = True            # a switch for the simulator
SPRAY_AHEAD = 2               # standoff_tile: a tile this much farther down a cone ranks below one beside or behind it (the
#                               bedrock walks at its target and turns with it: live 2026-10-28 22:04:40-48 and 22:18:01-05
#                               two came on 5-7 tiles; the user stood beside it 56 % of the time, in front beyond 8 only 8 %)
# Ground marks: a moving location effect (no source or target) that names the tile an area hit lands on a few seconds
# later. world/runtime.py passes one to the hunt when it ends within WINDUP_R of us; each named tile is an area zone of
# its reach + 1 till its lead is past (Team.spray_watch, mark_tiles), the stand-off steps off it at once (mark_due),
# no walk goes beside it (spray_wait) and the routes bend round it.
# The combustive zoas' scorch wind-up (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells", 15 captures): a moving
# location effect SCORCH_WINDUP_GRAPHIC in SCORCH_HUE from (the zoa +1, +1) to (its tile +1, +1), the scorch landing on
# that tile 3.0-4.0 s later on each of us within SCORCH_R of it (248 of 281; 4+ off by then 0 of 35).
SCORCH_WINDUP_GRAPHIC = 0x7B7F
SCORCH_HUE = 1590
SCORCH_R = 3
SCORCH_LEAD_S = 4.3
# The astral and toxic zoas wind up their spell at a pet's tile the same way in their own hues (docs/SIM.md "Tidal Tomb:
# the serpent strikes one tile, the giant zoas' four spells (nightly 2026-12-24)"; 14 captures, 1,016 and 320 casts,
# plain and giant): 3.06-3.86 s after the effect on each of us within 3 of the named tile, Logan 48 of 101 there and 2
# of 843 at 4-9. No rule read them before (their hues are in seen_cues.json, so not the unknown's default either).
ASTRAL_HUE = 1987
TOXIN_HUE = 1917
ASTRAL_LEAD_S = 4.0
# The blightwalker's blight (docs/NOTES.md "The Ossuary: the blightwalker's disease (2026-12-15)", 15 volleys in 5
# captures): five pieces of gore (moving location effects in BLIGHT_HUE, graphics 0x1CDD-0x1CF0 and 0x1D9F-0x1DB2) from
# its own tile onto tiles within 1 of the one of us it targets, up to 9 tiles off; 2.1-3.0 s later they burst there and
# each of us within BLIGHT_R of a piece is blighted (17 of 17 at 0-1 by then, 0 of 28 at 2+): a 4-tick disease, Logan
# 17-20 every 5 s. Live 2026-12-15 11:39:34-36.93 Logan held on a piece's tile through it, -77.
BLIGHT_HUE = 2910
BLIGHT_R = 1
BLIGHT_LEAD_S = 3.4
# The anubite's blight (docs/NOTES.md "The Ossuary: the anubite's blight, the firebrand's bomb, the pyromancer's fire
# (2026-12-15)", 34 exhales in 5 captures): '*exhales*', 0.18-0.25 s later 18 moving location effects 0xAC00 in
# ANUBITE_SPRAY_HUE over ~0.9 s onto the tiles within 1 of the one it targets (28 of the 34 one of ours), landing
# 0.08 s + 0.133 s a tile from it after the emote (0.2 s beside it, 0.95-1.42 s from 7-9): each of us within 1 of
# that one blighted (27 of 28; 0 of ours at 2+), a 4-tick disease, Logan 20-24 every 5 s. Live 2026-12-15 17:22:39
# (hunt-20261215-171318-3fd4) Logan 1 off the pets it targeted from 8: all three blighted (run review, finding 1).
ANUBITE_SPRAY_GRAPHIC = 0xAC00
ANUBITE_SPRAY_HUE = 2914
ANUBITE_R = 1
ANUBITE_LEAD_S = 1.4
# name -> (graphic or None: any, hue, the effect's offset from the named tile, reach, lead s, when it lands, what it does)
GROUND_MARKS = {"scorch": (SCORCH_WINDUP_GRAPHIC, SCORCH_HUE, 1, SCORCH_R, SCORCH_LEAD_S, "3-4 s", "a scorch"),
                "astral": (SCORCH_WINDUP_GRAPHIC, ASTRAL_HUE, 1, SCORCH_R, ASTRAL_LEAD_S, "3.1-3.7 s", "an astral burst"),
                "toxin": (SCORCH_WINDUP_GRAPHIC, TOXIN_HUE, 1, SCORCH_R, SCORCH_LEAD_S, "3-4 s", "a toxic zoa's spell"),
                "blight": (None, BLIGHT_HUE, 0, BLIGHT_R, BLIGHT_LEAD_S, "2.1-3.0 s",
                           "the blightwalker's blight, a disease"),
                "anubite": (ANUBITE_SPRAY_GRAPHIC, ANUBITE_SPRAY_HUE, 0, ANUBITE_R, ANUBITE_LEAD_S, "1.3 s or less",
                            "the anubite's blight, a disease")}
# Defaults for what no rule knows (docs/PLAYBOOK.md P1 "This holds for a mechanic nobody has seen before", P2, P23, P24;
# docs/HUNT_LOOP.md "Defaults for the unknown"; docs/NOTES.md "The runner's defaults for the unknown (2026-12-15)";
# user 2026-12-15: "a human looking at this would have said 'oh taking lots of damage for no reason is bad ... in games
# what we do is avoid AOE damage'"). Each has its switch, logs a line beginning "default (P..)" and counts itself
# (default_ground, default_emote, default_reach); each gives way to a coded rule for the same thing.
# What the captures have shown before is no stranger: data/seen_cues.json (written by sim/default_scan.py --write) holds
# the hues of the tinted art and of the moving location effects put down within 3 tiles of Logan in a dungeon, and the
# monsters' emotes, over the captures it names. Outlands draws most hits as tinted ground art (in a fight 245 volleys an
# hour land beside Logan, 14 % of them with a number on him in the 4 s after, as after any second of a fight), so only
# a hue or an emote that file has never seen, and that no rule's table names, is unknown.
SEEN_PATH = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "seen_cues.json")


def _seen() -> dict:
    with open(SEEN_PATH, encoding="utf-8") as f:
        d = json.load(f)
    return {"art": frozenset(d["art_hues"]), "fx": frozenset(d["fx_hues"]), "emotes": frozenset(d["emotes"])}


SEEN = _seen()
# 1. Ground that changes under him (P1): pieces of one unknown hue (tinted art put down, "art"; moving location
# effects ending there, "fx") on DEFAULT_GROUND_TILES tiles or more within DEFAULT_GROUND_NEAR of us inside
# DEFAULT_GROUND_VOLLEY_S, one of them on our tile or beside it, with an awake monster within DEFAULT_AWAKE_R and no
# number over anyone within 1 of a piece DEFAULT_GROUND_QUIET_S before or after it (a hit's own splash comes with its
# number: nothing left to step out of). Each piece's tile is then a ground mark (GROUND_MARKS "unknown": mark_tiles,
# the stand-off's step off it, spray_stop, spray_wait, the routes) of reach DEFAULT_GROUND_R for DEFAULT_GROUND_S, and
# so is every further piece of that hue till then. The shape and the numbers are the known ones': a grouper's bubbles
# (8 a volley, reach 1, 1.9-2.0 s), an embalmer's puddles (6-31, reach 0, 1.9-6.7 s), a blightwalker's gore (5, reach
# 1, 2.1-3.0 s). Not art seen within DEFAULT_JUMP_S of a jump of ours (a gate or a level's stairs show everything there
# at once). In a dungeon the file has never seen the shape fired 0.6-15 times an hour of fighting (each dungeon's
# captures against the others' hues: docs/NOTES.md).
DEFAULT_GROUND = True
DEFAULT_GROUND_TILES = 4
DEFAULT_GROUND_NEAR = 2
DEFAULT_GROUND_LOOK = 4       # pieces this far off are kept (and marked with the volley): the walks keep off them too
DEFAULT_GROUND_VOLLEY_S = 0.6
DEFAULT_GROUND_QUIET_S = 0.3
DEFAULT_GROUND_SETTLE_S = 0.2  # a volley is judged once its first piece is this old: its pieces and a hit's number are in
DEFAULT_GROUND_R = 1
DEFAULT_GROUND_S = 5.0
DEFAULT_AWAKE_R = 12
DEFAULT_JUMP_S = 3.0
DEFAULT_JUMP_TILES = 2
GROUND_MARKS["unknown"] = (None, None, 0, DEFAULT_GROUND_R, DEFAULT_GROUND_S, f"{DEFAULT_GROUND_S:g} s or less",
                           "what no rule knows (a default, P1)")
# A dig (a scenario `burst` with `dig`): the radiant burrowbug's Fiery Dig (docs/NOTES.md "The Ossuary: the radiant
# burrowbug's Fiery Dig (2026-12-16)", capture 20261216_084141, n=7): '*digs*', under 0.5 s later, up 1.75-2.03 s after
# the emote on the tile its target stood on AT THE EMOTE, hitting each of us within 2 of that tile (Logan 33-40, the pets
# 46-55; none of ours at 3-4). Its target can't be told and is a pet or Logan: at the emote every one of ours within its
# reach names a ground mark (GROUND_MARKS, mark_tiles) of that radius for the lead: the stand-off steps off them at once
# (radius + 1 from each, Logan's own tile too: one landing on us is stepped out of, it lands where we stood), no walk
# goes beside them (spray_wait) and the routes bend round them. Live 2026-12-16 14:43:10-16 (hunt-20261216-144044-ce82,
# run review finding 1) two digs landed with Logan 1 and 2 off: -40, -34; the runner had no rule for it. The
# dungeon-nest crab's Dig too since 2026-12-19 (its `dig` burst: up 1.52-2.06 s after '*digs*' on the tile its target
# stood on then, radius 1, reach 16): live (hunt-20261219-144506-d5fc, run review finding 2) it hit Logan 3 of 3 digs.
DIG_MARK = True               # a switch for the simulator
# A walk (spray_stop) ends one step short of a ground mark's reach, not on the first tile inside it, and the step to see
# a bard target (bard_step) goes round it: live 2026-12-24 11:43:41 (hunt-20261224-110650-07a4 finding 1) out of a
# shardling's crystal to 12 off it, the patrol ran back in, stopped 6 off with 0.5 s left: impaled, 120; 12:40:43 the
# same on the walk toward a target, 130
MARK_AHEAD = True             # a switch for the simulator
DIG_MARGIN_S = 0.3
# ...and a dig heard once its digger is gone from view, or from one not yet named: it goes under (0x1D) ~0.5 s after its
# '*digs*', and the tick reads an emote 0.45-0.82 s late (sim.link EMOTE_LAG_S), so the tick often finds no crab to
# place, and a crab whose name hasn't come (live 2026-12-19 19:29:21 "duck: the idle  0x000C1CCA", -30 on Logan 2 s
# later) has no kind. Then the marks are the tiles we and the pets stood on at the emote (pos_hist), the kind its label or
# the widest of that emote's diggers (nightly 2026-12-20: of the window's 7 nest crab digs on Logan since the marks, 3
# unread live; replayed with today's runner under the live emote lags 1 of 15 avoided at every lag, with this 7:
# docs/SIM.md "Tidal Tomb: the nest crab's dig read after it went under")
DIG_GONE = True
# ...and a dig that lands on the tile its target stands on as it goes under, `lock_s` after the emote (the nest crab's
# 0.5 s: 127 of 135 digs on that very tile, on the tile at the emote 88): its marks are the tiles we and the pets
# stand on then, DIG_LOCK_PAD either side (pos_hist), placed at that moment (Team.dig_watch, each tick and each step of a
# walk). A step off before it only moves the mark along: live 2026-12-21 16:59:07, 17:47:14, 2026-12-22 15:24:42 and
# 2026-12-23 23:41:35 Logan had stepped 2 off his tile of the emote and it came up beside the one he stepped to, -18, -20,
# -20, -26; the stand-off waits for it instead (dig_hold)
DIG_LOCK_PAD = 0.15


def _dig_marks() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if not isinstance(sp, dict) or not sp.get("dig") or not (sp.get("text") or "").startswith("*"):
                    continue
                lo, hi = sp["telegraph_s"]
                out.setdefault(sp["text"], {})[kind] = (sp["reach"], sp["radius"], hi + DIG_MARGIN_S)
                GROUND_MARKS[f"{kind}'s dig"] = (None, None, 0, sp["radius"], hi + DIG_MARGIN_S, f"{lo:.1f}-{hi:.1f} s",
                                                 f"the {kind}'s dig")
    return out


DIG_MARKS = _dig_marks()      # {emote: {kind: (reach, radius, seconds the marks last)}}
DIG_LOCK = {(sp["text"], kind): sp["lock_s"] for sc in aggro.scenarios()      # {(emote, kind): `lock_s`}
            for kind, sps in (sc.get("specials") or {}).items() for sp in (sps if isinstance(sps, list) else ())
            if isinstance(sp, dict) and sp.get("dig") and sp.get("lock_s")}
# An item put down where an area hit lands a few seconds later (a scenario `burst`'s `art` with `mark_s`, the seconds
# from the item to the hit; docs/NOTES.md "Winterlands: the black ice's shards, the shardling's crystal, the kobold's
# device (2026-12-20)", captures 20261219_115610 and 20261219_230549): the Winterlands shardling's 'crystal shard'
# (0xA248 hue 2259) on its target's tile from its '*crystalizes*' till its shards fly 2.92-3.20 s later and impale each of
# ours within 6 of it (Logan 17 of 17, 0 of 16 at 7+), and the kobold engineer's 'ticking device' (0x241C hue 2963)
# 2.85-3.22 s before one number on each of ours within 1 of it (Logan 6 of 6, 0 of 15 at 2). Each such item's tile is a
# ground mark (GROUND_MARKS, mark_tiles) of that radius from the item's arrival for its time: the stand-off steps off it
# at once (mark_due; one on Logan's own tile, 10 of 48 crystals and 7 of 94 devices live, wants radius + 1 steps:
# standoff_moves), no walk goes beside it (spray_wait) and the routes bend round it. Live 2026-12-19 23:47:18 and :26
# (hunt-20261219-233405-b445) a device lay on Logan's tile and he stood, -41 and -38; 23:59:26 (hunt-20261219-235642-
# dccf) a crystal on his tile, 3 off it at its burst, impaled. The user walked 7-8 off a crystal on his tile in its 3 s.
# User 2026-12-20: "keep Logan out of range of the AOE attacks of ... the other mob that drops the crystals that
# explode". A switch for the simulator.
ITEM_MARK = True
ITEM_MARK_MARGIN_S = 0.3


def _item_marks() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                art = sp.get("art") if isinstance(sp, dict) else None
                if not art or not art.get("mark_s") or sp.get("radius") is None:
                    continue
                lo, hi = art["mark_s"]
                name = f"{kind}'s {art.get('name', 'mark')}"
                GROUND_MARKS[name] = (art["graphic"], art["hue"], 0, sp["radius"], hi + ITEM_MARK_MARGIN_S,
                                      f"{lo:.1f}-{hi:.1f} s", f"the {name}")
                out[(art["graphic"], art["hue"])] = name
    return out


ITEM_MARKS = _item_marks()    # {(graphic, hue): its GROUND_MARKS name}
ITEM_MARK_ART = frozenset(g for g, _hue in ITEM_MARKS)
# A spell that names its target's tile as it is cast (a scenario `ranged_observed` `mark`: the effect that flies onto it):
# a ground mark (GROUND_MARKS, spray_watch) of its `area_r` till the last landing (`land_s`). The soulcatcher's (docs/NOTES.md
# "Tidal Tomb: the soulcatcher marks its target's tile (nightly 2026-12-26)"; 886 casts in 11 captures): 0x023E hue 2073
# 0.33 s after its animation 11, the numbers 1.1-2.7 s after that on each of us within 1 of the tile. Live 2026-12-25
# 15:43:21 (hunt-20261225-153133-56f1 finding 3, playbook P1) it marked Logan's tile, the cover took him 1 off it, "out of
# its shot", and he stood there for the 1.9 s: -34. The stand-off steps 2 off it now and the cover takes no tile in it.
# The art it leaves (0x023E hue 1366) lies 1 east and 1 south of the tile: no ITEM_MARKS entry
CAST_MARK = True              # a switch for the simulator


def _cast_marks() -> frozenset:
    out = set()
    for sc in aggro.scenarios():
        for kind, ro in (sc.get("ranged_observed") or {}).items():
            if mk := ro.get("mark"):
                lo, hi = mk["land_s"]
                name = f"{kind}'s mark"
                GROUND_MARKS[name] = (mk["graphic"], mk["hue"], 0, ro["area_r"], hi + ITEM_MARK_MARGIN_S,
                                      f"{lo:.1f}-{hi:.1f} s", f"the {kind}'s spell")
                out.add(name)
    return frozenset(out)


CAST_MARKS = _cast_marks()    # their GROUND_MARKS names


def standoff_moves(scorch: tuple | None) -> int:
    """The stand-off's steps (STANDOFF_MOVES), or a ground mark's radius + 1 when wider (`scorch`: mark_due's (tile,
    name, seconds left)): off a shardling's crystal on our own tile is 7 steps."""
    return max(STANDOFF_MOVES, GROUND_MARKS[scorch[1]][3] + 1) if scorch else STANDOFF_MOVES


def unknown_ground(kind: str, graphic, hue, seen=None) -> bool:
    """Tinted art put down (`kind` "art") or a moving location effect ("fx") whose hue the captures have never shown
    (`seen`, default SEEN's) and that no rule names (GROUND_POPS, GROUND_MARKS, fire, a spell field); never a corpse (a
    kill beside us, in its monster's hue)."""
    if not hue or hue in (SEEN[kind] if seen is None else seen):
        return False
    if kind == "fx":
        return not any(hue == h and g in (None, graphic) for g, h, *_ in GROUND_MARKS.values())
    return graphic != combat.CORPSE_GRAPHIC and graphic not in FIRE_GRAPHICS and graphic not in agent_link.FIELD_GRAPHICS \
        and (graphic, hue) != (BOILING_POOL, BOILING_POOL_HUE) \
        and not any(hue == h and graphic in gs for gs, h, _r, _w in GROUND_POPS.values())


def ground_volley(pieces, numbers, pos) -> bool:
    """The default's shape (above) over `pieces` [(time, (x, y))] of one hue put down within DEFAULT_GROUND_VOLLEY_S,
    with us on `pos` and `numbers` [(time, (x, y))] over anyone round us then."""
    tiles = {p for _t, p in pieces if cheb(p, pos) <= DEFAULT_GROUND_NEAR}
    if len(tiles) < DEFAULT_GROUND_TILES or not any(cheb(p, pos) <= 1 for p in tiles):
        return False
    return not any(abs(tn - tp) <= DEFAULT_GROUND_QUIET_S and cheb(pn, pp) <= 1 for tn, pn in numbers for tp, pp in pieces)


# 2. A monster announcing something (P1, P23): a hostile creature within DEFAULT_EMOTE_D of us emotes ('*...*') a
# wind-up (its first word one of DEFAULT_EMOTE_WORDS: '*prepares execution*', '*begins rain of death*', '*takes large
# swing*', '*readies net*', '*channels ancient fire*' are the known ones; a bare verb, '*wails*', '*scavenges*',
# '*frenzies*', is as often flavour as a hit and its hit comes too soon to step from) that the captures have never
# shown (SEEN), no scenario's `specials` has, no rule here reads and that is no state (aggro.STATE_EMOTES; a past
# participle, '*taunted*', '*chilled*': done to it, not by it): for DEFAULT_EMOTE_S its tile is an area hitter's of
# radius DEFAULT_EMOTE_R (area_zone, zone_hitters; the stand-off goes at once, as for an apparition's '*phases*').
# The numbers are the known announced hits': the emote to the number 0.5-2.25 s (the scenarios' specials with a delay;
# the rain of death the longest), radius 1-5 round the monster (median 3).
DEFAULT_EMOTE = True
DEFAULT_EMOTE_WORDS = frozenset(("prepares", "begins", "readies", "channels", "gathers", "draws", "raises", "loads",
                                 "takes", "inhales"))
DEFAULT_EMOTE_D = 2           # "a monster by you" (P1): of 1,242 emotes no rule reads a number followed 46-57 % of those
#                               from 0-1 tiles, 20 % from 2, 12-13 % from 3-4, 5-8 % (any second's share) from farther
DEFAULT_EMOTE_R = 3
DEFAULT_EMOTE_S = 3.0


def _special_emotes() -> dict:
    """{emote: {creature type: (delay s, radius)}} of every scenario special announced by an emote; the delay and the
    radius only for a hit round the monster itself that lands one fixed delay after it (else None, None)."""
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                text = sp.get("text") if isinstance(sp, dict) else None
                if not text or not text.startswith("*"):
                    continue
                d, r = sp.get("delay_s"), sp.get("radius")
                own = isinstance(d, (int, float)) and d > 0 and r is not None and sp.get("center") != "target"
                out.setdefault(text, {})[kind] = (float(d), r) if own else (None, None)
    return out


SPECIAL_EMOTES = _special_emotes()


def unruled_emote(text: str | None) -> str | None:
    """The key (aggro.emote_key) of an emote no rule reads: not a state, not a scenario special's, not one this module
    acts on; else None."""
    key = aggro.emote_key(text)
    if key is None or key in aggro.STATE_EMOTES or key.endswith("ed*") or key in SPECIAL_EMOTES \
            or key in (TEXT_CHARGES, TEXT_BLINK, TEXT_POISONED, TEXT_TRANSFIXED) or key in TELEGRAPHED:
        return None
    return key


def unknown_emote(text: str | None, seen=None) -> bool:
    """A wind-up no rule knows (above): an unruled emote beginning with one of DEFAULT_EMOTE_WORDS that the captures
    have not shown (`seen`, default SEEN's)."""
    key = unruled_emote(text)
    return key is not None and key[1:-1].split(" ", 1)[0] in DEFAULT_EMOTE_WORDS \
        and key not in (SEEN["emotes"] if seen is None else seen)


# 3. A reach that failed (P2): a number on us DEFAULT_REACH_EARLY_S before to DEFAULT_REACH_LATE_S after the delay of
# a known special's emote (SPECIAL_EMOTES: one with a delay and a radius round the monster), from a monster farther off
# than the radius believed for it (Team.area_r - 1, else the scenario's) by DEFAULT_REACH_MAX at most (a number from
# farther is likelier another monster's): for the rest of the run its type's keep is the distance seen + 1 (Team.area_r:
# area_zone, zone_hitters, the patrol's eyes, the crawl's keep), logged once and written to the run's events
# (Memory.job_event "hunt" / "reach"). Made for the rains of death that hit Logan 5 off a deathbringer whose radius was
# believed 4 (live 2026-12-15 11:41:35 and 11:42:06); that rain turned out to land round its target (TARGET_EMOTES),
# so the rule reads it no more.
DEFAULT_REACH = True
DEFAULT_REACH_EARLY_S = 0.4
DEFAULT_REACH_LATE_S = 0.5
DEFAULT_REACH_MAX = 3
# 4. A repeating hit's number on us with its ground art on our tile (P24, P4): a number over us within
# DEFAULT_P24_ART_S after a ground item was put down on our own tile (or DEFAULT_P24_LAG_S before it), with an awake
# monster of a type whose hit centred on its target comes again (REPEAT_BURSTS: a scenario `burst`, `center` "target",
# `repeat` 2+, a radius, not `homing`) within its reach of us: our tile is a ground mark of that radius for the rest of
# its repeats (GROUND_MARKS "<type>'s repeats": mark_due, so the stand-off steps off it ahead of the potion, the song and
# the vet supplies; spray_wait, the routes). For the hits a rule believed on a pet that came down on Logan himself: the
# fungaloid's spores (its art on its target's tile, three numbers 0.76 s apart on each of us within 2 of it), the raw
# fire's fire rain (fireballs onto the tiles within 1 of its target, a number with each landing), and the silicite's
# shards where its cue went unseen (run review hunt-20261217-170930-113f finding 1 (b): live 17:12:47.60 the first crash
# on Logan's own tile with its art 0x6DFF, then two more and 14 bleed ticks while he stood there drinking and vetting).
# Not the types whose repeats follow their victim (the idols' homing bolts, the gargoyles' spray, radius 0): no tile to
# leave. A tile already marked isn't marked again.
DEFAULT_P24 = True
DEFAULT_P24_ART_S = 1.0
DEFAULT_P24_LAG_S = 0.3


def _repeat_bursts() -> dict:
    out = {}
    for sc in aggro.scenarios():
        for kind, sps in (sc.get("specials") or {}).items():
            for sp in sps if isinstance(sps, list) else ():
                if not isinstance(sp, dict) or sp.get("kind") != "burst" or sp.get("center") != "target" \
                        or sp.get("repeat", 1) < 2 or (sp.get("radius") or 0) < 1 or sp.get("homing"):
                    continue
                rest = (sp["repeat"] - 1) * sp.get("repeat_s", 0.0) + TARGET_EMOTE_MARGIN_S
                old = out.get(kind, (0, 0, 0.0, 0))
                out[kind] = (max(old[0], sp["reach"]), max(old[1], sp["radius"]), max(old[2], rest),
                             max(old[3], sp["repeat"]))
    for kind, (_reach, radius, rest, n) in out.items():
        GROUND_MARKS[f"{kind}'s repeats"] = (None, None, 0, radius, rest, f"{n - 1} more within {rest:.1f} s",
                                             f"the {kind}'s repeating hit")
    return out


REPEAT_BURSTS = _repeat_bursts()   # {kind: (reach, radius, seconds of the repeats left after one, repeats)}
PROVOKE_FIRST = "pairs"       # bard(): provocation before the discord when two monsters are in the fight ("pairs"; the
#                               user on Tidal Tomb's level 2: "I'm generally able to keep the mobs provo'd onto each
#                               other"; simulator 2026-10-26: level 3 runs with a death 12 -> 5 of 24, Maus 3 5 -> 2 of
#                               48), or only a sprayer onto its neighbour ("sprayers")
# ...its victim not only one in the fight (Team.provoke_victims): "any" monster in our sight within BARD_RANGE and
# PROVOKE_PAIR_R of the incited one, idle or awake; "awake": war mode only; "fight": the fight's alone (before 2026-12-20).
# User 2026-12-20 (Winterlands): "it's had plenty of opportunities to provoke mobs onto each other and it's just walking
# around instead". Playbook P20. PROVOKE_EARLY: the target onto its neighbour before the pets reach it (provoke_early).
# --winterlands only. Built, off: the simulator showed no gain and 4 runs with a Logan death against 0 in 140 (docs/SIM.md
# "Provoking more: built, off")
PROVOKE_WIDE = "fight"
PROVOKE_PAIR_R = 6
# A pair's members are not only the fight's own (Team.others: on us, or in war mode within PET_NEAR 1 of a pet hurt
# lately) but any monster in war mode within PROVOKE_ON_PETS_R of a live pet (its melee reach + 1 where farther) in
# nobody else's fight (Team.provoke_pool), every dungeon. User 2026-12-20: "when there are 2 mobs we could provoke ...
# they're already aggro'd on the pets ... the runner seems to often be peacemaking them instead of provoking them onto
# each other". Live 2026-12-20 (tasks hunt-20261220-005701-ddc2, -014358-f821, -114001-e9bf, -115911-f669; captures
# 20261219_230549, 20261220_113238 replayed at each skill): 19 of 207 Peacemakings went at the target with a second
# awake monster within 10 of Logan and 3 of a pet, the reach-2 swingers (ironscale grouper, voidfin, frenzyfin) standing
# 2 off the pet they fight and one coming on 3 off, or 1 off a pet not hurt yet: none "in the fight", so no pair.
# PROVOKE_ON_PETS: the switch (run.py --set tamer.PROVOKE_ON_PETS=False: the fight's own alone, as before). On at the
# user's call over the simulator's: Tidal Tomb level 3, 128 runs, runs with a Logan death 33 -> 35, value an hour -2.8 %,
# provocations +31 % (docs/SIM.md "Provoking the monsters on the pets")
PROVOKE_ON_PETS = True
# A provocation ends with the death of either of the pair (the simulator's World clears the survivor's provoke;
# [INFERENCE] live too: the survivor has no one left to fight): Team.on_kill ends the survivor's calm. Before,
# the runner held it calm for the rest of the provocation's 40 s, no bard skill at it and the care counting it harmless.
# Simulator, Tidal Tomb level 3, 128 runs (seeds 17-144): runs with a Logan death 35 -> 33, value an hour the same
PAIR_END_ON_KILL = True
PROVOKE_ON_PETS_R = 3
PROVOKE_WIDE_HITS = 0.0       # ...only while the incited one has this share of its hits left (none for a dying one)
PROVOKE_EARLY = False
# A fight with --vet-range 4+ (the Healer's Codex "Without Borders"): stand SPACING_R from the pets and from
# what fights them, every pet within --vet-range - 1 (user 2026-10-15: "Since our healing distance is 5 now I
# don't see a good reason to be standing next to the tank while it's fighting"; live 20261015_115604 12:08:53
# an apparition that had blinked out came back on the gravebug's tile and hit Logan 2 tiles off, -46).
SPACING_R = 3
SPACING_STEPS = 4
SPACING_REPEAT_S = 1.5
SEEK_LOOSE_R = 15             # an awake monster no pet is on this close: the step off the tank goes no nearer it (spacing)
SPACING_ON_US = True          # the step off the tank mid-channel too with a monster on us (Team.spacing); a switch for the
#                               simulator
# The way of that step too out of every awake melee monster's swing (its reach + 1; from one that reaches us here farther off
# at once), any way when there is none, and the walk round their keep (around_melee; playbook P2). Live 2026-12-27 20:02:20
# (hunt-20261227-195643-72a9, Tidal Tomb level 2) "keeping off the tank: (6842, 2020)" from beside a scourgeon went round
# it, 1 off and then 2 off it and a kelpdweller: its jaws -25 and a Pressure stack. A switch for the simulator
SPACING_WAY = True
# An awake monster that fights in melee (no caster, no ranged monster) and isn't on us (Team.melee_zone): the walks'
# tiles (to_pet's vet tile, the dip, the duck, the reposition, the step off the tank) keep its melee reach
# (aggro.melee_reach) + MELEE_MARGIN off it, 3 at least, as an area hit's reach is kept (ClearOf). Live 2026-12-12
# 16:24:43-16:25:16 (hunt-20261212-161224-46a8, Tidal Tomb level 3) a greater frenzyfin (reach 2, its spin on all within
# 2) fought the pets from 2; the vet walks and dips stood Logan 7, 5, 5 and finally 3 off it, never weighed; LayMore died
# 2 off it and it turned on Logan 3 off: -29, -33, -32, -36, dead in 2.7 s (docs/NOTES.md "Tidal Tomb level 3: first
# live run"). No tile in the vet supplies' reach of the pet out of it: no walk in ("staying out of it")
MELEE_KEEP = True
# The approach to a target the pets haven't engaged waits while they fight another (HuntLoop.pets_busy; fight), and the
# walk back to the pets (rejoin) goes to the vet tile out of the area hits and melee keeps round them: live 2026-12-12
# 19:48:16-34 (hunt-20261212-192913-259c, Tidal Tomb level 2) "toward a target: route 57 steps" took Logan 12 off the pets
# fighting a biolumen shellpod by the astral zoa we targeted, and the walk back ended at (6850, 2029), 1 off Bussin in the
# zoa's reach round him; 87 -> 27 (test_sim test_pets_fighting_hold)
PETS_BUSY_HOLD = True
REJOIN_CLEAR = False          # off (2026-12-12): level 2 XP, 16 runs, damage on Logan 419 -> 572 an hour with it on top of
#                               PETS_BUSY_HOLD, and test_ossuary_hunt seed 1 died with both on; the live end tile (6850, 2029)
#                               moved only 3 -> 2 into the zoa's reach in the replay
REJOIN_SHOT = True            # ...and from out of the shot of an awake shy monster (a caster or shooter, aggro.shy) that
#                               reaches the pet: to the tile within --vet-range - 1 of it out of every such shot and area
#                               hit's reach, by tiles out of the shots (rejoin_shot); none: no walk, held out of it while
#                               the pets fight (the vet walks are to_pet's and the dip's), 'All Follow Me' after
#                               REJOIN_SHOT_HOLD_S with no fight of theirs or at once for a leave (gather_pets). Not while a
#                               pet is below --pet-leave-at (the shortest walk). Playbook P8, P10, P5. Live 2026-12-19
#                               13:40:28 (hunt-20261219-133617-976d, run review finding 3) "back to ScarletUOhansson at
#                               (6852, 2059) (10 tiles)" from 13 off an awake combustive zoa, out of its shot, to (6853,
#                               2059), 5 off it and 1 off her: its scorch -34. A switch for the simulator
REJOIN_SHOT_HOLD_S = 10.0
# ...and where that shot reaches the way there though not the pet (rejoin_shot): to a tile by the pet round the shot, the
# shot's tiles in the routes' costs for the walk (Mover.avoid "rejoin_shot"); no way round: 'All Follow Me' at once with no
# fight of theirs. Live 2026-12-26 09:48:55-56 (hunt-20261226-093631-e5ea, run review finding 3) "back to ScarletUOhansson
# at (6854, 2065) (9 tiles)", she out of an awake combustive zoa's sight, the walk from (6863, 2061) through the line of it
# at (6859, 2065): -29. Playbook P10, P5. A switch for the simulator.
REJOIN_WAY = True
MELEE_MARGIN = 2
FIGHT_LINGER_S = 8.0          # a fight counts this long after its last monster left the view (one blinking back)

# Aggro (aggro.py): a better tile in a fight
REPOSITION_S = 3.0
REPOSITION_STEPS = 2
PEEK_STEPS = 4                # bard_step's peek at a target not on us: this far (live 23:31: the fight seen 4 steps off)
# The bard skills' delay (user 2026-11-15, docs/NOTES.md "Shadowspire Cathedral: the bard skills' delay"), each its own
# switch for the simulator (run.py --set tamer.NAME=False): Discordance at every other monster on the pets before a
# Peacemaking or Provocation at the target (bard_target); bard_step mid-channel, and off only a fighting monster's melee
# instead of the fight's spacing
DISCORD_OTHERS_FIRST = True
BARD_STEP_MID_CHANNEL = True
BARD_STEP_MELEE_ONLY = True
# docs/NOTES.md "Tidal Tomb level 2: dead to a frenzyfin from 2 tiles" (2026-11-24), each a switch for the simulator:
# a target on a pet is a fight ('All Kill' at one the pets leave alone; no PIN_S drop), and no peek step while another
# monster is on us
PET_HIT_KILL = True
PEEK_ON_US = False
# bard_step never onto a tile in the shot of an awake shy monster ours to keep out of (shy_threats, its pets-side exemption
# judged from the tile, as the cover's: cover_shot), the target included: seeing a caster is its sight of us, and a spell
# begun lands though we step back (P10, P20). Live 2026-12-16 01:55:56 (hunt-20261216-014104-377b, Inferno level 2)
# "infernal mage out of our sight: stepping to (7832, 2262)", its shot -28 before the Discordance failed, the cover back
# out at 01:56:00; 2026-12-15 20:26:48 (hunt-20261215-201614-e095, Ossuary level 3) the cover out of a phantasm's shot,
# then the step back into it to bard, its '*laments*' -33 from 10 off, the cover out again. Off: its batches (96 runs seed
# 17, against off) had Inferno level 2 runs with a death 0 -> 2 (Ossuary level 3 6 -> 3, mixed), and on it ends the peek at
# a blightmare or purger on the pets the user asked for on 2026-10-25 (test_sim test_bard_peek, test_bard_peek_corner);
# docs/NOTES.md "Review findings left by the nightly (2026-12-16)"
BARD_STEP_UNSHOT = False
# ...but never into the sight of an awake channeller (a target-centred burst that repeats: the hierarch's six ticks,
# CHANNELLERS) within its reach while it channels (its emote's window, TARGET_EMOTES) or with no pet nearer it in its
# sight there (we'd be its likely target). Live 2026-12-16 14:47:06 and 14:47:12 (hunt-20261216-144044-ce82, run review
# finding 4): "hierarch out of our sight: stepping to (5637, 1080)" for a Discordance, then for a Peacemaking, while it
# channelled; -15, -15, -16 at 6 off, 47/100, the cover back out each time. Its ticks follow its target wherever it goes.
BARD_STEP_CHANNEL = True      # a switch for the simulator
# ...nor into the shot (sight and reach, shot_sees) of the bard target itself when it is a caster with a target-centred
# burst of reach BARD_HELD_REACH or more (aggro.shy, a TARGET_AREA_FAR entry, not an AT_PETS type: the giant zoas, the
# drowned mariner, raw fire, the hierarch) that the pets hold (it fights them: pet_attackers) while every pet is alive
# at TO_PET_CASTER_AT or more: the song is worth less than its spells on Logan, so it is played from where we stand or
# not at all (playbook P20, P10, P5). Live 2026-12-19 13:05:59 (hunt-20261219-130056-6097, Tidal Tomb level 3, run
# review finding 1): out of a giant astral zoa's sight 14 off, the pets on it at 88 and 83 %, "giant astral zoa
# 0x00051293 out of our sight: stepping to (7166, 2194)", 10 off in its sight; the Discordance landed, the cover walked
# him 6 tiles nearer it, -36 and -35 there (43 % of the run's damage). Not the corpse purger's or blightmare's (no
# target-centred burst): the peeks at them the user asked for (2026-10-25, test_sim test_bard_peek, _corner) stand.
# Off: the simulator has no such turn (a bard act draws no threat once a pet has hurt the monster, sim World._act) and
# sees only the songs lost: Tidal Tomb level 3, seeds 17-96 (80 runs), runs with a death 25 -> 24, value an hour
# -0.8 %, on Logan 362 -> 396 an hour (docs/SIM.md "Tidal Tomb level 3: the bard step and the cover at a held giant
# zoa (2026-12-19)"); on once the captures settle the turn (docs/NIGHTLY_TODO.md giant-zoa-discord-aggro)
BARD_STEP_HELD = False        # a switch for the simulator
BARD_HELD_REACH = 11
# ...and in Winterlands never into the shot (shot_sees) of the bard target itself when it is an awake shy caster (the
# wintergrip): the song isn't worth its bolt. Run review hunt-20261221-223719-7293 finding 1: 4 of its 9 casts on Logan
# (up to -47, 207 an hour, the run's second source) came within a second of "to see the bard target: arrived" 2 tiles
# into its sight 12 off (22:39:58, 22:56:48, 23:13:18, 23:41:29). BARD_STEP_UNSHOT stays off elsewhere (its Inferno batch)
BARD_STEP_TARGET_SHY_WL = True
# Hurt, the same anywhere at one not on our pets: live 2026-12-24 19:35:54 (hunt-20261224-192936-0025, Tidal Tomb 3) at
# 57 hits, "giant astral zoa out of our sight: stepping to (7120, 2096)" into its sight 10 off for a Discordance: -48,
# dead. At one on the pets too: 192 simulated runs, 55 played differently, pet deaths 61 -> 74, no gain
BARD_STEP_HURT_UNSHOT = True
# Nor nearer an awake melee monster that no pet holds yet (pet_attackers), to within its keep (melee_reach + MELEE_MARGIN)
# and BARD_STEP_COMING_X more: it is coming, and it comes past the pets at him (playbook P2, P3, P20). Live 2026-12-27
# 19:46:36 (hunt-20261227-191651-c8d6 finding 2, Tidal Tomb level 2's arrival) "razorfin out of our sight: stepping to
# (6835, 2081)", from 4 off it to 3, it closing: its swing -27 and spin -31 within 0.7 s, 48 of bleed, the song cancelled.
# Tidal Tomb 3, 96 paired seeds: runs with a Logan death 9 -> 7, damage on him 331 -> 309 an hour, value as before
BARD_STEP_NO_NEARER = True    # a switch for the simulator
BARD_STEP_COMING_X = 2
# Three steps the song isn't worth (playbook P10, P20), BARD_STEP_HELD's narrow form (nightly 2026-12-26), each only for the
# step, the songs from where we stand go on:
# - into the shot of a monster that the cover or the reposition walked us out of within BARD_LEFT_S (left_shot), unless a
#   pet is below BARD_LEFT_PET: live 2026-12-25 15:11:43-45 (hunt-20261225-151014-e2c3 finding 2) "cover: the drowned
#   mariner shoots us here; to (6849, 2084)", a second later "out of our sight: stepping to (6845, 2082)", its shot -32 on
#   the way; the same shuttle 15:15:13-23 at a giant astral zoa and 15:17:47-50 at a giant combustive one;
# - to a target already discorded and at BARD_DOWN_AT of its hits or less, or from out of the wide area hits round the
#   pets (area_zone `far`: a zoa's volley, 7 off them) into one: live 15:34:02 (hunt-20261225-153133-56f1 finding 4) out
#   of the stand-off 7 off the pets to 6 for a Peacemaking on a scourgeon they had down in 4 s; the volley of a combustive
#   zoa 14 off him, 8 off them, went at all three: -35;
# - within the reach + 1 of another awake caster or ranged monster that no pet is on, whatever our map's sight says.
# Off: no batch on Tidal Tomb 3 met the rule for keeping it (docs/SIM.md "... the night's rules together")
BARD_STEP_SAFE = False        # a switch for the simulator
BARD_LEFT_S = 10.0
BARD_LEFT_PET = 0.5
BARD_DOWN_AT = 1 / 3
REPOSITION_GAIN = 1.0         # a caster's sight less, or a tenth of an idle monster's weight
# Three bounds on the reposition (run review hunt-20261226-084514-34cc finding 2, Tidal Tomb 3: 12 of its 16 there named
# only a monster that shoots at the pets), each a switch for the simulator:
# - an AT_PETS kind with a pet of ours in war mode nearer it than the tile, that hasn't shot us lately (shot_on), counts
#   neither as a caster at that tile nor in its stand_score, as in the cover's rules (playbook P2, P8). Live 09:11:22-36
#   five one-tile moves between (6848, 2013) and (6848, 2014), in and out of an astral zoa's sight, the bard step back
#   in each time; 09:10:08 below
REPOSITION_AT_PETS = True
# - no tile deeper in the reach of the hits round the pets (area_zone `far`: the zoas' volley, 7) than here: live 09:10:08
#   "astral zoa ... 8 tiles off can cast at us here; to (6848, 2043)", from 7 off both pets to 5, its volley -31 (P2)
REPOSITION_NO_DEEPER = True
# - no tile nearer an awake caster or ranged monster that no pet fights, within its reach there whatever our map's sight
#   says, than here: live 09:07:16 from 7 off a drowned mariner to 3 off it, out of the zoa's sight that its pets held (P5)
REPOSITION_NO_NEARER = True
CASTER_R = 12                 # a caster in war mode this close in sight is casting at us (live 2026-10-19 19:54:43-57 a
#                              blightmare cast at Logan from 12 tiles, -21..-28 and disease; loop_hunt.CASTER_REACH stays 10)
CASTER_STEPS = 4              # ...and a reposition out of its sight goes this far
CASTER_CLOSE = 2              # (docs/SIM.md "The Ossuary: four run-review rules (2026-12-16)") a meleemage
#                              in war mode (it walks at us as it casts) counts from this many steps nearer us
#                              too: the reposition's tile and the steps off a puddle or fire (Team.casters_at `close`)
POPS_UNSHOT = True            # (docs/SIM.md "The Ossuary: four run-review rules (2026-12-16)") the steps off a puddle,
#                              a bubble or fire: the fewest casters' spells there first (a switch
#                              for the simulator)
POPS_HELD = True              # ...and never onto or through another mobile's tile, and out of the swing of a melee monster
#                              on us where a tile is (out_of_pops, out_of_fire; a switch for the simulator)
RANGED_R = 13                 # a ranged monster in war mode this close in sight is shooting at us (the purger's barrage: 12)
#                              Either one farther for a type whose shots were measured landing farther (shot_r,
#                              aggro.shot_reach: the witch harpy's 14, the volt wisp's 15)
TO_PET_CASTER_AT = 0.75       # to_pet: a pet at this share of hits or more isn't walked to nearer an awake caster or ranged
#                              monster, within its reach (live 2026-10-25 00:38:30, the tank at 92 %); 0.5 until 2026-10-25
#                              21:48:55-49:06 held GraveRobber at 56-64 % unvetted (user: "didn't use vet supplies on GR
#                              for quite a while even though he was ~70% health"); simulator: no change in deaths. 0.8
#                              until 2026-12-16: P3's "around < 75 %" (user Q5 2026-12-15); live 05:12:34
#                              (hunt-20261216-050641-e6a7) Bussin at 77 % took Logan from cover to 7 off an awake burning
#                              ash tree, 17 s in its volley, 142 on him. Inferno level 2, 96 runs seed 17: runs with a death
#                              0 -> 0, pet deaths 28 -> 21, on Logan 740 -> 750 an hour (docs/NOTES.md "Review findings left
#                              by the nightly (2026-12-16)")
TO_PET_NO_NEARER = True       # ...from inside that shot too, when the walk ends nearer the shooter and still in it (not a
#                               kind whose shots go at the pets, AT_PETS): being in its reach already doesn't make 5 off
#                               it as good as 13 (playbook P2, P3, P8). Live 2026-12-25 17:09:48 (hunt-20261225-164730-
#                               17c5) "to a hurt pet: FlUOrencePugh (94%) in reach from the wintergrip's shot, not a
#                               disease shooter: going in", from 13 off it to 5, its spell -38, a serpent -22 on the way
#                               out. A switch for the simulator
COVER_STEPS = 8               # cover: out of an awake purger's or blightmare's shot this far at most
COVER_S = 2.0                 # ...at most this often
COVER_NEAR_PETS = True        # ...and only to tiles within --vet-range - 1 of every live pet in view (no farther than
#                               now from one already beyond); none out of the shot: staying by them; not from a corpse
#                               purger's or blightmare's shot (aggro.SHOOTERS; user 2026-11-06: "Everything but
#                               purger/blightmare")
COVER_NO_NEARER = True        # ...but when the tile by the pets is nearer a shooter that sees us here and that the pets
#                               stand on (one within COVER_HELD_R of it, it fighting them: pet_attackers), every live pet
#                               at TO_PET_CASTER_AT or more: the best tile out of its shot no nearer it, however far from
#                               the pets, "(the pets on it: out the far way, not held by the pets)" (playbook P5,
#                               P2/P24: back out of its sight, not into the fight round it); none such: as before. Live
#                               2026-12-19 13:06:01-09 (hunt-20261219-130056-6097, run review finding 1): from 10 off an
#                               awake giant astral zoa, the pets on it at 83 %+, "cover: the giant astral zoa shoots us
#                               here; to (7161, 2189), 6 steps", 5 off it, where its shot hit him anyway; the next cover
#                               to (7161, 2188), 4 off: -36 and -35. A switch for the simulator
COVER_HELD_R = 2              # ...a pet this close to the shooter stands on it
COVER_STILL_X = 0             # ...but up to --vet-range + this from them out of the sight of a still sight-bound area
#                               hitter (aggro.still_area: the burning ash tree, its volley on each of us in its sight
#                               within 15) while every live pet is well (still_cover); a pet's vet threshold brings us
#                               back for the channel, and rejoin leaves us there. 0: off. Live 2026-12-16 01:26:52-01:27:03
#                               (hunt-20261215-235554-940b) "no tile out of its shot within 4 of the pets; staying by
#                               them", 11 s in its volleys 8-14 off it with the pets at 84 %+, 100 -> 44 (run review,
#                               finding 3). Off: with 3, Inferno level 2 (96 runs, seed 17, the live emote lag) the
#                               tree's volleys on Logan 57.6 -> 62.4 an hour, 43 far covers, pet deaths 16 -> 16; the
#                               pets are rarely all at --pet-heal-at 95 % in a fight, and each vet channel walks back
#                               into its sight (docs/NOTES.md "Inferno: the charge step comes after the landing")
COVER_HURT_FREE = True        # ...nor while the shot is taking our hits (below --heal-at, a hit on us within
#                               HIT_ON_US_S): any tile out of it, "(under fire at N/M: not held by the pets)". Simulator,
#                               Ossuary level 3 (160 runs, seed blocks 3001-3701, fight-via level 2, the two-layer room
#                               avoided, 3 zones): 12 of 14 deaths in the pillared hall north of the arrival, Logan a
#                               tile from the pets at 94-100 % in the sight of 3-4 casters aiming at him, "The pets are
#                               fighting a phantasm" through a hierarch's spell and its six ticks, 100 -> 0 in 5-7 s.
#                               The live 23:37 layout the bound was made for (sim/fight2337.py, 96 seeds): deaths 1 ->
#                               0, under 20 hits 25 -> 1 runs, farthest from the pets 4 -> 9 (median; live 20).
#                               Batches of 160, seed blocks 2001-2701, without -> with: Ossuary level 3 22 -> 14 runs
#                               with a death, Maus 3 33 -> 21 (its walk in through Maus 2's calamities)
COVER_UNHELD = ("witch harpy",)   # ...nor from these, out of their shot however far from the pets (since 2026-12-14):
#                               live 14:55:26-46 (hunt-20261214-145316-4913) four covers held by the pets ended 13 off a
#                               witch harpy, in its reach (14), and two harpies took Logan 100 -> 4 in 2.75 s (31, 33,
#                               32); 13:58:52-13:59:07 (hunt-20261214-125733-04ed) the same at 13 and 14 off two
#                               (docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)"). sim/fight1455.py,
#                               24 seeds, damage on Logan a replay: 13:58 (two harpies) 137 -> 0; any one harpy unheld
#                               too: 14:55 71 -> 24 but Petram 3 batches kills -3 %, a pet death and a pet left more
COVER_UNHELD_N = 2            # ...when this many of them shoot us here (one harpy: held by the pets as before)
COVER_HOLDERS = True          # ...nor from one whose shot holds us (aggro.shot_holds: the volt wisp's shock), one is enough
#                               (since 2026-12-14 evening): live 18:48:00 (hunt-20261214-174001-302b) "cover: the volt wisp
#                               (reach 15) shoots us here; no tile out of its shot within 4 of the pets; staying by them",
#                               then its shock held him there 3.1 s twice and 151 landed in 3.97 s, 100 -> 2; 17:59:19 the
#                               same after 'All Patrol' 13 off one, 108 in 4 s (docs/NOTES.md "Mount Petram: the volt
#                               wisp's burst and the day's shots on Logan (2026-12-14)")
TO_PET_HOLDERS = True         # to_pet: no walk into the shot of one whose shot holds us, as into a disease shooter's (the
#                               pet at --pet-leave-at or more): live 18:47:57 "to a hurt pet: AlaFlambe (78%) in reach from
#                               the volt wisp's shot, not a disease shooter: going in" walked Logan at 100 from 14 off it
#                               (out of its shot there 8 s) to 11 off, the shocks and spells above 1 s after he arrived
TO_PET_HOLD_AT = 0.7          # ...while the pet is at this share or more, and the cover from it (COVER_HOLDERS) not held by
#                               the pets only while every pet is: held to --pet-leave-at (0.2) the simulator lost AlaFlambe
#                               unvetted 94 -> 21 % -> dead in 25 s under an ankheg and a spider beside a wisp's reach
#                               (Petram 3, seed 31); released at 0.5 with the cover still unheld, the walk in and the cover
#                               out took turns (seed 110) and two melee monsters took her 49 -> 0 % before a channel landed
#                               (seed 128)
BACK_OFF_S = 2.0              # back_off at most this often
KEEP_OFF_S = 60.0             # ...and the purger it backed off from isn't sought this long (loop_hunt.SKIP_S)
# ...the clock each monster's own, and none for one our last back-off left the sight of that sees us first again (playbook
# P5, P10): live 2026-12-26 08:19:57-59 (hunt-20261226-081758-9dad, run review finding 2) the step back from a combustive
# zoa used the one clock up, the drowned mariner that saw Logan a second later got none, and he ran on 5 tiles in its
# sight ahead of the pets: awake on him, -16. False: one clock for all, as before.
BACK_OFF_EACH = True
# pull_check's stop in an idle shy monster's first sight holds till the walk's next tile is out of that sight or farther
# from it (Team.into_sight); one the back-off has no tile from lets the walk go on. The same moment: the way ran north past
# the mariner due east, 9 off at every step, and "no nearer than at the last look" passed for the way out (playbook P5).
WAY_OUT = True
# A fought leg's routes go round the first sight of the idle shy monsters backed off from (kept_off) where there is a way
# (Team.leg_round, Mover.avoid "leg_kept"), as the crawl's do (Crawl.kept_tiles); none, or faced: through, as before. Live
# 2026-12-26 09:48:51-53 (hunt-20261226-093631-e5ea, run review finding 3) the leg backed off from a combustive zoa,
# walked the same route onto the same tile 2 s later and woke it; the way east past it was clear. 54 second back-offs from
# the same monster within 6 s since 2026-12-19 (playbook P5, P10).
LEG_ROUND = True
# pull_check stops on the last tile out of what an awake monster throws, not the first in it (Team.shot_ahead; playbook
# P2, P16): a step before an awake shy one's shot, for SHOT_STOP_S with no kill between (then into it, the cover's and
# COVER_LEG_REPEAT's as before), and a step before the reach round another player's fight (their_fights) where the route
# has no way round it, for THEIRS_STOP_S. Live 2026-12-26 09:47:39-50 (hunt-20261226-093631-e5ea, finding 2) "holding
# here: would wake 0.4 more onto 5.3" held Logan 11.5 s on the first tile inside an astral zoa's volley round a blue
# player; the zoa died at 09:47:58. A switch.
SHOT_STOP = True
SHOT_STOP_S = 10.0
THEIRS_STOP_S = 20.0
AHEAD_STOP = True             # pull_check's stop a step before an idle shy monster's first sight (shy_ahead), not on the
#                              tile in it: live 2026-12-16 17:38:24-28 and 17:46:44-51 (hunt-20261216-173348-4685,
#                              -173934-4085) the patrol and the corpse walk stopped for "a hierarch would see us" only
#                              after the step into its sight, back off, the route again, four times; it woke on Logan both
#                              times, dead
AHEAD_REPEAT = 3              # ...at most this many stops (one each AHEAD_COUNT_S) before one with no kill between: no
AHEAD_COUNT_S = 5.0           #    other way on, so the walk goes on into its sight and back_off's rules take it as before
BACK_OFF_REPEAT = 3           # ...and in a fought leg (HuntLoop.walk_in_fought: it must arrive) from one this many times
#                              with no kill between, the pass by it (Team.pass_by), else on past it, the pets on guard
#                              (live 2026-10-29 18:13:23-18:14:28, hunt-20261029-180419-d505: the oxygen leg's route into
#                              a soulcatcher's sight, back off, the route, ... 18 times, its 'All Patrol' refused)
COVER_LEG_REPEAT = 3          # ...and in a fought leg, covers from an awake one's shot this many times with no kill between,
#                              then on past it, the pets on guard (faced; cover and pull_check skip it): live 2026-12-12
#                              15:06:58-15:07:54 (hunt-20261212-145744-25cc) the oxygen leg's walk to the stairs up stopped
#                              in an awake soulcatcher's shot ("holding here: an awake soulcatcher would see us"), the
#                              cover stepped back out of it, the walk in again: 12 rounds in 56 s at 470+ s under water
BACK_OFF_HOLD_S = 10.0        # ...and on the hunt level, backing off from one for this long with no kill between: on past it
#                              the same way (live 2026-11-24 23:26-23:28 and 2026-11-25 00:07-00:21, hunt-20261124-230250-198d:
#                              an idle soulcatcher on the stairs south of level 2's arrival nook saw its only way out
#                              before the pets; ~490 back-offs in 9+ min, no spot for 'All Patrol', no step-back tile).
#                              120 s until 2026-12-12 (user: "much more about it being a waste of time, lowering our gold per
#                              hour"): 47 live Tidal Tomb runs spent 110 min of 57.5 h in back-offs past their first 10 s;
#                              the nook test the same at 10 s (the soulcatcher dead, Logan untouched), 96-run batches even
#                              (docs/PLAN.md "The back-off hold cut to 10 s")
# The step-in (user 2026-10-29: "'All Guard', walk up, then walk away from the mob slightly so the pets end up between
# Logan and the mob. Mobs take something like 1 or 2 seconds from seeing us to aggroing on whatever is closer to them,
# Logan or the pets"; measured the same day, docs/NOTES.md "Shooters' and casters' first target": the war flag 1.6-3.2
# s after the onset, then the nearest of us in its sight, a pet a tile or more nearer 47 of 49). One idle shy monster,
# the pets on guard: the step into its sight only with a step-back tile in reach before it can wake, out of its sight
# with a pet in it or a pet in its range and sight STEP_IN_GAP nearer it than Logan; then we hold there until its first
# act lands (Team.step_back, step_in, step_in_watch). No such tile: the back-off as before (STEP_IN_FALLBACK).
STEP_IN = True
WAKE_FLOOR_S = 1.5            # its wake no sooner than this after the onset (live 12 of 502 under 1.6 s, p5 1.67)
STEP_IN_MARGIN_S = 0.75       # the runner's planning before a walk's first step (live 0.35-0.74 s, capture
#                              20261029_100942 18:13:26-34) and its confirm: the walk back has WAKE_FLOOR_S less this
STEP_IN_STEP_S = 0.2          # a running step on foot (humanize.STEP_CADENCE_RUN)
STEP_IN_GAP = 1.0             # a pet this much nearer it (Euclidean): live a pet 1+ nearer took it 47 of 49, under a tile
#                              Logan 2 in 3 when he was the slightly nearer
STEP_IN_PET_MARGIN = 1        # ...that pet this much inside its aggro range (the simulator's pets trail a tile or two)
STEP_IN_SIGHT = 14            # its choice is among those of us in its sight within this (Euclidean)
STEP_IN_AREA_MAX = 2          # not at a monster whose hit on a pet reaches farther round it (TARGET_AREA's keep, AREA_R):
#                              the zoas, the purger, the master reanimator keep the patrol (user: "to keep the pets'
#                              area hits off" him)
STEP_IN_WALK = 4              # the walk up into its sight: this many steps at most
STEP_IN_WAIT_S = 10.0         # the hold for its first act (the wake's p90 3.2 s, a 1.5-2.7 s cast, a miss)
# ...or till it is in war mode with the fight visibly on: a number on it since the step-in with a live pet within
# PET_REACH, or a pet in war mode within STEP_IN_FIGHT_R of it. A miss on a pet left the hold to its 10 s with the pets
# already on it (live 2026-12-19 16:19:19-24, the chaos knight taking -152 ... -581 5 off Logan, the Discordance at
# 16:19:27; 6 such timeouts in the run: hunt-20261219-161551-c22a, run review finding 2). STEP_IN_WAIT_S stays for one
# awake with no pet near it. Not in apart's hold (its first hit's wait).
STEP_IN_FIGHT = True
STEP_IN_FIGHT_R = 2
STEP_IN_TRIES = 2             # step-ins at one monster with no kill between, then the back-off
STEP_IN_FALLBACK = True       # no step-back tile: the back-off from its first sight (False: none)
# The pass (a fought leg's way by an idle shy monster backed off from BACK_OFF_REPEAT times: Team.pass_by, pass_plan): one
# walk of up to PASS_WALK steps and turns planned with the pets followed step by step, its onset (one of us into its
# range and sight) with Logan's steps in its sight and no pet STEP_IN_GAP nearer within the step-in's budget after it
# (an onset again after its clock stops: nobody in its range and sight), to a tile out of its sight or STEP_IN_GAP farther
# from it than a pet in its range and sight. The steps before the onset are walked first and the pets let close up
# there, then planned again. No such walk: on past it as before (faced). Before it the leg went straight past a drowned
# mariner beside level 2's way to level 3, the pets 2 tiles behind, and it woke on Logan 1 tile off (test_walk_in_fought)
# Off by default (user 2026-10-30): level 2 careers, 3 blocks of 144 runs, runs with a death 56 -> 71 with it (19 -> 22,
# 19 -> 26, 18 -> 23), equal with --fresh (13 -> 13); the cause in later runs is untraced (docs/PLAN.md). On past as
# before; test_walk_in_fought turns it on to keep the mechanism checked.
PASS = False
PASS_WALK = 12                # (8 left none from test_walk_in_fought's back-off tiles; 12 plans in ~0.02 s)
PASS_ROUNDS = 3               # the walks to a pass's onset at one monster, then the whole plan goes as planned
PASS_SETTLE_S = 2.0           # the pets' closing up before the pass is planned again, at most
# The pets in front (Team.front, front_stop; user 2026-11-11: "position the pets between him and the mob so that when it
# aggros 2s after seeing us, it attacks the pets and not him"): the step-in's walk for every idle monster that comes on,
# not only the shy ones. A walk stops a step before such a monster's range and sight (or we find ourselves in it), walks
# in until the trailing pets are in its range and sight and back past them (pass_plan `comes`), and holds there till
# it has taken a pet (step_in_watch).
FRONT = True
FRONT_WALK = 8                # the walk in and back: this many steps and turns at most
FRONT_TRIES = 2               # walks at one monster with no kill between, then the hold as before
FRONT_AHEAD_S = 2.0           # front_stop's monster is planned for within this long of the stop
FRONT_SETTLE_S = 1.0          # ...after the pets closed up to within a tile of us, at most this long
FRONT_SIGHT_MARGIN = 1        # Logan counts as in its eyes this far beyond its aggro range (the simulator: within it)
FRONT_PATROL = True           # no such walk: the pets sent to it ('All Patrol', patrol_pull), out of its eyes first (duck)
FRONT_PACK = True             # ...at one of a pack: the others may see the walk, within --pull-budget, the pets first
FRONT_AREA = True             # ...none at one whose hit on the pet it takes reaches past STEP_IN_AREA_MAX round it
#                               (TARGET_AREA's keep: the boiler's cast): the patrol, from a tile past its range + 1
#                               in each one's eyes at its end (pass_plan `pack`)
# Out of an idle monster's eyes while the pets are busy (Team.duck): front's rule where the pets can't be put in front
DUCK = True
DUCK_STEPS = 4                # a tile out of it within this many steps
DUCK_S = 1.0                  # at most this often
# ...and from one monster at most DUCK_REPEAT times with no kill between, then on past it (Team.duck, `ducked`): with a
# pet stuck apart the walk out and the duck took turns. Simulator 2026-12-12, test_ossuary_hunt seed 1: GraveRobber
# stuck 9 off, "to the moongate: route 52 steps", "duck: the idle sand muck ... 9 off, no pet nearer; to (5621, 1110)"
# and back, 44 ducks in 10 min; the leave timed out (600 s + 180 s)
DUCK_REPEAT = 3
# ...and with no tile behind the pets, --winterlands: 'All Kill' at an idle one this close at once, then a step away from it
# (Team.duck_kill): it takes us in about 2 s, and waiting for its war mode gave it the first shot. Run review
# hunt-20261223-132432-3976 finding 1: live 2026-12-23 13:33:20 a winter wolfrider 5 off (60 on Logan, the run's low of 40),
# 13:43:58 an enforcer 3 off (54), 13:49:47 one 2 off (~50): "no tile behind the pets within 4 steps", he stood there each
# time (P5, P7, P15). Not in a dungeon: 'All Kill' at an idle one there puts it on us (user 2026-10-21). 0: off
DUCK_KILL_R = 5
# ...the step away first, the order from there (playbook P5): live 2026-12-25 13:15:19 (hunt-20261225-125526-0afa) 'All Kill'
# at a winter wolfrider 5 off, the pets 9 off on a black ice, Logan 1.8 s on his tile for its cursor and answer, the volley
# there: 14, 14, 13, 10 (a switch for the simulator)
DUCK_STEP_FIRST = True
# A monster an ally or a hands-off player fights is theirs (HuntLoop.theirs, user 2026-12-21), but one hitting Logan gets the
# pets all the same (P7) and no call-off while it does: live 2026-12-23 13:49:52-56 (that review's finding 3) the pets were
# called off the enforcer carving him, "no 'All Kill' ... fight" 15 times, ~50 on him. A switch for the simulator
THEIRS_ON_US = True
# The step-in's hold apart from the pets (Team.apart): at a monster whose hit lands on everyone beside its target
APART = True
APART_SETTLE_S = 0.6          # 'All Stay' once the pets closed up on us, or this long into the hold
APART_STEPS = 3               # the tile apart from them within this many steps
APART_FAR = True              # ...for a type only TARGET_AREA_FAR has too (its first hit, whatever its period: the net;
#                              docs/SIM.md "The Ossuary: four run-review rules (2026-12-16)")
# ...and at a SLAM_WAKE sprayer (the earth elemental) out of its first slam's reach toward the pets it wakes on (slam_shape:
# its cone toward each, SPRAY_LAG longer, and its own ring) within this many steps: the front leaves Logan a tile behind
# the pets on its line, 9-11 off it, and its first slam comes 0.3-1.15 s after its war flag, 1.0 s more at 12 (docs/NOTES.md
# "Time Dungeon: the slam still found Logan (live 2026-12-18 19:34-19:36)")
SLAM_APART_STEPS = 6
# ...and at a greater headless, whose first slam comes where the pets stand: only at what stands beside it, 0.3-1.0 s after
# its first swing, 0.59 s to the hit (nightly 2026-12-25, docs/SIM.md "Time Dungeon: the headless slams what stands beside
# it"; five captures, 103 slams: 95 of the 98 with anyone in view at one 0-1 off it). The front left Logan a tile from the
# pets on guard, who wait for it there and trail his step-out: 13 of its 15 slams on him live, 35 of 43 simulated, were
# the first since it woke, nearly all 1-4 off it. So (Team.slam_apart; P2, P5): 'All Stay', Logan MEET_KEEP off the tile it will stand on
# beside the pets, 'All Kill' at it once it wakes, and the hold there till that slam is past: its cue seen, MEET_HIT_S
# after its first number on a pet, MEET_WAIT_S after its war flag at the latest
SLAM_MEET = frozenset(("greater headless",))   # empty: off (64 runs under the live lags: its slam on Logan 542 -> 178 an hour)
MEET_KEEP = 6                 # its own 4, a tile of lag, a tile for the pet it takes shifting
MEET_STEPS = 7
MEET_HIT_S = 1.8
MEET_WAIT_S = 7.0
# bard_others: no skill at a monster on the pets that hasn't been hurt lately (engaged) unless it is on us. Our skill
# at one no pet has hurt yet puts it on us (user 2026-10-12: an aggressive act of ours puts the mob on us; the first
# trip: of 14 monsters our act reached after the pets had damaged them none hit Logan, of 7 it reached first, 3 did;
# the simulator's World._act). Simulator, Tidal Tomb level 2, 144 runs: 128 an hour on Logan from monsters that turned
# to him on such an act ("Discordance at voidfin ...: on the pets, not the target", then the voidfin on him, -107)
BARD_OTHERS_HURT = True
# ...and a hit on one of a provoked pair of ours is its partner's, not the pets' (Team.hurt_watch, pets_hurt)
BARD_PAIR_HURT = True
PAIR_LINGER_S = 2.0           # ...until this long after the provocation's end
HOLD_S = 5.0                  # hold this long for an idle monster that sees us (live 16:12 run 2026-10-17: 11 of 13 within
                              # 10 tiles woke in 0.5-3.5 s; captures: a 10-tile crossing to war mode in 1.4-2.6 s, median
                              # 2.2, n=188, docs/SIM.md; 10 s until 2026-10-24: one that never woke cost the full 10 s)
HOLD_R = 10                   # ...for one within this many tiles (the 16:12 run: none at 12-13 came)
# An awake monster that fights no one else (in war mode, not on us or the pets, elsewhere None) is coming at us: no walk
# toward it (Team.coming): the hold goes on (hold_reason), the fight's approach waits and an approach under way stops,
# while it has come nearer in the last HOLD_S (its first sight awake counts as nearer), so it walks into the pets on
# guard (playbook P5, P15). Live 2026-12-16 21:07:45-48 (hunt-20261216-210157-0554, Cavernam level 3, run review
# finding 2): "holding here: ... letting it come" for an idle white wyrm 10 off ended as it woke (the hold read idle
# ones only), the patrol and the fight's approach ("toward a target: route 3 steps") walked Logan to 5 off it, 9 ahead
# of the pets on guard, and its breath took him alone, -31. One that stops coming is approached as before; PIN_S drops
# one that never fights.
COMING_HOLD = True            # a switch for the simulator
AT_ONCE_NEAR = 6              # an "at once" stop within this of one in the last AT_ONCE_S: the way on, go
AT_ONCE_S = 120.0
PULL_STEPS = 3                # a pull spot within this many steps
# "All Patrol" at an idle corpse purger (Team.patrol_pull; live demo 2026-10-18 17:55-18:00, docs/NOTES.md "All
# Patrol"): the pets run to a ground tile and attack an idle monster 1-3 tiles from it; the purger then shoots them
PATROL_R = 14                 # a purger this close to us
PATROL_MAX_R = 11             # a spot this close to us (live: accepted at 4-11; nothing farther tried)
PATROL_SPOT_R = 3             # ...and this close to the purger (live: they took monsters 1-3 off the spot, the demo's
                              # purger 3 off with Logan 14 from it; 2 until 2026-10-25: then a back-off to 14 left no
                              # spot in reach)
PATROL_CLEAR_R = 4            # ...with no other monster this close to it
# ...nor an idle one but it with the pets' fight in its range and sight: a pet may fight it from any tile within
# PATROL_FIGHT_R of it, on any side (patrol_spots). Live 2026-12-12 16:24:36 (hunt-20261212-161224-46a8, Tidal Tomb
# level 3) the spot (7156, 2144), 3 from a giant combustive zoa, was clear; AlaFlambe fought the zoa from (7156, 2140), 4
# off it and the spot and 9 off an idle greater frenzyfin (range 10), which woke on her at 16:24:40.8 and killed both
# pets, then Logan (docs/NOTES.md "Tidal Tomb level 3: first live run"). Capture 20261212_135714: AlaFlambe's casts
# (action 4, n=3130) came within 5 of the nearest awake monster 53 % (2 or more off it 92 %), LayMore's swings within 2
# of it 92 % (n=1172)
PATROL_FIGHT_R = 5
# ...but those the pets take on with it (fight_eye): an area hitter whose hit reaches no farther round it than this
# (AREA_R: the corpse purger 3, the bound soul 2) and a shy shooter that casts no spells (the purger), each worth up to
# PATROL_EYE_W (aggro.weight: the purger 1.28, the bound soul 1.79; the Tidal Tomb fins 2.3-3 stay out), together up to
# PATROL_EYES_W (--pull-budget's 3.0 until 2026-12-13). User 2026-12-13 (Maus 3, the patrol walked away from two purgers
# and four bound souls): "It's fine for our pets to fight 2 purgers and a bound soul, they can handle it". The live
# cluster's near purger had the other purger and four souls in its fight's sight (8.4: fight_eyes counts every tile
# within PATROL_FIGHT_R; the pets woke one or two at a time in sim/fight0337.py, 143 of 144 killed in 24 seeds, no
# death). Simulator, Maus 3, 98 runs (docs/SIM.md "Maus 3: the patrol at a purger's neighbours"): 3.5 kills/h 131.3,
# 9 and no limit alike 136.6 (before 126.1), deaths 14 -> 13, damage on Logan 1,120 -> 928 an hour
PATROL_EYE_AREA_R = 3
PATROL_EYE_W = 2.0
PATROL_EYES_W = 9.0
# ...and at a monster whose hit lands round its target (TARGET_AREA_FAR's keep, the zoas' volley: 7), not while we
# stand within keep + PATROL_FIGHT_R of it (the reach its hit would have round a pet fighting it from any tile within
# PATROL_FIGHT_R): first back to a tile that far off it within PATROL_BACK_STEPS, out of every idle monster's first
# sight and area hit, with a spot in reach from there, by a route never nearer it (patrol_back); none: the patrol from
# here as before. Live 2026-12-12 19:46:00-12 (hunt-20261212-192913-259c, Tidal Tomb level 2): an astral zoa came into
# view 4 off, 'All Patrol' to (6840, 2006), 1 from it; AlaFlambe fought it from 2 behind Logan, Bussin on it, no tile in 6
# steps clear of the volley's reach round them, and the stand-off's shallower walk took -42 (docs/NOTES.md "Tidal Tomb
# level 2: stand-off hops with the pets on follow"). A switch for the simulator
PATROL_FAR_BACK = False       # off (2026-12-12): level 2 XP, 16 runs, 5 walks back, damage on Logan 419 -> 437 an hour, no
#                               gain; the 19:46 layout had no tile far enough back (test_patrol_far_back turns it on)
PATROL_BACK_STEPS = 8
PATROL_BACK_IN_RANGE = False  # ...also with us already in its wake range and sight (aggro.View.wakes): off, the patrol
#                               at once as before (the 19:46 layout less the two idle monsters south, 12 seeds of 45 s:
#                               on, the walk back 8 steps every seed, 119 -> 256 on Logan, the zoa alive 1 -> 4 of 12)
PATROL_WAIT_S = 10.0          # the pets on it by then (live: 3.5 s for 11 tiles), else called back and passed over
PATROL_NOTE_S = 30.0          # patrol_note: the same reason for no patrol logged again after this long
# A patrol refused at an idle monster for an idle one that would see the pets' fight there (patrol_spots' fight_eye)
# holds for every monster until its cause changes (patrol_hold: the refused one woken, dead, gone past PATROL_R, or no
# eye on its fight any more). Live 2026-12-19 21:13:01-07 (hunt-20261219-203304-a3c8, run review finding 2, Tidal Tomb
# level 2): "no 'All Patrol' at the combustive zoa ... in the range and sight of the idle scourgeon", then 'All Patrol'
# at a drowned mariner 14 off past it, the pets 11 tiles away, Logan left 9 off the zoa, a lighthouse shellpod and the
# scourgeon, which came on him 8 s later (59 + 35); seven monsters awake in the room within 70 s. Built, off (with
# LOOT_PETS_CLEAR, level 2 runs with a death 2 -> 4 in 64 simulated runs); on since 2026-12-24: alone, 112 runs off
# against 112 on (levels 2 and 3), 16 -> 16 with a death and more value an hour (docs/SIM.md, as LOOT_PETS_CLEAR's)
PATROL_HOLD = True
# ...and an idle monster seen this lately whose tile has left the view (18 tiles) still counts among the eyes on a fight
# (fight_eyes). Live 2026-12-23 23:36:49-54 (hunt-20261223-232703-2cd5, run review finding 1, Tidal Tomb level 3) "no
# 'All Patrol' at the drowned buccaneer ... in the range and sight of the idle giant toxic zoa", 4 s later, the zoa 20 off
# and out of view from 3 steps back, 'All Patrol' at the same buccaneer: both pets fought it 6 off the zoa, three pet
# deaths, 101 on Logan. 0: only what is in view
PATROL_EYE_KEEP_S = 60.0
# ...and a walk to the spot from us at most this many steps longer than its distance (patrol_pull: the pets walk
# there). Live 2026-11-26 23:04:21 (Mount Petram level 3, hunt-20261126-224331-cc00) the spot (5716, 2817) by a witch
# harpy was 12 off across a creek in sight, 57 steps round by the walk rules: AlaFlambe stuck at 9 tiles, the patrol
# timed out and the run walked back for the pets (user: "trying to patrol pets across a creek it can't cross")
PATROL_DETOUR = 6
# A forgotten soul's spell leaves fire (0x6D70, hue 0x08D8) on the tile it hit, 5.4-5.7 s (7 in capture
# 20261014_210020: 6 under the gravebug it tanked, 1 under the phoenix, at the instant of a 13-20 hit).
# None of them hurt anyone standing on or beside it (the phoenix 5.7 s on one, Logan beside it), but the
# user doesn't stand in it (2026-10-14: "learning not to stand in fire cast by a mob like the forgotten
# souls"): never a tile to step to, costly to route through, and stepped off when we stand on one.
FIRE_GRAPHICS = frozenset([0x6D70])
FIRE_STEPS = 2                # a tile out of the fire within this many steps
# A fire field (0x398C-0x399F, the spell field's art, in FIRE_FIELD_HUE) put on the tile of each of us a fire hit lands
# on [INFERENCE: an ossuarian pyromancer's fireball: live 17:23:55.33 its 0x36D4 at Logan 0.5 s before, the field on his
# tile and the pets' with -23, -10, -14], and standing on it burns: 1-8 every 1.1 s for up to 6 s (docs/NOTES.md "The
# Ossuary: the anubite's blight, the firebrand's bomb, the pyromancer's fire (2026-12-15)"; 12 such fields under
# Logan in 7 captures, 53 small numbers on him while he stood on them, none once off). Live 2026-12-15 17:23:55-24:01
# (hunt-20261215-171318-3fd4) he stood on one through a vet channel, six ticks. Its tiles are fire's (fire_tiles).
# The same art in hue 0 (20 under Logan there, a player's field spell [INFERENCE]) put no number on him; but in Inferno
# the burning ash tree's volley leaves it in hue 0 under one of us it hit (0.5 s after, 5.4-5.7 s), and on one Logan
# took 2-11 every 1.07 s (48 numbers in capture 20261215_170803, none off one): fire in either hue since 2026-12-15.
# The boiler's boiling pools (BOILING_POOL in BOILING_POOL_HUE, 3 round where its cast lands, 5.4-5.8 s): Logan on one
# 5-10, then 3-11 every 1.07 s (32 numbers, none on the pets), fire too (docs/NOTES.md "Inferno: the boiler's cast and
# the burning ash tree's volley (2026-12-15)").
FIRE_FIELD_GRAPHICS = range(0x398C, 0x39A0)
FIRE_FIELD_HUES = frozenset((0x0B17, 0))
BOILING_POOL = 0xCBC4
BOILING_POOL_HUE = 1185
FIRE_MID_CHANNEL = True       # out_of_fire mid vet channel too (playbook P3; a switch for the simulator)
SHOT_SEEN_S = 0.5             # Team.shot_watch: our and its tiles this near the shot's event time count as where it was sent
SHOT_WATCH = True             # Team.shot_watch on (a switch for the simulator)
# A tile a monster has just shot us on: in its shot for this long whatever our map or the pets nearer it say, while it stands
# within SHOT_ON_MOVE of where it shot from (Team.shot_on); it is ours to keep out of though its kind mostly shoots the pets
# (AT_PETS), and no stand-off, step off a scorch or way back after a dip ends there while another tile is left. Run review
# hunt-20261223-152505-36b8 finding 1: live 2026-12-23 16:14:10-16 (Tidal Tomb level 2) a combustive zoa 4 off shot Logan
# on (6852, 2049), "stand-off: every clear tile is in the ... combustive zoa's shot, here out of it; staying", 121 more in
# 4 s there (100 -> 10), and the scorch's step off went back to it; hunt-20261224-001353-5d2f finding 4: 01:23:59-01:24:03 a
# drowned mariner's -34 on (6875, 2019), a dip, the walk back "where we stood for it", its next -38 (P2, P10, P24). 0: off
SHOT_ON_S = 15.0
SHOT_ON_MOVE = 2
# A caster or ranged monster not shy (aggro.shy: a meleemage) whose shot hit us where our model had it out (shot_seen,
# by shot_watch or far_watch) is one of shy_threats from then on, its shot reaching as far as it hit us from round where
# it stands, in its sight or not (shot_sees' `seen_only`: our model of its sight was wrong), and the tiles it hit us on:
# the cover takes us off such a tile, farther from it by the pets (playbook P24 "move, then find out", P2; the run
# review: "step out of its sight, or 3+ off the pets and farther from it"). Live 2026-12-17 20:16:10-28
# (hunt-20261217-200527-1a2a, run review finding 1): a frigid archfiend (a meleemage) 5-8 off at the pets, "shot at
# here ... (6031, 951) ... in its shot from here on" at 20:16:11 and :16, and Logan stood on (6031, 951) 17 s more, four
# more numbers from it there (-29, -28, -29, -22: a lightning from 5 off, its bolts at all three of us), 100 -> 43:
# shot_seen was read by the cover only through shy_threats, from shy ones alone. A switch for the simulator.
SHOT_SEEN_SHY = True
# The loot walk by awake monsters (run review hunt-20261219-144506-d5fc finding 4; playbook P3, P6, P16). Live 2026-12-19
# 15:02:20-27 on Tidal Tomb level 2 "to the corpse: looting from (6842, 2087)" walked 10 steps 1 off a frenzyfin in war
# mode no pet fought (it followed: -23, -15) to a tile 3 off a drowned mariner in war mode at (6845, 2089, -68), the tile
# 20 z above it, out of its shot by our map's sight; its cast hit there (-23): 100 -> 39, the run's only dip under half.
# Simulator, level 2, 16 runs (docs/SIM.md "Tidal Tomb level 2: the loot walk by awake monsters"): both on, runs with a
# death 1 -> 1, value an hour +0.8 %, damage on Logan 375 -> 351 an hour.
LOOT_SHOT_ALL = True          # the loot tile out of the shot of every caster and ranged monster in war mode
#                              (loot_shooters)...
# ...and an idle one that near the tile we'd loot from, no pet as near: the pets on it first, the corpse after (shy_first
# goes by the sight model alone). Live 2026-12-25 00:41:59 (hunt-20261225-001254-9dd0 finding 3) on the same ledge, 12 steps
# to 3 off an idle drowned mariner, "seen by 0 idle before a pet": its first cast on Logan, -48
LOOT_IDLE_NEAR = True         # a switch for the simulator
LOOT_SHOT_NEAR = 5            # ...within this of one whatever our map's sight says (a ledge's lip, a corner: not a wall)
# The loot tile out of the rare wide hits round the pets too (area_zone `far`: a zoa's volley, 7 off each pet in its reach),
# not the frequent ones alone (4 off them); no such tile: the corpse waits till the zoa is dead (playbook P2, P3). Live
# 2026-12-25 16:38:20 (hunt-20261225-160834-3511 finding 3) "to the corpse: looting from (6839, 2081), 1 from it, out of the
# area hits' reach", 6 off the awake astral zoa and 5 off the pet it fought: its volley at all three, -27, 1.4 s later
# Off: as BARD_STEP_SAFE
LOOT_FAR = False              # a switch for the simulator
LOOT_PAST_AWAKE = True        # no loot walk while a monster in war mode no pet fights stands within SPACING_R of us or
#                              of the route (loot_past): 'All Kill' at it when it's on nobody, the walk after
# The loot walk away from a fight (run review hunt-20261219-203304-a3c8 finding 2; playbook P3 "loot once clear", P8, P9).
# Live 2026-12-19 21:14:10-24 on Tidal Tomb level 2 "to the corpse: looting from (6890, 2014) ... out of the area hits'
# reach" walked 15 steps and looted 8 s while FlUOrencePugh (57 %) and ScarletUOhansson, both in war mode 2 off Logan,
# took on a woken lighthouse shellpod, then a soulcatcher, the combustive zoa and a voidfin 16+ off the loot tile; she
# was at 8 % when he came back and dead at 21:14:36, the start of the wipe that killed him (the loot: 1,063 gold). No loot
# while a live pet below --pet-heal-at fights (in war mode, or one in war mode within PET_NEAR of it, a monster awake in
# view) unless the tile we loot from lies within --vet-range of every fighting pet (loot_pets_held): the corpse waits.
# Built, off: simulator, 2 x 16 runs on level 3 and 4 x 16 on level 2 with PATROL_HOLD (docs/SIM.md "Tidal Tomb: no
# loot walk off the hurt pets, a patrol refusal holds"), level 3 runs with a death 9 -> 8, level 2 2 -> 4.
LOOT_PETS_CLEAR = False
# ...and the narrow case, on: no walk to a corpse with a monster awake within PETS_LOST_R of us and every live pet one that
# won't hold it (loot_pets_lost: pet_too_late just gave up on it, or under PETS_LOST_AT and losing hits), and a loot stopped
# between items by a pet's death with a monster awake (pet_died_since; loop_hunt.loot). Playbook P3, P9. Live 2026-12-25
# 18:49:24 (hunt-20261225-180559-ba32, Tidal Tomb level 2): "ScarletUOhansson (3%) ... it lasts 1 s; no walk" and "to the
# corpse: looting from (6853, 2083)" in one second, both pets at 3 %, 4 off a biolumen shellpod and 8 off a drowned
# mariner; both dead by :29, Logan still at the corpse: 88 on him, 44 left
LOOT_PETS_LOST = True         # a switch for the simulator
PETS_LOST_R = 12
PETS_LOST_AT = 0.20
PETS_LOST_S = 3.0
# A number on us with no monster nearer than FAR_SHOT_R and no caster or ranged monster whose shot our model has
# reaching us (shot_sees), with one such monster awake in view FAR_SHOT_R or more off: that one's shot reaches us here
# (Team.far_watch; playbook P2, P24): our tile and its count as in its shot from here on (shot_seen), as a bolt of its
# seen landing does (shot_watch). Not on fire (fire_tiles) nor poisoned: those ticks are no shot. Live 2026-12-15
# 21:33:45-57 (hunt-20261215-204214-a552) a burning ash tree's volley, no bolt from it (its fire falls with no source),
# hit Logan 12-14 off it, its reach believed CASTER_R 12 and our tile out of its shot: no cover, 100 -> 11 (run review,
# finding 1). A switch for the simulator.
FAR_SHOT = True
FAR_SHOT_R = 10
# A spike trap (the Ossuary level 3; live 2026-12-15 20:27:52-55, hunt-20261215-201614-e095): "You trigger a spike
# trap!" on each of six tiles the patrol crossed at (5534-5539, 1101-1104), spikes (0x119B, 0x11A4) put down on each,
# then 5 on Logan every 0.25-1.2 s (22 numbers, ~110) till he died 10 s later beside a hierarch. No warning before it;
# the tiles are fixed. Each tile one went off on is remembered (the store's job_events, `hunt` / `trap`, every run of
# the character after) and it and the tiles within TRAP_R of it are a danger the routes go round (Mover.avoid
# "traps"). docs/NOTES.md "The Ossuary: dead after a spike-trap field and a hierarch's fire (2026-12-15 20:28)".
TEXT_TRAP = "You trigger a spike trap!"
TRAP_R = 1
# The trap's tile is the spikes' (2026-12-16, every one of the 17 trap lines of 12-15 and 12-16 and two of another
# player's on 10-31): SPIKE_ART (with 0x11A4) put down for 1.0 s SPIKE_OFF east and south of the tile stepped onto,
# its line before the step's confirm. Our own tile when the line is read is a step or more behind (live 2026-12-16
# 08:51:37-38: four traps at (5532, 1100-1103) remembered as (5532, 1101) and (5531, 1099)), so the tile comes from
# the art; our tile only when no art came with the line (TRAP_ART_S).
SPIKE_ART = 0x119B
SPIKE_OFF = 1
TRAP_ART_S = 1.5
# The traps known from the captures (sim/aoe_scan.py's art, offset back; docs/NOTES.md "The Ossuary: the spike-trap
# field"): level 3's field across the corridor at x 5530-5538, y 1100-1103 (facet 0), with the store's (traps_load).
# A known trap's own tile is a wall to the Mover's routes (Mover.traps); its field (trap_field) a cost to them, never a
# tile to stand on (tiles_within). TRAPS_SAFE: the tiles of the field stepped on with nothing set off, out of it: the
# user's own lane x 5535 (2026-10-31 20:50:26-28 and 12-14 22:47:55-56 straight across, as Logan at 12-15 20:27:53
# and 12-16 08:51:52-08:52:00), so the routes across take it.
TRAPS_KNOWN = {(5530, 1100), (5530, 1101), (5530, 1102), (5531, 1103), (5532, 1100), (5532, 1101), (5532, 1102),
               (5532, 1103), (5533, 1100), (5533, 1102), (5533, 1103), (5534, 1100), (5534, 1101), (5534, 1102),
               (5536, 1103), (5537, 1102), (5538, 1100), (5538, 1101)}
TRAPS_SAFE = {(5531, 1099), (5532, 1098), (5532, 1099), (5532, 1104), (5532, 1105), (5533, 1098), (5534, 1098),
              (5534, 1099), (5535, 1098), (5535, 1099), (5535, 1100), (5535, 1101), (5535, 1102), (5535, 1103),
              (5535, 1104), (5535, 1105), (5536, 1098), (5538, 1098), (5538, 1099)}
# Traps within TRAP_FIELD_R of each other are one field: its bounding box and TRAP_R round it is the avoid set (the
# review of hunt-20261216-084456-552f, finding 1: "he treats the patch as a minefield"; every tile of the field
# stepped on off the lane was a trap), less TRAPS_SAFE. No stand tile in it (tiles_within), out of it at once
# standing in it (out_of_fire, TRAP_OUT_STEPS), no corpse looted from it (loot_tile).
TRAP_FIELD_R = 3
TRAP_OUT_STEPS = 5
# Time Dungeon's apostate scout sets its own spike traps (docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)";
# 4 casts, 1 set off): '*sets spike traps*', 0.65 s later 1-2 markers (SCOUT_TRAP_ART in hue 1109, then 2406, 1.5 s in
# all) on tiles 1-2 off the one of us nearest it, then nothing to see; Logan stepping onto one (the pets don't set them
# off) got 39, a bleed of 5 x 20 and his armor -25 for 60 s, the pets within 1 of it hit too. One use; it lasted 78.5 s
# at least and outlived its scout. Each marker's tile is a wall to the routes and no stand tile (Mover.traps) for
# SCOUT_TRAP_S [INFERENCE: the longest it may last, untriggered tiles walked on 880 s and 1,255 s after were spent]; one
# set off is spent and never remembered as a fixed trap (trap_seen's are, for every run after): the line comes with
# SCOUT_TRAP_TEXT in the same packet. Hue 0 is ordinary arrows on the floor (47 sightings): not a marker.
SCOUT_TRAP_ART = 0x0F3F
SCOUT_TRAP_HUES = (1109, 2406)
SCOUT_TRAP_S = 900.0
SCOUT_TRAP_TEXT = "*Your armor is pierced and you are bleeding!*"
# Time Dungeon's blood traps (docs/NOTES.md "Time Dungeon: dead to a blood trap by the junction earth elemental (live
# 2026-12-18 21:33:09)"): a patch of gore on the floor, its pools BLOOD_POOL_ART in hue BLOOD_POOL_HUE among hue-0 blood
# and bones (one batch of serials, there for minutes and seen from 18 tiles), with hidden trap tiles in it. A step onto
# one (Logan's at (7391, 1238), 2 from a pool, 0.08 s before; another player's at (7474, 1253) on 2026-12-12, 0.12 s)
# sets it off: every BLOOD_PULSE_EVERY_S after, each of ours within BLOOD_PULSE_R of that tile gets effect 0x5683 and
# a stacked bleed (buff 21 'Damage Every 3 Seconds': 5 x 40 on Logan, 3 s apart) and BLOOD_PULSE_ART in hue
# BLOOD_PULSE_HUE 1 east and 1 south of him; 12-12's ran 28.4 s. Live the pets on 'All Stay' at (7391, 1238) took a
# stack every 2 s, Logan a second at (7395, 1237) 4 off it on the walk to a hurt pet: 4 ticks, 100 -> 0 in 11 s. Every
# tile within BLOOD_TRAP_R of a pool seen is a trap field's (Mover.avoid "traps": routes round it, no stand tile, out of
# it at once, the waypoints in it skipped) for BLOOD_TRAP_S after its last sighting; once one goes off (its art on one
# of us) every tile within BLOOD_PULSE_R of the one it hit, for BLOOD_PULSE_S. A switch for the simulator.
BLOOD_TRAPS = True
BLOOD_POOL_ART = (0x4F43, 0x548F, 0x549B, 0x54A4)
BLOOD_POOL_HUE = 2846
BLOOD_TRAP_R = 2
BLOOD_TRAP_S = 900.0
BLOOD_PULSE_ART = 0x7C69
BLOOD_PULSE_HUE = 2227
BLOOD_PULSE_OFF = 1
BLOOD_PULSE_EVERY_S = 2.0
BLOOD_PULSE_R = 4
BLOOD_PULSE_S = 30.0


def square(tiles, r: int) -> set:
    """Every tile within `r` (Chebyshev) of one of `tiles` (x, y)."""
    return {(x + dx, y + dy) for x, y in tiles for dx in range(-r, r + 1) for dy in range(-r, r + 1)}


def trap_field(traps) -> set:
    """The tiles of each field of `traps` (x, y): traps within TRAP_FIELD_R of each other merged, each field's bounding
    box widened by TRAP_R."""
    left, out = set(traps), set()
    while left:
        group, edge = set(), [left.pop()]
        while edge:
            t = edge.pop()
            group.add(t)
            near = {u for u in left if cheb(u, t) <= TRAP_FIELD_R}
            left -= near
            edge.extend(near)
        x0, x1 = min(x for x, _ in group) - TRAP_R, max(x for x, _ in group) + TRAP_R
        y0, y1 = min(y for _, y in group) - TRAP_R, max(y for _, y in group) + TRAP_R
        out |= {(x, y) for x in range(x0, x1 + 1) for y in range(y0, y1 + 1)}
    return out


# A clearwater grouper's bubbles (Tidal Tomb level 2+; docs/NOTES.md "Tidal Tomb: the clearwater grouper's bubbles"):
# every 7.5-9.0 s a volley of 8 thrown over 0.6-0.9 s onto tiles up to 5 from it, each a ground item 0xDD8F-0xDDAE
# (its animation frames) of hue 0x0B40 that pops 1.88-2.04 s after it lands, hitting each of us within BUBBLE_R once a
# volley (Logan 31-45, the pets 34-49; 282 pops in captures 20261024_102346 .. 20261028_182147, none of 70 on one of
# us 2 off). User 2026-10-28: "Standing in the clearwater group's exploding bubbles is no good". Its reach is fire's
# (fire_tiles: never a tile to step to, routed round) for its life, and standing in it we step out at once, mid-channel
# and before a potion too (out_of_pops from stand_off), between a loot's lifts as well.
BUBBLE_GRAPHICS = range(0xDD8F, 0xDDAF)
BUBBLE_HUE = 0x0B40
BUBBLE_R = 1                  # a pop hits within this many tiles of the bubble
BUBBLE_STEPS = 3              # a tile out of every bubble's (and puddle's) reach within this many steps
# An ossuarian embalmer's mixture (docs/NOTES.md "The Ossuary: the embalmer's mixture catches fire (2026-12-15)", 92
# mixtures in 8 captures): 6-31 puddles (0x122A-0x122F, the blood splatter's art, in MIXTURE_HUE) within 4 of a tile by
# one of us, there 180 s; 22 of 92 caught fire all at once (18 of them 1.9-6.7 s after the emote, often just after the
# phoenix's own fire there): Logan on a burning puddle 8 of 8 hit (16-35), 1+ off 0 of 22. Live 2026-12-15 11:38:38
# Logan stood on one, -33. No warning before the fire: a puddle's tile is a bubble's reach of 0 (fire_tiles, out_of_pops).
MIXTURE_GRAPHICS = range(0x122A, 0x1230)
MIXTURE_HUE = 0x0971
# Ground items whose tile (and those within a reach of it) bursts: name -> (graphics, hue, reach, what the log calls it)
GROUND_POPS = {"bubble": (BUBBLE_GRAPHICS, BUBBLE_HUE, BUBBLE_R, "bubbles"),
               "mixture": (MIXTURE_GRAPHICS, MIXTURE_HUE, 0, "the embalmer's mixture")}
BACKSPAWN_MERGE = 3           # stealther spawn spots closer than this are one (Team.backspawn)
BACKSPAWN_SEED_R = 200        # a collected spawn spot this near us goes into Team.backspawn (seed_near)
# The closed area round a live vampiric consort's spawn spot (aggro.STEALTH_CLOSED_R; user 2026-10-31). A death of one
# seen within STEALTH_DEAD_R of a known spot of its type leaves the spots there open for STEALTH_RESPAWN_MIN_S. Live the
# one respawn seen: the consort killed 2026-10-31 11:51:09 at (5254, 630), 11 from (5243, 633), her successor's serial
# allocated by 11:56:55 (below a shadowguard's first seen then) and biting Logan there at 11:57:17, so 346 s or less
# [INFERENCE: half that; her first sightings spread over x 5241-5266, one corridor: one spawner]
STEALTH_DEAD_R = 12
STEALTH_RESPAWN_MIN_S = 180.0
STEALTH_STOP = "a stealther's spawn spot"   # closed_step's reason: the walks' callers tell it by this
# the dungeons' observed first sightings (each file's `spawns`, its `facet`): Team.seed_backspawn's spawn spots
SPAWNS_PATHS = tuple(os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sim", f"{d}.json")
                     for d in ("mausoleum", "tidal_tomb"))
TAMER_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "sim", "tamer")


def casters_only(character: str | None, roster) -> bool:
    """Every attack pet of the team (class "attack" in data/sim/tamer/<character>.json) attacks with spells, and there
    is one: the phoenix team (the phoenix ~85 % of its damage), the nightmares, the imp and fire minion; not the
    mantis team. Pets the file doesn't know count as neither. False without the file."""
    path = os.path.join(TAMER_DIR, "_".join((character or "").lower().split()) + ".json")
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except OSError:
        return False
    kinds = {p["serial"]: data["species"].get(p["species"], {}) for p in data.get("pets", [])}
    attack = [kinds[s] for s in roster if s in kinds and kinds[s].get("class") == "attack"]
    return bool(attack) and all(k.get("attack") == "spell" for k in attack)

# The only phrases ever said to the pets, as Logan Wolf's hotkeys say them: Razor's built-in Say hotkeys in its hue
# 0x03B1; "All Patrol" his recorded macro (Shift+S), in the hue it was recorded in (docs/NOTES.md "All Patrol")
COMMANDS = {c.lower(): c for c in ("All Guard Me", "All Follow Me", "All Kill", "All Stop", "All Stay", "All Come",
                                   "All Patrol")}
COMMAND_HUES = {"All Patrol": 0x0239}
# The server ignores a speech within ~0.5 s of the last one it took: "Ignoring speech request (speech throttle)." (22
# captures 2026-12-04 to 12-13: 98 pet commands lost so, every one within 0.50 s of the one before; sim
# World.SPEECH_THROTTLE_S). Live 2026-12-13 20:16:53.33-.60 (hunt-20261213-201609-79f4) "All Guard Me" then the walk in's
# "All Follow Me" 0.27 s later: ignored, the pets stayed guarding, fought the idols by Mount Petram level 1's strip and
# lagged; Logan waited for them in the idols' shots, dead (docs/NOTES.md "Mount Petram: dead to the idols at level 1's
# strip"). A command waits till this long after the last one said
SAY_GAP_S = 0.6
# The server sends our own speech back to us (capture 20261220_113238: the 0xAE from our serial 43 ms after the 0xAD):
# a pet command heard so within this long of one say() sent is its echo, any other was said by hand in the client
# (Team.heard_command)
SAY_ECHO_S = 5.0
# Anything that gives a pet away: "<name> release", "all release", the context menu's Release/Transfer
IRREVERSIBLE = re.compile(r"\b(release|transfer)\b", re.I)
ANSWER_OK = re.compile(r"^You play successfully, (disrupting|pacifying|provoking)")
ANSWER_FAIL = re.compile(r"^You fail to (discord|pacify|incite)")
DURATION = re.compile(r"\((?:(\d+)m)?\s*(?:(\d+)s)?\)\s*$")
TEXT_CALM_WAIT = "You must wait a few moments before you may provoke or pacify another creature."
# Area Peacemaking: the skill's cursor answered with ourselves (user 2026-10-15: "in a jam you can peace the area
# around you by activating Peacemaking and targeting yourself ... Good if you are walking through a group of mobs or
# get ganged up on"; wiki Peacemaking "Area Peacemaking": a check per non-tamed creature within 8 tiles, 2 s
# pacified each, the usual cooldowns; live 20261015_171928 17:22:01 the user's own: this text, then the calm wait)
TEXT_AREA_PEACE_OK = "You play successfully, briefly pacifying one or more nearby creatures."
AREA_PEACE_R = 8
JAM_R = 3                     # monsters in war mode this close: a jam (two on us, or one on us when we're low)
TEXT_IMMUNE = "That target is currently under a barding break effect."
TEXT_BEYOND = "beyond your skill"
TEXT_INCITE_SECOND = "Whom do you wish them to attack?"
SONG_ENDS = re.compile(r"^Your Song of (Discordance|Peacemaking|Provocation) effect ends\.")   # live 20261014_170144
TEXT_POISONED = "*looks violently ill*"
OK_SKILL = {"disrupting": SKILL_DISCORD, "pacifying": SKILL_PEACE, "provoking": SKILL_PROVO}
FAIL_SKILL = {"discord": SKILL_DISCORD, "pacify": SKILL_PEACE, "incite": SKILL_PROVO}
EFFECT = {SKILL_DISCORD: "discord", SKILL_PEACE: "calm", SKILL_PROVO: "calm"}
DEFAULT_S = {SKILL_DISCORD: 60.0, SKILL_PEACE: 30.0, SKILL_PROVO: 30.0}   # when the answer names no duration
# Provocation's song first: more damage on every kill (user 2026-12-20: "song of provocation ... should be effectively
# mandatory for hunt runs"; the Winterlands session of 17:37 had it from 17:48 only, the order and the fights' ticks
# leaving it last). The live order before: damage taken first (Discordance, Peacemaking, Provocation).
SONG_PROVO_FIRST = True       # a switch for the simulator: False is the order before, no provocation song mid-fight
SONG_ORDER = (SKILL_PROVO, SKILL_DISCORD, SKILL_PEACE)
# A visit starts with all three up for most of their 15 min: every song with less than this left is sung again, on the
# walk in (SONGS_ON_WALK) or at home (HuntLoop.songs_at_home: no walk in; a Winterlands session is 15 min whatever the
# time at home). Inside, the fights' ticks reach the song rarely (Team.care: the last of its chain), so only the
# provocation song is sung there ahead of the reposition
SONG_VISIT_RENEW_S = 12 * 60.0
# With a walk in (--enter-via) the songs go up on it, none at home (user 2026-12-24: "go back to playing songs on the run
# in"; at home they took 50 of a Tidal Tomb 3 trip's ~56 s there). False (the simulator's switch): at home always
SONGS_ON_WALK = True
SONG_HOME_WAIT_S = 60.0       # ...the home songs at most this long
SONG_NAMES = {SKILL_DISCORD: "Discordance", SKILL_PEACE: "Peacemaking", SKILL_PROVO: "Provocation"}
SONG_ON = re.compile(r"^You are now under the effect of a Song of (Discordance|Peacemaking|Provocation)\b")
TEXT_SONG_WAIT = "You must wait a few moments before performing another barding song."
SONG_BUFF_ICONS = {SKILL_DISCORD: 59, SKILL_PEACE: 58, SKILL_PROVO: 57}   # our buffs (live 20261015_115604 status)
SONG_S = 900.0                # 15 minutes (knowledge #9034, live "for 15 minutes")
SONG_GAP_S = 10.0             # between songs (knowledge #11234)
SONG_RENEW_S = 60.0
SONG_SPOT_R = 3               # song_spot: a floor tile this far off at most (the user's: 1-4 tiles, 7 captures)
SONG_SPOT_DZ = 10             # ...its surface within this of our z


def pack_instrument(world: dict, me: int, looted=frozenset()):
    """(serial, item) of an instrument in the pack at any bag depth: by graphic (INSTRUMENT_GRAPHICS), else by
    name (INSTRUMENT_NAME; live 2026-10-25 17:28 the bamboo flute 0x2805 the user put in, unknown by graphic,
    kept the run from recalling in). Ours first, one our loots didn't take (`looted`, HuntLoop.loot_items): live
    2026-12-17 a looted drum 0x0E9C lay in a pouch beside the user's supremely melodious gemshorn 0x4E26, and the
    graphic order put the drum first. None when there is none."""
    found = [kv for g in INSTRUMENT_GRAPHICS for kv in healing.in_pack(world, me, g)]
    items = world.get("items") or {}
    pack = combat.backpack(items, me)
    if pack is not None:
        have = {s for s, _ in found}
        found += [(combat._serial(k), it) for k, it in combat.pack_items(items, pack)
                  if combat._serial(k) not in have and INSTRUMENT_NAME.search(it.get("name") or "")]
    return next((kv for kv in found if kv[0] not in looted), found[0] if found else None)


def irreversible(text: str) -> str | None:
    """Why `text` (speech, a context menu entry) could give a pet away, else None."""
    m = IRREVERSIBLE.search(text or "")
    return f"{m.group(0)!r} could release or transfer a pet" if m else None


def command(text: str) -> bytes:
    """The 0xAD for a pet command in COMMANDS (any case), Razor-shaped; ValueError otherwise."""
    why = irreversible(text)
    if why:
        raise ValueError(why)
    phrase = COMMANDS.get(" ".join((text or "").split()).lower())
    if phrase is None:
        raise ValueError(f"{text!r} is not a pet command we say ({sorted(COMMANDS.values())})")
    return actions.razor_say(phrase, hue=COMMAND_HUES.get(phrase, actions.RAZOR_SPEECH_HUE))


def duration(text: str) -> float | None:
    """Seconds in a bard success line's "(1m 15s)" / "(38s)" / "(1m)", else None."""
    m = DURATION.search(text or "")
    if not m or not (m.group(1) or m.group(2)):
        return None
    return 60.0 * int(m.group(1) or 0) + int(m.group(2) or 0)


def bard_answer(e: dict):
    """(skill id or None, outcome, seconds) for a server answer to a bard skill, else None. Outcomes:
    "ok" (seconds: its duration), "fail", "beyond" (a fail beyond our skill), "calm_wait",
    "skill_wait", "immune", "no_los"."""
    if e.get("ev") == "cliloc":
        c = e.get("cliloc")
        if c == CLILOC_SKILL_WAIT:
            return None, "skill_wait", None
        if c in NO_LOS_CLILOCS:
            return None, "no_los", None
        return None
    if e.get("ev") != "speech_heard":
        return None
    text = e.get("text") or ""
    if m := ANSWER_OK.match(text):
        sid = OK_SKILL[m.group(1)]
        return sid, "ok", duration(text) or DEFAULT_S[sid]
    if m := ANSWER_FAIL.match(text):
        return FAIL_SKILL[m.group(1)], "beyond" if TEXT_BEYOND in text else "fail", None
    if text == TEXT_CALM_WAIT:
        return None, "calm_wait", None
    if text == TEXT_IMMUNE:
        return None, "immune", None
    return None


def song_answer(e: dict):
    """("on", skill id) for a song that started, ("wait", None) for the song cooldown, ("fail", skill id)
    for a fail line, ("skill_wait", None) for the skill timer, else None."""
    if e.get("ev") == "cliloc" and e.get("cliloc") == CLILOC_SKILL_WAIT:
        return "skill_wait", None
    if e.get("ev") != "speech_heard":
        return None
    text = e.get("text") or ""
    if m := SONG_ON.match(text):
        return "on", {v: k for k, v in SONG_NAMES.items()}[m.group(1)]
    if text == TEXT_SONG_WAIT:
        return "wait", None
    if m := ANSWER_FAIL.match(text):
        return "fail", FAIL_SKILL[m.group(1)]
    return None


def type_key(name: str | None) -> str:
    return re.sub(r"^(a|an|the)\s+", "", (name or "").strip().lower())


# ------------------------------------------------------------ the roster
def remembered(mem, character: str | None) -> list[int]:
    import task_wrap
    rows = json.loads(task_wrap.meta_get(mem, OWN_PETS_KEY) or "{}").get((character or "").strip().lower()) or []
    return [serial_of(r["serial"]) for r in rows]


def remember(mem, character: str | None, roster: dict):
    import task_wrap
    if not character:
        return
    pets = json.loads(task_wrap.meta_get(mem, OWN_PETS_KEY) or "{}")
    pets[character.strip().lower()] = [{"serial": f"0x{s:08X}", "name": n} for s, n in roster.items()]
    task_wrap.meta_set(mem, OWN_PETS_KEY, json.dumps(pets))


def untagged_near(world: dict, pos) -> list[int]:
    """Serials within FOLLOW_R of us that may be our pet but whose "(tame)" / "(bonded)" line hasn't come: a
    non-human body, not attackable (ours are notoriety 2 to us), no pet tag, alive. The server sends that line only
    when the client clicks the mobile (live 2026-10-24 21:11: GirthyEarthy, fireminion and a searing imp, claimed 216 s
    before, stood on Logan's tile with no tag)."""
    import mount
    me = serial_of((world.get("self") or {}).get("serial") or 0)
    out = []
    for key, m in (world.get("mobiles") or {}).items():
        s = serial_of(key)
        if s == me or m.get("x") is None or m.get("pet") or m.get("dead") or m.get("graphic") in mount.HUMAN_BODIES \
                or m.get("notoriety") in combat.ATTACKABLE_NOTORIETY or not pos:
            continue
        if cheb((m["x"], m["y"]), tuple(pos[:2])) <= FOLLOW_R:
            out.append(s)
    return out


def resolve(world: dict, pos, wanted, known) -> tuple[dict, str]:
    """({serial: name}, how) of our pets: `wanted` (--pet: serials or names, any case) among the
    mobiles in view; else the tamed pets (a "(bonded)" / "(tame)" line) within FOLLOW_R of us together with
    the `known` serials (remembered from earlier runs) in view: whatever pets the user brought, standing
    beside us at the start (user 2026-10-24: "so I can bring whatever pets I want"), and on a start inside
    the dungeon the remembered ones spread out in the fight. Never a human body."""
    import mount
    mobs = world.get("mobiles") or {}
    me = serial_of((world.get("self") or {}).get("serial") or 0)

    def name(s):
        m = mobs.get(f"0x{s:08X}") or {}
        return m.get("name") or (world.get("labels") or {}).get(f"0x{s:08X}") or f"0x{s:08X}"
    if wanted:
        out, missing = {}, []
        for w in wanted:
            try:
                s = int(w, 0)
            except ValueError:
                # not a hostile namesake: the vampire countess makes attackable copies of our pets with
                # their names (capture 20261012_210013, docs/NOTES.md); ours are notoriety 2
                s = next((serial_of(k) for k, m in mobs.items() if (m.get("name") or "").lower() == w.lower()
                          and serial_of(k) != me and m.get("graphic") not in mount.HUMAN_BODIES
                          and m.get("notoriety") not in combat.ATTACKABLE_NOTORIETY), None)
            if s is None or f"0x{s:08X}" not in mobs:
                missing.append(w)
            else:
                out[s] = name(s)
        if missing:
            raise Abort(f"--pet {', '.join(missing)}: not in view")
        return out, "--pet"
    near = {s: name(s) for _, s, _ in mount.pets_near({"movement": {"pos": pos, "self_serial": me}, "world": world},
                                                       FOLLOW_R)}
    seen = {s: name(s) for s in known if f"0x{s:08X}" in mobs and s not in near}
    how = " and ".join(h for h, got in ((f"tamed pets within {FOLLOW_R} tiles", near), ("remembered", seen)) if got)
    return {**near, **seen}, how or "none"


def ground_target(walk, tx, ty, top, objs) -> tuple | None:
    """How the client names a click on surface `top` (a pathfind object of `objs`, walk.objects(tx, ty)) -> (z, graphic)
    for a 0x6C ground answer, or None when no click names it. The server resolves graphic 0 to the land at its own
    height (RunUO LandTarget): where the land is the floor, the land (graphic 0; live: every Mausoleum song so); where a
    floor stands over the land (the invalid land 0x244, or valid land under a raised floor), the land is under it and
    out of sight: 500237 "Target cannot be seen." (live 2026-10-26 21:52-21:54 Tidal Tomb level 1's songs, land 0x244
    at -100 under the floor statics; 2026-10-27 01:04-01:05 its ledge, land at 19 under the stone 0x71E and the floor
    0x51E at 24; 2026-11-09 12:02-12:10 Shadowspire level 1's 'All Patrol' clicks, land 0x244 at -75 under the floor
    statics at 37-40, seven of seven refused). There the flat floor static (height 0) on top at that height, the one a
    click names; a block under it (stone 0x71E/0x71F, height 5) isn't (live 22:08:16-38 three songs named the stone under
    the pavers: no answer; the user's 7 named flat floors), and a tile with something taller on it gives None. A block
    whose top is the floor (Shadowspire's corridors: 0x65BE at 37, height 5, top 39) isn't named either: untried live,
    and in the simulator naming it (2026-11-09, level 1, 48 runs) cost 7 % gold, a death and two moongate timeouts
    against flat floors only."""
    tz = top[3]
    cell = walk.m.land(tx, ty)
    if top[4][0] in ("flat", "land") and cell is not None and cell[0] not in los.INVALID_LAND:
        return tz, 0
    # statics, and the walk's ground items: a house's floor is its multi's pieces (pathfind Walkers.get places them), the
    # only floor at home (live 2026-12-20 18:32:01-52, hunt-20261220-183151-4635: the songs at home all "no floor tile
    # within 3 tiles in our sight" in the house at (3575, 3251)) [INFERENCE: a click on a multi piece names it as a static]
    on = {(s.graphic, s.z) for s in walk.m.statics(tx, ty) or ()} | {(g, gz) for g, gz in walk.dynamic(tx, ty)}
    flat = [o for o in objs if o[3] == tz and o[1] == 0 and o[4][0] == "item" and (o[4][1], o[0]) in on]
    if not flat or any(p[0] >= tz and p[1] > 0 and p[2] & pathfind.POF_IMPASSABLE_OR_SURFACE for p in objs):
        return None
    o = flat[-1]
    return o[0], o[4][1]


def ground_at(walk, x, y, z) -> tuple | None:
    """ground_target for the walkable surface at height `z` on (x, y) (a walk's or new_z's tile): (z, graphic), or None
    when there is none or no click names it. The 'All Patrol' spot and the rope's landing (live 2026-11-09 12:23:33-53,
    Shadowspire level 1's red leave: four ropes at graphic 0, each "no jump (cliloc 500237)")."""
    objs = walk.objects(x, y)
    top = [o for o in objs if o[2] & pathfind.POF_SURFACE and o[3] == z]
    return ground_target(walk, x, y, top[-1], objs) if top else None


@dataclasses.dataclass
class VetPress:
    """Vet supplies begun on the move (Team.vet `moving`): the hotkey press and the answer are looked at by the walk's
    guard between steps (Team.vet_press_tick), so no step waits for either, as loop_hunt.Sip's potion."""
    serial: int                  # the stack
    amount: int | None
    why: str
    due: float                   # monotonic time its double-click goes out (the hotkey press)
    sent: float | None = None    # ...went out; None while it waits for `due`
    mark: int = 0                # len(link.events) then: its answer is looked for after it


class ClearOf:
    """Goal predicate for the Mover: at least its own distance from every tile of an area_zone
    ({(x, y): r}); admissible heuristic as nav.beyond's."""

    __slots__ = ("zone", "z_ok")

    def __init__(self, zone: dict):
        self.zone = dict(zone)
        self.z_ok = None

    def __call__(self, t) -> bool:
        return all(cheb(t, c) >= r for c, r in self.zone.items())

    def heuristic(self, t) -> int:
        return max((max(0, r - cheb(t, c)) for c, r in self.zone.items()), default=0)


def merge_zones(a: dict, b: dict) -> dict:
    """Two {(x, y): tiles to keep from it} zones in one, the wider keep where both have a tile."""
    if not b:
        return a
    out = dict(a)
    for t, r in b.items():
        out[t] = max(out.get(t, 0), r)
    return out



class Team:
    """The pet team's side of a hunt (module docstring). The host `h` is the HuntLoop: its link,
    human, mover, state reads, target guard and engagement records."""

    def __init__(self, h):
        self.h, self.a = h, h.args
        self.roster = {}                 # serial -> name
        self.left_behind = {}            # serial -> name: left on the level behind on a leave (landed), back at home
        self.ev_upto = 0
        self.guard_needed = True
        self.guard_t = -1e9
        self.vet_busy_until = 0.0        # a channel is running (or a refusal asks us to wait) until then
        self.vet_t = 0.0                 # the last channel's start
        self.vet_press = None            # vet supplies on their way between steps (VetPress)
        self.no_vet_posted = False
        self._no_instrument = False      # the instrument prompt came and none is in the pack: no bard skills
        self.skill_ready = 0.0           # any bard skill
        self.calm_ready = 0.0            # peace / provoke
        self.effects = {}                # serial -> {"discord": until, "calm": until, "immune": until, "los": until}
        self.beyond = set()              # (skill, creature type) failed "beyond your skill"
        self.kill_t = {}                 # serial -> our last "All Kill" at it
        self.kill_tries = {}             # serial -> 'All Kill's at it within KILL_REPEAT_S (wl_kill_due)
        self.pet_unseen_t = {}           # serial -> when no pet saw it at an 'All Kill' (WL_PET_SIGHT_ONLY)
        self.grip = None                 # (monotonic time of a GRIPPERS line, its creature types) till grip_kill answers
        self.kill_order = None           # the target of an 'All Kill' the pets took: off guard till 'All Guard Me'
        self.kill_mark = None            # (link event index, time) of an 'All Kill' sent with no wait for its answer
        self.kill_slept = False          # its target was idle then (spray_cone: a SPRAY_ORDER one's cone before it wakes)
        self.kill_seen = None            # (serial, its tile, when) of a SPRAY_ORDER target in view (kill_order_over)
        self.area_kill_said = None       # (serial, the other awake one) area_kill last logged its no-'All Kill' for
        self.attack_t = {}               # serial -> first seen attacking us (this engagement)
        self.pet_attack_t = {}           # serial -> first seen hitting a pet while not on us (this engagement)
        self.blinks = {}                 # apparition serial -> (monotonic time of its "*phases*", target serial)
        self.windups = {}                # monster serial -> (monotonic time of its TELEGRAPHED emote, the emote)
        self.shock = None                # (monotonic time, tile): a mechanical charge on us there (TEXT_SHOCK)
        self.shock_pet_t = -1e9          # monotonic time of the last one over a pet
        self.windup_stuck = None         # (serial, emote, time) of the wind-up last logged with no tile out of its reach
        self.mark_held = None            # rejoin's wait for a hit about to land: (its tile, tiles to keep), logged once
        self.spray_seen = {}             # SPRAY_CYCLE_S sprayer awake -> (monotonic, its x, y, z and direction, kind)
        self.spray_t = {}                # sprayer serial -> monotonic time its wave is past (its wind-up + SPRAY_WARN_S)
        self.spray_cue = {}              # knockback sprayer serial -> monotonic time of its cue (SLAM_WAKE: the soonest)
        self.slam_woke = set()           # SLAM_WAKE sprayers seen in war mode, till out of it or out of view
        self.spray_woke = {}             # band sprayer serial -> [monotonic time its war flag was seen, wound up since]
        self.spray_held = None           # the sprayer the rejoin holds for (logged once a hold)
        self.shot_hold = None            # (kinds, since): the shooters the rejoin holds out of (REJOIN_SHOT)
        self.spray_upto = 0              # link.events scanned for those (spray_watch)
        self.mark_t = {}                 # (x, y) a GROUND_MARKS effect named -> (monotonic time seen, its name)
        self.digs = {}                   # digger serial -> its DIG_LOCK dig till its marks are all placed (dig_watch)
        self.kind_seen = {}              # mobile key -> its type once named (_pos_snap): the state drops it with the mobile
        self.area_r = dict(AREA_R)       # creature type -> tiles kept from it: AREA_R, wider where its hit reached
        #                                  farther in this run (reach_watch, DEFAULT_REACH)
        for k in GRIPPERS if GRIP_KEEP_R else ():
            self.area_r[k] = max(self.area_r.get(k, 0), GRIP_KEEP_R)   # the grip's keep (GRIP_KEEP_R)
        self.reach = {}                  # creature type -> the radius believed since a hit from beyond it (reach_watch)
        self.cues = {}                   # monster serial -> (event time of its SPECIAL_EMOTES emote, the emote, its type)
        self.clock_t = {}                # CLOCK_AREA monster serial -> monotonic time its cue (the hit) was heard
        self.clock_held = None           # the clock hitter the last vet hold was logged for
        self.pos_hist = collections.deque(maxlen=120)  # (wall time matching link.event_t, our pos, {serial: mob pos})
        self.emotes = {}                 # monster serial -> (monotonic time of its unknown emote, the emote): emote_watch
        self.target_emotes = {}          # monster serial -> (monotonic time of its TARGET_EMOTES emote, the emote, type)
        self.target_emote_seen = set()   # serials whose TARGET_EMOTES emote was logged
        self.cue_tiles = {}              # monster serial -> (monotonic time of a CUE_TILES cast's first frame, the cue,
        #                                  its type, the tiles of ours within its reach then): target_action
        self.traps = set()               # (x, y) of each spike trap known: went off on us (trap_seen), TRAPS_KNOWN
        self.trap_art_t = -1e9           # link.event_t of the last SPIKE_ART seen (spray_watch)
        self.scout_traps = {}            # (x, y) -> monotonic time it is forgotten: a scout's trap marker seen there
        self.blood_pools = {}            # (x, y) -> monotonic time it is forgotten: a blood trap's pool seen there
        self.blood_hits = {}             # (x, y) -> monotonic time it is forgotten: one of ours a blood trap hit there
        self.shot_us = {}                # (shooter serial, our (x, y)) -> (its (x, y), when): its last shot at us there
        self.left_shot = {}              # shooter serial -> when the cover or the reposition last left its shot
        self.far_outs = {}               # FAR_HITS serial -> (far_out's walks from it, the kills then)
        self.far_out_t = -1e9            # the last of them
        self.shot_seen = set()           # (shooter serial, its (x, y), our (x, y)): a shot of its hit us there though our
        #                                  sight model said it couldn't (shot_watch); aggro.View reads it (shot_sees)
        self.ground_known = set()        # ground item serials seen and not deleted (ground_event: a piece is a new one)
        self.ground_new = {}             # ("art" | "fx", hue) -> [(event time, (x, y), graphic)]: pieces of an unknown
        #                                  hue not yet judged (ground_judge, DEFAULT_GROUND)
        self.ground_hot = {}             # ("art" | "fx", hue) -> monotonic end: each further piece a mark till then
        self.ground_numbers = []         # [(event time, (x, y))] numbers over anyone lately (ground_volley's quiet)
        self.p24_art = []                # [(event time, (x, y), graphic)] ground items put down on our tile (p24_event)
        self.p24_hits = []               # [(event time, (x, y), amount)] numbers over us lately (p24_event)
        self.jump = (None, -1e9)         # our tile at the last look, the monotonic time of our last jump (ground_place)
        self.default_said = set()        # the defaults' classes already in the run's events (default_event)
        self.spray_waited = None         # the wind-up spray_wait last logged for
        self.poisoned_t = {}             # pet serial -> "*looks violently ill*" over it
        self.seen_t = {}                 # pet serial -> last seen in view
        self.seen_at = {}                # pet serial -> (x, y) where last seen alive (rejoin)
        self.walk_pet_t = 0.0
        self.to_pet_held = None          # to_pet: the pet whose walk waits for our hits (TO_PET_HURT_HOLD), logged once
        self.to_pet_busy = None          # to_pet: the pet whose walk waits for what is on us, logged once
        self.pet_routes = {}             # pet serial -> (our tile, its tile, the steps into the supplies' reach) (pet_steps)
        self.walked_ahead = (None, 0.0)  # the pet to_pet walked to ahead of its threshold (TO_PET_AHEAD), monotonic: till then
        self.pull_held = None            # fight: the Winterlands pull held for approach_unsafe (its reason), logged once
        self.retreat_t = -1e9
        self.root_keep_t = -1e9          # wl_root_keep's last back-off
        self.flee_t = -1e9               # the last flight from an awake aggro.FLEE monster (flee)
        self.flee_stuck = None           # why no flight tile was found: Team.leave_reason's leave
        self.counts = {}
        self.fought = {}                 # serial -> (last-seen mob dict, monotonic): mobs the pets fought
        self.chargers = set(CHARGERS) | set(CHARGE_R)   # creature types with an area Charge (known + seen this run)
        self.hold_until = {}             # serial -> until when we hold for it to come (pull_check)
        self.coming_t = {}               # serial -> (its nearest to us awake, monotonic time it got that near): coming
        self.closing_at = {}             # serial -> [(monotonic time, its tile)] within WL_CLOSING_S: closing
        self.never_last = None           # (serials, nearest) of the --never-aggro monsters in sight at the last pull_check
        self.spot_for = frozenset()      # the monsters the last pull spot was chosen for
        self.standoff_t = -1e9
        self.standoff_stay = None        # why the last stand-off stayed put (logged once)
        self.standoff_stuck = None       # (the hit due, when) of the last stand-off with no route (STANDOFF_STUCK_S)
        self.shuttle = (0, None, None, -1e9, frozenset())  # stand-off <-> cover rounds (shuttle_note): rounds, the run's
                                         # kills then, (the last walk's rule, its tile), its monotonic time, the shooters
        self.hops = (0, None, -1e9)      # stand-off walks in a row still in the zone (hop_hold): walks, kills, last time
        self.patrol_far_none = None      # the monster patrol_back last found no tile for (logged once)
        self.target_area_seen = set()   # serials of TARGET_AREA hitters whose zone round the pets was logged
        self.theirs_seen = set()        # serials of other players' target-area hitters whose zone was logged (THEIRS_KEEP)
        self.melee_seen = set()          # serials of awake melee monsters whose keep (melee_zone) was logged
        self.war_seen = {}               # serial -> monotonic time last seen in war mode (aggro.View, WAR_HOLD_S)
        self.shy_backed = {}             # serial -> monotonic of the last walk out of an idle shy target's shot (shy_back)
        self.order_cover = False         # an 'All Kill' whose step into cover goes with it (shy_back)
        self.patrol_eyes = {}            # target serial -> the idle monster that would see the pets' fight (patrol_spots)
        self.patrol_held = set()         # serials of idle monsters whose patrol refusal holds for all (patrol_hold)
        self.idle_seen = {}              # serial -> (when, monster): idle ones seen at a patrol's look (fight_eyes)
        self.bubble_stay = None          # the bubble no tile out of reach was found from (logged once)
        self.songs = {}                  # song skill -> monotonic time it runs out
        self.at_once_w = 0.0             # idle weight in sight at the last pull_check (its "at once" rule)
        self.at_once_at = []             # [((x, y), monotonic)] where "at once" stopped a patrol lately
        self.idle_since = {}             # pet serial -> monotonic time first seen out of war mode near a fight
        self.lone_since = {}             # monster serial -> monotonic time first seen fighting one pet alone (lone_fight)
        self.lone_t = -1e9               # lone_fight's last look
        self.song_ready = 0.0
        self._view = None                # aggro.View of the last state read
        self.pull_why = None
        self.reposition_t = -1e9
        self.cover_t = -1e9               # the last cover (out of an awake purger's or blightmare's shot)
        self.vet_for = frozenset()        # the pets the last channel was begun for (serials)
        self.dip_in_t = 0.0              # ...and the vet_t of the last channel a dip stepped in for
        self.dipping = False              # a vet channel runs for a pet in a reach wider than --vet-range (dip)
        self.dip_none = None              # the channel (its begin) the last "no tile" of the dip was logged for
        self.dip_skip = None              # ...the last step in left out as too late (DIP_LATE_S)
        self.dip_from = None              # ((x, y), monotonic) where the last dip stepped in from: back there after it
        self.cover_stayed = None          # the shooters the last "staying by them" was for (logged once each)
        self.dip_finish = 0.0             # the running dip channel's shortest finish (monotonic)
        self.dip_reach = []               # the (x, y) of the pets the running dip steps in for (stand_off's way back)
        self.dip_req = None               # ((our tile, the dip's tile), walk requests there): walk_requests' last plan
        self.back_off_t = -1e9            # the last back_off (out from before a shy ranged monster)
        self.back_offs = {}               # serial -> (the last back_off from it, whether it ended out of its sight)
        self.no_back = {}                 # serial -> monotonic: back_off found no tile from it then (WAY_OUT)
        self.leg_seen = {}                # serial -> (its (x, y), the tiles in its first sight): leg_round's
        self.shot_stops = {}              # serial -> (shot_ahead's first stop before its shot, the last, the kills then)
        self.shot_held = None             # shot_ahead's last stop: (our (x, y), the walk's next tile)
        self.their_first = {}             # monster serial -> the key of the one their_sight has it fight
        self.kept_off = {}                # serial -> monotonic: a purger back_off stepped away from, not sought until
        self.ahead_n = {}                 # serial -> (shy_ahead's stops before its sight, the run's kills then, the last)
        self.patrol = None                # the "All Patrol" out (patrol_pull): serial, kind, spot, t
        self.patrol_failed = {}           # serial -> monotonic: no patrol at it until then (refused, timed out)
        self.leg = None                   # a fought leg's label while one runs (HuntLoop.walk_in_fought), else None
        self.backed = {}                  # serial -> (back_offs from it with no kill between, the run's kills then, the
                                          # first of them, the last: back_off's hunt-level BACK_OFF_HOLD_S)
        self.faced = {}                   # serial -> the run's kills when the leg went on past it (back_off, cover;
                                          # shy_first, cover and pull_check skip it until the next kill or the leg's end)
        self.covered = {}                 # serial -> (covers from its shot in the fought leg with no kill between, the
                                          # run's kills then): cover's COVER_LEG_REPEAT
        self.waited = {}                  # serial -> the run's kills when the crawl gave up waiting out its shot
                                          # (crawl.Crawl.shot_wait_over): shy_threats leaves it out until the next kill
                                          # or until it is on us or a pet
        self.passing = None               # the pass under way (back_off -> pass_by): serial, kills, rounds, t
        self.stepin = None                # the step-in held (step_back -> step_in_watch): serial, kind, tile, t, pet
        self.stepped = {}                 # serial -> (step-ins at it with no kill between, the run's kills then)
        self.step_none = {}               # serial -> why no step-back tile, logged once a change (step_note)
        self.fronted = {}                 # serial -> (walks in and back at it with no kill between, the run's kills then)
        self.front_for = None             # (serial, monotonic) of the monster front_stop stopped a walk for (front)
        self.front_wait = {}              # serial -> monotonic since front waits for the pets to close up before it
        self.duck_t = -1e9                # the last duck (out of an idle monster's range and sight in a fight)
        self.duck_none = None             # the monster the last "no tile out of it" was logged for
        self.ducked = {}                  # serial -> (ducks from it, kills then): DUCK_REPEAT
        self.pet_hurt = set()             # the monsters a pet of ours has hurt, as far as we can tell (hurt_watch)
        self.hurt_seen = {}               # serial -> the HuntLoop.hurt_t hurt_watch last read for it
        self.patrol_why = {}              # serial -> (why no patrol at it, monotonic): patrol_pull's log, once a change
        self.bard_step_t = -1e9           # the last bard_step (a step to see a bard target)
        self.step_why = None              # bard_step's last refusal: (key, text) for no_bard, None for its own timer
        self.bard_said = {}               # serial -> the no_bard reasons logged for it (once each)
        self.spacing_t = -1e9
        self.tank_t = {}                 # pet serial -> the last time it stood next to a monster in war mode
        self.dead_since = {}             # pet serial -> monotonic time its ghost was first seen
        self.ghosts = set()              # pet serials seen dead (update: logged once per death)
        self.raise_guard = False         # a pet raised from its ghost: 'All Guard Me' before anything else (guard_raised)
        self.on_follow = False           # our last pet command was "All Follow Me" (say, or said by hand: heard_command)
        self.follow_said_t = -1e9        # when that "All Follow Me" was said (follow: no repeat while fresh)
        self.said_t = -1e9               # when the last command was said (say: SAY_GAP_S)
        self.pet_log = {}                # pet serial -> deque [(monotonic, hits share)], each change (update; pet_lasts)
        self.said_log = collections.deque(maxlen=8)   # [(monotonic, command)]: said by say, its echo not heard yet
        self.user_cmd = None             # (monotonic, command): the last pet command said by hand (heard_command)
        self.wipes = []                  # [(monotonic, {serial: type}, pet name)]: pet deaths and their groups (wiped)
        self.no_dip = None               # pets wiped twice at a group (wiped): {"group", "what", "t0"}; no dip meanwhile
        self.no_pet = None               # no live pet with a monster coming on (no_pet_flee): {"t0", "t", "legs"}
        self.no_pet_stuck = None         # ...and why it can't be got clear of: the leave (leave_reason)
        self.near_t = None               # a live pet last within PET_AWAY_R of us (pets), monotonic
        self.away = None                 # none within it and a monster on us (away_flee): {"t", "legs"}, as no_pet
        self.no_pet_cut = set()          # the tiles the way to no_pet_tile's tile refused (no_pet_near; no_pet_route)
        self.pinned_t = -1e9             # when stand_off last stayed in an area hit's reach for want of a tile
        self.divers = {}                 # serial of a diver that struck Logan -> {"kind", "hit", "at", "under"} (diver_watch)
        self.diver_said = None           # the dive the last "under" line was logged for: (serial, when)
        self.late_t = {}                 # pet serial -> when pet_too_late last gave up on it (loot_pets_lost)
        self.trail = collections.deque(maxlen=TRAIL_N)  # our tiles walked, the latest last (_pos_snap; no_pet_tile)
        self.backspawn = {}              # (x, y) -> stealther type: its spawn spot (seed_backspawn, sightings)
        self.backspawn_pending = []      # [(spot, kind, facet)] collected, not yet within BACKSPAWN_SEED_R
        self.spot_dead = {}              # (x, y) of a STEALTH_CLOSED spawn spot -> monotonic end of its respawn (spot_live)
        self.stealth_at = {}             # serial -> (type, (x, y)) of a STEALTH_CLOSED monster last seen (its death's spot)
        self.closed_said = None          # closed_step's last stop line (logged once)
        self.closed_hold = None          # approach's hold short of a closed tile (hold_key) while nothing moves
        self.approach_held = None        # approach_unsafe's last reason, logged once
        self.sighted = set()             # mobiles already looked at for a first sighting
        self.held_pets = {}              # countess copy serial -> [pet serial, monotonic of its '*transfixed*', seen]
        self.rejoin_at = {}              # pet serial -> ((x, y), monotonic) at our last walk back (rejoin)
        self.follow_until = 0.0          # 'All Follow Me' at pets stuck off a fight (rejoin, unlock): no walk back till then
        self.follow_called = False       # ...and 'All Guard Me' due once they are with us or it is over (care)
        self.pet_moves = {}              # pet serial -> ((x, y), monotonic of its last step, of its last one nearer us)
        self.pet_wait = None             # rejoin's wait for a coming pet: (serial, its least distance, when, last look)
        self.pet_stuck = None            # (serial, name, (x, y)) of the pet called off there on arrival (stuck_wait)
        self.locked_at = {}              # pet serial -> ((x, y, z), monotonic) since it stands locked off a monster's floor
        self.to_floor_t = -1e9           # monotonic of the last walk onto the pets' floor (to_floor)

    # ------------------------------------------------------------ bookkeeping
    def count(self, what: str, n: int = 1):
        self.counts[what] = self.counts.get(what, 0) + n
        self.h.count(what, n)

    def summary(self) -> dict:
        return {"pets": {f"0x{s:08X}": n for s, n in self.roster.items()}, **self.counts}

    def setup(self, st):
        """The roster (resolve), logged and remembered for this character; Abort without a pet. A mobile beside us
        that may be a pet but whose "(tame)" / "(bonded)" line hasn't come is single-clicked first, as the stock client
        does (agent_link.look_at), so its line comes."""
        world = st["world"]
        character = world["self"].get("name")
        if not self.a.pet and (look := untagged_near(world, self.h.pos(st))):
            h = self.h
            for s in look[:LOOK_MAX]:
                h.human.wait("use")
                agent_link.look_at(h.link, s, known_name=bool((world["mobiles"].get(f"0x{s:08X}") or {}).get("name")))
            st = h.link.wait(lambda s2: not untagged_near(s2["world"], h.pos(s2)), LOOK_WAIT_S) or h.state()
            world = st["world"]
            seen = [world["mobiles"].get(f"0x{s:08X}") or {} for s in look[:LOOK_MAX]]
            log(f"looked at {len(seen)} untagged mobile(s) beside us: "
                + ", ".join(f"{m.get('name') or '?'} {m.get('pet') or 'no pet line'}" for m in seen))
        self.roster, how = resolve(world, self.h.pos(st), self.a.pet or [], remembered(self.h.memory, character))
        if not self.roster:
            raise Abort("--pets: no pet of ours in view (claim them first, or name them with --pet)")
        log(f"pets ({how}): " + ", ".join(f"{n} 0x{s:08X}" for s, n in self.roster.items()))
        remember(self.h.memory, character, self.roster)
        now = time.monotonic()
        self.seen_t = {s: now for s in self.roster}
        self.ev_upto = self.spray_upto = len(self.h.link.events)
        self.seed_backspawn(st)
        self.traps_load(st)

    def seed_backspawn(self, st):
        """Spawn spots of the stealthers (aggro.stealthy) and of a corpse purger or blightmare (aggro.respawn_r) from
        first sightings only: the Mausoleum's and Tidal Tomb's observed ones (SPAWNS_PATHS: each scenario's `spawns`,
        every first-seen position in the captures, on its facet) here and where one is first seen idle this run
        (update). Not the store's kills of them: a kill record holds our tile at the kill, not the spawn (live
        2026-11-05 10:16:36-10:17:30, hunt-20261105-094620-aa2f: a shade wolf "spot" at (5259, 653), Logan's tile at a
        2026-10-25 22:40 kill, outscored the only tiles that saw two bound souls on the pets; 35 s, no bard skill).
        One spot per BACKSPAWN_MERGE tiles. Collected here (setup), each added when we come within BACKSPAWN_SEED_R of
        it (seed_near, every update): a run sets up at home and recalls in, and until 2026-10-31 only the spots within
        BACKSPAWN_SEED_R of the setup were added, so from the first --enter-recall runs (2026-10-21) the fight level's,
        380+ tiles off, never were (no "backspawn:" line live since 2026-10-20 23:04, none in the simulator's runs from
        home; live 2026-10-31 11:57:17 Logan was bitten beside the vampiric consort's spot (5243, 633), 3 ahead of the
        pets)."""
        found = []
        for path in SPAWNS_PATHS:
            try:
                with open(path, encoding="utf-8") as f:
                    sc = json.load(f)
            except OSError:
                continue
            facet = sc.get("facet") or 0
            found += [(tuple(s["at"][:2]), s["key"], facet) for s in sc.get("spawns") or []
                      if aggro.respawn_r(s["key"]) is not None]
        self.backspawn_pending = found
        self.seed_near(st)

    def seed_near(self, st):
        """The collected spawn spots (seed_backspawn) within BACKSPAWN_SEED_R of us on our facet into backspawn."""
        if not self.backspawn_pending or (pos := self.h.pos(st)) is None:
            return
        facet = (st["world"].get("self") or {}).get("map") or 0
        n0, left = len(self.backspawn), []
        for spot, kind, f in self.backspawn_pending:
            if f == facet and cheb(spot, pos) <= BACKSPAWN_SEED_R:
                self.add_backspawn(spot, kind)
            else:
                left.append((spot, kind, f))
        self.backspawn_pending = left
        if len(self.backspawn) > n0:
            log(f"backspawn: {len(self.backspawn)} stealther and shy spawn spot(s) from first sightings known here; "
                f"standing out of their sight")

    def add_backspawn(self, spot, kind):
        if not any(cheb(spot, s) <= BACKSPAWN_MERGE for s in self.backspawn):
            self.backspawn[tuple(spot)] = kind

    def pets(self, st) -> list[dict]:
        """Our pets in view: serial, name, frac (hits share; pets' hits come as a share of 100),
        dist, dead, x, y, poisoned."""
        world, pos, now = st["world"], self.h.pos(st), time.monotonic()
        out = []
        for s, name in self.roster.items():
            m = world["mobiles"].get(f"0x{s:08X}")
            if m is None or m.get("x") is None:
                continue
            self.seen_t[s] = now
            if not m.get("dead"):
                self.seen_at[s] = (m["x"], m["y"])
                if cheb(pos, self.seen_at[s]) <= PET_AWAY_R:
                    self.near_t = now
            out.append({"serial": s, "name": name, "frac": self.h.frac(m), "dist": cheb(pos, (m["x"], m["y"])),
                        "dead": bool(m.get("dead")), "x": m["x"], "y": m["y"], "z": m.get("z"),
                        "war": bool((m.get("flags") or 0) & aggro.WAR),
                        "poisoned": bool(m.get("poisoned")) or now - self.poisoned_t.get(s, -1e9) < POISON_S})
        return out

    def update(self, st):
        """Events since the last look: the vet channel's end, Barding Breaks over creatures, pets
        poisoned, dead creatures forgotten."""
        now = time.monotonic()
        self._pos_snap(st)
        for p in self.pets(st):
            seen = self.pet_log.setdefault(p["serial"], collections.deque(maxlen=60))
            if not seen or seen[-1][1] != p["frac"]:
                seen.append((now, p["frac"]))
        evs, ets = self.h.link.events, self.h.link.event_t
        for i in range(self.ev_upto, len(evs)):
            e = evs[i]
            kind, text = e.get("ev"), e.get("text") or ""
            s = serial_of(e["serial"]) if e.get("serial") is not None else None
            if kind == "speech_heard" and text == TEXT_SHOCK:
                if s == self.h.me(st):
                    self.shock = (now - heard_age(ets[i]), tuple(self.h.pos(st)[:2]))
                elif s in self.roster:
                    self.shock_pet_t = now - heard_age(ets[i])
            elif kind == "speech_heard" and s is not None and s not in self.roster and text.startswith("*"):
                self.emote_watch(st, s, text, now, ets[i])      # the defaults: an unknown emote, a known one's reach
            elif kind == "effect" and e.get("source") and e.get("target") == self.h.me(st) \
                    and serial_of(e["source"]) not in self.roster:
                if e.get("type") == 0:
                    self.h.shot_from[serial_of(e["source"])] = now - heard_age(ets[i])
                self.shot_watch(st, serial_of(e["source"]), ets[i])
            elif kind == "speech_heard" and s == self.h.me(st) and text.startswith("-") and text[1:].isdigit():
                if DIVER_STRUCK and int(text[1:]) >= DIVER_HIT:
                    self.diver_hit(st, now - heard_age(ets[i]))
                if 0 <= now - heard_age(ets[i]) - self.shock_pet_t <= SHOCK_NEAR_S:
                    self.shock = (self.shock_pet_t, tuple(self.h.pos(st)[:2]))
                if self.cues:
                    self.reach_watch(st, ets[i], int(text[1:]))
                self.far_watch(st)
            elif kind == "speech_heard" and s == self.h.me(st) and text.strip().lower() in COMMANDS:
                self.heard_command(text.strip().lower(), now - heard_age(ets[i]))
            if kind == "speech_heard" and s in (None, 0, 0xFFFFFFFF):
                if text in (TEXT_VET_FINISH, TEXT_VET_FAR):
                    self.vet_busy_until = min(self.vet_busy_until, now)
                    if text == TEXT_VET_FAR:
                        self.count("vet_too_far")
                        log("vet supplies: too far from every pet at the finish")
                elif text == TEXT_VET_BEGIN:
                    # ours, or his own Razor vet loop's (live 2026-10-18 21:14:14.0 and 21:14:29.1): no try meanwhile
                    self.vet_busy_until = max(self.vet_busy_until, now + VET_BUSY_S)
                elif m := SONG_ENDS.match(text):
                    sid = {v: k for k, v in SONG_NAMES.items()}[m.group(1)]
                    self.songs[sid] = 0.0                   # live: 15 min 4 s after it started
                elif text in GRIPPERS.values():
                    self.grip = (now - heard_age(ets[i]), {k for k, g in GRIPPERS.items() if g == text})
            elif kind == "speech_heard" and s is not None:
                if s in self.roster and text == TEXT_POISONED:
                    self.poisoned_t[s] = now
                elif text == TEXT_CHARGES and s not in self.roster:
                    m = st["world"]["mobiles"].get(f"0x{s:08X}") or {}
                    kind = type_key((st["world"].get("labels") or {}).get(f"0x{s:08X}") or m.get("name"))
                    if kind and kind not in self.chargers:
                        self.chargers.add(kind)
                        log(f"{kind} charges: standing {CHARGE_SAFE_R} tiles off it and the pet it fights")
                    self.windups[s] = (now - heard_age(ets[i]), text)
                elif text in TELEGRAPHED and s not in self.roster:
                    self.windups[s] = (now - heard_age(ets[i]), text)
                elif text == TEXT_BLINK and s not in self.roster:
                    target = self.blink_target(st, s)
                    self.blinks[s] = (now, target)
                    if target in self.roster:
                        log(f"0x{s:08X} phases: it lands on {self.roster[target]} in ~1.5 s")
                elif text == TEXT_TRANSFIXED and s not in self.roster and (pet := next(
                        (p for p, n in self.roster.items() if n == (e.get("name") or (
                            st["world"]["mobiles"].get(f"0x{s:08X}") or {}).get("name"))), None)) is not None:
                    self.held_pets[s] = [pet, now, False]
                    log(f"{self.roster[pet]} transfixed (a hostile copy 0x{s:08X} on its tile)")
                elif "barding break" in text.lower() and s not in self.roster:
                    fx = self.effects.setdefault(s, {})
                    fx["calm"], fx["immune"] = 0.0, now + BREAK_IMMUNE_S
                    log(f"barding break on 0x{s:08X}: no peace or provocation at it for {BREAK_IMMUNE_S:.0f} s")
            elif kind == "mobile_death" and s is not None:
                self.effects.pop(s, None)
                self.bard_said.pop(s, None)
                self.attack_t.pop(s, None)
                self.emotes.pop(s, None)
                self.cues.pop(s, None)
                self.pet_hurt.discard(s)
                self.hurt_seen.pop(s, None)
                if (seen := self.stealth_at.pop(s, None)) is not None:
                    self.stealth_dead(seen[0], seen[1], now)
        self.ev_upto = len(evs)
        if self.divers:
            self.diver_watch(st, now)
        self.spray_watch(st)
        self.hurt_watch(st, now)
        self.free_pets(st, now)
        for s in [s for s, (t, _) in self.blinks.items() if now - t > BLINK_S]:
            del self.blinks[s]
        for s in [s for s, (t, text) in self.windups.items() if now - t > TELEGRAPHED[text][2]]:
            del self.windups[s]
        for s in [s for s, (t, _text) in self.emotes.items() if now - t > DEFAULT_EMOTE_S]:
            del self.emotes[s]
        for s in [s for s, (t, text, k) in self.target_emotes.items() if now - t > TARGET_EMOTES[text][k][2]]:
            del self.target_emotes[s]
        for s in [s for s, (t, cue, k, _tiles) in self.cue_tiles.items() if now - t > TARGET_EMOTES[cue][k][2]]:
            del self.cue_tiles[s]
        for p in self.pets(st):
            s = p["serial"]
            if p["dead"] and s not in self.ghosts:
                self.ghosts.add(s)
                self.dead_since.setdefault(s, now)
                # no 'All Follow Me': the ghost comes back to us by itself, and the command would call the live pets off
                # their fight and bring it over to us (user 2026-12-20, knowledge #17409)
                log(f"{p['name']} is dead: its ghost comes back to us by itself to be resurrected by the vet supplies")
                self.wiped(st, p, now)
            elif not p["dead"] and s in self.dead_since:
                self.ghosts.discard(s)
                del self.dead_since[s]
                self.guard_needed = self.raise_guard = True
                self.count("pet_res")
                log(f"{p['name']} is alive again ({p['frac']:.0%})")
        fire = self.fire_tiles(st)
        mv = self.h.mover
        for k in [k for k in mv.danger if isinstance(k, str) and k.startswith("fire:")
                  and mv.danger[k][0] not in fire]:
            del mv.danger[k]
        for t in fire:
            mv.danger.setdefault(f"fire:{t[0]},{t[1]}", (t, 0))   # routes step round it (Mover.danger_cost)
        self.seed_near(st)
        labels = st["world"].get("labels") or {}
        for key, mob in st["world"]["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or mob.get("x") is None or mob.get("pet"):
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if kind in aggro.STEALTH_CLOSED:
                self.stealth_at[s] = (kind, (mob["x"], mob["y"]))
            if s in self.sighted:
                continue
            self.sighted.add(s)
            if kind and aggro.respawn_r(kind) is not None and not (mob.get("flags") or 0) & aggro.WAR:
                self.add_backspawn((mob["x"], mob["y"]), kind)        # idle where we first saw it: its spawn

    def spot_live(self, spot) -> bool:
        """A STEALTH_CLOSED spawn spot whose monster may stand there now: no death of its type seen near it
        (stealth_dead) within STEALTH_RESPAWN_MIN_S."""
        return time.monotonic() >= self.spot_dead.get(tuple(spot[:2]), 0.0)

    def stealth_dead(self, kind, at, now):
        """A STEALTH_CLOSED monster died at `at`: each known spot of its type within STEALTH_DEAD_R of it is open (not
        live) for STEALTH_RESPAWN_MIN_S."""
        spots = [s for s, k in self.backspawn.items() if k == kind and cheb(s, at) <= STEALTH_DEAD_R]
        for s in spots:
            self.spot_dead[s] = now + STEALTH_RESPAWN_MIN_S
        if spots:
            log(f"backspawn: the {kind} died at {at}; its spawn spot(s) {', '.join(str(s) for s in spots)} open for "
                f"{STEALTH_RESPAWN_MIN_S:.0f} s")

    @contextlib.contextmanager
    def around_stealth(self):
        """For a patrol walk (crawl.Crawl.idle): the live STEALTH_CLOSED spawn spots as the Mover's danger zones
        (`stealth:x,y`, aggro.STEALTH_CLOSED_R), so its route bends round them where it can (Mover.danger_cost); taken
        out again after. Not for the fight's walks: as standing zones a vet walk to a pet 7 off went 101 steps round
        the consort's spot (sim/fight1031.py 1157), out of the pets' reach."""
        mv, keys = self.h.mover, []
        for s, k in self.backspawn.items():
            if k in aggro.STEALTH_CLOSED and self.spot_live(s):
                key = f"stealth:{s[0]},{s[1]}"
                mv.danger[key] = (s, aggro.STEALTH_CLOSED_R)
                keys.append(key)
        try:
            yield bool(keys)
        finally:
            for key in keys:
                mv.danger.pop(key, None)

    def closed_step(self, st, label: str) -> str | None:
        """A walk's stop (Mover.walk_to `stop`): its next route tile (Mover.route) closed (aggro.View.stealth_closed: within
        STEALTH_CLOSED_R of a live vampiric consort's spawn spot with no pet beside it or nearer the spot) and no
        farther from that spot than here (walking out of it or along its edge goes on). -> STEALTH_STOP's reason, the
        stop logged once: "toward a target: stopping at (x, y): (x, y) is 2 from the vampiric consort's spawn spot
        (5243, 633) with no pet beside us" (live 2026-10-31 11:57:16.99: the approach walked Logan to (5245, 635), 3
        ahead of the pets; bitten there 0.3 s later)."""
        route = getattr(self.h.mover, "route", None)
        if not route or not getattr(self, "backspawn", None):
            return None
        v = self.view(st)
        if not v.closed:
            return None
        here = tuple(v.pos[:2])
        try:
            nxt = route[route.index(here) + 1]
        except (ValueError, IndexError):
            return None
        c = v.stealth_closed(nxt)
        if c is None:
            return None
        spot, kind, d = c
        now = v.stealth_closed(here)
        if now is not None and now[0] == spot and d >= now[2]:
            return None
        line = f"{label}: stopping at {here}: {tuple(nxt)} is {d} from the {kind}'s spawn spot {spot} with no pet beside us"
        if line != self.closed_said:
            log(line)
            self.closed_said = line
            self.count("stealth_stops")
        return f"{STEALTH_STOP}: {tuple(nxt)} is {d} from the {kind}'s spawn spot {spot}"

    @staticmethod
    def fire_tiles(st) -> set:
        """(x, y) never to stand on now: the fire on the ground (FIRE_GRAPHICS; a fire field, FIRE_FIELD_GRAPHICS in
        FIRE_FIELD_HUES: a pyromancer's, a burning ash tree's; a boiler's boiling pool) and each tile within reach of a
        GROUND_POPS item (pop_tiles: a clearwater grouper's bubble, an embalmer's puddle)."""
        return {(it["x"], it["y"]) for it in st["world"]["items"].values()
                if it.get("container") is None and it.get("x") is not None
                and (it.get("graphic") in FIRE_GRAPHICS
                     or it.get("graphic") in FIRE_FIELD_GRAPHICS and (it.get("hue") or 0) in FIRE_FIELD_HUES
                     or it.get("graphic") == BOILING_POOL and it.get("hue") == BOILING_POOL_HUE)} \
            | set(Team.pop_tiles(st))

    @staticmethod
    def pop_tiles(st) -> dict:
        """{(x, y): (the item's (x, y), its GROUND_POPS name)} for each tile within its reach of a GROUND_POPS item on
        the ground (its graphics in its hue): where its burst lands."""
        out = {}
        for it in st["world"]["items"].values():
            if it.get("container") is not None or it.get("x") is None:
                continue
            name = next((n for n, (gs, hue, _r, _w) in GROUND_POPS.items()
                         if it.get("hue") == hue and it.get("graphic") in gs), None)
            if name is None:
                continue
            b, r = (it["x"], it["y"]), GROUND_POPS[name][2]
            for dx in range(-r, r + 1):
                for dy in range(-r, r + 1):
                    out.setdefault((b[0] + dx, b[1] + dy), (b, name))
        return out

    # ------------------------------------------------------------ what the pets are doing
    def engaged(self, st, serial: int) -> bool:
        """The pets are fighting `serial`: it was hurt within ENGAGED_S with a live pet within PET_REACH."""
        if time.monotonic() - self.h.hurt_t.get(serial, -1e9) > ENGAGED_S:
            return False
        m = st["world"]["mobiles"].get(f"0x{serial:08X}")
        return m is not None and m.get("x") is not None and any(
            not p["dead"] and cheb((p["x"], p["y"]), (m["x"], m["y"])) <= PET_REACH for p in self.pets(st))

    def pets_hurt(self, st, serial: int) -> bool:
        """engaged, and a hit on `serial` was the pets' as far as we can tell (hurt_watch): our skill at one no pet has
        hurt is the first act at it and brings it on us (BARD_OTHERS_HURT)."""
        if not BARD_PAIR_HURT:
            return self.engaged(st, serial)
        self.hurt_watch(st, time.monotonic())
        return serial in self.pet_hurt and self.engaged(st, serial)

    def hurt_watch(self, st, now: float):
        """Which monsters the pets have hurt (pet_hurt): a hit on one with a live pet within PET_REACH while it is in no
        provoked pair of ours. The two of a pair hurt each other, so the victim of our provocation read as engaged with
        no pet's hit on it, and the Discordance at it ("on the pets, not the target") put it on us when the pair ended
        (the simulator's World._act; Tidal Tomb level 2, 144 runs with front and duck: 6 such Discordances an hour, 70
        an hour on Logan from the monsters they turned)."""
        mobiles = st["world"]["mobiles"]
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        for s, t in self.h.hurt_t.items():
            if self.hurt_seen.get(s) == t or s in self.roster:
                continue
            self.hurt_seen[s] = t
            fx = self.effects.get(s) or {}
            if s in self.pet_hurt or (fx.get("onto") is not None and fx.get("calm", 0) + PAIR_LINGER_S > now):
                continue
            m = mobiles.get(f"0x{s:08X}")
            if m is not None and m.get("x") is not None and any(cheb(p, (m["x"], m["y"])) <= PET_REACH for p in pets):
                self.pet_hurt.add(s)

    def pet_attackers(self, st) -> set[int]:
        """Monsters fighting our pets: in war mode within PET_NEAR of a pet that took damage lately."""
        import threats
        world, now = st["world"], time.monotonic()
        labels = world.get("labels") or {}
        hurt = [p for p in self.pets(st) if not p["dead"] and now - self.h.hurt_t.get(p["serial"], -1e9) <= ENGAGED_S]
        out = set()
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None or mob.get("pet") \
                    or mob.get("notoriety") not in combat.ATTACKABLE_NOTORIETY \
                    or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            if any(cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= PET_NEAR for p in hurt) \
                    and threats.identify(mob, labels.get(key))[0] == "monster":
                out.add(s)
                self.fought[s] = (mob, now)
        return out

    def elsewhere(self, st, mob: dict, serial: int) -> str | None:
        """Who `mob` (`serial`) fights when it's someone else's fight: in war mode with another player, or a pet not ours,
        within ELSEWHERE_R (user 2026-10-17: "The runner seems not to have a concept of mobs that are fighting
        other players (and their pets). It 'waits for them to come on' but the mob is already aggro'd on something
        else"), or trading shots, spells or swings with one at any distance (HuntLoop.fighters; ELSEWHERE_RANGED), unless
        it is on us (HuntLoop.attackers, or a shot of its at us within loop_hunt.RANGED_S). The name of the nearest such
        mobile, else None."""
        got = self.elsewhere_at(st, mob, serial)
        if got is None:
            return None
        if got[2]:
            from loop_hunt import RANGED_S
            if time.monotonic() - self.h.shot_from.get(serial, -1e9) <= RANGED_S \
                    or any(serial_of(a["serial"]) == serial for a in self.h.attackers(st)):
                return None
        return got[0]

    def elsewhere_at(self, st, mob: dict, serial: int) -> tuple | None:
        """(name, (x, y), from range) of the one `mob` fights: beside it, else one it trades blows with from further off
        while our pets don't fight it (pets_fight). Not from range in --winterlands, where other players' monsters are
        fair game (playbook P16) and most stand in somebody's shot. None when nobody does."""
        import threats
        ranged = ELSEWHERE_RANGED and not getattr(self.a, "winterlands", None)
        labels = st["world"].get("labels") or {}
        for key, o in self.h.fighters(st, mob, serial if ranged else None):
            if threats.identify(o, labels.get(key))[1] or o.get("pet"):
                near = (mob.get("flags") or 0) & threats.FLAG_WARMODE \
                    and cheb((o["x"], o["y"]), (mob["x"], mob["y"])) <= ELSEWHERE_R
                if near or not self.pets_fight(st, serial):
                    return labels.get(key) or o.get("name") or key, (o["x"], o["y"]), not near
                return None
        return self.their_sight(st, mob, serial) if THEIRS_SIGHT and ranged else None

    def their_sight(self, st, mob: dict, serial: int) -> tuple | None:
        """elsewhere_at's row for an awake monster with a hit round its target (TARGET_AREA_FAR) before any blow of its
        is seen (THEIRS_SIGHT): the nearest other player, or pet not ours, in its reach and sight and nearer it than Logan
        and every live pet of ours; the one it was so found on stays it, ours nearer or not, while in its reach and sight.
        None: none such, or our pets fight it or are sent at it."""
        import threats
        labels = st["world"].get("labels") or {}
        wide = TARGET_AREA_FAR.get(type_key(labels.get(f"0x{serial:08X}") or mob.get("name")))
        if wide is None or mob.get("x") is None or not (mob.get("flags") or 0) & threats.FLAG_WARMODE \
                or serial == self.kill_order or (self.patrol is not None and self.patrol["serial"] == serial) \
                or self.pets_fight(st, serial):
            self.their_first.pop(serial, None)
            return None
        at, first = (mob["x"], mob["y"]), self.their_first.get(serial)
        us = min(cheb(t, at) for t in (self.h.pos(st)[:2], *((p["x"], p["y"]) for p in self.pets(st) if not p["dead"])))
        best = None
        for key, o in st["world"]["mobiles"].items():
            if o.get("x") is None or o.get("dead") or serial_of(key) in self.roster or serial_of(key) == self.h.me(st):
                continue
            d = -1 if key == first else cheb((o["x"], o["y"]), at)
            if d >= us or (best is not None and d >= best[0]) \
                    or not (o.get("pet") or threats.identify(o, labels.get(key))[1]):
                continue
            if self.view(st).sees({"pos": (*at, mob.get("z") or 0)}, (o["x"], o["y"]), wide[0]):
                best = (d, key, labels.get(key) or o.get("name") or key, (o["x"], o["y"]))
        if best is None:
            self.their_first.pop(serial, None)
            return None
        self.their_first[serial] = best[1]
        return best[2], best[3], True

    def pets_fight(self, st, serial: int) -> bool:
        """Our pets are in a real fight with `serial`: they hurt it lately (engaged) or it fights one beside it
        (pet_attackers)."""
        return self.engaged(st, serial) or serial in self.pet_attackers(st)

    def our_fight(self, st, v) -> bool:
        """A fight of ours is on: a monster in war mode on us or the pets, or within reach (aggro.View.engaged) and not
        on someone else's side (elsewhere: another player's fight beside us is none of ours; front and duck go by this)."""
        mobiles = st["world"]["mobiles"]
        return any(m["serial"] in v.attacking
                   or self.elsewhere(st, mobiles.get(f"0x{m['serial']:08X}") or {"flags": aggro.WAR}, m["serial"]) is None
                   for m in v.engaged())

    def theirs_near(self, st, v) -> set[int]:
        """The serials of what fights near us (aggro.View.engaged) that is on someone else (elsewhere)."""
        mobiles = st["world"]["mobiles"]
        return {m["serial"] for m in v.engaged()
                if self.elsewhere(st, mobiles.get(f"0x{m['serial']:08X}") or {}, m["serial"]) is not None}

    def others(self, st, serial: int) -> list[int]:
        """Other monsters in the fight within BARD_RANGE, nearest first: attacking us or the pets."""
        pos = self.h.pos(st)
        fighting = {serial_of(a["serial"]) for a in self.h.attackers(st)} | self.pet_attackers(st)
        out = []
        for s in fighting - {serial}:
            mob, _ = self.h.live_target(st, s, BARD_RANGE)
            if mob is not None:
                out.append((cheb(pos, (mob["x"], mob["y"])), s))
        return [s for _, s in sorted(out)]

    def provoke_pool(self, st, serial: int) -> list[int]:
        """The monsters but `serial` a provocation may pair, nearest first: the fight's (others), and those on the pets
        it doesn't count yet: in war mode within PROVOKE_ON_PETS_R of a live pet (its melee reach + 1 where farther: a
        reach-2 swinger fights from 2), on our floor, in nobody else's fight (elsewhere), within BARD_RANGE of us. Not
        those while a monster other than `serial` is on us: the one on us is the pair's to take, not left free
        (provoke_victims' rule)."""
        import threats
        h = self.h
        fight = self.others(st, serial)
        mine = {serial_of(a["serial"]) for a in h.attackers(st)} - {serial}
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        if not PROVOKE_ON_PETS or mine or not pets:
            return fight
        world, pos = st["world"], h.pos(st)
        labels, seen = world.get("labels") or {}, set(fight)
        extra = []
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s == serial or s in seen or s in self.roster or s in h.dead or mob.get("x") is None or mob.get("pet") \
                    or mob.get("notoriety") not in combat.ATTACKABLE_NOTORIETY \
                    or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            xy = (mob["x"], mob["y"])
            r = max(PROVOKE_ON_PETS_R, aggro.melee_reach(type_key(labels.get(key) or mob.get("name"))) + 1)
            if not any(cheb(p, xy) <= r for p in pets) or h.live_target(st, s, BARD_RANGE)[0] is None \
                    or threats.identify(mob, labels.get(key))[0] != "monster" or not h.on_our_floor(st, s, mob) \
                    or self.elsewhere(st, mob, s) is not None:
                continue
            extra.append((cheb(pos, xy), s))
        if not extra:
            return fight
        dist = {s: cheb(pos, (m["x"], m["y"])) for s in fight if (m := world["mobiles"].get(f"0x{s:08X}"))}
        return [s for _, s in sorted([(dist.get(s, BARD_RANGE), s) for s in fight] + extra)]

    # ------------------------------------------------------------ rules
    def leave_reason(self, st):
        """(why, severity) to leave for the pets' sake, else None. --heal-in-place: a pet below
        --pet-leave-at is healed where it stands while vet supplies last (user 2026-10-13)."""
        now = time.monotonic()
        if self.flee_stuck is not None and self.flee_seers(st):
            return self.flee_stuck + ": leaving", "attention"
        if self.no_pet_stuck is not None:
            if self.dead_since and not any(not p["dead"] for p in self.pets(st)):
                return self.no_pet_stuck + ": leaving", "attention"
            self.no_pet = self.no_pet_stuck = None          # a pet alive again (raised, or at home): over
        if LEAVE_WIPED and self.no_dip is not None:
            awake = [m for m in self.view(st).mobs if m["war"] and m["serial"] in self.no_dip["group"]]
            falls = self.no_dip.get("falls", 0)
            if len(awake) >= LEAVE_WIPED_N and (not WIPE_FALLBACK or (
                    falls >= WIPE_FALLBACK_LEGS and (rg := self.no_dip.get("regroup")) is not None
                    and rg["over"] is not None and not self.pet_up(st) and self.wipe_chased(st, awake))):
                return (f"pets wiped twice at the {self.no_dip['what']}, {len(awake)} of it still awake"
                        + (f" and after us through {falls} fall backs, no pet up" if WIPE_FALLBACK else "")
                        + ": leaving a losing fight"), "attention"
        seen = {p["serial"]: p for p in self.pets(st)}
        for s, name in self.roster.items():
            p = seen.get(s)
            if p is None:
                if now - self.seen_t.get(s, now) > PET_MISSING_S:
                    return f"{name} out of view for {PET_MISSING_S:.0f} s", "attention"
                continue
            if p["dead"]:
                if now - self.dead_since.setdefault(s, now) <= RES_TRY_S \
                        and healing.in_pack(st["world"], self.h.me(st), VET_SUPPLIES_GRAPHIC):
                    continue                              # vet supplies resurrect its ghost (TEXT_VET_RES)
                return f"{name} is dead", "attention"
            if p["frac"] < self.a.pet_leave_at and not (
                    self.a.heal_in_place and healing.in_pack(st["world"], self.h.me(st), VET_SUPPLIES_GRAPHIC)):
                return f"{name} at {p['frac']:.0%} hits (below {self.a.pet_leave_at:.0%})", "attention"
        return None

    def down(self, st) -> str | None:
        """Why not to go back in: a pet dead or out of view."""
        seen = {p["serial"]: p for p in self.pets(st)}
        for s, name in self.roster.items():
            if s not in seen:
                return f"{name} is not with us"
            if seen[s]["dead"]:
                return f"{name} is dead"
        return None

    # ------------------------------------------------------------ speech
    def say(self, text: str) -> bool:
        mv = self.h.mover
        if mv.held():
            # transfixed, we are silenced (agent_link.HELD_SILENCED_TEXT; live 2026-10-17 15:27:06 an "All Guard Me" and
            # 2026-10-21 09:49:20.84 the leave's "All Follow Me" lost so): nothing else works meanwhile either (steps
            # denied, items and skills refused), so the command waits the hold out
            mv.wait_held(f'saying "{COMMANDS[text.lower()]}"')
        self.h.human.wait("hotkey")       # a Razor "Say" hotkey (humanize SCRIPT_MEDIAN)
        if (gap := self.said_t + SAY_GAP_S - time.monotonic()) > 0:
            time.sleep(gap)               # the server's speech throttle would drop it
        self.h.link.act(command(text))
        self.said_t = time.monotonic()
        self.said_log.append((self.said_t, text.lower()))
        self.count("commands")
        self.on_follow = text.lower() == "all follow me"
        if self.on_follow:
            self.follow_said_t = time.monotonic()
        log(f'said "{COMMANDS[text.lower()]}"')
        return True

    def heard_command(self, cmd: str, t_heard: float):
        """Our own pet command `cmd` (a COMMANDS key) heard back from the server at monotonic `t_heard`, its arrival, not
        the tick that reads it (update; live hunt-20261224-141006-5bb5 14:10:40: our own 'All Follow Me' of 14:10:30,
        read after the recall's walk, taken for the user's and the pets counted on follow right after 'All Guard Me'; six
        times in that run): the echo of one say() sent
        (said_log, within SAY_ECHO_S), else one said by hand in the client (the user, before or instead of pausing the
        agent gate). Our pet state follows it (on_follow, the guard's) and user_cmd keeps it for the leave
        (HuntLoop.leave_hold, leave_by_one_gate's stop). Live hunt-20261220-115911-f669 12:21:43.26 the user's 'All Guard
        Me' with a greater frenzyfin after the pets during the hits leave's walk out: the runner, still counting the pets
        on follow, walked on 15 tiles from them into a giant astral zoa's reach (-43)."""
        mine = next((i for i, (t, c) in enumerate(self.said_log) if c == cmd and t_heard - t <= SAY_ECHO_S), None)
        if mine is not None:
            del self.said_log[mine]
            return
        self.user_cmd = (t_heard, cmd)
        log(f'the pets told "{COMMANDS[cmd]}" by hand')
        if t_heard < self.said_t:
            return                        # a command of ours went out after it: that one stands
        self.on_follow = cmd == "all follow me"
        if self.on_follow:
            self.follow_said_t = t_heard
        elif cmd == "all guard me":
            self.guard_t, self.guard_needed, self.kill_order, self.kill_mark = t_heard, False, None, None

    def user_said(self, since: float) -> str | None:
        """The pet command said by hand (heard_command) at or after monotonic `since`, if it isn't 'All Follow Me': the
        pets told to fight, not to come along."""
        if self.user_cmd is None or self.user_cmd[0] < since or self.user_cmd[1] == "all follow me":
            return None
        return COMMANDS[self.user_cmd[1]]

    def free_pets(self, st, now: float):
        """A pet out of a vampire countess' transfix (its copy gone from view, or PET_HELD_MAX_S): with something on
        us (an attacker, or a hit on us within HIT_ON_US_S: she casts too, no swing to read), "All Guard Me" at once,
        past GUARD_REPEAT_S (user 2026-10-21: "once the tank is transfixed and the countess aggros on our character
        ... 'All Guard Me' to get the aggro back on the tank once it is un-transfixed"; live hunt-20261021-091743-38b6
        09:48:53-09:49:53 none in six releases, the countess fight going on throughout)."""
        for c, held in list(self.held_pets.items()):
            pet, t0, seen = held
            m = st["world"]["mobiles"].get(f"0x{c:08X}")
            up = m is not None and m.get("x") is not None
            held[2] = seen or up
            if not (seen and not up) and now - t0 < PET_HELD_MAX_S:
                continue
            del self.held_pets[c]
            if any(o[0] == pet for o in self.held_pets.values()) or pet in self.dead_since:
                continue                          # transfixed again meanwhile, or dead
            name, on_us = self.roster.get(pet, f"0x{pet:08X}"), self.h.attackers(st)
            hit = now - self.h.hurt_t.get(self.h.me(st), -1e9)
            if on_us or hit <= HIT_ON_US_S:
                who = (on_us[0]["name"] or on_us[0]["serial"]) if on_us else f"a hit {hit:.1f} s ago"
                log(f"{name} free of the transfix after {now - t0:.1f} s, {who} on us: 'All Guard Me'")
                self.guard_needed, self.guard_t = True, -1e9
            else:
                log(f"{name} free of the transfix after {now - t0:.1f} s")

    def busy_healing(self, st) -> bool:
        """Don't walk on yet: a pet in reach below CALM_HEAL_AT or poisoned, a pet's ghost waiting for a channel, or us
        below --heal-at (vet_needed, calm), and supplies are there; while one of those holds, a channel running is
        waited out too (a step shortens its reach to 1, wiki Veterinary). Moving on at once from a cleared area
        (--crawl-depleted-s 5) otherwise left with a hurt gravebug and broke channels mid-way. A pet only a few hits
        short doesn't hold the patrol, nor its channel (until 2026-10-24 any pet below --pet-heal-at 0.95 did; user:
        "waiting to heal before moving on when a pet is just missing a few HP")."""
        return (
            (self.vet_needed(st, self.pets(st), calm=True) is not None or bool(self.dead_since))
            and bool(healing.in_pack(st["world"], self.h.me(st), VET_SUPPLIES_GRAPHIC)))

    def guard(self) -> bool:
        """'All Guard Me' (not within GUARD_REPEAT_S of the last, nor over a patrol of ours under way with nothing on us:
        patrol_watch says it at the patrol's end). Live 2026-12-24 00:10:06-17 (hunt-20261223-232703-2cd5, run
        review finding 5): one owed since a kill went out 2 s after 'All Patrol', the pets were back in 3 s, he stood till
        "not on it after 10 s"; 6 of 317 patrols since 2026-12-18."""
        now = time.monotonic()
        if now - self.guard_t < GUARD_REPEAT_S:
            return False
        if self.patrol is not None and now - self.patrol["t"] <= PATROL_WAIT_S and not self.h.attackers(self.h.link.last):
            return False
        self.h.doing("pets", "Telling the pets to guard me")
        self.say("all guard me")
        self.guard_t, self.guard_needed, self.kill_order, self.kill_mark = time.monotonic(), False, None, None
        return True

    def kill_idle(self, st, mob: dict, serial: int) -> bool:
        """The pets' last 'All Kill' didn't take (KILL_IDLE_S): they stand beside us, off guard, no blow between them and
        `mob` (`serial`) since. How near they stand to it says nothing: they stand by us, and so does what hits us.
        Live 2026-12-24 22:09:11-25 (hunt-20261224-215418-906b): 'All Kill' at a boreal outrider, the pets back at
        Logan's side 3 s later and idle there under its harpoons till the user said 'All Guard Me'; they killed it
        then."""
        now = time.monotonic()
        t = self.kill_t.get(self.kill_order, -1e9)
        return self.kill_order is not None and now - t >= KILL_IDLE_S and self.pets_idle(st, mob, serial, t)

    def pets_idle(self, st, mob: dict, serial: int, since: float) -> bool:
        """Every live pet within KILL_IDLE_R of us and no blow between them and `mob` since `since`: no number on it (one
        with our own swing at it, no pet in war mode, is ours), none on a pet beside it."""
        live, pos, hurt = [p for p in self.pets(st) if not p["dead"]], self.h.pos(st), self.h.hurt_t
        if not live or any(cheb((p["x"], p["y"]), pos) > KILL_IDLE_R for p in live):
            return False
        if hurt.get(serial, -1e9) > since and (any(p["war"] for p in live) or not self.own_swing_at(st, serial)):
            return False
        return not any(hurt.get(p["serial"], -1e9) > since
                       and cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= PET_NEAR for p in live)

    def idle_pets(self, st) -> bool:
        """'All Guard Me' before any step at something hitting us while the pets stand idle beside us since an 'All Kill'
        that didn't take (kill_idle): what is on us (HuntLoop.attackers), else, a hit on us within HIT_ON_US_S, the
        nearest awake monster by us (HuntLoop.chaser: a step off it took it out of the attackers). Not a shooter or
        caster off us that only might be hitting us (known by its type alone: runs with a death 3 -> 5 of 192 when each
        counted, docs/HUNT_LOOP.md "Shot from afar"). Live 2026-12-24 22:57:55-22:58:18
        (hunt-20261224-215418-906b): 'All Kill' at a winterlands enforcer 10 off, the pets back 1 off Logan, its hits at
        22:57:59, 58:02 and 58:06 with a bleed each, 100 -> 17, nothing said till 58:10."""
        if not IDLE_PETS_GUARD or self.kill_order is None or self.follow_called:
            return False
        h = self.h
        on = h.attackers(st) or [a for a in (h.chaser(st),) if a is not None]
        for a in on:
            s, kind = serial_of(a["serial"]), type_key(a["name"])
            mob = st["world"]["mobiles"].get(f"0x{s:08X}")
            if mob is None or (a["dist"] > a.get("reach", 1) and (aggro.ranged(kind) or aggro.caster(kind))) \
                    or not self.kill_idle(st, mob, s):
                continue
            log(f"{a['name'] or 'a monster'} 0x{s:08X} hits us and the pets stand idle beside us since the last 'All "
                f"Kill': 'All Guard Me'")
            self.count("idle_pets_guards")
            self.guard_t = -1e9               # an 'All Kill' went out after the last one: no repeat gap
            return self.guard()
        return False

    def kill_order_over(self, st) -> bool:
        """The pets took 'All Kill' at a target we fight no more: dropped or passed over (HuntLoop.skip), out of view
        or dead. 'All Kill' ends their guarding (they go back to following once it's done, knowledge #2073), so they
        need 'All Guard Me' again: guard_needed. Live 2026-10-23 (hunt-20261023-220741-f118): 'All Kill' at a
        reanimated daemon 23:29:07-32, dropped 23:29:34, and no 'All Guard Me' after; from 23:30:22.5 a blightmare
        cast at Logan with both pets beside him out of war mode until 2.4 s after the next 'All Kill' (30.6), dead at
        36.96 (docs/NOTES.md "Dead with the pets off guard")."""
        s = self.kill_order
        if s is None:
            return False
        if self.kill_mark is not None:
            # an 'All Kill' sent with no wait (area_kill): "cannot be seen" since, the pets not on it; 'All Guard Me'
            # as after a dropped one (area_kill took a pending one back)
            mark, t = self.kill_mark
            if time.monotonic() - t >= KILL_ANSWER_S:
                self.kill_mark = None
            if self.kill_answer(s, mark):
                self.kill_order = self.kill_mark = None
                return True
        mob = st["world"]["mobiles"].get(f"0x{s:08X}")
        if mob is not None and mob.get("x") is not None and s not in self.h.dead \
                and self.h.skip.get(s, 0) <= time.monotonic():
            if type_key(mob.get("name")) in SPRAY_ORDER or self.kill_wait(s, mob):
                self.kill_seen = (s, (mob["x"], mob["y"]), time.monotonic())
            return False
        if (mob is None or mob.get("x") is None) and self.kill_seen is not None and self.kill_seen[0] == s \
                and s not in self.h.dead and time.monotonic() - self.kill_seen[2] <= SPRAY_VIEW_S \
                and cheb(self.kill_seen[1], self.h.pos(st)) >= combat.VIEW_RANGE:
            return False                  # we stepped out of its 18-long cone (or its shot) and so out of its view: the
            #                               pets fight on
        why = "dropped" if mob is not None and mob.get("x") is not None and s not in self.h.dead else "gone"
        log(f"'All Kill' target 0x{s:08X} {why}: the pets off guard since; 'All Guard Me' due")
        self.kill_order = None
        return True

    def order_out(self, st) -> str | None:
        """Why no patrol while the pets run at a SPRAY_ORDER sprayer (the black ice) we said 'All Kill' at: the step out of
        its cone ends a few tiles off, maybe out of its sight, and no pet shows as fighting yet; the patrol then went on
        alone past it to the next monster (simulator 2026-12-24, Winterlands seed 32: an arachnid's web, then its shards)."""
        s, seen = self.kill_order, self.kill_seen
        if s is None or seen is None or seen[0] != s or s in self.h.dead \
                or time.monotonic() - self.kill_t.get(s, -1e9) > SPRAY_VIEW_S:
            return None
        return "the pets are on their way to a monster we keep out of the reach of"

    def kill_wait(self, serial: int, mob: dict) -> bool:
        """WL_KILL_WAIT: --winterlands, our 'All Kill' went at this shy caster within SPRAY_VIEW_S and the pets took it: we
        wait for them out of its shot (cover), never walk toward it (fight), and the order stands with it out of our view
        (kill_order_over)."""
        return WL_KILL_WAIT and bool(getattr(self.a, "winterlands", None)) and self.kill_order == serial \
            and aggro.shy(type_key(mob.get("name"))) \
            and (time.monotonic() - self.kill_t.get(serial, -1e9) <= (max(KILL_REPEAT_S, SPRAY_VIEW_S) if SHY_ORDER
                                                                      else SPRAY_VIEW_S)
                 or SHY_ORDER and self.pets_fight(self.h.link.last, serial))

    def kill_waits(self, st, serial: int, mob: dict, name: str, now: float) -> None:
        """fight's part while the pets run at a shy target (kill_wait): a skill at another they fight, else a wait here."""
        if self.bard_others(st, serial, now):
            return
        self.h.doing("wait", f"The pets go for {name}; keeping out of its shot", (mob["x"], mob["y"]), serial)
        time.sleep(0.4)

    def kill_r(self, mob: dict) -> int:
        """--winterlands: the farthest a target gets 'All Kill' from: WL_KILL_R, a shy one SHY_ORDER_R (SHY_ORDER)."""
        return max(WL_KILL_R, SHY_ORDER_R) if SHY_ORDER and aggro.shy(type_key(mob.get("name"))) else WL_KILL_R

    def shy_far(self, st, serial: int, mob: dict) -> bool:
        """A shy target past the pull range is ours now (HuntLoop.pick_target, SHY_ORDER): the pets sent at it, or an order
        that can go at once; else the patrol goes on instead of a stop by one that nothing is done about."""
        if not SHY_ORDER or not aggro.shy(type_key(mob.get("name"))):
            return False
        now = time.monotonic()
        return self.kill_wait(serial, mob) or (
            self.wl_kill_due(st, serial, mob, now) and not self.kill_unseen(st, serial, now)
            and not self.pets_unseen(st, serial, now) and self.approach_unsafe(st) is None)

    def ice_near(self, st, serial: int) -> bool:
        """ICE_ORDER_R, before an 'All Kill' at a SPRAY_ORDER one asleep farther off than that: up to ICE_ORDER_STEPS to a
        tile ICE_ORDER_R or one less from it that sees it, the fewest steps out of its cone toward that tile (the pets come
        along behind us) and half the steps there; no nearer than that, out of fire and the area hits, no idle monster
        there or on the way that would see us before a pet and wouldn't here. Not with anything awake in view or on us. The
        walk stops when something wakes. True when we walked: the order goes from there."""
        h, v = self.h, self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        if not ICE_ORDER_R or m is None or m["kind"] not in SPRAY_ORDER or m["war"] or v.walk is None \
                or cheb(v.pos, m["pos"]) <= ICE_ORDER_R or h.attackers(st) or any(o["war"] for o in v.mobs) \
                or h.mover.held(st):
            return False
        c, r, pad = m["pos"][:2], SPRAY_R[m["kind"]], SPRAY_PAD.get(m["kind"], ())
        clear, fire = ClearOf(self.area_zone(st)), self.fire_tiles(st)
        known = {o["serial"] for o in v.first_on_us(v.pos, margin=1)} | {serial}
        cones, seen = {}, {}

        def through(t) -> bool:
            if t not in seen:
                seen[t] = cheb(t, c) >= ICE_ORDER_R - 1 and t[:2] not in fire and clear(t) \
                    and all(o["serial"] in known for o in v.first_on_us(t, margin=1))
            return seen[t]

        def out(t) -> int:
            d = nav.facing(c, t[:2])
            if d not in cones:
                cones[d] = {(c[0] + dx, c[1] + dy) for dx, dy in nav.cone_tiles(d, r, *pad)}
            return next((k for k in range(9) if any((t[0] + dx, t[1] + dy) not in cones[d] for dx in range(-k, k + 1)
                                                    for dy in range(-k, k + 1))), 9)
        ok = [(out(t) + 0.5 * k, k, t) for t, k in self.tiles_within(v, ICE_ORDER_STEPS, through=through).items()
              if k and cheb(t, c) <= ICE_ORDER_R and through(t) and v.we_see(m, t, combat.VIEW_RANGE)]
        if not ok:
            return False
        _, k, to = min(ok)
        label = "nearer before the order"
        h.doing("reposition", f"Stepping to {to[0]},{to[1]} before the pets go at {m['kind']}", to[:2])
        self.count("ice_nears")
        log(f"{label}: the {m['kind']} 0x{serial:08X} asleep {cheb(v.pos, c)} off, to {to[:2]}, {cheb(to, c)} off it, {k} "
            f"step(s)")

        def stop(s):
            awake = self.awake_other(s, 0)
            return f"awake: {awake}" if awake else "under attack" if h.attackers(s) else self.spray_stop(s)
        try:
            h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * ICE_ORDER_STEPS,
                            max_route=2 * ICE_ORDER_STEPS, mobile_wait=0, stop=stop)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def shy_back(self, st, serial: int, now: float) -> bool:
        """SHY_ORDER, before an 'All Kill' at an idle shy target whose shot reaches us here: up to SHY_BACK_STEPS to a tile
        past its reach (shot_r) and within SHY_ORDER_R that sees it, the fewest idle eyes first, the order from there on a
        later tick -> True. None such: the order now, and with it the walk to the nearest tile within SHY_COVER_STEPS out
        of its shot -> True. False: neither, or the walk was tried already within KILL_REPEAT_S; the order as before."""
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        if not SHY_ORDER or m is None or not m["shy"] or m["war"] or v.walk is None or not shot_sees(v, m, v.pos) \
                or now - self.shy_backed.get(serial, -1e9) < KILL_REPEAT_S:
            return False
        r, clear, fire = shot_r(m), ClearOf(self.area_zone(st)), self.fire_tiles(st)
        best = None
        for t, k in self.tiles_within(v, SHY_BACK_STEPS).items():
            d = cheb(t, m["pos"])
            if k == 0 or not clear(t) or t[:2] in fire:
                continue
            if r < d <= SHY_ORDER_R and v.we_see(m, t, combat.VIEW_RANGE):
                c = (0, round(v.stand_score(t)), k)
            elif k <= SHY_COVER_STEPS and not shot_sees(v, m, t):
                c = (1, round(v.stand_score(t)), k)
            else:
                continue
            if best is None or c < best[0]:
                best = (c, t)
        if best is None:
            return False
        self.shy_backed[serial] = now
        (cover, _eyes, k), t = best
        h, label = self.h, "out of its shot"
        log(f"{m['kind']} 0x{serial:08X} idle {cheb(v.pos, m['pos'])} off, its shot {r}: "
            + (f"'All Kill' and behind cover to {t[:2]}, {k} step(s)" if cover else
               f"back to {t[:2]}, {k} step(s), {cheb(t, m['pos'])} off it, for the 'All Kill' from there"))
        self.count("shy_covers" if cover else "shy_backs")
        if cover:
            self.order_cover = True          # no wait for the order's answer: the step goes with it (kill_answer later)
            try:
                self.all_kill(serial)
            finally:
                self.order_cover = False
            if self.kill_order == serial:
                self.guard_needed = False    # as below in fight: a guard owed from the last kill calls them back
        try:
            h.mover.walk_to(lambda: t[:2], 0, label, urgent=True, max_moves=2 * SHY_BACK_STEPS,
                            max_route=2 * SHY_BACK_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def arrived(self):
        """After a recall, a teleporter or a dungeon level: guarding stopped (wiki)."""
        self.guard_needed, self.guard_t = True, -1e9
        now = time.monotonic()
        self.seen_t = {s: now for s in self.roster}

    def on_kill(self, serial: int):
        self.guard_needed = True
        if self.kill_order == serial:
            self.kill_order = None        # guard_needed already
        self.effects.pop(serial, None)
        if PAIR_END_ON_KILL:
            now = time.monotonic()
            for fx in self.effects.values():
                if fx.get("onto") == serial and fx.get("calm", 0) > now:
                    fx["calm"] = now      # provoked onto the dead one: free again (PAIR_LINGER_S still runs)
        self.attack_t.pop(serial, None)
        self.fought.pop(serial, None)

    def fought_mob(self, serial: int) -> dict | None:
        """The last-seen dict of a mob the pets fought within FOUGHT_S (popped), else None."""
        got = self.fought.pop(serial, None)
        if got is None or time.monotonic() - got[1] > FOUGHT_S:
            return None
        return got[0]

    def rested(self, st) -> bool:
        """Resting: every pet with us at --pet-heal-at, by the vet supplies or, with none left, by
        natural regeneration (--rest-timeout bounds the rest). Going back in with a hurt pet made the
        simulator's runs recall in and out hundreds of times an hour (docs/SIM.md)."""
        return all(p["frac"] >= self.a.pet_heal_at for p in self.pets(st) if not p["dead"])

    def follow(self, severity: str = "info", wait: bool = True):
        """'All Follow Me' before a recall or a walk out, then up to FOLLOW_WAIT_S[severity] for every pet
        (a ghost too: it comes along) to come within FOLLOW_R (user directive 2026-10-11); hurt
        ("attention" below --heal-at): fall back from the attackers meanwhile instead of standing.
        `wait` False: no wait and no fall back (hurt beside the gate: live 20261015_090607 Logan stood 7 s
        beside it for pets fighting 20 tiles off and a banshee killed him; user 2026-10-15: "its fine if our
        pets stay or die in the dungeon, we can easily retrieve them at the stablemaster"). The waits read
        the state through the host (HuntLoop.state: its guards drink a potion on the way out). Not said again when our
        last pet command is an 'All Follow Me' within FOLLOW_FRESH_S and every pet is with us (together): the leave's
        fought walk ends with one, and the gate's follow came 1 s after it."""
        now = time.monotonic()
        if not (self.on_follow and now - self.follow_said_t <= FOLLOW_FRESH_S and self.together(self.h.state())):
            self.say("all follow me")
        st = self.h.state()
        me = st["world"]["self"]
        hurt = me.get("hits") is not None and self.h.frac(me) < self.a.heal_at
        if severity == "attention" and not hurt:
            severity = "info"                # leaving for a pet's sake, we aren't hurt: wait for it in full
        if wait:
            if severity == "attention":
                self.fall_back(st)
            end = time.monotonic() + FOLLOW_WAIT_S.get(severity, FOLLOW_WAIT_S["info"])
            while time.monotonic() < end and not self.together(self.h.state()):
                time.sleep(0.4)
        far = [f"{p['name']} at {p['dist']}" for p in self.pets(self.h.link.state()) if p["dist"] > FOLLOW_R]
        if far:
            log("pets not all within reach after 'All Follow Me': " + ", ".join(far)
                + ("" if wait else "; not waiting here"))

    def together(self, st, at=None) -> bool:
        """Every pet of the roster in view within FOLLOW_R of us, or of tile `at` (a teleporter we step
        onto next: walk_in's caution before the step; on 'All Follow Me' pets come through a teleporter with us
        while in view, user 2026-10-20 on Outlands, not only from within a few tiles of it)."""
        near = {p["serial"] for p in self.pets(st)
                if (p["dist"] if at is None else cheb((p["x"], p["y"]), at)) <= FOLLOW_R}
        return all(s in near for s in self.roster)

    def fall_back(self, st):
        """Run from the attackers (FALLBACK_R) while the following pets come, stopping once they're
        together, after FALLBACK_MOVES steps or FALLBACK_S."""
        h = self.h
        if self.together(st):
            return
        tiles = [(m["x"], m["y"]) for a in h.attackers(st) if (m := st["world"]["mobiles"].get(a["serial"]))
                 and m.get("x") is not None]
        end, label = time.monotonic() + FALLBACK_S, "falling back"
        if not tiles:
            while time.monotonic() < end and not self.together(h.state()):
                time.sleep(0.3)
            return
        h.doing("leave", "Falling back while the pets come")
        try:
            h.mover.walk_to(None, 0, label, goal_fn=nav.beyond(tiles, FALLBACK_R), urgent=True,
                            max_moves=FALLBACK_MOVES, mobile_wait=0,
                            stop=lambda s: self.together(s) or time.monotonic() > end)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"fall back: {e}")

    def landed(self, st, leg: str, leaving: bool = False):
        """After a recall: every pet came along, else a `pet_left_behind` juncture. `leaving` (a leave's teleporter
        leg): one left on the level behind is out of the roster for the rest of the leave (no wait, no walk back, no
        call-off for it: it isn't coming); home, it is in the roster again (the run start's re-gear fetches it from the
        stablemaster). Live 09:44:13-30 (hunt-20261222-091902-e773, TT 2): FlUOrencePugh left on level 3, the leave
        called off at the gate "the pets aren't with us", walked back 11 steps among five awake monsters for her, dead."""
        here = {p["serial"] for p in self.pets(st)}
        missing = [n for s, n in self.roster.items() if s not in here]
        self.arrived()
        if missing:
            data = {"leg": leg, "missing": missing, "pets": self.summary()["pets"]}
            self.h.memory.juncture("hunt", "pet_left_behind",
                                   f"Pets not with us after the recall ({leg}): {', '.join(missing)}", "urgent", data)
            log(f"PETS LEFT BEHIND ({leg}): {', '.join(missing)}")
            if leaving:
                for s in [s for s in self.roster if s not in here]:
                    self.left_behind[s] = self.roster.pop(s)
                log(f"the leave goes on without {', '.join(missing)} (on the level behind; the stablemaster's at home)")
        if leg == "home" and self.left_behind:
            self.roster.update(self.left_behind)
            self.left_behind.clear()

    # ------------------------------------------------------------ care: retreat, vet, guard
    def care(self, st) -> bool:
        """One care action, True when something was done: step out of fire, retreat, 'All Kill' at a monster
        swinging on us with no pet near it (alone_kill), out of an awake shy
        monster's shot (cover) and of an idle monster's eyes (duck), vet supplies on us
        when we are below --heal-at, keep off the tank, vet supplies, guard (also once an 'All Kill' target is
        dropped: kill_order_over), "All Kill" at a monster one pet fights alone (lone_fight), walk to a hurt pet or a
        ghost, a better tile for line of sight, a barding song.
        Standing off an area hitter comes before this and the potion (HuntLoop.tick). A pet's death says nothing: its
        ghost comes back to us by itself and the vet supplies raise it (user 2026-12-20, knowledge #17409)."""
        self.update(st)
        self.no_dip_end(st)
        if self.kill_order_over(st):
            self.guard_needed = True
        if self.follow_called and not self.flee_seers(st) and (
                (self.together(st) and self.on_our_floor(st)) or time.monotonic() >= self.follow_until
                or self.h.attackers(st)):
            # on 'All Follow Me' they guard no more (knowledge #2073); not before they're with us: guarding, they
            # went back to the fight they stood locked on [INFERENCE: 'All Guard Me' doesn't call them off live]; with
            # us is on our floor too (a pet on the wall top 3 off us, live 2026-11-15 14:19, is not)
            log(f"after 'All Follow Me': {'the pets with us' if self.together(st) else 'not all with us'}; "
                f"'All Guard Me' due")
            self.follow_called, self.guard_needed = False, True
        me = st["world"]["self"]
        low = me.get("hits") is not None and self.h.frac(me) < self.h.heal_at_now()
        calm = not self.view(st).engaged()
        # an awake pontiff sees one of us (flee): the pets stay on 'All Follow Me' (no guard, no 'All Kill' at a lone
        # fight, no walk to a hurt pet in its sight) until none of us is in its sight
        calm_pets = not self.flee_seers(st)
        # something on us with the pets off guard (after a recall, the Winterlands run-out or the ghost's walk: 'All
        # Follow Me'): 'All Guard Me' before any step. Live 2026-12-19 17:31:06-19 (hunt-20261219-173007-1e60): the
        # run-out ended by a tundra shaman and a tree spirit, guard due, and spacing's "keeping off the tank" took every
        # tick ahead of it; the pets followed him about and he died in 13 s, then again 11 s after the resurrection
        urgent = calm_pets and self.guard_needed and not self.follow_called and bool(self.h.attackers(st))
        return self.out_of_fire(st) or self.flee(st) \
            or (urgent and self.guard()) or (calm_pets and self.idle_pets(st)) or (calm_pets and self.on_us_guard(st)) \
            or (calm_pets and self.wl_on_us_kill(st)) or self.wl_root_keep(st) \
            or (calm_pets and self.grip_kill(st)) \
            or self.to_floor(st) or self.area_peace(st) or self.retreat(st) or (calm_pets and self.alone_kill(st)) \
            or self.cover(st) or (calm_pets and self.far_out(st)) or self.duck(st) \
            or (low and self.vet(st, calm=calm)) \
            or self.spacing(st) or self.vet(st, calm=calm) or (calm_pets and self.guard_needed and self.guard()) \
            or self.unlock(st) or (calm_pets and self.lone_fight(st)) or (calm_pets and self.to_pet(st, calm)) \
            or (SONG_PROVO_FIRST and self.song(st, only=(SKILL_PROVO,))) or self.reposition(st) or self.song(st)

    def flee_seers(self, st) -> list:
        """The awake aggro.FLEE monsters (the spectral pontiff) that see us or a live pet within aggro.FLEE_R."""
        v = self.view(st)
        ours = [v.pos] + list(v.pets)
        return [m for m in v.mobs if m["kind"] in aggro.FLEE and m["war"]
                and any(v.sees(m, t, aggro.FLEE_R) for t in ours)]

    def flee_near(self, st, mob) -> bool:
        """An aggro.FLEE monster, idle or awake, that sees `mob`'s tile within its never-aggro zone (aggro.AGGRO_MAX +
        NEVER_MARGIN): the pets' fight with `mob` there would take them into its sight (live 2026-11-15 22:05:29, a
        corrupted hornbeast 6 off an idle pontiff: the pets on it at 7 woke it; HuntLoop.pick_target passes it over)."""
        v = self.view(st)
        t = (mob["x"], mob["y"])
        return any(m["kind"] in aggro.FLEE and v.sees(m, t, aggro.AGGRO_MAX + aggro.NEVER_MARGIN) for m in v.mobs)

    def flee(self, st) -> bool:
        """An awake aggro.FLEE monster (the spectral pontiff) sees us or a pet within aggro.FLEE_R: 'All Follow Me'
        and a walk (up to FLEE_STEPS) to the nearest tile out of its sight, the fewest idle eyes first; again every
        FLEE_REPEAT_S while it sees one of us; the pets back on guard once none of us is in its sight (care's
        follow_called). It is never fought (HuntLoop.pick_target). No such tile: `flee_stuck`, the visit's leave
        (leave_reason). User 2026-11-15 after Logan's death to one (22:05:40, hunt-20261115-215726-37e5: three orbs and
        a volley, 112 in 7 s, Logan 11 off it): "it should just avoid them", "I also get away from pontiffs". It
        doesn't chase (live: stood still in war mode). True when we walked."""
        seers = self.flee_seers(st)
        if not seers:
            self.flee_stuck = None
            return False
        h, now = self.h, time.monotonic()
        if now - self.flee_t < FLEE_REPEAT_S:
            return False
        self.flee_t = now
        v = self.view(st)
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        best = None
        tiles = self.tiles_within(v, FLEE_STEPS)

        def seen(t) -> bool:
            return any(v.sees(m, t, aggro.FLEE_R) for m in seers)

        def around(t):
            """The walkable tiles a step from `t` (where the pets on follow stand)."""
            for d in range(8):
                n = v.walk.can_walk(t[0], t[1], t[2], d)
                if n is not None:
                    yield n
        for t, k in tiles.items():
            # the pets on follow stand a tile off us: the tiles round it out of its sight too
            if t[:2] in zone or t[:2] in fire or seen(t) or any(seen(n) for n in around(t)):
                continue
            c = (round(v.stand_score(t)), k)
            if best is None or c < best[0]:
                best = (c, t, k)
        m = seers[0]
        what = f"the awake {m['kind']} 0x{m['serial']:08X} at {m['pos'][:2]}"
        if best is None:
            if self.flee_stuck is None:
                log(f"flight from {what}: no tile within {FLEE_STEPS} steps out of its sight")
            self.flee_stuck = f"{what} sees us, no tile within {FLEE_STEPS} steps out of its sight"
            return False
        self.flee_stuck = None
        _, to, k = best
        if k == 0:
            return False                  # out of its sight here already: the pets on follow catch up
        if not self.follow_called:
            self.say("all follow me")
            self.follow_called, self.follow_until = True, now + STUCK_FOLLOW_S
        log(f"flight from {what}: to {to[:2]}, {k} steps, out of its sight, the pets on 'All Follow Me'")
        self.count("flights")
        h.doing("retreat", f"Getting out of the sight of the {m['kind']}", to[:2])
        label = "out of its sight"
        try:
            h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * FLEE_STEPS,
                            max_route=2 * FLEE_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"flight: {e}")
        return True

    def to_floor(self, st) -> bool:
        """A monster beside us that no live pet in view reaches (HuntLoop.pet_reaches: each a floor above or below it),
        with a live pet within TO_FLOOR_R on another floor than ours: walk onto that pet's floor beside it, the monster
        after us, where the pets can swing at it. 'All Kill' doesn't help: the pets stand 1-2 tiles off it under or
        over it and swing at nothing; the retreat and the area peace leave it on us. At most once in TO_FLOOR_S.
        Simulator, Ossuary level 3 (seed 48 01:16:00-01:16:51): a jackal spirit at z 20 on Logan, the pets at z 0
        below them both, 50 s, dead."""
        h, now = self.h, time.monotonic()
        if now - self.to_floor_t < TO_FLOOR_S or now < self.vet_busy_until:
            return False
        pos = h.pos(st)
        if len(pos) < 3 or pos[2] is None:
            return False
        me = {"x": pos[0], "y": pos[1], "z": pos[2]}
        pets = [p for p in self.pets(st) if not p["dead"]]
        mobiles = st["world"]["mobiles"]
        stuck = None
        for a in h.attackers(st):
            m = mobiles.get(a["serial"])
            if a["dist"] <= 1 and m is not None and m.get("x") is not None \
                    and pets and not any(h.pet_reaches(st, p, m) for p in pets):
                stuck = m
                break
        if stuck is None:
            return False
        off = [p for p in pets if p["dist"] <= TO_FLOOR_R and not h.pet_reaches(st, p, me)]
        if not off:
            return False
        p = min(off, key=lambda q: q["dist"])
        z_ok = h.floor_z_ok(st, p)
        if z_ok is None:
            return False
        self.to_floor_t = now
        name = stuck.get("name") or "a monster"
        label = "onto the pets' floor"
        self.count("floor_joins")
        log(f"{name} at ({stuck['x']}, {stuck['y']}, {stuck.get('z')}) on us at {tuple(pos[:3])}, no pet on its floor: "
            f"to {p['name']} at ({p['x']}, {p['y']}, {p['z']}), {p['dist']} off, on its floor")
        h.doing("reposition", f"{'Down' if (p['z'] or 0) < pos[2] else 'Up'} to {p['name']}'s floor, {name} after us",
                (p["x"], p["y"]))

        def where():
            m = h.link.last["world"]["mobiles"].get(f"0x{p['serial']:08X}")
            return (m["x"], m["y"]) if m is not None and m.get("x") is not None else (p["x"], p["y"])
        try:
            h.mover.walk_to(where, 1, label, z_ok=z_ok, urgent=True, mobile_wait=0,
                            max_route=2 * p["dist"] + TO_FLOOR_DETOUR_STEPS)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"onto the pets' floor: {e}")
        return True

    def on_our_floor(self, st) -> bool:
        """Every live pet in view on our floor (HuntLoop.pet_reaches with us for the monster)."""
        pos = self.h.pos(st)
        me = {"x": pos[0], "y": pos[1], "z": pos[2] if len(pos) > 2 else None}
        return all(p["dead"] or self.h.pet_reaches(st, p, me) for p in self.pets(st))

    def unlock(self, st) -> bool:
        """'All Follow Me' at a pet locked on a monster a floor above or below it (HuntLoop.pets_locked) on one tile for
        LOCKED_S: it swings at nothing, the monster at nothing either, and no rule of ours ends it (live 2026-11-15
        14:19:29-14:26, hunt-20261115-131045-6072, Ossuary level 2: the three pets up the ramp at (5634-5629, 1290) and
        on a wall top at (5627, 1284, 0), a black cat at (5627, 1283, -20) below them, 6.5 min). They come down to us;
        'All Guard Me' once they are with us on our floor or after STUCK_FOLLOW_S (care)."""
        now = time.monotonic()
        if self.follow_called or now < self.follow_until:
            return False
        locked = self.h.pets_locked(st)
        prev, self.locked_at = self.locked_at, {}
        for p, _ in locked:
            at = (p["x"], p["y"], p["z"])
            old = prev.get(p["serial"])
            self.locked_at[p["serial"]] = old if old is not None and old[0] == at else (at, now)
        due = [(p, m) for p, m in locked if now - self.locked_at[p["serial"]][1] >= LOCKED_S]
        if not due:
            return False
        p, m = due[0]
        at, since = self.locked_at[p["serial"]]
        self.count("locked_follows")
        log(f"{p['name']} at {at} stands locked on {m.get('name') or 'a monster'} at ({m['x']}, {m['y']}, {m.get('z')}), "
            f"a floor {'below' if (m.get('z') or 0) < (at[2] or 0) else 'above'} it, for {now - since:.0f} s: "
            f"'All Follow Me'")
        self.h.doing("pets", f"Calling {p['name']} off the {m.get('name') or 'monster'} out of its reach")
        self.say("all follow me")
        self.follow_until, self.follow_called = now + STUCK_FOLLOW_S, True
        self.locked_at = {}
        return True

    def duck(self, st, force: bool = False, margin: int = 0) -> bool:
        """Out of an idle monster's eyes while the pets can't be put in front of us (front: nothing fighting, the pets
        with us on guard): a fight on, something on us, the pets sent off ('All Patrol', 'All Kill') or apart. An idle
        monster with us in its range and sight and no pet nearer (aggro.View.first_on_us) takes us about 2 s on; the
        pets, busy, don't come between (`margin`: or a tile from it, front's for an area hitter's patrol).
        Step (up to DUCK_STEPS, at most every DUCK_S, mid-channel too: its wake costs
        more than a channel's reach) to the nearest tile no idle monster would take us on (first_on_us with a tile's
        margin), out of area hits, fire and every awake shy monster's shot, within --vet-range of the live pets near
        where one is. Its clock stops when none of us is in its range and sight (the simulator's World._think), so it
        stays idle for the next fight's front. None: False (the rest of care). Simulator, Tidal Tomb level 2, 144 runs:
        of the damage by monsters that woke on Logan, 93 an hour woke while "The pets are fighting ...", 57 with the
        pets on 'All Patrol', 70 at a hold (front's). `force`: front's, with the pets by us and no walk in and back."""
        if not DUCK:
            return False
        h, now = self.h, time.monotonic()
        if now - self.duck_t < DUCK_S and not force:
            return False
        v = self.view(st)
        if v.walk is None:
            return False
        pets = [p for p in self.pets(st) if not p["dead"]]
        calm = not self.our_fight(st, v) and not h.attackers(st) and self.patrol is None and self.kill_order is None \
            and len(pets) == len(self.roster) and all(p["dist"] <= self.a.vet_range for p in pets)
        if calm and not force:
            return False                  # front's (and back_off's, the hold's)
        kills = self.kills()
        first = []
        for m in v.first_on_us(v.pos, margin=margin):
            n, k = self.ducked.get(m["serial"], (0, kills))
            if k != kills or n < DUCK_REPEAT:
                first.append(m)
            elif n == DUCK_REPEAT:
                self.ducked[m["serial"]] = (n + 1, kills)        # logged once
                log(f"duck: out of the idle {m['kind']} 0x{m['serial']:08X}'s eyes {n} times with no kill; going on "
                    f"past it")
        if not first:
            return False
        self.duck_t = now
        zone, fire = self.area_zone(st), self.fire_tiles(st)
        clear = ClearOf(merge_zones(zone, self.melee_zone(st)))
        shy = self.shy_on_us(st, v)
        keep = [(p["x"], p["y"]) for p in pets if p["dist"] <= self.a.vet_range + 2]
        best, best_c = None, None
        for t, k in self.tiles_within(v, DUCK_STEPS).items():
            if k == 0 or t[:2] in fire or not clear(t) or v.never_near(t) or v.first_on_us(t, margin=1) \
                    or (shy and self.shot_at(v, shy, t)):
                continue
            c = (any(cheb(t, p) > self.a.vet_range for p in keep), k, round(v.stand_score(t)))
            if best_c is None or c < best_c:
                best, best_c = t, c
        m = min(first, key=lambda m: cheb(m["pos"], v.pos))
        what = (f"the idle {m['kind']} 0x{m['serial']:08X} at {m['pos'][:2]} has us in its range and sight, "
                f"{cheb(m['pos'], v.pos)} off, no pet nearer")
        if best is None:
            if self.duck_none != m["serial"]:
                self.duck_none = m["serial"]
                self.count("duck_none")
                log(f"duck: {what}; no tile behind the pets within {DUCK_STEPS} steps")
            return self.duck_kill(st, v, m)
        self.duck_none = None
        n, k = self.ducked.get(m["serial"], (0, kills))
        self.ducked[m["serial"]] = ((n if k == kills else 0) + 1, kills)
        label = "behind the pets"
        self.count("ducks")
        log(f"duck: {what}; to {best[:2]}, {best_c[1]} step(s)"
            + (", beyond the vet supplies' reach of the pets" if best_c[0] else ""))
        h.doing("reposition", f"Out of the idle {m['kind']}'s sight to {best[0]},{best[1]}", best[:2], m["serial"])
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * DUCK_STEPS, max_route=2 * DUCK_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"duck: {e}")
        return True

    def duck_kill(self, st, v, m) -> bool:
        """duck with no tile behind the pets, --winterlands: 'All Kill' at the idle monster `m` within DUCK_KILL_R, then away
        from it by the pets (retreat_tile). Not one that pays nothing, nor one the pets were just sent at or can't see."""
        now, d = time.monotonic(), cheb(m["pos"], v.pos)
        if not getattr(self.a, "winterlands", None) or d > DUCK_KILL_R or m["never"] or m["kind"] in winterlands.NO_SCORE \
                or m["serial"] in getattr(self.h, "theirs", ()) or not v.we_see(m, v.pos, combat.VIEW_RANGE) \
                or not self.heard(st) \
                or not self.wl_kill_due(st, m["serial"], {"x": m["pos"][0], "y": m["pos"][1]}, now) \
                or self.kill_unseen(st, m["serial"], now):
            return False
        log(f"duck: 'All Kill' at the idle {m['kind']} 0x{m['serial']:08X} {d} off before it takes us")
        self.count("duck_kills")
        label = "away from it"
        # past no other monster on the way (simulator Winterlands seed 32: by an overseer idle 3 off, dead 6 s later)
        r = DUCK_KILL_R + 2
        pack = [(tuple(o["pos"][:2]), 2) for o in v.mobs if o["serial"] != m["serial"]
                and o["serial"] not in self.h.dead and cheb(o["pos"], v.pos) <= 2 * r]
        to = None if self.h.mover.held(st) else self.retreat_tile(st, [m["pos"]], r=r, pack=pack)
        # the step before the order, but not one out of the pets' hearing: no order would go out from there (heard)
        after = DUCK_STEP_FIRST and (to is None or self.heard(st, to))
        if not after:
            self.guard_needed = False         # a guard owed from the last kill would call them back; due again after it
            self.all_kill(m["serial"])
        if to is not None:
            self.h.mover.avoid["duck"] = {(x + dx, y + dy) for (x, y), k in pack for dx in range(-k, k + 1)
                                          for dy in range(-k, k + 1)}
            try:
                self.h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * r, max_route=2 * r,
                                     mobile_wait=0, stop=self.spray_stop)
            except Abort as e:
                if not str(e).startswith(label):
                    raise
                log(f"duck: {e}")
            finally:
                self.h.mover.avoid.pop("duck", None)
        if after:
            st = self.h.link.state()
            if (mob := st["world"]["mobiles"].get(f"0x{m['serial']:08X}")) is not None and mob.get("x") is not None \
                    and m["serial"] not in self.h.dead and self.seen(st, m["serial"]):
                self.guard_needed = False     # as above
                self.all_kill(m["serial"])
        return True

    def cover(self, st) -> bool:
        """An awake corpse purger or blightmare (aggro.shy) that sees us within its reach: walk (up to COVER_STEPS) to
        the nearest tile out of every such shot, out of area hits and fire, the fewest idle eyes (stand_score) first,
        before the vet supplies on anyone, the spacing or anything else but a retreat; mid-channel too (its shot and
        the diseases it stacks outrun the channel). User 2026-10-21: "All you really have to do for disease casters
        like corpse purgers and blightmares is stay out of their aggro range and patrol the pets into them. If the pets
        are busy fighting something else just stay out of their aggro range or keep the pets between us and the mob."
        Simulator seed 1003: an awake purger 8 tiles off shot Logan 100 -> 13 in 13 s at (5271, 654) while the
        reposition found no tile within its 4 steps that kept the pets in vet range and woke no more eyes.
        Only tiles within --vet-range - 1 of every live pet in view (COVER_NEAR_PETS; one already farther off: no
        farther than now), since 2026-11-06 (user: "Test it for the whole hunt"): live 2026-11-05 23:37:10-27
        (hunt-20261105-223546-b3bd) three covers took Logan 1 -> 6 -> 12 -> 20 tiles from the pets guarding at
        (5507, 669); 'All Kill' from there got no cursor, dead (docs/NOTES.md "Dead on Maus 2's walk in (2026-11-05
        23:37)"). No such tile out of the shot: no walk, "staying by them" (logged once for those shooters), and the rest
        of care goes on (the vet supplies, spacing, the reposition's fewer-casters tile within --vet-range). Not when a
        corpse purger or blightmare is among those shooting us here (aggro.SHOOTERS, the disease shooters the cover was
        built for; user 2026-11-06: "Everything but purger/blightmare"): any tile out of the shot, however far from the
        pets, "(a disease shooter: not held by the pets)". Held by the pets in their shot, Maus 3 batches lost 2 -> 12
        runs with one of them in the last 15 s (docs/NOTES.md "The cover by the pets, tried for the whole hunt"). Nor
        from two or more witch harpies' (COVER_UNHELD, COVER_UNHELD_N; since 2026-12-14): "(a burst from 2: not held by
        the pets)"; nor from one whose shot holds us (COVER_HOLDERS, aggro.shot_holds: the volt wisp's shock, since the
        evening of 2026-12-14): "(its shot holds us: not held by the pets)"."""
        h, now = self.h, time.monotonic()
        if now - self.cover_t < COVER_S:
            return False
        v = self.view(st)
        kills = self.kills()
        own = st["world"]["self"]
        # under fire: their shot is what takes our hits, the pets by us need no vet supplies for it (COVER_HURT_FREE)
        hurt = COVER_HURT_FREE and own.get("hits") is not None and h.frac(own) < h.heal_at_now() \
            and now - h.hurt_t.get(h.me(st), -1e9) <= HIT_ON_US_S
        shy = [m for m in self.shy_threats(st, v) if self.faced.get(m["serial"]) != kills]
        if v.walk is None or not shy or not self.shot_at(v, shy, v.pos):
            return False
        self.cover_t = now
        # the way there out of every area hit's reach and fire too, not only the tile: live 2026-11-01 14:32:36-40
        # (hunt-20261101-141745-051e) the cover from a combustive zoa's shot to (6911, 2041) walked 1 off the pets an
        # astral zoa fought 10 off, "Astral backlash" -43 on the way, dead (docs/NOTES.md "Tidal Tomb level 2: dead on a
        # cover walk past the pets")
        clear, fire = ClearOf(self.area_zone(st)), self.fire_tiles(st)    # out of every area hit's reach, as bard_step
        # never onto or through a tile another mobile stands on (our pets' aside: they don't block): a shove needs full
        # stamina and a hit under fire takes a point. Live 2026-11-03 23:20:59 (hunt-20261103-224044-73bd) the cover
        # from an insane reanimator's shot chose (5511, 652), where a Discorded abomination stood; the shove was refused
        # at 24/25 and Logan stood 6 s at (5512, 652) in the shot, 47 -> 8 (docs/NOTES.md "A cover onto an abomination")
        held = self.held_tiles(st)
        # a type whose measured reach is past the rule's (shot_r) named with it: "the witch harpy (reach 14)"
        kinds = ", ".join(sorted({m["kind"] + (f" (reach {shot_r(m)})" if shot_r(m) > (CASTER_R if m["caster"]
                                                                                      else RANGED_R) else "")
                                  for m in shy if shot_sees(v, m, v.pos)}))
        here = [m["kind"] for m in shy if shot_sees(v, m, v.pos)]
        free = [k for k in here if k in aggro.SHOOTERS] \
            or ([k for k in here if k in COVER_UNHELD] if sum(k in COVER_UNHELD for k in here) >= COVER_UNHELD_N else []) \
            or ([k for k in here if aggro.shot_holds(k)]
                if COVER_HOLDERS and all(p["dead"] or p["frac"] >= TO_PET_HOLD_AT for p in self.pets(st)) else [])
        unheld = COVER_NEAR_PETS and bool(free)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p.get("x") is not None] \
            if COVER_NEAR_PETS and not unheld and not hurt else []
        still = sorted({m["kind"] for m in self.still_cover(st, v) if shot_sees(v, m, v.pos)}) if pets else []
        reach = self.a.vet_range + COVER_STILL_X if still else max(self.a.vet_range - 1, 1)
        bound = [(p, max(reach, cheb(v.pos, p))) for p in pets]
        out = [(t, k) for t, k in self.tiles_within(v, COVER_STEPS, through=lambda n: clear(n) and n[:2] not in fire
                                                    and n[:2] not in held).items()
               if k != 0 and not self.shot_at(v, shy, t)]

        def pick(bound, away=()):
            best, best_c, beyond = None, None, False
            for t, k in out:
                if any(cheb(t, p) > b for p, b in bound):
                    beyond = True
                    continue
                if any(cheb(t, c) < d for c, d in away):
                    continue
                c = (round(v.stand_score(t)), k)
                if best_c is None or c < best_c:
                    best, best_c = t, c
            return best, best_c, beyond
        best, best_c, beyond = pick(bound)
        # held by the pets standing on the shooter, that tile is nearer it: out the far way instead (COVER_NO_NEARER)
        backed = False
        if COVER_NO_NEARER and best is not None and bound:
            live = [p for p in self.pets(st) if not p["dead"] and p.get("x") is not None]
            on = self.pet_attackers(st)
            away = [(m["pos"], cheb(v.pos, m["pos"])) for m in shy if shot_sees(v, m, v.pos) and m["serial"] in on
                    and any(cheb((p["x"], p["y"]), m["pos"]) <= COVER_HELD_R for p in live)]
            if any(cheb(best, c) < d for c, d in away) and all(p["frac"] >= TO_PET_CASTER_AT for p in live):
                far, far_c, _ = pick([], away)
                if far is not None:
                    best, best_c, backed = far, far_c, True
        if best is None:
            stayed = frozenset(m["serial"] for m in shy)
            if beyond and stayed != self.cover_stayed:
                self.cover_stayed = stayed
                self.count("cover_stays")
                log(f"cover: the {kinds} shoots us here; no tile out of its shot within {reach} of the pets; staying "
                    f"by them")
            return False
        self.cover_stayed = None
        if self.leg is not None and self.cover_leg_over(v, shy, kills):
            return False
        far = bool(still) and not backed and any(cheb(best, p) > self.a.vet_range - 1 for p in pets)
        if far:
            self.count("covers_still")
        if backed:
            self.count("covers_backed")
        self.shuttle_note("cover", frozenset(m["serial"] for m in shy if self.shot_at(v, [m], v.pos)), v.pos)
        self.left_shot.update((m["serial"], now) for m in shy if shot_sees(v, m, v.pos))
        label = "cover"
        h.doing("reposition", f"Out of the {kinds}'s shot to {best[0]},{best[1]}", best[:2])
        self.count("covers")
        log(f"cover: the {kinds} shoots us here; to {best[:2]}, {best_c[1]} steps, out of its shot"
            + (f" ({', '.join(still)} still: up to {reach} off the pets while they are well)" if far else "")
            + ((" (a disease shooter: not held by the pets)" if any(k in aggro.SHOOTERS for k in free)
                else f" (a burst from {len(free)}: not held by the pets)" if any(k in COVER_UNHELD for k in free)
                else " (its shot holds us: not held by the pets)") if unheld else
               f" (under fire at {own.get('hits')}/{own.get('hits_max')}: not held by the pets)" if hurt else
               " (the pets on it: out the far way, not held by the pets)" if backed else ""))
        try:
            with self.around_areas(st):
                h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * COVER_STEPS,
                                max_route=2 * COVER_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"cover: {e}")
        return True

    def far_hitters(self, st, v) -> list[dict]:
        """The awake FAR_HITS monsters in view that no pet fights (pets_fight) and that aren't another player's fight
        (FAR_HIT_KEEP): their hit from range may be ours."""
        if not FAR_HIT_KEEP:
            return []
        mobiles = st["world"]["mobiles"]
        return [m for m in v.mobs if m["war"] and m["kind"] in FAR_HITS and not self.pets_fight(st, m["serial"])
                and self.elsewhere(st, mobiles.get(f"0x{m['serial']:08X}") or {}, m["serial"]) is None]

    @staticmethod
    def far_at(v, far: list, tile, margin: int = 0) -> int:
        """How many of `far` (far_hitters) reach `tile` (+ `margin`) in their sight."""
        return sum(1 for m in far if v.sees(m, tile, FAR_HITS[m["kind"]] + margin))

    def far_out(self, st) -> bool:
        """An awake FAR_HITS monster no pet fights with us in its sight within its reach + 1 (it comes on): 'All Kill' at
        it, when nothing else is awake (the pets on it guard us no more) and it can go. Else to the nearest tile
        (COVER_STEPS) out of its reach + 1 or its sight, no nearer it than here, out of the area hits, fire, every awake
        melee monster's keep and shooter's shot and every idle monster's first sight, within --vet-range of the pets by us
        where one is; at most FAR_OUT_REPEAT walks from one with no kill between. Not on a leave: the way on matters
        there."""
        h, now = self.h, time.monotonic()
        if not FAR_HIT_KEEP or h.fleeing:
            return False
        v = self.view(st)
        far = [m for m in self.far_hitters(st, v) if self.far_at(v, [m], v.pos, 1)]
        if v.walk is None or not far:
            return False
        m = min(far, key=lambda m: cheb(m["pos"], v.pos))
        s, d = m["serial"], cheb(m["pos"], v.pos)
        name = f"the awake {m['kind']} 0x{s:08X} {d} off hits from {FAR_HITS[m['kind']]}, no pet on it"
        if self.kill_order is None and self.patrol is None and not self.follow_called and not self.on_follow \
                and any(not p["dead"] and p["dist"] <= self.a.vet_range + 2 for p in self.pets(st)) \
                and self.awake_other(st, s) is None and now - self.kill_t.get(s, -1e9) >= KILL_REPEAT_S \
                and not self.kill_unseen(st, s, now) and h.live_target(st, s)[0] is not None \
                and h.ally_fight(st, st["world"]["mobiles"][f"0x{s:08X}"], s) is None:
            self.count("far_kills")
            log(f"{name}: 'All Kill' at it")
            self.all_kill(s, settle=False)
            if self.kill_order == s:
                self.guard_needed = False     # not 'All Guard Me' over it (as area_kill)
            return True
        kills = self.kills()
        n, k = self.far_outs.get(s, (0, kills))
        n = n if k == kills else 0
        if self.kill_order == s or n >= FAR_OUT_REPEAT or now - self.far_out_t < COVER_S:
            return False
        clear, fire = ClearOf(merge_zones(self.area_zone(st), self.melee_zone(st))), self.fire_tiles(st)
        shy = self.shy_threats(st, v)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range]
        best = min((((any(cheb(t, p) > self.a.vet_range for p in pets), steps, round(v.stand_score(t))), t)
                    for t, steps in self.tiles_within(v, COVER_STEPS, through=lambda n: n[:2] not in fire).items()
                    if steps and clear(t) and cheb(t, m["pos"]) >= d and not self.far_at(v, far, t, 1)
                    and not self.shot_at(v, shy, t)
                    and not v.first_on_us(t, margin=1) and not v.never_near(t)), default=None)
        if best is None:
            return False
        (beyond, steps, _score), to = best
        self.far_out_t, self.far_outs[s] = now, (n + 1, kills)
        label = "out of its reach"
        self.count("far_outs")
        log(f"{name}: to {to[:2]}, {steps} step(s), out of its reach or sight"
            + (", beyond the vet supplies' reach of the pets" if beyond else ""))
        h.doing("reposition", f"Out of the {m['kind']}'s reach to {to[0]},{to[1]}", to[:2], s)
        try:
            with self.around_areas(st):
                h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * COVER_STEPS,
                                max_route=2 * COVER_STEPS, mobile_wait=0, stop=self.spray_stop)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def still_cover(self, st, v=None) -> list[dict]:
        """The awake still sight-bound area hitters ours to keep out of (shy_threats, aggro.still_area) that cover and
        rejoin let us stand up to --vet-range + COVER_STILL_X from the pets for: while every live pet is well (at
        --pet-heal-at or more, not poisoned) and no vet channel runs; else none (COVER_STILL_X 0: none)."""
        if not COVER_STILL_X or time.monotonic() < self.vet_busy_until \
                or any(not p["dead"] and (p["frac"] < self.a.pet_heal_at or p["poisoned"]) for p in self.pets(st)):
            return []
        return [m for m in self.shy_threats(st, v or self.view(st)) if aggro.still_area(m["kind"])]

    def spacing(self, st) -> bool:
        """In a fight (aggro.View.engaged) with --vet-range SPACING_R + 1 or more: when a pet or a monster in war mode
        is within SPACING_R - 1 of us, step (up to SPACING_STEPS) to the tile the fewest idle monsters see that is
        SPACING_R from every pet and every monster in war mode and within --vet-range - 1 of every pet, out of area
        hits and fire. Mid-channel only with a monster in war mode within its melee reach of us (SPACING_ON_US; the
        channel keeps its reach on a step and every pet stays within --vet-range - 1): live 2026-12-13 17:59:49-18:00:05
        (Ossuary level 2) an executioner stood beside Logan through two vet channels and killed him, no step off it
        after 17:59:48 (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2"). Not once the fight
        is over: until 2026-10-24 it went on for FIGHT_LINGER_S after the last monster left, so after each kill Logan
        stepped off the idle pets every 1.5 s before looting (user: "stepping off the tank repeatedly when there are no
        monsters around")."""
        h, now = self.h, time.monotonic()
        if self.a.vet_range < SPACING_R + 1 or now - self.spacing_t < SPACING_REPEAT_S:
            return False
        if now < self.vet_busy_until and not SPACING_ON_US:
            return False
        v = self.view(st)
        if v.walk is None or not v.engaged():
            return False
        if now < self.vet_busy_until and not any(m["war"] and cheb(m["pos"], v.pos) <= aggro.melee_reach(m["kind"])
                                                 for m in v.mobs):
            return False                  # mid-channel: only off a monster on us
        war = [m["pos"][:2] for m in v.mobs if m["war"]]
        pets = [p for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 2]
        for p in pets:                                  # a tank: next to a monster in war mode lately
            if any(cheb((p["x"], p["y"]), w) <= PET_NEAR + 1 for w in war):
                self.tank_t[p["serial"]] = now
        tanks = [(p["x"], p["y"]) for p in pets if now - self.tank_t.get(p["serial"], -1e9) <= FIGHT_LINGER_S]
        pets = [(p["x"], p["y"]) for p in pets]
        if getattr(self.a, "winterlands", None):
            # only the monsters a pet is on: one no pet is on gets the pets (wl_on_us_kill), not steps off it (live
            # 2026-12-20 00:02:08-22, hunt-20261219-235642-dccf: seven steps "off the tank" in 14 s from an overseer
            # the pets never took, 2-4 tiles a step, before anything sent them at it again; user: "baby stepped away")
            war = [w for w in war if any(cheb(p, w) <= ALONE_R for p in pets)]
        near = tanks + war
        if not tanks or all(cheb(v.pos, t) >= SPACING_R for t in near):
            return False
        self.spacing_t = now
        zone, fire = self.area_zone(st), self.fire_tiles(st)
        clear = ClearOf(merge_zones(zone, self.melee_zone(st)))
        best, best_c = None, None
        shy = self.shy_on_us(st, v)
        # not a step nearer an awake monster no pet is on (live hunt-20261219-221815-f2ba 22:24:09-15: three steps off
        # the tank toward a slush coming on, then -40 and -27)
        loose = [m["pos"][:2] for m in v.mobs if m["war"] and cheb(m["pos"], v.pos) <= SEEK_LOOSE_R
                 and not any(cheb(p, m["pos"]) <= ALONE_R for p in pets)]
        # SPACING_WAY: by a way out of every awake melee monster's swing, off at once from one that reaches us here; else any
        swings = [(m["pos"], aggro.melee_reach(m["kind"]) + 1) for m in v.mobs
                  if m["war"] and not m["caster"] and not m["ranged"]]
        lims = [(c, r if cheb(v.pos, c) >= r else cheb(v.pos, c) + 1) for c, r in swings]
        for way in ((lambda n: all(cheb(n, c) >= r for c, r in lims)), None) if SPACING_WAY else (None,):
            for t, k in self.tiles_within(v, SPACING_STEPS, through=way).items():
                if k == 0 or t[:2] in fire or not clear(t) or any(cheb(t, n) < SPACING_R for n in near) \
                        or any(cheb(t, p) > self.a.vet_range - 1 for p in pets) \
                        or any(cheb(t, m) < cheb(v.pos, m) for m in loose) \
                        or (shy and self.shot_at(v, shy, t)):     # not into an awake purger's or blightmare's shot (cover)
                    continue
                c = (round(v.stand_score(t)), k)
                if best_c is None or c < best_c:
                    best, best_c = t, c
            if best is not None:
                break
        if best is None or self.spray_wait(st):
            return False                  # none, or a wave due beside us: the step after it (spray_wait)
        label = "off the tank"
        h.doing("reposition", f"Stepping off the tank to {best[0]},{best[1]}", best[:2])
        self.count("spacing")
        log(f"keeping off the tank: {best[:2]}, {SPACING_R}+ from the pets and what fights them")
        try:
            with self.around_melee(st) if SPACING_WAY else contextlib.nullcontext():
                h.mover.walk_to(lambda: best[:2], 0, label, max_moves=2 * SPACING_STEPS, max_route=2 * SPACING_STEPS,
                                mobile_wait=0, stop=lambda s: self.spray_stop(s) or self.free_stop(s))
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"off the tank: {e}")
        return True

    def guard_raised(self, st) -> bool:
        """A pet just raised from its ghost (update: raise_guard): 'All Guard Me' at once, ahead of the stand-off and every
        other step (HuntLoop.combat_step, care_step). Raised it is on follow (its ghost came back to us by itself), and on
        follow it neither fights nor keeps off us: each step we take brings it beside us, into the area hits of what fights
        it. The user sends it back in at once (2026-12-20: "it will quickly be resurrected and I will 'All Guard Me' or
        'All Kill' if I want to target a specific mob"). Live 2026-11-13 18:26:09-24 (hunt-20261113-164941-3212, Tidal Tomb
        level 2): Clicquot raised at 18:26:14 with 'All Guard Me' behind a stand-off, a potion, the step off the tank and a
        vet channel; the pets glued 1 off Logan the whole 10 s, an astral zoa's volley and backlash and a razorfin's bleed
        on all three at once, 100 -> 0 and both pets dead (docs/NOTES.md "Tidal Tomb level 2: dead with the pets on follow
        after a resurrection"). Not while 'All Follow Me' brings the pets along (follow_called: care guards once they are
        with us) nor while an awake pontiff sees one of us (flee_seers: they stay on follow)."""
        self.update(st)                   # a raise seen since the last look
        if not self.raise_guard:
            return False
        self.raise_guard = False
        if self.follow_called or self.flee_seers(st):
            return False
        log("a pet raised: 'All Guard Me' before anything else")
        self.guard_t = -1e9
        return self.guard()

    def wiped(self, st, pet: dict, now: float):
        """`pet` just died (update): its group is every monster in war mode within WIPE_GROUP_R of it. A second death at
        a group sharing a monster with one within WIPE_WINDOW_S: no dip into its reach for a channel's finish
        (NO_DIP_WIPED) till no_dip_end. The pets fight on, on guard; the ghosts come back to us by themselves and the
        channels raise them here (user 2026-12-20). Logged "pets wiped twice at <kinds> in N s ..."; a `hunt` / `no_dip`
        job event."""
        if not NO_DIP_WIPED or pet.get("x") is None:
            return
        tile = (pet["x"], pet["y"])
        group = {m["serial"]: m["kind"] for m in self.view(st).mobs
                 if m["war"] and cheb(m["pos"], tile) <= WIPE_GROUP_R}
        self.wipes = [w for w in self.wipes if now - w[0] <= WIPE_WINDOW_S]
        prev = next((w for w in self.wipes if w[1].keys() & group.keys()), None)
        self.wipes.append((now, group, pet["name"]))
        if prev is None or self.no_dip is not None:
            return
        group = {**prev[1], **group}
        what = ", ".join(sorted(set(group.values())))
        gap = now - prev[0]
        self.no_dip = {"group": set(group), "what": what, "t0": now}
        self.count("no_dips")
        log(f"pets wiped twice at the {what} in {gap:.0f} s ({prev[2]}, {pet['name']}): no dip into its reach till they "
            f"are healed (--pet-heal-at {self.a.pet_heal_at:.0%}) or after {NO_DIP_MAX_S:.0f} s; the pets fight on")
        self.h.memory.job_event("hunt", "no_dip", {"group": sorted(set(group.values())), "pets": [prev[2], pet["name"]],
                                                   "gap_s": round(gap, 1)}, **self.h._where(st))

    def no_dip_end(self, st):
        """wiped's no dip over: the group dead or out of view, NO_DIP_MAX_S up, or every live pet healed (heal_at) with no
        ghost left to raise. Logged "dips again after N s: <why>"."""
        nd = self.no_dip
        if nd is None:
            return
        now, v = time.monotonic(), self.view(st)
        why = None
        if not any(m["serial"] in nd["group"] for m in v.mobs):
            why = f"the {nd['what']} dead or gone"
        elif now - nd["t0"] >= NO_DIP_MAX_S:
            why = f"{NO_DIP_MAX_S:.0f} s up"
        elif not self.dead_since:
            pets, calm = [p for p in self.pets(st) if not p["dead"]], not v.engaged()
            if all(p["frac"] >= self.heal_at(p, (), calm) for p in pets):
                why = "the pets healed (" + ", ".join(f"{p['name']} {p['frac']:.0%}" for p in pets) + ")"
        if why is not None:
            self.no_dip = None
            log(f"dips again after {now - nd['t0']:.0f} s: {why}")

    @staticmethod
    def awake_reach(v, awake: list, t) -> list[str]:
        """The `awake` monsters (aggro.View mobs in war mode) whose reach takes tile `t`, by type: a shooter's or
        caster's shot (shot_sees: aggro.shy, a caster or ranged AI), a melee one's aggro range (`r`: it comes at the
        nearest of us)."""
        return [m["kind"] for m in awake
                if (shot_sees(v, m, t) if m["shy"] or m["caster"] or m["ranged"] else cheb(m["pos"], t) <= m["r"])]

    # ------------------------------------------------------------ no live pet: out of a melee monster's reach
    @staticmethod
    def no_pet_reach(kind: str) -> int:
        """Tiles from which a melee monster of `kind` hurts us: its swing (aggro.melee_reach) or the area hit round it
        (AREA_R: the fins' spins 3), the wider."""
        return max(aggro.melee_reach(kind), AREA_R.get(kind, 0))

    def no_pet_threats(self, st) -> list[dict]:
        """NO_PET_FLEE: with a pet dead and none alive in view, the awake melee monsters (aggro.View mobs in war mode,
        not shy, caster or ranged) within their reach (no_pet_reach) + NO_PET_X of us, the nearest first; else []. A
        live pet in view again (raised) ends the rule's walks and leave."""
        if not NO_PET_FLEE:
            return []
        if not self.dead_since or any(not p["dead"] for p in self.pets(st)):
            self.no_pet = self.no_pet_stuck = None
            return []
        return self.melee_within(st, NO_PET_X)

    def melee_within(self, st, x: int) -> list[dict]:
        """The awake melee monsters (aggro.View mobs in war mode, not shy, caster or ranged, not pacified) within their
        reach (no_pet_reach) + `x` of us, the nearest first."""
        v, now = self.view(st), time.monotonic()
        near = [(cheb(m["pos"], v.pos), m) for m in v.mobs
                if m["war"] and not (m["shy"] or m["caster"] or m["ranged"]) and m["serial"] not in self.h.dead
                and self.effects.get(m["serial"], {}).get("calm", 0) <= now]     # pacified: no hit till it's hurt
        return [m for d, m in sorted(near, key=lambda o: o[0]) if d <= self.no_pet_reach(m["kind"]) + x]

    def melee_near(self, st, x: int) -> list[dict]:
        """melee_within with a live pet in view to take them, else [] (HuntLoop.leave_hold)."""
        return self.melee_within(st, x) if any(not p["dead"] for p in self.pets(st)) else []

    def pets_away(self, st) -> bool:
        """PET_AWAY: a pet of ours lives, and none was within a command's hearing (PET_AWAY_R) for PET_AWAY_S. Not in
        Winterlands, nor with a pet dead and none alive in view (no_pet_threats' case)."""
        if not PET_AWAY or getattr(self.a, "winterlands", None) or all(s in self.dead_since for s in self.roster) \
                or (self.dead_since and not any(not p["dead"] for p in self.pets(st))):
            return False
        self.pets(st)                     # near_t as of now
        if self.near_t is None:
            self.near_t = time.monotonic()
        return time.monotonic() - self.near_t >= PET_AWAY_S

    def away_flee(self, st) -> bool:
        """pets_away with an awake melee monster in nobody else's fight on us or coming at us (melee_within NO_PET_X;
        coming within HOLD_R): Peacemaking on the nearest one on us, once a walk, then the walk to the pets (pets_tile),
        else out of its reach (no_pet_tile), at most NO_PET_LEGS walks till a pet hears us again. No leave of its own.
        Not on a leave's walk. True when it played or walked."""
        h, now = self.h, time.monotonic()
        if h.walking_out:
            return False
        if not self.pets_away(st):
            self.away = None
            return False
        v, mobiles = self.view(st), st["world"]["mobiles"]
        on_us = [m for m in self.melee_within(st, NO_PET_X)
                 if self.elsewhere(st, mobiles.get(f"0x{m['serial']:08X}") or {}, m["serial"]) is None]
        near = {m["serial"] for m in on_us}
        threats = on_us + [m for m in self.melee_within(st, HOLD_R) if m["serial"] not in near
                           and cheb(m["pos"], v.pos) <= HOLD_R
                           and self.coming(st, m["serial"], mobiles.get(f"0x{m['serial']:08X}") or {}, war=True)]
        if not threats or self.mark_due(v.pos) or self.spray_due(st, v.pos):
            return False
        np = self.away
        if np is None:
            np = self.away = {"t": -1e9, "legs": 0}
        if now - np["t"] < NO_PET_REPEAT_S:
            return False
        if on_us and self.no_pet_peace(st, on_us[0], np, "no pet in hearing"):
            return True
        if np["legs"] >= NO_PET_LEGS or h.mover.held(st):
            return False
        m = threats[0]
        what = f"no pet in hearing: the {m['kind']} 0x{m['serial']:08X} {cheb(m['pos'], v.pos)} off"
        to, name = self.pets_tile(st, v)
        if to is not None:
            note = f"to {name} by {to[:2]}"
        else:
            to, why = self.no_pet_tile(st, threats)
            if to is None:
                return False
            note = f"no clear way to the pets; out of its reach to {to[:2]}{why}"
        np["legs"], np["t"] = np["legs"] + 1, now
        log(f"{what}; {note}")
        self.count("away_walks")
        h.doing("retreat", f"Getting away from the {m['kind']}, no pet in hearing", to[:2])
        label = "away from it, no pet by us"

        def heard(s):
            p = next((p for p in self.pets(s) if not p["dead"] and p["dist"] <= COMMAND_R), None)
            return f"{p['name']} in hearing" if p is not None else None
        mv, keys = h.mover, []
        for t in threats:                 # the route leaves them the far way, as no_pet_flee's
            k = f"no-pet:{t['pos'][0]},{t['pos'][1]}"
            mv.danger[k] = (t["pos"][:2], self.no_pet_reach(t["kind"]))
            keys.append(k)
        try:
            with self.around_melee(st), self.no_pet_route():
                if why := mv.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=3 * NO_PET_R,
                                     max_route=3 * NO_PET_R, mobile_wait=0, stop=heard):
                    log(f"{label}: stopped ({why})")
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"no pet in hearing: {e}")
        finally:
            for k in keys:
                mv.danger.pop(k, None)
        return True

    def pets_tile(self, st, v) -> tuple:
        """away_flee's way back: ((x, y, z), the pet's name), the tile the fewest steps off within COMMAND_R of the nearest
        live pet in view, or by where it was last seen, else the nearest to it, PET_AWAY_NEARER nearer than here at least;
        within 3 x NO_PET_R steps, none of them nearer an awake monster in its reach of us or into an idle one's sight
        (side_way), nor nearer the pet than here within reach + NO_PET_X of an awake melee one that stands between, out of
        fire. (None, ""): no such way. The tiles refused: no_pet_cut, for the walk's route."""
        self.no_pet_cut = cut = set()
        seen = {p["serial"] for p in self.pets(st) if not p["dead"]}
        live = [(cheb(self.seen_at[s], v.pos), s) for s in self.roster if s in self.seen_at and s not in self.dead_since]
        if v.walk is None or not live or (min(live)[1] not in seen and min(live)[0] > 3 * NO_PET_R):
            return None, ""               # last seen that far off: on the other side of a teleporter
        d, s = min(live)
        at, r, fire = self.seen_at[s], COMMAND_R if s in seen else max(SPACING_R, self.a.vet_range - 1), self.fire_tiles(st)
        awake = [m for m in v.mobs if m["war"]]
        between = [(m["pos"], self.no_pet_reach(m["kind"]) + NO_PET_X) for m in awake
                   if not (m["shy"] or m["caster"] or m["ranged"]) and cheb(m["pos"], at) < d]
        side = self.side_way(v, awake, cut)

        def clear(t) -> bool:
            if cheb(t, at) < d and any(cheb(t, p) <= keep for p, keep in between):
                cut.add(t[:2])
                return False
            return side(t)
        ways = [(max(cheb(t, at) - r, 0), k, t) for t, k in self.tiles_within(v, 3 * NO_PET_R, through=clear).items()
                if k and t[:2] not in fire and cheb(t, at) <= d - PET_AWAY_NEARER]
        return (min(ways)[2], self.roster[s]) if ways else (None, "")

    def no_pet_peace(self, st, m: dict, np: dict | None = None, why: str = "no live pet") -> bool:
        """--peace: Peacemaking at `m` (no_pet_flee's nearest) when the skill is ready, it is in our sight within
        BARD_RANGE, not pacified, not immune after a Barding Break and not beyond our skill (playbook P26: both pets down,
        peace what is on Logan). Once a walk off them (`np`, no_pet or away: "peace", the leg it went in): it fails or not,
        the walk goes next. True when the skill went out."""
        now, s, np = time.monotonic(), m["serial"], self.no_pet if np is None else np
        fx = self.effects.get(s, {})
        if not NO_PET_PEACE or not self.a.peace or self.no_instrument or np.get("peace") == np["legs"] \
                or now < self.skill_ready \
                or now < self.calm_ready or fx.get("calm", 0) > now or fx.get("immune", 0) > now \
                or (SKILL_PEACE, m["kind"]) in self.beyond or not self.bard_sees(st, s):
            return False
        np["peace"] = np["legs"]
        log(f"{why}: Peacemaking on the {m['kind']} 0x{s:08X} {cheb(m['pos'], self.h.pos(st))} off first")
        self.count("no_pet_peace")
        return self.use(SKILL_PEACE, s)

    def no_pet_flee(self, st) -> bool:
        """NO_PET_FLEE: no live pet and an awake melee monster within its reach + NO_PET_X of us (no_pet_threats, a
        pacified one left out): before anything else but a landing hit's step off (the stand-off's), Peacemaking on the
        nearest once (no_pet_peace), then out of their reach with the ghosts on 'All Follow Me': to no_pet_tile (NO_PET_R
        off each of them, the walk never nearer to one in its reach), or by the nearest way off this ground when it is
        nearer and none of them stands by it (HuntLoop.no_pet_exit: a --leave-gate moongate, the leave; the walk in's
        next teleporter, through it). Clear of them, the care's vet supplies raise the ghosts. Still coming on after
        NO_PET_LEGS walks with no pet raised, no tile and no way off, or no vet supplies to raise them: `no_pet_stuck`, the
        visit's leave (leave_reason). Not on a leave's own walk (walking_out): it takes us away. Playbook P7, P12, P26;
        live 2026-12-19 21:15 (NO_PET_FLEE above; run review hunt-20261219-203304-a3c8 finding 1). True when it played or
        walked."""
        threats = self.no_pet_threats(st)
        if not threats:
            return self.away_flee(st)     # the pets alive, but none in hearing (PET_AWAY)
        if self.no_pet_stuck is not None:
            return False
        h, now = self.h, time.monotonic()
        if h.walking_out:
            return False                  # on the leave's walk: that walk takes us away (simulator: walks off its way)
        pos = h.pos(st)
        if self.mark_due(pos) or self.spray_due(st, pos):
            return False                  # a ground mark or a spray landing on us: the stand-off's step off it first
        np = self.no_pet
        if np is None:
            np = self.no_pet = {"t0": now, "t": -1e9, "legs": 0}
        if now - np["t"] < NO_PET_REPEAT_S:
            return False
        m = threats[0]
        what = f"the {m['kind']} 0x{m['serial']:08X} {cheb(m['pos'], pos)} off" + (
            f" (and {len(threats) - 1} more)" if len(threats) > 1 else "")
        if not healing.in_pack(st["world"], h.me(st), VET_SUPPLIES_GRAPHIC):
            # nothing to raise them with: no ground to win by walking off it, the leave (simulator, level 2, 64 runs:
            # three walks with none left, then the leave, dead on it where the run without the rule got out)
            self.no_pet_stuck = f"no live pet, {what}, no vet supplies to raise them"
            log(f"no live pet: {what}; no vet supplies to raise them: leaving")
            self.count("no_pet_leaves")
            return False
        if self.no_pet_peace(st, m):
            return True
        if np["legs"] >= NO_PET_LEGS:
            self.no_pet_stuck = f"no live pet, {what} after {np['legs']} walks off it"
            log(f"no live pet: {what} still coming on after {np['legs']} walks off it; leaving")
            self.count("no_pet_leaves")
            return False
        to, note = self.no_pet_tile(st, threats)
        ex = h.no_pet_exit(st, NO_PET_EXIT_STEPS)
        if ex is not None and all(cheb(ex[1], t["pos"]) > self.no_pet_reach(t["kind"]) for t in threats) \
                and (to is None or ex[2] <= cheb(to, pos)):
            kind, tile, n = ex
            if kind == "gate":
                self.no_pet_stuck = f"no live pet, {what}; the moongate at {tile} {n} steps off"
                log(f"no live pet: {what}; out by the moongate at {tile}, {n} steps")
                self.count("no_pet_gates")
                return False
            np["legs"], np["t"] = np["legs"] + 1, now
            log(f"no live pet: {what}; through the teleporter at {tile}, {n} steps, the ghosts on 'All Follow Me'")
            self.count("no_pet_hops")
            if not self.on_follow:
                self.say("all follow me")
            h.doing("retreat", f"Through the teleporter away from the {m['kind']}", tile)
            label = "through the teleporter away"
            try:
                h.no_pet_hop(tile, label)
            except Abort as e:
                if not str(e).startswith(label):
                    raise
                log(f"no live pet: {e}")
            return True
        if to is None:
            self.no_pet_stuck = f"no live pet, {what}, no tile {NO_PET_R}+ off it"
            log(f"no live pet: {what}; no tile within {3 * NO_PET_R} steps {NO_PET_R}+ off it; leaving")
            self.count("no_pet_leaves")
            return False
        np["legs"], np["t"] = np["legs"] + 1, now
        off = min(cheb(to, t["pos"]) for t in threats)
        log(f"no live pet: {what}; out of its reach to {to[:2]}, {f'{NO_PET_R}+' if off >= NO_PET_R else off} off{note}; "
            f"the ghosts raised there")
        self.count("no_pet_walks")
        if not self.on_follow:
            self.say("all follow me")     # the ghosts come along to the channel
        h.doing("retreat", f"Getting out of the {m['kind']}'s reach, no pet alive", to[:2])
        label = "out of its reach"

        def raised(s):
            up = next((p for p in self.pets(s) if not p["dead"]), None) if NO_PET_FOUGHT_S > 0 else None
            return f"{up['name']} raised" if up is not None else None
        mv, keys = h.mover, []
        for t in threats:                 # the route leaves them the far way, not past them (as around_fights)
            k = f"no-pet:{t['pos'][0]},{t['pos'][1]}"
            mv.danger[k] = (t["pos"][:2], self.no_pet_reach(t["kind"]))
            keys.append(k)
        try:
            with self.around_melee(st), self.no_pet_route():
                if why := h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=3 * NO_PET_R,
                                          max_route=3 * NO_PET_R, mobile_wait=0, stop=raised):
                    log(f"{label}: stopped ({why})")
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"no live pet: {e}")
        finally:
            for k in keys:
                mv.danger.pop(k, None)
        return True

    def wipe_chased(self, st, awake: list) -> bool:
        """One of the wiped group (`awake`: its monsters in war mode) is on us or within NO_PET_R: it came after us."""
        pos, mine = self.h.pos(st), {serial_of(a["serial"]) for a in self.h.attackers(st)}
        return any(m["serial"] in mine or cheb(m["pos"], pos) < NO_PET_R for m in awake)

    def pet_up(self, st) -> bool:
        """A pet of ours alive in view."""
        return any(not p["dead"] for p in self.pets(st))

    def wipe_fallback_due(self, st) -> bool:
        """WIPE_FALLBACK: a no_dip (pets wiped twice) with LEAVE_WIPED_N or more of its group awake calls for a fall back
        (wipe_fallback): the first at once, another once a regroup is over with the group after us (wipe_chased) and no
        pet up, up to WIPE_FALLBACK_LEGS of them; past those the leave (leave_reason)."""
        nd = self.no_dip
        if not WIPE_FALLBACK or nd is None or nd.get("falls", 0) >= WIPE_FALLBACK_LEGS:
            return False
        awake = [m for m in self.view(st).mobs if m["war"] and m["serial"] in nd["group"]]
        if len(awake) < LEAVE_WIPED_N:
            return False
        rg = nd.get("regroup")
        if rg is None:
            return True
        return rg["over"] is not None and not self.pet_up(st) and self.wipe_chased(st, awake)

    def regrouping(self) -> bool:
        """A wipe_fallback regroup holds: no step toward the group (bard_step) meanwhile."""
        rg = (self.no_dip or {}).get("regroup")
        return rg is not None and rg["over"] is None

    def wipe_fallback(self, st):
        """WIPE_FALLBACK, a no_dip (wiped) due (wipe_fallback_due): out of the reach of its group still awake to
        no_pet_tile's tile, the pets on 'All Follow Me' (the route leaves them the far way, as no_pet_flee's); then the
        regroup (regroup_over) holds there for up to WIPE_FALLBACK_HOLD_S, the tick's fight without a pull meanwhile
        (HuntLoop.combat_step: the vet supplies raise and heal the pets, a potion, the stand-off out of a scorch, the
        cover out of a shot). Then the hunt goes on."""
        nd, h = self.no_dip, self.h
        if nd is None:
            return
        nd["falls"] = nd.get("falls", 0) + 1
        group = [m for m in self.view(st).mobs if m["war"] and m["serial"] in nd["group"]]
        to, note = self.no_pet_tile(st, group) if group else (None, "")
        leg = f" (fall back {nd['falls']} of {WIPE_FALLBACK_LEGS})" if nd["falls"] > 1 else ""
        if to is not None:
            log(f"pets wiped twice: falling back to {to[:2]}, {NO_PET_R}+ off the {nd['what']}{note}{leg}; "
                f"regrouping there")
            self.count("wipe_fallbacks")
            self.say("all follow me")
            h.doing("retreat", f"Falling back from the {nd['what']} to regroup", to[:2])
            label = "falling back"
            mv, keys = h.mover, []
            for m in group:
                k = f"wiped:{m['pos'][0]},{m['pos'][1]}"
                mv.danger[k] = (m["pos"][:2], max(self.no_pet_reach(m["kind"]), 1))
                keys.append(k)
            try:
                with self.around_melee(st), self.no_pet_route():
                    h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=3 * NO_PET_R,
                                    max_route=3 * NO_PET_R, mobile_wait=0)
            except Abort as e:
                if not str(e).startswith(label):
                    raise
                log(f"pets wiped twice: {e}")
            finally:
                for k in keys:
                    mv.danger.pop(k, None)
        else:
            log(f"pets wiped twice: no tile {NO_PET_R}+ off the {nd['what']} within {3 * NO_PET_R} steps; regrouping here")
        nd["regroup"] = {"until": time.monotonic() + WIPE_FALLBACK_HOLD_S, "to": list(to[:2]) if to is not None else None,
                         "hits": [], "over": None}

    def regroup_over(self, st, nd: dict):
        """wipe_fallback's regroup: None while it holds, else (up, why) once (and after): up when every pet is alive at
        --pet-heal-at or more; over when WIPE_FALLBACK_HOLD_S is up, something is on us, a hit landed on us twice in it
        (a caster's shot or scorch reaching this tile), or one of the group is awake within NO_PET_R: with a pet up,
        'All Guard Me' and the fight goes on here. A `hunt` / `wipe_fallback` job event. `nd`: the no_dip record
        wipe_fallback started from (no_dip_end may have closed it)."""
        h = self.h
        rg = nd.get("regroup")
        if rg is None:
            return True, "no regroup"
        if rg["over"] is not None:
            return rg["over"]
        pets, why = self.pets(st), None
        me = st["world"]["self"]
        if me.get("hits") is not None:
            if rg["hits"] and me["hits"] < rg["hits"][-1]:
                rg.setdefault("hit_n", 0)
                rg["hit_n"] += 1
            rg["hits"] = [me["hits"]]
        pos = h.pos(st)
        if self.roster and all(any(p["serial"] == s and not p["dead"] and p["frac"] >= self.a.pet_heal_at
                                   for p in pets) for s in self.roster):
            pass
        elif time.monotonic() >= rg["until"]:
            why = f"{WIPE_FALLBACK_HOLD_S:.0f} s up"
        elif h.attackers(st):
            why = "something on us"
        elif rg.get("hit_n", 0) >= 2:
            why = "hit here twice"
        elif (near := next((m for m in self.view(st).mobs if m["war"] and m["serial"] in nd["group"]
                            and cheb(m["pos"], pos) < NO_PET_R), None)) is not None:
            why = f"the {near['kind']} {cheb(near['pos'], pos)} off"
        else:
            return None
        rg["over"] = (why is None, why)
        up = self.pet_up(st)
        log("pets wiped twice: regrouped, the pets up; the hunt goes on" if why is None
            else f"pets wiped twice: regroup over ({why})" + ("; a pet up: on guard, the fight goes on here" if up else ""))
        if up:
            self.follow_called, self.guard_t = False, -1e9       # called along by the fall back's 'All Follow Me'
            self.guard()
        h.memory.job_event("hunt", "wipe_fallback", {"group": sorted(set(nd["what"].split(", "))), "to": rg["to"],
                                                     "regrouped": why is None, "why": why}, **h._where(st))
        return rg["over"]

    def no_pet_tile(self, st, threats: list) -> tuple:
        """no_pet_flee's tile -> ((x, y, z) or None, a note for the log): within 3 x
        NO_PET_R steps, NO_PET_R from each of `threats`, out of fire, ranked by the awake monsters whose reach takes it
        (awake_reach), the depth in an area hit's reach, the idle eyes (aggro.View.stand_score), the steps, then on our
        trail (the ground we cleared, P12) before off it; the walk there never nearer to an awake melee monster within its
        reach (no_pet_reach: a voidfin's spin 3) than we stand now, so it leaves them the far way. The trail before the
        steps and a walk keeping only their swing walked Logan back past the voidfin that had followed him up our trail
        in the simulator (test_sim test_no_pet_flee), 23-25 steps round it, dead. With NO_PET_FOUGHT_S the tile and the
        way there keep to this side of the pack (no_pet_near) where that gets us off it at all."""
        v = self.view(st)
        self.no_pet_cut = set()
        if v.walk is None:
            return None, ""
        if NO_PET_FOUGHT_S > 0 and (near := self.no_pet_near(st, v, threats)) is not None:
            return near
        zone, fire = self.area_zone(st), self.fire_tiles(st)
        trail = {(x + dx, y + dy) for x, y in self.trail
                 for dx in range(-TRAIL_NEAR, TRAIL_NEAR + 1) for dy in range(-TRAIL_NEAR, TRAIL_NEAR + 1)}
        awake = [m for m in v.mobs if m["war"]]
        keep = [(m["pos"], self.no_pet_reach(m["kind"]), cheb(m["pos"], v.pos)) for m in awake
                if not (m["shy"] or m["caster"] or m["ranged"])]
        group = [m["pos"][:2] for m in threats]

        def past(t) -> bool:
            return all(cheb(t, p) > r or cheb(t, p) >= d for p, r, d in keep)
        cands = []
        for t, k in self.tiles_within(v, 3 * NO_PET_R, through=past).items():
            if min(cheb(t, a) for a in group) < NO_PET_R or t[:2] in fire:
                continue
            cands.append((len(self.awake_reach(v, awake, t)), self.zone_depth(zone, t), k,
                          0 if t[:2] in trail else 1, t))
        if not cands:
            return None, ""
        top = min(cands)[:2]
        best_c = min((c for c in cands if c[:2] == top), key=lambda c: (round(v.stand_score(c[4])), c[2], c[3]))
        near = self.awake_reach(v, awake, best_c[4])
        return best_c[4], ((", in the reach of the awake " + ", ".join(sorted(set(near)))) if near
                           else ", out of every awake monster's reach") + (", on our trail" if best_c[3] == 0 else "")

    def no_pet_near(self, st, v, threats: list) -> tuple | None:
        """no_pet_tile's tile on this side of the pack (NO_PET_FOUGHT_S) -> as no_pet_tile's, or None: none that gets us
        off it (no_pet_tile's own then). The pack: the monsters in war mode now or within NO_PET_FOUGHT_S (war_seen). No
        tile of the way is nearer one of them than here within its aggro range (a shooter's or caster's: in its shot), nor
        nearer an idle one that would see us there; into such a reach or sight from out of it neither. NO_PET_R off each
        of `threats`, ranked as no_pet_tile's; none there: the farthest from them, NO_PET_GAIN farther than here at least.
        The refused tiles met: no_pet_cut, for the walk's route (no_pet_route)."""
        now, here = time.monotonic(), v.pos
        fought = [m for m in v.mobs if m["war"] or now - self.war_seen.get(m["serial"], -1e9) < NO_PET_FOUGHT_S]
        zone, fire = self.area_zone(st), self.fire_tiles(st)
        trail = {(x + dx, y + dy) for x, y in self.trail
                 for dx in range(-TRAIL_NEAR, TRAIL_NEAR + 1) for dy in range(-TRAIL_NEAR, TRAIL_NEAR + 1)}
        group = [m["pos"] for m in threats]
        pack = [m["pos"] for m in fought] or group
        gain = min(cheb(here, a) for a in group) + NO_PET_GAIN
        for slack in (0, NO_PET_SLACK):
            cut = set()
            cands = [(min(cheb(t, a) for a in group), min(cheb(t, a) for a in pack), k, t) for t, k in self.tiles_within(
                v, NO_PET_R if slack else 3 * NO_PET_R, through=self.side_way(v, fought, cut, slack)).items()
                if k and t[:2] not in fire]
            far = [c for c in cands if c[0] >= gain]
            if far:
                break
        else:
            return None
        off = [c for c in cands if c[0] >= NO_PET_R]
        if off:
            ranked = [((len(self.awake_reach(v, fought, t)), self.zone_depth(zone, t)), k, t) for _, _, k, t in off]
            top = min(r[0] for r in ranked)
            tile = min((r for r in ranked if r[0] == top),
                       key=lambda r: (round(v.stand_score(r[2])), r[1], r[2][:2] not in trail, r[2]))[2]
            note = ""
        else:
            tile = min(far, key=lambda c: (-c[0], -c[1], c[2], c[3]))[3]
            note = " (no farther tile this side of the pack)"
        self.no_pet_cut = cut
        reach = self.awake_reach(v, fought, tile)
        return tile, (note + (", in the reach of " + ", ".join(sorted(set(reach))) if reach
                              else ", out of the whole pack's reach")
                      + (", on our trail" if tile[:2] in trail else ""))

    @staticmethod
    def side_way(v, awake: list, cut: set, slack: int = 0):
        """A tile predicate for tiles_within: no nearer than here to an `awake` monster (aggro.View mobs) within its aggro
        range (a shooter's or caster's: in its shot), nor to another that would see us there; nor into such a reach or sight
        from out of it. `slack`: that much nearer than here is let pass, sight or not, but not beside one. The tiles it
        refuses go into `cut`."""
        up = {m["serial"] for m in awake}

        def takes(m, t) -> bool:
            if m["serial"] not in up:
                return v.sees(m, t, m["r"])
            return shot_sees(v, m, t) if m["shy"] or m["caster"] or m["ranged"] else cheb(m["pos"], t) <= m["r"]
        keep = [(m, cheb(m["pos"], v.pos), takes(m, v.pos)) for m in v.mobs]

        def way(t) -> bool:
            for m, d, held in keep:
                c = cheb(m["pos"], t)
                if slack:
                    bad = c < d - slack or c <= 1 and c < d
                else:
                    bad = not held or c < d
                if bad and takes(m, t):
                    cut.add(t[:2])
                    return False
            return True
        return way

    @contextlib.contextmanager
    def no_pet_route(self, cut: set | None = None):
        """For the walk to no_pet_tile's tile: the tiles its way refused (no_pet_cut, or `cut`) among the Mover's `avoid`
        ones, so the route keeps to this side of the pack too; taken out again after."""
        if cut := self.no_pet_cut if cut is None else cut:
            self.h.mover.avoid["no-pet"] = set(cut)
        try:
            yield
        finally:
            self.h.mover.avoid.pop("no-pet", None)

    # ------------------------------------------------------------ aggro (aggro.py)
    def view(self, st) -> aggro.View:
        """An aggro.View of this state read (one per read: line of sight is cached in los.Sight)."""
        if self._view is None or self._view.st is not st:
            self._view = aggro.View(self.h, st)
        return self._view

    def cover_leg_over(self, v, shy: list, kills: int) -> bool:
        """In a fought leg (it must arrive): count a cover from each of `shy` shooting us here; once every one of them
        has had COVER_LEG_REPEAT with no kill between, on past them with the pets on guard (faced: cover and pull_check
        leave them out until the next kill or the leg's end), else the walk's stop in their shot and the cover out of it
        take turns. True when faced."""
        here = [m for m in shy if shot_sees(v, m, v.pos)]
        for m in here:
            n, k = self.covered.get(m["serial"], (0, kills))
            self.covered[m["serial"]] = ((n if k == kills else 0) + 1, kills)
        if not here or any(self.covered[m["serial"]][0] <= COVER_LEG_REPEAT for m in here):
            return False
        for m in here:
            self.faced[m["serial"]] = kills
        self.count("faced")
        kinds = ", ".join(sorted({m["kind"] for m in here}))
        log(f"{self.leg}: out of the awake {kinds}'s shot {COVER_LEG_REPEAT} times with no kill; going on past it with "
            f"the pets on guard")
        return True

    def pull_check(self, st) -> str | None:
        """Why an advance (a patrol walk, an approach) should stop here: aggro.View.overpull, a --never-aggro
        monster or an idle corpse purger or blightmare (aggro.shy) that would see us before a pet (back_off steps out),
        an awake one whose shot reaches this tile, not one on someone else (shy_threats: walked past; "an awake …
        would see us"; cover steps out, and without this stop the walk went straight back in: live 2026-10-24
        19:01:21-19:02:55, nine and five rounds), a sprayer's wind-up with us in its cone (spray_stop: the stand-off
        steps out next), or hold_reason. Its "at once" (more than the budget idle in sight
        together) only on a step that adds
        to what sees us: walking out of such a spot goes on (sim fight1949: stopped at every step out, stuck). With
        SHOT_STOP also a step before an awake monster's shot or the reach round another player's fight (shot_ahead)."""
        budget = self.a.pull_budget
        v = self.view(st)
        self.theirs_aside(st, v)
        if budget > 0:
            why = v.overpull(budget, self.theirs_near(st, v) if THEIRS_SIGHT else ())
        else:
            why = f"a {v.never_near(v.pos)[0]['kind']} would see us" if v.never_near(v.pos) else None
        shy = self.shy_first(v, v.pos)
        if not why and shy:
            why = f"a {shy[0]['kind']} would see us"
        if not why and not shy and (ahead := self.shy_ahead(v)):
            why = f"a {ahead[0]['kind']} ahead would see us"
        kills = self.kills()
        awake = [m for m in self.shy_threats(st, v) if self.shot_at(v, [m], v.pos)
                 and self.faced.get(m["serial"]) != kills]
        if not why and awake:
            why = f"an awake {awake[0]['kind']} would see us"
        if not why and SHOT_STOP:
            why = self.shot_ahead(st, v, self.next_tile(v))
        w = sum(m["weight"] for m in v.wakes(v.pos))
        now = time.monotonic()
        if why and "at once" in why and w <= self.at_once_w + 1e-6:
            why = None
        elif why and "at once" in why and any(cheb(v.pos, p) <= AT_ONCE_NEAR and now - t < AT_ONCE_S
                                              for p, t in self.at_once_at):
            # stopped here already and the patrol came back this way: no other way on; go (live 20261015_210709
            # 21:11:13-19: stop, "patrolling elsewhere", the next waypoint's route through the same spot, stop...)
            why = None
        elif why and "at once" in why:
            self.at_once_at = [(p, t) for p, t in self.at_once_at if now - t < AT_ONCE_S] + [(v.pos[:2], now)]
        self.at_once_w = w
        seers = v.never_near(v.pos) + shy + awake if why and why.endswith("would see us") else []
        if seers:
            # a --never-aggro monster in sight (or a purger before the pets): stop only on a step that brings a new one
            # into sight or goes nearer; walking out of its sight goes on (live 2026-10-17 21:12-21:16: 3225 "stopped (a
            # elder vampire would see us)" lines, the patrol stopped before every first step and the runner stood in its
            # sight)
            seen = (frozenset(m["serial"] for m in seers), min(cheb(m["pos"], v.pos) for m in seers))
            last, self.never_last = self.never_last, seen
            if last is not None and seen[0] <= last[0] and seen[1] >= last[1] and not self.into_sight(v, shy):
                why = None
        else:
            self.never_last = None
        why = why or self.spray_stop(st) or self.hold_reason(st) or self.front_stop(st)
        if why and why != self.pull_why:
            self.count("pull_holds")
            log(f"holding here: {why}")
        self.pull_why = why
        return why

    def next_tile(self, v) -> tuple | None:
        """The walk's next route tile from where we stand (Mover.route), (x, y); None: no walk, off its route, at its end,
        or no map."""
        route = getattr(self.h.mover, "route", None)
        if not route or v.walk is None:
            return None
        try:
            return route[route.index(tuple(v.pos[:2])) + 1]
        except (ValueError, IndexError):
            return None

    def into_sight(self, v, shy: list[dict]) -> bool:
        """WAY_OUT: the walk's next tile is still in the first sight of one of these idle shy monsters (shy_first here) and
        no farther from it than this one. Not one back_off found no tile from within KEEP_OFF_S."""
        nxt = self.next_tile(v) if WAY_OUT and shy else None
        if nxt is None:
            return False
        now = time.monotonic()
        held = {m["serial"] for m in shy if now - self.no_back.get(m["serial"], -1e9) > KEEP_OFF_S}
        return any(m["serial"] in held and cheb(m["pos"], nxt) <= cheb(m["pos"], v.pos) for m in self.shy_first(v, nxt))

    def shot_ahead(self, st, v, nxt) -> str | None:
        """SHOT_STOP, nothing holding us here: why the walk stops on this tile, the last out of what an awake monster
        throws: `nxt`, its next one, is in the shot of an awake shy one (shy_threats) that doesn't reach this one, or in
        the reach round another player's fight (their_fights), this one isn't. For SHOT_STOP_S, THEIRS_STOP_S from the
        first such stop at that monster with no kill between."""
        if nxt is None:
            return None
        kills, now = self.kills(), time.monotonic()
        ahead = [(m["serial"], f"an awake {m['kind']}", SHOT_STOP_S) for m in self.shy_threats(st, v)
                 if self.faced.get(m["serial"]) != kills and shot_sees(v, m, nxt) and not shot_sees(v, m, v.pos)]
        ahead += [(s, f"an awake {kind} on {who}", THEIRS_STOP_S) for s, kind, who, zone in self.their_fights(st)
                  if self.zone_depth(zone, nxt) and not self.zone_depth(zone, v.pos)]
        for s, what, wait in ahead:
            first, last, k = self.shot_stops.get(s, (now, now, kills))
            if k != kills or now - last > KEEP_OFF_S:
                first = now
            self.shot_stops[s] = (first, now, kills)
            if now - first < wait:
                self.shot_held = (tuple(v.pos[:2]), nxt)
                return f"{what} a step on would see us"
        return None

    def shot_hold_on(self, st, held) -> str | None:
        """shot_ahead's stop of a fought leg's walk (`held`, its shot_held) still holds us on that tile: why, with no walk
        planned again to find it out; else None."""
        if held is None or tuple(self.h.pos(st)[:2]) != held[0]:
            return None
        return self.shot_ahead(st, self.view(st), held[1])

    def leg_round(self, st):
        """LEG_ROUND: the tiles in the first sight (its range + 1, as first_on_us) of each idle shy monster kept off
        (kept_off), but one the leg goes on past (faced), among the Mover's `avoid` for a fought leg's next walk. One out of
        view keeps its tiles till KEEP_OFF_S is over; one awake or dead has none. No leg: none."""
        mv, now, kills = self.h.mover, time.monotonic(), self.kills()
        kept = {s for s, t in self.kept_off.items() if t > now and s not in self.h.dead and self.faced.get(s) != kills} \
            if LEG_ROUND and self.leg is not None else set()
        if kept:
            v = self.view(st)
            for m in v.mobs:
                s, at = m["serial"], tuple(m["pos"][:2])
                if s not in kept:
                    continue
                if m["war"]:
                    kept.discard(s)
                elif v.walk is not None and self.leg_seen.get(s, (None,))[0] != at:
                    r = m["r"] + 1
                    self.leg_seen[s] = (at, {(x, y) for x in range(at[0] - r, at[0] + r + 1)
                                             for y in range(at[1] - r, at[1] + r + 1) if v.sees(m, (x, y), r)})
        self.leg_seen = {s: seen for s, seen in self.leg_seen.items() if s in kept}
        if self.leg_seen:
            mv.avoid["leg_kept"] = set().union(*(tiles for _, tiles in self.leg_seen.values()))
        else:
            mv.avoid.pop("leg_kept", None)

    def shy_ahead(self, v) -> list[dict]:
        """Idle shy monsters (shy_first) the step-in doesn't take (not step_kind: its hit on the pet it takes reaches
        round that pet, the hierarch's channel) whose first sight the walk's next route tile (Mover.route) steps into,
        this one out of it (AHEAD_STOP): the walk stops here, and each is kept off (kept_off: the crawl's waypoints and
        the routes keep out of its sight, Crawl.kept_tiles) for KEEP_OFF_S. The step-in's kinds keep their stop in
        its sight (back_off steps in and back behind the pets from there; stopped before it, nothing took them up and
        the walk stood there: the simulator's Ossuary 2026-12-16, ~1,000 stops a run at lich magi, pyromancers and rag
        witches). Not in a fought leg (`leg`: back_off's pass by it), and not after AHEAD_REPEAT stops for one with no
        kill between (no other way on: into its sight, back_off as before)."""
        nxt = self.next_tile(v) if AHEAD_STOP and self.leg is None else None
        if nxt is None:
            return []
        kills, now = self.kills(), time.monotonic()
        out = []
        for m in self.shy_first(v, nxt):
            if self.step_kind(m["kind"]):
                continue
            n, k, t = self.ahead_n.get(m["serial"], (0, kills, -1e9))
            if k != kills:
                n, t = 0, -1e9
            if n >= AHEAD_REPEAT:
                continue
            if now - t >= AHEAD_COUNT_S:
                n, t = n + 1, now
            self.ahead_n[m["serial"]] = (n, kills, t)
            self.kept_off[m["serial"]] = now + KEEP_OFF_S
            out.append(m)
        return out

    def ahead_through(self, monsters):
        """No way on round these idle shy monsters' sight [(serial, kind)] (crawl.Crawl.tick): shy_ahead stops no walk
        before them until our next kill (AHEAD_REPEAT reached)."""
        kills = self.kills()
        for s, _ in monsters:
            self.ahead_n[s] = (AHEAD_REPEAT, kills, time.monotonic())

    def hold_reason(self, st) -> str | None:
        """--hold-first-sight, nothing fighting: an idle monster that sees us within its aggro range (AGGRO_R
        13, the user's "12 or 13"); hold up to HOLD_S and let it come (Logan at the nightstalker room's north
        edge, 20261013_204518: the wolves and the stalker came 5-10 s after first sight, the knight only when he
        moved on); pull_spot picks where to stand for it. A monster held for that long without coming is
        passed over. Live 20261015_210709 21:34:05-15 a shadowguard 14 tiles off (a tile beyond the aggro range,
        the old margin) held the patrol 10 s and never woke (the user: "I'm pretty sure aggro range smaller
        than 14 tiles"). Only one that sees us past the walls too (a Wall-flagged static blocks: aggro.View.wakes
        strict) and within HOLD_R (user 2026-10-17: "Logan is waiting for mobs that can't see him through walls
        to 'come on'"; live 16:12 run, 17 holds: 11 of the 13 within 10 tiles woke in 0.5-3.5 s, two not found in
        the replay; a shadow minion 12 tiles off behind a Wall-only piece and two at 13 never did; the Wall rule
        would also have passed over the 16:38:21 shadowguard, which woke in 0.7 s). An awake sprayer within HOLD_R
        that fights no one else holds us the same (spray_tiles: neither pacified nor provoked): it comes on at what it
        fights, facing it, so an advance walks down its cone. Live 2026-10-28 22:04:44-48 (capture 20261028_182147) the
        hold for an ocean bedrock ended as it woke at 9-10 tiles, the patrol walked on into its cone, stopped at the
        pull range ("a target in reach"), the stand-off stepped back out of it, round again, and its wave came, -42.
        Any awake one coming at us within HOLD_R the same (coming, COMING_HOLD): live 2026-12-16 21:07:45 the hold for
        an idle white wyrm ended as it woke 10 off and the patrol walked on toward it."""
        v = self.view(st)
        if not self.a.hold_first_sight or v.engaged():
            return None
        now = time.monotonic()
        seen = []
        for m in v.wakes(v.pos, margin=0, strict=True):
            if m["shy"]:
                continue                  # it shoots from where it stands, it doesn't come on (back_off)
            if FAR_HIT_KEEP and m["kind"] in FAR_HITS:
                continue                  # it hits from range as it comes: the pets first (front, patrol_pull) or on
            if cheb(m["pos"], v.pos) <= HOLD_R and self.hold_until.setdefault(m["serial"], now + HOLD_S) > now:
                what = m["kind"] or f"an unnamed monster 0x{m['serial']:08X}"   # no name packet yet (live 2026-10-31 13:38)
                seen.append((cheb(m["pos"], v.pos), f"{what} in sight at {cheb(m['pos'], v.pos)} tiles"))
        for s, mob, kind, _ in self.sprayers(st):
            d = cheb((mob["x"], mob["y"]), v.pos)
            if d <= HOLD_R and self.elsewhere(st, mob, s) is None and self.hold_until.setdefault(s, now + HOLD_S) > now:
                seen.append((d, f"an awake {kind} at {d} tiles, out of its spray cone"))
        if COMING_HOLD:
            mobiles = st["world"]["mobiles"]
            for m in v.mobs:
                d = cheb(m["pos"], v.pos)
                if m["war"] and d <= HOLD_R and (mob := mobiles.get(f"0x{m['serial']:08X}")) is not None \
                        and not (FAR_HIT_KEEP and m["kind"] in FAR_HITS) and self.coming(st, m["serial"], mob, war=True):
                    seen.append((d, f"an awake {m['kind'] or 'monster'} coming on at {d} tiles"))
        if not seen:
            return None
        return f"{min(seen)[1]}: letting it come"

    def coming(self, st, serial: int, mob: dict, war: bool | None = None) -> bool:
        """`mob` (`serial`) is awake and coming at us (COMING_HOLD): in war mode (`war`, else its flag), not a shy one
        (aggro.shy: it shoots from where it stands), fighting no one else (elsewhere), and it has stepped nearer us
        within the last HOLD_S (by its own steps: ours toward it don't count; its first sight awake does). Whether it
        is on us or the pets is the caller's."""
        if not COMING_HOLD or mob.get("x") is None:
            return False
        flags = mob.get("flags") or 0
        if not (war if war is not None else flags & aggro.WAR):
            return False
        if aggro.shy(type_key((st["world"].get("labels") or {}).get(f"0x{serial:08X}") or mob.get("name"))) \
                or self.elsewhere(st, {**mob, "flags": flags | aggro.WAR}, serial) is not None:
            return False
        tile, now, me = (mob["x"], mob["y"]), time.monotonic(), self.h.pos(st)[:2]
        last = self.coming_t.get(serial)
        if last is None:
            self.coming_t[serial] = last = (tile, now)
        elif last[0] != tile:
            self.coming_t[serial] = last = (tile, now if cheb(tile, me) < cheb(last[0], me) else last[1])
        return now - last[1] < HOLD_S

    def shy_first(self, v, tile) -> list[dict]:
        """Idle corpse purgers and blightmares (aggro.shy) that would see us on `tile` before a pet (first_on_us), but
        not one a fought leg goes on past (faced: back_off) since our last kill."""
        kills = self.kills()
        return [m for m in v.first_on_us(tile, margin=1) if m["shy"] and self.faced.get(m["serial"]) != kills]

    def kills(self) -> int:
        """The run's kills so far (HuntLoop.totals)."""
        return (getattr(self.h, "totals", None) or {}).get("kills", 0)

    def back_off(self, st) -> bool:
        """An idle corpse purger or blightmare (aggro.shy) would see us before a pet (aggro.View.first_on_us): its first
        sight puts its aggro on us and its barrage or spells reach us wherever the pets stand, so step (up to
        PULL_STEPS, at most every BACK_OFF_S from one, back_due) to a tile out of its sight, else farther from it, keeping the
        pets within --vet-range: the guarding pets trail us, so it meets them first. User 2026-10-17: "We're frequently
        getting diseased by the corpse purgers"; all 4 purger diseases that day came right after "holding here: corpse
        purger in sight at 10 tiles: letting it come" (live 23:14:08-12: it woke at 9 with Logan the nearest of us,
        barraged him -23, -26 with "You have contracted a foul disease!", the gravebug beside it). It isn't held for
        (hold_reason: it doesn't come on), an advance stops on a step into its sight before the pets (pull_check), and
        once backed off from, the patrol doesn't seek it for KEEP_OFF_S (crawl.Crawl.seek); live 2026-10-18
        12:05:09-25 back off, then the patrol or an approach on into its sight, "letting it come", back off, four
        times, then its barrage. In a fought leg (`leg`: it must arrive) the BACK_OFF_REPEAT + 1st from one with no kill
        since the first is the pass by it (pass_by), else on past it, the pets on guard (faced, until a kill or the leg's
        end): live 2026-10-29 18:13:23-18:14:28 the oxygen leg's route to the stairs up ran into a soulcatcher's sight,
        back off, the route again, 18 times in 63 s, its 'All Patrol' refused ("cannot be seen"), 470 -> 560 s under
        water. Not on the hunt level, where the crawl's patrol repeats them too (18:09:06-43, 13 at a drowned mariner on
        the way to a frenzyfin): the simulator's level 2 had more deaths and pet deaths with it there (docs/SIM.md "Tidal
        Tomb: the oxygen leg's back-off loop"). Since 2026-10-29 the step-in comes first (step_back: STEP_IN); this is its
        fallback where no step-back tile is (STEP_IN_FALLBACK). True when we stepped."""
        h, now = self.h, time.monotonic()
        if STEP_IN and self.step_back(st):
            return True
        if self.passing is not None and self.pass_by(st):
            return True                   # the pass by it under way: the pets closing up, or the walk to its onset
        if not BACK_OFF_EACH and now - self.back_off_t < BACK_OFF_S:
            return False
        v = self.view(st)
        first = self.shy_first(v, v.pos)
        due = [m for m in first if self.back_due(m["serial"], now)]
        if v.walk is None or not due:
            return False
        if STEP_IN and len(first) == 1 and not v.sees(first[0], v.pos, first[0]["r"]) \
                and self.step_in(st, first[0]["serial"]):
            return True                   # at its range's edge (the walk's stop): up into it and back behind the pets
        if STEP_IN and not STEP_IN_FALLBACK:
            return False
        m = min(due, key=lambda m: cheb(m["pos"], v.pos))
        kills = self.kills()
        n, k, t1, t2 = self.backed.get(m["serial"], (0, kills, now, now))
        if k != kills or now - t2 > KEEP_OFF_S:
            n, t1 = (0 if k != kills else n), now      # a kill, or not held by it for a while: the hold's clock anew
        held = self.leg is None and now - t1 >= BACK_OFF_HOLD_S
        if (self.leg is not None and n >= BACK_OFF_REPEAT) or held:
            if not PASS or held:
                return self.pass_fail(m, f"held {now - t1:.0f} s on the hunt level" if held else "tamer.PASS off")
            if self.passing is None or self.passing["serial"] != m["serial"]:
                self.passing = {"serial": m["serial"], "kills": kills, "rounds": 0, "t": now}
                if self.pass_by(st):
                    return True
            if self.passing is None:
                return False              # faced (pass_by): on past it
            # its clock on us and no pass from here: back off once more, the pass planned from there
        self.back_off_t = now
        self.kept_off.update((m["serial"], now + KEEP_OFF_S) for m in first)
        here = cheb(m["pos"], v.pos)
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 1]
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        # with --patrol-pull, out of its sight but near enough to send the pets at it from there (patrol_spot: a spot
        # within PATROL_MAX_R of us and PATROL_SPOT_R of it). Live 2026-10-25 15:57:40 the farthest tile out of its
        # sight, 14 off, left no spot in reach, and the crawl walked away (30 of 38 such back-offs 10-22..25: no patrol)
        spots = self.patrol_spots(v, m) if getattr(self.a, "patrol_pull", False) and self.patrol is None \
            and self.patrol_failed.get(m["serial"], 0) <= now else None
        best, best_k = None, None
        for t, k in self.tiles_within(v, PULL_STEPS).items():
            if k == 0 or t[:2] in zone or t[:2] in fire or v.never_near(t) \
                    or any(cheb(t, p) > self.a.vet_range for p in keep):
                continue
            seen, d = v.sees(m, t, m["r"] + 1, strict=True), cheb(m["pos"], t)
            if seen and d <= here:
                continue
            no_spot = spots is not None and not seen and self.patrol_spot(v, m, t, spots) is None
            key = (seen, no_spot, -d, v.stand_score(t), k)
            if best_k is None or key < best_k:
                best, best_k = t, key
        self.back_offs.update((o["serial"], (now, best is not None and not v.sees(o, best, o["r"] + 1))) for o in first)
        if best is None:
            self.no_back[m["serial"]] = now
            return False
        self.no_back.pop(m["serial"], None)
        label = "back behind the pets"
        h.doing("hold", f"Stepping back to {best[0]},{best[1]}: the pets first in the {m['kind']}'s sight", best[:2])
        self.count("back_offs")
        self.backed[m["serial"]] = (n + 1, kills, t1, now)
        log(f"{m['kind']} 0x{m['serial']:08X} would see us before the pets at {here} tiles (ranged: its first sight "
            f"takes us); back to {best[:2]}" + (" out of its sight" if not best_k[0] else "")
            + (", in reach to send the pets at it" if spots is not None and not best_k[0] and not best_k[1] else ""))
        t0 = time.monotonic()
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * PULL_STEPS, max_route=2 * PULL_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"back off: {e}")
        self.count("back_off_ds", round((time.monotonic() - t0) * 10))    # tenths of a second walking back
        return True

    def back_due(self, serial: int, now: float) -> bool:
        """BACK_OFF_EACH: a back-off from this monster may go out: none within BACK_OFF_S, or the last ended out of its
        sight (it sees us anew)."""
        t, out = self.back_offs.get(serial, (-1e9, False))
        return not BACK_OFF_EACH or out or now - t >= BACK_OFF_S

    # ------------------------------------------------------------ the step-in (STEP_IN)
    def step_kind(self, kind: str) -> bool:
        """A shy monster the step-in may wake onto the pets: its hit on a pet reaches no farther round it than
        STEP_IN_AREA_MAX (TARGET_AREA's keep, AREA_R); the others keep the patrol."""
        return max(pet_keep(kind), self.area_r.get(kind, 0)) <= STEP_IN_AREA_MAX

    def step_ready(self, st, v, m, say_guard: bool = False) -> str | None:
        """Why no step-in at idle shy monster `m` now, else None: its kind (step_kind), something fighting or on us,
        a pet dead, out of view or past --vet-range, the pets not on guard ('All Patrol' or 'All Kill' out, or
        guard_needed: with `say_guard`, before the walk up, 'All Guard Me' then), STEP_IN_TRIES at it since our last
        kill."""
        if not self.step_kind(m["kind"]):
            return "its area hit reaches round the pets: the patrol's"
        if v.engaged() or self.h.attackers(st):
            return "something is fighting"
        if self.patrol is not None or self.kill_order is not None:
            return "the pets are not on guard"
        pets = [p for p in self.pets(st) if not p["dead"]]
        if len(pets) < len(self.roster) or any(p["dist"] > self.a.vet_range for p in pets):
            return "a pet is not with us"
        kills = self.kills()
        n, k = self.stepped.get(m["serial"], (0, kills))
        if k == kills and n >= STEP_IN_TRIES:
            return f"{n} step-ins at it with no kill"
        if self.guard_needed and not (say_guard and self.guard()):
            return "the pets are not on guard"
        return None

    def step_plan(self, st, v, m, origin, pets, steps: int, facing: int | None = -1, allow=frozenset()):
        """The step-back tile for idle shy monster `m` from `origin` ((x, y, z)): (tile, path, pet name, gap; None out of
        its sight), or None. `path`: the tiles from `origin` to it (pathfind.Walk.can_walk, tiles_within), its steps and
        its turns within `steps` (a step in a new direction only turns us: RunUO Mobile.Move; `facing` our direction at
        `origin`, -1 unknown: the first step counts a turn, None: no turn). The pets (`pets`: [(name, (x, y))] where they
        stand as we leave `origin`) on guard follow us a step for each of ours while more than a tile off (follow), then
        close to within a tile (trail). A tile qualifies with a pet in its aggro range and sight there (its wake goes
        on: the simulator holds it while one of us stays in its range and sight, so at every step on the way too) and
        Logan out of its sight within STEP_IN_SIGHT, or STEP_IN_GAP farther from it than that pet (Euclidean). Not into
        an area hit's zone (charge_zone), fire, a --never-aggro monster's sight, or another idle monster's range and
        sight (but those whose serials are in `allow`: the walks' lead, HuntLoop.lead_pets, from a tile they see already).
        Out of its sight first, then the fewest steps and turns, then the widest gap."""
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        mx, my = m["pos"][:2]
        parents = {}
        best, best_k = None, None
        for t, k in self.tiles_within(v, steps, origin, parents).items():
            if t[:2] in zone or t[:2] in fire or v.never_near(t) \
                    or any(o["serial"] != m["serial"] and o["serial"] not in allow for o in v.wakes(t, margin=0)):
                continue
            path = route(parents, t)
            cost = k + turns(origin, path, facing)
            if cost > steps:
                continue
            held, at = True, [p for _, p in pets]
            for u in path:
                at = follow(at, u)
                if not v.sees(m, u, m["r"]) and not any(v.sees(m, q, m["r"] - STEP_IN_PET_MARGIN) for q in at):
                    held = False
                    break
            if not held:
                continue
            dl = aggro.eucl((mx, my), t)
            seen = dl <= STEP_IN_SIGHT and v.sees(m, t, STEP_IN_SIGHT)
            for (name, _), p in zip(pets, at):
                q = trail(p, t)
                if not v.sees(m, q, m["r"] - STEP_IN_PET_MARGIN):
                    continue
                gap = dl - aggro.eucl((mx, my), q)
                if seen and gap < STEP_IN_GAP:
                    continue
                key = (seen, cost, -gap)
                if best_k is None or key < best_k:
                    best, best_k = (t, path, name, gap if seen else None), key
        return best

    def pass_plan(self, st, v, m, pets, live: bool, steps: int = PASS_WALK, face: int = -1, allow=frozenset(),
                  comes: bool = False, pack: float | None = None):
        """The pass's walk by idle shy monster `m` (pass_by) from where we stand, the pets (`pets`: [(name, (x, y))])
        followed step by step (follow) and closing up at its end (trail): (tile, path, pet name, gap or None out of its
        sight, onset), or None. Up to PASS_WALK steps and turns (turns, tiles_within; not into an area hit's zone, fire,
        a --never-aggro monster's sight or another idle monster's range and sight). Its clock runs while one of us is in
        its range and sight (`live`: now, from our last step), stops when none is (the simulator's World._think); from
        each onset Logan's steps in its sight within STEP_IN_SIGHT with no pet in it STEP_IN_GAP nearer (exposed) end
        within the step-in's budget (step_budget). The end: a pet in its range and sight within STEP_IN_PET_MARGIN, Logan
        not exposed. `onset`: the path's index of the onset its end's clock runs from (0: now or the first step).
        Out of its sight first, then the fewest steps and turns, then the widest gap.
        The front's walk (front) is the same plan at a monster that comes on (`comes`): up to `steps`, our facing `face`
        known (a first step that way costs no turn), other idle monsters that see us here already (`allow`, serials) no
        bar, nor (`pack`, a weight: the pull budget left for them) the others that come on and see the walk, each with
        a pet as near as us in its range and sight at the end (a pack wakes on the pets together: 4 shade wolves 2
        tiles apart, no walk at any one of them otherwise); its budget the type's own wake floor (step_budget `kind`);
        exposed there within its aggro range plus
        FRONT_SIGHT_MARGIN with no pet in its range and sight STEP_IN_GAP nearer and as near by tiles (it takes the
        nearest of us in its range: the simulator's Chebyshev, a pet on a tie)."""
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        mp, r = m["pos"], m["r"]
        far = r + FRONT_SIGHT_MARGIN if comes else STEP_IN_SIGHT
        wakes_c = {}

        def others(t) -> list:
            # the other idle monsters that would wake to us on `t`, less those that see us here already
            if t not in wakes_c:
                wakes_c[t] = [o for o in v.wakes(t, margin=0) if o["serial"] != m["serial"] and o["serial"] not in allow]
            return wakes_c[t]

        def packed(o) -> bool:
            return pack is not None and not o["shy"] and not o["never"]
        # the front's (`comes`) not into an idle shy monster's range and sight either, though it sees us here already
        # (`allow`) and a pet is nearer it now: the pets go to the monster the front is for and leave us its nearest.
        # Simulator 2026-12-12, test_blightmare_first_sight seed 7: "front at the tormented soul ...: 2 steps to (5245,
        # 677), out of its sight, GraveRobber in it", 8 off an idle blightmare in its sight; the pets went to the soul and
        # the blightmare woke on Logan 4 s later
        shy = [o for o in v.mobs if comes and o["shy"] and not o["war"] and o["serial"] != m["serial"]] if comes else []
        ok = {t for t in self.tiles_within(v, steps)
              if not (t[:2] in zone or t[:2] in fire or v.never_near(t) or (comes and v.stealth_closed(t[:2]))
                      or any(not packed(o) for o in others(t)) or any(v.sees(o, t, o["r"] + 1) for o in shy))}

        def pack_ok(path, fin) -> bool:
            # those of the pack the walk wakes: within the budget, and at its end none has us nearer than every pet
            woken = {o["serial"]: o for t in path for o in others(t)}
            if not woken:
                return True
            if sum(o["weight"] for o in woken.values()) > pack + 1e-6:
                return False
            n = path[-1]
            return not any(v.sees(o, n, o["r"] + FRONT_SIGHT_MARGIN)
                           and not any(cheb(o["pos"], q) <= cheb(o["pos"], n) and v.sees(o, q, o["r"]) for q in fin)
                           for o in woken.values())
        seen_c = {}

        def sees(t, rr):
            key = (t[0], t[1], rr)
            if key not in seen_c:
                seen_c[key] = v.sees(m, t, rr)
            return seen_c[key]

        def on(t, at):
            return sees(t, r) or any(sees(q, r) for q in at)

        def nearer(t, d, q):
            # pet tile `q` the nearer to it than `t` (`d` off): STEP_IN_GAP Euclidean, and for one that comes on in its
            # range and no farther by tiles
            return d - aggro.eucl(mp, q) >= STEP_IN_GAP and sees(q, r if comes else STEP_IN_SIGHT) \
                and (not comes or cheb(mp, q) <= cheb(mp, t))

        def exposed(t, at):
            d = aggro.eucl(mp, t)
            return (comes or d <= STEP_IN_SIGHT) and sees(t, far) and not any(nearer(t, d, q) for q in at)

        kind = m["kind"] if comes else None
        budget = self.step_budget(time.monotonic(), kind)
        at0 = tuple(p for _, p in pets)
        # a state: tile, the pets, the cost by which Logan's exposure ends (None: its clock stopped), our facing, the
        # cost so far (steps and turns), the onset's index, the path
        dl0 = self.step_budget(getattr(self.h.mover, "sent_at", None) or time.monotonic(), kind) if live else None
        frontier = [(v.pos, at0, dl0, face, 0, 0, [])]
        done = {}
        best, best_k = None, None
        for _ in range(steps):
            nxt = []
            for t, at, dl, face, c, on_i, path in frontier:
                for d in range(8):
                    n = v.walk.can_walk(t[0], t[1], t[2], d)
                    if n is None or n not in ok:
                        continue
                    nc = c + 1 + (d != face)
                    if nc > steps:
                        continue
                    nat = tuple(follow(list(at), n))
                    ndl, non = dl, on_i
                    if not on(n, nat):
                        ndl = None
                    elif dl is None:
                        ndl, non = nc + budget, len(path)
                    exp = exposed(n, nat)
                    if exp and ndl is not None and nc > ndl:
                        continue
                    key = (n, nat, None if ndl is None else ndl - nc, d)
                    if done.get(key, steps + 1) <= nc:
                        continue
                    done[key] = nc
                    np = path + [n]
                    nxt.append((n, nat, ndl, d, nc, non, np))
                    if exp and ndl is not None:
                        continue
                    fin = [trail(o, n) for o in nat]          # the pets closed up while we hold there
                    if exposed(n, fin) or (pack is not None and not pack_ok(np, fin)):
                        continue
                    dl_n = aggro.eucl(mp, n)
                    seen = (comes or dl_n <= STEP_IN_SIGHT) and sees(n, far)
                    for (name, _), q in zip(pets, fin):
                        if not sees(q, r - STEP_IN_PET_MARGIN):
                            continue
                        gap = dl_n - aggro.eucl(mp, q)
                        if seen and not nearer(n, dl_n, q):
                            continue
                        k = (seen, nc, -gap)
                        if best_k is None or k < best_k:
                            # its clock off on the way's end: it starts as the pets close up, Logan out of it: all of
                            # the walk goes at once
                            best, best_k = (n, np, name, gap if seen else None, non if ndl is not None else 0), k
            frontier = nxt
        return best

    def pass_by(self, st) -> bool:
        """A fought leg's pass by the idle shy monster in `passing` (back_off: BACK_OFF_REPEAT back-offs from it with no
        kill), instead of the walk on past it with the pets trailing (live they trail 1-2 tiles: test_walk_in_fought's
        mariner woke with Logan 1 tile off it, both pets 1.4). step_ready, then the pets let close up within a tile of
        us while its clock is off (PASS_SETTLE_S at most), then the walk (pass_plan): its steps before the onset walked
        first and planned again from there (PASS_ROUNDS), else the whole of it and the hold there (step_go,
        step_in_watch). No walk: with its clock on us, False with the pass kept (back_off backs off once more), else on
        past it (faced). True when it stepped or held."""
        p, h, now = self.passing, self.h, time.monotonic()
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == p["serial"]), None)
        if m is None or m["war"] or self.leg is None or v.walk is None or self.kills() != p["kills"] \
                or self.stepin is not None:
            self.passing = None
            return False
        if (why := self.step_ready(st, v, m, say_guard=True)) is not None:
            return self.pass_fail(m, why)
        pets = [(q["name"], (q["x"], q["y"])) for q in self.pets(st) if not q["dead"]]
        live = v.sees(m, v.pos, m["r"]) or any(v.sees(m, q, m["r"]) for _, q in pets)
        if not live and any(cheb(q, v.pos) > 1 for _, q in pets) and now - p["t"] < PASS_SETTLE_S:
            h.doing("hold", f"Letting the pets close up before the pass by the {m['kind']}", v.pos[:2], m["serial"])
            time.sleep(0.2)
            return True
        plan = self.pass_plan(st, v, m, pets, live)
        if plan is None:
            if live and p["rounds"] < PASS_ROUNDS:
                p["rounds"] += 1
                log(f"no pass by the {m['kind']} 0x{m['serial']:08X} with its clock on us: back off, the pass from "
                    f"there")
                return False
            return self.pass_fail(m, f"no walk by it within {PASS_WALK} steps")
        tile, path, pet, gap, on = plan
        if on > 0 and p["rounds"] < PASS_ROUNDS:
            p["rounds"] += 1
            log(f"pass by the {m['kind']} 0x{m['serial']:08X}: {on} steps to {path[on - 1][:2]} before its range and "
                f"sight, the pets to close up there")
            h.doing("hold", f"Walking up to the {m['kind']}'s range, the pets to close up", path[on - 1][:2], m["serial"])
            self.step_tiles(path[:on], m["serial"])
            p["t"] = time.monotonic()
            return True
        self.passing = None
        self.step_go(m, (tile, path, pet, gap), cheb(m["pos"], v.pos),
                     lead=f"{len(path)} steps to {tile[:2]}, its onset at step {on + 1}")
        return True

    def pass_fail(self, m, why: str) -> bool:
        """No pass by `m` (pass_by): on past it, the pets on guard (faced; shy_first and step_back skip it until the next
        kill or the leg's end). False."""
        self.passing = None
        self.faced[m["serial"]] = self.kills()
        self.count("faced")
        n = self.backed.get(m["serial"], (0, 0))[0]
        log(f"{self.leg or 'crawl'}: backed off from the {m['kind']} 0x{m['serial']:08X} {n} times with no kill and no "
            f"pass by it ({why}); going on past it with the pets on guard")
        return False

    def step_budget(self, since: float, kind: str | None = None) -> int:
        """Steps (and turns) we may take after the onset at `since` (monotonic) before the monster can wake:
        WAKE_FLOOR_S (`kind`: that type's own floor where its dungeon's is measured, aggro.wake_floor) less
        STEP_IN_MARGIN_S and the time since, at STEP_IN_STEP_S each."""
        floor = max(WAKE_FLOOR_S, aggro.wake_floor(kind) or 0.0) if kind else WAKE_FLOOR_S
        return max(0, int((floor - STEP_IN_MARGIN_S - (time.monotonic() - since)) / STEP_IN_STEP_S + 1e-9))

    # ------------------------------------------------------------ the pets in front (FRONT)
    def front_out(self, m) -> bool:
        """FRONT_TRIES walks in and back at `m` with no kill since the first: no more (the walk on, the hold as before)."""
        n, k = self.fronted.get(m["serial"], (0, -1))
        return k == self.kills() and n >= FRONT_TRIES

    def front_stop(self, st) -> str | None:
        """A walk's stop (pull_check) a step before an idle monster that comes on (not shy: back_off's) would have us
        in its range and sight with no pet as near: the walk's next route tile (Mover.route) is in it, this one isn't,
        and the pets a step behind us (follow) wouldn't be in it nearer. -> "... ahead ...: the pets first", the monster
        kept for front, which plans the walk in and back from here, before its clock starts. Nothing fighting, and every
        pet alive in view within --vet-range, as front needs: else front never walks and the stop comes back on each
        retry of the walk (simulator 2026-12-12, test_ossuary_hunt seed 1: the pets 7-9 off, "holding here: sand muck
        ahead at 8 tiles: the pets first" and "to the moongate: route 51 steps" ~4,000 times each, the leave timed out)."""
        if not FRONT or self.stepin is not None or self.patrol is not None or self.kill_order is not None \
                or getattr(self.a, "winterlands", None):
            return None       # --winterlands: no stop, the pets are sent at it ('All Kill' at once, fight)
        route = getattr(self.h.mover, "route", None)
        v = self.view(st)
        if not route or v.walk is None or self.our_fight(st, v) or self.h.attackers(st):
            return None
        live = [p for p in self.pets(st) if not p["dead"]]
        if len(live) < len(self.roster) or any(p["dist"] > self.a.vet_range for p in live):
            return None
        here = tuple(v.pos[:2])
        try:
            nxt = route[route.index(here) + 1]
        except (ValueError, IndexError):
            return None
        pets = follow(list(v.pets), nxt)
        near = {m["serial"] for m in v.wakes(nxt, margin=0)}
        for m in sorted(v.wakes(nxt, margin=1), key=lambda m: cheb(m["pos"], nxt)):
            d = cheb(m["pos"], nxt)
            # one whose hit on the pet it takes reaches past STEP_IN_AREA_MAX round it (front's `area`) a tile sooner:
            # its 'All Patrol' (patrol_pull) wants us out of its range + 1
            r = m["r"] + (1 if FRONT_AREA and pet_keep(m["kind"]) > STEP_IN_AREA_MAX else 0)
            if (r == m["r"] and m["serial"] not in near) or m["shy"] or self.front_out(m) or v.sees(m, v.pos, r) \
                    or any(cheb(m["pos"], p) < d and v.sees(m, p, r) for p in pets):
                continue
            self.front_for = (m["serial"], time.monotonic())
            return f"{m['kind'] or 'a monster'} ahead at {d} tiles: the pets first"
        return None

    def front(self, st) -> bool:
        """The pets first in the eyes of an idle monster that comes on (user 2026-11-11: "He frequently stands between
        the pets and a mob when it aggros so he takes damage, when he should instead be positioning the pets between
        him and the mob so that when it aggros 2s after seeing us, it attacks the pets and not him"). The simulator,
        Tidal Tomb level 2, 144 runs: 1,994 of 9,804 wakes took Logan first; in 1,184 of them no pet was in the
        monster's sight (he stopped on the first tile it sees, "letting it come", the pets a tile behind and out of
        it), in 651 he was the nearer (docs/NOTES.md "Tidal Tomb level 2: the pets first at every wake"). With nothing
        fighting and the pets with us on guard: the monster front_stop stopped the walk for (its clock not yet on), or
        one that has us in its range and sight now with no pet nearer (its clock on from our last step). pass_plan's
        walk (`comes`): in until the pets trailing us are in its range and sight, then back past them, our steps in its
        eyes within its wake's floor (step_budget). Before its onset the pets are let close up first (FRONT_SETTLE_S).
        Then the walk, and step_in_watch's hold on its end tile till it has taken a pet. No walk at it alone: the
        same with the others of its pack let see the walk, inside --pull-budget (FRONT_PACK); else 'All Patrol' at it
        (patrol_pull), or out of its eyes first when its clock is on us (duck: FRONT_PATROL); FRONT_TRIES at one with
        no kill since, then the hold as before (hold_reason, pull_spot). True when we stepped or waited."""
        if not FRONT or self.stepin is not None or self.passing is not None or getattr(self.a, "winterlands", None):
            return False      # --winterlands: the pets are sent at it at once (fight's 'All Kill'), no step-in
        h, now = self.h, time.monotonic()
        v = self.view(st)
        if v.walk is None or self.our_fight(st, v) or h.attackers(st) or self.patrol is not None \
                or self.kill_order is not None:
            return False
        pets = [p for p in self.pets(st) if not p["dead"]]
        if len(pets) < len(self.roster) or any(p["dist"] > self.a.vet_range for p in pets):
            return False
        seen = [m for m in v.first_on_us(v.pos, margin=0) if not m["shy"] and not self.front_out(m)]
        ahead, self.front_for = self.front_for, None
        m, live = (min(seen, key=lambda m: cheb(m["pos"], v.pos)), True) if seen else (None, False)
        if m is None and ahead is not None and now - ahead[1] <= FRONT_AHEAD_S:
            m = next((o for o in v.mobs if o["serial"] == ahead[0] and not o["war"] and not self.front_out(o)), None)
        if m is None:
            return False
        name = f"the {m['kind']} 0x{m['serial']:08X}"
        if not live:
            if self.guard_needed and self.guard():
                self.front_for = (m["serial"], time.monotonic())
                return True               # 'All Guard Me' first: the pets fight what takes them
            since = self.front_wait.setdefault(m["serial"], now)
            if any(p["dist"] > 1 for p in pets) and now - since < FRONT_SETTLE_S:
                h.doing("hold", f"Letting the pets close up before the {m['kind']}", v.pos[:2], m["serial"])
                self.front_for = (m["serial"], now)
                time.sleep(0.2)
                return True
        self.front_wait.pop(m["serial"], None)
        kills = self.kills()
        n, k = self.fronted.get(m["serial"], (0, kills))
        self.fronted[m["serial"]] = ((n if k == kills else 0) + 1, kills)
        pos = st["movement"]["pos"]
        face = pos[3] & 7 if len(pos) > 3 and pos[3] is not None else -1
        allow = frozenset(o["serial"] for o in v.wakes(v.pos, margin=0))
        at = [(p["name"], (p["x"], p["y"])) for p in pets]
        # not at a monster whose hit on the pet it takes reaches past STEP_IN_AREA_MAX round that pet (TARGET_AREA's
        # keep): the walk ends with the pets a tile behind us, inside it (live 2026-12-15 21:26:18-24,
        # hunt-20261215-204214-a552: "front at the boiler ... 5 steps to (7917, 2243)", its first cast 1.3 s after it
        # woke on the pets beside him, -41); the pets go alone ('All Patrol', FRONT_PATROL)
        keep = pet_keep(m["kind"])
        area = FRONT_AREA and keep > STEP_IN_AREA_MAX
        plan = None if area else self.pass_plan(st, v, m, at, live, steps=FRONT_WALK, face=face, allow=allow,
                                                comes=True)
        packed = False
        if plan is None and FRONT_PACK and not area:
            # one of a pack: the others that come on may see the walk too, within the pull budget, the pets first in
            # each one's eyes at its end
            budget = self.a.pull_budget if self.a.pull_budget > 0 else 1e9
            plan = self.pass_plan(st, v, m, at, live, steps=FRONT_WALK, face=face, allow=allow, comes=True,
                                  pack=budget - m["weight"])
            packed = plan is not None
        if plan is None:
            self.count("front_area" if area else "front_none")
            log(f"no front at {name} at {m['pos'][:2]} ({'its clock on us' if live else 'ahead'}): "
                + (f"its wave runs {keep} down its line through the pet it takes" if area and m["kind"] in SPRAY_WAKE
                   else f"its hit lands up to {keep - 1} round the pet it takes" if area else
                   f"no walk within {FRONT_WALK} steps that leaves a pet the nearest in its range and sight"))
            if not FRONT_PATROL:
                return False
            # the pets sent to it instead ('All Patrol': patrol_pull's rules and spot); in its eyes already, out of
            # them first (duck's tile), its clock stopped
            if live:
                return self.duck(st, force=True)
            if self.patrol_pull(st, m["serial"], any_kind=True):
                self.count("front_patrols")
                return True
            # an area hitter's 'All Patrol' refused with us at the edge of its eyes (patrol_pull: its range + 1): a
            # tile farther out first, the patrol from there (simulator, Inferno level 2: "holding here: boiler in
            # sight at 10 tiles: letting it come", its first cast on the pets beside him)
            return area and self.duck(st, force=True, margin=1)
        tile, path, pet, gap, on = plan
        self.count("fronts_live" if live else "fronts_ahead")
        if packed:
            self.count("fronts_pack")
        log(f"front at {name} at {m['pos'][:2]} ({'its clock on us' if live else 'ahead'}, {cheb(m['pos'], v.pos)} off): "
            f"{len(path)} steps to {tile[:2]}"
            + (f", out of its sight, {pet} in it" if gap is None else f", {pet} nearer by {gap:.1f}")
            + (", the others that see the walk with a pet as near" if packed else ""))
        h.doing("hold", f"Stepping in and back to {tile[0]},{tile[1]}: {pet} first in the {m['kind']}'s sight",
                tile[:2], m["serial"])
        self.stepin = {"serial": m["serial"], "kind": m["kind"], "tile": tile[:2], "t": time.monotonic(), "pet": pet}
        self.step_tiles(path, None)
        return True

    def step_note(self, m, why: str):
        """Log why no step-in at `m` (step_back, step_in), once a change of reason; a missing step-back tile counted
        (step_in_none)."""
        if self.step_none.get(m["serial"]) != why:
            self.step_none[m["serial"]] = why
            log(f"no step-in at the {m['kind']} 0x{m['serial']:08X}: {why}")
            if why.startswith("no "):
                self.count("step_in_none")

    def step_back(self, st) -> bool:
        """We stand in an idle shy monster's range and sight with no pet a clear STEP_IN_GAP nearer it in its range and
        sight (the onset: our last step brought us in): its wake comes no sooner than WAKE_FLOOR_S after, onto the
        nearest of us in its sight. One such monster (two: none; aggro.View.overpull and the patrol take a pack),
        step_ready: the step-back tile (step_plan) within the steps left before it can wake (step_budget, from our
        last step), stepped to, then held (step_in_watch). True when we stepped (or stood: a tile with no step)."""
        if self.stepin is not None or getattr(self.a, "winterlands", None):
            return False
        v = self.view(st)
        if v.walk is None:
            return False
        kills = self.kills()
        seen = [m for m in v.first_on_us(v.pos, margin=0, gap=STEP_IN_GAP)
                if m["shy"] and self.faced.get(m["serial"]) != kills]
        if len(seen) != 1:
            return False
        m = seen[0]
        if (why := self.step_ready(st, v, m)) is not None:
            self.step_note(m, why)
            return False
        steps = self.step_budget(getattr(self.h.mover, "sent_at", None) or time.monotonic())
        pets = [(p["name"], (p["x"], p["y"])) for p in self.pets(st) if not p["dead"]]
        plan = self.step_plan(st, v, m, v.pos, pets, steps)
        if plan is None:
            self.step_note(m, f"no step-back tile within {steps} steps")
            return False
        self.step_go(m, plan, cheb(m["pos"], v.pos))
        return True

    def step_go(self, m, plan, seen_at: int, up=(), lead: str | None = None):
        """The step-in at `m`: the steps of `up` (the walk up, tiles), then of the plan's path back (step_plan), then the
        hold there (step_in_watch). Each step goes out as one walk, no route planned in between (step_tiles). Both
        planned before the onset (step_in) or at it (step_back). `lead`: the pass's walk (pass_by), its log's words."""
        h, now = self.h, time.monotonic()
        tile, path, pet, gap = plan
        kills = self.kills()
        n, kk = self.stepped.get(m["serial"], (0, kills))
        self.stepped[m["serial"]] = ((n if kk == kills else 0) + 1, kills)
        self.step_none.pop(m["serial"], None)
        self.count("passes" if lead else "step_ins")
        log(f"{'pass by' if lead else 'step-in on'} the {m['kind']} 0x{m['serial']:08X} at {m['pos'][:2]}: "
            + (lead if lead else (f"up {len(up)} steps to {up[-1][:2]}, " if up else f"seen at {seen_at}, ")
               + f"back to {tile[:2]} in {len(path)} steps")
            + (f", out of its sight, {pet} in it" if gap is None else f", {pet} nearer by {gap:.1f}"))
        h.doing("hold", f"Stepping in and back to {tile[0]},{tile[1]}: {pet} the nearest in the {m['kind']}'s sight",
                tile[:2], m["serial"])
        if up and not self.step_tiles(up, m["serial"]):
            return
        self.stepin = {"serial": m["serial"], "kind": m["kind"], "tile": tile[:2], "t": now, "pet": pet}
        self.step_tiles(path, None)

    def step_tiles(self, tiles, awake: int | None) -> bool:
        """Step along `tiles` (each beside the last) at the running cadence, a turn where the direction changes; stop
        when a step doesn't move us or monster `awake` is in war mode. True when all went."""
        mv = self.h.mover
        for t in tiles:
            st = self.h.state()
            if awake is not None:
                mob = st["world"]["mobiles"].get(f"0x{awake:08X}") or {}
                if (mob.get("flags") or 0) & aggro.WAR:
                    log("step-in: it woke on the way up")
                    return False
            pos = self.h.pos(st)
            if cheb(pos, t) != 1:
                # moved off the path by something other than these steps (live hunt-20261130-151317-af02 16:50:16:
                # the user steering Logan in the client)
                log(f"step-in: at {tuple(pos[:2])}, off the path (next {tuple(t[:2])}); stopping")
                return False
            d = nav.direction(tuple(pos[:2]), tuple(t[:2]))
            mv.pace(True, st)
            out = mv.step(d, True, st)
            if out == "turned":
                mv.pace(True)
                out = mv.step(d, True)
            if out != "moved":
                log(f"step-in: the step to {t[:2]} {out}")
                return False
        return True

    def step_in(self, st, serial: int) -> bool:
        """The walk up to idle shy monster `serial` (step_ready), out of its range or sight now (fight's target, or
        back_off at its range's edge): to the nearest tile S within STEP_IN_WALK steps in its range and sight with a
        step-back tile from it (step_plan, the pets taken as moved with us). Both walks are planned here, before the
        onset; the steps from the onset on (the first tile of the walk up in its range and sight) with their turns
        within WAKE_FLOOR_S less STEP_IN_MARGIN_S (step_budget). Then stepped (step_go). True when we stepped."""
        if not STEP_IN or self.stepin is not None:
            return False
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        if v.walk is None or m is None or m["war"] or v.sees(m, v.pos, m["r"]):
            return False
        if (why := self.step_ready(st, v, m, say_guard=True)) is not None:
            self.step_note(m, why)
            return False
        pets = [(p["name"], (p["x"], p["y"])) for p in self.pets(st) if not p["dead"]]
        total = self.step_budget(time.monotonic())
        parents = {}
        plan = None
        for t, k in sorted(self.tiles_within(v, STEP_IN_WALK, None, parents).items(), key=lambda e: e[1]):
            if k == 0 or not v.sees(m, t, m["r"]) or v.never_near(t) \
                    or any(o["serial"] != m["serial"] for o in v.wakes(t, margin=0)):
                continue
            up = route(parents, t)
            on = next(i for i, u in enumerate(up) if v.sees(m, u, m["r"]))      # the onset's step
            after = len(up) - 1 - on + turns(up[on], up[on + 1:],
                                              nav.direction(tuple((up[on - 1] if on else v.pos)[:2]), tuple(up[on][:2])))
            if after > total:
                continue
            at = [p for _, p in pets]
            for u in up:
                at = follow(at, u)
            moved = [(name, p) for (name, _), p in zip(pets, at)]
            last = nav.direction(tuple((up[-2] if len(up) > 1 else v.pos)[:2]), tuple(t[:2]))
            if (plan := self.step_plan(st, v, m, t, moved, total - after, facing=last)) is not None:
                break
        if plan is None:
            self.step_note(m, f"no tile within {STEP_IN_WALK} steps into its sight with a step-back tile")
            return False
        self.step_go(m, plan, cheb(m["pos"], t), up=up)
        return True

    def step_in_watch(self, st) -> bool:
        """After a step-in: hold on the step-back tile until its first act lands (a hit on a pet or on us since; a miss
        lands on nobody, so its war flag alone doesn't end it), something else comes on us, it is gone, or
        STEP_IN_WAIT_S. Out of an area hit's zone first (stand_off comes before this in the tick). One whose hit lands
        on everyone beside its target (TARGET_AREA): apart from the pets first (apart). True while it holds the tick."""
        s = self.stepin
        if s is None:
            return False
        h, now = self.h, time.monotonic()
        mob = st["world"]["mobiles"].get(f"0x{s['serial']:08X}")
        name = f"the {s['kind']} 0x{s['serial']:08X}"
        dt = now - s["t"]
        me = h.me(st)
        if mob is None or mob.get("x") is None or s["serial"] in h.dead:
            log(f"step-in: {name} gone after {dt:.1f} s")
            return self.step_in_end()
        if h.hurt_t.get(me, -1e9) > s["t"]:
            log(f"step-in: {name} on us after {dt:.1f} s")
            self.count("step_in_logan")
            return self.step_in_end()
        if s["kind"] in SLAM_MEET:
            return self.slam_apart(st, s, mob, name)
        hurt = [p["name"] for p in self.pets(st) if h.hurt_t.get(p["serial"], -1e9) > s["t"]]
        if hurt and (mob.get("flags") or 0) & aggro.WAR:
            log(f"step-in: {name} took {hurt[0]} {dt:.1f} s after the step-in")
            self.count("step_in_pet")
            return self.step_in_end()
        if STEP_IN_FIGHT and (mob.get("flags") or 0) & aggro.WAR and not s.get("apart"):
            at = (mob["x"], mob["y"])
            near = [p for p in self.pets(st) if not p["dead"]]
            on = next((p for p in near if p["war"] and cheb(at, (p["x"], p["y"])) <= STEP_IN_FIGHT_R), None)
            why = "a number on it" if h.hurt_t.get(s["serial"], -1e9) > s["t"] \
                and any(cheb(at, (p["x"], p["y"])) <= PET_REACH for p in near) \
                else f"{on['name']} at it in war mode" if on is not None else None
            if why is not None:
                log(f"step-in: {name} in war mode, {why}, {dt:.1f} s after the step-in; the hold ends")
                self.count("step_in_fight")
                return self.step_in_end()
        if any(serial_of(a["serial"]) != s["serial"] for a in h.attackers(st)):
            log(f"step-in: something else on us; the hold for {name} ends")
            return self.step_in_end()
        if dt > STEP_IN_WAIT_S:
            log(f"step-in: {name} {'in war mode' if (mob.get('flags') or 0) & aggro.WAR else 'still idle'} after "
                f"{dt:.0f} s with no act; the hold ends")
            self.count("step_in_timeouts")
            return self.step_in_end()
        if s.get("apart") and (mob.get("flags") or 0) & aggro.WAR and not s.get("guarded"):
            # awake: the pets told to stay (apart) back on guard; for a first hit's type (apart's `wake_s`) once its
            # first hit is due past, or they close up on us under it (the net, 0.3-1.3 s after the wake + 1.1-1.5 s)
            if now - s.setdefault("woke", now) < s.get("wake_s", 0.0):
                h.doing("hold", f"Holding apart from the pets: {name}'s first hit on the one it takes", s["tile"],
                        s["serial"])
                time.sleep(0.2)
                return True
            s["guarded"], self.guard_t = True, -1e9
            return self.guard()
        if APART and not (mob.get("flags") or 0) & aggro.WAR and self.apart(st, s):
            return True
        h.doing("hold", f"Holding at {s['tile'][0]},{s['tile'][1]}: {name} to take {s['pet']}", s["tile"], s["serial"])
        time.sleep(0.2)
        return True

    def step_in_end(self) -> bool:
        """The step-in's hold over: the pets told to stay for it (apart) back on guard at once. False."""
        s, self.stepin = self.stepin, None
        if s is not None and s.get("apart") and not s.get("guarded"):
            self.guard_needed, self.guard_t = True, -1e9
        return False

    def slam_apart(self, st, s, mob, name: str) -> bool:
        """The step-in's hold at a SLAM_MEET slammer: the pets on 'All Stay', Logan off the tile it will stand on beside
        them (meet_step), 'All Kill' at it from its war flag on (a stayed pet it hits fights back anyway), held till its
        first slam is past. The live moments (docs/SIM.md): 12-18 22:25:22 it woke 6 off him beside the pets, slammed 3.0 s
        later 3 off him, -58. True while it holds the tick."""
        h, now = self.h, time.monotonic()
        war = bool((mob.get("flags") or 0) & aggro.WAR)
        pets = [p for p in self.pets(st) if not p["dead"]]
        dt = now - s["t"]
        if s.get("apart") is None and not war:
            since = s.setdefault("held_t", now)
            if any(p["dist"] > 1 for p in pets) and now - since < APART_SETTLE_S:
                time.sleep(0.1)
                return True
            s["apart"] = "stay"
            return self.say("all stay")
        if war and not s.get("sent") and not self.kill_unseen(st, s["serial"], now):
            s["sent"] = True
            log(f"step-in: {name} awake: the pets sent to meet it")
            self.count("slam_met")
            self.all_kill(s["serial"])
            return True
        if s.get("stepped") is None:
            s["stepped"] = True
            if self.meet_step(st, s, mob, pets):
                return True
        hurt = max((h.hurt_t.get(p["serial"], -1e9) for p in pets), default=-1e9)
        past = war and (self.spray_cue.get(s["serial"], -1e9) > s["t"]
                        or hurt > s["t"] and now - s.setdefault("hurt_t", hurt) > MEET_HIT_S
                        or now - s.setdefault("woke", now) > MEET_WAIT_S)
        if past or not war and dt > STEP_IN_WAIT_S \
                or any(serial_of(a["serial"]) != s["serial"] for a in h.attackers(st)):
            log(f"step-in: {name} {'awake' if war else 'still idle'} {dt:.1f} s after the step-in; the hold ends")
            self.stepin = None
            if not s.get("sent"):
                self.guard_needed, self.guard_t = True, -1e9
            return False
        h.doing("hold", f"Holding apart from the pets: {name} to take {s['pet']}", s["tile"], s["serial"])
        time.sleep(0.1)
        return True

    def meet_step(self, st, s, mob, pets) -> bool:
        """Logan to the nearest tile MEET_KEEP off a SLAM_MEET slammer and off the tile it will stand on beside each pet
        (else the farthest off within MEET_STEPS), within --vet-range of a pet when one is. True when he stepped."""
        h, v = self.h, self.view(st)
        if v.walk is None or not pets:
            return False
        c = (mob["x"], mob["y"])
        at = [(p["x"], p["y"]) for p in pets]
        stand = [tuple(a + (b > a) - (b < a) for a, b in zip(p, c)) for p in at]
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        best = None
        for t, k in self.tiles_within(v, MEET_STEPS).items():
            if t[:2] in zone or t[:2] in fire or v.never_near(t) or cheb(t, c) < MEET_KEEP \
                    or any(o["serial"] != s["serial"] for o in v.first_on_us(t, margin=1)):
                continue
            off = min(cheb(t, q) for q in stand)
            score = (max(0, MEET_KEEP - off), max(0, min(cheb(t, p) for p in at) - self.a.vet_range), k)
            if best is None or score < best[1]:
                best = (t, score)
        if best is None or best[1][2] == 0:
            return False
        tile, (short, _far, k) = best
        log(f"step-in: out of the {s['kind']}'s first slam beside the pets: to {tile[:2]}, {k} step(s), "
            f"{MEET_KEEP - short} off where it will stand")
        label = "apart from the pets"
        try:
            h.mover.walk_to(lambda: tile[:2], 0, label, urgent=True, max_moves=2 * MEET_STEPS, max_route=2 * MEET_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"step-in: {e}")
        s["tile"] = tile[:2]
        return True

    def apart(self, st, s) -> bool:
        """The step-in's hold at a monster whose hit lands on everyone within a tile or more of its target
        (TARGET_AREA: the drowned mariner's shot, the soulcatcher's spell): the pets on guard keep within a tile of us,
        so its first hit on the one it takes lands on us too. Once they have closed up (or APART_SETTLE_S after the
        step): 'All Stay', then to the nearest tile within APART_STEPS that far from each of them, out of its sight and
        every idle monster's eyes; 'All Guard Me' when the hold ends (step_in_end). Simulator, Tidal Tomb level 2, 144
        runs: 79 an hour on Logan from the mariners' and soulcatchers' hits on a pet beside him, 15 of it in this hold.
        Its first hit counts whatever its period (APART_FAR): a type with no hit in TARGET_AREA keeps TARGET_AREA_FAR's
        (the ossuarian hunters' net, radius 1 every 15.3 s, thrown 0.3-1.3 s after the wake, took Logan 1 off the pets at
        the front's tile live 2026-12-16 14:37:30.88: hunt-20261216-143248-b5b5, run review finding 3).
        True when it said or stepped."""
        ta = TARGET_AREA.get(s["kind"]) or (TARGET_AREA_FAR.get(s["kind"]) if APART_FAR else None)
        keep = (ta or (0, 0))[1]
        slam = s["kind"] in SLAM_WAKE and SLAM_APART_STEPS > 0
        if (keep < 2 and not slam) or s.get("apart") == "done":
            return False
        if slam:
            # its first slam past: its latest after the war flag and its hit 12 down its cone
            first, per = SPRAY_HIT_S[s["kind"]]
            s["wake_s"] = SLAM_WAKE[s["kind"]][1] + first + per * SPRAY_R[s["kind"]]
        elif s["kind"] not in TARGET_AREA:
            s["wake_s"] = FIRST_HIT_S.get(s["kind"], 0.0)   # the pets kept apart past its first hit (step_in_watch)
        h, now = self.h, time.monotonic()
        pets = [p for p in self.pets(st) if not p["dead"]]
        if s.get("apart") is None:
            since = s.setdefault("held_t", now)
            if any(p["dist"] > 1 for p in pets) and now - since < APART_SETTLE_S:
                return False
            s["apart"] = "stay"
            return self.say("all stay")
        s["apart"] = "done"
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == s["serial"]), None)
        if v.walk is None or m is None:
            return False
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        at = [(p["x"], p["y"]) for p in pets]
        best = None
        for t, k in self.tiles_within(v, SLAM_APART_STEPS if slam else APART_STEPS).items():
            if any(cheb(t, p) < keep for p in at) or (slam and slam_shape(m["pos"], s["kind"], at, t)) \
                    or t[:2] in zone or t[:2] in fire or v.never_near(t) \
                    or v.sees(m, t, STEP_IN_SIGHT) or v.first_on_us(t, margin=1):
                continue
            if best is None or k < best[1]:
                best = (t, k)
        if best is None or best[1] == 0:
            if slam and best is None:
                log(f"step-in: no tile within {SLAM_APART_STEPS} steps out of the {s['kind']}'s slam toward the pets")
            return False
        tile, k = best
        if slam:
            log(f"step-in: out of the {s['kind']}'s first slam toward the pets (its cone {SPRAY_R[s['kind']] + SPRAY_LAG} "
                f"long, its own {SPRAY_NEAR.get(s['kind'], 1) - 1}): to {tile[:2]}, {k} step(s), "
                f"{cheb(tile, m['pos'])} off it, the pets on 'All Stay'")
        else:
            log(f"step-in: {keep}+ from the pets for the {s['kind']}'s hit on the one it takes: to {tile[:2]}, {k} step(s)")
        label = "apart from the pets"
        try:
            h.mover.walk_to(lambda: tile[:2], 0, label, urgent=True, max_moves=2 * APART_STEPS, max_route=2 * APART_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"step-in: {e}")
        s["tile"] = tile[:2]
        return True

    def patrol_pull(self, st, serial: int | None = None, any_kind: bool = False) -> bool:
        """--patrol-pull: "All Patrol" at a ground tile beside an idle corpse purger (aggro.shy) within PATROL_R, so
        the pets wake it and its barrage goes to them (user 2026-10-18: "We can send our pets to a spot away from us,
        e.g. to within aggro distance of a purger, while we're not in aggro range"; live demo 17:55-18:00, docs/NOTES.md
        "All Patrol": both purgers woken that way shot the pets, Logan 100/100). Only with nothing fighting, nothing
        on us, every pet alive in view within --vet-range, and the purger not seeing us before the pets (back_off
        goes first). The spot: patrol_spot. `serial`: only that purger. True when the command went out (patrol_watch
        takes it from there) or its cursor failed. An idle one within PATROL_R not patrolled at gets why in the log
        (patrol_note). A pass-over (HuntLoop.skip: it can't see us, pinned, blocked on the way) doesn't stop it: those
        are about fighting or approaching it, and a refused or timed-out patrol has patrol_failed (live 2026-10-25
        15:52:21-29: passed over for "it can't see us", then 4 tiles off and backed off from, never patrolled at; 11 of
        11 such back-offs 10-22..25). `any_kind`: at `serial` whatever its kind (front's, with no walk in and back)."""
        if not getattr(self.a, "patrol_pull", False) or self.patrol is not None:
            return False
        h, now = self.h, time.monotonic()
        v = self.view(st)
        if v.walk is None:
            return False
        near = [m for m in sorted(v.mobs, key=lambda m: cheb(m["pos"], v.pos))
                if (m["shy"] or any_kind) and not m["war"] and (serial is None or m["serial"] == serial)
                and cheb(m["pos"], v.pos) <= PATROL_R
                and self.elsewhere(st, st["world"]["mobiles"].get(f"0x{m['serial']:08X}") or {}, m["serial"]) is None]
        if not near:
            return False
        why = None
        if v.engaged():
            why = "something is fighting"
        elif h.attackers(st):
            why = "something is on us"
        elif self.shy_first(v, v.pos):
            why = "it would see us before the pets"
        elif FRONT and (first := [o for o in v.first_on_us(v.pos, margin=1) if not o["shy"]]):
            # the pets away on patrol guard nobody: an idle monster with us in its range and sight takes us alone
            # (simulator, Tidal Tomb level 2: 48 an hour on Logan from wakes while "The pets are patrolling to ...")
            why = f"an idle {first[0]['kind']} has us in its range and sight here"
        else:
            pets = [p for p in self.pets(st) if not p["dead"]]
            far = [p for p in pets if p["dist"] > self.a.vet_range]
            if len(pets) < len(self.roster):
                why = f"{len(self.roster) - len(pets)} pet(s) not in view"
            elif far:
                why = f"{far[0]['name']} at {far[0]['dist']} (--vet-range {self.a.vet_range})"
            elif PATROL_HOLD and (held := self.patrol_hold(v)) is not None:
                why = held
        best, who = None, near[0]
        if why is None:
            reach = {}
            for t, k in self.tiles_within(v, PATROL_MAX_R + PATROL_DETOUR).items():
                reach[t[:2]] = min(k, reach.get(t[:2], k))
            for m in near:
                if self.patrol_failed.get(m["serial"], 0) > now:
                    continue
                if (spot := self.patrol_spot(v, m, reach=reach)) is not None:
                    best = (m, spot)
                    break
                if PATROL_HOLD and m["serial"] in self.patrol_eyes:
                    # refused for the eyes on its fight: no patrol past it either (patrol_hold), the pets away would
                    # leave us by it and the one it would wake
                    self.patrol_held.add(m["serial"])
                    who = m
                    break
            if best is None:
                m = who
                d = cheb(m["pos"], v.pos)
                eye, eye_why = self.patrol_eyes.get(m["serial"]) or (None, None)
                why = ("a patrol at it refused or timed out lately" if self.patrol_failed.get(m["serial"], 0) > now
                       else f"no spot within {PATROL_MAX_R} of us and {PATROL_SPOT_R} of it"
                       if d > PATROL_MAX_R + PATROL_SPOT_R
                       else f"the pets would fight it within {PATROL_FIGHT_R} of it in the range and sight of the idle "
                            f"{eye['kind']} 0x{eye['serial']:08X} at {eye['pos'][:2]} ({eye_why})"
                       if eye is not None
                       else "no spot beside it in our sight and a short walk away, clear of other monsters and their "
                            "sight of the fight")
        if best is None:
            self.patrol_note(who, cheb(who["pos"], v.pos), why, now)
            return False
        if (far := self.patrol_far(best[0])) and cheb(best[0]["pos"], v.pos) < far \
                and (PATROL_BACK_IN_RANGE or best[0] not in v.wakes(v.pos)) and self.patrol_back(st, v, best[0], far, now):
            return True
        self.patrol_why.pop(best[0]["serial"], None)
        m, (tx, ty, tz, tg) = best
        s = m["serial"]
        h.doing("pets", f"Sending the pets to patrol by the {m['kind']}", (tx, ty), s)
        mark = len(h.link.events)
        self.say("all patrol")                # his Razor macro on Shift+S: a hotkey's pace
        cur = self._cursor(mark)
        if cur is None:
            log("'All Patrol': no target cursor")
            self.patrol_failed[s] = now + SKIP_S
            return True
        h.human.wait("hotkey_aim")           # live: the click 0.3-0.8 s after the cursor
        if not h.cursor_still(h.state(), cur):
            log("'All Patrol': the cursor went away")
            return True
        h.link.act(actions.target_xyz(cur["cursor_id"], tx, ty, tz, tg, cur.get("cursor_type") or 0))
        h.wait_for(lambda _: any(e.get("ev") == "cliloc" and e.get("cliloc") in NO_LOS_CLILOCS
                                 for e in h.link.events[mark:]), 0.6)
        if any(e.get("ev") == "cliloc" and e.get("cliloc") in NO_LOS_CLILOCS for e in h.link.events[mark:]):
            log(f"'All Patrol' to {(tx, ty)}: cannot be seen; not trying the {m['kind']} again for {SKIP_S:.0f} s")
            self.patrol_failed[s] = now + SKIP_S
            self.count("patrol_refused")
            return True
        self.patrol = {"serial": s, "kind": m["kind"], "spot": (tx, ty), "t": time.monotonic()}
        self.count("patrols")
        log(f"'All Patrol' to {(tx, ty)}, {cheb(m['pos'], (tx, ty))} from the {m['kind']} 0x{s:08X} at "
            f"{cheb(m['pos'], v.pos)} tiles: the pets wake it, not us")
        return True

    @staticmethod
    def patrol_far(m) -> int | None:
        """How far off idle monster `m` we stand before 'All Patrol' at it (PATROL_FAR_BACK): its hit's keep round its
        target (TARGET_AREA_FAR, else TARGET_AREA) + PATROL_FIGHT_R; None: no such hit, or the switch off."""
        ta = (TARGET_AREA_FAR if DIP else TARGET_AREA).get(m["kind"]) or TARGET_AREA.get(m["kind"])
        return ta[1] + PATROL_FIGHT_R if PATROL_FAR_BACK and ta else None

    def patrol_back(self, st, v, m, far: int, now: float) -> bool:
        """patrol_pull at `m` with us nearer it than `far` (patrol_far): the walk back to the nearest tile `far` off it
        within PATROL_BACK_STEPS, out of fire, every area hit's reach and every idle monster's first sight (and a
        --never-aggro one's), a patrol spot in reach from it, by a route never nearer `m` than here; the fewest idle eyes,
        then steps. True when we walked; none: False, logged once a monster, and the patrol goes from here as before (not
        sending it, the 19:46 layout in the simulator, 12 seeds of 45 s: 180 -> 1,347 on Logan, the zoa woke by itself
        with him 4 off)."""
        h = self.h
        d = cheb(m["pos"], v.pos)
        clear, fire = ClearOf(self.area_zone(st)), self.fire_tiles(st)
        spots = self.patrol_spots(v, m)
        best, best_c = None, None
        for t, k in self.tiles_within(v, PATROL_BACK_STEPS, through=lambda n: cheb(n, m["pos"]) >= d).items():
            if k == 0 or cheb(t, m["pos"]) < far or t[:2] in fire or not clear(t) or v.never_near(t) \
                    or v.first_on_us(t, margin=1) or self.patrol_spot(v, m, origin=t, spots=spots) is None:
                continue
            c = (round(v.stand_score(t)), k)
            if best_c is None or c < best_c:
                best, best_c = t, c
        what = f"its hit round the pets it fights would reach us within {far} of it"
        if best is None:
            if self.patrol_far_none != m["serial"]:
                self.patrol_far_none = m["serial"]
                self.count("patrol_far_none")
                log(f"'All Patrol' at the {m['kind']} 0x{m['serial']:08X} {d} tiles off: {what}, and no tile that far off "
                    f"within {PATROL_BACK_STEPS} steps to send them from; sending them from here")
            return False
        label = "back for the patrol"
        self.count("patrol_far_backs")
        log(f"'All Patrol' at the {m['kind']} 0x{m['serial']:08X} {d} tiles off: {what}; first back to {best[:2]}, "
            f"{best_c[1]} step(s), {cheb(best, m['pos'])} off it")
        h.doing("hold", f"Stepping back from the {m['kind']} before sending the pets", best[:2], m["serial"])
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * PATROL_BACK_STEPS,
                            max_route=2 * PATROL_BACK_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def patrol_hold(self, v) -> str | None:
        """PATROL_HOLD: why a patrol refused at an idle monster for an idle one seeing the pets' fight there (patrol_held,
        fight_eye) holds for every monster, else None. It holds while its cause stands: the refused one idle in view
        within PATROL_R of us and an idle one still with its fight in range and sight (fight_eye again); one that no
        longer is leaves patrol_held."""
        for s in list(self.patrol_held):
            m = next((o for o in v.mobs if o["serial"] == s), None)
            eye = self.fight_eye(v, m) if m is not None and not m["war"] and cheb(m["pos"], v.pos) <= PATROL_R else None
            if eye is None:
                self.patrol_held.discard(s)
                continue
            o, ow = eye
            return (f"the refusal at the {m['kind']} 0x{s:08X} holds: the pets would fight it within {PATROL_FIGHT_R} "
                    f"of it in the range and sight of the idle {o['kind']} 0x{o['serial']:08X} ({ow})")
        return None

    def patrol_note(self, m, d: int, why: str, now: float):
        """Log why no "All Patrol" goes out at idle shy monster `m`, `d` tiles off (patrol_pull): on a new reason, else
        every PATROL_NOTE_S. Before this the log went from "back behind the pets" straight to the next patrol leg."""
        last = self.patrol_why.get(m["serial"])
        if last is not None and last[0] == why and now - last[1] < PATROL_NOTE_S:
            return
        self.patrol_why[m["serial"]] = (why, now)
        log(f"no 'All Patrol' at the {m['kind']} 0x{m['serial']:08X} {d} tiles off: {why}")

    def patrol_spots(self, v, m) -> list:
        """The tiles to send the pets to for idle monster `m` (patrol_pull), whoever sends them: standable within
        PATROL_SPOT_R of it, no other monster within PATROL_CLEAR_R (the pets take on what they find there) or
        seeing where we'll stand to vet them (sees_fight), and no --never-aggro one seeing it. None at all when an idle
        monster but `m` has a tile within PATROL_FIGHT_R of `m` in its range and sight (fight_eyes: a pet fights from
        range, from any side): that monster in patrol_eyes[m's serial] (patrol_pull's log). The eyes fight_eye lets
        the pets take on with it (woken: the pets' fight wakes them, they take a pet first) are no bar to a spot by them
        or seeing where we'll stand: before, the second purger 7 off and a bound soul 2 off kept every spot off a purger
        (live 2026-12-13 00:03:41, Maus 3). [(x, y, z)]."""
        mx, my, mz = m["pos"]
        eyes = self.fight_eyes(v, m)
        if (eye := self.fight_eye(v, m, eyes)) is not None:
            self.patrol_eyes[m["serial"]] = eye
            return []
        self.patrol_eyes.pop(m["serial"], None)
        woken = {o["serial"] for o in eyes}
        out = []
        for dx in range(-PATROL_SPOT_R, PATROL_SPOT_R + 1):
            for dy in range(-PATROL_SPOT_R, PATROL_SPOT_R + 1):
                t = (mx + dx, my + dy)
                if t == (mx, my) or (tz := v.walk.new_z(t[0], t[1], mz, 0)) is None:
                    continue
                spot = (t[0], t[1], tz)
                if any(o["serial"] != m["serial"] and o["serial"] not in woken
                       and (cheb(o["pos"], t) <= PATROL_CLEAR_R or self.sees_fight(v, o, spot)) for o in v.mobs) \
                        or v.never_near(spot):
                    continue
                out.append(spot)
        return out

    def fight_eyes(self, v, m) -> list:
        """[monster]: the idle monsters but `m` (not a --never-aggro one: never_near) that see a standable tile within
        PATROL_FIGHT_R of idle monster `m` within their aggro range: the ones a pet fighting `m` wakes; one we saw idle
        within PATROL_EYE_KEEP_S and can't see where it stood any more (beyond VIEW_RANGE) too, there."""
        now, mobs = time.monotonic(), {o["serial"]: o for o in v.mobs}
        for s, o in mobs.items():
            if not o["war"] and not o["never"]:
                self.idle_seen[s] = (now, o)
            else:
                self.idle_seen.pop(s, None)
        gone = []
        for s, (t, o) in list(self.idle_seen.items()):
            if now - t > PATROL_EYE_KEEP_S or s in self.h.dead or (
                    s not in mobs and cheb(o["pos"], v.pos) <= combat.VIEW_RANGE - 1):
                del self.idle_seen[s]         # its tile in view without it: dead or gone on
            elif s not in mobs:
                gone.append(o)
        others = [o for o in [*v.mobs, *gone] if o["serial"] != m["serial"] and not o["war"] and not o["never"]
                  and cheb(o["pos"], m["pos"]) <= o["r"] + PATROL_FIGHT_R]
        if not others:
            return []
        mx, my, mz = m["pos"]
        out = []
        for dx in range(-PATROL_FIGHT_R, PATROL_FIGHT_R + 1):
            for dy in range(-PATROL_FIGHT_R, PATROL_FIGHT_R + 1):
                if not others:
                    return out
                t = (mx + dx, my + dy)
                if (tz := v.walk.new_z(t[0], t[1], mz, 0) if v.walk is not None else mz) is None:
                    continue
                for o in [o for o in others if v.sees(o, (t[0], t[1], tz), o["r"])]:
                    out.append(o)
                    others.remove(o)
        return out

    def fight_eye(self, v, m, eyes=None) -> tuple | None:
        """(monster, why) that keeps 'All Patrol' off idle monster `m` (patrol_spots), else None: of fight_eyes
        (`eyes`, else computed), one dangerous by itself (an area hitter, AREA_R, whose hit reaches past
        PATROL_EYE_AREA_R round it or that weighs more than PATROL_EYE_W; a charger, TARGET_AREA; a shy caster, a shy
        shooter over PATROL_EYE_W; a melee monster swinging from 2+, the greater frenzyfin's class), else, when
        together they are worth more than PATROL_EYES_W (aggro.weight; 0 with --pull-budget 0), the
        heaviest. A lone weak monster the fight would wake too is no reason: simulator, test_blightmare_first_sight
        seed 7, an idle tormented soul (1.8) kept the patrol off a blightmare, and the front at the soul walked Logan
        into the blightmare's first sight. Nor a corpse purger or a bound soul (user 2026-12-13: "It's fine for our pets
        to fight 2 purgers and a bound soul, they can handle it"): until then every area hitter and shy shooter was, and
        on Maus 3 a purger's neighbours kept every patrol off it (live 00:03:41 and 00:04:09; sim/fight0337.py)."""
        eyes = self.fight_eyes(v, m) if eyes is None else eyes
        for o in eyes:
            k = o["kind"]
            heavy = o["weight"] > PATROL_EYE_W
            why = ("an area hitter" if k in self.area_r and (self.area_r[k] > PATROL_EYE_AREA_R or heavy)
                   or k in self.chargers or k in TARGET_AREA
                   else "a caster" if o["shy"] and aggro.caster(k)
                   else "a shooter" if o["shy"] and heavy
                   else f"it swings from {aggro.melee_reach(k)}" if aggro.melee_reach(k) >= 2 else None)
            if why is not None:
                return o, why
        budget = PATROL_EYES_W if getattr(self.a, "pull_budget", 0.0) else 0.0
        if eyes and budget and (w := sum(o["weight"] for o in eyes)) > budget:
            return max(eyes, key=lambda o: o["weight"]), f"{len(eyes)} worth {w:.1f}, over {budget:g} for the pets"
        return None

    def patrol_spot(self, v, m, origin=None, spots=None, reach=None) -> tuple | None:
        """Where to send the pets for idle monster `m` from `origin` (default where we stand): one of `spots`
        (patrol_spots) within PATROL_MAX_R of `origin` and in sight from it (eye to the ground: the server answers a
        tile out of it with 500237 "Target cannot be seen."; los.Sight agreed on all 8 of the demo's clicks), named as
        the client names a click on it (ground_target: the floor static where the floor stands over the land; until
        2026-11-09 always graphic 0, the land, and every 'All Patrol' on Shadowspire level 1, land 0x244 at -75 under its
        floor statics at 37-40, came back 500237). `reach` {(x, y): walking steps from `origin`} (patrol_pull): only a
        spot that walk reaches within PATROL_DETOUR steps of its distance (not one across water or a chasm in sight
        of us). The nearest to `m`, then to `origin`. (x, y, z, graphic) or None."""
        x, y, z = origin if origin is not None else v.pos
        mx, my = m["pos"][:2]
        for t in sorted(spots if spots is not None else self.patrol_spots(v, m),
                        key=lambda t: (cheb(t, (mx, my)), cheb(t, (x, y)))):
            if cheb(t, (x, y)) > PATROL_MAX_R:
                continue
            if reach is not None and reach.get(t[:2], 1e9) > cheb(t, (x, y)) + PATROL_DETOUR:
                continue
            if v.sight is not None and v.sight.point_blocked((x, y, z + los.EYE), t) is not None:
                continue
            if v.walk is None:
                return (*t, 0)
            if (named := ground_at(v.walk, *t)) is not None:
                return t[0], t[1], *named
        return None

    def sees_fight(self, v, o, spot) -> bool:
        """Whether idle monster `o` would wake to us vetting the pets at `spot`: in sight of it within its aggro range
        plus --vet-range (we walk to a hurt pet: to_pet). The simulator, the first patrol rule (another monster only
        not within PATROL_CLEAR_R of the spot): all 1213 of the purger damage on Logan came from a second purger, never
        the one patrolled at, as he walked in to vet the pets."""
        return not o["war"] and v.sees(o, spot, o["r"] + self.a.vet_range)

    def patrol_watch(self, st) -> bool:
        """After patrol_pull: "All Guard Me" once the purger is awake with a pet in war mode near it (a fight they're
        in goes on: live 17:56:36 and 17:58:03 they fought on to the kill), at once when something is on us (pets on
        patrol don't guard us: live 18:00:26 a second tormented soul on Logan, 100 -> 39), and after PATROL_WAIT_S
        without it (the purger passed over for SKIP_S). Meanwhile we stand. True while it holds the tick."""
        p = self.patrol
        if p is None:
            return False
        h, now = self.h, time.monotonic()
        mob = st["world"]["mobiles"].get(f"0x{p['serial']:08X}")
        gone = mob is None or mob.get("x") is None or p["serial"] in h.dead
        awake = not gone and bool((mob.get("flags") or 0) & aggro.WAR)
        on_it = awake and any(q["war"] and not q["dead"] and cheb((q["x"], q["y"]), (mob["x"], mob["y"])) <= PET_REACH
                              for q in self.pets(st))
        late = now - p["t"] > PATROL_WAIT_S
        theirs = None if gone or self.pets_fight(st, p["serial"]) else self.elsewhere(st, mob, p["serial"])
        if h.attackers(st) or gone or on_it or late or theirs:
            self.patrol = None
            why = ("something on us" if h.attackers(st) else "it's gone" if gone
                   else f"{theirs} is fighting it, no pet of ours has" if theirs else "the pets are on it" if on_it
                   else f"the pets not on it after {PATROL_WAIT_S:.0f} s")
            if late and not on_it and not theirs:
                self.patrol_failed[p["serial"]] = now + SKIP_S
                self.count("patrol_timeouts")
            log(f"patrol at the {p['kind']} 0x{p['serial']:08X}: {why}; 'All Guard Me'")
            self.guard_t = -1e9
            self.guard()
            return True
        h.doing("pets", f"The pets are patrolling to the {p['kind']}", p["spot"], p["serial"])
        time.sleep(0.2)
        return True

    def pull_spot(self, st) -> bool:
        """Holding (hold_reason): once per group of monsters held for, the tile within PULL_STEPS where the
        fewest of them would see us before a pet (aggro.View.first_on_us: out of their sight, or the pets
        nearer them; user 2026-10-15: "position yourself so the pets are between you and the mob, or ... out
        of LoS"), then the fewest (by aggro weight) within their range, but at least one near enough to see
        the pets beside us, so it comes, to the pets, alone or with the fewest; not in a Charge's reach or a
        --never-aggro monster's sight. True when we stepped there."""
        h = self.h
        v = self.view(st)
        if v.walk is None:
            return False
        now = time.monotonic()
        group = frozenset(m["serial"] for m in v.wakes(v.pos, margin=0) if self.hold_until.get(m["serial"], 0) > now)
        if not group or group == self.spot_for:
            return False
        self.spot_for = group
        zone, fire = self.charge_zone(st), self.fire_tiles(st)

        budget = self.a.pull_budget if self.a.pull_budget > 0 else 1e9

        def cost(t):
            # more than the pull budget waking together first (aggro.View.overpull "at once"), then who would see
            # us before a pet, then how many would wake
            first, w = v.first_on_us(t, margin=0), v.wakes(t, margin=0)
            ww = [m for m in v.wakes(t) if len(v.wakes(t)) > 1]
            over = round(max(0.0, sum(m["weight"] for m in ww) - budget), 2)
            back = sum(aggro.weight(kind) for _, kind in v.backspawn_exposed(t))
            return (over, round(sum(m["weight"] for m in first) + back, 2), round(sum(m["weight"] for m in w), 2), len(w))
        here = cost(v.pos)
        best, best_c = None, None
        for t, k in self.tiles_within(v, PULL_STEPS).items():
            if k == 0 or t[:2] in zone or t[:2] in fire or v.never_near(t) \
                    or not any(m["serial"] in group for m in v.wakes(t, margin=0)):     # it must still see us there
                continue
            c = (*cost(t), k)
            if best_c is None or c < best_c:
                best, best_c = t, c
        if best is None or best_c[:3] >= (here[0], here[1], here[2] - 0.1):
            return False
        label = "to a pull spot"
        h.doing("hold", f"Stepping to {best[0]},{best[1]}: the pets between us and what comes", best[:2])
        self.count("pull_spots")
        log(f"pull spot {best[:2]}: {best_c[3]} would see us there, weight {best_c[1]:g} before a pet"
            + (f", {best_c[0]:g} over the pull budget together" if best_c[0] else "")
            + f" (here {here[3]}, {here[1]:g} before a pet" + (f", {here[0]:g} over" if here[0] else "") + ")")
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, max_moves=2 * PULL_STEPS, max_route=2 * PULL_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"pull spot: {e}")
        return True

    @staticmethod
    def tiles_within(v: aggro.View, steps: int, origin=None, parents: dict | None = None, through=None) -> dict:
        """{(x, y, z): walking steps} from where we stand (or `origin`, (x, y, z)), up to `steps`
        (pathfind.Walk.can_walk), never onto a known teleporter tile or one beside it (teleporters come in fields: live
        2026-10-18 21:05:41 the step off the tank 3 tiles from the known one at (5522, 637) went onto (5522, 636), unknown
        till then, and out to Maus 3); with `through` (a tile predicate) only by tiles it passes, the start exempt. Never
        through a known spike trap (Mover.traps) or a locked door (Mover.locked_walls: the front's walk ended on the cell
        door (7338, 1166) of Time Dungeon 1, the way on shut: the simulator let him in and every route failed from there)
        nor onto a tile of a trap field (trap_field: Mover.avoid "traps"): the
        field's tiles are walked through to leave it, never a place to stand (the review of hunt-20261216-084456-552f,
        finding 1: "keeping off the tank" chose (5534, 1102) in the field, 5 traps on the way)."""
        start = tuple(origin) if origin is not None else v.pos
        tele = [t for t in v.h.mover.teleporter_tiles(v.st["world"]["self"].get("map")) if cheb(t, start) <= steps + 1]
        near = {(x + dx, y + dy) for x, y in tele for dx in (-1, 0, 1) for dy in (-1, 0, 1)} | v.h.mover.traps \
            | v.h.mover.locked_walls
        field = v.h.mover.avoid.get("traps")
        out, frontier = {start: 0}, [start]
        for k in range(1, steps + 1):
            nxt = []
            for x, y, z in frontier:
                for d in range(8):
                    n = v.walk.can_walk(x, y, z, d)
                    if n is not None and n not in out and n[:2] not in near and (through is None or through(n)):
                        out[n] = k
                        nxt.append(n)
                        if parents is not None:
                            parents[n] = (x, y, z)
            frontier = nxt
        if field:
            out = {t: k for t, k in out.items() if k == 0 or t[:2] not in field}
        return out

    def held_tiles(self, st) -> set:
        """The tiles other mobiles stand on, our pets aside (they don't block): no step out of anything goes onto or
        through one, a shove needs full stamina and a hit under fire takes a point."""
        me = self.h.me(st)
        return {(m["x"], m["y"]) for key, m in st["world"]["mobiles"].items()
                if m.get("x") is not None and not m.get("dead") and serial_of(key) not in self.roster
                and serial_of(key) != me}

    def out_of_pops(self, st, near=None) -> bool:
        """Standing within reach of a GROUND_POPS item (pop_tiles: within BUBBLE_R of a clearwater grouper's bubble, on an
        embalmer's puddle): the nearest tile within BUBBLE_STEPS out of every such reach and fire, off an area hitter's
        tile, the least deep in an area hit's reach
        (area_zone, as the stand-off's tiles), then keeping the pets within --vet-range where one does and, looting,
        within `near` (the corpse's tile, the loot range) where one does; mid-channel too
        (a pop is 31-45 on Logan; a step shortens the channel's reach to 1, wiki Veterinary). Live 2026-10-28
        21:13:48-58 (capture 20261028_182147) Logan looted at (6950, 2010) while bubbles landed beside him: -40 at
        21:13:50.85, -42 at 21:13:58.75, each 1.9 s after its bubble showed. Live 2026-12-15 11:38:38.43 he stood on an
        embalmer's puddle when the mixture caught fire, -33. Never onto or through a tile another mobile stands on
        (held_tiles), and out of the swing of a melee monster on us where a tile is (melee_on_us): live 2026-12-27
        20:22:50 (hunt-20261227-195643-72a9) "bubbles at (6883, 1966): stepping to (6883, 1968)", the grouper's own tile,
        the shove denied 23 times in 2 s beside it: its bubble -37, its swing -30."""
        h = self.h
        bub = self.pop_tiles(st)
        if not bub:
            return False
        v = self.view(st)
        if v.walk is None or v.pos[:2] not in bub:
            return False
        at, name = bub[v.pos[:2]]
        what = GROUND_POPS[name][3]
        fire, zone = self.fire_tiles(st), self.area_zone(st)
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range]
        # the fewest casters in war mode whose spell reaches the tile next (CASTER_CLOSE: a meleemage from nearer too):
        # live 2026-12-16 14:38:27-31 (hunt-20261216-143248-b5b5, run review finding 1) the step off an embalmer's
        # puddle went into its sight 8 off, the reposition out of it 4 steps while it closed, its spell -20
        close = CASTER_CLOSE if POPS_UNSHOT else 0
        held, on = self.held_tiles(st) if POPS_HELD else (), self.melee_on_us(st) if POPS_HELD else ()
        ok = [(self.zone_depth(zone, t), self.casting_at(v, t, close) if POPS_UNSHOT else 0,
               near is not None and cheb(t, near[0]) > near[1], any(cheb(t, p) > self.a.vet_range for p in keep),
               sum(cheb(t, c) <= r for c, r in on), k, t)
              for t, k in self.tiles_within(v, BUBBLE_STEPS, through=lambda n: n[:2] not in held).items()
              if k and t[:2] not in fire and t[:2] not in zone]
        if not ok:
            if self.bubble_stay != at:
                log(f"{what} at {at}: no tile out of their reach within {BUBBLE_STEPS} steps; staying")
            self.bubble_stay = at
            return False
        self.bubble_stay = None
        best = min(ok)[-1]
        label = f"out of {what}"
        h.doing("reposition", f"Stepping out of {what} to {best[0]},{best[1]}", best[:2])
        self.count(f"{name}_steps")
        log(f"{what} at {at}: stepping to {best[:2]}")
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * BUBBLE_STEPS,
                            max_route=2 * BUBBLE_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def out_of_fire(self, st) -> bool:
        """Standing in a bubble's reach or on an embalmer's puddle: out_of_pops. Standing on fire (fire_tiles): the
        nearest tile within FIRE_STEPS out of it and out of a Charge's reach, keeping the pets within --vet-range where
        one does; mid-channel too (playbook P3: the vet supplies don't root Logan, and heal the pets within --vet-range
        of him at the finish wherever he stepped: docs/NOTES.md "Vet channels and steps"). Until 2026-12-15 never
        mid-channel: live 17:23:55-24:01 (hunt-20261215-171318-3fd4) Logan stood on a pyromancer's fire field through a
        channel, six burns."""
        if self.out_of_pops(st):
            return True
        h = self.h
        fire = self.fire_tiles(st)
        field = h.mover.avoid.get("traps") or set()
        if not (fire or field) or (not FIRE_MID_CHANNEL and time.monotonic() < self.vet_busy_until) \
                or (p := tuple(h.pos(st)[:2])) not in fire and p not in field:
            return False
        v = self.view(st)
        if v.walk is None or v.pos[:2] not in fire and v.pos[:2] not in field:
            return False
        trapped = v.pos[:2] not in fire               # in a spike-trap field (trap_field): out by the fewest steps
        steps = TRAP_OUT_STEPS if trapped else FIRE_STEPS
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range]
        zone, held = self.charge_zone(st), self.held_tiles(st) if POPS_HELD else ()
        close = CASTER_CLOSE if POPS_UNSHOT else 0
        ok = [(k, any(cheb(t, p) > self.a.vet_range for p in keep), t) if trapped else
              (any(cheb(t, p) > self.a.vet_range for p in keep), self.casting_at(v, t, close) if POPS_UNSHOT else 0,
               k, t)
              for t, k in self.tiles_within(v, steps, through=lambda n: n[:2] not in held).items()
              if k and t[:2] not in fire and t[:2] not in zone]
        if not ok:
            return False
        best = min(ok)[-1]
        label = "out of the trap field" if trapped else "out of the fire"
        h.doing("reposition", f"Stepping {label} to {best[0]},{best[1]}", best[:2])
        self.count("trap_field_steps" if trapped else "fire_steps")
        log(f"standing in a trap field at {v.pos[:2]}: stepping out to {best[:2]}" if trapped else
            f"standing in fire at {v.pos[:2]}: stepping to {best[:2]}")
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, max_moves=2 * steps, max_route=2 * steps,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"out of the fire: {e}")
        return True

    def reposition(self, st) -> bool:
        """--reposition, in a fight: a tile within REPOSITION_STEPS that keeps the pets near us within
        --vet-range, out of every area hit's reach (area_zone, as bard_step), with a lower aggro.View.stand_score
        (fewer idle monsters that would see us, fewer casters in war mode with sight of us) by REPOSITION_GAIN; never
        mid-channel, unless a caster in war mode sees us within its spell reach: then mid-channel too and
        up to CASTER_STEPS (sim fight1949: a second banshee cast at Logan for 20 s, -20 every 3.4 s, while the
        pets killed the first and the vet channels kept him from stepping out of its sight)."""
        h, now = self.h, time.monotonic()
        if not self.a.reposition or now - self.reposition_t < REPOSITION_S:
            return False
        v = self.view(st)
        pw, at_us = (self.pets_war(st), self.shot_on(v)[0]) if REPOSITION_AT_PETS else ((), ())

        def spared(t) -> set:
            """The awake monsters whose shots go at the pets, not at us on `t` (REPOSITION_AT_PETS)."""
            return {m["serial"] for m in v.mobs if m["war"] and m["kind"] in AT_PETS and m["serial"] not in at_us
                    and not self.on_us_at([m], pw, t)} if pw else set()
        spare_here = spared(v.pos)
        casting = self.casting_at(v, v.pos, ignore=spare_here) > 0
        if now < self.vet_busy_until and not (casting and self.channel_for_us(st)):
            # mid-channel only when the channel heals us (a step keeps its heal on us but cuts its reach to the pets to 1:
            # sim, moving whenever a caster saw us mid-channel, pet-death runs 54 -> 76 of 144 on the zone crawl)
            return False
        self.reposition_t = now
        if v.walk is None or not v.engaged():
            return False
        pos = v.pos
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 1]
        clear, fire = ClearOf(merge_zones(self.area_zone(st), self.melee_zone(st))), self.fire_tiles(st)
        spaced = [m["pos"][:2] for m in v.mobs if m["war"]] + keep if self.a.vet_range >= SPACING_R + 1 else []
        steps = self.tiles_within(v, CASTER_STEPS if casting else REPOSITION_STEPS)
        here = v.stand_score(pos, spare_here)
        hit_by = self.casting_at(v, pos, ignore=spare_here)
        far = self.shy_beyond(v, pos, spare_here)
        volley = self.area_zone(st, True) if REPOSITION_NO_DEEPER else {}
        deep = self.zone_depth(volley, pos)
        loose = [m for m in v.mobs if m["war"] and (m["caster"] or m["ranged"]) and m["serial"] not in spare_here
                 and not self.pets_fight(st, m["serial"])] if REPOSITION_NO_NEARER else []
        close = CASTER_CLOSE if casting else 0
        best, best_s, best_c = None, here, None
        for t, k in steps.items():
            if k == 0 or not clear(t) or t[:2] in fire or any(cheb(t, p) > self.a.vet_range for p in keep) \
                    or any(cheb(t, n) < SPACING_R for n in spaced):       # spacing's rule: not onto the tank
                continue
            if self.zone_depth(volley, t) > deep \
                    or any(cheb(m["pos"], t) < min(cheb(m["pos"], pos), shot_r(m) + 1) for m in loose):
                continue
            spare = spared(t)
            s = v.stand_score(t, spare) + 0.3 * k
            if casting:
                # out of a casting caster's sight is worth the steps by itself (live 2026-10-19 19:54:39-57: a
                # blightmare 12 off cast at Logan for 18 s, 100 -> 4, while he stood vetting; one caster's sight is
                # stand_score 1.0, never REPOSITION_GAIN over a step's 0.3): fewer of them first, no more idle eyes.
                # Out of a shy one's reach counts though it still sees us there (stand_score counts its sight to 18;
                # it doesn't come on): live 2026-10-21 18:20:51-18:21:07 a blightmare 12 off cast at Logan for 16 s,
                # a step to 13 refused. Not for the others: they come on (sim, 144 runs: 43 with a death against 33)
                # a meleemage walks at us as it casts: of those, the tiles its spell won't reach from CASTER_CLOSE steps
                # nearer either first (live 2026-12-16 14:38:28-31, hunt-20261216-143248-b5b5: "reposition: ossuarian
                # embalmer ... 8 tiles off can cast at us here; to (5640, 1336)", 4 steps while it closed 8 -> 6, its
                # spell landed at the arrival, -20)
                c = self.casting_at(v, t, ignore=spare)
                if c < hit_by and v.stand_score(t, spare) - c - self.shy_beyond(v, t, spare) <= here - hit_by - far:
                    cc = self.casting_at(v, t, close, spare) if close else c
                    if best is None or (cc, c, s) < best_c:
                        best, best_s, best_c = t, s, (cc, c, s)
            elif s < best_s:
                best, best_s = t, s
        if best is None or (not casting and here - best_s < REPOSITION_GAIN):
            return False
        label = "to a better tile"
        h.doing("reposition", f"Stepping to {best[0]},{best[1]}: fewer eyes on us ({here:.0f} -> {best_s:.0f})", best[:2])
        self.count("los_moves")
        if casting:
            by = self.casters_at(v, pos, ignore=spare_here)
            self.left_shot.update((m["serial"], now) for m in by if not shot_sees(v, m, best))
            who = ", ".join(f"{m['kind']} 0x{m['serial']:08X} {cheb(m['pos'], pos)} tiles off" for m in by)
            log(f"reposition: {who} can cast at us here; to {best[:2]} ({hit_by} -> {best_c[1]} in reach"
                + (f", {best_c[0]} with a meleemage {CASTER_CLOSE} steps nearer" if close and best_c[0] > best_c[1] else "")
                + ")")
        try:
            n = 2 * (CASTER_STEPS if casting else REPOSITION_STEPS)
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=casting, max_moves=n, max_route=n, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"reposition: {e}")
        return True

    @staticmethod
    def casters_at(v, tile, close: int = 0, ignore=()) -> list[dict]:
        """Casters and ranged monsters in war mode (but those in `ignore`, serials) whose shot reaches `tile` (shot_sees):
        what can hit us there. `close`: a meleemage (it walks at us as it casts: aggro's `ai`) from `close` steps nearer
        us too (closer)."""
        return [m for m in v.mobs if m["war"] and (m["caster"] or m["ranged"]) and m["serial"] not in ignore
                and (shot_sees(v, m, tile) or (close and comes_casting(m)
                                               and shot_sees(v, dict(m, pos=closer(v, m, close)), tile)))]

    @staticmethod
    def casting_at(v, tile, close: int = 0, ignore=()) -> int:
        return len(Team.casters_at(v, tile, close, ignore))

    @staticmethod
    def shy_beyond(v, tile, ignore=()) -> int:
        """Shy casters and ranged monsters (aggro.shy) in war mode (but those in `ignore`, serials) that see `tile` beyond
        their reach: in stand_score's count (sight to los.MAX_DISTANCE), yet they shoot from where they stand and can't
        hit us there."""
        reach = {m["serial"] for m in Team.casters_at(v, tile)}.union(ignore)
        return sum(1 for m in v.mobs if m["war"] and m["shy"] and (m["caster"] or m["ranged"])
                   and m["serial"] not in reach and v.sees(m, tile, los.MAX_DISTANCE))

    def channel_for_us(self, st) -> bool:
        """The running vet channel is most likely healing us: our share of hits no higher than every live pet's
        within --vet-range (the supplies heal the most hurt of us; live 19:54:44-49 Logan 79 -> 30 and GraveRobber
        at 94 %: +31 to Logan at its finish)."""
        me = st["world"]["self"]
        if me.get("hits") is None:
            return False
        ours = self.h.frac(me)
        return all(ours <= p["frac"] for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range)

    def awake(self, serial: int, mob: dict) -> bool:
        """The monster `mob` is in war mode, or was within aggro.WAR_HOLD_S (ZONE_WAR_HOLD; war_seen, aggro.View's)."""
        return bool((mob.get("flags") or 0) & aggro.WAR) \
            or ZONE_WAR_HOLD and time.monotonic() - self.war_seen.get(serial, -1e9) < aggro.WAR_HOLD_S

    def still_hits(self, serial: int, mob: dict, kind: str) -> bool:
        """The monster `mob` is awake (awake), or one of CALM_HITS pacified by our song or in war mode within CALM_ZONE_S:
        its hit on everyone near it goes on without the flag (CALM_ZONE)."""
        if self.awake(serial, mob):
            return True
        if not CALM_ZONE or kind not in CALM_HITS:
            return False
        now = time.monotonic()
        return (self.effects.get(serial) or {}).get("calm", 0) > now \
            or now - self.war_seen.get(serial, -1e9) < CALM_ZONE_S

    def hit_reach(self, kind: str) -> int:
        """Tiles the hit of `kind` round itself reaches: AREA_HIT_R, or the distance it hit us from in this run
        (reach_watch's wider area_r), or a tile inside its keep (_AREA_HAND's)."""
        keep = self.area_r.get(kind, 0)
        return AREA_HIT_R.get(kind, keep - 1) if keep == AREA_R.get(kind) else keep - 1

    def struck_here(self, st, pos) -> dict:
        """{tile: the tiles its hit reaches + 1} of each hitter round itself (area_r, still_hits) whose hit reaches `pos`
        (hit_reach, not the wider keep)."""
        world, out = st["world"], {}
        labels = world.get("labels") or {}
        for s in self.zone_hitters(st):
            mob = world["mobiles"].get(f"0x{s:08X}") or {}
            kind = type_key(labels.get(f"0x{s:08X}") or mob.get("name"))
            if mob.get("x") is None or kind not in self.area_r or kind in self.chargers:
                continue
            c, r = (mob["x"], mob["y"]), self.hit_reach(kind)
            if cheb(pos, c) <= r:
                out[c] = max(out.get(c, 0), r + 1)
        return out

    def area_zone(self, st, far: bool = False) -> dict:
        """{(x, y): tiles to keep from it}: every monster in war mode in view whose hit lands on everyone
        near it (a charger: CHARGE_SAFE_R; AREA_R's), and each live pet beside one (the one it fights:
        a Charge lands next to it); each live pet within the reach of one whose hit lands on its target and everyone near
        that one (target_zone; `far`: with its rare hits too where their reach is wider than --vet-range, the zone
        stand_off keeps us out of between the dip's steps in); each tile of an awake sprayer's frontal cone
        (spray_tiles) at 1, a SPRAY_BAND one's own tile at SPACING_R; each tile a ground mark named (mark_tiles: a
        scorch's wind-up, a blightwalker's gore, the default's unknown pieces) at its reach + 1; the tile of a monster
        that made an unknown emote (emote_tiles, the default) at DEFAULT_EMOTE_R + 1. AREA_R's as this run has them
        (area_r: wider where a hit reached farther)."""
        import threats
        world = st["world"]
        labels = world.get("labels") or {}
        pets = [p for p in self.pets(st) if not p["dead"]]
        zone = {}
        for _s, mob, kind, cone in self.sprayers(st):
            for t in cone:
                zone.setdefault(t, 1)
            if kind in SPRAY_BAND:
                # its line starts beside it and it turns to whoever it fights: not beside it either (the stand-off's
                # nearest tile off its line was the one beside it, simulator test_cavernam_crag_wave)
                zone[(mob["x"], mob["y"])] = max(zone.get((mob["x"], mob["y"]), 0), SPACING_R)
            if kind in SPRAY_NEAR:
                # its hit lands round itself too, whatever it faces (the earth elemental's slam: 27 of 27 within 2)
                zone[(mob["x"], mob["y"])] = max(zone.get((mob["x"], mob["y"]), 0), SPRAY_NEAR[kind])
        for t, r in self.target_zone(st, far).items():
            zone[t] = max(zone.get(t, 0), r)
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if not self.still_hits(s, mob, kind):
                continue
            r = CHARGE_SAFE_R if kind in self.chargers else self.area_r.get(kind)
            if r is None:
                continue
            c = (mob["x"], mob["y"])
            for t in [c] + [(p["x"], p["y"]) for p in pets if cheb((p["x"], p["y"]), c) <= PET_NEAR]:
                zone[t] = max(zone.get(t, 0), r)
            if CHARGE_KEEP and kind in self.chargers:
                # its Charge lands on any pet within its jump, its cue too late for our step (CHARGE_KEEP)
                for p in pets:
                    if cheb((p["x"], p["y"]), c) <= CHARGE_JUMP:
                        t = (p["x"], p["y"])
                        zone[t] = max(zone.get(t, 0), CHARGE_R.get(kind, TELEGRAPHED[TEXT_CHARGES][1]) + 1)
            if kind in AREA_FAR and kind not in self.chargers:
                zone[c] = max(zone[c], AREA_FAR[kind])     # its far ring round itself (the wail's 4 tiles)
        for tile, r in self.landing_zone(st).items():
            zone[tile] = max(zone.get(tile, 0), r)
        return zone

    def landing_zone(self, st, cones: list | None = None) -> dict:
        """area_zone's hits due within seconds, {(x, y): tiles to keep from it}: an apparition's blink (blink_tiles), a
        wound-up hit (windup_hits) and a ground mark (mark_tiles) at reach + 1, an unknown or known emote's tiles
        (emote_tiles, target_emote_tiles); and each tile of `cones` (sprayers' cones: sprayers) at 1."""
        zone = {}
        for _s, _mob, _kind, cone in cones or ():
            for t in cone:
                zone.setdefault(t, 1)
        for tile, r in self.blink_tiles(st).items():
            zone[tile] = max(zone.get(tile, 0), r)
        for _s, tile, reach, _left, _text in self.windup_hits(st):
            zone[tile] = max(zone.get(tile, 0), reach + 1)
        for tile, (r, _name, _left) in self.mark_tiles().items():
            zone[tile] = max(zone.get(tile, 0), r + 1)
        for tile, r in self.emote_tiles(st).items():
            zone[tile] = max(zone.get(tile, 0), r)
        for tile, r in self.target_emote_tiles(st).items():
            zone[tile] = max(zone.get(tile, 0), r)
        return zone

    def zone_hitters(self, st) -> set:
        """Serials of the monsters in war mode in view whose area hits make area_zone's charge and target zones
        (chargers, AREA_R's, TARGET_AREA's), and of those whose unknown emote makes one (emote_tiles)."""
        import threats
        world = st["world"]
        labels = world.get("labels") or {}
        out = set(self.emotes) | set(self.target_emotes)
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if not self.still_hits(s, mob, kind):
                continue
            if kind in self.chargers or kind in self.area_r or kind in TARGET_AREA \
                    or (DIP and kind in TARGET_AREA_FAR) or (PLAYER_AREA_ON and kind in PLAYER_AREA):
                out.add(s)
        return out

    # ------------------------------------------------------------ defaults for the unknown (DEFAULT_*)
    def default_event(self, st, key: str, data: dict):
        """A default's firing in the run's events (Memory.job_event "hunt" / "default"), once a class a run: what the
        run review reads to make a rule of it or to call it flavour (sim/default_scan.py --write)."""
        if key in self.default_said:
            return
        self.default_said.add(key)
        self.h.memory.job_event("hunt", "default", data, **self.h._where(st))

    def awake_near(self, st, r: int = DEFAULT_AWAKE_R) -> tuple | None:
        """(distance, creature type) of the nearest monster in war mode within `r` of us, else None."""
        import threats
        world, pos, best = st["world"], self.h.pos(st), None
        labels = world.get("labels") or {}
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None \
                    or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            d = cheb(pos, (mob["x"], mob["y"]))
            if d <= r and (best is None or d < best[0]) and combat.attackable(world, key)[0]:
                best = (d, type_key(labels.get(key) or mob.get("name")))
        return best

    def target_action(self, st, s: int, cue: tuple, kind: str, now: float, et: float):
        """spray_watch's part at monster `s`'s animation `cue` ("action", n) at event time `et` that TARGET_EMOTES has
        for its `kind` (the boiler's cast): as a target emote (target_emote_tiles), each live pet within its reach a zone
        till the hit. One CUE_TILES has (the silicite's shards, its frames sent over and over for 1.5 s): at the cast's
        first frame the tiles of ours within its reach, Logan's own among them, held as they are (cue_tiles), logged
        each cast; with CUE_TILE_THEN those we stood on from CUE_TILE_BACK_S before `et` up to it too."""
        self.target_emotes[s] = (now, cue, kind)
        if CUE_TILE and (cue, kind) in CUE_TILES:
            reach, keep, window = TARGET_EMOTES[cue][kind]
            old = self.cue_tiles.get(s)
            m = st["world"]["mobiles"].get(f"0x{s:08X}") or {}
            if (old is None or now - old[0] > window) and m.get("x") is not None:
                c, me = (m["x"], m["y"]), tuple(self.h.pos(st)[:2])
                pets = [p for p in self.pets(st) if not p["dead"]]
                ours = [me] + [(p["x"], p["y"]) for p in pets]
                if CUE_TILE_THEN:
                    # where we and the pets stood when it came, not where the tick reads it: the snapshots from
                    # CUE_TILE_BACK_S before its event time up to it, and the last one before those (our tile then)
                    snaps = [h for h in self.pos_hist if h[0] <= et]
                    then = [h for h in snaps if h[0] >= et - CUE_TILE_BACK_S] + snaps[-1:]
                    ours = [h[1] for h in then] + [h[2][p["serial"]] for h in then for p in pets
                                                   if p["serial"] in h[2]] + ours
                tiles = tuple(dict.fromkeys(t for t in ours if cheb(t, c) <= reach))
                self.cue_tiles[s] = (now, cue, kind, tiles)
                if tiles:
                    self.count("cue_tiles")
                    log(f"the {kind} 0x{s:08X} {cheb(me, c)} off winds up (action {cue[1]}): its hits land round the "
                        f"tile its target stands on now and stay there ({', '.join(map(str, tiles))}"
                        f"{', ours among them' if me in tiles else ''}); {keep}+ off them for {window:.1f} s")
            return
        if s in self.target_emote_seen:
            return                        # logged once a monster, as the emotes
        self.target_emote_seen.add(s)
        reach, keep, window = TARGET_EMOTES[cue][kind]
        log(f"the {kind} 0x{s:08X} winds up (action {cue[1]}): its hit lands on the pet it takes and each of us within "
            f"{keep - 1} of it in {window:.1f} s or less; {keep}+ off the pets within {reach} of it till then")

    def emote_watch(self, st, s: int, text: str, now: float, et: float):
        """update's part for the emote defaults, at a hostile creature's emote heard at event time `et`. A known
        special's with a delay and a radius (SPECIAL_EMOTES) is kept for reach_watch (DEFAULT_REACH). One no rule knows
        (unknown_emote) from within DEFAULT_EMOTE_D of us makes its tile an area hitter's for DEFAULT_EMOTE_S
        (DEFAULT_EMOTE; emote_tiles): playbook P1, "a monster by you announcing something" is a warning whatever it
        turns out to be, and P23, a stranger is dangerous until seen otherwise."""
        if not text.endswith("*"):
            return
        world, key = st["world"], f"0x{s:08X}"
        mob = world["mobiles"].get(key)
        if (mob is None or mob.get("x") is None) and TARGET_EMOTE and s not in self.h.dead \
                and (kind := next((k for tx, k in TARGET_SELF if tx == text), None)) is not None:
            # gone from view by the time the tick reads it (the packed snow rolls off at its '*packs snow*'): the emote
            # names its kind, and our tile is kept (target_emote_tiles)
            self.target_emotes[s] = (now, text, kind)
            log(f"the {kind} 0x{s:08X} says {text} and is out of view: off our tile")
            return
        if mob is None or mob.get("x") is None or s in self.h.dead or not combat.attackable(world, key)[0]:
            return
        kind = type_key((world.get("labels") or {}).get(key) or mob.get("name"))
        if DEFAULT_REACH and (SPECIAL_EMOTES.get(text) or {}).get(kind, (None, None))[0] is not None:
            self.cues[s] = (et, text, kind)
        if kind in CLOCK_AREA and text == CLOCK_AREA[kind][1]:
            self.clock_t[s] = now - heard_age(et)
        if TARGET_EMOTE and kind in TARGET_EMOTES.get(text, {}):
            self.target_emotes[s] = (now, text, kind)
            if s not in self.target_emote_seen:
                self.target_emote_seen.add(s)
                reach, keep, window = TARGET_EMOTES[text][kind]
                log(f"the {kind} 0x{s:08X} says {text}: its hit lands on the one of us it targets and each of us "
                    f"within {keep - 1} of that one in {window:.1f} s or less; {keep}+ off the pets within {reach} of "
                    f"it till then")
        if not DEFAULT_EMOTE or not unknown_emote(text):
            return
        d = cheb(self.h.pos(st), (mob["x"], mob["y"]))
        if d > DEFAULT_EMOTE_D:
            return
        self.emotes[s] = (now, text)
        self.count("default_emote")
        log(f"default (P1, P23): the {kind} 0x{s:08X} {d} off says {text}, an emote no rule knows: its tile an area "
            f"hit's of radius {DEFAULT_EMOTE_R} for {DEFAULT_EMOTE_S:g} s")
        self.default_event(st, f"emote:{kind}:{aggro.emote_key(text)}",
                           {"default": "emote", "type": kind, "emote": aggro.emote_key(text), "dist": d,
                            "radius": DEFAULT_EMOTE_R, "seconds": DEFAULT_EMOTE_S})

    def dig_heard(self, st, s: int, text: str, et: float, now: float):
        """spray_watch's part at a hostile creature's dig emote (DIG_MARKS) of event time `et`: its marks (dig_mark). Gone
        from view or not yet named by the time it is read (DIG_GONE): the kind its label or the emote's widest digger."""
        world, key = st["world"], f"0x{s:08X}"
        mob = world["mobiles"].get(key)
        there = mob is not None and mob.get("x") is not None
        label = type_key((world.get("labels") or {}).get(key) or (mob or {}).get("name")) or self.kind_seen.get(key)
        known = label in DIG_MARKS[text]
        if s in self.h.dead or (there and not combat.attackable(world, key)[0]) or not ((there and known) or DIG_GONE):
            return
        kind = label if known else max(DIG_MARKS[text], key=lambda k: DIG_MARKS[text][k][1:])
        self.dig_mark(st, s, mob if there else None, kind, text, now - heard_age(et), et)

    def dig_watch(self, st):
        """spray_watch's part for a DIG_LOCK dig: once it has gone under (its `lock_s` after the emote) a ground mark on
        each tile of ours within its reach as we stood at that moment, DIG_LOCK_PAD either side (pos_hist)."""
        now = time.time()
        for s, d in list(self.digs.items()):
            lock = d["et"] + d["lock"]
            if s in self.h.dead:
                del self.digs[s]
                continue
            if now < lock:
                continue
            snaps = list(self.pos_hist)
            then = [h for h in snaps if h[0] < lock - DIG_LOCK_PAD][-1:]
            near = [h for h in snaps if abs(h[0] - lock) <= DIG_LOCK_PAD]
            then += near or [h for h in snaps if h[0] > lock][:1]
            pets = [p["serial"] for p in self.pets(st) if not p["dead"]]
            ours = [h[1] for h in then] + [h[2][p] for h in then for p in pets if p in h[2]]
            fresh = [t for t in dict.fromkeys(ours) if t not in d["tiles"]
                     and (d["c"] is None or cheb(t, d["c"]) <= d["reach"])]
            if fresh:
                self.dig_place(st, s, d["kind"], d["c"], fresh, d["at"], quiet=bool(d["tiles"]))
                d["tiles"] += fresh
            if now > lock + DIG_LOCK_PAD:
                del self.digs[s]

    def dig_hold(self, st) -> bool:
        """stand_off's wait for a dig heard whose digger has not gone under yet (DIG_LOCK, half a second at most): a step
        off before that only moves its mark along. Not with another hit due on us (landing). True when we waited."""
        left = min((d["et"] + d["lock"] - time.time() for d in self.digs.values()), default=0.0)
        if left <= 0 or self.landing(st, self.h.pos(st)):
            return False
        time.sleep(left + 0.01)
        return True

    def dig_mark(self, st, s: int, mob: dict | None, kind: str, text: str, at: float, et: float | None = None):
        """dig_heard's part at a dig's emote (DIG_MARKS: the radiant burrowbug's '*digs*') heard at monotonic `at`
        (event time `et`): the tile of each of ours within its reach (ours and each live pet's, now and as we stood at
        the emote: pos_hist) a ground mark of its radius (mark_t, mark_tiles) for its lead: it comes up on one of them
        with its hit. `mob` None: gone under before the tick read it (DIG_GONE), every one of those tiles. A DIG_LOCK
        kind's: the tiles we stand on as it goes under instead (dig_watch)."""
        reach, r, _lead = DIG_MARKS[text][kind]
        if (lock := DIG_LOCK.get((text, kind))) is not None:
            self.digs[s] = {"et": et or time.time(), "at": at, "lock": lock, "kind": kind, "reach": reach, "tiles": [],
                            "c": (mob["x"], mob["y"]) if mob is not None else None}
            return
        me = tuple(self.h.pos(st)[:2])
        pets = [p for p in self.pets(st) if not p["dead"]]
        ours = [me] + [(p["x"], p["y"]) for p in pets]
        if DIG_GONE and et is not None:
            snaps = [h for h in self.pos_hist if h[0] <= et]
            then = [h for h in snaps if h[0] >= et - CUE_TILE_BACK_S] + snaps[-1:]
            ours = [h[1] for h in then] + [h[2][p["serial"]] for h in then for p in pets if p["serial"] in h[2]] + ours
        c = (mob["x"], mob["y"]) if mob is not None else None
        tiles = list(dict.fromkeys(t for t in ours if c is None or cheb(t, c) <= reach))
        if tiles:
            self.dig_place(st, s, kind, c, tiles, at)

    def dig_place(self, st, s: int, kind: str, c: tuple | None, tiles: list, at: float, quiet: bool = False):
        """The ground marks of a dig heard at monotonic `at` on `tiles`, logged once a dig (`quiet`: its later ones)."""
        name, me = f"{kind}'s dig", tuple(self.h.pos(st)[:2])
        r = GROUND_MARKS[name][3]
        for t in tiles:
            self.mark_t[t] = (at, name)
        if quiet:
            return
        self.count("dig_marks")
        log(f"the {kind} 0x{s:08X} {'gone, ' if c is None else f'{cheb(c, me)} off '}digs: it comes up on the tile of "
            f"the one of us it targets ({', '.join(map(str, tiles))}) in {GROUND_MARKS[name][5]}, hitting each of us "
            f"within {r}; {r + 1}+ off them till then")

    def trap_seen(self, st, tile=None):
        """spray_watch's part at a spike trap gone off: `tile` (from the spikes' art), else our own, is a trap's,
        remembered for this character's runs (the store's job_events `hunt` / `trap`) and routed round (traps_avoid)."""
        if tile is None:
            pos = self.h.pos(st)
            if pos is None:
                return
            tile = tuple(pos[:2])
        if tile not in self.traps:
            self.traps.add(tile)
            self.h.memory.job_event("hunt", "trap", {"x": tile[0], "y": tile[1]}, **self.h._where(st))
            log(f"spike trap at {tile}: its tile and those within {TRAP_R} kept off by the routes from here on "
                f"({len(self.traps)} known)")
        self.traps_avoid()

    def scout_trap(self, st, tile, now: float):
        """spray_watch's part at a scout's trap marker (SCOUT_TRAP_ART in SCOUT_TRAP_HUES): its tile kept off by the
        routes for SCOUT_TRAP_S (scout_traps_avoid)."""
        if tile not in self.scout_traps:
            log(f"a scout's spike trap at {tile}: kept off by the routes for {SCOUT_TRAP_S / 60:.0f} min")
            self.count("scout_traps")
        self.scout_traps[tile] = now + SCOUT_TRAP_S
        self.scout_traps_avoid(now)

    def scout_trap_spent(self, st):
        """A scout's trap set off (TEXT_TRAP with SCOUT_TRAP_TEXT): the one under us or beside us is spent."""
        pos = self.h.pos(st)
        if pos is None:
            return
        near = [t for t in self.scout_traps if cheb(t, pos) <= 1]
        for t in near:
            del self.scout_traps[t]
        log(f"a scout's spike trap set off at {tuple(pos[:2])}: spent" + (f" (its marker {near[0]})" if near else
                                                                          " (its marker not seen)"))
        self.scout_traps_avoid(time.monotonic())

    def scout_traps_avoid(self, now: float):
        """The scouts' traps not yet forgotten as the fixed ones are (traps_avoid): walls to the routes but as their goal,
        never a tile to stand on (tiles_within)."""
        for t in [t for t, until in self.scout_traps.items() if until <= now]:
            del self.scout_traps[t]
        self.h.mover.traps = set(self.traps) | set(self.scout_traps)

    def traps_load(self, st):
        """The spike traps this character set off before (trap_seen): routed round from the start. Every facet's (the run
        starts at home; a trap's tile elsewhere only costs a route there a bend). And the blood traps' pools in view
        now (blood_pool): the events before the setup are history to spray_watch."""
        self.traps |= TRAPS_KNOWN
        for e in self.h.memory.job_events("hunt", char_serial=self.h.me(st)):
            if e["kind"] == "trap" and e["x"] is not None:
                self.traps.add((e["x"], e["y"]))
        if self.traps:
            log(f"spike traps known: {len(self.traps)}; the routes keep off them")
            self.traps_avoid()
        if BLOOD_TRAPS:
            now = time.monotonic()
            for it in st["world"]["items"].values():
                if it.get("graphic") in BLOOD_POOL_ART and it.get("hue") == BLOOD_POOL_HUE \
                        and it.get("x") is not None and not it.get("container"):
                    self.blood_pool((it["x"], it["y"]), now)

    def blood_pool(self, tile, now: float):
        """spray_watch's part at a blood trap's pool (BLOOD_POOL_ART in BLOOD_POOL_HUE): the tiles within BLOOD_TRAP_R
        of it a trap field's for BLOOD_TRAP_S from now (traps_avoid)."""
        if tile not in self.blood_pools:
            log(f"a blood trap's pool at {tile}: its tiles within {BLOOD_TRAP_R} kept off by the routes for "
                f"{BLOOD_TRAP_S / 60:.0f} min")
            self.count("blood_pools")
        new = tile not in self.blood_pools
        self.blood_pools[tile] = now + BLOOD_TRAP_S
        if new:
            self.traps_avoid()

    def blood_hit(self, tile, now: float):
        """spray_watch's part at a blood trap gone off (BLOOD_PULSE_ART BLOOD_PULSE_OFF east and south of one of ours):
        every tile within BLOOD_PULSE_R of the one it hit a trap field's for BLOOD_PULSE_S (traps_avoid)."""
        if tile not in self.blood_hits:
            log(f"a blood trap went off on {tile}: the tiles within {BLOOD_PULSE_R} of it kept off by the routes for "
                f"{BLOOD_PULSE_S:.0f} s")
            self.count("blood_hits")
        new = tile not in self.blood_hits
        self.blood_hits[tile] = now + BLOOD_PULSE_S
        if new:
            self.traps_avoid()

    def blood_expire(self, now: float):
        old = [t for t, until in self.blood_pools.items() if until <= now]
        gone = [t for t, until in self.blood_hits.items() if until <= now]
        for t in old:
            del self.blood_pools[t]
        for t in gone:
            del self.blood_hits[t]
        if old or gone:
            self.traps_avoid()

    def traps_avoid(self):
        self.h.mover.traps = set(self.traps) | set(self.scout_traps)
        self.h.mover.avoid["traps"] = (trap_field(self.traps) - TRAPS_SAFE) | square(self.blood_pools, BLOOD_TRAP_R) \
            | square(self.blood_hits, BLOOD_PULSE_R)

    def target_emote_tiles(self, st) -> dict:
        """{pet tile: tiles to keep from it} for each live pet within the reach of a monster in view whose TARGET_EMOTES
        emote came within its window (emote_watch): where its hit may land. A CUE_TILES one's: the tiles of ours in its
        reach at its first frame, Logan's own among them (cue_tiles)."""
        if not self.target_emotes:
            return {}
        now, mobs, out = time.monotonic(), st["world"]["mobiles"], {}
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        for s, (t, text, kind) in self.target_emotes.items():
            reach, keep, window = TARGET_EMOTES[text][kind]
            m = mobs.get(f"0x{s:08X}")
            gone = m is None or m.get("x") is None
            if (gone and (text, kind) not in TARGET_SELF) or s in self.h.dead or now - t > window:
                continue
            if CUE_TILE and (text, kind) in CUE_TILES:
                # where ours stood at its first frame, not where the pets are now; from that frame its window
                ct = self.cue_tiles.get(s)
                for p in ct[3] if ct is not None and now - ct[0] <= window else ():
                    out[p] = max(out.get(p, 0), keep)
                continue
            us = tuple(self.h.pos(st)[:2])
            if gone:
                # out of the client's world since its cue (the packed snow rolls: 'left the client's world' 0-1 s after
                # '*packs snow*'): it came from within view, so our tile is kept
                out[us] = max(out.get(us, 0), keep)
                continue
            for p in pets + ([us] if (text, kind) in TARGET_SELF else []):
                if cheb(p, (m["x"], m["y"])) <= reach:
                    out[p] = max(out.get(p, 0), keep)
        return out

    def shot_watch(self, st, s: int, et: float):
        """update's part at an effect sent from monster `s` onto us at event time `et` (a bolt, a fireball): a caster
        or ranged monster whose shot our sight model (shot_sees) says doesn't reach our tile from its tile has shown it
        does. Judged where both stood when it was sent (pos_hist within SHOT_SEEN_S of `et`, and now): any of those
        pairs in its shot by the model is no error (a step out of reach while it flew; simulator, Mount Petram's
        fight1455 seed 1: a witch harpy's spell sent at 16 seen at 17). Playbook P2 ("a hit from beyond what we believed
        means the belief is wrong"), P24: the pair counts as in its shot from here on (shot_seen, read by aggro.View),
        so the cover walks on out of it. Live 2026-12-15 17:23:49-24:08 (hunt-20261215-171318-3fd4): "cover: ... to
        (5668, 1071), out of its shot", then the pyromancer 6 off sent its fireball at him there (-23 and its field's
        burns) and 'All Kill' at it got "cannot be seen"; he stayed 18 s (run review, finding 3)."""
        if not SHOT_WATCH:
            return
        v = self.view(st)
        m = next((m for m in v.mobs if m["serial"] == s), None)
        if m is None or v.walk is None or not (m["caster"] or m["ranged"]):
            return
        then = [(h[1], h[2][s]) for h in self.pos_hist if abs(h[0] - et) <= SHOT_SEEN_S and s in h[2]]
        self.shot_us[(s, tuple(v.pos[:2]))] = (tuple(m["pos"][:2]), time.monotonic())
        if any(shot_sees(v, {**m, "pos": (at[0], at[1], m["pos"][2])}, us) for us, at in then) \
                or shot_sees(v, m, v.pos):
            return
        pair = (s, tuple(m["pos"][:2]), tuple(v.pos[:2]))
        if pair in self.shot_seen:
            return
        self.shot_seen.add(pair)
        self.count("shot_seen")
        log(f"shot at here: the {m['kind']} 0x{s:08X} at {pair[1]} hit us on {pair[2]}, a tile our sight model had "
            f"out of its shot; in its shot from here on")

    def far_watch(self, st):
        """update's part for FAR_SHOT at a number over us: nothing within FAR_SHOT_R - 1, no shot our model has on our
        tile, and one awake caster or ranged monster in view FAR_SHOT_R or more off: its tile and ours are in its shot
        from here on (shot_seen), logged once a pair."""
        if not FAR_SHOT:
            return
        v = self.view(st)
        if v.walk is None or tuple(v.pos[:2]) in self.fire_tiles(st) or (st["world"].get("self") or {}).get("poisoned"):
            return
        if any(cheb(m["pos"], v.pos) < FAR_SHOT_R for m in v.mobs):
            return
        shooters = [m for m in v.mobs if m["war"] and (m["caster"] or m["ranged"])]
        if len(shooters) != 1 or shot_sees(v, shooters[0], v.pos):
            return
        m = shooters[0]
        pair = (m["serial"], tuple(m["pos"][:2]), tuple(v.pos[:2]))
        if pair in self.shot_seen:
            return
        self.shot_seen.add(pair)
        self.count("shot_seen_far")
        log(f"shot at here: a number on us with the {m['kind']} 0x{m['serial']:08X} at {pair[1]} the one shooter in view, "
            f"{cheb(m['pos'], v.pos)} off, nothing nearer; our tile {pair[2]} in its shot from here on")

    def emote_tiles(self, st) -> dict:
        """{(x, y): DEFAULT_EMOTE_R + 1} for each monster in view that made an unknown emote within DEFAULT_EMOTE_S
        (emote_watch): where it stands now."""
        if not self.emotes:
            return {}
        now, mobs, out = time.monotonic(), st["world"]["mobiles"], {}
        for s, (t, _text) in self.emotes.items():
            m = mobs.get(f"0x{s:08X}")
            if m is not None and m.get("x") is not None and s not in self.h.dead and now - t <= DEFAULT_EMOTE_S:
                out[(m["x"], m["y"])] = DEFAULT_EMOTE_R + 1
        return out

    def _pos_snap(self, st):
        if (pos := self.h.pos(st)) is not None:
            if not self.trail or self.trail[-1] != tuple(pos[:2]):
                self.trail.append(tuple(pos[:2]))
            mobs = st["world"]["mobiles"]
            labels = st["world"].get("labels") or {}
            for k, m in mobs.items():
                if k not in self.kind_seen and (kind := type_key(labels.get(k) or m.get("name"))):
                    self.kind_seen[k] = kind
            self.pos_hist.append((time.time(), tuple(pos[:2]),
                                  {serial_of(k): (m["x"], m["y"]) for k, m in mobs.items() if m.get("x") is not None}))

    def reach_watch(self, st, et: float, amount: int = 0):
        """update's part for DEFAULT_REACH, at a number `-amount` over us at event time `et`: a monster whose known
        emote (cues: emote_watch) came its special's delay before, standing farther off than the radius believed for its
        type and no more than DEFAULT_REACH_MAX beyond it. Playbook P2: "A hit from beyond what we believed means the
        belief is wrong: widen it now, in the run": the type's keep (area_r) is the distance seen + 1 from here on,
        logged and written to the run's events once a distance. A type whose radius no fight stands out of (beyond
        AREA_MAX_R, none in area_r: the phantasm's lament) is logged and written the same; the caster rules keep us
        from those."""
        # a bleed tick (<= 15) running from an earlier hit isn't a burst landing now (every burst in SPECIAL_EMOTES is
        # 22+; minimum 16 clears bleeds/poisons without a per-monster floor)
        if 0 < amount <= 15:
            return
        world, pos = st["world"], self.h.pos(st)
        for s, (t, text, kind) in list(self.cues.items()):
            delay, radius = SPECIAL_EMOTES[text][kind]
            if et - t > delay + DEFAULT_REACH_LATE_S:
                del self.cues[s]
                continue
            mob = world["mobiles"].get(f"0x{s:08X}")
            if et - t < delay - DEFAULT_REACH_EARLY_S or mob is None or mob.get("x") is None:
                continue
            # pos may be a step farther after the hit (mid-walk, step cadence 0.2 s): take the minimum over every
            # snapshot from 0.35 s before the hit up to now
            d = cheb(pos, (mob["x"], mob["y"]))
            near_snaps = [cheb(h[1], h[2][s]) for h in self.pos_hist if et - 0.35 <= h[0] <= et + 0.35 and s in h[2]]
            if near_snaps:
                d = min(d, *near_snaps)
            kept = kind in self.area_r
            believed = self.reach.get(kind, self.area_r[kind] - 1 if kept else radius)
            if not believed < d <= believed + DEFAULT_REACH_MAX:
                continue
            self.reach[kind] = d
            if kept:
                self.area_r[kind] = d + 1
            self.count("default_reach")
            log(f"default (P2): the {kind}'s {text} hit us {d} off, past its radius {believed}: "
                + (f"radius {d}, keeping {d + 1} off it for this run" if kept else
                   f"radius {d} for this run; no rule stands out of a reach beyond {AREA_MAX_R}"))
            self.h.memory.job_event("hunt", "reach", {"type": kind, "emote": text, "dist": d, "radius": believed,
                                                      "keep": d + 1 if kept else None, "serial": f"0x{s:08X}"},
                                    **self.h._where(st))

    def ground_place(self, st, now: float):
        """Our tile for the ground default: a jump of more than DEFAULT_JUMP_TILES since the last look (a gate, a
        recall, a level's stairs) is remembered DEFAULT_JUMP_S: what shows round us then was there already."""
        pos = tuple(self.h.pos(st)[:2])
        jumped = self.jump[0] is None or cheb(self.jump[0], pos) > DEFAULT_JUMP_TILES
        self.jump = (pos, now if jumped else self.jump[1])

    def ground_event(self, st, e: dict, s, et: float, now: float):
        """spray_watch's part for DEFAULT_GROUND at an item, a delete or a number: a ground item seen for the first
        time is a piece (ground_piece); a number over anyone is kept for ground_volley's quiet."""
        ev, world = e.get("ev"), st["world"]
        if s is None:
            return
        if ev in ("delete", "prune"):
            self.ground_known.discard(s)
        elif ev == "speech_heard":
            text = e.get("text") or ""
            if text.startswith("-") and text[1:].isdigit():
                m = world["mobiles"].get(f"0x{s:08X}")
                tile = tuple(self.h.pos(st)[:2]) if s == self.h.me(st) else \
                    (m["x"], m["y"]) if m is not None and m.get("x") is not None else None
                if tile is not None:
                    self.ground_numbers.append((et, tile))
                    if len(self.ground_numbers) > 128:
                        del self.ground_numbers[:64]
        elif e.get("container") is None and s not in self.ground_known:
            self.ground_known.add(s)
            it = world["items"].get(f"0x{s:08X}")
            if it is not None and it.get("x") is not None and it.get("container") is None:
                self.ground_piece(st, "art", it.get("graphic"), it.get("hue"), (it["x"], it["y"]), et, now)

    def p24_event(self, st, e: dict, s: int, et: float, now: float):
        """DEFAULT_P24 at an item or a number (spray_watch): a ground item put down on our tile or a number over us is
        kept DEFAULT_P24_ART_S; a pair of them on one tile (the item DEFAULT_P24_ART_S before the number to
        DEFAULT_P24_LAG_S after it) with an awake REPEAT_BURSTS monster within its reach makes that tile a ground mark of
        its radius for the rest of its repeats (mark_t: the stand-off steps off it first)."""
        world, pos = st["world"], tuple(self.h.pos(st)[:2])
        if e["ev"] == "speech_heard":
            text = e.get("text") or ""
            if s != self.h.me(st) or not (text.startswith("-") and text[1:].isdigit()):
                return
            self.p24_hits = [h for h in self.p24_hits if et - h[0] <= DEFAULT_P24_ART_S] + [(et, pos, int(text[1:]))]
        else:
            it = world["items"].get(f"0x{s:08X}")
            if e.get("container") is not None or it is None or it.get("x") is None or it.get("container") is not None \
                    or (it["x"], it["y"]) != pos or it.get("graphic") == combat.CORPSE_GRAPHIC:
                return
            self.p24_art = [a for a in self.p24_art if et - a[0] <= DEFAULT_P24_ART_S] + [(et, pos, it.get("graphic"))]
        hit = next(((h, a) for h in self.p24_hits for a in self.p24_art
                    if h[1] == a[1] and -DEFAULT_P24_LAG_S <= h[0] - a[0] <= DEFAULT_P24_ART_S), None)
        if hit is None or hit[0][1] in self.mark_tiles():
            return
        (_th, tile, amount), (_ta, _tile, graphic) = hit
        v = self.view(st)
        near = min(((cheb(m["pos"], tile), m) for m in v.mobs if m["war"] and m["kind"] in REPEAT_BURSTS
                    and cheb(m["pos"], tile) <= REPEAT_BURSTS[m["kind"]][0]), key=lambda c: c[0], default=None)
        if near is None:
            return
        d, m = near
        _reach, radius, rest, n = REPEAT_BURSTS[m["kind"]]
        self.p24_hits, self.p24_art = [], []
        self.mark_t[tile] = (now, f"{m['kind']}'s repeats")
        self.count("default_p24")
        log(f"default (P24): -{amount} on us with ground art 0x{graphic or 0:04X} on our tile {tile}, the awake "
            f"{m['kind']} 0x{m['serial']:08X} {d} off (its hit comes {n} times, round its target): our tile a ground "
            f"mark of reach {radius} for {rest:.1f} s, off it before anything else")
        self.default_event(st, f"p24:{m['kind']}", {"default": "p24", "type": m["kind"], "graphic": graphic,
                                                   "amount": amount, "dist": d, "reach": radius, "seconds": rest})

    def ground_piece(self, st, kind: str, graphic, hue, tile, et: float, now: float):
        """A piece of tinted art put down or a moving location effect's end (`kind` "art" / "fx") at event time `et`:
        one of an unknown hue (unknown_ground) within DEFAULT_GROUND_LOOK of us, not just after a jump of ours, is kept
        for ground_judge; one of a hue whose volley was taken for a warning within DEFAULT_GROUND_S is a mark at once."""
        if not unknown_ground(kind, graphic, hue) or now - self.jump[1] < DEFAULT_JUMP_S \
                or cheb(tile, self.h.pos(st)) > DEFAULT_GROUND_LOOK:
            return
        if self.ground_hot.get((kind, hue), -1e9) > now:
            self.mark_t[tuple(tile)] = (now, "unknown")
        else:
            self.ground_new.setdefault((kind, hue), []).append((et, tuple(tile), graphic))

    def ground_judge(self, st, now: float):
        """DEFAULT_GROUND's verdict on the pieces kept (ground_new), once a hue's first is DEFAULT_GROUND_SETTLE_S old:
        the default's shape (ground_volley) with an awake monster within DEFAULT_AWAKE_R makes every piece's tile a
        ground mark "unknown" (mark_tiles: the stand-off steps off it by its own tile choice, no walk goes beside it,
        the routes bend round it) for DEFAULT_GROUND_S, and the hue hot that long (ground_piece). Playbook P1: ground
        that changes under you is a warning whatever it turns out to be. A first piece no volley formed round within
        DEFAULT_GROUND_VOLLEY_S is dropped."""
        if not self.ground_new:
            return
        t, pos = time.time(), tuple(self.h.pos(st)[:2])
        for key, pieces in list(self.ground_new.items()):
            first = pieces[0][0]
            if t - first < DEFAULT_GROUND_SETTLE_S:
                continue
            volley = [(pt, p) for pt, p, _g in pieces if pt - first <= DEFAULT_GROUND_VOLLEY_S]
            near = self.awake_near(st) if ground_volley(volley, self.ground_numbers, pos) else None
            if near is None:
                if t - first > DEFAULT_GROUND_VOLLEY_S + DEFAULT_GROUND_SETTLE_S:
                    del pieces[0]
                    if not pieces:
                        del self.ground_new[key]
                continue
            del self.ground_new[key]
            tiles = list(dict.fromkeys(p for _pt, p, _g in pieces))
            for p in tiles:
                self.mark_t[p] = (now, "unknown")
            self.ground_hot[key] = now + DEFAULT_GROUND_S
            kind, hue = key
            what = "ground art" if kind == "art" else "moving effects"
            self.count("default_ground")
            log(f"default (P1): unknown {what} 0x{pieces[0][2]:04X} hue {hue} on {len(tiles)} tiles round us "
                f"({', '.join(map(str, tiles[:6]))}{', ...' if len(tiles) > 6 else ''}), the awake {near[1]} {near[0]} "
                f"off: each a ground mark of reach {DEFAULT_GROUND_R} for {DEFAULT_GROUND_S:g} s")
            self.default_event(st, f"ground:{kind}:{hue}",
                               {"default": "ground", "kind": kind, "graphic": pieces[0][2], "hue": hue,
                                "tiles": len(tiles), "awake": list(near), "reach": DEFAULT_GROUND_R,
                                "seconds": DEFAULT_GROUND_S})

    def melee_zone(self, st) -> dict:
        """{(x, y): tiles to keep from it} (MELEE_KEEP): each awake monster in view (aggro.View `war`, its flag's drops
        held WAR_HOLD_S) that is no caster or ranged monster and not on us (attackers), at its melee reach
        (aggro.melee_reach) + MELEE_MARGIN; the walks to the pets (vet_tile, dip, around_melee) and the duck, the
        reposition and the step off the tank keep out of it. Logged once a monster. {} with MELEE_KEEP off."""
        if not MELEE_KEEP:
            return {}
        v = self.view(st)
        on_us = {serial_of(a["serial"]) for a in self.h.attackers(st)}
        zone = {}
        for m in v.mobs:
            if not m["war"] or m["caster"] or m["ranged"] or m["serial"] in on_us:
                continue
            reach = aggro.melee_reach(m["kind"])
            r = reach + MELEE_MARGIN
            c = m["pos"][:2]
            zone[c] = max(zone.get(c, 0), r)
            if m["serial"] not in self.melee_seen:
                self.melee_seen.add(m["serial"])
                log(f"awake melee monster: the {m['kind']} 0x{m['serial']:08X} at {c} swings from {reach}; keeping "
                    f"{r}+ off it on the walks to the pets, the dip and the steps aside")
        return zone

    def melee_on(self, st, tile) -> dict | None:
        """The awake melee monster (melee_zone) whose keep takes the most of the vet supplies' reach round `tile` (the
        one nearest it), for the log; None: none in view."""
        v = self.view(st)
        on_us = {serial_of(a["serial"]) for a in self.h.attackers(st)}
        ms = [m for m in v.mobs if m["war"] and not m["caster"] and not m["ranged"] and m["serial"] not in on_us]
        return min(ms, key=lambda m: cheb(m["pos"], tile), default=None) if MELEE_KEEP else None

    @contextlib.contextmanager
    def around_melee(self, st):
        """For a walk to the pets (to_pet, dip): each awake melee monster's keep (melee_zone) among the Mover's danger
        zones, as around_areas; taken out again after."""
        mv, keys = self.h.mover, []
        for c, r in self.melee_zone(st).items():
            k = f"melee:{c[0]},{c[1]}"
            mv.danger[k] = (c, r - 1)              # inside: nearer than r (ClearOf)
            keys.append(k)
        try:
            yield bool(keys)
        finally:
            for k in keys:
                mv.danger.pop(k, None)

    def their_fights(self, st) -> list[tuple]:
        """THEIRS_KEEP: [(serial, kind, who, {(x, y): tiles to keep from it})] of each monster in another player's fight
        (elsewhere_at) of a type that has a hit round its target. Logged once a monster."""
        import threats
        world, out = st["world"], []
        labels = world.get("labels") or {}
        for key, mob in world["mobiles"].items() if THEIRS_KEEP else ():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None \
                    or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if (wide := TARGET_AREA_FAR.get(kind)) is None or (theirs := self.elsewhere_at(st, mob, s)) is None:
                continue
            c = (mob["x"], mob["y"])
            if s not in self.theirs_seen:
                self.theirs_seen.add(s)
                log(f"their fight: the {kind} 0x{s:08X} at {c} fights {theirs[0]} and hits each one within "
                    f"{wide[1] - 1} of whom it targets; keeping {wide[1]}+ off them both")
            out.append((s, kind, theirs[0], {c: wide[1], theirs[1]: wide[1]}))
        return out

    def theirs_aside(self, st, v) -> None:
        """THEIRS_ASIDE: Mover.aside holds a zone of its keep round each awake melee monster in another player's fight
        (elsewhere_at) that no pet of ours fights and that isn't on us, moved with it; the rest of these zones go."""
        aside, keep = self.h.mover.aside, {}
        for m in v.mobs if THEIRS_ASIDE else ():
            s = m["serial"]
            if not m["war"] or m["caster"] or m["ranged"] or s in v.attacking or self.pets_fight(st, s):
                continue
            mob = st["world"]["mobiles"].get(f"0x{s:08X}")
            if mob is not None and self.elsewhere_at(st, mob, s) is not None:
                keep[f"theirs:{s}"] = (tuple(m["pos"][:2]), aggro.melee_reach(m["kind"]) + MELEE_MARGIN - 1)
        for k in [k for k in aside if isinstance(k, str) and k.startswith("theirs:") and k not in keep]:
            del aside[k]
        for k, (xy, r) in keep.items():
            if k not in aside or cheb(aside[k][0], xy) >= 2:
                aside[k] = (xy, r)                     # inside: nearer than its keep, as around_melee
                self.h.mover.replan_requested = True

    def theirs_alone(self, st, serial: int) -> bool:
        """`serial`, in another player's fight (their_fights), has nothing to do with us: no pet of ours fights it
        (pets_fight), it isn't on us (attackers), no shot of its at Logan or a pet of ours within RANGED_S."""
        from loop_hunt import RANGED_S
        if self.pets_fight(st, serial) or any(serial_of(a["serial"]) == serial for a in self.h.attackers(st)) \
                or time.monotonic() - self.h.shot_from.get(serial, -1e9) <= RANGED_S:
            return False
        now, key = time.time(), f"0x{serial:08X}"       # the world's `shots` have none at Logan: shot_from
        return not any(serial_of(t) in self.roster and now - by[key] <= RANGED_S
                       for t, by in (st["world"].get("shots") or {}).items() if key in by)

    def hitter_there(self, st, tile) -> str | None:
        """The kind of an awake monster whose hit round its target would reach the pets with us looting at `tile`
        (TARGET_AREA's reach, the pets up to 2 off us: combat.LOOT_RANGE; not one in another player's fight alone): a
        corpse there waits for it (HuntLoop.loot_back)."""
        alone = {s for s, *_ in self.their_fights(st) if THEIRS_PETS_FREE and self.theirs_alone(st, s)}
        return next((m["kind"] for m in self.view(st).mobs if m["war"] and m["serial"] not in alone
                     and (ta := TARGET_AREA.get(m["kind"])) is not None
                     and cheb(m["pos"], tile) <= ta[0] + combat.LOOT_RANGE), None)

    def target_zone(self, st, far: bool = False) -> dict:
        """{(x, y): tiles to keep from it}: each live pet within the reach of a monster in war mode in view whose hit
        lands on its target, one of us, and on everyone within its radius of that one (TARGET_AREA: the zoas' scorch and
        astral spell, always on a pet), at radius + 1. `far`: TARGET_AREA_FAR's for a type whose widest such hit reaches
        beyond --vet-range (the zoas' volley: 7), the dip's zone. Logged once a monster.
        Another player's fight (their_fights) with a type that has such a hit at all (TARGET_AREA_FAR): the one it fights
        and its own tile, at that radius + 1, so the routes bend round it and the stand-off and the steps off the tank
        keep off it (playbook P16: walking past their fight is fine, standing in what their monster throws isn't). Live
        2026-12-16 22:38:50-52 (hunt-20261216-213850-725a, run review finding 3): "passing over a silicite ...
        Beattleguise has it at 15%", the patrol and the step off the tank went on to 2 off it, its shards -19 and the
        bleed."""
        world = st["world"]
        labels = world.get("labels") or {}
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        zone, alone = {}, set()
        for s, _, _, theirs in self.their_fights(st):
            zone = merge_zones(zone, theirs)
            if THEIRS_PETS_FREE and self.theirs_alone(st, s):
                alone.add(s)
        for c, r in self.clock_zone(st).items():
            zone[c] = max(zone.get(c, 0), r)
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None or not self.awake(s, mob):
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            c = (mob["x"], mob["y"])
            ta = TARGET_AREA.get(kind) if s not in alone else None
            if far and s not in alone and (wide := TARGET_AREA_FAR.get(kind)) is not None and wide[1] > self.a.vet_range:
                ta = wide
            if PLAYER_AREA_ON and (pa := PLAYER_AREA.get(kind)) is not None and cheb(self.h.pos(st), c) <= pa[0]:
                if pets and s not in self.target_area_seen:
                    self.target_area_seen.add(s)
                    log(f"area hit on us: the awake {kind} 0x{s:08X} at {c} hits us and each one within {pa[1] - 1} of "
                        f"us; keeping {pa[1]}+ off the pets")
                for t in pets:
                    zone[t] = max(zone.get(t, 0), pa[1])
            if ta is None and TARGET_TILE_ON and kind in TARGET_TILE:
                ta = (TARGET_TILE[kind], 1)       # its target's own tile: not on a pet's in its reach
            if ta is None:
                continue
            near = [p for p in pets if cheb(p, c) <= ta[0]]
            if near and s not in self.target_area_seen:
                self.target_area_seen.add(s)
                log(f"area hit on its target: the awake {kind} 0x{s:08X} at {c} hits each of us within {ta[1] - 1} of "
                    f"the pet it targets; keeping {ta[1]}+ off the pets within {ta[0]} of it")
            for t in near:
                zone[t] = max(zone.get(t, 0), ta[1])
        return zone

    def sprayers(self, st) -> list[tuple]:
        """[(serial, mob, kind, its cone)] of each sprayer (SPRAY_R) in war mode in view whose next wave is ours to keep
        out of: its cone (spray_cone) not empty, so not provoked onto a live monster. A band sprayer the pets are
        patrolling at (patrol_pull) or that we pacified (out of war mode) too: it wakes on them, or a Barding Break
        ends its peace (~3 % a second at its difficulty), and its wave comes 0.6-2.5 s after, sooner than the live step
        out of it (pet_keep), so Logan stays off its line to them (BAND_KEEP)."""
        import threats
        world = st["world"]
        labels = world.get("labels") or {}
        out, pets = [], None
        pulled = self.patrol["serial"] if BAND_KEEP and self.patrol is not None else None
        now = time.monotonic()
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if kind not in SPRAY_R or not (
                    (mob.get("flags") or 0) & threats.FLAG_WARMODE or kind in SPRAY_ORDER and s == self.kill_order
                    or kind in SPRAY_WAKE and (
                        s == pulled or BAND_KEEP and (self.effects.get(s) or {}).get("calm", 0) > now)):
                continue
            reach = None
            if kind in SPRAY_CUE_ONLY and self.spray_t.get(s, 0.0) <= now:
                reach = SPRAY_IDLE_R.get(kind)   # its whole cone only from its cue till its wave is past
                if not reach:
                    continue
            if pets is None:
                pets = [p for p in self.pets(st) if not p["dead"]]
            if cone := self.spray_cone(st, s, mob, kind, pets, reach):
                out.append((s, mob, kind, cone))
        for s, (_t, mob, kind) in self.spray_gone(st).items():
            if pets is None:
                pets = [p for p in self.pets(st) if not p["dead"]]
            if cone := self.spray_cone(st, s, mob, kind, pets):
                out.append((s, mob, kind, cone))
        return out

    def spray_gone(self, st) -> dict:
        """{serial: (monotonic, mob, kind)} of each SPRAY_CYCLE_S sprayer last seen awake within its cycle and out of our
        view since (spray_seen): `mob` its x, y, z and direction then. Forgotten once dead or its tile is in our view."""
        if not self.spray_seen:
            return {}
        now, mobs, pos, out = time.monotonic(), st["world"]["mobiles"], self.h.pos(st), {}
        for s, (t, mob, kind) in list(self.spray_seen.items()):
            if (mobs.get(f"0x{s:08X}") or {}).get("x") is not None:
                continue
            if s in self.h.dead or now - t > SPRAY_CYCLE_S[kind] or cheb(pos, (mob["x"], mob["y"])) < combat.VIEW_RANGE:
                del self.spray_seen[s]
            else:
                out[s] = (t, mob, kind)
        return out

    def stepped_off(self, st, s: int) -> bool:
        """The pets' 'All Kill' target `s` left our view because we stepped back past its cone (spray_gone): they fight on,
        'All Guard Me' only once kill_order_over says so. Called back they would bring it and its cone along."""
        return s == self.kill_order and s in self.spray_gone(st)

    def spray_seen_watch(self, st, now: float):
        """spray_watch's part: where each SPRAY_CYCLE_S sprayer in view stands awake (spray_seen), none out of war mode."""
        import threats
        world = st["world"]
        labels = world.get("labels") or {}
        for key, mob in world["mobiles"].items():
            kind = type_key(labels.get(key) or mob.get("name"))
            if kind not in SPRAY_CYCLE_S or mob.get("x") is None:
                continue
            if (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                self.spray_seen[serial_of(key)] = (now, {k: mob.get(k) for k in ("x", "y", "z", "direction")}, kind)
            else:
                self.spray_seen.pop(serial_of(key), None)

    def spray_tiles(self, st, ahead: int = 0) -> dict:
        """{(x, y): sprayer kind} over every awake sprayer's cone (sprayers); `ahead` tiles longer each (a step of
        its toward its target: spray_cone's `reach`)."""
        out = {}
        if not ahead:
            for _, _, kind, cone in self.sprayers(st):
                out.update(dict.fromkeys(cone, kind))
            return out
        pets = [p for p in self.pets(st) if not p["dead"]]
        for s, mob, kind, _ in self.sprayers(st):
            out.update(dict.fromkeys(self.spray_cone(st, s, mob, kind, pets, SPRAY_R[kind] + ahead), kind))
        return out

    def spray_watch(self, st):
        """A sprayer's wind-up (SPRAY_ACTION: spray_t) from the events since the last look, and every awake sprayer's
        cone (spray_tiles) as the Mover's `avoid` tiles: every walk's route bends round them where it can (a patrol,
        an advance, a loot, a vet or a stand-off step alike; live 2026-10-28 22:18:03 the stand-off walked 5 steps
        down the cone, the wave landed mid-walk, -42). So the tiles within reach of the pets a target-centred area hit
        may land on (target_zone): the simulator's live 12:36 layout had the walks between two tiles 4 off the pets
        through one 3 off, scorched there. Each tick (update) and on each step and plan (HuntLoop's Mover
        guard), so a wind-up mid-walk reaches the walk's stop (spray_stop) before its wave."""
        if not self.roster:
            return                        # before setup: the events so far are history
        evs, now = self.h.link.events, time.monotonic()
        for s in self.roster:             # dead and raised within one walk: on follow, update never saw the ghost (raise_guard)
            if (st["world"]["mobiles"].get(f"0x{s:08X}") or {}).get("dead"):
                self.dead_since.setdefault(s, now)
        fresh = {}                        # name -> the tiles newly named in these events, logged once a volley
        self._pos_snap(st)
        if self.scout_traps:
            self.scout_traps_avoid(now)
        if self.blood_pools or self.blood_hits:
            self.blood_expire(now)
        if DEFAULT_GROUND:
            self.ground_place(st, now)
        for i in range(self.spray_upto, len(evs)):
            e = evs[i]
            s = serial_of(e["serial"]) if e.get("serial") is not None else None
            if e.get("ev") == "item_seen" and e.get("graphic") == SPIKE_ART and e.get("container") is None:
                it = st["world"]["items"].get(f"0x{s:08X}")
                if it is not None and it.get("x") is not None:
                    self.trap_art_t = self.h.link.event_t[i]
                    self.trap_seen(st, (it["x"] - SPIKE_OFF, it["y"] - SPIKE_OFF))
            elif e.get("ev") == "item_seen" and e.get("graphic") == SCOUT_TRAP_ART and e.get("container") is None:
                it = st["world"]["items"].get(f"0x{s:08X}")
                if it is not None and it.get("x") is not None and it.get("hue") in SCOUT_TRAP_HUES:
                    self.scout_trap(st, (it["x"], it["y"]), now)
            elif BLOOD_TRAPS and e.get("ev") == "item_seen" and e.get("container") is None \
                    and e.get("graphic") in BLOOD_POOL_ART + (BLOOD_PULSE_ART,):
                it = st["world"]["items"].get(f"0x{s:08X}")
                if it is not None and it.get("x") is not None:
                    if it.get("hue") == BLOOD_POOL_HUE and e.get("graphic") in BLOOD_POOL_ART:
                        self.blood_pool((it["x"], it["y"]), now)
                    elif it.get("hue") == BLOOD_PULSE_HUE and e.get("graphic") == BLOOD_PULSE_ART:
                        self.blood_hit((it["x"] - BLOOD_PULSE_OFF, it["y"] - BLOOD_PULSE_OFF), now)
            elif ITEM_MARK and e.get("ev") == "item_seen" and e.get("container") is None \
                    and e.get("graphic") in ITEM_MARK_ART:
                it = st["world"]["items"].get(f"0x{s:08X}")
                name = ITEM_MARKS.get((e["graphic"], it.get("hue"))) if it is not None and it.get("x") is not None \
                    else None
                if name is not None:  # its clock from its arrival, not from this read (ITEM_MARK)
                    tile = (it["x"], it["y"])
                    if tile not in self.mark_tiles():
                        fresh.setdefault(name, []).append(tile)
                    self.mark_t[tile] = (now - heard_age(self.h.link.event_t[i]), name)
            elif e.get("ev") == "speech_heard" and s in (None, 0, 0xFFFFFFFF) and e.get("text") == TEXT_TRAP \
                    and any(x.get("text") == SCOUT_TRAP_TEXT for x in evs[max(0, i - 3):i + 4]):
                self.scout_trap_spent(st)    # a scout's: spent, not a fixed trap to remember
            elif e.get("ev") == "speech_heard" and s in (None, 0, 0xFFFFFFFF) and e.get("text") == TEXT_TRAP \
                    and self.h.link.event_t[i] - self.trap_art_t > TRAP_ART_S:
                self.trap_seen(st)        # no art with it: our tile
            if DIG_MARK and e.get("ev") == "speech_heard" and s is not None and s not in self.roster \
                    and e.get("text") in DIG_MARKS:
                self.dig_heard(st, s, e["text"], self.h.link.event_t[i], now)
            if DEFAULT_P24 and e.get("ev") in ("item_seen", "speech_heard") and s is not None:
                self.p24_event(st, e, s, self.h.link.event_t[i], now)
            if DEFAULT_GROUND and e.get("ev") in ("item_seen", "delete", "prune", "speech_heard"):
                self.ground_event(st, e, s, self.h.link.event_t[i], now)
            elif e.get("ev") == "animation" and s is not None and s not in self.roster:
                m = st["world"]["mobiles"].get(f"0x{s:08X}") or {}
                kind = type_key((st["world"].get("labels") or {}).get(f"0x{s:08X}") or m.get("name"))
                if spray_cue(kind, e):
                    self.spray_t[s] = now + SPRAY_WARN.get(kind, SPRAY_WARN_S)
                    self.spray_cue[s] = now
                    if s in self.spray_woke:
                        self.spray_woke[s][1] = True     # its first wave: the wind-up's own clock from here
                elif TARGET_ACTION and kind in TARGET_EMOTES.get(cue := ("action", e.get("action")), {}):
                    self.target_action(st, s, cue, kind, now, self.h.link.event_t[i])
            elif e.get("ev") == "effect" and e.get("type") == 0 and not e.get("source") and not e.get("target"):
                name = next((n for n, (g, hue, *_) in GROUND_MARKS.items()
                             if e.get("hue") == hue and g in (None, e.get("graphic"))), None)
                if name is None:
                    if DEFAULT_GROUND:    # no rule names it: a piece of the default's, if its hue is unknown
                        self.ground_piece(st, "fx", e.get("graphic"), e.get("hue"), (e["tx"], e["ty"]),
                                          self.h.link.event_t[i], now)
                    continue
                if name in CAST_MARKS and not CAST_MARK:
                    continue
                off = GROUND_MARKS[name][2]
                tile = (e["tx"] - off, e["ty"] - off)
                if tile not in self.mark_tiles():
                    fresh.setdefault(name, []).append(tile)
                self.mark_t[tile] = (now, name)
        self.spray_upto = len(evs)
        if self.digs:
            self.dig_watch(st)
        self.spray_wake_watch(st, now)
        self.spray_seen_watch(st, now)
        if DEFAULT_GROUND:
            self.ground_judge(st, now)
        for name, tiles in fresh.items():
            _g, _hue, _off, r, _lead, lands, what = GROUND_MARKS[name]
            log(f"{name} wind-up on {', '.join(map(str, dict.fromkeys(tiles)))}: {what} lands there in {lands} on each "
                f"of us within {r}")
        for key, tiles in (("spray", set(self.spray_tiles(st))),
                           ("target_area", {(cx + dx, cy + dy) for (cx, cy), r in self.target_zone(st).items()
                                            for dx in range(1 - r, r) for dy in range(1 - r, r)}),
                           ("marks", {(cx + dx, cy + dy) for (cx, cy), (r, _n, _l) in self.mark_tiles().items()
                                      for dx in range(-r, r + 1) for dy in range(-r, r + 1)})):
            if tiles:
                self.h.mover.avoid[key] = tiles
            else:
                self.h.mover.avoid.pop(key, None)

    def spray_wake_watch(self, st, now: float):
        """spray_watch's part: each band sprayer (SPRAY_BAND) in view, the time we first saw its war flag (spray_woke),
        dropped once it is out of war mode or out of view. A SLAM_WAKE one's war flag first seen: its first slam due as
        at a cue (spray_t till its latest first slam's wave is past, spray_cue its soonest)."""
        import threats
        world, awake, slams = st["world"], set(), set()
        labels = world.get("labels") or {}
        for key, mob in world["mobiles"].items():
            if mob.get("x") is None or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            s = serial_of(key)
            if SLAM_WAKE_CUE and kind in SLAM_WAKE and s not in self.roster and s not in self.h.dead:
                slams.add(s)
                if s not in self.slam_woke:
                    soon, late = SLAM_WAKE[kind]
                    self.spray_cue[s] = now + soon
                    self.spray_t[s] = max(self.spray_t.get(s, 0.0), now + late + SPRAY_WARN.get(kind, SPRAY_WARN_S))
                    log(f"the {kind} 0x{s:08X} at {(mob['x'], mob['y'])} awake: its first slam due in {soon:g}-{late:g} "
                        f"s, its whole cone kept from now")
            if kind not in SPRAY_WAKE:
                continue
            awake.add(s)
            self.spray_woke.setdefault(s, [now, False])
        for s in [s for s in self.spray_woke if s not in awake]:
            del self.spray_woke[s]
        self.slam_woke = slams

    def spray_clock(self, st) -> dict:
        """{sprayer serial: why} for each sprayer whose wave may come before a walk across its cone is done: one the pets
        are patrolling at (patrol_pull: it wakes on them), a band one within SPRAY_FIRST_S + its SPRAY_WARN of its war
        flag with no wind-up seen yet (its first wave, SPRAY_FIRST_S), one wound up whose wave isn't past (spray_t)."""
        now, out = time.monotonic(), {}
        if self.patrol is not None and self.patrol["kind"] in SPRAY_WAKE:
            out[self.patrol["serial"]] = "the pets sent at it, its wake on them coming"
        for s, (woke, waved) in self.spray_woke.items():
            mob = st["world"]["mobiles"].get(f"0x{s:08X}") or {}
            kind = type_key((st["world"].get("labels") or {}).get(f"0x{s:08X}") or mob.get("name"))
            if not waved and now - woke < SPRAY_FIRST_S + SPRAY_WARN.get(kind, SPRAY_WARN_S):
                out[s] = f"awake {now - woke:.1f} s, its first wave due"
        for s, t in self.spray_t.items():
            if t > now:
                out[s] = f"wound up, its wave past in {t - now:.1f} s"
        return out

    def rejoin_spray(self, st, pos, at, dist: int, r: int):
        """rejoin's way round the awake sprayers' cones (sprayers; REJOIN_SPRAY), with us out of every one: None when the
        straight way to the pet at `at` crosses none; ("to", tile, kinds): the nearest tile within `r` of `at` reached in
        at most 2 x `dist` + REJOIN_DETOUR_STEPS steps without a step into one; ("hold", kind, why, serial): none, and
        one of them on its clock (spray_clock); None too when none is (the walk as before, the cones costed in its
        route)."""
        cones = self.sprayers(st)
        if not cones:
            return None
        walls = set().union(*(cone for *_, cone in cones))
        here = tuple(pos[:2])
        if here in walls:
            return None                   # in one already: the stand-off's to step out of
        v = self.view(st)
        if v.walk is None:
            return None
        reach = self.tiles_within(v, 2 * dist + REJOIN_DETOUR_STEPS, through=lambda n: n[:2] not in walls)
        best = min(((k, cheb(t, at), t) for t, k in reach.items() if cheb(t, at) <= r and t[:2] not in walls),
                   default=None)
        kinds = sorted({kind for *_, kind, _ in cones})
        if best is not None:
            t, crosses = here, False      # the straight way to the pet, its tile among them, through a cone?
            while t != tuple(at[:2]) and not crosses:
                t = nav.step(t, nav.facing(t, tuple(at[:2])))   # not nav.direction: the pet is steps away
                crosses = t in walls
            return ("to", best[2], kinds) if crosses else None
        clock = self.spray_clock(st)
        held = next(((s, kind) for s, _m, kind, _c in cones if s in clock), None)
        if held is None:
            return None
        return "hold", held[1], clock[held[0]], held[0]   # its kind, why, serial

    def mark_tiles(self) -> dict:
        """{tile: (reach, name, seconds left of its lead)} for each tile a GROUND_MARKS effect named within its lead
        (spray_watch): its hit lands there on each of us within that reach."""
        now, out = time.monotonic(), {}
        for t, (at, name) in list(self.mark_t.items()):
            lead = GROUND_MARKS[name][4]
            if now - at > lead:
                del self.mark_t[t]
            else:
                out[t] = (GROUND_MARKS[name][3], name, lead - (now - at))
        return out

    def mark_due(self, pos) -> tuple | None:
        """(tile, name, seconds left of its lead) of a ground mark due with `pos` within its reach (mark_tiles), else
        None."""
        return next(((t, name, left) for t, (r, name, left) in self.mark_tiles().items() if cheb(t, pos) <= r), None)

    def spray_stop(self, st) -> str | None:
        """A walk's stop (Mover.walk_to `stop`): a sprayer wound up with us in its cone or a step from it (spray_due
        `near` 1), so the next tick steps out by the fewest steps (stand_off) or waits beside it for the wave
        (spray_wait) rather than walking on into it. Simulator 2026-10-28, level 2: out of the cone at a wind-up, the walk
        to a hurt pet the next tick stepped back in under the wave. A ground mark (a scorch's wind-up, a blightwalker's
        gore) with us within its reach (mark_due) the same: the stand-off steps off it."""
        if kind := self.spray_due(st, self.h.pos(st), near=1):
            return f"the {kind} wound up its spray with us in or beside its cone"
        if due := self.mark_due(self.h.pos(st)):
            return f"{GROUND_MARKS[due[1]][6]} lands on {due[0]} with us within {GROUND_MARKS[due[1]][3]} of it"
        if MARK_AHEAD and (nxt := self.next_step(st)) is not None and (due := self.mark_due(nxt)):
            return f"{GROUND_MARKS[due[1]][6]} lands on {due[0]}, the next step within {GROUND_MARKS[due[1]][3]} of it"
        return None

    def next_step(self, st) -> tuple | None:
        """The next tile of the walk under way (Mover.route) from where we stand, None with none."""
        route = getattr(self.h.mover, "route", None)
        try:
            return route[route.index(tuple(self.h.pos(st)[:2])) + 1] if route else None
        except (ValueError, IndexError):
            return None

    def spray_wait(self, st) -> str | None:
        """No walk while a sprayer's wave is due with us within a step of its cone (spray_due `near` 1): the stand-off
        took us out of it if we stood in it, any other walk waits up to SPRAY_WARN_S (SPRAY_WARN), till the wave is
        past. The same within a step of a due ground mark's reach (mark_tiles, reach + 1), up to its lead: the walk after
        the stand-off off a scorch went straight back in (simulator, sim/fight1654.py). -> why (logged once a wind-up),
        or None."""
        pos = self.h.pos(st)
        kind = self.spray_due(st, pos, near=1)
        if kind is None:
            tile, name = next(((t, n) for t, (r, n, _l) in self.mark_tiles().items() if cheb(t, pos) <= r + 1),
                              (None, None))
            if tile is None:
                return self.cue_wait(pos)
            if self.mark_t[tile] != self.spray_waited:
                self.spray_waited = self.mark_t[tile]
                log(f"{name} on {tile}: no walk beside its reach till it has landed")
            return f"Waiting out the {name} on {tile[0]},{tile[1]} beside its reach"
        t = max(self.spray_t.values())
        if t != self.spray_waited:
            self.spray_waited = t
            log(f"{kind}'s spray: no walk beside its cone till its wave is past")
        return f"Waiting out the {kind}'s spray beside its cone"

    def cue_wait(self, pos) -> str | None:
        """spray_wait's part for a CUE_TILES cast (the silicite's shards; CUE_WAIT): no walk while its window runs with
        us within its keep of a tile it holds (cue_tiles), out of its crashes' reach by the stand-off. -> why (logged
        once a cast), or None."""
        if not CUE_WAIT:
            return None
        now = time.monotonic()
        for s, (t, cue, kind, tiles) in self.cue_tiles.items():
            _reach, keep, window = TARGET_EMOTES[cue][kind]
            if now - t <= window and any(cheb(tile, pos) <= keep for tile in tiles):
                if t != self.spray_waited:
                    self.spray_waited = t
                    log(f"the {kind} 0x{s:08X}'s hits round the tiles it holds: no walk within {keep} of them till "
                        f"they are past")
                return f"Waiting out the {kind}'s hits beside the tiles it holds"
        return None

    def spray_cone(self, st, s: int, mob: dict, kind: str, pets: list, reach: int | None = None) -> set:
        """The tiles an awake sprayer's (SPRAY_R) next wave would cover: its frontal cone along the way it faces (its
        0x77 direction) and along the way to each live pet beside it, or within SPRAY_AIM_R of a wyrm (it turns to its
        combatant: live the wave's axis was its combatant's bearing every time). A SPRAY_BAND kind's (the crag daemon's)
        a band (nav.in_band) along the line to each such pet and along its facing instead. None while it is pacified
        (but a band one's, BAND_KEEP: sprayers) or provoked onto a monster still alive (effects: it sprays only that
        one). `reach`: tiles long instead of its SPRAY_R."""
        fx, now = self.effects.get(s) or {}, time.monotonic()
        if fx.get("calm", 0) > now:
            onto = fx.get("onto")
            if (onto is None and not (BAND_KEEP and kind in SPRAY_WAKE)) \
                    or (onto is not None and f"0x{onto:08X}" in st["world"]["mobiles"] and onto not in self.h.dead):
                return set()
        c, r = (mob["x"], mob["y"]), SPRAY_R[kind] if reach is None else reach
        aim = SPRAY_AIM_R.get(kind, 1)
        at = [(p["x"], p["y"]) for p in pets if 1 <= cheb((p["x"], p["y"]), c) <= aim]
        if BAND_KEEP and kind in SPRAY_WAKE and self.patrol is not None and self.patrol["serial"] == s \
                and tuple(self.patrol["spot"][:2]) != c:
            at.append(tuple(self.patrol["spot"][:2]))    # the pets on their way to it (sprayers)
        if (band := SPRAY_BAND.get(kind)) is not None:
            lines = {(x - c[0], y - c[1]) for x, y in at if (x, y) != c}
            if mob.get("direction") is not None:
                lines.add(nav.DIR_DELTA[mob["direction"] & 7])
            return {(c[0] + dx, c[1] + dy) for a in lines for dx in range(-r, r + 1) for dy in range(-r, r + 1)
                    if nav.in_band(a, dx, dy, r, band)}
        axes = {nav.facing(c, p) for p in at}
        if kind in SPRAY_ORDER and s == self.kill_order and now - self.kill_t.get(s, -1e9) <= SPRAY_ORDER_S:
            # the pets on their way to it: toward where they will stand too; sent at it idle, there alone (its first wave
            # comes a second and more after they wake it)
            to = {nav.facing(c, self.pet_end((p["x"], p["y"]), c)) for p in pets if (p["x"], p["y"]) != c}
            if to and self.kill_slept:
                axes, mob = set(), {}
            axes |= to
        if mob.get("direction") is not None:
            axes.add(mob["direction"] & 7)
        return {(c[0] + dx, c[1] + dy) for d in axes for dx, dy in nav.cone_tiles(d, r, *SPRAY_PAD.get(kind, ()))}

    @staticmethod
    def pet_end(p, c) -> tuple:
        """The tile beside `c` a pet on `p` sent at it ends on: a step toward it each time, both ways at once while both
        are left (live 2026-12-23 01:07:23: from (6784, 274) to (6788, 278) by the ice on (6788, 279))."""
        x, y = p
        while cheb((x, y), c) > 1:
            x, y = x + (c[0] > x) - (c[0] < x), y + (c[1] > y) - (c[1] < y)
        return x, y

    def slam_landings(self, st) -> list[tuple]:
        """[(its (x, y), its cone SPRAY_LAG longer with its own ring (SPRAY_NEAR), knockback tiles, the monotonic time
        its hit lands on its own tile, then a tile farther each `per` s, its facing)] of each knockback sprayer
        (SPRAY_KNOCK) wound up and not landed yet (spray_t): standoff_tile judges where its hit leaves us on the way
        out (SPRAY_KNOCK's note)."""
        now, world, out, pets = time.monotonic(), st["world"], [], None
        for s, past in self.spray_t.items():
            mob = world["mobiles"].get(f"0x{s:08X}")
            if past <= now or mob is None or mob.get("x") is None:
                continue
            kind = type_key((world.get("labels") or {}).get(f"0x{s:08X}") or mob.get("name"))
            if kind not in SPRAY_KNOCK:
                continue
            if pets is None:
                pets = [p for p in self.pets(st) if not p["dead"]]
            c = (mob["x"], mob["y"])
            cone = self.spray_cone(st, s, mob, kind, pets, SPRAY_R[kind] + SPRAY_LAG)
            near = SPRAY_NEAR.get(kind, 0) - 1
            cone |= {(c[0] + dx, c[1] + dy) for dx in range(-near, near + 1) for dy in range(-near, near + 1)}
            first, per = SPRAY_HIT_S[kind]
            cue = self.spray_cue.get(s, past - SPRAY_WARN.get(kind, SPRAY_WARN_S))
            out.append((c, cone, SPRAY_KNOCK[kind], cue + first, per, mob.get("direction") or 0))
        return out

    def spray_due(self, st, pos, near: int = 0) -> str | None:
        """The kind of a sprayer that wound up within SPRAY_WARN_S (SPRAY_WARN; its SPRAY_ACTION) with `pos`, or a tile
        within `near` of it, in its cone (spray_cone), else None."""
        now = time.monotonic()
        for s in [s for s, t in self.spray_t.items() if now > t]:
            del self.spray_t[s]
            self.spray_cue.pop(s, None)
        if not self.spray_t:
            return None
        world, pets = st["world"], [p for p in self.pets(st) if not p["dead"]]
        x, y = pos[:2]
        tiles = {(x + dx, y + dy) for dx in range(-near, near + 1) for dy in range(-near, near + 1)}
        gone = self.spray_gone(st)
        for s in self.spray_t:
            _t, mob, kind = gone.get(s) or (0, world["mobiles"].get(f"0x{s:08X}"), None)
            if mob is not None and mob.get("x") is not None:
                kind = kind or type_key((world.get("labels") or {}).get(f"0x{s:08X}") or mob.get("name"))
                if kind in SPRAY_R and tiles & self.spray_cone(st, s, mob, kind, pets):
                    return kind
        return None

    def blink_target(self, st, s: int) -> int | None:
        """Whom apparition `s` blinks onto: the defender of its latest swing, or the pet whose latest swing is at it
        (world.swings, within SWING_FRESH_S), else the nearest live pet or us within BLINK_TARGET_R of where it stood
        (in view or last seen), else None: unknown (live 20261017_110506 no 0x2F came from or at an apparition)."""
        world = st["world"]
        swings, now = world.get("swings") or {}, time.time()
        sw = swings.get(f"0x{s:08X}")
        if sw and now - (sw.get("t") or 0) <= SWING_FRESH_S and sw.get("defender") is not None:
            return serial_of(sw["defender"])
        for p in self.pets(st):
            w = swings.get(f"0x{p['serial']:08X}")
            if w and now - (w.get("t") or 0) <= SWING_FRESH_S and w.get("defender") is not None \
                    and serial_of(w["defender"]) == s:
                return p["serial"]
        mob = world["mobiles"].get(f"0x{s:08X}") or (world.get("last_seen") or {}).get(f"0x{s:08X}") or {}
        if mob.get("x") is None:
            return None
        c, me = (mob["x"], mob["y"]), self.h.me(st)
        near = [(cheb((p["x"], p["y"]), c), p["serial"]) for p in self.pets(st) if not p["dead"]]
        near.append((cheb(tuple(self.h.pos(st)[:2]), c), me))
        d, who = min(near)
        return who if d <= BLINK_TARGET_R else None

    def blink_tiles(self, st) -> dict:
        """{pet tile: AREA_R['apparition']} for each apparition that phased within BLINK_S onto a pet of ours: its hit
        lands there. One blinking onto us comes onto us wherever we stand, and one whose target we can't tell gives no
        tile: stepping off pets that follow us gets nowhere (simulator), and live 20261017_110506 the hits on Logan
        (7 of 40-48 in 20 blinks) came on an apparition's first blink from 6-16 tiles off the pets, onto him, or with
        him 1 from the tank it fought (11:10:32, -40): the case this covers."""
        now, out = time.monotonic(), {}
        pets = {p["serial"]: p for p in self.pets(st) if not p["dead"]}
        for t, target in self.blinks.values():
            p = pets.get(target)
            if p is not None and now - t <= BLINK_S:
                out[(p["x"], p["y"])] = self.area_r["apparition"]
        return out

    def windup_hits(self, st) -> list:
        """[(serial, the tile its hit lands round, reach, seconds to the hit, emote)] for each monster in view whose
        TELEGRAPHED special is wound up and not landed yet (none with WINDUP_STEP off): its own tile, or for a jump (a
        Charge) the tile of each live pet within the jump of it, one row each; never ours."""
        if not WINDUP_STEP or not self.windups:
            return []
        now, mobs, out, pets = time.monotonic(), st["world"]["mobiles"], [], None
        labels = st["world"].get("labels") or {}
        for s, (t, text) in self.windups.items():
            m = mobs.get(f"0x{s:08X}")
            _name, reach, delay, jump = TELEGRAPHED[text]
            if m is None or m.get("x") is None or s in self.h.dead or now - t > delay:
                continue
            c, left = (m["x"], m["y"]), delay - (now - t)
            if not jump:
                out.append((s, c, reach, left, text))
                continue
            reach = CHARGE_R.get(type_key(labels.get(f"0x{s:08X}") or m.get("name")), reach)
            if pets is None:
                pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
            out += [(s, p, reach, left, text) for p in pets if cheb(p, c) <= jump]
        return out

    def windup_on_us(self, st) -> list:
        """windup_hits with us within its reach: its hit would land on us."""
        pos = self.h.pos(st)
        return [w for w in self.windup_hits(st) if cheb(pos, w[1]) <= w[2]]

    def shock_step(self, st) -> bool:
        """A mechanical charge on us (self.shock) and we still stand on its tile: at once a step off it (SHOCK_STEPS), out
        of fire, the area hits and the melee where a tile is, within --vet-range of the pets near, the nearest. Ahead of
        the potion and every order (windup_step); not while held. Live 2026-12-24 12:52:44-48
        (hunt-20261224-124544-11ae, Winterlands): 'All Kill', a potion, 'All Guard Me', the vet supplies and 'All Kill'
        on the tile through two charges, 21 + 7 x 16, 100 -> 0 in 3.5 s."""
        if self.shock is None:
            return False
        h, (t0, tile) = self.h, self.shock
        if time.monotonic() - t0 > SHOCK_S or tuple(h.pos(st)[:2]) != tile:
            self.shock = None
            return False
        v = self.view(st)
        if v.walk is None or h.mover.held(st):
            return False
        fire = self.fire_tiles(st)
        clear = ClearOf(merge_zones(self.area_zone(st), self.melee_zone(st)))
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range]
        ok = [(not clear(t), any(cheb(t, p) > self.a.vet_range for p in keep), k, t)
              for t, k in self.tiles_within(v, SHOCK_STEPS).items() if k and t[:2] not in fire]
        self.shock = None
        if not ok:
            return False
        best = min(ok)[-1]
        label = "off the mechanical charge"
        h.doing("reposition", f"Stepping off a mechanical charge to {best[0]},{best[1]}", best[:2])
        self.count("shock_steps")
        log(f"mechanical charge on us at {tile}: stepping off it to {best[:2]}")
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * SHOCK_STEPS,
                            max_route=2 * SHOCK_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def windup_step(self, st) -> bool:
        """A TELEGRAPHED special wound up with us within its reach (the executioner's '*prepares execution*' beside us;
        a '*charges*' with us within 1 of a pet within its jump):
        at once a step to a tile out of its reach (reach + 1 off it, and off every other one wound up), out of fire and
        the area hits (area_zone), within WINDUP_STEPS steps: within --vet-range - 1 of every live pet near first (a step
        keeps the vet channel going and its reach: docs/NOTES.md), out of an awake purger's or blightmare's or other
        shooter's shot on us where one is (shy_on_us), the fewest steps, the fewest idle eyes. Ahead of the potion, the
        stand-off, the vet supplies and the bard skills (HuntLoop.combat_step, care_step), mid-channel too; again each
        tick while one is on us and its hit not landed. True when we walked. Live 2026-12-13 17:59:50-18:00:05
        (hunt-20261213-174912-d3df, Ossuary level 2): Logan stood beside an executioner on him through a vet channel,
        a potion and a Provocation's cursor, two executions -46 and -50 and their bleeds, dead (docs/NOTES.md "The
        Ossuary: dead to an executioner's executions, level 2"); 2026-12-15 20:47:44.76 (hunt-20261215-204214-a552,
        Inferno level 2): a firestorm's Charge landed on the pets one off him, -28 (CHARGE_LAND_S). A mechanical charge
        on us first (shock_step)."""
        self.update(st)
        if self.grip_kill(st):
            return True                       # held by a gripper no step goes: the pets at it before one is tried
        if self.shock_step(st):
            return True
        hot = self.windup_on_us(st)
        if not hot:
            return False
        h = self.h
        v = self.view(st)
        if v.walk is None:
            return False
        zone = self.area_zone(st)
        fire, clear = self.fire_tiles(st), ClearOf(zone)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 2]
        shy = self.shy_on_us(st, v)
        # a jump on us (a Charge): {the charger's tile: (its farthest landing pet's tiles off, squared distance)}. It
        # lands beside its target on its own side, and the pets on guard follow us: a tile farther from it than every
        # pet, by both, keeps us behind them, the landing 2+ off (simulator 2026-12-15, Inferno level 2: stepping off
        # by stand_score alone, 11 charges on Logan in 96 runs against 6 standing, the pets 1 off him again at the
        # landing; a step farther by tiles alone went sideways, the pets after him)
        mobs, jumps = st["world"]["mobiles"], {}
        d2 = lambda a, b: (a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2   # noqa: E731
        for s, tile, _reach, _left, text in self.windup_hits(st):
            m = mobs.get(f"0x{s:08X}")
            if TELEGRAPHED[text][3] and m is not None and any(w[0] == s for w in hot):
                c = (m["x"], m["y"])
                far = jumps.get(c, (0, 0))
                jumps[c] = (max(far[0], cheb(tile, c)), max(far[1], d2(tile, c)))
        # the fewest walk requests before the fewest steps: a request in a new direction only turns us, and live the
        # move after a turn went out 0.36-0.75 s after it (hunt-20261215-235554-940b, 4 '*charges*': the turn 0.63-0.84 s
        # after the emote, the move after the landing)
        mp = st["movement"]["pos"]
        here, face = (mp[0], mp[1]), (mp[3] & 7 if len(mp) > 3 and mp[3] is not None else None)
        sign = lambda n: (n > 0) - (n < 0)                          # noqa: E731
        toward = lambda t: nav.direction(here, (here[0] + sign(t[0] - here[0]), here[1] + sign(t[1] - here[1])))  # noqa: E731
        best, best_c = None, None
        for t, k in self.tiles_within(v, WINDUP_STEPS).items():
            if k == 0 or t[:2] in fire or not clear(t):
                continue
            c = (any(cheb(t, p) > self.a.vet_range - 1 for p in pets), bool(shy and self.shot_at(v, shy, t)),
                 any(cheb(t, j) <= far or d2(t, j) <= far2 for j, (far, far2) in jumps.items()),
                 k + (toward(t) != face), k, round(v.stand_score(t)))
            if best_c is None or c < best_c:
                best, best_c = t, c
        s, tile, reach, left, text = min(hot, key=lambda w: w[3])
        heard = time.monotonic() - self.windups[s][0]
        mob = st["world"]["mobiles"].get(f"0x{s:08X}") or {}
        kind = type_key((st["world"].get("labels") or {}).get(f"0x{s:08X}") or mob.get("name")) or f"0x{s:08X}"
        name, jump = TELEGRAPHED[text][0], TELEGRAPHED[text][3]
        if best is None:
            if self.windup_stuck != (s, text, self.windups[s][0]):
                self.windup_stuck = (s, text, self.windups[s][0])
                log(f"the {kind} 0x{s:08X} " + (
                    f"charges with us within {reach} of a pet: no tile {reach + 1} off the pets" if jump else
                    f"winds up its {name} with us within {reach}: no tile out of its reach")
                    + f" within {WINDUP_STEPS} steps")
            return False
        label = "off the pets" if jump else f"out of its {name}"
        self.count("windup_steps")
        h.doing("standoff", f"Stepping {'off the pets from' if jump else 'out of'} the {kind}'s {name} to "
                            f"{best[0]},{best[1]}", best[:2])
        log(f"the {kind} 0x{s:08X} " + (
            f"charges ({left:.1f} s to the landing, heard {heard:.1f} s ago): {label}" if jump else
            f"winds up its {name} ({left:.1f} s to the hit, heard {heard:.1f} s ago) with us within {reach}: "
            f"{label}'s reach")
            + f" to {best[:2]}, {best_c[4]} step(s)" + (", beyond the vet supplies' reach of a pet" if best_c[0] else "")
            + (", in a shooter's shot" if best_c[1] else "") + (", on its side of the pets" if best_c[2] else ""))
        if best_c[4] == 1:
            # one step: straight out, no route planned and no state read of our own between a turn and the move
            mv, d = h.mover, nav.direction(here, best[:2])
            mv.pace(True, st)
            out = mv.step(d, True, st)
            if out == "turned":
                mv.pace(True, st)
                out = mv.step(d, True, st)
            if out != "moved":
                log(f"{label}: the step to {best[:2]} {out}")
            return True
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, urgent=True, max_moves=2 * WINDUP_STEPS,
                            max_route=2 * WINDUP_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def charge_zone(self, st) -> set:
        """The tiles of area_zone: where an area hit lands; no tile to step to."""
        return set(self.area_zone(st))

    def heal_at(self, p: dict, zone, calm: bool = False, dz: dict | None = None) -> float:
        """The hits share below which pet `p` gets the vet supplies: --pet-heal-at, but only
        --standoff-vet-at for a pet a charger fights while our supplies don't reach CHARGE_SAFE_R
        (stepping in to heal it puts us in the Charge's reach: user 2026-10-13), or one deep in a dip's zone (`dz`,
        dip_zone; wide: a zoa's target, its volley's 7 against --vet-range 5): we stand out of it and step in for a
        channel's finish (dip), the fewer the better. --vet-range 3+ (the Healer's Codex 'Without Borders') heals the
        charger's from outside. One we just walked to ahead of that threshold (TO_PET_AHEAD) gets its channel there, not
        a walk back out first. `calm` (no fight on): CALM_HEAL_AT at most. Deprived of oxygen
        (HuntLoop.oxygen_floor): never above its floor, which the drain takes every pet back down to."""
        at = self.a.pet_heal_at
        if (floor := self.h.oxygen_floor()) is not None:
            at = min(at, floor)
        tile = (p["x"], p["y"])
        ahead = self.walked_ahead[0] == p["serial"] and time.monotonic() < self.walked_ahead[1]
        if (self.a.vet_range < CHARGE_SAFE_R and tile in zone) or (dz and not ahead and self.wide(tile, dz)):
            at = min(at, self.a.standoff_vet_at)
        return min(at, CALM_HEAL_AT) if calm else at

    def landing(self, st, pos, sprayed=None, scorched=None) -> bool:
        """A hit due within seconds with `pos` in its reach: an apparition's blink onto a pet, a sprayer's wave
        (`sprayed`: spray_due), a ground mark (`scorched`: mark_due), a monster's unknown emote (the default), a known
        one onto its target (target_emote_tiles: the anubite's blight, the deathbringer's rain)."""
        if sprayed is None:
            sprayed, scorched = self.spray_due(st, pos), self.mark_due(pos)
        return any(cheb(pos, t) < r for t, r in self.blink_tiles(st).items()) or bool(sprayed or scorched) \
            or any(cheb(pos, t) < r for t, r in self.emote_tiles(st).items()) \
            or any(cheb(pos, t) < r for t, r in self.target_emote_tiles(st).items())

    def stand_off(self, st) -> bool:
        """A charger or another area hitter in the fight (area_zone): keep its distance from it and the pet
        beside it, unless that pet needs healing (heal_at) and our supplies don't reach that far. Mid-channel
        too, and before a potion (HuntLoop.tick): live 20261015_171928 18:57:09-19.5 an apparition came onto
        Logan's tile and hit him -59; he stood there through a potion and a vet channel and its next hit
        took -60 more (8/100). A step doesn't stop a channel healing us (20261014_221341 22:35:50-55); it
        shortens the reach to a pet to 1 (wiki Veterinary). An apparition's "*phases*" onto a pet (blink_tiles):
        off that pet at once, past the repeat gap and the tank's heal, before the landing 1.1-1.6 s later. A sprayer's
        wind-up (its action 18, spray_t) with us in its cone: the same, before its wave's ring reaches us (0.71 s and
        0.1 s a tile), to the tile out of it the fewest steps off (standoff_tile `spray`). Else a stand-off walk stops at
        such a wind-up (spray_stop) for that; its route bends round the cone (spray_watch). A ground mark with us within
        its reach (mark_due: a scorch's wind-up, landing 3-4 s later; a blightwalker's gore, 2.1-3.0 s; the default's
        unknown pieces, DEFAULT_GROUND): the same, off it by the fewest steps before it lands (standoff_tile `scorch`).
        A monster's unknown emote with us within DEFAULT_EMOTE_R of it (emote_tiles, DEFAULT_EMOTE): at once too, as
        for the '*phases*'. A clearwater grouper's bubble within reach of us: out of it first, every tick
        (out_of_pops; an embalmer's puddle the same)."""
        h, now = self.h, time.monotonic()
        self.update(st)                   # a "*phases*" just heard: act on it in this tick, before a song or a channel
        if self.dig_hold(st):
            st, now = h.link.state(), time.monotonic()
            self.update(st)
        if self.out_of_pops(st):
            return True
        if self.spray_t:
            st = h.link.state()           # a wind-up seen: the sprayer's place and facing now (its 0x77 comes with it)
        pos = h.pos(st)
        sprayed, scorched = self.spray_due(st, pos), self.mark_due(pos)
        landing = self.landing(st, pos, sprayed, scorched)
        if self.divers and not landing and self.diver_off(st):
            return True                   # a diver that just struck us is under within its reach of here: off it first
        if DIP and not landing and self.dip(st):
            return True                   # a channel running for a pet in a reach wider than the supplies': in for its finish
        if not landing and self.area_kill(st, pos):
            return True                   # the pets guarding by us bring a target-area hit's zone along: 'All Kill' first
        if not landing and self.sprayer_kill(st, pos):
            return True                   # the pets by us aim an awake black ice's cone at us: 'All Kill' first
        if now - self.standoff_t < STANDOFF_REPEAT_S and not landing:
            return False
        zone = self.area_zone(st, far=DIP)     # with the reach the dip stands out of (the zoas' volley round its target)
        if not zone or all(cheb(pos, t) >= r for t, r in zone.items()):
            self.hops = (0, None, -1e9)
            return False
        if not landing and self.shuttle_hold(st):
            return False
        # the pets on 'All Follow Me', one beside us in the zone: the zone round it comes along with every walk (on guard
        # or fighting they stay; counted for those too the hold kept Logan by the scorch in sim/fight1625.py seed 4)
        carried = self.on_follow and any(not p["dead"] and p["dist"] <= 2 and (p["x"], p["y"]) in zone
                                         for p in self.pets(st))
        if not carried:
            self.hops = (0, None, -1e9)
        if not landing and carried and STANDOFF_FOLLOW_GUARD and self.on_follow and self.guard_needed \
                and not self.follow_called and not self.flee_seers(st):
            # the pets on 'All Follow Me' come along with us and so does the zone round them: 'All Guard Me' first
            log("stand-off: the pets on 'All Follow Me' bring the area hit's reach round them along; 'All Guard Me' first")
            self.guard_t = -1e9
            if self.guard():
                return True
        if not landing and self.hop_hold():
            return False
        dz = self.dip_zone(st)
        heal = [p for p in self.pets(st) if not p["dead"] and (p["x"], p["y"]) in zone
                and (p["frac"] < self.heal_at(p, set(zone), dz=dz) or p["poisoned"])]
        # the stay to heal: those in a reach the dip isn't for (a charger's, the reanimated daemon's), as before it
        stay = [p for p in heal if not self.wide((p["x"], p["y"]), dz)]
        old = self.area_zone(st) if dz else zone
        struck = self.struck_here(st, pos) if STAY_STRUCK and stay and not landing and not self.dipping \
            and all(p["frac"] >= TO_PET_CASTER_AT and not p["poisoned"] for p in stay) else {}
        if struck:
            # in the hit itself for a pet that can wait: a tile in the supplies' reach out of it (a channel goes on), else
            # the stand-off's own below
            to = self.vet_tile(st, [(p["x"], p["y"]) for p in stay], STANDOFF_MOVES) \
                if self.a.vet_range >= SPACING_R + 1 else None
            if to is not None and to[:2] != tuple(pos[:2]) and not self.struck_here(st, to[:2]):
                self.standoff_t = now
                self.count("standoff_struck")
                self.shuttle_note("standoff", tile=to)
                label = "out of the hit's reach"
                log(f"{label}: {to[:2]}, {self.a.vet_range} or less from {stay[0]['name']} ({stay[0]['frac']:.0%})")
                h.doing("standoff", f"Out of an area hit to {to[0]},{to[1]}", to[:2])
                try:
                    with self.around_fights(st):
                        h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * STANDOFF_MOVES,
                                        max_route=2 * STANDOFF_MOVES, mobile_wait=0)
                except Abort as e:
                    if not str(e).startswith(label):
                        raise
                    log(f"{label}: {e}")
                return True
        if stay and not struck and not landing and self.a.vet_range < max(old.values(), default=0) \
                and healing.in_pack(st["world"], h.me(st), VET_SUPPLIES_GRAPHIC):
            # step in (or stay) to heal the tank: with --vet-range SPACING_R + 1 or more, to the vet tile to_pet walks to
            # (vet_tile), never mid-channel (a step shortens its reach to 1); else stay as before. One in a dip's zone
            # instead: its channel begun in the supplies' reach (below), left for the wait, stepped back into for its
            # finish (dip)
            heal = stay
            if self.a.vet_range < SPACING_R + 1 or now < self.vet_busy_until:
                return False
            to = self.vet_tile(st, [(p["x"], p["y"]) for p in heal], STANDOFF_MOVES)
            if to is None or to[:2] == tuple(pos[:2]):
                return False
            self.standoff_t = now
            self.shuttle_note("standoff", tile=to)
            label = "to heal the tank"
            log(f"{label}: {to[:2]}, {max(cheb(to, (p['x'], p['y'])) for p in heal)} from {heal[0]['name']} "
                f"(--vet-range {self.a.vet_range}), {self.zone_depth(zone, to)} into an area hit's reach")
            h.doing("standoff", f"Healing {heal[0]['name']} from {to[0]},{to[1]}", to[:2])
            try:
                h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * STANDOFF_MOVES,
                                max_route=2 * STANDOFF_MOVES, mobile_wait=0)
            except Abort as e:
                if not str(e).startswith(label):
                    raise
                log(f"{label}: {e}")
            return True
        if DIP and not landing and not self.dipping and now >= self.vet_busy_until and self.no_dip is None \
                and any(self.wide((p["x"], p["y"]), dz) and p["dist"] <= self.a.vet_range for p in heal) \
                and self.vet(st):
            return True                   # one to heal in the supplies' reach, deep in an area hit's: its channel begun
            #                               here (the last one's finish found us here), then out for the wait (dip)
        out, fits = None, None            # a channel runs for the dip: out only to a clear tile DIP_OUT_STEPS near
        if self.dipping:
            v = self.view(st)
            steps = self.tiles_within(v, DIP_OUT_STEPS) if v.walk is not None else {}
            # only where the walk there and the way back into the supplies' reach of the dip's pets end before its
            # step in is due, a tile moved at DIP_TILE_S (live 2026-11-12 10:49:19-25: two such walks of 4 steps took
            # Logan 8 steps from the dip's tile with 1.6 s to the finish)
            left = self.dip_finish - now - DIP_LEAD_S - DIP_START_S - DIP_OUT_MARGIN_S
            reach, vr = list(self.dip_reach), self.a.vet_range

            def in_time(t, k, there_and_back: bool = False) -> bool:
                way = max([cheb(t, p) - vr for p in reach] + [k if there_and_back else 0])
                return (k + way) * DIP_TILE_S <= left
            fits = in_time
            out = {t[:2] for t, k in steps.items() if fits(t, k, True)}
        back, said = self.dip_from, []    # said: the tile picked, logged only when walked to
        if back is not None and now - back[1] <= DIP_BACK_S and not (sprayed or scorched) and ClearOf(zone)(back[0]) \
                and tuple(back[0][:2]) not in self.shot_on(self.view(st))[1] \
                and back[0] not in self.fire_tiles(st) and self.off_ok(self.standoff_keep(st, self.view(st)), pos, back[0]):
            to, stay = back[0], None      # after a dip: back where we stood for it, out of the reach
        else:
            to, stay = self.standoff_tile(st, zone, sprayed, scorched, said.append)
        goal = zone                       # the walk's goal when no tile was picked: clear of it
        due = scorched[:2] if scorched else sprayed
        stuck = due is not None and self.standoff_stuck is not None and self.standoff_stuck[0] == due \
            and now - self.standoff_stuck[1] <= STANDOFF_STUCK_S
        if to is None and (sprayed or scorched) and (STANDOFF_HIT_ONLY or stuck):
            # no tile within STANDOFF_MOVES clear of every area hit's reach: off the hit due alone (its cone, its mark's
            # reach + 1), not the same impossible goal again every tick under it (STANDOFF_HIT_ONLY)
            hit = self.landing_zone(st, self.sprayers(st) if sprayed else None)
            if hit and hit != zone:
                what = f"the {sprayed}'s spray" if sprayed else f"the {scorched[1]} on {scorched[0]}"
                self.count("standoff_hit_only")
                log(f"stand-off: no tile within {STANDOFF_MOVES} steps out of every area hit's reach; off {what} alone")
                to, stay = self.standoff_tile(st, hit, sprayed, scorched, said.append)
                goal = hit
        self.dip_from = None
        shallow = False
        if stay and dz and not (sprayed or scorched):
            # every clear tile is in an idle monster's eyes: not the stand deep in a zoa's reach either (simulator,
            # Tidal Tomb level 2, 144 runs: 28 an hour on Logan from zoas' bursts on a pet he stood 3 or less from for
            # 2 s and more, "stand-off: every clear tile is nearer an idle monster ...; staying"), the least deep tile
            # no idle monster would take us on; mid-channel within the supplies' reach of the pets it is for
            near = [(p["x"], p["y"]) for p in heal if p["dist"] <= self.a.vet_range] if self.dipping else None
            to = self.shallow_tile(st, zone, near, fits)
            shallow = to is not None
            if shallow:
                self.count("standoff_shallow")
                log(f"stand-off: no clear tile out of the idle monsters' eyes; to {to[:2]}, "
                    f"{self.zone_depth(zone, to)} into an area hit's reach (here {self.zone_depth(zone, pos)})")
        if stay and not shallow:
            self.pinned_t = now           # in an area hit's reach with no way out of it (bard_target: PINNED_PEACE)
            if stay != self.standoff_stay:
                log(f"stand-off: {stay}")
            self.standoff_stay = stay
            return False
        if out is not None and not shallow and not (sprayed or scorched) and (to is None or tuple(to[:2]) not in out):
            # none that near: through the channel in the supplies' reach, on its least deep tile (vet_tile: 5 off a
            # zoa's target is out of its astral spell and lightning). Not with a spray or a ground mark landing on us:
            # its step-off goes before the channel (run review hunt-20261218-234847-ee7b finding 1: live 01:08:52-56
            # and 01:09:17-21 on Tidal Tomb level 3 "stepping off it to ..." logged 9 and 7 times with no walk, the vet
            # tile swapped in here and refused, then the scorch's -55 and -46 on Logan)
            near = [(p["x"], p["y"]) for p in heal if p["dist"] <= self.a.vet_range]
            vt = self.vet_tile(st, near, DIP_OUT_STEPS) if near else None
            # one in an awake melee monster's keep or no farther from one on us (vet_tile keeps melee_zone, not one on us):
            # the stand-off's own tile instead (STANDOFF_AWAY; live 16:25:15 this walk took Logan 4 steps with the
            # frenzyfin on him following, to (7157, 2138))
            if vt is None or to is None or self.off_ok(self.standoff_keep(st, self.view(st)), pos, vt):
                to = vt
                if to is None or self.zone_depth(zone, to) >= self.zone_depth(zone, pos) \
                        or not fits(to, steps.get(tuple(to), DIP_OUT_STEPS)):
                    return False
                self.standoff_t = now
                self.shuttle_note("standoff", tile=to)
                label = "shallower in an area hit's reach"
                h.doing("standoff", f"Stepping to {to[0]},{to[1]}: the edge of the vet supplies' reach", to[:2])
                try:
                    with self.around_fights(st):
                        h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * DIP_OUT_STEPS,
                                        max_route=2 * DIP_OUT_STEPS, mobile_wait=0)
                except Abort as e:
                    if not str(e).startswith(label):
                        raise
                    log(f"{label}: {e}")
                return True
        if to is None and dz and not (sprayed or scorched):
            # no clear tile in reach of a zone wider than the supplies' reach: the least deep one that no idle monster
            # would take us on, not a blind walk out of it (simulator, Tidal Tomb level 2, 144 runs: with the walk to
            # any clear tile within 12 steps, 139 -> 216 an hour on Logan from monsters that woke on him)
            to = self.shallow_tile(st, zone)
            if to is None:
                return False
            shallow = True
            log(f"stand-off: no clear tile within {STANDOFF_MOVES} steps; to {to[:2]}, {self.zone_depth(zone, to)} into an "
                f"area hit's reach (here {self.zone_depth(zone, pos)})")
        if STANDOFF_ROUTE and self.on_event() and to is not None and not landing and not shallow and not self.dipping:
            to, why = self.standoff_routed(st, zone, to, said)
            if to is None:
                if why != self.standoff_stay:
                    self.count("standoff_route_stays")
                    log(f"stand-off: {why}")
                self.standoff_stay, self.standoff_t = why, now
                return False
        self.standoff_stay = None
        self.standoff_t = now
        if said:
            log(said[-1])
        if not landing:
            self.shuttle_note("standoff", tile=to)
            if to is not None:
                self.loose_around(st)
        label = "out of charge reach"
        h.doing("standoff", f"Standing off an area hitter ({len(zone)} tile(s) in its reach)")
        self.count(f"{scorched[1]}_steps" if scorched else "standoffs")
        stop = None if sprayed or scorched else self.spray_stop
        try:
            with self.around_fights(st, zone if shallow else None):
                if to is not None:
                    # a tile out of a sprayer's cone may be STANDOFF_CONE_MOVES off, its route bent round the pets
                    far = 2 * max(standoff_moves(scorched),
                                  STANDOFF_CONE_MOVES if tuple(pos[:2]) in self.spray_tiles(st) else 0)
                    if STANDOFF_ROUTE and self.on_event() and not landing and not shallow and not self.dipping \
                            and self.standoff_stays(st):
                        # judged so above (standoff_way); a zone new since then bends the way: refused too, judged again
                        far = min(far, int(STANDOFF_ROUTE_X * cheb(pos, to) + STANDOFF_ROUTE_STEPS))
                    h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=far, max_route=far, mobile_wait=0,
                                    stop=stop)
                else:
                    h.mover.walk_to(None, 0, label, goal_fn=ClearOf(goal), urgent=True,
                                    max_moves=standoff_moves(scorched), max_route=standoff_moves(scorched),
                                    mobile_wait=0, stop=stop)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            if f"{label}: no route" in str(e):
                # nowhere to go: off the hit due alone on the next tick (stuck), and no step made, so the rest of this one
                # goes on (the vet supplies, the pets' orders) instead of the same walk refused again and again
                again, self.standoff_stuck = stuck, (due, now)
                if not again:
                    log(f"stand-off cut short: {e}")
                return False
            log(f"stand-off cut short: {e}")
        finally:
            h.mover.avoid.pop("loose", None)
        return True

    def awake_other(self, st, serial: int) -> str | None:
        """'the <kind> 0x...' of a monster in war mode in view other than `serial` (aggro.View's mobs), else None."""
        m = next((m for m in self.view(st).mobs if m["war"] and m["serial"] != serial), None)
        return None if m is None else f"{m['kind']} 0x{m['serial']:08X}"

    def area_kill(self, st, pos) -> bool:
        """AREA_KILL: an awake melee TARGET_AREA hitter whose keep is past STEP_IN_AREA_MAX (FRONT_AREA's: the boiler's 3)
        in view with a live pet on guard within its keep of us and its reach, out of war mode, the hitter not engaged
        (target_zone's zone round that pet, and on us): 'All Kill' at it,
        so they fight it where it is and stand_off keeps us out of their zone, instead of guarding by us and coming
        along with every walk off them. The nearest such one; not with an 'All Kill' or 'All Patrol' of ours running,
        the pets on 'All Follow Me' (a leave's walk; stand_off's 'All Guard Me' first) or an awake pontiff seeing one
        of us, nor at one an 'All Kill' went at within KILL_REPEAT_S, that can't be seen (kill_unseen) or that fights
        another player. True when it went."""
        if not AREA_KILL or self.kill_order is not None or self.patrol is not None or self.follow_called \
                or self.on_follow or self.flee_seers(st):
            return False
        h, now = self.h, time.monotonic()
        world = st["world"]
        labels = world.get("labels") or {}
        pets = [p for p in self.pets(st) if not p["dead"]]
        best = None
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in h.dead or mob.get("x") is None or not (mob.get("flags") or 0) & aggro.WAR:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            ta = TARGET_AREA.get(kind)
            if ta is None or ta[1] <= STEP_IN_AREA_MAX or not aggro.melee(kind):
                continue
            c = (mob["x"], mob["y"])
            idle = [p for p in pets if not p["war"] and p["dist"] < ta[1] and cheb((p["x"], p["y"]), c) <= ta[0]]
            d = cheb(pos, c)
            if not idle or (best is not None and d >= best[0]) or self.engaged(st, s) \
                    or now - self.kill_t.get(s, -1e9) < KILL_REPEAT_S or self.kill_unseen(st, s, now) \
                    or h.live_target(st, s)[0] is None or h.ally_fight(st, mob, s) is not None:
                continue
            best = (d, s, kind, idle, ta)
        if best is None:
            return False
        d, s, kind, idle, ta = best
        if (other := self.awake_other(st, s)) is not None:
            # pets on 'All Kill' guard us no more: another awake monster would have us to itself (simulator, Inferno
            # level 2 seed 6023: 'All Kill' at a boiler beside an awake infernal giant, the giant on Logan, 134 in 15 s)
            if self.area_kill_said != (s, other):
                self.area_kill_said = (s, other)
                log(f"area hit on its target: no 'All Kill' at the {kind} 0x{s:08X}: the {other} is awake too; the "
                    f"pets stay on guard")
            return False
        self.count("area_kills")
        log(f"area hit on its target: the awake {kind} 0x{s:08X} {d} off, "
            f"{' and '.join(p['name'] for p in idle)} on guard within {ta[1] - 1} of us out of the fight (they'd come "
            f"along with us): 'All Kill' at it, the pets fight it there and we keep {ta[1]}+ off them")
        self.all_kill(s, settle=False)    # its "cannot be seen" read later (kill_order_over): the walk off them now
        if self.kill_order == s:
            self.guard_needed = False     # not 'All Guard Me' over it: on_kill or kill_order_over asks for it after
        return True

    def sprayer_kill(self, st, pos) -> bool:
        """--winterlands: in the cone of an awake SPRAY_ORDER sprayer (the black ice) that is ours to fight now
        (HuntLoop.pick_target) and the pets not sent at it: 'All Kill' at it before the step out. Its cone follows the
        pets, by us on guard: out of it alone was 8 steps back, out of 'All Kill''s range, and the patrol back in; the
        pets gone at it, its flank is a few steps off (sprayers). Not while a walk up is unsafe (approach_unsafe)."""
        h, now = self.h, time.monotonic()
        if not getattr(self.a, "winterlands", None):
            return False
        for s, mob, kind, cone in self.sprayers(st):
            if kind in SPRAY_ORDER and s != self.kill_order and tuple(pos[:2]) in cone \
                    and cheb(pos, (mob["x"], mob["y"])) <= WL_KILL_R and self.seen(st, s) \
                    and self.wl_kill_due(st, s, mob, now) and not self.kill_unseen(st, s, now) \
                    and self.approach_unsafe(st) is None and h.pick_target(st) == s:
                log(f"in the cone of the awake {kind} 0x{s:08X} {cheb(pos, (mob['x'], mob['y']))} off, the pets by us: "
                    f"'All Kill' at it, then out of it")
                self.count("sprayer_kills")
                self.guard_needed = False     # a guard owed from the last kill would call them back; due again after it
                self.all_kill(s)
                return True
        return False

    def shallow_tile(self, st, zone: dict, reach: list | None = None, fits=None):
        """stand_off's tile where none within STANDOFF_MOVES is clear of `zone` (or none an idle monster wouldn't see
        us on first): the least deep in it (zone_depth) that no idle monster would take us on (aggro.View.first_on_us)
        and no --never-aggro one sees, out of fire, shallower than here, within --vet-range of every tile of `reach`,
        and (mid-channel) one that `fits`(tile, steps): the dip's step in still comes in time from it; out of an awake
        melee monster's keep, farther from one on us, by a route not past them, out of the cover's shot (standoff_keep);
        at most STANDOFF_SHALLOW_STEPS steps a tile of depth gained, by a route never deeper than here nor nearer an area
        hitter than here; the fewest steps among those, one with a live pet nearer the monster on us first. None: none
        shallower."""
        v = self.view(st)
        if v.walk is None:
            return None
        fire = self.fire_tiles(st)
        keep = self.standoff_keep(st, v)
        shot, exposed = keep[3], self.exposed(st, keep[1])
        here = self.zone_depth(zone, v.pos)
        hitters = [(c, cheb(v.pos, c)) for c in self.hitter_tiles(st)]

        def through(n) -> bool:
            # never deeper than here nor nearer an area hitter than here on the way (STANDOFF_SHALLOW_STEPS)
            return (keep[2] is None or keep[2](n)) and self.zone_depth(zone, n) <= here \
                and all(cheb(n, c) >= lim for c, lim in hitters)
        best, best_c = None, None
        for t, k in self.tiles_within(v, STANDOFF_MOVES, through=through).items():
            d = self.zone_depth(zone, t)
            if k == 0 or d >= here or k > STANDOFF_SHALLOW_STEPS * (here - d) or t[:2] in fire or v.never_near(t) \
                    or v.first_on_us(t, margin=1) or v.awake_first(t, margin=1) \
                    or any(cheb(t, p) > self.a.vet_range for p in reach or ()) or (fits is not None and not fits(t, k)) \
                    or not self.off_ok(keep, v.pos, t) or (shot is not None and shot(t)):
                continue
            c = (d, exposed(t), k)
            if best_c is None or c < best_c:
                best, best_c = t, c
        return best

    def melee_on_us(self, st) -> list[tuple]:
        """[((x, y), reach)] of each monster on us within its melee reach (HuntLoop.attackers; melee_zone leaves these
        out): the stand-off walks away from them (STANDOFF_AWAY). [] with it off."""
        if not STANDOFF_AWAY:
            return []
        mobiles, out = st["world"]["mobiles"], []
        for a in self.h.attackers(st):
            m = mobiles.get(a["serial"]) or {}
            if m.get("x") is not None and a["dist"] <= a["reach"]:
                out.append(((m["x"], m["y"]), a["reach"]))
        return out

    def standoff_keep(self, st, v) -> tuple:
        """The stand-off's tile rules by what fights near (standoff_tile, shallow_tile) -> (melee, on, through, shot,
        kinds): `melee` melee_zone (the tiles kept off an awake melee monster not on us); `on` melee_on_us (a tile only
        farther from each than here); `through` a route's tile predicate for tiles_within, never nearer one of those than
        its reach + 1 or than here, nor beside an area hitter (hitter_tiles; live 18:34:57 a stand-off route went by the
        astral zoa 1 off it) unless we start there (None: none of them); `shot` cover_shot's predicate (None: no shooter
        the cover goes by) and `kinds` its shooters' kinds."""
        melee, on = self.melee_zone(st), self.melee_on_us(st)
        lims = [(c, min(r - MELEE_MARGIN + 1, cheb(v.pos, c))) for c, r in melee.items()] \
            + [(c, min(r + 1, cheb(v.pos, c))) for c, r in on] \
            + [(c, min(2, cheb(v.pos, c))) for c in self.hitter_tiles(st)]

        def through(n) -> bool:
            return all(cheb(n, c) >= lim for c, lim in lims)
        shot, kinds = self.cover_shot(st, v)
        return melee, on, through if lims else None, shot, kinds

    def loose_shot(self, st, v):
        """A tile -> how many awake shooters that no pet of ours fights now would shoot us there (STANDOFF_LOOSE): of the
        cover's (shy_threats) those with no live pet in war mode within COVER_HELD_R; an AT_PETS kind, its shots rarely at
        us, only once it has shot us (shot_on). None: none in view, the switch off, or on a leave (the way on matters)."""
        if not STANDOFF_LOOSE or not STANDOFF_UNSHOT or self.h.fleeing:
            return None
        kills, war, at_us = self.kills(), self.pets_war(st), self.shot_on(v)[0]
        shy = [m for m in self.shy_threats(st, v, every=True) if self.faced.get(m["serial"]) != kills
               and (m["kind"] not in AT_PETS or m["serial"] in at_us)
               and not any(cheb(p, m["pos"]) <= COVER_HELD_R for p in war)]
        return (lambda t: self.shot_at(v, shy, t)) if shy else None

    def loose_around(self, st):
        """For a stand-off walk: the tiles more loose shooters reach than here (loose_shot) among the Mover's `avoid`, so
        its route is one standoff_tile allowed; stand_off takes them out after."""
        v = self.view(st)
        loose = self.loose_shot(st, v)
        if loose is not None and v.walk is not None:
            here = loose(v.pos)
            self.h.mover.avoid["loose"] = {t[:2] for t in self.tiles_within(v, STANDOFF_MOVES) if loose(t) > here}

    @staticmethod
    def off_ok(keep: tuple, here, t) -> bool:
        """`t` (a stand-off's tile) clear of standoff_keep's `melee` and farther than `here` from each monster on us."""
        return ClearOf(keep[0])(t) and all(cheb(t, c) > cheb(here, c) for c, _ in keep[1])

    def exposed(self, st, on: list):
        """A tile predicate: with a monster on us (melee_on_us `on`), no live pet between it and the tile (one nearer
        the monster than the tile is and nearer the tile than the monster is)."""
        live = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p.get("x") is not None] if on else []
        return lambda t: any(not any(cheb(p, c) < cheb(t, c) and cheb(p, t) < cheb(c, t) for p in live) for c, _ in on)

    def shot_on(self, v) -> tuple:
        """The awake monsters in view that shot us within SHOT_ON_S and still stand within SHOT_ON_MOVE of where they shot
        from (shot_watch) -> (their serials, our tiles they shot us on). None on a leave: the way on is what matters there,
        and a stand-off off the tile walked him back among them (simulator, the 2026-11-10 fought leave of Tidal Tomb 2,
        48 seeds: through alive 38 with the tiles kept, 46 without)."""
        if self.h.fleeing:
            return set(), set()
        now = time.monotonic()
        at = {m["serial"]: m["pos"] for m in v.mobs if m["war"]} if self.shot_us else {}
        live = [k for k, (frm, t) in self.shot_us.items()
                if now - t <= SHOT_ON_S and k[0] in at and cheb(at[k[0]], frm) <= SHOT_ON_MOVE]
        return {s for s, _ in live}, {us for _, us in live}

    def cover_shot(self, st, v) -> tuple:
        """The cover's predicate for any tile -> (shot, kinds): `shot`(tile) whether an awake shy monster the cover goes by
        (shy_threats less `faced`) shoots there, its pets-side exemption (on_us_at) judged from that tile, as the cover
        would standing there: a stand-off's tile the cover would walk us back out of (STANDOFF_UNSHOT). (None, "") with
        none in view or the switch off."""
        if not STANDOFF_UNSHOT:
            return None, ""
        kills = self.kills()
        shy = [m for m in self.shy_threats(st, v, every=True) if self.faced.get(m["serial"]) != kills]
        if not shy:
            return None, ""
        pw, (at_us, tiles) = self.pets_war(st), self.shot_on(v)

        def shot(t) -> bool:
            return t[:2] in tiles \
                or self.shot_at(v, [m for m in shy if m["serial"] in at_us] + self.on_us_at(shy, pw, t), t) > 0
        return shot, ", ".join(sorted({m["kind"] for m in shy}))

    def hitter_tiles(self, st) -> list:
        """The (x, y) of each area hitter in view (zone_hitters)."""
        mobiles = st["world"]["mobiles"]
        return [(m["x"], m["y"]) for s in self.zone_hitters(st)
                if (m := mobiles.get(f"0x{s:08X}") or {}).get("x") is not None]

    @contextlib.contextmanager
    def around_fights(self, st, shallow: dict | None = None):
        """For a stand-off walk: around_melee, each monster on us (melee_on_us) at its reach and each area hitter's
        neighbours (hitter_tiles) among the Mover's danger zones, so the route leaves it the far way, not past it; for a
        walk to a shallower tile (`shallow`: the zone), each area hitter nearer than we stand and the zone's tiles
        (its depth costs, as around_areas) too; taken out again after."""
        mv, keys = self.h.mover, []
        pos = self.h.pos(st)
        hit = [(c, max(1, cheb(pos, c) - 1) if shallow else 1) for c in self.hitter_tiles(st)]
        zone = [(c, r - 1) for c, r in (shallow or {}).items() if r > 1]
        for c, r in self.melee_on_us(st) + hit + zone:
            k = f"stand-off:{c[0]},{c[1]}"
            mv.danger[k] = (c, max(r, mv.danger.get(k, (c, 0))[1]))
            keys.append(k)
        try:
            with self.around_melee(st):
                yield bool(keys)
        finally:
            for k in keys:
                mv.danger.pop(k, None)

    def hop_hold(self) -> bool:
        """STANDOFF_HOPS stand-off walks in a row each begun with a pet beside us in the zone (stand_off resets `hops`
        when it finds us out of the zone or no such pet), each within STANDOFF_HOP_S of the last and no kill between:
        no walk. Logged once a run of them. True: held."""
        n, k, t = self.hops
        if n < STANDOFF_HOPS:
            return False
        if k != self.kills() or time.monotonic() - t > STANDOFF_HOP_S:
            self.hops = (0, None, -1e9)
            return False
        why = f"{n} walks in a row and the area hit's reach round the pets beside us still on us; holding here"
        if why != self.standoff_stay:
            self.standoff_stay = why
            self.count("standoff_hop_holds")
            log(f"stand-off: {why}")
        return True

    def shuttle_note(self, rule: str, shooters: frozenset = frozenset(), tile=None):
        """A stand-off walk (`rule` "standoff", to `tile`) or a cover walk ("cover", its `shooters`' serials, from
        `tile`): a cover walk off the last stand-off walk's tile (a tile off it: the walk may end short), within
        STANDOFF_COVER_S of it and no kill between, is one more round of the two (shuttle_hold); not one after another
        walk took us off that tile (the patrol's walk back to its spot)."""
        now, kills = time.monotonic(), self.kills()
        if rule == "standoff":
            h, hk, ht = self.hops
            self.hops = ((h if hk == kills and now - ht <= STANDOFF_HOP_S else 0) + 1, kills, now)
        n, k, last, t, who = self.shuttle
        if k != kills or now - t > STANDOFF_COVER_S:
            n, who = 0, frozenset()
        if rule == "cover" and last is not None and last[0] == "standoff" \
                and (last[1] is None or cheb(tile, last[1]) <= 1):
            n, who = n + 1, who | shooters
        self.shuttle = (n, kills, (rule, None if tile is None else tuple(tile[:2])), now, who)

    def shuttle_hold(self, st) -> bool:
        """STANDOFF_COVER_REPEAT rounds of a stand-off walk and the cover's walk back out of a shot (shuttle_note) with no
        kill between: no stand-off walk (stand_off: but off a landing) while one of those shooters is awake in view and no
        kill comes. Logged once. True: held."""
        n, k, _, _, who = self.shuttle
        if n < STANDOFF_COVER_REPEAT:
            return False
        kills = self.kills()
        awake = [m for m in self.shy_awake(self.view(st)) if m["serial"] in who]
        if k != kills or not awake:
            self.shuttle = (0, kills, None, -1e9, frozenset())
            return False
        why = (f"the cover took us back out of the awake {', '.join(sorted({m['kind'] for m in awake}))}'s shot {n} times "
               f"with no kill; holding here out of it")
        if why != self.standoff_stay:
            self.standoff_stay = why
            self.count("standoff_holds")
            log(f"stand-off: {why}")
        return True

    def clock_hitters(self, st) -> dict:
        """{serial: ((x, y), tiles to keep, kind)}: each CLOCK_AREA monster in war mode in view (CLOCK_KEEP)."""
        import threats
        if not (CLOCK_KEEP or CLOCK_KEEP_KINDS) or not CLOCK_AREA:
            return {}
        world = st["world"]
        labels = world.get("labels") or {}
        out = {}
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or mob.get("x") is None \
                    or not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            kind = type_key(labels.get(key) or mob.get("name"))
            if kind in CLOCK_AREA and (CLOCK_KEEP or kind in CLOCK_KEEP_KINDS):
                out[s] = ((mob["x"], mob["y"]), CLOCK_AREA[kind][0], kind)
        return out

    def clock_window(self, s: int, kind: str, at: float) -> bool:
        """`at` (monotonic) falls in the vet channel's window of CLOCK_AREA monster `s`: from its cue + its
        `clock_after_s` for CLOCK_BEGIN_S."""
        heard = self.clock_t.get(s)
        after = CLOCK_AREA[kind][3]
        return heard is not None and after <= at - heard <= after + CLOCK_BEGIN_S

    def clock_zone(self, st) -> dict:
        """{(x, y): tiles to keep}: each awake CLOCK_AREA monster's tile (clock_hitters)."""
        zone = {}
        for c, r, _kind in self.clock_hitters(st).values():
            zone[c] = max(zone.get(c, 0), r)
        return zone

    def clock_ready(self, st, p: dict) -> bool:
        """Pet `p` is in an awake CLOCK_AREA monster's reach that screamed within CLOCK_BEGIN_S, near enough for the dip's
        step in (--vet-range + DIP_STEPS): a vet channel for it may begin now, from out of its reach (vet_needed), where the
        server begins one (CLOCK_CAN_BEGIN)."""
        if p.get("x") is None or p["dist"] > self.a.vet_range + DIP_STEPS or (CLOCK_CAN_BEGIN and not self.can_begin(st)):
            return False
        now = time.monotonic()
        return any(cheb((p["x"], p["y"]), c) < r and self.clock_window(s, kind, now)
                   for s, (c, r, kind) in self.clock_hitters(st).items())

    def clock_hold(self, st, begun: float | None = None) -> str | None:
        """Why a vet channel begun at monotonic `begun` (default now) would put us in an awake CLOCK_AREA monster's reach
        at a bad time, else None: a live pet in its reach with us out of it (the heal would take the dip in) and no cue of
        its heard within CLOCK_BEGIN_S before `begun` (its next hit is due before the dip's way back out)."""
        hitters = self.clock_hitters(st)
        if not hitters:
            return None
        at = time.monotonic() if begun is None else begun
        pos = tuple(self.h.pos(st)[:2])
        pets = [(p["x"], p["y"]) for p in self.pets(st) if p.get("x") is not None]
        for s, (c, r, kind) in hitters.items():
            heard = self.clock_t.get(s)
            if self.clock_window(s, kind, at):
                continue
            if cheb(pos, c) >= r and any(cheb(p, c) < r for p in pets):
                return (f"the {kind} 0x{s:08X}'s scream reaches {r - 1} round it and the pets are in it; "
                        + (f"its last {at - heard:.1f} s ago" if heard is not None else "none heard yet")
                        + f", the channel waits for the next (begun within {CLOCK_BEGIN_S:g} s of one)")
        return None

    def dip_zone(self, st) -> dict:
        """{(x, y): tiles to keep from it}: target_zone's far entries wider than --vet-range (a zoa's target and the pets
        within its reach, its volley's 7): the zone the dip is for. {} with DIP off."""
        return {t: r for t, r in self.target_zone(st, far=True).items() if r > self.a.vet_range} if DIP else {}

    def wide(self, at, dz: dict) -> bool:
        """No tile within --vet-range of a pet on `at` is clear of `dz` (dip_zone): `at` is deeper than --vet-range in
        such a hit's reach."""
        return any(r - cheb(at, c) > self.a.vet_range for c, r in dz.items())

    def walk_requests(self, st, tile) -> int | None:
        """The walk requests of the route the Mover plans to `tile` from here: a step each, and a turn before each step
        in a new direction, the first from our facing (a request in a new direction only turns: live 2026-11-12, 989 of
        the run's 4,117 requests). None: no route within 2 x DIP_STEPS. Kept while we stand (the dip's wait)."""
        pos = st["movement"]["pos"]
        here = (pos[0], pos[1], pos[3] & 7 if len(pos) > 3 and pos[3] is not None else None)
        if self.dip_req is None or self.dip_req[0] != here:
            self.dip_req = (here, {})
        known, to = self.dip_req[1], tuple(tile[:2])
        if to not in known:
            path, _ = self.h.mover.plan(st, nav.within(to, 0), max_steps=2 * DIP_STEPS)
            n = None
            if path:
                n, face = 0, here[2]
                for a, b in zip(path, path[1:]):
                    d = nav.direction(a, b)
                    n, face = n + 1 + (d != face), d
            known[to] = n
        return known[to]

    def vet_waiting(self, st, dz: dict) -> list[dict]:
        """The pets our running channel was begun for (vet_for) that still need it: dead, poisoned or below their
        threshold (DIP_FAR; [] with it off)."""
        now = time.monotonic()
        if not (DIP and DIP_FAR) or not self.vet_for or now >= self.vet_busy_until or now - self.vet_t > VET_BUSY_S:
            return []
        zone = self.charge_zone(st)
        return [p for p in self.pets(st) if p["serial"] in self.vet_for
                and (p["dead"] or p["frac"] < self.heal_at(p, zone, dz=dz) or p["poisoned"])]

    def vet_corpse(self, st, c: dict) -> bool:
        """A walk to corpse `c` would take us out of --vet-range of a pet our running channel is for (vet_waiting): its
        looting tile is within LOOT_RANGE of it on any side. One already in reach is no walk. VET_CORPSE_AT: only a pet
        dead, poisoned or under it counts, and a corpse waits VET_CORPSE_HOLD_S from its first refusal at most."""
        if c["x"] is None or cheb(self.h.pos(st), (c["x"], c["y"])) <= combat.LOOT_RANGE:
            return False
        far = [p for p in self.vet_waiting(st, self.dip_zone(st))
               if cheb((p["x"], p["y"]), (c["x"], c["y"])) + combat.LOOT_RANGE > self.a.vet_range
               and (not VET_CORPSE_AT or p["dead"] or p["poisoned"] or p["frac"] < VET_CORPSE_AT)]
        if not far or (self.vet_calm(st) and not self.guard_needed
                       and all(not p["dead"] and p["dist"] <= VET_CORPSE_COME for p in far)):
            return False
        return not VET_CORPSE_AT or self.corpse_waits(c)

    def vet_calm(self, st) -> bool:
        """VET_CORPSE_COME: nothing on us or the pets and none sent at anything: on guard they come along with us."""
        return bool(VET_CORPSE_COME) and self.kill_order is None and self.patrol is None \
            and not self.h.attackers(st) and self.h.pets_busy(st) is None

    def corpse_waits(self, c: dict) -> bool:
        """Corpse `c` may still wait for our channel: VET_CORPSE_HOLD_S from the first time it had to."""
        now = time.monotonic()
        return now - c.setdefault("channel_t", now) < VET_CORPSE_HOLD_S

    def diver_hit(self, st, t: float):
        """update's part at a number of DIVER_HIT or more over Logan at `t`: each diver (DIVERS) within DIVER_HIT_R of him
        is taken as the one that struck (its war flag may lag the strike)."""
        pos, labels = self.h.pos(st), st["world"].get("labels") or {}
        for key, m in st["world"]["mobiles"].items():
            if m.get("x") is None or cheb((m["x"], m["y"]), pos) > DIVER_HIT_R:
                continue
            s, kind = serial_of(key), type_key(labels.get(key) or m.get("name"))
            if kind in DIVERS and s not in self.roster and s not in self.h.dead:
                self.divers[s] = {"kind": kind, "hit": t, "at": (m["x"], m["y"]), "under": None}

    def diver_watch(self, st, now: float):
        """The divers that struck Logan (diver_hit) since: where each is, and once it is out of the client's world, that it
        is under there since then; forgotten when it died, comes up again, or DIVER_HIT_S / DIVER_UNDER_S are up."""
        for s, d in list(self.divers.items()):
            m = st["world"]["mobiles"].get(f"0x{s:08X}")
            up = m is not None and m.get("x") is not None
            if s in self.h.dead or (up and d["under"] is not None) \
                    or now - (d["hit"] if d["under"] is None else d["under"]) > \
                    (DIVER_HIT_S if d["under"] is None else DIVER_UNDER_S):
                del self.divers[s]
            elif up:
                d["at"] = (m["x"], m["y"])
            elif d["under"] is None:
                d["under"] = now

    def diver_under(self, tile) -> dict | None:
        """The diver that struck Logan and went under within its swim and strike (DIVERS) of `tile` (diver_watch), else
        None."""
        now = time.monotonic()
        return next((d for d in self.divers.values() if d["under"] is not None and now - d["under"] <= DIVER_UNDER_S
                     and cheb(tile, d["at"]) <= DIVERS[d["kind"]]), None)

    def diver_off(self, st) -> bool:
        """DIVER_STRUCK: a diver that just struck Logan under within its reach of here (diver_under): out of it, the fewest
        idle eyes on the tile, then the fewest steps; else as far as DIVER_STEPS steps get us; over ground no nearer a
        monster's reach or sight than here (side_way). True when it walked."""
        h = self.h
        pos = tuple(h.pos(st)[:2])
        d = self.diver_under(pos)
        if d is None:
            return False
        v = self.view(st)
        if v.walk is None:
            return False
        fire, here, r = self.fire_tiles(st), cheb(pos, d["at"]), DIVERS[d["kind"]]
        cut = set()
        way = self.side_way(v, [m for m in v.mobs if m["war"]], cut)
        tiles = [(min(cheb(t, d["at"]), r + 1), k, t) for t, k in self.tiles_within(
                     v, DIVER_STEPS, through=lambda t: cheb(t, d["at"]) >= min(here, r) and way(t)).items()
                 if k and t[:2] not in fire and cheb(t, d["at"]) > here]
        key = (d["kind"], d["under"])
        if not tiles:
            if self.diver_said != key:
                self.diver_said = key
                log(f"the {d['kind']} that struck us is under at {d['at']}, {here} off: no way farther off it; staying")
            return False
        far, k, to = min(tiles, key=lambda c: (-c[0], round(v.stand_score(c[2])), c[1], c[2]))
        self.diver_said = key
        self.count("diver_walks")
        log(f"the {d['kind']} that struck us is under at {d['at']}, {here} off: off it to {to[:2]}, {k} step(s), "
            f"{cheb(to, d['at'])} off")
        h.doing("standoff", f"Getting away from the {d['kind']} under at {d['at'][0]},{d['at'][1]}", to[:2])
        label = "off the diver"

        def up(s):
            self.diver_watch(s, time.monotonic())
            return None if self.diver_under(d["at"]) is not None else "it is up again"
        try:
            with self.around_melee(st), self.no_pet_route(cut):
                if why := h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * DIVER_STEPS,
                                          max_route=2 * DIVER_STEPS, mobile_wait=0, stop=up):
                    log(f"{label}: stopped ({why})")
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
            return False
        return True

    def dip(self, st) -> bool:
        """A vet channel of ours running with a hurt pet in an area hit's reach wider than --vet-range (area_zone: the
        zoas' volley 7 round the pet it targets): on the dip's tile DIP_LEAD_S before the channel's shortest finish
        (VET_CHANNEL_S after its begin), and held there till the finish; stand_off takes us out again after. The tile:
        within --vet-range of every such pet (else of the most hurt), the least deep in the hits that come often
        (area_zone without the rare ones: 5 off a zoa's target is out of its astral spell and lightning), the fewest
        steps. The walk there is timed by its planned route's requests, the turns too (walk_requests, DIP_REQ_S) and its
        start (DIP_START_S); one that would come after the finish gives way to the most hurt pet's tile when that one
        comes in time (live 2026-11-12: 5 of the 8 dips of 3+ steps came 0.2-0.5 s late, their tiles counted at 0.2 s
        each). Nothing else is begun DIP_WAIT_S before the step in (True: the tick held). `dipping`: such a channel
        runs (HuntLoop.combat_step loots after it); `dip_reach`: the pets it is for. DIP_FAR: a pet the channel was begun
        for that is beyond --vet-range outside such a reach gets the same step in, the stand-off free meanwhile (`dipping`
        off)."""
        h, now = self.h, time.monotonic()
        self.dipping, self.dip_reach = False, []
        if now >= self.vet_busy_until or now - self.vet_t > VET_BUSY_S or self.no_dip is not None:
            return False                  # no channel of ours running, or pets wiped twice: no step into the group's reach
        if self.clock_hold(st, self.vet_t) is not None:
            return False                  # begun off a clock hitter's beat: its finish taken out of its reach
        if self.diver_under(h.pos(st)) is not None:
            return False                  # a diver that just struck us is under by us: no hold here for the finish
        dz = self.dip_zone(st)
        # those the channel is for: dead, poisoned, or below their threshold (heal_at) with DIP_OVER to spare for what
        # healed them meanwhile (a channel for us, or for a pet out of the reach, takes no step in; nor one begun for a
        # pet above that threshold before a zoa's reach was there: the step in for those, tried 2026-11-12, cost Logan 41
        # an hour more in the simulator, 288 runs, with as many pet deaths)
        wide = [p for p in self.pets(st) if p.get("x") is not None and self.wide((p["x"], p["y"]), dz)
                and (p["dead"] or p["frac"] < self.heal_at(p, (), dz=dz) + DIP_OVER or p["poisoned"])]
        if wide:
            self.dipping, self.dip_reach = True, [(p["x"], p["y"]) for p in wide]
        waiting = self.vet_waiting(st, dz)
        if self.dip_in_t == self.vet_t or any(p["dist"] > self.a.vet_range for p in waiting):
            # one beyond our reach, or stepped in for already (held there): the tile serves them all, or the most hurt
            have = {p["serial"] for p in wide}
            wide += [p for p in waiting if p["serial"] not in have]
        if not wide:
            return False
        finish = self.dip_finish = self.vet_t + VET_CHANNEL_S
        if all(p["dist"] <= self.a.vet_range for p in wide):
            if finish - now > DIP_LEAD_S + DIP_WAIT_S:
                return False              # in their reach long before the finish: out of it meanwhile (stand_off)
            h.doing("vet", f"In reach of {wide[0]['name']} for the vet supplies' finish")
            time.sleep(0.1)
            return True
        v = self.view(st)
        if v.walk is None:
            return False
        often, fire = self.area_zone(st, far=True), self.fire_tiles(st)
        tiles = {t: k for t, k in self.tiles_within(v, DIP_STEPS).items() if self.diver_under(t) is None}
        hurt = min(wide, key=lambda p: p["frac"])
        mz = self.melee_zone(st)
        off = ClearOf(mz)                 # out of every awake melee monster's keep (MELEE_KEEP)
        kept = False                      # a tile in reach left out by that keep alone
        cands = []                        # (tile, steps, depth, the pets it reaches, its walk in seconds)
        for pets in (wide, [hurt]):
            best = None
            for t, k in tiles.items():
                if t[:2] in fire or any(cheb(t, (p["x"], p["y"])) > self.a.vet_range for p in pets):
                    continue
                if not off(t):
                    kept = True
                    continue
                c = (DIP_MARGIN and any(cheb(t, (p["x"], p["y"])) > self.a.vet_range - 1 for p in pets),
                     self.zone_depth(often, t), k)
                if best is None or c < best[0]:
                    best = (c, t, k)
            if best is not None and not any(best[1] == c[0] for c in cands):
                (_, depth, k), tile = best[0], best[1]
                req = self.walk_requests(st, tile)
                cands.append((tile, k, depth, pets, DIP_START_S + (req if req is not None else 2 * k) * DIP_REQ_S))
        if not cands:
            if self.dip_none != self.vet_t:
                self.dip_none = self.vet_t
                self.count("dip_none")
                m = self.melee_on(st, (wide[0]["x"], wide[0]["y"])) if kept else None
                log(f"dip: no tile within {DIP_STEPS} steps in the vet supplies' reach of {wide[0]['name']} "
                    f"({wide[0]['dist']} off)"
                    + (f" out of the awake {m['kind']} 0x{m['serial']:08X}'s keep ({mz.get(m['pos'][:2])}+ off it)"
                       if m is not None else "") + "; the channel finishes without it")
            return False
        # the first that arrives before the finish; none does: the sooner there (the next channel begins from it), and,
        # later than DIP_LATE_S, only for a pet that needs it
        tile, k, depth, pets, walk_s = next((c for c in cands if now + c[4] <= finish), min(cands, key=lambda c: c[4]))
        if k == 0:
            # on it already (the most hurt pet's, the other out of reach): held as in their reach above, no walk of no
            # steps a tick (simulator, 288 runs: 66 "dip: ..., 0 step(s)" lines, 431 with the earlier step in)
            if finish - now > DIP_LEAD_S + DIP_WAIT_S:
                return False
            h.doing("vet", f"In reach of {pets[0]['name']} for the vet supplies' finish")
            time.sleep(0.1)
            return True
        if DIP_LATE_S is not None and (late := now + walk_s - finish) > DIP_LATE_S \
                and not any(p["dead"] or p["poisoned"] or p["frac"] < self.a.standoff_vet_at for p in wide):
            if self.dip_skip != self.vet_t:
                self.dip_skip = self.vet_t
                self.count("dips_skipped")
                log(f"dip: no step in for {hurt['name']} ({hurt['frac']:.0%}): {late:.1f} s after the channel's shortest finish")
            return False
        go = finish - DIP_LEAD_S - walk_s
        if now < go - DIP_WAIT_S:
            return False
        if now < go:
            h.doing("vet", f"Waiting to step in for the vet supplies' finish on {pets[0]['name']}", tile[:2])
            time.sleep(min(0.1, go - now))
            return True
        label = "in for the vet supplies' finish"
        self.count("dips")
        if now + walk_s > finish:
            self.count("dips_late")
        log(f"dip: {tile[:2]}, {k} step(s), a walk of {walk_s:.1f} s, {max(cheb(tile, (p['x'], p['y'])) for p in pets)} "
            f"from {', '.join(p['name'] for p in pets)} ({finish - now:.1f} s before the channel's finish"
            + (f", {depth} into an area hit's reach" if depth else "") + ")")
        h.doing("vet", f"Stepping in for the vet supplies' finish on {pets[0]['name']}", tile[:2])
        self.dip_from, self.dip_in_t = (tuple(v.pos[:2]), now), self.vet_t
        try:
            with self.around_melee(st):
                h.mover.walk_to(lambda: tile[:2], 0, label, urgent=True, max_moves=2 * DIP_STEPS,
                                max_route=2 * DIP_STEPS, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"dip: {e}")
        return True

    def standoff_routed(self, st, zone: dict, to, said: list) -> tuple:
        """The stand-off's tile `to`, or the next best one whose way there is one to walk (standoff_way), up to
        STANDOFF_ROUTE_TRIES of them -> (tile, None). None such: `to` all the same, a long way out beats standing in the
        hit; only in a SPRAY_ORDER one's cone (standoff_stays) (None, why): we stay. `said`: standoff_tile's lines. In a
        sprayer's cone, where staying is its wave on us, only the length counts."""
        cone, want, line = tuple(self.h.pos(st)[:2]) in self.spray_tiles(st), to, said[-1:]
        far = 2 * (STANDOFF_CONE_MOVES if cone else STANDOFF_MOVES)
        bad, first = set(), None
        for _ in range(STANDOFF_ROUTE_TRIES):
            why = self.standoff_way(st, to, far, eyes=not cone)
            if why is None:
                if first is not None:
                    self.count("standoff_reroutes")
                    log(f"stand-off: not {first}")
                return to, None
            first = first or f"to {tuple(to[:2])}, {why}"
            bad |= {(to[0] + dx, to[1] + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)}
            to, _ = self.standoff_tile(st, zone, say=said.append, skip=bad)
            if to is None:
                break
        if not self.standoff_stays(st):
            said[:] = line
            return want, None
        return None, f"no way to a clear tile to take, not {first}; staying"

    def on_event(self) -> bool:
        """The Winterlands (--winterlands), the only place where PET_LAG_LOOK, STANDOFF_ROUTE and APPROACH_DETOUR_STEPS act:
        with every rule of 2026-12-26 their batches there gave 9 -> 3 runs of 96 with a Logan death, on Tidal Tomb 3 no gain
        and 16 -> 22 of 384 (docs/SIM.md "Tidal Tomb and Winterlands: the night's rules together")."""
        return bool(getattr(self.a, "winterlands", None))

    def standoff_stays(self, st) -> bool:
        """STANDOFF_ROUTE may keep us where we stand: in the cone of a SPRAY_ORDER sprayer (the black ice), where the long way
        out took more than its one wave (the live 13:15:17 layout, 20 runs: 78 damage by the way, 69 staying)."""
        return self.spray_tiles(st).get(tuple(self.h.pos(st)[:2])) in SPRAY_ORDER

    def standoff_way(self, st, to, far: int, eyes: bool = True) -> str | None:
        """Why the stand-off's walk to `to` (within `far` steps, by around_fights' way) is none to take (STANDOFF_ROUTE):
        longer than STANDOFF_ROUTE_X times the straight distance + STANDOFF_ROUTE_STEPS, or by a tile where an idle
        monster (not the one our 'All Kill' went at) would see us before a pet that wouldn't here nor on `to` (`eyes`).
        None: walk it (no route or no map: the walk itself says so)."""
        v = self.view(st)
        with self.around_fights(st):
            path, walk = self.h.mover.plan(st, nav.within(tuple(to[:2]), 0), max_steps=far)
        if path is None or walk is None:
            return None
        d, n = cheb(v.pos, to), len(path) - 1
        if n > STANDOFF_ROUTE_X * d + STANDOFF_ROUTE_STEPS:
            return f"{n} steps to a tile {d} off"
        known = {m["serial"] for t in (v.pos, to) for m in v.first_on_us(t, margin=1)} | {self.kill_order}
        for t in path[1:-1] if eyes else ():
            at = (*t[:2], v.z_at(tuple(t[:2])))
            eye = next((m for m in v.first_on_us(at, margin=1) if m["serial"] not in known), None)
            if eye is not None:
                return f"by {at[:2]}, {cheb(eye['pos'], at)} off the idle {eye['kind']} 0x{eye['serial']:08X}"
        return None

    def standoff_tile(self, st, zone: dict, spray: str | None = None, scorch: tuple | None = None, say=log, skip=()):
        """Where to stand off to -> (tile, None), or (None, why) to stay: a tile within STANDOFF_MOVES steps
        clear of `zone` and fire that the fewest idle monsters would see before a pet (aggro.View.stand_score),
        out of the reach of a step forward of every awake sprayer (spray_tiles `ahead` SPRAY_AHEAD: beside or behind
        it, as the user stands), the nearest of those, within --vet-range of every live pet near when one such is out
        of their sight, else beyond it. One that more idle monsters would see first than see us here is no stand-off: we
        stay (an area hit on us is better than a fresh monster on us). `spray` (the kind of a sprayer whose wave is due
        on us: spray_due): the fewest steps first, among the tiles no worse by those eyes than here. Live 20261015_171928
        19:49:40 the nearest clear tile was 10 from a second apparition in its sight (it came onto Logan 5 s later,
        -46); 20261015_204514 21:02:02 the only clear tiles in reach of the pets were 3 from an idle reanimated knight:
        it woke and hit Logan -46 (user: "Logan went and stood right in front of a reanimated knight while the pets were
        fighting another mob"). Live 2026-10-28 22:18:03-04.97 (capture 20261028_182147) the tile in reach of the
        pets was 5 steps off down an ocean bedrock's cone; its wave came mid-walk, -42. `scorch` (a ground mark due with
        us within its reach: mark_due's (tile, name, seconds left)) as `spray`. `say`: takes the log line of the tile
        picked (stand_off logs it once it walks there: live 2026-12-25 15:17:53-15:18:06 "stand-off to (7162, 2148)" ten
        times with no walk). `skip`: tiles not to pick (standoff_routed)."""
        v = self.view(st)
        if v.walk is None:
            return None, None
        fire, clear = self.fire_tiles(st), ClearOf(zone)
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 2]
        ahead = self.spray_tiles(st, SPRAY_AHEAD)
        kept = self.standoff_keep(st, v)
        on, shot, exposed = kept[1], kept[3], self.exposed(st, kept[1])
        def closest(t):
            # the nearest idle monster that would see us there first: nearer is likelier to wake (live 21:02:02-07
            # the knight stayed idle 5 s at 6 tiles and woke 5 s after Logan stood 3 from it); an awake one with no
            # target yet as well (aggro.AWAKE_FIRST)
            return min((cheb(m["pos"], t) for m in v.first_on_us(t, margin=1) + v.awake_first(t, margin=1)),
                       default=99)

        heavies = any(not m["war"] and m["weight"] >= STANDOFF_HEAVY[0] for m in v.mobs)

        # a --never-aggro one of that weight too (the greater earth elemental since 2026-12-23): first_on_us leaves those
        # to stand_score's sight test, which ranks every tile of a step-out alike when here is in its sight already
        heavy_never = [m for m in v.mobs if m["never"] and not m["war"] and m["weight"] >= STANDOFF_HEAVY[0]]

        def heavy(t):
            # the idle monsters of a whole pull budget that would see us there before a pet, kept STANDOFF_HEAVY wider
            if not heavies:
                return 0
            mg = STANDOFF_HEAVY[1]
            return sum(m["weight"] for m in v.first_on_us(t, margin=mg) if m["weight"] >= STANDOFF_HEAVY[0]) \
                + sum(m["weight"] for m in heavy_never
                      if v.sees(m, t, m["r"] + mg) and v._before_pet(m, t, mg, aggro.FIRST_GAP))

        par, slams = {}, self.slam_landings(st) if spray and KNOCK_LANDING else []

        def struck(t):
            # where a due slam's hit leaves us walking to `t`: the first tile of the route in its cone (SPRAY_LAG longer)
            # that we stand on when its hit reaches that far (the last one from our arrival on), pushed on -> that
            # tile, or None (out of every such cone in time)
            route = [t]
            while route[-1] in par:
                route.append(par[route[-1]])
            route.reverse()
            now = time.monotonic()
            for c, cone, n, lands, per, facing in slams:
                for i, at in enumerate(route):
                    if at[:2] in cone and (i == len(route) - 1
                                           or lands + per * cheb(at, c) < now + (i + 1) * SLAM_STEP_S):
                        return knock_tile(v.walk, c, at, n, facing)
            return None

        def judged(t):
            # (stand_score, -closest, heavy, where the hit leaves us) for `t`, the worse of it and the hit's landing
            hit = struck(t) if slams else None
            on = (t,) if hit is None else (t, hit)
            return (max(round(v.stand_score(x)) for x in on), -min(closest(x) for x in on), max(heavy(x) for x in on),
                    hit)
        # (seen by, -nearest idle eye, in front of a sprayer, steps, out of vet reach, t, no pet between it and a monster
        # on us, in the cover's shot, in an awake melee monster's keep or no farther from one on us): out of that keep,
        # farther from one on us, by a route not past them (standoff_keep); a wave or scorch due on us: off it whatever
        # the route, those tiles last
        moves = standoff_moves(scorch)
        shot_tiles = self.shot_on(v)[1]       # tiles we were just shot on: only with no other left
        ices = [({"pos": (mob["x"], mob["y"], mob.get("z") or 0)}, SPRAY_R[kind]) for _s, mob, kind, _c
                in self.sprayers(st) if kind in SPRAY_ORDER] if SPRAY_SIGHT_STEPS else []

        def in_sight(t):                      # of an awake black ice (SPRAY_SIGHT_STEPS)
            return any(v.sees(m, t, r) for m, r in ices)

        loose = None if spray or scorch else self.loose_shot(st, v)
        loose_here = loose(v.pos) if loose is not None else 0
        loose_cut = []                        # tiles more loose shooters reach than here, met on the way (loose_shot)

        def way(n) -> bool:
            if kept[2] is not None and not kept[2](n):
                return False
            if loose is not None and loose(n) > loose_here:
                loose_cut.append(n)
                return False
            return True

        def candidates(landing: bool, moves: int) -> tuple[list, bool]:
            cands, melee_cut = [], False
            for t, k in self.tiles_within(v, moves, through=None if landing else way, parents=par).items():
                if not clear(t) or t[:2] in fire or t[:2] in skip:
                    continue
                cut = not self.off_ok(kept, v.pos, t)
                if cut and not landing:
                    melee_cut = True
                    continue
                score, near, weight, hit = judged(t)
                cands.append((score, near, t[:2] in ahead, k, any(cheb(t, p) > self.a.vet_range for p in keep), t,
                              exposed(t), shot is not None and shot(t), cut, weight, hit))
            return [c for c in cands if c[5][:2] not in shot_tiles] or cands, melee_cut
        cands, melee_cut = candidates(bool(spray or scorch), moves)
        # in an awake sprayer's cone with no clear tile within those steps (or only toward or past an awake melee
        # monster): out by up to STANDOFF_CONE_MOVES, the fewest steps first, as for a wave due. Its next wave comes any
        # time: live 2026-12-22 21:09:10, 23:52:32 and 2026-12-23 00:16:37 (hunt-20261222-205956-c72e,
        # hunt-20261222-233635-3153) 'All Kill' at a black ice 12 off left Logan 11-12 behind the pets in its cone (18
        # long, 90 degrees: no tile out of it within 6 steps there), "every clear tile within 6 steps is in an awake melee
        # monster's reach, toward or past it; staying", its shards -63, -64, -64, and 10-11 s later the next on the same
        # tile (00:16:38 and 00:16:48, 01:07:24 and 01:07:35); its flank 7-8 steps off was out of it
        # (a kind whose cone is kept only from its cue, SPRAY_CUE_ONLY, has its own rules between cues: not this)
        # ...and out of a SPRAY_ORDER one's cone by the fewest steps whatever tile nearer the pets there is: every step in
        # it may be the one its wave finds us on (live 2026-12-23 01:07:23: 5 steps across it before 3 out of it)
        # ...and with its wave wound up and no clear tile within the fewer steps: on out of it, not standing there for this
        # wave and the next (22 long: 14 off on its axis the flank is more than 6 steps)
        in_cone = False
        if STANDOFF_CONE_MOVES > moves and not scorch and not (spray and cands) \
                and (cone := self.spray_tiles(st).get(tuple(v.pos[:2]))) is not None and cone not in SPRAY_CUE_ONLY \
                and (not cands or cone in SPRAY_ORDER):
            cands, in_cone = candidates(True, STANDOFF_CONE_MOVES)[0], True
        here_hit = judged(v.pos)
        here = here_hit[:2]
        if not cands:
            if (melee_cut or kept[0] or kept[1]) and not (spray or scorch):    # one due: no staying under it (stand_off)
                return None, (f"every clear tile within {moves} steps is in an awake melee monster's reach, "
                              f"toward or past it; staying")
            if loose_cut:
                return None, (f"every clear tile within {moves} steps, or the way there, is in the shot of the awake "
                              f"{kept[4]} no pet fights; staying")
            return None, None
        if shot is not None and not (spray or scorch or in_cone):
            # not a tile the cover walks us back out of (STANDOFF_UNSHOT); none, here out of the shot: we stay
            unshot = [c for c in cands if not c[7]]
            if unshot:
                cands = unshot
            elif not shot(v.pos):
                return None, f"every clear tile is in the awake {kept[4]}'s shot, here out of it; staying"
            elif loose is not None:
                fewest = min(loose(c[5]) for c in cands)
                cands = [c for c in cands if loose(c[5]) == fewest]
        if not (spray or scorch or in_cone) and (hit_far := self.far_hitters(st, v)):
            fewest = min(self.far_at(v, hit_far, c[5]) for c in cands)     # out of an awake shellpod's reach, where one is
            cands = [c for c in cands if self.far_at(v, hit_far, c[5]) == fewest]
        if spray or scorch or in_cone:
            # by the eyes on the tile and where a slam's hit would leave us no worse than here's; out of every slam in
            # time first, then off the heavy ones' wider eyes, then the fewest steps
            pool = [c for c in cands if (c[0], c[9], c[1]) <= (here[0], here_hit[2], here[1])] or cands
            far = 0 if spray or scorch else SPRAY_SIGHT_STEPS
            pick = min(pool, key=lambda c: (c[8], c[10] is not None, c[9], c[3] + far * (hid := in_sight(c[5])), hid,
                                            c[0], c[4], c[2], c[1]))
        else:
            def best(cs):
                # tiles alike: the lowest (x, y, z), as before 2026-10-28 (tiles_within's walk order, north first, cost
                # the pets: docs/SIM.md "Tidal Tomb: Logan in the bedrock's spray"); a pet between us and a monster on us
                # before the rest but the eyes, and off a heavy idle one's wider eyes (STANDOFF_HEAVY)
                return min(cs, key=lambda c: (c[0], c[9], c[6], c[2], c[1], c[3], c[5]), default=None)
            near, far = best([c for c in cands if not c[4]]), best(cands)
            pick = near if near is not None and near[0] == 0 else far if far[0] == 0 else \
                best([c for c in (near, far) if c is not None])
        # the area hitters themselves don't count for staying: out of their sight is no shelter in their hit's reach
        # (live 2026-11-01 16:54:52, hunt-20261101-165054-62a8: every clear tile in the combustive zoa's sight, ours not
        # behind an Invisible Wall 2 from it, 1 from the pets it scorched; "staying", 100 -> 21 in 8 s: docs/NOTES.md
        # "Tidal Tomb level 2: standing in the combustive zoa's scorch")
        hitters = self.zone_hitters(st)
        stay = (round(v.stand_score(pick[5], hitters)), pick[1])
        stay_here = (round(v.stand_score(v.pos, hitters)), here[1])
        if stay > stay_here and tuple(v.pos[:2]) not in shot_tiles:       # shot on here just now: no shelter either
            return None, (f"every clear tile is nearer an idle monster that would see us before a pet "
                          f"({stay[0] / 10:g} by weight at {-stay[1]} tiles; here {stay_here[0] / 10:g} at "
                          f"{-stay_here[1]}); staying")
        if spray:
            say(f"{spray}'s spray: stepping out of its cone to {pick[5][:2]}, {pick[3]} step(s)"
                + (f", its hit on the way knocking us to {pick[10][:2]}" if pick[10] is not None else "")
                + (", beyond the vet supplies' reach of the pets" if pick[4] else ""))
        elif scorch:
            tile, name, left = scorch
            say(f"{name} on {tile}: stepping off it to {pick[5][:2]}, {pick[3]} step(s), {cheb(pick[5], tile)} from it, "
                f"{GROUND_MARKS[name][6]} landing in {left:.1f} s"
                + (", beyond the vet supplies' reach of the pets" if pick[4] else ""))
        else:
            fresh, awake = round(v.fresh_score(pick[5])), round(v.awake_score(pick[5]))
            shooters = pick[0] - fresh - awake
            # the awake ones with no target yet that had us before a pet here and don't there (aggro.AWAKE_FIRST)
            there = {m["serial"] for m in v.awake_first(pick[5], margin=1)}
            spared = [m for m in v.awake_first(v.pos, margin=1) if m["serial"] not in there]
            say(f"stand-off to {pick[5][:2]}: {pick[3]} step(s), seen by {fresh / 10:g} idle"
                + (f" and {awake / 10:g} awake with no target" if awake else "") + " before a pet"
                + (f" and {shooters} shooter(s) in war mode" if shooters > 0 else "")
                + "".join(f", the pets nearer than us to the awake {m['kind']} 0x{m['serial']:08X} ("
                          f"{cheb(m['pos'], pick[5])} off it, the nearest pet "
                          f"{min((cheb(m['pos'], p) for p in v.pets), default=99)}; here {cheb(m['pos'], v.pos)})"
                          for m in spared)
                + (", beyond the vet supplies' reach of the pets" if pick[4] else "")
                + (f", {min(cheb(pick[5], c) for c, _ in on)} off the monster on us"
                   + (", no pet between" if pick[6] else ", a pet between") if on else ""))
        return pick[5], None

    @staticmethod
    def zone_depth(zone: dict, t) -> int:
        """Tiles inside the nearest edge of an area_zone at tile `t` (0: clear of it)."""
        return max([r - cheb(t, c) for c, r in zone.items()] + [0])

    def vet_tile(self, st, reach: list, steps: int, nearest: bool = False):
        """Where to use the vet supplies from (--vet-range SPACING_R + 1 or more, the Healer's Codex "Without Borders"):
        a tile within `steps` steps, within --vet-range of every tile in `reach` (the pets to heal), SPACING_R from
        every live pet and monster in war mode (off the tank, spacing's rule), out of fire; the least deep in an area
        hit's reach (area_zone), then within --vet-range - 1 of them (a step of the pet's during the 5 s channel keeps
        it in reach), then the fewest idle monsters seeing it, the fewest steps -> (x, y, z), or None. `nearest`: of those
        within SPACING_R steps more than the first takes (to_pet's way round). User 2026-10-21:
        "we seem to go stand directly on our tank which is getting us wallopped by the demon's AOE, but our Without
        Borders healing codex perk lets us heal from 5 tiles away" (live 09:53:52-56 to_pet walked to 1 of the gravebug,
        beside the reanimated daemon at (5241, 675): its bone burst -41 a second later). Shared by to_pet and
        stand_off's step in to heal the tank."""
        # the depth with the dip's zone (`far`): 5 off a zoa's target and the pets by it, not the 4 its lightning reaches;
        # out of every awake melee monster's keep (melee_zone, MELEE_KEEP)
        return self._reach_tile(st, reach, self.a.vet_range, steps, margin=1, spaced=True, clear=False, far=DIP,
                                melee=True, nearest=nearest)

    def loot_tile(self, st, spot) -> tuple:
        """_loot_tile's answer, then loot_past's (LOOT_PAST_AWAKE): a walk that goes by a monster in war mode no pet
        fights waits too, and a wait for another reason still puts the pets on such a one beside us."""
        t, why = self._loot_tile(st, spot)
        if LOOT_PETS_CLEAR and why is None and (held := self.loot_pets_held(st, self.view(st), t, spot)):
            t, why = None, held
        if LOOT_PETS_LOST and why is None and (t is not None or cheb(self.h.pos(st), spot) > combat.LOOT_RANGE) \
                and (lost := self.loot_pets_lost(st)):
            t, why = None, lost
        if LOOT_PAST_AWAKE and (past := self.loot_past(st, self.view(st), t, spot, walk=why is None)):
            return None, why or past
        return t, why

    def loot_pets_lost(self, st) -> str | None:
        """Why no walk to a corpse now (LOOT_PETS_LOST), else None: a monster awake within PETS_LOST_R of us and no live
        pet that will hold it: each one pet_too_late gave up on within PETS_LOST_S, or under PETS_LOST_AT and hit twice
        within PET_RATE_S (pet_lasts)."""
        m = min((m for m in self.view(st).mobs if m["war"]), key=lambda m: cheb(m["pos"], self.h.pos(st)), default=None)
        live = [p for p in self.pets(st) if not p["dead"]]
        if m is None or not live or cheb(m["pos"], self.h.pos(st)) > PETS_LOST_R:
            return None
        now = time.monotonic()
        if any(now - self.late_t.get(p["serial"], -1e9) > PETS_LOST_S
               and not (p["frac"] < PETS_LOST_AT and self.pet_lasts(p["serial"], p["frac"]) < float("inf")) for p in live):
            return None
        return (f"the {m['kind']} is awake and no pet will hold it (" + ", ".join(
            f"{p['name']} {p['frac']:.0%}" for p in live) + "); the corpse waits till the pets are clear")

    def pet_died_since(self, st, t0: float) -> str | None:
        """LOOT_PETS_LOST, between a corpse's items: a pet of ours dead since `t0` with a monster awake within
        PETS_LOST_R of us -> why the rest waits, else None."""
        dead = next((s for s, t in self.dead_since.items() if t >= t0), None) if LOOT_PETS_LOST else None
        if dead is None:
            return None
        m = next((m for m in self.view(st).mobs if m["war"] and cheb(m["pos"], self.h.pos(st)) <= PETS_LOST_R), None)
        return None if m is None else f"{self.roster.get(dead, 'a pet')} died with the {m['kind']} awake"

    def loot_reached(self, st, tile) -> str | None:
        """What reaches `tile` now, for the loot walk there (loop_hunt.LOOT_REJUDGE): an area hit (area_zone) or an awake
        melee monster's keep (melee_zone), as _loot_tile judged it before the walk; None: still clear."""
        if self.zone_depth(self.area_zone(st, far=LOOT_FAR), tile):
            return "an area hit's reach came over"
        return None if ClearOf(self.melee_zone(st))(tile) else "an awake melee monster came beside"

    def loot_pets_held(self, st, v, t, spot) -> str | None:
        """Why the loot of the corpse at `spot` waits for the pets (LOOT_PETS_CLEAR), else None: a live pet below
        --pet-heal-at fighting (in war mode, or a monster in war mode within PET_NEAR of it; one awake in view either
        way) with the tile we loot from (`t`, else here with the corpse in reach, else the corpse's) beyond --vet-range
        of a fighting pet; or a pet dead (a ghost in view) with a monster awake. Looted once the pets are clear (playbook
        P3), the vet in reach meanwhile (P8)."""
        awake = [m for m in v.mobs if m["war"]]
        if not awake:
            return None
        pets = self.pets(st)
        if dead := [p for p in pets if p["dead"]]:
            # a pet's ghost with a monster awake: the fight isn't over and what comes takes us (simulator, level 3 seed
            # 2: "to the corpse ... 28 steps" at 51 hits with both pets dead and a giant combustive zoa on us, dead)
            return (f"{dead[0]['name']} is dead with the {awake[0]['kind']} awake; the corpse waits till the pets are "
                    f"clear")
        fighting = [p for p in pets if not p["dead"]
                    and (p["war"] or any(cheb(m["pos"], (p["x"], p["y"])) <= PET_NEAR for m in awake))]
        low = [p for p in fighting if p["frac"] < self.a.pet_heal_at]
        if not low:
            return None
        pos = tuple(self.h.pos(st)[:2])
        end = tuple(t[:2]) if t is not None else pos if cheb(pos, spot) <= combat.LOOT_RANGE else tuple(spot)
        d, p = max(((cheb(end, (p["x"], p["y"])), p) for p in fighting), key=lambda dp: dp[0])
        if d <= self.a.vet_range:
            return None
        return (f"{low[0]['name']} fights under {self.a.pet_heal_at:.0%}"
                + ("," if p is low[0] else f" and {p['name']} fights") + f" beyond --vet-range {self.a.vet_range} of "
                f"the tile we loot from; the corpse waits till the pets are clear")

    def _loot_tile(self, st, spot) -> tuple:
        """Where to loot the corpse at `spot` from while an area hitter or an awake shy monster (a corpse purger or a
        blightmare in war mode, aggro.shy: it shoots from where it stands) is in view -> (tile, None): walk there;
        (None, None): as before (neither, or here is in reach of the corpse, clear of every area hit and out of every
        shy one's shot); (None, why): wait, no tile within combat.LOOT_RANGE of the corpse is clear of the area hits,
        or each is in a shy one's shot. The tile: clear of every area hit and fire and out of the shy ones' shots,
        within LOOT_RANGE, the fewest monsters in war mode within SPACING_R, the fewest idle eyes, the fewest steps
        (vet_tile's chooser). User 2026-10-21, live 09:54:10: "to the corpse" walked to (5242, 676), a tile from the
        reanimated daemon at (5241, 675) still fighting the pets, in its bone burst's reach (6), 8 s before its death.
        Simulator 2026-10-21, seed 1004: "to the corpse" walked 11 steps into an awake purger's shot at 3-5 tiles, then
        100 -> 6 in 8 s (its shot ~20 and a stacking disease); user 2026-10-21: "stay out of their aggro range". A
        clearwater grouper's bubbles within LOOT_RANGE of the corpse: the same, a tile out of their reach (fire_tiles),
        else a wait out of it (live 2026-10-28 21:13:48-51 Logan looted from beside two, -40). An awake sprayer's cone
        (spray_tiles) over the corpse's tiles with no clear tile reached: a wait too, not the walk in. A corpse with a
        tile within LOOT_RANGE the closed area takes (aggro.View.stealth_closed: a live vampiric consort's spawn spot, no
        pet beside it): a tile it doesn't take, ranked by stand_score, else a wait till the pets stand by (user
        2026-10-31: "I'm not going to stand unguarded near where the vampiric consort spawns"). Out of every awake melee
        monster's keep (melee_zone, MELEE_KEEP) too, else a wait: simulator 2026-12-12 (test_tidal_leave_crab seed 8)
        "to the corpse: looting from (6906, 2051)" walked beside a giant pincer crab (reach 2) fighting the pets, its
        swing and pinch -35 on the way and a pinch 6 s later. With LOOT_FAR the area hits' reach is the rare wide ones'
        too (a zoa's volley, 7 off the pets it reaches)."""
        zone = self.area_zone(st, far=LOOT_FAR)
        mz = self.melee_zone(st)
        mclear = ClearOf(mz)
        v = self.view(st)
        shy = self.loot_shooters(v) if LOOT_SHOT_ALL else self.shy_awake(v)
        idle_shy = any(m["shy"] and not m["war"] for m in v.mobs)
        lr = combat.LOOT_RANGE
        # an awake monster beside the corpse: a tile within LOOT_RANGE of it and SPACING_R of the monster, as off the tank
        # (simulator 2026-10-26, Tidal Tomb seed 6: "to the corpse" 5 steps at 100 hits to beside a provoked ocean
        # bedrock, 13 hits seven seconds later)
        close = [m for m in v.mobs if m["war"] and not m["shy"] and cheb(m["pos"], spot) < lr + SPACING_R]
        bub = self.pop_tiles(st)
        hot = any((spot[0] + dx, spot[1] + dy) in bub for dx in range(-lr, lr + 1) for dy in range(-lr, lr + 1))
        sealed = bool(v.closed) and any(v.stealth_closed((spot[0] + dx, spot[1] + dy))
                                        for dx in range(-lr, lr + 1) for dy in range(-lr, lr + 1))
        field = self.h.mover.avoid.get("traps") or set()
        trapped = any((spot[0] + dx, spot[1] + dy) in field for dx in range(-lr, lr + 1) for dy in range(-lr, lr + 1))
        if not zone and not shy and not idle_shy and not close and not hot and not sealed and not mz and not trapped:
            return None, None
        pos = tuple(self.h.pos(st)[:2])

        def beside(t) -> list[dict]:
            return [m for m in close if cheb(m["pos"], t) < SPACING_R]
        if cheb(pos, spot) <= lr and not self.zone_depth(zone, pos) and not self.shot_at(v, shy, pos) \
                and not beside(pos) and pos not in bub and not v.stealth_closed(pos) and mclear(pos) \
                and pos not in field:
            return None, None
        if zone and all(self.zone_depth(zone, (spot[0] + dx, spot[1] + dy))
                        for dx in range(-lr, lr + 1) for dy in range(-lr, lr + 1)):
            return None, (f"the corpse at {spot} lies {self.zone_depth(zone, spot)} into an area hit's reach, every tile "
                          f"within {lr} of it too")
        t = self._reach_tile(st, [spot], lr, min(combat.VIEW_RANGE, cheb(pos, spot) + lr + 1), margin=0, spaced=False,
                             clear=True, unshot=bool(shy), per_tile=True, melee=True, far=LOOT_FAR,
                             shooters=shy if LOOT_SHOT_ALL else None)
        if t is None and shy:
            return None, (f"the corpse at {spot} lies in the shot of the awake "
                          f"{', '.join(sorted({m['kind'] for m in shy}))}, every tile within {lr} of it too")
        if t is None and hot:
            return None, f"the corpse at {spot} lies in a clearwater grouper's bubbles' reach, every tile within {lr} too"
        if t is None and trapped:
            return None, f"the corpse at {spot} lies in a spike-trap field, every tile within {lr} of it we reach too"
        spray = self.spray_tiles(st) if t is None else {}
        if near := sorted({spray[n] for n in ((spot[0] + dx, spot[1] + dy) for dx in range(-lr, lr + 1)
                                              for dy in range(-lr, lr + 1)) if n in spray}):
            # live 2026-10-28 22:18:08-13 (capture 20261028_182147): every tile within 2 of the corpse we could walk to lay
            # in an ocean bedrock's cone (the ones out of it were wall), "to the corpse" walked in as before, -34
            return None, (f"the corpse at {spot} lies in the {', '.join(near)}'s spray cone, every tile within {lr} of it "
                          f"we reach too")
        if sealed and (c := v.stealth_closed(t[:2] if t is not None else spot)) is not None:
            return None, (f"the corpse at {spot} lies within {aggro.STEALTH_CLOSED_R} of the {c[1]}'s spawn spot {c[0]} "
                          f"with no pet beside us, every tile within {lr} of it we reach too")
        end = t[:2] if t is not None else spot
        if idle_shy and (first := self.shy_first(v, (end[0], end[1], v.z_at(end)))):
            # an idle shy monster (a caster since 2026-10-26) would see us there before a pet: its first target. Simulator,
            # the live 19:30 room (test_caster_room_pets_first): the shadowguard patrolled and killed from the doorway,
            # then "to the corpse" 9 steps into the room woke the master reanimator onto Logan (user: "I don't walk over
            # to other mobs while our pets are fighting (i.e. I avoid being sighted by hostiles)")
            return None, f"the corpse at {spot} lies in an idle {first[0]['kind']}'s sight before the pets'"
        if LOOT_IDLE_NEAR and idle_shy and cheb(pos, end) > 0 and (first := next(
                (m for m in v.mobs if m["shy"] and not m["war"] and (d := cheb(m["pos"], end)) <= LOOT_SHOT_NEAR
                 and d < cheb(m["pos"], pos) and not any(cheb(p, m["pos"]) <= d for p in v.pets)), None)) is not None:
            return None, (f"the corpse at {spot} lies {cheb(first['pos'], end)} from an idle {first['kind']}, nearer than "
                          f"the pets")
        if near := beside(end):
            return None, f"the corpse at {spot} lies beside the awake {near[0]['kind']}, every tile within {lr} of it too"
        if not mclear(end) and (m := self.melee_on(st, end)) is not None:
            return None, (f"the corpse at {spot} lies within {mz.get(m['pos'][:2], 1) - 1} of the awake {m['kind']}, "
                          f"every tile within {lr} of it we reach too")
        return t, None                    # no walkable clear tile found near: the walk as before, round the reach

    @staticmethod
    def loot_shooters(v) -> list[dict]:
        """The loot tile's shooters (LOOT_SHOT_ALL): every caster and ranged monster in war mode in view (aggro.View
        `caster`, `ranged`; aggro.shy's too), not the shy ones alone, each counted in its shot within LOOT_SHOT_NEAR
        whatever our map's sight says (shot_sees' `near`). Live 2026-12-19 15:02:26 a drowned mariner's cast hit Logan
        on (6842, 2087), 3 off it and 20 z above it, where our sight model had it blind."""
        return [{**m, "near": LOOT_SHOT_NEAR} for m in v.mobs if m["war"] and (m["shy"] or m["caster"] or m["ranged"])]

    def loot_past(self, st, v, t, spot, walk: bool = True) -> str | None:
        """Why the loot walk to the corpse at `spot` (to tile `t`, else to within 1 of the corpse; none when we stand in
        its reach) waits (LOOT_PAST_AWAKE): a monster in war mode no pet fights (pet_attackers, pets_hurt) within
        SPACING_R of us or of the walk's planned route (Mover.plan round the area hits and the melee keeps, as the walk
        goes; `walk` False, a wait already: of us alone). The nearest such one on nobody (not on us, not another
        player's fight: elsewhere) gets 'All Kill' (KILL_REPEAT_S, kill_unseen); the walk after, once the pets are on it.
        Run review hunt-20261219-144506-d5fc finding 4: live 15:02:20 a frenzyfin in war mode 3 off Logan,
        FlUOrencePugh beside him on guard, the walk went 1 off it."""
        h = self.h
        pos = tuple(h.pos(st)[:2])
        if walk and t is None and cheb(pos, spot) <= combat.LOOT_RANGE:
            return None                   # no walk
        fought, now = self.pet_attackers(st), time.monotonic()
        # in war mode, not one the pets fight, nor one pacified or provoked onto another (effects' calm: the bard's)
        loose = [m for m in v.mobs if m["war"] and m["serial"] not in fought and not self.pets_hurt(st, m["serial"])
                 and (self.effects.get(m["serial"]) or {}).get("calm", 0) <= now]
        if not loose:
            return None
        path = None
        if walk:
            goal = nav.within(t[:2], 0) if t is not None else nav.within(spot, 1)
            with self.around_areas(st, melee=True):
                path, _ = h.mover.plan(st, goal, max_steps=2 * cheb(pos, spot) + 8)
        route = list(path or ()) or [pos]
        gaps = sorted(((min(cheb(m["pos"], q) for q in route), m) for m in loose), key=lambda dm: dm[0])
        near = [m for d, m in gaps if d <= SPACING_R]
        if not near:
            return None
        m = near[0]
        why = (f"the walk to the corpse at {spot} passes {gaps[0][0]} off the awake {m['kind']} "
               f"({cheb(m['pos'], pos)} off us), which no pet fights")
        mobiles = st["world"]["mobiles"]
        on_us = {serial_of(a["serial"]) for a in h.attackers(st)}
        if CALM_ZONE and (hot := next((m for m in v.mobs if m["kind"] in CALM_HITS and m["serial"] != near[0]["serial"]
                                       and (self.effects.get(m["serial"]) or {}).get("calm", 0) > now
                                       and any(not p["dead"] and cheb((p["x"], p["y"]), m["pos"]) <= PET_NEAR
                                               for p in self.pets(st))), None)) is not None:
            return why + f"; the pets stay on the pacified {hot['kind']}, whose hit goes on"
        for o in near:
            mob = mobiles.get(f"0x{o['serial']:08X}") or {}
            if o["serial"] in on_us or self.elsewhere(st, mob, o["serial"]) is not None \
                    or h.ally_fight(st, mob, o["serial"]) is not None \
                    or now - self.kill_t.get(o["serial"], -1e9) < KILL_REPEAT_S or self.kill_unseen(st, o["serial"], now) \
                    or h.live_target(st, o["serial"])[0] is None:
                continue
            self.count("loot_past_kills")
            log(f"not looting yet: {why}; 'All Kill' at it first")
            self.fought[o["serial"]] = (mob, now)
            self.all_kill(o["serial"])
            return why + "; the pets on it first"
        return why

    @staticmethod
    def shy_awake(v) -> list[dict]:
        """Corpse purgers and blightmares (aggro.shy) in war mode in view: they shoot from where they stand."""
        return [m for m in v.mobs if m["war"] and m["shy"]]

    def pets_war(self, st) -> list[tuple]:
        """The tiles of our live pets in war mode (on_us_at's)."""
        return [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["war"]]

    @staticmethod
    def on_us_at(shy: list, pets: list, at) -> list[dict]:
        """`shy` less one of an AT_PETS kind with a pet (of `pets`, pets_war) nearer it than the tile `at`: it casts at
        the pets and those beside them (the area zones keep us off those), not at one standing on `at`."""
        if not AT_PETS:
            return shy
        return [m for m in shy if m["kind"] not in AT_PETS
                or not any(cheb(q, m["pos"]) < cheb(at, m["pos"]) for q in pets)]

    def shy_on_us(self, st, v) -> list[dict]:
        """shy_awake less those on the pets as seen from where we stand (on_us_at). The cover, to_pet's hold, the
        spacing's and the vet tile's shot go by these; the loot tile judges each tile from itself (_reach_tile)."""
        shy = self.shy_awake(v)
        if not shy or not AT_PETS:
            return shy
        got, at_us = self.on_us_at(shy, self.pets_war(st), v.pos), self.shot_on(v)[0]
        return got + [m for m in shy if m["serial"] in at_us and m not in got]

    def shy_threats(self, st, v, every: bool = False) -> list[dict]:
        """shy_on_us less one fighting someone else (another player or his pets, `elsewhere`) and not us or a pet of
        ours (attackers, pet_attackers): its shot isn't ours to keep out of (user 2026-10-24: "We can just walk past when
        one is fighting someone else"); and less one the crawl waited out of for crawl.SHOT_WAIT_S (`waited`, until the
        next kill) while it isn't on us or a pet: on past it with the pets on guard. The cover, an advance's stop
        (pull_check) and the patrol's waypoints (crawl.Crawl.shot_tiles) go by these. `every`: from shy_awake, the
        pets-side exemption (on_us_at) left to the caller to judge per tile (cover_shot). With SHOT_SEEN_SHY also each
        awake one not shy that has shot us where our model had it out (shot_seen), its shot as far as it hit us from,
        sight or not (`seen_only`, shot_sees)."""
        shy = self.shy_awake(v) if every else self.shy_on_us(st, v)
        if SHOT_SEEN_SHY and self.shot_seen:
            shot = {pair[0] for pair in self.shot_seen}
            shy = shy + [{**m, "seen_only": True} for m in v.mobs if m["war"] and not m["shy"] and m["serial"] in shot]
        if not shy:
            return shy
        mobiles = st["world"]["mobiles"]
        ours = {serial_of(a["serial"]) for a in self.h.attackers(st)} | self.pet_attackers(st)
        kills = self.kills()
        return [m for m in shy if m["serial"] in ours
                or (self.waited.get(m["serial"]) != kills
                    and self.elsewhere(st, mobiles.get(f"0x{m['serial']:08X}") or {}, m["serial"]) is None)]

    def shot_here(self, st) -> list[dict]:
        """The awake shy monsters ours to keep out of (shy_threats) whose shot reaches us where we stand (CASTER_R,
        RANGED_R, in their sight): what the walk in's wait for the pets doesn't stand in (HuntLoop._wait_together)."""
        v = self.view(st)
        return [m for m in self.shy_threats(st, v) if self.shot_at(v, [m], v.pos)]

    @staticmethod
    def shot_at(v, shy: list, tile) -> int:
        """How many of the `shy` monsters' shots reach `tile` (shot_sees)."""
        return sum(1 for m in shy if shot_sees(v, m, tile))

    @contextlib.contextmanager
    def around_areas(self, st, melee: bool = False):
        """For a walk: every area hit's reach (area_zone) among the Mover's danger zones, so a route round it is taken
        when there is one (Mover.danger_cost); taken out again after. Yields whether any went in (the caller bounds the
        walk's route then: a bounded search keeps a detour short, else it goes through). `melee`: every awake melee
        monster's keep (melee_zone) too (the loot walk)."""
        mv, keys = self.h.mover, []
        zone = merge_zones(self.area_zone(st), self.melee_zone(st)) if melee else self.area_zone(st)
        for c, r in zone.items():
            if r > 1:
                k = f"area:{c[0]},{c[1]}"
                mv.danger[k] = (c, r - 1)          # inside: nearer than r (ClearOf)
                keys.append(k)
        try:
            yield bool(keys)
        finally:
            for k in keys:
                mv.danger.pop(k, None)

    def _reach_tile(self, st, reach: list, r: int, steps: int, margin: int, spaced: bool, clear: bool,
                    unshot: bool = False, per_tile: bool = False, far: bool = False, melee: bool = False,
                    shooters: list | None = None, nearest: bool = False):
        """vet_tile's and loot_tile's chooser: a tile within `steps` steps (`nearest`: and within SPACING_R steps more than
        the first such tile takes) and `r` of every tile in `reach`, out of fire;
        `spaced`: SPACING_R from every live pet and monster in war mode; `clear`: clear of every area hit; `unshot`: out
        of every awake shy monster's shot (shot_at); `melee`: out of every awake melee monster's keep (melee_zone).
        Ranked by the depth in an area hit's reach, the awake shy monsters
        that shoot there, the monsters in war mode within SPACING_R, beyond r - `margin` of `reach`, the idle eyes
        (aggro.View.stand_score), the steps -> (x, y, z), or None."""
        v = self.view(st)
        if v.walk is None:
            return None
        zone, fire = self.area_zone(st, far), self.fire_tiles(st)
        # `per_tile` (the loot tile): the pets-side exemption judged from each tile, not from where we stand (live
        # 2026-10-31 19:14:46, hunt-20261031-184304-5745: 13 off a combustive zoa with the pets 12 off it, a tile 3
        # from it counted out of its shot; the loot walk there left the pets, docs/NOTES.md "Tidal Tomb level 2: dead
        # after a loot walk away from the pets")
        shy, pw = (self.shy_awake(v), self.pets_war(st)) if per_tile else (self.shy_on_us(st, v), None)
        if shooters is not None:
            shy = shooters                # loot_tile's (loot_shooters: LOOT_SHOT_ALL)
        war = [m["pos"][:2] for m in v.mobs if m["war"]]
        keep = war + [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        hit_far = self.far_hitters(st, v) if spaced else []       # the vet tile's: an awake shellpod no pet fights
        off = ClearOf(self.melee_zone(st)) if melee else None
        cands = []
        for t, k in self.tiles_within(v, steps).items():
            if t[:2] in fire or any(cheb(t, p) > r for p in reach) \
                    or (spaced and any(cheb(t, n) < SPACING_R for n in keep)) or (off is not None and not off(t)):
                continue
            depth = self.zone_depth(zone, t)
            if clear and depth:
                continue
            on = self.on_us_at(shy, pw, t) if per_tile and shy else shy
            shot = (self.shot_at(v, on, t) if on else 0) + self.far_at(v, hit_far, t)
            if unshot and shot:
                continue
            cands.append((depth, shot, sum(cheb(t, n) < SPACING_R for n in war),
                          any(cheb(t, p) > r - margin for p in reach), k, t))
        if not cands:
            return None
        if nearest:
            within = min(c[4] for c in cands) + SPACING_R
            cands = [c for c in cands if c[4] <= within]
        best = min(cands)[:4]
        return min((c for c in cands if c[:4] == best), key=lambda c: (round(v.stand_score(c[5])), c[4]))[5]

    def retreat_from(self, st) -> list[dict]:
        """The attackers a retreat backs off from: below --retreat-at, each on us within its melee reach
        (HuntLoop.attackers' `reach`, the frenzyfins' 2). 1 until 2026-12-12: live 16:25:13-16 a greater frenzyfin's
        swings and spin from 2 took Logan 100 -> 35 -> dead with no retreat (STANDOFF_AWAY). The stand-off doesn't hand
        over to it (tried: returning to care below --retreat-at, the heal and the area peace took the ticks and no walk
        came, test_sim test_tidal_leave_coming); it walks away from the monster itself.
        With no heal potion ready (dry: RETREAT_DRY) and a hit on us within HIT_ON_US_S, also each monster in war mode
        within its melee reach + RETREAT_DRY_X of us, and every awake area hitter (zone_hitters) within CASTER_R when we
        stand in its zone (area_zone): playbook P17, P4, P2 (a hit from 2 is a reach of 2). Live 2026-12-16 14:43:15-25
        (hunt-20261216-144044-ce82, run review finding 2) Logan stood at 55 then 30 hits, the potion drunk 2 s before, 2
        off two awake radiant burrowbugs (melee reach 1) and played Provocation twice: -34, -25, no retreat. Below
        --heal-at instead of --retreat-at, the simulator's Ossuary level 3 (96 runs, seed 17) had runs with a death 4 -> 6,
        5 of the 6 with a retreat in their last 15 s, three begun at 63-79 hits (a jackal spirit followed)."""
        me = st["world"]["self"]
        if me.get("hits") is None or self.h.frac(me) >= self.a.retreat_at:
            return []
        dry = RETREAT_DRY and not self.potion_ready(st) \
            and time.monotonic() - self.h.hurt_t.get(self.h.me(st), -1e9) <= HIT_ON_US_S
        out = [a for a in self.h.attackers(st) if a["dist"] <= a["reach"]]
        if not dry:
            return out
        v, have = self.view(st), {serial_of(a["serial"]) for a in out}
        zone = self.area_zone(st)
        hitters = self.zone_hitters(st) if not ClearOf(zone)(v.pos) else set()
        for m in v.mobs:
            d = cheb(m["pos"], v.pos)
            if m["serial"] in have or not m["war"] or m["serial"] in self.h.dead:
                continue
            if d <= aggro.melee_reach(m["kind"]) + RETREAT_DRY_X:
                how = "in war mode within its reach and a step"
            elif m["serial"] in hitters and d <= CASTER_R:
                how = "an awake area hitter with us in its zone"
            else:
                continue
            out.append({"serial": f"0x{m['serial']:08X}", "name": m["kind"], "dist": d,
                        "reach": aggro.melee_reach(m["kind"]), "how": how})
        return out

    def potion_ready(self, st) -> bool:
        """A heal potion in the pack whose cooldown (healing.POTION_COOLDOWN_S from the last one drunk) is over."""
        due = (self.h.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic()
        return due <= 0 and bool(healing.heal_potions(st["world"], self.h.me(st)))

    def retreat(self, st) -> bool:
        h, now = self.h, time.monotonic()
        me = st["world"]["self"]
        if now - self.retreat_t < RETREAT_REPEAT_S:
            return False
        near = self.retreat_from(st)
        if not near:
            return False
        tiles = []
        for a in near:
            m = st["world"]["mobiles"].get(a["serial"]) or {}
            if m.get("x") is not None:
                tiles.append((m["x"], m["y"]))
        self.retreat_t = now
        label = "retreat"
        h.doing("retreat", f"Backing off from {near[0]['name'] or near[0]['serial']} "
                           f"({me.get('hits')}/{me.get('hits_max')} hits)")
        pack = self.retreat_pack(st)
        to = self.retreat_tile(st, tiles, pack=pack)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        by = f", {min(cheb(to, p) for p in pets)} from the pets" if to is not None and pets else ""
        log(f"retreating {RETREAT_R} tiles from {', '.join(str(a['name']) for a in near)} at "
            f"{me.get('hits')}/{me.get('hits_max')} hits; the pets hold it"
            + (f"; to {to[:2]}, out of sight of idle monsters where it can{by}" if to else ""))
        self.count("retreats")
        if pack:
            h.mover.avoid["retreat"] = {(x + dx, y + dy) for (x, y), k in pack for dx in range(-k, k + 1)
                                        for dy in range(-k, k + 1)}
        try:
            if to is not None:
                h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=3 * RETREAT_R, max_route=3 * RETREAT_R,
                                mobile_wait=0)
            else:
                h.mover.walk_to(None, 0, label, goal_fn=nav.beyond(tiles, RETREAT_R - 1), urgent=True,
                                max_moves=2 * RETREAT_R, mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"retreat cut short: {e}")
        finally:
            h.mover.avoid.pop("retreat", None)
        return True

    def retreat_pack(self, st) -> list:
        """The monsters in war mode within 2 x RETREAT_R of us as (tile, its swing's reach + 1): what a retreat's walk
        keeps out of (RETREAT_PACK; [] with it off)."""
        if not RETREAT_PACK:
            return []
        v = self.view(st)
        return [(tuple(m["pos"][:2]), aggro.melee_reach(m["kind"]) + 1) for m in v.mobs
                if m["war"] and m["serial"] not in self.h.dead and cheb(m["pos"], v.pos) <= 2 * RETREAT_R]

    def retreat_tile(self, st, attackers: list, r: int = RETREAT_R, pack=()):
        """Where to back off to: a tile `r` (RETREAT_R) from every attacker within 2 x `r` steps that the
        fewest idle monsters would see (aggro.View.stand_score, a --never-aggro one above all), out of area
        hits and fire, then one within --vet-range - 1 of a live pet (RETREAT_PET_R, the pets' cover), the nearest of
        those; None without the map. Live 20261015_090607: backing off 7 tiles west from an apparition put Logan 10
        tiles from a second one, in its sight, and it came straight for him (-49) (user 2026-10-15: while the pets
        fight, a monster that sees us aggroes on us directly). The pets' cover since 2026-10-31 (live 11:49:34: 7 tiles
        north-west from a shade wolf, 10 from the pets, where a hidden second wolf and the forgotten soul that had him
        as its target took him 46 -> 3 in 2.7 s; sim/fight1031.py 1149: the same tile 7 of 24 seeds, 2 deaths)."""
        v = self.view(st)
        if v.walk is None:
            return None
        zone, fire = self.charge_zone(st), self.fire_tiles(st)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        cover = self.a.vet_range - 1

        def best_of(tiles: dict, off: int):
            best, best_c = None, None
            for t, k in tiles.items():
                if min(cheb(t, a) for a in attackers) < r or t[:2] in zone or t[:2] in fire \
                        or any(cheb(t, p) < off for p, _k in pack):
                    continue
                c = (round(v.stand_score(t)), 0 if any(cheb(t, p) <= cover for p in pets) else 1, k)
                if best_c is None or c < best_c:
                    best, best_c = t, c
            return best
        if pack:
            # a step out of a swing's reach we stand in is free, one into it or nearer its owner is not. Live 2026-12-20
            # 18:52:12 (hunt-20261220-184514-4214) a retreat from the apostate medic beside him took Logan 9 steps north
            # past her and the captain to (7390, 1178), -34 and -35 on the way, dead 5 s later
            def clear(n):
                return all(cheb(n, p) > k or cheb(n, p) > cheb(v.pos, p) for p, k in pack)
            around = self.tiles_within(v, 2 * r, through=clear)
            for off in (RETREAT_PACK, 0):
                to = best_of(around, off)
                if to is not None:
                    return to
        return best_of(self.tiles_within(v, 2 * r), 0)

    def vet_pets(self, st, pets, calm: bool = False) -> list[dict]:
        """Those of `pets` a channel begun now is for: dead, poisoned or below their threshold (heal_at), in reach, in a
        clock hitter's reach just after its hit (clock_ready: the dip steps in for the finish) or begin_out's."""
        zone, dz = self.charge_zone(st), self.dip_zone(st)
        return [p for p in pets if (p["dead"] or p["frac"] < self.heal_at(p, zone, calm, dz) or p["poisoned"])
                and (p["dist"] <= self.a.vet_range or self.clock_ready(st, p) or self.begin_out(st, p, dz))]

    def short_of_hits(self, st) -> bool:
        """We are DIP_BEGIN_SHORT hits short or more: the server begins a vet channel for us, whatever the pets' distance."""
        me = st["world"]["self"]
        return me.get("hits") is not None and (me.get("hits_max") or 0) - me["hits"] >= DIP_BEGIN_SHORT

    def can_begin(self, st) -> bool:
        """The server would begin a vet channel here now: for us (short_of_hits) or a hurt pet in the supplies' reach."""
        return self.short_of_hits(st) or any(p["dist"] <= self.a.vet_range and (p["dead"] or p["frac"] < 1 or p["poisoned"])
                                             for p in self.pets(st))

    def begin_out(self, st, p: dict, dz: dict) -> bool:
        """DIP_BEGIN_OUT: hurt pet `p`, beyond the supplies' reach and deep in a dip's zone (`dz`: wide), near enough by its
        route for the dip's step in, us short of hits ourselves: the channel begins for us here, the dip takes it to her."""
        if not DIP_BEGIN_OUT or not dz or self.no_dip is not None or p["dist"] > self.a.vet_range + DIP_STEPS \
                or not self.short_of_hits(st) or not self.wide((p["x"], p["y"]), dz):
            return False
        steps = self.pet_steps(st, p)
        return steps is not None and steps <= DIP_STEPS

    def vet_needed(self, st, pets, us_below: float | None = None, calm: bool = False) -> str | None:
        me = st["world"]["self"]
        hurt = self.vet_pets(st, pets, calm)
        if ghost := next((p for p in hurt if p["dead"]), None):
            return f"{ghost['name']} is dead (a channel resurrects it)"
        if hurt:
            p = min(hurt, key=lambda p: p["frac"])
            return f"{p['name']} at {p['frac']:.0%}" + (" (poisoned)" if p["poisoned"] else "")
        if me.get("hits") is not None and self.h.frac(me) < (self.a.heal_at if us_below is None else us_below):
            # they heal us with no pet in reach: live 20261015_090607 09:16:36-41, the pets 4-5 tiles off at
            # --vet-range 2, "You finish using veterinary supplies." and +22 on Logan; the user 2026-10-15: "Logan
            # should have vet supply-bandaged himself when he got low even though he wasn't close enough to heal
            # the pets" (17:53, 100 -> 20 with no channel started)
            return f"us at {me.get('hits')}/{me.get('hits_max')}"
        return None

    def vet(self, st, us_below: float | None = None, calm: bool = False, moving: bool = False) -> bool:
        """Veterinary supplies when vet_needed and no channel runs: the stock double-click on the
        smallest stack (healing.in_pack: any bag depth, no bag opened), its answer read. `us_below`: our
        own share of hits that calls for it instead of --heal-at (on the run: 1.0, any damage). `calm`: no fight on,
        the pets' threshold is CALM_HEAL_AT (heal_at). Not while a heal potion of ours is on its way (HuntLoop.sip,
        drink_on_the_move): the server's item-use delay would refuse one of the two clicks, and the potion goes first.
        `moving`: neither the hotkey press nor the answer waited for here (VetPress, vet_press_tick)."""
        self.update(st)                   # a channel begun or finished since the last look (his own vet loop too)
        h, now = self.h, time.monotonic()
        if now < self.vet_busy_until or h.sip is not None or self.vet_press is not None:
            return False
        pets = self.pets(st)
        if VET_US_FIRST and self.us_at_risk(st):
            pets = [p for p in pets if p["dead"] or p["frac"] < VET_US_FIRST_AT]
        why = self.vet_needed(st, pets, us_below, calm)
        if why is None:
            return False
        if not why.startswith("us ") and (hold := self.clock_hold(st)) is not None:
            if self.clock_held != hold.split("'s")[0]:
                self.clock_held = hold.split("'s")[0]
                self.count("clock_holds")
                log(f"vet supplies: {hold}")
            return False
        stacks = healing.in_pack(st["world"], h.me(st), VET_SUPPLIES_GRAPHIC)
        if not stacks:
            if not self.no_vet_posted:
                self.no_vet_posted = True
                h.memory.juncture("hunt", "low_supplies", f"No veterinary supplies left ({why})", "attention",
                                  {"item": "veterinary supplies", "why": why})
                log("low supplies: no veterinary supplies")
            return False
        serial, it = stacks[0]
        h.doing("vet", f"Veterinary supplies: {why}")
        if moving:
            self.vet_press = VetPress(serial, it.get("amount"), why, now + h.human.reaction("hotkey"))
            return True
        h.human.wait("hotkey")
        mark = len(h.link.events)
        h.link.act(actions.dclick(serial))
        got = h.wait_for(lambda s: any(self._vet_reply(e) for e in h.link.events[mark:]), 1.5)
        reply = next((r for e in h.link.events[mark:] if (r := self._vet_reply(e))), None) if got else None
        self._vet_answer(st, reply, pets, calm, why, it.get("amount"), time.monotonic())
        return True

    def vet_press_tick(self, st):
        """The step of the VetPress on its way: its double-click once due, dropped when by then the walk is over, a potion
        or another channel is out, a fight is on or no pet in the supplies' reach needs it (the server begins none with us
        whole and every hurt pet beyond it); then its answer once heard, or 1.5 s without one, as vet reads it."""
        h, press, now = self.h, self.vet_press, time.monotonic()
        if press.sent is None:
            if not h.mover.walks or h.sip is not None or now < self.vet_busy_until \
                    or not self.vet_pets(st, self.pets(st), calm=True) or self.view(st).engaged():
                self.vet_press = None
            elif now >= press.due:
                press.mark, press.sent = len(h.link.events), now
                h.link.act(actions.dclick(press.serial))
            return
        evs, ets = h.link.events, h.link.event_t
        got = next(((r, ets[i]) for i in range(press.mark, len(evs)) if (r := self._vet_reply(evs[i]))), None)
        if got is None and now - press.sent < 1.5:
            return
        self.vet_press = None
        reply, at = (got[0], now - heard_age(got[1])) if got is not None else (None, now)
        self._vet_answer(st, reply, self.pets(st), True, press.why, press.amount, at)

    def _vet_answer(self, st, reply: str | None, pets: list, calm: bool, why: str, amount, now: float):
        """The vet supplies' click answered with `reply` (_vet_reply; None: nothing heard) at `now`."""
        if reply == "begin":
            self.vet_t, self.vet_busy_until = now, now + VET_BUSY_S
            self.vet_for = frozenset(p["serial"] for p in self.vet_pets(st, pets, calm))
            self.count("vet")
            log(f"vet supplies ({amount} left): {why}")
        elif reply == "needless":
            self.vet_busy_until = now + VET_IDLE_S
        elif reply == "busy":
            self.vet_busy_until = now + VET_BUSY_S        # a channel runs (its finish line frees it: update)
        else:
            self.vet_busy_until = now + USE_RETRY_S

    def us_at_risk(self, st) -> bool:
        """VET_US_FIRST: a number on us within VET_US_FIRST_S, or a hit announced onto our tile due (landing)."""
        h = self.h
        if time.monotonic() - h.hurt_t.get(h.me(st), -1e9) <= VET_US_FIRST_S:
            return True
        pos = h.pos(st)
        return pos is not None and self.landing(st, pos)

    @staticmethod
    def _vet_reply(e) -> str | None:
        if e.get("ev") == "speech_heard":
            return {TEXT_VET_BEGIN: "begin", TEXT_VET_NEEDLESS: "needless", TEXT_VET_FAR: "far",
                    TEXT_ITEM_WAIT: "busy"}.get(e.get("text"))
        if e.get("ev") == "cliloc" and e.get("cliloc") == CLILOC_ACTION_WAIT:
            return "wait"
        return None

    def pet_rate(self, serial: int) -> float:
        """The share of its hits pet `serial` lost a second over the last PET_RATE_S (pet_log); a single drop (one hit, or
        the pet's hits first seen) is no rate: 0."""
        now, seen = time.monotonic(), list(self.pet_log.get(serial) or ())
        drops = [a[1] - b[1] for a, b in zip(seen, seen[1:]) if now - b[0] <= PET_RATE_S and b[1] < a[1]]
        return sum(drops) / PET_RATE_S if len(drops) > 1 else 0.0

    def pet_lasts(self, serial: int, frac: float) -> float:
        """The seconds pet `serial` at `frac` lives on at the rate it loses hits (pet_rate); inf: at none."""
        rate = self.pet_rate(serial)
        return frac / rate if rate else float("inf")

    def pet_steps(self, st, p: dict) -> int | None:
        """The steps of the route the Mover plans into the vet supplies' reach of pet `p`, as long as to_pet would walk at
        most; None: no such route. Kept while neither of us moves."""
        here, at = tuple(self.h.pos(st)[:2]), (p["x"], p["y"])
        known = self.pet_routes.get(p["serial"])
        if known is None or known[:2] != (here, at):
            path, _ = self.h.mover.plan(st, nav.within(at, self.a.vet_range), max_steps=2 * p["dist"] + TO_PET_DETOUR_STEPS)
            known = self.pet_routes[p["serial"]] = (here, at, len(path) - 1 if path else None)
        return known[2]

    def walk_at(self, st, p: dict, zone, calm: bool, dz: dict) -> float:
        """The hits share below which to_pet walks to live pet `p` beyond the vet supplies' reach: heal_at, with a fight on
        TO_PET_WALK_AT at most, and TO_PET_AHEAD: raised by what the pet loses while we walk to it (pet_rate over
        pet_steps), to heal_at's own without the dip's zone at most."""
        at = self.heal_at(p, zone, calm, dz)
        if not calm:
            at = min(at, TO_PET_WALK_AT)
        if not TO_PET_AHEAD or not (rate := self.pet_rate(p["serial"])):
            return at
        top = self.heal_at(p, (), calm)
        if not at <= p["frac"] < min(top, at + rate * (2 * p["dist"] + TO_PET_DETOUR_STEPS) * DIP_TILE_S):
            return at                         # below it already, or above it by the longest route walked: none to plan
        steps = self.pet_steps(st, p)
        return at if steps is None else min(top, at + rate * steps * DIP_TILE_S)

    def on_us_for_walk(self, st) -> list[dict]:
        """HuntLoop.attackers for to_pet's hold. TO_PET_GUESSED: with us at --heal-at or more, less each caster or ranged
        monster it only guesses at (in its reach while we took damage, no swing seen) whose shot doesn't reach our tile."""
        h, on_us = self.h, self.h.attackers(st)
        me = st["world"]["self"]
        if not TO_PET_GUESSED or not on_us or me.get("hits") is None or h.frac(me) < self.a.heal_at:
            return on_us
        v = self.view(st)
        mobs = {m["serial"]: m for m in v.mobs}

        def out_of_shot(a) -> bool:
            m = mobs.get(serial_of(a["serial"]))
            return a["how"].endswith(" in war mode in reach while we take damage") and m is not None \
                and not shot_sees(v, m, v.pos)
        return [a for a in on_us if not out_of_shot(a)]

    def pet_too_late(self, st, p: dict, to) -> str | None:
        """Why no walk to live pet `p` (to `to`, else beside it): the planned route's steps (DIP_TILE_S each) and the vet
        channel after them outlast it (pet_lasts, TO_PET_LASTS). None: in time, or no route planned (the walk says so)."""
        lasts = self.pet_lasts(p["serial"], p["frac"]) if TO_PET_LASTS and not p["dead"] else float("inf")
        if lasts > (2 * p["dist"] + TO_PET_DETOUR_STEPS) * DIP_TILE_S + VET_CHANNEL_S:
            return None                       # in time by the longest route walked: none to plan
        goal = nav.within(to[:2], 0) if to is not None else nav.within((p["x"], p["y"]), max(1, self.a.vet_range - 1))
        with self.around_melee(st):
            path, _ = self.h.mover.plan(st, goal, max_steps=2 * p["dist"] + TO_PET_DETOUR_STEPS)
        if not path:
            return None
        steps = len(path) - 1
        need = steps * DIP_TILE_S + VET_CHANNEL_S
        if lasts >= need:
            return None
        self.late_t[p["serial"]] = time.monotonic()
        return f"{steps} steps and the channel take {need:.0f} s, it lasts {lasts:.0f} s at the rate it loses hits"

    def to_pet(self, st, calm: bool = False) -> bool:
        """A pet below --pet-heal-at (CALM_HEAL_AT with no fight on: `calm`) beyond --vet-range: walk into the vet
        supplies' reach of it when nothing is on us,
        no channel runs and supplies are there. With --vet-range SPACING_R + 1 or more (the Healer's Codex "Without
        Borders") to vet_tile (off the tank, out of area hits as far as reach allows, within --vet-range - 1), else (or
        no such tile) to --vet-range - 1 of it, and without the perk next to it (bandaging range is 1 after a step).
        --heal-in-place: a pet below --pet-leave-at is walked to even with something on us (healing it is the leave now)."""
        h, now = self.h, time.monotonic()
        if now < self.vet_busy_until or now - self.walk_pet_t < WALK_TO_PET_S \
                or not healing.in_pack(st["world"], h.me(st), VET_SUPPLIES_GRAPHIC):
            return False
        zone, dz, cz = self.charge_zone(st), self.dip_zone(st), self.clock_zone(st)
        on_us = self.on_us_for_walk(st)
        busy = bool(on_us)
        # not one in an awake clock hitter's reach (CLOCK_AREA): the channel begun at its beat and the dip heal it there
        need = [p for p in self.pets(st) if p["dist"] > self.a.vet_range and p["dist"] <= combat.VIEW_RANGE
                and not any(cheb((p["x"], p["y"]), c) < r for c, r in cz.items())
                and (p["dead"] or p["frac"] < self.walk_at(st, p, zone, calm, dz) or p["poisoned"])]
        far = [p for p in need if p["dead"] or not busy
               or (self.a.heal_in_place and p["frac"] < self.a.pet_leave_at)]
        if not far:
            if need and self.to_pet_busy != need[0]["serial"]:
                self.to_pet_busy = need[0]["serial"]
                log(f"to a hurt pet: {need[0]['name']} ({need[0]['frac']:.0%}) {need[0]['dist']} off; not with the "
                    f"{aggro.type_key(on_us[0]['name'])} on us ({on_us[0]['how']})")
            return False
        self.to_pet_busy = None
        p = min(far, key=lambda p: p["frac"])
        ahead = TO_PET_AHEAD and not p["dead"] and p["frac"] >= self.heal_at(p, zone, calm, dz)
        me = st["world"]["self"]
        if TO_PET_HURT_HOLD and me.get("hits") is not None and h.frac(me) < self.a.heal_at:
            if self.to_pet_held != p["serial"]:
                self.to_pet_held = p["serial"]
                log(f"to a hurt pet: {p['name']} ({'dead' if p['dead'] else format(p['frac'], '.0%')}) {p['dist']} off; "
                    f"not at {me['hits']}/{me.get('hits_max')} (below --heal-at): us first")
            return False
        self.to_pet_held = None
        self.walk_pet_t = now
        label = "to a hurt pet"
        h.doing("vet", f"Going to {p['name']} ({p['frac']:.0%})", (p["x"], p["y"]))

        def where():
            m = self.h.link.last["world"]["mobiles"].get(f"0x{p['serial']:08X}") or p
            return m["x"], m["y"]
        try:
            # to a live pet: stopping where an idle corpse purger would see us before the pets (shy_first). Sim: the walk
            # in beside the pets fighting a patrolled purger woke the second purger of the pair onto Logan (all 1213 of
            # its damage, the first patrol rule); pull_check's every rule here cost the zone crawl pet deaths (64 vs 48)
            def purger_first(s):
                v = self.view(s)
                return f"a {first[0]['kind']} would see us" if (first := self.shy_first(v, v.pos)) else None
            wb = self.a.vet_range >= SPACING_R + 1
            steps, longest = min(combat.VIEW_RANGE, p["dist"] + SPACING_R), 2 * p["dist"] + TO_PET_DETOUR_STEPS
            to = self.vet_tile(st, [(p["x"], p["y"])], steps) if wb else None
            if wb and to is None and TO_PET_TILE_ROUND:
                steps = longest
                to = self.vet_tile(st, [(p["x"], p["y"])], steps, nearest=True)
            moves = max(combat.VIEW_RANGE, longest) if TO_PET_TILE_ROUND else combat.VIEW_RANGE
            v = self.view(st)
            if (d := self.diver_under(to or (p["x"], p["y"]))) is not None:
                log(f"{label}: {p['name']} ({p['frac']:.0%}): the {d['kind']} that struck us is under at {d['at']}, "
                    f"{cheb(to or (p['x'], p['y']), d['at'])} off there; staying off it")
                return False
            if wb and to is None and self.melee_zone(st):
                # no tile in the supplies' reach of it out of an awake melee monster's keep (MELEE_KEEP): no walk to the
                # pet's side instead. Live 2026-12-12 16:25:12 "to a hurt pet: (7157, 2142), 5 from LayMore", 3 off the
                # greater frenzyfin on her; it turned on Logan when she died a second later
                m = self.melee_on(st, (p["x"], p["y"]))
                log(f"{label}: {p['name']} ({p['frac']:.0%}): no tile in the vet supplies' reach of it "
                    f"{aggro.melee_reach(m['kind']) + MELEE_MARGIN}+ off the awake {m['kind']} 0x{m['serial']:08X} at "
                    f"{m['pos'][:2]} within {steps} steps; staying out of it")
                return False
            shy = self.shy_on_us(st, v)
            if wb and not p["dead"] and p["frac"] >= self.a.pet_leave_at and to is not None \
                    and (pets_side := [m for m in self.shy_awake(v) if m not in shy]) \
                    and self.shot_at(v, pets_side, to):
                kinds = ", ".join(sorted({m["kind"] for m in pets_side}))
                log(f"{label}: {p['name']} ({p['frac']:.0%}) in reach from the {kinds}'s shot, which goes at the pets "
                    f"(below {AT_US_MIN_P:.0%} of its shots at us live): going in")
            held = [m for m in shy if m["kind"] in aggro.SHOOTERS or (TO_PET_HOLDERS and aggro.shot_holds(m["kind"])
                                                                    and p["frac"] >= TO_PET_HOLD_AT)]
            if wb and held and not p["dead"] and p["frac"] >= self.a.pet_leave_at \
                    and (to is None or self.shot_at(v, held, to)):
                # live 2026-10-22 19:39:36-53 (hunt-20261022-191304-536b): GraveRobber fought a patrolled corpse purger;
                # four walks to vet him went into its shot and cover walked out each time (user 2026-10-21: "If the pets
                # are busy fighting something else just stay out of their aggro range")
                kinds = ", ".join(sorted({m["kind"] for m in held}))
                log(f"{label}: {p['name']} ({p['frac']:.0%}) is only in reach from the {kinds}'s shot; staying out of it")
                return False
            going = None
            if wb and (others := [m for m in shy if m not in held]) and not p["dead"] \
                    and (to is None or self.shot_at(v, others, to)):
                # only the disease shooters hold us off (user 2026-11-06: "Yes make that change", the cover's "Everything
                # but purger/blightmare"): live 2026-11-06 (hunt-20261106-221743-9644, -235557-7ed5) "LayMore (44%) is
                # only in reach from the lich magus's shot; staying out of it" held Logan at 100/100 off it 44 -> 20 %,
                # vetted at 8 %, dead; then 89 -> 21 % (lich magus) and 93 -> 27 % (ossuarian slinger) for 2.5-3 min.
                # Logged once the rules below let the walk go (live 2026-11-07 23:32:31-47, hunt-20261107-224027-f81b:
                # "going in" then TO_PET_CASTER_AT's "staying out of it" on the same tick, four times)
                going = ", ".join(sorted({m["kind"] for m in others}))
            there = (to or (p["x"], p["y"]))[:2]
            near = sorted((cheb(m["pos"], there), cheb(m["pos"], v.pos), m["kind"]) for m in v.mobs
                          if m["war"] and (m["caster"] or m["ranged"]) and m["kind"] not in aggro.SHOOTERS
                          and cheb(m["pos"], there) <= shot_r(m)
                          and cheb(m["pos"], there) < cheb(m["pos"], v.pos)
                          and (not shot_sees(v, m, v.pos)
                               or (TO_PET_NO_NEARER and shot_sees(v, m, there)
                                   and self.on_us_at([m], self.pets_war(st), v.pos))))
            if near and not p["dead"] and p["frac"] >= TO_PET_CASTER_AT:
                # live 2026-10-25 00:38:27-45 (hunt-20261024-230728-d7cf): the reposition took Logan out of the sight of an
                # awake master reanimator on the pets, 12 off; this walked him 11 steps to 4 of it (behind a wall by our
                # map) for GirthyEarthy at 92 %, and its and a shadowguard's spells on all of us, sight or not, took him
                # 100 -> 0 in 6 s. From out of an awake caster's or ranged monster's sight, no walk nearer it within its
                # reach (by distance: the area spells needed no sight) for a pet at TO_PET_CASTER_AT or more. The purger
                # and the blightmare have their shot rule above and cover (simulator: with them, 862 of this rule's 1,931
                # holds in 40 runs); the casters made shy on 2026-10-26 (the master reanimator of 00:38 among them) keep it
                d_there, d_here, kind = near[0]
                seen = any(m["kind"] == kind and cheb(m["pos"], v.pos) == d_here and shot_sees(v, m, v.pos) for m in v.mobs)
                log(f"{label}: {p['name']} ({p['frac']:.0%}) is only in reach {d_there} from the awake {kind}, "
                    + (f"{d_here} off it here ({TO_PET_CASTER_AT:.0%} or more); no nearer it" if seen else
                       f"out of its sight {d_here} off here ({TO_PET_CASTER_AT:.0%} or more); staying out of it"))
                return False
            if late := self.pet_too_late(st, p, to):
                self.count("to_pet_late")
                log(f"{label}: {p['name']} ({p['frac']:.0%}): {late}; no walk")
                return False
            if self.spray_wait(st):
                return False              # a wave due beside us: the walk after it (spray_wait)
            field = h.mover.avoid.get("traps") or set()
            if to is None and field and (p["x"], p["y"]) in field:
                # no tile in the supplies' reach of it out of a trap field (vet_tile keeps off one): no walk to its side
                # in it (live 2026-12-18 21:33:03-05 the walk to AlaFlambe on a blood trap took Logan into its reach, a
                # second bleed stack; dead at 21:33:09). A pet's death is acceptable, Logan's is not
                log(f"{label}: {p['name']} ({p['frac']:.0%}) stands in a trap field at {(p['x'], p['y'])}, no tile in "
                    f"the vet supplies' reach of it out of it; staying out of it")
                return False
            if going:
                log(f"{label}: {p['name']} ({p['frac']:.0%}) in reach from the {going}'s shot, not a disease shooter: "
                    f"going in")
            # and a sprayer's wind-up with us in or beside its cone ends the walk: the stand-off or the wait next
            # (simulator 2026-10-28, level 2: walks to a pet down an ocean bedrock's cone took its wave mid-walk)
            # and a closed stealther area (closed_step: the consort's spawn spot with no pet beside it) stops it at its
            # edge, as the approach's: the walk to a hurt pet by the spot went through it 1 off (simulator, the 11:57
            # layout, once the step-in's hold ended with the pets on the soul, 2026-11-15)
            # and a live pet dead on the way ends it (TO_PET_LASTS): live 2026-12-25 02:30:51.7-54 the walk went on 10
            # steps to the ghost of FlUOrencePugh, up to a frenzyfin and a razorfin
            def died(s):
                m = s["world"]["mobiles"].get(f"0x{p['serial']:08X}") or {}
                return f"{p['name']} died" if TO_PET_LASTS and m.get("dead") else None
            stop = self.spray_stop if p["dead"] else (
                lambda s: died(s) or purger_first(s) or self.closed_step(s, label) or self.spray_stop(s))
            if to is not None:
                m = self.melee_on(st, to)
                log(f"{label}: {to[:2]}, {cheb(to, (p['x'], p['y']))} from {p['name']} (--vet-range "
                    f"{self.a.vet_range}), {self.zone_depth(self.area_zone(st), to)} into an area hit's reach"
                    + (f", {cheb(to, m['pos'])} off the awake {m['kind']}" if m is not None else ""))
                with self.around_melee(st):
                    h.mover.walk_to(lambda: to[:2], 0, label, max_moves=moves, stop=stop, max_route=longest)
            else:
                h.mover.walk_to(where, self.a.vet_range - 1 if wb else 1, label, max_moves=moves, stop=stop,
                                max_route=longest)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"walk to {p['name']}: {e}")
        if ahead:
            self.walked_ahead = (p["serial"], time.monotonic() + TO_PET_AHEAD_S)
        return True

    def idle_pet(self, st, mob: dict, now: float) -> str | None:
        """The name of a live pet within PET_REACH of `mob` (the pets' fight) out of war mode for IDLE_PET_S,
        else None. Live 20261015_210709 21:19:51-20:43: AlaFlambe came out of a vampire countess' transfix
        and stood 45 s with war mode off while GraveRobber fought her alone (user: "AF was not fighting
        mobs, GR was fighting alone ... when it came back it didn't resume attacking"). [INFERENCE: a pet on
        guard fights what attacks us or itself, not what fights the other pet; the transfix cleared its target.]"""
        out = None
        for p in self.pets(st):
            s = p["serial"]
            if p["dead"] or p["war"] or cheb((p["x"], p["y"]), (mob["x"], mob["y"])) > PET_REACH:
                self.idle_since.pop(s, None)
                continue
            if now - self.idle_since.setdefault(s, now) >= IDLE_PET_S:
                out = p["name"]
        return out

    def lone_fight(self, st) -> bool:
        """'All Kill' at a monster fighting one live pet alone (user 2026-11-01: "If only one pet is off fighting a mob,
        the runner should go 'All Kill' it rather than stand around indefinitely while GR chips away slowly at a mobs
        health by himself"). The monster: attackable, in war mode, within PET_NEAR of exactly one live pet, that pet or
        it hurt within ENGAGED_S. Every other live pet out of it: not hurt within ENGAGED_S, not within PET_NEAR + 1 of
        a monster in war mode, beyond PET_REACH of it or out of war mode, and within COMMAND_R of us (it hears the
        command). Nothing on us, no 'All Patrol' or 'All Follow Me' running, and all that for LONE_FIGHT_S. Not one an
        ally fights (HuntLoop.ally_fight), nor one another player fights that isn't hitting that pet (P16: theirs, as
        fight); KILL_REPEAT_S and kill_unseen as every 'All Kill'. A speech command: no walk, the area hitters' and
        shooters' reach stays the stand-off's and cover's. The fight is the pets' (fought: its corpse is ours). Live
        2026-11-01 11:53:33-11:55:32 (hunt-20261101-114614-f76c): GraveRobber 2 min alone on a drowned mariner up a slope
        13 off, AlaFlambe on guard beside Logan; the mariner was no target (HuntLoop.pick_target's floor rule: 19 steps
        up, the budget 17) and fight's idle_pet only reads the target and a pet out of war mode within PET_REACH of it."""
        import threats
        h, now = self.h, time.monotonic()
        if now - self.lone_t > LONE_FIGHT_S:
            self.lone_since.clear()       # not looked at meanwhile (a walk, a wait elsewhere): the hold starts over
        self.lone_t = now
        pets = [p for p in self.pets(st) if not p["dead"]]
        if len(pets) < 2 or self.patrol is not None or self.follow_called or now < self.follow_until or h.attackers(st):
            self.lone_since.clear()
            return False
        world = st["world"]
        labels = world.get("labels") or {}

        def hurt(s) -> bool:
            return now - h.hurt_t.get(s, -1e9) <= ENGAGED_S
        war = {}
        for key, mob in world["mobiles"].items():
            s = serial_of(key)
            if s not in self.roster and s not in h.dead and mob.get("x") is not None and not mob.get("pet") \
                    and not mob.get("dead") and mob.get("notoriety") in combat.ATTACKABLE_NOTORIETY \
                    and (mob.get("flags") or 0) & aggro.WAR:
                war[s] = (key, mob)
        found = []
        for s, (key, mob) in war.items():
            at = (mob["x"], mob["y"])
            on = [p for p in pets if cheb((p["x"], p["y"]), at) <= PET_NEAR and (hurt(p["serial"]) or hurt(s))]
            # a ranged fight: the pets' hits on it (pets_hurt) and the one pet it hurts lately within PET_REACH. Live
            # 2026-12-18 21:30:22-21:31:33 (hunt-20261218-212553-f4fb, Time 1) an apostate scout shot Bussin from up to
            # 8 off for over a minute (vet supplies on him every 6-14 s, poisoned), AlaFlambe on guard by Logan: no
            # pet within PET_NEAR of it, no 'All Kill' (user: "It needs to 'All Kill' in this case as only 1 pet is
            # fighting the mob")
            ranged = not on and self.pets_hurt(st, s)
            if ranged:
                on = [p for p in pets if hurt(p["serial"]) and cheb((p["x"], p["y"]), at) <= PET_REACH]
            if len(on) != 1:
                continue
            if any(hurt(p["serial"]) or p["dist"] > COMMAND_R
                   or (not ranged and p["war"] and cheb((p["x"], p["y"]), at) <= PET_REACH)
                   or any(cheb((p["x"], p["y"]), (o["x"], o["y"])) <= PET_NEAR + 1 for _, o in war.values())
                   for p in pets if p is not on[0]):
                continue
            if threats.identify(mob, labels.get(key))[0] == "monster":
                found.append((s, mob, on[0]))
        self.lone_since = {s: self.lone_since.get(s, now) for s, _, _ in found}
        for s, mob, lone in found:
            if now - self.lone_since[s] < LONE_FIGHT_S or now - self.kill_t.get(s, -1e9) < KILL_REPEAT_S \
                    or self.kill_unseen(st, s, now) or h.live_target(st, s)[0] is None \
                    or h.ally_fight(st, mob, s) is not None \
                    or (self.elsewhere(st, mob, s) is not None and not hurt(lone["serial"])):
                continue
            self.fought[s] = (mob, now)
            self.count("lone_kills")
            log(f"{lone['name']} fights the {type_key(mob.get('name')) or 'monster'} 0x{s:08X} alone ({lone['dist']} tiles "
                f"off): 'All Kill' at it")
            self.all_kill(s)
            return True
        return False

    def alone_kill(self, st) -> bool:
        """Below --heal-at, 'All Kill' at a monster swinging on us (HuntLoop.attackers within its melee reach) that the
        pets aren't on, the nearest first: no live pet within ALONE_R of it, and not `engaged` (hurt lately, a pet
        within PET_REACH) unless our own swing is at it (own_swing_at: then its numbers may be ours; live 2026-12-14
        13:18:24-32 Logan's own swings' numbers on a broodguard made it `engaged` and kept fight's 'All Kill' off it); a
        live pet within
        COMMAND_R of us in sight of it (aggro.View.sees within PET_REACH: the casters cast from where they stand;
        simulator, the Ossuary's level 2: 'All Kill' at a nightmare out of their sight 4 off left both on it, casting
        at nothing, for 3 minutes). Not while the pets are called to us ('All Follow Me': a leave, a flight), nor at
        one an 'All Kill' went at within KILL_REPEAT_S or that can't be seen (kill_unseen). Above --heal-at the vet
        supplies on us aren't due and fight's rules have their tick (simulator, the Ossuary's level 2, 32 runs: ungated
        it sent 29 and damage on Logan went 330 -> 406 an hour, gated 2 and 349). True when it went."""
        import threats
        h, now = self.h, time.monotonic()
        pets = [p for p in self.pets(st) if not p["dead"]]
        me = st["world"]["self"]
        if self.follow_called or not any(p["dist"] <= COMMAND_R for p in pets) \
                or me.get("hits") is None or h.frac(me) >= h.heal_at_now():
            return False
        world = st["world"]
        labels = world.get("labels") or {}
        v = None
        for a in h.attackers(st):
            m = world["mobiles"].get(a["serial"])
            s = serial_of(a["serial"])
            if a["dist"] > a["reach"] or m is None or m.get("x") is None \
                    or threats.identify(m, labels.get(a["serial"]))[0] != "monster":
                continue
            near = min(cheb((p["x"], p["y"]), (m["x"], m["y"])) for p in pets)
            ours = self.own_swing_at(st, s)
            if near <= ALONE_R or (self.engaged(st, s) and not ours) \
                    or now - self.kill_t.get(s, -1e9) < KILL_REPEAT_S or self.kill_unseen(st, s, now) \
                    or h.live_target(st, s)[0] is None:
                continue
            v = v or self.view(st)
            at = {"pos": (m["x"], m["y"], m.get("z") or 0)}
            if not any(p["dist"] <= COMMAND_R and v.sees(at, (p["x"], p["y"]) if p.get("z") is None
                                                         else (p["x"], p["y"], p["z"]), PET_REACH) for p in pets):
                continue
            self.fought[s] = (m, now)
            self.count("alone_kills")
            log(f"alone with {a['name'] or 'a monster'} 0x{s:08X}: it swings on us from {a['dist']}, the nearest pet "
                f"{near} off it" + (", the numbers on it ours (our own swings at it)" if ours else "")
                + ": 'All Kill' at it")
            self.all_kill(s)
            return True
        return False

    def own_swing_at(self, st, serial: int) -> bool:
        """Our latest swing (S2C 0x2F with us the attacker) is at `serial`, within loop_hunt.SWING_RECENT_S: the server's
        own (the runner sends no attack with --pets; live 2026-12-14 13:18:23.90-31.26 at a broodguard 2 off, every
        2.45 s), and the numbers on it since may be ours."""
        from loop_hunt import SWING_RECENT_S
        me = self.h.me(st)
        for att, sw in (st["world"].get("swings") or {}).items():
            if serial_of(att) == me:
                return serial_of(sw.get("defender") or 0) == serial \
                    and time.time() - (sw.get("t") or 0) <= SWING_RECENT_S
        return False

    def pet_look(self, st):
        """Each live pet's last step and its last one nearer us, both by where we stand now (PET_LAG_LOOK); one not seen
        stepping yet isn't coming. Called at every look of a patrol (HuntLoop.pets_lagging)."""
        now, pos, was = time.monotonic(), tuple(self.h.pos(st)[:2]), self.pet_moves
        self.pet_moves = {}
        for p in self.pets(st):
            if p["dead"]:
                continue
            at, old = (p["x"], p["y"]), was.get(p["serial"])
            if old is None:
                old = (at, now, -1e9)
            elif old[0] != at:
                old = (at, now, now if cheb(at, pos) < cheb(old[0], pos) else old[2])
            self.pet_moves[p["serial"]] = old

    def pet_waiting(self) -> bool:
        """rejoin waits where we stand for a pet on its way (PET_LAG_LOOK)."""
        return self.pet_wait is not None and time.monotonic() - self.pet_wait[3] <= 1.0

    def pet_coming(self, st, serial: int, dist: int) -> bool:
        """rejoin's wait (PET_LAG_LOOK): the pet stepped nearer us within PET_WAIT_S and has come nearer than its least
        distance of this wait within PET_WAIT_S; nothing on us, no monster in war mode within PET_WAIT_CLEAR_R."""
        now, look = time.monotonic(), self.pet_moves.get(serial)
        w = self.pet_wait if self.pet_waiting() and self.pet_wait[0] == serial else None
        self.pet_wait = None
        if look is None or now - look[2] > PET_WAIT_S or self.h.attackers(st):
            return False
        v = self.view(st)
        if any(m["war"] and cheb(m["pos"], v.pos) <= PET_WAIT_CLEAR_R for m in v.mobs):
            return False
        if w is None or dist < w[1]:
            w = (serial, dist, now, now)
        elif now - w[2] > PET_WAIT_S:
            return False
        self.pet_wait = (*w[:3], now)
        return True

    def stuck_wait(self, st) -> str | None:
        """Why the patrol waits after rejoin's 'All Follow Me' at a pet we walked back to: it stands there still, up to
        STUCK_FOLLOW_S (PET_LAG_LOOK); else None."""
        if self.pet_stuck is None:
            return None
        serial, name, at = self.pet_stuck
        if self.follow_called and time.monotonic() < self.follow_until \
                and any(p["serial"] == serial and not p["dead"] and (p["x"], p["y"]) == at for p in self.pets(st)):
            return f"{name} called off {at}, not moving yet"
        self.pet_stuck = None
        return None

    def rejoin(self, st, only=None, stop=None) -> bool:
        """Back to within --vet-range - 1 of the nearest live pet (of the serials `only` when given), in view or where it
        was last seen alive (a fight 20 tiles off), unless a leave rule fires on the way (`stop` instead when given):
        after a leave called off on the way out
        (HuntLoop.leave_called_off), or a monster on us with no pet near (fight). Live 20261015_171928
        19:49:55-50:16: called off at the gate with the pets out of view in the apparition fight, Logan stood
        there 20 s while a banshee 5 tiles off took him 100 -> 8.
        A pet in view within COMMAND_R on the tile it stood on at the last walk back (STUCK_REJOIN_S) with no fight of
        ours (HuntLoop.pets_busy) stands locked on one it can't reach: 'All Follow Me' instead, no walk back for
        STUCK_FOLLOW_S while they come, then 'All Guard Me' (care). Live 2026-10-24 21:40:56-21:41:30
        (hunt-20261024-211218-bab0): after 'All Kill' at a reanimated daemon on another player's beetle and its drop,
        the three pets stood in war mode 9-10 off it with no attack of their own until it died; the patrol stopped
        (GirthyEarthy at 9), the reposition out of its reach and the walk back went round seven times.
        One coming to us is waited for where we stand (pet_coming), one beyond COMMAND_R that hasn't moved while we left
        it is walked back to once and called with 'All Follow Me' on arrival (PET_LAG_LOOK).
        A route longer than twice the distance + TO_PET_DETOUR_STEPS is not walked (live 2026-10-31 19:14:53,
        hunt-20261031-184304-5745: a 156-step walk round a zoa's reach led away from the pets): 'All Follow Me' instead,
        as for a stuck pet, and `rejoin_why` says why (HuntLoop.gather_pets: the leave without that pet)."""
        self.rejoin_why = None
        h = self.h
        now = time.monotonic()
        if now < self.follow_until:
            return False                  # 'All Follow Me' said: they come
        pos = h.pos(st)
        seen = {p["serial"]: p for p in self.pets(st)}
        spots = []
        for s, name in self.roster.items():
            if only is not None and s not in only:
                continue
            p = seen.get(s)
            if p is not None:
                if not p["dead"]:
                    spots.append((p["dist"], s, name, (p["x"], p["y"])))
            elif s in self.seen_at and s not in self.dead_since:
                spots.append((cheb(pos, self.seen_at[s]), s, name, self.seen_at[s]))
        if not spots:
            return False
        dist, serial, name, at = min(spots)
        r = max(SPACING_R, self.a.vet_range - 1)
        if dist <= r:
            return False
        if serial in seen and dist <= self.a.vet_range + COVER_STILL_X and (still := self.still_cover(st)) \
                and not self.shot_at(v := self.view(st), still, v.pos):
            return False                  # out of a still area hitter's sight, the pets well (COVER_STILL_X)
        due = self.rejoin_landing(st, pos, at) if REJOIN_MARK else None
        if due is not None:
            self.rejoin_at = {}           # a pet standing through the wait isn't stuck, nor by a walk back cut short for it
            if self.mark_held != due:
                self.mark_held = due
                self.count("rejoin_mark_holds")
                log(f"back to {name} at {at} ({dist} tiles): held on {tuple(pos[:2])}, a hit is about to land on "
                    f"{due[0]}, {due[1]}+ off it is clear")
            h.doing("hold", f"Waiting for the hit on {due[0][0]},{due[0][1]} before going back to {name}", tuple(pos[:2]))
            time.sleep(0.2)
            return True
        self.mark_held = None
        stood = self.rejoin_at.get(serial)
        self.rejoin_at = {s: ((p["x"], p["y"]), now) for s, p in seen.items() if not p["dead"]}
        if serial in seen and dist <= COMMAND_R and stood is not None and stood[0] == at \
                and now - stood[1] <= STUCK_REJOIN_S and h.pets_busy(st) is None:
            self.count("stuck_follows")
            log(f"{name} at {at} ({dist} tiles) stands where it stood at our walk back {now - stood[1]:.0f} s ago, "
                f"no fight of ours there: 'All Follow Me' instead of another walk back")
            h.doing("pets", f"Calling {name} off where it stands")
            self.say("all follow me")
            self.follow_until, self.follow_called = now + STUCK_FOLLOW_S, True
            return True
        stands = False
        if PET_LAG_LOOK and self.on_event() and only is None and stop is None and serial in seen:
            waited = self.pet_waiting()
            self.pet_look(st)
            if self.pet_coming(st, serial, dist):
                if not waited:
                    self.count("rejoin_waits")
                    log(f"{name} at {at} ({dist} tiles) is on its way: waiting for it here")
                self.rejoin_at = {}       # no walk back made
                h.doing("hold", f"Waiting for {name}, on its way", tuple(pos[:2]))
                time.sleep(0.2)
                return True
            stands = dist > COMMAND_R and now - self.pet_moves[serial][1] >= PET_STAND_S
        shot = self.rejoin_shot(st, seen[serial], dist, r) if REJOIN_SHOT and serial in seen else None
        if shot is None or shot[0] is not None:
            self.shot_hold = None
        else:
            held = self.shot_hold[1] if self.shot_hold is not None and self.shot_hold[0] == shot[1] else now
            where_shot = f"the way runs through the {shot[1]}'s shot" if shot[3] else f"it stands in the {shot[1]}'s shot"
            if only is not None or ((shot[3] or now - held >= REJOIN_SHOT_HOLD_S) and h.pets_busy(st) is None):
                self.shot_hold = None
                self.count("rejoin_shot_follows")
                log(f"back to {name} at {at} ({dist} tiles): {where_shot}, no tile within {r} "
                    f"of it out of that shot and the area hits; 'All Follow Me' instead"
                    + (" (leaving)" if only is not None else f" (held {now - held:.0f} s, no fight of theirs)"))
                h.doing("pets", f"Calling {name} out of the {shot[1]}'s shot")
                self.say("all follow me")
                self.follow_until, self.follow_called = now + STUCK_FOLLOW_S, True
                return True
            if self.shot_hold is None:
                self.count("rejoin_shot_holds")
                log(f"back to {name} at {at} ({dist} tiles): {where_shot}, no tile within {r} "
                    f"of it out of that shot and the area hits; holding out of it")
            self.shot_hold = (shot[1], held)
            h.doing("hold", f"Out of the {shot[1]}'s shot, {name} in it", tuple(pos[:2]))
            return False
        way = self.rejoin_spray(st, pos, at, dist, r) if REJOIN_SPRAY and serial in seen else None
        if way is not None and way[0] == "hold":
            if self.spray_held != way[3]:
                self.spray_held = way[3]
                self.count("rejoin_spray_holds")
                log(f"back to {name} at {at} ({dist} tiles): held on {tuple(pos[:2])}, every way within "
                    f"{2 * dist + REJOIN_DETOUR_STEPS} steps runs into the {way[1]}'s line ({way[2]})")
            h.doing("hold", f"Holding off the {way[1]}'s line before going back to {name}", tuple(pos[:2]))
            time.sleep(0.2)
            return True
        self.spray_held = None
        self.count("rejoins")
        label = "back to the pets"
        h.doing("vet", f"Back to {name}", at)
        # with an area hit's reach round the pets (area_zone: an awake zoa's round the pet it targets) or an awake melee
        # monster's keep: to the vet tile out of them (vet_tile), the route round them. Live 2026-12-12 19:48:30-34
        # (hunt-20261212-192913-259c) the walk back ended at (6850, 2029), in the astral zoa's reach round the pets
        # ("keeping 4+ off the pets within 11 of it"), 87 -> 27 by 19:48:39
        zone = merge_zones(self.area_zone(st), self.melee_zone(st)) if serial in seen else {}
        to = self.vet_tile(st, [at], min(combat.VIEW_RANGE, dist + SPACING_R)) \
            if REJOIN_CLEAR and zone and self.a.vet_range >= SPACING_R + 1 and shot is None else None
        if to is not None and self.zone_depth(zone, to):
            to = None
        round_ = None
        if shot is not None:
            to = shot[0]
            self.count("rejoin_shot_tiles")
        elif to is None and way is not None:
            to, round_ = way[1], way[2]
            self.count("rejoin_spray_rounds")
        log(f"back to {name} at {at} ({dist} tiles{'' if serial in seen else ', last seen there'})"
            + (f"; to {to[:2]}, out of the {shot[1]}'s shot" if shot is not None
               else f"; to {to[:2]}, round the {' and '.join(round_)}'s line" if round_ is not None
               else f"; to {to[:2]}, out of the area hits' reach" if to is not None else ""))

        def where():
            m = h.link.last["world"]["mobiles"].get(f"0x{serial:08X}")
            return (m["x"], m["y"]) if m is not None and m.get("x") is not None else at
        # a pet on another level (under a bridge, the bridge's deck over it): a walk ending within r of its x, y can end
        # up there, over it, where it never comes (live 2026-12-20 22:01:48-59, hunt-20261220-215926-76a0: the pets at
        # (6749, 181) z 1 under the workshop bridge, the walk back ended at (6745, 179) z 46 three times, the patrol off
        # again each time; user: "the runner lost the pets off a bridge"): to the pet's own tile, the route down to it
        pz, mz = (seen[serial].get("z") if serial in seen else None), (pos[2] if len(pos) > 2 else None)
        z_ok = None
        if to is None and pz is not None and mz is not None and abs(pz - mz) > REJOIN_LEVEL_DZ:
            z_ok = (lambda z, pz=pz: abs(z - pz) <= REJOIN_LEVEL_DZ)
            log(f"back to {name}: it stands {abs(pz - mz)} below or above us (z {pz} to our {mz}); the walk ends on "
                f"its level")
        halt = stop or (lambda s: (why := h.leave_reason(s)) and why[0])
        under = {t for t, keep in self.landing_zone(st).items() if cheb(t, pos) < keep}    # on us already: walked out of

        def landing_stop(s):
            if why := halt(s):
                return why
            hit = self.rejoin_landing(s, h.pos(s), where(), under) if REJOIN_MARK else None
            return None if hit is None else f"a hit is about to land on {hit[0]} on the way"
        if shot is not None and REJOIN_WAY:
            h.mover.avoid["rejoin_shot"] = shot[2]
        try:
            with self.around_areas(st, melee=True) if to is not None else contextlib.nullcontext():
                cut = h.mover.walk_to((lambda: to[:2]) if to is not None else where, 0 if to is not None else r, label,
                                      max_moves=3 * combat.VIEW_RANGE, urgent=True, mobile_wait=0, z_ok=z_ok,
                                      stop=landing_stop, max_route=2 * dist + REJOIN_DETOUR_STEPS)
            if stands and cut is None:
                st = h.link.last
                if any(p["serial"] == serial and not p["dead"] and (p["x"], p["y"]) == at and p["dist"] <= COMMAND_R
                       for p in self.pets(st)) and h.pets_busy(st) is None and not h.attackers(st):
                    self.count("stuck_follows")
                    log(f"{name} still stands on {at}, no fight of ours there: 'All Follow Me' before the patrol goes on")
                    h.doing("pets", f"Calling {name} off where it stands")
                    self.say("all follow me")
                    self.follow_until, self.follow_called = time.monotonic() + STUCK_FOLLOW_S, True
                    self.pet_stuck = (serial, name, at)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"back to the pets: {e}")
            if "detour" in str(e):
                self.rejoin_why = f"no way back to {name} at {at} within {2 * dist + REJOIN_DETOUR_STEPS} steps"
                log(f"{name}: no walk round to it; 'All Follow Me' instead")
                self.say("all follow me")
                self.follow_until, self.follow_called = time.monotonic() + STUCK_FOLLOW_S, True
        finally:
            h.mover.avoid.pop("rejoin_shot", None)
        return True

    def rejoin_landing(self, st, pos, at, under=None) -> tuple | None:
        """REJOIN_MARK: (tile, tiles to keep from it) of a hit due within seconds (landing_zone) that covers the pet's tile
        `at` or the straight way there from `pos`, else None. `under` None: before the walk, None too with us in one
        already (the stand-off's to step out of); else on the walk, those tiles left out."""
        zone = {t: keep for t, keep in self.landing_zone(st).items() if not under or t not in under}
        if not zone or (under is None and self.zone_depth(zone, pos)):
            return None
        t, end = tuple(pos[:2]), tuple(at[:2])
        way = [t]
        while t != end:
            t = nav.step(t, nav.facing(t, end))    # not nav.direction: the pet is steps away
            way.append(t)
        return next(((c, keep) for c, keep in zone.items() if any(cheb(c, t) < keep for t in way)), None)

    def rejoin_shot(self, st, pet: dict, dist: int, r: int):
        """REJOIN_SHOT: rejoin's walk to `pet` (a pets() entry `dist` off; the walk ends within `r` of it) from out of
        the shot of an awake shy monster ours to keep out of (shy_threats, every: a caster or shooter in war mode, not on
        another player) whose shot reaches the pet's tile (shot_sees), or with REJOIN_WAY only a tile of the walk there.
        -> None: the walk as before (no such monster, we
        stand in its shot already, or a live pet is below
        --pet-leave-at: the shortest walk); (tile, kinds, the shot's tiles met, only on the way): the tile within `r` of
        the pet reached by tiles out of every
        such shot and fire (tiles_within within dist + SPACING_R steps), clear of every area hit's reach (area_zone) and
        awake melee monster's keep, the fewest idle eyes (stand_score), the fewest steps; its tile None: no such."""
        if any(not p["dead"] and p["frac"] < self.a.pet_leave_at for p in self.pets(st)):
            return None
        v = self.view(st)
        if v.walk is None:
            return None
        shy = self.shy_threats(st, v, every=True)
        at = (pet["x"], pet["y"]) if pet.get("z") is None else (pet["x"], pet["y"], pet["z"])
        reach = [m for m in shy if shot_sees(v, m, at)]
        if not shy or self.shot_at(v, shy, v.pos):
            return None
        on_way = not reach and REJOIN_WAY
        if on_way:
            path, _ = self.h.mover.plan(st, nav.within(at[:2], r), mobiles=False, max_steps=2 * dist + REJOIN_DETOUR_STEPS)
            reach = [m for m in shy if any(shot_sees(v, m, t) for t in (path or ())[1:])]
        if not reach:
            return None
        kinds = ", ".join(sorted({m["kind"] for m in reach}))
        fire, zone, mclear = self.fire_tiles(st), self.area_zone(st), ClearOf(self.melee_zone(st))
        cut = set()                       # the shot's edge met on the search: what the walk's routes keep out of

        def clear(n) -> bool:
            if self.shot_at(v, shy, n):
                cut.add(n[:2])
                return False
            return n[:2] not in fire
        tiles = self.tiles_within(v, min(combat.VIEW_RANGE, dist + SPACING_R), through=clear)
        best, best_c = None, None
        for t, k in tiles.items():
            if k == 0 or cheb(t, at) > r or not mclear(t) or self.zone_depth(zone, t):
                continue
            c = (round(v.stand_score(t)), k)
            if best_c is None or c < best_c:
                best, best_c = t, c
        return best, kinds, cut, on_way

    # ------------------------------------------------------------ the fight
    def fight(self, serial: int):
        """One round against `serial` (module docstring): approach and wait while the pets haven't
        engaged it (meanwhile a bard skill at another monster the pets fight: bard_others); "All Kill" at a mob on us
        they leave alone; else the bard skills at it (bard)."""
        h, now = self.h, time.monotonic()
        st = h.state()
        mob, why = h.live_target(st, serial)
        if mob is None:
            return
        name = mob.get("name") or f"0x{serial:08X}"
        if h.engaged != serial:
            h.engage(st, serial, mob)
            log(f"target {name} 0x{serial:08X} at {cheb(h.pos(st), (mob['x'], mob['y']))} tiles")
        h.engaged_mob = mob
        on_us = serial in {serial_of(a["serial"]) for a in h.attackers(st)}
        if on_us:
            self.attack_t.setdefault(serial, now)
        else:
            self.attack_t.pop(serial, None)
        hurt = h.hurt_t.get(serial, -1e9)
        # a target hitting a pet is a fight as one hitting us: live 2026-11-24 14:22:17-32 (hunt-20261124-135129-ffbb) a
        # frenzyfin hit AlaFlambe from 1 tile for 15 s, the pets on another, and was dropped as "neither fighting the
        # pets nor us"
        on_pets = serial in self.pet_attackers(st)
        if on_pets and not on_us:
            self.pet_attack_t.setdefault(serial, now)
        else:
            self.pet_attack_t.pop(serial, None)
        h.progress_t = max(h.progress_t, hurt, now if on_us or (on_pets and PET_HIT_KILL) else 0.0)
        if now - h.progress_t > PIN_S:
            log(f"dropping {name} 0x{serial:08X}: neither fighting the pets nor us for {PIN_S:.0f} s; "
                f"skipping it for {SKIP_S:.0f} s")
            h.skip[serial] = now + SKIP_S
            h.disengage("dropped")
            return
        engaged = self.engaged(st, serial)
        if engaged or on_us:
            self.fought[serial] = (mob, now)
        if STRIKE_KILL and getattr(self.a, "winterlands", None) and (engaged or on_pets) and self.kill_order != serial \
                and self.their_strike(st, serial) and now - self.kill_t.get(serial, -1e9) >= KILL_REPEAT_S \
                and not self.kill_unseen(st, serial, now):
            log(f"{name} 0x{serial:08X} fights the pets on guard by us and its hit on everyone near it reaches us: 'All "
                f"Kill' at it, then off it")
            self.count("strike_kills")
            self.guard_needed = False         # a guard owed from the last kill would call them back; due again after it
            self.all_kill(serial)
            return
        if engaged and (idle := self.idle_pet(st, mob, now)) \
                and now - self.kill_t.get(serial, -1e9) >= KILL_REPEAT_S and not self.kill_unseen(st, serial, now):
            log(f"{idle} stands idle beside the fight with {name}: 'All Kill' at it")
            self.all_kill(serial)
            return
        if on_us and not engaged and self.kill_idle(st, mob, serial):
            log(f"{name} 0x{serial:08X} is on us and the pets stand idle beside us since the last 'All Kill': "
                f"'All Guard Me'")
            self.guard_t = -1e9               # an 'All Kill' went out after the last one: no repeat gap
            self.guard()
            return
        shy_on = on_us and aggro.shy(type_key(mob.get("name")))
        if on_us and not engaged and not shy_on \
                and not any(not p["dead"] and p["dist"] <= self.a.vet_range + 2 for p in self.pets(st)) \
                and self.rejoin(st):
            return                        # nothing between it and us here: to the pets (rejoin)
        # a corpse purger or blightmare on us (aggro.shy) gets "All Kill" at once and no walk back to the pets through
        # its shot (cover takes us out of it; simulator seed 2072: a 12-step rejoin under a purger, 100 -> 33): it shoots
        # from where it stands and its diseases stack, so 4 s more of it is 40-60 hits; its aggro is on us already (user
        # 2026-10-21: "If you 'All Kill' on a mob that isn't already aggro'd on something else ... it will aggro on us")
        # One on us while the pets fight another (HuntLoop.pick_target, loop_hunt.LOOSE_R) after KILL_AFTER_BUSY_S:
        # guarding, they don't turn from their fight to it, and a fin chews through us in 8-10 s
        busy = on_us and not engaged and any(s != serial and self.engaged(st, s) for s in self.pet_attackers(st))
        wait = 0.0 if shy_on else KILL_AFTER_BUSY_S if busy else KILL_AFTER_S
        if on_us and not engaged and now - self.attack_t[serial] >= wait \
                and now - self.kill_t.get(serial, -1e9) >= KILL_REPEAT_S \
                and not self.kill_unseen(st, serial, now):
            self.all_kill(serial)
            return
        if PET_HIT_KILL and on_pets and not on_us and not engaged \
                and now - self.pet_attack_t[serial] >= KILL_AFTER_S \
                and now - self.kill_t.get(serial, -1e9) >= KILL_REPEAT_S and not self.kill_unseen(st, serial, now):
            # on a pet that the pets don't fight back (guarding, on another): sent at it as at one on us (live 14:22:17-32
            # above: 15 s with no 'All Kill' at a frenzyfin hitting AlaFlambe 80 -> 27 %, then dropped; she died to it and
            # the zoa 10 s later)
            log(f"{name} 0x{serial:08X} hits a pet the pets leave alone: 'All Kill' at it")
            self.all_kill(serial)
            return
        if not on_us and not on_pets and not getattr(h.args, "winterlands", None) \
                and (who := self.elsewhere(st, mob, serial)) is not None \
                and not any(p["war"] and not p["dead"] and cheb((p["x"], p["y"]), (mob["x"], mob["y"])) <= ELSEWHERE_R
                            for p in self.pets(st)):
            # --winterlands: kills are scored, not looted, and only allies' fights are theirs (user 2026-12-18: "for
            # this event we should only not attack mobs our allies (green players) are already attacking, all others
            # are fair game"; HuntLoop.ally_fight keeps those out of pick_target)
            # already fighting someone else, on neither us nor the pets, and our pets not beside it: their fight and
            # their kill (playbook P16, user 2026-12-15: "Other players' fights are theirs ... Don't take their kills"),
            # passed over. Until 2026-12-17 the pets were sent at it at 96 %+ of its hits (user 2026-11-05) and walked
            # round to see it: live 2026-12-16 22:03:55 (hunt-20261216-213850-725a, the Seer) "a barbed prowler
            # 0x001ACB3B is fighting Lord WillowH: 'All Kill' at it". The pets' war flag alone isn't a fight: guarding,
            # they keep it between fights (live 2026-10-19 10:10:57-10:11:28).
            log(f"passing over {name} 0x{serial:08X}: {who} is fighting it at {h.frac(mob):.0%}, its fight and loot are "
                f"theirs; skipping it for {SKIP_S:.0f} s")
            h.skip[serial] = now + SKIP_S
            h.disengage("dropped")
            return
        # one in war mode this near is on its way to us, not a fresh fight: held back too, it had Logan at 35 with the pets on
        # guard (live 2026-12-23 14:19:51, hunt-20261223-140109-e67f finding 3: a snow serpent 3 off, "hurt (35/100) with no
        # heal potion ready")
        # (an awake black ice further off too, in its cone's reach: 32 simulated runs, 2 -> 5 with a death, not kept)
        closing = bool((mob.get("flags") or 0) & aggro.WAR) and self.elsewhere(st, mob, serial) is None \
            and cheb(h.pos(st), (mob["x"], mob["y"])) <= WL_INCOMING_R
        if not on_us and not on_pets and not engaged and not closing and getattr(h.args, "winterlands", None) \
                and (unsafe := self.approach_unsafe(st)) is not None:
            # no fresh fight while a bleed would take us under APPROACH_FLOOR or we're hurt with no potion ready (P1):
            # live 2026-12-22 17:37:08 (hunt-20261222-171559-6994) a gift trap's bleed running, 'All Kill' at a snow
            # serpent 12 off pulled it and a wintergrip, a shardling and an outrider with it; dips through their reach on
            # the bleed, 44 -> 100 -> 36 -> 0 with the potion down at 17:37:52
            if self.pull_held != unsafe.split(",")[0]:
                self.pull_held = unsafe.split(",")[0]
                log(f"no 'All Kill' at {name} 0x{serial:08X}: {unsafe}; the pets on guard till it is over")
            if self.kill_idle(st, mob, serial):
                self.guard_t = -1e9           # the last 'All Kill' ended their guarding
                self.guard()
            return
        self.pull_held = None
        if not on_us and not on_pets and not engaged and getattr(h.args, "winterlands", None) \
                and not self.heard(st) and self.rejoin(st):
            self.count("wl_unheard_rejoins")
            return                        # no order reaches them from here: no pull, no walk toward it alone
        if not on_us and not on_pets and not engaged and getattr(h.args, "winterlands", None) \
                and cheb(h.pos(st), (mob["x"], mob["y"])) <= self.kill_r(mob) and self.seen(st, serial) \
                and self.wl_kill_due(st, serial, mob, now) and not self.kill_unseen(st, serial, now):
            if self.shy_back(st, serial, now):
                return
            # --winterlands (user 2026-12-19: "Play more aggressively we gotta go fast"): the pets are sent at the
            # target at once, idle, awake or busy with another player, rather than waiting on guard for it to come on
            # (the runner's first session waited 27 s for a mirror ice that never came and scored half the user's
            # points a second); everything we carry is blessed there
            if self.ice_near(st, serial):
                st = h.link.state()
                if (mob := st["world"]["mobiles"].get(f"0x{serial:08X}") or {}).get("x") is None or serial in h.dead:
                    return                # gone from view on the way
            who = self.elsewhere(st, mob, serial)
            log(f"'All Kill' at {name} 0x{serial:08X} {cheb(h.pos(st), (mob['x'], mob['y']))} tiles off"
                + (f", fighting {who}" if who else "") + " (Winterlands: no waiting for it)")
            self.all_kill(serial)
            if SHY_ORDER and self.kill_order == serial and aggro.shy(type_key(mob.get("name"))):
                # a guard owed from the last kill, said a second after the order, called the pets back off it and the target
                # was passed over ("it can't see us from 14 tiles"; simulator 2026-12-26, seed 47); due again after it
                self.guard_needed = False
            return
        if not engaged:
            if SHY_ORDER and not on_us and self.kill_wait(serial, mob):
                return self.kill_waits(st, serial, mob, name, now)    # still idle, the pets on their way: no step off it
            if not on_us and self.back_off(st):
                return                    # a purger would see us before the pets: back behind them first
            if not on_us and self.front(st):
                return                    # one that comes on would take us first: in and back behind the pets
            shy_idle = aggro.shy(type_key(mob.get("name"))) and not (mob.get("flags") or 0) & aggro.WAR
            # nor while the pets fight (HuntLoop.pets_busy): live 2026-12-12 19:48:16 (hunt-20261212-192913-259c, Tidal
            # Tomb level 2) after 'All Patrol' at an astral zoa the pets fought a biolumen shellpod 5 off it; the zoa,
            # unhurt, wasn't `engaged` and "toward a target: route 57 steps" took Logan 12 off them past an idle
            # lighthouse shellpod and combustive zoa, 87 -> 27
            # nor toward one awake and coming at us (coming): it walks into the pets on guard here (the wait below)
            if not on_us and getattr(h.args, "winterlands", None) and type_key(mob.get("name")) in SPRAY_ORDER \
                    and cheb(h.pos(st), (mob["x"], mob["y"])) <= WL_KILL_R and self.seen(st, serial):
                # the pets sent at it from here: never up to it ourselves (SPRAY_ORDER)
                if self.bard_others(st, serial, now):
                    return
                h.doing("wait", f"The pets go for {name}; keeping out of its cone", (mob["x"], mob["y"]), serial)
                time.sleep(0.4)
                return
            if not on_us and self.kill_wait(serial, mob):
                return self.kill_waits(st, serial, mob, name, now)
            if not on_us and not shy_idle and cheb(h.pos(st), (mob["x"], mob["y"])) > APPROACH_R \
                    and not self.hold_reason(st) and not (not on_pets and self.coming(st, serial, mob)):
                if PETS_BUSY_HOLD and (busy := h.pets_busy(st)) is not None:
                    # held here with them (not passed over: the walk back to the spot then went into an idle
                    # grouper's sight, test_sim test_duck); a skill at what they fight meanwhile
                    if self.bard_others(st, serial, now):
                        return
                    h.doing("wait", f"{busy}; holding before going toward {name}", (mob["x"], mob["y"]), serial)
                    time.sleep(0.4)
                    return
                if self.provoke_early(st, serial, mob, now):
                    return                # the target onto its neighbour before the walk toward it
                self.approach(serial, mob)    # never toward an idle purger: it shoots from 12, it doesn't come on
                return
            if not on_us and shy_idle and self.step_in(st, serial):
                return                    # walked up into its sight and back behind the pets (step_in_watch holds)
            if not on_us and shy_idle and self.patrol_pull(st, serial):
                return                    # the pets sent to wake it ("All Patrol"); patrol_watch calls them back
            if not on_us and self.unseen(st, serial):
                log(f"passing over {name} 0x{serial:08X}: it can't see us from "
                    f"{cheb(h.pos(st), (mob['x'], mob['y']))} tiles; skipping it for {SKIP_S:.0f} s")
                h.skip[serial] = now + SKIP_S
                h.disengage("dropped")
                return
            if not on_us and self.hold_reason(st) and self.pull_spot(st):
                return                    # where it comes to the pets, out of the others' sight (sim fight1949)
            if not on_us and self.provoke_early(st, serial, mob, now):
                return                    # the target onto its neighbour while it comes on
            if self.bard_others(st, serial, now):
                return                    # the pets already fight others: a skill at one of them meanwhile
            h.doing("wait", f"Pets on guard; waiting for {name} to come on", (mob["x"], mob["y"]), serial)
            time.sleep(0.4)
            return
        if (on_us or self.pets_hurt(st, serial)) and self.bard(st, serial, mob):
            return
        h.doing("fight", f"The pets are fighting {name}", (mob["x"], mob["y"]), serial)
        time.sleep(0.4)

    def unseen(self, st, serial: int) -> bool:
        """`serial` is idle and wouldn't see us here within APPROACH_R, a Wall-flagged static blocking too
        (aggro.View.sees strict, as the hold): fight passes it over. Live 20261017_181210: three targets dropped
        after 15 s of "waiting for ... to come on" 6 tiles off, idle, out of sight even by the server's rule (a
        shade wolf 18:17:02, a vampire bat 18:19:44, a tormented soul 18:24:48; user: "waiting for <mob> to come
        on when the mob can't see Logan through walls"). Walking on into its sight cost the simulator more
        deaths (docs/NOTES.md "Targets behind walls")."""
        v = self.view(st)
        m = next((m for m in v.mobs if m["serial"] == serial), None)
        return m is not None and not m["war"] and not v.sees(m, v.pos, APPROACH_R, strict=True)

    def approach(self, serial: int, mob: dict):
        """Walk toward a target the pets haven't engaged until APPROACH_R (its aggro range), standing on its floor
        (within FLOOR_Z_TOL of its map surface): the pets on guard engage it when it comes on. Stops as soon as it is
        hurt or attacks us. Stopped by a monster we mustn't wake first ("would see us": a purger before the pets, a
        --never-aggro one), the target is passed over for SKIP_S: the next approach takes the same way (simulator
        2026-10-21: back off, approach, hold, back off within 1-3 s, 7 repeated purger holds an hour against none
        live); one that comes on is fought. On its floor because the beeline to within APPROACH_R of a monster below a
        ledge ends on the ledge, where on_our_floor no longer counts it, and the patrol's next step made it a target
        again: live 2026-10-21 22:27:28-22:28:42, 40 rounds between (5180, 684) and (5181, 685) over two shade wolves
        28 z below (sim/fight2227.py; user: "stuck bumping into a wall trying to approach a shade wolf").
        Stopped short of a tile closed by a vampiric consort's live spawn spot (closed_step: no pet beside it or nearer
        the spot), the target kept: we hold there while neither we nor the pets move (no walk planned again each tick),
        the pets closing up or the target coming on, else the fight's PIN_S drops it (live 2026-10-31 11:57:16.99: the
        approach to a forgotten soul walked Logan 2 from the consort's spot, 3 ahead of the pets; her bite and bleed
        -46, -29, -39, dead)."""
        h, label = self.h, "toward a target"
        name = mob.get("name") or f"0x{serial:08X}"
        if (why := self.approach_unsafe(h.link.last)) is not None:
            if why != self.approach_held:
                log(f"no approach to {name} 0x{serial:08X}: {why}")
            self.approach_held = why
            h.doing("wait", f"Holding back: {why}", (mob["x"], mob["y"]), serial)
            time.sleep(0.4)
            return
        self.approach_held = None
        if (far := self.approach_detour(serial, mob)) is not None:
            log(f"passing over {name} 0x{serial:08X}: {far}; skipping it for {SKIP_S:.0f} s")
            self.count("approach_detours")
            h.skip[serial] = time.monotonic() + SKIP_S
            h.disengage("dropped")
            return
        if self.closed_hold is not None and (st0 := h.link.last) is not None \
                and self.closed_hold == self.hold_key(st0, serial):   # the fight's own read: no extra guarded one
            h.doing("wait", f"Holding short of {STEALTH_STOP} for the pets ({name})", (mob["x"], mob["y"]), serial)
            time.sleep(0.4)
            return
        self.closed_hold = None
        h.doing("approach", f"Approaching {name}", (mob["x"], mob["y"]), serial)
        blocked = []

        def where():
            m = h.link.last["world"]["mobiles"].get(f"0x{serial:08X}") or mob
            return m["x"], m["y"]

        def stop(st):
            if self.engaged(st, serial) or serial in {serial_of(a["serial"]) for a in h.attackers(st)}:
                return True
            if self.closed_step(st, label):
                self.closed_hold = self.hold_key(st, serial)
                return True
            m = st["world"]["mobiles"].get(f"0x{serial:08X}")
            if m is not None and serial not in self.pet_attackers(st) and self.coming(st, serial, m):
                return f"{name} woke and comes on: the pets first"   # coming: it walks into them, not us into it
            why = self.pull_check(st)
            if why and why.endswith("would see us"):
                blocked.append(why)
            return why
        try:
            h.mover.walk_to(where, APPROACH_R, label, max_moves=APPROACH_MOVES, z_ok=h.floor_z_ok(h.state(), mob),
                            stop=stop)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"approach: {e}")
        if blocked:
            log(f"passing over {name} 0x{serial:08X}: {blocked[-1]} on the way to it; skipping it for {SKIP_S:.0f} s")
            h.skip[serial] = time.monotonic() + SKIP_S
            h.disengage("dropped")

    def approach_detour(self, serial: int, mob: dict) -> str | None:
        """Why the way to a target (approach) is too long to walk: none within twice its distance + APPROACH_DETOUR_STEPS,
        whatever mobiles stand on it; None: short enough, or no map to say."""
        st = self.h.link.last
        if not APPROACH_DETOUR_STEPS or not self.on_event() or st is None:
            return None
        m = st["world"]["mobiles"].get(f"0x{serial:08X}") or mob
        if m.get("x") is None:
            return None
        d = cheb(self.h.pos(st), (m["x"], m["y"]))
        most = 2 * d + APPROACH_DETOUR_STEPS
        path, walk = self.h.mover.plan(st, nav.within((m["x"], m["y"]), APPROACH_R, self.h.floor_z_ok(st, m)),
                                       mobiles=False, max_steps=most)
        if walk is None or (path is not None and len(path) - 1 <= most):
            return None
        return f"no way to it within {most} steps, {d} off"

    def bleed_tick(self, ends: float) -> int:
        """The size of the running bleed's ticks as seen over us: the largest number on us on its beat (every 3 s back
        from its end `ends`, wall clock) but its first (the hit it came with); APPROACH_BLEED_TICK with fewer than two."""
        import loop_hunt
        evs, ets = self.h.link.events, self.h.link.event_t
        me, got = self.h.me(self.h.link.last), []
        for i in range(min(len(evs), len(ets)) - 1, -1, -1):
            if ets[i] < ends - 27.0:                      # the longest bleed: 8 ticks (winterlands.TRAPS)
                break
            text = evs[i].get("text") or ""
            if evs[i].get("ev") != "speech_heard" or not loop_hunt.DAMAGE_TEXT.match(text) \
                    or serial_of(evs[i].get("serial") or 0) != me:
                continue
            beat = (ends - ets[i]) / 3.0
            if abs(beat - round(beat)) <= 0.15:
                got.append(int(text[1:]))
        return max(got[:-1]) if len(got) >= 2 else APPROACH_BLEED_TICK

    def approach_unsafe(self, st, patrol: bool = False) -> str | None:
        """Why we don't walk up to a target now (approach): a bleed on us whose ticks left (buff 21's end, one every
        3 s, APPROACH_BLEED_TICK each) would leave us under APPROACH_FLOOR, or hurt under --heal-at with no heal potion
        ready within HEAL_SOON_S. A player doesn't walk into a monster's reach bleeding out with his potion down: live
        2026-12-21 13:53:14 (hunt-20261221-134827-15b9, Winterlands) the shardling's ice shards bled Logan 26 every
        3 s, the potion took him to 100 and the approach walked 9 steps to a snow serpent; its -15, two ticks and -9:
        dead at 13:53:21. `patrol`: with nothing awake within PATROL_BLEED_CLEAR_R, by the bleed's own ticks and the potions
        to come (PATROL_BLEED)."""
        if st is None:
            return None
        me = st["world"]["self"]
        hits, top = me.get("hits"), me.get("hits_max")
        if not hits or not top:
            return None
        buffs = (st["world"].get("buffs") or {}).get(f"0x{self.h.me(st):08X}") or {}
        now = time.time()
        for b in (b for k, b in buffs.items() if int(k) in DOT_BUFF_ICONS and (b.get("ends_t") or 0) > now):
            left = sum(dot_ticks(b, now))
            if hits - left >= APPROACH_FLOOR:
                continue
            if patrol and PATROL_BLEED and self.awake_near(st, PATROL_BLEED_CLEAR_R) is None:
                have = self.h.potion_count(st)
                due = max(0.0, (self.h.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic())
                if winterlands.outlives(hits, top, 0, dot_ticks(b, now, self.bleed_tick(b["ends_t"])),
                                        due if have else None, have, self.a.heal_at, floor=APPROACH_FLOOR - 1):
                    continue
            return f"bleeding, ~{left:.0f} to come at {hits}/{top}"
        if hits < self.a.heal_at * top and not self.potion_ready_soon(st):
            return f"hurt ({hits}/{top}) with no heal potion ready"
        return None

    def potion_ready_soon(self, st) -> bool:
        """A heal potion in the pack ready within loop_hunt.HEAL_SOON_S (3 s) of its cooldown."""
        if not healing.heal_potions(st["world"], self.h.me(st)):
            return False
        return (self.h.potions.last or -1e9) + healing.POTION_COOLDOWN_S - time.monotonic() <= 3.0

    def hold_key(self, st, serial: int) -> tuple:
        """approach's hold short of a closed tile: the target and its tile, our tile and the live pets' tiles."""
        m = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
        return serial, (m.get("x"), m.get("y")), tuple(self.h.pos(st)[:2]), tuple(sorted(self.view(st).pets))

    def bard(self, st, serial: int, mob: dict) -> bool:
        """The next bard skill at a target the pets fight (bard_target); when it gets none this round, at another
        monster on the pets in our sight (bard_others; user 2026-11-05: "Why is the runner letting the pets fight several
        mobs without trying to bard?"). True when one went out (or we stepped to see the target: bard_step)."""
        now = time.monotonic()
        if now < self.skill_ready:
            return False
        if self.no_instrument:
            return self.no_bard(serial, mob, "instrument", "no instrument in the pack")
        return self.bard_target(st, serial, mob, now) or self.bard_others(st, serial, now)

    def bard_target(self, st, serial: int, mob: dict, now: float) -> bool:
        """The next bard skill at the target: discord, provoke another, peace. True when one went out (or we stepped to
        see the target: bard_step). Only at a target we see by the server's rule (bard_sees), and a provoked pair both in
        sight (user 2026-10-17: "A lot of times it tries to bard a mob that cannot be seen and fails": 44 of 418 bard uses
        today answered "out of sight or reach"). Why it gets none, other than the skill timers and its effects running,
        is logged once per target and reason (no_bard; live 2026-11-05 10:16:55-10:17:30 35 s of "The pets are fighting
        bound soul" with no skill and no word why)."""
        fx = self.effects.setdefault(serial, {})
        if fx.get("los", 0) > now:
            return self.no_bard(serial, mob, "los", f"the server's last answer was out of sight or reach; no try for "
                                                    f"{LOS_BLOCK_S:.0f} s")
        d = cheb(self.h.pos(st), (mob["x"], mob["y"]))
        if d > BARD_RANGE + PEEK_STEPS:
            return self.no_bard(serial, mob, "range", f"{d} tiles off, beyond {BARD_RANGE} and a peek's "
                                                      f"{PEEK_STEPS} steps")
        kind = type_key(mob.get("name"))
        on_us = serial in {serial_of(a["serial"]) for a in self.h.attackers(st)}
        if aggro.shy(kind) and not on_us and not self.engaged(st, serial):
            # our skill draws its aggro before the pets hit it (user 2026-10-12: an aggressive act of ours puts the mob on
            # us) and a purger then barrages us wherever the pets stand; on us, or on the pets, the skills go (live demo
            # 2026-10-18 17:56:02: his Discordance on the purger GraveRobber fought, never a hit on Logan)
            return self.no_bard(serial, mob, "shy", "shy and the pets haven't hurt it yet (our skill would draw it)")
        due = (self.a.discord and fx.get("discord", 0) <= now and (SKILL_DISCORD, kind) not in self.beyond) or (
            now >= self.calm_ready and (self.a.provoke or self.a.peace) and fx.get("calm", 0) <= now
            and fx.get("immune", 0) <= now)
        if due and not self.bard_sees(st, serial):
            # a step that sees it, then the skill from there at once: the care (cover from a shy one's shot, the
            # reposition out of a caster's sight) walks us back out next tick and would undo the step before the skill.
            # Beyond BARD_RANGE too, up to a peek's steps (live 2026-11-15 19:43-19:45, hunt-20261115-193909-8e17,
            # Shadowspire level 1: the pets patrolled onto four gargoyles and a winged hulk while the stand-off held
            # Logan 14 off, "no bard at ...: 14 tiles off, beyond 10" and no skill at any; user: "patrolled the pets up
            # to some mobs and then stood back and never discorded or provoked that mob")
            if not self.bard_step(st, serial, peek=not on_us or d > BARD_RANGE):
                if d > BARD_RANGE:
                    why = f"; {self.step_why[1]}" if self.step_why is not None else ""
                    return self.no_bard(serial, mob, "range", f"{d} tiles off, beyond {BARD_RANGE}{why}")
                return self.step_why is not None and self.no_bard(serial, mob, *self.step_why)
            st = self.h.state()
            if not self.bard_sees(st, serial):
                return True
        elif d > BARD_RANGE:
            return self.no_bard(serial, mob, "range", f"{d} tiles off, beyond {BARD_RANGE}")
        if self.a.provoke and now >= self.calm_ready and (pair := self.provoke_first(st, serial, now)) is not None:
            # before the discord: a provoked sprayer sprays only the one it was set on (spray_cone); the user on Tidal
            # Tomb's level 2 (2026-10-26): "In that area I'm generally able to keep the mobs provo'd onto each other",
            # in the captures always the bedrock and the grouper beside it (6 successes)
            return self.use(SKILL_PROVO, *pair)
        if PINNED_PEACE and self.a.peace and now - self.pinned_t <= PINNED_S and d <= AREA_HIT_R.get(kind, 0) \
                and kind not in CALM_HITS and now >= self.calm_ready and fx.get("calm", 0) <= now \
                and fx.get("immune", 0) <= now and (SKILL_PEACE, kind) not in self.beyond:
            self.count("pinned_peace")
            return self.use(SKILL_PEACE, serial)
        if self.a.discord and fx.get("discord", 0) <= now and (SKILL_DISCORD, kind) not in self.beyond:
            return self.use(SKILL_DISCORD, serial)
        if DISCORD_OTHERS_FIRST and self.a.discord and self.bard_others(st, serial, now, discord_only=True):
            # every monster on the pets discorded before a Peacemaking or Provocation at the target (user 2026-11-15:
            # live Shadowspire level 1, 7 of 46 kills, a second monster on the pets waited 9-25 s for its first skill
            # while the target took Discordance, then Peacemaking; docs/NOTES.md "the bard skills' delay")
            return True
        if now >= self.calm_ready:
            if self.a.provoke:
                others = [s for s in self.provoke_pool(st, serial) if self.provokable(st, s, now)]
                # the one incited takes our act: on us already, or hurt lately (BARD_OTHERS_HURT: one on the pets that
                # nothing has hurt turns to us when its provocation ends); its victim needs neither
                mine = {serial_of(a["serial"]) for a in self.h.attackers(st)}
                first = next((s for s in others if not BARD_OTHERS_HURT or s in mine or self.pets_hurt(st, s)), None)
                if first is not None and (len(others) > 1 or self.bard_sees(st, serial)):
                    return self.use(SKILL_PROVO, first, next((s for s in others if s != first), serial))
            if self.a.peace and fx.get("calm", 0) <= now and fx.get("immune", 0) <= now \
                    and (SKILL_PEACE, kind) not in self.beyond:
                if CALM_HITS_LAST and kind in CALM_HITS and self.bard_others(st, serial, now):
                    return True           # its hit goes on pacified: the song at another on the pets first
                return self.use(SKILL_PEACE, serial)
        beyond = [SKILL_NAMES[sid] for sid, on in ((SKILL_DISCORD, self.a.discord), (SKILL_PEACE, self.a.peace))
                  if on and (sid, kind) in self.beyond]
        return bool(beyond) and self.no_bard(serial, mob, "beyond", f"{' and '.join(beyond)} beyond our skill at it")

    def no_bard(self, serial: int, mob: dict, key: str, why: str) -> bool:
        """Log why the target gets no bard skill, once per target and reason (`key`): "no bard at bound soul
        0x000EB3B4: ...". False."""
        said = self.bard_said.setdefault(serial, set())
        if key not in said:
            said.add(key)
            log(f"no bard at {type_key(mob.get('name')) or 'a monster'} 0x{serial:08X}: {why}")
        return False

    def bard_others(self, st, serial: int, now: float, discord_only: bool = False) -> bool:
        """Discordance, else Peacemaking, at another monster fighting the pets (pet_attackers, or engaged) that we see
        within BARD_RANGE, when the target `serial` gets no skill this round (bard; the fight's wait for a target the
        pets haven't engaged): under the target's rules (its own effects, beyond our skill, a barding break, the server's
        out-of-sight answer, a shy one only when the pets fight it or it's on us); the heaviest (aggro.weight) first, then
        the nearest. Live 2026-11-05 10:16:45-10:17:30: a corpse purger and a second bound soul fought the pets beside the
        target with no skill at either (discord and peace went only at the target). True when one went out.
        `discord_only`: Discordance alone (bard_target's, before its Peacemaking or Provocation at the target)."""
        if now < self.skill_ready or self.no_instrument or not (self.a.discord or self.a.peace):
            return False
        pos = self.h.pos(st)
        on_us = {serial_of(a["serial"]) for a in self.h.attackers(st)}
        on_pets = self.pet_attackers(st) | {s for s in self.fought if self.engaged(st, s)}
        best = None
        for s in on_pets - {serial}:
            mob, _ = self.h.live_target(st, s, BARD_RANGE)
            if mob is None:
                continue
            kind, fx = type_key(mob.get("name")), self.effects.get(s, {})
            if fx.get("los", 0) > now or ((aggro.shy(kind) or BARD_OTHERS_HURT) and s not in on_us
                                          and not self.pets_hurt(st, s)):
                # one on the pets that nothing has hurt yet: our skill is the first act at it and puts it on us (the
                # shy ones' rule for every kind: BARD_OTHERS_HURT)
                continue
            if self.a.discord and fx.get("discord", 0) <= now and (SKILL_DISCORD, kind) not in self.beyond:
                sid = SKILL_DISCORD
            elif not discord_only and self.a.peace and now >= self.calm_ready and fx.get("calm", 0) <= now \
                    and fx.get("immune", 0) <= now \
                    and (SKILL_PEACE, kind) not in self.beyond:
                sid = SKILL_PEACE
            else:
                continue
            rank = (-aggro.weight(kind), cheb(pos, (mob["x"], mob["y"])), s)
            if (best is None or rank < best[0]) and self.bard_sees(st, s):
                best = (rank, s, sid, kind)
        if best is None:
            return False
        _, s, sid, kind = best
        target = type_key(((st["world"]["mobiles"].get(f"0x{serial:08X}") or {}).get("name"))) or "the target"
        log(f"{SKILL_NAMES[sid]} at {kind} 0x{s:08X}: on the pets, not the target ({target} 0x{serial:08X})")
        self.count("bard_other")
        return self.use(sid, s)

    def provokable(self, st, s: int, now: float) -> bool:
        """`s` can be provoked now: not calm, not under a break, not out of sight lately, not beyond our skill, in our
        sight; not a shy monster the pets haven't hurt: our skill draws its barrage (sim: "Provocation on a corpse
        purger onto" the patrolled one put the second of the pair on Logan)."""
        fx = self.effects.get(s, {})
        kind = type_key((st["world"]["mobiles"].get(f"0x{s:08X}") or {}).get("name"))
        return fx.get("calm", 0) <= now and fx.get("immune", 0) <= now and fx.get("los", 0) <= now \
            and (SKILL_PROVO, kind) not in self.beyond and self.bard_sees(st, s) \
            and not (aggro.shy(kind) and not self.engaged(st, s))

    def provoke_first(self, st, serial: int, now: float) -> tuple | None:
        """A pair to provoke before anything else -> (incited, its victim), or None. PROVOKE_FIRST "sprayers": a
        sprayer (SPRAY_R) in the fight onto the monster in the fight nearest it; "pairs": any two in the fight, the
        target onto the nearest other; "off": none (Discordance first, as before 2026-10-26). In the fight: the target
        and provoke_pool (a monster on the pets that isn't hurting one yet too, PROVOKE_ON_PETS_R)."""
        if PROVOKE_FIRST == "off":
            return None
        pool = [s for s in [serial] + self.provoke_pool(st, serial) if self.provokable(st, s, now)]
        if not pool:
            return None
        mobiles = st["world"]["mobiles"]

        def at(s):
            m = mobiles.get(f"0x{s:08X}") or {}
            return (m.get("x"), m.get("y")) if m.get("x") is not None else None
        if PROVOKE_FIRST == "sprayers":
            first = next((s for s in pool if type_key((mobiles.get(f"0x{s:08X}") or {}).get("name")) in SPRAY_R), None)
        else:
            # the incited one takes our act: the target (the pets fight it), else one on us or hurt lately
            # (BARD_OTHERS_HURT, as bard_target's later provocation)
            mine = {serial_of(a["serial"]) for a in self.h.attackers(st)}
            first = next((s for s in pool if s == serial or not BARD_OTHERS_HURT or s in mine or self.pets_hurt(st, s)),
                         None)
        if first is None or at(first) is None:
            return None
        rest = [s for s in pool if s != first and at(s) is not None]
        rest += self.provoke_victims(st, first, now, set(pool))
        return (first, min(rest, key=lambda s: cheb(at(s), at(first)))) if rest else None

    def provoke_victims(self, st, first: int, now: float, skip=frozenset()) -> list[int]:
        """--winterlands, PROVOKE_WIDE: monsters outside the fight to incite `first` onto, beside the fight's own
        (others): in our sight within BARD_RANGE, within PROVOKE_PAIR_R of `first`, on our floor, provokable, awake
        ("awake") or idle too ("any"); never a --never-aggro kind, an ally's fight (any other player's monster is fair
        game there, playbook P16), one in `skip`; none while `first` has less than PROVOKE_WIDE_HITS of its hits left
        (live and in the simulator the dying target took the skill and the calm timer with it). None while a monster is
        on us and neither `first` nor the victim is it: the one on us stays free (the fight's own pairs keep their
        rules). Live 2026-12-19/20 (Winterlands, three tasks): 20 Peacemakings at a target with another monster within
        10 of Logan, 17 of those others awake but 2-9 off the pets, not "in the fight" (others: on us, or within
        PET_NEAR of a hurt pet), so no pair; user 2026-12-20: "it's had plenty of opportunities to provoke mobs onto each
        other and it's just walking around instead". Not in a dungeon: Tidal Tomb level 3 in the simulator, 48 runs,
        runs with a death 14 -> 26 (docs/SIM.md "Provoking more: built, off")."""
        if PROVOKE_WIDE == "fight" or not getattr(self.h.args, "winterlands", None):
            return []
        import threats
        h, world = self.h, st["world"]
        mobiles, labels = world["mobiles"], world.get("labels") or {}
        fm = mobiles.get(f"0x{first:08X}") or {}
        if fm.get("x") is None or h.frac(fm) < PROVOKE_WIDE_HITS:
            return []
        on_us = {serial_of(a["serial"]) for a in h.attackers(st)}
        if on_us and first not in on_us:
            cand = on_us
        else:
            cand = (serial_of(k) for k in mobiles)
        never = h.args.never_aggro or aggro.NEVER_AGGRO
        out = []
        for s in cand:
            if s == first or s in skip or s in self.roster or s in h.dead:
                continue
            key = f"0x{s:08X}"
            mob = mobiles.get(key)
            if mob is None or mob.get("x") is None or mob.get("pet") \
                    or mob.get("notoriety") not in combat.ATTACKABLE_NOTORIETY \
                    or cheb((fm["x"], fm["y"]), (mob["x"], mob["y"])) > PROVOKE_PAIR_R \
                    or h.live_target(st, s, BARD_RANGE)[0] is None \
                    or threats.identify(mob, labels.get(key))[0] != "monster":
                continue
            if PROVOKE_WIDE == "awake" and not (mob.get("flags") or 0) & threats.FLAG_WARMODE:
                continue
            if type_key(labels.get(key) or mob.get("name")) in never or not h.on_our_floor(st, s, mob) \
                    or h.ally_fight(st, mob, s) is not None or not self.provokable(st, s, now):
                continue
            out.append(s)
        return out

    def provoke_early(self, st, serial: int, mob: dict, now: float) -> bool:
        """PROVOKE_EARLY: the target before the pets reach it, not on us, in our sight within BARD_RANGE, incited onto
        a monster beside it (provoke_victims): the two fight each other while the pets come (playbook P20; a failed
        provocation draws nothing, docs/NOTES.md "A failed provocation draws nothing": 1 of 132 live). True when the
        skill went out."""
        if not (PROVOKE_EARLY and self.a.provoke) or now < self.skill_ready or now < self.calm_ready \
                or self.no_instrument or cheb(self.h.pos(st), (mob["x"], mob["y"])) > BARD_RANGE \
                or not self.provokable(st, serial, now):
            return False
        rest = self.provoke_victims(st, serial, now)
        if not rest:
            return False
        mobiles = st["world"]["mobiles"]
        victim = min(rest, key=lambda s: cheb((mobiles[f"0x{s:08X}"]["x"], mobiles[f"0x{s:08X}"]["y"]),
                                              (mob["x"], mob["y"])))
        self.count("provoke_early")
        return self.use(SKILL_PROVO, serial, victim)

    def bard_sees(self, st, serial: int, tile=None) -> bool:
        """We'd see `serial` from `tile` (where we stand) within BARD_RANGE by the server's rule (aggro.View.we_see;
        replayed live answers 2026-10-17: the 17 "Target cannot be seen." out of sight, 78 of 79 answered ones in
        sight). True when it isn't in the view model or there's no map."""
        v = self.view(st)
        m = next((m for m in v.mobs if m["serial"] == serial), None)
        return m is None or v.we_see(m, tile or v.pos, BARD_RANGE)

    def bard_step(self, st, serial: int, peek: bool = False) -> bool:
        """A bard skill is due at `serial` and we don't see it: step (up to REPOSITION_STEPS, at most once every
        REPOSITION_S) to the tile that sees it with the fewest eyes on us (aggro.View.stand_score), under the
        reposition's rules (the pets within --vet-range, out of every area hit's reach (area_zone) and fire, not onto
        the tank), and no more eyes on us than here (stand_score plus 0.3 a step: allowing REPOSITION_GAIN more cost the
        simulator 9 runs with a death in 144, docs/NOTES.md "Bard skills at targets out of sight"). Mid-channel too, the
        pets kept within --vet-range (the vet supplies and the bard skills share no timer; user 2026-11-15). Not the
        fight's spacing (SPACING_R from the pets and what fights them) but only off a monster in the fight's melee (1):
        one skill and the care walks us back (live Shadowspire 2026-11-15, the simulator: the spacing took every tile
        that saw 129 of 338 never-barded kills). True when we stepped.
        `peek` (the target isn't on us): up to PEEK_STEPS; only the eyes that would wake to us count (idle monsters
        before a pet, a --never-aggro one, the backspawn), not those of monsters already fighting, and no more of
        them than here will do; the pets kept within --vet-range only while a vet channel runs (its finish needs one in
        reach). The cover and the caster reposition keep us out of the sight of what the pets fight, and seeing it
        means its sight of us: counted, no tile was ever good enough (live 2026-10-25 21:45:55 a blightmare and
        21:48:40 a reanimated daemon the pets killed with no bard skill at either; 0 skills at 96 shy kills
        2026-10-22..25, 89 at 54 before the cover); and from a corner out of two awake purgers' shot every tile that
        saw the fight was 4 steps off, beyond vet range of a pet and in the other purger's sight (live 23:31:10-23:32:02,
        hunt-20261025-231940-5e67: four monsters on the pets 4-7 tiles off, one Discordance in 50 s; user: "lots of mobs
        are fighting the pets and we are not barding any of them ... Should be firing off discos and provos"). The care
        walks us back out after the skill."""
        h, now = self.h, time.monotonic()
        self.step_why = None              # (key, text) of a refusal for no_bard; None: its own timer (routine)
        if now - self.bard_step_t < REPOSITION_S:
            return False
        if not BARD_STEP_MID_CHANNEL and now < self.vet_busy_until and not peek:
            self.step_why = ("channel", "out of our sight, and no step mid-channel")
            return False
        if self.regrouping():
            # a regroup holds off the group that wiped the pets: no step back toward it to see a target (live
            # hunt-20261223-232703-2cd5 23:37:46 "to see the bard target" 2 steps off the fall back's tile, 10 off the
            # toxic zoa: the regroup over at once, "the giant toxic zoa 10 off")
            self.step_why = ("regroup", "out of our sight, and regrouping after the pets were wiped: no step")
            return False
        if peek and not PEEK_ON_US and (any(serial_of(a["serial"]) != serial for a in h.attackers(st))
                     or ((ch := h.chaser(st)) is not None and serial_of(ch["serial"]) != serial)):
            # never off to see a target not on us while another monster is: live 2026-11-24 14:22:47
            # (hunt-20261124-135129-ffbb) "toxic zoa ... out of our sight: stepping to (6820, 1940)", 4 steps toward a zoa
            # 14 off with a frenzyfin hitting Logan from 2, into the zoa's area hit round Bussin (its war flag read off
            # between its casts: no zone): -20 -22 -24 -13, dead on arrival
            self.step_why = ("on us", "out of our sight, and another monster on us: no step off to see it")
            return False
        self.bard_step_t = now
        v = self.view(st)
        m = next((m for m in v.mobs if m["serial"] == serial), None)
        if v.walk is None or m is None:
            self.step_why = ("map", "out of our sight, and no walk map for a step")
            return False
        keep = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 1]
        # clear of every area zone, not only its centres: a step back into one has the stand-off walk us out again, round
        # and round (simulator, the live 2026-10-29 12:36 layout: "stepping to (6892, 2063)" 3 from the pets a combustive
        # zoa scorched, every 6-8 s, test_scorch_stand_off)
        clear, fire = ClearOf(self.area_zone(st)), self.fire_tiles(st)
        shy = self.shy_threats(st, v, every=True) if BARD_STEP_UNSHOT else []
        pw = self.pets_war(st) if shy else []
        fighting = [o["pos"][:2] for o in v.mobs if o["war"]]
        if BARD_STEP_MELEE_ONLY:
            near_r, near = 1, fighting
        else:                             # the fight's spacing, as before 2026-11-15
            near_r, near = SPACING_R - 1, (fighting + keep if self.a.vet_range >= SPACING_R + 1 else [])
        in_range = keep if not peek or now < self.vet_busy_until else []
        chan = [(o, CHANNELLERS[o["kind"]], o["serial"] in self.target_emotes
                 and now - self.target_emotes[o["serial"]][0] <= TARGET_EMOTES[self.target_emotes[o["serial"]][1]]
                 .get(o["kind"], (0, 0, 0.0))[2])
                for o in v.mobs if o["war"] and o["kind"] in CHANNELLERS] if BARD_STEP_CHANNEL else []
        live = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]] if chan else []
        # the target a burst caster the pets hold, every pet well: not into its shot for the song (BARD_STEP_HELD)
        pets_all = self.pets(st)
        held = m if BARD_STEP_HELD and m["war"] and m["shy"] and m["kind"] not in AT_PETS \
            and TARGET_AREA_FAR.get(m["kind"], (0, 0))[0] >= BARD_HELD_REACH and pets_all \
            and all(not p["dead"] and p["frac"] >= TO_PET_CASTER_AT for p in pets_all) \
            and serial in self.pet_attackers(st) else None
        # nor hurt (below --heal-at) into the shot of a caster not on our pets (BARD_STEP_HURT_UNSHOT)
        own = m if m["war"] and m["shy"] and (
            (BARD_STEP_TARGET_SHY_WL and getattr(self.a, "winterlands", None))
            or (BARD_STEP_HURT_UNSHOT and h.frac(st["world"]["self"]) < self.a.heal_at
                and serial not in self.pet_attackers(st))) else None
        loose = []                        # the awake melee monsters no pet holds, with the reach of their keep
        if BARD_STEP_NO_NEARER:
            on_pets = self.pet_attackers(st)
            loose = [(o["pos"], aggro.melee_reach(o["kind"]) + MELEE_MARGIN + BARD_STEP_COMING_X) for o in v.mobs
                     if o["war"] and not o["caster"] and not o["ranged"] and o["serial"] not in on_pets]
        left, lone, wide = [], [], None   # BARD_STEP_SAFE: whose shot we just left; the awake shooters no pet is on; the
        #                                   volleys' reach round the pets we stand out of
        if BARD_STEP_SAFE:
            mob = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
            if (self.effects.get(serial) or {}).get("discord", 0) > now:
                if h.frac(mob) <= BARD_DOWN_AT:
                    self.step_why = ("down", f"out of our sight, discorded and at {h.frac(mob):.0%} of its hits: no step")
                    return False
                wide = ClearOf(self.area_zone(st, far=True))
                if not wide(v.pos):
                    wide = None           # in it already
            if not any(not p["dead"] and p["frac"] < BARD_LEFT_PET for p in pets_all):
                left = [o for o in v.mobs if o["war"] and now - self.left_shot.get(o["serial"], -1e9) <= BARD_LEFT_S]
            fought = self.pet_attackers(st)
            mobiles = st["world"]["mobiles"]
            lone = [o for o in v.mobs if o["war"] and (o["caster"] or o["ranged"]) and o["serial"] not in fought | {serial}
                    and not self.engaged(st, o["serial"])
                    and self.elsewhere(st, mobiles.get(f"0x{o['serial']:08X}") or {}, o["serial"]) is None]

        def channel_on(t) -> bool:
            # in the sight of an awake channeller within its reach, while it channels or with no pet nearer it there
            for o, reach, busy in chan:
                if v.sees(o, t, reach) and (busy or not any(
                        cheb(o["pos"], p) < cheb(o["pos"], t) and v.sees(o, p, reach) for p in live)):
                    return True
            return False

        def score(t) -> float:
            if not peek:
                return v.stand_score(t)
            return v.fresh_score(t) + v.awake_score(t)

        steps = PEEK_STEPS if peek else REPOSITION_STEPS
        here = score(v.pos)
        best, best_s, best_c, refused = None, None, None, []
        # by tiles out of every ground mark's reach, not only onto one: live 2026-12-24 15:07:56 (hunt-20261224-150253-9531
        # finding 2) off a shardling's crystal to 7 off it, then "stepping to (6674, 253)" for a Peacemaking over a tile 6
        # off as it burst: five ticks of 26, 23 hits left 0.4 s before the last
        dry = (lambda n: self.mark_due(n) is None) if MARK_AHEAD and self.mark_tiles() else None
        for t, k in self.tiles_within(v, steps, through=dry).items():
            if k == 0:
                continue
            rule = "area" if not clear(t) else "fire" if t[:2] in fire \
                else "vet" if any(cheb(t, p) > self.a.vet_range for p in in_range) \
                else "melee" if any(cheb(t, n) <= near_r for n in near) \
                else "coming" if any(cheb(t, p) < min(cheb(v.pos, p), r + 1) for p, r in loose) \
                else "stealth" if v.stealth_closed(t, pets=[]) \
                else "shot" if shy and self.shot_at(v, self.on_us_at(shy, pw, t), t) \
                else "channel" if chan and channel_on(t) \
                else "held" if held is not None and shot_sees(v, held, t) \
                else "own" if own is not None and shot_sees(v, own, t) \
                else "left" if left and self.shot_at(v, left, t) \
                else "lone" if any(cheb(o["pos"], t) <= shot_r(o) + 1 for o in lone) \
                else "volley" if wide is not None and not wide(t) else None
            if rule is not None:
                refused.append((t, rule))
                continue
            if not v.we_see(m, t, BARD_RANGE):
                continue
            c = score(t)
            s = c + 0.3 * k
            if best_s is None or s < best_s:
                best, best_s, best_c = t, s, c
        if best is None:
            # which rule took every tile that sees it (the extra sight checks only on this refusal)
            rules = sorted({rule for t, rule in refused if v.we_see(m, t, BARD_RANGE)})
            texts = {"area": "in an area hitter's reach", "fire": "in fire",
                     "vet": f"out of --vet-range {self.a.vet_range} of a pet",
                     "melee": "beside a monster in the fight" if BARD_STEP_MELEE_ONLY
                     else f"within {SPACING_R - 1} of a monster in the fight or a pet (spacing)",
                     "coming": "nearer an awake melee monster no pet holds yet",
                     "stealth": "by a lurking stealther's spawn spot",
                     "shot": "in an awake shooter's shot",
                     "channel": "in the sight of a channelling hierarch or as its likely target",
                     "held": f"in the shot of the {m['kind']} the pets hold (every pet at "
                             f"{round(TO_PET_CASTER_AT * 100)} %+)",
                     "own": f"in the {m['kind']}'s own shot",
                     "left": f"in the shot of the {', '.join(sorted({o['kind'] for o in left}))} we just stepped out of",
                     "lone": f"in the reach of the awake {', '.join(sorted({o['kind'] for o in lone}))} no pet is on",
                     "volley": "in a volley's reach round the pets (the target is discorded already)"}
            self.step_why = ("+".join(rules), f"the tiles within {steps} steps that see it are "
                                              + " or ".join(texts[r] for r in rules)) if rules \
                else ("none", f"no tile within {steps} steps sees it")
            return False
        if best_c > here if peek else best_s > here:
            self.step_why = ("worse", f"no tile within {steps} steps sees it better than here "
                                      f"({best_c if peek else best_s:.1f} vs {here:.1f})")
            return False
        label = "to see the bard target"
        h.doing("reposition", f"Stepping to {best[0]},{best[1]} to see {m['kind']}", best[:2])
        self.count("bard_los_moves")
        log(f"{m['kind']} 0x{serial:08X} out of our sight: stepping to {best[:2]}")
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, max_moves=2 * steps, max_route=2 * steps,
                            mobile_wait=0, stop=self.spray_stop if MARK_AHEAD else None)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"bard step: {e}")
        return True

    def _instrument(self, mark: int, cur):
        """When `cur` is the server's instrument prompt (CLILOC_PICK_INSTRUMENT: the one last played is gone;
        live 20261015_171928 after the 18:40 death 54 prompts, each answered with the skill's target, "That
        is not a musical instrument.", every bard skill and song lost): one from the pack (INSTRUMENT_GRAPHICS),
        then the skill's own cursor. -> the cursor to answer, or None (none in the pack: cancelled and the bard
        skills stopped, a juncture posted)."""
        h = self.h
        if not any(e.get("ev") == "cliloc" and e.get("cliloc") == CLILOC_PICK_INSTRUMENT for e in h.link.events[mark:]):
            return cur
        st = h.state()
        found = self.instrument(st)
        if found is None:
            h.cancel(cur)
            self.no_instrument = True
            h.memory.juncture("hunt", "low_supplies", "No instrument in the pack: no bard skills or songs", "attention",
                              {"item": "instrument"})
            log("no instrument in the pack: the bard skills and songs are off")
            return None
        serial, it = found
        h.human.wait("hotkey_aim")
        mark2 = len(h.link.events)
        h.link.act(actions.target_object(cur["cursor_id"], serial, it.get("x") or 0, it.get("y") or 0, it.get("z") or 0,
                                         it.get("graphic") or 0, cur.get("cursor_type") or 0))
        log(f"instrument: {it.get('name') or 'graphic 0x%04X' % (it.get('graphic') or 0)} 0x{serial:08X}")
        return self._cursor(mark2)

    def instrument(self, st):
        """(serial, item) of an instrument in the pack (pack_instrument), None when there is none."""
        return pack_instrument(st["world"], self.h.me(st), self.h.loot_items)

    @property
    def no_instrument(self) -> bool:
        """No instrument (set by _instrument when the prompt found none), until one is in the pack again: the re-gear
        after a death fetches one from the vault (live 2026-12-20 18:47:39-18:51:08, hunt-20261220-184514-4214: the
        lap harp 0x499AE90F in the pack from 18:48:13, every bard skill and the songs still "no instrument in the
        pack" for the whole corpse run)."""
        last = getattr(self.h.link, "last", None)
        if self._no_instrument and last is not None and self.instrument(last) is not None:
            self._no_instrument = False
            log("an instrument in the pack again: the bard skills and songs are back on")
        return self._no_instrument

    @no_instrument.setter
    def no_instrument(self, value: bool) -> None:
        self._no_instrument = value

    def bards(self) -> bool:
        """A bard skill or song is on (--discord, --peace, --provoke, --songs): they need an instrument."""
        return any(getattr(self.a, k, False) for k in ("discord", "peace", "provoke", "songs"))

    def broke(self, mark: int):
        """CLILOC_INSTRUMENT_BROKE after `mark`, logged: the server deletes the instrument, and the next skill asks
        for another (_instrument). Live 2026-10-25 17:24:23 it went by unlogged until "no instrument in the pack"
        24 s later."""
        if any(e.get("ev") == "cliloc" and e.get("cliloc") == CLILOC_INSTRUMENT_BROKE for e in self.h.link.events[mark:]):
            self.count("instrument_broke")
            log("the instrument broke (\"You broke your instrument trying to play it.\"): the next bard skill takes "
                "another from the pack")

    def _cursor(self, mark: int, not_id=None, shock: bool = False):
        """The target cursor once a `target` event follows `mark` (and isn't `not_id`), else None (a
        skill-wait cliloc or the timeout). `shock`: a mechanical charge on us meanwhile is stepped off (shock_step)."""
        h = self.h
        end = time.monotonic() + CURSOR_WAIT_S
        while time.monotonic() < end:
            st = h.state()
            cur = st["world"].get("target") or {}
            evs = h.link.events[mark:]
            if any(e.get("ev") == "target" for e in evs) and cur.get("active") \
                    and cur.get("cursor_id") is not None and cur.get("cursor_id") != not_id:
                return cur
            if any(e.get("ev") == "cliloc" and e.get("cliloc") in (CLILOC_SKILL_WAIT, CLILOC_ACTION_WAIT) for e in evs) \
                    or any(bard_answer(e) and bard_answer(e)[1] in ("calm_wait", "skill_wait") for e in evs):
                return None
            if shock:
                self.update(st)
                if self.shock is not None and self.shock_step(st):
                    continue
            time.sleep(0.05)
        return None

    def _aim(self, cur, serial: int, rng: int, bard: bool = False, player: bool = False) -> bool:
        """Answer the cursor `cur` with `serial` after a hotkey-paced aim (humanize "hotkey_aim") and a fresh
        read: the target still live (the monsters-only guard) and no leave rule firing, and for a bard skill no
        potion to drink first (potion_first); else the stock Esc. `player`: a player attacking us instead (the flight
        blocked, HuntLoop.lawful_attackers: still one we may fight, in view and sight; the leave rule is ours already)."""
        h = self.h
        h.human.wait("hotkey_aim")
        st = h.state()
        if not h.cursor_still(st, cur):
            log("the cursor went away before the target answer")
            return False
        if player:
            foe = h.lawful_attackers(st, serial)
            mob, why = (foe[0][3], "") if foe else (None, "no longer one attacking us in view and sight")
        else:
            mob, why = h.live_target(st, serial, rng)
        if bard:
            self.update(st)               # a wind-up heard while the cursor came up
        if mob is None or (not player and h.leave_reason(st)) or (bard and self.potion_first(st)) \
                or (bard and self.windup_on_us(st)) or (bard and BARD_LANDING and self.landing(st, h.pos(st))):
            log(f"not answering the cursor with 0x{serial:08X}: "
                f"{why or 'a leave rule fired, a potion is due, a wind-up is on us or a hit is due on our tile'}; "
                f"cancelling")
            h.cancel(cur)
            return False
        h.link.act(combat.target_mobile(cur, serial, mob))
        return True

    def potion_first(self, st) -> bool:
        """Below --heal-at with a heal potion ready now: drink before a bard skill goes out (live 20261015_171928
        19:19:30.9-35.2: a Discordance started at 100 hits, -58 meanwhile, its cursor answered at 42, the
        potion 3.6 s later). Not with a hit about to land on our tile (landing): the step out goes first, the potion
        the tick after (live 2026-12-16 08:52:44.39: the potion 0.3 s after a rain of death Logan stood in for 2.3 s)."""
        me = st["world"]["self"]
        if me.get("hits") is None or self.h.frac(me) >= self.a.heal_at or not self.potion_ready(st):
            return False
        self.update(st)                   # an emote just heard counts in this tick
        return not self.landing(st, self.h.pos(st))

    def use(self, sid: int, serial: int, second: int | None = None) -> bool:
        """A bard skill at `serial` (Provocation: `serial` incited onto `second`); the answer sets the
        clocks and the target's effects. True when the skill went out."""
        h = self.h
        st = h.state()
        mob, _ = h.live_target(st, serial, BARD_RANGE)
        if mob is None:
            return False
        name = mob.get("name") or f"0x{serial:08X}"
        what = SKILL_NAMES[sid] + f" on {name}" + ("" if second is None else f" onto 0x{second:08X}")
        h.doing("bard", what, (mob["x"], mob["y"]), serial)
        h.human.wait("hotkey")
        mark = len(h.link.events)
        h.link.act(actions.use_skill(sid))
        now = time.monotonic()
        self.skill_ready = now + SKILL_GAP_S
        self.count("bard")
        cur = self._cursor(mark)
        if cur is not None and (cur := self._instrument(mark, cur)) is None:
            return True
        if cur is None:
            refused = [bard_answer(e) for e in h.link.events[mark:] if bard_answer(e)]
            if any(r[1] == "calm_wait" for r in refused):
                self.calm_ready = time.monotonic() + SKILL_GAP_S
            else:
                self.skill_ready = time.monotonic() + SKILL_RETRY_S
            log(f"{what}: no target cursor ({[r[1] for r in refused] or 'no answer'})")
            return True
        # the second cursor's mark before the first answer goes out: an in-process link (the simulator) delivers the
        # server's "Whom do you wish them to attack?" cursor inside that send, before a mark taken after it
        mark2 = len(h.link.events)
        if not self._aim(cur, serial, BARD_RANGE, bard=True):
            return True
        if second is not None:
            cur2 = self._cursor(mark2, not_id=cur.get("cursor_id"))
            if cur2 is None or not self._aim(cur2, second, BARD_RANGE, bard=True):
                log(f"{what}: no second target")
                return True
        ans = mark
        h.wait_for(lambda s: any(bard_answer(e) for e in h.link.events[ans:]
                                 if not (e.get("ev") == "speech_heard" and e.get("text") == TEXT_INCITE_SECOND)),
                   ANSWER_WAIT_S)
        self.answered(sid, serial, second, name, [bard_answer(e) for e in h.link.events[ans:] if bard_answer(e)])
        self.broke(mark)
        h.human.wait("hotkey")
        return True

    def answered(self, sid: int, serial: int, second, name: str, answers: list):
        now = time.monotonic()
        fx = self.effects.setdefault(serial, {})
        outcome = next((a for a in answers if a[1] in ("ok", "fail", "beyond", "immune", "no_los", "calm_wait")), None)
        what = f"{SKILL_NAMES[sid]} on {name}"
        if outcome is None:
            log(f"{what}: no answer")
            return
        _, result, secs = outcome
        self.count(f"{EFFECT[sid]}_{result}" if result in ("ok", "fail") else f"bard_{result}")
        if result in ("ok", "fail", "beyond"):
            # the server's 5 s skill timer runs from the target answer, not the skill's use: counted from the use, 20-31 %
            # of the next tries live were refused (500118) and lost SKILL_RETRY_S each (docs/NOTES.md "Bard rates and
            # cooldowns live")
            self.skill_ready = max(self.skill_ready, now + SKILL_GAP_S)
        elif result == "immune":
            self.skill_ready = now + SKILL_RETRY_S   # no skill timer after it: live the next use went 1.1-3 s later
        if result == "ok":
            fx[EFFECT[sid]] = now + secs
            if sid != SKILL_DISCORD:
                fx["onto"] = second               # provoked onto it (None: pacified): spray_cone
            if second is not None:
                self.effects.setdefault(second, {}).update(calm=now + secs, onto=serial)
            if sid != SKILL_DISCORD:
                self.calm_ready = now + CALM_SUCCESS_S
            log(f"{what}: success ({secs:.0f} s)")
        elif result == "beyond":
            self.beyond.add((sid, type_key(name)))
            log(f"{what}: beyond our skill; not again at {type_key(name)} this run")
        elif result == "immune":
            fx["immune"] = now + BREAK_IMMUNE_S
            log(f"{what}: barding break immunity")
        elif result == "no_los":
            fx["los"] = now + LOS_BLOCK_S
            log(f"{what}: out of sight or reach")
        elif result == "calm_wait":
            self.calm_ready = now + SKILL_GAP_S
        else:
            log(f"{what}: failed")

    def jam(self, st, walking_out: bool = False) -> str | None:
        """Why we're in a jam, else None: two or more monsters attacking us within JAM_R, one when we're below
        --retreat-at, or (walking out to the gate) any monster in war mode within JAM_R of us."""
        me = st["world"]["self"]
        near = [a for a in self.h.attackers(st) if a["dist"] <= JAM_R]
        if len(near) >= 2:
            return f"{len(near)} on us within {JAM_R}"
        if near and me.get("hits") is not None and self.h.frac(me) < self.a.retreat_at:
            return f"{near[0]['name'] or 'one'} on us at {me['hits']}/{me.get('hits_max')} hits"
        if walking_out:
            v = self.view(st)
            war = [m for m in v.mobs if m["war"] and cheb(m["pos"], v.pos) <= JAM_R]
            if war:
                return f"walking out past {len(war)} in war mode within {JAM_R}"
        return None

    def area_peace(self, st, walking_out: bool = False) -> bool:
        """--peace, in a jam (Team.jam): Peacemaking with its cursor answered with ourselves, a 2 s pacify on each
        creature within AREA_PEACE_R that passes its check (TEXT_AREA_PEACE_OK). True when the skill went out."""
        now = time.monotonic()
        if not self.a.peace or self.no_instrument or now < self.skill_ready or now < self.calm_ready:
            return False
        why = self.jam(st, walking_out)
        if why is None:
            return False
        h = self.h
        h.doing("bard", f"Peacemaking around us: {why}")
        h.human.wait("hotkey")
        mark = len(h.link.events)
        h.link.act(actions.use_skill(SKILL_PEACE))
        self.count("area_peace")
        self.skill_ready = time.monotonic() + SKILL_RETRY_S
        cur = self._cursor(mark)
        if cur is not None and (cur := self._instrument(mark, cur)) is None:
            return True
        if cur is None:
            log(f"area peace ({why}): no target cursor")
            return True
        h.human.wait("hotkey_aim")
        st = h.state()
        if not h.cursor_still(st, cur):
            return True
        me = st["world"]["self"]
        mark2 = len(h.link.events)
        h.link.act(combat.target_self(cur, h.me(st), h.pos(st)[:3], me.get("body") or me.get("graphic")))
        h.wait_for(lambda s: any(e.get("ev") == "speech_heard" and (e.get("text") == TEXT_AREA_PEACE_OK or bard_answer(e))
                                 for e in h.link.events[mark2:]), ANSWER_WAIT_S)
        now = time.monotonic()
        ok = any(e.get("ev") == "speech_heard" and e.get("text") == TEXT_AREA_PEACE_OK for e in h.link.events[mark2:])
        self.skill_ready = now + SKILL_GAP_S
        self.calm_ready = now + (CALM_SUCCESS_S if ok else SKILL_GAP_S)
        log(f"area peace ({why}): " + ("some pacified for 2 s" if ok else "none pacified"))
        self.broke(mark)
        return True

    def song_due(self, st, only=None, renew_s: float | None = None) -> int | None:
        """--songs: the barding song to play now (SONG_ORDER, of `only` when given): one not running or ending within
        `renew_s` by song_left (None: SONG_RENEW_S, on the walk in those with under SONG_VISIT_RENEW_S left when it
        began). None: no song due, no instrument, or the skill or the songs' gap not ready."""
        now = time.monotonic()
        if not getattr(self.a, "songs", False) or self.no_instrument or now < self.song_ready or now < self.skill_ready:
            return None
        if renew_s is None:
            renew_s = SONG_RENEW_S
            if SONGS_ON_WALK and getattr(self.h, "walking_in", False):
                renew_s = max(renew_s, SONG_VISIT_RENEW_S - (now - self.h.walk_in_t))
        order = SONG_ORDER if SONG_PROVO_FIRST else (SKILL_DISCORD, SKILL_PEACE, SKILL_PROVO)
        return next((s for s in order if (only is None or s in only) and self.song_left(st, s, now) < renew_s), None)

    def song(self, st, only=None, renew_s: float | None = None) -> bool:
        """--songs: the barding song due (song_due), the skill at a ground tile beside us. True when the skill went
        out."""
        sid = self.song_due(st, only, renew_s)
        if sid is None:
            return False
        h = self.h
        what = f"Song of {SONG_NAMES[sid]}"
        h.doing("bard", what)
        h.human.wait("hotkey")
        mark = len(h.link.events)
        h.link.act(actions.use_skill(sid))
        self.count("song")
        self.song_ready = time.monotonic() + SONG_GAP_S          # whatever the answer: no retry storm
        self.skill_ready = time.monotonic() + SKILL_RETRY_S
        cur = self._cursor(mark)
        if cur is not None and (cur := self._instrument(mark, cur)) is None:
            return True
        if cur is None:
            log(f"{what}: no target cursor")
            return True
        h.human.wait("hotkey_aim")
        st = h.state()
        if not h.cursor_still(st, cur):
            log(f"{what}: the cursor went away")
            return True
        if BARD_LANDING:
            self.update(st)               # a cue heard while the cursor came up
        if h.leave_reason(st) or self.potion_first(st) or (BARD_LANDING and self.landing(st, h.pos(st))):
            h.cancel(cur)
            return True
        spot = self.song_spot(st)
        if spot is None:
            log(f"{what}: no floor tile within {SONG_SPOT_R} tiles in our sight; not singing here")
            h.cancel(cur)
            return True
        gx, gy, gz, graphic = spot
        h.link.act(actions.target_xyz(cur["cursor_id"], gx, gy, gz, graphic, cur.get("cursor_type") or 0))
        h.wait_for(lambda s: any(song_answer(e) or (e.get("ev") == "cliloc" and e.get("cliloc") in NO_LOS_CLILOCS)
                                 for e in h.link.events[mark:]), ANSWER_WAIT_S)
        got = next((a for a in (song_answer(e) for e in h.link.events[mark:]) if a), None)
        if got is None:
            unseen = any(e.get("ev") == "cliloc" and e.get("cliloc") in NO_LOS_CLILOCS for e in h.link.events[mark:])
            log(f"{what}: " + (f"({gx}, {gy}, {gz}) graphic 0x{graphic:04X} cannot be seen" if unseen else "no answer"))
        elif got[0] == "on":
            self.songs[got[1]] = time.monotonic() + SONG_S
            self.song_ready = time.monotonic() + SONG_GAP_S      # the server's gap runs from its answer, not our key
            self.count("song_on")
            log(f"{what}: playing for {SONG_S / 60:.0f} min")
        else:
            log(f"{what}: {got[0]}")
        self.broke(mark)
        h.human.wait("hotkey")
        return True

    def song_spot(self, st):
        """The ground to sing at -> (x, y, z, graphic), or None: the nearest tile 1-SONG_SPOT_R off (never our own) with a
        floor surface within SONG_SPOT_DZ of our z, in our sight (los.Sight, eye to that surface), named as the client
        names a click on it (ground_target): the floor static (its graphic and its own z), else the land (graphic 0). A
        target, not a step: a teleporter tile is fine. Live 2026-10-26 21:52-21:54 every song at a tile beside Logan with
        graphic 0 on Tidal Tomb's floor over the land got 500237 "Target cannot be seen."; the user's songs named the
        floor static (0x8C62 at -18, 0x50B1 at -16: 7 of 7 played), 1-4 tiles off. No map: our own tile's land, as
        before."""
        h = self.h
        walk = h.mover.walk_map(st)
        if walk is None:
            x, y, z = h.pos(st)[:3]
            return x, y, z, 0
        v = self.view(st)
        x, y, z = v.pos
        ring = sorted(((x + dx, y + dy) for dx in range(-SONG_SPOT_R, SONG_SPOT_R + 1)
                       for dy in range(-SONG_SPOT_R, SONG_SPOT_R + 1) if dx or dy), key=lambda t: (cheb(t, (x, y)), t))
        for tx, ty in ring:
            objs = walk.objects(tx, ty)
            stand = [o for o in objs if o[2] & pathfind.POF_SURFACE and abs(o[3] - z) <= SONG_SPOT_DZ]
            if not stand:
                continue
            top = min(stand, key=lambda o: abs(o[3] - z))
            if v.sight is not None and v.sight.point_blocked((x, y, z + los.EYE), (tx, ty, top[3])) is not None:
                continue
            if (named := ground_target(walk, tx, ty, top, objs)) is not None:
                return tx, ty, *named
        return None

    def song_left(self, st, sid: int, now: float) -> float:
        """Seconds the song still runs: the later of what we played (self.songs) and its buff on us
        (SONG_BUFF_ICONS, by the end the server gave it; one without an end counts as just begun). Live
        20261015_115604 the runner replayed all three songs on arrival though they ran from before it
        started (Discordance 702 s left)."""
        left = self.songs.get(sid, 0.0) - now
        world = st["world"]
        buffs = (world.get("buffs") or {}).get(f"0x{self.h.me(st):08X}") or {}
        b = buffs.get(str(SONG_BUFF_ICONS[sid])) or buffs.get(SONG_BUFF_ICONS[sid])
        if b is not None and not b.get("expired"):
            ends = b.get("ends_t")
            left = max(left, SONG_S if ends is None else ends - time.time())
        return left

    def pet_sight_step(self, serial: int) -> bool:
        """--winterlands, before an 'All Kill' at `serial`: no live pet's tile sees it (aggro.View.we_see, the server's
        targeting rule; a pet beside it counts as seeing it) while we do (the pets ignore the order: WL_SIGHT_STEPS'
        evidence) -> walk up to WL_SIGHT_STEPS to the tile sight_tile picks (it sees the target and the most tiles round
        it do, out of every area hit's reach and fire, off the melee of any other awake monster), then wait up to
        WL_SIGHT_WAIT_S for a pet to stand where it sees it. False when no pet sees it still (all_kill sends no order:
        WL_PET_SIGHT_ONLY), True otherwise (no judgement possible counts as seen)."""
        h = self.h
        st = h.link.last
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        if not WL_SIGHT_STEPS or v.walk is None or v.sight is None or m is None:
            return True
        live = [p for p in self.pets(st) if not p["dead"] and p.get("x") is not None]
        pets = [(p["x"], p["y"]) for p in live]

        def pet_sees(mm, pp) -> bool:
            return any(cheb(p, mm["pos"]) <= 1 or v.we_see(mm, p, combat.VIEW_RANGE) for p in pp)
        if not pets or pet_sees(m, pets) or not any(p["dist"] <= ALONE_R for p in live):
            # a pet sees it, or none is with us to follow the step (live 01:15:08 hunt-20261220-005701-ddc2: the pets
            # 11 off on a packed snow, two steps "so they do" and 2 s waits for nothing)
            return True
        if SIGHT_COMING and self.comes_free(st, serial):
            log(f"no pet sees the {m['kind']} 0x{serial:08X} at {m['pos'][:2]}, {cheb(v.pos, m['pos'])} off and coming "
                f"at us: no step nor wait for their sight")
            return False
        clear, fire = ClearOf(self.area_zone(st)), self.fire_tiles(st)
        awake = [o["pos"][:2] for o in v.mobs if o["war"] and o["serial"] != serial]
        # an awake target: never into its melee nor nearer it than here (live 01:25:11 hunt-20261220-005701-ddc2: the
        # step went beside the enforcer carving Logan and waited 2 s there; he died at 01:25:15)
        near_t = min(cheb(v.pos, m["pos"]), 3) if m["war"] else 0
        on_us = bool(h.attackers(st))

        def around(t):
            for d in range(8):
                n = v.walk.can_walk(t[0], t[1], t[2], d)
                if n is not None:
                    yield n
        best = sight_tile(self.tiles_within(v, WL_SIGHT_STEPS), lambda t: v.we_see(m, t, combat.VIEW_RANGE), around,
                          lambda t: clear(t) and t[:2] not in fire and not any(cheb(t, a) <= 1 for a in awake)
                          and cheb(t, m["pos"]) >= max(near_t, 2 if m["war"] else 0))
        what = f"{m['kind']} 0x{serial:08X} at {m['pos'][:2]}"
        if best is None:
            log(f"no pet sees the {what}, and no tile within {WL_SIGHT_STEPS} steps lets them")
            return not WL_PET_SIGHT_ONLY
        label = "so the pets see the target"
        log(f"no pet sees the {what} from where they stand: stepping to {best[:2]} so they do")
        self.count("pet_sight_moves")
        h.doing("reposition", f"Stepping to {best[0]},{best[1]} so the pets see {m['kind']}", best[:2])
        try:
            h.mover.walk_to(lambda: best[:2], 0, label, max_moves=2 * WL_SIGHT_STEPS, max_route=2 * WL_SIGHT_STEPS,
                            mobile_wait=0)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"pet sight step: {e}")

        def seen(s) -> bool:
            v2 = self.view(s)
            m2 = next((o for o in v2.mobs if o["serial"] == serial), None)
            return m2 is None or any(cheb((p["x"], p["y"]), m2["pos"]) <= 1
                                     or v2.we_see(m2, (p["x"], p["y"]), combat.VIEW_RANGE)
                                     for p in self.pets(s) if not p["dead"] and p.get("x") is not None)
        if on_us:
            # no standing still with a monster on us: the command goes at once, if a pet sees it now
            return seen(h.link.last) or not WL_PET_SIGHT_ONLY
        hit = self.wait_cut(serial)
        if h.wait_for(lambda s: seen(s) or hit(s), WL_SIGHT_WAIT_S) is None:
            log(f"pet sight step: still no pet sees the {what} after {WL_SIGHT_WAIT_S:.0f} s")
            return not WL_PET_SIGHT_ONLY
        if (why := hit(h.link.last)) and not seen(h.link.last):
            self.count("sight_wait_cuts")
            log(f"pet sight step: {why}; no more waiting")
            return False
        return True

    def comes_free(self, st, serial: int) -> bool:
        """`serial` is on us or coming at us and no live pet is on it (free_threats)."""
        return any(t[1] == serial for t in self.free_threats(st))

    def wait_cut(self, serial: int):
        """SIGHT_COMING: a fn(state) -> why a wait of an 'All Kill' at `serial` ends now, else None: a number on us or a
        mechanical charge since this call, or the target awake within SIGHT_NEAR_R. In the Winterlands alone: in the
        dungeons no live moment asks for it, and it cost a step out of an executioner's wind-up (nightly 2026-12-26,
        test_ossuary_execution_step)."""
        st0 = self.h.link.last
        least = [st0["world"]["self"].get("hits") if st0 is not None else None]

        def cut(st):
            if not SIGHT_COMING or not getattr(self.a, "winterlands", None):
                return None
            self.update(st)
            if self.shock is not None:
                return "a mechanical charge on us"
            hits = st["world"]["self"].get("hits")
            if hits is not None and least[0] is not None and hits < least[0]:
                return f"hit, {least[0]} -> {hits}"
            least[0] = hits if hits is not None else least[0]      # healed meanwhile: from there
            m = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
            if m.get("x") is not None and (m.get("flags") or 0) & aggro.WAR \
                    and cheb(self.h.pos(st), (m["x"], m["y"])) <= SIGHT_NEAR_R:
                return f"the target awake {cheb(self.h.pos(st), (m['x'], m['y']))} off"
            return None
        return cut

    def behind_pets(self, st, serial: int) -> bool:
        """A step (up to WL_SIGHT_STEPS) to the pets' far side of `serial`, one coming at us that no pet sees: a tile with
        a live pet nearer it than we are, no nearer it than here, --vet-range or less from the pets, out of the area hits,
        the awake melee and fire, the fewest idle eyes, the fewest steps. Not with a pet nearer it already, nor held.
        True when we walked."""
        h, v = self.h, self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p["dist"] <= self.a.vet_range + 2]
        if m is None or v.walk is None or not pets or h.mover.held(st):
            return False
        c, near = m["pos"][:2], min(cheb(p, m["pos"]) for p in pets)
        here = cheb(v.pos, c)
        if near < here:
            return False
        clear, fire = ClearOf(merge_zones(self.area_zone(st), self.melee_zone(st))), self.fire_tiles(st)
        ok = [(round(v.stand_score(t)), k, t) for t, k in self.tiles_within(v, WL_SIGHT_STEPS).items()
              if k and cheb(t, c) > max(near, here - 1) and t[:2] not in fire and clear(t)
              and all(cheb(t, p) <= self.a.vet_range for p in pets)]
        if not ok:
            return False
        to, label = min(ok)[-1], "to the pets' far side"
        h.doing("reposition", f"Stepping to {to[0]},{to[1]}, the pets between us and {m['kind']}", to[:2])
        self.count("behind_pets")
        log(f"{label} of the {m['kind']} 0x{serial:08X} coming at us {here} off: {to[:2]}")
        try:
            h.mover.walk_to(lambda: to[:2], 0, label, urgent=True, max_moves=2 * WL_SIGHT_STEPS,
                            max_route=2 * WL_SIGHT_STEPS, mobile_wait=0, stop=self.spray_stop)
        except Abort as e:
            if not str(e).startswith(label):
                raise
            log(f"{label}: {e}")
        return True

    def not_ours(self, serial: int) -> bool:
        """An ally's or a hands-off player's monster (HuntLoop.call_off; user 2026-12-21: "call off even if they come
        attack our mob"), not hitting Logan (THEIRS_ON_US; HuntLoop.leave_to_them): no 'All Kill' at it from any rule."""
        h = self.h
        return serial in getattr(h, "theirs", ()) and h.leave_to_them(serial) and not (THEIRS_ON_US and serial in {
            serial_of(a["serial"]) for a in h.attackers(h.link.last)})

    def strikes_us(self, st, serial: int) -> bool:
        """`serial` is awake and we stand in the reach of its hit on everyone near it (area_r)."""
        mob = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
        kind = type_key((st["world"].get("labels") or {}).get(f"0x{serial:08X}") or mob.get("name"))
        if mob.get("x") is None or not self.still_hits(serial, mob, kind):
            return False
        r = self.area_r.get(kind)
        return r is not None and cheb(self.h.pos(st), (mob["x"], mob["y"])) < r

    def their_strike(self, st, serial: int) -> bool:
        """strikes_us by one an ally or a hands-off player fought (HuntLoop.theirs_strikes makes it ours meanwhile)."""
        return serial in getattr(self.h, "theirs", ()) and self.strikes_us(st, serial)

    def all_kill(self, serial: int, player: bool = False, settle: bool = True):
        """'All Kill' and the target cursor answered with `serial` (a mob already on us; `player`: a player attacking
        us, HuntLoop.pets_on_attacker). `settle` False: no wait for a "cannot be seen" answer (area_kill: the walk off
        the pets goes at once); kill_order_over reads it in a later tick (kill_answer)."""
        h = self.h
        if not player and self.not_ours(serial):
            log(f"no 'All Kill' at 0x{serial:08X}: {getattr(h, 'ally_fought', {}).get(serial, 'another player')}'s fight")
            return
        if getattr(self.a, "winterlands", None) and not player:
            st0 = h.link.last
            if not self.heard(st0):
                self.count("wl_unheard_kills")
                log(f"no 'All Kill' at 0x{serial:08X}: no pet within {WL_UNHEARD_R} to hear it; back to them first")
                self.rejoin(st0)
                return
            kind = type_key((st0["world"].get("labels") or {}).get(f"0x{serial:08X}")
                            or (st0["world"]["mobiles"].get(f"0x{serial:08X}") or {}).get("name"))
            if kind in winterlands.NO_SCORE:
                maker = self.brood_maker(st0, serial, kind)
                if maker is None:
                    log(f"no 'All Kill' at the {kind} 0x{serial:08X}: a brood that dies with its "
                        f"{winterlands.BROOD_MAKER.get(kind, 'maker')}, none of which is in sight")
                    return
                log(f"'All Kill' at the {winterlands.BROOD_MAKER[kind]} 0x{maker:08X}, not its {kind} 0x{serial:08X}")
                serial = maker
            if WL_PETS_FOE_GUARD and self.on_pets(st0, serial) and not self.their_strike(st0, serial):
                # (STRIKE_KILL's gets the 'All Kill': the pets hold it where it is while the stand-off takes us off)
                # already fighting the pets: no new 'All Kill', 'All Guard Me' (user 2026-12-20: "If a mob is aggo'd on
                # the pets we don't need to issue a new 'All Kill' for it, we just need 'All Guard Me'")
                if time.monotonic() - self.guard_t >= GUARD_REPEAT_S:
                    log(f"0x{serial:08X} is on the pets already: 'All Guard Me', no 'All Kill'")
                    self.count("wl_pets_foe_guards")
                    self.guard()
                return
            if settle:
                now = time.monotonic()
                if self.pets_unseen(st0, serial, now):
                    return                # just found unseen by the pets: no step nor order again yet
                if not self.pet_sight_step(serial):
                    free = SIGHT_COMING and self.comes_free(h.link.last, serial)
                    if free and max(self.kill_t.values(), default=-1e9) > self.guard_t:
                        self.guard_t = -1e9      # an 'All Kill' went out after the last one: no repeat gap
                    self.pet_unseen_t[serial] = time.monotonic()
                    self.count("wl_unseen_no_kill")
                    if (free or any(serial_of(a["serial"]) == serial for a in h.attackers(h.link.last))) \
                            and time.monotonic() - self.guard_t >= GUARD_REPEAT_S:
                        log(f"no 'All Kill' at 0x{serial:08X}: no pet sees it (they ignore the order); it "
                            f"{'comes at' if free else 'hits'} us: 'All Guard Me'")
                        self.guard()
                    else:
                        log(f"no 'All Kill' at 0x{serial:08X}: no pet sees it (they ignore the order)")
                    if free and self.shock is None:
                        self.behind_pets(h.link.last, serial)
                    return
        now = time.monotonic()
        if now - self.kill_t.get(serial, -1e9) < KILL_REPEAT_S:
            self.kill_tries[serial] = self.kill_tries.get(serial, 1) + 1    # wl_kill_due's retries
            log(f"'All Kill' at 0x{serial:08X} again, {now - self.kill_t[serial]:.0f} s after the last with no pet on "
                f"it (try {self.kill_tries[serial]} of {WL_KILL_TRIES})")
        else:
            self.kill_tries[serial] = 1
        self.kill_t[serial] = now
        mob = (h.link.last["world"]["mobiles"].get(f"0x{serial:08X}") or {})
        h.doing("pets", f"Sending the pets at {mob.get('name') or hex(serial)}", (mob.get("x"), mob.get("y")), serial)
        mark = len(h.link.events)
        self.say("all kill")
        cur = self._cursor(mark, shock=SIGHT_COMING)
        if cur is None:
            log("'All Kill': no target cursor")
            self.kill_t[serial] = time.monotonic() - KILL_REPEAT_S + KILL_NO_CURSOR_S    # none went out: again soon
            return
        if not self._aim(cur, serial, combat.VIEW_RANGE, player=player):
            return
        self.count("kill_commands")
        if not settle or self.order_cover or type_key(mob.get("name")) in SPRAY_ORDER:   # out of its cone, its shot at once
            self.kill_order, self.kill_mark = serial, (mark, time.monotonic())
            self.kill_slept = not (mob.get("flags") or 0) & aggro.WAR
            self.kill_seen = (serial, (mob["x"], mob["y"]), time.monotonic()) if mob.get("x") is not None else None
            return
        sent, hit = time.monotonic(), self.wait_cut(serial)
        h.wait_for(lambda s: any(e.get("ev") == "cliloc" for e in h.link.events[mark:]) or hit(s), KILL_ANSWER_S)
        if not self.kill_answer(serial, mark):
            # the pets on it, guarding no more (kill_order_over); the wait cut short: its answer read there
            self.kill_order = serial
            self.kill_mark = (mark, sent) if time.monotonic() - sent < KILL_ANSWER_S and SIGHT_COMING else None
            if mob.get("x") is not None and self.kill_wait(serial, mob):
                self.kill_seen = (serial, (mob["x"], mob["y"]), time.monotonic())

    def heard(self, st, at=None) -> bool:
        """A live pet in view stands near enough to `at` (None: here) to take a spoken command (WL_UNHEARD_R), or none is
        left alive to go back to (rejoin has nowhere to walk)."""
        at = at or self.h.pos(st)
        return not WL_UNHEARD_R or not any(s not in self.dead_since for s in self.roster) \
            or any(not p["dead"] and cheb((p["x"], p["y"]), at) <= WL_UNHEARD_R for p in self.pets(st))

    def on_pets(self, st, serial: int) -> bool:
        """`serial` fights the pets: in war mode with a live pet within PET_NEAR of it, that pet or it hurt within
        ENGAGED_S. Not one shooting a pet from range: no pet is at it, and 'All Kill' sends them (lone_fight's ranged
        case, user 2026-12-18)."""
        mob = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
        if mob.get("x") is None or not (mob.get("flags") or 0) & aggro.WAR:
            return False
        now = time.monotonic()
        hurt = self.h.hurt_t
        at = (mob["x"], mob["y"])
        if any(not p["dead"] and p.get("x") is not None and cheb((p["x"], p["y"]), at) <= PET_NEAR
               and (now - hurt.get(p["serial"], -1e9) <= ENGAGED_S or now - hurt.get(serial, -1e9) <= ENGAGED_S)
               for p in self.pets(st)):
            return True
        return False

    def on_us_guard(self, st) -> bool:
        """A monster hitting us with no live pet beside it (WL_HELD_R) gets the pets by 'All Guard Me' at once, before any
        step: on guard they defend us, off a kill order elsewhere (--winterlands: one hitting us from its melee reach,
        a pet near it or not, below). Live
        2026-12-20 18:23:15-29 (hunt-20261220-181235-82bb, Time Dungeon level 1): a greater earth elemental on Logan
        while the pets fought another on 'All Kill' (18:23:08), the walks to a hurt pet and the stand-offs went on
        with it at 1-2 off, no 'All Guard Me', 93 -> 0 in 16 s (user: "Logan was just walking around while being killed
        by a GEE and didn't say 'All Guard Me'"). Not within GUARD_REPEAT_S of the last (guard)."""
        if not ON_US_GUARD:
            return False
        wl = getattr(self.a, "winterlands", None)
        if wl and not WL_ON_US_GUARD:
            return False
        h = self.h
        mobs = st["world"]["mobiles"]
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"] and p.get("x") is not None]
        if not pets:
            return False
        me = h.pos(st)
        for a in h.attackers(st):
            s = serial_of(a["serial"])
            m = mobs.get(f"0x{s:08X}")
            if m is None or m.get("x") is None:
                continue
            beside = any(cheb(p, (m["x"], m["y"])) <= WL_HELD_R for p in pets)
            now = time.monotonic()
            if wl:
                # Winterlands: one hitting us from its melee reach gets 'All Guard Me' though a pet is near it, and the
                # spacing walks on away from it (user 2026-12-20: "He should 'All Guard Me' and keep moving away from
                # the attacking mob"; live 21:40:49-21:41:06 hunt-20261220-212737-ca6e: an enforcer carved Logan 13 s
                # under an 'All Kill' the pets 2-3 off it hadn't finished, three bleeds stacked, dead). Not one a pet
                # beside it is on by our 'All Kill'
                # held where we stand (a web, vines): no step can take us off it, so the guard goes whatever the pets
                # were sent at (live 2026-12-23 01:03:45-56: webbed beside an arctic arachnid under our 'All Kill', no
                # guard, 87 -> 0)
                if cheb(me, (m["x"], m["y"])) > aggro.melee_reach(type_key(m.get("name"))) \
                        or (beside and self.kill_order == s and not h.mover.held(st)):
                    continue
            else:
                if beside:
                    continue
                if self.kill_order == s and now - self.kill_t.get(s, -1e9) < KILL_REPEAT_S:
                    continue              # the pets were sent at it just now: on their way
            if now - self.guard_t < GUARD_REPEAT_S:
                return False
            log(f"{m.get('name') or 'a monster'} 0x{s:08X} hitting us {cheb(me, (m['x'], m['y']))} off, "
                f"{'the pets not finishing it' if wl and beside else 'no pet beside it'}: 'All Guard Me' before any step")
            self.count("on_us_guards")
            return self.guard()
        return False

    def wl_on_us_kill(self, st) -> bool:
        """--winterlands: a monster hitting us or coming at us that no pet is on (free_threats) gets 'All Kill' at once,
        before any step (spacing, duck, reposition): both pets (user 2026-12-19: "splitting our dps doesn't help").
        Simulator 2026-12-19 seed 24 (the live 17:31 death's layout: the run-out's end by
        two tree spirits and two tundra shamans): 8 s of "duck", "keeping off the tank" and "to a better tile" with the
        tree spirits on him and no command at them, dead; in a dungeon fight() waits KILL_AFTER_S for the guarding pets
        to take it. The nearest such attacker; not one 'All Kill' went at within KILL_REPEAT_S, nor one "cannot be
        seen" from here."""
        if not getattr(self.a, "winterlands", None):
            return False
        now = time.monotonic()
        threats_ = self.free_threats(st)
        free = [f for f in threats_ if self.wl_kill_due(st, f[1], f[2], now) and not self.not_ours(f[1])]
        if not free:
            # one hitting us that WL_KILL_TRIES 'All Kill's in a row didn't bring a pet to: 'All Guard Me', the guard's
            # own rule (a guarding pet takes on what hits us), and the next tick's rejoin walks us to them
            spent = [f for f in threats_ if f[3] and self.kill_tries.get(f[1], 0) >= WL_KILL_TRIES
                     and now - self.kill_t.get(f[1], -1e9) >= WL_KILL_RETRY_S]
            if spent and self.guard():
                d, s, m, _ = spent[0]
                log(f"the {m.get('name') or 'monster'} 0x{s:08X} hits us {d} off and {WL_KILL_TRIES} 'All Kill's "
                    f"brought no pet to it: 'All Guard Me'")
                self.count("wl_kill_failed_guard")
                return True
            return False
        d, s, m, hitting = min(free, key=lambda f: (not f[3], f[0]))
        if WL_CLOSING_R and not hitting and self.kill_order not in (None, s) \
                and any(f[1] == self.kill_order for f in threats_) \
                and now - self.kill_t.get(self.kill_order, -1e9) < WL_KILL_RETRY_S:
            return False                  # the pets on their way to another one coming: that one first
        what = f"the {m.get('name') or 'monster'} 0x{s:08X} {'hitting us' if hitting else 'coming at us'} {d} off"
        if self.h.skip.pop(s, None) is not None:
            # on its way to us: its pass-over is void (pick_target's rule for attackers), else kill_order_over read the
            # order as dropped a second later and said 'All Guard Me' (live 00:02:25-26, the overseer skipped at 00:02:22)
            log(f"the passed-over {m.get('name') or 'monster'} 0x{s:08X} comes at us: its pass-over ends")
        log(f"'All Kill' at {what}, the pets not on it (Winterlands: before any step)")
        if not hitting:
            self.count("wl_intercepts")
        self.all_kill(s)
        return True

    def wl_root_keep(self, st) -> bool:
        """--winterlands: out of the reach of an awake monster that roots one of us at random (aggro.root_reach: the
        arctic arachnid's web, 10) while no live pet is on it (none within ALONE_R) and we are the nearest of us to it:
        back off to WL_ROOT_MARGIN beyond its reach, toward the pets (retreat_tile), so it comes to them and a web on
        us leaves it far off. Not while held (a step would be denied). Live 2026-12-23 01:03:40-56
        (hunt-20261222-233635-3153): the patrol stopped 12 off an arachnid, 'All Kill' (no pet went), its web held
        Logan at ~8 off, it walked up and its bites (50-60, kb) took 87 -> 0 in 7 s where he stood."""
        if not WL_ROOT_KEEP or not getattr(self.a, "winterlands", None):
            return False
        h, now = self.h, time.monotonic()
        if now - self.root_keep_t < WL_ROOT_KEEP_REPEAT_S or h.mover.held(st):
            return False
        v = self.view(st)
        pets = [p for p in v.pets]
        if not pets:
            return False
        near = []
        for m in v.mobs:
            reach = aggro.root_reach(m["kind"])
            if not reach or not m["war"] or m["serial"] in h.dead or m["serial"] in getattr(h, "theirs", ()):
                continue
            d = cheb(m["pos"], v.pos)
            if d >= reach + WL_ROOT_MARGIN or any(cheb(p, m["pos"]) <= ALONE_R for p in pets) \
                    or min(cheb(p, m["pos"]) for p in pets) < d:
                continue
            near.append((d, m, reach))
        if not near:
            return False
        d, m, reach = min(near, key=lambda t: t[0])
        to = self.retreat_tile(st, [m["pos"]], r=reach + WL_ROOT_MARGIN)
        if to is None:
            return False
        self.root_keep_t = now
        log(f"the awake {m['kind']} 0x{m['serial']:08X} {d} off roots from {reach} and no pet is on it: back to "
            f"{to[:2]}, {reach + WL_ROOT_MARGIN}+ off it by the pets")
        self.count("wl_root_keeps")
        try:
            h.mover.walk_to(lambda: to[:2], 0, "off the web's reach", urgent=True, max_moves=3 * (reach + WL_ROOT_MARGIN),
                            max_route=3 * (reach + WL_ROOT_MARGIN), mobile_wait=0)
        except Abort as e:
            if not str(e).startswith("off the web's reach"):
                raise
            log(f"off the web's reach: {e}")
        return True

    def free_threats(self, st) -> list:
        """[(tiles, serial, mobile, hitting)]: the monsters on us that no live pet is on (none within ALONE_R of it):
        HuntLoop.attackers (hitting), and under --winterlands an awake one within WL_INCOMING_R coming at us (not
        hitting yet; not one that pays nothing, winterlands.NO_SCORE). Not one "cannot be seen" from here (kill_unseen).
        The pets near it is the test, not `engaged`: one hit on the slush at 22:24:01 (live hunt-20261219-221815-f2ba)
        made it engaged (a pet within PET_REACH 12) for 10 s while no pet went near it."""
        h, now = self.h, time.monotonic()
        mobs = st["world"]["mobiles"]
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        pos = h.pos(st)
        out, seen = [], set()

        def free(m, r=ALONE_R) -> bool:
            return not any(cheb(p, (m["x"], m["y"])) <= r for p in pets)
        labels = st["world"].get("labels") or {}
        wl = getattr(self.a, "winterlands", None)
        near_by = self.closing(st, now) if wl and WL_CLOSING_R else ()
        for a in h.attackers(st):
            s = serial_of(a["serial"])
            m = mobs.get(f"0x{s:08X}")
            seen.add(s)
            if m is None or m.get("x") is None or not free(m, WL_HELD_R if wl else ALONE_R) \
                    or self.kill_unseen(st, s, now):
                continue
            if wl and type_key(labels.get(f"0x{s:08X}") or m.get("name")) in winterlands.NO_SCORE:
                continue                  # a brood on us: its maker is the pets' (all_kill redirects any 'All Kill')
            out.append((cheb(pos, (m["x"], m["y"])), s, m, True))
        if getattr(self.a, "winterlands", None):
            v = self.view(st)
            for vm in v.mobs:
                s = vm["serial"]
                if s in seen or not vm["war"] or vm["never"] or vm["kind"] in winterlands.NO_SCORE \
                        or (cheb(vm["pos"], pos) > WL_INCOMING_R and s not in near_by) \
                        or not v.we_see(vm, v.pos, combat.VIEW_RANGE):
                    # one behind a wall isn't on its way to us yet, and 'All Kill' at it is "Target cannot be seen."
                    # (live 23:23:30, a workshop worker 4 off through the wall)
                    continue
                m = mobs.get(f"0x{s:08X}")
                if m is None or m.get("x") is None or not free(m) or self.kill_unseen(st, s, now):
                    continue
                if s in getattr(h, "theirs", ()) or h.ally_fight(st, m, s) is not None:
                    continue              # an ally's or a hands-off player's fight, not on us yet: theirs
                out.append((cheb(pos, (m["x"], m["y"])), s, m, False))
        return out

    def closing(self, st, now: float) -> set:
        """The serials of the awake monsters within WL_CLOSING_R of us that came WL_CLOSING_BY or more tiles nearer by their
        own steps (measured to where we stand now) within WL_CLOSING_S, no live pet as near to them as we are."""
        pos, out, looks = self.h.pos(st)[:2], set(), {}
        pets = [(p["x"], p["y"]) for p in self.pets(st) if not p["dead"]]
        for key, m in st["world"]["mobiles"].items():
            s = serial_of(key)
            if s in self.roster or s in self.h.dead or m.get("x") is None or not (m.get("flags") or 0) & aggro.WAR \
                    or not m.get("notoriety") in combat.ATTACKABLE_NOTORIETY:
                continue
            at = (m["x"], m["y"])
            if (d := cheb(at, pos)) > 2 * WL_CLOSING_R:
                continue
            looks[s] = [x for x in self.closing_at.get(s, ()) if now - x[0] <= WL_CLOSING_S] + [(now, at)]
            if d <= WL_CLOSING_R and max(cheb(t, pos) for _, t in looks[s]) - d >= WL_CLOSING_BY \
                    and not any(cheb(p, at) <= d for p in pets):
                out.add(s)
        self.closing_at = looks
        return out

    def brood_maker(self, st, serial: int, kind: str) -> int | None:
        """The nearest monster of the brood `serial`'s maker kind (winterlands.BROOD_MAKER) within WL_KILL_R of it, in
        our sight; None."""
        want = winterlands.BROOD_MAKER.get(kind)
        mob = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
        if want is None or mob.get("x") is None:
            return None
        v = self.view(st)
        near = [(cheb(m["pos"], (mob["x"], mob["y"])), m["serial"]) for m in v.mobs
                if m["kind"] == want and cheb(m["pos"], (mob["x"], mob["y"])) <= WL_KILL_R
                and v.we_see(m, v.pos, combat.VIEW_RANGE)]
        return min(near)[1] if near else None

    def wl_kill_due(self, st, serial: int, mob: dict, now: float) -> bool:
        """--winterlands: an 'All Kill' at `serial` may go now: none within KILL_REPEAT_S, or the last one WL_KILL_RETRY_S
        ago with no live pet within ALONE_R of it since (the pets didn't take it), at most WL_KILL_TRIES within
        KILL_REPEAT_S. Live 2026-12-20 00:02:07-25 (hunt-20261219-235642-dccf): 'All Kill' at a winterlands overseer 3
        off, the pets stayed by Logan, and the next 'All Kill' only 18 s later."""
        last = self.kill_t.get(serial, -1e9)
        if now - last >= KILL_REPEAT_S:
            return True
        if self.kill_tries.get(serial, 1) >= WL_KILL_TRIES:
            return False
        live = [cheb((p["x"], p["y"]), (mob["x"], mob["y"])) for p in self.pets(st) if not p["dead"]]
        if not live or min(live) <= ALONE_R:
            return False
        # the pets' walk to it first: WL_KILL_RETRY_S plus WL_KILL_RETRY_TILE_S a tile they still have to go (live
        # 00:20:00-06, hunt-20261220-001523-cb8c: a worker 9 off, 'All Kill' again at 3 and 6 s while they walked;
        # they had it at 00:20:13 and killed it at 00:20:23)
        return now - last >= WL_KILL_RETRY_S + WL_KILL_RETRY_TILE_S * (min(live) - ALONE_R)

    def seen(self, st, serial: int) -> bool:
        """We see `serial` from where we stand by the server's targeting rule (aggro.View.we_see within
        combat.VIEW_RANGE); True for one not in the view (no sight to judge by)."""
        v = self.view(st)
        m = next((m for m in v.mobs if m["serial"] == serial), None)
        return m is None or v.we_see(m, v.pos, combat.VIEW_RANGE)

    def free_stop(self, st) -> str | None:
        """--winterlands: a walk's stop: a monster on us or coming at us that no pet is on (free_threats), so the tick
        sends the pets first (wl_on_us_kill). The step off the tank walked on into the slush, -40 and -27, and 'All Kill'
        waited for the walk's end (live hunt-20261219-221815-f2ba 22:24:15-21). Not in a dungeon: there fight's rules
        wait KILL_AFTER_S for the guarding pets, and a stopped walk would only start again."""
        if not getattr(self.a, "winterlands", None):
            return None
        now = time.monotonic()
        f = [t for t in self.free_threats(st) if self.wl_kill_due(st, t[1], t[2], now)]
        if f:
            d, s, m, hitting = min(f, key=lambda t: t[0])
            return f"the {m.get('name') or 'monster'} 0x{s:08X} {'on us' if hitting else 'coming at us'}, no pet on it"
        return None

    def grip_kill(self, st) -> bool:
        """GRIP_KILL: a grip line (GRIPPERS) within GRIP_S: 'All Kill' at the gripper, the nearest monster of the line's
        kinds within GRIP_R of us, else the nearest attackable monster within 1. Once a grip; not with no live pet
        within COMMAND_R, nor at one an 'All Kill' went at within KILL_REPEAT_S. True when it went."""
        if not GRIP_KILL or self.grip is None:
            return False
        (t, kinds), self.grip = self.grip, None
        h, now = self.h, time.monotonic()
        if now - t > GRIP_S or not any(not p["dead"] and p["dist"] <= COMMAND_R for p in self.pets(st)):
            return False
        world, pos = st["world"], h.pos(st)
        labels = world.get("labels") or {}
        near = []
        for key, m in world["mobiles"].items():
            s = serial_of(key)
            if s == h.me(st) or s in self.roster or m.get("x") is None or s in h.dead \
                    or not combat.attackable(world, key)[0]:
                continue
            kind, d = type_key(labels.get(key) or m.get("name")), cheb(pos, (m["x"], m["y"]))
            if d <= (GRIP_R if kind in kinds else 1):
                near.append((kind not in kinds, d, s, kind))
        if not near:
            return False
        _, d, s, kind = min(near)
        if now - self.kill_t.get(s, -1e9) < KILL_REPEAT_S:
            return False
        log(f"gripped by the {kind or 'monster'} 0x{s:08X} {d} off: 'All Kill' at it")
        self.count("grip_kills")
        self.all_kill(s)
        return True

    def kill_answer(self, serial: int, mark: int) -> bool:
        """A "cannot be seen" answer to the 'All Kill' at `serial` among the link's events from `mark`: not again from
        here while it stays put (kill_unseen). True when it came."""
        h = self.h
        if not any(e.get("ev") == "cliloc" and e.get("cliloc") in NO_LOS_CLILOCS for e in h.link.events[mark:]):
            return False
        fx = self.effects.setdefault(serial, {})
        fx["los"] = time.monotonic() + LOS_BLOCK_S
        fx["los_at"] = self.sight_pair(h.link.last, serial)
        log(f"'All Kill' at 0x{serial:08X}: cannot be seen; not again from here while it stays put")
        return True

    def sight_pair(self, st, serial: int):
        """(our tile, `serial`'s tile): what a "cannot be seen" answer holds for (kill_unseen)."""
        mob = st["world"]["mobiles"].get(f"0x{serial:08X}") or {}
        return tuple(self.h.pos(st)[:2]), (mob.get("x"), mob.get("y"))

    def pets_unseen(self, st, serial: int, now: float) -> bool:
        """--winterlands: no pet saw `serial` at an 'All Kill' (all_kill) within WL_PET_UNSEEN_S, and none does yet (one
        beside it counts as seeing it): no order at it, the pets ignore it."""
        if not WL_PET_SIGHT_ONLY or now - self.pet_unseen_t.get(serial, -1e9) >= WL_PET_UNSEEN_S:
            return False
        v = self.view(st)
        m = next((o for o in v.mobs if o["serial"] == serial), None)
        return m is None or not any(cheb(p, m["pos"]) <= 1 or v.we_see(m, p, combat.VIEW_RANGE) for p in v.pets)

    def kill_unseen(self, st, serial: int, now: float) -> bool:
        """'All Kill' at `serial` would be answered "Target cannot be seen." again: within LOS_BLOCK_S of that answer,
        and after it while neither we nor it have moved off the tiles the server refused it from. Live 2026-10-23
        23:29:47 and 23:29:59 (hunt-20261023-220741-f118): a reanimated daemon at (5240, 700) on Logan at (5241, 693)
        behind a wall, refused twice, the second as soon as LOS_BLOCK_S ran out (user: "keeps trying to 'All Kill' a
        reanimated demon that is not in line of sight").
        --winterlands, also while all_kill would send nothing: no pet sees it (pets_unseen), or it is on the pets
        and their 'All Guard Me' went within GUARD_REPEAT_S. The rules asking go on to something else then (the walk
        toward it, the wait, a bard skill). Live hunt-20261224-143106-ff17 14:44:14-33: "'All Kill' at a tree spirit"
        ~40 times a second with nothing sent, Logan standing 12 off it for 19 s till it was dropped; the same spin under
        four rules' lines in most sessions since 2026-12-22. And one all_kill refuses as an ally's (not_ours), or a brood
        with its maker out of sight: hunt-20261225-113638-d3eb 12:20:46-12:21:25, FlUOrencePugh alone on an overseer the
        pets had been called off: lone_fight's "'All Kill' at it" and "Lord Lutabor's fight" ~40 times a second, for 39 s
        no step and no other target, only vet channels."""
        if self.not_ours(serial):
            return True
        if getattr(self.a, "winterlands", None):
            key = f"0x{serial:08X}"
            kind = type_key((st["world"].get("labels") or {}).get(key)
                            or (st["world"]["mobiles"].get(key) or {}).get("name"))
            if kind in winterlands.NO_SCORE and self.brood_maker(st, serial, kind) is None:
                return True
        if self.pets_unseen(st, serial, now) or (getattr(self.a, "winterlands", None) and WL_PETS_FOE_GUARD
                                                 and now - self.guard_t < GUARD_REPEAT_S and self.on_pets(st, serial)
                                                 and not self.their_strike(st, serial)):
            return True
        fx = self.effects.get(serial, {})
        at = fx.get("los_at")
        if at is None:
            return fx.get("los", 0) >= now
        if at == self.sight_pair(st, serial):
            return True
        # moved off the refused tiles and in our sight now: no longer blocked, LOS_BLOCK_S or not (live 2026-12-20
        # 09:11:25-36, hunt-20261220-085944-860d: an enforcer refused behind the workshop wall came round and carved
        # Logan from 1 off for 6 s with no 'All Kill' at it; the bleed killed him at 09:11:41)
        return fx.get("los", 0) >= now and not self.seen(st, serial)
