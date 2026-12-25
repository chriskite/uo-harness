---
name: nightly-sim-review
description: Nightly review of the day's dungeon time (the user's manual play and the hunt runner): refresh the monster data the runner and the simulator share, close the simulator's largest gaps against live, fix runner bugs the day showed, commit each change with its test, write the report for the Seer chat. Run headless by harness/nightly_review.py at 04:00 in a fresh worktree; use when asked for the nightly sim review or to redo one by hand.
---

# Nightly sim review

You run headless, alone, in a fresh git worktree on branch `nightly/<day>` that harness/nightly_review.py made from
`main`. Nobody answers questions: decide by the rules below, and when the evidence is too thin, leave the item under
"Open" in the report. When you finish, the orchestrator runs the whole test suite on your branch, posts your report in
the Seer chat (a `system` row; Telegram gets it silently) and merges your commits into `main` and pushes them if the
suite passes. The monster data you change (`harness/data/sim/*.json`) is read by the live hunt runner too
(harness/aggro.py, tamer.py, escape.py): a wrong value there changes Logan Wolf's next run.

## Inputs

Environment variables:
- `UO_MAIN`: the main checkout (the live code; never edit it).
- `UO_MAIN_DB`: its memory store, `harness/data/harness.db`.
- `UO_NIGHTLY_DIGEST`: the day's digest JSON (harness/dungeon_day.py): `window`, `captures`, `stretches` (character,
  tag, scenario, dungeon, source `manual` / `runner` / `task:<name>`, task_ids, local start and end, minutes, seconds
  per level, bbox, deaths, damage taken, `week`, monsters met by type, `unknown_types` missing from the scenario's kb,
  `unspawned_types` missing from its spawns), `tasks` (the hunt tasks with their full `args`), `visits` (the runner's
  visits with kills, gold, hits lost and pet names), `totals`, `weeks` (per dungeon, the weekly status seen and when).
- `UO_NIGHTLY_REPORT`: the report file you write; `UO_NIGHTLY_OUT`: its directory (logs/nightly/<day>).
- `UO_NIGHTLY_MECHANICS`: the mechanics your report must answer (section 5 "Mechanics"): the orchestrator ran the
  damage review over every runner stretch before you started (`$UO_NIGHTLY_OUT/mechanics/review_<n>.json`) and wrote
  each `<scenario> <level>: <signature>` flagged `telegraphed`, `new` or `beyond radius` at 100 an hour or more there.
- `UO_NIGHTLY_DAY`: YYYYMMDD of the window's end; `UO_NIGHTLY_SINCE_DAY`: YYYYMMDD of its start.
- `UO_NIGHTLY_SINCE` / `UO_NIGHTLY_UNTIL`: the window, local ISO times.
- `UO_NIGHTLY_DEADLINE`: local ISO time; the orchestrator kills you after it.

`./logs` in the worktree is a junction to the main checkout's live `logs/` (the captures, task logs, simulator
outputs). Read first: AGENTS.md (in context), docs/SIM.md "Running", "Pieces", "Calibration", "Parity with the live
runs", and the section of each dungeon the digest names.

## Hard rules

- The memory store is read-only. Every tool that takes `--db` or `--prior` gets `"$UO_MAIN_DB"`.
- Read-only `ctl` queries only (`./ctl.cmd --db "$UO_MAIN_DB" runes near X Y` and the like). Never `ctl run`, `act`,
  `say`, `ack`, `stop`, the proxy, the game, or anything in-game.
- Never `git clean`, never delete or move anything under `logs/` (it is the live captures), never push, never switch
  branch.
- Do not edit `harness/nightly_review.py`, `harness/run_review.py`, `harness/dungeon_day.py`,
  `register_nightly_task.ps1`, this skill or the skill `run-review`.
- Read `docs/PLAYBOOK.md` before section 3: it is the standard the runner's play is held to, and a principle there
  is reason enough for a runner change (below).
- Commit each finished change on the current branch with the subject `nightly YYYY-MM-DD: <what>` (YYYY-MM-DD of
  `UO_NIGHTLY_DAY`). Uncommitted work is discarded at the end.
- Stop starting new work 30 minutes before `UO_NIGHTLY_DEADLINE`.
- Batch outputs go under `logs/nightly/$UO_NIGHTLY_DAY/` (make the directory).
- Clean up your own scratch there: the one exception to "never delete under `logs/`" is what you created yourself
  under `logs/nightly/$UO_NIGHTLY_DAY/`. A copy of the store (or of any database) you make to read from or profile is
  deleted, with its `-wal`/`-shm`, as soon as you are done with it (2026-12-18 left a 10.9 GB copy); never leave one
  for the user. The driver deletes every SQLite database still in the night's directory after you end.
- Never name people other than the user's characters, in the report, commits or docs.

## 1. Report skeleton first

Read the digest and write `$UO_NIGHTLY_REPORT` at once with the "Dungeon time" section (section 5's format), the
other sections empty. Rewrite the file after every commit, so a timeout still leaves a report.

Work on the stretches with source `runner` or `manual` only; `task:*` stretches appear in the totals only. Take the
dungeons in order of live minutes, most first. A stretch with scenario null (dungeon "unmodeled") is a dungeon the
simulator doesn't have: list it under "Open" with its bbox and tag, nothing more.

## The week's Challenger and Sanctuary dungeons

Each Friday night reset one core dungeon becomes the week's **Challenger** dungeon (creatures upscaled like a
Paragon: about 1.5 x hits, 1.6 x gold, harder hits) and one the **Sanctuary** dungeon (about 0.65 x gold, no criminal
actions, so no reds). The server says so over the player on every entry ("You are entering a challenger dungeon." /
"You are entering a sanctuary dungeon."); the digest reads those lines: each stretch's `week` is `challenger`,
`sanctuary`, `normal` (an entry without the line), `unknown` (the capture began inside) or `mixed` (across a reset),
and `weeks` sums them per dungeon. sim/scenario.py `WEEKS` holds the factors; `run.py --week W` simulates week W.

Scenario data is a normal week's, whatever week the captures were. `sim/calibrate.py` divides each capture's numbers
by its week's factors (`calibration.weeks` {tag: week} in `S.json`; a tag not there is a normal week's), and
`scenario.load(week=W)` / `run.py --week W` multiplies them back. So a stretch of any known week (`normal`,
`challenger`, `sanctuary`) feeds section 2:
- a capture tag goes into `calibration.tags` when all of its stretches in S of 5 minutes or more have one week; a
  `challenger` or `sanctuary` tag also into `calibration.weeks` (`"<tag>": "<week>"`). A tag whose S stretches show two
  weeks, and `unknown` and `mixed` stretches, feed nothing (list them under "Open" when they are 5 minutes or more);
- a value you measure for an override block (section 2c) in a week W other than normal is divided by W's factor
  before you compare it or write it: `melee_observed` melee / `melee_x`; `ranged_observed` `damage` and
  `damage_player` / `spell_x` (`melee_x` for a type whose kb `ai` is `ranged`), its `shock` numbers / `spell_x`; a
  special's damage numbers (the keys in sim/scenario.py `SPECIAL_DAMAGE`: `damage`, `damage_pet`, `damage_player`,
  `damage_provoked`, `pet_damage`, `tick`, `tick_pet`, `tick_player`, `strike_*`, `collide_*`, `first_player`, nested
  ones too) / `special_x`; `gold_observed` / `gold_x`. The note says the week: "(nightly YYYY-MM-DD: n=..., tags ...,
  <week> week, as seen / <factor>)";
- dmg_scan's and the damage review's live numbers are as seen: compare them with a batch run with `--week <that
  week>`, never with the scenario file's numbers directly;
- every batch of section 3 runs with `--week <the stretches' week>` (none for `unknown` / `mixed`: skip those).

Name each dungeon's week in the report's "Dungeon time" lines.

## 2. Monster data

Per modeled scenario S with runner or manual stretches of Logan Wolf of 5 minutes or more of a known week (above):

a. Append those stretches' capture tags to `calibration.tags` in `harness/data/sim/S.json` (no duplicates, order
   kept) and each `challenger` / `sanctuary` tag to `calibration.weeks`, then run
   `python harness/sim/calibrate.py --scenario S` (it rewrites `S_observed.json` in normal-week numbers).
b. If the digest's `unknown_types` for S is non-empty: rerun `harness/sim/kb_scan.py` with the invocation recorded in
   `S_kb.json` `source`, plus `--observed harness/data/sim/S_observed.json --db "$UO_MAIN_DB"`, keeping every
   `--mechanic` the scenario's docs/SIM.md section lists. A type still missing from the wiki: add a kb row by hand in
   the format of the "by hand" rows the scenario's SIM.md section describes, citing the tag. Then add `spawns` entries
   for the `unspawned_types` from `S_observed.json` `creatures.<type>.first_seen.positions`, each with a `note` citing
   its tags.
c. The override blocks in `S.json` (`melee_observed`, `ranged_observed`, `aggro_observed`, `gold_observed`,
   `specials`): change a value only where the new evidence has n >= 10 and lies outside the current value's range.
   Sources:
   - `S_observed.json`;
   - `python harness/sim/cast_scan.py --scenario S --since $UO_NIGHTLY_SINCE_DAY --out logs/nightly/$UO_NIGHTLY_DAY/cast`,
     then the same with `--summary`;
   - `python harness/sim/dmg_scan.py --scenario S --window <start_local>/<end_local>`, one run per week, with one
     `--window` per stretch of that week (dmg_scan takes the flag repeatedly); divide its numbers by the week's factor
     (above).

   Each changed value gets a `note`: "(nightly YYYY-MM-DD: n=..., tags ...)".
d. If the day had runner stretches: `python harness/sim/bard_scan.py --db "$UO_MAIN_DB"` (refreshes
   `bard_observed.json`).
e. The type lists in `harness/aggro.py` (`NEVER_AGGRO`, `FLEE`, `SHY_EXTRA`, `SHOOTERS`, ...): change one only with
   capture evidence of that behaviour, cited in a comment.
f. Drift check: run the level batch (section 3's command) on the data before your change (run it before committing;
   `git stash` is not allowed) and after it, same seeds. If kills, damage on Logan or deaths an hour move away from
   live by more than live's 95 % interval and you can't explain why, revert that scenario's data change and list it
   under "Open".
g. `python harness/run_tests.py sim aggro threats crawl` until green, then commit.
h. The week factors, from S's `challenger` (or `sanctuary`) stretches of 5 minutes or more:
   `python harness/sim/calibrate.py --scenario S --raw --out logs/nightly/$UO_NIGHTLY_DAY/S_<week>_raw.json <those tags>`
   (`--raw`: the numbers as seen; the tags given replace `calibration.tags`; S.json is not touched), then per type
   killed in view `creatures.<type>.damage_taken_total_killed.median` over the kb's `hits`, and the corpse gold over
   the kb's `gold_value`, as docs/NOTES.md "Upscaled creatures" measures them. Report the median ratios and their type
   counts. Change `WEEKS` in harness/sim/scenario.py only with 10 types or more and a median outside +-10 % of the
   current factor, with the comment citing the dungeon, tags and n; update `test_week_status` in harness/test_sim.py
   to match, and rerun `calibrate.py --scenario S2` for every scenario S2 whose `calibration.weeks` has that week (their
   observed numbers were divided by the old factor), committing them with it.

## Day TODOs (docs/NIGHTLY_TODO.md)

The user and the day's sessions leave you questions there that the captures at hand couldn't settle. After section 2,
read the file's "Open" items. Take up each one whose **Where** names a scenario with runner or manual stretches in the
digest (`any` always):

- run its **Look** as written, over the tags it names and the window's;
- nothing new: leave the file alone;
- new evidence short of its **Decide** count: add one dated line under its "Evidence so far" (tags, counts) and
  commit (`nightly YYYY-MM-DD: TODO <id>: evidence`);
- the count met: make the change its **Decide** gives for that answer, with the test and docs it names, move the item
  under "Done" with the date, the answer and the counts, and commit. A change to code comes with section 4's test,
  batch and docs; a "report only" item is never acted on.

Never delete an item, reword its Question or Decide, or add one of your own: the gaps you leave go under the
report's "Open" as before. A Look that can't be run as written (a tool missing, a path wrong): say so in the report's
`TODOs` line and leave the item.

## 3. Simulator against live

Per (S, level, week) with runner stretches (the level: the stretch's `levels` key with the most seconds; "other" is
no level, skip it; the week: the stretches' `week`, see "The week's Challenger and Sanctuary dungeons"):

- Team: the visits' pet names, as `--team "Name1, Name2"`.
- Runner args: the hunt task's `args` from the digest's `tasks`, without `--pets --crawl --leave-recall
  --enter-recall --enter-rune --enter-via --fight-via --leave-gate --leave-via --gate-dest --timeout --char` and their
  values (run.py sets them from the scenario), and without the zone flags the runner dropped on 2026-12-14
  (`--crawl-learn-s --crawl-dry-s --crawl-max-dmg --crawl-depth-risk --crawl-band --crawl-deep-x --crawl-zones` and
  their values: a task from before it still carries `--crawl-learn-s 180`); keep the rest.
- The batch:
  `python harness/sim/run.py --scenario S --level L --week W --runs 96 --seed 17 --prior "$UO_MAIN_DB" --team "<team>" --json -- <kept args> > logs/nightly/$UO_NIGHTLY_DAY/S_L_W.jsonl`
- Then (`--shares`: the per-source shares of the damage on Logan, which the orchestrator's gate reads):
  `python harness/sim/parity.py logs/nightly/$UO_NIGHTLY_DAY/S_L_W.jsonl --scenario S --level L --db "$UO_MAIN_DB" --since $UO_NIGHTLY_SINCE --until $UO_NIGHTLY_UNTIL --team "<team>" --shares "$UO_NIGHTLY_OUT/shares_S_L_W.json"`
  Each source with 5 % or more of the damage on Logan on either side whose simulated share is off live's by more than
  1.5 x (or on one side only) is a key `S L: share <source>` your Mechanics section must answer. Rerun with the same
  `--shares` path after a fix: the gate reads the last one.
- **Like with like.** When the live window predates a runner commit that touches a mechanic in the batch (its rule
  for that monster or kind: `git log --since <the window's start> -- harness/tamer.py harness/loop_hunt.py
  harness/crawl.py harness/aggro.py` and read each), the live numbers are the old runner's and the batch's the new:
  run the batch a second time with that commit's rules switched off by `--set` (its switch, or its table entries
  without the monster: docs/SIM.md "Cavernam: the crag daemon's first wave and the live lag" shows one) and
  `--shares "$UO_NIGHTLY_OUT/old_shares_S_L_W.json"` (the gate reads only `shares_*`), and report both: the old one
  says whether the simulator reproduces live, the new one what the runner does now. A share gap the old batch closes
  is a verdict line (`unavoidable: live ran before <sha>; with its rules off the sim has <x> to live's <y>`), not a gap.
- And:
  `python harness/sim/dmg_scan.py --scenario S --window <start_local>/<end_local> --sim logs/nightly/$UO_NIGHTLY_DAY/S_L_W.jsonl`,
  one `--window` per stretch of that level and week.

parity.py takes every live visit in S's boxes and the window, of any week: when the day had S in two weeks, narrow
`--since` / `--until` to the stretches of the batch's week.

A gap is a rate parity marks `<<` or `>>`, or an attacker in live damage the simulator lacks. For manual stretches,
dmg_scan's live side against a batch on that level is the comparison.

**The damage review**, per runner stretch (and per manual one, where it shows what the user stepped out of):
`python harness/damage_review.py --window <start_local>/<end_local> --json logs/nightly/$UO_NIGHTLY_DAY/review_<n>.json`
(docs/HUNT_LOOP.md "The damage review"): every number on Logan with what was on screen before it, ranked by
signature. A row flagged `telegraphed`, `new` or `beyond radius` at 100 an hour or more in a runner stretch is a gap:
the runner stood in something a player would have left. Read its dump (the timeline and the runner's log lines) before
deciding what it is; the flags are where to look, not the finding. The orchestrator's own list of them is
`$UO_NIGHTLY_MECHANICS` (its keys are what section 5's Mechanics lines answer).

**A flagged row is closed only by a test that reproduces its worst live moment (positions and lag from the dump) and
passes; a commit that names the mechanic is not a close.** A commit from before the window, or one since that names
the mechanic, closes nothing by itself: replay the row's moments (the dump's tiles of Logan, the pets and the monster
at the cue) against today's runner, and run the lag batch below. The simulator's runner answers a cue at once; live it
answers 0.05-1.94 s late (docs/SIM.md "Cavernam: the crag daemon's first wave and the live lag"), so a fix that works
only without the lag is no fix. **The lag batch** (no `--jobs`: run.py's batch_guard waits for the batches before it
and its lag governor sets the workers; never `--force-parallel` for it, never two at once):

```
LAG="(0.05,0.09,0.19,0.33,0.37,0.45,0.73,0.81,0.86,0.98,1.09,1.14,1.2,1.26,1.31,1.34,1.37,1.37,1.37,1.41,1.47,1.52,1.56,1.61,1.62,1.62,1.74,1.76,1.78,1.91,1.93,1.94)"
EMO="(0.45,0.47,0.48,0.5,0.6,0.62,0.64,0.66,0.72,0.82)"
python harness/sim/run.py --scenario S --level L --week W --runs 96 --seed 17 --prior "$UO_MAIN_DB" --team "<team>" --json --set "sim.link.ANIM_LAG_S=$LAG" --set "sim.link.WAR_LAG_S=$LAG" --set "sim.link.EMOTE_LAG_S=$EMO" -- <kept args> > logs/nightly/$UO_NIGHTLY_DAY/S_L_W_lag.jsonl
```

The mechanic's damage on Logan an hour under lag: its `player_damage_kind` entries (`"<kind>: <monster>"`, e.g.
`"spray: crag daemon"`) summed over the runs, over their `hunt_s` in hours:
`jq.exe -s '(map(.hunt_s)|add/3600) as $h | (map(.player_damage_kind["<kind>: <monster>"] // 0)|add)/$h' < logs/nightly/$UO_NIGHTLY_DAY/S_L_W_lag.jsonl`.
50 an hour or more is still a gap: the orchestrator refuses a "fixed by" line that says so.

**The day's run reviews**: `logs/reviews/<task_id>/review.md` and `findings.json` for every hunt task of the window
(harness/run_review.py: a coach's reading of each run against the playbook, written right after it). Each finding
not yet fixed (no commit since names it, the code it points at is unchanged) is a gap, with the weight the review
gave it. The same finding in several runs is one gap, heavier. Where the reviews and your own reading disagree, look
at the moment yourself (`python harness/play_review.py --task <id> --moment HH:MM:SS`).

For every live death in the digest: its cause from dmg_scan over the 15 s before it, and for runner stretches from
the task log (`logs/tasks/<task_id>.log`). Is the mechanic in the simulator?

## 4. Fixes

Order the gaps: deaths first, then the run reviews' findings and the damage review's flagged rows by their weight an
hour, then the other damage on Logan, then kills and gold. A mechanic's fix is the mechanic measured over every
capture that has it (its cue, the time to the number, who is hit by distance), put into the scenario with those
numbers, and the runner's rule that keeps Logan out of it or steps him out on the cue. Each fix comes with:
- the change (`harness/sim/*.py`, scenario data, or runner code);
- a test in the matching `harness/test_*.py` (`test_sim.py` for the simulator; `test_loop_hunt.py`, `test_crawl.py`,
  ... for the runner) that fails before the fix and passes after;
- a rerun of the batch showing the effect;
- a docs/SIM.md section `### <Dungeon>: <title> (nightly YYYY-MM-DD)` with live and simulated numbers, or a
  docs/NOTES.md entry for a runner finding.

Runner code: for a bug a log or capture line of the day shows (cite it), a run review's finding, or play the day
shows breaking a playbook principle (name it: P-number; the user 2026-12-15: "a principle justifies a change"). The
captures give the rule its numbers and the batch its proof. Never loosen a risk threshold
(`--crawl-max-*`, `--max-*`, hits floors) without parity evidence.

`python harness/run_tests.py <the touched test files' names>` must be green before each commit.

## 5. Report

Plain text, no Markdown tables, these sections in this order:

```
Nightly sim review YYYY-MM-DD (window <since> to <until>)
Dungeon time: one line per character/dungeon/level: minutes, manual/runner, week, deaths
Monster data: per scenario, what changed, old -> new, n
Simulator: each fix, one line, with its batch effect
Runner: each fix, or bugs seen and left
Parity: the key rates live (interval) against sim
Damage review: per runner dungeon, damage on Logan an hour, the telegraphed part, the flagged rows left
TODOs: each docs/NIGHTLY_TODO.md item taken up, one line: nothing new / evidence (counts) / closed (answer)
Mechanics: one line per required key, its verdict (below)
Open: gaps not fixed, captures wanted
```

**Mechanics** (the orchestrator enforces it): the required keys are every key of `$UO_NIGHTLY_MECHANICS`'s `rows` and
every `S L: share <source>` your `shares_*.json` files give (section 3). Each gets exactly one line
`- <key> => <verdict>`, the key copied exactly, the verdict one of:
- `fixed tonight <sha> <test file>`: a commit of tonight's branch and the test (a path on the branch, e.g.
  `harness/test_sim.py`) that reproduces the worst live moment and passes;
- `fixed by <sha>: replayed <n> moments, <k> now avoided; under lag <x>/h`: an earlier commit on the branch, the
  row's live moments replayed against today's runner (`<k>` of `<n>` no longer hit Logan), and `<x>` the mechanic's
  damage on Logan an hour in the lag batch, under 50;
- `unavoidable: <why>`: why no position or timing keeps Logan out of it (the reason, with its numbers);
- `open <todo id>: <why>`: not solved tonight, or a share the simulator still has wrong: what was measured, what is
  missing. `<todo id>` is an item under "Open" in docs/NIGHTLY_TODO.md on your branch: the one already on it, else add
  one (several shares of one level can go in one item). An honest `open` costs nothing: never word an unsolved key as
  one of the others. A flagged row that was `open` the night before comes first among tonight's gaps.
Your commits are merged when the report is there and no test check fails that passes on main, also in a file that fails
there already (each failed check is compared by name, a crash by its test; test_sim.py runs on past a crash); unsolved
keys don't hold them back. So every commit must be safe to go live by itself: a runner change whose batches don't meet AGENTS.md's rule
("Keeping a runner change") is committed switched off or not at all. A key with no line, two lines or anything else is
listed in the post, and the next night takes the same window again. Check before you end:
`python harness/nightly_review.py --check-mechanics "$UO_NIGHTLY_OUT"` (in the
worktree, after your last commit and the report; exit 0 when every key has its verdict).

The orchestrator appends the test, branch, open-TODO and transcript lines; don't write them.
