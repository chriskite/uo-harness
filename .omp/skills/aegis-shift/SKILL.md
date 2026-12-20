---
name: aegis-shift
description: Run Logan Wolf's Aegis Keep crawl shifts (levels 1-4) through a Seer (overseer) subagent per docs/OVERSEER.md, while this session watches and fixes every issue the Seer or the user reports. Takes the user's shift instructions, e.g. "level 3" or "three runs" (`/skill:aegis-shift level 3`), and turns them into the runner's command. Use when the user asks for Aegis Keep (Aegis, AK) runs, an Aegis shift, or to start the Seer for Logan Wolf in Aegis Keep.
---

# Aegis Keep shift: the Seer plays, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's shift by
docs/OVERSEER.md §5 "Mausoleum crawl shifts" with its Aegis Keep command ("Another hunt level by the user's word",
"Aegis Keep"): drop-off, loadout check, `ctl run hunt …`, `ctl wait`, run after run until the user says stop.
**You** (the main session) start it, watch it, and fix the code and docs behind every issue it or the user reports.
You never drive the game while it runs; it never edits code.

Read first: AGENTS.md (in context), docs/OVERSEER.md §5 "Mausoleum crawl shifts" and §6, docs/HUNT_LOOP.md "Pets"
(its "Aegis Keep" paragraph), "In and out of a dungeon", "Crawl"; docs/NOTES.md "Aegis Keep: levels 1-4 by hand
(2026-12-18/19)"; docs/SIM.md "Aegis Keep".

**The runner has never run Aegis Keep live.** Everything here is from the user's four hand trips of 2026-12-18/19
(captures 20261218_190918, 20261219_115610) and the simulator built from them. The user hunted **level 4** (43 minutes,
one death: a decaying dragon's two Flesheater bleeds with Logan 3 off it) and walked levels 1-3 on the way down (1.5,
2.3 and 6.3 minutes). Levels 1-3's spawns are what those walks saw. The level numbers are ours: the four floors in the
order walked (the server names none).

## 0. The user's instructions

The user may add instructions after the skill name (`/skill:aegis-shift level 3` arrives as `User: level 3`), in the
request, or later while the shift runs. They hold for the whole shift, through every re-dispatch, until the user
changes them. Map each one before dispatch:

1. **A level.** The common part of every command: `ctl run hunt --pets --crawl --heal-in-place --vet-range 5
   --leave-recall 0x444AB1F3 --enter-recall 0x444AB1F3 --enter-rune "Aegis Keep" --gate-dest Totem`, plus:

   | The user says | Level | Its arguments | Simulator (the widows, 32 runs of 30 game minutes from home, seed 17; docs/SIM.md "Aegis Keep" "Runs for a shift") |
   |---|---|---|---|
   | level 1 | 1 | `--leave-gate 5954 84 --leave-gate 5987 84` | 0 of 32 runs with a Logan death, 56 an hour on him, ~39k gold banked an hour |
   | level 2 | 2 | `--enter-via 5989 163 --leave-gate 5912 273` | 0 of 32, 1,276 an hour on him (the twilight guardians' spells), ~74k an hour |
   | level 3 | 3 | `--enter-via 5989 163 --enter-via 5874 246 --fight-via 5874 246 --leave-gate 5957 249` | 0 of 32, 155 an hour on him, ~133k value banked an hour (level 2's leg fought through since the 2026-12-19 17:53 death: docs/SIM.md "Aegis Keep: the stair to level 3") |
   | level 4, where I hunted | 4 | `--enter-via 5989 163 --enter-via 5874 246 --fight-via 5874 246 --enter-via 6051 376 --leave-via 5962 363 --leave-gate 5957 249` | **7 of 32** runs with a Logan death (the curdler's scream and the aegis bloodrider's charge once the pets are down), 1,520 an hour on him, ~154k value banked an hour; the simulator fights twice the live fights an hour there (live: one death in 43 minutes by hand). Current numbers: docs/SIM.md "Aegis Keep" "Runs for a shift" and "The stair to level 3". |

   **No instruction**: level 3, the deepest level whose simulator runs had no death, and tell the user in the
   dispatch line that level 4 is theirs to ask for ("level 4") and what the simulator says about it. **Level 4 by the
   user's word**: dispatch (their asking is their go: user 2026-12-17, "Me asking for it is the 'go'"), and tell them in
   one message, before the first run, the simulator's count of runs with a death there, that the runner never ran it
   live, and that its first runs are watched closely. The boss room (x 5841-5906, y 404-448) has no command: refused.
2. **A runner setting** ("no songs", "stop after 50 kills", "never pull the curdlers"): the flag from `python
   harness/loop_hunt.py --help` added to the command (`--no-songs`, `--kills 50`, `--never-aggro "blood curdler"`, a
   room to keep out of as `--crawl-avoid X0 Y0 X1 Y1`). The flags the command already has stay.
3. **A shift rule** ("three runs", "stop at 23:00"): Seer procedure, written into the dispatch (no new run after the
   Nth; `ctl stop --after-trip` at the time). Pets are the user's to bring: the runner claims the tamed pets beside
   Logan at the start (the widows FlUOrencePugh `0x0036D440` and ScarletUOhansson `0x00233E0B` on 2026-12-19).
4. **Nothing maps**: tell the user before dispatch that it needs runner work (section 4), and ask whether to start
   without it.

When you dispatch, tell the user the plan in one line: the level, the added flags, the shift rules.

## 1. Before dispatch

1. Stack up and current: `python harness/stack.py status`. An `external … not ours` service is still old code
   (NOTES "Stack supervisor"); tell the user rather than restarting it.
2. `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then with `jq.exe … < /tmp/s.json`: `ok`, `pos`, `facet`,
   `hits`, `gate`, `tasks`, `open_junctures`, `corpse_run` (`open`: the first run is the dying dungeon's corpse run,
   before the shift: docs/OVERSEER.md §5 step 7), `overseer_heartbeat`, Logan's pets in `mobiles` within 3 tiles,
   `gumps_open`.
3. **The rune.** The way in is Logan's rune tome `0x444AB1F3`'s "Aegis Keep" row (button 118, it lands inside level 1
   at (5952, 84) beside the golden moongate (5954, 84)); the way home its default row. At home with no task running:
   `./ctl.cmd --char "Logan Wolf" act recall 0x444AB1F3 --check` must list a rune named "Aegis Keep" and charges for
   the shift (two a run: in and home). No such row: tell the user (adding it is theirs).
4. **One Seer per character.** `read history://`: a `SeerLoganWolf*` agent `running` (or a heartbeat under 90 s
   old from another session) already owns Logan; message it (`write agent://<id>`) instead of starting another.
5. Anything off (dead, pets missing, gate paused, a task running): tell the user and dispatch only once they say how
   to proceed. Alive inside Aegis Keep with no run: the Seer's first act is the go-home run (§5 step 7) with the
   command of the level he is on plus `--go-home` (the level boxes are in §5's list); in the boss room: tell the user.

## 2. Dispatch

One `task` call; `agent: "overseer"` goes **on the `tasks[]` item** (a top-level `agent` is ignored: OVERSEER.md
§6). Name `SeerLoganWolf`, with a number when `history://` lists that name from an earlier session. Don't set
`isolated`: ctl must run the main checkout's code against the main store (§5 step 0).

`context`: the goal and the reporting contract below. `task`:

```
Act as the Seer for Logan Wolf: follow docs/OVERSEER.md §5. Goal: Aegis Keep crawl shifts (§5 'Mausoleum crawl
shifts' with its Aegis Keep command: 'Another hunt level by the user's word', 'Aegis Keep') until the user says stop.
State at dispatch (checked by the parent, <HH:MM>): <hits, pos, facet, at home or where, pets and their hits, gold,
gate, tasks, open junctures; the tome's "Aegis Keep" row and its charges>.
Runner changes since the last shift (commits <shas>): <what each changes and the log lines it writes>.
Shift instructions from the user, verbatim: <"…", or "none">.
Command for every run, a restart inside and the go-home run: <the full ctl run hunt command of the level>.
<Shift rules from the instructions (run count, stop time), the user's go with its time, and any other change to §5's
procedure the user asked for, else "§5 procedure verbatim".>
The runner has never run Aegis Keep live: report the first run's walk in (the recall, each teleporter down), its
first fights and its first leave to the parent as they happen, issue or not.
Reporting contract (the parent session fixes code; you never do):
- Report every issue to the parent at once with `write agent://Main`: a runner error or traceback, a run that did
  something §5 or the user's play rules say it must not, a stuck or confused run, Logan on another level than the
  shift's or in the boss room, a death, pet_down, pet_left_behind, a refused or failing ctl/act, "A strange sensation
  causes you to bleed!" to Logan (a decaying dragon's Flesheater with him within 3 of it), anything the user reports
  as a bug in viz or Telegram chat (quote it with its chat id). Include: time, task id, log path, the exact log lines,
  Logan's pos/hits/pets, where he is now and what you did.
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
  junctures --after N`. A Seer silent while a run is in trouble, a heartbeat older than 90 s, a run idling, or Logan off
  the shift's level is an issue too: message the Seer (`write agent://<id>`) or check `history://<id>`.
- **What Aegis Keep does that the other dungeons don't** (docs/NOTES.md "Aegis Keep: levels 1-4 by hand"; expected,
  not new bugs):
  - "recalled to Aegis Keep at (5952, 84)": the rune lands inside level 1; "teleported: stepping onto (5989, 163) put
    us at (5884, 339, 17)", "(5874, 246) … (5976, 337, 17)", "(6051, 376) … (5961, 442, 21)" are the way down, and
    "(5962, 363) … (6056, 302, -28)" level 4's way out to level 3's crimson gate (5957, 249);
  - levels 3 and 4: "to the teleporter at 5874,246: fought through", then the hunt's fight lines across level 2 for a
    few minutes: its leg is fought, not walked (`--fight-via 5874 246`, since the 2026-12-19 17:53 death, docs/NOTES.md
    "Aegis Keep: dead dashing for the level 3 teleporter"). "attacked N steps from it; through it now" on that leg is an
    issue; "Their chaotic swing pierces your armor and causes you to bleed!" is a chaos warrior's hit on Logan (a bleed
    stack and 15 off his armor each, 30 s), three in a fight an issue;
  - '*bloodcurdle*' over a blood curdler and 42-51 on Logan within 12 of it, every 7.6 s while it lives: its scream,
    taken (the clock rule `tamer.CLOCK_AREA` is off: it didn't help in the simulator, docs/SIM.md "Aegis Keep: the
    curdler's clock"). A third of his damage by hand; Logan below half under a curdler's screams with the pets not on
    it is an issue;
  - a decaying dragon is an area hitter kept 4 off (its Flesheater's 3): "A strange sensation causes you to bleed!" to
    Logan is an issue (what killed him by hand); two at once is an emergency (§5 step 8: one stack is ~5 x 29, two
    outrun the potions);
  - the rage daemon's '*rage grows*' bleeds what stands within 3 of it and kills pets fast (both widows in 15 s by
    hand): a pet's death is no issue by itself (the vet supplies raise them; user 2026-12-16), `pet_down` and
    `pet_left_behind` are;
  - '*lights fuse*' over an aegis deep miner is a bomb onto a pet's tile (2.5 s later, 3 round it); '*charges*' over
    an aegis bloodrider a jump onto its target; '*dismounted*' puts a blood courser beside it;
  - the blood creatures' '*blood frenzy*', '*blood rage*', '*blood potency*', '*blood healing*', '*blood expertise*'
    and the aegis knight's emotes are state emotes (no hit); a sinewseeker vanishes and comes back with a heavy swing
    and a bleed;
  - level 2's mud ("Your feet sink in mud!" on x 5891-5897, y 300-313, held ~1 s a time): the runner doesn't read it
    yet (NIGHTLY_TODO `aegis-mud`); held again and again there is an issue.
  - Other players crowd every level (Aegis Keep is a Sanctuary area, know #2723): kills lost to their loot rights and
    fights shared with them are expected.
- **The run review, after every run** (docs/HUNT_LOOP.md "The run review"; docs/PLAYBOOK.md): every finding is an
  issue to fix by section 4, now. Before the first run of the shift: `python harness/sim/ability_audit.py --scenario
  aegis --level <N>`; a row marked `unmodelled` or `no rule` is an issue too (the blood buffs' rows are state emotes:
  docs/SIM.md "Aegis Keep" says which are left unmodelled on purpose).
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
   for the hunt runner, and for fight, crawl, leave or pet behaviour the Aegis Keep simulator (docs/SIM.md "Running"
   and "Aegis Keep"): `python harness/sim/run.py --scenario aegis --level <N> --runs 32 --seed 17 --json -- --vet-range
   5` (no `--jobs`: AGENTS.md). The same seeds before and after a change are the comparison; `python
   harness/sim/dmg_scan.py --scenario aegis --level <N> --sim <batch.jsonl>` gives the simulator's damage on Logan by
   attacker, and with `--tags` the live side. `python harness/test_sim.py` has its tests (`test_aegis_*`). The scenario
   is two days deep: each live run is new evidence. Add its capture to `calibration.tags` in
   `harness/data/sim/aegis.json`, rerun `python harness/sim/calibrate.py --scenario aegis`, and check new first
   sightings against `spawns` (a `kb_scan` rerun drops the hand-made "corpus parts" row of `aegis_kb.json`: put it
   back). Keep a failing-before/passing-after test where it catches a plausible regression.
4. **Record and push** (Rule 0): the finding in docs/NOTES.md (an "Aegis Keep: …" section for the run), the runner
   rule in docs/HUNT_LOOP.md, a changed Seer procedure in docs/OVERSEER.md §5, the decision in docs/PLAN.md, the
   simulator's numbers in docs/SIM.md "Aegis Keep", a mechanic in the store (`ctl know add … --entity`). Commit only
   the fix's files, push, and see the push succeed.
5. **Make it live.** Runner code loads at `ctl run`: the next run has it. Proxy and world-model code needs a proxy
   restart: ask the user. §5 or overseer.md changes reach a running Seer only by message.
6. **Brief the Seer** (`write agent://<id>`): the commit, what changed, the log lines it writes now, whether to
   resume. Tell the user in one or two lines: the issue, the cause, the fix, the commit.

## 5. Ending

The user says stop: tell the Seer to end the shift (it runs `ctl stop --after-trip` and waits for `task_done` at
home), wait for its report, and pass the user its summary plus every fix made this shift with its commit.
