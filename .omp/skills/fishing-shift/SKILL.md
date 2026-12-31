---
name: fishing-shift
description: Run Logan Wolf's ocean ship fishing shifts aboard Prom Night through a Seer (overseer) subagent using harness/loop_fishing.py (docs/FISHING_LOOP.md), while this session watches and fixes any issue the Seer or user reports. Use when the user asks for fishing runs, a fishing shift, ocean fishing, or to send Logan Wolf out on Prom Night.
---

# Fishing shift: the Seer sails Logan Wolf, you fix

Two roles. **The Seer** (project agent `overseer`, `.omp/agents/overseer.md`) runs Logan Wolf's ocean fishing shift
using `./ctl.cmd --char "Logan Wolf" run fishing -- [args]` per `docs/FISHING_LOOP.md` and `docs/OVERSEER.md`.
**You** (the main session) check readiness, dispatch the Seer, watch for issues, and fix code/docs behind anything
the Seer or user reports.

Read first: `docs/FISHING_LOOP.md`, `docs/BOATING.md`, `docs/OVERSEER.md`.

## 1. Before dispatch

1. Verify stack up: `python harness/stack.py status`.
2. Check Logan Wolf's status: `./ctl.cmd --char "Logan Wolf" status > /tmp/s.json`, then inspect with `jq.exe`:
   - `ok`, `name`, `pos`, `facet`, `hits`, `gate`, `tasks`, `open_junctures`, `gumps_open`.
   - Confirm Logan has: **trident (`0x79C4`) or harpoon (`0x79C1`)**, **spyglasses (`0x14F5`)**, **crafted leather
     fishing nets (`0x0DCA`)**, **ship repair kits (`0x649E`)**, **scissors (`0x0F9F`)**, **bandages (`0x0E21`)**,
     **heal/cure/refresh/stat potions**, and **fish feast (`0x70D5`)**.
   - **Important:** Confirm the user stopped any Razor `Minimum Viable Pooner` scripts so target cursors and
     double-clicks do not collide with `loop_fishing.py`.
3. **One Seer per character:** check `read history://` for an already-running `SeerLoganWolf*` agent before spawning.

## 2. Runner command translation

Map the user's shift instructions to `loop_fishing.py` flags:
- Default: `./ctl.cmd --char "Logan Wolf" run fishing -- --dock dtf --ship "Prom Night" --max-nets 8 --hold-cap 100`
- Specific launch dock (e.g. "launch from Winter Harbor"): `--dock "Winter Harbor"`
- Short trial (e.g. "1 spot test" or "one crate"): `--max-spots 1` or `--max-crates 1`
- Timed shift (e.g. "for 45 minutes"): `--max-min 45`
- Dry run (observe & route only, zero packets): `--dry-run`

## 3. Dispatch & supervision

Spawn one `task` with `agent: "overseer"`, name `SeerLoganWolf`, passing Logan's current status, the exact `ctl run
fishing` command, and the reporting contract:
- Escalate immediately via `write agent://Main` on `gm_suspected`, `ship_sunk`, `death`, `stuck_at_sea`,
  `out_of_supplies`, or any runner traceback.
- Use `ctl stop --after-trip` when the user asks to finish cleanly at the next Dockmaster & return to Logan's House.
