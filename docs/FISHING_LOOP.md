# FISHING_LOOP.md — Automated ocean ship fishing runner (plan & specification)

Status (2026-12-30): **Phases F1–F4 implemented & verified offline** (`ocean_nav.py`, `boat_ctl.py`, `fishing_spot.py`, `fishing_combat.py`, `boat_dock.py`, `loop_fishing.py`, `ctl.py` `TASKS["fishing"]`, `viz` `FishingJobPanel` + ocean route overlay, `.omp/skills/fishing-shift/SKILL.md`); ready for supervised single-spot live trial. Builds on `docs/BOATING.md`, `harness/dockmasters.py`, `harness/boat_alarm.py`, and the user's `Minimum Viable Pooner` Razor scripts.

---

## 1. Goal, character & confirmed policies (2026-12-30)

**Core objective:** Sail **Logan Wolf** aboard **Prom Night** (`0x753A1A16`, Medium Dragonship, crew `Yenene`, `Bess`, `Pyrena`) across Outlands oceans hunting Spyglass **Fishing Spots** with crafted **Leather Fishing Nets**, killing spawned **sea serpents** (8/8 dropped **Special Fishing Nets** in `20261230_181501`) and other sea monsters, cutting exotic fish to fillets, dumping loot into the Ship's Hold, rescuing **Castaways**, evading player & NPC ships, and safely reaching a friendly Dockmaster to send loot via **Shipping Crate** (`250 gp`) to Logan's House (`3573, 3249, 6`).

**Why survival dominates:** Sinking loses **100% of Ship's Hold contents and Pending Salvage** plus carries a 1% per-upgrade/crew Wayward Salvage risk (`#15962`, `#15969`). Conservative evasion, termite/hull repair, and banking at 8 Special Fishing Nets protect realized value.

### Confirmed operating decisions

| Area | Decision |
|---|---|
| **Character & ship** | Logan Wolf on **Prom Night**, launching from **any friendly Dockmaster** (DTF Guild House `BigDockEnergy` or any dockmaster in DTF's rune library tomes `'Public Dockmasters'` / `'Alliance Dockmasters 2'`, plus any `dockmasters` entry in `harness.db`). |
| **Mid-shift unload** | Sail to the **nearest friendly Dockmaster** → **Shipping Crate** (`button 8`, `250 gp`, **no launch cooldown**) and immediately sail back out. Only **Dock Ship** (`button 7`) + recall to Logan's House (`3575, 3251, 6`) when low on supplies or when the shift ends (`--after-trip` / stop / max trips). |
| **Bank triggers** | Sail to nearest friendly Dockmaster for a Shipping Crate when: **Special Fishing Nets ≥ 8** (`--max-nets 8`) **OR** **Ship's Hold ≥ 100 / 125 items** (`--hold-cap 100`) / backpack overweight. |
| **Exotic / aquarium fish** | **Cut with scissors** (`0x0F9F`) into raw fish fillets (matching `Minimum Viable Pooner - Cut Exotic Fish.razor`) to save hold slots and weight. |
| **Player ships (Orange / Red)** | **Sail away** (opposite bearing, `100t` waypoint, routing around islands & NPC ships) until clear on Spyglass for `6 s` (~`100–115t` total separation), keeping a `100t` / 2-min memory bubble so we stay outside Spyglass range without fleeing across the ocean. Friendly (Green) player ships ignored. |
| **NPC ships** | **Steer around** (maintain wide berth outside cannon range, ~22–28 tiles). |
| **Castaways** | **Rescue** (clear Fishing Spot sea-monster spawn first `#4431` → `Accept Escort` → sail to destination town Guard Zone / Dockmaster → resume). |
| **Script ownership** | **Runner owns everything natively** via `actions.py` (steering, Spyglass, net throws, combat, healing/potions, fish cutting, hold dumping, repairs, docking) — stop Razor `Minimum Viable Pooner` scripts during runner shifts so target cursors and double-clicks never collide. |
| **Existing rails (inherited)** | `speech_guard` (staff on sight/speech → immediate hold + alarm), `captcha` (`human` pause+beep or `auto` if a captcha ever occurs), `task_wrap` (`--after-trip` finishes cleanly at dock/home), `agent_gate` pause/kill, stock-client packet pacing only (`ANTICHEAT.md`). |

---

## 2. State machine

```mermaid
stateDiagram-v2
  [*] --> Prepare: at home or dockmaster (on land)
  [*] --> SailSearch: already onboard ship

  Prepare --> Launch: supplies ok (spyglasses, nets, pots, bandages, repair kits)
  Launch --> SetupShip: 0xC3F338D5 Launch -> [Embark, [ReadyCrew, [Reload, [ShipHotbars, [AbilitiesHotbar
  SetupShip --> SailSearch: Continuous Spyglass ON (0xAC42384C btn 12)

  SailSearch --> NavigateSpot: Spyglass Fishing Spot -> track (btn 100+i -> 0xFF 0x1A exact x,y)
  SailSearch --> EvadePlayer: Orange/Red player ship spotted
  SailSearch --> DeliverCastaway: Castaway aboard & spot cleared
  SailSearch --> NavigateDock: nets >= 8 OR hold >= 100 OR low supplies OR stop requested

  NavigateSpot --> FishSpot: within 10-12 tiles -> [Stop
  NavigateSpot --> EvadePlayer: Orange/Red player ship spotted

  FishSpot --> Combat: sea monster emerges / hostile mob in range (termite priority)
  FishSpot --> RescueCastaway: Castaway at spot (after spawn cleared)
  FishSpot --> OrganizeLoot: "completely fished out" -> cut exotic fish, dump to hold
  FishSpot --> EvadePlayer: Orange/Red player ship spotted

  Combat --> FishSpot: threat dead -> loot corpses (0x0DCA nets, doubloons, gold, gear)
  Combat --> EvadePlayer: Orange/Red player ship spotted

  RescueCastaway --> DeliverCastaway: Castaway aboard -> sail to listed town
  DeliverCastaway --> SailSearch: "arrived home!" -> Pending Salvage credited

  OrganizeLoot --> NavigateDock: nets >= 8 OR hold >= 100 OR low supplies OR stop requested
  OrganizeLoot --> SailSearch: continue voyage

  EvadePlayer --> SailSearch: clear on Spyglass >= 30s & no visual contact

  NavigateDock --> DockmasterUnload: within 14 tiles of target friendly Dockmaster -> [Stop
  DockmasterUnload --> SailSearch: Shipping Crate (btn 8) -> supplies still good & shift active
  DockmasterUnload --> HomeRestock: Dock Ship (btn 7) -> recall Logan's House (low supplies or shift end)

  HomeRestock --> Prepare: unpack crate / dropoff.py / restock supplies / recall launch dock
  HomeRestock --> [*]: shift complete (--after-trip or target met)
```

---

## 3. Subsystem design

### 3.1 Ocean map & ship navigation (`harness/ocean_nav.py`)

Land `pathfind.py` (tile-by-tile `0x02` walks) cannot drive a `5×12` ship multi across a `4730×4190` wrapping ocean. We need a dedicated ocean router built on `uomap.UoMap(0)`:

- **Navigability grid (cached to `harness/data/ocean_grid_f0.bin` or built once on startup):**
  - Covers `x ∈ [0, 4736)`, `y ∈ [0, 4200)` at 4×4 or 8×8 tile cells (`~592×525` blocks = ~310k cells, fast to build from `map0.uoo` + statics).
  - A cell is **sailable** if every tile in its clearance box is `WET` (`z == -5`) with no impassable land/pier/rock statics; compute a **distance-to-shore transform** (Chebyshev tiles to nearest non-water tile) so the router knows exact hull clearance!
  - **Prom Night footprint:** `5×12` tiles (`dx [-2..2], dy [-5..6]` when N/S, `dx [-6..5], dy [-2..2]` when E/W). Require ≥ `7`-tile clearance in open water (allows turning freely without clipping shore), relaxing to ≥ `4` tiles only within `20` tiles of a Dockmaster approach or tight Fishing Spot.
  - **East–West ocean world wrap:** connect `x = 0` ↔ `x = 4700` (exact wrap seam measured from `map0.uoo` & `20261230_181501`: `4699 → 31`) in A* neighbor expansion and heuristic so cross-seam paths are shortest-path automatically!
- **Dynamic hazard cost layer (recomputed on each Spyglass / world tick):**
  - **NPC ships** (in-view ship multis `!= ownShip` + Spyglass `npc_ship` contacts within 120 tiles): add high-cost repulsion field of radius **`26` tiles** around in-view NPC ships (and **`32` tiles** around Spyglass estimated NPC ship positions) so A* naturally arcs cleanly around cannon range without getting trapped.
  - **Player ships (Orange / Red):** soft repulsion radius **`100` tiles** (active & 2-min remembered); during `EvadePlayer`, pick an open-water waypoint **`100` tiles** away along the clearest navigable heading opposite the player ship and resume once clear of Spyglass for `6 s`.
  - **Lawless waters:** soft penalty on Corpse Creek lawless region unless delivering a Castaway there.
- **Patrol / search waypoints (when Spyglass shows 0 Fishing Spots):**
  - Generate an open-ocean patrol tour (cells with `shore_dist >= 25`, spaced `~220` tiles apart, skipping recently visited cells in the last 20 min) so the ship sweeps fresh water continuously rather than bouncing off coastlines.

### 3.2 Ship helm controller (`harness/boat_ctl.py`)

Translates a desired waypoint `(wx, wy)` (or stop/turn request) into stock C2S `[`-steering commands (`actions.say_ascii` / `actions.say_unicode`) driven by live `S2C 0xF6` feedback (`world.boats[own_ship]`):

- **Heading & turning:**
  - Prom Night moves fastest **forward** (`6.23 tiles/s` vs `3.05 tiles/s` strafe/diagonal/reverse).
  - Choose hull facing (`0`=N, `2`=E, `4`=S, `6`=W) aligned to the primary axis of the next path leg (`>= 20` tiles), issuing `[TurnLeft` / `[TurnRight` only when turning saves time AND `shore_dist >= 7` (wait for `0xF3` multi-graphic update confirming the turn).
  - For minor course corrections, fishing-spot positioning (`10–12` tiles), or dodging an NPC ship, use `[ForwardLeft` / `[ForwardRight` / `[Backward` without wasting a turn.
- **Closed-loop stall & block recovery:**
  - Watch `world.boats[own_ship]` position + `t` on every `0.25 s` tick.
  - If commanded to move and `(x, y)` does not advance for **`1.5 s`** (blocked by an uncharted static, fishing-spot debris, another ship, or shoreline):
    1. Issue `[Stop`,
    2. Mark that tile/direction temporarily blocked in local nav state (`60 s`),
    3. Back off 3–5 tiles (`[Backward` or opposite strafe) or turn 90°, then replan A*.
- **Clean stopping (`[Stop`):**
  - Issue `[Stop` 2 tiles early at cruising speed (`6.2 tiles/s`) and confirm no `0xF6` motion for `0.6 s` before fishing, repairing, or docking (remember docking requires stationary `5 s` out of combat / `10 s` in combat, `#11892`).

### 3.3 Launch, Dockmaster & Shipping Crate (`harness/boat_dock.py`)

Uses `harness/dockmasters.py` + `harness/places.py` (`rune_libraries.json`) + `harness/escape.py`:

- **Launching from any friendly Dockmaster (`--dock <name|id|dtf|auto>`):**
  - If at Logan's House (or elsewhere on land): recall to DTF Guild House (`DTF Loot Chest` / `DTF Inside` in Logan's Rune Tome `0x444AB1F3`).
  - If launching from `dtf` (`BigDockEnergy` at `4156, 1425`): exit the guild house via self context menu → **Eject** (`0xBF` sub `0x13`/`0x15`, cliloc `1060673`, teleports from `(4134, 1429)` to `(4140, 1453)` outside the front steps), then walk around to NE shore `DTF_LAUNCH_STAND` (`4156, 1419`).
  - If launching from any other dockmaster in DTF's `'Public Dockmasters'` or `'Alliance Dockmasters 2'` tomes: use `escape.recall` from the DTF library tome to land right beside that Dockmaster!
  - Double-click the Dockmaster mobile (within 18 tiles) → open gump **`0xC3F338D5`** → locate `Prom Night` row → click **`Launch` (`button 10 + i`)**.
  - **3-minute post-travel launch cooldown (`#4868`):** if server responds `"You have traveled too recently and must wait another …"`, parse the remaining seconds, wait cleanly (still watching `speech_guard` / PKs), and retry `Launch`.
- **Post-launch ship startup (matches `Minimum Viable Pooner - Boat Startup.razor`):**
  - Send `[Embark`, `[EmbarkFollowers`, `[recallBoarding`, `[Reload`, `[ReadyCrew`, `[ShipHotbars`, `[AbilitiesHotbar` with human-like `0.3–0.5 s` gaps.
  - Open Ship's Hold (`0x3EB9` hatch on bow) once so `StateStore` knows its contents and any unidentified-loot bag inside it.
  - Use Spyglass (`0x14F5`) and ensure **Continuous Search** (`button 12` on `0xAC42384C`) is enabled.
- **Mid-shift Shipping Crate (at nearest safe friendly Dockmaster):**
  - Pick nearest non-lawless friendly dockmaster from `dockmasters.load_dockmasters(mem.con)` (preferring `owned` / `allied` when within similar distance, or any `public` dock).
  - Approach within `14` tiles of the dockmaster's `(x, y)` (water tile closest to dockmaster), `[Stop`, dump remaining backpack loot to Ship's Hold first!
  - Double-click the Dockmaster mobile → gump **`0xC3F338D5`** → click **`Shipping Crate` (`button 8`)** → verify system line `"You pay 250 gold to have your ship's hold contents transported to your house..."` (also handles `"You must wait N seconds..."` combat/stationary delay by waiting and retrying).
  - Check supplies (spyglasses, leather nets, repair kits, bandages, potions) and `--after-trip`/shift limits:
    - **If supplies OK & shift continues:** sail straight back out into `SailSearch` (**0 launch cooldown!**).
    - **If low on supplies or shift ending:** click **`Dock Ship` (`button 7`)** (wait out stationary 5 s / combat 10 s timer if prompted), confirm `"You dock the ship at the dockmaster."`, then recall to **Logan's House** (`3575, 3251, 6`).
- **Home unpack & restock (`Logan's House` at `3575, 3251, 6`):**
  - Call `boat_dock.unpack_home_shipping_crates()` (both at home-start and after docking/recalling home):
    1. Open all home Shipping Crates (`0x0E3D`) on `(3573, 3249, 6)` and any nested pouches inside them.
    2. Deposit looted **Special Fishing Nets (`0x0DCA`, non-leather)** from backpack and crates into the **Special Fishing Nets pouch (`0x74D47288`, `homes.json` `Logan Wolf.fishing.special_nets_pouch`, auto-discovered by contents if replaced)** inside the main house chest (`0x4AE0DD2C`), leaving crafted leather nets in the backpack.
    3. Drop **Gold (`0x0EED`)**, **Doubloons (`0x0F33`)**, and **Bank Checks** directly from Shipping Crates onto the **Bank Deposit Safe (`0x431E86F5`)** (zero backpack weight).
    4. In weight-safe batches: lift remaining Shipping Crate items (uncut fish, raw crabs/lobsters/fillets, maps, scrolls, gems, magic items, rares) into backpack → **carve whole raw fish** (`0x09CC..0x09CF` raw large fish → `0x1E1C` raw fish fillet; `0x1E1E` raw fish → `0x097A` raw fish steak) via double-click (`0x06`) and **cut exotic fish** (`EXOTIC_FISH_GRAPHICS`) with scissors (`0x0F9F`) → run `dropoff.py` (all 7 tomes, **Resource Stockpile `0x62645C82`**, **Bank Deposit Safe `0x431E86F5`**, **Magic Item Recycler**, `to_chest`, and **Storage Shelf `0x6CEB65CD` Resupply** for 5 spyglasses, leather nets, repair kits, potions, bandages, food).

### 3.4 Fishing Spot cycle, loot & exotic fish cutting (`harness/fishing_spot.py`)

Directly ports and improves on `Minimum Viable Pooner - Spyglass and Fish.razor`, `Dump Loot to Hold.razor`, and `Cut Exotic Fish.razor`:

- **Finding & locking exact Fishing Spot coordinates:**
  - Read Spyglass gump `0xAC42384C` rows with `tilepic 28837` (`hue 2603`), pick the closest spot that isn't on our recently-fished cooldown list and doesn't sit right next to a hostile NPC/player ship.
  - Click **`button 100 + row`** after a non-blocking humanized reaction delay (`Human.reaction("spyglass_track")`, lognormal median `1.9 s`, clamped `[0.65, 4.8] s`, matching the user's measured `0.38–5.15 s` / median `2.25 s` gump-to-click cadence) to trigger `S2C 0xFF sub 0x1A` (`world.tracking.arrow`), giving the **exact `(x, y, -5)`** tile — no compass-sector guessing!
- **Net throwing loop:**
  - Once within `10–12` tiles of spot center and stopped, locate a clickable Fishing Spot ground item (`0x70B9`, `0x70C1`, `0x7094`, `0x3421`, `0x3486`, `0x348E`, `0x34AC`, `0x34B0`, `0x683B`, `0x683E`, `0x683F`, `0x6BF9`, `0x99B1`, `0x1444`, plus `Minimum Viable Pooner`'s extra graphics `25769`=`0x64A9`, `18824`=`0x4988`, `28933`=`0x7105`, bedroll/horn/barrel/rowboat/basket/foliage/mushroom/rocks/swordfish).
  - Double-click the spot item every `~3.7–4.0 s` (matching the observed `3.59 s` cadence + small human jitter; pause `0.6 s` on `"Someone is currently fishing"` / `"You must wait to perform"`).
  - If `"You must be closer"` → nudge ship 2–3 tiles closer and `[Stop`.
  - Stop when `"You have completely fished out that location."` (or spot items vanish from view).
- **Looting & organizing after combat / spot completion:**
  - **Corpse looting:** on every `mobile_death` (sea serpent, termite, deep crawler, watery leaper, blood daemon, sand crab), dclick the corpse (nudge 1–2 steps on deck toward the gunwale if `dist > 4` and server says too far), query item names (`actions.item_query`), and lift **Special Fishing Nets (`0x0DCA`)**, **doubloons (`0x0F33`)**, **gold (`0x0EED`)**, maps/tomes/bottles/gems/unidentified gear/rares into backpack (and count Special Fishing Nets acquired!).
  - **Cut exotic fish:** find scissors (`0x0F9F` / `3999`) in backpack and cut any caught exotic fish matching `Cut Exotic Fish.razor`'s exact graphic set (`15106`, `15108`, `15124`, `17157`, `17606`, `28819..28845`, `44209..44260`, `47231..47285`, plus `"You have caught:"` newly-added backpack items) into raw fish fillets (`0x1E1C`).
  - **Dump to Ship's Hold (`0x3EB9`):** lift Special Fishing Nets, gold, doubloons, fish/fillets, leather, gems/reagents/stackables, and unidentified items (into hold loot bag if present, else hold root) so backpack stays light and clean, and Shipping Crate ships everything in one click!

### 3.5 Combat, sustain & ship repair (`harness/fishing_combat.py`)

Ports `Minimum Viable Pooner - Spyglass and Fish.razor` + adds ship/crew survival:

- **Target priority when `Something emerges from the water!` or any hostile mobile (`notoriety 3/4/5/6`, non-crew, non-castaway) is within 14 tiles:**
  1. **`a termite`** (HIGHEST priority — chews directly on ship hull for `-19` to `-181` Hull HP per bite!),
  2. **`sea serpent`** (primary loot target — 100% Special Fishing Net drop!),
  3. **`a watery leaper` / `a deep crawler` / `a blood daemon` / other sea monsters** (prioritize closest / attacking Logan).
- **Engagement:**
  - Verify harpoon (`0x79C1` / `31169`) or trident (`0x79C4` / `31172`) is equipped in left hand (re-equip from backpack if empty).
  - Enter warmode (`actions.war_mode(True)`) + `actions.attack(target_serial)`; step 1–2 tiles on deck if out of weapon range/LOS.
  - Ensure crew are on deck (`[ReadyCrew` if crew hotbar shows below deck) and optionally trigger Fishing Codex abilities (`[Rouse` / `[Scourge` / `[Buoy` when crew HP < 75%).
- **Self-sustain (every `0.25 s` tick, matching MVP Pooner):**
  - **Food:** eat `fish feast` / food tray (`0x70D5` / `"tray"`) when food buff missing.
  - **Stat buffs:** drink White (Strength), Blue (Agility), Black (Magic Resist) potions when buff absent.
  - **Stamina:** drink Red (Refresh) potion when `stam <= stam_max - 5`.
  - **Poison:** drink Orange (Cure) potion immediately when `self.poisoned`.
  - **HP:** Bandage self (`0x0E21`) when `hp < hits_max` and not bandaging; Yellow (Heal) potion when `hits_max - hp >= 30` (respecting 10 s potion cooldown); `[Holylight` when `hits_max - hp >= 50` and 31 s cooldown ready.
- **Ship repair:**
  - Read Hull / Sails / Guns % from Ship Status hotbar `0x492824C5` and repair readiness from Abilities hotbar `0x69C42589`.
  - When **Hull < 85%** (or Sails/Guns < 75%) and repair is `Ready` and a `ship repair kit` (`0x649E`) is in backpack: open Repair Kit gump `0x4BCB6173` (hotbar button `13` or dclick kit) and click `button 2` (Hull) / `button 3` (Sails) / `button 4` (Guns) — prioritizing Hull > Sails > Guns.
  - Emergency abort: if **Hull < 45%** and repair is on cooldown (or out of repair kits), abort fishing and sail straight to nearest friendly Dockmaster!

### 3.6 Castaway rescue

- If a `castaway` mobile (`notoriety 7`, label contains `"castaway"`) is at the Fishing Spot (or already aboard after restart; max 2 aboard per `#12656`):
  1. Finish fishing until spot fished out (clearing any sea-monster spawn first `#12655`).
  2. Single-click (`0x09`) to read destination town (`parse_castaway_town()`). **Skip `Corpse Creek`** (lawless town).
  3. Deck-walk / nudge within `8` tiles (`#12655`), say `"I will take thee"`, and confirm the castaway boarded `world.boats[own_ship].passengers` (retrying if `"danger still lurks"`).
  4. Route to the closest non-lawless Dockmaster serving that town (`boat_dock.pick_town_dock`), open the Dockmaster on arrival (`#12655` — completes rescue even where Guard Zones don't reach open water), and **piggyback a `Shipping Crate`** (`250 gp`, zero launch cooldown) whenever Hold has loot.
  5. Passing within `14` tiles of any friendly (non-lawless) Dockmaster in `sail` or `to_spot` with `>= 1` Special Fishing Net or `>= 20` Hold items also triggers an opportunistic `Shipping Crate` (`60 s` per-dock cooldown).

### 3.7 Safety rails, telemetry & Overseer integration

- **Runner entrypoint:** `harness/loop_fishing.py`, registered in `harness/ctl.py` `TASKS["fishing"]` so the Seer launches it via `./ctl.cmd --char "Logan Wolf" run fishing -- [args]` (plus a future `/skill:fishing-shift` skill matching `lumber-shift` / `mining-shift` / `aegis-shift`).
- **Telemetry & episodes (`harness.db`):**
  - Record each voyage as an `episodes` row (`loop = "fishing"`) with: launch dock, spots fished, sea serpents killed, Special Fishing Nets looted, doubloons/gold banked, castaways rescued, player-ship evasions, NPC-ship encounters, hull damage taken, repair kits / spyglasses / nets consumed, Shipping Crate count, duration, and end reason.
  - Post `job_events` for `player_ship_evade`, `castaway_rescued`, `shipping_crate`, `hull_low`, `death`, `ship_sunk`.
  - Publish live `intent` to proxy state port (`kind`: `"sail"`, `"fish"`, `"fight"`, `"evade"`, `"castaway"`, `"dock"`, `"restock"`, `target: [x, y]`, `phase`, stats) so the Viz `MapGrid` draws the runner's exact planned waypoint/route and a `FishingJobPanel` can display live trip progress!
- **Junctures (wakes Seer / user):**
  - `gm_suspected` (`speech_guard`), `captcha` (human mode), `ship_sunk` (urgent), `out_of_supplies` (no spyglasses, no leather nets, or no repair kits at house), `stuck_at_sea` (unrecoverable nav stall after backoff retries).

---

## 4. Phased implementation roadmap

| Phase | Scope | Deliverable & Verification |
|---|---|---|
| **F1 — Ocean Nav & Offline Helm** | `harness/ocean_nav.py` (map0 water/clearance grid, East–West wrap A*, NPC/player ship repulsion, patrol sweep) + `harness/boat_ctl.py` (closed-loop `[Forward`/`[Turn*`/`[Stop` helm state machine + stall recovery). | Offline unit tests (`harness/test_ocean_nav.py`) verifying real `map0.uoo` routes across open sea, islands, East–West wrap (`4699 ↔ 31`), NPC ship detours, and dockmaster approaches — zero network. |
| **F2 — Fishing, Combat & Loot Engine** | `harness/fishing_spot.py` (Spyglass spot selection + `100+i` tracking, net throws, corpse looting, exotic fish cutting, hold dumping) + `harness/fishing_combat.py` (MVP Pooner sustain/buffs, termite-first targeting, harpoon/trident attack, ship repair kit `0x4BCB6173`, Castaway escort). | Offline unit + mock-link tests (`harness/test_loop_fishing.py`) covering full spot cycle, termite priority, exotic fish cutting, 8-net bank trigger, and player-ship evasion. |
| **F3 — Dockmaster, Shipping Crate & House Restock** | `harness/boat_dock.py` (launch from DTF or any DTF-tome dockmaster, 3-min cooldown wait, `Boat Startup` macro sequence, nearest-dock Shipping Crate `button 8` + continue, Dock Ship `button 7` + recall home + crate unpack + `dropoff.py` + restock). | Offline tests for Dockmaster gump parsing, cooldown parsing, nearest-dock selection, and Shipping Crate/Dock flow. |
| **F4 — Runner Assembly, `ctl` & Viz Integration** | `harness/loop_fishing.py` main loop, `ctl.py` `TASKS["fishing"]`, `viz` `FishingJobPanel` + planned ocean route overlay, and `.omp/skills/fishing-shift/SKILL.md`. | Dry-run / supervised single-spot live trial on Prom Night (Launch → 1 Fishing Spot → Shipping Crate → Dock), inspect logs & viz, then graduate to full 8-net voyages. |

---

## 5. Open operational details to verify before F3/F4 live trials

1. **House supply & loot containers (confirmed 2026-12-31):** **5 spyglasses (`0x14F5`)**, **crafted leather fishing nets (`0x0DCA`)**, and **ship repair kits (`0x649E`)** all come from **Storage Shelf (`0x6CEB65CD`) Resupply** (`dropoff.py`). Looted **Special Fishing Nets (`0x0DCA`, non-leather)** go into the **Special Fishing Nets pouch (`0x74D47288`) inside the main house chest (`0x4AE0DD2C`)** (`boat_dock.deposit_special_nets_to_chest`).
2. **Unpacking Shipping Crates at home:** In `20261230_205751` we saw `"Shipping Crate tile for house located at (3573, 3249, 6)"` — capture one manual unpack of a Shipping Crate at `(3573, 3249, 6)` so we confirm its exact container graphic/serial behavior (does each `250 gp` click create a new wooden crate item on `(3573, 3249, 6)` that vanishes when emptied?).
3. **Fishing Codex active abilities (confirmed 2026-12-30):** Keep combat simple first (weapon + crew + MVP Pooner sustain; defer `[Rouse`/`[Scourge`/`[Buoy`).
4. **Harpoon vs. Trident (confirmed 2026-12-30):** Accept whichever of **trident (`0x79C4`)** or **harpoon (`0x79C1`)** is equipped or in backpack (never abort if only one is present).
