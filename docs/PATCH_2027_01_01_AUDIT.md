# Codebase Audit — January 1, 2027 Client & Server Patch

- **Date:** 2027-01-01
- **Patch source:** [Patch Notes for January 1, 2027 (`thread 6432`)](https://forums.uooutlands.com/index.php?threads/patch-notes-for-january-1-2027.6432/) (staff post `34078` by `tranq_`; memory store `#17498`–`#17534`)
- **Evidence status:**
  - **Static binary scan completed (`2027-01-01 13:00`):** Read-only inspection of the patched `ClassicUO.exe` (`71,791,280` B, `sha256: 4b2c0202ec2de12b…`) confirmed **protocol version bumped from V12 (`0x0C`) to V13 (`0x0D`)** (`_deltaV12ToV13` in `BuildPacketTable @ 0x1b341d`).
  - **Live V13 wire verification & implementation completed (`2027-01-01 13:40`):** All protocol changes verified across four post-patch captures (`session_20270101_130710`, `session_20270101_132203`, `session_20270101_132311`, `session_20270101_132320` — `0` C2S desyncs, `0` parse failures) and shipped across `harness/` and `viz/`:
    - **S2C `0xFF` sub `0x19` (target cursor, 32 B), found 2027-01-01 15:43 and missed at first:** the server asks for a target with it, no longer with `0x6C` (only its cancel). Until it was decoded no runner saw a cursor: a ship's launch was given up ("no launch confirmation or cooldown after clicking Launch", `session_20270101_144539` 15:43:26) and the home shelf's restock too. Every packet type of four sea captures was then compared with the post-patch ones: nothing else the runners read has gone.
    - **S2C `0xFF` sub `0x25` (`OutlandsDamageNumber`, 21 B):** `ff 0015 00000025 <amount:u32be> <kind:u8> <flags:u8> <source:u32be> <serial:u32be>`, with 16 `DamageNumberType` values (`0..15`, healing at `{8, 14, 15}`, cannon/crew at `9..11`). Decoded into `"damage"` / `"heal"` events and dual-read alongside legacy `"-N"`/`"+N"` `speech_heard` across `tamer.py`, `loop_hunt.py`, `threats.py`, `damage_review.py`, `play_review.py`, `dungeon_day.py`, `crawl.py`, `sim/*`, and `viz/`.
    - **S2C `0xFF` sub `0x24` (`action_delay`, 10 B):** `ff 000a 00000024 <kind:u8> <delay_ms:u16be>` (`kind=0` use/server command, `kind=1` accepted lift; `500`/`1000` ms). Decoded into `state.action_delay` + `action_delay` event; `loop_hunt.py:grab` anchors `lift_ok_t` to completion time.
    - **S2C `0x27` (`LiftReject`, 6 B), `0x2E` (`EquipItem`, 21 B) & `0x78` (`MobileEquip`, 16 B/item):** `0x27` appends `serial:u32be @2` (`proxy.py` clears `agent_held` on match); `0x2E` and `0x78` append a V13 `u8` per equipped item (`_p_mobile_equip` auto-detects 16 B V13 vs 15 B V12 records; `0x3C` stays 26 B/item).
    - **C2S `0xAD` & `0x03` speech-origin trailer (`ANTICHEAT.md` §10 A15):** Both append `0x01` (`SPEECH_MANUAL`) or `0x03` (`SPEECH_AUTOMATED`) after the NUL terminator; `profile.json` keeps `"speech_hue"`. Updated in `actions.py`, `proxy.py`, `world/parsers.py`, and `sim/world.py`.
    - **V13 numeric gump fields & hotbar auto-reopen:** `{ textentrylimited x y w h hue id line limit 2 enter_btn }` confirmed on captcha `0x00000001` and Storage Shelf `Retrieve Items` `0xBEC6217A` (`0xB1` sends unformatted digits; `uo/gumps.py` strips `,` on default `mode == 2` entries; `boat_dock.py` skips re-sending open hotbar startup commands).

---

## Executive Summary

The January 1, 2027 patch is one of the largest client + server protocol updates Outlands has shipped. While **S2C framing will not desync** (because `harness/uo/s2c.py` splits packets by per-packet Huffman flush symbols rather than a fixed length table), several subsystem behaviors **will degrade or break silently** unless verified and updated after the launcher patches `ClassicUO.exe`:

| Priority | Area | Patch Section | Impact Summary | Primary Files |
|---|---|---|---|---|
| **P0 — Breaking** | **New S2C overhead damage/healing packet** | `#17520`–`#17522` | Overhead numbers (`"-57"`, `"+34"`) move out of type-0 speech (`0x1C`/`0xAE`) into a dedicated packet with 15 damage/heal categories (and likely source attribution). Until decoded into `WorldRuntime`, **live tamer safety rules (P1/P2/P24, diver strikes, bleed tick sizing), target `hurt_t`, viz DPS/crawl overlays, `damage_review.py`, `play_review.py`, and 14 `sim/` tools go blind to overhead numbers.** | `harness/world/parsers.py`, `harness/world/runtime.py`, `harness/tamer.py`, `harness/loop_hunt.py`, `harness/crawl.py`, `harness/damage_review.py`, `harness/play_review.py`, `harness/sim/*`, `viz/src/huntjob.ts`, `viz/src/crawl.ts` |
| **P0 — Must Verify** | **C2S packet length table (`C2S_OVERRIDES`)** | All client features | Unlike S2C, C2S has no flush delimiter and frames strictly via `uo/packets.py` (`outlands_packet_table.json` from build `1.0.2.544`). Any new or resized **fixed-length** C2S packet would mis-frame the C2S stream. | `harness/uo/packets.py`, `harness/uo/outlands_table.py`, `harness/proxy.py` |
| **P0 — Must Verify (Anti-Cheat)** | **`"Manually typing"` vs `"Automated speech"` & profile speech hue** | `#17525`, `#17529` | Journal filters now distinguish chat-bar `"Manually typing"` from `"Automated speech"` (client hotkeys, scripts, Razor macros), and own-speech colors moved into a per-mode Chat Modes table. Free-text GM/player replies (`ctl act say`) **must** match manual typing on the wire, while pet/`[`-commands match automated hotkey speech. | `harness/actions.py`, `harness/uo/speech.py`, `harness/proxy.py`, `harness/cuo_profile.py`, `harness/ctl.py`, `harness/tamer.py` |
| **P0 — Must Verify (Safety)** | **Numeric server gump fields & thousand separators (Captcha)** | `#17523` | Numeric gump inputs (*"e.g. vendor prices or the captcha"*) now enforce digits-only and many display thousand separators. If implemented via a new gump layout command (rather than extra args on `textentry[limited]`), `uo/gumps.py` and `real_captcha` would miss the captcha entry and fail to pause/beep or include the text field in `0xB1`. | `harness/uo/gumps.py`, `harness/loop_lumber.py`, `harness/loop_fishing.py`, `harness/captcha_mine.py`, `harness/ctl.py` |
| **P1 — High Value** | **Server-side 200 ms action holdback, S2C action-delay packet & `0x27` lift-reject serial** | `#17501`–`#17505` | Server holds uses/lifts/bandage targets/spells arriving $\le 200\text{ ms}$ early instead of sending `500119`, notifies the client whenever any action delay starts (including `[Rope`), and includes the rejected item serial on lift rejection (`0x27`). Verify `0x27` byte order and back-to-back `0x07`+`0x08` holdback behavior. | `harness/world/layouts.py`, `harness/world/runtime.py`, `harness/proxy.py`, `harness/boat_dock.py`, `harness/loop_hunt.py`, `harness/combat.py` |
| **P1 — World Model** | **Nested container counts without manual open** | `#17517` | Client always knows nested container contents without opening them; Razor `"Auto search new containers"` is obsolete. Check whether login sends `0x3C` for all sub-bags or a new summary packet, and keep `state.containers` scoped to `0x24`-opened gumps. | `harness/world/runtime.py`, `harness/agent_link.py`, `harness/loop_fishing.py`, `harness/healing.py` |
| **P1 — Boating UI** | **Auto-reopen of `[command` gumps on login & per-codex hotbars** | `#17523` | Ship, chivalry, necromancy, and codex hotbars open at logout reopen automatically at login; codices get `[CodexHotbar <skill>`. Verify `[ShipHotbars` / `[AbilitiesHotbar` in `boat_dock.py` don't toggle open hotbars shut. | `harness/boat_dock.py`, `harness/loop_fishing.py` |
| **P2 — Compatible / Opportunity** | **Loot bag on Ship's Hold, own-corpse `"Loot & Equip"`, Skill Mastery Tome orbs, Razor hotkeys** | `#17498`, `#17508`–`#17512`, `#17530`–`#17534` | Existing `pouch.py`, `dropoff.py` (`homes.json` step 3 auto-stores unbound orbs; bound orbs fall through to `to_chest`), and `razor.py` remain compatible. New opportunities: direct corpse-to-Hold looting at sea within 2 tiles and `razor_hotkeys.json` catalog refresh. | `harness/pouch.py`, `harness/dropoff.py`, `harness/data/homes.json`, `harness/loop_fishing.py`, `harness/razor.py` |

---

## First Post-Patch Verification Runbook (Before Any Unattended Task)

Run **one 5-minute attended session** through `proxy.py` (with agent tasks off) immediately after `Outlands.exe` patches the client, then inspect `logs/session_<tag>.jsonl`, `.c2s.raw`, `.s2c.raw`, and `diagnostics` (`unhandled`, `dialect_unhandled`, `parse_failures`, `c2s_desync`):

1. **Login & idle inventory check:** Observe login burst for `c2s_desync` (must be `0`), new `unhandled` S2C/C2S packet IDs or `0xFF` subs, whether `0x3C` arrives for unopened nested bags/pouches (`#17517`), and whether `[ShipHotbars` / codex hotbars reopen automatically (`#17523`).
2. **Speech comparison (`#17525`, `#17529`):**
   - Type `"hello"` manually in the chat bar and press `Enter`.
   - Trigger one Razor `"Say"` hotkey (e.g. `All Guard Me`), one client `Say` macro, and one `[`-command.
   - Compare the raw C2S `0xAD` / `0x03` (and echoed S2C `0xAE` / `0x1C`) bytes and check `ClassicUO/Data/Profiles/<acct>/<srv>/<char>/profile.json` (read-only) for the new per-mode speech color schema.
3. **Combat & healing numbers (`#17520`):** Hit a training dummy or weak mob, take 1 point of damage (or pop a trapped pouch), and drink a heal potion or cast Heal. Capture the new S2C overhead damage/healing packet(s) and check whether `0x1C`/`0xAE` type-0 `"-N"`/`"+N"` lines are completely gone.
4. **Action delay & lift rejection (`#17505`):**
   - Trigger `[Rope` (or double-click an item) to capture the new S2C action-delay start notification.
   - Rapidly double-lift two items (`< 0.3 s` apart) in the client (with Action Queue temporarily toggled off, or out of range) to capture the new S2C `0x27` (or replacement) lift-reject payload carrying the rejected item serial.
5. **Numeric gump & captcha layout (`#17523`):**
   - Open Storage Shelf `"Retrieve Items"` (`0xBEC6217A`) in town to inspect `{ textentry... }` layout tokens and thousand-separator formatting in `gump.lines`.
   - Do 5–10 manual chops/digs until one harvest captcha (`gump_id == 1`) opens, solve it by hand, and inspect its raw `0xDD` layout string and `0xB1` response.

---

## Detailed Findings & Required Changes

### 1. Overhead Damage & Healing Numbers Packet (`#17520`–`#17522`) — **P0 Breaking**

#### What Changed
- *"Overhead damage and healing numbers are now sent through their own packet and drawn by the client."*
- Categorized into **15 types**: `melee`, `spell`, `poison`, `special`, `follower`, `provocation`, `damage taken`, `follower damage taken`, `healing dealt`, `healing received`, `follower healing`, `cannon damage`, `crew damage`, `crew damage taken`.
- The new client Damage Tracker (`#17522`) states *"The breakdown can be grouped by type or by source"*, strongly implying `[INFERENCE]` that the new S2C packet carries **target serial, amount, type enum, and source serial (or source descriptor)**.

#### What Breaks in `uo-harness` If Unchanged

Every subsystem below currently detects damage by matching `ev == "speech_heard"` with `text` matching `^-\d+$` (because Outlands never sent classic S2C `0x0B` live):

1. **Live Tamer & Hunt Safety / Combat Logic (Immediate Gameplay Risk):**
   - `harness/tamer.py:3323-3329`:
     - `self.diver_hit(...)`: detects high-damage diver surfacing strikes (`DIVER_STRUCK` / `DIVER_HIT`) so Logan vacates the dive tile (`tamer.DIVERS`, 8 tiles).
     - `self.shock`: detects charge shock follow-up hits on Logan (`SHOCK_NEAR_S`).
     - `self.reach_watch(...)` (**Playbook P2**): dynamically widens a creature's special/AoE reach during a live run when Logan takes a number outside expected radius.
   - `harness/tamer.py:7746-7773`:
     - Ground hazard learning (**Playbook P1**): marks ground item graphics/hues under Logan or pets as hazardous when overhead `"-N"` ticks land on their tile.
     - `self.p24_hits` (**Playbook P24** — *"Hurt and don't know why: move, then find out"*): steps Logan off tiles dealing unexplained damage.
   - `harness/tamer.py:11469-11475`:
     - `APPROACH_BLEED_TICK`: reads Logan's 3-second bleed tick magnitudes to judge whether stepping into reach (for vet/loot) is safe.
   - `harness/loop_hunt.py:3045-3046, 3276`:
     - `self.hurt_t[serial]`: records when monsters or Logan last took damage (already checks `kind == "damage" or (kind == "speech_heard" and DAMAGE_TEXT.match(...))`).
   - `harness/crawl.py:610-615`:
     - Queries SQLite `events` (`WHERE ev='speech_heard' ... AND data LIKE '%"text": "-%'`) for historical damage-rate weighting.
2. **Live Visualizer:**
   - `viz/src/huntjob.ts:79-85`: live DPS / incoming-damage-per-second meter folds `d.ev === "speech_heard"` matching `DAMAGE_TEXT`.
   - `viz/src/crawl.ts:148-155`: `hitFrom[serial]` combat indicator folds `d.ev === "speech_heard"` matching `DAMAGE_TEXT`.
3. **Post-Run Reviews & Daily Analytics (`AGENTS.md` standing review tools):**
   - `harness/damage_review.py:328-334` (every number on Logan and what caused it — will report `0` incidents/damage!).
   - `harness/play_review.py:437-445` (damage taken by Logan and pets).
   - `harness/dungeon_day.py:266-270`.
4. **Simulator & Calibration Suite:**
   - `harness/sim/world.py`: currently emits synthetic type-0 `speech_heard` `"-N"` packets to drive the unmodified runner in virtual time.
   - `harness/sim/calibrate.py`, `harness/sim/parity.py:280-286`, `harness/sim/ability_audit.py:183-189`, and 11 scanner scripts (`aoe_scan.py:101`, `bard_lat_scan.py:75`, `burst_scan.py:115`, `cast_scan.py:118`, `channel_scan.py:117`, `default_scan.py:171`, `dmg_scan.py:162`, `harpy_scan.py:84`, `shot_scan.py:151`, `sight_scan.py:87`, `soul_scan.py:123`, `wake_scan.py:161`).

*(Unaffected: `healing.py` / `SelfCare` / emergency leave thresholds read `world.self.hits` from `0xA1`/`0x11`/`0x2D`, and `fishing_combat.py` reads hull/player vitals from hotbars and `0xA1`, so core potion/bandage triggers still fire.)*

#### Required Changes
1. **Decode in `harness/world/parsers.py` & `harness/world/runtime.py`:**
   - Parse the new S2C packet (likely a new `0xFF` dialect subcommand or top-level packet ID) and emit structured `damage` (and `heal`, or `damage` with signed/typed fields):
     `{"ev": "damage", "serial": target_serial, "amount": n, "kind": kind_enum, "source": source_serial_or_none}`.
2. **Add one shared helper (`combat.damage_event(ev)` or `world` helper):**
   - Return `(target_serial, amount, kind, source)` for **both** `ev == "damage"` **and** legacy `ev == "speech_heard"` `^-\d+$`!
   - Why dual-read is essential: `harness.db` (`events`) and 350+ historical captures use `speech_heard` `"-N"`. A dual-read helper keeps every historical replay, calibration, and `crawl.py` query working untouched while supporting the new packet live and in `sim/world.py`.
3. **Exploit new metadata in `damage_review.py` & `tamer.py`:**
   - Once `kind` (`melee` / `spell` / `poison` / `special` / `cannon` / `crew`) and `source` are available directly from the packet, `damage_review.py` and `tamer.py` (`reach_watch`, P24) can attribute hits directly instead of inferring between simultaneous animations, DoT buff timer edges (`DOT_DUE_MS`), and nearby casters.

---

### 2. C2S Packet Length Table & Proxy Framing (`uo/packets.py`) — **P0 Must Verify**

#### Risk Analysis
- **S2C (`harness/uo/s2c.py`)**: Safe from framing desync. Every S2C packet ends with the Huffman flush code (`-256`) padded to a byte boundary; unknown S2C packets merely increment `world.unhandled[(S2C, pid)]` or `world.dialect_unhandled[(S2C, sub)]`.
- **C2S (`harness/proxy.py:958`, `harness/uo/packets.py:67`)**: Uncompressed, single-byte XORed, framed solely by `packet_length(plain[i:], overrides=C2S_OVERRIDES)`, where `C2S_OVERRIDES` comes from `harness/uo/outlands_table.py` (extracted from `ClassicUO.exe` `1.0.2.544` `BuildPacketTable`).
- Most Outlands custom C2S extensions use `0xFF` (variable-length `u16be` at bytes `1..2`) or `0xBF` (variable-length), which `packet_length` frames automatically (`-1`). However, if the patched client introduces **any new fixed-length C2S packet** or changes the fixed length of an existing C2S ID (e.g., for lootbag/grabbag notification, thief's target, or ignore-list sync), `_tap_c2s` would slice at the wrong offset and corrupt subsequent packet framing (including walk `0x02` rewriting).

#### Required Changes
1. On the first post-patch session, check `session_<tag>.jsonl` for any `ev == "c2s_desync"` and inspect `diagnostics.unhandled` for C2S packets.
2. Re-run the packet-table extractor against the workspace copy of the patched `ClassicUO.exe` (never touching the install dir directly per `AGENTS.md` Constraint 1) and diff against `outlands_packet_table.json` / `harness/uo/outlands_table.py`.

---

### 3. `"Manually Typing"` vs `"Automated Speech"` & Profile Speech Hue (`#17525`, `#17529`) — **P0 Anti-Cheat**

#### What Changed
1. **Journal speech-origin filter (`#17529`):** *"A tab can also hide player messages depending on how they were sent: 'Manually typing' or 'Automated speech', which is everything players send with client hotkeys, scripts and Razor macros."*
2. **Per-mode chat colors (`#17525`):** *"The colors of your own messages are now set per mode in the same table"* (`Options => Chat & Fonts => Chat Modes`).

#### Codebase Touchpoints
- `harness/actions.py:128-145` & `harness/uo/speech.py`:
  - `actions.say_unicode` builds `0xAD` with `type = 0x00` (`| 0xC0` if `speech.mul` keywords match), `hue = SPEECH_HUE_OWN` (`0x0000`, stamped by `proxy.py`), `font = 0x0003`, `"ENU\0"`.
  - `tamer.py` pet commands use Razor's `"Say"` hotkey shape (`hue = 0x03B1`, double trailing NUL `00 00` when keyword-encoded).
  - `boat_ctl.py` / `[`-commands use `actions.say_ascii` (`0x03`, `hue = 0x0033`, `font = 0`) or `0xAD`.
- `harness/cuo_profile.py:16-30` & `harness/proxy.py:884-905`:
  - `SessionTap.speech_hue()` stamps `SPEECH_HUE_OWN` using `self.client_speech_hue` (learned when the human types in the client), falling back to `cuo_profile.speech_hue(account, name)`, which reads top-level `.get("speech_hue")` from `ClassicUO/Data/Profiles/<account>/<server>/<character>/profile.json`.

#### Required Changes
1. **Audit C2S speech wire bytes (`ANTICHEAT.md` §10 A15):**
   - Compare a manually typed chat-bar message against a client `Say` macro and a Razor `say` hotkey/script in the first post-patch capture.
   - Determine how `"Manually typing"` vs `"Automated speech"` is encoded (e.g., a bit on `0xAD` `type` or `font`, trailing NUL convention, hue, or an `0xFF` wrapper).
   - Ensure **conversational replies** (`ctl act say` during `speech_nearby` holds / GM checks) emit the exact `"Manually typing"` wire shape, while **pet commands** (`tamer.py`), **tracking/boat commands** (`boat_ctl.py`), and **hotkey speech** emit the `"Automated speech"` wire shape! Sending a GM reply flagged as `"Automated speech"` would be a severe anti-cheat giveaway.
2. **Update `harness/cuo_profile.py`:**
   - Read a post-patch `profile.json` and update `cuo_profile.speech_hue()` to extract the `[Say]` mode hue from the new Chat Modes setting (keeping `.get("speech_hue")` as fallback).

---

### 4. Server Gumps: Numeric Fields, Thousand Separators, Login Auto-Reopen & Codex Hotbars (`#17523`) — **P0 / P1**

#### 4.1 Numeric Fields & Captcha Detection (`P0`)
- **Patch behavior:** *"Number fields in server gumps (e.g. vendor prices or the captcha) now only accept numbers"* and *"Many number inputs now display thousand separators"*.
- **Touchpoints:**
  - `harness/uo/gumps.py:42, 69, 93`: `parse_layout`, `reply_fields`, and `controls` only recognize `cmd in ("textentry", "textentrylimited")`.
  - `harness/loop_lumber.py:3296-3300` (`real_captcha`, shared by `loop_mining.py`), `harness/loop_fishing.py`, and `harness/captcha_mine.py:42`: require `answer_entry_id` (`2`) to appear in `parse_layout(layout)["entries"]` (or `"textentry" in layout`) before recognizing gump `0x00000001` as a real captcha!
- **Failure mode if Outlands added a new layout token (e.g. `numberentrylimited`):**
  - If Outlands appended an extra trailing flag to `{ textentrylimited x y w h hue id line limit 1 }` (as it previously did for `{ text x y hue line 18 0 1 0 0 0 }`), `uo/gumps.py` **already works** (`len(n) >= 8`, reading fixed positions `n[5..7]`).
  - If Outlands introduced a new command name (`numberentry` / `numberentrylimited`), `lay["entries"]` will be empty: **`real_captcha` will fail to detect the captcha even in `human` mode (no pause, no beep) and `actions.gump_reply` will omit text entry `2` from `0xB1`!**
- **Required changes:**
  1. Check `Retrieve Items` (`0xBEC6217A`) and one live captcha gump (`0x00000001`) on the first post-patch session; add any new numeric text-entry command name to `harness/uo/gumps.py` and `harness/captcha_mine.py:42`.
  2. Harden `real_captcha` in `loop_lumber.py` and `loop_fishing.py`: because decoy honeypot gumps (`ANTICHEAT.md` §8.13) have `gump_id != 1` and **zero reply buttons**, any `gump_id == 0x00000001` with a non-Guide reply button whose `entries` list is unexpectedly empty should immediately log a warning and enter human captcha pause/beep rather than silently continuing to harvest.
  3. Verify `0xB1` serialization of untouched default numeric textentries (`uo/gumps.py:reply_fields` / `ctl.py:gump_reply`): check whether the stock client strips `,` thousand separators when submitting `0xB1` or sends the displayed string verbatim. (Existing gump text parsers in `aspects.py:49` and `boat_dock.py:196` already strip commas via `.replace(",", "")`; check `shelf.py` `Retrieve Items` if default text changed from `"1"`/`""`.)

#### 4.2 Auto-Reopen of `[command` Server Gumps on Login (`P1`)
- **Patch behavior:** Server gumps opened with a `[command` that were open at logout (`Chivalry`, `Necromancy`, codex, battle, and **ship hotbars**) now reopen automatically on login.
- **Touchpoints:**
  - `harness/loop_fishing.py:1748, 1845` (`_ready_ship_aboard`, `_ship_ui_upkeep`): **already safe** — checks `if self._gump_open(w, gump_id): continue` before sending `[ShipHotbars` or `[AbilitiesHotbar`.
  - `harness/boat_dock.py:84-92` (`STARTUP_COMMANDS` in `startup_ship`): currently sends `"[ShipHotbars"` and `"[AbilitiesHotbar"` **unconditionally** after launching a ship.
- **Required change:** Verify whether sending `[ShipHotbars` / `[AbilitiesHotbar` when the gump is already open refreshes it or closes (toggles) it; update `boat_dock.py:startup_ship` to skip sending `[ShipHotbars` / `[AbilitiesHotbar` when the corresponding gump ID (`0x492824C5` / `0x69C42589`) is already open in `world["gumps"]`.

#### 4.3 Per-Codex Hotbars (`P2`)
- `[CodexHotbar <skill>` opens skill-specific codex hotbars simultaneously. No current runner clicks codex hotbars (`FISHING_LOOP.md` §1 defers Fishing Codex abilities; tamer perks/codices are read on demand), so nothing breaks.

---

### 5. Unified Action Queue, Server-Side 200 ms Holdback, Action-Delay Packet & `0x27` Lift-Reject Serial (`#17501`–`#17505`) — **P1**

#### 5.1 S2C `0x27` Lift-Reject Item Serial (`harness/world/layouts.py:49`, `harness/proxy.py:928`)
- **Patch behavior:** *"When the server rejects a lift, it now tells the client which item it rejected, so the correct item gets bounced back."*
- **Touchpoints:**
  - `harness/world/layouts.py:49`: `0x27: [("reason", "u8", 1)]` (2 bytes).
  - `harness/world/parsers.py:177`: `parse_fixed` uses `struct.Struct(">xB").unpack_from(pkt)` whenever `len(pkt) >= 2`.
    - If `0x27` became `27 <reason:u8> <serial:u32be>` (6 B): `reason` still unpacks cleanly; `serial` is unread until added.
    - **Danger if `0x27` became `27 <serial:u32be> <reason:u8>` (6 B) or a new `0xFF` subcommand:** `reason` at offset 1 would read the high byte of `serial` (`0x40`–`0x7F` instead of `LIFT_REASON_WAIT = 5`), breaking wait-retry detection in `boat_dock.py:1434` and `combat.py:403` (or `lift_reject` wouldn't fire at all if moved to `0xFF`)!
  - `harness/proxy.py:928-941` (`note_agent_drag` / `completes_agent_drag`): tracks `self.agent_held` from C2S `0x07` until `0x08`/`0x13`. Previously `0x27` carried no serial, so a rejected `0x07` left `agent_held` set; once `serial` is parsed from `0x27`, `SessionTap` should clear `self.agent_held` when `rejected_serial == self.agent_held`.

#### 5.2 Back-to-Back `0x07` + `0x08` Under the 200 ms Holdback Window
- **Patch behavior:** Uses, lifts, and bandage targets arriving up to **200 ms** before action delay ends (and spell casts up to **200 ms** before spell recovery ends) are held back on the server and executed when the delay expires instead of returning `500119` (`"You must wait to perform another action."`).
- **Touchpoints:**
  - `harness/loop_hunt.py:3941-3945` (`grab`) and `harness/ctl.py:1738-1748` (`act loot`): send `0x07` (`lift`) and `0x08` (`drop`) back-to-back (0–1 ms apart, matching client Grid Loot / new Razor `moveitem`), then record `self.lift_ok_t = sent`.
  - `harness/boat_dock.py:1454+` (`paced_drag_drop`): sends `0x07`, polls for `lift_reject` during hold pause, then sends `0x08`, paced at `>= 0.68 s`.
- **Required checks & adjustments:**
  1. Verify on the first post-patch capture how the stock client's new Action Queue / `moveitem` sends lift+drop on the wire (still `0x07` + `0x08` back-to-back, or a new unified move packet) and confirm that when `0x07` arrives inside the 200 ms holdback window, its paired `0x08` is also held/applied rather than dropped before the lift executes.
  2. In `loop_hunt.py:3945`, anchor `self.lift_ok_t` to `time.monotonic()` when `landed(st2)` (or the server's new action-delay packet) arrives rather than `sent`, so a lift held back by ~150 ms doesn't bias the next lift 150 ms early as well.
  3. Decode the new **S2C action-delay start packet** (`#17505`, emitted even for server-triggered delays like `[Rope` and stealing) into `StateStore` (`action_delay_until`) so runners and `sim/world.py` (`ACTION_DELAY_S = 0.5`) can model the exact server delay + 200 ms grace window.

---

### 6. Nested Container Counts Without Manual Open (`#17517`) — **P1**

#### What Changed
- *"Counters should now always show the correct inventory counts at any point, for both worn and nested containers in a player's inventory even if the container wasn't manually opened. This should fix the 'satchel bug'. The Razor 'Auto search new containers' option is now obsolete and no longer has any effect."*

#### Codebase Touchpoints & Required Checks
1. **Determine the S2C mechanism on login:**
   - **If the server now pushes `0x3C` (`UpdateContainedItems`) for all nested sub-bags at login/change without `0x24` (`OpenContainer`):**
     - `world/runtime.py:436` (`_h_container_content`) already populates `state.items` with `container` parent links without adding the bag to `state.containers` (`state.containers` only records `0x24` `OpenContainer` at line 424).
     - **Keep that separation!** Item-counting callers (`combat.pack_items`, `healing.heal_potions`, `fishing_spot.count_leather_nets`, `regear.has_crook`, `ledger.pack_items`) walk `state.items` recursively and will immediately gain full visibility into unopened sub-bags (eliminating blind-bag supply miscounts like the 2026-12-31 shelf-resupplied fishing-net bag), while `agent_link.containers_to_open` (line 370) still checks `world["containers"]` (`0x24`) so the agent opens a sub-bag gump before manually clicking/lifting an item inside it, matching a human player.
   - **If the server instead sends a new counter-only S2C packet (`0xFF` sub):**
     - `state.items` behavior is unchanged; optionally parse the summary table if useful for `ctl status`.
2. **Anti-cheat note:** Because Razor `"Auto search new containers"` is now dead/no-op, stock clients never auto-burst `0x06` double-clicks on newly acquired sub-bags. Our harness already only opens containers on demand (`containers_to_open`, `dropoff.py`), so no unwanted `0x06` bursts exist.

---

### 7. Grid Loot `"Loot & Equip"`, Loot/Grab Bag Split & Ship's Hold (`#17508`–`#17512`) — **P2 Compatible + Opportunity**

- **Trapped pouch loot bag (`harness/pouch.py`, `harness/loop_hunt.py`, `harness/dropoff.py`):**
  - **No breakage.** `pouch.py` selects live pouches by `graphic == 0x0E79` and `hue == 38`, never by tooltip text, so the new client `<loot bag>` / `<grab bag>` tooltip tags (`#17511`) and optional `"Reset loot bag on death"` (`#17512`) do not affect `pouch.py` (`AUTO` naturally picks a live pouch after death/resupply).
- **Own-corpse recovery (`harness/loop_hunt.py:2175` `loot_own`):**
  - **Compatible as-is** (selective weight-capped `0x07`+`0x08` into backpack remains valid manual looting).
  - **Optional upgrade:** The client's new `"Loot & Equip"` button (`#17508`) queues corpse items with zero extra delay and directly equips unblocked worn layers (`0x07`+`0x13`). `loot_own` can adopt direct `0x07`+`0x13` equipping of Logan's armor/spellbook from his corpse (after capturing `"Loot & Equip"` once to match its exact packet cadence).
- **Ship's Hold as a valid Loot Bag (`#17511`, `harness/loop_fishing.py:2734`, `harness/fishing_spot.py:708`):**
  - **New capability:** *"Loot bag: ... It's only used while it is inside your backpack or while it is the hold of a ship within 2 tiles"*.
  - Currently `loop_fishing.py` loots sea corpses into `pack` and later dumps non-kit items into `hold_serial`. Once verified on a post-patch capture, `loop_fishing.py` can drop non-cuttable sea-corpse loot (Special Fishing Nets, doubloons, gold, MIBs, scrolls) **directly into `hold_serial`** whenever Logan stands within 2 tiles of the Hold hatch, halving drag-drop actions per corpse (Playbook P0).

---

### 8. Other Patch Sections — Compatibility Check

- **Skill Mastery Tome Orbs (`#17498`, `harness/data/homes.json:34, 45`, `harness/dropoff.py`):**
  - **Already works cleanly.** Step 3 of `Logan Wolf`'s `dropoff.steps` runs context-menu `1095566` (*"Add All in Backpack"*) on `"a skill mastery tome"` (`0x62658F0D`) **before** `to_chest`. Unbound Skill Mastery Orbs (`0x5740`) in the backpack or loot pouch will now be absorbed automatically by the tome at step 3, while player-bound orbs (which the tome refuses) fall through to `to_chest` (`0x5740` / `"skill mastery orb"`). Keep `0x5740` in `to_chest` for bound/full-tome fallback; update the `_doc` note in `homes.json` once observed live.
- **Targeting Range & LOS Client Gates (`#17518`–`#17519`):**
  - Client-side out-of-range and ground-no-LOS target blocking under `Options => Combat & Spells => Targeting` are **opt-in** (*"Each of the options needs to be enabled"*). Agent `0x6C` packets already enforce range and LOS (`tamer.py`, `combat.py`, `boat_dock.py`).
- **Snooping & Stealing / Thief's Target (`#17513`–`#17516`):**
  - Client-only `thief's target` variable (60 s expiry; targeting self with stealing cursor steals `thief's target`; 1-tile range on players vs 2-tile on creatures). No impact on non-thief runners; confirms player-thief threat adjacency is 1 tile (`threats.py` / `pouch.py`).
- **Global Ignore List & Hotkey Overview (`#17530`–`#17533`, `harness/razor.py`, `harness/data/razor_hotkeys.json`):**
  - Client `-hotkeys` overview saves Razor hotkey edits to the active Razor XML profile. `harness/razor.py` already locks profiles in use by running `ClassicUO.exe` clients (`in_use`) and checks SHA-256 `expected_version` (`Stale`), preventing overwrite races.
  - Refresh `harness/data/razor_hotkeys.json` after patching to pick up the new Razor `"Set Loot Bag"` hotkey and remove any defunct Razor Ignore Agent entries.
- **Other Fixes (`#17534`):**
  - `Auto open corpses` no longer spams repeated open requests after refusal (`ANTICHEAT.md` §10 A14; harness still keeps client Auto Open Corpses off).
  - Charge recalls no longer consume scrolls when auto-scroll is enabled (`escape.py` unaffected).
  - Moving ships no longer lose their hull graphic on screen and Razor no longer loses track of items aboard a moving ship (pure client/Razor visual & state stability improvement for `fishing-shift`).

---

## Implementation Order After Client Patch

1. **Record 5-minute attended verification capture** (Runbook above) + diff `BuildPacketTable` & `profile.json`.
2. **Ship P0 wire updates in one commit:**
   - New S2C overhead damage/healing packet parser (`world/parsers.py`, `world/runtime.py`) + dual-read helper wired into `tamer.py`, `loop_hunt.py`, `crawl.py`, `damage_review.py`, `play_review.py`, `dungeon_day.py`, `sim/world.py`, `sim/calibrate.py`, `sim/*_scan.py`, and `viz/src/{huntjob,crawl}.ts`.
   - `C2S_OVERRIDES` update (if any packet length changed).
   - `0xAD` manual-vs-automated speech shape (if wire bytes differ) + `cuo_profile.py` per-mode `speech_hue`.
   - `uo/gumps.py` + `real_captcha` defensive guard (if numeric gump layout token changed).
3. **Ship P1 refinements:**
   - `0x27` lift-reject serial decoding + `proxy.py` `agent_held` clear + S2C action-delay tracking + `loop_hunt.py` `lift_ok_t` completion-time anchor.
   - `boat_dock.py` `[ShipHotbars` / `[AbilitiesHotbar` open-gump check before send.
4. **Optional P2 upgrades:**
   - Direct sea-corpse-to-Hold looting within 2 tiles in `loop_fishing.py` and `razor_hotkeys.json` catalog refresh.
