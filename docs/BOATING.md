# BOATING.md — Outlands boating & ship fishing (wire protocol, game systems, world-model and viz support)

What this file is: the reference for how ships, the Spyglass, Fishing Spots and Dockmasters look on the wire and in the game (sections 1-3), what the world model and the proxy do with them (section 4), what the visualizer shows (section 5), the tests that hold it (section 6), the user's decisions (section 7) and what is not built (section 8). The fishing runner itself is described in `docs/FISHING_LOOP.md`; the measurements behind the numbers are in `docs/NOTES.md` ("Fishing and boating: the review of 2026-12-31 and what its fixes measured").

Grounded in live captures from **2026-12-30** (`logs/session_20261230_154500`, `164324`, `173243`, `181501`, and for the measurements of 2026-12-31 also `205751`, `215327`, `233551`), live `/api/state`, client `multi.mul` / `map0.uoo` / tiledata, Outlands Codex entries (`#3378`, `#4431`, `#4553`, `#4555`, `#4688`, `#4863`, `#4868`, `#8824`, `#11644`–`#11648`, `#11876`, `#11877`, `#11892`, `#11893`, `#12482`, `#12484`, `#12654`, `#12655`, `#13262`, `#13783`, `#15972`, `#17454`) and the observed entries `#17463`–`#17471`.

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
- **Ship & Crew:** **`Prom Night`** (`0x753A1A16`, Medium Dragonship, `multi` `0x0C`–`0x0F`), Hull `3290`, Sails `2809`, Guns `2869`, Forward Speed `6.23/s`, Strafe `3.05/s`, Repair Cooldown `2m 29s`, Hull Repair `11.63%`. Crew (3/3):
  - `Yenene` (`0x0085A2ED`, Master Carpenter Lv 10: `-9% Repair Cooldown`, `+6% Hull Repair Amount`)
  - `Bess` (`0x0085A2EE`, Master Pilgrim: `+2.25% Movement Speed`, `-1.12% Wake Scalar`, `+0.3 Effective Fishing Skill`)
  - `Pyrena` (`0x0085A2EF`, Veteran Carpenter Lv 0: `+4% Hull Repair Amount`, `+1% Hull Max Hits`)

---

## 2. Wire protocol (boating & fishing packets)

### 2.1 `S2C 0xF6` — Boat Smooth Movement (Outlands V10/V12 widened)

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

Handled by `harness/world/parsers.py:_p_boat_move`, `harness/world/runtime.py:_h_boat_move` and the `0xF6` branch of `harness/proxy.py:SessionTap._s2c_packet` (section 4).

### 2.2 `S2C 0xF3` (`data_type == 2`) — Ship multis & components

Ships appear as `S2C 0xF3` items with `data_type == 2` and `z == -5`, using low `multi.mul` IDs (`< 0x60`) grouped in 4-facing quads (`base + 0/1/2/3` = N/E/S/W). Houses have higher multi IDs (`>= 0x110` observed) and `z >= -4`.

- **Prom Night (`0x753A1A16`, Medium Dragonship):** verified 100% across 5,573 moves:
  - `0x0C` ↔ `facing 0` (North, 38 pieces, `dx [-2..2], dy [-5..6]`)
  - `0x0D` ↔ `facing 2` (East, 39 pieces, `dx [-6..5], dy [-2..2]`)
  - `0x0E` ↔ `facing 4` (South, 39 pieces, `dx [-2..2], dy [-6..5]`)
  - `0x0F` ↔ `facing 6` (West, 38 pieces, `dx [-5..6], dy [-2..2]`)
- **Turning:** a turn (`[TurnLeft` / `[TurnRight`) is an `S2C 0x1D` delete of the ship multi and, as the very next S2C packet, an `S2C 0xF3` (`data_type == 2`) with the multi graphic of the new facing: 449 of 449 turns in captures `20261230_173243`..`233551`, the two at most 1 ms apart. A `0x1D` followed by a `0xF3` only after other packets (0.12–145 s later, n=16) is a ship that left the server's range and was sent again, not a turn. A docked or sunk ship is deleted and never re-sent.
- **Other ship multis observed:** `0x00..0x03` (small ship, 33 pcs), `0x04..0x07` (small dragonship), `0x10..0x13` (large ship, 43 pcs), `0x16..0x17`, `0x1E..0x1F`, `0x4C..0x55` (galleons / ships of the line, 75–93 pcs, up to `7×18` tiles).
- **`multi.mul` coverage:** `uomap.multi_components(id)` and `viz_server.multi_footprint(id)` decode ship footprints (`0x0C` → 20 wall + 16 floor tiles; `0x4C` → 38 wall + 47 floor tiles).
- **Permanent deck components carried inside `0xF6` (Prom Night, East facing `0x0D`):**
  - `0x3E4B` (`tiller man`, stern `d=(-5, 0), z=-5`)
  - `0x0E7F` (`keg` / ship trash barrel, stern `d=(-5, 0), z=-7`)
  - the Ship's Hold hatch (container, bow `d=(+4, 0), z=-5`). Its graphic depends on the ship's facing: N `0x3EAE`, E `0x3E65`, S `0x3EB9`, W `0x3E93` (each seen with its facing in `20261230_233551`; `harness/fishing_spot.py:HOLD_HATCH_GRAPHICS`, `viz/src/boating.ts:HOLD_HATCH_GRAPHICS`). Its live name is plain `ship's hold`; a label `[12/125 items]` gives the count when the server sends one, so a Hold that has not been opened is not known to be empty (`fishing_spot.hold_item_count` falls back to the items loaded from it).
  - `0x3EB1` / `0x3EB2` (`ship` planks, port/starboard `d=(0, ±2), z=-5`)
  - `0x02C6` / `0x02DD` (`Light Cannon (East)/(West)`, 3 port + 3 starboard)
  - `0x6DE5` / `0x6DE6` / `0x6DE7` (`status bar`, bow `d=(+4, 0)` at `z=45, 42, 39`, hues `150, 95, 2494` — overhead Hull / Sails / Guns bars, e.g. `Guns: 2869/2869`)

### 2.3 `S2C 0xFF sub 0x1A` — Spyglass quest arrow

Clicking track (`button 100+i`) in the Spyglass gump emits `0xFF sub 0x1A`:
- `mode = 1` cancels the previous `arrow_id`.
- `mode = 0` sets the new arrow with exact world coordinates and label, e.g. `{'arrow_id': 5, 'serial': 0x00104A60, 'x': 4561, 'y': 320, 'z': -5, 'text': '[Spyglass] A Fishing Spot'}`.
- `harness/world/parsers.py:_p_quest_arrow` and `harness/world/state.py:TrackingState` parse and store this in `world.tracking.arrow` (and `world.tracking.hits`); the events are `quest_arrow_set` / `quest_arrow_cancel` / `quest_arrow_clear`. The server also prints `Destination set at (X, Y, -5).` and periodic `Distance to destination: N steps.` updates. The map draws the arrow and `ShipPanel` lists it (section 5).

### 2.4 `S2C 0x90` (Map Details, 31 B) & `S2C 0x56` (Map Plot, 15 B) — not parsed

Clicking map (`button 200+i`) in the Spyglass gump opens an in-game map (`serial 0x4021F313`) with two pins (player + target) and prints `Destination marked at pin 2: (X, Y).`:
- **`0x90` (31 B, Outlands V10+ widened):** `pid(1) serial(u32) gump_art(u16, 0x139D) x1(u32) y1(u32) x2(u32) y2(u32) width_px(u32, 400) height_px(u32, 400)` — 500×500 tile viewport centered on the destination.
- **`0x56` (15 B, Outlands V10+ widened):** `pid(1) serial(u32) action(u8) pin_idx(u8) x_px(u32) y_px(u32)` — observed sequence: `action 5` (clear), `action 1` (pin 1 = player), `action 1` (pin 2 = center `200, 200` = destination), `action 7` (finalize/display).

Neither packet has a parser or a handler: `WorldRuntime.feed_packet` counts them in `unhandled`. Nothing needs them, since the Track button's `0xFF sub 0x1A` carries the exact destination.

### 2.5 C2S ship commands & combat shortcuts

- **`C2S 0x03` (ASCII speech) & `C2S 0xAD` (Unicode speech):** both are parsed (`parsers._p_ascii_speech`, `parsers._p_speech`) and become the `speech` event (`runtime._h_speech`), so the steering commands show in the Event Log.
  - Steering (sent via `0x03` by Razor hotkeys in `173243`/`181501`): `[Forward`, `[ForwardLeft`, `[ForwardRight`, `[Backward`, `[BackwardLeft`, `[BackwardRight`, `[TurnLeft`, `[TurnRight`, `[Stop`.
  - Ship/crew/UI (`0xAD` & `0x03`): `[ShipHotbars`, `[ShipMenu`, `[AbilitiesHotbar`, `[Embark`, `[EmbarkFollowers`, `[ReadyCrew`, `[Reload`, `[recallBoarding`, `[aspect`. (Full command list in Codex `#13262`.)
- **`C2S 0xBF sub 0x2C` (TargetedItemUse, 13 B) — not parsed:** `bf 00 0d 00 2c <item_serial u32> <target_serial u32>` (used 65× in `181501` for bandage-self `0x74D47291 → 0x00104A60`). `runtime._extended_handler` counts it as unhandled `0xBF`.
- **Context menu (`C2S 0x09` + `0xBF sub 0x13`, `S2C 0xBF sub 0x14`, `C2S 0xBF sub 0x15`):** parsed by `parsers._p_extended`; events `popup_request`, `popup`, `popup_select`. The Dockmaster is opened this way beyond 6 tiles (section 3.1).
- **Lifts and drops (`C2S 0x07` / `0x08`, `S2C 0x27`):** a refused lift is the `lift_reject` event (`runtime._h_lift_reject`) 0.04–0.07 s after the `0x07`; reason 5 is "too soon" (346 of 513 refusals). A refused drop has no packet of its own: the server sends the item back into its origin container 0.04–0.17 s after the `0x08` (114 of 114). `harness/boat_dock.py:paced_drag_drop` is the one drag-drop helper of the subsystem (lifts at least `LIFT_GAP_S` = 0.68 s apart, no `0x08` after a refused lift).

### 2.6 Ocean map geometry & world wrap

- Facet 0 (`map0.uoo`) is `10752 × 6144`, but open ocean water (`z = -5`, `WET|IMPASSABLE`) occupies `x ∈ [0, 4733]` and every row of `y` (east of `x ≈ 4733` are dungeons/instances). South of `y = 4128` there is no land, no dock and no guard zone. The runner's navigation grid covers `x < 4736` and all of `y` (`harness/ocean_nav.py:OCEAN_X_MAX`, `OCEAN_Y_MAX`); what it fishes ends at `SOUTH_Y = 4128`.
- **Ocean world wrap** (`#8824`): sailing east past the ocean edge wraps cleanly to the west edge — observed live on Prom Night at `t=1798682822.7`: `(4699, 325) → (31, 325)` in `0.4 s` (`dx = -4668, dy = 0`). The code takes the ocean as 4668 tiles round (`ocean_nav.WRAP_WIDTH`, `viz/src/boating.ts:OCEAN_WRAP_WIDTH`) and a `|dx|` over half of that as across the seam. Note that Spyglass `"Distance to destination: 4,271 steps."` reports unwrapped Manhattan/Chebyshev distance when target and ship are on opposite sides of the wrap.
- **It wraps north and south too** (`#17543`, capture `20270101_182223`, six crossings 2027-01-02 02:12:33-02:53:56): a ship at `y 30` bound north is next at `y 6111`, one at `y 6112` bound south next at `y 31`; `x` is kept. 6081 tiles round (`WRAP_HEIGHT`, `viz/src/boating.ts:OCEAN_WRAP_HEIGHT`). The Spyglass sees over neither seam. Derivation and evidence: `docs/NOTES.md` "The seam".

---

## 3. Game systems used

### 3.1 Dockmaster, launching, docking & salvage

- **Dockmaster Gump (`0xC3F338D5`):** belongs to a town or house Dockmaster (`#13783`, `#4868`). Lists all docked ships across the OutlandsID (`#4555`), Infamy, sort buttons (`4`/`5`), per-ship buttons `10+i` (`Launch`), `20+i` (`Inspect` → opens `0xFB541B76`), `30+i` (`Retrieve Deed`), plus `6` (`Add Ship Deed to Dock`), `7` (`Dock Ship`), `8` (`Shipping Crate` — 250 gp from the bank box, ships the Hold's contents to the house or inn room without docking, `#3378`, `#11893`). Parsed by `harness/boat_dock.py:parse_dockmaster_gump`.
- **Opening it (`boat_dock.open_dockmaster`):**
  - Within 6 tiles (`DOCKMASTER_DCLICK_RANGE`) and out of war mode, a double-click (`0x06`) opens it. Beyond 6 tiles Outlands ignores the `0x06` (`181501`, `205751`), and in war mode the client's double-click on a mobile is an attack.
  - Otherwise the context menu opens it, up to 18 tiles (`DOCKMASTER_RANGE`): `0x09` + `0xBF 0x13`, then the entry with cliloc `3006328` (`CLILOC_DOCKMASTER_MENU`; index 1 in 41 of 41 captured menus), picked only from the menu the server sent (`0xBF 0x14`).
  - The gump opening is not enough for its buttons: from too far they answer `That dockmaster is too far away.` The runner stops the ship at a water tile within 11 tiles (Chebyshev) of the Dockmaster (`boat_dock._dock_approach_point`; 13–14 tiles were refused at Saltshore Docks).
- **What the server sends back:** after every button's reply except `too far away` it re-sends the Dockmaster gump; the helpers close that copy (`0xB1`, button 0: `boat_dock._close_dockmaster_gump`). After `You launch the ship.` the server closes the gump itself.
- **Launch rules (`boat_dock.launch_ship`):**
  - **3-minute post-travel cooldown:** `You have traveled too recently and must wait another … before you may launch a ship.`
  - The Launch button raises a water-placement target cursor (`0x6C`, cliloc 502482); when the server refuses the tile (`too far`, `line of sight`, `blocked`), the launch is tried again on another water tile.
  - On launch: `You launch the ship.` and `A ship rune has been placed both in your bank box and your backpack.`
  - A freshly launched ship sends no `0xF6` until it moves (section 4.1).
- **Docking rules (`#11892`, `#4553`; `boat_dock.dock_ship`):**
  - Ship must be stationary **5 s out of combat** (10 s in combat) to dock at a Dockmaster, or stationary longer to **Free-Dock** on land (`The ship has not been stationary long enough to [free-]dock. You must wait N seconds.`).
  - Docking moves all **Pending Salvage** into the Salvage system and returns the deed to the Dockmaster account pool (not the backpack).
- **Shipping Crate replies (`boat_dock.send_shipping_crate`):** with an empty Hold: `Your ship's hold does not have any items capable of being transported to your house.` (live `215327`). The line for too little gold in the bank has never been captured; the code matches it by a pattern `[INFERENCE]`.
- **World saves:** a save lasts 2.9–3.7 s (n=91, `#17469`) and the server answers nothing until it ends, then acts on what was sent. Every wait for a Dockmaster reply holds through a save (`boat_dock._Wait`).

### 3.2 Ship Menu & the four Ship Hotbars

- **Ship Overview / Tillerman Menu (`0xFB541B76`):** 5 bottom tabs (`2`=Overview, `3`=Crew, `4`=Upgrades, `5`=Appearance, `6`=Stats). Overview shows Hull/Sails/Guns, Pending Salvage, Doubloons in Hold, 4 Ability install slots (`102/105/108/111`), Rename (`20` → gump `0x5DB2E22C`), and action buttons `200..217` (Open Ship Hotbars, Embark, Embark/Disembark Followers, Targeting Mode, Reload Cannons, Launch/Dock Ship, Throw Overboard, Ready Crew, Send Crew Below, etc.; `#11876`).
- **Four Ship Hotbars** (opened via `[ShipHotbars`; **Captain-only** `#15972`; the server re-sends each as a new `0xDD` every 3.0 s — median 3.01 s over 6,829 refreshes in four captures, ~915 opens each in `181501`):
  1. **`0x492824C5` — Status:** Ship name, Hull / Sails / Guns numeric `cur/max` and `%`. (0 buttons.)
  2. **`0x69C42589` — Abilities & Repair:** 4 ability slots, buttons `14/15/16` (turn/action controls), button `13` (Ship Repair). Each installed ability (e.g. Mariner's Fortune) shows its own `Ready`/cooldown line in the left column, and the first such line in the gump is an ability's. Ship Repair's status (`Ready`, or its cooldown like `2m 26s`) is the text laid out within 48 px of button 13 (`{ text 267..285 286 … }{ button 272 254 2151 2154 1 0 13 }`; checked on 6,905 hotbars). The runner and the viz read it by that rule: `harness/fishing_combat.py:_repair_status`, `viz/src/boating.ts:parseShipRepairStatus`.
  3. **`0x1B2DDD64` — Controls / Cannons / Compass:** Targeting Mode (`Hull`/`Sails`/`Guns`, buttons `1`/`2`), Port & Starboard cannon fire (`3`/`4`, with ammo/ready count), 8-way compass (`5`=NW, `6`=N, `7`=NE, `8`=W, `9`=TurnLeft, `10`=Stop, `11`=TurnRight, `12`=E, `13`=SW, `14`=S, `15`=SE), plus `16`/`17`.
  4. **`0x66B1ACF3` — Crew:** Lists up to 3 crewmembers (`Yenene`, `Bess`, `Pyrena`), per-crew action buttons `10/20`, `11/21`, `12/22` when on deck, plus bottom buttons `1` (Ready Crew / Send Below) and `2` (Crew Attack / Stop).
- **Ship Repair Kit (`0x4BCB6173`):** opened via hotbar button `13`, `[Repair`, or dclicking `ship repair kit` (`0x649E`). Shows exact Hull/Sails/Guns HP and repair amount (`383` / `595` / `630`). Buttons: `2`=Repair Hull, `3`=Repair Sails, `4`=Repair Guns. It reads one of three states:
  - `Ready for Repairs`: a repair button is taken.
  - `Repairs Underway`: a repair is at work. It takes 10.3–11.1 s to land (n=7), and the hotbar reads `Ready` throughout.
  - `Repair Cooldown <t>` / `Fray Remaining <t>`: in combat. The rest of the cooldown is dropped when the fray ends (hotbar back to `Ready` with 30 s–2m14s of cooldown left, n=6; `#17464`, `#5740`), so the wait before the next repair is the smaller of the two times (`fishing_combat._kit_wait`). The system message in combat is `You must wait N seconds before this ship may repaired again in combat (combat expires in 30 seconds)`.
  - The server never refreshes or closes this gump; left open it shows the state of the moment it was opened. The runner closes it with button 0 (`fishing_combat.plan_ship_repair`).
  - `#11877` says a repair needs the player stationary for 10 s.
- **Crew Hiring (`0x0B493B43`):** shows profession (`Fisherman`, `Carpenter`, `Pilgrim`, etc.), rank (`Veteran`, `Master`), ability, ship bonuses, hits/damage/armor, loyalty, cost, `Hire Crewmember` (`button 2`).

### 3.3 Spyglass & ocean radar (`0xAC42384C`)

- Usable only while onboard a ship (`#8528`). Crafted via Tinkering (`0x14F5`, `#12482`).
- **Search Radius (`#4688`, `#4863`, `#8261`, `#12484`):** scales with Cartography + spyglass material; **Player Ship radius is 50% of Other radius** (Logan's agapite spyglass + 120 Cartography: **`Player 82`**, **`Other 164`**).
- **Rows:** each contact is an icon, a name text whose hue is the contact's colour, and a `<N> Tiles <Direction>` text (8-way compass word). The icon alone says ship, fishing spot or boss; a ship row's class comes from the name's hue. One table is used by the runner, the proxy alarm and the viz (`harness/fishing_spot.py:_classify_spy_row`, `harness/boat_alarm.py:classify_ship_hue`, `viz/src/boating.ts:classifySpyglassHit`):

  | Contact | Icon | Hue | Grounding |
  |---|---|---|---|
  | Fishing Spot | `tilepic 28837` | `text_hue 2603` (blue) | `#4688`, `#12484`, 2,702 rows in `181501` |
  | NPC Ship | `tilepichue 5363` | `2102` (grey) | seen live |
  | Unknown Player Ship | `tilepichue 5363` | `1256` (orange; 16× `a galleon` in `181501`) | seen live |
  | Friendly Player Ship | `tilepichue 5363` | green (`#4688`); the code's set is `60–75`, `2125–2130`, `1436`, `2207` | hue set `[INFERENCE]`: never seen in a capture |
  | Infamous (30+) Player Ship | `tilepichue 5363` | red (`#4688`); the code's set is `32–40`, `2113–2118`, `1157`, `1645` | hue set `[INFERENCE]`: never seen in a capture |
  | Ocean Boss | any other icon | pink (`#4688`) | not seen in a capture |

  Every captured ship row has hue `2102` or `1256`. A ship row whose hue is in none of the sets is treated as an Unknown Player Ship, so it rings the alarm and is evaded.
- **Gump `0xAC42384C` buttons:**
  - `100 + row`: Track via Quest Arrow (`0xFF sub 0x1A` → exact `(x, y, -5)`).
  - `200 + row`: Plot on Map (`0x90` + `0x56`).
  - `1` / `2` / `3`: Filter toggles (`Ships`, `Fishing Spots`, `Bosses`).
  - `10` / `11`: Prev / Next page.
  - `12`: Toggle **Continuous Search** (auto-searches every 6 s while Captain — the captured scans are 6.0–6.1 s apart; auto-swaps to next best spyglass in pack on wear-out, `#12484`). ON is button 12 drawn with art `2154` and its label in hue `63`; OFF is art `2151`, hue `2655`. The viz reads the art (`boating.ts:parseSpyglassGump`); the runner reads the art or a `Continuous Search: On` line (`fishing_spot.parse_spyglass_gump`). In `181501`, Logan wore out **3 spyglasses** in 42 minutes (~1 per 13 min with Continuous Search on).

### 3.4 Fishing Spots, nets, Fishing Codex & Harvest Aspect

- **Fishing Spots (`#11644`, `#11645`):** Found with Spyglass. Each spot is a multi-item water cluster at `z ≈ -5` (30–100+ decorative items) matching one of 11 themes (Barrel Wreck, Crashed Cargo Ship, Dead Fisherman, Marsh Fishing, Murder Raft, Mushroom Formation, Net Fishery, Submerged Rowboat, Thatched Raft, Vines & Strange Stone, Whalebones). Clickable spot graphics observed in `181501`: `0x70B9`/`0x70C1` (basket), `0x7094` (swordfish), `0x3421`/`0x3486`/`0x348E`/`0x34AC`/`0x34B0` (animated rocks/ripples), `0x683B`/`0x683E`/`0x683F` (foliage hue 2897), `0x6BF9` (rowboat), `0x99B1` (mushroom hue 2142), `0x1444` (barrel hue 2825). The full list the runner throws at and the map marks, 27 graphics from `181501`, `205751`, `233551` and the user's Razor scripts, is `harness/fishing_spot.py:FISHING_SPOT_GRAPHICS` (= `viz/src/boating.ts:FISHING_SPOT_GRAPHICS`); an item labelled `fishing spot` counts too, and props above `z = 3` do not.
- **Fishing interaction & timing:**
  - **Direct dclick (`0x06`) on a fishing spot item** automatically throws a Leather Fishing Net from the backpack (alternatively, dclicking a net prompts `Which fishing spot or SOS location do you wish to target?`).
  - Throwing spawns a **3×3 fishing net overlay** (`0x0DC8`, `0x0DC9`, `0x0DCA` center, `0x0DCB`, `0x0DD1`–`0x0DD5`) at `z = -5`.
  - **Refusal window:** the server refuses a click up to 3.50–3.52 s after an accepted throw (`Someone is currently fishing that spot and you must wait a few moments.`, ~3,019 refused clicks in `181501`, `205751`, `215327`, `233551`) and none later (`#17471`).
  - **Cadence:** the user's own throws in `181501` were a median **`3.59 s`** apart (`n = 219`). The runner throws a flat 3.55 s apart (`fishing_spot.THROW_CADENCE_S`) with no humanized delay (user 2026-12-31: "net throwing doesn't need humanized delay since players use razor scripts for that", `#17470`).
  - **A net is an item use like any other** (measured 2027-01-01 over `181501`, `205751`, `215327`, `233551`, `20261231_213615`): of 24 items double-clicked within 0.45 s after a throw, all 24 were refused ("You must wait to perform another action."); from 0.5 s on most went through. It holds the other way too: of 75 nets clicked within 0.45 s after another item 39 were. A heal potion clicked right after a throw is lost.
  - **A throw costs no shot:** of Logan's swings at one monster, 245 had a throw in the air (122 of them its click) and 1,407 had none: 2.18 s apart (median) either way, and the same bite out of the monster's hits bar (8.9-9.2 % with, 9.1 % without; `#17491`).
  - **Range:** throws succeeded cleanly at Chebyshev `4–12` tiles (`fishing_spot.FISHING_RANGE = 12`); `You must be closer to that fishing spot to use it.` began at Chebyshev `14–15` (`Euclidean 16.16`). Moving away mid-cast yields `You are too far away from that location to continue fishing.`
  - **Exhaustion:** ends with `You have completely fished out that location.` (17 spots fished in 42 min ≈ **2.5 min/spot** including sailing and combat).
- **Nets & durability (`#11646`, `#11648`, `#17454`, `#17467`):**
  - All nets share graphic `0x0DCA`. The name tells the kind, the hue does not: `special fishing net` / `special fishing net : N` is special; `fishing net`, `exceptional leather fishing net`, `exceptional bronzehide fishing net` are crafted (a crafted net takes its leather's hue). A container packet carries no name, so an unnamed net is asked about (`actions.item_query`, `0xFF sub 9`) before it is classed (`fishing_spot.is_special_fishing_net`, `unnamed_loot`).
  - **Crafted Fishing Nets:** 50 base uses + 25 Exceptional/Mastercrafted + leather material bonus (up to Avarhide `+18% / +113 uses`). Breaks with `Your fishing net has broken.` (1 broke in `181501`).
  - **Special Fishing Nets:** single-use, stackable, 75% Fishing Creature Spawn (25% MIB chance) / 25% Special Fish.
- **Catches & progression:**
  - Regular & cooking catches: `raw fish` (`0x1E1E`), `raw large fish` (`0x09CC`), `crab` (`0x44D1`), `lobster` (`0x44D3`), `raw fish fillet` (`0x1E1C`, from carving sea monsters).
  - Unique / Aquarium / Trophy fish (`You have caught something unique.` → `You have caught: <Name> (W stones in weight).`, `[will dry out in 6h]`): observed `Reef-Tender`, `Thornback Ray`, `Hermit Crab`, `Hawkfish`, `Lionfish`, `Barracuda` (198.4 stones), `Bulletfish`, `Halfmoon Tuna`, `Red Dart`.
  - **Harvest Aspect:** `+1 min` warmup (`Harvest aspect armor activated.` → `Harvest skill and yield bonuses are available.`), XP ticks on catches (`(Harvest Aspect …/500 xp)`).
  - **Fishing Codex (`0xE49F9D7B`, `a blessed codex of fishing` `0x2E78`):** 5 Stances (`Snipe`, `Pin Down`, `Skewer`, `Strafe`, `Heave`), 2 Finishers (`Run Through`, `Salvo`), 3 Abilities (`Rouse` +40% crew dmg 15s, `Scourge` +2 impale targets 15s, `Buoy` heal crew 7.5%) displayed in Abilities Hotbar **`0xEBAF1CCE`**.
  - **Captchas:** `0` captchas appeared across all 17 fishing spots in `181501`. `#11644` and `#8148` say a player fishing on a ship still has to pass captchas, in the passage on fishing poles; `[INFERENCE: net throws at fishing spots may trigger none, or few]`. The runner watches for the harvest captcha gump at sea all the same and holds its throws while one is up (`docs/FISHING_LOOP.md`).

### 3.5 Sea monsters, ship combat, castaways & ocean hazards

- **Fishing-spot spawns (`Something emerges from the water!` — 12× in `181501`):**
  - `sea serpent` (8×), `a termite` (5× — **chews directly on the ship hull**, `*chews on the ship*`, `-19` to `-181` Hull HP per chew), `a watery leaper` (3×), `a deep crawler` (3×), `a blood daemon` (1×), `a sand crab` (1×).
  - Sea monsters apply entangle/hinder (`The creature clinches you in place!`) and armor pierce (`They bite down on your armor…`). Corpses can land on deck (moving with `0xF6`) and can be carved for raw fish fillets.
  - **Weapon reach aboard:** Logan's trident swings from the deck landed at up to 10 tiles and never farther (1,157 swings: 23 at 10 tiles; `#17466`, `harness/fishing_combat.py:WEAPON_REACH`).
  - **Bandage:** the begin line is cliloc `500956` (`You begin applying the bandages.`), not speech; a bandage takes 10.0 s to apply (`181501`, n=40).
- **NPC ships:** Multiple hostile NPC ships patrolled the ocean (`raider`, `norse`, `vile`, `ossuarian`, `lizardman`, `drow`, `pirate`, `submerged`, `explorer`, `tradesman`, `fisherman`). Passing within cannon range triggered heavy broadsides (cannonballs `0x0E73` hue 2493, explosions `0x36CB`, splashes `0x352D`), damaging Hull, Sails, and Guns simultaneously (e.g. `+112.5m–113.5m`: Hull `-847`, Sails `-722`, Guns `-960`), which Logan & Carpenter crew (`Yenene`, `Pyrena`) repaired via `*repairs ship*` and Ship Repair Kits.
- **Castaways (`#4431`, `#12654`, `#12655`, `#17463`):**
  - Occasionally spawn at Fishing Spots (observed: `Kelsey the castaway` → Corpse Creek; `Taurin the castaway` → Cambria).
  - **Must uncover at least one sea monster first** (`#4431`; otherwise `Danger still lurks in the water and you must fish and uncover it first before you may do that.`).
  - The server deletes a castaway still on the spot the instant the spot is fished out (`#17463`, n=1), so it is taken aboard before the last net.
  - Accept within 8 tiles (`Accept Escort` context menu or `"I will take thee"`): castaway boards ship and rides inside `0xF6`.
  - Reaching the destination town's Guard Zone (or dclicking a Dockmaster there) completes the rescue (`Thank the gods, I've arrived home!`) and adds **Pending Salvage** (`1 Crew Contracts added to pending salvage`).
- **Other ocean alerts:** Lawless region transitions (`You are now entering / have left a lawless region.`, e.g. Corpse Creek waters around `793, 806`) and Contested Ocean Boss spawns (`A contested ocean boss will spawn shortly at (2587, 2886, -5)`, `#6417`).

Pack weight at sea, the runner's tuning values and its routing are in `docs/NOTES.md` and `docs/FISHING_LOOP.md`.

---

## 4. World model & proxy: boating support (`harness/world/`, `harness/proxy.py`)

### 4.1 Ship movement and the `boats` table

- **Parse:** `harness/world/parsers.py:_p_boat_move` decodes `0xF6` into `boat_serial`, `speed`, `moving_dir`, `facing_dir`, `x`, `y`, `z` and `entities: [{serial, x, y, z}]`.
- **Apply:** `harness/world/runtime.py:_h_boat_move` moves the ship multi (`upsert_item(..., data_type=2)`, graphic and hue kept) and every carried entity: self (`x/y/z`, `position_absolute = True`, direction kept), a known mobile, or a known item. It prunes once, after all of them have moved and only when self was among them, so the ship, its deck components and its crew are not dropped as self advances. No event is emitted per move; the state carries the result.
- **`StateStore.boats`** (`harness/world/state.py`): `boat_serial -> {facing, moving, speed, x, y, z, t, passengers}`, exposed by `StateStore.snapshot()` as `world["boats"]` with hex-string keys and passengers. An entry is dropped when its multi is removed or pruned (`StateStore.remove_item`, `_remove_many`).
- **`passengers` refreshes only on `0xF6`.** A stopped ship keeps listing a passenger who has left it, and a freshly launched ship lists nobody until it moves (the first `0xF6` carrying Logan came 2.9–170 s after `You launch the ship.`). The list says who the last move carried, not who is aboard now. The runner takes a ship for its own for good only after a `0xF6` lists the character; until then it takes the ship multi whose deck box holds the character's tile (`docs/FISHING_LOOP.md`).
- **Turns:** a turn deletes the multi and re-sends it as the next packet (section 2.2). `runtime._h_delete` parks the deleted ship's `boats` entry in `WorldRuntime.deleted_boat`; `WorldRuntime.feed_packet` moves it to `WorldRuntime.turned_boat` for the next S2C packet alone; `runtime._h_update_item_sa` re-creates the entry when that packet is the ship's `0xF3` (`facing = (graphic & 3) * 2`, `moving` and `speed` 0, passengers kept). One entry at most is held, for one packet, whatever the clock. A delete not followed at once by the `0xF3` leaves nothing behind.
- **"The ship is gone"** means its key is absent from both `world["boats"]` and `world["items"]`. That is true after a sinking, and also after docking, a recall and a facet change.
- **`MoveAuthority`:** the `0xF6` branch of `harness/proxy.py:SessionTap._s2c_packet` finds self among the carried entities and calls `ma.on_self_position(x, y, z, facing)` (the character's facing kept), so `movement.pos` follows the ship.

### 4.2 Gumps and the Spyglass scan origin

- **Hotbar refreshes replace in place:** `state.py:REPLACE_IN_PLACE_GUMPS` holds the four Ship Hotbars (`0x492824C5`, `0x69C42589`, `0x1B2DDD64`, `0x66B1ACF3`) and the Spyglass gump (`SPYGLASS_GUMP_ID` = `0xAC42384C`). `StateStore.open_gump` removes any older entry with the same `gump_id`, whatever its serial, before storing the new one, so the refreshes every 3 s do not push the closed Dockmaster, Ship Menu or Repair Kit gumps out of the ring of the `CLOSED_GUMPS_MAX` = 20 newest closed gumps.
- **`StateStore.spyglass_scan`:** each time the Spyglass gump opens or refreshes (and self's position is known), `open_gump` records `{x, y, z, t}` of self. The snapshot exposes it as `world["spyglass_scan"]`; the viz anchors the radar contacts there, so they stay fixed in the world between scans.

### 4.3 Other packets

| Packet | Handling today |
|---|---|
| `S2C 0xFF sub 0x1A` (quest arrow) | `parsers._p_quest_arrow` → `world.tracking.arrow` / `hits`; events `quest_arrow_set` / `_cancel` / `_clear` |
| `C2S 0x03` (ASCII speech) | `parsers._p_ascii_speech` → `speech` event (`runtime._h_speech`) |
| `S2C 0x27` (lift refused) | `lift_reject` event with its `reason` (`runtime._h_lift_reject`) |
| `S2C 0xBF 0x14`, `C2S 0xBF 0x13` / `0x15` (context menu) | `popup`, `popup_request`, `popup_select` events |
| `S2C 0x90`, `S2C 0x56` (Spyglass map and pins) | none: counted in `WorldRuntime.unhandled` |
| `C2S 0xBF sub 0x2C` (targeted item use) | none: counted as unhandled `0xBF` |

### 4.4 Dockmasters

- **Seed (`harness/data/dockmasters.json`):** 29 dockmasters, one of them `hidden` (`pub_sunken_city`: open water with no Dockmaster, live 2026-12-31; a `hidden` seed row is never used): 28 `public` (from the DTF library's `Public Dockmasters` + `Alliance Dockmasters 2` tomes) and `DTF Guild House (BigDockEnergy)` (`kind: "allied"`, `4156, 1425`, `0x0078D1EF`).
- **Store (`harness/dockmasters.py`, `harness/memory.py` schema v8):** the `harness.db` `dockmasters` table (`id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden`) merges over the seed rows by `id`, `serial`, or proximity (`MERGE_RADIUS` = 24 tiles on the same facet); `dockmasters.load_dockmasters` returns the merged list. Kinds are `owned`, `allied`, `public` (`dockmasters.KINDS`). Outlands does not expose house access or alliance on a dockmaster's mobile packet (`notoriety == 7` for public, allied, owned and private ones alike), which is why the list is kept.
- **Learning:** `harness/world/runtime.py:_gump_open` emits `dockmaster_used` whenever Dockmaster gump `0xC3F338D5` opens, for the last double-clicked or else nearest dockmaster mobile within 22 tiles (`runtime._nearest_dockmaster`). `dockmasters.record_used` persists it without downgrading an existing kind.
- **API (`harness/viz_server.py`):** `GET /api/dockmasters` returns the merged list; `POST /api/dockmasters` upserts (add or reclassify `owned`/`allied`/`public`) and hides.

### 4.5 Player-ship alarm (`harness/boat_alarm.py`)

- **Where it runs:** `boat_alarm.PlayerShipWatch`, one per live session, fed with each batch of world events from `proxy.py:SessionTap._world`. When it fires, the proxy logs the proxy event `player_ship_spotted` (`source`, `kind`, `name`, `distance`, `direction`, `count`) and plays `alerts.foghorn()`. Replays have no watcher and play nothing (`tap.alarms` is set for live sessions only).
- **Spyglass source:** `boat_alarm.parse_spyglass_player_ships` takes the ship rows (icon `5363`) of each Spyglass gump whose hue is neither NPC `2102` nor in `FRIENDLY_HUES`: `player_infamous` for a hue in `INFAMOUS_HUES`, else `player_unknown`.
- **How it decides to ring:** every threat row is remembered as a contact (kind, name, distance, bearing) for `CLEAR_S` = 15 s after its last sighting. Spyglass names are ship types (`a galleon` on 111 of 132 player-ship rows), so a remembered contact stands for a new row only if the ship could have sailed there (`boat_alarm.least_displacement`): at most one scan's travel (`SCAN_S` = 6 s at `MAX_CLOSING_TPS` = 16 tiles/s, plus `JUMP_SLACK_TILES` = 10), and within `REARM_TILES` = 70 of us at most `NEAR_JUMP_TILES` = 35. The 16 tiles/s and the 35 tiles are tuning values `[INFERENCE]`. The alarm rings for:
  - a row that matches no remembered contact: a new ship, also when another left in the same scan so the count is unchanged, and a red ship among known orange ones;
  - a known contact coming inside `CLOSE_TILES` = 60 tiles, once per crossing: again only after it has been out past 70;
  - a contact back after a missed scan when the scan shows more threats than the last scan that showed any. A lone contact missing one scan and back where it was stays quiet.

  When several rows ring in one scan, the event names a red one before an orange one, then the nearest.
- **Visual source:** while the character is aboard a ship (listed by a ship's `passengers`, or at `z <= -1`), `boat_alarm._direct_visual_player_ships` takes player mobiles (`flags & 0x20`, notoriety not 2 or 7) that are carried by another ship or are at `z <= -1`; the alarm rings when a serial not seen in the previous check appears.
- **Sound (`harness/alerts.py:foghorn`, `sound_wav("foghorn")`):** a 1.55 s 16-bit mono WAV at 22050 Hz: three ship's bell strikes (`698.46 Hz` with bell partials) at `0.00 s`, `0.17 s`, `0.34 s`.

---

## 5. Visualizer: boating support (`viz/`)

The pure helpers are in `viz/src/boating.ts`; `viz/src/components/MapGrid.tsx` draws, `viz/src/App.tsx` wires the panels and the alarm.

### 5.1 Map (`MapGrid.tsx`)

- **Zoom:** `MIN_ZOOM` is `0.5` px/tile. Facet chunks are drawn with `ctx.imageSmoothingEnabled = z < 1`. Below 2 px/tile the walk-memory underlay and the ground-item dots are not drawn.
- **The `boat` pill** appears while a Ship HUD or any ship is in the scene, is on by default and is remembered in `localStorage` (`viz.mapBoat`). With it on (the boat overlay), the walk-memory underlay and the walk trail are hidden and everything below in this section is drawn.
- **Trail:** a trail segment longer than `OCEAN_WRAP_JUMP` = 32 tiles is skipped, so neither the world wrap nor a recall draws a streak.
- **Ships and houses (`boating.ts:classifyMultis`, `isShipMulti`):** a `data_type == 2` multi is a ship when it is in `world.boats`, at `z == -5`, or has a multi id below `0x60`; otherwise a house. The own ship is the one whose `passengers` list self or whose footprint holds self's tile. Ships are drawn with their `multi.mul` footprint (a chevron at wide zoom or while the footprint loads) and a bow arrow along the facing: the own ship in teal, every other ship in one coral/slate style. From 6 px/tile the own ship's Hold hatch and tillerman are marked (`ShipMulti.holdPos`, `tillermanPos`).
- **Fishing Spots and nets (`boating.ts:detectFishingOverlay`):** ground items at `z <= 3` with a graphic in `FISHING_SPOT_GRAPHICS` or a `fishing spot` label are clustered (Chebyshev 5) into one diamond marker per spot, with a dashed cast-range ring of `FISHING_CAST_RANGE` = 12 tiles from 1.5 px/tile. Net tiles (`NET_GRAPHICS` at `z == -5`) are outlined. The spot's items, the net tiles and the decorative water items within 4 tiles of a spot are not drawn as item dots.
- **Spyglass radar (`boating.ts:parseSpyglassGump`, `radarHitMatchesExact`):** dashed rings for the `Player` and `Other` search radii round the scan origin; for each contact a 45-degree arc at its distance (22.5 degrees each side of its compass word) and a marker with a label at the arc's midpoint, coloured by kind (`SPYGLASS_COLORS`): diamond for a Fishing Spot, triangle for an NPC ship, double ring for a player ship, circle for a boss. A contact already shown exactly (the tracked arrow for a spot, a ship multi in view for a ship) is not drawn again. Off-screen Unknown and Infamous player ships and bosses get an edge chevron. The overlay is drawn at half opacity when the scan is older than 15 s.
- **Where the contacts are (`/api/ocean/belief`, `harness/ocean_belief.py`; `boating.ts:matchTracks`, `trackHeading`, `seamTile`):** polled every 2 s while the Ship panel or this layer shows, whether a runner plays or not. A contact the belief follows is drawn from its track instead of the arc and midpoint above (`matchTracks` pairs rows and tracks by name, kind and nearest distance); a row without a track, and every row without a belief, keeps the arc. A track shows:
  - its cloud, the places it may be, as small dots in the kind's colour, and the marker at the cloud's middle. A Fishing Spot's diamond is hollow while the spread is over 6 tiles (`BELIEF_PINNED_TILES`);
  - a ring of the spread's radius when that is over 6 tiles, fainter the wider it is. Clouds wider than 150 tiles (`BELIEF_LOST_TILES`) are not drawn;
  - an arrow of 15 s of travel when under half the cloud lies still and it moves faster than 1 tile/s;
  - round an NPC ship known to within the ring: slate at 14 tiles for a passive crew, coral at 21 for a hostile one, as far as their cannons reach (`docs/NOTES.md` "NPC cannons reach 21 tiles"). A ship in view gets this ring only, its hull being drawn already;
  - a player ship's label, edge chevron included, ends with its `INF ≥ N` or `INF ?` (`infamyText`), in view too.
  Contacts not seen for 15 s stay, dimmed, until the belief drops them. Across a seam, east-west or north-south, a track is drawn on our side.
- **Tracking arrow (`world.tracking.arrow`):** a pin at the exact destination, a dashed line from self, and a caption with the distance (`boating.ts:oceanDistance`); across a seam the line is left out and the caption says `(wrap)`.
- **Friendly dockmasters:** with the boat overlay on, `/api/dockmasters` entries of the facet are drawn at every zoom as anchor markers coloured by kind (`DOCKMASTER_COLORS`: owned `#facc15`, allied `#4ade80`, public `#2dd4bf`), with hover details. Clicking one pins it: a dashed line and crosshair (or an edge chevron) with distance and bearing across the wrap (`oceanDistance`, `compassBearing`); the pin is kept in `localStorage` (`uo-viz-tracked-dock`) and shown in `ShipPanel`.
- **Land NPCs:** with the boat overlay on, `world.npcs` and live or stale `notoriety === 7` mobiles that no ship carries and that are not castaways are hidden (`boating.ts:isBoatLandNpc`). Players, crew, castaways, sea monsters and other ships' crews stay.
- **Runner route:** the intent's `route` (the fishing runner's planned waypoints) is drawn as a dashed line from self, broken where it crosses a seam (`boating.ts:overSeam`); orange while the intent kind is `evade`.
- **Runner helm (`intent.ai.helm`, from `harness/loop_ocean.py`; `boating.ts:ghostHull`):** the course the pilot chose, bright cyan; the other commands it weighed, faint grey; and our hull, dashed, where its way ends, facing as it faces now. Sent again each second under way.

### 5.2 Ship panel (`viz/src/components/ShipPanel.tsx`, `boating.ts:parseShipHud`)

Shown in the left column under `SelfPanel` whenever `parseShipHud` returns a HUD: the own ship is identified, or one of the four ship hotbars is open. It shows:

- **Header:** ship name (first line of the Status hotbar), facing, speed and direction of travel or `stopped` (`boating.ts:shipSpeedTps`: `100 / speed`, 0 when the last `0xF6` is older than 2.5 s), a count of player ships on the Spyglass, and the alarm's `bell on/off` and `test` buttons.
- **Integrity:** Hull, Sails, Guns bars from the Status hotbar (red under 40 %, amber under 75 %); `repair` status (`parseShipRepairStatus`); `target` (Targeting Mode from the Controls hotbar).
- **Hold:** the `[N/125 items]` count from the hatch's label, else the number of loaded items; doubloons, gold and fish counted from the Hold's loaded contents.
- **Escort:** a castaway aboard, with its town when its label gives one.
- **Crew:** the names of the Crew hotbar, each with its hit-point percentage when a mobile of that name is in view.
- **Tracking:** the quest arrow's text, coordinates and distance; the pinned dockmaster with kind, distance, bearing and a `× clear` button.
- **Spot skill** (`fisher` of `/api/ocean/belief`; `boating.ts:skillBar`): the skill plain / with Mariner's Fortune, and a bar of its parts (Fishing, links, harvest, ship, net) against the 205 at which small fish stop. Parts not seen yet are listed with `?` and a tooltip saying where the game shows them; parts read over an hour ago are dimmed; `Harvest tier full` when the tier earns nothing until upgraded. Hidden while no part is known.
- **Spyglass:** `continuous` or `manual`, the `P:`/`O:` radii, the scan's age, and every contact with its colour, distance and direction. With an ocean belief, a row also carries (`boating.ts:trackChips`, reasons in the tooltips): `EVADE` or `WATCH` for a player ship, `INF ≥ N` for the least Infamy that explains how far off it showed, or a dim `INF ?` when it showed no farther off than its hull would with none (its Infamy is then unknown, not zero), `PASSIVE` for an NPC crew that never fires, the range rate from 0.5 tiles/s (`-5.8/s` is nearing), and `±N`, the tiles its place is known to.

### 5.3 Fishing job panel and Jobs page

- **`viz/src/components/FishingJobPanel.tsx`** is shown in the left column while the intent belongs to a fishing run (`viz/src/fishingjob.ts:runningFishing`: `loop == "fishing"` and the kind not `done`, `break_due` or `stopped`). It shows the elapsed time, a phase badge (`fishingjob.ts:fishingPhase` maps the runner's intent kinds `travel`, `launch`, `sail`, `to_spot`, `fish`, `fight`, `loot_corpse`, `evade`, `castaway`, `to_dock`, `dock`, `home`), the intent's text and target, and the tally: special nets, spots fished, sea serpents and kills, shipping crates, castaways, evasions and repairs.
- **`viz/src/components/FishingJobs.tsx`** is the fishing tab of the Jobs page (`#jobs/fishing`).

### 5.4 Alarm in the browser (`boating.ts:stepPlayerShipAlarm`, `playFoghorn`; `App.tsx`)

- In live mode with a Ship HUD, `App.tsx` steps `stepPlayerShipAlarm` on each Spyglass scan. It is the twin of `boat_alarm.PlayerShipWatch`'s Spyglass rule, with the same constants (60, 70, 15 s, 6 s, 16 tiles/s, 10, 35). It has no visual source of its own; it also rings for the proxy's `player_ship_spotted` event, which covers that.
- `playFoghorn` plays `GET /api/sound/foghorn.wav` (`viz_server.py` serves `foghorn`, `eerie`, `spirit`, `toll` from `alerts.sound_wav`) and falls back to a Web Audio synthesis of the same three strikes.
- `bell on/off` mutes the browser alarm (kept in `localStorage`, `uo-viz-boat-alarm`); `test` plays it. On `localhost` / `127.0.0.1` the browser stays quiet for 5 s after a `player_ship_spotted` event, since the proxy has played the sound on the same machine.
- Python and the viz share one fixture: `harness/testdata/boating_gumps.json` = `viz/src/fixtures/boating_gumps.json` (captured Spyglass gumps, the row-class table and a captured player-ship pass). A test asserts the two copies are equal.

---

## 6. Tests

| File | Covers | Run |
|---|---|---|
| `harness/test_world_units.py` (`test_boat_move_and_hud_gumps`, `test_boat_turn`) | `0xF6` decode and application (ship, self, crew and Hold move together; a land item left behind is pruned), `world["boats"]`, `C2S 0x03` speech, hotbar/Spyglass replace-in-place with a closed Dockmaster gump kept, `spyglass_scan`; a turn keeps the ship tracked, a ship deleted for good leaves nothing | `python harness/test_world_units.py` |
| `harness/test_boat_alarm.py` | the foghorn WAV, the alarm's rules on synthetic scans and on the captured pass, the row-class table, the fixture copies being equal, the visual source | `cd harness && python -m unittest test_boat_alarm` |
| `harness/test_dockmasters.py` | seed load, store upsert/hide/learning, `dockmaster_used` on the Dockmaster gump | `cd harness && python -m unittest test_dockmasters` |
| `harness/test_boat_dock.py` | Dockmaster gump parsing, opening by double-click and by context menu, launch, Shipping Crate and Dock Ship replies, waits held through a world save, `paced_drag_drop` | `cd harness && python -m unittest test_boat_dock` |
| `viz/src/boating.test.ts` | `classifyMultis`, the Hold on every facing, `parseSpyglassGump` against the shared fixture, `parseShipRepairStatus`, `radarHitMatchesExact`, `parseShipHud`, `detectFishingOverlay`, wrap distance and bearing, `fishingPhase`, `isBoatLandNpc`, `stepPlayerShipAlarm` on the same cases as the Python alarm, `matchTracks`, `trackChips`, `trackHeading`, `seamTile`, `overSeam`, `skillBar` | `cd viz && bun test src/boating.test.ts` |
| `harness/test_ocean_view.py` | `/api/ocean/belief`: two searches make tracks, a clock going back or far ahead starts over, one belief per character, unavailable cases, the spot skill's events | `python harness/test_ocean_view.py` |
| `viz/src/multis.test.ts` | `houseOf`, `houseAt` | `cd viz && bun test src/multis.test.ts` |

`viz/package.json` runs tests with `bun test`, builds with `bun build.ts` (`bun run build`) and type-checks with `tsc --noEmit` (`bun run typecheck`). The runner's own tests are listed in `docs/FISHING_LOOP.md`.

---

## 7. Confirmed planning decisions (2026-12-30)

- **Viz zoom-out:** Add wider ocean zoom-out (`MIN_ZOOM` down to `0.5` px/tile). In the code (section 5.1).
- **Ship HUD panel:** Dedicated Ship HUD panel on the Live page, **auto-shown while onboard a ship**. In the code (section 5.2).
- **Ship hotbar gumps:** Deduplicate / replace in place in `StateStore` (preventing hotbar refresh churn from crowding out closed gumps). In the code (section 4.2).
- **Fishing runner scope:**
  - Target loop: **Spyglass → Fishing Spots** (crafted Leather Fishing Nets).
  - NPC ships: **Steer around** (avoid cannon range).
  - Castaways: **Rescue** (clear spot spawn → accept escort → deliver to destination town).
  - Orange / Red player ships on Spyglass: **Sail away**.

  How the runner (`harness/loop_fishing.py`) carries these out, its state machine, flags, endings and what it does not do are in `docs/FISHING_LOOP.md`.

---

## 8. Not built

- **`S2C 0x90` / `0x56` parsers (Spyglass map and pins):** not parsed; both are counted in `unhandled`. The Track button's quest arrow gives the destination instead.
- **`C2S 0xBF sub 0x2C` parser (targeted item use):** not parsed; counted as unhandled `0xBF`, so a bandage-self sent this way is not an event.
- **A `boat_move` event:** none is emitted; a consumer reads `world["boats"]` and the moved positions from the state.
- **Live passenger list:** `boats[ship]["passengers"]` is the last `0xF6`'s list; nothing removes a passenger who walks off a stopped ship.
- **World wrap in the world model:** `StateStore.prune_range` compares flat coordinates. After a seam is crossed, what the ship does not carry is out of range and pruned; nothing is kept across it (the fishing runner's `ocean_belief` keeps its own record of the ships and spots).
- **NPC ship versus other player ship on the map:** every ship multi that is not ours is drawn in one style, labelled with its item name or `ship <serial>`; only Spyglass contacts are classed. The ring round a hostile NPC ship is no measured cannon range (section 5.1).
- **Friendly (green) and Infamous (red) Spyglass hues:** the hue sets in `boat_alarm.py` and `boating.ts` come from no capture. A hue outside them is treated as an Unknown Player Ship.
- **`ShipPanel` extras:** no ship coordinates in the header, no crew hit-point bars (a percentage instead), no per-item list of the Hold.
- **Replay test of a whole voyage:** no test replays `20261230_181501` through `SessionTap`; the `0xF6` branch of `SessionTap._s2c_packet` (`MoveAuthority`) has no unit test. The world-model side is covered by `harness/test_world_units.py`.
- **Browser visual check:** there is no automated screenshot or headless-browser test of the boating overlays; `python harness/viz_server.py --replay 20261230_181501` shows them on the capture.
