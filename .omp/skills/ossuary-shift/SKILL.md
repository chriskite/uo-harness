---
name: ossuary-shift
description: Run Logan Wolf's Ossuary crawl shifts through a Seer (overseer) subagent per docs/OVERSEER.md, while this session watches and fixes every issue the Seer or the user reports. Takes the user's shift instructions, e.g. "only level 1" (`/skill:ossuary-shift only level 1`), and turns them into the runner's command. Use when the user asks for Ossuary (Oss) runs, an Ossuary shift, or to start the Seer for Logan Wolf in the Ossuary.
---

# Ossuary shift: the Seer plays, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's shift by
docs/OVERSEER.md §5 "Mausoleum crawl shifts" with its Ossuary commands ("Another hunt level by the user's word", "The
Ossuary"): drop-off, loadout check, `ctl run hunt …`, `ctl wait`, run after run until the user says stop. **You** (the
main session) start it, watch it, and fix the code and docs behind every issue it or the user reports. You never
drive the game while it runs; it never edits code.

Read first: AGENTS.md (in context), docs/OVERSEER.md §5 "Mausoleum crawl shifts" and §6, docs/HUNT_LOOP.md "Pets",
"In and out of a dungeon", "Crawl"; docs/NOTES.md "The Ossuary: …" sections; docs/SIM.md "The Ossuary" and "The
fourth visit; runs per level for a shift".

**The runner has hunted the Ossuary live on levels 2 and 1** (level 2 since 2026-11-06, docs/NOTES.md "The Ossuary:
the runner's first live run, level 2": no Logan death so far, the crimson gate to Totem every time; level 1 once, 2026-11-15,
22 min, no death, out by the golden gate at (5870, 1310) to Totem). Level 3 was tried only in the simulator, built from
the user's four hand-played visits (2026-10-28 and 10-31): watch its first runs closely.

## 0. The user's instructions

The user may add instructions after the skill name (`/skill:ossuary-shift only level 1` arrives as
`User: only level 1`), in the request, or later while the shift runs. They hold for the whole shift, through every
re-dispatch, until the user changes them. None: level 2. Map each one before dispatch:

1. **A level** ("only level 1", "level 3", "Oss 2"): the level's command from docs/OVERSEER.md §5 "Another hunt level
   by the user's word" ("The Ossuary"); "only" means every run of the shift on it. Each run hunts one level: the crawl
   stays on the floor it reached, and its "zones" are depth bands of that floor, not levels.

   All commands are `ctl run hunt --pets --crawl --heal-in-place --vet-range 5 --leave-recall
   0x444AB1F3 --enter-recall 0x444AB1F3 --gate-dest Totem --enter-rune Ossuary` plus:

   | The user says | Level | Arguments | State (simulator, AlaFlambe and Bussin, 30 min from home: level 2 2026-11-07, 3 2026-12-14, 1 and 4 2026-10-31) |
   |---|---|---|---|
   | level 2, nothing | Oss 2 | `--enter-via 1205 2816 --enter-via 5786 1327 --leave-gate 5672 1277` | The default. 0 of 56 runs with a death, 103k gp a game hour in a normal week (level 2 rebuilt from the runner's capture, docs/SIM.md "Level 2 walked whole by the runner"). 20 of 56 had "not going back in: Bussin is not with us" after a leave (cause untraced; not seen live). **Live 2026-11-06** (Debuffy and LayMore): 4 visits in 97 min, no death, 43k gold an hour in a Sanctuary week (0.65 x gold); LayMore died twice to lich magi and was resurrected by the vet supplies. **Live 2026-11-07** (Borealish and Debuffy): 5 visits in 2 h 15 min, no Logan death, ~51k gold an hour (Sanctuary week); Borealish died once to lich magi, resurrected in 6 s (no `pet_down` juncture fires for that: read the task log for "is dead"). |
   | level 1 | Oss 1 | `--enter-via 1205 2816 --leave-gate 5926 1326 --leave-gate 5870 1310` | 0 of 16 with a death, 55k gp a game hour. **Live 2026-11-15** (a giant black widow, an oozing noughtilus, a poison mephit): one run of 22 min, 57 kills, 16k gold, no death; out by the golden gate 0x40001A04 (5870, 1310) to Totem. The gate beside the arrival (5926, 1326) was never opened live. |
   | level 3 | Oss 3 | `--enter-via 1205 2816 --enter-via 5786 1327 --enter-via 5683 1363 --fight-via 5683 1363 --crawl-avoid 5618 1114 5640 1142 --crawl-avoid 5558 985 5605 1046 --crawl-avoid 5645 1078 5662 1102 --leave-gate 5577 1095` | **10 of 192 runs with a death, 144k gp a game hour** (2026-12-16, seeds 17 and 2001; without the third box, the pillared hall north of the arrival and the corridor up to it, 15 of 192 and 139k: docs/SIM.md "The Ossuary: the pillared hall boxed (2026-12-16)"). Live 2026-12-16 three deaths to hierarchs in and below the hall, two of them the patrol and the corpse walk stepping into an idle one's sight (docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets"); the farm resumed with the hall box. Before: **14 of 160 runs with a death** (2026-12-14, docs/SIM.md "The Ossuary: zones, reach and the way home"; 54 of 160 at the start of that day, Maus 3 on the same seeds 25 of 160): level 2 fought through on the way in, the two-layer room west of the arrival and the big north-west room kept out of, every other part of the floor open to the crawl (no zone cap); 123k gp a game hour. 13 of the 14 deaths are in and around the pillared hall north of the arrival (x 5645-5662, y 1078-1093: two hierarchs, phantasms, lich magi). The user hunts here by hand. |
   | level 4 | Oss 4 | none | 16 of 16 dead in the simulator, most on level 3 on the way. Refuse it: runner work first (section 4). |

   **Level 3:** the user's asking for the level is their go (user 2026-12-17: "don't ask for my go again in the
   future. Me asking for it is the 'go'"). Don't ask; put what the table says for it in the dispatch line to the user
   and dispatch. The go stands for the shift.
2. **A runner setting** ("no songs", "stop after 50 kills", "don't provoke", "never pull the jackal spirits"): the flag
   from `python harness/loop_hunt.py --help` added to the level's command (`--no-songs`, `--kills 50`, `--no-provoke`,
   `--never-aggro "jackal spirit"`, `--until-amulet` for "until the (winter) amulet drops": the run ends at home on
   it, the shift with it, and the Ossuary is done for the event without the user's new word; docs/OVERSEER.md §5).
   The flags the level's command already has stay.
3. **A shift rule** ("three runs", "stop at 23:00", "home by midnight"): Seer procedure, written into the dispatch
   (no new run after the Nth; `ctl stop --after-trip` at the time). Pets are the user's to bring: the runner claims
   the tamed pets beside Logan at the start (lately AlaFlambe and Bussin).
4. **Nothing maps** (no flag, no procedure): tell the user before dispatch that it needs runner work (section 4),
   and ask whether to start without it.

When you dispatch, tell the user the plan in one line: the level, the added flags, the shift rules.

## 1. Before dispatch

1. Stack up and current: `python harness/stack.py status`. An `external … not ours` service is still old code
   (NOTES "Stack supervisor"); tell the user rather than restarting it.
2. `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then with `jq.exe … < /tmp/s.json`: `ok`, `pos`, `facet`,
   `hits`, `gate`, `tasks`, `open_junctures`, `corpse_run` (`open`: the first run is the dying dungeon's, its corpse run, before the shift: docs/OVERSEER.md §5 step 7), `overseer_heartbeat`, Logan's pets in `mobiles` within 3 tiles
   (whichever the user brought), `gumps_open`.
3. **The rune.** Every Ossuary command recalls by the "Ossuary" row of the tome 0x444AB1F3; it lands outside at
   (1213, 2816), 8 tiles east of the entrance. At home with no task running: `./ctl.cmd --char "Logan Wolf" act
   recall 0x444AB1F3 --check` must list that row and 2 charges at least. Missing: tell the user (the rune is theirs
   to add) and start nothing.
4. **One Seer per character.** `read history://`: a `SeerLoganWolf*` agent `running` (or a heartbeat under 90 s
   old from another session) already owns Logan, in another dungeon or here; message it (`write agent://<id>`)
   instead of starting another. A parked one may be revived the same way when its context is still small; otherwise
   dispatch fresh.
5. Anything off (dead, pets missing, gate paused, a task running): tell the user and dispatch only once they say
   how to proceed. Alive inside a dungeon with no run: the Seer's first act is the go-home run (§5 step 7) with the
   command of the level he stands on (§5 "Another hunt level": the levels' boxes, the Ossuary's among them) plus
   `--go-home`; on Ossuary level 4 there is none: ask the user. §5 step 1: start at home in Logan Wolf's house (the
   "Logan's House" landing).

## 2. Dispatch

One `task` call; `agent: "overseer"` goes **on the `tasks[]` item** (a top-level `agent` is ignored: OVERSEER.md
§6). Name `SeerLoganWolf`, with a number when `history://` lists that name from an earlier session (omp refuses
the repeat: "already owned by another session generation", 2026-10-22). Don't set `isolated`: ctl must run the
main checkout's code against the main store (§5 step 0).

`context`: the goal and the reporting contract below. `task`:

```
Act as the Seer for Logan Wolf: follow docs/OVERSEER.md §5. Goal: Ossuary crawl shifts (§5 'Mausoleum crawl shifts'
with its Ossuary commands: 'Another hunt level by the user's word', 'The Ossuary') until the user says stop.
<For level 1 or 3: "The runner has never hunted this level live: these are its first runs there.">
State at dispatch (checked by the parent, <HH:MM>): <hits, pos, facet, at home or where, pets and their hits,
gold, gate, tasks, open junctures; the tome's charges and its "Ossuary" row>.
Runner changes since the last shift (commits <shas>): <what each changes and the log lines it writes>.
Shift instructions from the user, verbatim: <"…", or "none">.
Command for every run, a restart inside and the go-home run: <the full ctl run hunt command of the level>.
<Shift rules from the instructions (run count, stop time), the user's go for level 3 with its time, and any
other change to §5's procedure the user asked for, else "§5 procedure verbatim".>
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
- **What the Ossuary does that the other dungeons don't** (docs/NOTES.md "The Ossuary: …"; expected, not new bugs):
  - the walk in starts outside: "recalled to Ossuary at (1213, 2816)", then the entrance teleporter;
  - level 1's way west has a one-wide ramp at (5889, 1321-1329): a wait for the pets there is expected;
  - "*entangled*" over a pet, or "You have been entangled in a net!" on Logan: a hunter's net, 5 s without a step
    (on level 2 about 10 an hour on Logan, each the netter's first throw as it comes in);
  - "Your body begins to decay under a horrific curse!": a mummy's curse on everyone within 1 of it, 7-8 every 5 s
    for 30 s ("You are no longer diseased.");
  - "They strike a potentially fatal blow!": an executioner's execution on Logan beside it (36-38), then a bleed of
    11-13 every 3 s for 15 s;
  - since 2026-12-15 evening (the first run review's findings): "area hit on its target: the awake anubite ...
    keeping 2+ off the pets within 12 of it", "anubite wind-up on (x, y), ...: the anubite's blight, a disease lands
    there in 1.3 s or less" and a step off it; "the anubite 0x... says *exhales*: ... 2+ off the pets within 12 of it
    till then" and a stand-off step; "standing in fire at (x, y): stepping to (x, y)" mid vet channel
    too (a pyromancer's fire field); "shot at here: the ossuarian pyromancer ... a tile our sight model had out of its
    shot", then a cover;
  - "You have been struck by an ancient blight!": an anubite's blight, 20-24 every 5 s for 20 s;
  - "Criminal actions are not permitted in the Sanctuary Dungeon.": the Ossuary is that week's Sanctuary dungeon
    (the week from Friday 2026-11-06: its corpses hold about 0.65 x their usual gold; docs/NOTES.md "The Ossuary:
    level 2 from the runner's capture"). Not a fault.
- **Watch for** a pet left behind at a leave ("not going back in: Bussin is not with us", seen in the simulator), and
  on level 3:
  - the room west of the arrival (x 5619-5638, y 1116-1141), floors at z 0 and 20 over each other, where the simulated
    runner died most before 2026-12-14, and the big north-west room (x 5558-5591, y 985-1035; the user: "super
    dangerous to human players too"): the command keeps the crawl out of both and the hall below ("crawl: keeping out
    of 3 box(es), 2212 floor tiles") and pulls nothing standing in them. Logan hunting inside either is an issue; a route through the
    first one's north-east corner (the corridor west from the arrival) is not, nor a fight with a monster that came
    out at him. "no pet on its floor: to <pet> ..., on its floor" is the runner taking Logan onto the pets' floor
    (expected);
  - the pillared hall north of the arrival (x 5645-5662, y 1078-1093), the way to everything else: two hierarchs,
    phantasms and lich magi. Since 2026-12-16 evening a third box (`5645 1078 5662 1102`, the hall and the corridor up
    to it in a hierarch's sight) keeps waypoints out and pulls nothing in it; routes still cross it where there is no
    other way, and a fight with a monster that came out at him there is expected. Hunting inside it (a patrol
    toward a monster in it, a step-in at a hierarch there) is an issue. Expected there: "cover: the hierarch shoots us here; to (x, y), N steps, out of its shot
    (under fire at 56/100: not held by the pets)" (below --heal-at the cover leaves the pets' side) and "area hit on
    its target: the awake hierarch ... hits each of us within 2 of the pet it targets; keeping 3+ off the pets within
    12 of it" and "the hierarch 0x... says *channels ancient fire*: ... 3+ off the pets within 12 of it till then"
    (since 2026-12-16; Logan 2 off the pets died to it at 14:31). A hierarch's "*channels ancient fire*" is six ticks
    of 12-20 on its target and each of us within 2 of it half a second apart; Logan 2 off a pet it channels at is a
    bug to report;
  - the whole floor outside the three boxes is the crawl's since 2026-12-14 (no "going deeper to zone" lines any more:
    every zone is open). It goes as far as the time or the loot lets it: in the simulator's 30-minute runs the west
    wing, the south-west room, the central halls and the rooms east, in its 60-minute ones the north halls and the
    east wing too. A planned leave due more than 120 route steps from the gate (the loot to take home, a stop
    request) logs "hunting home: ...; N route steps from the way out: the hunt goes on toward it, the leave from
    within 120" and Logan keeps hunting toward the gate for up to 20 minutes before "LEAVING": expected, not a stuck
    run (docs/HUNT_LOOP.md "Reach and the way home").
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
  shift's instructions and command) unless the user ended the shift. Long shifts outgrow a Seer's context and its
  request budget (§7: near 200 requests it stops the run with `--after-trip` and yields, ~70 min of a crawl shift on
  2026-11-06): re-dispatch when its transcript gets long, between runs, and at once when it yields before the shift's end.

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
   behaviour the Ossuary simulator (docs/SIM.md "Running" and "The Ossuary"), with the live team and store:
   `python harness/sim/run.py --scenario ossuary --runs 16 --team phoenix_incubus --prior <main checkout>/harness/data/harness.db`
   plus the level's `--area` and runner arguments:
   - level 1 `--area 5785 1270 5935 1381 -- --vet-range 5 --enter-via 1205 2816 --leave-gate
     5926 1326 --leave-gate 5870 1310`;
   - level 2 `--area 5581 1225 5689 1363 -- --vet-range 5 --enter-via 1205 2816 --enter-via
     5786 1327 --leave-gate 5672 1277`;
   - level 3, the scenario's default: `-- --vet-range 5`;
   - level 4 `--area 4825 1744 5000 2073 -- --vet-range 5 --enter-via 1205 2816 --enter-via
     5786 1327 --enter-via 5683 1363 --enter-via 5590 985 --leave-gate 5577 1095 --leave-via 4853 2073`.

   `python harness/test_sim.py` has the Ossuary's tests (`test_ossuary_*`, `test_pets_pass_through`). Before/after
   numbers from the simulator are the proof the user asks for before trying again in game. Keep a
   failing-before/passing-after test where it catches a plausible regression. Large fixes may go to a `task`
   subagent, not isolated.
4. **Record and push** (Rule 0): the finding in docs/NOTES.md (a "The Ossuary: …" section for the run), the runner
   rule in docs/HUNT_LOOP.md, a changed Seer procedure in docs/OVERSEER.md §5, the decision in docs/PLAN.md, the
   simulator's numbers in docs/SIM.md "The Ossuary". Commit only the fix's files (the user's uncommitted work stays
   out), push, and see the push succeed.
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
