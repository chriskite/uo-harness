# MEMORY.md — the harness's durable memory (SQLite)

Status: **built 2026-09-29** (`harness/memory.py`). Decision and rationale are in docs/PLAN.md
(Phase 4, "Harness memory").

## What it is

This is everything the harness **experiences and learns while playing**:
- the event stream
- walk evidence
- harvest nodes
- loop episodes

It lives in one SQLite file, `harness/data/harness.db`, which is gitignored. Per AGENTS.md
Rule 0 (user clarification 2026-09-29), this is runtime memory, not engineering knowledge, and
it is never committed. What the repo keeps is how the memory works (this doc, the code) and the
capture fixtures that tests cite. It is backed up hourly to the NAS (docs/NOTES.md "Backups"). One
computer holds it at a time; `harness/dbhandoff.py push|pull` moves it between computers (docs/NOTES.md
"Two computers", `SETUP.md`).

Why SQLite:
- It's durable: the file is on disk, and the WAL journal survives crashes.
- It's indexed and queryable with plain SQL.
- It's in the stdlib.
- It supports concurrent readers while one writer works.

The proxy's in-memory event ring (`EVENT_CAP` 5000) stays as the hot cache for state-port
readers. The store is the long-term record.

Rejected:
- Keeping JSON files. `walkmem.json` was 2D, facet-less and rewritten whole, and the harvest
  JSON needed load/save races.
- A server database (Postgres). It needs a service, which is too much for one local harness.
- DuckDB. It's analytics-first, not in the stdlib, and has a single-writer file lock.

## Schema (v7, `memory.SCHEMA`)

| Table | Key | Contents |
|---|---|---|
| `sessions` | `id`, unique `tag` | `source` (`live` from the proxy, `ingest` from a capture), `started`, `ended`; v6: `account`, `char_name`, `char_serial` (who the session logged in as, set from its `login` / `char_select` / `login_confirm` events; `python harness/memory.py backfill-identity` fills older rows from their events, the raw S2C capture's first 0x1B, or the newest episode of the same character name) |
| `events` | (`session`, `seq`) | every state-port envelope: `t`, `origin` (`world`/`proxy`), `ev`, `data` (JSON). Index (`ev`, `t`) |
| `walk_moves` | (`facet`, `x`, `y`, `z`, `dir`, `ok`) | server-confirmed moves (`ok`=1) and denies (`ok`=0) with count `n`, `first_t`, `last_t`. `z` = -32768 when unknown |
| `harvest_nodes` | (`facet`, `x`, `y`, `z`) | `graphic`, `attempts`, `successes`, `yield`, `depleted_at`, `unreachable_at`, `not_tree`. A node is a tree tile, or since Smart Harvest (2026-10-04) the tile the lumber runner stood on (`graphic` NULL: its attempts and yield; the server doesn't say which tree it chopped) |
| `harvest_attempts` | (append) | `t`, node, `outcome` (success/fail/depleted/not_tree/unreachable; since 2026-10-04 `nothing_near`: a tree within reach of a stand where the server said "You do not see any harvestable resources nearby.", which sets its `depleted_at`; a mark, not an attempt), `amount`. Index by node and time (regrowth and yield statistics) |
| `episodes` | `id` | `loop`, `t_start`, `t_end`, `data` (the trip row JSON). Lumber rows since 2026-10-02 (every trip, aborted ones too): `spot`, `outcome` (since 2026-10-04 `stored`: the boards were stored at home (the rental room's chest 2026-10-04..05, its stockpile until 2026-10-21, the house's since), or `aborted`; bank-era rows say `banked`, the oldest none, and stay readable as history), `why`, `phases_s` (since 2026-10-04 `harvest`, `to_room`, `convert`, `store`; `to_room` keeps its name: since 2026-10-21 the way home to Logan Wolf's house, the recall home and the walk to the landing tile, 2026-10-04..21 home and into the rental room; bank era `harvest`, `convert`, `to_bank`, `store`), `walk_out_s` (trip start to first chop: the recall into the guild house and the walk to the library included; 2026-10-04..21 the room exit), `chop_s`, `tree_walk_s`, `skill`, `hatchet`, `mounted`, `buffs`, `character` {serial, name} (the planner finds the character's home by it when the proxy is down), `carried_end`, `dry`, `logs`, `stored`, …; since 2026-10-03 also `lockout_s`, `stationary_s`, `travel` (the legs, `loop_lumber.leg_summary`; since 2026-10-04 the `out` leg carries its `landing` {source, library, tome, book, name, x, y}), `travel_s`, `supplies` {library_charges, own_charges, recall_casts, reagents_used}, `skill_end`, `skill_gain`, `weight_end`, `players_seen`, `players`, `hatchet_uses_seen` (docs/LUMBER_LOOP.md §6 "What the optimizer learns from"); since 2026-10-03 `creature` {escapes, hits_lost, recalled, why, runs, hits, avoided_trees} and `creature_blocked` (docs/LUMBER_LOOP.md §13 "Running from a creature"). JSON fields: no schema change |
| `junctures` | `id` | v2. Overseer wake-ups: `t`, `source` (runner or `ctl`), `kind` (task_done, task_failed, captcha, stuck, threat, theft_suspected, death, low_supplies, …), `severity` (info/attention/urgent), `summary`, `data`, `acked_t`. See docs/OVERSEER.md |
| `chat` | `id` | v2. The viz chat and the overseer's visible thinking: `role` (user/overseer/system), `kind` (message/thought/action), `text`, `data` (`{"via": "telegram", "message_id": N}` on user rows from the Telegram bridge) |
| `job_events` | `id` | v2. Job analytics facts other than trips: `job`, `kind` (death with `data.cause`, theft (lumber: since 2026-10-03 with `carried` {logs, boards}: the load in the pack just before the loss), pk_seen, flee, …), `facet`/`x`/`y`, `data`. Since 2026-10-03: `travel` (job lumber: a recall out or home, `data.leg` out/home + the escape.recall result) and `monster_seen` (job travel or lumber: a hostile creature's `serial`, `name`, `body`, `reason`, `flee_radius` at x/y; harness/travel_guard.py learns aggressive bodies and areas to avoid from them). Since 2026-10-03 `travel` also has `trip`, `spot`, `book` (the tome or our book), `witcher_rune` (out legs; `rune` is the tome's row), `library`, `s` (the leg's seconds, the walk to the library included), `walk_s`, `tries` (every cast: method, ok, failure, elapsed_s), `mana_used`, `reagents_used`, and is written for a failed walk or an untried recall too (`ok` false, `failure`); `recall` (an escape recall) has `trip`, `spot`, `book`, `tries`, and since 2026-10-03 `cause` (`player`/`creature`). Since 2026-10-03 `monster_hit` (job lumber, at our x/y: one damage episode: `body`, `name`, `serial`, `distance`, `hits_lost`, `trip`, `spot`, `attackers`, `ranged`, `reach`, `action` run/walk_on/recall/stop, `why`, …; travel_guard.learned_params learns aggressive and ranged bodies and their reach from them; docs/LUMBER_LOOP.md §13). Since 2026-10-04 `stand` (job lumber, at the stand tile: one Smart Harvest stay: `trip`, `spot`, `stand` [x, y, z], `anchor` (the tree it walked to), `range` (SMART_RANGE then), `trees` [dx, dy, distance, graphic] within 6 tiles, `attempts`, `successes`, `logs`, `faced` (our direction after each chop), `end` nothing_near/depleted/quota/break/max_attempts/interrupted: …, `s`; the data for measuring Smart Harvest's reach, docs/PLAN.md "Smart Harvest for lumber") |
| `teleporters` | (`facet`, `x`, `y`) | v3. Invisible server teleporter tiles learned by stepping onto one: `to_facet`/`to_x`/`to_y`/`to_z`, `n`, `first_t`, `last_t`. The Mover plans around them (docs/OVERSEER.md) |
| `guard_points` | (`facet`, `x`, `y`) | Tiles we stood on when the server said "You are now under the protection of the town guards." (cliloc 500112) right after a one-tile step: `n`, `first_t`, `last_t`. `Mover.step` records them live; `python harness/guards.py backfill` replays the `events` table. The lumber runner's guard flight runs to them (docs/PLAN.md "Guard flight"). Added without a schema bump (`CREATE TABLE IF NOT EXISTS`) |
| `knowledge` + `knowledge_fts` | `id` | v4. The overseer's long-term memory (below): `kind`, `topic`, `content`, `tags`, `entities`, optional `facet`/`x`/`y`, `source_type`/`source_ref`, `confidence`, `importance`, `status` (active/superseded/retracted), `supersedes`/`superseded_by`, `retract_reason`, `content_hash`, `confirmations`, `created_t`/`updated_t`/`last_access_t`/`access_count`. FTS5 (porter stemming) over topic, content, tags and entities, kept in sync by triggers |
| `knowledge_vec` | `id` (= `knowledge.id`) | Since 2026-10-03, added without a schema bump. One embedding per entry for hybrid recall: `hash` (sha1 of model name + "topic: content"), `vec` (384 float32, L2-normalised). Filled lazily by `Knowledge.search`; regenerable, so losing it costs one re-embed (~1 s on the GPU for ~1k entries) |
| `lumber_spots` | `id` | v5. Lumber spots for `lumber_opt.py` (docs/LUMBER_LOOP.md §6): `status` (active/candidate/disabled), `data` (the spot JSON; `{}` = a status override of a seed in `harness/data/lumber_spots.json`), `reason`, `source` (overseer/discover), `created_t`, `updated_t`. Written by `ctl lumber spot add\|set` and `ctl lumber discover` |
| `prices` | `id` | v5. Observed market prices, append-only (the history is kept): `item` (`hatchet:<material>[:<quality>]`, `board:<wood>`, `reagent:<name>` with spaces as `_`, `recall_charge`), `price_gp`, `t` (when observed; `ctl lumber price --at` backdates), `source`, `note`. Planning uses the newest per item (`Memory.prices`); `harness/jobs.py` values each trip at the `board:<wood>` price as of its end (`Memory.price_history`). Written by `ctl lumber price` |
| `fishing_throws` | `char_serial`, `t` | v9. Every net throw (`harness/fisher.py`): the spot's tile `x`/`y` and its how many'th throw `n`, `outcome` (small, large, crab, lobster, unique, spawn), the spot `skill` and its `parts` as JSON (NULL skill: a part not read yet), `fortune` (Mariner's Fortune running), `source` (a capture or a task). Empty until the new fishing runner writes it or `python harness/fisher.py <captures> --db <store>` does. |
| `castaway_landings` | `t`, `town` | v11. Each time a castaway aboard went home (`home` 1, `x`, `y` a little past the line he went at), and each stop at a known place that brought him nowhere (0). Read by the ocean runner, which sails straight to a place that has worked (harness/castaways.py) |
| `ocean_sectors` | `source`, `sx`, `sy` | v10. What each fishing voyage (or capture learned with `harness/fishing_opt.py --db`) saw of each 256-tile sector of the ocean: `swept` (sectors' worth of water the Spyglass showed), `spots` found, `npc` and `hunted` (NPC ships and player ships that came for us), `t` its end; `source` is the capture or `voyage-<start, unix seconds>`. Read by `ctl fishing plan`, the ocean runner's patrol and `GET /api/fishing/plan` (docs/FISHING_AI.md Phase 6) |
| `mine_attempts` | (append) | v7. Every dig outcome of the mining runner (`loop_mining.py`) on its stand tile: `t`, `facet`/`x`/`y`/`z`, `outcome` (success/fail with `amount` = ore; `nothing_near` / `no_harvest`: the stand's marks), `amount`. Index by time. Kept apart from `harvest_attempts`, which the lumber planner reads unfiltered |
| `mine_blocks` | (`facet`, `bx`, `by`) | v7. Ore state per 8x8 map block (the ore bank): `depleted_at` (a stand reaching it said "You do not see any harvestable resources nearby."; the runner skips it for `--regrow-min`), `no_harvest` (1 for good: "Harvesting is not allowed in this area.") |
| `mining_spots` | `id` | v7. Mining spots for `mining_opt.py`, as `lumber_spots`: status overrides of the seeds in `harness/data/mining_spots.json` (`ctl mining spot set`) and runner rows (`disabled` when the forge doesn't smelt; `faction_zone` from a waypost) |
| `meta` | `key` | `schema_version`; `captcha_mode` (`human`/`auto`, missing = `human`; who answers the harvest captcha, set from the viz header, read by the runner at every captcha); overseer bus (docs/OVERSEER.md): `tasks` (running task entries, each with its `char_serial`), `task_stop:<task_id>`, `task_finish:<task_id>`, and per character (`<key>:0x%08X`, or the bare key when no character was given): `overseer_juncture_cursor`, `overseer_chat_cursor`, `overseer_heartbeat` (epoch s), `heal_potion_t`, `room_entered_via`; shared: `gate_break_due_notified`; Telegram bridge (docs/OVERSEER.md §8): `telegram_chat_cursor`, `telegram_juncture_cursor`, `telegram_update_offset`; `lumber_landing_routes` (since 2026-10-04: `lumber_opt` route checks, JSON {"facet:lx,ly>cx,cy,r": walk tiles from landing lx,ly into the area, or null = no route}; regenerable, written by `ctl lumber plan`, docs/LUMBER_LOOP.md §6 "Home and the way out") |

**Characters (v6, 2026-10-08).** `episodes`, `job_events`, `junctures` and `chat` have a
`char_serial` column: the player serial of the character the row belongs to, NULL when it isn't
character-scoped (gate `break_due`, stack service junctures, Telegram user messages, `ctl`
without `--char`) or predates v6. `Memory(path, char_serial=S)` tags what it writes with S (a
writer may pass `char_serial=None` explicitly) and its `junctures`/`chat` reads see S's rows plus
the NULL ones (`Memory.scope_sql`); a Memory without a character sees everything.
`job_events` filters only when given a `char_serial` (`ctl`'s daily spend), so the Jobs page and
planning stay aggregate. World facts (`walk_moves`, `harvest_*`, `teleporters`, `guard_points`,
`knowledge`) are shared by all characters. Migration: `memory.connect` adds missing columns
(`ALTER TABLE ADD COLUMN`, under `BEGIN IMMEDIATE`), the store's first in-place migration.

**Pre-v6 chat and junctures** were all NULL, so every character's Seer panel showed the whole
history (user report 2026-10-09). `backfill-identity` now also runs `memory.attribute_rows`: a
NULL row older than the first live session whose proxy emitted `login_confirm` (the v6 proxy's
first session) gets the character of the newest identified session that started at or before
it; it stays NULL before any session or while a session of another character was still open.
Run on the live store 2026-10-09: 3543 chat and 626 juncture rows tagged (TestWorth 994,
Hackworth 1144, Shackleworth 238, Outland Dan 1167 chat rows). The rule put 10 Seer memory
lookups of 2026-10-07 19:58 (about Outland Dan, while Logan Wolf was the one logged in) on
Logan Wolf; they were retagged to Outland Dan by hand. Since v6 a NULL row is deliberate
(every character), so the backfill leaves newer rows alone. `ctl wait --char X` starts a
character's first cursor at the shared cursor the pre-character overseer left, so it doesn't
replay old messages.

**Indexes for time-range reads** (the viz Jobs page's date range, docs/VISUALIZER.md §2.4): `episodes(loop, t_start)`
(`episodes_loop_t`, added 2026-10-05), `job_events(job, t)` (`job_events_job_t`, since v2) and `harvest_attempts(t)`
(`harvest_attempts_t`, added 2026-10-05; it also serves `lumber_opt.logs_per_success`'s newest-300 scan). Both new
ones came without a schema bump: `CREATE INDEX IF NOT EXISTS` in `memory.SCHEMA` builds them the first time any
process opens the store. `Memory.episodes(loop, since, until)` and `Memory.job_events(job, since, until)` take the
range as [since, until); `EXPLAIN QUERY PLAN` on the 2026-10-05 store shows all three range reads as index SEARCHes.

## Who writes what

- **Proxy** (`--memory-db harness/data/harness.db`; off when empty, which is what tests use):
  - `SessionTap.sink` hands every event envelope to `MemoryWriter`, a background thread that
    queues them and writes each batch (0.25 s or 500 items) in one burst: the INSERTs and the
    commit, so it holds the store's write lock only that long and the runners' commits don't wait
    (docs/NOTES.md "The store's write lock"). The relay never waits on disk.
  - Walk evidence is derived from the proxy's own `step` (confirmed move, with z) and `blocked`
    (deny, with z) events. The facet comes from the world model (S2C 0xBF sub 8). Both the
    human's and the agent's walks teach it.
- **Runners** (`Memory`):
  - `loop_lumber.py` writes harvest outcomes and one episode per trip, aborted trips included.
    `lumber_opt.py` (`ctl lumber plan`) reads them with the `pk_seen`, `death`, `recall`,
    `guard_flight` and `theft` job events, `theft_suspected` junctures, the proxy's `death` events
    and `harvest_attempts` (regrowth) to choose the next spot, trip size and hatchet.
  - `loop_hunt.py` writes one episode per visit (loop `hunt`: kills, gold, xp, hits lost, casts, heals,
    why it ended) and job events `kill`, `loot` (gold, xp = the corpse's gold; docs/HUNT_LOOP.md),
    `leave`, `death`, `speech_hold`/`speech_clear`. The viz Jobs page's Hunting dashboard reads them.
  - `loop_mining.py` writes one episode per leg (loop `mining`: `ore`, `attempts`, `successes`, `doubles`, `smelts`,
    `ore_smelted`, `ingots_made`, `dry`, `time_up`, `pickaxe`, `carried_end` {ore, ingots}, the lumber row's travel
    and threat fields), `mine_attempts` and `mine_blocks` rows, and job events `stand`, `smelt`, `hop` and the
    lumber runner's threat and travel events under job `mining`. `mining_opt.py` (`ctl mining plan`) reads the episodes.
  - Runners never write walk moves; the proxy already has them.
- **Telegram bridge** (`harness/telegram_bridge.py`): `user` chat rows for messages from the
  phone, and its own `telegram_*` cursors in `meta`. It reads `chat` and `junctures`.
- **Ingest:** `python harness/memory.py ingest [--logdir logs] [TAG ...]` replays captures that
  aren't in the store yet through the proxy's own SessionTap (viz_feed.ReplayDriver) and
  derives the same rows. Captures from before the proxy emitted `step` events (before
  2026-09-29 16:14) get their confirmed moves from the raw packet pair instead
  (`nav.reconstruct_session`: no denies, z unknown, the facet the session ended on). All 25
  captures (70.6k events) take 7.7 s. Afterwards facet 0 has 861 tiles, 1294 edges and 33
  blocked moves, a superset of the old capture-built walk memory (849 tiles; its 4 extra tiles
  are the rental room, which the store keeps on facet 3).

## Who reads what

- `Memory.walk_memory(facet)`: a `nav.WalkMemory` projection. Every confirmed move is an edge.
  A move counts as blocked only while its latest deny is newer than its latest confirm, since
  doors and mobiles block only for a while.
  - `Mover` uses it as the 2D fallback planner on facets without map geometry (the rental rooms,
    facet 3).
  - The visualizer's `/api/walkmem` serves it (facet 0, same JSON format as before, cached 2 s).
- `Memory.harvest_available(...)`: tree candidate filter (not_tree, depleted, `nothing_near` or
  unreachable within the regrowth window).
- `Memory.uses_seen(serial)`: the newest "(N uses remaining)" label of an item in `events` (a click by
  the overseer or the human); the lumber trip row's `hatchet_uses_seen`.
- Analysis: `sqlite3 harness/data/harness.db`, e.g.
  `SELECT outcome, COUNT(*) FROM harvest_attempts GROUP BY outcome;`
- `python harness/memory.py stats`: row counts.

## Replaced (clean cutover 2026-09-29)

- `harness/data/walkmem.json` (removed from git) and `nav.py build`. Tests that used it as server
  evidence now build walk memory from the committed capture fixtures (`nav.build_from_logs`).
- `harness/data/harvestmem.json` and `harness/data/episodes/lumber.jsonl`.
- Runner and viz flags: `--memory` (runners) and `--memory-db` (proxy, viz) now point at the
  store.

## Knowledge: the overseer's long-term memory (v4, 2026-09-30)

The other tables record *events*. `knowledge` holds what the agent *concluded*: game knowledge
and its dealings with players and the user, kept across sessions. It is exposed as `ctl know`
(docs/OVERSEER.md §2) and implemented in `harness/knowledge.py`. The practices it follows:

- **Typed entries.**
  - `fact` (semantic)
  - `procedure` (how-to)
  - `episode` (what happened)
  - `preference` (user directives)
  - `insight` (lessons generalised from episodes)
- **Provenance on every entry.**
  - `source_type`: observed / user / doc / wiki / community / inferred (community = Discord
    and forum claims promoted by `harness/discord_kb.py` / `harness/forum_kb.py`; wiki = wiki
    sections and doc = news posts and patch notes synced by `harness/web_kb.py`, since 2026-10-08;
    docs/NOTES.md "Outlands wiki, news and forums").
  - `source_ref`: capture tag, chat#, juncture#, URL or screenshot. Pipeline entries carry their
    key: `discord-kb:<fact>`, `forum-kb:<fact> <post> (<first>..<last> seen)`, `web-kb:<doc
    key>/<heading path>/<part> <url>`; tags `discord`, `forum`, `wiki`, `news` (+ `patch`/`event`).
  - Confidence defaults by source: user 0.95, observed 0.9, doc 0.8, wiki 0.7, community 0.6,
    inferred 0.5.
- **No silent duplicates.** The same normalised content, or ≥ 85% word overlap on the same topic,
  confirms the existing entry: confirmations += 1, and confidence closes half the gap to 1,
  capped by the new evidence's source. Every write returns `related` entries (same topic or
  ≥ 35% overlap), so the writer sees a conflict before it piles up.
- **History, not overwrites.** A content change makes a new version that supersedes the old
  one. Wrong entries are retracted with a reason. Nothing is deleted.
- **Ranked recall** (Generative Agents style), as a score:
  - 1.0 × relevance. Hybrid since 2026-10-03 (user request) whenever the running Python has
    the embedder (`ctl` does): the 60 entries nearest the query by meaning (cosine of
    bge-small vectors of "topic: content", on the GPU via `harness/embedder.py`) and the 60
    best FTS5 BM25 hits (topic weighted 3×, tags and entities 2×), fused by reciprocal rank
    (k = 60) and scaled to the best. So "my character died, how do I come back" finds the
    resurrection procedure without sharing its words. Without the embedder: BM25 alone,
    normalised within the result set.
  - \+ 0.4 × recency (14-day half-life from the last update or access)
  - \+ 0.5 × importance/10
  - \+ 0.3 × confidence
  - \+ 0.6 × nearness (fades to 0 at 40 tiles on the same facet)

  Results count as accesses and carry `similarity` (the cosine) in hybrid mode. Queries are
  reduced to quoted words for FTS, so FTS syntax in them is harmless. Vectors live in
  `knowledge_vec` (id, sha1 of model + text, float32 blob); every search first embeds the
  entries whose text or model changed, so writers (proxy, ctl add) never load the model.
- **Situational brief.** `brief` gives only the playing character's entries: an entry tagged
  `char:<name>` (e.g. `char:hackworth`) applies to that character alone, untagged ones to all;
  with the proxy down (character unknown) everything applies. Lists:
  - `standing`: unlocated preferences/procedures of importance ≥ 7, capped at `--limit` (12), so
    importance alone can't guarantee recall (hence pinning, below). A located one (`--at`) is a
    place procedure and comes up as relevant when there.
  - `relevant`: only what the situation calls up, never filler: entries located within
    NEAR_RADIUS (40 tiles), entries whose `entities` name a mobile in view (the label's name part,
    "Karmina" of "Karmina the alchemist"), and semantic hits on the intent, open junctures and
    task with cosine ≥ BRIEF_MIN_SIM (0.65). Until 2026-10-04 it was the top 12 of one query made
    of every mobile's label: at the DTF guild house "PizzaParty the stablemaster" called up the
    Shelter stablemaster's prices (cosine 0.70), and the near-only search padded the list with
    the most important entries from anywhere.
  - Scoped on 2026-10-04 (user: most of the brief wasn't relevant to Outland Dan): 24 entries
    `char:testworth` (Test Shard, Horseshoe Bay home, rental room), 13 `char:hackworth`, 1
    `char:shackleworth`, #4079 `char:outland_dan`; the NPD procedures/insights got the NPD exit or
    entrance tile and the Horseshoe Bay lumber procedure the bank there.
- **Pinned standing memories (since 2026-10-04, user request).** `ctl know pin ID` tags an entry
  `pinned`; `brief` returns every pinned entry in full in its own `pinned` list, uncapped and
  apart from the other two, and the overseer prompt's first loop step must read and follow them.
  A new version of a pinned entry keeps the tag. First pinned: #4079, how to use the DTF guild
  house rune library.
- **Maintenance.** `review` lists unconfirmed inferences, entries never recalled for 30 days, and
  topics with several active facts.

Not built: automatic summarisation of episodes into insights. The overseer writes insights itself.

## Next

- A state-port op to page old events from the store, so late readers don't depend on the ring.
