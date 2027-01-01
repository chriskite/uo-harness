# uo-harness

An AI agent harness that plays **Ultima Online Outlands**.

Current status: **Phases 1 and 3 done; Phase 2 (world model) re-validated offline after an S2C decode correction; Phase 4 (agent runtime) under way: the lumberjack loop (harvest → boards → inn rental room storage, no deeds) ran end to end live on the Test Shard on 2026-09-29** ([`docs/LUMBER_LOOP.md`](docs/LUMBER_LOOP.md) §13). **Since 2026-10-04 every trip starts and ends at the character's home (`harness/data/homes.json`); since 2026-10-21 that is Logan Wolf's house (2026-10-04..21 his rental room via the DTF house steward): a recall to the landing rune nearest the grove (the character's own books, or a DTF library tome after the own book's recall into the guild house), home by the own book's rune that lands at the house, the logs converted to boards and stored in the house's Resource Stockpile; no bank and no speech. Offline-proven (`test_loop_lumber.py`) and run live on 2026-10-04 22:06–22:17 (Outland Dan, Horseshoe Bay: 240 boards into the chest; docs/NOTES.md "First live room-storage trip")** (LUMBER_LOOP.md §12.5; 2026-10-01..04 the loop banked the boards instead). Phase 3's acceptance task, an unattended bank run (walk to the banker, open the bank box, walk back), completed live on the Test Shard on 2026-09-29. The proxy runs the world model live (state port), records durable harness memory ([`docs/MEMORY.md`](docs/MEMORY.md)), hides agent walk confirms from the client and re-anchors it client-side, and never sends anything of its own to the server. See [`HANDOFF.md`](HANDOFF.md), [`docs/MOVEMENT.md`](docs/MOVEMENT.md), [`docs/CIPHER.md`](docs/CIPHER.md). Read [`ANTICHEAT.md`](ANTICHEAT.md) first — it defines the safety constraints every design decision follows.

**Since 2026-10-02 the lumber job optimizes itself** (logs/hour as the proxy for gold/hour): `ctl lumber plan` picks the next spot by Thompson sampling over every recorded trip, the trip size from each spot's learned death, sent-home and theft hazards and walking overhead (a renewal-reward rate since 2026-10-04: a death banks nothing and loses every unblessed item carried), the tree regrowth window from harvest memory, and the hatchet from tool bonus, wear and the loss on death, rescaling old data to today's skill ([`docs/LUMBER_LOOP.md`](docs/LUMBER_LOOP.md) §6, `harness/lumber_opt.py`; overseer procedure in [`docs/OVERSEER.md`](docs/OVERSEER.md) §5). **Since 2026-10-03 it reaches the whole map:** spots near the ~360 Witcher runes are recalled to from the public Cambria rune library and left by our own runebook ([`docs/research/WORLD_LOCATIONS.md`](docs/research/WORLD_LOCATIONS.md)), failed spots are set aside by evidence, and the overseer's walks route around hostile creatures (`harness/travel_guard.py`). **Since 2026-10-04 it chops by Smart Harvest** (the hatchet's cursor answered with ourselves, as the stock client does; the runner picks where to stand, the server picks the tree): built and proven offline, the attended live trip that measures its reach is pending (docs/PLAN.md "Smart Harvest for lumber"). **Since 2026-10-07 a spot is the forest around its window** (`ctl lumber forests`, `harness/lumber_forest.py`: a walkable flood fill over the trees, up to 800 trees, neighbouring spots merged): 54 of 90 eligible spots are still capped by their trees, down from 118 of 123 (docs/LUMBER_LOOP.md §6 "Forest spots"). **Library hops (2026-10-07):** a leg that ends early carries its logs on from the home rune library to the next spot when the plan says that beats storing them first (docs/LUMBER_LOOP.md §6 "Library hops").

**Since 2026-10-19 there is a mining job** (`harness/loop_mining.py`, `ctl run mining`; spot planner `ctl mining plan`, `harness/mining_opt.py`): from home it recalls to the landing nearest a natural forge with ore around it (seed spots from the map files: `python harness/ore_nodes.py spots`), digs by Smart Harvest (the pickaxe's double-click, as in the live hand-mining capture 20261019_200350), smelts at that forge, carries the ingots home in the trapped pouch and drops them into the house's Resource Stockpile; it reuses the lumber runner's trip, threat and home handling (a `LumberLoop` subclass). Offline-proven (`test_loop_mining.py`) and run live on Outland Dan since 2026-10-19 (docs/PLAN.md "Mining runner", docs/NOTES.md).

**Since 2026-10-12 the hunt runner can fight a tamer's way** (`loop_hunt.py --pets`, `harness/tamer.py`, [`docs/HUNT_LOOP.md`](docs/HUNT_LOOP.md) "Pets"), learned from the user's Mausoleum trip on Logan Wolf: pets on "All Guard Me" engage what comes, Discordance / Provocation / Peacemaking only at what they already fight, veterinary supplies keep them up, "All Follow Me" before every recall, a pet down ends the run, and nothing ever releases a pet. Offline-proven (`test_loop_hunt.py pets`); not run live yet.

**Since 2026-10-13 the combat runner can be run in a simulated Mausoleum** (`harness/sim/`, [`docs/SIM.md`](docs/SIM.md)): the level Logan Wolf fought on, on the real map with line of sight, its creatures and our pets calibrated from that trip's capture and the wiki, the unmodified `--pets` runner on virtual time (a 30-minute hunt in 2-5 s; `python harness/sim/run.py --runs 24 --compare`). Since 2026-10-24 also in **Tidal Tomb** (`--scenario tidal_tomb`: the three levels Logan reached, since 2026-10-25 level 3's first part with its Recovery Dolphin and area-hitting creatures, the underwater levels' oxygen as measured live; docs/SIM.md "Tidal Tomb"), since 2026-10-28 in **the Ossuary** (`--scenario ossuary`: its four levels from the user's three visits, the hunt on level 3, its emote-then-hit specials; docs/SIM.md "The Ossuary"), since 2026-10-31 in **Cavernam** (`--scenario cavernam`: its three levels from the user's three visits, the hunt on level 3, its upscaled creatures and the silicite's Silica Shards; docs/SIM.md "Cavernam"), since 2026-11-08 in **Shadowspire Cathedral** (`--scenario ssc`: levels 1 and 2 from the user's seven visits, the hunt on level 1, its one-way strips and the mud gargoyle's puddles; docs/SIM.md "Shadowspire Cathedral"), and since 2026-11-26 in **Mount Petram** (`--scenario petram`: its three levels from the user's one visit, the `petram-shift` skill's hunt on level 2, the ankheg's dig and the moss giant's slam; docs/SIM.md "Mount Petram"), since 2026-12-15 in the revamped **Inferno** (`--scenario inferno`: its levels 1-3 from the user's three hand trips of 2026-12-14, 18 creatures the wiki lacks, the lava elemental's lava pool and the bonfire wisp's spells that killed Logan there, the `inferno-shift` skill; never run live; docs/SIM.md "Inferno"), and since 2026-12-18 in **Time Dungeon** (`--scenario time`: level 1's east part from the user's seven hand trips of 2026-12-17, the crawl kept inside it by `--crawl-box`, the slams' knockbacks and the scouts' spike traps, the `time-shift` skill; never run live; docs/SIM.md "Time Dungeon"), and since 2026-12-19 in **Aegis Keep** (`--scenario aegis`: levels 1-4 from the user's four hand trips of 2026-12-18/19, the way down by its teleporters and out by level 3's crimson gate, its bleeders, bombs and the blood curdler's scream, the `aegis-shift` skill; never run live; docs/SIM.md "Aegis Keep"). Since 2026-10-25 with **any of Logan's eight pets**, their Guide stats, abilities and Taming Bestiary perks and his Healer's Codex as read from his gumps (`run.py --team / --bestiary`, also on the viz Sim page; docs/SIM.md "Pets, teams and perks").

**Since 2026-12-31 the ocean fishing runner has a simulator too** (`harness/sim/ocean_run.py`, [`docs/SIM.md`](docs/SIM.md) "The ocean"): the real ocean map, ships, Spyglass, Fishing Spots, monsters and NPC ships, measured from five captures, with the unmodified `loop_fishing.FishingLoop` at about 160 times real time. It is Phase 1 of a new fishing runner planned in [`docs/FISHING_AI.md`](docs/FISHING_AI.md). Phase 2 (2027-01-01) is its picture of the water (`harness/ocean_belief.py`: where spots and ships are, and which ships are dangerous), which the viz Live page shows to anyone sailing.

**Since 2026-10-03 the captured Outlands Discord feeds a vetted knowledge base:** `harness/discord_kb.py` extracts grounded claims with Sonnet, clusters and adjudicates them into facts with deterministic verdict rules (official / consensus / single-source / disputed), promotes official and consensus facts into the overseer's `ctl know` store (tag `discord`, source `community`/`doc`), and writes the digest [`docs/research/DISCORD_KB.md`](docs/research/DISCORD_KB.md) for coding agents (docs/PLAN.md "Discord knowledge base").

**Since 2026-10-08 the official wiki, news/patch notes and forums are in the knowledge base too:** `harness/outlands_web.py` captures wiki.uooutlands.com, the uooutlands.com news posts and six game-info sections of the forums; `harness/web_kb.py` syncs every wiki and news section into `ctl know` as written (tags `wiki` / `news`+`patch`, sources `wiki` / `doc`, superseded when the source changes); `harness/forum_kb.py` runs the forum posts through the Discord KB pipeline (tag `forum`, facts last seen before 2023 kept out) and writes [`docs/research/FORUM_KB.md`](docs/research/FORUM_KB.md) (docs/PLAN.md "Wiki, patch notes and forums in the knowledge base").

**Since 2026-10-04 the harness knows two rune libraries:** the public Cambria one (Witcher set) and the DTF guild house's 36 tomes (839 runes: a Witcher set plus towns, docks, dungeons and POIs), each rune with the tile it lands on, read off the tomes by `ctl act read_tomes` without recalling, and the runes of the character's own runebooks and tomes (`ctl act recall <book> --check` reads and remembers them; runebook sextant lines become tiles). `ctl runes near X Y` / `runes find WORDS` name the rune for a destination; `ctl act recall --library dtf --rune NAME`, `--witcher N` or `recall <book> --rune NAME` uses it; lumber trips recall out to the landing nearest the grove from the home library or their own books ([`docs/research/WORLD_LOCATIONS.md`](docs/research/WORLD_LOCATIONS.md) §5).

Setting the harness up on another computer, and moving the memory store between computers: [`SETUP.md`](SETUP.md).

## Architecture (decided)

```mermaid
flowchart LR
  subgraph Client
    CUO[Outlands ClassicUO.exe<br/>stock, untouched]
  end
  subgraph Harness[Agent Harness - Python]
    PX[Rewriting TCP proxy<br/>localhost:2593 + Huffman codec<br/>+ agent injection]
    WM[World model<br/>entities / gumps / journal / stats]
    AG[Agent runtime<br/>LLM planner + skills]
  end
  CUO <-->|UO protocol, via WinDivert NAT| PX
  PX <-->|client traffic + agent packets,<br/>walk seq/key on one ladder| SRV[game server :2593<br/>IP chosen per login]
  PX --> WM --> AG
  AG -->|action packets| PX
```

- **Localhost proxy** between the stock client and the game server; the client reaches it through a WinDivert NAT ([`docs/INTERCEPTION.md`](docs/INTERCEPTION.md)), `settings.json` is untouched. No client modification, no synthetic OS input.
- **What the server sees:** the client's own traffic plus the agent's injected packets, each built in the stock client's shape (layouts from the client's own packet table, companion packets and ordering as the client sends them). Walks from both senders share one seq/fastwalk-key ladder (docs/MOVEMENT.md). The proxy never originates a packet of its own; it drops one kind of client packet: a reply to a target cursor the agent already answered (ANTICHEAT.md §8.18).
- **What only the client sees:** agent walk confirms are hidden; the proxy hands the client fabricated 0x21 re-anchors, gump closes and target cancels so its screen matches the server (ANTICHEAT.md §8.11, §8.18).
- Protocol ground truth: upstream ClassicUO source (`ClassicUO-main/` locally, not committed; fetch via codeload — see below).
- See [`docs/PLAN.md`](docs/PLAN.md) for phases and rejected alternatives, [`docs/NOTES.md`](docs/NOTES.md) for the operational knowledge base.

## Hard facts (verified 2026-09-27)

| Fact | Value |
|---|---|
| Client | `ClassicUO.exe` STANDARD_BUILD **1.0.2.544** at analysis time (2026-09-27); the launcher patched it to **1.0.2.550** on 2026-09-28 (JWT `version` claim). NativeAOT native binary (no IL, no injection surface) |
| Launcher | `Outlands.exe` — patcher + OutlandsID login UI, elevates (UAC), `-installed` arg |
| Install dir | `C:\Program Files (x86)\Ultima Online Outlands` — **never write into it** |
| Game server | literal IP from the HTTPS login response, varying by login: 74.91.115.123 (Test Shard), 35.71.142.123 and 52.223.17.219 (2026-09-30), all on :2593. The NAT diverts any IP on :2593 (`play.uooutlands.com` does not resolve) |
| Auth | `https://login.uooutlands.com` (Cloudflare), JWT with `uooutlands.com/identity/claims/*` |
| Runtime net surface | exactly 2 connections: short HTTPS auth + persistent game TCP. No telemetry/beacons |
| Test account | shard "Test Server", character `TestWorth` (settings.json) |
| Assistant | Razor CE fork compiled into client; scripts dir `ClassicUO/Data/Plugins/Assistant/Scripts/` |

## Safety doctrine (summary — full version in ANTICHEAT.md §8)

1. Never touch the client process or files. 2. The proxy never originates server-visible packets; `Send_TimeSyncPingReq`/keepalives pass through unaltered; agent packets are stock-shaped. 3. Human pacing with jitter, human-length sessions. 4. Honor Razor-gating signals (halt when server restricts assistants). 5. No DeviceId/TPM/2FA spoofing; log in via official launcher. 6. No writes to the install dir. 7. CAPTCHAs are human-solved by default (the runner pauses and beeps); the viz header's `captcha [human|auto]` toggle switches to auto-solve from the gump layout (`harness/captcha.py`, margin-gated, falling back to the human).

## Repo layout

| Path | Content |
|---|---|
| `ANTICHEAT.md` | Anti-cheat/automation-detection research report (the core document) |
| `docs/PLAN.md` | Build plan: phases, deliverables, rejected alternatives |
| `docs/paper/` | The case-study paper: [`uo-harness-paper.html`](docs/paper/uo-harness-paper.html) (one self-contained page, no network). Rebuild with `python docs/paper/src/build.py` (sources in `docs/paper/src/`; needs `bun install` there and `playwright install chromium`). Shareable edition with characters, guild and author renamed and the guild house's location withheld: [`uo-harness-paper-pseudonymized.html`](docs/paper/uo-harness-paper-pseudonymized.html), built with `--pseudonymize` from the rules in `docs/paper/src/pseudonyms.json` (the build refuses to write it if a forbidden name survives) |
| `docs/NOTES.md` | Operational knowledge base (environment, gotchas, protocol nuggets) |
| `extract_strings.py` | ASCII+UTF-16 string extractor for native binaries |
| `scan_ac.py` | Categorized anti-cheat string scanner + context dumper |
| `scan_endpoints.py` | Network endpoint extractor (URLs/hosts/paths) |
| `scan_launcher.py` | Launcher fingerprint + API surface extractor |
| `ghidra_scripts/ACXrefs.java` | Ghidra headless xref script for flagged strings |
| `monitor_endpoints.ps1` | Per-process TCP endpoint monitor (behavioral capture) |
| `launch_game.ps1` | Game launcher helper (handles elevation) |
| `api_surface.txt`, `endpoints.txt`, `grep_hits.txt`, `launcher_hits.txt`, `behavioral_endpoints.csv` | Evidence artifacts |

## Not committed (regenerable / third-party)

- `ClassicUO.exe` copy, `strings.txt`, `launcher_strings.txt` — regenerate with `extract_strings.py`
- `ghidra/` — Ghidra project (re-run headless import; see NOTES.md for invocation gotchas)
- `ClassicUO-main/`, `Razor-master/` — upstream source trees:
  - `curl -sL https://codeload.github.com/ClassicUO/ClassicUO/tar.gz/refs/heads/main | tar xz`
  - `curl -sL https://codeload.github.com/markdwags/Razor/tar.gz/refs/heads/master | tar xz`

## Toolchain

Python 3.13 per-user install, plain `python` on PATH · Git `C:\Program Files\Git\cmd` · Bun 1.4.2 `~\.bun\bin` · Ghidra `~\ghidra_12.1.4_PUBLIC` (laptop only) · Java 25 (Temurin) · Wireshark `C:\Program Files\Wireshark` (laptop) · git push via SSH host alias `github.com-uoharness` (deploy key `~/.ssh/uo_harness_deploy`, laptop) or the user's own GitHub key (desktop). Second computer: SETUP.md.
