"""Harness memory: one durable, indexed SQLite store for everything the harness
experiences and learns while playing (docs/MEMORY.md).

This is runtime data, not engineering knowledge: it is gitignored (AGENTS.md
Rule 0). Default location: harness/data/harness.db (WAL mode, so the proxy
can write while runners and the visualizer read).

Tables
  sessions          one row per proxy session (live) or ingested capture; v6: the
                    account, char_name and char_serial it logged in as (from the
                    login / char_select / login_confirm events; `backfill-identity`
                    fills older rows)
  events            every state-port event envelope, durable (the proxy keeps
                    only a hot ring in memory)
  walk_moves        server-confirmed moves and denies with facet and z, counted,
                    first/last seen (derived from `step` / `blocked` events; both
                    the human's and the agent's walks teach it)
  harvest_nodes     per harvest node: attempts, yield, depletion, reachability,
                    not-a-tree. A node is a tree tile (depletion, reachability;
                    per-tree attempts before Smart Harvest) or, since Smart
                    Harvest (2026-10-04), the tile a lumber runner stood on
                    (its attempts and yield; graphic NULL)
  harvest_attempts  every harvest attempt outcome (regrowth / yield statistics),
                    plus `nothing_near` marks on the trees in reach of a stand
                    where the server said nothing nearby has wood
  episodes          one row per loop trip (phase times, human texture, results)
  junctures         moments that should wake the overseer AI (a task stuck,
                    aborted or finished, a captcha, a threat, a theft
                    suspicion); acked once the overseer has handled them
  chat              the viz chat and the overseer's visible thinking:
                    role user|overseer|system, kind message|thought|action|memory
  meta              key/value: schema_version, overseer_heartbeat, captcha_mode
                    (human|auto, default human; set from the viz header)
  fishing_throws    net throws: the spot, what came up, the spot skill and its parts (harness/fisher.py)
  castaway_landings where a castaway aboard went home, or did not (harness/castaways.py)
  ocean_sectors     what each fishing voyage saw of each 256-tile sector of the ocean (harness/fishing_opt.py)
  job_events        job analytics facts other than trips: death, theft
                    (suspected loss), pk_seen, flee, mob_attack, resurrect, ...
  teleporters       invisible server teleporter tiles learned by walking onto
                    one: source tile -> where it put us (the planner avoids them)
  knowledge         the overseer's long-term memory (harness/knowledge.py): facts,
                    procedures, episodes, user preferences, insights with
                    provenance, confidence, importance, versions; FTS5-indexed
  lumber_spots      v5. Lumber spots the optimizer chooses between (lumber_opt.py):
                    rows the overseer added or `discover` proposed, and status
                    overrides of the seed spots in harness/data/lumber_spots.json
  prices            v5. Observed market prices (gp) by item key, append-only, so the
                    history stays: the newest per item drives planning (hatchet
                    economics, supplies); jobs.py values each trip's logs at the
                    board:<wood> price as of the trip
  mine_attempts     v7. Every dig outcome of the mining runner (loop_mining.py) on its
                    stand tile: success/fail (amount = ore), nothing_near, no_harvest
  mine_blocks       v7. Ore by 8x8 map block (the server's ore bank): depleted_at
                    when a stand reaching it said nothing nearby (regrowth window),
                    no_harvest for good once the server said harvesting isn't allowed
  mining_spots      v7. Mining spots the planner chooses between (mining_opt.py):
                    status overrides of the seeds in harness/data/mining_spots.json
                    and rows the runner wrote (a forge that doesn't smelt: disabled)

Characters (v6)
  episodes, job_events, junctures and chat carry char_serial (the player serial;
  NULL = not character-scoped, or written before v6). A Memory built with a
  char_serial tags what it writes and, for junctures/chat, reads only that
  character's rows plus the NULL ones (scope_sql). World facts (walk_moves,
  harvest_*, teleporters, guard_points, lawless_points, knowledge) are shared by every character.

Writers
  - the proxy: MemoryWriter, a background thread fed from SessionTap events, each
    batch written and committed in one burst; it never blocks the relay
  - runners: Memory directly (harvest nodes/attempts, episodes)
  - `python harness/memory.py ingest [--logdir logs]`: replays captures not yet
    in the store through the proxy's own SessionTap (viz_feed.ReplayDriver)
  - `python harness/memory.py backfill-identity [--logdir logs]`: fills the v6
    identity columns of older sessions from their events, raw capture or episodes,
    then tags pre-v6 chat/juncture rows with the character online then (attribute_rows)

Readers
  - Memory.walk_memory(facet): nav.WalkMemory projection for the 2D fallback
    planner and the visualizer's walk layer
  - plain SQL for analysis (sqlite3 harness/data/harness.db)
"""
import argparse
import bisect
import glob
import json
import os
import queue
import re
import sqlite3
import sys
import threading
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dockmasters as dockmasters_mod  # noqa: E402
import nav  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_DB = os.path.join(ROOT, "harness", "data", "harness.db")
SCHEMA_VERSION = 11
UNKNOWN_Z = -32768

SCHEMA = """
CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT);
CREATE TABLE IF NOT EXISTS sessions(
    id INTEGER PRIMARY KEY, tag TEXT UNIQUE NOT NULL, source TEXT NOT NULL,
    started REAL, ended REAL, account TEXT, char_serial INTEGER, char_name TEXT);
CREATE TABLE IF NOT EXISTS events(
    session INTEGER NOT NULL, seq INTEGER NOT NULL, t REAL, origin TEXT, ev TEXT,
    data TEXT NOT NULL, PRIMARY KEY(session, seq)) WITHOUT ROWID;
CREATE INDEX IF NOT EXISTS events_ev_t ON events(ev, t);
CREATE TABLE IF NOT EXISTS walk_moves(
    facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    dir INTEGER NOT NULL, ok INTEGER NOT NULL, n INTEGER NOT NULL,
    first_t REAL, last_t REAL,
    PRIMARY KEY(facet, x, y, z, dir, ok)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS harvest_nodes(
    facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, z INTEGER NOT NULL,
    graphic INTEGER, attempts INTEGER NOT NULL DEFAULT 0, successes INTEGER NOT NULL DEFAULT 0,
    yield INTEGER NOT NULL DEFAULT 0, depleted_at REAL, unreachable_at REAL,
    not_tree INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(facet, x, y, z)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS harvest_attempts(
    t REAL NOT NULL, facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    z INTEGER NOT NULL, outcome TEXT NOT NULL, amount INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS harvest_attempts_node ON harvest_attempts(facet, x, y, t);
CREATE INDEX IF NOT EXISTS harvest_attempts_t ON harvest_attempts(t);
CREATE TABLE IF NOT EXISTS episodes(
    id INTEGER PRIMARY KEY, loop TEXT NOT NULL, t_start REAL, t_end REAL, data TEXT NOT NULL,
    char_serial INTEGER);
CREATE INDEX IF NOT EXISTS episodes_loop_t ON episodes(loop, t_start);
CREATE TABLE IF NOT EXISTS junctures(
    id INTEGER PRIMARY KEY, t REAL NOT NULL, source TEXT NOT NULL, kind TEXT NOT NULL,
    severity TEXT NOT NULL, summary TEXT NOT NULL, data TEXT NOT NULL, acked_t REAL,
    char_serial INTEGER);
CREATE INDEX IF NOT EXISTS junctures_open ON junctures(acked_t, id);
CREATE TABLE IF NOT EXISTS chat(
    id INTEGER PRIMARY KEY, t REAL NOT NULL, role TEXT NOT NULL, kind TEXT NOT NULL,
    text TEXT NOT NULL, data TEXT NOT NULL, char_serial INTEGER);
CREATE TABLE IF NOT EXISTS job_events(
    id INTEGER PRIMARY KEY, t REAL NOT NULL, job TEXT NOT NULL, kind TEXT NOT NULL,
    facet INTEGER, x INTEGER, y INTEGER, data TEXT NOT NULL, char_serial INTEGER);
CREATE INDEX IF NOT EXISTS job_events_job_t ON job_events(job, t);
CREATE TABLE IF NOT EXISTS teleporters(
    facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    to_facet INTEGER, to_x INTEGER NOT NULL, to_y INTEGER NOT NULL, to_z INTEGER,
    n INTEGER NOT NULL, first_t REAL NOT NULL, last_t REAL NOT NULL,
    PRIMARY KEY (facet, x, y));
CREATE TABLE IF NOT EXISTS guard_points(
    facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    n INTEGER NOT NULL, first_t REAL NOT NULL, last_t REAL NOT NULL,
    PRIMARY KEY (facet, x, y));
CREATE TABLE IF NOT EXISTS lawless_points(
    facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    n INTEGER NOT NULL, first_t REAL NOT NULL, last_t REAL NOT NULL,
    PRIMARY KEY (facet, x, y));
CREATE TABLE IF NOT EXISTS knowledge(
    id INTEGER PRIMARY KEY, kind TEXT NOT NULL, topic TEXT NOT NULL, content TEXT NOT NULL,
    tags TEXT NOT NULL DEFAULT '', entities TEXT NOT NULL DEFAULT '[]',
    facet INTEGER, x INTEGER, y INTEGER,
    source_type TEXT NOT NULL, source_ref TEXT,
    confidence REAL NOT NULL, importance INTEGER NOT NULL,
    status TEXT NOT NULL DEFAULT 'active', supersedes INTEGER, superseded_by INTEGER, retract_reason TEXT,
    content_hash TEXT NOT NULL, confirmations INTEGER NOT NULL DEFAULT 0,
    created_t REAL NOT NULL, updated_t REAL NOT NULL, last_access_t REAL, access_count INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS knowledge_status_kind ON knowledge(status, kind);
CREATE INDEX IF NOT EXISTS knowledge_hash ON knowledge(content_hash);
CREATE VIRTUAL TABLE IF NOT EXISTS knowledge_fts USING fts5(
    topic, content, tags, entities, content='knowledge', content_rowid='id', tokenize='porter unicode61');
CREATE TRIGGER IF NOT EXISTS knowledge_ai AFTER INSERT ON knowledge BEGIN
    INSERT INTO knowledge_fts(rowid, topic, content, tags, entities)
    VALUES (new.id, new.topic, new.content, new.tags, new.entities);
END;
CREATE TRIGGER IF NOT EXISTS knowledge_ad AFTER DELETE ON knowledge BEGIN
    INSERT INTO knowledge_fts(knowledge_fts, rowid, topic, content, tags, entities)
    VALUES ('delete', old.id, old.topic, old.content, old.tags, old.entities);
END;
CREATE TRIGGER IF NOT EXISTS knowledge_au AFTER UPDATE OF topic, content, tags, entities ON knowledge BEGIN
    INSERT INTO knowledge_fts(knowledge_fts, rowid, topic, content, tags, entities)
    VALUES ('delete', old.id, old.topic, old.content, old.tags, old.entities);
    INSERT INTO knowledge_fts(rowid, topic, content, tags, entities)
    VALUES (new.id, new.topic, new.content, new.tags, new.entities);
END;
-- semantic recall (knowledge.py): one embedding of "topic: content" per entry; hash = sha1(model + text)
CREATE TABLE IF NOT EXISTS knowledge_vec(
    id INTEGER PRIMARY KEY, hash TEXT NOT NULL, vec BLOB NOT NULL);
CREATE TABLE IF NOT EXISTS dockmasters(
    id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    kind TEXT NOT NULL,
    facet INTEGER NOT NULL DEFAULT 0,
    x INTEGER NOT NULL,
    y INTEGER NOT NULL,
    z INTEGER,
    serial INTEGER,
    source TEXT NOT NULL,
    note TEXT,
    first_t REAL,
    last_used_t REAL,
    hidden INTEGER NOT NULL DEFAULT 0);
CREATE TABLE IF NOT EXISTS lumber_spots(
    id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL, reason TEXT,
    source TEXT NOT NULL, created_t REAL NOT NULL, updated_t REAL NOT NULL);
CREATE TABLE IF NOT EXISTS prices(
    id INTEGER PRIMARY KEY, item TEXT NOT NULL, price_gp REAL NOT NULL, t REAL NOT NULL,
    source TEXT NOT NULL, note TEXT);
CREATE INDEX IF NOT EXISTS prices_item_t ON prices(item, t);
CREATE TABLE IF NOT EXISTS fishing_throws(
    t REAL NOT NULL, char_serial INTEGER NOT NULL, x INTEGER, y INTEGER, n INTEGER NOT NULL,
    outcome TEXT NOT NULL, skill REAL, fortune INTEGER NOT NULL DEFAULT 0, parts TEXT, source TEXT NOT NULL,
    PRIMARY KEY(char_serial, t)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS ocean_sectors(
    source TEXT NOT NULL, t REAL NOT NULL, sx INTEGER NOT NULL, sy INTEGER NOT NULL, swept REAL NOT NULL,
    spots INTEGER NOT NULL DEFAULT 0, npc INTEGER NOT NULL DEFAULT 0, hunted INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(source, sx, sy)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS castaway_landings(
    t REAL NOT NULL, town TEXT NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL, home INTEGER NOT NULL,
    PRIMARY KEY(t, town)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mine_attempts(
    t REAL NOT NULL, facet INTEGER NOT NULL, x INTEGER NOT NULL, y INTEGER NOT NULL,
    z INTEGER NOT NULL, outcome TEXT NOT NULL, amount INTEGER NOT NULL DEFAULT 0);
CREATE INDEX IF NOT EXISTS mine_attempts_t ON mine_attempts(t);
CREATE TABLE IF NOT EXISTS mine_blocks(
    facet INTEGER NOT NULL, bx INTEGER NOT NULL, by INTEGER NOT NULL,
    depleted_at REAL, no_harvest INTEGER NOT NULL DEFAULT 0,
    PRIMARY KEY(facet, bx, by)) WITHOUT ROWID;
CREATE TABLE IF NOT EXISTS mining_spots(
    id TEXT PRIMARY KEY, status TEXT NOT NULL, data TEXT NOT NULL, reason TEXT,
    source TEXT NOT NULL, created_t REAL NOT NULL, updated_t REAL NOT NULL);
"""


# v6: columns added to tables a v5 store already has (CREATE TABLE IF NOT EXISTS
# leaves an existing table alone)
CHAR_COLUMNS = (("sessions", "account", "TEXT"), ("sessions", "char_serial", "INTEGER"),
                ("sessions", "char_name", "TEXT"), ("episodes", "char_serial", "INTEGER"),
                ("job_events", "char_serial", "INTEGER"), ("junctures", "char_serial", "INTEGER"),
                ("chat", "char_serial", "INTEGER"))


def _missing_columns(con) -> list[tuple]:
    have = {}
    for t, _, _ in CHAR_COLUMNS:
        if t not in have:
            have[t] = {r[1] for r in con.execute(f"PRAGMA table_info({t})")}
    return [(t, c, d) for t, c, d in CHAR_COLUMNS if c not in have[t]]


def _add_columns(con):
    """Migrate an older store: add the missing CHAR_COLUMNS, once, under a write lock
    (two processes may connect at the same moment; the re-check inside the
    transaction keeps the second from adding a column twice)."""
    if not _missing_columns(con):
        return
    con.execute("BEGIN IMMEDIATE")
    try:
        for t, c, d in _missing_columns(con):
            con.execute(f"ALTER TABLE {t} ADD COLUMN {c} {d}")
        con.commit()
    except BaseException:
        con.rollback()
        raise


def connect(path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    con = sqlite3.connect(path, timeout=30, check_same_thread=False)
    con.execute("PRAGMA journal_mode=WAL")
    con.execute("PRAGMA synchronous=NORMAL")
    con.executescript(SCHEMA)
    _add_columns(con)
    con.execute("INSERT OR REPLACE INTO meta VALUES('schema_version', ?)", (str(SCHEMA_VERSION),))
    con.commit()
    return con


# ----------------------------------------------------------------------- derive
def walk_rows(env: dict, facet: int | None, t: float):
    """walk_moves rows implied by one event envelope:
    [(facet, x, y, z, dir, ok, t)]. `step` (proxy, server-confirmed) and
    `blocked` (proxy, server deny) both carry the tile moved from."""
    if env.get("origin") != "proxy":
        return []
    d = env["data"]
    f = 0 if facet is None else facet
    if d.get("ev") == "step":
        a, b = tuple(d["from"]), tuple(d["to"])
        try:
            direction = nav.direction(a, b)
        except ValueError:
            return []               # a teleport, not a step
        z = d.get("z")
        return [(f, a[0], a[1], UNKNOWN_Z if z is None else z, direction, 1, t)]
    if d.get("ev") == "blocked":
        a = d["from"]
        z = d.get("z")
        return [(f, a[0], a[1], UNKNOWN_Z if z is None else z, d["dir"], 0, t)]
    return []


def _upsert_walk(cur, rows):
    cur.executemany(
        "INSERT INTO walk_moves VALUES(?,?,?,?,?,?,1,?,?) ON CONFLICT(facet,x,y,z,dir,ok) "
        "DO UPDATE SET n = n + 1, last_t = excluded.last_t",
        [(f, x, y, z, d, ok, t, t) for f, x, y, z, d, ok, t in rows])


# event -> (sessions column, event field): who a session logged in as
IDENTITY_EVENTS = {"login": ("account", "account"), "char_select": ("char_name", "name"),
                   "login_confirm": ("char_serial", "serial")}


def _note_identity(cur, sid, data: dict):
    """Record the session's account / character name / player serial from one event."""
    m = IDENTITY_EVENTS.get(data.get("ev"))
    if m is not None and data.get(m[1]) is not None:
        cur.execute(f"UPDATE sessions SET {m[0]}=? WHERE id=?", (data[m[1]], sid))


# Memory writer default: tag rows with the Memory's own char_serial
INHERIT = object()


# ----------------------------------------------------------------------- memory
class Memory:
    """Runner-side access (single thread). `char_serial` (a player serial, or None)
    tags the per-character rows it writes and scopes its juncture/chat reads; it may
    be set after construction (a runner learns its serial from the state port)."""

    def __init__(self, path: str = DEFAULT_DB, char_serial: int | None = None):
        self.path = path
        self.char_serial = char_serial
        self.con = connect(path)

    def _char(self, v):
        return self.char_serial if v is INHERIT else v

    def scope_sql(self, char_serial=INHERIT) -> tuple[str, tuple]:
        """SQL to AND onto a WHERE over a char_serial table: that character's rows plus
        the unscoped (NULL) ones; nothing when the character is None."""
        s = self._char(char_serial)
        if s is None:
            return "", ()
        return " AND (char_serial = ? OR char_serial IS NULL)", (s,)

    def char_serial_of(self, name: str) -> int | None:
        """The newest serial a session logged in under character `name` (any case)."""
        row = self.con.execute(
            "SELECT char_serial FROM sessions WHERE char_name = ? COLLATE NOCASE "
            "AND char_serial IS NOT NULL ORDER BY id DESC LIMIT 1", (name,)).fetchone()
        return row[0] if row else None

    def char_name_of(self, serial: int) -> str | None:
        """The newest character name a session logged in as with player `serial`."""
        row = self.con.execute(
            "SELECT char_name FROM sessions WHERE char_serial = ? AND char_name IS NOT NULL "
            "ORDER BY id DESC LIMIT 1", (serial,)).fetchone()
        return row[0] if row else None

    def close(self):
        self.con.close()

    # -- walking -----------------------------------------------------------
    def walk_memory(self, facet: int = 0, since: float | None = None) -> nav.WalkMemory:
        """2D projection for nav.plan / the viz walk layer: every confirmed move
        is an edge; a move is blocked when its latest deny is newer than its
        latest confirm (doors and mobiles block only for a while). `since` (unix
        seconds) keeps only moves last seen at or after it; None = all history."""
        mem = nav.WalkMemory()
        ok_last, deny_last = {}, {}
        for x, y, d, ok, last in self.con.execute(
                "SELECT x, y, dir, ok, MAX(last_t) FROM walk_moves WHERE facet = ? AND last_t >= ? "
                "GROUP BY x, y, dir, ok", (facet, since or 0.0)):
            (ok_last if ok else deny_last)[(x, y, d)] = last or 0.0
        for (x, y, d) in ok_last:
            mem.add_step((x, y), nav.step((x, y), d))
        for key, last in deny_last.items():
            if last > ok_last.get(key, -1.0):
                mem.add_blocked(key[:2], key[2])
        return mem

    def walkmem_json(self, facet: int = 0, since: float | None = None) -> bytes:
        """The visualizer's walk layer file format (nav.WalkMemory.to_json)."""
        return self.walk_memory(facet, since).to_json().encode()

    # -- harvesting ----------------------------------------------------------
    def harvest_node(self, facet, x, y, z) -> dict | None:
        row = self.con.execute(
            "SELECT graphic, attempts, successes, yield, depleted_at, unreachable_at, not_tree "
            "FROM harvest_nodes WHERE facet=? AND x=? AND y=? AND z=?", (facet, x, y, z)).fetchone()
        if row is None:
            return None
        keys = ("graphic", "attempts", "successes", "yield", "depleted_at", "unreachable_at", "not_tree")
        return dict(zip(keys, row))

    def harvest_available(self, facet, x, y, z, regrow_s, now) -> bool:
        r = self.harvest_node(facet, x, y, z)
        if r is None:
            return True
        if r["not_tree"]:
            return False
        return all(r[k] is None or now - r[k] >= regrow_s for k in ("depleted_at", "unreachable_at"))

    def harvest_record(self, facet, x, y, z, graphic, outcome, amount=0, t=None):
        """One outcome on a node: success/fail (an attempt; Smart Harvest records it on the
        stand tile), depleted/not_tree (a targeted tree, before Smart Harvest), unreachable,
        nothing_near (a tree within reach of a stand where the server said "You do not
        see any harvestable resources nearby.": out of wood like depleted, for the regrowth
        window) or no_harvest (a tree within reach of a stand where the server said "Harvesting
        is not allowed in this area.": ruled out for good, like not_tree)."""
        t = time.time() if t is None else t
        c = self.con
        c.execute("INSERT OR IGNORE INTO harvest_nodes(facet, x, y, z, graphic) VALUES(?,?,?,?,?)",
                  (facet, x, y, z, graphic))
        if outcome in ("success", "fail"):
            c.execute("UPDATE harvest_nodes SET attempts = attempts + 1, successes = successes + ?, "
                      "yield = yield + ? WHERE facet=? AND x=? AND y=? AND z=?",
                      (1 if outcome == "success" else 0, amount, facet, x, y, z))
        elif outcome in ("depleted", "nothing_near"):
            c.execute("UPDATE harvest_nodes SET depleted_at=? WHERE facet=? AND x=? AND y=? AND z=?",
                      (t, facet, x, y, z))
        elif outcome == "unreachable":
            c.execute("UPDATE harvest_nodes SET unreachable_at=? WHERE facet=? AND x=? AND y=? AND z=?",
                      (t, facet, x, y, z))
        elif outcome in ("not_tree", "no_harvest"):
            c.execute("UPDATE harvest_nodes SET not_tree=1 WHERE facet=? AND x=? AND y=? AND z=?",
                      (facet, x, y, z))
        c.execute("INSERT INTO harvest_attempts VALUES(?,?,?,?,?,?,?)", (t, facet, x, y, z, outcome, amount))
        c.commit()

    # -- mining (loop_mining.py) -------------------------------------------------
    def mine_records(self, rows):
        """Dig outcomes [(t, facet, x, y, z, outcome, amount)] on their stand tiles in one commit: success/fail
        (amount: the ore it gave), nothing_near or no_harvest. The runner keeps a stand's digs and writes them when
        the stand ends: a commit per dig waited on the store's write lock between the server's reply and the next
        dig (live 2026-11-06, py-spy on the runner: ~0.36 s a dig)."""
        if rows:
            self.con.executemany("INSERT INTO mine_attempts VALUES(?,?,?,?,?,?,?)", rows)
            self.con.commit()

    def mine_blocks_mark(self, facet, blocks, outcome, t=None):
        """Mark ore blocks [(bx, by)]: 'depleted' (nothing nearby: depleted_at = t, the regrowth
        window) or 'no_harvest' (harvesting not allowed: ruled out for good)."""
        if outcome not in ("depleted", "no_harvest"):
            raise ValueError(f"mine block outcome must be depleted or no_harvest, not {outcome!r}")
        t = time.time() if t is None else t
        c = self.con
        for bx, by in blocks:
            c.execute("INSERT OR IGNORE INTO mine_blocks(facet, bx, by) VALUES(?,?,?)", (facet, bx, by))
            if outcome == "depleted":
                c.execute("UPDATE mine_blocks SET depleted_at=? WHERE facet=? AND bx=? AND by=?", (t, facet, bx, by))
            else:
                c.execute("UPDATE mine_blocks SET no_harvest=1 WHERE facet=? AND bx=? AND by=?", (facet, bx, by))
        c.commit()

    def mine_blocks_state(self, facet, blocks) -> dict:
        """{(bx, by): {"depleted_at", "no_harvest"}} for those of `blocks` with a row."""
        out = {}
        for bx, by in set(map(tuple, blocks)):
            row = self.con.execute("SELECT depleted_at, no_harvest FROM mine_blocks WHERE facet=? AND bx=? AND by=?",
                                   (facet, bx, by)).fetchone()
            if row is not None:
                out[(bx, by)] = {"depleted_at": row[0], "no_harvest": bool(row[1])}
        return out

    # -- episodes --------------------------------------------------------------
    def episode(self, loop: str, row: dict, char_serial=INHERIT):
        self.con.execute("INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES(?,?,?,?,?)",
                         (loop, row.get("t_start"), row.get("t_end"), json.dumps(row),
                          self._char(char_serial)))
        self.con.commit()

    def episodes(self, loop: str, since: float | None = None, until: float | None = None):
        """Trip rows of `loop` in insert order; `since`/`until` bound t_start to
        [since, until) (a row without t_start matches only when both are None)."""
        sql, args = "SELECT data FROM episodes WHERE loop=?", [loop]
        if since is not None:
            sql, args = sql + " AND t_start >= ?", args + [since]
        if until is not None:
            sql, args = sql + " AND t_start < ?", args + [until]
        return [json.loads(d) for (d,) in self.con.execute(sql + " ORDER BY id", args)]

    # -- overseer bus (docs/OVERSEER.md) -----------------------------------------
    SEVERITIES = ("info", "attention", "urgent")

    def juncture(self, source: str, kind: str, summary: str, severity: str = "attention",
                 data: dict | None = None, t: float | None = None, char_serial=INHERIT) -> int:
        """Post a juncture for the overseer (never blocks the caller for long).
        char_serial=None posts one every character's overseer sees."""
        if severity not in self.SEVERITIES:
            raise ValueError(f"severity must be one of {self.SEVERITIES}")
        cur = self.con.execute(
            "INSERT INTO junctures(t, source, kind, severity, summary, data, char_serial) "
            "VALUES(?,?,?,?,?,?,?)",
            (time.time() if t is None else t, source, kind, severity, summary, json.dumps(data or {}),
             self._char(char_serial)))
        self.con.commit()
        return cur.lastrowid

    def junctures(self, after_id: int = 0, open_only: bool = False, limit: int = 100,
                  newest: bool = False, char_serial=INHERIT) -> list[dict]:
        """Junctures with id > after_id, oldest first; `newest`: the last `limit` of them
        (still oldest first). Scoped to a character like scope_sql."""
        scope, sargs = self.scope_sql(char_serial)
        q = ("SELECT id, t, source, kind, severity, summary, data, acked_t, char_serial "
             "FROM junctures WHERE id > ?"
             + (" AND acked_t IS NULL" if open_only else "") + scope
             + (" ORDER BY id DESC LIMIT ?" if newest else " ORDER BY id LIMIT ?"))
        keys = ("id", "t", "source", "kind", "severity", "summary", "data", "acked_t", "char_serial")
        out = []
        rows = self.con.execute(q, (after_id, *sargs, limit)).fetchall()
        for row in (reversed(rows) if newest else rows):
            d = dict(zip(keys, row))
            d["data"] = json.loads(d["data"])
            out.append(d)
        return out

    def juncture_ack(self, jid: int, t: float | None = None) -> bool:
        cur = self.con.execute("UPDATE junctures SET acked_t=? WHERE id=? AND acked_t IS NULL",
                               (time.time() if t is None else t, jid))
        self.con.commit()
        return cur.rowcount == 1

    CHAT_ROLES = ("user", "overseer", "system")
    CHAT_KINDS = ("message", "thought", "action", "memory")

    def chat_post(self, role: str, text: str, kind: str = "message", data: dict | None = None,
                  t: float | None = None, char_serial=INHERIT) -> int:
        if role not in self.CHAT_ROLES or kind not in self.CHAT_KINDS:
            raise ValueError(f"role in {self.CHAT_ROLES}, kind in {self.CHAT_KINDS}")
        if not text:
            raise ValueError("empty chat text")
        cur = self.con.execute("INSERT INTO chat(t, role, kind, text, data, char_serial) VALUES(?,?,?,?,?,?)",
                               (time.time() if t is None else t, role, kind, text, json.dumps(data or {}),
                                self._char(char_serial)))
        self.con.commit()
        return cur.lastrowid

    def chat(self, after_id: int = 0, limit: int = 200, role: str | None = None,
             char_serial=INHERIT) -> list[dict]:
        """Chat rows with id > after_id, oldest first (optionally one role), scoped to a
        character like scope_sql."""
        q = "SELECT id, t, role, kind, text, data, char_serial FROM chat WHERE id > ?"
        args: list = [after_id]
        if role is not None:
            q += " AND role = ?"
            args.append(role)
        scope, sargs = self.scope_sql(char_serial)
        q += scope + " ORDER BY id LIMIT ?"
        args += [*sargs, limit]
        keys = ("id", "t", "role", "kind", "text", "data", "char_serial")
        out = []
        for row in self.con.execute(q, args):
            d = dict(zip(keys, row))
            d["data"] = json.loads(d["data"])
            out.append(d)
        return out

    # -- settings (meta) --------------------------------------------------------------
    CAPTCHA_MODES = ("human", "auto")

    def captcha_mode(self) -> str:
        """Who answers the harvest captcha: "human" (default; the runner pauses
        and beeps until it's solved in the client) or "auto" (harness/captcha.py
        reads the layout and the runner answers). Toggled from the viz header."""
        row = self.con.execute("SELECT value FROM meta WHERE key = 'captcha_mode'").fetchone()
        return row[0] if row and row[0] in self.CAPTCHA_MODES else "human"

    def set_captcha_mode(self, mode: str):
        if mode not in self.CAPTCHA_MODES:
            raise ValueError(f"captcha mode must be one of {self.CAPTCHA_MODES}")
        self.con.execute("INSERT OR REPLACE INTO meta VALUES('captcha_mode', ?)", (mode,))
        self.con.commit()

    # -- job analytics ------------------------------------------------------------
    def job_event(self, job: str, kind: str, data: dict | None = None, facet=None, x=None, y=None,
                  t: float | None = None, char_serial=INHERIT) -> int:
        cur = self.con.execute(
            "INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) VALUES(?,?,?,?,?,?,?,?)",
            (time.time() if t is None else t, job, kind, facet, x, y, json.dumps(data or {}),
             self._char(char_serial)))
        self.con.commit()
        return cur.lastrowid

    def job_events(self, job: str, since: float = 0.0, until: float | None = None,
                   char_serial: int | None = None, bare_kinds: tuple = (), kinds: tuple = ()) -> list[dict]:
        """Events of `job` with t in [since, until), oldest first. Every character's,
        unless `char_serial` is given (then that character's plus the untagged ones).
        bare_kinds: kinds whose `data` the caller doesn't read; they come with data {}, their
        JSON neither fetched nor parsed (the lumber dashboard's 17k stands).
        kinds: only these kinds (the hunt's return threshold reads 4 of the store's 20: of 86,642 hunt events live
        2026-12-16, 1,849)."""
        keys = ("id", "t", "job", "kind", "facet", "x", "y", "data")
        out = []
        bare = ",".join("?" * len(bare_kinds))
        data_col = f"CASE WHEN kind IN ({bare}) THEN NULL ELSE data END" if bare_kinds else "data"
        sql = f"SELECT id, t, job, kind, facet, x, y, {data_col} FROM job_events WHERE job = ? AND t >= ?"
        args = [*bare_kinds, job, since]
        if until is not None:
            sql, args = sql + " AND t < ?", args + [until]
        if char_serial is not None:
            sql, args = sql + " AND (char_serial = ? OR char_serial IS NULL)", args + [char_serial]
        if kinds:
            sql, args = sql + f" AND kind IN ({','.join('?' * len(kinds))})", args + list(kinds)
        for row in self.con.execute(sql + " ORDER BY t, id", args):
            d = dict(zip(keys, row))
            d["data"] = json.loads(d["data"]) if d["data"] is not None else {}
            out.append(d)
        return out

    USES_LABEL = re.compile(r"\((\d+) uses remaining\)")

    def uses_seen(self, serial: int) -> dict | None:
        """{n, t} of the newest "(N uses remaining)" label the server sent for item
        `serial` (a single click by the overseer or the human; the proxy stores it as a
        speech_heard event), or None when it was never clicked."""
        for t, data in self.con.execute(
                "SELECT t, data FROM events WHERE ev = 'speech_heard' AND data LIKE ? ORDER BY t DESC LIMIT 1",
                (f'%"serial": {int(serial)},%uses remaining%',)):
            m = self.USES_LABEL.search(json.loads(data).get("text") or "")
            if m:
                return {"n": int(m[1]), "t": round(t, 1)}
        return None

    # -- teleporters ----------------------------------------------------------------
    def teleporter_record(self, facet, x, y, to_facet, to_x, to_y, to_z, t: float | None = None):
        """Walking onto (facet, x, y) put us at (to_facet, to_x, to_y, to_z)."""
        t = time.time() if t is None else t
        self.con.execute(
            "INSERT INTO teleporters(facet, x, y, to_facet, to_x, to_y, to_z, n, first_t, last_t) "
            "VALUES(?,?,?,?,?,?,?,1,?,?) ON CONFLICT(facet, x, y) DO UPDATE SET "
            "to_facet=excluded.to_facet, to_x=excluded.to_x, to_y=excluded.to_y, to_z=excluded.to_z, "
            "n=n+1, last_t=excluded.last_t",
            (0 if facet is None else facet, x, y, to_facet, to_x, to_y, to_z, t, t))
        self.con.commit()

    def teleporters(self, facet) -> dict:
        """{(x, y): (to_facet, to_x, to_y, to_z)} known teleporter tiles on facet."""
        return {(x, y): (tf, tx, ty, tz) for x, y, tf, tx, ty, tz in self.con.execute(
            "SELECT x, y, to_facet, to_x, to_y, to_z FROM teleporters WHERE facet = ?",
            (0 if facet is None else facet,))}

    # -- guard zones ----------------------------------------------------------------
    def guard_point_record(self, facet, x, y, t: float | None = None):
        """(facet, x, y) is a tile just inside a town-guard zone (guards.py)."""
        t = time.time() if t is None else t
        self.con.execute(
            "INSERT INTO guard_points(facet, x, y, n, first_t, last_t) VALUES(?,?,?,1,?,?) "
            "ON CONFLICT(facet, x, y) DO UPDATE SET n=n+1, last_t=excluded.last_t",
            (0 if facet is None else facet, x, y, t, t))
        self.con.commit()

    def guard_points(self, facet) -> set:
        """{(x, y)} known tiles inside town-guard zones on facet."""
        return {(x, y) for x, y in self.con.execute(
            "SELECT x, y FROM guard_points WHERE facet = ?", (0 if facet is None else facet,))}

    # -- lawless regions ------------------------------------------------------------
    def lawless_point_record(self, facet, x, y, t: float | None = None):
        """(facet, x, y) is a tile inside a lawless region (guards.lawless_crossings; recall is blocked there)."""
        t = time.time() if t is None else t
        self.con.execute(
            "INSERT INTO lawless_points(facet, x, y, n, first_t, last_t) VALUES(?,?,?,1,?,?) "
            "ON CONFLICT(facet, x, y) DO UPDATE SET n=n+1, last_t=excluded.last_t",
            (0 if facet is None else facet, x, y, t, t))
        self.con.commit()

    def lawless_points(self, facet) -> set:
        """{(x, y)} known tiles inside lawless regions on facet."""
        return {(x, y) for x, y in self.con.execute(
            "SELECT x, y FROM lawless_points WHERE facet = ?", (0 if facet is None else facet,))}

    # -- lumber and mining spots, prices (lumber_opt.py, mining_opt.py, docs/LUMBER_LOOP.md §6) -------
    SPOT_STATUSES = ("active", "candidate", "disabled")
    SPOT_TABLES = ("lumber_spots", "mining_spots")

    def _spot_table(self, table: str) -> str:
        if table not in self.SPOT_TABLES:
            raise ValueError(f"no spot table {table!r}")
        return table

    def _spot_rows(self, table: str) -> list[dict]:
        keys = ("id", "status", "data", "reason", "source", "created_t", "updated_t")
        out = []
        for row in self.con.execute("SELECT id, status, data, reason, source, created_t, updated_t "
                                    f"FROM {self._spot_table(table)} ORDER BY id"):
            d = dict(zip(keys, row))
            d["data"] = json.loads(d["data"])
            out.append(d)
        return out

    def _spot_put(self, table: str, spot_id: str, status: str, data: dict, source: str,
                  reason: str | None = None, t: float | None = None):
        if status not in self.SPOT_STATUSES:
            raise ValueError(f"status must be one of {self.SPOT_STATUSES}")
        t = time.time() if t is None else t
        self.con.execute(
            f"INSERT INTO {self._spot_table(table)}(id, status, data, reason, source, created_t, updated_t) "
            "VALUES(?,?,?,?,?,?,?) ON CONFLICT(id) DO UPDATE SET status=excluded.status, "
            "data=excluded.data, reason=excluded.reason, source=excluded.source, updated_t=excluded.updated_t",
            (spot_id, status, json.dumps(data), reason, source, t, t))
        self.con.commit()

    def _spot_delete(self, table: str, spot_id: str):
        self.con.execute(f"DELETE FROM {self._spot_table(table)} WHERE id = ?", (spot_id,))
        self.con.commit()

    def lumber_spot_rows(self) -> list[dict]:
        """Every lumber_spots row: {id, status, data, reason, source, created_t, updated_t}."""
        return self._spot_rows("lumber_spots")

    def lumber_spot_put(self, spot_id: str, status: str, data: dict, source: str,
                        reason: str | None = None, t: float | None = None):
        """Insert or replace a spot row (data {} = a status override of a seed spot);
        created_t survives replacement."""
        self._spot_put("lumber_spots", spot_id, status, data, source, reason, t)

    def lumber_spot_delete(self, spot_id: str):
        """Remove a spot row (`ctl lumber discover` replacing its own earlier candidates)."""
        self._spot_delete("lumber_spots", spot_id)

    def mining_spot_rows(self) -> list[dict]:
        """Every mining_spots row: {id, status, data, reason, source, created_t, updated_t}."""
        return self._spot_rows("mining_spots")

    def mining_spot_put(self, spot_id: str, status: str, data: dict, source: str,
                        reason: str | None = None, t: float | None = None):
        """Insert or replace a mining spot row (data {} = a status override of a seed spot);
        created_t survives replacement."""
        self._spot_put("mining_spots", spot_id, status, data, source, reason, t)

    def mining_spot_delete(self, spot_id: str):
        """Remove a mining spot row."""
        self._spot_delete("mining_spots", spot_id)

    def price_record(self, item: str, price_gp: float, source: str, note: str | None = None,
                     t: float | None = None) -> int:
        cur = self.con.execute("INSERT INTO prices(item, price_gp, t, source, note) VALUES(?,?,?,?,?)",
                               (item, float(price_gp), time.time() if t is None else t, source, note))
        self.con.commit()
        return cur.lastrowid

    def prices(self) -> dict:
        """{item: {price_gp, t, source, note}}, the newest observation per item."""
        out = {}
        for item, gp, t, source, note in self.con.execute(
                "SELECT item, price_gp, t, source, note FROM prices ORDER BY t, id"):
            out[item] = {"price_gp": gp, "t": t, "source": source, "note": note}
        return out

    def price_history(self, prefix: str | None = None) -> list[dict]:
        """Every observation, oldest first: [{item, price_gp, t, source, note}];
        `prefix` keeps the items that start with it (e.g. "board:")."""
        sql, args = "SELECT item, price_gp, t, source, note FROM prices", ()
        if prefix:
            sql, args = sql + " WHERE substr(item, 1, ?) = ?", (len(prefix), prefix)
        return [{"item": item, "price_gp": gp, "t": t, "source": source, "note": note}
                for item, gp, t, source, note in self.con.execute(sql + " ORDER BY t, id", args)]

    def dockmasters(self, include_hidden: bool = False) -> list[dict]:
        """Friendly dockmasters (owned/allied/public): seed merged with harness.db rows."""
        return dockmasters_mod.load_dockmasters(self.con, include_hidden=include_hidden)

    def upsert_dockmaster(self, *, name: str, kind: str, x: int, y: int, facet: int = 0,
                          z: int | None = None, serial=None, dm_id: str | None = None,
                          source: str = "user", note: str | None = None, hidden: bool = False) -> dict:
        if kind not in dockmasters_mod.KINDS:
            raise ValueError(f"kind must be one of {dockmasters_mod.KINDS}")
        did = dm_id or dockmasters_mod.slug_id(name, int(x), int(y), kind)
        now = time.time()
        ser_int = dockmasters_mod._int_serial(serial)
        self.con.execute(
            "INSERT INTO dockmasters(id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden) "
            "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?) "
            "ON CONFLICT(id) DO UPDATE SET name=excluded.name, kind=excluded.kind, facet=excluded.facet, "
            "x=excluded.x, y=excluded.y, z=COALESCE(excluded.z, z), serial=COALESCE(excluded.serial, serial), "
            "source=excluded.source, note=excluded.note, hidden=excluded.hidden",
            (did, name.strip(), kind, int(facet), int(x), int(y), z, ser_int, source, note, now, None, int(bool(hidden))),
        )
        self.con.commit()
        return next(r for r in self.dockmasters(include_hidden=True) if r["id"] == did)

    def hide_dockmaster(self, dm_id: str, hidden: bool = True) -> bool:
        """Hide (or unhide) a seeded or learned dockmaster by id."""
        cur = self.con.execute("UPDATE dockmasters SET hidden=? WHERE id=?", (int(bool(hidden)), dm_id))
        if cur.rowcount == 0:
            seed = next((r for r in dockmasters_mod.load_seed() if r["id"] == dm_id), None)
            if seed is None:
                return False
            self.con.execute(
                "INSERT INTO dockmasters(id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                (seed["id"], seed["name"], seed["kind"], seed["facet"], seed["x"], seed["y"],
                 seed["z"], dockmasters_mod._int_serial(seed.get("serial")), "user", seed.get("note"),
                 time.time(), None, int(bool(hidden))),
            )
        self.con.commit()
        return True


# ----------------------------------------------------------------------- writer
class MemoryWriter:
    """Proxy-side durable event sink. `record(tag, env, facet)` only enqueues;
    a daemon thread inserts events and derived walk moves in batches (every
    BATCH_S or BATCH_N items), each batch written and committed in one burst.
    The relay never waits on disk.

    The burst is for every other writer of the store (runners, ctl, viz): a
    transaction holds the write lock from its first INSERT to its commit. Until
    2026-11-06 each event was inserted as it came, so under a steady stream the
    writer held the lock nearly all the time and a runner's commit waited
    0.1-3 s for it (docs/NOTES.md "The store's write lock")."""

    BATCH_S = 0.25
    BATCH_N = 500

    def __init__(self, path: str):
        self.path = path
        self.q = queue.SimpleQueue()
        self.errors = 0
        self._sessions = {}
        self._thread = threading.Thread(target=self._run, name="memory-writer", daemon=True)
        self._thread.start()

    def open_session(self, tag: str, source: str = "live"):
        self.q.put(("open", tag, source, time.time()))

    def close_session(self, tag: str):
        self.q.put(("close", tag, time.time()))

    def record(self, tag: str, env: dict, facet: int | None):
        self.q.put(("event", tag, env, facet))

    def flush(self, timeout: float = 5.0):
        """Block until everything enqueued so far is committed (tests, shutdown)."""
        done = threading.Event()
        self.q.put(("flush", done))
        done.wait(timeout)

    def _session_id(self, cur, tag, source="live", started=None):
        sid = self._sessions.get(tag)
        if sid is None:
            cur.execute("INSERT OR IGNORE INTO sessions(tag, source, started) VALUES(?,?,?)",
                        (tag, source, started))
            sid = cur.execute("SELECT id FROM sessions WHERE tag=?", (tag,)).fetchone()[0]
            self._sessions[tag] = sid
        return sid

    def _run(self):
        con = connect(self.path)
        cur = con.cursor()
        batch, t0 = [], 0.0
        while True:
            try:
                item = self.q.get(timeout=self.BATCH_S)
            except queue.Empty:
                item = None
            if item is not None:
                if not batch:
                    t0 = time.monotonic()
                batch.append(item)
            if batch and (item is None or len(batch) >= self.BATCH_N or time.monotonic() - t0 >= self.BATCH_S
                          or item[0] in ("flush", "close")):
                self._write(con, cur, batch)
                batch = []

    def _write(self, con, cur, batch):
        """One burst: every queued item, the commit, then the flushes waiting on it."""
        for item in batch:
            try:
                kind = item[0]
                if kind == "open":
                    self._session_id(cur, item[1], item[2], item[3])
                elif kind == "close":
                    cur.execute("UPDATE sessions SET ended=? WHERE tag=?", (item[2], item[1]))
                elif kind == "event":
                    _, tag, env, facet = item
                    sid = self._session_id(cur, tag)
                    cur.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?)",
                                (sid, env["seq"], env.get("t"), env.get("origin"),
                                 env["data"].get("ev"), json.dumps(env["data"])))
                    _note_identity(cur, sid, env["data"])
                    if env["data"].get("ev") == "dockmaster_used":
                        dockmasters_mod.record_used(cur, env["data"], env.get("t"))
                    rows = walk_rows(env, facet, env.get("t") or time.time())
                    if rows:
                        _upsert_walk(cur, rows)
            except sqlite3.Error:
                self.errors += 1
        try:
            con.commit()
        except sqlite3.Error:
            self.errors += 1
        for item in batch:
            if item[0] == "flush":
                item[1].set()


# ----------------------------------------------------------------------- ingest
def ingest(db: str, logdir: str, tags=None, verbose=True) -> dict:
    """Replay captures not yet in the store (by tag) through the proxy's own
    SessionTap and persist their events and walk moves."""
    import viz_feed
    con = connect(db)
    known = {t for (t,) in con.execute("SELECT tag FROM sessions")}
    if tags is None:
        tags = sorted(os.path.basename(p)[len("session_"):-len(".s2c.raw")]
                      for p in glob.glob(os.path.join(logdir, "session_*.s2c.raw")))
    out = {"sessions": 0, "events": 0, "walk_rows": 0, "skipped": 0}
    for tag in tags:
        if tag in known:
            out["skipped"] += 1
            continue
        try:
            drv = viz_feed.ReplayDriver(tag, logdir)
        except (OSError, ValueError) as e:
            if verbose:
                print(f"  {tag}: not replayable ({e})")
            out["skipped"] += 1
            continue
        cur = con.cursor()
        cur.execute("INSERT INTO sessions(tag, source, started) VALUES(?,?,?)", (tag, "ingest", drv.t0))
        sid = cur.lastrowid
        cursor, n_ev, n_walk = 0, 0, 0
        while drv.position < len(drv.items):
            drv._advance(None, 1)
            tap = drv.tap
            facet = tap.world.state.self.map
            for env in tap.events[max(cursor - tap.events_base, 0):]:
                cur.execute("INSERT OR IGNORE INTO events VALUES(?,?,?,?,?,?)",
                            (sid, env["seq"], env.get("t"), env.get("origin"),
                             env["data"].get("ev"), json.dumps(env["data"])))
                _note_identity(cur, sid, env["data"])
                if env["data"].get("ev") == "dockmaster_used":
                    dockmasters_mod.record_used(cur, env["data"], env.get("t"))
                rows = walk_rows(env, facet, env.get("t") or 0.0)
                if rows:
                    _upsert_walk(cur, rows)
                    n_walk += len(rows)
                n_ev += 1
            cursor = tap.events_base + len(tap.events)
        if n_walk == 0:
            n_walk = _ingest_raw_walks(cur, logdir, tag, drv.tap.world.state.self.map, drv.t0)
        cur.execute("UPDATE sessions SET ended=? WHERE id=?", (drv.now, sid))
        con.commit()
        out["sessions"] += 1
        out["events"] += n_ev
        out["walk_rows"] += n_walk
        if verbose:
            print(f"  {tag}: {n_ev} events, {n_walk} walk rows ({drv.order} order)")
    con.close()
    return out


def _ingest_raw_walks(cur, logdir, tag, facet, t) -> int:
    """Captures from before the proxy emitted `step` events: confirmed moves
    recovered from the raw packet pair (nav.reconstruct_session: walk confirms
    matched to C2S walks; no denies, no z). One facet per capture, the one the
    session ended on: no such capture visits a second facet (rooms came later)."""
    try:
        with open(os.path.join(logdir, f"session_{tag}.c2s.raw"), "rb") as f:
            c2s = f.read()
        with open(os.path.join(logdir, f"session_{tag}.s2c.raw"), "rb") as f:
            s2c = f.read()
    except OSError:
        return 0
    if not c2s:
        return 0
    mem = nav.reconstruct_session(c2s, s2c)
    f = 0 if facet is None else facet
    rows = [(f, a[0], a[1], UNKNOWN_Z, nav.direction(a, b), 1, t or 0.0) for a, b in sorted(mem.edges)]
    _upsert_walk(cur, rows)
    return len(rows)


RAW_HEAD = 262144


def _capture_serial(path: str) -> int | None:
    """The player serial from the first S2C 0x1B (login confirm) of a raw capture:
    the first 256 KiB, then the whole file if that fails or holds no 0x1B."""
    import replay
    for limit in (RAW_HEAD, None):
        try:
            with open(path, "rb") as f:
                data = f.read() if limit is None else f.read(limit)
            for p in replay.s2c_packets(data)[2]:
                if p[0] == 0x1B and len(p) >= 5:
                    return int.from_bytes(p[1:5], "big")
        except Exception:   # noqa: BLE001 - a cut head or odd capture: try the whole file, then skip
            pass
        if limit is not None and os.path.getsize(path) <= limit:
            return None
    return None


def backfill_identity(db: str, logdir: str) -> dict:
    """Fill the v6 identity columns (account, char_name, char_serial) of sessions that
    lack one, only where NULL: from the session's events, then the player serial from
    its raw S2C capture, then from the newest episode of the same character name.
    Then attribute the pre-v6 chat and juncture rows to characters (attribute_rows)."""
    con = connect(db)
    out = {"sessions": 0, "from_capture": 0, "from_episodes": 0}
    rows = con.execute("SELECT id, tag, account, char_name, char_serial FROM sessions "
                       "WHERE account IS NULL OR char_name IS NULL OR char_serial IS NULL").fetchall()
    for sid, tag, account, name, serial in rows:
        before = (account, name, serial)
        for ev, (col, field) in IDENTITY_EVENTS.items():
            if {"account": account, "char_name": name, "char_serial": serial}[col] is not None:
                continue
            r = con.execute(f"SELECT json_extract(data, '$.{field}') FROM events WHERE session = ? "
                            f"AND ev = ? AND json_extract(data, '$.{field}') IS NOT NULL "
                            f"ORDER BY seq DESC LIMIT 1", (sid, ev)).fetchone()
            if r is not None:
                if col == "account":
                    account = r[0]
                elif col == "char_name":
                    name = r[0]
                else:
                    serial = int(r[0])
        if serial is None:
            raw = os.path.join(logdir, f"session_{tag}.s2c.raw")
            if os.path.exists(raw):
                serial = _capture_serial(raw)
                if serial is not None:
                    out["from_capture"] += 1
        if serial is None and name is not None:
            r = con.execute("SELECT json_extract(data, '$.character.serial') FROM episodes "
                            "WHERE json_extract(data, '$.character.name') = ? "
                            "AND json_extract(data, '$.character.serial') IS NOT NULL "
                            "ORDER BY id DESC LIMIT 1", (name,)).fetchone()
            if r is not None:
                serial = int(r[0], 16) if isinstance(r[0], str) else int(r[0])
                out["from_episodes"] += 1
        if (account, name, serial) != before:
            con.execute("UPDATE sessions SET account = COALESCE(account, ?), char_name = COALESCE(char_name, ?), "
                        "char_serial = COALESCE(char_serial, ?) WHERE id = ?", (account, name, serial, sid))
            out["sessions"] += 1
    con.commit()
    out.update(attribute_rows(con))
    con.close()
    return out


def attribute_rows(con) -> dict:
    """Tag the chat and juncture rows written before v6 (char_serial NULL, t before the
    first live session whose proxy emitted `login_confirm`, i.e. ran v6) with the
    character of the newest identified session that started at or before the row:
    until 2026-10-09 one client was logged in at a time. A row is left NULL when no
    such session exists, or when a session of another character was still open at t.
    Rows from v6 on are left alone: their NULL means "every character" (memory.py
    "Characters (v6)"). Idempotent. Returns {"chat": n, "junctures": n} tagged."""
    cutoff = con.execute("SELECT MIN(s.started) FROM sessions s WHERE s.source = 'live' AND EXISTS "
                         "(SELECT 1 FROM events e WHERE e.session = s.id AND e.ev = 'login_confirm')"
                         ).fetchone()[0]
    sess = con.execute("SELECT started, ended, char_serial FROM sessions WHERE char_serial IS NOT NULL "
                       "AND started IS NOT NULL ORDER BY started").fetchall()
    starts = [s[0] for s in sess]

    def owner(t):
        i = bisect.bisect_right(starts, t) - 1
        if i < 0:
            return None
        serial = sess[i][2]
        for started, ended, other in sess[:i]:
            if other != serial and ended is not None and ended > t:
                return None            # two characters online at t: can't tell whose
        return serial

    out = {}
    for table in ("chat", "junctures"):
        q = f"SELECT id, t FROM {table} WHERE char_serial IS NULL" + ("" if cutoff is None else " AND t < ?")
        updates = [(s, rid) for rid, t in con.execute(q, () if cutoff is None else (cutoff,))
                   if (s := owner(t)) is not None]
        con.executemany(f"UPDATE {table} SET char_serial = ? WHERE id = ?", updates)
        out[table] = len(updates)
    con.commit()
    return out


def stats(db: str) -> dict:
    con = connect(db)
    out = {t: con.execute(f"SELECT COUNT(*) FROM {t}").fetchone()[0]
           for t in ("sessions", "events", "walk_moves", "harvest_nodes", "harvest_attempts", "episodes",
                     "junctures", "chat", "job_events", "teleporters", "knowledge", "lumber_spots", "prices",
                     "mine_attempts", "mine_blocks", "mining_spots")}
    con.close()
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description="harness memory (SQLite)")
    ap.add_argument("--db", default=DEFAULT_DB)
    sub = ap.add_subparsers(dest="cmd", required=True)
    i = sub.add_parser("ingest", help="replay captures not yet in the store")
    i.add_argument("--logdir", default=os.path.join(ROOT, "logs"))
    i.add_argument("tags", nargs="*")
    sub.add_parser("stats", help="row counts")
    b = sub.add_parser("backfill-identity",
                       help="fill account/character of older sessions; tag pre-v6 chat/junctures")
    b.add_argument("--logdir", default=os.path.join(ROOT, "logs"))
    a = ap.parse_args(argv)
    if a.cmd == "ingest":
        print(ingest(a.db, a.logdir, a.tags or None))
    elif a.cmd == "backfill-identity":
        print(backfill_identity(a.db, a.logdir))
    else:
        print(stats(a.db))
    return 0


if __name__ == "__main__":
    sys.exit(main())
