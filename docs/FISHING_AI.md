# FISHING_AI.md — State-of-the-Art Game AI, Viz Live Telemetry, & Phased Implementation Plan for Ocean Fishing

Status: **Phases 1-6 are done and reviewed, Phase 7 (live) is under way; on main since 2027-01-01** (user). `ctl run fishing` starts this runner. Three live voyages so far; what they showed is in Phase 7.

**This is a new runner** (user 2026-12-31). The phases build `harness/loop_ocean.py` and its parts on a branch. `harness/loop_fishing.py`, called the legacy runner here, is left as it is: it goes on fishing live, and it is the yardstick each phase is measured against in the simulator. Parts of it that work (Dockmaster, Hold, supplies, home, captcha, the gate) are imported, not rewritten. It has taken over `ctl run fishing` (2027-01-01). The legacy file stays: `OceanLoop` is built on its `FishingLoop`, and the simulator still measures against it. Companion to `docs/FISHING_LOOP.md` (the runner as currently built) and `docs/BOATING.md` (wire protocol, game systems, world model, and visualizer).

---

## 1. Purpose & Operating Profile

We are sailing **Logan Wolf** aboard **Prom Night** (Medium Dragonship: `6.23 t/s` forward and `3.05 t/s` strafe/astern in `20261230_181501`, a little faster since, so the code reads the speed live; `5x13` hull, `75%` base Wake Scalar minus `Bess`'s `-1.12%`, crew `Yenene`, `Bess`, `Pyrena`), **geared strictly for ocean net fishing** (Harvest Aspect armor, Trident/Harpoon, Crafted Fishing Nets, Spyglasses, Repair Kits)—**never ship-to-ship combat**.

`harness/loop_fishing.py` (with `ocean_nav.py`, `boat_ctl.py`, `fishing_spot.py`, `fishing_combat.py`, and `boat_dock.py`) is currently a **reactive 10-phase finite-state machine (FSM) over a 2D point-mass A\* router and static threshold rules**. While protocol-accurate, as a classical *game AI* (autonomous computer-controlled entity & unmanned surface vessel guidance, not LLM prompting) it hits seven ceilings:

| Subsystem | Current Implementation | Failure Mode / Suboptimality |
|---|---|---|
| **High-level control** (`FishingLoop._tick`) | Strict 15-step tick priority list + 10-state FSM patched with boolean flags (`enroute_fish_ok`, `castaway_waiting`, `castaway_crate_on_route`, `only_dock`) | Cliff-edge thresholds (`--max-nets 8`, `hull < 45%`, `NPC < 22t`). Cannot trade off *"2 throws left on a spot vs. slow PvM Galleon at 150t"* or *"4 Special Nets aboard while passing 18t from an allied Dockmaster"*. |
| **Radar & threat perception** (`harness/fishing_spot.py`, `_collect_hazards_and_threats`) | Places each 6 s Spyglass contact (`<N> Tiles <8-way dir>`) as a static circle at the 45-degree wedge midpoint; treats all Orange (`hue 1256`) player ships and all Grey (`hue 2102`) NPC ships identically | At `130t`, a 45-degree Spyglass sector is **102 tiles wide**. Discards closing velocity, **Inferred Infamy (`#12535`)**, **hull speed/wake class (`#11871`)**, **which NPC ships hold their fire (section 2.0)**, and **negative empty-water evidence** inside the search radius (`164t` to `194t` so far). |
| **Global pathfinding** (`OceanMap.route`) | 2D `(cx, cy)` weighted A\* on 4-tile cells inside a 16-tile block corridor; isotropic shore clearance | Ignores **heading & 2.04x speed anisotropy** (`6.23 t/s` forward vs. `3.05 t/s` strafe/astern), `~1.1 s` 90-degree turn latency, and rotated **`5x13` hull clearance** (`docs/BOATING.md` §2.2). Treats moving NPC ships as frozen circles; zero cost for lawless waters (Corpse Creek). |
| **Camped Fishing Spots** (`fishing_spot.pick_fishing_spot`, `SPOT_DODGES_MAX`) | Skips a spot within `20t` of any NPC ship, breaks off inside `22t` until every NPC ship is `34t` away (`NPC_CLEAR_R`), and gives a spot up after two dodges | Gives up spots beside fisherman ships, which never fired on us (section 2.0), misses **opposite-side `12t` rail standoffs**, and has no **`LureAndReturn` decoy-kite** tactic to pull hostile NPC ships off high-value spots. |
| **Local helm & docking** (`BoatHelm.step`) | Greedy 8-way `relative_command` + reactive `1.6 s` stall / impact detector + blind reverse/strafe backoff | Discovers hull/prop collisions *by hitting them* (`STALL_S`). Repeatedly stops and nudges for corpses, Castaways, and Dockmasters instead of planning final `(x, y, facing)` rail alignment. |
| **Player evasion** (`OceanMap.evasion_route`) | 16-ray / bounded-BFS search up to `180t` keeping `>= 0.75 * current_dist` from threat points | Myopic: can flee into a **250-tile coastal bay/cul-de-sac**, ignores pursuer velocity, ignores `x = 4699 <-> 31` world-wrap jukes, and flees into open water even when a friendly Dockmaster is safely reachable *ahead* of the pursuer to bank the Hold (`#8392`, `#11893`). |
| **Combat, repairs, & patrol** (`pick_sea_target`, `OceanMap.patrol_waypoint`) | Stationary `_stop_ship()`, fixed enum target order, `20 s` stall timer, static `85/75/75%` repairs, memoryless 24-point patrol, no Pending Salvage pricing | Misses `9-10t` reach kiting (`#17466`), **Fray-expiry repair cooldown resets (`#17464`)**, multi-spot Orienteering tours, cross-voyage sector learning (`harness.db`), and **Pending Salvage** risk (`#11881`, `#15969`). |

---

## 2. Confirmed Operating & Tactical Policies (2026-12-31)

### 2.0 What the captures say

Measured 2026-12-31 over captures `20261230_181501`, `_205751`, `_215327`, `_233551` and `20261231_213615` (4,176 Spyglass scans, about 7.0 h). Where this section and a wiki entry disagree, the plan follows this section.

| Question | Measured | What the plan does with it |
|---|---|---|
| Do Orange player ships attack us? | 29 sightings, all Orange, none seen attacking. 4 passes came within `25t` (a galleon at `8t`, carracks at `22-23t`): no cannonball in view, no Hull lost | Few passes and only large hulls, so this is no proof that Orange is safe. It does support not fleeing every distant one |
| Which player hulls appear? | galleon (149 rows), carrack (23), large dragonship (8). No small or medium ship | The fast, low-wake hulls are untested |
| How many sightings would the distance rule still flee? | 5 of 29 came closer than `65t`; today's rule flees all 29 | The closing and Infamy rules add to the 5; Phase 2 counts them by replay |
| Which NPC ships fire on us? | Shots landing on us, by crew at the muzzle: drow 123, orc 117, norse 116, hive 62, vile 48, **tradesman 47**, raider 42, blood 33, ossuarian 30, lizardman 20, pirate 20, ghost 15; 173 unattributed. No shot of ours came in the 5 minutes before the first tradesman shot | `#6746` (a 2022 patch note) calls tradesman ships non-hostile. They are treated as hostile |
| Which hold their fire? | **fisherman**: 0 shots, 5 ships, 213 s within `26t`. Merchant ships were never near enough to judge | Only fisherman ships are passive. Merchant stays hostile until seen up close |
| How far do NPC cannons reach? | **`21t`**, Chebyshev, between the ships' origins: of 118 volleys by the falls of Hull, Sails and Guns, none came from farther (`docs/NOTES.md`, 2027-01-01). Their balls show only to `18t`, where the client stops being sent effects | Beyond `21t` is out of range; a dodge starts a few tiles sooner, for the closing speed |
| Can we outrun NPC ships? | Not all of them. Pirate, fisherman and small orc ships sail at `0xF6` speed byte `15`, the same as ours now (`16` in the first capture); larger ones run at `19-29` | Lures need a speed byte at least 3 slower than ours, read live |
| How many spots show at once? | Two or more in 65 % of scans, six at most | A multi-spot tour is worth planning |
| Does spot skill matter? | 1,675 throws. Small fish fell from 45 % of throws at skill `119` to 2 % at `192`. Most became crab, lobster and large fish | Every yield is learned together with the spot skill it was fished at (policy 5) |
| Does it bring more Special Fishing Nets? | Not shown yet. Monsters came up in 25 of 275 throws (9.1 %) below skill `150` and 74 of 782 (9.5 %) above `170`. The wiki says skill helps (`#11644`); this sample can't tell a flat rate from one that grows with skill | The gain is not assumed. The throw log settles it |
| How long is a spot? | About 10 throws (168 spots fished out) | Throws are the scarce thing, so quality per throw counts |


1. **Non-Combatant Medium Ship Posture + Tiered Player-Ship Threat Model:**
   * `Prom Night` never engages in ship-to-ship cannon combat or PvP.
   * On Outlands' ocean, all non-guild/non-ally Captains appear **Orange (`hue 1256`)** below `30` Infamy (`#4688`, `#11887`, `#12484`), including part-time pirates (`1-29` Infamy, `#12531`, `#17053`). Rather than fleeing every distant galleon, threat classification fuses **three Spyglass observables**:
     * **Hull Class Speed & Wake (`#11871`, `#11872`, `#8476`):** Small (`6.25 t/s`, `50%` wake) and Medium (`5.56 t/s`, `75%` wake; up to `6.5 t/s` upgraded) ships can match/catch `Prom Night` (`6.23 t/s`); Large (`5.0 t/s`, `100%` wake), Carrack (`4.55 t/s`, `150%` wake), Galleon (`4.17 t/s`, `200%` wake), and Ship of the Line (`3.52 t/s`, `250%` wake) are substantially slower and appear far out due to wake multipliers.
     * **Inferred Hidden Infamy (`1..29`) from Excess Detection Range (`#12535`):** Every point of Infamy adds `+10` flat tiles to Spyglass detection distance after wake scalar. An Orange ship of hull wake $W_{\text{hull}}$ detected at distance $D$ has this minimum Infamy, if the wake table holds:
       $$\text{Infamy}_{\min} = \max\left(0,\; \left\lceil \frac{D - \max(50,\, R_{\text{player}} \cdot W_{\text{hull}})}{10} \right\rceil\right)$$
       Any Orange contact with $\text{Infamy}_{\min} > 0$ is treated as a PK threat. **The wake table is the wiki's, `#11871`:** twice on 2026-12-31 (23:34:53, 23:53:57) a small ship showed at exactly `50t`, the least a search reaches, with our radius at `97t`. Half of 97 is under 50, so that is what 50 % wake gives; the 2020 patch's 100 % (`#8426`) would have shown it from `97t`. By the wiki's table the one contact beyond its limit, a large dragonship at `162t`, has Infamy `>= 7`. The UI shows the value as inferred, never as fact.
     * **A small ship gives under `50t` of warning.** At `6.25 t/s` against our `5.8` it can be alongside in well under a minute, and both of those showed in one search only. Distance and hull are all there is to judge it by, so any small player hull in the Spyglass is treated as a threat at once.
     * **Particle-Filter Closing Kinematics (CBDR):** Across consecutive `6.0 s` scans, distinguish stationary/tangential PvM ships ($\dot{R} \ge -1.0\text{ t/s}$) from **Constant-Bearing, Decreasing-Range** intercept courses ($\dot{R} < -2.5\text{ t/s}$).
   * **Tier 1 — Immediate Evade / Safe-Harbor Race-to-Crate:** Any **Red (`30+` Infamy)**, any **Orange with $\text{Infamy}_{\min} > 0$**, any **Orange Small/Medium inside `75t`**, any **Orange ship on a closing vector ($T_{\text{CPA}} < 18\text{ s}$ or `dist < 65t`)**, or any hostile player mobile in view.
   * **Tier 2 — Bow-Ready Watch (finish current spot, avoid sector next):** Distant (`> 85-95t`) slow Orange `Carrack`/`Galleon`/`Large` with $\text{Infamy}_{\min} = 0$ and non-closing range-rate. Pre-orient `Prom Night`'s bow along the escape route (`0 s` turn latency if they pivot toward us), finish the active spot, and exclude their sector from the next spot selection.

2. **Three-Layer Handling of NPC Ships Camping Fishing Spots:**
   * **Layer A — Passive NPC Ship Filtering:** All NPC ships share Spyglass Grey `hue 2102` (`#4688`), so the name decides. Only **fisherman** ships are passive (section 2.0); tradesman ships fire on us and merchant ships are unjudged. The list is data, extended by evidence. Any shot from a passive class makes it hostile for the rest of the run. Passive ships carry a `14t` hard hull-collision footprint and **`0` cannon-threat ring**, eliminating false "camped spot" skips.
   * **Layer B — Opposite-Side Standoff Masking (Zero-Lure Geometry):** Because spot props span `~3t`, Logan throws `12t` Chebyshev from the rail (`docs/BOATING.md` §3.4), and `Prom Night`'s rail sits `1-4t` from ship origin, the hull can park `12-14t` on the **far side** of a spot relative to a nearby hostile NPC ship (putting `26-30t` between hulls). That is beyond their `21t` (section 2.0).
   * **Layer C — `LureAndReturn` (Decoy-Kite HTN Tactic scored by Utility AI):** When a **hostile** NPC ship whose `0xF6` speed byte is at least 3 slower than ours sits `< 14t` on top of a spot so no safe standoff exists:
     * **Maneuver:** Perform a **bow-out tangential aggro graze** at `~20-22t` (never stopping, never adjacent where `#7229` `-20%` Max Hull ramming triggers), confirm pursuit via `0xF6`, draw the NPC ship off the spot while staying **within `24t` of it**, and loop back to the spot's far-side standoff. Abort in `4 s` if the NPC ship does not chase.
     * **The leash is short** (measured 2026-12-31). NPC ships sit still until we come near: no movement in 92-95 % of the 6 s gaps between searches. Inside about `24t`, 80-97 % of their steps came closer; at `24-27t` 61 %; beyond `28t` 33 %, which is no pursuit. So a long drag of `50-65t` won't work, and the lure runs mostly inside the `21t` their cannons reach, with `21-24t` the only band that holds their attention unhurt. It pays only when the chip damage is worth the spot.
     * At a hand's pace of steering (`ocean_pilot.HAND_GAP_S`, 2027-01-01) it comes off in 11 of 15 simulated tries, without it in 15 of 15: to be made surer before it is ever tried live.
     * **Untested:** no capture shows an NPC ship drawn off a spot on purpose. Lures stay off by default until Phase 7 has watched some.
     * **Economic Gate:** Utility AI compares `Utility(LureAndReturn)` (`~30-40 s` loop + small chip-damage cost) against `Utility(NextBestSpot)`. It **skips** unstarted camped spots when another clean spot is nearby on Spyglass, and **lures** when throws/spawns/Castaways are already invested in the spot OR when the ocean sector has no alternative spots and `Hull >= 85%` with repair ready/kits available.

3. **Separate Pricing of Hold Loot (`V_hold`) vs. Pending Salvage (`V_salvage`):**
   * **Shipping Crate (`250 gp`, `#11893`)** evacuates `V_hold` (Special Nets, doubloons, fish, gold) in `~1.5 s` with zero launch cooldown, **leaving Pending Salvage (`V_salvage`: Castaway `Crewmember Contracts` `#12654`, `Ship Upgrades` `#11881`) exposed** to 100% PvP loss on sinking (`#15969`).
   * **Dock Ship (`5 s` stationary out of combat / `10 s` in combat, `#11892`)** secures all Pending Salvage into the Captain's Salvage System.
   * Utility AI tracks `V_hold` and `V_salvage` separately: `V_hold` drives `CrateAtDock` via continuous renewal-reward optimal stopping; accumulated `V_salvage` (plus risk/supply state) upgrades a Dockmaster visit from `Crate-and-Continue` to `Dock-and-Home` (or in-place **Touch-and-Go Dock & Relaunch** where LOS-clear placement water exists and `#7198`'s recall-only 3-minute rule permits immediate relaunch).

4. **Fixed launch dock, learned patrol sectors:**
   * Launch stays **`--dock dtf`** by default, or the dock that is named. **There is no `--dock auto`**: the user ruled it out on 2026-12-31 (commit `a2f3cf8f`).
   * The **Thompson-sampling sector bandit** works at sea only. Over `256x256` ocean sectors in `harness.db` it learns spot density, Special Net yield, NPC congestion and PK sightings by UTC hour, and picks where to patrol after the launch.
   * `ctl fishing plan` is a read-only report: the sector ranking, and a warning when a PK was seen near DTF in the last 30 minutes. Choosing another dock stays with the user or the Seer.
   * The sector data is its own table. The `episodes` row gets no new fields, which the user ruled out the same day.

5. **A build that keeps changing** (user 2026-12-31: Harvest tier, mastery links, crew and net leather all change over time):
   * **Spot skill** is one number, by the formula of the calculator at `outlandsbutler.com/fishing`, read from its script:
     $$S = \text{Fishing} + \text{links} + (\text{Harvest tier} + 3) + \text{ship} + 10\,[\text{Mariner's Fortune active}] + \text{net bonus}$$
     The net bonus is the leather's 0-18, plus 4 for exceptional, plus 8 for mastercrafted. The calculator sets **205** as the skill at which small fish stop; `#127` calls it the soft cap.
   * **Where Logan stood at the end of 2026-12-31:** `120 + 10 + 6 + 33.8 + 12 = 181.8`, or `191.8` with Mariner's Fortune, which covered 74 % of throws. At that build small fish were 13 of 140 throws without it and 8 of 407 with it.

     | Part | Now | Room to grow |
     |---|---|---|
     | Fishing | 120.0 | none |
     | Harvest links | +10.0, 10 links | 10 is the limit per effect, 15 with the redline upgrade (`#4656`). New ordinary links go to other effects; silver or gold links would give more per slot (`#14348`) |
     | Harvest tier | 3, so +6 | +1 a tier, +18 at tier 15 |
     | Ship | +33.8 | Outfitting, bait and hookah are installed. A master Fisherman gives +1.5, so two more in place of Bess and Yenene add about +2.7 and cost the repair bonus |
     | Net | +12, plain leather, 100 uses | up to +30 (avarhide) |
   * **Never a constant.** Nothing above is hard-coded. A `FisherProfile` reads each part from the game: the skill packet, the chain menu, the aspect line (`Harvest Aspect x/2000 xp`), the ship's Stats page and the net's name and label. A part not read this session keeps its last value and is shown as old.
   * **Learning survives a change of build.** Where spots are, how many NPC ships patrol and where PKs hunt don't depend on Logan, so they are kept as they are. Catch rates are fitted against the spot skill at the time of each throw and predicted for today's. Without this, every sector fished early would look poor only because Logan was weaker then. Older data also fades, as in `lumber_opt.py`.
   * **Net leather is a cost decision, made again as the build moves.** Each net takes 15 hides (`#14279`). Better leather adds skill and uses, but is wasted past the point where small fish stop. At today's build, with the calculator's default hide prices and a straight-line fit of the catches:

     | Leather | Skill without / with Fortune | Uses | gp per throw | Small fish avoided per 100 throws | Extra gp per small fish avoided |
     |---|---|---|---|---|---|
     | Plain | 181.8 / 191.8 | 100 | 0.33 | 0 | |
     | Shadowhide | 185.8 / 195.8 | 125 | 1.01 | 2.4 | 28 |
     | **Copperhide** | 187.8 / 197.8 | 138 | 0.70 | 2.8 | **13** |
     | Goldenhide | 191.8 / 201.8 | 163 | 2.30 | 3.4 | 58 |
     | Rosehide | 193.8 / 203.8 | 175 | 3.43 | 3.7 | 83 |
     | Verehide | 195.8 / 205.8 | 188 | 8.78 | 4.1 | 209 |
     | Avarhide | 199.8 / 209.8 | 213 | 29.58 | 4.1 | 717 |

     **Copperhide is the best buy on these numbers.** The fit puts the end of small fish near `196` (194-198), below the documented 205; if 205 is right, the dearer leathers gain a little. Each Harvest tier shrinks what any leather can add. The prices are the site's defaults, not market prices, and the cost of mastercrafting is left out because it is the same for all.
   * **The Spyglass is a material choice too** (user 2026-12-31: Spyglasses come in different qualities; Logan uses agapite). Its reach for spots and NPC ships is
     $$R = 130 + \text{material} + 10\,[\text{exceptional}] + 10\,[\text{mastercrafted}] + \text{ship}$$
     which gives all four radii seen, to the tile: 164, 169, 189 and 194. `130` is at Cartography 120. Half of `R` is the reach for player ships, before their wake and Infamy. The material also sets how many searches a glass lasts, and the runner makes 600 an hour:

     | Material (exceptional, mastercrafted) | Reach | Searches | gp an hour | Special nets an hour, simulated |
     |---|---|---|---|---|
     | Copper | 179 | 138 | 543 | 12.3 |
     | **Agapite** (now) | 194 | 175 | 2,400 | 13.2 |
     | Avarite | 209 | 213 | 7,324 | 13.7 |

     Costs are 5 ingots a glass (`#13175`) at the calculator's default prices. The simulated nets are 50 voyages each, give or take 0.6-0.8, so **the three can't be told apart yet**. Today's runner goes to the nearest good spot and has little use for a longer view. The comparison is run again once Phase 5 plans tours.
   * **A full Harvest tier earns nothing** until it is upgraded (`#13296`). Logan's filled at 22:25 on 2026-12-31 and was still full when the capture ended at 22:43. The runner says so in its log and on the Live page; upgrading stays with the user.

---

## 3. Target 4-Layer Game AI Architecture

```mermaid
flowchart TB
  subgraph Sensors["1. Packet & Gump Telemetry (0.25s tick / 6.0s scan)"]
    S1["0xF6 / 0xF3 Visual Ships<br/>Exact (x, y, facing, speed, multi, crew)"]
    S2["0xAC42384C Spyglass Radar<br/>6s (range, 45-deg wedge, hue, hull name)<br/>+ Negative Empty-Disk Evidence"]
    S3["0x492824C5 / 0x69C42589 / Hold / System<br/>Hull/Sails/Guns, Fray/CD, V_hold, V_salvage"]
  end

  subgraph WorldBelief["2. Bayesian World Belief & Modular Influence Maps"]
    PF["Water-Constrained Particle Filter + Infamy/Wake Classifier<br/>Track (x, y, vx, vy), CBDR, Infamy_min, Passive vs Hostile NPC"]
    IM["Multi-Layer Spatial Influence Grids<br/>- Static Clearance (5x13 NS/EW/Rot) & Lawless Cost<br/>- Anisotropic Broadside & Ramming Cones (t + dt)<br/>- Escape-Degree (Dead-End Free) & Geodesic Safe-Dock Fields<br/>- Spyglass Staleness Grid & 256x256 Sector Bandit Posteriors"]
  end

  subgraph Brain["3. Strategic & Tactical Decision Layer"]
    UA["Dual-Utility AI (IAUS) + Renewal-Reward Stopping<br/>Scores Fish / LureAndReturn / Tour / Crate / Dock / Watch / Evade"]
    OR["Prize-Collecting TSP / Orienteering Solver (N <= 8)<br/>Orders visible Spots + Castaway Town + Crate Dock"]
    HTN["HTN / Reactive Behavior Trees<br/>Executes LureAndReturn, Crate, Dock, BoardCastaway, Stow"]
  end

  subgraph Control["4. Kinodynamic Motion & Combat Micro"]
    LA["4-Heading Time-Optimal Lattice A* in (cx, cy, facing, t)<br/>6.23 vs 3.05 t/s + 1.1s turn + Rail-Aligned Goal Pose Sets"]
    MPC["11-Command Discrete Rollout MPC Helm (4-6s horizon)<br/>Exact multi.mul 5x13 hull sweep + Proactive Velocity Obstacles"]
    CM["Tactical Combat & Fray-Reset Scheduler<br/>EV/TTK target focus, 9-10t rail kiting, Fray-expiry free repairs"]
  end

  subgraph Viz["5. Viz Live UI Telemetry (intent.ai + /api/fishing/plan)"]
    VZ["MapGrid + ShipPanel + FishingJobPanel<br/>Particle clouds, Infamy_min, MPC fan, Tour/Lure arcs, Utility bars"]
  end

  Sensors --> WorldBelief
  WorldBelief --> Brain
  Brain --> Control
  WorldBelief -.-> Viz
  Brain -.-> Viz
  Control -.-> Viz
```

---

## 4. Core Algorithms & Mathematical Specifications

### 4.1 Spyglass Particle Filter, Infamy/Hull Classifier, & Coverage Grid
Built in Phase 2 (`harness/ocean_belief.py`), and better than first planned: a row's distance is **exact** (Chebyshev tiles), so a row puts a contact on a line, not in a wide wedge, and our own sailing pins a still one.
* **Per-contact track:** 160 places with velocities, drawn on water along the row's line within 22.5 degrees of its compass word; NPC ships 90 % still, player ships 35 %, Fishing Spots always. Fishing Spots are tracked like ships, without a click on Track.
* **Between searches** the moving places sail on, across the seams too, which the Spyglass doesn't see over: a search leaves what lies across one as it was. A new row is matched to a track of its name and kind that could have got there; places are weighed by how far off the row's line they are, moving ones put back on it, and drawn again when fewer than half count.
* **What a search did not show:** places it should have shown are ruled out, as far as the page reaches (to its eighth row when full). A track with none left is dropped.
* **In view,** a ship's own place and course replace its cloud.
* **Out:** place, velocity, spread, the share lying still, closest approach, least Infamy, and a tier: `evade`, `watch`, `hostile_npc`, `passive_npc`, `friendly`.
* **Searched water:** when each 16-tile square was last searched, for patrols.

### 4.2 Kinodynamic 4-Heading Lattice A\* & Rail-Aware Goal Poses
* **Precomputed Footprint Clearances (`logs/ocean_grid_f0.npz` v3):**
  * `clearance_ns[cy, cx]`: sailable validity & shore distance for a `5x13` hull oriented North/South (`facing in {0, 4}`).
  * `clearance_ew[cy, cx]`: sailable validity & shore distance for a `13x5` hull oriented East/West (`facing in {2, 6}`).
  * `clearance_rot[cy, cx]`: `13x13` clearance required to execute an in-place 90-degree `[TurnLeft` / `[TurnRight`.
  * `lawless_cost[cy, cx]`: static penalty mask over Corpse Creek lawless waters.
* **State & Edge Costs:** Search over $(cx, cy, f \in \{0, 2, 4, 6\})$ inside the 16-tile coarse corridor. Edge cost is **travel seconds + risk cost**:
  * Forward / ForwardLeft / ForwardRight: $\Delta d / v_{\text{fwd}}$ (`6.23 t/s`, scaled by the speed of our last step if Sails are damaged).
  * Left / Right / Backward*: $\Delta d / v_{\text{strafe}}$ (`3.05 t/s`).
  * TurnLeft / TurnRight (`f -> (f +- 2) % 8` at same cell, allowed iff `clearance_rot` & no hard hazard within `7t`): `1.1 s`.
  * Dynamic NPC Threat Tube: evaluate moving `0xF6` NPC ship broadside cones (port/starboard perpendicular sectors `r = 28t`) and ramming box (`#7229` adjacent hull footprint) at predicted arrival time $t_0 + g(\text{state})$, leaving low cost astern in the NPC ship's wake.
* **Rail-Aware Goal Pose Sets:** A spot, corpse, Castaway, or Dockmaster defines a *set* of legal goal states $\mathcal{G} = \{(cx, cy, f)\}$ where the oriented `5x13` hull clears all props/land/hulls, maximizes hull separation from any nearby hostile NPC ship (**Layer B Opposite-Side Masking**), and puts walkable rail tiles (`_deck_offsets(f)`) within interaction range (preferring broadside alignment with multiple rail tiles in reach).

### 4.3 Short-Horizon 11-Command Discrete MPC Helm
* On each `0.25 s` tick while under way, evaluate 11 initial commands (`[Forward*`, `[Left`, `[Right`, `[Backward*`, `[Turn*`, `[Stop`) held for `1.5 s` followed by `{continue, align_to_path, [Stop}` over a `4.5 s` horizon (~33 rollouts, `< 0.3 ms`):
  * **Hard Prune:** Exact tile-by-tile `multi.mul` footprint check against static map land, clustered Fishing Spot props, and projected `0xF6` ship hulls (`CPA_hull <= 0`).
  * **Objective:** Minimize `LatticeCostToGo(end_pose) + w_cpa * BroadsideExposure + w_switch * (cmd != active_cmd)`.

### 4.4 Safe-Harbor Dominance, Dead-End-Free Escape, & `LureAndReturn`
* **Geodesic Dock Time & Topological Openness Fields (precomputed once on load in `< 40 ms`):**
  * `dock_time[dock_idx, by, bx]`: exact travel seconds from every 16-tile ocean block to each friendly non-lawless Dockmaster (across the seams).
  * `openness[by, bx]`: multi-directional reachable ocean area within `360t` minus bridge/articulation-point dead-end penalties (zeroing out single-mouth bays and fjords).
* **Safe-Harbor Dominance Rule:** Under Tier-1 evasion, if any friendly Dockmaster $d$ satisfies $\min_k (D(\text{threat}_k, w)/7.5) - T_{\text{us}}(\text{pos} \to w) > 10\text{ s}$ along route $\pi_d$ and $V_{\text{hold}} > 0$ (or `must_dock`), sprint to $d$ and fire `Shipping Crate` (plus `Dock Ship` if margin `> 20 s` and $V_{\text{salvage}} > 0$). The `7.5 t/s` is the `6.5` cap with a speed ability (`#11872`). That a Shipping Crate can be sent while under attack is not confirmed: `#8392` says only that a Dockmaster counts as relatively safe. Otherwise maximize `range_gain + w_open * openness + w_wrap * seam_cross`, prioritizing **Sails** repair if speed is degraded.
* **`LureAndReturn` HTN:** `AlignBowOut(graze_pt) -> GrazeAggro(r=21t, timeout=4s) -> DrawOff(stay within 24t) -> ArcToOppositeStandoff(spot)`.

### 4.5 Dual-Utility AI, Multi-Spot Orienteering, Combat Micro, & Sector Bandit
* **Candidate Actions Scored in Risk-Adjusted `gp/s`:**
  * `FishSpot(active_or_tour)`, `LureAndReturn(spot, npc)`, `LootCorpse(c)`, `BoardCastaway(ca)`, `DeliverCastaway(dm)`, `CrateAtDock(dm)`, `FullDock(dm)`, `Evade(route_or_dock)`, `PatrolSector(s)`.
  * Renewal-reward banking threshold: $V^*_{\text{hold}}(\text{pos}) = \sqrt{\frac{2 r_{\text{earn}}(250 + r_{\text{earn}} T_{\text{detour}}(\text{pos}, d^*))}{h_{\text{sink}}(\text{pos}, t)}}$, with `+12%` active-goal hysteresis.
* **Prize-Collecting TSP (`N <= 8`):** Exact bitmask DP over `{visible/known spots} U {castaway_dock} U {nearest_crate_dock}` using coarse block travel times (`< 0.2 ms`).
* **Combat & Fray-Reset Micro:**
  * Score targets by `(w_hull * HullDPS + w_hp * SelfCrewDPS + LootEV) / (TTK + t_walk)`. Hold swimmers at `9-10t` (`WEAPON_REACH = 10`, `#17466`) via rail positioning.
  * **Fray-Reset Lookahead (`#17464`):** Fire a pre-emptive repair when `3 <= fray_remaining_s <= 10` and `Repair == Ready` (cooldown wipes as fray expires); hold the next net throw up to `6 s` when `Repair` is on long cooldown, Hull `< 80%`, no mob is alive, and `fray_remaining_s <= 6`. Respect `#11877` stationary requirement during the `11 s` repair window.
* **`FisherProfile` and the throw log (policy 5):**
  * New table `fishing_throws (t, x, y, outcome, spot_skill, fishing, links, tier, ship, fortune, net_bonus)`, one row a throw. `outcome` is the server's own line: small fish, large fish, crab, lobster, unique, or monster.
  * Each outcome's rate is fitted against `spot_skill`. Small fish start from `max(0, 0.006 * (196 - S))`, the best line through the 1,675 throws, and are refitted as throws come in.
  * A sector's catch is stored as its ratio to what the fit expected at that skill, so a sector keeps its rank when Logan improves.
  * `r_earn` in the banking rule uses today's skill and net, never an average over past voyages.
* **Cross-Voyage `256x256` Sector Bandit (`harness.db`):**
  * Table `ocean_sectors (sx, sy, swept_tiles_w, spots_w, special_nets_w, npc_hits_w, pk_sightings_by_tod_json, updated_t)` with `14-day` exponential half-life (`lumber_opt.py` pattern). Thompson-samples macro patrol sectors.

---

## 5. Visualizer "Live" Page Enhancements (`viz/`)

Every new AI capability must be directly inspectable on the **Live** page (both during automated `ctl run fishing` / `--dry-run` voyages **and**, for sensor/threat intelligence, when sailing manually!).

### 5.1 Telemetry Plumbing (Zero Game-Server Traffic)
1. **Pure Client/Shared Sensor Intelligence (`viz/src/boating.ts`):**
   * Hull-class speed/wake lookup table (`#11871`), `infamyMin(distance, playerRadius, hullWake)` (`#12535`), passive vs. hostile NPC ship classifier (section 2.0), and scan-to-scan range-rate / CBDR tracking run directly in `boating.ts` on `/api/state`—so **manual sailing and capture replays (`--replay 20261230_181501`) immediately show Inferred Infamy and closing vectors** even without `loop_fishing.py` running!
2. **Runner AI Telemetry (`AgentIntent.ai` via `Link.intent`, with `fisher`: the spot skill, its parts and the age of each):**
   * Extend `AgentIntent` (`viz/src/types.ts`) with an optional `ai?: FishingAiTelemetry` payload published by `loop_ocean.py` on plan updates / `1 Hz`:
     * `tracks`: particle-filter ship tracks `[{id, kind, name, tier, infamy_min, mean: [x, y], vel: [vx, vy], cpa_tiles, t_cpa_s, cloud: [[x, y, w], ...]}]` (top-24 weighted particles quantized to ints, `< 1.5 KB` JSON).
     * `utilities`: top-4 scored Utility AI candidates `[{action, label, score_gps, active, blocked_why?}]`.
     * `risk`: `{v_hold_gp, v_salvage_gp, v_star_crate_gp, h_sink_hr, nearest_safe_dock, dock_eta_s, dock_margin_s?}`.
     * `tour`: ordered Orienteering stops `[{kind: "spot" | "castaway" | "crate" | "lure_graze" | "lure_pull", xy: [x, y], label}]`.
     * `helm`: `{cmd, goal_pose?: [x, y, facing], rollout_chosen?: [[x, y], ...], rollouts_rejected?: [[[x, y], ...], ...], fray_s?: number, repair_plan?: string}`.
3. **Ocean Sector Bandit & Swept-Water Endpoint (`GET /api/fishing/plan` in `harness/viz_server.py`):**
   * Like `/api/lumber/grove` on `MapGrid.tsx`, polled at `5-10 s` only when boating is active and the `sectors` map pill is toggled on: returns `256x256` sector posteriors (`ev_score`, `spot_rate`, `pk_hazard`, `pk_near_dtf`) plus a compact run-length-encoded bitmap of recently swept `16x16` Spyglass cells (`age_s < 300`).

### 5.2 Live Page UI Surfaces

| Surface | New Visual Elements | What It Lets You See at a Glance |
|---|---|---|
| **`MapGrid.tsx` Canvas** (sub-toggles under `boat` pill: `ai` on by default, `sectors` optional) | **1. Particle Clouds & Velocity Vectors:** Translucent weighted particle dots + mean velocity arrow (`15 s` projection) & CPA marker per Spyglass ship, replacing static arc midpoints when tracked.<br>**2. NPC Threat Geometry:** Port/starboard broadside arcs (`coral`) on hostile NPC ships vs. thin passive ring (`slate`) on fisherman ships.<br>**3. Orienteering Tour & `LureAndReturn` Loop:** Numbered tour badges (`1 -> 2 -> 3 -> Crate`) or dashed amber decoy-kite loop (`graze -> kite -> opposite standoff`).<br>**4. Kinodynamic Pose & MPC Fan:** Ghost `5x13` hull outline at the target rail-aligned pose; bright cyan chosen `4.5 s` MPC rollout + faint rejected collision/VO branches; green **Safe-Harbor Dominance** corridor during evasion.<br>**5. Swept Water & Sector Heatmap (`sectors` pill):** Cooled tint over water swept within `5 min` + `256x256` Thompson-bandit EV / PK-risk grid. | Why the ship chose a path, where hidden Spyglass ships actually are and which way they're moving, how an NPC lure or rail-masking standoff is lined up, and which ocean regions have been swept. |
| **`ShipPanel.tsx`** (works in both manual & runner play) | **1. Enriched Spyglass Contact Rows:** Chips for **Inferred Infamy** (`INF >= 8?` red/orange badge when `D > R_player * Wake`, `30+` red), **Hull Speed/Wake** (`6.25/s` vs `4.2/s`), **Kinematics** (`-5.8/s CBDR` danger badge vs `+2.1/s away`), and **`PASSIVE`** tag on non-hostile NPC ships.<br>**2. Pending Salvage & Hold Value Row:** `salvage` count/est. gp alongside Hold items/doubloons.<br>**3. Fray-Reset Indicator:** Live `fray <Ns>` chip beside `repair` highlighting free pre-expiry repair windows (`#17464`). | Instant threat read on whether an Orange contact is a `0`-Infamy slow PvM Galleon or a closing `12`-Infamy Small Dragonship pirate. |
| **`ShipPanel.tsx`, spot skill** | Spot skill against the 205 target as a bar made of its parts (skill, links, tier, ship, Fortune, net), old readings dimmed; a badge when the Harvest tier is full; the net's leather and uses left | How close Logan is to no small fish, and which part would move it most |
| **`FishingJobPanel.tsx`** (active runner / `--dry-run`) | **1. Utility AI Decision Bar Chart:** Top-3 competing actions with live `gp/s` scores and active hysteresis tag (e.g., `FishSpot: 38.4` vs `LureOffSpot: 24.1` vs `Crate (DTF): 16.0`).<br>**2. Dynamic Banking Meter:** Progress bar of `V_hold` vs. live `V*_crate(pos)` (`"Bank at ~6.5 nets (dock 34s)"`) + `V_salvage` status.<br>**3. Tactical Sub-Status:** Active helm MPC command, threat tier (`Bow-Ready Watch` vs `Safe-Harbor Sprint (+13s margin)`), and tour leg (`Spot 2 of 3 -> Cambria`). | Transparent view into the AI's economic reasoning—no black-box state jumps. |

---

## 6. Phased Implementation Plan

Every phase is self-contained, ships with its own deterministic tests + **matching Viz Live UI slice**, and is gated by simulator/replay metrics before moving to the next phase.

### Phase 1: Fast Ocean Digital-Twin Simulator (`harness/sim/ocean.py`) — done 2026-12-31
* **Result:** 50 voyages of 60 minutes in about 85 s (163x real time a worker) with the unmodified runner. How it works and how close it is to live: `docs/SIM.md` "The ocean".
* **Baseline, an hour at sea:** 13.2 special nets caught (12.0 banked), 14,400 gold and as many doubloons, 19.6 spots, Hull 2,574 lost, 112 helm stalls, 6.5 evasions, all of them false (no player ship in these voyages is hostile). **13 of 50 voyages ended badly:** 5 deaths, 2 sinkings, 6 given up as stalled.
* **What lost those voyages,** found by fixing it in the legacy runner (the last change it gets), each step on the same 50 seeds:

  | Legacy runner | Lost | Stalls an hour | Nets banked an hour | Hull lost an hour |
  |---|---|---|---|---|
  | as it was | 13 | 115 | 12.0 | 2,639 |
  | + remembers refused directions | 13 | 23 | 12.1 | 2,753 |
  | + knows its exact room, turns beside ships, breaks out past a ship that pins it | 4 | 246 | 15.2 | 1,527 |
  | + threads tight water with the exact hull | 3 | 1 | 15.3 | 1,273 |
  | **+ main's fixes of 2027-01-01** (dodges at 25 tiles, remembers NPC ships; cannons at the measured 21) | **1** | **1** | **14.2** | **1,036** |

  Being stuck alone was not it: curing the stalls saved no voyage. **Lying still under fire was.** With shore behind it and an NPC ship in front, the escape planner found no way out, or one a few tiles deep, and the ship waited there to be shot. Lessons for the new runner: an escape that ends within an NPC ship's reach is none; going past costs a volley or two; a bow never turned means half speed. **The last row is the number to beat.**
* **Ready for the new runner:** `harness/hull.py`: our hull's exact room to move and turn against land, hulls and props (`HullRoom`), and the quickest way through tight water (`thread`).
* **Goal:** Offline maritime testbed, at least `100x` real time per worker (the dungeon simulator runs at 75-115x), confined via `cpu_budget.confine()` (`AGENTS.md`) and calibrated from captures `20261230_173243`, `_181501`, `_205751`, `_215327`, `_233551`.
* **Files:**
  * New `harness/sim/ocean.py` & `harness/sim/ocean_run.py` (or `--scenario ocean` integration): simulates `map0.uoo` coastlines + `x = 4699 <-> 31` wrap, `0xF6` ship kinematics (`16 cs` fwd / `32 cs` strafe, Sail-damage speed scaling), `0x1D + 0xF3` 90-degree turns, `6.0 s` `0xAC42384C` Spyglass gumps (with exact Wake Scalar `#11871` and `+10t/Infamy` `#12535` detection rules!), Fishing Spot net throws (`3.55 s`), sea-monster spawns (termites, serpents, leapers, Castaways), roaming passive & hostile NPC ships (classes, speeds and fire as measured in section 2.0, cannon range a swept parameter, `#7229` ramming), and scripted PK hunter archetypes (stealth 0-Infamy Small ship, 15-Infamy Medium hunter, harmless 0-Infamy PvM Galleon).
  * New `harness/test_ocean_sim.py`.
* **Acceptance Gate:** Unmodified current `FishingLoop` runs 50 simulated 60-minute voyages in under 5 minutes on upper-chiplet workers, establishing baseline `nets/hr`, `gp/hr`, `hull_dmg/hr`, `stalls/hr`, `false_evades/hr`, and `sink_rate`.

### Phase 2: Spyglass Particle Filter, Infamy/Hull Threat Classifier, Passive NPC Filter, & Live Radar UI — done 2027-01-01
* **Result:** `harness/ocean_belief.py`, `harness/fisher.py`, the `fishing_throws` table, `GET /api/ocean/belief`, and the Live page's clouds, courses, threat chips and spot-skill bar. The same answer serves manual sailing and replays. `harness/sim/belief_grade.py` is the gate.
* **Where things are,** median error in tiles against the simulator's true places (six voyages):

  | Searches seen in | Fishing Spot | NPC ship | Legacy reading (spot / NPC ship) |
  |---|---|---|---|
  | 1 | 31 | 34 | 32 / 36 |
  | 2-3 | 11 | 14 | 26 / 31 |
  | 4-7 | 2.3 | 4.2 | 21 / 25 |
  | 8-15 | 0.7 | 1.9 | 19 / 24 |
  | 16 and more | 0.2 | 0.4 | 14 / 25 |

  The worst tenth stays 25-30 tiles out up to the 15th search: sailing along a contact's line says nothing new about it. The cloud's spread shows this, and the new runner should sail so as to learn. Live, 208 spots were 1.4-4.6 tiles from where their props then showed (after one search 7.9).
* **Player ships gain less,** for they move: 15 tiles out against 17 after 4-7 searches, 6 against 13 after 8-15, on few ships (20). Their distance is exact all the same, and that, their hull and how fast the distance closes decide who is dangerous.
* **Who is dangerous:** of 33 player ships in the captures 9 are called so, where the legacy rule flees all 33; of 29 simulated passers-by 1; of 12 simulated hunters all 12, at their first search. Every galleon and carrack row gives Infamy 0, the large dragonship 7. No tradesman is passive.
* **Throws:** 1,845 in the five captures, which had grown since section 2.0 counted 1,675. The profile reads 181.8 / 191.8 at the end of `20261230_233551`, and 182.8 / 192.8 once the Harvest tier went to 4. The ship's bonus was first read late in the fourth capture, so 1,127 earlier throws have no known skill and are left out of the fit, which puts the end of small fish at 197.5.
* **Goal:** Turn quantized 6 s Spyglass wedges into tracked velocity vectors, inferred Infamy, tiered Orange threat posture (`Evade` vs `Bow-Ready Watch`), passive NPC ship filtering, and negative-coverage sweep memory—and render all of it on the Live page.
* **Files:**
  * New `harness/ocean_belief.py`: `ShipParticleFilter` ($K = 48$ water-constrained particles, JPDA association, negative visual culling, CBDR/CPA calculation), `infer_min_infamy`, `hull_kinematics_table`, `is_passive_npc_ship`, and `CoverageGrid` (`16x16`-tile `last_swept_t` array + online Spyglass hue learner).
  * Nothing in the legacy runner uses it. Until the new runner sails (Phase 3) the belief is fed from captures and from the simulator, whose ships' true places grade it, and by the viz server while anyone sails.
  * `viz/src/boating.ts`, `viz/src/types.ts`, `viz/src/components/ShipPanel.tsx`, `viz/src/components/MapGrid.tsx`: add shared hull/wake/Infamy math, `INF >= N` + `CBDR` + `PASSIVE` chips in `ShipPanel`, and particle cloud + velocity vector + passive/hostile NPC ring rendering on `MapGrid`.
  * Parity fixture update in `harness/testdata/boating_gumps.json` (= `viz/src/fixtures/boating_gumps.json`) + `harness/test_ocean_belief.py` + `viz/src/boating.test.ts`.
* **Also here, because every later phase learns from it:** `harness/fisher.py` (`FisherProfile`, the spot-skill formula, the outcome fit), the `fishing_throws` table, and the spot-skill bar. The new runner writes the throw rows once it fishes. A backfill script reads the five captures into the table.
* **Acceptance Gate:** The backfill gives 1,675 throws and the small-fish rates of section 2.0. `FisherProfile` gives `181.8` / `191.8` on the last capture. Replaying the 29 sightings of section 2.0, every galleon and carrack row infers Infamy 0, the large dragonship infers above 0, and the number of evasions (29 today) is reported per rule. No tradesman ship is ever classed passive. In the simulator, against the ships' true places: the track's error against the wedge midpoint's, how soon a hunter is told from a passer-by, and how many harmless ships are called dangerous.

### Phase 3: 4-Heading Kinodynamic Lattice A\*, Rail-Aware Goal Poses, & 11-Action Discrete MPC Helm — done 2027-01-01
* **Result:** `harness/ocean_pilot.py` (the helm) and `harness/loop_ocean.py` (the runner's first version). `ocean_run.py --runner ocean|legacy` sails either on the same seeds. An hour at sea:

  | 50 voyages, seeds 1-50 | Legacy | New |
  |---|---|---|
  | Voyages lost | 0 | 0 |
  | Special nets banked | 14.5 | 18.3 (standard error 0.5) |
  | Spots fished | 20.9 | 26.4 |
  | Gold, and as many doubloons | 15,500 | 19,000 |
  | NPC ships that came for us | 14.8 | 3.5 |
  | Volleys taken | 3.6 | 1.3 |
  | Hull lost, of it to cannons | 864, 146 | 948, 54 |
  | Evasions, all from harmless ships | 5.5 | 2.4 |
  | Helm stalls | 0.23 | 0.14 |
  | Ship moved again for a corpse out of reach | 1.4 | 1.6 |

  On seeds 51-100 the new one banks 17.8. With three hunters an hour both still lose most voyages (18 of 24, the legacy runner 20 of 24): that is Phase 4.
* **Hull lost an hour is up, and it is not the sailing:** cannon fire is down by 63 %. The rest is termites gnawing at the ship while it fishes, the same per spot as before, and there are more spots. Per net banked it is 52 against 59. Killing termites sooner is Phase 6.
* **Not met of the gate below:** less Hull lost (see above), and corpse close-ins near zero (Corpses are approached the legacy way; the whole of it takes 1.6 % of the time at sea). No Dockmaster was out of reach in either batch.
* **How it differs from the plan below, and why:**
  * **No lattice over the whole ocean.** A diagonal tile takes as long as a straight one and the bow's three directions are all at full speed, so in open water facing decides little: `ocean_pilot.time_to` is exact there without a search. Facing matters in tight water, and there `HullRoom.thread` searches every tile and facing with the exact hull. The 4-tile router stays for the long way, on a map that leaves out water our hull has less than a quarter of a cell to lie in (`OceanMap.for_hull`).
  * **No facing in the goals.** A berth 8-12 tiles from a spot reaches it whichever way the ship lies. Only its place is chosen, by how soon it is reached and how far it is from hostile ships (`_lie_at`). Corpses and Castaways are still approached the legacy way, docks by the legacy's approach point, reached to 2 tiles.
  * **No broadside cones.** No capture shows that NPC ships fire only abeam; their reach is a square of 21 tiles.
  * **The helm weighs the ten moving commands,** each held for 0.55 or 1.6 s and then followed by any of the ten. `[Stop` is given only at the end of the way or where no tile is free. A tick of it takes 3 ms (99 of 100 under 10 ms), the whole tick 4-5 ms (99 of 100 under 70 ms, the longest 0.2 s). Its cost to go is sailing time over the waypoints, as there is no lattice to ask.
  * **Damaged Sails:** the helm and every sailing time use our own speed, read from the last step bow on (`_note_step`, `Pilot.slow`); going sideways or astern is taken to slow by the same share, turns not at all (user 2027-01-01; until then only flights and the lure used it).
    * *How much:* a player ship loses up to 25 % of her speed as Sails near 0 (patch of 2020-05-12, know #8401). Live, a step took 15 hundredths of a second down to 92 % Sails, 16 from there to 77 %; on 2026-12-30 17 at 76-62 %. The simulator does the same (it had 30 %, a guess).
    * *At exactly 0 %* the user believes the ship is dead in the water. No source found says so or denies it, and no capture shows it: on Phase 7's list.
    * *Below 33 % Sails or Guns* a player ship may board us (know #11885), the likelier the lower. The repairs of a chase reckon with it, and the simulator's hunters do board (Phase 4).
  * **Lawless water has no extra cost yet:** it comes with the sector data in Phase 6.
* **What a short look ahead gets wrong,** each found by a voyage that lay or circled somewhere for half an hour (`harness/test_ocean_pilot.py` keeps them):
  * Risk priced above a second's progress makes the ship wait for ever where its route passes a hostile ship. The router decides whether to pass, the pilot only how. The same goes for two ships' risks added up, and for a cost paid once (waking a ship) that waiting puts beyond the horizon: what the rest of the way will wake is part of the cost to go.
  * A command that could end the look ahead anywhere on its way ended it before the risk. It may end early only near the berth.
  * A plan made afresh every tick puts its next turn off for ever. The plan in hand keeps its switch time and is dropped only for a clearly better one.
  * The look ahead must reach past what it sails: waypoints by distance, not by number, and a second command that may end early.
  * Land just past the horizon is news every other tick. With no progress for 4 s the ship follows an exact thread instead.
* **What only shows live or in rare cases,** found in review:
  * A harvest captcha stops the ship whatever it was doing, so a ship on patrol with an NPC ship coming lay under its guns until the solve. Held by a captcha it now runs, as it does from a spot.
  * A Spyglass page with one or two rows can read the same after 36 tiles of sailing (a ship that keeps up with us; a contact far to one side, as distances go by the larger axis). Taken for a page sent again on a click, it lost the track of a pursuer. Such a page is a new search when a search was due.
  * The Hull is read off a hotbar that comes every 3 s. Hull lost to a termite, dead by then, made an enemy of the fisherman ship beside us for the rest of the run.
* **What lost or trapped ships:** NPC ships measure their reach by the larger axis, so its corners are 34 tiles off; a ship that lies in a pier's gap with an NPC ship coming has to turn back; a route that treats another hull as a 22-tile wall finds no way out of a bay and lies under fire.

* **Goal:** Time-optimal routing in $(cx, cy, \text{facing}, t)$ with `5x13` directional clearances, lawless-water cost, predicted NPC broadside/wake tubes, opposite-side spot standoffs (**Layer B**), proactive polygon-sweep MPC steering, and Live route/MPC visualization.
* **Files:**
  * `harness/ocean_nav.py`: bump cache to `v3` (`clearance_ns`, `clearance_ew`, `clearance_rot`, `lawless_cost`); add `route_kinodynamic` over `(cx, cy, facing)` with true `6.23 / 3.05 t/s` + `1.1 s` turn costs, time-projected NPC broadside/wake costs, and `rail_goal_poses` (for spots, corpses, Castaways, and Dockmasters, maximizing hull distance from nearby hostile NPCs).
  * New `harness/ocean_pilot.py`: the new runner's helm, 33 short-horizon rollouts over `4.5 s` with `hull.HullRoom` for collisions and Velocity-Obstacle CPA scoring. The legacy `BoatHelm` stays as it is.
  * New `harness/loop_ocean.py`: the new runner's first version, which sails, fishes, fights, loots, crates and docks with the legacy's working parts behind the new belief and pilot. `harness/sim/ocean_run.py --runner ocean|legacy` runs either on the same seeds.
  * `viz/src/components/MapGrid.tsx` & `viz/src/components/FishingJobPanel.tsx`: render target `5x13` ghost hull pose and chosen/rejected MPC rollout trajectories under the `ai` overlay.
  * `harness/test_ocean_nav.py`, `harness/test_ocean_pilot.py` & `harness/test_loop_ocean.py`.
* **Acceptance Gate:** In the simulator, on the same seeds as the legacy runner's last row above: no more voyages lost, no more stalls, less Hull lost, and at least as many nets banked; corpse/Dockmaster close-in retries near zero; and spots with a hostile NPC ship `16-24t` to one side are safely fished from the opposite rail without luring or skipping.

### Phase 4: Pursuit-Evasion Safe-Harbor Dominance, Dead-End-Free Escape, & `LureAndReturn` Camped-Spot Kiting — done 2027-01-01
* **Goal:** get away from a player ship, by open water or into a dock, never into a bay; and draw a hostile NPC ship off a spot it lies on.
* **Files:** `harness/ocean_fields.py` (`Waters`: who is where first), `harness/ocean_lure.py` (`Lure`), `harness/loop_ocean.py` (`_evade_players`, `_flee`, `_run_for_dock`, `_start_lure`, `_draw_off`), `harness/test_ocean_fields.py`, staged hunts and lures in `harness/test_loop_ocean.py`, the map's way-out and drawn-off lines and the panel's sentence (`viz/src/fishingjob.ts`).
* **The race (`ocean_fields.py`).** On the router's graph of 16-tile blocks a flood gives the seconds from every ship after us to each block of the ocean, round the land and over the seam, and another from us only through blocks we get to before her guns do: our water (35 ms a plan, up to 0.2 s the first time a dock is thought of). Until a chaser is in view she is taken to go at her hull's own top speed with 15 % for upgrades, 6.5 tiles/s at most, and to have come straight at us since the search that showed her; in view, at the speed of her own steps. Our speed is read off our own steps too, so damaged Sails count.
  * *Open water:* each block is worth the time it keeps us out of their guns if we sail on and on, passed back layer by layer from the farthest. A bay ends and scores low by itself: no separate `openness` field is needed.
  * *A dock:* out of her guns as long as there is water of ours, then the shortest way; of all docks the one with the fewest seconds under fire, the docking itself counted.
* **The rule:** open water from ships slower than ours where we outlast them for 240 s (a galleon, a carrack); else the dock with the least fire on the way, however far; else the best open water. Another dock is taken only when it saves 10 s, and a ship found to be slow after all is outrun instead. A chaser that keeps its distance is a chaser for 60 s more, though it no longer closes.
* **How a flight ends:** with her still about, the ship is docked for good. Lost on the way for 6 s, the run goes on to the dock only with something to bank, and fishes on the way; with nothing aboard it is over. Lost by the time we lie at the dock, a Shipping Crate goes out and the voyage goes on. A ship slower than ours and more than 30 tiles off may only be passing by: the crate goes out and the ship lies at the Dockmaster to see, 3 minutes at most, and is docked when she comes or stays. So a passer-by taken for a hunter costs time, and a voyage only when she lies within 65 tiles of the dock for longer than that.

| Four hunters an hour, sim | Legacy | Phase 3 | Phase 4 as first built | Phase 4 reviewed |
|---|---|---|---|---|
| Voyages | 50 | 50 | 400 | 400 |
| Ship lost or Logan dead | 43 (and 1 crash) | 46 | 43 | 33 |
| The same per 100 hunters met | | | 8.1 | 5.3 |
| Special nets banked an hour at sea | 6.5 | 8.7 | 16.0 | 15.5 |
| Special nets banked a voyage | | | 5.5 | 6.3 |

  (Seeds 301-700 for the last two columns; on 301-500 alone 19 and 16 lost. The net rates an hour are the same within their error of 0.4; a voyage lasts longer, as fewer flights end in port for good.) Without hunters nothing changes: 50 of 50 docked, 18.4 nets banked an hour, none cut short by a flight into port. What is still lost are hunts by ships as fast as ours met 100 s and more from any dock: she sinks us in about 120 s, one repair counted. They show on the Spyglass only inside 50 tiles.
* **How it differs from the plan, and why:**
  * *No head start of 10 s asked for before running to a dock.* A small hunter is never outrun and sinks us in about 110 s. Of 200 hunted voyages 19 lost the ship when it always ran for a dock, 30 when the Hull had to be good for the fire on the way.
  * *The ship is docked, not only crated,* whenever a hunter is still about: beside the dock she is lost a minute later. Under 5 % Hull the crate is left out (20 % till 2027-01-01: docking empties the Hold, and a full one is worth more than the two seconds).
  * *No Sails-first repair.* Tried on the same 200 voyages: the same 19 lost, 16.14 nets either way. A hunt leaves time for one repair at most.
    * *Looked at again with boarding* (user 2027-01-01: being boarded is the end of a fishing run). The simulator's hunters now aim at Hull, Sails, Guns or evenly (shares of a volley, a guess) and board from 4 tiles below 33 % Sails or Guns (know #11885, #13941). All hunted figures above are from before that.
    * *Three rules for the one or two repairs of a chase,* `loop_ocean.HUNTED_REPAIR`. `today`: Hull below 85 %, then Sails and Guns below 75 %. `sails`: Hull only below 45 %, as players are said to do. `line` (`brain.repair_first`): Hull if it won't last till the ship is docked, else Sails or Guns, whichever is sooner at 33 %.

| Ships lost of 300, 10 hunters an hour (seeds 1001-1300) | `today` | `sails` | `line` |
|---|---|---|---|
| They hit everything evenly | 42 | 28 | 29 |
| They aim at Hull | 42 | 49 | 47 |
| They aim at Sails | 45 | 39 | 38 |
| They aim at Guns | 73 | 73 | 71 |
| All 1,200 | 202 | 189 | 185 |

    * Seed by seed `line` saved 41 ships and lost 24 others against `today` (p 0.05), `sails` 31 and 18 (p 0.09); the two are alike (p 0.7). **`line` is the default** (user 2027-01-01: "worth switching to now"). What it rests on is guessed, so real encounters may still change it: against a hunter that aims at Hull the old order lost fewer.
  * *No bonus for crossing a seam:* to the flood it is water like any other. Her Spyglass does not see over it (docs/NOTES.md "The seam"), so a pursuer should lose us there, but no capture shows one that did.
  * *No fields worked out once on load:* a dock's distances are kept from the first flight that asks for them.
  * *The bow is not turned ahead of time* (section 2, tier 2): a turn costs 0.7 s, and which way to run is known only when she comes.
  * *Hunters are not learned from* (which waters they come from): that is Phase 6's sector table.
* **The lure** (`--lure`, off by default, never tried at sea): round to the side away from the spot, into the ship's sight at 24 tiles, back off as it comes, out of its 28-tile leash, and to the spot's far side. It gives up when the ship does not come within 4 s (at anchor), is less than 0.7 tiles/s slower than we are, another ship is near, Hull is under 85 %, or a captcha comes up. It is thought of only when no other spot is known: it takes as long as most spots lie apart. Of 18 staged cases, a galleon at 6 places within 11 tiles of the spot and our ship coming from 3 sides, it was tried in 13 and the spot then fished in all 13, with 93 % Hull or more. In the other 5 the spot was never made for: a ship known to lie on a spot before we head for it keeps us away, lure or not. Weighing that is Phase 5's. In 50 ordinary voyages it was considered 5 times and refused each time (too fast, or not alone).
* **Simulator fixes it led to:** nothing is seen across the seam any more (a ship that crossed it behind us had no hull in the runner's picture), and the map's north and south ends stop a ship (till 2027-01-02: they are a seam).
* **What the review found and fixed:**
  * *The flight itself.* The guild house's own dock, beside which every voyage starts, was no harbour: its berth is 11.2 tiles from the Dockmaster and 11 were asked for. A dock without its Dockmaster was run for again every tick, until the ship sank beside it. A captcha stopped the ship 30 tiles short of the dock. A galleon coming on a slant read as 1.4 times as fast as it is, and drove the ship into port. A hunter that seemed to lie on a lake never came. An NPC ship by the dock turned the run back.
  * *The way.* The router's shortest way to a flight's end led through her guns where the flight's own did not. Near NPC ships and with her alongside a route still goes round them, now on this side, now on that. Leaving their reach and her hull out of the route was tried and taken back: as many ships were lost, and in 7 of 400 voyages ours was shut in between two hulls, against 3 as it is.
  * *Who is who.* A hunter that came into view beside an NPC ship was taken for it. A row of the Spyglass for a ship in view gave her hundreds of tiles a second for a moment. An NPC ship last seen moving was thought to sail on after it had let go, and one with a doubtful course was not kept asleep.
  * *The lure* lay down a tile short of the ship's sight and waited there until its time was up.
  * *False alarms.* From a galleon or a carrack that lay 45-70 tiles off a dock in a bay the ship was docked for good (1 of 50 voyages with 12 passers-by an hour, none now; the captures had 4 an hour).
  * *NPC ships, met on the way:* a castaway's delivery through a strait one of them holds is called off after four turns back, where the ship was shut in between it and the shore for half an hour; and a dodge keeps to its way out, which it changed with every plan.

### Phase 5: Dual-Utility AI, Multi-Spot Orienteering (PCTSP), & Separate `V_hold` / `V_salvage` Economics — done 2027-01-01
* **Goal:** which spot next, what to fish on the way, when to bank: decided by gold, not by fixed distances and counts.
* **Files:** `harness/fishing_brain.py` (pure arithmetic), `harness/loop_ocean.py` (`_pick_spot`, `_detour_s`, `_detour_pays`, `_needs_bank`, `_aboard_gp`, `_end_at_castaways_town`, `_throw_in_fight`), `harness/ocean_fields.py` (`sail_s`), `harness/test_fishing_brain.py`, staged voyages in `harness/test_loop_ocean.py`, the panel's bars and the map's numbered tour (`viz/src/fishingjob.ts`), `home_gp_per_hour` and `min_hits` in `harness/sim/ocean_run.py`.
* **What things are worth** (Outlands Discord trade posts of 2026, know #17490): a special net 8,000 gold, a doubloon 0.91 (the lowest offer to buy, user 2027-01-01; 0.85 in the batches below), a castaway brought home 20,000 `[INFERENCE]` (good contracts and upgrades sell for 100-800k, most for far less). A throw is worth 670 gold and an average second at sea 59: nets are nine tenths of it.
* **Tours:** the best order of up to 8 known spots by exact search (3 ms), each worth its ten throws less what its time earns otherwise; a spot not worth its time is left out and the ship searches on. The spot it is bound for is kept unless another tour is 20 % better. Ways round land come from the flood of Phase 4.
* **On the way to a dock or a castaway's town** a spot is fished when it is worth what it costs: its throws and its detour by water, at 59 gold a second, plus the risk to what is aboard, plus 5 gold a second for each castaway aboard `[INFERENCE]`. That is a detour of about 50 s with an empty ship, 30 s with 19 nets and a player ship about lately, 37 s with two castaways.
* **Banking:** the trip to the nearest dock pays from `sqrt(2 x rate x (250 + rate x detour) / loss)` of gold's worth aboard: about 10 nets for a detour of 20 s, 18 for one of 80 s; 5 and 10 for 15 minutes after a player ship came our way. A spot begun is fished out first, and with `--max-min` near its end no detour is made: the voyage ends at a dock anyway. The ship lost once in 10 hours is `[INFERENCE]`: no player ship attacked in 7 h of captures. `--max-nets N` is obeyed whatever they are worth, 8 too, so the fishing-shift skill's default command names none.
* **The end of a voyage with a castaway aboard** (time up, supplies low) is at his town, where that is at most 340 s farther than the nearest dock: docked anywhere else he is lost.
* **Nets through a fight.** Found on the way, and the largest gain: a throw costs Logan no shot. In five captures 245 throws were in the air between two of his shots at one monster, 2.18 s apart and as hard as the 1,407 without (know #17491). So the nets fly on while he shoots: with one monster up at most, his hits and the Hull at 85 % or better, no dock to go to, and not at a castaway's spot before he is aboard (the throw that fishes it out deletes him). The server takes no other item for half a second after a net, so a potion waits that long instead of being lost.

| An hour at sea, 200 voyages each (seeds 401-600) | Phase 4 | Phase 5 | Reviewed |
|---|---|---|---|
| Gold's worth that got home | 213,100 | 234,200 | 242,300 |
| Special nets banked | 18.0 | 20.8 | 20.2 |
| Spots | 26.4 | 31.7 | 30.6 |
| Throws | 272 | 323 | 311 |
| Castaways brought home | 1.71 | 1.30 | 2.05 |
| Hull lost | 921 | 1,081 | 1,140 |
| Hits Logan lost | 1,152 | 1,604 | 1,536 |
| Voyages docked | 200 of 200 | 200 of 200 | 200 of 200 |

* **Nets through a fight against none,** 100 voyages each: 248,100 gold an hour against 226,500; Logan's lowest hits of a voyage 51 % against 56 % in the middle, under 40 % in 11 voyages against 7. From 85 % instead of 70 % there are as many throws, 53 % in the middle, and 17 voyages in 100 turn home early for heal potions instead of 26. The simulator's Logan sails with 30: a live shift should carry 40.
* **With four hunters an hour,** 200 voyages each: 27 lost against 21 before the review, which is within chance (standard error 6.5), and 189,600 gold home an hour against 185,800. The 16 losses looked at were all to small and medium ships met 74 s and more from a dock.
* **What the review found** (2027-01-01), each shown first and kept by a test:
  * Castaways sailed about for an hour: every spot on the way could cost 300 tiles, measured from wherever the last one had led, and a voyage that ended docked at the nearest dock.
  * "On the way" was measured in straight lines: a spot over a headland read as 24 s and cost 230 s.
  * A dock was decided on in the middle of a spot, which was then found again "on the way" and begun anew, or sailed to once more though fished out.
  * The risk after a player ship was seen was set so high (one sinking in 25 minutes) that it contradicted the one in 10 hours: two nets were carried 100 s to a dock because a galleon had passed.
  * The tour that keeps the spot it is bound for was not always found; two spots equally far off counted as one place twice; Track was clicked again and again for a spot not taken; the Hold was still weighed full after a crate.
  * A heal potion within half a second of a net was refused and taken for drunk: the next was 10 s off. The simulator did not know that rule, and does now.
* **How it differs from the plan, and why:**
  * *No scoreboard over all actions.* Fights, loot, castaways at hand and supplies keep their fixed order: each is worth more than the 59 gold a second of anything else, and the safety rails must not be up for a vote. The choices that were open are scored.
  * *The castaway's town and the dock are no stops of the tour.* They are sailed to at once, with the spots that pay on the way: put into the tour they would come last for ever, for new spots keep turning up.
  * *`r_earn` comes from completed voyages on record, never from the voyage under way.* After two lucky sea serpents in the first five minutes, a within-voyage rate exceeds a spot's ~110 gp/s service rate and prices out every spot. Over 3,301 stored throws monster spawn share is flat across spot skill (9.1 % at 119-182 vs 9.9 % at 193-201, z = 0.64), while throws/hr varies across voyages (225-370/hr). `fishing_opt.live_rate` weighs completed `fishing` episodes (and `voyage-*` spans, 7-day half-life, market prices from `prices` when recorded) against a 3-hour prior at `brain.RATE` (~59 gp/s), clamped to 30-80 gp/s.
  * *`V_salvage` and two-operator banking (`plan_bank`: Crate-Only vs guarded Touch-and-Go, 2027-01-02).* Crew contracts (20,000 gp `[INFERENCE]`) and ship upgrades (40,000 gp `[INFERENCE]`) added to Pending Salvage (`"<N> Crew Contracts / Ship Upgrades added to pending salvage"`, ignoring the duplicate `*...*` Hold emote) remain at risk until `Dock Ship`, which wipes the Hold unless a Shipping Crate goes first and imposes a 60 s relaunch cooldown (know #15969, #11892, #17537). `brain.plan_bank` weighs `crate` at the nearest friendly dock (`1.5 x T_sail + 20 s`) against `tng` at the best guarded dock (`allied_dtf_gh`, `pub_shelter_island`, `pub_prevalia_south`, `pub_terran`, or any dock where `500112` fired within 20 tiles: `1.5 x T_sail + 80 s`, `95 s` at DTF for Eject + walk), requiring both total risk `V_hold + V_salv >= tng_at` and incremental salvage `V_salv >= salv_inc_at` when a Crate stop already pays. Voluntary Touch-and-Go waits for any live Castaway aboard to be delivered first (docking with one aboard loses him), skips the 3-minute PK `_wait_ashore` when no player ship is in view, and does not spend the once-a-voyage PK `_relaunched` cap. Shown as a `salvage` bar in `FishingJobPanel`.
  * *Ashore and out again* (user 2027-01-01: "Logan should only wait around in guard zones, DTF. If he docks somewhere outside those, he should recall home and start the next leg fresh"; `OceanLoop._sail_again`). Docked from a player ship, he waits at the DTF guild house or where docking brought "You are now under the protection of the town guards." (cliloc 500112 comes in the same second at Shelter Island and Terran, 17 tiles before the dock at Prevalia South; not at Saltshore or the Terran moongate; no list is kept). It counts only within 20 tiles of where it came: on the way in to Snake's Eye a ship crosses their border 26 tiles from the dock and leaves again, and the server does not tell of every leaving. After 3 min, the last 30 s of them without a player ship in view, he launches (the server wants 60 s), repairs at the dock up to 60 % Hull, and fishes on.
    * He goes home instead when he is hurt, she stays 10 min, less than 10 min of the voyage would be left (or `--max-spots`, `--max-crates` is reached), supplies or repair kits are short, no way leads to the shore, the launch is refused, or he was ashore like this once already in the voyage.
    * Anywhere else: the crate, docked, home, unpacked and resupplied, and the run ends; the Seer starts the next.
    * *What a docking and a launch do* (captures `20261230_181501` to `20270101_140933`): the server closes the ship's hotbars and the Spyglass in the same moment as the docking (15 of 15), so the second leg's startup opens its own; no docking with them open has been seen since the patch of 2027-01-01. At the guild house he stands at (4156,1425), inside, and leaves by Eject. The launched ship lies on the very tile asked for (18 of 18) and he stays on the shore until `[Embark`.
    * No dock is preferred for it: a fresh start from home costs about 6 min [INFERENCE] against 3-4 ashore, too little to run farther under her guns for.
    * 100 voyages with 4 hunters an hour (seeds 801-900): 29 went out again, 3 of those were lost later; 73 of the 100 ended docked. The crate under 20 % Hull or only under 5 %: the same endings, 82 % of the looted nets banked either way. After the review of 2027-01-01, with the way out of the guild house simulated (seeds 901-1000, 4 hunters an hour): 34 out again, 77 docked (73 before, within chance); without hunters 100 of 100 docked, as before.
  * *No `LureAndReturn` score:* it is off unless asked for.
* **Open:** in 2 of 1,000 simulated voyages without hunters an NPC ship pinned ours in narrow water for over half an hour, until its crew had killed Logan (seed 461 with other settings, at 3376,2991 and 3893,1380). That is the helm's (Phase 3), not a choice made here.

### Phase 6: Tactical Combat Micro, Fray-Reset Repair Scheduler, & Cross-Voyage Spatial Sector Bandit — done 2027-01-01
* **Goal:** fights that cost less, and an ocean known better with every voyage.
* **Files:** `harness/fishing_opt.py` (sectors, `plan`, learning from captures), tables `ocean_sectors` and `fishing_throws` in `harness/memory.py`, the runner's record (`_keep_log`, every 5 minutes and at the end) and its patrol (`_patrol_to`) in `harness/loop_ocean.py`, `ctl fishing plan`, `GET /api/fishing/plan`, the map's **sectors** pill (`viz/src/sectors.ts`), `harness/test_fishing_opt.py`.
* **The combat half was measured first, and none of it was worth building.** From the five captures and the simulator:
  * *No safe distance from a serpent.* Sea serpents deal 65 % of the damage Logan takes at sea (6,082 of 9,373 hits, by the swing before each; an expired Strength potion's 20 are no damage). One swims up to 3 tiles from him and bites from there: 327 of 427 bites were begun at exactly 3 tiles, 4 from 8 or more. Where he stands when it comes up makes no difference (first seen 2 to 12 tiles off, it cost him 42-83 hits either way), and nearly always it goes for him, though one of the crew is nearer in every other fight. It swims 3-4 tiles a second and no deck tile is farther than 2 from the rail, so a rail kept at 9-10 tiles lasts a shot or two. That it follows him along the hull is inferred: he never walked 4 tiles in a fight. In 3 of 143 fights it stayed 8 or more tiles off and bit a fifth as often.
  * *Boarders are the ones distance could help with.* What climbs on deck reaches 1-2 tiles and deals a quarter of the damage, about 240 hits an hour. That is some 3,500 gold of potions, 1.5 % of what an hour brings, and no capture shows whether they would follow a man who walks away: for Phase 7.
  * *The shooting order is right where it matters.* By harm a second over hits left (a hit at 15 gold of potions, a Hull point at 3): giant, colossal and plain termites, then serpents and the drowned, then the rest. `fc.pick_sea_target` has it so but for crawlers and crabs, which it puts before the rest and which belong last: 65 s of 5,086 s with monsters about had one beside something that should have come first.
  * *No NPC cooldown to outwit, but PvP salvos and post-fray boarding floors matter (updated 2027-01-02).* Without hunters the runner repairs ~0.9 times an hour in the simulator, its Hull never under 66 %. In the live carrack fight (`20270101_182223`, `docs/PVP_CARRACK_20270101.md`) three gaps showed: (1) once `_flight` cleared 6 s after the carrack left Spyglass, `_repair_at` reverted to `Hull < 85 -> Sails < 75 -> Guns < 75`, leaving Guns at 30 % (boardable `< 33 %`, know #11885) for 79 s while mending Hull and Sails four times; (2) 18.5 s before `"We're clear of the fray!"` she sailed for a new Fishing Spot at Hull 57 %, Guns 30 % on combat cooldown; (3) `repair_first`'s 0.7 kit-share waited for Salvo 2 instead of starting the 11 s repair cast on Salvo 1. Fixed: under active fire in a chase `repair_first` uses `HUNTED_REPAIR_SHARE = 0.35` (requiring actual damage `< 97 %` so out-of-range evasions never burn kits); out of a chase `boarding_repair` mends `Sails < 45 %` then `Guns < 45 %` before routine `Hull < 85 %` whenever `Hull >= 50 %`; hearing `"We're clear of the fray!"` clears any cooldown hold on `RepairClock` at once (`OceanSim` emits it at `fray_s = 60 s` too); and below `60 / 55 / 55 %` (`RECOVER_*_AT`, kits in pack) `OceanLoop` holds off new Fishing Spots and patrols clear water until mended back to `85 / 75 / 75 %`.
  * What did help in a fight, throwing on through it, is in Phase 5.
* **Sectors.** The ocean in squares of 256 tiles. A voyage leaves one row for each it searched: how much of its water the Spyglass showed, the spots found, the NPC ships and player ships that came for us. Rows are kept per voyage, so learning one twice changes nothing, and a capture of a voyage on record is passed over; their weight halves every 14 days.
  * *Is there anything to learn?* Yes. Sectors differ in Fishing Spots by about 36 % either way: the variance of their richness is 0.13 +- 0.04 between captures 4-24 hours apart, by which time the spots themselves have long changed.
  * *Spots come and go.* A spot fished out never came back to its place (214 of them, looked at again for up to a day). Half of those left alone were gone within 20 minutes or so, all of them after 6 hours. Water searched less than 20 minutes ago showed 0.1 new spots a sector, older water 0.5. So water searched again counts in full after 40 minutes; lingering in one place would otherwise make it look poor.
  * *How it is used:* a sector starts at the ocean's average, and searching that would show 8 spots there, the best fit, weighs as much as that start. Each voyage draws a value for each sector once (Thompson sampling), between half and twice the average, and less where player ships hunted us; the patrol counts the fresh water each leg would show by it. NPC ships are only shown in the plan: each is weighed when it is seen.
  * *What it brings:* nothing that shows. In two simulated campaigns (18 oceans as uneven as the captures', six voyages of an hour each on one store) the voyages after the first threw 5 +- 6 nets an hour more than the same ones without a store, of about 325. Knowing every sector's true richness from the start brought -3 +- 5, and counting it in the choice of spots as well -11 +- 7. A search shows two or three sectors at once, so what sets one apart is half gone, and patrols are 6 % of the time at sea. The record earns its keep on the map and in the plan.
  * *A hunt* is a flight of 35 s or more. In the simulator every passer-by was behind us within 30 s; counted from the first turn away, as at first, there were 3 "hunts" an hour and nobody hunting.
* **Throws.** Each is stored once, at the spot the net went to, with its outcome and the spot skill's parts at that moment (policy 5). The Mastery Chain and the ship's page are opened by hand only, so a voyage starts from the parts last on record. `python harness/fisher.py CAPTURES --db STORE` puts them there from captures.
* **The store is shared,** and a write can wait for another's. Under way each of the record's two writes waits 0.2 s at most and what isn't stored is stored the next time, and never while a player ship is after us; at the voyage's end it waits like any other.
* **`ctl fishing plan`** (reads only): the richest sectors with their uncertainty, a warning when a player ship hunted us within 400 tiles of the dock in the last two days (not 30 minutes, as planned: only our own voyages report hunters), the spot skill, where small fish ended by the throws on record, and the leather that would make up what the skill lacks: the cheapest a throw of those with a price on record (`ctl lumber price verehide GP`, a hide), else the plainest.
* **Left out, and why:** hunters by the hour of the day (no hunt is on record yet: a rate for each hour would be noise), the layer of recently searched water (the belief's own layer on the Live page shows what matters of it), sectors by catch quality or special nets (with the throws stored it can be asked of the data once there are some hundreds).

### Phase 7: Controlled Live Validation & Offline Parameter Calibration
* **Goal:** Settle the open server questions below and tune Utility/MPC weights against live telemetry.
* **Steps:**
  0. The gates above are targets, not predictions: the percentages in Phases 2-6 are replaced by simulator numbers once Phase 1 has a baseline.
  1. Run watched short live shifts (`--max-spots 1`, then `--max-spots 5`) with Viz Live `ai` overlay open to verify:
     * ~~Whether `0xF6` ship translation during `#11877` cancels an active Ship Repair (locking helm `[Stop` during repairs if so).~~ No: 10 of 10 live repairs completed while sailing 29-59 tiles (`20270101_182223`, including `21:14:28.6 -> 21:14:39.2` mid-chase; know #17493). Only player deck-walking cancels a repair (`FishingLoop._repair_at_work`).
     * ~~Whether a ship docked at a Dockmaster can be launched again on the spot.~~ Yes, 60 s after the docking (user's test, capture `20270101_140933`; before that "You have been onboard another ship too recently to launch another ship"). Afterwards damage is as it was, the crew has to be readied again and the Hold is empty (user): a Shipping Crate goes first.
     * Whether the ship can move at all with a hostile aboard: `#8425` says it should not. Evasion, strafing and sailing for a dock with a boarder all depend on it.
     * Whether NPC ships follow a lure, how far, and how far away their cannons still hit (Hull drops with no cannonball in view).
     * Whether a boarder on deck keeps after Logan when he stays 3 tiles from it (most reach 1-2), and what the shots lost to walking cost.
     * Whether the ship's hotbars read as before the client patch of 2027-01-01: no capture since shows them. On the first voyage Hull, Sails and Guns have to show on the Live page within a few seconds of the launch; and that the server closes them at a docking as it did (15 of 15).
     * Whether the ship still moves with Sails at 0 % (user: he believes not), and whether the Tillerman announces Sails or Guns below 33 %.
     * From any meeting with a player ship that fires, the user's own sailing too: how fast Hull, Sails and Guns fall (the Status hotbar every 3 s is in every capture), whether she boards, and at what percent. Then look at `HUNTED_REPAIR` again.
     * Whether a repair fired just before the fray ends also loses its cooldown [INFERENCE from `#17464`].
     * Whether higher spot skill brings more monsters, and so more Special Fishing Nets. To see a rise from 9 % to 12 % takes roughly 1,500 throws on each side, about 8 hours of fishing in all.
     * Capture any live green/red Spyglass rows into `boating_gumps.json`.
  2. Feed live voyage captures back into `harness/sim/ocean.py` parity calibration and run bounded CMA-ES / Bayesian tuning on `cpu_budget.cpus()` to lock final Utility & MPC weights.
     * **First live voyage, 2027-01-01 15:58-16:34** (capture `20270101_155009`, the user watching; four runs, for it was stopped or broke off three times): about 30 min at sea, 14 spots, 4 sea serpents, 4 special nets, 4,055 gold, 4,004 doubloons, a castaway brought to Anchor's Rest (one crew contract), one net worn out. One volley hit us (16:05, an NPC ship come up to the spot: Hull and Guns 3 points each), and Logan was at 93 of 120 hits or more whenever looked at (every 15 s). Simulated voyages bring 20 nets an hour: 4 in about 140 throws is under half of that, within luck for one voyage, so the next ones have to tell.
       What it showed and what was done: (1) houses stand in the water and no map has them (now solid, by their own tiles); (2) a barrel on a houseboat passed for a spot's prop (props lie within 8 tiles of the spot); (3) a crash at the castaway's second stop, and a crash now stops the ship; (4) a stranger's Dockmaster stopped her on the way (only the dock's own counts); (5) steering commands came to the loop's beat (now at a hand's pace, `ocean_pilot.HAND_GAP_S`); (6) the potions in a worn Potion Satchel were not seen; (7) the patch's new target cursor (docs/PATCH_2027_01_01_AUDIT.md).
       Answered: the hotbars, the Spyglass and its arrow read as before the patch. The guard zone by Anchor's Rest takes the castaway off at about (3794, 581), not at the dock.
     * **Second live voyage, 2027-01-01 17:04-18:06** (same capture, unwatched by the user for the most part; stopped once, 17:53, to put a fix in): 62 min at sea, 29 spots, 21 special nets, 25,165 gold, 25,355 doubloons, all home and stored: about the simulator's rate (20 nets an hour). A galleon was run from twice (seen 55 and 49 tiles off, no shot), the Harvest aspect was raised to tier 5 at the first spot. Two castaways were lost.
       What it showed and what was done: (1) he went round the mast for 113 and 70 s for a corpse no deck tile reaches, every tick's time used up by it (`_step_on_deck_toward`: no walk for what can't be reached); (2) the attack was said again every 2.58 s (once now, again when the swings stop); (3) the voyage ended by docking at the castaway's town, and no capture has one go home at a dock, only in the guard zone: it ends by way of that now (100 simulated voyages: 207 brought home instead of 163). Horseshoe Bay's landings are still a guess.
     * **Third live voyage, 2027-01-01 18:37-19:35** (capture `session_20270101_182223`, the whole hour, no restart): 32 spots, 22 special nets home, 45 kills, no evasion, no stall. Banked at Terran on the way (138k aboard). Of two castaways one went home in Terran's guard zone ("Thank the gods, I've arrived home!", 19:16:11, ship at 663,1553; its crate at the dock 8 s before had not done it); the other, for Andaria, was lost: too far round at the end.
       The attack is said once a monster now, steering is at a hand's pace, and nobody went round the mast.
     * **The aspect's level at home** (user 2027-01-01): with the level's XP full and no cores and distillations in the pack, the voyage ends at a dock, and at home, after the dropoff, `OceanLoop._raise_at_home` takes what the Aspect Mastery menu asks for ("2 + 1" under the XP: cores, distillations) out of the aspect item tome (`aspects.take_from_tome`) and raises the tier. Looked at before every launch from home too. A tome short of them: said in the log, and that voyage isn't cut short for it.
     * **Fourth live voyage, 2027-01-01 19:49-20:13**: Harvest's level filled at 20:07:43 after 10 spots (9 nets); home, 3 cores and 2 distillations out of the tome, tier 6 at 20:14:18. On the way to Cambria's guard zone a galleon was evaded twice, then she ran from a medium ship for Shelter Island, lost her at 20:12:41 and docked there for good: both castaways lost.
       So a chase that is over on the way to a dock no longer ends the errand (user 2027-01-01): `_end_at_castaways_town` weighs the way anew, `ERRANDS_RESUMED_MAX` times a voyage. In 100 hunted simulated voyages (seeds 2001-2100, 4 hunters an hour) it never came up: same results with and without; the test is the live case. Lost only once she lies at the Dockmaster, the ship is still docked for good.
     * **Castaways go straight to where others went home** (user 2027-01-01: "when taking a castaway to anchors rest the runner always tries the north side first"; `harness/castaways.py`). The dock was the first stop for every town and has brought nobody home; at Anchor's Rest all three arrivals on record lie within a tile of (3795,582), 2.5 min round the island from the dock tried first. Now the nearest place that has worked, then the guesses, a dock only where nothing is known. Every arrival and every stop that failed is kept (`castaway_landings`), a guess that fails once is dropped. 100 simulated voyages (seeds 3001-3100): 208 home instead of 193, 19.9 nets an hour instead of 20.1. Live the same night: Terran, 39 s after the course was set (21:15:41).
     * **Where the ship lies is water** (`OceanLoop._open_under`). Live 21:10:29 she overran a turn by a tile or two on to two shore tiles the map has as land and the server does not mind; with them under her no move "fitted", and she lay there, saying nothing, till a `[Backward` from the game client moved her at 21:14:25.1. A player's carrack had found her by then: Hull 57 %, Guns 30 % before she was away. That fight, shot by shot, with what the simulator has wrong about hunters: docs/PVP_CARRACK_20270101.md.
     * **A wall the map doesn't have** (`SERVER_WALLS`): at 21:23:44 the server let her no farther west than bow 3720 off Anchor's Rest, over an undersea passage, and the run ended "stuck at sea". Marked; she docked by the east at 21:29:46.
     * **After that fight** (user's choice of three, 2027-01-01):
       1. *Boxed in, she tries anyway* (`Pilot._try_anyway`): with no move that fits for 1.5 s each of the eight directions is said in turn, the way she came first, and the server refuses what it must. A refused try is no stall, and does not shut that way once a gap opens.
       2. *Stuck with a player ship about, the user is called* (`OceanLoop._call_if_stuck`, `alerts.mayday`, a rising siren): under way for 6 s without getting 3 tiles, and a player ship that is no friend's on the Spyglass, at any distance. Again every 15 s; one urgent juncture (`stuck_near_player`). In 100 simulated voyages without hunters it never sounded.
       3. *The simulator's hunters fire as she did* (ocean.json `hunters.salvos`; `--hunter-fire volley` for the old guess), by cannons a side, and a carrack is among them. 200 voyages, 4 hunters an hour, seeds 4001-4200:

          | | docked | boarded | sunk | Logan dead | nets an hour |
          |---|---|---|---|---|---|
          | the old guess | 158 | 23 | 13 | 6 | 15.2 |
          | salvos | 149 | 48 | 0 | 3 | 14.6 |

          Boarding is the danger, not sinking: a salvo takes Sails and Guns under 33 % first. Tables above with hunters are by the old guess. `logan_dps` and `give_up_s` are unchanged: one fight is thin.
     * **Getting away from a ship alongside** (talked over with the user, 2027-01-01). 13 starts with the hulls 1-2 tiles apart, from all sides, and the place of the live attack; a fight is lost when she is boarded, sunk or Logan dead within 75 s:
       1. *Open water from a slower ship even at our side* (`Waters.flee`: with no water we have to ourselves, what is away from her). It ran for a dock before. At the live place 12 of 16 fights were lost, now 0 of 16; elsewhere 8 of 192, now 5.
       2. *Choice inertia* (the user's idea; `ocean_pilot.INERTIA`): in such a flight, within 20 tiles of her, another plan has to be 10 % better. Lost of 312 at 0 / 5 / 10 / 15 / 20 / 50 %: 5, 6, 2, 11, 26, 35. Farther off it does harm (a slow galleon was not shaken off: a course a little wrong was never given up), and so it does on the way into a berth.
       3. *Sargasso* (`OceanLoop._entangle`) at a ship as fast as ours, within 12 tiles. Measured by the user live at 22:30:47 and 22:34:43 (know 17542): a hull that touches a patch sails at a quarter of its speed, ours too, and the helm keeps off the patches it sees. Against small and medium ships alongside 8 of 156 fights boarded instead of 52. It has one clock with Mariner's Fortune, which so waits while a player ship that is no friend's is on the Spyglass; fishing without hunters stays at 20.0 nets an hour.
       Whole voyages, 4 hunters an hour, seeds 4001-4200: 157 of 200 docked and 41 boarded; without Sargasso 143 and 53; before all three 149 and 48. Each step is within chance (standard error 6 voyages); most hunters there are met far off, where none of the three acts.
       *Tried and left out:* telling the helm's short look-ahead of the hunter's guns and course. It lost more fights (14-20 of 192 against 5). Turning first is not a rule: the helm weighs it against backing out, and the server refuses a turn into her hull.
     * **The Hold is filled under way** (user 2027-01-01: "the runner blocks while Logan is moving loot to the hold, but it can give sailing commands while it does that"). In the third live voyage 258 s of the hour went to it, 0.92 s an item, 158 s of them right before sailing on. All 66 of the user's own drops into the Hold from a moving ship were taken. At a spot the loot now stays in the pack (`OceanLoop._organize_loot`; a heavy pack and a dock don't wait), he steps to the hatch as the spot is fished out, and under way one item a tick goes in (`_stow_under_way`) with 16 tiles of water round the ship, no hostile ship within 45 and more than 24 to go. 100 simulated voyages (seeds 3001-3100): 326 throws an hour instead of 304, 22.1 nets instead of 20.0, all docked, no more moves refused.
       Live the same night (62 minutes, 17 nets): all 24 loads went in under way, none with the ship lying still.
     * **A patrol leg needs a route, not only connected water.** Live 2027-01-02 00:18:38-00:23:09 she lay off Anchor's Rest without a word. All the water near had just been searched but that west of the bay, behind `SERVER_WALLS`, which `OceanMap.reachable` knows nothing of; the two best places lay there, and the picker passed over only the one tried last. `_patrol_to` now takes the best place a route leads to, and says so (`stuck_at_sea`) when there has been none for 20 s.
     * **Only what our own net brought up is fought, and what comes aboard** (user 2027-01-02: "if a mob didn't spawn from our fishing net we don't need to fight it"). In one voyage a gargoyle on a beach at deck height, a troll that healed as fast as he shot it and a reaper (5,000 hits, 646 gold) held the ship for five, four and eight minutes. The game says "Something emerges from the water!" with each spawn: in capture `20270101_182223` all 157 monsters of ours that he attacked were first seen within half a second of that line and 13 tiles from him, and the 6 others at 18 tiles, as the ship came up to them (`OceanLoop._ours`). One of those others that hurts him at a Fishing Spot is sailed away from.
     * **A spot on the way has to be nearer the goal than we are** (user 2027-01-02: "it keeps noticing fishing spots, each further away from Terran than the last"). A detour was priced from wherever the ship lay, so each of a row was worth its 17-40 s and together they led from 248 tiles off Terran to 780 in 35 minutes, the castaway still aboard. `OceanLoop._detour_s` now takes only a spot that leaves at least 5 s less of the way and makes good at least half of the sailing to it (`NEARER_S`, `NEARER_SHARE`), on the way to a town and to a dock alike. 100 simulated voyages (seeds 3001-3100): 2.24 castaways home an hour instead of 1.80, 20.8 nets instead of 21.7, all docked.
     * **Pending Salvage pays for a Touch-and-Go by itself** (user 2027-01-02, after Prevalia 03:11:27: "should the runner have done a touch and go"). `plan_bank` asked for one only once Hold and salvage together passed 80,000-150,000, or when a crate was due; a crate saves no salvage, so after one even three contracts stayed at risk. `BankPlan.salv_at` weighs the salvage alone: 32,000 within 15 minutes of a player ship, 68,000 otherwise, with 45 minutes to go beside a guarded dock. The single contract of that evening stays below it: the stop costs 85 s, some 5,000 gold. An upgrade is reckoned at 50,000 now (user; know 17546).
     * **The sea goes on over its north edge** (built 2027-01-02, branch `north-seam`). What happened first: on 2027-01-02 02:12:33, bound for Outpost off Winter Harbor, she came to y 30 and was carried to y 6111, into water the runner had no map for. She crossed four times till 02:13:58, and from there it took itself for boxed in. Stopped, sailed back by hand and left lying off Winter Harbor, she had an NPC blood ship alongside within a minute: Logan died at 02:14:28, and she was sunk at 02:15:50. A ship without a runner at the helm is never left lying. For a day rows 0 to 30 were no water to the runner. Now:
       1. *The sea is a torus* (docs/NOTES.md "The seam"): 4668 tiles round east-west, 6081 north-south. `ocean_nav` has the map down to the seam, and every distance, direction, route, flood, track and hull goes the shorter way over both (`ocean_offset`, `OceanMap.place`). South of y 4128 (`SOUTH_Y`) it is open water, without a dock or a guard zone: the far side. Outpost from Winter Harbor is 1,480 tiles so, 2,840 round the land.
       2. *The Spyglass sees over no seam*, neither this one nor the east-west one. What was seen before a crossing stays believed (it was thrown out by the first search after it), and a patrol leg by a seam is worth what one side of it shows.
       3. *What crossing costs a route.* `SEAM_COST` 8 cells (5.5 s): what was in view is gone, the next search is up to 6 s off and the Hold has to be opened again. `SEAM_MARGIN`: the three rows on either side cost like a shore's, or a ship sent along the edge strays over it and back. On the far side a cell costs 10 % more (`FAR_COST`) in haste, that is in a flight, a dodge, or on the way to be docked for good; else twice as much (`loop_ocean.UNFISHED_COST`), for on our side the way to a town is fished as it goes and there it is not. At 10 % for all, 29 of 200 simulated voyages crossed, a third of them to sail the whole far side (340 s), for a castaway or a dock, and got 18.0 nets an hour where they had got 20.2; at the double price 23 crossed, for 22 s each on average. NPC ships weigh there as anywhere.
       4. *Escapes* go over it where that gains: an end on the far side is worth 15 s less (`ocean_fields.FAR_END_S`; 5.5 s in a dodge, `DODGE_FAR_S`), so that with as good a way on our side she stays.
       5. *Nothing is fished there:* no Fishing Spot, patrol leg or stop on the way is picked south of y 4128, and what is found there goes into no record. A ship that is there all the same, by the user's hand or a flight, sails to the nearer border first (`OceanMap.ways_home`).
       Simulated, on the same seeds (the old runner once in the simulator as it was, once in one whose Spyglass is as blind over the east-west seam as the real one; the new runner in that one):

          | | boarded | dead | nets banked/h | throws/h | castaways home/h |
          |---|---|---|---|---|---|
          | 200 voyages, seeds 3001-3200: old | 0 | 0 | 20.07 | 307 | 2.24 |
          | old, true Spyglass | 0 | 0 | 19.89 | 305 | 2.06 |
          | new | 0 | 0 | 20.28 | 305 | 2.23 |
          | 500 with `--hunters 2 --player-ships 8`, seeds 5001-5200 and 6001-6300: old | 53 | 1 | 16.78 | 280 | 1.62 |
          | old, true Spyglass | 67 | 2 | 16.20 | 276 | 1.57 |
          | new | 61 | 0 | 16.81 | 274 | 1.60 |

          None sunk, none crashed. Of the 700 new voyages 71 crossed the north seam, 173 times, 79 minutes over there in all; 68 of them docked, and 3 were boarded by a hunter.
       Only a live voyage can show whether an NPC ship or a player ship comes after us over the seam (in the simulator they do).
     * **Bosses are kept clear of** (2027-01-02, after The Insatiable Maw at 03:58:04: it came into view at 18 tiles, the ship sailed right over it and fished beside it till a quarter of the Hull was gone). In view (`[Mini Boss]` over its head) it is a hostile ship to the pilot and the dodge (`OceanLoop._note_bosses`); where it was last seen no Fishing Spot within 60 tiles is taken for 20 minutes, and routes give the place the same berth. The Spyglass shows bosses from afar when its "Bosses" filter is ticked (button 3; user: it was off, ticked since 2027-01-02 11:57): a track of kind `boss` placed to within 30 tiles counts the same. A `boss_seen` juncture says where, for the user may want it.
     * **What refused the hull once is gone round** (live 2027-01-02 11:59:43-12:00:18: off 3907,1371 one static, a wave (0x39E4) at 3905,1368, refused every way west past it; the helm came back to it eight times in 35 s, from a tile or two off each time). The map can't say which shore tiles do that: hulls have lain over 18 other waves. So the tiles a refused step would have added to those under the hull count as solid for 2 minutes, but for those she has just lain over (`Pilot._note_shut`): one bump at the same place instead of eight.
     * **No ship passes under a bridge, however high** (live 2027-01-02 12:07:36-12:09:42: stuck before the Outpost's, whose walls and arches stand at z 58-92; the map took only what is solid up to z 20 for a bar). Of 377,000 tiles our hulls have lain over none had anything solid above it, though 55 such tiles were passed within 2 tiles. Nor was any ship in 23 captures ever seen under one (127,000 places). `ocean_nav.water_tiles` counts 4,176 tiles more as land by it. Outpost's bay opens to the south only, then, and Prevalia West, up a river behind a bridge 42 high, is no dock to sail to.
     * Screened 2027-01-01, one setting at a time over the same 100 voyages (seeds 601-700, gold an hour against today's): `FOE_COST` 0.2 +1,000 ± 3,600 and 0.7 +900 ± 3,200, `KEEP` 1.05 -200 ± 3,400, `RING_W` 4 -1,000 ± 4,500 and 25 -1,600 ± 4,400, `KEEP_R` 24 +2,600 ± 4,700. None stands out of the noise: all stay. Further tuning waits for live voyages.
     * **PvP/fray repairs, cross-voyage `r_earn`, and salvage Touch-and-Go** (2027-01-02, branch `ocean-salvage-repairs`). Modal A/B on the same seeds:
       * *Without hunters* (64 voyages, seeds 1-64): 64 of 64 docked (`0` sunk, `0` dead), 30.9 spots/h (was 31.0), 315.2 throws/h (was 316.6), 20.6 nets banked/h (was 21.1, within 0.56 SE), 0.99 repairs/h (was 0.90), 1 voluntary salvage Touch-and-Go relaunch.
       * *With four hunters an hour* (100 voyages, seeds 1-100): 81 docked vs 79, 18 boarded vs 20, 1 death vs 1 (`0` sunk), 16.39 nets banked/h vs 15.51 (`+0.88/h`), 182,436 home gp/h vs 175,580 (`+6,856 gp/h`), min Hull 23.6 % vs 20.0 %.
