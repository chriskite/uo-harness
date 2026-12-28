# LUMBER_LOOP.md — first repeatable game loop: chop trees → boards → home's Resource Stockpile (→ deed later)

Status (2026-10-07): **self-optimizing (§6, "Built 2026-10-02"); spots are forests since 2026-10-07 (§6 "Forest spots").** `ctl lumber plan` picks the spot
(Thompson sampling over spots learned from every trip), the trip size (death, sent-home and theft risk vs. walking
overhead) and the hatchet; the runner takes `--spot`. Every trip starts and ends at home, Logan Wolf's house since 2026-10-21 (his rental room
before): recall to the landing nearest the grove (a DTF library tome after our own book's recall into the
guild house), chop, recall home by our own book's rune that lands at the house, convert there and store
the boards in its Resource Stockpile (user decisions 2026-10-04, §12.5, and 2026-10-21, §12.6; first live trip 2026-10-04 22:06–22:17 at Horseshoe Bay: 240
boards into the chest, docs/NOTES.md "First live room-storage trip"; the 2026-10-01 bank version ran
live off Shelter on 2026-10-02 at Horseshoe Bay, Corpse Creek and Terran, the first room-storage
version on Shelter on 2026-09-29: 3 trips, 50 boards, captcha solved and resumed; run 3, §13).
- M0: the user's demonstration run (`logs/session_20260929_204225`) is mined into
  `harness/data/loops/lumber.json` and pinned by `harness/test_loop_demo.py`; findings are in §12.
- Runner: `harness/loop_lumber.py`, proven offline by `test_loop_lumber.py`. Optimizer:
  `harness/lumber_opt.py`, proven offline by `harness/test_lumber_opt.py`.

Builds on Phase 4 (docs/PLAN.md). This loop is the Phase 4 workload: the planner, the skill
library, the rails and the captcha handling all get exercised by it.

## 1. Goal and hard constraints

The agent should **learn** the loop, **run** it, and **improve** it over sessions:
- chop trees
- recall home to the house (the rental room 2026-10-04..21)
- convert the logs to boards there
- store the boards in its Resource Stockpile (since 2026-10-05; the secure chest before)

Character: Outland Dan since 2026-10-04 (home: Logan Wolf's house since 2026-10-21, his rental
room via the DTF guild house before; `harness/data/homes.json`); a fresh Young character on Shelter Island before that (TestWorth until
2026-10-01).

These constraints come from existing docs and aren't optimization targets:
- **Captcha = human-solved by default, auto-solve by toggle (user decision 2026-10-01).** Lumberjacking triggers a captcha every 5–10 min, and a solved one
  buys 10–15 min. In captcha mode `human` the runner pauses and beeps until the solve shows in the client.
  The viz header's `captcha [human|auto]` toggle switches to `auto`: `harness/captcha.py` reads the digits from the gump
  layout's tilepic dot clusters (ANTICHEAT.md §8.8/§8.13), margin-gated, with the human wait as the fallback.
  Expect ~4–6 captchas per hour (derived from the wiki cadence).
- **Pacing is a floor, not a knob.** The optimizer never tightens jitter, proxy walk pacing
  (0.2/0.4 s), break schedule or daily cap (PLAN.md Phase 4).
- **Speech allowlist.** The loop says nothing (since 2026-10-04: the room goes by context menu and
  gumps; 2026-10-01..04 it said `bank` near the banker, before that `room` near the innkeeper). The
  one exception is "guards" after a guard flight with a hostile player close (§13).
- **Nothing server-visible that a stock client wouldn't send.** Skills use the existing
  `actions.py` builders only.
- **Never renounce Young status (Shelter phase).** Leaving Shelter Island by moongate, hike, recall
  or gate first asks the player to confirm renouncing Young status, and that is permanent
  ([Shelter Island](https://wiki.uooutlands.com/Shelter_Island)). The agent never uses travel on
  Shelter. Moving to the overworld is a user action. Moongates are walkable and only ask; they
  don't move you (user, 2026-10-01). In session 20261001_191355 a route step onto a player-cast
  moongate on Shelter opened the prompt (gump `0xE2544541`); nothing replied, the run walked on
  and stayed Young, and the prompt stayed up in the client. **Since 2026-10-01 the Mover closes
  the gump of any moongate a route only passes over** (stock `0xB1` button 0 after a reaction
  pause, `agent_link.Mover.close_gate_gumps`), so the runner neither aborts nor leaves it open;
  closing is never a renounce. (Earlier text here said the loop aborts on that gump; it never
  did.) Details: docs/NOTES.md "Shelter Island"; test: `test_loop_lumber.py` (gates by the town
  door), `harness/test_mover.py`.

## 2. Game mechanics (wiki, read 2026-09-29; unverified in-game unless marked)

| Fact | Source | Loop consequence |
|---|---|---|
| Smart Harvest: double-click the equipped hatchet and target yourself → the server chops a nearby tree with wood left | [Smart Harvest](https://wiki.uooutlands.com/Smart_Harvest); capture `20261001_214649` (docs/NOTES.md) | Confirmed 2026-10-04. **The runner uses it since 2026-10-04** (built offline; first live trip 2026-10-04 22:06, docs/NOTES.md "First live room-storage trip"; docs/PLAN.md "Smart Harvest for lumber", §13 "Harvest attempt"). With nothing in reach: "You do not see any harvestable resources nearby." → the runner moves to the next stand. **Reach: 2 tiles** (Chebyshev; measured 2026-10-08 from 4 768 `stand` events: server turns between chops point at a tree ≤ 2 tiles off in 98 % of 1 029 cases, docs/NOTES.md); `SMART_RANGE` = 2 since then. Which tree it picks: unmeasured |
| Harvesting on Shelter Island needs Young status. Harvest chance there is 50 % of normal, and skills cap at 80 | [Shelter Island](https://wiki.uooutlands.com/Shelter_Island) | Shelter yield is half the overworld's, so the r measured there doesn't transfer (§6). Lumberjacking is otherwise blocked in town regions |
| No hostile player actions on Shelter Island. Bank and vendors need Young status | Shelter Island | PK hazard on Shelter = 0 (§6). Bank and banker purchases work only while Young |
| **TestWorth is Young (capture evidence, 2026-09-29).** The client received the Young-only login gump "Welcome to Shelter Island" (`0xC16E0192`) in sessions 163420 and 202723 | Shelter Island + `loop_mine.py timeline 20260929_163420` | Venue decision holds |
| 60 s harvest lockout after recall / moongate / hike / teleport / rope | [Harvesting](https://wiki.uooutlands.com/Harvesting) | Walk, don't recall (Shelter: never recall, §1). Leaving the room teleports you → [INFERENCE] probably triggers the lockout; the demo checks it |
| **Stationary Harvest Penalty** (patch 2025-01-25): after a recall, or after 5 min standing still, harvesting fails until you walk 5 steps | docs/research/THREATS.md §7 T4; measured 2026-10-03 (docs/HUNT_LOOP.md "Stationary Penalty"): 301-315 s after the last step; at once after login and most teleports (recalls, moongates and the like 23/28, leaving a rental room 21/22) | Built 2026-10-03 (`stationary.py`): before each chop the runner walks it off (5 + 1 steps out and back to the stand tile) and repositions 2-4 steps after ~3-4 min without a step. Before that no chop had hit it (1 662 attempts), but the 60 s lockout after a recall is waited out where we land, and a speech hold or captcha at one tree can pass 5 min |
| Captcha: 5–10 min cadence; 3 fails = 6 h harvest block; closing it cancels the harvest; the same captcha persists across relog | [Captcha](https://wiki.uooutlands.com/Captcha) | Human-solved by default, auto-solved from the layout when toggled (§1); the runner never closes a captcha, and in auto it answers with the stock 0xB1 |
| Log/board weight 0.025 st | Harvesting | Weight isn't binding until thousands; the return trigger is risk/overhead (§6) |
| Double-click logs with a hatchet in the pack → boards (**user-confirmed: deeds need boards**) | Harvesting, Lumberjacking | Conversion is a loop step; can run in the field |
| Blank commodity deed: 5 gp at a banker; double-click the deed, target the resource | [Commodities](https://wiki.uooutlands.com/Commodities) | Needs gold + the target-cursor flow (S2C `0x6C` → `actions.target_object`) |
| 5 000 regular boards (2 500 colored) per commodity deed | Commodities | Unknown: partial stacks allowed? Must the boards sit in the bank box (RunUO rule, [INFERENCE] for Outlands)? The demo tests it |
| Rental room: say `rent`/`room`/`house` near an Innkeeper (or context menu "Rent") → room gump → Enter Room. Exit: dclick the front door → Exit to Town → **random room at the inn**. **Live 2026-10-04 (Outland Dan, docs/NOTES.md "Rental room via the DTF house steward"):** a house steward works like an innkeeper (context menu "Room"); a co-owner reaches the room by "Visit Other Rooms" → the owner's row; the door's menu also offers "Exit to House Steward" (back to the guild house landing) | [Rental Room System](https://wiki.uooutlands.com/Rental_Room_System) + live | The runner's way in and out (`harness/room.py`, §13 Trip): in through the steward, out through the door to the steward, so the trip starts and ends at the home landing, not a random inn room |
| No recall/gate into a room; no access within 2 min of PvP | Rental Room System | Home is the recall to the landing by the room's keeper, then the menu. After a PvP escape the runner stops at home outside the room (the logs stay in the trapped pouch); the overseer takes it in later |
| Floor items decay after 1 h unless locked down; secure containers don't decay | Rental Room System | Boards go into a secure container: Logan Wolf's room has the secure "paragon chest (drake)" `0x4AE0DD2C` 1 tile from the arrival (`homes.json` `chest`); a drop into it works (live `ctl act drop`, 2026-10-04) |
| Commodities aren't blessed and can be looted | Commodities | Whatever is carried is at risk; §6 prices that |
| **Test Shard: all houses and inn rooms are cleared every 24 h at midnight UTC** | [Test Shard](https://wiki.uooutlands.com/Test_Shard) | Room contents are ephemeral on the Test Shard. The loop needs a "room missing → re-rent + re-secure" path, or stored goods are treated as a daily scratch pad. Test Shard state also re-mirrors from live saves occasionally |
| Renting costs gold (small room 5 000 gp/week, from the bank box); the first character on an account gets a 10 000 gp Rental Room Credit Deed | Rental Room System | TestWorth has 0 gold (2026-09-29). Renting works only if it holds a credit deed; otherwise gold comes first |
| NPC vendors on Shelter didn't buy what TestWorth offered ("You have nothing I would be interested in", sessions 141253/164548). The wiki's earning advice for resources is selling to players (~9–10 gp per board) | captures + [New Player Guide](https://wiki.uooutlands.com/New_Player_Guide) | No NPC gold sink for boards; boards are the stored product, not an income source |
| Test Shard resource stockpiles are in North Prevalia and Corpse Creek | Test Shard | Off-island: reaching them renounces Young, so they're out of reach during the Shelter phase |
| Colored hatchets give a stacking **Tool Bonus** to harvest success chance: Exceptional +0.04, Mastercrafted +0.04, Dull Copper +0.02, Shadow Iron +0.04, Copper +0.06, Bronze +0.08, Gold +0.10, Agapite +0.12, Verite +0.14, Valorite +0.16, Avarite +0.18 (Iron base 0; all bonuses stack). Success chance per log color = ((skill − offset) / 80) × (1 + Tool Bonus) for colored woods, (skill / 100) × (1 + Tool Bonus) for regular | [Lumberjacking](https://wiki.uooutlands.com/Lumberjacking) | A colored hatchet raises `r` without any behavior change; at Lumberjacking 60 an Iron hatchet gives 60 % regular success, a Valorite one ~70 %. What TestWorth's hatchet is made of is unknown — check next session |
| Colored hatchets also last longer: Iron 500 base uses, +125 per tier (Exceptional/Mastercrafted +250 each, up to Avarite +1125) | Lumberjacking | The runner needs a "tool broken → equip/craft another" path eventually; with 500 uses at ~9.5 s per attempt one hatchet covers ~1.3 h of chopping |

## 3. The loop as a state machine

```mermaid
stateDiagram-v2
  [*] --> Home: in the house, within 6 tiles of the home landing (homes.json)
  Home --> GuildHouse: library row: to_library_house, own book's library_rune ("DTF Loot Chest") by name
  GuildHouse --> TravelOut: guild_resupply when flagged, walk to the library stand, recall from the tome
  Home --> TravelOut: own-book row: recall from home
  TravelOut --> Harvest: landing nearest the grove, walk in
  Harvest --> Harvest: stand out of wood → next stand
  Harvest --> TravelHome: return trigger (§6), dry, break due
  Harvest --> Escape: red, thief, creature that keeps coming (§13)
  Escape --> [*]: recall home by the own book's home rune, stop (logs stay in the pouch)
  TravelHome --> AtHome: come_home: recall by the way-home book (its default if it lands home, else homes.json rune by name)
  AtHome --> Convert: walk to the landing tile when beyond 2 tiles of it
  Convert --> Store: trapped pouch set off, logs → boards
  Store --> Home: boards into the Resource Stockpile, Restock (backpack) + Resupply at the house shelf
  Store --> Deed: stock ≥ deed quantum (not built)
  Harvest --> CaptchaHandoff: captcha gump
  CaptchaHandoff --> Harvest: captcha solved
```

The trip threshold and the deed quantum are decoupled. Boards go into the house's Resource Stockpile every
trip; a deed is made once the stock reaches the quantum (deeds aren't built yet, §12.4).

Any state can be pre-empted by a proxy-enforced pause, break or kill (agent gate), or by a failure
(HP loss, movement stall, unknown gump). A failure goes to the LLM planner (§5).

## 4. Learn

Knowledge about the loop's mechanics is mined from captures into curated files (lumber.json).
What the loop learns while playing goes into the harness memory store (docs/MEMORY.md; gitignored
runtime data, AGENTS.md Rule 0):

1. **Learning by demonstration (first).** The user plays one full loop by hand through the proxy,
   which already captures everything (§10). `harness/loop_mine.py timeline <TAG>` (**built**)
   replays the capture through the proxy's own SessionTap and prints what the player did and what
   the server answered:
   - dclicks, lifts, drops, target cursors and responses
   - gumps with reply-button and text-entry ids, context menus, vendor lists, purchases
   - cliloc messages rendered from Cliloc.enu
   - amount changes in the backpack, bank box and opened containers
   - every entity acted on
   - the packet ids still unparsed

   From that evidence, `harness/data/loops/lumber.json` is written. It holds:
   - serials: hatchet, innkeeper, door, secure container
   - gump ids and button ids: room menu, door menu, captcha
   - cliloc numbers for chop success, "not enough wood", failure and captcha
   - the deed and conversion flows
   - the route

   A replay test pins those facts to the capture. Extracting them automatically before seeing a
   demo would mean guessing at their shape; after the demo they're read off the timeline.
2. **World memory (online):** the store's `harvest_nodes` and `harvest_attempts` tables, keyed by
   facet and tree tile:
   - trees in reach (from statics + tiledata, read-only from the install dir; Phase 4 decision)
   - per-attempt yield
   - depletion time
   - estimated regrowth (time from depletion until the spot yields again)
   Walk evidence (`walk_moves`, with facet and z) is recorded by the proxy from every confirmed
   move and deny.
3. **Episode log:** every cycle appends one row to the store's `episodes` table:
   - time spent in each state
   - boards gained
   - steps, denies and reanchors
   - captchas, with solve latency
   - hostile sightings, deaths, losses
   - failures and their type
   The optimizer and the reflection step read this log and nothing else.

## 5. Perform

- **Skills** (deterministic Python controllers generalised from `errand_bank.py`; each skill has
  preconditions, a success check against world-model evidence, a timeout and a typed failure):
  `goto`, `smart_harvest(spot)`, `convert_logs`, `buy_blank_deeds`, `make_deed`, `enter_room`,
  `store_in_container`, `take_from_container`, `exit_room`.
- **Routine runner:** executes §3 from `lumber.json` with no LLM call in the steady state, so every
  cycle costs 0 API calls.
- **LLM planner (Phase 4)** is called in three cases:
  - at start, to turn the natural-language objective into routine parameters
  - on a typed failure the routine can't handle: unknown gump, deny storm, unexpected message, HP loss
  - after a session, for reflection (§6)

  It picks skills only (PLAN.md decision). LLM-authored skill code stays deferred.
- **Rails:**
  - captcha → the human by default (pause + sound); auto-solve when the viz toggle says so (margin-gated; fallback: pause + sound)
  - visualizer pause/kill
  - breaks and daily cap
  - never renounce Young (§1)
  - forced breaks: the runner itself still doesn't read the gate. But since 2026-10-01 a due break waits up to 10 min and wakes the overseer (`break_due` juncture), which can stop the run, get home and `ctl break` (docs/OVERSEER.md). Without an overseer the break starts when the grace runs out; `Mover.step` then waits it out for up to ~200 s and aborts the run where the character stands (ANTICHEAT.md §10 A9)
  - **since 2026-12-14 no general speech hold; since 2026-12-27 staff marks + known staff names + AFK-check speech:** ordinary speech holds nothing; a staff mark / known staff name (`Secretman`, `Secret man`, `Owyn`, `Luthius`) / GM body in view, OR a speech line matching an AFK check / spin request / known staff name (`speech_guard.staff_check_speech`), raises `gm_suspected` (audible alarm + urgent Telegram), `staff_speech` (urgent Telegram) and holds the run (`speech_nearby`, allowing `act say`, `act single_click`, and `act spin`). A silent on-sight hold ends at home after 15 s; a speech-triggered hold waits for the overseer's ack (docs/PLAN.md). Before that:
  - speech hold (2026-10-01): a character speaking near the agent holds the run until the overseer's all-clear (`speech_guard.py`; docs/OVERSEER.md `speech_nearby`); a speaker with staff hints also raises `gm_suspected` and the repeating staff alarm (`alerts.py`), and the run stays held until that's acked, or (since 2026-11-19) until the overseer's all-clear with the alarm still open, which ends the trip at home to wait there (§13 "Guards"). Laya judges each line (`triage.py`, `--triage-url`, empty = off): a likely attendance check is a staff hint; nothing is ever skipped because of it (PLAN.md "Laya speech triage")

## 6. Optimize

Objective: **boards stored at home per agent-active hour, net of expected losses**, subject to §1
(since 2026-10-04 the boards go into the rental room's secure chest, since 2026-10-05 into its
Resource Stockpile; before that, the bank box).

### Return trigger: carried-value risk vs. trip overhead (user decision 2026-09-29)

Carrying more goods means a bigger loss if a PK kills you. Going home more often costs overhead. And
recall-hopping isn't free, because each recall or teleport adds a 60 s harvest lockout. Model per
trip, with the quantities measured from the episode log:

- `r`: boards per minute while harvesting (includes conversion, captcha pauses, spot moves)
- `T`: round-trip overhead in minutes (walk back, room in/out, walk out, and any 60 s lockout after
  a recall or the room exit)
- `h`: hazard of losing the carried goods, per minute in the field (PK encounters × P(death))

If a trip returns at `Q` boards, the carried load grows linearly, so the expected loss per trip is
about `h·Q²/(2r)`, plus `h·Q·T_back` on the way home. Cost per stored board:

$$c(Q) = \frac{rT}{Q} + \frac{hQ}{2r} + h\,T_{back} \quad\Rightarrow\quad Q^* = r\sqrt{2T/h}$$

This first-order rule is now the small-hazard limit of the renewal-reward model built on 2026-10-03
("Trip size" below), which drops the Q/2 approximation and the `h·Q/r > 1` breakdown of long trips.

- **Shelter Island: `h = 0`** (no hostile player actions, wiki). `Q*` is unbounded, so the trip ends
  on the next forced break (so the break is spent in the room), the weight cap or the session end.
  Shelter trips are where `r` and `T` get measured. Shelter halves harvest chance, so its `r` does
  not carry over to the overworld.
- **Overworld (later): `h` is learned from our own data.** The episode log records exposure
  (minutes in the field per region) and hazard events (red/grey player sightings, attacks,
  deaths, goods lost). `h` per region comes from a Gamma-Poisson estimate: a user-set prior
  (e.g. "PK-heavy forest"), then `α + k` events over `β + minutes` exposed. It sharpens as sessions
  accumulate and could later split by time of day. `Q*` recomputes each trip. Deaths are rare, so
  early on the prior dominates; sighting counts carry information much sooner than deaths.
- **Red name → recall out immediately (user decision 2026-09-29; design deferred, see §11).** In the
  overworld, a sighted murderer (red, notoriety 6) or an unfriendly grey player ends the trip at
  once: recall home, not walk. The 60 s harvest lockout is irrelevant at that point. On Shelter it's
  not needed (no hostile player actions).
- **Recall as a knob (overworld, later):** a routine recall home cuts `T_back` but adds a 60 s
  lockout on the way back out. The model takes it when `T` drops.

### Built 2026-10-02: the self-optimizing lumber job (user request: exploit/explore spots for gold/hour)

Logs/hour stands in for gold/hour until colored-wood prices exist (user, 2026-10-02). Code:
`harness/lumber_opt.py` (model), `ctl lumber …` (docs/OVERSEER.md), `harness/test_lumber_opt.py`.
Decision and rejected alternatives: docs/PLAN.md "Self-optimizing lumber".

**Spots.** A spot = a tree area (`area`, `trees`, `pvp`, `hazard_prior`; discovered ones also
`route_tiles`, `tree_count`). Nothing about getting there: **every trip starts and
ends at the character's home** (user decision 2026-10-04, "Home and the way out" below), so no spot
has a bank, a banker, a travel note or a Young flag any more (store rows that still carry `banker`,
`access`, `home`, `requires_young`, `travel`, `travel_min` are ignored). Seeds:
`harness/data/lumber_spots.json` (Horseshoe Bay, Corpse Creek, Terran; they replace the per-venue
`loops/lumber_*.json`). Shelter Island is no spot since 2026-10-04: a non-Young character can't
harvest there (Codex #4086, live 2026-10-04) and a Young one can't recall off it. The store's
`lumber_spots` table holds the spots the overseer adds and the candidates `ctl lumber discover`
proposes from the map (since 2026-10-03 up to 200 tiles from each Witcher rune of a library with a
walk of at most 300 tiles from its landing; not next to a learned guard point or a town, not
overlapping a known spot; each discovery replaces the unreviewed candidates; the old `--from banks`
search around bank markers is gone with the banks), and overrides a seed's status. Only `active`
spots are planned; a candidate becomes active when the overseer approves it (then run `ctl lumber
forests`, below, so it grows into its forest). Tree density doesn't
enter the chopping rate (live 2026-10-03: it didn't predict logs per field hour across the 7 spots
with trips); it enters as the grove's **capacity** (below), which bounds the trip.

**Forest spots (user decisions 2026-10-07, `harness/lumber_forest.py`, `ctl lumber forests`).** A
discovered window held ~500–1 000 logs against a hazard-optimal trip of ~5 000, so nearly every
trip ended dry or with every tree left by a monster (evidence: docs/PLAN.md "Forest spots"). Now a
spot's area is the forest around its window:
- **Fill:** breadth-first over tiles we can walk onto (`pathfind.Walk.can_walk`, 4 directions)
  that lie within 3 tiles (`LINK`) of a tree static, from every such tile of the window. Trees up
  to 7 tiles apart belong together; water, a cliff or a wider clearing ends the forest. A tree
  within 2 tiles (`REACH`) of a filled tile is the forest's.
- **No-go:** towns (50 tiles from a township marker), learned guard points (18 tiles) and spots
  disabled by hand; the window itself is always in.
- **Cap and merges:** every active spot grows at once, so spots in one woodland split it; a spot
  stops at 800 trees (`CAP`, user: about two trips' worth). Territories that meet merge, smallest
  pair first, while together under the cap. The merged spot with the most trips keeps its id and
  becomes "<name> forest (N trees, k spots)"; the others turn `disabled` with `merged_into` and
  reason "merged into forest <id>", and the plan counts their trips and thefts for the forest
  (`lumber_opt.merged_alias`).
- **Stored area:** `area.cells`, the 8×8 squares (`lumber_opt.CELL`, one map block) the fill
  covered (each to the territory with most tiles in it; none touching a no-go zone outside the
  windows), and `center`/`radius`, the square around them. `forest` keeps the window, the base
  name, the counts and the build time, so a rebuild grows from the same windows and gives the same
  forests. `in_area`, `area_dist` and `area_trees` read the cells; the runner works every tree in
  them (nearest first) and counts as at the grove within 10 tiles of a cell (`AT_GROVE`).
- **Rebuild** after approving candidates or disabling a spot: `ctl lumber forests [--dry-run]`
  (~12 s for 127 spots on facet 0).
- **One spot, its own cap** (since 2026-10-19, user: "the witcher_280 spot could be expanded... the
  west and south edges have thick groves that the runner won't chop"): `ctl lumber forests --spot ID
  --cap N [--dry-run]` regrows that spot alone up to N trees, keeping out of every other spot's
  cells, so no other spot changes. N is kept as the spot's `forest.own_cap`, and later full rebuilds
  grow it to N, not `CAP`. Two territories merge while together they hold at most the larger of
  their caps. witcher_280 had stopped at the 800 cap with the woodland running on west; its own cap
  1 200 took it from 836 to 1 177 trees (158 → 232 cells, x 256 → 232). Its south edge is
  witcher_279's forest (Andarian Scout Camp), left as its own spot.
- First build (2026-10-07): 127 spots → 93 forests (34 merged), 35–836 trees, median 165; 54 of
  90 eligible spots are still grove-bound (was 118 of 123); median planned net logs/h 2 427 →
  2 717. witcher_265 51 → 558 trees (its woodland is split with witcher_26, 656), witcher_89
  42 → 607. A dry trip of a spot's old window keeps the forest out for one regrowth window.

**Library hops (user decisions 2026-10-07, `lumber_opt.hop_choice`, `loop_lumber.try_hop`).** The rune
library is at home, so a leg that ends early used to pay the room (in, convert, store: ~56 s
measured) and the room exit plus a new run's start before the next spot, while its load was often far
below what the plan would risk. Now such a leg asks the plan, at home, whether to carry the load on:
- **When:** the harvest ended before its quota with no break due because the trees ran dry
  (`dry`, also the "no harvestable tree" abort) or every tree left was within a creature's reach
  (`creature_blocked`), or a threat's escape recall landed us home (a monster, and a red or other
  player too: user, "hop elsewhere with the load"). The runner recalls home first (`hop_home`
  phase) unless the escape already did. Not after: a break, a closed agent gate, possible staff, a
  speech hold, death, hits below 80 % (`HOP_MIN_HITS`, checked again after the plan: a spell cast
  before the escape can land at home), no live trapped pouch, or `--hops` (default 3) used. The
  decision runs like the room after a recall (`home_after_recall`): settled first and in mode
  'salvage', where only players and death count (since 2026-10-14). Before, a creature or a spell
  that followed us home stopped the run at the landing: a resting horse blamed for a spell crashed
  `lumber-20261013-161548-a508`, and lxl's reflected spell stopped `lumber-20261014-112045-b23a`
  with 1201 logs carried.
- **Where:** the spot a fresh plan would send a trip to (its Thompson pick; the greedy spot with
  `--exploit`), never the spot just left. `plan_from_store(carried=, hop_from=, home=)` asks
  `plan(carried=…)`; the answer is `hop` (or `hop_why`).
- **Whether:** renewal-reward at that spot's own posterior-mean net rate g. Storing first is
  worth carried − g·`HOP_BACK_S` (recall home, convert, store) and then a fresh trip
  (worth ~0 at its Q* by the definition of g). The hop is worth the best leg with the load carried
  in (`trip_terms(load0=)`: the load is lost to a death and thinned by thieves like the logs chopped
  there) with overhead `hop_out_s` (the spot's overhead minus the way out of home and the store there)
  plus `HOP_BACK_S`, each side as reward − g·time (`leg_value`). It saves the store at home and the way
  out (~70 s measured in the rental-room era, ~50 logs at 2 500 logs/h), so it pays while the expected loss of the carried load stays
  below that: on the live store (2026-10-07) up to ~1 500–2 000 logs carried; the leg's quota shrinks
  as the load grows (e.g. 5 550 → 4 150 logs at 0 → 1 500 carried for witcher_124). Nothing carried
  always hops (the store would only cost its time). **The way out is exposed too** (since
  2026-10-08): a death on the hop's way out (`hop_out_s`: the landing and the walk into the grove,
  at the spot's death hazard) loses the carried load and the gear and costs the recovery; it is
  counted on both sides, so the difference is the carried load at risk. The `hop` row gains
  `p_death_way_out` and `carried_lost_logs` (expected carried logs lost on the way out and the leg).
  Live 2026-10-08 Dan died 28 s after a hop's landing at witcher_336 with 1 028 logs; at that spot's
  hazard (`p_death_leg` 0.018 over a 1.4 h leg) the way out adds ~0.3 logs of expected loss, so the
  model would still have hopped: what was missing there was the hazard estimate (no history at an
  explored spot), and the area is now a no-go area (`lumber_opt.NO_GO_AREAS`).
- **Rows:** each leg is an episode row of its spot with `leg` (1, 2, …) and `carried_in`; a leg that
  went on is outcome `hopped` (its `why` the reason, `hop` the decision, `woods` only its own logs)
  and the last leg is the usual `stored` (its `woods` without what it carried in). `trip_obs` counts
  a hopped leg like an aborted one: logs and field time count, a threat ending it is "sent home", a
  hostile player in sight starts the spot's 30-min cooldown, and it has no overhead of its own (the
  next leg's walk out holds the hop, its home phases the way home); a stored leg's `hop_home` phase
  (the recall home before the question) is overhead. Every hop question is a `hop`
  job event (from, reason, carried, the hop or why not).
- **Runs:** the hop leg gets the plan's quota, regrowth window and a timeout that extends the run's
  deadline; per-spot threat memory (tracked reds escaped from, counted sightings) starts over. A run
  whose trip hopped ends after that trip at home; the overseer plans the next as usual.
  `--hops 0` restores going home after every leg.

**Home and the way out (user decisions 2026-10-04 and 2026-10-21).** The character's home comes from
`harness/data/homes.json` (`home.for_character`, keyed by the character's name: the proxy's
`world.self.name`, else the newest trip row's `character.name`). Since 2026-10-21 both characters'
home is Logan Wolf's house (`landing` 3575,3251,6, facet 0, `rune` "Logan's House"; at home =
within `home.HOME_R` 6 tiles of the landing on its facet), with its stockpile, chest, shelf and forge;
its rune library is DTF (`library_rune` "DTF Loot Chest" → the guild house landing 4134,1429, stand
4152,1429). (2026-10-04..21: Logan Wolf's rental room through the DTF house steward, docs/NOTES.md.)
A trip recalls out from home to the **landing
nearest the grove** (`lumber_opt.landing_for`: the first `places.landings` row from the home rune
library and the character's own runebooks/rune tomes, `places.known_books`, nearest the area: a
square's centre, a forest's nearest cell, where `dist` is tiles to that edge; a landing whose
tome/book is titled "Bad Places" is skipped (a rune's own name, "Orc Fort" or "Smugglers Den", counts for
nothing since 2026-10-19: user, the Urk Fort/Smugglers Den landing at Prevalia Quarry was safe); a landing
needs a walking route into the grove (a square's inner half, any cell of a
forest), else the next nearest; a library row costs one more recall: the own book's `library_rune`
into the guild house, then the walk to the stand), chops, recalls home on its own book's rune that
lands at home (its default when that one does, else the `rune` by name), converts and stores. No public moongates, no
walking from a bank. The route check plans on the map with the runner's budget (`make_route_fn`,
the same machinery as discover), at most 3 plans per spot per `plan`, landings farther than 300
tiles from the area's edge failing unplanned; answers are cached in the store's meta
(`lumber_landing_routes`, keyed by landing tile and area, a forest's cells by checksum), so later plans answer at once (the 3 seed
spots took 0.1 s on 2026-10-04). An active spot no landing reaches can't be picked; a character
without a home gets `ok: false`, "no home in harness/data/homes.json for <name>", and the spots
still ranked.

**Evidence.** Every trip writes an episode row, aborted ones too (§13), with `spot`, `outcome`/`why`,
the phases, `walk_out_s` (start to first chop), `chop_s` (attempts and the pauses between them,
speech holds excluded), `tree_walk_s`, `skill`, the `hatchet` (material by hue, tool bonus, uses),
`mounted`, `buffs` (names as `status.buffs` shows them: the title, else the cliloc rendered, e.g.
"Magic Reflection"; rows before 2026-10-03 22:40 hold the raw cliloc numbers such as '1044416'),
`carried_end` and `dry` (the candidate trees ran out); since 2026-10-03 also the
travel legs, the lockout waited, the supplies used, the skill at the end and the players seen (the
full list and what's still missing: "What the optimizer learns from" below). Hostile-player sightings
are the `pk_seen` job events inside a trip; deaths are the proxy's `death` events, blamed on a spot
when they fall in a trip there (up to 60 s after its end) wherever they fell (since 2026-10-11: an
escape run or the home landing an escape recall reached; 3 of 12 deaths had been dropped for lying
47–2 243 tiles away, OPTIMIZER.md F3), or within 30 min after it (the Terran PK killed us 11 s after
the runner stopped) and near its area, or, with no trip row around them, inside its area. Rows written
before 2026-10-02 count too: their walk out is
taken equal to the walk to the bank, chops cost 9.5 s each, and they aren't skill-rescaled. Rows of
the bank era (outcome `banked`, or none) stay history: their overhead is walk out + lockout +
convert + `to_bank` + store, next to the `stored` rows' walk out + lockout + `to_room` + convert +
store. Field
time excludes the travel lockout waited at the first tree (`lockout_s`: overhead, like the recall
itself), and a trip whose walk out never ended (`walk_out_s` null: the recall failed, the walk to the
library gave up) has no field time, so a travel failure doesn't count as a 0-log hour of the place.

**Model** (per spot; trips weighted by recency, half-life 14 days, so changes in competition, PKs or
patches show up within weeks):
- field rate λ (logs per field hour, walking between trees and interruptions included): Gamma
  posterior, quasi-Poisson with dispersion φ (Pearson over trips, ≥ 8 since logs come ~7.6 per
  success; 14 on the data of 2026-10-02, 8.7 on 2026-10-11). Prior = the measured spots' mean rate
  and their between-spot spread from a random-effects moment fit (the variance of the spot means less
  their mean sampling variance φ·rate/hours; since 2026-10-11, CV ≥ 0.15, was ≥ 0.35: the measured
  spread is 0.06–0.18, OPTIMIZER.md F4): an unvisited spot is "a spot like the others", explored but
  not trusted.
- **Growing skill, better tools, the Harvest aspect:** each trip's chopping time is rescaled by
  p_then/p_now, where p = Σ_wood tree-colour chance × min(1, (skill − offset)/divisor × (1 + tool
  bonus)) (wiki formulas in `woods.json`, colours above our skill counted as regular wood
  [INFERENCE]). Walking isn't rescaled. Then (since 2026-10-11) the whole field time by the trip's
  logs per success (`logs / successes`) over today's (`lps_estimate`: the newest 1 000 successes'
  mean, projected to now along a least-squares line over the last 72 h when it rises, at most 10 %
  above that mean; the plain mean trailed the day's own by 2–4 %): a node's quantity is fixed
  except for the Harvest aspect's procs, which double it (k334, k155), and their share grows with
  the aspect (7.6 → 9.2 logs per success, 10-03 → 10-11; within a spot the field rate rose
  3.7 %/day, of which 2.4 %/day was logs per success: OPTIMIZER.md F1). Then by the **character's
  drift** (`drift_levels`, since 2026-10-11): log rate = spot effect + a shared level g(day), fitted
  by weighted least squares from the spots chopped on two or more days (trips ≥ 10 min; a trip's sd
  0.10 per field hour; g smooth: its daily change may change by 0.02 a day, so a steady trend costs
  nothing), g carried along its last daily change for up to a day past the last day's middle. It
  catches what the runner, skill beyond the success chance and gear add (successes per field hour
  +1.3 %/day on 10-05..10-11: Smart Harvest's reach 1 → 2 and stand choice [INFERENCE]); the plan
  shows it as `drift.level_by_day`. So data measured at lower skill or aspect is credited with what
  the spot yields today. The formula gives 0.69 at 69.1 skill; Terran measured 44/63 = 0.70. Audit
  2026-10-11 (logs actual/predicted, 10-06..10-12): 1.27, 1.18, 1.19, 1.13, 1.08, 1.04, 1.02 with the
  rescale alone → 1.14, 1.06, 1.17, 1.10, 1.02, 1.03, 1.02 with the projection and the drift. What
  is left follows the aspect itself (10-08: logs per success at the cut 7.88 against the day's 8.21;
  that day's first trip re-activated the suit's aspect [INFERENCE: lost with the armor in the 10-06
  deaths]); the trip rows record its tier and xp since then.
- overhead T (since 2026-10-21: for a library row the recall into the guild house and the walk to the
  library's stand, the recall out, the walk into the grove, lockout, the recall home, the steps to the
  landing tile, convert, store; 2026-10-04..21 the room exit and the room took the place of the recall
  in): Normal posterior over the trips' overheads; prior `overhead_prior_s` = the walk from the
  `library_rune` landing to the library's stand for a library row (18 tiles at DTF; 0 for an own book)
  + 3 recalls of 4 s for a library row, 2 for an own book + the walk from the landing into the grove
  (its cached route, else the straight distance to the area's inner half) at 0.45 s/tile + the 60 s
  lockout + 40 s for the steps to the landing tile, convert and store (`OVERHEAD_FIXED_S`).
- **hazards (rewritten 2026-10-03, user decisions; exposure and kinds 2026-10-11):** competing hazards
  per exposed hour, each a Gamma posterior per spot over recency-weighted exposed hours, shrunk to a
  pooled rate. Exposed = the walk from the landing into the grove (`walk_in_s`: the walk out less its
  `out` travel leg) + the lockout waited there + the field time (deaths happen on the way in too).
  The pooled death and sent-home rates are scaled by a time-of-day factor per 6-hour UTC block
  (events per exposed hour there over the overall rate, shrunk by 5 pseudo events; `time_of_day` in
  the plan):
  - **death h_D** (PK or creature): prior mean = the spot's hostile-player sightings per field hour
    (Gamma, prior `hazard_prior`, 2 h strong) × P(death | sighting) (Beta(1, 3), pooled; only PK
    deaths update it) + the pooled creature-death rate (prior 0.01/h worth 20 field hours
    [INFERENCE]); that prior counts 10 field hours against the spot's own deaths. A death is a PK
    death when the runner's `death` job event says `cause: pk`, or a sighting fell in the 5 min
    before it; else a creature death. Since 2026-10-08 the runner's cause is whoever hit us within
    15 s (`died`, `DEATH_BLAME_S`: a player among them `pk`, else `mob`); only with no hit blamed
    does a hostile player in view make it `pk` (live that day an unlabelled grey body 18 tiles off
    made a gloomwood hunter's kill a `pk`; that row was corrected to `mob` on 2026-10-09). A death inside
    an escape (the recall loop ends "dead", no threat check after it) is recorded by `threat_stop` since
    2026-10-09: the witcher_193 PK death had no `death` job event, so the Jobs page showed 0 deaths to
    PKs that day (the row was backfilled from the proxy's `death` event).
  - **sent home h_S**: trips a threat ended without killing us: the row's `why` starts `threat:`
    (recall escape, guard flight, a creature or damage stop), or a `recall`/`guard_flight` job event
    falls in the trip, or the row's `creature.recalled` (the CreatureRun field, when present). A
    trip followed by a death within 30 min counts as a death, not as sent home. Since 2026-10-11 two
    hazards that add up, each with its own pooled rate: a creature (`threat: monster`,
    `creature.recalled`; pooled prior 0.2/h worth 2 h) and anything else, players mostly (0.3/h worth
    2 h) [INFERENCE]; a spot's priors count 2 exposed hours each. Before the field the walk in is
    exposed too (`trip_terms(t_in=)`: a death there loses what is carried and costs the recovery, a
    threat there ends the trip with nothing chopped).
  - **theft h_T**: `theft` job events, plus `theft_suspected` junctures with no such event within
    10 s, inside a trip. Rare, so pooled heavily: prior 0.02/h worth 20 h [INFERENCE], and a spot's
    prior counts 20 field hours. The share of the load one theft takes, f, has a Beta(1, 1) prior
    (0.5 [INFERENCE]: logs merge into one stack per wood, so one grab can take them all) and learns
    from each theft: wood taken / carried (the event's `carried` when recorded, else the trip's
    `carried_end` + taken, a lower bound [INFERENCE]); a theft of no wood counts 0.
- **trip size (rewritten 2026-10-03):** each trip is one renewal-reward cycle. Chopping Q logs
  takes t_f = Q/λ field hours; during it the three hazards compete (h = h_D + h_S), the load grows
  at λ, and a theft takes f of it, so the expected load is C(t) = λ(1 − e^{−kt})/k with k = h_T·f:

  $$B(Q) = e^{-h t_f} C(t_f) + h_S\int_0^{t_f} e^{-ht} C(t)\,dt, \qquad
  E[\text{time}] = T + \int_0^{t_f} e^{-ht}dt + R\,P_D, \qquad P_D = h_D\int_0^{t_f} e^{-ht}dt$$

  A death stores nothing (the carried logs are lost) and costs R of recovery: since 2026-10-11 the
  measured time from each linked death to the next lumber trip's start (gaps over 3 h left out),
  shrunk to 20 min by 2 deaths (0.96 h on 14 deaths, 2026-10-11; it includes the overseer's
  reaction); a trip sent home ends at τ and stores what it carries (the cycle just ends early); a
  theft lets the trip run on. Net rate = (B − supplies − G·P_D) / E[time], in logs at the board
  price, where G = **every unblessed item we carry at full replacement price**: all hatchets worn or
  packed (a newbied/blessed one, by its name, stays; a quality one without its own price at its
  material's), reagents at `reagent:<name>`, and the Harvest-aspect armor suit worn on every trip
  (`armor:harvest_suit`, 1 000 gp, user 2026-10-11); the rune tome is blessed; nothing is lost when
  Young (the "(young)" name label; Hackworth isn't). Unpriced items count 0 and are listed in the
  plan's `needs_prices` (and the plan's chat line) with the `ctl lumber price` to fix it. Without a
  live character the newest trip row's hatchet stands in. All integrals are closed form
  (`trip_terms`), so P_D ≤ 1 and the rate stays defined for any Q. Q* maximises it over 200…10 000
  logs (user decision; a log-spaced grid, then a golden-section refine to 10 logs), capped by what
  we can still carry: (weight_max − weight) / 0.025 st per log (the status packet's max includes
  Camping's bonus [INFERENCE]). No stint cap any more: the run is `--trips` = stint / trip (≥ 1),
  `--timeout` = max(30 min, 2 × trips × (Q/λ + T) + 10 min), so it scales with the trip. Being sent
  home alone never shrinks Q (nothing is lost); deaths, thefts and the gear at risk do.
- **grove capacity (2026-10-03, user):** the runner lists a spot's trees once per trip (its seed
  trees plus the map's tree statics in the area square, minus trees depleted or unreachable within
  the regrowth window) and ends the trip `dry` when they're all chopped. So a trip at a spot holds
  at most `grove_logs` = trees available now × yielding share × logs per tree:
  - logs per tree: successes per completed cycle in `harvest_attempts` (successes up to `depleted`,
    2.55 over 471 cycles, before Smart Harvest) × today's logs per success (since 2026-10-11: a node
    holds successes, aspect procs add logs; 19.3 logs then, 23.3 on 2026-10-11);
  - yielding share: per spot, Beta posterior, prior the pooled share (0.67 on 2026-10-03) worth 10
    tiles, from the tree tiles tried that ever gave logs (per-tree attempts, before Smart Harvest) and,
    since 2026-10-11, from the spot's **dry trips**: each a share = its successes / (successes per
    tree × the trees available when it started, `tree_yield(at=)`), worth min(trees, 30) tiles ×
    its recency weight (one grove's trees are emptied by the same players, so not independent);
    dry trips from before the area last grew (its forest's `built_t`) don't count. Since Smart
    Harvest (2026-10-04) stand-tile attempts touch no tree tile, so before this the share stayed at
    the prior for 85 of 91 spots visited (OPTIMIZER.md F2); on 2026-10-11 8 dry trips count (12 more
    predate the forests). It varies: 0.85 at Horseshoe Bay and
    Terran, 0.46 at witcher_282 (statics that aren't choppable, other players' chopping). Checked
    against the dry trips: Horseshoe Bay 40 × 0.85 × 19.9 ≈ 677 (dry at 605 and 613), witcher_282
    138 × 0.46 × 19.3 ≈ 1225 (400 + 800 in two trips 16 min apart).

  Q* is capped at `grove_logs`; when that binds (`grove_bound`), the run is that one trip (the spot
  is then out until its trees regrow), so the trip's overhead buys only
  those logs, and the runner gets `--trips 1` with the uncapped Q* as its quota, so it chops until
  the trees really run out instead of stopping at the estimate. Thompson draws include the yielding
  share, so an untried dense grove beats an untried sparse one more often. With a recall out before
  every trip the effect on recall-reached groves is a few percent (2–4 min overhead per
  30–60 min trip); on small groves it's larger (Corpse Creek, 34 trees: ~570 logs per trip
  with every tree back, fewer while the last trip's trees regrow, against a hazard-optimal Q* of ~1000).
- **choice:** Thompson sampling: one posterior draw per eligible spot (λ, T, sightings, P(death |
  sighting), h_D, h_S, h_T), the best wins. No spot pays travel beyond its overhead (since
  2026-10-04 every trip starts at home; the learned moves between spots and `travel_min` are gone).
  `plan` reports P(best) per spot from
  2 000 draws (the draws search every other grid point; all of a spot's at once in numpy, `_wins_np`), `mode: explore` when the pick isn't the
  best by posterior mean, and the runner command (`--spot`, `--trips`, `--logs-per-trip` Q*,
  `--regrow-min`, `--timeout`, `--hatchet`). Per spot it reports `deaths_per_h`, `sent_home_per_h`,
  `thefts_per_h`, `p_death_trip` and `loss_logs_trip` (logs lost to death and thieves plus the gear
  in logs, per trip of Q*); per plan the pooled rates, `theft_fraction`, `gear_at_risk`,
  `capacity_logs` (what we can still carry) and `home` (character, library, landing, `at_home`); per
  spot `trees`, `trees_out`, `yield_share`, `grove_logs`, `grove_bound` and its `landing` (source
  library/book, library, tome, book, name, x, y, dist, route_tiles, route_checked); per pick
  `landing`, `expected_stored_trip`, `p_death_trip`, `p_sent_home_trip`, `grove_logs`, `grove_bound`.
- **eligibility:** `active` status; a landing rune with a walking route into the grove (above); 30
  min after a death or a trip cut short with a hostile player in sight there; after
  a `dry` trip until the trees regrow; **unworkable** for 7 days after 2 trips in a row that got
  nothing for a reason that is the place's (no reachable tree, harvesting answered with something
  the runner doesn't know, e.g. a town region), then one more try (since 2026-10-03).
- **failed trips are evidence (since 2026-10-03):** such a trip counts at least 0.25 field hours with
  its 0 logs, so a spot that can't be worked loses its optimistic prior instead of looking untried
  forever. Trips stopped by monsters or players aren't the place's fault in this sense; their time
  already counts.
- **regrowth:** (gap, regrown) pairs, an isotonic fit of P(regrown | gap); the estimate is where it
  reaches 0.6. Pairs per tree from `harvest_attempts` (depleted, later attempt on the same tree;
  before Smart Harvest) and, since 2026-10-11, per stand from the runner's `stand` job events (a
  stand that ended "nothing nearby", later a stand on the same tile; regrown if that one gave logs:
  what the runner acts on). On the data of 2026-10-02 (137 tree pairs): 0/14 regrown at 15–30 min,
  7/50 at 30–45, 12/25 at 45–60, 44/48 later → 65 min. 2026-10-11: 277 tree + 972 stand pairs,
  still 65 min; stand pairs start at 60 min (the runner skips a dry stand for the window in force),
  76–86 % regrown from there, so the estimate can move down only as far as the shortest gaps seen.
  The old 20-min window sent the runner to depleted trees (docs/NOTES.md).
- **audit (since 2026-10-11, `ctl lumber audit [--days 7]`):** for each UTC day, the plan on the
  store as it was at 00:00 that day, scored on that day's trips: logs actual/predicted, sent home and
  deaths predicted vs actual (time-of-day factors included), the median pick/greedy posterior-mean
  value of that day's recorded plans, logs per success at the cut and that day. First run
  2026-10-11 (8 days, 47 h): logs 1.02–1.27 actual/predicted (was 1.07–1.29), sent home 131 vs 148,
  deaths 8.2 vs 11 (P(≥ 11) = 0.21; was 7.5 vs 12, P = 0.08).
- **hatchet:** for every owned hatchet (worn or packed; material by hue, quality by clicked name)
  and every buyable one with a known price (iron 25 gp at NPCs; `ctl lumber price hatchet:<material>
  <gp>` for the rest), the net logs/hour at the picked spot: λ rescaled to its tool bonus, minus wear
  (one use per success; uses 500 + tier bonus, `harness/data/hatchets.json`), in logs at the
  ordinary board price (9.5 gp, or `board:ordinary` from the price table). Every carried hatchet is
  lost on death whichever one is used (G above), so owned ones compete on tool bonus vs. wear, and a
  bought one adds its full price to G (worth it where nobody can kill us, not where they can).
  Unknown price → not used, and a break-even price is reported (the highest price at which it still
  beats the best priced option). `use` = pass `--hatchet <material>`; `buy` = a better one we don't
  own. Prices since 2026-10-11 (user): verite 5 000 gp; the other materials priced by tier, 25 ×
  200^(tool bonus / 0.14) between iron 25 and verite 5 000 (dull copper 50, shadow iron 110, copper
  240, bronze 520, gold 1 100, agapite 2 350, valorite 10 660, avarite 22 720; source "tier
  estimate"), so `buy` suggestions rest on those estimates.

**On the live store (a read-only snapshot, `now` = last trip + 10 min = 1791068770 ≈ 2026-10-03
23:06 UTC, no live character, seed 1).** 28 lumber trip rows, 12 counted sightings, 3 proxy deaths
(1 blamed on a spot: Terran, a PK death, Bastet sighted 11 s before), 4 `recall` job events, 0
thefts. Pooled: P(death | sighting) 0.198, creature deaths 0.0088/h, sent home 1.45/h (6
threat-ended trips: witcher_291 4, witcher_280 2), thefts 0.0175/h (the prior), f 0.5 (the prior);
gear at risk 25 gp (the last trip row's iron hatchet). Q* (net logs/h), old model → new:
witcher_282 1 000 (1 197) → 1 620 (1 177), horseshoe_bay 1 500 (1 213) → 1 820 (1 186),
terran_wilds 1 500 (1 184) → 1 270 (1 076), corpse_creek 1 000 (1 111) → 960 (1 083), witcher_291
750 (995) → 1 030 (913), witcher_280 750 (788) → 1 020 (732), shelter_island 500 (590) → 1 080
(583; Young-only, not eligible). The old sizes sat on the 60-min stint cap (λ·1 h, rounded down to
the grid) or on coarse grid steps. The new net rates are lower mostly because the threat stops
(h_S 1.0–3.0/h) end trips early and every new trip pays its overhead again; P(death) per trip of Q*
is 3–9 %.

**Anti-pattern guard:** optimizing toward one identical path and cadence is itself a behavioral
signature (ANTICHEAT.md §8.3). Thompson sampling varies the spot from stint to stint, and the runner's
human noise varies the rest. Variation is required, not an inefficiency to remove.

**Spots reached by recall (built 2026-10-03, superseded 2026-10-04).** Spots used to carry
`access {"method": "witcher", ...}` and `home {"method": "recall"}` plus the bank by the home rune;
since 2026-10-04 every spot is reached the same way, by the landing nearest it from home ("Home and
the way out" above), and `ctl lumber discover` keeps only the area, trees and the route from the
Witcher rune it was found by.

### What the optimizer learns from (audit 2026-10-03/04)

User request: check that the loop records everything the optimizer needs to keep improving for
weeks, and record what's missing. Counts are from the live store (`harness/data/harness.db`, opened
read-only, 2026-10-03 ~16:00, Hackworth on Witcher spots): 21 lumber trip rows (2 with the
2026-10-02 fields), lumber job events `travel` 4, `recall` 1, `pk_seen` 10, `flee` 13,
`speech_hold` 33 / `speech_clear` 19, proxy `death` events 3. "Added" = recorded since this change
(runner restart needed); the trip row is the `episodes` row (loop `lumber`).

| Decision | Inputs it needs | Where it's recorded (live count, sample) | Status |
|---|---|---|---|
| Spot choice: field rate λ | logs, field time, chop time, skill + tool bonus at the time, recency | trip row `logs`, `phases_s` (21), `walk_out_s`/`chop_s`/`tree_walk_s` (2), `skill` (2, 69.1), `hatchet.tool_bonus` (2) | had. Field time now excludes the travel lockout (`lockout_s`) and trips whose walk out never ended (added) |
| Spot choice: overhead T and travel | walk out, convert, to bank, store; travel between spots; the recall legs | trip row `phases_s`, `walk_out_s`; travel between spots learned from trip gaps; recall legs in `travel` job events (4; out leg sample: `charge`, 2.25 s, 38 charges) | had for walking spots. **Added:** each leg's `s` (walk to the library + casts), `walk_s`, `tries` (every cast: method, failure, seconds), `trip`, `spot`, `book`, `witcher_rune` (the 4 old events store the tome's *row* index in `rune`: the rune id was overwritten; the name "291 - …" still says it), failed walks/recalls as events (`ok: false`); trip row `travel` + `travel_s` |
| Travel lockout | seconds waited at the first tree after a recall | was in field time (6 "recently traveled" lines in the store, 9-48 s) | **added** `lockout_s`; counted as overhead |
| Failed trips as evidence | outcome, why, logs 0, place vs. travel vs. threat | trip row `outcome`/`why` (2; "to the rune library: exceeded 250 moves", "threat: red Lord Rasta Brazil …") | had; travel failures now carry no field time |
| Hazard per spot | sightings in trips, exposure (field time), deaths and their cause, trips a threat ended, thefts | `pk_seen` job events (10), field time, proxy `death` events (3; attributed by time/place), the runner's `death` job events (cause), trip `why` `threat: …` (6 by 2026-10-03), `recall` (4) / `guard_flight` job events, `theft` job events + `theft_suspected` junctures (0) | had; since 2026-10-03 tracked reds too (`source: tracking`), counted only within the react range and once per red per run (`counted`, §13 "Tracking reds"); hunt coverage per trip in the row's `tracking`. Since 2026-10-03 three hazards (death, sent home, theft; "hazards" above); the row's `creature.recalled` counts when present. Gap: a theft event's `carried` (the load when it happened) isn't recorded yet, so f learns from a lower bound |
| Death cost | carried logs, every unblessed item carried at its price, Young, recovery time | `carried_end` (2), `hatchet.newbied`, the pack's hatchets and reagents (state port), prices table (6 rows: 5 reagents at 3 gp, `recall_charge` 200 gp) | since 2026-10-03 the carried load (a dying trip banks nothing) and every hatchet + reagent at full price; nothing when Young; recovery 20 min is still [INFERENCE] (no resurrection timing per death recorded) |
| PK escapes | recall/guard flight in a trip, which spot | `recall` job event (1: Cambria rune, 47 charges, 2.24 s) / `guard_flight` (0) | had; `trip`, `spot`, `book` **added** to the `recall` event and an `escape` leg in the trip row's `travel`; since 2026-10-03 they are the sent-home hazard h_S |
| Trip size Q* | λ, T, the three hazards, gear at risk, weight room | the above; `world.self.weight` and `stats.weight_max` (state port) | renewal-reward model since 2026-10-03 (200…10 000 logs, capped by weight, no stint cap) |
| Regrowth window | depleted then retried trees | `harvest_attempts` 1 819 (success 708 / 5 386 logs, fail 628, depleted 451, unreachable 28, not_tree 10), `harvest_nodes` 345 | had (not per spot; fitted 65 min on 137 pairs) |
| Tree depletion, place failures | depleted/unreachable trees, "no harvestable tree" trips | `harvest_nodes` (317 depleted, 11 unreachable, 10 not a tree), trip `why`, `dry` | had |
| Crowding | other players at the spot | not recorded (only hostile ones as `pk_seen`) | **added** trip row `players_seen` (distinct players in view) + `players` (names, ≤ 10). Players named like creatures count as players: 'a stinky mongbat' and 'a wet mongbat' at the HB bank (2026-10-03 21:43, session 20261003_213125) were human bodies (0x190) with the player flag 0x20, notoriety 1, a backpack and a mount, hits 100/90 and no "(tame)" line: not pets |
| Skill growth over weeks | Lumberjacking per trip | trip row `skill` at the start (2); no skill-gain messages in the store (0 "has increased by"; the server sends skill packets only) | **added** `skill_end`, `skill_gain` |
| Harvest Aspect | tier/XP of the Harvest aspect | **not observable passively**: no buff, cliloc or speech carries it; only the `[aspect` gump (Aspect Mastery, gump id 0x907FC735) shows "Harvest" "Tier 0" (30 opens, newest 2026-09-28, a test character) | **readable on demand since 2026-10-04:** `ctl act aspect` opens the gump, parses it (`harness/aspects.py`: armor "Harvest" Tier 1, 361/1000 xp for Outland Dan) and closes it. Still not in the trip row or the formula; the recency weighting absorbs its effect meanwhile. A lost aspect (dropped armor, death) is re-applied with `ctl act aspect activate armor harvest` |
| Hatchet choice and wear | material, quality, tool bonus, uses left, price | trip row `hatchet` (2; `uses` is the table's total, not what's left); uses left only from a click: 4 "(N uses remaining)" labels (500 → 477, 2026-09-30); prices table 0 rows | **added** `hatchet_uses_seen` {n, t}: the newest label of that hatchet in the store. Wear per trip = `successes` (one use per success, measured). Since 2026-10-08 the runner clicks its hatchets before each trip (`hatchets` row: need, have, uses per serial). Prices still need `ctl lumber price` |
| Supplies per trip and their gold | library/own charges, recall casts, reagents, mana | not recorded | **added** trip row `supplies` {library_charges, own_charges, recall_casts, reagents_used} (reagents = pack count at the start minus the end; a charge counts when its recall landed [INFERENCE: RunUO takes it in the spell's effect]); per leg `mana_used`, `reagents_used`, `charges` (shown before the cast). `lumber_opt` prices them with `reagent:<name>` and `recall_charge` from the prices table and subtracts the per-trip cost (in logs at the board price) from the spot's net value; unpriced units cost 0 and are reported |
| Witcher library tomes | charges per public tome over time | `travel` out events carry `charges` (38, 37, 36: tome 0x546ACD06) | **added** the tome serial (`book`); the Jobs page lists every book with its charges over time |
| Captcha / speech-hold time lost | count and seconds | trip row `captchas`/`captcha_wait_s` (10 rows), `speech_holds`/`speech_wait_s` (4), `speech_clear` events with `waited_s` | had |
| Stationary penalty | clears, repositions, time | trip row `stationary_clears` (1 row), `buff_update` "Stationary Penalty" events (733) | had; **added** `stationary_s` |
| Weight cutoff | weight carried at the end | `world.self.weight`, max in `world.self.stats.weight_max` (status packet type ≥ 5, `world/parsers.py`) | **added** `weight_end`; the planner caps Q by (weight_max − weight) / 0.025 st |
| Bank deposit | boards stored | trip row `stored` (18; counted when the stack left the pack for the open box) | had |
| Boards into the Resource Stockpile | boards the stockpile took | trip row `stockpiled` (since 2026-10-05): the boards of the stacks the server confirmed ("You add 1 item(s) to the Resource Stockpile."; `stockpile.deposit`'s `added`); a refused stack or a stop before it doesn't count. `stored` still counts every board put away, chest included. Trips 104 (21:24, 2 410 boards) and 105 (769, a run started on the code before the field) were backfilled from their stockpile confirmations in the `events` table (6 and 2). **Hand stores (2026-10-08):** a trip that ends with its logs in the pack (no hatchet at convert, a lost connection, a failed library recall) books none of them, and the overseer converts and stockpiles them by hand (`ctl act convert --store`) outside any trip row. On 2026-10-08 that was 2 715 of the day's 30 787 logs (302 + 668 + 217 + 1 528; the Jobs page said 27 051 stored); the other gap was 1 028 carried logs lost with the death on trip row 175 and 7 boards trip 177 converted beyond its `logs` (its `woods` sum to 1 988). Since then `ctl act stockpile` books a lumber `store` job event {boards, woods, via: "ctl", ok} and the Jobs page adds it to `stored`/`stockpiled` (`stored_ctl`). Backfilled 11 events (7 166 boards, 2026-10-05 22:16 to 2026-10-08 21:37), each counted from the stockpile menu's per-wood totals before and after the overseer's Add Items (`gump_open` lines in `events`; every one since 10-06 equals the logs of the `convert` just before it). The 2026-10-05 19:54–20:04 deposits (8 + 36 + 8 603) were left out: they moved chest-era boards, already in those trips' `stored`, into the new stockpile | **added**; the Jobs page's "boards stored" (the row's `stored` shows there as "put away") |
| Colored wood mix → gold/hour | logs by wood, board prices | trip row `woods` (13 rows; ordinary 2 015, dullwood 43, copperwood 5), prices `board:<wood>` since 2026-10-05: ordinary 26.8 (commodity asks, ECONOMY §5.3), shadowwood 30, dullwood 22, copperwood 20, bronzewood 19; since 2026-10-06 goldenwood 70, rosewood 20, verewood 170, valewood 119, avarwood 698 (all from the user; every wood in woods.json priced) | prices in. The Jobs page values each trip at the board price as of its end (2026-10-05). The objective is still logs/hour: gold/hour isn't built (ECONOMY §6) |

Not recorded on purpose: per-trip mana regeneration (meaningless between legs), every step of the
walks (the proxy's `walk_moves` already has them).

**Not built (data or decisions missing):** gold/hour with per-wood prices (the objective would
become value per hour, ECONOMY §6; `board:<wood>` prices exist for all 10 woods since 2026-10-06),
our own marked runes at good spots (needs a Mark capture), hiking to Atlas POIs,
per-spot regrowth, the Harvest Aspect tier (above; its effect enters through logs per success).

## 7. Decisions (user, 2026-09-29)

1. **Venue:** start on Shelter Island (TestWorth is Young, confirmed by capture, §2). The regular
   overworld comes later and is a user-initiated move, because leaving Shelter renounces Young.
2. **Deed/return:** logs must be converted to boards for commodity deeds. The return trigger is the
   §6 risk/overhead trade-off (PK loss vs. trip overhead, including the 60 s post-recall/teleport
   harvest lockout). Boards bank in the room every trip; deeds are made at the quantum.
3. **Optimizer autonomy:** as proposed. Spot and trigger statistics update automatically within
   bounds; structural routine changes are user-approved per session. Grow later.
4. **Setup + demonstration:** the user does it once the tooling is in place (§10).

## 8. Prerequisites

1. ~~Cliloc messages aren't parsed~~ **done:**
   - S2C `0xC1`/`0xCC` → `cliloc` event (number + args)
   - `harness/uo/cliloc.py` renders from Cliloc.enu, read-only; 107 922 entries (e.g. 500498
     "You put some logs into your backpack.", 500493 "There's not enough wood here to harvest.")
   - also parsed now: vendor buy list/purchase (`0x74`/`0x3B`), context menus (`0xBF` 0x13/0x14/0x15),
     text commands (`0x12`), lift/drop/equip (`0x07`/`0x08`/`0x13`)
   - C2S `0x6C` and `0xB1` corrected to the Outlands layouts
2. ~~Captcha detection~~ **known from the demo (§12.2):** real captcha = gump id `0x00000001` with
   text entry 2 and submit button 594. Decoy "Captcha" gumps open on every attempt and must never
   be answered. The runner's detection trigger keys on the gump id + entry + button, never on text.
3. ~~Pause/kill/break proxy flag + budget file~~ **built** (commit 2ffb29a: the proxy-enforced agent
   gate, `harness/agent_gate.py`). The routine runner has to honor gate refusals as a typed
   `paused` failure and resume cleanly.
4. **Map/statics/tiledata reader** (Phase 4 decision, not built). Outlands ships its own formats:
   `facet0N.mul`, `art.uoo`, `artdata.uoo`, not `map0.mul`/`artLegacyMUL.uop`. The reader has to
   handle them. Needed for tree positions and pathing beyond walk memory; not needed for the demo.
5. **Live validation of target / lift / drop.** Builders exist (`actions.target_object`, `lift`,
   `drop`). HANDOFF lists speech, dclick, gumps, spells and item queries as proven live, not these.
   The demonstration capture provides the stock-client reference packets to compare against.
6. Add `room` to the speech allowlist (built with the agent runtime; not needed for the demo).

## 9. Milestones

| # | Deliverable | Done when |
|---|---|---|
| M0 ✅ | Demonstration capture (`20260929_204225`) + `loop_mine.py timeline` + `lumber.json` | Done 2026-09-29: §12; `test_loop_demo.py` pins the facts. Smart Harvest self-target confirmed 2026-10-04 (row in §2). Still open: deed from a 5 000 backpack stack |
| M1 (runner-level) | Perception: cliloc parsing, captcha gump detection (gump id + entry + button; decoys ignored), harvest outcomes | Built into `loop_lumber.py`; offline-proven (§13). A reusable perception layer comes with M6 |
| M2 | Skills: goto with door opening, harvest attempt, convert, enter room, store, exit room; offline in `test_loop_lumber.py`, then live, attended | Offline ✅; live ✅ (attempt 2c, 2026-09-29) |
| M3 | Routine runner, full loop (no deeds) | Offline ✅ (2 trips); live ✅ run 3: 3 trips, 50 boards, live captcha handoff (§13) |
| M4 ✅ | Harvest memory, episode log, report | Done 2026-10-02: every trip (aborted ones too) is an episode row; `ctl lumber plan` reports λ, T, hazard and the regrowth estimate per spot |
| M5 (built) | Bandit + return trigger | Built 2026-10-02 (§6): Thompson sampling over spots, Q* from hazard and overhead, hatchet choice. Done when boards/active-hour improves over a baseline on the same character without violating §1 (weeks of runs) |
| M6 | LLM planner composes and repairs the routine | Phase 4 done criterion: NL objective → loop run, with captcha handling demonstrated |

## 10. Demonstration runbook (user)

**Setup (one-time, by hand, can be done through the proxy):**
1. Start the chain as in HANDOFF.md "Operate": proxy (restart it so the live state port has the new
   parsers), divert NAT, launch the game.
2. Check Young: single-click yourself; the label shows `(Young)`.
3. Rent a room: say `rent` (or `room`) near the Shelter innkeeper, click Rent Room three times.
   Enter, drop a container on the floor, say "I wish to secure this" and target it. Exit.
4. Equip a hatchet. Carry some gold for blank commodity deeds (5 gp each).
5. Note TestWorth's Lumberjacking skill; if it's low, a Test Shard template can set 60.

**Demonstration (one continuous session through the proxy, ~20–30 min so a captcha shows up):**
1. If you have gold: at the banker, buy a few blank commodity deeds, the way you normally would.
   With 0 gold, skip this step and step 6; the rest of the demo doesn't depend on them.
2. Walk to trees where harvesting works. Double-click the hatchet (if a target cursor appears, target
   yourself). Harvest until the spot is empty, move to another spot, keep going.
3. When the captcha appears, solve it normally.
4. Convert logs to boards (double-click the logs).
5. Walk to the inn, say `room`, Enter Room.
6. Try a deed: double-click a blank deed and target the boards in your backpack, even though it's
   fewer than 5 000; the message tells us whether partial stacks or the backpack are allowed. If
   it's refused, try with the boards in the bank box on a later trip.
7. Put the boards (and any deed) into the secure container.
8. Exit via the door (Exit to Town). Walk out and double-click the hatchet straight away. A lockout
   message confirms the teleport lockout.
9. Tell me the session tag (`logs/session_<tag>.*`). I run `python harness/loop_mine.py timeline
   <tag>`, write `lumber.json`, and pin the facts in a replay test.

Nothing in the harness injects during the demonstration; the proxy only relays and records.

## 11. Deferred: come back to these before the overworld (noted 2026-09-29)

**Update 2026-09-29 (night):** the overworld brief is planned in `docs/ROADMAP.md`, with research
in `docs/research/` (ECONOMY, TRAVEL_DEATH, THREATS). The threat classifier, pack ledger and
overseer bus are built (`harness/threats.py`, `harness/ledger.py`, `harness/ctl.py`); the escape,
death-recovery and restock actions wait for demo captures (ROADMAP "Demos").

1. **Hazard learning pipeline.** Episode-log schema for exposure and hazard events per region;
   the Gamma-Poisson `h` estimator; the report showing `h` and its uncertainty per region; how the
   user sets priors.
2. **Red-name escape by recall.** Needs Magery (or recall scrolls), reagents and a rune/runebook
   marked home: town/inn, since recall into the rental room is impossible. Open questions:
   - cast time vs. how fast a PK closes in
   - interruption by damage
   - fallback when fizzled or out of reagents: run, drop the harvest, or hide
   - escape latency budget from sighting to cast
   The agent cast path exists (`actions.cast_spell` + target, proven live); the rune target flow
   isn't captured yet.
3. **Detection range: do we need Tracking?** The world model only knows mobiles the server sends
   (0x20/0x77/0x78 with notoriety), so detection range = the server's update range. That's about
   18 tiles for UO servers ([INFERENCE] for Outlands; measure from captures as the distance at
   which mobiles first appear). The Tracking skill may reveal players beyond that range. To check:
   Outlands Tracking mechanics (range, what it reports, cooldown, whether its result arrives as a
   gump/cliloc the world model can read), and whether the earlier warning is worth the skill
   points. Hidden/stealthed PKs are invisible either way.

## 12. Demonstration findings (session 20260929_204225, user-played)

Source: `python harness/loop_mine.py timeline 20260929_204225`. Every fact below is pinned by
`harness/test_loop_demo.py`.

### 12.1 Mechanics verified in-game
- **Harvesting = one attempt per use.**
  - Double-click the equipped hatchet → cliloc 1010018 "What do you want to use this item on?" plus
    a location cursor (type 1).
  - Target the tree (a static: 0x0CE0 at (1898, 2622, 10)).
  - The result arrives about 4.1 s later: fail cliloc 500495, success plain text "You chop some
    logs and put them in your backpack." (+5 and +7 logs).
  - Nothing auto-repeated, because the demo targeted trees, not the character. Whether targeting
    yourself starts Smart Harvest was untested then; confirmed 2026-10-04 and used by the runner
    since (§2, §13 "Harvest attempt"). Each self-target is still one attempt.
  - Yield on Shelter at Lumberjacking 60.2: 2 successes in 12 attempts, 12 logs, one attempt about
    every 9.5 s by hand, so about 6 logs/min. [INFERENCE from a small sample]
- **Conversion:**
  - Double-click the hatchet, target the log stack → "You shape the logs into boards."
  - The ratio is **1 log → 1 board**. Logs of one kind stack, so a trip needs one conversion per
    stack.
- **Weight: logs and boards weigh the same.** The status weight moved +1 for +5 logs, 0 on 5 logs →
  5 boards, +1 for +7 logs, and −1 when the 7 logs merged into the 5-board stack. That matches
  0.025 st each with the server rounding each stack up to whole stones. Max weight is 570 st, so
  weight never limits a trip.
  → **Convert once per trip, just before storing.** Converting during harvesting gains nothing: same
  weight, same loss if killed, same number of actions.
- **Deed:** double-click the blank commodity → "What resource to you wish to create a commodity
  for?" → target the boards → "Commodity for that item must be of at least 5000." (12 boards in the
  backpack). So the quantum is confirmed. Whether a backpack stack is acceptable at 5 000 is still
  open, because the quantity check fired first.
- **Travel lockout confirmed:**
  - "You exit the rental room." at 13:17.7
  - "…must wait 19 seconds…" at 13:59.2
  - 41.5 s + 19 s = 60 s from the room exit
- **Banker purchase:** context menu index 1 (Buy, 3006103) on Len → buy list "Blank Commodity 5gp,
  Vendor Rental Contract 100gp". Backpack gold is used (21 → 16). With 0 gold the answer is cliloc
  500191.
- **Rental room:**
  - Context menu "Rent" (index 1) on Jayne the innkeeper, or saying `room` from 11 tiles away,
    opens gump `0x8EAEFBDB`. Button 4 three times rents (paid with 5 000 rental credits), then
    button 4 enters.
  - Inside you land at (39, 65, 1). The door `0x45757DCB` opens the same gump; button 4 exits to
    (1932, 2589).
  - Securing: drop the container on the floor, say "I wish to secure this", target it →
    "Secures Used: 1 / 2".
  - Drops into a container use x = y = 0x7FFFFFFF (client auto-position).

### 12.2 Captcha: the real gump and decoys (see ANTICHEAT.md §8.13)
- **Real captcha:**
  - It appeared on the **first** harvest attempt, not after 5–10 min.
  - gump id `0x00000001`: `textentrylimited` id 2 (max 3 chars) and one reply button, 594.
  - The digits are drawn as `tilepic` dot glyphs (graphics 572 and 6255) at layout coordinates.
  - The human answered `326` with button 594 → "Captcha successful."
  - No further real captcha appeared in the ~12 min that followed. Most of that time was spent
    elsewhere, not harvesting.
- **Decoys:** every harvest attempt also opens a gump with the same words ("Captcha", "Type the
  Value", "Click when complete"):
  - a random gump id each time (≥ 10 distinct)
  - `nomove/noclose/nodispose`
  - **no buttons**
  - all text as `croppedtext` at negative, offscreen coordinates
  - `xmfhtmlgump` with nonexistent cliloc numbers

  A human never sees or answers them. A bot matching on text would answer them. The detection
  trigger is therefore gump id + text entry + submit button, and the agent never replies to any
  gump without a reply button.

### 12.3 Consequences for the loop
- The §3 Harvest state is: dclick hatchet → target the next tree tile → wait for the result
  message, repeated per tree until the depleted cliloc (500488/500493), then the next tree. Trees
  come from the demo now, and from the map reader later.
- Conversion happens once per trip, before Store.
- After the room exit, the 60 s lockout overlaps the walk out. The loop waits only for the rest.
- `r` on Shelter (~6 logs/min by hand) makes the 5 000 quantum ≈ 14 h of harvesting. [INFERENCE]

### 12.4 Decided (user, 2026-09-29): prove the loop first, no deeds
The Test Shard clears rooms daily at 00:00 UTC (§2), and the agent runs ≤ 8 h/day, so room stock
won't reach a deed at the demo rate. Decision: first prove the agent runs the loop minus deed
creation on Shelter, with the room as daily scratch storage. Efficiency (and with it where the
stock lives and whether to raise skill first) comes after the proof.

### 12.5 Decided (user, 2026-10-04): no bank; boards into the rental room's chest, recall to the nearest landing
Supersedes the 2026-10-01 decision "bank the boards, no rental room" (kept below as history).
**Its home part is history since 2026-10-21 (§12.6: Logan Wolf's house); the no-bank and
nearest-landing rules stand.** As decided then:
Every trip starts and ends at the character's home (`harness/data/homes.json`, `harness/home.py`):
in the rental room or the guild house by it. Out: through the room's door ("Exit to House
Steward", a teleport to the landing: the 60 s harvest lockout and the Stationary Penalty follow,
both waited out by the first chop), then the user's rule: "always recall as close to the
lumbering spot as we can via rune tomes in the rune library or our own rune tomes/books in our
backpack, never public moongates or starting at banks and walking". The landing is the rune
nearest the grove of the home rune library or the character's own books, with a walking route
into the grove, the DTF "Bad Places" tomes' runes left out (a rune's name doesn't count since 2026-10-19)
(`lumber_opt.landing_for`, the same choice `ctl lumber plan` shows). The walk to a library tome
ends on a floor at or below it (`agent_link.not_above`, since 2026-10-19: the DTF guild house's
walk took the stairs and stood on the floor above the shelves, z 26 over tomes at z 7-22, and the
server answered "That cannot be seen."; `test_mover.py` `test_not_above`). Home: the own book's default
rune (Outland Dan: runebook `0x49865F8F`, "DTF Loot Chest" → 4134,1429), the house steward's
"Room" → "Visit Other Rooms" → the owner's row (Logan Wolf's room, arrival 403,923 on facet 3),
the logs converted there, the boards added to the room's **Resource Stockpile** `0x62645C82`
(since 2026-10-05, user: "It is where we will now drop off all our boards"; `harness/stockpile.py`:
its menu, Add Items and one target per stack; `homes.json` `stockpile`; a home without one puts
them into the secure chest `0x4AE0DD2C` 1 tile from the arrival), then the room shelf's Restock
with our backpack and Resupply (user, 2026-10-05: his routine; the shelf takes the spent trapped
pouch and any spare supplies, and Dan keeps exactly the loadout; the trip row's `restock`; with no
shelf in view the spent pouch goes into the chest). The run ends in the room. Why:
- the room is the safe place: no one follows in, no recall reaches it, and the logs are converted
  away from the grove (live 2026-10-03 a 12 s conversion under attack in the field cost 45 hits)
- the boards collect in one secure container at home instead of a town bank on the way, so no
  speech, no banker search and no walk from a bank into the grove
- the nearest landing replaces the per-spot travel notes, moongates and banks: one rule for every
  spot, the shortest walk into the grove, no public moongate crowds
- the costs the 2026-10-01 decision avoided are gone: Outland Dan co-owns a rented room (no rent of
  his own, no Test Shard wipe on the live shard), and the room exit lands at the guild house, not a
  random inn

After a PvP escape the run still stops at home outside the room: entry may be refused for 2 min
after PvP (wiki), and the logs stay in the trapped pouch. A hostile player in view while we stand
on the way-home rune's tile (the room exit and the recall home both land there) or in the room
stops the run without a recall (`on_home_rune`): a recall onto our own tile shows no arrival and
would recast until the 20 s escape budget is spent.

**History, 2026-10-01 (superseded): bank the boards, no rental room.** The runner then ended each
trip at a banker and dropped the boards into the bank box, on Shelter Island with a fresh Young
character: no rent, no Test Shard room wipe, no lockout from a room exit, any town with a banker.
The demo's Shelter room knowledge left lumber.json on 2026-10-04 (its capture facts stay in
`harness/test_loop_demo.py`).

### 12.6 Decided (user, 2026-10-21): home is Logan Wolf's house
"We've moved from an inn room into our own house." Supersedes §12.5's rental room. Every trip
starts and ends at home = Logan Wolf's house (facet 0, landing 3575,3251,6; at home = within
`home.HOME_R` 6 tiles of it). Nothing enters or leaves a rental room any more. Converting, the
stockpile and chest, smelting at the house forge, the drop-off and the house shelf's Restock +
Resupply all happen at home, near the landing tile (walked to when an item is out of reach). The
way home and the red escape: our own book's rune that lands at home: its default when that one
does (the spell-on-book fallback while the book recharges goes only to the default), else the rune
named in `homes.json` `rune`, "Logan's House", by name (Outland Dan and Logan Wolf: their default
since 2026-10-23; Dan's was "DTF Loot Chest" before). Out by a DTF library tome: first the own book's
`library_rune` ("DTF Loot Chest") into the guild house, checked against its landing, then the
walk to the tome as before; out by an own-book rune: one recall from home. The guild shelf (its
recall scrolls top up Dan's runebook) is used only when a trip passes through the guild house
anyway and the house shelf left something out or the book is short. Why: the house is ours, a
recall reaches it directly (no steward, no 2-min PvP entry refusal, no facet-3 room without a
map), and the runners no longer have to pass through the guild house to get home. `ctl act room`
and `harness/room.py` stay as a generic tool for rental rooms; no runner uses them.

## 13. Runner (`harness/loop_lumber.py`, built 2026-09-29)

Shared plumbing moved to `harness/agent_link.py`: `Link` (control + state ports, gate-aware
`act()`) and `Mover` (walking, learned blocks, doors). `errand_bank.py` uses it too.

- **Trip** (since 2026-10-21, user decision §12.6: home is Logan Wolf's house; 2026-10-04..21 the rental room, §12.5):
  1. **Home:** the character's home by its name (`world.self.name`; `--homes`, default
     `harness/data/homes.json`); none: abort "no home …". At the start the runner reads its own
     runebooks and rune tomes once (`escape.read_book`: title, default rune, charges, every rune's
     landing tile; remembered for `lumber plan` by `places.remember_book`) and picks the way home and
     red escape (`prepare_recall`, required for every spot; `--recall off` is gone): among the books
     with a charge or a castable Recall, first one whose default rune lands at home (`home.at_home`;
     the fastest, and the spell-on-book fallback while a book recharges goes only to the default),
     else one holding a rune matching `homes.json` `rune` ("Logan's House") that lands at home; its
     exact name (`home_rune_name`) then goes with every recall home and every escape (`recall_out`,
     `go_home`: `escape.escape(rune=)`). Neither: abort "no way home (…)". With the books read
     2026-10-21: Logan Wolf's tome goes by its default, Outland Dan's runebook by name (its default
     is "DTF Loot Chest").
  1a. **Resupply** (since 2026-10-05, user; `resupply_home`, `--resupply on|off`, default on): before
     each trip at home, the loadout is topped up from the Storage Shelf (`harness/shelf.py`, the same
     flow as `ctl act resupply`; docs/NOTES.md "Storage shelves"): the house shelf in view at home
     (`where` 'home'). When that one lacks something ("No resupply: …", or "Unable to resupply: no
     items available."), or our way-home book holds fewer than `BOOK_FULL` (10) charges (since
     2026-10-11, user: "Recalls should be available on the guild shelf"; `book_charges`, read at the
     run's start, less the charge each recall by it took, `note_book_charge`), the guild shelf is
     flagged (`guild_shelf`), but only when the trip's landing is a library row: an own-book trip
     logs that the guild shelf is skipped. A flagged guild shelf runs right after the recall into the
     guild house (`guild_resupply`, `where` 'guild'; Outland Dan: 0x40B84C55, the secured one on its
     tile skipped). A shelf tops the
     book up to 10 on its Resupply when it holds recall scrolls and the character's loadout has the shelf
     option for it enabled (user, 2026-10-12: enabled for his characters); the shelf's reply doesn't list
     the charges as an added item ("it had nothing to give" can still recharge); after the guild shelf the
     runner counts the way-home book as full [INFERENCE: its scrolls don't run out]. A shelf that
     fails is logged and passed over; what
     each gave and lacked is the trip row's `resupply` [{where: home|guild, shelf, s, added, missing,
     none_available}] (rental-room era rows say `room`/`landing`). Then the trapped-pouch check
     (`pouch_ready`): with the guild shelf flagged it waits until after that shelf (`guild_resupply`;
     also on the early returns of `go_out`, without a shelf), since the trip's pouches may come only
     from there; still none, a `low_supplies` juncture and an abort, exit 1 (from the guild house the
     runner recalls home first, `home_on_abort`). Offline:
     `test_loop_lumber.py` scenarios `resupply`, `resupply_book` and `no_pouch` (both empty).
  1a'. **Hatchet uses** (since 2026-10-08, user: "carry enough hatchets to complete the max chops the
     trip would require"; `hatchets_ready`, `hatchet_uses`, `uses_needed`): a hatchet loses one use per
     successful chop and breaks at 0 ("You broke your axe.", cliloc 500499, with that chop's logs;
     live hatchet 0x5D8F64ED: 1125 → 154 uses over 970 successes). After the home resupply the
     runner single-clicks each hatchet it wears or has in the backpack itself (the server's "(N uses
     remaining)" label; else the newest label on record, else its kind's full uses) and needs
     quota / 5 uses (`HATCHET_LOGS_MIN`: the fewest logs a success gave in 11 398 since 2026-10-06; mean
     8.2). Short, at home: first the house chest's hatchets come into the pack (`hatchets_from_chest`,
     since 2026-10-12; live 2026-10-11 the lone hatchet stayed in the chest and the trip recalled out
     without one), the most uses first (the newest label on record, else the kind's full uses), each
     read by a click once carried, until the quota is covered or the chest has none. Still short: more
     from the house shelf (since 2026-10-31, user: "pull more hatchets from the shelf itself if it needs
     more and there are none in the chest"): every carried hatchet goes into the chest, the shelf's
     Resupply hands out the loadout's hatchets again, and the chest's best come back out until covered;
     round after round while each gains uses (the shelf gave none: the hatchets come back and it stops).
     Until 2026-10-31 only the most worn one was swapped and the chest was read last: with a 2000-use
     quota, a one-hatchet loadout and fresh verite hatchets of 1875, it swapped full for full until the
     shelf ran dry (lumber-20261031-220115-8cb4, 8 swaps). Still
     short: an attention `low_supplies` juncture (item `hatchet uses`) and the trip goes on; no hatchet
     at all: the juncture with 0 uses, the run ends at home, exit 1, no trip. A hatchet that breaks
     mid-trip hands the chopping to the next one (`hatchet()` picks among those left); a library hop
     whose quota the hatchets can't cover goes home first, unless this run's last top-up at home already came up
     short (`hatchets_out`: the shelf and chest had no more; since 2026-11-21, after three runs in a row ended at
     home on tracked reds with the shelf empty): then it hops on ("hatchets: N uses for the hop's M; the house had
     no more at the last top-up: hopping anyway"), never with 0 uses. The trip row's `hatchets` {need,
     have, uses, how, swapped (each hatchet put into the chest), from_chest}. Scenarios `hatchet_swap`
     (10 uses for a 100-log trip: swapped for the shelf's fresh one), `hatchet_back` (the shelf has none:
     the worn one comes back out, the trip goes short), `hatchet_chest` (the chest's spare covers the
     trip, no swap), `hatchet_none` (it won't come back out: no trip) and `hatchet_breaks` (the worn one
     breaks, the spare chops on, stored); `harness/test_lumber_hatchets.py` the rounds against the shelf
     (the live case, a two-hatchet loadout, a quota beyond it).
  1b. **Mount** (since 2026-10-05, user; `mount_home`, `--mount on|off`, default on): at home and not
     riding, our pet within 3 tiles (the one remembered for this character, else the pet whose menu
     offers Release) gets the stock double-click (`harness/mount.py`; docs/NOTES.md "Our mount"). A
     ghost (0xBF sub 0x19) can't be ridden: an attention `low_supplies` juncture (item `mount`, once a
     run, `mount_missing`: a healer or stable master revives it; until 2026-10-21 going through the
     rental room's steward did) and the trip goes on foot. Our house and the DTF guild house rest a
     ridden mount when we come into them by recall and give it back on the recall out ("Your mount
     returns."; the house: user 2026-10-21): at home a remembered mount not in view is `resting`, no
     detour, and after the recall out `mount_after_recall` checks we ride (not after the recall into
     the guild house, where it rests again). A remembered mount not back after the recall out is the
     same juncture, unless the server rested it again since the recall out ("Your mount finds a quiet
     place to rest safely." with no "Your mount returns." after it, `mount.rests_now`; live 2026-11-28
     witcher_181, an escape off the landing walked into such a place): `resting`, no juncture, and the
     server gives it back as we walk out. Trip row `mount` {pet, mounted, resting, why}.
  2. **Out** (`go_out`): from home. Unless already at the grove (its area + 10) or no farther from
     it than the landing, recall to the landing (`lumber_opt.landing_for`, chosen once a run; the
     route check plans on the map with the Mover's planner and caches answers, `--no-map`: cached
     only): a library row by `to_library_house` (the own book's `library_rune` by name, the way-home
     book first; a `travel` job event with leg `to_library`; a landing more than LANDING_SLACK (3)
     tiles from `library_rune.landing` or on another facet aborts; skipped when already in that
     library, `places.library_at`; no `library_rune` in homes.json aborts), then `guild_resupply`,
     the walk to its tome (intent `to_library`) and `escape.escape(tome, rune=name)`; an own-book row
     by `escape.escape(book, rune=name)` from home. The `travel` leg `out` (timed from after the
     recall into the guild house) carries `landing` {source, library, tome, book, name, x, y}.
  3. **Harvest** by Smart Harvest at stands by the spot's trees (§13 "Harvest attempt", "Trees";
     trees out of wood in the last `--regrow-min` are skipped); each chop's logs into the trapped pouch.
  4. **Home** (`come_home`; its phase key is still `to_room`): `go_home` recalls by the way-home
     book (`travel` leg `home`; `rune=home_rune_name`, none when its default lands at home) unless at
     home already; a recall that lands anywhere but home aborts. Then, standing more than
     `stockpile.STOCKPILE_RANGE` (2) from the landing, the walk to the landing tile (intent
     `to_room`; facet 0, planned on the map).
  5. **Convert** at home: the trapped pouch set off ourselves, opened, every log stack → boards.
  6. **Store** (`store`): every board stack into the house's Resource Stockpile (`harness/stockpile.py`,
     `homes.json` `stockpile`; a home without one: the chest), then the house shelf's Restock with
     the backpack and Resupply.

  Like a player, the runner opens the backpack before targeting logs in it, whenever the server
  hasn't opened it this session (ANTICHEAT.md §10, closed containers). It says nothing.

  A run ends at home. The trip phases are `harvest` (the way out included), `to_room`
  (the recall home and the walk to the landing tile; 2026-10-04..21 home + into the room), `convert`,
  `store`; the outcome `stored` (rows of the bank era say `banked` with `to_bank`). The intents are
  `to_library` (the recall into the guild house and the walk to the tome), `recall_out`, `to_tree`,
  `chop`, `recall_home`, `to_room`, `convert`, `store`, `trip_done`, plus `escape` and `break_due`
  (below); `leave_room` is no longer emitted (rental-room era rows have it).
- **Hatchet (since 2026-10-01):** the best tool bonus by material (the hue; since 2026-10-05, when
  the shelf started handing out GM coloured hatchets), worn first among equals, else the shallowest
  in the backpack or in a bag in it at any depth (`hatchet()`, `pack_depth`); one in a chest or the
  bank box doesn't count. Before
  each use, the containers on the way that the server hasn't opened yet are opened outermost
  first (`containers_to_open` + `Link.open_containers`, the closed-containers rule). Only items the
  world model knows are found: a bag the server never listed has to be opened once in the client.
  **In hand while chopping (2026-10-03, session 20261003_213125):** every spell cast (Magic
  Reflection at home, a recall) moves the hatchet from the hand to the pack (`0x1D` + `0x25`),
  and the double-click on a packed hatchet makes the server equip it (`0x1D` + `0x2E` layer 2)
  before the target cursor comes, so the runner never equips it itself and chopping works either
  way. The trip row's `hatchet.worn` is whether it was in hand when the last chop's cursor came
  (`row_hatchet`), `worn_at_start` the reading at the trip start; a trip that never chopped keeps
  the start reading. Trip 1 of 2026-10-03 read `worn: False` at 21:43:43 (the 21:43:17 Magic
  Reflection cast had packed it) though it was in hand from the first chop at 21:44:39 to the end.
- **Harvest aspect armor (since 2026-10-04, user; `aspect_ensure`, `harness/aspects.py`):** before
  heading out each trip (before `go_out`), the runner checks the six armor layers (legs, helmet,
  gloves, gorget, chest, arms) passively: worn, and in the aspect's hue (2086 for Harvest; a piece
  that was dropped or stored comes back in its own hue, the shadowhide chest 2406). Only when one
  isn't, it opens the `[aspect` menu like a player and activates Harvest on the armor (Activate
  twice; 5 Arcane Essence). "Your armor is already of that aspect." costs nothing and teaches the
  run the suit's real hue (a custom aspect hue from "Manage Hues"). A missing piece, a failed
  activation or essence below the menu's warning level (50) is a `low_supplies` juncture once per
  run (`item` "harvest aspect armor" / "arcane essence") and the trip goes on without. The trip row
  carries `harvest_aspect` {ok, action none|already|activated|failed|missing|off, missing, plain,
  charges}; activations are `aspect` job events. `--harvest-aspect off` skips it. Since 2026-10-11
  (`aspect_read`, `--aspect-read trip|off`, default trip) the runner also reads the [aspect menu
  once per trip with the suit worn (~6 s at home, opened and closed like a player) and records
  `harvest_aspect.armor` {aspect, tier, xp, xp_max, active_tier} and `charges`, so logs per
  success can be tied to the aspect's progress later (OPTIMIZER.md); a failed read is
  `read_error` and the trip goes on. Live 2026-10-04
  (Outland Dan, the check run outside a trip): all six "plain" under a wrong hue on purpose →
  menu → "already" in 5.5 s, hue 2086 learned, the next check passive.
- **Monsters fighting someone else (since 2026-10-01, knowledge #89):** runs had stopped for 'a
  great hart' and 'an eagle' in war mode 8 tiles away that were fighting other players and never
  touched Hackworth. `threats.assess` now rates a creature whose only aggression evidence is war
  mode `watch` while its latest 0x2F swing (`world.swings`) is at someone else, no older than 10 s,
  it hasn't swung at us in that window and it isn't within its strike range of us. Swinging at us,
  a stale fight or melee range keeps `flee` (threats.py docstring).
- **Escape instead of abort for monsters (since 2026-10-01):** a `flee`-level creature, or one
  swinging at us (0x2F, defender = self), posts the urgent `threat` juncture as before with
  `data.action = "escape"`, and the runner walks away from it: to a tile 2 beyond its reach
  (`ESCAPE_MARGIN`; the reach is its flee radius, or for a ranged creature the 12-tile spell range
  if that is more, since 2026-10-03: "Running from a creature" below). On the map (since 2026-10-20)
  the goal is a tile the walk rules reach from us, the fewest steps first, not toward the creature
  before straight away; without one, tiles walked before within 60° of straight away, else straight
  away or 45° to either side. Then it carries on
  with the next tree out of the reach of every creature it escaped from this trip, around where it
  is and where it was (an escape in the convert or bank phase repeats that phase). It stops
  instead (`data.action = "abort"`, or `recall` far from home) when the creature keeps pace (see
  "Run until it gives up" below), after `ESCAPES_PER_TRIP` escapes in a trip (3 until 2026-10-07,
  now 8) or a 4th from the same creature (`ESCAPES_PER_MONSTER` 3), during a speech hold, on damage
  when the rule below says so (until 2026-10-03: on any damage), and, as before, at once for a
  hostile player/red/grey/orange in flee range or a non-creature swinging at us.
- **No creature escapes at home (since 2026-10-22, user: "we don't need to check for monsters in
  our own house, we're safe inside"):** in the house (`home.at_home`, within `HOME_R` 6 of the
  landing) a creature in flee range is no threat; only one swinging or casting at us (`swung_at_us`)
  and damage taken (`creature_hit`) still count. Players are unchanged. Live 2026-10-22 a headless
  (0x00443B94) loitering 5–8 tiles south of Outland Dan's house cost two runs: `mining-…-154543-f753`
  crashed with an uncaught `Escape` from the shelf resupply's use pause (`resupply_home`, `mount_home`
  and `pouch_ready` ran outside `guarded`; they run inside it now), and `mining-…-161327-2830`
  walked out of the front door at the start check (`run` read the home only after its first
  `check_guards`; it reads it first now) and then aborted for want of a pickaxe it never collected.
- **Run until it gives up (since 2026-10-07, user: "Dan is still not running far away enough from
  monsters; he's giving up and recalling out too soon. If you run far enough from a monster it
  'rubber bands' back to its spawn point, and you can continue chopping"; `escape`, `escape_leg`,
  `chase_check`):** live 2026-10-07 at witcher_177 (lumber-20261007-215951-2a17, 22:01:16) the
  walk-away from an orc ended 11 tiles out, the runner chopped again 1 tile from there with the orc
  14 tiles off in war mode, it came 3 s later ("followed us after an escape") and Dan recalled home.
  At witcher_188 (lumber-20261007-204506-4edc) the 3rd escape of the trip recalled home the same way.
  Now an escape runs in legs, each to a tile `ESCAPE_RUN` (20) tiles from where the creatures are
  now, and after each leg `chase_check` sorts the creatures we fled (plus any new one in flee range):
  - still in flee range, or a ranged one within its reach: it keeps pace → home ("it kept coming
    after the escape", as before; `monster_stop` runs `RECALL_GAP` away first);
  - still in view and closer than 19 tiles, or closer than at the last check: following but falling
    behind → another leg from where it is now (its zone moves with it), up to `CHASE_LEGS_MAX` (6)
    legs or `CHASE_MAX_MOVES` (200) steps, then home ("still after us after N escape legs");
  - out of view, or 19+ tiles off and not closing in: it gave up (since 2026-11-20 its last chasing tile then
    stops guarding trees in either case; `tree_guards` takes it again from where it is now when in range).
  Every leg after the first runs at least `ESCAPE_LEG_MIN` (8) tiles (since 2026-11-20): one following at half
  our pace stays just inside `ESCAPE_RUN` of the goal, so the legs shrank to 1-3 steps and the 6 legs ran out in
  31 steps before a leashed creature gave up (scenario `leash`, broken since 35e37a9's straight, unjittered walks).
  No goal that far: the nearest as before.
  When all gave up the runner watches `LEASH_LOOK_S` (2 s, still in escape mode: damage there is a
  hit "while walking away") and checks again; one coming back means more legs. Then it chops on at a
  tree out of every zone. Each creature shaken off is a `leash` job event (serial, name, body, how,
  legs, steps, seconds, `from` where it was when we fled, `last_seen`, `us`, which escape from it):
  how far Outlands creatures chase before they snap back is unmeasured, and these events measure it.
  A creature we already ran from back in flee range is a new escape (until 2026-10-07 it sent us home
  at once: "followed us after an escape"), up to `ESCAPES_PER_MONSTER`; then home ("came back after
  3 escapes"). The damage rules below are unchanged. The trip row's `creature` adds `legs` and
  `shaken`. Scenarios `leash` (a creature at half our pace snaps back to its spawn 10 tiles out: one
  escape, shaken off, chop on at the other tree, stored), `skirmish` (one at our heels through a
  second escape: kept coming, home), `gazer_rehit` (a gazer that outranges the leg hits during the
  look: kept coming, home).
- **Run past weak animals on a walk (since 2026-11-01, `run_past`, docs/PLAN.md "Mining runner…"):** mounted and
  walking to a tree or ore stand at least `ESCAPE_RUN` tiles from it, a weak animal in flee range
  (`threats.Params.run_past_names`, e.g. a cougar) that hasn't swung at us is passed, not fled from; log "running
  past …" and a `run_past` job event. A hit still goes through the damage rules; at the tree it is fled from.
- **A creature on another level (since 2026-11-02, `cut_off`, docs/PLAN.md "Mining runner…"):** a melee creature
  16+ z away with no walk on the map to beside us within 24 steps is neither fled from nor zoned; log "… is on another
  level … not fled from". A swing or a hit still counts; ranged creatures are never cut off.
- **Falls (since 2026-11-02, Outlands' fall damage; docs/PLAN.md "Mining runner…"):** a step down more than 20 z costs
  a route 20 steps more, so it takes a way down when there is one; a fall it can't avoid is marked (`Mover.fell`) and
  the hits it costs within 2 s ("fall damage: -N … walking on", a `fall` job event) are no threat.
- **Keep away from creatures in view, run far, run before recalling (since 2026-10-05, user: "never
  move into aggro range of mobs we can see while lumbering"; "a few steps isn't going to break aggro";
  fighting them is for later):**
  - **Aggro zones** (`may_aggro`, `aggro_r`, `tree_guards`, `aggro_zones`): every monster in view
    that isn't a pet or of a passive body/name, idle ones included, has a zone of max(its zone_r,
    `AGGRO_R` 13) tiles [INFERENCE: RunUO monsters perceive within 10]. Trees in a zone wait while
    the creature is around, and walks bend around the zones (Mover danger keys ("seen", serial),
    refreshed every state read; a new or moved one replans). A zone we already stand in doesn't
    steer as a whole: it shrinks to just inside where we stand, so routes don't get any closer
    (Prevalia Gate, live: left out entirely, a walk from the landing passed 2 tiles from a ratman 6
    tiles off; whole, a creature at our heels bent an escape back and forth).
    A new or moved zone replans a walk only when it touches the rest of the route (live witcher_23:
    an air dragon wandering 20 tiles off cost 123 replans in a 2-minute walk to one tree).
  - **Re-think the tree on the way, chop where we are** (`tree_rethink`, `add_local_trees`; user,
    2026-10-05): every `TREE_RECHECK_S` (5 s) on the way to a tree, the map's trees within
    `LOCAL_TREES_R` (15) of us join the candidates, and the walk ends (the tree goes back on the
    list) when a zone now covers it or a clear tree's planned route is `TREE_SWITCH_GAIN` (8) steps
    shorter than the route left (the `RETHINK_PLANS` (3) nearest by straight line are planned); that
    tree is the next stand (`switch_tree`). A tree no route reaches (`no_route_tree`) leaves the
    candidates for the trip (live witcher_98: a tree 5 tiles off up a cliff was "nearer" 13 times in
    2 min by straight line while next_stand, finding no route, sent Dan back to the far trees each
    time). Trees around us also join after every escape and when every candidate waits on a
    creature, but not those within the reach of a creature escaped from this trip (`out_of_reach`;
    since 2026-10-17: harvest_trip skips those, and re-adding them looped at witcher_48 on
    2026-10-16, ~12 000 add-and-skip rounds in 10 min with Dan standing still; scenario
    `unit_local_trees_spin`). With none left the harvest ends `creature_blocked`. A creature that leaves the view keeps its zone at its last
    tile for `RECENT_ZONE_S` (60 s) for choosing trees, and since 2026-10-05 for `ROUTE_ZONE_S`
    (10 s) for routes too when it was `VIEW_EDGE_R` (15) or more tiles off (the view edge moves
    with us: at witcher_253 a giant rat 19 tiles off came into view three tiles west and left it
    three tiles east, and the walk swung between the two until boxed in; one that vanishes nearer
    was removed and leaves no route zone; a new route is also kept for `DANGER_COMMIT_STEPS` (5)
    unless a zone covers the next 2 tiles): its trees come after every
    fully clear one; and a tree dropped because a zone covered it waits `TREE_DROP_COOLDOWN_S`
    (120 s) whatever else is left: with nothing else, the harvest ends (live witcher_267: two norse
    bear riders patrolling in and out of view had Dan pick and drop trees east and west for 2.5 min;
    witcher_48: a fallback to dropped trees alternated two of them twice a second). Farm and grazing
    animals by name (llama, ostards, bison, hind, horse, cow, bull, pig, sheep, goat, rabbit, cat,
    dog, chicken: `threats.Params.passive_names`) get no zone [INFERENCE: RunUO FightMode.Aggressor].
  - **Escapes run `ESCAPE_RUN` (20) tiles** from the creatures fled (`escape_tiles(run_from=)`), to a
    tile also outside every other zone; no such tile: recall home at once. Escape walks are urgent
    (no pauses), and no walk idles or sidesteps while any creature zone is set (`Mover.danger`; live
    2026-10-05, witcher_23: an 8.9 s walk pause with an air dragon closing in, then two breaths, -61
    and -39, killed Dan).
  - **Escape goals are walkable tiles on the map** (`escape_tiles`, since 2026-10-20). Before, the goals were
    straight-line tiles away from the creature, which in rough ground can be rock. Live 2026-10-20 10:35 at
    Desert Outpost (mining, forge_1494_2559) all three were unstandable: no route within the escape bound,
    and `gain_distance` couldn't take a step. A nomadic horse archer 8 tiles north then shot Dan from 100 to
    20 hits through six disturbed recalls, until the user ran him 18 steps west by hand.
    - Now `localmap.steps` (a z-aware BFS, `ESCAPE_SEARCH_R` 40 around us, ~0.06 s) lists the reachable tiles.
      The goals are the ones clear of every zone and `ESCAPE_RUN` off, within the bounded route length
      (`ESCAPE_ROUTE_MIN` / `ESCAPE_DETOUR`). In order: the fewest steps not toward the creature, the fewest
      within 60° of away, the fewest anywhere.
    - Replayed at that spot: (1487,2598) in 15 steps, (1483,2605) in 22, (1486,2598) in 15
      (test_loop_lumber.py `unit_escape_walkable`).
    - **A creature that comes into view by the goal: another goal** (`goal_met`, since 2026-12-27). The goal is
      clear of the creatures in view when it is picked; the walk only replanned round one met on the way and went on to
      the goal beside it (NOTES "Fleeing a troll into three ettins"). Now the leg stops as soon as an aggro zone
      of a creature we aren't fleeing covers its goal, and picks new goals from there, the same leg
      (`ESCAPE_LEG_MOVES` 80 steps in all); the run before a recall (`gain_distance`) does the same
      (test_loop_lumber.py `unit_escape_met`). The leg just ends there when what we fled has left the view.
      Goals are searched round the aggro zones of the creatures in view, and past one only when there is no other.
      Both since the same day, 14:02:52-14:03:00 (forge_299_1722): a mongbat that never moved was out of
      view after 11 steps, yet 8 new goals in 4 s led Dan 56 steps more, 3 tiles past an idle primordial.
  - **A creature we already ran from that comes back into flee range ends the trip** (`check_threats`:
    its serial is in `self.danger`): it hunts us, and another escape only brings it along (the same
    air dragon followed two escapes).
  - **Home by an escape recall: still convert and store** (`home_after_recall`, since 2026-10-05):
    a recall away from a creature or a player that lands home is followed by the room, convert and
    store, then the run stops as before (before, ~1380 logs sat unconverted after a shift of such
    stops). A moved zone asks for a replan only when it touches the next `DANGER_LOOKAHEAD` (8)
    route tiles (witcher_46: wolves moving far ahead swung the walk on every step).
  - **Routes round creatures** (`Mover.danger_cost`, `STICKY_X`, `pathfind.plan(max_steps, tick)`;
    user, 2026-10-05: "I saw paths Dan could take ... that didn't run straight into mobs"): a zone
    tile costs half of `DANGER_COST_X` flat plus half rising with depth, so a route that must cross
    keeps to the rims; after a danger replan the other tiles cost `STICKY_X` (1.25) more, so a
    creature moving a tile doesn't flip the route to its other side and back; tree routes are
    searched only up to the detour bound (`tree_route_max`) and every `pathfind.TICK_EVERY`
    expansions the guard looks for threats (live Norse Settlement: nine 7 s unbounded searches hid a
    norse bear rider's approach; Dan died). Wisps are passive (`passive_names`, user).
  - **Boxed in: recall home, the spot disabled** (`Mover.walk_to`, `boxed_in`; user, 2026-10-05,
    witcher_137: "surrounded on all sides … He needs to recall home and mark this place
    unworkable"): a walk that replans round creature zones `DANGER_STALL_REPLANS` (10) times in a
    row without its route getting shorter aborts "boxed in"; on the way to a tree the runner then
    disables the spot in the store (`lumber_spot_put` status `disabled` with the creatures in the
    reason; `ctl lumber spot set <id> --status active` undoes it), posts an attention `stuck`
    juncture (`data.disabled`, `creatures`) and goes home by `monster_stop`. Before, danger replans
    weren't counted at all: 178 of them in 4.5 min there.
  - **A tree walk going round in circles** (`Mover` `WALK_REVISITS`; live 2026-11-21, witcher_260): the tree is
    passed over for the trip (`no_route`) and counted as a zone drop; chopping goes on at the next stand ("tree X,Y:
    going round in circles (…); passing it over, trying the next stand"). Before, it aborted the trip.
  - **Run and recall until home** (`monster_stop` → `run_and_recall`; user, 2026-10-05: "we're on a
    horse and can outrun any mob in the overworld. If we fail to recall, we should just run away"):
    first run out of reach (`gain_distance`): urgent, up to `RECALL_GAP_MAX_MOVES` (60) steps, until
    each creature after us (hostile within `RECALL_GAP` 14, or swinging/casting at us) is 14 tiles off
    (out of a caster's 12) or out of view; only death interrupts it (mode `gap`). A goal reached with
    them still following: new goals from where they are now (Prevalia Gate, live: the recall came at
    the first goal with ratmen 9 tiles behind and cost 34 hits). Then one cast; failed, run again and
    cast again. With nothing within 14 tiles the cast is `escape.escape`'s own recasting; when that
    gives up, the next try comes `RECALL_RETRY_S` (10 s) later, running whenever something comes after
    us. It never stops in the field: only a recall that lands, death or the overseer's `ctl stop`
    end it. After `RECALL_ALERT_TRIES` (2) failed recalls an urgent `threat` juncture with
    `action: keep_running` asks the overseer to find out why. The trip row's `creature.recall_fails`
    counts them. (Live 2026-10-05: a recall cast under a brackish water's spells lost 44 hits; a
    short walk-away let a hoarfrost catch Dan.)
  - **Other players' houses** (`pathfind.Walkers.get(inside=)`): the doors of a house we aren't
    standing in are locked to the planner, since we can't walk in uninvited (user, 2026-10-05; at
    witcher_149 the escape stopped at such a door and Dan died). A house's doors are door items on
    or next to its footprint (multi.mul pieces carry none).
  Offline: `test_loop_lumber.py` `skirmish` (escape 20 tiles; at our heels: run out of reach, then
  the recall) and `idle_mob` (an idle creature's tree waits); `harness/test_pathfind.py` (locked
  doors).
- **Running from a creature (since 2026-10-03; `creature_hit`, `hit_verdict`,
  `threats.hit_attackers`):** live 2026-10-03 at witcher_291 a gazer (body 22) at 6 tiles got the
  melee-sized escape (flee radius 8 + 2: we stopped 11 tiles from it), and 4 s later it hit us
  from 12 tiles. Since 3316e5b any damage recalled home, so a 2-minute trip (library walk, charge,
  lockout) ended for one creature that walking further away would have shaken off.
  - **Spells on us count as damage (2026-10-03, `threats.spell_on_us`, threats.py "Spells on
    us"):** at witcher_280 (22:17:32) a gazer larva (body 778, war mode, 10 tiles, 'watch' at ETA
    3.6 s) cast at Hackworth; Magic Reflection took it, so no hits were lost, and the runner
    reacted only to its next spell's −14 at 22:17:35.9, 7.75 s after first sight. Now a spell landing
    on us is a hit like a hits drop: a lightning or fixed 0xC0 effect on us with a graphic that isn't
    our own cast's, a heal or a buff, a moving effect at us (its source is the caster), or the
    server's "Magic reflect removed." / "You absorb their spell." / "Spell siphon active.".
    Across the 2026-09-30..10-03 captures every such signal (93) came with an attack: 89 with a
    hits drop within 3 s, the 4 others two spells that cost no hits (this one, an explosion). Sounds aren't
    used (they carry a position, not a target), and the Spell Siphon debuff arrives with its line,
    no earlier. `swung_at_us` collects them (`spelled`; a named caster also counts as swinging at
    us), and `creature_hit` runs as for damage, 0 hits lost: one creature at healthy hits is a run
    (at witcher_280: at 22:17:32.1 instead of the recall at 22:17:35.9). The effect needs a proxy
    restart (world model `effect` event); the server's lines work on the running proxy.
  - **Damage** is a hits drop (Outlands sends no 0x2F at us and no 0x0B; docs/NOTES.md) or a
    spell on us. Who did it is inferred from the creatures in view: those swinging or casting at
    us or adjacent (melee), plus known-ranged ones within their reach; with nothing adjacent, the
    hit came from afar, so every candidate within its reach, at least
    `threats.CREATURE_SPELL_RANGE` = 12 tiles (user decision 2026-10-03: "spell range is 12
    tiles"), counts and the hit is ranged; but when a hostile one is within reach, creatures of
    unknown aggression that aren't known to be ranged aren't blamed (juncture 222: the war-mode
    larva at 10 plus a calm cougar at 8 made "2 creatures attacking" and a recall). Candidates are
    hostile creatures and creatures of unknown aggression; never pets or passive bodies
    (threats.py; a calm creature's reason reads "passive creature (default)"), and never our own
    pets at all (`threats.Params.own_pets`, every character's remembered mount, `mount.own_serials`:
    they aren't threats; live 2026-10-13 Dan's horse resting at the guild-house landing was blamed
    for a spell, five times since 2026-10-09, and had taught body 0xE4 aggressive for every horse;
    `travel_guard.learned_params` now learns nothing from our pets' hits or a passive name's
    sighting). With
    no candidate within its reach, a creature we walked away from this trip that is still in view
    is taken to outrange it (a sole attacker's distance is then learned as its body's reach).
  - **Run** when a single creature could have hit us, no hostile player is in view, hits are at or
    above `--creature-recall-at` (0.6) of max, the hit didn't come within `--creature-rehit-s`
    (10 s) of arriving from the last walk-away, and escapes are left (3 per trip, shared with the
    flee-range escapes; never during a speech hold). The runner posts `threat` with
    `data.action = "escape"` and `data.hit`, walks beyond the attacker's zone (`zone_r`: max(flee
    radius, reach) + 2, so 14 tiles from a ranged one, 10 from a melee one), then chops on at a tree
    outside the zone (around the creature and around where it was, for the rest of the trip).
    The damage so far is acknowledged (`threats.Watch.acknowledge`); only new drops count after.
    A hit while still walking away, at healthy hits, walks on (`walk_on`); **a second hit that
    costs hits on the same walk-away sends us home** (`WALK_HITS_MAX` 2, since 2026-10-05: at
    witcher_58 a brackish water hit -20, -16 on the way and the recall came only at 64/100, home at
    7/100), and so does **a hit from a creature next to us while walking away** (it caught up; at
    witcher_149 a hoarfrost hit -38 at 1 tile, the runner walked on, Dan died 2 s later). A
    map-planned escape route longer than max(12, 2 × its goal's distance) is refused (the next
    goal); none short enough: recall home at once ("no short way out of its reach"; at witcher_149 a
    goal 4 tiles off took a 36-step route east through a door). Walk-memory routes (no map) keep
    to tiles walked before and aren't bounded. Line of sight isn't used: the map
    reader has no LOS test yet, so distance alone takes us out of reach.
  - **No long detours to a tree** (since 2026-10-05, `work_stand`, `Mover.walk_to(max_route=)`): a
    planned route longer than max(30, 3 × the tree's Chebyshev distance) is refused before a step
    and the next stand is tried (the tree isn't marked unreachable). Live at witcher_58 mobiles cut
    the way to a tree 28 tiles from the landing and the planner sent Dan on a 255-step route
    through the wilds, into the fen daemon and brackish water above (`test_mover.py` `test_max_route`).
  - **Home instead** (`monster_stop`: `run_and_recall` with the book unless a recall wouldn't move
    us (`on_home_rune`: at home or on the way-home rune's tile); there, run out
    of reach while anything is after us (`run_clear`), then stop; no log conversion either way; since
    2026-10-05 the guild house's 60-tile `at_home` radius no longer means "stop in place") on: hits
    below the threshold, two or more possible attackers, damage with nothing in view or just out of it
    to blame (next bullet), a
    hostile player in view, damage within 10 s of arriving from a walk-away ("still taking damage …
    after the walk-away"), no escapes left, a speech hold, a creature back for a 4th escape ("came back
    after 3 escapes"; until 2026-10-07 any creature we already ran from back in flee range: "followed
    us after an escape"). "It kept coming" and the conversion rules are unchanged.
  - **Hit from just out of view** (since 2026-10-08, `threats.unseen_attackers`): with no candidate in
    view, a monster that left the view within 30 s (pruned for range or deleted by the server), last
    seen within the view range + 6 tiles, hostile or of unknown aggression, is the attacker at its last
    tile. One such: the normal run (escape from that tile, self-care heals, chop on outside its zone;
    the hit teaches its body the distance as reach); two: home. The `monster_hit` row has `unseen`; its
    `leash` row says "out of view all along" (no leash measured). Live 2026-10-08 (witcher_86, juncture
    536, events 10:55:58–10:56:00): a gargoyle near the trees all run sent a cast animation (0x6E action
    11), the world model pruned it 0.3 s later at the 18-tile view edge, and its Flamestrike (0xC0
    0x3709 on us, sound 0x208) landed 1.1 s after that, then -27; "no creature in view" recalled home
    (try 1 disturbed by the -27). User: a player would move out of the gargoyle's range, heal and
    carry on. Scenario `unseen_caster`; `test_threats.py` `test_unseen_attackers`.
  - **A pacer: recall timed on its shots** (since 2026-10-08, `pacer`, `next_shot_gate`,
    `escape.recall(gate=)`): a ranged creature that keeps its distance as we run. Live (witcher_336,
    events 11:45:11–27, juncture 550): a mounted gloomwood hunter (body 401, first read as a grey
    "player" until its label came 2 s later) shot arrows (0xC0 type 0, 0x0F42) every 2.26–2.29 s from
    9–10 tiles while Dan ran 7 tiles, and from 10 again after each 10–11-step run to RECALL_GAP; both
    recalls, cast ~1 s after an arrow, were disturbed by the next (1.23 s and 1.07 s in); -25 -27 -30
    -28 plus a disease tick, dead 7 s after the first arrow. Recall's cast takes ~2.0 s (power words to
    cursor 2.02 s, 10:56:01), so a cast fits between two arrows only when it starts right after one.
    Every moving effect at us that names its shooter is a shot (`shots`: time, its distance, our tile);
    a creature in view whose last two shots came within 10 s, the later with us 3+ tiles on and it no
    more than 1 tile farther off, is a pacer. `run_and_recall` doesn't run from a pacer: it opens the
    book and presses the moment the pacer's next shot lands (a shot 0.15 s old counts; at most
    min(5 s, 1.5 × its interval), then it casts anyway), every recast too. Scenario `pacer` (an archer
    keeping 10 tiles off, an arrow every 2.26 s, an arrow during the cast disturbs it): the timed cast
    lands at once. With the pacer check off, the same scenario never got home in 300 s.
    - Not in a crowd (since 2026-10-20, `crowd_besides`): with another hostile creature within RECALL_GAP or
      swinging or casting at us, the pacer wait is skipped and the runner runs first. Live 2026-10-20 13:14:49 at
      the Prevalia Cemetary Crypt, standing to cast between one cursed remnant's shots with another 1 tile off
      ended in a disturbed cast, a 5 s wait for a shot that didn't come, and Dan's death.
    - The run before a recall (`gain_distance`) steers away from every hostile creature in view, not only the ones
      after us (the same death: the run from 2 remnants went into 2 more).
  - **Reach** (`threats.creature_reach`): melee 1; ranged 12 for `threats.RANGED_BODIES` (the
    gazer, 22) and for every body that hit us as the only candidate from beyond melee range
    (`travel_guard.learn_hit`, also from the store's `monster_hit` rows at start, so the next run
    knows it). A learned distance only raises a body's reach above 12, never lowers it. A sole
    attacker's body also counts as aggressive from then on. [INFERENCE] The attribution is a
    guess when several creatures are around or the damage had another source (poison, an unseen
    player): such hits then wrongly teach a body as ranged; hits shared between candidates
    teach nothing.
  - **Trees near known-aggressive creatures wait** (`next_stand`/`tree_guards`): a hostile creature
    in view (learned body, war mode, notoriety 6; not pets, not passive bodies, so no walking away
    from sheep or a tamer's pets) makes every tree within its zone ineligible while it is in view,
    so the runner picks one away from it instead of chopping next to it until it attacks. The trees
    stay in the trip's list and come back when it leaves; when every tree left is guarded the
    harvest ends (`creature_blocked`, not `dry`) and the trip goes home.
  - **Roaming creatures boxing the grove out** (since 2026-10-09, user: "Dan is bouncing around too
    much"; `zone_stalled`, `next_stand`). Live at witcher_181 (`lumber-20261009-164104-18ea`,
    16:58:39–17:01:28) roaming ants and a cougar covered ~30 trees in a row while Dan walked 40–150
    steps to each ("a creature's zone covers it now"): no logs for 2 min 50 s, and neither rule above
    fired, since every tree was clear when picked. Now: **no logs for 90 s (`ZONE_STALL_S`) with at
    least 5 trees dropped for a zone (`ZONE_STALL_DROPS`)** ends the harvest like every tree guarded
    (`creature_blocked`: a library hop or home); and next_stand **passes over trees more than 30 tiles
    off (`ZONE_FAR_TREE`) with a creature in view within its zone + 10 tiles (`ZONE_FAR_MARGIN`)** of
    them, unless no other tree is free ("N tree(s) over 30 tiles off by a creature in view passed
    over"). At witcher_181 the stall rule would have ended the harvest about 90 s in. `unit_zone_stall`.
  - **Recorded:** a `monster_hit` job event per damage episode (`body`, `name`, `serial`,
    `distance`, `hits_lost`, `trip`, `spot`, `hits`/`hits_max`, `spells` (spells on us in it),
    `attackers` (count) and `attacker_serials`, `ranged`, `reach`, `aggression`, `escapes`,
    `walking`, `since_run_s`, `unseen`, `action` run/walk_on/recall/stop, or (since 2026-10-08) `gap`
    (hit while running out of reach before a recall) / `recall` (hit while the recall cast, blamed on
    the pacer when it landed), `why`); the `threat` /
    `pk_escape` junctures' and recall/guard-flight events' `attackers` = those swinging or casting
    at us plus the ones the hit was blamed on (until 2026-10-03 the 0x2F swingers only, always []
    on Outlands); the trip row's `creature` = {`escapes`, `hits_lost`,
    `recalled` (a creature sent us home by recall), `why` (what ended the trip, null when none
    did), `runs`, `hits`, `avoided_trees`}; a recall job event's `cause` (`creature` / `player`).
    The dashboard (`jobs.lumber_plan`) shows creature recalls per spot apart from PK escapes
    (older recall rows: `jobs.recall_cause`). lumber_opt reads none of this yet: the hazard is the
    PK model, and a creature's cost already shows in the field rate and overhead of the trips it
    cut short; another change owns the model.
  - **Test:** `test_loop_lumber.py` scenarios `gazer_run` (a gazer casts once from 10 tiles: run
    to beyond 12, chop on at the far tree, store), `gazer_rehit` (it outranges the walk-away and
    hits again: recall home, no conversion), `gazer_reflect` (its first spell lands on Magic
    Reflection, no hits lost: run at that spell, store) and `wary` (a war-mode creature 2 tiles from
    the nearest tree: the farther tree first, the near one once it has gone); `unit_hit_verdict`;
    `unit_capture_*` on the 2026-10-03 packets (the witcher_280 larva, juncture 222, trip 1's
    hatchet, buffs and named players); `harness/test_threats.py` (attribution, acknowledgement,
    spells), `harness/test_travel_guard.py` (learning from `monster_hit`).
- **Recall escape on players (since 2026-10-02, docs/PLAN.md "Red sighting"; `harness/escape.py`):**
  - **Readiness:** the runner starts only with its own runebook or rune tome in the pack whose
    default rune lands at home and that has a charge or a castable Recall (mana plus reagents or a
    spellstone). It reads its books once at the start (`read_books`, `prepare_recall`). Since
    2026-10-04 that book is also the way home of every trip, so it is required at every spot (the
    old `--recall off` is gone).
  - **Trigger:** a red anywhere in view (no ETA test), a hostile player in flee range, a
    non-creature swinging at us, a player named in "… is attacking you!", or a **known PK** anywhere
    in view, whatever his notoriety (since 2026-10-10, user: "Do we flee known PKs on sight? If not we
    should", after the blue gorilkaenjoyer killed Dan at witcher_105; `harness/known_pks.py`,
    `threats.Params.known_pks`, `threats.pk_key`, `LumberLoop.mark_pk`, `ctl pk list|add|rm`):
    - **Who is known:** every player who attacked one of our characters. The runner marks him itself
      when he is named in "… is attacking you!" or swings at us (in the threat check, and in
      `record_death` for a line heard inside the escape: the 10-10 death read "unknown" without it).
      A named attacker out of view is marked too, by name, with his serial when a player of that
      name was seen this run (since 2026-10-14: lxl's line came as the escape recall landed, and he
      was missed). A known PK found by Tracking is fled at any distance (see "Tracking reds").
      Players the user or the overseer names are added with `ctl pk add NAME [--serial S] [--why W]`.
      The 11 attackers on record on 2026-10-10 were backfilled (Bastet … gorilkaenjoyer).
    - **Storage:** `pk` job events (`mark`/`clear`) in the memory store, read at each run start. A
      mark made during a run counts at once.
    - **Matching:** by serial, or by name without the "Lord "/"Lady " title the click label adds (the
      server's line says "Saisho Hakai", the label "Lord Saisho Hakai"). The same normalisation now
      applies to "… is attacking you!" against labels, so titled attackers are matched.
    - **Allies:** a known PK the server shows green (guild or alliance) is not fled from (user
      2026-10-09).
    - **Tests:** scenario `known_pk` (faction_lone's blue at 16 tiles, marked as "Lord Bee Loga", is
      recalled from on sight), `test_threats.py` `test_known_pks`.
    Since 2026-10-06
    (user, after the run-16 death at witcher_66, docs/NOTES.md), out at a pvp spot (`afield`) also:
    - **a player with an Outlands faction tag** (`field_players`, `faction_threat`): the title line
      under its click label, "Elite Mercenary [Cambria]" or a bare "Cambria", in that faction's hue
      (world `runtime.title_tags`: Cambria 50, Andaria 2603, Terran 2127, Prevalia 38). Faction players
      look blue to us (we take no part) until they attack. Of 75 lumber trips, 4 had one in view and
      2 of those ended in an attack; 3 of the 5 players who ever attacked us were tagged. Until
      2026-10-08 any tagged player in view sent us home: 8 recalls from 2026-10-06 to 10-09, each a
      lone blue at 12–18 tiles, none of them attacked. Since 2026-10-09 (user: "we're recalling away
      from blues too much") only when **two or more** tagged players are in view (the witcher_66 death:
      five by a faction waypost), at a **faction zone** (a waypost seen this trip, or the spot's
      stored `faction_zone`), when he is within **12 tiles** (`FACTION_NEAR`, the user's pick: a mounted
      player covers it in ~1.2 s), or when he has come **3 tiles** nearer to where we stand by his own
      moves since first seen (`FACTION_CLOSING`); else he is watched ("watching <name> [<faction>] at N
      tiles (faction tag, alone)", once a trip). Scenario `faction_lone` (16 tiles: watched, the trip
      stores; 3 tiles nearer: "closing in", home).
    - **a player saying a harmful spell's power words within 12 tiles** (`threats.HARMFUL_WORDS`:
      Magic Arrow … Earthquake, the fields, Paralyze; not heals, buffs or travel): a precast held for
      us. On run 16 "In Por Ylem" and "Vas Ort Flam" came 6.6 and 5.2 s before "… is attacking you!".
      Over 75 trips 6 had such words from players and 3 of those were followed by an attack.
    - Not a player of our guild, alliance or faction (`threats.friendly`: notoriety 2, the green the
      server shows guild and alliance members, since 2026-10-09, user: "Guild and alliance members
      should always be green to us and we shouldn't run from them"; or our own guild or faction tag,
      which come from our own click echo). Greens are never `thief` either. The player gets `hostile`, its reason in the threat juncture and `recall` event,
      and a `pk_seen` sighting. A **faction waypost marker** in view ("FACTION WP 17", "… Waypost")
      marks the spot `faction_zone` in its lumber_spots row (a `faction_waypost` job event);
      lumber_opt then assumes at least `FACTION_ZONE_PRIOR` (2.0) hostile sightings per field hour
      there, and `ctl lumber plan` shows the marker. These triggers need the client's click on each
      mobile as it comes into view (the stock client sends one; the title lines are its answer).
      Scenarios `faction`, `precast`.
  - **Action:** the runner recalls at once, with no pause and before any bookkeeping. It
    double-clicks the book and presses the default rune's charge button, else the Recall spell
    (tome: its detail page's Cast Recall), spell after "no charges". Since 2026-10-06 (option E,
    `player_escape`), when one of the players is within spell range (12 tiles) it first cancels any
    target cursor and runs until each is 18 tiles off (`PLAYER_RECALL_GAP`) or out of view, then casts
    once, and runs again after a disturbed cast. Since 2026-10-09 the same when none is that near: one
    standing cast at once, and if it fails, run, then cast, never escape.escape's standing recasts
    (live that day at witcher_193 red "mauna kea" came from 18 tiles and disturbed six standing casts in
    8 s; user: "so we don't stand still getting wailed on"). Since 2026-10-11 the running heads for the
    nearest guarded place reachable on foot, any distance (next item); with none reachable (an island,
    none known, a search that couldn't decide) it runs away and casts on until a recall lands or we die
    (docs/PLAN.md "After the witcher_180 death"; `unit_run_and_recall`).
  - **Running to the guards (since 2026-10-11; user after Dan's 16:44 death at witcher_180: "ideally we'd
    run towards the nearest guard zone no matter how far away it is. Unless we're trapped on an island in
    which case our only choice is to recall"; `guard_route`, `guard_leg`, `harness/guards.py`):** the
    guarded places are the learned guard points and the bank markers on our facet (`guards.flee_goals`,
    no distance cap since FLEE_MAX_DIST 250 is gone; with an attacker within 12 tiles, places nearer to
    him than to us are dropped). The way there is `guards.plan_route`: a weighted A* (heuristic × 3)
    over the map's walkability, answering `reached` (a route), `island` (every tile reachable on foot
    searched, none guarded) or `undecided` (budget spent). Before each trip leaves home
    (`guard_route_ready`, with the wards) the route from the spot's centre is planned within 150 000
    expansions (up to ~7 s, enough to call Nusero Island an island) and cached in the store
    (meta `lumber_guard_routes`, keyed by facet, spot, centre and the set of guarded places); an escape
    within the area's radius + 30 tiles uses it at once, elsewhere it plans from where it stands within
    20 000 expansions (~1 s cold; measured: 33 of 40 random spots reached in 0.04–1.6 s). Without map
    data (the simulator's `--no-map`) the route is the straight line (`unmapped`). The run goes in legs
    of 40 route tiles (`GUARD_LEG_STEPS`), each planned by the Mover like an escape route (twice its
    distance at most), urgent, mode `gap`. A leg ends early once every player we run from is 18 tiles
    off or out of view (`gap_clear`): then the recall cast (a heal spell first at low hits, below); a
    failed cast is followed by a whole leg; while he stays within the gap there is no cast at all. A leg
    with one of them within 12 tiles and nearer its tile than we are, or no short way, is a run away and a
    cast instead. Arriving (the place reached, or the town's 500112 on the way, also during a run away):
    "guards" if a hostile player is within 12 tiles, a `guard_flight` job event (with `route`: status,
    steps, goal, expansions, seconds, source; `casts` on the way) and an urgent `pk_escape`
    (`method: guards`), then the run stops there. The `recall` job event carries the escape's `guards`
    route summary (or `{"status": "none known"}`). Scenarios `guard_run` (270 tiles with a red at our
    heels, no cast, 500112, "guards"), `pk_island` (none to run to: run away and recall), `unit_guard_route`;
    `test_guards.py` `test_plan_route` (a synthetic island) and `test_plan_route_map` (the 16:44 death
    spot reaches Anchor's Rest's bank, 688 steps in 0.3 s; Nusero is an island).
  - **Retries (since 2026-10-03, docs/research/SPELL_INTERRUPTS.md):** it recasts until the
    recall lands, the character dies, the spell can't be cast (heat of battle, no reagents or
    mana, unmarked, blocked) or 20 s after the first press (`escape.ESCAPE_BUDGET_S`); there is
    no cast limit. After a disturbed cast it waits exactly the server's disturb recovery,
    max(0.2, 1 − √(elapsed/2.0)) s + 0.05 s (`escape.disturb_recovery`, fits all 30 live
    retries), so no try is wasted on "not yet recovered"; "not yet recovered" waits 0.25 s,
    "frozen" 0.5 s, and neither counts as a cast. Before, a 3-cast limit with instant retries
    gave up at Nusero (2026-10-03 18:04) after try 2 hit 502644, 4.4 s before Bastet's first
    melee hit; the job event's `tries` now carry `cast_s` (how far each cast got) and `wait_s`.
  - **After landing:** the `threat` juncture (`action: recall`), an urgent `pk_escape` juncture
    and a `recall` job event, then the run stops without converting.
  - **Guard flight without a recall (since 2026-10-02, docs/PLAN.md "Guard flight"; `flee_to_guards`):** at a
    pvp spot with no recall book, and after a tracked red's standing recall failed, the runner runs to the
    guards the same way (`guard_route`, `guard_leg` legs; any distance since 2026-10-11) with no casts; a
    walk at stamina ≤ 1 like the stock client. No guarded place reachable, or a leg that can't go: it stops
    in place with `why: recall failed …` / `no recall book`, as before. While running only death, the hits
    on the way (`flight_hit`) and the 500112 count: no timeout, HP, creature or speech checks.
  - **Live check (TestWorth, Test Shard):** the runner's path with a fake red, 2.11 s from press
    to arrival. `test_escape.py` pins the gump parsing on the captured layouts.
- **Self care: potions at any moment, spells between chops and before a getaway's recall (since 2026-10-06/07; docs/PLAN.md "Healing
  on the run"; `healing.SelfCare`, `healing.care_spell`, `LumberLoop.flee_aid` / `self_care` /
  `care_cast`):** the user's Razor 'PK Getaway' script (Jaseowns) without its moongates: we recall
  instead. It began with the two PK deaths of 2026-10-06 (~100 hits lost in ~4 s while recall casts
  were disturbed, docs/NOTES.md, witcher_66 and witcher_162). On 2026-10-07 Dan took a ranged hit
  to 75/100 at witcher_20 (lumber-20261007-213615-1a70, 21:44:22) and chopped on hurt: the aid only
  ran during getaways, at 25 % missing, and couldn't see his potions in a bag.
  - **Potions, when:** every guard check. In a getaway (`gap`, `escape`) first thing,
    before the `stalled` check, so a paralysis is popped before refused steps end the run. Standing:
    once in `recall_out` before `escape.escape`, and between its tries (`escape.escape(between=...)`,
    with `frozen_hint` when the server said "You cannot cast a spell while frozen."). In `work`
    (walking, at home, between chops) whenever `care_ok`: no speech hold, no chop attempt or
    self-care cast in flight (`_acting`), no hatchet use awaiting its cursor, no target cursor up.
    After a drink there the guard check sleeps until `SelfCare.ready_at()`, so whatever goes next
    (hatchet, book, lift) clears the action delay.
  - **Potions, what, one at a time in order:** (1) paralyzed (self 0x20 flag 0x01, or the frozen
    refusal) and a live trapped pouch: double-click it (its explosion breaks paralysis; ~1 hit);
    (2) poisoned (`world.self.poisoned`) and a cure potion (0x0F07); (3) not poisoned, at least as many
    hits missing as the potion heals (`healing.potion_heal`: a Greater Heal Potion's mean, 35, or 28
    while PvP flagged, buff 95; user 2026-10-11 after the fenasiqareem death, where +1 for 1 missing
    spent the cooldown just before the big hits) and the heal potion clock ready (`PotionClock`, 10 s;
    a refusal "You must wait N second(s) before using another healing potion." makes it ready N s later,
    `SelfCare.observe`, not a fresh 10 s): a heal potion (0x0F0C); (4) 5 or more stamina missing (`REFRESH_STAM_MISSING`,
    the script's `diffstam >= 5`): a refresh potion (0x0F0B); (5) Str below 100 (`STRENGTH_BELOW`)
    without a Strength buff: a strength potion (0x0F09). Items anywhere in the backpack, bags
    included (`healing.in_pack`): drunk by serial with one double-click and no bag opened, as
    Razor's `findtype … backpack` / `potion "heal"` do (Razor CE `Item.FindItemsById(recurse:
    true)`, `PlayerData.UseItem`; ANTICHEAT.md "Exception: potions and the trapped pouch").
  - **Spells between chops** (`self_care` at the start of `attempt()`, when no potion went):
    `care_spell` with Magery ≥ 60 (`SPELL_MIN_MAGERY`, the script's branch) and Recall's 11 mana kept
    for the way home: poisoned → Cure; else from 15 hits missing (`SPELL_HEAL_MIN_MISSING`, the
    script's floor) Heal or Greater Heal by `healing.choose`'s mana break-even (Greater Heal from 25
    missing at Magery 80.2, 31 at 100; the script's own split, Heal from 60 and Greater Heal at
    30–59, reads inverted). `care_cast`: 0xFF sub 4, the cursor answered with ourselves
    (`combat.target_self`), reagents declared spent to the ledger (none with a spellstone); no
    cursor (fizzle, refusal) is let go; "more reagents needed" stops that spell for the run. The
    cast puts the hatchet in the pack; the next hatchet double-click equips it again.
  - **A heal spell before a getaway's recall cast (since 2026-10-11; user after Dan's 16:44 death: hits
    63 → 41 → 24 → 4 with 100 mana unused while 12 recall casts were disturbed, "GHeal takes longer to cast
    than mini-heal (In Mani) so mini-heals are harder to interrupt. Up to you how to choose which to cast";
    `escape_heal`, `healing.escape_spell`):** right before each player-escape recall cast (after a run leg,
    and before the first standing cast), below 60 % of max hits (`ESCAPE_HEAL_BELOW`) with no heal potion
    to drink now (`SelfCare.heal_ready`: none, or its clock running; one that can go is `recall_out`'s
    flee_aid). Pressed (a player we run from within 12 tiles, or a hits drop within 2 s,
    `ESCAPE_HEAL_QUIET_S`): Heal, the 0.5 s cast (wiki Magery: 1st circle 0.50 s, knowledge #11581;
    PvP (6..9) × Magery/100, 5–7 hits at 80.2, #11580). Else (the usual case: the cast comes with the gap
    open, 18 tiles): Greater Heal, 1.25 s (live words-to-effect 1.27 s over 120 casts,
    docs/research/SPELL_INTERRUPTS.md), 32–40 hits, or Heal when it can't be paid. Either keeps Recall's
    11 mana and reagents (`healing.recall_safe_lack`: a second mandrake root for Greater Heal). One
    standing cast (`care_cast(standing=True)`: plain waits, `ESCAPE_HEAL_CURSOR_WAIT_S` 2.0 s for the
    cursor, 0.6 s for the hits), then the recall either way: a disturbed heal answers 500641 at once and
    `escape.escape` waits out the 502644 recovery without counting a cast. Recorded as a `flee_aid` event
    (kind `spell`, standing, mode `gap`, `failure`: null or e.g. `disturbed`). Scenario `escape_heal`,
    `unit_escape_heal`, `test_healing.py` `escape_heals`.
  - **Dispel Field on a wall in the way (since 2026-10-11; user: "PKs will also cast walls as Jimi Hendrix
    did (In Sanct Ylem) which we can dispel with the spell Dispel Field"; `dispel_field`, passed to the
    Mover as `dispel`):** when spell fields cut a walk's route with no way round (agent_link.Mover, docs/NOTES.md),
    the runner casts Dispel Field (5th circle, 14 mana, "An Grav") and answers the cursor with the field item,
    keeping Recall's 11 mana and its black pearl; reagents declared spent; a `dispel` job event (field,
    tile, ok, failure). Paced by hand (user: "that isn't something Razor could script"): a `read` reaction
    (median 0.8 s) before the cast and an `aim` pause (0.95 s) before the target, where the heals' cursor
    goes straight to ourselves as a script's Target Self would; a wall gone during the aim gets its cursor
    cancelled. `unit_dispel_field`.
  - **Spacing:** no two uses within `USE_GAP_S` 0.55 s; a kind used recently is skipped for its
    retry gap (`RETRY_S`: pouch 1.0 s, cure 1.5 s, refresh and strength 3 s) and the next kind may
    go. Before the runebook's double-click `recall_out` sleeps until `SelfCare.ready_at()` (the last
    use + 0.55 s), and `escape.escape` holds the next try's double-click until the time `between`
    returns. [INFERENCE: RunUO PacketHandlers.UseReq refuses an item use within Mobile.ActionDelay
    0.5 s of the last, cliloc 500119]; live, a book double-click 0.3 s after another action was
    ignored (`escape._open`). [INFERENCE: RunUO Spell.OnCasterUsingObject disturbs a cast being
    sequenced], so nothing is double-clicked while our recall is being cast: the aid runs only
    between tries.
  - **Bookkeeping:** each potion and each cast's reagents are declared to the ledger first
    (`("spent", graphic, 1)`, not theft), the pouch to PopWatch (`own_pop`: its hit is ours); one
    log line (`flight aid: …` in a getaway or standing, else `self care: …`) and a deferred
    `flee_aid` job event (kind, why, item, hits, hits_max, stam, stam_max, poisoned, frozen,
    standing, mode, trip, spot; a cast: kind `spell`, spell, hits_after, mana).
  - **Evidence and gaps:** Outlands sends 0x17 type 1 for the player
    (session_20261003_170434 `17000c0020f1270001000105`, then `…0100`). Flag 0x01 = paralyzed is
    [INFERENCE: ClassicUO Flags.Frozen; RunUO Mobile.GetPacketFlags] and was never seen on Dan (all
    1,378 captured self 0x20s carry 0x20). [INFERENCE: pre-AOS poison ticks disturb casting], so
    curing before the cast matters. Not used from the script: moongates (we recall), the overweight
    gold drop (it serves the gate), bandages (no character has Healing). Scenarios `flee_aid`,
    `work_heal` (poisoned at 70, potions in a bag: cure, heal), `work_spell` (poisoned at 50, no
    potions: Cure, Greater Heal, Heal); `test_healing.py` (`flight_aid`, `care_spell`),
    `test_escape.py` (`test_escape_between`).
- **Wards: Magic Reflection and Reactive Armor kept up (since 2026-10-10; user 2026-10-09; `healing.WARDS`,
  `healing.ward_due`, `LumberLoop.ward_ensure` / `ward_cast`):** until now no code cast Magic Reflection.
  The 2026-10-03 casts were the overseer's `ctl act cast` on Hackworth, and PLAN "PK survival" left
  "recasting it at the start of each trip" open. None of Outland Dan's trip rows had shown the buff. The
  user then asked for both wards to be kept up.
  - **Live capture (2026-10-10, Dan in the rental room, `ctl act cast`):** Magic Reflection ("In Jux
    Sanct") gives buff icon 138 and Reactive Armor ("Flam Sanct") gives icon 139. Both landed on the
    first cast with no target cursor and no journal line. Neither has an end on the server's clock, and
    the pair cost 12 mana. Magic Reflection goes when it reflects a spell ("Magic reflect removed.").
    Reactive Armor goes once it has absorbed 25 × Magery/100 physical damage (wiki: 20 at Dan's 80.2;
    Inscription adds more).
  - **When:**
    - Heading out, in `harvest_trip` after `aspect_ensure` and before `go_out`: every ward that is
      down is cast, at home.
    - Between chops, in `self_care` when no potion or heal spell went: one ward per chop. A ward used up
      in the field (Reactive Armor after a creature's hits) comes back at the next quiet chop.
    - Getaways never cast a ward: the recall comes first.
  - **What may go:** `ward_due` picks the first ward that is down (in `WARDS` order) and can be cast
    with Recall's 11 mana kept. A reagent that Recall also uses (mandrake root, for Magic Reflection)
    needs 2 in the pack, unless a spellstone pays. Why a ward can't go is logged when the reason
    changes (`wards (where): not cast: …`).
  - **The cast (`ward_cast`):**
    - Sends 0xFF sub 4 and waits up to `WARD_WAIT_S` 4 s for the buff. Two wards in a row are
      `WARD_RECOVER_S` 1.5 s apart (live 2026-10-10 15:34:35: Reactive Armor sent the moment Magic
      Reflection landed drew "You have not yet recovered from casting a spell.", 502644, which now waits
      the same 1.5 s instead of 60 s). The reagents are declared spent to
      the ledger first. The cast puts the hatchet in the pack; the next chop's double-click equips it
      again.
    - With no buff, the outcome depends on the server's answer:
      - "More reagents" or "You do not have that spell!" (500015/500016) stop that ward for the run.
      - "already in effect" (the clilocs and the 2026-10-03 text "That spell is already currently in
        effect.", meaning our state lost the buff, e.g. after a proxy restart) waits
        `WARD_IN_EFFECT_RETRY_S` 600 s.
      - The server's cooldown, "You must wait another N seconds before you may cast that again."
        (`WARD_COOLDOWN_RE`), waits N + 1 s. Live 2026-10-10 13:59:15 (`lumber-20261010-135304-8929`):
        Magic Reflection had just reflected a rime spirit's spell, and the home cast got "14 seconds"
        back at once. Before this fix the runner read that as "no buff", waited out the full 4 s and
        retried 60 s later, between chops (landed 14:00:33). This also covers the PvP cooldown (60 s
        while flagged, patch 2026-02-25), which gives the same answer [INFERENCE: its wording is
        unseen].
      - Anything else (a fizzle 502632, a disturbed cast, silence) waits `WARD_RETRY_S` 60 s.
    - One log line (`ward (where): … up | not up (why); mana a -> b`) and a deferred `ward` job event
      (spell, where, ok, why, mana, mana_after, mode, trip, spot).
  - **Tests:** scenario `wards` (Magic Reflection meets a 2 s cooldown at home and lands at the first
    chop; Reactive Armor
    used up at the third chop and recast between chops; mana and reagents spent exactly, no
    `theft_suspected`); `work_spell` starts with both wards up; `test_healing.py` `wards`.
- **Blind waits: every wait watches (since 2026-10-03; `LumberLoop.pause` / `wait_for` /
  `drop_cursor`):**
  - **The death that showed it (Hackworth, Terran wilds, 2026-10-03, store events):** the runner
    double-clicked the hatchet at 19:07:54.467 and the cursor came at 54.519. Bastet (red,
    mounted) came into view by 54.696 (the client's on-sight queries; "Now tracking: Bastet (10
    spaces)" 55.731). The runner still answered the chop cursor at 56.611, after a 2.1 s human
    `aim` pause. Only then did it read the state: tome double-click at 57.195, Kal Ort Por at
    57.356, **2.5 s after sight**. "Bastet is attacking you!" came at 56.689, and his first hit
    broke the cast. Cause: `Human.wait` was a plain `time.sleep`, and `Link.wait` (the wait for
    the cursor, the logs, the conversion, the bank box) reads state without the threat checks.
    The runner was blind in every human pause (aim, use, read, between, captcha, find, menu,
    walking pauses) and every result wait. Only `self.state()` (the attempt loop, the Mover's
    per-step guard) ran `check_threats`.
  - **Now:** `Human` spends every pause through `Human.sleep(seconds, kind)` (plain sleep by
    default; the step cadence stays a plain sleep, and the Mover's guard runs after every step).
    The runner passes `pause`, which reads the state and runs `look` (the main tick's ledger +
    `check_threats` with tracking, `escape=False` in a speech hold) every `LOOK_EVERY_S` (0.2 s)
    and once more at the end, right before the action it delays. A threat raises out of the
    pause at once, and the log says `the <kind> pause cut short X s into its Y s`. The result
    waits use `wait_for` (`link.wait` with `look` on every read): the hatchet's cursor, the
    chop's logs, the conversion, the tome in view, the bank box, a deposit. The travel-lockout
    wait, the captcha polls and the speech hold's 1 s polls (threats every 0.2 s now, not 1 s)
    use `pause` too. The exception is the drag pause (`BLIND_PAUSES`): nothing may come between
    a lift and its drop. The start-of-run tracking pass runs under `guarded`, since its pauses
    can now raise a creature escape.
  - **A cursor up when a threat fires:** `recall_out`, `flee_to_guards` and `post_threat`
    (escape walks and stops) first cancel any target cursor that is up (the chop's, the log
    target's, any other) with the client's Esc: `0x6C` cancel echoing the cursor, as
    `loop_hunt.cancel` does. The proxy then clears the client's copy (`target_cancel_client`).
    So the book's double-click never goes out under our own cursor, and no chop target is
    answered after the threat. If the hatchet was double-clicked but its cursor hasn't come
    yet, the runner waits up to `TOOL_CURSOR_WAIT_S` (0.5 s) for it and then cancels it.
  - **Measured:** the `recall` job event carries `react_s`: first sight → the escape's first
    packet (the book's double-click). First sight is the proxy's packet time (`seen_t`) of the
    threat (or of a swinger) on the first state read that showed it, or the first swing at us.
    It is null for a tracking hit beyond the view. The event also carries `cursor_cancelled`.
    Simulated (`test_loop_lumber.py red_aim`: a red 0.3 s after the chop's cursor, inside a
    0.96 s aim pause, `--human normal`; 3 runs): from the red's 0x20, the cancel went out
    0.001–0.20 s later and the runebook double-click 1 ms after the cancel, depending on where in
    the 0.2 s read cycle the red lands. `react_s` matched (0.0–0.2). The old runner answered the
    chop cursor and double-clicked the book 0.91 s after sight, and the scenario fails against it.
- **Tracking reds (since 2026-10-03, user order: "while lumbering, always be tracking reds";
  `harness/tracking.py`, shared with `ctl act track`):**
  - **Measured first (live store read-only, 2026-10-03 ~16:30: 940 k events, 57 sessions
    09-28 → 10-03, buff 173 add/remove, the hunt's System lines, quest arrows, deaths, travel):**
    - Hunting murderers ran 39 min (session 20261002_153718, 17:33 → session end) and 82 min
      (20261002_183845, 18:40 → 20:01, Terran/Corpse Creek, the Bastet death inside it), both
      started by `ctl act track reds`. Nothing has hunted since 2026-10-03: every session that day
      logged in with the buff removed and no Begin, so today's Witcher runs had no tracking.
    - **What ends Hunting: only Stop and relog.** At every login (4 sessions) the server sends buff
      173 three times and then removes it (`0xFF` sub 9), with no "You stop hunting." line. The
      mode survives the relog: the first mode click after it answered "criminal players", the one
      after murderer players. **Not** ending it: a runebook recall (17:47:44, into Terran: the buff
      is re-sent, nothing removed), a second teleport-like re-send 20 s later, death and
      resurrection (19:43:29 / 19:45:07: the buff re-sent at both, never removed), Lumberjacking
      (154 and 470 attempts while hunting), time (82 min unbroken). Moongates and Camping weren't
      seen while hunting. "You must wait a few moments to use another skill." (500118) occurs once
      in the whole store, after a category click, never from chopping.
    - **Hits:** 17 arrows, all on Shelter on 2026-10-01 (passive/innocent hunts): players 3–9
      spaces, creatures 5–20 (the llama 20, out of view). A target in range is re-hit every
      5.0–5.8 s; the llama 43 s and 9 min apart.
    - **No murderer hit was ever recorded.** 121 min of murderer hunts off Shelter gave no "Now
      tracking" line and no arrow, though a red stood in view during one: Bastet (notoriety 6, 18
      tiles, Corpse Creek, 11 s before he killed us). The store has 10 `pk_seen` (2 reds, 8 greys);
      the other red, Lord Rasta Brazil (2026-10-03 15:34), came while nothing hunted. Why the
      Bastet hunt found nothing is open [INFERENCE: Tracking 60's chance or range, or the lawless
      region]. So the escape below is untested against a live red hit, and in-view sighting stays
      the main trigger.
  - **Keep it on:** the runner hunts murderer players the whole run: at the start (before the
    first walk or recall), after the travel out and home, and before each chop whenever the
    hunt is off or on another mode. On/off comes from "You begin/stop hunting." (our serial) and
    buff 173 add/remove on self (a relog drops only the buff); the mode from the System's "You
    will now hunt …". The clicks are `ctl act track reds`'s (`tracking.hunt`): UseSkill 38 only
    without the open gump, the mode arrows the short way, Begin, at the human's pace. At most one
    try per `--track-retry-s` (30); a 500118 waits for the next try. With Tracking 0 in the skill
    list, or a gump that never opens, the runner logs "tracking unavailable" once, records it and
    lumbers on. `--track off` disables all of it.
  - **React to hits:** a hit while hunting murderer players (the world model keeps the mode at
    hit time) is a red, possibly out of view. Its distance is Chebyshev from us to the arrow's x/y
    (the "(N spaces to target)" line when there's no arrow). Within `--track-react-range` (100
    since 2026-10-14, user, after Thugnificent was tracked at 97 tiles, logged only, and killed Dan
    45 s later; of 75 hits beyond 80 on record, 10 had the red in view within 2 min, 7 of those from
    81-99 tiles. 80 from 2026-10-03, after Bastet's third kill: tracked at 55 tiles at 19:07:50,
    logged only with the old 40, striking 5.5 s later mounted; 60 for one day, 2026-10-08/09, until
    red "mauna kea", tracked at 68 tiles and logged only, killed Dan 10 s later), or at any distance
    for a known PK (why `tracking: known PK <name> N spaces`; scenario `track_known_pk`), at a pvp
    spot while out at it (after the travel
    out, until home), it is the red escape above: `recall_out` with why `tracking: <name> N spaces`,
    the guard flight if that fails, then stop. Each new hit is checked, so a red first found far
    that comes within range triggers then. A red already recalled from never triggers again in the
    run, and hits from before the runner started (an arrow left up) are ignored.
  - **Sightings:** every red the hunt finds is a `pk_seen` job event with `source: tracking`,
    `serial`, `name`, arrow `x`/`y`/`z`, `distance`, `spaces`, `mode`, `in_range`, `react`,
    `react_range` and `counted`: once when first found and once more when it first comes within
    range. In-view sightings now carry `source: view` and `counted` too. **Hazard: only counted
    sightings feed `lumber_opt`** (`store_inputs`): within the react range, and once per serial per
    run across view and tracking. Farther hits weigh 0, not a lower weight: at high skill the hunt
    finds reds sitting in their houses far away, and any weight would keep charging a spot near a
    red's house for every trip forever, while the house is no danger beyond the range. A red that
    walks into range does count. The Jobs page still counts every `pk_seen`.
  - **Recorded:** a `tracking` job event per try (`where`, `ok`, `clicks`, `error`, `skill`,
    `trip`; `unavailable` when there is no skill) and the trip row's `tracking`: `on_s`, `off_s`,
    `on_frac` (time hunting murderers / trip time), `hits`, `murderer_hits`, `attempts`
    (+ `unavailable`).
  - **Test:** `test_loop_lumber.py` "tracking reds": the library trip against the captured gump,
    buff and arrow packets. Hunting starts before the tome; the recall out stops it (simulated,
    since live recalls don't) and it comes back with one Begin; a red 60 tiles off mid-chop is
    logged only, then at 30 tiles the runner recalls home. There are no other tracking clicks.
- **Carried wood is boards (since 2026-10-01):** an abort during the harvest converts the log
  stacks in the pack before the runner exits, unless stopping at once is safer: a player/red threat,
  a non-creature attacker, a creature stop (below), death, a captcha that wasn't solved (a server
  restriction), a closed agent gate (kill, budget), an open `gm_suspected` juncture or a speech
  hold. The conversion ignores the timeout, HP and creature checks; a player or death still
  interrupts it. A process kill converts nothing.
- **A creature stop recalls home first (since 2026-10-03):** damage the run rule above doesn't
  cover (since 2026-10-03; before, any damage), a creature that kept
  coming after the walk-away escape, too many escapes, or a creature during a speech hold ends the
  run without converting (`monster_stop`), and when the runner is away from home (`home.at_home`:
  not within 6 tiles of the home landing; until 2026-10-21 the room or 60 tiles) with its book ready, it recalls home first (`recall_out`, the same retries) and
  posts an urgent `threat` juncture "Recalled away from …" (a player escape posts `pk_escape`).
  Live 2026-10-03 at witcher_291 the old path converted logs for 12 s under attack (85 → 40 hits)
  and then exited in the field; the overseer's own recall landed at 15/100. The logs stay logs in
  the pack. Test: `test_loop_lumber.py` scenario `library_chased`.
- **An abort away from home tries its recall home 3 times (since 2026-11-27):** `home_on_abort` retries a failed
  recall `ABORT_RECALL_WAIT_S` (10 s) later, `ABORT_RECALL_TRIES` (3) in all, logging "recall home after the abort:
  …; again in 10 s (1/3)", before the run exits where it stands. Live 2026-11-27 23:20 (lumber-20261127-231800-2aed)
  a 36 s server freeze outlasted the book's gump wait and Dan was left at witcher_206. A server hitch (the proxy's
  `movement.server_quiet_s`) also no longer counts as rejected walks nor uses up a wait (docs/NOTES.md "A 36 s server
  freeze read as a stalled walk"). Test: `unit_home_on_abort`.
- **Break due (since 2026-10-01):** when the state port's `gate.break_due_at` is set (agent gate
  `break_due`, docs/OVERSEER.md), the runner stops harvesting at the next attempt, recalls home to
  the house, converts, stores, logs `break due: boards stored after trip N`, marks the episode row `break_due`
  and exits 0, so the overseer can `ctl break` there. Logs and boards weigh ~0.025 stone each
  (knowledge #88), so there is no weight trigger.
  **Break soon (since 2026-11-20):** before each trip at home the runner reads the gate's `next_break_in_s`;
  under `--break-soon-min` (15) it makes no trip ("break due in N min: too soon for trip 1; stopping for the break
  first (ctl break), then run again"), exit 0, intent `break_due`. A run started 11.5 min before the break had
  turned back 1 min into the harvest with 8 boards for two charges (docs/NOTES.md "A run started just before a
  break"). Test: `break_soon`.

  Until 2026-10-01 the trip ended in the rental room instead: say `room` to the innkeeper,
  press Enter, store in the secure container, and exit by the door at the start of the next
  trip. The live runs below used that version.
- **A hatchet in the pack (since 2026-11-20):** every cast (the recall, the wards) puts the hatchet in the pack, and
  its double-click then only equips it (0x1D + 0x2E, no cursor). `use_hatchet` and `convert.use_tool` double-click
  it again once it is in hand ("the hatchet went from the pack to the hand without a cursor; using it again")
  instead of losing a 4 s cursor wait (docs/NOTES.md "The hatchet's double-click from the pack brings no cursor").
- **Stop requested (since 2026-10-07; `ctl stop --after-trip`, docs/OVERSEER.md §2):** the graceful
  stop, the same wind-down as a due break (`LumberLoop.ending`). Earlier the same evening, a plain
  `ctl stop` on an end-the-day order killed a run that was already home: it had converted 561 logs
  and was about to store them, and the boards stayed in the trapped pouch. Now `ctl` writes the
  meta key `task_finish:<task_id>`; the runner, which gets its id as `UO_TASK_ID` from
  `task_wrap`, reads it every 2 s (`FINISH_CHECK_S`, in `check_gate`) and: out at the grove,
  stops harvesting, goes home, converts, stores; already home, finishes the convert and store;
  starts no other trip and no library hop; logs `stop requested: boards stored after trip N`, marks
  the episode row `stop_requested` (stand rows `end: "stop"`) and exits 0 (`task_done`). The
  wrapper clears the key when the task ends. Scenario `stop_after_trip` (asked mid-harvest: home,
  5 carried + 3 new logs stored as 8 boards, exit 0, no trip 2); `test_ctl.py` (refused for a
  non-lumber task; a lumber stub ends itself on the request: `task_done`, key cleared).
- **Harvest attempt (Smart Harvest since 2026-10-04; docs/PLAN.md "Smart Harvest for lumber"):**
  - dclick the hatchet, wait for the cursor, pause for "aim" time, answer the cursor with ourselves
    (`self_target` = `combat.target_self`, what `ctl act target self` sends: our serial,
    movement's x/y/z, our body), wait for the outcome. The server picks the tree. Byte-equal to the
    stock client's self-targets in capture `20261001_214649` (`test_loop_lumber.py
    unit_capture_smart_harvest`). Until 2026-10-04 it sent `target_xyz` at one tree's (x, y, z,
    static graphic).
  - Outcomes: success text (gain measured from the backpack count), fail 500495, nothing nearby
    ("You do not see any harvestable resources nearby." / "You cannot produce any wood from that."
    over us: end the stay, mark the trees within `SMART_RANGE` of the stand `nothing_near`, next
    stand), no harvest here ("Harvesting is not allowed in this area.", lumber.json
    `no_harvest_texts`, since 2026-10-13: end the stay, rule the trees within `SMART_RANGE` out for
    good, `no_harvest` in harvest memory, which sets `not_tree`; next stand; live witcher_26 refused
    one stand 3 tiles from one that gave 894 logs), not enough wood 500488/500493 (end the stay, no
    marks), lockout text (wait the stated seconds), or none (≤ 3 in a row, then abort). The
    not-a-tree outcome (500489) went with per-tree targeting.
  - A server-reported travel lockout (after a moongate, say) is waited out.
  - Every stand is a `stand` job event: the stand tile, the trees within 6 tiles (offset, distance,
    graphic), attempts, successes, logs, the direction the server turned us per chop (`faced`), how
    the stay ended, its seconds. That's the data for measuring the reach and which tree it picks.
- **Captcha:**
  - The trigger is the gump with lumber.json's id plus text entry 2 and button 594. Decoys never
    match.
  - The runner beeps (`winsound`, every 30 s) and waits up to 10 min for the human to answer in
    the client and for "Captcha successful.". Then it resumes the same attempt.
  - Apart from the captcha answer in mode `auto`, the runner sends no gump reply.
- **Walking (since 2026-09-29, after live attempt 1):** `Mover` plans in 3D on the real map
  (`harness/pathfind.py`, the client's walkability rules) whenever the facet has geometry. In the
  rental room (blank facet 3) it falls back to walk memory.
- **Spot (since 2026-10-02, §6):** `--spot ID` (required) picks a spot from
  `harness/data/lumber_spots.json` plus the store's `lumber_spots` rows
  (`lumber_opt.load_spots`); a disabled or unknown spot aborts at once. Its area, seed
  trees and `pvp` flag are merged over `loops/lumber.json`, which keeps the demonstration's texts,
  captcha shape and conversion. `pvp: false` skips the tracking escape and the guard flight without a recall; the
  way home (our book) is required everywhere. The per-venue `loops/lumber_*.json` files are gone.
- **Trees:** candidates are the spot's seed trees plus every tree static in its area, all of them
  by default (`--max-trees 0`; it was 8 per trip, which capped a trip at ~180 logs). Trees out of
  wood (depleted before 2026-10-04, or `nothing_near` since) within `--regrow-min` are skipped: 45
  min by default, and `ctl lumber plan` passes the estimate from harvest memory (65 min on
  2026-10-02; the old default of 20 sent the runner to trees that were still empty). **Since Smart
  Harvest the list chooses where to stand, not what to target** (`next_stand`): among the 6
  nearest by straight line, the planned walk (to within 1 of the tree, or its seed `stand`) with
  the least cost per candidate tree within `SMART_RANGE` of where it ends, ×1.0–1.15 noise. The
  runner stays there until the server says nothing nearby has wood, the quota is met, a break is
  due or `--max-attempts-per-stand` (60); `unstick` repositions or clears the Stationary Penalty
  before every chop, so long stays are covered. Planned walks from where the character stands
  (since 2026-10-02): before, the list was walked in its start-order, and in the Terran pass (live
  2026-10-02) that sent the runner 80–90 steps round a ridge between trees on both sides of the
  road while trees 3–6 steps away waited. On those 16 trees the old order walked 673 steps, the
  new choice 148 (throwaway replay on the real map). A tree without a route is skipped for the
  regrowth window. **O'hii trees (0x0C9E) are never candidates (since 2026-10-03):**
  `uomap.find_trees` skips `UoMap.UNCHOPPABLE_TREES`, because all 9 tried answered 500489 (harvest
  memory: 9/9 not_tree, 0 successes) and the 10-03 captcha came on a chop of one (1524,3039);
  docs/NOTES.md, traffic audit of the 2026-10-02/03 captures.
- **Hatchet choice (since 2026-10-02):** `--hatchet copper` (or `copper+exceptional`) uses only a
  hatchet of that material (by hue, `harness/data/hatchets.json`) and quality (by its clicked
  name); none such aborts the start. Without it: the best material, worn first, else the shallowest.
- **Recall travel (since 2026-10-03; since 2026-10-04 for every spot, §12.5):** out, the landing's
  library row is reached by walking to the tome that holds it (within its 2-tile use range; we wait
  until the world model has the tome, since it re-enters view only when we're near), then
  `escape.escape(tome, rune=name)`: a shared charge, else our spell, up to 2 casts; an own-book row
  recalls where we stand, by the rune's index in the book (`entry`: two runes may share a name). A
  landing more than LANDING_SLACK (3) tiles from the chosen rune's tile is wrong: the runner recalls
  home, aborts, and remembers the rune as a bad landing (memory meta `lumber_bad_landings`, by facet
  and tile, since 2026-10-05: DTF "Jonny's House" (1817,1865) put Dan at (1809,1871)); plans and runs
  pass it over (`lumber_opt.landing_for(bad=)`). Own-runebook runes count only on the map their name hue says (81 = facet 0);
  tome runes carry no facet and count as facet 0. Home is a recall on the own book's rune that lands
  at home: its default when that one does, else `homes.json` `rune` by name (skipped when at home
  already; a rune that shows no tile doesn't count as the way home), then the walk to the landing
  tile (since 2026-10-21; then the room before). Both legs are `travel` job events (`leg` out/home, the recall
  result, `landing` on the out leg). A recall that can't be made aborts the trip. The offline proof
  is `test_loop_lumber.py` scenarios `library` (the library row, two trips) and the main run (the own
  book's row), with the captured tome and runebook layouts. Once the recall out lands the trip is
  out (`afield`): an escape right at the landing harvests on and never travels again (live
  2026-10-05 Wintertop, a death: it used to walk for the home library from the field; scenario
  `landing_escape`). A book still recharging from a use moments before ("This book needs time to
  recharge.", 502406) gets the Recall spell answered with the book itself (its default rune, no
  gump; live 2026-10-05), else a look again after 1 s (docs/NOTES.md "a death at Wintertop").
- **Routes around monsters (since 2026-10-03, `harness/travel_guard.py`):** creatures escaped from
  this trip become Mover danger zones (routes bend around them), every escape is a `monster_seen`
  job event, bodies seen hostile (or that hit us alone, `monster_hit`) count as aggressive from
  then on, and tiles around sightings of the last 30 days cost more to walk through.
- **Episode row for every trip (since 2026-10-02):** written in a `finally`, so a trip that aborts
  (threat, escape that kept coming, unknown outcomes, no trees) still leaves `outcome: aborted` and
  `why`, with the phases it got through. Leaving those out flattered exactly the spots where trips
  get cut short: of the 2026-10-02 Terran and Corpse Creek runs only the trips that banked were
  recorded. A process kill (`ctl stop` terminates the task) still writes nothing. Fields: §6
  "Evidence".
- **Chop outcomes:** success is the ordinary text or any coloured wood ("You chop some dullwood
  logs and put them in your backpack.", `COLORED_CHOP`, since 2026-10-02). Before, dullwood counted
  as an unknown outcome, and the unknown counter never reset, so four dullwood chops spread over a
  30-min Terran trip aborted it. The abort now needs more than 3 unknowns **in a row**.
- **A trip ends when its candidate trees run out**, whatever `--logs-per-trip` says, and the end
  of a trip is home, convert, store; the row is marked `dry`, and the planner keeps the spot out until its
  trees regrow. A 12-radius area (33 trees) ran dry in 11 min (Terran, 2026-10-02). The list is
  fixed at the trip's start (trees out of wood come back after `--regrow-min`).
- **Doors** (tiledata Door flag, or classic door art 0x0675–0x06F4: the demo's inn doors
  0x06A5/0x06AD/0x06ED/0x06EF and the room door 0x06E5): opened ahead, like the client's auto-open.
  When a step or turn leaves the character facing a door on the next tile, the Mover sends the
  stock `12 0005 58 00` (the client's Auto Open Doors must be off: re-anchored every step, it would
  send a second request and shut the door again). A step a door still denies gets one more request
  after a reaction time. Routes never cut diagonally past a door. Plain walls never trigger a
  request.
- **Guards:** overall timeout, HP loss, movement stall, the agent gate (pause/break → wait;
  kill/budget → abort; break_due → finish the trip at home, above), threats (escape or stop,
  above), and the staff hold (since 2026-12-27 a staff mark / known staff name / GM body in view, OR a
  speech-detected AFK check / spin request / known staff speaker: send nothing until the overseer acks
  the `speech_nearby` juncture, or 15 s without a word from a silent sighting: home, end the run; the
  pause doesn't count against the timeout). An
  all-clear given while `gm_suspected` is still open (the user's to ack) ends the trip at home instead
  of resuming (`staff_wait`, since 2026-11-19): "all-clear after N s with gm_suspected [id] still open:
  ending the trip at home…", "possible staff open: stopping the harvest at N logs…", then "possible staff
  open: boards stored after trip N; the run ends here, at home, until the user acks gm_suspected"; the
  trip row and the stand carry `staff_wait` / `end: staff`. A run started with one open makes no trip
  ("possible staff open: no trip 1").
- **Human texture (user request 2026-09-29; `harness/humanize.py`, used by every runner via
  `Mover` and `Human`):**
  - Seeded `Human` profiles: `normal` (default) and `off` (deterministic tests).
  - Reaction delays are lognormal per action kind, not uniform. Measured medians and p90s: aim
    0.95 s (p90 1.55), menu 1.3 s (p90 2.15), between attempts 2.2 s (p90 3.6).
  - A 12 %/h fatigue drift lengthens delays over a session.
  - Steps at exactly the stock client's held-key cadence: 200 ms (run) / 400 ms (walk) after the
    previous send, half mounted (`Human.step_gap`), the proxy's floor. The 3–15 ms jitter was removed
    on 2026-11-02 (user: the client takes exactly 100 ms a mounted step). Until 2026-09-30 steps were
    lognormal around 0.30 s after each confirm (~0.40 s on the wire, none at 200–220 ms), which a held
    key never produces (ANTICHEAT.md §10 A8).
  - Routes:
    - the shortest route with the fewest corners: a change of direction costs one step more
      (`agent_link.TURN_COST`; the server takes a move slot to turn; Dan's PK flight on 2026-11-02 had
      50 corners in 272 moves), judged against the direction each tile is reached by. It replaced
      `nav.straighten` (regrouping zig-zags after planning, blind to danger zones). The per-plan route
      noise (×1–1.45 per 6×6 cell) was removed the same day (user: "Humans actually don't sawtooth like
      that when we don't need to")
    - routes always run, like the client's Always Run (until 2026-10-01, 7 % were walked)
    - per-step micro-pauses (0.025 %) and rare 3–9 s look-around pauses (0.004 %); 100× fewer since 2026-11-02 (user:
      "the goto walk has soooo many pauses"; they were 2.5 % and 0.4 %)
    - 0.012 % chance per step of a sidestep onto a known-walkable tile, then a replan (1.2 % until 2026-11-02)
    - doors are opened like the client's auto-open: right after the turn or step that faces a
      door on the next tile, before stepping into it; routes never cut diagonally past a door
    - every step is re-checked against the objects the world model has right then (an object
      that arrived after the plan triggers a replan, not a step into it)
    - the first version also missed turns on purpose and ran into a known obstacle (a server
      deny). Removed 2026-09-30: the stock client never sends a step its own map check refuses
      (ANTICHEAT.md §8.14, §10 A5)
  - Hands:
    - 2.5 % of tool uses outside the harvest cycle hesitate: the cursor is cancelled with the
      stock Esc packet and the hatchet used again
    - **the harvest cycle runs at a Razor script's pace (user decision 2026-10-04: every
      harvester on the shard runs a script; ANTICHEAT.md §8.14):** the hatchet ~0.2 s after the
      last chop's reply, the cursor answered with ourselves ~0.1 s after it comes (humanize
      `SCRIPT_MEDIAN`, jitter σ 0.2, no fatigue), no hesitation, no pause and no idle fidget
      between chops (the fidgets were removed with it). The last chop's logs go into the trapped
      pouch while the server works on the next one (~4.2 s live), not between chops. Before: a
      chop cycle of 9.4 s median against the server's 4.2 s (session 20261004_220218, 62 cycles)
  - Randomness (tree order, waits) comes from the same seeded RNG.
  - Everything added is stock-client traffic or waiting; the agent only ever gets slower or
    less direct.
  - Per-session counters appear in each episode row (`human_session`).
  - `test_loop_lumber.py` now runs the `normal` profile (seed 11, delays ×0.25) and still
    passes every check. In that run: 1 sidestep, 4 fidgets, 3 pauses. Hesitation wasn't drawn;
    the code path is simple and uses the decompile-grounded `actions.target_cancel`.
    `test_errand.py` uses `--human off`. A throwaway run that forced `hesitate_p` = 0.5 still
    completed both trips, with 15 hesitations. `harness/test_mover.py` checks on a fake grid
    that a known wall at a turn gets no step into it, and that a closed door gets exactly one
    open-door request, sent from the tile before it while facing it, with no deny at the door.
- **Data:** the harness memory store (docs/MEMORY.md):
  - `harvest_nodes` and `harvest_attempts`: since Smart Harvest (2026-10-04) attempts and yield
    per stand tile, and per tree `nothing_near` marks and unreachable; before, per tree
    attempts/successes/yield/depleted/unreachable/not-a-tree; every attempt
  - `job_events` kind `stand`: one per stand (above)
  - `episodes` (loop `lumber`): one row per trip with phase durations, steps, blocks, doors,
    captchas and human wait, attempts, successes, logs, stored, escapes, break_due

Offline proof, `test_loop_lumber.py` (since 2026-10-04 with the home): the real proxy plus a
simulated server with the demo's packet shapes and texts and the live rental room menus
(`harness/testdata/room_gumps.json`, the steward's captured context menu), a test homes file
(`--homes`) and libraries file, and a "human" that answers the captcha through the client
connection. The main run starts in the room and runs 2 trips; it checks:
- out of the room by its door each trip, back in by the steward (Room, Visit Other Rooms, Logan
  Wolf's row), never End Rental Contract or Expand; the run ends in the room
- out by our runebook's rune nearest the grove, home on foot (within 60 tiles of the landing) through
  the town door and its moongate prompts (closed with button 0); the steward found by one click
- one real captcha auto-solved, one answered only by the human; the decoys never answered
- the only agent gump replies are the auto-solved captcha, the gate prompts, the runebook (read once,
  one recall a trip) and the room menus
- every log not stolen ends up as boards in the chest, with each trip's spent trapped pouch
- the dry tree is tried once per trip after the travel lockout (since Smart Harvest, 2026-10-04: every chop cursor is
  answered with ourselves, byte-checked against the stock client's form; the simulated server
  chops the nearest tree with wood within 2 tiles, else says "nothing nearby", once at the dry
  tree's stand per trip and once when the good tree runs out; the runner moves on each time,
  records attempts on the stand tile, marks both trees `nothing_near` and writes one `stand`
  event per stand. `unit_capture_smart_harvest` pins the cursor answer to capture
  `20261001_214649`)
- open-door requests only happen when a door blocks the move (none at plain walls)
- no speech at all
- two episode rows: outcome `stored`, phases `harvest`, `to_room`, `convert`, `store`

Since 2026-10-01 the same file runs more simulated sessions, each behind its own proxy, and
a unit check of `hatchet()` (the best material, worn first among equals, then the shallowest bag;
never the bank box). The
simulated steward, tome and town door come into view within 18 tiles and leave it beyond 24, since
the world model prunes them out of view (and on every facet change).
- **skirmish:** the hatchet is in a bag in the backpack (backpack, then bag, opened before the
  first use). A war-mode great hart 4 tiles from the tree trades 0x2F swings with a player and is
  no threat (a passive body in war mode, threats.py). A creature then swings at the agent: `escape` juncture, a walk beyond its flee
  radius, harvesting resumes at the far tree out of its reach. There the creature comes back and
  follows step for step: a second `escape`, then `abort` ("it kept coming"), and the 6 carried
  logs stay logs: a creature still coming stops at once (since 2026-10-03; code 1).
- **break:** a pre-written agent gate file makes the break due after 10 s of agent activity; the
  harvest stops early, the 5 carried and the new logs are converted and stored in the room, `break
  due: boards stored`, exit 0 in the room, one episode row with `break_due`.
- **gazer_run / gazer_rehit / wary** (since 2026-10-03, "Running from a creature" above): a gazer
  that casts from 10 tiles once (run beyond 12, chop on at the far tree, store, exit 0), the same
  gazer outranging the walk-away (hit again within 10 s of arriving: recall home, no conversion,
  exit 1), and a war-mode creature by the nearest tree (the farther tree first, no escape).
  `python test_loop_lumber.py gazer_run wary` runs named scenarios alone.
- **gazer_reflect** (since 2026-10-03, "Spells on us count as damage" above): the gazer's first
  spell lands on Magic Reflection ("Magic reflect removed." + 0xC0 0x37B9, no 0xA1): a
  `monster_hit` with `spells` and 0 hits lost, a run at that spell, the `threat` juncture's
  `attackers` naming the gazer, the trip stores. `unit_capture_*` replay the captured packets of
  2026-10-03 through the world model (no simulator).

**Live proof, run by the user or the agent while the user is at the client:**
`python harness/loop_lumber.py --trips 1`. Only two trees are known (§12.1). A depleted tree is
skipped for 20 min, so a trip may end with fewer logs; the loop still completes.

**Live attempt 1 (2026-09-29 21:23, user at the client): aborted during the walk out; map data is required.**
- Worked:
  - The runner started inside the room and walked to the door.
  - It dclicked the door, checked the menu (rented) and pressed Exit → "You exit the rental
    room."
- Failed:
  - The exit put TestWorth in a random inn room **upstairs**: (1938, 2584, **z 20**). The
    demo's exit was (1932, 2589, z 20), also upstairs.
  - Walk memory is 2D and knows the ground floor at those x,y, so A* kept routing through
    upstairs walls.
  - 21 blocked moves (2 door openings among them), then `ABORTED: too many blocked moves`.
    TestWorth was left at (1937, 2583, 20).
  - The 40 blocked moves it learned upstairs would poison ground-floor routes, so that
    walkmem.json change was reverted.
- **User directive:** the harness needs the full x/y/z Outlands map, like the client has, for
  its own pathfinding and to find trees to harvest. Map-data reverse engineering is under way
  (docs/MAP.md, `harness/uomap.py`). Next come a 3D walkability model and a port of ClassicUO's
  Pathfinder, replacing 2D walk memory as the planner. Walk memory stays as evidence.

**Live attempt 2 (2026-09-29 22:10, user at the client; proxy with `--memory-db`): aborted at planning, nothing sent.**
- Start: (1937, 2583, z 20), upstairs in the inn, facet 0. The 3D map planner routes from here to
  the ground floor; that part of attempt 1 is solved.
- Failed:
  - Within 0.8 s, all 8 candidate trees were declared "unreachable", then `ABORTED: to the
    innkeeper: no route`. No walk, click or speech reached the server.
  - Cause: NPCs (Dusty, Giles) stood in the one-tile upstairs hallway, and `Mover.plan` treated
    tiles occupied by mobiles as walls. Reproduced offline from the live state: routes exist with
    the mobiles ignored, and none exist with them as walls.
  - The false "unreachable" rows written to the memory store were deleted.
- **User fact:** in UOO you shove through mobiles when you have enough stamina.
- **Fix (`agent_link.Mover`):**
  - A mobile's tile costs `MOBILE_COST_X` (4×) a step, so the walker goes around when that's cheap
    and shoves otherwise.
  - A shove the server denies makes that tile a wall for `SHOVE_RETRY_S` (15 s). It is not
    learned as a wall, and the log records the stamina at the moment of the denial.
  - A route cut only by such tiles is waited out, for up to `MOBILE_WAIT_S` (90 s).
  - A step refused below full stamina on a walkable tile (a shove into a mobile not yet seen):
    a stamina potion at once, then the short way again (since 2026-12-05).
  - A refused step or a denied shove whose way round is more than 2x + 10 steps longer than the
    way through is waited out for up to `DETOUR_WAIT_S` (10 s), and then the walk goes round
    (docs/PLAN.md "A short way cut by a mobile").
  - A route cut by walls still reports `no route`.
  - Tests: `harness/test_mover.py` covers shoving through, going around, a denied shove followed
    by a wait, a denied shove where the NPC never moves, and a walled-off goal.
- Open: UOO's shove threshold and its stamina cost. RunUO needs full stamina and costs 10
  `[INFERENCE]`. The denial logs will tell.

**Live attempt 2b (22:17, after the shove fix): harvest and convert proven live; aborted at room entry.**
- Worked:
  - The agent walked out of the upstairs inn room on the 3D planner: 3 stock open-door requests
    and 1 learned block.
  - It chopped 2 trees: 8 + 5 logs, then depleted (500493), then 9 more.
  - It correctly skipped 2 trees that walls cut off.
  - It converted 29 logs to boards, walked 47 steps to the innkeeper with a sidestep and a bump,
    and said `room`.
  - The menu opened with button 7 (rented) present.
- Failed: after Enter (button 4), the server said "That vendor is too far away from you."
  - The agent stood at (1945, 2594), within `--inn-radius` 2 of the demo's stand tile
    (1943, 2596), which is 13 tiles from Jayne at (1932, 2595, 21).
  - Speech opened the menu from 13 tiles, and the demo worked from 11, so the buttons' vendor
    range is 11–12 tiles `[INFERENCE: exact bound]`.
  - Fix: `enter_room` walks to within `--inn-range` (4) of the innkeeper's **current** world-model
    position. The demo stand tile is removed from lumber.json, and the too-far text is recorded
    there. The simulator now rejects Enter beyond 12 tiles, and its innkeeper knowledge position
    is 14 tiles stale, so a runner that walked to the knowledge position fails the e2e.
- **Captcha submit id is random** (ANTICHEAT.md §8.13 update): this captcha's submit button was
  843, not 594. The detector keyed on 594 and missed it, and the user solved it unprompted. The
  detector now keys on gump id 1 + entry 2 + any reply button besides Guide 1.
- State left: TestWorth at (1945, 2594, 0) with the boards in the backpack. The next run
  harvests first, then stores everything.

**Live attempt 2c (22:27, after both fixes): ✅ full loop, 1 trip, exit 0.**
- From (1945, 2594), the agent walked 47 steps to tree (1925, 2580). On the way it hit known
  obstacles twice and sidestepped twice. It paused 10 times, 26 s in total, plus one idle look
  at a mobile.
- It harvested 17 logs (+10, +7) in 7 attempts and converted them to boards.
- It walked 56 steps to the innkeeper, opening 1 door, and arrived at (1936, 2595), 4 tiles
  from Jayne.
- `room` → Enter → "You enter the rental room." → stored 46 boards (17 new + 29 from 2b) in the
  secure container → door menu → Exit.
- Trip phases: harvest 108.8 s, convert 4.1 s, to room 58.2 s, store 1.8 s, exit 6.1 s. There
  were 108 steps and 0 blocked moves.
- No captcha this trip: a solved captcha suppresses the next one for 10–15 min (wiki), and the
  last one was solved at 22:18.
- Memory store afterwards:
  - `harvest_nodes`: 5 trees. One is depleted; two are unreachable, and those two are genuinely
    cut off by walls.
  - `harvest_attempts`: 17. `episodes`: 1.
  - Live walk evidence: facet 0 grew to 949 tiles and 1462 edges.

**Live run 3 (2026-09-29 22:47–22:56, `--trips 3`, user at the client): ✅ 3 trips, 50 boards
stored in 8 min 25 s, exit 0.**
- **The captcha handoff works live with the fixed detector.** A captcha appeared on trip 1's
  first chop. The runner detected it (submit id random, ANTICHEAT.md §8.13), beeped, and showed
  "Waiting for you to solve the captcha" in the viz. The user solved it in 10 s and the runner
  resumed. No captcha came up in trips 2 and 3 (the 10–15 min suppression).
- Per trip: 18/16/16 logs → boards, 12/7/5 attempts, 2 successes each.
  - Trip 1 started upstairs at (1938, 2584, 20): 118 steps, 3 doors, 5 bumps.
  - Trips 2 and 3 chose trees just west of the inn: (1924, 2591) and (1924, 2588), 5–6 tiles
    from the inn's west door. Each took 59–60 steps, and to_room took only 5–6 s.
  - The 60 s post-exit travel lockout was waited out for 22–25 s once the agent reached the tree,
    most of it already spent walking.
- Phase times:
  - harvest 170/127/104 s (it dominates)
  - convert 3–7 s
  - to_room 52/5/6 s
  - store about 2 s
  - exit about 6 s
- Human texture over the run: 8 bumps into known obstacles, 2 hesitations, 2 fidgets, 1 sidestep,
  1 walked route, 5 pauses. Doors: 9 stock open-door requests, 3 learned blocks in total.
- **Baseline for §6:** about 355 boards per agent-active hour on Shelter, near-inn trees, 15 logs
  per trip. The memory store now holds 4 episodes and per-tree yields, for example
  (1932, 2574) 18 logs from 12 attempts and (1924, 2588) 16 from 5.
- The viz Agent panel showed the live intent and history throughout. It ended on "Finished: 3
  trip(s)" with 30 history entries.

**Finding after run 3 (user, watching the client): the agent chopped from a cave under the
trees.** Trips 2 and 3 stood at (1925, 2592) and (1925, 2589) at **z −20**, on `cave floor`
statics in a cellar/cave level under the inn and the forest west of it. From there they chopped
the walnut and cedar at **z 5** on the surface above, and trip 2 also said `room` to Jayne (z 21)
from the cave. The server accepted all of it (its range checks look 2D `[INFERENCE]`). A player
in that cave can't see or click a tree on the surface, so it's an inhuman signal.
- **Cause 1:** tree and NPC goals were 2D (`within((x, y), r)`). On the real map, the cheapest
  tile "adjacent" to both trees, from the room exit and from upstairs, is the cave tile below
  (`test_pathfind.py` reproduces this).
- **Cause 2:** walk confirms carry no z, so the proxy's `movement.pos` z changes only on server
  re-anchors. Planning started from a stale z, which is why the step log shows 20 → −20 in one
  "step".
- **Fix:**
  - Goals can carry `z_ok`, which `pathfind.plan` and `Mover`'s arrival check honour.
  - Trees use `agent_link.reach_z(tree_z, tile height)`: the 16-high body must overlap the tree
    vertically.
  - The innkeeper and banker use `same_floor(npc_z)` (±22).
  - `Mover` tracks its own z after every confirmed step with the client's walk rules
    (`Walk.can_walk`). It plans from that z, and a server re-anchor overrides it.
  - On the real map, both trees are now reached at z 5 beside them via the inn's door; the
    route is longer (66–76 steps). From the cave, the innkeeper goal ends on the ground floor
    (z 1).
- **Confirmed live (run 4, 23:05, 1 trip, exit 0; user watching the client: "we didn't chop trees
  from inside a cave this time").**
  - The agent left the inn by its south door and walked around outside (via (1943, 2598)) to the
    trees west of the inn: 68 steps planned, where the height-blind route into the cave was 53.
  - It chopped (1924, 2588), (1924, 2591) and (1923, 2594) at z 5/5/4 from (1924, 2589),
    (1925, 2590) and (1924, 2593). Each of those tiles has standing heights −20 and 5.
  - The server sent no self-z anchor while it was chopping, so the surface z rests on the
    planner plus the user's observation.
  - 22 logs → 22 boards stored in 2 min 47 s: 5 doors, 1 block, 1 bump.

**First overworld runs (2026-09-30, Horseshoe Bay, run by the overseer with the user watching):**
- Setup: a temporary copy of lumber.json (`--loop`) with innkeeper Devi (1980,2199,z20), tree
  area centre (2108,2258) radius 22, just past the town's south-east guard edge. No trees stand
  near the inn or the moongate.
- Three trips: 22, 63 and 147 boards stored (the last included 5 copperwood, the first
  non-ordinary wood). Lumberjacking was 61 for the first two; the user had it set to 100 in the
  Test Shard player editor before the third. At 100, 9 of 9 chops succeeded, 5–10 logs each.
- Two trips aborted on passive wildlife (a walrus, a goat). Fixed in `threats.py`: unknown
  creatures count as threats only in war mode (NOTES.md).
- ~~**Open, blocks multi-trip runs from Horseshoe Bay:** the rental room always exits to the town
  it was rented in.~~ **Gone (2026-10-01: trips ended at a banker; since 2026-10-04 the room's
  "Exit to House Steward" lands at the home landing, §12.5).**
- ~~**Open:** the runner has no venue settings other than the whole `--loop` file (banker, tree
  area), so every non-Shelter spot needs its own copy.~~ **Gone:** spots (2026-10-02, §6) and homes
  (2026-10-04, `homes.json`) carry the venue.
- **Shelter run 2026-10-01 aborted on a battle trainer** (juncture 44): Beaman the battle
  trainer (gray, war mode) was assessed 62 ms before his click label arrived and read as a grey
  player. Fixed in `threats.py`: a 1 s label grace for unlabeled humans (NOTES.md).
