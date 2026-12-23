---
name: time-shift
description: Run Logan Wolf's Time Dungeon crawl shifts through a Seer (overseer) subagent per docs/OVERSEER.md, while this session watches and fixes every issue the Seer or the user reports. Takes the user's shift instructions, e.g. "three runs" (`/skill:time-shift three runs`), and turns them into the runner's command. Use when the user asks for Time Dungeon (Time) runs, a Time shift, or to start the Seer for Logan Wolf in Time Dungeon.
---

# Time Dungeon shift: the Seer plays, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's shift by
docs/OVERSEER.md §5 "Mausoleum crawl shifts" with its Time Dungeon command ("Another hunt level by the user's word",
"Time Dungeon"): drop-off, loadout check, `ctl run hunt …`, `ctl wait`, run after run until the user says stop.
**You** (the main session) start it, watch it, and fix the code and docs behind every issue it or the user reports.
You never drive the game while it runs; it never edits code.

Read first: AGENTS.md (in context), docs/OVERSEER.md §5 "Mausoleum crawl shifts" and §6, docs/HUNT_LOOP.md "Pets",
"In and out of a dungeon", "Crawl"; docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)"; docs/SIM.md "Time
Dungeon".

**The runner has never run Time Dungeon live.** Everything here is from the user's seven hand trips of 2026-12-17
(capture 20261217_130323) and the simulator built from them. Only level 1's **east part** is built, the corridors the
user hunted (the runner's `--crawl-box`es): greater headless, greater earth and air elementals, greater corpsers,
apostate soldiers and scouts. Its **west part** (the undead; a crypt wraith's gravephase killed Logan there at
21:11:09) and everything past level 1 are not crawled. By hand the pets died 8 times in 57 minutes there and Logan
took 1,611 an hour, half of it the earth elementals' ground slams. Since 2026-12-23 the runner never pulls a greater
earth elemental (`aggro.NEVER_AGGRO`, playbook P25: its sight is no-go, one that wakes on us is still fought; docs/SIM.md
"Time Dungeon: the earth elementals never pulled (nightly 2026-12-23)"). Watch the first runs closely.

## 0. The user's instructions

The user may add instructions after the skill name (`/skill:time-shift three runs` arrives as `User: three runs`), in
the request, or later while the shift runs. They hold for the whole shift, through every re-dispatch, until the user
changes them. None: level 1's east part (below). Map each one before dispatch:

1. **A level or part.** Only one is built:

   | The user says | Part | Command | State (simulator, AlaFlambe and Bussin, 48 runs of 30 game minutes from home; never run live) |
   |---|---|---|---|
   | nothing, level 1, the east, where I hunted | Time 1 east | the command below | See docs/SIM.md "Time Dungeon" "Runs for a shift" for the current numbers: runs with a Logan death, pet deaths an hour, gold banked an hour. **One live run** (2026-12-18, 3 kills; its slam fix: commit 4ed0c1d). |
   | the west part, the undead, the crypt wraiths | none | none | **Refused**: 4 minutes by hand, a death to a crypt wraith; its creatures are in the simulator, the crawl keeps out. Needs runner work (section 4) and the user's word. |
   | level 2+, the Last Colony | none | none | **Refused**: never visited. A hand visit first. |

   The command: `ctl run hunt --pets --crawl --heal-in-place --vet-range 5 --leave-recall 0x444AB1F3 --enter-recall
   0x409678B1 --enter-rune "Time Dungeon" --gate-dest Totem --enter-via 3523 1914 --leave-gate 7354 1212 --leave-gate
   7338 1220 --crawl-box 7334 1196 7442 1224 --crawl-box 7334 1162 7363 1203 --crawl-box 7381 1174 7396 1203
   --crawl-box 7334 1222 7404 1259`. Two gates (since 2026-12-18, b2a2376): (7354, 1212), 99 route steps from the
   arrival, its platform reached from the north-east only past the junction's earth elemental, and the arrival tile's
   own (7338, 1220). The runner prices each by the idle monsters on its route and turns to the other on the way out
   when one comes into view (docs/HUNT_LOOP.md "Several gates"; simulator, seeds 17 and 117: runs with a Logan death
   33 to 32 of 96, value 118,640 to 125,349 an hour, the walk out 234 to 52 s median).

   **The first live shift:** before the first run ever, tell the user in one message what the table says (never run
   live; the simulator's runs with a death; the earth elementals' slams; the runebook's charges) in the dispatch line,
   and dispatch: the user's asking for it is their go (user 2026-12-17: "don't ask for my go again in the future. Me
   asking for it is the 'go'").
2. **A runner setting** ("no songs", "stop after 50 kills", "never pull the headless"): the flag from `python
   harness/loop_hunt.py --help` added to the command (`--no-songs`, `--kills 50`, `--never-aggro "greater headless"
   --never-aggro "greater earth elemental"` (a `--never-aggro` given replaces the default list, so name the earth
   elemental too), a room to keep out of as `--crawl-avoid X0 Y0 X1 Y1`). The flags the command already has stay.
3. **A shift rule** ("three runs", "stop at 23:00"): Seer procedure, written into the dispatch (no new run after the
   Nth; `ctl stop --after-trip` at the time). Pets are the user's to bring: the runner claims the tamed pets beside
   Logan at the start.
4. **Nothing maps** (no flag, no procedure, a part the table doesn't have): tell the user before dispatch that it
   needs runner work (section 4), and ask whether to start without it.

When you dispatch, tell the user the plan in one line: the part, the added flags, the shift rules.

## 1. Before dispatch

1. Stack up and current: `python harness/stack.py status`. An `external … not ours` service is still old code
   (NOTES "Stack supervisor"); tell the user rather than restarting it.
2. `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then with `jq.exe … < /tmp/s.json`: `ok`, `pos`, `facet`,
   `hits`, `gate`, `tasks`, `open_junctures`, `corpse_run` (`open`: the first run is the dying dungeon's corpse run,
   before the shift: docs/OVERSEER.md §5 step 7), `overseer_heartbeat`, Logan's pets in `mobiles` within 3 tiles
   (AlaFlambe `0x0026EF56` and Bussin `0x000EA04F` on 2026-12-17), `gumps_open`.
3. **The rune and its charges.** The way in is the **runebook** `0x409678B1`'s "Time Dungeon" rune (Logan's rune tome
   `0x444AB1F3` has no such row); it lands **outside** at (3523, 1915), a step S of the entrance. At home with no task
   running: `./ctl.cmd --char "Logan Wolf" act recall 0x409678B1 --check` must list a rune named "Time Dungeon" and
   charges for every run of the shift (one a run; it had 10 at 21:09 on 2026-12-17, before seven trips). The runner's
   `check_charges` refuses to go in without one ("recall charges" `low_supplies` juncture). Few charges, or no rune:
   tell the user (recharging the book, or a "Time Dungeon" row in the tome, is theirs) and start nothing past what
   the charges cover. The way home is the tome's default rune, as on every shift.
4. **One Seer per character.** `read history://`: a `SeerLoganWolf*` agent `running` (or a heartbeat under 90 s
   old from another session) already owns Logan; message it (`write agent://<id>`) instead of starting another.
5. Anything off (dead, pets missing, gate paused, a task running): tell the user and dispatch only once they say how
   to proceed. Alive inside Time Dungeon with no run: the Seer's first act is the go-home run (§5 step 7) with the
   command above plus `--go-home` (it walks to the golden gate at (7354, 1212) from anywhere on level 1, its west part
   included); off level 1's box (x 7221-7531, y 1061-1426): tell the user.

## 2. Dispatch

One `task` call; `agent: "overseer"` goes **on the `tasks[]` item** (a top-level `agent` is ignored: OVERSEER.md
§6). Name `SeerLoganWolf`, with a number when `history://` lists that name from an earlier session. Don't set
`isolated`: ctl must run the main checkout's code against the main store (§5 step 0).

`context`: the goal and the reporting contract below. `task`:

```
Act as the Seer for Logan Wolf: follow docs/OVERSEER.md §5. Goal: Time Dungeon crawl shifts (§5 'Mausoleum crawl
shifts' with its Time Dungeon command: 'Another hunt level by the user's word', 'Time Dungeon') until the user says
stop.
State at dispatch (checked by the parent, <HH:MM>): <hits, pos, facet, at home or where, pets and their hits, gold,
gate, tasks, open junctures; the runebook 0x409678B1's charges and its "Time Dungeon" rune>.
Runner changes since the last shift (commits <shas>): <what each changes and the log lines it writes>.
Shift instructions from the user, verbatim: <"…", or "none">.
Command for every run, a restart inside and the go-home run: <the full ctl run hunt command>.
<Shift rules from the instructions (run count, stop time), the user's go with its time, and any other change to §5's
procedure the user asked for, else "§5 procedure verbatim".>
The runner has never run Time Dungeon live: report the first run's walk in (the runebook's recall, the entrance
teleporter at (3523, 1914)), its first fights and its first leave to the parent as they happen, issue or not.
Reporting contract (the parent session fixes code; you never do):
- Report every issue to the parent at once with `write agent://Main`: a runner error or traceback, a run that did
  something §5 or the user's play rules say it must not, a stuck or confused run, Logan outside the crawl boxes or in
  level 1's west part (x < 7330), a death, pet_down, pet_left_behind, a refused or failing ctl/act, anything the user
  reports as a bug in viz or Telegram chat (quote it with its chat id). Include: time, task id, log path, the exact
  log lines, Logan's pos/hits/pets, where he is now and what you did.
- Then keep the shift: get Logan safe by §5 (steps 7 and 8: `ctl stop --after-trip` unless it's an emergency), start
  no new hunt while the issue is open, and keep `ctl wait` going. A parent message wakes you; it says when the fix is
  in and what changed, and whether to resume.
- §5 step 7: an erroneous stop (task_failed) with Logan alive in the dungeon: get him home at once (the runner's own
  escape, else the go-home run: the command above plus `--go-home`); never leave him standing there waiting for an
  answer (user 2026-10-24). Deaths and pets lost go to the user too (`ctl say "@user …"`); start nothing until they
  answer, except the corpse run: after a ghost run home the dying dungeon's run starts at once, whatever the run
  count or stop time (§5 step 7, user 2026-12-15).
- Yield your final report (what .omp/agents/overseer.md asks for) only when the shift ends.
```

## 3. Watch

Call `wait`. It returns on a message from the Seer, its end, the user, or a 30-minute cap.

- **Every return**, a read-only glance: `ctl --char "Logan Wolf" status` (hits, pos, `intent`, `tasks`,
  `overseer_heartbeat`), the tail of `logs/tasks/<task_id>.log`, `ctl chat --role overseer --after N` and `ctl
  junctures --after N`. A Seer silent while a run is in trouble, a heartbeat older than 90 s, a run idling, or Logan
  outside the crawl boxes is an issue too: message the Seer (`write agent://<id>`) or check `history://<id>`.
- **What Time Dungeon does that the other dungeons don't** (docs/NOTES.md "Time Dungeon: level 1 by hand"; expected,
  not new bugs):
  - the runebook's recall lands outside at (3523, 1915); "teleported: stepping onto (3523, 1914) put us at (7338,
    1220, -55)" is the way in; the arrival tile has a golden moongate on it, and "closing gump 0xE0E675B8 from the
    moongate at (7338, 1220) (passing through)" stepping back over it is the Mover's own;
  - "crawl: keeping out of 0 box(es) and outside 4 crawl box(es), N floor tiles": the crawl's bounds, the part the
    user played; a monster outside them is fought only when it comes;
  - **knockbacks**: '*slams the ground*' over a greater headless (its 4-tile cone, 4 tiles of push and a hold),
    '*raises fists for a ground slam*' over a greater earth elemental (11 tiles, 2 of push), a greater air elemental's
    gust (3 tiles of it, 3 of push). "*The ground slam knocks you back!*", "*you are knocked off your feet!*" and "*The
    elemental buffets you with a gust of wind!*" to Logan and "knocked back from (x, y) to (x, y, z); not a
    teleporter" in the log are the runner reading it right. A log line "teleported: stepping onto (x, y) …" inside
    level 1 at any tile but (3523, 1914) is a knockback read as a teleporter: an issue, with the log lines;
  - "a greater headless's spray: stepping out of its cone …" / "greater earth elemental's spray: …": the cone rule
    (the earth elemental's only from its cue: its whole cone kept the pets out of the vet supplies' reach);
  - "a scout's spike trap at (x, y): kept off by the routes for 15 min": an apostate scout's '*sets spike traps*'
    markers read; "a scout's spike trap set off at (x, y): spent" when one went off on him anyway;
  - '*inhales toxic fumes!*' over a greater corpser and a poisoned pet: the vet cure answers it, no step;
  - '*potion stuck*' over a monster: another player's sticky explosion potion; '*Time distorts around you and you
    find yourself facing... yourself!*': harmless (n=1).
- **Watch for** the pets: they die often here (8 times an hour by hand; the runner raises them with the vet
  supplies). A pet's death is no issue by itself; `pet_down` and `pet_left_behind` are. Other players hunt the same
  corridors (28 seen in view on 2026-12-17): kills lost to their loot rights are expected.
- **The run review, after every run** (docs/HUNT_LOOP.md "The run review"; docs/PLAYBOOK.md): every finding is an
  issue to fix by section 4, now. Before the first run of the shift: `python harness/sim/ability_audit.py --scenario
  time --level 1`; a row marked `unmodelled` or `no rule` is an issue too.
- **Never** `ctl wait` for Logan, `ctl act`, `ctl run` or `ctl stop` while the Seer runs: have the Seer do it. Never
  fight by hand.
- The user may report to you here (steering) or to the Seer in viz/Telegram (it forwards). Treat both the same.
- **A new instruction mid-shift**: map it as in section 0 and message the Seer the new command or rule. It takes
  effect at the next `ctl run`.
- The Seer yielded: read its report, fix what it lists (section 4), then dispatch a fresh Seer (section 2) unless the
  user ended the shift. Re-dispatch when its transcript gets long, between runs.

## 4. Fix

User reports are ground truth; don't re-verify them in game.

1. **Safety first.** Logan in danger or a run doing harm: tell the Seer what to do (`stop --after-trip`, or plain
   `stop` only for a GM, a server restriction or a run already somewhere wrong; §5 step 8). Anything needing hands in
   the client (a ghost, fetching pets) is the user's: ask them.
2. **Find the cause from evidence:** the task log, the session capture (`logs/session_*.jsonl`), the store's events,
   the Seer's transcript (`history://<id>`). Write `[INFERENCE]` on anything unobserved.
3. **Reproduce offline, then fix** in the main checkout: the module's own `harness/test_*.py`, root `test_loop_hunt.py`
   for the hunt runner, and for fight, crawl, leave or pet behaviour the Time Dungeon simulator (docs/SIM.md "Running"
   and "Time Dungeon"), with the live team and store: `python harness/sim/run.py --scenario time --runs 48 --seed 17
   --team "AlaFlambe, Bussin" --prior <main checkout>/harness/data/harness.db --json -- --vet-range 5`. The
   same seeds before and after a change are the comparison; `python harness/sim/dmg_scan.py --scenario time --sim
   <batch.jsonl>` gives the simulator's damage on Logan by attacker, and with `--tags` and `--logs` the live side.
   `python harness/test_sim.py` has its tests (`test_time_*`). The scenario is one evening deep: each live run is new
   evidence. Add its capture to `calibration.tags` in `harness/data/sim/time.json`, rerun `python
   harness/sim/calibrate.py --scenario time`, and check new first sightings against `spawns` and the by-hand rows of
   `time_kb.json` (a `kb_scan` rerun drops them). Keep a failing-before/passing-after test where it catches a
   plausible regression.
4. **Record and push** (Rule 0): the finding in docs/NOTES.md (a "Time Dungeon: …" section for the run), the runner
   rule in docs/HUNT_LOOP.md, a changed Seer procedure in docs/OVERSEER.md §5, the decision in docs/PLAN.md, the
   simulator's numbers in docs/SIM.md "Time Dungeon". Commit only the fix's files, push, and see the push succeed.
5. **Make it live.** Runner code loads at `ctl run`: the next run has it. Proxy and world-model code needs a proxy
   restart: ask the user. §5 or overseer.md changes reach a running Seer only by message.
6. **Brief the Seer** (`write agent://<id>`): the commit, what changed, the log lines it writes now, whether to
   resume. Tell the user in one or two lines: the issue, the cause, the fix, the commit.

## 5. Ending

The user says stop: tell the Seer to end the shift (it runs `ctl stop --after-trip` and waits for `task_done` at
home), wait for its report, and pass the user its summary plus every fix made this shift with its commit.
