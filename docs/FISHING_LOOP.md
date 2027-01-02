# FISHING_LOOP.md: the automated ocean ship fishing runner

**Since 2027-01-01 `ctl run fishing` starts the new runner** (`harness/loop_ocean.py`, docs/FISHING_AI.md), which steers, picks spots, flees and banks its own way. This page describes the runner it is built on: the gate, captcha, staff, home, docks, castaways, fights and loot here are still the ones that run.

Status: the runner (`harness/loop_fishing.py` with `ocean_nav.py`, `boat_ctl.py`, `fishing_spot.py`, `fishing_combat.py`, `boat_dock.py`), its `ctl` task `fishing`, the viz panel and the `fishing-shift` skill exist and are verified offline against the test fakes and replays of captures `20261230_173243`, `_181501`, `_205751`, `_215327`, `_233551`; the code as it stands has not run a live shift. The packets, gumps and game rules it relies on are in `docs/BOATING.md`; the measurements behind its numbers are in `docs/NOTES.md` ("Fishing and boating").

---

## 1. What a shift is

**Goal:** sail **Logan Wolf** aboard **Prom Night** (`0x753A1A16`, Medium Dragonship, crew `Yenene`, `Bess`, `Pyrena`: `docs/BOATING.md`) across the Outlands ocean, find **Fishing Spots** with the Spyglass, fish them out with crafted fishing nets, kill what the spots spawn (a sea serpent always carries a Special Fishing Net, `#11647`; 8 of 8 in `20261230_181501`), loot the corpses, cut the exotic fish, keep the loot in the Ship's Hold, rescue Castaways, keep away from player and NPC ships, and send the Hold home by **Shipping Crate** (250 gp from the bank box, `#11893`) from a friendly Dockmaster.

**One run is one voyage.** A run starts ashore (or aboard), launches, fishes, sends as many Shipping Crates as the triggers ask for without docking, and ends when the ship is docked and Logan is back at Logan's House with the crates unpacked. The process then exits. The next voyage is a new `ctl run fishing`, started by the Seer (section 2.4).

**Why survival comes first:** what lies in the Hold is at risk for as long as the ship is at sea (`#8392`), an enemy that sinks the ship takes its Pending Salvage (`#15969`), and each installed upgrade and crewmember has a 1% chance to be torn out as Wayward Salvage (`#15962`). The runner therefore evades early, repairs early, and banks at 8 Special Fishing Nets.

### Confirmed operating decisions

| Area | Decision (user, 2026-12-30 unless dated) | What the runner does |
|---|---|---|
| **Character and ship** | Logan Wolf on **Prom Night**, launching from any friendly Dockmaster. | `--dock dtf` (default) launches at the DTF Guild House Dockmaster `BigDockEnergy`; any other name or id launches at a Dockmaster of the list (`harness/data/dockmasters.json` plus `harness.db`) that has a rune in DTF's `Public Dockmasters` or `Alliance Dockmasters 2` tome. One without such a rune cannot be launched from (section 15). |
| **Mid-shift unload** | Shipping Crate at the nearest friendly Dockmaster, then straight back out; Dock Ship and the recall home only for supplies or the end of the shift. | As decided. Corpse Creek's dock (`pub_corpse_creek`, lawless) is never used. |
| **Bank triggers** | Special Fishing Nets >= 8, or Ship's Hold >= 100 of 125 items, or an overweight backpack. | `--max-nets 8`, `--hold-cap 100`; a backpack within 200 stones of its cap is first unloaded at sea and is a dock's business only when still heavy (section 9). |
| **Exotic / aquarium fish** | Cut with scissors (`0x0F9F`) into fillets. | As decided; `--no-cut-exotic` keeps them whole. |
| **Player ships (orange / red)** | Sail away and stay outside Spyglass range without fleeing across the ocean; friendly (green) ships ignored. | An escape of up to 100 tiles that never closes on a threat, a 100-tile no-go memory of each sighting for 120 s, back to fishing after 6 s clear (section 6.5). |
| **NPC ships** | Steer around, outside cannon range. | Cost rings of 32 tiles (in view) and 28 tiles (Spyglass estimate); within 25 tiles the runner breaks off and sails clear (section 6.4). Their cannons reach 21. |
| **Castaways** | Rescue: clear the spot's spawn first (`#4431`), take them aboard, sail them to their town, resume. | As decided, by saying `I will take thee` (`#12655`); Corpse Creek castaways are skipped; `--no-castaways` turns it off (section 11). |
| **Script ownership** | The runner does everything itself: steering, Spyglass, throws, combat, healing, cutting, Hold, repairs, docking. The user stops the Razor `Minimum Viable Pooner` scripts during a runner shift so cursors and double-clicks do not collide. | The runner does not detect Razor scripts; stopping them is the user's step (the skill's checklist). |
| **Net throws** (2026-12-31) | "net throwing doesn't need humanized delay since players use razor scripts for that" (`#17470`). | A flat 3.55 s between throws. |
| **Fishing Codex abilities** | Keep combat simple: weapon, crew, sustain; `[Rouse` / `[Scourge` / `[Buoy` deferred. | None of the three is sent. Mariner's Fortune on the abilities hotbar is pressed when Ready (section 8). |
| **Harpoon or Trident** | Either is accepted, equipped or in the pack. | As decided (`fishing_combat.WEAPON_GRAPHICS`). |
| **House supplies and loot** (2026-12-31) | Spyglasses, crafted nets and repair kits come from the Storage Shelf (`0x6CEB65CD`) Resupply; looted Special Fishing Nets go into the pouch `0x74D47288` in the house chest `0x4AE0DD2C` (`#17460`). | As decided (section 12.4). |
| **Inherited rails** | Staff on sight or speech, the harvest captcha (`human` or `auto`), `ctl stop --after-trip`, the agent gate, stock-client packets only (`ANTICHEAT.md`). | Sections 13 and 2.4. |

---

## 2. Running it

### 2.1 Command

```
./ctl.cmd --char "Logan Wolf" run fishing -- [flags]
```

`ctl` (`harness/ctl.py`, `TASKS["fishing"]`) starts `harness/loop_ocean.py` (the new runner of docs/FISHING_AI.md: the same flags and `--lure`; the loop described here is its base class) under the task wrapper, one task per character, its output in `logs/tasks/`. `ctl` adds `--char`, `--memory`, `--control-port` and `--state-port` itself.

### 2.2 Flags

| Flag | Default | Meaning |
|---|---|---|
| `--dock DOCK` | `dtf` | The Dockmaster to launch from when the run starts ashore. `dtf` (also `guild`, `bigdockenergy`, `allied_dtf_gh`) is the DTF Guild House. Anything else is matched against the Dockmaster list by exact id, exact name, or all of its words (`"Winter Harbor"`, `pub_southreach_inn`). |
| `--ship SHIP` | `Prom Night` | The ship's name in the Dockmaster menu (a substring match, case-blind). |
| `--max-nets N` | `8` | Special Fishing Nets (backpack plus Hold) at which the ship heads for a Shipping Crate. |
| `--hold-cap N` | `100` | Hold item count at which the ship heads for a Shipping Crate. |
| `--max-spots N` | `0` (no limit) | After N spots are fished out the ship docks for good and the run ends at home. |
| `--max-min M` | `0` (no limit) | After M minutes (from the start of the process) the ship docks for good and the run ends at home. |
| `--max-crates N` | `0` (no limit) | After N Shipping Crates the ship docks for good and the run ends at home. |
| `--no-cut-exotic` | off | Exotic fish go to the Hold whole; scissors are not required. |
| `--no-castaways` | off | Castaways are left where they are. |
| `--dry-run` | off | Section 2.3. |
| `--char CHAR` | `UO_CHAR` | Character name or serial (set by `ctl`). |
| `--memory DB`, `--db DB` | the harness store | SQLite path (set by `ctl`). |
| `--control-port`, `--state-port` | `25941`, `25942` | Proxy ports (set by `ctl`). |

Not flags (defaults of `FishingConfig`): hull repair below 85%, sails and guns below 75%, hull retreat below 45%, 6 s clear after an evasion.

### 2.3 What `--dry-run` does

A dry run reads the state, picks spots and docks, plans routes and publishes its intent, and sends nothing to the server: no steering, no Spyglass click, no throw, no attack, no potion or bandage, no repair, no name query, no deck walk, no lift, no Dockmaster click, no launch, no captcha answer. It is for watching the plan while the user sails by hand.

- Started ashore it logs the launch it would make and ends at once (`dry_run_ashore`).
- Aboard it follows the ship through the phases and ends when the ship comes within reach of the dock it would unload at (`dry_run_dock`).
- It still writes to the store: job events, junctures (a staff sighting, a captcha, a lost ship) and the episode row. It beeps for a captcha and never answers one.
- It counts no helm stall and no dead patrol leg: nothing was sent, so a ship that lies still or is sailed elsewhere has not stalled.

### 2.4 Stopping, and starting the next voyage

- **`./ctl.cmd --char "Logan Wolf" stop --after-trip`** returns at once. The runner reads the request on its next tick as a reason to dock for good: it breaks off a fight with anything that is not aboard, leaves corpses and spots, sails to the nearest friendly Dockmaster, sends a Shipping Crate, docks the ship, recalls home, unpacks and ends `done` with exit 0 (`task_done`).
- **`./ctl.cmd --char "Logan Wolf" stop`** is the hard stop. The runner reads the stop key every tick and before every drag-drop, says `[Stop` and ends `stopped`; the wrapper gives it 5 s and then ends the process, and `ctl` ends both after `--grace` (20 s). The ship stays afloat where it is with Logan aboard, and the task ends as `task_failed` ("fishing stopped by the overseer"). Ashore, before the launch, a hard stop ends the run between two steps.
- **The next voyage:** a run that ended `restock` (exit 0) has docked, unpacked and resupplied; the Seer starts the same command again. After `break_due` the Seer waits out the agent gate's break first; after `daily_cap` there is no further run that day; after `done` the shift's limit or the requested finish was reached.

---

## 3. Phases

The runner ticks every 0.25 s (`TICK_S`). Its phase names are the `phase` in the code, in the log and in the viz badge.

| Phase | What happens in it |
|---|---|
| `init` | Ashore: home unpack, supply check, travel to the dock, launch, ship startup. Started aboard: the ship hotbars, the backpack and the Hold are opened if they are not. |
| `sail` | Patrol for Fishing Spots: Track a spot from the Spyglass, else sail to a fresh patrol waypoint. Also the phase an NPC-ship dodge runs in. |
| `to_spot` | Sail to the standoff beside the tracked spot; also the ship's close-in after "You must be closer". |
| `fish` | Ship stopped at the spot: throw nets until it is fished out, board a Castaway, loot. |
| `fight` | Ship stopped: attack the picked sea monster. |
| `loot_corpse` | Bring the ship or Logan within 2 tiles of a sea corpse out of deck reach, and loot it. |
| `castaway` | Sail a Castaway aboard to the Dockmaster of its town. |
| `to_dock` | Sail to the picked Dockmaster. |
| `dock` | Ship stopped at the Dockmaster: Hold dump, Shipping Crate, then sail on or Dock Ship and go home. |
| `evade` | Sail away from a player ship until it has been out of sight for 6 s. |

```mermaid
stateDiagram-v2
  [*] --> init
  init --> sail: aboard (launched, or started on the ship)
  init --> [*]: not launched (out_of_supplies, break_due, daily_cap, abort, dry_run_ashore)

  sail --> to_spot: tracking arrow on a Fishing Spot, route planned
  sail --> castaway: Castaway aboard, its town's dock routed
  sail --> fight: sea monster within 14 tiles
  sail --> loot_corpse: unlooted sea corpse within 20 tiles
  sail --> to_dock: bank trigger, or a reason to dock for good
  sail --> evade: player ship (from any phase at sea)

  to_spot --> fish: at the standoff, or a spot prop in reach within 9.5 tiles
  to_spot --> fight: sea monster within 14 tiles
  to_spot --> sail: spot given up (no route, 6 stalls, NPC ship at it)

  fish --> fight: sea monster within 14 tiles
  fish --> to_spot: must-be-closer close-in, or drifted past 12.5 tiles
  fish --> loot_corpse: corpse out of deck reach
  fish --> castaway: fished out with a Castaway aboard
  fish --> sail: fished out
  fish --> to_dock: bank trigger, or a reason to dock for good

  fight --> fish: target dead or left alone, spot still held
  fight --> to_spot: target dead or left alone, spot not reached yet
  fight --> sail: target dead or left alone, no spot
  fight --> loot_corpse: corpse within 20 tiles, out of deck reach

  loot_corpse --> fish: corpse looted or given up, spot still held
  loot_corpse --> sail: corpse looted or given up, no spot

  castaway --> to_spot: Fishing Spot on the way
  castaway --> sail: delivered, or the delivery given up
  castaway --> to_dock: urgent reason to dock

  to_dock --> to_spot: Fishing Spot on the way (dock not urgent)
  to_dock --> dock: Dockmaster in view within 11 tiles
  to_dock --> sail: no route to this dock, or the reason lapsed

  dock --> sail: Shipping Crate sent, nothing forces a Dock Ship
  dock --> [*]: Dock Ship, recall home, unpack (done, restock, break_due, daily_cap)

  evade --> sail: no player ship for 6 s
```

Every phase at sea can also end the run where the ship is: `stopped`, `dead`, `ship_sunk`, `stalled`, `staff_hold` or an `abort:` (section 14).

**Order inside a tick.** Each tick reads one state and goes down this list; the first item that applies decides what is sent:

1. Logan dead: the run ends.
2. Hard stop requested: `[Stop`, the run ends.
3. The ship gone or Logan off it (section 13.5).
4. Possible staff (section 13.3).
5. The agent gate (section 13.1).
6. A pending captcha (section 13.2).
7. One sustain or ship-repair action if due (section 10.3, 10.4).
8. Ship UI upkeep: Spyglass, Continuous Search, hotbars, the Hold opened when its contents are not known (section 8.1).
9. Player-ship evasion (section 6.5).
10. Route replans and the NPC-ship dodge (section 6.4).
11. A fight (section 10.1).
12. Corpses (section 9.1).
13. Item names, then a heavy pack (section 9).
14. Dock triggers (section 12.1).
15. The phase's own step.

One item is used per tick at most: after a potion, a bandage or a repair kit, the Spyglass and the net wait for the next tick.

---

## 4. Before launch

A run that starts aboard a ship skips this section and goes to sea at once; low supplies then show as a reason to dock on the first tick.

1. **Agent gate.** A break already announced, or 15 minutes or less of the daily budget left, ends the run ashore (`break_due` / `daily_cap`, exit 0) rather than start a launch that would turn straight back. A gate closed for good aborts the run.
2. **At Logan's House** (within 6 tiles of the landing `3575, 3251`): the Shipping Crates are unpacked, the dropoff runs, and the Storage Shelf restocks and resupplies (section 12.4). Started anywhere else ashore, none of this runs.
3. **Supplies** are counted in the backpack after the resupply and before any travel. The backpack is opened first if the client has not opened it this session, and unnamed nets are asked for their names.

| Supply | Floor |
|---|---|
| Spyglass (`0x14F5`) | 1 |
| Crafted fishing net (`0x0DCA`, any name without "special") | 1 |
| Ship repair kit (`0x649E`) | 1 |
| Bandages (`0x0E21`) | 20 |
| Heal potions | 5 |
| Cure potions | 3 |
| Trident (`0x79C4`) or Harpoon (`0x79C1`), in hand or in the pack | 1 |
| Scissors (`0x0F9F`), unless `--no-cut-exotic` | 1 |

Short of any of them the runner posts the `out_of_supplies` juncture and job event with the missing items and ends `out_of_supplies` (exit 1) without launching. The same floors, without the scissors, are checked every tick at sea; there a shortfall docks the ship for good and the run ends `restock`.

Between the steps ashore (unpack, recalls, walks, the launch cooldown) the stop key, possible staff and the gate are checked again.

---

## 5. Launch and ship startup (`harness/boat_dock.py`)

1. **To the dock.**
   - `dtf`: unless Logan already stands within 1 tile of the launch stand `4156, 1419` with the Dockmaster in view, he recalls with his own runebook to `DTF Loot Chest` (skipped within 45 tiles of that landing), leaves the house by his own context menu's **Eject** entry (cliloc `1060673`, which puts him outside the front steps at `4140, 1453`), and walks to `4156, 1419` on the north-east shore, 6 tiles from `BigDockEnergy` (`4156, 1425`).
   - Any other dock: recall to the DTF library, walk to the tome that holds the dock's rune (the rune of `Public Dockmasters` or `Alliance Dockmasters 2` nearest the Dockmaster, within 45 tiles), recall from it, walk to within 6 tiles of the Dockmaster if none is in view, then step to an open dock edge with line of sight to water.
2. **Dockmaster menu.** The Dockmaster (an invulnerable mobile labelled "dockmaster" within 18 tiles) is opened as the stock client opens it: a double-click within 6 tiles and out of war mode; otherwise the context menu (`0x09` and `0xBF 0x13`), whose Dockmaster entry (cliloc `3006328`) is picked only from the menu the server sent. The gump is `0xC3F338D5`.
3. **Launch.** The ship's row is found by name and its Launch button (`10 + row`) is clicked. The server's placement cursor is answered with a water tile in line of sight within placement range (5 to 9 tiles, at most 8.9 Euclidean, `#17457`); a refused tile is followed by the next candidate. "You have traveled too recently and must wait another ..." is waited out and the launch retried, 210 s in all. "You launch the ship" ends it.
4. **Startup**, at the pace of the user's Boat Startup macro (0.26 s apart at least): `[Embark`, `[EmbarkFollowers`, `[recallBoarding`, `[Reload`, `[ReadyCrew`, `[ShipHotbars`, `[AbilitiesHotbar`; then the Hold is opened once and the Spyglass is used with Continuous Search turned on (button `12`).

A launch that cannot complete (no such ship in the menu, every placement tile refused, a recall that fails, no rune for the dock) ends the run as an `abort:` (exit 1).

**Which ship is ours.** A freshly launched ship sends no `0xF6` until it moves (2.9 to 170 s after "You launch the ship" in the captures), so until a `0xF6` lists Logan the runner takes the ship multi whose deck box holds his tile, and after it that serial for good. The Hold is the hatch that `0xF6` lists (graphic by facing: N `0x3EAE`, E `0x3E65`, S `0x3EB9`, W `0x3E93`), else the hatch on the footprint of the ship under Logan; never a neighbour's.

---

## 6. Navigation (`harness/ocean_nav.py`)

### 6.1 The map

- A grid of 4-tile cells over `x` in `[0, 4736)`, `y` in `[0, 6144)`, built from `map0.uoo` and the statics, each cell holding its Chebyshev distance to the nearest non-sailable cell. It is cached in `logs/ocean_grid_f0.npz` (version 4, with the routing graph) and rebuilt when the map files change.
- The ocean wraps east-west: `x = 4700` joins `x = 32` (live `4699 -> 31` in `20261230_181501`), 4668 tiles wide. North-south `y = 30` joins `y = 6111` (live `30 -> 6111` and `6112 -> 31` in `20270101_182223`), 6081 tiles. Distances, directions and routes all take the shorter way across the seams; what a route pays for the far side, the water south of `y = 4128`, is in `docs/FISHING_AI.md` "The sea goes on over its north edge".

### 6.2 Routing

- A graph of 16-tile blocks answers "does water connect these two points" by lookup and gives a cost-to-goal field per goal; the 4-tile search runs in a corridor round the cheapest block path. From mid-ocean all 29 seeded Dockmasters route in 20 to 26 ms (p99 72 ms, max 88 ms).
- **Clearance is a cost, not a wall.** The runner asks for 2 cells (8 tiles) of clearance; water tighter than that costs extra per cell (nothing within 20 tiles of either end), so a route prefers open water, takes a long way round when one exists, and still passes a one-cell channel when that is the only way.
- A goal under a moored hull ends on the free water beside it. A start or goal walled in by hard hazards is refused without a search, and a failed search is remembered, so asking again every tick is a lookup.
- A search that the soft zones used up is asked once more with the hard obstacles only: a way through a zone to keep clear of beats no way.
- The ship is never pointed in a straight line at a goal no route reaches. The exceptions are short moves: the last leg beside a corpse (at most 12 tiles, every tile of its line on sailable water), the close-in of about 3 tiles on a spot, and the sub-second hull nudges toward a Dockmaster, a Castaway or a corpse.
- A route is planned again on every fresh Spyglass scan (at most every 5 s, goal more than 16 tiles off) and whenever its next 75 tiles pass within 26 tiles of another ship (at most every 1.5 s).
- A new plan that turns the ship about is logged (`new route to ... turns the ship about`). After one, the next on the way to the same goal is taken only 20 s later, then 40, 80, up to 320 s, unless the route in hand passes within 25 tiles of an NPC ship in its next 45 tiles.

### 6.3 Hazards

| Hazard | Source | Radius (tiles) | Hard |
|---|---|---|---|
| Ship hull | Every other ship multi in view | 14 | yes |
| NPC ship ring | A ship in view that is not a friend's | 32 | no |
| NPC ship estimate | Spyglass row of hue `2102` within 130 tiles, placed by its distance and compass word | 28 | no |
| Remembered NPC ship | An estimate the Spyglass no longer places (farther than 130 tiles, or out of its range), for 180 s after the last row that fits it | 28 | no |
| Player ship | Spyglass row classed unknown or infamous; a non-friendly player on the water in view | 100 | no |
| Remembered player ship | Each sighting, for 120 s | 100 | no |
| Fishing Spot | In-view spot props, clustered | 5 | yes |
| Blocked water | A helm stall, 5 tiles ahead of the hull, for 60 s | 7.5 | yes |

A ship in view is a friend's when a green player (notoriety 2: guild or alliance) is aboard and no attackable one; its hull is still in the way, its ring is not added.

### 6.4 NPC ships

- NPC cannons reach 21 tiles on the larger axis between the two ships' origins (118 volleys in the captures of 2026-12-30 and 31, none from farther). The distances of this section are measured that way.
- Beyond 25 tiles the cost rings and the replans of 6.2 curve the route round the ship.
- Within 25 tiles the runner breaks off (not in `dock`, nor in `to_dock` within 45 tiles of the dock, where it goes on and docks): a spot within 24 tiles of the ship is given up, and unless the route already leads away, a 48-tile escape is planned and sailed in `sail`; with no water away from the ship it stops rather than sail on toward it.
- An escape that ends within 30 tiles of an NPC ship (`NPC_LEASH_R`: a few tiles deeper into a cove) is none. The ship then breaks out past the NPC ships to open water instead (`_plan_breakout`), their hulls the only walls, planned again every 4 s as they follow.
- A dodge, once begun, lasts until every NPC ship is more than 30 tiles off (`NPC_CLEAR_R`; for 60 s at most, then 25 tiles again) and 4 s more. A Fishing Spot the ship is driven off twice, on the way to it or at it, is given up. Live 2026-12-31 the dodge ended at 22 tiles and the leg to the spot went straight back under the cannons, four times in 35 s.
- NPC ships are never attacked, and their crews are never picked as targets.

### 6.5 Player ships

- **What counts as one:** a Spyglass ship row whose hue is neither the NPC hue `2102` nor one of the friendly hues, and any player (not notoriety 2 or 7) standing at water level in view who is not on our ship. Every captured ship row has hue `2102` or `1256`; the friendly (green) and infamous (red) hue sets are in the code without a capture behind them [INFERENCE].
- **Entering `evade`** (from any phase, before fights and docks): the `player_ship_evade` job event, the route dropped at once, and a tracked spot given up when it lies within 100 tiles of the sighting or no more than 10 tiles farther from it than our ship does (the player ship is in sight from there too).
- **The escape** is `OceanMap.evasion_route`: legs up to 100 tiles long that each stay at least 0.75 times as far from every threat as the ship is now, and outside every hull. The legs keep the same distance from NPC ships within 45 tiles when such a way exists (and a dodge of an NPC ship keeps it from player ships within 130). They are followed as given, and planned again on each fresh Spyglass scan and near their end. With no such route (a strait, a harbour) the ship runs straight away from the nearest threat, or 45 degrees to either side, for 12 to 48 tiles of clear water, re-planned every 1.5 s; with land every way it stops rather than keep a heading that may lead at the threat.
- **Leaving:** after 6 s with no player ship (`EVADE_CLEAR_S`) the phase is `sail` again. Each sighting stays a 100-tile hazard for 120 s, no spot within 100 tiles of it is picked, and a dock near it is scored 450 tiles worse.
- **Exception:** a ship already on `to_dock`, within 140 tiles of a dock that lies away from every threat (and at least 75 tiles from each), finishes the run for the dock instead of diverting.
- Separately from the runner, the proxy's player-ship alarm (`harness/boat_alarm.py`) rings in the room for the same sightings.

### 6.6 Patrol

With no Fishing Spot to track, the runner picks one waypoint at a time: 180 to 420 tiles away in one of 16 directions, in water with at least 24 tiles of clearance, between `y = 140` and `y = 3920`, outside every hazard, and as far as possible from its last 24 patrol positions. A waypoint no route reaches is counted as visited and another is picked.

### 6.7 Stalls and `stuck_at_sea`

- **A helm stall** is a move command with no tile of progress for 1.6 s, a server impact line ("You impact", "run aground", "Ar, we've stopped", "cannot move", "something is blocking"), or a turn the server does not confirm within 1.1 s. The helm stops, marks the water ahead blocked, backs off (first opposite to the move for 1.1 s, then sideways toward the more open side for 1.4 s, 0.6 s longer each time; a direction refused here, or shut, is passed over for one with room), and the route is planned again.
- **Six stalls without the ship getting clear** (`STALL_ABORT_LIMIT`; the count starts again once the ship has moved 8 tiles from the last stall, or moved at all 8 s after it) give the leg up. What follows depends on the phase: a spot is given up; a corpse is left; an escape is planned afresh; a Castaway delivery is planned once more and called off the second time; on the way to a dock the runner docks if the Dockmaster is in view and otherwise ends the run.
- **The run ends `stalled`** (exit 1) with a `stuck_at_sea` juncture, the ship stopped, when: four patrol legs in a row are given up with the ship less than 8 tiles from where each began; a leg to a dock is given up with no Dockmaster in view; or no friendly dock can be sailed to (at once when no water connects to one; after 60 s of asking every 5 s when water connects but no route is found).
- The agent gate's daily budget running out at sea also posts `stuck_at_sea` (section 13.1).

---

## 7. The helm (`harness/boat_ctl.py`)

- The helm turns a waypoint into the stock ship commands, said as ASCII speech like the Razor hotkeys: `[Forward`, `[ForwardLeft`, `[ForwardRight`, `[Left`, `[Right`, `[Backward`, `[BackwardLeft`, `[BackwardRight`, `[TurnLeft`, `[TurnRight`, `[Stop`. It reads the ship's position, facing and speed from `world.boats` (`0xF6`), with the facing of a stationary turn from the multi's graphic (`0xF3`).
- Prom Night sails about 6.23 tiles/s forward and 3.05 tiles/s sideways or astern (`docs/BOATING.md`). The bow is turned toward the waypoint on legs of 18 tiles or more when the nearest shore and the nearest hard hazard's edge are both at least 12 tiles off (`TURN_CLEARANCE_TILES`), another ship's origin at least 16 (`HULL_TURN_R`), and no stall is counted; otherwise the ship strafes or backs toward it without turning. With our ship's hull known (`harness/hull.py`) the turn is instead checked tile by tile against land, other hulls and spot props.
- The same check goes before every move. A direction with no room is slid past at 45 degrees; where that is shut too, the hull is threaded through by single tiles and turns to a point 12 to 42 tiles along the route (`HullRoom.thread`); only when no thread is found does it count as a stall.
- A command is sent once and not repeated while the ship moves as asked; it is said again after 8 s when the ship has not moved for 1 s.
- `[Stop` is said only at a route's last waypoint, 2 tiles early when running `[Forward` at 4.5 tiles/s or more; waypoints on the way are passed within 8 tiles without stopping. The ship counts as stationary after 0.6 s without movement.
- During a server silence nothing is sent and no stall is counted (section 13.4).

---

## 8. The spot cycle (`harness/fishing_spot.py`)

### 8.1 Spyglass and ship UI

- Every tick at sea (not in `dock`, not with a captcha pending) at most one upkeep packet goes out: the Spyglass (`0x14F5`) is used again when its gump `0xAC42384C` is gone (retry after 5 s), Continuous Search is turned back on with button `12`, and a missing ship hotbar is brought back with `[ShipHotbars` (`0x492824C5`) or `[AbilitiesHotbar` (`0x69C42589`), tries 8 s apart and doubling to 5 minutes.
- Continuous Search rescans every 6 s. Each scan lists Fishing Spots, NPC ships and player ships with a distance and one of eight compass words; positions estimated from a row are measured from where the scan was made (`world.spyglass_scan`).

### 8.2 Picking and tracking a spot

- Spot rows are those with icon `28837`. Skipped: a spot within 28 tiles of one of the last 18 spots visited or given up, within 100 tiles of a player-ship hazard, or within 20 tiles of an NPC ship or another hull. The nearest of the rest is picked.
- The row's **Track** button (`100 + row`) is clicked after a person's reaction time (lognormal, median 1.9 s, clamped to 0.65 to 4.8 s; the user's own Track clicks: median 2.25 s, 0.38 to 5.15 s, n=26 in `20261230_181501` and `_205751`). The wait never blocks the tick; at most one Track click per 2.5 s.
- The server answers with the tracking arrow (`0xFF` sub `0x1A`, `world.tracking.arrow`), which carries the spot's exact tile. The runner plans a route to a **standoff** 6.5 to 10.5 tiles from the spot's centre (7.5 preferred), never closer than 5: the spot's props are solid.
- On the way, a spot at least 40 tiles nearer than the tracked one is tracked instead. A spot no route reaches is put among the visited ones.
- **Spots on the way:** while sailing to a dock that is not urgent or to a Castaway's town, more than 35 tiles from it, a spot that costs at most 95 tiles of detour and does not leave the ship more than 25 tiles farther from the destination is fished first.

### 8.3 Fishing

- The ship stops at the standoff, or earlier when a prop is within 12 tiles of Logan and the ship within 9.5 tiles of the spot. Logan walks to the deck edge nearest the spot.
- Mariner's Fortune on the abilities hotbar is pressed whenever it reads Ready.
- **A throw** is a double-click on the nearest spot prop within 12 tiles (Chebyshev) of Logan's own tile: the server measures from the character, not the ship. Throws are a flat **3.55 s** apart: the server refuses a click up to 3.50 to 3.52 s after an accepted throw (about 3,019 refusals in `20261230_181501`, `_205751`, `_215327`, `_233551`) and none later (`#17471`). "Someone is currently fishing that spot" and "You must wait to perform another action" push the next throw 0.65 s out.
- **"You must be closer to that fishing spot"** (or the props in view but beyond 12 tiles): Logan takes up to 6 deck steps toward the prop; when that does not bring him nearer, the ship moves to a standoff 5 to 7.5 tiles from the centre, or 3 tiles straight toward it, and fishing resumes once it has moved, stalled or spent 20 s. The third refusal at the same spot gives the spot up.
- A ship that drifted more than 12.5 tiles from the spot with no prop in reach sails back to the standoff.
- **Fished out** is the server's "You have completely fished out that location.", or the props gone after at least one throw. The spot is counted, the corpses are looted, the pack is cut and dumped, a corpse out of reach is fetched, a Castaway is taken aboard or delivered, and the phase returns to `sail`. A spot with no prop at all 6 s after arrival is left uncounted.
- Net breaks are counted from "fishing net has broken".

---

## 9. Loot, nets, fish, the Hold

### 9.1 Corpses

- Sea-monster corpses (non-human) within 10 tiles are looted with the ship stopped: Logan walks the deck to within 2 tiles, opens the corpse and takes everything in it, Special Fishing Nets, doubloons and gold first.
- Every item moves by one paced drag-drop (`boat_dock.paced_drag_drop`): lifts at least 0.68 s apart, no drop after a refused lift, a lift refused for coming too soon tried again (3 lifts in all). The server refuses a too-early lift 0.04 to 0.07 s after it, and returns a refused drop to its origin within 0.17 s.
- **A tick's budget** is 3 drag-drops or cuts, none started later than 2.0 s into the tick, so the stop key, the gate, staff, sustain and evasion are looked at between a few items. The rest goes on next tick.
- An item whose lift is refused on 3 passes is left; a corpse that will not open after 3 tries is left.
- **A corpse out of deck reach** (within 20 tiles) is fetched in `loot_corpse`: a short straight shift of the hull when the line is clear, else a routed approach beside it, then the deck walk. It is given up after a bounded number of tries (5 to 10 by case), on a stall, or when there is no way beside it. Corpses on our own deck are reached by the deck walk only.
- With a reason to dock for good, corpses are left.

### 9.2 Net names

All nets share graphic `0x0DCA`, and hue decides nothing: "special fishing net" and "special fishing net : N" are special; "fishing net", "exceptional leather fishing net", "exceptional bronzehide fishing net" are crafted (`#17467`). A container packet carries no name, so the runner asks for the names of unnamed single nets in the backpack and the Hold, and of unknown gear in the backpack, as the client's hover does (`actions.item_query`, 5 serials a query, at most 3 queries every 5 s, each serial once). An unnamed single net is not counted as special, and counts as a crafted net only when it lies directly in the backpack, where its name is asked for; an unnamed stack is special, because crafted nets do not stack.

### 9.3 Exotic fish

With scissors in the pack (and without `--no-cut-exotic`), each exotic fish in an opened container (the graphics of the user's `Cut Exotic Fish.razor`, `fishing_spot.EXOTIC_FISH_GRAPHICS`) is cut: scissors double-clicked, the fish targeted with the cursor that click raised. A fish still whole after 3 cuts goes to the Hold as it is. Without scissors the whole fish go to the Hold.

### 9.4 The Hold dump

With the ship stopped and Logan within 2 tiles of the hatch, the top level of the backpack is moved into the Hold by an allowlist (`fishing_spot.HOLD_LOOT_GRAPHICS`, after the user's `Dump Loot to Hold.razor`): Special Fishing Nets, raw fish, crabs and lobsters, fillets and steaks, gold, doubloons, gems, spell scrolls, maps and bottles, leather, ingots, arrows and bolts, seeds, orbs, research materials; anything named "unidentified"; and anything taken from a sea corpse this run. Kit is never moved: spyglasses, repair kits, scissors, bandages, potions, the weapon, runebooks, the codex, rope, the food tray, bags. Everything goes into the Hold itself.

The dump runs when a spot is fished out, after a fight, beside a Dockmaster, and for a heavy pack. The Hold is opened before its contents are counted: its live name is plain "ship's hold", so an unopened Hold is unknown, not empty. Crossing the East-West ocean wrap loses the contents from the world model; the Hold is then opened again at the next Fishing Spot, and until then the nets and items it last held go on counting toward the bank triggers.

### 9.5 A heavy pack

A normal kit weighs 65 to 148 stones of 450, and one unique catch can weigh 198.4 (a Barracuda, `docs/BOATING.md`). When the backpack is within 200 stones of its cap [INFERENCE: the margin is a tuning value] the ship stops and the whole pack is cut and dumped, a few items a tick. Only a pack still that heavy 3 s after the unload sends the ship to a dock; one still heavy after the Shipping Crate docks the ship for good.

---

## 10. Combat, sustain, repair (`harness/fishing_combat.py`)

### 10.1 Target pick

- **Candidates** are attackable mobiles within 14 tiles of Logan (the weapon's reach plus the 4 tiles a deck walk can close). Never a player, a human-bodied mobile, a blue, green or invulnerable one, a Castaway, anything riding another ship or named like an NPC ship's crew, or a land mob at `z >= 0` off our ship.
- **Order:** one the weapon reaches before one it does not; then termites (they chew the hull: `-19` to `-181` Hull per bite in `20261230_181501`), then sea serpents, then leapers, crawlers, daemons, krakens, crabs and elementals, then the rest; a boarder before a swimmer; the weaker before the healthier; the nearer.
- **Reach:** the Trident and the Harpoon reach 10 tiles from the deck (1,157 swings aboard in the four captures, none farther; `#17466`).

### 10.2 The fight

- The ship stops, war mode goes on, and the attack is sent, again every 2.5 s and at once for a new target. A target beyond 10 tiles gets a deck walk of up to 4 steps toward it, at most every 2 s.
- **A monster off our ship** with no damage either way for 20 s is left alone for 120 s, and the phase the fight interrupted goes on. The ignore is lifted when the monster boards, comes within reach after having been outside it, or is within 14 tiles while Logan loses hits.
- **A boarder** is fought with the ship stopped for as long as Logan damages it. With a reason to dock, the ship sails for the dock 60 s after the last damage dealt, the attack kept up under way. A boarder nothing has hurt for 180 s is itself a reason to dock for good; when it dies or leaves, that reason is dropped.
- **With a dock to reach** (`to_dock`, `castaway`, or any reason to dock for good) only boarders are fought; a fight with a swimmer is broken off at once.
- After a fight the runner leaves war mode (in war mode a double-click on a Dockmaster would attack it), loots, and returns to what it was doing.
- The 20 s, 120 s, 60 s and 180 s are tuning values no capture grounds [INFERENCE].

### 10.3 Sustain

One action per tick at most, 0.55 s apart, in this order:

| # | When | Action |
|---|---|---|
| 1 | Poisoned | Cure potion |
| 2 | 30 or more hits missing, potion cooldown (10 s) over | Heal potion |
| 3 | 50 or more hits missing, Chivalry 95 or more, 31 s since the last | `[Holylight` |
| 4 | Any hits missing, no bandage at work | Bandage on self: the double-click, then its own target cursor answered with Logan |
| 5 | Neither Trident nor Harpoon in hand | Equip one from the pack |
| 6 | 5 or more stamina missing | Refresh potion |
| 7 | No food buff | Food tray (`0x70D5`, `0x0991`, `0x0992`) |
| 8 | No Strength, Agility or Magic Resist buff | The matching potion |

A bandage takes 10.0 s from its begin line (cliloc `500956`) to its end line (n=40, `20261230_181501`). Sustain runs in every phase at sea, also during an evasion.

### 10.4 Ship repair

- Hull, Sails and Guns are read from the ship hotbar `0x492824C5`. The Ship Repair status is the text laid out at button `13` of the abilities hotbar `0x69C42589`; the first "Ready" in that gump is an ability's.
- Below **85% Hull**, else below 75% Sails, else below 75% Guns, with a repair kit in the pack and the status Ready: the kit is double-clicked, and on its gump `0x4BCB6173` reading "Ready for Repairs" the part's button is pressed (`2` Hull, `3` Sails, `4` Guns).
- A repair takes 10.3 to 11.1 s to land (n=7) and the hotbar reads Ready throughout, so no kit is opened for 14.5 s after a press. A kit gump on cooldown reads "Repair Cooldown <t> / Fray Remaining <t>"; the runner closes it (the server never refreshes it) and waits the shorter of the two, since the rest of the cooldown is dropped when the fray ends (n=6, `#17464`).
- Logan does not walk the deck while a repair is at work (`#11877`: a repair fails when the player is moved); the ship itself may keep moving (section 16).
- **Emergency hull retreat:** Hull below **45%** with no kit, with the kit on a stated cooldown, or with the hotbar not Ready is a reason to dock for good ("critical hull"): nearest dock, Shipping Crate, Dock Ship, home, end `restock`.

---

## 11. Castaways

- A Castaway is an invulnerable mobile labelled "castaway", on a spot's raft or already aboard. At most 2 ride at once (`#12656`).
- **When:** once the spot's spawn has been triggered ("Something emerges from the water", or a fight within 16 tiles of the spot; `#4431`), a Castaway at the spot is taken aboard before the last throw despawns it, and again when the spot is fished out.
- **Town:** read from the label, else by a single click as the stock client sends it, waited for 1.2 s. A Castaway bound for **Corpse Creek** is skipped. So is one at a spot whose town is still unknown after that click, and one already aboard whose town is still unknown after 3 clicks.
- **Boarding:** within 8 tiles of Logan (`#12655`; a deck walk, then one short hull nudge), the runner says `I will take thee` and waits 1.8 s for the Castaway on the ship's passenger list or on the deck. "Danger still lurks" means the spawn has not counted yet: the runner fishes on. Three failed tries skip it.
- **Delivery** (`castaway`): the nearest reachable Dockmaster whose name holds the town, never Corpse Creek's. Fishing Spots on the way are fished. With the Dockmaster in view and the ship within 14 tiles the ship stops, the pack goes to the Hold, and the Dockmaster is opened. By the wiki a double-click on a Dockmaster completes a rescue (`#4698`), but one works only within 6 tiles of her; from farther out her context menu is used, and that landed nobody in a dozen tries at Terran (2027-01-01). **All four rescues at lawful towns on record ended the moment the ship crossed one line off the town, its guard zone's**, so a Castaway still aboard after the dock stop is sailed to the town's landings, water inside that zone (`fishing_spot.CASTAWAY_LANDINGS`; seen for Terran, Anchor's Rest, Shelter Island and Prevalia, inferred for Horseshoe Bay, Outpost, Andaria and Cambria, none known for the other towns). The rescue is counted on "arrived home!" or when the Castaway has left the ship.
- **At that stop** a Shipping Crate goes out too when the Hold has items or there are Special Fishing Nets aboard.
- A delivery is called off (and the Castaway not tried again) when no route reaches the town's dock, the leg is given up at the stall limit twice, or the Castaway is still aboard after the town's dock and its last landing.
- A bank trigger does not pull the ship away from a Castaway waiting at the current spot, and a delivery to a lawful dock goes on through a non-urgent trigger: the crate leaves from there.

---

## 12. Dockmaster, Shipping Crate, docking, home

### 12.1 When the ship heads for a dock

| Reason | Then |
|---|---|
| Special Fishing Nets >= `--max-nets` (backpack plus Hold) | Shipping Crate, sail on |
| Hold items >= `--hold-cap` | Shipping Crate, sail on |
| Backpack still heavy after an unload at sea | Shipping Crate, sail on |
| `stop --after-trip`, or `--max-min` / `--max-spots` / `--max-crates` reached | Dock for good, end `done` |
| Agent gate: break due, or daily cap near | Dock for good, end `break_due` / `daily_cap` |
| Critical hull | Dock for good, end `restock` |
| Low supplies (section 4, without scissors) | Dock for good, end `restock` |
| A boarder that takes no damage for 180 s | Dock for good, end `restock` |

The nets trigger alone lets the ship fish spots on the way until it holds `--max-nets` + 4; every other reason goes straight to the dock.

**Which dock:** the friendly Dockmaster (facet 0, not Corpse Creek) with the lowest score that a route reaches: distance to its approach water, minus 25 for an owned and 15 for an allied one, plus 450 for each remembered player ship within 160 tiles of it.

**Passing a dock:** in `sail` or `to_spot`, within 11 tiles of a friendly Dockmaster that is in view, with at least 1 Special Fishing Net or 20 Hold items, the ship stops and sends a Shipping Crate, at most once per dock every 60 s.

### 12.2 At the dock

- **Arrival:** the route ends on sailable water near the Dockmaster, within 11 tiles (Chebyshev) of it where there is such water. `to_dock` becomes `dock`, and the ship stops, as soon as the Dockmaster is in view and Logan is within **11 tiles** of it. A route that ends farther than 12 tiles out is followed by one to tighter water.
- **A listed dock with no Dockmaster:** when the ship has arrived and no Dockmaster is in view, or the crate helper finds none within 18 tiles, the dock is left out for the rest of the run (job event `dock_without_dockmaster`) and another is picked from `sail`; nothing is tried at the empty place. `pub_sunken_city` (open water, live 2026-12-31) is hidden in the seed; the other seed rows are unchecked.
- **Opening the menu:** as in section 5: a double-click only within 6 tiles and out of war mode, otherwise the context menu, which opens the gump from up to 18 tiles. The gump's buttons have a shorter range than the gump: on "That dockmaster is too far away." Logan walks to the rail facing the Dockmaster and the hull is nudged toward it, up to 3 tries.
- **Order at a stop:** the pack is cut and dumped; the Hold is opened if it never was; the **Shipping Crate** button (`8`) is clicked unless the Hold is known to be empty; then either the ship sails on (`sail`) or **Dock Ship** (`7`) follows at once.
- **Shipping Crate replies:** the confirmation counts a crate (`crates`, the `shipping_crate` job event). "Your ship's hold does not have any items capable of being transported to your house." is no crate and no error. "You must wait ..." is waited out. A reply about missing gold is read as no crate [INFERENCE: that line has never been captured]. One crate per stop; a crate that failed where the ship need not dock is tried twice, and if the trigger still holds and nothing was shipped the ship is docked for good.
- The server re-sends the Dockmaster gump after every reply but "too far away"; the runner closes it, so no later click answers a gump of a Dockmaster left behind.
- **No launch cooldown follows a Shipping Crate:** the ship never left the water.

### 12.3 Dock Ship and the way home

- Dock Ship waits out "not been stationary long enough" (5 s out of combat, 10 s after combat: `#11892`) and is confirmed by "You dock the ship at the dockmaster." or by the ship gone from the world. It is tried up to 3 times; a third failure ends the run as an `abort:` with the ship afloat.
- Logan then recalls with his own runebook to `Logan's House`, and at home the unpack of 12.4 runs. Possible staff is looked for after each of these steps. A recall that fails ends the run as an `abort:` with the ship already docked.
- The run ends there. Its end reason is `done` (finish requested or a shift limit), `break_due`, `daily_cap`, or `restock` for everything else.

### 12.4 Home unpack and restock (Logan's House)

Logan first walks to the home landing tile (`homes.json` `landing`, `3575, 3251`) when he stands elsewhere in the house: the dropoff's stockpile and the shelf are in reach from there. Then `boat_dock.unpack_home_shipping_crates`, then the Storage Shelf:

1. Every Shipping Crate within 3 tiles of the crate tile `3573, 3249` is opened, with the pouches in it.
2. **Special Fishing Nets**, from the backpack and the crates, go into the pouch `0x74D47288` (`homes.json` `Logan Wolf.fishing.special_nets_pouch`; found by its contents if replaced) in the house chest `0x4AE0DD2C`. Crafted nets stay in the backpack. Nets are named before they are classed.
3. **Gold** (`0x0EED`), **doubloons** (`0x0F33`) and bank checks go from the crates straight onto the Bank Deposit Safe (`0x431E86F5`).
4. In batches that keep the backpack 35 stones under its cap, at most 8: the remaining crate items into the backpack; whole raw fish carved by double-click (`0x09CC..0x09CF` to fillets `0x1E1C`, `0x1E1E` to steaks `0x097A`; live `20261231_121419`); exotic fish cut with scissors; then the dropoff of `homes.json` (`harness/dropoff.py`: the seven tomes, the Resource Stockpile `0x62645C82`, the Bank Deposit Safe, the Magic Item Recycler, the Storage Shelf's Resupply, the chest). One carve, cut and dropoff pass runs even with no crate present.
5. The Storage Shelf (`0x6CEB65CD`) takes the spare supplies back (Restock) and hands out the loadout (Resupply): spyglasses, crafted nets, repair kits, potions, bandages, food.

An item the server refuses stays where it is and is named in the log; a failure of the unpack or the shelf is logged and does not stop the run.

---

## 13. Rails

### 13.1 The agent gate

The gate (`harness/agent_gate.py`) is read from every state.

| Gate | What the runner does |
|---|---|
| A break is announced | The voyage winds down: dock for good, home, end `break_due`. If the break is taken at sea and the gate runs again, the wind-down is dropped and the voyage goes on. |
| 15 minutes or less of the daily budget left | Dock for good, home, end `daily_cap`. |
| The break starts by itself within 20 s | `[Stop`, then nothing, so a held action never leaves the ship under way. Not in `dock`. |
| Paused, or on its break | Nothing is sent, `[Stop` included. At sea, an action the pause itself refuses is dropped with the rest of its tick, not sent when the gate reopens (`_TapIO.arm_gate`; the drop of a lifted item, and everything in `dock`, is waited out). When it reopens, the helm and the route start afresh: whoever held the gate may have moved the ship. |
| 45 s or less of budget left, at sea | `[Stop`, a `stuck_at_sea` juncture, end `abort: daily agent budget exhausted at sea` (exit 1). |
| Killed, or the budget spent | End `abort: agent gate closed (...)`. Nothing can be sent. |

The 15 minutes, 20 s and 45 s are tuning values [INFERENCE].

### 13.2 The harvest captcha

The rail is the lumber and mining runners' (`harness/data/loops/lumber.json`, `ANTICHEAT.md` §8.8 / §8.13): the real captcha gump is told from its decoys by its answer entry and reply button. No capture shows one during net fishing (`docs/BOATING.md`: 0 across 17 spots in `20261230_181501`).

- **Who answers** is the store's captcha mode, read at every captcha (the viz header sets it). `human` (the default): an urgent `captcha` juncture and a beep every 30 s until it is solved in the client. `auto`: the answer is read from the layout and sent after a person's solving time; an unreadable layout, more than 2 rejected answers, or 12 s with no verdict hand it to the human. A switch to `auto` while the human is waited for is picked up within a second.
- **Over** only on the server's "Captcha successful.". Unsolved for 600 s, the run ends `abort: captcha not solved within 600 s`.
- **While one is open, stopped:** throws, loot, cuts, the Hold dump, name queries, Spyglass and hotbar upkeep, fights, Dockmaster clicks. The ship is stopped once.
- **While one is open, still going:** cure and heal potions, `[Holylight`, the refresh potion; the hull's repair (not sails or guns); evasion of player ships and the NPC-ship dodge through the helm; and a critical hull's run for a dock. A bandage only in `auto` mode: its target cursor would come up in the client the user is clicking in.
- In `human` mode, a player ship near, an NPC ship within 25 tiles, lost hits or a monster in reach raises one more urgent `captcha` juncture that says so.

### 13.3 Staff

Every event of the run passes one sink, whichever wait loop polled it (also inside the dock, dropoff and shelf helpers), and the speech guard (`harness/speech_guard.py`) scans it on every tick and about once a second inside the longer waits: a mobile with a staff mark come into view, or a line that is itself a staff check or is said by one sighted this run. On a find the runner sounds the staff alarm, posts `gm_suspected` (unless one is open) and an urgent `staff_speech` juncture per line, says `[Stop`, and ends the run: `staff_hold` at sea, `abort: staff suspected: ...` ashore (both exit 1). It does not answer; the Seer and the user take it from there (`docs/OVERSEER.md`).

### 13.4 World saves and server silence

- A world save lasts 2.9 to 3.7 s (n=91, `#17469`) and the server answers nothing until it ends. Every wait for a reply in the dock helpers (menu, gump, crate, Dock Ship, container opens, name queries, lifts) holds through a save and resumes after it, so a save is not read as a refusal.
- When the server has been silent for more than 2 s (`movement.server_quiet_s`), the helm sends nothing and counts no stall; when the server speaks again the helm starts afresh, so a turn sent into the silence is not taken for a refused one.

### 13.5 Ship lost, death

- **Ship lost:** our ship absent from both `world.boats` and `world.items`, or Logan more than 8 tiles from it, for 1.0 s. The run ends `ship_sunk` with an urgent juncture and a job event, and sends nothing more. The runner cannot tell a sinking from being taken off the ship; the juncture says where Logan is. Not judged while the gate holds the runner; a ship gone over the user's pause, or never found within 10 s of the start, ends the run as an `abort:` instead.
- **Death:** an urgent `death` juncture, end `dead`. Nothing is done for the ghost or the ship.

---

## 14. How a run ends

### 14.1 End reasons

The runner's last log line is `fishing finished: {...}` with the run's summary, `end_reason` among it; the task's end juncture carries it in its `tail`. A failed run adds `ABORTED: <reason>`, which becomes the `task_failed` summary.

| `end_reason` | When | Exit | The Seer sees |
|---|---|---|---|
| `done` | Docked and home after `stop --after-trip` or a shift limit | 0 | `task_done` |
| `restock` | Docked and home for supplies, a critical hull, a boarder, or a load that could not be shipped | 0 | `task_done` |
| `break_due` | Docked and home, or not launched, because a break is due | 0 | `task_done` |
| `daily_cap` | Docked and home, or not launched, because the daily budget is nearly spent | 0 | `task_done` |
| `dry_run_dock`, `dry_run_ashore` | A dry run reached its dock, or started ashore | 0 | `task_done` |
| `stopped` | Hard stop at sea (`ctl stop`), or Ctrl-C when run by hand | 0 | `task_failed` ("fishing stopped by the overseer"): the wrapper marks every task `ctl stop` ended as stopped, whatever its exit code |
| `out_of_supplies` | Short of supplies ashore after the resupply; not launched | 1 | `out_of_supplies`, then `task_failed` |
| `staff_hold` | Possible staff at sea or on the way home | 1 | `gm_suspected`, then `task_failed` |
| `ship_sunk` | The ship gone, or Logan off it | 1 | `ship_sunk`, then `task_failed` |
| `dead` | Logan died | 1 | `death`, then `task_failed` |
| `stalled` | Stuck at sea, or no dock reachable | 1 | `stuck_at_sea`, then `task_failed` |
| `abort: <why>` | Launch, recall or Dock Ship failed; stop or staff ashore; gate closed; budget out at sea; captcha timeout; no ship under Logan; the proxy connection failed | 1 | `task_failed` |

After an abort at sea the runner says `[Stop` once more if the gate is open and Logan is aboard.

### 14.2 Junctures posted (source `loop_fishing`)

| Kind | Severity | When |
|---|---|---|
| `gm_suspected` | urgent | Possible staff, with the staff alarm |
| `staff_speech` | urgent | Each line a possible staff member said |
| `captcha` | urgent | A captcha waits for the human; once more if a threat shows while it waits |
| `ship_sunk` | urgent | The ship is gone or Logan is off it |
| `death` | urgent | Logan died |
| `out_of_supplies` | attention | Not launching: short of supplies after the home resupply |
| `stuck_at_sea` | attention | Four dead patrol legs; no reachable dock; a stalled leg to a dock; the daily budget out at sea |

The task wrapper adds `task_done` or `task_failed` at the end.

### 14.3 Job events posted (`job_events`, job `fishing`)

`player_ship_evade` (count), `shipping_crate` (dock, crates so far, nets so far, `opportunistic`), `castaway_rescued` (town), `captcha` (mode), `ship_sunk` (why, phase), `out_of_supplies` (missing, counts), `stuck_at_sea` (why, phase; only for dead patrol legs), `staff_sighting`, `staff_speech`.

### 14.4 The episode row

One `episodes` row per run, loop `fishing`, written however the run ends:

| Field | Meaning |
|---|---|
| `t_start`, `t_end`, `duration_s` | Wall time of the run |
| `ship`, `launch_dock` | `--ship`, `--dock` as given |
| `end_reason` | Section 14.1 |
| `spots` | Spots fished out |
| `serpents`, `kills` | Sea serpents seen to die, and every mobile seen to die |
| `special_nets` | Increase of Special Fishing Nets in backpack plus Hold |
| `crates` | Shipping Crates sent |
| `castaways` | Castaways delivered |
| `evasions` | Times `evade` was entered |
| `repairs` | Repair buttons pressed |
| `net_breaks` | Nets broken |
| `stalls` | Helm stalls |
| `exotic_cut` | Exotic fish cut at sea |

### 14.5 The intent published for viz

Each change of plan is published to the proxy's state port (`Link.intent`; nothing reaches the server): `text`, `kind`, `target` `[x, y]`, and `loop: "fishing"`, `started`, `tally` (`spots`, `serpents`, `kills`, `special_nets`, `crates`, `castaways`, `evasions`, `repairs`), with `spot` (a dock or town name), `target_serial` (the monster fought) and `route` (the next 48 waypoints) when there are any.

`kind` is one of `travel`, `launch`, `sail`, `to_spot`, `fish`, `fight`, `loot_corpse`, `evade`, `castaway`, `to_dock`, `dock`, and at the end `done` or `stopped`. The viz shows the **Fishing job** panel while a fishing intent is current (`viz/src/fishingjob.ts`, `FishingJobPanel.tsx`: phase badge, spot, target, text, tally, elapsed time) and `MapGrid.tsx` draws the route and the target; the ship, Spyglass contacts and Fishing Spots on the map are `docs/BOATING.md`'s.

---

## 15. Not built

- **Launching from a Dockmaster that has no rune in DTF's two dock tomes** (one known only from `harness.db`): the run aborts before travel. Such a dock is still used for Shipping Crates and docking at sea. The decision "any friendly Dockmaster" stands.
- **Fishing Codex abilities `[Rouse`, `[Scourge`, `[Buoy`:** not sent (deferred by the user, 2026-12-30). Only Mariner's Fortune is pressed.
- **A cost for lawless waters:** routes do not avoid the Corpse Creek region; only its dock and Castaways bound for it are excluded.
- **A patrol tour with a 20-minute memory:** patrol picks one waypoint at a time and remembers its last 24 positions, with no clock.
- **A loot bag in the Hold for unidentified items:** they go into the Hold itself.
- **Reading "You have caught: ..." lines:** exotic fish are found by graphic in the backpack; anything else that is caught is dumped only if the allowlist or its name covers it.
- **Job events `hull_low` and `death`:** not posted. A low hull shows as repairs and, below 45%, as the `critical hull` dock reason in the log; a death is a juncture only.
- **`out_of_supplies` at sea:** the juncture is posted only ashore before a launch. At sea, low supplies dock the ship and the run ends `restock`; if the shelf cannot fill the loadout, the next run's launch check reports it.
- **Detecting or stopping Razor scripts:** the runner does neither; the user stops them before a shift.
- **Deck walks on another hull:** the deck tiles are Prom Night's (Medium Dragonship: bow, a 3-wide waist round the mast, stern; read from `0xF6` passenger positions 2026-12-31). `--ship` launches any ship by name, but on another hull type the deck walks use the wrong tiles.
- **Anything for a dead Logan or a sunk ship:** the run ends with its juncture; resurrection, salvage and the way home are the Seer's and the user's.

---

## 16. Open questions

1. **No live shift has run on this code.** The first should be short (`--max-spots 1`) and watched.
2. **Ship motion during a repair.** `#11877` says a repair needs the player to stay stationary for 10 s and fails if he is moved. The runner holds deck walks during a repair but lets the ship sail; whether a moving ship counts as moving the player is not captured.
3. **A captcha at sea.** None has been captured during net fishing, so the captcha rail is untested against the real thing there.
4. **The no-gold reply to a Shipping Crate** has never been captured; the pattern that reads it is a guess [INFERENCE].
5. **The home Shipping Crate item.** The unpack finds crates by the name "shipping crate" or a crate graphic within 3 tiles of `3573, 3249` (the tile the server named in `20261230_205751`); whether each crate click makes a new crate item, and whether it vanishes when emptied, is not captured.
6. **Friendly and infamous Spyglass hues** are ungrounded: every captured ship row is `2102` (NPC) or `1256` (unknown player).
7. **Ctrl-C in the middle of a drag-drop** can leave an item on the cursor. `ctl stop` does not: the stop key is read before each drag-drop.
8. **Tuning values no capture grounds** [INFERENCE]: the 200-stone heavy margin, the fight stall and ignore times, the boarder bounds, the 1.0 s ship-gone confirmation, the gate margins, the 2.0 s loot budget, the four dead patrol legs, the narrow-water cost, the escape's 0.75 keep-off.
