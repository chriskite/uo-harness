---
name: fishing-shift
description: Run Logan Wolf's ocean ship fishing shifts aboard Prom Night through a Seer (overseer) subagent using harness/loop_ocean.py (docs/FISHING_AI.md), while this session watches and fixes any issue the Seer or user reports. Use when the user asks for fishing runs, a fishing shift, ocean fishing, or to send Logan Wolf out on Prom Night.
---

# Fishing shift: the Seer sails Logan Wolf, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's ocean fishing shift
using `./ctl.cmd --char "Logan Wolf" run fishing -- [args]` per `docs/FISHING_LOOP.md` and `docs/OVERSEER.md`.
**You** (the main session) check readiness, dispatch the Seer, watch for issues, and fix code/docs behind anything
the Seer or user reports.

Read first: `docs/FISHING_LOOP.md` (§2 running it, §14 how a run ends), `docs/BOATING.md`, `docs/OVERSEER.md`.

**One run is one voyage.** A run launches, fishes, sends Shipping Crates without docking, and ends at Logan's House
after its one Dock Ship. A shift is a series of runs: the Seer starts the next one.

## 1. Before dispatch

1. Verify stack up: `python harness/stack.py status`.
2. Check Logan Wolf's status: `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then inspect with `jq.exe`:
   - `ok`, `name`, `pos`, `facet`, `hits`, `gate`, `tasks`, `open_junctures`, `gumps_open`.
   - The gate: no break due and more than 15 minutes of daily budget left, or the run ends ashore without launching
     (`break_due` / `daily_cap`).
   - Supplies. Started at Logan's House, the runner unpacks any Shipping Crates and resupplies from the Storage
     Shelf before it counts them; started anywhere else ashore or aboard, the pack must already hold them. Its launch
     floors: **1 spyglass (`0x14F5`)**, **1 crafted fishing net (`0x0DCA`)**, **1 ship repair kit (`0x649E`)**,
     **20 bandages (`0x0E21`)**, **5 heal potions**, **3 cure potions**, a **trident (`0x79C4`) or harpoon
     (`0x79C1`)** in hand or in the pack, and **scissors (`0x0F9F`)** unless `--no-cut-exotic`. Short of one it posts
     `out_of_supplies` and does not launch. Refresh and stat potions and a food tray (`0x70D5`) are used when
     present and not required.
   - Travel: his runebook holds `Logan's House` and `DTF Loot Chest`; a Shipping Crate costs 250 gp from the bank.
   - **Important:** Confirm the user stopped any Razor `Minimum Viable Pooner` scripts so target cursors and
     double-clicks do not collide with the runner's. The runner does not detect them.
3. **One Seer per character:** check `read history://` for an already-running `SeerLoganWolf*` agent before spawning.

## 2. Runner command translation

Map the user's shift instructions to `loop_ocean.py` flags (the full list: `python harness/loop_ocean.py --help`, and `--lure`):
- Default: `./ctl.cmd --char "Logan Wolf" run fishing -- --dock dtf --ship "Prom Night" --hold-cap 100`
  (these three are the defaults; a bare `run fishing` is the same run).
- Specific launch dock (e.g. "launch from Winter Harbor"): `--dock "Winter Harbor"`. The dock needs a rune in DTF's
  `Public Dockmasters` or `Alliance Dockmasters 2` tome.
- Short trial (e.g. "1 spot test" or "one crate"): `--max-spots 1` or `--max-crates 1`. At the limit the ship docks
  and the run ends at home.
- Timed voyage (e.g. "for 45 minutes"): `--max-min 45`. The ship heads for a dock at the limit; it ends later, at home.
- Keep exotic fish whole: `--no-cut-exotic`. Leave Castaways alone: `--no-castaways`.
- Dry run: `--dry-run` sends nothing to the server. It plans and publishes its intent while the user sails, ends at
  once when started ashore, and still posts job events and junctures.
- "Three voyages", "until 23:00": not flags. The Seer counts runs and starts the next one.

## 3. Dispatch & supervision

**Never leave the ship lying at sea without a runner.** (2027-01-02 02:13:32: stopped and sailed back by hand, she lay off
Winter Harbor with nobody at the helm; an NPC ship was alongside within a minute, Logan dead and the ship sunk in two.)
To swap in a fix, write, test and pull it while the old runner sails on, then `stop` and `run` in one command. When the
runner can't go on, start it again the moment the ship is back in waters it knows, in the same command that sails her there.

Spawn one `task` with `agent: "overseer"`, name `SeerLoganWolf`, passing Logan's current status, the exact `ctl run
fishing` command, and the reporting contract:
- **After each run** read the task's end (`ctl wait`): its `tail` holds the runner's last log line, `fishing
  finished: {... 'end_reason': ...}`; a failed run's summary is its `ABORTED: <reason>` line.
  - `task_done`, `restock`: docked, unpacked and resupplied at home. Start the same command again.
  - `task_done`, `break_due`: wait out the agent gate's break, then start again.
  - `task_done`, `daily_cap`: no further run today.
  - `task_done`, `done`: the run's own limit (`--max-*`) or `stop --after-trip` was reached; the shift is over
    unless the user's instructions ask for more.
  - `task_failed` (exit 1, or any stop by `ctl stop`): do not start another run; report it.
- Escalate immediately via `write agent://Main` on `gm_suspected`, `staff_speech`, `captcha`, `ship_sunk`, `death`,
  `stuck_at_sea`, `out_of_supplies`, any `task_failed`, or any runner traceback.
- `Ashore at <dock> till <ship> is gone`: docked from a player ship at the guild house or under town guards. He waits 3 to 10
  minutes, launches again and fishes on, once a voyage. That is the plan, not a stuck run. Docked anywhere else he goes home
  and the run ends `restock`: start the same command again.
- Use `ctl stop --after-trip` when the user asks to finish cleanly: the runner sails to the nearest friendly
  Dockmaster, sends a Shipping Crate, docks, recalls to Logan's House, unpacks and exits 0 (`task_done`, `done`).
  Plain `ctl stop` is for emergencies only: the runner says `[Stop` and ends with the ship afloat and Logan aboard.
