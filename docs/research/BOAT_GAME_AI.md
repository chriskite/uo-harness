# BOAT_GAME_AI.md — State-of-the-art Game AI & Autonomous Vessel methods for the ocean fishing runner

Status: **research & architectural design proposal (2026-12-31)** — original standalone SOTA research report prior to folding into [docs/FISHING_AI.md](../FISHING_AI.md) (the phased implementation plan and live results). Companion to `docs/FISHING_LOOP.md` (the legacy runner) and `docs/BOATING.md` (wire protocol, game systems, world model, and visualizer).

---

## 1. Purpose & Scope

`harness/loop_fishing.py` (with `ocean_nav.py`, `boat_ctl.py`, `fishing_spot.py`, `fishing_combat.py`, and `boat_dock.py`) is currently a **reactive 10-state finite-state machine (FSM) over a 2D point-mass A\* router and static threshold rules**. It handles wire-protocol invariants, pacing, and safety rails cleanly, but as a *game AI* (in the classical sense of autonomous computer-controlled game agents and unmanned surface vessels, not LLM prompting) it is:

1. **Memoryless across runs** (no spatial yield or threat-by-hour learning, unlike `harness/lumber_opt.py`).
2. **Blind to ship heading and velocity dynamics** in global routing (`Prom Night` moves `6.23 t/s` forward vs. `3.05 t/s` strafe/astern with a `5x13` anisotropic hull and `~1.1 s` 90-degree turns).
3. **Deterministic on noisy radar contacts**, collapsing 45-degree Spyglass compass wedges into static points and discarding closing velocity and negative empty-water evidence.
4. **Myopic under pursuit**, fleeing `180` tiles locally without global dead-end awareness or safe-harbor race-to-dock dominance.
5. **Stationary in combat**, forfeiting range/strafe kiting, Fishing Codex synergies (`#11638`, `#11639`), and combat-fray repair-cooldown resets (`#17464`).
6. **Parameterized by ~20 `[INFERENCE]` magic numbers** (`docs/FISHING_LOOP.md` §16.8) with no fast offline maritime simulator (unlike `harness/sim/` for `loop_hunt.py`).

This document surveys the **state-of-the-art classical/modern Game AI and Autonomous Surface Vessel (ASV/USV) methods** that directly address these gaps within our `0.25 s` tick budget (`< 15 ms/tick` in Python/NumPy, zero neural-net or LLM runtime latency, and offline simulation confined via `cpu_budget`).

---

## 2. Baseline Diagnosis: Where the Current Runner Hits Its Ceiling

| Subsystem | Current Implementation | Failure Mode / Suboptimality |
|---|---|---|
| **High-level control** (`harness/loop_fishing.py:3580-4150`) | Strict 15-step tick priority list + 10-state FSM patched with cross-state flags (`enroute_fish_ok`, `castaway_waiting`, `castaway_crate_on_route`, `only_dock`) | Cliff-edge thresholds (`--max-nets 8`, `hull < 45%`, `NPC < 22t`). Cannot smoothly trade off *"1 throw left on a rich spot vs. orange ship at 80t sailing away"* or *"4 Special Nets aboard while passing 18t from an allied Dockmaster"*. |
| **Radar & threat perception** (`harness/fishing_spot.py`, `harness/loop_fishing.py:1176`) | Places each 6 s Spyglass contact (`<N> Tiles <8-way dir>`) as a single static circle at the 45-degree wedge midpoint; `120 s` static `r=100` circle for player memory | At `130t`, a 45-degree Spyglass sector is **102 tiles wide**. Midpoint circles create phantom blocks where no ship is, leave the real ship uncovered near sector edges, and ignore **closing velocity** across consecutive 6 s scans. Also discards **negative information** (water inside `r=164` *not* listed on Spyglass has zero spots). |
| **Global pathfinding** (`harness/ocean_nav.py:341`) | 2D `(cx, cy)` weighted A\* on 4-tile cells inside a 16-tile block corridor; isotropic Chebyshev shore clearance | Ignores **heading & 2.04x speed anisotropy** (`6.23 t/s` forward vs. `3.05 t/s` strafe/astern), `~1.1 s` 90-degree turn latency, and rotated **`5x13` hull clearance** (`docs/BOATING.md` §2.2). Treats moving NPC ships as frozen circles (`r=32`), routing into where a crossing ship *will* be 6 s later. Zero routing penalty for lawless waters (Corpse Creek). |
| **Local helm & docking** (`harness/boat_ctl.py:55`) | Greedy 8-way `relative_command` + reactive `1.6 s` stall / impact detector + blind reverse/strafe backoff | Discovers hull/prop collisions *by hitting them* (`STALL_S`). Repeatedly stops and nudges for corpses, Castaways, and Dockmasters instead of planning final `(x, y, facing)` rail alignment. |
| **Player evasion** (`harness/ocean_nav.py:981`) | 16-ray / bounded-BFS search up to `180t` keeping `>= 0.75 * current_dist` from threat points | Myopic: can flee away from a pursuer straight into a **250-tile coastal bay/cul-de-sac**, ignores pursuer velocity vector, ignores `x=4699 <-> 31` world-wrap jukes, and flees into open water even when a friendly Dockmaster is safely reachable *ahead* of the PK to bank the Hold via Shipping Crate (`#8392`, `#11893`). |
| **Combat & repairs** (`harness/fishing_combat.py:130`) | Calls `_stop_ship()`, fixed enum priority (`termite > serpent > ...`), flat `20 s` stall timer, static `85/75/75%` repairs | Sitting stationary takes full melee/cannon hits and forfeits Fishing Codex **`Strafe` (`+12%/rank` off-ship DPS when ship moved within `0.5 s`, `#11638`)**, **`Heave` (+range/+dmg)**, finishers, and crew micro. Misses **Fray Reset exploitation** (`30 s` combat fray ending wipes the remaining `2m 29s` repair cooldown, `#17464`). |
| **Patrol & trip economics** (`harness/ocean_nav.py:1174`) | Greedy 1-step ray (`180-420t`) away from last 24 points; fixed `--max-nets 8` | No multi-spot tour planning (Orienteering/TSP when 3-6 spots show on Spyglass), no persistent ocean hotspot/PK-by-hour learning, and ignores **Pending Salvage** risk (Castaway Crew Contracts & MIB upgrades are *only* secured by `Dock Ship`, **not** Shipping Crates: `#11881`, `#11892`, `#15969`). |

---

## 3. Target Architecture: 4-Layer Hierarchical Hybrid Game AI

In modern RTS/tactical game AI (*Game AI Pro*, IEEE CoG / AIIDE) intersected with unmanned surface vessel guidance, the standard solution separates **Bayesian Belief & Influence Maps**, **Utility/Economic Goal Selection**, **Kinodynamic Spatio-Temporal Planning**, and **Short-Horizon Predictive Control / Tactical Micro**:

```mermaid
flowchart TB
  subgraph Sensors["1. Packet & Gump Telemetry (0.25s tick / 6.0s scan)"]
    S1["0xF6 / 0xF3 Visual Ships<br/>Exact (x, y, facing, speed, multi)"]
    S2["0xAC42384C Spyglass Radar<br/>6s quantized (range, 45-deg wedge, hue)<br/>+ Negative Empty-Disk Evidence"]
    S3["0x492824C5 / 0x69C42589 / Hold<br/>Hull/Sails/Guns, Fray/CD, Loot, Salvage"]
  end

  subgraph WorldBelief["2. Bayesian World Belief & Modular Influence Maps"]
    PF["Multi-Target Particle / Grid Bayes Filter<br/>Track ship (x, y, vx, vy) across 6s wedges"]
    IM["Multi-Layer Spatial Influence Grids<br/>- Static Clearance (5x13 NS vs EW) & Lawless Cost<br/>- Dynamic Cannon & Ramming Cones (t + dt)<br/>- PK Reachability & Time-of-Day Prior<br/>- Spyglass Staleness & Spot Yield Bandit Prior"]
    GF["Precomputed Geodesic Safe-Dock Fields<br/>Time-to-every-Dockmaster (with E-W Wrap)"]
  end

  subgraph Brain["3. Strategic & Tactical Decision Layer"]
    UA["Dual-Utility AI (IAUS) + Renewal-Reward Stopping<br/>Scores Goals in Risk-Adjusted EV (gp/s * P_survive)"]
    OR["Prize-Collecting TSP / Orienteering Solver<br/>Orders visible Spots + Castaway + Crate Dock"]
    HTN["HTN / Reactive Behavior Trees<br/>Executes compound procedures (Dock, Board, Loot)"]
  end

  subgraph Control["4. Kinodynamic Motion & Combat Micro"]
    LA["Time-Optimal Lattice A* / D* Lite in (x, y, facing, t)<br/>Exact 6.23 vs 3.05 t/s + 1.1s turn + predicted NPC tubes"]
    MPC["Short-Horizon Discrete MPC / Context Steering (3-6s)<br/>11 helm commands * exact 5x13 hull polygon + Velocity Obstacles"]
    CM["Tactical Combat & Fray Scheduler<br/>TTK/DPS target utility, Strafe/Rail kiting, Fray-reset repairs"]
  end

  Sensors --> WorldBelief
  WorldBelief --> Brain
  Brain --> Control
```

---

## 4. State-of-the-Art Methods in Detail

### 4.1 Perception & Fog-of-War Tracking: Sequential Monte Carlo (Particle Filter) + Negative-Information Coverage Grid

Outlands provides two complementary ocean sensors:
1. **Direct visual packets (`0xF6`, `0xF3`, `0x78`) within `~18-24` tiles:** exact `(x, y)`, exact `facing`, exact `moving_dir`, exact `speed` (centiseconds/tile), passenger list, and `multi_id`.
2. **Spyglass Continuous Search (`0xAC42384C`) every `6.0 s` out to `82` tiles (players) and `164` tiles (NPC ships, spots, bosses):** quantized tile distance + 8-way compass word (`45°` sector), anchored at `world.spyglass_scan`.

**SOTA Techniques:**

* **Water-Constrained Multi-Target Particle Filter (or Discrete Grid Bayes Filter):**
  * For each untracked Spyglass ship contact `(R, dir)`, maintain $K \approx 48$ weighted particles `(x, y, heading in 0..7, speed in [4.5, 6.8])` sampled over sailable cells inside that annular 45-degree wedge.
  * **Motion update (between scans):** Propagate particles along their 8-way heading; zero out particles that hit non-sailable cells (`clearance == 0`) or enter our visual range (`<= 18t`) without a matching `0xF3`/`0xF6` ship multi (**negative visual culling**).
  * **Measurement update (next 6 s scan):** Associate rows to existing tracks via Hungarian / Joint Probabilistic Data Association (JPDA) on `(distance, sector, ship name, hue)` and reweight particles falling inside the new `(R', dir')` wedge.
  * **Operational gain:** After **2 scans (6 s)**, a 100-tile uncertainty arc collapses into a tight directional hypothesis with estimated **velocity $(\hat{v}_x, \hat{v}_y)$ and range-rate $\dot{R}$**. An orange ship at 75 tiles moving *away* (`+4.5 t/s` range-rate) need not abort an almost-finished spot; a ship at 80 tiles closing *head-on* (`-6.2 t/s`) triggers evasion along the orthogonal escape vector 6+ seconds before a static threshold could tell the difference.
* **Negative-Evidence Spyglass Coverage Grid:**
  * Stamp `last_swept_t` across the `r = 164` circle (on a `16x16`-tile coarse grid) on every Continuous Search refresh. Because an empty Spyglass scan proves no unspotted Fishing Spots exist within `164` tiles, patrol routing maximizes **expected new unswept water per second** rather than relying on a 24-point visited ring buffer.
* **Online Self-Calibration of Spyglass Hues & Hull Speeds:**
  * Cross-reference Spyglass contacts that subsequently enter visual `0xF6`/`0x78` range against the visual ship's passenger notorieties (`2` green guild/ally vs. `6` red murderer) and `0xF6` `speed` byte to automatically ground the `[INFERENCE]` Friendly/Infamous hue sets (`docs/FISHING_LOOP.md` §16.6) and per-hull speeds.

---

### 4.2 Decision Architecture: Dual-Utility AI (IAUS) + Renewal-Reward Stopping + HTN Procedures

In AAA game AI (Dave Mark's *Infinite Axis Utility System*, Utility + HTN hybrids), rigid FSM transitions are replaced by scoring candidate goals in a single economic currency, while delegating multi-step packet handshakes to small HTN / Behavior Tree tasks.

* **Risk-Adjusted Expected Value Currency (Renewal-Reward Optimal Stopping):**
  Extend the exact renewal-reward math already proven in `harness/lumber_opt.py:422` (`net_rate`) and `docs/HUNT_LOOP.md` (`--return-at auto`, $V^* = r\sqrt{2T/h}$) to continuous maritime banking:
  * Let $V_{\text{hold}}$ be expected gp value in Hold + backpack (Special Fishing Nets, doubloons, exotic fillets, gold).
  * Let $V_{\text{salvage}}$ be **Pending Salvage** value accumulated since launch (e.g., Castaway `Crewmember Contracts`, MIB `Ship Upgrades`).
  * **Critical mechanic distinction (`#11881`, `#11892`, `#11893`, `#15969`):** A `250 gp` **Shipping Crate** banks $V_{\text{hold}}$ with zero launch cooldown, **but leaves $V_{\text{salvage}}$ at risk** (100% stolen by enemy player ships if sunk). Only **`Dock Ship`** secures Pending Salvage into the Captain's Salvage System.
  * Let $h_{\text{sink}}(x, y, t)$ be the live instantaneous sinking hazard rate (a function of Hull %, repair kits remaining, repair cooldown/fray state, tracked player-ship belief proximity, lawless-region penalty, and UTC time-of-day PK factor) and $T_{\text{detour}}(x, y, d^*)$ be the exact Lattice-A\* round-trip time to the nearest safe Dockmaster $d^*$.
  * **Shipping Crate condition:** Trigger `CrateAtDock(d*)` whenever expected loss over the next action exceeds amortized crate cost + opportunity time:
    $$h_{\text{sink}}(x, y, t) \cdot \Delta t \cdot V_{\text{hold}} > \text{amortized}\bigl(250\text{ gp} + r_{\text{earn}} \cdot T_{\text{detour}}(x, y, d^*)\bigr)$$
    This yields $V^*_{\text{hold}}(x, y) \approx \sqrt{\frac{2 r_{\text{earn}} (250 / r_{\text{earn}} + T_{\text{detour}}(x, y, d^*))}{h_{\text{sink}}(x, y, t)}}$: bank at **2–3 nets** when sailing right past a friendly dock or in high-PK hours, and hold **10–12+ nets** when deep in empty, low-risk ocean far from land.
  * **Full Dock condition:** Trigger `FullDock(d*)` on supply depletion, shift/gate limits, critical unrepairable hull, or high accumulated $V_{\text{salvage}}$ near a low-cooldown transition.
* **Hysteresis & HTN Subtrees:**
  * Apply a `+10-15%` commitment multiplier to the active goal to prevent oscillation between two comparable spots.
  * Execute compound interactions (`CrateAndContinue`, `ClearAndBoardCastaway`, `CutAndStowHeavyPack`, `DockAndRecallHome`) as **HTN methods / reactive Behavior Tree sequences** that re-verify preconditions (`!war_mode`, `stationary`, `dm_cheb <= 11`, `!captcha_open`) on every tick.

---

### 4.3 Multi-Spot Tour Planning: Prize-Collecting TSP / Team Orienteering

Spyglass Continuous Search (`r = 164`) plus recently spotted contacts frequently expose **2–6 Fishing Spots** at once, alongside an active Castaway town destination or target Dockmaster.

* Instead of greedy nearest-spot selection (`fishing_spot.pick_fishing_spot`) and single-spot `ENROUTE_MAX_DETOUR = 95` / `ENROUTE_MAX_BACKTRACK = 25` heuristics (`harness/loop_fishing.py:86-88`):
* Solve an exact **Prize-Collecting Traveling Salesperson / Orienteering Problem** over the active candidate set ($N \le 8$ nodes: visible/remembered spots + optional Castaway dock + nearest Crate dock).
* Using precomputed 16-tile block-graph travel times, dynamic programming / branch-and-bound over $N \le 8$ nodes takes **`< 0.2 ms`** and chains spots into a smooth forward arc toward the Castaway's town or banking Dockmaster with minimal turns and zero backtracking.

---

### 4.4 Global Routing: Kinodynamic Heading-Aware State-Lattice A\* in $(x, y, \theta, t)$

2D grid A\* optimizes Euclidean distance for a point mass. `Prom Night` is an **anisotropic `5x13` rectangle** (`6.23 t/s` forward vs. `3.05 t/s` strafe/astern; `~1.1 s` stationary 90-degree turn).

* **4-Heading State Lattice $(cx, cy, \text{facing} \in \{0, 2, 4, 6\})$:**
  * Expand A\* states on the 4-tile cell grid across the **4 cardinal ship facings** (`4x` state count; inside the coarse block corridor, search remains **5–25 ms**).
  * **Exact Time-Optimal Edge Primitives:**
    * Forward / Forward-Diagonal (`6.23 t/s`): $4 / 6.23 = 0.64\text{ s}$ straight, $4\sqrt{2} / 6.23 = 0.91\text{ s}$ diagonal.
    * Strafe / Astern (`3.05 t/s`, no turn required): $4 / 3.05 = 1.31\text{ s}$ straight, $4\sqrt{2} / 3.05 = 1.85\text{ s}$ diagonal. Lattice A\* automatically chooses strafing for `< 14t` lateral shifts and bow-turning for longer legs, eliminating arbitrary `TURN_LEG_TILES = 18.0` thresholds.
    * In-place 90-degree turn (`[TurnLeft` / `[TurnRight`): `+1.1 s` edge cost, legal **only** where rotational hull clearance holds.
  * **Directional Footprint Clearances:** Precompute `clearance_NS` (`5x13`), `clearance_EW` (`13x5`), and `clearance_ROT` (`13x13`) in `logs/ocean_grid_f0.npz` (bump cache version). The router then knows it can thread an 8-tile N-S strait while facing North/South without clipping land, and knows where it is wide enough to rotate.
  * **Static Risk Layer:** Add lawless-region cost (Corpse Creek waters, `docs/FISHING_LOOP.md` §15) directly into the static cell-cost grid so routes curve around lawless zones unless no other water connects.
* **Time-Dependent Dynamic Obstacle Tubes & Anisotropic Cannon/Ramming Zones:**
  * Project moving `0xF6` NPC ships (and Spyglass particle clouds) to their expected position $\hat{p}_{\text{npc}}(t_0 + \tau)$ at the node's arrival time $\tau = g(\text{node})$.
  * Replace uniform `r = 32` circles with **anisotropic naval threat footprints**: high penalty in **port/starboard broadside cannon arcs**, hard blocking in the **ramming / stuck box** (`#7229`, `#11884`: NPC ships ram when stuck adjacent for **`20%` of Max Hull HP**!), and low penalty **astern in the NPC ship's wake**. Routes naturally pass behind crossing NPC ships without stopping.
* **Rail-Aware Goal Pose Sets:**
  * Define destination goals as sets of poses `(cx, cy, facing)` where the rotated `5x13` hull clears all obstacles *and* a walkable deck rail tile (`_deck_offsets(facing)`) lands within `<= 2t` of a corpse, `<= 8t` of a Castaway, `<= 10t` of a Dockmaster, or `7-11t` broadside to a Fishing Spot.

---

### 4.5 Local Helm Control: Short-Horizon Discrete MPC / Context Steering + Velocity Obstacles

In recent USV collision-avoidance work (*Branching-Course MPC*, *Proactive Velocity Obstacles*) and game vehicular AI (*Context Steering*, *Game AI Pro 2*), local steering evaluates short forward rollouts over the true vehicle model.

* **Discrete 11-Command Rollout MPC (`< 0.3 ms/tick`):**
  * Outlands has exactly **11 discrete helm commands** (`[Forward`, `[ForwardLeft`, `[ForwardRight`, `[Left`, `[Right`, `[Backward`, `[BackwardLeft`, `[BackwardRight`, `[TurnLeft`, `[TurnRight`, `[Stop`).
  * Each `0.25 s` tick, roll out a `4-6 s` horizon (11 initial commands x 2-3 continuation branches = ~33 kinematic rollouts):
    1. **Exact `multi.mul` Polygon Sweep:** Reject any branch whose rotated `5x13` tile footprint (`0x0C..0x0F`) intersects non-sailable map tiles, in-view Fishing Spot props, or other ship hulls. This prevents collisions *proactively* rather than discovering them via `1.6 s` `STALL_S` timeouts and server `"You impact..."` lines.
    2. **Proactive Velocity Obstacles (PVO) / Closest Point of Approach (CPA):** Penalize branches whose $\min_{\tau \in [0, 6\text{s}]} \|p_{\text{us}}(\tau) - \hat{p}_{\text{other}}(\tau)\|$ breaches hull or broadside margins against moving `0xF6` ships.
    3. **Global Cost-to-Go + Command Hysteresis:** Rank surviving branches by reduction in the Lattice A\* time-to-go field plus a small penalty for switching commands (preventing `[Forward` / `[ForwardLeft` chatter).

---

### 4.6 Adversarial Evasion: Differential Pursuit-Evasion & Safe-Harbor Dominance

Current `evasion_route` (`harness/ocean_nav.py:981`) looks `180` tiles ahead while keeping `>= 0.75 * start_d` from threat points. Against faster or coordinated player ships, **graph pursuit-evasion analysis** provides two decisive upgrades:

1. **Safe-Harbor Time-Margin Dominance (Race-to-Crate / Voronoi Reachability):**
   * Precompute geodesic travel-time fields $T_{\text{us}}(x, y \to d)$ to all friendly Dockmasters (stored on the coarse block graph).
   * When a hostile player ship is detected at belief state $\{p_k\}$ (worst-case pursuer speed $v_{\max} \approx 6.8\text{ t/s}$), test whether any friendly Dockmaster $d$ has a route $\pi$ where **every** waypoint $w \in \pi$ satisfies:
     $$\min_k \frac{\text{ocean\_dist}(p_k, w)}{v_{\max}} - T_{\text{us}}(\text{pos} \to w) > \tau_{\text{margin}} \quad (\approx 8\text{–}12\text{ s})$$
   * If **true**: **route straight to Dockmaster $d$ and click Shipping Crate!** Reaching `11` tiles of a friendly Dockmaster banks 100% of Hold contents in ~1 s even under combat heat (`#8392`, `#11893`), converting an open-ended chase into banked loot (and if $\tau_{\text{margin}} > 18\text{ s}$, allows the `5-10 s` stationary `Dock Ship` to save Pending Salvage too, `#11892`).
2. **Topological Escape-Degree Field & World-Wrap Seam Exploitation (when docks are blocked):**
   * Precompute an **Openness / Escape-Degree Field** on the ocean block graph (measuring multi-directional reachable water area at radius `300-500t` and penalizing single-exit bays/fjords via articulation-point / bridge analysis). Evasion routes never run into coastal cul-de-sacs.
   * Reward **East-West World-Wrap crossings** (`x = 4699 <-> 31`): our router wraps seamlessly, whereas Outlands' destination step counter reports unwrapped distances across the seam (`docs/BOATING.md` §2.6), frequently disorienting human pursuers.
   * Dynamically reprioritize Ship Repair Kits during evasion: repair **Sails** first whenever sail loss degrades escape speed, otherwise **Hull**.

---

### 4.7 Tactical Combat Micro, Fray-Reset Scheduling, & Persistent Spatial Bandits

* **Expected-Value / Lanchester Target Utility:**
  * Replace static priority tiers (`termite > serpent > ...`) with marginal damage-mitigated + value per second:
    $$U(\text{target}_i) = \frac{w_{\text{hull}} \cdot \widehat{\text{HullDPS}}_i + w_{\text{self}} \cdot \widehat{\text{SelfDPS}}_i + w_{\text{crew}} \cdot \widehat{\text{CrewDPS}}_i + \text{EV}_{\text{loot}, i}}{\widehat{\text{TTK}}_i + t_{\text{walk}, i}}$$
  * Termites (`-19` to `-181` Hull HP/bite) and low-HP targets about to die in one swing naturally take top priority (Lanchester focus-fire); swimmers whose empirical HP fails to drop over several swings decay smoothly in utility instead of stalling the ship for a hardcoded `20 s` (`FIGHT_STALL_S`).
* **Rail & Strafe Kiting Micro (`#17466`, `#11638`):**
  * Score the 16 walkable deck tiles of `Prom Night` (`_CANONICAL_DECK_N`) plus 1-tile hull slides so Logan attacks swimmers from **`9-10` tiles** (`WEAPON_REACH = 10`, `#17466`), maximizing swings while staying outside melee bite/clinch range and letting high-aggro NPC crewmembers (`Yenene`, `Bess`, `Pyrena`, `#11880`) tank boarders.
  * When Fishing Codex stances/abilities (`#11638`, `#11639`) are enabled: `Strafe` grants **`+12%` damage/rank** against off-ship monsters whenever the ship moved within `0.5 s`—achievable by slow back-and-forth hull strafing along the spot's `8-11t` standoff arc without ever dropping net-throw range (`12t`)!
* **Fray-Phase Repair Lookahead (`#17464`, `#11877`):**
  * Because Outlands resets the entire `2m 29s` repair cooldown to `Ready` the moment `30 s` combat fray expires (`#17464`):
    1. **Free pre-expiry repair:** If `Fray Remaining` is `3-10 s`, Repair is `Ready`, and Hull/Sails `< 95%`, fire a repair *now*—it lands right as fray ends and its cooldown is immediately wiped.
    2. **Fray-expiry discipline:** If Repair is on long cooldown (`> 45 s`), Hull is damaged, and `Fray Remaining < 8 s` with no live monsters, hold the next net throw for those few seconds (avoiding a fresh monster spawn that would re-lock fray) so Ship Repair resets immediately.
    3. **Stationary-player rule (`#11877`):** Couple repair windows (`10.3-11.1 s`) with deck-walk locks (and helm `[Stop` if live verification confirms `0xF6` ship translation cancels repairs, `docs/FISHING_LOOP.md` §16.2) unless incoming broadside/PK threat exceeds the `383` Hull HP heal.
* **Spatio-Temporal Ocean Bandit (`harness.db`, extending `lumber_opt.py`):**
  * Partition the `4668 x 4128` ocean into coarse macro-sectors (e.g. `256x256` tiles). Persist exponentially decayed (`HALF_LIFE_DAYS = 14`) Gamma/Beta posteriors per sector for:
    * Fishing Spot discovery rate per 100 swept tiles,
    * Sea serpent / Special Net yield per spot,
    * NPC ship broadside congestion,
    * Hostile player-ship sightings by UTC time-of-day block.
  * Select patrol macro-waypoints and launch Dockmasters via **Thompson Sampling**, naturally adapting across shifts to farm rich, quiet waters and avoid PK hunting corridors.

---

### 4.8 Offline Digital-Twin Maritime Simulator & Policy Optimization

`loop_hunt.py` improved rapidly because `harness/sim/` replays dungeon mechanics at `~100x` real time on fixed seeds (`docs/SIM.md`, `AGENTS.md`). The ocean domain is even cleaner to simulate deterministically:

* **Discrete-Event Ocean Simulator (`harness/sim/` ocean scenario):**
  * Uses the real `map0.uoo` sailable grid, `multi.mul` footprints, exact `0xF6` movement cadences (`16 cs` forward / `32 cs` strafe), `1 ms` `0x1D + 0xF3` turns, `6.0 s` Spyglass `0xAC42384C` wedge scans, `3.55 s` net throws, spot spawn tables calibrated from `20261230_*`, roaming NPC ship broadsides/rams, and scripted/adversarial PK hunter ships.
  * Confined to `cpu_budget.cpus()` at idle priority (`AGENTS.md` chiplet rule), a 60-minute voyage simulates in **`< 0.5 s`** (`> 7000x` real time, since ocean ticks have no dense dungeon LOS/pet pathing).
* **Automated Parameter Tuning (CMA-ES / Bayesian Optimization):**
  * Replace all ~20 `[INFERENCE]` constants with parameters optimized via **CMA-ES** or **Bayesian Optimization** over paired seed batches, maximizing **banked `(Special Nets + Doubloons + GP) / hour`** subject to **zero increase in ship sinkings / Logan deaths** (`AGENTS.md`).

---

## 5. Recommended Rollout Sequence

| Phase | Capability | Primary Modules | Why This Order |
|---:|---|---|---|
| **1** | **Ocean Digital-Twin Simulator** | `harness/sim/` (new ocean world + PK/NPC agents) | Gives an instant, zero-risk benchmark (`nets+gp/hr`, hull damage taken, sink rate, stalls/hr) for every subsequent AI upgrade. |
| **2** | **Spyglass Particle Filter + Negative-Coverage Sweep Grid** | `harness/fishing_spot.py`, `harness/ocean_nav.py` | Highest perception leverage: turns coarse 45-degree wedges into ship velocity vectors and stops re-sweeping empty water. |
| **3** | **4-Heading Lattice A\* `(x, y, facing, t)` + 11-Action Rollout MPC Helm** | `harness/ocean_nav.py`, `harness/boat_ctl.py` | Solves anisotropic `6.23 vs 3.05 t/s` routing, `5x13` directional clearances, crossing NPC ships, proactive collision prevention, and exact rail alignment. |
| **4** | **Pursuit-Evasion Safe-Harbor Dominance & Dead-End-Free Escape Fields** | `harness/ocean_nav.py`, `harness/loop_fishing.py` | Replaces myopic `180t` ray flee with race-to-crate dominance, fjord/cul-de-sac avoidance, and East-West wrap jukes. |
| **5** | **Dual-Utility AI + Multi-Spot Orienteering + Renewal-Reward Banking** | `harness/loop_fishing.py`, `harness/boat_dock.py` | Eliminates FSM boolean tangles and cliff triggers; chains multi-spot tours into Castaway/Crate docks; prices Hold vs. Pending Salvage risk. |
| **6** | **Tactical Combat Kiting, Fray-Reset Scheduler & Spatial Thompson Bandit** | `harness/fishing_combat.py`, `harness/loop_fishing.py`, `harness/memory.py` | Extracts extra DPS/mitigation at spots, exploits free combat-end repair resets, and learns optimal ocean regions & launch docks across voyages. |

---

## 6. Open Design Questions to Settle Before Implementation Planning

1. **Scope of combat ship-movement (`Strafe` kiting vs. stationary repair `#11877`):** Do we want the runner to actively strafe-kite sea monsters (and eventually enable Fishing Codex stances/abilities `[Rouse` / `[Scourge` / `[Buoy`, currently deferred per `docs/FISHING_LOOP.md` §1), or keep combat ship-stationary first while upgrading target utility and fray-aware repairs? (Live check needed on whether `0xF6` ship motion cancels `#11877` repairs.)
2. **Race-to-Dock vs. Pure Open-Water Evasion on Orange/Red Sightings:** Current operating decision (`docs/FISHING_LOOP.md` §1 & §6.5) only finishes `to_dock` if already within `140t` of a dock away from threats. Should Safe-Harbor Dominance actively *divert* to a nearby friendly Dockmaster whenever time-margin beats the threat by `>= 10-12 s` so Hold loot is crated immediately?
3. **Pending Salvage (`Dock Ship`) policy:** Should accumulating high-value Pending Salvage (e.g. Castaway `Crewmember Contracts` or MIB upgrades) raise the utility of doing a full `Dock Ship` + relaunch (or end-of-voyage dock) rather than staying at sea indefinitely with `Crate-and-Continue`?
4. **Auto-picking `--dock` across shifts:** Should a `ctl fishing plan` (analogous to `ctl lumber plan` in `harness/lumber_opt.py`) pick the launch Dockmaster and initial patrol sector via Thompson Sampling, while keeping `--dock <name>` as an explicit override?
