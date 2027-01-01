# Nightly TODOs

Questions and jobs for the nightly sim review (`harness/nightly_review.py`, the skill `nightly-sim-review`): what a
day's session could not settle because the captures didn't hold the evidence yet, or work that should wait for more
of them. The review reads this file on every night it runs (a night with dungeon time), runs each open item's look
over the captures, and acts on it or records what it found (the skill's "Day TODOs"). Its report's `TODOs:` line and
the orchestrator's `TODOs open: N` line in the Seer chat say where each stands.

**Delivery is through `main`.** The review's worktree is made from the main checkout's `main`: an item reaches it
once its commit is there. An item on an unmerged branch is not delivered.

## Adding an item

Any session, on the user's word or on its own finding. Under "Open", a heading `### <id>: <title>` (the id lowercase
with dashes, unique in this file, never reused) and these fields, each a list item:

- **Added**: the date and whose word or which finding it is (quote the user where they said it).
- **Where**: the scenario, levels and creature types it concerns. The review takes the item up on a night whose
  digest has runner or manual stretches in that scenario; `any` for an item not tied to a dungeon.
- **Question**: what is not known, in a sentence or two.
- **Until then**: what the code and data assume meanwhile, and where that is written (file, key).
- **Look**: how to find the evidence: the tool and its full invocation, or the events to scan for. Enough to run
  without the session that wrote it.
- **Decide**: the count of observations that settles it, and the change to make for each answer (file, key, test,
  docs). An item the review may gather evidence for but not act on says "report only".
- **Evidence so far**: dated lines, one per night that found something new (tags, counts). "none" at first.

Keep an item to what a headless agent can do alone in one night: read-only on the store and the game, a look that
runs in minutes. **Nobody answers at night** (user 2026-12-15: "the nightly runner is headless at 4am so I'm not
around to answer questions. I want it to use its best judgement and then report what it actually did"). So an item
never waits on a question to the user. Where the evidence leaves a choice open, the review makes the call a careful
player would, inside AGENTS.md's constraints and ANTICHEAT.md, and acts. Its report says what it did, why, and how to
undo it. A question the captures at hand already answer is no item: answer it in the session. A closed item
moves to "Done" with the date, the answer and its counts; it is never deleted.

## Open

### black-ice-order-from-the-edge: FIX: 'All Kill' at an idle black ice from inside the cone it is about to fire down

- **Added**: 2026-12-25, the main session, from the Seer's report of hunt-20261225-113638-d3eb 11:59:28 (-72, 100 -> 28).
- **Where**: winterlands; black ice (`SPRAY_ORDER`).
- **Question**: whom does it aim its first wave at? Until that is known no order tile can be chosen.
- **Tried 2026-12-25, evening (main session), not kept; read this before the rest, whose (a) is wrong:**
  - It doesn't simply face the pets. Of the 19 orders with a wave in the captures, the three with the pets still 5 or more
    off it and Logan on another bearing than theirs: it faced Logan twice (12-19 16:53:34, 12-22 13:21:25), the pets once
    (12-21 00:08:41). With a pet beside it and Logan on another bearing: the pets 8 of 8. [INFERENCE] the order puts it on
    Logan (user 2026-10-21: "If you 'All Kill' on a mob that isn't already aggro'd on something else ... it will aggro on
    us") till the pets hit it. The simulator aims it at Logan till then (`aim_trace.py`).
  - "Walk to the cone's edge, order, leave by the shortest way" (logs/nightly/ice_order/edge.patch): the replay 11 to 15 of
    18 hit against 15: he is out of the pets' cone in time and the ice turns with him.
  - Idle ones left alone (`--never-aggro "black ice"`): 384 paired sessions, runs with a Logan death 16 -> 23, points
    -249 (+- 334), damage on Logan 359 -> 341.
  - Worth: 22 of 25 orders ended in its kill 11-31 s later, 1,082 points each; 15 had him drink within 6 s, 27-37 hits left
    in 13. No order killed him from full hits.
  - Not tried: ordering from 6-7 off, so the pets are on it before the first wave (the pets 8 of 8), he on another side of
    it than they and out of theirs; a step out timed on the cue alone (0.6-0.9 s: 3-4 steps) from a tile that near the edge
    of the cone toward himself.
- **Until then**: `Team.spray_cone` takes the cone of one sent at idle (`kill_slept`) toward `Team.pet_end` alone. Wrong
  twice. (a) The direction: the order wakes it at once, the first cue comes 0.9-1.3 s later (15 of 20), the pets still
  running; it faces where they are then (40 first waves with the nearest pet 2+ off: 21 on that bearing, 0 on
  `pet_end`'s alone). (b) The time: he starts ~0.2 s after the order and the shards land ~1.5 s after that, 7-8 steps;
  from 11-12 off on the pets' line the way out is 9-12. Live 13 of 21 orders cost him 60-87 within 5 s.
- **Look**: `python logs/nightly/ice_order/replay.py`: the 18 live layouts through `test_sim._ice_moment`. 16 of 18 hit
  now. The cone toward the pets' own tiles instead of `pet_end`: 15; both together: 14. So the direction alone is no fix.
- **Decide**: already settled that he walks first and orders then. The ice asleep, no other fight on: a tile he can walk to
  from which the step out of the cone toward the pets (they trail him: their bearing is about his) is 5 steps or fewer,
  then 'All Kill' and on out of it. The cone is one of 8 directions, 45 degrees to each side: the way out is shortest where
  the bearing lies between two of them (22.5 degrees off an axis: 5-6 steps at 12 off, 4 at 8 off, 3 at 6). Not nearer
  than what wakes it on Logan; no such tile within ~8 steps: as now. The first wave's direction by the pets' own tiles.
  Keep: the replay well under 16 of 18, and 192 or more Winterlands pairs with no more runs with a Logan death and the
  points level.
- **Evidence so far**: 2026-12-25: 13 hits in 21 orders over 101 sessions, about one in eight sessions. And one with no
  order of ours: hunt-20261225-190814-f004 19:15:15, on a walk (reindeer, then off an arachnid's web) with the black ice
  at (6792, 278), its first cue with Logan 9-12 off, the way out of the cone 5 steps, the shards 0.87 s after the cue:
  -68 at (6801, 285), 100 -> 32. Look at what woke it, and whether the walks keep out of an idle black ice's sight as
  they do for other area hitters.
- **Evidence 2026-12-26**: the untried idea built, `tamer.ICE_ORDER_R` 7 (`Team.ice_near`: ordered from 6-7 off, docs/SIM.md
  "Winterlands: pets behind, waits and ways round"): the replay 16 -> 9 of 18 hit, 40 Winterlands pairs: shards on Logan 33.0
  -> 16.4 a run (-16.6 +- 14.4), runs with a death 2 -> 1, points +96 +- 724. On; short of the 192 pairs asked for here. No
  live order from 7 off seen yet: whether an idle one lets him come that near is the next run's to show.
  2026-12-27 (nightly, the runs of 2026-12-26, still without that rule): two orders, from 12 off (07:25:49, -68) and 10 off
  (09:27:28, -62), both hit; 15 of 23 now.

### gift-recheck-price: can Logan open more of the gifts the look again refuses, as safely?

- **Added**: 2026-12-25, the main session, on the day's seven low Winterlands sessions (33,913 points against 39,378).
- **Where**: winterlands; `loop_hunt.WL_GIFT_RECHECK`, `gift_unclear`.
- **Question**: which of its tests refuses the gifts that would have been safe: the 5 s after a fight, our song's calm (up
  to 48 s), the idle monster near it, the other player?
- **Until then**: on. Live 22 of 36 gifts refused at first were never opened (2026-12-24: 41 of 96), about 2,250 points a
  session; simulated the rule costs 485 and takes runs with a Logan death from 23 to 16 of 384.
- **Look**: each "mysterious gift at ...: not now" and "walk to the mysterious gift ... stopped" of the window's task logs,
  what stood there, whether it was gone or taken when it was clear.
- **Decide**: a test that refused 10 or more with nothing hitting Logan there in the next 10 s: narrower (the calm one only
  within the monster's own reach of the gift, say), kept if 384 pairs show no more runs with a Logan death.
- **Evidence so far**: 2026-12-26 (nightly, the six logs of 2026-12-25 with capture 20261224_105200 replayed for war flags
  and numbers): 120 gifts named, 55 opened, 99 refused at first, 64 never opened. The last refusal of those: 54 a fight on,
  5 another player, 3 gone on the walk, 1 a dig, 1 an idle monster. A monster in war mode stood within 14 at 53 of the 54;
  none was refused by the song's calm or the 5 s alone, so those two tests cost nothing. In 49 of the 53 no number fell on
  Logan in the 10 s after (he was not at the gift). `WL_GIFT_CALM_R` 14 -> 8, 96 paired sessions seed 17: runs with a Logan
  death 13 -> 7, points +1,957 +- 922 a session, damage level. Short of the 384 pairs: left at 14.
  2026-12-27 (nightly, the six logs of 2026-12-26): 36 gifts named, 15 opened, 24 refused at first, 21 never opened; the
  last refusal 12 a fight on, 9 another player within 2. The event's dates (docs/HUNT_LOOP.md "Winterlands") end 12-26: no
  batch spent on it.

### tt1-noughtilus-ooze: FIX: the oozing noughtilus's ooze on Tidal Tomb level 1's walk in

- **Added**: 2026-12-25, left open by the nightly review of that day (its report, "Mechanics").
- **Where**: tidal_tomb 1; oozing noughtilus (animation action 10).
- **Question**: how does the walk in stay out of the ooze while something else holds Logan there?
- **Until then**: he keeps 4 off an awake one (24a6b1f4). 51 an hour on him under the live lags (96 runs, 163 damage in
  3.2 h on level 1), live 46 since 2026-12-20, the damage review's row 103 over its week.
- **Look**: the worst live one, 12-22 08:49:12 (26 while held by a bottomfeeder), not rebuilt yet; the moments of the
  coming runs.
- **Decide**: a rule that brings it under 50 an hour under lag and avoids the replayed moments. Tried, not kept: 5 off
  (51 -> 33, runs with a death 7 -> 3 of 96, but worse on one half of the seeds and two replayed moments broke;
  docs/SIM.md).
- **Evidence so far**: 2026-12-27 (nightly, four Tidal Tomb runs of 2026-12-26, seven walks in): one met (08:45:46-51,
  hunt-20261226-084514-34cc), killed 5 s after it was sent at, no ooze on Logan.
  2026-12-28 (nightly, two runs of 2026-12-27, eleven walks in): six met, three killed on the way, three run past in war mode
  6-8 off with 3-12 steps to the teleporter; no number on Logan on level 1 at all.

### time-headless-slam: FIX: the greater headless's ground slam on Logan (Time Dungeon level 1)

- **Added**: 2026-12-25, left open by the nightly review of that day (its report, "Mechanics").
- **Where**: time 1; greater headless.
- **Question**: how does Logan get it off him before its slam once it is on him (21 of the 46 left)?
- **Until then**: he waits 6 off where it meets the pets till its first slam is past (`SLAM_MEET`, f4ae85bb): 543 -> 178
  an hour on Logan under the live lags (64 runs); the line is 50.
- **Look**: docs/SIM.md "what is left of the headless's slam"; the saved patch logs/nightly/20261225/Slam/kite4.patch
  (Logan runs from it: 105-125 an hour, but 8-13 runs with a death and 2-7 % less value): why it costs value.
- **Decide**: under 50 an hour under lag with no more runs with a Logan death and the value level.

### sim-share-gaps: sources of the damage on Logan the simulator has too much or too little of

- **Added**: 2026-12-25, left open by the nightly review of that day (its report, "Mechanics").
- **Where**: tidal_tomb 3, winterlands normal, time 1.
- **Question**: which of these gaps hold with more live numbers?
- **Until then**: live share / simulated (with the live hours' rules): Tidal Tomb 3 greater frenzyfin 0.047 / 0.074,
  greater razorfin 0.015 / 0.071, colossal pincer crab 0.021 / 0.074, colossal scourgeon 0.014 / 0.108 (1-5 live numbers
  each but the frenzyfin); Winterlands bleed 0.138 / 0.23 (the outrider's harpoon bleeds 5 ticks a hit simulated, 2.6
  live), wintergrip 0.093 / 0.045; Time Dungeon 1 apostate soldier 0.072 / 0.023.
- **Look**: each key's live numbers in the night's window; why the outrider's bleed stops early live.
- **Decide**: a source with 10 or more live numbers still off by more than 1.5 x: fix its rate or damage in the
  scenario. Fewer: only the count goes here.
- **Evidence so far**: 2026-12-26 (nightly, 2026-12-25's runner time, parity.py live / simulated share, the runner as it
  was that day). Tidal Tomb 3, 1.06 h, 3 numbers on Logan (a giant astral zoa 36 and 39, a giant combustive zoa 31):
  giant astral zoa 0.71 / 0.19, giant combustive zoa 0.29 / 0.11, every other source 0 / 0.03-0.18. No number of the
  frenzyfin, the razorfin, the pincer crab or the scourgeon. Winterlands, 3.95 h: bleed 0.08 / 0.24 (an hour on him: the
  enforcer's carve 94 in 36 ticks / 198, the boreal outrider's harpoon 0 ticks / 113, the shardling's 0 / 46); of 23
  outriders met 2 harpoons went at him; winter storm 0.18 / 0.07 (58 strikes: 54 of them 11:37-13:26, 13 of those the
  death of 12:29:12 by two storms an ally had fought, 4 in the 2.1 h of the afternoon and evening); wintergrip 0.11 /
  0.04 (18 numbers).
  2026-12-27 (nightly, 2026-12-26's runner time, live / simulated share): Tidal Tomb 3, 0.67 h, one number on Logan (a giant
  combustive zoa's 36): giant combustive zoa 1.00 / 0.26, giant astral zoa 0 / 0.22, greater frenzyfin 0 / 0.14, colossal
  scourgeon 0 / 0.11, colossal pincer crab 0 / 0.06; in all since 12-25 four numbers in 1.73 h. The simulated 191 an hour
  on him against live 54 (0-159) and, on 12-25, 100 (0-205). Winterlands, 1.21 h: arctic arachnid 0.08 / 0.00 (4 numbers,
  the death of 07:26:19 with the pets left behind), black ice 0.09 / 0.02 (2, orders from 10 and 12 off; the rule against
  them is new since), snow serpent 0.06 / 0.01 (2, its burrow's trail unread by the runner), wintergrip 0.08 / 0.04 (6);
  bleed 0.18 / 0.26 is inside 1.5 x now. The event's dates (docs/HUNT_LOOP.md "Winterlands") end 12-26.
  2026-12-28 (nightly, 2026-12-27's runner time, live / simulated share, the simulator with the widows' charge and the
  kelpdwellers' dive of that night): Tidal Tomb 3, 1.00 h, a few numbers a source, no source near ten: giant combustive zoa 0.26 / 0.31,
  giant astral zoa 0.21 / 0.25 and greater frenzyfin 0.10 / 0.12 agree now; a player (one red, the death of 19:55:25) 0.27 / 0
  (the batches run without `--reds`), astral zoa 0.10 / 0 (one number, 40; a level-2 type), tidal sea
  serpent 0.06 / 0.02; bleed 0 / 0.06, drowned buccaneer 0 / 0.05, giant toxic zoa 0 / 0.05 (one buccaneer and no giant toxic
  zoa met that day). colossal scourgeon 0 / 0.03 and colossal pincer crab 0 / 0.03: the scourgeon's 0.11 went with the
  fights standing on top of Logan.

### tt3-crowd: FIX: the simulator's Tidal Tomb levels 2 and 3 are nearly empty of other players

- **Added**: 2026-12-25, the user: "TT is somewhat crowded now so I'd expect fewer mobs to be up on the walk to the gate".
- **Where**: tidal_tomb, levels 2 and 3; harness/data/sim/tidal_tomb.json `others`.
- **Question**: how many players are on each level now, how long they stay, what they kill, and how many monsters that
  leaves standing on the walk home (3 -> 2 -> the gate)?
- **Until then**: `others` was fitted on level 1 on 2026-10-26 (20 arrivals an hour). Simulated on level 3 another player
  is in view 2 % of the time (384 runs); live 7 % on level 3 (0-16 % a run) and 15 % on level 2 (8-24 %), five runs of
  2026-12-24/25.
- **Look**: the `others` note's method (blue and green human bodies, 0x20/0x77/0x1D) per level over the captures since
  2026-12-22. A player we walk away from gets no 0x1D: drop each one over 24 tiles off us, or the count climbs all day
  (a first count here had 21-36 % for that). Then the kills and gold from the leave to the drop-off per trip in the task logs.
- **Decide**: already settled that each level gets its own `others` (rates by level), fitted till the share in view and the
  kills on the way home are the live ones. Then `GOLD_ROOM_HOME_KILLS` 0.02 against 0.03, 0.045 and 0.07, 192 pairs: over
  0.02 only with more banked an hour of trip AND no live trip in the window that left under ~300/450. And name in
  docs/SIM.md which earlier Tidal Tomb 3 choices rest on the empty level (value/h above all).
- **Evidence so far**: 2026-12-25: 0.07 won 22 % an hour in the empty simulator; live it sent him home with 28,047 and
  13,098 gold in two trips of four.
  2026-12-26 (nightly): each level has its own rates now (`others.by_level`, `World._crowd_level`; test_sim
  `test_tidal_crowd_levels`). Live since 2026-12-22 over the four captures (20.6 h on the three levels) one or more in view
  13.7 / 26.1 / 17.6 % of the time on levels 1 / 2 / 3, more than the five runs above; simulated 17.7 / 24.8 / 17.2 % (48
  runs). With it (`--others`, 48 pairs) `GOLD_ROOM_HOME_KILLS` 0.045 against 0.02: value -1,864 +- 7,583 an hour, runs with a
  Logan death 0 -> 2, 25 of 188 leaves under 300/450 against 2 of 185; 0.07: +1,689 +- 3,352, 0 -> 1, 42 of 201: 0.02
  stays. The earlier choices that rest on the empty
  level are named in docs/SIM.md "Tidal Tomb: other players on every level". Left: the kills from the turn home to the
  gate, 6.3 live against 4.5 simulated; 0.03, and 192 pairs.
  2026-12-27 (nightly, the four TT logs of 2026-12-26): 2, 4, 4, 4, 5 and 7 kills on the six hunts home (4.3 a trip), the
  simulated 4.5: the gap was not there that day. 0.03 not run.
  2026-12-28 (nightly, capture 20261226_112042's Tidal Tomb evening): one or more in view 9.9 / 23.3 / 13.4 % of the time on
  levels 1 / 2 / 3 (0.07 / 0.72 / 0.80 h) to the simulated 17.7 / 24.8 / 17.2; 34 kills on nine hunts home (3.8 a trip) to its
  4.5. The crowd and the way home hold. 0.03 not run.

### greater-voidfin-strike-on-logan: what does a greater voidfin's strike take off Logan?

- **Added**: 2026-12-19, the death fix of hunt-20261219-203304-a3c8 (docs/NOTES.md "Tidal Tomb: dead on level 2 with
  both pets down"): the greater voidfin's dive and spin modelled from capture 20261219_115610, no strike on Logan in it.
- **Where**: tidal_tomb level 3; greater voidfin.
- **Question**: the numbers its dive's strike (its animation 5 and one number at once, from up to 2 off, as it comes up)
  puts on Logan, and on him from its spin (2 seen: 32, 44).
- **Until then**: harness/data/sim/tidal_tomb.json `specials."greater voidfin"` dive `strike_player` [17, 71, 60] (its
  pets' 44-186, median 157, times its spin's Logan / pet ratio 38 / 99 [INFERENCE]), spin `damage_player` [32, 44, 38].
- **Look**: in the night's level-3 captures, each greater voidfin's animation 5 with a number on Logan at the same
  instant within 2 tiles (the strike), and the splash art 0x8B16-0x8B19 hue 1063 on its own tile with numbers at that
  instant on Logan within 2 (the spin): `python harness/damage_review.py --task <task_id>` rows "greater voidfin: ..."
  with their distance, or a replay through replay.timed_packets reading the 0x6E animations, the art items and the
  numbers as docs/NOTES.md "Tidal Tomb: the voidfin's dive" did.
- **Decide**: 5 strikes on Logan: set `strike_player` to their [p10, p90, median]; 5 spins on him: `damage_player`
  the same; note n and the tasks in the entry's note and `know update` #17399.
- **Evidence so far**: none.
  2026-12-22 (nightly, a WorldRuntime replay of the TT stretches of 20261221_081633, 20261221_124038 and
  20261221_154232): 62 greater voidfin animation 5, Logan 3-9 off at every one: strikes on Logan 0, on a pet within 2
  29 (65-86); the hue-1063 splash on a voidfin's tile with a number on Logan within 2: 0 (on a pet 4). 0 of the 5.
  2026-12-23 (nightly, a WorldRuntime replay of capture 20261221_154232 2026-12-22 04:00 to 2026-12-23 04:00): 45
  greater voidfin animation 5 (Logan 2-12 off, 4 at 23 of them); a number on ours within 2 at that instant 22 times,
  on Logan once: 27 at 11:22:06.40 from 2 off (hunt-20261222-095218-64a9). The hue-1063 splash (0x8B16) on a greater
  voidfin's tile or the next with a number on Logan within 2: once, 28 at 11:22:06.91 (the pet beside him 93); two
  more on Logan at 09:44:29.54 (40, 16) were a plain voidfin's. Strikes 1 of 5, spins 1 of 5.
  2026-12-24 (nightly, a replay of 14 captures): spins on Logan 5 now (32, 44, 50, 23, 28; the splash on its tile and
  his number at once from 1-2 off, 2026-12-19 19:55:50.93, 20:59:54.64, 2026-12-20 02:18:26.27, 2026-12-22
  09:28:26.09, 11:22:06.91): the spin's `damage_player` set to [23, 50, 32]. Strikes on him still 1 of the 5 (27);
  `strike_player` as it was.
  2026-12-25 (nightly, a WorldRuntime replay of capture 20261224_105200's Tidal Tomb stretches): 67 greater voidfin
  animation 5, Logan within 2 at 13 of them; a number on a pet within 2 at 57, on Logan 0. The hue-1063 splash with a
  number on Logan within 2: 0. Strikes 1 of 5, spins 5 as before.
  2026-12-27 (nightly, a replay of capture 20261226_071252's Tidal Tomb stretches): no greater voidfin animated in view.
  2026-12-28 (nightly, capture 20261226_112042's): none met.

### passed-over-diver: a voidfin another player led in, passed over, then up beside Logan

- **Added**: 2026-12-27, run review hunt-20261227-191651-c8d6 finding 3: 19:47:20-32 on Tidal Tomb level 2 Logan stood 12
  s at (6881, 2020), 10 off his pets; a blue ran in with a voidfin behind (7 off at 19:47:29, "passing over a voidfin:
  ... its fight and loot are theirs"), ran on, and it dived and came up 2 off Logan: -29, then the stand-off into a
  combustive zoa's shot, -35.
- **Where**: tidal_tomb, levels 2 and 3; voidfin, greater voidfin.
- **Question**: how often does a diver passed over as another player's come up at Logan, and does moving to the pets' far
  side (within 5 of them) when it goes under cost less than its strike?
- **Until then**: a passed-over diver counts for nothing till it has struck him (`tamer.DIVER_STRUCK`). Three wider
  rules lost: docs/NOTES.md "Tidal Tomb level 2: dead to an unseen voidfin" (runs with a death 10 -> 12 and 4 -> 8 of
  96 with the walk to the pets and the peace). Read it before building a fourth.
- **Look**: in the night's Tidal Tomb task logs, each "passing over a voidfin" or "a greater voidfin"; the next 15 s in
  `python harness/play_review.py --task <task_id> --moment HH:MM:SS`: did it go under, where did it come up, a number on
  Logan, how far were his pets.
- **Decide**: at 10 such pass-overs with 3 or more strikes on Logan: the walk only for a passed-over one that goes under
  within its swim and strike of him (`tamer.DIVERS`: 9) with no pet of ours nearer it, not in an area hitter's reach nor
  a shot, behind a switch; 96 paired seeds of Tidal Tomb 3 with `--others`, kept by AGENTS.md's rule. Under 3: close it.
- **Evidence so far**: 2026-12-27: 1 pass-over, 1 strike (the one above).
  2026-12-28 (nightly, the day's two logs): two more, both by walking on past it: hunt-20261227-191651-c8d6 19:28:52, on a blue
  player 8 off, 19 s after it 14 off and fighting on; hunt-20261227-195643-72a9 20:53:22, on another's black widow 6-9 off. No
  dive at Logan, no number. 3 of 10 pass-overs, 1 strike.

### flight-guard-a-level-down: the pets guard on a flight once the reds are a level behind

- **Added**: 2026-12-19, run review hunt-20261219-133617-976d finding 1: live 13:51:08-27 a red at Tidal Tomb level
  3's teleporter; through it the red stayed up, the flight across level 2 roped 4 off an awake ironscale grouper
  ("281 -> 282 tiles from the nearest hostile player") and walked on into it and an ocean bedrock with the pets on
  follow: 103 on Logan in 15 s, his low 48/100.
- **Where**: tidal_tomb levels 2-3 (the red leave across level 2); any `--leave-via` flight.
- **Question**: on a red leave through a teleporter, how often does the red stay behind and monsters take Logan on
  the far level? The simulator's reds mostly follow or meet us there, so its batches can't judge `loop_hunt.
  FLIGHT_GUARD`, `FLEE_FORGET` and `ROPE_AWAKE_CLOSE_R` (red-flight deaths 8 -> 8 of 64 runs); on the live layout
  they cut the grouper's and the bedrock's damage 602 -> 425 over 8 seeds, the pets through with him in each
  (test_sim `test_tidal_flight_guard`).
- **Until then**: all off (harness/loop_hunt.py; docs/HUNT_LOOP.md "The transit walks: the pets first (built, off)").
- **Look**: in the day's Tidal Tomb task logs, each "LEAVING by the moongate: red player" whose leave went through
  "the teleporter at 7161,2221: teleported"; from then to "moongate to Totem", the numbers on Logan from
  `python harness/damage_review.py --task <task_id>` and whether a red player shows on level 2 (the capture's mobiles
  with a red notoriety within 18 of Logan after the teleport).
- **Decide**: at 5+ such leaves: 3 or more with 40+ on Logan from monsters and no red on level 2 -> switch the three
  on, with the counts in docs/SIM.md "Tidal Tomb: the transit walks"; fewer -> close it, they stay off.
- **Evidence so far**: 2026-12-19: 1 leave (hunt-20261219-133617-976d), 103 on Logan, no red on level 2.
  2026-12-22 (nightly, the TT task logs of 2026-12-21): 1 leave through the teleporter (154353-6a3d 16:47:53, a red at
  level 3 on the walk in; level 2 16:47:54 to the moongate 16:48:06): 0 on Logan, a red on level 2 within 18 by the
  gate (16:48:04-06). 2 of the 5 leaves.
  2026-12-27 (nightly, the four TT logs of 2026-12-26): seven leaves, all with the loot, none for a red. Still 2 of the 5.
  2026-12-27 (hunt-20261227-191651-c8d6 19:55): a red leave that died on level 3, never through the teleporter: not one
  of them. Since 8ad2719b that leg is the gate's flight (`FLEE_TELEPORTER`): more of these leaves get through.
  2026-12-28 (nightly): ten more leaves, all with the loot or at the run's end. Still 2 of the 5.

### aegis-l4-parity: Aegis Keep level 4, the simulator against the user's hand play

- **Added**: 2026-12-19, the Aegis Keep build (docs/SIM.md "Aegis Keep"): the simulator's level 4 is far harsher than
  the user's 43 minutes there by hand (one death, to the decaying dragon's Flesheater).
- **Where**: aegis, level 4 (x 5904-6038, y 349-458); blood curdler, decaying dragon, sanguine effigy, aegis bloodrider,
  redcell, rage daemon.
- **Question**: why the batches put about twice the live damage an hour on Logan and end most 30-minute runs with a
  death: more fights an hour (no other players to share them: live 92 kills an hour, the simulator ~170), the
  curdler's scream on him at the live rate per fight or more, monsters that took Logan in the simulator but the pets
  live (`defaults.pets_first`), or the runner's play.
- **Until then**: `harness/data/sim/aegis.json` as built 2026-12-19 (its `defaults.pets_first`, no `others` block),
  tamer `CLOCK_AREA` for the curdler.
- **Look**: `python harness/sim/dmg_scan.py --scenario aegis --level 4 --tags <the night's tags>` beside `python
  harness/sim/run.py --scenario aegis --level 4 --runs 48 --seed 17 --json -- --vet-range 5` and `dmg_scan --sim`
  on that batch; per attacker the hits on Logan an hour and per fight (the night's kills of each type); the curdler's
  screams on Logan per curdler fight live and simulated.
- **Decide**: with 2+ hours of level 4 (runner or hand) in the captures, fit what differs by more than half: an `others`
  block (their share of the fights) if the kills an hour differ, a type's numbers or `pets_first` if its hits per fight
  on Logan differ. Commit each with its batch before and after (seed 17, 48 runs).
- **Evidence so far**: 2026-12-19 build: live 2,258 an hour on Logan (curdler 809, the dragon's bleeds 540), 92 kills
  an hour; the simulator, see docs/SIM.md "Aegis Keep".
  2026-12-21 (nightly, `dmg_scan --scenario aegis --level 4 --tags 20261218_190918,20261219_115610,20261220_113238`):
  3,441 s (0.96 h) of level 4, 2,060 an hour on Logan (blood curdler 731, decaying dragon 410, unknown 297, rage daemon
  266); new since the build only the 2026-12-20 22:36-22:48 hand stretch and the runner's 33 s. 0.96 of the 2 hours;
  the 48-run batch not run.

### aegis-mud: Aegis Keep level 2's mud on the way down

- **Added**: 2026-12-19, the Aegis Keep build: on 2026-12-19 12:25:57-12:26:00 hue-2415 splats (0x122A-0x122F) on x
  5891-5897, y 300-313 held Logan 1.07-1.08 s twice ("Your feet sink in mud!"), and he roped out (know #17315).
- **Where**: aegis, level 2 (the walk to its teleporter (5874, 246)); clay man.
- **Question**: where the mud comes from (the clay men's death [INFERENCE]), how long it lies, and whether the runner's
  walk to the teleporter gets held in it.
- **Until then**: nothing in the runner or the simulator reads the mud; the walk goes over it.
- **Look**: in the night's captures with Logan on level 2, ground items 0x122A-0x122F hue 2415 (their first sight and
  delete) against clay man deaths within 3 tiles, and "Your feet sink in mud!" to Logan with his tile.
- **Decide**: 3+ mud patches seen with their source: a `death_pool`-like mud rider on the clay man in aegis.json and the
  hue-2415 splats as soft-avoid tiles in the Mover (agent_link) if any walk was held twice in one crossing; else
  record the counts and leave it.
- **Evidence so far**: 2026-12-19: 1 patch, 2 holds (capture 20261219_115610).
  2026-12-21 (nightly, capture 20261220_113238, aoe_scan over the Aegis runs 2026-12-20 19:29 to 2026-12-21 03:03):
  495 hue-2415 splats in 21 sightings, all on x 5885-5901, y 292-319 (the clay men's ground by the level 2 walk); at
  19:30:24 seen before the first clay man died there (19:30:36), so not (only) from deaths. "Your feet sink in mud!"
  11 times: 4 in one loot walk 20:31:28-33 (hunt-20261220-192904-dd63), 2 at 23:59:29-31 (by hand), 4 at 01:10:54-58
  and 1 at 01:41:05 (hunt-20261221-001930-9f4c).
  2026-12-22 (nightly, capture 20261221_081633, aoe_scan over the Aegis runs 2026-12-21 09:52-11:27): 210 hue-2415
  splats in 5 sightings, on x 5885-5903, y 294-322; each seen 7-23 s before the first clay man died there (09:53:32 /
  09:53:41, 10:07:31 / 10:07:54, 10:24:48 / 10:25:11, 11:21:53 / 11:22:00), so not from their deaths. "Your feet sink in
  mud!" 15 times: the walk to the teleporter held 4 times in one crossing (09:53:56-09:54:00, hunt-20261221-095202-332d),
  3 in another (10:24:56-59), once at 10:48:50 (104732-f31a); a corpse walk twice (09:53:43-44), a fight's steps 4
  times (10:48:34-40). The source is still unknown.

### aegis-curdler-defense: what the blood curdler's 'Defense Reduction' does

- **Added**: 2026-12-19, the Aegis Keep build: each '*bloodcurdle*' on Logan brings "A blood curdling scream lowers
  your defenses!" and buff 3 (cliloc 1110008, 0.25, 30 s, a stack a scream; know #17347); its effect is unmeasured.
- **Where**: aegis, level 4; blood curdler.
- **Question**: how much more damage Logan takes under 1-3 stacks, and from what (all, or poison and disease only, as
  the cliloc's text hints).
- **Until then**: not modelled (aegis.json `specials."blood curdler"` note).
- **Look**: in the night's captures, every number on Logan within 30 s after a scream, by attacker type, against that
  type's numbers on him with no stack running (buff 3 absent).
- **Decide**: 20+ numbers under a stack: a `debuff` of the measured share on the scream in aegis.json (a new kind in
  `World._burst` if it is not "susceptible") and its test; fewer: report only.
- **Evidence so far**: 2026-12-21 (nightly, capture 20261220_113238, aoe_scan over 2026-12-20 22:36-22:49 and the Aegis
  runs): 3 screams on Logan (22:39:34, 22:39:49, 22:39:57, by hand), 2 numbers on him within 30 s after (32, 37).

### bonfire-wisp-sight: does a wall keep a bonfire wisp's spell off us?

- **Added**: 2026-12-15, the user: "For wisp casts and walls, let's assume for now that walls do not block it to be
  safe. The nightly job that improves the simulator and runner based on captures could look for evidence later".
- **Where**: `inferno`, level 2 (its three bonfire wisps, at (7868, 2192), (7838, 2229) and (7966, 2203)); type
  `bonfire wisp`.
- **Question**: a bonfire wisp's spell lands on every one of us within 7 tiles of it at the cast. Does it land on one
  of us our map gives the wisp no line of sight to?
- **Until then**: assumed yes. `harness/data/sim/inferno.json` `ranged_observed."bonfire wisp"."sight"` is false
  (with a `sight_note` saying it is assumed): the runner counts every tile within the wisp's reach as in its shot
  (`aggro.shot_sight`, `tamer.shot_sees`), and the simulator lands the spell within `all_r` 7 sight or not
  (`sim/world.py` `_in_all_r`). docs/NOTES.md "Inferno: dead to a bonfire wisp on the run through level 2".
- **Look**: `python harness/sim/sight_scan.py --scenario inferno --type "bonfire wisp" --logs logs <every Inferno tag
  since 20261214_103906: the three of 2026-12-14 (20261214_103906, 20261214_162905, 20261214_215529), the tags under
  "Evidence so far", and the window's>`. Read `out_of_sight` (`n`, `hit`: one of us within 7 of a casting wisp and
  out of its sight by our map, and a number over him in the landing window) against `in_sight`. Check each row of
  `out_of_sight_rows` that has `nums` with `python harness/sim/dmg_scan.py --scenario inferno --window <5 s around
  the row's time>` for Logan, and for a pet by the other monsters fighting it then: a number another attacker
  accounts for is no hit.
- **Decide**: with `out_of_sight.n` 10 or more over all tags:
  - 2 or more checked hits among them: walls don't block it. Keep `"sight": false`, replace `sight_note` with the
    counts and tags, and say "measured" for "assumed" in docs/NOTES.md's section and docs/SIM.md "Inferno".
  - no hit among them, while `in_sight` hits at its usual share (23 of 50 on 2026-12-14): walls block it. Remove
    `"sight"` and `sight_note` from the row; make the simulator's all-round spell need the caster's sight of each of
    us for a type whose row says `"all_sight": true`, set that on the bonfire wisp, with a test in
    `harness/test_sim.py` beside `test_inferno_bonfire_wisp`; turn `test_inferno_wisp_wall` round (the nook is out
    of its shot); rerun level 3's batches (`--level 3 --runs 96 --seed 17` and `--seed 3017`, docs/SIM.md
    "Inferno") before and after, and write both into docs/SIM.md. This is a code change.
  - 1 hit: leave it open and record the counts.
  Fewer than 10: record the new counts under "Evidence so far" only.
- **Evidence so far**:
  - 2026-12-15 (session, tags 20261214_103906, 20261214_162905, 20261214_215529): 19 casts; within 7 and in sight 50
    observations, 23 hit (Logan 5 of 12); out of sight 0; beyond 7 none of 7 hit.
  - 2026-12-16 (nightly, tags 20261215_103515, 20261215_170803; sight_scan over all five): 170 casts (151 new); within
    7 and in sight 255 observations, 72 hit (new 205, 49; Logan 7 of 15); out of sight 4, 0 hit (all new: Logan at
    (7970, 2209), 7 off the wisp at (7968, 2202), four casts 20261215_103515 10:55:21-26, no number, so nothing for
    dmg_scan); beyond 7 25 of 245 with a number in the landing window (not checked against other attackers).
    Out of sight 4 of the 10 the Decide needs.
  - 2026-12-17 (nightly, tag 20261215_170803 after 2026-12-16 02:30: level 2 05:22-05:47; sight_scan over all five
    tags): 29 casts new (199 in all); within 7 and in sight 47 new observations, 11 hit (Logan 1 of 7); out of sight 0
    new (4 in all, 0 hit); beyond 7 7 of 40 with a number. Out of sight still 4 of the 10 the Decide needs.

### target-burst-follow: does an anubite's blight or a firebrand's bomb follow its target?

- **Added**: 2026-12-15 evening, the session fixing run review hunt-20261215-171318-3fd4's findings 1 and 2.
- **Where**: `ossuary`, levels 2-3; types `anubite`, `ossuarian firebrand`.
- **Question**: both land 0.2-1.4 s after the emote on the one they target and those within 1 (blight) or 2 (bomb)
  of it. Do they land round the tile the target stood on at the emote, or round where it stands when they land? When
  Logan is the target, only the first can be stepped out of.
- **Until then**: the simulator lands the anubite's blight round its target's tile at the emote (`ossuary.json`
  `specials.anubite` `telegraph_effect.aim` "center", the spray's 18 effects onto that tile's ring) and the firebrand's
  bomb round its target wherever it stands at the landing (`delay_s`, `_burst` `center` "target"). The runner steps
  off the pets on either emote (`tamer.TARGET_EMOTES`) and off the spray's tiles (`GROUND_MARKS["anubite"]`).
- **Look**: `python harness/sim/aoe_scan.py --tag <tag> --area 4800,900,6000,2100 --json OUT` on each Ossuary tag of
  the night. Per `*exhales*`: the ring the 0xAC00 hue 2914 `throw` rows land on (its centre), each of ours' tile at
  the emote and at the `*looks violently ill*` rows, and who is blighted. Per `*ignites*`: the 0xABF6 hue 2929 `item`
  tile and each of ours' tile at the emote and at the item. A case is one where the target (the one of ours on the
  centre / the item at the landing) stood 1+ tiles elsewhere at the emote.
- **Decide**: 5 or more such cases for a type: landed where it stood at the emote in 4+ of them: that type's hit is
  dodgeable by its target. For the anubite keep the model; for the firebrand give its special a `telegraph_s` landing
  on the emote's tile and make `tamer.TARGET_EMOTES` keep Logan's own tile too (a zone of radius + 1 round where he
  stood at the emote), with a test beside `test_firebrand_bomb_step`. Landed round the target's new tile in 4+: the
  reverse for the anubite (`aim` dropped, `delay_s` landing on the target). Rerun Ossuary level 3's judged batches
  before and after (docs/SIM.md "The Ossuary"). This is a code change. Fewer: record counts.
- **Evidence so far**:
  - 2026-12-16 (nightly, tags 20261214_103906, 20261214_173716, 20261214_215529, 20261215_103515, 20261215_170803;
    aoe_scan `--area 4800,900,6000,2100`): anubite 0 cases of 5 `*exhales*` (20261214_215529 3, 20261215_170803 2):
    every ring centred on the pets' tile, the pets on it at the emote and at the landing. Firebrand 0 cases of 17
    `*ignites*` (14 with the 0xABF6 item, 7 of those within 1 of one of ours, the one nearest it unmoved between the
    emote and the item); 1 undecidable (20261215_170803 17:31:35: AlaFlambe moved 2 tiles, the item 1 off both).
  - 2026-12-17 (nightly, tags 20261216_084141, 20261216_203857; aoe_scan `--area 4800,900,6000,2100` and a scratch
    replay for ours' tiles at each item): anubite 1 case of 46 `*exhales*` (all 20261216_084141; 34 rings within 1 of
    the pets, 12 on none of ours): 14:45:59 the pets walked 3 tiles between the emote and the landing, the ring centred
    1 off their tile at the landing and 4 off their tile at the emote (round the new tile); the other 33 had the pets
    unmoved. Firebrand 0 cases of 21 `*ignites*` (20 + 1, all with the 0xABF6 item; 15 within 2 of one of ours, the one
    nearest it unmoved between the emote and the item in each).
  - 2026-12-27 (nightly, tag 20261226_112042, by hand with three guild members; the same aoe_scan): anubite 0 cases of 1
    `*exhales*` (the ring on a guild pet, unmoved), firebrand 0 of 1 `*ignites*` (its item on the guild's pets' tile of the
    emote). Level 4's anubrian says `*exhales*` too, with the same ring of 0xAC00 hue 2914 round its target's tile: 16
    times, none round Logan, once 2 off him (14:02:06); it has no special in ossuary.json.

### deathbringer-rain-on-logan: does the deathbringer's rain land on Logan live, now he keeps off its pets?

- **Added**: 2026-12-16, session RainOfDeath (docs/NOTES.md "The Ossuary: the deathbringer's rain of death lands on
  its target (2026-12-16)"; docs/SIM.md "The Ossuary: the deathbringer's rain of death on its target").
- **Where**: the Ossuary level 3, the ossuarian deathbringer.
- **Question**: the runner no longer keeps 6 off the deathbringer itself (`tamer.AREA_R`), only 3 off the pets near it
  (`TARGET_AREA`, `TARGET_EMOTES`). In the simulator its melee on Logan rose 8.5 -> 15 an hour and the rain left on
  him comes with it on him (its target, his tile). Does it take Logan as its target live, and how often?
- **Until then**: no keep round the deathbringer itself (ossuary.json `specials."ossuarian deathbringer"` is centred on
  its target; `tamer._AREA_HAND` has no entry for it).
- **Look**: `python harness/sim/aoe_scan.py --tag <each new capture with Ossuary level 3 time> --area
  5540,980,5700,1370 --json OUT.jsonl`; each `*begins rain of death*` emote's centre is the most common `to` tile of
  the hue 2432 throws 1.8-3.2 s after it; count the rains centred on Logan's tile, and from
  `python harness/damage_review.py --task <task>` the deathbringer's melee and rain on him a fight hour.
- **Decide**: 3+ rains centred on Logan over 20+ rains on ours: add `"ossuarian deathbringer": 3` to `tamer._AREA_HAND`
  (keep 3 off it as well), batch Ossuary level 3 both teams before/after (`--runs 96 --seed 17 --jobs 4`), keep it if
  the rain on Logan drops and runs with a death don't rise past the spread; test_sim `test_area_hitters`. Fewer:
  report only.
- **Evidence so far**:
  - 2026-12-17 (nightly, tags 20261216_084141, 20261216_203857; aoe_scan `--area 5540,980,5700,1370`): 29 rains, 26
    with the hue 2432 throws, 22 centred on one of ours (AlaFlambe alone 14, both pets 7, Bussin alone 1), 0 on Logan (1 off
    him once: 08:52:42); damage_review over the 10 Ossuary tasks with level 3 time (6,985 s on level 3): the
    deathbringer on Logan once, that 08:52:42 rain (96 with its ticks, hunt-20261216-084456-552f), no melee: 49 a level
    3 hour. 0 of the 3 the Decide needs.
  - 2026-12-27 (nightly, tag 20261226_112042, 8 min on level 3 by hand): one emote (13:52:47, Logan 18 off), no throws of
    hue 2432 seen after it. Still 0 of 3.

### cav4-tendril-pulse: whom does a winter tendril's pulse hit, and how to stand against it?

- **Added**: 2026-12-17, the session that built Cavernam level 4 (docs/SIM.md "Cavernam level 4"): the user died
  there by hand at 21:16:31 to two tendrils' pulses; one evening's capture (20261216_203857) gave 62 pulses.
- **Where**: cavernam, level 4; winter tendrils (also the haunter's '*haunts*' reach, the bonechiller's
  '*chill of the grave*' on Logan).
- **Question**: the pulse hit Logan 10 of 37 times and the pets 40 of 122 within 8, nobody at 9+. Is that a chance per
  victim, or does it hit only those it is fighting / was provoked at (a stand 6-8 off a tendril that fights others
  being safe)? A second open point: the bonechiller's chill and the haunter's haunt on Logan (n=0 and 7).
- **Until then**: `cavernam.json` `specials."winter tendrils"` `chance` 0.31 round itself, `radius` 8; no runner rule
  (a 9-tile keep by `tamer.AREA_R` was batched and left out: Logan's damage from them 677 -> 1,082 an hour).
- **Look**: on a night with Cavernam level 4 time, replay its capture (`replay.timed_packets` -> `WorldRuntime`); for
  each winter tendril animation action 2 the numbers on ours in the same packet (within 0.15 s), each victim's and
  spared one's distance, and the tendril's combatant then (who its 0xAA/war mode and the pets' swings say it fights;
  Logan's Provocation targets). `python harness/damage_review.py --window <level 4 stretch>` for the rest.
- **Decide**: 30 more pulses with Logan within 8. If the hit follows its combatant (one fought: 80 %+ hit, the others
  under 10 %), make the special `center` "target" with `radius` matching the spared ones and let the runner keep off
  its target's tile (TARGET_AREA by `area_keep`), batch level 4 (`--week` the night's) 48 runs seed 17 before/after;
  else keep the chance, refit it. Report only for the haunter and bonechiller numbers unless n >= 10 each.
- **Evidence so far**: 2026-12-24 (nightly, tag 20261223_211309, level 4 by hand 21:26-21:55; 89 pulses): Logan within
  8 of one 16 times, hit 15 (two deaths, 21:30:38 and 21:46:00), whoever it fought: the pets were hit too in 9 of
  those 15; none of 73 at 9+. 16 of the 30. The first capture replayed the same way: its misses are two tendrils
  provoked onto each other (5 of 5 pulses spared all of us) and the fights with another player's four pets round it
  (Logan 5 of 27, ours 10 of 57); alone 5 of 5. The scenario's chance refitted (docs/SIM.md "Cavernam: level 4 by hand
  again"). The haunter's haunt on Logan 5 of 5 within 10 (22-27, 0.9-1.4 s after its cue by his distance); the
  bonechiller's chill 0 of 3 on him 4 off it with the pets beside it hit (radius 2 holds).

### time-east-deaths: the simulator's death rate in Time Dungeon's east part against live

- **Added**: 2026-12-18, the Time Dungeon build: 14 of 48 simulated 30-minute runs with a Logan death (0.63 an hour,
  the earth elemental's slam with the pets low), none in the user's hour by hand.
- **Where**: time, level 1 (east crawl boxes); greater earth elemental, greater headless.
- **Question**: is the simulator pessimistic there? Live, by the runner: the earth elemental's slams on Logan an hour,
  the time with two or more awake monsters within 8 of the pets, pet deaths an hour, against the batch's.
- **Until then**: the runner keeps the earth elemental's whole cone only from its cue (`tamer.SPRAY_CUE_ONLY`) and its
  first 7 tiles between (`SPRAY_IDLE_R`).
- **Look**: on a night with runner time in Time Dungeon: `python harness/sim/dmg_scan.py --scenario time --tags <the
  night's tags> --logs logs` against `python harness/sim/run.py --scenario time --runs 48 --seed 17 --jobs 4 --team
  "AlaFlambe, Bussin" --json -- --vet-range 5` and `dmg_scan.py --sim` on it; `play_review.py --task <id>` for the
  concurrency.
- **Decide**: 2 live hours. Live slam damage on Logan or concurrency under half the simulator's: find the simulator's
  cause (spawn density, wake reach) and fix it, rerun the batch. Live deaths at the simulator's rate or above: batch
  `SPRAY_IDLE_R` 5 and 9 and a `--never-aggro "greater earth elemental"` run, ship the fewest runs with a death.
- **Evidence so far**: none (the runner has not run there).
  2026-12-19 (nightly, tags 20261218_103034, 20261218_190918; the runner's 8 tasks, 0.90-0.96 h on the level, 57 min
  in its stretches): dmg_scan over the runner's windows 2,166 on Logan an hour, the earth elemental 793 of it (ranged 675,
  special 40 by its reading); 3 deaths (3.1 an hour, parity 0.0-9.5), none to the slam: a blood trap's bleed (21:33:09)
  and the apostate room twice (22:57:08, ~23:04). The night's batch (96 runs seed 17, `--heal-in-place --vet-range 5
  --until-amulet`, the boxes, 30.6 h): the earth elemental 684 an hour of 1,294 on Logan, deaths 2.5 an hour on the level
  (parity), 62 of 96 runs with a death. Pet deaths, concurrency (play_review) not read. 0.96 of the 2 live hours.
  2026-12-21 (nightly, tag 20261220_113238, the runner's 3 tasks 2026-12-20 18:12-18:52): dmg_scan over their windows
  1,435 s (0.40 h) on the level, 3,166 an hour on Logan, the earth elemental 1,109 of it (ranged 356, melee 57, special
  29 of its 442), apostate soldier 918; 3 deaths (18:23:29, 18:44:24, 18:52:17: 7.5 an hour). Batch not rerun. 1.36 of
  the 2 live hours.

### week-special-x: do every special and every measured shot scale by the Challenger week's factors?

- **Added**: 2026-12-18, the week-independent calibration change (docs/PLAN.md "Week-independent calibration").
  `special_x` 1.5 and the `ranged_observed` week factors are inferred from Mount Petram's amber shards, broodguard
  wave and witch harpies.
- **Where**: any (acted on only on a night whose digest has a `challenger` stretch of 5 minutes or more).
- **Question**: do every special's numbers and every measured shot scale by 1.5 (specials) and 1.3 (`ranged_observed`;
  `melee_x` 1.7 for a type whose kb `ai` is `ranged`) in a Challenger week?
- **Until then**: `harness/sim/scenario.py` `WEEKS["challenger"]` `special_x` 1.5 and `spell_x` 1.3, applied by
  `scale_special` and `creature_spec`.
- **Look**: for a scenario S with challenger stretches that night: run
  `python harness/sim/dmg_scan.py --scenario S --window <start>/<end>` once with every challenger stretch's window
  (one `--window` each), then again with S's normal-week windows from the captures in `calibration.tags` not in
  `calibration.weeks` (their stretch windows from earlier digests under `logs/nightly/*/digest.json`). Per attacker
  whose `by` is all `special` (or all `shot`), compare its damage numbers between the two runs.
- **Decide**: with 3 or more specials of n >= 10 numbers on Logan in each week: `special_x` = the median of their
  Challenger/normal ratios if it lies outside +-10 % of 1.5, else keep 1.5. The same rule for shots against `spell_x`
  (1.3; `melee_x` for an `ai` `ranged` type). For either change, update `test_week_status` in harness/test_sim.py and
  rerun `python harness/sim/calibrate.py --scenario S2` for every scenario S2 whose `calibration.weeks` has
  `challenger`, committing them together.
- **Evidence so far**: none.

### reviews-20261226-morning: FIX: the open findings of the 2026-12-26 morning run reviews that hold in every dungeon

- **Added**: 2026-12-26, the main session, from logs/reviews/hunt-20261226-071931-1884, -072755-35ad and -073718-ee66
  (each `review.md` has the moments, the cause in the code and the proof to run).
- **Where**: any.
- **Question**: do these four pay for themselves in paired batches (Tidal Tomb 3, Ossuary 3, Winterlands only if it is on)?
- **Until then**: the code as it is:
  - (a) `HuntLoop.tick` holds the patrol `tamer.FIGHT_LINGER_S` 8 s for anything in `lost_alive`, though only a kind that
    vanishes and comes back ('*phases*', a dig or burrow, a Vanish) needs it: 7 holds of 7-9 s in 15 Winterlands logs, one
    for a tree spirit (35ad finding 4).
  - (b) `Team.to_pet` plans up to 2 x the distance + 10 steps but its walk stops at 18 moves; and it judges an awake area
    hitter no pet holds yet where it stands, not where it is going (35ad finding 5).
  - (c) `Team.no_pet_threats` and `Team.wl_root_keep` do nothing with every pet alive but out of view (1884 finding 2);
    `Team.heard` (2026-12-26) sends Winterlands' orders back to the pets, nothing does so in a dungeon.
  - (d) `Team.dip` runs for a channel its own timing says it will miss ("-0.2 s before the channel's finish"), for a pet at
    91-94 % (ee66 finding 2).
- **Look**: `python harness/play_review.py --task <id> --moment HH:MM:SS` on the reviews' moments.
- **Decide**: one at a time, each behind its switch, 192 paired seeds: kept with no more runs with a Logan death and value an
  hour up or damage on Logan down; else noted here as tried.
- **Evidence so far**: 2026-12-26: `rejoin_spray` for a pet out of view (1884 finding 1b) tried and dropped: the walk's
  route already goes round a remembered black ice's cone, 28 steps, none in it, with and without.
  2026-12-26: ee66 finding 1 (vetting pets at 94 % inside a winter storm's reach): `Team.heal_at` at --standoff-vet-at for
  a pet in an area reach wider than --vet-range (the storm's, yeti's and reanimated daemon's 6): 192 paired Winterlands
  sessions, the storm's damage on Logan 27 -> 34 a run, all damage 356 -> 369, points +29 +- 803, runs with a death
  14 -> 9: not kept, the storm's damage didn't fall. Not tried: its other two causes (`stand_off` holds through a channel;
  `area_zone` drops a calmed storm that strikes on, "while_calm").
  2026-12-26, Tidal Tomb 3 (hunt-20261226-081758-9dad): finding 1's second half, no 'All Patrol' while a channel runs for a
  pet under 80 % (`PATROL_VET_FIRST`), 96 paired runs from seed 17: value banked an hour 236,867 -> 216,496 (95 % -40,053
  to -1,552), runs with a Logan death 12 -> 18: not kept, the pets sent off hurt pay more than the lost channel. Open there:
  its first half (vet on the patrol's walk, between steps, as `drink_on_the_run` does on a walk out), finding 2 (`back_off`'s
  2 s clock is one for all monsters; `pull_check` walks on past one at the same distance in its sight), finding 3 (the 5 s
  `--crawl-depleted-s` stood out with nothing in view), and hunt-20261226-075135-c3cb finding 2 (`target_zone` keeps us off
  our own pets for a zoa that fights another player; a corpse put out of reach by our own stand-off is dropped for good).
  2026-12-27 (nightly): all of those built and on (`VET_ON_PATROL`, `BACK_OFF_EACH`, `WAY_OUT`, `LEG_ROUND`, `STAY_OVER`,
  `THEIRS_PETS_FREE`, `LOOT_BACK_STEPS`; docs/SIM.md "Tidal Tomb: the run reviews of 2026-12-26"), and (b)'s first half
  (`TO_PET_TILE_ROUND`: the walk's cap goes as far as the way it plans). Batched together, not one at a time.
  (a), (c) and (d) built, each with its switch and test, and **off**, Tidal Tomb 3 with its crowd, 192 paired seeds from 17:
  - all three on: runs with a Logan death 6 -> 5, value +1,207 +- 2,037 a run (173,078 -> 172,111 an hour), damage on Logan
    +13.3 +- 6.2 a run (191 -> 217 an hour), pet deaths 79 -> 89: not kept.
  - (c) `tamer.PET_AWAY` alone: the same to the point as without, all 192 runs: it never fired there. A batch can't judge
    it; the day's only death (07:26:19, Winterlands, which it leaves to `Team.heard`) is the kind it is for. Left: a scene or
    a level where the pets do get left alive, or a live moment in a dungeon.
  - (a) `loop_hunt.LOST_HOLD_S` 3 and (d) `tamer.DIP_LATE_S` 0.4: not batched apart; one or both cost the damage. (a)'s example
    is wrong: the tree spirit does blink (354 of 360 named again in December's logs, most after 3-8 s), so its 8 s were right;
    about 96 % of the named targets that left the view were kinds that come back, so little is left to win there.
  Left besides: (b)'s second half, an awake area hitter judged where it is going.
  2027-01-01 (nightly, no dungeon time in the window): (a) and (d) batched apart, Tidal Tomb 3 with its crowd, 192 paired
  seeds from 17 on the code of 3b8ab2f9 (base: runs with a Logan death 6, value 182,021 an hour, pet deaths 185):
  - (d) `DIP_LATE_S` 0.4: 175 of 192 runs played differently; runs with a Logan death 6 -> 7 (5 only with it, 4 only
    without), value -205 +- 4,506 a run, damage on Logan -12.5 +- 23.1 a run, pet deaths 185 -> 208: no gain shown, not
    kept. The +13.3 a run of the three together on 2026-12-27 doesn't show for it alone on today's code.
  - (a) `LOST_HOLD_S` 3: all 192 runs the same to the point. It never decides a tick there: in 3 runs looked into, every
    target that vanished (giant kelpdweller, greater voidfin) was of a kind that comes back; in 4 Ossuary 3 runs none
    vanished at all. No batch on those levels can judge it. Stays off.
  - (b)'s second half, no rule built: the live walk (35ad finding 5) was to a pet at about 94 %, and since 17a06f80 a walk
    to a live pet with a fight on starts under `TO_PET_WALK_AT` 80 % (more only by what it loses on the way,
    `TO_PET_AHEAD`). The layout of 07:29:06 replayed: at 94 % the walk with `TO_PET_WALK_AT` 1.0 (as then), none at 94, 88
    and 82 % now, at 79 % the walk. The review asked for its rule from 75 % up, so 75-80 % is still walked.
  Left: (c) alone, which needs a live moment in a dungeon with the pets alive and out of hearing.

## Done

### soulcatcher-mark: FIX: the soulcatcher marks the tile its spell lands on ~2 s ahead, and nothing reads it (done 2026-12-27)

- **Added**: 2026-12-26, the main session, from the run review hunt-20261226-084514-34cc finding 1 (09:07:18-20, -33:
  "to a better tile" and a stand-off led Logan 1 off the mark).
- **Where**: tidal_tomb 2 and 3; soulcatcher.
- **Question**: does a ground mark for it lower its damage on Logan without costing vet channels (its marks lie by the pets,
  one every ~5.7 s)?
- **Until then**: `ranged_observed.soulcatcher` in harness/data/sim/tidal_tomb.json says "no projectile", `effect` null, and
  lands it on its target; docs/NOTES.md "The soulcatcher: a spell every 5.7 s" the same. `tamer.TARGET_AREA` keeps Logan 2
  off the pets only. Knowledge store: `ctl know search soulcatcher`.
- **Look**: the review's count, 5 captures (20261219_115610, 20261220_113238, 20261223_211309, 20261224_105200,
  20261226_071252), 471 marks: the moving effect 0x023E hue 2073 names the tile, the burst 1.93 s later (p5 1.09, p95 2.60),
  Logan hit 7 of 7 within 1 of it, 0 of 134 at 2-4. Confirm the effect is type 0 with no source nor target, offset 0
  (`Team.spray_watch` reads only those).
- **Decide**: first the simulator: the effect sent at the cast, the hit on the marked tile. Then `GROUND_MARKS["soul"] =
  (0x023E, 2073, 0, 1, 2.7, ...)`, behind a switch; 96 paired seeds of Tidal Tomb 3 and of 2: kept by AGENTS.md's rule.
  Findings 2-4 of the same review (reposition from zoas that don't aim at him, the biolumen shellpod's barrage waited for in
  its sight, `to_pet`'s step limit one short) after it, each alone.
- **Evidence so far**: 2026-12-26: the counts above.
- **Done**: 2026-12-27. **Answer**: yes. The nightly of 2026-12-26 had built it the same night this was written, on a branch
  that reached `main` a day late: the simulator sends the mark and lands the hit on its tile, the runner stays 2 off it
  (`tamer.CAST_MARK`; 886 of 898 casts in 11 captures; docs/NOTES.md "Tidal Tomb: the soulcatcher marks its target's
  tile"). Its damage on Logan 19 -> 6 an hour over 48 paired Tidal Tomb 3 runs that fight through level 2 (-7 a run, 95 %
  -13 to -2; not the 96 of each level asked for: no batch hunts level 2 alone). The review's other findings: 2 is
  `tamer.REPOSITION_AT_PETS` / `_NO_DEEPER` / `_NO_NEARER`, 4 `tamer.TO_PET_TILE_ROUND` (both nightly 2026-12-27); 3, the
  shellpod, was tried and is off (`FAR_HIT_KEEP`: over whole runs their damage on him doubled).

### test-sim-old-failures: FIX: the 13 test_sim tests that fail on main (done 2026-12-26)

- **Added**: 2026-12-25, the main session, on the user's word ("yes put them on the list").
- **Where**: harness/test_sim.py.
- **Question**: for each, is the test out of date, or is the runner or the simulator wrong?
- **Decide**: a test whose live moment the runner still handles, by another way now: brought in line with it. One whose
  moment comes back: the runner fixed, by AGENTS.md's rule for a runner change. One that pins a number changed on
  purpose: the number, or the check deleted. Never a check loosened till it passes.
- **Evidence so far**: 2026-12-25: all 13 fail on a9602931 (before that day's merge) too, each run there by name.
  2026-12-26 (nightly): 13 of 13 pass, none left.
- **Answer**: one cause for seven. Since 2026-12-19 (e02321e1, `crawl.CHAIN`) a patrol runs on from waypoint to waypoint
  inside one tick, and the tests counted ticks: `test_walk_past_purger_on_another`, `test_pets_stuck_off_fight`,
  `test_pets_locked_off_floor`, `test_lag_guard`, `test_cavernam_theirs_silicite` and `test_cavernam_patrol_pace` run for a
  time now (`ticks_for`). The runner was wrong there too: with nothing in view it looked at neither the run's time, a stop,
  a break, the loot due home, the air nor an owed 'All Guard Me' till a monster came (`loop_hunt.PATROL_DUE`,
  `test_patrol_due`); that ended `test_walk_in_shut`'s run in an error (exit 1) and left the pets of
  `test_pets_stuck_off_fight` on 'All Follow Me'. `test_walk_past_purger_on_another` had also caught that night's new stop
  at an area hitter turning for good with the stand-off (not for one passed over now).
  Tests out of date: `test_petram_dash_melee` (the pets guard on that walk since ee5341c3, no dash: the potion on the move
  and under 1 s beside the elemental checked there), `test_approach_short_of_consort` (whom the soul goes for read from
  the world, not a log line), `test_cavernam_shards_cue_wait` (the pets' fight holds the patrol first: that hold off in
  the rule's own two arms), `test_firebrand_bomb_step` (the packed snow and the greater water elemental in the table on
  purpose), `test_patrol_purger_cluster` (broken by 37f2e81c, the songs in a new order: sung before the fight as the
  runner has them; 12 of 12 seeds then, 10 of 12 without), `test_essence_sim` (two of its five wolves stood behind a wall).

### tt2-two-deaths: FIX: the two deaths of 2026-12-25 on Tidal Tomb level 2 (a shuttle in the mariner's shot, a long way round to a dying pet) (done 2026-12-26)

- **Added**: 2026-12-25, the main session, on the user's standing word (AGENTS.md: Logan's deaths decide). The first two
  things to try were measured that night and not kept (below): this wants the cause, not a constant.
- **Where**: tidal_tomb, level 2; any scenario with --crawl.
- **Question**: (a) 02:49:58-50:12 (hunt-20261225-023259-8ea5): stand-off to (6875, 2020), cover back to (6871, 2017), three
  rounds, the drowned mariner's cast 28, 36 and 34 on (6873, 2016) half way each time, then a combustive zoa's bolt at 11.
  Why does `Team.cover_shot` (`STANDOFF_UNSHOT`) pass (6875, 2020) when the cover leaves it at once ("not held by the
  pets")? [INFERENCE] the mariner counted as the pets' till it hit Logan: 'All Guard Me' had called them off it at
  02:49:54, and they fought the soulcatcher 17 off it. (b) 02:30:49-58 (hunt-20261225-012423-c37b): 21 steps round the
  fight for FlUOrencePugh at 13 %, past the mariner and the razorfin, both pets dead on the way, Logan 100 -> 50, then
  dead 3 s after ("out of its reach", 12 steps through the frenzyfin's and razorfin's reach).
- **Until then**: `STANDOFF_COVER_REPEAT` 3; `Team.to_pet` walks a route up to 2 x the distance + `TO_PET_DETOUR_STEPS`.
- **Look**: `python harness/play_review.py --task <id> --moment 02:50:06` and `--moment 02:30:52`; both scenes rebuilt as
  test_sim tests (the mobs' and pets' places are in that output). In (a) also the 'All Guard Me' at 02:49:54-57 that
  left the awake mariner to Logan.
- **Decide**: already settled that both are wrong play. (a) a stand-off tile, and the way to it, out of the shot of every
  awake shooter no pet of ours fights now, the state of the fight read at that moment; none: stay in cover. (b) no walk
  whose steps and channel outlast the pet by the rate it is losing hits. Keep by AGENTS.md's rule, 384 pairs each on
  levels 2 and 3.
- **Evidence so far**: 2026-12-25: 2 deaths. Not kept, paired seeds, runs with a Logan death: `STANDOFF_COVER_REPEAT` 1:
  level 2 1 -> 1, level 3 11 -> 15 (384 pairs each), value level; a route to a live pet in a fight capped at its distance
  + 5: level 2 1 -> 2, level 3 5 -> 7 (192 pairs each), value -1 %.
  2026-12-25 (nightly): the cause of (a): every stand-off tile and the cover's own lay in some shot, a soulcatcher's
  (at us 3 of 100) counted like the mariner's no pet fought; `tamer.STANDOFF_LOOSE` counts the latter alone, tile and
  way. 'All Guard Me' left the mariner because `Team.patrol_watch` reads a pet in war mode within 12 as on it (they
  fought the voidfin 10 off) and the next guard waited out `GUARD_REPEAT_S`; not changed. (b) `tamer.TO_PET_LASTS`.
  Both live scenes repeat on the merged code and are gone with the switches (test_sim `test_standoff_loose_shooter`,
  `test_to_pet_too_late`). Tidal Tomb 3 (it fights through level 2), normal week, 24 paired seeds from 17, both rules
  in one arm: runs with a Logan death 3 -> 3 (the same three, unchanged), value 342,874 -> 339,714 an hour, damage on
  Logan on level 3 188 -> 157 an hour, pet deaths 32 -> 30; on level 2 on the way
  6,493 -> 6,472 points in 5.9 -> 5.6 h (level); 18 walks refused; 12 of the 24 runs the same to the point.
  Level 2 has only its before (48 runs: 3 with a death, 208,998 an hour, 521 damage an hour): its
  after was stopped for level 3's, not run. Both on (docs/SIM.md "Tidal Tomb: the two deaths on level 2").
  2026-12-25 (main session, before merging nightly/20261225): the whole branch's runner against main's (a9602931), the
  branch's simulator and data in both arms, 384 paired seeds each: level 2 runs with a Logan death 10 -> 5, value -3 %;
  level 3 2 -> 3, damage on Logan 25 -> 17 a run, value +20 %. The 384 pairs are done. Left: the live check, whether
  either comes back in the next Tidal Tomb runs (their run reviews, "stand-off" and "to a hurt pet" lines); close it
  after 10 trips without.
  2026-12-26 (nightly): 15 trips through level 2 on the merged code (hunt-20261225-151014-e2c3, -153133-56f1, -160834-3511,
  -180559-ba32), no death of Logan. (a) 182 stand-offs, 9 covers within 3 s of one, none twice from the same tile, none
  with a hit on the way; the one at a mariner (15:11:43) was a bard step's doing (`tamer.BARD_STEP_SAFE` since). (b) 11
  walks refused as too late; 7 walks of 14 steps or more to a hurt pet, no death and no fall under half on one.
- **Answer** (2026-12-26, nightly): neither came back in 15 trips (10 wanted): `STANDOFF_LOOSE` and `TO_PET_LASTS` stay on.
### time-air-volley-logan: does a greater air elemental's volley hurt Logan? (done 2026-12-26)

- **Added**: 2026-12-18, the Time Dungeon build (docs/SIM.md "Time Dungeon"): the two volleys aimed at Logan on
  2026-12-17 put no number on him; with them on him the simulator's air elementals were the first cause of his deaths.
- **Where**: time, level 1; greater air elemental.
- **Question**: does its volley (action 18, ten bolts 0x5476 hue 2498 round its target, three numbers on the target)
  number Logan when he is its target, as it does the pets?
- **Until then**: `time.json` `ranged_observed."greater air elemental".spare_player` true: no number on him.
- **Look**: on a night with Time Dungeon time, replay its captures (`replay.timed_packets` -> `WorldRuntime`); each
  air elemental animation action 18 whose bolts (0x5476 hue 2498) land round Logan's tile, and the '-N' over him
  within 1.5 s after it. `python harness/damage_review.py --window <the Time stretch>` for the rest of its numbers.
- **Decide**: 5 volleys aimed at Logan. Any with a number on him: drop `spare_player` (its `damage_player` from those
  numbers, song-corrected), batch `--scenario time` 48 runs seed 17 before/after and report the runs with a death;
  none of 5: keep it and record the count in the entry's note.
- **Evidence so far**: 2026-12-17: 0 of 2 (capture 20261217_130323).
  2026-12-19 (nightly, tags 20261217_130323, 20261218_103034, 20261218_190918; a scratch replay of every 0xC0 0x5476
  hue 2498, source 0, grouped per 0.5 s and given to the nearest air elemental; the volley's centre the bolts' mean
  tile): 10 volleys centred within 1 of Logan and nearer him than either pet, 4 with numbers on him within 1.5 s; the
  two with both pets 2+ off its centre both numbered him three times, as the volley numbers a pet: 2026-12-18 11:08:25
  (Logan (7403, 1221) on its centre, the pets 4 off; -19 -17 -18) and 23:16:15.9 (Logan (7398, 1218) 1 off it, the pets
  2 off; -20 -19 -14, the "three ticks" of the time-rift death in docs/NOTES.md). The 8 with a pet 1 off its centre:
  10:59:14 -20 -22, 12-17 21:33:47 -21, the other six none. Aimed at Logan alone: 2 more (4 with 2026-12-17's, both
  0) of the 5; both with numbers.
  2026-12-24 (nightly, tag 20261223_211309, by hand 22:02-22:39; the same replay over the six Time captures): 61
  volleys there, 4 centred within 1 of Logan, each at a pet on or 1 off its centre (22:35:45.7 followed AlaFlambe onto
  his tile), none with a number on him; none aimed at him alone. Still 4 of the 5.
  2026-12-26 (nightly, tag 20261224_105200, by hand 2026-12-25 22:20-22:53): 73 volleys, one at Logan alone, 22:38:09
  (he on (7392, 1244), its bolts' centre 1 off, the pets 3-4 off): -21 -22 -22, his 0x3779 hue 2823 with each. 5 of 5.
- **Answer** (2026-12-26, nightly): yes, 3 of the 5 numbered him, three times each (14-22 as seen). `spare_player` is
  gone; `hit_chance_player` 0.6 and `damage_player` [17.3, 27.2, 23.5] (song-corrected) instead. Time Dungeon 1, 96 runs
  seed 17, before -> after: runs with a Logan death 15 -> 15, damage on him 419 -> 416 an hour (docs/SIM.md "Time
  Dungeon: the air elemental's volley on Logan").


### sim-governor-live: does a 16-worker simulator batch beside a live hunt keep the game's lag down? (done 2026-12-25)

- **Added**: 2026-12-18, the simulator speed-up (docs/PLAN.md "Simulator speed-up"; user 2026-12-19: 16 workers while
  a live task plays, both threads of the upper half of the cores, 4 from a 150 ms lag median). Checked beside
  hunt-20261218-234847-ee7b: 8 workers (one thread a core) lag median 43 ms, max 3580 ms; 16 workers 43 ms, max 3481
  ms (single readings); no lag hold either time.
- **Where**: any.
- **Question**: beside a real hunt, does a batch at 16 workers on CPUs 16-31 raise the round trips: lag holds
  (`HuntLoop.lag_watch`) or a governor drop to 4 that the hunt alone doesn't show?
- **Until then**: `sim/governor.py` (FLOOR 4, PAUSE_MS 150, RESUME_MS 100, RESUME_HOLD_S 20, STOP_MS = lag.ON_MS) and
  `cpu_budget.cpus` (the upper half of the cores, both threads: `SMT`).
- **Look**: the day's hunt task logs in the main checkout (`logs/tasks/hunt-*.log`): the runner's `lag: ... holding` and
  `lag: cleared` lines with their times. The batches that ran then: `logs/sim_cache/*.json.gz` (each `created` is a
  batch's end; `argv` its arguments; a 96-run batch beside a task takes about 7 min), e.g.
  `for f in logs/sim_cache/*.json.gz; do gzip -dc "$f" | jq.exe -c '{created, runs: (.results | length)}'; done`.
  A hold inside a batch's span counts against it; a hold with no batch running counts for the game alone.
- **Decide**: report only, with the counts (holds during batches, holds without, batches beside a task) for 5 days of
  hunts. Two or more holds inside batch spans with none outside them: say so in the report as the evidence to set
  `cpu_budget.SMT = False` (8 workers).
- **Evidence so far**: 2026-12-18/19: two batches beside hunt-20261218-234847-ee7b (23:53-23:59 at 8 workers,
  00:09:42-00:15:00 at 16), no hold inside either.
  2026-12-20 (nightly, window 2026-12-18 04:00 to 2026-12-20 04:00): no `lag: ... holding` line in any of the window's
  35 hunt task logs; of the 223 batches of more than 2 runs that ended in the window (`logs/sim_cache` `created`), 68
  ended inside a hunt task's span. Holds during batches 0, holds without 0 (2 of 5 days).
  2026-12-21 (nightly, 2026-12-20 04:00 to 2026-12-21 04:00): no `lag: ... holding` line in the day's 32 hunt task logs;
  55 batches of more than 2 runs ended in it, 27 inside a hunt task's span. Holds during batches 0, holds without 0 (3
  of 5 days).
  2026-12-22 (nightly, 2026-12-21 04:00 to 2026-12-22 04:00): no `lag: ... holding` line in the day's 18 hunt task logs;
  44 batches of more than 2 runs ended in it, 4 inside a hunt task's span. Holds during batches 0, holds without 0 (4
  of 5 days).
  2026-12-23 (nightly, 2026-12-22 04:00 to 2026-12-23 04:00): no `lag: ... holding` line in the day's 15 hunt task logs;
  38 batches of more than 2 runs ended in it, 10 inside a hunt task's span. Holds during batches 0, holds without 0 (5
  of 5 days: no evidence for `cpu_budget.SMT = False`).
  2026-12-25 (nightly, 2026-12-23 04:00 to 2026-12-25 04:00): no `lag: ... holding` line in the two days' hunt task logs;
  93 batches of more than 2 runs ended in them, 65 inside a hunt task's span. Holds during batches 0, holds without 0.
- **Answer** (2026-12-25, nightly): over 7 days of hunts no lag hold, inside a batch's span or out of one, with 174 batches
  ending beside a hunt since 2026-12-19: 16 workers stay (`cpu_budget.SMT` True).

### ranged-elsewhere: FIX: a monster another player fights from range is taken for ours (done 2026-12-25)

- **Added**: 2026-12-25, the user's word (see astral-volley-keep). Run review hunt-20261224-192936-0025 finding 2.
- **Where**: tidal_tomb, levels 2-3; any scenario with other players.
- **Question**: none; the rule misses every ranged player.
- **Until then**: `Team.elsewhere_at` (harness/tamer.py) has a monster fight someone else only with that player or pet
  within `ELSEWHERE_R` 2. Live 19:35 an archer 9-12 off shot the giant astral zoa; it stayed "ours", and Logan died to it at
  19:35:55, the evening's one death. `HuntLoop.ally_fight` already reads an ally shooting it from any distance (its
  `serial` argument, `state.shots`); there is no such reading for strangers.
- **Look**: the 0xC0 effects and swings between the zoa and others at 19:34:30-19:35:55 in session_20261224_105200; then
  over the window's Tidal Tomb captures, how often a monster in our view trades shots with a player or pet not ours beyond 2.
- **Decide**: already settled: a player or pet not ours who shot, cast at or swung at the monster, or was shot by it, in
  the last ~8 s is its opponent at any distance; our own pets' real fight keeps today's rule. A monster hitting Logan
  still counts as on us. One reading for allies and strangers, not two. Test: an archer 10 off shooting an awake giant
  zoa: no 'All Patrol', no target, 5+ tiles kept from the archer; without him all three as before. Batch: Tidal Tomb 3
  with `--others`, and check that the simulator's other players do shoot from range (else add it first, or it shows nothing).
- **Evidence so far**: 2026-12-24: 1 death (all 145 damage of it).
  2026-12-25 (nightly): done, `HuntLoop.fighters`, `ELSEWHERE_RANGED` on (harness/tamer.py), `RANGED_S` 10 -> 8; test_sim
  `test_theirs_from_range`. The look: a blue player 7-9 off shot the zoa every 3.6 s from 19:35:26, its volley at him at
  19:35:49. Moving effects at monsters by players not ours: 943 of 1,329 from beyond 2 (session_20261224_105200, all
  dungeons), 165 of 196 (20261223_211309). The simulator's others did fight from up to 8 off but showed no shot: added.
  Batch, Tidal Tomb 3 with `--others`, 32 paired seeds: runs with a death 5 -> 4, value an hour 224,441 -> 239,035,
  damage on Logan an hour 165 -> 174, pet deaths 24 -> 18: level, a seed run again on the same code came out otherwise
  (docs/SIM.md "Tidal Tomb: other players shoot from range").

### idle-pets-chased: FIX: a melee monster chases and hits Logan while both pets stand idle beside him (done 2026-12-25)

- **Added**: 2026-12-25, the user's word (see astral-volley-keep), and his report of the same evening: "Logan stood there
  getting attacked by an arboreal outrider and did not 'All Guard Me' he just kept taking damage standing still". Run
  review hunt-20261224-215418-906b finding 1. a6a74152 fixed the shooter's case; this is the melee one.
- **Where**: winterlands; any scenario with pets.
- **Question**: does a6a74152 (`Team.kill_idle`) already answer the enforcer's case, and which part is left?
- **Until then**: live 22:57:55-22:58:18: 'All Kill' at a winterlands enforcer didn't take, the pets stood 1 off Logan, it hit
  him at 22:57:59, 22:58:02 and 22:58:06 with a bleed each, 100 to 17, while the log said "no 'All Kill' ...: bleeding ...; the
  pets on guard". `Team.kill_idle` wants every pet more than `KILL_IDLE_R` 2 off the target, and the enforcer stood within 2
  of them; `HuntLoop.attackers` drops a melee monster once he steps off it; `Team.approach_unsafe` holds an 'All Kill' at a
  target already on him; `Team.free_threats` takes a pet glued to Logan as holding it.
- **Look**: replay that moment first, on a6a74152's code, as `test_sim.test_shot_at_us_guard` does for the outrider: an
  enforcer chasing Logan, the pets idle at his side after an 'All Kill' that didn't take, a bleed running. Also why the
  order didn't take, here and at 22:09:11 (both in session_20261224_105200): open since that evening.
- **Decide**: already settled: whatever hits Logan while no pet has traded a blow with it gets 'All Guard Me' or 'All Kill'
  within ~1.5 s, bleeding or not. The smallest change that does it in the replay; a pet holds a monster only when one has hit
  the other. Batches: Winterlands and Tidal Tomb 3. Mind: counting every shooter as on us raised deaths 3 -> 5 in 192
  (docs/HUNT_LOOP.md "Shot from afar with the pets idle beside us"); don't widen that again.
- **Evidence so far**: 2026-12-24: 2 (22:09:14 the outrider, 100 to 11; 22:57:55 the enforcer, 100 to 17).
  2026-12-25 (nightly): done. On the code as it was the enforcer's replay had no command in 7 s: `kill_idle` took a pet
  within 2 of it for being on it, and a6a74152 crashed after the merge (an attribute of the same name, fixed apart).
  Now `Team.pets_idle` (a blow since the order, not the distance) and `Team.idle_pets` before every step: 'All Guard Me'
  0.2 s after its first hit; test_sim `test_idle_pets_chased`. Why the order didn't take: both times the pets were still
  walking back to him. Over session_20261224_105200's 868 'All Kill's with the pets 3+ off the target, no pet came
  within 2 of it in 6 s: 46 of 299 when a pet had stepped in the last 0.3 s before the target click, 13 of 569 when
  they stood [INFERENCE: the order is lost to the walk]. Their war mode going off again at once is no sign of it: it
  does within 0.5 s after 678 of the 809 orders that took too. An 'All Kill' held till they stand is untried.
  Batches: Winterlands, 48 paired seeds, runs with a death 7 -> 6, value an hour 20,362 -> 21,011, damage on Logan an
  hour 1,631 -> 1,667, event points 4.60 M -> 4.57 M, 19 such guards; Tidal Tomb 3, 48 runs: the rule never fired.

### black-ice-second-wave: FIX: the black ice's second wave reaches the tile he stepped out to (done 2026-12-25)

- **Added**: 2026-12-25, the user's word (see astral-volley-keep). Run review hunt-20261224-215418-906b finding 3.
- **Where**: winterlands; black ice.
- **Question**: how far does its ice run: the farthest of us hit, over every wave captured?
- **Until then**: `specials."black ice"` in harness/data/sim/winterlands.json has radius 18, while its own note says the ice
  runs 19-22 tiles. Live 22:22:29 -61 at 14 off; he stepped to 19 off, was webbed there, and the next wave 8.2 s later took
  75 (100 to 25), the black ice out of view by then.
- **Look**: every wave (animation action 5) in the Winterlands captures: its tile, the farthest ice tile, the farthest of
  us hit.
- **Decide**: already settled: the radius to what the look measures (22 by the note), the step out to a tile out of its
  sight first, and an awake one remembered for one cycle (8.1-10.5 s) after it leaves the view. Test: the 22:22:29 scene: the
  second wave doesn't reach him. Batch: Winterlands, the new radius in both arms.
- **Evidence so far**: 2026-12-24: 1 second wave (75), 136 damage in all.
- **Answer (nightly 2026-12-25)**: 87 cues in the nine captures (none in 20261223_211309), 75 waves whose ice was in view
  and alone: the farthest ice tile 22 off (17 waves), 21 (19), 20 (8), less 31. The farthest of us hit 19: Logan 2026-12-24
  22:22:37, his -75, the ice out of view for 7.4 s and the wave's own ice starting beside its last tile; else 16 (a pet), 15.
  Built as decided: radius 22 in `winterlands.json` and `tamer.SPRAY_R`, `SPRAY_CYCLE_S` 10.5 s (`Team.spray_gone`),
  `SPRAY_SIGHT_STEPS` 2, and the pets not called off one we stepped out of view of (`Team.stepped_off`). test_sim
  `test_winterlands_black_ice_second_wave`. Winterlands, 48 runs seed 17, radius 22 in both arms: runs with a Logan death
  7 -> 6, its shards on him 74 -> 56 an hour, all damage 1,703 -> 1,638, value 20,991 -> 20,771 an hour (docs/SIM.md
  "Winterlands: the black ice's second wave").

### rejoin-into-crystal: FIX: the walk back to the pets goes into a crystal he just stepped out of (done 2026-12-25)

- **Added**: 2026-12-25, the user's word (see astral-volley-keep). Run review hunt-20261224-215418-906b finding 2.
- **Where**: winterlands (shardling); any ground mark that lands later.
- **Question**: none.
- **Until then**: `Team.rejoin` (harness/tamer.py) asks no ground mark: 22:48:01 "back to ScarletUOhansson at (6749,180)"
  went past the crystal on (6747,177) he had left a second before; it burst at 22:48:02.27, 130 damage by its bleed, lowest 23.
- **Look**: that moment in session_20261224_105200.
- **Decide**: already settled: rejoin waits while a mark about to land (`landing_zone`, `mark_tiles`) covers the pet's tile
  or the way to it, as `rejoin_spray` does for a sprayer's line, and the walk stops for a new one. Test: a crystal between
  Logan and the pets: no step into its reach till it has burst, then he goes back. Batch: Winterlands.
- **Evidence so far**: 2026-12-24: 1.
- **Answer (nightly 2026-12-25)**: built as decided (`tamer.REJOIN_MARK`, `Team.rejoin_landing`; docs/HUNT_LOOP.md "...and
  past a hit about to land"). test_sim `test_winterlands_crystal_rejoin`: the live tiles, impaled before, held 7 off till
  the burst now; one put down on the way stops the walk. Winterlands, 48 runs seed 17: runs with a Logan death 8 -> 7,
  damage on him 1,735 -> 1,703 an hour, value 20,921 -> 20,991 an hour (docs/SIM.md "Winterlands: the walk back past a
  crystal"); the hold comes 0.3 times an hour, so the batch says no harm, the test says it works.

### aquamarine-water-claw: the aquamarine smallshell's Water Claw on Tidal Tomb level 1 (done 2026-12-25)

- **Added**: 2026-12-19, run review hunt-20261218-234847-ee7b's unknowns ("A watery strike lowers your defense!" on
  level 1; Logan walked into a ruby + aquamarine smallshell pair 3 times). Knowledge #17301.
- **Where**: tidal_tomb, level 1; aquamarine smallshell (with the ruby smallshell beside it).
- **Question**: (settled 2026-12-19: its numbers, cue, period and the ruby smallshell's claw beside it, now in the
  scenario) the defense debuff's size and duration, the ruby smallshell's pierce's size, how soon after its wake the
  first claw comes, and whether the 5 of 21 claws with no number on anyone were misses or had none of ours within 1.
- **Until then**: harness/data/sim/tidal_tomb.json `specials` "aquamarine smallshell" and "ruby smallshell", burst
  `claw` (animation 5, 0.5 s, radius 1, every 8.2 / 7.75 s, `first_s` [1, 8] a guess, no chance, no debuff); the runner
  keeps 2+ off an awake one (tamer.AREA_R from the radius) besides its melee keep.
- **Look**: the store's `speech_heard` rows "A watery strike lowers your defense!" (2 on 2026-12-19, 00:44:45.06 and
  01:54:03.97) and every other one since; for each, the numbers in the same frame and their serials (the session
  capture: `jq.exe -c 'select(.text=="A watery strike lowers your defense!")' logs/session_*.jsonl`, then the 0x0B/0xA1
  damage packets at that time), the nearest aquamarine smallshell's position and its 0x6E animation action; a buff
  0xDF on Logan with its duration if one comes with the line.
  For the open parts: per claw (each aquamarine or ruby smallshell's animation 5 of 8 frames in the store's events),
  every one of ours' tile against the smallshell's from the capture (`python harness/play_review.py --moment HH:MM:SS
  --task <id>`), whether each within 1 got a number; its war flag's time and the first claw's; Logan's status AR (0x11)
  and any buff on him for 30 s after each line.
- **Decide**: 8 claws with every one of ours' distance: a `chance` from the misses with one of ours within 1, `first_s`
  from the wakes; a buff or an AR change with the lines: a `debuff` kind for it (sim/world.py), with its test. Nothing
  more after 8: record "no measurable debuff" and close.
- **Evidence so far**: 2026-12-19: 2 lines (hunt-20261218-234847-ee7b), -22/-18/-17 in the first frame. 2026-12-19
  (run review hunt-20261219-182310-3522): 6 lines in sessions 363 and 366; 21 aquamarine claws (16 with numbers,
  0.47-0.57 s after the animation, Logan 15-24, pets 16-25, every 7.6-13.6 s) and 22 ruby claws (15 with numbers,
  Logan 21-32, pets 19-25, the pierce 30 s); modelled (knowledge #17393, #17394).
  2026-12-22 (nightly, a WorldRuntime replay of the TT stretches of 20261220_113238 and 2026-12-21's three captures to
  19:41): 57 claws (aquamarine 36, ruby 21) with every one of ours' tile; 45 with one of ours within 1: those within 1
  got a number 0.3-0.8 s after 74 times and none 9 (a chance ~0.89); 4 claws with ours within 1 and no number at all;
  numbers 2 off once (16:46:20.69, both pets, the claw on Logan 1 off). "A watery strike lowers your defense!" 2 more
  (16:46:21, 17:46:49: 26 and 15 on Logan). The Decide's 8 claws are met; `first_s` from the wakes, the AR and buffs
  after the lines not read, so not acted on.
  2026-12-23 (nightly, a WorldRuntime replay of capture 20261221_154232 2026-12-22 04:00 to 2026-12-23 04:00): 34 claws
  (aquamarine 26, ruby 8), 28 with one of ours within 1: those within 1 got a number 0.3-0.8 s after 54 times and none
  2 (in all now 128 of 139, a chance ~0.92); 1 claw with ours within 1 and no number at all; numbers 2+ off 2. No "A
  watery strike lowers your defense!" in the day (store `events`), so no AR or buff to read; the wakes not read.
  2026-12-24 (nightly, a replay of 14 captures): 225 claws (ruby 188), a number on 214 of the 247 of ours within 1
  (ruby 122 of 143); the first 0.9-5.3 s after its war flag (p10-p90, median 2.6, n=169; ruby the same, n=130).
  Written: `chance` 0.87 and 0.85, `first_s` [0.9, 5.3] on both. The line puts buff 3 on Logan at once, 'Defense
  Reduction and takes additional damage from Poison and Disease' (17 of 17 lines): its size and time not read (his
  status AR 0x11 beside it), so no `debuff` yet; the one part left.
  2026-12-25 (nightly, every packet of the ten captures 20261218_190918 to 20261224_105200, the 14 lines on Logan in
  it): at each line buff 3 (cliloc 1110008) with the value 0.10 and an end 30.0 s after its stamp; his status AR (0x11)
  135 before and in the 40 s after, all 14 times. In 20261224_105200 the pets got it too (20 times). Five more claws there,
  a number on 9 of the 9 of ours within 1.
- **Answer** (2026-12-25, nightly; 14 of 14 lines): Defense Reduction 0.10 for 30 s, the server's Cripple Effect (knowledge
  #6488: that much more chance to be hit, that much more damage from melee poison and disease), not armor. In the
  scenario as the claw's `debuff` "cripple" (sim/world.py `_cripple`; test_sim `test_tidal_smallshell_cripple`).

### tt-level1-loose-31: the unattributed 31 on Logan at 21:20:55.85 on level 1 (done 2026-12-25)

- **Added**: 2026-12-19, run review hunt-20261219-211737-e1ca ("Unknown": a 31 at 21:20:55.85, maybe a brood pincer
  crab from 2 off [INFERENCE]).
- **Where**: tidal_tomb, level 1, the corridor nest by (6644, 2030): dungeon-nest crab broods, pincer crabs.
- **Question**: which monster dealt the 31, and from how far? A brood pincer crab that emerged ('*emerges*') 2 off, or
  another special?
- **Until then**: the brood is modelled as the nest crab's brood in harness/data/sim/tidal_tomb.json; no reach-2 hit
  for a pincer crab.
- **Look**: `python harness/damage_review.py --task <TT task id>` on each night's level 1 crossings: numbers on Logan
  of 25-35 with no named source within 1, the mobiles within 3 at the number, and the last '*emerges*' or animation
  within 2 s before.
- **Decide**: 3 such numbers with the same source. A brood pincer crab hitting from 2: give it reach 2 in the kb and a
  test. Another special: model it as its evidence says. Fewer than 3 in a week: report only and close as rare.
- **Evidence so far**: 2026-12-19 one number, 31 at 21:20:55.85 (hunt-20261219-211737-e1ca).
  2026-12-22 (nightly, the damage reviews of the 5 TT runner stretches of 2026-12-21, 2,438 s on level 1): no number of
  25-35 on Logan on level 1 without a named source within 1 (the one 26, 16:46:21, the aquamarine smallshell's claw 1
  off). 1 in the week so far.
  2026-12-23 (nightly, the damage reviews of the TT runner stretches of 2026-12-22, 32 incidents on level 1): 4 numbers
  of 25-35 on Logan (27 08:47:50, 27 10:15:12, 31 10:29:46, 31 14:41:10), each with an awake dungeon-nest crab 0-1 off
  1.7-2.0 s after its '*digs*' (a pincer crab's '*emerges*' 3-4 off): none without a named source within 1. Still 1 in
  the week.
  2026-12-24 (nightly, captures 20261223_174557 and 20261223_211309): 2 numbers of 25-35 on Logan on level 1 (26 at
  2026-12-23 23:40:40, 26 at 23:41:35), each with an awake dungeon-nest crab 1 off: none without a source. Still 1.
  2026-12-25 (nightly, the damage reviews of every runner stretch of the window 2026-12-18 to 12-25 with tonight's
  damage_review, 14,599 s on level 1): 20 numbers of 25-35 on Logan, each with a named source awake 0-1 off (the
  dungeon-nest crab's dig 14, the smallshells' claws 5, a bottomfeeder's feed 1). The 31 at 21:20:55.85 is one of the 14.
- **Answer** (2026-12-25, nightly): the dungeon-nest crab's dig. It lay under Logan's tile at the number (0 off), 1.82 s
  after its '*digs*' with him on the tile for 3.76 s; the first review had not named it, the crab being under ground [INFERENCE] (docs/SIM.md
  "Tidal Tomb: the nest crab's dig read after it went under"). The pincer crab 2 off had come up 1.49 s before, idle: no
  reach 2 for it, no change to the data.

### loot-pets-clear-live: the loot walk off hurt fighting pets (built, off; the patrol hold is on since 2026-12-24) (done 2026-12-25)

- **Added**: 2026-12-19, run review hunt-20261219-203304-a3c8 finding 2 (the 21:14:10 loot walk 15 steps off while
  FlUOrencePugh fought at 57 %, dead at 21:14:36, the start of the chain to Logan's death at 21:15:16; 'All Patrol' at
  21:13:07 to the drowned mariner 6 s after the zoa's refusal). Built in ac2d533 behind `tamer.LOOT_PETS_CLEAR` and
  `tamer.PATROL_HOLD`, both off: level 3 batches better (runs with a death 9 -> 8, value/h +8 %), level 2 worse
  (2 -> 4, damage on Logan 375 -> 430/h; docs/SIM.md "Tidal Tomb: no loot walk off the hurt pets, a patrol refusal
  holds").
- **Where**: tidal_tomb levels 2-3; any scenario with --crawl and pets.
- **Question**: live, how often does a loot walk start while a pet under --pet-heal-at fights beyond --vet-range of the
  loot tile (or a pet's ghost lies with a monster awake), and how often does a pet die within 30 s after one? How often
  does an 'All Patrol' go out within 15 s of a "no 'All Patrol' at ..." refusal, and does a fight follow at the refused
  monster?
- **Until then**: `LOOT_PETS_CLEAR` off (harness/tamer.py), `PATROL_HOLD` on since 2026-12-24.
- **Look**: over the night's task logs (`logs/tasks/hunt-*.log`), the "to the corpse: looting from" lines with the pets'
  hits and positions from `python harness/play_review.py --task <id> --moment <HH:MM:SS>` at each; pet deaths ("is
  dead:") within 30 s after; and "no 'All Patrol' at" followed by "said \"All Patrol\"" within 15 s.
- **Decide**: 10 such loot walks or 5 such patrols. A pet death within 30 s after 3 or more of 10 loot walks: rerun the
  level 2 and level 3 batches with `--set tamer.LOOT_PETS_CLEAR=True` on a frozen prior and turn it on if the pooled
  runs with a death don't rise. The same for `PATROL_HOLD` with 2 or more of 5 patrols leading to a fight at the refused
  monster. Fewer: report only.
- **Evidence so far**: 2026-12-19 one each (hunt-20261219-203304-a3c8, 21:13:07 and 21:14:10).
  2026-12-21 (nightly, the 32 hunt task logs from 2026-12-20 09:00 on): 13 "said \"All Patrol\"" within 15 s of a
  "no 'All Patrol' at" (TT 115911-f669, 124424-292a x2, 135225-1986, 152104-ca40 x2, 160551-c6fa x2, 172347-259a; Aegis
  192904-dd63 x3, 001930-9f4c); a fight at the refused monster within 60 s after 8 of them (12:14:07 mariner, 12:48:02
  shellpod, 14:04:28 toxic zoa, 15:31:09 buccaneer, 15:40:15 astral zoa, 16:08:08 mariner, 16:27:28 buccaneer, 19:44:02
  blood sorcerer). Loot walks: 726 "looting from" lines, not classified by the pets' hits and range (play_review per
  walk not run); a pet death within 30 s after 3 of them (115911-f669 12:01:34, 132102-03e1 13:44:56 both pets,
  154959-3959 16:05:09).
  2026-12-22 (nightly, the 18 hunt task logs 2026-12-21 08:42-23:55, TT, Winterlands and Aegis): 12 "said \"All
  Patrol\"" within 15 s of a "no 'All Patrol' at" (TT 124123-7b29 x3, 154353-6a3d x8; Winterlands 223719-7293 x1); a
  patrol or fight at the refused monster within 60 s after 7 of them (13:37:03 toxic zoa, 16:25:05 astral zoa, 18:05:06
  toxic zoa, 18:06:04 astral zoa, 18:14:58 combustive zoa, 19:14:04 buccaneer, 23:07:50 wintergrip). Loot walks: 504
  "looting from" lines, not classified by the pets' hits and range; a pet death within 30 s after 5 of them in 3
  episodes (124123-7b29 12:51:21; 223719-7293 23:46:15-17 and 23:53:58-23:54:04). The PATROL_HOLD count (5 patrols, 2+
  fights) is met since 2026-12-21; its level 2/3 batches were not run here.
  2026-12-23 (nightly, the 15 hunt task logs 2026-12-22 08:14 to 2026-12-23 01:32, TT and Winterlands): 10 "said \"All
  Patrol\"" within 15 s of a "no 'All Patrol' at" (TT 091902-e773, 095218-64a9, 134734-d3b7 x2, 213233-5933 x4;
  Winterlands 164001-8c07, 205956-c72e); a patrol or fight at the refused monster within 60 s after 7 of them (09:23:40
  astral zoa, 11:12:28 astral zoa, 14:04:42 mariner, 17:01:27 wintergrip, 21:14:10 wintergrip, 21:34:15 astral zoa,
  22:16:55 astral zoa). Loot walks: 451 "looting from" lines, not classified by the pets' hits and range; a pet "is
  dead:" line within 30 s after one 11 times (084608-5b36 08:52:37, 09:17:42; 095218-64a9 11:06:48, 11:13:52, 11:14:10,
  11:21:58; 120246-7977 12:36:53; 123859-64b5 13:19:11; 134734-d3b7 13:52:21; 213233-5933 22:47:10-17 both pets). The
  PATROL_HOLD count is met; its level 2/3 batches not run (no batch over 2 runs tonight).
  2026-12-24 (nightly, the 10 hunt task logs 2026-12-23 11:10 to 2026-12-24 02:00, TT and Winterlands): 6 such patrols, a
  fight at the refused monster within 60 s after 5 (11:28:54 astral zoa, 13:03:40 giant astral zoa, 15:29:46 astral zoa,
  23:36:58 buccaneer with three pet deaths, 23:55:28 mariner). Batches level 2 (32 runs) and 3 (48 runs): with
  `PATROL_HOLD` 13 -> 12 runs with a death, value an hour up on both; with the sets of 2026-12-19 16 -> 16 in 112. **It is
  on** (docs/SIM.md "Tidal Tomb: no loot walk off the hurt pets, a patrol refusal holds"). Loot walks: 431 "looting
  from" lines, a pet dead within 30 s after 2 (171047-24f6 17:15:09, 001353-5d2f 01:10:08): the loot half stays open.
  2026-12-25 (nightly, the 19 hunt task logs 2026-12-24 11:06 to 2026-12-25 03:00, each "looting from" line set beside the
  pets' hits and tiles in a WorldRuntime replay of capture 20261224_105200): 633 loot walks, 91 of them ones the rule
  would have held (a pet under 95 % fighting, or a ghost, and a fighting pet beyond 5 of the loot tile, or a monster awake
  by the ghost: Tidal Tomb 40, Winterlands 51); a pet dead within 30 s after 1 of the 91 (230239-3db4 23:26:34,
  ScarletUOhansson at 88 % 6 off, dead at 23:26:48). Any loot walk: 4 episodes (132939-b452 13:39:23, 141006-5bb5 14:28:14
  both pets, 202436-f8d4 21:36:44, and that one).
- **Answer** (2026-12-25, nightly): 91 such walks (10 asked), a pet death after 1 (3 of 10 asked): `LOOT_PETS_CLEAR` stays
  off, no batches rerun. The patrol half was answered on 2026-12-24 (`PATROL_HOLD` on).

### vet-channel-out-of-reach: FIX: a vet channel ends with the pets a tile or two out of reach (done 2026-12-25)

- **Added**: 2026-12-25, the user's word (see astral-volley-keep). Run review hunt-20261224-202436-f8d4 finding 2.
- **Where**: tidal_tomb; any scenario with pets and --vet-range.
- **Question**: none.
- **Until then**: `Team.dip` alone steps in for a finish, and only for pets inside an area hit wider than the vet range
  (`Team.wide`); `Team.to_pet` returns while a channel runs. 14 of 309 channels ended "too far from every pet at the finish",
  5 of them for a pet at 20-57 %; two of the run's three pet deaths came 6-9 s after one.
- **Look**: the "too far from every pet" lines in hunt-20261224-202436-f8d4, e.g. 20:26:13 (pet 20 %, 6 off, Logan still),
  20:34:23, 20:42:16 (gone to loot mid-channel), 21:21:49.
- **Decide**: already settled: the dip serves any channel begun for a pet under its heal threshold that is beyond
  --vet-range as the finish nears, with the same tile choice, timing and refusals; no corpse walk out of that pet's reach
  while such a channel runs. Test: a pet drifting from 4 to 6 off in mid-channel: a step in, the channel heals. Batch:
  Tidal Tomb 3; "too far" lines a run, value/h, runs with a Logan death. Not kept if damage on Logan rises with no value.
- **Evidence so far**: 2026-12-24: 14 of 309.
  2026-12-25 (nightly): 886 of 12,832 over the hunt logs of 2026-12-18 to 12-25 (6.9 %).
- **Answer** (2026-12-25): built and on (`tamer.DIP_FAR`, `Team.vet_waiting`, `Team.vet_corpse`). Tidal Tomb 3, 32 runs each:
  "too far" 3.7 -> 1.8 a run, runs with a Logan death 4 -> 2, value 237,203 -> 244,946 an hour, damage on Logan 442 -> 421
  an hour, pet deaths 47 -> 26. docs/SIM.md "Tidal Tomb: the vet channels that ended out of reach"; test_sim
  `test_vet_channel_drift`. The next live runs' "too far" share against 6.9 % is the check that it works there.

### astral-volley-keep: FIX: the giant astral zoa's volley is not in the data, so Logan stands 2 tiles too close (done 2026-12-25)

- **Added**: 2026-12-25, the user's word: "have the nightly agent fix those issues" (the six FIX items here, in this
  order; each is a job to do on the first night, its evidence already in). Run review hunt-20261224-202436-f8d4 finding 1.
- **Where**: tidal_tomb, levels 2-3; giant astral zoa (and the giant toxic zoa, if the captures show it).
- **Question**: none on the astral: it has the volley. Does the giant toxic zoa have one too?
- **Until then**: `specials."giant astral zoa"` in harness/data/sim/tidal_tomb.json has no "volley" (the giant combustive
  zoa's has: radius 6, every 20 s), so `tamer.TARGET_AREA_FAR["giant astral zoa"]` is (12, 5), not (12, 7), and
  `Team.dip_zone` is empty at --vet-range 5: he stays 4-5 off the pets instead of dipping in for the finish.
- **Look**: a 0x36D4 effect from the zoa at two or more of us in one instant, in session_20261224_105200 and the captures
  docs/NOTES.md "The zoas' volley" names; the interval, the farthest of us hit from the target, the numbers on Logan and
  on the pets. The three on Logan: 21:37:51.35 (-31), 21:48:12.38 (-33), 21:48:15.72 (-31), each 4-5 off the pets. The
  same scan for the giant toxic zoa.
- **Decide**: already settled for the astral: add the volley with the measured numbers. For the toxic: add it on 3 or more
  volleys, else write "not seen, n fights" in its note. Test: `TARGET_AREA_FAR["giant astral zoa"]` is (12, 7) and a hurt
  pet beside one gets a dip, not a stay. Batch: Tidal Tomb 3, the volley in both arms, the old keep against the new. Keep
  by AGENTS.md's rule (runs with a Logan death, value/h, damage on Logan). `know add` with entity "giant astral zoa".
- **Evidence so far**: 2026-12-24: 3 on Logan, 95 of the run's 211 damage; the 2026-10-31 scan had 20 volleys in 454 s.
  2026-12-25 (nightly): the data had it already, from the nightly of 2026-12-24 (65 volleys of the astral's in 14 captures,
  14 of the toxic's); 14 more of the giant astral's in 20261224_105200, on Logan in 10.
- **Answer** (2026-12-25): both have it. `TARGET_AREA_FAR` is (12, 7) for the giant astral and the giant toxic zoa, and
  `Team.dip_zone` holds them at --vet-range 5. The three on Logan of 2026-12-24 fit the radius of 6: he stood 4 off the
  nearest pet struck with him (4, 5 and 5 off the farther one). The batch of the old keep was cut off by its time
  limit: no comparison. docs/SIM.md "Tidal Tomb: the giant zoas' volley against the
  evening of 2026-12-24"; test_sim `test_giant_zoa_volley_keep`.

### standoff-hit-only-live: does the stand-off's "no route within 6 steps" loop under a wind-up still happen live? (done 2026-12-24)

- **Added**: 2026-12-19, run review hunt-20261219-182310-3522 finding 1: live 19:39:16-20 on Tidal Tomb level 3
  "stand-off cut short: out of charge reach: no route within 6 steps from (7144, 2131)" 13 times with no step, 2 off a
  giant combustive zoa's scorch wind-up, the scorch -43. `tamer.STANDOFF_HIT_ONLY` (off the hit due alone when no
  tile is clear of every reach) had a run more with a death in two simulator batches of three, both long after its
  firing (docs/SIM.md "Tidal Tomb level 3: the regroup past the zoa's reach").
- **Where**: any dungeon with a scorch, spray or ground mark (Tidal Tomb levels 2-3 first).
- **Question**: how often does a spray or ground mark come due on Logan with the stand-off logging "no route within
  6 steps" until it lands, and what does it cost him (numbers in the 5 s after the wind-up)?
- **Until then**: `STANDOFF_HIT_ONLY = False` (harness/tamer.py). The live case was during a regroup with the pets on
  follow beside him; the regroup is gone since 2026-12-20 (pets stay on guard), so it should be rarer.
- **Look**: over the night's task logs (`logs/tasks/hunt-*.log`), each "scorch wind-up on" / "spray" / "wind-up on"
  line followed within 5 s by 2+ "stand-off cut short: ... no route within" lines; the damage review
  (`python harness/damage_review.py <task id>`) for the number on Logan from that hit.
- **Decide**: 5 such loops. 3 or more with a number on Logan from the hit: turn `STANDOFF_HIT_ONLY` on (its test
  `test_standoff_scorch_hit_only` then without the switch flip; docs/HUNT_LOOP.md, docs/SIM.md). Fewer: report only.
- **Evidence so far**: 2026-12-19 one loop (19:39:16-20, hunt-20261219-182310-3522), -43.
  2026-12-22 (nightly, the 18 hunt task logs 2026-12-21 08:42-23:55): 316 wind-up/spray lines, none followed within
  5 s by 2+ "stand-off cut short: ... no route within" (4 such lines in all). 1 loop of the 5.
  2026-12-23 (nightly, the 15 hunt task logs 2026-12-22 08:14 to 2026-12-23 01:32): 379 wind-up/spray lines, none
  followed within 5 s by 2+ "stand-off cut short: ... no route within" (1 such line in all). Still 1 loop of the 5.
  2026-12-24 (nightly, the 10 hunt task logs 2026-12-23 11:10 to 2026-12-24 02:35, TT and Winterlands): 306 wind-up/spray
  lines, one loop: 16:14:23-27 (hunt-20261223-152505-36b8, Tidal Tomb level 2), 52 refusals, the scorch -35 and its burn
  -33. 2 loops of the 5, both with a number.
- **Answer** (2026-12-24): yes, about one in 500 wind-ups, and it cost him the hit both times. The switch's count of 5 was
  not met and it stays off, but the loop is gone without it: refused once, the stand-off steps off the hit due alone from
  the next tick (`tamer.STANDOFF_STUCK_S`), and a stand-off with no way leaves the tick to the rest of care. With that the
  switch only saves the one refused tick, so there is nothing left to decide. test_sim `test_standoff_no_route_scorch`.

### winterlands-assumed-numbers: the Winterlands simulator's guessed reaches, cadences and respawn (done 2026-12-24)

- **Added**: 2026-12-19, the Winterlands simulator build (docs/SIM.md "Winterlands"; user: "build a simulator for
  Winterlands and prove that your runner actually does a good job before we try again live").
- **Where**: winterlands (Normal and Hard islands; shardling, snow serpent, black ice, packed snow, every spawn).
- **Question**: five numbers the scenario guessed, three of which the live runner reads as keep-off rules: the
  shardling's shard radius round its target (5), the snow serpent's surfacing radius (6), black ice's ranged hit on
  Logan (its pets' 66-77 stands in), the packed snow's roll cadence (every 14 s) and radius (1), the respawn (180-360 s).
- **Until then**: `harness/data/sim/winterlands.json` `specials.shardling[0].radius`, `specials["snow serpent"][0]
  .radius`, `ranged_observed["black ice"]`, `specials["packed snow"][0]` `every_s`/`radius`, `defaults.respawn_s`;
  the live runner's TARGET_AREA from the first two (tamer, read from the scenario).
- **Look**: on a night with Winterlands play: `python harness/damage_review.py --window <the stretch>` for each
  session in the day's capture; per hit of these kinds, the victim's distance from the landing tile (the shard art,
  the serpent's surfacing tile, the packed snow's 'You are bowled over!'), and black ice's numbers on Logan with its
  distance; re-sightings of a spawn point after its kill for the respawn.
- **Decide**: 10+ shard and surfacing hits each (hit and missed ours within 8 of the landing) set the radius to the
  largest distance hit; 3+ black ice numbers on Logan set `damage_player`, none in 10+ fights with it in range sets
  `none`; 5+ re-sightings set `respawn_s`. Change the scenario's numbers and their notes, rerun the docs/SIM.md
  "Winterlands" batch, record the result there.
- **Evidence so far**: 2026-12-20 (commit 703d527, captures 20261219_115610 and 20261219_230549): the shard radius
  is settled at 6, measured from where the victim stood at the burst (17 of 17 hit within 6, 0 of 16 at 7+), and the
  burst comes 2.92-3.20 s after the crystal 0xA248 lands (know #17404). Black ice has no ranged hit: it sprays a 90°
  cone 0.58-0.62 s after action 5, hitting 61-86 on Logan (n=6) at 5-10 tiles (know #17403). Its 12-tile reach is a
  guess: he was hit at 10 and spared at 16. The kobold device reaches 1 (6 of 6 hit at 0-1, 0 of 15 at 2; #17405).
  Still open: the black ice cone's reach, the serpent's radius 6, the packed snow's cadence and radius, and the respawn.
  2026-12-21 (nightly): respawn only (see winterlands-workshop-respawn): the workshop kinds re-sighted within 3 tiles of
  their kill 110 times in the same stretch, 113-1,279 s, median 276 s (`defaults.respawn_s` 180-360). Shard, serpent,
  black ice and packed snow not run.
  2026-12-22 (nightly, the damage reviews of the 7 Winterlands runner stretches of 2026-12-21, 4.37 h, and aoe_scan
  over captures 20261221_081633, 20261221_124038, 20261221_154232): black ice's cone on Logan 5 times ("Ice shards
  pierce your armor!" 0.65-1.05 s after its action 5), 64-76 (median 71), at 4, 7, 13, 14 and 16 tiles from it: its
  reach is past the 12 guessed. Packed snow: 92 '*packs snow*' by 39 snows, the gaps of one snow under 60 s 7.5-12.3 s
  (n=53, median 8.0; the scenario's `every_s` 14); 'You are bowled over!' on Logan 4 times, 3-13 off the snow at its
  emote (it rolls), its landing tile not read. Serpent surfacings and respawn not run.
  2026-12-23 (nightly, a WorldRuntime replay of capture 20261221_154232 over the 8 Winterlands tasks of 2026-12-22):
  black ice's cone on Logan 11 times ("Ice shards pierce your armor!" 0.70-0.94 s after its action 5), 63-72 (median
  67), at 4, 4, 6, 6, 6, 10, 11, 11, 13, 13 and 14 tiles; its action 5 with no line on him 5 times at 9-17. Packed snow:
  128 '*packs snow*' by 45 snows, the gaps of one snow under 60 s 7.5-15.0 s (n=83, median 8.0; `every_s` 14); 'You are
  bowled over!' on Logan 5 times (30-49), 3-12 off the snow at its emote 1.1-1.6 s before, its landing tile not read.
  Serpent surfacings and respawn not run.
  2026-12-24 (nightly, a WorldRuntime replay of the eight tags of `calibration.tags`, 20.0 h on the island): 80
  '*submerges*', 65 with the serpent seen up again: Logan hit 18 of 31 times within 6 of it, 0 of 21 at 7-12, the pets
  67 of 112 within 6. 405 '*packs snow*': it rolls down the line to the tile its target stood on at the cue, 1.02 s and
  0.065 s a tile after it; on the line hit 7 of 7, 1 off it 11 of 22, 2 off 0 of 25, 3+ off 1 of 262. Respawn, of 3,750
  deaths with Logan staying within 16 of the spot counted till he left (Kaplan-Meier): none in 120 s, half by 176 s, 69 %
  by 224 s.
- **Answer** (2026-12-24, nightly): the shard radius 6 (2026-12-20); the serpent's 6, each within it hit with 0.6 (Logan
  0.58); black ice no ranged hit, its cone 18 long (2026-12-22); the packed snow's roll every 8.0 s down its line, 1
  wide (`specials."packed snow"[0].roll`); `defaults.respawn_s` 180-360 -> 120-240. docs/SIM.md "Winterlands: the packed
  snow's roll, the casters' spells, the spawns and the gifts (nightly 2026-12-24)", its batches there.

### winterlands-mirror-ice-pets: why do the pets turn back from a mirror ice that shows as Logan? (done 2026-12-24)

- **Added**: 2026-12-20, live hunt-20261220-085944-860d 09:16:24-09:16:40: the mirror ice 0x0015DDA2 showed as "logan
  wolf" (its name and our look) from 13 tiles; three 'All Kill' at it, each time the pets walked 4-5 tiles toward it
  and came back to Logan, then "neither fighting the pets nor us for 15 s; skipping it".
- **Where**: winterlands (mirror ice, both instances).
- **Question**: do the pets refuse a target that looks like their master (the server's pet AI), lose it on its
  '*reflects*', or is it range or pathing? Should the runner pull mirror ice at all?
- **Until then**: it is pulled and skipped after 15 s like any target the pets don't take.
- **Look**: on a night with Winterlands play, every mirror ice in the day's capture (`play_review --moment` round each
  'All Kill' at one): its name and body before and after '*reflects*', the pets' path, whether any pet ever hit it,
  and the kills of mirror ice by our pets with what came first.
- **Decide**: pets never hit one that shows as us (3+ cases) → `--never-aggro` it in Winterlands while it shows as us
  (or for good); pets take it when it doesn't → only then; otherwise record what was seen.
- **Evidence so far**: the one case above.
  2026-12-21 (nightly, the Winterlands task logs 2026-12-20 09:00 to 2026-12-21 00:19): 7 more mirror ice that showed
  as "Logan Wolf" (0x0015ED2E, 0x001AD8D0, 0x001C72EE, 0x001CD5B3, 0x001FCFD4, 0x001FE31D, 0x00203ED7); 6 killed by the
  pets under that name, 2 dropped after 15 s first (0x001C72EE then killed as mirror ice, 0x00203ED7 then killed as us);
  of the 14 mirror ice targeted in all, 12 killed.
  2026-12-22 (nightly, the 10 Winterlands task logs of 2026-12-21): 1 mirror ice targeted (210522-3022 0x0010A51F,
  21:22:00 'All Kill' at it as "mirror ice" 12 off; it left the client's world at 21:22:06, came back at 21:22:19 named
  "FlUOrencePugh", a pet's look, and the pets killed it at 21:22:23). None showed as Logan.
  2026-12-23 (nightly, the 8 Winterlands task logs of 2026-12-22): 1 mirror ice targeted (081415-616d 0x00173BF4,
  08:30:58 'All Kill' at it as "mirror ice" 12 off; from 08:31:03 it showed as "Logan Wolf" and two more 'All Kill' at
  it 12 and 10 off with no pet on it; dropped after 15 s at 08:31:13; at 08:31:50 it showed as "FlUOrencePugh" 3 off,
  'All Kill', killed by the pets at 08:31:58). 1 more that showed as us with no pet hit on it under that name.
  2026-12-24 (nightly, a WorldRuntime replay of the eight tags of `calibration.tags`): of 21 mirror ice targeted or hit
  11 showed as "Logan Wolf" at some time; 8 of them the pets killed or fought under that name (12-31 numbers on each),
  3 (0x0015DDA2, 0x001C72EE, 0x00173BF4) had 'All Kill's and no number for the 31 s they showed so, and were killed after
  it changed. All 21 died. (A mirror ice shows as other players' pets too: "davebug", an unknown type of the digest.)
- **Answer** (2026-12-24, nightly): the pets do take one that shows as us, 8 of 11 times; the 3 they turned back from cost
  the 15 s skip and were killed later. Recorded, no change.

### buccaneer-hook-reach: how far does the drowned buccaneer's hook bleed reach, and is its animation 19 a shot? (done 2026-12-24)

- **Added**: 2026-12-19, run review hunt-20261219-144506-d5fc finding 1: live 15:10:05.44 on Tidal Tomb level 3 the
  hook bled Logan standing 5 off it (86 in 5 ticks); the scenario had radius 1.
- **Where**: tidal_tomb level 3 and marinerbane (drowned buccaneer).
- **Question**: the hook lands on its target up to 11 off and on each of us within 0 or 1 of that one (29 hooks; the
  stack on Logan 8 off as its target at 21:00:31 with the pets a step from him spared; the three hooked at 15:10:05
  within 1 of one another): is the radius round the target 0 or 1, is the reach farther than 11, and does it hook each
  of its combatants (whoever barded or hit it) rather than its one target? Is the buccaneer's animation 19 (0.40-0.56 s
  before each hook, and alone 5 of 9 times) its shot, and the 43 on Logan 8 off at 15:09:46.30 that shot's number?
- **Until then**: `harness/data/sim/tidal_tomb.json` specials "drowned buccaneer" burst "bleed" `center` "target",
  `reach` 11, `radius` 1 (its `hook_note`; tamer.TARGET_AREA (11, 2): Logan 2+ off the pets within 11 of an awake one);
  its shots are the kb's (ai ranged, scenario.creature_spec), no `ranged_observed` entry.
- **Look**: for each Tidal Tomb capture of the night, the buccaneers' animation 14 and the buff 21 (icon) updates on
  Logan and the pets 0.2-0.6 s after it, with each one's distance to the buccaneer then (the replay through
  `world.runtime.WorldRuntime`, as `harness/sim/aoe_scan.py` does; its `buff` rows carry icon 21); and the numbers on
  any of ours within 0.1 s after its animation 19, with the distance and no other monster's swing animation within
  0.3 s before.
- **Decide**: radius: 3+ hooks with one of ours exactly 1 from the one hooked (not the target's tile) and that one
  spared -> `radius` 0 (TARGET_AREA's keep 2 -> 1); hit -> keep 1. Reach: a stack 12+ off -> that distance. Combatants:
  a stack on one 2+ from every other one hooked while that one barded or hit it -> report the pattern (a sim `center`
  for it). Shot: 3+ numbers on ours within 0.1 s of its animation 19 with no other swing
  -> a `ranged_observed` "drowned buccaneer" entry (cast_action 19, the numbers, every_s from the gaps); else report.
- **Evidence so far**: 2026-12-19: captures 20261027_220057, 20261218_190918, 20261219_115610: hooks 6; Logan hit 1 of
  6 (at 5; missed at 6, 6, 7, 8, 9), the pets 9 of 9 at 1-4, 0 of 3 at 7-15; animation 19 with a number once (43, 8 off).
  2026-12-19 21:00 (hunt-20261219-203304-a3c8): the same captures through 21:00, 29 hooks: Logan hit 2 (5 off a tile from
  the pets; 8 off as its target, the pets a step from him spared), missed 27 at 5-17; the pets hooked up to 11 off it,
  one alone twice with the other 3-4 from her spared.
  2026-12-21 (nightly, capture 20261220_113238's TT stretches 2026-12-20 11:59-17:56, a WorldRuntime replay of the
  buccaneers' 0x6E and buff 21 on ours 0.2-0.6 s after): 50 animation 14, 38 with a hook; hooked up to 10 off, Logan 3
  (alone once, 8 off at 16:25:57); one of ours exactly 1 from a hooked one: spared 1, hooked too 9. Animation 19: 43,
  24 with a number on ours within 0.1 s, all FlUOrencePugh: 16 at 1-2 off, 8 at 3-10 off (32-54; 13:11:32, 13:12:26,
  13:12:48, 13:15:29, 14:46:07, 14:47:12, 14:47:28, 16:30:01); other monsters' swings before them not checked.
  2026-12-22 (nightly, a WorldRuntime replay of the TT stretches of 20261221_081633, 20261221_124038 and
  20261221_154232 to 19:41, the manual Marinerbane stretch left out): 40 animation 14, 29 with buff 21 on ours 0.2-0.6 s
  after; hooked up to 10 off; Logan hooked 0, spared at 1-15 off 29 times (once at 1); one of ours exactly 1 from a
  hooked one: hooked 4, spared 0 (in all now hooked 13, spared 1: the radius stays 1). Animation 19: 32, 15 with a number
  on ours within 0.1 s, 14 of them with no other monster's animation within 2 of the one hit in the 0.3 s before;
  7 at 3-10 off (6 with no other animation: FlUOrencePugh 55, 56, 58, 48, ScarletUOhansson 53, and Logan 41 3 off at
  12:52:26.05). The shot's 3 numbers are met; the `ranged_observed` entry (every_s from the gaps) not written here.
  2026-12-23 (nightly, a WorldRuntime replay of capture 20261221_154232 2026-12-22 04:00 to 2026-12-23 04:00): 55
  animation 14, 35 with buff 21 on ours 0.2-0.6 s after; hooked up to 7 off; Logan hooked once (6 off, 09:17:33.88, the
  pet beside him hooked too), spared at 2-18 off 34 times; one of ours exactly 1 from a hooked one: hooked 6, spared 1
  (Logan 1 from the two hooked pets at 11:22:15.46; a pet's ghost 1 off at 09:17:33.88 left out) (in all now hooked 19,
  spared 2: the radius stays 1). Animation 19: 45, 25 with a number on ours within 0.1 s, all but one with no other
  monster's animation within 2 of the one hit in the 0.3 s before; at 3-10 off 7 (FlUOrencePugh 56, 52, 56, 54, 57;
  Logan 36 8 off at 11:20:57.24, 41 4 off at 11:22:14.97); the gaps of one buccaneer's animation 19 under 30 s 4.0-23.5
  s (n=26, median 7.0). The shot's count is met; the `ranged_observed` entry not written (its drift batch is over the 2
  runs allowed tonight).
  2026-12-24 (nightly, a replay of 14 captures' level 3): 192 hooks (animation 14), 142 with a new bleed stack on one
  of ours; Logan in its sight within 11 at 58 of those: on him alone 2 (8 off it, the pets 1 and 4 from him:
  2026-12-19 21:00:31, 2026-12-20 16:25:57), with the pets a tile from him 3. Animation 18 or 19: 248, 142 with a
  number on ours at once, 1-12 off (10 from 10, 2 from 12); one every 6.2 s (n=177 gaps under 30 s, p10 4.3, p90 9.2);
  pets 47-56 (median 52, n=138), Logan 34-47 (median 41, n=7).
- **Answer** (2026-12-24, nightly): the hook's radius stays 1 (19 hooked, 2 spared 1 off a hooked one) and its reach 11;
  now and then it picks Logan over the pet it fights (`at_player_p` 0.03 on the special, `World._burst_target`; test_sim
  `test_tidal_buccaneer_hook`). Animations 18 and 19 are its shot: `ranged_observed."drowned buccaneer"` (cast_action 19,
  every 6.2 s, range 12, hit_chance 0.57, 0.13 of them at Logan in its sight).

### giant-zoa-discord-aggro: does a Discordance from in its sight turn a held giant zoa onto Logan? (done 2026-12-24)

- **Added**: 2026-12-19, run review hunt-20261219-130056-6097 finding 1 and its unknowns ("The simulator should be
  checked for whether a Discordance from in sight can make the zoa pick Logan as its target"). Knowledge #17370.
- **Where**: tidal_tomb, levels 2-3; giant astral zoa, giant combustive zoa, giant toxic zoa (and the plain zoas).
- **Question**: live 13:06:01 a Discordance on a giant astral zoa the pets held at 88/83 % (Logan 10 off, in its sight)
  was followed by two of its 0x36D4 bolts on Logan (-36, -35) within 8 s; its single spells otherwise go at the pets.
  Is it the Discordance (a bard act's aggro after the pets' damage) or only Logan in its sight within its reach that
  turns its spells on him, and how often? Also: is that bolt its single spell (`ranged_observed`) or its astral burst
  delivered as a projectile (damage_review labelled the two "shot" and "cast")?
- **Until then**: the simulator answers neither way. A bard act draws threat only while no pet has hurt the monster
  (harness/sim/world.py `World._act`, `bard.act_threat`), so a Discordance never turns a held zoa; the giant zoas'
  single spell goes at Logan instead of the pet at the global `SHOT_AT_PLAYER_P` 0.2 when he is in its sight within
  its range (tidal_tomb.json `ranged_observed."giant astral zoa"` has no `at_player_p`; the plain zoas' is 0.03). The
  runner's cover backs away from a shooter the pets stand on (tamer.COVER_NO_NEARER, on); the rule that keeps Logan
  out of a held burst caster's sight for a song while the pets are at 75 %+ (tamer.BARD_STEP_HELD) is built but off:
  without the turn the simulator sees only the songs it loses (docs/SIM.md "Tidal Tomb level 3: the bard step and the
  cover at a held giant zoa (2026-12-19)").
- **Look**: in the captures, every Discordance/Peacemaking/Provocation success on a zoa (the `bard` lines in the task
  logs, "Discordance on a giant astral zoa: success") with a pet's damage on it before; for each, Logan's distance and
  whether he was in its sight (aggro.View.sees), and the zoa's 0xC0 effects (0x36D4 and its fire column) and numbers
  on Logan in the next 15 s against the same window before the skill. Beside it, the giant zoas' spells on Logan
  against on the pets with Logan in their sight and no bard act within 15 s (`python harness/sim/shot_scan.py --logs
  <main checkout>/logs --type "giant astral zoa"`, and the same for the combustive and toxic giants).
- **Decide**: 15 bard successes on held zoas with Logan in sight: spells on him in 15 s after the skill at 3x or more
  the rate without one: the Discordance draws them; give `bard.act_threat` a held-target share for the zoas in the
  simulator (World._act) and a test, then the level 3 batch (docs/SIM.md "Tidal Tomb level 3: the bard step and the
  cover at a held giant zoa") with `--set tamer.BARD_STEP_HELD=True` against without, and turn it on if it passes
  AGENTS.md's keep rule; else record the giants' own `at_player_p` from the no-bard windows in tidal_tomb.json
  `ranged_observed` and close. The 0x36D4 question: name the effect in `ranged_observed."giant astral
  zoa".effect` or the astral burst's, whichever its numbers match.
- **Evidence so far**: 2026-12-19: 1 Discordance (hunt-20261219-130056-6097 13:06:01), 2 bolts on Logan after it.
  2026-12-21 (nightly, the 9 TT task logs 2026-12-20 11:59-17:56 and their reviews' damage.json): 30 bard successes on
  giant zoas (Discordance 15, Peacemaking 14, Provocation 1); numbers on Logan with a giant zoa's cast, shot or
  animation in the incident: 6 in the 15 s after, 2 in the 15 s before. Held (pet damage before) and Logan in its sight
  not checked; shot_scan not run.
  2026-12-22 (nightly, the 3 TT task logs of 2026-12-21 and their stretches' damage reviews): 41 bard successes on
  giant zoas (Discordance 23, Peacemaking 17, Provocation 1); numbers on Logan with a giant zoa's cast, shot or
  animation in the incident: 7 in the 15 s after, 4 in the 15 s before (3 of them in both). Held and sight not checked;
  shot_scan not run.
  2026-12-23 (nightly, the 5 TT task logs of 2026-12-22 and a WorldRuntime replay of capture 20261221_154232): 69 bard
  successes on giant zoas (Discordance 43, Peacemaking 22, Provocation 4); a giant zoa's 0x36D4 at Logan with a number
  on him 1.5 s after: 7 in the 15 s after a success, 4 in the 15 s before. The 0x36D4 from a giant zoa went to Logan 11
  times (astral 6, combustive 5), each with a number on him and on both pets at the same instant 0.47-0.59 s after
  (Logan 34-42), and 18 more to each pet: sent to every one of ours it hits at once, an area hit's delivery, not a
  single spell. Held and sight not checked; shot_scan not run.
  2026-12-24 (nightly, a replay of 14 captures, 20261024_102346 to 20261223_211309): 110 bard successes on giant zoas
  the pets held (a live pet within 3) with Logan in their sight within 12 (los.Sight); their single spells (0x3709 or
  0x36BD in the family's hue) in the 15 s after one: on Logan 0, on a pet 25; with no bard act in the 15 s before: on
  Logan 10, on a pet 223 (0.043). The 0x36D4 is the zoas' volley (130 of the giants': on each of us within 6 of its
  target at once).
- **Answer** (2026-12-24, nightly; 110 successes, 258 spells): no. After a bard success the held zoa's spells go at him
  no more often (0 of 25 against 10 of 233): `ranged_observed` `at_player_p` 0.04 for the giant astral and toxic zoas
  (the default 0.2 before; the combustive's 0.06 stays), their single spell every 10.8 s, `tamer.BARD_STEP_HELD` left
  off. The 0x36D4 question: neither; it is their volley, now a special of both (docs/SIM.md "Tidal Tomb: the serpent
  strikes one tile, the giant zoas' four spells (nightly 2026-12-24)").

### lowtide-scavenger-swing: the lowtide scavenger's '*takes large swing*' reach (done 2026-12-22)

- **Added**: 2026-12-19, run review hunt-20261219-203304-a3c8 ("Unknown": '*takes large swing*' 29 on Logan 1 off).
- **Where**: tidal_tomb, level 1, lowtide scavenger.
- **Question**: does the large swing hit beyond 1 tile (an area swing round the scavenger, or a line), and whom does it
  hit: only its target, or each of us within some radius?
- **Until then**: the scavenger is a plain melee monster (reach 1) in harness/data/sim/tidal_tomb_kb.json; no special
  in harness/data/sim/tidal_tomb.json, so the runner keeps the plain melee keep-off.
- **Look**: `python harness/damage_review.py --window <day's TT window>` and the capture's speech/emote rows: every
  '*takes large swing*' by a lowtide scavenger, then the numbers on Logan and the pets within 1.5 s after, with each
  one's distance from the scavenger at the cue.
- **Decide**: 6 swings with someone of ours 2+ off at the cue. Hit at 2+ in 2 or more: add a 'large swing' burst
  special with that radius (tidal_tomb.json, `text` the emote) so tamer.AREA_R keeps off it, a test in harness/test_sim.py,
  and a `know add` entry. None hit at 2+: record reach 1 in the kb notes and close.
- **Evidence so far**: 2026-12-19 one swing, 29 on Logan 1 off (20:50:35, hunt-20261219-203304-a3c8).
  2026-12-22 (nightly, a WorldRuntime replay of capture 20261221_154232, the emotes with ours' tiles and the numbers
  over ours): 10 swings, all in the hand stretch in Marinerbane's room 20:39-20:48 (none on level 1's runner walks),
  each with one of ours 2+ off at the cue: 23 times one of ours stood 2-11 off (3 at 2), never a number within 1.5 s;
  at 1 a number 5 of 8 times.
- **Answer** (2026-12-22, nightly; 10 swings with ours 2+ off, 0 hit at 2+): reach 1. Recorded in the lowtide
  scavenger's kb row (`note`, harness/data/sim/tidal_tomb_kb.json); no special. The kb's `note` is lost if kb_scan
  rewrites the file; this entry keeps the counts.

### walk-in-attacked-latency: 2 s from the first hit on a walk in to the first step away (done 2026-12-22)

- **Added**: 2026-12-19, run review hunt-20261219-211737-e1ca finding 2: the nest crab's hit on Logan at 21:20:48.81
  on (6644, 2032), the agent silent till 'All Guard Me' at 50.24 (capture 20261219_115610: the last step out at
  48.47, acked with the hit at 48.81, so no step queued after it), the first step away at 50.95; the pincer crab's pinch
  at 52.82 caught him one tile into the walk back, 5.5 s held, 44/100.
- **Where**: any walk in's stand (loop_hunt `walk_in_legs` "under attack" -> `walk_in_fight`, tamer `stand_off`).
- **Question**: where do the live 1.43 s before the guard and 0.71 s before the step go? The simulator's same path
  (test_sim `test_tidal_l1_pets_first`'s layout with `PETS_FIRST_VIA` off) takes 0.1 game s to the guard and starts the
  step at once, and its decision code costs under 0.05 s of CPU, so the time is in the live link (state reads, intents)
  or the humanized waits (the test runs with `--human off`).
- **Until then**: the order as it is: 'All Guard Me' (humanize "hotkey" 0.25 s), then the stand-off's step.
- **Look**: the captures' C2S around each "attacked on the way in; the pets guard" line of the day's tasks: the time
  from the S2C 0xA1 that lowered Logan's hits to the agent's next 0xAD (the guard) and next 0x02 (a step); the
  harness/replay.py `timed_packets` loop of this item's numbers (src "agent").
- **Decide**: at 10+ stands: median hit -> step over 1 s -> profile the live path (wall-clock marks around
  `walk_in_stop`, `guard_shooters`, the route plan, `doing`, `Team.say`, `Team.stand_off`) and remove what the time is
  spent on; under 1 s -> close it. Report only otherwise.
- **Evidence so far**: 2026-12-19: 1 stand, hit -> guard 1.43 s, -> step 2.14 s.
  2026-12-21 (nightly, capture 20261220_113238, 12 "attacked on the way in" lines in 5 tasks; the last S2C 0xA1 lowering
  Logan's hits within 4 s before the line, then the agent's next 0xAD/0x03 and 0x02): 6 stands measured (6 with no
  lowering 0xA1 found): hit -> step 0.08, 0.79, 4.66, 0.07, 1.00, 0.06 s (median 0.43); hit -> guard 8.8, 0.76, 4.63,
  0.03, 0.25, 8.35 s (the long ones a step already going out). 7 of the 10 stands.
  2026-12-22 (nightly, the same measure over 11 "attacked on the way in" lines of 2026-12-21 in captures 20261221_081633,
  20261221_124038, 20261221_154232; Aegis 095202-332d x2, TT 124123-7b29 x1, 154353-6a3d x8): 7 stands measured (4 with
  no lowering 0xA1): hit -> step 0.09, 0.34, 6.14 (17:43:55, the colossal pincer crab's pinch holding him), 0.75, 1.78,
  0.12, 0.27 s; hit -> guard 0.45, 0.31, 13.4, 0.16, 1.77, 0.56, 0.25 s.
- **Answer** (2026-12-22, nightly; 14 stands): median hit -> step 0.55 s (0.06-6.14), under 1 s: closed, nothing to
  profile. The long ones are a pinch's hold or a step already going out.

### dip-edge-lost: do live dips to a tile at exactly --vet-range lose the channel to a pet's step? (done 2026-12-22)

- **Added**: 2026-12-19, run review hunt-20261219-133617-976d finding 3 ("the first dip ended out of vet range and paid
  a channel for nothing"): live 13:44:41-43 "dip: (7155, 2137), 4 step(s), a walk of 1.2 s, 5 from ScarletUOhansson,
  FlUOrencePugh", a second dip as they moved, then "vet supplies: too far from every pet at the finish".
- **Where**: tidal_tomb levels 2-3 (the zoas' far reach, the dip's zone); any scenario where "dip:" lines show.
- **Question**: how often does a live channel end "too far from every pet at the finish" after a dip to a tile 5 off
  the pets (exactly `--vet-range` 5) against one 4 or fewer off? The simulator lost 6 % after dips (21 of 384 at 5 off
  on level 3, 7 of 73 on level 2); the margin (`tamer.DIP_MARGIN`) cut that to 5 % but cost runs with a death.
- **Until then**: `tamer.DIP_MARGIN = False`: the dip's tile is the least deep in the zoas' far reach, which is the
  edge of `--vet-range` (docs/HUNT_LOOP.md "Within `--vet-range` - 1 of the pets first"; docs/SIM.md "Tidal Tomb: the
  walk back to the pets out of a zoa's shot (2026-12-19)").
- **Look**: over the day's hunt task logs, the outcome after each dip by its distance: `cat logs/tasks/hunt-*.log |
  tr -d '\r' | perl -ne 'if (/ dip: \(.*?, (\d+) from /) {$p=$1; next} if (defined $p && /too far from every pet at
  the finish/) {$l{$p}++; undef $p; next} if (defined $p && /vet supplies \(/) {$o{$p}++; undef $p} END {%k = (%o,
  %l); printf "%s off: ok %d lost %d\n", $_, $o{$_}||0, $l{$_}||0 for sort keys %k}'` (only the logs of the day's
  tasks).
- **Decide**: at 20+ live dips 5 off: lost above 15 % (the simulator's 6 % 2.5 times over) -> `tamer.DIP_MARGIN = True`,
  the docs' "off" turned to "on" with the counts, `test_dip_margin_zoa` unchanged (it sets the switch both ways). 15 %
  or under -> close it, the switch stays off.
- **Evidence so far**: 2026-12-19: 9 channels after a dip 5 off, 2 lost, one of them 13:44:41-43 (hunt-20261219-133617-976d).
  2026-12-21 (nightly, the Look's perl over the 32 hunt logs from 2026-12-20 09:00 on, TT and Winterlands): 5 off: ok 23,
  lost 5 (17.9 %); with 2026-12-19's 37 dips, 7 lost (18.9 %). The Decide's 20 dips 5 off are met, lost above 15 %.
  2026-12-21 (nightly, the switch batched before turning it on: TT level 3, 96 runs seed 17, `--heal-in-place
  --vet-range 5`, team FlUOrencePugh, ScarletUOhansson, the main store as prior): `--set tamer.DIP_MARGIN=False` runs
  with a Logan death 8, on Logan 275 an hour, value 170k an hour; `=True` 30, 407, 146k (the on arm ran 10 min after
  the off arm, other agents' runner commits between). Not switched on (more runs with a death); test_dip_margin_zoa
  green both ways.
  2026-12-22 (nightly, the Look's perl over the 18 hunt logs of 2026-12-21 08:42-23:55): 5 off: ok 30, lost 3 (9.1 %).
- **Answer** (2026-12-22, nightly; 70 live dips 5 off since 2026-12-19, 10 lost, 14.3 %): 15 % or under, closed;
  `tamer.DIP_MARGIN` stays off (its batch of 2026-12-21 had 8 -> 30 runs with a death with it on).

### bedrock-swing-reach: does the ocean bedrock swing from 2 tiles? (done 2026-12-22)

- **Added**: 2026-12-19, knowledge #17374 and the run review hunt-20261219-144506-d5fc work: its two swings on Logan
  (13:51:17.97, 13:51:24.34, capture 20261219_115610) came with him 2 off by the client's tiles, both while he walked.
- **Where**: tidal_tomb level 2 (ocean bedrock).
- **Question**: is the bedrock's melee reach 2 (as the frenzyfins' and the ironscale grouper's) or 1 with a step's
  lag? Over four captures its swing's number came 2 off 8 of 20 times (the pets 6 of 18).
- **Until then**: `harness/data/sim/tidal_tomb.json` `melee_observed` "ocean bedrock" has no `reach` (1); its note
  says why.
- **Look**: the bedrocks' animation 10 with a number on one of ours within 0.05 s, the distance between them then, and
  whether either moved in the 1 s before (their positions from the replay, as the ironscale grouper's count did:
  its `melee_observed` note).
- **Decide**: 10+ swings from 2 with neither moving in the 1 s before -> `"reach": 2` on its `melee_observed` entry
  (aggro.melee_reach then keeps Logan one tile farther), with its counts in the note and docs/SIM.md "Tidal Tomb";
  fewer than 3 such in 30+ swings -> close as 1.
- **Evidence so far**: 2026-12-19: 20 swings with a number in captures 20261024_102346, 20261024_225113,
  20261025_210102, 20261219_115610: 12 from 1, 8 from 2 (movement not checked).
  2026-12-21 (nightly, capture 20261220_113238's TT stretches, replay of the bedrocks' animation 10 and numbers on ours
  within 0.05 s): 29 swings with a number, all on the pets: 24 from 1, 5 from 2 (movement not checked). 49 in all, 13
  from 2.
  2026-12-22 (nightly, a WorldRuntime replay of 20261220_113238's and 20261221_124038 / 20261221_154232's TT stretches,
  each one's last move from its 0x77s): 81 swings with a number, all on the pets, 61 from 1, 20 from 2; with neither
  moving in the 1 s before 57 from 1 and 10 from 2 (3 on 2026-12-20, 7 on 2026-12-21; 31-45 on FlUOrencePugh).
- **Answer** (2026-12-22, nightly; 10 still swings from 2): reach 2. `melee_observed."ocean bedrock".reach` 2 with
  its `reach_note` in harness/data/sim/tidal_tomb.json, docs/SIM.md "Tidal Tomb: the ocean bedrock swings from 2
  (2026-12-22)"; the change has no batch of its own (the night's Tidal Tomb batches run with it).

### winterlands-workshop-respawn: how fast does Santa's workshop respawn? (done 2026-12-21)

- **Added**: 2026-12-19, the user: "a target rich environment in the southwest part of the Winterlands area, a Santa's
  workshop themed compound". The runner now camps it (`--crawl-prefer`, `winterlands.WORKSHOP_BOX` (6648, 208)-(6745,
  266) in the Normal copy's frame) and a waypoint there that had a target rests only `crawl.PREFER_REST_S` 120 s
  before it is chosen again, a guess.
- **Where**: winterlands (Normal and Hard; the Hard copy is the Normal frame + `winterlands.INSTANCES`' offset);
  winterlands workers, overseers, enforcers, kobold engineers, mechanical minions.
- **Question**: after a workshop monster dies, how long until a monster of its kinds appears at the same spot again?
- **Until then**: `crawl.PREFER_REST_S` 120 s; the simulator's workshop spawns respawn on the scenario's own timers
  (`harness/data/sim/winterlands.json`).
- **Look**: in the day's captures with Winterlands time (the proxy's `logs/session_*.jsonl`), every death (0xFF sub
  0xDEAD, or a 0x1D of a mobile at 0 hits) of a workshop kind inside WORKSHOP_BOX (frame coordinates:
  `winterlands.to_frame`), then the first 0x78/0x20 of a new serial of the same kind within 3 tiles of its spot;
  the gaps. `python harness/play_review.py --task <task_id>` lists the runner's sessions' kills.
- **Decide**: 10 gaps or more: set `crawl.PREFER_REST_S` to their median (at least 30 s), note it in
  docs/HUNT_LOOP.md "Winterlands", and the scenario's respawn for those kinds if it differs by more than 30 %.
- **Evidence so far**: 2026-12-21 (nightly, capture 20261220_113238, the 15 Winterlands tasks 2026-12-20 11:40 to
  2026-12-21 00:19; the kills of the five kinds in the task logs, each one's last tile by a WorldRuntime replay, then the
  first new serial of the same name within 3 tiles): 344 kills inside WORKSHOP_BOX, 257 re-sighted (median 1,476 s,
  the long ones after Logan left); within the same stretch 110 gaps, 113-1,279 s, median 276 (worker 45, median 266;
  overseer 26, 290; enforcer 20, 246; kobold engineer 13, 374; mechanical minion 6, 312). First sight is a bound: a
  spawn Logan isn't in view of is seen late.
- **Answer** (2026-12-21, nightly; 110 same-session gaps, median 276 s): `crawl.PREFER_REST_S` 120 -> 276, noted in
  docs/HUNT_LOOP.md "Winterlands"; the scenario's `defaults.respawn_s` 180-360 is within 30 %, unchanged. Batch
  (winterlands normal, 96 runs seed 17, 18 min, 1 ticket, `--heal-in-place --vet-range 5`) 120 -> 276: points a
  session 34,312 -> 34,116, runs with a Logan death 2 -> 0, kills 49.2 -> 48.8 a run (the 120 arm ran before
  `GOLD_PILE_Q` 0.9 landed, the 276 arm after).
- **Later** (2026-12-24, nightly, the Look over the eight tags of `calibration.tags`): the 276 s counted Logan's own
  absences (a respawn he wasn't there to see is seen late). With only his stays within 16 of the spot counted, his
  leaving a censoring (Kaplan-Meier over 3,750 deaths of every kind): none in the first 120 s, half back by 176 s, 69 % by
  224 s. `defaults.respawn_s` 180-360 -> 120-240. `crawl.PREFER_REST_S` stays 276: at 180 s over 24 paired runs a run's
  kills 117.5 -> 118.9 (+1.5 +- 1.2), points 94,991 -> 95,155 (+164 +- 1,384), deaths 3 and 3.

### gold-room-home-kills: the kills a route step on the way home, and the rush's live effect (done 2026-12-21)

- **Added**: 2026-12-19, Main on hunt-20261219-144506-d5fc (TT 3 15:10-15:15: past the gold-room leave on an oxygen
  leg, ten kills on the leg and the hunt home, seven piles left).
- **Where**: tidal_tomb level 3 first; any crawl whose leave walks to a gate.
- **Question**: how many kills a route step the way home takes live once the leave is due (loop_hunt
  `GOLD_ROOM_HOME_KILLS` 0.02, from 12 kills on 570 steps of eight hunts home before the rush), and how often the
  pack still runs out of room on the way (the rush, `HOME_WEIGHT_RUSH`, and the leg's stop, `OXY_WEIGHT_BAIL`, on).
- **Until then**: `GOLD_ROOM_HOME_KILLS = 0.02`, `HOME_WEIGHT_RUSH = True`, `OXY_WEIGHT_BAIL = True` (docs/HUNT_LOOP.md
  "The way home's kills").
- **Look**: task logs since the commit: for each "taking the loot home: room for ... and ~K more on the N route steps
  home" leave, the kills ("killed ... (kill n)") and "no room for gold coin" lines until "visit N done", and the route
  steps walked ("hunting home: N route steps from the way out" at its start, "hunting home: M route steps ... leaving
  now" at its end); the "hunting home with the pack full for gold" and "oxygen: ... leaving the leg for it" lines.
- **Decide**: over 10 or more such leaves: kills per step (kills / (N - 120)) outside 0.01-0.03 → set
  `GOLD_ROOM_HOME_KILLS` to the measured rate, `gold_room_leave` in test_loop_hunt.py to match, docs/HUNT_LOOP.md and
  docs/SIM.md; "no room for gold coin" on more than one such visit in three → raise it by half. Otherwise record and
  close.
- **Evidence so far**: 2026-12-21 (nightly, the TT and Aegis task logs from 2026-12-20 11:59 on): 15 leaves with "and ~K
  more on the N route steps home"; kills to "visit N done" 89 on 1,348 steps past 120 (0.066 a step); TT alone 64 on
  1,324 (0.048), Aegis 22 on 24 (N 122-131); "no room for gold coin" on 12 of the 15 visits.
- **Answer** (2026-12-21, nightly; 15 leaves, TT 0.048 kills a step past 120, "no room for gold coin" on 12 of 15):
  the way home kills more than 0.02 a step. `GOLD_ROOM_HOME_KILLS` 0.02 -> 0.07 (TT's 0.048 raised by half; the Aegis
  leaves, N 122-131, left out of the rate); test_loop_hunt.py `gold_room_leave` at 0.07 (~7.6 more kills, 266 stones at
  228 steps); docs/HUNT_LOOP.md "The way home's kills", docs/SIM.md. No batch.

### gold-room-quantile: is one kill's gold (three in four) the right room to keep in the pack? (done 2026-12-21)

- **Added**: 2026-12-19, run review hunt-20261219-130056-6097 finding 2 (TT 3 at 437/450, ~2,900 gold left on a
  greater razorfin) and hunt-20261219-133617-976d (413/450, "no room for gold coin (~34 stones)", five corpses on the
  way out not looted).
- **Where**: any; first tidal_tomb levels 2-3 (every TT 3 visit leaves on weight).
- **Question**: with the leave once the room left is under one kill's gold (`hunt_return.GOLD_PILE_Q` 0.75 of the
  place's piles), how much gold still stays on corpses per full-pack trip, and how much room the leave leaves unused.
- **Until then**: `hunt_return.GOLD_PILE_Q = 0.75`, `GOLD_PILE_MIN_N = 5`; loop_hunt `return_reason` ("taking the loot
  home: room for N stones of gold, under one kill's here ..."); docs/HUNT_LOOP.md "Room for one kill's gold".
- **Look**: the task logs since the commit (`logs/tasks/hunt-*.log` whose first line names the dungeon): per visit
  ("visit N done"), the "weight w/max: no room for gold coin (~S stones)" lines and their stones (gold left = S x 100),
  and the leave line's reason; for each "under one kill's here" leave, the room it names. Baseline before the change,
  Tidal Tomb task logs 2026-12-06..19: 30 logs, 65 "no room for gold coin" lines, 1,143 stones (~114k gold), and 125
  corpses skipped whole ("weight w/max: not looting the ..."), 119 of them short of the limit less
  `LOOT_WEIGHT_MARGIN` (looted for their items since the change); level 3 alone 14 lines, 431 stones, 41 corpses
  skipped, all short of it, in 4 logs (12 lines in hunt-20261218-234847-ee7b's 10 visits).
- **Decide**: over 10 or more full-pack visits: "no room for gold coin" lines on more than one visit in three → raise
  `GOLD_PILE_Q` to 0.9; the "under one kill's" leaves leaving on average more than 1.5 piles of room unused → lower it
  to 0.5. Test `gold_room_leave` in test_loop_hunt.py (its numbers follow the quantile), docs/HUNT_LOOP.md and
  docs/SIM.md "Tidal Tomb: room in the pack for one kill's gold". Otherwise record the counts and close.
- **Evidence so far**: 2026-12-21 (nightly, the TT and Aegis task logs from 2026-12-20 11:59 on): 22 full-pack visits
  (leave "no room for gold" 11, "under one kill's here" 10, "the pack is full" 1; "N gp carried" leaves not counted),
  18 of them with "no room for gold coin" lines; the "under one kill's" leaves' room 3-72 stones against their pile
  12-82 (each under one pile).
- **Answer** (2026-12-21, nightly; 22 full-pack visits, 18 with "no room for gold coin", every "under one kill's" leave
  under one pile of room): too little room kept. `hunt_return.GOLD_PILE_Q` 0.75 -> 0.9; test_loop_hunt.py
  `gold_room_leave` at 0.9 (3,048 gold, 31 stones, no leave at 409/450); docs/HUNT_LOOP.md "Room for one kill's gold",
  docs/SIM.md "Tidal Tomb: room in the pack for one kill's gold".

### dash-pace: how fast the live runner's dash steps go, against the simulator's run cadence (done 2026-12-21)

- **Added**: 2026-12-19, Logan's death at 17:53:23 (hunt-20261219-174942-66fa; docs/NOTES.md "Aegis Keep: dead dashing
  for the level 3 teleporter (2026-12-19 17:53)"): the dash's 16 steps from the first swing to the step onto level 2's
  teleporter went out 0.20-1.90 s apart (median 0.42; 1.16 s after the swing, 1.41 s round the potion, 1.90 s beside
  the teleporter), 10.0 s from the wake to the teleport; the simulator's runner, its thinking free of game time, runs the
  same dash on the 0.2 s cadence in 4.3-4.5 s, and the replay died 0 of 24 that way, 10 of 24 with the live gaps.
- **Where**: any; first aegis level 2, tidal_tomb level 1, mausoleum level 2 (the dungeons with `--enter-via` dashes).
- **Question**: whether the live dash (and the urgent walks in general) is that slow every time or only in a crowd
  (many mobiles and corpses in view: a bigger state to read each step [INFERENCE]), and so whether the simulator's
  batches are optimistic on every rule that runs from danger.
- **Until then**: the simulator steps on `humanize.STEP_CADENCE_RUN` with no runner latency; `sim/fight1753.py
  --live-pace` draws its steps' delays from the 17:53 dash's gaps.
- **Look**: every "steps from it; through it now" line in the night's `logs/tasks/hunt-*.log` (and the days' since
  2026-12-01), the capture covering it (`logs/session_<tag>.jsonl`, `jq.exe -c 'select(.dir=="c2s" and .id=="0x02")'`):
  the move requests' times from the line's second to Logan's jump of 30+ tiles (the teleport), with the count of
  mobiles and ground items in view then (`sim/burst_scan.py --window`). The gaps' median and the share over 0.35 s.
- **Decide**: 10+ dashes: a median gap over 0.3 s → give the simulator's runner a step delay drawn from the measured
  gaps (sim/link.py's move handling, a scenario-free constant beside `RUN_CADENCE_S`), rerun sim/fight1627.py,
  fight2133.py and fight1753.py and the dash levels' batches, and report; a median at the cadence with only crowded
  dashes slow → the same delay scaled by what was in view; else record the counts and close.
- **Evidence so far**: 2026-12-19: 1 dash, 16 gaps, median 0.42 s (capture 20261219_115610 17:53:11-20).
  2026-12-21 (nightly, 12 Tidal Tomb dashes: 6 in capture 20261220_113238, 3 in 20261219_230549, 3 in 20261218_190918;
  the agent's 0x02 gaps from the line's second over the line's "N steps from it"): 13 dashes in all; tonight's 12 have
  106 gaps, median 0.20 s, 3 over 0.35 s (0.37, 0.39, 0.45, all in 20261218_190918); each dash's median 0.20-0.26 s.
- **Answer** (2026-12-21, nightly; 13 dashes, the 12 new at a 0.20 s median gap, 3 of 106 gaps over 0.35 s): the live
  dash runs at the simulator's 0.2 s cadence; the 17:53 dash (median 0.42 s) was the exception. Closed, no change: the
  simulator keeps `humanize.STEP_CADENCE_RUN` with no runner latency.

### walk-in-pets-first: does the pets-first walk on Tidal Tomb level 1's leg cut its damage live, and do other legs want it? (done 2026-12-21)

- **Added**: 2026-12-19, run review hunt-20261219-133617-976d finding 2: live 13:36:46-49 and 13:37:21-31 the walk to
  Tidal Tomb level 1's teleporter (6609, 2060) walked Logan into monsters before the pets (a pincer crab awake 1 off,
  an idle bottomfeeder's grip and feeds), about 115 on him, a third of the run's damage.
- **Where**: tidal_tomb level 1 (the walk in to (6609, 2060)); any scenario with `--enter-via` walks.
- **Question**: since 2026-12-19 the walk to (6609, 2060) alone goes pets first (`loop_hunt.PETS_FIRST_VIA`: the
  coming stop, the leads and their 'All Kill'; level 3 batches 33 -> 33 runs with a death in 144, level 1's damage on
  Logan -78 %, docs/SIM.md "Tidal Tomb: level 1's leg pets first"). Does live follow: less on Logan a crossing, and
  no pinch or grip on him in the leads' holds (review hunt-20261219-211737-e1ca's risk: a plain pincer crab's pinch,
  unmodelled then, roots him 5.5 s)? The other legs keep the walk as before (`WALK_IN_COMING`, `LEAD_IN`, `LEAD_KILL`
  off): on all legs the level 3 batches had 6-7 more runs with a death (docs/SIM.md "Tidal Tomb: the transit walks").
- **Until then**: `PETS_FIRST_VIA = ((6609, 2060),)`, the three global switches off (harness/loop_hunt.py;
  docs/HUNT_LOOP.md "The transit walks: the pets first").
- **Look**: `python harness/damage_review.py --task <task_id>` for each of the day's Tidal Tomb level 3 hunt tasks;
  sum the numbers on Logan on tidal_tomb 1 between the recall's landing and "the teleporter at 6609,2060: teleported",
  per crossing (the task log's "to the teleporter at 6609,2060: route" lines start one); count the crossings with "for
  the pets to lead" or "the pets at it from here ('All Kill')" and the pinch or grip lines on Logan inside a lead's hold
  ("stopping at ... for the pets", then "Claws pinch you in place" / "The creature grips you" within 8 s).
- **Decide**: at 10+ live crossings on the switch: 30 or under on Logan a crossing on average (before: ~100 a crossing,
  the four reviews of 2026-12-19) -> close it. Over 30 with the pinches or grips in the leads' holds -> rerun the level
  3 batches of docs/SIM.md "Tidal Tomb: level 1's leg pets first" with `--fight-via 6609 2060` (the leg fought, the arm
  that cut level 1's damage most) and switch to it if no worse in runs with a death. Report only otherwise.
- **Evidence so far**: 2026-12-19: 2 crossings in hunt-20261219-133617-976d, about 115 on Logan; 6 crossings in
  hunt-20261219-182310-3522, ~660 on Logan (35 % of the run's in 12 % of its time); hunt-20261219-203304-a3c8 20:49:37
  100 -> 20 in 5 s; hunt-20261219-211737-e1ca 94, all of that run's (each on the switch off).
  2026-12-20 (nightly): hunt-20261220-014358-f821, the first run on the switch: 8 crossings, 47 on Logan on tidal_tomb
  1 in all (5.9 a crossing: a mermadon's cast 19, an aquamarine smallshell's swing 17, a ruby smallshell's 11), "for the
  pets to lead" / "the pets at it from here" 35 lines, no pinch or grip on Logan (8 of the 10 crossings the Decide needs).
  2026-12-21 (nightly, the 9 TT tasks 2026-12-20 11:59-17:56, their reviews' damage.json): 15 crossings, 205 on Logan
  on tidal_tomb 1 inside them (13.7 a crossing; per task 0/2, 44/3, 59/2, 19/1, 7/1, 7/2, 18/3, 51/1), lead lines 42,
  no pinch or grip on Logan. With 2026-12-20's: 23 crossings, 252, 11.0 a crossing.
- **Answer** (2026-12-21, nightly; 23 live crossings on the switch, 252 on Logan, 11.0 a crossing against ~100 before,
  no pinch or grip in the leads' holds): the pets-first walk on level 1's leg holds live. Closed; `PETS_FIRST_VIA`
  stays `((6609, 2060),)` and the other legs' switches stay off.

### time-apostate-room: the crawl pulls the whole apostate room on Time Dungeon level 1 (done 2026-12-19)

- **Added**: 2026-12-18, the user after the live run hunt-20261218-225140-f594: "the runner managed to pull aggro
  from that entire room of apostates so that would be a good one for the nightly agent to try to fix". Logan died
  in that fight at 22:57:08 at (7389, 1177): apostate soldiers 0x001BDF02, 0x001BDF21, 0x001BD40C and medic
  0x001BBB21 on him at once, 76 -> 0 in about 1.5 s (the medic's '*provides support*', '*begins surgery*', '*surgery
  complete*', the soldiers' shield bash and '*presses forward!*': `python harness/damage_review.py --task
  hunt-20261218-225140-f594` flags them `new`).
- **Where**: `time`, level 1, the apostate room in crawl box 3 (7381, 1174)-(7396, 1203) and the strip north of it to
  (7381-7396, 1170-1180); types `apostate captain`, `apostate medic`, `apostate soldier`, `apostate scout`.
- **Question**: why did one patrol wake the room, and what play keeps it to one pull at a time? What the log shows
  (logs/tasks/hunt-20261218-225140-f594.log 22:55:39-22:57:08): the crawl patrolled toward an apostate captain at 18
  tiles; at 22:55:42 it passed the captain over ("a giant black widow is fighting it at 44%, its fight and loot are
  theirs") but the patrol went on to the captain's own tile (7388, 1185) (the same pattern as 22:36:12 that night with
  Lord Echo's greater headless); then five "keeping off the tank" steps went north, deeper into the room ((7386, 1182)
  -> (7389, 1181) -> (7389, 1178) -> (7391, 1176)), past "holding here: would wake 2.4 more onto 2.7 (budget 3)";
  the medic woke ("its clock on us"), then the soldiers 0x001BDF02/21 at 22:56:10 and 0x001BD40C at 22:56:56; the
  walk to a hurt pet at 22:56:48 stopped 3 off an awake soldier.
- **Until then**: the runner's pull budget (`harness/loop_hunt.py` / `harness/tamer.py` "would wake N more", the
  stand-off's `STANDOFF_*`), the off-tank step (`Team.spacing`, "keeping off the tank") and the pass-over
  (`pick_target`'s "its fight and loot are theirs") as they stand on main; the apostates' specials in
  `harness/data/sim/time.json` (medic and soldier rows; the medic's surgery and support lines are not modelled).
- **Look**: replay capture `20261218_190918` 22:55:30-22:57:10 (`harness/replay.timed_packets` + `WorldRuntime`):
  each apostate's tile and war flag over time, which of our moves (patrol, off-tank, to a hurt pet) put Logan or a
  pet inside each one's aggro range and sight just before it woke (`aggro.View.wakes`), and the room's idle count at
  each "keeping off the tank" pick. `python harness/play_review.py --task hunt-20261218-225140-f594` for the pull
  and positioning lenses. `python harness/sim/ability_audit.py --scenario time --level 1` for the apostates' new
  cues. Then the Time simulator with the room's spawns as live (`time.json` `spawns`), same seeds before and after:
  `python harness/sim/run.py --scenario time --runs 48 --seed 17 --team "AlaFlambe, Bussin" --prior
  harness/data/harness.db --json -- --vet-range 5`.
- **Decide**: act on the cause the replay shows (a careful player's call, no question to the user): e.g. the
  off-tank step and the to-pet walk never pick a tile that wakes an idle monster (the same wake budget the patrol
  holds to), the patrol drops a goal at a passed-over monster's tile, and the medic's and soldiers' specials join
  `time.json` from the capture (their numbers in the store with `know add --source observed`). Keep it by AGENTS.md
  (no more runs with a Logan death in the batches; less damage on Logan or more value an hour); a test in
  `harness/test_sim.py` from the 22:55:44-22:56:10 layout (the old runner wakes the medic and soldiers, the new one
  one at a time). Docs: docs/HUNT_LOOP.md for the rule, docs/SIM.md "Time Dungeon" for the numbers, docs/NOTES.md
  "Time Dungeon: the apostate room pulled at once (live 2026-12-18 22:55-22:57)".
- **Evidence so far**: 2026-12-18: one live case, the death at 22:57:08 (capture 20261218_190918, task
  hunt-20261218-225140-f594). 2026-12-18: a second death there at ~23:04:00 on the corpse run (task
  hunt-20261218-225759-c278, same capture): an awake apostate mage at (7387, 1173) shot Logan on (7390, 1186), "a tile
  our sight model had out of its shot", -38 at 23:03:57.21, a soldier's '*presses forward!*' -35 at 23:03:57.47, dead
  about 2 s later; the captain 0x001BF182 at (7390, 1173) awake. Check the mage's sight there (los vs live) too. Until
  the fix the live command carries `--crawl-avoid 7381 1170 7396 1190` (the user's word); the corpse run goes into
  the room anyway (a corpse inside an avoid box): say in the report whether it should.
  2026-12-19 (nightly, closed): the replay (`play_review.py --moment 22:55:44`, the task log) shows the cause: the
  patrol kept its goal at the captain's tile after the fight passed the captain over (another player's widow on it),
  walked Logan 2 off it, and the off-the-tank steps from there went north into the room (the medic awake 22:55:50, the
  soldiers 22:56:10 and 22:56:56). Done: `crawl.PASSED_KEEP` (the goal dropped, the passed-over one a danger zone of 3,
  no seek within 10 of it), test_sim `test_time_passed_over_patrol` (the 22:55:39 layout: old, Logan 1 off and on to
  (7395, 1172), the medic on us; new, 8 off at the nearest, neither on us), the apostate captain and mages spawned.
  Batches (level 1, 96 runs, seeds 17 and 117): runs with a Logan death 128 -> 127 of 192, value an hour +6 % in each,
  the apostates on Logan 118 -> 103 and 118 -> 76. Docs: HUNT_LOOP.md (the crawl's danger zones), SIM.md "Time
  Dungeon: the patrol past another player's fight (nightly 2026-12-19)", NOTES.md "Time Dungeon: the apostate room pulled
  at once". Not done: the mage's sight check (los against live) and the corpse run into the room (the report says it
  should not walk in while its killers are awake); the off-tank step's own tile choice; the medic's surgery and support.
  (Delivered 2026-12-20: the 2026-12-19 nightly branch was not merged; carried onto the 2026-12-20 branch.)

### regroup-trail-live: does a regroup back along the trail, walking on when a shooter comes on, save the pets live? (done 2026-12-20)

- **Added**: 2026-12-19, run review hunt-20261219-144506-d5fc finding 3 (the regroup's tile and end at 15:09:39-48 on
  Tidal Tomb level 3; `tamer.REGROUP_CLEAR`, `REGROUP_ON`, `REGROUP_RAISE` built off).
- **Where**: Tidal Tomb level 3.
- **Question**: do the regroup's walk-on and low-raise variants save the pets live?
- **Found**: 2026-12-19: hunt-20261219-144506-d5fc: one regroup (ended on the buccaneer, a ranged monster, 10-12
  off), one raise at 26 % dead again in 5 s.
- **Done**: retired with the regroup itself on the user's call (2026-12-20, knowledge #17409): a dead pet comes back to
  its owner by itself, the live pets keep fighting on guard, Logan channels and says 'All Guard Me' on each raise; no
  'All Follow Me' walk away (live hunt-20261220-115911-f669 12:20:55-12:21:37: five regroups in 26 s, then Logan to 1
  hit with the pets on follow). docs/HUNT_LOOP.md "Pets wiped twice at one group: no dip".

### week-backfill: the captures the old one-week calibrations dropped (done 2026-12-18)

- **Added**: 2026-12-18, the week-independent calibration change (docs/PLAN.md "Week-independent calibration").
- **Where**: `cavernam` (20261213_125400, 20261217_130323; normal week) and `petram` (20261213_201000,
  20261214_103906, 20261214_173716, 20261214_215529; challenger, in `calibration.weeks`).
- **Question**: do they belong in the calibration?
- **Found**: drift check, 96 runs seed 17, level 3, `parity.py` against live (Cavernam 2026-12-17 13:00-20:10, Petram
  2026-12-13 20:00 - 12-14 23:00); a rate's gap is its distance outside live's 95 % interval:
  - Cavernam (`--week normal`): kills 112.8 -> 118.8 an hour (gap 13.7 -> 19.7; live 87.8, 78.4-99.1), hits_lost
    219.5 -> 241.8 (gap 229.6 -> 207.3; live 605.8, 449.1-789.3), deaths_mob 0.0 -> 0.0.
  - Petram (`--week challenger`): kills 79.7 -> 76.5 (gap 5.2 -> 8.4; live 91.7, 84.9-98.0), hits_lost 1500.0 ->
    1486.0 and deaths_mob 0.2 -> 0.3 inside live's intervals.
  - The normalization: Petram's median `damage_taken_total_killed.median` / kb `hits` over types killed in view is
    1.00 (45 types) normalized, 1.50 (41 types) with `calibrate.py --raw` of the four tags.
- **Done**: committed on the user's call ("the kills drift looks like noise", 2026-12-18) despite the larger kills
  gaps: they are the size of the code change's own batch-to-batch shift (Cavernam 125.0 -> 118.9 b0 -> b1).

### cav-patrol-slow: the Cavernam patrol moves too slowly and apprehensively (done 2026-12-18)

- **Added**: 2026-12-16, the user: "The runner moves too slowly and apprehensively while patrolling in cav on my last
  run" (hunt-20261216-210157-0554, Cavernam level 3, 21:01-21:10, `--xp-farm --until-amulet`). PLAYBOOK P0
  (efficiency is #1: move fast, reduce delays) and P19 (don't wait for nothing).
- **Where**: `cavernam`, level 3 (and every crawl level: the patrol code is shared); types lemura, white wyrm,
  winterweed, cave gorger.
- **Question**: where does the patrol's time go, and which of its stops a player wouldn't make? The session's own look
  at the log (409 lines, 8 kills in ~6.5 min on the floor): 168 "patrol to" lines, 49 of them "stopped (looked at it
  from 7 tiles)": the crawl walks ~15 steps to a waypoint ~9 tiles on, stops 7 short of it once it has "looked", then
  stands 1-2 s before the next route (21:03:45-21:04:04: five waypoints, 19 s). Also 12 "holding here: <kind> ahead"
  (lemura, white wyrm: "the pets first"), 3 "waiting it out", 2 "waiting here".
- **Until then**: the crawl's waypoint look radius and its stop on look (`harness/crawl.py`, the patrol in
  `loop_hunt.py`: "looked at it from N tiles"), the step-in's "ahead at 10 tiles: the pets first" holds
  (`tamer.AHEAD_STOP`, front_stop), and the gaps between one patrol leg and the next.
- **Look**:
  1. `python harness/play_review.py --task hunt-20261216-210157-0554` (tempo section: time standing, walking,
     fighting, looting) and the same for any Cavernam run of the night; beside it, the user's own Cavernam play in
     the digest (his walking pace and stops).
  2. Per patrol leg from the task log: route length, steps walked before "stopped", the gap to the next "patrol to"
     line, and what the runner waited on in the gap (the capture's C2S: no 0x02 move while it decides).
  3. Each "holding here: <kind> ahead": did the monster ever wake on Logan in Cavernam runs and captures (damage_review)?
     A kind that never took Logan first while the pets led doesn't need the hold.
- **Decide**: cut every stop the evidence shows costs time and saves no hit, and keep moving between waypoints:
  - The look stop: chain the next waypoint without standing (plan the next leg while walking, or let one route pass
    several waypoints), and stop only for a monster.
  - The gap between legs: the planning that takes 1-2 s runs before the leg ends, or is made cheaper; a test on the
    gap in the simulator's patrol (test_sim's crawl tests).
  - The holds: drop the hold for kinds the pets take first reliably (lemura, white wyrm on level 3, by the counts).
  - Prove each change by `python harness/sim/run.py --scenario cavernam --runs 96 --seed 17 --jobs 4 --team
    "AlaFlambe, Bussin" --prior <main checkout>/harness/data/harness.db --json -- --vet-range 5`, before against
    after: kills an hour and value an hour up, runs with a Logan death not up (AGENTS.md keep rule). docs/HUNT_LOOP.md
    "Crawl" gets the new pacing.
- **Evidence so far**: 2026-12-16 (session): the log counts above.
  - 2026-12-17 (nightly, tags 20261216_203857, 20261031_170158; docs/NOTES.md "The patrol's pace: no glance at an
    empty waypoint"): Look 1-3 run. Stops of 0.6-3 s between C2S moves: runner 8.7 a minute in 0554, 4.4-5.9 in 725a,
    the user's own Cavernam play 2.0 (12 in 6 min), the same 5.3-5.7 moves a second walking. Legs: 0554 49 of 84 and
    725a 182 of 651 stopped "looked at it from 7 tiles" (7 / 9 of 13 / 15 route steps walked), then a median 2 s to the
    next leg (85 s / 318 s): the glance (`--crawl-dwell` 1.5), not the planning (seek, choose ~0.04 s each). Holds
    ahead: 103, 626 s held (a pet taken 54, on Logan 9, timeout 17, gone 2, no front 28); lemura 9 holds, never on Logan
    in any play or damage review; white wyrm 13 holds, its breath on Logan 6 times (204). Decide's batches (Cavernam 3,
    96 runs seed 17, side by side): `--crawl-dwell` 0 kills 127.2 -> 130.0 and 128.3 -> 131.2 an hour, no Logan death,
    but test_sim `test_petram_wisp_shot` failed with it and Ossuary 3 went 7 -> 8 runs with a Logan death: not
    shipped. No hold for lemuras: 0 -> 4 runs with a Logan death (silicites behind them): dropped.
  - 2026-12-18 (nightly, the nine Cavernam tasks of 2026-12-17, tag 20261217_130323; the run reviews' play.md tempo,
    the task logs): Look 1-3 run. Tempo per task: idle 1-7 % (the user by hand 9 %), walking 47-82 % (his 50 %), fighting
    14-41 % (his 39 %). Legs: 2,307 'patrol to' routes, 537 stopped "looked at it", a median 2.0 s to the next leg
    (1,029 s in all, ~5 % of ~5.9 runner hours): the glance again. Holds ahead: lemura 50 (a pet taken 27, war mode
    with no act 11, gone 3; never on Logan, 0 in the damage reviews), white wyrm 16 (a pet taken 14, gone 2; its spray
    on Logan once, 37), on Logan first only the frigid archfiend (11 of 20) and the barbed prowler (6 of 8). Batch
    (Cavernam 3, 96 runs seed 17, `-- --heal-in-place --vet-range 5 --until-amulet`, HEAD cee2378): `--crawl-dwell` 1.5
    -> 0 kills 125.1 -> 128.1 an hour, banked 159.8k -> 163.8k, runs with a Logan death 0 -> 0, pet deaths 0 -> 1. No
    change made: the Cavernam case was already shown on 2026-12-17; what kept it out (Ossuary 3's 7 -> 8,
    `test_petram_wisp_shot`) was not rerun tonight.
  - 2026-12-18 (main session, clean worktree of 895c0e2, the user's go on the blockers): `test_petram_wisp_shot` seed 2
    traced: the walk in was for Bussin at 67 %, below `tamer.TO_PET_HOLD_AT` 0.7, the rule's own release, after the
    faster patrol came back and sent 'All Patrol' at the wisp a second time; no runner bug. Ossuary 3 (`-- --vet-range 5
    --heal-in-place`, 96 runs each) 1.5 -> 0: seed 17 runs with a Logan death 3 -> 4, seed 1017 1 -> 5 (4 -> 9 of 192;
    kills +2.6 % / +3.3 %, value banked +1.3 % / -0.4 %). Cavernam 3 seed 17: kills 102.0 -> 103.2, banked 207.3k ->
    209.5k, on Logan 237 -> 229, Logan deaths 0 -> 0.
- **Answer** (2026-12-18, main session): the look stop's glance goes for Cavernam only: `--crawl-dwell 0` in the
  Cavernam shifts' command (docs/OVERSEER.md §5 "Cavernam", `.omp/skills/cavernam-shift`) and the scenario's runner
  `crawl_dwell` 0 (harness/data/sim/cavernam.json, read by sim/run.py `runner_args`); the pets style's default stays
  1.5, the Ossuary's death runs 4 -> 9 of 192 without it. The gap between legs was the glance (planning ~0.04 s). The
  holds stay: the lemura's cost 0 -> 4 death runs without it, the white wyrm's breath reached Logan. test_sim
  `test_cavernam_patrol_pace`; docs/NOTES.md "The patrol's pace".

### archfiend-front-keep: a front walk at a frigid archfiend ends a tile off the pet its chill lands round (done 2026-12-18)

- **Added**: 2026-12-17, run review hunt-20261216-213850-725a finding 2: live 21:59:31 "front at the frigid archfiend
  ... 5 steps to (6035, 950), Bussin nearer by 1.1", its chill on Bussin 5 s later, Logan 1 off him -32.
- **Where**: `cavernam`, level 3; types `frigid archfiend`, `silicite`.
- **Question**: how to keep the front walk's end tile off the pet a rare target-centred hit lands round without losing
  the front at the silicite: `tamer.PET_KEEP_FAR` (no front walk at any type with such a hit) cost the simulator 3 -> 12
  runs with a Logan death of 96 (seed 113, all to the silicites' shards).
- **Until then**: `tamer.PET_KEEP_FAR` False: pet_keep reads TARGET_AREA (hits 15 s apart or less, and the silicite's
  by its `area_keep` since 59643dc), so the archfiend (15.3 s) gets the front walk. The PET_KEEP_FAR batch ran before
  59643dc: run it again first.
- **Look**: `python harness/damage_review.py --task <each Cavernam 3 task>`: the rows "frigid archfiend: chill" with
  Logan 1 off the pets after a "front at the frigid archfiend" line in logs/tasks/<task>.log; and in the simulator
  `python harness/sim/run.py --scenario cavernam --runs 96 --seed 113 --jobs 4 --team "AlaFlambe, Bussin" --prior
  <store> --json --set tamer.PET_KEEP_FAR=True -- --vet-range 5` against the same without `--set`, with a per-type
  variant (the archfiend's keep only) if one is coded.
- **Decide**: three live chills on Logan after a front walk at an archfiend in a week: give the front an exception for
  the archfiend alone (its keep in pet_keep, the silicite's untouched) if its simulator batch has no more runs with a
  Logan death; else report only.
- **Evidence so far**:
  - 2026-12-17 (nightly, tasks hunt-20261216-210157-0554, hunt-20261216-213850-725a; damage_review and the task logs):
    4 chills on Logan after a front walk at an archfiend that ended 1 off the pets ("Bussin nearer by 1.0-1.4"
    21:59:31, 22:08:08, 22:17:55, 22:44:04; -32, -29, -24, -19), 2 more from no front walk; 0 in 0554. The count met,
    the batch (Look's command, level 3 with the archfiend spawns added that night, from a snapshot of the tree):
    `PET_KEEP_FAR` (the archfiend alone on Cavernam since the silicite's `area_keep`) off -> on, runs with a Logan
    death 1 -> 2 of 96 (both silicite), the archfiend on Logan 143 -> 78 an hour, all 579 -> 536: report only, the
    front left as it is (docs/NOTES.md "Cavernam: the front walk at a frigid archfiend").
  - 2026-12-17 (main session, from run review hunt-20261217-170930-113f finding 2): one more. At 17:19:50 "front at the
    frigid archfiend 0x00072303 at (6009, 966) (ahead, 11 off): 5 steps to (5999, 971), Bussin nearer by 1.3", then
    "All Stay"; action 4, then action 5 1.1 s before -22 on Logan, who stood 3.44 s on (5999, 971), 10 off it. The
    review asks for a step back out of reach after the front while the pets take it.
  - 2026-12-17 evening (main session, after the prowler's swarm and REJOIN_SPRAY, f2c2e34): 96 runs seeds 1-96,
    `PET_KEEP_FAR` off -> on: runs with a Logan death 0 -> 0, the archfiend on Logan 170 -> 99 an hour, all on him
    306 -> 248, value 202,466 -> 202,515 (docs/SIM.md "Cavernam: the barbed prowler's Barb Swarm ..."). Left off: it
    is global; rerun seed 113 and one other scenario with target-centred hits before switching it, or code the
    archfiend's keep alone.
  - 2026-12-18 (nightly; the orchestrator's damage reviews of the nine 2026-12-17 Cavernam tasks and their logs,
    capture 20261217_130323): 21 "front at the frigid archfiend" lines (13 "Bussin nearer by 1.0-1.4", 8 "out of its
    sight"); 12 chills on Logan on a walk's end tile 1-2 off the pets after 10 of them (303 hits; 14:14:30, 16:08:09,
    16:23:25, 16:44:13 and :28, 17:19:55, 18:01:05, 18:03:26, 19:33:32, 19:38:07, 20:16:10 and :27), 3 from no walk
    (79); its '*enraged*' bolts 5 (144), casts 4 (122), shot 1 (26) besides.
- **Answer** (2026-12-18, nightly; 12 chills after 10 front walks in a day, 16 in two): the archfiend alone gets
  TARGET_AREA_FAR's keep in pet_keep (`tamer.FRONT_KEEP = ("frigid archfiend",)`; the silicite's `area_keep` and
  PET_KEEP_FAR untouched), so no front walk or step-in at it: 'All Patrol', or the duck. Simulator, Cavernam level 3,
  normal week, 96 runs `--team "AlaFlambe, Bussin" -- --heal-in-place --vet-range 5 --until-amulet`, `--set
  "tamer.FRONT_KEEP=()"` before: seed 17 runs with a Logan death 0 -> 0, the chill on him 103 -> 34 an hour, the
  archfiend 174 -> 126, all on him 304 -> 269, banked 159.4k -> 157.6k; seed 113 0 -> 0, 113 -> 29, 190 -> 125,
  323 -> 250, 159.5k -> 160.0k; the live lag (seed 17) 0 -> 0, the chill 106 -> 33. test_sim
  `test_cavernam_archfiend_front`; docs/NOTES.md "Cavernam: no front walk at a frigid archfiend; a meleemage's shot at
  here acted on (nightly 2026-12-18)".

### crag-daemon-bolt: the crag daemon's ranged cast at 14-15 tiles is not in the scenario (done 2026-12-18)

- **Added**: 2026-12-17, run review hunt-20261217-170930-113f finding 3: at 17:21:52.63 Logan took -25 on (6005, 929)
  during "stand-off to (6003, 931): 6 step(s)", after "holding here: an awake crag daemon at 10 tiles, out of its spray
  cone: letting it come". The daemon was 14-15 off, and the damage review saw no cue (cast by its animation, 0 s lead).
  The d0ce damage review also has "crag daemon: cast (by its animation)" 2 hits for 44 and "crag daemon: shot" for 31 at 14.
- **Where**: `cavernam`, level 3; type `crag daemon`.
- **Question**: what the bolt is: its reach (14-15 is beyond aggro.caster's 12), its cue and lead, how often it comes,
  and whether a wall or the pets' bodies stop it. cavernam.json `specials["crag daemon"]` holds only its spray, so the
  simulator never casts the bolt.
- **Until then**: the runner takes an awake crag daemon as a sprayer (tamer.SPRAY_*) and a caster within 12
  (aggro.caster, tamer.shot_r); the stand-off walk does not keep out of its sight beyond 12.
- **Look**: `python harness/damage_review.py --task <each Cavernam 3 task of 2026-12-16..>` rows "crag daemon: cast" /
  "crag daemon: shot" with their distances and the timelines before them (animations, 0xC0 effects from the daemon),
  in hunt-20261217-140603-d0ce, hunt-20261217-170930-113f and later ones; `python harness/sim/ability_audit.py
  --scenario cavernam --level 3` for what the kb row says (magery 150, meleemage).
- **Decide**: with 5 or more bolts measured, add the bolt to cavernam.json `specials["crag daemon"]` (its reach,
  lead, period, damage) and set the caster reach it needs (aggro/tamer), if a 96-run batch (`python harness/sim/run.py
  --scenario cavernam --runs 96 --jobs 4 --team "AlaFlambe, Bussin" --prior <store> -- --vet-range 5`, before and
  after) has no more runs with a Logan death. With fewer, report the count.
- **Evidence so far**:
  - 2026-12-18 (nightly; the orchestrator's damage reviews of the nine 2026-12-17 tasks, `sim/shot_scan.py --type
    "crag daemon" --action 12` over 20261216_203857 and 20261217_130323, a scratch replay; ability_audit: kb magery 150,
    meleemage, wiki spell 30-40): damage review rows cast/shot on Logan 6 (151, at 3-15 tiles, 0 s lead: the review
    reads no cue). Measured: 23 shots at us (12 fireballs 0x36D4 hue 2909, 11 lightnings), each after two animations
    12, 2.69-2.77 s from the first; on everyone of ours within ~4 of its target; Logan in 16 (20-31), hit 12-15 off it.
- **Answer** (2026-12-18, nightly; 23 shots): a target-centred area spell with a 2.7 s cast cue, reach 15. Put in as
  `cavernam.json` `ranged_observed."crag daemon"` (the scenario's place for a caster's measured spell, which the
  simulator casts; `specials` holds timed abilities) with its reach 15, lead (cast_s 2.74), period (every_s 3.5,
  land_p 0.12) and damage (song-corrected); reach 15 sets `aggro.shot_reach` (tamer.shot_r) 15. `tamer._target_area`
  reads its period on us as every_s / land_p, so no TARGET_AREA keep. Batch (Cavernam 3, 96 runs seed 17, `--jobs 8
  -- --heal-in-place --vet-range 5 --until-amulet`): runs with a Logan death 0 -> 0, its spells on Logan 71 -> 44 an
  hour (live ~27), pet deaths 0 -> 2, kills 126.0 -> 125.8, banked 159.8k -> 160.0k. test_sim
  `test_cavernam_crag_spells`; docs/SIM.md "Cavernam: the crag daemon's spells (nightly 2026-12-18)".

### seen-cues-raise-remains: the frozen dead's '*raises frozen remains*' reads as an unknown wind-up (done 2026-12-18)

- **Added**: 2026-12-17, Seer report for hunt-20261217-140603-d0ce. Live log 16:31:51: "default (P1, P23): the frozen
  dead … says *raises frozen remains*, an emote no rule knows: its tile an area hit's of radius 3 for 3 s".
- **Where**: `cavernam`, level 1 (the frozen dead), and any scenario whose emotes the scan may have missed.
- **Question**: why harness/data/seen_cues.json lacks the emote. docs/NOTES.md (line ~7651, "Cavernam: three visits
  by hand") and cavernam.json's note list it as seen 4 times in capture 20261031_170158 (two frozen remains raised
  beside it, harmless), and that capture is in seen_cues' `captures`. `sim/default_scan.py` keeps an emote only from a
  mobile its `hostile()` passes, with `where` set and within EMOTE_LOOK_R. One of those filters dropped it.
- **Until then**: tamer.unknown_emote takes it for a stranger. The runner keeps off the frozen dead's tile for 3 s
  (tamer.DEFAULT_EMOTE_R / DEFAULT_EMOTE_S), which costs little.
- **Look**: `python harness/sim/default_scan.py --tag 20261031_170158 --tag 20261217_130323 --json /tmp/ds.json`,
  then check whether the frozen dead's emotes are in the capture rows; if not, find which filter in the emote branch of
  default_scan's capture reader drops them (the frozen dead's notoriety or its `where`).
- **Decide**: if the scan's filter is wrong (it drops a hostile monster's emote in a dungeon), fix it, add a test, and
  rerun `default_scan.py --write` over its default tags. If the filter is right, add the emote to the runner as a
  known summon: a rule in tamer that names it, with the NOTES evidence. Either way, record it in docs/NOTES.md.
- **Evidence so far**:
  - 2026-12-18 (nightly, the Look over 20261031_170158 and 20261217_130323, and a replay of those and 20261216_203857):
    the emote 4 + 1 + 10 times, every one from a mobile named `frozen dead` (no article) at notoriety 3-4; no row in
    the scan. Its `hostile()` also asks `creature(name)`, a name beginning "a ", "an " or "the ": that dropped it, and
    `frozen remains`, `winterglass`, `winter tendrils` with it.
- **Answer** (2026-12-18, nightly): the filter was wrong. `creature()` in `sim/default_scan.py` (and the same test in
  `damage_review.py`) now takes any name beginning lowercase for a monster's (players' begin with a capital), cached
  rows version 6; `test_damage_review.test_monster_without_article`. `default_scan.py --since 20261012 --write` (184
  captures: the file's 178, which that reproduces, and the six since): 196 emotes, `*raises frozen remains*` among the
  new ones. docs/NOTES.md "The scans' monster test: a name with no article (nightly 2026-12-18, TODO
  seen-cues-raise-remains)".

### pyromancer-fire-field-sim: the pyromancer's fire field in the simulator (done 2026-12-17)

- **Added**: 2026-12-15 evening, the session fixing run review hunt-20261215-171318-3fd4's finding 3.
- **Where**: `ossuary`, levels 2-3; type `ossuarian pyromancer`.
- **Question**: its fireball (0x36D4 sent at one of us) leaves a fire field (0x398C or 0x3996 in hue 0x0B17) on the
  tile of each of us it hits; standing on it burns 1-8 every 1.1 s for ~6 s. How often does a fireball leave one, on
  whom, and for how long does it stay?
- **Until then**: the runner treats the field as fire (`tamer.FIRE_FIELD_GRAPHICS`, `FIRE_FIELD_HUE`; `fire_tiles`,
  `out_of_fire` mid-channel too); the simulator has no field, so the batches can't show what the step saves.
- **Look**: `aoe_scan.py` (as above) per Ossuary tag: the `item` rows of graphic 0x398C-0x399F hue 2839 and their
  deletes, the 0x36D4 effects from a pyromancer before each, and the `num` rows on whoever stood on the field tile
  after. `logs`-local scratch on 2026-12-15 found 13 under Logan in 7 captures, 53 small numbers while on them.
- **Decide**: 20+ fields with their fireballs: model it (`sim/world.py`: a ranged attack's `field` rider putting a
  `kind` "fire" item of that graphic and hue on its victim's tile for the measured life, burning whoever stands on it
  each 1.1 s), with a test; then Ossuary level 3's judged batches with `tamer.FIRE_MID_CHANNEL` on and off. Fewer:
  record counts.
- **Evidence so far**:
  - 2026-12-15 (session): 13 fields of hue 2839 under Logan in captures 20261115_125007 .. 20261215_170803; 12 burned
    him (1-8 a tick, ~1.1 s apart, 53 ticks while on it, none off it).
  - 2026-12-17 (nightly; aoe_scan has no deletes nor the 0x36D4 sent at a mobile, so a scratch replay of the same
    events over 20261216_084141, 20261216_203857 and the 10 older Ossuary tags 20261028_165135 .. 20261215_170803, area
    4800,900,6000,2100): 40 fields in hue 2839 with an ossuarian pyromancer's 0x36D4 onto their tile 0.49-0.54 s before
    (15 on 2026-12-16, 25 in the older tags); 37 of its 51 fireballs at one of ours left one; 5.33-5.93 s (median
    5.56); Logan's ticks 2-6, 1.07-1.15 s apart (n=10).
- **Answer** (2026-12-17, nightly; 40 fields): modelled as the burst's `pool` rider on a ranged attack (the existing
  ground-fire mechanism, not a second "field" kind; it burns Logan only, as every pool): `sim/world.py` `_impact`,
  `ossuary.json` `ranged_observed."ossuarian pyromancer".pool` (chance 0.73, 0x398C hue 2839, 5.33-5.93 s, ticks 1-8
  every 1.1 s from 0.6 s), test_sim `test_pyromancer_fire_field`. Ossuary level 3, 48 runs seed 17 (`--team
  phoenix_incubus -- --vet-range 5`; 48, not the judged blocks, for the night's time): `tamer.FIRE_MID_CHANNEL` on ->
  off, damage on Logan 915 -> 1,063 an hour, runs with a Logan death 2 -> 2, pet deaths 14 -> 20: it stays on
  (docs/SIM.md "The Ossuary: the pyromancer's fire field (nightly 2026-12-17)").

### firebrand-ignite: keep off the pets while an ossuarian firebrand is awake? (done 2026-12-17)

- **Added**: 2026-12-15, the session on the user's "Logan taking damage from many avoidable AOE mechanics" (docs/NOTES.md
  "The Ossuary: area hits on Logan in the 2026-12-15 level 3 run": two ignites on him in 8 minutes, 28 and 26).
- **Where**: `ossuary`, levels 2-3; type `ossuarian firebrand`.
- **Question**: its '*ignites*' explodes 0.59-1.37 s later on a tile by one of us (within 1: 16 of 17 hit, 2: 6 of 7,
  3+: 0 of 39), with no warning a step can beat. Does keeping 3 off the pets within its reach while one is awake
  (`tamer.TARGET_AREA`, the combustive zoas' scorch rule) cost the Ossuary less than the ignites do?
- **Until then**: since 2026-12-15 evening (run review hunt-20261215-171318-3fd4, finding 2) the simulator has it
  (`harness/data/sim/ossuary.json` `specials."ossuarian firebrand"`: `center` "target", `radius` 2, `delay_s` 0.5 +
  `flight_tile_s` 0.08 a tile, `every_s` 15.5). The runner does nothing for it: the emote step (`tamer.TARGET_EMOTES`)
  was tried and left out (runs with a death 20 -> 26 of 320 for 9 % less of its damage on Logan: the guarding pets
  follow him off), and `TARGET_AREA_EVERY_S` 15 keeps a 15.5 s hit out of `TARGET_AREA`. So the question left is the
  steady keep's worth, or a way to have the pets engage it so they stop following.
- **Look**: `python harness/sim/aoe_scan.py --tag <tag> --area 5540,980,5700,1370 --json OUT` on each Ossuary tag of
  the night; per '*ignites*' emote the 0xABF6 hue 2929 `item` 0.5-1.5 s after it and the `num` rows on ours at its
  instant, by Chebyshev distance from that item; the period between one firebrand's emotes.
- **Decide**: report the new counts; with 40+ ignites in all (23 on 2026-12-15) model it: a `burst` `center`
  "target", `radius` 2, `delay_s` 0.6-1.4, `every_s` the median, `damage_player` and `damage_pet` from the numbers.
  Then two Ossuary level 3 batches (`--runs 96 --team phoenix_incubus --prior harness/data/harness.db -- --vet-range
  5`), the firebrand in `TARGET_AREA` (a per-special `"keep": true` read by `tamer._target_area`) and not; keep it
  only if damage on Logan an hour drops and runs with a death don't rise; write both into docs/SIM.md "The Ossuary".
  This is a code change.
- **Evidence so far**:
  - 2026-12-15 (session, 8 Ossuary tags 20261028_165135 .. 20261215_103515): 23 ignites with the explosion's item;
    Logan 18-28, the pets 30-42; period 14.9-16.6 s.
  - 2026-12-15 evening (session, those tags and 20261215_170803; `logs`-local scratch over aoe_scan rows): 30
    ignites, 26 with the 0xABF6 item, 16 with a number on one of ours: within 2 of the item 27 of 32 of ours hit, 3+
    0 of 16; the item 0.59 s after the emote beside it, 0.89-1.41 s from 3-11; Logan 18-40 (5 hits), the pets 28-50.
  - 2026-12-17 (nightly, tags 20261216_084141, 20261216_203857; aoe_scan `--area 5540,980,5700,1370`): 21 ignites,
    all 21 with the 0xABF6 item 0.58-1.55 s after the emote, 15 with a number on one of ours: within 2 of the item 31
    of 32 of ours hit, 3+ off none (two 8s on the pets 4 off at 17:30:24 another attacker's [INFERENCE]); Logan 19-32
    (8 hits: 19, 19, 19, 20, 23, 23, 29, 32), the pets 28-39 (median 33); period 15.1-16.1 s (4 pairs).
- **Answer** (2026-12-17, nightly; 51 ignites in all): no keep. The model was in since 2026-12-15 evening and the
  day's numbers fall inside it (`delay_s` 0.5 + 0.08 s a tile, `every_s` 15.5, Logan [18, 40, 26], the pets [28, 50,
  33]), so the data stays. Ossuary level 3, 96 runs seed 17 (`--team phoenix_incubus -- --vet-range 5`), the
  firebrand in `tamer.TARGET_AREA` (keep 3 off the pets within 12, `--set tamer.TARGET_AREA=...`, what `area_keep` on
  its special would do) against not: its bomb on Logan 121 -> 65 an hour, but all damage on him 994 -> 1,028 an
  hour, runs with a Logan death 7 -> 7, pet deaths 57 -> 71, kills 255.5 -> 254.1 an hour, banked 169,181 -> 173,545
  an hour. Damage on Logan didn't drop, so the keep is left out (docs/SIM.md "The Ossuary: the firebrand's keep
  (nightly 2026-12-17)").

### loot-faster: loot a corpse at the user's own pace (done 2026-12-17)

- **Added**: 2026-12-16, the user: "looting should be faster". PLAYBOOK P0 (efficiency is #1: reduce delays).
- **Where**: any (every hunt scenario; the runner's corpse loot, `--xp-farm` runs too, where only items are taken).
- **Question**: how long does the runner spend on each corpse, from arriving beside it to the "looted N item(s)" line,
  where does that time go (its walk, the corpse's open, each lift and drop, settle waits, the loot bag's drops), and
  how does it compare with the user looting by hand? Live 2026-12-16 (hunt-20261216-164216-c40f) it took 2-4 s
  from "to the corpse: arrived" to "looted 1-3 item(s)", e.g. 16:46:27 -> 16:46:31 for 3 items from a lich magus.
- **Until then**: the runner paces each lift -> drop by humanize's `drag` (median 0.55 s, `harness/humanize.py`
  `REACTION_MEDIAN`; `loop_hunt.BLIND_PAUSES`), with the corpse open and the waits in `HuntLoop` loot code
  (`loop_hunt.py` around `self.human.wait("drag")`, `LOOT_DEFER_S`). ANTICHEAT.md §"Fight actions at a Razor
  hotkey's pace" is the rule for what may go at a macro's pace.
- **Look**:
  1. The runner: over the day's hunt task logs (`logs/tasks/hunt-*.log`), the time from each "to the corpse:
     arrived" (or the loot start when no walk) to its "looted N item(s)" line, by N; the median and p90 per item.
  2. Where it goes: in the matching capture (`logs/session_*.jsonl`), per corpse the C2S 0x06 open, 0x07 lifts and
     0x08 drops against the S2C answers (the corpse's 0x3C contents, 0x27 rejects): the gap before the first lift
     (waiting on the corpse's contents?), each lift -> drop, drop -> next lift, and the last drop -> the runner moving on.
  3. The user's own looting: manual stretches in the digest (the user playing Logan by hand), the same gaps for his
     corpse loots (a 0x06 on a corpse, then his 0x07/0x08). Note whether he uses the client's grid loot or Razor.
- **Decide**: with 30 or more runner corpses and 10 or more of the user's:
  - Any wait the user doesn't make (a fixed settle, a sleep after the open, a re-read of the corpse between drags,
    the walk to a corpse already in reach): cut it, with a test on the loot's event order (test_sim's loot tests).
  - The per-item pace: bring `drag` (or a loot-only pause) to the user's measured median, never faster than his
    median, and record the numbers in ANTICHEAT.md (pace evidence, n, tags) and docs/HUNT_LOOP.md.
  - Fewer than that many: report the runner's numbers and what step 2 found, and cut only waits the capture shows
    the server doesn't need.
- **Evidence so far**: none.
- 2026-12-17 (nightly, tags 20261216_084141, 20261216_203857, 20261215_170803 from 12-16 04:00; task logs
  hunt-20261216-050641 .. 213850): the runner's corpses: 415 "arrived" -> "looted N" in the task logs (1 s steps),
  median 3 s, p90 4 (N=1: 2 s, n 186; N=2: 3 s, n 156; N=3: 4 s, n 27); in the captures 428 loots with a lift
  (727 lifts), last step -> 0x06 1.27 s (p90 2.49), 0x06 -> 0x24 + 0x3C 0.04 s, -> first lift 0.85 s (p90 1.33), lift
  -> drop 0 ms, lift -> lift 0.78 s (n 299), last drop -> next step 0.31 s; 38 0x27 rejects. 426 of the 428 corpses
  were opened first by the client's Auto Open Corpses (range 2), 1.42 s median before the runner's 0x06. The user's:
  18 loots, 47 lifts (21:10-21:29 and 23:29-23:49 on 12-16, the client's grid loot: lift and drop in one instant,
  x/y 0x7FFFFFFF): his client's open 0-0.2 s after his step in 14 of 18, open -> first lift 1.27 s (p10 0.70, p90
  3.26), step -> first lift 1.60 s against the runner's 2.17 s, lift -> lift 0.70 s (n 29; 0.83 s, n 209, in the
  2026-12-14/15 captures), last drop -> next step 0.63 s.
- **Answer** (2026-12-17, nightly; counts met: 428 runner corpses, 18 of the user's): the waits he doesn't make were
  the `use` pause before the corpse's double-click and that double-click itself where his client had opened the
  corpse already. `HuntLoop.loot` now opens at once on arrival and not at all when the client opened it with its
  contents seen (`client_opened`); the corpse's first lift waits humanize's `find` (median 1.2 s, his 1.27 s), the next
  ones `drag` as before: the runner's lift to lift (0.78 s) is at his median already (0.70-0.83 s), so the per-item
  pace is unchanged. Test: test_sim `test_loot_open_pace`. Ossuary 3, 48 runs seed 17, before -> after: kills 4,527 ->
  4,815 (169.5 -> 173.4 an hour), value banked 132,162 -> 135,204 an hour, damage on Logan 718 -> 675 an hour, runs
  with a Logan death 3 -> 3 (pet deaths 11 -> 18). ANTICHEAT.md "The corpse loot's pace", docs/HUNT_LOOP.md "Loot"
  ("The pace"), docs/NOTES.md "Loot pace".

### arrival-stall: Logan stands still for seconds after stepping onto the hunt level (done 2026-12-17)

- **Added**: 2026-12-16, the user: "After stepping through to level 3 of a dungeon, Logan stands there for several
  seconds doing nothing".
- **Where**: any; every dungeon's hunt level on a run's first visit (`harness/loop_hunt.py` the visit's start, ~line
  7725; `harness/hunt_return.py` `model`; `crawl.Crawl` floor build).
- **Question**: none about where the time goes (below); the question is how to remove it without losing what it
  computes.
- **Until then**: on arriving on the hunt level the runner computes the return threshold on the spot: it reads every
  `hunt` job event since `hunt_return.LIVE_SINCE` from the store (`memory.job_events`) and the episodes for
  `hunt_return.model`, then builds the crawl's floor map. Nothing moves meanwhile; Logan and the pets stand on the
  teleporter's landing, where monsters and players arrive too.
- **Look**: the task logs' gap between "the hunt: arrival (x, y)" and the next lines ("return threshold: …",
  "crawl: dungeon level 1 floor: … (map, N s)") on each run's first visit, and on later visits (`grep -n -A3 "the hunt:
  arrival\|teleported: stepping onto" logs/tasks/hunt-*.log`). Time `memory.job_events("hunt", LIVE_SINCE, …)` and
  `hunt_return.model` against the live store (read-only) to see which part is slow and how it grows with the store.
- **Decide**: make the arrival act at once:
  - Compute the return threshold (and anything else read from the store) before the run leaves home, or once at the
    run's start, or in a background thread, and only refresh it per visit from the run's own events; the first
    visit must not wait on the store. If `job_events` is slow because of the store's size, add the index or a
    narrower query it needs (docs/MEMORY.md).
  - Build the crawl's floor map before the recall in, or cache it per level (it is the same floor every visit).
  - The arrival's first act (the pets' guard, the first patrol or a fight with what is there) within ~1 s of the
    landing. A test that times the visit's start with a large store (a fixture with tens of thousands of hunt events)
    and fails while the query is on the arrival path; check every task log of the next night for the gap.
  Docs: HUNT_LOOP.md (the visit's start), NOTES.md (the numbers).
- **Evidence so far**:
  - 2026-12-16 (session): the gap is the first visit's, 13-19 s; later visits ~1 s:
    - Ossuary 3: hunt-20261216-134533-0090 13:48:12 arrival -> 13:48:25 "return threshold" (13 s), then the floor
      13:48:26 (0.7 s map); its visits 2 and 3: 14:05:51 -> 14:05:51 and 14:29:16 -> 14:29:17. hunt-20261216-084456-552f
      08:47:26 -> 08:47:39 (13 s).
    - Inferno 2: hunt-20261215-204214-a552 20:44:39 -> 20:44:58 (19 s) then the floor (3.0 s map); hunt-20261216-
      050641-e6a7 05:11:25 -> 05:11:39 (14 s) then the floor (2.1 s).
  - 2026-12-17 (nightly, tags 20261215_170803, 20261216_084141, 20261216_203857; task logs hunt-20261216-*): 12 first
    visits (Ossuary 3 x 9, Cavernam 3 x 2, Inferno 2 x 1) 13-27 s from the landing to "return threshold" (median
    14.5), 15-29 s to the first act (median 16.5), the floor's map build 0.7-2.1 s after it; 6 later visits 0-2 s and
    1-2 s. A copy of the live store (86,642 hunt events since LIVE_SINCE): `job_events` 1.0-1.5 s (0.5 s for the 4
    kinds the threshold reads, 1,849 rows), the visit rows 0.05 s, `model` 0.1 s; the first visit's other 12-26 s were
    `crawl.load_prior` rebuilding the older kills from the event log (600k intents, 851k "-N" rows scanned).
- **Answer** (2026-12-17, nightly): built as Decide says, the store read at home before the recall in
  (`HuntLoop.read_store`): the threshold's visit rows and events (`memory.job_events(kinds=...)`), each visit adding
  the run's own since; the crawl's fights (`crawl.prior_fights`), the landing adding the spot's zone stats only; the
  floor from the last `--enter-via` teleporter's known landing (`crawl.floor_ahead`, taken by `Crawl.setup` when we
  land there). The floor needs none of the level's items (the Ossuary 3, Cavernam 3, Inferno 2 floors built without
  them: the live 10,829, 14,752, 27,482 tiles). Test `test_loop_hunt.py arrival` (39,260 hunt events): the visit's
  start 3k SQLite VM steps, 0.06 s, against 510k for the events (the old path 1,291k, 0.72 s). Simulator Ossuary 3,
  8 runs seed 17: 170.4 kills/h, 123,804 value/h, 587 on Logan/h, 1 run with a death, before and after alike (its
  clock never charged the store's time). Next: the next night's task logs, landing to the first act on first visits.
  docs/HUNT_LOOP.md "Recall in, recall out" (the visit's start), docs/NOTES.md "The arrival stall".

### loot-bag: loot into the user's trapped pouch, as the client's "Set loot bag" does (done 2026-12-16)

- **Added**: 2026-12-15, the user: "Currently the runner dumps all loot in the main pack. But in the client I would use
  the 'Set loot bag' button on the grid loot interface and have the loot and gold go into a trapped pouch in my bag.
  The TODO is to do that and make sure the drop off still functions, probably have to open the trapped pouch to pull
  out any items that aren't grabbed by the tomes/shelf/stockpile. Make sure the agent checks how the client sends loot
  directly to a trapped pouch when I use 'Set loot bag' and does the same thing so it looks like a regular client."
- **Where**: any (the hunt runner's loot, every dungeon); `harness/loop_hunt.py` (`loot`, `grab`, `drop_gold`,
  `loot_own`), `harness/ctl.py` `act loot`, `harness/dropoff.py`, `harness/hunt_return.py`, `harness/regear.py`.
- **Question**:
  1. **The wire.** What does ClassicUO send when "Set loot bag" is set on the grid loot gump and an item is looted:
     the lift (0x07) and the drop (0x08) with which container serial, x/y (0xFFFF?) and grid index, in what order and
     at what pace, and does gold go the same way? Our `act loot` and the runner send "the stock GrabItem shape"
     (`0x07` lift, `0x08` drop into the backpack; docs/OVERSEER.md §2 `act loot`, ClassicUO `GameActions.cs`
     GrabItem 819-852). Read ClassicUO's source (GridLootGump's "Set loot bag", the profile's grab bag serial,
     GameActions.GrabItem with a bag). Check it against the user's own looting in the captures: 0x08 drops
     from a corpse's item into a pouch inside the backpack (`logs/session_*.jsonl`, manual stretches; the
     nightly digest names them). The runner must send exactly what the client does (ANTICHEAT.md).
  2. **The trapped pouch.** Double-clicking a trapped pouch sets its trap off (store #17192: "never double-click them
     to look inside (it sets the trap off, 1 hit each; a shift on 2026-12-12 spent four that way)"; #9808: no damage
     to the owner since 2019, still breaks Paralyze). Does a drop into a closed pouch need it opened? Does the
     client learn what's inside without opening it (0x25 per item dropped in)? Does the trap re-arm? Opening it at the
     drop-off may cost the trap the user keeps it for. Find out from the captures and the store, then decide by best
     judgement (the user keeps the pouch trapped against thieves and Paralyze, so the code opens it only when the
     evidence shows nothing else gets the items out) and report it.
  3. **Which pouch.** The client keeps the loot bag in its profile; the runner can't take it from there (Constraint 1:
     the client's files are the user's). Take the pouch the user's own grid looting dropped into most recently (the
     captures), or a setting the user gives (a store meta per character, set by a `ctl` command), and say which.
- **Until then**: every loot lift is dropped into the backpack's root. The drop-off (`dropoff.run`: the user's Razor
  "New Drop Off", the tomes' "add from backpack" context entries, the shelf, then `to_chest` items into the chest)
  works on the backpack. `hunt_return` values what the pack carries. `drop_gold` drops "the largest pile's" gold.
  `regear` looks for a crook in the backpack root.
- **Look**: the ClassicUO source (wherever it sits locally; the upstream tree is gitignored) for the client's grab bag
  path, then the captures for the user's looting with a bag set: `jq.exe -c 'select(.dir=="C2S" and (.id=="0x07" or
  .id=="0x08"))'` over the manual stretches' session files, each drop's container against the pouches in his pack
  (graphic 0x0E79, under the bag 0x63C3AAB1; #17192). The same captures for what the server sends the client for a
  drop into a closed pouch (0x25), and for a trapped pouch's open (its trap message, the 0x24/0x3C).
- **Decide**: the code change waits only on the evidence: the client's packets for a loot-bag drop, from ClassicUO's
  source and, if the captures hold any, the user's own drops. No evidence of the wire yet: build nothing that sends,
  and report what is missing. Otherwise one code change:
  - The loot (corpse items and gold) goes into the loot bag with the client's exact packets and pacing. The
    corpse run's own gear (`loot_own`: the crook, the hand items, armor) keeps going where the re-gear looks for it,
    unless the client sends those to the bag too.
  - Everything that reads the pack's loot reads the bag at any depth: `hunt_return`'s carried value, the weight and
    `drop_gold` (its pile is in the bag now), the drop-off. Check whether the tomes', the shelf's and the stockpile's
    "from backpack" entries take items out of sub-containers. Whatever they leave in the bag goes to the chest by lift
    and drop from the bag, opening it as decided above (Question 2).
  - Tests: harness/test_ctl.py `act loot` (the drop's container is the bag), harness/test_dropoff.py (items in the bag
    reach the chest), the simulator's loot (sim/world.py: drops into a pouch) with a `test_sim.py` loot test, and the
    hunt-return value with gold in the bag.
  - Docs: docs/HUNT_LOOP.md (loot), docs/OVERSEER.md §2 `act loot` and the drop-off, ANTICHEAT.md (the packet shape
    and its evidence), docs/NOTES.md (the captures' findings), the store (`know add --source observed`).
- **Evidence so far**: none. 2026-12-15 (session): Logan's pack holds pouches 0x429DE7C9-CC (graphic 0x0E79, not in a
  container per the world model at the time); the trapped ones of #17192 are 0x63C3AAB2-AAB5 and 0x672FF6F6.
  - 2026-12-16 (nightly, the 10 manual stretches of the window, tags 20261214_103906 .. 20261215_103515; rows in
    logs/nightly/20261216/TodoLooks/loot_bag_drops.json): the wire is in the captures. 653 C2S drops by the user's
    client, 503 from a corpse into a pouch (0x0E79 inside a 0x0E76 bag; 214 of them gold; 5 pouches, one a session):
    0x07 lift of the whole stack and 0x08 drop in the same instant, 22 bytes, x and y 0x7FFFFFFF, z 0, grid 0, the
    pouch as container, 0.55-1.11 s apart (median 0.88); the server answered 120 with a 0x25. The runner's 464 drops
    in 20261214_103906 have the same shape into the backpack 0x445E9F92. The pouch was opened at the drop-off 3 of 3
    times: the first double-click sets the trap off (-1 on Logan, "You now have 3 trapped pouches remaining."), the
    second opens it; a spent pouch reopened 27 min later opened at once (1 case). The ClassicUO source is not local.
    Decide met; not built on 2026-12-16; due on the next night.
- **Answer** (2026-12-16, the session; docs/NOTES.md "The loot bag", store #17217-#17219): built as Decide says.
  1. **The wire**: the runner and `ctl act loot` drop each corpse item and its gold into the loot bag the way the
     client's 503 drops went. The 0x07 lift of the whole stack and the 0x08 drop go back to back, x and y
     0x7FFFFFFF, z 0, grid 0, the pouch as the container, and the pouch stays closed. The pace is unchanged: the
     runner's drops in 20261214_103906 came 0.85 s apart (median), the user's 0.89. Gold goes the same way. The
     corpse run's own gear (`loot_own`) still goes to the backpack.
  2. **The trapped pouch**: a drop needs no open, and the server's 0x25 tells the world model what went in. The trap
     doesn't re-arm. The drop-off's "from backpack" entries (tomes, bank deposit, stockpile Restock) take from the
     closed pouch: 20261214_103906 8144.4-8144.5, the pouch's aspect cores, gems and gold went with the picks. Only
     the `to_chest` items stay (the user's three drop-offs left 1, 3 and 1: runes and an ore map). So `dropoff.run`
     opens the pouch only when the world model knows such an item in it, as the user does: the first double-click
     sets the trap off (a hit), the second opens it (`pouch.open_container`). Then it lifts them into the chest. A
     pouch the entries emptied is never double-clicked. `drop_gold` takes a pile it can reach without a live trapped
     pouch first.
  3. **Which pouch**: `--loot-bag auto` (default) and `act loot` take the store's per-character setting (`ctl lootbag
     set <serial>|pack`, `clear`), else any live trapped pouch in the pack. The first build took the captures'
     latest grid-loot drop (0x4C302375, no longer in Logan's pack); the user replaced that the same day: "Loot bag:
     pick any trapped pouch, it won't be the same one after we pop it and resupply them from the shelf". The pouch
     in use is kept while it stays live and in the pack, then the next live one (`pouch.live`: shallowest, then by
     serial); none: the backpack. A Paralyze pops the one in use last (`pop_pouch`). Every pouch the loot went into
     is noted (meta `loot_bags`), so the carried value and the drop-off still read a popped one.
  - Everything that reads the loot reads the bags: `hunt_return.carried(…, bags)` (the return rule, the drop-off's
    "gp carried"), `pack_gold` (any depth already), `drop_gold`, `dropoff.chest_items(…, bags)`.
  - Tests: test_ctl.py (`lootbag`: any live pouch, the next once popped, kept while live, set/pack/clear; `act loot`
    drops into the pouch), test_dropoff.py (`test_dropoff_loot_bag`, a popped bag and the one in use),
    test_hunt_return.py (gold in the bag), test_pouch.py (`test_loot_bag`), test_sim.py (`test_loot_bag`,
    `test_loot_bag_popped`; `test_corpse_run` counts the bag's gold).
  - Simulator: Ossuary 3, 24 runs each, same seeds. Backpack vs pouch: 1 vs 0 runs with a death, 2 vs 1 with a pet
    death, 361 vs 352 kills and 287k vs 288k gold an hour on the level (docs/SIM.md "The loot bag"). Kept on.

### most-gold-an-hour: hunt the mobs that pay best for what they cost (done 2026-12-16)

- **Added**: 2026-12-15, the user: "since typically deeper into a level in a dungeon has harder mobs that drop more
  gold and loot, the runner should try to make the most gold per hour it can by focusing on the most profitable mobs it
  can farm efficiently without dying".
- **Where**: any; the dungeons with runner time first (`mausoleum` level 3, `ossuary` level 3, `inferno` level 2).
  Every creature type, every zone of a hunted floor.
- **Question**: which creature types, and which zones of a floor, give the most value an hour (gold and loot) for what
  they cost (fight time, the walk, hits lost and potions, pet deaths, the deaths they take part in)? Does the runner's
  choice of what to pull and where to patrol follow that?
- **Until then**: the crawl's pick of a monster in view (`harness/crawl.py` `Crawl.seek`) scores it by **gold coins**
  per kill (`Model.estimate`, `add_gold` from the `loot` events' `gold`) over `fight_s + SEEK_KILL_S + SEEK_STEP_S x
  route steps`. It counts neither the loot items (priced in the store as `loot:<name>`, valued by
  `harness/hunt_return.py` for the leave threshold) nor the damage or the risk. The patrol's zones are walked for
  coverage, not ranked by value. The level is the user's to choose per shift (the shift skills' tables, docs/SIM.md
  per-level gp an hour).
- **Look**:
  1. Value per type, per dungeon and level, from the store (read-only): the `hunt` job events `loot` (`name`, `gold`,
     `items`; skip `refused`), `fight` (fight seconds, hits lost, outcome), `kill`, `death` (the attackers), and the
     `where` of each (escape.dungeon_at for the level, `Crawl.zone_at` for the zone). Value an item at its
     `loot:<name>` price with hunt_return's lookup (unpriced: 0, listed). Write it as a read-only scan,
     `harness/sim/value_scan.py --scenario S [--level N] [--since DATE] --json OUT`, with a test on a small store
     fixture. Per type: kills, gold a kill, item value a kill, the items' share, fight s, hits lost a kill, value a
     fight minute, value an hour by the seek score's own cost (`fight_s + SEEK_KILL_S`), deaths and pet deaths with it
     among the attackers. Per zone: minutes, kills, value, hits lost. Rank the types by gold-only value an hour and by
     full value an hour, side by side.
  2. Check whether the simulator's corpses carry priced items (sim/world.py loot, the scenario's kb `gold`). If they
     hold gold only, its gp an hour undercounts the item-rich types, and the before/after below must count item value
     too (sim/run.py `banked` and the batch rows).
  3. Per dungeon, value an hour and deaths an hour by level: live (the store's visit rows) and simulated (docs/SIM.md).
- **Decide**: a type's row counts with 30+ kills.
  - **Items change the ranking**: two or more counted types swap places between the gold-only and full-value ranks,
    or items are 25 %+ of the value of a counted type. Make `Model` learn value per kill (gold plus priced items) in
    place of gold, with a test in harness/test_crawl.py (or the crawl's tests) on a type whose items outweigh another's
    gold. Prove it on Maus 3, Ossuary 3 and Inferno 2: 96 runs each, seed 17, before and after, with full value banked
    an hour as the measure (item value added in sim/run.py first if step 2 found it missing). Keep it only if value an
    hour rises and runs with a death don't.
  - **Cost of the kill**: then a risk term in the seek score, the potions' price for its hits lost a kill (the store's
    potion price), with the deaths it takes part in as an avoid list (`--never-aggro`-style, the runner's own) only for
    a type in 2+ deaths and a rate over the level's. Same batches; keep it only on the same test.
  - **Zones**: a zone at half the floor's value an hour or less over 60+ minutes in the store: report it. A patrol
    weight toward the best zones (a change in `Crawl.choose`) only with the same batches' proof.
  - **Levels**: report only. Write the per-dungeon table of value an hour and deaths an hour by level, live beside
    simulated, in the night's report for the user. The level stays the user's word, as do the shift skills' tables.
  The scan and its report are no code change. Fewer than 30 kills of a type: list it as thin.
- **Evidence so far**:
  - 2026-12-15 (session): Inferno level 2's first two live runs (hunt-20261215-204214-a552, hunt-20261215-223509-cc5f),
    7 drop-offs: 279,769 carried, 192,829 of it gold and 86,940 items (31 %; 66 % in visit 1, 12 % in visit 2;
    `drop-off:` lines in logs/tasks/). The seek score counts the gold part only.
  - 2026-12-16 (nightly): Look 1-3 done, `harness/sim/value_scan.py` (docs/SIM.md "All dungeons: value an hour by
    creature type and level"), the store 2026-10-15 to 2026-12-16 04:00. **Items change the ranking** on every level
    with counted types: Maus 3 19 counted types, 27 pairs swap between the gold-only and full-value ranks, items 25 %+
    in 15; Ossuary 2 18 types, 23 pairs, 7; Inferno 2 8 types, 8 pairs, 4 (Ossuary 3: 50 kills, every type thin). But
    the big drops (10k+: cores, research materials, maps) are a chance a kill alike for every type of a level (2.0 % of
    Maus 3's kills, chi-square 18.5 on 18 df; 0.9 % Ossuary 2, 16.6 on 17; 1.1 % Inferno 2, 4.0 on 7), so the raw
    swaps chase single drops (Maus 3's bound soul first on one 399,999 bottle); with the level's big drops pooled a kill
    (306 / 128 / 162 gp) 14 / 3 / 4 pairs still swap: the fast kills gain (Maus 3's shade wolf 12th -> 6th). Step 2:
    the simulator's corpses hold gold only (items 25-36 % of the live value carried home). No zone at half its floor's
    value an hour over 60+ minutes. Per level live value / deaths an hour: Maus 3 146,974 / 0.52 (sim 147,857 gold /
    ~0.31), Ossuary 2 86,510 / 0.30 (sim 103k / 0), Ossuary 3 141,287 / 2.5 over 0.4 h (sim 122,545 / ~0.18),
    Inferno 2 124,238 / 0 with 1.31 pet deaths (sim 108,564 / 0). Its code change was not made that night; due on
    the next night.
- **Answer** (2026-12-16, a session on the nightly's Decide; docs/SIM.md "Value a kill: the loot items on the corpses
  and in the crawl's model", PLAN.md "Value a kill"):
  - The simulator's corpses now carry the live loot items (`sim/value_scan.py --loot-table` ->
    `data/sim/<scenario>_loot.json`, `World._loot`), named and priced as live; run.py banks their value
    (`items_banked_gp`, `value_banked`, `all:` `value_banked_per_h`). Items are 29 / 17 / 25 % of the simulated value
    banked on Maus 3 / Ossuary 3 / Inferno 2 (live 34 / 20 / 26 %).
  - `crawl.Model` learns value a kill (gold and items at `loot:<name>`, the 10k+ big drops pooled over every kill;
    `Model.add_value`, `crawl.kill_loot`) and `Crawl.seek` scores by it with `crawl.VALUE_ITEMS`. Test
    harness/test_crawl.py `test_value_seek` (a wraith's 400 gold and 900 gp of items over a ghoul's 1,000 gold; the
    seek walks past the nearer ghoul to it), test_sim.py `test_loot_items`. Batches (96 runs, seed 17; value banked a
    game hour before -> after): Maus 3 189,514 -> 191,266, Ossuary 3 145,524 -> 147,704, Inferno 2 143,140 ->
    144,490 (and seeds 113, 209: 153,760 -> 154,173, 144,589 -> 146,624); runs with a death 28 -> 27, 4 -> 3, 1 -> 0
    (1 -> 1, 2 -> 2); pet deaths 1 -> 2, 23 -> 22, 14 -> 21 (19 -> 21, 11 -> 12). The Decide's test passes, but
    Inferno 2's pet deaths rose (44 -> 54 over 288 runs) and a runner change ships only without more: **it ships off**
    (`crawl.VALUE_ITEMS = True` turns it on). The loot events record each item's client name from now on.
  - The cost of the kill (`crawl.KILL_COST`: 10 gp a 27.5 hits lost, the store having no potion price; the types in
    2+ of our deaths at the place at a rate over the place's avoided, `crawl.death_avoid`): Maus 3 191,266 -> 187,276
    with its runs with a death 27 -> 21, Ossuary 3 and Inferno 2 unchanged (no type qualifies there). Fails the
    value test: **off**.
  - Zones: none at half its floor's value an hour over 60+ minutes; `Crawl.choose` unchanged. Levels: the nightly's
    table stands (docs/SIM.md "All dungeons").

### tome-main-page: read only the rune tome's main page before a run (done 2026-12-16)

- **Added**: 2026-12-15, the user: "The seer and/or runner seem to waste a little bit of time at the start of the run
  re-reading my whole rune tome page by page which is unnecessary; it should just click the button on the main runebook
  page for the rune it wants to use."
- **Where**: any; `harness/ctl.py` `_act_recall` (`--check`), `harness/escape.py` `read_book`/`read_runetome`,
  `harness/loop_lumber.py` `read_books`.
- **Question**: none about the cause (below). To settle: which callers need a rune's landing tile, which only the
  detail pages give.
- **Until then** (the waste): the recall itself already uses the main page only (`escape.recall`: the row's charge
  button 100 + row, the detail page only to cast the spell). The page-by-page read is `escape.read_book` ->
  `read_runetome` (the main page, then 13 detail pages for 26 rows, a human "read" pause before each). Three callers
  use it:
  - `ctl act recall <book> --check` with no library rune. The Seer runs it at every shift start and loadout check
    (docs/OVERSEER.md §5 step 2: "act recall 0x444AB1F3 --check: 2 at least"), and the shift skills' step 1 runs it
    before every dispatch. 2026-12-15 20:41 it took 13 s for charges and a row name, both of which the main page shows
    (`parse_runetome_main`, `runetome_rows`).
  - Outland Dan's lumber runner, at every run start (`read_books`, for `ctl lumber plan`'s landing tiles).
  - `act read_tomes` (a rune library; it needs the tiles, keep it).
- **Look**: `grep -rn "read_book\|read_runetome\|known_books\|remember_book" harness/*.py` for the readers of the
  remembered tiles (`places.known_books`: `ctl runes near`, `ctl lumber plan`, `act recall --rune`'s expected
  landing). Time a `--check` in the task logs or the Seer chat (`ctl chat --role overseer`, kind `action`, `act recall
  … --check`) for the before figure.
- **Decide**: one code change:
  - `act recall <book> --check` reads only the main page (`escape.check_ready`'s open, parse, close plus
    `runetome_rows` for the names): title, charges, default, row names. It keeps the tiles already remembered for rows
    whose name didn't change; `places.remember_book` gets a merge that never drops a known tile for the same row name.
  - The full page-by-page read only on request: `act recall <book> --check --tiles`. Use it when a rune is new or its
    tile is unknown, and in the lumber runner only for a book whose remembered reading lacks a row's tile or whose
    row names changed (the main page first, then detail pages only as needed).
  - Tests: harness/test_escape.py (a main-page check opens one gump and presses only 0) and harness/test_ctl.py
    (`--check` keeps the remembered tiles); the lumber runner's test if it has one for read_books.
  - Docs: docs/OVERSEER.md §2's `act recall` row and §5 step 2 (the check is the main page now), the shift skills'
    rune step unchanged (same command).
- **Evidence so far**: 2026-12-15 20:41 (session): `act recall 0x444AB1F3 --check` took 13.0 s for the tome's 26 rows.
  - 2026-12-16 (nightly, the Seer chat's `act recall 0x444AB1F3` actions with the captures 20261214_103906,
    20261215_103515, 20261215_170803): 12 checks in the window (all `remembered`, none recalled), each the tome's
    double-click then 14-15 gump presses: 12.0-17.9 s from the double-click to the result, median 13.2, 163 s in all.
    Readers (grep): `escape.read_book` in `ctl._act_recall` and `loop_lumber.read_books`, `read_runetome` in `act
    read_tomes`; `places.known_books` in `act recall --rune`, `ctl runes near`, `lumber_opt` and `mining_opt`
    (`spot_landings`). No lumber task in the window.
- **Answer** (2026-12-16, the session, on the user's "Something is still paging through the whole rune tome"):
  built as Decide says. `escape.read_book(tiles=False)` reads a tome's main page only (one gump, closed);
  `act recall <book> --check` uses it, `--check --tiles` the page-by-page read; `places.remember_book` keeps
  a remembered tile for a row whose index and name stand, and `places.missing_tiles` sends the lumber runner's
  `read_books` to the detail pages only for a row without one. Tests: test_escape.py (26 rows read with one
  press), test_places.py (tiles kept; a renamed row loses its tile and asks for a full read), test_ctl.py.

### idle-blockers: monsters that never wake shouldn't hold the walk in

- **Added**: 2026-12-16, the session's own finding (the Seer's report on hunt-20261215-235554-940b): visit 4's walk in
  stood ~6 min (01:20:11 on level 1 -> 01:26:14 through the gateway) before level 1's gateway (7588, 2100). Three idle
  monsters stood by it at (7583-7589, 2110-2116): "questionably trained explosive pack llama" 0x000CB7C3 and "highly
  trained demolition ox" 0x000CC875, 0x000CDA90, with an infernal soldier. The same group took ~40 s on visit 3
  (00:58:08). No hits lost.
- **Where**: `inferno`, level 1 (the gateway); types `questionably trained explosive pack llama`, `highly trained
  demolition ox`, and any type that stays idle through the runner's step-ins.
- **Question**: what are these two types? Are they spawned monsters that never aggro, or do they act once attacked
  (their names suggest an explosion)? None is in `inferno_kb.json` or `inferno.json`, and the store has nothing on
  them (`know search "explosive pack llama demolition ox"`). Then: what should the walk in do with an idle type that
  doesn't wake through a step-in?
- **Until then**: the runner treats them as any idle hostile. The fought leg loops through "holding here: … ahead at
  10 tiles: the pets first", "front at …", "step-in: … still idle after 10-14 s with no act; the hold ends", "no front
  at … (its clock on us)", "duck: the idle … has us in its range and sight", "would wake 4 worth 3.2 at once (budget
  3)" (they count in the pull budget), and "dropping …: neither fighting the pets nor us for 15 s; skipping it for
  60 s", after which it holds for them again.
- **Look**: every Inferno capture since 20261214_103906 (`python harness/play_review.py --task <id> --moment <t>` round
  each sighting; the run logs: `grep -h -i "llama\|demolition ox" logs/tasks/hunt-*.log`). Per type: whether it ever
  went into war mode, swung, cast or emoted; its notoriety and body; any kill of one (its corpse, loot, what happened
  on its death: an explosion's effect and numbers on ours within a few tiles); the wiki and the store (`know search`).
- **Decide**: by best judgement, as the file's intro says.
  - Never seen to act after 3+ step-ins in all: the runner learns such a type as passive for the run after one step-in
    with no act (no hold, no front, no pull-budget weight, no duck). The walk in goes past it and keeps the step-in's
    distance. Add a test in `test_sim.py` (an idle type that never wakes beside the gateway: the walk in passes within
    a minute) and a kb/scenario entry marking it `passive` with its evidence.
  - Seen to act, or to explode on death: model it (`specials`) and make the leg go round it or let the pets kill it from
    range, with the same test shape.
  - Either way, record what it is in the store (`know add --source observed --entity "<type>"`) and docs/NOTES.md's
    Inferno section.
- **Evidence so far**: 2026-12-16 01:20-01:26 (hunt-20261215-235554-940b): 3 of them idle through 4 step-ins
  (01:23:30, 01:24:10, 01:24:46, 01:25:07), none acted; 41 log lines name them in today's runs, none a fight.
  2026-12-16 (nightly): the three walk ins that ended "no route" by them (02:18:11 at (7578, 2121, -30), 02:24:29 at
  (7579, 2121, -30), 02:29:41 at (7577, 2121, -30)) were cut by a portcullis row down across (7585-7591, 2103), not by
  them: replayed through Mover.plan, the route there is gone only once those items are in view (docs/NOTES.md "Inferno:
  the gateway's portcullis").
  2026-12-16 (session, capture 20261215_170803 to 02:42, four runs' logs): 9 step-ins, none acted; 0 war-mode flags in
  87 updates; the pets sent at one 7 times, no fight; 91 log lines, none a fight; players walked onto their tiles (a
  shove: Kafral 01:23:52, GUDETAMA 01:24:11).
  2026-12-16 (nightly, the Look): capture 20261215_170803 replayed (`harness/sim/idle_scan.py`) and the four runs'
  logs (hunt-20261215-235554-940b, hunt-20261216-014104-377b, -022057-429d, -022636-a9fa; 101 lines name them). The
  llama 0x000CB7C3 (body 0x124, gray 3, flags 0x08) and the oxen 0x000CC875, 0x000CDA90 (body 0xE3, gray 3, flags
  0x09, never stepped): no war mode, swing, cast, emote, 0xA1 or death; only idle animations (the llama's actions 3,
  9, 10); the 0x16/0x17 health-bar type 2 (yellow) on all three. **9 step-ins with no act** (4 + 4 + 0 + 1), 26 holds,
  9 fronts, 13 ducks, 9 targets of which 7 were dropped after 15 s with no fight. The store had them (#17206: blessed,
  never act).
- **Done**: 2026-12-16 (nightly and session). **Answer**: a blessed (yellow-bar, flags 0x08) pack llama and two frozen oxen
  (0x09), invulnerable and never acting: scenery, not monsters. Across 13 captures (the 5 Inferno ones since
  20261214_103906 and the 8 largest others) the 12 mobiles carrying 0x08 (these three, "Lord Woofington III", 8 town
  NPCs) never went into war mode, swung, lost hits or died; no hostile carries it. **Change** (root cause, the flag
  rather than learning the type after a step-in): `threats.identify` makes a non-player with 0x08 out of war mode an
  `npc`, so `combat.attackable` and everything built on it (holds, fronts, step-ins, ducks, the pull budget, targets)
  skip it (`threats.FLAG_YELLOW_BAR`; P19). kb `passive` rows for both types in `inferno_kb.json`, their three spawns
  by the gateway in `inferno.json`, and the simulator's `passive` creatures (kb `flags` 8/9 shown live; never a target,
  the oxen frozen, nothing lands). Tests: `test_threats` `test_yellow_bar`; `test_sim` `test_inferno_gateway_blockers` (the walk in past them:
  83.6 s and 14 lines on them before, 7.9 s and none after on the nightly's layout; 110 -> 26 s on the session's, and a
  wall of them before the strip: through with a shove). docs/NOTES.md "Inferno: the yellow-bar pack animals by level
  1's gateway". Undo: `--set threats.FLAG_YELLOW_BAR=0` (simulator) or set it to 0 in threats.py. The session found
  and fixed the same the same night (blessed never a target, kb `passive` types and types learnt passive after an idle
  step-in left out of aggro.View); the two were merged into this one flag rule, the kb rows keeping the session's
  `flags` (8, 9) and `passive: true` for the simulator. **The "no route" aborts** (02:18:11, 02:24:29, 02:29:41) were
  the gateway's portcullis, not these: `agent_link.WalkShut`, the walk in waits up to 120 s for a way ground items
  in view shut, then the gold moongate (`test_inferno_gateway_shut`); any other no route while safe is planned again
  3 times, then the gold moongate (`test_walk_in_shut`). docs/NOTES.md "Inferno: the gateway's portcullis".

### aspect-keep-users: re-apply the aspect the book last wore, never overwrite the user's

- **Added**: 2026-12-15, the user: "The runner seems to be always applying Fortune aspect to the spellbook, but my
  original instruction was to reapply whatever the last aspect was after death. At the start of todays runs I had it
  set on Void to level it, and now we're wasting XP since Fortune is currently already at its cap".
- **Where**: any (Logan Wolf's re-gear at home, every hunt run's start); `harness/regear.py`.
- **Question**: none about the cause (below). One fact to settle: does a death take the spellbook's aspect off (the book
  plain, hue 0), or does the book keep it? PLAN.md's simulator notes say "the aspect lost on death" for the armor. At
  20:42 the book wore hue 2599 (Void) 14 min after the Ossuary death at 20:28:05, but the user may have set it again
  in between.
- **Until then** (the bug): the re-gear (`regear.needs`, `step_aspects`) compares the book in hand with the saved
  outfit's `spellbook.hue` (store meta `OUTFIT_KEY`) and calls any other hue "off". The outfit was saved with Fortune's
  2843 (the user's aspect of 2026-12-14). So each run start today found the user's Void and put Fortune back: 11:35:25
  "re-gear at home: the spellbook aspect off (hue 2599, not 2843)", 11:35:57 "re-gear: the spellbook aspect Fortune:
  Fortune aspect activated. (12484 -> 12479 essence)", the same at 20:42:23/20:42:56
  (logs/tasks/hunt-20261215-113523-b1c8.log, hunt-20261215-204214-a552.log). Then "the outfit saved … spellbook (hue
  2843)" re-saved the runner's own choice. The armor aspect is checked the same way (`armor_hue`, "the armor aspect off
  (no piece in hue N)").
- **Look**:
  1. Each `death` job event of Logan in the store, and its session capture: the spellbook's hue (its item's 0x1A/0x25
     hue in `logs/session_*.jsonl`) in the last minute before the death and after the resurrection (the ghost run's
     `ghost_home` time), and the armor pieces' hues the same. `jq.exe -c 'select(.serial=="<book serial>")'` over the
     capture's item rows; the book is 0x42235568.
  2. `grep -h "spellbook aspect\|armor aspect\|outfit saved" logs/tasks/hunt-*.log`: every re-gear that activated an
     aspect, with the hue it found.
- **Decide**: make the fix whatever Look finds, as a code change:
  - The book's last aspect is the one it wore last. A hued book in hand whose hue differs from the saved one is the
    user's choice: adopt it (save it into the outfit, its aspect named by the menu only when the menu shows that hue,
    as `outfit_of` does) and activate nothing. Re-apply the saved aspect only to a plain book (hue 0/None), which is
    what a death leaves if Look shows it does. Do the same for the armor aspect (`armor_hue`).
  - Tests in harness/test_regear.py: a book in hue 2599 with 2843 saved -> no `needs` line, no activation, the outfit
    now 2599; a plain book with 2599 saved -> Void activated; the armor's two cases the same.
  - If Look shows a death leaves the book's hue on, write that in docs/NOTES.md and the store (`know add --source
    observed`): re-gear then has nothing to re-apply after a death but a plain book.
  - Docs: docs/HUNT_LOOP.md "The re-gear at home" (the aspect rule), docs/PLAN.md (the decision with the user's quote).
- **Evidence so far**: the two run starts above (2026-12-15 11:35, 20:42), each 5 essence spent putting Fortune over
  Void.
  - 2026-12-16 (nightly): the six captures with Logan's deaths since the book wore an aspect (20261212_124143 ..
    20261215_170803) replayed for the book's and each armor layer's hue: 12 deaths (8 `death` job events, 4 of the
    user's hand play), every one put the book into the backpack in hue 0 and left the armor worn afterwards in agapite
    2425; two moves of the book to the pack without a death kept its hue. Task logs: 8 aspect activations in 6
    re-gears, 4 on plain gear after a death, 1 the menu's Artisan, 3 Fortune over a hued book (2 over the user's Void).
- **Done**: 2026-12-16. A death takes both aspects off (the book to hue 0, the armor to its material's hue), so the
  re-gear re-applies the saved aspect only to plain gear; a hued book or suit in another hue than the saved one is the
  user's, kept and saved into the outfit (`regear.adopt`, `regear.suit_hue`, `regear.PLAIN_ARMOR_HUES`; loop_hunt saves
  it before `needs`). Tests: test_regear.py `test_aspect_keep_users`. Docs: HUNT_LOOP.md "The re-gear at home" step 3,
  PLAN.md "The aspect the gear wore last, never over the user's", NOTES.md "A death takes the aspects off". The store
  fact (`know add --source observed`, the death's hue 0 and agapite 2425) is left for a session with write access.
