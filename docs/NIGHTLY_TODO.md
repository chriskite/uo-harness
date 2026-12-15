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
runs in minutes. A question the captures at hand already answer is no item: answer it in the session. A closed item
moves to "Done" with the date, the answer and its counts; it is never deleted.

## Open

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
    "Inferno") before and after, and write both into docs/SIM.md. This is a code change: one of the night's three.
  - 1 hit: leave it open and record the counts.
  Fewer than 10: record the new counts under "Evidence so far" only.
- **Evidence so far**:
  - 2026-12-15 (session, tags 20261214_103906, 20261214_162905, 20261214_215529): 19 casts; within 7 and in sight 50
    observations, 23 hit (Logan 5 of 12); out of sight 0; beyond 7 none of 7 hit.

### firebrand-ignite: keep off the pets while an ossuarian firebrand is awake?

- **Added**: 2026-12-15, the session on the user's "Logan taking damage from many avoidable AOE mechanics" (docs/NOTES.md
  "The Ossuary: area hits on Logan in the 2026-12-15 level 3 run": two ignites on him in 8 minutes, 28 and 26).
- **Where**: `ossuary`, levels 2-3; type `ossuarian firebrand`.
- **Question**: its '*ignites*' explodes 0.59-1.37 s later on a tile by one of us (within 1: 16 of 17 hit, 2: 6 of 7,
  3+: 0 of 39), with no warning a step can beat. Does keeping 3 off the pets within its reach while one is awake
  (`tamer.TARGET_AREA`, the combustive zoas' scorch rule) cost the Ossuary less than the ignites do?
- **Until then**: neither the simulator nor the runner knows the ignite (`harness/data/sim/ossuary.json` has no
  `specials."ossuarian firebrand"`; `TARGET_AREA_EVERY_S` 15 keeps a 15.4 s hit out of `TARGET_AREA`).
- **Look**: `python harness/sim/aoe_scan.py --tag <tag> --area 5540,980,5700,1370 --json OUT` on each Ossuary tag of
  the night; per '*ignites*' emote the 0xABF6 hue 2929 `item` 0.5-1.5 s after it and the `num` rows on ours at its
  instant, by Chebyshev distance from that item; the period between one firebrand's emotes.
- **Decide**: report the new counts; with 40+ ignites in all (23 on 2026-12-15) model it: a `burst` `center`
  "target", `radius` 2, `delay_s` 0.6-1.4, `every_s` the median, `damage_player` and `damage_pet` from the numbers.
  Then two Ossuary level 3 batches (`--runs 96 --team phoenix_incubus --prior harness/data/harness.db -- --vet-range
  5`), the firebrand in `TARGET_AREA` (a per-special `"keep": true` read by `tamer._target_area`) and not; keep it
  only if damage on Logan an hour drops and runs with a death don't rise; write both into docs/SIM.md "The Ossuary".
  This is a code change: one of the night's three.
- **Evidence so far**:
  - 2026-12-15 (session, 8 Ossuary tags 20261028_165135 .. 20261215_103515): 23 ignites with the explosion's item;
    Logan 18-28, the pets 30-42; period 14.9-16.6 s.

## Done

(none)
