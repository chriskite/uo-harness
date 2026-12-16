---
name: mausoleum-shift
description: Run Logan Wolf's Mausoleum crawl shifts through a Seer (overseer) subagent per docs/OVERSEER.md, while this session watches and fixes every issue the Seer or the user reports. Takes the user's shift instructions, e.g. "only level 1" (`/skill:mausoleum-shift only level 1`), and turns them into the runner's command. Use when the user asks for Mausoleum runs, a Mausoleum shift, or to start the Seer for Logan Wolf.
---

# Mausoleum shift: the Seer plays, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's shift by
docs/OVERSEER.md §5 "Mausoleum crawl shifts": drop-off, loadout check, `ctl run hunt …`, `ctl wait`, run after run
until the user says stop. **You** (the main session) start it, watch it, and fix the code and docs behind every
issue it or the user reports. You never drive the game while it runs; it never edits code.

Read first: AGENTS.md (in context), docs/OVERSEER.md §5 "Mausoleum crawl shifts" and §6, docs/HUNT_LOOP.md "Pets",
"Recall in, recall out", "Crawl".

## 0. The user's instructions

The user may add instructions after the skill name (`/skill:mausoleum-shift only level 1` arrives as
`User: only level 1`), in the request, or later while the shift runs. They hold for the whole shift, through every
re-dispatch, until the user changes them. None: the §5 command verbatim (Maus 3). Map each one before dispatch:

1. **A level** ("only level 1", "first level", "Maus 1"): the level's command from docs/OVERSEER.md §5 "Another
   hunt level by the user's word"; "only" means every run of the shift on it. "Level 1" is the Mausoleum's first
   level unless the user names Tidal Tomb (then the `tidal-tomb-shift` skill).

   | The user says | Level | State |
   |---|---|---|
   | level 1, first level, Maus 1 | Maus 1 | Runnable, never run live. Simulator 3 of 3 runs home with no death. The gold gate's Totem row is [INFERENCE]: tell the user it is the runner's first live run there, then dispatch; watch the first leave. |
   | level 2, Maus 2 | Maus 2 | Runnable since 2026-12-05; two live runs that day, one dead to five reds in the west corridor. The whole floor, out by the easier of its own crimson gate (5371, 748) and Maus 3's on down through (5522, 637). "West complex" (the user's word): the same plus `--crawl-avoid 5476 600 5550 730` (§5's Maus 2 entry; live 4 visits, ~121 kills, no death; simulator ~73k gp a game hour against Maus 3's ~136k). |
   | level 3, Maus 3, nothing | Maus 3 | The §5 command. |
   | Maus 4 | none | Not in the runner (no route or gate known). Tell the user. |

2. **A runner setting** ("no songs", "stop after 50 kills", "don't provoke", "never pull X"): the flag from `python
   harness/loop_hunt.py --help` added to the level's command (`--no-songs`, `--kills 50`, `--no-provoke`,
   `--never-aggro "<type>"`, `--xp-farm` for "XP farm mode", `--until-amulet` for "until the (winter) amulet drops":
   the run ends at home on it and the shift with it, and the Mausoleum is done for the event: no further Maus shift,
   not even XP farming, without the user's new word (one amulet per dungeon; docs/OVERSEER.md §5). The runner refuses
   the flag with "mausoleum winter amulet" already held). The flags the §5 command already has stay.
3. **A shift rule** ("three runs", "stop at 23:00", "home by midnight"): Seer procedure, written into the dispatch
   (no new run after the Nth; `ctl stop --after-trip` at the time). Pets are the user's to bring: the runner claims
   the tamed pets beside Logan at the start.
4. **Nothing maps** (no flag, no procedure, or a level marked not runnable): tell the user before dispatch that it
   needs runner work (section 4), and ask whether to start without it.

When you dispatch, tell the user the plan in one line: the level, the added flags, the shift rules.

## 1. Before dispatch

1. Stack up and current: `python harness/stack.py status`. An `external … not ours` service is still old code
   (NOTES "Stack supervisor"); tell the user rather than restarting it.
2. `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then with `jq.exe … < /tmp/s.json`: `ok`, `pos`, `facet`,
   `hits`, `gate`, `tasks`, `open_junctures`, `corpse_run` (`open`: the first run is the dying dungeon's, its corpse run, before the shift: docs/OVERSEER.md §5 step 7), `overseer_heartbeat`, Logan's pets in `mobiles` within 3 tiles
   (whichever the user brought; usually GraveRobber `0x000DDEFE` and AlaFlambe `0x0026EF56`), `gumps_open`.
3. **One Seer per character.** `read history://`: a `SeerLoganWolf*` agent `running` (or a heartbeat under 90 s
   old from another session) already owns Logan; message it (`write agent://<id>`) instead of starting another.
   A parked one may be revived the same way when its context is still small; otherwise dispatch fresh.
4. Anything off (dead, pets missing, gate paused, a task running): tell the user and dispatch only once they say
   how to proceed. Alive inside the dungeon with no run: the Seer's first act is the go-home run (§5 step 7) with
   the command of the level he stands on (§5 "Another hunt level": the levels' boxes) plus `--go-home`; say so in
   the dispatch. §5 step 1: start at home in Logan Wolf's house (the "Logan's House" landing).

## 2. Dispatch

One `task` call; `agent: "overseer"` goes **on the `tasks[]` item** (a top-level `agent` is ignored: OVERSEER.md
§6). Name `SeerLoganWolf`, with a number when `history://` lists that name from an earlier session (omp refuses
the repeat: "already owned by another session generation", 2026-10-22). Don't set `isolated`: ctl must run the
main checkout's code against the main store (§5 step 0).

`context`: the goal and the reporting contract below. `task`:

```
Act as the Seer for Logan Wolf: follow docs/OVERSEER.md §5. Goal: Mausoleum crawl shifts (§5 'Mausoleum crawl
shifts') until the user says stop.
State at dispatch (checked by the parent, <HH:MM>): <hits, pos, facet, at home or where, pets and their hits,
gold, gate, tasks, open junctures>.
Runner changes since the last shift (commits <shas>): <what each changes and the log lines it writes>.
Shift instructions from the user, verbatim: <"…", or "none">.
Command for every run, a restart inside and the go-home run (§5 'Another hunt level by the user's word'): <the
full ctl run hunt command, or "§5 verbatim">.
<Shift rules from the instructions (run count, stop time), and any other change to §5's procedure the user asked
for, else "§5 procedure verbatim".>
Reporting contract (the parent session fixes code; you never do):
- Report every issue to the parent at once with `write agent://Main`: a runner error or traceback, a run that
  did something §5 or the user's play rules say it must not, a stuck or confused run, a death, pet_down,
  pet_left_behind, a refused or failing ctl/act, anything the user reports as a bug in viz or Telegram chat
  (quote it with its chat id). Include: time, task id, log path, the exact log lines, Logan's pos/hits/pets,
  where he is now and what you did.
- Then keep the shift: get Logan safe by §5 (steps 7 and 8: `ctl stop --after-trip` unless it's an emergency),
  start no new hunt while the issue is open, and keep `ctl wait` going. A parent message wakes you; it says
  when the fix is in and what changed, and whether to resume.
- §5 step 7: an erroneous stop (task_failed) with Logan alive in the dungeon: get him home at once (the
  runner's own escape, else the go-home run: the command above, of the level he stands on, plus `--go-home`); never leave him standing
  there waiting for an answer (user 2026-10-24). Deaths and pets lost go to the user too (`ctl say "@user …"`);
  start nothing until they answer, except the corpse run: after a ghost run home the dying dungeon's run starts at once, whatever the run count or stop time (§5 step 7, user 2026-12-15).
- Yield your final report (what .omp/agents/overseer.md asks for) only when the shift ends.
```

## 3. Watch

Call `wait`. It returns on a message from the Seer, its end, the user, or a 30-minute cap.

- **Every return**, a read-only glance: `ctl --char "Logan Wolf" status` (hits, pos, `intent`, `tasks`,
  `overseer_heartbeat`), the tail of `logs/tasks/<task_id>.log`, `ctl chat --role overseer --after N` and
  `ctl junctures --after N` (keep N from the last glance). A Seer silent while a run is in trouble, a heartbeat
  older than 90 s, or a run idling ("Nothing to patrol to; waiting" outside the dungeon) is an issue too: message
  the Seer (`write agent://<id>`) or check `history://<id>` for what it is doing.
- **The run review, after every run** (docs/HUNT_LOOP.md "The run review"; docs/PLAYBOOK.md): a coach's reading of
  the run against the playbook lands in `logs/reviews/<task_id>/review.md` and the chat about 20 minutes after the
  run ends; the Seer forwards it (§5 step 6). Every finding is an issue to fix by section 4, now, with no death and
  no word from the user needed: a playbook principle is reason enough. To look yourself: `python
  harness/play_review.py --task <id> [--moment HH:MM:SS]`, `python harness/damage_review.py --task <id>`. The shift
  goes on while you fix it. Before a level's first run of the shift: `python harness/sim/ability_audit.py --scenario
  <scenario> --level <N>`; a row marked `unmodelled` or `no rule` is an issue too.
- **Never** `ctl wait` for Logan: it advances the Seer's shared cursors (`overseer_juncture_cursor`,
  `overseer_chat_cursor`) and the Seer misses those events. Never `ctl act`, `ctl run` or `ctl stop` while the
  Seer runs: have the Seer do it. Never fight by hand.
- The user may report to you here (steering) or to the Seer in viz/Telegram (it forwards). Treat both the same.
- **A new instruction mid-shift** (e.g. "only level 1 from now on"): map it as in section 0 and message the Seer
  the new command or rule. It takes effect at the next `ctl run`; a run in progress keeps its arguments. A level
  change the user wants now: the Seer's `ctl stop --after-trip` first, then the new command from home.
- The Seer yielded: read its report, fix what it lists (section 4), then dispatch a fresh Seer (section 2, with the
  shift's instructions and command) unless the user ended the shift. Long shifts outgrow a Seer's context (§7):
  re-dispatch when its transcript gets long, between runs.

## 4. Fix

User reports are ground truth; don't re-verify them in game.

1. **Safety first.** Logan in danger or a run doing harm: tell the Seer what to do (`stop --after-trip`, or plain
   `stop` only for a GM, a server restriction or a run already somewhere wrong; §5 step 8). Anything needing
   hands in the client (a ghost, fetching pets, a walk out the go-home run couldn't make) is the user's: ask
   them. Logan alive in the dungeon after an erroneous stop: have the Seer start the go-home run at once (§5
   step 7), don't wait for an answer.
2. **Find the cause from evidence:** the task log, the session capture (`logs/session_*.jsonl`, `jq.exe -c
   'select(…)'`), the store's events, the Seer's transcript (`history://<id>`). Write `[INFERENCE]` on anything
   unobserved.
3. **Reproduce offline, then fix** in the main checkout: the module's own `harness/test_*.py`, root
   `test_loop_hunt.py` for the hunt runner, and for fight, crawl, leave or pet behaviour the Mausoleum simulator
   (`python harness/sim/run.py …`, the live-fight replays `harness/sim/fight1949.py` and `fight1822.py` (copy one
   for a new incident), `python harness/test_sim.py`; docs/SIM.md). Batches as live plays use `--others --eerie
   --prior <the main store>`; `harness/sim/parity.py` sets them beside the live runs. Before/after numbers from the
   simulator are the proof the user asks for before trying again in game. Keep a
   failing-before/passing-after test where it catches a plausible regression. Large fixes may go to a `task`
   subagent, not isolated.
4. **Record and push** (Rule 0): the finding in docs/NOTES.md (the run's section), the runner rule in
   docs/HUNT_LOOP.md, a changed Seer procedure in docs/OVERSEER.md §5, the decision in docs/PLAN.md. Commit only
   the fix's files (the user's uncommitted work stays out), push, and see the push succeed.
5. **Make it live.** Runner code (loop_hunt, tamer, crawl, aggro, escape, moongate, agent_link, …) loads at
   `ctl run`: the next run has it; a run in progress keeps the old code. ctl.py loads per call. Proxy and
   world-model code (`harness/world/`, the proxy, the state port) needs a proxy restart: ask the user, with
   Logan at home in the house and no run (after it `status.mobiles` is empty until the pets show again). §5 or
   overseer.md changes reach a running Seer only by message.
6. **Brief the Seer** (`write agent://<id>`): the commit, what changed, the log lines it writes now, whether to
   resume. Tell the user in one or two lines: the issue, the cause, the fix, the commit.

## 5. Ending

The user says stop: tell the Seer to end the shift (it runs `ctl stop --after-trip` and waits for `task_done` at
home), wait for its report, and pass the user its summary plus every fix made this shift with its commit.
