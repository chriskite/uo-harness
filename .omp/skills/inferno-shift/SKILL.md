---
name: inferno-shift
description: Run Logan Wolf's Inferno crawl shifts through a Seer (overseer) subagent per docs/OVERSEER.md, while this session watches and fixes every issue the Seer or the user reports. Takes the user's shift instructions, e.g. "only level 1" (`/skill:inferno-shift only level 1`), and turns them into the runner's command. Use when the user asks for Inferno (Inf, the volcano) runs, an Inferno shift, or to start the Seer for Logan Wolf in Inferno.
---

# Inferno shift: the Seer plays, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's shift by
docs/OVERSEER.md §5 "Mausoleum crawl shifts" with its Inferno commands ("Another hunt level by the user's word",
"Inferno"): drop-off, loadout check, `ctl run hunt …`, `ctl wait`, run after run until the user says stop.
**You** (the main session) start it, watch it, and fix the code and docs behind every issue it or the user reports.
You never drive the game while it runs; it never edits code.

Read first: AGENTS.md (in context), docs/OVERSEER.md §5 "Mausoleum crawl shifts" and §6, docs/HUNT_LOOP.md "Pets",
"In and out of a dungeon", "Crawl"; docs/NOTES.md "Inferno: …" sections; docs/SIM.md "Inferno".

**The runner has never run Inferno live.** Everything here is from the user's three hand trips of 2026-12-14 (the
dungeon was revamped; older captures are the old one) and the simulator built from them. Logan died twice on level 2
by hand that day: in a dead lava elemental's lava pool after a raw fire's fire rain (12:42:01), and to a bonfire
wisp's spells running past it with the pets on follow (23:19:31). His pets died nine times, seven of them on level 3.
Other players hunt every level (13-21 seen inside on each trip); no red attacked him. Watch the first runs closely.

## 0. The user's instructions

The user may add instructions after the skill name (`/skill:inferno-shift only level 1` arrives as `User: only level
1`), in the request, or later while the shift runs. They hold for the whole shift, through every re-dispatch, until
the user changes them. None: level 2 (below). Map each one before dispatch:

1. **A level** ("only level 1", "Inferno 3", "the entrance level"): the level's command from docs/OVERSEER.md §5
   "Another hunt level by the user's word" ("Inferno"); "only" means every run of the shift on it. Each run hunts one
   level: the crawl stays on the floor it reached, and its zones are parts of that floor, not levels. The level
   numbers are ours (the server names none): 1 is the level the entrance lands on, 2 the one past its gateway, 3 the
   one past level 2's teleporters, 4 the one past level 3's.

   All commands are `ctl run hunt --pets --crawl --heal-in-place --vet-range 5 --leave-recall
   0x444AB1F3 --enter-recall 0x444AB1F3 --gate-dest Totem --enter-rune "Inferno"` plus:

   | The user says | Level | Arguments | State (simulator 2026-12-15, AlaFlambe and Bussin, 96 runs of 30 game minutes from home; never run live) |
   |---|---|---|---|
   | level 1, the entrance level | Inferno 1 | `--enter-via 1998 3218 --leave-gate 7596 2169` | Runnable. 0 runs with a death of 96, 0 with a pet death, 66k gp a game hour, 209 kills an hour; 1 run left a pet at its gate. Out by level 1's golden gate (7596, 2169), 51 steps from the arrival, never opened live. **Never run live.** |
   | level 2, nothing | Inferno 2 | `--enter-via 1998 3218 --enter-via 7588 2100 --fight-via 7588 2100 --leave-gate 7858 2234 --leave-gate 7753 2139` | **The default.** 0 runs with a death of 96, 4 with a pet death, 109k gp a game hour, 229 kills an hour; 6 runs left a pet at the gate (4 of them at the simulator's time-up leave). Damage on Logan 580 an hour against 2,193 by hand, where he died twice in 26 minutes (the lava pool, the bonfire wisp): the simulator may be optimistic. Out by a crimson gate of level 2, neither opened live. **Never run live.** |
   | level 3 | Inferno 3 | `--enter-via 1998 3218 --enter-via 7588 2100 --enter-via 7993 2193 --fight-via 7588 2100 --fight-via 7993 2193 --leave-gate 8209 2232 --leave-gate 8203 2112` | Runnable by the user's word (2026-12-15: "Yes level 3; pets dying is not a big deal"). 27 runs with a death of 480 (five seed blocks; 29 before the wisp's spell was taken to pass walls): 5 at the bonfire wisp on level 2's leg at (7968-7972, 2199-2214), where Logan died by hand (19 before), 1 to a raw fire on that leg, 21 on level 3 itself to burn victims and their charred flesh. About two pet deaths a run (expected, below), 149k gp a game hour. Live the pets died 7 times in 31 minutes there. **Never run live.** |
   | level 4, the side room (the custodian), a boss | none | none | **Refused.** Logan stood on level 4 for 6 s and in the side room for 17 s: no creature data, no gate seen. Needs a hand visit by the user first (section 4). |

   **Level 3** runs by the user's word (2026-12-15: "Yes level 3; pets dying is not a big deal, they ressurect
   quickly with vet supplies"). The pets die there, about twice a run in the simulator: the runner resurrects them
   with the vet supplies ("<pet> is dead: its ghost follows us to be resurrected by the vet supplies") and hunts on.
   A pet's death is no issue to report or fix by itself, on any level; `pet_down` (the run left because a pet stayed
   dead or away) and `pet_left_behind` still are.
   **The first live shift on each level:** before the first run ever, tell the user in one message what the table
   says for it (never run live; for level 2 the two hand deaths there and the simulator's lower damage; for level 3
   its 27 of 480 and the walk in past the bonfire wisp on level 2) in the dispatch line, and dispatch: the user's asking
   for the level is their go (user 2026-12-17: "don't ask for my go again in the future. Me asking for it is the
   'go'"). Their go stands for that level from then on.
2. **A runner setting** ("no songs", "stop after 50 kills", "don't provoke", "never pull the bonfire wisps"): the flag
   from `python harness/loop_hunt.py --help` added to the level's command (`--no-songs`, `--kills 50`, `--no-provoke`,
   `--never-aggro "bonfire wisp"`, a room to keep out of as `--crawl-avoid X0 Y0 X1 Y1`). The flags the level's
   command already has stay.
3. **A shift rule** ("three runs", "stop at 23:00", "home by midnight"): Seer procedure, written into the dispatch
   (no new run after the Nth; `ctl stop --after-trip` at the time). Pets are the user's to bring: the runner claims
   the tamed pets beside Logan at the start.
4. **Nothing maps** (no flag, no procedure, a part of the dungeon the table doesn't have): tell the user before
   dispatch that it needs runner work (section 4), and ask whether to start without it.

When you dispatch, tell the user the plan in one line: the level, the added flags, the shift rules.

## 1. Before dispatch

1. Stack up and current: `python harness/stack.py status`. An `external … not ours` service is still old code
   (NOTES "Stack supervisor"); tell the user rather than restarting it.
2. `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then with `jq.exe … < /tmp/s.json`: `ok`, `pos`, `facet`,
   `hits`, `gate`, `tasks`, `open_junctures`, `corpse_run` (`open`: the first run is the dying dungeon's, its corpse run, before the shift: docs/OVERSEER.md §5 step 7), `overseer_heartbeat`, Logan's pets in `mobiles` within 3 tiles
   (whichever the user brought; on 2026-12-14 AlaFlambe `0x0026EF56` and Bussin `0x000EA04F`), `gumps_open`.
3. **The rune.** Every Inferno command recalls by the "Inferno" row of the tome 0x444AB1F3 (row 14, "Volcano" until
   the user renamed it on 2026-12-14 12:36:57); it lands **outside** at (1997, 3230), 12 tiles south of the entrance
   teleporter. At home with no task running: `./ctl.cmd --char "Logan Wolf" act recall 0x444AB1F3 --check` must list
   a row named exactly "Inferno" and 2 charges at least. Missing or still "Volcano": tell the user (the rune is theirs
   to add or rename) and start nothing.
4. **One Seer per character.** `read history://`: a `SeerLoganWolf*` agent `running` (or a heartbeat under 90 s
   old from another session) already owns Logan, in another dungeon or here; message it (`write agent://<id>`)
   instead of starting another. A parked one may be revived the same way when its context is still small; otherwise
   dispatch fresh.
5. Anything off (dead, pets missing, gate paused, a task running): tell the user and dispatch only once they say
   how to proceed. Alive inside a dungeon with no run: the Seer's first act is the go-home run (§5 step 7) with the
   command of the level he stands on (§5 "Another hunt level": the levels' boxes, Inferno's among them) plus
   `--go-home`; on level 4 or in the side room there is no command: tell the user. §5 step 1: start at home in Logan
   Wolf's house (the "Logan's House" landing).

## 2. Dispatch

One `task` call; `agent: "overseer"` goes **on the `tasks[]` item** (a top-level `agent` is ignored: OVERSEER.md
§6). Name `SeerLoganWolf`, with a number when `history://` lists that name from an earlier session (omp refuses
the repeat: "already owned by another session generation", 2026-10-22). Don't set `isolated`: ctl must run the
main checkout's code against the main store (§5 step 0).

`context`: the goal and the reporting contract below. `task`:

```
Act as the Seer for Logan Wolf: follow docs/OVERSEER.md §5. Goal: Inferno crawl shifts (§5 'Mausoleum crawl
shifts' with its Inferno commands: 'Another hunt level by the user's word', 'Inferno') until the user says stop.
State at dispatch (checked by the parent, <HH:MM>): <hits, pos, facet, at home or where, pets and their hits,
gold, gate, tasks, open junctures; the tome's charges and its "Inferno" row>.
Runner changes since the last shift (commits <shas>): <what each changes and the log lines it writes>.
Shift instructions from the user, verbatim: <"…", or "none">.
Command for every run, a restart inside and the go-home run: <the full ctl run hunt command of the level>.
<Shift rules from the instructions (run count, stop time), the user's go for the level with its time, and any other
change to §5's procedure the user asked for, else "§5 procedure verbatim".>
The runner has never run Inferno live: report the first run's walk in (the entrance teleporter, level 1, the
gateway), its first fights and its first leave to the parent as they happen, issue or not.
Reporting contract (the parent session fixes code; you never do):
- Report every issue to the parent at once with `write agent://Main`: a runner error or traceback, a run that
  did something §5 or the user's play rules say it must not, a stuck or confused run, a run on another level than
  the shift's, a death, pet_down, pet_left_behind, a refused or failing ctl/act, anything the user reports as a bug
  in viz or Telegram chat (quote it with its chat id). Include: time, task id, log path, the exact log lines,
  Logan's pos/hits/pets, where he is now and what you did.
- Then keep the shift: get Logan safe by §5 (steps 7 and 8: `ctl stop --after-trip` unless it's an emergency),
  start no new hunt while the issue is open, and keep `ctl wait` going. A parent message wakes you; it says
  when the fix is in and what changed, and whether to resume.
- §5 step 7: an erroneous stop (task_failed) with Logan alive in the dungeon: get him home at once (the
  runner's own escape, else the go-home run: the command above, of the level he stands on, plus `--go-home`);
  never leave him standing there waiting for an answer (user 2026-10-24). Deaths and pets lost go to the user too
  (`ctl say "@user …"`); start nothing until they answer, except the corpse run: after a ghost run home the dying dungeon's run starts at once, whatever the run count or stop time (§5 step 7, user 2026-12-15).
- Yield your final report (what .omp/agents/overseer.md asks for) only when the shift ends.
```

## 3. Watch

Call `wait`. It returns on a message from the Seer, its end, the user, or a 30-minute cap.

- **Every return**, a read-only glance: `ctl --char "Logan Wolf" status` (hits, pos, `intent`, `tasks`,
  `overseer_heartbeat`), the tail of `logs/tasks/<task_id>.log`, `ctl chat --role overseer --after N` and
  `ctl junctures --after N` (keep N from the last glance). A Seer silent while a run is in trouble, a heartbeat
  older than 90 s, a run idling ("Nothing to patrol to; waiting" outside the dungeon), or Logan on another level than
  the shift's (the boxes in §5 "Another hunt level") is an issue too: message the Seer (`write agent://<id>`) or
  check `history://<id>` for what it is doing.
- **What Inferno does that the other dungeons don't** (docs/NOTES.md "Inferno: three trips by hand"; expected, not
  new bugs):
  - the recall lands outside at (1997, 3230); the run walks 12 tiles north onto the entrance row (1997-2000, 3218)
    and is on level 1 at (7598-7599, 2219), "Your mount finds a quiet place to rest safely." there (as the Ossuary's
    way in). The arrival tile is the way back out: a step S onto it from the north leaves the dungeon; the runner
    treats it as a teleporter tile and never crosses it unaimed;
  - every teleporter fires on the step onto it (the log's "teleported: stepping onto (x, y) put us at …" for an
    `--enter-via` one is the way in working). Level 1's gateway (7587-7589, 2100) to level 2 at (7919-7921, 2370);
    level 2's (7993, 2193-2194) to level 3 at (8088, 2167-2168);
  - **lava pools**: a lava elemental's death leaves 13-14 burning tiles within 3 of its corpse for 30 s (ground art
    0x3735 on each), 6 and then 10-14 a second on Logan while he stands on one, nothing on the pets. The runner
    takes them for spell fields: routes go round ("…: a field lies on (x, y) now; replanning without stepping into
    it"), a lava elemental's corpse inside its pool waits ("to the corpse: no route within 12 steps …; leaving it"),
    and boxed in by one it walks out through it ("no route from (x, y) round the lava pool (N tiles in view):
    through it"). Logan standing still on a pool tile and losing hits is an issue for the parent;
  - a raw fire's fire rain (fireballs raining on the 3 x 3 round its target from up to 12 tiles, 5-23 each on Logan);
    an infernal mage's or sorcerer's fire field under him (21-36 and then 1-7 a second; field art, a wall for the
    runner's routes for its 5.6 s);
  - a bonfire wisp's spell every 1.6 s on everyone within 7 of it at once, 24-40 on Logan and often a second number
    of 9-26 with it: 66 in one instant killed him by hand. The runner keeps out of a caster's measured reach
    (`aggro.shot_reach`: the scenario's `ranged_observed`);
  - "*charges*" over a bullvore, searing bullvore, embear or infernal knight (a number on each of us where it lands
    a second later; the runner's charge rule keeps off a known charger); "*fragments*" over a burn victim and a
    charred flesh beside it, five a victim; "*spreads dread*" and "A nearby dread icon is reducing your follower's
    damage dealt to the target."; "A baleful claw pierces your armor and scorches you!": not modelled in the
    simulator, not faults by themselves;
  - "This dungeon is currently on low alert (murder occurred within last 20 minutes)." on entering and "A murder has
    occurred within this area and warning ravens sent forth!": the server's, seen on 2026-12-14; reds were about.
- **Watch for** red players on every level (the alert lines above; the runner's red leave "LEAVING ... by the
  moongate" is its own), and for other players' pets and summons round Logan (13-21 players inside on each hand
  trip): kills lost to their loot rights are expected. Logan on level 2 during a level 1 run, on level 3 or 4 or in
  the side room (x 7706-7747, y 2304-2357) during any run that isn't that level's, or outside at (1997, 3218) mid-run:
  the teleporters are tiles the runner never steps onto unaimed, so this should not happen; have the Seer `ctl stop`
  that run (§5 step 8) and start that level's go-home run at once (from outside: the shift's command again). A pet
  left behind at a gate (6 of 96 simulated level 2 runs: "to the moongate: attacked 8 tiles from it; through it now", then "PETS LEFT BEHIND (gate)") is urgent: `pet_left_behind`, the user fetches the pet.
  A bonfire wisp's spell lands on everyone within 7 of it and is taken to pass walls (assumed on the user's word;
  docs/NIGHTLY_TODO.md "bonfire-wisp-sight"), so the cover from one goes out of its reach, not behind a wall. Logan
  within 7 of a bonfire wisp and losing hits there, on level 2 or on a level 3 shift's walk in, is an issue for the
  parent, with the log's lines.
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
- **A new instruction mid-shift** (e.g. "level 1 from now on"): map it as in section 0 and message the Seer the new
  command or rule. It takes effect at the next `ctl run`; a run in progress keeps its arguments. A level change the
  user wants now: the Seer's `ctl stop --after-trip` first, then the new command from home.
- The Seer yielded: read its report, fix what it lists (section 4), then dispatch a fresh Seer (section 2, with the
  shift's instructions and command) unless the user ended the shift. Long shifts outgrow a Seer's context and its
  request budget (§7: near 200 requests it stops the run with `--after-trip` and yields): re-dispatch when its
  transcript gets long, between runs, and at once when it yields before the shift's end.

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
3. **Reproduce offline, then fix** in the main checkout (or a git worktree when another session edits it): the
   module's own `harness/test_*.py`, root `test_loop_hunt.py` for the hunt runner, and for fight, crawl, leave or pet
   behaviour the Inferno simulator (docs/SIM.md "Running" and "Inferno"), with the live team and store:
   `python harness/sim/run.py --scenario inferno --runs 96 --seed 17 --jobs 8 --team "AlaFlambe, Bussin" --prior <main checkout>/harness/data/harness.db --json`
   plus the level's:
   - level 2, the scenario's default: `-- --vet-range 5`;
   - level 1 `--level 1 -- --vet-range 5`; level 3 `--level 3 -- --vet-range 5` (each level's block gives its
     teleporters, the fought legs and its gates).

   The same seeds before and after a change are the comparison; `python harness/sim/dmg_scan.py --scenario inferno
   [--level N] --sim <batch.jsonl>` gives the simulator's damage on Logan by attacker, and without `--sim`, with
   `--tags` and `--logs`, the live side. `python harness/test_sim.py` has Inferno's tests (`test_inferno_*`). The
   scenario is three hand trips deep and 18 of its creatures have no wiki row: each live run is new evidence. Add
   its capture to `calibration.tags` in `harness/data/sim/inferno.json`, rerun `python harness/sim/calibrate.py
   --scenario inferno`, and check new first sightings against `spawns` and the by-hand rows of `inferno_kb.json`
   (docs/SIM.md "Inferno" names what is thin; a `kb_scan` rerun drops the by-hand rows). Before/after numbers from
   the simulator are the proof the user asks for before trying again in game. Keep a failing-before/passing-after
   test where it catches a plausible regression. Large fixes may go to a `task` subagent, not isolated.
4. **Record and push** (Rule 0): the finding in docs/NOTES.md (an "Inferno: …" section for the run), the runner
   rule in docs/HUNT_LOOP.md, a changed Seer procedure in docs/OVERSEER.md §5, the decision in docs/PLAN.md, the
   simulator's numbers in docs/SIM.md "Inferno". Commit only the fix's files (the user's uncommitted work stays
   out), push, and see the push succeed.
5. **Make it live.** Runner code (loop_hunt, tamer, crawl, aggro, escape, moongate, agent_link, pathfind, …) loads at
   `ctl run`: the next run has it; a run in progress keeps the old code. ctl.py loads per call. Proxy and world-model
   code (`harness/world/`, the proxy, the state port) needs a proxy restart: ask the user, with Logan at home in the
   house and no run (after it `status.mobiles` is empty until the pets show again). §5 or overseer.md changes reach a
   running Seer only by message.
6. **Brief the Seer** (`write agent://<id>`): the commit, what changed, the log lines it writes now, whether to
   resume. Tell the user in one or two lines: the issue, the cause, the fix, the commit.

## 5. Ending

The user says stop: tell the Seer to end the shift (it runs `ctl stop --after-trip` and waits for `task_done` at
home), wait for its report, and pass the user its summary plus every fix made this shift with its commit.
