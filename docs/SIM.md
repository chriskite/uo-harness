# Dungeon simulator (`harness/sim/`): the Mausoleum, Tidal Tomb, the Ossuary, Cavernam, Shadowspire Cathedral, Mount Petram, Inferno, Time Dungeon, Aegis Keep

An offline game world for the hunt runner (user request 2026-10-13: "train our combat runner in the
emulated game world ... run tests much faster"). It is not an Outlands server: it is the one dungeon
level Logan Wolf fought on (2026-10-12, capture `20261012_210013`), on the real map, with the creatures,
pets and mechanics the `--pets` runner meets there, each number calibrated from that capture or the
wiki. The runner under test is the unmodified `loop_hunt.HuntLoop` (`tamer.Team`), on virtual time:
a 30-minute hunt takes 16-24 s of CPU on a loaded desktop (75-115× real time; "Speed" below), and a batch spreads its careers over
`--jobs` processes. Since 2026-10-24 a second scenario, **Tidal Tomb** (`--scenario tidal_tomb`, "Tidal Tomb" below), from
Logan's first visit there, since 2026-10-28 a third, **the Ossuary** (`--scenario ossuary`, "The Ossuary" below),
since 2026-10-31 a fourth, **Cavernam** (`--scenario cavernam`, "Cavernam" below), since 2026-11-08 a fifth,
**Shadowspire Cathedral** (`--scenario ssc`, "Shadowspire Cathedral" below), since 2026-11-26 a sixth, **Mount
Petram** (`--scenario petram`, "Mount Petram" below), since 2026-12-15 a seventh, the revamped **Inferno**
(`--scenario inferno`, "Inferno" below), and since 2026-12-18 an eighth, **Time Dungeon**'s level 1 (`--scenario time`,
"Time Dungeon" below); everything below that names no dungeon is the Mausoleum's.

```mermaid
flowchart LR
  subgraph Runner[unchanged runner code]
    HL[loop_hunt.HuntLoop + tamer.Team<br/>Mover, crawl, escape, humanize]
  end
  subgraph Sim[harness/sim]
    CL[clock.SimClock<br/>time.* patched in harness modules]
    LK[link.SimLink<br/>the Link API]
    WM[world.runtime.WorldRuntime<br/>the client's world model]
    W[world.World<br/>the server: map, mobs, pets, mechanics]
  end
  HL -- act / send --> LK
  LK -- C2S --> WM
  LK -- C2S --> W
  W -- S2C --> WM
  LK -- state / movement --> HL
  CL -. advance: World.run_until .-> W
  HL -. sleep / monotonic .-> CL
```

## Running

```
python harness/sim/run.py --runs 24 --minutes 30 --compare -- [loop_hunt arguments]   # >2 runs dispatch to Modal by default
python harness/sim/run.py --runs 96 --local                            # force local execution (lag governor + batch_guard)
python harness/sim/run.py --runs 2 --modal                             # force Modal even for 1-2 runs
python harness/sim/modal_run.py status                                 # compare local Outlands files & priors vs Modal volume
python harness/sim/modal_run.py sync --check                           # sync missing/patched Outlands files + priors & verify remotely
python harness/sim/modal_run.py check                                  # run the remote Modal container asset smoke check alone
python harness/sim/run.py --runs 96 --force-parallel --local           # local beside other batches: waits for no live task
python harness/sim/run.py --runs 24 --set tamer.FALLBACK_S=0          # an experiment on a constant
python harness/sim/run.py --log run.log --seed 7                       # one run, with the runner's log
python harness/sim/run.py --seed 5 --at-hunt --trace [DIR]             # ... and its trace for the viz Sim page ("Traces")
python harness/sim/run.py --runs 24 --armor 86                          # Logan in another suit's AR ("Player armor")
python harness/sim/run.py --runs 24 --aspect-tier 10                    # ... or his Command tier: its AR and the pets' damage, speed, resistance
python harness/sim/run.py --runs 24 --aspect-tier off --armor 80        # ... or no aspect active (after a death, out of arcane essence)
python harness/sim/run.py --runs 24 --team nightmare_fire                 # another of Logan's teams ("Pets, teams and perks")
python harness/sim/run.py --scenario petram --week challenger            # the week's Challenger dungeon ("Weekly status")
python harness/sim/run.py --runs 24 --team "GirthyEarthy, a tidal mantis" --bestiary none   # pets by name, no bestiary perks
python harness/sim/tamer_scan.py                                         # his codex, bestiary loadouts and pets' Guide values
# or from the viz: Sim page, `run…` (run.py or a fight script with its options; docs/VISUALIZER.md §2.20)
python harness/sim/cast_scan.py [--since 20261010] && python harness/sim/cast_scan.py --summary   # cast/flight times
python harness/test_sim.py                                             # the tests (~50 s)
python harness/sim/calibrate.py [--scenario tidal_tomb] --logs <logs dir> [--scan 20261010] [TAG...]   # refresh the observations
python harness/sim/armor_scan.py [--since 20261012] [--out rows.json]   # monster melee on Logan against his AR, by era
python harness/sim/kb_scan.py --location "Tidal Tomb" --out harness/data/sim/tidal_tomb_kb.json \
    --observed harness/data/sim/tidal_tomb_observed.json --mechanic 4641 ...   # a dungeon's wiki stats from the store
python harness/sim/run.py --scenario tidal_tomb --runs 8 --compare     # Tidal Tomb's level 1, out by the easiest of its
                                                                       # three golden gates ("Tidal Tomb" below;
                                                                       # `-- --leave-gate 6652 2095` the arrival's alone)
python harness/sim/run.py --scenario tidal_tomb --level 2               # ... its level 2, under water (the scenario's
                                                                       # runner `levels`: area, arrival, ways in and out)
python harness/sim/run.py --scenario tidal_tomb --level 3 --others      # ... its level 3, level 2 fought through, each level's crowd
python harness/sim/run.py --scenario tidal_tomb --level marinerbane     # ... Marinerbane's room, by level 3's west entrance
python harness/sim/run.py --scenario tidal_tomb --runs 8 --compare --instrument "eminently melodious"
                                                                       # ... with another instrument quality (+15 barding)
python harness/sim/run.py --scenario ossuary --runs 24 --compare      # the Ossuary's level 3 ("The Ossuary" below)
python harness/sim/run.py --scenario ossuary --level 2                  # ... its level 2 (--level 4: level 4)
python harness/sim/run.py --scenario cavernam --runs 24 --team phoenix_incubus   # Cavernam's level 3 ("Cavernam" below)
python harness/sim/run.py --scenario cavernam --level 2                 # ... its level 2
python harness/sim/run.py --scenario cavernam --level 1                 # ... its level 1 (the recall's level: no teleporter)
python harness/sim/run.py --scenario cavernam --level 4 --week normal --compare   # ... its frozen level 4 (a normal week's
                                                                       # numbers, "Cavernam level 4" below)
python harness/sim/run.py --scenario ssc --runs 32 --team phoenix_incubus   # Shadowspire Cathedral's level 1 ("Shadowspire Cathedral" below)
python harness/sim/run.py --scenario ssc --level 2                      # ... its level 2 (down level 1's strip, out up level 2's)
python harness/sim/run.py --scenario ssc --level 2 --no-others          # ... without its other players (on by default there)
python harness/sim/run.py --scenario petram --runs 32 --team phoenix_incubus   # Mount Petram's level 3 ("Mount Petram" below)
python harness/sim/run.py --scenario petram --level 2                   # ... its level 2 (--level 1: level 1, the recall's)
python harness/sim/run.py --scenario inferno --runs 96 --team "AlaFlambe, Bussin"   # Inferno's level 2 ("Inferno" below)
python harness/sim/run.py --scenario inferno --level 1                  # ... its level 1 (--level 3: level 3, through level 2)
python harness/sim/run.py --scenario time --team "AlaFlambe, Bussin" -- --vet-range 5   # Time Dungeon level 1's east part ("Time Dungeon")
python harness/sim/run.py --scenario aegis --level 3 -- --vet-range 5      # Aegis Keep's level 3 ("Aegis Keep"; the default --level 4)
python harness/sim/run.py --runs 98 --links "current, effective_barding=10"   # Mastery Chain links ("Mastery Chain links")
python harness/sim/bard_scan.py                                        # the live barding against the effective skill
# live against simulated (docs below, "Parity with the live runs"): a batch as live plays, then the comparison
python harness/sim/run.py --runs 144 --seed 17 --others --eerie --prior <main checkout>/harness/data/harness.db \
    --json -- --vet-range 5 > sim.jsonl
python harness/sim/parity.py sim.jsonl --db <main checkout>/harness/data/harness.db --logs <main checkout>/logs
# ... one team's live window against a batch of it as it was then ("Recalibrating"): the pinned loadout, the levels then
python harness/sim/run.py --runs 144 --seed 17 --others --eerie --prior <store> --team nightmare_fire \
    --pet-level NightmareA=14 --pet-level NightmareB=14 --pet-level "a searing imp=14" --json -- --vet-range 5 \
    > nf.jsonl
python harness/sim/parity.py nf.jsonl --team nightmare_fire --since 2026-10-25T12:00 --until 2026-10-25T18:00
# ... another scenario's level: the live visits whose spot lies in that level's area ("Weekly status" below for --week)
python harness/sim/run.py --scenario petram --level 3 --week challenger --runs 96 --seed 17 --prior <store> \
    --team "AlaFlambe, Bussin" --json -- --vet-range 5 > p3.jsonl
python harness/sim/parity.py p3.jsonl --scenario petram --level 3 --team "AlaFlambe, Bussin" --since 2026-12-14T00:30
python harness/sim/fight1822.py 1,2,...,24 [--log] [--trace DIR] [--harness DIR]   # the 18:22 live death replayed
python harness/sim/fight1820.py 1,2,...,48 [--awake] [--log] [--trace DIR] [--harness DIR]   # the 2026-10-21 18:21 blightmare death
python harness/sim/fight2227.py 1,2,...,12 [--log] [--trace DIR] [--harness DIR]   # the 2026-10-21 22:27 ping-pong at a ledge
python harness/sim/fight1853.py 1,2,...,12 [level1|level2] [--log] [--trace DIR] [--harness DIR]   # the 2026-10-22 18:53 red on the walk in
python harness/sim/fight2001.py 1,2,...,24 [--log] [--trace DIR] [--harness DIR]   # the 2026-10-22 20:01 reds in the east wing's dead end
python harness/sim/fight2203.py 1,2,...,24 [--log] [--trace DIR] [--harness DIR]   # the 2026-10-22 22:03 caster red at the east wing's mouth
python harness/sim/fight2343.py 1-24 [--log] [--trace DIR] [--harness DIR]          # the 2026-10-30 23:43 three caster reds and a Wall of Stone sealing the east wing (World.add_wall)
python harness/sim/fight1031.py 1157|1149|1123 1-24 [--log] [--harness DIR]   # Maus 3 2026-10-31: the death's approach (the consort lurking at her spot), the retreat, the wails (docs/NOTES.md "Maus 3 near-deaths")
python harness/sim/fight1805.py [1805|1804] 1-24 [--log] [--harness DIR]   # Tidal Tomb level 2 2026-10-31 18:05: dead between two zoas, a shellpod on him (docs/NOTES.md "Tidal Tomb level 2: dead between two zoas")
python harness/sim/fight1136.py [1136|1507] 1-24 [--log] [--harness DIR] [--set M.N=V] [-- runner args]   # Tidal Tomb level 2's walk out through the gate pocket, 2026-11-01 11:36 / 10-31 15:07 (docs/NOTES.md "Tidal Tomb level 2: the gate pocket's crossfire")
python harness/sim/fight2233.py 1-24 [--chase] [--log] [--trace DIR] [--harness DIR] [--set M.N=V]   # Tidal Tomb level 2 2026-11-10 22:33: the flight from two reds, the stand among the monsters (docs/NOTES.md "Tidal Tomb level 2: dead fleeing reds")
python harness/sim/fight1649.py 1-24 [--recast S] [--log] [--trace DIR] [--harness DIR] [--set M.N=V]   # Tidal Tomb level 2 2026-11-30 16:49: TAZZY and a field across the way out (docs/NOTES.md "Tidal Tomb level 2: TAZZY's field across the way out")
python harness/sim/fight2321.py 1-48 [--stam 24] [--no-hit-stam] [--log] [--harness DIR] [--set M.N=V] [-- runner args]   # Maus 2's walk-in fight 2026-11-03 23:20:59: the cover onto an abomination's tile, 47 -> 8 (docs/NOTES.md "A cover onto an abomination")
python harness/sim/fight2333.py 1-96 [--log] [--trace DIR] [--harness DIR]   # Maus 3's walk out 2026-11-03 23:32:37: an idle shadowguard by the way, ensnared twice, dead (docs/NOTES.md "Ensnared on the walk out")
python harness/sim/fight2136.py 1-24 [--live-box] [--log] [--harness DIR]   # Maus 3's mini-boss room 2026-11-04 21:36:25: --go-home from (5242, 587) under a custodian stand-in, IDLE_S 120 s after an abort (docs/NOTES.md "Dead in Maus 3's mini-boss room after a double step back")
python harness/sim/fight2337.py 1-96 [--late] [--alt nocover|potion] [--no-save] [--log] [--harness DIR] [--set tamer.COVER_NEAR_PETS=False]   # Maus 2's walk in 2026-11-05 23:37: a cover walk stalled by a world save (SaveLink: the server frozen 4.24 s, the proxy's 3 s rejection), then covers 20 off the pets (docs/NOTES.md "Dead on Maus 2's walk in (2026-11-05 23:37)")
python harness/sim/fight2301.py 1-24 [--no-refresh] [--no-hit-stam] [--log] [--harness DIR]   # Tidal Tomb level 1 2026-11-10 23:01: a bottomfeeder on the teleporter down refuses the step, the escape tries it again gripped (docs/NOTES.md "Tidal Tomb: dead at the teleporter down, gripped")
python harness/sim/fight1619.py 1-24 [--seconds S] [--no-refresh] [--no-hit-stam] [--log] [--harness DIR] [-- runner args]   # Tidal Tomb level 1 2026-11-13 16:19: the walk to the teleporter down through seven idle monsters by it, the dash into the bottomfeeder's grip (docs/NOTES.md "Tidal Tomb: dead at the teleporter down among its crowd")
python harness/sim/fight1625.py 1-24 [--wake S] [--no-frenzyfin] [--secs S] [--team T] [--log] [--harness DIR]   # Tidal Tomb level 3 2026-12-12 16:24:34: the pets patrolled onto a giant combustive zoa, an idle greater frenzyfin 13 off the spot (--wake 6.8: on AlaFlambe as live) (docs/NOTES.md "Tidal Tomb level 3: first live run, ...")
python harness/sim/fight0337.py [0337|0409|0848] 1-24 [--log] [--minutes M] [--set M.N=V] [--harness DIR]   # Maus 3 2026-12-13 00:03-00:09: two purgers and four bound souls walked away from, a passed-over master reanimator the pets fought (docs/NOTES.md "Maus 3: the patrol walked away from two corpse purgers ...")
python harness/sim/fight1800.py 1-24 [--log] [--harness DIR]   # Ossuary level 2 2026-12-13 18:00: beside an executioner through two executions, dead (docs/NOTES.md "The Ossuary: dead to an executioner's executions, level 2")
python harness/sim/fight1921.py 1-24 [--pouch S] [--log] [--harness DIR] [--set M.N=V]   # Ossuary level 2 2026-12-14 19:21: three reds, a Paralyze and the dump (docs/NOTES.md "The Ossuary: dead to three reds on level 2")
python harness/sim/fight0857.py 1-24 [--log] [--harness DIR] [--set M.N=V]   # Ossuary level 3 2026-12-16 08:57: a red flight among idle monsters (docs/NOTES.md "The Ossuary 3: the 08:57 flight past idle monsters")
python harness/sim/run.py --scenario ossuary --level 2 --runs 96 --reds --team "AlaFlambe, Bussin" --prior <store> \
    -- --vet-range 5                               # the Ossuary's level 2 with its reds ("The Ossuary: red players")
python harness/sim/fight1848.py 1-24 [--land-p P] [--log] [--seconds S] [--harness DIR] [--set M.NAME=V]   # Mount Petram level 3, Challenger week: 2026-12-14 18:47:47 a volt wisp awake on the pets 14 off Logan (docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan"); --land-p 1.0 its live cadence
python harness/sim/shot_scan.py --logs <main checkout>/logs --type "volt wisp" [TAG ...]   # one caster type's shots at us in live captures: at whom, from how far, its shock, Logan's exposure
python harness/sim/fight2017.py 1-24 [--at 2017|0032] [--lost-follow] [--log] [--seconds S] [--harness DIR]   # Mount Petram level 1, Challenger week: 2026-12-13 20:17 the walk in to the strip among four idols, the pets lagging, dead (docs/NOTES.md "Mount Petram: dead to the idols at level 1's strip"); --at 0032 the 2026-12-14 00:32 pass on follow, 100 -> 30 (docs/NOTES.md "Mount Petram: the four live strip passes of 2026-12-14")
python harness/sim/fight1753.py 1-24 [--live-pace] [--log] [--seconds S] [--harness DIR] [-- runner args]   # Aegis Keep level 2 2026-12-19 17:53: the walk to the teleporter (5874, 246) up among two chaos warriors and a skulker idle by its stair, the dash, the chaotic swings' bleeds (docs/NOTES.md "Aegis Keep: dead dashing for the level 3 teleporter"); --live-pace the live dash's step gaps; `-- --enter-via 5989 163 --enter-via 5874 246` the leg walked (the level's own ways fight it)
python harness/sim/soul_scan.py --logs <main checkout>/logs --since 20260101 --out <dir> [--summary]   # the forgotten soul, shadowguard and countess in the captures
python harness/sim/stealth_scan.py --logs <main checkout>/logs --out <dir> [--summary]   # the stealthers' emergences and bites against their known spawn spots, the consort's bleed
python harness/sim/value_scan.py --scenario mausoleum [--level 3] [--since 2026-10-15] --db <main checkout>/harness/data/harness.db [--json OUT]   # value an hour per creature type, zone and level from the store's hunt events, gold-only beside full value ("All dungeons: value an hour by creature type and level")
python harness/sim/value_scan.py --scenario mausoleum --loot-table [--until 2026-12-16T04:00] --db <main checkout>/harness/data/harness.db   # the corpses' loot items, data/sim/<scenario>_loot.json ("Value a kill: the loot items on the corpses")
python harness/sim/fight2330.py 1,2,...,96 [--log] [--trace DIR] [--harness DIR]   # the 2026-10-23 23:30 blightmare death, the pets off guard
python harness/sim/fight0038.py 1-200 [--log] [--trace DIR] [--harness DIR]   # the 2026-10-25 00:38 death vetting a pet in two casters' reach
# with red players (docs below, "Red players"): gold banked an hour with them, their numbers against the live ones
python harness/sim/run.py --runs 98 --jobs 16 --careers 14 --seed 17 --reds --others --eerie --prior <main checkout>/harness/data/harness.db \
    -- --vet-range 5
python harness/sim/red_scan.py <capture tag> ...                       # the live reds' evidence from the captures
python harness/sim/run.py --scenario tidal_tomb --level 2 --runs 96 --reds 1.2 --others --prior <store> \
    -- --vet-range 5                               # Tidal Tomb level 2 with reds, at Maus 3's arrival rate (a stress test; "Tidal Tomb: dead fleeing reds")
```

- Defaults added to the runner's arguments: `--pets --leave-recall <tome> --enter-recall <tome>
  --enter-rune Mausoleum --crawl --timeout <minutes>`, and the scenario's
  `runner` block: `--enter-via` the four teleporters Logan took in (two of them short hops on the
  second level) and `--leave-gate 5203 703 --gate-dest Totem`. The character starts at home (the DTF
  landing) with both pets, recalls to the gold gate on the first level, walks in, hunts, leaves by the
  crimson moongate to Totem and recalls home from there, by the runner's own rules. `--at-hunt` starts
  on the fight level instead.
- **Levels** (`--level NAME`, 2026-10-31): the scenario runner block's `levels` lists the dungeon's other huntable
  levels, each its `area` (the per-hour box), `start` (its arrival: the last `enter_via` teleporter's landing, where
  `--at-hunt` starts) and the `enter_via` / `fight_via` / `leave_gates` / `leave_via` it hunts by, over the runner
  block's (`scenario.select_level`); one entry, `default`, is the scenario's own. Ways in or out given after `--` still
  win (a given `--enter-via` drops the level's `--fight-via` too, a given `--leave-gate` its `--leave-via`), `--area`
  still overrides the box. The runs' summaries carry `level`, their traces' label `<scenario> level <name>`. The viz
  Sim page offers the levels, run.py's and the runner's options and the runner constants for `--set` from the code
  (docs/VISUALIZER.md §2.20).
- **Memory persists across runs** (user 2026-10-13). The runs are split into `--careers` (default
  CPU threads - 1, `DEFAULT_CAREERS`) careers. Each career runs one after another on one memory store, as the
  live runner keeps its store between runs: crawl priors, fights, avoided types, learnt teleporters. `--fresh`
  gives every run a new store. Summaries carry `career` and `career_run`. A career's next run starts `RUN_GAP_S`
  600 s of game time after the last one ended (live: median 685 s between Logan's runs), so the store's times read
  as live: the return rule's visits since `hunt_return.LIVE_SINCE` (game time starts 2026-10-21 00:00, `EPOCH`) and
  the crawl's recent kills. Before 2026-10-20 every run started at 2026-10-12 21:16, before that cut: the return
  rule never saw a career's visits.
- `--prior DB`: every career's store starts with DB's hunt history for the scenario's character (episodes and hunt
  job events older than `EPOCH`): the live store, so the crawl starts from the live zone knowledge and the return
  rule from the live visits, as a live run does. Without it a career starts empty and the crawl stays shallow
  (77 % of its time in zones 1-2 against the live 46 %).
- **Parallel runs**: one process per career (`--jobs` workers, default `cpu_budget.workers()`, 16), so the
  careers bound the parallelism. A batch runs on both threads of the upper half of the cores (CPUs 16-31, the second
  chiplet; `cpu_budget.cpus()`) at idle priority, live task or not: never on the game's chiplet (user 2026-12-19;
  docs/NOTES.md "The game's chiplet"). While a live task plays the lag governor (`sim/governor.py`) runs at most 16,
  4 once the proxy's lag median reaches 150 ms, none at 500 ms (docs/NOTES.md "Simulator speed").
  The desktop has 16 cores / 32 threads (user 2026-10-13).
- **Result cache**: a batch whose code (every file under `harness/` but tests and stores), install map files,
  `--prior` rows and arguments were simulated before prints the stored summaries at once (`sim/cache.py`, the main
  checkout's `logs/sim_cache`, 7 days; `sim cache: <key> hit` on stderr); `--no-cache` simulates, `--log` and
  `--trace` always do.
- Each run prints a row (kills, gold, gold banked, the loot items' value banked, the full value banked, damage taken,
  deaths, pet deaths, vet uses, potions, rule violations); `all:` aggregates (kills and gold per game hour,
  `value_banked_per_h`: gold and loot items banked a game hour, the measure since 2026-12-16 ("Value a kill: the
  loot items on the corpses"), deaths per hour, runs with a death /
  a pet death / a pet left behind, crashes, violations; `pet_deaths`: the pet deaths' readouts summed); `--compare`
  sets the runs per hour on the level beside the live trip's; `--json` prints every run's summary (with
  `death_causes`: who did the damage in the 15 s before a death; `pet_deaths`: each pet death's readout, who hurt it
  and what healed it in its last 15 s, where it and Logan stood, his distance at its hits, `vet_reach`, who fought it,
  the other pets, the runner's intents meanwhile; `junctures`, `kills_by`, `bard`, ...; `kills_unbarded`: our kills
  with no bard skill of ours at them, any answer, a provoked pair both (`World` `Mob.barded`, since 2026-11-05), and
  `all:`'s `kills_unbarded_share`); `bard_lat` and `all:`'s `bard_latency`: of our kills that fought us (World
  `Mob.aggro_t`, its first tick on the player or a pet), how many got our first bard skill (`Mob.bard_t`, any answer)
  before that, in the fight (seconds to it: p50, p75, p90; the share within 5 and 10 s) or never (the fight's length:
  p50). Its live counterpart is `sim/bard_lat_scan.py` (docs/NOTES.md "Shadowspire Cathedral: the bard skills' delay").
- Seeds make runs reproducible (the world's randomness and the runner's `--seed`).
- `--others`: other (blue) players on the fight level (the scenario's `others`, "Other players" below). Off by
  default, so batches stay comparable with the earlier ones; `all:` then adds an `others` block (in-view numbers
  against the captures', their kills, the runner's "All Kill" at a monster on one, opens of their corpses, seconds
  engaged on a monster fighting one before ours hurt it, kills lost to their loot rights).
- `--eerie`: the Field of Souls' eerie corpses (the scenario's `eerie`, Halloween 2026-10-17 to 10-24): one appears at
  one of the 11 live spots at `per_h` an hour, lies `lifetime_s`, and goes when another player stands within 2 of it;
  the pack holds `jars` empty soul jars. Off by default. The runner's `--soul-jars` walks to them (docs/HUNT_LOOP.md
  "Soul jars").
- `--json` summaries also carry the runner's own records as the live store keeps them (`visits`, `fights`,
  `death_events`, `leave_events`), the monsters met by type (`met`) and the eerie corpses (`eerie`): sim/parity.py
  reads them.

## Pieces

| File | What it is |
|---|---|
| `sim/clock.py` | `SimClock` + `install()`: every loaded harness module's `time` becomes a view of the virtual clock (`monotonic`, `time`, `sleep`, `strftime` on game time), so the runner's 100+ direct `time.*` calls run unchanged. `sleep(dt)` advances the world. |
| `sim/link.py` | `SimLink`: `act`/`send` (walks get their sequence number, as the proxy stamps them), `state`/`movement` (the server's position as movement truth, the client model's snapshot, events), `wait`/`pos`/`open_containers` from `agent_link.Link`. A state read costs 20 ms of game time, a packet 2 ms. |
| `sim/world.py` | The server (module docstring): walking by `pathfind.Walk.can_walk` on the install's map (z from the map), line of sight by `los.Sight`, monster and pet AI, other players (`--others`), bard skills, vet supplies, potions, Stationary Penalty, corpses and loot, the rune tome (escape.py's gump layout), our death. |
| `sim/packets.py` | The S2C packets in the Outlands V10/V12 shapes the world model reads. |
| `sim/scenario.py` | Loads `harness/data/sim/<name>.json` (its `inherit` takes the named blocks of another scenario: Tidal Tomb has Logan's tamer block, pack, bard, vet, potions and the engine defaults from the Mausoleum's), builds each creature's spec from the wiki stats and the capture (its docstring gives the order of evidence), puts the character's Mastery Chain in (`sim/chain.apply`) and Logan's pets last (`sim/pets.select`); the barding numbers from the effective barding skill (`bard_eff`, `bard_chance`, `bard_secs`, `song_share`). |
| `sim/chain.py`, `data/sim/mastery_links.json` | The Mastery Chain as an input ("Mastery Chain links"): the link types the simulator models with their values per material (the wiki's table), `run.py --links` specs, Logan's chain (his tamer file's `chain`). |
| `sim/bard_scan.py`, `data/sim/bard_observed.json` | Logan's live barding answers (the hunt task logs) at the effective barding skill his songs printed: each type's difficulty per skill, the duration rule's check ("Barding from the effective skill"). |
| `sim/pets.py` | Logan's pets ("Pets, teams and perks"): the Guide's stats at each pet's level, its abilities, the Taming Bestiary's perks and the Healer's Codex; the team and loadout `run.py --team / --bestiary` pick; how a pet takes the monsters' numbers measured on a reference pet. |
| `sim/tamer_scan.py` | Reads the Healer's Codex, the Taming Bestiary loadouts and the pets' Guide values from the memory store's gumps into `data/sim/tamer/logan_wolf_observed.json`. |
| `sim/calibrate.py` | The capture extractor that writes `<name>_observed.json` for the region and captures of the scenario's `calibration` block (`--scenario`; its rules are in the file's `rules`). Red players are no creature type. |
| `sim/kb_scan.py` | A dungeon's wiki stats from the memory store's wiki rows (Creatures List rows at a location, the tameables' follower abilities, chosen patch notes): `tidal_tomb_kb.json`. |
| `sim/run.py` | Runs, pool, careers (their clock and `--prior` memory), aggregate, comparison with the first trip. |
| `sim/parity.py` | Live against simulated, per hour on the level, with the live 95 % interval ("Parity with the live runs"). |
| `sim/armor.py`, `sim/armor_scan.py` | The player's armor ("Player armor"): the Outlands rule and a suit's AR; the scan of Logan's captures that tests the rule and fitted `player_melee_k`. |
| `sim/shove_scan.py` | Shoves and stamina in the live captures (the walking rules of "Shoving and stamina"). |
| `sim/stealth_scan.py` | The stealthers' emergences from hiding and their bites in the live captures, against their known spawn spots (the closed area's reach), and the numbers on a victim after a bite (the consort's bleed). |
| `sim/cast_scan.py` | Cast and flight times of the monsters' and pets' ranged attacks in the live captures (0x6E -> 0xC0 -> '-N'), per type ("Cast and flight times"). |
| `sim/trace.py` | A run's trace (`run.py --trace`, `fight*.py --trace DIR`): every mobile's record each tick and the combat events, read by the viz Sim page ("Traces"). |
| `sim/viewmap.py` | The Sim page's map underlay (floor/wall PNG chunks) and line of sight, for viz_server's `/api/sim/map` and `/api/sim/los`. |
| `sim/reds.py` | Red players (`--reds`, `World.add_red`): arrivals, Tracking, the walk graph across levels, the kits, the PvP rules ("Red players"). |
| `sim/red_scan.py`, `sim/entry_scan.py` | Every red-player encounter in the live captures, and where players appear and leave on Maus 3 (the evidence of "Red players", docs/NOTES.md "Red players met live"). |
| `sim/dmg_scan.py` | Live damage on Logan by attacker (special by its animation and delay, a ground item, melee, ranged, red, poison) per hour on a level from captures; `--sim` the same table from run.py's `player_damage_by` ("Mount Petram: fixing the gaps"). |
| `sim/value_scan.py` | The runner's kills per creature type, zone and level from the memory store (read-only): gold and priced items a kill, fight seconds, hits lost, value an hour by the crawl's seek cost, the deaths and pet deaths each took part in; the visit rows' value and deaths an hour per level ("All dungeons: value an hour by creature type and level"). |
| `sim/fight1949.py`, `sim/fight1822.py`, `sim/fight1820.py`, `sim/fight2330.py`, `sim/fight0038.py` | Live fights replayed from the capture's positions over many seeds, the deployed runner (`--harness`) against the current one. `fight2330` also sets the runner's state as live (the pets on a dropped 'All Kill', following, taken for guarding) and places another player's party on a reanimated daemon. `fight0038` gives its two casters the capture's cadence and `ranged.area_r` (a spell landing on every one of our side within `area_r` of its victim and in the caster's range, sight or not: the live 00:38:37.7-44.7 lightnings and fireballs on Logan and all three pets at once); no scenario type has `area_r`. |
| `harness/los.py` | Line of sight (ServUO `Map.LineOfSight`), shared with the live harness: 61 of 61 server answers on the trip agree (59 accepted targets seen, both "Target cannot be seen." blocked) once our z comes from the map; ~100,000 checks/s. |
| `data/sim/mausoleum.json` | The scenario: player, his tamer block (`tamer`: character and team; the pets in `data/sim/tamer/`), pack, tome rows, bard/vet/potion numbers, defaults, specials, 74 spawns (checked against the live sightings 2026-10-20), eerie corpses, other players, the trip reference. Every number has its evidence in a `note`. |
| `data/sim/mausoleum_kb.json` | Wiki stats of 31 creatures, both pets, 22 mechanics, with knowledge ids. |
| `data/sim/mausoleum_observed.json` | The capture's observations (86 KB), every number with its sample size. |
| `data/sim/<scenario>_loot.json` | The corpses' loot items from the runner's live kills (`sim/value_scan.py --loot-table`, generated, committed; mausoleum, ossuary, inferno): per level, per type its items and their share of its kills, the level's pool and big drops ("Value a kill: the loot items on the corpses"). |
| `data/sim/tidal_tomb.json`, `_kb.json`, `_observed.json` | Tidal Tomb: the scenario ("Tidal Tomb" below), the wiki's 41 creatures and 7 patch-note mechanics (kb_scan), the observations of captures 20261024_102346 and 20261024_225113, three levels (calibrate). |
| `data/sim/ossuary.json`, `_kb.json`, `_observed.json` | The Ossuary ("The Ossuary" below): four levels in two boxes, 292 spawns, specials of 19 types, level 2's own live trip; the wiki's 88 creatures (kb_scan) and 5 by hand; the user's four visits of 2026-10-28 and 10-31 and the runner's level 2 of 2026-11-06 (calibrate). |
| `data/sim/cavernam.json`, `_kb.json`, `_observed.json` | Cavernam ("Cavernam" below): four levels in four boxes, 183 spawns, specials of 15 types, the creatures upscaled (`upscale`); the wiki's 69 creatures (kb_scan) and 4 by hand; the user's three visits of 2026-10-31 and his level 4 visits of 2026-12-16 (calibrate; `calibration.tag_boxes`, `weeks`). |
| `data/sim/inferno.json`, `_kb.json`, `_observed.json` | Inferno after its revamp ("Inferno" below): levels 1-3 in three boxes (levels 4 and a side room boxed, not hunted), 275 spawns, the lava pool, the fire rain, the charges and the burn victim's fragments; the wiki's 38 creatures (kb_scan, the old dungeon's), 18 by hand and 8 rows changed by hand; the user's three trips of 2026-12-14 (calibrate). |
| `data/sim/time.json`, `_kb.json`, `_observed.json` | Time Dungeon level 1 ("Time Dungeon" below): the level box, the east part's four crawl boxes, 50 spawns, the slams' knockbacks, the corpser's fumes, the scouts' spike traps; the wiki's 204 Time Dungeon rows, 13 rows' hits by hand; the user's seven trips of 2026-12-17 (calibrate). |
| `data/sim/tamer/logan_wolf.json`, `_observed.json` | Logan the tamer: skills, species, the 8 pets, 5 team presets, the live anchors, the perk tables (hand-authored, each block with its evidence); the scan's codex, loadouts and Guide values (generated, committed). |
| `sim/hgworld.py`, `sim/hgscenario.py`, `sim/run_hg.py`, `data/sim/hunting_grounds.json` | The Hunting Grounds deer event (a separate world for `loop_hg.HGLoop`, "Hunting Grounds simulator" below): `HGWorld`, its calibration loader, the batch CLI, the measured numbers and live gump templates. |
| `sim/ocean.py`, `sim/ocean_run.py`, `sim/ocean_scan.py`, `data/sim/ocean.json` | The ocean for the fishing runner (a separate world for `loop_fishing.FishingLoop`, "The ocean" below): `OceanWorld`, the batch CLI, a capture's rates an hour for the parity check, the measured numbers. |

## Calibration (2026-10-13)

What the capture and the wiki fixed:

- **Creature hits are the wiki's**: every creature that died in view took exactly its wiki Hits + 1 in
  "-N" numbers (shadowguard 8001, shade wolf 5001, bound soul 8001, corpse purger 7001, ...). Gold on the
  corpse is the wiki Gold Value (lifted medians within -5..+17 %). A lift within `world.LIFT_GAP_S` 0.5 s of the last
  one taken is refused as live: "You must wait another moment before you may pick up an item from here." and `27 05`
  (metric `lift_waits`; the store's 144 refusals, docs/NOTES.md "Loot left in corpses").
- **Our pets' real hits** come from the "-N" numbers vs the 0xA1 share: the gravebug ~4.5 hits per point
  (450), the phoenix ~6.6 (660). Their attack periods from the attack animations: 1.91 s and 1.80 s;
  their hits from the attributed numbers (gravebug median 76, phoenix 198-238). The phoenix's damage x 1.373 since
  2026-10-20 from 134 live kills ("Parity with the live runs").
- **Monster melee on pets** from the attributed hits (shadowguard 20-44, shade wolf 18-37, nightstalker
  21-79, ...), swing ~3 s; types never fought take the wiki melee x 0.5 (the observed/wiki ratio).
  Casters' spells are [INFERENCE] (the wiki's spell damage x 0.5 every 6 s): none was attributable.
- **Barding**: the wiki formula `max(S/100 - difficulty/100, 0.33 x S/100)` with S = 149 fitted by
  maximum likelihood to the trip's 47 answered attempts; durations and refusal texts as the trip's. Since
  2026-10-20 the live success rate by type where it has 10+ attempts (`bard.observed`). Since 2026-10-26 everything from
  the effective barding skill and each type's live-fitted difficulty ("Barding from the effective skill").
- **Aggro range 10** with sight (2026-10-15 audit below: 210 of 211 war-mode flips with the nearest of us
  seen at 1-10 tiles). It was 13 for a day on the user's guess ("I think its 12 or 13"), 10 before that,
  from the capture's war-mode switches 1-13 tiles from us, median 7. The wiki's flat 20-tile Perception
  Range put the sim's banshees on us from across the room (6 of 9 deaths).
- **Threat** (revised 2026-10-15 on the user's word: "Any mob that 'sees' Logan before it sees a pet is
  going to aggro on him directly"): a monster goes for the nearest of us it sees within its aggro range,
  a pet on a tie. (2026-10-13 to 10-15: any guarding pet within 6 tiles of us drew it, `guard_draw_r`,
  seen or not: too kind to a player walking ahead of his pets.) Since 2026-10-20 a guarding Tank in its sight within
  its range + 3 takes it instead with `tank_draw` 0.9 (the live first contacts; "Parity with the live runs"). Damage
  builds threat x 4.0 for the gravebug (Tank) and x 0.3 for the phoenix, fitted so the gravebug takes most of the
  damage as live. Our aggressive acts add 400, but only before any pet has hurt the monster.
- **Specials, from what reached Logan** (all 23 of his hits were these; the cadences, chances and
  numbers below are the 2026-10-13 calibration, revised where the "Monster mechanics audit" says so):
  - Bleeds: 8-10 every 3 s for 5 ticks, then "You are no longer bleeding.".
  - The bound soul's bleed lands on everyone within a tile (an opener of 23-32, 2 per 19 swings with
    Logan beside it) [INFERENCE: area].
  - The vampire bat's bleed hits its target.
  - The nightstalker's Charge: a jump up to 12 tiles every ~8.5 s, 37-42 on up to 3 within a tile.
  - The vampire countess' transfix (three fights over 20261012_210013, 20261013_173449 and _204518):
    an attempt every ~5.3 s; with no copy of hers up half succeed (6 of 12), with one up none (0 of
    5). Each hits the pet for 36-45 at once and makes a hostile copy of it, with the pet's name, that
    wakes 0-2.5 s later, goes for any of us but its original within 3 tiles (live, 4 of its 10 hits
    were on Logan, 28-37 each) and vanishes after 9.9-11 s (n=6). Until then the pet itself stands
    transfixed: no step, no attack.
    About 2 % of her transfixes take Logan instead (`player_share` 0.018: 2 on him live against 110 pet copies):
    "The creature overpowers your will and transfixes you!", no copy, his steps denied and his item uses
    refused for 11.1 s, then "You are no longer hindered." (`World.transfix_player`). A pet command meanwhile gets
    "You have been silenced and cannot speak." and the pets don't take it (live 2026-10-17 15:27:06, 2026-10-21
    09:49:20; `World._speech`, metric `silenced`).
  - The corpsebride's wail, every 7.6 s: 13-25 on each of us within a tile 75 % of the time (the pets
    beside it live: about 18 of 24), 20 % at 2-3 tiles (Logan: 2 of 11) [INFERENCE: an area hit].
  - The shade wolf's Vanish: 4.3-15 s into a fight, then every 19-22 s, it is unseen and can't be hit
    for 3.5-6 s. It comes back on the target it had, with a swing at once.
- **Barding songs** (2026-10-13, the second trip): a bard skill at the ground plays a song for 15
  minutes, 10 s between songs: less damage to us and the pets from creatures (bleeds and area hits
  too), more healing received, more damage by us and the pets. 15.0 % each on the second trip, 17.7 %
  since the user's Effective Barding links (the crawl, 20261013_204518), which also lengthened the
  bard skills' effects ~18 % (discord 71 s, peace 43 s, provoke 36 s). Since 2026-10-26 both follow the effective
  barding skill ("Barding from the effective skill").
- **Moongate menus** open with the last destination selected, as live; the runner then presses Travel
  on the first menu. A double-click on a gate within a tile opens its menu, and Travel works from
  there, as Logan left on the crawl.
- **Pet pace**: one step per 0.21 s out of war mode (n=470 and 471, capture), the pace of our run;
  `calibrate.py` writes it as `step_interval_s_not_fighting` (2026-10-13; 0.3 s before, uncited).
  The world's step and swing timers keep their cadence across its 0.1 s ticks (`World._due`). Before
  that fix every 0.21 s step re-armed from the tick it fired on, so pets walked at 0.3 s anyway and
  fell 9-10 tiles behind a runner leaving a room.

`run.py --runs 24 --minutes 30 --compare`, per hour on the level (sim 8.7 h over 24 runs; the trip 13.1 min):

| | sim | trip |
|---|---|---|
| kills | 66 | 115 |
| damage to us | 1453 | 1703 |
| vet supplies | 121 | 197 |
| heal potions | 26.5 | 27.5 |
| provocations | 0 | 18 |
| discord success | 0.58 | 0.60 |
| peace success | 0.53 | 0.57 |
| gravebug : phoenix damage taken | 6.3 | 9.5 |

The runner kills at about 58 % of Logan's rate there: it explores an unknown floor (85 crawl waypoints)
where he walked straight to the next pack, and waits for mobs to come rather than opening (user
2026-10-12). The 0 provocations were a runner bug that only the simulator's link exposed, not a choice: every
one ended "no second target" until 2026-10-26 (below, "Provocation never went out").

## What the simulator found (and what was fixed)

- **The crawl never moved with our pets out** (fixed, `crawl.py`): our own pets fell through to the
  monster branch of `Crawl.observe` (threats.identify calls every non-human a monster), so they were
  "targets in reach" and the crawl held at its waypoint for minutes.
- **Pets counted as attackers** (fixed, `loop_hunt.attackers`): a war-mode pet adjacent to us while we
  took damage was "attacking us", so two pets beside us made the two-attacker leave rule fire. Now a
  pet line or a non-attackable notoriety excludes it (also in `tamer.pet_attackers`).
- **Resting after the run's time was up** (fixed, `loop_hunt.go_back`): a leave at the end rested at home
  before noticing; it now stops at once.
- **Pets left behind vs dying while waiting for them** (`tamer.follow`; first calibration, before aggro 10
  and the threat fit): recalling at once after a low-hits leave left a pet more than 3 tiles off behind
  in 13 of 24 runs; standing 3 s for the pets killed us in 8 of 16 (bleeds and ranged hits finish us during
  the wait and the cast). Now a hurt leave
  falls back from the attackers while the pets come (`FALLBACK_*`), a leave for a pet while we are fine
  waits the full 10 s. On the final model 6 of 24 runs still leave a pet behind and 6 of 24 die once in
  30 minutes: the leave thresholds are the open question (below).
- **Thresholds** (24 runs x 30 min each, final model):

  | runner arguments | kills / game h | deaths / game h | runs with a pet left behind |
  |---|---|---|---|
  | defaults (`--leave-at 0.35`, `--heal-at 0.80`) | 58.0 | 0.60 | 6 |
  | `--leave-at 0.5` | 47.5 | 0.23 | 13 |
  | `--leave-at 0.5 --heal-at 0.9` | 52.6 | 0.56 | 11 |
  | `--leave-at 0.6 --heal-at 0.9` | 34.5 | 0.35 | 14 |

  Leaving earlier trades kills for deaths, and every extra leave is another chance to strand a pet.
  Deaths cluster in the shade wolf room at (5180, 710) (several melee mobs at once) and under banshees
  (5205-5210, 705-720). Nothing adopted as a default: the monsters' damage to the player is the least
  calibrated number (23 hits on the trip), see the captures wanted.
- **Recall ping-pong once the vet supplies ran out** (fixed, `tamer.rested`): with no supplies the rest
  counted every pet as rested, so a pet below `--pet-leave-at` made the run leave on arrival, rest,
  recall in and leave again, up to 436 recalls in a game hour (17 of 48 one-hour runs). The rest now
  waits for natural regeneration to `--pet-heal-at` and stops the run past `--rest-timeout`.
- **One-hour runs** (48 x 60 min each, defaults, after that fix):

  | measure | pets step 0.3 s, 59 vet | pets 0.21 s (captured) | + 200 vet supplies |
  |---|---|---|---|
  | game hours | 28.8 | 32.3 | 36.6 |
  | kills / hour on the level (trip: 115) | 69 | 71 | 72 |
  | gold / game hour | 50,800 | 48,700 | 63,100 |
  | deaths / game hour | 0.52 | 0.28 | 0.36 |
  | runs that strand the gravebug on a hurt leave | 10 | 6 | 6 |
  | runs out of vet supplies | 27 | 33 | 0 |
  | median run length (of 60 min) | 38 | 45 | 60 |

  Kills (first batch): banshee 610, shadow minion 371, apparition 220, vampire bat 82, shadowguard 73,
  shade wolf 60, nightstalker 3, reanimated knight 2 (median time from target to kill: shadow minion
  14 s, vampire bat 15 s, shade wolf 18 s, banshee 22 s, shadowguard 30 s, apparition 32 s; 53
  apparitions dropped as unengaged). Deaths in the last batch (13): 4 to a nightstalker and 3 to shade
  wolves, mostly in the room at (5177-5182, 699-711); 3 under banshees (5207, 704-716); 3 to shadow
  minions (5207, 691-695, and one at home after a leave on 30-odd hits).
- **How monsters got onto us instead of the pets** (the first aggro rule, 13 seeds, 240 times a
  monster picked us; replaced the same day, below):
  - 154: **the first sighting**. A monster picks the nearest of us within its 10-tile aggro range
    (guarding pets first, but only those in range and sight). The runner walks first and the pets
    follow 1-3 tiles behind (live too: within 3 tiles at the end of 16 of the trip's 22 10+ step walks),
    so a monster at 9 tiles sees only us. With the pets at 0.3 s a step they fell 9-22 tiles behind
    the runner's 0.20 s run and this was most deaths; the capture's 0.21 s (n=470) halved them.
  - 40: the pets were in range but out of the monster's sight (around a corner or a door).
  - 46: **our aggressive acts**: Discordance/Peacemaking/"All Kill" at it adds 400 threat on us (user
    2026-10-12: aggressive acts pull aggro); a pet must deal 100+ (gravebug, x4) to take it back.
  - It then stays on us: it switches only to a pet with more threat, and both guarding pets go for the
    same monster (the nearest one on us). Seed 2: a nightstalker took us at 9 tiles (pets 12), both
    pets fought the reanimated knight, and the nightstalker hit us 43 then 34 (the knight 23) and
    killed us from full hits in 3 s; the runner had just discorded the knight.
  - Live, that rule is harsher than the server (docs/NOTES.md "Guarding pets take a monster's aggro"):
    on the trip all 11 monsters we hadn't acted on went to a pet first, and none of Logan's 23 hits in
    13 minutes was an ordinary swing or spell from a monster that had picked him. They were bleed ticks
    and openers (bound souls, a vampire bat), one nightstalker Charge (an area hit, knowledge #14625:
    the -42 on him landed with a -37 on the gravebug) and the countess' transfixed copies.
- **The revised aggro and specials** (2026-10-13; 48 x 60 min, defaults, 200 vet supplies):

  | measure | old rule | revised | revised, `--pet-leave-at 0.35` |
  |---|---|---|---|
  | game hours | 36.6 | 41.6 | 44.9 |
  | kills / hour on the level (trip: 115) | 72 | 78 | 79 |
  | gold / game hour | 63,100 | 74,000 | 74,300 |
  | damage to us / hour on the level (trip: 1,703) | 1,321 | 71 | - |
  | heal potions / hour on the level (trip: 27.5) | 23.8 | 0.9 | - |
  | deaths / game hour | 0.36 | 0.17 | 0.18 |
  | runs that strand a pet | 6 | 0 | 1 |
  | runs with a pet death (the gravebug in 10) | 0 | 10 | 2 |

  The risk moved from us to the tank:
  - Leaving at `--pet-leave-at` 0.20 (90 of 450 hits) is too late: in 6 of the 10 the run was already
    leaving for the gravebug (below 20 %) when it died during the "All Follow Me" and the recall,
    with monsters still on it; in 3 it died before the leave. At 0.35, 2 runs of 48 lose it
    instead of 10, at no cost in kills.
  - We take far less than Logan did: 71 an hour against his 1,703. That isn't distance: the runner
    stood within a tile of a fighting monster as often as Logan (13 % of the time a war-mode monster
    was in view vs 12 % live). It is the route: the crawl never reached the bound souls and corpse
    purgers (x 5261-5277, y 645-661) where Logan took two bleeds. His other damage was one countess
    fight, so the trip's 13 minutes are one sample, not a rate.
- **The loop crawl** (`--crawl-loop`, 2026-10-13). This batch includes the pace-grid fix, the shade
  wolf's Vanish and the copies picking any of us. 48 x 60 min, `--pet-leave-at 0.35`, 200 vet
  supplies:

  | measure | zone crawl | loop crawl |
  |---|---|---|
  | game hours | 37.7 | 25.1 |
  | kills / hour on the level (trip: 115) | 78 | 107 |
  | gold / game hour | 74,200 | 79,700 |
  | damage to us / hour on the level (trip: 1,703) | 102 | 686 |
  | heal potions / hour on the level (trip: 27.5) | 1.3 | 7.9 |
  | deaths / game hour | 0.21 | 0.68 |
  | runs with a pet death | 3 | 9 |
  | runs that strand a pet | 3 | 6 |
  | median run length (of 60 min) | 60 | 34 |

  - Looping kills at about Logan's rate and dies three times as often. 7 deaths were to the countess'
    copies (5184-5188, 681-682), where Logan fought and survived by running. 5 were in the
    nightstalker room (5180-5182, 704-715), which Logan never entered: he only saw its wolves and its
    nightstalker from 18 tiles. 3 were to shade wolves, 1 each to a banshee and a corpsebride.
  - The tour (85 waypoints, nearest next from the exit) takes the nightstalker and countess rooms at
    stops 7-11 and the east at 29-33 and 49-80. So no run reached the bound souls before it ended:
    none killed one.
  - Our damage in 8 x 30 min (1,736) was the nightstalker's Charge landing beside the pet it fought
    (867) and the countess' copies (772); the rest was under 40 a source. With guarding pets,
    monsters picked us almost only while the pets were following (the leave) or on "All Kill".
- **With the real way out** (the crimson moongate; 49 x 60 min, `--pet-leave-at 0.35`, careers of 7
  runs on one memory store):

  | measure | zone crawl | loop crawl |
  |---|---|---|
  | game hours | 22.9 | 4.3 |
  | kills / hour on the level (trip: 115) | 80 | 87 |
  | deaths / game hour | 1.14 | 10.07 |
  | runs with a death / a pet death (of 49) | 26 / 24 | 43 / 41 |
  | median run length (of 60 min) | 19 | 3 |

  - Most deaths happen on the walk out: 24 of the zone crawl's ended "moongate: died", 42 of the
    loop's. They cluster in the countess' room (5175-5190, 680) and at the gate (5200-5205, 695-700).
  - The gate is reachable from the west rooms only through the countess' room, 50-110 steps; from the
    arrival, through the nightstalker room (114 steps from (5207, 721)).
  - The loop reaches the nightstalker room 3 minutes in, takes the first leave there and dies on the
    way out in almost every run. A career's memory doesn't save it: it dies before it has a fight to
    learn from.
  - With the same rules, the zone crawl's death rate went 0.18 -> 0.66 a game hour (fresh memory)
    once recall-anywhere was gone.
- **Heal in place, out of the nightstalker room** (user 2026-10-13; the scenario's `runner` block then
  added `--heal-in-place --crawl-avoid 5170 690 5188 718`, the room reopened later the same day, below;
  49 x 60 min, careers, `--pet-leave-at 0.35`):

  | measure | zone crawl | loop crawl |
  |---|---|---|
  | game hours | 35.4 | 18.1 |
  | kills / hour on the level | 80 | 84 |
  | gold / game hour | 74,000 | 66,600 |
  | deaths / game hour | 0.39 | 2.10 |
  | runs with a death / a pet death (of 49) | 14 / 7 | 38 / 22 |
  | leaves / game hour | 1.0 | 2.1 |
  | median run length (of 60 min) | 60 | 18 |

  - The loop now reaches the east: 19 bound souls and 13 corpse purgers killed.
  - It still dies too often. 25 of its 38 deaths are on the walk to the gate, clustered at
    (5200-5210, 690-700), the banshee room around the gate, and in the countess' room.
  - Before the loot fix (below), 19 runs ended on "to the corpse: no route".
  - With heal potions between steps on the walk out (user: "I just run and heal and hope for the
    best, with pets guarding"; `drink_on_the_run`), 49 more runs: 10.1 potions a hunting hour (was
    6.9) but deaths 2.35 a game hour, no better. The walk out is as dangerous for a real player
    (user: banshees catch players on their way to the gate too).
- **An unreachable corpse ended the run** (fixed, `loop_hunt` loot): the walk to it raised Abort("no
  route"). Now that corpse is left.
- **The second trip's model, and the barding songs** (capture 20261013_173449; 2 x 49 x 60 min per
  arm, seeds 0 and 1000, careers, `--pet-leave-at 0.35`, heal in place, out of the nightstalker room).
  The transfixed pet now stands out of the fight for the copy's ~11 s, one copy at a time; the
  corpsebride wails; `--songs` (default on) keeps the three songs up.

  | measure | zone, songs | zone, no songs | loop, songs | loop, no songs |
  |---|---|---|---|---|
  | game hours | 78.3 | 80.8 | 40.7 | 33.6 |
  | kills / hour on the level | 85 | 82 | 89 | 87 |
  | gold / game hour | 78,400 | 75,700 | 67,300 | 69,400 |
  | deaths / game hour | 0.33 | 0.31 | 1.70 | 2.11 |
  | runs with a death / a pet death (of 98) | 26 / 7 | 25 / 13 | 69 / 38 | 71 / 46 |
  | damage to us / hunting hour | 121 | 118 | 946 | 909 |
  | damage to the pets / hunting hour | 8,479 | 11,027 | 18,628 | 20,294 |

  - The songs spare the pets: about half the runs with a pet death in the zone crawl, a fifth fewer
    deaths in the loop. Our own damage doesn't fall: most of it is now the corpsebride's wail, the
    transfixed copies and, in the loop, the nightstalker (174 an hour, though the crawl stays out of
    its room) [INFERENCE: its Charge reaches 12 tiles, onto us passing the room on the way to the gate].
  - The loop still dies five times as often as the zone crawl.
- **With the crawl's updates** (20261013_204518: the barding after the links, the transfix hit on the
  pet, the gate double-clicked from a tile, songs on the way in, the teleporter pet fix; same 2 x 49 x
  60 min per crawl, songs on): zone 83 kills a hunting hour, 0.34 deaths a game hour, 10 runs of 98
  with a pet death; loop 84 kills, 1.47 deaths, 35. No run failed at a teleporter (2 of 14 had before
  the fix).
  - Against Logan's crawl on the same level (12.7 min, his loop plus the nightstalker room and the
    east): 137 kills an hour, ~780 damage an hour to him, no death. The simulated loop takes about as
    much damage (961) but kills 40 % slower and dies. He fought nearly without a break (595 of 764 s,
    6 engagements, the longest 11 kills); the gap is in how fast the next fight starts and ends, not
    in the damage [INFERENCE].
- **The nightstalker room open, and aggro management** (user 2026-10-13; `aggro.py`, docs/HUNT_LOOP.md
  "Aggro"; the vampiric consort spawned where Logan met one; 98 x 60 min per arm, `--jobs 16 --careers
  14`, `--pet-leave-at 0.35`; "off" = `--pull-budget 0 --no-reposition --never-aggro none`):

  | measure | zone, aggro on | zone, off | loop, aggro on | loop, off |
  |---|---|---|---|---|
  | deaths / game hour | 1.10 | 0.81 | 3.19 | 3.85 |
  | runs with a death / a pet death | 50 / 47 | 42 / 44 | 45 / 73 | 45 / 79 |
  | kills / hunting hour | 79 | 80 | 89 | 91 |
  | median run (min) | 21 | 26 | 3 | 3 |
  | the consort's damage on the pets | 0 | 0 | 108 | 843 |

  - With the room open both crawls die far more (the zone crawl had 0.34 deaths and 10 pet-death runs
    with it closed). Most pet damage in the loop is the nightstalker's (6,000 an hour).
  - The aggro rules keep the consort off (843 -> 108) and help the loop a little; the zone crawl is
    within noise or worse.
- **The gravebug's Devour mid-fight** (fixed 2026-10-13 on the user's question; docs/NOTES.md "Aggro
  management"): the simulator fed it 36 every 14 s and only out of a fight; live it feeds 54 every
  15 s, mostly mid-fight. Same arms after the fix:

  | measure | zone, aggro on | zone, off | loop, aggro on | loop, off |
  |---|---|---|---|---|
  | deaths / game hour | 0.81 | 0.88 | 3.54 | 3.90 |
  | runs with a death / a pet death | 43 / 50 | 44 / 47 | 49 / 71 | 51 / 75 |
  | kills / hunting hour | 84 | 82 | 101 | 83 |
  | gold / game hour | 74,200 | 72,700 | 69,300 | 52,800 |
  | median run (min) | 28 | 23 | 4 | 3 |

  - The aggro rules now give the loop more kills and gold (+31 %) and slightly fewer deaths; the zone
    crawl is even. Both still die far more than with the room closed.
  - An earlier reading that the simulator overrates two monsters on the tank (19.6/s vs live 8.5/s) came
    from a small sample of early-death runs; on longer runs it is 5.9/s. The room's toll is more likely
    how the runner walks in: from the south past the stalker and the knight, waking both, where Logan
    held at the north edge and let them come in stages [INFERENCE].
- **Hold at first sight** (`--hold-first-sight`, 2026-10-14; docs/HUNT_LOOP.md "Aggro"): with nothing
  fighting, stop where an idle monster first sees us and let it come, as Logan did at the nightstalker
  room. 98 x 60 min per arm, the other aggro rules on:

  | measure | zone, hold | zone, no hold | loop, hold | loop, no hold |
  |---|---|---|---|---|
  | deaths / game hour | 0.51 | 0.81 | 2.23 | 3.54 |
  | runs with a death / a pet death | 29 / 40 | 43 / 50 | 49 / 61 | 49 / 71 |
  | kills / hunting hour | 82 | 84 | 97 | 101 |
  | gold / game hour | 71,100 | 74,200 | 64,600 | 69,300 |
  | median run (min) | 32 | 28 | 6 | 4 |

  - A third fewer deaths in the zone crawl and over a third fewer in the loop, for 4-7 % less gold.
  - The loop still dies four times as often as the zone crawl; the nightstalker still does most of its
    pet damage (4,800 an hour).
- **The pull spot** (2026-10-14): holding now starts a tile outside the first monster's aggro range,
  and the runner first steps (up to 3) to where the fewest of the waiting monsters (by weight, at least
  one) would see it. Same arms, hold on: zone 0.47 deaths a game hour (0.51 without the spot), 28 runs
  with a death, 46 with a pet death (40), 88 kills a hunting hour (82), 78,300 gold a game hour
  (71,100); loop 2.14 deaths (2.23), 40 runs with a death (49), 62 with a pet death (61), 95 kills
  (97), 63,700 gold (64,600). More kills and gold in the zone crawl, fewer runs with a death in the
  loop; the pet deaths didn't move. The nightstalker still does 5,300 an hour on the pets in the loop.
- **The 2026-10-14 runs** (docs/NOTES.md "Logan Wolf's Mausoleum runs of 2026-10-14"): the reanimated
  knight now charges like the nightstalker (live -32 on Logan once in 3 charges) and the character
  carries 15 Adventurer's Ropes (the simulator answers `[Rope` with the prompt and a cursor, jumps up to
  10 tiles in sight, takes the following pets along, 5 s cooldown). Same arms: zone 0.40 deaths a game
  hour, 24 runs with a death, 42 with a pet death, 87 kills a hunting hour, 77,100 gold; loop 2.47, 50,
  59, 96, 65,500. The knight's charges do 69 (zone) and 216 (loop) an hour to us. The ropes don't run:
  no players in the simulator, so no flight from one.
- **Faster from one fight to the next** (2026-10-14, user: "can you make it move from one fight to the
  next faster?"). The zone crawl spent 30 % of its time on the level holding at cleared waypoints
  (`--crawl-depleted-s` 90 s, a virtual-time profile of the runner); the pets style now waits 5 s
  there (`--crawl-dwell` 1.5), and doesn't walk on while a vet channel runs or a pet in reach still
  needs one (`tamer.Team.busy_healing`). 98 x 60 min: zone 98 kills a hunting hour (87), 85,100 gold
  a game hour (77,100), 32 runs of 98 with a pet death (42), but 1.17 deaths a game hour (0.40);
  loop 99 kills (96), 67,400 gold (65,500), 50 pet-death runs (59), 1.86 deaths (2.47).
- **What killed us at the faster pace** (2026-10-14): the crawl opened its deep zones sooner and spent
  more time there (zone 4 opened 28 times in the 98 runs against 16; 37 countess kills against 11), and 46
  of the 54 deaths came after a leave at 35 %: about half 20-29 tiles from the gate in the countess and
  corpsebride rooms 1-25 s after it, 13 at the gate itself waiting for the pets. Arms (98 x 60 min each,
  same seeds; the runs are deterministic per seed):

  | arm | kills/h | gold/game h | deaths/game h | runs with a death |
  |---|---|---|---|---|
  | fast pace, leave 35 %, zones <= 30 | 103 | 89,300 | 1.25 | 53 |
  | old pace (90 s / 6 s), leave 35 % | 83 | 72,500 | 0.58 | 38 |
  | fast, zones <= 15 | 91 | 84,700 | 0.64 | 38 |
  | fast, leave 50 % | 106 | 89,900 | 0.79 | 37 |
  | fast, leave 60 % | 103 | 86,000 | 0.93 | 43 |
  | fast, leave 50 %, zones <= 20 | 100 | 89,100 | 0.54 | 29 |
  | fast, leave 50 %, zones <= 15 | 92 | 84,700 | 0.65 | 36 |
  | old pace, leave 50 % | 86 | 75,100 | 0.67 | 41 |

  The pets style now leaves at 50 % and opens a zone only below 20 hits lost a minute (STYLE_DEFAULTS).
  With everything below too (the vet resurrection, the daemon, the purger, the souls, Maus 4): zone 95
  kills an hour, 86,600 gold a game hour, 0.48 deaths (31 runs), 24 runs with a pet death, 11 pets
  vetted back; the old defaults in the same world: 104, 92,600, 0.82 (48). Loop: 100, 71,700, 1.51.
  The same code without Maus 4's links (a different random draw) gave 0.62 deaths: differences of 0.1-0.15
  a game hour are within the noise of 98 runs.
- **A target that left the view alive counted as a kill** (fixed, `HuntLoop.scan_events`): a 0x1D
  without the 0xAF of a death (a shade wolf's Vanish) was a kill, so the runner logged 4,967 kills for
  the simulator's 4,220 and walked off mid-fight; now 4,310 for 4,078.
- **The first live run's death** (2026-10-15, docs/NOTES.md "The pets runner's first live run"): the
  apparition's hit on everyone within 1 (`burst`, radius 1, every 8.8 s, 46-49 on us, 36-38 on a pet),
  a retreat to the tile the fewest idle monsters see, apparitions and daemons stood off, no wait for the
  pets beside the gate when hurt, potions drunk while waiting. Zone 98 x 60 min: 99 kills an hour, 88,500
  gold a game hour, 0.38 deaths (25 runs; 0.48, 31 before), 4 of the 25 at the gate (13 of 54 at the
  faster pace's start); loop 101, 70,200, 1.36 (1.51).
- **Vet supplies at 5 tiles and keeping off the tank** (2026-10-15: the Healer's Codex at tier 3; the user
  asked to stand off the tank). `run.py` now gives the simulated supplies the runner's `--vet-range`
  (before, the world healed at 2 whatever the runner thought). 98 x 60 min zone:

  | arm | kills/h | gold/game h | deaths/game h | runs with a death | runs with a pet death |
  |---|---|---|---|---|---|
  | range 2 | 99 | 88,500 | 0.38 | 25 | 29 |
  | range 5, no spacing (`--set tamer.SPACING_R=99`) | 88 | 78,400 | 1.11 | 52 | 15 |
  | range 5, spacing | 98 | 83,300 | 1.43 | 63 | 31 |

  With the pets kept alive the runs last longer in the countess rooms (countess kills 5 -> 22, transfixed
  copies' damage to us 56 -> 159 an hour): our deaths rise with range 5 alone. Spacing adds fight deaths
  (36 against 17; nightstalkers, corpsebrides, banshees) [INFERENCE: stepping 3 off the tank leaves us
  the monsters' nearest target and walks us into casters' sight more; not checked]. Kept on: the user's
  call, and the simulator's targeting of a lone player is a model, not measured.
- **New in the world** (captures 20261014_210020 and _221341, docs/NOTES.md): the forgotten souls (4 at
  the consort, their fire marks 0x6D70, no damage), the reanimated daemon (its bone burst on each of us
  within 5: pets 94-107, us 39-49, every ~15 s), the corpse purger's disease (2 of 3 barrage hits; -21
  every 5 s, 4 ticks, stacking), the vet resurrection of a pet's ghost (31 %), Maus 4's two links and four
  of its monsters (wiki stats; no fight there yet), the second level's hop at (5512, 669).
- **The 19:49 live fight** (20261015_171928, 2026-10-15; the user: "prove that the runner can handle that
  same fight correctly before we try again"). Three new rules from that capture, each with its evidence in
  the scenario's notes:
  - the apparition's **blink**: "*phases*", gone 0.5-1.3 s, back on its target's own tile with its area hit at
    once, when its target is beyond reach (cooldown 6 s [INFERENCE]);
  - the banshee's **spells** as seen (`ranged_observed`): 21-28 every 3.4 s at 5 tiles (n=8), about three
    times the wiki-derived 12.5-17.5 every 6 s;
  - a **wake delay** (`defaults.wake_s` 1.5-3 s): an idle monster takes a target that long after one of us
    came into its range and sight (live 1.8 and 2.7 s for apparitions; a second one 12 tiles off, out of
    sight by the map, idle 6 s).
  The fight replayed from the arrival (5207, 737) with both apparitions, two banshees and no respawns
  (`python harness/sim/fight1949.py 1,2,...,24`, `--harness <snapshot>` for the deployed runner; 24 seeds,
  4 game minutes each):

  | measure | deployed runner (0f55eb8) | after the fixes |
  |---|---|---|
  | deaths | 2 | 0 |
  | leaves before the time was up | 2 | 0 |
  | Logan's lowest hits, median / worst | 41 / 0 | 42 / 12 |
  | damage on Logan, mean | 173 | 159 |
  | from banshees, mean | 74 | 29 |
  | from apparitions, mean | 99 | 129 |
  | kills, mean (of 4) | 3.7 | 2.9 |

  The apparition damage rose: the phoenix, a ranged pet that follows Logan, draws the second apparition's
  blink onto itself within 2 of him. Kills fell: two banshees seeing one tile are now passed by.
  The whole level for 30 min (8 seeds, the live arguments) died in 5 of 8 runs with either runner (deployed:
  shade wolves, a banshee, corpsebrides; new: tormented souls twice, a corpse purger, a reanimated knight
  with an apparition, a banshee with a bat): with the new calibration the simulator is far harsher than its
  0.17 deaths per game hour of 2026-10-13, nearer the live runs of 2026-10-15.
- **A monster on another player behind a wall was still waited for** (fixed 27b3e84, `tamer.walk_to_see`; found with
  the other players, "Other players" below): the live 10:10:57 case of 2026-10-19 put in the simulator, Lord
  Phaze's tormented soul stood out of Logan's sight from his tile (5242, 683), no tile within bard_step's 2 steps
  saw it, and 4b06515's "All Kill" rule waited 15 s for it to come on. Now the runner walks round until it sees it.
- **The 18:22 live death at an eerie corpse** (2026-10-20, capture 20261020_180909; docs/NOTES.md "Dead after a
  soul-jar walk" and "The 18:22 death replayed"): the jar walk went 18 tiles alone into the countess room while the
  pets fought a shadowguard. `harness/sim/fight1822.py` replays the minute from 18:22:00 (Logan at (5210, 680), the
  shadowguard, the countess room and its neighbours as live, the corpse, no respawns; 4 game minutes, 24 seeds). On
  the final calibration below: the morning's runner (c334fce) 7 deaths, jars filled 24, Logan's lowest hits median
  43; the runner with the jar guards (4c72c12), the transfix wait and failed-walk carry-on (d445cbd, 7047a1d) and
  fight step-aways that don't wait for mobiles (`mobile_wait=0`, docs/HUNT_LOOP.md "Self care") 1 death, 13 jars,
  55; with the Tank draw since ("Parity with the live runs") 3 deaths, 9 jars, 53. Seed 5 had died "retreat: … cut
  by mobiles we couldn't shove; waiting" in the corridor.
- **Provocation never went out** (fixed 2026-10-26, `tamer.Team.use`; test_sim `test_bard_provoke`, failing before):
  every batch since the first compare showed 0 provocations, but the run logs had the runner trying one or several
  times per run ("Provocation on a vampire bat onto 0x00300036: no second target"). The runner took the second
  cursor's event mark *after* sending the first target. Live, `agent_link.Link.act` only sends and the server's
  second cursor reaches `link.events` on a later state read, so the mark came first and the cursor was found. The
  simulator's `SimLink.send` runs the World and pumps its reply inside the send, so the "Whom do you wish them to
  attack?" cursor was already behind the mark; `_cursor` waited it out and the cursor stayed open. Now the mark is
  taken before the first answer, and the first cursor's id is excluded. Live behaviour is unchanged.
  Two blocks of 144 runs each (`--others --eerie --prior <store> -- --vet-range 5 --crawl-learn-s 180`):

  | | seeds 17-160, before | after | seeds 161-304, before | after |
  |---|---|---|---|---|
  | provocations ok / failed | 0 / 0 | 369 / 312 | 0 / 0 | 335 / 301 |
  | runs with a death | 4 | 6 | 3 | 6 |
  | deaths per game hour | 0.06 | 0.08 | 0.04 | 0.08 |
  | gold banked per game hour | 134.4k | 134.3k | 136.8k | 136.2k |
  | damage to Logan per game hour | 1,753 | 1,754 | 1,576 | 1,788 |
  | kills per game hour | 121.9 | 122.3 | 121.7 | 121.5 |

  Deaths 7 -> 12 over the 288 runs (one-sided p 0.18 for an equal rate: not significant, but higher in both
  blocks). The batches now play the provocations the live runner already makes. One death (seed 84) came 6 s after
  a failed provocation, with the bound soul it targeted on Logan. That is the World's rule that a failed incite turns
  the first creature on the bard (`World._bard`, [INFERENCE], never checked against a capture). The other deaths
  were purger-room deaths with no provocation near them. Live success rate: 17 of 27 answered at Tidal Tomb
  (`tidal_tomb_observed.json`); the simulator gets 54 % at the Mausoleum.

## Monster mechanics audit (2026-10-15)

Every creature type fought on 2026-10-15 (test shard 20261015_090607, _115604, _171928, _204514; the live
server 20261015_210709 as it stood at 21:32; _195157 never reached the Mausoleum), with the earlier
Mausoleum captures (20261012_210013 to 20261014_221341) where a rate needed more n. Each capture replayed
through `WorldRuntime`; a "-N" on one of us is a monster's when that monster's animation came within 0.15 s
of it (the number and the animation arrive together: lag 0.0 s in 244 of 357 unambiguous cases) and no
other did. Observed numbers are divided by (1 - the Song of Discordance then up, 15.8-18.4 %): the sim
cuts them again (Logan's apparition hit: 56/59/60 without the song, 45-49 with it). Each change carries
its evidence in `mausoleum.json`'s notes.

| creature | mechanic | observed (n) | modelled before | now |
|---|---|---|---|---|
| all | wake range | 252 idle monsters woke (3 more were woken by our hits); none had kept one of us in sight within 10 tiles for 5+ s idle, 102 had within 13; the onset (2.2 s before the flip) median 10 | 13 | **10; 13 for the shadow minion and the calamity** (`aggro_observed`) |
| all | wake delay | 10-tile crossing to war 1.4-2.6 s, median 2.2 (188) | 1.5-3 s | same |
| all | whom first | nearest seen at the crossing; the gravebug got the first contact in 61 of the 99 wakes where Logan was nearest (guard + Tank threat) | nearest seen, pet on a tie; threat | same (2026-10-20: the simulator gave the gravebug 29 % of those; now `tank_draw`, 61 %) |
| all | Logan's and the phoenix's share | Logan 1.4-1.95x the gravebug's number (4 types, 30 hits); the phoenix 1.35-1.92x on melee (5 types, 34 hits), ~1x on spells and area hits | everyone x1 | **Logan x1.6 (melee and spells), phoenix x1.7 melee** (`_taken_x`) |
| all | chase pace | one tile per 0.33-0.54 s by type (14 types, 12-157 steps) | wiki speed 0.33-0.55 | same (within 10 %) |
| all | swing | 3.36-3.43 s (shade wolf 61, apparition 55, shadowguard 22, bat 16, nightstalker 13) | 2.96-3.36 s | same (<15 % off) |
| all | spell range | hits at 11-14 tiles: 12 of 65 | 10 | **12** |
| all | leash, fleeing | none of 136 monsters at 20 % hits or less fled (banshees aside; an apparition's blink and one shadowguard at the view's edge moved 5+ off); no chase out to a give-up seen | leash 24 / 8 s unseen | same, unmeasured |
| apparition | blink | "*phases*" 0.6-3.3 s after waking (30), then every 7.8-16.5 s, median 8.1 (48), beside its target or not; back on the target's own tile 1.1-1.6 s later (56) | only when the target was out of reach, every 6 s | **every ~8 s from waking** |
| apparition | area hit | only at a blink's landing (56 of 56), radius 2 (34 hits at 2, none at 3+); Logan 55-60 song-free, the pets 37-38 with or without the song (12/6) | own 8.8 s timer; Logan 46-49 | **at the landing only; Logan 55-60; pets uncut by the song** |
| apparition | melee | gravebug 15-26, median 20.5 (44) | 20-25 | same |
| banshee | spells | gravebug 16-23, median 19 (17); Logan 1.74x; every 3.4 s (8) | 21-28 on everyone | **16-23 gravebug-referenced** |
| banshee | dematerialize | at the instant it is hit (63 of 63), 7.5-14.8 s apart (42); gone 0.5 s after the emote, back 1.5 s after it, 3-12 tiles off (61); "*evasive*" 5.1 s, "*materializes*" 6.7 s after | none | **new** |
| corpsebride | melee | gravebug 7-13, median 10 (44) | 20-24 (the wail mixed in) | **7-13** |
| corpsebride | wail | every 7.5-7.8 s (57); hit within 2 tiles 82 of 94, at 3-4 47 of 61, 5+ 2 of 73; Logan 23-33, pets 15-26 | 75 % within 1, 20 % at 2-3; 13-25 | **90 % within 2, 75 % at 3-4; split** |
| nightstalker | melee | gravebug 18-29, median 25 (30) | 21-79 | **18-29** |
| nightstalker | Charge | "*charges*" every 8.0 s (32); the jump and its hit 0.8-1.0 s after the emote (25); gravebug 31-43 | at once, every 8.5 s, 37-42 | **called 0.8-1.0 s ahead**, 31-43 |
| nightstalker | Vanish | gone 3.2-4.4 s mid-fight, back 2 tiles off with a hit (5) | none | **new** [INFERENCE: how often] |
| reanimated knight | melee | gravebug 12-21 (6), 3.39 s (25) | 25-30 | **12-21** |
| reanimated knight | Charge | every 15.1-15.8 s (6), 1.0-1.1 s after the emote (13); gravebug 25-37, Logan 44-56 (3) | every 8.5 s, 25-35 | **15.2 s, called, Logan 44-56** |
| shade wolf | melee | gravebug 13-33, median 20 (128) | 18-37, 22.5 | same |
| shade wolf | Vanish | gone 3.2-10.1 s, median 4.4 (43); first 2.7-31 s in (23), then every 18.6-26.1 s (21) | 4-15 s, 15-22 s, 3.5-6 s | same |
| shade wolf, nightstalker | Frenzy | "*frenzies*" 31: no change in damage or cadence (27) | none | none |
| shadow minion | spells | gravebug 11-23, median 15 (32), 3.3 s apart (10) | 10-15 every 6 s | **11-23 every 3.4 s** |
| shadowguard | melee | gravebug 19-32, median 23 (33) | 20-44, 27 | same |
| vampire bat | melee | gravebug 9-17, median 12 (26) | 13-22, 15.5 | same (23 % off) |
| vampire bat | bleed | none reached Logan; on pets invisible | 15 % | same, unmeasurable |
| vampire countess | melee, spells | gravebug melee 13-23 (20), spells 5-27 (8) | 15-20, 15-20 | same |
| vampire countess | transfix | attempts every 5.5 s (83); a copy in 27 of 100: 20 of 76 with none up, 7 of 24 with one up (the other pet); the hit on the pet 40-55 | 50 %, never with a copy up; 36-45 | **27 % either way; 40-55** |
| transfixed copy | pace, hits | steps 0.36-0.41 s (101), swings 3.38 s (24); Logan 24-34 (11), phoenix 31-36 (7) | the pet's 0.21 s and 1.91 s; 28-37 | **0.4 s, 3.38 s, 15-21 gravebug-referenced** |
| transfixed pet | after release | attacks again within 0.3-2.7 s in 25 of 27 releases (attack animations); once (21:20:02.8 live) the phoenix stood 46.7 s until "All Guard Me", an "All Kill" having come while it was transfixed | resumes at once | same; the one idle case is n=1, not modelled |
| guarding pets | the other pet's fight | the phoenix on guard attacked within 2 s in 99 % of 2,414 half-second samples where a monster fought only the gravebug | guard takes whatever attacks us or the pets | same |
| vampire | feed | "*attempts to feed*", "*feeds*" 5.0-5.9 s later (4 of 9), 4-5 ticks 0.5 s apart on its target, 13-18 (47 ticks); no heal seen after 24 feeds | drain 10 % of hits, 10, with a heal | **feed** [INFERENCE: every 6-14 s] |
| elder vampire | feed, spawn | as the vampire's, ticks 19-23 (51); idle at (5213-5217, 639-640) in 5 captures | not spawned | **spawned, feed** |
| elder vampire countess | transfix, spawn | 12 attempts; copies of both pets 19:19:04/22 (171928); idle at (5216-5218, 638-640) in 6 captures | not spawned | **spawned, the countess' transfix** [INFERENCE] |
| abomination, newly reanimated, tormented soul, spare parts | melee | 1-4 hits each | wiki x 0.5 | same, n < 3 |

**Wake distances per type** (`mausoleum.json` `aggro_observed`, which the runner can read: flip = the nearest of
us at the war-mode flip; onset = the nearest of us in sight 2.2 s before it, the median delay; idle = monsters
that had one of us in sight within 10 / 13 tiles for over 5 s and stayed idle):

| type | wakes | flip median / p90 / max | onset median / p90 / max | idle in sight ≤10 / ≤13 | range |
|---|---|---|---|---|---|
| shade wolf | 41 | 8 / 10 / 15 | 10 / 12 / 13 | 0 / 12 | 10 |
| apparition | 32 | 9 / 10 / 15 | 10 / 11 / 16 | 0 / 7 | 10 |
| banshee | 30 | 7 / 11 / 18 | 10 / 11 / 11 | 0 / 8 | 10 |
| shadow minion | 20 | 7.5 / 15 / 18 | 13 / 18 / 18 | 0 / 0 | **13** |
| vampire bat | 18 | 7 / 10 / 10 | 10 / 11 / 13 | 0 / 4 | 10 |
| corpsebride | 16 | 7.5 / 10 / 10 | 8 / 10 / 10 | 0 / 3 | 10 |
| calamity | 15 | 7 / 9 / 10 | 12 / 13 / 14 | 0 / 0 | **13** |
| nightstalker | 13 | 6 / 10 / 12 | 10 / 12 / 14 | 0 / 1 | 10 |
| shadowguard | 12 | 8 / 10 / 13 | 9 / 11 / 11 | 0 / 0 | 10 |
| reanimated knight | 12 | 6 / 8 / 9 | 9 / 11 / 11 | 0 / 3 | 10 |
| vampire countess | 10 | 6 / 9 / 10 | 10 / 11 / 11 | 0 / 2 | 10 |
| spare parts, newly reanimated, insane reanimator, abomination, elder vampire(s), vampire, corpse eater, others | 1-7 each | 2-8.5 medians | 7-12.5 medians | 0 / 0-2 | 10 |

**Our line of sight (`harness/los.py`) is not too permissive** at this level: within 10 tiles nothing it called
"in sight" stayed idle, so the long idle sightings are range, not sight. The user's column case (20261015_210709,
the reanimated knight at (5179, 707), Logan coming up x=5182): our LoS said in sight from 13 tiles at 21:49:57;
he stood at 13 for 10 s with the knight idle, reached 10 at 21:50:07.5, and it went to war at 21:50:09.5 at 6.
That is the 10-tile range plus the ~2 s delay; the columns didn't need to block anything. If anything our LoS is
a little strict: in 25 of 252 flips the nearest of us was out of sight by it (the monster may have seen another
of us, or the line was a near thing) [INFERENCE].

Not measurable from the captures: bleeds and poison on the pets (no message for them; none reached Logan
on 2026-10-15), the leash distance, the dematerialize's landing rule (it looks random), how often a
nightstalker vanishes, the elder vampires' own numbers (one fight each), and whom a monster picks before
the pets' threat takes it (the first hit is after the guard has engaged).

The 19:49 fight replayed on this calibration (`fight1949.py 1,...,8`): no deaths in 8; Logan's lowest
hits median 38, worst 23; damage on him mean 272 (apparitions 240: every blink now lands its hit, beside
the gravebug too; banshees 32); kills 3.0 of 4.

The whole level from home, 8 game minutes (`run.py`, seeds 1-8, the current runner): Logan died in 5 of 8
(shadow minions' spells at 13 tiles on the walk out, transfixed copies with a corpsebride, apparitions);
with every aggro range at 10, 3 of seeds 1-6. Live on 2026-10-15 the runner died in at least 6 of the 13
test-shard runs (1, 4, 5, 9, 10, 11) and in neither of the two longest (run 13, 20 min; the first live-server
run): near the test shard's rate, harsher than the latest runs.

Then the runner took the same per-type ranges (`aggro.aggro_range`, holding for a monster only within its own
range): the whole level, seeds 1-8, 8 minutes: 1 death in 8 (seed 8), 273-617 damage on Logan, 8-14 kills;
test_hunt is back on seed 1. The 19:49 fight, 24 seeds: 1 death, Logan's lowest hits median 34.5, 378 damage
(342 from apparitions: the second one on Logan in 22 of 24). Holding a tile beyond each range instead: no
death in 24, median 28.5, 371; within noise, so the hold stays at the range itself (the user: no holding for
a monster that can't wake).

**A pet holds while its target blinks (2026-10-17).** Live 20261017_110506 the gravebug moved 0-1 tiles in the
1.6 s after 15 of 20 apparition "*phases*"; the simulator's pets went back to following Logan the moment their
target vanished, so they came onto him and the landing hit both (a step off the tank could never work there).
Now a pet whose target blinked (`blink_to` set; not a banshee's dematerialize, not on "All Follow Me") holds
until it lands. The runner's step-off on the "*phases*" (`Team.blink_tiles`, HUNT_LOOP "Out of a Charge's
reach"), the whole level, seeds 17-64, 8 minutes:

| | deaths | of them at the gate on the way out | damage on Logan | from apparitions | kills |
|---|---|---|---|---|---|
| before both | 10 | 6 | 494 | 292 | 9.6 |
| the step-off, old pets | 7 | 5 | 455 | 291 | 7.7 |
| the pet hold, no step-off | 18 | 14 | 371 | 107 | 10.3 |
| both | 17 | 14 | 351 | 70 | 11.6 |

The step-off takes a third off the apparitions' share. The pet hold itself moved the deaths to the walk out at
time up (14 of 48 dead between the fight and the crimson gate): more kills, deeper zones open [INFERENCE], and a
long way out through the countess room. That walk is the open problem now, not the apparitions.

## Other players (2026-10-19)

User request 2026-10-19: other (non-hostile) players in the simulator, so the pets runner's handling of monsters
fighting someone else, loot rights on their kills and crowded spawns can be tested and A/B'd. Off by default
(`run.py --others`, the scenario's `others.enabled`); reds are out of scope here ("Red players" below). The numbers
come from 19 live captures with Logan on Maus 3 (6.69 h, docs/NOTES.md "Other players at the Mausoleum"); each
parameter's evidence is in `mausoleum.json`'s `others.note`.

- **Who**: blue players (notoriety 1, 92 % of the live sightings), a human body, flags 0x20 as every live player's
  0x20/0x77, a player's name (16 seen live) as name and click label: the runner's `threats.identify` calls them
  players. 47 % come with a pet or summon (live 266 of 565), drawn by the live sightings (giant and black widows,
  liches, a vampire, a colossal spitting viper, a sun wyrmling, ...) with the live tag ("(bonded)" or "(summoned)").
- **Coming and going**: they arrive at a spawn area out of our view, 11 an hour across the level (Poisson), and stay
  5-30 min (mode 10) [INFERENCE: both level-wide, not observable; set so the in-view numbers match]; some are there
  at the start. They run (0.2 s a step) to a spawn area within 40 tiles, stand about it 5-40 s, and go on; their time
  up, they leave once out of our view.
- **Fighting**: a player takes a monster on itself or its pet, else the nearest in its sight within 10 that isn't
  on our party [INFERENCE], and hits it every 1.5 s from up to 8 tiles (its pet in melee, 60 % of the damage) at a
  group rate drawn per player from the live kills (178-885 hits/s, mode 456). Monsters take them as targets by the
  same rules as us (first sight, threat). They never die (healed at a quarter) [INFERENCE]. No "-N" over their
  fights, as live; their hits on a banshee trigger its dematerialize as ours do.
- **Loot rights**: a monster another player did more damage to than our party leaves a blue corpse (0xDEAD notoriety
  1, live 160 of 164), sent when it comes into our view; opening one answers "You may not loot this corpse." (and a
  lift from it `27 05`). Such kills aren't in `kills` (`others_kills`).
- **In view, live against the simulator** (144-run batches, players on, the code of 27b3e84):

  | | live | zone crawl | loop crawl |
  |---|---|---|---|
  | one or more players in view | 27.4 % | 31.2 % | 31.4 % |
  | players in view, mean | 0.36 | 0.41 | 0.39 |
  | arrivals in view an hour | 82 | 66 | 77 |
  | in-view stay p25 / median / p75 / p90, s | 3.9 / 8 / 25 / 44 | 3 / 11 / 28 / 52 | 4 / 10 / 22 / 43 |
  | monsters on a player dying in view an hour | 42 | 34 | 30 |
  | our credited kills that were theirs (blue) | 12 % (task logs 10-16..19) | 9 % | 9 % |

- **A/B** (144 runs each, seeds 17/65/113 x 48, 20 min; "waited" = seconds the runner was engaged on a monster fighting
  another player before any of ours hurt it, by `World.engaged_fn`):

  | | Runs with a death | Deaths/h | Gold/h | Kills/h | Pet-death runs | "All Kill" at a monster on a player | Kills lost to their loot rights | Their corpses opened | Waited, s (monsters) |
  |---|---|---|---|---|---|---|---|---|---|
  | Zone crawl, players off | 58 | 1.46 | 96.0k | 101.6 | 53 | - | 0 | - | - |
  | Zone crawl, players on | 45 | 1.05 | 80.5k | 84.3 | 42 | 333 | 363 | 0 | 1,455 (375) |
  | Zone crawl, players on, before 27b3e84 | 51 | 1.21 | 82.1k | 85.6 | 42 | 280 | 395 | 0 | 1,991 (406) |
  | Loop crawl, players off | 62 | 1.60 | 98.1k | 104.8 | 43 | - | 0 | - | - |
  | Loop crawl, players on | 52 | 1.27 | 82.2k | 81.6 | 43 | 274 | 318 | 0 | 1,234 (309) |
  | Loop crawl, players on, before 27b3e84 | 56 | 1.38 | 82.1k | 81.7 | 44 | 217 | 327 | 0 | 1,352 (295) |

  Players take a sixth of the gold and kills (they kill 260-270 monsters an hour across the level) and a quarter of
  the deaths [INFERENCE: fewer monsters left to wake us]. The runner never tried one of their corpses; the walk to
  see a monster on a player behind a wall (27b3e84) cut the waits by a quarter on the zone crawl at no cost. The
  waits left are ~4 s a monster: the approach and the "All Kill" itself.
- **Why off by default**: players move every headline number 15-30 % (gold, kills, deaths), so with them on no batch
  would compare with the tables above this section. Use `--others` for anything players touch (targets on others,
  loot rights, crowding), and for a final check of a change. Shadowspire Cathedral is the exception (2026-11-16, its
  `others.enabled`; `--no-others` turns them off there): live they took half the kills in view on both its levels,
  and the monsters in view match live only with them ("Shadowspire Cathedral" below).
- **Tidal Tomb** (2026-10-26, user: "Add other players to TT"): its own `others` block (`tidal_tomb.json`, every
  number's evidence in its note), level 1. Measured over the three captures with Logan there (1.39 h, the method
  above): another player in view 8.9 % of the time (here 27.4 %), 36 arrivals in view an hour, in-view stays median
  4 s (p90 44): they mostly cross the level. 63 % come with a pet or summon (earth and water elementals, azure wyrms,
  widows). 12 monsters an hour died beside one of them in our view. The fight rules and damage rates are the
  Mausoleum's. Arrivals 20 an hour, stays 30-300 s, 1-10 s at a spawn area and `engage_r` 5 are fitted. The sim
  matches live on how often players are in view, but not on arrivals, stays or their kills:

  | level 1, in our view | live | sim (24 runs, 20 min) |
  |---|---|---|
  | one or more players | 8.9 % | 8.9 % |
  | players, mean | 0.10 | 0.10 |
  | arrivals an hour | 36 | 23 |
  | stay p25 / median / p75 / p90, s | 2 / 4 / 10 / 44 | 2 / 8 / 18 / 46 |
  | their kills an hour | 12 | 19.5 |

  The same 24 runs without players: kills 309 -> 291 an hour, gold 113.8k -> 108.4k (-5 %), damage to Logan 512 ->
  503, no deaths either way. That is much less than the gap to the runner's first live visits (241 kills, 90.7k
  gold an hour, "The runner live on level 1 against the sim"). Hunters out of our view clearing spawns (the
  Mausoleum's `unseen`) aren't modelled here: no Tidal Tomb measure of idle monsters at our approach yet.
  Since 2026-12-26 each of the three levels has its own rates ("Tidal Tomb: other players on every level"): pass
  `--others` to every Tidal Tomb batch.

## Red players (2026-10-21; a batch option since 2026-10-23)

User 2026-10-22: red players as an option in the simulator, "as accurate as you can make it to what we've seen from
reds live", to model gold banked per hour with the main killer in it and to try strategies against them; "reds are
regular players so all the same rules apply to them, and extra PvP restrictions apply to them once they attack
someone". `run.py --reds` turns on the scenario's `reds` (off by default, so earlier batches stay comparable); the code
is `sim/reds.py`; every number in `mausoleum.json` `reds` carries its evidence: docs/NOTES.md "Red players met live"
(31 live Logan captures, `sim/red_scan.py`) and "Red players: the game rules" (wiki, patch notes, forums, knowledge
ids). `World.add_red(x, y, kit=, spec=, route=)` still places one for a test or a live-death replay: an attacker that
knows where we are, walking a live red's own tiles first when given a route.

- **Coming in.** Groups of 1-4 (live sizes) arrive at `arrive_per_h`, recalling in within 8 tiles of a first-level gold
  gate (the only places magic travel into a dungeon lands), and run the teleporters down as Logan does, some hunting
  the first two levels a while first (`upper`). That is the only way onto Maus 3 (user 2026-10-23): the crimson gate is
  exit-only, and (5243, 612) at the north end of the north-east hall, where players were seen popping in and leaving,
  is the door of the mini-boss room, the Cistern Gorgon's (its other side about (5199, 842)). On the fight level a
  group hunts for `stay_s`, then leaves; some are there when a run starts.
- **Finding us.** Tracking every 5 s at the red's skill (80-100), 50 tiles in a dungeon, gives our tile at that moment;
  in view they see us move. A group shares what it knows and decides together whether to attack (`attack_p` 0.9 on
  Maus 3, `attack_p_transit` 0.1 on the levels it crosses). It drops us as a target when we leave its level or stay
  out of its view 30 s (`lose_s`).
- **Moving.** Running 0.19-0.22 s a tile on the map's walk graph (`reds.Graph`: ~17k tiles, the teleporters as edges;
  routes from a BFS distance field per goal, ~10 ms, cached), through a mobile only at full stamina (a shove -10, a
  Total Refresh when blocked), Teleport or a rope to close 6+ steps (in view 0.22 jumps an appearance, live 0.23),
  through a teleporter after us if it saw us take it (live Botan). No red follows through the crimson gate (Heat of
  Battle: no moongate for 2 min after attacking a blue; live 0 of 13 escapes).
- **Kits** (live shares 30 / 7 / 2 of 39): **mage**: an opener then the live spell mix (Energy Bolt 22-34 every ~2.2 s,
  Explosion, Flamestrike, Lightning, Magic Arrow, Weaken, Poison, Paralyze, Telekinesis with a stuck explosion potion,
  a Greater Heal when hurt); it stands its cast, checks range (12) and sight when the cast ends and holds the spell
  (precast) while they fail, moving meanwhile; casts from within 8 and closes to 1-4; 100 mana at 1 a second.
  **melee**: swings when adjacent (59 % for 10-28, 1.34-2.26 s), Hamstring on a hit, weapon poison; 30 % approach in
  Stealth (walking, unseen) and open with a swing beside us. **archer**: a crossbow (8) or bow (10), standing 0.5-1 s
  to shoot, melee and Hamstring when adjacent. 25 % bring a summon whose 1-7 chips add to theirs. What a red holds is
  sent (0x2E): the runner reads empty hands, a bow or a crossbow as a ranged red.
- **The PvP rules on our side** (World): a red's attack line or hit flags us 60 s (`PVP_FLAG_S`): a rope then starts the
  2-minute cooldown and no pet follows the jump; heal potions heal 21-29 (live while flagged) and the vet supplies 15-22
  on us. A red's hit breaks our recall (500641, then the disturb recovery: 502644 until it passes). Hamstring: stamina
  0, a walk's pace (steps closer than 0.38 s refused), no regen, 3 s, then the stamina back and 30 s immune. Paralyze:
  steps refused with "You are frozen and cannot move." until 10 s pass or damage breaks it.
- **Monsters** take reds as targets by the rules they take anyone (a hit breaks a red's cast); reds heal themselves
  and never die here [INFERENCE: one of ~50 live appearances died]; reds and our pets leave each other be (live).
- `run.py` reports `reds` in `all:` (the live comparisons below) and the scenario's `places` share of our time
  (`place_share`: `east_wing`, `gate_arrival`).
- **Other dungeons** (since 2026-11-10): Tidal Tomb's `reds` inherits the Mausoleum's block (`inherit`: kits, groups,
  Tracking, pace, jumps) with its own `levels`, fight level `l2`, walk-in level `l1`, `entry` level 2's landing (6943,
  2004) and `arrive_per_h` 0.12 (live 2 groups in 11.3 h of the runner on level 2; "Tidal Tomb: dead fleeing reds").
  `--reds RATE` sets the groups arriving an hour for a batch (a stress test of the flight); the summary's level
  numbers are the scenario's `hunt_level`'s. The other scenarios have no `reds` yet (`--reds` refuses them).

**Against the live numbers** (196 runs, seeds 17 and 115 x 98, 30 min, `--reds --others --eerie --prior <the live
store> -- --vet-range 5 --crawl-learn-s 180`; live: the runner era on Maus 3, 11.22 h, 20 groups):

| | live | simulator |
|---|---|---|
| red groups coming into view an hour on Maus 3 | 1.78 (1.09-2.75) | 1.81 |
| ... an hour of walk-in (levels 1-2) | 1.57 | 1.46 |
| group size 1 / 2 / 3 / 4 | 58 / 25 / 12.5 / 4 % | 70 / 19 / 7 / 3 % |
| appearances that attacked | 62 % | 79 % |
| attack line: s after first sight / tiles (median) | 2.9 / 4 | 2.3 / 4 |
| jumps (Teleport, rope) an appearance in view | 0.23 | 0.25 |
| met within 2.6 min of our arrival on the level | 9 of 24 | 55 % |
| a group met again in the run | ~2-3 of 20 | 9 % |
| our position at first sight: east wing / gate and arrival | 7 / 4 of 24 | 23 / 43 % |
| red deaths an hour on Maus 3 | 0.71 (0.31-1.40) | 0.47 |
| groups that killed us | 8 of 18 (44 %) | 27 % |
| first sight to death, median | 9.5 s | 14.9 s |
| killed us: a red nearer the gate at first sight / not | 7 of 12 / 0 of 5 | 35 % (80) / 4 % (28) |
| killed us: Logan in the east wing at first sight / elsewhere | 4 of 7 / 4 of 11 | 32 % (25) / 25 % (83) |

The encounters come out at the live rates, places and timing; the current runner dies in them about half as often
as the runners of the live era did. Replaying the live red deaths (the live tiles; this simulator) with the runner that
died live (a snapshot of its checkout, `--harness`) against today's: `sim/fight2001.py` 24 of 24 dead against 0 of 24,
`sim/fight1853.py level2` 8 of 12 against 1 of 12 (`level1` 0 of 12 against 1 of 12), `sim/fight2203.py` 2 of 24
against 0 of 24 (live that run ended on a route error with Logan alive, which the simulator doesn't reproduce). So
the simulated reds kill the runner versions that died to them [INFERENCE: today's lower lethality is the runner's
fixes of 10-21/22, not the model]. Not matched: the simulator meets 55 % of its groups within 2.6 min of our arrival
(live 38 %) and more of them at the gate and the arrival (43 %, live 4 of 24): every red comes onto Maus 3 at the
arrival, beside the gate.

**The loot bag** (since 2026-12-16; docs/HUNT_LOOP.md "Loot"): the World's pack holds a trapped pouch
(`world.LOOT_BAG`, the user's 0x45AB0DB0 of 20261214_103906; hue 38), below the serials of `POUCHES`' extra ones, so the
runner's `--loot-bag auto` (any live trapped pouch) takes it first and the next one once it is popped. A drop into any
pouch in the pack needs no open, as live: the item goes in (gold onto that pouch's own pile, created on its first
coin), the 0x25 follows, and the status bar's gold counts every pile in the pack (`_pack_gold`). Its
first double-click sets the trap off (hue 0, "You now have 3 trapped pouches remaining.", -1 hit as live)
and the second opens it (gump 0x3C). Ossuary level 3, 30 game minutes, `--prior` the live store, seeds 101-108 and
201-216, `--loot-bag pack` (before) vs the pouch:

| 24 runs each | backpack | loot bag |
|---|---|---|
| runs with a death | 1 | 0 |
| runs with a pet death | 2 | 1 |
| aborted (seed 205: the pets not by the teleporter, both) | 2 | 1 |
| kills / gold looted | 2628 / 2.09M | 2690 / 2.20M |
| hunting hours | 7.29 | 7.64 |
| kills / gold an hour on the level | 361 / 287k | 352 / 288k |

Only the drop's container differs. The runs part ways from there (a serial more for the pouch's gold pile), and the
differences are within the batches' noise.

**Gold banked** (since 2026-10-23, with or without reds): live the drop-off at home takes what we carry; the simulator
has no house (`--no-drop-off`), so `World._land` on the home rune counts the gold looted so far as banked
(`gold_banked`), and a death loses only what came after (`gold_lost`). `all:` gives `banked_per_h` (game hours of the
runs) and `banked_per_h_net`, which adds `--death-downtime-min` (default the scenario's `reds.death_downtime_s`: live
the next run came a median 21 min after a red death) for each death. Same seeds, 196 runs each:

| | no reds | reds |
|---|---|---|
| gold looted an hour | 107.1k | 90.4k |
| gold banked an hour | 102.5k | 84.3k |
| banked an hour net of death downtime | 91.1k | 68.6k |
| deaths an hour | 0.36 | 0.65 |
| kills an hour | 96.8 | 83.3 |

Reds take 18 % of the banked gold (25 % net; Welch t -6.1 on per-run banked gold per hour).

**First strategy A/B: keep the crawl out of the east wing** (user 2026-10-22: hunt where we can loop round a red back to
the gate, not in a dead end; `--crawl-avoid 5224 655 5247 737`, 196 runs each, reds on): our time in the wing 33 % ->
13 %, groups first met there 25 -> 12 and their deaths 8 -> 3, but deaths elsewhere 21 -> 25; deaths an hour 0.65 ->
0.67, banked an hour 84.3k -> 80.6k (Welch t -0.6). A group met in the wing kills us a little more often than one met
elsewhere (32 % against 25 %); the strong marker is a red nearer the gate than we are (35 % against 4 %, live 7 of 12
against 0 of 5), and every red comes in at the arrival beside the gate, so the time taken out of the wing went to
places where reds coming in stand between us and the gate. No gain from this one.

The simulator also sends the 0x1D the live server sends when a mobile goes out of view range (since 2026-10-21; live
17:37:10.92 I Make Bodies stepping to 19 tiles, 17:37:13.63 Botan); before, the client model kept such a mobile at
its last tile out to its own 24-tile prune (the simulator sends no 0xC8), so a red out of view still showed where it
left the view, and so did monsters. Before / after, the runner of the day, 20 min runs: 144 runs seed 1017 deaths/h
0.71 / 0.89 (runs with a death 28 / 34), kills/h 111.8 / 115.3, gold/h 111,661 / 114,755, damage on Logan/h 3,110 /
3,262, runs with a pet death 42 / 45; 48 runs seed 17 deaths/h 0.73 / 0.93 (10 / 12), kills/h 113.5 / 110.2. Both
blocks put the deaths up a little (38 / 46 runs with a death of 192, about the noise) [INFERENCE: the runner no longer
sees stale monsters 19-24 tiles off, as live it never did].

## Parity with the live runs (2026-10-20)

After the 18:22 death the question was how close the simulator is to the game as the runner meets it now. The
yardstick: Logan's live pets visits on the live server since 2026-10-15 21:10 (41 visits, 5.55 h on the level when
the last table was made; the store grows with every run), against a batch played as live plays: `run.py --runs 144
--seed 17 --others --eerie --prior <the main store> -- --vet-range 5 --crawl-learn-s 180`, compared by
`sim/parity.py` (both sides the runner's own records; the captures for the pets' damage and the monsters met; the
live 95 % interval a bootstrap over the visits; deaths in a visit left for a red or a hostile player don't count,
the simulator has none).

What was off, and the changes:

- **Game time** (`run.py`): the simulator's clock started 2026-10-12, before `hunt_return.LIVE_SINCE`, so the return
  rule never read a career's own visits; each career run restarted at the same time. Now `EPOCH` 2026-10-21 and a
  career's runs 600 s apart (`RUN_GAP_S`, live median 685 s).
- **The runner's memory** (`run.py --prior`): careers started empty and the crawl stayed shallow (77 % of its time in
  zones 1-2 against the live 46 %). Seeded from the live store, zone shares 17/22/36/21/4 % against 15/31/31/21/2 %.
- **Spawns** (`spawn_note`): idle first sightings over 37 live visits put one monster at each spawn. Out: a second
  banshee and a second shadowguard at one spawn, a shadow minion, a vampire bat and a shade wolf where none was ever
  seen. In: the apparition as the two live spawns (A and B of the 19:49 fight), a second vampire, the blightmare
  (met 2.5 an hour live, absent before) with its spells and Spellblight from the 10-19 fight.
- **Bard success by type** (`bard.observed`, 458/653 discords, 111/163 peaces live): the formula's 49 % floor for
  every target past difficulty 100 gave 1.6x the live failures.
- **The phoenix's damage** x 1.373 (134 live kills from full hits: 530 a phoenix attack against the simulator's 386;
  the cadences 1.86 s and 1.79 s and the gravebug's numbers matched). Kill times from our first hit came within
  0.9-1.3x of live (tormented soul 20.2 s against 15.6, shadowguard 20.5 against 18.0; 1.6x and 1.5x before).
- **Eerie corpses** (`--eerie`): 2.4-2.7 an hour in view against the live 2.5.
- **First contact** (`defaults.tank_draw`, adopted on the user's call 2026-10-20): where Logan was the nearest seen
  at a wake, the gravebug took the first contact in 61 of 99 live (the 2026-10-15 audit) but 29 % in the simulator
  (334 wakes), where a monster kept the nearest it saw until a pet's damage outweighed him. Now a guarding Tank that
  the monster sees within its range + 3 takes the wake with a chance of 0.9, which gives 61 % (373 wakes). It was
  the nightstalker's gap above all: at its wakes live a pet was nearer in 13 of 22 and Logan in 4, simulated Logan in
  31 of 44 (the pets a tile behind him on the line, as live: idle pets stood behind him 290 of 320 times live), and
  it charged onto him. Deaths 2.0 -> 1.5 an hour; the damage on Logan 2,308 -> 1,757, which the capture mapping fix
  below shows was at the live 2,315 before and is under it since.
- **Vet range after a step** (`World._vet_finish`): the first build cut a channel's range to 1 when we stepped during
  it [INFERENCE then]; live, 126 of 128 channels with steps of ours in them finished and healed, 44 of them with the
  nearest pet 2-8 tiles off. The simulator's runner had "too far from every pet at the finish" 30 times an hour
  (live 0.6). Removed (`test_bard_and_vet`).
- **Where a vet channel begins** (`World._vet`, nightly 2026-12-26): with Logan whole only for a hurt pet within the
  supplies' reach at the click, else "You or your nearby followers do not require healing." and no supplies used (live 105
  of 108 clicks with every hurt pet 6+ off); with him hurt himself at any distance (319 of 319: docs/NOTES.md "Vet channels
  and steps"). Until then a hurt pet up to 3 tiles beyond the reach did. The runner no longer presses for a pet in a
  hoary wyrm's reach where that is refused (`tamer.CLOCK_CAN_BEGIN`): Logan whole and out of reach, such a pet waits
  until he is hurt or another hurt pet is in reach (`test_vet_begin_reach`, `test_clock_can_begin`). Not batched apart.
- **The phoenix's shot** (`World._step_to_shot`): blind to its target, the simulated phoenix stepped only straight at
  it and stood 25 % of its targeting time behind a pillar or the gravebug in a gap, 2 tiles off, without an attack
  (527 s an hour; one bound soul fight lasted 100 s on the gravebug alone). Live it went 10+ s without an attack in
  1.2 % of the gravebug's fighting time (17 of 1,457 s an hour). Now it walks to the nearest tile in range that sees
  the target: 53 s an hour (`test_pet_shot`). Monsters adjacent to the gravebug for 60+ s: 5.4 an hour simulated
  before, 0.8 after.
- **A shadowguard spawn** from (5227, 724) to (5230, 724), where 3 of its 4 live first sightings stood: at 5227 it
  sat 8 tiles from a spot of Logan's west of a wall, in pull reach by a 155-168-step route the runner walked 2-3
  times a run (live no approach route was over 100 steps).
- **A corpse purger spawn** at (5229, 732): 12 idle first sightings at x 5224-5234, y 726-737, one at a time; purgers
  met 3.2 an hour simulated against 9.7 live, 7.8 with it.
- **The capture mapping** (`parity.capture_char`): a visit's capture was the first whose rows spanned its start, and
  a second character's day-long sessions (0x000ED575, 20261018_113327, 20261019_095918 and 20261019_133709, at
  (400-449, 900-949)) spanned 16 of Logan's visits: their damage on Logan and the pets counted 0 and their monsters
  met none. Now the capture of our serial, all 41 visits. Live per hour: the damage
  on Logan 1,617 -> 2,315, on the gravebug 7,373 -> 10,417, on the phoenix 1,533 -> 2,111, most monsters met
  1.25-1.6x what they read. Numbers taken from the same captures earlier this day (the pace, the level's population,
  the gravebug's fights) were 31 % another character's samples; they are redone below.
- **The countess leaves a held pet** (`World._think`): while a copy of the gravebug was up, 2 of the countesses' 47
  hits on us went to the held gravebug, 28 to the phoenix, 17 to Logan (with it free 107 of 134 on it); the simulated
  countess kept hitting the held gravebug, her highest threat. Now a countess drops a pet whose copy is up and takes
  the next of us at once, and comes back by threat when it ends (`test_countess_held_pet`). The countess's share of
  the damage on Logan 0.01 -> 0.03 (live 0.10); the 18:22 replay 3 deaths of 24 -> 1.
- **Logan's share of the damage** (`world.RETARGET_P` 0.05): live he took 16 % of our side's damage (2,295 of
  14,830 an hour), the simulator's 8 %, and of each type's attributed hits his share was 0.03-0.23 live against
  0.00-0.05 (the shadowguard 0.18 against 0.05, the banshee 0.17 against 0.02, the apparition and the vampire bat
  0.13 against 0.01-0.02). Not the bard skills: a Discordance on a monster already hitting the pets left his share of
  its hits at 4 % (360 casts). Now a monster on a pet turns to Logan when he is nearer it and in its sight,
  `RETARGET_P` a think: 0.05 (with the spawn spread and wander below, 144 runs each: 0 gave his damage 0.75x and
  deaths 1.2 an hour, 0.05 0.84x and 1.1, 0.1 0.95x and 1.8, 0.15 0.99x and 2.0; live 0.6, its interval to 1.3)
  [INFERENCE: the mechanism, the server re-acquiring the nearest]. Tried and not kept: turning to him anywhere in its
  reach (a caster's range): 0.05 already gave deaths 4.5x.
- **The Tank draw on the phoenix's wakes too**: live a monster's first victim was the gravebug 74 % and the phoenix
  7 % in the 58 wakes where the phoenix was the nearest of us (the gravebug 73-79 % whoever was nearest, 1,173
  wakes); the simulated draw only took Logan's, and the phoenix was the first victim of 20 % of the monsters (live
  10 %). With it 14 %, and the damage on the phoenix 3,600 -> 3,095 an hour.
- **The nightstalker goes for the pets** (`defaults.pets_first`): live its first victim was never Logan (0 of 35), 1
  of its 111 attributed hits was on him and 5 of 86 '*charges*' hit him; simulated it went for him first 10 % and
  killed him most (18 of ~70 deaths a batch). Now a `pets_first` type takes a pet whenever one is a candidate.
- **The phoenix holds its spot while it has a shot** (`World._pet_attack`): it stepped back to within 2 tiles of
  Logan between shots; live in fights it stood 3+ from him 57 % of the time (one-second samples, 41 visits), simulated
  11 %, so a charge at it landed beside him (Logan within a tile of a nightstalker's landing 17 % against the live
  8 %; 40 charge hits on him in 24 runs). Now its distances from him match live by the tile (1: 26 % and 27 %, 3: 28
  % and 26 %, 4: 15 % and 15 %), and 13 charges hit him.
- **Diseases on the pets** (`pet_chance` 0.01 on the purger's and the blightmare's disease): live -21 numbers 5 s
  apart (an infection's ticks) came 0.32 infections an hour on the gravebug and none on the phoenix, against 2.0 on
  Logan; at the player's 0.67 a hit the simulated gravebug took ~24 an hour (2,014 of its damage). The gravebug's
  damage 1.23x -> 1.07x.
- **Spawn spread and idle wander** (`defaults.spawn_spread` 4, `wander_per_s` 0.11): live idle first sightings stood a
  median 3 tiles from their spawn's point (q75 4, q90 6; 1,037) and idle monsters in view moved in 11 % of seconds;
  the simulator's stood on the point. Now a spawn puts its monster on a random tile within 4 in sight of the point,
  and an idle one steps within 2 of it (moved 10 % of seconds). The spawn occupancy at Logan's approach 63 % -> 48 %
  (live 33 %), idle monsters in his view 1.9-2.1 -> 1.76 (live 1.52), the transfixed copies met 0.33x -> 0.55x,
  the reanimated knight 0.40x -> 0.71x, and the damage on Logan rose with it (0.82x -> 0.99x at the retarget's 0.15).
- **The level's unseen hunters** (`others.unseen`: life_s 600, start_fill 0.6): an idle spawned monster out of Logan's
  view goes at 1/600 a second, and 60 % of the spawns are up at a run's start. Live idle monsters in his view 1.52
  on average and 0.87 in war mode; with the spread and wander the simulator still had 1.72 and 0.92, and a spawn's
  point occupied at his first approach 59 % (live 36 %) and 7+ minutes after his last pass 59 % (live 23 %). With
  them 1.50, 0.87, 49 % and 47 % [INFERENCE: other hunters clearing the level; a 480-1,200 s respawn instead emptied
  the spots he had just passed: 8 % at 1-3 minutes against the live 28 %]. The gravebug's damage 1.24x -> 1.11x.
- **The purger's barrage** (`ranged_observed`): [15, 38] gravebug-referenced put 24-61 a shot on Logan (a simulated
  purger 3 tiles off took him 65 -> 0 in 7 s; 8 of 24 deaths in one sample); live his numbers with a purger the
  nearest monster in war mode, its -21 disease ticks left out, were 14 / 20.5 / 27 (q10 / median / q90, n=26). Now
  [11, 21, 15.5].
- **Melee on Logan** (`defaults.melee_to_player_x` 1.2): a melee hit on him was the gravebug's x 1.6 (from four types
  and 30 hits, spells among them); by type over the 41 visits his medians were 0.88-1.41x the gravebug's (the bat
  1.30, shadowguard 1.19, shade wolf 1.41, tormented soul 0.97, countess 1.13, bound soul 0.88; 1.18 weighted).
  Spells keep 1.6 (the banshee's 1.74). Superseded 2026-10-24 by his armor ("Player armor"): his melee is the wiki
  melee x 1.27 less his AR; the 1.2 stays only on the vampires' feed ticks (`feed_to_player_x`).
- **The level's box** (`area` north to y 610, `World._on_level`): it ended at y 640, so the time in the north-east room
  and the elder vampires' hall (10 % of live Logan's time on the level) fell out of the simulated hours while the
  damage there and on the walk in still counted. Now the hours, the damage on us and the pets and the monsters met
  count on the level only, as the live visits do.
- **The dear rare spawns' respawn** (`spawns[].respawn_s`): met an hour live the blightmare 4.4, the reanimated daemon
  3.2, the master reanimator 2.6, the vampiric consort 1.5; simulated at every spawn's 120-300 s 5.7, 4.3, 3.9, 3.1.
  The blightmare now 180-480 s, the other three 360-720 s: 4.2, 2.6, 2.5, 1.7 [INFERENCE: fitted to the meetings;
  no respawn of theirs was seen live]. Gold 1.23x -> 1.19x.
- **Heals as the live server's numbers** (`potions.heal`, `vet.heal_self`): a heal potion's own number (cliloc
  1008158) on 612 live drinks, those that didn't fill him, 30 / 34 / 41 (q25 / median / q75), under 30 hits a median
  40: now 28-50 (25-40 before, from the trip's six). A vet channel on him: his hits' rise at its finish 21 / 29 / 36
  (q10 / median / q90, n=167): now 20-37 (12-25 before, from 11). Live Logan fell below 15 hits 2.9 times an hour and
  mostly lived (7 -> 71, 15 -> 54 on a potion); the simulated one 1.2 times and nearly always died. Deaths 1.2 -> 0.9
  an hour.
- **A caster's shot strays to Logan** (`world.SHOT_AT_PLAYER_P` 0.2): a monster shooting at a pet sends a shot at him
  instead when he is in its reach and sight. Live his share of the casters' attributed hits was the purger's 0.23,
  the shadowguard's 0.18, the banshee's 0.17, the minion's 0.12, simulated 0.00-0.05. 288 runs each: 0 gave his damage
  0.63x and the potions 0.64x, 0.1 0.83x and 0.83x, 0.2 0.99x and 1.02x, deaths 0.9-1.1 an hour throughout (raising
  `RETARGET_P` to 0.1 or 0.15 instead: 0.69x and 0.75x, deaths 1.2 and 1.3) [INFERENCE: the mechanism].
- **The yardstick's runner** (`parity.RUNNER_SINCE`, `--since`'s default since 2026-10-21): the live visits from
  10-15 21:10 were run by several runners, and the crawl that seeks monsters in view (11c884b) came only at 10-17
  23:08; the simulator runs the current one. Its seeks ("in view at N tiles: patrolling toward it") came 74 an hour
  simulated against 21 on all live visits, and the "where the crawl goes", gold, bard and west-wing gaps of the
  earlier tables were largely that. The visits since 10-17 23:08 (32, 3.76 h) are the yardstick now (the earlier 47
  with `--since 2026-10-15T21:10`).
- **Spawns and the eerie rate on that yardstick**: a second tormented soul at (5236, 685) (54 idle first sightings at
  x 5235-5239, y 670-687, two at once 7 times; met 17.8 an hour simulated against 25.8); the dear rare spawns refitted
  (the blightmare back to 120-300 s, the daemon and the master reanimator 240-480 s, the consort 360-720 s; met
  live 5.3 / 3.5 / 3.2 / 1.6); the eerie corpses' level rate 7.5 an hour (3.7 came into view live, 2.3 at 5.0).
- **Whom the pets' foes hit**: of the monsters' attributed hits on all 41 live visits the gravebug took 81 %, the
  phoenix 9.6 %, Logan 9.4 %; the simulator with the phoenix's `threat_x` 0.3 78 / 11.6 / 10.6 %, with 0.1 80 / 9.4 /
  11 %: now 0.1. The nightstalker (`pets_first`) takes the Tank before the phoenix (live 94 % of its hits on the
  gravebug, 5 % on the phoenix; any pet put 32 % on the phoenix).
- **The vet supplies' heal on a pet** (`vet.heal_pet` 104-202, median 135): the gravebug's hit bar rose 23 / 30 / 45 %
  (q10 / median / q90, n=145) at a channel's finish live, x 4.5 hits a percent; 40-120 before (36 from the first
  capture). Vet supplies an hour 1.19x -> 1.11x.
- **The elder vampires keep near their points** (a spawn's `spread`, never wider than `defaults.spawn_spread`): live
  their idle first sightings stood 1-2 tiles off (the countess, 15 of 19) and 2-3 (the elder vampire, 19 of 21).
- **The runner's approach passes over a target behind a purger** (`tamer.Team.approach`, docs/HUNT_LOOP.md): the
  simulated runner backed off from a purger, approached the same target the same way and held again 1-3 s later,
  7 repeated purger holds an hour (live none in the 1.15 h of hold lines since the purger rules of 10-18 17:06); purger
  holds 10.2 -> 4.7 an hour (live 3.5), pull holds 1.20x -> 1.16x.
- **The interval of a rare count** (`parity.boot`): the bootstrap over visits can't hold more events than the visits
  that had one, and read the live 2 deaths in 3.76 h as 0-1.4 an hour; a count of 200 or fewer is widened to its
  exact Poisson interval (0.06-1.92 there).
- **Deaths**: per blightmare engagement the simulator kills Logan as live (1 death in 5 live infection episodes, 10
  in 45 simulated), but its blightmares reach him 2.7 times an hour against 0.9 on all live visits (1.5 on the
  yardstick's 2.67 captured hours); 9 of 23 simulated deaths had a blightmare and its diseases in their last 15 s.
- **A vet channel's finish with a whole pet in range** says "You finish using veterinary supplies." (live 373
  channels on the yardstick's captures, none "too far"; the simulator said "too far" in 111 of 1,417, 93 of them with
  the gravebug in range but whole again by then). The runner treats both alike: the batch's numbers didn't move.
  The vet's heal per channel matches (the gravebug's bar rose a median 34 % from below half, n=79, 1 % of those
  filled it); the devours too (104 an hour live, 109 simulated); 1.12x the channels is open.

| per hour on the level | live since 10-17 23:08 (95 % interval) | live since 10-15 21:10 | sim at the start | sim now |
|---|---|---|---|---|
| kills | 103.8 (97.4-110.3) | 96.1 | 87.8 | 103.2 |
| gold | 114,000 (107,600-119,800) | 91,800 | 89,500 | 112,500 |
| damage on Logan (overhead numbers live, the world's simulated) | 2,588 (2,185-3,078) | 2,362 | - | 2,485 |
| hits lost (the runner's count) | 2,424 (2,051-2,851) | 2,144 | 2,125 | 2,375 |
| heal potions | 51.6 (43.4-60.3) | 48.0 | 46.4 | 51.6 |
| vet supplies | 144 (132-157) | 129 | 227 | 161 |
| stand-offs | 31.7 (24.5-39.0) | 28.9 | 30.9 | 26.8 |
| retreats | 1.6 (0.3-3.5) | 1.7 | 3.3 | 1.6 |
| pull holds | 92.0 (82.2-102.0) | 83.6 | 64.0 | 106.7 |
| discord successes | 78.5 (72.4-84.7) | 67.0 | - | 81.2 |
| discord fails | 35.4 (28.7-42.1) | 31.5 | 51.4 | 41.8 |
| peace successes | 36.7 (30.8-43.4) | 29.2 | - | 37.2 |
| peace fails | 18.9 (14.2-24.0) | 15.4 | 23.3 | 19.7 |
| deaths to monsters | 0.5 (0-1.9) | 0.6 | 1.7 | 1.4 |
| deaths on the walk out | 0.5 (0-1.9) | 0.5 | 0.5 | 0.5 |
| soul jars filled | 1.3 (0.3-3.1) | 0.9 | 1.2 | 1.3 |
| eerie corpses seen | 3.7 (1.7-6.4) | 2.7 | 1.6 | 3.4 |
| damage on the gravebug | 11,794 (10,460-13,063) | 10,937 | 14,255 | 10,905 |
| damage on the phoenix | 2,165 (1,640-2,749) | 2,150 | 4,779 | 2,722 |

"At the start": the scenario and runner of the morning (c334fce) with eerie corpses and players, no `--prior`;
"now": with the fixes above (288 runs, seeds 1001-1288, 99.5 h). The damage on Logan: live the overhead numbers on
him match the server's status drops (12,843 to 12,805 on 41 visits); the runner's own hits-lost count reads 0.94x of
them on the yardstick and 0.96x of the world's simulated. Monsters met an hour: every type within the yardstick's
interval but the void slime (not in the scenario). Crawl time by zone 16/21/30/28/5 % live, 15/28/30/22/5 %
simulated. The 18:22 replay: 2 deaths of 24, 14 jars, lowest hits median 59.

**On par** (one-second samples, all 41 visits, 5.2 h, against 12 simulated runs, before the retarget): the pace
(5,555 walk requests an hour on the level live, 5,836 simulated; quiet and standing 18 % of the time live, 15 %
simulated; moving with nothing in war mode in view 27 % in both; fighting in view 55 % and 58 %), Logan's distance to
the nearest monster in war mode (adjacent 7.6 % of fighting time live, 9.2 % simulated), the gravebug's fights (a
monster in war mode beside it 0.55 on average live, 0.53 simulated after the phoenix fix), whom a monster hits first
(Logan 15 % in both), the server's answers (a skill's target cursor median 46 ms, a corpse opened 47 ms) and the
runner's reactions to them (the next packet after a bard result median 2.7 s live, 2.3 simulated; after a vet
channel 0.47 and 0.3). Since: the phoenix's distance from Logan in fights, idle monsters' drift, the share of the
monsters' hits on each of us.

**Still apart** (open, on the yardstick):
- **Pull holds** 1.16x: by reason, idle monsters "in sight: letting it come" for the tormented souls (12.9 an hour
  against 6.1 in 1.97 h of live hold lines), the nightstalker (5.9 / 3.1) and the elder vampires' "would see us"
  (6.0 / 4.1, 4.1 / 1.5); the bound souls fewer (2.7 / 7.6). Vet supplies 1.12x (just above the interval's 157).
- **Deaths** 1.4 an hour against 0.5 (inside the Poisson interval of the 2 live deaths): the blightmare engagements
  above.
- The void slime (1.9 met an hour live) isn't in the scenario: 5 first sightings in 41 visits, idle at (5244-5248,
  733-737), 16-18 tiles from Logan, never a runner line about one (no fight, no hold).
- Of the ~45 rates compared, 2 outside their 95 % interval is what parity itself would give by chance (2.25
  expected); both are 1.1-1.2x.

### Parity: the live side names traps and bleeds (nightly 2026-12-21)

The simulator names the damage on Logan by its cause (`player_damage_by`: the monster, else the kind: "blood trap",
"spike trap", "gift trap", "gift bleed", "bleed" for a monster's bleed ticks); parity's live side gave each number to
the nearest monster in war mode within 12, else "unknown". Damage with no monster behind it was "unknown" live and
named simulated, a one-sided pair every night. Now `parity.live_sources` names each live number as the simulator
does: a Winterlands gift trap's by its line over Logan ("The gift is a trap!", the number with it), else the damage
review's reading of the same capture (`damage_review.scan` + `classify`): a DoT tick by what put its stack on (the blood
trap's pulse, the spike trap's line, "Shard fragments cause you to bleed!" for "gift bleed", any other bleed
"bleed"), a spike trap's hit by its line, else the monster it reads (a hostile copy of Logan or a pet "transfixed
copy"); its "unknown" falls back to the nearest monster as before. The scan replays each capture twice (SCAN_V 7).
Shares of the damage on us, live / sim, on the nightly batches (live 2026-12-18 04:00 to 12-21 04:00):

| time 1 | before | after | sim |
|---|---|---|---|
| unknown | 0.09 | 0.00 | 0.00 |
| blood trap | 0.00 | 0.07 | 0.09 |
| greater earth elemental | 0.36 | 0.38 | 0.52 |
| apostate soldier | 0.11 | 0.07 | 0.03 |

| winterlands normal | before | after | sim |
|---|---|---|---|
| unknown | 0.20 | 0.03 | 0.00 |
| ? (a nameless mobile) | 0.04 | 0.00 | 0.00 |
| gift trap | 0.00 | 0.07 | 0.32 |
| gift bleed | 0.00 | 0.08 | 0.14 |
| bleed | 0.00 | 0.19 | 0.04 |
| winter storm | 0.15 | 0.12 | 0.02 |
| winterlands enforcer | 0.14 | 0.02 | 0.02 |

What still differs is the simulator's: the gift traps (138 an hour live, 458 simulated), the monsters' bleeds (368
an hour live, the shardlings' ice shards among them, against 55), the hoary wyrm (0.10 live, none simulated), the winter
storm, the miscreant (0.01 / 0.14) and wolfrider (0.02 / 0.10); in Time the greater water elemental and apostate
medic (0.07 and 0.06 live, none simulated).

## Shoving and stamina (2026-10-22)

User 2026-10-22: "in Outlands I can run through mobs when I have full stamina, and they block me when I don't". Before,
`World._walk` refused every step into a monster's tile and let one into a player's or pet's at full stamina for free;
our stamina never changed. Measured with `harness/sim/shove_scan.py` (the 82 captures since 2026-10-13, replayed through
`WorldRuntime`; docs/NOTES.md "Mobiles don't block walking in UOO"):

- **A shove**: a step into a live monster's or another player's tile goes through at full stamina only (into monsters
  at full 202 confirmed, 1 refused; below full 250 refused), with "You shove something out of the way." (cliloc
  1019042; 1019043 "something invisible" for a hidden one), the confirm, then 0xA3 with 10 less (25 -> 15 at all 83 such
  shoves with the cliloc). `SHOVE_STAM`, metric `shoves`, `shoves_by`.
- **Our own pets don't block**: steps into GraveRobber's or AlaFlambe's tile went through 1,257 of 1,278 times, 244 of
  255 below full stamina, 14 with the shove cliloc [INFERENCE: the owner walks through, or the pet steps aside first].
  With the pets blocking as other mobiles do the simulated runner shoved its own pets 86 times an hour and drank 32
  refreshes an hour.
- **Stamina**: a point off every 15 steps on foot (`STEP_STAM_EVERY`: 1,464 of 3,393 intervals between Logan's -1
  drops on Maus 3, most since 10-18; 19 before 10-17, 737 [INFERENCE: a server change]), a point back every 2.04 s
  (`STAM_REGEN_S`: q10-q90 1.98-2.07 s, n=4,255). Logan below full 22 % of his time on the level live (5.6 h since
  10-17 23:08), 22-23 % simulated.
- **The Total Refresh** (the loadout's 15, `refresh_potion`): stamina to full (live 15-17 -> 25 at once); at full it
  isn't drunk [INFERENCE: ServUO's cliloc 500767]. Metric `refresh_potions`.
- **Not modelled: a hit takes a stamina point.** In capture 20261103_101743, 75 of 102 hits over 5 on Logan at full
  stamina came with a -1 0xA3 (2026-11-03; docs/NOTES.md "A cover onto an abomination"), so under fire a shove is
  mostly refused live where the simulator lets it through. `sim/fight2321.py` applies it (off with `--no-hit-stam`).

Per hour on the level, live (6.76 h of captures on Maus 3 since 10-17 23:00) against the simulator (200 runs, seeds
1001-1200, the goal batch below): shoves 5.9 / 14.4, refused steps into a mobile 14.5 / 9.3 (the simulator's all
refused steps), Total Refreshes 2.1 / 6.2 (Limits: the runner's view has no lag).

The goal batch (`run.py --runs 200 --seed 1001 --careers 20 --others --eerie --prior <the store frozen at EPOCH> --
--vet-range 5 --crawl-learn-s 180`, docs/NOTES.md "Half the deaths in the simulator"), before and after this change:

| 200 runs | deaths/h | gold/h per run | kills/h | pet-death runs | pets left behind |
|---|---|---|---|---|---|
| runner 41412d3, old walking | 1.047 | 98,707 | 93.1 | 4 | 1 |
| runner 41412d3, shoves and stamina | 0.835 | 101,862 | 94.6 | 1 | 3 |
| runner d703532 (main), old walking | 0.512 | 104,554 | 97.4 | 5 | 2 |
| runner d703532 (main), shoves and stamina | 0.267 | 106,994 | 97.8 | 11 | 6 |

With the older runner the deaths in the countess corridor around (5192, 672, 25), where refused shoves at 25/25 had left
it "cut by mobiles … waiting", went 12 -> 1, and it is near the live yardstick (deaths to monsters and on the walk out
1.0 an hour live, "Parity with the live runs"). The current runner's pet-death runs rose 5 -> 11 (open). test_sim
`test_shove`.

## Cast and flight times; traces (2026-10-23)

User 2026-10-23: see everything in a simulator run (mobiles, statuses, projectiles and casts, swings, damage) to devise
new strategies, and give the monsters' and pets' ranged attacks their real cast and flight times.

**Measured** (`sim/cast_scan.py`, 103 captures since 2026-10-10, 33 with samples; raw rows in `logs/cast_scan/`, not
committed). An `effect` sample is a moving 0xC0 from a monster (or our pet) to another mobile: cast = the source's last
0x6E within 3 s before it, flight = the effect to the first '-N' over the target within 2 s (dropped when another mobile
within a tile of the target animated within 0.15 s before the number: the melee attribution rule above). Types that
send no 0xC0 get `anim_hit` samples: a monster 0x6E with no 0xC0 from it within 3 s, then the first '-N' on us or a pet
2+ tiles from it. Medians (q10-q90):

| type | samples | cast s | flight s | effect |
|---|---|---|---|---|
| blightmare | 57 effects / 43 flights | 1.21 (1.19-1.24) | 0.50 (0.44-0.51) | 0x36D4 (14036) speed 7, hue 2821 |
| banshee | 77 / 61 | 1.22 (0.37-2.03) | 0.51 (0.48-0.52) | 14036 speed 7 |
| shadowguard, shadow minion, countesses, reanimators, reanimated daemon, forgotten soul, familiar, vampire | 5-56 each | 1.18-1.35 | 0.50-0.51 | 14036 speed 7 |
| calamity | 618 / 531 | 0.05 (0.03-0.20) | 0.33 (0.08-0.88) | 7816 speed 10, hue 1165 |
| corpse purger, elder vampire, eldritch experiment, reanimator zealot | 96 / 37 / 8 / 9 anim-to-hit | 0.84 / 1.60 / 1.57 / 1.74 | none | no 0xC0 seen |
| the phoenix (AlaFlambe) | no 0xC0, no sample | - | - | none: its hit stays at its animation [INFERENCE] |

The spellcasters cast ~1.2 s and fly ~0.5 s at every distance (the 14036 fireball's flight median 0.51 / 0.51 / 0.50 s
at 1-3 / 4-7 / 8+ tiles, n=119 / 127 / 82). The `*monsters*` pool (`defaults.ranged_cast_s`, used by the fleshweaver and
the muddled vampire hunter only) is 618 of 1060 calamity shots, so it sits at a 0.15 s cast: a known skew, kept as the
plan's rule. Each number is in `mausoleum.json` (`ranged_observed.<type>` / the phoenix's `ranged` / `defaults`) with its
`cast_note`.

**Model** (`World._cast` / `_release` / `_impact`): at its attack time a monster (or pet) starts a cast: the 0x6E
(`cast_action`) to the client, `cast_s` standing (no step, no melee, no timed special), then the release: lost when its
target is gone, beyond `range` or out of sight then (the next cast `every_s` x 0.85-1.15 later), else the 0xC0 (`effect`;
sent when the caster or its victim is in our view or us [INFERENCE: the live server's broadcast range]) and the hit
`flight_s` later, wherever the victim stands by then; the attacker's death meanwhile doesn't stop a hit on its way.
Damage never breaks a cast; pacifying, losing the target, a banshee's dematerialize, a transfix on a casting pet and death
do. The 20 % shot at the player instead of a pet (`SHOT_AT_PLAYER_P`) is drawn at the release. The reds' own cast model
(sim/reds.py) is unchanged. The runner now sees the casts as live: an animation, then the effect on us before the hit
(`threats.py` reads the effect).

**Traces** (`sim/trace.py`): `run.py --trace [DIR]` (default `logs/sim_traces`, gitignored) and `fight*.py --trace DIR`
write `<stamp>_<label>_s<seed>.trace.jsonl.gz`: a head (seed, runner args, per-type ranges), every mobile's record at a
key line every 10 s and the changed fields each tick, the world's timers, the ground items, and events (hurt, heal, die,
swing, cast, release, cast_lost, ability, bard, song, potion, vet, recall, spawn, say, sys, speech, the runner's intents
and log lines). The tracer only reads the world (`test_trace_no_side_effects`: a traced run is the untraced one). A
30-min `--at-hunt` run (seed 5, 12.5 game minutes to its first leave): 250 KB, 9.1 s wall against 6.0 s untraced. The
viz's Sim page plays a trace back (docs/VISUALIZER.md).

**Parity before and after** (the "Parity with the live runs" batch: 144 runs, seed 17, `--others --eerie --prior`, live
53 visits / 6.81 h; `parity.py` rows per hour on the level; nothing retuned, the user decides):

| row | live (95 %) | before | after |
|---|---|---|---|
| us (damage on Logan) | 2552 (2237-2881) | 1968 << | 1843 << |
| pet:AlaFlambe | 2430 (1957-2900) | 2565 | 2423 |
| pet:GraveRobber | 11587 (10394-12824) | 10944 | 10826 |
| hits_lost | 2416 (2122-2716) | 1890 << | 1779 << |
| potions | 52.3 (46.3-58.7) | 48.9 | **45.8 <<** |
| vet | 145.7 (134.6-157.4) | 162.1 >> | 158.6 >> |
| lost_kills | 10.6 (7.2-14.0) | 7.6 | **6.6 <<** |
| discord_fail | 35.0 (30.7-39.5) | 39.6 >> | 38.2 |
| deaths_mob | 0.4 (0.0-1.3) | 0.7 | 0.5 |
| met:shade wolf | 26.6 (22.2-31.2) | 22.3 | **20.7 <<** |
| banshee's share of the damage on us | 0.03 | 0.12 | 0.09 |

Deaths in the batch 28 -> 17, pet deaths 4 -> 8. Left the live interval: potions, lost_kills and met:shade wolf (the
last a first-sighting count the cast model doesn't touch [INFERENCE: draw noise]). The damage on Logan, already under
the live rate, fell a further 6 % [INFERENCE: casts now lost when he steps out of range or sight first]. Time-to-kill
medians moved under 2 s per type (tormented soul 18.3 -> 18.8, blightmare 20.4 -> 19.3).

## Tidal Tomb (2026-10-24)

The second scenario, `harness/data/sim/tidal_tomb.json`, is built from Logan Wolf's first visit. The user played it
on 2026-10-24 from 10:59:55 to 11:14:06 (capture `20261024_102346`).

It is the start of a Tidal Tomb crawler like the Mausoleum's. Every number carries its evidence in the scenario's
notes. docs/NOTES.md "Tidal Tomb" has the operational facts.

```mermaid
flowchart LR
  Home -- "recall: row 'Tidal Tomb Inside'" --> A["level 1 arrival (6653, 2097)<br/>golden gate (6652, 2095)"]
  A -. "(6656-6657, 2109) exit" .-> Out["outside (3861, 3585)"]
  A -- "(6718, 1984)" --> L2["level 2, under water<br/>arrival (6943, 2004)"]
  W["level 1 west end (6609, 2060)"] -- "strip (6608-6610, 2060)" --> L2
  L2 -- "(6834, 2079)" --> W
  L2 -- "north strip (6884-6885, 1929)" --> L3["level 3, under water<br/>arrival (7162, 2221)<br/>Recovery Dolphin (7164, 2210)"]
  L3 -- "arrival row (7161-7162, 2221)" --> L2
  L2 -- "crimson gates (6913, 2071), (6897, 1992)" --> Totem
  A -- "golden gates: the runner's leave" --> Totem
  Totem -- recall --> Home
```

**What was built from the capture and the store:**

- **Levels, by a map flood fill** (`pathfind.Walk` from each arrival):
  - Level 1: x 6608-6738, y 1932-2109, 7,701 tiles.
  - Level 2: x 6817-6967, y 1909-2098, z down to -127, 7,278 tiles.
  - All 1,153 of Logan's steps there walk on the map.
  - Level 1 is the hunting level by default (`area`). Logan spent 485 s there and 320 s on level 2.
  - Level 3 and the boss rooms weren't reached.
- **Six teleporters**, with the gates and the recall rule. The recall rule now covers both dungeons:
  `escape.recall_forbidden` and `aggro`'s wiki stats read every scenario.
- **68 spawns** from the first sightings, both levels. This is one visit, not the Mausoleum's 41-visit check.
- **`tidal_tomb_kb.json`** (`sim/kb_scan.py`): 41 creatures, including the bosses, and the tameables' follower
  abilities.
- **`tidal_tomb_observed.json`** (`calibrate.py --scenario tidal_tomb`): 21 creature types.
  - A red player, *BUL SA PA oOo*, is left out of the creature types since this change.
  - Hits: the wiki's + 1 in numbers for 13 of the 15 types killed in view. The exceptions are a bottomfeeder, which
    took 3,921 against 3,500 hits (its feed heals it), and a `[Paragon]` giant pincer crab at 15,001.
  - Gold lifted per corpse: within 10 % of the wiki's value for 10 of the 14 types. Above it: the clearwater
    grouper (+61 %, n=2), the giant pincer crab (+44 %, n=2, one a paragon), the ruby smallshell (+46 %, n=2) and
    the soulcatcher (+14 %, n=1). The simulator keeps the wiki x 0.9-1.15.
  - Melee overrides where calibrate's one-monster-in-reach rule took a noughtilus's ooze ticks for a neighbour's
    hits (`melee_observed`).
  - Shot damage for the drowned mariner and the soulcatcher (`ranged_observed`).
- **The character's blocks are the Mausoleum's** (`inherit`). Barding takes the game's own Guide "Barding Chance"
  Logan opened on 5 types (`bard.guide`, used before the wiki formula). Songs are 16.9 % here. The live durations
  were discord 68 s, peace 34 s and provoke 42 s.

**New mechanics** (world.py, scenario-driven, so a Mausoleum run is unchanged):

- **Oxygen** (scenario `oxygen`, patch notes #4641-4645, measured live since 2026-10-25: "Level 3 and the later
  visits" below).
  - Under water, the player's time adds up. It refills on leaving the underwater levels, or at a Recovery Dolphin.
  - From 732 s on: -5 every 6 s, and each pet -5 % of its max, never below 66 %.
  - From 1464 s on [INFERENCE]: -10 / -10 %, never below 33 %.
  - No song cuts this damage (`UNPREVENTABLE`).
  - Live: the 'Oxygen' gump came every 6 s, its bar a step every 30 s. Since 2026-10-28 the simulator sends it too, with
    its fitted bars and the deprivation's two lines ("Oxygen: the refill legs").
  - Before 2026-10-25 these were the patch notes' numbers: 10 and 20 minutes, every 5 s, a hit while above the floor.
- **Ooze aura** (oozing noughtilus, special `ooze`): 4 bursts 0.3 s apart on everyone within 2 tiles, every 7-12 s.
  The capture had 9 bursts, and the wiki's Ooze Aura matches.
- **Brood** (dungeon-nest crab, special `brood`): '*digs*', then a pincer crab '*emerges*' beside it 0.5 s later,
  every ~15 s while it fights, at most 2 of its own up. Live, 8 crabs emerged beside fights.
- **Feed** (bottomfeeder): the vampire's mechanism with the capture's ticks.

**Runs** (2026-10-24, from home, 30 game minutes):

- **Level 1**: 8 runs, seeds 3-10, `--compare`, 4.05 h on the level. None died, no pet died, and each banked
  ~42-46k gold.

  | per hour on level 1 | sim | Logan's visit (8.1 min) |
  |---|---|---|
  | kills | 207 | 245 |
  | damage to us | 370 | 1515 |
  | vet supplies | 103 | 156 |
  | heal potions | 4.2 | 7.4 |
  | discord success | 0.88 | 0.94 |
  | gravebug : phoenix damage taken | 16.6 | 10.6 |
  | gold looted | 85,074 | 115,600 |

- **Level 2**: 8 runs, seeds 4-11, `--area` level 2.
  - Command: `-- --enter-via 6718 1984 --leave-gate 6913 2071`.
  - 3 of 8 died. Two died within 2 minutes of the arrival, to drowned mariners' and soulcatchers' shots.
  - The oxygen bit in every run past 10 minutes.
  - Level 2 needs crawler rules (oxygen, the shooters at the arrival) before a live try.

**Open on Tidal Tomb:**

- **Damage to Logan on level 1 is a third of live** (520/h with his armor since 2026-10-24, "Player armor"; a
  quarter before). Live, his 11 hits of 22-32 came from monsters on him, not on the pets: flying mantas 3 times, a
  ruby smallshell's Pierce Claw twice, and a singing noughtilus. The Mausoleum's threat rules (inherited) send
  fewer here.
- **Not modelled**, all listed in the scenario's `specials.note`:
  - armor pierce;
  - the scavenger's large swing;
  - Pressure;
  - the ooze's greater poison;
  - Recovery Dolphins (placed since 2026-10-25).
- **The arrival tile holds a golden and a crimson moongate** (0x4003D7B5 hue 2822, 0x4001AA04 hue 2820; the user's
  in-game map shows both, 2026-10-26). The runner's leave double-clicks the first gate item on that tile. Since
  2026-10-26 the sim has both, the crimson first as in the captures, with the golden one's rows; which menu opens there
  live is untested.
- **Live, the Tidal rune is in the runebook "Bad Places II".** It is not in Logan's tome, which is what the
  simulator's tome row stands for.

### Level 3 and the later visits (2026-10-25)

User 2026-10-25: mine the day's run "through Tidal Tomb to the first part of level 3" to flesh out the simulator.

The capture held more than that run. Capture 20261024_102346 also had four visits on 2026-10-24's evening (levels 1-3)
after the scenario was built from its morning. All of them are evidence now. The facts are in docs/NOTES.md "Tidal
Tomb: the later visits and level 3"; every number is in the scenario's notes.

**The data:**

- **Level 3**, by a map flood fill: x 7049-7255, y 1908-2221, 14,873 tiles. Logan saw only x 7156-7217, y 2151-2221.
  - It is in the dungeon's box (no recall there) and under water (`oxygen.underwater`).
- **14 teleporters.** The new tiles are the strips' other columns, the level 2 <-> 3 pair, and the exit's neighbour.
  Also in `teleporters.json`.
- **Five gates.** New: the golden 0x4003D7B6 (6685, 2064) on level 1 and the crimson 0x4003D7B9 (6897, 1992) on
  level 2. Every gate has the live nine rows; the golden gates had a lone Totem row before.
- **126 spawns**: the first visit's 68, plus 58 from the later visits. The 58 were added only where the first visit
  couldn't see (more than 18 tiles from every tile it stood on), so its spawns aren't counted twice: 13 on level 1,
  39 on level 2, 6 on level 3.
- **`tidal_tomb_observed.json`** from both captures, 43 creature types.
  - Its pets differ by visit: GraveRobber and AlaFlambe; GirthyEarthy, fireminion, a searing imp and a tidal mantis;
    the Nightmares and the imp. `damage_to_pets` mixes their armor.
  - The simulator's pets stay the gravebug and the phoenix.
- **Level 3's creatures** (`specials`, `melee_observed`, `ranged_observed`, each with its numbers in the note):

  | type | measured | modelled as |
  |---|---|---|
  | tidal sea serpent | swings 49-71 / 3.4 s; every 7.7 s 85-126 on each pet within 3 | melee override; `burst` radius 3 |
  | giant astral zoa | 78-82 on pets at 5-7, Logan 35-56, every ~6 s; 29-51 on 3 of us within 12 every 3-5 s; 35-54 singles / 3.5 s | two `burst`s (`astral`, `volley` with `targets` 3); spell override |
  | giant combustive zoa | 82 -> 128 on every pet, Logan 32-41 within 12, every 5.8 s; singles 40 -> 74 | `burst` radius 12 (no stacking); spell override; since 2026-10-29 its scorch on its target and each of us within 3 ("Tidal Tomb: the combustive zoa's scorch") |
  | greater razorfin | swings 36-70 / 3.4 s; an 18 every 1.27 s that outlived it by 14 s | melee override; `bleed` on every hit |
  | colossal pincer crab | 29-69 singles | melee override |

**The code:**

- **The dolphin** (`oxygen.dolphins`, `dolphin_r` 8, `dolphin_every_s` 5.25): on its own tick, our oxygen refills
  within 8 tiles of it, with "Your oxygen is refilled." (`World._oxygen`). The dolphin is no mobile in the sim.
- **Oxygen**: the first hit comes as the stage starts (live, with the bar's last step), and no hit takes one below
  the floor.
- **`burst`**: an `id` gives a type's second burst its own cooldown, and `targets` hits at most that many of us in
  range, picked at random.
- **`calibrate.py`**: the time in the region is summed over the visits. Before, `t1 - t0` spanned the gaps between
  them, in the AR seconds and the damage per minute.
- Tests: `test_tidal_oxygen` (new numbers, the floor), `test_tidal_dolphin`, `test_tidal_level3_bursts`, and level 3
  in `test_tidal_recall_rule`.

**Runs** (2026-10-25, from home, 30 game minutes, 8 runs each, `--compare`). Live is per hour on the level over all
visits, from calibrate's level clusters: level 1 1,608 s, level 2 2,701 s, level 3 822 s. The sim's hours on the level
were 4.08, 1.92 and 0.11.

| per hour on the level | L1 sim (2026-10-24) | L1 live | L2 sim | L2 live | L3 sim | L3 live |
|---|---|---|---|---|---|---|
| kills | 236 (207) | 257 | (whole run) | 135 | (whole run) | 31 |
| damage to Logan | 604 (520) | 1,413 | 2,774 | 2,980 | 10,876 | 3,180 |
| runs where Logan died | 0 of 8 (0) | none | 5 of 8 (3 before) | none | 5 of 8 | none |

`--compare` counts kills, vet supplies and potions over the whole run but divides by the hours on the level. That
holds on level 1, where the walk in is short. On levels 2 and 3 most of a run is the walk, so only the damage row
compares there.

- **Level 1** (seeds 3-10): 97.5k/h looted and banked (85k looted before). Kills moved from 207 to 236/h, against
  the first visit's 245. Damage to Logan stays under half of live.
- **Level 2** (seeds 4-11, the command above): damage to Logan is now near live. The new spawns on its west and
  north made it deadlier: 5 of 8 died (3 of 8 before), to shots and swings on the walk.
- **Level 3** (seeds 4-11):
  `--area 7047 1906 7257 2223 -- --enter-via 6609 2060 --enter-via 6884 1929 --leave-gate 6897 1992`.
  - 4 of the 5 deaths came on the walk in, on level 1 or level 2's north (ocean bedrocks, voidfins, shellpods). The
    fifth came on level 3, to the giant astral zoa.
  - Pets died in 7 of 8 runs. Live, 7 pet deaths came in 822 s there, and Logan none.
  - On level 3 itself (6.6 min over the 8 runs) Logan took 10,876/h, 3.4x live's 3,180. Why is open: too few minutes
    to split by source.
  - Of the runs that lived, none could leave: "recall home failed (moongate: onto the moongate: no route from
    (7158, 2194))". The Mover plans no route through a teleporter, so a leave gate on another level was out of reach.

**Later the same day** (user: "We can leave lvl 3 by going back to the crimson gate on lvl 2, as I did"; "Barding
depends on the quality of the instrument"):

- **The runner's `--leave-via`** (docs/HUNT_LOOP.md "The gate a level up"): the leave steps up the arrival strip
  first, then walks to the crimson gate. Level 3's command gains `--leave-via 7161 2221`.
  - A first batch showed a hurt leave healed on level 2, was called off and hunted level 2 for the rest of the run.
    Since then a leave that went up a level isn't called off.
  - `test_go_home_tidal_level3`: `--go-home` from (7170, 2200) comes home by the strip and the gate, both pets
    along. Without `--leave-via`: "no way out from (7170, 2200)".
- **The instrument** (`bard.instrument`; docs/NOTES.md "Barding: the instrument changed"): the first visit was played
  with an eminently melodious sackbut (+15), today's with an exceedingly melodious psaltery (+20).
  - `run.py --instrument QUALITY` plays another quality for a batch (`sim.scenario.play`); the summaries name it
    (`instrument`). Until 2026-10-26 Tidal Tomb kept each quality's measured numbers (`bard.instruments`) and the
    Mausoleum fixed ones; since then the quality is a bonus to the effective barding skill in both ("Barding from the
    effective skill"), and only the quality matters (user 2026-10-26: not the instrument's kind).
- **Runs after both** (8 each, same seeds):

  | | level 1 | level 3 |
  |---|---|---|
  | damage to Logan per hour on the level | 851 (604 before; live 1,413) | 11,585 (live 3,180) |
  | runs where Logan died | 1 of 8 (0) | 8 of 8 (5) |
  | runs that banked gold | 8 of 8 | 2 of 8 (0) |
  | kills per hour on the level | 234 (live 257) | (whole run) |

  - Level 3: 4 deaths on the walk in as before, 4 more on level 3 or its leave. Two runs got home with gold
    through the strip and the gate before dying on a later visit.
  - Level 1's one death and its higher damage come from runs that went differently with the new barding; 8 runs
    don't separate that from chance.

**Open:**

- The walk in through level 2 kills Logan in the sim as the level 2 runs do. Live, the user fought through it.
- Level 3 kills Logan in the sim; live, 822 s there cost the pets 7 deaths and him none.
- Level 3's creatures are the first part's only; the boss rooms and their dolphins are unknown.
- Not modelled: the combustive zoa's stacking scorch (its scorch itself since 2026-10-29), the astral zoa's spell backlash (a casting penalty: does it
  touch the recall?), the serpent's occasional second 48-53.
- `--compare`'s kills, vet and potion rows on a level with a long walk in (above).
- `--compare`'s `trip` is the first visit's, played with the sackbut.
- The Nightmares (2 control slots each, 228 hits, casters) aren't a simulator pet. Live they stood 7-10 tiles off
  the zoas, and the zoas' area hits found them there.

### Stuck in the pit (2026-10-26)

User 2026-10-26: a 30-minute level 1 run (seed 1, trace `20261026_184059_tidal_tomb_s1`) "gets stuck about 4:30 in
and doesn't engage any more mobs".

- **What happened:** at 279.5 s a patrol to (6650, 2050) stepped from the ledge (6657, 2053, 19) to (6656, 2053, -18),
  into a sealed 57-tile pit at x 6650-6662, y 2048-2061. No route left it, and live Logan never stood in it.
  - From 287.7 s every waypoint failed: "no route from (6655, 2055); skipping it for 600 s".
  - For the next 25 minutes he patrolled between the pit's two waypoints. After the first 4.5 min the run made no
    more kills (19 by then).
- **Why:** `pathfind.Walk` skipped every object with the tiledata Door flag, so the walker could open doors. The
  pit's walls are secret-door art statics (0xE8-0xF7) that carry the flag (docs/MAP.md). The planner and the
  simulator's own walk share `Walk`, so both let him through.
- **Fix:** the Door flag is skipped only on ground items. A static with it blocks like any wall
  (`test_pathfind` "static walls with the Door flag block").
- **The same run after the fix** (same seed and runner arguments): 131 kills in 30.5 game minutes, 20-25 in every 5
  minutes, 55,240 gold banked over two visits, no "no route".

### Level 1 walked whole (2026-10-26)

User 2026-10-26: "I have explored all of level one of TT ... make sure the simulator has all the monster spawns and
mechanics accounted for on level 1". Capture 20261026_183552, 20:30:34-20:45:36 (902 s on level 1), GraveRobber and
AlaFlambe, AR 120. Logan stood within 12 tiles of 96 % of level 1's floor (99 % with the earlier visits).

**Spawns.** All 10 creature types he met were in the scenario. Its 61 level 1 spawns missed whole rooms:

- The earlier visits' spawns came from first sightings, and the later visits' only where the first visit couldn't
  see. The first visit had looked into the west rooms (x 6620-6648) while they were empty, so the later visits'
  monsters there were left out.
- Added 25 (86 on level 1 now; `spawn_note`): each an idle first sighting (not war mode, not `*emerges*`) more than
  8 tiles from every spawn of its type. 24 are today's, mostly the west rooms and the south-east room (x 6688-6723,
  y 2056-2094), which had none. The 2026-10-24 capture had two unnamed manta bodies idle in that room at the same
  spots. One more is a nest crab of 2026-10-24 that the old rule had dropped.
- Kept: 6 old spawns met nothing of their type today, each in view 16-97 s, which a respawn explains.
- 49 of 57 idle sightings within 3 tiles of a spawn were its type, so a spawn keeps one type.

**Mechanics.** The overhead texts and system messages on level 1, against the scenario:

| seen live | count | in the simulator |
|---|---|---|
| scavenger `*takes large swing*`, a 14-21 on its target 0.5 s later, every 7.6-8.0 s | 14 | **new**: special `large_swing` |
| a pincer crab `*emerges*` at that hit (22 of 26 swings with fewer than 2 of its own up) | 9 | **new**: the swing's `brood` |
| nest crab `*digs*`, a pincer crab 0.5 s later | 12 / 9 | `brood` (since 2026-10-24) |
| bottomfeeder `*feeds*` | 3 | `feed` |
| ruby smallshell Pierce Claw ("A ruby-sharp strike temporarily reduces your armor!") | 1 | no (AR in the status stayed 120) |
| scavenger `*scavenges*`: 14 of 15 while idle, no damage, no crab | 15 | no: an idle emote |
| `*barding break*` on a noughtilus right after a provocation | 2 | the general barding break |

- **The scavenger's melee was its large swings.** Calibrate's numbers on the pets (15-21; swing sums to 42) were
  the large swings, so the sim hit the gravebug ~38 a swing. Its regular hits are 9-14 (`melee_observed`).
- **Calibration** takes the capture too (`calibration.tags`). On level 1 the nest crab's melee goes 25 -> 12 (n 9 ->
  24), the manta's swing period 3.0 -> 3.77 s and the mermadon's 1.54 -> 2.52 s; levels 2 and 3 are unchanged.
- `test_tidal_large_swing`: the cadence, the hit 0.5 s later, the crabs and their cap.

**A runner bug the new spawns showed.** In the first batch, 2 of 8 runs died on the leave at time up. Both deaths
came at "to the moongate: waiting for the pets", the pets 9 tiles off: a noughtilus killed Logan in 18 s and he
drank nothing. The wait for the pets ignored attacks; now it fights (docs/HUNT_LOOP.md "Attacked on the way";
`test_wait_pets_attacked`).

**Runs** (8, seeds 3-10, 30 game minutes from home, `--compare -- --vet-range 5`, AR 133):

| per hour on level 1 | before | after | live 2026-10-26 (902 s, AR 120) |
|---|---|---|---|
| kills | 255 | 320 | 355 (247 without the pincer crabs) |
| damage to Logan | 362 | 695 | 1,149 |
| heal potions | 5.4 | 11.4 | 20 |
| runs where Logan died | 0 of 8 | 0 of 8 (2 before the wait fix) | none |

- One run (seed 3) ended inside: its leave at time up fought past the 180 s run.py allows. A live run has no
  `--timeout`.
- Time to kill on level 1 matches the user's play now: live medians 4.8-11.9 s a type with these pets, the sim's 3-10 s.
- **Open:**
  - Damage to Logan is still 0.6x the live rate. Live he had AR 120, the sim 133.
  - Live used 160 vet supplies an hour, the sim 50.

**The runner live on level 1 against the sim** (2026-10-26, hunt-20261026-215149-a52b and -220225-0528, 2 visits,
26.7 min on the level; the first visit still sang at the land and stood beside noughtiluses; another player,
CrioZonik, hunted the level too and ~33 monsters died in view to others). The sim: 8 runs, seeds 3-10, 4.1 h, b900996
rules, no other players (Tidal Tomb has no `others` block).

| per hour on level 1 | live | sim |
|---|---|---|
| kills (the runner's) | 241 | 333 |
| gold looted | 90.7k | 120k |
| damage to Logan | 594 | 462 |
| damage to GraveRobber | 5,758 | 5,603 |
| damage to AlaFlambe | 719 | 822 |
| heal potions | 18 | 6.9 |
| vet supplies | 70 | 47 |
| deaths | 0 | 0 |

The pets' damage matches. Time to kill per type, live (the runner's, n 3-17): 4.3-7.9 s medians (singing noughtilus
4.3, ruby smallshell 5.6, oozing noughtilus 6.0, dungeon-nest crab 7.5, mermadon 7.9), as the user's own. The other
hunter explains only part of the kills and gold gap: the sim's other players (`--others`, "Other players") take 6 %
of the kills and 5 % of the gold. The rest is open, and the sample is under half an hour.

### Levels 2 and 3 by hand (2026-10-26)

User 2026-10-26: "I just ended a good run through TT level 2 and the first area of 3. Check it and update the
simulator with anything (mobs, mechanics) we were missing." Capture 20261026_183552, 22:36:47-22:48:42: level 2 for
9.0 min by level 1's west strip, level 3's first part for 2.6 min. The facts are in docs/NOTES.md "Tidal Tomb: levels 2
and 3 by hand".

- **No new creature type.** He walked only ground the earlier visits had walked.
- **16 level 2 spawns** (75 on level 2 now; `spawn_note`), by level 1's rule over all three captures: mostly the west
  entry from the strip (x 6840-6872, y 2053-2098), where the earlier visits had seen the same types idle on the same
  tiles but the old 18-tile rule had left them out.
- **The Recovery Dolphin reaches 12 tiles** (`dolphin_r` 12, was 8): live refills at 10-12 tiles, none from 13
  (`test_tidal_dolphin`).
- **The frenzyfin's frenzy** (special `ooze` on `frenzyfin`): after '*frenzies*' three rounds of hits 0.6, 0.85 and
  1.1 s later on everyone beside it, 20-33, every 14-24 s.
- **The pincer crab's melee** stays 3-7 (`melee_observed`): with this capture calibrate's numbers for it took in the
  scavengers' large swings (3-20). The rest of the regenerated observations moved a little (drowned mariner 34 a hit
  and 1.57 s a swing, from 40 and 2.84).
- Not modelled (one each): a combustive zoa's scorch on Logan (modelled 2026-10-29, below), an ironscale grouper's '*deflects*'.

**Runs** (8 each, seeds 4-11, 30 min from home):

| | level 2, before | level 2, after | level 3, before | level 3, after |
|---|---|---|---|---|
| runs where Logan died | 1 of 8 | 4 of 8 | 4 of 8 | 8 of 8 |
| damage to Logan per hour on the level | 1,949 | 2,546 | (whole run) | (whole run) |
| kills per hour on the level | 162 | 185 | | |

Level 2's command: `--area 6815 1907 6969 2100 -- --enter-via 6718 1984 --leave-gate 6913 2071`. Level 3's:
`--area 7047 1906 7257 2223 -- --enter-via 6609 2060 --enter-via 6884 1929 --leave-gate 6897 1992 --leave-via 7161
2221`.

- **Live, by hand:** the same 9 minutes of level 2 cost Logan 262, 1,740 an hour, and no death; level 3's 2.6 min cost
  GraveRobber his life (the greater razorfin).
- **The level 3 walk in now dies on level 2**, at the strip's arrival, every run in 3-5 game minutes. Seed 8: at
  (6845, 2084), from 100 hits in 15 s to the drowned mariners' (88) and a soulcatcher's (58) shots. The user fought
  that same ground with the pets.
- **The gap is tactics, not the world** (user 2026-10-26: "I'm pretty sure the divergence is indeed tactics ... TT
  level 2 requires more careful positioning and aggro management than other areas the runner has experienced"). The
  runner walks through the arrival's shooters toward the next teleporter; the user stops and fights them there.
  Level 2 needs crawler rules before a live try (the earlier "Open" list).

### Level 2's shooters, and fighting through level 2 (2026-10-26)

User 2026-10-26: Tidal Tomb's drowned mariners, soulcatchers and zoas are "conceptually similar to the ranger attackers
and casters in Mausoleum 3": treat them the same. Also: "whereas Maus 2 is not so dangerous and we can largely run
through, in TT we'll always have to fight in 2 in order to get to 3."

- **The shy rules by AI** (`aggro.shy`). Before, the rules for monsters that shoot from their spot were keyed to seven
  Mausoleum names: the back-off before one sees us, 'All Patrol' into it, the cover, the loot tile and the crawl's seek
  skip. Now they cover any mage or ranged AI from difficulty 60 up in the wiki data, plus the shadowguard. In the sim
  the shooters are built the same: a mariner like a purger (range 10, keeps 4), a zoa like a reanimator (12, keeps 1).
  The mariner hits about 2.5 times as hard per second (25 every 1.6 s against 15 every 2.3 s), and soulcatchers walk
  in.
- **`--fight-via X Y`** (`HuntLoop.walk_in_fought`): the walk-in leg to that teleporter is fought through instead of
  walked. Each round is the hunt tick's fighting (`combat_step`, split out of `tick`). Then the pets are healed up and
  gathered (the crawl patrol's wait or `Team.rejoin`) and the walk goes on, stopping as the patrol does
  (`fought_stop`). The leg aborts after `WALK_FOUGHT_S` (20 min).

**Runs** (seeds from 4, 30 min from home; Maus 3 from seed 17):

| | Maus 3, 48 runs | level 2 crawl, 16 | level 3, 16 |
|---|---|---|---|
| before | 3 died; 145.8 kills/h, 146,949 gp/h | 7 died; 162.6 kills/h, 172,146 gp/h | 15 died; 99,631 gp/h |
| shy by AI | 2 died; 144.4, 144,247 | 3 died; 146.9, 161,040 | 14 died; 79,926 gp/h |
| shy by AI and `--fight-via 6884 1929` | | | 9 died; 158,867 gp/h |

- **Maus 3 is unchanged** within noise: gold -1.8 %, one death fewer.
- **Level 2's deaths fall from 7 runs to 3**, for 10 % fewer kills: the back-offs and the patrols cost time.
- **Level 3 needs both.** The shy rule alone doesn't help: the walk-in doesn't use it.
- **The fought leg takes 11-20 game minutes** across the strip (`fought through` at 2-4 min, level 3 reached at 13-22
  min).
- **The first version waited for lagging pets with `wait_pets`.** Its 'All Follow Me' pulled them off their fights and
  ended 3 of the 16 legs "pets not all within reach"; it had 3 deaths. With the crawl's rejoin no leg aborts, and 9
  runs die.
- **Where they die:** 5 on the fought leg, 4 later. On the leg, two at the strip's arrival (a frenzyfin and a drowned
  mariner, 105 and 66 in 15 s; seed 18 frenzyfin 147) and three by the leave gate (6891-6898, 1989-2000). The killers
  there are melee: an ocean bedrock (108 in 15 s), an ironscale grouper, a voidfin. Seed 6 (log): Logan walked to a
  grouper's corpse at 100 hits with a provoked ocean bedrock beside it and was at 13 seven seconds later. Later: two
  on the leave across level 2 (seed 8 by the bedrocks at (6888, 1968), time up; seed 13 by the gate), seed 12 on
  level 3 (a tidal sea serpent, 137), seed 15 at the strip's arrival.
- **Open (done in the next section):** the melee killers by the gate. The pets measured an ocean bedrock at 30 a hit
  every 2 s (`tidal_tomb_observed.json`), so one on Logan kills him in about 7 s. Those deaths are the runner's fight
  rules (looting beside an awake one, the off-the-tank steps), not the leg.

### Level 2's bedrocks: their spray, provocation, the fought leave (2026-10-26)

User 2026-10-26: "Implement your next steps. I stand behind the ocean bedrock so it doesn't do its spray attack on me.
In that area I'm generally able to keep the mobs provo'd onto each other." The captures behind it are in
docs/NOTES.md "The ocean bedrock's spray, and level 2's other specials".

**The simulator:**

- **`spray`** (`World._spray_step`) on `ocean bedrock`. Animation 18, then 0.71 s later a wave down its 90° frontal
  cone (`nav.in_cone`, 8 tiles, clipped by sight), one ring a 0.1 s, every 7.5-8.0 s. It aims at what it fights:
  monsters now turn to face their target on a swing (`World._face`, a 0x77 when the facing changes). Damage 29-48 on
  Logan, 31-47 on a pet. Provoked, it sprays only its provoke target. Its melee is now 20-33 every 3.4 s, about 1 s
  later after a spray. calibrate's 21-40 every 2.01 s had the spray mixed in.
- **A spin on the voidfin, razorfin and frenzyfin** (`burst`, `id` "spin", radius 2, every ~7.7 s): 21-58, 9-36 and
  9-30. [INFERENCE] Their melee numbers may already hold some spin hits: calibrate can't tell them apart.
- **Tests:** `test_tidal_bedrock_spray` (in the cone hit at every spray, beside it never, provoked only its target).

**The runner:**

- **Out of a bedrock's spray:** its cone is in the stand-off's zone (`Team.spray_cone`), and its wind-up starts the
  stand-off at once (`spray_due`). Test: `test_spray_stand_off`. Without the cone zone it fails: Logan was sprayed at
  2.6 and 10.4 s.
- **Provocation first when two monsters are in the fight** (`tamer.PROVOKE_FIRST`). "sprayers" provokes only a bedrock
  onto its neighbour first; "pairs", the default, provokes any two.
- **No loot walk to beside an awake monster** (`Team.loot_tile`).
- **The planned leave from level 3 fights its way across level 2** to the gate (`leave_by_gate` with `--fight-via`).
  Fought legs no longer count toward the hard overall timeout. Before, the time-up leave of a 30-minute run aborted
  on "overall timeout" before the gate.

**Runs** (Tidal Tomb seeds 4-27, 30 min; Maus 3 seeds 17-64 and 101-196). "Before" is the commit before these changes,
with `--fight-via` on level 3. Gold an hour is looted per hour on the level; banked is per game hour.

| | runs with a death | damage on Logan an hour | kills an hour | banked gp an hour |
|---|---|---|---|---|
| level 3, before | 12 of 24 | 2,523 | 482 | 81,609 |
| level 3, spray + loot + fought leave, "sprayers" | 12 of 24 | 2,798 | 481 | 118,717 |
| level 3, the same, "pairs" | **5 of 24** | 3,067 | 409 | **151,323** |
| level 2 crawl, before | 3 of 24 | 2,226 | 167 | 106,737 |
| level 2 crawl, "sprayers" | 5 of 24 | 2,192 | 156 | 109,371 |
| level 2 crawl, "pairs" | 4 of 24 | **1,708** | 167 | 94,951 |
| Maus 3, before (96) | 8 of 96 | 2,147 | 158 | 139,937 |
| Maus 3, "pairs" (96) | **4 of 96** | 1,939 | 156 | **147,982** |

- **Level 3's level 2 deaths.** Before, 6 of the 12 deaths came in the bedrock area (x 6877-6898, y 1985-2000):
  bedrocks for 107-141 in 15 s, ironscale groupers. With "sprayers" there were 2 such deaths, with "pairs" none. With
  "pairs" every level 3 death but one comes on level 3 itself: 3 to the giant astral zoa at the arrival, 1 to a greater
  razorfin's bleed. The one left on level 2 was at the strip's arrival from level 1 (a frenzyfin and a soulcatcher).
- **Level 3's damage an hour rose** because more runs reach level 3 and stay there longer (4.35 game hours on it
  against 2.85); its giant zoas hit hard.
- **Level 2's crawl with "pairs"** took 23 % less damage for the same kills. Banked gold was lower because more runs
  ran out of time on the walk to the gate (11 of 24 ended on "overall timeout" before banking, against 9 before).
- **Maus 3 with "pairs":** half the deaths and 6 % more banked.
- **Open:** level 3's giant astral zoa at the arrival (7158, 2195), now the main killer there.

### Level 3's west and north, Backlash, Pressure; discord or provoke first (2026-10-27)

User 2026-10-27: mine the new Tidal Tomb runs (another entrance to level 3, up to the boss room). Also: avoid the
giant astral zoa when the pet team relies on casters (its Backlash). And: is the provocation chance right, and how
does discording before provoking compare with provoking first? His hypothesis was that "the higher fail rate and
longer cooldown on provo means we could leave our pets fighting undiscorded mobs too long". The evidence is in
docs/NOTES.md "Tidal Tomb: level 3's west entrance and the boss approach", "Backlash" and "Bard rates and cooldowns
live".

**The scenario:**

- **New ground:** capture 20261027_220057 joins `calibration.tags`, and the observations were regenerated. It adds:
  - the level 2 -> 3 west entrance (6821, 1909) -> (7092, 2193) and its way back;
  - the boss approach (7104, 1944) <-> (7321, 2167), a corridor and the unentered chamber;
  - level 3's crimson gate (7107, 2055);
  - two more dolphins and the approach's underwater box;
  - the dungeon and calibration boxes widened to x 7401;
  - 35 spawns by the idle rule, plus two giant astral zoas. That brings 8 types new to the spawns (colossal
    scourgeon, drowned buccaneer and swashbuckler, giant kelpdweller, giant toxic zoa, greater frenzyfin, greater
    voidfin, tidal krait); 204 spawns in all.
- **Backlash** (`burst` with `center: "target"`, `debuff`; `World._fizzles`): the astral zoas' spell hits their
  target and whoever is within 3 of it, and puts a stack on each. A pet's cast fizzles 1 - Π(1 - v) of the time: no
  damage, the cadence unchanged. Test: `test_tidal_backlash`.
- **Pressure** (`World._pressure`; on a hit, kind "pressure", or with a burst): every stack lands 30 s after the first,
  all at once. Colossal scourgeon and sea serpent 67 a stack, giant pincer crab 35 (10 on Logan), scourgeon 32. Test:
  `test_tidal_pressure`.
- **Also:** the giant toxic zoa's Lethal Poison (41 every 5 s on a pet) and its 35-78 spells, the greater frenzyfin's
  spin and frenzy, the swashbuckler's riposte, and the colossal scourgeon's sweep and melee.
- **Not modelled:** the swashbuckler's rope jump, the buccaneer's bleed, the kelpdweller's reach, Festering Wound,
  Glowmark and the razorfin's bleed (specials note).
- **The player's name** now comes at login (`P.name`, as the live status gives it). The runner reads it for
  `--avoid-backlash`.

**The barding model** (the live fit over 8,534 uses; details in NOTES):

- **A Provocation's d** is the mean of the pair's Discordance d plus 31.5 (`bard.provoke_d`), not a per-type
  provoke fit. Before, the sim's provocation succeeded .518 of the time, against .615 live.
- **A failed provocation** no longer turns the creature on Logan (live 1 of 132).
- **A Discordance** gets no +25 chance on a provoked creature (live 34 of 47); its duration keeps the bonus.
- **No 5 s skill timer** after a "barding break" refusal.
- **`provoke_x` 4 -> 7:** a provoked pair's hits.
- **Barding breaks** at 0.5 times the rate for provoked creatures, 1.55 for pacified (`break_x`).
- **Tidal Tomb's own Discordance and Peacemaking d** from the hand play (`bard.capture_d`).
- **The runner** now starts its 5 s skill timer at the answer, not the use (live 20-31 % of its next tries were
  refused), takes no timer after a barding-break answer, and uses `CALM_SUCCESS_S` 10.5 (live 10.4-10.6).
- **Cooldowns:** live, provocation's cooldown is not longer than discord's. The skill timer is 5 s from the answer
  for every skill, success or fail. The 10.5 s calm timer after a peace or provoke success blocks only the next peace
  or provoke, never a discord.

**Runs** (Tidal Tomb seeds 4-27, 30 min; Maus 3 seeds 101-196). "Pairs" provokes any two monsters in the fight before
Discordance; "off" is Discordance first, the old order. Undiscorded is the share of monster-seconds on us or a pet
with the monster not discorded (`on_us_s`); a provoked monster fights its partner, so it isn't on us.

| | runs with a death | damage on Logan an hour | kills an hour | banked gp an hour | provocations ok | undiscorded |
|---|---|---|---|---|---|---|
| Maus 3, discord first (96) | 10 | 2,104 | 155 | 140,874 | 535 of 854 (.63) | 75 % |
| Maus 3, provoke first (96) | **7** | **1,861** | 155 | 141,511 | 798 of 1,434 (.56) | 78 % |
| level 2 crawl, discord first | 6 of 24 | 2,182 | 175 | 115,884 | 140 of 174 | 66 % |
| level 2 crawl, provoke first | **4 of 24** | **1,655** | 169 | 105,623 | 244 of 301 | 65 % |
| level 3 (west entrance), discord first | 17 of 24 | 2,373 | 601 | 85,038 | 131 of 166 | 50 % |
| level 3 (west entrance), provoke first | 17 of 24 | 2,231 | 471 | 86,260 | 257 of 340 | 58 % |

- **The hypothesis holds in part, but provoking first still wins.** With provoke first, a slightly larger share of
  the monster time on us is undiscorded (Maus 78 % against 75 %). But the provoked pairs take each other off us:
  monster-seconds on us an hour fell from 3,263 to 3,167. Logan took 12 % less damage on Maus 3 (24 % on level 2),
  with 7 deaths against 10 and the same kills and banked gold.
- **The undiscorded share is high either way** (75-78 % on Maus 3): many monsters die or leave before their turn
  comes. Order isn't the lever there; the 5 s skill timer is.
- **A provocation of an undiscorded pair** succeeds less often than one after a discord: Maus .56 with provoke first
  against .63 with discord first, where most provocations follow a discord (+25). Live (mostly discord first) it was
  .612. Tidal Tomb's monsters are easier to discord (their fitted d 24-64), so their provocations succeed more.

**Level 3's routes and Backlash** (seeds 4-27, provoke first):

| | runs with a death | damage on Logan an hour | banked gp an hour | pet deaths | Backlash stacks / pet fizzles |
|---|---|---|---|---|---|
| old route: (6884, 1929), out by level 2's gate via `--leave-via` | **8 of 24** | 2,984 | **152,445** | 17 | 483 / 363 |
| west entrance (6821, 1909), out by level 3's gate (7107, 2055) | 17 of 24 | 2,231 | 86,260 | 13 | 705 / 503 |
| west entrance, `--no-avoid-backlash` | 18 of 24 | 2,446 | 77,494 | 11 | 796 / 593 |

- **The west entrance is worse in the simulator.** Its crawl starts in the ground the user found hardest: the
  colossal scourgeons, the giant combustive zoa in the gate room and the greater frenzyfins. Live, GraveRobber died
  there twice. 10 of its 17 deaths are on level 3 (7088-7120, 2044-2147), 6 on level 2 and 1 on level 1.
- **Old route deaths:** 5 of its 8 came on level 2, at the strip's arrival from level 1 and at (6882, 2033), to
  drowned mariners and soulcatchers. 1 came on level 1, and 2 on level 3 to a tidal sea serpent and its Pressure.
  None were to the giant astral zoa, now avoided.
- **`--avoid-backlash`** cut the stacks on us by 11 % and the fizzles by 15 %, and one death fewer (18 -> 17). The
  level 2 astral zoas still add stacks, and a giant that wakes on its own is still fought.
- **Open:** level 2's strip arrival (the mariners and soulcatchers; their observations didn't change, the mariner
  still 23-43 every 1.57 s); level 3's middle room for a crawl started from the west entrance.

### Five more specials, and a runner halt they showed (2026-10-28)

User 2026-10-28: can the swashbuckler's rope, the buccaneer's bleed, Festering Wound, Glowmark and the razorfin's bleed
be modelled? Yes; the evidence is in docs/NOTES.md "Five more Tidal Tomb specials".

- **Stacked bleeds** (`World._bleed_stack`): each application its own 5 ticks 3.0 s apart, side by side, on a burst
  (`bleed` rider) or a hit (`bleed` with `stack`).
  - Razorfin: every spin hit (9 a tick on a pet, 8-10 on Logan), and 5 % of its swings.
  - Greater razorfin: a spin of its own (45-78) with 18 a tick, and 6 % of its swings. This replaces the old bleed on
    every hit, 18 every 1.27 s.
  - Buccaneer: a no-number burst on everyone beside it, 18 a tick, every 7.66 s.
- **The rope** (kind `rope`, the charge's landing without a hit): with its target 2-8 tiles off, '*adventurers rope*'
  and beside it 0.41-0.43 s later. Cooldown 20 s [INFERENCE: seen only twice, never twice by one].
- **Festering Wound and Glowmark** (`debuff` "festering" / "glowmark" on the shellpods' barrage bursts, no number):
  - Festering: heals x (1 - 0.05 a stack) for 60 s each, the gravebug's devour exempt.
  - Glowmark: the marked one's threat x (1 + 0.25 a stack) for 30 s each.
  - Both are the buffs' own values; the captures can't size either.
- **A runner halt found here.** The hunt runner's restriction guard (ANTICHEAT.md §8 rule 4) matched "razor" in "Razor-sharp
  fins cause you to bleed!" and stopped the run: 19 of 24 level 2 runs ended "server restriction message" once the
  text came. Live it would have done the same at the first razorfin spin on Logan: the runner has never hunted level 2
  live. `errand_bank.gating` now skips "Razor-sharp" (test in `test_tidal_specials5`).
- **Runs** (24 each, seeds 4-27; "before" the previous commit, which had neither the bleeds nor the halt):

  | | runs with a death | damage on Logan an hour | kills an hour | banked gp an hour |
  |---|---|---|---|---|
  | level 2 crawl, before | 5 | 1,718 | 168 | 106,039 |
  | level 2 crawl, after | 7 | 2,017 | 167 | 116,040 |
  | level 3 (old route), before | 8 | 2,456 | 418 | 154,569 |
  | level 3 (old route), after | 11 | 3,379 | 546 | 128,145 |

  On level 2 the razorfins now put 2,334 on Logan and the bleeds 1,919 over the 24 runs, against 707 before (their
  spins with no bleed). Level 2's 2,017 an hour sits between the user's live 1,740 (10-26) and 2,768 (10-27).
- **Every area hitter alike** (the same day; user: "we should treat all these 'area hitters' the same and avoid
  standing in their range"). `tamer.AREA_R` now also takes, at radius + 1, every type with a self-centred area hit of
  radius up to 5 in the scenarios (docs/HUNT_LOOP.md). Same seeds, before and after:

  | | runs with a death | damage on Logan an hour | kills an hour | banked gp an hour |
  |---|---|---|---|---|
  | level 1, before / after | 0 / 0 | 368 / 368 | 324 / 324 | 121,877 / 121,877 |
  | level 2 crawl, before / after | 7 / **5** | 2,017 / **1,644** | 167 / 166 | 116,040 / 120,084 |
  | level 3 (old route), before / after | 11 / 12 | 3,379 / **1,971** | 546 / 517 | 128,145 / 133,004 |
  | Maus 3 (96), before / after | 7 / **5** | 1,815 / 1,840 | 155 / 156 | 139,600 / **146,756** |

  - Level 1 has none of the new types: the runs are the same.
  - Level 2: the razorfins' damage on Logan fell from 2,334 to 702, and the bleeds' from 1,919 to 561 (24 runs).
  - Level 3: the tidal sea serpent's fell from 1,719 to 61. Its deaths stayed (the giant combustive zoa's 12-tile
    burst, the strip's shooters).
  - Maus 3: the corpsebride's fell from 17,138 to 15,565.

### The clearwater grouper's bubbles (2026-10-28)

User 2026-10-28, live on level 2: "Standing in the clearwater group's exploding bubbles is no good". The evidence is in
docs/NOTES.md "Tidal Tomb: the clearwater grouper's bubbles"; the runner's rule is in docs/HUNT_LOOP.md "Fire and
bubbles on the ground".

- **The `bubbles` special** (`World._bubble_tile`, `_bubble_land`, `_bubble_pop`): from 1.2-6.1 s into its fight and
  every 7.5-9.0 s after, 8 bubbles thrown 0.1 s apart. Each lands 0.06 s after its throw on a tile at distance 0-4
  from the grouper (`ring_w` 7/40/90/89/61). Each is a ground item 0xDD8F of hue 0x0B40 that pops 1.88-2.04 s
  later. The pop hits each of us within 1 not hit by a bubble in the last 2.5 s, with chance 0.74 on its tile and
  0.42 a tile off: Logan 31-45, the pets 34-49 ("true" damage). Its pops on monsters aren't modelled.
- `run.py`'s summary and `all:` line carry `bubbles`: thrown, and the hits and damage on us and on the pets.
- **Runs** (level 2, `--scenario tidal_tomb --runs 8 --compare --area 6815 1907 6969 2100 -- --enter-via 6718 1984
  --leave-gate 6913 2071`). "Before" is the same batch with the runner blind to the bubbles (`--set
  tamer.BUBBLE_HUE=-1`, the runner as it was):

  | 8 runs (seeds 1-8) | bubble hits / damage on Logan | deaths | pet deaths | kills an hour | gold looted | banked an hour |
  |---|---|---|---|---|---|---|
  | before | 27 / 744 | 2 | 4 | 141 | 609,469 | 116,389 |
  | after | **2 / 62** | 3 | 0 | 134 | 518,488 | 124,585 |

  Any change of the runner sends every seed down another path, so 8 runs can't show deaths. The same in 96 runs
  (seeds 1-96, `--json`):

  | 96 runs | bubble hits / damage on Logan | on the pets | deaths | pet deaths | kills an hour | looted an hour | banked an hour |
  |---|---|---|---|---|---|---|---|
  | before | 215 / 5,914 | 17,178 | 26 | 21 | 145 | 156,537 | 122,694 |
  | after | **17 / 490** | 16,743 | 26 | 17 | 143 | 160,621 | 103,642 |

  - Logan stepped out of the bubbles 380 times. His bubble damage fell 92 %.
  - Deaths stayed level. In the after batch's 13 deaths of seeds 1-48, each came 2.6+ min after the last step out:
    razorfin and drowned mariner deaths on the south strip.
  - Banked an hour fell while looted rose: what a death leaves on the corpse varies by when it comes [INFERENCE].
  - The pets' bubble damage hardly changes: they stand where they fight.

### The pincer crab's empty corpse (2026-10-28)

- **`gold_observed`** (scenario key, like `melee_observed`): a type's corpse gold measured live, over the kb's
  `gold_value`. The pincer crab's is `[0, 0]`: 245 of 245 corpses opened live were empty (docs/NOTES.md "Tidal Tomb: a
  pincer crab's corpse is always empty"). Before, the simulator dropped 58-74 gold in each.
- The runner no longer loots it (`loop_hunt.EMPTY_CORPSES`). A level 1 run (seed 1) had 43 pincer crab kills and
  none looted.

### Tidal Tomb: Logan in the bedrock's spray (2026-10-28)

User 2026-10-28, live on level 2: "Logan is still standing directly in ocean bedrock spray". The evidence is in
docs/NOTES.md "Tidal Tomb: Logan in the bedrock's spray"; the runner's rule in docs/HUNT_LOOP.md "Pets".

- `run.py`'s summary and `all:` line carry `spray`: the sprays, and the hits and damage on us and on the pets.
- **Tests:** `test_spray_windup_fewest_steps` (live 22:18:03: before, "stand-off to (6946, 2056): 4 step(s)" and the
  wave on Logan, 43; after, 3 steps out, no hit), `test_spray_loot_wait` (live 22:18:08: before, "to the corpse"
  walked into the cone to (6945, 2059), as live; after, kept queued), `test_spray_hold_awake` (live 22:04:46: before,
  no hold once it woke; after, the hold, and the routes round the cone).
- **Runs** (level 2, `--scenario tidal_tomb --area 6815 1907 6969 2100 -- --enter-via 6718 1984 --leave-gate 6913
  2071`, seeds 1-N, `--json`). Before is 0c5114e with only the `spray` counters:

  | runs | spray hits / damage on Logan | on the pets | sprays | deaths | pet deaths | kills an hour | looted an hour | banked an hour |
  |---|---|---|---|---|---|---|---|---|
  | 8 before | 10 / 296 | 1,306 | 45 | 4 | 0 | 142 | 153,891 | 92,158 |
  | 8 after | **5 / 151** | 2,138 | 66 | 2 | 1 | 143 | 156,480 | 135,938 |
  | 96 before | 114 / 3,163 | 17,787 | 577 | 27 | 9 | 140 | 156,623 | 119,246 |
  | 96 after | **73 / 2,047** | 21,970 | 712 | 24 | 18 | 144 | 162,141 | 110,609 |

  - Logan's spray hits fell 36 %: 2.6 -> 1.7 a game hour, 19.8 % -> 10.3 % of the waves.
  - In 48 runs before, 35 of 55 sprays on him came mid stand-off walk (the 4-5-step tiles). In a 48-run batch of the
    change before the walk waits (`spray_wait` in the walks), 20 of 30 came on the walk out at the wind-up itself, often
    3-5 tiles from the bedrock, where its ring comes 0.9-1.1 s after the wind-up.
  - Pet deaths 9 -> 18 and banked an hour -7 %: closed 2026-10-29 (below). The cause was the stand-off's tie-break,
    not the guess then (the fewest-steps tile beyond the vet supplies' reach, the walks to a hurt pet waiting out each
    wave).
- **The pet cost (2026-10-29).** The user asked to keep the gain and bring the pet cost down. Each pet death now carries
  a readout (`World.die`, `--json` `pet_deaths`, `all:` `pet_deaths`: "Running" above; test_sim
  `test_pet_death_readout`). Measured on HEAD after b485a80, 3ceb024, 40c32ba (oxygen) and bd2b445, the same level 2
  command, `--json`, 384 runs a row (seeds 1-384). Each row turns off one of fbf76ab's pieces (temporary module
  constants, removed again):

  | fbf76ab on, except | spray hits on Logan | Logan deaths | pet deaths | pet deaths / hunt h | banked an hour |
  |---|---|---|---|---|---|
  | nothing (HEAD) | 282 | 97 | 88 | 0.57 | 102,553 |
  | all of it (the baseline) | 493 | 111 | 73 | 0.49 | 103,472 |
  | ties to the lowest tile, as before | **242** | 96 | **53** | 0.34 | 109,068 |
  | `SPRAY_WARN_S=0` (no wind-up reaction at all) | 420 | 121 | 54 | 0.36 | 101,047 |
  | no `Mover.avoid` cone | 281 | 109 | 93 | 0.61 | 101,317 |
  | no hold for an awake bedrock | 317 | 105 | 85 | 0.56 | 99,274 |
  | no `spray_stop` / `spray_wait` | 299 | 115 | 94 | 0.62 | 101,462 |
  | no fewest-steps tile at a wind-up | 345 | 101 | 65 | 0.43 | 112,061 |
  | `SPRAY_AHEAD=0` | 392 | 119 | 61 | 0.42 | 108,042 |
  | ties to the highest tile | 268 | 104 | 77 | 0.50 | 100,734 |
  | ties to the walk order's last | 254 | 120 | 78 | 0.52 | 101,720 |
  | ties by a hash of the tile | 276 | 109 | 73 | 0.48 | 105,298 |
  | ties to the tile nearest the pets | 249 | 115 | 84 | 0.55 | 98,314 |

  - **No piece puts the pets in more harm.** Their damage taken was 34-36k a hunt hour in every row, the vet supplies
    150-153 uses an hour. Logan stood beyond the vet supplies' reach (5) at 54-77 % of the pet deaths. The pet had a vet
    heal in its last 15 s at 4 of HEAD's 88. The killers were the level's (voidfins, giant pincer crabs, drowned
    mariners, groupers); a bedrock's damage was in the last 15 s of 2 of the 88.
  - **Part of the cost is exposure.** A Logan death ends the run. With fewer of them HEAD hunted 155.2 h against
    150.4. Counting only up to the shorter run of each seed's pair, pet deaths were 68 against 63.
  - **The cause: the stand-off's tie-break.** fbf76ab took the tile out of `standoff_tile`'s ranking. A tie (the same
    idle eyes and steps; 1,376 of HEAD's 1,396 stand-offs in seeds 97-192 were "seen by 0 idle") then went to
    `tiles_within`'s walk order, north first, not the lowest (x, y, z). That held in every stand-off, not only a
    bedrock's: level 2's voidfins, frenzyfins, razorfins and oozing noughtiluses are area hitters too. Turning off the
    pieces that leave the stand-off's tile alone (the avoid, the hold, the stop/wait) kept pet deaths at HEAD's 85-94.
    The pieces that change the tile lowered them (fewest steps 65, `SPRAY_AHEAD` 61) but gave back much of the spray
    gain. Other tie orders landed between, at 73-84, so the tie order moves pet deaths a lot on this level, and the
    walk order's was the worst found. [INFERENCE] No mechanism shows in the logs (seeds 97-192, 96 runs a side, the
    walk order against the lowest tile): the stand-offs' count (1,396 and 1,528), their steps and the decisions after
    them look alike.
  - **Fixed:** ties go to the lowest tile again (the ranking without a wind-up; test_sim `test_standoff_ties`). The
    wind-up's fewest-steps pick keeps the walk order. With the tile last there too, 768 runs gave 143 pet deaths and
    513 spray hits, against 123 and 472.

  | runs | spray hits / damage on Logan | Logan deaths | pet deaths | runs with a pet death | kills an hour | looted an hour | banked an hour |
  |---|---|---|---|---|---|---|---|
  | seeds 1-96, without fbf76ab | 109 / 3,074 | 31 | 15 | 13 | 151 | 155,273 | 112,035 |
  | seeds 1-96, fbf76ab | 70 / 2,059 | 20 | 21 | 16 | 149 | 160,582 | 112,865 |
  | seeds 1-96, fixed | **47 / 1,334** | 21 | **15** | 14 | 152 | 160,727 | 117,370 |
  | seeds 97-192, without fbf76ab | 134 / 3,839 | 25 | 16 | 14 | 153 | 159,443 | 117,197 |
  | seeds 97-192, fbf76ab | 64 / 1,848 | 27 | 23 | 19 | 150 | 159,216 | 95,683 |
  | seeds 97-192, fixed | **66 / 1,842** | 33 | **8** | 7 | 152 | 157,267 | 109,302 |
  | seeds 1-768, without fbf76ab | 952 / 27,010 | 208 | 153 | 126 | 151 | 159,562 | 108,583 |
  | seeds 1-768, fbf76ab | 575 / 16,541 | 204 | 175 | 140 | 150 | 161,164 | 101,119 |
  | seeds 1-768, fixed | **472 / 13,480** | 202 | **123** | 104 | 152 | 160,177 | 110,349 |

  - Over 768 runs the fix has Logan's spray hits -50 % on the baseline (fbf76ab alone: -40 %), pet deaths -20 % (fbf76ab
    alone: +14 %), and banked an hour +2 % (fbf76ab alone: -7 %).
  - The noise is large. Per 96-run block, pet deaths were 8-19 fixed, 18-26 on fbf76ab and 13-25 on the baseline. The
    fixed runner had fewer than fbf76ab in 7 of the 8 blocks and as many in the eighth.

### Tidal Tomb: dead on level 1 on the way out (2026-10-28)

Live 22:53 Logan died on a time-up walk out on level 1 (docs/NOTES.md "Tidal Tomb: dead on level 1 on the way out"; the
runner's rules in docs/HUNT_LOOP.md "Out"). Two mechanics were missing or wrong here:

- **The large swing's reach** (`World._large_swing`): it lands on each of us within the special's `radius` 1 of its
  target beside it (live: everyone within 1 of the tile it faces, 306 of 314; 0 of 137 elsewhere within 3), the
  player taking `damage_player` 20-33 (Logan's live numbers; before, one of its melee hits) and a pet `damage`. Before,
  only its target was hit.
- **The nest crab's Dig** (`brood` with `surface_s`, `Mob.dig`): every dig (whatever its broodlings; the broodling is
  the one capped at `max`) takes it under at the broodling's 0.5 s (0x1D) and back on its target's tile 1.52-2.06 s
  after the dig, the blink's way, with its `on_blink` burst `dig`: each of us within 1, Logan 18-34, the gravebug
  14-22. Before, the dig only bred.
- `run.py`'s summary and `all:` line carry `large_swing` and `dig` (digs, hits and damage on us and on the pets; a burst
  with `count` counts its own).
- **Tests:** `test_tidal_large_swing` (each of us within 1 of its target hit, none farther), `test_tidal_dig`,
  `test_tidal_leave_coming` (the live leave: the walk stops at 9-10 tiles and Logan stays 8+ off until the pets hurt
  it, where the old runner walked to 1 of it; beside it at 31 the potion, the stand-off out of its reach, then the vet
  supplies, no "walking out past" area peace; before, the guard's area peace, potion and vet supplies came first).
- **Runs** (level 1, `--scenario tidal_tomb`, seeds 1-N, both on fbf76ab with the new mechanics; before is the runner
  without the change):

  | runs | deaths (/h) | damage on Logan /h | large swing on Logan | Dig on Logan | kills /h | looted /h | banked /h | area peaces |
  |---|---|---|---|---|---|---|---|---|
  | 8 before | 0 (0.00) | 593 | 8 / 161 | 50 / 972 | 334.9 | 119,074 | 119,074 | 55 |
  | 8 after | 0 (0.00) | **361** | 3 / 61 | 39 / 789 | 330.4 | 121,673 | 121,673 | 0 |
  | 48 before | 1 (0.04) | 540 | 44 / 893 | 252 / 4,843 | 334.5 | 120,409 | 116,946 | 274 |
  | 48 after | 1 (0.04) | **449** | 38 / 793 | 217 / 4,245 | 340.1 | 121,120 | 114,914 | 12 |

  - Damage on Logan fell 17 % (48 runs) to 39 % (8). Each batch's one death (seed 21 before, 33 after) had a nest
    crab's 75-84 in its last 15 s: its Dig onto Logan, which no stand-off steps out of (it comes up on its target).
  - The area peaces all but went: kept out of the two monsters' reach Logan is rarely in a jam [INFERENCE].
  - Banked an hour -2 % with one death each: within a batch's spread.

### Oxygen: the refill legs (2026-10-28)

User 2026-10-28: the runner should "either go back to level 1 for a breath or fight to the dolphins on level 3", and
"just fight normally to the easiest oxygen refill to get to". The runner's rule is in docs/HUNT_LOOP.md "Oxygen", the
decision in docs/PLAN.md "Oxygen".

**The world:**

- **The 'Oxygen' gump** (`World._oxygen_gump`, scenario `oxygen.gump`): every 6 s under water, the old one closed
  first (`P.close_gump`, 0xBF sub 4), its bars fitted on the store's gumps (docs/NOTES.md "Oxygen, measured"): the
  second bar's k-th step at (k - 1) x 30.1 + 10 s, the first bar's from the deprivation on.
- **The deprivation's lines**: the stage's `warn` 6 s before its first hit, its `text` with each hit on us, as live.
- `run.py`'s summary `oxygen` adds `dolphin_refills` and `legs` (the runner's `oxygen` job events); `all:` adds
  `oxygen`: hours under water, the deprivation's damage, runs deprived, legs by refill and outcome, the median leg,
  runs dead during a leg.
- Tests: `test_oxygen_hop` (the clock against the gump; a hop with a `skip` is no refill; without it, the leg up the
  west strip and back down with the pets, no deprivation), `test_oxygen_dolphin`.

**Runs** (seeds 4-51, 30 min, 48 a side, every side on the same tree; "on" is the rule as first built, the west
strip's hop taken; net: banked an hour with 30 game minutes added for each death):

| | runs with a death | deaths in a leg | Logan's deprivation damage | the pets' | runs deprived | banked an hour | net |
|---|---|---|---|---|---|---|---|
| level 2, off (`--no-oxygen`) | 12 | - | 6,637 | 83,029 | 40 | 115,686 | 91,969 |
| level 2, on (west strip) | 19 | 10 | 7,169 | 82,958 | 35 | 127,232 | 88,800 |
| level 3, off | 28 | - | 4,452 | 57,207 | 26 | 113,975 | 65,005 |
| level 3, on (dolphins) | 25 | 0 | **2,435** | **29,657** | 25 | 128,618 | 76,230 |

- **Level 3: the dolphins pay.** 41 of 42 legs refilled, a median 11 s: the crawl stays near the arrival's dolphin.
  The deprivation that's left comes on the fought walk across level 2 (level 3 reached at 650-950 s under), which has
  no refill leg; the first leg on arrival is 2 steps.
- **Level 2: the west strip doesn't.** The level 2 crawl hunts from the arrival in the east; the strip is ~160 route
  steps off, and its arrival (x 6840-6855, y 2073-2098) is the mariners' and soulcatchers' ground. The legs took a
  median 6 min, 26 of 58 stopped short (19 at the run's end, 7 on a leave rule), 10 died, and of the runs that died 8
  died at the strip against none without the rule. The deprivation came anyway. So the scenario's hop carries a
  `skip`.
- **Tried and dropped:** legs from 0 s under (`OXY_MIN_S` 0; a tether to the strip): more deprivation damage, not
  less. Without a reach cap (legs of any length): the same picture. The step pace `OXY_STEP_S` 3.0 is the fought
  legs' 75th percentile (119 refilled legs: median 2.2 s a step).
- **Level 2's arrival stairs** (2026-10-29: the user walked them, up and down, docs/NOTES.md "Oxygen, measured"; the
  scenario's hop and its two neighbour columns each way). Seeds 4-51, 48 a side, one tree:

  | level 2 | runs with a death | deaths in a leg | Logan's deprivation damage | the pets' | runs deprived | banked an hour | net |
  |---|---|---|---|---|---|---|---|
  | off (`--no-oxygen`) | 14 | - | 5,056 | 63,430 | 36 | 128,499 | 96,276 |
  | on (the stairs) | **11** | 0 | **520** | **6,374** | **4** | 131,820 | 104,235 |

  79 of 84 legs refilled, a median 115 s (the crawl works the arrival's side); 5 stopped short (4 at the run's end, 1
  on a leave). Damage on Logan an hour 1,389 -> 962, potions 621 -> 529. No run died at the strip.
  Before the walk, an experiment with the stairs on an earlier tree (when the way up was the scenario's guess) had
  runs deprived 40 -> 18 and runs with a death 10 -> 13.

### Tidal Tomb: the combustive zoa's scorch (2026-10-29)

Live 12:36:55 Logan died on level 2, 3 from his pets, 8 from a combustive zoa out of its sight (docs/NOTES.md "Tidal
Tomb: level 2 death 2026-10-29 12:36"; the runner's rule in docs/HUNT_LOOP.md "A hit centred on its target").

- **The world:** the combustive zoa's `scorch`, a `burst` with `center` "target" (as the astral zoas' spell): reach 12,
  radius 3, every 7.4 s, the first 1.1-8.5 s in, pets 40-70, Logan 30-48. The giant combustive zoa's burst was a ring
  of 12 round it; it is now the same shape (every 5.6 s, Logan 32-50, its pets' numbers kept). The scorch's rising
  susceptibility and the zoa's lightning on up to 3 of us are not modelled (the specials note).
- **Tests:** `test_tidal_scorch` (the scorch on its target 10 off and on Logan 3 from it, out of the zoa's sight; none
  at 4), `test_scorch_stand_off` (the live layout: before, 5 of 5 scorches on Logan, 2-3 from the pets; after, at most
  2, on the bard step's walks to see the zoa and back, and he ends 4+ off), `test_potion_after_vet` (500119: clicked
  again and drunk; on its only try not counted), `test_patrol_refused_hold` (20 refusals: 20 lines and no time before,
  one line and 0.4 s holds after), `test_area_hitters` (`TARGET_AREA`).
- **Runs** (level 2, `--scenario tidal_tomb --area 6815 1907 6969 2100 --team phoenix_incubus --json -- --enter-via
  6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`, the live run's flags, seeds 1-144, the scorch
  modelled on every side; before is HEAD b87b1d7's runner, "no TARGET_AREA" is the new runner with
  `--set tamer.TARGET_AREA={}`: the potion, the patrol hold and the movers clear of area zones only):

  | 144 runs | runs with a death | pet deaths | damage on Logan / hunt h | combustive zoa on Logan | astral zoa | drowned mariner | potions | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|
  | before | 39 | 173 | 1,565 | 2,921 | 7,184 | 15,631 | 1,563 | 171 | 123,362 |
  | no `TARGET_AREA` | 39 | 186 | 1,643 | 3,343 | 9,457 | 14,949 | 1,665 | 168 | 119,948 |
  | after | **38** | 176 | **1,511** | **2,003** | **3,822** | 15,331 | 1,549 | 172 | 117,058 |

  - The zoas' damage on Logan fell: the combustive zoa's -31 % (its ranged spell is in the number too), the astral
    zoas' -47 %. Deaths whose last 15 s held a combustive zoa: 2 before, 1 after (4 without `TARGET_AREA`).
  - Runs with a death didn't move (39 -> 38): level 2's killers stay the mariners and soulcatchers (15k on Logan a side),
    whose shots no stand-off changes. Pet deaths and banked an hour moved within the batches' noise: the first 48 seeds
    alone gave pet deaths 40 -> 71, the other 96 133 -> 105 (docs above: 8-19 a 96-run block).

  The live death needed the scorch twice and the lightning twice in 8 s with the potion refused; the simulator has the
  scorch and the potion's 500119, not the lightning.

### Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the shooters' hits (2026-10-29)

After 1ffae37, 38 of level 2's 144 runs still ended in a death, mostly to drowned mariners and soulcatchers. The
measurements (docs/NOTES.md "Tidal Tomb: the zoas' lightning, the scorch's susceptibility, the shooters' hits") showed
the model off on all four, so the model came first and "before" was re-run on it.

- **The world:** each zoa type's `lightning` burst (centre "target", reach 12, radius 4; every 87 s the combustive zoa,
  40 its giant, 22 the astral and toxic zoas, 29 their giants; the giant astral zoa's old `volley` replaced); the
  scorch's `susceptible` debuff (`debuff.kind`, `per_stack` 0.08, `duration_s` 17, `from` the two combustive zoas: each
  new stack refreshes the others; `World.hurt` multiplies what those types do to the victim); the shooters'
  `ranged_observed`: `every_s` (mariner 4.0, soulcatcher 5.7), `area_r` 1 (everyone within 1 of the victim, the old
  `fight0038` field), `hit_chance` (0.55, 0.91: a miss lands on nobody), `damage_player` (Logan's own numbers, not
  `damage_to_player_x` 1.6 a pet's; `World._shot_damage`) and `at_player_p` (0.05, 0.03: the share of shots at a pet
  sent at Logan, over the global `SHOT_AT_PLAYER_P` 0.2), the soulcatcher's 1.5-2.7 s cast and no projectile.
- **Logan's death readout** (`World.die`, `--json` `death_causes`): beside `last_15s` and `from_hits`, `hits` (each hit
  and heal in his last 15 s: seconds before the death, source, kind, damage or heal < 0, his hits after, his distance
  to the hitter), `healed_15s`, `fighting` (each monster on our side within 14: type, distance, on him, in sight),
  `pets`, `doing_15s` and his last 12 `intents`. The death breakdowns below come from it.
- **Tests:** `test_zoa_lightning` (on both pets and Logan 3-4 from them, 8 from the zoa out of its sight; the pets
  only at 5; 78-96 s apart), `test_scorch_susceptible` (4 scorches, 4 stacks, the zoa's hits x1.32 and a mariner's x1;
  18 s later x1), `test_shooter_hits` (the mariner's casts 4 s apart and ~55 % landing, the soulcatcher's ~5.7 s and
  ~91 %, each on both pets and Logan 1 from them, Logan 2 off never), `test_shooter_stand_off` (Logan 1 from the pets
  under a mariner: after 0.0 s within 1 of them in 30 s, before 12.2 s on the cover's tile), `test_loose_on_us` (a
  razorfin beside us while the pets fight an astral zoa: before the zoa kept and no "All Kill", after the fin the
  target and the pets sent at once), `test_tidal_level3_bursts` (the giant astral zoa's `lightning` on the tank alone,
  Logan and the pets 6 off spared), `test_area_hitters` (`TARGET_AREA` with the shooters and without the lightning).
- **Deaths before, on the old model** (HEAD 1ffae37, seeds 1-144, the live flags `--team phoenix_incubus -- --enter-via
  6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`): 42 runs with a death; killers the drowned
  mariner 15, razorfin 10, soulcatcher 6, astral zoa 3, scourgeon, frenzyfin, bleed 2 each. 34 went from 50+ hits to 0
  within 5 s (16 took 100+ in those 5 s), 30 spent 3+ s under the leave line (0.5) first, the last intent "leave:
  walking to the moongate" 12 times; a potion in all 42 last 15 s, the vet supplies on Logan in 25. The mariners' 141-195
  in 15 s came at 4-11 tiles: one target every 1.57 s at 38-42, a fifth of the shots at a pet sent at him.
- **Deaths before, on the new model** (HEAD's runner, `TARGET_AREA` pinned to HEAD's: the runner reads its zones from
  the scenarios): 24. Killers razorfin 6, ocean bedrock, astral zoa, combustive zoa, voidfin 3 each, scourgeon,
  frenzyfin 2, soulcatcher, biolumen shellpod 1. Patterns: a fin (razorfin, frenzyfin, voidfin) on Logan 11 (7 of them
  alone on him, the pets at full hits 5-10 off fighting a zoa, the target kept because it fought the pets); melee in a
  crowd beside the pets 6 (the bedrocks, a scourgeon, the pets at 20-50 %); zoas 6 (crowd fights, one a loot, one the
  walk out); shooters 1. 20 of 24 went from 50+ to 0 within 5 s; 11 spent 3+ s under the leave line.
- **Rules, level 2 ablation** (432 runs, seeds 1-432, new model; "shooter zones" `TARGET_AREA` from the shooters'
  `area_r`, "loose target" `LOOSE_R` 1 and `KILL_AFTER_BUSY_S` 0):

  | 432 runs | runs with a death | pet deaths | damage on Logan / h | mariner | soulcatcher | zoas | fins | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|
  | neither (HEAD's runner) | 85 | 738 | 1,512 | 82 | 50 | 223 | 259 | 162 | 124,780 |
  | shooter zones | 101 | 732 | 1,584 | 78 | 44 | 244 | 292 | 165 | 122,640 |
  | loose target | 93 | 669 | 1,321 | 86 | 53 | 277 | 208 | 160 | 123,319 |
  | both | **69** | 760 | **1,328** | 74 | 39 | 288 | 195 | 159 | 120,614 |

  A lightning zone (keep 5 off the pets of every awake zoa, 144 runs): runs with a death 24 -> 33, pet deaths 223 ->
  271: not built (`TARGET_AREA_EVERY_S`). Alone neither rule helped; both are kept as a pair (each one's removal from
  the pair cost 24 and 32 runs with a death of 432). Earlier 144-run batches (the loose target without its at-once
  "All Kill") gave 24 / 28 / 20 / 27: a 144-run batch's spread is ~5.
- **Before/after** (seeds 1-144, the live flags):

  | 144 runs | runs with a death | pet deaths | damage on Logan / h | mariner | soulcatcher | zoas | fins | oxygen | potions | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | HEAD, old model | 42 | 207 | 1,679 | 276 | 196 | 156 | 243 | | 1,561 | 169 | 109,677 |
  | HEAD, new model (before) | 24 | 223 | 1,445 | 86 | 64 | 200 | 229 | 357 | 1,471 | 163 | 133,043 |
  | after | **15** | 235 | **1,336** | 80 | 38 | 268 | 190 | 444 | 1,285 | 162 | 117,651 |

  After: killers razorfin 5, voidfin 3, combustive zoa 3, frenzyfin 2, ironscale grouper and giant pincer crab 1; 14 of
  15 from 50+ to 0 within 5 s. Banked an hour fell 12 % here and 3 % in the 432-run batch: the pets sent at a fin on
  Logan leave a zoa alone longer (zoa damage on him +34 % here, +29 % in the 432).
- **Level 1** (`--scenario tidal_tomb --team phoenix_incubus`, seeds 1-48, `-- --vet-range 5 --crawl-learn-s 180`;
  no zoa or shooter there, so only the loose target acts; HEAD on the old and the new model alike): runs with a death 0
  -> 1, pet deaths 1 -> 0, damage on Logan an hour 391 -> 440, kills an hour 343 -> 343, banked an hour 111,494 ->
  114,610. One death in 48 is the earlier batches' rate (fbf76ab: 1 in 48); the +13 % damage is within a 48-run batch's
  spread [INFERENCE: not checked with more runs].
- **Not modelled:** a fin's choice of Logan live (6 numbers on him with a fin beside him in all nine captures, against
  11 of 24 simulated deaths): if live fins pick him less, the loose-target rule matters less there.

### Tidal Tomb: the oxygen leg's back-off loop (2026-10-29)

Live 18:13:23-18:14:28 the oxygen leg to level 2's stairs and the back-off from an idle soulcatcher's first sight undid
each other 18 times, its 'All Patrol' refused (docs/NOTES.md "Tidal Tomb: the oxygen leg's back-off loop"; the rule in
docs/HUNT_LOOP.md "Pets", a leg that must arrive).

- **The world:** 'All Patrol' is answered by the ground point (`World._ground_point`, the songs' rule: graphic 0 is
  the land at its own height, a named static its top). Before, the stand point: the 14 live refusals on level 2 (every
  one on a floor over the land at -128) would all have gone out. HEAD's runner on level 2, seeds 1-144: 884 patrols
  out and 242 refused before, 109 and 1,251 now.
- **Test:** `test_oxygen_leg_past_shooter`: the simulator's answer for two live clicks ((6942, 2026) from (6951, 2037)
  refused, 18:13:25; (6947, 2019) from (6956, 2030) taken, 2026-10-28 22:16:52), then the live layout: Logan at (6951,
  2037) at 470 s under water, the pets beside him, the soulcatcher at (6942, 2023), the stairs' leg. Each walk's start
  takes 0.4 s of game time, as live (0.35-0.74 s from the intent to the first step): the runner's planning costs no
  simulated time, and without it the rounds came under `BACK_OFF_S` and crept through. Before: 120 back-offs, 5 patrols
  refused, past 762 s under water and never at the stairs. After: 3 back-offs, then on past it; the pets killed it, up
  the stairs at 508 s, refilled.
- **Runs** (level 2, `--scenario tidal_tomb --area 6815 1907 6969 2100 --team phoenix_incubus --json -- --enter-via
  6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`, seeds 1-144; "before" is the new runner with
  `--set tamer.BACK_OFF_REPEAT=1000000000`, HEAD's behaviour; "everywhere" the breaker on the hunt level too):

  | 144 runs | runs with a death | pet deaths | damage on Logan / h | Logan's deprivation | the pets' | runs deprived | legs refilled / failed / short | median leg | back-offs in legs (most in one) | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|---|---|
  | HEAD, old patrol answer | 15 | 235 | 1,202 | 29,222 | 224,359 | 67 | 237 / 4 / 31 | 178 s | 6,743 (317) | 146 | 117,651 |
  | before | 21 | 229 | 1,071 | 30,873 | 246,260 | 87 | 219 / 3 / 31 | 174 s | 10,984 (467) | 144 | 116,897 |
  | after | **18** | 255 | **966** | **21,112** | **153,940** | **46** | **279 / 0 / 19** | **147 s** | **1,360 (13)** | 153 | **128,943** |
  | everywhere | 25 | 279 | 1,241 | 31,440 | 241,158 | 65 | 244 / 3 / 21 | 156 s | 1,210 (13) | 159 | 115,953 |

  - The loop was in HEAD's runs too (317 back-offs in one leg); the refused patrols made it 1.6x as common. Legs
    ending past 732 s under water: 55 of 253 before (median 454 s long), 8 of 298 after (204 s). Of the 46 runs still
    deprived after, 8 had no leg at all (7,373 of Logan's 21,112) [INFERENCE: the crawl past the legs' reach].
  - 239 times a leg went on past a shy monster; no run died in a leg on any side. Pet deaths 229 -> 255 is within a
    batch's spread (above: 40 -> 71 in one 48-run block).
  - On the hunt level the crawl repeats back-offs too (79 runs of 10+ from one monster with no kill before, the most
    121), but going on past there cost deaths and pet deaths: not built.
  - Tried with it, the patrol's spot by the point the answer checks (`patrol_spot` to the tile's land): patrols out
    107 -> 286, refused 1,172 -> 0, runs with a death 17, pet deaths 244, damage on Logan an hour 1,086, his
    deprivation 24,283, banked an hour 117,204; level 3 (48) 30 runs with a death. Not built (docs/PLAN.md).
- **Level 3** (`--area 7047 1906 7257 2223 -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929
  --leave-gate 6897 1992 --leave-via 7161 2221 --vet-range 5 --crawl-learn-s 180`, seeds 1-48: the fought walk across
  level 2 takes the rule): runs with a death 29 -> 29, pet deaths 184 -> 199, Logan's deprivation 3,734 -> 2,325, the
  pets' 26,719 -> 18,788, banked an hour 116,864 -> 108,869 (29 of 48 runs with a death on both sides); 45 times on
  past a shy monster, all on the fought walks.

### Tidal Tomb: the nook's awake soulcatcher (2026-11-22)

Live 20:07-20:17 a soulcatcher on the stairs south of level 2's arrival nook stayed in war mode with Logan 14 off and
out of its sight. The crawl waited out of its shot with no end, and the drowned mariner's corpse in its shot held
`ctl stop --after-trip` (docs/NOTES.md "Tidal Tomb level 2: stuck in the arrival nook by an awake soulcatcher").

- **The world doesn't hold there by itself.** A monster drops its target 8 s out of sight (`LOST_S` [INFERENCE]), and
  a ranged one steps after a target it can't see. Without changes the soulcatcher came on and the pets killed it in
  17 s. The tests set the live layout up instead:
  - Logan at (6942, 2007, -45) with the pets beside him.
  - The soulcatcher at (6944, 2022, -110), awake on a pet.
  - A `hold` special on it (it never steps after its target).
  - `LOST_S` lifted.
- **`test_shot_wait_nook`**: before (`crawl.SHOT_WAIT_S` 1e9), 180 s of "waiting out of it" in the nook, the
  soulcatcher alive. After, on past it at 60 s; the pets killed it 12 s later and the crawl went on, Logan 100/100.
- **`test_loot_held_left`**: the mariner's corpse in its shot, a wind-down requested, the crawl's cap off. Before
  (`loop_hunt.LOOT_HELD_MAX_S` 1e9), the run left only at the simulator's `--timeout` (454 s). The live run has none,
  so it never would have. After, the corpse was left at 121 s, "LEAVING by the moongate: done", home.
- **Runs** (`--scenario tidal_tomb --level 2 --runs 24 --compare`; before with `--set crawl.SHOT_WAIT_S=1e9 --set
  loop_hunt.LOOT_HELD_MAX_S=1e9`): the same on both sides. Each side had 188.2 kills an hour, 156,054 banked an
  hour and no death. Neither cap fired: in the batches the shooters calm in 8 s. To show the cap in batches, the
  world would need the live hold (a shy monster keeping a target it can't see within ~16), which is not modelled.

### Tidal Tomb: a far refill, and level 2's north strip to level 3's dolphin (2026-11-12)

Live hunt-20261112-102724-f592 the crawl hunted level 2's NW corner ~170 route steps from the stairs and no oxygen leg
went out (a refill beyond 104 steps was out of reach); the user: Logan "could have just gotten oxygen" at the strip down
to level 3's dolphin (docs/NOTES.md "Tidal Tomb level 2: deprived in the NW corner"). The fix: no reach cap, and the
strip (6884, 1929) a refill (`oxygen.hops` with a `dolphin`). Level 2, 96 runs a side, seed 1, `--minutes 60 --others
--prior <the main store> --json -- --vet-range 5 --crawl-learn-s 180`, the default team; before = 428a1ea:

| | before | after |
|---|---|---|
| runs deprived | 78 | 30 |
| deprivation damage on Logan | 126,766 | 4,741 |
| ...on the pets | 1,517,184 | 54,229 |
| runs with a death | 12 | 10 |
| pet deaths | 20 | 3 |
| banked an hour | 160,948 | 179,036 |
| legs (stairs / strip) | 312 / 0 | 287 / 239 |
| refilled legs ending past 732 s | 42 | 32 |

No death on level 3. Tests: `test_oxygen_far` (the strip's leg from (6836, 1915), refilled, back up with the pets; the
stairs' leg due at ~334 s without the strip).

### The shy monsters' wake, and the step-in (2026-10-29)

The measurement (docs/NOTES.md "Shooters' and casters' first target"), then the user's tactic as a runner rule.

- **The world** (8cfcb41): `defaults.wake_s` 1.6-2.6 s uniform with `wake_tail` 0.15 at 2.6-4.4 (Tidal Tomb 1.9-2.55);
  an idle monster with one of us in range thinks every tick, so the onset and the flip are to the tick. A shy monster
  (`aggro.shy`) then takes the nearest of us in its sight within 14, Euclidean (`World._nearest_pick`): under a tile
  apart Logan 2 in 3 when he is the slightly nearer (`TIE_LOGAN_P`), 1 in 2 when a pet is (`TIE_PET_P`); no Tank draw.
  On one of us it turns to another a tile or more nearer in its sight (`_retarget_near`: Logan to a pet 0.4 a think,
  pet to pet 0.08, pet to Logan 0.01) instead of the threat switch and `RETARGET_P`; the others keep those. The shadow
  minion and the calamity wake at 10 (the runner reads it too). `run.py --json` carries `wakes`; `wake_scan.py --sim`
  prints the live tables for a batch. Test `test_shy_wake`.
- **Fit** (the new baselines below; live in brackets): sight to flip p5/p10/p25/p50/p75/p90 Mausoleum 1.7/1.8/1.9/2.2/
  2.5/3.1 s (held 1.66/1.73/1.90/2.12/2.47/3.19), Tidal Tomb 2.0/2.0/2.1/2.3/2.5/3.0 (1.97/1.99/2.12/2.34/2.59/3.35),
  none under 1.6 (12 of 502). Taken at the flip, Logan / a pet: a pet 1+ nearer 8 / 484 and 3 / 150 (2 / 47); a pet
  under a tile nearer 150 / 121 and 121 / 96 (17 / 18); Logan under a tile nearer 204 / 109 and 139 / 57 (71 / 35); Logan
  1+ nearer, by the first act, 88 / 17 and 55 / 14 (39 / 11). Retargets of those first on Logan to a pet 64 % and 63 %
  (58 %); the switch a median 6.1 s after the first act (3.9: the shooters' 4-5.7 s cadence bounds it). Off: Logan was
  the first target of 25 % (Tidal Tomb) and 38 % (Mausoleum) of the wakes, live 14 % (n 36) and 52 %.
- **Baselines, HEAD's runner, old model -> new model** (level 2 144 runs, seeds 1-144, phoenix_incubus, the live flags;
  level 1 48; Maus 3 96, seed 17, careers 14, `--others --eerie --prior`): level 2 runs with a death 18 -> 21, pet
  deaths 255 -> 326, damage on Logan an hour 966 -> 1,191 (oxygen 290 -> 392, astral zoa 103 -> 133, mariner 89 -> 107),
  kills an hour 153 -> 153, banked 128,943 -> 120,065; level 1 1 -> 1 death, 438 -> 433, banked 114,610 -> 109,493; Maus 3
  3 -> 1 deaths, 1 -> 0 pet deaths, damage on Logan 1,278 -> 1,408 an hour (his share of our side's damage 0.130 ->
  0.136: kept), kills 121 -> 124, banked 131,301 -> 131,989.
- **The step-in** (a698a73, docs/HUNT_LOOP.md "Aggro"). The runner's own planning: the step-in's decision (view,
  search, plan) 17 ms median, 30 ms p90, 133 ms at most on the real clock (27 plans, 6 runs); a walk_to's first step
  1-15 ms. The live 0.35-0.74 s from intent to step is the link and the human waits, so the walk back goes out as steps
  planned before the onset, and `STEP_IN_MARGIN_S` 0.75 stays as the user set it.
- **Before/after** (the new model; before = `--set tamer.STEP_IN=False`, the same numbers as HEAD's baseline):

  | | runs with a death | pet deaths | damage on Logan / h | top sources / h | back-offs (s walking) | patrols out / refused | step-ins (on a pet / on Logan / no act) | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|
  | level 2 before | 21 | 326 | 1,191 | oxygen 392, astral zoa 133, mariner 107 | 5,872 (6,477) | 87 / 1,109 | - | 153.2 | 120,065 |
  | level 2 after | **19** | **264** | **1,100** | oxygen 356, mariner 107, astral zoa 98 | 5,396 (6,010) | 90 / 1,055 | 416 (191 / 121 / 85) | 154.0 | 121,306 |
  | Maus 3 before | 1 | 0 | 1,408 | corpsebride 281, apparition 131, disease 100 | 2,106 (2,373) | 1,011 / 18 | - | 124.3 | 131,989 |
  | Maus 3 after | 1 | 0 | **1,266** | corpsebride 222, apparition 126, disease 108 | 1,485 (1,649) | 885 / 14 | 239 (160 / 11 / 43) | 123.1 | 133,551 |
  | level 1 before / after | 1 / 1 | 0 / 0 | 433 / 433 | crabs | 0 | 0 | 0 (no shy monster there) | 348 | 109,493 |

  "On Logan" counts any hit on him during the hold (an area hit on the pet beside him too).
- **Ablation, level 2** (144 runs each): margin 0.35 s: runs with a death 16, pet deaths 289, damage 1,183 (oxygen 457),
  banked 111,190, 580 step-ins; margin 0: 18, 277, 1,270 (oxygen 515), 116,294, 799; near-tie gap 0.5 instead of 1.0:
  17, 280, 1,130, 124,577, step-ins on Logan 216 of 600; no back-off as the fallback: 31, 321, 1,452, banked 140,941.
  Kept: margin 0.75, gap 1.0, the back-off as the fallback; the step-in only where a step-back tile is
  (`aggro.FIRST_GAP` None: the walks' stops and stand scores keep the Chebyshev first-sight rule). A 144-run batch's
  spread is ~5 runs with a death.
- **Tests:** `test_step_in` (12 tiles from level 2's soulcatcher, its patrol refused: up into its sight and back, it
  takes AlaFlambe, Logan 100/100; with `STEP_IN` False it stays idle), `test_step_in_fallback` (at its range's edge with
  the pets behind: "no step-back tile", the back-off), `test_oxygen_leg_past_shooter` (the live 18:13 layout: a
  step-in, the soulcatcher on a pet, up at 508 s). `test_walk_in_fought` failed on the new model at margin 0.75 (it
  passed at 0.35): after 3 back-offs the leg went on past the mariner at 1 tile and the near tie took Logan; the pass
  below.
- **The pass** (a fought leg's way by an idle shy monster after 3 back-offs, `tamer.Team.pass_by`, `pass_plan`,
  `PASS`; docs/HUNT_LOOP.md "Pets"). The cause, traced on `test_walk_in_fought`'s layout: the mariner at (6852, 2072)
  stands in a corridor 4-6 wide, the way north to level 3 goes 1-3 tiles from it with no way round its sight; going
  on past it the pets trailed 2 tiles behind Logan, its clock started at (6853, 2082), and 2.0 s later it woke with
  Logan at (6853, 2072) 1.0 off and both pets at (6853, 2073) 1.41, a near tie (`TIE_LOGAN_P`); at its range's edge
  no step-back tile was in reach because the trailing pets were outside its range. The pass plans one walk of up to
  12 steps with the pets followed (the onset may be a pet's, its clock stops when nobody is in its range and sight,
  Logan's exposure after each onset within the step-in's budget), walks the steps before the onset, lets the pets
  close up, plans again, then the rest. That layout, seeds 1-12: before 5 of 12 with its aggro only on the pets, after
  12 of 12. 8 steps found no walk from its back-off tiles; 12 plan in ~0.02 s. Of 60 passes on level 2 (seeds 1-144)
  31 ended on a pet's hit, 11 on a hit on Logan (the mariner's hit reaches 1 round the pet beside him), 18 with no act
  in 10 s; 80 times no walk was found, on past it as before. A pass took 3-14 s from its first step to the hold's end.
  Before = `--set tamer.PASS=False` (= the step-in's "after", main at 6cae4b5); level 2 as above, 144 runs a side:

  | level 2 | runs with a death | pet deaths | damage on Logan / h | top sources / h | Logan's deprivation (runs deprived) | legs ending past 732 s | on past / passes | a mariner's or soulcatcher's wake on Logan within 2.5 tiles | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|---|
  | seeds 1-144 before | 19 | 264 | 1,100 | oxygen 356, mariner 107, astral zoa 98 | 26,402 (56) | 6 of 283 | 143 / - | 53 | 154.0 | 121,306 |
  | seeds 1-144 after | 22 | 275 | 1,082 | oxygen 320, mariner 117, astral zoa 106 | 23,455 (50) | 10 of 287 | 80 / 60 | 42 | 154.4 | 125,176 |
  | 145-288 before | 19 | 270 | 1,194 | oxygen 447, astral zoa 130, combustive zoa 96 | 33,004 (65) | 10 of 268 | 131 / - | 46 | 156.6 | 121,410 |
  | 145-288 after | 26 | 237 | 1,099 | oxygen 390, astral zoa 112, mariner 95 | 28,751 (53) | 6 of 285 | 93 / 43 | 36 | 157.0 | 108,690 |
  | 289-432 before | 18 | 262 | 1,082 | oxygen 365, mariner 108, astral zoa 103 | 27,060 (60) | 16 of 282 | 150 / - | 53 | 155.2 | 120,763 |
  | 289-432 after | 23 | 234 | 1,081 | oxygen 348, astral zoa 110, mariner 102 | 25,927 (59) | 11 of 284 | 95 / 56 | 40 | 155.6 | 117,502 |
  | 1-144 `--fresh` before | 13 | 155 | 596 | mariner 121, astral zoa 79, voidfin 45 | 2,934 (13) | 0 of 291 | 117 / - | 68 | 158.1 | 139,948 |
  | 1-144 `--fresh` after | 13 | 142 | 565 | mariner 115, astral zoa 78, voidfin 42 | 2,541 (13) | 1 of 295 | 78 / 33 | 53 | 157.7 | 141,702 |

  - Runs with a death rose in all three career blocks (56 -> 71 of 432; a block's spread is ~5) while pet deaths fell
    (796 -> 746), damage on Logan fell 3 % and his deprivation 10 %. With `--fresh` (no memory carried between runs)
    every run that differs had a leg go on past a shy monster before: 63 runs, 3 deaths on both sides. So the pass
    itself kills no more; the career blocks' rise came with runs that differ through the store a career keeps (the
    crawl's learning) [INFERENCE: the kills at the legs' shy monsters move the crawl; not traced], most of them with no
    pass in the run itself (no-pass runs 40 -> 53 deaths, runs with a pass 16 -> 18).
  - Level 3 (48 runs a side, its fought walk across level 2 takes the pass): seeds 1-48 runs with a death 30 -> 29,
    pet deaths 171 -> 181, damage on Logan an hour 367 -> 416 (giant combustive zoa 91 -> 143), his deprivation 2,534 ->
    2,847, legs ending past 732 s 15 of 44 -> 22 of 46, on past / passes 38 / - -> 16 / 19, kills an hour 162.8 ->
    159.4, banked 103,566 -> 104,678; seeds 49-96 runs with a death 36 -> 30, pet deaths 154 -> 181, damage 395 -> 427,
    deprivation 2,025 -> 2,715, legs past 732 s 12 of 27 -> 17 of 39, banked 83,237 -> 106,481. The late legs are the
    first dolphin leg after the crossing (it has no refill leg): its start under water median 748 -> 771 s and 757 ->
    805 s; more runs reach level 3 (27 -> 29, 19 -> 26).

### Tidal Tomb: the giant pincer crab's pinch (2026-10-30)

Live 18:29 Logan died on level 2's planned walk out (docs/NOTES.md "Tidal Tomb: level 2 death 2026-10-30 18:29"): the
walk passed 2 tiles from an idle giant pincer crab ahead of the pets, its swing and pinch held him 6 s, a drowned
mariner and a voidfin woke on him. The crab's hold wasn't modelled and its swing was calibrate's misreading.

- **The model** (harness/data/sim/tidal_tomb.json; 8 captures 2026-10-24..30): `melee_observed."giant pincer crab"`
  `melee` 19-46 (median 33) every 3.36 s (calibrate had 21-78 every 2.05 s: a pinch's two numbers read as a swing's sum
  and its own as a swing) and `reach` 2 (sim/scenario.py `melee_reach`; `World._attack` swings from there when it sees
  the target and still closes in): 76 of its 168 numbers landed 2 off. Its `pressure` special (chance 0.5 a hit) got a
  `pinch` block: the pinch's own number (pets 15-24, median 21; Logan 16-20) and Entangle `hold_s` 6.0 (`World._pinch`,
  `Mob.rooted_until`): on Logan the system line, buff 20 'Unable to Move' with its end after a TimeSync (`packets.
  time_sync`, `packets.buff(end_ms=)`: the runner's `Mover.held` reads the end, as live) and every step refused; a pet
  makes no step (`_step_toward`). Not modelled: its Armor Rating Reduction, the small and colossal pincer crabs' pinches.
- **Test:** `test_tidal_pinch` (from 2 tiles: the swing's number then the pinch's, Mover.held with the end ~6 s off,
  the walk waits it out, no step sent).
- **The live layout** (Logan at (6901, 2050), the pets at (6902, 2047), the crab (6911, 2060), a voidfin (6904, 2061),
  a drowned mariner (6902, 2068), a soulcatcher (6913, 2045), all idle; `leave_by_gate("info")` to (6913, 2071), seeds
  1-24): HEAD's walked leave woke the crab with Logan 1-3 off (1-2 in 19), pinched him 7 times, 1,241 on him (0-168 a
  run), no death; a fought leave 6 off in 24 of 24, once, 129; the walk 3 wide of idle monsters 3 off in 23, once, 541.
- **Runs** (level 2, `--scenario tidal_tomb --area 6815 1907 6969 2100 --runs 144 --compare --team phoenix_incubus
  --json -- --enter-via 6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`, seeds 1-144, the new
  model on every side; "HEAD" is 373b68e's runner; the other two the rules tried, not kept):

  | 144 runs | runs with a death | on a leave (planned) | pet deaths | damage on Logan / h | top sources / h | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|
  | HEAD | 21 | 3 (1) | 234 | 1,121 | oxygen 383, mariner 113, astral zoa 103 | 156.1 | 125,432 |
  | fought leave from under water | 48 | 36 (31) | 363 | 1,404 | oxygen 602, mariner 108, astral zoa 99 | 156.9 | 113,196 |
  | walk out 3 wide of idle monsters | 33 | 16 (8) | 258 | 1,146 | oxygen 335, astral zoa 113, mariner 112 | 154.6 | 101,969 |

  A batch's spread is ~5 runs with a death. Both rules stop the layout's cause and lose the batch: the fought leave
  fights its way across the level at the hunt's end with the deprivation running (oxygen +57 %), the wide walk's
  killers on the way out are the level's whole cast (frenzyfin, zoas, scourgeon, grouper, razorfin, the crab once)
  [INFERENCE: longer walks among more monsters; not traced]. Neither is in the runner. HEAD's level 2 on the old model
  was 18-22 runs with a death in the earlier sections' batches; the new model's HEAD batch (21) sits within that.

### Tidal Tomb: the pets first by an idle melee monster (2026-10-30)

The user's "narrow rule" for the 18:29 death (above): an idle melee monster within its reach of the walk's next steps
with Logan in front, stop short and let the pets go first (`loop_hunt.HuntLoop.idle_ahead`, `lead_pets`; docs/HUNT_LOOP.md
"In and out of a dungeon").

- **Why a step back, not a hold:** in the simulator a melee monster takes the nearest of us it sees (Chebyshev, a pet on
  a tie) 1.9-2.55 s after one of us comes into its range (10 for the crab) and sight. On the live layout that onset was
  Logan's at (6904, 2050), 10 off, the pets 1-2 behind; held in place they close up behind him, still farther from it,
  so it woke on him all the same. Stepping back past them (`tamer.Team.step_plan`, the step-in's planner: the pets
  followed step by step, a pet in its range and sight at the end, Logan out of its sight or 1.0 farther, Euclidean)
  leaves a pet the nearest when it wakes. Its range and sight already holding us is the trigger's second half: with
  no onset there is no wake to put on a pet (the next tile already in its reach: on as before, "... none of us is in
  its range and sight yet; walking on").
- **The live layout** (`test_tidal_leave_crab`, seeds 1-24; before = `loop_hunt.LEAD` False): the crab woke on Logan
  22 of 24 times, 1-3 off, pinched him 7 times, 1,241 on him; after, "stopping at (6905, 2051) for the pets to lead:
  back to (6906, 2051) in 1 steps, out of its sight, Bussin in it", it woke on AlaFlambe 24 of 24 with Logan 8 off,
  no pinch, 591 on him (the fights after its wake: spells, bursts, swings), alive and through the gate in each.
- **Level 2** (the docs' command above, 144 runs a side; before = `--set loop_hunt.LEAD=False`, identical to 72dfa91's
  numbers; a second block, seeds 145-288, for the spread). "The walk out" is the rule as built (`LEAD_IN` False); "both
  walks" adds the walk in's legs (`--set loop_hunt.LEAD_IN=True`):

  | level 2 | runs with a death | on a leave (planned) | pet deaths | damage on Logan / h | top sources / h | pinches on Logan | leads / no tile | kills / h | banked / h |
  |---|---|---|---|---|---|---|---|---|---|
  | 1-144 before | 21 | 3 (1) | 234 | 1,121 | oxygen 383, mariner 113, astral zoa 103 | 70 | - | 156.1 | 125,432 |
  | 1-144 the walk out | 26 | 7 (3) | 243 | 1,128 | oxygen 373, mariner 112, astral zoa 106 | 75 | 48 / 29 | 155.9 | 123,576 |
  | 1-144 both walks | 26 | 16 (7) | 250 | 1,108 | oxygen 322, astral zoa 147, mariner 114 | 85 | 1,160 / 375 | 154.0 | 119,555 |
  | 145-288 before | 30 | 11 (3) | 237 | 1,141 | oxygen 369, mariner 110, astral zoa 108 | 66 | - | 155.3 | 109,215 |
  | 145-288 the walk out | 34 | 17 (8) | 227 | 1,148 | oxygen 375, voidfin 103, astral zoa 101 | 71 | 32 / 17 | 155.9 | 103,033 |
  | 145-288 both walks | 24 | 10 (4) | 234 | 1,114 | oxygen 388, mariner 104, astral zoa 103 | 54 | 1,110 / 374 | 158.9 | 117,145 |

  Over 288 runs, before / the walk out / both walks: runs with a death 51 / 60 / 50, on a leave 14 / 24 / 26 (planned
  4 / 11 / 11), pet deaths 471 / 470 / 484, damage on Logan an hour 1,131 / 1,138 / 1,111, pinches on him 136 / 146 /
  139 (nearly all in the crawl), banked an hour 117.3k / 113.3k / 118.4k (the blocks' mean). **These batches diverge
  on any change** (each run's draws follow from the first act that differs): the crab only (`LEAD_MIN_REACH` 2, both
  walks) acted 17 and 18 times a block and still went 21 -> 23 and 30 -> 35 runs with a death; a block's spread is
  ~5 (a binomial's ~4.6 at 144 runs, ~6.5 between two blocks), so every row is within it. Traced: of the walk out's
  deaths on a planned leave in block 2, 6 of 8 had no lead on that leave (233 and 284 die the same way before); in
  223 the stop stepped back 2 tiles from a voidfin, an awake drowned mariner hit at once and the stand that followed
  died 43 s later among it and a combustive zoa; 164's leave was 18 min before its death. Both walks: one of the 50
  runs with a death had a lead within 60 s of it (seed 281, a bottomfeeder woken on Bussin on the walk in, the death
  34 s later in level 2's crawl); 6 of block 1's 7 planned-leave deaths had none on their leave.
  - **Why the walk out only:** the walk in has no stop for a monster coming in war mode, so after a lead it walks on
    with the pets and the woken monster on them; 95 % of the leads were there (level 1's smallshells, noughtiluses and
    bottomfeeders on the way to level 2's teleporter). With it on, test_ossuary_hunt (one seed, 10 minutes) went
    another way and timed out on its leave: a 2-min stand at a sand muck on the walk out (its walk in reached level 3
    36 s sooner). Narrower, the walk-in's behaviour unchanged, every test passing; the batch can't tell the two apart.
  - **The leads** (the walk out, block 2): their holds ended on its wake 28 times, a hit or an attack 3, idle for 6 s
    16. The crab on the walk out: 5 leads, 12 no tile (block 2; both walks block 1: 14 leads, all awake within the
    hold, 18 no tile). No tile when the pets trail outside its range at the stop (its range 10: the stop comes as
    Logan enters it): none of them can be the nearest within 4 steps; today's walk then.
- **Ablations** (both walks, seeds 1-144): the first version, no close-up wait: 20 runs with a death, 10 (4) on a
  leave, 206 pet deaths, 1,047 an hour on Logan, 60 pinches, 660 leads / 848 no tile, 125,378 banked; the crab only
  (`LEAD_MIN_REACH` 2): 23, 5 (0), 234, 1,113, 68, 7 / 10, 121,356, and on 145-288 35, 17 (6), 247, 1,194, 80, 6 / 12,
  107,344. Kept: every melee monster, the close-up wait (the crab's leads 6 -> 14 of its stops in block 1).
- **Level 1** (`--scenario tidal_tomb --team phoenix_incubus --runs 96 --json -- --vet-range 5 --crawl-learn-s 180`;
  its leads are all on the walk out, so both scopes are the same runs): runs with a death 1 -> 3, pet deaths 2 -> 3,
  damage on Logan 456 -> 430 an hour, kills 346.4 -> 343.4, banked 111,602 -> 111,743; 350 leads, 80 no tile. Seed
  34's death is the same on both sides; seeds 13 and 21 had no lead within 60 s of theirs. **Maus 3** (`--runs 96
  --seed 17 --careers 14 --others --eerie --prior` a copy of the main store taken 2026-10-30): runs with a death 1 -> 0
  (both walks 1), pet deaths 0 -> 0 (1), damage on Logan 1,266 -> 1,255 (1,281) an hour, kills 123.1 -> 125.2 (125.9),
  banked 133,551 -> 135,573 (134,264); 104 leads, 16 no tile (182, 53).
- `run.py --json` carries `pinches` (the crab's, by victim).

### Tidal Tomb: Marinerbane's room (2026-10-31)

User 2026-10-31: "Yesterday I went deeper into Tidal Tomb 3 with my guild, take a look at the session and flesh out
the simulator for TT with anything new." The new ground was Marinerbane's room behind level 3's west wall, its mini
boss killed three times by the guild. The facts are in docs/NOTES.md "Tidal Tomb: Marinerbane's room".

**The scenario** (`harness/data/sim/tidal_tomb.json`, each number with its note):

- The room, x 7352-7425, y 1938-1979, joins no other ground.
  - Its teleporters: W onto (7058, 2007-2009) lands at (7425, y - 51); E onto (7425, 1958-1960) lands back.
  - Its dolphin stands at (7418, 1957). The room is under water (`oxygen.underwater`).
  - The dungeon and calibration boxes widen to x 7430.
- `teleporters.json` gains the room's six teleporters, level 3's west entrance (6821, 1909) and the boss approach's
  pair. Every Mover now routes around them.
- New spawns: three on level 3's west wall by the idle rule (two colossal pincer crabs, a giant kelpdweller), and
  Marinerbane at (7373, 1957, 3) with `respawn_s` [300, 300]. That makes 208 spawns.
- `specials.marinerbane`:
  - **`size`** (`World._size_up`): the first damage from each player adds `per_player` 40,000 hits; a pet's damage is
    its owner's. Logan alone makes it 140,000 hits, on the wiki's 100,000.
  - **`rotation`**, a new TIMED kind: one timer for every move of a boss, its first `first_s` [5.4, 11.5] into the
    fight, then every `every_s` [12.0, 18.5] (live 10.3-22.7, median 15.1). Each time a move is drawn by its weight
    `w` among those whose `after_s` has passed since the first.
    - "deep dwellers" (13): a `summon` wave of 4-8 monsters, drawn by weight from the 14 types seen. They come 1.25-1.31
      s after the emote on free tiles 1-12 from it in its sight (`_summon_wave`), on its target at once.
    - "barrels" (3): 3-5 throws 0.8-1.3 s apart, each at a random one of us within 12 in its sight
      (`_barrel_throw`). Each bursts 0.36-0.61 s later on everyone of us within 4 of its tile (`_barrel_boom`): pets
      75-91, Logan 19-22.
    - "cannon crew" (4, from 85 s), "feelers" (2) and "lash" (2): the emote only. Nothing of them was seen on Logan or
      the pets.
  - A summon `with_summoner` dies in its summoner's death tick (`World.die`; live 43 of the 51 up). `_emerge`'s
    monster-making moved into `_add_summon`, which both use.
- `scenario.load` takes the waves' pool types in. `run.py --json` carries `boss_moves`, `boss_summons`, `barrels`
  and `boss_size`; the batch summary sums the first three.
- **Not from calibrate.py:** the capture stays out of `calibration.tags`. Its rules would take the guild's bonded pets
  for ours, and sum one shot's numbers on three of us into one swing (the drowned mariner's p90 43 -> 139).
- **Not modelled:** Marinerbane's own swing (the wiki's 40-50 stands); the cannon crew (drowned gunners, not on the
  wiki, no number on us); the feelers and the lash. Its name is the kb's "a marinerbane" (live "Marinerbane").
- Test: `test_tidal_marinerbane`. It checks the size, the rotation's timing (no crew before 85 s), the waves' timing,
  size, range and pool, the summons dying with it, its return 300 s later, and the barrels' bursts on each of us
  within 4 and nobody farther.

**Runs:**

- **Level 3** (the docs' command above, seeds 4-27, before = HEAD ddbf54f): runs with a death 10 -> 8 of 24 (on levels
  1 / 2 / 3: 2 / 3 / 5 -> 2 / 5 / 1). Pet deaths 22 -> 22, damage on Logan an hour on the level 947 -> 672, kills an hour
  152.9 -> 156.5, banked an hour 138k -> 159k. No run met Marinerbane or stepped into its room. The new spawns change
  every run's draws, so this is within a 24-run batch's spread.
- **Logan alone in the room** (the room command above, seeds 4-19):
  - 10 of 16 reached the room. 9 of those died there and one left at 14/100. The other 6 died or stopped on the way
    (level 1 1, level 2 2 plus one fought leg that never arrived, level 3 2).
  - In the room (2,289 s over the 10): no Marinerbane kill. Its waves brought 346 monsters, which killed Logan:
    drowned buccaneer 919, lowtide scavenger 771, Marinerbane 657, giant pincer crab 604, soulcatcher 485 on him.
    Barrels: 53 thrown, 42 hits on Logan.
  - Solo, its waves outlast Logan long before its 140,000 hits go. That matches the wiki's "Mini Boss" scaling for
    groups.

### Tidal Tomb: level 1's three golden gates (2026-10-31)

User 2026-10-31: "One thing I noticed is that the runner leaves by the yellow gate near the entrance, but if its time
to leave it could leave by the easiest gate to get to." `--leave-gate` repeats; the leave takes the easiest of them
from where Logan stands (docs/HUNT_LOOP.md "In and out of a dungeon", `loop_hunt.HuntLoop.pick_gate`). The scenario's
`runner.leave_gates` are level 1's three golden gates, as the live command (docs/OVERSEER.md §5): (6652, 2095) at the
arrival, (6642, 2062), (6685, 2064). `World.gates` gives each the menu the captures show (0x4003D7B7's
[INFERENCE]); `sim/reds.py`'s "between us and the gate" takes the gate nearest us by the walk.

- **Runs** (`--scenario tidal_tomb --runs 144 --team phoenix_incubus --others --prior <main checkout>/harness/data/harness.db
  --json -- --vet-range 5 --crawl-learn-s 180`, the live flags, 30 game minutes a run, two blocks: seeds 1-144 and
  `--seed 145`; "one gate" adds `--leave-gate 6652 2095`, the runner's leave before). The leave walk is the `leave`
  event's `walk_steps` and `walk_s` (the Mover's steps and the seconds from the walk's start to through the gate,
  fights and pet waits on the way included):

  | 288 runs | leaves | walk steps median (p90) | walk s median (p90) | not through the gate | runs with a death | on a leave | banked / h |
  |---|---|---|---|---|---|---|---|
  | one gate | 406 | 139.5 (196) | 108.4 (171.0) | 25 | 2 | 0 | 111,229 |
  | three gates | 509 | 80 (149) | 57.1 (130.2) | 7 | 2 | 1 | 116,711 |

  By block: banked an hour 111,549 -> 117,336 and 110,911 -> 116,088. The walks it chose: (6642, 2062) 276, (6685,
  2064) 232, the arrival's (6652, 2095) 1. Shorter walks home make the return rule's trip cheaper, so it went home
  more often (406 -> 509 leaves); the time-up walks that missed the run's 180 s grace (`overall timeout`, the loot not
  banked) went 27 -> 6. The deaths are level 1's usual few (pets: none in either). Traced: the death on a leave
  (seed 93) came within 5 s of a time-up leave, in a bottomfeeder's fight at (6648, 2030), where every gate's way started
  alike (each "+90 danger"); the one-gate side's 2 died in the crawl. One run left the pets behind (seed 14: they
  held a fight at (6645, 2032) and the walk went on after its 20 s wait, as before); 0 on the one-gate side.
- **Tests:** `test_loop_hunt.py gates` (the choice: one gate as before, the nearest by route, a danger zone and a red
  on one way, the dead end against every gate, a gate whose menu lacked Totem left out); `test_sim.py`
  `test_tidal_gate_no_dest` (level 1, the nearest gate's menu without Totem: the next easiest, through it to Totem).

### Tidal Tomb: dead between two zoas (2026-10-31)

Live 18:05:19 Logan died on level 2 (docs/NOTES.md "Tidal Tomb level 2: dead between two zoas"; the runner's rule in
docs/HUNT_LOOP.md "A shy monster that casts at the pets isn't a shot at us"). The zoas' specs checked against the
capture and nine more: three things were wrong, so the simulator came first.

- **The world:** each plain zoa's `volley` burst (centre "target", reach 12, radius 6: its target and everyone of us
  within 6 of it; every 33.4 s the astral, 37.8 the combustive, 46.7 the toxic, the first 2.7 s to one interval in;
  pets 17-30, Logan 24-36); the plain zoas' `ranged_observed` `at_player_p` 0.03 (their single spell at Logan 2 times
  of 64, against the global 0.2); the biolumen shellpod's barrage `damage_player` 14-25 with `numbers` 2 (`World._burst`:
  `damage_pet` / `damage_player` null each mean no number on that side, `numbers` of them on each victim). The giants'
  volleys are not added (their `ranged_observed` single numbers on the tank hold them [INFERENCE]).
- **`sim/fight1805.py`**: the live layout at 18:05:03.4 (case 1805) and at 18:04:36.8 (case 1804), the live runner
  arguments and team, the combustive zoa left out (it hit none of ours), the astral zoa's hits x2 (`ZOA_HITS_X`: live
  46 -> 25 % in 13 s, the simulator's pets 46 -> 0 in ~10 s) and the pets held on it as live. Before is HEAD a9c34c8's
  runner on this simulator (`--harness`, the simulator copied in); "HEAD sim" is HEAD's runner on HEAD's simulator:

  | seeds 1-24 | deaths | lowest hits (median) | damage on Logan | the zoa's volley | the shellpod | covers | leaves | pet deaths |
  |---|---|---|---|---|---|---|---|---|
  | 1805, HEAD sim | 0 | 37 | 3,450 | - | 2,113 | 164 | 3 | 20 |
  | 1805, before | 9 | 9 | 4,534 | 259 | 3,616 | 89 | 15 | 11 |
  | 1805, after | **0** | **55** | **3,011** | 230 | 1,755 | 22 | 0 | 16 |
  | 1804, HEAD sim | 1 | 56 | 2,716 | - | 394 | 56 | 1 | 37 |
  | 1804, before | 2 | 60 | 2,729 | 516 | 107 | 44 | 0 | 27 |
  | 1804, after | **1** | **76** | **1,527** | 346 | 136 | 27 | 0 | **11** |

  The old simulator didn't reproduce the death (its shellpod hurt Logan only beside him, its zoas had no volley). On
  this one the before runs die as live: the walk to the hurt pet, cover back beside the shellpod, back to the pets,
  cover again, LEAVING under 15 hits (seed 3). After, the walk goes in ("... which goes at the pets (below 4% of its
  shots at us live): going in"), he vets from 4-5 off the pets and the pets turn on the shellpod. Pet deaths in 1805
  (AlaFlambe at 19 % at the start) 11 -> 16 [INFERENCE: the shellpod's fight beside the pets, not traced].
- **Level 2 batches** (`--scenario tidal_tomb --area 6815 1907 6969 2100 ... -- --enter-via 6718 1984 --leave-gate 6913
  2071`, seeds from 1; before and after both on this simulator):

  | runs | team | runs with a death | deaths | runs with a pet death | pet deaths | damage on Logan / h | kills / h | banked / h | gold lost |
  |---|---|---|---|---|---|---|---|---|---|
  | 48 before | the scenario's (GraveRobber, AlaFlambe) | 5 | 5 | 5 | 7 | 718 | 149.7 | 130,585 | 254,648 |
  | 48 after | the scenario's | 5 | 5 | **1** | **1** | 772 | 154.9 | **140,452** | 122,996 |
  | 96 before | phoenix_incubus, `--vet-range 5 --crawl-learn-s 180` | 19 | 19 | 67 | 194 | 1,279 | 156.7 | 126,504 | 982,474 |
  | 96 after | phoenix_incubus, the same | **14** | **14** | **49** | **111** | **1,136** | 156.5 | 128,674 | 780,355 |

- **Level 1** (`--scenario tidal_tomb --runs 24`, no zoa or soulcatcher there): before and after identical (runs with
  a death 0, banked an hour 118,465, damage on Logan an hour 393).
- **Tests:** `test_zoa_volley` (Logan 6 from the pets it targets struck with both, 7 off spared; the shellpod's barrage
  two numbers of 14-25 on Logan 4 off), `test_zoa_on_pets_vet` (the live 18:04:36 tiles: the walk to 4 from AlaFlambe
  and no cover after; before "staying out of it", 11 off). `_zoa_case` holds the volley off for the scorch's tests.
- **Not modelled:** the giants' volleys apart from their single numbers; the steady 17-35 on AlaFlambe every 1.5-2 s
  with no effect seen (NOTES); a wandering monster's drift (the shellpod came from (6885, 2001) on its own).

### Tidal Tomb: dead after a loot walk (2026-10-31)

Live 19:15:40 Logan died on level 2 after a loot walk away from the pets (docs/NOTES.md "Tidal Tomb level 2: dead after
a loot walk away from the pets"). Runner only; the simulator as at 308aca5. A `sim/fight1805.py` case of the 19:14:46
layout reproduced neither the walk nor a death on 308aca5 (seeds 1-24, 0 -> 0) and was not kept.

- **Level 2 batches** (`--scenario tidal_tomb --area 6815 1907 6969 2100 --team phoenix_incubus --runs 96 [--seed 97]
  -- --enter-via 6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`, each variant a copy of the tree
  with run.py run from it). A: the per-tile check in the loot tile only; B (kept): A + the to_pet detour bound. The
  per-tile check everywhere (cover, spacing, vet tile, to_pet's hold; seeds 1-96): 20 with the bound, 19 without.

  | seeds | runner | runs with a death | runs with a pet death | damage on Logan / h | banked / h |
  |---|---|---|---|---|---|
  | 1-96 | 308aca5 | 14 | 49 | 1,136 | 128,674 |
  | 1-96 | A | 17 | 54 | 1,173 | 123,208 |
  | 1-96 | **B** | 16 | 56 | 1,100 | 131,376 |
  | 97-192 | 308aca5 | 23 | 52 | 1,209 | 119,966 |
  | 97-192 | A | 19 | 61 | 1,293 | 108,552 |
  | 97-192 | **B** | **16** | 49 | 1,113 | 120,516 |
  | 1-192 | 308aca5 / A / **B** | 37 / 36 / **32** | 101 / 115 / 105 | | |

  The runs that die hardly overlap between runners (seeds 1-96: 308aca5 and B share 4 of 14 and 16), so a gap of a
  few is noise [INFERENCE: the careers' shared memory spreads any change through every later run]. In B's seeds 97-192
  the bound refused no walk (no "to a hurt pet: no route within"); "lies in the shot of the awake" 536 lines against 479.
- **Level 1** (`--scenario tidal_tomb --runs 24`): runs with a death 0 -> 0, banked an hour 118,465 -> 118,451, damage
  on Logan an hour 393 -> 405.
- **Tests:** `test_loot_tile_zoa_per_tile` (the 19:14:46 tiles: no loot tile; 308aca5 a tile 3 from the zoa),
  `test_to_pet_detour` (a 60-step way to AlaFlambe 11 off is not walked; 308aca5 19 moves west along it).

### Tidal Tomb: the leave without the pets (2026-10-31)

Live 19:14:58 the V* leave went to the gate without the pets (docs/NOTES.md "Tidal Tomb level 2: the leave without the
pets"; the rule in docs/HUNT_LOOP.md "Pets" 6). Runner change (`HuntLoop.gather_pets`, `Team.rejoin`'s route bound) and
one new count:

- **`pets_left`** (World._move_party): a moongate or a recall that leaves a live pet of ours behind, once per pet until
  it is with us again; the batch summary's `runs_with_pets_left` and `pets_left`. `runs_with_pet_left_behind` (the
  runner's juncture) also counts the new "leaving without the pets" juncture.
- **Level 2** (`--scenario tidal_tomb --area 6815 1907 6969 2100 --team phoenix_incubus --runs 96 --seed 1|97|193 --
  --enter-via 6718 1984 --leave-gate 6913 2071 --vet-range 5 --crawl-learn-s 180`; both runners on the simulator with
  the new count):

  | seeds | runner | runs with a death | runs with a pet death | runs with a pet left at a gate | damage on Logan / h | banked / h |
  |---|---|---|---|---|---|---|
  | 1-96 | 87182b5 | 16 | 56 | 0 | 1,100 | 131,376 |
  | 1-96 | **after** | 15 | 53 | 0 | 1,291 | 123,544 |
  | 97-192 | 87182b5 | 16 | 49 | 1 | 1,113 | 120,516 |
  | 97-192 | **after** | 13 | 49 | 1 | 1,365 | 119,883 |
  | 193-288 | 87182b5 | 18 | 49 | 4 | 1,271 | 110,457 |
  | 193-288 | **after** | 14 | 42 | 1 | 1,125 | 122,142 |
  | 1-288 | 87182b5 / **after** | 50 / **42** | 154 / **144** | 5 / **2** | | |

  Every pet left at a gate, before and after, was the gate dash (a giant pincer crab coming or an attack within 8 of
  the gate: kept). After: 10 leaves went back to the pets first ("... back to the pets before leaving") in seeds 1-192,
  one walk out called itself off, no "leaving without the pets"; `Team.rejoin` refused 16 detours ("no walk round to
  it"). Damage on Logan and banked swing both ways between blocks: noise [INFERENCE].
- **Arms** (seeds 1-192, an earlier version that held every leave while a pet near fought, with the tick's whole fight):
  that version 28 runs with a death, 97 with a pet death, 0 pets left; without the fight hold 28 / 102 / 1; without
  the rejoin bound 35 / 97 / 0; with the gather for our own hits too (`--set loop_hunt.GATHER_HURT=True`) 24 / 99 / 1,
  but 6 of its 24 deaths came within 3 min of a hurt leave's gather at 5-10 hits, so the hurt leave stays as it was.
  The whole-fight hold also failed test_sim `test_armor` (its 0.2-minute Mausoleum run died taking up a passed-over
  apparition); the hold now only follows a walk back and only cares (`care_step`).
- **Level 1** (`--scenario tidal_tomb --runs 24`): runs with a death 0 -> 0, banked an hour 118,451 -> 121,123, damage
  on Logan an hour 405 -> 427.
- **Tests:** `test_leave_pet_out_of_view` (a time-up leave in the Mausoleum with AlaFlambe out of view where she was last
  seen: back there first, out with both; 87182b5 "the pets aren't within 3 tiles after 20 s; going on", PETS LEFT
  BEHIND), `test_rejoin_detour` (a 60-step way to pets 11 off: no step, "All Follow Me"; 87182b5 walked 25 west).

### Tidal Tomb: the gate pocket's crossfire (2026-11-01)

User 2026-11-01: is the area round (6897, 2060) on level 2 dangerous in the simulator, monsters ganging up on Logan,
and if so a tactic against it (the live evidence: docs/NOTES.md "Tidal Tomb level 2: the gate pocket's crossfire"; the
rule: docs/HUNT_LOOP.md "Out"). The pocket is the crimson gate (6913, 2071)'s.

- **The level 2 batch** (`--scenario tidal_tomb --level 2 --runs 96 --seed 1 --others --prior <store> --trace -- --vet-range
  5 --crawl-learn-s 180`, the default team; the traces read by a throwaway scan): within 10 of (6897, 2060) Logan spent
  98 of 2,538 min (3.9 %) and took 29.9 a minute there against 25.3 elsewhere on level 2 (oxygen left out: 24.0 against
  15.5, 1.5x). 44 of 121 leaves crossed it. Windows of 10 s with 3+ monsters hitting him: 1 in the pocket (13 on
  level 2), none on a leave; no death there (16 elsewhere). **Milder than live** (1.2-4.3x there, both live 3-monster
  windows by it on the walk out): the batch's pocket held 2-3 live monsters at a leave's entry, its leaves came at time
  up from the north, and the voidfin's hide-and-come-out (NOTES) wasn't modelled then ("the voidfin's dive" below).
- **The replay** (`sim/fight1136.py`, the two live layouts at the walk out's start, each monster at full hits, no
  respawns, the planned leave `leave_by_gate("return")`; seeds 1-24; "2+/3+" the runs with that many monsters hitting
  Logan within 10 s):

  | case | runner | deaths | lowest under 50 | damage on Logan | 2+ / 3+ | pet deaths | walk s (median) |
  |---|---|---|---|---|---|---|---|
  | 1136 | HEAD (the plain walk) | 1 | 8 | 2,429 (the zoa 1,686) | 9 / 1 | 2 | 72 |
  | 1136 | **last 30 steps fought** | **0** | **0** | **1,712** | **2 / 0** | 0 | 130 |
  | 1136 | last 60 steps fought | 0 | 1 | 1,616 | 4 / 1 | 0 | 120 |
  | 1136 | both gates | 0 | 7 | 2,955 | 11 / 1 | 2 | 79 |
  | 1507 | HEAD | 0 | 6 | 2,575 (the zoa 1,656) | 12 / 1 | 10 | 71 |
  | 1507 | **last 30 steps fought** | 0 | **0** | **836** | **1 / 0** | 2 | 86 |
  | 1507 | last 60 steps fought | 0 | 0 | 840 | 0 / 0 | 0 | 87 |

  The plain walk woke the zoa, the mariner and the voidfin on Logan as live. Fought, the leg backs off from each shooter's
  first sight ("would see us before the pets ... back to (6879, 2068) out of its sight"), holds on the pull budget and
  lets the voidfin come, so they come to the pets one or two at a time. 1507 with both gates went north at no cost (its
  layout has no monster by that gate: not a test of it).
- **Level 2 batches** (as above without traces, three blocks of 96; "two gates" adds `--leave-gate 6913 2071
  --leave-gate 6897 1992`, "both" that and the fought approach, `--set loop_hunt.GATE_FOUGHT_STEPS=30` before it was
  the default):

  | seeds | runner | runs with a death | damage on Logan / h | banked / h |
  |---|---|---|---|---|
  | 1-96 | HEAD | 16 | 1,526 | 126,534 |
  | 1-96 | fought approach, one gate | 16 | 1,534 | 131,745 |
  | 1-96 | two gates | 7 | 1,594 | 172,584 |
  | 1-96 | **both** | 10 | 1,442 | 167,319 |
  | 97-192 | HEAD | 12 | 1,458 | 148,158 |
  | 97-192 | two gates | 16 | 1,366 | 159,538 |
  | 97-192 | **both** | 11 | 1,579 | 163,482 |
  | 193-288 | HEAD | 11 | 1,550 | 129,132 |
  | 193-288 | two gates | 13 | 1,494 | 158,028 |
  | 193-288 | **both** | 21 | 1,483 | 154,486 |

  Over 288 runs, HEAD / two gates / both: runs with a death 39 / 36 / 42 (a block's spread ~5: noise), banked an hour
  134.6k / 163.4k / 161.8k (the second gate's +21 % in every block). Planned leaves: 347 / 351 / 342, died on them 7 / 5 /
  2, not through 58 / 19 / 19. With two gates 34-45 of each block's leaves went north (walks 86-115 s against the south
  gate's 30-37; both 107-149 and 47-51). The level's deaths are mostly in the crawl, not on the leave walk, so the fought
  approach doesn't move them; it is kept for the live crossfires and the replay.
- **Level 1** (`--scenario tidal_tomb --runs 96 --others --prior <store> -- --vet-range 5 --crawl-learn-s 180`, fought
  approach off / on): runs with a death 0 / 0, damage on Logan an hour 375 / 392, banked 118,718 / 119,430. **Maus 3**
  (`--runs 96 --seed 17 --others --eerie --prior <store> -- --vet-range 5 --crawl-learn-s 180`): 6 / 3, 1,297 / 1,211,
  140,088 / 144,288.
- **Tests:** `test_tidal_leave_pocket` (case 1507's layout, seeds 1-6: "to the moongate: fought through" in each, Logan's
  lowest hits 50+, through the gate; the plain walk: lowest 15, 29 and 45 in 3 of them). `test_tidal_leave_crab` now
  runs with the approach off: its 23-step walk lies all within the 30, and with it on the crab woke on a pet 24 of 24
  (Logan 6 off, no pinch, 109 on him against the lead's 591), so it tests the lead rule alone, as on a longer walk.
- **Not modelled then:** the voidfin's hiding and coming out beside its target mid-fight (since: "Tidal Tomb: the
  voidfin's dive").

### Tidal Tomb: one pet fighting alone (2026-11-01)

Live 11:53:33-11:55:32 GraveRobber fought a drowned mariner alone 13 off for 2 min while Logan stood (docs/NOTES.md
"Tidal Tomb: GraveRobber alone on a drowned mariner"; the rule, `Team.lone_fight`, in docs/HUNT_LOOP.md "Pets" 3).

- **'All Kill' reaches the view** (`World._target`): the simulator answered every "All Kill" beyond `bard.range` 12
  "That is too far away."; live 101 of 133 at 13-18 tiles were taken (the capture scan in the NOTES section). Now the
  view (18), with sight; the bard skills keep 12. Seeds 1-16 below gave the same numbers on bd5aa41's runner with
  the old and the new world.
- **The live layout** (test_sim `test_lone_pet_kill`: Logan at (6951, 2031, -126), GraveRobber beside the mariner at
  (6944, 2017, -83), up the slope 19 steps away, AlaFlambe beside Logan held out of the fight until a command, as
  live): bd5aa41 no 'All Kill' in 20 s; after, "GraveRobber fights the drowned mariner 0x… alone (13 tiles off):
  'All Kill' at it" at ~5 s, the phoenix on it, none again in 8 s. With the mariner's real hits (seeds 1-12, 240 s
  each): GraveRobber alone killed it in a median 99 s (74-108) on bd5aa41, one 'All Kill' each and a median 17.5 s
  (13-21) after.
- **Level 2** (`--scenario tidal_tomb --area 6815 1907 6969 2100 --json -- --enter-via 6718 1984 --leave-gate 6913 2071
  --vet-range 5 --crawl-learn-s 180`, the default team `phoenix_gravebug`: GraveRobber and AlaFlambe; both runners on
  the new world):

  | seeds | runner | runs with a death | runs with a pet death | pet deaths | kills / h | gold / h | banked / h | damage on Logan / h |
  |---|---|---|---|---|---|---|---|---|
  | 1-16 | bd5aa41 | 1 | 0 | 0 | 150.1 | 149,694 | 131,519 | 598 |
  | 1-16 | **after** | 1 | 0 | 0 | 150.1 | 149,694 | 131,519 | 598 |
  | 1-144 | bd5aa41 | 18 | 16 | 20 | 155.4 | 171,872 | 121,239 | 1,330 |
  | 1-144 | **after** | 18 | 16 | 20 | 155.4 | 171,872 | 121,239 | 1,330 |

  The rule never fired in those 160 runs: the simulator's guard sends the other pet at any monster on a pet within
  14 of us ("Limits"), so a pet never fights alone here for 3 s with the other in reach of the command. A first
  version without the hold's restart after a gap in its looks fired once in 144 (seed 109: just after a failed oxygen
  leg's 20 s wait, the 3 s counted across the wait; "cannot be seen"); the restart is kept (`Team.lone_t`).
- **Tests:** `test_lone_pet_kill` (above; fails on bd5aa41).

### Tidal Tomb: the cover's way (2026-11-01)

Live 14:32:40 Logan died on level 2 on a cover walk 1-2 off the pets an astral zoa fought (docs/NOTES.md "Tidal Tomb
level 2: dead on a cover walk past the pets"). Runner only: `Team.cover` now takes only tiles reached by tiles clear of
area hits and fire, and walks inside `around_areas` (docs/HUNT_LOOP.md "Out of a shy monster's shot first").

- **Level 2 batches** (`--scenario tidal_tomb --level 2 --runs 96 --jobs 14 --careers 14 --others --prior <store> --
  --vet-range 5 --crawl-learn-s 180`, the default team; both on copies of the working tree at 3af313f with the voidfin's
  dive then uncommitted, differing in tamer.py only):

  | seeds | runner | runs with a death | pet deaths | damage on Logan / h | banked / h | covers |
  |---|---|---|---|---|---|---|
  | 1-96 | 3af313f | 13 | 10 | 1,694 | 157,330 | 1,167 |
  | 1-96 | **after** | 12 | 15 | 1,834 | 165,986 | 846 |
  | 97-192 | 3af313f | 15 | 8 | 1,640 | 160,590 | 918 |
  | 97-192 | **after** | **8** | 9 | **1,450** | 171,328 | 884 |

  Over 192 runs: runs with a death 28 -> 20, damage on Logan an hour ~1,667 -> ~1,642, banked ~159k -> ~169k, pet
  deaths 18 -> 24 (a block's spread ~5: the deaths' drop is at the edge of noise, nothing got worse beyond it).
- **Tests:** `test_cover_route_clear` (the live 14:32:36 tiles: before, the 7-step walk 1 off the pets; after, no walk).

### Tidal Tomb: the voidfin's dive (2026-11-01)

(Since 2026-12-19 the dive comes up within `travel_r` 7 of where it went under, the greater voidfin has the same spin and
dive, and both reach 2: "Tidal Tomb level 2: dead with both pets down" below.)

User 2026-11-01: "Add voidfin stealth behavior to the sim". The evidence (13 captures, 107 voidfins, 290 dives) is in
docs/NOTES.md "Tidal Tomb: the voidfin's dive".

- **The world** (`World._dive`, `_surface`, `_surface_strike`; scenario special `dive` on the voidfin): a spin (its
  `burst` "spin") is followed `delay_s` 0.47-0.52 s later by a dive with `chance` 0.92: 0x1D to the client, unseen and
  unhittable, its target kept, the pets on it holding where they stand (as on an apparition's blink); under `hidden_s`
  2.8-3.1 s, or 3.1-5 s for `hidden_tail`'s 0.35 of them. It comes up on a free tile `land_r` 1-2 (mostly 2) from its
  target in the target's sight, the nearest such to where it went under, animation 5, and strikes it at once
  (`strike_pet` 33-67 median 51 as melee on the reference pet; `strike_player` 32-45 median 39, as taken; within
  `strike_r` 2). Its spin's timer starts again then: `spin_s` 2.74-4.89 s (median 4.3). The spin's `first_s` is now
  1.1-4 s (live the first dive 2.93 s after the war onset). `melee_observed` gives it no plain melee (no 0x2F live): it
  was calibrate's 23-42 per swing, which were these strikes and spins. `run.py --json` carries `dives` by type. The
  greater voidfin (level 3, 6 dives seen, no spin in the scenario) is left as it was.
- **Against live, per voidfin war-minute** (war mode in view plus under; 16 level-2 runs, seed 11, traced; live 42.74
  war-minutes): dives 5.88 (live 5.97); everything a voidfin did to us 1,076 before (3af313f; its melee 882) -> 409 now (strike
  210, spin 200), live 596 (strike 245, spin 342, other 10). The spin falls short: ~6.4 spins a minute against 7.3
  and ~31 a spin against 47 (live 1.17 of ours in its reach a spin) [INFERENCE: the voidfin closes to 1 off its target,
  the other pet and Logan farther; not changed here].
- **Level 2 batches** (`--scenario tidal_tomb --level 2 --runs 96 --others --prior <store> -- --vet-range 5 --crawl-learn-s
  180`, the default team; both arms in worktrees at 128ada1, "dive" with this change applied):

  | seeds | sim | runs with a death | pet deaths | Logan's damage / h (the voidfins') | the voidfins' on the pets / h | voidfin kills / h | banked / h |
  |---|---|---|---|---|---|---|---|
  | 1-96 | before | 8 | 6 | 1,526 (82) | 2,177 | 26.4 | 178,822 |
  | 1-96 | **dive** | 14 | 1 | 1,520 (156) | 2,659 | 24.8 | 168,269 |
  | 97-192 | before | 14 | 10 | 1,537 (92) | 2,255 | 24.5 | 161,237 |
  | 97-192 | **dive** | 9 | 7 | 1,410 (117) | 2,545 | 23.2 | 166,037 |
  | 193-288 | before | 18 | 4 | 1,389 (71) | 2,316 | 24.6 | 166,518 |
  | 193-288 | **dive** | 12 | 3 | 1,506 (164) | 2,909 | 24.3 | 167,333 |

  Over 288: runs with a death 40 -> 35 (a block's spread ~5: noise), pet deaths 20 -> 11, the voidfins' damage on
  Logan an hour 82 -> 146 and on the pets 2,249 -> 2,704 (the fights last longer: ~40 % of the cycle under, unhittable,
  the pets holding; Logan meets the strike when he is its target), their kills 25.2 -> 24.1 an hour, banked 168.9k ->
  167.2k. **Level 3** (48 runs): runs with a death 22 -> 23.
- **The runner** is unchanged: a dive reads as "target 0x... left the client's world (delete); not a kill" and the
  target is taken up again when it comes up, as live (2026-11-01 11:37:04).
- **Test:** `test_tidal_voidfin_dive` (a voidfin on GraveRobber, 60 s: 6+ dives 0.5-0.6 s after spins, under 2.8-5 s
  out of the client's view with the pets holding, up 1-2 from GraveRobber with one strike on him at that instant, the
  next spin 2.7-4.9 s later, no swing).

### Tidal Tomb: the stand-off in the scorch; the combustive zoas' spells (2026-11-01)

Live 16:54:52 the stand-off kept Logan 1 from the pets a combustive zoa fought, "staying" because every clear tile was in
the zoa's own sight (docs/NOTES.md "Tidal Tomb level 2: standing in the combustive zoa's scorch"). The runner's fix (the
stay leaves out the area hitters' sight) first measured worse here: level 2, seeds 1-384, runs with a death 33 -> 48,
though Logan's damage an hour by every source moved under 5 %. The simulator's combustive zoas were then measured
against 15 captures (docs/NOTES.md "Tidal Tomb: the combustive zoas' spells") and corrected:

- **The world** (`World._burst_target`, `_burst(at=)`; scenario keys `target` "pet", `telegraph_s`): the scorch, the
  lightning and the volley centre on a pet always (the zoa's target when a pet, else the pet nearest it; before, its
  target, Logan too); the scorches land 3-4 s after a wind-up on the tile it named (before, at once on wherever the
  target stood); the plain zoa's lightning every 43 s (was 87), the giant's 33 (was 40); the giant's volley added (20 s,
  radius 6); the plain zoa's single spells 18-32 (was the kb's 17.5-22.5), the giant's every 6.9 s (was 3.4).
- **Level 2 batches on the corrected simulator** (`--scenario tidal_tomb --level 2 --runs 96 --jobs 9 --careers 14
  --others --prior <store> -- --vet-range 5 --crawl-learn-s 180`, seeds 1-384):

  | runner | runs with a death (by block) | pet deaths | damage on Logan / h | the combustive zoas' on him / h | banked / h |
  |---|---|---|---|---|---|
  | 128ada1 | 45 (12, 6, 12, 15) | 37 | 1,615 | 111 | 166,507 |
  | **the stay without the hitters' sight** | **40** (12, 5, 9, 14) | **28** | 1,697 | **101** | 165,363 |
  | that and 'All Guard Me' before the walk | 46 (14, 10, 10, 12) | 48 | 1,647 | 111 | 167,749 |

  The stay rule is no worse in any block; the guard-first part was dropped. **Maus 3** (`--runs 96 --seed 17 --eerie`)
  2 -> 2, **level 1** (`--runs 96`) identical.
- **The replay** (`sim/fight1654.py`, the live 16:54:45 and 16:54:52 layouts, seeds 1-24): 1652 damage on Logan 229 ->
  112, no death either way; 1645 unchanged (the stay never came up).
- **Tests:** `test_scorch_telegraph` (the zoa on Logan: its scorches on the pets; the pets 4 off the named tile at the
  landing: no number, 3 off: struck), `test_standoff_war_sight` (the live 16:54:52 tiles: before "staying").
  `_zoa_case` holds the lightning off by default (its ~43 s lands within the scorch tests' 40 s).
- **Not built here**: a runner rule on the scorch's wind-up (since built: "Tidal Tomb: the scorch's wind-up" below).

### Tidal Tomb: the scorch's wind-up (2026-11-01)

User: "Do the runner rule that uses the warning to step off the tile" (docs/HUNT_LOOP.md "A combustive zoa's scorch
wind-up"). The world sends the wind-up (`telegraph_effect`: 0xC0 type 0 0x7B7F hue 1590 from the zoa +1, +1 to the
tile +1, +1) when the zoa is in view; world/runtime.py passes it to the runner.

- **The replay** (`sim/fight1654.py`, seeds 1-24): 1645 (the zoa coming on the pets, Logan 4-8 from them) damage on
  Logan 719 -> 305, under 50 hits 1 -> 0, within 3 of a pet in the zoa's fight 194 -> 139 s; 1652 unchanged (112). The
  first version without the wait (`spray_wait`) stepped off and walked straight back ("back to the spot"), 765.
- **Level 2 batches** (as "the stand-off in the scorch" above, seeds 1-384, careers of 7 runs):

  | runner | runs with a death (by block) | pet deaths | the combustive zoas on Logan / h | banked / h | steps off |
  |---|---|---|---|---|---|
  | 64534dc | 40 (12, 5, 9, 14) | 28 | 101 | 165,363 | 0 |
  | the step, no wait | 52 (11, 9, 10, 22) | 38 | 103 | 167,683 | 337 |
  | **the step and the wait** | 53 (15, 8, 11, 19) | 35 | 106 | 167,516 | 243 |
  | placebo: a 0.5 s pause at each such wind-up, nothing else | 46 (7, 8, 15, 16) | 34 | 114 | 165,728 | 0 |

  The gap is the careers drifting apart, not the rule: in the step-and-wait batch the careers' runs before they first
  differ from 64534dc's had 17 -> 17 deaths, the first differing run 3 -> 2, the runs after it 20 -> 34; those later runs'
  damage on Logan an hour by every source within 5 % but the combustive zoas' (110 -> 130) and their kills alike; the
  placebo, which changes nothing but timing, moved the deaths 40 -> 46 and the zoas' damage 101 -> 114. Against the
  placebo the rule is 46 -> 53 runs with a death (noise) and 114 -> 106 the zoas' damage. **One-run careers** (`--runs
  384 --careers 384`, no drift between runs): 21 -> 24 runs with a death, the zoas' damage 53 -> 53, banked 175.6k ->
  177.0k, 103 steps off.
- **Level 3** (48 runs, the skill's command): runs with a death 20 -> 18 (the step alone) and 24 (with the wait), the
  combustive zoas' damage on Logan an hour 236 -> 137 and 203, banked 379k -> 413k and 359k.
- **Tests:** `test_scorch_windup_step` (a wind-up onto the pets' tile 2 from Logan: off it to 4 at once, inside the
  stand-off's repeat gap; its reach among the Mover's avoid tiles), test_world_units `test_effect_windup` (the live
  16:54:53.82 packet).

### Tidal Tomb: the dash past monsters by the teleporter (2026-11-02)

Live 16:28:07 Logan died on level 1 dashing for its teleporter (docs/NOTES.md "Tidal Tomb: dead dashing for the
teleporter"). **The world**: a bottomfeeder's feed on Logan grips him (`grip` on its `feed`: the line and the "Unable to
Move" buff for its ticks, `World._feed_step` -> `_root`); before, its ticks came with him free to walk.

- **The replay** (`sim/fight1627.py`: the walk from (6705, 1995) to (6718, 1984), the four monsters where they stood,
  waking on him within 6; seeds 1-24; `--no-grip` without the live grip):

  | runner | grip | deaths | lowest under 50 | damage on Logan |
  |---|---|---|---|---|
  | dash as before | on | 22 | 24 | 3,192 |
  | dash round them | on | 23 | 24 | 3,225 |
  | **no dash past them, the stand** | on | **5** | 21 | 3,853 |
  | dash as before | off | 1 | 7 | 1,265 |
  | **no dash past them** | off | 1 | 16 | 3,384 |

- **Batches** (one-run careers): level 2 192 runs, runs with a death 13 -> 14, banked 177.8k -> 178.2k; Maus 3 96 runs
  2 -> 2, identical.
- **Test:** `test_tele_dash_blocked` (the layout: "no dash: the way there passes the ...", then the stand).

### Tidal Tomb: the leave short of air (2026-11-10)

Live 10:44-10:49 the planned leave on level 2 fought for 2.5 min from ~531 s under water and the walk on looted while
deprived (docs/NOTES.md "Tidal Tomb level 2: deprived on the leave"; the rule in docs/HUNT_LOOP.md "Oxygen", "The leave
under water"). Runner only.

- **Batch** (level 2, `--runs 32 --jobs 12 --careers 4 --others --prior` the main store; before = f6243e3):

  | | runs with a death | deprivation on Logan | on the pets | runs deprived | banked an hour |
  |---|---|---|---|---|---|
  | before | 5 | 7,036 | 79,452 | 18 | 158.9k |
  | after | 5 | 6,283 | 73,331 | 16 | 164.9k |

- The simulator counts level 1 as dry, so its level 2 visits start the clock ~90 s later than live (NOTES above): live
  leaves come nearer the deprivation than these runs'.
- **Test:** `test_leave_short_of_air`.

### Tidal Tomb: home for air with the pack nearly full (2026-12-08)

Live 23:14:33 the level 2 run fought 127 s to the stairs for air with the pack 32 s from full (docs/NOTES.md "Tidal
Tomb level 2: an oxygen leg with the pack nearly full"; the rule in docs/HUNT_LOOP.md "Oxygen", "Home for air instead of
a leg"). Until then the simulator had **no pack weight**, so its visits ran to V\* while live ones end at ~31-37k gold on
weight.

- **Pack weight** (`sim.world.PACK_WEIGHT`, off by default): `--set "sim.world.PACK_WEIGHT=(100,450)"` sends a 0x11
  status (`packets.status`, type 5) at login, after each gold loot and at the landing home: 100 stones plus 0.01 a coin
  carried since the last landing home, of 450. Its visits leave on "no room for gold" at ~23-34k gold, like live.
- **Batches** (level 2, `--runs 48 --minutes 60 --seed 17 --others --prior` the main store; before = 6337959 with the
  same simulator, from a worktree):

  | | runs with a death | banked an hour | kills an hour | legs | leg seconds | home for air | deprivation (all) | Logan's damage an hour |
  |---|---|---|---|---|---|---|---|---|
  | pack weight, before | 1 | 121.2k | 168 | 163 | 24,377 | 0 | 19,465 | 360 |
  | pack weight, after | 2 | 125.2k | 174 | 94 | 15,612 | 95 | 19,453 | 373 |
  | pack weight, after, the store's leg pace | 0 | 125.8k | 174 | 100 | 16,882 | 92 | 29,347 | 384 |
  | no pack weight, before | 1 | 155.8k | 144 | 241 | 41,623 | 0 | 17,848 | 513 |
  | no pack weight, after | 3 | 154.7k | 147 | 211 | 41,692 | 21 | 29,711 | 569 |

  No death in the after batches came on a leave for air: all five were in fights or legs at (6922-6929, 2043-2058),
  razorfins and astral zoas. The deprivation is set by a few long legs in each batch (legs over 600 s: 4, 2, 1, 3; one
  fought for 1200 s and given up), not by the leaves for air.
- **The gate in the air** (the first after batch without it): a leave for air from 538 s under water with the gate 88
  steps off was deprived on the way; deprivation without pack weight 17,848 -> 46,675. Since then the leave goes only
  when the easiest gate's route at `OXY_STEP_S` a step ends `LEAVE_OXY_MARGIN_S` before the deprivation, else the leg.
- **The leg's pace** (live hunt-20261208-235747-b362 00:06:35, the rule's first live leave: "the refill 102 steps off
  (~3.7 min) ... the visit's leave ~7.2 min off ... under the 7.9 min the leg is worth with 15994 gp", the visit home with
  13k): the simulator's 2.2 s a step priced the leg at nearly twice the live legs' 1.3 (233 in the store), so it left
  early. Since then the pace is the store's (`oxy_leg_pace`); at 1.3 that leg was worth 4.7 min, under the 7.2 left:
  the leg. The simulator's career stores start with the live legs (`--prior`), then add their own (~1.5 s a step in
  the batch above).
- **Test:** `test_oxygen_return` (the live layout at 31.6k gold: the leave; 8k gold: the leg; 640 s under water: the leg;
  since 2026-12-12 26k gold at 360/450 stones, the pack ~4 min from full: the leg).
- **Only when the leg would be wasted** (2026-12-12; docs/PLAN.md "Home for air only when the leg would be wasted"):
  the leave for air goes only when the visit's leave comes before the leg ends. Level 2, `--runs 48 --minutes 60 --others
  --prior` the main store `--set "sim.world.PACK_WEIGHT=(100,450)"`, before = 4ee3d09 from a worktree:

  | seeds | rule | banked a run (60 min) | kills | home for air | legs | runs with a death |
  |---|---|---|---|---|---|---|
  | 17-64 | before | 129,888 | 179.4 | 85 | 105 | 0 |
  | 17-64 | **after** | 128,382 | 175.1 | 44 | 133 | 0 |
  | 65-112 | before | 127,379 | 175.6 | 83 | 106 | 0 |
  | 65-112 | **after** | 121,522 | 171.6 | 42 | 131 | 5 |

  The five deaths were fights in the southern rooms (6913-6932, 2039-2063): a biolumen shellpod, a giant pincer crab and
  a razorfin, astral zoas; none on a leg or a leave. Seeds 70, 84 and 90 run alone: after, one death each; before, none.
  The user kept the change.

### XP farming on Tidal Tomb level 2 (2026-12-12)

`--xp-farm` (docs/HUNT_LOOP.md "XP farming"): no gold looted, home only for a full pack, supplies or a leave rule; the
refill legs for air. New: `sim.world.RESUPPLY` (the pack's vet and heal potion stacks set at each landing home: the
shelf's Resupply and the top-up) and the summaries' `xp` (each kill of ours: its gold times our damage share). Level
2, `--runs 48 --minutes 120 --seed 17 --others --prior` the main store `--set "sim.world.PACK_WEIGHT=(100,450)"`; the gold
runs with `RESUPPLY={'vet':140,'heal_potion':45}` (the live loadout), the XP runs with `{'vet':400,'heal_potion':90}`:

| mode | XP an hour | gold banked an hour | kills an hour | refill legs | runs with a death |
|---|---|---|---|---|---|
| gold (95001b1's rules) | 140,966 | 123,030 | 169.6 | 249 | 3 |
| **XP farming** | 155,811 | 0 | 130.0 | 495 | 9 |
| XP farming, the gate home for air instead of every leg (an arm, not kept) | 135,070 | 0 | 174.7 | 23 | 3 |

XP farming gets +10 % XP an hour for all of the gold, and three times the runs with a death: six of its nine deaths
were in the north between (6849, 1981) and (6896, 1998), where the legs to the north strip and the stairs go (bedrocks,
groupers); the gold runs take the gate home instead of most legs. Kills an hour fall (fewer trips, so fewer of level 1's
kills on the walk in) while XP rises (the kills are level 2's). With the gate home for air the deaths are back at 3 but
the XP falls below the gold runs', which bank gold too.

### Tidal Tomb: the oxygen leg's cover shuttle (2026-12-12)

Live 15:06:58-15:07:54 (docs/NOTES.md "Tidal Tomb level 2: an oxygen leg's stop and the cover took turns by an awake
soulcatcher") the leg's stop in an awake soulcatcher's shot and the cover out of it took turns 12 times. The leg's own
replay didn't loop: the simulator's pets trail Logan, so a few steps north the cover's tile was beyond their reach and
the cover stayed ("no tile out of its shot within 4 of the pets"). Live the pets stood south fighting. test_sim
`test_cover_leg_shuttle` holds them there ("stay"), the soulcatcher held on the stairs, passed over, on Logan: before,
a stop and a cover each of 6 rounds; now 3, then "going on past it", neither again; outside a leg 6 of 6 as before.

Level 2 XP farming, `--runs 48 --minutes 120 --seed 17 --others --fresh --prior` the main store `--set
"sim.world.PACK_WEIGHT=(100,450)" --set "sim.world.RESUPPLY={'vet':400,'heal_potion':90}" -- --xp-farm`; before is
`--set tamer.COVER_LEG_REPEAT=1000000`. The rule fired in 12 of 48 runs:

| | runs with a death | runs with a pet death | kills an hour | damage on Logan an hour | runs deprived | covers (all runs) |
|---|---|---|---|---|---|---|
| before | 6 | 2 | 137.7 | 600 | 25 | 1260 |
| after | 6 | 2 | 138.0 | 621 | 27 | 747 |

The same six seeds died in both. Seed 22 ended early before ("left the hunt (hits 11/100 below 50%); not going back
in: AlaFlambe is not with us") and ran its two hours after. Without `--fresh` (memory carried run to run)
3 -> 7 runs with a death, none of the four new ones in a run where the rule fired: the first change of a career moves
every run after it.

### Tidal Tomb level 3 on the runner of 2026-12-12

User: "I'd like to see if the runner can handle TT3. How does it do in the simulator?" From home, the level 3 command of
"Running" (`--area 7047 1906 7257 2223 -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929 --leave-gate
6897 1992 --leave-via 7161 2221`), `--runs 48 --minutes 120 --seed 17 --others --fresh --prior` the main store `--set
"sim.world.PACK_WEIGHT=(100,450)"`, RESUPPLY as in "XP farming on Tidal Tomb level 2" (gold 140/45, XP 400/90), the
default team. Where each death's run log last placed Logan (x under 6800 level 1, under 7047 level 2):

| mode | runs with a death | deaths an hour | kills an hour | banked an hour | reached level 3 | dead on L1 / L2 / L3 |
|---|---|---|---|---|---|---|
| gold | 28 of 48 | 0.46 | 179 | 94,476 | 41 | 7 / 21 / 0 |
| `--xp-farm` | 36 of 48 | 0.71 | 109 | 0 | 40 | 4 / 4 / 28 |

Level 2 XP farming on the same footing: 6 of 48 ("Tidal Tomb: the oxygen leg's cover shuttle"). Gold mode dies on the
trips: level 1's west strip (6628-6646, 2026-2036; mermadons, smallshells, bottomfeeders, pincer crabs) on the way in,
and level 2 on the way out, 10 at its south side where level 3's arrival strip comes up (6837-6852, 2081-2093; astral
zoas, razorfins, frenzyfins, soulcatchers) and 8 by the crimson gate (6882-6897, 1986-2000; ocean bedrocks, ironscale
groupers, voidfins). XP farming makes few trips and dies on level 3: 12 by the arrival strip (7155-7198, 2176-2207;
giant astral zoas, colossal pincer crabs, greater razorfins, tidal sea serpents), 10 in the south-west room (7066-7093,
2100-2128; giant toxic zoas, greater voidfins and frenzyfins, colossal pincer crabs), 6 in the north (7079-7121,
2043-2069; drowned buccaneers and swashbucklers, giant combustive zoas). Level 3's model rests on 14 live minutes
("Tidal Tomb level 3" in "The team's build"): a comparison between modes and levels, not a fit to live.

### Tidal Tomb level 3: the first live run (2026-12-12 16:15-16:25)

User: "Start a TT level 3 XP farm run ... Hopefully you can use the live data to improve the simulator." The runner's
first level 3 run (hunt-20261212-161224-46a8, `--xp-farm`, AlaFlambe and LayMore, a lemura) hunted 616.6 s there and
died to a greater frenzyfin after it and a giant combustive zoa had killed both pets (docs/NOTES.md "Tidal Tomb level 3:
first live run, ...").

**Calibration:** capture 20261212_135714 joins `calibration.tags` (the level 2 XP-farm run 14:57-16:10, this run, the
user's hand play 16:27-16:38). 59 -> 65 creature types; the new six are other players' pets and summons of the day (a
bloodworm, a thorn ironbound, a transfixed copy of a giant black widow, three unnamed bodies). Level 3 types, before ->
after (serials seen, deaths seen, `damage_to_pets` n and median, `damage_ranged_sole` n and median):

| type | serials | deaths | to pets | ranged sole |
|---|---|---|---|---|
| giant combustive zoa | 4 -> 8 | 1 -> 4 | 18 / 49.5 -> 38 / 46.5 | 39 / 71 -> 42 / 72.5 |
| greater frenzyfin | 2 -> 4 | 2 -> 3 | 47 / 45 (same) | 14 / 67.5 -> 15 / 67 |
| giant astral zoa | 6 -> 9 | 4 -> 7 | 75 / 47 (same) | 111 / 45 (same) |
| greater razorfin | 5 -> 7 | 3 -> 5 | 89 -> 114 / 18 | 3 / 60 (same) |
| colossal pincer crab | 3 -> 8 | 2 -> 7 | 6 / 47 -> 24 / 36 | 6 / 60.5 -> 11 / 60 |
| colossal scourgeon | 3 -> 4 | 3 -> 4 | 24 / 50 -> 30 / 46 | 9 / 68 -> 11 / 67 |
| tidal sea serpent | 7 -> 11 | 7 -> 10 | 64 / 53.5 -> 68 / 53 | 49 / 106 -> 55 / 70 |
| giant kelpdweller | 4 | 2 -> 3 | 4 / 67 (same) | 2 / 79 -> 3 / 82 |
| tidal krait | 2 -> 3 | 2 -> 3 | 0 | 0 |

Not met, unchanged: giant toxic zoa, greater voidfin, drowned buccaneer and swashbuckler. Every level 1-2 type moved
too (the 72-minute level 2 run: kelpdweller 5 -> 33 serials, toxic zoa 8 -> 28, nest crab 65 -> 131, ...). The built
specs that changed: melee or swing of the aquamarine smallshell, biolumen and lighthouse shellpods, drowned mariner,
dungeon-nest crab (median 12.5 -> 17), flying manta (swing 3.36 -> 2.67 s), frenzyfin, ironscale grouper (2.78 ->
3.28 s), kelpdweller (now measured), mermadon, razorfin, ruby smallshell (3.0 -> 1.82 s), scourgeon, singing
noughtilus, the combustive and giant combustive zoas' swing (unused: AI mage) and the greater frenzyfin (below).

**The scenario:**

- **The greater frenzyfin** (`melee_observed`): reach 2 and a swing every 1.7 s (reach 1 and the default 3.0 s before):
  live 10 of 10 of its swings here landed 2 tiles off, 8 of 25 on 2026-10-27; its swing animations 1.67-2.85 s apart
  (median 1.71, n=56). Its spin on Logan once (-33, -32 at 2): damage_player was [INFERENCE] and holds; its frenzy
  rounds as modelled.
- **The giant combustive zoa:** 7 scorches, each on the pet 1 from the wound-up tile 3.10-3.53 s later (85-104),
  Logan spared at 4-6 and once at 3; the first 11.9 s after its war flag once, so `first_s` 0.8-6.6 -> 0.8-11.9 (n=9).
  Its volley once on Logan (11 off, -33, the pets 1 and 3 from him -27, -46): noted, the model's target stays a pet.
- **Spawns:** 27 first sightings of level 3 types in 16 clusters; 8 lay more than 18 tiles from every level 3 tile the
  spawn captures stood on, all in level 3's middle (x 7125-7206, y 2112-2145), which had no spawn: 7 added by the idle
  rule (a tidal sea serpent, a colossal pincer crab, a colossal scourgeon, a greater frenzyfin, a giant combustive zoa,
  a giant kelpdweller, a tidal krait), a pincer crab seen only in war mode left out; 215 spawns.
- **Level 3's `trip`** (`runner.levels` "3", run.py `--level 3 --compare`): the live row below.

**The replay** `sim/fight1625.py` (16:24:34: Logan at (7164, 2146), the pets beside him, the idle zoa 11 off, the idle
frenzyfin 17 off; phoenix_incubus for AlaFlambe and LayMore; 90 s), seeds 1-24:

| case | runs Logan died | runs both pets died | pet deaths | damage on Logan (frenzyfin) | zoa killed |
|---|---|---|---|---|---|
| as placed | 0 | 0 | 0 | 1,248 (67) | 23 |
| `--wake 6.8` (on AlaFlambe as live) | 1 | 12 | 41 | 2,394 (323) | 18 |
| `--wake 6.8`, HEAD's scenario (reach 1, 3.0 s) | 2 | 8 | 29 | 2,549 (237) | 14 |
| `--no-frenzyfin` | 0 | 0 | 0 | 1,186 (0) | 23 |

The simulated runner does what the live one did up to the fight (back behind the pets, 'All Patrol' to (7156, 2144),
the dips), but its pets fight the zoa from beside it, 12-13 off the frenzyfin (`--team phoenix_gravebug`, AlaFlambe
ranged: the same), and it never wakes on them: no death. Live AlaFlambe fought from 5 off the zoa, 9 off the frenzyfin.
Woken on her as live, both pets die in half the seeds and Logan in 1 of 24: the simulated runner doesn't stand 3 off it
as the live one did when LayMore died (docs/NOTES.md's Open 2).

**Batches**, the level 3 command of "Tidal Tomb level 3 on the runner of 2026-12-12" (`--runs 48 --minutes 120 --seed
17 --others --fresh --prior` the main store, `--jobs 14`, PACK_WEIGHT (100, 450), RESUPPLY 400/90 for XP, 140/45 for
gold), before = this scenario and observations at HEAD (20b5ec3) from a worktree; per hour on level 3 (World's on-level
counters, a scratch wrapper; deaths by the level of each run's death):

| per hour on level 3 | hours there | runs with a death (on L1 / L2 / L3) | deaths | pet deaths | kills | damage on Logan | potions | vet |
|---|---|---|---|---|---|---|---|---|
| XP before | 31.6 | 36 (4 / 4 / 28) | 0.89 | 0.06 | 64.0 | 1,064 | 17.2 | 162 |
| **XP after** | 29.7 | 34 (9 / 6 / 19) | 0.64 | 0.30 | 63.1 | 1,120 | 18.2 | 174 |
| live (616.6 s) | 0.17 | 1 of 1 (0 / 0 / 1) | 5.8 | 11.7 | 52.5 | 952 | 11.7 | 175 |

Gold mode spends 0.05 h on level 3 in 48 runs either way (its deaths come on the trips): before 28 runs with a death
(7 / 21 / 0), 94,476 banked an hour; after 26 (9 / 17 / 0), 97,051. XP an hour, XP mode: 181,239 -> 179,370.

After, level 3 deaths fall 28 -> 19 runs and pet deaths rise 3 -> 9 (8 runs): Logan's damage on level 3 by source
shifts from the giant toxic zoa (10,088 -> 3,813) to the giant astral zoa (5,465 -> 9,955) and the giant combustive
zoa (4,932 -> 7,413); one death in the new middle. Live, 10 minutes cost one death and two pet deaths; the simulator's
pets die about 40 times less often an hour there (0.30 against 11.7), its Logan 9 times (0.64 against 5.8): one live
visit, but the gap is the pets' (they hold beside the monster; live a ranged phoenix stands off and wakes its
neighbours).

**Level 2 check** (`--level 2 -- --xp-farm`, the command of "Tidal Tomb: the oxygen leg's cover shuttle"): 3 of 48 runs
with a death (6 before), a pet death in 1 (2), kills 140.3 an hour over the runs (138.0), damage on Logan 589 an hour
on the level (621).

**Tests:** two level 2 tests moved with the new observations, both passing at HEAD: `test_tidal_bedrock_spray`'s
provoke check (a random Barding Break landed at ~28 s of its 40; the test now has no break) and `test_tidal_red_unseen`
(seed 2 dead to the level's monsters on the flight; `fight2233.py 1-24`: 0 of 24 dead before, 1 of 24 after, damage on
Logan 1,055 against 1,019, no stand in either; one death of 3 allowed when no stand and no red damage).

**Still differs from live:**

- The pets' place in a fight: live AlaFlambe fought 4-5 off her target, the simulator's pets beside it, so a monster
  9-13 off the fight wakes live and not in the simulator. Measured and modelled in "Pets: where they fight from"; the
  replay's frenzyfin still doesn't wake.
- Numbers on a pet beside a giant combustive zoa with no effect from it (LayMore 30-69, 336 in 30 s): the simulator's
  zoa has no melee (wiki AI mage).
- The greater frenzyfin's spin gave Logan two numbers; the model one.
- The live team (LayMore, a lemura) isn't a simulator pet; the batches run the default team.

### Pets: where they fight from (2026-12-12)

The gap above: the simulator's AlaFlambe on Combat Distance "melee" cast from 1 (pets.build_pet: range 1, an
[INFERENCE] of 2026-10-28), every other caster from wherever it stood within 10 [INFERENCE]. Measured from the five
Tidal Tomb calibration captures and 20261212_124143 (scratch replays through world.runtime, as calibrate.py): each of
our pets' 0x6E attack animations with a number on a monster at war within 1.6 s after (distance to that monster),
0xC0 effects from the pet to a monster, and the first attack after each of the runner's 'All Kill' / 'All Patrol' and
its target:

| pet | attacks: Chebyshev distance to the monster hit | within a tile | after 'All Kill' | after 'All Patrol': first attack from the monster |
|---|---|---|---|---|
| AlaFlambe (phoenix, caster) | median 5-6 per capture (n=716-6,046; 14,682 in all), 1-12 | 5-17 % | from where she stood: within a tile of her distance at the command in 282 of 289 (12 or less; "melee" 115 of 116, "ranged" 167 of 173); from 13-17 off 11-12 off in 21 of 25 | 6 (median, n=80; n=35 on "melee" 12-12), 4 from the spot |
| Bussin (incubus, caster) | median 5 (n=1,463); its 0xC0 to its target 2 in Tidal Tomb (n=494), 8 outside (n=317), up to 12 (81) | 9 % | from where it stood in 104 of 106; from 13-17 off 12 off in 22 of 22 | 5.5 (n=14) |
| GraveRobber (gravebug, melee) | median 1 (n=9,771) | 95-98 % | closes in (1, n=166) | 1 (n=45) |
| LayMore (lemura, melee; no simulator pet) | median 1 (n=2,076) | 79 % | closes in | 2 (n=21) |

A caster doesn't step off a monster beside it: of AlaFlambe's 2,080 attacks with one within a tile, she was on the
same tile 3 s later in 2,010. Live 16:24:35-39 she went from 9 off the zoa to (7156, 2140), 5 off it and 4 north of the
clicked spot, and cast from there; the other patrols agree (6 off, 4 from the spot), the turn north is that one's.

**Model** (data/sim/tamer/logan_wolf.json, each number with its n): `spell_range` 10 -> 12, for every caster whatever
its Combat Distance (`build_pet` no longer reads the setting); the phoenix's and the incubus' `patrol_take` 6: on 'All
Patrol' such a pet takes a monster within PATROL_TAKE_R of the spot once 6 off it, on its way (`World._pet_think`;
before only on arrival within 1 of the spot), then casts from there as from anywhere within its range. Melee pets as
before. The nightmare, searing imp and fire minion have no `patrol_take` (their patrols weren't measured).

**sim/fight1625.py, seeds 1-24** (before = this change reverted in a copy of the same checkout, run side by side):

| case | deaths | runs both pets dead | pet deaths | damage on Logan (frenzyfin) | frenzyfin awake | nearest live pet to it (min / median) |
|---|---|---|---|---|---|---|
| as placed, before | 0 | 0 | 1 | 1,312 (0) | 0 | 7 / 13 |
| as placed, after | 0 | 0 | 3 | 1,464 (0) | 0 | 9 / 13 |
| `--wake 6.8`, before | 2 | 16 | 52 | 2,453 (807) | 24 | - |
| `--wake 6.8`, after | 2 | 23 | 88 | 3,738 (576) | 24 | - |
| `--team phoenix_gravebug`, before / after | 0 / 0 | 0 / 0 | 1 / 0 | 624 / 846 | 0 / 0 | 12 / 13, 9 / 13 |

As placed the frenzyfin still never wakes: both pets now cast at the zoa from (7159, 2144), 6 east of it on their way
to the spot (1,510 of the replay's casts at it), 13 off the frenzyfin; live AlaFlambe's (7156, 2140) was 9 off. Woken
on her as live, both pets now die in 23 of 24 seeds (live: both died).

**Batches** (`--runs 16 --jobs 8 --minutes 120 --others --fresh --prior` the main store, PACK_WEIGHT (100, 450),
RESUPPLY 400/90, `--xp-farm`, the default team phoenix_gravebug; before and after from copies of one checkout taken
together, run side by side; for direction only):

| | runs with a death | pet deaths | kills an hour | damage on Logan an hour | pet damage taken an hour |
|---|---|---|---|---|---|
| level 2 (`--level 2`, seeds 17-48), before | 9 of 32 | 4 | 136.4 | 637 | 15,500 |
| level 2, after | 5 of 32 | 2 | 138.6 | 667 | 15,945 |
| level 3 (the level 3 command of "Tidal Tomb level 3 on the runner of 2026-12-12", seeds 17-32), before | 10 of 16 | 7 | 105.7 | 702 | 23,019 |
| level 3, after | 8 of 16 | 0 | 107.8 | 778 | 20,853 |

The level 2 batch at `spell_range` 10 with `patrol_take` (seeds 17-32): 4 of 16 runs with a death (before 5, after 1).
Copies taken minutes apart differed by 2 -> 7 deaths in the same 16 seeds from the runner's own changes that
afternoon, so only side-by-side copies are compared. Pet deaths fall, not rise: a phoenix casting from 12 out-ranges
the zoas it fought from 1. The simulator's casters still stand 1-2 off their target in the hunt's fights (level 2,
2 seeds x 30 min, every pet cast or swing: AlaFlambe median 2, 26 % within a tile, phoenix_incubus 1 and 54 %, Bussin 2
and 49 %; live 5-6 and 5-17 %): on guard they follow Logan at 1 and the monsters come to him.

**Tests:** `test_pet_cast_reach` (new: 'All Kill' 12 off casts from where she stands; 'All Patrol' takes the zoa 6 off
short of the spot; both failed before), `test_pet_aggro_setting` (the range 12 on either setting, was 1 / 10),
`test_zoa_on_pets_vet` and `test_to_pet_detour` (AlaFlambe's 50 % set before the runner's first view: it had relied on
the zoa's first shot landing within 2.5 s, later now in the changed draws), `test_oxygen_leg_past_shooter` (the
step-in's hold may end on its 10 s wait when the soulcatcher's first shot is lost to a Dreamlull hinder; it still
checks one step-in and the soulcatcher never on Logan), `test_step_in` (the same: the pets cast at the soulcatcher from
11-12, Bussin's hinder stopped its first cast at 5.7 s and the second landed at 12.4 s, past the wait; its first
target a pet and Logan untouched still checked), `test_shooter_hits` (it counted every `_cast` in the world: AlaFlambe,
on the shooter's target list, now casts back from 9 off, 77 of the 98 counted; the soulcatcher's own 21 casts, 18
landing, are within the test's 75-100 %).

**Still differs:** the casters' place in the hunt's fights above (1-2 off against live 5-6); AlaFlambe's 16:24 turn
north; the setting's other effects (none measured).

### Tidal Tomb level 3: the frenzyfin fixes (2026-12-12)

The runner's three fixes for the 16:25 death (docs/NOTES.md "Tidal Tomb level 3: first live run", **Fixed**):
`tamer.PATROL_FIGHT_R` (no 'All Patrol' at a target while an idle monster sees a tile within 5 of it),
`tamer.MELEE_KEEP` (the walks to the pets, the dip, the duck, the reposition and the step off the tank keep an awake
melee monster's reach + 2 off it) and `aggro.WAR_HOLD_S` (2.0 s: a war flag's drop isn't idle). Each has a "before"
switch: `--set tamer.PATROL_FIGHT_R=0 --set tamer.MELEE_KEEP=False --set aggro.WAR_HOLD_S=0.0`.

**sim/fight1625.py, seeds 1-24** (now also printing Logan's nearest to the awake frenzyfin), before = the three
switched off in the same checkout, run side by side (on the simulator with the same day's change to its pets' place in
a fight):

| | deaths | runs with both pets dead | pet deaths | lowest hits (median) | frenzyfin's damage on Logan | zoa killed | Logan's nearest to the awake frenzyfin (median / min / runs within 3) |
|---|---|---|---|---|---|---|---|
| `--wake 6.8`, before | 3 | 23 | 104 | 44 | 893 | 8 | 1 / 0 / 22 |
| `--wake 6.8`, after | 2 | 23 | 87 | 46 | 594 | 9 | 2 / 1 / 24 |
| no wake, before | 0 | 0 | 3 | 73 | 0 | 24 | never awake |
| no wake, after | 0 | 0 | 3 | 73 | 0 | 24 | never awake |

The frenzyfin still comes within 3 of Logan in nearly every seed: it follows the pets it fights back to him (and the
stand-off's walks: docs/NOTES.md's remaining **Open** item), so the keep shows in the damage and pet deaths, not in
that distance. With nothing woken by hand the runs are the same before and after: the replay's back-off to (7167,
2146) puts the frenzyfin 20 off, beyond the simulator's view (18), so the patrol rule never sees it; live it stayed in
the client's world (no 0x1D from the server, capture 20261212_135714) and the runner had it in view.
`test_patrol_spot_ranged_pet` checks the rule from 17 off, where both see it. Run to run on one checkout the 24
seeds vary by a death or two (the earlier copies of these runs: before 1 death, after 2-4), so read the table as no
worse, with less of the frenzyfin's damage.

**Level 3 batch** (`run.py --scenario tidal_tomb --level 3 --at-hunt --runs 16 --jobs 8 --minutes 30 --seed 17
--compare -- --xp-farm`, before with the three `--set`s): runs with a death 3 / 3 of 16, left by recall 4 / 3, pet
deaths 4 / 0, damage on Logan 1,227 / 1,127 an hour on the level, kills 69.0 / 69.2 an hour.

### Tidal Tomb: the stand-off and the cover agree, and the stand-off from a monster on us (2026-12-12)

The runner's fixes for the 13:42 shuttle (docs/NOTES.md "Tidal Tomb level 2: dead in a cover/stand-off shuttle by an
astral zoa") and the 16:25 stand-off past the frenzyfin (docs/NOTES.md "Tidal Tomb level 3: first live run"):
`tamer.STANDOFF_UNSHOT` (no stand-off tile the cover would leave; `STANDOFF_COVER_REPEAT` 3 rounds, then the hold) and
`tamer.STANDOFF_AWAY` (a monster on us: tiles farther from it, a pet between first, the route never past it); before is
`--set tamer.STANDOFF_UNSHOT=False --set tamer.STANDOFF_AWAY=False` (the hold and `melee_zone`'s keep stay on, and the
retreat's reach is not switched).

**The 13:42 layout** (test_sim `test_standoff_cover_shuttle`; capture 20261212_124143 replayed to 13:42:04 for the
tiles): Logan on the cover's (6849, 2014), AlaFlambe (6852, 2019), LayMore (6845, 2018), the awake astral zoa at (6840,
2006) and toxic zoa at (6843, 2021), both on LayMore. The astral zoa alone gives no shuttle: the stand-off takes (6852,
2017), out of its shot. With the toxic zoa its volley's 7 round AlaFlambe too, and the simulator repeats live exactly:
"stand-off to (6848, 2011): 3 step(s), seen by 0 idle before a pet and 1 shooter(s) in war mode", "cover: the astral zoa
shoots us here; to (6849, 2014), 3 steps", 8 rounds of 8. Now: "every clear tile is in the awake ...'s shot, here out of
it; staying", no walk; `STANDOFF_UNSHOT` off: 3 rounds, then "holding here out of it", no walk.

**The 16:25:15 layout** (test_sim `test_standoff_melee_on_us`; capture 20261212_135714 at 16:25:15): the greater
frenzyfin on Logan from (7155, 2143), the giant combustive zoa at (7151, 2144) on AlaFlambe beside him. Before, the live
walk to (7151, 2136), its first step (7156, 2141) 2 off the frenzyfin; now the same tile by (7158, 2141), 3 off, never
within 2 ("7 off the monster on us, no pet between": no tile with a pet between is clear of the zoa's reach within 6
steps). At 35 % the retreat goes 7 off by Bussin; before it never came (the frenzyfin's 2 > 1).

**sim/fight1625.py, seeds 1-24**, on the same day's simulator and `MELEE_KEEP` (whose own table is above): HEAD before
both (66a7707), the two switched off, on:

| | deaths | runs with both pets dead | pet deaths | lowest hits (median) | frenzyfin's damage on Logan | zoa killed |
|---|---|---|---|---|---|---|
| `--wake 6.8`, HEAD | 1 | 12 | 41 | 53 | 323 | 18 |
| `--wake 6.8`, off | 1 | 23 | 92 | 47 | 542 | 11 |
| `--wake 6.8`, on | 1 | 23 | 87 | 46 | 594 | 9 |
| no wake, off | 0 | 0 | 3 | 73 | 0 | 24 |
| no wake, on | 0 | 0 | 3 | 73 | 0 | 24 |

HEAD is a different simulator (the pets' place in a fight changed since), so only off/on compare: the same death
(seed 17), per seed both ways (seed 3: 176 of the frenzyfin's off, 18 on; seeds 15, 18, 22 the other way, each a run
whose path parted early), so no measure of the rule here: in the replay the frenzyfin turns on Logan only after a pet
dies and he is beside it, where it follows any walk.

**Batches** (16 runs each, off / on): level 2 (`--level 2 --at-hunt --runs 16 --jobs 8 --minutes 30 --seed 1`) no
deaths either way, kills 110.7 / 113.0 an hour, damage on Logan 418 / 420 an hour; neither shot rule fired (0 "here out
of it; staying", 0 holds), "off the monster on us" 8 times. Level 3 (`--level 3 --at-hunt --runs 16 --jobs 8 --minutes
30 --seed 17 --compare -- --xp-farm`): runs with a death 6 / 2, runs with a pet death 2 / 0, kills 66.9 / 69.1 an hour,
damage on Logan 1,011 / 1,043 an hour; "off the monster on us" 22, "here out of it; staying" 1, no hold.

**The pets on follow** (docs/NOTES.md "Tidal Tomb level 2: stand-off hops with the pets on follow";
`tamer.STANDOFF_FOLLOW_GUARD`, `STANDOFF_HOPS`, the routes off an area hitter's neighbours; before is `--set
tamer.STANDOFF_FOLLOW_GUARD=False --set tamer.STANDOFF_HOPS=1000000`, the routes' rule not switched). The 18:34:51
layout (test_sim `test_standoff_follow_hops`,
capture 20261212_135714): Logan at (6845, 1996), the pets beside him on 'All Follow Me', the astral zoa held at (6841,
2000) on AlaFlambe, the stand-off every tick (live its walks outlasted its repeat gap, so care never came): before 5
walks in 26 s, 1 off the zoa, the first tiles live's; now 'All Guard Me' first and one walk, 4 off it. Kept on follow
(closing up) with the hold at 2: 2 walks, then the hold (before 5 in 10 s). sim/fight1625.py seeds 1-24, the rules on /
off: the same runs both modes (`--wake 6.8`: deaths 2 / 2, damage on Logan 3,754 / 3,754; the routes' rule alone
3,754 against 3,738 without it, no wake 1,439 against 1,464). Tried first: the hold counting every walk still in the
zone fired in most seeds, deaths 2 -> 4, damage on Logan +510; counting any pet beside us in the zone, 3 holds, +252
(seed 4: held by the scorch with the pets just resurrected beside him); so it counts the pets on follow only. Batches
(16 runs, on / off): level 2 the same runs (kills 111.4, damage 454 an hour, no deaths), no rule fired; level 3
(`--xp-farm`) 'All Guard Me' first
once, runs with a death 2 / 2, kills 72.2 / 72.1, damage 814 / 814 an hour.

### Tidal Tomb: the 2026-12-12 fixes together (the join)

The frenzyfin fixes, the stand-off fixes (including the pets on follow), the loot walk's melee keep, the blocked
flight's area step, `DUCK_REPEAT`, the front's keep from an idle shy monster's sight and the weighted patrol rule A,
with the pets' cast reach above. Full `test_sim.py` and `test_loop_hunt.py` pass. 48 runs each, XP farm, `--seed 17
--others --fresh --prior` the main store, `PACK_WEIGHT=(100,450)`, RESUPPLY vet 400 / heal 90; level 3 with the
command of "Tidal Tomb level 3 on the runner of 2026-12-12". "Old runner" is HEAD 829ad9c's runner on the new pet
model, so its row against "after" is the runner's change alone:

| | runs with a death | runs with a pet death | kills an hour | damage on Logan an hour | runs deprived |
|---|---|---|---|---|---|
| level 2, HEAD (old runner, old pets) | 3 | 1 | 140.3 | 537 | 20 |
| level 2, old runner, new pets | 6 | 0 | 139.9 | 592 | 26 |
| level 2, after | 5 | 3 | 137.5 | 569 | 23 |
| level 3, HEAD | 34 | 8 | 110.3 | 670 | 37 |
| level 3, old runner, new pets | 34 | 9 | 114.9 | 618 | 35 |
| level 3, after | 34 | 8 | 109.7 | 695 | 40 |

The batches don't move: the live failures each fix targets (fight1625, the 13:42 and 18:34 repros, fight1649) are
rare in two-hour runs, and level 3 still kills 34 of 48 runs elsewhere. Level 3's damage on Logan rose 12 % with the
new runner on the new pets (618 -> 695), untraced. Level 3 is still not ready.

After the live 19:46 and 19:48 episodes on 88f6167: `PETS_BUSY_HOLD` (no approach while the pets fight), the shallow
tile's gain rule (`STANDOFF_SHALLOW_STEPS`), `REJOIN_CLEAR` and `PATROL_FAR_BACK` built and switched off. Level 2, the
same 48-run footing, 88f6167 / after: runs with a death 5 / 6, with a pet death 3 / 1, kills 137.5 / 138.9 an hour,
damage on Logan 569 / 599 an hour, runs deprived 23 / 27. The 16-run, 30-minute batches' third less damage from the
gain rule doesn't show over two hours.

### Tidal Tomb: dead fleeing reds (2026-11-10)

Live 22:33:39 Logan died on level 2 fleeing two reds; most of the 338 damage was level 2's monsters, 13 s of it on a
stand "22+ tiles from them here, looking again" while the reds were out of view (docs/NOTES.md "Tidal Tomb level 2: dead
fleeing reds"; the rule in docs/HUNT_LOOP.md "Out of view: a way clear of where they were last seen").

- **The world:** Tidal Tomb had no `reds`; it has now (inherited from the Mausoleum's, its own levels, fight level 2,
  `entry` level 2's landing, `arrive_per_h` 0.12 from the live runner's 2 groups in 11.3 h; "Red players"), and
  `run.py --reds RATE` sets another rate. Without the levels a red placed by `World.add_red` on Tidal Tomb never tracked
  us (`Reds._know` needs our level) and walked to the Mausoleum's `entry`.
- **The replay** (`sim/fight2233.py`, seeds 1-24; the live layout, the reds' live steps and their 16 s by Petal's body,
  the runner REACT_S 0.65 s after the first sight as live; before = cec1fe8):

  | runner | deaths | lowest under 30 | damage on Logan (monsters / reds) | standing hurt, no red within 12 | out by | walk s (median) |
  |---|---|---|---|---|---|---|
  | before | 10 | 16 | 4,547 (3,695 / 848) | 87.7 s | north 4, south 10 | 49 |
  | **after** | **0** | **1** | **993 (993 / 0)** | 9.9 s | north 24 | 24 |
  | before, `--chase` | 12 | 18 | 3,548 (1,581 / 1,967) | 0 | north 6, south 6 | 27 |
  | after, `--chase` | 12 | 17 | 3,463 (1,498 / 1,965) | 0 | north 7, south 5 | 27 |

  Before, every seed's flight went away south as live and stood 12-16 s (the voidfin or the scourgeon on him in most),
  then the reds came back and chased it through the monsters (by source the voidfin 2,287, Silent Assassin 594, the astral
  zoa 419, the combustive zoa 336). After, the stand's first look takes the north gate's east way across the level's
  middle. `--chase` (not live: the reds come at once) is a straight chase by two mages; the rule doesn't change it.
  Tried and dropped: no stand when hurt there, on past them instead (4 of 24 dead).
- **Batches** (`--runs 96 --reds 1.2 --others --prior` the main store `-- --vet-range 5 --crawl-learn-s 180`; level 2 at
  1.2 groups an hour, Maus 3's rate, 1.8 groups in view an hour on the level as Maus 3's live 1.78; Maus 3 `--seed 17
  --reds --others --eerie`):

  | batch | runner | runs with a death | red deaths | banked an hour | net of death downtime |
  |---|---|---|---|---|---|
  | level 2, seeds 1-96 | before | 24 | 8 | 127.7k | 106.4k |
  | level 2, seeds 1-96 | after | 25 | 8 | 125.0k | 103.4k |
  | level 2, seeds 97-192 | before | 15 | 5 | 130.0k | 116.2k |
  | level 2, seeds 97-192 | after | 14 | 5 | 130.9k | 117.8k |
  | Maus 3, seeds 17-112 | before | 13 | 8 | 112.5k | 101.3k |
  | Maus 3, seeds 17-112 | after | 13 | 8 | 112.6k | 101.3k |

  Within the noise of a block: the batches' red deaths are other flights (8 and 5 before and after); the stand with
  them out of view is rare there [INFERENCE: a batch's reds come at us from Tracking, rarely stop out of view as the
  live two did over Petal]. No regression on Maus 3.
- **Test:** `test_tidal_red_unseen` (seeds 1-3 of the replay: dead in all 3 before).

### Tidal Tomb: TAZZY's field across the way out (2026-11-30)

Live 16:49:55-16:50:11 a field across level 2's only corridor west held the flight in TAZZY's spells until the user
took over (docs/NOTES.md "Tidal Tomb level 2: TAZZY's field across the way out"; the rule docs/HUNT_LOOP.md "Blocked").

- **The world, new:** our pets on 'All Kill' at a red or a gray who attacked us fight him (`World._target`; at a
  blue or a green it's a violation and nothing), their damage within Outlands' follower PvP caps (`PET_PVP_*`, wiki
  Animal Taming: 10 a control slot over 3 s melee, 7 ranged within 8). A red under our pets drinks a heal potion,
  casts his Greater Heal (now 41-50, not the whole bar), runs off when low and dies at 0 (sim/reds.py "Under our
  pets"); a monster's hits alone still never kill one, as before (a batch's reds unchanged). Monsters already took reds
  as targets by the nearest-in-sight rule (the lure's premise). `add_red(noto=1)`: a blue who turns gray with his
  line (live TAZZY). A kit's `wall`: a field laid at its live tiles and time (`ENERGY_FIELD_GRAPHIC` 0x3956,
  `ENERGY_FIELD_S` 30 s [INFERENCE]), again with `--recast` (not live). **Heat of Battle** (`HOB_S` 30 s after our
  'All Kill' at a player and, `HOB_BY_PETS`, each pet hit on him [INFERENCE]): the gate's menu and a recall refused
  with 1005564. An expired wall is deleted from the client model even out of view (before, the client kept it to its
  24-tile prune and the flight saw a stale field for 95 s in a first run).
- **The replay** (`sim/fight1649.py`, seeds 1-24; level 2's spawns, those near Logan's live tiles of 16:45-16:50
  dropped as cleared, the two live awake shooters; TAZZY's live tiles to 16:50:00.07 then the mage kit; the scenario's
  pets standing in for the harvestman and volt wisp; before = 62d56e2 with this simulator):

  | runner | deaths | through the gate | to the gate s (median) | hits lost (monsters / TAZZY) | lowest under 30 | pets dead / left behind | 'All Kill' at him | TAZZY dead | gate refused in the heat of battle |
  |---|---|---|---|---|---|---|---|---|---|
  | before | 10 | 14 | 46.7 | 4,338 (1,109 / 3,229) | 19 | 0 / 0 | 0 | 0 | 0 |
  | **after** | **0** | **24** | 52.4 | 3,716 (1,669 / 2,047) | 7 | 0 / 4 | 24 | 23 | 8 (each retried) |
  | after, `BLOCKED_KILL_LEFT_S` 30 | 12 | 12 | 42.5 | 3,779 (533 / 3,246) | 16 | 0 / 6 | 0 | 0 | 0 |

  Before, the flight stood or bounced in his spells till the field went (10 dead to him). After, the pets on him kill
  him in 23 of 24 (his potion and heals included) and the walk out waits the 30 s of heat of battle away from him;
  monsters do more of the damage (the shooters on us while the pets are off on him). Holding the pets back unless the
  field outlasts the lock (the strict variant: an energy field never does) is the old flight: 12 dead. Stood 1+ s in
  his sight: 65.4 s over the 24 before, 109.7 after (longer alive; the 'All Kill' aim stands ~1 s). A pet left behind
  at the gate in 4 runs (a guard's fight at the heat of battle's end): accepted (user 2026-11-30: "Leaving pets behind
  when escaping a PK is totally fine if Logan gets out"; docs/PLAN.md).
- **Level 2 batch** (`run.py --scenario tidal_tomb --level 2 --runs 8 --compare --reds 1.2`, this simulator): before
  1 death (seed 7), banked 116.0k an hour, kills 158.4; after 0 deaths, 124.9k, 157.5. No regression.
- **Test:** `test_tidal_blocked_flight` (seeds 1-3: no 'All Kill' and 2 of 3 dead before).

### Tidal Tomb: the bottomfeeder on the teleporter (2026-11-10)

Live 23:01:25 Logan died on level 1 beside its teleporter down: a bottomfeeder stood on (6718, 1984), the step onto it
was refused at 24/25 stamina, and the escape tried the same step twice more while it gripped him (docs/NOTES.md "Tidal
Tomb: dead at the teleporter down, gripped"; the rule in docs/HUNT_LOOP.md "A monster on the teleporter's tile",
"Attacked between tries").

- **The world**: the flying manta's area hit (its animation action 4: a number on each of ours within 2 tiles, every
  7.66 s; 211 of 216 within 2 hit in three captures) is a `burst` (`sweep`) in data/sim/tidal_tomb.json; before, it
  had only its plain swing. The shove rule (a step into a monster's tile below full stamina refused) was already there
  and is what refused the live step.
- **The replay** (`sim/fight2301.py`: the live layout at 23:01:05, the bottomfeeder idle on the tile until Logan stood
  beside it 1.0 s, its two live grips, the manta on him, 24/25 stamina at the tile, a hit at full stamina taking a
  point as live; seeds 1-24; a failed escape leaves him standing 30 s with no runner):

  | runner | stamina potions | deaths | through to level 2 | "no teleport" error | left by a failed escape | lowest hits (median) | damage on Logan |
  |---|---|---|---|---|---|---|---|
  | before (a12cb22) | 15 | 13 (1 in the escape, 12 after it) | 11 | 24 | 12 | 0 | 4,513 |
  | after | 15 | **0** | 24 | 0 | 0 | 100 | 0 |
  | after | none (the fight for the tile) | **0** | 24 | 0 | 0 | 55 | 1,833 |

  With the potions the drink and the shove go through before the bottomfeeder wakes; without them the pets kill it or
  draw it off the tile and the step follows.
- **Batches** (`--seed 17 --others --prior` the main store; before = a12cb22's runner on this simulator):

  | | runs | deaths (runs with a death) | banked an hour | "no teleport" aborts |
  |---|---|---|---|---|
  | level 2, before (`--runs 96 --careers 8`) | 96 | 17 | 153.0k | 0 |
  | level 2, after | 96 | 11 | 156.6k | 0 |
  | level 1, before (`--runs 48 --careers 4`) | 48 | 1 | 126.7k | 0 |
  | level 1, after | 48 | 1 | 126.7k | 0 |

  No death on level 1's walk in on either side and no "no teleport" abort (one run each aborted waiting for the pets at
  6718,1984): the bottomfeeder on the tile is rare in the batches. Level 1 is identical run for run; level 2's runs
  diverge and its 17 -> 11 is within the noise of 96 runs [INFERENCE: what changed there (a hold waited out at a
  teleporter, a shove, the escape's fight) isn't in the summaries].
- **Test:** `test_tele_occupied` (a potion and the shove; no potion and no regen, the pets at it, through; before: "no
  teleport after 3 steps in direction 5").

### Tidal Tomb: the crowd at the teleporter down (2026-11-13)

Live 16:19:15 Logan died beside level 1's teleporter down (6718, 1984) on a level 2 walk in: seven idle monsters by it,
the route through them, the dash into a bottomfeeder's grip (docs/NOTES.md "Tidal Tomb: dead at the teleporter down
among its crowd"). Fix: level 2's command fights the leg (`--fight-via 6718 1984`; the scenario's level 2 `fight_via`).

- **The replay** (`sim/fight1619.py`: the live layout at 16:19:10, all idle, each woken once Logan stood within 3 of it
  0.7 s (live the first manta at 3, the crab at 1, the bottomfeeder 0.7 s beside him with its grip; the scavenger 4-6
  off never), the bottomfeeder's grips every 10.4 s beside him, 22/25 stamina at the teleporter; team phoenix_incubus,
  the default pet_ref [INFERENCE: Clicquot and Borealish live]; seeds 1-24):

  | runner | deaths | through to level 2 | kills | time (median) | lowest hits under 50 | damage on Logan |
  |---|---|---|---|---|---|---|
  | walked (level 2 before 0f612e0: `-- --enter-via 6718 1984`, which drops the level's `--fight-via`) | 23 | 1 | 3 | 7.9 s | 24 | 3,067 |
  | walked, `LEAD_IN` True (the pets first) | 24 | 0 | 6 | 16.3 s | 24 | 3,296 |
  | walked, idle monsters block the dash too (a trial `dash_blocker`) | 23 | 1 | 59 | 32.5 s | 24 | 4,050 |
  | **fought** (the level's own now, `--seconds 900`) | **3** | 21 | 119 | 136.6 s | 13 | 3,469 |

  The stand in the crowd (the dash blocked) dies as the dash does: all seven on him at once. The fought leg pulls them
  a few at a time (front, step-in, stand-off); its 3 deaths came 77-81 s in, "toward a target" walks into the crab and
  the pincer crab with the manta's area hit on him.
- **Level 2 batches** (`--scenario tidal_tomb --level 2 --runs 96 --careers 8 --jobs 14 --seed 17 --others --prior` the
  main store; ~30 game min a run):

  | level 2 | runs with a death | runs with a pet death | damage on Logan / h | kills / h | banked / h | gold lost | runs deprived of oxygen |
  |---|---|---|---|---|---|---|---|
  | walked | 4 | 2 | 499 | 154.0 | 175.6k | 163.8k | 13 |
  | fought | 2 | 1 | 473 | 171.5 | 175.4k | 89.7k | 18 |

  Within a batch's noise at 96 runs (the crowd at the teleporter is rare in them), and no cost: the fought leg's level 1
  kills make up its time.

### Tidal Tomb: the pets first at every wake (2026-11-12)

User 2026-11-11: Logan stands between the pets and a monster when it wakes, and by the south gate's giant pincer crab
"right where it will aggro on him". Runner only (`harness/tamer.py`; the rules in docs/HUNT_LOOP.md "The pets first at
every wake"; where the damage came from, the steps, and what was tried and dropped in docs/NOTES.md "Tidal Tomb level 2:
the pets first at every wake"). The simulator and its scenarios are as at a46a0be.

- **The replay** (`sim/fightcrab.py`: level 2's own layout at seed 1002's 10:13 and 22:40, no live capture; Logan at
  (6927, 2057) on a fought walk to the gate's waypoint (6914, 2060), the crab idle at (6917, 2063), in sight only from
  (6920, 2064), 3 tiles off; seeds 1-24): `--set tamer.FRONT=False` the crab woke on Logan 24 of 24, 2 tiles off, 546
  on him, 6 pinches; with the rule on a pet 24 of 24, nothing on him.
- **Level 2 batches** (`--scenario tidal_tomb --level 2 --runs 144 --seed 1|145 --team phoenix_incubus --json --
  --vet-range 5 --crawl-learn-s 180`, 288 runs a side; monster damage = `player_damage_taken` less
  `player_damage_by.oxygen`):

  | runner | monster damage on Logan / h (by block) | banked / h | runs with a death | pet deaths | kills / h |
  |---|---|---|---|---|---|
  | a46a0be | 1,235 (1,252, 1,218) | 160,730 | 35 (17, 18) | 208 | 162.8 |
  | **the change** | 586 (604, 568) | 160,500 | 20 (13, 7) | 218 | 157.6 |

- **Level 1** (`--runs 96`, the same flags): runs with a death 1 -> 0, monster damage on Logan 468 -> 242 an hour,
  banked 131,789 -> 127,944. **Maus 3** (`--runs 96 --seed 17 --careers 14 --others --eerie --prior` a copy of the main
  store): 4 -> 4, 1,240 -> 1,003, banked 139,824 -> 136,958, no pet death on either side.
- **Tests:** `test_front_gate_crab`, `test_duck`, `test_zoa_dip`, `test_bard_other_on_pets` (two more cases),
  `test_approach_short_of_consort` (with `front`), `test_essence_sim` (`--pull-budget 6`).
- **A batch's noise**: two blocks of 144 level 2 runs of one runner differ by about 35 an hour in this number
  (development seeds 2001-2144 and 3001-3144: 1,114 and 1,271 for a46a0be). A rule worth under ~50 an hour needs both
  blocks, or a hit-by-hit breakdown of what it was meant to remove.

### Tidal Tomb: a frenzyfin's swings from 2 (2026-11-24)

Live 14:22:49 Logan died on level 2 to a frenzyfin swinging from 2 tiles and a toxic zoa's area hit (docs/NOTES.md
"Tidal Tomb level 2: dead to a frenzyfin from 2 tiles"; the rules in docs/HUNT_LOOP.md step 7 and "Pets").

- **Simulator:** `melee_observed.reach` 2 for the frenzyfin, scourgeon and ironscale grouper (measured over 30
  captures, the note in the scenario); a monster with reach 2 now stands where it lands its swings (before it swung
  from 2 and stepped in; live the next swing came from 2 again, unmoved, 26 of 29 for the frenzyfin, 258 of 282 for
  the giant pincer crab). Both sides of the batches below run this world.
- **Tests:** `test_frenzyfin_reach` (the 14:22:47 layout: the frenzyfin 2 off is on us, the target, 'All Kill' at it;
  no peek step toward the zoa) and `test_frenzyfin_on_pet` (14:22:17-32: 'All Kill' at a frenzyfin on AlaFlambe after
  `KILL_AFTER_S`, no drop). Both fail on aec0db7's runner (the zoa kept "on us" by our own swing 14 off, 'All Kill' at
  it; the frenzyfin dropped after 15 s). On that runner the sim's peek was refused anyway ("worse"), not walked as live.
- **Level 2 batches** (`--scenario tidal_tomb --level 2 --compare`, aec0db7's runner with this world against the
  change; `tamer.PET_HIT_KILL` / `tamer.PEEK_ON_US` switch two of the three rules):

  | batch | runner | runs with a death | runs with a pet death | pet deaths | banked / h | damage on Logan / h |
  |---|---|---|---|---|---|---|
  | `--runs 48` | aec0db7 | 1 | 0 | 0 | 161,498 | 333 |
  | `--runs 48` | **change** | 2 | 0 | 0 | 157,071 | 322 |
  | `--runs 144` | aec0db7 | 2 | 1 | 2 | 172,800 | 448 |
  | `--runs 144` | **change** | 6 | 0 | 0 | 168,699 | 416 |
  | `--runs 144 --team phoenix_incubus` | aec0db7 | 11 | 31 | 46 | 166,831 | 465 |
  | `--runs 144 --team phoenix_incubus` | **change** | 3 | 29 | 36 | 176,477 | 496 |
  | `--runs 144 --seed 1 --team phoenix_incubus -- --vet-range 5 --crawl-learn-s 180` | aec0db7 | 4 | 32 | 56 | 176,145 | 484 |
  | same | **change** | 9 | 30 | 46 | 170,431 | 481 |

  The batches can't separate the change from the noise (a 144-run batch's spread is ~5 deaths): 18 -> 20 runs with
  a death over the 480 runs, pet deaths 104 -> 82. Three of the six deaths in the change's default-team 144 were the
  giant pincer crab's pinch (now "on us" from 2: once it took the target and a rejoin walk past it). The simulator's
  guard sends a pet at any monster on a pet (`World._pet_think`), so the live case the on-pet rule is for (the pets
  on guard ignoring a frenzyfin on AlaFlambe) barely happens here; it fired mostly at voidfins and shellpods.
- **The on-pet rule alone** (`--set tamer.PET_HIT_KILL=False` against the change, both with the attackers' reach and
  the peek rule; checked by the parent 2026-11-24 after `test_ossuary_hunt` seed 5 died with the change):

  | batch | `PET_HIT_KILL` | runs with a death | pet deaths | damage on Logan (sum) | banked / h |
  |---|---|---|---|---|---|
  | Tidal Tomb level 2, `--runs 144 --team phoenix_incubus` | off | 5 | 72 | 36,738 | 174,723 |
  | same | **on** | **3** | **36** | 36,902 | 176,477 |
  | Ossuary, `--runs 40 --minutes 10` (seeds 1-40) | off | 6 | 9 | 13,483 | 82,613 |
  | same | **on** | 10 | 4 | 10,769 | 67,669 |
  | Ossuary, seeds 41-80 | off | 8 | 10 | 13,826 | 79,494 |
  | same | **on** | 6 | 8 | 16,015 | 76,147 |

  Kept on. On Tidal Tomb level 2 with the live team, pet deaths halve. On the Ossuary over 80 runs, runs with a death
  went 14 -> 16 (noise at this size) and banked/h 81.0k -> 71.9k, a cost. `test_ossuary_hunt` moved from seed 5 (it
  dies with the rule) to seed 2, which finishes either way. `test_leave_short_of_air` failed from the world change
  alone (a crab standing at 2: seed 1's walk to the gate slower, 5 deprivation hits on Logan; the same on aec0db7's
  runner with this world, 0 with the old one). It now allows deprivation hits in one seed of four, at most 5; every
  seed still goes through alive without looting.

### Tidal Tomb: the ocean bedrock swings from 2 (2026-12-22)

The bedrock's swing (its animation 10) puts its number on one of ours from 2 tiles, not only from 1 with a step's lag
(docs/NIGHTLY_TODO.md bedrock-swing-reach, done 2026-12-22). A replay of captures 20261220_113238 (the Tidal Tomb
stretches of 2026-12-20) and 20261221_124038 / 20261221_154232 (those of 2026-12-21) read each animation 10 with a
number on Logan or a pet within 0.05 s, the tiles between them then and when each last moved:

- 81 swings with a number (all on the pets): 61 from 1, 20 from 2;
- with neither the bedrock nor the one hit moving in the 1 s before: 57 from 1, **10 from 2** (31-45 on FlUOrencePugh;
  the Decide's 10).

`melee_observed."ocean bedrock".reach` is 2 (its `reach_note`): the simulator's bedrock lands its swings from 2 as the
frenzyfin's and the ironscale grouper's do ("Tidal Tomb: a frenzyfin's swings from 2"), and the runner's melee keep-off
from it (`aggro.melee_reach`) is a tile wider. No batch was run with the change on its own; the nightly's Tidal Tomb
batches of 2026-12-22 run with it.

### Tidal Tomb: the nook's idle soulcatcher (2026-11-25)

Live 00:07-00:17 an idle soulcatcher on the stairs south of level 2's arrival nook held the crawl in a back-off loop
(docs/NOTES.md "Tidal Tomb level 2: the arrival nook held by an idle soulcatcher").

- **Test:** `test_back_off_hold_nook`. Logan at (6942, 2007, -45), the pets beside him, the soulcatcher idle at (6944,
  2022, -110), each walk's start 0.4 s as live (the planning time `test_oxygen_leg_past_shooter` measured), 180 s of
  ticks. Before (`tamer.BACK_OFF_HOLD_S` 1e9): 58 back-offs and the soulcatcher still idle at the end. After: 40
  back-offs, then "held 120 s on the hunt level; going on past it", the pets killed it, Logan at 100.
- **Runs** (`--set tamer.BACK_OFF_HOLD_S=1e9` against 120):

  | batch | hold cap | runs with a death | pet deaths | banked / h | kills / h |
  |---|---|---|---|---|---|
  | Tidal Tomb level 2, `--runs 144 --team phoenix_incubus` | off | 3 | 36 | 176,477 | 176.5 |
  | same | **on** | 3 | 39 | 177,302 | 176.9 |
  | Mausoleum, `--runs 96` | off | 1 | 0 | 163,902 | 154.1 |
  | same | **on** | 1 | 0 | 163,902 | 154.1 |

  The cap changes nothing measurable: in the batches no hold reaches 120 s (the Mausoleum's runs are identical).
- **The cap cut to 10 s** (2026-12-12, user: the wait wasted time; docs/PLAN.md "The back-off hold cut to 10 s").
  `test_back_off_hold_nook` at caps 120 / 30 / 10 / 0 s, seeds 1-8 (the test's world, `seed=`): the soulcatcher dead,
  Logan at 100 throughout, pets 87-100 %, the fight over 135-141 / 42-49 / 27-35 / 12-22 s from the start. Runs,
  seeds 49-144 (`--set tamer.BACK_OFF_HOLD_S=10` against 120):

  | batch | hold cap | runs with a death | banked / h (net) | kills / h |
  |---|---|---|---|---|
  | Mausoleum, `--runs 96 --seed 49` | 120 | 13 | 135,445 | 148.8 |
  | same | **10** | 12 | 139,011 | 150.0 |
  | Tidal Tomb level 2, `--level 2 --runs 96 --seed 49` | 120 | 1 | 146,363 | 155.9 |
  | same | **10** | 1 | 144,078 | 155.0 |

  Noise both ways: the simulator's monsters seldom hold the patrol 10 s. Live they did, 110 min of 57.5 h.


### Tidal Tomb level 3: the regroup after two pet deaths at one group (2026-12-19)

Run review hunt-20261218-234847-ee7b finding 2: live 2026-12-19 on level 3 the pets died again and again at a greater
frenzyfin + giant combustive zoa pair (FlUOrencePugh 4 times in 30 s at 00:52, 4 at 01:08-01:09, 2 at 01:51), each
raised pet sent back at once, Logan dipping into the zoa's reach for every channel (the rule: docs/HUNT_LOOP.md "Pets
wiped twice at one group: the regroup").

- **Test:** `test_regroup_after_two_wipes`. The 01:08 layout (the pair held at (7155, 2143) and (7151, 2144), awake on
  ScarletUOhansson; Logan at (7164, 2146)): FlUOrencePugh dies, ScarletUOhansson 10 s later, the pair pacified from
  there. After: "pets wiped twice at the giant combustive zoa, greater frenzyfin in 18 s", Logan 12 off the pair, no
  dip, the first 'All Guard Me' 14 s later with the pets at 92 % and 100 % ("regroup over ...: the pets healed").
  Before (`--set tamer.REGROUP=False`, the runner of HEAD): no fall back (6 off the pair at most), and 'All Guard Me'
  on the raise with both pets at 35 %.
- **Runs** (`--scenario tidal_tomb --runs 16 --minutes 60 --seed 17 --jobs 4 --others --prior harness/data/harness.db
  --compare --area 7047 1906 7257 2223 -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929
  --leave-gate 6897 1992 --leave-via 7161 2221 --vet-range 5`, then `--runs 64` from seeds 17 and 81; before:
  `--set tamer.REGROUP=False`, identical to HEAD's runner, run for run; "no dip only": `--set
  tamer.REGROUP_FALLBACK=False`, the pets left on guard):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | `--runs 16`, seeds 17-32 | before | 4 | 139,305 | 429 | 20 |
  | same | **regroup** | 4 | 136,265 | 406 | 21 |
  | same | no dip only | 3 | 151,850 | 425 | 20 |
  | `--runs 64`, seeds 17-80 | before | 19 | 135,853 | 391 | 80 |
  | same | **regroup** | 19 | 135,050 | 393 | 91 |
  | same | no dip only | 19 | 138,987 | 403 | 93 |
  | `--runs 64`, seeds 81-144 | before | 23 | 129,616 | 462 | 106 |
  | same | **regroup** | 21 | 133,069 | 456 | 105 |
  | same | no dip only | 22 | 132,072 | 453 | 122 |
  | the 128 runs, seeds 17-144 | before | 42 | 132,703 | 427 | 186 |
  | same | **regroup** | 40 | 134,053 | 425 | 196 |
  | same | no dip only | 41 | 135,480 | 428 | 215 |

  Kept on, with the walk (`REGROUP_FALLBACK`): over the 128 runs 2 runs fewer with a death, value an hour +1.0 %,
  damage on Logan the same; on the 16 runs 23 an hour less on Logan, value -2.2 %, deaths the same. All of it is
  within the batches' noise (a 64-run batch moves a few deaths either way with any change downstream of it). The rule
  fired 48 times in 33 of the 128 runs; most ended within seconds (median 5 s): a monster on us 24, a pet hit with a
  monster after it 14 (the simulator's monsters chase the pet they want, so the walk mostly moves the fight 12 tiles
  and splits it), the group dead or out of view 6, the pets healed 4. The no-dip-only variant passes too (more value,
  1 run fewer with a death over 128) with 29 more pet deaths; the walk is the player's reset and kept Logan's damage
  lower on the first batch, so it stays the default.

### Tidal Tomb level 3: the regroup's tile, its walk on and the low raise (2026-12-19)

Run review hunt-20261219-144506-d5fc finding 3: live 15:09:39-48 FlUOrencePugh raised at 26 % and sent straight back
(dead in 5 s), then the regroup walked to (7112, 2045), 12 off an idle drowned buccaneer and 11 off a giant combustive
zoa, and ended 4 s later on "a drowned buccaneer on us" (the rules: docs/HUNT_LOOP.md "Built, off: the regroup's tile
back along our trail, its walk on, and the low raise").

- **Tests** (the live 15:09:44 layout, capture 20261219_115610, the trail up the south passage from the log's routes):
  `test_regroup_trail_clear`: the first walk to (7119, 2067) on our trail, out of the idle buccaneer's shot, then
  "regroup: a drowned buccaneer on us; on further" and two more walks. Before: (7112, 2045), in its shot, and the
  regroup over when the group left the view. `test_regroup_raise_low`: "FlUOrencePugh raised at 29% beside the
  colossal scourgeon, giant kelpdweller, greater frenzyfin", Logan 12+ off them, the first 'All Guard Me' with her at
  80 % ("the pets healed"). Before: 'All Guard Me' 2 s after the raise, her at 33 %.
- **Runs** (the level-3 command of "Tidal Tomb level 3: the regroup after two pet deaths" without `--seed` and `--jobs`,
  `--prior` a frozen copy of the store as in "the loot walk by awake monsters" below; each set back to back on one
  checkout: other sessions' commits at 18:14-18:22 changed the runner between the two 64-run sets):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | `--runs 16`, 17:40 | before | 4 | 128,707 | 450 | 26 |
  | same | `REGROUP_CLEAR` + `REGROUP_ON` | 5 | 120,730 | 475 | 27 |
  | same | the three | 5 | 121,258 | 540 | 31 |
  | `--runs 64`, 17:56 | before | 18 | 135,918 | 378 | 113 |
  | same | `REGROUP_CLEAR` + `REGROUP_ON` | 25 | 127,341 | 338 | 117 |
  | same | `REGROUP_CLEAR` (3 runs lost to MemoryError) | 16 | 134,173 | 334 | 111 |
  | `--runs 64`, 18:38 | before | 17 | 143,806 | 419 | 115 |
  | same | `REGROUP_CLEAR` | 21 | 136,381 | 429 | 111 |
  | same | `REGROUP_CLEAR` + `REGROUP_RAISE` | 22 | 132,940 | 404 | 101 |

  Built, all three off: each set had more runs with a death and less value with them on. The walk on (`REGROUP_ON`)
  is the clearest loss (18 -> 25 of 64): the simulator's monsters chase the pet they want, so the walks drag the fight
  along, the pets on follow and not fighting. A first version walked back and forth through a level-1 corridor's
  group along the trail (seed 15, dead; the walk now never steps within an awake melee monster's swing). The raise's
  regroup lowers the pet deaths (115 -> 101) but costs value.

### Tidal Tomb level 3: the regroup past the zoa's reach (2026-12-19)

Run review hunt-20261219-182310-3522 finding 1: live 19:39:12-25 a giant combustive zoa at (7152, 2144) killed both
pets in 6 s; the regroup walked to (7143, 2132), 12 off it (its scorch reaches 12), ScarletUOhansson on follow 1 off
Logan: its lightning on her -34 on him too, its scorch wound up on her tile, then "stand-off cut short: out of charge
reach: no route within 6 steps from (7144, 2131)" 13 times with no step, the scorch -43, 23/100 (the rules:
docs/HUNT_LOOP.md "The regroup past the casters' reach, apart from the pets").

- **Tests** (the live 19:39 layout, capture 20261219_115610: the zoa held, the giant kelpdweller and colossal pincer crab
  idle to the west): `test_regroup_reach`: "regroup: to (7142, 2131), 13+ off the giant combustive zoa, out of every
  awake caster's sight". Before: (7143, 2132), 12 off, as live. `test_regroup_apart`: once FlUOrencePugh is raised,
  "... in the reach of the awake giant combustive zoa beside us on follow: 'All Stay'", then "regroup: 4+ off the pets
  for the giant combustive zoa's hits on them: to (7143, 2129), 3 step(s)", Logan 4 off them. Before: the stand-off's
  "no clear tile within 6 steps; to (7149, 2129)" with the pets following, 1 off him to the end, as live.
  `test_standoff_scorch_hit_only` (19:39:17, the wind-up on (7143, 2133)): "stand-off: no tile within 6 steps out of
  every area hit's reach; off the scorch on (7143, 2133) alone", 4 off it at once. Before: "no route within 6 steps"
  every tick, 2 off, as live.
- **Runs** (the level-3 command of "the regroup after two pet deaths" without `--seed` and `--jobs`, `--prior` a frozen
  copy of the store (`VACUUM INTO`, 38 s; the backup API restarts on every write of the live run and crawled at 1 MB/s),
  every batch from a copy of `harness/` taken at 21:26 (other sessions edited tamer.py, world.py and tidal_tomb.json
  during the first set; the copy's runs with the rules off matched the tree's run for run). `--set tamer.<switch>=True`
  on the runner where all three were off; the live-like batch: `--level 3 --at-hunt --runs 32 --seed 17 --minutes 60
  --others -- --vet-range 5`):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | `--runs 16`, seeds 1-16 | before | 5 | 144,900 | 421 | 30 |
  | same | `REGROUP_REACH` | 4 | 153,853 | 391 | 32 |
  | same | `REGROUP_APART` | 4 | 151,492 | 387 | 28 |
  | same | **both** | 3 | 156,067 | 360 | 30 |
  | same | `STANDOFF_HIT_ONLY` | 6 | 130,057 | 393 | 38 |
  | `--runs 16 --seed 81` | before | 4 | 162,613 | 441 | 26 |
  | same | `REGROUP_REACH` | 3 | 170,877 | 442 | 25 |
  | same | `REGROUP_APART` | 4 | 162,613 | 441 | 26 |
  | same | **both** | 3 | 170,877 | 442 | 25 |
  | same | `STANDOFF_HIT_ONLY` | 5 | 156,890 | 416 | 22 |
  | live-like, 32 runs | before | 1 | 181,050 | 573 | 16 |
  | same | **both** | 1 | 181,543 | 574 | 14 |
  | same | `STANDOFF_HIT_ONLY` | 1 | 181,050 | 573 | 16 |

  Both regroup rules on: over the two 16-run sets 9 -> 6 runs with a death, value an hour +7.7 % and +5.1 %, damage on
  Logan 61 an hour less and the same; the giant combustive zoa's damage on Logan 95 -> 79 and 110 -> 101 an hour. The
  live-like batch: deaths the same, value +0.3 %, 2 pet deaths fewer. Kept on, both. The regroup fired 9, 3 and 5
  times in those batches, the 'All Stay' 3 times (the second set's apart batch never met a zoa in a regroup). The
  hit-only fallback fired 40, 4 and 1 times, with 1 run more with a death in each 16-run set, both at level 2's gate
  pocket by an ocean bedrock long after its first firing (seed 90: once, at a dungeon-nest crab's dig on level 1 at
  2:13, the death at 53:01): built, off then; on since 2026-12-24 with the astral mark (docs/HUNT_LOOP.md "The astral zoas' burst the same").

### Tidal Tomb level 3: no 'All Follow Me' for the pets, the leave held (2026-12-20)

Live hunt-20261220-115911-f669 12:20:22-12:21:49 on level 3 (docs/NOTES.md "Tidal Tomb level 3: 1 hit with the pets on
follow"): the ghost's and five regroups' 'All Follow Me' pulled the pets off a giant toxic zoa and a greater voidfin, a
greater frenzyfin walked in on Logan with the pets on follow (100 -> 1), and the hits leave said 'All Follow Me' with it
2 off. The user (knowledge #17409): a dead pet returns to its owner by itself; keep the live pets fighting, channel,
'All Guard Me' on the raise. Four changes (docs/HUNT_LOOP.md "A dead pet is vetted back", "Pets wiped twice at one
group: no dip", "Pet commands said by hand", "A survival leave with a melee monster on Logan"): no command at a death
and 'All Guard Me' at each raise (`Team.guard_raised`); the regroup's walk and its five refinements removed, its no-dip
kept (`NO_DIP_WIPED`); the leave held while the pets fight a melee monster on Logan (`LEAVE_HOLD`); commands typed in the
client recognised from the server's echo of our speech (`Team.heard_command`; the simulator now echoes the player's
speech, `World._speech`, as the server does).

- **Tests**: `test_pet_res` (no 'All Follow Me' at the death, the ghost raised), `test_guard_after_res`,
  `test_no_dip_after_two_wipes` (the 2026-12-19 pair: no 'All Follow Me', Logan within 11 of it, no dip till "dips
  again after", 'All Guard Me' within a tick of each raise), `test_leave_hold_melee` (the live 12:21:37 layout: "holding
  the leave (hits 37/100 below 50%): the greater frenzyfin ... 2 off", no 'All Follow Me' and no LEAVING while it
  swings, "leave held 11 s: nothing on us now; leaving" at its death), `test_hand_command`, `test_hand_guard_stops_leave`.
  The regroup's tests (`test_regroup_after_two_wipes`, `_trail_clear`, `_raise_low`, `_reach`, `_apart`) are gone with it.
- **Runs**, each side from a copy of `harness/` (before: the tree at 12:41 with another session's uncommitted
  `PROVOKE_ON_PETS` in it, identical to the after copy but for these changes), `--prior` a frozen copy of the store.
  Level 3 live-like: `--scenario tidal_tomb --level 3 --at-hunt --runs 64 --seed 17 --minutes 60 --others -- --vet-range
  5`. The trip from home: the level-3 command of "Tidal Tomb level 3: the regroup after two pet deaths" with `--runs 64
  --seed 17`:

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths | 'All Follow Me' said |
  |---|---|---|---|---|---|---|
  | level 3 at the hunt, 64 runs | before | 7 | 168,249 | 655 | 93 | 400 |
  | same | **after** | 5 | 179,043 | 627 | 124 | 337 |
  | trip from home, 64 runs | before | 23 | 137,072 | 416 | 114 | 1,355 |
  | same | **after** | 17 | 136,808 | 361 | 120 | 1,257 |

  Kept (AGENTS.md: Logan's deaths and the value decide): runs with a Logan death 7 -> 5 and 23 -> 17, damage on Logan
  -4 % and -13 % an hour, value +6.4 % and -0.2 % (paired per seed +6,602 +- 9,309 and +3,385 +- 10,902 an hour: noise).
  Pet deaths 93 -> 124 and 114 -> 120 (the pets fight on instead of being walked out). The regroup had fired 21 and 25
  times before; the no dip fired 24 and 28 times after, the leave hold 8 and 8. The trip batch's 8 holds came in 5 runs
  (its rerun with `--log`, the same deaths seed for seed): seeds 30 and 31 "leave held 2-3 s: nothing on us now;
  leaving" (seed 31 four "holding" lines in 10 s, a pet's hits flickering round --pet-leave-at); seed 51 healed past
  the leave rule during it, no leave; seeds 72 and 78 began the tick Logan died to a greater frenzyfin at 14 and 6 hits
  (deaths in the before batch too, seed 72 at the same second and tile).

### Tidal Tomb level 2: the loot walk by awake monsters (2026-12-19)

Run review hunt-20261219-144506-d5fc finding 4: live 15:02:20-27 "to the corpse: looting from (6842, 2087)" walked 10
steps 1 off a frenzyfin in war mode no pet fought, to a tile 3 off a war-mode drowned mariner 20 z below it that our
sight model had blind; -23, -15 from the frenzyfin, -23 from the mariner's cast, 100 -> 39 (the rules: docs/HUNT_LOOP.md
"Out of every awake caster's and shooter's shot ... And no walk by a monster in war mode no pet fights").

- **Test:** `test_loot_walk_awake`, the live layout (capture 20261219_115610): Logan at (6833, 2083, -18),
  FlUOrencePugh beside him, the frenzyfin in war mode at (6836, 2082) on nobody, the mariner at (6845, 2089, -68) on
  ScarletUOhansson, the astral zoa's corpse at (6843, 2089). After: a wait and 'All Kill' at the frenzyfin, both pets
  on it; with the frenzyfin gone, "lies in the shot of the awake drowned mariner". Before: "looting from (6842, 2087)"
  both times.
- **Runs** (`--scenario tidal_tomb --level 2 --runs 16 --compare --minutes 60 --others --prior <prior.db> -- --vet-range
  5`, each rule on and off by `--set tamer.LOOT_SHOT_ALL=…`, `--set tamer.LOOT_PAST_AWAKE=…`). **The prior is a copy of
  harness/data/harness.db taken before the batches** (sqlite3's backup API, 11 GB): the live Aegis Keep run writes to
  the store (its hunt rows seed the crawl's priors and the result cache's key), and other sessions commit runner changes
  meanwhile. The same switches gave 1 run with a death at 17:29 and 4 at 17:37 on level 3 with `--prior
  harness/data/harness.db` and a commit between; compare on and off back to back on the copy, and check `git log`
  between them.

  | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|
  | both off (the runner before) | 1 | 149,694 | 375 | 2 |
  | `LOOT_SHOT_ALL` | 0 | 154,818 | 396 | 3 |
  | `LOOT_PAST_AWAKE` | 0 | 155,799 | 383 | 2 |
  | **both** | 1 | 150,872 | 351 | 2 |
  | again at 19:00 on the checkout of then: both off | 1 | 150,621 | 354 | 1 |
  | same: **both** | 1 | 149,895 | 307 | 0 |

  Both on: deaths the same (at 17:45 seed 4's at 57:50, a patrol by a voidfin and a drowned mariner, no loot walk;
  seed 5's of the runner before is gone), value an hour +0.8 % and -0.5 %, damage on Logan 24 and 47 an hour less.
  Each alone passes too (no death, value +3-4 %, damage +8-21). Kept on, both.

### Tidal Tomb: no loot walk off the hurt pets, a patrol refusal holds (2026-12-19, built, off)

Run review hunt-20261219-203304-a3c8 finding 2: live 21:14:10-24 on level 2 "to the corpse: looting from (6890,
2014)" walked 15 steps and looted 8 s with FlUOrencePugh at 57 % in war mode on a woken lighthouse shellpod, the pets 16
off by the end; she died at 21:14:36 and the wipe killed Logan. At 21:13:07 'All Patrol' went at a drowned mariner 6 s
after the patrol at the combustive zoa was refused for the idle scourgeon's eyes, the pets 11 off; the scourgeon came
on Logan alone. The rules: docs/HUNT_LOOP.md "And no loot away from the pets while they fight hurt" (`LOOT_PETS_CLEAR`)
and "Such a refusal holds for every monster until its cause changes" (`PATROL_HOLD`).

- **Tests:** the capture's layouts (20261219_115610). `test_loot_walk_pets_fighting`: Logan at (6875, 2029, -90), both
  pets 2 off in war mode, FlUOrencePugh at 57 %, the lighthouse shellpod in war mode on her, the biolumen shellpod's
  corpse at (6890, 2012). Off: "looting from (6890, 2014) ... route 15 steps", as live. On: no walk, the corpse kept;
  with her healed or the shellpod dead, the walk. `test_patrol_refusal_holds`: the 21:13:07 room. Off: "'All Patrol' to
  (6886, 2025), 3 from the drowned mariner", as live. On: "no 'All Patrol' at the combustive zoa ... the idle
  scourgeon"; with the zoa dead the hold ends and the patrol goes.
- **Runs** (16 runs a set, `--minutes 60 --others --prior <the 20:45 copy of harness.db> -- --vet-range 5`; level 3 as
  docs/OVERSEER.md's TT3 command). Every pair ran back to back from a copy of the checkout (c5b79d3 plus the working
  tree), so other sessions' edits could not move the code between off and on. On means both switches unless named.

  | set | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | level 3, seed 1 | off | 3 | 132,548 | 426 | 28 |
  | | on | 5 | 151,923 | 381 | 32 |
  | | `LOOT_PETS_CLEAR` alone | 6 | 139,186 | 400 | 31 |
  | | `PATROL_HOLD` alone | 3 | 142,038 | 411 | 32 |
  | level 3, seed 17 | off | 6 | 130,785 | 386 | 26 |
  | | on | 3 | 133,302 | 328 | 26 |
  | level 2, seed 1 | off | 0 | 154,180 | 369 | 3 |
  | | on | 0 | 156,087 | 400 | 4 |
  | level 2, seed 17 | off | 0 | 157,285 | 371 | 0 |
  | | on | 1 | 154,328 | 452 | 4 |
  | | `LOOT_PETS_CLEAR` alone | 0 | 156,959 | 457 | 2 |
  | | `PATROL_HOLD` alone | 1 | 153,082 | 483 | 4 |
  | level 2, seed 33 | off | 0 | 155,640 | 308 | 1 |
  | | on | 1 | 149,649 | 429 | 4 |
  | level 2, seed 49 | off | 2 | 147,402 | 453 | 6 |
  | | on | 2 | 143,497 | 438 | 4 |

  Pooled: level 3 has 9 -> 8 runs with a death, value an hour +8 % and damage on Logan 406 -> 355 an hour. Level 2 has
  2 -> 4 runs with a death, value an hour -1.8 % and damage on Logan 375 -> 430 an hour. So both are **built, off**.
  The holds are rare (0-13 holds a run on level 3), and most deaths either way come in the last minutes, on the leave
  for low vet supplies. Level 2 seed 23's death with `PATROL_HOLD` came after the patrol at a soulcatcher was held for
  an idle astral zoa's eyes. The crawl then patrolled 61 steps on and walked 31 steps back to a corpse past the awake
  soulcatcher and zoa. The hold sends the crawl's walk where the pets would have gone, with Logan on it.
- **`PATROL_HOLD` on since the nightly 2026-12-24**: live its patrol after a refusal ended in a fight at the refused
  monster 8 of 13, 7 of 12, 7 of 10 and 5 of 6 times (docs/NIGHTLY_TODO.md `loot-pets-clear-live`), the last one with
  three pet deaths. New batches, off -> on, both with `PATROL_EYE_KEEP_S`, same seeds from 17 on: level 2 (32 runs)
  runs with a death 0 -> 0, value 251,933 -> 253,901 an hour, damage on Logan 5,867 -> 4,872; level 3 (48 runs) 13 -> 12,
  302,101 -> 308,029, 14,432 -> 14,990, pet deaths 9.1 -> 8.7 an hour. With the 16-run sets of it alone above, 16 -> 16
  runs with a death in 112. `LOOT_PETS_CLEAR` stays off: a pet died within 30 s of 2 of 431 loot walks.

### Tidal Tomb: room in the pack for one kill's gold (2026-12-19)

Run review hunt-20261219-130056-6097 finding 2: live 13:11 on level 3 the pack stood at 437/450 under V\* 102,780 gp,
and a greater razorfin's ~2,900 gold stayed on its corpse before the weight leave; live 13:48-13:50
(hunt-20261219-133617-976d) at 413/450 five corpses on the way out were skipped whole. The rules: docs/HUNT_LOOP.md
"Room for one kill's gold" (the leave once the room left is under `hunt_return.GOLD_PILE_Q` of the place's piles, V\*
capped at the pack) and the corpses short of the limit still looted for their items.

- **The level 3 command of "Running"** (from home, `--runs 16 --minutes 60 --seed 17 --others --prior` the main store,
  `PACK_WEIGHT=(100,450)`, RESUPPLY 140/45, `--vet-range 5`): runs with a death 9 -> 6, banked an hour 93.5k -> 98.5k,
  pet deaths 23 -> 25, leaves "no room for gold" 29 -> 31 (the corpses' loot past a pile without room alone: with the
  leave rule only, before and after were identical run for run). The leave rule never fires there: the simulator's
  walk through levels 1-2 fills the pack before level 3 (seed 19's visits there added 0 gold), and `--prior` brings
  only rows older than `EPOCH` (2026-10-21), so no level-3 piles for `gold_pile`. Live arrives at level 3 with ~12k.
- **Live-like** (`--level 3 --at-hunt`, one trip from an empty pack, `--runs 32 --minutes 60 --seed 17 --others`, the
  same PACK_WEIGHT, RESUPPLY and `--vet-range 5`; `--prior` a scratch store: run.py `read_prior`'s rows of the main store
  plus its 98 level-3 `loot` events (within 120 of (7162, 2221)) moved to 2026-10-20, so the first visit knows the level's
  piles as live does; before = HEAD 69d6fad from a worktree):

  | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths | kills / h | leaves: no room for gold / one kill's room / V\* |
  |---|---|---|---|---|---|---|
  | before | 3 | 105,180 | 640 | 18 | 87.9 | 30 / - / 0 (1 pack full) |
  | **after** | 1 | 118,441 | 589 | 16 | 90.5 | 10 / 18 / 3 |

  Gold a weight trip 32.4k -> 33.7k in 17.2 -> 16.8 min. The scenario's level-3 corpses carry no loot items, so the
  items now taken from corpses whose gold found no room don't show here.
- **2026-12-21 (nightly):** `GOLD_PILE_Q` 0.75 -> 0.9: live 2026-12-20/21 (TT and Aegis) "no room for gold coin" on 18
  of 22 full-pack visits, more than the one in three docs/NIGHTLY_TODO.md's gold-room-quantile allowed; no batch.
  `GOLD_ROOM_HOME_KILLS` 0.02 -> 0.07: live TT 3 2026-12-20, 64 kills on 1,324 route steps past `HOME_R` of 11
  gold-room leaves (0.048), raised by half for "no room for gold coin" on 12 of 15 such visits (gold-room-home-kills);
  no batch.
- **Tests:** test_loop_hunt.py `gold_room_leave` (that run's 11 level-3 piles, at `GOLD_PILE_Q` 0.9: 3,048 gold, 31
  stones kept, no leave at 409/450, home at 437/450, V\* capped at 28,900 from 120 stones; none with `--xp-farm` or
  `--gold-reserve`) and
  `gold_no_room` (435/450: the next corpse still opened).
- **The way home's kills** (live hunt-20261219-144506-d5fc 15:10-15:15 on 57ab6e0: past the gold-room leave inside an
  oxygen leg's loot, the leg and the hunt home after it killed ten more, seven piles left; docs/HUNT_LOOP.md "The way
  home's kills"). The live-like batch above, `--runs 96` from seeds 17 and 113 (192 runs), the runner of 57ab6e0 plus
  the uncommitted work of the day from a snapshot worktree, each rule by `--set` (`GOLD_ROOM_HOME_KILLS=0.02`,
  `OXY_WEIGHT_BAIL=True`, `HOME_WEIGHT_RUSH=True`):

  | rules | runs with a death | value banked / h | damage on Logan / h | pet deaths | min a trip | leaves "no room for gold" / gold room | hunts home / rushed | legs / stopped for the gate |
  |---|---|---|---|---|---|---|---|---|
  | none | 9 | 113,259 | 621 | 84 | 17.1 | 97 / 79 | 100 / - | 179 / - |
  | room for the way home + the leg's stop | 7 | 120,291 | 603 | 75 | 16.2 | 59 / 113 | 126 / - | 128 / 38 |
  | **all three** | 7 | 120,193 | 580 | 68 | 16.2 | 53 / 119 | 123 / 89 | 128 / 36 |

  Each rule alone against none, seeds 17-112: room for the way home runs with a death 4 against 3, value +4.7 %; the
  leg's stop and the rush (a first set of the same seeds, none 4 deaths) 4 and 3 deaths, value -0.2 % and -1.8 %,
  within the noise. Shipped on, all three: together they pass where each alone doesn't clearly.
  The first batch with room for the way home had 3 of 64 runs at `--timeout`: the hunt home's reason lapsed as the
  steps shrank and hunt_home was never asked again (`loot_home` since; test_crawl `test_hunt_home`).
- **Tests:** test_loop_hunt.py `gold_room_leave` (350/450 228 steps off: home, 95 stones kept; 100 steps off: not yet),
  test_sim.py `test_oxygen_weight_bail` (425/450 on a leg, the gate inside the air: the leg stops, the leave for air;
  off: the refill first; 640 s under water: the refill first), test_crawl.py `test_rush` (no seek rushing home) and
  `test_hunt_home` (the lapsed reason still leaves inside `HOME_R`).

### Tidal Tomb level 3: the bard step and the cover at a held giant zoa (2026-12-19)

Run review hunt-20261219-130056-6097 finding 1: live 13:05:59 Logan stood 14 off a giant astral zoa, out of its
sight, the pets on it at 88 and 83 %; the bard step walked him into its sight 10 off for a Discordance, and the
cover, bound to 4 of the pets standing on the zoa, walked him 6 tiles nearer it: -36 and -35 there (43 % of the run's
damage). The rules: docs/HUNT_LOOP.md ("Never into a held burst caster's sight for a song", "Out the far way from a
shooter the pets stand on").

- **Test:** `test_bard_step_held_zoa`, the live tiles (the zoa at (7165, 2184), the pets on it at (7165, 2185) and
  (7164, 2185)). The simulator replays both live walks with the rules off: "giant astral zoa ... out of our sight:
  stepping to (7166, 2194)", then from there "cover: the giant astral zoa shoots us here; to (7161, 2189), 6 steps",
  5 off it. With `tamer.BARD_STEP_HELD` no step ("the tiles within 4 steps that see it are in the shot of the giant
  astral zoa the pets hold (every pet at 75 %+)"); with `tamer.COVER_NO_NEARER` the cover to (7167, 2197), 13 off it,
  out of its sight, "(the pets on it: out the far way, not held by the pets)".
- **Can the simulator turn the zoa onto Logan after a Discordance from in its sight?** No. `World._act` gives a bard
  act threat only while no pet has hurt the monster, so a held zoa never turns. What the simulator does have: the
  giant zoas' single spell goes at Logan instead of the pet at `SHOT_AT_PLAYER_P` 0.2 when he stands in its sight
  within its range (no `at_player_p` for them in tidal_tomb.json; the plain zoas' 0.03). Settling it is
  docs/NIGHTLY_TODO.md `giant-zoa-discord-aggro`.
- **Runs** (`--scenario tidal_tomb --area 7047 1906 7257 2223 --runs 16 --minutes 60 --seed 17 --others --prior
  harness/data/harness.db --compare -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929 --leave-gate
  6897 1992 --leave-via 7161 2221 --vet-range 5`, then `--runs 64 --seed 33`. "before": both rules off with `--set`,
  the runner of HEAD run for run, the same numbers as the regroup's 16 runs above):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | `--runs 16`, seeds 17-32 | before | 4 | 136,265 | 406 | 21 |
  | same | bard step rule only | 5 | 130,569 | 373 | 21 |
  | same | **cover rule only** | 5 | 146,200 | 466 | 26 |
  | same | both | 6 | 125,214 | 376 | 21 |
  | `--runs 64`, seeds 33-96 | before | 21 | 129,385 | 351 | 74 |
  | same | bard step rule only | 19 | 129,516 | 402 | 80 |
  | same | **cover rule only** | 19 | 133,405 | 380 | 77 |
  | same | both | 19 | 132,743 | 416 | 80 |
  | the 80 runs, seeds 17-96 | before | 25 | 130,761 | 362 | 95 |
  | same | bard step rule only | 24 | 129,727 | 396 | 101 |
  | same | **cover rule only** | 24 | 135,964 | 397 | 103 |
  | same | both | 25 | 131,237 | 408 | 101 |

  (the 80-run rows: the two batches weighted by their runs.) Kept: the cover rule (1 run fewer with a death, value an
  hour +4.0 %, damage on Logan +35 an hour, 8 pet deaths more). It fires rarely (logged runs: seed 33 once in 75 min, a
  drowned mariner the pets stood on; seed 41 twice in 46 min, a giant combustive and a giant toxic zoa), so most of
  the spread is the batches' noise. The bard step rule is built and off:
  with no turn of a held zoa onto Logan the simulator only sees the songs it loses (kills unbarded 12.2 -> 14.5 % on
  the 16 runs), value -0.8 % and damage +34 an hour over the 80 runs.
- **Before the narrowing** (first build, kept off): the cover never to a tile nearer any shooter that saw us, and the
  pets' bound dropped whenever the tiles by them were all nearer (the pets well). It broke `test_cover_by_pets` (the
  23:37 calamities: a walk 7 off the pets at full hits) and the burning ash tree's `COVER_STILL_X` test, and the 16
  runs had 9 with a death (4 before). Now it only replaces a cover tile by the pets that is nearer a shooter the pets
  stand on.

### Tidal Tomb: the walk back to the pets out of a zoa's shot (2026-12-19)

Run review hunt-20261219-133617-976d finding 3: live 13:40:28 "back to ScarletUOhansson at (6852, 2059) (10 tiles)"
took Logan from 13 off an awake combustive zoa, out of its shot, to (6853, 2059), 5 off it and 1 off her: its scorch
-34 (knowledge #17375). The rule: docs/HUNT_LOOP.md "Back to the pets out of a shooter's shot" (`tamer.REJOIN_SHOT`).

- **Test:** `test_rejoin_shot_zoa`, the live tiles (the zoa at (6849, 2054), Logan at (6862, 2066), the pet 4 on
  from Logan's live end tile, (6850, 2057), where the walk that keeps within 4 of a moving pet had her). Our map has
  Logan's start at the end of the zoa's line of sight through the gap. Without the rule the walk ends at (6854,
  2061), in its shot; with it at (6853, 2061), out of its sight and the area hits, by a 9-step route round its line.
  The pets 2 off the zoa (no tile within 4 out of it): held where he stands, 'All Follow Me' after 10 s with no fight
  of theirs or at once for a leave; a pet below `--pet-leave-at`: the old walk.
- **First build, not kept:** 'All Follow Me' at once whenever no tile was out of the shot. Level 3 16 runs: runs with
  a death 4 -> 5, damage on Logan 314 -> 426 an hour. The logs showed it calling the pets off a zoa they had just been
  patrolled onto or were fighting (a colossal pincer crab on Logan meanwhile), the zoa's area hits coming along with
  them. Now it holds while they fight and calls only after 10 s with no fight of theirs, or for a leave.
- **Noise:** the same runner and seeds gave value 116,963 and 135,724 an hour in two 16-run batches (the threads'
  timing), so only the 80-run totals below mean much.
- **Runs** (level 3: `--scenario tidal_tomb --area 7047 1906 7257 2223 --minutes 60 --others --prior
  harness/data/harness.db --compare -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929 --leave-gate
  6897 1992 --leave-via 7161 2221 --vet-range 5`, `--runs 16 --seed 17` and `--runs 64 --seed 33`; level 2:
  `--scenario tidal_tomb --level 2 --runs 48 --seed 1 --minutes 60 --others --prior harness/data/harness.db --compare
  -- --vet-range 5`; "before" `--set tamer.REJOIN_SHOT=False`; per hour weighted by game hours):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | level 3, seeds 17-32 | before | 5 | 126,991 | 489 | 30 |
  | same | after | 4 | 135,681 | 440 | 29 |
  | level 3, seeds 33-96 | before | 28 | 107,117 | 403 | 104 |
  | same | after | 21 | 132,927 | 386 | 104 |
  | **level 3, the 80 runs** | before | 33 | 111,003 | 419 | 134 |
  | same | **after** | 25 | 133,467 | 396 | 133 |
  | level 2, seeds 1-48 | before | 3 | 150,874 | 435 | 10 |
  | same | after | 0 | 154,172 | 428 | 5 |

  Kept. It fires about once an hour (level 3, 76 h: 33 walks to a tile out of the shot, 35 holds; level 2, 50 h: 10
  walks, 33 holds, 4 calls after a hold), so much of the spread is the batches' noise; every row goes the same way.
- **The dip's margin** (`tamer.DIP_MARGIN`, the same finding's 13:44:41-43: "dip: (7155, 2137), ..., 5 from
  ScarletUOhansson, FlUOrencePugh", the pets moved, "vet supplies: too far from every pet at the finish").
  `test_dip_margin_zoa` replays the live dip to the tile (7155, 2137), 4 steps, 1.2 s, 5 off; with the margin
  (7156, 2138), 5 steps, 4 off, still in reach after a step of theirs. The same batches, REJOIN_SHOT on, "before"
  `--set tamer.DIP_MARGIN=False`:

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths | channels lost after a dip |
  |---|---|---|---|---|---|---|
  | level 3, the 80 runs | before | 25 | 132,210 | 382 | 123 | 21 of 384 (seeds 33-96) |
  | same | margin | 23 | 140,112 | 409 | 121 | 20 of 426 |
  | level 2, seeds 1-48 | before | 0 | 154,987 | 408 | 5 | 7 of 73 |
  | same | margin | 6 | 141,884 | 458 | 14 | 5 of 84 |

  ("channels lost after a dip": the channel outcome after each "dip:" line, "too far from every pet at the finish"
  against a "vet supplies (" line, read from the runs' logs.) Built, off: a few fewer channels lost after a dip
  (28 of 457 -> 25 of 510), but 4 more runs with a death over the two levels and more damage on Logan on both (the
  tile a step deeper in the zoas' far reach, and more dips). Whether live pets step off in the dip's last second
  more often than the simulator's is for docs/NIGHTLY_TODO.md `dip-edge-lost`.

### Tidal Tomb: the transit walks (2026-12-19)

Run review hunt-20261219-133617-976d findings 1 and 2: 63 % of the run's damage on Logan came on the walks between
levels, not in its fights. Live 13:37:21-31 the walk to level 1's teleporter (6609, 2060) went on past a pincer crab
awake 1 off Logan onto an idle bottomfeeder in the corridor north of (6646, 2026) that gripped and fed on him (the pets
on follow behind); 13:51:08-27 the flight from a red at level 3's teleporter, the red left a level up, roped 4 off an
awake ironscale grouper closing in ("281 -> 282 tiles from the nearest hostile player") and walked on into it and an
ocean bedrock, the pets on follow: 103 on Logan in 15 s. The rules (docs/HUNT_LOOP.md "The transit walks: the pets
first (built, off)") are built behind switches, **all off**: the batches below don't support them.

- **Tests on the live tiles** (capture 20261219_115610), each setting its switches on: `test_tidal_transit_pets_first`
  (`WALK_IN_COMING`, `LEAD_IN`, `LEAD_KILL`; seeds 1-4): the pincer crab took a pet first in 4 of 4 (Logan in 4 of 4
  with them off), the bottomfeeder a pet in 4 of 4 (Logan in 3), 0 of their hits on Logan (60). The bottomfeeder's
  lead found no step-back tile (the pets on follow trail Logan, out of its range while he is in it) and walked on
  into it until `LEAD_KILL` sent the pets from where the walk stopped. Over seeds 1-8 all of the layout's damage on
  Logan 155 -> 86. `test_tidal_flight_guard` (`FLIGHT_GUARD`, `FLEE_FORGET`, `ROPE_AWAKE_CLOSE_R` 12; seeds 1-8): the
  grouper and the bedrock 602 -> 425 on Logan, both pets through the gate with him in each. Two first builds lost the
  pets: on guard they stayed on their fight while a rope jumped Logan 9 tiles on, 'All Follow Me' from 17 tiles unheard
  (tamer.COMMAND_R 12), through the gate without them 8 of 8; hence no rope while guarding, the follow before a pet is
  10 off (`FLIGHT_GUARD_LEASH`) and the wait for them beside the gate (`FLIGHT_REGROUP_S`). A pause before guarding
  again after a follow raised Logan's damage (437 -> 531): kept without.
- **Level 3 batches** (`--scenario tidal_tomb --area 7047 1906 7257 2223 --minutes 60 --others --prior
  harness/data/harness.db --compare -- --enter-via 6609 2060 --enter-via 6884 1929 --fight-via 6884 1929 --leave-gate
  6897 1992 --leave-via 7161 2221 --vet-range 5`; "before" the switches off, the arms on with `--set`):

  | seeds | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | 17-32 | before | 6 | 134,051 | 450 | 21 |
  | 17-32 | the coming stop (+ flight) | 3 | 149,042 | 330 | 21 |
  | 17-32 | all (coming, leads, the leads' 'All Kill', flight) | 2 | 140,942 | 388 | 16 |
  | 33-96 | before | 15 | 140,731 | 371 | 77 |
  | 33-96 | the coming stop (+ flight) | 20 | 130,292 | 358 | 100 |
  | 33-96 | all | 21 | 140,033 | 388 | 104 |
  | 97-160 | before | 14 | 139,197 | 372 | 88 |
  | 97-160 | the coming stop (+ flight) | 19 | 128,607 | 383 | 85 |
  | 97-160 | all | 18 | 141,005 | 371 | 102 |
  | the 144 | before | 35 | 139,307 | 380 | 186 |
  | the 144 | the coming stop (+ flight) | 42 | 131,627 | 366 | 206 |
  | the 144 | all | 41 | 140,566 | 380 | 222 |

  (the 144-run rows weighted by runs; without reds the flight rules never act.) Both arms add 6-7 runs with a death,
  more than the ~5 between two blocks; not kept. The first build also had the leads and the coming stop on a planned
  leave's `--leave-via` legs (level 3 to its teleporter): 9 of the 64 runs of seeds 33-96 died on a supplies leave
  (1 before), 25 runs with a death; those legs keep today's walk since. Level 2 (`--level 2 --runs 48 --seed 17
  --others --prior harness/data/harness.db -- --vet-range 5`, that first build): 2 -> 2 runs with a death, value
  143,277 -> 143,215 an hour, damage 331 -> 336, pet deaths 3 -> 4.
- **Red batches** (the level 3 command with `--reds 1.2 --runs 32`, the flight rules only): seeds 17-48 11 -> 17 runs
  with a death, value 152,294 -> 98,075 an hour; seeds 49-80 20 -> 18, 116,926 -> 114,375. The deaths in a red
  flight are 8 -> 8 over the 64; the rest is the crawl's spread. The simulator's reds mostly follow through the
  teleporter or meet us on level 2, so the case of the live run (the red left a level up) is rare in it and the
  batch can't judge the rules: docs/NIGHTLY_TODO.md `flight-guard-a-level-down`.

### Tidal Tomb: level 1's leg pets first (2026-12-19)

Run review hunt-20261219-182310-3522 finding 2 (and hunt-20261219-203304-a3c8 finding 5, hunt-20261219-211737-e1ca
findings 1-2): each walk across level 1 to the teleporter (6609, 2060), Logan in front on 'All Follow Me', woke the same
spawn on him: the oozing noughtilus beside (6644, 2050) and the corridor nest of a dungeon-nest crab, a bottomfeeder and
pincer crabs at (6640-6646, 2018-2037). Live that leg was 765 s of the 18:23 run's 6486 s in the dungeon and ~660 of its
1908 on Logan; 20:49:37 100 -> 20 in 5 s; 21:20:48 all 94 of that run's. The rules of "the transit walks" above, on
this leg alone: `loop_hunt.PETS_FIRST_VIA = ((6609, 2060),)` (docs/HUNT_LOOP.md "The transit walks: the pets first").

- **New counts** (`World._transit`, run.py `player_damage_off` and `off_s`): Logan's damage and seconds off the hunting
  level by the scenario's `transit` boxes (Tidal Tomb's "level 1" and "level 2"). Until now a level 3 batch's
  `player_damage_taken` held level 3 only (`--area`), so the walks' damage didn't show.
- **Test** `test_tidal_l1_pets_first` (the 18:58:27 leg from (6654, 2073): the noughtilus at (6643, 2049), a pincer
  crab idle at (6643, 2035), the nest crab at (6646, 2027) and the bottomfeeder at (6646, 2025), from the run's log;
  seeds 1-6): with it off one of them took Logan first in 6 of 6, 81 of their hits on him, seed 1 stuck beside the
  bottomfeeder ("the pets aren't within 3 tiles of us after 20 s"); on, none on him first, 34, all through.
- **Level 3 batches** (the level 3 command of "Running" with `--others`, `--prior` a frozen store: run.py `seed_prior`'s
  rows of harness/data/harness.db at 20:42 in a 1.4 MB copy, `read_prior` equal row for row; all arms back to back on
  one snapshot worktree of 3fee8dd plus this change; "fought" the leg as `--fight-via 6609 2060`):

  | seeds | runner | runs with a death | value banked / h | damage on Logan / h (level 3) | ... with the walks | pet deaths | level 1: damage on Logan / s there / deaths |
  |---|---|---|---|---|---|---|---|
  | 17-32 | before | 5 | 145,659 | 389 | 1,030 | 19 | 2,886 / 2,944 / 2 |
  | 17-32 | **pets first** | 6 | 133,570 | 406 | 805 | 24 | 410 / 5,012 / 0 |
  | 17-32 | fought | 4 | 145,460 | 375 | 804 | 23 | 204 / 8,121 / 0 |
  | 33-96 | before | 17 | 142,311 | 374 | 906 | 137 | 8,207 / 9,539 / 1 |
  | 33-96 | **pets first** | 14 | 146,881 | 377 | 824 | 113 | 1,776 / 20,009 / 0 |
  | 33-96 | fought | 17 | 143,062 | 355 | 740 | 99 | 723 / 28,849 / 0 |
  | 97-160 | before | 11 | 145,082 | 355 | 898 | 110 | 9,794 / 10,635 / 2 |
  | 97-160 | **pets first** | 13 | 146,166 | 293 | 750 | 99 | 2,360 / 20,563 / 0 |
  | 97-160 | fought | 12 | 139,078 | 330 | 713 | 89 | 658 / 27,033 / 0 |
  | the 144 | before | 33 | 143,921 | 367 | 915 | 266 | 20,887 / 23,117 / 5 |
  | the 144 | **pets first** | 33 | 145,207 | 343 | 790 | 236 | 4,546 / 45,584 / 0 |
  | the 144 | fought | 33 | 141,501 | 346 | 735 | 211 | 1,585 / 64,003 / 0 |

  A crossing (about one a run): before 154 on Logan in 170 s, pets first 34 in 343 s, fought 11 in 454 s (live ~100 a
  crossing in the day's four reviews). Both arms pass (no more runs with a death, less damage); pets first also has
  more value (+0.9 %; kills 12,792 -> 15,027: the pets take level 1's monsters), fought -1.7 %. Shipped: pets first.
  The level 1 deaths go (5 -> 0); the runs' other deaths are level 2's fought leg and level 3's crawl, as before.
- **The live-like level 3 batch** (`--level 3 --at-hunt --runs 32 --minutes 60 --seed 17 --others`, PACK_WEIGHT
  (100, 450), RESUPPLY 140/45, `--vet-range 5`, the frozen prior) and **the level 1 batch** (`--runs 16 --seed 17
  --others -- --vet-range 5`): identical run for run on and off (1 run with a death, 114,480 an hour, 683 on Logan, 18
  pet deaths; 0, 89,550, 71, 0): neither walks to (6609, 2060).

### Tidal Tomb: the buccaneer's hook and the nest crab's Dig (2026-12-19)

Run review hunt-20261219-144506-d5fc findings 1 and 2 (capture 20261219_115610; know #17377, #17378):

- **The drowned buccaneer's hook** (`specials` "drowned buccaneer" burst "bleed"): radius 1 -> **5**, `tick_player`
  [16, 19, 16] (was the pets' 18), `tick_pet` [18, 20, 18]. Live 15:10:05.44 its animation 14, 0.38 s later a bleed
  stack (buff 21, value 24) on Logan standing 5 off and both pets 4 off at once; his 5 ticks 16, 16, 16, 19, 19. None of
  ours at 6-9 off in its 6 hooks over captures 20261027_220057, 20261218_190918 and 20261219_115610 (Logan at 6, 6, 7,
  8, 9). The runner's keep-off follows from the data: `tamer.AREA_R` 2 -> 6 round an awake one and the pets beside it.
  The 43 on Logan 8 off at 15:09:46.30 came 0.02 s after its animation 19 and may be its shot (the kb's ranged AI, the
  simulator's shots already); n=1, left to docs/NIGHTLY_TODO.md `buccaneer-hook-reach`.
- **The nest crab's Dig** (`specials` "dungeon-nest crab" burst "dig"; `World` brood with `surface_s`): it comes up on
  the tile its target stood on at '*digs*', not on that one wherever it walked (before: `blink_to` its target's serial).
  Live 6 digs: up on (or beside, once) the tile of one of ours at the emote, the pets that walked 4-5 off it by then
  spared twice, Logan a step off it still hit (-30), standing on it -21 and -18. The burst now carries `dig`, `text`
  '*digs*', `telegraph_s` [1.52, 2.06] (the brood's `surface_s`) and `reach` 16, so `tamer.DIG_MARKS` reads it: at the
  emote the tiles of ours within 16 are marks of radius 1 for 2.36 s and the stand-off steps 2+ off them
  (docs/HUNT_LOOP.md, the dig rule), also inside the walk in's "the pets guard" hold where it hit him twice live.
- **The ocean bedrock's melee:** its `melee_observed` note said "never on Logan"; live 2026-12-19 13:51:17.97 and
  :24.34 two woken bedrocks swung on him (-19, -32) with no pet on them (know #17374). Its reach stays 1; 8 of its 20
  swings with a number came 2 off by the client's tiles (docs/NIGHTLY_TODO.md `bedrock-swing-reach`).
- **Audit** (`sim/ability_audit.py --scenario tidal_tomb`): level 3 the bleed row "everyone within 5 of it", tick
  16-19 on Logan, runner `tamer.AREA_R 6` (was 1 and 2); level 1 the dig row "'*digs*' 1.52-2.06 s before", runner
  `tamer.AREA_R 2; tamer.DIG_MARKS: the emote is read` (was no warning, `AREA_R` only). Both still 0 unmodelled and
  0 with no rule on level 3; level 1 1 and 1 as before (the mermadon).
- **Runs** (the level 3 command of "Running", `--seed 17 --runs 16` and `--seed 81 --runs 64`; before = HEAD 42486c1
  from a worktree; "no marks" the new data and simulator with `--set tamer.DIG_MARK=False`):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths | Dig on Logan (hits / damage) | buccaneer on Logan |
  |---|---|---|---|---|---|---|---|
  | seeds 17-32 | before | 6 | 134,051 | 450 | 21 | 36 / 735 | 0 |
  | same | **after** | 3 | 146,806 | 402 | 26 | 4 / 79 | 79 (shots) |
  | seeds 81-144 | before | 18 | 131,125 | 433 | 121 | 97 / 2,004 | 335 (308 shots, 27 bleed) |
  | same | no marks | 13 | 146,191 | 400 | 123 | 37 / 692 | 450 (184 shots, 266 bleed) |
  | same | **after** | 13 | 143,815 | 360 | 99 | 17 / 340 | 0 |

  Most of before -> after is the Dig's corrected landing (a pet or Logan that stepped is spared now); the marks alone
  (no marks -> after) halve the Dig on Logan (692 -> 340) with the same 13 runs with a death, damage on Logan -10 %,
  value -1.6 % (within the spread). Kept on. The live-like level 3 batch (`--level 3 --at-hunt --runs 32 --minutes 60
  --seed 17 --others`, PACK_WEIGHT (100, 450), RESUPPLY 140/45, `--vet-range 5`, the main store as `--prior`) came
  out identical run for run (3 runs with a death, 106,906 an hour, 692 on Logan, 26 pet deaths) with 20 buccaneer kills
  in each: level 3 has no nest crabs, and [INFERENCE: the shooter rules (aggro.shy) already held Logan 6+ off them
  there].
- **Tests:** `test_tidal_dig_tile` (Logan 3 off the tile 0.1 s after '*digs*': the crab up there, the pets beside it
  hit, Logan spared; before, up on him), `test_tidal_dig_step` (the pets on Logan's tile, the crab 6 off: with the marks
  Logan 2 off at the landing and unhit; `DIG_MARK=False` hit), `test_tidal_buccaneer_hook` (Logan 4 off an awake
  buccaneer on the pets: 6+ off from 2 s on and never bled; with radius 1's `AREA_R` 2 he stays 4 off and bleeds).
- **The hook on its target (the same evening).** Run review hunt-20261219-203304-a3c8 finding 4: live 21:00:31.38 it
  hooked Logan standing 8 off (19, 19, 19, 19, 16), "beyond radius 5". Over 29 hooks in the three captures (its
  animation 14, a buff 21 on one of ours 0.2-0.6 s later without a tick's number) the stack fell on its target, not round
  itself: Logan 8 off as its target (it woke on him, shooting) with the pets 7 off it, a step from him, spared; the
  pets on one tile 11 off it; one pet 7 off with the other 3 from her spared; Logan untouched 5-17 off in the 27 other
  hooks but once a tile from the pets (15:10:05). The burst is now `center` "target", `reach` 11, `radius` 1 (its
  `hook_note`; know #17400), not the review's radius 9 round itself (a radius past `AREA_MAX_R` 5 gives no keep-off).
  The runner: `tamer.AREA_R` loses it (was 6), `TARGET_AREA` / `TARGET_AREA_FAR` gain (11, 2): 2+ off each pet within 11
  of an awake one. Logan as its target is hooked wherever he stands in its reach and sight: the shooter rules
  (aggro.shy, cover) are what keep him out of that.
- **Runs** (one frozen copy of the main store as `--prior`, the before and after back to back from one snapshot of the
  working tree, only the hook's lines apart; the level 3 command `--runs 64 --seed 17`; the live-like level 3 batch
  `--level 3 --at-hunt --runs 64 --seed 17` with PACK_WEIGHT (100, 450), RESUPPLY 140/45):

  | batch | hook | runs with a death | value banked / h | damage on Logan / h | pet deaths | hook on Logan | its shots on Logan |
  |---|---|---|---|---|---|---|---|
  | level 3 command | radius 5 round itself | 20 | 136,481 | 402 | 99 | 191 | 86 |
  | same | **its target, 1 round it** | 19 | 141,069 | 405 | 102 | 122 | 190 |
  | live-like | radius 5 | 3 | 115,975 | 591 | 24 | 0 | 0 |
  | same | **its target** | 3 | 115,975 | 591 | 24 | 0 | 0 |

  One run fewer with a death, value +3.4 %, damage on Logan the same (+3 an hour); the hook's share on him 191 -> 122.
  The live-like batch is identical run for run (no buccaneer reached Logan there either way).
- **Tests:** `test_tidal_buccaneer_hook` now: the hook on its target 6 off and none on a pet 3 off it nor one 2 from
  the target (before: the pet 3 off hit, Logan not); Logan placed a tile from the pets it fights keeps 2+ off them
  and never bleeds (no rule for it: stays and bleeds). `test_tidal_specials5` (its target and the pet beside that one),
  `test_area_hitters` (no `AREA_R` for it; `TARGET_AREA` (11, 2)).

### Tidal Tomb level 1: the bottomfeeder's grip, the smallshells' claws, the pincer crab's pinch (2026-12-19)

Run review hunt-20261219-182310-3522 finding 3 and its unknowns (with hunt-20261219-203304-a3c8 and
hunt-20261219-211737-e1ca for the pinch):

- **The grip** (docs/HUNT_LOOP.md rule 3, "A grip on Logan" and "No walk on beside an awake melee monster"):
  `tamer.GRIP_KILL` and `loop_hunt.WALK_ON_HOLD` **on**. Test `test_tidal_grip_kill` (the live corridor of
  `test_tidal_transit_pets_first`, the feed's chance 1 and delay 0.3 s so the grip comes before the pets' kill): a pet
  on the bottomfeeder by 'All Kill' within 1-4 s of the grip line in each gripped seed, before any area peace; before,
  none in any seed. The simulator's bottomfeeder seldom grips (the pets kill it before its 5-5.9 s feed delay; live
  its kill took 3,921 in numbers, it heals): 2 grip kills in 64 level-3 runs, none on level 1's hunt. Batches on the
  frozen prior (`--prior` a sqlite backup of harness/data/harness.db at 20:45), each pair back to back on one tree:

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | level 3 command of "Running", `--runs 16` (seeds 1-16) | off | 5 | 144,900 | 421 | 30 |
  | same | **on** | 5 | 140,198 | 410 | 28 |
  | same, `--runs 48 --seed 17` | off | 7 | 155,616 | 346 | 96 |
  | same | **on** | 7 | 156,131 | 337 | 94 |
  | level 1 (`--scenario tidal_tomb --runs 16 --minutes 60 --others -- --vet-range 5`) | off / on | 0 / 0 | 89,184 / 89,184 | 85 / 85 | 0 / 0 |
  | live-like (`--level 3 --at-hunt --runs 32 --seed 17 --others -- --vet-range 5`) | off / on | 2 / 2 | 183,158 / 183,158 | 560 / 560 | 16 / 16 |

  Level 1 and the live-like batch came out identical run for run (no grip, no stand with a melee monster beside him);
  in the level 3 command 1 of 16 and 3 of 48 runs differed (seed 39 died on level 2 by two ocean bedrocks with it on,
  seed 54's death to a giant toxic zoa was gone with it on). No more runs with a death and less damage on Logan: kept on.
- **The smallshells' claws** (`specials` "aquamarine smallshell", "ruby smallshell": burst `claw`, animation 5, 0.5 s,
  radius 1; know #17393, #17394): the store's events of 2026-12-19, 21 aquamarine and 22 ruby animations 5 (frames 8),
  16 and 15 with a number on each of ours within 1 at one instant 0.44-0.59 s later; Logan 15-24 (median 20, n=6) and
  21-32 (median 25, n=5), the pets 16-25 and 19-25; every 7.6-13.6 s. The defense debuff and the pierce stay unmodelled
  (sizes unmeasured): docs/NIGHTLY_TODO.md `aquamarine-water-claw`. The runner keeps 2+ off an awake one (`AREA_R` from
  the radius). Audit (`sim/ability_audit.py --scenario tidal_tomb --level 1 --no-captures`): before 0 unmodelled,
  1 no rule (the bottomfeeder's feed), 6 unseen, 9 with no gap; after 0, 0, 4, 12 (both claws seen and simulated, the
  feed's row `tamer.GRIPPERS`).
- **The plain pincer crab's pinch** (`specials` "pincer crab", kind `pressure`, after the giant pincer crab's): 3 on
  Logan on level 1 (13:37:29.89, 20:49:41.57, 21:20:52.83), the swing's number and the pinch's 6 at once, held 5.5-6.2 s,
  'Pressure released!' 3 on him 30.05-30.15 s later. Its chance a swing and its numbers on the pets are the giant's
  ratios [INFERENCE].
- **The oozing noughtilus' aura** `action` 10: its numbers on Logan came 1.07-1.5 s after its animation 10 (n=5), the
  damage review's cue for its bursts (the simulator sends none).

### Tidal Tomb: level 3's reach without a time limit (nightly 2026-12-21)

Parity on level 3 (11 live hunt tasks 2026-12-19..20, 48 visits, 5.64 h) had the crawl's time by zone (40 route steps
from the arrival each, crawl.ZONE_BAND) at 0.16 / 0.20 / 0.34 in zones 1-3 and 0.30 in 4-7 live, 0.46 / 0.39 / 0.14 and
none beyond in the simulator, so the greater frenzyfin, voidfin and drowned buccaneer standing out there were met
1.8, 0 and 0 an hour against live's 8.3, 5.3 and 5.3. The live tasks pass no `--timeout` and 31 of their 34 level leaves
were "taking the loot home"; run.py passes `--timeout` from `--minutes` (30), and on level 3 the walk in takes ~20 of
them, so `loop_hunt.out_bound` (`max(crawl.HOME_R, time left / HOME_S_PER_STEP)`) held every waypoint within 120-150
route steps of the way out. A runner level may now set `timeout` (seconds; 0: none) over `--minutes`
(`scenario.select_level`, `run.runner_args`); level 3 sets 0. 48 runs, seed 17: crawl time 0.10 / 0.14 / 0.23 in
zones 1-3 and 0.53 in 4-8 (zone 5 0.35 against live's 0.10: the sim now overshoots there); met an hour frenzyfin 11.8,
voidfin 6.4, buccaneer 1.1; damage share on Logan frenzyfin 0.00 -> 0.03 (live 0.11), voidfin 0.00 -> 0.02 (0.08),
sea serpent 0.09 -> 0.02 (0.00), giant combustive zoa 0.20 -> 0.37 (0.13: 305 an hour on Logan against live's 60, the
largest gap left), bleed 0.02 -> 0.01 (0.10). `test_sim.test_tidal_level3_reach`.

The giant combustive zoa's block had no `at_player_p`, so `world.SHOT_AT_PLAYER_P` (0.2) sent its single spells at
Logan: 212 an hour of its 305. The 15 captures behind docs/NOTES.md "Tidal Tomb: the combustive zoas' spells" had
both zoas' single spells on him 12 of 211 times (column 10 of 155, explosion 2 of 56); the block now has 0.06
(`test_sim.test_tidal_gcz_spell_on_logan`: 61 of 349 on Logan before, 15 of 348 after). 48 runs, seed 17: the zoa's
share 0.37 -> 0.25 (live 0.13; its scorch, volley and lightning on Logan standing within 3-6 of the pets remain), the
greater voidfin 0.04 and frenzyfin 0.04 (live 0.08 and 0.11), oxygen 0.07 (live none) and the giant toxic zoa 0.08
(live 0.04) the new gaps of the deeper crawl.

### Tidal Tomb: the window's calibration and the buccaneer's spawns (nightly 2026-12-22)

Tidal Tomb's calibration had not taken a capture since 2026-12-18: on 2026-12-20 the recalibration broke two tests and
was reverted. Its one calibration box (x 6600-7430) took in the event ground east of level 3 (x 7320-7395, y
2075-2170, reached by a teleporter from (7106, 1949); 20261219_115610 15:23-15:39 by hand): 28 bogus types (other
players, transfixed copies, a vampire, the Undermind, custodians). Now two boxes (x 6600-7300, y 1900-2225, and
Marinerbane's room x 7340-7430, y 1930-1990), the six tags of 2026-12-19..21 in `calibration.tags`, 50 -> 58 types
(569537472a). The drowned buccaneer's pooled "swing" (19-72 every 1.57 s, n=256) was its hook's bleed ticks summed on
both pets and a voidfin's spin: its `melee_observed` block is its shots, 47-56 every 4.45 s (n=46, the bow/crossbow
animation 18/19); marinerbane's wiki 20-25 is held (calibrate's 84-257 are its barrels and catches). Other types
without a block moved with the new data unaudited (the ironscale grouper 20-41 -> 28-87, the greater frenzyfin 40-119
-> 55-122).

Four drowned buccaneer spawns from its first sightings (42 of 66 at (7194, 2075), (7237, 2031), (7226, 2018), (7250,
2031); one spawn at (7093, 2044) before; e2d0dca). Level 3, 96 runs seed 17, the widows, `--heal-in-place --vet-range
5` (before: tonight's data before both; after: both), per hour on the level against live (72 visits, 8.30 h):

| | kills | on Logan | deaths | buccaneer met | its share | bleed share | zone 5 crawl time |
|---|---|---|---|---|---|---|---|
| live | 81.7 (78.0-85.2) | 414 (285-566) | 0.2 (0-0.9) | 6.6 | 0.05 | 0.10 | 0.11 |
| before | 74.8 | 821 | 1.5 | 1.1 | 0.01 | 0.01 | 0.38 |
| after | 76.9 | 772 | 1.7 | 5.1 | 0.07 | 0.02 | 0.31 |

The bleed's share stays low (the hook lands on Logan 5 of ~96 live hooks; most of live's bleed is other monsters'),
and the sim still crawls zone 5 three times as long as live, whose visits end on a full pack after ~7 minutes.

### Tidal Tomb: the serpent strikes one tile, the giant zoas' four spells (nightly 2026-12-24)

Five share keys stood open on level 3 (live / sim share of the damage on Logan: bleed 0.10 / 0.02, giant toxic zoa 0.02
/ 0.10, greater voidfin 0.06 / 0.04, ocean bedrock 0.05 / 0, tidal sea serpent 0.00 / 0.07). Every packet of 14
captures' Tidal Tomb time (20261024_102346 to 20261223_211309) was replayed once into event rows (animations, 0xC0
effects, tinted art, numbers, buffs, positions) and each mechanic counted over all of them.

**The live side** (sim/parity.py). A level 3 visit ends on the walk out through level 2, and its numbers there were
"level 3"'s: every ocean bedrock number of the window was taken at x < 6967. The simulator counts no transit damage
(`World._on_level`), so the scan now takes the numbers with Logan in the level's area alone. Five numbers of 40-42 at
the west arrival (7161-7164, 2213-2218) read "unknown": a giant astral zoa's single spell from ~20 off, its fire
column 0x3709 hue 1593 on him 0.5 s before. `damage_review` now names a zoa by that column, by the explosion 0x36BD in
its hue or by a lightning bolt on him, `parity` a Pressure stack by "Pressure released!". Four such spells had been
read as a greater voidfin's 4-9 off. Tests: `test_parity_on_level`, test_damage_review `test_zoa_spell_from_afar`.

**The tidal sea serpent.** Its area hit was a ring of 3 round it. Its animation 6 (12 frames) comes 1.53 s before a
splash (0x54F7 hue 2879) on one tile, its target's, up to 3 from it: 388 of 388 casts on one tile, 624 of 626 of ours
on it struck, 0 of 11 one tile off it, Logan 0 of 9 within 3 of the serpent. The three pets of the 2026-10-25 fight
stood on one tile. Logan's numbers from it (23, 34, 30, 29) are its swing, as he walked by one idle 2-3 off: its melee
reaches 3 (still swings from 3: 20 of 219).

**The giant zoas** cast four spells, and the scenario had the giant astral and toxic zoas' as one shot every 3.5 s, a
fifth of them at Logan:

| | cue and place | period s | on Logan | n |
|---|---|---|---|---|
| tile spell (astral 1987, combustive 1590, toxic 1917) | 0x7B7F in that hue to a pet's tile, 3.1 s before; radius 3 | 5.5 / 5.6 / 6.0 | 35-56, 32-50, 27-39 | 579 / 413 / 102 |
| volley | 0x36D4 at each of us within 6 of its target, 0.5 s | 47 | 29-42 | 130 |
| lightning | a bolt on each within 4 of its target, 0.25 s | 51 | 29-42 | 97 |
| single | 0x3709 / 0x36BD on one of us | 10.8 | 30-42, 4 % of those with him in its sight | 564 |

His numbers in the table are as seen; the scenario holds them / 0.81, since `World.hurt` takes his Song of Discordance
(19.1 %) off again (entered as seen before, 19 % too low; the bleed ticks on him too). The single spells hit him for 72 a
time (the pets' numbers x 1.6; live 19-43, median 40). The toxic zoas' tile spell
and two giants' volley were missing, the astral zoas' came unannounced. The runner stepped off the combustive zoas' hue
alone: `tamer.GROUND_MARKS` has the two others ("astral", "toxin"), so Logan steps 4+ off the named tile. A bard success
on a held giant does not turn it on him (0 of 25 spells after one, 10 of 233 without).

**Also corrected**: melee reach 2 for the colossal pincer crab (128 of 838 still swings from 2), the colossal scourgeon
(34 of 222), the giant kelpdweller (64 of 156) and the greater razorfin (10 of 255); the scourgeon's sweep's cue
(animation 4, 0.5 s); the voidfin's spin on Logan 19-41 (n=26); the drowned buccaneer's shot (every 6.2 s, 0.57 of them a number, 1-12 off) and its hook on
him over the pet it fights 3 % of the time; the smallshells' claw chance and first claw. Tests:
`test_tidal_level3_bursts`, `test_tidal_zoa_tile_step`, `test_tidal_buccaneer_hook`, `test_area_hitters`. Seen on Logan
too seldom to change a number (under ten, in the scenario's notes only): the scourgeon's sweep 23 and 31, his Pressure 13
a stack (3), the greater voidfin's spin 23-50 (5), the greater razorfin's 40 and 42 and its ticks of 13 (4 stacks).

**What they take off the pets.** The numbers on the widows a second with one awake monster alone within 3 of them (live
2026-12-18 to 12-24; the simulator's in an arena with no song, so ~1.3 is right: / 0.81 and the discorded share):

| | live, both widows a second | sim / live before | after |
|---|---|---|---|
| greater frenzyfin | 43.7 (2,190 s) | 2.54 | 1.32 |
| drowned swashbuckler | 16.9 (566 s) | 2.39 | 1.65 |
| colossal scourgeon | 25.2 (1,884 s) | 2.21 | 1.58 |
| tidal sea serpent | 30.6 (2,850 s) | 1.86 | 1.56 |
| greater razorfin | 39.1 (2,147 s) | 1.58 | 1.25 |
| giant kelpdweller | 22.8 (723 s) | 1.57 | 0.91 |
| colossal pincer crab | 14.9 (3,925 s) | 1.39 | 1.39 |
| giant astral zoa | 36.8 (1,891 s) | 1.08 | 1.10 |
| greater voidfin | 69.9 (833 s) | 0.68 | 0.75 |

A swing animation comes every 3.4 s and 0.5-0.6 of them bring a number, where the world hits 0.85 of the time: each
type's `swing_s` is now its numbers' rate at 0.85, its `melee` FlUOrencePugh's / 0.81. The greater frenzyfin's 1.7 s was
its animations' (27 % of 2,294 with a number). `test_tidal_level3_pet_rates`.

**The batch's supplies.** Every batch of the nightly's command starts with 200 vet supplies and never restocks
(`sim.world.RESUPPLY` None): of 22 runs that reached the level (24, main's runner on tonight's data) a pet died from
t 3200 s on in 14 and Logan in 6 of those; 16 of the 22 ended with the supplies at 0-13. Live each landing home
restocks to 140, and none of the window's 30 Tidal Tomb
tasks went under 59 left. A parity batch takes `--set "sim.world.RESUPPLY={'vet':140,'heal_potion':45}"`.

**The batch's pack.** Those batches had no pack weight either (`sim.world.PACK_WEIGHT` None), so Logan never went home
with a full pack: median visits of 27-37 min with 90,000-147,000 gold, where live's 134 visits last 6.6 min (median)
with 19,400, 106 of them ended by the pack. Live thus starts a visit three times as often an hour, each one past the
giant astral zoa at (7157, 2195) by the arrival (at least 178 of the window's 521 giant astral tile spells came from there);
the simulator spent 0.32-0.35 of its hits' damage in crawl zone 5, live 0.13. No pack weight fixes that yet: live arrives
on level 3 at a median 196 stones (the threshold's stones less the gold the pack still holds, 123 "return threshold"
lines, 48-410), but the simulated walk in loots until the pack is full (seed 17: 437 of 450 after 14 min on levels 1 and 2),
so with (196, 450), and with Logan's weight at home, (60, 450), every visit of a 64-run batch went home on arriving.
That night's batches ran without one. The cause, half the spawns down live, and (60, 450) in use: "Tidal Tomb: half the
spawns up (nightly 2026-12-25)" below.

### Tidal Tomb: the night's rules together against the live hours (nightly 2026-12-25)

The joined branch, `--level 3 --week normal --seed 17`, `--set "sim.world.RESUPPLY={'vet':140,'heal_potion':45}"`,
`--set "sim.world.PACK_WEIGHT=(60,450)"`, `-- --heal-in-place --vet-range 5 --timeout 3000 --crawl-avoid 7188 1993 7257 2072`;
"old": the same tree with the rules newer than most of the live hours off by `--set` (the astral and toxic marks, the
volley keep, the shot tile, DIP_FAR, STANDOFF_LOOSE, TO_PET_LASTS, LOOT_REJUDGE and the others with a switch). Live
2026-12-18T04:00 to 12-25T04:00, 170 visits, 19.1 h on the level.

| | live | old rules (64 runs) | tonight's (96 runs) |
|---|---|---|---|
| on Logan an hour on the level | 365 (290-446) | 253 | 141 |
| kills an hour on the level | 88.5 | 103.7 | 101.1 |
| stand-offs an hour | 29.0 | 112.1 | 107.0 |
| runs with a Logan death, seeds 17-64 | | 7 of 48 | 1 of 48 |
| runs with a Logan death, all | | 7 of 64 | 5 of 96 |
| value banked a game hour | | 197,151 | 197,461 |
| share on Logan: giant astral zoa | 0.46 | 0.34 | 0.15 |
| giant combustive zoa | 0.14 | 0.11 | 0.07 |
| bleed | 0.10 | 0.09 | 0.19 |
| greater frenzyfin | 0.05 | 0.07 | 0.15 |
| greater razorfin | 0.02 | 0.07 | 0.16 |
| colossal pincer crab | 0.02 | 0.07 | 0.09 |
| colossal scourgeon | 0.01 | 0.11 | 0.06 |

With the old rules the zoas' and the bleed's shares are within 1.5 x of live's: that part of the gap is the rules. The
razorfin, the pincer crab and the scourgeon hit Logan more often than live with either set, on 1-5 live numbers each, and
the frenzyfin's share is 1.58 x at live's rate (19 an hour to 17): open, as the stand-offs are, 3.7 x live's.

### Tidal Tomb: half the spawns up (nightly 2026-12-25)

Left open the night before (above, "The batch's pack"): the simulated walk in kills and loots far more than live's, so
no pack weight could be used and the simulated visits to level 3 ran six times as long as live's.

**The cause: every spawn was up.** In the window 2026-12-18T04:00:02 to 12-25T04:00:02 (10 captures) Logan walked in
through level 2 173 times, a median 213 s: he saw 18.8 of its monsters a crossing (mean), where a mean of 45.5 spawns lie
within 18 tiles of the tiles he walked. For each spawn on the three levels: of the visits on which he came within 12
tiles of it, the share with one of its type up within 8 of it by then.

| level | arrivals | spawns with 25 passes or more | of those up at 0.06 or less | the others, pooled |
|---|---|---|---|---|
| 1 | 141 | 18 | 0 | 0.54 |
| 2 | 177 | 47 | 12 | 0.41 |
| 3 | 162 | 25 | 4 | 0.54 |

The giant astral zoa by level 3's arrival was up at 85 of 159 arrivals. It isn't our own kills: up at 0.57 of the 23
arrivals 30 minutes or more after our last visit, 0.54 of the 85 under 8 minutes; the walk in saw 19.7 monsters after an
hour or more (n=18), 19.0 under 5 minutes (n=129). [INFERENCE: other hunters.] The 16 spawns hardly ever up are first
sightings of October, one of them each, of monsters that had walked there (the giant combustive zoa at (7116, 2057): 0 of 38).

- **The simulator:** each spawn of the three levels has its share as `fill` (its own from 25 passes on, else its level's
  pooled one), and the scenario `unseen_fill`: run.py then has the level's other hunters take the idle ones out of
  Logan's view so that each is up its share of the time (`World._unseen_start`, `_unseen_tick`, as the Winterlands'),
  with no other player shown. `--set sim.world.UNSEEN_FILL=False` is the world before; a test's own `World` has no hunters
  unless its scenario says `unseen_on`.
- **The pack weight works now:** Tidal Tomb 3's batch takes `--set "sim.world.PACK_WEIGHT=(60,450)"` (Logan's weight at
  home) beside the RESUPPLY.
- **Test:** `test_tidal_spawn_fill` (a third of the 37 spawns in view of the way through level 2 up at once, the zoa by
  the arrival about half the time, the zoa at (7116, 2057) hardly ever).

- **Level 3 had no spawn where some of its monsters stand most.** On 177 visits a colossal pincer crab was first seen
  within 6 tiles of (7128, 2134) on 70, a giant astral zoa of (7109, 2101) on 49, a colossal scourgeon of (7221, 2140) on
  35, a greater frenzyfin of (7192, 2090) and a greater voidfin of (7184, 2088) on 30 each, all more than 12 tiles from
  the type's other spawns. The 24 such places seen on 8 visits or more are spawns now, with their `fill`.
- **The zoas' first single spell.** The simulator's came at the wake, every wake, at Logan when it woke on him: 41 by level
  3's arrival in 232 visits, live 13 in 170. Live (263 wakes seen) the giant astral, combustive and toxic zoas' first
  one came within 4 s of the war flag in 0.16, 0.23 and 0.18 of them, within 10 s in 0.33, 0.51 and 0.47 (n=142, 104, 17);
  their first spell of all was the tile spell's mark in 103, 73 and 10. `ranged_observed` `first_early`, that share 2.5-3 s
  after the wake, else `first_s` [4, 30] / [4, 19] / [6, 17] (`World._attack`). Test: `test_tidal_zoa_first_single`.

The visits, medians (one tree; live 170 visits):

| | walk in s | visit min | gold a visit | kills a visit | visits an hour on the level |
|---|---|---|---|---|---|
| live | 307 | 6.4 | 20,061 | 10 | 8.9 |
| every spawn up, no pack weight (48 runs) | 715 | 42.4 | 167,627 | 70 | 1.5 |
| `fill`, pack weight (48 runs) | 324 | 5.1 | 16,053 | 8 | 12.1 |
| ... and the 24 spawns, main's rules (32 runs) | 319 | 5.4 | 17,153 | 9 | 11.6 |

**The giant astral zoa's share.** Its live damage on Logan by spell (170 an hour over 19.1 h on the level, 90 numbers):

| spell | casts | on Logan | an hour on Logan | where he stood |
|---|---|---|---|---|
| volley (each of us within 6 of its target) | 69 | 41 | 74 | 4 from the struck pet in 33 of the 41; 5 from the zoa in 28 |
| lightning (within 4 of its target) | 58 | 28 | 50 | 4 from the struck pet in 25 |
| single | 262 | 14 | 30 | 12 of them its first spell, he 1-19 off it, 11 by the arrival |
| tile spell (within 3 of the marked tile) | 677 | 7 | 16 | within 3 of the mark at 38 landings, 4 off it at 291 |

So the marked tile is a tenth of it. Main's runner of those days knew only its lightning's reach round a pet
(`TARGET_AREA_FAR` (12, 5), not past `--vet-range` 5), so it stood `TARGET_AREA`'s 4 from the pets, inside the volley's 6
and the lightning's 4; at the giant combustive zoa, whose volley was in the data, it stood 7 off (live's commonest distance
there). The volley entry of 129c7758 made the astral zoa's (12, 7) too, which main's runner never had.

**The shares** (share of the damage on Logan, an hour on the level in brackets; level 3, `--runs 48 --seed 17`, RESUPPLY
140/45, the box; "main's" with the rules main's runner had not switched off by `--set`: `GROUND_MARKS` without "astral" and
"toxin", the zoas' and the serpent's area tables as main had them on the day, `STANDOFF_HIT_ONLY`, `STANDOFF_STUCK_S`,
`PATROL_HOLD`, `PATROL_EYE_KEEP_S`, `SHOT_ON_S`, `RETREAT_PACK`, `BARD_STEP_HURT_UNSHOT`, `PATROL_ROUND_SHOT`, `SHOT_BOX_N`,
`PASSED_KEEP`, `SHOT_AT_US`, `LEAVE_IDLE_R` off, `PREFER_REST_S` 120, `GOLD_ROOM_HOME_KILLS` 0.02; the newer rules with no switch stayed on). Live had the box on 87
of its 170 visits; the interval is a bootstrap over those.

| source | live | live with the box (95 %) | before, tonight's rules | `fill`, tonight's rules | `fill`, main's | ... and the 24 spawns, no opening single, main's (32) |
|---|---|---|---|---|---|---|
| giant astral zoa | 0.465 (169) | 0.525 (0.39-0.67) | 0.125 (20) | 0.122 (13) | **0.622 (177)** | 0.396 (74) |
| giant combustive zoa | 0.143 (52) | 0.106 (0.04-0.19) | 0.191 (31) | 0.231 (24) | 0.132 (37) | 0.061 (11) |
| bleed | 0.104 (38) | 0.096 (0.02-0.18) | 0.037 (6) | 0.121 (13) | 0.062 (18) | 0.027 (5) |
| greater frenzyfin | 0.047 (17) | 0.019 (0-0.06) | 0.117 (19) | 0.205 (22) | 0.033 (9) | 0.091 (17) |
| giant toxic zoa | 0.043 (16) | 0.054 (0-0.14) | 0.103 (17) | 0 | 0.023 (7) | 0.105 (20) |
| drowned swashbuckler | 0.038 (14) | 0.059 (0.01-0.13) | 0.023 (4) | 0.008 (1) | 0 | 0 |
| greater voidfin | 0.035 (13) | 0.016 (0-0.06) | 0.058 (9) | 0 | 0 | 0.039 (7) |
| colossal pincer crab | 0.021 (8) | 0 (0 numbers) | 0.085 (14) | 0.103 (11) | 0.037 (11) | 0.074 (14) |
| drowned buccaneer | 0.019 (7) | 0 (0 numbers) | 0.007 (1) | 0 | 0 | 0 |
| greater razorfin | 0.015 (5) | 0.010 (0-0.03) | 0.022 (4) | 0.057 (6) | 0.049 (14) | 0.078 (15) |
| colossal scourgeon | 0.014 (5) | 0.025 (0-0.09) | 0.126 (21) | 0.057 (6) | 0.029 (8) | 0.059 (11) |
| on Logan an hour | 364 | 328 | 163 | 106 | 284 | 187 |

The runs with a Logan death: 5, 1, 0 of 48 and 3 of 32. The astral zoa's gap was the runner's rules and the visits' shape
together: with both as live, 177 an hour to live's 169; tonight's rules alone take it to 13 (one volley in 38 on him, no
lightning in 42; main's rules 36 in 94 and 26 in 90). [INFERENCE: the keep of 7 is what did it; the
rules were switched together.]

Still open: with the 24 spawns and no opening single main's rules give 74 an hour (its area spells 64 to live's 140, its
singles 10 to live's 30): one 32-run batch, no cause found. The last column ran before `first_early`, with every first
single 2.5-24 s after the wake; the batch with it is not run. Unexplained too: the swashbuckler (met 0.6 an hour, live
3.9), the razorfin's melee (15 an hour, live 5) and the crab's (14, live 8: 7 numbers), the bleed, the stand-offs (104 an
hour, live 29). The buccaneer's live numbers came by the box (274 of its 333 damage), as 252 of the voidfin's 311: runs
without it. Most of these rest on ten live numbers or fewer.

### Tidal Tomb: he stays by his own kill while a vet channel runs (nightly 2026-12-26)

Run review hunt-20261225-153133-56f1 finding 1 (15:34:24, 15:56:24): a corpse held back for a channel did not hold the walk,
so he left his own kills for a leg of 139 steps and a patrol of 118. `tamer.VET_CORPSE_AT` 0.75 (docs/HUNT_LOOP.md "For a pet
that went out of reach in mid-channel too"). Level 3 with its crowd (`--others`), 48 paired seeds from 17, before (0) -> after:
corpses "too far to loot" 29 -> 10, "no corpse seen" 83 -> 36, channels ended out of every pet's reach 74 of 6,848 -> 86 of
6,947; value banked 179,425 -> 180,909 an hour (paired +3,235 +- 4,936), runs with a Logan death 2 -> 0, damage on Logan
116 -> 81 an hour, pet deaths 11 -> 9. On. Test `test_loot_channel_hold`.

### Tidal Tomb and Winterlands: the night's rules together (nightly 2026-12-26)

Every rule of the night at once against none of them (`--set` of each switch), the same tree, data and seeds in both arms,
96 runs an arm, normal week, the widows, the live restock (and the pack weight on Tidal Tomb 3):

| batch | runs with a Logan death | value banked an hour (Winterlands: points) | damage on Logan an hour | pet deaths |
|---|---|---|---|---|
| Winterlands normal, seed 17 | 9 -> 3 | 189,564 -> 188,734 (-405 +- 813 a run) | 1,417 -> 1,288 (-63 +- 32 a run) | 9 -> 12 |
| Tidal Tomb 3, no other players, seed 17 | 2 -> 7 | 192,919 -> 195,903 (-3,376 +- 4,099 a run) | 137 -> 146 | 39 -> 18 |
| Tidal Tomb 3, `--others` (the crowd as live), seed 17 | 6 -> 3 | 176,137 -> 180,362 (+5,259 +- 3,256 a run) | 156 -> 143 | 24 -> 11 |
| the same, seed 113, with 51385cc4 | 4 -> 4 | 177,065 -> 179,803 (+2,050 +- 2,122 a run) | 128 -> 168 | 20 -> 17 |
| the same, seed 113, with aad7e37d too | 4 -> 8 | 177,065 -> 181,082 (-2,844 +- 3,279 a run) | 128 -> 180 | 20 -> 45 |

The 2 -> 7 was looked into: without the five rules on stuck pets and long ways round (`SIGHT_COMING`, `PET_LAG_LOOK`,
`STANDOFF_ROUTE`, `DUCK_STEP_FIRST`, `APPROACH_DETOUR_STEPS`) 5, without the three on shots and marks (`BARD_STEP_SAFE`,
`CAST_MARK`, `LOOT_FAR`) 6, before the night 4; the seeds that die differ from arm to arm, and five of the seven lived
when run again alone. Two faults came out of the look, both corrected after these batches: `STANDOFF_ROUTE` kept him in an
awake hitter's reach where every way out was long (51385cc4), and `SIGHT_COMING` cut the wait for an 'All Kill''s answer
short in the dungeons too, where no live moment asks for it and an executioner's wind-up got no step
(`test_ossuary_execution_step`): in the Winterlands alone now.

**What ships.** On Tidal Tomb 3 the four `on` arms have a Logan death in 22 of 384 runs, the arms without the rules (the
night's start among them) in 16 of 384, the value level: not the gain AGENTS.md asks for. So a rule with no batch of its own that meets it
is off there: `PET_LAG_LOOK`, `STANDOFF_ROUTE` and `APPROACH_DETOUR_STEPS` act in the Winterlands alone (`Team.on_event`),
`BARD_STEP_SAFE` and `LOOT_FAR` are off. On stay those whose own pair met it (the walks to a hurt pet and the zoa's
channel, the four with the pets down, `VET_CORPSE_AT`), the soulcatcher's mark (its damage on Logan -7 a run, 95 % -13
to -2) and `PATROL_DUE`, a bug's fix (level).

### Tidal Tomb: the run reviews of 2026-12-26 (nightly 2026-12-27)

That branch reached `main` a day late, with the findings of the four Tidal Tomb runs of 2026-12-26 on top (each with its
switch, its live moment as a test_sim test and its paragraph in docs/HUNT_LOOP.md):

| rule | live moment |
|---|---|
| `crawl.HOME_DROP`: the hunt home drops a waypoint out of its reach | 09:55:37, 111 s away from home with a full pack |
| `crawl.STAY_OVER`: no 5 s stood out with nothing left to wait for | 08:22:12, 08:23:01 |
| `tamer.REPOSITION_AT_PETS`, `_NO_DEEPER`, `_NO_NEARER`: no step from a zoa that aims at the pets, none into a volley or toward a loose shooter | 09:10:08 -31, 09:07:16 |
| `tamer.TO_PET_TILE_ROUND`: the vet tile looked for as far round as the walk may go | 09:11:24-47 a pet dead at the 13th step of 12 |
| `tamer.BACK_OFF_EACH`, `WAY_OUT`, `LEG_ROUND`: the back-off's clock is each monster's, no way on through the same sight | 08:19:58 -16, 09:48:51 |
| `tamer.THEIRS_SIGHT`, `SHOT_STOP`, `REJOIN_WAY`: another player's zoa known at first sight, the stop a tile before a shot, the walk back out of one | 09:47:39 -33, 09:48:55 -29 |
| `tamer.THEIRS_PETS_FREE`, `loop_hunt.LOOT_BACK_STEPS`: no keep round our pets for his zoa, the way back to a corpse we were put off | 07:53:42 a corpse left 3 off |
| `loop_hunt.VET_ON_PATROL`: a vet channel begun between two steps of a patrol | 08:23:04 pets at 56 and 70 %, 16 s |

`b.sh`'s `tt` with `--others`, 192 paired seeds from 17 an arm. "main": the runner of f5812306 (the live hours' within a
commit or two) on the same simulator and data as the arm beside it. The first two pairs on the simulator before "what the
pets take on level 3", the third with it:

| | main | with nightly/20261226 | ...and the first six rows | main | all of the table |
|---|---|---|---|---|---|
| runs with a Logan death | 7 | 9 | 9 | 12 | 6 |
| value banked an hour | 179,414 | 182,529 | 185,396 | 169,748 | 173,078 |
| ...a run, paired to main | | +427 +- 2,413 | +5,762 +- 2,203 | | +3,736 +- 2,639 |
| damage on Logan an hour on the level | 155 | 157 | 155 | 218 | 191 |
| ...a run, paired | | -2.3 +- 7.0 | -3.0 +- 7.0 | | -13.5 +- 7.5 |
| pet deaths | 47 | 49 | 35 | 131 | 79 |

The carried branch alone is level, its two deaths more within chance; with the night's rules the last pair, on the
simulator nearest live, has fewer deaths, more value and less damage. No rule was batched alone.

### Tidal Tomb: other players on every level (nightly 2026-12-26)

`docs/NIGHTLY_TODO.md` tt3-crowd: the scenario's other players were level 1's of October, put on the hunted level alone.

- **Live** (a `WorldRuntime` replay of captures 20261221_154232, 20261223_174557, 20261223_211309 and 20261224_105200, one
  sample a second, blue and green players within 18 of Logan; one out of view, or last heard of 17 or more off over 2 s
  ago, is gone till its next packet; in 20261224_105200 no counted player was over 40 s without a packet). Since 2026-12-22:

  | one or more players in view | live (h) | by day | sim, level 1's crowd (2026-12-25) | sim now (48 runs, 41.6 h) |
  |---|---|---|---|---|
  | level 1 | 13.7 % (2.1) | 10-18 % | - | 17.7 % |
  | level 2 | 26.1 % (8.8) | 20-33 % | none there | 24.8 % |
  | level 3 | 17.6 % (9.7) | 15-22 % | 2 % | 17.2 % |

  More than the 15 % and 7 % the item had from five runs of 2026-12-24/25; the lowest hour on level 3 had 4 %, the highest
  38 %. In-view stays, all levels: simulated median 7 s, p90 21, live 6-11 and 33-67 (his players pass, more of the live ones
  fight beside him). Monsters dying beside them in view: live 14 (level 3) to 27 (level 2) an hour, simulated 19 over all.
- **The simulator:** `others.by_level` {level: its `area` and own numbers over the block's}: the level Logan stands on has
  its crowd from the moment he comes onto it, the one he left none (`World._crowd_level`); `view_by_level` in the batch's
  `others` summary. With the scenario's `unseen_fill` a player kills only what Logan has in view: out of it each spawn's
  `fill` already counts what they take, and `--others` no longer switches that `fill` off after the start (it did:
  `_unseen_tick`). An idle monster no longer counts as on a player without a pet (`_other_think`; he took it through walls).
  Test `test_tidal_crowd_levels`.
- **What the crowd costs:** the night's base batch without it against the same 48 seeds with it (the runner of 42a4443b in
  the second): kills an hour 137 -> 106, value banked 192,349 -> 180,909 an hour (paired -11,129 +- 4,819), damage on Logan
  49 -> 81.
- **Pass `--others` to every Tidal Tomb batch**, both arms, the nightly's too (the skill's command doesn't have it). Off
  by default still: a batch without it compares with the tables before this one only.
- **Still off live:** the way home. Live 6.3 kills from the turn to the visit's end (84 trips since 2026-12-22, 3.2 per 100
  route steps), simulated 4.5 (115 trips, 2.2). The simulated way home is emptier than live's, so it judges room kept for it
  too harshly, not too kindly.
- **`GOLD_ROOM_HOME_KILLS` on that crowd** (level 3, normal week, RESUPPLY 140/45, PACK_WEIGHT (60, 450), 48 paired seeds from
  17):

  | kills a step | runs with a death | value banked / h | paired to 0.02 | damage on Logan / h | trips | leaves under 300/450 | stones at the leave, quartiles |
  |---|---|---|---|---|---|---|---|
  | **0.02** | 0 | 180,909 | | 81 | 185 | 2 | 408 / 421 / 429 |
  | 0.045 | 2 | 182,276 | -1,864 +- 7,583 | 66 | 188 | 25 | 332 / 411 / 424 |
  | 0.07 | 1 | 182,365 | +1,689 +- 3,352 | 63 | 201 | 42 | 308 / 394 / 425 |

  The gain of a fifth that 0.07 had in the empty simulator is gone (it is level now), and it leaves under 300/450 on one trip
  in five, as live. 0.02 stays.
- **`HOME_AGAIN_KILLS` 3** (run review hunt-20261225-153133-56f1 finding 2: the hunt home's reason lapsed on an empty way, the
  hunt goes on, once a visit) fired 2 times in 184 trips at 0.02, both at 340-343/450: value -148 +- 458 an hour, no death
  either way. Nothing to gain with 0.02, so built and **off** (0). Both live leaves under 300/450 since 2026-12-22 (245 and
  128) were at 0.07. Test: test_crawl.py `test_hunt_home`.
- **Earlier Tidal Tomb 3 choices that rest on the empty level** (no other players, or level 1's few on level 3): anything kept
  or left for its value or kills an hour. To run again with `--others` before one is leaned on:
  - `GOLD_ROOM_HOME_KILLS`, `HOME_WEIGHT_RUSH`, `OXY_WEIGHT_BAIL` ("room in the pack for one kill's gold", 192 runs: +6 % value);
  - `ELSEWHERE_RANGED` and `IDLE_PETS_GUARD` ("other players shoot from range"): about other players, and one was in view 2 %
    of the time in their batch, which showed no gain; `BARD_STEP_HELD` (off for -0.8 % value);
  - `LOOT_PETS_CLEAR` and `PATROL_HOLD` (off for level 2's -1.8 % value), the regroup's value (+5 to +8 %), `STANDOFF_LOOSE` and
    `TO_PET_LASTS` (value level, then +20 % on level 3 in the 384 pairs);
  - the calibration's kills an hour, 98.7 against live's 85.7 ("the kill time"): the crowd takes a fifth of them.
  Kept for damage on Logan or his deaths, with every spawn up or no crowd: more monsters a visit than live, so a harder level,
  not an easier one [INFERENCE].
- **Not built: round an idle monster with the pack full** (run review hunt-20261225-180559-ba32 finding 5, 18:58:37-19:00:01).
  On that ground the least the route from the teleporter to the gate can keep from the five is 3-5 tiles at its 64 steps
  (162 steps for no more); they wake at 10. Rebuilt with those five, routes kept 3 off them: the same 230-249 s to the second
  over 4 seeds, the step-in takes each at 10-11 before the route turns. Only the pets on follow would pass them, which the
  user ruled out for a leave without a red (2026-11-03: "it sure seems like we should just fight as normal to the gate").

### Tidal Tomb: the smallshell's Defense Reduction (nightly 2026-12-25)

'A watery strike lowers your defense!' (the aquamarine smallshell's Water Claw, level 1) puts buff 3 on each of ours it
hits with the value 0.10 and an end 30.0 s after its stamp (14 of 14 lines on Logan, ten captures 20261218_190918 to
20261224_105200); his status AR stays 135. It is the server's Cripple Effect (knowledge #6488): 0.10 more chance to be hit
in melee, a tenth more from poison and disease. The claw's `debuff` "cripple" now (`World._cripple`): swings that land on
Logan 0.86 -> 0.95 for 30 s. The blood curdler's scream puts the same buff on him with 0.25 a stack (know #17347), not
modelled yet (docs/NIGHTLY_TODO.md `aegis-curdler-defense`). Test `test_tidal_smallshell_cripple`; not in a batch.

### Tidal Tomb: what the pets take on level 3 (nightly 2026-12-27)

The widows lost 0.55-0.75 of live's damage an hour on level 3 in every batch since 2026-12-24, though one monster in an
empty arena took the right amount off them. Both sides were read with the same recorder: the packets through a
`WorldRuntime`, on the simulator's side its own link's; one sample a second, the numbers, animations and buffs between. Live:
11 captures, 20261218_190918 to 20261226_071252, 18.3 h of the widows on the level. Simulated: 16 runs a batch, seed 17, on
the night's snapshot of the runner as it played those of 12-26.

**Where the damage was missing.** Little of it in the packs: two or more on the pets is 3.4 % of live's time (0.7 %
simulated) and 8 % of its damage. A single awake monster within 3 of them stood there 39.4 % of the time live, 33.8 % simulated, and took
29.2 a second off them against 18.6. Seven causes, each measured
live on its own (their shares of the gap were not taken apart batch by batch):

| | live | the simulator before | now |
|---|---|---|---|
| a discorded monster's number on a pet, over one not discorded | 0.996 (0.982-1.008) | 0.83 | 1 for level 3's types (`bard.discord_dealt_pets`) |
| a number during a vet channel, over one without | 1.011 (0.999-1.025) | 0.79 (Triage) | 1 (`pets.TRIAGE_ON_PETS` False, every dungeon) |
| a Peacemaking at a monster the pets are on: its war flag back after | 2.7 s (median, 965 of 1,121) | at a Barding Break, ~4 % a second | 0.32 a landed pet hit (`bard.peace_struck_break`) |
| the first spin, sweep or slam after the war flag (median by type) | 1.3-1.8 s | 1.9-5.5 s | 1.0-1.4 s (serpent, scourgeon; a Web's delay on top) |
| a zoa's first tile spell lands after it, a pet by it | 3.6-3.7 s | 7-11 s | 4.0-4.6 s |
| the widows' swings that land | 0.69 | 0.95 | 0.76 (`defaults.pet_hit_x`) |
| the colossal pincer crab's pinch | a second number of 39-43 with 0.58 of its hits, a Pressure stack of 69 | none | the same (`specials`) |

- **Discord and Triage.** The scenario's numbers were live's medians, seen on discorded monsters and in channels, / 0.81 for
  his song; the world took the discord's 17 % and Triage's 21 % off them again, which the arena (no song, no discord, no
  channel) never showed. The hit bars agree with the numbers in all four states (673-687 hits for FlUOrencePugh, 462-474 for
  ScarletUOhansson), so they are what was lost. Off level 3 a discord does cut a monster's numbers (0.88, 0.86-0.91, five
  types), so `discord_dealt` stays there; why level 3's are spared is unknown. The discorded ones do take more (the widows'
  numbers x 1.27-1.29). On Logan neither was measured: both stay.
- **Peacemaking.** Back at war it strikes on (21 a second on the pets; one beside them, calmed or not, 29). Elsewhere in four of those
  captures (levels 1 and 2, Winterlands, Aegis Keep) the same: 0.38 of 900 struck seconds, 1 of 29 not struck. Set for Tidal
  Tomb alone: **open for the other scenarios** (`peace_struck_break` in their `bard`).
- **The widows' swings.** 0.72 of 3,589 lone attack animations had a number, 0.11 of the quiet moments: 0.69 land. With 0.95
  the disease ticks piled up to 3.0 numbers a second by 10 s into a fight, live 2.1-2.2 throughout. 0.69 gave 665 a second
  beside one monster to live's 732, so 0.76 is fitted to that. Off level 3 0.67-0.73 land by a rougher count, not set.
- **Their numbers.** The bursts without a `ref` were October's pets' as seen: now the widows' / 0.81 (the scourgeon's sweep
  62-72, the frenzyfin's spin and frenzies 52-62, the razorfin's spin 68-78, the voidfin's 92-111, the toxic zoa's spell 69-78,
  the scorch 82-113). The bleed's 18 and the toxic zoa's 41 / 0.81 too, Pressure as seen (no song on it twice). The serpent's
  slam lands every time, and 23 of 783 bring Pressure (each before). The kelpdweller's swing had another monster's numbers in
  it, the swashbuckler's its riposte's.

**Batches** (`b.sh`'s `tt` with `--others`: 16 runs, seed 17; the live window as in the night's parity table, 7 visits, 0.67 h,
and all 18.3 h by the recorder):

| per hour on the level | live, 2026-12-26 | live, 18.3 h | before | after |
|---|---|---|---|---|
| damage on FlUOrencePugh | 32,910 (25,030-37,949) | 37,189 | 20,913 | 33,050 |
| damage on ScarletUOhansson | 17,010 (14,218-19,928) | 20,204 | 10,017 | 16,445 |
| one or more awake within 3 of them, share of the time | | 0.428 | 0.346 | 0.438 |
| off them a second beside one | | 29.2 | 18.6 | 25.3 |
| the widows' damage a second beside one | | 732 | 921 | 764 |
| vet uses | 226 (191-265) | | 174 | 232 |
| kills | 93.6 (72-120) | | 86.3 | 78.5 |
| damage on Logan | 54 (0-159) | | 150 | 183 |
| stand-offs | 29.7 (18-46) | | 70.2 | 77.1 |
| time to kill, sim / live by the runner's fight clock | | | 0.97 (0.88-1.07) | 1.24 (1.13-1.38) |
| pet deaths, Logan's deaths (16 runs) | | | 2, 1 | 5, 0 |

- **Time to kill is the price, and open.** The runner's clock now reads 1.24 on 49 live kills, and kills an hour fell from
  86.3 to 78.5. By the hit bars, from a monster's first loss to 15 %, the six commonest types take 0.9-1.1 x live's (0.7-0.9
  before; n=124-286 live), the kelpdweller 0.6, and the time beside the pets agrees; the two clocks disagree and which part
  of the runner's differs was not found.
- **Still short**: the scourgeon (18.7 a second alone to live's 26.3), the voidfin (31.5 to 42.1), the giant zoas (29-34 to
  36-45); the frenzyfin and the razorfin are killed half as often an hour as live (4.8 and 4.5 to 8.6), the toxic zoa 3 x.
- **Stand-offs**: no simulator cause found. By the runner's own lines ("stand-off to") inside the visits there are 38 live
  (56 an hour) and 41 in two simulated runs of a middle state (39 an hour on the level), the same reasons on both sides:
  beyond the vet supplies' reach, idle eyes. The visits' counter reads 20 live and 69 there: live the same line repeats
  2-6 times in 3 s and is counted less often than logged, simulated a counted one often has no line. So the 2.3-2.6 x is the
  counter's, not the lines'; why the two part was not followed into the runner.
- **Tests**: `test_tidal_level3_pets_take` (all of the above in an arena with the song, a discord and a channel on; every part
  fails on the data of the night before), `test_tidal_level3_pet_rates`, `test_perk_conditions`, `test_tidal_specials5`,
  `test_zoa_dip`. Batches on Tidal Tomb older than this fought pets that lost ~0.6 of what they do.

### Tidal Tomb: the giant zoas' volley against the evening of 2026-12-24 (nightly 2026-12-25)

NIGHTLY_TODO `astral-volley-keep` (run review hunt-20261224-202436-f8d4 finding 1): Logan stood 4-5 off the pets by a giant
astral zoa, as `TARGET_AREA_FAR` had only its lightning (12, 5) on `main`. The nightly of 2026-12-24 had put the volley in
for both giants (the table above); with it both read (12, 7) and `Team.dip_zone` holds their target at --vet-range 5.

- **Every zoa volley of 20261224_105200** (0x36D4 in a zoa's hue from it to ours at once; the effect holds both tiles, so
  the distances are the server's): 54 with two or more of ours, 14 of them a giant astral's, 7 a giant combustive's. 28
  struck Logan, 28-43 (median 33). He stood 1-6 off the nearest pet struck with him (4: 10, 5: 10, 6: 5), none at 7+.
- **The three of the review**: effects at 21:37:50.85, 21:48:11.87 and 21:48:15.21, the numbers 0.5 s later (-31, -33,
  -31): he was 4 off the nearest struck pet, 4, 5 and 5 off the farther. The two last are 3.3 s apart, against a mean of 47 s.
- **The giant toxic zoa**: no volley in this capture; its entry rests on the 14 of the nightly before.
- **Not run to its end**: the Tidal Tomb 3 batch of the old keep, (12, 5) for both giants with the volley in the world
  (48 runs, seed 17), was cut off by its time limit; the keep stands on the measured radius alone.
- **Test**: `test_giant_zoa_volley_keep`: both types, a pet at 50 % beside one: 2 dips, no channel lost, Logan over 6 off
  her for 18.5 of 25 s; with the old (12, 5) no zone and channels ending out of reach.

### Tidal Tomb: the vet channels that ended out of reach (nightly 2026-12-25)

NIGHTLY_TODO `vet-channel-out-of-reach` (run review hunt-20261224-202436-f8d4 finding 2). Live 2026-12-18 to 12-25, 886 of
the 12,832 channels in the hunt logs ended "too far from every pet at the finish" (6.9 %): a pet that moved on with its
fight, a stand-off, a bard step or a walk to a corpse in mid-channel. The dip stepped in for a pet inside a wide area hit
alone; `tamer.DIP_FAR` steps in for every pet the channel was begun for, and `Team.vet_corpse` holds the walk to a corpse out
of its reach (docs/HUNT_LOOP.md "The dip").

Batch (level 3, normal week, the live restock, one snapshot with `--set tamer.DIP_FAR=False` / `True`; seeds 17-48, 32 runs
each: the `True` arm had 48, its first 32 are the same seeds in the same careers):

| | off | on |
|---|---|---|
| channels ended out of reach | 117 of 5,865 (3.7 a run) | 58 of 5,958 (1.8 a run) |
| dips | 201 | 349 |
| runs with a Logan death | 4 | 2 |
| value banked / h | 237,203 | 244,946 |
| damage on Logan / h, the walks in too | 442 | 421 |
| damage on Logan / h on level 3 | 192 | 185 |
| pet deaths | 47 | 26 |

All 48 runs of the `on` arm: 3 with a Logan death, 239,699 an hour, 437 damage an hour, 87 of 8,857 channels out of reach. Kept.
The simulator loses 2.0 % of its channels without the rule, live 6.9 %, so it understates the case. No Winterlands batch
was run. Test: `test_vet_channel_drift` (a pet at 50 % from 4 to 6 off in mid-channel: one step in, healed; a corpse 8 off
her waits; both fail with the switch off).

### Tidal Tomb: the walk to a hurt pet and the channel at a giant zoa (nightly 2026-12-26)

Four run reviews of 2026-12-25 (hunt-20261225-151014-e2c3 findings 1 and 3, -160834-3511 findings 2 and 4, -180559-ba32
finding 3, -164730-17c5 finding 2). Each live moment rebuilt in test_sim, with the rule and without it:

| live | rule (`tamer.`) | before -> after in the replay |
|---|---|---|
| 15:17:53, 16:32:19: channels stood out 5 off the pet in a giant zoa's volley, the clear tile 6 and 5 steps off: -31, -36 | `DIP_OUT_STEPS` 4 -> 6 | in the volley's reach 5.5 of the channel's 5.5 s -> 2.9 and 2.3 s, the pet healed in both |
| the same zoa with Logan short of hits himself (at the live moments he was whole) | `DIP_BEGIN_OUT` | begun 5 off the pet, 5.1 s in reach, healed after 7.3 s -> begun 11 off, 3.0 s, 5.3 s |
| 18:48:37-47: one spell on Logan, 100/100 again within the second, no walk to pets at 78 -> 38 % for 10 s | `TO_PET_GUESSED` | no walk -> the walk |
| 15:15:14-24: pets at 72 %, then "it lasts 8 s ...; no walk" at 55 %, the walk 5 s later; vetted at 10 % | `TO_PET_AHEAD`, `PET_RATE_S` 5 -> 10 | no walk at 72 % nor at 54 % -> the walk at both |
| 17:09:48 (Winterlands): from 13 off a wintergrip to 5 off for a pet at 94 %: -38 | `TO_PET_NO_NEARER` | the walk -> none; at 60 % the walk |
| 16:40:20: from out of a scourgeon's sight for a pet at 94 % | `TO_PET_WALK_AT` 0.80 | the walk -> none; at 78 % the walk |

What the reviews asked first for the zoas, a channel begun out of the volley's reach with Logan whole, the server refuses:
105 of 108 clicks (docs/NOTES.md "Vet channels and steps"). The 16:32:25 volley came 0.05 s after the finish, so a step in
for the finish would have met it too.

Batch, all the rules together (level 3, normal week, the live restock, 32 runs each from one snapshot of the commit, seed
17, the same seeds):

| | off | on |
|---|---|---|
| value banked / game h | 196,708 | 196,209 |
| damage on Logan / game h, every level | 503 | 436 |
| ...from zoas | 150 | 111 |
| runs with a Logan death | 1 | 1 |
| pet deaths | 8 | 3 |

Kept: value and deaths level, less damage. Paired by seed the zoas' part is -35 a run (standard error 18), the value
-1,400 a run (4,223): the zoas' gain is near the draw's edge, the value's change well inside it. No rule was batched alone,
`TO_PET_WALK_AT` (the one the review called unmeasured) neither, and no Winterlands batch was run.

### Tidal Tomb: the nest crab's dig read after it went under (nightly 2026-12-20)

The damage review's `tidal_tomb 1: dungeon-nest crab: *digs*` row (355 an hour on Logan over the window's runner time on
level 1, flagged `telegraphed`, `beyond radius 1`): 15 digs on Logan in 6 runs of 2026-12-18/19 (-9 to -32, 8 before
the dig marks of e903dd8, 7 after). Of the 7 after, the runner's log has the dig line ("... N off digs: it comes up on
...") for 4 (18:25, 18:38, 18:58, 19:44) and Logan was hit anyway (the step 2+ off came late, or the walk "out of charge
reach" took him past the mark); 3 have none (19:13, 19:29, 21:20). The crab goes under (0x1D) about 0.5 s after its '*digs*' and the tick
reads an emote 0.45-0.82 s late (sim.link `EMOTE_LAG_S`), so the tick often finds no crab in the world, and
`Team.emote_watch` dropped an emote whose speaker had no tile; one more (19:29:20) was a crab not yet named ("duck: the
idle  0x000C1CCA"), no kind.

- **Replay** (scratch `replay_dig.py`, the night's directory): each of the 15 moments from `play_review.py --moment`
  (Logan, the pets and the crab at the '*digs*' second, the tile the number landed on), the crab digging at once at the
  one of ours nearest that tile, the runner warmed 3 s into the fight as live (the song up, the pets guarding), then put
  back on the cue's tiles; each emote lag of 0.45, 0.64 and 0.82 s. The runner before the rule: Logan hit in 12, 12 and
  14 of 15, the dig line logged in 2, 2 and 5; avoided at every lag 1 of 15. With `tamer.DIG_GONE` (the marks from the
  tiles we and the pets stood on at the emote, `pos_hist` as `CUE_TILE_THEN`, the kind its label or the emote's widest
  digger): hit in 0, 2 and 8 of 15; avoided at every lag 7 of 15. At 0.82 s the read leaves 0.7-1.2 s of the dig's
  1.52-2.06 s for two steps.
- **Test**: test_sim `test_tidal_dig_gone`, the damage review's worst dig (18:38:37: Logan (6644, 2038), the pets
  (6644, 2040), the crab (6646, 2036) awake on him; -32 live) under the 0.82 s lag: with the rule no dig on Logan, without
  it -18 as live.
- **Batches** (the 2026-12-19 Tidal Tomb data; the level 1 pairs from one tree, `--set tamer.DIG_GONE=False` against it,
  with the night's lag draws `ANIM_LAG_S`, `WAR_LAG_S`, `EMOTE_LAG_S`; the level 3 pair the tree before the rule against
  the tree with it, nothing else apart):

  | batch | DIG_GONE | runs with a Logan death | on Logan / h | the dig on Logan / h | value banked / h |
  |---|---|---|---|---|---|
  | level 1 under lag, 96 runs seed 17 | off | 0 | 233 | 113.1 | 97,019 |
  | same | **on** | 2 | 122 | 9.8 | 95,269 |
  | level 1 under lag, 96 runs seed 117 | off | 4 | 249 | 96.7 | 94,405 |
  | same | **on** | 0 | 139 | 14.9 | 96,111 |
  | level 3 (the night's parity batch), 96 runs seed 17 | off | 8 | 1,053 (level 3) | | |
  | same | **on** | 10 | 1,038 (level 3) | | |

  Over the three pairs 12 -> 12 runs with a Logan death of 288, the damage on Logan on level 1 -45 %, value the same
  (95.7k an hour either way on level 1): kept by AGENTS.md's rule. Winterlands' snow serpent '*submerges*' is a dig too:
  seed 117, 96 runs, 2 -> 2 runs with a death, points 33,943 -> 33,950.

### Tidal Tomb: the loot tile looked at again, the idle gripper by the teleporter (nightly 2026-12-25)

Three findings of the window's run reviews, each replayed first (docs/HUNT_LOOP.md has the rules):

- `loop_hunt.LOOT_REJUDGE`: the walk to a corpse ends when an area hit's reach or an awake melee monster comes over the
  tile it goes to (live 2026-12-24 17:17:27 -32, 00:09:45 -38). `test_loot_rejudge`: 9 off the daemon instead of 3.
- `tamer.LOOT_IDLE_NEAR`: no loot walk to within `LOOT_SHOT_NEAR` 5 of an idle shy monster with no pet as near (live
  2026-12-25 00:41:59 -48; the same ledge as 2026-12-19 15:02:26). `test_loot_idle_near`.
- `loop_hunt.DASH_IDLE_GRIP`: no dash for the teleporter past an idle gripper (live 00:54:02, 47 and held).
  `test_tele_dash_idle_gripper`. The two replays of a crowd there are the same run for run with it on and off
  (sim/fight1627.py 24 seeds: 7 deaths; sim/fight1619.py: 0).

Batch (Tidal Tomb 3, the avoid box, restocked, 48 runs seed 17, these three and `tamer.MARK_AHEAD` off -> on): runs with a
Logan death 5 -> 6, value banked 238.9k -> 243.8k an hour, damage on Logan 181 -> 163 an hour, pet deaths 59 -> 65. Paired a
run: value -3,016 +- 8,444, damage -13 +- 13. Level: one seed's death gone (33), two new (49 a swashbuckler and a
scourgeon, 61 a pincer crab and a shellpod, minutes after the first step that differed). Kept for the live moments.

### Tidal Tomb: the walk in's hold (nightly 2026-12-24)

Run reviews hunt-20261224-001353-5d2f findings 1 and 2 and hunt-20261223-232703-2cd5 finding 3; the damage review's
`tidal_tomb 1` rows for the nest crab's `*digs*` and the oozing noughtilus's ooze. Of the 20 digs on Logan on level 1
since 2026-12-20 (the pets-first walk on), 10 came up on him standing in a lead's hold (`lead_pets`).

- **Where a dig lands** (`scratch digs.py`; six captures, 148 digs with an up record, 135 beside one of ours): on the
  tile its target stands on as it goes under, 0.5 s after `*digs*`: one of ours on that very tile at +0.5 s in 127 of
  135, at the emote in 88, at +0.4 / +0.6 s in 112 / 104, at +1 s in 58; within 1 of it at +0.5 s 135 of 135. `World` took the
  tile of the emote (n=6). Now `tidal_tomb.json` "dig" `lock_s` 0.5 and the brood reads its target's tile as it goes under.
  Four of the digs on Logan came up beside the tile the runner's step-off had taken him to.
- **`All Kill` at one the pets don't see** (`World` `PETS_NEED_SIGHT`): of the walk in's 137 'All Kill' leads of
  2026-12-20 to 24 (task logs, `los.Sight` from the pets' tile), the monster ended on Logan in 19, no pet seeing it in any
  of the 19 (the singing noughtilus at (6630, 2028) from (6632, 2024), the oozing one at (6637, 2017) from (6646, 2020));
  in the captures the pets with the line went within 0.22-0.74 s (30 of 30), without it they stood, their war flag on
  0.07 s. As know #17408 at the Winterlands (n=3). A pet without the line now ignores the order and keeps its mode.
- **The runner** (docs/HUNT_LOOP.md "The transit walks", "A dig read late"): `tamer.DIG_LOCK` (the marks at the lock),
  `loop_hunt.LEAD_GUARD` (no 'All Kill' no pet can take: 'All Guard Me', the walk's fight from its wake), `LEAD_EYES`
  (the hold steps off a hit due and out of an awake area hitter's reach).
- **The live moments replayed** (scratch `replay.py`: the capture's tiles, the runner's walk from the hold's start, the
  live lags; the damage on Logan before -> after): 01:41:25 (12 seeds) 894 -> 71, the dig 208 -> 0; 02:15:47 (12 seeds) 835
  -> 67, the dig 198 -> 0; 00:16:11 (the ooze) 303 over 8 seeds -> 34 over 6.
- **Batches** (level 3, normal week, the live lags, 36 runs seed 17, the widows' damage of this night in; before =
  `--set loop_hunt.LEAD_GUARD=False loop_hunt.LEAD_EYES=False tamer.DIG_LOCK={}` on the same tree):

  | | before | after |
  |---|---|---|
  | runs with a Logan death | 10 | 8 |
  | value banked / h | 189,300 | 199,067 |
  | damage on Logan / h on level 3 | 355 | 292 |
  | damage on Logan / h on level 1 | 1,004 | 623 |
  | the nest crab's dig / h on level 1 | 120 | 14 |
  | the noughtilus's ooze / h on level 1 | 142 | 99 |
  | the bottomfeeder's feed / h on level 1 | 9 | 0 |

- **The ooze is not gone in the simulator, and its rate there is not live's.** Live since the pets-first walk (2026-12-20,
  2.9 h on level 1): 52 an hour on Logan (digs 171, feeds 26), 4 of its episodes in a lead's hold; an awake noughtilus
  within 2 of Logan 2.3 % of its time (1,851 s awake over some 100 crossings, 18 s each). Ten simulated crossings: 11 % of
  129 s each. What is left comes in fights with several of level 1's monsters up at once, Logan stepping from one's reach
  into another's; a stand-off every 0.4 s changed nothing (124 -> 106 an hour, 10 crossings), nor did a keep of 4 for it
  over 6 crossings with the eleven monsters below still in (48 -> 60); over 48 without them it did (below).
- **Eleven monsters stood on the walk in that live has not** (`spawns_dropped`): spawn points of one first sighting each
  in October. 117 visits of 2026-12-19 to 24 (five captures) passed within 12 tiles of each, one of its type within 6 of
  it at first sight in 0-8 of them; the 18 kept points passed as often had theirs in 25-90 %. First crossings from home
  under the live lags (24, seeds 17-40; live: 96 crossings, 107 s, 1.7 noughtilus kills, 54 / 31 / 10 / 3 % of the time
  0 / 1 / 2 / 3 monsters awake within 12): 254 -> 167 s, 3.8 -> 2.7 noughtiluses, 39 / 30 / 17 / 7 -> 47 / 36 / 13 / 3 %;
  the ooze on Logan 118 -> 83 an hour (70 over 48 crossings, seeds 17-64; the dig 16, the feed 0). The batches above are
  from before this.
- **The ooze's keep a tile wider** (`keep_r` 4 in its special, `tamer.AREA_R`; 3 before): 48 crossings, seeds 17-64, the
  same snapshot but for it, the live lags: the ooze on Logan 70 -> 25 an hour (seeds 17-40 83 -> 32, 41-64 58 -> 19), in
  15 -> 9 of the crossings; all damage 16.6 -> 14.0 a crossing, the dig 16 -> 0 an hour, the feed 0 -> 11; the median
  crossing 170 -> 176 s, no death in either; one walk in of the 48 given up (the pets not within 3 at the teleporter) to
  none. First crossings only, no level 3 batch. Test: `test_tidal_ooze_keep`. What follows is with the keep of 3.
- **A keep of 5, tried and left out (nightly 2026-12-25):** Tidal Tomb 3 under the live lags on that night's joined runner,
  96 runs (seeds 17-64 and 65-112), 4 -> 5: the ooze on Logan 51 -> 33 an hour on level 1, but the halves went 55 -> 3 and
  47 -> 62; all damage there 496 -> 307, runs with a Logan death 7 -> 3, value an hour level. Two replays got worse with it:
  `test_tidal_lead_ooze` (12 of ooze on him in seed 2, none before) and `test_tidal_grip_kill` (no 'All Kill' at the gripper
  in seed 1). Worth another look with those two solved.
- **What was left of the ooze:** 3.3 on Logan a simulated crossing to live's 1.5 (since 2026-12-20). In the traces
  the noughtilus comes at a pet standing 1 off Logan on 'All Follow Me' or 'All Guard Me': he steps 3 off, the pets come
  up beside him again or it takes its tile beside them, 2 from him, and oozes before his next step. Within 2 of him
  9-11 % of its awake time, live 2.3 %. Tried on the same 24 seeds, neither shown to help (83 an hour without), not kept:
  'All Kill' at it as it comes on (the boiler's rule, `AREA_KILL`) 68, and in place of the walk's fight's 'All Guard Me'
  too 84; a lead's hold ending for another awake monster coming on 72.
- **Tests:** `test_tidal_l1_spawns`, `test_tidal_lead_unseen` (01:41:25), `test_tidal_lead_ooze` (00:16:11), `test_tidal_lead_feed` (the feed's and
  the ooze's worst, 2026-12-19 13:37:28 and :42), `test_tidal_dig_tile`.
- **The red at level 2's arrival (02:34:32):** docs/HUNT_LOOP.md "Back up through the teleporter we came by".
- `run.py --json` has `player_damage_off_kind`: the damage on Logan off the hunting level by `"<transit box>: <kind>:
  <attacker>"` (the walks in; `player_damage_kind` counts the level's own only).

### Tidal Tomb: the two deaths on level 2 (nightly 2026-12-25)

TODO `tt2-two-deaths`; docs/HUNT_LOOP.md "A shooter no pet fights", "Nor a walk the pet doesn't outlive".

- **02:49:58-50:12** (hunt-20261225-023259-8ea5), rebuilt from the play review. The merged nightly's code still walked
  it from the 02:50:04 layout: the stand-off's tiles all lay in some awake shy monster's shot and the cover's (6871,
  2017) too, judged from itself (the soulcatcher's, at us 3 shots of 100), so any tile was as good and (6875, 2020),
  in the drowned mariner's shot, was taken; the cover had taken (6871, 2017) as out of every shot, the pets then
  nearer the soulcatcher than where he stood. `tamer.STANDOFF_LOOSE`: the shooters no pet fights are counted by
  themselves, the AT_PETS kinds left out till they shoot us, and no stand-off ends on or crosses a tile more of them
  reach than here. Replay, 6 s: on the mariner's tiles before, never after (`test_standoff_loose_shooter`).
- **The mariner left to Logan**: `Team.patrol_watch` took the pets as on it at 02:49:54 because a pet in war mode
  stood within `PET_REACH` (12) of it; they stood 10 off, fighting the voidfin that had met them on the way. 'All
  Guard Me' at :57 brought them onto the soulcatcher, awake since :55. The mariner's hits on Logan at :57.98 and
  50:00.13 fell inside `GUARD_REPEAT_S` (8 s), so the guard for them went out at 50:06.88 and took no pet off its
  fight. Not changed: guarding pets don't leave a monster they fight.
- **02:30:49-58** (hunt-20261225-012423-c37b), rebuilt: the same 21-step route. `tamer.TO_PET_LASTS`: FlUOrencePugh,
  64 % to 13 % in 5 s, lasts 1 s, the walk and the channel take 11 s: no walk; and a pet that dies on the way ends the
  walk (live it went on 4 s to her ghost). A single drop is no rate: without that `test_zoa_dip` lost a channel of 3
  in one seed of 3 (`test_to_pet_too_late`).
- **Live, the window's hunt task logs**: 4,765 walks to a hurt pet with a route, 146 of 16 steps or more; 8 of those
  pets were dead within 12 s (5 %), against 47 of 3,421 (1 %) at 5 steps or fewer. A cover within 3 s of a stand-off's
  arrival 83 times, 27 of them a drowned mariner's.
- **Batches**: Tidal Tomb 3 (it fights through level 2), normal week, 24 paired seeds from 17, both rules in one arm:
  runs with a Logan death 3 -> 3 (the same three, unchanged), value 342,874 -> 339,714 an hour, damage on Logan on
  level 3 188 -> 157 an hour, pet deaths 32 -> 30; on level 2 on the way
  6,493 -> 6,472 points in 5.9 -> 5.6 h (level); 18 walks refused; 12 of the 24 runs the same to the point. Level 2
  has only its before (48 runs: 3 with a death, 208,998 an hour, 521 damage an hour): its
  after was stopped for level 3's, not run. Both on.

### Tidal Tomb: other players shoot from range (nightly 2026-12-25)

Run review hunt-20261224-192936-0025 finding 2, `docs/NIGHTLY_TODO.md` `ranged-elsewhere`. The scenario's other players
(`--others`) already fought from up to `reach` 8 tiles, but nothing showed it: no effect was sent, so the runner could only
see the ones the monster had walked up to. `World._other` now sends an arrow (0xF42) with each of his hits from more than
1 off.

- **Live**: moving effects at a monster by players and pets not ours (notoriety 2 pets left out), all dungeons:
  capture 20261224_105200: players 1,329, 943 of them (71 %) from beyond 2 tiles, 111 from 9 or more; pets 338, 176
  beyond 2; 281 monsters traded shots beyond 2. 20261223_211309: 165 of 196 by players beyond 2; 36 monsters. From one
  shooter at one monster a shot every 1.4-1.6 s (median), 26 of 1,458 gaps over 8 s: `RANGED_S` 8.
- **The death** (19:35:26-55, giant astral zoa 0x3B1698): bolts at it from 7-9 off every 3.6 s by a blue player, two more
  by a pet beside him; at 19:35:49 its volley at him, two pets there, both of ours and Logan.
- **Simulator**, Tidal Tomb 3 (level 2 on the way), `--others`, before -> with `ELSEWHERE_RANGED` and
  `IDLE_PETS_GUARD`: 32 paired seeds, 11 played differently: runs with a Logan death
  5 -> 4 (seeds 34 and 43 lived, 48 died to a greater frenzyfin), value an hour 224,441 -> 239,035 (paired difference
  +7,564, 95 % -15,829 to +33,629: no loss shown, a gain not proven), damage on Logan an hour 165 -> 174, pet deaths 24 ->
  18, seconds spent waiting on another player's monster 34 -> 1. `idle_pets` never fired. Read it as level: seed 48 run
  again alone on the same code lived (0 deaths, 214,397 banked) and parted from its batch run at the 45th fight, so a seed
  doesn't repeat exactly and part of these differences is that [INFERENCE: the live store both read as prior, which moves].
  Kept for the live moment it fixes, not for the value.
  The with arm ran 48 seeds; the before arm's 48 were cut off by a time limit and 32 of them run again.

### Tidal Tomb: four run-review rules (nightly 2026-12-26)

Findings of the runs of 2026-12-25, each behind a switch in tamer.py, each with the live tiles as a test_sim test that
plays as live with the switch off.

| switch | live | the test, off -> on |
|---|---|---|
| `BARD_STEP_SAFE` | 15:11:45 a drowned mariner -32, 15:34:04 a combustive zoa's volley -35 | the step back into the shot the cover left -> none; to 6 off the pets -> sung from 7 |
| `FAR_HIT_KEEP`, **off** | shellpods' barrages 18:21:52 -44, 18:49:43 -34, 18:51:44 -40 | awake 8 off, 14 s, 30 seeds: 39 on Logan a fight -> 24; whole runs: worse (below) |
| `CAST_MARK` | 15:43:23 a soulcatcher -34 | beside the mark as it lands, hit in 3 seeds of 3 -> 2 off it, in none |
| `LOOT_FAR` | 16:38:22 an astral zoa's volley -27 | looted 5-6 off the pet it fights -> the corpse waits till it is dead |

- **All four together, off -> on**: Tidal Tomb 3 with level 2 on the way, 48 paired seeds from 17. Shellpods' damage on Logan
  +44 a run (95 % +22 to +66; an hour off level 3: 71 -> 152, their barrages 1,327 -> 2,917 in all), all damage on him +70
  (+5 to +136), runs with a death 3 -> 4 (one of the 4 to a shellpod), pet deaths 11 -> 24, gold banked level (-2,310 a run,
  -16,088 to +11,047). So `FAR_HIT_KEEP` ships off: what the arena halves, the whole run doubles. Which part does it (no
  hold any more, 383 early 'All Kill's, 274 steps out) isn't separated. The other three stay on: without the shellpods the
  damage is level (+26 a run, -34 to +87), the soulcatchers' is down 7 a run (-13 to -2; 19 -> 6 an hour), no corpse was left
  as held too long, kills are level. They have no batch of their own without `FAR_HIT_KEEP`.
- **The zoa of 15:34 was 14 off Logan**, past its reach of 12: its volley goes at the pets and at each of ours within 6 of
  them, so a rule by the distance to the zoa would not have caught it; the one by the pets does. The scourgeon was at about
  59 % (3,255 of its 8,000 hits dealt), not nearly down.
- **Shellpods, in the arena.** The kill order does the work. The step out of the 8 tiles, for when the pets can't be sent (something else
  awake), alone, 50 seeds, on Logan a fight (95 %): with the pets behind him 36 +-14 -> 19 +-8, beside him 37 +-10 -> 40
  +-8, at the live tiles 30 +-8 -> 35 +-11: a gain only where it draws the shellpod past the pets. For the vet tile of
  18:21:52 the room has no other: every tile in reach within 5 of the pet lies in the shellpod's 8. 18:49:43 (four
  monsters, both pets just raised) is not replayed.
- **Data.** Their barrage on Logan, 13 of each kind in 20261212_135714 to 20261224_105200, two numbers each (a fourteenth of the
  biolumen one's a single 22): the lighthouse one's 16-23 (median 19; the file had none), the biolumen one's 16-23 (median 21; the file held them as seen). Both / 0.81
  for his Song of Discordance: [20, 28, 24] and [20, 28, 25]. The soulcatcher's: docs/NOTES.md "Tidal Tomb: the
  soulcatcher marks its target's tile (nightly 2026-12-26)".

### Tidal Tomb level 3: dead to a red on the way to the teleporter up (2026-12-27 19:55)

`sim/fight1955.py`: the live layout and the red's live first steps, the razorfin dead at its live second (docs/NOTES.md, the
same title). A keep of 6 round it until then is fitted: the first route 170 steps (live 171), 70-72 from (7181, 2150) once
it is dead (live 70); the plain walk then stands 1 off him 6 s after the leave, as live. Off / on (`FLEE_TELEPORTER`):

- the live layout, seeds 1-48: runs with a Logan death 11 -> 5, home by the gate 37 -> 43, lowest hits median 36 -> 42,
  ropes 0 -> 101, the walk 38 -> 46 s, pets left behind 0 -> 2.
- with a keep of 4 (the first route 60 steps, past the razorfin and the red at once; not live), seeds 1-24 11 -> 9, 25-72
  9 -> 9, with none 6 -> 3: running past him early costs the simulator's red little (his casts want a stand), the long way
  round takes 15 s more and the red's damage is higher (4,059 -> 6,309). Over the four sets 37 -> 26 of 144.
- the deaths left are mostly on level 2, he through the teleporter after Logan and a monster there with him.

### Tidal Tomb: the run review of 2026-12-27

hunt-20261227-191651-c8d6's findings 2 and 4, each alone against both off: `run.py --scenario tidal_tomb --level 3 --others
--prior` the main store, 96 paired seeds from 17 (79 game hours an arm). Finding 1 is the red flight above; 3 is
docs/NIGHTLY_TODO.md `passed-over-diver`.

- off: runs with a Logan death 9, damage on him 331 an hour, value 177,459 an hour, pet deaths 133.
- `tamer.BARD_STEP_NO_NEARER` (no bard step nearer an awake melee monster no pet holds): 7, 309, 177,276, 119; 35 runs
  played differently, value +2,514 +- 4,891 a run. **On.**
- `loop_hunt.LEAD_LEAVE_REACH` 2 (the pets first by an idle monster of reach 2+ on a planned leave's `--leave-via` legs):
  10, 335, 174,164, 134; 30 runs differ, value -2,039 +- 3,381 a run. **Off.**

### Tidal Tomb: the widows run at what wakes (nightly 2026-12-28)

A guarding pet waited in the simulator till a monster was within 2 of the one of us it goes for (`world.GUARD_ENGAGE_R`,
measured on Mount Petram in November with other pets: "Mount Petram: fixing the gaps", 2). Logan's two widows don't.

- **Live** (WorldRuntime replays of 20261223_211309, 20261224_105200, 20261226_071252, 20261226_112042, levels 2 and 3): a
  monster idle 3 s or more whose war flag comes on with both widows on 'All Guard Me', 5 or more off the nearest, that one
  within 4 of Logan; the first number on it with a widow within 3. Without Tidal Tomb's types (five captures of 2026-12-18 to
  12-25, 184 wakes, the most by chaos knights, malforms and blood serpents) the pet had moved 6, the monster 2.
- AlaFlambe and Bussin (casters; Ossuary and Cavernam, 34 wakes) moved 1: theirs stays as it was, as every other species'.

| median (p25-p75) | live, 1,061 wakes | the simulator before, 236 | now, 249 |
|---|---|---|---|
| war flag to the first number, s | 1.01 (0.86-1.43) | 3.3 (2.6-4.7) | 1.0 (1.0-1.2) |
| the pet moved | 5 (4-6) | 1 (1-2) | 5 (5-5) |
| the monster moved | 2 (1-2) | 7 (6-9) | 3 (2-3) |
| the fight's distance from Logan | 8 (7-8) | 3 (3-4) | 7 (6-7) |

- **The simulator:** a species' own `guard_engage_r` (`tamer/logan_wolf.json`: 11 for both widows, every scenario they play
  in): on guard such a pet takes a monster on one of us that near itself at once (`World._pet_think`; it looks the moment a
  monster wakes, `_warm`). `--set sim.world.GUARD_CHARGE=False`: as before. Test `test_widows_run_at_what_wakes`.
- The fights stood on top of Logan before: he stepped off the tank 58 times an hour on level 3 to live's 9, and most of what the
  scourgeon's sweep and the frenzyfin's frenzies did to him came from it.

Tidal Tomb 3, 96 runs, seed 17, `--week normal --others`, the runner the same in the first two columns; an hour on the level. Live:
hunt-20261227-191651-c8d6 and -195643-72a9, 1.00 h (parity.py's 95 % interval):

| | live | before | the charge | tonight's simulator and runner |
|---|---|---|---|---|
| steps off the tank | 9.0 | 57.9 | 8.0 | 8.2 |
| stand-offs | 58 (44-75) | 85 | 59 | 58 |
| dips | 34.7 | 23.3 | 36.7 | 35.7 |
| kills | 95 (77-117) | 79 | 84 | 84 |
| gold | 226,916 (201,694-245,922) | 170,605 | 179,908 | 180,715 |
| damage on Logan | 405 (149-723), 296 without the red's | 187 | 165 | 184 |
| on FlUOrencePugh | 33,838 (29,910-37,942) | 33,154 | 37,431 | 37,076 |
| on ScarletUOhansson | 17,822 (14,852-20,905) | 16,854 | 19,916 | 19,587 |
| the scourgeon's share of the damage on Logan | 0 | 0.12 | 0.01 | 0.03 |

The gold is the day's: 177,199 an hour over the week's 16.2 h (since 12-21), and 92.6 kills. Left: Peacemaking fails 1.8 x
as often as on the day (1.04 x the week's), the damage on Logan is 0.6 of the week's 311, the pets take 1.1 x live's.

- **Batches older than this one judged every rule about standing near the pets with the fight 3 tiles from him, not 8**: the
  stand-off, the step off the tank, the dip and what area hits cost him, for the widows' teams in Tidal Tomb, Winterlands and
  Aegis Keep (since 2026-12-18).

### Tidal Tomb: the day's runs of 2026-12-27 (nightly 2026-12-28)

hunt-20261227-191651-c8d6 and hunt-20261227-195643-72a9 (the second's coach never finished; read here instead). What hit Logan
that a player would have been out of, each rule with its switch and its live moment as a test:

| rule | live moment |
|---|---|
| `tamer.THEIRS_ASIDE`: the walks swing round another player's awake melee monster, a leave's legs too | 20:09:37-40 between his frenzyfin and razorfin: -22, 50 of bleed |
| `tamer.POPS_HELD`: no step out of bubbles or fire onto a tile another mobile stands on | 20:22:50 "stepping to" the grouper's own tile, 23 times in 2 s: -37, -30 |
| `tamer.ZONE_WAR_HOLD`: an area hit's zone holds 2 s after the war flag drops | 20:14:14 a cover 2 off the pets a giant astral zoa was on: -43 |
| `tamer.SPACING_WAY`: the step off the tank by a way out of every swing | 20:02:20 round a scourgeon, 1 off it: -25 and a Pressure stack |

- **Data**: razorfin, kelpdweller and clearwater grouper swing from 2 (docs/NOTES.md "Tidal Tomb: three more types swing from 2
  tiles"); capture 20261226_112042 in the calibration, no value of the scenario changed for it; level 3 has its own `reds`
  (`--reds`: they hunt level 3 with `--level 3`, 0.1 groups an hour; test `test_tidal_l3_reds`).

288 pairs, `--level 3 --week normal --others`, seeds 17 (twice, with the simulator before and after the kelpdwellers' dive) and
113, the four switches off / on:

| | off | on |
|---|---|---|
| runs with a Logan death | 13 | 12 |
| value banked an hour | 182,243 | 183,269 (+945 +- 2,162 a run, standard error) |
| damage on Logan an hour, level 3 | 170 | 189 (+8 +- 7 a run) |
| on the levels above it | 537 | 524 |
| a razorfin's bleed, spin and swing on level 2 | 46 | 35 |

Level: the pairs don't show a gain or a cost beyond their noise (the first 96 alone read 6 deaths against 1, the last 2 against
6). The four are on for the live moments their tests replay and P1/P3; the seeds they act in play out differently afterwards,
which is where the deaths move.

### Tidal Tomb: the kelpdwellers dive (nightly 2026-12-28)

docs/NOTES.md, the same title, has the 226 live dives. `specials` "dive" of both, on its own clock: under every 15-17 s for 3.3-5.2 s
(one in eight longer), up 2 off its target with one blow of twice its swing, the next swing a swing later. Their
swings are apart from it now: the giant one's every 5.3 s (4.1 with the strikes counted in), the kelpdweller's 25-38 every 5.7 s
(calibrate's 15-68 every 1.55 s). On both widows 13.6 a second alone, 11.0 as seen under his song, live 10.7
(`test_tidal_level3_pet_rates`); test `test_kelpdweller_dive`. It is out of reach for a quarter of its fight.

### Tidal Tomb level 2: dead with both pets down (2026-12-19 21:15)

Live 2026-12-19 21:15:06-16.70 (hunt-20261219-203304-a3c8, run review findings 1 and 3): both pets dead at the moongate
room, the stand-off's short walks kept Logan 1-3 off a voidfin, then two, and their strikes as they came up and their
spins took him 83 -> 0 in 1.6 s (docs/NOTES.md "Tidal Tomb: dead on level 2 with both pets down"; the rule:
docs/HUNT_LOOP.md "No live pet and a melee monster coming on").

- **The data, both arms of every batch below**: the voidfin's and greater voidfin's `melee_observed` `reach` 2 (the
  runner's keep-off from 2: "swings from 2; keeping 4+ off it"; in the simulator they close to 2, as live); the voidfin's
  dive `strike_player` [17, 45, 29] (n=6, the three live strikes added) and `travel_r` 7 (`World._surface`: up within 7
  of where it went under, live 0-7, median 2, n=62; before, it came up beside its target wherever he had run); the
  greater voidfin's spin and dive (`specials`, capture 20261219_115610; its wiki melee 70-80 gone: no swing seen).
- **Test** `test_no_pet_flee`: the 21:15:07.5 layout (both pets just dead, the voidfin 3 off on Logan, the zoa awake
  on him for a second, a second voidfin coming 4.5 s later), seeds 1-8, the scene to the first raise, the rule's leave
  or 30 s. Before (`NO_PET_FLEE` off): the stand-off's walk to (6857, 2022) as live, 1 death in 8, within 2 of an awake
  voidfin (not pacified) 43 % of the ticks, 505 on Logan with no pet alive. After: Peacemaking, then "no live pet: the
  voidfin 0x… 1 off; out of its reach to (6873, 2017), 12+ off, out of every awake monster's reach, on our trail": no
  death, 15 % of the ticks within 2, 426 on him, 7-13 off them at the farthest. Two first builds lost: the regroup's
  tile ranking (the trail before the steps) and its swing-only walk took him back past the voidfin that had followed
  him up the trail (23-25 steps round it, dead in 2 of 8); a walk first, Peacemaking from the tile after, 64 against 45
  on him (16 seeds).
- **Runs** (`--runs N --seed 17 --compare --minutes 60 --others --prior <a frozen copy of the store, 20:45>`, level 2:
  `--level 2 -- --vet-range 5`; level 3: the level-3 command of "the regroup after two pet deaths"; each pair back to
  back from one snapshot of harness/ (other sessions' edits between the snapshots moved the baselines), the rule on and
  off by `--set tamer.NO_PET_FLEE=…`):

  | batch | runner | runs with a death | value banked / h | damage on Logan / h | pet deaths |
  |---|---|---|---|---|---|
  | level 2, 16 runs, first build | off | 3 | 133,430 | 404 | 6 |
  | same | on | 3 | 133,430 | 404 | 6 |
  | level 3, 16 runs, first build | off | 3 | 144,948 | 425 | 31 |
  | same | on | 3 | 144,910 | 425 | 31 |
  | level 2, 64 runs, first build | off | 8 | 144,098 | 502 | 25 |
  | same | on | 9 | 141,102 | 537 | 28 |
  | level 3, 64 runs, first build | off | 19 | 141,069 | 405 | 102 |
  | same | on | 17 | 144,104 | 390 | 99 |
  | **level 2, 64 runs, kept** | off | 3 | 155,332 | 427 | 15 |
  | same | **on** | 3 | 155,332 | 427 | 15 |
  | **level 3, 64 runs, kept** | off | 24 | 133,885 | 372 | 99 |
  | same | **on** | 23 | 134,290 | 372 | 97 |

  The case is rare in the simulator: the rule acts in 0-7 runs of 64, and a run it never acts in nearly always plays
  the same in both arms (2 of 64 differed on the first level-3 pair). The first build's extra level-2 death (seed 64)
  walked off three times with no vet supplies left, then died on the time-up leave it had been on all along; the kept
  build leaves at once with no supplies to raise them and takes no walks off a leave's own walk. Kept, **on by
  default**: level 2 the same run for run, level 3 one run fewer with a death (seed 63: dead without it, 152,478 banked
  with it), value +0.3 %, damage the same.

### Tidal Tomb: the pets down, a diver under, no way off a fin (nightly 2026-12-26)

Four run-review findings of 2026-12-25 on level 2, each a switch in tamer.py and a replay of the live tiles in
test_sim.py:

- **The walk with no live pet stays on this side of the pack** (`NO_PET_FOUGHT_S` 30; 0: as before). Live 18:48:59
  (hunt-20261225-180559-ba32 finding 1): the mariner and the soulcatcher had just gone idle, so `no_pet_tile` saw only the
  frenzyfin and walked 27 steps past both and a shellpod, the raised pets behind him: 140 on Logan and two more pet
  deaths. Now every monster seen in war mode within 30 s counts, and no step goes nearer one in its reach or an idle one
  in its sight (`no_pet_near`, `side_way`); with no such way, one of at most 12 steps that comes up to 2 nearer, never
  beside one; the farthest tile when none is 12 off; the old choice when neither gets us 2 farther off. A pet raised ends
  the walk. `test_no_pet_near_side`: nearest to the mariner 1 -> 8, the soulcatcher 4 -> 9, the shellpod 3 -> 11, 27 steps
  -> 12. The landing's side can only be reached round a wall end 2 off the frenzyfin.
- **Off a diver that just struck Logan** (`DIVER_STRUCK`). Live 16:40:22-27 (hunt-20261225-160834-3511 finding 1): a
  voidfin's strike and spin, its dive, and `dip` back to 1 off the dive tile: -28 more, 29 left. A number of 16 or more on
  Logan with a diver within 3 marks it; from its dive, for 5 s, no dip and no walk to a pet that ends within its swim and
  strike (7 + 2) of the dive tile, and a walk of up to 12 steps out of that (`diver_off`). `test_diver_struck`: 11 off the
  tile when it can be up again, 4 without. `sim/fight1210.py` seeds 1-120, off -> on: the voidfin's damage on Logan
  24,420 -> 20,258, all damage 30,449 -> 26,261, runs with a death 59 -> 57. An earlier build, seeds 25-120: the refusals
  without the walk (`DIVER_STEPS=0`) 18,851 against 18,681 off and 16,245 with it: the walk is the gain. `dip` got no
  check of Logan's own hits: with the dive tile kept off, the live step in wasn't taken.
- **No loot walk with no pet to hold the fight** (`LOOT_PETS_LOST`). Live 18:49:24 (hunt-20261225-180559-ba32 finding 4):
  "lasts 1 s; no walk" for a pet at 3 % and "to the corpse" in the same second, 88 on Logan. Held while a monster is awake
  within 12 and every live pet was just given up on by `pet_too_late` or is under 20 % and losing hits; a pet's death with
  a monster awake stops the loot between items. `test_loot_pets_lost`.
- **Peacemaking first where Logan can't leave a fin's reach** (`PINNED_PEACE`). Live 15:11:08-13
  (hunt-20261225-151014-e2c3 finding 4): a razorfin in the mouth of the arrival's pocket, Discordance, its spin and bleed
  62. Capture 20261224_105200: 0 spins in the 639 s that 110 Peacemakings held a fin (one every 7.7 s else); 41 ended in a
  Barding Break, after 0.1-19 s (median 2.7), the next spin a median 1.6 s after that. `test_pinned_peace`, 24 seeds of
  20 s: 1,458 -> 1,110 on Logan; with breaks as quick as live's (`break_x` peace 12), 48 seeds: 4,492 -> 4,175. So it
  mostly delays the spin; the simulator's breaks are too rare for fins the pets are hitting.
- **All four, Tidal Tomb 3**, 48 runs, seed 17, off -> on: runs with a death 5 -> 4, banked an hour 577k -> 591k, kills an
  hour 405 -> 413, damage on Logan an hour 137 -> 150, pet deaths 14 -> 24. Kept on: the value is up with no more deaths,
  both within noise; the damage on him is not shown to fall in the batch, only in the replays. In the 48 runs the walk off
  a diver went 33 times and the first Peacemaking 18; no walk with no live pet and no loot stopped on level 3.

### The ghost run home (2026-11-29)

User 2026-11-29: after a death the runner takes the ghost out by the nearest moongate to Totem, has the healer there
resurrect it and the dead pets, waits for the mana and recalls home (docs/HUNT_LOOP.md). The simulator answers it as the
live server did in capture `20261129_120128` (the user's ghost walk to Sergio at Prevalia, 17:17-17:19).

- **Death:** body 0x192, hits 0, mana 0. The scenario's `death_gates` (Tidal Tomb level 2's 0x40049EB9 at (6863, 1982,
  -88), graphic 0x0F6C, hue 2825) are sent then, only to a ghost, and deleted (0x1D) at the resurrection.
- **The ghost** walks through every mobile, no monster takes it as a target, and stepping onto a gate (a death gate
  too) opens its "Moongate Destinations" menu. Its "All Follow Me" reaches its ghost pets, which follow it anyway; live
  pets don't take a ghost's command (`world.LIVE_PETS_OBEY_GHOST`). Ghost pets within 3 come along through a gate or a
  recall, as live ones do.
- **Healers** (scenario `healers`): Jacinda the healer at Totem (3862, 2883), body 0x190, notoriety 7, labelled "Jacinda
  the healer". Totem's 13 live landings are 6-27 route steps from her. The move that brings us within 4 of her from a
  tile outside that range, from any side, `HEALER_OFFER_GAP_S` (2 s) or more after her last offer (docs/NOTES.md
  "Jacinda's offer, measured": all 71 live offers came on that step; 29 of them on tiles our map puts out of her sight,
  so her sight isn't asked; the 4 steps in without an offer came 0.16-1.26 s after her previous one):
  - as a ghost: the resurrection gump 0xB04C9A31 (Accept 1, Decline 2) with the effect 14186 on us. Accept on the tile
    it opened on brings us back alive at full hits and mana 10. From farther than `RES_MOVE_R` (0) we get "You have moved
    too far from your original location to be resurrected." and nothing else.
  - alive with a dead bonded pet within 12 of us: "Resurrect Followers" 0x4C1DAFEB, one toggle per dead pet (10, 11,
    ...), Guide 1, Accept 2, Decline 3. A toggle press sends the gump again with that toggle drawn `9724 9721`. Accept
    with toggles selected: "I shall tend to thy creatures." and those pets alive at 10 %. With none selected: nothing.
- **Mana:** a point every 2.46 s while alive (live after the resurrection 10 -> 38 in 69 s). A tome charge recall needs
  11 (`escape.RECALL_MANA`) and spends it at the arrival (docs/NOTES.md: 74 -> 63). Below that we get cliloc 502625
  "Insufficient mana for this spell." and no power words.
- **Tests:** `World.doom(t, tile, r, pets)` kills us (and the pets) at a chosen moment or place.
  - `test_ghost_sim_tidal`: the server side packet by packet.
  - `test_ghost_home_tidal`: the runner on level 2 (`--at-hunt`), dead 3 s in.
  - The ghost leaves by the death gate (the nearest, 15 steps; the crimson gate is 49). It is resurrected by Jacinda,
    then the pets. The recall home is cast at mana 12, and the run ends at home with both pets.
  - `test_ghost_totem_landings`: the runner dead 3 steps from Maus 3's crimson gate, its Totem row set to each of the
    13 live landings in turn. Each time Jacinda's offer comes on the first walk to her, on a tile 4 off her, and the
    pets' on the first walk back. Before 2026-12-14 the sim asked her sight, and 7 of the 13 failed.

**[INFERENCE]:**

- The death gate's menu, never opened live: the gold gates' rows, Totem landing where theirs do.
- The resurrection gump's layout (the live packet was cut at 64 bytes); the pets' gump's texts and background (its
  buttons are live).
- The 12-tile reach for dead pets, and a toggle's second press unselecting it.
- Mana regeneration before a death at the post-resurrection rate. The recall is all the sim spends mana on.
- A ghost passing through mobiles (ServUO's `CanMoveOver`).
- `RES_MOVE_R` 0 follows docs/NOTES.md 1468 ("any step after it opens makes Accept fail"). It is stricter than live:
  at 17:18:11.94 the gump opened with Logan at (1688, 1554), he ran 2 steps west (confirms 17:18:12.14 and .24), and
  Accept from (1686, 1554) at 13.58 worked. At Totem, Accept worked from up to 3 tiles off the offer's tile, and the
  one refusal came from 5 (NOTES "Jacinda's offer, measured"). The strict rule proves the runner stops on the gump.
- `HEALER_OFFER_GAP_S` 2 s: RunUO's ResurrectDelay. Live, steps in 0.16-1.26 s after her previous offer got none,
  and 2.39 s after got one. The sim applies it to the pets' offer too, which was never measured.
- Since 2026-12-14 every death gate the captures saw in the scenario's dungeon (`harness/data/moongates.json`, seen
  only as a ghost; `escape.captured_gates`) joins the world as one of its `death_gates`, with the menu of its first
  death gate, else its first gate [INFERENCE: no death gate's menu was opened live]. `test_ghost_data_gate`: Tidal Tomb
  level 2, dead 21 steps from (6859, 2062) out of view, through it rather than the crimson gate 33 steps off;
  `test_ghost_petram_pocket`: Mount Petram level 2's arrival pocket, out by level 2's crimson gate (5639, 2888), 93
  steps, to Totem's north-west landing (3848, 2867), resurrected at (3858, 2885) as the 4 live ghosts from that landing
  were, then home.
- Only Tidal Tomb's, the Mausoleum's and Mount Petram's scenarios have `healers`. In the other scenarios a ghost leaves
  by their gold or crimson gates, and no healer waits at Totem.

### The corpse run (2026-12-13)

User 2026-12-13: after a death to monsters the next run fights to the corpse, loots it (the weapon and the crook
first, within the weight limit) and hunts on (docs/HUNT_LOOP.md "The corpse run"). The simulator's side:

- **Our corpse** (`World._player_corpse`, at every death of ours): on the death tile, 0xF3 graphic 0x2006 with our body
  as its amount and an 0xFF sub 0xDEAD naming our serial its owner, notoriety 2, "the remains of Logan Wolf", as live
  (capture 20261014_221341 22:17:57.76, the user's hand corpse run that day). The pack's kit goes into it (0x25 into
  the corpse; bags keep what they hold), but the kinds in `BLESSED_KINDS` (the tome: live the recall home after the
  resurrection [INFERENCE: blessed]); the gold pile with it, an empty one standing for the pack's. It decays after
  `PLAYER_CORPSE_DECAY_S` 900 s (each corpse's own `decay_s`; monsters' stay `CORPSE_DECAY_S`). [INFERENCE: ~15 min,
  docs/research/TRAVEL_DEATH.md §3.3; live its serial was still a corpse 11.7 min after the death and bones by 18; the
  simulator has no bones stage.] No worn items: the sim's kit is all in the pack.
- **`World.player_corpse(tile, kit, age_s, z, owner, name)`**: a test's corpse, ours by default, else another
  player's ("the remains of <name>", its 0xDEAD naming him). Opening another player's human corpse is allowed, as live
  (a criminal act), and counted (`human_corpse_opens`): the runner must never.
- **Looting our own** answers as a monster's corpse does (within 2 tiles, `LIFT_GAP_S`), but our own gold isn't loot
  (`gold_looted` unchanged) and every item counts in `own_corpse_items`. With `PACK_WEIGHT` the 0x11 weight adds the
  stones landed from our corpse (`pack_stones`: tiledata weight, gold 0.01 a coin, a bag with what it holds), sent
  after each drop.
- **Tests** (Maus 3; the record in the store, the next run started at the level's arrival with `--at-hunt`, our corpse
  at the live death tile (5216, 669) 70 tiles off): `test_corpse_run_record` (a death to a corpse eater: the record
  and our corpse with the kit but the tome; a red in view: none, an older record cleared), `test_corpse_run` (a corpse
  eater on the way fought first, the crook first, all six items, then the patrol), `test_corpse_run_expired` (16 min:
  no leg; 14.9 min: given up on the way), `test_corpse_run_weight` (`PACK_WEIGHT` (427, 450): the harp and the
  platemail left, the pack at 440), `test_corpse_run_not_theirs` (Lord Phaze's corpse on the tile never opened).
  Since 2026-12-13 the corpse on any floor of the dungeon (user: "It should do a corpse run no matter what floor the
  corpse is on"), `test_corpse_run_floors` on Mount Petram: a level 3 run from level 1's landing takes a corpse at
  (5555, 2776) on its walk in, before the strip; a level 1 run fetches one at (5573, 2880) on level 2 through the strip
  and comes back up level 2's strip; a level 2 run fetches one at (5705, 2808) on level 3 through (5571, 2879) and,
  with no way back up, leaves by level 3's crimson gate to Totem and home.

## The Ossuary (2026-10-28)

User 2026-10-28: "I've done a couple of runs of the Ossuary dungeon today, add it to the combat simulator". The third
scenario, `harness/data/sim/ossuary.json`, is built from his three visits that day (captures `20261028_165135` and
`20261028_182147`; docs/NOTES.md "The Ossuary: three visits by hand" has the facts). Every number carries its evidence
in the scenario's notes.

```mermaid
flowchart LR
  Home -- "tome row 'Ossuary'" --> Out["outside (1213, 2816)"]
  Out -- "entrance (1205, 2816-2817)" --> L1["level 1 (5927, 1316)<br/>golden gates (5926, 1326), (5870, 1310)"]
  L1 -- "west end (5786, 1326-1329)" --> L2["level 2 (5689, 1248)<br/>crimson gate (5672, 1277)"]
  L2 -- "south end (5683-5684, 1363)" --> L3["level 3 (5668, 1123): the hunt<br/>crimson gate (5577, 1095)"]
  L3 -- "north strip (5588-5590, 985)" --> L4["level 4 (4853, 2073)"]
  L4 -- "arrival row (4850-4854, 2073)" --> L3
  L2 -- crimson gate --> Totem
  L3 -- "crimson gate: the runner's leave" --> Totem
  Totem -- recall --> Home
```

**What was built:**

- **Four levels by a map flood fill**, all of Logan's steps walkable: level 1 (141 s there, walked through), level 2
  (831 s), level 3 (1,355 s; the hunting level, `area`), level 4 (322 s) at x 4825-5000, y 1744-2073, far from the
  rest. 14 teleporter tiles (also in `teleporters.json`), 2 golden and 2 crimson moongates.
- **A dungeon of two boxes.** A scenario's `dungeon.boxes` and `calibration.boxes` are now lists of boxes (the
  Mausoleum's and Tidal Tomb's one each): one box round levels 1-4 would take in Nusero, Pulma and Covetous. The recall
  rule (`escape.recall_forbidden`, `World.recall_allowed`), calibrate's region, the reds' walk graph and parity's
  dungeon filter read them.
- **214 spawns** from the first sightings (level 1 40, level 2 52, level 3 107, level 4 15). Two days' play, not the
  Mausoleum's 41-visit check.
- **`ossuary_kb.json`** (`kb_scan.py --location Ossuary`): 88 creatures. By hand, with their evidence: the ossuarian
  huntress (the hunter's row: her kills took 6,001) and fire priest (the priestess's), the spirit asp, the pocket
  beetle (its Tameables row, 4,000 hits from the capture), the plague frog.
- **`ossuary_observed.json`** (`calibrate.py --scenario ossuary`): 63 creature types.
- **Barding:** `bard.capture_d`, the maximum-likelihood d of the user's Discordances on 14 types with 3+ answers, all at
  E 123.
- **The way:** the tome row "Ossuary" lands outside; `runner.enter_via` the entrance, level 1's west end and level 2's
  south end, as Logan went 3 of 3 times; out by level 3's crimson gate to Totem, as he left twice.

**Specials** (scenario `specials`, each with its numbers in docs/NOTES.md):

- **Emote, then the hit `delay_s` later** (`burst` with `text` and `delay_s`; new: `World.delayed`): the phantasm's
  lament (out to 12, 1.5 s), the spectral terror's terror (11, 1.65 s), the sightless seer's plumb (12, at most 2 of us,
  1.03 s), the jackal spirit's ritual strike and the executioner's execution (on the one beside it, 0.75 s and 2.02 s),
  the deathbringer's rain of death (4, 2.25 s, a stacked bleed; 5 since 2026-12-15).
- **`repeat`:** the hierarch's channelled fire, 6 hits 0.5 s apart on its target from 1.0 s (on each of us within 2
  of it since 2026-12-16, its ticks with no sight check, `target_sight` false: "The Ossuary: the hierarch's channel and
  the beetle's charge (2026-12-16)" below).
- **`chance`** on a burst: each of us in reach hit with it (the lament's 0.72: 38 of 53 at 6-12 tiles).
- **`death_brood`** (new): 5 spirit asps at an apophite spirit's death, gone 5-10 s later, no kill and no loot.
- **Existing kinds:** the khamsin's charge, the rag witch's dematerialize, the brood beetle's pocket beetles and the
  plaguecaller's plague frogs (`brood`, its `*digs*` cue now optional: `cue` "").
- `tamer.AREA_R` now reads every scenario: the deathbringer's rain gives a stand-off of 5. The lament (12) and the
  terror (11) reach too far to stand out of.
- **Not modelled** (listed in `specials.note`): the anubite's blight, the hunters' nets, the lion warrior's spell
  parry, the firebrand's ignite, the embalmer's mixture, the discguard's disc.

**Our pets walk through each other and us** (`World._passes`, every scenario). Live they share a tile much of the time
(docs/NOTES.md); here they blocked each other. On level 1's one-wide ramp (5889, 1321-1329) the phoenix waited behind
the gravebug behind Logan until the walk in gave up: 6 of the first 8 runs.

**Runs** (24, seeds 3-26, from home, 30 game minutes, GraveRobber and AlaFlambe; 8.5 h on level 3):

| per hour on level 3 | sim | Logan's visits (22.6 min) |
|---|---|---|
| kills | 169 | 186 |
| damage to us | 1,294 | 4,669 |
| vet supplies | 95 | 213 |
| heal potions | 45 | 82 |
| discord success | 0.82 | 0.82 |

- 1 death in 24 runs (leaving with 50,695 gp: a jackal spirit, a sightless seer, a phantasm and an embalmer in its
  last 15 s); a pet died in 3. Banked 83,505 gp a game hour.
- 17 done, 7 aborted: 2 "the pets aren't within 3 tiles" at the first teleporter on a second visit's walk in (a
  skeletal archer on the ramp between them and Logan), 2 "AlaFlambe out of view for 30 s", 2 leaves past the 180 s
  grace (level 3's gate is 70-85 steps west of the crawl, through fights), 1 death.

**Open on the Ossuary:**

- **Damage to Logan is 28 % of the user's.** The user stood in the casters' reach (the laments alone put 1,268 an hour
  on him); the runner keeps out of their sight.
- **The walk in stops on the ramp** (5889, 1321-1329) to wait for the pets, where one monster blocks them. A four-wide
  stair is beside it (5882-5886, 1330-1333).
- **Other players** (25 and 12 seen; 4 reds on level 2) are not measured: no `others` or `reds` block, so `--others`
  and `--reds` are refused here. Since 2026-11-07 an `others` block from level 2 ("Level 2 walked whole by the runner");
  still no `reds`.
- Level 4 has no gate seen; its leave walks back up the strip.

### The fourth visit; runs per level for a shift (2026-10-31)

User 2026-10-31: "I just did another Oss run, look at it to flesh out the simulator and prepare a runner skill like the
Maus and Tidal Tomb ones for Oss". Capture `20261031_170158`, 20:37:19-21:13:33: level 3 for 20 min, level 4 for 10.5
(docs/NOTES.md "The Ossuary: a fourth visit, levels 3 and 4").

- **Calibration:** the capture joins `calibration.tags`; `ossuary_observed.json` now has 90 creature types.
- **Teleporters:** 7 more (also in `teleporters.json`). Level 2's arrival (5689, 1249) is the way back up to level 1.
  Level 3 reaches level 4 by a second, north-west strip (5651-5654, 950 -> 4950-4953, 2052, -80), and level 4 comes
  back by its east arrival (4952, 2052) and its south row (4853, 2073).
- **Spawns:** 55 more (35 on level 3, 20 on level 4), 269 in all. A new one counts only where the earlier visits
  couldn't see: its first sighting is more than 18 tiles from every tile they stood on. Seven of level 4's types are
  new: desert wind, dune revenant, dust storm, fire cobra, flame adderman, sandshark and spectraldile.
- **Two burst riders** (`World._burst`):
  - `disease` (`World._disease`): the anubite's exhale blights one of us within 12 (chance 0.3). It does 20-24 to
    Logan (24-26 to a pet) every 5 s, four times.
  - `root` (`World._root`, now shared with the pincer crab's pinch): the hunters' and huntresses' net roots everyone
    within 1 of their target for 5.1 s, with `*entangled*` over each.
- **Level 4's big hitters:** the cataphract's charge and shield bash (100 each), the dune revenant's grasp (101-103)
  and the colossal blazing beetle's charge (73-77).
- **Re-measured over four visits:** the lament's chance 0.74. The terror's reach is 12 at chance 0.9 (26 of 29 at 7-12
  tiles).
- **Barding:** `capture_d` now covers 22 types, at the E each song printed (123 on 10-28, 118 on 10-31).
- **Level 3 reference** (`trip`): 2,573 s, 124 kills, 2,653 damage on Logan, 47 heal potions.

**Runs for a shift**: the live team (`--team phoenix_incubus`: AlaFlambe tanking, Bussin), `--prior` the live store,
30 game minutes from home, `-- --vet-range 5 --crawl-learn-s 180`, each level's command (docs/OVERSEER.md §5
"Another hunt level by the user's word"), on the runner of af30814 (a planned leave gathers the pets first):

| level | runs | runs with a death | runs with a pet death | kills an hour on it | damage on Logan an hour | banked gp a game hour |
|---|---|---|---|---|---|---|
| 1 | 16 | 0 | 0 | 236 | 594 | 55,172 |
| 2 | 16 | 0 | 0 | 184 | 648 | 85,235 |
| 3 | 48 | **19** | 41 | 205 | 2,348 | 77,346 |
| 4 | 16 | **16** | 12 | | | 0 |

Before af30814 the same batches gave level 3 27 of 48 runs with a death; the rest moved within noise.

- **Level 3's deaths come from the new spawns.** Batches of 24 on the runner before af30814 (seeds 1-24, the same
  careers), each with one part of the change left out:
  - the 10-28 scenario as committed, nothing of this change: 5 deaths;
  - every change but the new spawns (the 10-28 spawns kept): 5;
  - every change but the nets: 17;
  - every change but the blight: 12;
  - every change but the lament's and terror's new numbers: 9.
- **Where they die:** 12 of the 19 deaths were to a jackal spirit and 5 to a hierarch (17 and 7 of 27 before
  af30814). Most came in the corridor west of level 3's arrival (x 5619-5649, y 1120-1135). On 2026-10-31 the user
  met a pack of 8 there within 25 s of arriving: 3 jackal spirits, 2 hierarchs, a phantasm, an anubite and a
  cryptwing. The earlier visits had only a fiery leaper there.
  - The user went through it with 312 damage and 5 potions in 5 minutes.
  - In the simulator a lone jackal spirit stands on Logan for 15 s beside a full-hits AlaFlambe.
  - The jackal spirit's share of its damage that lands on Logan is close to live: 5.0 % simulated, 3.7 % live
    (56 of 1,526 where it was the only monster beside the victim).
- **Level 4 isn't runnable.** All 16 runs died, most on level 3 on the way to the strip.
- **Bussin left behind on the leave:** 5 of 16 level 2 runs and 2 of 48 level 3 runs ended "not going back in:
  Bussin is not with us" (6 of 48 before af30814). Without the nets it was still 4 of 16 on level 2. The cause is
  not traced.
- **Phoenix and gravebug** on level 3 (24 runs): 14 deaths, against 5 with the old data.

### The hold for the disease shooters only (2026-11-07)

User 2026-11-07: "Yes make that change and try it in the simulator". `Team.to_pet` held the walk to a hurt pet for
every awake shy kind's shot; it now holds only for a corpse purger's or blightmare's (docs/HUNT_LOOP.md "Aggro"; live
cause in docs/NOTES.md "The Ossuary: the runner's first live run, level 2"). Batches, base 97d7d08 (a worktree) against
the change, both run at once from the same live store as `--prior`, 30 game minutes a run:
`--scenario ossuary --team phoenix_incubus --area 5581 1225 5689 1363 --runs 96 --jobs 14 --careers 14 --seed 1|97 --
--vet-range 5 --crawl-learn-s 180 --enter-via 1205 2816 --enter-via 5786 1327 --leave-gate 5672 1277` and Maus 3
`--runs 98 --jobs 14 --careers 14 --others --eerie --seed 17|115 -- --vet-range 5 --crawl-learn-s 180`:

| | runs | runs with a death | pet deaths | banked / h (Welch t) | damage on Logan |
|---|---|---|---|---|---|
| Ossuary level 2, base | 192 | 1 | 2 | 101,407 | 66,145 |
| Ossuary level 2, change | 192 | 1 | 1 | 98,950 (-0.6) | 71,542 (+8 %) |
| Maus 3, base | 196 | 9 | 0 | 137,671 | 124,643 |
| Maus 3, change | 196 | 7 | 0 | 139,081 (+0.5) | 129,486 (+4 %) |

The simulated Ossuary team (AlaFlambe and Bussin) rarely gets hurt enough for the hold to matter; the live pet it held
off, LayMore (body 293), isn't modelled. "not going back in: <pet> is not with us" ended 11 -> 12 Ossuary runs and
8 -> 11 Maus 3 runs.

### Pets locked on a monster a floor below them (2026-11-15)

The live stall and its fix are in docs/NOTES.md "The Ossuary: the third live shift" and docs/HUNT_LOOP.md "Pets locked on a
monster a floor above or below them". test_sim `test_pets_locked_off_floor` replays the layout on the Ossuary's map: the
pets on the wall top (5627, 1284, 0), a black cat at (5627, 1283, -20), the pets held in war mode until a command.
Before the fix: no 'All Follow Me' in 60 s, the pets still on the wall top, and Logan held. After: 'All Follow Me' 9 s in,
then the pets walk down the ramp and follow the patrol.
The batch: base 5462e61 (a worktree) against the change, run at once, the live store as `--prior`, `--scenario ossuary
--runs 16 --team phoenix_incubus --area 5581 1225 5689 1363 -- --vet-range 5 --crawl-learn-s 180 --enter-via 1205 2816
--enter-via 5786 1327 --leave-gate 5672 1277`:

| | runs | runs with a death | runs with a pet death | kills / h | banked / game h | runs with a pet left behind |
|---|---|---|---|---|---|---|
| level 2, base | 16 | 0 | 1 | 179.6 | 96,552 | 8 |
| level 2, change | 16 | 0 | 1 | 180.6 | 96,106 | 9 |

13 of the 16 seeds gave the same numbers on both sides. The simulator has no pet that walks onto a ledge by itself, so
the batch only shows the change costs nothing elsewhere.

### Level 3's deaths: the two-layer room west of the arrival (2026-11-15)

User 2026-11-15: "In a worktree diagnose and attempt to improve the deaths" (Ossuary level 3, branch `oss3-deaths`).
Batches: `--scenario ossuary --runs 96 --seed 1 --team phoenix_incubus --prior <the live store> --json -- --vet-range 5
--crawl-learn-s 180` (level 3, the scenario's default), each side from its own worktree, 30 game minutes from home.

- **Where:** 24 of the base's 39 runs with a death died in the room west of the arrival, x 5619-5638, y 1116-1141
  (9 on level 2's walk in, 6 elsewhere on level 3). Its whole floor has two walkable layers on the map: the land at z 0
  and a surface (0x049D, height 0) at z 20 over it, joined by ramps at the south (5623, 1135, z 15) and stairs out of
  the north (5619, 1115-1110). It is so live too (docs/NOTES.md "The Ossuary: level 3's two-layer room").
- **Why** (traces, the 30 s before each of the 24 deaths, one sample a second): a monster stood beside Logan hitting him
  with **no pet on its floor** for 247 of the 346 s it did, the pets 1-2 tiles off under or over it, at full hits.
  Pets on its floor but not on it: 72 s; a pet on it: 27 s. A pet's walk and a monster's go by x/y (within reach in
  x/y, they stop) and a melee swing needs 15 z or less (`World._attack`), so a pet under a jackal spirit at z 20 never
  swings at it; the same holds live for the server's pets [INFERENCE: ServUO's AI ranges are 2D; live 2026-11-15 the
  pets stood 6.5 min on a wall top over a black cat, docs/NOTES.md "The Ossuary: the third live shift"].
  Today's `Team.unlock` ('All Follow Me' at a pet locked 8 s) fired in 6 of the 24; it calls them to us in x/y, not
  onto our floor.
- **A second fault:** 11 of the 24 had 'All Kill' at the monster on Logan read as "dropped" a second later, then
  'All Guard Me': it had been passed over ("it can't see us from N tiles; skipping it for 60 s"), came on, and
  `Team.kill_order_over` reads a serial in `HuntLoop.skip` as dropped. 133 such lines in the batch.
- **Fixes** (docs/HUNT_LOOP.md "A monster on us that no pet reaches"): `Team.to_floor` walks Logan onto the nearest
  pet's floor beside it (route ≤ 2 x its distance + `TO_FLOOR_DETOUR_STEPS` 24); `pick_target` ends the pass-over of
  a monster that attacks us or the pets.

| level 3 | runs with a death | in the room | runs with a pet death | kills / h | damage on Logan / h | banked / game h | runs with a pet left behind |
|---|---|---|---|---|---|---|---|
| parent of 5e1a9d3 (5462e61) | 42 | 26 | 73 | 145.9 | 1,857 | 92,195 | 5 |
| base 5e1a9d3 | 39 | 24 | 76 | 144.6 | 2,085 | 97,288 | 13 |
| change, rejoin's detour (10) | 29 | 15 | 82 | 145.2 | 1,689 | 101,868 | 9 |
| **change** | **25** | **12** | 81 | 145.7 | 1,612 | **103,661** | 9 |
| change, `--never-aggro hierarch` | 40 | 11 | 60 | 171.9 | 1,894 | 97,362 | 3 |

- With the rejoin's detour bound, 96 of 153 walks onto the pets' floor were refused ("no route within 12-16 steps"):
  from the z 20 layer the way down is a ramp or the stairs. With 24: 104 walks, 86 arrived, 14 refused.
- The deaths by the monster with the most damage in the last 15 s: jackal spirit 14 -> 3, hierarch 9 -> 9, the others
  16 -> 13. The hierarchs are what is left in the room: their channelled fire (6 hits 0.5 s apart on its target) took
  Logan 93 -> 14 in 3 s in a pack of two (seed 41). `--never-aggro hierarch` moved the deaths elsewhere on level 3
  (22 there against 6) and is worse overall.
- Today's 5e1a9d3 isn't behind the level's deaths: its parent gives 42.
- **Level 2** (the live default; `--area 5581 1225 5689 1363 -- ... --enter-via 1205 2816 --enter-via 5786 1327
  --leave-gate 5672 1277`, 96 runs a side): runs with a death 0 -> 2, runs with a pet death 3 -> 1, kills / h 191.3 ->
  193.2, damage on Logan / h 429 -> 419, banked / game h 95,380 -> 105,321, pets left behind 28 -> 28. `to_floor`
  walked once in the 96 runs (at (5640-5643, 1277-1281)), in neither death run: seed 61 died with the pets 32 off,
  seed 91 to skeletal archers. 94 of 96 seeds differ between the sides (careers diverge), so 0 -> 2 is within chance.
- Tests: test_sim `test_to_pets_floor` (a jackal spirit on Logan at z 20, the pets at z 0 under them: the pets' damage
  on it in 30 s 3,175 before, all GraveRobber's, the phoenix none; 31,953 after) and `test_passed_over_then_on_us`
  (both fail before).

### Level 2 walked whole by the runner (2026-11-07)

User 2026-11-07: "Last night the hunt runner did several runs of Ossuary 2. Use the session captures to flesh out Oss
in the simulator." Capture `20261106_221216`: the runner's five visits on level 2, 6,151 s, Debuffy (a Bird of Paradise)
and LayMore (a lemura), AR 130 (docs/NOTES.md "The Ossuary: level 2 from the runner's capture"). The day's other Ossuary
capture, `20261106_180112` (21:20-21:23), is the user with his guild at a mini-boss east of level 2: kept out of the
calibration, its teleporters kept.

- **Calibration:** the capture joins `calibration.tags`; `ossuary_observed.json` now has 101 creature types.
- **Spawns** (`spawn_note`), Tidal Tomb level 1's rule: Logan came within 12 tiles of 95 % of level 2's floor (the hand
  visits 65 %).
  - Added 29: each an idle first sighting more than 8 tiles from every spawn of its type. New types on level 2: the
    black cat, sphinx, ghoul and temple guardian.
  - Dropped 6 of 2026-10-28: their type was never seen within 8 tiles in 1.7 h though Logan had them within 12 for
    321-1,145 s. Five were one pack by the stairs where four reds stood that day.
  - Level 2 has 75 spawns now. Respawns keep 120-300 s (live: a median 245 s after the latest death of the type).
- **Specials** (`specials`):
  - **The mummy's curse** (new): a self-centred `burst`, radius 1, no emote, with a `disease` rider. Everyone within 1
    gets six ticks 5 s apart (Logan 7-8, the pets 5). It comes 1-5 s into the mummy's fight, then every 15.5 s.
  - **The executioner's execution** re-measured: it hits Logan too (36-38), and a `bleed` rider follows (11-13 on
    Logan, 8 on the pets, every 3 s for 15 s). Every 8.04 s.
  - **The nets** re-measured: the first throw comes 0.3-1.5 s into the fight, from up to 12 tiles (`reach` 12). That
    is how all 19 of Logan's live nets came. Every 15.3 s, holding 5.08 s.
  - Not modelled: the embalmer's mixture (puddles, nothing on us; modelled since 2026-12-15: "The Ossuary: the
    blightwalker's blight, the burning mixture and the rain's reach"), the lion warrior's spell parry (the pet's spell
    reflected, 42-85 on Debuffy).
- **The runner keeps 2 off an awake mummy.** `tamer.AREA_R` reads every self-centred burst's radius, so the curse
  makes the mummy an area hitter (test_sim `test_area_hitters`).
- **Teleporters:** level 2's north-west corner (5670, 1225) into the mini-boss rooms, and the rooms' pair (also in
  `teleporters.json`, where (5670, 1225) keeps the crawl's walks off it).
- **A level's own live trip** (`runner.levels[].trip`, `scenario.select_level`): `run.py --level 2 --compare` compares
  with the runner's visits; a level without one prints "no live trip for this level". Its `gold_x` 0.65 is the
  Sanctuary week: the corpses held 0.65 x the wiki gold, so `--compare` divides the trip's gold by it.
- **Other players** (`others`, new; `run.py --others`): measured on level 2 the Mausoleum's way. Live, someone was in
  view 29.7 % of the time, 0.40 on average, 127 arrivals in view an hour, pet_share 0.69, no red. A player is
  `threats.identify`'s and must carry the 0x20 flag: unlabelled human-bodied ossuarians otherwise pass for players.
  The arrival rate, stays, linger and engage radius were fitted over 5 batches; the damage rules are the Mausoleum's
  [INFERENCE]. The block's `note` has the fit.

**Batches**, base 41c99df (a worktree) against the change, the live team as before (`--team phoenix_incubus`), `--prior`
the live store, seed 1, 30 game minutes from home, `-- --vet-range 5 --crawl-learn-s 180`; level 2 `--level 2 --area
5581 1225 5689 1363`:

| | runs | runs with a death | runs with a pet death | kills / h on the level | damage on Logan / h | met / h | banked / game h (Welch t) | "Bussin is not with us" |
|---|---|---|---|---|---|---|---|---|
| level 2, base | 56 | 0 | 0 | 194 | 632 | 233 | 102,286 | 18 |
| level 2, change | 56 | 0 | 2 | 201 | 668 | 259 | 103,278 (+0.4) | 20 |
| level 2, change, `--others` | 56 | 0 | 0 | 169 | 531 | 317 | 87,161 | 11 |
| level 3, base | 48 | 18 | 36 | 174 | 2,410 | 203 | 109,640 | 3 |
| level 3, change | 48 | 17 | 34 | 191 | 2,506 | 216 | 112,642 (+0.1) | 4 |

**Level 2 against the runner's visits** (`run.py --level 2 --compare`, the change's 56 runs):

| per hour on level 2 | sim | sim `--others` | live trip |
|---|---|---|---|
| kills | 201 | 169 | 124 |
| damage to us | 668 | 531 | 430 |
| vet supplies | 116 | 88 | 85 |
| heal potions | 11 | 11 | 6 |
| provocations | 25 | 15 | 15 |
| gold (the trip's at a normal week's rate) | 122,063 | 100,171 | 72,261 |
| discord success | 0.83 | 0.83 | 0.91 |
| peace success | 0.73 | 0.75 | 0.92 |
| monsters met | 259 | 317 | 232 |
| another player in view | | 34 % (0.44 on average, 126 arrivals in view an hour) | 29.7 % (0.40, 127) |

- Without other players the monsters met are within 12 % of live, but the simulated team kills 60 % more. With
  `--others` the kills come within 36 % and the vet supplies and provocations match. Most of the rest is the team
  (AlaFlambe and Bussin against Debuffy and LayMore), and the simulator's kills count the walk in. With `--others`,
  more monsters are met an hour (317): other players' fights bring them into view [INFERENCE].
- By type the met rates are within 2x, except the huntress (sim 24 an hour, live 12), the lion warrior (20 / 8) and
  the sand crawler (19 / 7), which are over, and the executioner (6.5 / 16), which is under.
- **Open:** the live team. The simulator has no Bird of Paradise or lemura species, so live and simulated runs differ by
  team as well as by world.

### The spike-trap field (2026-12-16)

The nightly's open gap ("Spike traps not in the sim: Ossuary L3 'unknown' 697/h live"); the facts are in docs/NOTES.md
"The Ossuary: the spike-trap field". `ossuary.json` `traps`: 32 tiles at x 5530-5538, y 1100-1103, the 18 seen go off
and the 14 the captures never stepped on [INFERENCE: every field tile stepped on off the lane x 5535 was one]; the
lane and the edge columns x 5529 and 5539 are none. `World._spike_trap`: Logan's step onto one (alive; not the pets')
puts the spikes (0x119B, 0x11A4) 1 east and 1 south, 4 up, for 1.0 s, then the line, before the step's confirm, and a
stacked bleed of kind "spike trap" (`player_damage_kind`; 5 every 3.0 s from 3 s after, 5 ticks; no song or
Discordance on it: `UNPREVENTABLE`). The summaries' `stacks.spike_traps` counts them. test_sim `test_spike_trap_world`.

**Batches** (Ossuary level 3, `--team phoenix_incubus` (AlaFlambe and Bussin, the live team) `--prior` the live
store, `-- --vet-range 5`; both arms with the traps modelled, base 62b5085 against the runner change, docs/HUNT_LOOP.md
"Spike traps"): seeds 17-112 (`--jobs 4`) and 2001-2096 (`--jobs 2` each, side by side), 192 runs an arm:

| | before (12-15 rule) | after |
|---|---|---|
| hunt hours | 76.0 | 73.9 |
| runs with a death | 14 (5 to the traps: 130-140 of them in the last 15 s, at (5552-5579, 1092-1097)) | 14 (none) |
| pet deaths | 73 | 65 |
| traps set off | 170 in 23 runs | 0 |
| spike-trap damage on Logan an hour | 52 | 0 |
| damage on Logan an hour | 1,639 | 1,506 |
| kills an hour | 255.7 | 257.7 |
| banked an hour | 172,912 | 175,120 |

By block: 17-112 deaths 6 -> 8 (4 of the 6 to the traps), pet deaths 29 -> 32; 2001-2096 deaths 8 -> 6, pet deaths
44 -> 33. The runs aren't paired: the walls change the A* searches and so the guards' clock reads, and a seed's run
parts from its twin on level 1. The change is kept. The simulator's runner sets the field off less often than live
(52 an hour against 697-732 live on level 3) [INFERENCE: its patrols cross the corridor less often than live's].

## Cavernam (2026-10-31)

User 2026-10-31: "I did a couple of Cavernam dungeon runs today. Add Cavernam to the simulator and create a skill for
running it like the existing Maus and Tidal Tomb skills". The fourth scenario, `harness/data/sim/cavernam.json`, is
built from his three visits that evening (capture `20261031_170158`, 21:15-21:47; docs/NOTES.md "Cavernam: three visits
by hand, dead on level 3" has the facts). Every number carries its evidence in the scenario's notes.

```mermaid
flowchart LR
  Home -- "tome row 'Cavernam'" --> L1["level 1 (6049, 602)<br/>golden gate (6049, 598)"]
  L1 -- "west end (5895, 605)" --> L2["level 2 (6042, 787)<br/>crimson gates (6011, 780), (6039, 831)"]
  L2 -- "strip (5978-5980, 765)" --> L3["level 3 (6008, 1152): the hunt<br/>crimson gates (6059, 1020), (5957, 1097)"]
  L1 -- golden gate --> Totem
  L2 -- crimson gate --> Totem
  L3 -- "crimson gate: the runner's leave" --> Totem
  Totem -- recall --> Home
```

**What was built:**

- **Three levels by a map flood fill**, one box each (the Ossuary's padded box overlaps level 3's west edge, where it
  has no floor). 4 teleporter tiles (also in `teleporters.json`), 1 golden and 4 crimson moongates. The tome row
  lands inside on level 1, so level 1 takes no `--enter-via`: `run.py --no-enter-via` drops the runner block's
  teleporters for it.
- **93 spawns** from the first sightings (level 1 42, level 2 24, level 3 27); one evening, so only 52-90 % of each
  level's floor is within 18 of where Logan stood.
- **`cavernam_kb.json`** (`kb_scan.py --location Cavernam`): 69 creatures; by hand the frost daemon (its row says
  Wilderness), the frozen remains (Location "?") and the polar bear (only a Tameables page). A kb_scan rerun drops
  those three.
- **`cavernam_observed.json`** (`calibrate.py --scenario cavernam`): 37 creature types. Its silicite, charoite and
  hoarfrost melee are other attacks; the scenario's `melee_observed` replaces them.
- **`upscale`** (new; `scenario.creature_spec`): hits x 1.5, gold x 1.6, and melee x 1.7 where the capture has none
  (`kb_melee_to_pet` and Logan's `player_melee_k`). Every type killed in view took 1.5 x its wiki hits; corpses held
  ~1.6 x the gold the other scenarios' do; swings on the pets were 0.76-0.95 of the wiki's mean (the Ossuary's 0.59).
  Cavernam was the week's Challenger Dungeon (user 2026-10-31). Another week's Cavernam would have no `upscale` block.
- **Barding:** `bard.capture_d` for 5 types with 3+ Discordances (E 120 and 115).
- **Level 3 reference** (`trip`): 469 s, 10 kills, 282 damage on Logan, 23 vet uses, 3 potions, 51,979 gp lifted.

**Specials** (scenario `specials`; song-corrected, the Mausoleum audit's rule):

- **The silicite's Silica Shards**, what killed Logan: `burst` `center` target, radius 2, `repeat` 3 a second apart
  from 1.52 s, each crash with a `bleed` stack (5 ticks 3 s apart). Every 15.9 s.
- **The charoite's crush**: 97 on its target's tile alone 0.87 s after its animation, every 15.7 s.
- **The frigid archfiend's chilling hit**: on everyone within 2 of its target. The chill itself isn't modelled (its
  size was never measured). The white wyrmling's was modelled the same until 2026-12-16: it is a cone (below).
- **The ursal throatsinger's shout**: 25-27 on everyone within 10, 0.65 s after `*shouts*`.
- **The acarid's burrow**: an on-hit stacked bleed, 26 a tick on Logan, chance 0.15 (the wiki's).
- **`action` on a burst** (new; `World._specials`): the cast animation sent at the cue, for the bursts with no emote
  (the silicite's action 12, the charoite's 11, the wyrmling's and archfiend's 5, the throatsinger's 27).
- **Not modelled** (in `specials.note`): the lemura's ward (the pets' damage reflected: no reflect kind), the frozen
  dead's frozen remains (harmless), the one-sighting specials (stalagfright, icy lurker, hoarfrost, cave gorger).

**Runs for a shift**: the live team (`--team phoenix_incubus`), `--prior` the live store, 30 game minutes from home,
`-- --vet-range 5 --crawl-learn-s 180`, each level's command (docs/OVERSEER.md §5 "Another hunt level by the user's
word"; level 1 with `--no-enter-via`):

| level | runs | runs with a death | runs with a pet death | kills an hour on it | damage on Logan an hour | banked gp a game hour |
|---|---|---|---|---|---|---|
| 1 | 32 | 0 | 0 | 180 | 823 | 106,015 |
| 2 | 32 | 0 | 0 | 119 | 93 | 124,907 |
| 3 | 48 | **2** | 1 | 111 | 364 | 149,233 |

- **Both level 3 deaths were the shards** (the last 15 s: silicite 88 and bleed 46; bleed 132 and silicite 46), as
  Logan's live death. The runner has no stand-off from the silicite's target: `tamer.TARGET_AREA` takes only
  target-centred hits every `TARGET_AREA_EVERY_S` 15 s or oftener, and the shards come every 15.9 s. The white
  wyrmling's hit (14.5 s) is in it: keep 3 from each pet in its reach.
- 2 of 48 level 3 runs ended "recall home failed (moongate: overall timeout (1800s + 180s to leave))": the leave's walk
  to a gate ran past the grace, as on the Ossuary's level 3.
- **Level 3 against Logan's visits** (per hour on the level): kills 111 against 77, damage on Logan 364 against 2,167,
  vet supplies 210 against 177, heal potions 11 against 23. As at the Ossuary, the runner keeps out of what the user
  stood in (he stood 1-2 from the tank through the shards).

**The white wyrms' chill breath (2026-12-16;** run review hunt-20261216-210157-0554, finding 1; docs/NOTES.md
"Cavernam: the white wyrms' chill breath"). Both wyrms' breath is a `spray` special (the ocean bedrock's kind): the
adult's action 4 (the wyrmling's 5), 1.33 s later a ring a 0.05 s down its 90-degree frontal cone, 6 tiles, at its
target; each of us in it hit once (Logan 33-48 unsung, the pets 46-53). The adult white wyrm wasn't in the scenario at
all (the 2026-10-31 visits never went west of 5970): three level 3 spawns from capture `20261216_203857`, its stats
the wiki's. `World._spray_step` takes a tile's ring within a tick of it (`max(ring_s, TICK_S)`: the wyrm's 0.05 s
rings fell between the 0.1 s ticks), and a provoked sprayer with no `damage_provoked` sprays `damage_pet`. The runner
keeps out of the cone and steps out at the wind-up (`tamer.SPRAY_R`, `SPRAY_ACTION` per kind, `SPRAY_AIM_R`), and
since then an awake monster coming at us is waited for, not walked to (`Team.coming`, finding 2). test_sim
`test_cavernam_wyrm_breath`, `test_cavernam_awake_held` (both failing on main's runner).

Level 3 (the default), 96 runs, seed 17, `--team "AlaFlambe, Bussin" --prior <the live store> -- --vet-range 5`;
before: the new scenario and simulator under main's runner (9e61f4f), after: with both rules:

| | before | after |
|---|---|---|
| runs with a Logan death | 6 | 3 |
| value banked a game hour | 169,783 | 171,547 |
| kills a game hour | 96.7 | 95.2 |
| damage on Logan a game hour | 1,262 | 1,139 |
| breaths / on Logan (hits, damage) | 605 / 178, 4,904 | 662 / 11, 330 |
| breaths on the pets (hits, damage) | 555, 19,932 | 410, 14,112 |
| runs with a pet death | 0 | 1 |

Every Logan death both ways was the silicite's shards and their bleed (once with a charoite's crush; the open item
below), none a wyrm's. Within a batch's spread (~4) the deaths' 6 -> 3 is no finding; the breath's 98 -> 7 an hour on
Logan is.

**Cavernam: the silicite's shards (2026-12-17;** docs/NOTES.md "Cavernam: the silicite's shards (2026-12-17)"). Every
Logan death above was the shards. Its special now says `area_keep`: `tamer.TARGET_AREA` takes it whatever its period,
so the runner keeps 3+ off each pet within 12 of an awake silicite. It also says `action_step`: on its action 12 the
stand-off steps off the pets at once, until 3.8 s after the cast. The fixed spot's walk back no longer goes into an
area hit's reach (`HuntLoop` "back to the spot"). test_sim `test_cavernam_shards_keep` (live layout 22:47:15: three
crashes on Logan before, none after). Level 3, 96 runs each, `--team "AlaFlambe, Bussin" --prior <the live store>
-- --vet-range 5`; before: e8ec28d (the white wyrms' change), after: this change:

| | seed 17 before | after | seed 113 before | after |
|---|---|---|---|---|
| runs with a Logan death | 3 | 2 | 4 | 2 |
| value banked a game hour | 171,547 | 175,994 | 175,321 | 175,968 |
| kills a game hour | 95.2 | 97.3 | 97.4 | 97.2 |
| damage on Logan a game hour | 1,139 | 144 | 1,197 | 200 |
| ...the silicite's crashes and melee, the bleeds | 341, 741 | 47, 62 | 370, 795 | 57, 76 |
| runs with a pet death | 1 | 0 | 0 | 0 |

The four deaths left are all a silicite on Logan himself (its melee from 1, then its shards round him): its target's
area follows him, so no stand-off gets out of it. That is an aggro question, not this rule's.

**Cavernam: the silicite's shards land where its target stood (2026-12-17 evening;** docs/NOTES.md of that name). Live
its crashes stay on the tile its target stood on at the cast's first frame (573 of 576 of ours at a crash hit if and
only if within 2 of it), and its target was Logan in 4 of the 6 casts that hit him in hunt-20261217-140603-d0ce. The
simulator's crashes followed their target. Now a special with `cue_tile` resolves its target at the cast and lands
each crash round that tile (`World._abilities`). The runner's `tamer.CUE_TILES` holds the tiles of ours within its 12 at
the first frame, Logan's own among them, as zones of 3 for its 3.8 s (`Team.cue_tiles`). test_sim
`test_cavernam_shards_on_logan`: live 14:11:51, the silicite on Logan 6 off, the pets 3 off him; three crashes on him
with `tamer.CUE_TILE` off, none with it on. Level 3, two blocks of 96 (seeds 1-96 and 1001-1096), `--team
phoenix_incubus --prior <the live store> -- --vet-range 5`, both on this simulator; before: `--set
tamer.CUE_TILE=False`, after: the rule:

| | seeds 1-96 before | after | seeds 1001-1096 before | after |
|---|---|---|---|---|
| runs with a Logan death | 0 | 1 | 0 | 0 |
| runs with a pet death | 0 | 2 | 4 | 0 |
| value banked a game hour | 202,530 | 202,644 | 202,662 | 202,440 |
| kills a game hour | 98.9 | 99.1 | 100.1 | 99.4 |
| damage on Logan a game hour | 357 | 314 | 325 | 295 |
| ...the silicite's crashes, its melee, the bleeds | 15.3, 14.0, 37.2 | 3.0, 6.3, 7.6 | 11.8, 12.6, 27.5 | 3.0, 6.6, 6.9 |

The one Logan death (seed 11, after) was a charoite's melee and crush on him, 56 + 55 from 100 hits in 0.3 s, 57 s
after the last silicite died. The 16-run batch of seeds 1-16 has the same run (before: none, 209 -> 95 an hour on
Logan). The pet deaths after were a frigid archfiend's with a crag daemon's and a walking avalanche's; before
(seeds 1001-1096) two walking avalanches', a rhinocerus beetle's and charoite's, a silicite's with a charoite's. The
silicite's share on Logan, about 52-67 -> 17 an hour, is the finding; the batches' value is unchanged. Live it was 342
an hour on Logan against the simulator's ~60 before the rule. Its wake took Logan in 8 of 13 live wakes with him the
nearest, so the simulator's wake rule (the nearest it sees, a tank's draw) puts the shards on him less often than live
[INFERENCE: not measured against the simulator's own wakes].

**Cavernam: the stand-off behind the pets from an awake monster (2026-12-17 night;** docs/NOTES.md "Cavernam: the
stand-off nearer an awake silicite than the pets"; run review hunt-20261217-170930-113f finding 1 (b), (c)). The tile
pickers' `aggro.View.stand_score` now weighs an awake monster with no pet within 1 of it, not seen fighting us or a pet,
as an idle one when it would see the tile before a pet (`aggro.AWAKE_FIRST`). In the simulator a monster's target
comes with its war flag (`World._think`, the nearest of us it sees), so the rule acts through the later switches
(`RETARGET_P`: a monster on a pet turns to Logan nearer it than its target; `_retarget_near` for the shy ones) and
the next wake's pick. With it, `tamer.DEFAULT_P24` (on in both sides; it never fired in these batches: the cue's own
step, `CUE_TILES`, moved him first) and the silicite's art on its crash tile (`art`). Level 3, two blocks of 96,
`--team phoenix_incubus --prior <the live store> -- --vet-range 5`; before: `--set aggro.AWAKE_FIRST=False`:

| | seeds 1-96 before | after | seeds 1001-1096 before | after |
|---|---|---|---|---|
| runs with a Logan death | 1 | 0 | 0 | 0 |
| runs with a pet death | 2 | 2 | 0 | 1 |
| value banked a game hour | 202,649 | 201,242 | 202,426 | 201,718 |
| kills a game hour | 99.1 | 98.9 | 99.4 | 99.0 |
| damage on Logan a game hour | 314 | 277 | 295 | 288 |
| ...the silicite's (crashes, melee), the bleeds | 9.3, 7.6 | 4.4, 2.5 | 9.6, 6.9 | 1.9, 1.7 |
| ...the frigid archfiend's, the crag daemon's | 164, 87 | 146, 72 | 137, 71 | 134, 91 |

The before columns are 17feea3's after columns again (value within 6 of them, damage the same). The one Logan death
before (seed 11) was the charoite's melee and crush of 17feea3's table; after, none. The pet death after (seed 1001-1096
block, seed 1002) was AlaFlambe under a silicite's and a charoite's hits, 7 off Logan. The silicite's share on Logan
fell to a half and a fifth, its bleeds to a third and a quarter; value 0.4-0.7 % lower. The Ossuary (level 3, the
scenario's default, 32 runs, seeds 1-32, the same arguments), the rule being shared: runs with a Logan death 0 and 0,
with a pet death 8 and 10 (pet deaths 18 and 11), damage on Logan 556 and 558 an hour, value 141,774 and 138,125 (three
runs aborted on the teleporter walk with the pets not by him after, one before). Kept: no Logan death more on either
dungeon, Logan's damage down on Cavernam and flat on the Ossuary.

**The crag daemon's wave, other players' fights (2026-12-17;** run review hunt-20261216-213850-725a, findings 1-3 and
the Seer's note; docs/NOTES.md "Cavernam: the crag daemon's wave"). The crag daemon wasn't in the scenario: five level 3
spawns from capture `20261216_203857` and its wave as a `spray` with a `width` (`nav.in_band`: a band along the line
to its target's tile, 1.0 + 0.2 x forward either side, 12 tiles; `World._spray_step` aims it at its target's tile at
the action). The frigid archfiend's chill reach 8 -> 11. A target-centred burst on another player or their pet
(`World._burst_target`, OTHERS) now hits each of us within its radius of that one. The runner: the daemon a band
sprayer (`tamer.SPRAY_BAND`, 3 off it too), another player's fight passed over at any hits, their target-area hitter
and its target kept radius + 1 off (`THEIRS_KEEP`). test_sim `test_cavernam_crag_wave`,
`test_cavernam_theirs_silicite`, `test_cavernam_theirs_prowler` (all failing on main's runner).

Level 3, 96 runs, `--team "AlaFlambe, Bussin" --prior <the live store> -- --vet-range 5`; before: the new scenario and
simulator under main's runner (e8ec28d), after: with the rules (`tamer.PET_KEEP_FAR` off: on, seed 113 had 12 runs
with a death against 3, the silicites' shards and bleed, value 165,183 an hour; docs/NIGHTLY_TODO.md
"archfiend-front-keep"):

| | seed 17 before | after | seed 113 before | after |
|---|---|---|---|---|
| runs with a Logan death | 4 | 6 | 3 | 3 |
| value banked a game hour | 171,707 | 170,945 | 176,197 | 175,989 |
| damage on Logan a game hour | 1,332 | 1,023 | 1,440 | 1,172 |
| the crag daemon's wave on Logan an hour | 250 | 11 | 256 | 9 |
| runs with a pet death | 2 | 0 | 0 | 1 |

The deaths are the silicites' shards and bleed (seed 17 after: 5 of 6, one charoite), as before: 7 -> 9 of 192 runs
is within a batch's spread; the wave's ~250 -> ~10 an hour on Logan is the finding. These batches ran before the
silicite's `area_keep` (59643dc, above), whose subject those deaths are.

### Cavernam: level 3's normal-week spawns and the walking avalanche's wave (nightly 2026-12-17)

The night's parity (Cavernam level 3, normal week, `--team "AlaFlambe, Bussin"`, runner args `--heal-in-place --vet-range
5 --xp-farm --until-amulet`, live 4 visits 1.50 h of hunt-20261216-210157-0554 and -213850-725a) had the simulator meet
no frigid archfiend, air dragon, arctic bullvore or barbed prowler on level 3 (live 13.3, 8.7, 6.0, 4.0 an hour; the
archfiend 14 % of the live damage on Logan) and the walking avalanche at 3.0 against 8.7 with no special: the
2026-10-31 Challenger visits never went where they live. Added from capture `20261216_203857`'s first sightings (one
spawn per cluster of 2+ within 5): four archfiends, three air dragons, two arctic bullvores, two barbed prowlers, three
walking avalanches on level 3, a winter wolf on level 1. The avalanche's wave (docs/NOTES.md "Cavernam: the walking
avalanche's wave": action 6, rings 0.05 s apart from 0.61 s down the crag daemon's band, 12 tiles; Logan 29-47 as seen)
is a `spray` with a `width`, and the runner's band sprayer (`tamer.SPRAY_R`/`SPRAY_ACTION`/`SPRAY_AIM_R`/`SPRAY_BAND`).
test_sim `test_cavernam_avalanche_wave` (the runner's part fails without the tamer entries: Logan hit at 3.9 and 19.9 s).

96 runs, seed 17, before: main at 04:03; after: the branch at 84d8fa2 (the night's loot-pace commit in, no other
agent's edits) with these changes (a file snapshot):

| | live (95 %) | before | after |
|---|---|---|---|
| kills an hour | 78.5 (65.0-98.6) | 118.5 | 122.8 |
| damage on Logan an hour | 1,227 (935-1,706) | 310 | 500 |
| potions an hour | 33.3 (24.7-43.9) | 5.2 | 11.6 |
| met: frigid archfiend / walking avalanche an hour | 13.3 / 8.7 | 0 / 3.0 | 7.8 / 7.6 |
| the walking avalanche on Logan an hour | ~99 (4 numbers) | 0 | 49 |
| runs with a Logan death | 0 deaths live | 0 | 0 |

The simulator's kills stay ~1.5 x live and its damage on Logan ~0.4 x: the crag daemon's wave (live 38 % of it, the sim
18 %) and the lightning on all of ours (docs/NOTES.md "Cavernam: the crag daemon's wave", not modelled) are the bulk of
the gap left. The same batch run on the shared worktree with other agents' then-uncommitted runner edits had 5 runs of
96 with a death, all the silicites' shards; the snapshot without them none.

**Open on Cavernam:**

- The lightning on all of ours at once (17-29, also with no daemon near; docs/NOTES.md) and the walking avalanche's
  `first_s` are not measured.
- A silicite that takes Logan rather than a pet (all four deaths left after 2026-12-17).
- Other players (21 seen, no reds) are not measured: `--others` and `--reds` are refused here.
- Level 4 (below) from one evening by hand: 80 % of its floor lies within 18 of where Logan stood; the rest (most of it
  x 5400-5458, y 3100-3199, and north of y 3050) has no spawns; the
  frostbark's and haunter's numbers on Logan are 0.1-0.15 x live (the runner keeps out of a caster's sight, the user
  stood in it); the 0xA9FE / 0x6DF1 ground art before 6 numbers on Logan is not attributed.
- The upscale holds for a Challenger week only; its factors on spell damage weren't measured.

### Cavernam: the crag daemon's first wave and the live lag (2026-12-17)

The night's parity had the crag daemon at 38 % of the live damage on Logan and 18 % in the simulator, left open. Two
reasons, neither in the scenario's numbers (docs/NOTES.md "Cavernam: the crag daemon's first wave"):
- The live side ran the runner of 2026-12-16, before f2c85c7's band rule; the batch runs today's.
- The simulator's runner answers a cue at once. Live it answers late: the step out of the ocean bedrock's cone went out
  0.05-1.94 s after its action (median 1.37, n=32, captures 20261212_124143, 20261212_135714). So the crag daemon's
  first wave, 0.6-2.5 s after its war flag and 1.26-1.66 s after its action at 6-10 off, hit Logan live (6 of 12, on
  its line behind the pets) and never in the simulator, which stepped him out in time.

`sim/link.py` has the live lag as two switches beside `EMOTE_LAG_S`: `ANIM_LAG_S` (each animation reaches the runner
a draw late) and `WAR_LAG_S` (a monster's war flag shows the runner a draw after it came on), off by default. With the
32 live values on both:
`--set "sim.link.ANIM_LAG_S=(0.05,0.09,0.19,0.33,0.37,0.45,0.73,0.81,0.86,0.98,1.09,1.14,1.2,1.26,1.31,1.34,1.37,1.37,1.37,1.41,1.47,1.52,1.56,1.61,1.62,1.62,1.74,1.76,1.78,1.91,1.93,1.94)"`
and the same for `WAR_LAG_S`.

Level 3, 96 runs seed 17, `--week normal --team "AlaFlambe, Bussin" --prior <the live store> -- --heal-in-place
--vet-range 5 --xp-farm --until-amulet`, one file snapshot for all five batches. "12-16 runner": the crag daemon taken
out of `tamer.SPRAY_R`, `SPRAY_ACTION`, `SPRAY_BAND` by `--set` (the live runs' rules); "before": `tamer.BAND_KEEP`
False (main's runner); "after": on (docs/HUNT_LOOP.md "The crag daemon's wave"). Damage is each run's on Logan over its
hours on the level; the share is the crag daemon's of all of it (`player_damage_by`):

| | live 12-16 | 12-16 runner, lag | before, lag | after, lag | before, no lag | after, no lag |
|---|---|---|---|---|---|---|
| the crag daemon's share on Logan | 38 % | 42 % | 22 % | 19 % | 21 % | 23 % |
| its wave on Logan an hour | 308 (725a) | 313 | 61 | 41 | 17 | 14 |
| all the crag daemon on Logan an hour | ~466 | 417 | 155 | 118 | 115 | 111 |
| damage on Logan an hour | 1,227 (935-1,706) | 1,001 | 717 | 613 | 540 | 482 |
| runs with a Logan death | 0 | 0 | 1 | 1 | 1 | 0 |
| kills an hour | 78.5 | 127.8 | 127.6 | 128.7 | 127.1 | 129.2 |
| xp an hour | | 164,994 | 163,676 | 165,666 | 163,417 | 165,661 |

With the live lag and the live runner's rules the simulator has the crag daemon's share (42 % to live's 38 %) and its
wave (313 to 308 an hour): the scenario's wave was right, the comparison wasn't. With the lag on, the band rule of
f2c85c7 still left 61 an hour, 9 of 11 waves on Logan in 24 runs the first, a tile from the pets after the front
walk; `BAND_KEEP` takes it to 41, all the damage on Logan 717 -> 613, xp 163,676 -> 165,666, no more death runs (before:
a crag daemon's spells and wave, -45, with a frigid archfiend's; after: a silicite's shards and bleed; no lag: a
silicite's -> none). Pet deaths: runs with one 0 -> 2. test_sim `test_cavernam_crag_first_wave`
(fails with `BAND_KEEP` off: the front walk, its first wave on him). Parity against live should run with both lags on;
the batches before this one ran without.

### Cavernam: the barbed prowler's Barb Swarm and the walk back round a crag daemon's line (2026-12-17)

Run review hunt-20261217-184831-d91d, findings 1 and 2 (docs/NOTES.md "Cavernam: the barbed prowler's Barb Swarm"
and the walk back, docs/HUNT_LOOP.md `REJOIN_SPRAY`). The commits were 9d8d08d and f2c2e34. Level 3, 96 runs, seeds
1-96, `--team phoenix_incubus --prior <live store> -- --vet-range 5`. The swarm is in the World on every side; the
columns switch the runner's rules:

| | prowler rule off, `REJOIN_SPRAY` off | prowler rule on | both on | both on, `PET_KEEP_FAR` on |
|---|---|---|---|---|
| runs with a Logan death | 1 | 0 | 0 | 0 |
| runs with a pet death | 1 | 1 | 1 | 1 |
| value banked a game hour | 200,815 | 203,024 | 202,466 | 202,515 |
| damage on Logan a game hour | 550 | 310 | 306 | 248 |
| the prowler's bleed on Logan an hour | 269 | 7 | 7 | 7 |
| the crag daemon's wave on Logan an hour | 16 | 13 | 11 | 10 |
| the frigid archfiend on Logan an hour | 143 | 164 | 170 | 99 |
| potions | 638 | 434 | 448 | 339 |

The prowler rule and `REJOIN_SPRAY` stay on. The first batch of "both on" (9d8d08d) crashed in 22 of 96 runs in
`rejoin_spray` ("(5956, 1011) -> (5957, 997) is not a single step": it walked its straight line with `nav.direction`,
which takes one step only); f2c2e34 steps by bearing (`nav.facing`), and the table's last two columns are its reruns,
96 of 96 done. `PET_KEEP_FAR` (no front walk at a frigid archfiend) took 58 an hour off Logan with no death here,
after 1 -> 2 deaths on seed 113 the night before. It is a global switch, every scenario's target-centred hits, so it
stays off until the nightly item archfiend-front-keep weighs both batches.

### Cavernam: the day's shards and barb swarms replayed (nightly 2026-12-18)

Every live cast of the silicite's Silica Shards (action 12) and the barbed prowler's Barb Swarm (action 2) that hit
Logan on 2026-12-17 (the damage reviews' incidents, one moment a cast: 10 shards casts, 27 crashes on him; 8 swarms, a
bleed stack each) rebuilt from capture `20261217_130323`: Logan, the pets (rooted on their tiles) and the caster on
their tiles at its first frame, its war flag as long before as live (0.85-4.52 s for the silicite, 0.38-1.90 s for
the prowler), the --crawl runner from the war flag, its target the one of ours nearest the shards' art tile (Logan in
all 10) or the prowler's nearest pet; each moment under each of the 32 live lag draws (one draw for its animations
and its war flag, `sim.link.ANIM_LAG_S` / `WAR_LAG_S`). The throwaway script is
`logs/nightly/20261218/ShardSwarmReplay/replay_moments.py`. Hits on Logan a run (crashes, or bleed stacks), and the
draws of 32 with none:

| shards cast | live | the runner of the day (59643dc) | HEAD (17feea3, 9b6e66e) | now |
|---|---|---|---|---|
| 13:36:17.98 | 3 | 3.00, 0 | 1.12, 6 | 0.72, 9 |
| 14:00:18.52 | 3 | 1.53, 5 | 0.97, 4 | 0.88, 4 |
| 14:08:43.30 | 3 | 3.00, 0 | 0.34, 22 | 0.31, 22 |
| 14:11:51.22 | 3 | 1.81, 5 | 0.81, 8 | 0.75, 10 |
| 15:30:46.07 | 3 | 2.25, 0 | 1.53, 0 | 1.03, 0 |
| 16:17:51.80 | 3 | 0.94, 22 | 0.34, 23 | 0.12, 28 |
| 16:36:27.50 | 2 | 2.72, 0 | 1.31, 5 | 1.31, 5 |
| 17:03:40.34 | 3 | 3.00, 0 | 1.41, 2 | 0.88, 9 |
| 17:12:46.07 | 3 | 2.97, 0 | 1.03, 4 | 1.03, 4 |
| 19:13:39.70 | 1 | 3.00, 0 | 1.16, 5 | 0.97, 7 |
| all 320 runs | 2.7 a cast | 2.42 | 1.00 | 0.80 |

No moment is clean at every draw. Of HEAD's 321 crashes on him 228 were the first: the silicite casts at Logan
himself (its art on his tile, or 1-2 tiles back along his walk, all 10 times) and the first crash comes 1.52 s after
the first frame; a step 3 off his tile needs the frame read and 2-3 steps, so a lag draw past about 0.7 s (26 of the
32) leaves the first crash on him whatever the rule. The rest were later crashes, and three runner gaps behind them,
each now a rule (docs/HUNT_LOOP.md, the target-area rules): the tiles held were where he stood when the tick read the
cue, not when it came (`CUE_TILE_THEN`: 192 of the 320 runs held the wrong tile, 22 now; 13:36:17.98 at 0.81-0.86 s,
3 crashes -> 0); the crawl's patrol toward the silicite walked him back within 2 between its crashes, the stand-off
out again every 0.8 s (`CUE_WAIT`: 47 of HEAD's crashes came after such a walk back, none now; 15:30:46.07 at 0.05 s,
3 -> 1); and live at 19:13:39.70 the cursor of a Discordance
sent 21 ms after the first frame was answered at 40.299 with the cue read, the step at 41.109 and the first crash on
his tile at 41.246 (`BARD_LANDING`; the simulator's skills answer at once, so the replay doesn't show it: the test
sets the live gaps, 1 crash -> 0). With the pets free to fight (not rooted): 1.95 / 0.89 / 0.77 a run.

| barb swarm | live | the runner of the day | HEAD (9d8d08d, f2c2e34) | now |
|---|---|---|---|---|
| 14:01:45.16 | 1 | 0.00, 32 | 0.00, 32 | 0.00, 32 |
| 15:28:52.76 | 1 | 1.00, 0 | 0.19, 26 | 0.19, 26 |
| 16:22:03.78 | 1 | 1.00, 0 | 0.19, 26 | 0.19, 26 |
| 16:25:52.87 | 1 | 0.16, 27 | 0.00, 32 | 0.00, 32 |
| 18:26:50.77 | 1 | 1.00, 0 | 0.00, 32 | 0.00, 32 |
| 18:58:00.32 | 1 | 1.00, 0 | 0.00, 32 | 0.00, 32 |
| 19:05:00.42 | 1 | 1.00, 0 | 0.19, 26 | 0.19, 26 |
| 19:21:05.50 | 1 | 0.16, 27 | 0.00, 32 | 0.00, 32 |
| all 256 runs | 1 a cast | 0.66 | 0.07 | 0.07 |

5 of 8 swarms clean at every draw; 15:28:52.76, 16:22:03.78 and 19:05:00.42 hit at the 6 draws of 1.74 s and more
only: each started 1 off the pets where the old front walk had left him, its landing 2.4-2.8 s after its war flag,
and seen that late the 2 steps out end after it. Since 9d8d08d there is no front walk to such a tile
(`test_cavernam_prowler_front`). 14:01:45.16 is clean in all three: live the old runner walked him onto the pets after
the cue, which the replay (from the cue's layout) doesn't start. With the pets free to fight, 1.00 / 0.19 / 0.19.

Batches (level 3, normal week, `--team "AlaFlambe, Bussin" --prior <live store> -- --heal-in-place --vet-range 5
--until-amulet`, the live lag on: `ANIM_LAG_S`, `WAR_LAG_S` from the 32 draws, `EMOTE_LAG_S` from the 10; HEAD and
the three rules 192 runs each, seeds 17-208, `CUE_TILE_THEN` alone 96, seeds 17-112):

| | HEAD | `CUE_TILE_THEN` only (17-112) | the three rules |
|---|---|---|---|
| runs with a Logan death | 0 | 0 | 0 |
| pet deaths | 0 | 1 | 1 |
| value banked a game hour | 159,002 | 155,607 (HEAD 157,487) | 159,962 |
| damage on Logan a game hour | 362 | 408 (HEAD 388) | 334 |
| the shards' crashes / bleed on Logan an hour | 10 / 23 | 11 / 27 (HEAD 15 / 34) | 9 / 22 |
| the barb swarm's bleed on Logan an hour | 39 | 58 (HEAD 44) | 37 |

The three rules are kept (more value, less on Logan, no run with a death either way). The shards are 33 an hour on
Logan in the batches against 274 live (the damage reviews; all the day's casts but 19:13:39 before 17feea3) and the
swarm 39 against 168: live the silicite's target was Logan in all 10 casts that hit him, its wake on him as the
nearest of us; how often the simulator's casts take him is the gap left, not the runner's step.

### Cavernam: the frigid hornbeast's frost blast (nightly 2026-12-18)

The damage review's `new` row `cavernam 2: frigid hornbeast: *growls*` (live 2026-12-17: 13:26:08 -19 at 1 tile, lead
0.58 s; 18:14:29 -16 at 3 tiles, lead 0.73 s) and run review hunt-20261217-131528-d3a1 finding 3 (the walk to level 2's
teleporter into an idle hornbeast beside it, P5/P6).

- **Live** (every '*growls*' in captures 20261217_130323 (17) and 20261216_203857 (3); none in 20261031_170158; 20
  hornbeasts, one each): the emote with its animation 6 (8 frames); 0.45-0.54 s later (median 0.51) a projectile 0x54AD
  hue 2935 from its tile onto the tile its target stands on then, 0-6 off it; the landing 0.57-0.99 s after the emote,
  0.53 + 0.063 s a tile (n=19): art 0x6D57 hue 2936 a tile east of it, shards hue 2935 thrown out of it, and one number
  on each of ours within 1 of that tile ('You feel chilled!', '*chilled*', buff icon 9). Within 1: 12 of 12 hit (Logan 2
  of 2 on it, the pets 10 of 10 at 0-1); at 2-5: 0 of 22 (Logan at 2-3 six times). The tile stays where it was thrown: 7
  landings near ours hit none of them (2-7 off by then, most walking on). Logan 19 and 16, the pets 14-18 (median 16), no
  Song on it. One a fight, 0.43-2.65 s after its war flag (18 of 20), none again in up to 30 s after.
- **Both hits on Logan had him its target**: it woke on him on the walk to the teleporter (5979, 765) (13:26:07.54 at 1
  off after "shove into (5983, 766) denied"; 18:14:27 "attacked on the way in", it in war mode already, 21 route steps
  from the teleporter). Then its throw follows him until 0.45-0.54 s and lands 0.06-0.2 s later at 1-3 off: a step on
  the cue under the live emote lag (0.45-0.82 s) plus two steps (0.4 s) comes after the landing. The way out of it is
  not to be the one it takes.
- **Simulator** (`cavernam.json` `specials["frigid hornbeast"]`: `burst`, `center` target, reach 6, radius 1, its tile
  fixed `aim_s` 0.51 s after the cue and landing `flight_tile_s` 0.063 s a tile later: `World` 'aim' entries; every_s 31
  [INFERENCE: a floor]; level 2's three hornbeast spawns already there). `test_sim` `test_cavernam_hornbeast_blast`: the
  13:26:08 layout, the landing 0.6 s after the emote on Logan and AlaFlambe 1 off him, not Bussin 2 off; Logan its target
  5 off hit at 0.9 s standing, spared walking 2 off after the throw. The runner's tables take it as a rare target-centred
  hit (`tamer.TARGET_AREA_FAR` keep 2, `FIRST_HIT_S` 3.9 s: the step-in's apart and the dip), not `TARGET_AREA` (one a
  fight, not every 15 s).
- **Runner** (`loop_hunt.LEAD_TELE`, `lead_apart`): on a walk in's leg within `TELE_DASH_R` route steps of its
  teleporter the pets go first at an idle melee monster by the route (`idle_ahead`, `lead_pets`: the walk out's rule,
  until now off on the walk in), and at one whose hit lands round the one it takes (`TARGET_AREA_FAR` keep 2+) 'All Stay'
  and Logan that far from the pets (a pet still the nearest to it), held through its wake and `FIRST_HIT_S`, then 'All
  Follow Me' and on. `test_sim` `test_cavernam_hornbeast_lead` (the 13:26:05 layout: Logan (5993, 766), the pets 1
  behind, the hornbeast idle at (5983, 766)), seeds 1-12 in the replay: before it woke on Logan in 9, its blast on him
  in 3 (42) and its swings 201 in all; with the lead and no apart it woke on a pet in 12 but its blast caught Logan
  beside the pets in 6; with the apart on a pet in 12, nothing on Logan, through in 9.3-12.1 s (3.6-3.8 s before).
  `test_tele_dash_blocked` (Tidal Tomb's crowd at its teleporter) now leads at the idle scavenger first and guards when
  attacked 16 steps off (no dash either way); its dash decision is read with `LEAD_TELE` off.
- **Batches** (level 3, 96 runs, seed 17, `-- --heal-in-place --vet-range 5 --until-amulet`): the walk through level 2
  isn't counted in a run's damage (`World._on_level`: the hunting level only), so they show deaths and the hunt: before
  (the runner before `LEAD_TELE`) / after: runs with a Logan death 0 / 0, pet deaths 0 / 0, damage on Logan an hour 257 /
  252, kills an hour 126.4 / 125.4, banked an hour 161k / 160k. Under the live lag (`ANIM_LAG_S`, `WAR_LAG_S`,
  `EMOTE_LAG_S`) after: runs with a Logan death 0, with a pet death 1, damage on Logan an hour 413, kills 122.2, banked
  156k. Level 2 itself as the hunting level (`--level 2`, the same args, 96 runs under the lag: 1,074 hornbeasts killed
  in 46.3 h): the blast 48.5 an hour on Logan (in 80 of 96 runs), its swings 6.2, damage on Logan 125 an hour, no run
  with a death of Logan or a pet.

### Cavernam: the winterweed's winter seeds (nightly 2026-12-18)

The damage review's rows 'winterweed: *plants winter seeds*' (63 at 16:31:03, hunt-20261217-140603-d0ce; 65 at
18:43:26, hunt-20261217-174543-e47b, run review finding 3): measured over captures 20261216_203857 and 20261217_130323
(118 emotes from 90 weeds; the 2026-10-31 capture has none). Its animation 2 and the emote; 0.5 s later art 0x6C6F hue
2905 on its target's tile and pieces hue 2903 0-2 round it, 1-10 tiles from the weed. About 1.04 s after the emote
"You have been cut by winterthorn and begin to bleed!" on each of ours on that tile, then 5 ticks 3.0 s apart from 4.2 s,
which follow the victim off it: of ours on the tile 114 of 116 bled, 1 off 1 of 52 (Logan 0 of 46), 2-3 off 0 of 13.
Logan 11-13 a tick (2 of 2 on the tile: on the pets' tile "to see the bard target" at 16:30:58, and as its own target
on a corpse at 18:43:22, walking 2 off before the bleed line and still bleeding), the pets 9-10. First 0-3 s after its
war flag, then every 7.8-9.6 s (median 8.1). The step off after the emote can't help (the bleed comes at 1.04 s and
follows); standing off the pets' tile does.

- `cavernam.json` `specials.winterweed` "winter seeds": a `burst`, `center` "target", `cue_tile`, `delay_s` 1.04,
  `radius` 0, reach 10, no number of its own, a `bleed` rider (song-corrected by 18.7 %: Logan 14-16, the pets 11-12).
- Runner: `tamer._target_tile` takes a radius-0 target burst with a bleed and no number too, so the winterweed is in
  `TARGET_TILE` (reach 10): the stand-off keeps Logan off a pet's tile in an awake one's reach.
  `test_sim.test_cavernam_winter_seeds` (the 16:30:59 layout, the live lag).
- Batches (level 3, 96 runs, seed 17, `--team "AlaFlambe, Bussin" -- --heal-in-place --vet-range 5 --until-amulet`, from
  a snapshot of HEAD cee2378): without the seeds / with them, the runner rule off / on: runs with a Logan death 0 / 0 /
  0, the seeds on Logan 0 / 0 / 0 an hour (the simulated runner never stood on the pets' tile by a weed: the two runs
  are identical), the pets' bleeds 3,902 -> 4,439 an hour, kills 125.1 / 126.0 / 126.0, banked 159.8k / 159.8k / 159.8k.
  Live: 128 on Logan in ~6 level 3 hours (~21 an hour).

### Cavernam: the crag daemon's spells (nightly 2026-12-18)

NIGHTLY_TODO crag-daemon-bolt (run review hunt-20261217-170930-113f finding 3: -25 at 17:21:52.63 13 off it). Over
captures 20261216_203857 and 20261217_130323 (`sim/shot_scan.py --type "crag daemon" --action 12` and a scratch
replay): two animations 12 ~1.55 s apart, then 2.69-2.77 s after the first a fireball 0x36D4 hue 2909 (number 0.50 s
later; 12 shots) or a lightning (0.25 s; 11) on each of ours within ~4 of its target (bolts hit at 5 twice; lightnings
spared at 5 three times; none at 7+). 23 shots at us, Logan in 16, alone once; Logan hit 12-15 off it (15 at 14:44:20,
13 at 17:21:52), 3 of 16 out of its sight by our map. Logan 20-31 (median 24.5), the pets 13-29 (median 21). It casts
every 3.47 s while it fights; 26 of 213 within 15 of ours put an effect on us. Live on Logan: ~27 an hour of level 3
(6 hits for 151 in the damage reviews' 5.95 h, 7 in shot_scan).

- `cavernam.json` `ranged_observed."crag daemon"` (new; the kb default before: range 12, one target, 15-20 every 6 s,
  action 10): cast_action 12, cast_s 2.74, flight 0.23-0.53, range 15, `area_r` 4, every_s 3.5, `land_p` 0.12,
  at_player_p 0.05, numbers song-corrected (Logan 25-38, pets 16-36). range 15 makes `aggro.shot_reach` 15 for it.
- `tamer._target_area` reads a ranged attack's period on us as every_s / land_p (29 s here): the daemon is not a
  `TARGET_AREA` hit (no 5-tile keep off the pets), only `TARGET_AREA_FAR`'s (another player's fight).
- `test_sim.test_cavernam_crag_spells`; `test_cavernam_crag_first_wave`'s counterfactual (who it takes after the
  front walk is the world's draw: HEAD hit him in 2 of seeds 1-5, now 1) runs over five worlds.
- Batch (as above, with the seeds and their rule): before / after: runs with a Logan death 0 / 0, pet deaths 0 / 2, its
  spells on Logan 71 / 44 an hour (live ~27), all damage on Logan 293 / 279, kills 126.0 / 125.8, banked 159.8k /
  160.0k.

### Cavernam level 4 (2026-12-17)

The nightly report of 2026-12-17 had 33 minutes of the user's hand play in an "unmodeled frozen dungeon (bbox x
5251-5435, y 3071-3257, map 0)" with his death at 21:16:31; the user says it is Cavernam level 4. Built from capture
`20261216_203857` (docs/NOTES.md "Cavernam level 4: three visits by hand, dead to two winter tendrils" has the facts).

```mermaid
flowchart LR
  L3["level 3 (6008, 1152)"] -- "north strip (6040-6043, 913)" --> L4["level 4 (5432-5435, 3257)<br/>death gate (5350, 3177)"]
  L4 -- "south row (5434, 3257)" --> L3
  L4 -- "south-west corner (5260, 3255)" --> L3N["level 3's north edge (5960, 900)"]
  L3 -- "crimson gate: the leave" --> Totem
```

- **The level** (`runner.levels` "4"): its box (the map flood fill from the arrival, x 5242-5458, y 3006-3261,
  17,597 tiles; `dungeon.boxes` and `calibration.boxes` padded by 5), the start (5434, 3257, 0), `enter_via` level 1's
  west end, level 2's strip and level 3's north strip (6042, 913), `leave_via` (5434, 3257): no moongate for the living
  was seen on it, so the leave goes back up and out by level 3's crimson gates, as the user did. 5 teleporter tiles
  (also in `teleporters.json`: before them the first level 4 batch lost 2 of 16 runs to "recall home failed (moongate:
  to the moongate: no route from (5432, 3257))" [INFERENCE: back up on level 3 the leave stepped onto the strip's
  (6040, 913), which puts one there]; none of 48 since); the death gate (`death_gates`, ghost only).
- **dungeon_day** reads the boxes and levels: the 12-16 digest (`nightly_review.py --dry-run --since
  2026-12-16T04:00:02 --until 2026-12-17T04:00:03`) has two manual Cavernam stretches with level "4" 819 s and
  1,271 s, the death at 21:16:31 and week normal; no unmodeled stretch.
- **67 spawns** from the capture's first sightings on the level (one per cluster of a type's within 5): 6 each winter
  tendrils, winterglass, permafrost and boreal faerie wyrm, 5 winterwing, 4 each icy sedimental, haunter, cave
  elderogre and ice knight, 3 each frostbark, dead of winter, ice lich, frost daevil and cave hunter, 2 each cave
  explorer, bonechiller and boreal wyrm, a rime jarl. The polterghast is the dead of winter's (a `brood`), not a spawn;
  its kb row is by hand (the wiki's #12475 says Location "?").
- **A normal week in a Challenger-week calibration.** The capture is a normal week's; Cavernam's calibration is its
  Challenger week. `calibrate.py` reads two new keys of a scenario's `calibration`: `tag_boxes` ({tag: boxes}: that
  capture counts only inside its boxes, here level 4: its level 1-3 time stays out of the Challenger-week numbers) and
  `weeks` ({tag: week}: a type seen only in such captures says `"week": "normal"` in the observed file).
  `scenario.creature_spec` rescales such a type's measures (its swing damage, `gold_observed`) by the run's week over
  its own, so a level 4 type's capture melee is as taken in `--week normal` and 1.7 x it in the scenario's own week.
  The level 1-3 types' observed entries are unchanged. Tests: test_sim `test_week_status` (the icy
  sedimental), `test_calibrate_tag_boxes`; test_nightly `test_place_of`.
- **Specials** (song-corrected, 19.1 %; docs/NOTES.md has the counts):
  - **The winter tendrils' pulse**, what killed Logan: a `burst` round itself every 3.2 s, its animation 2 and the
    numbers in the same packet, `radius` 8, `chance` 0.31 (Logan 10 of 37, the pets 40 of 122 within 8; 0 of 69 at
    9+), Logan 38-61, the pets 64-100 (live two numbers, the second the chill: one here). `melee_observed` null: the
    pulse is its only attack.
  - **The haunter's '*haunts*'**: `burst` `text`, action 3, `delay_s` 1.25, `radius` 10, every 15.2 s.
  - **The dead of winter's polterghasts**: `brood`, two at once (`max`, `total` 2), cue '*calls polterghasts*', 4.5-5.0 s
    into its fight.
  - **The icy sedimental's shards**: action 18, `delay_s` 1.72, `center` target, `radius` 1, a `bleed` (5 ticks 3 s
    apart, "You are lacerated by icy shards and begin to bleed!"), every 7.7 s.
  - **The winterwing's '*ruffles feathers*'**: `radius` 4, `repeat` 3 0.25 s apart, small (Logan 5-7 a hit).
  - **The bonechiller's '*chill of the grave*'**: `radius` 2, the pets 79-161, every 10.4 s; on Logan 0.65 x the pets'
    [INFERENCE: never seen on him].
  - `tamer.AREA_R` takes the winterwing (5) and the bonechiller (3) on its own; the tendril's 8 and the haunter's 10 are
    past `AREA_MAX_R`. `TARGET_AREA` takes the icy sedimental (keep 2 off each pet within 8 of it).
- **The ability audit** (`ability_audit.py --scenario cavernam --level 4`, before these specials): 6 unmodelled (the
  bonechiller's chill, the haunter's haunt, the winterwing's ruffle, the cave explorer's bandage and two potions: its
  own), 10 unseen (the wiki's breaths and the kb's spells), 7 types with no ability row (the tendril among them: its
  pulse has no emote; the damage review finds it by its animation).

Level 4, `--week normal --team "AlaFlambe, Bussin" --prior <the live store> -- --vet-range 5`, 48 runs seed 17, 30 game
minutes from home (through levels 1-3), against the user's 33.1 minutes there (the level's `trip`, `--compare`):

| per hour on level 4 | sim | live (by hand) |
|---|---|---|
| kills | 135.4 | 134.0 |
| damage on Logan | 1,415 | 3,246 |
| ...the winter tendrils' pulse | 677 | ~640 (353 in 0.55 h) |
| ...the frostbarks / haunters | 113 / 57 | ~760 / ~540 |
| vet supplies | 247 | 214 |
| heal potions | 53 | 40 |
| gold | 194,421 | 122,897 (lifted by hand) |
| discord / peace success | 0.73 / 0.72 | 0.69 / 0.63 |

- 5 of 48 runs with a Logan death: 1 on level 4 (an icy sedimental's shards and their bleed at the arrival row), 4 on
  level 3 on the way (silicites' shards 3, a crag daemon 1); 25 pet deaths; 43 done, 5 aborted (the deaths). Value
  banked 119,075 gp a game hour.
- **Tried and left out: Logan kept 9 off an awake tendril** (`tamer.AREA_R` "winter tendrils" 9 by `--set`, the same
  48 seeds): the tendril on Logan 677 -> 1,082 an hour, value 119,075 -> 116,675, level 4 deaths 1 -> 2. Its zone
  covers the pets beside it too (area_zone), so with `--vet-range 5` no tile stays out of it and in reach of the pets.
- Kills and the tendril's share sit on live; the rest of the damage gap is the casters (the frostbark's spells, the
  haunter's haunt and shots): the user stood in their sight, the runner keeps out of it, as on level 3.

### Cavernam: the winter tendrils never pulled (nightly 2026-12-24)

Three of the user's four deaths by hand on level 4 are the winter tendrils' pulses, and with the pulse at live's odds (below) the
runner dies of them too. Playbook P25: `aggro.NEVER_AGGRO` takes them: the crawl keeps out of an idle one's sight; one that wakes
on us is fought as before. No stand answers the pulse (radius 8, its number in the cue's own packet, the vet supplies' 5 from a
pet beside it), and the 9-tile keep of 2026-12-17 cost more than it saved ("Cavernam level 4" above). Level 4, 24 runs seed 17,
`--heal-in-place --vet-range 5`, the widows (their damage of the same night), a normal week:

| data, runner | runs with a Logan death | on Logan an hour (the tendrils) | potions an hour | kills a game hour | value a game hour |
|---|---|---|---|---|---|
| before tonight's data | 1 | 1,495 (708) | 49 | 120.9 | 203,312 |
| tonight's data | 7 | 2,876 (1,956) | 63 | 121.2 | 182,222 |
| tonight's data, `tamer.RETREAT_PACK` 0 | 8 | 2,799 (1,916) | 61 | 121.3 | 178,808 |
| **tonight's data, never pulled (shipped)** | **1** | **882** (35) | 32 | 117.8 | **189,085** |

Live on level 4 by hand: 4,857 on Logan an hour in 0.32 h (2026-12-23), 3,246 in 0.55 h (2026-12-16): the new data stands nearer
to it than the old. Test: `test_cavernam_tendril_never_pulled` (the 2026-12-23 21:30 layout: pulled, two pulses on him in 40 s).

### Cavernam: level 4 by hand again (nightly 2026-12-24)

The user's 32 minutes by hand of 2026-12-23 (capture 20261223_211309, 21:23:46-21:56:13, 22 of them on level 4, the widows;
now in `calibration.tags`), three deaths. What killed him (the 15 s before each): 21:30:38 two winter tendrils' pulses, 8
off both (-37 -41 -27 -48 in 6.4 s); 21:35:27 an icy sedimental's shards (-38, -42), their bleed (16 a tick, five ticks
twice) and a swing (-33); 21:46:00 a tendril's pulses 7-8 off (-50 -42 -48 -39) and a winterglass's swing (-41). Each
mechanic was in the scenario; the tendril's odds on Logan were a third of live's.

- **The winter tendrils' pulse** (`chance` 0.31 -> 0.48, `chance_player` 0.95): alone with one (no other player's pets by it,
  no second tendril pulsing at the same instant) it hit Logan within 8 of it 20 of 21 times and our pets 89 of 183. The 0.31
  had mixed in the fights with another player's four pets round it (Logan 5 of 27) and two tendrils provoked onto each other
  (0 of 5). Test: `test_cavernam_tendril_pulse_on_logan`.
- **The frostbark's frost storm** (new: a `cue_tile` burst, `center` target, radius 2, 4 numbers 0.51 s apart, every 5.5 s;
  67 storms in the two captures): 20 shards 0x232F hue 2935 fly from the tile its target stood on, the pets on it 24-32 a
  number (n=430), Logan 11-19 (17 of 19 within 2 of it, 3 of 108 at 3-4). It was the capture's `swing` of the frostbark (a
  "swing" of 55 every 0.53 s, n=97) and most of the ~760 an hour the frostbarks put on Logan by hand in 2026-12-16's visit
  against the batch's 113 ("Cavernam level 4" above) [INFERENCE: with their spells]. The runner reads it: 3 off each pet
  within 12 of an awake one (`tamer.TARGET_AREA`), off the tile when a number lands there (`REPEAT_BURSTS`). Test:
  `test_cavernam_frost_storm`.
- **The frozen dead's frozen remains** (the digest's unspawned type): not a spawn but its `brood`: '*raises frozen remains*'
  11 times in the captures, two of them 1.7-2.2 s later, 9 of the 19 that fought us 6 s or more (`chance` 0.5, new for a
  brood: rolled once a monster). Test: `test_cavernam_frozen_remains`.
- **Swings the capture mixes up** (`melee_observed`): with the new numbers the calibration read the bonechiller's chill as its
  swing (97 every 1.86 s), the icy sedimental's bleed ticks, the winterwing's ruffles and the tendrils' pulses beside the
  winterglass (up to 465): the bonechiller back at the wiki's 25-30, the icy sedimental 59-83 every 3.4 s (n=12), the
  winterwing 32-43 every 3.4 s (n=10). The winterglass's clean swings (62-80, n=5) are too few to take: it keeps the 65-113
  every 3.0 s it had before that capture.

## Shadowspire Cathedral (2026-11-08)

User 2026-11-08: an `ssc-shift` skill for Logan's hunts in Shadowspire Cathedral, the simulator scenario first. The
fifth scenario, `harness/data/sim/ssc.json`, is built from his seven visits by hand (captures `20261024_102346`,
`20261024_225113`, `20261031_132152`, `20261103_101743`; docs/NOTES.md "Shadowspire Cathedral: seven visits by hand,
dead on level 1 to two reds" has the facts). Levels 1 and 2 only; the east wing and the grounds are out. Every number
carries its evidence in the scenario's notes.

```mermaid
flowchart LR
  Home -- "tome row 'SSC Inside'" --> L1["level 1 (5144, 2480): the default hunt<br/>golden gates (5145, 2480), (5176, 2489)<br/>crimson gate (5157, 2647)"]
  L1 -- "south strip (5132-5133, 2653), a step S" --> L2["level 2 landing (5276-5277, 2640)"]
  L2 -- "strip (5276-5277, 2641), a step from the floor" --> P["level 1 below its strip (5132-5133, 2654)"]
  P --> L1
  L2 -. "surface exit (5309, 2638): a wall" .-> Out["the grounds (3393, 816)"]
  L1 -- "a moongate: the runner's leave" --> Totem
  Totem -- recall --> Home
```

**What was built:**

- **Two levels by a map flood fill**, a box each: level 1 x 5097-5195, y 2462-2660 (the default, `area`), level 2
  x 5241-5359, y 2416-2644 (`levels`, `--level 2`). The tome row lands inside on level 1 a tile from its golden gate:
  no `--enter-via` and no `--no-enter-via` for level 1. 2 golden and 1 crimson moongate, all on level 1.
- **One-way teleporters** (new, `World._walk`): a scenario teleporter's `dirs` (the step directions it fires on) and
  `z` (the heights of the step's landing it fires at). Level 1's strip fires on a step S, SW or SE; level 2's on a step
  onto it at its floor (z -30..0), not on the stair from its landing that crosses the same tiles. Each landing is a
  2-tile pocket whose only way off crosses the other strip, so a two-way strip would never let the runner off it.
  The surface exit and its way back in are plain teleporters.
- **Mud puddles** (new: a burst's `mud` rider, `World._mud_drop` / `_mud_step`): each tick of the mud gargoyle's spray
  drops a puddle within 2 of its victim for 15.0-16.1 s; Logan's step onto one roots him 1.0 s at chance 0.5 ("Your
  feet sink in mud!"). Not on the pets (not seen).
- **161 spawns** from the first sightings (level 1 67, level 2 94). Level 1's floor is all within 18 of where Logan
  stood, level 2's 67 %.
- **`ssc_kb.json`** (`kb_scan.py --location "Shadowspire Cathedral"`): 40 creatures, no hand additions (every type
  killed has a row; the spectral bishop's melee reads [1205, 30], unused for a mage).
- **`ssc_observed.json`** (`calibrate.py --scenario ssc`): 48 creature types. `melee_observed` replaces 8 types'
  swings that mix in their specials' ticks (the three sprayers, the stoneshaper, the horned devil, the scorcher, the
  spectral knight, the stone familiar).
- **No `upscale`:** a normal week in every capture (hits at most the wiki's, corpse gold 1.01-1.03 x): SSC was neither
  the Challenger nor the Sanctuary dungeon those weeks (`upscale_note`).
- **Barding:** `bard.capture_d` for 16 types with 3+ Discordances (E 118 and 113, 2026-10-24/25).
- **Live trips** (`trip`, and level 2's own): level 1 2,504 s, 73 kills, 846 on Logan, 60,222 gp lifted; level 2
  2,498 s, 78 kills, 943 on Logan, 81,489 gp; four teams between them (GirthyEarthy, Nightmares, AlaFlambe and Bussin).
- **No `reds` block** (`reds_note`): the 10-31 death to two reds is recorded, not modelled; `--reds` and `--others` are
  refused here.

**Specials** (scenario `specials`; song-corrected, the Mausoleum audit's rule):

- **The mud, golden and iron gargoyles' sprays:** `burst` `center` target, radius 0, reach 12, `repeat` 10 0.137 s
  apart from 0.61 s, every 15.4-15.7 s; the mud one with its puddles.
- **The gargan scorcher's detonation:** round its target (radius 1, reach 3) 0.47 s after `*detonates*`, every 21.2 s.
- **The gargan stoneshaper's shaped stone:** 4 ticks 0.45 s apart from 1.38 s every 7.8 s on the pets beside the pet
  it targets (`target` pet, radius 1: a `TARGET_AREA` of (12, 2), test_sim `test_area_hitters`), and a second burst for
  its ticks on Logan at 3-9 tiles (radius 9, chance 0.2 a tick, no pet number: what picks those victims is unknown).
- **The horned devil's devil strike:** 93-100 on each pet within 1, every 8.6 s (`song_pets` false: a fixed number;
  `AREA_R` 2).
- **Not modelled** (`specials.note`): the winged hulk's intimidate (an accuracy cut, no number: no kind), the crimson
  gargoyle's harvest, the devil's absorbs power, the knight's parried spells, the footman's axe, the warrior's blade
  wind, the familiars' slams, the hornbeast's growl.

**Runs for a shift**: the live team (`--team phoenix_incubus`), `--prior` the live store, 30 game minutes from home,
`-- --vet-range 5 --crawl-learn-s 180`; level 1 as the scenario's default, level 2 `--level 2` (in by `--enter-via 5132
2653 --fight-via 5132 2653`, out by `--leave-via 5277 2641 --leave-gate 5157 2647`):

| level | runs | runs with a death | runs with a pet death | kills an hour on it | damage on Logan an hour | banked gp a game hour |
|---|---|---|---|---|---|---|
| 1 | 32 | 0 | 0 | 155 | 1,068 | 145,117 |
| 2 | 32 | **15** | 26 | 360 | 5,825 | 135,877 |

- **Level 1** ended "done" 32 of 32, out by a golden gate. Against Logan's visits (per hour on the level): kills 155
  against 105, damage on Logan 1,068 against 1,217, vet supplies 103 against 104, heal potions 15 against 19. 4 runs'
  last gate left AlaFlambe or Bussin 4-8 tiles behind (the time-up leave).
- **Level 2's deaths** (each run's `death_causes`, the last 15 s): 12 on level 2, 9 of them led by the stoneshapers'
  ticks (100-222), the rest stone familiars and spectral warriors; 1 on level 1's fought leg in (5135, 2653: golden
  gargoyle, scorcher, flamekin), 2 at level 1's crimson gate on the way out (5158, 2648: iron and mud gargoyles,
  stonekin). 14 runs ended "done" (out by the crimson gate), 2 "to the teleporter at 5132,2653: no route from (5277,
  2641)" (below), 1 "Bussin is not with us".
- **Level 2 against Logan's visits:** kills 360 against 112, damage on Logan 5,825 against 1,359, vet 548 against 187,
  potions 108 against 30. The simulated team meets and kills 3-5 x the user's stoneshapers an hour (49 against 10
  killed), with 12 of its spawns round the landing; per stoneshaper killed the damage on Logan is about 2 x live. Without
  the stoneshaper's far burst (32 runs): 15 runs with a death, 3,394 on Logan an hour.
- **How level 2 got there:** with all four strip tiles in `teleporters.json` the crawl crashed at level 2's landing
  ("crawl: max() iterable argument is empty": a 2-tile floor); with direction-only strips and no `--fight-via`, 16 of 32
  runs died, 9 of them on level 1's walk to the strip (hunt_s 0), and 14 leaves failed "the step in direction 5 moved
  without a teleport" (the walk to (5277, 2641) came on level 2's floor from the north). Level 2's strip as a height
  rule and the fought leg in gave the table above.
- **The runner's one-way teleporters** (2026-11-08, docs/HUNT_LOOP.md "One-way teleporters"): all four strip tiles are
  now `teleporters.json` seeds with the scenario's `dirs` / `z`. The planner crosses a strip the way it doesn't fire
  and steps onto it the way it does only when aimed at it; the crawl's floor and `HuntLoop.onto` do the same. Level 2,
  96 runs each, before -> after (runs with a death / with a pet death / deaths a game hour / banked gp a game hour):
  43 -> 66 / 65 -> 90 / 1.28 -> 1.65 / 106,288 -> 96,775.
  - Before, 30 of 96 runs ended on the strips: 15 "crawl: max() iterable argument is empty" at level 2's landing (a
    stray's learnt twin walled it in the career's store), 5 "the step in direction N moved without a teleport", 3 "no
    route". With the fix, none, and no stray teleport in 32 logged runs. In 3 of those 32 the walk beside level 2's
    strip ended on the landing over it and `onto` took the aimed route ("is one-way and the step from (..) wouldn't
    fire"), each through.
  - So the "after" runs spend their full time on level 2, where the deaths are: more runs with a death, and more
    deaths a game hour [INFERENCE: mostly that; the rest is within the batches' spread]. Level 1, 96 runs: no death,
    95 "done", 1 "not going back in: AlaFlambe is not with us".

**'All Patrol' named, the spraying gargoyles shy** (2026-11-09, after the first live run; docs/NOTES.md "Shadowspire
Cathedral: the first live run"): the simulator already answered a graphic-0 patrol on level 1 as the server did
(`World._ground_point`: the land 0x244 at -75, out of sight), so its runs had the live bug. Level 1, 48 runs a side,
the shift's batch command (seeds as `run.py`'s default):

| runner | runs with a death | runs with a pet death | runs leaving a pet | kills an hour | damage on Logan an hour | the gargoyles' share | banked gp a game hour | patrols out / refused |
|---|---|---|---|---|---|---|---|---|
| before (618402a) | 0 | 0 | 5 | 155 | 1,107 | 554 | 145,999 | 8 / 1,152 |
| 'All Patrol' named | 2 | 1 | 2 | 177 | 1,368 | 737 | 163,183 | 765 / 0 |
| named + the 4 gargoyles shy | **0** | **0** | **0** | 162 | **886** | **349** | 150,488 | 1,484 / 0 |

- The patrol alone sent the pets off more and the gargoyles (not shy then) found Logan more: both deaths were gargoyles
  with flamekin and a scorcher, one at the crimson gate on the way out (5136, 2646), one at (5126, 2611) [INFERENCE: the
  pets away on a patrol]. With the gargoyles shy the step-in, back-off and patrol put the pets first on them too.
- The rope's landing named the same way (and the simulator's rope answer by `_ground_point`) leaves the batch
  unchanged to the run (no reds in these batches, so no rope). Naming the corridors' block 0x65BE too: 1 run with a
  death, 2 "recall home failed (moongate: overall timeout)", 139,428 gp an hour, 29 patrols refused: dropped.
- test_sim `test_ssc_patrol_named` (fails before: 0 patrols, 2 refused), `test_ssc_rope` (fails on graphic 0).

**Bard skills beyond 10 tiles** (2026-11-15, the second shift's first run; docs/HUNT_LOOP.md "Beyond 10 too"): the
stand-off held Logan 14 off the shy gargoyles the pets were patrolled onto, and `bard_target` refused anything beyond
10 before its peek. Level 1, 32 runs a side, the shift's batch command (phoenix_incubus, `--prior` the live store;
before on b366b22):

| runner | runs with a death | runs leaving a pet | kills an hour | kills unbarded | Discordance / Peacemaking / Provocation ok | "beyond 10" refusals | damage on Logan an hour | banked gp a game hour |
|---|---|---|---|---|---|---|---|---|
| before | 1 | 2 | 160.2 | 39.6 % | 1,353 / 521 / 56 | 924 | 697 | 138,532 |
| the peek beyond 10 | 1 | 0 | 161.2 | **12.2 %** | 2,094 / 783 / 70 | 133 | 750 | 147,381 |

- The death after (seed 22, 00:08) was a crimson gargoyle's step-in and an idle iron gargoyle's duck with no tile
  left, no bard step in it; before's (seed 7) a leave with 44,880 gp. Damage on Logan +8 %: the peek walks into the
  fought monster's sight for the skill, and the cover walks him back out.
- test_sim `test_ssc_bard_beyond_range` (the live 19:44:26 layout; fails before: no step, no skill).

**Bard skills: the delay's three changes** (2026-11-15, docs/NOTES.md "Shadowspire Cathedral: the bard skills' delay").
32 runs a batch, `--prior` the live store, `-- --vet-range 5 --crawl-learn-s 180`, default seeds; SSC with
phoenix_incubus, the Mausoleum and the Ossuary level 2 with their scenario teams. "Shipped" is every switch but the
step-in's (the user's pick); "+ step-in" the dropped rule on top; each "no ..." row is shipped + step-in less that one.

| batch | kills never barded | first try p50 (s) | damage on Logan/h | banked/h | runs with a death | runs leaving a pet |
|---|---|---|---|---|---|---|
| SSC 1 before (9c028a7) | 12.2 % | 4.6 | 750 | 147,381 | 1 | 0 |
| SSC 1 shipped | 7.6 % | 5.2 | 787 | 142,798 | 1 | 2 |
| SSC 1 + step-in | 7.7 % | 4.7 | 767 | 145,033 | 1 | 0 |
| SSC 1 + step-in, no melee-only step | 12.1 % | 4.3 | 732 | 145,968 | 0 | 1 |
| SSC 1 discord-first and mid-channel only | 12.1 % | 4.4 | 782 | 145,620 | 2 | 0 |
| Mausoleum before | 16.0 % | 4.4 | 954 | 162,478 | 0 | 6 |
| Mausoleum shipped | 8.9 % | 4.6 | 962 | 162,512 | 0 | 4 |
| Mausoleum + step-in | 10.3 % | 4.1 | 1,139 | 165,066 | 1 | 7 |
| Mausoleum discord-first and mid-channel only | 15.8 % | 4.4 | 940 | 164,774 | 0 | 6 |
| Ossuary 2 before | 27.3 % | 4.9 | 409 | 101,150 | 0 | 7 |
| Ossuary 2 shipped | 20.5 % | 4.8 | 367 | 96,238 | 2 | 14 |
| Ossuary 2 + step-in | 19.0 % | 4.4 | 522 | 92,762 | 1 | 14 |
| Ossuary 2 discord-first and mid-channel only | 27.0 % | 4.9 | 426 | 99,897 | 0 | 11 |

- The ossuary batches' pets left are "Pets not with us after the recall (gate)" at the leave, 7 before too; the two
  shipped deaths there were skeletal archers (one at "wait" 11 of its last 15 s), no bard step in either.
- run.py `--set tamer.DISCORD_OTHERS_FIRST=False` (or `BARD_STEP_MID_CHANNEL`, `BARD_STEP_MELEE_ONLY`) turns one off.

**Level 2 from the 2026-11-15 visits** (docs/NOTES.md "Shadowspire Cathedral: level 2 live, the user's visit and the
runner's death"): capture `20261115_171431` is in `calibration.tags` and `ssc_observed.json` was regenerated.
`calibrate.py` gives byte-identical output on two passes. It has 54 creature types (48 before; the six new names,
bwlvore, druina styrm, edritch, a transfixed copy of a poison mephit and two unnamed bodies, are none of them spawn
types) and larger samples on every type, from tonight's level 1 runs too. The changes:

- **The spectral pontiff's orb** (new: a `burst` with `on_hit`, World._specials). After each of its damaging spells it
  throws an orb at the victim's tile 0.5 s later. The orb lands 0.072 s a tile later on each of us within 6 of that
  tile, with no sight needed from the pontiff: Logan 39-52, the pets 48-89 (song-corrected). Live, 22 of 22 of us at
  0-6 were hit and none of 11 at 7+.
- **`hold`** (new special kind, World._attack): it never steps after its target. Live the pontiff stood on its tile
  through both fights.
- **The pontiff's spells** (`ranged_observed`): 17-40 on a pet (median 31), Logan 30-37, every 5.0 s. Before, the
  wiki's x 0.5: 17.5-22.5 every 6 s. Its volleys (3 of 10 spells hitting 2-3 of us at once) are not modelled.
- **A second pontiff spawn** at its home (5254, 2602). The other, from 10-24 (5284, 2608), is kept.
- **The stoneshaper's far ticks**: radius 9 -> 10, chance 0.2 -> 0.26 a tick (pooled 49 ticks in 47 casts; live they
  come as whole casts, 8 of 17 casts on Logan). No stoneshaper spawn was added: 6 of tonight's 10 sightings were within
  1-3 of the existing spawns, 4 were 6-7 off (scenario `spawn_note`).
- **The spectral warrior's swings** kept at their old measure (`melee_observed`: 1.87 s, 25-53). Tonight's 28 '*blade
  wind*' drag its regenerated period under 1.5 s (the 3.0 s default) and its median to 34.
- The level 2 `trip` adds the user's 754 s: 3,252 s, 100 kills, 1,674 on Logan.

32 runs a side, `--level 2 --team phoenix_incubus --prior` the live store, `-- --vet-range 5 --crawl-learn-s 180`.
Before = HEAD 18e13d9's scenario, simulator and runner. After = the same runner (a worktree of 18e13d9, so none of the
parent's runner edits then in flight) with this scenario and simulator. "Live" is the two visits' 1,173 s on level 2
(the user's 754 and the runner's 419). Per hour on level 2 unless "game hour":

| batch | runs with a death | runs with a pet death | deaths a game hour | on Logan a game hour | on Logan an hour on it | banked gp a game hour | kills an hour on it | stoneshapers met / killed | pontiffs met / killed | Logan from stoneshapers / the pontiff |
|---|---|---|---|---|---|---|---|---|---|---|
| live, 11-15 | 1 (the runner's) | 0 | | | 3,075 | | 104 (ours) | 30.7 / 15.3 | 3.1 / 0 | 776 / 460 |
| before | 22 | 32 | 1.74 | 2,596 | 5,038 | 102,555 | 355 | 69.0 / 45.4 | 7.2 / 3.8 | 3,684 / 103 |
| after | 22 | 30 | 1.67 | 2,593 | 5,078 | 100,847 | 359 | 64.1 / 41.3 | 5.7 / 1.0 | 3,444 / 717 |
| the runner's pontiff flight | 21 | – | 1.52 | 2,267 | – | 107,709 | – | – | – | – |

- **The runner's pontiff flight** (the user's decision: "handling pontiffs is beyond what the runner will be capable
  of, it should just avoid them"; the parent session's runner change, docs/HUNT_LOOP.md): the same batch on this
  scenario with the flight, which the parent ran ("–": not reported). With the flight off (`--set aggro.FLEE=()`) the
  batch matched "after" to the number. With it on, no death had the pontiff in its last 15 s, against 5, and the
  pontiff's damage on Logan fell from 4,814 to 641 in all. The other deaths: stoneshaper 10, gargan flamekin 7. Level 1
  with the flight: no death, 794 on Logan a game hour, 149,983 banked a game hour.
- **Deaths by the type with the most damage in their last 15 s**: before, stoneshaper 17, stone familiar 3 and
  spectral warrior 2, all 22 on level 2. After, stoneshaper 11, gargan flamekin 4, stone familiar 3, the pontiff 2 and
  golden gargoyle 2: 15 on level 2 and 7 on level 1. Six of those 7 were on the way out after a full hunt, at the
  crimson gate's crowd (5128-5155, 2640-2653), on seeds that died on level 2 before; one was on the way in. The pontiff
  was in the last 15 s of 5 deaths, against 2 before. [INFERENCE: with 32 runs the shift from level 2 to the walk out is
  mostly the batches' spread. Level 1's types got bigger samples from tonight's level 1 runs (the flamekin's number per
  swing 17 -> 21).]
- **Against live** the simulated team still meets 2.1 x the stoneshapers and kills 2.7 x as many. Logan takes 4.4 x the
  live damage from them, 1.7 x in all, and potions run 89 against 37 an hour, vet 557 against 224. Live, other players
  took 29 of the 63 kills on level 2 in view (3 of the 6 stoneshapers the user saw). The scenario has no other players
  (`--others` refused) [INFERENCE: most of the gap]. The pontiff: met 5.7 an hour in the simulator against 2.0 live
  (2 sightings in 3,671 s on level 2 in all captures); its damage on Logan rose 7 x with the orb.
- **Level 1, 32 runs, same command without `--level`**: before 1 run with a death (golden gargoyle), 796 on Logan an
  hour on it, 167 kills an hour, 142,652 banked a game hour. After: 0, 801, 164, 149,983. No stoneshaper or pontiff
  there.
- test_sim `test_ssc_pontiff_orb` (the 22:05:33 layout: its spell on a pet 7 off, the orb 1.0 s later on that pet and
  Logan 4 off it, not the pet 7 off; with its target 20 off, no step).

**The simulator's gaps closed** (2026-11-16, user: "fix the simulator gaps"; docs/NOTES.md "Shadowspire Cathedral:
level 2 live, ..."). Measured over all five captures (calibration.tags) with one-second samples while Logan stood on
a level (level 1 2.11 h, level 2 1.12 h; a scratch replay, as the Mausoleum's players were measured):

- **Other players** (`others`, on by default here; run.py `--no-others`, `run_once(others=False)`): the Mausoleum's
  model with Shadowspire's numbers. Live, another player was in view 39 % of level 1's seconds and 63 % of level 2's
  (0.56 and 1.28 on average, 175 and 187 arrivals in view an hour, stays median 7 and 11 s). They killed 47 % and 48 %
  of the monsters dying in view. Their names, bodies and pets (55 %) are from the captures. The arrivals (35 an hour,
  level 2's own 30 through a level's new `others` key, `select_level`), stays and the hunters out of view (`unseen`
  300 s, 0.4) are fitted to the monsters in Logan's view.
- **Level 2's spawns merged within 10** (95 -> 71; stoneshapers 12 -> 8). Live, its idle monsters drifted a median 9
  tiles from where they were first seen (p75 13, n=27; level 1's 2, left as it was), so first sightings 6-10 apart
  were one spawner's [INFERENCE]. Without the merge, the simulator had 6.5 monsters in view against 1.81 live, 1.55
  stoneshapers against 0.19, and up to 6 stoneshapers at once (live at most 2).
- **Stoneshapers take a pet** (`defaults.pets_first`): live their 44 landed swings were all on a pet, and in war mode
  one stood within 1 of Logan 3 of its 580 seconds. **Their far ticks** land at 3-11 tiles (new `min_r` on `burst`;
  radius 11, chance 0.24 a tick: 52 ticks in the 55 casts with Logan 3-11 off, none in 18 casts at 12-18; he never
  stood within 2 of one casting).
- **The pontiff's volleys** (new `volley` on a ranged attack, World._impact): at chance 0.4 a cast, its spell also
  lands on each of us within 4 of its victim, in its reach and sight. Live that was 4 of its 10 spells (three fireball
  volleys and the lightning); one orb follows each, on the victim alone. The lightning's 20-21 tiles (once) is left
  out [INFERENCE: one sighting, its war flag off; its spells' reach stays the default 12].

32 runs a side, the shift's command (`--team phoenix_incubus --prior` the live store, `-- --vet-range 5
--crawl-learn-s 180`). Before = HEAD 1974f19 (the runner af3ef45 with the pontiff flight, no players). In view, the
stoneshapers' distances and the share within 1 of Logan: 24 runs a side of a scratch probe of one-second samples.
Per hour on the level:

| level 2 | live (5 captures) | before | after, `--no-others` | after |
|---|---|---|---|---|
| monsters in Logan's view (mean) | 1.81 (1.96 round the landing) | 6.48 | 5.66 | 2.19 |
| stoneshapers in view (mean) | 0.19 (0.33 round the landing) | 1.55 | 0.98 | 0.36 |
| monsters met | 237 | 248 | 245 | 332 |
| stoneshapers met | 27.6 (11-15: 30.7) | 57.8 | 40.9 | 50.2 |
| pontiffs met | 1.8 | 4.5 | 3.6 | 10.2 |
| our kills | 103 | 170 | 165 | 125 |
| our stoneshaper kills | 10.7 | 37.6 | 27.0 | 16.8 |
| on Logan | 2,051 | 4,287 | 2,863 | 1,473 |
| ... from stoneshapers | 472 (ticks only) | 3,299 | 1,683 | 1,086 |
| ... from the pontiff | | 88 | 117 | 127 |
| an awake stoneshaper within 1 of Logan (share of its seconds); Logan's distance p10 / p50 / p90 | 0.5 %; 4 / 7 / 16 | 2.8 %; 3 / 4 / 9 | 1.7 %; 3 / 4 / 8 | 1.4 %; 3 / 5 / 12 |
| heal potions / vet supplies | 34.7 / 192 | 82 / 535 | 51 / 440 | 55 / 366 |
| players in view: share / mean / arrivals an hour / stays p25-p50-p75-p90 s | 63 % / 1.28 / 187 / 6-11-34-69 | | | 55 % / 0.86 / 185 / 3-9-23-41 |
| their kills in view | 73 (+ 23 unnamed) | | | 84 |
| runs with a death / deaths a game hour / banked gp a game hour | | 21 / 1.52 / 107,709 | 24 / 1.36 / 61,879 | 11 / 0.69 / 154,363 |

| level 1 | live | before | after |
|---|---|---|---|
| monsters in Logan's view (mean) | 0.90 | 2.08 | 0.93 |
| monsters met | 189 | 213 | 236 |
| our kills | 88 | 164 | 108 |
| on Logan | 592 | 801 | 605 |
| heal potions / vet supplies | 10.0 / 86 | 13.7 / 94 | 10.3 / 60 |
| players in view: share / mean / arrivals / stays | 39 % / 0.56 / 175 / 4-7-16-33 | | 44 % / 0.65 / 216 / 4-8-13-23 |
| their kills in view | 52 (+ 27 unnamed) | | 32 |
| runs with a death / banked gp a game hour | | 0 / 149,983 | 1 (a flamekin) / 100,391 |

- **Level 1** now matches live on what's in view, the damage on Logan and the potions. The gold an hour falls a
  third: the players take their share of the kills and the loot.
- **Level 2's deaths** (after): gargan flamekin 4, golden gargoyle 3, stonekin 2 (level 1's legs in and out), pontiff
  1, stoneshaper 1. Before: stoneshaper 10, flamekin 7, ... The stoneshapers' damage on Logan is 2.3 x live's, against
  7 x before; none of it from their swings in the deaths' last 15 s (before 244 of their 1,228 there).
- **`--no-others`** shows what the players do. The merged spawns alone thin the view only to 5.66: with no one else
  clearing it, the runner fights through more of level 2. That gives more scorchers and pontiffs met, and 24 runs with
  a death.
- **Still above live:** stoneshapers met (50 against 28-31 an hour) and monsters met (332 against 237). The players'
  kills, the unseen hunters' and ours (125 against 103) respawn as new monsters to meet. A respawn takes 240-360 s;
  live, the next sighting near a death's spot came a median ~300 s after it. And the pontiff: 10.2 met an hour against
  1.8, as the players kill it (10,000 hits at their 178-885 a second) and it respawns [INFERENCE: its respawn and the
  players' taking it are not measured]. Damage on Logan is under live's (1,473 against 2,051), potions and vet over it
  (the team AlaFlambe and Bussin never hunted level 2 live).
- test_sim `test_ssc_stoneshaper` (a pet over Logan nearer it, no swing on him; far ticks at 3 and 11, not 2 or 12),
  `test_ssc_pontiff_volley` (the 22:05:38 layout: Logan 4 off the pet hit, the pet 7 off spared, one orb),
  `test_ssc_others` (on by default, level 2's own arrivals).

**Open on Shadowspire Cathedral:**

- The level 2 strip's height rule is [INFERENCE] (a step onto it on the floor from the north was never seen live).
- Monsters met on level 2 run 1.4 x live (stoneshapers 1.6-1.8 x, pontiffs 5.7 x) with the players on: the respawns
  of what they and we kill (above). The live team on level 2 was never AlaFlambe and Bussin (43 s on 11-03).
- Reds (3 and 3 seen) are not measured; no `reds` block.
- The pontiff's long-range lightning (20-21 tiles, once) is not modelled; its respawn is the default.

## Mount Petram (2026-11-26)

User 2026-11-26: "build the Mount Petram dungeon into the simulator and create an omp skill for running it"; the user
played one visit for the data right after. The sixth scenario, `harness/data/sim/petram.json`, is built from it
(capture `20261125_150950`, 2026-11-26 20:53:33-21:11:06; docs/NOTES.md "Mount Petram: the user's first visit" has the
facts). Every number carries its evidence in the scenario's notes.

```mermaid
flowchart LR
  Home -- "tome row 'Mount Petram Cave'" --> L1["level 1, the cave (5600, 2764)<br/>4 golden gates"]
  L1 -- "north strip (5516-5518, 2780), a move N from it" --> L2["level 2 pocket (5569-5571, 2866, 50)<br/>crimson gate (5639, 2888)"]
  L2 -- "its strip (5569-5571, 2865), a move S from it" --> P["level 1's landing pocket (x - 53, 2779)"]
  P --> L1
  L2 -- "marked tile (5571, 2879)" --> L3["level 3 ledge (5699, 2801, 72): the default hunt<br/>crimson gate (5690, 2885)"]
  L3 -- "a moongate: the runner's leave" --> Totem
  L1 -- "a moongate" --> Totem
  Totem -- recall --> Home
```

**What was built:**

- **Three levels by a map flood fill**, a box each: level 1 (the cave the recall lands in) x 5502-5643, y 2750-2830
  (6,433 tiles), level 2 x 5549-5639, y 2840-2950 (4,799), level 3 x 5681-5830, y 2755-2936 (9,265). Level 3 is the
  scenario's default (`area`, the guild's "Mt Petram 3", where the user spent 594 of his 1,053 s); `--level 1`, `--level 2`.
- **Teleporters** (`teleporters`, and the same seeds in `harness/data/teleporters.json`): level 1's north strip and
  level 2's strip are one-way, firing on the move from their tile (N from level 1's, S from level 2's), each landing a
  pocket whose way off crosses the other strip the way it doesn't fire (Shadowspire's pattern; its engine and runner
  rules carry over unchanged). Level 2's marked tile (5571, 2879) to level 3 fires on any move from it [INFERENCE: one
  move seen]. No way back up from level 3 was seen: level 3 leaves by its own crimson gate.
- **Gates:** 4 golden on level 1 (two on ledges over the cave floor; the nearest 4 tiles from the arrival is 131 steps
  away, so no recall out at the arrival), a crimson on level 2 and one on level 3, all to Totem (only level 3's menu was
  opened live).
- **97 spawns** from first sightings (level 1 31, level 2 26, level 3 40); within 18 of Logan's tiles: 95 %, 98 % and
  69 % of the three floors.
- **`petram_kb.json`** (`kb_scan.py --location "Mount Petram"`): 53 creatures, every type seen has a row.
- **`petram_observed.json`** (`calibrate.py --scenario petram`): 40 types. `melee_observed` replaces the moss giant's
  and the ankheg's swings, which are their specials' numbers.
- **No `upscale`:** hits at most the wiki's, gold 0.91-1.08 x. **No `others`, no `reds`** (one visit; a red attacked
  Logan on level 3 at the end, recorded in `reds_note`).
- **Specials:** the ankheg's Poison Dig (`*digs*`, 1.8 s later 40-52 on Logan and 35-53 on each pet within 2 of its
  target, every 16 s; the wiki's tamed ability matches) and the moss giant's slam (action 14, 1.04 s later 60-67 on
  each pet and 32-48 on Logan within 3 of it, every 8 s, with a knockdown). Not modelled: the deathstalk's entrap, the
  trapdoor spiders' webs, the vines' entangle, the minotaurs' charges (no number seen), the cultist's earth pact.

**A runner fix it showed: no drop into a sink** (`pathfind.Walk(no_sinks=True)`, the Mover's; docs/HUNT_LOOP.md "No
drop into a sink"). Level 3's 3-tile water channel at (5737, 2838-2840, z -5) takes a step down from the floor at 15
and no step leaves it. A simulated front walk ("4 steps to (5737, 2838), out of its sight") went in and the run ended
"no route from (5737, 2838)". The runner's Walk now refuses any drop with no step back onto a closed region of 100
nodes or fewer that doesn't hold the tile dropped from. Across the scenarios it removes level 3's channel and one
tile (5702, 2884), and 12 tiles of a pit on Cavernam's level 3 (5954-5957, 1070-1075); no other floor changes
(Tidal Tomb level 1, Shadowspire level 1, Petram levels 1-2). test_pathfind "no drop into a sink".

**Runs for a shift**: the live team (`--team phoenix_incubus`), `--prior` the live store, 30 game minutes from home,
`-- --vet-range 5 --crawl-learn-s 180`, 32 runs a level (2026-11-26, the shipped scenario: the sink fix, the melee
fix below, the strips' `dirs` as seen):

| level | runs with a death | runs with a pet death | runs leaving a pet | kills an hour on it | damage on Logan an hour | banked gp a game hour |
|---|---|---|---|---|---|---|
| 1 | 0 | 0 | 2 | 244 | 97 | 56,029 |
| 2 | 0 | 0 | 0 | 200 | 318 | 114,387 |
| 3 | 0 | 1 | **5** | 142 | 431 | 138,927 |

- **Against the user's visit** (per hour on the level, `--compare`): level 1 kills 244 vs 246, damage on Logan 97 vs
  389; level 2 kills 200 vs 157, damage on Logan 318 vs 262, gold 127k vs 105k; **level 3 kills 142 vs 121, damage on
  Logan 431 vs 4,024, potions 12 vs 67**. Level 3's live damage is 9 x the simulator's: 594 s of it, the user's songs
  at 6.1 % for most of it (a loadout without the barding links until 21:09), standing in three slams and two digs, and
  the red's 89 at the end. The simulator's level 3 is optimistic [INFERENCE: by how much needs the runner's own live
  runs].
- **Level 3 before the melee fix** (the moss giant's and ankheg's capture swings, which were their specials' numbers:
  the moss giant's "swing" 82 every 1.86 s was two pets' slam numbers summed): 3 runs with a death and 18 with a pet
  death of 32, all three deaths under two moss giants (834-954 on AlaFlambe in 15 s). After: 0 and 0-1.
- **Pets left at the gate:** level 3's crimson gate (5690, 2885, 15) stands on a floor over another at z 0. In 5 of 32
  level 3 runs a pet was on the lower one (or fighting) when Logan took the gate: "AlaFlambe at (5702, 2884, 0) stands
  locked on a fungaloid at (5701, 2885, 15), a floor above it", then "to the moongate: attacked 8 tiles from it;
  through it now" and "PETS LEFT BEHIND (gate)" (seed 8); 2 of them mid-run (the loot-home leave: "not going back in:
  AlaFlambe is not with us"), 3 at the time-up leave. Level 1's 2 were time-up leaves. The gate dash with a pet behind
  is Shadowspire's open issue (docs/PLAN.md "Shadowspire Cathedral in the simulator"); not fixed, open. An earlier
  batch had one hurt leave at 8/100 the same way (seed 6: "no pet on its floor ... onto the pets' floor: no route").
- **The simulator's `--timeout` and the fought leave:** at 12 game minutes (test_sim, seed 1) the time-up leave's fought
  leg spent its 600 s on level 3's minotaur respawns by the gate route, a lagging pet called the leave off, and its
  restart outlasted `--timeout` + 180 s ("overall timeout"). Live runs have no `--timeout`; in the 30-minute batches it
  never ended a run. test_sim `test_petram_hunt` runs level 3 for 30 minutes.

**Limits:**

- One visit of 17.5 min: every spawn is one sighting, every special's numbers a handful (dig n=3, slam n=5).
- The level 2 -> 3 tile firing on every move, and the strips' diagonal directions, are [INFERENCE].
- Level 3's east end (x 5800+) was hardly seen on the first visit (the shift below added its spawns).

### The first live shift (2026-11-26 22:21-23:20)

User: "Run a shift on Petram level 3 and use the data to flesh out the simulator". The runner's six runs that evening
are in the same capture, `20261125_150950`; the facts are in docs/NOTES.md "Mount Petram: …". From them:

- **`petram_observed.json`** recalibrated over the user's visit and the shift: 52 creature types (40 before).
- **21 spawns added**, only beyond the first visit's view: level 3's north room of gem elementals, its east end (four
  earth dragons, two drakes, two lurkers), a runesmith, and 3 on level 1.
  - Inside the first visit's view, a new first sighting is taken for a respawn or a wanderer [INFERENCE].
  - Adding the 49 that were more than 10 from a known spawn of their type instead gave 2 deaths and 6 runs with a pet
    death in 32 level 3 runs, all at a minotaur and living earth pack below the arrival, and 176 kills an hour.
- **Specials from the shift:**
  - the amethyst elemental's shards (Logan's death);
  - the minotaur runesmith's blast (everyone within 4; the runner keeps 5 off it);
  - the minotaur battleborne's Charge (41-49 on each pet where it lands, once a fight; the plain minotaur the same
    [INFERENCE]);
  - the earth dragon's and drake's Earth Breath on their target (55-57 and 42 as seen).
- **`melee_observed`**: the battleborne's and the runesmith's swings had their charge's and blast's numbers summed in;
  replaced by their numbers one by one.
- **The level 3 `trip`** is now the runner's live 2,186 s on the level (57 kills, 620 on Logan, 13 potions, 54 vet,
  45,738 gp), not the user's 594 s (kept in its note).

Level 3, 32 runs each, the shift's command (phoenix_incubus, `--prior` the live store), before (the scenario as committed
at 698aee2) and after; per hour on the level, the live row the runner's own:

| | runs with a death | with a pet death | leaving a pet | kills | damage on Logan | potions | vet | banked gp a game hour |
|---|---|---|---|---|---|---|---|---|
| before | 0 | 1 | 2 | 148 | 467 | | | 141,789 |
| after | 0 | 1 | 3 | 156 | 468 | 12 | 166 | 147,726 |
| live (the runner) | 1 (after the false guard abort, since removed) | 0 | 0 | 94 | 1,021 | 21 | 89 | |

- **Still optimistic on level 3:** the simulator kills 1.7 x the live runner's and takes half its damage on Logan.
  - Live, other players took 6 kills by loot rights, and nothing models them here.
  - The live run also lost time to the creek patrol and the stranding, both fixed since.
  - Damage unmodelled: the shock's hold, the knockdown, the poison of the dig.
- **Levels 1 and 2 after** (32 runs each): level 1 0 deaths, 258 kills, 109 on Logan, 60,605 gp an hour; level 2 0
  deaths, 211 kills, 303 on Logan, 119,469 gp an hour, no pet death or pet left on either.

### The second live shift (2026-11-27 11:21-12:51)

User: "Run another Petram level 3 shift so we get more data for the simulator". One run of 6 visits, capture
`20261127_111908` (`calibration.tags`). It ended in Logan's death to a red on level 3 (docs/NOTES.md "Mount Petram:
the second level 3 shift, dead to a red").

- **`petram_observed.json`** over all three sessions now: 54 creature types (52 before). Earth dragons and drakes
  have captured swings now (31 and 23 a swing on the pets, n=12 and 11).
- **No new spawns:** all 344 first sightings lay within view of the earlier visits.
- **The specials re-measured with more samples** (docs/NOTES.md):
  - the ankheg's dig numbers from 15 digs that reached us (pets 42-50, Logan 40-49 song-corrected), delay 1.7 s,
    15.6 s apart;
  - the battleborne's charge every 18 s, not once a fight;
  - the slam's and the blast's radii held (Logan hit at 3 / 4, never at 4+ / 5+).
- **The level 3 `trip`** is the runner's two shifts together: 6,315 s, 185 kills, 1,829 on Logan (the 11-27 red's
  ~200 included), 42 potions, 204 vet, 172,791 gp.

Level 3, 32 runs each, before (the scenario at f519620) and after; per hour on the level, the live row both shifts:

| | runs with a death | with a pet death | leaving a pet | kills | damage on Logan | potions | vet | banked gp a game hour |
|---|---|---|---|---|---|---|---|---|
| before | 0 | 1 | 3 | 156 | 468 | 12 | 166 | 147,726 |
| after | 0 | 0 | 3 | 155 | 479 | 12 | 168 | 147,362 |
| live (the runner, both shifts) | 2 (a false guard abort; a red) | 0 | 0 | 105 | 1,043 | 24 | 116 | |

- **The gap stands:** the simulator kills 1.5 x live and takes under half its damage on Logan (live without the red's
  ~200: about 930 an hour).
  - The data this shift added (better dig numbers, the charge's cadence, two more types' swings) moved no batch number.
  - The gap lies elsewhere [INFERENCE]: other players taking kills; the holds that stop Logan (the shock, the knockdown,
    the webs) and the dig's poison, none modelled; how close the live runner stands.
  - What closes it needs a measurement of those, not more of the same samples.
- **Red players on level 3:** four in three sessions (one by hand, three on the runner's second shift; one death).
  There is still no `reds` block. Level 3 has one exit gate and no recall, so a red standing on the way to it leaves no
  other way out (`reds_note`).
- **Levels 1 and 2 after** (32 runs each): level 1 0 deaths, 256 kills, 113 on Logan, 60,413 gp an hour; level 2 0
  deaths, 211 kills, 298 on Logan, 119,181 gp an hour.

### The holds (2026-11-27)

User: "Why don't you model those things that stop Logan moving?" They had stayed out for want of a duration. The
captures carry one: every hold on Logan comes with a buff (0xDF) giving its length in server milliseconds, and the
server takes some off early (a buff_remove). Measured over both captures (docs/NOTES.md "Mount Petram: the second level
3 shift", the holds), now a `root` rider on each burst (`world._root`: no step until it ends):

| hold | from | buff | held live | casts / on Logan | `hold_s` |
|---|---|---|---|---|---|
| "You have been shocked and cannot move!" | the runesmith's blast | 3,000 ms | full | 20 / 3 (at 3-4) | 3.0 |
| "You have been knocked off your feet!" | the moss giant's slam | 2,500 ms | taken off 0.54-0.87 s in | 36 / 4 (at 2-3) | 0.85 |
| "The earth rises beneath you!" | the living earth's action 5 | 2,500 ms | taken off 0.85-0.99 s in | 19 / 3 (at 2) | 0.9 |
| "You are entangled in vines!" | the lichenid's action 11 | 5,000 ms | full | 31 / 7 (at 5-10) | 5.0 |

- **The living earth's earth rise was unmodelled damage too:** a burst around it (radius 2, every 8 s, 34-44 on a pet).
  Its numbers had sat in its swing (21-80 every 2.17 s); `melee_observed` now holds its clean swing (19-28, every
  3.9 s).
- **Not modelled still:** the colossal trapdoor spider's web (n=1: Logan's death, 49 and held 2.3 s). Its other casts'
  numbers don't line up.
- **What it changed, level 3, 32 runs:** 0 runs with a death, 1 with a pet death, 3 leaving a pet; 155 kills, 419 on
  Logan (479 before: the living earth's swing was overcounted), 10 potions, 156 vet, 144,224 gp an hour.
- **Logan is held 2 times in 3 sim runs, and about 17 times in the live runner's ~2 h on level 3.** The pets were held
  66 times.
  - The simulated Logan seldom stands within the holds' reach. The runner keeps him 5 off a runesmith (`tamer.AREA_R`).
  - The lichenids hold whom they target, and in the sim they target the pets. Live, Logan was held at 5-10 tiles from
    one.
  - So the holds don't explain the gap. Where Logan stands does [INFERENCE]: live he is in reach of the monsters' areas
    far more often, and he takes twice the damage. The next measurement: Logan's distance to each hostile, live
    against sim.

### Where Logan stands, live against the sim (2026-11-27)

User: "Compare Logan's distance to monsters live versus the sim". Sampled once a second while Logan was alive on level
3's floor (x 5676-5835, y 2750-2941), with every hostile of a Petram type within 18:
- **Live:** the runner's time in both captures (2026-11-26 22:21-23:21, 2026-11-27 11:19-12:51:16), 5,582 samples.
- **Sim:** 8 level 3 runs of run.py's batch in process, 12,122 samples (a `World._tick` wrapper; scratch, not kept).

| | live | sim |
|---|---|---|
| hostiles in view, per sample | 1.2 (shift 1 1.31, shift 2 1.14) | 2.2 |
| none in view | 30 % | 10 % |
| nearest hostile, median | 12 | 8 |
| a hostile beside a pet (the pets fighting) | 16 % (14.6 %, 16.7 %) | 50 % |
| that fight 5-18 tiles from Logan | 2.6 % | 31.4 % |
| Logan within 4 of a runesmith in view | 18.6 % (shift 1 36.0 %, shift 2 5.6 %) | 1.1 % |
| within 3 of a moss giant | 4.6 % | 1.7 % |
| within 2 of an ankheg | 4.6 % | 1.6 % |
| within 10 of a lichenid | 59 % | 40 % |

- **Logan isn't nearer the monsters live overall:** his nearest hostile is farther (median 12 against 8).
- **He is nearer the area hitters:**
  - Runesmiths: shift 1 (before `tamer.AREA_R`, 698aee2) 36 % of the runesmith's time in view; shift 2 5.6 %; the sim
    1.1 %.
  - Moss giants, ankhegs and lichenids: 2-3 x the sim's share.
- **The sim has 1.8 x live's hostiles in view, and its pets fight 3 x as much of the time:** that is the kill gap
  (155 against 105 an hour).
  - The excess is by type (time in view per 1,000 s, live / sim): volt wisp 48 / 407, terathan broodguard 45 / 196,
    broodwitch 53 / 182, colossal trapdoor spider 36 / 155, ankheg 70 / 140, lichenid 70 / 139, living earth
    83 / 149.
  - Live types the sim nearly lacks: earth dragon 41 / 3, earth drake 41 / 6, star sapphire elemental 29 / 0, lurker
    20 / 0, tourmaline, sapphire and diamond elementals 10-14 / 0.
  - So the level 3 spawn mix and counts are off: too many terathans, wisps and spiders where Logan hunts, too few
    elementals and dragons. That's the next calibration [INFERENCE: spawn counts and respawn, not the runner].
- **Live, the pets fight within 4 of Logan:** 84 % of their fight time (13.5 of 16.1 % of samples). In the sim it's
  37 %; 63 % of their fight time is 5-18 tiles off him. The sim's pets range out after targets [INFERENCE: chasing],
  and so Logan stands out of the fights' areas.
- **The damage gap needs a live breakdown of Logan's damage by attacker** (the sim's run.py has `player_damage_by`;
  live has none yet).

### Mount Petram: fixing the gaps (2026-11-27)

User: "Fix all those things" (the section above: the spawn mix and counts, the pets ranging out, no live breakdown of
Logan's damage). Scratch measurements over both runner shifts (level 3, one-second samples), then four changes.

**1. The live damage on Logan by attacker** (new `harness/sim/dmg_scan.py`; `--sim` prints run.py's
`player_damage_by` the same way). Both shifts, 5,590 s alive on level 3, 1,717 on Logan, 1,106 an hour:

| attacker | an hour | how credited |
|---|---|---|
| fungaloid | 186 | its spore cloud (ground item 27854 at our tile, 3 ticks 0.76 s apart) |
| ankheg | 186 | its dig (7 to 10 numbers of 31-40) |
| terathan broodwitch | 160 | its action 4, 1.4-1.9 s before, 2-10 tiles off |
| unknown | 98 | no hostile animating within 12 |
| red player | 86 | the 11-27 death |
| minotaur runesmith | 82 | its blast |
| terathan broodguard, volt wisp, living earth, emerald elemental | 64, 57, 46, 40 | |
| the rest | under 30 each | |

- Melee on Logan is nearly nil (82 of 1,717): it is area and ranged hits.
- The fungaloid's spore cloud wasn't in the simulator at all. It is now a `burst` (`spores`; docs/NOTES.md).

**2. The pets ranging out** (`world._pet_think`, `GUARD_ENGAGE_R`). Live, a monster flipped to war 10 tiles off
(median) and walked 8 to us. The pet that met it hadn't moved in 53 of 79 cases, and they met 3 from Logan; Tidal Tomb
2026-10-27 the same (contact 2 from Logan, the pet 2 tiles). The simulator's guarding pets ran at a monster as soon as
it picked one of us and met it 7 from Logan, the monster having come 3. Now a guarding pet waits till the monster is
within 2 of whom it goes for, or a caster has that one within its spell's range (sight or not: the Tidal Tomb's
soulcatcher step-in). One hurt by us it takes at once. Stay and patrol keep fighting back whatever targets the pet.
After: the monster walks 7-8, they meet 4 from Logan. This applies to every scenario; 16 runs each, before / after,
against each scenario's live `trip`:

| scenario | kills an hour: before / after / live | damage on Logan an hour: before / after / live | runs with a death (16): before / after |
|---|---|---|---|
| mausoleum | 167 / 156 / 114 | 1,121 / 1,360 / 1,703 | 0 / 0 |
| ossuary | 150 / 158 / 173 | 1,856 / 1,933 / 3,711 | 5 / 7 |
| ssc | 108 / 107 / 104 | 667 / 559 / 1,216 | 0 / 0 |
| tidal_tomb | 350 / 264 / 245 | 281 / 382 / 1,514 | 0 / 0 |
| cavernam | 101 / 99 / 76 | 513 / 987 / 2,166 | 1 / 1 |

- Kills moved toward live in all five.
- Damage on Logan moved toward live in four. Shadowspire's fell 108, within its 16-run noise [INFERENCE].
- The Ossuary's runs with a death went from 5 to 7 of 16.

**3. Other players** (a Petram `others` block, on by default as Shadowspire's).
- Measured: 47 players on level 3 in 1.55 h, 30.3 arriving an hour, 0.26 in view a second.
- Their fight numbers are Shadowspire's.
- The unseen kills (`unseen.life_s` 300, `start_fill` 0.4) were fitted to the live 1.2 hostiles in view a second:
  600 / 0.6 gave 1.41, 900 / 0.8 1.48, and none 2.2. `stay_s` [120, 900, 300] gives 0.22 players in view (Shadowspire's
  stays 0.49).

**4. The spawn mix:** the volt wisps 5 -> 2, the broodguards 3 -> 2 and the earth dragons 4 -> 2 (`spawn_note`). With the
others alone they still stood in view 2-3 x the live time.

Level 3, 32 runs, before (the scenario of 3e1c9bc) and after; per hour on the level:

| | runs with a death | with a pet death | kills | damage on Logan | potions | vet | banked gp a game hour | hostiles in view | players in view | pets fighting | where they meet, from Logan (median) |
|---|---|---|---|---|---|---|---|---|---|---|---|
| before | 0 | 1 | 155 | 419 | 10 | 156 | 144,224 | 2.2 | 0 | 50 % | 7 |
| after | 0 | 0 | 107 | 253 | 6 | 122 | 107,402 | 1.24 | 0.23 | 37 % | 4 |
| live (both shifts) | 2 | 0 | 105 | 1,043 | 24 | 116 | | 1.2 | 0.26 | 16-20 % | 3 |

- **Matched now:** kills, vet, hostiles in view, players in view, where the fights happen. Two runs of 32 left a pet
  at the gate.
- **Levels 1 and 2 after:**
  - level 1: 0 deaths, 134 kills, 52 on Logan, 33,020 gp an hour (one run left on carried gold);
  - level 2: 0 deaths, 122 kills, 210 on Logan, 73,291 gp an hour.
  - The fitted others thin both levels too: 258 and 211 kills before [INFERENCE: their live crowds unmeasured].
- **Still open: damage on Logan, a quarter of live** (253 against 1,043; about 920 live without the red's).
  - `dmg_scan.py --sim` puts the simulator's under live for every attacker but the battleborne and fen daemon (an hour,
    sim / live): ankheg 9 / 186, broodwitch 44 / 160, fungaloid 9 / 186, runesmith 31 / 82, broodguard 2 / 64,
    volt wisp 4 / 57.
  - Logan's distance to the pets (60 % within 1) and to the fights is live's.
  - Part of it is the runner's: it now keeps 3 off a pet a fungaloid targets and 3 off a living earth (below), rules
    the live shifts didn't have (the fungaloid 9 against 186).
  - The rest is in whom the monsters' ranged and area hits pick [INFERENCE]: live they land on Logan or beside him
    more often. The next measurement: each caster's and digger's target, Logan or a pet, live against the sim; and the
    next live shift's `dmg_scan.py` table, with these rules.
- **The pets fight 37 % of the time against the live 16-20 % at the same kill rate.** The sim's fights last longer or
  stand closer. Not measured further.
- **The runner reads these specials.** `tamer.AREA_R` / `TARGET_AREA` are built from the scenarios' specials. The
  living earth's earth rise (radius 2 round it: keep 3 off) and the fungaloid's spores (radius 2 round the pet it
  targets: keep 3 off that pet) are new rules for the live runner too.

### Mount Petram: whom the casters and ankhegs hit (2026-11-27)

User: "Measure who the casters and ankhegs target, live versus the sim", then keep improving with the data at hand.
Both runner shifts on level 3 (1.55 h), against 16 sim runs (6.4 h on the level). Each number on one of ours goes to a
type by `dmg_scan.attribute` (special, ground, ranged; melee left out).

| type | live: on Logan / on the pets an hour | Logan's share | sim: on Logan / on the pets | Logan's share |
|---|---|---|---|---|
| ankheg | 186 / 824 | 18 % | 15 / 320 | 5 % |
| fungaloid | 186 / 554 | 25 % | 14 / 250 | 5 % |
| terathan broodwitch | 160 / 276 | 37 % | 67 / 166 | 29 % |
| minotaur runesmith | 82 / 475 | 15 % | 31 / 656 | 5 % |
| volt wisp | 57 / 323 | 15 % | 7 / 38 | 16 % |
| witch harpy | 17 / 326 | 5 % | 17 / 99 | 15 % |
| living earth | 46 / 832 | 5 % | 13 / 551 | 2 % |

**Casters:** their share on Logan matches (the broodwitch 37 / 29 %, the volt wisp 15 / 16 %). Their totals are lower in
the sim, the volt wisp 380 against 45 an hour.
- Most of the sim's casts went to other players. Of the volt wisp's 494 casts, its damage on us was 45 an hour.
- Its released casts all landed: 102 of 105 in 4 runs, few lost to range or sight.
- In view the split is live's: monsters idle 0.62 a second live / 0.64 sim; on us (within 2) 0.25 / 0.45 (sim: its
  target one of us); near another player 0.09 / 0.06 (`logs` scratch, one-second samples).

**Area hitters:** Logan's share is a third of live.
- **The runner's rules:** keep 5 off a runesmith (shift 1 had none) and, since today, keep 3 off a pet a fungaloid
  targets.
- **The ankheg's dig, modelled too narrow:** the live digs (17 reaching us, both captures) hit both pets 16 times. They
  hit Logan 10 times: 6 of 11 with him 1 from the pets at the '*digs*', 4 of 6 with him 3 off them, once Logan alone.
  The sim's dig (radius 2 round its target pet) had reached Logan with 2 of 14 digs on us.

**Changes, all from the two captures:**
- The ankheg's dig: radius 3 round its target with Logan's own chance 0.6 (`chance_player`, new in `World._burst`).
  The pets are always hit. The runner keeps out of it on the dip (`TARGET_AREA_FAR`, radius + 1 = 4).
- `ranged_observed` (new `harness/sim/cast_scan.py --scenario`: a scenario's calibration region and tags):
  - the broodwitch's action 4, 1.23 s cast and 0.52 s flight;
  - the volt wisp's action 3, 1.2 s and 0.5 s, range 15 (4-15 tiles, median 12; 12 before);
  - the witch harpy's action 6, 1.15 s and 0.51 s, range 13;
  - the fen daemon's action 12, 1.21 s and 0.5 s;
  - their effects' hues.
  - Damage and cadence stay the wiki's and the defaults: the live numbers (the broodwitch's 11-54 on the pets,
    median 16) sit within them, and its cast gaps (3.5-7.9 s, n=5) fit the default 6 s.
- The noxweed lashes from 2 tiles: 92 of its numbers on the pets came 0.5 s after its action 3 with it 2 off, none
  from 1 (`melee_observed` `reach` 2; numbers 8-22, median 10).

Level 3, 32 runs, after: 0 runs with a death or a pet death, none leaving a pet. Per hour: 115 kills, 293 on Logan
(253 before this), 8 potions, 127 vet, 114,519 gp a game hour. On Logan, `dmg_scan.py --sim` an hour: the broodwitch 45,
the battleborne 40, the runesmith 40, the ankheg 34 (9 before), the fungaloid 23, the witch harpy 22.

**Still open:**
- **The ankheg's dig:** live, ankhegs are in war mode in view 0.042 of the time against the sim's 0.029, and 57 % of
  the live digs reach us. Of the sim's 134 digs in 8 runs, 116 were on other players or their pets, out of our view. Live
  10 digs an hour reach us, the sim about 3.5.
- **The terathan broodguard:** an action 5 a ranged hit, 1.3-1.8 s later at 5-11 tiles (Logan 29-37, n=3; 11 numbers
  in all). Too few to give it a cadence; not modelled.
- **Other players' kills:** live, 703 Petram monsters died out of our sight (a death packet, no position, no number of
  ours) in 1.55 h. The sim's others killed 838 an hour unseen. Those deaths reach us from an unknown range, so the two
  aren't comparable [INFERENCE].

### Mount Petram: a red ahead on the walk out (2026-12-05)

Live 23:51:42 (docs/NOTES.md "Mount Petram: dead to four reds on the walk out"): a planned leave's fought leg walked 8
steps toward reds in view. The scenario's reds don't come on level 3 by themselves, so `test_sim.py
test_leave_fought_red_ahead` places one (the Mausoleum's mage kit) on the live way out. It shows the leave rule at 1-11
tiles before `leave_fought` read it every step, and at first sight (17) after, seeds 1-8. With that change, level 3
(`--runs 32 --team phoenix_incubus --prior <main store> --compare`, no reds) gave 0 deaths and 112.5k gp a game hour
(107k on 2026-11-27), 113.5 kills an hour, and 321 damage on Logan an hour against the live 1,043.

### Mount Petram: the idols at level 1's strip (2026-12-13)

Live 2026-12-13 20:17:08 (docs/NOTES.md "Mount Petram: dead to the idols at level 1's strip"): a level 3 run's walk in,
the pets left guarding by a dropped "All Follow Me", Logan waiting for them beside level 1's north strip in four idols'
casts and volleys, 100 -> 0 in 8 s. The scenario had one watcher idol spawn and no attack of theirs beyond the wiki's.

- **The idols** (`spawns`, `ranged_observed`, `specials`; every number from three captures): two watcher idols at
  (5524, 2780, 0) and (5511, 2792, 10), two broken idols at (5513, 2783, 7) and (5526, 2794, 2), each `spread` 2.
  Their cast: action 4, a cast every 4 s, range 12, 7-14 on a pet and 8-20 on Logan. Their volley (a `burst` with
  `center` "target", `repeat` 4 bolts 0.15 s apart, 0.8 s after its action 11, every 16 s, reach 12): 7-15 on a pet,
  7-16 on Logan. A `hold`: no chase. The runner takes them as shy (aggro.SHY_EXTRA), and so does `World._think`
  (the nearest of us at the wake).
- **The speech throttle** (`World.SPEECH_THROTTLE_S` 0.5): a speech within it of the last one taken is dropped with
  "Ignoring speech request (speech throttle).", counted in `speech_throttled`; the runner spaces its commands
  (`tamer.SAY_GAP_S`).
- **The replay, `sim/fight2017.py`:** the live layout from 20:16:53.6 (Logan at (5543, 2788, 15), the pets on guard
  beside him, a speech 0.27 s before), the idols where the capture had them, each woken (if the world hadn't) when its
  war flag came live and onto whom it went for; the walk in's first leg to the strip. `--lost-follow` loses the walk's
  first "All Follow Me" whatever its timing, as live. 24 seeds each, the runner of main 7fa0911 (with this simulator
  copied in) against this one:

| | deaths | through the strip | lowest hits: median / min | under 50 | damage on Logan | seconds in an idol's shot (mean) | cover walks | commands throttled |
|---|---|---|---|---|---|---|---|---|
| before | 3 | 20 | 48 / 0 | 14 | 4,102 | 21.0 | 0 | 26 |
| after | 0 | 24 | 72 / 58 | 0 | 700 | 3.6 | 0 | 0 |
| before, `--lost-follow` | 3 | 20 | 48 / 0 | 14 | 4,102 | 21.0 | 0 | 26 |
| after, `--lost-follow` | 0 | 24 | 73 / 17 | 2 | 1,252 | 5.7 | 24 | 24 |

  - After, the follow is taken and the pets come along: no wait, through in 7.9 s, 21-42 on Logan from the casts on
    the way.
  - With the follow lost as live: "waiting for the pets (Bussin at 9)", then "the watcher idol awake and shooting at
    us here on the way in; the pets guard, out of its shot", a cover walk, the pets on the idols, and the dash through
    the strip later (its volleys the two lows under 50).
  - Before, the old runner's follow is throttled in every seed (the replay's world), so both rows are one.
- **Mount Petram level 3, 32 runs** (`--team phoenix_incubus --prior <main store> --compare -- --vet-range 5
  --crawl-learn-s 180`), per hour on level 3 (the walk in's damage isn't counted there):

| | runs with a death | with a pet death | leaving a pet | kills | damage on Logan | potions | vet | banked gp a game hour |
|---|---|---|---|---|---|---|---|---|
| main 7fa0911 (one watcher idol, no throttle) | 1 | 0 | 0 | 117.6 | 480 | 12.8 | 125 | 109,556 |
| before (the idols and the throttle, main's runner) | 0 | 0 | 0 | 118.7 | 382 | 10.6 | 124 | 111,607 |
| after | 0 | 0 | 0 | 118.7 | 451 | 12.3 | 129 | 112,118 |

  - Level 3's damage after against before: +34.5 a run (standard error 24.9, 22 of 32 seeds higher), within the
    noise of one batch [INFERENCE]; main's 480 has its run with a death (1,503).
- **Level 1, 32 runs** (`--level 1`, the same arguments; the idols on the hunted floor):

| | runs with a death | leaving a pet | kills | damage on Logan | from the idols | potions | vet | banked gp a game hour |
|---|---|---|---|---|---|---|---|---|
| before | 0 | 1 | 143.7 | 107 | 58 | 1.3 | 30.6 | 28,364 |
| after | 0 | 0 | 145.8 | 52 | 11 | 0.0 | 32.0 | 28,223 |

- **Tests:** test_sim `test_petram_idols_strip` (the follow taken, no wait; `SAY_GAP_S` 0 throttles it as live; the
  follow lost: the wait ends on the idols' shot, a cover walk, under 6.5 s in a shot; the idols not shy: no cover,
  longer in their shot), `test_corpse_run_floors` (the corpse run by floor, "The corpse run" above). Since 2026-12-14
  the strip test asserts the guarded walk below.

### Mount Petram: the strip pass's parity (2026-12-14)

Live 2026-12-14 00:32:25-37 (docs/NOTES.md "Mount Petram: the four live strip passes of 2026-12-14"): the walk to level
1's strip on follow, three idols' volleys all on Logan, 97 from the idols, 100 -> 30 through. Every run here is the
**Challenger week** (`scenario.load(week="challenger")`, `run.py --week challenger`: Mount Petram is this week's
Challenger dungeon; monster hits x1.5, melee x1.7, gold x1.6, spells as they are).

- **The replay, `sim/fight2017.py --at 0032`:** Logan at (5549, 2779, 15) on 100 hits, the pets beside him (the last
  speech 6.4 s before), the four idols idle where the capture had them that pass, each woken by the world alone; the
  walk in's first leg to the strip with main's runner (b69602c, the `--harness` snapshot), 24 seeds.
- **Cause 1, the first volley** (72 idol war flags in 8 captures 2026-11-03 to 12-14): live it comes 0.52-0.73 s after
  the war flag a third of the time (Kaplan-Meier 0.32 by 0.73 s), else 1.25-6.9 s (0.56 by 3.1 s, 0.89 by 6.9 s); the
  scenario had `first_s` [1, 16] uniform, so no volley landed on Logan in 24 seeds. Now `first_s` [1.2, 7.0] with
  `first_early` {p 0.32, s [0.52, 0.73]} (`World._abilities`, a burst's new `first_early`).
- **Cause 2, the bolts' landing:** each bolt checked its reach (12) and the simulator's line of sight at its landing; in
  60 seeds 29 of 35 bolts at Logan missed (21 beyond 12 as he walked on to the strip, 8 out of sight). Live 0x0015E1AD's
  bolts from (5528, 2794, 0) hit him at (5521, 2785) and (5520, 2784, 10), tiles that line of sight doesn't reach. Now
  the volley is `homing`: reach and sight checked when it goes off, every bolt lands on its target while that one is in
  view (not through the teleporter) (`World._burst`).
- Unchanged and checked: the wake (aggro range 10, the Mausoleum's wake delay; the sim's wakes came at 4-10 tiles off
  Logan, live 4-13), whom they pick (the sim's 53 wakes: 26 Logan, 27 a pet; live first numbers within 3 s: Logan 20,
  pets 18), the cast (a number 0.6 s after the war flag, every 4 s).

| 00:32 pass, main's runner | idol damage on Logan to the step: mean / median / max | of it from volleys (all seeds) | lowest hits median / min | first idol number -> teleport (median) |
|---|---|---|---|---|
| live (one pass) | 97 | 97 (7 bolts) | 30 | 4.2 s |
| simulator before (24 seeds) | 7 / 10 / 14 | 0 | 89 / 72 | 3.2 s |
| simulator after (24 seeds) | 19 / 12 / 66 | 257 | 89 / 37 | 3.2 s |
| simulator after (200 seeds) | 16.7 / 11 / 66 (p90 49; 50+ in 16) | | | |

  The other three live passes took 0, 0 and 13 (mean of the four 27.5). The 20:17 layout (`--at 2017`, follow taken)
  moved less: 29 / 28 / 42 before, 28 / 27 / 44 after: its idols are woken on schedule (WAKES) beside Logan. The 97 is
  still past every simulated pass [INFERENCE: three early volleys, all on Logan, 0.32^3 for the timing alone; the
  remaining gap may be the targets: all three went to Logan live, about half go to a pet in the simulator].

### Mount Petram: the pets guard on the walk to the strip (2026-12-14)

User 2026-12-14: when the idols start shooting on the walk to the strip, "All Guard Me" and walk on (no stand), the
pets draw the idols, then "All Follow Me", through once the pets are within 3, waiting only a few seconds
(`HuntLoop.walk_in_guarded`, docs/HUNT_LOOP.md "In and out of a dungeon"). Tuned and judged in `sim/fight2017.py`
(the calibrated idols above), 24 seeds each, Challenger week.

- **Tuning** (the follow trigger, K = `GUARD_FOLLOW_STEPS`, W = `GUARD_WAIT_S`; mean idol damage on Logan to the step
  and the lowest hits of 24, for 00:32 / 20:17 / 20:17 `--lost-follow`):
  - The follow on the pets' first hit on an idol (`Team.engaged`) came 0.6 s after the guard in every seed: the
    phoenix and the incubus cast from where they stand (docs/SIM.md "Pets: where they fight from"), so the guard
    doesn't bring them nearer the idols than Logan, and the idols keep shooting the nearest, him. Against K alone (the
    grid before the calibration above) it was the same on the follow-taken passes and worse with the follow lost
    (36.8 against 26.1-29.2). Dropped.
  - Any wait beside the strip costs: W 1.5 and 3 s gave 10-30 more a pass and 1-2 deaths in 24 at K 2-12 (Logan on the
    strip's row in the shots, ~2 s more with the step's firing move); W 0 left no pet behind either (on "All Follow Me"
    a pet in view comes through). W 0.
  - At W 0: K 4: 18.1 (36) / 24.5 (63) / 26.9 (55); **K 6: 15.2 (55) / 25.3 (61) / 26.9 (57)**; K 8: 15.0 (63) / 27.8
    (45) / 28.9 (42); K 10: 19.1 (37) / 28.5 (56) / 27.5 (19). K 6.
  - Only within `TELE_DASH_R` 15 route steps of the teleporter: with the stop at any distance, test_sim `test_hunt`'s
    Mausoleum walk in (seed 1) guarded at a calamity 58 steps out, the phoenix stayed casting there out of a command's
    reach and was left on Maus 2 (the run ended "AlaFlambe out of view for 30 s"). The strip passes all start within 15.
  - A shot already within K steps of the strip: no guard, the dash. With the guard there too, its 'All Guard Me' and
    'All Follow Me' 0.6 s apart (`SAY_GAP_S`) held Logan on the strip's row: in the first level 3 batch two volleys
    and two casts took him 100 -> 0 on the strip (seed 10, "'All Follow Me' 2 steps from it").
- **The strip replays** (main b69602c's runner in the `--harness` snapshot against this one, the same simulator):

| replay | runner | deaths | through | lowest hits median / min | idol damage on Logan to the step: mean / max | seconds in an idol's shot (mean) | pets left on level 1 | seconds to the teleport (median) |
|---|---|---|---|---|---|---|---|---|
| 00:32 | before | 0 | 24 | 89 / 37 | 19 / 66 | 1.5 | 0 | 10.5 |
| 00:32 | after | 0 | 24 | 88 / 55 | 15 / 50 | 1.6 | 0 | 10.5 |
| 20:17 | before | 0 | 24 | 73 / 56 | 28 / 44 | 3.6 | 0 | 7.9 |
| 20:17 | after | 0 | 24 | 75 / 61 | 25 / 35 | 3.6 | 0 | 7.9 |
| 20:17 `--lost-follow` | before | 0 | 24 | 28 / 2 | 115 / 149 | 5.7 | 0 | 19.8 |
| 20:17 `--lost-follow` | after | 0 | 24 | 71 / 57 | 27 / 43 | 3.6 | 0 | 7.9 |

- **Level 3, 32 runs** (`--level 3 --week challenger --team "AlaFlambe, Bussin" --prior <main store> --compare -- --vet-range
  5 --crawl-learn-s 180`; per game hour of the runs; the walk in's damage isn't in run.py's damage on Logan, so the idol
  acts on Logan over every walk in are counted from the wake records):

| | runs with a death | with a pet death | leaving a pet | kills | damage on Logan | idol acts on Logan (all walk ins) | banked gp a game hour |
|---|---|---|---|---|---|---|---|
| before (main's runner) | 1 | 0 | 0 | 84.2 | 378 | 39 | 142,896 |
| after | 1 | 1 | 0 | 84.9 | 380 | 41 | 143,813 |

  The death in both is seed 16's minotaur battleborne on level 3; the pet death (seed 25) a minotaur runesmith's on
  level 3. A first after-batch with the guard also inside K steps had seed 10 dead on the strip (above).
- **Level 1, 32 runs** (`--level 1`, the same arguments): before and after the same to the digit (0 deaths, 0 pet
  deaths, 0 left, 130.5 kills, 121 damage on Logan of which 25.9 from the idols, 45,665 gp a game hour): a level 1 run
  has no `--enter-via` leg, the idols there are the patrol's.
- **So:** on the follow-taken passes the guarded walk is about even with main's dash (2-4 less idol damage a pass, a
  higher floor: the lowest of 24 at 55 and 61 against 37 and 56), much better when the follow was lost (the old wait
  for the pets in the shots); the batches can't tell them apart. The pets don't draw the idols: they cast from where
  they stand. [INFERENCE: melee pets, which close in, would.]
- **Tests:** test_sim `test_petram_idols_strip`: the 20:17 and 00:32 passes, seeds 1-3, the guard by the first idol
  number on Logan, no stand or wait, "All Follow Me" before the step, no pet left; `SAY_GAP_S` 0 still throttled; the
  follow lost: the guarded walk, under 6.5 s in a shot; the idols not shy: no guarded walk, longer in their shot.

### Mount Petram: alone with a broodguard (2026-12-14)

Live 2026-12-14 13:18:20-31 on level 3 a broodguard woke on Logan 7 off while the pets fought a volt wisp, swung on him
from 2 for 8 s with no 'All Kill' at it, 90 -> 12 (docs/NOTES.md "Mount Petram: alone with a broodguard"). Challenger
week throughout.

- **The scenario** (`petram.json`, from captures 20261125_150950, 20261127_111908 and 20261214_103906): the
  broodguard's `melee_observed` reach 2 (33 of 33 swings with a number at 2; its melee and swing the kb's as before) and
  its wave, a `spray` special (action 5, `telegraph_s` 0.76, `ring_s` 0.1, `radius` 11, the first 0.6-4.0 s after its
  war flag, 15.2-17.7 s apart; Logan 36-51, the pets 50-72, the normal week's song-corrected; `damage_provoked` its pet
  numbers x 7 [INFERENCE]). A special took no week factor then: in a Challenger batch the wave landed the normal week's
  numbers (live this week about 1.5 x; since 2026-12-18 `WEEKS` `special_x` 1.5, "Weekly status"). `aggro.melee_reach`
  reads the same entry, so the runner knows the reach too.
- **The replay, `sim/fight1318.py`:** the live layout at 13:18:11.2 (Logan at (5726, 2866) on 100; Bussin (5731, 2867)
  and AlaFlambe (5736, 2869) on guard on the wisp at (5740, 2874), awake on AlaFlambe; 'All Guard Me' 0.05 s before),
  the broodguard and the broodwitch spawned 5.7 s in at (5720, 2858) and (5718, 2852) idle, the live command's
  arguments, 40 s. Logan's own swings as live (the server's; the simulator has none): a melee monster on him within 2
  gets one every 2.45 s and 1-2 numbers of 56-137 on it (`--no-own-swings` without). Before = main d7ac76e's runner (a
  `--harness` snapshot with this simulator and data copied in, `--set aggro._REACH=` main's reaches: the broodguard at
  1); "reach" = the same runner with the scenario's reach 2; after = this branch. Per seed: death, lowest hits, damage
  on Logan by source, the seconds a melee monster swung on him (its target him, within its reach) with no pet's target
  it ("alone"), the first 'All Kill' after its war flag, the vet channels he began on himself with one swinging on him.

| 24 seeds (1-24) | deaths | lowest hits median / min / under 30 | damage on Logan (mean) | broodguard melee / wave / wisp | alone s mean / max | 'All Kill' after its war flag (median s) | vet on himself beside it | retreats |
|---|---|---|---|---|---|---|---|---|
| before (main) | 2 | 26 / 0 / 15 | 3,849 (160) | 2,495 / 991 / 363 | 8.9 / 19.4 | 0 | 26 | 2 |
| before, no own swings | 3 | 13 / 0 / 17 | 3,986 (166) | 2,444 / 1,059 / 483 | 8.4 / 17.1 | 1 (18.6) | 22 | 6 |
| reach 2 only | 0 | 41 / 2 / 9 | 2,794 (116) | 1,443 / 1,027 / 324 | 4.6 / 13.8 | 1 (23.1) | 4 | 17 |
| after | 0 | 52 / 2 / 8 | 2,400 (100) | 990 / 869 / 541 | 2.0 / 6.7 | 15 (4.0) | 1 | 8 |

| 200 seeds | deaths | lowest hits median / under 30 | damage mean | alone s mean / max | 'All Kill' (median s) | vet on himself beside it |
|---|---|---|---|---|---|---|
| before (main) | 13 | 29 / 102 | 152 | 8.2 / 19.4 | 2 (19.2) | 208 |
| reach 2 only | 0 | 40 / 59 | 118 | 4.4 / 18.4 | 3 (18.1) | 77 |
| after | 0 | 48 / 43 | 102 | 2.0 / 9.9 | 140 (4.2) | 9 |
| after, the rule at any hits (rejected) | 0 | 49 / 43 | 95 | 0.7 / 2.7 | 166 (3.6) | 21 |

  With Logan's own swings, `Team.engaged` reads the broodguard as the pets' fight in the replay as live, and
  `Team.fight`'s 'All Kill' rule went out in 2-3 of 200 seeds before and with the reach alone (67 of 200 without the
  own swings). The wisp's shots on Logan (the simulator's `SHOT_AT_PLAYER_P` share of a shooter's shots at a pet; none
  live in these seconds) are in every row. Not reproduced: the pass-over "it can't see us from 8 tiles" (the replay's
  runner holds with the pets busy instead; docs/PLAN.md).
- **Batches** (32 runs each, `--team "AlaFlambe, Bussin" --prior` the main store `-- --vet-range 5 --crawl-learn-s 180`;
  before: the snapshot with main's reaches; per hour on the level as `--compare`; banked a game hour):

| batch | runner | runs with a death | with a pet death | leaving a pet | kills / h | damage on Logan / h | banked gp / h | 'All Kill' alone |
|---|---|---|---|---|---|---|---|---|
| Petram 3 (`--level 3 --week challenger --compare`) | before | 2 | 1 | 0 | 101.9 | 779 | 143,676 | - |
| Petram 3 | after | 1 | 1 | 0 | 103.3 | 698 | 147,992 | 0 |
| Ossuary 2 (`--scenario ossuary --level 2`) | before | 1 | 0 | 13 | 183.6 | 330 | 75,202 | - |
| Ossuary 2 | after | 0 | 0 | 15 | 183.6 | 349 | 75,357 | 2 |
| Ossuary 2 | the rule at any hits (rejected) | 1 | 0 | 14 | 183.8 | 406 | 70,168 | 29 |

  Petram's gain is the reach (the rule didn't fire there); its deaths are seed 12 (fungaloid and moss giant, before
  only) and seed 30 (a moss giant beside him, both). Ossuary level 2 leaves a pet in 13-15 of 32 runs either way (the
  runs' ends: an open question of its own). The ungated rule fired 29 times there and cost: its first version, with no
  sight check, sent the pets at a nightmare beside Logan they couldn't see from 4 off, and the simulator's casters
  stood on it without a shot for 3 minutes (`World._step_to_shot` found no tile) [INFERENCE: live pets would path].
- **Test:** test_sim `test_petram_brood_alone` (seeds 1-3: alive, under 4 s alone each, no vet channel on himself
  beside it, an 'All Kill' by the rule; main's runner 5.1, 12.5 and 8.0 s alone, the reach alone 0.9, 6.7 and 3.8 s).

### Mount Petram: the witch harpy's burst (2026-12-14)

Live 2026-12-14 14:55:43-46 and 13:59:03-07 on level 3 two witch harpies took Logan 100 -> 4 in under 4 s each time
(31, 33, 32; 35, 28, 33), after cover walks "out of its shot" to 13 off one and vet channels on himself there
(docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)"). Challenger week throughout.

- **The scenario** (`petram.json` `ranged_observed["witch harpy"]`, from `sim/harpy_scan.py` over captures
  20261125_150950, 20261127_111908, 20261213_201000 and 20261214_103906): range 14 (13 before; its bolts left for one of
  us 14 off 8 times), `every_s` 3.0 (the default 6.0 before: a cast every 1.57 s live, one harpy's numbers on us 3.0 s
  apart, median of 156), `volley` 0.3 within 4 (a number on one of us 1-4 off its victim at the same instant ~0.45 of
  the time live), `at_player_p` 0.08 (with the volley: 25 of 124 live landed casts with a pet nearer hit Logan). Its
  damage stays the wiki's x `ranged_kb_factor` (the pets 12.5-17.5, Logan x 1.6: 20-28; live normal week 7-25 median
  16 and 23, 26), x the new Challenger `spell_x` 1.3 ("Weekly status" below).
  `sight` false: its spells land within range whatever our map's sight (`World._shot_sees`; 13 of its 48 live numbers on
  Logan came where our map has no sight of him from it; `fight1455.py --sighted` for the other model).
- **Parity, open:** live the harpies put 447 an hour on Logan on level 3 in the two Challenger captures (2.64 h,
  `dmg_scan.scan` with RANGED_R 14: 29 % of all he took there); the batches below 148 (main's runner).
  [INFERENCE] the simulator's shy monsters turn to a nearer pet (`_retarget_near`); the live 14:55 harpy kept its bolts
  on Logan 13 off with the pets 9 off it for 14 s.
- **The replay, `sim/fight1455.py`:** --at 1455 (default): 14:55:25.4, Logan at (5690, 2823) on 100, the pets on (5689,
  2822) on guard on the first harpy, it awake on Logan from (5691, 2831) (where it cast from live; the simulator's
  casters stand), the second spawned idle at (5701, 2813) 12.6 s in (into view live 14:55:38.0), the live command's
  arguments, the crawl from level 3's arrival as live, 40 s. --at 1358: 13:58:55.8, Logan at (5715, 2803) just after
  the cover walk there, two harpies awake on the pets at (5702, 2814) and (5701, 2814), the pets at (5711, 2807). Before
  = main 1fe28fe's runner (a `--harness` snapshot with this simulator and data). Variants of this branch by `--set`:
  "reach, by sight" = the measured reach with our map's sight (`aggro._BLIND=set()`), "held" = reach and sight-free
  shot but held by the pets (`tamer.COVER_UNHELD=()`), "one harpy unheld" (`tamer.COVER_UNHELD_N=1`), "after" = two
  harpies unheld (shipped). Per seed: death, lowest hits, damage on Logan, the most from the harpies in any 4 s, the
  seconds in an awake harpy's reach (and sight, the model's), the vet channels he began on himself there, the cover
  walks and those ending in an awake harpy's reach (as they began).

| 24 seeds, model | runner | deaths | lowest hits median / min / under 30 | damage on Logan (mean) | most in 4 s median / max | s in a harpy's shot (mean) | vet on himself in it | covers (into its reach) |
|---|---|---|---|---|---|---|---|---|
| 14:55 | before (main) | 1 | 49 / 0 / 3 | 4,217 (176) | 64 / 97 | 38.4 | 69 | 48 (47) |
| 14:55 | reach, by sight | 0 | 63 / 48 / 0 | 1,698 (71) | 43 / 52 | 23.9 | 18 | 0 (0) |
| 14:55 | held | 0 | 63 / 48 / 0 | 1,698 (71) | 43 / 52 | 23.9 | 18 | 0 (0) |
| 14:55 | one harpy unheld | 0 | 72 / 65 / 0 | 573 (24) | 28 / 35 | 10.2 | 0 | 98 (7) |
| 14:55 | **after** | 0 | 63 / 48 / 0 | 1,698 (71) | 43 / 52 | 23.9 | 18 | 0 (0) |
| 13:58 | before (main) | 0 | 53 / 16 / 4 | 3,299 (137) | 54 / 82 | 38.6 | 54 | 0 (0) |
| 13:58 | reach, by sight | 1 | 39 / 0 / 5 | 4,420 (184) | 67 / 108 | 36.5 | 34 | 30 (28) |
| 13:58 | held | 0 | 53 / 16 / 4 | 3,109 (130) | 54 / 82 | 32.0 | 53 | 10 (0) |
| 13:58 | **after** (one unheld the same) | 0 | 100 / 100 / 0 | 0 (0) | 0 / 0 | 2.1 | 0 | 48 (23) |
| 13:58, `--sighted` | before (main) | 0 | 53 / 16 / 4 | 3,299 (137) | 54 / 82 | 38.6 | 54 | 0 (0) |
| 13:58, `--sighted` | reach, by sight | 0 | 69 / 35 / 0 | 670 (28) | 31 / 65 | 3.0 | 0 | 46 (0) |
| 13:58, `--sighted` | after | 0 | 100 / 100 / 0 | 0 (0) | 0 / 0 | 2.0 | 0 | 48 (19) |

  14:55 is the same under both models (every tile there in sight). At 14:55 main's runner walked to 13 off the first
  harpy ("out of its shot") and back and channelled on himself there; with its reach 14 there is no such tile within 4
  of the pets: "cover: the witch harpy (reach 14) shoots us here; no tile out of its shot within 4 of the pets; staying
  by them", the bard skills land and the pets kill it (seed 3: Peacemaking 13 s in, dead at 20 s); the second harpy
  comes after, so the two-harpy rule doesn't fire there. At 13:58 the reach by our sight walks him to (5712, 2808), out of
  both harpies' sight by our map (all 46 walks under `--sighted`): live a harpy's bolt hit him there 3 s after the same walk, and with
  the harpy needing no sight (the scenario) that rule is worse than main's (184 against 137). Held by the pets with the
  sight-free reach there is no tile and he stays in both shots (130). With two harpies unheld the first cover takes him
  8 steps to (5707, 2798), out of both, and nothing lands. "Covers into its reach" counts every awake harpy at the walk's
  start, also the one the pets fight off his target: none of those 23 put a number on him.
- **Batches** (32 runs each, `--scenario petram --level 3 --week challenger --team "AlaFlambe, Bussin" --prior` the main
  store `-- --vet-range 5 --crawl-learn-s 180`, seeds 1 and 101 together, 64 runs; the scenario's sight-free harpy;
  before: the snapshot; per hour on the level as `--compare`, banked a game hour):

| batch | runner | runs with a death | with a pet death | leaving a pet | kills / h | damage on Logan / h | of it the harpies' / the volt wisps' | banked gp / h |
|---|---|---|---|---|---|---|---|---|
| Petram 3 | before (main) | 1 | 2 | 0 | 101.1 | 964 | 148 / 64 | 149,651 |
| Petram 3 | held | 1 | 2 | 0 | 98.8 | 925 | 172 / 53 | 146,464 |
| Petram 3 | one harpy unheld | 1 | 3 | 1 | 95.6 | 981 | 147 / 39 | 144,847 |
| Petram 3 | one harpy unheld, `to_pet` held off it too | 1 | 3 | 1 | 94.0 | 953 | 136 / 66 | 141,926 |
| Petram 3 | **after** (two harpies unheld) | 1 | 2 | 0 | 98.6 | 931 | 167 / 52 | 146,583 |
| Ossuary 2 (`--scenario ossuary --level 2`) | before (main) | 0 | 0 | 15 | 183.6 | 349 | - | 75,357 |
| Ossuary 2 | after | 0 | 0 | 15 | 183.6 | 349 | - | 75,357 |

  Per block (seed 1 / 101) the after: kills 98.2 / 99.1, banked 147,115 / 146,064, before 100.5 / 101.7 and 148,130 /
  151,177. The deaths: before seed 119 (a lichenid), after seed 31 (a living earth and a broodguard beside him; re-run
  alone the same, no harpy or wisp in its last minute): none to a harpy. One harpy unheld fired its cover 161 times in
  32 runs (5 a run); beside a harpy the pets fight it shuttles with `to_pet` ("to a hurt pet: AlaFlambe (72%) in reach
  from the witch harpy's shot, not a disease shooter: going in", the cover out again 1 s later, AlaFlambe 72 -> 44 %
  unvetted), and holding `to_pet` off the harpy too costs more. The rules fire only where a type's measured reach is
  past 12/13 or its sight is off (the harpy and the volt wisp, Petram level 3 only): the Ossuary's level 2 is the same
  to the digit, as any other scenario would be. **So:** the replays gain (14:55 176 -> 71, 13:58 137 -> 0, no death or
  near-death left); the batches cost about 2 % (kills 101.1 -> 98.6, banked -2.0 %, damage on Logan -3.4 %) and save
  no death there, the simulator's harpies doing a third of the live harpies' damage an hour (parity above).
- **Test:** test_sim `test_petram_harpy_reach` (14:55 seeds 1-3: alive, no cover walk into an awake harpy's reach and
  sight, under 300 on Logan together, main's runner 2 such walks in each and 578, this branch 170; 13:58 seeds 1-3: under
  6 s in a harpy's shot each, no vet channel on himself in it, the two-harpy cover in a seed; main's 39.7 s mean and 9
  channels, this branch 2.1 s and none); `test_week_status` the harpy's spell x 1.3 in a Challenger week.

### Mount Petram: the volt wisp's burst and the day's shots on Logan (2026-12-14)

Live 2026-12-14 18:48:00.97-04.94 a volt wisp alone took Logan 100 -> 2 (shock 36, spell 41, shock 33, spell 41) after a
walk to a hurt pet into its shot (docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's shots on Logan
(2026-12-14)"). Challenger week throughout.

- **Parity first** (`dmg_scan.py`: live `--scenario petram --level 3 --bursts 10` over the three runs' windows, 2.61 h;
  simulated `--sim` over `run.py --scenario petram --level 3 --week challenger --team "AlaFlambe, Bussin" --prior` the
  main store `-- --vet-range 5 --crawl-learn-s 180`, seeds 1 and 101, 64 runs, main's runner). The live attribution: a
  number within 0.7 s after (0.06 before) an effect on Logan goes to its caster (new: the shot rule), else the old rules.
  A window: the worst 4 s from a number on Logan, none overlapping (`dmg_scan.bursts`, run.py's `bursts` / `bursts_60`):

  | on Logan an hour | live | before | after |
  |---|---|---|---|
  | all | 1,510 | 931 | 1,626 |
  | witch harpy | 470 | 167 | 514 |
  | volt wisp | 182 | 52 | 242 |
  | terathan broodwitch | 170 | 104 | 189 |
  | petram cultist | 101 | 12 | 50 |
  | fen daemon | 74 | 29 | 34 |
  | terathan broodguard | 106 | 253 | 307 |
  | minotaur battleborne / runesmith | 18 / 18 | 90 / 69 | 79 / 47 |
  | 4 s windows with 60+ (an hour) | 16 (6.1) | 18 (0.62) | 77 (2.69) |
  | worst three | wisp 151, harpy 122, cultist 113 | battleborne + harpy 131, battleborne 99, living earth + broodguard 91 | battleborne 124, battleborne 120, wisp 117 |

  `parity.py` (seed 1, 32 runs, `--since 2026-12-14T12:50`): damage on us 926 `<<` -> 1,548 (live 1,422, 965-1,927);
  potions 26.4 -> 43.7 `>>` (live 28.2); kills 77.6 -> 75.0 (`<<` both, live 94.6).
- **The model** (`petram.json` `ranged_observed`, `World._release` / `_impact` / `_in_all_r`): `all_r`: the spell goes
  at every one of us within it of the caster at once, sight or not (the harpy 16 instead of its volley and at_player_p,
  the wisp 16, the broodwitch 12, the fen daemon 5, the cultist 13, a new entry: action 233, bolt hue 2798); `every_s`
  3.4 (the shots at us 3.33-3.44 s apart live; 6.0 before, the harpy 3.0); `land_p`: the share of its casts that land
  on us at all, fitted to the live hour (harpy 0.27, wisp 0.2, broodwitch 0.15, fen daemon 0.15, cultist 0.2; live
  within reach of an awake one a shot on Logan every 19-49 s, 0.07-0.18 of the 3.4 s turns, a floor); the wisp's
  `shock` (chance 0.35 on each of us at the bolts' instant, Logan 24-32 a normal week x `spell_x`, the pets 42-45, Logan
  held 3.1 s, "You have been shocked and cannot move!"). The overrated melee types (broodguard, battleborne, runesmith)
  stay open.
- **The replay, `sim/fight1848.py`:** 18:47:47.3, the wisp awake on AlaFlambe at (5739, 2870), both pets on it, Logan
  at (5741, 2856) 14 off just after 'All Patrol', the live command's arguments, 40 s. `--land-p 1.0`: its shot on every
  turn, as live 18:47:50-18:48:04; 0.2 the scenario's. Before = main 1091e5e's runner (`--harness` snapshot, this
  simulator and data, `--set "aggro._BLIND={'witch harpy'}"`); reach = this branch with `tamer.COVER_HOLDERS` and
  `TO_PET_HOLDERS` off; after = this branch:

  | 24 seeds | runner | deaths | lowest hits median / min / under 30 | on Logan (mean) | most in 4 s median / max / 60+ | shocks on him | s in its reach awake | 'going in' | covers (not held) | the wisp dead |
  |---|---|---|---|---|---|---|---|---|---|---|
  | land_p 1.0 | before | 3 | 25 / 0 / 14 | 3,937 (164) | 87 / 120 / 23 | 29 | 19.0 | 16 | 1 (0) | 15 |
  | land_p 1.0 | reach | 3 | 25 / 0 / 14 | 3,918 (163) | 87 / 120 / 23 | 30 | 19.2 | 16 | 8 (0) | 14 |
  | land_p 1.0 | **after** | 1 | 100 / 0 / 2 | 373 (16) | 0 / 131 / 3 | 3 | 2.2 | 0 | 42 (40) | 0 |
  | land_p 0.2 | before | 0 | 67 / 7 / 3 | 1,117 (47) | 34 / 87 / 8 | 10 | 22.9 | 4 | 0 (0) | 23 |
  | land_p 0.2 | **after** | 0 | 100 / 100 / 0 | 0 (0) | 0 / 0 / 0 | 0 | 1.0 | 0 | 28 (28) | 0 |

  After, the cover walks him out of its reach ("its shot holds us: not held by the pets"), the pets leave it on guard
  (their leash 14 from him) and it lives. The after's death (seed 14): the cover took him 21 off, out of view, and a walk
  to Bussin went back in reach of a wisp the runner no longer saw. Rejected: the cover's tile kept in view (17 off):
  1.0 deaths 4, 2,088 on Logan (the wisp stepping after its target put him back in reach each time).
- **Batches** (as above; per hour on the level, banked a game hour; the 128-run lines add seeds 201 and 301):

  | batch | runner | runs with a death | with a pet death | leaving a pet | kills / h | on Logan / h | banked gp / h | 60+ in 4 s (an hour) |
  |---|---|---|---|---|---|---|---|---|
  | Petram 3, 64 | before (main) | 2 | 0 | 1 | 94.6 | 1,626 | 140,287 | 77 (2.69) |
  | Petram 3, 64 | reach and sight only | 4 | 1 | 0 | 98.6 | 1,257 | 143,506 | 53 (1.88) |
  | Petram 3, 64 | holders held at 0.5, cover unheld always | 2 | 3 | 0 | 98.8 | 1,292 | 144,982 | 49 (1.74) |
  | Petram 3, 64 | **after** | 4 | 2 | 0 | 99.4 | 1,313 | 145,163 | 52 (1.84) |
  | Petram 3, 128 | before (main) | 3 | 1 | 1 | 95.9 | 1,506 | 141,950 | 136 (2.35) |
  | Petram 3, 128 | reach and sight only | 5 | 3 | 1 | 97.8 | 1,306 | 142,535 | 96 (1.66) |
  | Petram 3, 128 | **after** | 5 | 2 | 1 | 97.3 | 1,351 | 143,094 | 103 (1.78) |
  | Ossuary 2, 32 | before / after | 0 / 0 | 0 / 0 | 15 / 15 | 183.6 / 183.6 | 349 / 349 | 75,357 / 75,357 | 2 / 2 |
  | Mausoleum 3, 32 | before / after | 5 / 5 | 0 / 0 | 2 / 2 | 173.8 / 173.8 | 1,296 / 1,296 | 144,339 / 144,339 | 10 / 10 |

  Deaths in the 128: before two to the wisp (seeds 15, 113) and a runesmith; after one with the wisp (seed 1, with a
  spider), the rest moss giants, a runesmith, a battleborne with a harpy (seeds 106, 123, 126, 212: the same in the reach
  run: the paths change with the reach) [INFERENCE: 3 against 5 of 128 is within chance]. Kills +1.5 %, banked +0.8 %,
  damage on Logan -10 %, 60+ windows -24 %. Ossuary and Mausoleum the same to the digit (no petram caster there).
- **Tests:** test_sim `test_petram_wisp_shot` (fight1848 seeds 1-3 at land_p 1.0: alive, no "going in", under 200 on
  Logan together (main's runner 624), the cover not held by the pets in each); `test_petram_brood_alone`'s alone_kill
  check now with the wisp's cover held by the pets (with it unheld he is never alone with the broodguard).

### Mount Petram: dead dashing past an amber elemental (2026-12-14)

Live 2026-12-14 21:33:55-58 an amber elemental woke beside Logan 4 steps from level 1's north strip; the dash's potion
stop held him 1.52 s beside it in its shards and a broken idol's volley, dead on the strip by 1 hit (docs/NOTES.md
"Mount Petram: dead dashing past an amber elemental (2026-12-14 21:33)"). Challenger week throughout.

- **The model:** the amber elemental's shards in `petram.json` `specials` (the amethyst's burst: action 5, 0.6 s, radius
  2, a bleed; numbers the normal week's, the measured Challenger / 1.5); its swing as before (the kb's melee x 1.7
  against the armor gives Logan 14-44, live 23).
- **The replay, `sim/fight2133.py`:** 21:33:50.61, Logan at (5541, 2790) on follow with the pets beside him, the walk in's
  leg to the strip (`walk_in_legs`), the live command's arguments with the live runner's human profile ("normal",
  seeded: the live 0.43 s to 'All Follow Me' and the potion's stand; `--human off` left the stand 0.2 s shorter), the
  four idols and the elemental idle where the capture had them, the elemental at 56 % woken only with Logan 2 off (as
  live), the three idols woken 0.52, 1.19 and 1.97 s after it (live; the world's own wakes came later and took none of
  the live volleys), its shards at their Challenger numbers (`SHARDS_X` 1.5 then; since 2026-12-18 `WEEKS` `special_x`). Before =
  main 4b3523f's runner (`--harness` snapshot, this simulator and data):

  | 200 seeds | before | after |
  |---|---|---|
  | deaths | 4 | 0 |
  | lowest hits median (min) | 60 (0) | 70 (46) |
  | runs under 50 hits | 75 | 2 |
  | damage on Logan (mean) | 11,723 (59) | 7,854 (39) |
  | its shards / the idols' volleys on Logan | 689 / 2,558 | 27 / 142 |
  | seconds beside it (mean) / to the teleport (median) | 1.1 / 8.2 | 0.6 / 7.2 |
  | pets left on level 1 / dead | 0 / 0 | 0 / 0 |

  24 seeds (1-24): deaths 0 / 0, lowest median 65 -> 71 (min 23 -> 52), under 50 9 -> 0, damage mean 53 -> 37. The
  candidates (each alone, 200 seeds, deaths / under 50 / mean damage; before 4 / 75 / 59): the stand ('All Guard Me'
  and the pets at it, `walk_in_fight`, at 60 %+) 49 / 126 / 103 (the idols volley the whole 20-30 s stand); a potion
  before the dash 3 / 79 / 61; the dash's way round the tiles beside it 4 / 75 / 59 (never differs: woken 2 off the
  elemental steps to his south, the way NW isn't beside it); no potion stop beside it 1 / 68 / 57; the strip's firing
  move at once 0 / 1 / 39; both 0 / 2 / 39 (kept: the first is what live needed, out of the shards' radius by 56.99;
  the second alone wouldn't have saved 21:33, dead 0.11 s after the step onto the strip).
- **Batches** (`run.py`, `--prior` the main store, 32 runs each; Petram's before = the 4b3523f snapshot, the others' =
  main 9437ca7 with the gold gates, after = this branch merged with it):

  | | deaths | pet deaths | damage on Logan | banked | kills |
  |---|---|---|---|---|---|
  | Petram 3 Challenger, seeds 1 + 101 (`--team "AlaFlambe, Bussin" -- --vet-range 5 --crawl-learn-s 180`) | 2 -> 4 | 0 -> 1 | 35,524 -> 36,823 | 4,817,812 -> 4,678,997 | 2,820 -> 2,757 |
  | Tidal Tomb 3, seed 1 | 4 -> 5 | 0 -> 0 | 5,449 -> 5,998 | 2,995,331 -> 2,952,999 | 2,631 -> 2,598 |
  | Ossuary 2, seed 1 | 0 -> 0 | 0 -> 0 | 6,181 -> 6,389 | 1,690,422 -> 1,709,531 | 3,124 -> 3,168 |
  | Mausoleum, seed 1 | 3 -> 3 | 0 -> 0 | 19,675 -> 19,675 | 2,422,105 -> 2,422,105 | 2,443 -> 2,443 |

  Every Petram run crosses the strips, so every run's course differs after the first crossing; the four after-deaths
  (seeds 14, 113, 123, 125) and the two before (10, 126) all came in level 3 fights, none on a dash or a strip (their
  logs: seed 14's one dash, a shot at the strip, 11 minutes before; the others none). The strip rule never applies on
  Tidal Tomb, the Ossuary or the Mausoleum (no one-way teleporter there): the Mausoleum's batch (37 dashes, the potion
  rule never fired) is identical. The potion rule fired on 9 of 71 dashes in the Tidal Tomb and Ossuary batches (an
  oozing noughtilus, a bottomfeeder, fire ants, a skeletal guardian beside Logan): all 9 through, the drink 0-2 s
  later with the same hits as the drink before in 7 (57 against 75 and 60 against 65 in the other two), none under 50
  on the dash, the step through as early or earlier; those runs' courses then differ (5 of 32 on Tidal Tomb, 6 of 32
  in the Ossuary; the rest identical). Tidal Tomb's extra death (run 1) came on level 3 10.5 min after its dash (a
  voidfin and two ironscale groupers, 7/100 under the vet supplies). The Tidal Tomb walk-in replays
  (`sim/fight1627.py`, `fight1619.py`, 48 seeds each) are identical before and after.
- **Superseded** by "Heal potions on the move" below: no potion stop on any walk; `DASH_POTION_R` / `DASH_POTION_LOW`
  removed.

### Mount Petram: every week's spawns (2026-12-16)

The rock guar (level 1, (5607, 2771, 45)) and the diamond elemental (level 3, (5727, 2794, -10)) spawn every week
(user #17212; docs/NOTES.md "Mount Petram: the rock guar, the diamond elemental and the witch harpies' spawns"); the
week (`--week`) changes their stats and gold only, as every type's. Level 3's witch harpies: four from three spots
(two at (5699-5701, 2813-2814), one at (5718, 2821), one at (5691, 2834)), not two. `test_petram_week_spawns`.

Level 3, 96 runs, seed 17, `--week challenger --team "AlaFlambe, Bussin" -- --vet-range 5`; per hour on the level
(parity.py `--since 2026-12-14T00:30`; live 21 visits, 3.76 h):

| | runs with a death | pet deaths | kills | on Logan | witch harpy on Logan | harpies met | diamond elementals met | banked gp |
|---|---|---|---|---|---|---|---|---|
| before | 10 | 4 | 96.1 | 1,238 | 146 (0.12) | 6.5 | 0.0 | 170,816 |
| after | 7 | 5 | 94.0 | 1,425 | 340 (0.24) | 11.4 | 2.3 | 164,355 |
| live | | | 91.7 | 1,372 | 261 (0.19) | 11.7 | 2.1 | |

The harpies and diamond elementals met are now within live's interval; the harpy's share of Logan's damage went from
under live's to over it (340 against 261 an hour), the whole on Logan inside live's interval (984-1,810). The living
earth (5.6 met against 11.4) is the level's next spawn gap.

## Inferno (2026-12-14)

User 2026-12-14: "have a subagent build the simulator and runner and omp skill for the newly revamped Inferno dungeon.
I made a few trips through it today." The seventh scenario, `harness/data/sim/inferno.json`, is built from those three
hand trips of Logan Wolf (captures `20261214_103906` 12:36-12:52, `20261214_162905` 16:29-17:03, `20261214_215529`
23:17-23:42; docs/NOTES.md "Inferno: three trips by hand" has the facts, and a section for each of his two deaths).
Captures of Inferno before that day are the old dungeon: never mixed in. Every number carries its evidence in the
scenario's notes. The runner has never run it live.

```mermaid
flowchart LR
  Home -- "tome row 'Inferno'" --> Out["outside (1997, 3230)"]
  Out -- "entrance row (1997-2000, 3218)" --> L1["level 1 (7598, 2219)<br/>golden gate (7596, 2169)"]
  L1 -- "gateway (7587-7589, 2100)" --> L2["level 2 (7920, 2370): the default hunt<br/>crimson gates (7858, 2234), (7753, 2139)"]
  L2 -- "(7993, 2193-2194), (7961, 2118)" --> L3["level 3 (8088, 2167)<br/>crimson gates (8209, 2232), (8203, 2112)"]
  L3 -- "(8133, 2044), (8231-8232, 2024), both ways" --> L4["level 4: not built"]
  L3 -- "(8244, 2151), both ways" --> Room["side room (a custodian): not built"]
  L1 -- golden gate --> Totem
  L2 -- "a crimson gate: the runner's leave" --> Totem
  L3 -- crimson gate --> Totem
  Totem -- recall --> Home
```

**What was built:**

- **Levels 1-3 by a map flood fill**, a box each: level 1 (the entrance's) x 7516-7669, y 2018-2219 (8,100 tiles),
  level 2 x 7752-8024, y 2034-2387 (27,485), level 3 x 8074-8285, y 2021-2302 (18,776). Level 2 is the scenario's
  default (`area`); `--level 1`, `--level 3`. Level 4 (x 8336-8586, y 2008-2323, 19,755 tiles) and the side room (x
  7706-7747, y 2304-2357) are in the dungeon's boxes (the recall rule, `dungeon_day`'s "other") and nothing else:
  Logan stood there 6 s and 17 s. The level numbers are ours [INFERENCE: the forum's note of the revamp, knowledge
  #16794].
- **The way in as the Ossuary's**: the tome's "Inferno" row lands outside every dungeon box, the first `--enter-via`
  is the entrance teleporter outside (1998, 3218). 19 teleporter tiles (`teleporters`, the same seeds in
  `harness/data/teleporters.json`), all ordinary ones firing on the step onto them, both ways where both were walked.
  Level 1's arrival tile (7598, 2219) is the way back out.
- **Gates:** level 1's golden one (51 steps from the arrival: the only place a recall is allowed), two crimson on
  level 2 (never opened [INFERENCE: Totem]), two on level 3 (both taken to Totem live), and a death gate on each of
  levels 2 and 3 (`death_gates`: both taken by Logan's ghost).
- **275 spawns** from first sightings over the three trips (level 1 38, level 2 141, level 3 96), one per cluster of
  a type's sightings within 5 tiles. Each type lives on one level.
- **`inferno_kb.json`**: `kb_scan.py --location Inferno --observed …` gives the wiki's 38 rows, which are the old
  dungeon's. By hand, each with a `capture.note` citing its numbers (the Ossuary's format):
  - **18 creatures the wiki lacks**: boiler, firebite spider, juvenile fireworm (level 2); ashen sister, balewing, burn
    victim, charred flesh, dread daemon, fire giant, fyrefiend, fyreworm, giant firebite spider, infernal hexgunner,
    infernal marauder, infernal pillager, pyre daemon, sulfuring, wrath daemon (level 3). Hits: the numbers one killed
    in view took, less one (the wiki's types took exactly their wiki hits + 1, 20 types). Gold worth: the step of the
    "Dousing the Inferno" quest counter at its kill (the wiki's value for every old type), else the corpses' gold.
    Speed: its steps in war. Melee, armor, resist and spell damage: a wiki row of the same hits [INFERENCE], except
    where the capture's numbers on the pets take over (`creature_spec`, n >= 3). The pillager is the marauder's row
    whole [INFERENCE: one seen dying, no number].
  - **8 rows changed**: searing bullvore (16,000 hits for 10,000; 2,080 gp), infernal knight (14,000 for 12,000),
    infernal sorcerer (12,000 for 10,000; 2,343 gp), and the gold worth of the infernal chosen, soldier, beastmaster,
    lava elemental and lesser molten daemon (the quest counter's steps).
  A kb_scan rerun drops the 18 and the 8.
- **`inferno_observed.json`** (`calibrate.py --scenario inferno`): 74 types (56 named ones of levels 1-3, level 4's
  four, the custodian, an "emberhoof mount", and bodies never named).
- **No `upscale`** (a normal week: no challenger or sanctuary line on five entries). **No `others`, no `reds`**: the
  dungeon was busy (13-21 players inside on each trip) but nothing of them is measured; `reds_note` has the alert
  lines.
- **Mechanics new to the engine:**
  - **`death_pool`** (sim/world.py `_death_pool`, `_pool_tick`): the lava elemental's death leaves 13-14 pool tiles
    within 3 of it for 30-31 s (blood art hue 2839 and a 0x3735 on each, as live); Logan on one takes a 6 after 0.2 s
    and 10-14 every 1.02 s (song-corrected in the data); the pets nothing. What killed Logan at 12:42:01.
  - **a brood's `total`**: the burn victim's "*fragments*", a charred flesh each time, five in its life.
  - **a `shock` without a hold**: the bonfire wisp's second number (Spellburn) with its spell.
- **Specials and overrides from the captures:** the raw fire's fire rain (`burst`: three landings 0.5 s apart from
  2.2 s after its animation 12, on who stands within 1 of its target, every 7.9 s); the charges of the bullvore,
  searing bullvore, embear and infernal knight; the bonfire wisp's spell (`ranged_observed`: every 1.65 s, on every
  one of us within 7, Logan 24-40 and a second 9-26, what killed him at 23:19:31); the ashen sister's spell (n=14);
  the fireworms' and the hexgunner's share of shots at Logan (1 of 23, 1 of 28, 2 of 22 against the engine's fifth);
  `melee_observed` for the sulfuring, fire giant, dread daemon, wrath daemon, fyreworm and hexgunner, whose observed
  "swings" sum two pets' numbers.
- **Not modelled** (the scenario's `specials.note`): the dread daemon's dread (the pets' damage cut), the balewing's
  armor pierce, the hexgunner's enchanted gun, the parries, the webs, the mages' fire field's ticks (1-7 a second),
  the boiler's cloud, the fire giant's and sulfuring's hit on both pets at once, level 4 and the side room.

**Tools changed with it:** `sim/dmg_scan.py` attributes a number on a pool tile to `pool` (the simulator's name), a
human-bodied creature of the scenario to its type instead of "red player" (the infernal mages, soldiers, hexgunners),
and another dungeon's ground art to "ground". `harness/dungeon_day.py` needs nothing: the three stretches read
`inferno` with seconds per level (level 1 191 / 68 / 131 s, level 2 516 / 1,072 / 170 s, level 3 250 / 859 / 1,180 s).
Their `unknown_types` and `unspawned_types` are the **melting pot** (level 4's arrival, 16:58) and the **custodian**
(the side room, 23:28): seen from the arrival tiles of parts that are not built, so no kb row and no spawn.

**The runner** got one rule from the first death: a lava pool is a field (`agent_link.LAVA_POOL`; docs/HUNT_LOOP.md
"A lava pool is a field"), walked through only when there is no way round. Level 2, 16 runs, the same seeds: the
pool's damage on Logan 183 an hour before, 32 after; all damage on him 1,117 and 665. The scenario's raw fire also
enters `tamer.TARGET_AREA` by the existing rule (keep 2 off each pet in its reach: test_sim `test_area_hitters`).

**The Charge** (2026-12-15, docs/NOTES.md "Inferno: the first live level 2 run (2026-12-15)"; docs/HUNT_LOOP.md "A
Charge"). The first live level 2 run took the firestorm's, bullvore's and hellhound's charges beside the pets (261 an
hour from the firestorm over the run). The scenario gained the firestorm's and hellhound's charge from that capture,
Logan's own numbers as `damage_player` (the bullvore's too), and `onto`: the jump lands on its target's tile (24 of 27
landings live; sim/world.py `_charge`, beside it before). The runner steps 2+ off every pet within 12 of a charger on
its `*charges*`, behind them from it (`TELEGRAPHED`, `Team.windup_step`). Level 2, `--runs 96 --seed 17 --jobs 8
--team "AlaFlambe, Bussin" --prior <live store> -- --vet-range 5`, the scenario's new data in both:

| | before (runner unchanged) | after |
|---|---|---|
| runs with a death | 0 | 1 (a bonfire wisp, seed 96) |
| pet deaths (runs) | 4 (4) | 3 (3) |
| kills a game hour | 184.8 | 185.2 |
| banked gp a game hour | 108,474 | 108,176 |
| damage on Logan a game hour (a level hour, sim/dmg_scan.py) | 656 (810) | 539 (662) |
| the charges on Logan a game hour | 164 | 45 |
| ...firestorm / bullvore / hellhound / infernal knight (in all) | 5,492 / 2,111 / 944 / 78 | 459 / 1,249 / 560 / 46 |
| wind-up steps | 0 | 591 |

The charges' damage comes from the World's new `player_damage_kind` count (`'<kind>: <attacker>'`, a row field of
sim/run.py). What is left is [INFERENCE: as a replay of 48 seeds showed before the data change] the pets on guard with
no target following him: 1 off him again at the landing.
- **Rejected: 2+ off every pet the whole time a charger is awake** (the run review's suggestion: no tile within 1 of a
  pet within 12 of a charger in war mode, in `area_zone`): 42 an hour from the charges against the cue step's 45, damage
  on Logan 545 against 539, banked 107,416 against 108,176, the same death. No gain over the step on the cue, a little
  gold lost: not added.
- **Before the data change** (the landing beside its target, no firestorm charge): the bullvore's charge alone, 3.6
  an hour standing; the step by the fewest steps alone 8.2 (Logan stepped sideways or toward the charger, the pets
  following, and it landed beside the pet on its side); behind the pets from it, 7.4.
- **The Mausoleum** (default scenario, 48 runs, `--seed 17`, its data unchanged: the landing beside its target): the
  nightstalker's and reanimated knight's charges on Logan 175 an hour before, 73 after (2,501 -> 1,044 and 1,437 ->
  568); damage on Logan 1,334 -> 1,190 an hour; runs with a death 4 -> 5 (calamity 3 -> 4, an elder vampire 1 -> 0, a
  bound soul 0 -> 1, none to a charge); no pet death either way; banked 157,721 -> 153,981 gp a game hour.

**The runner's lag on a cue** (2026-12-16; docs/NOTES.md "Inferno: the charge step comes after the landing"): live the
step on a '*charges*' went out 1.0-1.6 s after it, here 0.0-0.2 s. `--set "sim.link.EMOTE_LAG_S=(0.45,0.47,0.48,0.5,0.6,
0.62,0.64,0.66,0.72,0.82)"` (sim/link.py; off by default) holds each emote back one of those seconds from the runner,
its event time its own. With it, level 2 (96 runs, seed 17): the charges on Logan 90.4 an hour before the fix, 28.8
after (the table there). The burning ash tree stands on its tile (`still_observed`, sim/scenario.py `STILL_STEP_S`).

**Runs for a shift**: the pets he had (`--team "AlaFlambe, Bussin"`), `--prior` the live store, 30 game minutes from
home, `--runs 96 --seed 17 --jobs 8 -- --vet-range 5`, each level's command (docs/OVERSEER.md §5 "Another hunt level by
the user's word", "Inferno"), the shipped scenario and runner (2026-12-15):

| level | runs with a death | deaths a game hour | runs with a pet death | runs leaving a pet | kills an hour on it | damage on Logan an hour | banked gp a game hour | where the deaths were |
|---|---|---|---|---|---|---|---|---|
| 1 | 0 of 96 | 0 | 0 | 1 | 209 | 340 | 66,431 | - |
| 2 (the default) | 0 of 96 | 0 | 4 | 6 | 229 | 580 | 108,564 | - |
| 3 | **7 of 96** | 0.13 | **58** (186 pet deaths) | 0 | 301 | 745 | 149,471 | 4 on level 2's leg at (7968-7972, 2206-2214), all the bonfire wisp's (131-186 on Logan in 15 s, him 3-7 tiles from it while the pets fought it): the stretch of his own death at (7965, 2195); 3 on level 3 at (8233, 2212), (8237, 2216) and (8121, 2171) to a burn victim and its charred flesh (175-193 in 15 s) |

- **Level 3 runs by the user's word** (2026-12-15: "Yes level 3; pets dying is not a big deal, they ressurect quickly
  with vet supplies"; it was first written up as not runnable for its 58 runs with a pet death). Logan's 7 runs of 96
  with a death stand, not tuned, and a second seed block says the same (`--seed 3017`: 7 of 96, 54 with a pet death,
  167 pet deaths, 150,521 gp banked a game hour). **The walk in is what kills, not the level**: of the 14 dead runs
  10 died on level 2's leg (9 at the bonfire wisp by the south teleporter, (7968-7972, 2199-2214); 1 to a raw fire
  at (7966, 2258); 7 of them on the first walk in, before a kill on level 3, 3 on the second after taking loot
  home) and 4 on level 3 itself, each to a burn victim and its charred flesh ((8233, 2212), (8237, 2216), (8121,
  2171), (8125, 2152)). At the wisp every cast lands on Logan too once he is within 7 of it (a heal for a hurt pet
  takes him to 5): all its numbers on him there are `bystander_15s` ones, 131-186 in 15 s. Live the pets died 7
  times in 31 minutes on level 3 (13.5 an hour; the simulator 5.9).
- **The wisp's spell taken to pass walls** (2026-12-15, user: "let's assume for now that walls do not block it to be
  safe"; `ranged_observed."bonfire wisp".sight` false, assumed: docs/NIGHTLY_TODO.md "bonfire-wisp-sight"). The
  runner's cover no longer stops in a nook by the wisp. Level 3, five seed blocks (`--seed` 17, 3017, 5017, 7017,
  9017: 480 runs), before -> after:

  | | before | after |
  |---|---|---|
  | runs with a death | 29 | 27 |
  | ...at the wisp by the south teleporter | 19 | 5 |
  | ...to a raw fire on level 2's leg | 1 | 1 |
  | ...on level 3 itself | 9 | 21 |
  | pet deaths | 896 | 996 |
  | banked gp a game hour | 151,084 | 148,569 |

  The deaths at the wisp go, as the change means them to. Level 3's own deaths more than doubled with nothing on
  level 3 changed (no bonfire wisp there): a visit there costs Logan 198 -> 193 hits, 4.85 -> 4.86 potions, the pets
  the same damage a run (15,307 -> 15,175), arrival at 100 hits both. No cause found; [INFERENCE] chance (9 against
  21 of 480 is 1 in 35 by itself), so in sum the change is not shown to cut level 3's deaths. Level 2 (seeds 17,
  3017: 192 runs): 1 -> 2 runs with a death, the new one at a bonfire wisp at (7837, 2225), Logan 4-6 tiles from it,
  every number aimed at a pet.
- **Level 2 against the hand trips** (an hour on the level): kills 229 against 170 (his share beside other players),
  **damage on Logan 580 against 2,193**, heal potions 12 against 23, vet supplies 158 against 198. By attacker
  (sim/dmg_scan.py, live / simulated): infernal mage 424 / 51, raw fire 370 / under 24, bonfire wisp 321 / under 24, the
  boiler's cloud 196 / not modelled, lava elemental 154 / 72, pool 136 / 41. By hand Logan stood in the casters' reach
  and died twice in 26 minutes; the runner keeps 12 off a caster and out of the pools. How much of the gap is the
  runner's distance and how much the simulator's optimism needs its live runs [INFERENCE].
- **Level 1**: kills 209 against 138, damage on Logan 340 against 1,298 (330 s by hand, the archers' arrows).
- **Level 3**: kills 301 against 147, damage on Logan 745 against 649; by attacker the simulator's charred flesh and
  burn victims put 254 an hour on him against 56 live: the fragments take him for a target more than live did.
- **Pets left at the gate**: 6 level 2 runs and 1 level 1 run ("to the moongate: attacked 8 tiles from it; through it
  now", then "PETS LEFT BEHIND (gate)"): 4 of level 2's at the simulator's time-up leave (live runs have no
  `--timeout`), 2 mid-run on the loot-home leave, which then ended "not going back in: <pet> is not with us". The
  gate dash with a pet behind is Shadowspire's and Mount Petram's open issue, not fixed here.
- **What the data fixes moved** (the same 96 seeds each time):
  - level 2 before the runner's pool rule and the shooters' measured shares: 1 run with a death, damage on Logan 953
    an hour (the pool 231, the juvenile fireworm 182); after: 0 and 580 (41 and 55);
  - level 3 before the fireworms' and the hexgunner's measured share of shots at Logan and the per-victim swings: 20
    runs with a death (13 of them the fyreworm's 48-103 a shot on him, 1 the hexgunner's 84); after: 7.

- **The boiler's cast and pools, the burning ash tree's volley and fire** (2026-12-15 night; docs/NOTES.md "Inferno:
  the boiler's cast and the burning ash tree's volley (2026-12-15)"; `inferno.json` `specials`, calibration now also
  over the runner's capture 20261215_170803): the boiler a `burst` on its target and everyone within 2 of it 1.31 s
  after action 4, every 7.9 s, with a `pool` rider (3 boiling pools 0xCBC4 hue 1185 round where it lands, Logan 3-11
  every 1.07 s on one; `World._pool_drop`, the lava pool's ticks); the ash tree a `burst` round itself on each of us
  in its sight (`sight`) within 15, three 1.02 s apart from 1.5 s after action 23, every 8.8 s, with a hue-0 fire field
  under a victim (`pool` at the victim, 0.45); `ranged_observed."burning ash tree".none`: no shot of its own. The
  runner since: the volley's 15 its shot reach (`aggro.shot_reach`), fire fields in hue 0 and the boiling pools fire
  (`fire_tiles`), no front walk at a target-area hitter (`FRONT_AREA`), a number with no shot seen widening the one
  shooter's reach (`FAR_SHOT`). Before / after, the same scenario data, only the runner changed (`--runs 96 --seed 17
  --jobs 8 --team "AlaFlambe, Bussin" --prior <store> -- --vet-range 5`):

  | | level 2 before | level 2 after | level 3 before | level 3 after |
  |---|---|---|---|---|
  | runs with a death (deaths) | 2 (2) | 1 (1) | 6 (6) | 4 (4) |
  | pet deaths | 14 | 9 | 189 | 187 |
  | kills a game hour | 183.1 | 184.3 | 175.5 | 174.4 |
  | gold looted a game hour | 108,595 | 110,527 | 154,864 | 156,151 |
  | damage on Logan a game hour | 686 | 712 | 527 | 551 |
  | ...the boiler's (its cast / its pools) | 102 (71 / 22) | 118 (99 / 9) | 0 | 0 |
  | ...the ash tree's (its volley / its fire) | 82 (57 / 25) | 65 (60 / 5) | 0 | 0 |

  (`sim/dmg_scan.py --sim`, an hour on the level: on Logan 843 -> 876, the boiler 125 -> 146, the ash tree 101 -> 80.)
  The fire rule works (pools 22 -> 9, the tree's fire 25 -> 5). The volley's reach did not move its own damage: with
  the pets fighting the tree 2-8 off it no tile within --vet-range - 1 of them is out of its sight or past 15, and the
  cover holds by the pets. The boiler's cast went up, not down, with the front rule: the patrol sends the pets ahead,
  but at its wake the pets on guard come back to Logan and fight from beside him; with `FRONT_AREA` off (the rest on)
  the boiler 106 (cast 84), runs with a death 3, pet deaths 19, damage on Logan 668. Within a batch's spread either way
  [INFERENCE]; what would cut the cast is Logan 3+ off the pets at its first landing, which pets on guard beside him
  don't allow. `FAR_SHOT` is general: the Mausoleum's default, 48 runs (`--runs 48 --seed 17`), before -> after: runs
  with a death 5 -> 5, pet deaths 0 -> 0, kills 160.6 -> 160.5 an hour, gold 155,526 -> 155,812, damage on Logan 1,190
  -> 1,202 an hour.

- **The pets sent at the boiler, Logan off them; its cast's cue** (2026-12-16; run reviews hunt-20261215-204214-a552
  finding 2, hunt-20261215-235554-940b findings 1-2; docs/HUNT_LOOP.md "The pets sent at a target-area hitter"). Traced
  first (8 seeds of block 17 worst for the boiler, `--trace`): 35 of its 137 casts landed on Logan, 4 of them centred on
  him, 17 with both pets on guard 1 off him and out of war mode, the boiler 3-12 off coming on, right after a stand-off
  walk 3 off them that they had followed (a guarding pet waits for a melee monster to close within `GUARD_ENGAGE_R`).
  The runner since: `AREA_KILL` ('All Kill' at an awake melee target-area hitter whose keep is past `STEP_IN_AREA_MAX`
  while pets on guard by us are out of the fight, no other monster awake in view, its answer read later) and
  `TARGET_ACTION` (the boiler's action 4 a 1.6 s zone round the pets, `"action_step": true` on its cast). Before / after,
  the same scenario data, only the runner changed (`--runs 96 --jobs 8 --team "AlaFlambe, Bussin" --prior <store> --
  --vet-range 5`; "before" is the code as of 5340732 for blocks 17 and 3017, `--set tamer.AREA_KILL=False --set
  tamer.TARGET_ACTION=False` for the other three):

  | block (seed) | runs with a death | pet deaths | kills / h | gold / h | on Logan / h | the boiler's cast on Logan / h | 'All Kill's |
  |---|---|---|---|---|---|---|---|
  | 17 before / after | 1 / 0 | 9 / 11 | 184.3 / 185.2 | 110,527 / 111,284 | 712 / 631 | 99 / 43 | 0 / 143 |
  | 3017 before / after | 0 / 0 | 17 / 8 | 186.0 / 186.3 | 110,533 / 110,449 | 686 / 637 | 89 / 32 | 0 / 139 |
  | 6017 before / after | 1 / 3 | 16 / 19 | 183.9 / 185.5 | 110,591 / 110,774 | 695 / 711 | 111 / 51 | 0 / 144 |
  | 9017 before / after | 2 / 1 | 6 / 14 | 187.0 / 186.1 | 110,220 / 109,282 | 685 / 593 | 111 / 39 | 0 / 172 |
  | 12017 before / after | 0 / 1 | 19 / 21 | 183.7 / 183.9 | 110,774 / 110,762 | 669 / 674 | 96 / 46 | 0 / 145 |
  | all five | 4 / 5 | 67 / 73 | 185.0 / 185.4 | 110,530 / 110,514 | 689 / 649 | 101 / 42 | 0 / 743 |

  (`sim/dmg_scan.py --sim`, an hour on the level, blocks 17 and 3017: on Logan 876 -> 774 and 846 -> 787, the boiler
  146 -> 65 and 126 -> 53.) The cast on Logan -58 %, damage on him -6 %; runs with a death and pet deaths within a
  block's spread (a block's pet deaths run 6-21). The deaths after: two to a bonfire wisp, one to a fireworm and a
  purger (seed 9035, dead the same way before), two by the west moongate (7849-7876, 2253-2260) with a boiler among
  the monsters: seed 6027 22 min after the rule's last 'All Kill', seed 6023 10 s after one at a boiler beside an
  infernal giant the crawl had passed over, which woke and took Logan (134 in 15 s). Kept: on the assignment's two
  blocks (17, 3017) runs with a death 1 -> 0 and pet deaths 26 -> 19; on all five 4 -> 5 and 67 -> 73, within the
  spread. The arms tried on the way, all five blocks or three:
  - 'All Kill' with its 0.6 s wait for a "cannot be seen" (blocks 17, 3017): the cast 99 -> 57 and 89 -> 57; the first
    cast after the wake still caught him beside the pets (the kill's cursor and wait ~1.1 s, the cast 1.3-2.8 s after
    the wake): sent with no wait since.
  - The rule at every `TARGET_AREA` type (casters and shooters too): Tidal Tomb level 2 (`--level 2 --runs 96 --seed
    17`) runs with a death 0 -> 4 (scourgeon, ocean bedrock, razorfin, pincer crab on Logan; 329 'All Kill's at zoas,
    mariners and soulcatchers, which guarding pets take on at once anyway): melee hitters only since. With the
    anubite's keep of 2 in it, Ossuary level 3 (`--level 3 --runs 96 --seed 17 --team phoenix_incubus`) runs with a
    death 6 -> 9 for 49 'All Kill's: keep 3+ only since (the boiler, the fungaloid, the white wyrmling).
  - With another monster awake in view (no `awake_other` check), all five blocks: runs with a death 9, pet deaths 56,
    the cast 40, on Logan 648.
  - The cue alone (`--set tamer.AREA_KILL=False`, blocks 17, 3017, 6017): the cast 97, 102, 106 (no change: the pets on
    guard follow the step), runs with a death 2, 0, 1.
  Elsewhere as shipped: Ossuary, Tidal Tomb and the Mausoleum have no type the rule takes (the same runs by
  construction; the Mausoleum's default 48, `--runs 48 --seed 17`, ran identical either way: runs with a death 12,
  pet deaths 3, kills 153.7 an hour; Ossuary level 3's first 8 runs identical to before); Cavernam (the white wyrmling;
  `--runs 48 --seed 17 -- --vet-range 5`): 19 'All Kill's, runs with a death 8 -> 9, pet deaths 0 -> 0, kills 94.3 ->
  94.8 an hour, damage on Logan 1,333 -> 1,410 an hour, none of it the wyrmling's either way (a block's spread). The corpse
  walk beside an awake boiler (finding 2 of hunt-20261215-235554-940b, a run from before 5340732) already keeps its
  zone round the pets (`loot_tile` reads `area_zone`, the boiler in `TARGET_AREA` since 5340732): test_sim
  `test_inferno_boiler_loot`. Tests: `test_inferno_boiler_keep_off` (the 'All Kill' and the cue, each off and on).

**Limits and open gaps:**

- Three hand trips, 63 minutes inside: every spawn is one to three sightings, most specials a handful of numbers.
  Level 3's 15 new creatures have by-hand rows whose melee on Logan, armor and resists are [INFERENCE].
- Other players hunted beside Logan all day; the simulator has none here, so its kills an hour are a lone hunter's
  against his share, and its monsters are all there for the runner.
- The return teleporters from level 2 and level 3 (their arrival tiles, by the two-way ones' pattern) and the second
  exit tile beside (7598, 2219) are [INFERENCE] and not in the data; a live run that steps onto one learns it.
- The level 2 crimson gates were never opened (Totem [INFERENCE]); a level 2 run's first leave is the first use.
- The dread and the pierce are not modelled (the boiler's cast and pools and the ash tree's fire since 2026-12-15 night); the Song of Discordance at the
  second death is [INFERENCE].
- The bonfire wisp's spell through a wall: the simulator lands it on everyone within 7 sight or not, and since
  2026-12-15 the runner assumes the same (the user's word). No capture has a cast with one of us out of the wisp's
  sight (19 casts, all in sight: docs/NOTES.md "Inferno: dead to a bonfire wisp"); the nightly review looks for one
  (docs/NIGHTLY_TODO.md "bonfire-wisp-sight", `sim/sight_scan.py`). With one wisp the cover is still held by the
  pets, so Logan can stand inside its 7 with them (level 2's death above).
- `harness/data/moongates.json` (sim/gate_scan.py) was not rescanned: the scenario's `gates` and `death_gates` carry
  Inferno's seven. A full rescan would also pick up the old dungeon's gates from captures before 2026-12-14 inside the
  new boxes: check them against these seven first.
- Level 4, the side room and whatever lies past them: a hand visit first.

### Inferno: the yellow-bar pack animals by level 1's gateway (nightly 2026-12-16)

Live 2026-12-16 00:58-02:42 a blessed pack llama and two frozen oxen stood by level 1's gateway (7588, 2100). The
runner held, fronted, stepped in, ducked and targeted round them for minutes; docs/NOTES.md "Inferno: the yellow-bar
pack animals by level 1's gateway" has the evidence.

- **Data.** `inferno_kb.json` has hand-made rows for "questionably trained explosive pack llama" (body 0x124) and
  "highly trained demolition ox" (0xE3), with the evidence in the `capture` note. Each carries the live `flags` (the
  0x77 flags: the llama 8, the yellow bar; the oxen 9, the yellow bar and frozen) and `passive: true` (never takes a
  target). `inferno.json` puts their three spawns where they stood live: the llama at (7586, 2114), the oxen at
  (7588, 2110) and (7587, 2110), all with `spread` 0.
- **Engine** (`scenario.creature_spec` passes `flags` and `passive` through; `World`):
  - A monster's 0x20/0x78 flags carry its kb `flags` (`_flags`).
  - A passive one never takes a target (`_think`), so it never wakes or acts; a frozen one (0x01) never wanders, so
    the llama wanders within 2 of its spawn and the oxen stand; no hit lands on a blessed one (0x08, `hurt`).
  - Pets on patrol and other players never pick a passive one, and the unseen hunters never kill it.
  - A pet ordered onto it stands by it with no fight, as live.
- **Test.** `test_sim` `test_inferno_gateway_blockers` walks in from (7578, 2123) past the three (and an idle infernal
  soldier) to the gateway, fought as live: under a minute, the runner log never naming them, them unharmed and never
  in war mode; then a wall of them across the corridor, through with a shove. Before `threats.FLAG_YELLOW_BAR` the
  pass took 110 s here and 83.6 s from (7580, 2132) with 14 lines on them (seeds 1-4 alike); after, 26 s and 7.9 s
  and none.
- **Before/after** (`--set threats.FLAG_YELLOW_BAR=0` for the runner before; the same creatures placed in both; the
  llama held still in these batches, before it wandered in the engine):
  - Level 1, `--level 1 --runs 24 --seed 17 --prior <main store> --team "AlaFlambe, Bussin" -- --heal-in-place
    --vet-range 5`:
    - kills 172.2 -> 207.5 an hour;
    - gold 55,520 -> 65,641 an hour;
    - damage on Logan 430 -> 544 an hour (2.5 -> 2.6 a kill);
    - no deaths or pet deaths either way;
    - runner log lines naming them 1,992 -> 0, step-ins on them 420 -> 0.
  - The default level 2 hunt, `--runs 12 --seed 17 --minutes 12`:
    - level 1's crossing (from the entrance teleporter's arrival to the gateway's, a fought leg) took a median 388 s
      (353-416) before and 279 s (244-322) after;
    - runner log lines naming them 241 -> 0;
    - kills an hour of the run's game time 180.7 -> 195.7, gold 98,526 -> 109,644;
    - kills an hour on level 2 itself 298 -> 284 (short runs: noise);
    - no deaths either way, a pet death in 1 run of 12 both times.

### Inferno: level 2 parity on Logan (2026-12-16)

The nightly of 2026-12-16 left "Inferno L2 sim at half live on Logan (boiler 479 vs 148, ash tree 253 vs 78, giant 144
vs 42/h)". Live: the runner's five level 2 runs in capture `20261215_170803` (`sim/dmg_scan.py --scenario inferno
--tags 20261215_170803 --window <each task's start/end>`), 4.81 h on the level; **after the fixes** (5340732 onward:
hunt-20261216-014104-377b and -050641-e6a7, the runs that started after 12-16 00:26) 1.01 h of it. Simulated: `--runs
96 --seed 17 --jobs 4 --team "AlaFlambe, Bussin" --prior <live store> -- --vet-range 5`. Every attacker off by more
than its interval was replayed per animation, number and position (docs/NOTES.md "Inferno: level 2 on Logan, live
against the simulator by attacker (2026-12-16)"); the fixes are scenario data, no simulator or runner code:

- **The boiler** (432 live against 53): the pre-fix runner. Its cast landed on Logan in 53 of 121 casts before
  e713063, 1 of 30 after; live after the fixes 41 an hour (one number), the simulator 70. Nothing changed.
- **The infernal giant** (147 against 51): its cast lands on its target and on each of us within 1 of it (Logan 37 of
  40 casts within 1, 2 of 193 at 2+), one every 2.05 s, where the simulator had one target, Logan at the engine's fifth
  of the shots, every 3.0 s. `ranged_observed."infernal giant"` (`area_r` 1, `at_player_p` 0.01, Logan's own numbers,
  action 6 and 0.6 s, `range` 10), `melee_observed` `swing_s` 2.05; a second spawn at (7927, 2222) (13 serials).
- **The burning ash tree** (248 against 88): three of its seven spots were no spawn here, 623 of the trees' 950 live
  on Logan; and the spawned tree stood up to 5 off its tile (the default spread), out of sight of where Logan stands
  (45 of 79 volleys with him within 15 had no sight of him). Three spawns, `spread` 1 on all seven.
- **The searing earth** (96 against 5, the live 96 with its cast read as a special): a cast once a fight on its target
  and each of us within 1 (Logan 15 of 15 within 1, 0 of 8 at 2+), which the simulator didn't have: a `specials` burst
  (action 5, 0.49 s, `reach` 12, `radius` 1, every 16.6 s) and its melee alone in `melee_observed` (15-25; the
  observed swing summed two pets' cast numbers).
- **The flame purger** (0 against 68): no number on Logan in 4.8 h with 31 killed: `at_player_p` 0.
- **The infernal mage** (138 against 45): a number every 3.4 s, not the engine's 6.0 (`every_s`).
- **The firestorm** (160 against 46) and the other types met less often than live (sim/parity.py "monsters met"):
  28 spawns at clusters of 3+ serials first seen within 5 tiles with no spawn of the type within 5 (firestorm 4, fire
  crawler 3, raw fire 3, flame purger 2, lesser molten daemon 3, molten hellion 8, bonfire wisp, bullvore, hellhound,
  infernal beastmaster 1 each, the giant's above). `calibrate.py --scenario inferno` rerun over the same tags (capture
  20261215_170803 now to its end, 12-16 07:04: the 05:06-05:52 run added; no other Inferno capture since).

Damage on Logan an hour on the level, by attacker (live with its 95 % interval; "data" the giant, tree spread,
searing earth, purger and mage changes; "spawns" those and the spawns and calibration; both with the runner's
`TARGET_AREA`, `TARGET_AREA_FAR` and `AT_PETS` held at their values before, `--set`, the runner as it ran live; the
last column the runner reading the new data, below):

| attacker | live, 4.81 h | live after the fixes, 1.01 h | sim before | data | spawns | spawns, the runner reading them |
|---|---|---|---|---|---|---|
| boiler | 432 (341-540) | 41 (1-226) | 53 | 79 | 70 | 71 |
| burning ash tree | 248 (207-294) | 176 (104-279) | 88 | 92 | 181 | 167 |
| infernal giant | 147 (106-199) | 170 (82-313) | 51 | 67 | 86 | 10 |
| firestorm | 160 (116-215) | 159 (73-303) | 46 | 38 | 116 | 121 |
| infernal mage | 138 (92-200) | 139 (56-286) | 45 | 89 | 71 | 73 |
| searing earth | 96 (55-156) | 74 (15-217) | 5 | 206 | 158 | 150 |
| lesser molten daemon | 69 (37-119) | 106 (34-247) | 12 | 9 | 5 | 2 |
| infernal gargoyle | 89 (57-134) | 24 (1-132) | 83 | 75 | 85 | 84 |
| lava elemental | 68 (38-112) | 106 (34-247) | 68 | 72 | 69 | 71 |
| bonfire wisp | 73 (40-123) | 52 (6-190) | 30 | 35 | 52 | 39 |
| raw fire | 69 (38-115) | 0 (0-73) | 17 | 18 | 24 | 24 |
| bullvore | 50 (22-98) | 56 (7-204) | 39 | 30 | 11 | 11 |
| juvenile fireworm | 27 (10-59) | 0 (0-73) | 42 | 61 | 60 | 63 |
| flame purger | 0 (0-15) | 0 (0-73) | 68 | 28 | 29 | 36 |
| pool | 7 (2-17) | 0 (0-73) | 38 | 55 | 57 | 29 |
| all (dmg_scan) | 1,804 | 1,169 | 740 | 1,005 | 1,119 | 1,001 |

sim/parity.py (the live window 2026-12-16 01:40-06:00, 1.12 h; in brackets 12-15 20:40 on, 5.20 h), before ->
after ("spawns"): damage on us 740 -> 1,119 an hour against 1,056 (945-1,251) [1,668]; hits lost 716 -> 1,070
against 972 [1,558]; potions 15.1 -> 22.5 against 21.5 [37.7]; kills 142.7 -> 148.6 against 119.8 [122.8];
Bussin's damage 2,476 -> 4,008 against 2,907 (2,548-3,553) (the giant's and the searing earth's casts on him beside
AlaFlambe; now over); met an hour, firestorm 8.1 -> 21.2 against 15.2 [17.9], infernal giant 3.3 -> 5.6 against 7.2
[7.5], burning ash tree 4.7 -> 6.2 against 5.4, bonfire wisp 3.3 -> 5.4 against 7.2, raw fire 8.6 -> 13.5 against
10.7, fire crawler 7.9 -> 18.5 against 15.2, flame purger 8.4 -> 13.5 against 9.8. Every attacker but the lesser
molten daemon within live's interval after the fixes; over all five runs the boiler (the pre-fix runner), the mage,
the giant and the tree still under, the searing earth just over (158 against 55-156: 7.6 kills an hour against 5.2
live, 21 a kill against 18).

Whole batches (96 runs each; seed 17, and 3017 for the last two):

| | before | data | spawns | spawns, runner reading them | spawns, seed 3017 | ...runner reading them |
|---|---|---|---|---|---|---|
| runs with a death | 0 | 0 | 2 (bonfire wisp, both) | 0 | 2 (bonfire wisp) | 2 (bonfire wisp) |
| pet deaths | 28 | 19 | 19 | 24 | 14 | 11 |
| kills a game hour | 184.5 | 184.3 | 189.0 | 188.9 | 189.4 | 189.6 |
| banked gp a game hour | 109,225 | 110,175 | 113,513 | 115,781 | 114,205 | 114,224 |
| on Logan an hour on the level | 740 | 1,005 | 1,119 | 1,001 | 1,062 | 1,025 |
| ...the infernal giant | 51 | 67 | 86 | 10 | 65 | 12 |

**The runner reading the new data.** The runner builds its rules from the scenarios' data (`tamer._target_area`,
`_at_pets`): the giant's `area_r` puts it in `TARGET_AREA` (keep 2 off each pet within 10 of an awake one), the
searing earth's burst in `TARGET_AREA_FAR` alone (the dip's zone: once in 16.6 s, rarer than `TARGET_AREA_EVERY_S`), the giant
and the purger in `AT_PETS`. Over both blocks: runs with a death 4 -> 2, pet deaths 33 -> 35 (a block's pet deaths
ran 6-21 before), the giant on Logan 76 -> 11 an hour, gold the same. Kept: existing rules on measured data (a batch
holds them off with `--set tamer.TARGET_AREA=...`, `TARGET_AREA_FAR`, `AT_PETS` at their old values).

**Left:**
- **The lesser molten daemon, molten hellion, beastmaster, hellhound, bullvore**: the simulated crawl spends 1-3 % of
  its time in zone 8 against live 21 % after the fixes (10 % over all five runs) [INFERENCE: their north-west spawns
  are there]; three more daemon spawns didn't move it (kills 1.0 -> 0.5 an hour, live 3.7). The crawl's zone choice is
  the runner's; not touched here.
- **The flame purger** still 29 an hour: in the simulator its target is Logan himself in 7 % of its casts (traced, 8 of
  117 before; the engine's wake target), live none of its numbers on him.
- **The searing earth and the mage** are fought more often than live (other players took some live; the simulator has
  none here), which the per-kill numbers match.
- **sim/dmg_scan.py's special rule** now files 5 numbers on a lava pool tile at a searing earth's cast as its (pool
  37 -> 7 live): read the pool and the searing earth together.
- The "Runs for a shift" table above is the scenario before this.

Test: `test_sim` `test_inferno_area_casts` (the giant's cast on its target and each of us within 1, none 2 off; the
searing earth's the same; the purger's never on Logan): fails before the data, passes after.

### Inferno and the Ossuary: three review-finding rules on the batches (2026-12-16)

Run reviews hunt-20261216-014104-377b, hunt-20261215-201614-e095 and hunt-20261216-050641-e6a7 (docs/NOTES.md "Review
findings left by the nightly (2026-12-16)"). `--runs 96 --seed 17 --jobs 4 --team "AlaFlambe, Bussin" --prior` the live
store `-- --vet-range 5`, each change alone against all off (`--set`), the scenario before the parity work above; runs
with a death / pet deaths / on Logan an hour / banked an hour on the level:

| change | Inferno level 2 | Ossuary level 3 | kept |
|---|---|---|---|
| all off | 0 / 28 / 740 / 134.1k | 6 / 38 / 1,611 / 173.9k | |
| `loop_hunt.LOOT_AWAKE_STOP` (the loot stops when its tile stops being clear) | 0 / 25 / 826 / 135.0k | 10 / 30 / 1,582 / 169.2k | off: deaths 6 -> 10 |
| `tamer.BARD_STEP_UNSHOT` (no bard step into an awake shooter's shot) | 2 / 20 / 798 / 133.3k | 3 / 32 / 1,555 / 173.9k | off: Inferno deaths 0 -> 2, and it ends the user's peek |
| `tamer.TO_PET_CASTER_AT` 0.75 (was 0.8) | 0 / 21 / 750 / 133.9k | - | on |

The Ossuary batches' `error` rows (10, 13, 4) are deaths and a walk-in Abort with the pets 9 tiles behind on level 1's
first leg ("the pets aren't within 3 tiles of us after 20 s", seeds 22, 27, 30, 32, 35, 73, seed 73 in every batch), no
runner exception and the same with all off.

## Heal potions on the move (2026-12-14)

User 2026-12-14: "'Potion stop'? You don't have to stop to drink potions." Every walk's guard drinks between steps
without stopping the walk (`HuntLoop.drink_on_the_move`; docs/HUNT_LOOP.md "Heal potions on the move"; the live
evidence docs/NOTES.md "Heal potions on the move"). The simulator needs nothing new: `SimLink` answers a double-click at
its send and `World._walk` never looks at item use (live: no move refused round a potion). Before = main a8a78a9 (the
dash's potion stop held beside a melee monster, `DASH_POTION_R`), a `--harness` / `run.py` snapshot of it with this
simulator.

- **The replays** (after = the branch as committed):

  | replay | before | after |
  |---|---|---|
  | `fight2133.py` 200 seeds: deaths / runs under 50 / lowest median (min) | 0 / 2 / 70 (46) | 0 / 0 / 72 (52) |
  | ... damage on Logan mean / the idols' volleys / its shards | 39 / 3,848 / 27 | 36 / 3,259 / 0 |
  | ... seconds beside the elemental (mean) / to the teleport (median) | 0.6 / 7.2 | 0.6 / 7.0 |
  | `fight1627.py` 48 seeds (the Tidal Tomb dash): deaths / through / lowest median / under 50 | 12 / 36 / 26 / 30 | 9 / 38 / 42 / 28 |
  | `fight1619.py` 48 seeds: deaths / through / lowest median / under 50 / damage | 0 / 5 / 59 / 13 / 4,517 | 0 / 8 / 63 / 9 / 4,417 |
  | `fight2233.py` 48 seeds (the flight from reds): deaths / lowest median / damage / walk s median | 2 / 71 / 1,907 / 24.2 | 1 / 77 / 1,589 / 24.1 |
  | `fight1853.py` level2, 24 seeds (the walk in from a red; a first version of the branch) | 0 deaths, home 24 | 0 deaths, home 24 |

  **The dash's hold (`DASH_POTION_R`) with the potion on the move**, the branch with and without it (a first version,
  the vet supplies not yet waiting for the potion): `fight2133.py` 200 seeds 0 / 0 deaths, under 50 0 / 0, damage
  7,132 / 7,114, the only differences 3 seeds whose lowest the hold made lower (57 / 70, 55 / 69, 56 / 69);
  `fight1627.py` and `fight1619.py` byte-identical. Removed.
- **Batches** (`run.py --runs 32 --team "AlaFlambe, Bussin" --prior` the main store `--compare -- --vet-range 5
  --crawl-learn-s 180`; cut short by the user): the seed-1 blocks ran a first version of the branch, in which the walk
  out's vet supplies and the fight's could go out between the potion's decision and its click (its 500119: "clicking it
  again" 9 -> 39 lines in the Mausoleum block); the committed version holds every other item use while a potion is on
  its way (`Team.vet`, `cure`). Totals per block:

  | block | deaths (runs) | pet deaths | damage on Logan | banked | kills | potions |
  |---|---|---|---|---|---|---|
  | Petram 3 Challenger, seed 1 (first version) | 2 -> 2 | 0 -> 0 | 21,807 -> 18,944 | 2,341,362 -> 2,463,668 | 1,390 -> 1,453 | 567 -> 532 |
  | Petram 3 Challenger, seed 101 (first version) | 2 -> 1 | 1 -> 1 | 16,234 -> 17,492 | 2,482,831 -> 2,462,947 | 1,455 -> 1,440 | 464 -> 494 |
  | Tidal Tomb 3, seed 1 (first version) | 10 -> 8 | 14 -> 26 | 5,885 -> 7,841 | 1,927,911 -> 2,154,496 | 2,062 -> 2,077 | 496 -> 519 |
  | Ossuary 2, seed 1 (first version) | 0 -> 2 | 0 -> 0 | 6,221 -> 6,808 | 1,235,263 -> 1,367,916 | 3,039 -> 3,099 | 127 -> 149 |
  | Mausoleum, seed 1 (first version) | 5 -> 10 | 0 -> 0 | 16,963 -> 13,833 | 2,068,457 -> 1,799,652 | 2,256 -> 1,930 | 524 -> 461 |
  | Mausoleum, seed 201 (committed) | 9 -> 7 | 0 -> 0 | 16,882 -> 17,291 | 1,923,205 -> 1,989,585 | 2,133 -> 2,176 | 530 -> 531 |

  Not run (cut short): the committed version's Petram, Tidal Tomb and Ossuary blocks; Mausoleum seed 101 after (before:
  5 deaths, 16,601 damage, 2,181,279 banked, 2,357 kills). The Mausoleum seed-1 deaths: 6 of the 10 within the run's
  first 3 kills (before 3 of 5); the four read (runs 7, 17, 24, 25) at Maus 2's three calamities on the walk in, the
  potion as before's at the same hits, the courses parting from its timing (the calamities' shots) [INFERENCE: noise,
  not the change; seed 201's block with the committed version 9 -> 7]. The two Ossuary deaths: a walk out after
  "time is up" through a lich magus and a pyromancer, held twice; and a stand waiting on the pets after 'All Follow Me'
  under skeletal archers (no walk, no potion due by the on-the-move rule there, as before).

## Player armor (2026-10-24)

User 2026-10-24: the simulator ignores Logan's armor; his suit changed between captures and the aspect tier changes its
value ("full verite plate with tier 14 Command aspect, Logan has 133 AR").

**The rule (wiki rows in the memory store).** Armor & Weapons > Armor Values (#11677): the suit's *total* AR counts,
and a physical hit loses a uniform random fraction between AR × 0.333 % and AR × 0.666 % (mean AR/200). Physical =
melee from monsters and players, also breath and some boss effects. Bleed or disease derived from a hit takes no
reduction (Damage Resolution, #11670). Bonuses add on the suit base: platemail 50, bone 35, leather 25 (#11692);
exceptional +40 % (#11677, #13811); ingot verite +35 %, agapite +30 % (#13811); aspect armor 20 % + 5 % per tier
(Command #13891; the same line on the Harvest gump, `testdata/aspect_gumps.json`); broken armor −50 % (#11682).

- Check: 50 × (1 + 0.40 + 0.35 + 0.20 + 0.05 × 14) = 132.5 → 133 (T14); T13 → 130; aspect off → 87.5 → 88.
  All three are the values the server sent.
- 148 = 133 + 15: the Armor Rating Increase buff's value is 15.0 (docs/WORLDMODEL.md). The buff's source is
  unknown [INFERENCE].

**The captures carry the AR.** S2C 0x11 `physical_resist` is the status AR (parsers `_p_character_status`; the
runtime keeps it in `state.self.stats["physical_resist"]`). Logan's own values, all captures since 2026-10-10:

| Period | AR | Suit worn |
|---|---|---|
| to 2026-10-17 15:54 | 86 | exceptional verehide bone (5 pieces), exceptional kasa, Command aspect |
| 2026-10-17 ~16:00-21:00 | 118 | exceptional agapite plate, kasa, Command |
| 2026-10-17 21:05 to 2026-10-21 08:51 | 130 | exceptional verite plate, Command T13 |
| from 2026-10-21 08:51 | 133 (148 with the buff) | exceptional verite plate, Command T14 |
| from 2026-12-19 (the user: "Logan has T15 Command aspect") | 135 | exceptional verite plate, Command T15 |

The scenarios' suit is tier 15 since 2026-12-19 (`mausoleum.json` `player.armor.suit.aspect_tier`, which every scenario
inherits): AR 50 x 2.70 = 135. The pets get +27.5 % follower damage and resistance and +13.75 % attack speed from the
aspect. `pets_tier` stays 14, the tier the monsters' numbers were measured at. So do the anchors' tiers (`anchors.damage.tier`,
`anchors.speed_tier`: `k_speed` is the live period over the formula at tier 14).

- 88 shows after deaths: re-dressed gear has lost its aspect (hue 2207 instead of 1782) until it is activated again.
- 0 = ghost. Lower values are re-dressing piece by piece.
- The ruby smallshell's Pierce Claw ("temporarily reduces your armor", 20261024_102346) never shows in the status:
  no AR other than 133/148/88/0 in that capture.

**Before this change.** `World._taken_x` gave Logan a constant 1.2 of the gravebug-referenced melee number
(`melee_to_player_x`). That 1.2 came from the 41 parity visits, a blend of AR 86 and 130, and Tidal Tomb inherited it
though its capture is all 133.

**Validation** (`sim/armor_scan.py`, every Logan capture since 2026-10-12, both regions).

What it keeps:
- each '-N' on him with exactly one war-mode monster within a tile, with his AR at that instant;
- bleed, poison and disease ticks are dropped;
- every number is corrected for the Song of Discordance and a Discordance on the attacker.

On the types whose numbers on him are plain melee (no area or spell hits; 164 hits), measured against the wiki melee:

| AR | n | live p10 / median / p90 | modelled (k 1.27) |
|---|---|---|---|
| 86 | 34 | 0.47 / 0.69 / 0.92 | 0.55 / 0.71 / 0.91 |
| 130-148 | 122 | 0.24 / 0.45 / 0.62 | 0.20 / 0.42 / 0.67 |

- The rule holds. From AR 86 to 130-148 the live median fell to 0.67x (bootstrap 95 % 0.56-0.75). The rule says
  0.59, and the spread matches the uniform reduction.
- Live is 1.27x the wiki melee x (1 − AR/200) (95 % 1.15-1.37). That is `player_melee_k` [INFERENCE: the creatures'
  tactics/strength bonus].
- These types' numbers on Logan stayed flat across AR, so they keep their measured numbers with no armor:
  - the corpsebride's (its wail): 26 at AR 86, 25 at 130-148;
  - the vampire countess's (spells, drain): 30 at both;
  - the calamity's: 28 at both, n=3/6, so ranged attacks stay unarmored too.
- Two types mix a special with melee and have too few hits to split: the apparition's (56 vs 45) and the
  nightstalker's (50 vs 39).

**The model.**
- **Logan's AR.** `player.armor` in `mausoleum.json`, inherited by Tidal Tomb:
  - the suit (`platemail`, `exceptional`, `verite`, `command`, tier 14) gives AR 133 (`sim/armor.suit_ar`);
  - an explicit `ar` wins over the suit (`run.py --armor N`);
  - `run.py --aspect-tier T` changes the tier, which moves both the AR and the pets' follower damage, speed and
    resistance; `--aspect-tier off`: no aspect active (after a death until it's activated again, or out of arcane
    essence: live 2026-10-25 21:16-23:17), the suit's AR without its bonus and no Command bonus on the pets.
  - `World.player.ar` holds the value; run summaries carry `player_ar`, and the aggregate adds `player_ar` and
    `player_damage_per_h`.
- **A monster's melee on Logan** (`World._melee_on`): its `melee_player` (the wiki melee x `player_melee_k`, uniform)
  x (1 − U(AR/300, AR/150)), capped at all of it.
  - Transfixed copies have their own `melee_player` [44, 64]: Logan's 32 hits from copies, corrected and divided
    by (1 − AR/200).
  - Pets keep the reference pet's `melee` ("Pets, teams and perks").
- **Unchanged:**
  - spells (`damage_to_player_x` 1.6);
  - feed ticks (`feed_to_player_x` 1.2, the old multiplier);
  - the specials' measured `damage_player`;
  - bleed, poison, disease, oxygen;
  - reds' hits, which are numbers measured live at AR 130/133.
- **Pets and the tier.** Since 2026-10-25 the Command tier sets each pet's follower damage (5 % + 1.5 % a tier) and
  resistance in its build (`sim/pets.build_pet`), and a monster's numbers stand for the reference pet at `pets_tier` 14
  (`sim/pets.taken_factor`). Before, every hit on a pet took `pet_taken_x` = (1 − follower resistance at the run's
  tier) / (1 − at `pets_tier` 14). The tier's effect is under the noise in the data: the GraveRobber's corrected
  hits over the wiki mid held 0.40-0.58 by day, 10-12 to 10-24.
- **Run-time changes.** None are modelled; the World has no resurrection, so a run keeps one AR. Live:
  - 88 after a death until the aspect is activated again;
  - the +15 buff;
  - the ruby smallshell's pierce (its size is unmeasured; the status never showed it).
- **Tests** (`test_sim.test_armor`): the 88/130/133/148 suits; hit bounds at AR 0 and 133; the AR 133 / AR 86
  ratio of mean hits; pets untouched by Logan's AR; the tier's AR and the pets' resistance (6 % less at tier 10);
  `--armor` precedence.

**Effect on the batches** (2026-10-24):

| Batch | Damage on Logan / h | Melee sources | Deaths / h |
|---|---|---|---|
| Mausoleum, 48 runs, seeds 17-64, AR 133 | 2,302 | shade wolf 98, copies 176 | 0.26 |
| same, `--armor 86` | 2,322 | shade wolf 143, copies 222 | 0.75 |
| same, old model | 2,374 | shade wolf 186, copies 153 | 0.37 |

- Most of his damage at the Mausoleum is spells and specials.
- **Parity** (144 runs, `--others --eerie --prior`; the live visits since 2026-10-17 23:08 are AR 130/133):
  - damage on us 1,763/h against the old model's 1,795 (live 2,265, 95 % 2,002-2,554);
  - deaths to monsters 0.2 against 0.3 (live 0.4);
  - the rest within the noise of the old batch.
  - The remaining shortfall is elsewhere: the reanimated daemon's share is 0.05 simulated against 0.13 live.
- **Tidal Tomb level 1** (16 runs, seeds 3-18): damage on us 520/h against 442 for the old model (live 1,515 in 8.1
  min). The Tidal creatures' wiki melee x 1.27 beats the old gravebug numbers x 1.2, so armor did not widen the gap
  the plan feared. Its cause, too few monsters on Logan (above), remains open.

**Open:** `hurt()` floors a hit at 1. Above AR 150 a hit can be fully absorbed, and whether the live server then shows
0, 1 or nothing is unseen.

## Pets, teams and perks (2026-10-25)

The user (2026-10-25): every pet Logan uses replicated with its stats, attacks, abilities and bestiary perks as they
work live; a choice of team and Taming Bestiary loadout for a batch, in `run.py` and on the viz Sim page; the Healer's
Codex as live, configured as his. Before, the scenario held two hand-calibrated specs (GraveRobber, AlaFlambe) and the
codex was only `vet.range` from the runner's `--vet-range`. The approach (the user's pick, "mechanics + live
anchor"): the Guide's stats and the wiki's and gumps' formulas for every stat, ability and perk, with each pet's
absolute numbers pinned to live captures where there are any.

**Where the numbers come from.**

- `sim/tamer_scan.py` reads three gumps from the memory store (docs/NOTES.md "The Healer's Codex, the Taming Bestiary
  and the Guide"): the codex now is Overheal, Triage, Specialist and Without Borders at tier 3, the rest 0 (since
  2026-10-17 22:06:15); the loadouts Phoenix/Gravebug (rebuilt 2026-10-25 21:01-21:11: Attack Heavy Breathing 1,
  Hunting Party 1, Immolate 2, Lethality 1, Mutation 2, Pelt 2, Primal 3, [Cross] Behemoth 1, Breaker 1, Swoop 1; Tank
  as before; Utility empty, viewed 21:05:39: no utility pet in that team, as the user said), Random (all three tabs)
  and Nightmare/Fire (Attack; Tank and Utility empty); Manticore/Zoon only part-viewed (`decoded: false`); each pet's
  Guide values (base, not levelled) and level (all 15 since 10-25 20:48 but GirthyEarthy 14 and the mantis 11, last
  seen 10-25 10:56 and 10-24 20:32). Rerun it after Logan views a gump in game: the data fills in with no code change.
  `--as-of 'YYYY-MM-DD HH:MM'` prints the gumps as they stood then (how the anchors' loadouts below were read).
- `data/sim/tamer/logan_wolf.json`: his skills (Taming, Lore, Veterinary, Herding 120; barding 80), his Mastery Chain
  (`chain`: the gump's totals, "Mastery Chain links"), the 8 species (class, slots, min taming, attack kind,
  abilities), the 9 pets, the 6 team presets, the perk tables (each perk's numbers per rank and its rule; the gumps'
  texts), the aggro draw by each pet's Aggro setting (`aggro_threat_x` on 4.0 / off 0.1: the fitted gravebug and
  phoenix; the setting from the Guide's Abilities page, a preset's `settings` pin over it), and the anchors
  (with the chain they were measured under, `anchors.chain`).

**A pet's build** (`pets.build_pet`, at the run's Command tier):

| What | Rule |
|---|---|
| Level | hits x (1 + 10 % a level to 10, + 5 % past it); damage x (1 + 5 % / 2.5 %); speed + 2.5 % / 1.25 %; armor + 2.5 / 1; magic resist + 5 / 2 (wiki, patch #4658) |
| Damage | x (1 + Command 5 % + 1.5 % a tier + the chain's Follower Damage (Logan 18.5 %) + Veterinary 12 % + underdog 40 % x (120 − min taming) / 70 + Zoology + speed past the 50 % cap) |
| Resistance | Command 5 % + 1.5 % a tier + the chain's Follower Damage Resistance + underdog 20 % x the same + Zoology; with the perks and the codex at most 75 % (#4653) |
| Attack period | the Guide's attack speed / (1 + level + Command speed + the chain's Follower Attack Speed, at most 0.5) x `k_speed` (the pet's live period over that at its level then and tier 14: 0.80-0.84) |
| Damage factor | `k_dmg` 1.2425, one for every pet: the gravebug's live median melee number (91, n=198, Tidal Tomb levels 1-2, level 15) over the model's on that armor (49.4) *with the barding live had on those hits* (all under the Song of Provocation +16.9 %, 91 of 198 on a discorded target +16.67 %; 1.559 before, which counted them twice). AlaFlambe x 0.73 of it, fitted to its live visits ("Recalibrating") |

**The anchors are pinned** (since 2026-10-25 evening): each is computed with the pet's level and bestiary loadout *when
it was measured* (`anchors.loadouts`: Phoenix/Gravebug as built 10-15 12:04-12:07, Nightmare/Fire before its 10-25
11:44 rebuild, Random of 10-24; each speed anchor's `level`, read from the store's 0x6E per pet and visit against its
Guide views), never with the current scan. So are the reference pets of the monsters' numbers (`defaults.pet_ref`,
Tidal Tomb's `ref`: loadout and level then). Before, a rescan folded a change into the factors: the user's reset of
Phoenix/Gravebug's Attack tab on 10-25 at 21:01 (without its five cross points) would have raised AlaFlambe's factor
1.221 -> 1.695 and kept its damage as it was, and a Tank tab change would have moved `k_dmg` and so every pet. Now a
rescan moves the pets only (`test_anchors_pinned`). The pinned loadouts are selectable too (`--bestiary "Phoenix/Gravebug
2026-10-15"`): the live conditions of a past window.

Hits at the levels of the live hit bars, against them: GraveRobber 542 at 15 (its Devour's +18-22 x3 fit 461-542 hits),
AlaFlambe 742 at 15, NightmareA 499 and NightmareB 502 at 14 (bar ~480), a searing imp 341 at 14 (331-343), fireminion
367 at 15 (352-363), GirthyEarthy 986 at 14 (~1000), a tidal mantis 652 at 11. At 15: NightmareA 511, NightmareB 513,
the imp 349, GirthyEarthy 1,008.

**Its numbers on a monster** (`pets.melee_numbers` / `spell_numbers` / `ability_numbers`): uniform in the damage x (1 +
the perks' damage bonus) x Lethality x the monster's mitigation, physical by its wiki armor (#11677, Breaker's at most
75 off on a melee hit, #11669), spells by its magic resist (U(12.5 %, 37.5 %) x MR / 100, patch #5221; Breaker's at
most 150 off, #4223); Spellburn and Epic Barrage are physical against half the armor ("ignores half of target's armor",
#4271, #4259; knowledge #2794: Spellburn is physical); an ignore effect against nothing gives +15 % (#11687).
Abilities: Spellburn (an extra number, damage max x (1 + bonus + Immolate)), Spellsurge (the next cast x 2.25), Epic
Barrage (3 hits of damage max x 0.6 every 15 s less Mutation: 13.5 s for AlaFlambe, live 13.9 between barrages, never
under 13.3), Disease (damage max x 0.5 every 5 s for 20 s), Devour (10 % of max hits in 3 ticks every 15 s, live
cadence), Earth Breath (live 10.8-11.5 s apart, model 10.5), Earth Shield (live 61-67 s), Bleed, Soak (its target's
damage cut 3 % a slot). The perks' conditions as the World sees them (`World._pet_ctx`: hurt within 10 s, enemies on
it, its hits, the distance, the tamer near the target, a channel running ...); a rule's "else" for a species without
the mechanic named. Pools add inside, multiply across [INFERENCE].

**Its damage taken** (`pets.taken_factor`): the monsters' numbers stand for a reference pet, the scenario's
`defaults.pet_ref` (GraveRobber at 15 with Phoenix/Gravebug of 10-15) or an entry's own `ref` (Tidal Tomb's level 3
numbers on NightmareB at 14 with Nightmare/Fire before its rebuild, GirthyEarthy at 11 and a searing imp at 10 with
Random); a pet takes them x its armor's kept share over the reference's (physical:
melee, feed, charge, transfix), its resist's (spell), neither (true: wail, ooze, burst), each x (1 − its DR) / (1 −
the reference's); ticks: Tolerance's chance of none. The tidal sea serpent's burst is physical (`damage_type`:
GirthyEarthy's 85-95 against the Nightmares' 106-126 follows armor). Phoenix : gravebug on the same monster, the
reference context, with the 10-15 loadout: melee 1.83 (live 1.7), spells 0.86 (live 0.79; the plan's bound was 0.85:
the gravebug's Tank tab adds 6 % resistance at one attacker, Aggression, Survival, Guardians, Tolerance).

**The Healer's Codex** (`World._vet_finish`): a patient's heal is the wiki's bandage (#11327: Vet / 100 x U(80, 120) x
(1 + 0.2 x Lore / 100); the plan's 147-221 assumed 0.3) x 75 % for one patient, 50 % for more (#11331) x (1 +
Specialist 40 % + Without Borders 10 %) x the pet's healing perks (Mending, Swarm, Menagerie): one patient 134-201
before the perks. Overheal adds 40 % of it in 3 ticks a second apart (live: a '+4' over the gravebug 1.06 s after a
finish, 2026-10-14 22:35:56.17). Triage: patients in the reach resist 15 % more during a channel, 30 % below 33 % hits
(Logan; the pets no longer, `pets.TRIAGE_ON_PETS`: "Tidal Tomb: what the pets take on level 3"). The reach is 2 +
Without Borders 3 = 5 (`sc["vet"]["range"]`; run.py gives the runner `--vet-range 5` unless given). A resurrection: `res_hits` 0.10 + Critical Care's 7/21/35 % (the one live res, the gravebug at 31 %,
had Critical Care rank 2).

**Choosing** (`run.py --team`, `--bestiary`; the Sim page's two selects): a preset (`widows` the default since
2026-12-19, `phoenix_gravebug` the default before, `nightmare_fire`, `nightmares_minion`, `earth_fire`, `mantis_earth`,
`phoenix_incubus`) or pet names comma-separated (at most 5 control
slots); a loadout name (the scan's, or a pinned one of `anchors.loadouts`), `none`, or a .json file of {attack, tank,
utility} (run.py only). A preset brings its own loadout (the scan's current one); a tab never captured nor known gives
that class no perks and a warning (`party_warnings`; none with the current data). Summaries and `all:` carry `team`
and `bestiary`; `pet_damage_dealt` per pet on the level.

**The default team: the widows (2026-12-19).** The user: "make my current pet team the default in all the simulator
dungeons." Every scenario takes Logan's `tamer` block from the Mausoleum's (`inherit`), so `mausoleum.json`
`tamer.team` is `widows` for all of them; `run.py --team phoenix_gravebug` (or any other) still picks another. The
team is FlUOrencePugh (0x0036D440, a giant black widow, graphic 11) and ScarletUOhansson (0x00233E0B, a black
widow, graphic 736), beside Logan in ctl status 2026-12-18 23:46 and claimed by the runner in
hunt-20261218-234847-ee7b; 3 + 2 = 5 control slots. From the store's gumps (`tamer_scan.py`, session 363):

| | FlUOrencePugh | ScarletUOhansson |
|---|---|---|
| Species, class | giant black widow, utility | black widow, utility |
| Guide (level 15, base values) | 23:43:56 (titled "A Giant Black Widow": renamed by 23:48:52) | 23:43:49 |
| Min taming, slots, hits | 110, 3, 305 | 100, 2, 215 |
| Attack speed, melee damage | 2.85 s, 52.1-65.1 | 2.85 s, 34.3-38.5 |
| Armor, magic resist | 26.0, 50.2 | 24.7, 45.9 |
| Poisoning (the Guide's row) | 36.4 (L: Lethal) | 27.4 (L) |
| Abilities page | Web, Disease (both Passive); aggro on, melee (23:43:58) | the same; aggro off, melee (23:43:50) |

FlUOrencePugh is the tank: its aggro is on. The loadout is `Widows`, active from 23:45:03. It was built as PoisonGBW
(reset 23:40:46, refilled 23:44:30-52) and renamed Widows at 23:45:01. Its Utility tab is 20/20, 5 cross: Contagion 3,
Opportunity 3, Toxic 3, [Cross] Primal 3. Its Attack and Tank tabs hold perks for classes the team lacks.

The wiki rows in the store hold the species values (knowledge #15030/#15031, #15033, #14462). The two species' new
mechanics:
- Web (`pets.melee_numbers`, `World._pet_effects`): "(5 + Control Slots x 5) % chance on melee attack to hinder
  creatures for 3 seconds". That is 15 % for the 2-slot widow and 20 % for the 3-slot one, x Primal's (1 + passive).
  The chance drops to 33 % of normal on a creature webbed within the last 15 s. The hinder works like Dreamlull's
  (x `debuff_scale`) and counts for Opportunity.
- Disease: as the gravebug's.
- The melee poison (`poison` in the species): creature vs creature, a tick every 5 s of the pet's damage max x 60 %
  (at least 25) for Lethal (patch 2026-08-12, #4216), 10 ticks (#11284). Each tick can be resisted by the monster's
  wiki Poison Resist (#11286; `poison_resist` in the creature spec). One poison runs per pet on a monster.
  Its chance on a hit was the Guide's Poisoning / 100 [INFERENCE]; 0 since 2026-12-24, no tick of it is seen live ("The
  widows' damage against live" below). `target_poisoned` counts these poisons, for Beast Sting.

`tamer_scan.py` now reads the Guide's rows by their labels; a poisoner has an extra Poisoning row. Before, it read
them by row position, so a poisoner's Poison Resist and Special Resist came out shifted one row. A roster pet's
`guide_titles` names the title it had before it was named, and a loadout renamed between two views keeps its views.
The rescan also refreshed the other pets: Bussin and the mantis level 15 and 14 (were 11), AlaFlambe's latest Abilities
page "ranged".

Not evidenced, so not invented:
- Both species' Zoology is 0 [INFERENCE]: their Details pages were never opened.
- The poison chance (above).
To fill them, the user opens in game each widow's Guide Details page. A tamer_scan rerun reads them with no code change.

Each scenario keeps its `pet_ref`: the monsters' numbers are calibrated on that pet (the Mausoleum's GraveRobber with
Phoenix/Gravebug of 10-15, Time's AlaFlambe with Phoenix/Incubus, Tidal Tomb's level 3 refs). The widows take those
numbers x their armor, resist and DR over the reference's (`taken_factor`). The fixtures in `test_sim.py` keep
`phoenix_gravebug` (`FIXTURE_TEAM`): they place and name GraveRobber and AlaFlambe. So do the October fight replays
that took the default (`sim/fight0032.py` ... `fight2343.py`), whose live team that was.

Tidal Tomb level 3, 8 runs (30 game min, seeds 1-8, `--jobs 4`), 2026-12-19. Before = the old defaults
(`--team phoenix_gravebug --aspect-tier 14 --links "current, effective_barding=4+2:silver"`, the chain's old 19.5).
After = the new defaults (the widows, tier 15, the 19-link chain):

| Defaults | kills / h | runs with a death | deaths / h | value banked / h | net of deaths / h | on Logan / h | runs with a pet death |
|---|---|---|---|---|---|---|---|
| before | 144.2 | 3 of 8 | 0.74 | 135,357 | 107,562 | 411 | 0 |
| after | 135.2 | 0 of 8 | 0.00 | 191,737 | 191,737 | 249 | 2 |

### The widows' damage against live (nightly 2026-12-24)

Every batch with the widows killed 1.33-1.40x slower than live since they became the default team (parity's kill-time
line: Tidal Tomb 3, Winterlands, Aegis 3), so fights lasted longer, Logan took more in them, and the shares of every
source moved. Measured in Tidal Tomb in tags 20261223_174557 and 20261223_211309: 12,066 numbers of ours on monsters,
each put to the widow whose attack animation came within 0.06 s before it and none of the other's within 0.1 s:

- **Their melee was right**: live over simulated by type, weighted by hits, 1.03 (ScarletUOhansson, 718 hits) and 0.93
  (FlUOrencePugh, 519).
- **Disease's ticks were bare.** A proc (0.28 and 0.27 of the hits; the model 0.30) brings two near-equal numbers at once
  with the hit (Toxic's double first tick, 403 procs), then one 5, 10 and 15 s later (a number there in 0.86, 0.77 and
  0.43 of the procs against 0.05-0.20 beside those times). They ignore the armor and carry the Song of Provocation, a
  discord and Opportunity's +100 % as they stand at the tick: ScarletUOhansson's modes 147, 177, 207 and 355, 413, 455,
  FlUOrencePugh's 233, 285, 335 and 565, 660, 735. The simulator's were a flat 156 and 255, two later ticks. Now
  `World._pet_disease_tick` deals each as the pet's own number, on the mean of her damage, not the wiki's DamageMax (147 =
  131 x 0.5 x 2.25 without a song), with three later ones. They count as her threat too [INFERENCE: her own numbers].
- **Their swing period** is 1.395 and 1.391 s (n=3,922 and 3,966 gaps; 97 % in 1.35-1.45); the other pets' median factor
  gave 1.55. Their own `anchors.speed` now, at tier 15 with the chain's 2.75 % then.
- **No melee poison shows live**: of 2,277 numbers with no animation before them about 14 lie where ScarletUOhansson's
  ticks would (90-135) against ~600 expected at Poisoning 27 %, and the numbers shown on a killed monster add up to its hits
  exactly (median ratio 1.00: 39 types in Tidal Tomb, 21 in Winterlands, 24 in Aegis Keep), so none goes unshown. Chance 0.

**Effect** (48 runs, seed 17, against the same live window; before: 96 runs of tonight's base): the kill time, simulated over
live, 1.40 -> 0.94 (0.92-0.97, 16 types) on Tidal Tomb 3, 0.98 (0.94-1.03, 14 types) on Aegis 3 and 1.04 (1.02-1.06, 19
types) in Winterlands (1.33-1.40 the nights before). Tidal Tomb 3's kills an hour 77.8 -> 98.7 (live 85.7), Logan's deaths to
monsters 1.5 -> 0.4 (live 0.4), the damage on him 793 -> 267 (live 372).

Test: `test_widows_disease_ticks`.

**AlaFlambe + Bussin** (`phoenix_incubus`, the user's team from 2026-10-28: Bussin an incubus, utility class, level 11,
aggro off; AlaFlambe the tank, aggro on and melee distance; Phoenix/Incubus). Tidal Tomb level 1, 8 runs of 30 min
each, seeds 1-8, 2026-10-28:

| Team | kills / h | gold / h | on Logan a run | vet a run | potions a run | deaths |
|---|---|---|---|---|---|---|
| `phoenix_gravebug` (AlaFlambe off and ranged, pinned) | 328 | 121,579 | 137 | 26 | 1.6 | 0 |
| `phoenix_incubus`, the phoenix's aggro as class (off): no tank | 306 | 114,109 | 600 | 52 | 8.4 | 0 |
| `phoenix_incubus`, the phoenix's aggro on (its setting) | 320 | 118,559 | 147 | 74.5 | 2.3 | 0 |
| ...with Dreamlull, Opportunity, Punishment and Scour's hex (below) | 326 | 120,230 | 194 | 75.4 | 2.4 | 0 (1 pet death) |

With the phoenix tanking, Logan takes about what he took behind the gravebug; the vet works harder on the phoenix
(Guide armor 22.6 against the gravebug's 81.6). The no-tank row's seed 1 fought its "time is up" leave
past the sim's 180 s grace (`aborted`, a sim limit; live runs have none).

**Dreamlull** (2026-10-28; decision: docs/PLAN.md "Logan's pets, teams and the Healer's Codex in the simulator"; the
live search: docs/NOTES.md "Dreamlull live"). On each of Bussin's landed casts, 15 % x Primal's (1 + passive) (Primal 3
cross-class in his Utility tab: 30 %) the target is **hexed** and **hindered** (`pets.spell_numbers` effect
`dreamlull`, `World._pet_effects`):
- the hex lowers the monster's magic resist by 25 a slot x (1 + Scour's amount) (Scour 3: 50) for 15 s, for every
  caster's spells on it (the phoenix's too; `HitCtx.target_hex`, `pets.spell_mitigation`), with Breaker's at most 150
  off in all (#4223). Source: wiki Template:StatusEffects (oldid 30885) "Hex: Reduces Magic Resist on the target";
  Arcane Staff (oldid 31888) "a Hex effect reducing the creature's Magic Resist by 50"; Buff Bar (#13536) "Hex:
  Reduce Magic Resist Skill; Stackable: No" (a new hex replaces a smaller one and restarts its 15 s [INFERENCE]);
- the hinder ("Roots the target in place and stuns them", the same template) stops the monster's steps, swings, casts
  and abilities for 1 s a slot; a cast under way is lost [INFERENCE]; its swing timer runs on, so a swing due meanwhile
  comes at the hinder's end [INFERENCE];
- both x `pets.debuff_scale`: 1 - 70 % x (difficulty - 100) / 900 from difficulty 100, at least 30 % (patch
  2023-05-22, #5947); no creature's Magic Resist Minimum (#5435) is known: 0.

The perks by the gump's text (session 105 seq 1621): **Opportunity** +20/60/100 % while the pet hindered (or
entangled) the target within the last 10 s (`HitCtx.hinder_10s`, the pet's `Mob.hindered`), nothing otherwise, for a
species with hinder/entangle; **Punishment**, for a species with pierce/hex, DamageMax x 0.5/1.5/2.5 on the target
when the pet's hex on it ends (`pets.punishment`, unmitigated [INFERENCE]; Bussin's loadout has none); **Scour** x (1 +
20/60/100 %) on the hex as on Soak's cripple. Species without the mechanic keep the flat 5/15/25 %. Bussin's damage
moved little (112,875 -> 106,320 an hour of the batch): Opportunity's +100 % reaches only casts after a proc on that
target (fights of ~11 s, a cast every ~1.75 s), and it replaces Opportunity's and Scour's flat +25 % each; the
phoenix's rose 812,804 -> 841,158 (the hex on the level's magic resist 25). Logan's 147 -> 194 a run is within
these 8 runs' spread (seed 1: 290 -> 456).

**The default team's batch** (98 runs, seed 17, 14 careers, `-- --vet-range 5`; Phoenix/Gravebug as of 10-15):

| Model | kills / h | deaths / h | gold / h | damage on Logan / h | pet deaths (runs) | vet / h | on the gravebug / h | on the phoenix / h |
|---|---|---|---|---|---|---|---|---|
| before (hand-calibrated specs) | 130.3 | 0.28 | 130,914 | 2,467 | 4 | 190 | 14,301 | 3,633 |
| pets.py, one `k_dmg` (barding counted twice) | 184.9 | 0.08 | 193,094 | 1,939 | 0 | 115 | 9,547 | 2,747 |
| pets.py, AlaFlambe's stopgap 438 a number | 166.8 | 0.13 | 175,893 | 1,971 | 1 | 128 | 10,895 | 2,911 |
| recalibrated (`k_dmg` 1.2425, AlaFlambe x 0.73, Spellburn and barrage physical) | 144.7 | 0.08 | 153,872 | 2,173 | 2 | 144 | 11,952 | 3,539 |

**Recalibrating** (the user, 2026-10-25: "The pets are at level 15 now"; done the same evening). The yardstick is live
play, not the old simulator: the store holds three teams' Mausoleum visits with their levels and loadouts known, and
`parity.py --team T --since --until` compares one team's visits with a batch played as live (`--team`, the pinned
`--bestiary`, `--pet-level` for the levels then, `--others --eerie --prior <store> -- --vet-range 5 --crawl-learn-s
180`, 144 runs, seed 17). Its new last line, the kill-time ratio (the per-type medians' geometric mean, weighted by
the live kills, with a resampled interval), is the measure of the team's damage.

| Team (live) | Loadout | Visits | Hours | Window | Levels | Kill time, sim / live | Kills / h, sim / live |
|---|---|---|---|---|---|---|---|
| GraveRobber + AlaFlambe (fitted) | Phoenix/Gravebug 2026-10-15 | 83 | 14.8 | 10-17 23:08 – 10-24 19:00 | 15 | 0.98 (0.95-1.03) | 1.32 |
| NightmareA/B + a searing imp (held out) | Nightmare/Fire (after 11:49) | 13 | 4.2 | 10-25 13:03 – 17:30 | 14 | 1.06 (0.99-1.21) | 1.30 |
| GirthyEarthy + fireminion + a searing imp (held out) | Random 2026-10-24 | 6 | 2.0 | 10-24 21:13 – 10-25 00:24 | 12/14/12 [INFERENCE] | 0.77 (0.73-0.92) | 1.34 |

1. **The anchor counted the barding twice.** All 198 of the gravebug's Tidal Tomb hits behind `k_dmg` fell under the
   Song of Provocation, 91 of them on a discorded target (a `calibrate.Session` replay of 20261024_102346 with each
   hit's song and discord, reproducing n 198 and median 91); the World applies both again. With them in the model's
   hits `k_dmg` is 1.2425 (1.559). On that factor alone the GraveRobber + AlaFlambe batch killed in 0.76 of the live
   times (0.74 before the correction) and the three casters of Nightmare/Fire in 1.06.
2. **The phoenix is fitted on its own window.** It carries ~85 % of its team's damage, so 0.85 x + 0.15 = 0.76 gives
   x 0.72; its live damage per attack animation (530 with the songs and discord on, the 134 full-hit kills of 10-15
   to 10-20) against the model's 721 gives 0.735. `anchors.damage_override.AlaFlambe.k_x` 0.73: kill times 0.98
   (0.95-1.03), deaths to monsters 0.3 an hour as live, potions in the live interval.
3. **What the overshoot isn't.** Its procs come as often as modelled (live: 24 % of its attributable attacks bring two
   numbers at once, 13 % three or more; the model ~27 % and ~10 %), the barrage's cadence and hits fit (above), and
   Spellsurge is 18 % of it. Its plain casts land ~1.25x too big against the live cluster at ~196-245 (attributable
   numbers, the gravebug not beside the monster: a selection toward undiscorded opening shots). Unexplained; the
   factor stands for it.
4. **Spellburn and Epic Barrage are physical against half the armor** (the patch notes' wording; the model had them as
   spells against half the magic resist).
5. **Held out.** Nightmare/Fire, three casters with Spellburn and no factor of their own, lands in its live interval:
   the shared `k_dmg` holds for them. The Random team kills in 0.77 of the live times, on 2 hours and levels guessed
   for GirthyEarthy and the imp (no Guide view between 10-24 20:27 and 10-25 10:56); its shade wolves die in 5.8 s
   against the live 12.6 (23 kills) and carry most of it. **Open**, too thin to fit on.
6. **Open: kills an hour stay ~1.3x live in all three** even where the kill times match: the time between fights
   (the crawl, pulls, rests) is shorter than live. Not the pets'. 2026-10-26: 1.05x on the 21:39 loadout's aspected
   visits, run by the current runner (below): most likely the batches' newer runner [INFERENCE].
7. Current state: rescanned 2026-10-25 23:27 (views to 23:18:35): Phoenix/Gravebug as the user rebuilt it at
   21:38-21:39 (next paragraph). GirthyEarthy's and the mantis's Guides, if they are at 15 now, need one look each.

**The 21:39 Phoenix/Gravebug loadout, and Logan's armor aspect.** The user rebuilt the team's tabs at 21:38-21:39
(Attack: Immolate 3, Lethality 3, Primal 3, [Cross] Behemoth 3; Tank: Mending 3, Stalwart 3, Survival 3, [Cross]
Carrion 3) and the runner played 4 visits (0.94 h, 21:43-22:45) with them. **Logan's armor wasn't aspected** in any of
them (the user: out of arcane essence; his 0x11 AR 80 from 21:16:07 to 23:17:59, 122 before and after; every visit
of the fit windows above was aspected). The Command aspect's follower damage, speed and resistance (5 % + 1.5 %, 2.5 %
+ 0.75 % and 5 % + 1.5 % a tier) were off: in the model the pets' static damage x 0.83, their attack period x 1.10,
GraveRobber's static resistance 27.4 % -> 1.4 %, AlaFlambe's 26.0 % -> 0. `run.py --aspect-tier off` (with `--armor 80`,
the suit worn since 10-24 22:08) runs that. Batches of 144 (seed 17, as above), against those 4 visits:

| Per hour, or as stated | Live (95 % interval) | Sim, aspect on | Sim, aspect off |
|---|---|---|---|
| kill time, sim / live (5 types) | | 0.72 (0.58-1.21) | 0.93 (0.75-1.56) |
| kills | 94.7 (76.1-116.6) | 129.1 | 113.7 |
| damage on GraveRobber | 19,926 (11,451-22,619) | 7,535 | 12,851 |
| damage on AlaFlambe | 2,819 (1,552-4,622) | 2,564 | 3,895 |
| vet uses | 157 (121-202) | 76 | 120 |

Before the user found it, the window read as the loadout slowing the team: each monster's kill time 1.19x (0.85-1.42)
the 10-15 loadout's live where the model (aspect on) said 0.90, AlaFlambe's attributable numbers' body 0.86x where
it said 1.05x, GraveRobber's damage taken 1.8x and target switches 13.3 % of fights (5.3 %). The aspect accounts for
them: 0.90 x 1.10 / 0.83 = 1.19, 1.05 x 0.83 = 0.87. The hypothesis it displaced, Behemoth's damage not reaching the
phoenix, is withdrawn (an untested live A/B, 23:07-23:17, one short visit, also unaspected). **Lessons**: a window's
comparison needs Logan's aspect state (his AR in the 0x11 status: the captures' 64-byte hex prefix holds it at bytes
62-63); the scenario's suit (133, aspected verite plate) predates the 122 one worn since 10-24 22:08 (the
Nightmare/Fire, Random and tonight's windows; Logan's own damage taken, not the pets').

**The 21:39 loadout aspected, live** (2026-10-25 23:18 to 2026-10-26 00:32, 6 visits, 1.05 h; the runner stopped at
Logan's death, 00:32:45) against the batch of it aspected at his AR 122 (`--bestiary` the 21:39 tabs, `--armor 122`):

| Per hour, or as stated | Live (95 % interval) | Sim | Live, the 10-15 loadout (83 visits) |
|---|---|---|---|
| kill time, sim / live (12 types) | | 0.99 (0.88-1.16) | |
| kill time, this loadout / the 10-15 (14 types) | 0.91 (0.78-1.02) | 0.90 | |
| kills | 123.4 (103.0-146.6) | 128.9 | 93.1 |
| the pets' damage per second of fighting | 449 | | 325 |
| damage on GraveRobber | 14,548 (10,346-16,509) | 7,534 | 11,040 |
| damage on AlaFlambe | 4,097 (2,925-4,815) | 2,415 | 2,202 |
| damage on Logan | 2,564 (2,293-2,757) | 1,840 | 2,150 |
| vet uses | 145 (113-170) | 75 | 130 |

(Damage per second of fighting: our-hue numbers on monsters, no other player within 18, over the runner's fight
records' seconds; the model's pet_damage_dealt over its fight-seconds gives the loadout 1.11x, live 1.38x.)

- **The offense matches**: the loadout's kill-time gain (0.90 predicted, 0.91 live) and the kill times themselves.
  AlaFlambe's attributable numbers at 25 / 45 / 75 / 95 %: 213 / 234 / 341 / 1,072 (10-15: 196 / 212 / 319 / 768;
  the model's ratios 1.04 / 1.05 / 0.98 / 1.85, live 1.09 / 1.10 / 1.07 / 1.40).
- **Kills an hour 1.05x live**, where the 10-15 window was 1.32x: live made 33 % more kills an hour than with the
  10-15 loadout, the loadout's kill times 10 % of it. [INFERENCE] The rest is the runner: the 10-15 window ran the
  runner of its week, every batch the current one; item 6 above ("kills an hour ~1.3x") was most likely that gap.
- **Open: the defense.** The pets took about twice the model's damage. GraveRobber per hit, by monster type (a '-N'
  with exactly one war monster in melee and ranged reach; 355 hits against the 10-15 window's 3,925, 13 types): this
  Tank tab over the 10-15 one 0.940 (0.900-0.981) on the means, where the model gives 0.75-0.83 (one to three
  attackers: Stalwart 3 and Survival 3, +25 % resistance by their texts #4244, against the old tab's 9-15 %). The
  perks' texts match the model; their resistance shows about a quarter of itself live. The Random team's GirthyEarthy
  (Stalwart 2, Survival 2, Behemoth 2) took 1.54x the model's damage too (0.65 sim / live), GraveRobber with the 10-15
  tab 1.11x. Not fitted on 1 h: a factor on every bestiary resistance would also move the codex's and the other tabs'
  without a mechanism (a non-additive stacking with the Command aspect's resistance fits about as well).
  AlaFlambe took 40 % more a kill than with the 10-15 loadout (the model 12 % less): more of the monsters' attention
  on it, which a resistance factor wouldn't cover.
- Also open: gold 0.67 of the model's a kill (785 against 1,113; the 10-15 window 929 against 1,117); damage on Logan
  0.72 and stand-offs 0.42 of live (his death at 00:32:45 in a reanimated daemon's and a blightmare's reach: docs/NOTES.md).

**Tidal Tomb level 3** (24 runs each from home, the level's area and enter/leave arguments of "Running"; live both
days: 7 kills, 7 pet deaths, 726 on Logan in 822 s), per hour on the level, on the recalibrated model with the scan of
2026-10-25 21:15 (the Nightmares and the imp at 15):

| Team | level-3 kills | pet deaths | damage on Logan | team's damage dealt | pets' damage taken |
|---|---|---|---|---|---|
| live | 30.7 | 30.7 | 3,180 | | |
| `nightmare_fire` | 27.8 | 39.7 | 8,519 | 676,380 | 38,641 |
| `earth_fire` | 39.0 | 13.0 | 4,383 | 796,330 | 27,787 |
| `earth_fire --bestiary none` | 20.3 | 65.4 | 7,577 | 471,286 | 36,768 |

The runs die 9-13 times in 24, most to the giant astral zoa on level 3 and to the level 1-2 monsters on the way; only
10-11 of the 24 reach level 3 (0.8-1.5 hours there a team). Without the bestiary the team deals 41 % less and takes 32
% more. **These batches are too small to fit on**: the same three, rerun after each change of the evening, gave
`nightmare_fire` 17-48 pet deaths an hour and `earth_fire` without the bestiary 10-65. Its fit needs the live level 3
hours (14 minutes) to grow, or many more runs.

**Tests**: `test_tamer_scan_rows` (the codex and bestiary rows from verbatim gump excerpts), `test_party_validation`
(the refusals; the known-empty tab; a tab neither captured nor known; `--pet-level`), `test_pet_builds` (the 8 hits at
the levels of the live bars, the phoenix : gravebug ratios with the 10-15 loadout, the reach 5), `test_anchors_pinned`
(a rescan's loadout and level changes move the pets, not the anchors), `test_pet_mitigation` (a cast against magic
resist, Spellburn and the barrage against half the armor), `test_kdmg_barding` (the live barding out of `k_dmg`),
`test_parity_team` (one team's visits up to `--until`, another team's death kept with its visit, the kill-time ratio's
weights), `test_perk_conditions` (Cornered, Pelt, Aggression, Triage through `World._pet_ctx`, on pinned loadouts),
`test_dreamlull` (the proc's rate, its hex and hinder, the debuff scale, the hex on every caster's resist, a hindered
monster's held swing and step), `test_opportunity_punishment` (both perks for the incubus and the phoenix, Opportunity's
10 s through the World, Punishment's number at the hex's end), `test_vet_codex` (a finish's heal and its Overheal),
`test_team_run` (`run_once(team="nightmare_fire")`), `test_widows_poison_web` (the widows' poison share, ticks and Poison
Resist, Web's chance and its cut, the hinder), `test_armor` (every scenario's default: the widows at tier 15).

**Not modelled**: a pet's own poison and special resist (recorded from the Guide; the area hits' live phoenix = gravebug
contradicts special resist), the Command aspect's Inspiration, poison levels (Immunize), the bestiary's stealth,
frenzy, chill, entangle, pierce and multi-target mechanics (none of these species has them).

## Mastery Chain links (2026-10-26)

User 2026-10-26: "We need to have the links as an input, rather than fitting to Logan's success rate with them on. My
goal is to try different combos of links." Before, the chain's Follower Damage was a constant (16 %) in the tamer
file. Its Effective Barding was in the measured barding numbers only (the fixed songs and durations, the observed
rates). Decision record: docs/PLAN.md "Mastery Chain links in the simulator".

```
python harness/sim/run.py --runs 98 --links "current, effective_barding=10"          # Logan's chain, 10 EB links
python harness/sim/run.py --runs 98 --links "follower_damage=4:gold+3, effective_barding=6"
python harness/sim/run.py --runs 98 --links none                                       # no chain
```

- **A spec** (`sim/chain.py`): comma-separated `TYPE=N[:MATERIAL][+N:MATERIAL]` (bronze unless named), `current` to start
  from Logan's chain (a type named after it replaces his), `none`. TYPE is a key of `data/sim/mastery_links.json` or
  the wiki's name. Refused before any run: more than 10 links of a type, more than 30 in a chain, an unknown type,
  and a type the simulator doesn't model (with why: "Damage Dealt By Player": Logan doesn't fight). More links than
  Logan's 13 slots run, with a line on stderr saying so.
- **The values** per link are the wiki's (bronze, silver x 1.25, gold x 1.5, corrupted x 1.625). Logan's chain is the
  gump's totals (`tamer/logan_wolf.json` `chain`): Follower Damage 7 links +18.5 %, Effective Barding 6 bronze +18.
  The gump doesn't show which of the first six Follower Damage links are which material.
- **Updated 2026-12-13** (the user: "I've gotten more mastery chain links"): the store's newest chain gump (2026-12-11
  23:23:28, read again through 2026-12-12 23:28:03, gump id 2785326818): "18 Links Installed, 18 Link Limit", Follower
  Damage 10 (+27.50 %), Effective Barding Skill 6 (+19.50), Follower Attack Speed 2 (+2.75 %). The file now holds those
  totals and the limit 18 (the readings between, 13 -> 18 links since 2026-10-31, in its `note`). E is 124.5 (was 123:
  80 + supremely melodious 25 + 19.5), the pets +27.5 % damage and +2.75 % attack speed. Maus 3 (98 runs, seed 17,
  careers 14, `--others --eerie --prior` the main store's copy, `--team phoenix_incubus`, bc3bbdf; the old chain as
  `--links "follower_damage=2+4:gold+1:silver, effective_barding=6"`): kills/h 123.5 -> 126.1, banked/h 123,801 ->
  128,312, runs with a death 15 -> 14, damage on Logan 1,026 -> 1,120 an hour. test_chain_links follows the new chain
  (the song prints at the live E 123 now take the chain spec `effective_barding=6`). `sim/fight1649.py` (TAZZY's field,
  2026-11-30) now replays with that day's chain (`LIVE_CHAIN`: Follower Damage 10 +27.5 %, Effective Barding 6 +18): on
  the new chain its seed 2 died (TAZZY 98, the mariner and the soulcatcher 54), on the old one it lived at 8 hits; the
  same runner either way (test_sim `test_tidal_blocked_flight`).
- **Checked 2026-12-19** (the user: "check his current links"): the store has newer chain gumps than the 2026-12-13
  update. The 18 links held through 2026-12-14 23:44:09 (352/114472). From 2026-12-16 23:53:26 (357/307779, the next
  view) the gump reads "19 Links Installed, 19 Link Limit": Follower Damage 10 (+27.50 %), Effective Barding Skill 7
  (+22.50), Follower Attack Speed 2 (+2.75 %). The 19th link is a seventh Effective Barding, +3.00 (a bronze). Every
  view since reads the same, the latest 2026-12-18 22:43:14 (363/163813). The knowledge store and docs/NOTES.md hold
  nothing newer. The file now holds those totals and the limit 19. E is 127.5 (80 + 25 + 22.5).
- **Summaries** carry `chain` (each type's total), `chain_links` and `bard_eff`. `all:` carries the batch's chains,
  E values and the bard skills' counts (`bard`: ok and fail per skill).

| Link type | Where the simulator applies it |
|---|---|
| Effective Barding Skill | E: chance, durations, songs (below) |
| Barding Effect Durations | durations x (1 + total); the songs' 15 minutes stay [INFERENCE] |
| Bard Reset/Break Ignore Chance | a Barding Break about to fire is avoided ("Barding break avoided for ...") |
| Damage to Barded Creatures | our and the pets' damage on a creature we discorded, pacified or provoked (pets [INFERENCE]) |
| Follower Damage / Damage Resistance / Attack Speed | the pets' static pools (`pets.build_pet`, "Pets, teams and perks") |
| Follower Healing Received | every heal on a pet, with the perks' heal bonus [INFERENCE] |
| Follower Accuracy/Defense | a melee pet's hit chance up, a monster's melee chance on a pet down, in points [INFERENCE] |
| Alchemy/Healing/Veterinary | effective Veterinary: the supplies' heals and the pets' Veterinary damage term [INFERENCE] |
| Healing Received; Damage, Physical, Spell Damage Resistance | on Logan: heals; one damage-resistance pool with the codex's [INFERENCE] |
| Gold/Doubloon Drop Increase | the gold in a corpse |

`mastery_links.json` `effect` gives each one's rule and source. The fitted factors stay put. `k_dmg` and the
reference pets are built with the chain they were measured under (`anchors.chain`: Follower Damage 16 %). A run's
chain moves the pets and never the calibration.

**Not modelled**: break avoidance without the link (live, 53 avoided with no such link: a base chance of unknown
size), the link's "reset" half, Alchemy on the potions (their heals are measured numbers), player-damage, boss, loot,
parry and magic-resist types.

### Barding from the effective skill

Every barding number now follows the effective barding skill **E = 80 + the instrument's quality (melodious 5 ..
supremely 25) + the Effective Barding links** (`scenario.bard_eff`). The evidence (docs/NOTES.md "Barding from the
effective skill"; `sim/bard_scan.py` over the hunt task logs and the store's songs, 2026-10-15..26):

- **Songs**: 15 % x E / 100, printed cut to a tenth. Live 15.0 / 16.2 / 16.9 / 17.7 / 18.4 % at E 100 / 108 / 113 /
  118 / 123 (the wiki's 5 % is a third of it).
- **Durations**: ceil(60 s, or 30 s for peace and provoke, x (E + bonus) / 100) for every type. Live: 2,977 of 2,999
  answers. The bonus is +25 on a target already barded, which covers Logan's peace after his discord (43 s at E 118,
  not 36 s) and a provoke onto his discorded target.
- **Chance**: max((E + bonus - d) / 100, 0.33 x (E + bonus) / 100), at most 1. d is per skill and type
  (`data/sim/bard_observed.json`): the maximum-likelihood d of the type's 10+ live answers, each at its E. Without
  those, the Guide's chance (Tidal Tomb) gives d, else the skill's median (Discordance 45.5, Peacemaking 75,
  Provocation 92.75). A point of E is a point of chance: on 3,000 live discords across five E levels a slope of 1 beats
  0 by 4.8 in log-likelihood. Peace's d sit 15-35 above discord's on the same type. Neither tracks the wiki
  difficulty.
- The Discorded debuff (16.67 %) follows the printed skill, not E (#11224): unchanged by links or instruments.

This replaced `bard.effective_skill` 149 (a fitted offset on the wiki difficulty), `bard.observed` (rates at whatever E
they were played) and the per-instrument blocks. **Baseline change**: the scenarios now play Logan as he is
(supremely melodious, E 123; Follower Damage 18.5 %). Batches before ran E 118 and 16 %.

Tests: `test_chain_links` (the spec's limits and merge; the live durations and song prints at their E; +12 E is +12
points of chance), `test_scenario_inherit` (the instrument quality).

**First combos** (Mausoleum, 98 runs a chain, seed 17, `--others --prior <store> -- --vet-range 5 --crawl-learn-s
180`, supremely melodious; 13 links a chain: Logan's own materials for `current`, bronze for the rest; ~49 game hours
each):

| `--links` | E | kills / h | banked / h | pets' damage / h | discord / peace / provoke ok | runs with a death |
|---|---|---|---|---|---|---|
| `current` (FD +18.5 %, EB +18) | 123 | 119.0 | 127,972 | 865,417 | 0.75 / 0.74 / 0.54 | 3 |
| `none` | 105 | 109.7 | 117,315 | 775,726 | 0.57 / 0.56 / 0.46 | 1 |
| `follower_damage=10, effective_barding=3` | 114 | 116.9 | 127,235 | 849,277 | 0.65 / 0.64 / 0.47 | 3 |
| `follower_damage=3, effective_barding=10` | 135 | 115.5 | 123,357 | 825,734 | 0.86 / 0.84 / 0.68 | 1 |
| `effective_barding=6, follower_damage=4, damage_to_barded=3` | 123 | 115.2 | 123,758 | 829,201 | 0.75 / 0.74 / 0.50 | 5 |

- The chain is worth ~8 % of kills and gold here (none against current).
- Between 13-link mixes the gaps are 2-4 % and the deaths are 1-5 in 98 runs: within the noise of one 98-run batch.
  Ranking combos needs several seed blocks per arm, as "Provocation never went out" did.
- Live at E 123 (task logs since 2026-10-25 17:36): discord 0.765, peace 0.758, provoke 0.63 (n = 655, 211, 57). The
  simulated provoke rate is lower [INFERENCE: the simulated runner provokes other pairs than live; not checked].

## Speed (2026-10-28)

The user asked what a Rust port would gain (decision: docs/PLAN.md "Simulator speed"). cProfile of one 30-min
Mausoleum run (seed 5, `run_once` in one process, 85 s CPU under the profiler), self time by area:

| Area | Share |
|---|---|
| `pathfind.plan` -> `Walk.can_walk` / `new_z` (1,258 plans, 1.4 M steps tried) | ~28 % |
| `speech.get_keywords` (258 calls: `actions.razor_say` checks each pet command twice) | ~26 % |
| the simulated world (`World.run_until`, `_tick`, the clock, reds) | ~15 % |
| `SimLink.state` (the runner's state snapshots) | ~7 % |
| the rest of the runner (the crawl's BFS, threats, tamer, loop_hunt) | ~25 % |

cProfile inflates code made of many small calls; the shares are a ranking, not a forecast. Two fixes followed, both
exact (the answers can't change, only when they are computed):

- `speech.get_keywords` keeps its answer per text (`speech.KEYWORDS_CACHED` texts). One scan of the 6,113 entries
  is 10-35 ms; a hunt says a handful of distinct commands.
- `pathfind.Walk` keeps `can_walk`'s answer per start tile, and `Walkers.get` (each Mover state read) passes the
  ground items to `Walk.set_ground`, which drops only the tiles whose items changed and the steps from within 1 of
  them (a step reads its start tile, its landing and a diagonal's two corners). A changed `locked` drops the steps
  beside its door tiles. Before, every `Walkers.get` emptied the tile cache: 14,121 times in a run. Both caches start
  over at `pathfind.CACHE_TILES` tiles. Guarded by test_pathfind's "the house gone ... walks again" and "a door on a
  diagonal's corner" checks (they fail without the per-tile drop).

Before and after (CPU s of one `run_once`, each in its own process, the two trees side by side four at a time while
other batches loaded the desktop; every summary field identical but the timing):

| Run | Before | After | Speed-up |
|---|---|---|---|
| Mausoleum seed 5 | 34.5 | 20.3 | 1.70x |
| Mausoleum seed 6 | 26.2 | 16.6 | 1.58x |
| Mausoleum seed 7 | 28.3 | 16.5 | 1.71x |
| Mausoleum seed 8 | 24.5 | 16.0 | 1.53x |
| Tidal Tomb seed 4 | 37.6 | 24.2 | 1.55x |
| Tidal Tomb seed 5 | 36.1 | 22.5 | 1.60x |
| all six | 187.2 | 116.1 | 1.61x |

## Limits

- The fight level is modelled whole, but the first two levels only along Logan's way in: his
  teleporters and the monsters first seen near it.
- Eerie corpses (`--eerie`) lie at the 11 live spots only; their level-wide rate and how long one lies are
  [INFERENCE], set to the live in-view rate. Other players fill jars at them only by standing within 2.
- Other players since 2026-10-19 ("Other players" below), blue only (reds: "Red players"), no chat, trades or
  guild/party play, no greys (3.6 % of the sightings), and they never die. A green one (an ally) only by a test's
  `add_other(..., noto=2)` (2026-10-28): its kills' corpses grey to us [INFERENCE: the user, "we can loot the corpse"];
  the `others` block counts `kill_on_allies` ("All Kill" at a monster on one) and `ally_corpse_opens`.
  Their routes (spawn area to spawn area, standing about each), damage cadence and reach, the monsters they pick (not
  one on our party) and their pets' share are [INFERENCE]. No item loot beyond gold, no skill gain,
  no pet levels or xp, no Society job. The countess' drain and the poisons are generic (the wiki's; no
  drain heal was ever seen); the bound soul's bleed as an area on everyone within a tile, the
  transfixed copies' hits (2000) and their pick among us within 3 tiles are [INFERENCE].
- **Red players** ("Red players"): not observable live and so [INFERENCE] or set to the live in-view numbers: the
  level-wide arrival rate, the stays, the share by each way in, the while on the first levels, how they roam with no
  fix (random walkable tiles within 40), the summons' chip (on the red, no summon mobile). Reds never die, never fight
  monsters or our pets, and our pets don't take them on (the wiki's Guard says they would; no capture shows it). No
  looting (the run ends at our death), no greys or oranges, no time of day (live 0.6-6.9 groups an hour by 3-hour
  block, too few hours each). No one goes into the Cistern Gorgon's room (5243, 612); live players did and came back
  out there. Where we were met differs from live: 43 % at the gate and arrival (live 4 of 24), 55 % within 2.6 min of
  arriving (live 9 of 24).
- Our casts are broken by a red's hit, not yet by a monster's (live 44 % of creature hits during a cast,
  docs/research/SPELL_INTERRUPTS.md); the only cast we make is the recall, near a gold gate on a walk-in flight.
- Not modelled: Frenzy ("*frenzies*" 31 times on shade wolves and nightstalkers on 2026-10-15: their
  next 10 s of hits 10-32, median 16, against 17.5 otherwise, 3.38 s apart as always, n=27: no effect
  measurable); the banshee's "*evasive*" after a dematerialize (it was still hit and still cast).
- **Entering and leaving the Mausoleum** (since 2026-10-13). Before that the simulator let the runner
  recall out from anywhere, so every earlier leave, death and stranded-pet number above is too kind.
  - Recall works only outside the dungeon or within 2 tiles of a gold gate (`dungeon`; user).
  - The tome lands at (5626, 688) beside one.
  - The four teleporters and the crimson moongate's menu are as captured (docs/NOTES.md "Getting in
    and out of the Mausoleum").
  - Not known: the gold gates' menus and the ways back up.
- Pet AI is a model: Follow ignores attackers, Guard takes whatever attacks us or the pets once it has closed to
  `GUARD_ENGAGE_R` 2 of the one it goes for (or a caster with us in its reach; since 2026-11-27, "Mount Petram: fixing
  the gaps"), Kill holds
  its target, pets within 3 tiles come along on a recall (ServUO's TeleportPets range [INFERENCE]), and through a
  teleporter also any on Follow within the view (18; user 2026-10-20: on Outlands pets on "All Follow Me" come
  through with Logan while in view). A spoken command reaches the pets within `COMMAND_R` 14 of us only (since
  2026-10-24 [INFERENCE]: in 25 captures a pet 11-13 off was beside us 3 s after "All Follow Me" 9 times of 15, one
  15-17 off 0 of 7; live 18:26:51-18:27:28 GraveRobber at 17 fought on through three); before, every pet heard.
  Patrol ("All Patrol", since 2026-10-18 from the user's demo, docs/NOTES.md "All Patrol"): a location
  cursor, "Target cannot be seen." for a tile out of our sight, the pets run to the tile, attack a monster
  within 3 of it (`PATROL_TAKE_R`) and stay about the spot; "All Guard Me" leaves the target they fight. "All Kill"'s
  cursor takes a monster in our sight within the view (18; the bard skills: `bard.range` 12), since 2026-11-01
  ("Tidal Tomb: one pet fighting alone"). Guard joining the other pet's fight anywhere within 14 of us is the
  Mausoleum's measure; live 2026-11-01 11:53 the phoenix on guard stayed out of the gravebug's fight 14 off for 2 min
  (n = 1, not modelled).
- Purgers against the pets run slower than live: a patrol-pulled purger took 33-42 s to kill in the sim
  (54 % left at 16 s), live 14 s with a Discordance (17:56:01-15). Its disease ticks (21, Logan's live
  number) hit the pets unscaled [INFERENCE]: both make purger fights dearer for the pets than seen.
- The rune tome's charges aren't spent (36 on the trip); the ping-pong above would have emptied it.
- Monster positions and respawns aren't carried across a career's runs: only the runner's memory is.
- The blightmare stands while it has its target in reach and sight and otherwise walks toward it, like every ranged
  monster: a step out of its reach or sight is followed. Live it stood at its spot in both fights (10-19 19:54:40-57 at
  (5243, 684-685), 10-21 18:20:40-18:21:14 at (5242, 685)), and the one time Logan left its reach (18:21:12.7, 10 -> 14
  tiles in 1.3 s) it didn't follow and was out of war mode at 18:21:14.6 [INFERENCE: one sample, 2 s]. Both
  blightmare deaths of the 2026-10-21 batch (seed block 1017) had it walk up to Logan after his steps out of its
  reach or sight (to 2 tiles, and to 1). The tests of that death hold it still (`next_step`), as live. **To fix**: the
  2026-10-22 goal run (docs/NOTES.md "Half the deaths in the simulator") saw it again with `Team.cover`: in seed 2014
  of the holdout block, after Logan's cover steps out of its shot, it stood 2 tiles from him on the tile he had just
  looted from, so the cover reads worse here than it may be live. Wanted: a live blightmare fight where Logan leaves
  its sight and stays near (does it step after him, and how far). **Seen live 2026-10-23 23:30:26-30** (docs/NOTES.md
  "Dead with the pets off guard"): a blightmare awake on Logan, his cover walk ending out of its sight 3 tiles off; it
  stepped after him at once, (5244, 685) -> (5246, 687) in 1.7 s (beside him), then to 2 tiles after his next step,
  and cast from there. So the follow is right at short range; out of reach (10-21 18:21:12.7) it still didn't.
- **The blightmare casts less often here than live at short range**: its `every_s` 3.4; live 2026-10-23 23:30:23-36
  its cast animations (0x6E action 7) came every 0.7-2.3 s with Logan 1-7 tiles off (ten in 13 s; six hits on him and
  three diseases). `sim/fight2330.py` kills fewer than live for it: 3 of 96 seeds before the fix.
- **Blightmares reach Logan 2.7 times an hour here against 0.9 live** ("Parity with the live runs", "Still apart"),
  and per engagement they kill about as live: the simulator's blightmare deaths (14 of 84 in the goal run's baseline,
  9-17 of 38-53 in its batches after the runner's fixes) are likely too many. Unexplained; the follow above is one
  candidate.
- **The runner sees every mobile where the server has it** (the client model is fed the server's packets at once), so
  a refused step into a monster's tile is always a refused shove to it, and it drinks a Total Refresh 6.2 times an hour
  on the level against the live 2.1 ("Shoving and stamina"). Live the model's positions lag and many refusals read as
  walls. Not modelled: packet latency on mobile moves.

## Captures wanted (live, on Logan Wolf)

Each is a normal play session with the proxy capturing as always; tell the coding agent the times.

0. **Two or three monsters on the gravebug at once** (the nightstalker room as on the crawl is ideal,
   barding as usual): the captures have 64 s with two on it and 10 s with three or more, too little to
   check the simulator's piles (docs/NOTES.md "Aggro management").
1. **One creature type at a time**, Peacemaking off, pets on guard: kill 3+ of each of shadowguard,
   nightstalker, shade wolf, banshee, bound soul, vampire. Gives monster swing period and damage per hit
   on pets and on us, and the casters' spell damage and cadence (none could be attributed: 2-4 types
   were usually fighting at once, and monster attack animations are rarely sent).
2. **Aggro range**: pets on "All Stay" out of the way (or stabled), walk toward an idle monster in plain
   sight and stop at 14, 12, 10, 8 and 6 tiles for ~10 s each; 2-3 types. The sim's aggro range 10 is
   inferred from censored data.
3. **Phoenix vs gravebug damage**: "AlaFlambe kill" on one monster with the gravebug on stay, and the
   reverse (428 of the trip's numbers couldn't be attributed).
4. **Damage to us**: let one monster hit us for a while at full hits with potions ready (e.g. open with a
   discord on a lone shade wolf). The trip had only 23 hits on us; the sim's deaths hinge on this number.
5. **Respawn**: clear a room and stay 20+ minutes nearby (one weak candidate, 123 s, on the trip).
6. **The vampire countess, a few more fights** (user offered, 2026-10-13; one more came in
   20261013_173449, cut short by two reds): the copies' hits (whom and how much: the second fight's copy
   reached the phoenix while the bat and the bride hit it too) and her own melee and spells. The
   timing (attempts, one copy at a time, ~11 s, the pet frozen meanwhile) is now from 2 fights.
7. **The rest of the level** (and the way back out): walk every room of the fight level once, and the
   teleporters from it. The sim had 42 spawns from where Logan happened to see monsters (74 across the three
   levels since; the fight level's checked against 37 live visits' sightings on 2026-10-20).
8. If it happens anyway (don't force it): a full stable/claim at home (the pet death and its vet
   resurrection came in 20261014_221341, one try).

Tidal Tomb (since 2026-10-24; one visit so far):

9. **More level 1 visits, barding as usual.** The 68 spawns are from one visit. Logan's damage there came from
   monsters on him, not on the pets, and the simulator gives him a quarter of it.
10. **The golden moongate at the arrival (6652, 2095).** A crimson gate stands on the same tile. Double-click it
    and note which menu opens and its rows. This is the simulated runner's way out.
11. ~~A step back onto level 2's arrival (6943, 2004)~~: walked 2026-10-29, stairs up and down 3 tiles wide (docs/NOTES.md
    "Oxygen, measured"); level 2's refill hop since ("Oxygen: the refill legs").
12. ~~The oxygen past 10 minutes on level 2~~: captured 2026-10-24 (docs/NOTES.md "Oxygen, measured"; its texts, the
    gump's bars and hits are in the scenario since 2026-10-25 and 2026-10-28). The buff icons are still unread.
13. **A dungeon-nest crab fighting alone.** Do pincer crabs emerge from it, and how often? The 8 seen came during
    digs and large swings with several monsters fighting.

The Ossuary (since 2026-10-28; three visits):

14. **The specials not modelled**, one type at a time if possible: the lion warrior's spell parry (how much of a
    phoenix's spell does it stop?), the firebrand's ignite, the embalmer's mixture, and on level 4 the remnant's
    '*gathers remains*', the zephyrs, the desert wind. (The anubite's blight and the hunters' net are modelled since
    2026-10-31.)
15. **Level 3 walked whole**, as Tidal Tomb's level 1 was: 107 spawns from two visits.

## The consort's closed area (2026-10-31)

The runner's closed area round a live vampiric consort's spawn spot (docs/HUNT_LOOP.md) against the simulator's
consort with her bleed (27-32 every 3 s, 15 s, every bite) and her lurk (a respawned one hidden at her spawn until one
of us comes within 3 in her sight; sim/stealth_scan.py and docs/NOTES.md "Maus 3 near-deaths" for the data). Both sides
on this simulator; before = cefbafb's runner.

**Replay** `sim/fight1031.py 1157 1-24` (the 11:57 layout, her hidden at (5243, 633)): Logan within 2 of her spot 24 ->
13 (later walks to guarded tiles), the approach stopped short 0 -> 24, bitten 19 -> 0, her damage and bleed on him
2,564 -> 0, the soul's 168 -> 76, deaths 0 -> 0.

**Batches** (98 runs, `--others --eerie --prior <a copy of the main store taken 2026-10-31 12:53> -- --vet-range 5
--crawl-learn-s 180`; damage on Logan summed over the 98 runs by source; "bleed" is every bleed, hers and the bats'):

| | deaths | pet deaths | damage on Logan /h | banked /h | consort | shade wolf | nightstalker | bleed | her bites out of hiding |
|---|---|---|---|---|---|---|---|---|---|
| default team, seed 17, before | 2 | 1 | 1,184 | 131,451 | 631 | 1,591 | 2,501 | 5,029 | 133 |
| ... after | 5 | 0 | 1,190 | 130,816 | 595 | 1,962 | 2,769 | 4,515 | 130 |
| default team, seed 115, before | 3 | 1 | 1,209 | 131,238 | | | | | |
| ... after | 3 | 1 | 1,179 | 131,037 | 679 | 2,392 | 2,928 | 4,389 | 127 |
| live team (`--team phoenix_incubus`), seed 17, before | 3 | 12 | 1,102 | 124,330 | 428 | 2,036 | 2,442 | 3,969 | 129 |
| ... after | 3 | 14 | 1,162 | 123,402 | 494 | 2,400 | 2,468 | 4,116 | 132 |

Her bites out of hiding count every victim (mostly the pets and other players: a lurker takes the nearest). The live
team's pet deaths (cefbafb's 5 -> 11 on the old simulator) are 12 -> 14 here. **The shade wolf's spot** taken out of
the soft backspawn score altogether (`--set aggro.BACKSPAWN_OFF=("shade wolf",)`, seed 17, against the same build
with it in, the build with the extra state read): the default team deaths 7 -> 7, pet deaths 0 -> 1, banked 130,154 ->
132,021, the wolves' damage on Logan 2,299 -> 2,030; the live team deaths 4 -> 4, pet deaths 4 -> 6, banked 125,547 ->
123,812, the wolves' 1,875 -> 2,342. No difference beyond the noise either way: kept as it was (soft); the user decides.
Noise: the first after-build (an extra guarded state read in each approach) had 7 deaths on the default team, seed 17,
and 7 too with the whole rule switched off (`--set aggro.STEALTH_CLOSED=()`): the timing alone picks which runs die.

## The shadowguard's ensnare (2026-11-03)

Live 23:32:53-33:05 a shadowguard woken on Logan by the walk out ensnared and diseased him twice and he died (docs/NOTES.md
"Ensnared on the walk out"). The simulator's shadowguard had only its spells' numbers. Now `mausoleum.json` specials
"shadowguard" holds an `ensnare` (`World._specials` with `spell`: rolled on its spells' landings only, never its melee):
0.28 of them (41 of the 144 spells after its action 6 that landed on Logan in the store's captures 2026-10-17..11-03),
"You have been ensnared and diseased!" on Logan, Entangle (buff 20, no step) 2.05 s, '*looks violently ill*' over the
victim, and a disease of 4 ticks 21-25 (Logan) / 20-25 (a pet) every 5 s beside any running (`World._disease`). The
pets take it as often (203 live on the pets against Logan's 40, most of its spells being theirs).

`sim/fight2333.py` replays the layout of the leave (Logan at (5242, 709) with both pets, the shadowguard idle at (5244,
652), the elder vampire countess and elder vampire idle on the ledge west, the master reanimator behind; the return
rule fires on the first look; the run ends at home). Its shadowguard casts as live (every 3.7 s, reach 13, its spells
on all of us within 3 of the target, a spell at a pet going to Logan in its reach and sight): the before side woke it
on Logan as live, but the plain walk mostly outran it (deaths 0 of 96). Before (14e7ee8) / the fought leave: under 50
hits 5 / 0 runs, lowest hits median 76 / 100, ensnares on Logan 27 / 2, damage on him 4,322 / 295, the shadowguard
killed 22 / 96 times, the leave 30 / 62 s. Batches on the new model in docs/NOTES.md.

## Maus 3's mini-boss room (2026-11-04)

Live 21:35:33-21:37:10 Logan was left in the room at (5242, 587) and the --go-home run tried the tome there (docs/NOTES.md
"Dead in Maus 3's mini-boss room after a double step back"). The scenario: the room is a second box of `dungeon.boxes`
(5232, 549, 5255, 599; the map's walkable tiles from its arrival), so `World.recall_allowed` refuses a recall there as
the server did, and the reds' walk graph takes the room in through its door; the door strip's teleporters (5244, 612)
and (5243, 587) as observed, (5243, 612) [INFERENCE]. A refused recall in a dungeon now sends the live System line
"Magical travel from inside a dungeon is only possible near golden moongates." (before: RunUO's cliloc 501802, a
guess). There is no custodian in the scenario: `sim/fight2136.py` adds a stand-in from the capture (on its dais at
(5242, 575, 17) throughout, 35-45 on Logan every 10 s within 14; [INFERENCE] its hits and attack kind). Results in
docs/NOTES.md.

## A world save in a replay (2026-11-06)

Live 2026-11-05 23:37:12.39-16.63 a 4.2 s save held a cover walk on Maus 2 and Logan died 20 s later (docs/NOTES.md
"Dead on Maus 2's walk in (2026-11-05 23:37)"). The simulator has no saves (`SimLink.save_t0` stays None), so batches
never meet one. `sim/fight2337.py`'s `SaveLink` gives a replay one, as the capture had it: the save lines on the wire
(so `Link.save_t0` and every `Deadline` see them), the world frozen for its length (no tick, nothing sent; its clock
runs that much behind ours after it), our packets held and answered in order at its end, and a walk sent in it left in
flight until the proxy's 3 s rejection (`proxy.CONFIRM_TIMEOUT_S`), its confirm after the end. On the live layout the
first cover walk arrived 9.8 s in (median, live 10.3 s) on the runner of the day and 6.8 s with `Deadline` counting a
mid-save wait's part only.

## The ocean (2026-12-31)

An in-process server for ocean fishing (`docs/FISHING_AI.md` Phase 1), so the fishing runners (`loop_ocean.OceanLoop`, and the
legacy `loop_fishing.FishingLoop`) can be scored offline. Like `HGWorld` it is a sibling of `World` and sits behind `SimLink`, so the runner reads
live-shaped packets through the real client model.

```
python harness/sim/ocean_run.py --runs 50                          # 50 voyages of 60 minutes: about 85 s
python harness/sim/ocean_run.py --runs 50 --runner legacy          # the same voyages with the runner it is to replace
python harness/sim/ocean_run.py --seed 7 --log run.log             # one voyage with the runner's log
python harness/sim/ocean_run.py --runs 50 --spyglass avarite --net copperhide --tier 6     # another build
python harness/sim/ocean_run.py --runs 50 --cannon-range 30        # NPC ships that fire farther than the 21 tiles measured
python harness/sim/ocean_run.py --runs 50 --hunters 2              # player ships that hunt us, 2 an hour: a stress test
python harness/sim/ocean_run.py --runs 50 --set loop_fishing.NPC_CLEAR_R=40
python harness/sim/ocean_scan.py logs/session_20261231_213615 --from 22:04:45 --to 22:21:19    # live, in the same rates
python harness/test_ocean_sim.py
```

Batches follow `run.py`'s rules: the same guard (each kind counts the other), lag governor and result cache.

**A voyage** starts aboard Prom Night off DTF's dock and ends when the ship is sunk or boarded, Logan dies or goes home from a
dock, or the runner gives up. For the new runner docking puts him ashore beside the Dockmaster, who launches the ship again after
60 s: damaged as she was, the Hold empty. At the guild house he is indoors and has to eject first, and a launched ship waits for his
`[Embark`. A walk on land is a jump that takes its time; recalling and home are not simulated, and nobody attacks him ashore.

**What it has:** the map's water by tile with its two seams (nothing is seen over either, by the Spyglass neither); our ship's steps, turns, collisions, gauges, hotbars, repair
kits and crew repairs; the Spyglass (reach by material, 8 rows, wear, tracking arrow); Fishing Spots and castaways; catches by
spot skill; monsters in the water and aboard, with loot; Logan's hits, potions, bandages and deck walking; NPC ships that wake
near us, chase and fire; passing player ships; Dockmasters. Every number is in `harness/data/sim/ocean.json` with its source,
guesses marked [INFERENCE].

**The far side,** the water south of y 4128, has 108 Fishing Spots and 199 NPC ships besides the 233 and 534 of our side: 1.1 and 2.7
a search against 1.9 and 5.8, by the one trip of five minutes there is. They are placed by chances of their own, so a seed's own side is
what it was without them. Player ships pass and hunt there as often as anywhere [INFERENCE]. `over_the_north_seam` in a batch's sums
counts the voyages that crossed, the crossings and the minutes over there.

**What it lacks:** world saves, captchas, lag, guards, other fishers taking spots, bosses, shore monsters, ramming (never seen).
NPC ships may overlap each other.

**Against live,** an hour at sea:

| | User, 4 captures | Live runner, 4 voyages | Simulated, docked voyages |
|---|---|---|---|
| Hours | 5.97 | 0.86 | 37.9 |
| Spots fished out | 23.6 | 31 | 21.9 |
| Throws | 235 | 309 | 227 |
| Monster spawns | 21.9 | 30 | 21.8 |
| Sea serpents | 15.7 | 23 | 14.9 |
| Hits lost by Logan | 1,480 | 1,780 | 1,550 |
| Hull lost | 2,312 | 2,020 | 1,997 |
| Sails lost | 1,395 | 1,340 | 1,237 |
| Guns lost | 1,570 | 1,680 | 1,293 |
| Spyglass searches | 581 | 598 | 597 |

The simulated column leaves out the 13 of 50 voyages that ended badly. The live runner's spots come faster, from 27 spots in all
and with its launches and most dock trips left out, so that gap isn't settled. Look at differences between two batches on the same
seeds, not at the absolute numbers. 50 voyages give special nets an hour to about 6 %.

**Not known, and it matters:** whether an NPC ship ever tires of a ship it holds against the shore, and what its crew does to
Logan (`crew_dps`, which causes most of the simulated deaths). The count of lost voyages rests on these two. What lost them in the legacy runner, and what it loses since: `docs/FISHING_AI.md` Phase 1.

## Hunting Grounds simulator (2026-11-22)

An in-process server for the Hunting Grounds deer event (docs/research/HUNTING_GROUNDS.md), so the Hunting Grounds
runner (`loop_hg.HGLoop`, unchanged) can be scored offline and compared with the user's live runs (runs 4-8: 144, 146,
126, 134, 150 points, 14-18 trophies a run at 8.0-9.7 points each). It is a sibling of `World`, not an extension:
`sim/hgworld.py` `HGWorld(scenario, seed, permits, walkers=None, followers=False)` has the six members `SimLink` uses
(`player`, `login_packets`, `drain`, `c2s`, `run_until`, `_ev`, `intent`), so the runner sees the live packets
through the real client model, and `hunting_grounds.GroundsLog` reads the same lines and gumps it reads live. The
geometry is the install's map (facet 0: Prevalia and both instances). Every number is in
`harness/data/sim/hunting_grounds.json` (`sim/hgscenario.load()`), measured on Logan Wolf's runs of 2026-11-22.

```
python harness/sim/run_hg.py --runs 12 --permits 2 --seed 1 --jobs 6 -- [loop_hg arguments]
python harness/sim/run_hg.py --permits 1 --seed 5 --log logs/hg_s5.log      # one career with the runner's log
python harness/sim/run_hg.py --runs 12 --json > hg.jsonl                    # every career's summary, then `all`
python harness/test_hg_sim.py                                              # the world's tests (~2 s)
```

`run_hg.run_once(seed, permits, extra_args, followers=False) -> dict` runs one career: the character by the
Prevalia bank with `permits` permits, the runner (`--human off --seed <seed> --memory <temp db>` unless given) until
it returns ("done"), raises `agent_link.Abort` ("aborted") or anything else ("crashed"), or passes 600 s + 1500 s a
permit of game time ("timeout"). Each row lists the sessions' scores; `all:` gives the score per permit (its sd, min,
max), trophies per session, points per trophy, points lost, shots, the kill rate, the outcomes by the deer's mood at
the shot, the refusals by text, violations, steps faster than the pace (`fast_steps`) and wall seconds per session.

**Modelled**

- **Town**: the permit stack (graphic 63999, "hunting permit : N" on a click), the Hunting Official at (1600, 1530)
  and his menu (the live gump 515811277); "Enter Hunting Grounds" within 3 tiles spends a permit and lands us at the next
  instance's entry (east and west alternate from a seeded start), with "\*You now have 15 minutes in this realm\*" over
  our head. Followers out: the live refusal line.
- **Session**: the 10- and 5-minute lines at 300 and 600 s, the expiry at `session_s` (900) over our head, held
  trophies lost, out to one of the four live eject tiles, hidden (the forum post); the exit moongate (graphic 3948 hue
  1196) ends it on a step; the wind's line every 30 s, one octant either way (§2: "each change moves one octant").
- **Hotbar** (4100931131): closed and re-sent every 5 s in the live layout (`hotbar_full` / `hotbar_empty`): the text
  table deduplicated (`hgworld.intern`), one text entry per held trophy, the weapon's art before the Shoot button.
  Buttons: 1 Carve (the nearest corpse within 2), 2 Hide, 3 Track, 4 Shoot (a cursor, "Select a target to fire at.").
- **Warden** (3914586893, the live template with the held points, score and time left): "Turn in Trophies and
  Resupply" adds the held points, refills 15 ammo, sends the turn-in line and "<weapon> unlocked!" for each tier passed
  (3/6/9/12 trophies; tiers reset each run).
- **Hide** (skill 21 or the hotbar): always hidden (self 0x20 flag 0x80); refused within 5 s of a hide or 3 s of a
  carve. A running step, a shot or a step onto a deer reveals; walking hidden is unlimited.
- **Shoot** (a double-click on a buck or the cursor): refusals as live (stationary 2 s, 7 s cooldown, the tier's
  Chebyshev range, 5 held, not a deer); one ammo; reveals; scares deer within 6 of the target at 0.5; hindered (steps
  denied) until it lands 1.29-1.75 s later; hit by the target's mood (`hit`), graze by the tier; a kill: the felled line,
  its death and corpse ("an animal corpse", gone after 30 s), "You are no longer hindered." 0.2 s later; a graze:
  "\*grazed\*" and 20 s of flight; a miss: it flees.
- **Carve** (a double-click on the corpse, skill 19, the hotbar): within 2 tiles, from 3.2-4.2 s after the kill, at most
  5 held; the trophy line over our head, 0.8 s hindered.
- **Deer**: per instance, each `density_by_band` band's per-1000 count over its area (the last band to the south
  edge, about 77 deer) on walkable tiles, points from `points_by_band` at the spawn depth, body 234 "N point buck".
  Moods by `hazard_per_s` (per second, by our hidden state and Chebyshev distance), drawn every 0.5 s, times 1.3 / 1.15
  when the buck is directly / one octant downwind (`hunting_grounds.downwind`); fleeing -> nervous -> calm after
  `calm_after_s` without sensing us (visible within 20, hidden within 10). Movement in bursts at the measured rates
  (calm 5.55, nervous 10.79 tiles a 5 s; fleeing 0.17 s a step away from us). Labels "(calm)" etc. every 4-6 s in
  view, "\*flees\*" / "\*looks nervous\*" on the change. Respawn 30-90 s later out of view. Deer over 40 tiles from us
  stand still (speed).
- **Metrics** (`HGWorld.metrics`): runs, sessions (score, trophies, held lost, end, shots, kills, the kills' depth,
  the deepest point), scores, trophies, points lost (expiry / gate), shots and outcomes by mood, refusals by text,
  permits left, steps, hides, carves, turn-ins, and violations: war mode, attack, any speech, spells, context menus.

**[INFERENCE]** (the live server never showed these): the no-permit refusal "You need a Hunting Permit to enter."; the
out-of-ammo line; Track's line, its cooldown line, and no location given; the Carve button with no corpse in reach;
"That is too far away." (cliloc 500446) for an NPC or corpse out of reach; the order of the shot's refusals; no line of
sight check (none of 64 live shot attempts was refused for sight); the target's mood held during the flight (live calm
shots hit 84 %, no room for the visible flee hazard over 1.5 s); the miss's and graze's unhinder line; the hotbar's trophy
art for 2/4/6/14 points (63990 + points/2 fits 8/10/12), the weapon art's spot for the Hunting Bow and Rifle, the
pressed button art, the wind arrow's art; the deer's walk step (0.4 s), burst length (2-7), heading noise, the 12-tile
home tether; the east exit moongate (by the 312-tile shift); respawn times; where the exit moongate puts us (the
expiry's eject tiles) and that we arrive there visible.

Batch of 2026-11-22 (runner with the instance and roam fixes, `--runs 12 --permits 2 --seed 1`): all 12 careers done,
24 sessions scored 92-174, **139.6 a permit** (sd 22.9), 17.2 trophies at 8.11 points, nothing lost, 23.7 shots a
session, 72.7 % kills per shot (all at calm bucks: 413 kills, 94 grazes, 61 misses), no violations, no step faster
than its pace. Live runs 4-8: 126-150 (mean 140), 14-18 trophies at 8.0-9.7 points, 78 % kills per shot in run 4. The
runner's only refusals were 317 early carves (it tries 3.4 s after the kill; the server allows 3.2-4.2 s). A session
takes about 4.5 s of wall time (12 two-permit careers in 13 s on 12 workers).

**Tuning batches (2026-11-22 night).** The runner's carve was set 3.9 s after the kill for these. `--runs 12 --permits 2
--seed 100`, 24 sessions each, `--human off` unless noted:

| Variant | Points a run | Trophies | Points a trophy |
|---|---|---|---|
| Default (stalk unsettled bucks, run while roaming, the plan's minimum of 6 points) | 149.2 | 18.2 | 8.22 |
| `--no-stalk-unsettled` | 134.7 | | |
| `--roam stealth` | 133.8 | | |
| `--min-points 8` | 145.7 | 16.4 | 8.9 |
| `--min-points 4` | 145.2 | 19.2 | 7.56 |
| Default, `--human normal` (live pacing) | 130.8 | 16.0 | 8.17 |
| `--human normal --min-points 8` | 129.2 | | |
| `--human normal --min-points 10` | 102.7 | | |

At live pacing over 72 sessions (`--runs 24 --permits 3 --seed 300`):
- the default scored **129.9 a run** (sd 22.3), 15.7 trophies at 8.27 points;
- `--no-stalk-unsettled` scored 121.6.

So the defaults stand. With live pacing the runner is expected at about 130 against the user's 140. Human-speed
reactions cost it about 19 points. Without them it scores 149.

**Hidden roaming (2026-11-23, after the first live run).** The user saw the runner run visible in the zone and break a
fresh hide by running. In the live events (session `20261123_101257`, 10:14-10:24), 24 of 44 hides were followed
within a second by a running step from the roam. The next stalk then waited out the 5 s hide cooldown, standing
visible 17-18 tiles from a buck, which bolted.

The old `--roam stealth` only walked; it never hid first. Now, in the zone, the roam hides first and walks hidden. While
the hide cools down it stands still if a deer is in view, else runs until the hide is ready. Hidden within 25 tiles
outside the zone, it walks back in.

| Live pacing (`--runs 24 --permits 3 --seed 300`, 72 sessions) | Points a run |
|---|---|
| `--roam run` | 129.2 |
| `--roam stealth`, now the default | **137.2-137.7** |

Hides broken by a running step within 1 s, three simulated runs: 13, 11 and 22 before; 0, 0 and 3 after.

`others_flee_per_s` (other hunters spooking deer, unmeasured, 0) is the sim's biggest unknown. 0.02 cost the runner
about 10 points and 0.04 about 45 (three careers each). A live run will say which is right.

**`--min-points 8` again (2026-11-26, user request).** Retested with the runner of 2026-11-25: hidden flag read from
the server, shot wait across world saves, mood clicks, switching to a better calm buck in range. Live pacing,
`--runs 24 --permits 3 --seed 300 -- --human normal`, 72 sessions each:

| Variant | Points a run (sd) | Trophies | Points a trophy | Shots |
|---|---|---|---|---|
| Default (the plan's minimum, 6 in the deep bands) | **137.5** (25.4) | 16.6 | 8.28 | 23.6 |
| `--min-points 8` | 126.1 (28.6) | 13.9 | 9.05 | 20.3 |

The 8-point minimum loses 11.4 a run and scores lower in 19 of the 24 careers on the same seeds. Points per trophy
rise by 0.8, but 2.7 fewer trophies a run more than cancel that. Most of the run goes into finding a calm buck, so
passing up 6-pointers leaves trophy slots empty. The default stands. As in the 2026-11-22 batches, the override
applies only while the plan can still fill every free slot (`hunting_grounds.status`); after that, any buck at or
above the plan's own minimum counts.

## Maus 2 (2026-12-05)

User 2026-12-05: "Let's do what's needed to make the runner able to do level 2", then "Just hunt the whole floor and
use that data to improve the runner and simulator". The facts are in docs/NOTES.md "Maus 2 as a hunt level"; the
runner's leave in docs/HUNT_LOOP.md "Down as well as up, and gates on both levels".

- **The level** (`runner.levels` "2", `run.py --level 2`): in by the first three teleporters, the hunt from (5507, 693);
  `area` the whole floor, x 5320-5550, y 550-770; out by the easier of Maus 2's own crimson gate (5371, 748) and Maus
  3's (5203, 703) on down through (5522, 637). Level "1" too (Maus 1: the arrival, its gold gate), which the
  2026-10-27 runs had set by hand.
- **The east room's spawns**, from 42 captures (5.8 h on Maus 2, 267 passes of the walk in): per type the most first
  seen in one pass (calamity 6, abomination 4, insane reanimator, devourer beetle, reanimator zealot and eldritch
  experiment 2 each: all of them up, before other players thin them [INFERENCE]), each at the densest cluster of its
  type's idle first sightings more than 8 tiles from the ones before. 18 spawns replace the 7 single first sightings of
  2026-10-13. One spawn per 8-tile cluster of all 1,461 sightings (the Ossuary's rule) would give 44, against about 6
  monsters first seen in a pass on average: monsters wander, and 5.8 h of passes add up every tile they stood on.
- **The west complex's spawns**: every first sighting of the user's one walk through it (3.5 min, 2026-10-28), one spawn
  each, as the Mausoleum's first spawns were made: 20, eight of them types new to the scenario. Their wiki stats were
  added to `mausoleum_kb.json` (`kb_scan.py --location "The Mausoleum"`, bodies from the capture). Most of the level's
  simulated kills come from here, so the numbers below rest on 3.5 minutes of looking: the first live runs are the
  calibration.
- **Gates**: Maus 2's crimson gate (its menu as Maus 3's) and its death gate (the ghost's, [INFERENCE]) are in
  `gates` and `death_gates`.

**Batches**: 48 runs each, seed 1, 8 careers, 30 game minutes from home, `--team phoenix_incubus --others --eerie
--prior` the live store, `-- --vet-range 5 --crawl-learn-s 180`. The first two rows ran before the west complex had
spawns; the one-gate rows had the level's `leave_gates` cut to that gate (and no `leave_via` for the west one).

| Maus 2 | kills / h | banked / game h | runs with a death | with a pet death | with a pet left behind | damage on Logan / h | the leave's walk (median steps, s) |
|---|---|---|---|---|---|---|---|
| no west spawns, Maus 3's gate only | 16.0 | 13,829 | 0 | 0 | 3 | 39 | 443, 136 |
| no west spawns, the east room only (`--crawl-avoid 5300 550 5474 770`) | 105.1 | 84,994 | 1 | 0 | 8 | 331 | 105, 58 |
| Maus 3's gate only | 92.4 | 59,738 | 0 | 0 | 5 | 297 | 362, 136 |
| its own west gate only | 91.2 | 58,563 | 0 | 0 | 0 | 201 | 91, 46 |
| **both gates, the easier (the command)** | 92.9 | 61,945 | 0 | 0 | 1 | 242 | 89, 42 |

- With both gates, 54 of the batch's 66 leaves took Maus 2's own gate, from the west complex (e.g. "the easiest of 2
  (39 steps; (5203, 703) 333)"), and 12 went down from the east room ("88 steps +20 danger; (5371, 748) 293"). With
  Maus 3's gate only, two runs ended at (5522, 637), 360 steps from the west complex: "the pets aren't within 3 tiles of
  us after 20 s; not going on without them".
- With the west empty the crawl left the east room within a minute or two of "no target", for the awake calamities'
  reach ("keeping out of the reach of the awake calamity", 291 times in 48 runs). It spent the run in empty zones.
- The east room alone's one death was at (5506, 664): a calamity's crossfire with 4 attackers, the place of the live
  death of 2026-11-05.
- **Maus 3 with the new Maus 2 spawns** (its walk in crosses the east room; the default level, the same batch
  arguments): edb7425 against the change, kills an hour 126.6 -> 129.6, banked 137,183 -> 135,561, runs with a death
  3 -> 3, with a pet death 3 -> 2, aborted 5 -> 7 (the deaths, and the return rule's loot-home leave ending the run
  1 -> 4).
- Maus 2 banks about half Maus 3's hour in the simulator: the west's types are worth 337-842 gold each on the wiki.

### Maus 2: the west complex from the runner's live run (2026-12-05 evening)

User, after the shift: "That's enough level 2 runs, still need to use the new data to improve simulator?" The runner's
west-complex run (hunt-20261205-163346-de01, `--crawl-avoid 5476 600 5550 730`, capture 20261204_220934) spent 0.95 h
on Maus 2 from 16:34 to 17:33. Logan came within 12 tiles of every tile of the west floor. The team was an eldritch
drake and TopsBluebie; the simulator has neither, so the batch below runs AlaFlambe and Bussin (`--team
phoenix_incubus`).
- **Spawns**: the 20 one-walk spawns became 43, by the Ossuary's rule over that run's and the 2026-10-28 walk's idle
  first sightings west of x 5476: each more than 8 tiles from every spawn of its type, the earliest kept.
- **Types**: seven more went into `mausoleum_kb.json`, from the wiki with bodies from the capture: the reanimated
  archer, gladiator, healer and pirate, the flesh hound, the imp and the carrion beetle.
- **Against live**: 48 runs, the shift's command with the `--crawl-avoid` box. The other arguments are as the batches
  above.

| per hour on the level | live (0.95 h) | simulated (24.7 h) |
|---|---|---|
| kills | 127 | 124 |
| monsters met, all types | 190 | 166 |
| hunchbacks | 22.1 | 15.6 |
| shamblers | 21.1 | 28.9 |
| reanimators | 16.9 | 21.0 |
| reanimated warriors | 15.8 | 11.1 |
| reanimator rectors | 14.8 | 8.1 |
| reanimated archers | 11.6 | 8.3 |
| reanimated gladiators | 10.5 | 5.7 |
| reanimated knights | 9.5 | 5.7 |
| calamities | 8.4 | 8.2 |

- The common types come within 0.5-1.4x of live. Those seen 1-4 times live are off by up to 4x either way (the imp
  2.0x, the carrion beetle 4.4x, the corpsebride 0.3x); one hour holds too few of them to fit. Not tuned further.
- The batch: no death, 72,946 gp banked a game hour, the leave's walk 109 steps (65 s) median, 2 runs with a pet left
  behind. Live that run: no death; 3 of 4 west-gate leaves went through. The fourth refused the click from a floor
  below and was fixed (docs/HUNT_LOOP.md "Beside it a floor below").
- **Open**: the live team's species (an eldritch drake, TopsBluebie), and Maus 2's reds. Live, five reds killed Logan
  in the corridor at y 657 on the first run (docs/NOTES.md "Maus 2 as a hunt level"); the simulator's red rates are
  Maus 3's.

## Maus 3: the patrol at a purger's neighbours (2026-12-13)

Live 2026-12-13 00:03-00:09 on Maus 3 the crawl walked away from two corpse purgers and four bound souls, and called
the pets off a master reanimator they were casting at (docs/NOTES.md "Maus 3: the patrol walked away from two corpse
purgers and their bound souls", "Maus 3: the pets called off a master reanimator they fought"; the rules in
docs/HUNT_LOOP.md "Pets"; the decision in docs/PLAN.md "Patrol at a purger's neighbours").

```
python harness/sim/fight0337.py [0337|0409|0848] 1-24 [--log] [--minutes M] [--set MODULE.NAME=VALUE] [--harness DIR]
```

- **The replays** (`sim/fight0337.py`, the live team and command, each monster where the capture had it, no respawns;
  24 seeds, 4 game minutes; "away": a patrol leg to a waypoint 20+ off the cluster's middle before it is cleared):

  | case | runner | cluster killed | seeds with a leg away | deaths | damage on Logan a seed |
  |---|---|---|---|---|---|
  | 0337: 2 purgers, 4 souls | bc3bbdf | 0 / 144 | 24 | 0 | 0 |
  | 0337 | the change | 143 / 144 | 3 | 0 | 39 |
  | 0409: 1 purger, 4 souls | bc3bbdf | 0 / 120 | 24 | 0 | 0 |
  | 0409 | the change | 120 / 120 | 9 | 0 | 52 |
  | 0848: the awake reanimator, passed over | bc3bbdf | 23 / 24 | 24 ('All Follow Me' in each) | 0 | 0 |
  | 0848 | the change | 24 / 24 | 0 | 0 | 4 |

  The 0409 legs away left a bound soul passed over for "it can't see us" behind a wall; the patrol came back to it.
- **Batches** (`--runs 98 --careers 14 --seed 17|1001 --others --eerie --prior` a copy of the main store `--team
  phoenix_incubus --json -- --vet-range 5 --crawl-learn-s 180`, Logan's chain of 2026-12-12 on both sides; bc3bbdf with
  the `walk_aways` count added against the change; two blocks per row, "seed 17 / seed 1001"):

  | runner | kills / h | banked / h | runs with a death (Maus 2 walk in + Maus 3) | damage on Logan / h | walk-aways / h | 'All Patrol' / h |
  |---|---|---|---|---|---|---|
  | bc3bbdf | 126.1 / 125.9 | 128,312 / 128,588 | 14 / 14 (23 + 5) | 1,120 / 1,115 | 31.8 / 31.0 | 20.6 / 19.8 |
  | `PATROL_EYES_W` 3.5 (seed 17 only) | 131.3 | 130,800 | 14 | 1,039 | 22.3 | 26.3 |
  | **the change** (`PATROL_EYES_W` 9; 99 gave the same seed 17 batch) | 136.6 / 136.4 | 135,132 / 135,355 | 13 / 9 (20 + 2) | 928 / 949 | 20.8 / 20.2 | 29.2 / 28.4 |
  | ... with `crawl.LEFT_STAY` (off) | 135.0 / 134.2 | 134,311 / 131,940 | 11 / 10 | 1,032 / 984 | 9.9 / 11.5 | 28.9 / 27.8 |

  No pet death in either Maus 3 arm (1 run before in seed 1001). Tidal Tomb level 2 (`--scenario tidal_tomb --level 2
  --runs 96 --seed 1 --team phoenix_incubus`), bc3bbdf against the change: kills/h 164.3 -> 165.1, banked/h 140,217 ->
  145,975, runs with a death 7 -> 4, runs with a pet death 5 -> 2, damage on Logan 650 -> 516 an hour.
- **Open**: most of the Maus 3 batch's deaths are on Maus 2's walk in (x 5492-5520), nearly all a calamity's spells
  (11-12 of 14 a block before, 9-11 after): not this change, not looked into.

## Weekly status: the Challenger and Sanctuary dungeons (2026-12-14)

Each Friday night reset one core dungeon becomes the week's Challenger dungeon and one its Sanctuary dungeon
(knowledge #12657, #16459). The server says so over the player on every entry: "You are entering a challenger
dungeon." on all six Mount Petram entries of 2026-12-13/14 (capture 20261213_201000), "You are entering a sanctuary
dungeon." on all five Ossuary entries of 2026-11-06 (20261106_221216); no line on the same days' Ossuary, Shadowspire
and Cavernam entries. **Since 2026-12-18 every scenario's data is a normal week's**, whatever week its captures were
(before, each scenario was "one kind of week": Cavernam's an `upscale` block of its Challenger calibration, the rest
normal, and the nightly review dropped every stretch of another week).

- **`load(name, week=...)` / `run.py --week normal|challenger|sanctuary`** (`scenario.WEEKS`; default normal): the
  week's factors over a normal week's. Challenger: hits x 1.5, gold x 1.6 (Cavernam's 2026-10-31 week, Mount Petram's
  2026-12-14 agreeing), melee x 1.7 (every source: capture, `melee_observed`, the wiki's), spells x 1.3 (`spell_x`: the
  wiki's spell damage, a `ranged_observed` cast and a shock; measured on Mount Petram's witch harpies: the pets' median
  16 -> 21-24, Logan 23-26 -> 22-35 median ~30; "Mount Petram: the witch harpy's burst" above), a measured shot of an
  `ai` "ranged" type x 1.7 (`melee_x`), every special's damage numbers x 1.5 (`special_x`, `scenario.scale_special`:
  the keys in `SPECIAL_DAMAGE` at any depth; Mount Petram's amber shards, broodguard wave and the 12-14 special each
  ~1.5 [INFERENCE: every special's]). Sanctuary: gold x 0.65 (the Ossuary's 2026-11-06 corpses). Test:
  `test_sim.test_week_status`.
- **`calibrate.py` normalizes each capture by its week** (`calibration.weeks` {tag: week}; a tag not there is a normal
  week's): the monsters' damage on us and the pets / `melee_x` (`damage_ranged_sole` / `spell_x`), the damage they take
  to die and the kill time / `hits_x`, corpse gold / `gold_x`; our damage rate, movement, aggro, pets and player as
  seen. `source.captures[].week` says each capture's week. `--raw --out F` writes the numbers as seen (measuring a week's
  factors). A value measured by hand for an override block in another week is divided by the factor the same way
  (Cavernam's 10-31 `melee_observed` / 1.7 and its specials / 1.5). `run.py --compare` rescales a trip's gold from its
  `week` to the runs'. Test: `test_sim.test_calibrate_week_normalized`.
- **Mount Petram's Challenger week agrees** (the first nightly review, 2026-12-14, capture 20261213_201000 calibrated
  alone): hits taken to kill over the wiki's, median 1.50 over 32 types; corpse gold over the wiki's, median 1.66 over
  29 types. **Not known:** the reset's hour; the spell factor beyond the harpy's (`spell_x` 1.3 is its).
- **The nightly review** (docs/NOTES.md "Nightly sim review") reads each stretch's week from these lines; a stretch of
  any known week feeds the scenario's data (its tag in `calibration.tags`, a challenger or sanctuary one also in
  `calibration.weeks`), and its batches run with `--week` that week. `calibration.tag_boxes` (2026-12-17, Cavernam
  level 4's normal-week capture) is gone with the normalization.

## The Ossuary: the executioner's execution on Logan (2026-12-13)

Live 2026-12-13 17:59:49-18:00:05 on the Ossuary's level 2 an ossuarian executioner stood beside Logan through a vet
channel, a potion and a Provocation's cursor; two executions (-46, -50) and their bleeds killed him (docs/NOTES.md "The
Ossuary: dead to an executioner's executions, level 2"; the rules in docs/HUNT_LOOP.md "Pets": "A telegraphed melee
special", "Off the tank").

- **The scenario** (`ossuary.json`, the executioner's `execution` burst): `damage_player` 36-50 (median 42; live 36,
  38, 46, 50), the bleed's `tick_player` 10-13; `still`: the executioner holds its tile through the 2.01 s wind-up
  (`World` roots it till the hit; none of 67 live wind-ups moved), so a step 2 off it before the hit is missed, as live
  twice; `count` "execution": run.py's summary has its hits and damage on us and on the pets.
- **The replay** (`sim/fight1800.py`: the live team and command, each of ours and theirs on its capture tile at
  17:59:49.34, the first wind-up 0.86 s in as live, the executioner held on Logan as live, the step off the tank just
  made; 24 seeds, 25 s). Before: the runner at 091fe46 with this simulator (`--harness` a snapshot):

  | runner | deaths | lowest hits (median, min) | damage on Logan | executions on Logan | wind-ups with him within 1 | s within 1 of it (mean) | steps out |
  |---|---|---|---|---|---|---|---|
  | 091fe46 | 0 | 51, 6 | 3,237 | 29 (790 hits, bleeds 1,247) | 40 of 53 | 10.2 | 0 |
  | the change | 0 | 75, 52 | 1,496 | 0 | 57 of 67 | 11.5 | 60 |

  Not reproduced: the death. The replay's executions land 24-33 on him (the Song of Discordance and the Codex's
  patient resistance on the scenario's 36-50), live 46 and 50. The executioner follows him after each step (it is on
  him) and swings on (its melee 829 -> 1,284): `Team.spacing` mid-channel finds no tile here, every one within 4 of the
  pets is in the awake slinger's shot (the cover's rule), so the seconds beside it don't drop.
- **Batches** (16 runs each; before: 091fe46 with this simulator; per hour on the level; Ossuary level 2: `--scenario
  ossuary --runs 16 --team phoenix_incubus --prior` the main store `--area 5581 1225 5689 1363 -- --vet-range 5
  --crawl-learn-s 180 --enter-via 1205 2816 --enter-via 5786 1327 --leave-gate 5672 1277`, two blocks, seed 1 / 101):

  | batch | runner | runs with a death | deaths / h | executions on Logan / h | damage on Logan / h | gold looted / h | kills / h | wind-up steps |
  |---|---|---|---|---|---|---|---|---|
  | Ossuary 2, seed 1 | 091fe46 | 0 | 0 | 0 | 311 | 86,804 | 192.9 | 0 |
  | Ossuary 2, seed 1 | the change | 0 | 0 | 0 | 349 | 86,282 | 195.4 | 2 |
  | Ossuary 2, seed 101 | 091fe46 | 1 | 0.12 | 0 | 397 | 84,445 | 184.7 | 0 |
  | Ossuary 2, seed 101 | the change | 0 | 0 | 0 | 347 | 80,441 | 180.5 | 1 |
  | Maus 3 (`--runs 16`) | 091fe46 | 1 | 0.15 | 0 | 1,648 | 165,221 | 171.3 | 0 |
  | Maus 3 | the change | 1 | 0.14 | 0 | 1,593 | 169,022 | 174.7 | 0 |
  | Tidal Tomb 1 (`--scenario tidal_tomb --runs 16`) | 091fe46 | 0 | 0 | 0 | 408 | 99,844 | 274.7 | 0 |
  | Tidal Tomb 1 | the change | 0 | 0 | 0 | 412 | 99,217 | 273.0 | 0 |

  The level 2 batches put no execution on Logan either way (their executioners fight the pets: 39-69 on the pets a
  block), so they show only that the change costs nothing; the steps off the tank were 1,321 and 1,333 a block (seed 1).

## The Ossuary: level 3 against Maus 3 (2026-12-14)

User 2026-12-14 (a goal): "improve the hunt runner so it can crawl Ossuary level 3 with deaths at parity with or fewer
than Mausoleum level 3", judged in the simulator on 8 seed blocks of 20 runs a dungeon, Maus 3 not to regress, at most
10 change-and-measure cycles. Met in the first cycle: Ossuary level 3 **54 -> 14** runs with a death of 160, Maus 3
**33 -> 21** on the same blocks. The runner's rules are in docs/HUNT_LOOP.md ("Held by the pets, but not from a disease
shooter", "A target-centred hit with no radius", `--crawl-avoid`), the decisions in docs/PLAN.md "Ossuary level 3 at
Maus 3's deaths".

- **The measurement** (both dungeons, the same runner; from the repo root):

  ```
  for s in 2001 2101 2201 2301 2401 2501 2601 2701; do
    python harness/sim/run.py --scenario <ossuary|mausoleum> --level 3 --runs 20 --seed $s --careers 4 --jobs 4 \
      --team phoenix_incubus --prior <main checkout>/harness/data/harness.db --json -- --vet-range 5 --crawl-learn-s 180
  done
  ```

  30 game minutes a run from home, careers of 5 runs on one store, the live team (AlaFlambe, Bussin), no other players
  or reds on either side. Deaths: the sum of the summaries' `deaths` (no run had two). A batch repeats exactly: block
  2001 run twice gave the same 20 rows, and Maus 3 with `--set tamer.COVER_HURT_FREE=False` gave the baseline's 33
  block for block. Every rule and setting below was chosen on other blocks (3001, 3101, ... 3701: "the trial blocks"),
  so the judged ones weren't tuned on.
- **Baseline** (1fe28fe, the judged blocks):

  | | runs with a death | deaths / game h | where | kills / h | banked / game h | damage on Logan / h | runs with a pet death |
  |---|---|---|---|---|---|---|---|
  | Ossuary level 3 | 54 of 160 | 0.70 | the two-layer room 36, level 2's walk in 8, level 1 1, elsewhere on level 3 9 | 137 | 77,507 | 1,256 | 59 |
  | Maus 3 | 33 of 160 | 0.47 | Maus 2's walk in 29 (the calamities at x 5500-5512, y 647-675), Maus 3 4 | 162 | 146,367 | 1,111 | 0 |

  Maus 3's 33 of 160 is above the 9-14 of 98 of the 2026-12-13 batches, which ran with `--others --eerie` and careers
  of 7 runs; the walk in through Maus 2's six calamities is most of it either way, as noted open then.
- **What killed the Ossuary runs**, from the logs, traces of single runs and the deaths' readouts:
  1. **The two-layer room** (36): as on 2026-11-15, a monster on Logan's floor with the pets under or over it, the
     hierarchs' fire from the other floor; "keeping off the tank" and the cover taking turns on the ramp.
  2. **Level 2's walk in** (8): the plain walk of its 174 route steps ("attacked on the way in; the pets guard", then
     on) into the hunters', lion warriors' and lich magi's packs at (5637-5645, 1291-1320), netted, dead in 6-15 s.
  3. **The leave from the far rooms.** The floor is 401 route steps deep (11 zones) and its one gate is 130 steps from
     the arrival. A time-up leave from the north-east fought its way 10 minutes (`loop_hunt.GATE_FOUGHT_S` 600), then
     walked the rest through the north-west room: on the trial blocks 41 of 138 time-up leaves stopped short there
     and 9 of those died; none of the 97 that arrived fought did.
  4. **The pillared hall north of the arrival** (x 5645-5662, y 1078-1093: two hierarchs, two phantasms, two lich
     magi), the way to everything once the room is closed. Every death there came from full hits in 5-7 s: a
     hierarch's spell, then its channel's six ticks, with 3-4 casters aiming at Logan a tile from pets at 94-100 %
     while the runner logged "The pets are fighting a phantasm". The cover held him by the pets (`COVER_NEAR_PETS`),
     and in one traced run (block 3101 seed 3109) both hierarchs channelled at AlaFlambe on Logan's own tile: 12 ticks
     on him in 2.2 s.
  5. Of the shy monsters' wakes 24 % took Logan (hierarch 227 of 941), 70 % of those in a near tie (a pet within a
     tile of his distance: `World._nearest_pick`), as the live wakes do (docs/NOTES.md "Shooters' and casters' first
     target"). Not changed.
- **The level's command** (`ossuary.json` `runner`: `fight_via`, `crawl_avoid`, `crawl_zones`, each with its note;
  `run.runner_args` adds `--crawl-zones`, `scenario.select_level` takes a level's own `crawl_avoid` and `crawl_zones`;
  levels 2 and 4 as before): `--fight-via 5683 1363` (level 2 fought through), `--crawl-avoid 5618 1114 5640 1142`
  (the two-layer room), `--crawl-zones 3` (the hunt within 120 route steps of the arrival: the hall north of it, the
  central hall, the rooms east). docs/OVERSEER.md §5 and the `ossuary-shift` skill have it for a live run.
- **The runner** (tamer.py, each with a switch):
  - `COVER_HURT_FREE`: below --heal-at with a hit on us within 5 s the cover goes to any tile out of the shot, not
    only one within --vet-range - 1 of the pets ("under fire at N/M: not held by the pets"). The bound came from the
    live death of 2026-11-05 23:37 (three covers 20 tiles from the pets); on that layout (`sim/fight2337.py`, 96
    seeds) without -> with: deaths 1 -> 0, runs under 20 hits 25 -> 1, the farthest from the pets 4 -> 9 (median),
    `--late` 0 -> 0 deaths.
  - `TARGET_TILE`: a target-centred hit with no radius lands on its target's own tile; each live pet within the
    reach of an awake one (the hierarch 12) is a zone of 1 and the stand-off steps off it.
- **The simulator**: a death's readout (`death_causes`) has `bystander_15s`, the damage of hits aimed at another of
  ours, and each hit's last field says whether Logan was the hitter's target. Nothing else changed in it.
- **Trials** (the trial blocks, 160 runs each unless said; runs with a death):

  | | runs with a death | banked / game h | note |
  |---|---|---|---|
  | 1fe28fe (60 runs) | 21 | 79,902 | |
  | `--fight-via 5683 1363` (60) | 19 | 77,832 | no death on level 2's walk in |
  | `--crawl-avoid` the room (60) | 8 | 105,382 | 3 on level 2's walk in |
  | both (160) | 20 | 114,336 | 9 on a time-up leave stopped short |
  | ... `--crawl-zones 2` / `3` / `4` (with `TARGET_TILE`) | 20 / 14 / 16 | 109,015 / 120,724 / 122,443 | |
  | ... 3 zones, `COVER_HURT_FREE` (the command and both rules) | **11** | 122,791 | 35 runs with a pet death (30 before) |
  | ... no zone cap, both rules | 22 | 111,072 | the cap is what the leave needs |
  | dropped: `GATE_FOUGHT_S` 1800 | 15-17 | 93,549-97,824 | 21-26 runs ended "not there after 1200 s of fighting", Logan left on the level |
  | dropped: `COVER_NEAR_PETS` off | 16 | 95,558 | runs with a pet death 33 -> 67 |
  | dropped: the hierarch among `aggro.SHOOTERS` | 10 | 122,207 | runs with a pet death 62 |
  | Maus 3, 1fe28fe -> both rules | 47 -> 36 | 146,011 -> 147,104 | 386 covers under fire |

- **Result** (the judged blocks, cycle 1):

  | | runs with a death | deaths / game h | where | kills / h | banked / game h | damage on Logan / h | runs with a pet death |
  |---|---|---|---|---|---|---|---|
  | Ossuary level 3 | **14** of 160 | 0.15 | the pillared hall 4, the rooms north of it 6, the north-west room 1, the two-layer room 1 (a target in it approached from the walkway), level 1 2 | 178 | 123,285 | 926 | 35 |
  | Maus 3 | **21** of 160 | 0.28 | Maus 2's walk in 18, Maus 3 3 | 162 | 147,942 | 1,117 | 5 |
  | Ossuary level 3 without `TARGET_TILE` | 22 | | | 177 | 116,821 | 1,023 | 33 |
  | Ossuary level 3 without `COVER_HURT_FREE` | 22 | | | 177 | 116,266 | 978 | 32 |
  | Maus 3 without `COVER_HURT_FREE` | 33 | | (the baseline's rows) | 162 | 146,367 | 1,111 | 0 |

  No run ended with Logan left on level 3 (before: 8 "overall timeout" on the leave); 3 Ossuary runs still end on level
  1's ramp ("the pets aren't within 3 tiles of us after 20 s", as before). A batch's spread is about 4 runs with a
  death, so 14 against 21 is a margin of one to two spreads; on the trial blocks the same code gave 11 against 36.
- **Open**:
  - **Counted on the level alone** Maus 3 is 3 deaths in 160 runs and Ossuary level 3 is 12: the parity above is
    whole runs, and most of Maus 3's are its walk in through Maus 2's calamities. Closing that walk in would move the
    bar.
  - The pillared hall and the rooms north of it: a hierarch that takes Logan as its first target (a near tie at its
    wake) is 100 hits in 3.5 s. A step out of its sight at "*channels ancient fire*" would need the channel to stop
    out of sight: the simulator checks reach and sight at every tick, live it was never seen either way.
  - The leave: 42 of 179 leaves still stop short at `GATE_FOUGHT_S`; 5 of the 14 deaths were on a time-up leave.
  - Level 1's skeletal archers (2 deaths on the plain walk in).
  - `--crawl-avoid` bounds the patrol's waypoints and routes, not the targets taken: seed 2014 followed a cryptwing
    down into the two-layer room ("toward a target: a fall onto (5623, 1128)") and died there.
  - Level 3 has never been run live: the hall's hierarchs and the two-layer room's floors are the simulator's reading
    of four hand-played visits.
- **Tests:** test_sim `test_target_tile` (the channel's ticks on Logan 10 -> 0; the readout's `bystander_15s`),
  `test_cover_by_pets` (unhurt: held by the pets; under fire: out past them), `test_levels` (level 3's three
  arguments, none on levels 2 and 4, given ones win).

## The Ossuary: zones, reach and the way home (2026-12-14)

The user on the result above: "The goal is to crawl Oss 3 not just the first little area of Oss 3"; the big north-west
room may stay boxed out ("it is indeed super dangerous to human players too"); the zone rules were to be proposed anew
("ignore the current 'how a zone opens' rules"), and the go was for three of the proposal's five rules. The runner's
rules are in docs/HUNT_LOOP.md "Crawl" ("Zones", "Reach and the way home", "Patrol"), the decisions in docs/PLAN.md
"Zones: open from the start; reach and the way home". The measurement is the section above's (8 seed blocks of 20 runs
a dungeon, 30 game minutes a run; the judged blocks 2001-2701, the trial blocks 3001-3701, for Maus 3 a third set
4001-4701) without `--crawl-learn-s 180`, a flag that no longer exists.

- **What the cap of 3 zones hunted** (348584a, traces of the judged blocks): 2,790 of the floor's 10,829 tiles, 46 of
  the 137 spawn points on it, 51 of its 188 waypoints; 97 % of Logan's time on the level and of his kills.
- **Without the cap, the two-layer room still boxed** (348584a with `--crawl-zones 0`): 21 runs with a death of 160
  on the judged blocks, a tie with Maus 3's 21; 22 on the trial blocks (caps of 5 and 7 zones: 22 and 22; 3: 11; Maus
  3: 36). And still 78 % of the level time in zones 1-3, zones 9-11 never stood in.
- **Why the floor wasn't crawled** (the 160 no-cap runs' log lines):
  - a run began with zone 1 alone; zone k+1 opened once zone k had 180 s of time observed in it (the store's earlier
    runs included; 45 s without a target in the open zones did too) and its predicted hits lost a minute (zone k's x
    1.5) were under 60. A career's first run opened zone 3.3 on average, its fifth 5.8; the deepest zone opened in a
    run: 3 in 17 runs, 4 in 55, 5 in 39, 6 in 33, 7-9 in 12 (of 156 that reached the level); 10 and 11 never. No zone
    was closed again;
  - the run: on level 3 a median 486 s in, its first leave a median 1,301 s later (120 of 152 "time is up", 32 the
    loot), about 74 kills on the level against 129 spawn points outside the room;
  - the patrol goes to a monster in view within 18 tiles before any waypoint (`Crawl.seek`), and a cleared area
    counts again after 10 minutes.
- **What predicts a death there**: the room and the way out, and a band of distance from the arrival is neither.

  | (160 no-cap runs) | minutes there | deaths | deaths an hour there |
  |---|---|---|---|
  | the north-west room (x 5555-5615, y 970-1035) | 284 | 8 | 1.69 |
  | the rest of level 3 | 3,814 | 11 | 0.17 |

  The room's tiles lie in zones 4 (26), 5 (1,358), 6 (154) and 7 (145); the rest of zone 5 had 72 minutes and no
  death. Hits lost a minute by zone: 15.6, 17.4, 24.2, 22.8, 60.8 (zone 5), 29.2, 12.6, 6.6: the damage rule shut the
  zones behind the room's band, in every direction, and left the room open.

  | time-up leaves by route steps to the gate at their start (283: both batches of the judged blocks) | leaves | died | median s to the gate |
  |---|---|---|---|
  | 0-60 | 62 | 0 | 34-70 |
  | 61-120 | 206 | 10 | 378 |
  | over 120 | 15 | 9 | 690-907 |

  The leave fights its way for `GATE_FOUGHT_S` 600 s and walks the rest. The zones count from the arrival, 113 steps
  from the gate (132 round the boxes).
- **The rules now** (crawl.py, loop_hunt.py):
  1. every zone is open from the start; `--crawl-learn-s`, `--crawl-dry-s`, `--crawl-max-dmg`, `--crawl-depth-risk`,
     `--crawl-deep-x`, `--crawl-band` and `--crawl-zones` are gone; a zone closes on `--crawl-max-leaves` survival
     leaves in a run;
  2. the next waypoint is the one hunted longest ago, the store's earlier runs included (the visit rows' `hunted`);
  3. reach: a run with `--timeout` keeps within the route steps to the gate that the time left covers at
     `HOME_S_PER_STEP` 4 s, never under `HOME_R` 120; a planned leave due from over 120 steps (the loot, `--kills`,
     a stop request, low supplies) hunts toward the gate first (`hunt_home`), in legs of up to `HOME_STRIDE` 40 steps;
  4. level 3's command boxes the north-west room out too (`--crawl-avoid 5558 985 5605 1046`), and nothing standing
     in a box is pulled or patrolled toward.
- **Result** (runs with a death of 160):

  | | Ossuary 3, judged | Ossuary 3, trial | Maus 3, judged | Maus 3, trial | Maus 3, third set |
  |---|---|---|---|---|---|
  | 348584a (3 zones, one box) | 14 | 11 | 21 | 36 | 24 |
  | 348584a without the zone cap | 21 | 22 | | | |
  | the rules, `HOME_R` 60 | | 11 | | 36 | |
  | the rules, `HOME_R` 120, the nearest waypoint home | 12 | 6 | 25 | 42 | 19 |
  | **the rules as kept** (`HOME_R` 120, `HOME_STRIDE` 40) | **14** | **8** | **25** | **42** | (19) |

  Maus 3's rows are the same with either way home (none of its runs heads back from beyond the bound), so its third
  set stands for the kept rules. The judged batch ran twice on the kept code, row for row the same.

  | judged blocks | 348584a | the rules as kept |
  |---|---|---|
  | Ossuary 3: banked gp a game hour / kills an hour / damage on Logan an hour / runs with a pet death | 123,285 / 178 / 926 / 35 | 122,545 / 178 / 855 / 24 |
  | Maus 3: the same | 147,942 / 162 / 1,117 / 5 | 147,857 / 162 / 1,185 / 5 |

  13 of Ossuary 3's 14 deaths are in and around the pillared hall north of the arrival, 61-120 steps from the gate
  (a hierarch the largest share of the last 15 s in 7, a jackal spirit in 6); one on level 1's walk in.
- **Maus 3 isn't measurably worse**: runs with a death over the three seed sets 81 -> 86 of 480, on Maus 3 itself 9
  -> 13 (the rest on the walk in through Maus 2), banked gold the same on two sets and 3 % lower on the trial one
  (147,104 -> 142,183, with 93k more gold lost at its deaths). The rotation takes it to the vampire countess's rooms
  more: her kills 383 / 345 / 365 -> 475 / 404 / 465, and 3 deaths to her on the trial blocks against none before.
- **`HOME_R`**: at 60, as the leaves' table reads, Maus 3 hunted home 88 times in 160 runs, from 61-110 steps, a
  median 198 s each: kills 161 -> 151 an hour, banked 147,104 -> 134,266, deaths 36 -> 36. At 120 it never does
  (kills 161, banked 142,183); with the timed reach off too 144,560, with the old-like choice (`STALE_STEP_S` 1e12,
  `STALE_MAX_S` 600) 143,990. The leave's fought leg covers 61-120 steps inside its 10 minutes.
- **What is crawled now** (traces, judged blocks; "stood on" = by Logan in at least one of the 160 runs):

  | route steps to the gate, round the boxes | floor tiles | spawn points | tiles stood on | in 10 % of the runs or more | share of the level time | kills |
  |---|---|---|---|---|---|---|
  | 0-60 (the gate's corridor, the west wing, the central hall) | 2,571 | 27 | 2,292 | 1,039 | 28.2 % | 3,064 |
  | 61-120 (the pillared hall, the rooms north of the centre, the east room, the south-west room) | 2,590 | 37 | 2,252 | 1,104 | 69.0 % | 7,213 |
  | 121-200 (the arrival's corridor, the east end) | 599 | 6 | 376 | 50 | 1.5 % | 62 |
  | over 200 (the north halls, the east wing, the block behind the north-west room) | 3,143 | 23 | 5 | 0 | 0 | 0 |
  | the two boxes | 1,926 | 44 | 176 | 58 | 1.4 % | 128 |

  Outside the boxes 4,925 of 8,903 tiles (55 %); with the cap of 3 zones 3,685 of the 10,408 outside the one box
  (35 %). The tiles stood on in the boxes are the corridor through the two-layer room's north-east corner, the short
  way west from the arrival, and the fights that came out of it.
- **The north needs a longer run.** In 30 minutes Logan is on the level from minute 8, 132 steps from the gate, and
  the rooms over 200 steps from it are in a timed run's reach only until minute 16; he never gets there. 40 runs of
  60 minutes (`--minutes 60`, blocks 3001 and 3101): 6,677 of the 8,903 tiles stood on (75 %), 2,076 of the far
  3,143 (936 of them in 10 % of the runs or more), 9.5 % of the level time and 417 kills there; 7 runs with a death
  (0.18 a game hour, against 0.16 on the judged blocks and 0.09 on the trial blocks at 30 minutes), 4 of them on a
  time-up leave from 61-120 steps (4 of 25 such leaves; none of 9 from 60 or less).
  The same 60 minutes without the timed reach (`--set crawl.HOME_S_PER_STEP=0.01`, the code before the stride): 15 of
  40 with a death, 9 on time-up leaves, 7 of the 20 that started over 120 steps from the gate.
- **Hunting home, tested where it happens** (40 runs of 90 minutes a variant, blocks 3001 and 3101, one visit each:
  `--minutes 90 --set crawl.HOME_S_PER_STEP=0.01 -- --kills 150 --return-at off`, so a visit ends "done" or on its
  vet supplies wherever Logan stands; the hunts home began a median 305-310 route steps from the gate):

  | | runs with a death | dead on the "done" leave | dead on the supplies leave | banked gp a game hour |
  |---|---|---|---|---|
  | no hunting home (`--set loop_hunt.HOME_MAX_S=0`) | 17 | 6 (14 of its 23 "done" leaves began over 120 steps off) | 5 | 85,450 |
  | home for the loot and "done", legs to the nearest waypoint | 18 | 3 | 10 | 76,130 |
  | ... legs of up to 40 steps (`HOME_STRIDE`) | 14 | 2 | 8 | 96,442 |
  | **... and for low supplies too (kept)** | **11** | **1** | **4** | **106,709** |

  With the nearest waypoint each time 4 of 19 hunts home were still 249+ steps off after `HOME_MAX_S` 1200 s (67 s a
  leg, each leg a fight in rooms never hunted); with the stride all 8 that weren't cut short were inside 120 steps in
  65-298 s (0.5-1.5 s a step). Kept, the first block's 26 hunts home (19 for "done", 7 for the vet supplies): 21
  inside 120 steps in 32-332 s, 5 cut short by a pet's hits leave, none run out. In a visit this long without a trip
  home the vet supplies run out, a
  regime no live run has (the loot takes Logan home first); it is the only one here that sends a planned leave
  from the far rooms. On the judged and trial blocks a hunt home happened once in 320 runs.
- **Open**:
  - the level's north isn't hunted in a 30-minute run (above), and live a visit ends on the loot (V* about 25.7k gp a
    visit here: 10-13 minutes on the level), which bounds it the same way. The patrol's choice heads for the rooms
    hunted longest ago, but `Crawl.seek` takes it to every monster in view on its way first (user 2026-10-17), so the
    hunt stays where the monsters are: mostly south;
  - 13 of 14 deaths at the pillared hall, as before the zone work: a hierarch's or a jackal spirit's first target;
  - zones as rooms with their own record closing them (the proposal's rules 1 and 3) aren't built: a dangerous room is
    a `--crawl-avoid` box by the user's word;
  - Maus 3's 17-27 % more countess kills; the timed reach's 4 s a step is the leave's pace on this level only;
  - level 3 has never been run live.
- **A trace's rename can fail**: one 20-run block of the hunting-home test ended with "PermissionError: [WinError]
  The process cannot access the file because it is being used by another process: ... .trace.jsonl.gz.part" at a
  run's end (`trace.Tracer.close`'s `os.replace`) and wrote no rows; rerun without `--trace` it finished. Cause not
  traced [INFERENCE: another process had the `.part` open: a scanner or indexer].
- **Tests:** test_crawl `test_zones` (deeper zones chosen with no time in any; a zone closed by its own survival
  leaves, the arrival's never), `test_hunted` (the store's visits decide the choice; the row's `hunted`),
  `test_reach` (the bound; from beyond it the waypoint nearest the way out within the stride; a monster in a box not
  pulled), `test_hunt_home` (the start beyond `HOME_R`, the bound under where we stood, the ends, the timed reach),
  `test_prior` (`hunted` read back per floor); test_sim `test_levels` (level 3's two boxes, none on levels 2 and 4);
  the root test_loop_hunt.py's crawl run (the deep room entered with no zone opened; the row's `hunted`).

## The Ossuary: the blightwalker's blight, the burning mixture and the rain's reach (2026-12-15)

The live level 3 run of 2026-12-15 (hunt-20261215-113523-b1c8; the user: "Logan just stood in the disease shot the
blightwalker puts out and got diseased which is bad", then "Logan taking damage from many avoidable AOE mechanics"):
every area hit on Logan is in docs/NOTES.md "The Ossuary: area hits on Logan in the 2026-12-15 level 3 run", measured
over the Ossuary captures with the new `sim/aoe_scan.py`. The simulator now has three of them:

- **The blightwalker's blight** (`specials.blightwalker`): a telegraphed `burst` centred on its target, reach 10,
  `telegraph_s` 2.1-3.0, every 15.5 s. `telegraph_effect` gained `pieces` and `scatter` (five pieces of gore onto
  tiles within 1 of the target, each sent as its own effect) and `offset` (0: the piece's own tile; the zoas' scorch
  keeps 1). `World._burst`'s `at` is now a tuple of tiles: each of us within `radius` 1 of any is blighted (the
  `disease` rider: 4 ticks 5 s apart, Logan 17-21, the pets 16-19), no number of its own.
- **The embalmer's mixture** (`specials."ossuarian embalmer"`, new `kind` "mixture", `World._mixture_land`,
  `_mixture_ignite`): every 15.0-15.9 s, 12-25 puddles (0x122A-0x122F hue 2417, 180 s) on standable tiles within 4 of
  a tile by its target, 1.2-2.2 s after '*prepares mixture*'; with chance 0.2 they catch fire 1.9-6.7 s after the
  emote, 16-35 on Logan if he stands on one, nothing on the pets. `run.py`'s `mixture` row: thrown, ignited, hits and
  damage on us.
- **The deathbringer's rain of death**: radius 4 -> 5 (live 6+ off 0 of 45 hit, 5 off 4 of 6). `tamer.AREA_R` reads it:
  the runner's zone round an awake deathbringer is 6.

The runner (docs/HUNT_LOOP.md): the gore is a ground mark (`tamer.GROUND_MARKS` "blight", the scorch's rule), the
puddles a ground pop (`tamer.GROUND_POPS` "mixture", the bubbles' rule). Not modelled: the firebrand's ignite
(docs/NIGHTLY_TODO.md `firebrand-ignite`).

**Batches** (Ossuary level 3, `--team phoenix_incubus --prior harness/data/harness.db -- --vet-range 5`; "off" is
`--set tamer.GROUND_MARKS={} --set tamer.GROUND_POPS={} --set tamer.AREA_R=<the deathbringer at 5>`):

| batch | runs (not done) | with a death | pet deaths | on Logan an hour | disease | mixture fire on Logan | deathbringer + every bleed | banked an hour | kills an hour |
|---|---|---|---|---|---|---|---|---|---|
| blight only, before (16, seed 1; the blight in the sim, no mixture) | 16 | 1 | 6 | 1,353 | 142 | - | - | - | - |
| blight only, after | 16 | 2 | 4 | 978 | 18 | - | - | - | - |
| all off (48, seed 101) | 48 (4) | 3 | 7 | 1,639 | 233 | 7 hits, 150 | 434 | 179,824 | 275 |
| blight and mixture on, rain zone 5 | 48 (5) | 4 | 11 | 1,367 | 38 | 0 | 352 | 183,072 | 276 |
| all on (rain zone 6) | 48 (5) | 4 | 6 | 1,324 | 32 | 0 | 374 | 178,386 | 279 |

- The blight step: 192-197 steps in 48 runs; the disease on Logan an hour 233 -> 32-38 (the rest the anubite's and
  the mummy's). The puddle step: 43; no mixture fire on Logan (7 hits, 150, off).
- The rain zone 6 against 5: the deathbringers and every bleed on Logan 352 -> 374 an hour, pet deaths 11 -> 6, kills an hour +1 %, the
  total on Logan -3 %: within a 48-run batch's spread. Kept: it follows the measured radius.
- The runs not done (4-5 a batch, each "to the teleporter at 5786,1327: the pets aren't within 3 tiles of us after 20
  s") come on level 1's way in, in every arm.
- Tests: test_sim `test_blightwalker_blight_step`, `test_embalmer_puddle_step`, `test_area_hitters` (the
  deathbringer's 6), `test_scorch_windup_step` and `test_scorch_telegraph` (the tile tuples).

## The Ossuary: red players (2026-12-16)

The nightly review's open gap "Ossuary has no reds block (the 19:21 death)". `run.py --scenario ossuary --reds`
(`--level 2` for level 2). Evidence: docs/NOTES.md "The Ossuary: its red players" and "The Ossuary: dead to three reds
on level 2" (`sim/red_scan.py` over the 16 Ossuary captures).

- **The block** (`ossuary.json` `reds`, the Mausoleum's model inherited): its levels' boxes; the fight level the run's
  (level 3; a runner level's own `reds` keys over the scenario's, `scenario.select_level`: level 2's fight level, walk-in
  level 1, landing (5689, 1248)); groups of 1-5 (live 8 / 1 / 1 / 1 / 1 of 12); `kits_update` (new in `sim/reds.py`:
  a dungeon's numbers over the inherited kits, spell by spell): mages 22 / melee 3 / archers 0, the openers and mix of
  the Ossuary's own words (Paralyze 2 of 6 openers). `arrive_per_h` 0.8: at 0.6 level 2 showed 0.69 groups in view an
  hour against the live 0.89 (46.3 h, seed 17); fatal share 0.22 against the live 3 of 12.
- **The dump** (`para.dump_s` [3.9, 6.0], `Reds._dumping`): after a red's Paralyze on us the mages hold their ready
  damage spells until the dump time or the Paralyze's end; a hit breaks the Paralyze and they all let go (live
  6.0 s and 3.9 s). test_sim `test_red_paralyze_dump`.
- **A Paralyze the runner can read:** `World.paralyze_player` sends a TimeSync and the buff's end, as the entangle's;
  before, the runner (`Mover.held`) never saw the simulated hold and stepped into refusals (live it waited).
- **Trapped pouches** (`--set sim.world.POUCHES=N` beside the loot bag, 0 by default as Logan's live pack): a
  double-click sets one off, 1 hit (the loot bag's pop too, unmodelled before), a Paralyze broken. The batches below
  ran before the loot bag came into the simulator (no pouch in the "after" arm).
- **The replay** (`sim/fight1921.py`, 24 seeds; the live tiles and steps of the reds to Logan's rope, then the AI with
  each one's live first spell and hands; level 2's spawns near Logan's live track dropped as cleared):

  | runner | deaths | through the gate | paralyzed s (Paralyzes) | damage on Logan (reds) |
  |---|---|---|---|---|
  | before | 22 | 2 | 86.4 (27) | 4,730 (4,593) |
  | the rope rule (`ROPE_CLEAR`) | 22 | 2 | 86.4 (27) | 4,730 (4,593) |
  | ... and idle zones (`FLEE_IDLE_R` 3, left off) | 24 | 0 | 90.7 (29) | 3,897 (3,785) |
  | the Paralyze broken 0.6 s in (`--pouch 0.6`, by fiat) | 15 | 9 | 23.7 (31) | 6,372 (6,176) |
  | **three pouches** (`--set sim.world.POUCHES=3`, the runner's `pop_pouch`) | **19** | **5** | 24.9 (32) | 6,073 (5,818) |
  | the loot bag alone (rebased on the loot bag's `LOOT_BAG`, a live trapped pouch; its pop now -1 and a Paralyze broken) | 20 | 4 | | 6,270 (6,040) |

  Every flight as live: the rope west into the reds' corridor, south down it, the Paralyze, the dump. A broken hold
  lets the walk go on, so they chase longer (more damage in all), but fewer die.
- **The 08:57 replay** (`sim/fight0857.py`, Ossuary 3, 24 seeds; Main's run review finding):

  | runner | deaths | through the gate | walk s (median) | damage on Logan (monsters / reds) | runs an idle one woke on him |
  |---|---|---|---|---|---|
  | before | 8 | 16 | 15.5 | 3,052 (1,388 / 1,664) | 15 |
  | **the rope rule** | **4** | **20** | 17.1 | 3,456 (1,602 / 1,854) | 10 |
  | ... and idle zones (`FLEE_IDLE_R` 3, left off) | 6 | 18 | 19.1 | 3,294 (702 / 2,528) | 12 |

  test_sim's red-flight cases (test_red_flight, _out_of_view, _walled, test_tidal_red_unseen, _blocked_flight, the
  rope tests, test_ssc_red_race, test_leave_fought_red_ahead) pass before and after, the same times (test_red_flight
  through the gate at 30.5 s both): no idle monster near their landings.
- **Batches** (`--runs 96 --seed 17 --reds --team "AlaFlambe, Bussin" --prior` the main store `-- --vet-range 5`; before
  = `--set loop_hunt.ROPE_CLEAR=False --set loop_hunt.POUCH_PARALYZE=False`):

  | batch | runner | runs with a death | red deaths | runs with a pet death | banked an hour | net of downtime | red groups in view an hour | Paralyzes |
  |---|---|---|---|---|---|---|---|---|
  | level 2 | before | 11 | 10 | 1 | 66.2k | 61.1k | 0.99 | 18 |
  | level 2 | **after** | **9** | **8** | **0** | 66.3k | 62.1k | 1.06 | 21 |
  | level 2 | after, three pouches | 10 | 9 | 0 | 67.5k | 62.6k | 1.05 | 23 |
  | level 3 | before | 20 | 12 | 24 | 97.2k | 85.6k | 1.12 | 10 |
  | level 3 | **after** | **19** | **10** | **20** | 99.8k | 88.2k | 1.03 | 14 |
  | level 3 | after, three pouches | 16 | 8 | 20 | 100.9k | 90.9k | 1.06 | 12 |

  Within the noise of 96 runs each, but no arm has more runs with a death or more pet deaths than before: both rules
  kept. The pouches' worth shows on level 3 (19 -> 16) and in the replay; on level 2 18-23 Paralyzes in about 46 h are too
  few to tell. The simulated in-view rate at 0.8 came out 0.99-1.12 an hour against the live 0.89 (level
  2) and 2 in 1.35 h (level 3); the fatal share 0.16-0.26 against the live 3 of 12.

## The Ossuary: the anubite's blight on its target, the firebrand's bomb (2026-12-15 evening)

From the first run review's findings (hunt-20261215-171318-3fd4; docs/NOTES.md "The Ossuary: the anubite's blight,
the firebrand's bomb, the pyromancer's fire (2026-12-15)"):

- **The anubite** (`ossuary.json` `specials.anubite`): its blight is a hit on its target and on each of us within 1 of
  it (`center` "target", `reach` 12, `radius` 1), landing `telegraph_s` 0.05-0.12 s + `flight_tile_s` 0.133 s a tile
  from it after the emote, round the target's tile at the emote (`telegraph_effect.aim` "center"); its spray is 18
  effects 0xAC00 hue 2914 onto that tile's ring, sent `lag_s` 0.2 s after the emote (`World.fx_due`). Before: radius 12
  round itself, one of us at random at chance 0.3.
- **The ossuarian firebrand** (`specials."ossuarian firebrand"`, new): '*ignites*' every 15.5 s, the bomb on its target
  and each of us within 2, `delay_s` 0.5 + `flight_tile_s` 0.08 s a tile, Logan 18-40, the pets 28-50.
- `sim/world.py`: `flight_tile_s` on a delayed burst and a telegraphed one (until now only the pontiff's orb had it),
  the telegraph's `lag_s` and `aim`.
- Not modelled: the pyromancer's fire field (docs/NIGHTLY_TODO.md `pyromancer-fire-field-sim`), nor a sight model that
  is wrong for a pair (the runner's `Team.shot_watch` never fires against our own sight).

**Batches**, the new data both ways (160 runs a block, seeds 2001-2701 and 3001-3701 by 100, `--careers 4 --team
phoenix_incubus --prior harness/data/harness.db -- --vet-range 5`). "Before" is the same code with `--set
tamer.TARGET_EMOTE=False --set tamer.FIRE_MID_CHANNEL=False --set tamer.SHOT_WATCH=False` and the anubite out of
`tamer.GROUND_MARKS` and `tamer.TARGET_AREA`; "+ firebrand step" the emote rule with the firebrand's `*ignites*` too:

| scenario, block | runs with a death | dmg on Logan / h | disease, firebrand on Logan / h | pet deaths | kills / h | banked / h |
|---|---|---|---|---|---|---|
| Ossuary 3, 2001 before | 11 | 1,175 | 62, 131 | 66 | 178 | 126,330 |
| Ossuary 3, 2001 after | 11 | 1,125 | 18, 125 | 47 | 178 | 123,301 |
| Ossuary 3, 2001 + firebrand step | 19 | 1,120 | 26, 114 | 54 | 178 | 117,957 |
| Ossuary 3, 3001 before | 11 | 1,195 | 63, 123 | 64 | 179 | 123,606 |
| Ossuary 3, 3001 after | 9 | 1,132 | 19, 115 | 57 | 179 | 126,392 |
| Ossuary 3, 3001 + firebrand step | 7 | 1,068 | 25, 104 | 44 | 178 | 125,401 |
| Mausoleum 3, 2001 before | 23 | 1,160 | 72, - | 4 | 161 | 147,258 |
| Mausoleum 3, 2001 after | 23 | 1,176 | 73, - | 4 | 161 | 147,169 |

- Ossuary 3 as shipped: runs with a death 22 -> 20 of 320, a block's spread ~4; damage on Logan -4 to -5 %; the
  disease on him -70 % (the anubite's blight; the mummy's curse is the rest); pet deaths 130 -> 104.
- The firebrand's step: 26 of 320, the hierarchs' deaths 9 -> 14, for 9 % less of its damage on Logan. Traced (seed
  2008): Logan 1-4 off the pets at the emote and they 0-1 off him at the bomb; pets on guard follow him, so the step
  takes them along until they fight. Left out (`emote_step` opt-in, the anubite's alone).
- Mausoleum 3: the same runs with a death (the mid-channel fire step for the forgotten souls' fire changes little).
- Mount Petram and Shadowspire: the rule would cover the ankheg's `*digs*` and the gargans' `*detonates*`, `*shapes
  stone*`; an earlier pass (before the final `shot_watch`, one block each) had their hits on Logan -66 % and -26 %,
  deaths 0 -> 1 and 4 -> 6 (none of those types'). Left unmarked (user 2026-12-15: skip them, the rule off outside the
  Ossuary).
- Tests: test_sim `test_anubite_blight_spread`, `test_firebrand_bomb_step`, `test_fire_field_mid_channel`,
  `test_shot_seen_cover`, `test_ossuary_net_and_blight` (the anubite's blight on its target and within 1).

**The hierarch's channel at radius 1** (2026-12-15 20:40; Logan's death at 20:28, docs/NOTES.md "The Ossuary: dead
after a spike-trap field and a hierarch's fire"): `specials.hierarch` `radius` 0 -> 1, so its ticks land on its target
and each of us within 1, and `tamer.TARGET_AREA` keeps Logan 2+ off the pets within 12 of an awake one (it left
`TARGET_TILE`). One judged block, Ossuary level 3 seeds 2001-2701 (160 runs, the same options as above), against the
shipped "after" row: runs with a death 11 -> 10 (the hierarch on top 5 -> 7), damage on Logan 1,125 -> 1,145 an hour,
pet deaths 47 -> 76 (its ticks now reach both pets on one tile), banked 123,301 -> 122,094 an hour. The simulator got
harder and the runner kept level. Spike traps weren't in the simulator then ("The spike-trap field" above, 2026-12-16).

### The Ossuary: the firebrand's keep (nightly 2026-12-17)

docs/NIGHTLY_TODO.md `firebrand-ignite`: 51 '*ignites*' over the captures now (21 on 2026-12-16, tags 20261216_084141
and 20261216_203857: the 0xABF6 item 0.58-1.55 s after the emote, 31 of 32 of ours within 2 of it hit, none 3+ off;
Logan 19-32 in 8 hits, the pets 28-39; 15.1-16.1 s apart), all inside the bomb as modelled above, so the data stays.
The question left was the steady keep: the firebrand in `tamer.TARGET_AREA` (3 off each pet within 12 of an awake
one, as `area_keep` on its special would put it) against the shipped rule (out of it: every 15.5 s is past
`TARGET_AREA_EVERY_S`). Level 3, 96 runs seed 17, `--team phoenix_incubus -- --vet-range 5`, the keep by `--set
tamer.TARGET_AREA=...`:

| level 3, seed 17, 96 runs | runs with a Logan death | dmg on Logan / h | the bomb on Logan / h | pet deaths | kills / h | banked / h |
|---|---|---|---|---|---|---|
| shipped (no keep) | 7 | 994 | 121 | 57 | 255.5 | 169,181 |
| the firebrand in TARGET_AREA | 7 | 1,028 | 65 | 71 | 254.1 | 173,545 |

The keep halves the bomb on Logan, and the rest of his damage grows more than that (the sightless seers 211 -> 230,
the hierarchs 161 -> 194, the phantasms 135 -> 165 an hour; [INFERENCE] 3 off the pets he stands in other monsters'
reach); left out.

### The Ossuary: the pyromancer's fire field (nightly 2026-12-17)

docs/NIGHTLY_TODO.md `pyromancer-fire-field-sim`. A replay of 12 Ossuary captures (20261028_165135 .. 20261216_203857,
area 4800,900,6000,2100; per fire field item 0x398C-0x399F, its delete, the 0xC0 0x36D4 effects and the numbers on
ours): 40 fields in hue 0x0B17 (2839) put down 0.49-0.54 s after an ossuarian pyromancer's 0x36D4 onto that tile (25
in the 10 older captures, 15 on 2026-12-16); of its 51 fireballs at one of ours, 37 left a field on the victim's tile;
they lasted 5.33-5.93 s (median 5.56, n=37); Logan on one took his first tick 0.17-1.16 s after it (n=4), then one
every 1.07-1.15 s, 2-6 (n=10; 1-8 over 53 ticks on 2026-12-15). Most of the hue-2839 fields (417 of 471) came with no
0x36D4 onto their tile (the pets' own fire and other casters [INFERENCE]); only the pyromancer's are modelled.

- `sim/world.py` `_impact`: a ranged attack's `pool` rider, the burst's (`_pool_drop`): at its `chance` the victim's
  tile becomes a pool tile with the field's art for `lifetime_s`, Logan on it ticked `first_s` after he came onto it,
  then every `every_s` (the pets don't burn on it, as with every pool).
- `ossuary.json` `ranged_observed."ossuarian pyromancer"` `pool`: `chance` 0.73, `graphic` 14732 (0x398C), `hue`
  2839, `lifetime_s` [5.33, 5.93], `first_s` 0.6, `every_s` 1.1, `tick_player` [1, 8, 4]. Test: test_sim
  `test_pyromancer_fire_field`.

The runner reads the field as fire (`tamer.FIRE_FIELD_GRAPHICS`, `FIRE_FIELD_HUES`) and steps off it, mid vet channel
too (`tamer.FIRE_MID_CHANNEL`). With the field in, level 3, 48 runs seed 17, `--team phoenix_incubus -- --vet-range
5`, run from a snapshot of the committed tree plus the field:

| level 3, seed 17, 48 runs | runs with a Logan death | dmg on Logan / h | the pyromancer on Logan / h | pet deaths | kills / h | banked / h |
|---|---|---|---|---|---|---|
| FIRE_MID_CHANNEL on (shipped) | 2 | 915 | 35.5 | 14 | 293.1 | 192,337 |
| FIRE_MID_CHANNEL off | 2 | 1,063 | 40.8 | 20 | 286.8 | 194,668 |

The mid-channel step stays on: 14 % less damage on Logan for the same runs with a death (a hierarch on top in all four
deaths).

## The Ossuary: the deathbringer's rain of death on its target (2026-12-16)

Live 2026-12-16 08:52:42 (hunt-20261216-084456-552f) a rain of death hit Logan 6 off the deathbringer, 1 off the pets
it rained on; the user: "For sure rain of death lands on its target, not at the deathbringer". Measured over 15
captures (docs/NOTES.md "The Ossuary: the deathbringer's rain of death lands on its target (2026-12-16)"): it lands on
its target and each of us within 2 of where that one stands at the landing, 2.25 s after the emote.

- `ossuary.json` `specials."ossuarian deathbringer"` rain: `center` "target", `reach` 12, `radius` 2 (was 5 round
  itself), `"emote_step": true`; `damage_pet` [20, 41, 36], `damage_player` [23, 38, 36]. `World._burst` already
  resolves a delayed target-centred burst on its target's tile at the landing (the firebrand's); no code change.
- The runner reads it from there: `tamer.AREA_R` drops it (no keep round the deathbringer), `TARGET_EMOTES` steps 3+ off
  each pet within 12 at '*begins rain of death*', `TARGET_AREA` keeps 3+ off them while one is awake (every 8.4 s, under
  `TARGET_AREA_EVERY_S`), and `Team.potion_first` holds a ready potion while a landing is due on our tile.

**Batches** (Ossuary level 3, `--runs 96 --seed 17 --jobs 4 --careers 4 --prior harness/data/harness.db -- --vet-range
5`, the new scenario data in every arm). "Before" is main's runner (62b5085) with `--set tamer.AREA_R=<the deathbringer
at 6>`, `tamer.TARGET_AREA` and `tamer.TARGET_EMOTES` without it; "step only" is the new runner with `TARGET_AREA`
without it. "Rain" is its burst on Logan, "bleed" every bleed on him (the executioner's too); a game hour on the level.

| team, arm | runs with a death | not done | pet deaths | rain / h | bleed / h | on Logan / h | its melee on Logan / h | kills / h | banked / h |
|---|---|---|---|---|---|---|---|---|---|
| phoenix_incubus, before | 1 | 2 | 37 | 59.2 | 107.2 | 1,358 | 8.2 | 235.0 | 175,374 |
| phoenix_incubus, step only | 5 | 6 | 25 | 41.4 | 74.4 | 1,280 | 13.7 | 241.2 | 171,852 |
| phoenix_incubus, after | 5 | 6 | 32 | 19.8 | 35.5 | 1,247 | 14.4 | 235.9 | 169,757 |
| AlaFlambe, Bussin, before | 7 | 8 | 45 | 49.5 | 93.0 | 1,492 | 8.8 | 231.7 | 165,390 |
| AlaFlambe, Bussin, step only | 7 | 8 | 34 | 34.9 | 59.3 | 1,381 | 16.5 | 236.6 | 166,057 |
| AlaFlambe, Bussin, after | 5 | 7 | 35 | 21.8 | 38.3 | 1,354 | 15.1 | 229.3 | 164,497 |

- The rain on Logan -63 % (-30 % with the step alone [INFERENCE: the pets on guard follow his step, as with the
  firebrand's bomb]), every bleed on him -62 %, all damage on him -8 to -9 %, pet deaths 82 -> 67. Runs with a death
  8 -> 10 of 192 (a block's spread ~4): hierarchs 5, the sightless seer 2, a jackal spirit, a blightwalker, the
  deathbringer once; the other not-done runs: one "the pets aren't within 3 tiles" on level 1's way in a batch, one
  recall home timed out (AlaFlambe, Bussin, after).
- The three deaths after with the rain in them (seeds 30 and 106 phoenix_incubus, 95 AlaFlambe, Bussin) had the
  deathbringer's melee on Logan from 1 before its rain: on its target, his tile, no step gets out. Its melee on him
  8.5 -> 15 an hour without the old keep of 6 round it.
- Tests: test_sim `test_deathbringer_rain_step` (the step before the landing, the potion held for it),
  `test_area_hitters`, `test_firebrand_bomb_step`'s table; `test_default_reach` now on Shadowspire's horned devil.

### All dungeons: value an hour by creature type and level (nightly 2026-12-16)

docs/NIGHTLY_TODO.md "most-gold-an-hour", its Look 1-3. `sim/value_scan.py` (test: `harness/test_value_scan.py`)
reads the store read-only: each `kill` on a level (dungeon_day.place_of of its tile) joined by serial to its `fight`
events (seconds, hits lost, the crawl's zone) and its `loot` (gold; the items priced by hunt_return.price under the
name the client showed, the store's `names` events, else tiledata's; a refused corpse is no kill). Value an hour by
type is the seek score's own: value a kill over `fight_s + SEEK_KILL_S`. The store from 2026-10-15 (the live server)
to 2026-12-16 04:00, the runner only:

- **The simulator's corpses carried gold only** then (`World` death: `spec.gold` from the kb, x the gold links; items
  only as weight, `pack_stones`), so run.py's banked gp counted gold only (since 2026-12-16 they carry the live loot
  items: "Value a kill" below). Live the items are 25-36 % of what the visits carried
  home on every level hunted (the drop-offs' `carried.items_gp`); the scan's own pricing of the loot events comes
  within 10 % of it (Maus 3 2.52M against 2.28M, Inferno 2 145k against 147k, Tidal Tomb 2 4.06M against 4.07M).
- **The big drops are a chance a kill, not a type's**: items of 10,000 gp and over (aspect and chromatic cores,
  research materials, the dearer maps) fall 2.0 % of kills on Maus 3 (101 in 5,020), 0.9 % on Ossuary 2 (14 in
  1,545), 1.1 % on Inferno 2 (6 in 556), alike for every type with 30+ kills (chi-square 18.5 on 18 df, 16.6 on 17,
  4.0 on 7; Tidal Tomb 2 17.4 on 15); the smaller items (gems, arcane scrolls, small maps) run about a tenth of a type's
  gold. So a type's own big drops are noise (Maus 3's bound soul tops the full-value rank on one 399,999 redline
  bottle; Ossuary 2's black cat on two drops); the scan's `pooled` value counts the level's big drops a kill (306,
  128, 162 gp) in place of the type's, which raises the fast kills (Maus 3's shade wolf 12th by gold to 6th, Inferno
  2's infernal gargoyle 4th to 2nd).
- **Per level** (live: the hunt visit rows on it, recall in to home, and the deaths on its tiles; simulated: the
  shift skills' tables and the sections above, gold only, 30 game minutes from home unless said):

  | level | live hours | live gold an hour | live value an hour (items) | live deaths an hour (PK) | live pet deaths an hour | simulated gp a game hour | simulated deaths a game hour |
  |---|---|---|---|---|---|---|---|
  | Maus 2 | 1.5 | 81,252 | 126,556 (36 %) | 2.0 (3; 1) | 0 | ~73k | - |
  | Maus 3 | 46.3 | 97,648 | 146,974 (34 %) | 0.52 (24; 6) | 0.06 | 147,857 | ~0.31 (25 of 160 runs) |
  | Ossuary 2 | 13.4 | 64,872 (Sanctuary weeks among them) | 86,510 (25 %) | 0.30 (4; 2) | 0.37 | 103k | 0 (0 of 56) |
  | Ossuary 3 | 0.4 (4 visits) | 113,328 | 141,287 (20 %) | 2.5 (1; 0) | 0 | 122,545 | ~0.18 (14 of 160) |
  | Inferno 2 | 4.6 | 92,274 | 124,238 (26 %) | 0 | 1.31 | 108,564 | 0 (0 of 96) |
  | Tidal Tomb 1 | 20.4 | 85,946 | 117,314 (27 %) | 0.20 (4; 0) | 0 | - | - |
  | Tidal Tomb 2 | 64.9 | 116,989 | 179,730 (35 %) | 0.20 (13; 3) | 1.03 | 123,030 (120-minute runs) | ~0.03 (3 of 48) |
  | Mount Petram 3 | 6.2 | 131,707 | 191,485 (31 %) | 0.32 (2; 2) | 0.32 | 107k | 0 (0 of 32) |
  | SSC 1 | 6.1 | 65,795 | 95,556 (31 %) | 0.16 (1; 1) | 0 | 150k | 0 (0 of 48) |

  The simulated deaths an hour are runs with a death over run hours (a floor). Live gold an hour is near the
  simulator's gp on Tidal Tomb 2 (117k against 123k) and Inferno 2 (92k against 109k), above it on Mount Petram 3
  (132k against 107k), a third under it on Maus 3 (98k against 148k: there the live full value is the simulator's
  gold) and Ossuary 2, more than half under on SSC 1. Maus 3 dies live 1.7 times as often as simulated. No zone of a
  hunted floor with 60+ minutes is at half its floor's value an hour or less.

### Value a kill: the loot items on the corpses and in the crawl's model (2026-12-16)

docs/NIGHTLY_TODO.md Done "most-gold-an-hour", its Decide.

- **The corpses carry loot items** (`World._loot`; `sim.world.LOOT_ITEMS`, on). `sim/value_scan.py --loot-table`
  writes `data/sim/<scenario>_loot.json` from the runner's live kills (the store to 2026-12-16 04:00; mausoleum,
  ossuary, inferno): per level, each type with 30+ kills there (else 30+ on the dungeon's levels together) its items
  under 10,000 gp a piece, each with its share of the type's kills, its mean amount, its price now and the name the
  client showed it by; the level's pool of those for a thin or unseen type; and the level's big drops (10,000+ a piece,
  a chance a kill alike for every type; the 100,000+ jackpots left out: one 399,999 bottle in 5,020 Maus 3 kills would
  swing a batch by a tenth). A level with under 300 kills (Ossuary 3: 50, Inferno 1: 26) takes its pool and big drops
  from the whole dungeon's. Each of our corpses gets each row's item with its share as the chance, the n-th corpse from
  its own seed, so runs of one seed give their n-th kills the same big drops whatever came between. The items go out
  with their hue and their names (0xFF sub 0x15, `packets.names`), weigh in the pack (tiledata), count as
  `items_looted_gp` when lifted and `items_banked_gp` at the landing home, as the gold does; run.py's rows and `all:`
  carry them and `value_banked_per_h`. `seed_prior` copies the store's prices and names the copied loot events' items
  by the store's `names` events, so the runner prices them as live. `--set sim.world.LOOT_ITEMS=False`: gold only.
  - Small items a kill / big drops a kill in the tables: Maus 3 116 / 306 gp, Ossuary 3 79 / 130 (the dungeon's),
    Inferno 2 98 / 162. Items' share of the simulated value banked: Maus 3 29 % (live 34 %), Ossuary 3 17 % (live 20 %,
    4 visits), Inferno 2 25 % (live 26 %).
  - What the items cost in time (seed 17, 96 runs a level, the runner as shipped, gold-only corpses -> with items):
    gold banked a game hour Maus 3 139,092 -> 134,318, Ossuary 3 120,796 -> 120,381, Inferno 2 109,225 -> 107,059;
    kills an hour 154 -> 152, 173 -> 173, 185 -> 182; value banked an hour 139,092 -> 189,514, 120,796 -> 145,524,
    109,225 -> 143,140. Runs with a death 25 -> 28, 6 -> 4, 0 -> 1; pet deaths 6 -> 1, 38 -> 23, 28 -> 14 (trajectories
    part early: pet deaths swing this much between seed blocks of one setup, below).
- **Value a kill in the crawl's model** (`crawl.VALUE_ITEMS`, **off**; docs/HUNT_LOOP.md "Crawl"): `Model.add_value`
  learns the kill's gold and the items taken at their `loot:<name>` price, the 10,000+ ones pooled over every kill;
  `Crawl.seek` scores by it. Before: gold coins alone (`--set crawl.VALUE_ITEMS=False`, the shipped default); after:
  `--set crawl.VALUE_ITEMS=True`. `--team "AlaFlambe, Bussin" --prior <store> -- --vet-range 5`, 30 game minutes,
  96 runs from seed 17 (Inferno 2 also from 113 and 209), the same code otherwise:

  | level, seeds | value banked a game hour | gold | items | kills an hour | runs with a death | runs with a pet death (pet deaths) |
  |---|---|---|---|---|---|---|
  | Maus 3, 17 | 189,514 -> **191,266** (+0.9 %) | 134,318 -> 133,802 | 55,196 -> 57,464 | 152 -> 152 | 28 -> 27 | 1 -> 2 (1 -> 2) |
  | Ossuary 3, 17 | 145,524 -> **147,704** (+1.5 %) | 120,381 -> 121,222 | 25,143 -> 26,481 | 173 -> 172 | 4 -> 3 | 19 -> 21 (23 -> 22) |
  | Inferno 2, 17 | 143,140 -> **144,490** (+0.9 %) | 107,059 -> 107,151 | 36,081 -> 37,339 | 182 -> 183 | 1 -> 0 | 13 -> 18 (14 -> 21) |
  | Inferno 2, 113 | 153,760 -> **154,173** (+0.3 %) | 108,556 -> 108,819 | 45,204 -> 45,353 | 184 -> 186 | 1 -> 1 | 13 -> 12 (19 -> 21) |
  | Inferno 2, 209 | 144,589 -> **146,624** (+1.4 %) | 106,130 -> 106,217 | 38,460 -> 40,407 | 182 -> 181 | 2 -> 2 | 11 -> 10 (11 -> 12) |

  Value banked an hour rose in all five blocks (each alone within its noise: the paired per-run difference +768 ±
  4,473, +2,044 ± 3,552, +2,461 ± 1,901, +415 ± 879, +2,275 ± 1,401), runs with a death never rose; Inferno 2's pet
  deaths did, 44 -> 54 over 288 runs (runs with one 37 -> 40), 18 of 21 in the seed 17 block to an infernal chosen as
  before (12 of 14; its kills 764 -> 789 of 9,587 -> 9,799, its place in the ranking second to last either way). It
  shipped off under the then rule (no more pet deaths) and is **on** since 2026-12-16 (user: "I'm not concerned about
  pet deaths, remove whatever rule is preventing you from keeping changes that only increase pet deaths and turn on
  that ranking feature"): `crawl.VALUE_ITEMS = True`. Why the gain is small: every type gets about the same items for its gold (Maus 3's counted types
  26-263 gp of small items a kill against 700-1,600 gold), and the pooled big drops add the same to every type, so
  the ranking moves only where a fast kill gains (the order by value an hour by the store's estimates, Inferno 2:
  boiler, fire crawler, infernal gargoyle, firestorm by gold; boiler, infernal gargoyle, fire crawler, firestorm by
  value).
- **The cost of a kill** (`crawl.KILL_COST`, **off**): value a kill less the heal potions for its hits lost (10 gp a
  27.5 hits: the store has no potion price, the lesser heal's at the Shelter healer is the only one on record), and
  the types in 2+ of our monster deaths within 120 tiles of the spot at a rate a kill over the place's avoided (Maus
  3's spot: vampire countess, graverobber, shadowguard, vampire bat, tormented soul, void slime, nightstalker,
  blightmare, reanimated daemon; none at Ossuary 3's or Inferno 2's). On the after rows (seed 17, VALUE_ITEMS on):

  | level | value banked a game hour | runs with a death | runs with a pet death (pet deaths) |
  |---|---|---|---|
  | Maus 3 | 191,266 -> 187,276 (-2.1 %) | 27 -> **21** | 2 -> 1 (2 -> 1) |
  | Ossuary 3 | 147,704 -> 147,519 | 3 -> 3 | 21 -> 19 (22 -> 20) |
  | Inferno 2 | 144,490 -> 144,469 | 0 -> 0 | 18 -> 18 (21 -> 21) |

  It fails the value test (Maus 3 banks less), so it ships off. It took a quarter of Maus 3's runs with a death away;
  with the scenario's 21 minutes a death costs beyond the run (`reds.death_downtime_s`) Maus 3's value an hour net is
  155,275 -> 159,408. The potions' part is a few gp a kill (55 hits: 20 gp), nothing beside a kill's 700-2,000.
- **Zones** (report only): no zone of a hunted floor with 60+ minutes is at half its floor's value an hour or less
  (the nightly scan); `Crawl.choose` keeps its order.

## The Ossuary: the hierarch's channel and the beetle's charge (2026-12-16)

Logan died on level 3 at 14:31:24 (hunt-20261216-134533-0090) to one hierarch's `*channels ancient fire*`, 2 off the
pets it took, under `TARGET_AREA`'s 2+ from the scenario's radius 1; the run review found 9/100 and 25/100 the same
way that run and a colossal blazing beetle's charge on him 7 times (docs/NOTES.md "The Ossuary: dead to a hierarch's
channel 2 off the pets (2026-12-16 14:31)").

- `ossuary.json` `specials.hierarch` channel: `radius` 2 (was 1), `target_sight` false (new in `World._burst_target`:
  its ticks check reach alone, not the hierarch's sight of its target; live 20 of 257 ticks on targets our map had out
  of its sight), `"emote_step": true`. `specials."colossal blazing beetle"` charge: `radius` 3 (new in
  `World._charge`: each of us within 3 of its target's tile, not 1 of the landing), `damage_player` [18, 50, 31].
- The runner: `TARGET_AREA` keeps 3+ off the pets within 12 of an awake hierarch, `TARGET_EMOTES` steps 3+ off them at
  its emote (window to the sixth tick), and a keep past `STEP_IN_AREA_MAX` sends the pets alone at an idle one (no
  step-in or front walk); `CHARGE_R` 4+ off the pets in a beetle's jump; `VET_US_FIRST` (no vet on a pet at 75 %+
  with a number on Logan within 1.5 s or a landing due on his tile); `BARD_STEP_CHANNEL` (no bard step into a
  channelling hierarch's sight).

**Batches** (Ossuary level 3, `--runs 96 --jobs 4 --team "AlaFlambe, Bussin" --prior harness/data/harness.db --
--vet-range 5`, seeds 17 and 2001). "main" is main (3cc7928) with its own scenario; "old runner" is this change's
scenario and simulator with `--set` main's rules back (`tamer.TARGET_AREA`/`TARGET_AREA_FAR` with the hierarch at
(12, 2), `TARGET_EMOTES` without its channel, `CHARGE_R={}`, `VET_US_FIRST=False`, `BARD_STEP_CHANNEL=False`); "after"
the change. A game hour on the level.

| seed, arm | runs with a death | pet deaths | on Logan / h | hierarch on Logan / h | its channel on Logan / h | value banked / h |
|---|---|---|---|---|---|---|
| 17, main | 7 | 23 | 866 | 124 | 70 | 143,101 |
| 17, old runner | 9 | 34 | 1,198 | 474 | 419 | 140,846 |
| 17, after | 9 | 38 | 977 | 229 | 172 | 137,072 |
| 2001, main | 10 | 25 | 882 | 136 | 83 | 140,854 |
| 2001, old runner | 10 | 32 | 1,188 | 429 | 378 | 141,607 |
| 2001, after | 6 | 19 | 889 | 200 | 147 | 141,673 |

- On the corrected model the change takes runs with a death 19 -> 15 of 192, the hierarch's damage on Logan -52 %
  (its channel -61 %), all damage on him -21 %; value an hour 141,227 -> 139,373 (-1.3 %, inside a block's spread);
  pet deaths 66 -> 57. Deaths with hierarch ticks aimed at a pet beside him (`bystander_15s`) 16 -> 5; the hierarch
  deaths left (8 and 4) are channels aimed at Logan himself, which follow him (live: 1-3 of 41 channels).
- Against main's runs the hierarch's numbers rise: main's simulator had its ticks reach 1 and need sight, so the cover
  broke them; live they don't (the scan above). That arm isn't the runner's before.
- The beetle charges too seldom on level 3's seeds to measure (0-3 an hour on Logan in every arm); test_sim
  `test_beetle_charge_keep` holds its keep at the live tiles.

## The Ossuary: four run-review rules (2026-12-16)

Run reviews hunt-20261216-143248-b5b5 and hunt-20261216-144044-ce82 (docs/NOTES.md "The Ossuary: four rules from the
2026-12-16 afternoon run reviews", "The Ossuary: the radiant burrowbug's Fiery Dig (2026-12-16)").

- **The world:** `ossuary.json` `specials."radiant burrowbug"` (n=7 live): a `burst` on its target with `telegraph_s`
  1.75-2.03 (its centre the target's tile at the emote), radius 2, up to 3 targets, `first_s` 0.7-0.8, every 15.65 s,
  Logan 33-40, the pets 46-55, and `dig` `under_s` 0.50-0.56: `World` sends the bug under (0x1D, unhittable) then and
  brings it up on the centre with the hit (`Mob.dig_land`, `World._dig_up`).
- **The runner:** `tamer.DIG_MARK`, `RETREAT_DRY`, `APART_FAR`, `POPS_UNSHOT` + `CASTER_CLOSE` 2, all on (the last three since
  the per-rule ablation below); docs/HUNT_LOOP.md.

**Batches** (`--scenario ossuary [--level 2] --runs 96 --jobs 4 --careers 4 --team "AlaFlambe, Bussin" --prior <the live
store> -- --vet-range 5`, the new scenario data in both arms; "before" `--set tamer.DIG_MARK=False --set
tamer.RETREAT_DRY=False --set tamer.APART_FAR=False --set tamer.POPS_UNSHOT=False --set tamer.CASTER_CLOSE=0`, "after"
all four on, `RETREAT_DRY` below `--retreat-at`):

| level, seeds | runs with a death | on Logan / h | embalmer's spell / h | hunters' melee / h | pet deaths | value banked / h | step-ins with Logan taken |
|---|---|---|---|---|---|---|---|
| 3, 17 before | 4 | 1,048 | 22 | 1 | 41 | 151,884 | 342 |
| 3, 17 after | 6 | 944 | 15 | 3 | 34 | 154,089 | 263 |
| 3, 113 before | 4 | 1,016 | 22 | 1 | 52 | 149,879 | 362 |
| 3, 113 after | 5 | 903 | 22 | 2 | 24 | 155,940 | 264 |
| 2, 17 before | 1 | 355 | 10 | 37 | 1 | 99,586 | 154 |
| 2, 17 after | 2 | 317 | 8 | 31 | 0 | 103,764 | 148 |
| 2, 113 before | 0 | 359 | 11 | 40 | 0 | 86,723 | 168 |
| 2, 113 after | 3 | 404 | 9 | 43 | 1 | 94,118 | 174 |

- Value an hour up in all four blocks (+1.5 to +8.5 %), damage on Logan down on level 3 (-10, -11 %), pet deaths 94 -> 59;
  but runs with a death 9 -> 16 of 384 (level 3: hierarchs' channels in 8 of the 11 after; level 2 113: two of the
  three to hunters' and huntresses' melee). By the keep rule (AGENTS.md: no more runs with a Logan death) the three
  rules that act in every fight shipped off at first (on since the ablation below): `RETREAT_DRY`, `APART_FAR`, `POPS_UNSHOT`. Untraced which
  of them costs the deaths [INFERENCE: `APART_FAR`'s 'All Stay' after a hunter's wake, the level 2 melee deaths]; a
  per-rule ablation is the next step.
- `RETREAT_DRY` below `--heal-at` as the review asked (level 3, seed 17): runs with a death 4 -> 6, retreats 18 -> 131, 5 of
  the 6 deaths with a retreat in their last 15 s, three begun at 63-79 hits from a jackal spirit that followed.
- The burrowbug isn't fought in these batches (met 88-95 times a block, never woken: no kill, no dig), so `DIG_MARK`
  acts in none of them. **The bug fights** (`sim/fightbug.py`, the live 14:43:07 layout, both bugs woken as live, 90 s,
  seeds 1-96): before (`--set tamer.DIG_MARK=False` and the others off) 216 digs, 52 on Logan (1,202), 2,827 on him,
  lowest under 50 in 3 runs (median lowest 78); after 246 digs, 9 on Logan (251), 558 on him, none under 50 (median
  100); no death either way. `DIG_MARK` ships on.
- Tests: test_sim `test_burrowbug_dig_step`, `test_retreat_dry`, `test_hunter_net_apart`, `test_embalmer_unseen_steps`
  (each its rule on and off).

## The Ossuary: the pillared hall boxed (2026-12-16)

Three live deaths to hierarchs on level 3 that day (14:31:24 at (5671, 1067), 17:38:36 at (5653, 1100), 17:47:01 at
(5659, 1100) on the corpse walk; docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets", run reviews
hunt-20261216-173348-4685 and hunt-20261216-173934-4085). A third `--crawl-avoid` box, `5645 1078 5662 1102`: the
pillared hall north of the arrival (x 5645-5662, y 1078-1093: the hierarch spawns (5660, 1085) and (5646, 1081), a
lich magus and phantasms) and the corridor up to it from the arrival's side to y 1102, the tiles in a hierarch's sight
there (the two later deaths were on (5653, 1100) and (5659, 1100), 11-13 off the one on (5657-5660, 1086-1089)). No
waypoint in it, nothing standing in it pulled; routes still cross it where there is no other way (the hall is the way
north). "crawl: keeping out of 3 box(es), 2212 floor tiles" (2 boxes: 1926); 156 waypoints of 161, the rest of the
floor reachable.

Level 3 (the default), AlaFlambe and Bussin, `--vet-range 5`, `--prior` the main store, 96 runs a seed block:

| | seeds 17-112 | seeds 2001-2096 | both: runs with a Logan death | value banked a game hour | kills an hour |
|---|---|---|---|---|---|
| two boxes (before) | 9 | 6 | 15 of 192 | 139,365 | 171 |
| the hall boxed too | 5 | 5 | 10 of 192 | 144,351 | 169 |

Before, 6 of the 15 deaths were inside the box (the hall itself, (5645-5655, 1078-1091)), 8 just outside it (the
rooms north at (5630-5664, 1051-1072), the hall's mouths at (5640, 1081) and (5663, 1085)) and 1 in the two-layer room;
after, none inside it, 9 in the rooms north and west of it ((5614-5672, 1059-1075): hierarchs, the sightless seer, a
blightwalker) and 1 in the two-layer room. The box ships in the level's command (docs/OVERSEER.md §5, the
ossuary-shift skill) and `ossuary.json` `runner.crawl_avoid` (the simulator's level 3 default since).

## The Ossuary: the run-review rules' per-rule ablation (2026-12-16)

For "The Ossuary: four run-review rules (2026-12-16)" above: **the per-rule ablation** (the same evening, origin/main 14fd322, which has the hierarch's channel at radius 2 and the
beetle's charge at 3: a harder level 3 than the batches above). Each rule alone on against all off (main's defaults then:
`DIG_MARK` on, the other three off), the same four blocks, 96 runs each, `--jobs 4 --careers 4`, four blocks at once:

| arm | L3 s17 deaths | L3 s113 | L2 s17 | L2 s113 | runs with a death | on Logan / h | value banked / h | pet deaths |
|---|---|---|---|---|---|---|---|---|
| all off | 12 | 12 | 1 | 1 | 26 | 686 | 114,624 | 82 |
| `RETREAT_DRY` | 9 | 8 | 1 | 1 | 19 | 699 | 118,001 | 106 |
| `APART_FAR` | 8 | 7 | 1 | 1 | 17 | 683 | 120,341 | 97 |
| `POPS_UNSHOT` + `CASTER_CLOSE` 2 | 12 | 9 | 2 | 0 | 23 | 683 | 119,697 | 106 |

(on Logan and value an hour: over the four blocks' game hours.) Each alone has fewer runs with a death than all off and
more value an hour, so all three ship on. Step-ins with Logan taken first: all off 1,013, `APART_FAR` 811 (the net and
the dig's first throw). The three together were not batched on this main; the earlier all-four batches (that section, the
older main) had more runs with a death than all off, so the next Ossuary batch should watch the combination.

## The Ossuary: the stop before an idle hierarch's sight (2026-12-16)

Run reviews hunt-20261216-173348-4685 (finding 1) and hunt-20261216-173934-4085 (finding 1): the patrol and the corpse
walk stopped for "a hierarch would see us" only on the tile in its sight, backed off, and walked in again until it
woke on Logan. `tamer.AHEAD_STOP` (docs/HUNT_LOOP.md "Before the step"): the stop a tile before an idle shy monster's
first sight for the kinds the step-in doesn't take (the hierarch), the crawl's waypoints and seeks out of a kept one's
sight while another is left, the seek's repeat guard (`Crawl.seek_off`), and on into its sight when no way round is
left. A first version stopped before every shy kind's sight (the lich magus, pyromancer, rag witch too): ~1,000 stops a
run, the walk standing there with nothing to take them up (the step-in starts in their sight); a second spun through
every waypoint in a second where the Mover's route crossed the sight though a way round existed. Both dropped.

Level 3, AlaFlambe and Bussin, `--vet-range 5`, `--prior` the main store, 96 runs a seed block (runs with a Logan
death; value banked a game hour):

| | seeds 17-112 | seeds 2001-2096 | both | value an hour | kills an hour |
|---|---|---|---|---|---|
| two boxes, before | 9 | 6 | 15 of 192 | 139,365 | 171 |
| two boxes, `AHEAD_STOP` | 6 | 2 | 8 of 192 | 140,725 | 168 |
| three boxes (the hall boxed, shipped), before | 5 | 5 | 10 of 192 | 144,351 | 169 |
| three boxes, `AHEAD_STOP` | 3 | 3 | 6 of 192 | 144,081 | 167 |

With it, 1,127 stops before a hierarch's sight over the 192 runs (two boxes) and 611 "every way on runs through the
sight ... going on". Ships on with the hall box. test_sim `test_hierarch_sight_ahead` (the 17:38 and 17:47 tiles: the
stop a tile before, the hierarch kept off; without it, the stop on a tile in its first sight).

On main after b9fe10f (RETREAT_DRY, APART_FAR, POPS_UNSHOT + CASTER_CLOSE on) with the three boxes, the same seeds:
`--set tamer.AHEAD_STOP=False` 1 + 5 = 6 of 192 runs with a death, 145,560 an hour; on 4 + 3 = 7, 147,021 (chance
alone moves a pair of blocks by about 4). Three of the 7 died in and below the hall (the corridor at (5655-5657,
1094-1099), (5646, 1089)): with both hall hierarchs in view and no way north round them the crawl goes on
("every way on ... going on"), the back-offs from the second one run out (`BACK_OFF_HOLD_S`) and both wake. Over the
three comparisons together, 31 runs with a death off and 21 on.

**The three together** (origin/main b9fe10f, with the pillared hall boxed on level 3, e14ac4d; all three on as shipped
against all three off, the same four blocks, four batches at once at `--jobs 4`):

| arm | L3 s17 deaths | L3 s113 | L2 s17 | L2 s113 | runs with a death | on Logan / h | value banked / h | pet deaths |
|---|---|---|---|---|---|---|---|---|
| all three off | 8 | 5 | 1 | 1 | 15 | 621 | 120,686 | 60 |
| all three on | 6 | 9 | 2 | 0 | 17 | 593 | 121,556 | 80 |

More runs with a death with them on. Of the 17, 7 had a retreat in their last 15 s (seeds 43, 139, 178, 190, 192, 200
and level 2's 41), against 3 of the 15 off (48, 110, 191, the old rule's): the extra deaths trace to `RETREAT_DRY`, which
ships off again. `APART_FAR` and `POPS_UNSHOT` + `CASTER_CLOSE` 2 stay on (holds in the last 15 s alike both ways: 4 on,
3 off). Hierarchs top 12 of the 17 on and 11 of the 15 off.

## Time Dungeon (2026-12-18)

User 2026-12-17: "Model the Time dungeon I have been in several times today. We only need to model the parts I've
played live. We need the runner to be able to crawl the part of level 1 I've been playing, and for all the mob
mechanics to be accounted for, including in the simulator." The eighth scenario, `harness/data/sim/time.json`
(`--scenario time`), is built from Logan's seven hand trips of 2026-12-17 (capture `20261217_130323`, 21:09-22:31;
docs/NOTES.md "Time Dungeon: level 1 by hand (2026-12-17)"). The skill `time-shift` runs it live.

- **Map and bounds.** Level 1 by a flood fill from the arrival (7338, 1220): x 7221-7531, y 1061-1426 (the level
  box). The runner hunts its **east part** only, the corridors the user hunted on trips 3-7 (57 minutes), through
  the new `--crawl-box X0 Y0 X1 Y1` (repeatable; `loop_hunt`, `crawl.Crawl.keep_in`: a tile outside every box is boxed
  to the crawl, as a `--crawl-avoid` box is; `scenario.LEVEL_RUNNER_KEYS` `crawl_box`, `run.py --no-crawl-box` hunts
  the whole level): (7334-7442, 1196-1224), (7334-7363, 1162-1203), (7381-7396, 1174-1203), (7334-7404, 1222-1259).
  Its `area` (7334-7442, 1162-1259) is where the batch counts the hunt. The west part (the undead) is spawned and
  modelled but not crawled.
- **In and out.** `runner.enter_via` [3523, 1914] (the entrance outside, `teleporters.json`), `leave_gates` (7354,
  1212) and the arrival's own (7338, 1220) (dropped once, "The earth elemental's reach" below; a second again since the
  walk out turns to it, "The walk out by the arrival's gate" below), `gate_dest`
  Totem, the recall rule (beside a golden gate only, `test_time_recall_rule`). The simulator stands
  a tome row "Time Dungeon" (3523, 1915) in for the runebook rune Logan uses live (`--enter-recall 0x409678B1`).
- **Spawns.** 50 points where the creatures stood when first seen (east: 8 greater headless, 7 earth and 6 air
  elementals, 6 corpsers, scouts and soldiers, a medic, 2 water elementals; three feral mongbats with `respawn_s`
  3000-3600, seen once; west: the undead). `defaults.respawn_s` 300-420 (the scouts' re-seen spots).
- **`time_kb.json`**: `kb_scan.py --location "Time Dungeon"` (204 wiki rows), then 13 rows' `hits` by hand from the
  capture's kills (1.46-1.82 x the wiki's: `capture.note` on each; crypt wraith, skeletal wizard, apostate medic and
  greater water elemental x 1.5, never killed in view [INFERENCE]). **A kb_scan rerun drops them**: put them back.
- **`time_observed.json`**: `calibrate.py --scenario time` (14 types). `pet_ref` is AlaFlambe (Phoenix/Incubus, level
  15): with the default gravebug the pets took twice the live damage.
- **The mechanics** (`specials`; each entry's `note` gives its evidence and n; the know entries #17258-#17282). New
  in `sim/world.py` for them:
  - **Knockback** (`_knock`, `_knock_step`; a `spray`'s or `burst`'s `knockback`: `{tiles, step_s, hold_s,
    collide_*}`): each victim pushed straight away from the source a tile a `step_s`, a 0x77 for Logan, held with the
    Hinder icon (19) for `hold_s`; a wall ends the push with one more number (`collide`). The greater headless's slam
    (4 tiles, 90-degree cone 4 long), the earth elemental's (2 tiles, cone 12 long and its own ring of 2, `ring_s`
    0.023), the air elemental's gust (3 tiles, everyone within 3), the apostate soldier's shield bash (2 tiles, its
    target).
  - **Riders on a burst**: `stun` (the skeletal lord's heavy attack), `poison` (the corpser's fumes, Greater, no
    number), `accuracy` (the soldier's bash: its target's hit chance -14 % for 8 s), `self_buff` (the soldier: swing
    x 0.83 and +25 armor for 8 s), `target: "player"` (the air elemental's storm on Logan), `prefer_unpoisoned`;
    `while_calm` specials go on while it is pacified (the corpser's fumes, live).
  - **`traps`** (the apostate scout's spike traps): 0.65 s after its cue 1-2 markers (0x0F3F hue 1109, then 2406, 1.5
    s) on tiles 1-2 off the one of us nearest it, then hidden; Logan onto one: 39, a bleed of 5 x 20, his armor -25
    for 60 s (`pierce`), the pets within 1 of it hit too; a pet sets none off; one use; they outlive the scout
    (lifetime 900 s [INFERENCE]).
  - A spray's `alt` (the headless's cleave), `frames`, `text`, `near_r` (the earth elemental's own ring); the spray
    cooldown keyed by its `id` (before, two sprays of one type shared one cooldown by kind: a bug for every scenario
    with an `id`'d spray).
  - `ranged.hit_chance_player`: the share of the air elemental's volleys at Logan that number him, 0.6 (3 of 5 live;
    `spare_player`, none on him, until "The air elemental's volley on Logan (nightly 2026-12-26)" below).
- **Runner** (docs/HUNT_LOOP.md "Pets", "Time Dungeon's slams, gusts and traps"): the headless's cone (`SPRAY_R` 4,
  kept as Cavernam's crag daemon's band before it wakes, `SPRAY_WAKE`) and the earth elemental's (`SPRAY_R` 12,
  `SPRAY_CUE_ONLY`: its whole cone only from its cue until its wave is past, else its first 7 tiles,
  `SPRAY_IDLE_R`), knockbacks not read as teleporters (`agent_link.KNOCK_TEXTS`), scouts' traps off the routes
  (`tamer.SCOUT_TRAP_*`), the air elemental's storm not a ground mark (`target: "player"`).

### Runs for a shift

Level 1 east, AlaFlambe and Bussin, 48 runs of 30 game minutes from home, seed 17, `--vet-range 5`, the live
store as prior, per hour on the level:

| earth elemental's cone | runs with a Logan death | pet deaths an hour | kills an hour | on Logan an hour | gold banked an hour |
|---|---|---|---|---|---|
| none (the headless's alone) | 22 | 15.0 | 72 | 2,104 | 116,038 |
| from its cue only | 24 | 15.3 | 71 | 1,660 | 111,386 |
| ... and the volley spares Logan | 15 | 16.8 | 71 | 1,585 | 125,492 |
| ... and its first 7 tiles between cues (shipped) | **14** | 19.8 | 70 | 1,405 | 123,583 |

Its whole cone kept while it is awake (and before, as a band sprayer's): 19 of 24 runs with a death, pet deaths 23.2
an hour (the stand-off out of an 11-tile cone took Logan beyond the vet supplies' reach of the pets, the pets died and
the monsters turned on him). Without the headless's cone either: 8 of 24 against the headless's alone 8 of 24, on
Logan 2,611 against 2,007 an hour: the headless's cone stays. `--pull-budget 1` (from 3): 16 of 48, no change.

The shipped runner against the user's 57 minutes (`run.py` `compare`, the scenario's `trip`): kills 69.5 an hour
(live 69.3), on Logan 1,405 (1,487), heal potions 22 (26), vet supplies 326 (223). On Logan by attacker: earth
elemental 883 (live 780), air elemental 223 (156), headless 156 (312, a trap's bleed in it), scout 48 (137 and its
trap 139). The 14 deaths (seeds 17, 18, 21, 22, 33, 44, 47-50, 52, 54, 58, 62; 0.63 an hour): the earth elemental
top in the last 15 s of 11, the headless of 3. The user's one hour by hand had none in the east; a rate of 0.63 an
hour leaves that a 55 % chance, so the hand trips neither confirm nor refute it.

`ability_audit.py --scenario time --level 1`: 23 abilities of 9 creatures, 18 with no gap; since 2026-12-18 ("The
air elemental's storm" below) 20 of 20. The headless's '*enraged*' is a state emote (`aggro.STATE_EMOTES`: +25 %
damage and swing speed for 30 s from its first damage, no hit of its own; in `melee_observed` every swing measured was
an enraged one), as is the medic's '*barding break ended*'; its '*prepares to cleave*' is the slam spray's `alt`,
which the audit reads as a row of its own; the soldier's '*presses forward!*' is its bash's hit line (the bash's
`also`, an emote list the audit takes as more names of that ability).

Not modelled (seen too little): the medic's heal (none seen), what wakes the mongbats (n=1), a soldier's bash on Logan
(none), the skeletal wizards (never fought), other players.

Tests (`test_sim`): `test_time_recall_rule`, `test_time_slam_knockback`, `test_time_knock_not_teleporter`,
`test_time_spike_traps`, `test_time_earth_slam_reach`, `test_time_earth_slam_front`, `test_time_headless_slam_round`, `test_time_corpser_fumes`,
`test_time_leave_gate_switch`, `test_time_hunt`.

### The earth elemental's reach (2026-12-18)

The first live run (docs/NOTES.md "Time Dungeon: first live run (2026-12-18)") showed the earth elemental's slam
reaching 12 down its facing cone, not 11 (both captures: in the cone 12 off 6 of 7 of ours hit; a circle fits worse):
the slam's `radius` 12, `SPRAY_R` and `SPRAY_AIM_R` 12. From 9 off on its line no tile out of its 12 is in time, so the
step-out on its cue walks each route against the hit's ring and judges where its knockback would leave Logan in the
idle monsters' eyes (`SPRAY_KNOCK`, `KNOCK_LANDING`), and a heavy idle monster (weight 3.0) counts in every stand-off
out to its aggro range + 3 (`STANDOFF_HEAVY`; live the step-out stood Logan 12 off a second, idle earth elemental and the
hit's push woke it). Same 48 runs, seed 17, `--vet-range 5`, per game hour:

| runner, simulator | runs with a Logan death | pet deaths an hour | kills an hour | on Logan an hour (the slam) | gold banked an hour |
|---|---|---|---|---|---|
| old runner, old slam (radius 11) | 20 | 17.1 | 70 | 1,242 (596) | 117,631 |
| old runner, the slam's 12 | 20 | 19.5 | 69 | 1,748 (1,075) | 117,612 |
| reach 12, the knock landing, the heavy margin (shipped) | **16** | 17.2 | 71 | **1,300** (659) | **123,046** |
| ... without the heavy margin (`STANDOFF_HEAVY` off) | 21 | 15.7 | 72 | 1,303 (668) | 116,238 |
| ... and its whole cone between cues (`SPRAY_IDLE_R` 12) | 25 | 13.2 | 69 | 1,202 (523) | 100,971 |
| shipped, with the arrival's gate as a second leave gate | 18 | 17.2 | 70 | 1,386 (750) | 123,285 |

(`SPRAY_IDLE_R` 9 with the knock rule's first cut, before the ring timing: 22.) The second leave gate: the leave's walk
median 94 steps and 77 s (24 of 65 leaves by the arrival's gate) against 149 steps and 265 s by (7354, 1212) alone
(`leave_events`), deaths on the leave 7 against 8 of the leaves. Seed 117 (48 runs, the return rule of 895c0e2 in
both): one gate 16 runs with a death, 120,808 gold banked an hour; both gates 24 and 106,607. Over the two seeds 32
against 42 of 96: **dropped**, the live command keeps (7354, 1212) alone [INFERENCE: the shorter walk back west
through the corridors already cleared meets the respawns there]. The old runner's 20 against 14 in "Runs for a shift"
above on the same seeds: [INFERENCE] the working tree's other changes since then.

### The air elemental's storm (2026-12-18)

The storm (`specials."greater air elemental"` `storm`: `target` "player", radius 4, every 26.5 s) had no runner rule
(the audit's one `no rule`). Both captures (20261217_130323 by hand, 20261218_103034 with the first live run; know
#17290), replayed with every 0xC0 from an air elemental kept: 7 storms on ours, each **one fireball at Logan and one at
each of ours within 4 of him at one instant**, landing 0.45-0.50 s later (Logan 20-27 as seen, the pets 30-40), Logan
4-12 off it; Bussin 8 off Logan and 3 off the elemental spared (21:25:37), so it is centred on him, not round itself.
No cue a step could use: its cast animation 6 at -2.75 s and -1.2 s comes before its other casts too (165 of them), and
the fireballs follow their targets. So the player's answer is where Logan stands (playbook P8): **5+ off the pets while
an awake one has him in its 12** (`tamer.PLAYER_AREA`, `PLAYER_AREA_ON`; `Team.target_zone`: each live pet an area
zone of 5, "area hit on us: the awake greater air elemental ... keeping 5+ off the pets"). test_sim
`test_time_storm_keep` (fails without it: Logan 2 off the pets, each storm on all three). 48 runs, `--vet-range 5`,
the live store as prior, per game hour:

| seed | runner | runs with a Logan death | pet deaths an hour | kills an hour | on Logan an hour (the storm) | value banked an hour |
|---|---|---|---|---|---|---|
| 17 | no storm rule | 16 | 16.3 | 70.1 | 1,356 (207) | 119,498 |
| 17 | as a `TARGET_AREA` entry (12, 5) | 15 | 18.1 | 70.4 | 1,427 (176) | 116,612 |
| 17 | `PLAYER_AREA` (shipped) | **12** | 19.1 | 69.3 | 1,414 (206) | **120,696** |
| 117 | no storm rule | 22 | 18.7 | 69.6 | 1,560 (247) | 105,255 |
| 117 | `PLAYER_AREA` (shipped) | **21** | 18.4 | 69.4 | **1,468** (186) | **116,165** |

Over the two seeds: runs with a Logan death 38 -> 33 of 96, value 112,492 -> 118,640 an hour, on Logan 1,456 ->
1,438; the air elemental in the last 15 s of 11 deaths -> 3. As a `TARGET_AREA` entry (a keep off each pet in its reach
whoever it fights, and with it the step-in's apart, `STEP_IN_AREA_MAX` and the patrol's eye) it cost value: dropped.
The pets' damage from the air elementals a kill of one stayed 389-416 in every batch (most of it its volley on its
target), so the gain is in where Logan stands, not in the storm's own numbers on the pets [INFERENCE]; each seed's
difference is within a batch's spread (~4 runs), both in the same direction. In the same batches the headless's cleave
on Logan is its measured 9 (11.1 song-corrected, n=1; was the pets' 66-72).

### The walk out by the arrival's gate (2026-12-18)

Live twice that day the planned walk out from the south part to (7354, 1212) walked Logan into the idle earth elemental
by the platform's only approach (docs/NOTES.md "Time Dungeon: the leave walk into the gate approach's earth elemental
(live 2026-12-18)"). In the simulator (seed 17, 48 runs, the runner of 41f51fe) the leaves from the south part (y 1225
and on) carried 93 % of the damage on the leave (`run.py`'s `leave_events` `hurt` since then: the numbers on Logan over
the walk's `walk_s`): 36 leaves, 4,273 (119 a leave), median 331 s, 3 of the 4 deaths on the leave; from the corridors
north 22 leaves, 341. That walk (82 route steps from (7379, 1253)) crosses the middle's elementals, the junction's at
(7399, 1223) and the platform's two headless; the arrival's gate (7338, 1220) is as near from there (84) through the
west side's few. With both gates and the leave's pick alone (in-view danger, 10 an idle monster) 22 of 38 south leaves
still took (7354, 1212): the junction's elemental is out of view (18) from the south part. So the runner now prices
an idle monster by its pull weight (`GATE_IDLE_WEIGHTED`: 30 steps for an elemental) and the fought walk out turns to
the other gate when one comes into view on the way ahead (`gate_switch`, docs/HUNT_LOOP.md "Several gates"), the idle
ones seen since the pick priced where last seen. The scenario's `runner.leave_gates` is both gates again. 48 runs,
`--vet-range 5`, the live store as prior, per game hour (on the leave: the walk's median, on Logan a leave, deaths on
the leave and of them planned ones):

| base | seed | runner | runs with a Logan death | pet deaths an hour | on Logan an hour | value banked an hour | walk out | on Logan a leave | deaths on the leave |
|---|---|---|---|---|---|---|---|---|---|
| 8f63e40 | 17 | (7354, 1212) alone | 12 | 19.1 | 1,414 | 120,696 | 245 s | 101 | 5 (3) |
| 8f63e40 | 17 | both, the turn (shipped) | 15 | 17.8 | **1,293** | **123,887** | 54 s | 48 | 6 (4) |
| 8f63e40 | 117 | (7354, 1212) alone | 21 | 18.4 | 1,468 | 116,165 | 192 s | 72 | 4 (1) |
| 8f63e40 | 117 | both, the turn (shipped) | **17** | 19.2 | **1,394** | **126,987** | 35 s | 44 | 8 (2) |
| 41f51fe | 17 | (7354, 1212) alone | 16 | 16.3 | 1,356 | 119,498 | 250 s | 80 | 4 (2) |
| 41f51fe | 17 | both, the leave's pick alone | 17 | 14.4 | 1,398 | 114,663 | 101 s | 46 | 5 |
| 41f51fe | 17 | both, the turn (shipped) | 16 | 15.5 | 1,454 | **123,410** | 70 s | 59 | 4 (1) |
| 41f51fe | 117 | (7354, 1212) alone | 22 | 19.3 | 1,577 | 105,564 | 241 s | 102 | 9 (4) |
| 41f51fe | 117 | both, the turn (shipped) | 22 | 18.3 | **1,459** | **113,919** | 56 s | 36 | 5 (1) |

At the shipping base (8f63e40, the storm rule in) over the two seeds: runs with a Logan death 33 -> 32 of 96, on
Logan 1,438 -> 1,341 an hour, value 118,640 -> 125,349 an hour, the walk out 234 -> 52 s (median; 150 -> 81 steps),
on Logan 88 -> 46 a leave; 91 of 142 leaves by the arrival's gate, 49 turns. Deaths on the leave 9 -> 14 of 120 -> 142
leaves (planned ones 4 -> 6); 8 of the 14 were hurt leaves (3-14 hits at the leave: a fight's end, not the walk), and
the one planned one read (seed 152) began with an awake elemental 3 tiles off at the leave's first step [the other five
not read]. At 41f51fe: 38 -> 38, 1,465 -> 1,456, 112,648
-> 119,035, deaths on the leave 13 -> 9 (planned 6 -> 2). Seed 17 at 8f63e40 alone has 3 more runs with a death and
seed 117 4 fewer: within a batch's spread (~4); value is up in all four comparisons, on Logan in three. Tried and
dropped: the turn without the out-of-view ones (41f51fe: 17 and 22, 39 of 96), and the visit's idle sightings in every
pick (8f63e40: 12 and 26, 38 of 96). Tidal Tomb level 1 (three gates, seed 17, 48 runs): 0 -> 0 runs with a death, on
Logan 390 -> 398, value 100,264 -> 100,322 an hour. The earlier test of the second gate ("The earth elemental's reach"
above) had the pick alone and in-view danger at 10 an idle monster. test_sim `test_time_leave_gate_switch` (the 19:37
layout; fails before: out by (7354, 1212), the junction's elemental awake with Logan 10 off it in its sight).

### The slam still found Logan (2026-12-18 evening)

Live 19:34-19:36 (docs/NOTES.md "Time Dungeon: the slam still found Logan (live 2026-12-18 19:34-19:36)") the front
left Logan a tile behind the pets 9-11 off an idle earth elemental on its line; its first slam came about 1 s after it
woke and the 4-step step-out on its cue was hit on the way (-45, -58, -74). Two changes:

- **The slam goes through walls** (`time.json` slam `sight` false, `world._spray_step`): the three captures replayed,
  of ours in its shape with the map's sight from its tile blocked 7 of 7 hit (in its sight 146 of 184); before, the
  simulator spared Logan out of its sight. The HEAD runner against it (41f51fe, seed 17): runs with a Logan death
  16 -> 17, the slam on Logan 819 -> 983 an hour, on Logan 1,356 -> 1,598.
- **The runner** (docs/HUNT_LOOP.md "Time Dungeon's slams, gusts and traps"): its wake is its cue (`SLAM_WAKE`), and
  the front's hold steps out of its first slam toward the pets before it wakes (`Team.apart`, `SLAM_APART_STEPS`).

48 runs a seed, `--vet-range 5`, the live store as prior, the slam through walls in both, per game hour:

| base | seeds | runner | runs with a Logan death | pet deaths an hour | the slam on Logan | on Logan | value banked |
|---|---|---|---|---|---|---|---|
| 41f51fe | 17, 117, 217 | no slam rule | 63 of 144 | 20.1 | 1,040 | 1,696 | 110,672 |
| 41f51fe | 17, 117, 217 | wake and apart (shipped) | 61 of 144 | 18.7 | 483 | 1,191 | 115,945 |
| 41f51fe | 17, 117, 217 | ... and its 12 along its facing between cues | 56 of 144 | 19.5 | 474 | 1,128 | 120,094 |
| 41f51fe | 17 | ... and its 12 toward the pets beside it too | 27 of 48 | 20.0 | 516 | 1,190 | 106,464 |
| 8f63e40 | 17, 117, 217 | no slam rule | 51 of 144 | 18.2 | 994 | 1,594 | 118,536 |
| 8f63e40 | 17, 117, 217 | wake, apart, its 12 along its facing | 65 of 144 | 19.7 | 495 | 1,219 | 114,322 |

The facing cone between cues won on 41f51fe and lost on 8f63e40 (the storm's `PLAYER_AREA` keeps Logan 5+ off the
pets too; pet deaths with him beyond the vet supplies' reach went up): not shipped, `SPRAY_IDLE_R` stays 7. The wake and
apart rule was shipped on a37b10c before its own confirm batch (the user's call); its numbers there: docs/NOTES.md.
test_sim `test_time_earth_slam_front` (the 19:35:44 layout at the live step-out's pace: fails on the old runner, -58 on
(7376, 1240), as live). `test_time_earth_slam_keep` is gone: it passed only because the simulator's slam stopped at the
wall between Logan and the elemental.

### The time rift (2026-12-18 night)

Time Dungeon's time rift (docs/NOTES.md "Time Dungeon: a time rift's iron automaton (live 2026-12-18 23:16)") is in
the scenario as its `rift` block: its two lines, the 1.93 s from the tear line to the spawns, the spawn effect and its
spawn types (`keys`: iron automaton, bronze automaton, skeletal lord; `scenario.spawn_types` gives them creature specs,
so the ability audit and a test can put them down). `World.time_rift(spawns, tear)` opens one: the tear line over
Logan, then each spawn on its tile with '*Emerges from another time!*' over it, never respawning. The scenario never
fires one by itself: two seen in a day (10:36, 23:16), no rate yet, so the batch's numbers are rift-free. The iron
automaton's one measured swing on a pet (207) is its `melee_observed`; its hits are the wiki's 30,000 (none measured).
test_sim `test_time_rift_flee` (fails on the old runner: no leave in 90 s).

### Time Dungeon: the greater water elemental's surging tide (nightly 2026-12-19)

Run review hunt-20261218-210505-c482 finding 1 and the damage review's `new`, `telegraphed` row (136 an hour on
Logan over the day's runner time): live 21:12:00 the front walk ended Logan 1 off the pets 10 off a greater water
elemental, '*draws in a surging tide*' at 21:12:03.86, -32 and -20 on him 2.95 and 3.67 s later, the pets 41-44 three
times each; 21:20:58 the same. It had no special in `time.json`, so `pet_keep` read 0 for it and no step went on its cue.

- **Measured** (a scratch replay of the 7 cues heard in captures 20261217_130323 and 20261218_190918): 0x36D4 bolts fly
  from it from ~1.5 s, 0x3709 bursts and art 0x547F-0x5482 hue 2814 where they land, over the ground round the pets it
  fights 9 off; numbers on ours 1.94-3.67 s after the cue, two or three each: the pets 31-53 (median 44, n=19), Logan
  20-32 (median 21, n=6), as seen under the 19.1 % song. Logan hit 0-1 off the pets 3 of 3, 3 off 1 of 2, 2 off 0 of 1,
  4 off 0 of 1. 15.1-21.4 s apart (median 15.6, n=4).
- **The scenario**: `specials."greater water elemental"` `tide`, a `burst` centred on its target, reach 12, radius 3
  (the widest that hit, P2), `delay_s` 2.0, `repeat` 2 0.6 s apart, `every_s` 15.6, the numbers song-corrected
  (pets 51-66, Logan 25-40), `emote_step` (tamer.TARGET_EMOTES: on the cue each live pet in its reach a zone of 4 for
  2.9 s) and `area_keep` (tamer.TARGET_AREA: 4 off the pets near an awake one, so `pet_keep` 4 and no front walk at it,
  as Cavernam's silicite).
- **Test**: test_sim `test_time_surging_tide`, the 21:12:00 layout under the live emote lag's longest (0.82 s): with
  the rule its two hits on the pets alone, Logan 5 off them; without it (TARGET_EMOTES and TARGET_AREA without the
  water elemental) -21 -21 on him 1 off them, as live.
- **Batch** (level 1, 96 runs seed 17, `--heal-in-place --vet-range 5 --until-amulet`, the east boxes, the live store
  as prior): with and without the runner's rule the same to the run (62 runs with a Logan death of 96, 1,294 on Logan
  an hour): the simulated crawl meets a water elemental 2.0 an hour (live 5.2) and its tide never reached Logan in
  either. The rule ships on the principle (P1, P8) and the replayed moment; the simulator's water elementals are an
  open gap (their spawns and why the crawl rarely fights them).

### Time Dungeon: the patrol past another player's fight (nightly 2026-12-19)

Live 2026-12-18 22:55:42 (hunt-20261218-225140-f594; docs/NOTES.md "Time Dungeon: the apostate room pulled at once")
the patrol went on to the tile of an apostate captain the fight had just passed over (another player's widow on it), 2
off it, and the steps off the tank from there woke the room behind it; dead 22:57:08. `crawl.PASSED_KEEP` (docs/HUNT_LOOP.md):
the patrol drops a goal at a monster passed over, an awake one passed over is a danger zone of 3, no monster within 10 of
it is sought. test_sim `test_time_passed_over_patrol`. Level 1, 96 runs a seed, `--heal-in-place --vet-range 5
--until-amulet`, the east boxes, the live store as prior, the night's data (the apostate captain and mages spawned),
`--set crawl.PASSED_KEEP=False` against the shipped rule, per game hour:

| seed | runner | runs with a Logan death | on Logan | the apostates on Logan | kills | value banked | pet deaths |
|---|---|---|---|---|---|---|---|
| 17 | old | 58 | 1,256 | 118 | 67 | 95,621 | 19.8 |
| 17 | `PASSED_KEEP` (shipped) | 62 | 1,294 | 103 | 67 | 101,149 | 19.2 |
| 117 | old | 70 | 1,421 | 118 | 66 | 86,340 | 21.3 |
| 117 | `PASSED_KEEP` (shipped) | 65 | 1,365 | 76 | 65 | 92,572 | 19.8 |

Over the two seeds runs with a Logan death 128 -> 127 of 192, value 91,217 -> 96,946 an hour (+6 % in each seed), the
apostates on Logan down in both: kept by AGENTS.md's rule. The scenario has no `others` block, so the batches have no
other player's fight: they measure the rule on the fight's other pass-overs (out of our sight, pinned, blocked on the
way), not the live widow, which the test stands in for. (These batches ran on the 2026-12-19 runner; the branch was
carried onto 2026-12-20's.)

### Time Dungeon: the air elemental's storm cadence, the missing spawns (nightly 2026-12-21)

The night's parity (live: the runner's eight 2026-12-18 runs, 0.96 h, 2,059 on Logan an hour; the batch 1,237) had the
greater air elemental at 5 % of the damage on Logan live and 19 % simulated, the greater headless at 25 % and 11 %, the
greater water elemental at 7 % and 0 %, the apostate soldier at 7 % and 3 %.

- **The storm's cadence** (`specials."greater air elemental"` `storm`). Live its 4 numbers on Logan in the window were
  all storms (a fireball or lightning at him, 20-28). The four captures (20261217_130323, 20261218_103034,
  20261218_190918, 20261220_113238) replayed: 31 air elementals awake (war flag) with Logan within 12 of them, 576 s in
  all (1-30 s each), 15 storms on him from within 12, one in **38.4 s** (two more from 14 and 18 off); one elemental
  cast two 5.3 s apart, another two 10 s apart, so it is one of its spells, not a fixed cooldown. The simulator measured
  the same way (32 runs, an in-process probe of `World._burst`): 194 s an hour within 12 of an awake one (live 152), 7.7
  storms an hour (live 4.2), one in 25.2 s of exposure, its storm 138 of the 146 an hour its bursts put on Logan (the
  gust 8). `every_s` 26.5 -> 40 (the simulator's 25.2 for its 26.5 scaled to live's 38.4); his 17 numbers 20-28 as seen
  (median 24) song-corrected: `damage_player` [24.7, 34.6, 29.7]. test_sim `test_time_storm_cadence` (fails before:
  4 storms in 100 s; live one in 38 s).
- **Spawns** (time_observed.json first_seen): 14 of the greater headless's 101 first sightings at (7340-7352,
  1167-1169), z 0, 19-21 off every spawn, inside crawl box 2 (live 22:24:49 two there at once; their slams 262 of the
  486 headless numbers on Logan in the window): two spawns (7343, 1168, 0), (7350, 1167, 0). 6 of the water elemental's
  12 at (7411-7419, 1194-1201), crawl box 1's east end (the live tides on Logan 21:12 and 21:21 came from there); its
  one spawn was south of every box: (7414, 1199, 0). test_sim `test_time_live_spawns_in_view` (fails before: none
  within 14 of the live tiles).

Level 1, `--heal-in-place --vet-range 5 --until-amulet`, the east boxes, seed 17, the live store as prior; "rules
off": the runner rules for these monsters that came after the live runs, `crawl.PASSED_KEEP` False and the water
elemental out of `tamer.TARGET_AREA`, `TARGET_AREA_FAR`, `TARGET_EMOTES` (1947347), `tamer.SPRAY_NEAR` {} (22a6255).
Shares of the damage on Logan (`parity.py`), live / simulated:

| batch | runs | on Logan an hour | air elemental | headless | water elemental | apostate soldier | met headless an hour | runs with a Logan death |
|---|---|---|---|---|---|---|---|---|
| live 2026-12-18 | 8 visits | 2,059 | 0.05 | 0.25 | 0.07 | 0.07 | 32.3 | |
| before (the night's first batch, before the calibration) | 96 | 1,237 | 0.19 | 0.11 | 0.00 | 0.03 | 19.6 | 52 |
| after (b019e12) | 96 | 1,424 | 0.12 | 0.14 | 0.02 | 0.03 | 26.1 | 45 |
| after, rules off | 48 | 1,606 | 0.12 | 0.16 | 0.08 | 0.03 | 26.1 | 23 |

The air elemental on Logan 240 -> 171 an hour (live 103, from 4 storms: 26-250 at its 95 % interval); its storms per
second of exposure now match, its exposure is 1.3 x live's [INFERENCE: the simulated pets' kills take 1.6 x live's
time, `parity.py`'s time to kill, so each awake one stays longer]. With the rules off the water elemental has live's
share (0.08 to 0.07: live's tides fell on Logan before 1947347's step on its cue). The apostate soldier stays at 0.03:
live's apostate numbers are one fight, the room pulled at 22:55:42 through another player's widow fight on its
captain (docs/NOTES.md "Time Dungeon: the apostate room pulled at once"), and the scenario has no other players. The
crawl's time in box 3 (the apostate room) is 0.16 of it to live's 0.33.

### Time Dungeon: the slams round the slammer (nightly 2026-12-21)

The damage review's two slam rows over the Time runner stretches (the earth elemental's 809 an hour on Logan, the
headless's 377). On 2026-12-20 (the runner with every slam rule) the earth elemental's slams on Logan came 3-4 off it,
'stood 4/4' (hunt-20261220-183151-4635: 18:36:37 -53 and a wall's -11, 18:37:37 -43, 18:38:19 -40; hunt-20261220-181235-82bb
18:23:12 -58), each time out of its facing cone and its own 2, so the runner's shape read Logan's tile clear ("to a
hurt pet: (7364, 1251), ... 0 into an area hit's reach, 3 off the awake greater earth elemental"), and he stood there
for the vet supplies 9-21 s. The headless's 2026-12-18 numbers the same: 23:10:35 "keeping off the tank: (7339, 1175)",
4 off it, out of its cone, -58 and pushed to 7 off (the review's 'dist 7' is after the push).

- **Measured** (a scratch replay of the four Time captures, 20261217_130323, 20261218_103034, 20261218_190918 and
  20261220_113238: every slam cue, each of ours on its tile just before the hit against the slammer's 0x77 facing and
  its cone toward each pet in its aim): the earth elemental's slam on Logan out of that shape 3 off 5 of 11, 4 off 2 of
  10, 5 off 1 of 8, 6 off 1 of 5, 7-13 off 0 of 9; the headless's 2 off 1 of 1, 3 off 5 of 9, 4 off 4 of 23, 5-8 off 0
  of 28 (10 of his 18 headless slam numbers out of its cone). A wider cone (120 degrees) or a 3-octant one fits no better
  than a ring of 4 with a chance; the shape's exact rule is unknown.
- **The scenario**: each slam's `wide` (`r` 4, `p` 0.33 the earth elemental, 0.3 the headless; `world._spray_step`): out
  of its cone (and its own 2) within 4 of it, one draw a victim a wave.
- **The runner**: the headless's own 4 kept while it is awake (`tamer.SPRAY_NEAR` 5: area_zone, so the vet walk and the
  stand-offs keep Logan 5+ off it; the step-out on its cue counts it). test_sim `test_time_headless_slam_round` (the
  23:10:35 layout, its `wide` chance 1, the cue seen 1.94 s (animation) and 0.82 s (emote) late: the old runner -45 on
  him 4 off, pushed to 7; now 5 off, its slam on the pets alone).
- **The earth elemental's own 4 is not kept**: as `SPRAY_NEAR` 5 (its ring in area_zone, the cue step-out, the front's
  apart and the knock landing) it put more of its slam on Logan in the lag batch, not less (below); its 2 stays and the
  key stays open: the 2026-12-20 moments were long stands beside the pets for the vet supplies, and a keep of 5 off it
  within the vet supplies' reach of the pets that doesn't cost them is not found yet. Tried too: its own 4 in area_zone
  alone (the vet walk and the stand-offs) with its war flag back after a peace no first slam (live 18:36:26-35 seven
  such wakes, each holding the walks off its cone, none followed by a slam within 1.15 s): the 18:36:37 layout under
  the longest lags passed only with both, but 48 runs gave its slam 896 an hour (903 without), runs with a Logan death
  27 (25), pet deaths 25.4 (19.0), value 105,784 (112,169): not shipped.

The lag batch (level 1, seed 17, `--heal-in-place --vet-range 5 --until-amulet`, the east boxes, AlaFlambe and
Bussin, the live store as prior, the 32 live animation and war lags, the emote lags; the scenario's `wide` in every
row), per game hour:

| runner | runs | runs with a Logan death | the earth elemental's slam on Logan | the headless's slam (+ its wall) on Logan | on Logan | pet deaths | value banked |
|---|---|---|---|---|---|---|---|
| old (`SPRAY_NEAR` earth elemental 3) | 96 | 47 | 889 | 223 + 19 | 1,798 | 21.9 | 114,687 |
| both own 4 (earth elemental and headless 5) | 96 | 64 | 1,119 | 101 + 9 | 2,093 | 34.8 | 89,739 |
| old | 48 | 21 | 875 | 208 + 16 | 1,688 | 21.3 | 116,075 |
| both own 4 | 48 | 28 | 983 | 108 + 9 | 1,846 | 32.2 | 104,179 |
| the headless's own 4 alone | 48 | 22 | 903 | 122 + 9 | 1,689 | 18.9 | 114,360 |
| ... the committed code (shipped) | 48 | 25 | 903 | 132 + 11 | 1,711 | 19.0 | 112,169 |

The headless's slam on Logan 224 -> 143 an hour; runs with a Logan death 21 -> 25 of 48 and value -3 %, within a
48-run batch's spread (~4 runs), pet deaths 21.3 -> 19.0. Shipped on the measured shape and the replayed moment (P2,
P8). Last night's batch (the scenario without `wide`): the earth elemental's slam 816 an hour, the headless's 88.
Superseded on 2026-12-23: the earth elementals are never pulled (below).

### Time Dungeon: the earth elementals never pulled (nightly 2026-12-23)

The earth elemental's slam was the damage review's top row over the Time runner stretches five nights running (809 an
hour on Logan over 1.3 h of runner time; 6 runner deaths in 1.4 h, the last three on 2026-12-20 with every slam rule of
the day), and every keep tried (its own 4, its whole cone between cues, the wake as its cue: the sections above) left
it there under the live lags. The live moments with the latest runner (2026-12-20, hunt-20261220-181235-82bb and
hunt-20261220-183151-4635): the crawl "patrolling toward" an idle one 11 off and holding for it, its wake on the pets,
the step-out hit 13 off (18:21:14 -43); then the vet tiles 3-4 off it out of its cone (18:23:12 -58, 18:36:37 -53,
18:37:37 -43, 18:38:19 -40) and the death 18:23:29 2 off. Playbook P25 ("a room or creature the reviews show killing
Logan whatever he does is boxed off until someone finds the way"): `aggro.NEVER_AGGRO` takes the greater earth
elemental, so the crawl keeps out of an idle one's sight and never pulls it; one that wakes on us anyway is fought as
before, every slam rule with it. The standoff's heavy-monster margin (`STANDOFF_HEAVY`) counts an idle never-aggro one
too (before, `first_on_us` left it out and a step-out could end 11 off the second elemental in its sight:
`test_time_earth_slam_reach`). test_sim `test_time_earth_never_pulled` (the 18:21:08 layout under the live lags'
longest: pulled as before, it woke on the pets and its slam hit Logan 59; never pulled, it stayed asleep, nothing on
him in 40 s).

Level 1, 96 runs seed 17, `--heal-in-place --vet-range 5 --until-amulet`, the four east boxes, AlaFlambe and Bussin,
the live store as prior, under the 32 live animation and war lags and the emote lags, per game hour:

| runner | runs with a Logan death | on Logan | the earth elemental's slam | the headless's slam | the air elemental's storm | pet deaths | kills | value banked |
|---|---|---|---|---|---|---|---|---|
| the earth elemental pulled | 39 | 1,554 | 810 | 119 | 171 | 15.8 | 66.9 | 111,749 |
| never pulled (`--never-aggro`, before the heavy margin's change) | 9 | 639 | 51 | 305 | 2 | 4.2 | 69.6 | 119,841 |
| never pulled (`NEVER_AGGRO`, shipped) | **11** | **636** | 53 | 308 | 2 | 4.2 | 69.7 | **118,251** |

Without the lags (the parity batch, same arguments): runs with a Logan death 45 -> 6, on Logan 1,328 -> 443 an hour,
the slam 608 -> 17, value banked 106,548 -> 124,215 an hour, kills 67.2 -> 70.7. Fewer runs with a death, less on
Logan, more value an hour and more kills (the earth elementals' 387 kills in the first batch give way to the rest of
the boxes'); its slam on Logan is now the ones that wake on us by themselves. The greater headless's slam is the
largest thing on Logan left in Time Dungeon (308 an hour under the lags: more headless fought).

### Time Dungeon: the hand play of 2026-12-23 (nightly 2026-12-24)

37 minutes by hand (capture 20261223_211309, 22:02:17-22:39:45, AlaFlambe and Bussin; now in `calibration.tags`): the
calibration's numbers hold (the greater headless's 66 on a pet n=372 -> 473, the earth elemental's 144 n=336 -> 433).
Two types never seen before, once each: a greater gazer (22:14:46, awake at (7415, 1207) after another player's pets) and a
silver bear (22:14:59, idle at (7421, 1202); a monster: no '(tame)' line). In 26 and 14 passes of those tiles over 3.1 h
neither was there again, so their spawns come at that rate: a spawn's `first_s` (new: not up at the start, its first
arrival uniform in it) [0, 22000] s, `respawn_s` 9,000-13,000 (test_sim `test_time_rare_spawns`). The death 22:26:48 at (7392,
1235): a blood trap's bleed, set off on (7392, 1237) at 22:26:36.8, -40 -40 -40 -21 every 3 s with one potion in between
(+38), the junction patch that killed the runner on 2026-12-18 21:33:09. The patch had other pools that day ((7394, 1238),
(7393, 1242), (7392, 1245), ...), the trigger 2 off the nearest again (3 of 3 seen): the scenario's `blood_traps`
(`trigger_r` 2) and the runner's field round each pool seen (`tamer.BLOOD_TRAP_R` 2) hold.

### Time Dungeon: the retreat through the apostate pack (nightly 2026-12-24)

The apostate medic hurt Logan in two live moments (her share row, live 0.06 of the damage on him over the runner's eight
2026-12-18 runs, the batch 0.01-0.03, counts the first alone: the second's pets were another team). 2026-12-18 22:57:01-08, the apostate room pulled at once through another player's fight,
is `crawl.PASSED_KEEP`'s ("The patrol past another player's fight" above). The other, 2026-12-20 18:52:10-17
(hunt-20261220-184514-4214, run review finding 1; capture 20261220_113238), was open: at 39 hits beside the medic
(7389, 1185), a soldier on (7390, 1184) and the captain on (7389, 1181), "retreating 7 tiles from an apostate medic at
39/100 hits; the pets hold it; to (7390, 1178), ... 4 from the pets". `Team.retreat_tile` kept 7 off the attackers on
Logan alone: the walk went W and N round the pack by (7386, 1183) and (7389, 1180), 1-2 off the medic and the captain,
-34 and -35 on the way, and he died on the far side with the pack between him and the cleared hall.

- **The rule** (`tamer.RETREAT_PACK` 7; P7, P9, P12): the tile also 7 off every other monster in war mode within 14, by
  tiles out of each one's swing and a tile (a step out of the swing Logan stands in is free), the walk itself routed
  round them (`mover.avoid` "retreat"); with no such tile, one reached that way 7 off the attackers alone; with none, as
  before.
- **Replayed** (test_sim `test_time_retreat_off_the_pack`: the 18:52:12.5 layout, the potion just drunk): before, the
  same tile (7390, 1178) by the same nine steps as live, and 4 of 8 seeds dead 10 s later; now S down the hall to (7390,
  1192), 8 of 8 alive. `RETREAT_PACK` 4 still went round to the far side (16 seeds: 8 dead with 0, 8 with 4, 0 with 7).
- The simulator hardly retreats here (0.2 an hour on level 1 since the earth elementals are left alone, no apostate room
  pulled at once), so its batches can't show the rule: it ships on the replayed moment and the principle. Cavernam level 4
  (24 runs seed 17, more retreats), `RETREAT_PACK` 0 -> 7: runs with a Logan death 8 -> 7, value 178,808 -> 182,222 a game hour.

### Time Dungeon: the headless slams what stands beside it (nightly 2026-12-25)

The greater headless's slam was the damage review's last open mechanic here (377 an hour on Logan live, 280-309 under the
live lags on the last two nights' runner). The question left open was whether a headless that wakes again after a
Peacemaking restarts its first slam. It doesn't. The five captures with Time Dungeon in them (20261218_103034,
20261218_190918, 20261219_115610, 20261220_113238, 20261223_211309) replayed, every '*slams the ground*' (103) with its
war flags, its swings and each of ours:

- **It slams only what stands beside it**: one of ours or another's pets was 0-1 off it at 95 of the 98 cues with anyone
  in view, 3 off at the other three.
- **The first of a waking comes right after its first swing**: 0.30-1.01 s after it in 40 of 50 (no cleave before it),
  1.6-7.6 s in the rest; from the war flag that is 0.95-7.6 s, the time it takes to walk up to the pets.
- **Its clock is 15.0 s at least and runs on through a peace**: 39 of 39 repeats 15.0 s or more after the last. Of the 8 that
  had slammed before a Peacemaking, 7 slammed again 15.0-21.3 s after that slam, 0.4-1.9 s after their war flag came
  back, the eighth 49 s after it.
- **On Logan 15 times**, 9 of them its first slam ever and 13 the first since its war flag: 3 off it at the cue 9, 4 off 4,
  5 and 6 off once each. The pets stood 1 off it, Logan 2-4 off the pets.

The simulator slammed 0.7-5.7 s after the war flag wherever its target was: 83 of 373 cues (8 runs under the lags) and 13
of the 28 hits on Logan came with its target 2-12 off. Now a spray's `after_swing_s` ([0.3, 1.0]): its target within 1 and
that long after its first swing since its war flag (`Mob.swing_from`), its `every_s` running on through a peace. test_sim
`test_time_headless_slam_beside` (fails before on 5 of 5 seeds).

**The rule** (`tamer.SLAM_MEET`, `Team.slam_apart`; P2, P5). With the cue where the pets are, the cause shows: the front's
walk (`Team.front`) ends with Logan a tile from the pets on guard, who wait there for it and trail his step-out, so it
comes up beside them 1-4 off him and slams within a second, sooner than the war flag's lag and his steps. Now, in the
hold after the front's walk: 'All Stay', Logan to a tile 6 off the one it will stand on beside the pets and within
`--vet-range` of them where there is one (`meet_step`, 7 steps at most), 'All Kill' at it from its war flag on, and the
hold there till that slam is past (its cue, 1.8 s after its first number on a pet, 7 s after its war flag at the latest).
test_sim `test_time_headless_slam_apart` (three layouts; all three -54 or -55 on him before).

**Replayed**: the 15 live slams on Logan in the window, his, the pets' and its tiles put into the simulator, each under
three pairs of lags (0.45 / 0.47, 1.37 / 0.62 and 1.94 / 0.82 s, war flag and animation / emote), its chance to reach out of
its cone 1. The 7 that came up to the pets from 3+ off start from its waking, the other 8 with it beside the pets 3 s
before the cue. Still hit with the rule 0 of 15; without it 7 of 15 under one or more of the lags (8 of 45 runs, all of them
from its waking): `SPRAY_NEAR` 5, in the runner since 2026-12-21 and so after 11 of the 15, already kept him off the other 8.

Level 1, the live lags, `--heal-in-place --vet-range 5 --until-amulet`, AlaFlambe and Bussin, the packs restocked at each
landing home, seeds 17-80, per hour on the level (value a game hour):

| runner | runs | runs with a Logan death | the slam on Logan (+ its wall) | on Logan | pet deaths | kills | value banked |
|---|---|---|---|---|---|---|---|
| the simulator before the correction, no rule (seeds 17-64) | 48 | 9 | 309 + 26 | 777 | 6.7 | 69.2 | 116,998 |
| corrected, no rule | 64 | 9 | 496 + 47 | 896 | 6.0 | 71.9 | 122,979 |
| the rule (shipped) | 64 | 7 | **163 + 15** | **572** | 7.7 | 71.9 | 123,993 |
| ... and no walk to a hurt pet while the slam is due (out) | 64 | 10 | 122 + 11 | 532 | 6.7 | 71.4 | 122,159 |
| the rule, a run from one that comes at Logan with its slam due (out) | 64 | 9 | 147 + 15 | 540 | 6.8 | 71.8 | 121,055 |
| ... from one that takes a pet too, 'All Kill' first, no walk to a hurt pet meanwhile (out) | 64 | 13 | 96 + 9 | 462 | 6.9 | 71.1 | 114,963 |
| ... both runs, never into another monster's sight or reach, the walks to a pet as before (out) | 64 | 8 | 114 + 11 | 514 | 7.5 | 71.3 | 119,565 |
| the rule, the headless never pulled (`aggro.NEVER_AGGRO`, P25; out) | 64 | 30 | 92 + 9 | 1,155 | 13.6 | 34.7 | 42,816 |

With its slam where it lands live, the runner of 2026-12-24 takes more of it, not less (live 377 an hour, on an older
runner). What is left (16 runs read, 46 hits): 21 with the headless on Logan himself, 7 on the walk to a hurt pet, the rest
mostly on another walk or a stand-off begun as it reached the pets. The slam
is not under the 50 an hour aimed at. Its clock (15.0 s at least) was tried on the walk to a hurt pet beside it: none till
its first cue, nor from 13 s after its last. Less of the slam, but 3 more of 64 runs with a Logan death and 1.5 % less
value: left out. Tried before the rule on 8 seeds each (17-24, the corrected simulator, its slam and wall hit on Logan an
hour, 429 without): a keep of 5 round where it will meet the pets 377, 'All Kill' at its waking 474, both 407, the pets sent
alone by 'All Patrol' and Logan 7 off 336 with a Logan death in 3 of the 8. The 21 with the headless on him were tried last:
it steps once in 0.33 s and he runs one in 0.2 s, so with its slam due (none cued yet, or 12 s since the last) he ran to a
tile 8 off before it was beside him, the pets sent or on guard. Each version took less of the slam (178 an hour with the wall
-> 162, 105, 126), none kept the runs with a Logan death at 7 of 64 (9, 13, 8) and each cost value (2, 7 and 4 %): six of the
second's 13 deaths were to scouts, soldiers and earth elementals, and the third kept clear of those. The 1-2 runs more are within the
batches' spread; the lost value decided it. So a way to run from it exists (8 seeds of the layout 5 off it: 7 hit without, 1
with), its price in the crawl is the open part. Never pulling it (P25) costs two thirds of
the value and four times the runs with a Logan death: it is 39 of the crawl's 68 kills an hour, and the rest of the boxes
hurts him more.

### Time Dungeon: the air elemental's volley on Logan (nightly 2026-12-26)

32 minutes by hand with the widows on 2026-12-25 (22:20-22:53, capture 20261224_105200, now in `calibration.tags`), 1,382
on Logan (3,330 an hour): the greater earth elemental 814 of it (its slam 724), the scout's bolts 149, spike traps and
their bleeds 321. The death 22:23:05: a spike trap's bleed (45, 20, 20, 20 from 22:22:57) and then the earth elemental's
slam from 11 off (-71) with the pets down to it. Every part of it is in the scenario; the runner never pulls that elemental
(`aggro.NEVER_AGGRO`).

NIGHTLY_TODO `time-air-volley-logan`: the volley (animation 18, bolts 0x5476 hue 2498) had put no number on Logan
(`spare_player`, n=2). With 22:38:09 (-21 -22 -22 on him alone, the pets 3-4 off the volley's centre) five were aimed at
him, and three numbered him three times each. Now `hit_chance_player` 0.6 (`World._impact`) and his own `damage_player`.
Test `test_time_air_volley_on_logan` (none in 60 s before). The recalibration moved the scout's swing 2.04 -> 1.54 s and the
air elemental's 1.80 -> 1.50 s, neither used (both shoot). Both together, 96 runs seed 17, the widows, `--heal-in-place
--vet-range 5 --until-amulet`: runs with a Logan death 15 -> 15, on Logan 419 -> 416 an hour, value 161,187 -> 161,086:
it seldom goes for him while the pets hold it.

### Time Dungeon: a locked cell's door is no tile to step onto (nightly 2026-12-25)

A 20-minute simulated run (seed 2, `test_time_hunt` with `SLAM_MEET` above) stood for good at (7339, 1165), "patrol to
(7353, 1168): no route from (7339, 1165); skipping it for 600 s" thousands of times. The front's walk ("front at the
greater headless ... at (7347, 1169): 4 steps to (7338, 1166)") had ended on the locked cell's own door, a step aside went on
into the cell, and the routes, which take the door for the wall it is (`Mover.locked_walls`), found no way out. Now no step
aside, stand-off or front walk goes onto a locked door's tile (`Team.tiles_within`), and a monster whose patrol has no route
is not sought again for 60 s (`Crawl.seek_off`; before, `seek` chose the waypoint just skipped again at once). test_sim
`test_time_locked_cells_known`; the run now ends with 28 kills and 48,181 gold banked. [INFERENCE] The run under the lags that
did not end on 2026-12-24 (seed 29) may be the same.

## Aegis Keep (2026-12-19)

User 2026-12-19: "I've crawled the Aegis Keep dungeon a few times yesterday and today. Use that data to build it in the
runner and simulator, and make a skill for running Aegis Keep levels 1-4". The ninth scenario,
`harness/data/sim/aegis.json` (`--scenario aegis`), is built from Logan's four hand trips (captures `20261218_190918`
21:48-22:14 and `20261219_115610` 12:14-12:50; docs/NOTES.md "Aegis Keep: levels 1-4 by hand (2026-12-18/19)"). The
skill `aegis-shift` runs it live.

- **Map, levels, ways.** The four levels by flood fill from their arrivals (the `runner.levels` 1-4, each with its
  `area`, `start`, `enter_via`, `leave_gates`, level 4 its `leave_via`); the default is level 4, where the user hunted.
  `recall` stands the tome's "Aegis Keep" row (5952, 84, 0) beside level 1's golden gates (the recall rule:
  `test_aegis_recall_rule`); 17 teleporters (also in `harness/data/teleporters.json`); level 2's and 3's crimson gates
  and level 1's golden ones to Totem; level 4 leaves up its teleporter (5962, 363) to level 3's gate as the user did.
  No crawl box: each level's floor is its own flood fill (the boss room and level 3's west passage hang off level 3 by
  teleporters only).
- **Spawns.** 214 points where the creatures stood when first seen (level 1 21, level 2 64, level 3 49 and its passage
  2, level 4 78; the human-bodied aegis deep miners, bloodriders, knights and nobles among them). Levels 1-3 were only
  crossed: their spawns are what the walks saw. `defaults.respawn_s` 300-420 (level 4's bounds 3-6 min, know #17346).
- **`aegis_kb.json`**: `kb_scan.py --location "Aegis Keep"` (75 wiki rows), and "corpus parts" by hand (no wiki row: a
  rerun drops it). The kills' damage sums sit at the wiki's hits (decaying dragon 26,701 against 24,000, daemonic
  infantry 16,001, dracolisk 20,001): no scaling, unlike Time Dungeon's.
- **`aegis_observed.json`**: `calibrate.py --scenario aegis` (77 types). `pet_ref` FlUOrencePugh (Widows), the 12-18
  team's numbers mixed in; the specials' measured on AlaFlambe say so in their `ref`.
- **The mechanics** (`specials`, `melee_observed`, `ranged_observed`; each entry's `note` gives its evidence and n; know
  #17304-#17352). New in `sim/world.py` for them:
  - `on_hurt` bursts (`_on_hurt_burst`): the rage daemon's '*rage grows*', set off by damage it takes at `chance` 0.22,
    at most one a `min_gap_s` 1.1, on while pacified, with `grow` (its bleed's ticks +4 % a use to the 7th); a
    stacked bleed's `song_pets` false (its ticks and the curdler's scream show no song cut on the pets).
  - `target: "random"` on a burst (the bloodskipper's Blood Breath: any one of ours in its reach and sight, picked at
    the cue, landing on that one).
  - A vanish's `backstab` (the sinewseeker: its first swing back x 2.2 and a sure bleed).
  - A brood's `with_summoner` (the corpus's parts die with it).
  - `dismount` (the aegis bloodrider at 46 % hits: '*dismounted*', a blood courser on its tile awake 2.1 s later, its
    `mounted` Charge no more); `scenario.spawn_types` takes its `spawn`.
  - A burst round itself with `provoke_only` hits nothing of ours while provoked (the curdler's scream: on its provoke
    target alone, 2 of 2 live).
  - Approximations, each in its note: the purgers' Blood Barrage as one extra number beside the regular shot (live it
    replaces a shot with two), the deep miner's bomb round the pet's own tile (live within 1 of it), the rage daemon's
    trigger as a chance per hit taken.
  - Not modelled (in the notes): the curdler's 'Defense Reduction' (NIGHTLY_TODO `aegis-curdler-defense`), the blood
    creatures' self-buffs (state emotes, `aggro.STATE_EMOTES`), the dragon's self-heal, level 2's mud (NIGHTLY_TODO
    `aegis-mud`), the chaos knight's swings in threes (its average period instead), the blood sorcerer's bloodstorm and
    the blood dragon's breath (never on ours).
- **`defaults.pets_first`**: level 4's types that put no melee number on Logan in 43 minutes by hand go for a pet over
  him while one is in reach (the decaying dragon, the bloody dracolisk and the sinewseeker keep the nearest-seen rule).
- **Runner** (docs/HUNT_LOOP.md "Pets", its "Aegis Keep" paragraph): the scenario's specials feed `AREA_R` (the dragon
  and the rage daemon 4, the effigy 2, the malform 3), `TARGET_AREA` (the miner's bomb: 4 off the pets within 8),
  `TARGET_TILE` (the purgers); the bloodrider in `CHARGERS`; the curdler's clock rule `CLOCK_AREA` (below), shipped off.

### Runs for a shift

Each level, the widows, 32 runs of 30 game minutes from home, seed 17, `--vet-range 5`, per hour on the level:

| level | runs with a Logan death | pet deaths an hour | kills an hour | on Logan an hour (the top attacker) | gold banked an hour |
|---|---|---|---|---|---|
| 1 | 0 | 0 | 148 | 56 (aegis imps' spells 28) | 38,731 |
| 2 | 0 | 0 | 158 | 1,276 (twilight guardians' spells 1,215) | 73,577 |
| 3 | 0 | 0 | 162 | 281 (lesser blood daemons' spells 100) | 165,238 |
| 4 | **15** | 22.1 | 183 | 3,808 (the curdler's scream 2,386) | 249,463 |

Level 4 against the user's 43 minutes there (`trip`): kills 183 an hour (live 92, other players taking theirs), on
Logan 3,808 an hour (live 2,258: the curdler 809, the dragon's bleeds 540), one death live in 0.72 h. The 15 deaths:
the curdler top in the last 15 s of 7, the aegis bloodrider of 7 (its Charge on him once the pets are down; its damage
on Logan is the pets' [INFERENCE: never seen on him]), the rage daemon of 1. Level 2's twilight guardians' spells are
the wiki's (one lightning of 18 on Logan live): no death in 32, but the potions they cost are unmeasured live. The
simulator is pessimistic on level 4 at least by its fights an hour (no other players to share them): NIGHTLY_TODO
`aegis-l4-parity`.

`defaults.pets_first` (above), same seeds, level 4: without it 29 of 32 runs with a death, 4,700 an hour on Logan (the
sanguine effigy's, blood golem's and bloodrider's melee and charges among them, none of which landed on him live), 119k
banked an hour; with it 17 (the clock rule on), 3,781, 212k.

### The curdler's clock (2026-12-19)

The blood curdler's scream (a third of Logan's damage on level 4 by hand) comes with its cue in one packet, every
7.6 s, on all within 12: no step answers it. `tamer.CLOCK_AREA` (a special's `clock_keep`) keeps Logan 13 off an awake
one and begins a vet channel for a pet in its reach only within 0.5 s after a scream, so the dip in and back out fit
before the next. In open floor it does keep him out (test_sim `test_aegis_curdler_keep`: 0 of 5 screams on him).
On level 4, 32 runs seed 17 with `pets_first`:

| `CLOCK_KEEP` | runs with a Logan death | pet deaths an hour | on Logan an hour (the scream) | gold banked an hour |
|---|---|---|---|---|
| on | 17 | 28.5 | 3,781 (2,413) | 211,928 |
| off (shipped) | 15 | 22.1 | 3,808 (2,386) | 249,463 |

The scream's damage on him didn't fall: level 4's corridors leave no tile 13 off within the stand-off's reach most of
the time (its "no clear tile ... staying"), and the vet holds cost the pets. Before `pets_first` (16 runs, the first
cut): on 13 of 16 with a death, 4,835 an hour; off 13, 5,461. Shipped off (`CLOCK_KEEP` False), the code kept as a
switch for the next try (a timed zone, open between screams, is the untried variant).

`ability_audit.py --scenario aegis --level 4`: before the specials 28 abilities of 22 creatures, 8 unmodelled; after, 38
of 23: 1 unmodelled (the curdler's '*frenzies*', a state emote on one of its swings that Tidal Tomb's frenzyfins use as
a cue, so not in `STATE_EMOTES`), 2 "no rule" (the corpus's parts, bodies only; the redcell's volley, a random hit
within 11 that no tile avoids), 5 unseen (wiki rows never seen live). Levels 1-3: 0, 0 and 1 unmodelled (the blood
sorcerer's bloodstorm, never on ours). Tests (`test_sim`):
`test_aegis_recall_rule`, `test_aegis_flesheater`, `test_aegis_rage_grows`, `test_aegis_curdler_keep`,
`test_aegis_hunt`.

### The step-in's hold once the pets are on it (2026-12-19)

Run review hunt-20261219-161551-c22a finding 2: the hold after a step-in ended only on a hit on a pet or on Logan, so a
miss left it to its 10 s with the pets already trading blows (6 timeouts that run; live 16:19:19-24 the chaos knight
took -152 ... -581, Discordance at 16:19:27). `tamer.STEP_IN_FIGHT` ends it on the war flag plus a number on it with a
pet within `PET_REACH`, or a pet in war mode within 2 of it (docs/HUNT_LOOP.md "The step-in"). 32 runs, seed 17,
`--vet-range 5`, `--set tamer.STEP_IN_FIGHT=False` for the runner before; "to first song" is `bard_lat`'s first fight
with one of ours to our first bard skill at it, over the kills:

| level | runner | runs with a Logan death | pet deaths | kills an hour | value banked an hour | on Logan an hour | to first song (median / mean s) | fight to kill (mean s) | hold timeouts / ended by the fight |
|---|---|---|---|---|---|---|---|---|---|
| 3 | before | 0 | 0 | 163.0 | 165,824 | 278 | 5.4 / 9.0 | 22.0 | 424 / 0 |
| 3 | **`STEP_IN_FIGHT`** | 0 | 0 | 166.0 | 166,502 | 247 | 4.8 / 7.4 | 20.1 | 174 / 484 |
| 4 | before | 15 | 192 | 185.1 | 255,019 | 3,662 | 7.2 / 57.9 | 113.2 | 90 / 0 |
| 4 | **`STEP_IN_FIGHT`** | 13 | 128 | 184.4 | 261,565 | 3,517 | 6.4 / 46.2 | 101.2 | 51 / 163 |

Holds ended "on us" (`step_in_logan`) 18 -> 20 on level 3, 27 -> 26 on level 4. Shipped on. Test:
test_loop_hunt.py `step_in_fight_run`.

### The leave walk with no room for one kill's gold (run review hunt-20261219-161551-c22a finding 3)

`loop_hunt.LEAVE_WEIGHT_RUSH` (docs/HUNT_LOOP.md, "The way home's kills"): on the leave walk with the pack past one
kill's gold, no 'All Patrol' pull and no pull of an idle monster more than 3 tiles off the route to the gate. The
default batch carries no weight (`PACK_WEIGHT` None), so the rule never fires there: `--level 3 --runs 32 --seed 17 --json
-- --vet-range 5` is the same off and on (value 141,397 an hour, 141.0 kills an hour, 210 on Logan, no death). With
Logan's live pack (`--set "sim.world.PACK_WEIGHT=(60,450)"`: 434/450 at ~37k gold live), the same seeds, per game hour:

| level | runner | runs with a Logan death | pet deaths | kills | on Logan | value banked | leave walks in the rush, monsters walked past |
|---|---|---|---|---|---|---|---|
| 3 | off | 0 of 32 | 0 | 139.0 | 205 | 123,837 | - |
| 3 | on (shipped) | 0 of 32 | 0 | 140.4 | 218 | 126,465 | 32 of 64, 152 |
| 4 | off | 19 of 32 | 143 | 115.3 | 2,154 | 99,647 | - |
| 4 | on (shipped) | 19 of 32 | 131 | 118.0 | 2,117 | 101,286 | 31 of 51, 234 |

Test: test_loop_hunt `leave_walk_rush`.

### The look-on at a looked-at waypoint (2026-12-19)

Run review hunt-20261219-161551-c22a finding 1. Level 3 had 32 "patrol to (x, y): stopped (looked at it from 7 tiles)"
a run, each followed by ~2 s standing (the glance, `--crawl-dwell` 1.5 × 0.6-1.4) with nothing in view.
`crawl.LOOK_ON` drops the glance and the `--crawl-depleted-s` wait at such a waypoint while no monster is in view
(docs/HUNT_LOOP.md "Looked at, nothing in view: on at once"). In one run (seed 18, level 3, `--log`), the seconds from
each "looked at it" stop to the next leg went from 40 over 25 stops to 7. Batches: 32 runs a seed, `--vet-range 5`
(Ossuary `--heal-in-place` too), off (`--set crawl.LOOK_ON=False`, as before) against on, base b0568bc and the
working tree, per game hour:

| scenario | seed | LOOK_ON | runs with a Logan death | kills | value banked | on Logan | pet deaths |
|---|---|---|---|---|---|---|---|
| aegis 3 | 17 | off | 0 | 141.0 | 141,397 | 210 | 0.0 |
| aegis 3 | 17 | on | 0 | 141.3 | 143,537 | 240 | 0.0 |
| aegis 3 | 117 | off | 0 | 140.4 | 141,145 | 233 | 0.0 |
| aegis 3 | 117 | on | 0 | 140.4 | 143,420 | 237 | 0.0 |
| aegis 4 | 17 | off | 13 | 115.1 | 163,184 | 2,194 | 9.0 |
| aegis 4 | 17 | on | 13 | 115.1 | 162,967 | 2,185 | 9.0 |
| ossuary 3 | 17 | off | 3 | 182.3 | 176,190 | 849 | 5.1 |
| ossuary 3 | 17 | on | 2 | 184.1 | 183,123 | 853 | 6.3 |

Shipped on. On level 3, value banked rose 1.6 % on both seed sets with no death in either. Level 4 was flat: its
waypoints seldom come with nothing in view. Logan's damage on level 3 went from 221 to 238 an hour over the 64 runs
(`dmg_scan.py --sim`: spread over the same daemons and doppelgangers, no new attacker). Test: test_crawl `test_look_on`.

### The stair to level 3: the chaotic swing and the fought leg (2026-12-19)

Live 17:53:23 Logan died on the walk in to level 3 (docs/NOTES.md "Aegis Keep: dead dashing for the level 3
teleporter (2026-12-19 17:53)"): "attacked 14 steps from it; through it now" down the one-tile stair to level 2's
teleporter (5874, 246), two chaos warriors on him and a skulker. **The world**: the chaos warrior's chaotic swing in
`specials` (each hit a bleed stack, 5 ticks of 5 every 3 s, and `pierce`: 15 more off his armor for 30 s on the running
cut, `World._specials`); before, its hits were plain and level 3's 32 runs saw nothing on that leg.

- **The replay** (`sim/fight1753.py`: the walk from the last corpse (5898, 295), 83 route steps, the three monsters idle
  where they stood, the first warrior woken by Logan 1 off as live, the others at their live delays; seeds 1-24, deaths
  of Logan, lowest hits, damage on him; `--live-pace`: each step out later by one of the live dash's gaps over the run
  cadence, 0.20-1.90 s, as the live dash took 10.0 s where the simulator's takes 4.3-4.5):

  | runner | pace | deaths | lowest under 50 | damage on Logan | seconds to the teleport (median) |
  |---|---|---|---|---|---|
  | the leg walked, the dash (live) | live | 7 | 14 | 2,369 | 64 |
  | **the leg fought (`--fight-via 5874 246`)** | live | **1** | 1 | 371 | 142 |
  | no dash with a melee monster in war mode beside him: the stand | live | 0 | 1 | 984 | 107 |
  | no step onto the teleporter bleeding or below half with one beside him: the stand first | live | 8 | 14 | 2,358 | 65 |
  | both rules above | live | 0 | 1 | 984 | 107 |
  | fought and no dash | live | 1 | 1 | 371 | 142 |
  | the leg walked | simulator's | 0 | 0 | 45 | 22 |
  | the leg fought | simulator's | 0 | 0 | 133 | 99 |

  The no-dash rule matched the fought leg on deaths at 2.7 times its damage on Logan, and it brings back the stand beside
  a melee monster that killed him at Maus 3's teleporter on 2026-10-20 (the dash's reason) and would have held him in
  the amber elemental's shards by Mount Petram's strip (2026-12-14 21:33): not shipped.
  The fought leg shipped (the level 3 and 4 commands and aegis.json's runner levels).
- **Batches** (32 runs of 30 game minutes from home, seed 17, the widows, `--vet-range 5`; before: the chaotic swing in,
  the leg walked):

  | level | runner | runs with a Logan death | kills an hour | value banked an hour | on Logan an hour | seconds on the level a run |
  |---|---|---|---|---|---|---|
  | 3 | walked | 0 | 140.7 | 143,271 | 308 | 1,636 |
  | 3 | **fought** | 0 | 157.3 | 133,086 | 155 | 1,245 |
  | 4 | walked | 16 | 113.1 | 155,810 | 2,187 | 992 |
  | 4 | **fought** | 7 | 142.1 | 154,464 | 1,520 | 811 |

  The fought leg costs ~6.5 minutes a run on level 2 (its kills count in the kills an hour), so level 3's value an hour
  fell 7 %; the batches' dashes run at the simulator's pace, so they can't show the death it removes (the replay's
  live pace does). Level 4's runs with a death fell 16 -> 7 in ~18 % less time there (deaths an hour on the level 1.8
  -> 1.0). Pet deaths on level 4 146 -> 150.
- **Test:** `test_aegis_chaos_warriors_stair` (the swing's stacks and cut; seeds 6-8 of the replay at the live pace,
  dead walked, alive fought).

### Aegis Keep: the chaos knight's swing, the casters at the pets, the bloodstorm, the blood dragon's bleed (nightly 2026-12-21)

Level 3's damage on Logan by source, live (18 visits, 4.03 h, the runner's: 391 an hour) against the batch (96 runs,
seed 17): the chaos knight 0.26 / 0.02, the lesser blood daemon 0.03 / 0.38, the doppelganger 0.00 / 0.15, the blood
sorcerer 0.10 / 0.00, the blood dragon 0.05 / 0.00. Measured on the four runner visits in captures `20261219_115610`
and `20261220_113238` (every number on ours with the hostiles' animations, emotes, effects and ground items round it):

- **The chaos knight's swing lands on every one of ours within 2** (`melee_observed` `area_r` 2, `area_player`;
  `World._area_swing`): Logan numbered at a swing's instant 27 of 29 times 2 off it, 5 of 5 at 1, 0 of 173 at 3,
  whether its target's number came or not; 6-18 on him (median 11.5, n=32, under the song). The runner keeps 1 +
  margin off it (aggro.melee_reach reads `reach`, not `area_r`), so the bard sight-step and the loot walks stood him
  2 off (run review hunt-20261220-233448-da5c finding 1). Simulated 99 an hour on him (live 101 by dmg_scan).
- **The casters cast at the pets** (`ranged_observed`): the lesser blood daemon, the doppelganger and the blood
  sorcerer cast every ~1.55 s (medians 1.55, 1.57, 1.53; the engine's 6 s before) and sent 1 of 129, 1 of 236 and 4 of
  118 casts with Logan within 12 at him (`at_player_p`; the engine's 0.2 redirect before). The doppelganger takes the
  name and body of the pet it fights live ('FlUOrencePugh'), so its one spell on Logan is named as the pet. With the
  redirect cut alone the two still put 39 and 22 an hour on him as their target; both now go for a pet over him
  (`defaults.pets_first`). All three fall under tamer.AT_PETS (at_player_p below 0.04): the runner's shot rules leave
  them out while a pet stands nearer them than Logan.
- **The blood sorcerer's bloodstorm** (`specials`, a `cue_tile` burst): '*summons bloodstorm*' with its action 11,
  0x6DFF hue 2227 on the tiles round the one it fights, a number on each of ours on one at once, 1.0 and 2.0 s later
  (the pets 14-19, n=64; Logan 10, 15, 14 at 03:02:12, his one stand in it), every 16.4 s (n=5). Its REPEAT_BURSTS
  entry gives the runner's P24 step off the marked tile.
- **The blood dragon's bleed** (`specials`, new: know #17317 had seen none): its action 12 every 15.8 s (n=11), 1.45 s
  later 'Your blood begins to flow.' and 5 ticks 3.0 s apart on both pets (8 of 8) and on Logan 4 of 10 times within 6
  of it (0 of 37 at 7+): radius 6, `chance_player` 0.4; ticks 12 on him, 11-12 on the pets. Live it was most of the
  'bleed' source (4 of the 6 bleeds on Logan in the window, ~220 of the damage).

The batch after 8e235d6 (96 runs, seed 17, 347 an hour on Logan): the chaos knight 0.29 (live 0.23 on the calibrated
live side), bleed 0.24 (0.14; the dragon's 85 an hour against live's ~55, with half live's dragons met: [INFERENCE] Logan
stands within 6 of one more often in the simulator), the blood daemon 0.15 (0.31), the lesser blood daemon 0.11, the
doppelganger 0.06, the blood sorcerer 0.01 (0.09: its fireballs 3 an hour against live's 25, sorcerers met 6.6 an hour
against live's 12.6). Not modelled: the bloodstorm's outlying tiles round others than its target, the blood hunter's
bleeding hit (one on Logan in the window). Tests: `test_aegis_chaos_knight_area`, `test_aegis_casters_at_pets`,
`test_aegis_casters_pets_first`, `test_aegis_blood_flow`.

After e7d540e (pets_first; 48 runs, seed 17, 269 an hour on Logan, live 391 with its interval 255-541; the pets 7,530
and 1,965 an hour against live's 8,393 and 2,539, 5,800 and 185 on the data before tonight): the chaos knight 0.29
(live 0.23), the blood daemon 0.25 (0.31), bleed 0.24 (0.14; the dragon's 64 an hour against live's ~55, the share
lifted by the smaller total: the blood sorcerer, the malform, the blood scorpion and the live side's 'unknown' and
'transfixed copy' put little or nothing on him simulated), the blood elemental 0.09 (0.10), the lesser blood daemon
0.02 (0.03), the doppelganger 0.01 (0.00), the blood sorcerer 0.02 (0.09). The blood dragon's own share is 0 on both
sides now that the live side names its bleed ticks "bleed" (de3e315).

The blood daemon's spells: live 13 on Logan (8 fireballs, 5 lightnings) of 189 casts with him within 12, 0.069 a cast;
its `land_p` 0.05 (one cast of 23) put 48 an hour on him simulated against live's ~120, now 0.11 (3b287a0,
`test_aegis_blood_daemon_land`). After it (48 runs, seed 17, 337 an hour on Logan, with the two sorcerer spawns of
cfec3be): the blood daemon 0.37 (live 0.31; 123 an hour), the chaos knight 0.26 (0.23), bleed 0.16 (0.14; the
dragon's 53 an hour, against 86 in the 96-run batch before: few dragons met, a noisy number), the blood elemental 0.07
(0.10), the blood sorcerer 0.05 (0.09; 15 an hour against live's ~35).

### Aegis Keep: the blood sorcerer's fireball volley (nightly 2026-12-24)

The share row "blood sorcerer": live 0.08 of the damage on Logan on level 3 (24 visits, 4.72 h, 32 an hour: its
fireballs 92 in four numbers, its bloodstorm with an explosion 60 at 03:02:12), the batch 0.02 (7.6 an hour). Measured
over every capture with one on level 3 (20261219_115610, 20261220_113238, 20261221_081633; every 0x6E and 0xC0 of the
blood sorcerer, daemon, elemental, lesser daemon and doppelganger with ours' tiles then, and our map's sight):

- **Its fireball is a volley, never a shot at Logan alone.** The scenario had `at_player_p` 0.034 (4 of 118 casts "at
  him"). Each of the four was one 0x36D4 hue 2226 at every one of ours near its target at one instant: 19:44:24.51,
  20:36:02.71, 02:09:38.47, 02:53:06.99 on Logan and a pet or both. 8 volleys at ours of the 108 casts with a pet in its
  reach and sight that were neither its bloodstorm's nor webbed: 0.074 a cast.
- **Its reach is round the victim, sight or not.** Over the five types' volleys Logan was hit 19 of 20 times within 5 of
  a pet hit, 0 of 4 at 6-12; 7 of the hits where our map has no sight from the caster to him (3 of the sorcerer's 5).
  The old share was applied to casts in its sight only, half of those with Logan within 12 in the simulator (16
  instrumented runs: 17.6 of 32 an hour out of sight), and to the casts let go, not those begun: 0.2 spells on Logan an
  hour against live's 0.85.
- **The scenario**: `ranged_observed."blood sorcerer"` `at_player_p` 0.034 -> 0, `volley` {chance 0.074, radius 5, `sight`
  false} (new in `World._impact`: a volley no wall of our map stops). The live runner reads neither number differently
  (it stays in `tamer.AT_PETS`). Test: test_sim `test_aegis_sorcerer_volley` (the 20:36:02 layout; fails before).
- **The bloodstorm falls near every one of ours in its reach**, not round its target alone: with Logan within 12 of it its
  nearest tile was 0-2 off him in 6 of 13 casts, on his own in one (03:02:12.16: 10, 15, 14 at 0.0, 1.0 and 2.0 s):
  `stray_player` 0.077 (new on a `cue_tile` burst: at that chance Logan's own tile is one of the cast's; n=1 hit of 13).
- The live side reads two of the blood daemon's numbers as the sorcerer's: the -31 at 19:44:07.31 is an explosion 3.40 s after
  the daemon's cast (all 27 explosions 0x36BD hue 2226 on us and the pets came 3.36-3.48 s after a cast of one within 14), the
  sorcerer's own numbers are 131 of the 147 parity counts (one storm tick given to the daemon): 28 an hour, 0.07.
- Batches (level 3, seed 17, the widows): 96 runs with the volley, before the widows' damage fix of the same night: the blood
  sorcerer 0.02 -> 0.04 of the damage on Logan; with that fix and the storm's stray tile (36 runs, live's restocks and pack
  weight) **0.06, live 0.08** (its fireballs 12 an hour, its storm 7). With the fix the blood dragon's bleed 0.21 -> 0.11 and 0.16
  (two batches of 36, 42 an hour together, 0.14; live 0.11, 45 an hour): its flow comes every 15.8 s, and a dragon that lived
  18 s in the simulator (12 with the fix; live 9.1, n=13) let it off twice as often. The bleed's own data is unchanged (14 flows
  on the pets of the dragons we fought, Logan within 6 of it at 6 of them, hit 4).

## Winterlands (2026-12-19)

User 2026-12-19, after Logan died live 13 s after the run-out (docs/NOTES.md "Winterlands"): "You need to build a
simulator for Winterlands and prove that your runner actually does a good job before we try again live". The event
scenario `harness/data/sim/winterlands.json` (`--scenario winterlands`), built from capture `20261219_115610` (the
user's Normal and Hard runs, the runner's sessions of 14:28, 16:43 and 17:30). The runner is the live one with
`--winterlands normal --tickets N` (run.py passes them for a scenario with an `event` block and applies
`loop_hunt.winterlands_args` as `main()` does).

- **The world** (`sim/world.py`, only with the scenario's `event` block, `scenario.check_event`): Gaston the train
  conductor by the Prevalia bank and his two gumps (the live layouts and lines), the ticket taken, us and the pets on
  the station platform (z 58), the session's lines (+287 s, +588 s) and its end at 889 s with the ejection by the bank,
  a score line after each kill by us or a pet (the kind's points; shared kills by the damage share), gifts (trap with
  its bleed on us and the pets beside us, +3,000, the 10 % damage bonus), Kineta's resurrection on the island. In a
  session a death keeps the pack (everything is blessed there, know 17286).
- **The data** (`winterlands.json`, `_kb.json` from `kb_scan.py --location Winterlands` plus 16 rows by hand,
  `_observed.json` from `calibrate.py --scenario winterlands`): 134 spawns, 23 kinds with their points, 14 specials
  (the shardling's crystal and bleed, the snow serpent's burrow, the broods, the wolfrider's volley, the miscreant's
  snowballs, the yeti's intimidate, the kobold's device, the black ice's cone, the arachnid's web, the tree spirit's
  vines and bleed, the enforcer's bleed, the packed snow's roll), other players. Assumed, not measured: respawn
  180-360 s, the serpent's surfacing radius 6, the black ice's reach 12 (hit at 10, spared at 16), the gift rate. The
  crystal's radius 6, the device's 1 and the black ice's cone were measured 2026-12-20 (below). **The specials are read
  by the live runner too** (aggro.scenarios: TARGET_AREA, the stand-off, `tamer.ITEM_MARKS`).
- **Run:** `python harness/sim/run.py --scenario winterlands --runs 48 --seed 17 --minutes 18 --tickets 1 --jobs 4 --json
  -- --vet-range 5 --heal-in-place`; the summaries' `event_points`, `event_points_per_min`, `event_kills_paid`,
  `event_sessions_detail`. Tests: `test_winterlands_conductor`, `_session`, `_score`, `_gifts`, `_hunt`, `_ghost`,
  `_crystal`, `_black_ice`.

### What the batches found, and the runner after them

One session a run, seed 17 on, per session (the user's Normal run by hand: 41,885 points, 46 paid kills, 2,830 a
minute; the runner live 16:49-16:58 under the fast rules: 2,216 a minute):

| runner | runs | points a session | paid kills | points a minute | runs with a Logan death | pet deaths |
|---|---|---|---|---|---|---|
| as live at 17:30, with the 17:31 guard fix | 24 | 33,838 (13 finished) | 38.4 | | 1 (4 deaths, seed 24) | 2 |
| the run-out stops at the first monster; 'All Kill' at one on us before any step | 24 | 32,332 | 36.7 | | 0 | 0 |
| ... pull range 12 not cut to the spell range; the ghost waits out monsters by Kineta; no pull with a pet's ghost; the pack kept | 24 | 33,703 | 37.3 | | 1 | 2 |
| ... no-score broods no target (shipped) | 48 | **33,056** (sd 2,812) | 37.2 | **2,231** | 5 (one death each) | 2 |
| HEAD 2026-12-19 22:40 (as live at 22:18), seeds 17-40 | 24 | 33,278 (sd 3,114) | 37.0 | 2,246 | 4 (seeds 24, 25, 32, 36) | 2 |
| no split pull; 'All Kill' at one coming within 4 or on us with no pet within 3; the step off the tank stops for it and never goes nearer it; Santa's workshop camped (`--crawl-prefer`, rest 120 s) (shipped) | 24 | **34,852** (sd 2,605; paired +1,574 +- 727) | 42.0 | **2,352** | 0 | 0 |
| ... the patrol on to the next waypoint without a stop (`crawl.CHAIN`, shipped) | 24 | 34,272 (sd 3,284; paired -580 +- 466) | 41.4 | 2,313 | 0 | 0 |
| ... pulls only what we see (`Team.seen`: `pick_target`, `fight`'s 'All Kill' at once, `free_threats`; shipped) | 24 | **35,847** (sd 3,351) | 43.9 | **2,419** | 0 | 0 |
| ... gold looted in the fight's spare time (`HuntLoop.wl_loot_ok`; 5,560 gold a session; shipped) | 24 | **36,317** (sd 3,231) | 42.6 | **2,451** | 0 | 0 |

### The black ice's cone, the shardling's crystal, the kobold's device (2026-12-20)

User 2026-12-20: "keep Logan out of range of the AOE attacks of the black ice and the other mob that drops the crystals
that explode". Measured from the captures (docs/NOTES.md "Winterlands: the black ice's shards, the shardling's crystal,
the kobold's device (2026-12-20)"): the black ice's 'Ice shards pierce your armor!' is a 90-degree cone at what it
fights after its action 5 (a `spray`: 0.6 s, reach 12, 61-86 on Logan, 68-78 on the pets, every 8.1-10.5 s), not
the ranged hit assumed before (`ranged_observed."black ice"` now `none`); the shardling's crystal impales each of ours
within 6 of it when it goes off (17 of 17, 0 of 16 at 7+; was radius 5 with a 0.67 chance on Logan); the kobold's
device hits within 1 (was 2). The world puts each item down `art.mark_s` before its hit (the crystal at the cue, the
device ~1.25 s after its emote: `World.art_due`). The runner: the black ice a sprayer (`tamer.SPRAY_R` 12), each crystal
and device seen a ground mark of its radius (`tamer.ITEM_MARKS`, the stand-off reaching radius + 1 steps).

Seeds 17-112 (96 runs, two blocks of 48), `--vet-range 5 --heal-in-place`, one ticket of 18 minutes:

| runner, world | points a session | paid kills | these three on Logan a run | all on Logan a run | runs with a Logan death | pet deaths |
|---|---|---|---|---|---|---|
| HEAD 7bfb453 (the guessed specials) | 35,501 | 42.2 | 45.6 (crystal bleed 28.4, device 17.2) | 339 | 0 | 0 |
| HEAD's runner in the measured world | 35,336 | 42.5 | 59.0 (48.2, 10.8; the black ice's cone 0 in 55 sprays) | 347 | 0 | 0 |
| this (ITEM_MARKS, black ice in SPRAY_R) | 35,681 | 41.9 | **10.6** (10.6, 0; 0 in 81 sprays) | **327** | 1 | 1 |

Paired against HEAD (91 seeds both finished): points +140 +- 368, these three on Logan -37 +- 8 a run, all on Logan -22 +-
16; against HEAD's runner in the measured world (92): +311 +- 325, -48 +- 9, -29 +- 16. The one death (seed 102, 863 s,
a miscreant and an overseer at the workshop with the pets 45 off) and seeds 85 and 98's patrol "going round in circles"
did not recur when those seeds were rerun alone (done, no death). The black ice is rare on the island (under one
spray a run, none on Logan with or without the rule): its rule is proven by test_sim `test_winterlands_black_ice` (Logan as live 4 behind the pets on its line:
every wave hits him without the rule, none with it); the crystal by `test_winterlands_crystal`.

### Provoking more: built, off (2026-12-20)

User 2026-12-20 00:30: "The runner also needs to provo more, it's had plenty of opportunities to provoke mobs onto each
other and it's just walking around instead". Why it doesn't (docs/NOTES.md "Winterlands: why the runner rarely
provokes"): a pair needs two monsters "in the fight" (`Team.others`: on us, or in war mode within `PET_NEAR` 1 of a
pet hurt lately), and the workshop's other monsters were awake but 2-9 off the pets. Built (`tamer.PROVOKE_WIDE`,
`PROVOKE_PAIR_R` 6, `PROVOKE_WIDE_HITS`, `PROVOKE_EARLY`; `Team.provoke_victims`, `Team.provoke_early`): the target
incited onto any monster in our sight within 10 of us and 6 of it, awake ("awake") or idle too ("any"), not while it
is dying, onto the one on us when one is; `PROVOKE_EARLY` the same before the pets reach the target. Test: test_sim
`test_bard_provoke_wide`.

Winterlands, `--vet-range 5 --heal-in-place`, one ticket of 18 minutes, each variant paired run for run with the same
code switched off (`--set "tamer.PROVOKE_WIDE='fight'"`), from one frozen copy of the harness; seeds 17-160 (three
blocks of 48, runs where either side aborted on the patrol's "going round in circles" left out):

| variant | runs | provocations a session | points a session, paired | on Logan a run, paired | paid kills, paired | runs with a Logan death | pet deaths |
|---|---|---|---|---|---|---|---|
| off (HEAD's rule) | 140 | 8.2 | | | | 0 | 2 |
| "any" + early, not under 50 % hits | 140 | 10.2 | +192 +- 267 | -20 +- 15 | -0.06 +- 0.27 | 4 | 3 |
| "awake", not under 50 % hits | 141 | 9.3 | -298 +- 237 | -8 +- 14 | -0.14 +- 0.27 | 4 | 7 |

Earlier, seeds 17-64 on the tree before the Winterlands-only gate (0 deaths either side): "any" + early with no hits
gate -86 +- 467 points, 2 pet deaths against 0 (seed 46: provocations at targets about to die, the skill and the calm
timer spent: hence `PROVOKE_WIDE_HITS`); "any" -467 +- 647; "awake" -475 +- 603; `PROVOKE_PAIR_R` 3 worse ("any" -803
+- 562). Of the four deaths with "any" three had a gift trap's bleed in the last 15 s, the fourth (seed 18) a worker,
a mechanical minion and an overseer on Logan after the victim of a provocation broke free (barding break) 3 s in.

Tidal Tomb level 3 (the level-3 command of "Tidal Tomb level 3: the regroup after two pet deaths" with `--runs 48
--seed 17` and no `--prior`), the rule for every dungeon: "any" runs with a death 14 -> 26, value an hour 307,493 ->
199,892, on Logan 672 -> 1,022 an hour [INFERENCE: an idle victim wakes its group]; "awake" 14 -> 16, 283,762, 837. So the rule
is Winterlands' only (`provoke_victims` returns none without `--winterlands`).

Not kept on: more provocations, points and damage on Logan within the noise, 4 runs with a Logan death against 0 in
both variants (AGENTS.md: no more runs with a death). The simulator's island seldom has a second monster in sight
beside the target (most targets fought alone), unlike the live workshop; a live trial is the user's call.

### Provoking the monsters on the pets (2026-12-20)

User 2026-12-20: "when there are 2 mobs we could provoke (i.e. they are in range, nobody else is fighting them, they're
already aggro'd on the pets) the runner seems to often be peacemaking them instead of provoking them onto each other. I
think it should prefer provocation in that case". The live cases (docs/NOTES.md "Peacemaking with a second monster on
the pets"): the second monster wasn't "in the fight" (`Team.others`). Built: `tamer.PROVOKE_ON_PETS` (`Team.provoke_pool`,
`PROVOKE_ON_PETS_R` 3) and `PAIR_END_ON_KILL` (the runner held a provoked monster calm for the rest of the 40 s after its
partner died; the simulator ends it). Test: test_sim `test_bard_provoke_on_pets`.

Tidal Tomb level 3 (the level-3 command of "Tidal Tomb level 3: the regroup after two pet deaths", `--runs 64` from
seeds 17 and 81, `--prior` a frozen copy of the store, one frozen checkout of HEAD 716091f plus the change):

| runner | runs with a Logan death | value banked / h | damage on Logan / h | pet deaths | provocations ok / failed | Peacemakings ok |
|---|---|---|---|---|---|---|
| HEAD | 35 | 139,140 | 350 | 209 | 1,048 / 509 | 6,063 |
| `PAIR_END_ON_KILL` alone | 33 | 139,369 | 370 | 229 | 1,209 / 547 | 6,273 |
| **both** | 35 | 135,494 | 376 | 196 | 1,588 / 805 | 5,941 |
| both, the extra pairs only at a target with 50 %+ hits | 37 | 132,823 | 344 | 182 | 1,490 / 717 | 6,059 |
| `PROVOKE_ON_PETS` alone | 43 | 136,164 | 374 | 227 | 1,354 / 790 | 5,422 |

Winterlands (`--runs 48 --seed 17`, `PROVOKE_ON_PETS` alone): 0 runs with a death either way, value -1.7 %. Two
batches of one runner differ by up to 5 deaths here, so none of the rows differs beyond the noise, but the rule cost
value in each of its four pairs (-0.6 % to -3.6 %); by AGENTS.md's keep rule it doesn't pass. **On at the user's call**
(2026-12-20, shown the table): the live runs' reviews decide. `PAIR_END_ON_KILL` passes on its own (2 runs fewer with
a death, value the same).

Dandori, tried and not kept (2026-12-19, 48 seeds each, paired against the same code without it): stepping Logan
toward the next monster while the pets finish theirs (a tile seeing it within 12, out of its aggro range, within 8 of
the pets, at 40 % of the target's hits) -344 +- 546 points and one run with a Logan death against none (seed 18: two
enforcers on him with the pets 10 off); leaving out the kill's 'All Guard Me' when the next 'All Kill' is due -837 +-
539 (40.4 paid kills against 42.3). Live the gap from a kill to the next 'All Kill' was already 2.0 s at the median
(hunt-20261219-233405-b445).

`crawl.CHAIN` (2026-12-19) saves the live tick between patrol legs (~1 s each), which the simulator barely charges
(`sim/link.py` `READ_COST_S` 20 ms a state read, computing free): these batches only check the play is no worse.
Mausoleum level 3, 48 seeds (17-64) x 30 min, `--set crawl.CHAIN=True/False`: value banked 95,694 against 94,714
(paired +980 +- 4,413), runs with a Logan death 8 against 7, pet deaths 1 against 2, kills 72.9 against 71.4.

The first build crashed 10 of 24 runs on a data bug (an observed-only ranged attack with no `every_s`; the loader now
gives it the engine's) and reproduced the live 17:31 death: seed 24's run-out ended by two tree spirits and two tundra
shamans, the pets a tile behind, 8 s of "duck", "keeping off the tank" and "to a better tile" with no command at the
tree spirits, dead; resurrected beside the one camping Kineta with both pets dead and no vet supplies (the corpse took
the pack), 13 more deaths in 9 minutes. Fixed in the runner: the run-out ends where the first monster off the platform
comes within 12 (`winterlands_run_out`'s stop), a monster hitting us that the pets don't fight gets 'All Kill' before
any step (`Team.wl_on_us_kill`), the ghost waits off Kineta while an awake monster stands within 8 of her
(`res_clear`), nothing is pulled and the patrol holds while a pet's ghost waits for the vet supplies (`pick_target`,
`patrol_hold`), the walk off a healer tries every side (`ghost_away`).

Tried and not kept: the crawl's waypoint seen from 13 in sight (from SEEN_R 7): -535 +- 593 points on the same 23
seeds. Not significant either way at 24 runs (+- 700-900 a session): one pet sent at the next monster at once
(`tamer.WL_SPLIT_FRAC` 1.0, +704 +- 769), the pull range 12 (+1,358 +- 897, kept: the pets do the killing).

The shipped runner plays at its live rate (2,231 a minute against 2,216) and at 79 % of the user's. The gap is the
kill rate (37 paid kills against 46): its fights take ~19 s a kill against his ~13 (his 69 % of the session fighting,
16 % of it in front of the pets pulling the next ones; the runner's 2 %), and 24 % of its session goes from a kill to
the next target on the patrol. The five deaths: black ice's assumed ranged hit (2, 96 and 156 in 15 s), a gift trap and
its bleed on an enforcer's (1), a miscreant, a yeti and a shaman together (1), shard bleeds and a serpent's surfacing
(1); each resurrected at Kineta and the session went on.

### Winterlands: the winter storm's area strike (nightly 2026-12-20)

Run review hunt-20261220-001523-cb8c finding 1 (weight 1,990 an hour, "always"): the winter storm's numbers on Logan
came with art 0xB23F hue 2875 on his own tile, every 1.5-2.0 s, while he stood 3-4 off an awake one (00:21:55-00:29:19,
capture 20261219_230549): 38 numbers of 10-19 as seen in the window's damage reviews (the review files them under
whatever monster was nearest), 213 in 22 s at 00:22:44; at 00:22:46.05 three such arts at once, on Logan 4 off and on
both pets beside it; nothing at 5+ off in its 9 fights. The scenario had no special for it (its melee stood for it, the
runner kept "3+ off" as for a melee monster).

- **The scenario**: `specials."winter storm"`, an `ooze` round itself: radius 4, every 1.5-2.0 s from 0.5-1.5 s into its
  fight, one hit each of ours within 4, `damage_player` 12-23 (as seen / 0.81 for the song the world takes off again),
  `damage_pet` 0 (the pets' numbers from it are its kb melee, 13-23 every 1.64 s, which this strike is [INFERENCE]: not
  counted twice). The runner reads it as an area hitter: `tamer.AREA_R` 5, so the vet tile, the dip and the walks keep 5+
  off it (playbook P2, P8).
- **Test**: test_sim `test_winterlands_storm_strike`, the 00:22:43 layout (the storm on (6663, 254) fighting the pets on
  (6664, 254) and (6663, 253), Logan on (6663, 250)): with the rule Logan 6 off and no strike on him in 15 s; without it
  (AREA_R without the storm) he stays 4 off and takes 8 strikes of 11-17.
- **Batch** (one ticket of 18 minutes, 96 runs seed 17, `--vet-range 5 --heal-in-place`, the night's Winterlands data,
  the dig rule of the same night in too): points a session 35,057 -> 35,264, paid kills 41.9 -> 42.0, on Logan 349 ->
  338 a run (the storm 3.6 of it), runs with a Logan death 0 -> 1 (seed 50, 197 s in: a miscreant and a gift trap), pet
  deaths 1 -> 2. Live the storm had 11 % of the damage on Logan, the batch 1 %: live ran without the rule.

### Winterlands: the enforcer's carve, the throws' targets, the storm's share (nightly 2026-12-21)

The parity gate on the runner's Winterlands stretches 2026-12-19 14:28 to 2026-12-21 00:19 (38 visits, 7.28 h, captures
20261219_115610, 20261219_230549, 20261220_113238) had the enforcer at 14 % of the damage on Logan live and 2 % in the
batch, the miscreant 2 % / 14 %, the wolfrider 2 % / 10 %, the winter storm 15 % / 2 % (the enforcer's 14 % was the
nearest-monster reading of its carve's ticks; parity's SCAN_V 7 files them under "bleed"). Measured from the captures:

- **The enforcer's carve**: 53 'The creature carves into you, causing you to bleed!' on Logan, each with a 15.0 s timer
  on his buff 21 'Damage Every 3 Seconds' (14.8-15.2, 53 of 53); an isolated one ticked 5 times 3 s apart (9 of 9, 10 a
  tick, 8 in some); 42 of 43 of its hits on him with no other awake monster within 2 came with the line. The scenario
  had chance 0.35 and 9 s (a guess from one death): now `chance` 0.98, `seconds` 15 (`pet_chance` 0.35 kept: the line
  is Logan's only). Test: test_sim `test_winterlands_enforcer_carve` (40 hits carve 40 times, 10 before; 5 ticks to 15 s,
  3 before).
- **The snowballs and the volley land on what it fights**: after 368 '*readies snowballs*' with Logan within 8 of the
  miscreant, no more numbers on Logan than before the cue (2-6 a half second from 2 s before to 8 s after), the pets
  ~1 more a cast 0.75-3.0 s after it; 40 '*fires volley*' with Logan within 10: a pet's number 0.0-1.0 s after 29 (5 in
  the same window 6 s earlier), Logan's 4. Both had `target` "random" (a third on Logan with all of ours in reach):
  now on its target, and the snowballs (`target` "pet") on a pet in its reach even with it on Logan: none of the 368 on
  him. Tests: test_sim `test_winterlands_throws_on_its_target` (the miscreant and the wolfrider on a pet, Logan 4 off:
  0 on him, 5 and 16 before), `test_winterlands_snowballs_never_on_logan` (with it on Logan: 0, 22 before).
  ('*readies gifts*' is a throw on the pets too, 0.5-2.5 s after it, 392 overseers' and 658 workers', none on Logan:
  still an emote here, no number on Logan either way.)
- **The wolfrider goes for the pets**: besides the 29 of 40 volleys on a pet, its plain shots put 5 numbers on Logan
  in the 7.3 h, the batch's ~170 (its nearest-seen wake took Logan): `defaults.pets_first` ["winter wolfrider"].
  Test: test_sim `test_winterlands_wolfrider_pets_first` (Logan 3 off it, the pets 6: a pet 12 of 12, Logan 12 of 12
  before).
- **The winter storm's strike as modelled**: 171 numbers on Logan with its art 0xB23F on his tile, at 3 (75) and 4
  (89) off an awake storm (1-2: 5), none at 5+ off over 374 sampled seconds there; 8-19 as seen. Radius 4, every
  1.5-2.0 s, 12-23 / 0.81 hold. Live ran before ce01cbc (the 2026-12-20 nightly's storm special and so its `AREA_R` 5,
  carried on tonight's branch; main at 6581af1 hasn't it): the live runner kept 3 off it as from a melee monster.
  With the storm out of `tamer.AREA_R` (`--set`, 48 runs) the batch has it at 0.07 of the damage on Logan to live's
  0.12; the batch meets 6.2-6.8 storms an hour to live's 11.5: live, of 84 first sightings in the runner's stretches,
  16 were on two spots the scenario has no storm on, about (6685, 282) and (6691, 300) (7 and 9 times), most of the
  rest on its five.
- **Batches** (one ticket of 18 minutes, seed 17, `--vet-range 5 --heal-in-place`; parity.py's shares, live / sim):
  before (96 runs) bleed 0.19 / 0.04, miscreant 0.01 / 0.11, wolfrider 0.02 / 0.13, storm 0.12 / 0.01, enforcer 0.02 /
  0.02; after the carve and the throws' targets (96 runs) bleed 0.12, miscreant 0.05, wolfrider 0.11; after all four
  (48 runs) bleed 0.14 (the enforcer's ticks 0.11 of it), miscreant 0.01, wolfrider 0.02, enforcer 0.02, overseer 0.03 /
  0.03, storm 0.01. On Logan 1,434 -> 1,315 an hour (live 1,888).
- **The gifts** (the rate was assumed): in the runner's stretches 141 gifts in view (0.33 a minute, as `per_min`),
  first seen 0-4 off 40, 5-12 47, 13-18 54; Logan opened 69 (9.8 an hour): 41 traps (15 bled, 5 ticks of 16-20), 26
  score, 2 damage bonus; the trap's number 9-60 (28 of 9-17, 13 of 39-60, mean 24.5). Now `near_r` 0-18, p 0.594 /
  0.377 / 0.029, `bleed_p` 0.366 (were 0-4, 0.786 / 0.071 / 0.143, 0.18). Test: test_sim `test_winterlands_gift_odds`.
  48 runs: opened 14.2 an hour (was 17.9), traps 8.7 (14.1; live 5.8); shares gift trap 0.36 -> 0.25, gift bleed 0.16
  -> 0.25 (live 0.07 and 0.08): the batch still opens half as many again as live (78 % of those dropped to live's 49 %;
  other players take gifts live [INFERENCE]), its trap's uniform 10-56 averages 33 to live's 24.5, and its total on
  Logan is 1,166 an hour to live's 1,888.

### Winterlands: the gift throws, and a melee with no wiki numbers (nightly 2026-12-22)

- **'*readies gifts*'** (the worker and the overseer; four run reviews of 2026-12-21 read it as a thrown hit on Logan:
  hunt-20261221-000303-34f8, -114328-30f8, -134827-15b9, -213659-4b87). Measured over captures 20261221_081633,
  20261221_124038 and 20261221_154232 (a WorldRuntime replay, every gift art 0xB23F put down while Logan was on the
  island, the last cue before it, ours' tiles and the numbers within 0.5 s): the throws are the art hue 2874, 0.76-2.4 s
  after the cue (median 1.44, n=561), 470 of 576 on or 1 off a pet's tile, 7-53 on the pets (median 19, n=647); on Logan
  once in 576 (23, 1 off the tile). The hue-2875 art with a number on Logan (139) is the winter storm's strike, already
  modelled (137 of 139 with a storm within 4 of him). No special: on the pets alone, and a special's shape would add a
  keep-off round them (`emotes_unmodelled_note`); the worker's note in winterlands.json says so for the next review.
- **A melee with no wiki numbers** (`World._melee_on`): the gripping tentacle and the slush water have no kb
  `melee_damage`, so no `melee_player`, and their swing at Logan crashed the run (a run in each 96-run Winterlands batch:
  2026-12-21 seed 62, tonight seeds 78 and 83). Now Logan takes the type's measured `melee` (live the slush water's
  5-7 on him, n=3). test_sim `test_winterlands_melee_no_wiki`.

### Winterlands: the run reviews' open findings (nightly 2026-12-25)

What the window's run reviews found that no commit had answered, heaviest first (the rules: docs/HUNT_LOOP.md
"Winterlands"), each with a switch and a test that rebuilds the live moment:

- `tamer.WL_KILL_WAIT` (`test_winterlands_kill_wait`, the 2026-12-24 18:23:43 layout): Logan waits out of the shot of the
  wintergrip the pets were sent at. The simulator shows the live fault line for line ("toward a target", "holding here",
  "passing over", 'All Guard Me', cover, "back to the spot", cover again).
- `loop_hunt.WL_GIFT_RECHECK` (`test_winterlands_gift_recheck`): the gift looked at again on the walk and before the
  double-click, a pacified monster awake, none with another player at it. The simulator puts no idle monster by its
  gifts and no other player at them: it shows only part of this.
- `tamer.WL_CLOSING_R` (`test_winterlands_closing`): 'All Kill' at one walking up to him at 8 off, not 4, and no to and fro
  between two that are only coming.
- `loop_hunt.WL_PATROL_UNSAFE` (`test_winterlands_patrol_unsafe`): no patrol bleeding out.
- `tamer.MARK_AHEAD` (`test_winterlands_mark_ahead`): no step into a crystal's reach before it bursts.
- The storm's hail (effects in hue 2497) is in `data/seen_cues.json`: 30 of the 31 "default (P1): unknown moving effects"
  of 2026-12-23 to 25, each a step out of the vet supplies' reach, no number of it on Logan
  (`test_winterlands_hail_known`; not in the batches below).
- The snow serpent's '*submerges*', said by a snow item, was reported again (hunt-20261224-230239-3db4 finding 2): the
  live runner predates `DIG_GONE` (nightly 2026-12-20, unmerged), which hears it (`test_winterlands_burrow_item`).

Batch (Winterlands normal, 32 runs seed 17, restocked; these five and the three of "Tidal Tomb: the loot tile looked at
again" off -> on): runs with a Logan death 4 -> 3, damage on Logan 1,622 -> 1,551 an hour (paired -35 +- 55 a run), event
points 188.1k -> 187.7k an hour (-16 +- 1,254 a run), gold banked 20.3k -> 21.0k an hour, pet deaths 3 -> 3. By source, an
hour: wintergrip 76 -> 59, gift traps with their bleeds 493 -> 415 (145 -> 120 sprung, score gifts 84 -> 86), mechanical
minion 47 -> 31, the shardling's and the others' bleeds 439 -> 455, winter wolfrider 24 -> 67. Kept.

### Winterlands: whose number it was (nightly 2026-12-24)

The parity gate's live side gave a number on Logan with no line and no known cue to the latest emote or animation near
him, so the winter storm's share was 0.08 (sim 0.12) and the worker's, the overseer's and the gripping tentacle's were
partly its (run reviews hunt-20261223-174647-13a3 finding 2, hunt-20261223-225156-4b7f finding 3). Every number on him in
the window's captures (2,521 numbers) set beside what the server sent with it:

- **The winter storm's strike** puts art 0xB23F hue 2875 on the tile of each it hits, in the number's packet: 404
  numbers on Logan (4-18, mean 12.8), a storm within 4 of him at 402. 117 of them were read as the storm's; the rest as
  the worker's '*readies gifts*' (48), the overseer's (33), the packed snow's (21), the tentacle's (15), unknown (28). So
  five '*readies gifts*' of 2026-12-23 were the storm's (18:08:29), an enforcer's bleed ticks (18:32:05-17) and one -18
  (18:14:41) with nothing on his tile;
  the gift throws' own art (hue 2874) landed 2,370 times, 47 of them within 1 of Logan, a number on him twice (8, 42):
  they are the pets', as the 2026-12-22 nightly had it, and no rule keeps off them.
- **The wintergrip's spells** (0x36D4, 0x374A, 0x3709, 0x36BD) carry its hue 2233, **the tundra shaman's** 2906, on
  their victim 0.2-0.6 s before the number: 114 numbers (17-28) and 12 (16-36). -27 at 18:16:11 was the wintergrip's.
- **A gift's trap** says "The gift is a trap!" over Logan in the number's packet: 209.

`damage_review` reads them first now (`winterlands.json` `hit_marks`, `_mark_owner`; `gift`), and parity through it.
Tests: test_damage_review `test_hit_marks`. **A torn capture**: 20261221_154232 (2026-12-21 15:42 to 12-23 17:42) ends in
166 KB of NULs, and `parity.capture_windows` read no last row in it, so 41 of the window's 88 visits had no live damage
or monsters met; `parity.last_row_t` steps back over them (test_parity `test_torn_capture`).

### Winterlands: a ninth capture, the outrider's numbers on Logan (nightly 2026-12-25)

Capture 20261224_105200 (2026-12-24 11:08 to 2026-12-25 03:00: 6.0 h of Winterlands, 6.6 h of Tidal Tomb, all runner, a
normal week) added to both `calibration.tags`.

- **The boreal outrider on Logan** had been entered as seen, under his Song of Discordance, which `World.hurt` takes off
  again, and its harpoons' range held its bleed ticks of 11. 26 ticks in this capture 11 or 10, 9 from a discorded one:
  `tick_player` [11, 11] -> [12.3, 13.6]. 25 harpoons over five captures 15 / 23 / 29 (p10 / median / p90):
  `damage_player` [11, 31] -> [18.5, 35.8, 28.4]. As he takes them in the simulator: ticks 9 -> 10-11, a harpoon's median
  18 -> 23. Test `test_winterlands_outrider_numbers`.
- **Whom it throws at**: of 258 harpoons in view over the nine captures 16 went at Logan, 15 of them opening its fight; with
  him within 10 of it the one after a harpoon at another was at him 1 of 126 times (0 of 59 after one at our pets).
  `at_player_p` 0.01 (`SHOT_AT_PLAYER_P`'s 0.2 before gave it and its bleed 340 an hour on Logan in the batch below).
  After it (32 runs, seed 17, the same seeds): the outrider and its bleed 343 -> 213 an hour (live 45), on Logan 1,708 ->
  1,564 (-70 +- 87 a run; live 1,829, 1,640-2,051), kills 246 -> 243, runs with a death 4 -> 3. Still open: it opens on
  him oftener than live, and the simulator meets 5.7 an hour to live's 3.9.
- **What calibrate moved** (`creature_spec`, old -> new): Winterlands' swings by 3 % at most, the slush's low hit 7 ->
  12. Tidal Tomb: the biolumen shellpod's swing 1.67 -> 1.58 s, the scourgeon's 1.80 -> 1.90, the ironscale grouper's
  2.39 -> 2.26, the other swings 3 % at most, no melee median more than 4 % but the soulcatcher's 46 -> 38.5 (not used,
  as below). The outrider's `swing_s` 3.0 -> 1.61 and the Tidal Tomb drowned mariner's 1.56 -> 3.0 are a median of
  ticks and flinches crossing `MIN_SWING_S` 1.5: neither is used, a ranged type within its range takes its shot's
  `every_s` (3.3 s and 4.0 s, as their throws came: n=46 and 71 gaps). No other override met n >= 10 outside its range.
- **Unknown types**: "winterbone" (body 0x1E5) and "decaying dragon" (0x68) are two other players' bonded pets
  (notoriety 1, "(bonded)" over them); the same names at notoriety 4 for 4 s at (6813, 114) and (6813, 108) beside
  '*reflects*' are the mirror ice's copies of them. No kb row, no spawn.
- **Drift** (seed 17, 48 runs each, the data before and after): Winterlands kills an hour 247 -> 244 (paired
  a run -2.7 +- 4.3), on Logan 1,682 -> 1,748 (+24 +- 89 a run), runs with a death 7 -> 6 (7 deaths in both), pet deaths 7
  and 7; the parity rates after: kills 206 to live's 195 (190-200), on Logan 1,748 to 1,829 (1,640-2,051), 111 live visits.
  Tidal Tomb 3 kills 173 -> 174 (-0.8 +- 5.0 a run), on Logan 181 -> 233 (+28 +- 35), runs with a death 5 -> 4, pet deaths
  59 -> 56, value banked 239k -> 240k. Every paired difference's 95 % interval holds 0. The smallshell's debuff came after
  the snapshot.

### Winterlands: the packed snow's roll, the casters' spells, the spawns and the gifts (nightly 2026-12-24)

Measured by a WorldRuntime replay of the eight captures of `calibration.tags` (20.0 h on the Normal island), into
`winterlands.json`, each value's note there:

- **The packed snow's roll** (`specials."packed snow"[0].roll`, `World._roll`): 405 '*packs snow*'. The snow goes from
  view 1.0-1.2 s after it and rolls down the line to the tile its target stood on at the cue (a pet 271 times, Logan 36,
  both on it 10; Logan 2-13 off), 0.065 s a tile, up again there 1.8-2.2 s after the cue. As it passes, one of ours on
  the line is bowled over 7 of 7 times, 1 off it 11 of 22, 2 off 0 of 25, 3 or more 1 of 262. 9 of the 21 on Logan came
  as he walked along the line toward it. It was one hit within 1 of its target 1.64 s after the cue. Test
  `test_winterlands_snow_roll`.
- **The casters' spells**: the wintergrip's and the tundra shaman's animation comes twice a spell, 1.54 s apart, the
  number 1.7 s after the second; a spell every 3.4 s, 0.48 (477 of 997) and 0.28 (49 of 178) of them landing on one of
  ours (before: one each 6 s, all landing); the world breaks a third of them itself (a pet's hinder, a death, the reach),
  so `land_p` is 0.73 and 0.42. A spell begun before a pet is beside the wintergrip lands on Logan 118 of 224
  times, after it 11 of 157 (`at_player_p` 0.07): its first spell is at him, the 'All Kill' from 12 off in its sight.
  Stepping out of its range 13 once begun does not lose it: 10 of 20 landed on Logan 14 off at the release, 6 of 16 at
  15, 4 of 12 at 16-17, 67 of 124 at 10-12 (`release_r` 17; the world lost 10 of 33 at him by it). Test
  `test_winterlands_caster_landings`.
- **The winter storm's radius 4**: by Logan's distance from a striking storm 205 hits in 343 s at 4, 0 in 780 s at 5, 0
  in 1,415 s at 6. The scenario held it twice since a merge (an `ooze` of 4 and a `burst` of 5; the reader took the
  last), now the `burst` once. The runner's keep stays 6 (`keep_r`, `tamer.AREA_R`): with it he was still within 4 for
  6 % of the time one was awake in view (29 % before b2dc541b). Its strikes 1.69 s apart (2,643 gaps with one storm in
  view; was 1.8), the first 0-1.7 s after its war flag (n=796; was 1-2 s), and Peacemaking does not stop them: 324 in the
  522 s after '*looks calmed*', 0.62 a second, against 0.57 uncalmed (`while_calm`). Tests `test_winterlands_storm_strike`,
  `test_area_hitters`.
- **The spawns**: each type's clusters of first sightings (6,954 monsters), each with its `fill`, the share of Logan's
  arrivals after 300 s or more away at which one stood there (0.46 on average; `World._unseen_tick` keeps it): 137
  spawns of one capture, each up half the time -> 145. The workshop's south (6675-6709, 263-310) had lacked its wintergrip
  (82 first sightings), two enforcers (109), two workers (95) and overseer (45). Test `test_winterlands_spawn_fill`.
- **The respawn** 180-360 -> 120-240 s: of 3,750 deaths, Logan's leaving a censoring (Kaplan-Meier), none in the
  first 120 s, half by 176 s, 69 % by 224 s.
- **The gifts**: 537 in view in the runner's 20.7 h, 0.43 a minute (was 0.3), 39 % first seen at the edge of view; of
  361 opened 209 traps, 121 score, 27 bonus. A trap is one of two: 35-60 and no bleed (77), or 9-18 and a bleed half the
  time (71 of 132). One left alone lasts 60-65 s, another player opens it first at 0.012 a second. Test
  `test_winterlands_gift_odds`.
- **Logan's numbers undone of his song**: the black ice's, the wolfrider's, the serpent's, the shardling's and the
  enforcer's were entered as seen, under his 19.1 % Song of Discordance, which the world takes off again.
- **The snow serpent's surfacing**: Logan hit 18 of 31 times within 6, 0 of 21 at 7-12; the pets 67 of 112 within 6
  (`chance` 0.6, `chance_player` 0.58).
- **The tree spirit's treewalk** (`blink`, `player_p`; `wintervines` `on_blink`): out of view with no cue 632 times by 547
  spirits, 13.0-18.3 s apart, up 3.4-5.6 s later beside one of ours with its vines: 'You are caught in wintervines!' (held
  5.1 s) and two numbers of 6-30 on Logan 29 times (1,211 in all, 3 % of the damage on him), two of ~22 on a pet 368
  times, none at 241. It was one number of 16-24 every 20 s on whoever it fought beside it. Test
  `test_winterlands_treewalk`.
- **The first cue after the war flag** (`first_s`), 1,472 fights from idle, those that died first censored, the median:
  packed snow 1.4 s (was 2-6), shardling 1.4 (1-4), wolfrider 1.3 (1-4), miscreant 1.5 (1-5), yeti 3.5 (1-5), black ice
  0.9 (1-4), kobold engineer 0.9 (1-5), arctic arachnid 0.7 (1-5). A packed snow lives 4.2 s and a tree spirit 6.0 from
  the war flag (medians), so a late first cue took many of them away. Test `test_winterlands_first_cues`.
- Seen, not modelled: the reindeer Logan rides after an outrider's death or from the pen at the south tip (5 % of his
  steps, twice the pace).
- **Batches** (seed 17, his flags; before: 96 runs of the scenario at the night's start; after: 24 runs with all of the
  above and the pets' damage of the same night), an hour, live 2026-12-19 to 12-24 last (88 visits, 19.4 h): kills by
  parity 156 -> 203, live 195 (time to kill over 19 types 1.35 -> 1.00 of live's); on Logan 1,179 -> 1,361, live 1,944.
  Share of it, before -> after / live: gift trap 0.20 -> 0.20 / 0.14, gift bleed 0.22 -> 0.17 / 0.13, bleed 0.15 -> 0.16
  / 0.14, winter storm 0.12 -> 0.08 / 0.14, wintergrip 0.05 -> 0.06 / 0.09, black ice 0.02 -> 0.05 / 0.06, packed snow
  0.01 -> 0.04 / 0.04, tundra shaman 0.06 -> 0.01 / 0.01. A share moves by a fifth from one 24-run batch to the next
  (gift trap 0.18-0.20, black ice 0.02-0.05).
- **The winter storm like with like**: 7.1 of the 18.7 h live came before b2dc541b (2026-12-21 09:05), when Logan stood
  3-4 off it: 507 an hour on him, 29 % of the time within 4 before, 6 % after. Main's runner in this simulator (24 runs):
  107 an hour, 0.08; without its keep-off (16 runs) 585, 0.33. Weighted by the live hours 288 an hour and 0.19, live
  325 and 0.14.

### Winterlands: the walk back past a crystal (nightly 2026-12-25)

Live 2026-12-24 22:48:01 (hunt-20261224-215418-906b, run review finding 2; docs/NIGHTLY_TODO.md `rejoin-into-crystal`):
a shardling's crystal on (6747, 177), Logan stepped to (6740, 179), 7 off it, and in the same second "back to
ScarletUOhansson at (6749, 180)" walked him past it; its shards at 22:48:02.27, 130 by their bleed, lowest 23.
`Team.rejoin` asked no ground mark. Now it waits while a hit due within seconds (`landing_zone`) covers the pet's tile or
the straight way there, and stops for a new one (`tamer.REJOIN_MARK`, `Team.rejoin_landing`). test_sim
`test_winterlands_crystal_rejoin`: those tiles, back 1.3 s before the burst: 4 off it and impaled before, 7 off till it has
burst and then back now. 48 runs, Winterlands normal, seed 17 (the black ice's radius 22 in both arms):

| | `REJOIN_MARK` off | on |
|---|---|---|
| runs with a Logan death | 8 | 7 |
| value banked an hour | 20,921 | 20,991 |
| damage on Logan an hour | 1,735 | 1,703 |
| the shardling's bleed on him an hour | 30 | 38 |
| pet deaths an hour | 0.30 | 0.30 |

The hold came 0.3 times an hour (7 in 23.6 h), so the batch shows only that it costs nothing; the bleed's difference is not
its doing as far as 7 holds can say.

### Winterlands: the black ice's second wave (nightly 2026-12-25)

Live 2026-12-24 22:22:29 (hunt-20261224-215418-906b, run review finding 3; docs/NIGHTLY_TODO.md `black-ice-second-wave`):
its first wave took 61 from Logan 14 off it, he stepped out to 19 off, was webbed there, and the next wave 8.2 s later took
75 (100 -> 25), the black ice out of view by then. The scenario and the runner had its ice 18 long.

**The measure**: every cue (action 5, 10 frames) of a black ice in nine captures (20261219_115610 to 20261224_105200), a
WorldRuntime replay: 87 cues, 75 waves with their ice in view and no second black ice's art among it. The farthest ice tile
of a wave: 22 off it in 17, 21 in 19, 20 in 8, 11-19 in 31 (some of it past our view). The farthest of us hit: Logan 19 off
at 22:22:37 (56 pieces from beside the tile it was last seen on 7.4 s before, up to 22 off), then a pet at 16 and Logan at
15. Every one of ours in a cone was in its sight by our map, so the captures don't say whether a wall shelters from it: a
tile out of its sight inside the cone is not taken for clear.

**Changed**: radius 22 in `winterlands.json` and `tamer.SPRAY_R`. 22 is past the view of 18, so the runner remembers an awake
one that left it for 10.5 s, its longest gap between waves (`SPRAY_CYCLE_S`, `Team.spray_gone`), forgets it once its tile is
in view without it, and does not call the pets off it as "left the client's world" (`Team.stepped_off`: they brought it and
its cone back). The step out takes a tile out of its sight before one up to 2 steps nearer (`SPRAY_SIGHT_STEPS`), and with
the wave wound up and no tile out of the cone within 6 steps goes on to one within 12 (it stood still before). test_sim
`test_winterlands_black_ice_second_wave` (the 22:22:29 tiles; its second wave hits him with the reach of 18 and no memory).
`test_winterlands_black_ice_order`'s 14:44:40 scene has its wave 4 s after the 'All Kill' now, as live: one a second after
it can't be outrun from 11 off. 48 runs, Winterlands normal, seed 17, the scenario's radius 22 in both arms:

| | the runner's 18 | 22, remembered |
|---|---|---|
| runs with a Logan death | 7 | 6 |
| value banked an hour | 20,991 | 20,771 (-222, standard error 566) |
| damage on Logan an hour | 1,703 | 1,638 (-65, standard error 48) |
| the shards on him an hour | 74 | 56 |
| pet deaths an hour | 0.30 | 0.34 |

Fewer hits by it and nothing else beyond the noise of 48 runs. One run of the second arm ended aborted: his ghost found no
way to the wandering healer after a death to an enforcer's bleeds.

### Winterlands: orders no pet hears (2026-12-26)

Live 07:26:19 (hunt-20261226-071931-1884): dead alone to an arctic arachnid 27 s after the step out of a black ice's cone
left both pets 23 off (docs/HUNT_LOOP.md "Winterlands", `tamer.WL_UNHEARD_R`). 288 paired sessions, Winterlands normal,
seeds 17-112 and 300-491, `--set tamer.WL_UNHEARD_R=0` against 14:

| | 0 (before) | 14 |
|---|---|---|
| runs with a Logan death | 18 | 14 (12 only before, 8 only after) |
| points a session | 47,766 | 47,389 (-378 +- 480, 95 %) |
| damage on Logan a run | 369 | 383 (+14 +- 17) |

All within the noise; kept on the principle (no pull with no pet to take it) and the live death. The rule fires in about one
session in three.

The same day, after the run reviews: the walk back waits while he is hurt with no potion ready (`approach_unsafe` first),
and that rule counts a bleed's own ticks (`tamer.dot_ticks`: a timer a tick, its value) instead of 30 each. The same 288
seeds: 2 runs differ, points +17 +- 28, runs with a death 14 -> 15 (seed 85, a black ice and a slush, no bleed in it). The
simulator sends no timers, so the ticks' values are proven by `test_winterlands.py` `test_approach_unsafe` alone.

## Tidal Tomb: the corpse during a vet channel (2026-12-26)

`tamer.VET_CORPSE_COME` 0 against 3 (docs/HUNT_LOOP.md, the dip for a pet out of reach): `run.py --scenario tidal_tomb
--level 3 --week normal --runs 96 --seed 17 --others`, 85 game hours an arm, intervals by a bootstrap over the pairs:

| | 0 (before) | 3 |
|---|---|---|
| value banked an hour | 209,415 | 236,867 (+5,717 to +48,975) |
| value looted an hour | 250,665 | 254,942 (-3,922 to +12,689) |
| runs with a Logan death | 19 | 12 |
| damage on Logan an hour | 192 | 195 |
| pet deaths an hour | 2.22 | 2.25 |

Most of the gain is the loot of the runs that no longer end in a death; the looted value alone is within the noise.

### Winterlands: pets behind, waits and ways round (nightly 2026-12-26)

Run reviews of 2026-12-25 (hunt-20261225-123925-8a79, -125526-0afa, -164730-17c5, -190814-f004): 4-7 % of the time inside
went on running back for pets 13 tiles off, and three of the runs' lowest hits came from a wait or a way taken without a
look at what stood by it. Each rule has its switch in `tamer`; the tests in test_sim stand on the live tiles.

- **A pet left behind** (`PET_LAG_LOOK`). 17:52:13-48 ScarletUOhansson stood on (6701, 238) and Logan ran 15 times to and
  fro: `rejoin`'s 'All Follow Me' asks for 12 tiles before the walk, the patrol stops only at 13. Now one walk back and the
  call on arrival. Pets on their way are waited for in place, so a mounted Logan goes at their pace; he ran 6-9 steps back
  to them 130 times in the 19:08 run. `test_pet_lag`: stuck, 25 s: 6 walks back and no command -> 1 and one; pets at half
  his pace over 117 steps: 3 walks back -> 0. The simulator has no reindeer.
- **No standing still for the pets' sight under a charge** (`SIGHT_COMING`). 12:47:49-52 a mechanical minion came at Logan;
  he stepped 3 off the pets and waited 2 s so that they would see it, 100 -> 11. For one coming at him: 'All Guard Me' and
  a step to the pets' far side. Any other such wait, and those of an 'All Kill' for its cursor and answer, ends on a
  number on him, a charge, or the target awake within 3. `test_sight_coming`: 4 of the charge's numbers -> 0, and
  4 -> 1 with the charge from elsewhere. The simulator's pets take an order without sight.
- **No walk the long way round to a target** (`APPROACH_DETOUR_STEPS`). 20:01:24 a mirror ice 12 off by 36 steps: 10 of
  them, into a tree spirit's vines, 42 damage and 39 s. A way over twice the distance + 4 passes the target over.
  `test_approach_detour`.
- **The stand-off's way, not its tile alone** (`STANDOFF_ROUTE`), and **the duck's step before its order**
  (`DUCK_STEP_FIRST`). 13:15:17 the way to a tile 11 off a black ice's cone was 22 steps, toward an idle wolfrider: 100 ->
  42. Longer than 1.5 x the straight distance + 3, or by an idle monster's eyes: the next best tile, else the first one all
  the same; in a sprayer's cone only the length counts, and in a black ice's he stays (`Team.standoff_stays`). The first
  build stayed in any hitter's reach, 106 times in 96 Tidal Tomb level 3 runs, for want of a good way.
  `test_standoff_route` rebuilds the 22 steps. That moment in 20 seeded replays (ice and
  wolfrider both live): 78 -> 69 damage; staying in the cone still costs the wave (docs/NIGHTLY_TODO.md
  black-ice-order-from-the-edge). Out of it past the wolfrider's eyes: 71, not kept.
- **'All Kill' at a black ice asleep from 7 off, not 12** (`ICE_ORDER_R`, `Team.ice_near`). 19:32:06 ordered from 12 off,
  -69, 100 -> 31. With nothing awake about he first walks to a tile 6-7 off it (up to 8 steps) with the shortest way out of
  its cone: 3-4 steps, not 9-12, and the pets are on it by its first wave. The 18 live layouts
  (`logs/nightly/ice_order/scenes.json`): hit in 16 -> 9, 1,339 -> 690 damage; from 8 off 10 and 760.
  `test_winterlands_ice_near`.

Winterlands normal, 40 runs each, seed 17, `--heal-in-place --vet-range 5`:

| | runs with a Logan death | points a session | on Logan an hour | shards a run |
|---|---|---|---|---|
| all six off | 2 | 46,396 | 1,401 | 30.4 |
| `ICE_ORDER_R=0` | 2 | 46,180 | 1,384 | 33.0 |
| on | 1 | 46,275 | 1,352 | 16.4 |

Paired, the first five are level (points -216 +- 1,276, damage a run -8 +- 82); the order from 7 off takes 16.6 +- 14.4 off
the shards a run, points +96 +- 724. Both deaths of the middle row are a gift trap's bleed with a black ice's wave on top.

### Winterlands: storms, the wintergrip's pull, other players' gifts (nightly 2026-12-26)

Run reviews of 2026-12-25 (hunt-20261225-123925-8a79, -125526-0afa, -164730-17c5, -190814-f004): the winter storm's strikes
cost Logan up to 199 an hour in a run, the wintergrip's bolt 107-331, one gift another player opened 55. Each rule goes by
the scenario's data (`radius`, `while_calm`, `ranged_observed`) or a type's class, not by name, and has its own switch; each
test in test_sim is built on the live moment's tiles.

- **Struck while healing a pet that can wait** (`tamer.STAY_STRUCK`, `Team.struck_here`). A keep wider than --vet-range (the
  storm's 6, the supplies' 5) made him stay to heal inside the hit, and mid-channel take no step at all: 13:20:21-27 four
  strikes for a pet at 93 %. Inside the hit itself (its `radius`, not the keep) and the pet at 75 % or more he steps to a
  tile in the supplies' reach out of it, the channel going on, else out of the zone. `test_winterlands_storm_stay`: 50 -> 0
  damage in 5 s; for a pet at 40 % he stays, as before.
- **A pacified storm strikes on** (`tamer.CALM_ZONE`, `CALM_HITS`: the types with a `while_calm` hit round themselves; the
  winter storm, the rage daemon, the sanguine effigy). Its zone went with the war flag Peacemaking takes: the pets sent off
  it, the loot walk 3 off it, 41 damage. The zone stays while our song holds it and 5 s past its last war flag, and the pets
  stay on it. `test_winterlands_calm_zone`.
- **Peacemaking at another monster on the pets first** (`tamer.CALM_HITS_LAST`): 18 of 32 tries had gone at storms. Alone on
  the pets the storm still gets it (its swings [INFERENCE: the song stops those]). `test_winterlands_calm_song`.
- **The patrol round an awake area hitter left to other players** (`crawl.HIT_KEEP`, `HuntLoop.left_alone`,
  `Crawl.hit_near`): its keep is no-go and the walk stops as one comes within it. 13:06:07 and 13:10:29 the patrol walked to
  2 and 1 off a storm that was no target of ours, and nothing told the patrol. `test_winterlands_hit_keep`. The simulator has
  no such storm (its other players fight out of view).
- **The wintergrip ordered from outside its shot: built, off** (`tamer.SHY_ORDER`, `Team.shy_back`, `kill_r`). 'All Kill' goes
  from 12 off, inside its 13; the order wakes it, its spell begins within a second and lands up to 17 off. On, a shy target is taken
  from 16 off, and from inside its shot he first steps back past its reach (up to 5 steps), or orders and steps out of its
  sight (2 steps) at once. An 'All Kill' was taken at 13-18 tiles in 101 of 133 live tries, none of them in this event.
  `test_winterlands_shy_order`, the tiles of 19:47:54: ordered from 14 off and no bolt, before from 12 and a bolt of 33.
- **A gift another player is riding for** (`loop_hunt.WL_GIFT_RIVAL`, `gift_rival`, `gift_off`): left to him when he is there
  no later than we could open it, and Logan 3 off it, since the trap takes everyone beside it; no pause before the click after
  a walk. `test_winterlands_gift_rival`. The simulator shows no such rider, so no batch prices it.
- **The patrol on a bleed** (`tamer.PATROL_BLEED`, `Team.bleed_tick`): with nothing awake within 14, by the ticks seen (16-18
  for a gift's, 30 believed) and the potions to come; an 'All Kill' keeps the strict figure. `test_winterlands_patrol_bleed`.

48 runs, Winterlands normal, seed 17 (in brackets the change a run against "off" and its standard error):

| | off | all seven | all seven, the order's call-back fixed |
|---|---|---|---|
| runs with a Logan death | 6 | 4 | 7 |
| event points an hour | 191,009 | 190,000 (+574, 1,790) | 189,681 (+284, 1,782) |
| damage on Logan an hour | 1,455 | 1,504 (+33, 52) | 1,556 (+57, 45) |
| the winter storm on him an hour | 83 | 54 (-14, 9) | 84 (+1, 9) |
| the wintergrip on him an hour | 51 | 91 (+20, 7) | 97 (+23, 6) |
| value banked an hour | 21,409 | 18,147 (-1,487, 677) | 20,185 (-497, 616) |

**`SHY_ORDER` is off**: its replay is mended and the wintergrip still hurts him nearly twice as much. In the first batch the
order was called back a second later by an 'All Guard Me' owed from the last kill and the target passed over beside him
(seed 47); fixed (`test_winterlands_shy_order`, its last check), it changed nothing: back-offs 2 -> 38 -> 41, patrol stops
41 -> 196 -> 195 in the three batches. Something else keeps him about an idle or half-woken wintergrip; not found.
**The other six alone, as shipped** (`SHY_ORDER` off, the same seeds), level with "off": runs with a Logan death 6 -> 5, event
points an hour 191,009 -> 194,809 (+1,990 a run, standard error 1,986), damage on him 1,455 -> 1,471 (+9, 44), the storm on
him 83 -> 76 (-3, 9), the wintergrip 51 -> 68 (+9, 5), value banked 21,409 -> 21,110 (-131, 725). No gain shown; they are on
for the live moments they mend. The gold the first batch lost went with `SHY_ORDER` or was chance.

Logan's death at 12:29:12 (hunt-20261225-113638-d3eb) was two storms an ally had fought, brought onto him by the pets called
off them and put back on guard, 13 strikes in 10 s: 7e285558 (`THEIRS_STRIKE_S`) is the rule for it, and
`test_winterlands_their_storms` replays it (249 -> 56 damage).
