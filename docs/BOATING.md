# BOATING.md — Outlands boating & ship fishing (protocol, game systems, viz & runner gaps)

Grounded in live captures from **2026-12-30** (`logs/session_20261230_154500`, `164324`, `173243`, `181501`), live `/api/state`, client `multi.mul` / `map0.uoo` / tiledata, and Outlands Codex entries (`#3378`, `#4431`, `#4553`, `#4555`, `#4688`, `#4863`, `#4868`, `#8824`, `#11644`–`#11648`, `#11876`, `#11892`, `#12482`, `#12484`, `#12654`, `#12655`, `#13262`, `#13783`, `#15972`, `#17454`).

---

## 1. Session overview & character setup

Four substantive sessions on 2026-12-30 cover preparation, ship commissioning, first launch/dock, and a 42-minute ocean fishing voyage:

| Session | Duration | Highlights |
|---|---|---|
| `20261230_154500` | 20.0 m | Crafting & gearing (Tailoring `0x38920abd` / Crafting Queue `0x1b08af8e`, Storage Shelf `0xc0b1026d`, Resource Stockpile `0x6ece2abe`, Aspect Mastery `0x907fc735`). |
| `20261230_164324` | 9.5 m | Crafting Fishing Nets (`0xc11ca7db` "Fishing Net") and plate armor. |
| `20261230_173243` | 42.1 m | Dockmaster (`0xc3f338d5`), storing ship deed, 3-minute post-travel launch cooldown, inspecting/hiring crew (`0x0b493b43`), renaming ship (`Meeper Sweeper` → `SS Prom Night` → `Prom Night`), launching (`81` `0xF6` moves), readying crew, testing fishing & free-dock / dockmaster docking, vendor purchases (`0xfece3c0f`). |
| `20261230_181501` | 131+ m | Launching `Prom Night` at `+90.0m` (`4156, 1419`), sailing & spyglass-hunting **17 fishing spots** (`+90m`–`+132m`), crossing the ocean world wrap (`x 4699 → 31`), fighting fishing-spot sea monsters & NPC ship cannon fire, rescuing castaway `Kelsey` to Corpse Creek (`+1 Crew Contract` pending salvage), repairing hull/sails/guns, unlocking 2 Fishing Codex points. |

**Logan Wolf's boating/fishing build (observed live `20261230_181501`):**
- **Skills:** Cartography `120.0`, Fishing `102.9 / 120.0` (raising), Tactics `120.0` (100 base), Chivalry `120.0`, Focus `100.0`, Anatomy `80.0`, Healing `80.0`, Veterinary `17.1` (dropping).
- **Gear & supplies:** Harvest Aspect armor + `exceedingly accurate might harvest aspect trident` (`0x79C4`), `a blessed codex of fishing` (`0x2E78`, `mariners codex`), `agapite spyglass` (`0x14F5`, hue `2425`), 4× `exceptional leather fishing net` (`0x0DCA`), `special fishing net` stacks (`0x0DCA`, various hues), `ship repair kit` (`0x649E`), `adventurer's rope` (`0x14FA`, hue `2799`), `fish feast` (`0x70D5`), `a ship rune for: Prom Night` (`0x1F14`, hue `2933`), bandages (`0x0E21`), cure/heal/refresh/str/agi potions, trapped pouches (`0x0E79`).
- **Ship & Crew:** **`Prom Night`** (`0x753A1A16`), Medium Dragonship (`multi` `0x0C`–`0x0F`), Hull `3290`, Sails `2809`, Guns `2869`, Forward Speed `6.23/s`, Strafe `3.05/s`, Repair Cooldown `2m 29s`, Hull Repair `11.63%`. Crew (3/3):
  - `Yenene` (`0x0085A2ED`, Master Carpenter Lv 10: `-9% Repair Cooldown`, `+6% Hull Repair Amount`)
  - `Bess` (`0x0085A2EE`, Master Pilgrim: `+2.25% Movement Speed`, `-1.12% Wake Scalar`, `+0.3 Effective Fishing Skill`)
  - `Pyrena` (`0x0085A2EF`, Veteran Carpenter Lv 0: `+4% Hull Repair Amount`, `+1% Hull Max Hits`)

---

## 2. Wire protocol (boating & fishing packets)

### 2.1 `S2C 0xF6` — Boat Smooth Movement (Outlands V10/V12 widened) — **CURRENTLY UNHANDLED**

Verified across **5,800 / 5,800** packets in `173243` (81) and `181501` (5,719), **0 length mismatches**. When a ship moves, the server does **not** send `0x20`/`0x77` for passengers or `0xF3` for the ship multi or deck items; it sends only `0xF6`.

| Offset | Size | Type | Field | Notes |
|---:|---:|---|---|---|
| `0` | 1 | `u8` | `pid` | `0xF6` |
| `1` | 2 | `u16be` | `length` | Always `24 + count * 16` |
| `3` | 4 | `u32be` | `boat_serial` | Multi serial (e.g. `0x753A1A16` for Prom Night, or NPC/other player ships) |
| `7` | 1 | `u8` | `speed` | Step duration in **centiseconds (~10 ms units)** (observed `0x10`=16 → median `0.179s` ≈ Prom Night's `6.23 tiles/s`; `0x20`=32 → `0.337s`; `0x33`=51 → `0.531s`) |
| `8` | 1 | `u8` | `moving_dir` | Direction of travel `0..7` (0=N `(0,-1)` .. 7=NW `(-1,-1)`; 100% match with `(dx, dy)`) |
| `9` | 1 | `u8` | `facing_dir` | Ship hull facing: `0`=N, `2`=E, `4`=S, `6`=W |
| `10` | 4 | `u32be` | `x` | Boat origin X (widened from u16) |
| `14` | 4 | `u32be` | `y` | Boat origin Y (widened from u16) |
| `18` | 4 | `i32be` | `z` | Boat Z (always `-5` on ocean water; widened from i8) |
| `22` | 2 | `u16be` | `count` | Number of carried entities (0–26+ observed) |
| `24 + i*16` | 16 | struct | `entity[i]` | `serial (u32be), x (u32be), y (u32be), z (i32be)` — every mobile (player, crew, castaway, boarders) and item (deck components, corpses, blood) on the ship |

### 2.2 `S2C 0xF3` (`data_type == 2`) — Ship multis & components

Ships appear as `S2C 0xF3` items with `data_type == 2` and `z == -5`, using low `multi.mul` IDs (`< 0x60`) grouped in 4-facing quads (`base + 0/1/2/3` = N/E/S/W). Houses have higher multi IDs (`>= 0x110` observed) and `z >= -4`.

- **Prom Night (`0x753A1A16`, Medium Dragonship):** verified 100% across 5,573 moves:
  - `0x0C` ↔ `facing 0` (North, 38 pieces, `dx [-2..2], dy [-5..6]`)
  - `0x0D` ↔ `facing 2` (East, 39 pieces, `dx [-6..5], dy [-2..2]`)
  - `0x0E` ↔ `facing 4` (South, 39 pieces, `dx [-2..2], dy [-6..5]`)
  - `0x0F` ↔ `facing 6` (West, 38 pieces, `dx [-5..6], dy [-2..2]`)
- **Turning:** `[TurnLeft` / `[TurnRight` sends a fresh `S2C 0xF3` (`data_type == 2`) swapping the multi graphic to the new facing (and updating deck component positions).
- **Other ship multis observed:** `0x00..0x03` (small ship, 33 pcs), `0x04..0x07` (small dragonship), `0x10..0x13` (large ship, 43 pcs), `0x16..0x17`, `0x1E..0x1F`, `0x4C..0x55` (galleons / ships of the line, 75–93 pcs, up to `7×18` tiles).
- **`multi.mul` coverage:** `uomap.multi_components(id)` and `viz_server.multi_footprint(id)` already decode ship footprints (`0x0C` → 20 wall + 16 floor tiles; `0x4C` → 38 wall + 47 floor tiles).
- **Permanent deck components carried inside `0xF6` (Prom Night, East facing `0x0D`):**
  - `0x3E4B` (`tiller man`, stern `d=(-5, 0), z=-5`)
  - `0x0E7F` (`keg` / ship trash barrel, stern `d=(-5, 0), z=-7`)
  - `0x3EB9` (`hatch` / Ship's Hold container, bow `d=(+4, 0), z=-5`, label `[12/125 items]`)
  - `0x3EB1` / `0x3EB2` (`ship` planks, port/starboard `d=(0, ±2), z=-5`)
  - `0x02C6` / `0x02DD` (`Light Cannon (East)/(West)`, 3 port + 3 starboard)
  - `0x6DE5` / `0x6DE6` / `0x6DE7` (`status bar`, bow `d=(+4, 0)` at `z=45, 42, 39`, hues `150, 95, 2494` — overhead Hull / Sails / Guns bars, e.g. `Guns: 2869/2869`)

### 2.3 `S2C 0xFF sub 0x1A` — Spyglass quest arrow (already parsed, not visualized)

Clicking track (`button 100+i`) in the Spyglass gump emits `0xFF sub 0x1A`:
- `mode = 1` cancels the previous `arrow_id`.
- `mode = 0` sets the new arrow with exact world coordinates and label, e.g. `{'arrow_id': 5, 'serial': 0x00104A60, 'x': 4561, 'y': 320, 'z': -5, 'text': '[Spyglass] A Fishing Spot'}`.
- `harness/world/parsers.py:_p_quest_arrow` and `harness/world/state.py:TrackingState` already parse and store this in `world.tracking.arrow` (and `world.tracking.hits`), alongside system message `Destination set at (X, Y, -5).` and periodic `Distance to destination: N steps.` updates.

### 2.4 `S2C 0x90` (Map Details, 31 B) & `S2C 0x56` (Map Plot, 15 B) — **CURRENTLY UNHANDLED**

Clicking map (`button 200+i`) in the Spyglass gump opens an in-game map (`serial 0x4021F313`) with two pins (player + target) and prints `Destination marked at pin 2: (X, Y).`:
- **`0x90` (31 B, Outlands V10+ widened):** `pid(1) serial(u32) gump_art(u16, 0x139D) x1(u32) y1(u32) x2(u32) y2(u32) width_px(u32, 400) height_px(u32, 400)` — 500×500 tile viewport centered on the destination.
- **`0x56` (15 B, Outlands V10+ widened):** `pid(1) serial(u32) action(u8) pin_idx(u8) x_px(u32) y_px(u32)` — observed sequence: `action 5` (clear), `action 1` (pin 1 = player), `action 1` (pin 2 = center `200, 200` = destination), `action 7` (finalize/display).

### 2.5 C2S ship commands & combat shortcuts

- **`C2S 0x03` (ASCII speech — currently unhandled in `parsers.py`) & `C2S 0xAD` (Unicode speech):**
  - Steering (sent via `0x03` by Razor hotkeys in `173243`/`181501`): `[Forward`, `[ForwardLeft`, `[ForwardRight`, `[Backward`, `[BackwardLeft`, `[BackwardRight`, `[TurnLeft`, `[TurnRight`, `[Stop`.
  - Ship/crew/UI (`0xAD` & `0x03`): `[ShipHotbars`, `[ShipMenu`, `[AbilitiesHotbar`, `[Embark`, `[EmbarkFollowers`, `[ReadyCrew`, `[Reload`, `[recallBoarding`, `[aspect`. (Full command list in Codex `#13262`.)
- **`C2S 0xBF sub 0x2C` (TargetedItemUse, 13 B — currently unhandled):** `bf 00 0d 00 2c <item_serial u32> <target_serial u32>` (used 65× in `181501` for bandage-self `0x74D47291 → 0x00104A60`).

### 2.6 Ocean map geometry & world wrap

- Facet 0 (`map0.uoo`) is `10752 × 6144`, but open ocean water (`z = -5`, `WET|IMPASSABLE`) occupies `x ∈ [0, ~4730]`, `y ∈ [0, ~4190]` (east of `x ≈ 4730` are dungeons/instances).
- **Ocean world wrap** (`#8824`): sailing east past the ocean edge wraps cleanly to the west edge — observed live on Prom Night at `t=1798682822.7`: `(4699, 325) → (31, 325)` in `0.4 s` (`dx = -4668, dy = 0`). Note that Spyglass `"Distance to destination: 4,271 steps."` reports unwrapped Manhattan/Chebyshev distance when target and ship are on opposite sides of the wrap.

---

## 3. Game systems used

### 3.1 Dockmaster, launching, docking & salvage

- **Dockmaster Gump (`0xC3F338D5`):** opened by dclicking a town or house Dockmaster (range 18 tiles, `#13783`, `#4868`). Lists all docked ships across the OutlandsID (`#4555`), Infamy, sort buttons (`4`/`5`), per-ship buttons `10+i` (`Launch`), `20+i` (`Inspect` → opens `0xFB541B76`), `30+i` (`Retrieve Deed`), plus `6` (`Add Ship Deed to Dock`), `7` (`Dock Ship`), `8` (`Shipping Crate` — ships hold contents to house/inn room before docking, `#3378`).
- **Launch rules:**
  - **3-minute post-travel cooldown:** `You have traveled too recently and must wait another … before you may launch a ship.`
  - On launch: `You launch the ship.` and `A ship rune has been placed both in your bank box and your backpack.`
- **Docking rules (`#11892`, `#4553`):**
  - Ship must be stationary **5 s out of combat** (10 s in combat) to dock at a Dockmaster, or stationary longer to **Free-Dock** on land (`The ship has not been stationary long enough to [free-]dock. You must wait N seconds.`).
  - Docking moves all **Pending Salvage** into the Salvage system and returns the deed to the Dockmaster account pool (not the backpack).

### 3.2 Ship Menu & the four Ship Hotbars

- **Ship Overview / Tillerman Menu (`0xFB541B76`):** 5 bottom tabs (`2`=Overview, `3`=Crew, `4`=Upgrades, `5`=Appearance, `6`=Stats). Overview shows Hull/Sails/Guns, Pending Salvage, Doubloons in Hold, 4 Ability install slots (`102/105/108/111`), Rename (`20` → gump `0x5DB2E22C`), and action buttons `200..217` (Open Ship Hotbars, Embark, Embark/Disembark Followers, Targeting Mode, Reload Cannons, Launch/Dock Ship, Throw Overboard, Ready Crew, Send Crew Below, etc.; `#11876`).
- **Four Ship Hotbars** (opened via `[ShipHotbars`; **Captain-only** `#15972`; server re-sends `0xDD` on every HP/cooldown/state tick — **~915 opens each** in `181501`!):
  1. **`0x492824C5` — Status:** Ship name, Hull / Sails / Guns numeric `cur/max` and `%`. (0 buttons.)
  2. **`0x69C42589` — Abilities & Repair:** 4 ability slots, buttons `14/15/16` (turn/action controls), button `13` (opens Repair Kit gump `0x4BCB6173`, displays `Ready` or repair cooldown like `2m 26s`).
  3. **`0x1B2DDD64` — Controls / Cannons / Compass:** Targeting Mode (`Hull`/`Sails`/`Guns`, buttons `1`/`2`), Port & Starboard cannon fire (`3`/`4`, with ammo/ready count), 8-way compass (`5`=NW, `6`=N, `7`=NE, `8`=W, `9`=TurnLeft, `10`=Stop, `11`=TurnRight, `12`=E, `13`=SW, `14`=S, `15`=SE), plus `16`/`17`.
  4. **`0x66B1ACF3` — Crew:** Lists up to 3 crewmembers (`Yenene`, `Bess`, `Pyrena`), per-crew action buttons `10/20`, `11/21`, `12/22` when on deck, plus bottom buttons `1` (Ready Crew / Send Below) and `2` (Crew Attack / Stop).
- **Ship Repair Kit (`0x4BCB6173`):** opened via hotbar button `13`, `[Repair`, or dclicking `ship repair kit` (`0x649E`). Shows exact Hull/Sails/Guns HP and repair amount (`383` / `595` / `630`), readiness or combat cooldown (`You must wait N seconds before this ship may repaired again in combat (combat expires in 30 seconds)`). Buttons: `2`=Repair Hull, `3`=Repair Sails, `4`=Repair Guns.
- **Crew Hiring (`0x0B493B43`):** shows profession (`Fisherman`, `Carpenter`, `Pilgrim`, etc.), rank (`Veteran`, `Master`), ability, ship bonuses, hits/damage/armor, loyalty, cost, `Hire Crewmember` (`button 2`).

### 3.3 Spyglass & ocean radar (`0xAC42384C`)

- Usable only while onboard a ship (`#8528`). Crafted via Tinkering (`0x14F5`, `#12482`).
- **Search Radius (`#4688`, `#4863`, `#8261`, `#12484`):** scales with Cartography + spyglass material; **Player Ship radius is 50% of Other radius** (Logan's agapite spyglass + 120 Cartography: **`Player 82`**, **`Other 164`**).
- **Result color coding & wire icon/hue values (`#4688`, `#12484`, verified on 2,702 rows in `181501`):**
  - Fishing Spot: `tilepic 28837`, `text_hue 2603` (Blue)
  - NPC Ship: `tilepichue 5363`, `hue 2102` (Grey)
  - Unknown Player Ship: `tilepichue 5363`, `hue 1256` (Orange — observed 16× `a galleon` in `181501`)
  - Friendly Player Ship: `tilepichue 5363`, green hue (`#4688`)
  - Infamous (30+) Player Ship: `tilepichue 5363`, red hue (`#4688`)
  - Ocean Boss: non-ship/non-spot icon, pink hue (`#4688`)
- **Gump `0xAC42384C` buttons:**
  - `100 + row`: Track via Quest Arrow (`0xFF sub 0x1A` → exact `(x, y, -5)`!).
  - `200 + row`: Plot on Map (`0x90` + `0x56`).
  - `1` / `2` / `3`: Filter toggles (`Ships`, `Fishing Spots`, `Bosses`).
  - `10` / `11`: Prev / Next page.
  - `12`: Toggle **Continuous Search** (auto-searches every ~6 s while Captain; auto-swaps to next best spyglass in pack on wear-out, `#12484`). In `181501`, Logan wore out **3 spyglasses** in 42 minutes (~1 per 13 min with Continuous Search on).

### 3.4 Fishing Spots, nets, Fishing Codex & Harvest Aspect

- **Fishing Spots (`#11644`, `#11645`):** Found with Spyglass. Each spot is a multi-item water cluster at `z ≈ -5` (30–100+ decorative items) matching one of 11 themes (Barrel Wreck, Crashed Cargo Ship, Dead Fisherman, Marsh Fishing, Murder Raft, Mushroom Formation, Net Fishery, Submerged Rowboat, Thatched Raft, Vines & Strange Stone, Whalebones). Clickable spot graphics observed in `181501`: `0x70B9`/`0x70C1` (basket), `0x7094` (swordfish), `0x3421`/`0x3486`/`0x348E`/`0x34AC`/`0x34B0` (animated rocks/ripples), `0x683B`/`0x683E`/`0x683F` (foliage hue 2897), `0x6BF9` (rowboat), `0x99B1` (mushroom hue 2142), `0x1444` (barrel hue 2825).
- **Fishing interaction & timing (observed `181501`):**
  - **Direct dclick (`0x06`) on a fishing spot item** automatically throws a Leather Fishing Net from the backpack (alternatively, dclicking a net prompts `Which fishing spot or SOS location do you wish to target?`).
  - Throwing spawns a **3×3 fishing net overlay** (`0x0DC8`, `0x0DC9`, `0x0DCA` center, `0x0DCB`, `0x0DD1`–`0x0DD5`) at `z = -5`.
  - **Cycle cadence:** median **`3.59 s`** between throws (`n = 219`). Clicking during an active throw returns `Someone is currently fishing that spot and you must wait a few moments.`
  - **Range:** throws succeeded cleanly at Chebyshev `4–12` tiles; `You must be closer to that fishing spot to use it.` began at Chebyshev `14–15` (`Euclidean 16.16`). Moving away mid-cast yields `You are too far away from that location to continue fishing.`
  - **Exhaustion:** ends with `You have completely fished out that location.` (17 spots fished in 42 min ≈ **2.5 min/spot** including sailing and combat).
- **Nets & durability (`#11646`, `#11648`, `#17454`):**
  - **Crafted Leather Fishing Nets** (`0x0DCA`): 50 base uses + 25 Exceptional/Mastercrafted + leather material bonus (up to Avarhide `+18% / +113 uses`). Breaks with `Your fishing net has broken.` (1 broke in `181501`).
  - **Special Fishing Nets** (`0x0DCA`, various hues): single-use, stackable, 75% Fishing Creature Spawn (25% MIB chance) / 25% Special Fish.
- **Catches & progression:**
  - Regular & cooking catches: `raw fish` (`0x1E1E`), `raw large fish` (`0x09CC`), `crab` (`0x44D1`), `lobster` (`0x44D3`), `raw fish fillet` (`0x1E1C`, from carving sea monsters).
  - Unique / Aquarium / Trophy fish (`You have caught something unique.` → `You have caught: <Name> (W stones in weight).`, `[will dry out in 6h]`): observed `Reef-Tender`, `Thornback Ray`, `Hermit Crab`, `Hawkfish`, `Lionfish`, `Barracuda` (198.4 stones!), `Bulletfish`, `Halfmoon Tuna`, `Red Dart`.
  - **Harvest Aspect:** `+1 min` warmup (`Harvest aspect armor activated.` → `Harvest skill and yield bonuses are available.`), XP ticks on catches (`(Harvest Aspect …/500 xp)`).
  - **Fishing Codex (`0xE49F9D7B`, `a blessed codex of fishing` `0x2E78`):** 5 Stances (`Snipe`, `Pin Down`, `Skewer`, `Strafe`, `Heave`), 2 Finishers (`Run Through`, `Salvo`), 3 Abilities (`Rouse` +40% crew dmg 15s, `Scourge` +2 impale targets 15s, `Buoy` heal crew 7.5%) displayed in Abilities Hotbar **`0xEBAF1CCE`**.
  - **Captchas:** `0` captchas appeared across all 17 fishing spots in `181501` (`#11644` notes captchas apply to ship fishing with poles; `[INFERENCE: fishing spots with leather nets may not trigger captchas, or trigger them rarely — confirm]`).

### 3.5 Sea monsters, ship combat, castaways & ocean hazards

- **Fishing-spot spawns (`Something emerges from the water!` — 12× in `181501`):**
  - `sea serpent` (8×), `a termite` (5× — **chews directly on the ship hull**, `*chews on the ship*`, `-19` to `-181` Hull HP per chew!), `a watery leaper` (3×), `a deep crawler` (3×), `a blood daemon` (1×), `a sand crab` (1×).
  - Sea monsters apply entangle/hinder (`The creature clinches you in place!`) and armor pierce (`They bite down on your armor…`). Corpses can land on deck (moving with `0xF6`) and can be carved for raw fish fillets.
- **NPC ships:** Multiple hostile NPC ships patrolled the ocean (`raider`, `norse`, `vile`, `ossuarian`, `lizardman`, `drow`, `pirate`, `submerged`, `explorer`, `tradesman`, `fisherman`). Passing within cannon range triggered heavy broadsides (cannonballs `0x0E73` hue 2493, explosions `0x36CB`, splashes `0x352D`), damaging Hull, Sails, and Guns simultaneously (e.g. `+112.5m–113.5m`: Hull `-847`, Sails `-722`, Guns `-960`), which Logan & Carpenter crew (`Yenene`, `Pyrena`) repaired via `*repairs ship*` and Ship Repair Kits.
- **Castaways (`#4431`, `#12654`, `#12655`):**
  - Occasionally spawn at Fishing Spots (observed: `Kelsey the castaway` → Corpse Creek; `Taurin the castaway` → Cambria).
  - **Must uncover at least one sea monster first** (`#4431`; otherwise `Danger still lurks in the water and you must fish and uncover it first before you may do that.`).
  - Accept within 8 tiles (`Accept Escort` context menu or `"I will take thee"`): castaway boards ship and rides inside `0xF6`.
  - Reaching the destination town's Guard Zone (or dclicking a Dockmaster there) completes the rescue (`Thank the gods, I've arrived home!`) and adds **Pending Salvage** (`1 Crew Contracts added to pending salvage`).
- **Other ocean alerts:** Lawless region transitions (`You are now entering / have left a lawless region.`, e.g. Corpse Creek waters around `793, 806`) and Contested Ocean Boss spawns (`A contested ocean boss will spawn shortly at (2587, 2886, -5)`, `#6417`).

---

## 4. Current harness & visualizer gaps (for planning)

### 4.1 Proxy & world model (`harness/proxy.py`, `harness/world/`)

1. **`S2C 0xF6` is completely unhandled** (5,656 packets dropped in `181501`):
   - `MoveAuthority` does not update `pos` on `0xF6`, so `movement.pos` freezes while sailing until the player walks on deck or gets a `0x20`/`0x21` (causing `z_misses` spikes — 21 in `181501` — and stale coordinates).
   - `StateStore` never moves the ship multi (`0x753A1A16`), its 14 deck components, or its crew (`0x0085A2ED..EF`) on `0xF6`. Once `self` re-anchors >`view_range` away, `prune_range()` **deletes the player's own ship multi and crewmembers** (verified live: `world.items` had **0** `data_type == 2` multis and crew mobiles lost their names/bodies/notoriety!).
2. **Ship hotbar gump churn:** The 4 ship hotbars (`0x492824C5`, `0x69C42589`, `0x1B2DDD64`, `0x66B1ACF3`) re-send `0xDD` ~3,665 times per voyage, filling the 20-entry closed-gump ring in `StateStore` (`docs/WORLDMODEL.md §7`) and crowding out meaningful gumps (Dockmaster, Spyglass, Ship Menu, Repair Kit).
3. **Unhandled secondary packets:** `S2C 0x90` / `0x56` (Spyglass map pins), `C2S 0x03` (ASCII `[`-steering commands), `C2S 0xBF sub 0x2C` (bandage-self).
4. **Ocean world wrap:** `prune_range()`, trail rendering, and distance math assume flat Euclidean/Chebyshev coordinates without East–West wrap at `x ≈ 4700 ↔ 31`.

### 4.2 Visualizer UI (`viz/`)

1. **Ships vs. houses (`viz/src/multis.ts`, `MapGrid.tsx`):**
   - `multis.ts` treats every `data_type == 2` multi identically as a brown "Player house" (`rgba(217, 160, 102, ...)`). Once `0xF6` keeps ships alive, the map needs to distinguish **own ship** (e.g. hull/deck styling, bow/facing indicator, deck components like hold/tillerman/cannons), **NPC ships** (hostile/neutral tint + cannon threat range?), **other player ships**, and actual **land houses**.
2. **Spyglass & tracking overlay (not drawn at all today):**
   - `world.tracking.arrow` (`0xFF sub 0x1A`) is already in `world` state, with exact `(x, y, -5)` and label `[Spyglass] A Fishing Spot` — drawing a target marker + bearing line + distance on `MapGrid` works immediately once wired!
   - Spyglass gump `0xAC42384C` carries live **search radii** (`Player: 82`, `Other: 164`) and the full list of nearby **Fishing Spots / NPC Ships / Player Ships / Bosses** with distances & compass sectors (and Spyglass color classification) — could render search-radius rings and/or a radar table/overlay.
3. **Fishing Spots & active nets on `MapGrid`:**
   - Currently, a fishing spot's 30–100 ground items render as an undifferentiated cloud of tiny yellow item dots, and the active 3×3 fishing net (`0x0DC8..0x0DD5`) looks identical to random ground items. Grouping/highlighting Fishing Spot clusters (plus cast-range ring ~12 tiles) and active 3×3 nets would make fishing state readable at a glance.
4. **Ship HUD / Boating panel (none exists today):**
   - Ship hotbar gumps (`0x492824C5`, `0x69C42589`, `0x1B2DDD64`, `0x66B1ACF3`) already deliver exact **Hull / Sails / Guns HP & %**, **Repair cooldown**, **Targeting Mode**, **Crew names & status**, plus **Ship's Hold** item count & contents (`0x753A1A19`), **active Castaway escort** (`Kelsey`), and **Spyglass results / active tracking arrow**. Surfacing a clean Ship panel (similar to `SelfPanel` / `LumberJobPanel` / `HuntJobPanel`) avoids having to squint at raw gump layouts.
5. **World-wrap trail artifact:**
   - Crossing `x 4699 → 31` will draw a 4,668-tile horizontal streak across the entire map unless `MapGrid` breaks trail segments on large coordinate jumps (like recall/world wrap).

### 4.3 Future Fishing runner — architectural notes (deferred until after Viz planning)

Key building blocks that differ from existing land runners (`loop_lumber.py`, `loop_mining.py`, `loop_hunt.py`):
- **Ship movement & ocean pathfinding:** Steering is via `[Forward` / `[ForwardLeft` / `[ForwardRight` / `[TurnLeft` / `[TurnRight` / `[Stop` (velocity/heading state machine with `0xF6` feedback and turning clearance for the multi's rotated footprint, rather than tile-by-tile `0x02` walks), navigating `WET` ocean tiles with island/shoal clearance, NPC-ship avoidance, and East–West world wrap.
- **Discovery loop:** Keep Spyglass Continuous Search active (`0xAC42384C`), read Fishing Spot entries, click `100+i` to get exact `(x, y)` via `0xFF sub 0x1A` (no guessing!), sail within ~10–12 tiles, stop (`[Stop`), dclick spot items until `"completely fished out"`.
- **Combat & survival:** Kill spawned sea monsters (`sea serpent`, `deep crawler`, `watery leaper`, `blood daemon`, prioritizing `termite` hull-chewers), bandage/chivalry heal, repair Hull/Sails/Guns via `0x4BCB6173`, and detect/evade Player Ships (Orange/Red on Spyglass!) and NPC Ships.
- **Resupply & unload:** Track spyglass count, leather fishing nets, repair kits, bandages, potions, hold weight/items (`125` cap); sail to Dockmaster, use Shipping Crate (`button 8`) or Dock (`button 7`) to bank loot & pending salvage.

---

## 5. Confirmed planning decisions (2026-12-30)

- **Viz zoom-out:** Add wider ocean zoom-out (`MIN_ZOOM` down to `0.5` px/tile).
- **Ship HUD panel:** Dedicated Ship HUD panel on the Live page, **auto-shown while onboard a ship**.
- **Ship hotbar gumps:** Deduplicate / replace in place in `StateStore` (preventing hotbar refresh churn from crowding out closed gumps).
- **Future Fishing runner scope:**
  - Target loop: **Spyglass → Fishing Spots** (crafted Leather Fishing Nets).
  - NPC ships: **Steer around** (avoid cannon range).
  - Castaways: **Rescue** (clear spot spawn → accept escort → deliver to destination town).
  - Orange / Red player ships on Spyglass: **Sail away**.

---

## 6. Viz UI Boating Visualization — Implementation Plan

Goal: make live sailing and `20261230_181501` replays readable end-to-end in the Viz UI without breaking any existing land/dungeon/job views.

### Phase 0 — Proxy & World Model Foundation (`harness/`)

Prerequisite so both live sessions and `20261230_181501` replays retain accurate ship, passenger, crew, and Spyglass state.

1. **Parse `S2C 0xF6` (Boat Smooth Movement):**
   - `harness/world/parsers.py`: add `_p_boat_move(pkt)` for `0xF6` (`boat_serial`, `speed`, `moving_dir`, `facing_dir`, `x`, `y`, `z`, `entities: [{serial, x, y, z}]`, validating `len == 24 + count * 16`).
   - `harness/world/runtime.py`: add `_h_boat_move(rt, f)`:
     - Update the boat item (`upsert_item(boat_serial, x=..., y=..., z=..., dir=facing_dir, data_type=2)` — preserving existing `graphic`/`hue`).
     - Record boat velocity/motion metadata on `StateStore` (e.g. `boats[boat_serial] = {facing_dir, moving_dir, speed, t, passengers: [serials...]}`) so `viz` knows which multi is the player's own ship (contains `self.serial`), which direction it is moving/facing, and its speed.
     - For every carried entity `{serial, x, y, z}`:
       - If `serial == self.serial`: update `self.x/y/z` (preserving `self.direction` unless changed), set `position_absolute = True`, and call `rt.prune()` **after** all carried entities are moved so neither the ship nor its crew/components get falsely pruned.
       - Else if `serial in state.mobiles`: update mobile `x/y/z` and `seen_t`.
       - Else if `serial in state.items`: update item `x/y/z`.
     - Emit `boat_move` event (throttled or compact, or state-only — keep event volume sane since 5,656 moves occur per 42 min; state snapshot carries current boat/entity coords).
   - `harness/proxy.py` (`SessionTap.on_s2c_packet` + `MoveAuthority`):
     - When `pid == 0xF6` and `ma.self_serial` appears in the `entities` list, call `ma.on_self_position(ex, ey, ez, ma.pos[3] if ma.pos else facing_dir)` so `movement.pos` tracks smooth boat movement with zero drift and zero `z_misses`.
2. **Replace-in-place for HUD / hotbar gumps & Spyglass scan origin:**
   - `harness/world/state.py` (`StateStore.open_gump`): define `REPLACE_IN_PLACE_GUMPS = {0x492824C5, 0x69C42589, 0x1B2DDD64, 0x66B1ACF3, 0xAC42384C}` (the 4 Ship Hotbars + Spyglass continuous-search gump). When opening one of these, remove any older entry with the same `gump_id` (regardless of serial) before inserting the new one.
   - Whenever Spyglass gump `0xAC42384C` opens/refreshes, record its scan origin `spyglass_scan = {x, y, z, t}` from `self` at that instant so the viz anchors Spyglass radar contacts to where the scan actually occurred rather than drifting with the ship between 6 s Continuous Search ticks.
   - `StateStore.snapshot()`: expose `boats` (active ship metadata from `0xF6`, pruned when the boat item is removed/pruned) and `spyglass_scan` alongside existing `tracking`.
3. **Optional low-cost secondary parsers:**
   - `C2S 0x03` (ASCII speech) in `parsers.py` / `runtime.py` so `[Forward` / `[TurnLeft` / `[Stop` commands appear in the Event Log instead of `unhandled`.
   - `S2C 0x90` / `0x56` (Spyglass map details/pins) parsed cleanly out of `unhandled` (if desired; not strictly required since `0xFF sub 0x1A` already gives exact destination coordinates).

### Phase 1 — `MapGrid` Ocean & Boating Overlays (`viz/src/`)

1. **Wider ocean zoom-out & clean trail breaks (`viz/src/components/MapGrid.tsx`):**
   - Lower `MIN_ZOOM` from `3` to `0.5` (adjust wheel/zoom step smoothly across `0.5..64`).
   - Use `ctx.imageSmoothingEnabled = z < 1` when drawing facet chunks so zoomed-out ocean/coastlines stay smooth rather than shimmering.
   - Skip micro-details at low zoom (`z < 2`: skip walk-memory edge lines and raw ground-item dots; keep ships, fishing spots, tracking arrow, spyglass radii, and self).
   - Break `s.trail` polyline whenever `max(|dx|, |dy|) > 32` (fixes both the `4,668`-tile ocean world-wrap streak and recall teleports).
2. **Ship vs. house classification & rendering (`viz/src/multis.ts`, `viz/src/boating.ts`, `MapGrid.tsx`):**
   - Add pure `viz/src/boating.ts` helper module (with unit tests `boating.test.ts`, following `grove.ts`/`ore.ts`/`grounds.ts` convention):
     - Classify `data_type == 2` multis: **ship** (`z === -5` or `id < 0x60` or present in `world.boats`) vs **house**.
     - Classify ships into **own ship** (carries `self.serial` in `world.boats`, or player stands inside its footprint), **NPC / other ship** (distinguished by hue/name/mobiles aboard).
     - Derive ship facing (`0/2/4/6` from `world.boats[s].facing_dir` or multi quad `id & 3`) and speed (`tiles/s` from `speed` byte).
     - Parse ship state from open/latest gumps (`0x492824C5` Hull/Sails/Guns, `0x69C42589` Repair cooldown, `0x1B2DDD64` Targeting Mode, `0x66B1ACF3` Crew, `0xAC42384C` Spyglass results & radii) and deck items (`0x3EB9` Hold hatch, `0x3E4B` Tillerman, castaways aboard).
     - Group water ground items (`z <= -3`) matching Fishing Spot graphics (`0x70B9`, `0x70C1`, `0x7094`, `0x3421`, `0x3486`, `0x348E`, `0x34AC`, `0x34B0`, `0x683B`, `0x683E`, `0x683F`, `0x6BF9`, `0x99B1`, `0x1444`) into **Fishing Spot clusters**, and detect active **3×3 fishing nets** (`0x0DC8..0x0DD5` at `z === -5`).
   - Render on `MapGrid`:
     - **Own ship:** crisp teal/wood deck + bright gunwale outline + **bow heading arrow** + subtle hold/tillerman markers at higher zoom.
     - **Other / NPC ships (in view):** distinct slate/red-tinted hull outline + label (from crew/multi) so they stand out from brown land houses.
     - **Spyglass continuous-tracking radar overlay (toggleable "Boat" pill on `MapGrid`, on by default while onboard):**
       - **Search-radius rings:** dashed concentric rings around the scan origin for `Player` radius (e.g. `82` tiles, orange) and `Other` radius (e.g. `164` tiles, blue), parsed live from `0xAC42384C`.
       - **Radar contacts (Fishing Spots, NPC Ships, Player Ships, Ocean Bosses):** parse every row of `0xAC42384C` (`icon`, `hue`, `name`, `distance`, 8-way compass sector) anchored at `world.spyglass_scan` `(scan_x, scan_y)` so contacts stay fixed in world space between 6 s Continuous Search ticks:
         - Draw a **45° uncertainty arc** (`[θ - 22.5°, θ + 22.5°]` at radius `D`) plus a **midpoint marker & concise label** (`Spot 48t`, `Raider SotL 48t`, `PLAYER: a galleon 52t`) color-coded by class:
           - **Fishing Spot** (`icon 28837`, `hue 2603`): cyan/blue diamond + arc.
           - **NPC Ship** (`icon 5363`, `hue 2102`): slate/grey triangle + arc.
           - **Player Ship** (`icon 5363`, `hue 1256` Unknown = **Orange**; green hue = **Green** Friendly; red hue = **Red** Infamous): bold double-ring warning marker + arc (plus edge-clamped alert chevron if off-screen!).
           - **Ocean Boss** (other icon): pink star + arc.
         - **Deduplication:** suppress a fuzzy arc when an exact position is already known — either matching the active tracked destination (`world.tracking.arrow`) or a ship multi already visible in `world.items`.
         - **Freshness:** gently fade contacts if scan age exceeds ~15 s (Continuous Search paused/off or spyglass worn out).
     - **Spyglass tracking arrow (`world.tracking.arrow`, `0xFF sub 0x1A`):** always draw exact destination pin + dashed bearing line from player + distance/label (annotating East–West wrap when `|dx| > 2400`), with an edge-clamped directional chevron when off-screen.
     - **In-view Fishing Spots & active net:** teal/blue cluster marker + optional `12`-tile cast-range ring around active spot + highlighted 3×3 net outline (`0x0DC8..0x0DD5`), suppressing the 60-dot ground-item clutter inside the cluster.

### Phase 2 — Auto-Shown Ship HUD Panel (`viz/src/components/ShipPanel.tsx`, `viz/src/App.tsx`)

- Add `ShipPanel` in the left column of `App.tsx` (beside `SelfPanel` / job panels), **auto-shown whenever the player is onboard a ship** (detected via `world.boats` containing `self.serial`, open ship hotbars `0x492824C5`, or standing on a ship multi).
- Sections (compact, matching `SelfPanel` / `HuntJobPanel` styling):
  - **Header:** Ship name (`Prom Night`), heading & speed (`E · 6.2/s` or `Stopped`), coordinates.
  - **Integrity bars:** **Hull**, **Sails**, **Guns** (`cur/max` + `%` with color thresholds), plus **Repair status** (`Ready` vs countdown `2m 26s`) and **Targeting Mode** (`Hull`/`Sails`/`Guns`).
  - **Crew & Passengers:** Crew list (`Yenene`, `Bess`, `Pyrena`) with live HP bars when on deck, plus badge for any **Castaway escort** aboard (`Kelsey the castaway → Corpse Creek`).
  - **Ship's Hold:** item count (`12/125`) + summary of doubloons, gold, and fish/loot when opened.
  - **Spyglass Radar:** Continuous Search status (`ON`/`OFF`), `Player`/`Other` radii, active tracked destination (`[Spyglass] A Fishing Spot · 48 tiles SE`), and compact color-coded list of current Spyglass hits (Fishing Spots blue, NPC ships grey, Player ships orange/red, Bosses pink).

### Phase 3 — Verification Plan

1. **Python unit & replay tests (`harness/`):**
   - `test_world_units.py`: `0xF6` decode/application (ship + player + crew + deck items move together, no false pruning), `MoveAuthority` `0xF6` position sync (0 `z_misses`), replace-in-place gump deduplication (4 hotbars + spyglass stay at 1 entry each while closed Dockmaster/Repair gumps survive).
   - Replay `20261230_181501` end-to-end through `SessionTap` / `ReplayDriver`: verify `0` `0xF6` unhandled, Prom Night multi (`0x753A1A16`) and all 3 crew remain present throughout the 42-minute voyage, `movement.pos == world.self` with `0` divergence, and closed gumps stay bounded without hotbar flood.
2. **Frontend unit tests (`viz/`):**
   - `viz/src/boating.test.ts` + `viz/src/multis.test.ts` via `npm test` (`vitest`) + `npm run build` (`tsc` + Vite bundle).
3. **Browser visual verification:**
   - Start `viz_server.py --replay 20261230_181501` on a test port, open in headless browser at key timestamps (ship launch, Spyglass continuous search with Fishing Spots + NPC ships + Unknown Player Ship `a galleon` at `hue 1256`, active fishing spot with 3×3 net & sea serpent, NPC ship encounter, ocean world wrap at `4699 → 31`, zoomed out to `0.5–1 px/tile`), and inspect screenshots + zero console errors.

### Phase 4 — Friendly Dockmasters & Boat-Mode Land-NPC Filtering (Implemented)

- **Why:** In boat mode, `world.npcs` retains up to ~490 yellow invulnerable town/house NPCs across the map (including strangers' coastal rooftop dockmasters at `z=44–50`), cluttering ocean charts. Meanwhile, Outlands does not expose house-access or alliance ownership on a dockmaster's mobile packet (`notoriety == 7` for both public, allied, owned, and private dockmasters).
- **Seed + Memory Store (`harness/data/dockmasters.json`, `harness/dockmasters.py`, `harness/memory.py` schema v8):**
  - `harness/data/dockmasters.json`: 29 public dockmasters (seeded from DTF library's `Public Dockmasters` + `Alliance Dockmasters 2` tomes, deduplicated and verified near water) + `DTF Guild House (BigDockEnergy)` (`kind: "allied"`, `4156, 1425`, `0x0078D1EF`).
  - `harness.db` `dockmasters` table (`id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden`): merges over seed rows by `id`, `serial`, or proximity (`<= 24` tiles on same facet).
  - **Auto-learning:** `harness/world/runtime.py:_gump_open` emits `dockmaster_used` whenever Dockmaster gump `0xC3F338D5` opens (matching the last dclicked or nearest dockmaster mobile within 22 tiles). `MemoryWriter._write` and `ingest()` persist it into `dockmasters` without downgrading an existing `owned`/`allied`/`public` kind.
  - **Viz API (`harness/viz_server.py`):** `GET /api/dockmasters` returns the merged list; `POST /api/dockmasters` supports `upsert` (add/reclassify `owned`/`allied`/`public`) and `hide`.
- **Viz Map & ShipPanel (`viz/src/boating.ts`, `viz/src/components/MapGrid.tsx`, `viz/src/components/ShipPanel.tsx`, `viz/src/App.tsx`):**
  - **Land-NPC hiding in boat mode:** suppresses `world.npcs` plus live/stale `notoriety === 7` mobiles that are neither carried aboard a ship nor a Castaway (`isBoatLandNpc`). Players, own crew, Castaways, sea monsters, and enemy ship crew remain visible.
  - **Friendly dockmaster markers:** rendered across all zoom levels (`0.5–64 px/tile`) as anchor-glyph markers color-coded by kind (`owned` gold `#facc15`, `allied` green `#4ade80`, `public` teal `#2dd4bf`), with label de-collision and hover HUD details.
  - **Click-to-track:** clicking any friendly dockmaster toggles a dashed tracking line + target crosshair (or off-screen edge chevron) with ocean-wrap distance and bearing, mirrored in `ShipPanel` with a one-click `× clear` button (and persisted in `localStorage` across map/live swaps).

### Phase 5 — Nautical Player-Ship Alarm (Implemented)

- **Synthesized nautical sound (`harness/alerts.py:foghorn`, `sound_wav("foghorn")`):** 2.4 s 16-bit mono WAV (`22050 Hz`): two bright bronze ship's bell strikes (`F5` = `698.46 Hz` with marine bell partials at `0.00 s` & `0.25 s`) followed by a resonant dual-tone marine diaphone foghorn blast (`Bb1` sub + `Bb2`/`Db3` minor-third brass chord, `0.52–2.25 s`, with authentic air-release pitch drop at the tail).
- **Proxy live watcher (`harness/boat_alarm.py:PlayerShipWatch`, hooked into `harness/proxy.py:SessionTap`):**
  - Watches both **Spyglass gumps (`0xAC42384C`)** for non-friendly player ships (ship icon `5363` with hue != NPC `2102` and != friendly green — e.g. orange `1256` Unknown or red Infamous) and **direct in-view visual sightings** (non-friendly player mobiles `flags & 0x20` on water / aboard another ship while onboard).
  - Anti-spam hysteresis: fires on first contact (`0 → ≥1`), on count increase, or when closing inside `60` tiles; re-arms after `15 s` clear. Emits `player_ship_spotted` and plays `alerts.foghorn()` on PC speakers in live sessions (`tap.alarms = True`, never in replays).
- **Viz audio & controls (`harness/viz_server.py`, `viz/src/boating.ts`, `viz/src/components/ShipPanel.tsx`, `viz/src/App.tsx`):**
  - `GET /api/sound/<name>.wav` serves synthesized WAVs (`foghorn`, `eerie`, `spirit`, `toll`) with a matching Web Audio API fallback in `playFoghorn()`.
  - `ShipPanel` header provides **`horn on/off`** (browser alarm mute toggle, persisted in `localStorage`) and **`test`** (audition the ship's bell + foghorn immediately). On `localhost`, skips browser playback when `proxy.py` has already emitted `player_ship_spotted` within 5 s so the two never double-play.
