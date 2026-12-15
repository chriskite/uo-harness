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

## Done

(none)
