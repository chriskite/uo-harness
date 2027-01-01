"""Visualizer backend (docs/VISUALIZER.md §2): REST + SSE on localhost.

  python harness/viz_server.py --live [--state-port 25942] [--port 8080]
  python harness/viz_server.py --replay 20260929_163420 [--rate 1] [--paused] [--port 8080]

Routes (`?char=` = a character selector, harness/charsel.py: 0xSERIAL, digits, or a name;
live only, replay ignores it; without one the proxy serves its only session or errors):
  GET  /api/state     latest state-port response (+ `viz` block); `events` = the ring (≤2000);
                      ?char= that character's (a feed per selector, made on first use)
  GET  /api/sessions  live: {"ok": true, "sessions": [{tag, serial: "0x%08X"|null, name}]},
                      the proxy's logged-in characters ({"op": "sessions"}); replay: [];
                      502 when the state port is unreachable
  GET  /api/events    SSE (?char= as /api/state): `event: world_events` (a JSON array of envelopes, id = the last
                      seq) + `event: state` (response without events, ≤4 Hz, only when
                      changed); a slow reader gets the newest state, never a backlog of old
                      ones (viz_feed.Subscriber). Resume with the Last-Event-ID header
                      (seq > id) or ?since=N (seq >= N).
  GET  /api/walkmem   (?since=unix seconds: only moves last seen then or later) walk memory
                      (facet 0) from the harness memory store, in the
                      nav.WalkMemory JSON format (docs/MEMORY.md)
  GET  /api/paperdoll.png  (?char=) the player's paperdoll from the current state (body, skin hue,
                      worn items), drawn from the client's gump art (harness/paperdoll.py);
                      404 JSON when the state has no player or the install data is missing
  GET  /api/art/<graphic>.png  an item's art from the client's art.uoo (decimal or 0x hex
                      graphic), cropped to its opaque pixels (harness/uoart.py); 404 JSON
                      for an unknown/empty graphic or missing install data
  GET  /api/multi/<id>  a house's footprint from the client's multi.mul (decimal or 0x hex
                      multi id = the graphic of a data_type 2 ground item): {"id", "source",
                      "tiles": [[dx, dy, "wall"|"floor"]]}; 404 JSON for an unknown id
  GET  /api/live.jpg?zoom=1-3&w=  one JPEG of the character cropped from the game window,
                      w = served width 320-1600 (default 640; height follows 4:3)
  GET  /api/live.mjpeg?zoom=&fps=&w=  the same as a continuous stream (multipart/x-mixed-replace),
                      harness/liveview.py; passive window capture, only while someone watches;
                      503 JSON when there's no game window (or --no-live)
  GET  /api/skillnames  skill names by id from the client's skills.mul (uomap.skill_names; the
                      viz's fallback when the server sent no name list this session)
  GET  /api/cliloc?n=N[,N...]  {"texts": {N: text}} from the client's Cliloc.enu (uo/cliloc.py,
                      read-only; at most CLILOC_MAX numbers, unknown ones left out): the
                      names of buffs the server sent as a cliloc with an empty title
  GET  /api/health    (?char=) mode, session, order, poll lag, connection, diagnostics
  POST /api/playback  replay only: {"action": "play"|"pause"|"step"|"rate"|"seek", "rate": R, "t": T}
                      (seek: session time T, epoch s, clamped to the capture; runs on a worker and returns
                      at once, `viz.playback.seeking` = T until there; a newer seek supersedes it)
  GET  /api/gate      live only: the proxy's agent gate ({"op": "gate"}), verbatim
  POST /api/gate      live only: {"action": "pause"|"resume"|"kill"} -> {"op": "gate",
                      "action": ...}; the proxy's JSON, 200 if ok else 409. Any other
                      action (rearm included: CLI-only, harness/agent_gate.py) -> 400;
                      replay -> 409; state port unreachable -> 502
  GET  /api/facet     facet picture metadata ({"available": false, "error"} without one)
  GET  /api/facet/<cx>/<cy>.png  256x256-tile chunk of the 1 px/tile facet picture
                      (harness/facet.py; read-only from the install dir)
  GET  /api/jobs?job=lumber|hunt|mining|fishing[&since=T][&until=T][&tz=M]  job analytics from the memory
                      store over [since, until) epoch s (harness/jobs.py: hunt -> compute_hunt, mining ->
                      compute_mining, fishing -> compute_fishing, else the lumber trip shape; tz = minutes
                      east of UTC for the per-day split, default the server's local offset), cached 2 s
  GET  /api/jobs/plan[?job=lumber|mining]  {plan, store}: the job's optimizer plan
                      (jobs.lumber_plan / jobs.mining_plan, all history; default lumber),
                      recomputed once a minute in the background: a request answers with the
                      newest plan at once (only the first one waits); the Jobs page loads it on its own
  GET  /api/fos/reapers  the Field of Souls reaper heatmap (fos_field.reaper_map: field geometry,
                      per-cell time watched / spawns / in-view deaths, spawn points), cached 30 s
  GET  /api/ocean/belief  (?char=) while the character is aboard a ship and a Spyglass search was seen:
                      {"available": true, t, player_radius, other_radius, tracks} (ocean_belief.OceanBelief.to_json),
                      else {"available": false}; aboard, also "fisher": the spot skill's parts (fisher.FisherProfile
                      .to_json). Each request feeds both the character's current state
  GET  /api/fishing/plan  what past voyages found in each 256-tile sector of the ocean (fishing_opt.heat):
                      {size, voyages, sectors: [[sx, sy, worth, swept, npc, hunted], ...]}, cached 30 s
  GET  /api/winterlands  the Winterlands 2026 event score per session (winterlands_stats: the proxy captures
                      and the runner's task logs in --logdir): {event, sessions, timeline, aggregates, sources,
                      scanning}; the last answer at once, refreshed in the background every 15 s (the Events page)
  GET  /api/overseer?after_chat=N&after_juncture=M[&char=0xS]  {chat, junctures, open, open_ids,
                      heartbeat}: rows with id above the cursors (the newest 200 when 0),
                      the open-juncture count and ids, the overseer's last heartbeat; char
                      (a serial only, else 400): that character's rows + unscoped ones and
                      its overseer's heartbeat; without: every character's, newest heartbeat
  POST /api/chat      {"text": T[, "char": "0xS"]} (1..2000 chars after trimming) -> Memory.chat_post(
                      "user", T, char_serial=S) -> {"ok": true, "id": N}; 400 otherwise
  GET  /api/captcha   {"mode": "human"|"auto", "store": bool}: who answers the harvest
                      captcha (Memory.captcha_mode; "human" when unset or no store)
  POST /api/captcha   {"mode": "human"|"auto"} -> Memory.set_captcha_mode -> {"ok": true,
                      "mode": M}; 400 otherwise. Runners read it at every captcha
  GET  /api/nystul    {conversations: [{id, title, t_updated, messages, running}], available,
                      model, thinking}: Nystul the Wizard, the AI assistant (harness/nystul.py)
  GET  /api/nystul/<id>  {conversation, messages}; a running answer's text and lookup steps
                      are partial and grow between polls; 404 unknown, 400 non-integer id
  POST /api/nystul/ask  {"conversation": id|null, "text": T[, "char": C]} -> {"ok": true, "conversation",
                      "message"}; 400 bad text, 404 unknown conversation, 409 busy, 503 no omp
  POST /api/nystul/cancel  {"conversation": id} -> {"ok": true}; 404 when nothing runs
  POST /api/nystul/approve  {"proposal": id} -> the operator approves a memory-store change
                      Nystul proposed: applied (harness/nystul_memory.py) and shown in the
                      Seer's chat as a system memory row -> {"ok": true, "result": {id, action}};
                      404 unknown, 409 not pending, 400 the store refused it, 503 no store
  GET  /api/nystul/models  {models: [{selector, name, thinking: [levels]|null}], levels: [...]}: what
                      `omp models --json` lists (chat kind), cached 10 min; 502 omp failed, 503 no omp
  POST /api/nystul/settings  {"model": M, "thinking": L} (either optional) -> {"ok": true, model,
                      thinking}: used by the questions asked from now on, saved in nystul.db (beats
                      the --nystul-model/--nystul-thinking flags); 400 bad value
  POST /api/nystul/delete  {"conversation": id} -> {"ok": true}: the conversation, its messages and
                      proposals; 404 unknown, 409 still answering
  GET  /api/knowledge/<id>  {entry}: every column of a Codex (memory-store knowledge) entry plus
                      `history`, its older versions; the Nystul page's source drawer. 400 bad id,
                      404 unknown, 503 no store
  GET  /api/discord/message/<id>  {message, channel, reply, before, after}: a captured Discord
                      message (--discord-db, read-only) with the one it replies to and DISCORD_CONTEXT
                      messages either side in its channel; snowflake ids are strings. 400 bad id,
                      404 not captured, 503 no discord.db on this computer
  GET  /api/razor     {dir, writable, writable_error, clients, in_use: {known, reason}, profiles:
                      [{name, version, bindings, characters, in_use_by, locked, lock_reason}]}: the
                      Razor profiles (harness/razor.py; --razor-dir); 404 without a Profiles dir
  GET  /api/razor/profile?name=N  {name, version, locked, lock_reason, bindings: [{name, mod, key,
                      send, label, known}], actions: [{name, label, path, confirmed}]}; never the
                      raw XML (it holds passwords); 404 unknown profile, 400 unreadable XML
  POST /api/razor/profile  {"name", "version", "bindings": [{name, mod, key, send}]} -> rewrites
                      that profile's <hotkeys> block (backup in logs/razor_backups) -> {"ok": true,
                      version, backup}; 400 bad bindings, 404 unknown, 409 locked/stale, 403 not
                      writable (grant_razor_profiles.ps1)
  GET  /api/sim/traces  {dir, traces: [{name, size, mtime, head}]}: the simulator's traces in --sim-dir
                      (sim/trace.py; default logs/sim_traces), newest first, head = each one's first line
  GET  /api/sim/trace/<name>  a trace file's bytes as stored (Content-Encoding: gzip, the browser unpacks
                      it); 400 a name not `*.trace.jsonl.gz`, 404 not in --sim-dir
  GET  /api/sim/map/<cx>/<cy>.png  64x64 tiles of facet 0 at one pixel a tile: floor grey by height, walls
                      brown, else transparent (sim/viewmap.py); 404 outside the map, 503 no map files
  GET  /api/sim/los?from=x,y,z&to=x,y,z;x,y,z...  {"see": [bool]}: line of sight from one point to each of
                      at most SIM_LOS_MAX others (los.Sight.can_see); 400 a bad query
  GET  /api/sim/options  what a simulator run can be started with (sim/simjobs.py): scenarios and their dungeon
                      levels (run.py --level), run.py's option defaults and limits, run.py's other options and the
                      hunt runner's (from their argparse parsers), the runner modules' constants for --set, the
                      scripted fights (sim/fight*.py) with their options, whether the live store is there for --prior
                      (--memory-db), and Logan's team presets and bestiary loadouts
  GET  /api/sim/jobs  {jobs: [{id, kind, label, argv, status, started, ended, exit, traces, out}]}: the runs
                      started here, newest first; `out` the last 200 output lines, `traces` the files written
  POST /api/sim/jobs  {"kind": "run", "options": {..., "level", "sets", "run_args": [argv], "runner_args": [argv]}}
                      or {"kind": "fight", "fight", "seeds", "args", "trace"}
                      -> {"ok": true, job}: run.py / a fight script as a child process, one at a time; 400 a bad
                      option (named), 409 one already running
  POST /api/sim/jobs/cancel  {"id": N} -> {"ok": true}: stops it and its workers; 404 unknown, 409 not running
  GET  /, /assets/*   the built frontend (viz/dist)

Live mode only ever opens the proxy's state port (JSON lines). It never connects
to the control port and never injects or sends anything toward the game server
(ANTICHEAT §8). Its one write toward the proxy is the agent gate: pause/resume/kill
flip the proxy's gate, which only decides whether agent injections on the control
port are rejected. Its writes to the memory store are a user chat row (POST
/api/chat) for the overseer AI to read and the captcha mode (POST /api/captcha).
Nystul runs headless `omp` subprocesses whose only tools are read-only lookups
(harness/nystul_tools.py); it writes its own harness/data/nystul.db, and the memory
store's knowledge only when the operator approves one of its proposals (POST
/api/nystul/approve), with a `system` memory row in the chat. The Razor page rewrites the
<hotkeys> block of Razor profiles the game client hasn't loaded (user-approved exception to
AGENTS.md Constraint 1, Profiles/*.xml only). The Sim routes read simulator trace files and the map, and start
offline simulator runs (the simulator and the runner against it in a child process; nothing reaches the game):
they never touch the feed, so the Sim page works in live and replay mode alike.
Everything else is observation.
"""
import argparse
import gzip
import json
import math
import os
import re
import socket
import sqlite3
import struct
import sys
import threading
import time
import xml.etree.ElementTree as ET
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit, parse_qs

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import viz_feed  # noqa: E402
import charsel  # noqa: E402
import facet as facet_mod  # noqa: E402
import jobs as jobs_mod  # noqa: E402
import memory as memory_mod  # noqa: E402
import alerts as alerts_mod  # noqa: E402
import dockmasters as dockmasters_mod  # noqa: E402
import nystul as nystul_mod  # noqa: E402
import nystul_memory  # noqa: E402
from uo import cliloc  # noqa: E402
import razor  # noqa: E402
import winterlands_stats  # noqa: E402
from sim import trace as sim_trace  # noqa: E402
from sim import simjobs as sim_jobs_mod  # noqa: E402

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SSE_KEEPALIVE_S = 15.0
# Kernel send buffer of an SSE connection: a slow reader's backlog then waits in its
# Subscriber mailbox, where a newer state replaces an older one, not in the socket.
SSE_SNDBUF = 256 * 1024
GATE_ACTIONS = ("pause", "resume", "kill")   # "rearm" is CLI-only by policy (harness/agent_gate.py)
GATE_TIMEOUT_S = 3.0
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "application/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json", ".map": "application/json",
                 ".svg": "image/svg+xml", ".png": "image/png", ".ico": "image/x-icon",
                 ".txt": "text/plain; charset=utf-8"}
MAX_BODY = 64 * 1024
CHAT_MAX_CHARS = 2000
CLILOC_MAX = 200   # numbers per /api/cliloc request
SIM_LOS_MAX = 64    # targets per /api/sim/los request
SIM_TRACE_NAME = re.compile(r"^[\w.-]+\.trace\.jsonl\.gz$")
STOREY_Z = 20       # a house piece this high above the house's tile is on an upper floor
HEARTBEAT_KEY = "overseer_heartbeat"   # ctl.HEARTBEAT_KEY; per character charsel.meta_key(HEARTBEAT_KEY, s)
SERIAL_ONLY = "char must be a serial (0x...)"
DISCORD_DB = os.path.join(ROOT, "harness", "data", "discord.db")   # discord_capture.DEFAULT_DB
DISCORD_CONTEXT = 3   # messages shown either side of a cited Discord message
SNOWFLAKE = re.compile(r"\d{1,20}", re.ASCII)


class WalkMemDB:
    """Walk memory projection from the harness memory store (read-only use),
    rebuilt at most every CACHE_S seconds. `since` (unix seconds) limits it to moves
    last seen then or later (the viz asks for the current local day); the cache
    holds the newest request's `since` only."""

    CACHE_S = 2.0

    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()
        self.at = 0.0
        self.body = None
        self.body_since = None

    def get(self, since: float | None = None) -> bytes | None:
        if not os.path.exists(self.path):
            return None
        with self.lock:
            now = time.monotonic()
            if self.body is None or since != self.body_since or now - self.at >= self.CACHE_S:
                mem = memory_mod.Memory(self.path)
                try:
                    self.body = mem.walkmem_json(0, since)
                finally:
                    mem.close()
                self.body_since = since
                self.at = now
            return self.body


class OverseerDB:
    """Overseer chat + junctures and job analytics from the harness memory store
    (docs/OVERSEER.md, harness/jobs.py). One Memory connection, opened lazily and
    shared by the HTTP threads under a lock: WAL readers see every commit, and the
    schema bookkeeping write happens once, not per poll. GETs never create the
    store; POST /api/chat does. The plans have their own connection and lock, so
    their seconds of Monte Carlo never hold up the chat, junctures or job analytics; the
    map's layers (the lumber grove, the mining ore) have their own too, so they never wait behind the
    all-time analytics."""

    JOBS_CACHE_S = 2.0
    PLAN_CACHE_S = 60          # the plan's draws are seeded by the minute (jobs.lumber_plan)
    FOS_CACHE_S = 30.0         # the reaper map changes only while someone is in the Field of Souls
    REGROW_CACHE_S = 60.0      # the grove layer's regrowth window: a fit over all history, moves slowly
    STANDS_CACHE_S = 600.0     # the ore layer's stands: the map's, less the guard points learned since
    SECTORS_CACHE_S = 30.0
    PAGE = 200

    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()
        self.mem = None
        self.jobs_cache = {}
        self.plan_lock = threading.Lock()   # plan_mem and the computations, one at a time
        self.plan_mem = None
        self.plan_cache = {}       # {job: (minute, body)}: lumber ~1.8 s to compute on the 2026-10-31 store
        self.plan_refresh = set()  # jobs whose stale plan is being recomputed in the background
        self.plan_state = threading.Lock()  # plan_cache and plan_refresh
        self.fos_cache = None      # (monotonic, body) of fos_reapers
        self.grove_lock = threading.Lock()  # grove_mem, regrow_cache, stands_cache and sectors_cache
        self.sectors_cache: tuple[float, dict] | None = None
        self.grove_mem = None
        self.regrow_cache = None   # (monotonic, lumber_opt.store_regrowth)
        self.stands_cache = {}     # {(facet, centre, radius, cells): (monotonic, mining_opt.spot_stands)}

    def _open(self, create: bool):
        if self.mem is None and (create or os.path.exists(self.path)):
            self.mem = memory_mod.Memory(self.path)
        return self.mem

    def close(self):
        with self.lock:
            if self.mem is not None:
                self.mem.close()
                self.mem = None
        with self.plan_lock:
            if self.plan_mem is not None:
                self.plan_mem.close()
                self.plan_mem = None
        with self.grove_lock:
            if self.grove_mem is not None:
                self.grove_mem.close()
                self.grove_mem = None

    def jobs(self, job: str, since: float, until: float | None, utc_offset_s: int) -> bytes:
        key = (job, since, until, utc_offset_s)
        with self.lock:
            now = time.monotonic()
            hit = self.jobs_cache.get(key)
            if hit is not None and now - hit[0] < self.JOBS_CACHE_S:
                return hit[1]
            mem = self._open(False)
            out = jobs_mod.analytics(mem, job, since, until, utc_offset_s=utc_offset_s)
            out["store"] = mem is not None
            body = json.dumps(out).encode()
            if len(self.jobs_cache) > 16:
                self.jobs_cache.clear()
            self.jobs_cache[key] = (now, body)
            return body

    def plan(self, job: str = "lumber") -> bytes:
        """{plan, store}: jobs.lumber_plan (job 'lumber') or jobs.mining_plan (job 'mining') at the
        server's clock, recomputed once per wall-clock minute (its seed) per job; plan null without
        a store. Stale-while-revalidate: a plan from an earlier minute answers at once and starts
        one background recomputation, so only the first request (none cached yet) waits for the
        computation, which takes seconds and grows with the spots and their history; concurrent
        first callers wait for one computation."""
        fn = jobs_mod.mining_plan if job == "mining" else jobs_mod.lumber_plan
        minute = int(time.time() // self.PLAN_CACHE_S)
        with self.plan_state:
            cached = self.plan_cache.get(job)
            if cached is not None:
                if cached[0] != minute and job not in self.plan_refresh:
                    self.plan_refresh.add(job)
                    threading.Thread(target=self._refresh_plan, args=(job, fn), daemon=True,
                                     name=f"plan-{job}").start()
                return cached[1]
        with self.plan_lock:
            with self.plan_state:
                cached = self.plan_cache.get(job)
            return cached[1] if cached is not None else self._compute_plan(job, fn)

    def _compute_plan(self, job: str, fn) -> bytes:
        """The plan now, cached under its minute when there is a store. Caller holds plan_lock."""
        t = time.time()
        if self.plan_mem is None and os.path.exists(self.path):
            self.plan_mem = memory_mod.Memory(self.path)
        mem = self.plan_mem
        body = json.dumps({"plan": fn(mem, t) if mem is not None else None, "store": mem is not None}).encode()
        if mem is not None:
            with self.plan_state:
                self.plan_cache[job] = (int(t // self.PLAN_CACHE_S), body)
        return body

    def _refresh_plan(self, job: str, fn):
        try:
            with self.plan_lock:
                self._compute_plan(job, fn)
        except Exception as e:  # the stale plan keeps answering; the next request tries again
            print(f"viz_server: {job} plan refresh failed: {e!r}", file=sys.stderr)
        finally:
            with self.plan_state:
                self.plan_refresh.discard(job)

    def overseer(self, after_chat: int, after_juncture: int, char_serial: int | None = None) -> dict:
        """Rows with id above the cursors, oldest first; a 0 cursor starts at the
        newest PAGE rows. `open`/`open_ids`: junctures not yet acked (any age).
        `char_serial`: that character's rows plus the unscoped ones (Memory.scope_sql),
        and its heartbeat; None: every character, the newest heartbeat of any."""
        with self.lock:
            mem = self._open(False)
            if mem is None:
                return {"chat": [], "junctures": [], "open": 0, "open_ids": [], "heartbeat": None,
                        "now": time.time(), "store": False}
            c = mem.con
            if after_chat <= 0:
                after_chat = max(0, (c.execute("SELECT MAX(id) FROM chat").fetchone()[0] or 0) - self.PAGE)
            if after_juncture <= 0:
                after_juncture = max(0, (c.execute("SELECT MAX(id) FROM junctures").fetchone()[0] or 0) - self.PAGE)
            scope, params = mem.scope_sql(char_serial)
            open_ids = [i for (i,) in c.execute(
                f"SELECT id FROM junctures WHERE acked_t IS NULL{scope} ORDER BY id", params)]
            if char_serial is None:
                hb = c.execute("SELECT MAX(CAST(value AS REAL)) FROM meta WHERE key = ? OR key LIKE ?",
                               (HEARTBEAT_KEY, HEARTBEAT_KEY + ":%")).fetchone()
            else:
                hb = c.execute("SELECT MAX(CAST(value AS REAL)) FROM meta WHERE key IN (?, ?)",
                               (HEARTBEAT_KEY, charsel.meta_key(HEARTBEAT_KEY, char_serial))).fetchone()
            heartbeat = float(hb[0]) if hb and hb[0] is not None else None
            return {"chat": mem.chat(after_chat, limit=self.PAGE, char_serial=char_serial),
                    "junctures": mem.junctures(after_juncture, limit=self.PAGE, char_serial=char_serial),
                    "open": len(open_ids), "open_ids": open_ids, "heartbeat": heartbeat,
                    "now": time.time(), "store": True}

    def post_chat(self, text: str, char_serial: int | None = None) -> int:
        with self.lock:
            return self._open(True).chat_post("user", text, char_serial=char_serial)

    def captcha_mode(self) -> dict:
        with self.lock:
            mem = self._open(False)
            return {"mode": mem.captcha_mode() if mem else "human", "store": mem is not None}

    def set_captcha_mode(self, mode: str):
        with self.lock:
            self._open(True).set_captcha_mode(mode)

    def knowledge_entry(self, kid: int) -> dict | None:
        """A knowledge entry as Nystul's Approve card shows it (None: no such entry or store)."""
        import knowledge
        with self.lock:
            mem = self._open(False)
            return None if mem is None else nystul_memory.compact(knowledge.Knowledge(mem.con).get(kid))

    def knowledge_full(self, kid: int) -> dict | None:
        """Every column of a knowledge entry plus `history` (its older versions), for the Nystul page's
        source drawer. None: no such entry; LookupError: no store."""
        import knowledge
        with self.lock:
            mem = self._open(False)
            if mem is None:
                raise LookupError(f"no harness memory store at {self.path}")
            return knowledge.Knowledge(mem.con).get(kid, history=True)

    def apply_proposal(self, p: dict) -> dict:
        """Apply a Nystul proposal the operator approved (nystul_memory.apply) and show it in the
        Seer's chat as a `system` memory row: visible in the Seer panel, but it doesn't wake
        `ctl wait` (user rows only) or touch the Seer's heartbeat."""
        import knowledge
        with self.lock:
            mem = self._open(False)
            if mem is None:
                raise LookupError(f"no harness memory store at {self.path}")
            result, text, data = nystul_memory.apply(knowledge.Knowledge(mem.con), p)
            mem.chat_post("system", text[:500], "memory", data={"cmd": "nystul", "op": p["op"], **data})
            return result

    def _map_mem(self):
        """The map layers' connection (grove, ore), opened lazily; None without a store. Under grove_lock."""
        if self.grove_mem is None and os.path.exists(self.path):
            self.grove_mem = memory_mod.Memory(self.path)
        return self.grove_mem

    def grove(self, spot_id: str | None, facet: int, x: int | None, y: int | None) -> dict:
        """lumber_opt.grove_view of spot `spot_id`, else of the spot whose area holds
        (x, y) on `facet`; spot null when neither names one (or no store / no map files).
        Its own connection and lock; the regrowth window cached REGROW_CACHE_S."""
        import lumber_opt
        with self.grove_lock:
            mem = self._map_mem()
            if mem is None:
                return {"spot": None, "store": False}
            spots = lumber_opt.load_spots(mem)
            spot = spots.get(spot_id) if spot_id else (
                lumber_opt.spot_at(spots, facet, x, y) if x is not None and y is not None else None)
            if spot is None or not spot.get("area"):
                return {"spot": None, "store": True}
            now = time.monotonic()
            if self.regrow_cache is None or now - self.regrow_cache[0] >= self.REGROW_CACHE_S:
                self.regrow_cache = (now, lumber_opt.store_regrowth(mem))
            view = lumber_opt.grove_view(mem, spot, time.time(), regrow=self.regrow_cache[1])
            if view is None:
                return {"spot": None, "store": True, "error": f"no map files for facet {spot.get('facet') or 0}"}
            return {**view, "store": True}

    def fishing_plan(self) -> dict:
        """fishing_opt.heat of the store, cached SECTORS_CACHE_S: it changes every few minutes of a voyage at most."""
        import fishing_opt
        with self.grove_lock:
            now = time.monotonic()
            if self.sectors_cache is None or now - self.sectors_cache[0] >= self.SECTORS_CACHE_S:
                mem = self._map_mem()
                self.sectors_cache = (now, fishing_opt.heat(mem.con, time.time()) if mem is not None
                                      else {"size": fishing_opt.SECTOR, "voyages": 0, "sectors": []})
            return self.sectors_cache[1]

    def ore(self, spot_id: str | None, facet: int, x: int | None, y: int | None) -> dict:
        """mining_opt.ore_view of mining spot `spot_id`, else of the one whose area holds (x, y) on `facet`;
        spot null when neither names one (or no store / no map files). The grove's connection and lock;
        a spot's stands cached STANDS_CACHE_S (~0.1 s from the map)."""
        import lumber_opt
        import mining_opt
        with self.grove_lock:
            mem = self._map_mem()
            if mem is None:
                return {"spot": None, "store": False}
            spots = mining_opt.load_spots(mem)
            spot = spots.get(spot_id) if spot_id else (
                lumber_opt.spot_at(spots, facet, x, y) if x is not None and y is not None else None)
            if spot is None or not spot.get("area"):
                return {"spot": None, "store": True}
            sfacet = int(spot.get("facet") or 0)
            key = (sfacet, tuple(spot["area"]["center"]), spot["area"]["radius"],
                   tuple(tuple(c) for c in spot["area"].get("cells") or ()))
            now = time.monotonic()
            hit = self.stands_cache.get(key)
            if hit is None or now - hit[0] >= self.STANDS_CACHE_S:
                hit = self.stands_cache[key] = (now, mining_opt.spot_stands(spot, self.path))
            if hit[1] is None:
                return {"spot": None, "store": True, "error": f"no map files for facet {sfacet}"}
            return {**mining_opt.ore_view(mem, spot, hit[1], time.time()), "store": True}

    def fos_reapers(self) -> bytes:
        """fos_field.reaper_map over the store (the Field of Souls reaper heatmap, docs/VISUALIZER.md §2.17),
        cached FOS_CACHE_S; empty without a store."""
        import fos_field
        with self.lock:
            now = time.monotonic()
            if self.fos_cache is not None and now - self.fos_cache[0] < self.FOS_CACHE_S:
                return self.fos_cache[1]
            mem = self._open(False)
            out = fos_field.reaper_map(mem.con) if mem is not None else {"cells": [], "spawns": [], "runs": 0}
            body = json.dumps({**out, "store": mem is not None}).encode()
            self.fos_cache = (now, body)
            return body

    def dockmasters(self) -> dict:
        """Friendly dockmasters (owned/allied/public) from seed + harness.db."""
        with self.lock:
            mem = self._open(False)
            items = dockmasters_mod.load_dockmasters(mem.con if mem is not None else None)
            return {"dockmasters": items, "store": mem is not None}

    def mutate_dockmaster(self, req: dict) -> dict:
        action = req.get("action") or "upsert"
        with self.lock:
            mem = self._open(True)
            if action == "hide":
                dm_id = str(req.get("id") or "").strip()
                if not dm_id:
                    raise ValueError("id is required")
                ok = mem.hide_dockmaster(dm_id, bool(req.get("hidden", True)))
                if not ok:
                    raise KeyError(f"unknown dockmaster {dm_id!r}")
                return {"ok": True, "id": dm_id, "dockmasters": mem.dockmasters()}
            if action == "upsert":
                name = str(req.get("name") or "").strip()
                kind = str(req.get("kind") or "allied").strip().lower()
                if not name:
                    raise ValueError("name is required")
                if kind not in dockmasters_mod.KINDS:
                    raise ValueError(f"kind must be one of {dockmasters_mod.KINDS}")
                if "x" not in req or "y" not in req:
                    raise ValueError("x and y are required")
                x, y = int(req["x"]), int(req["y"])
                facet = int(req.get("facet", 0))
                z = None if req.get("z") is None else int(req["z"])
                row = mem.upsert_dockmaster(
                    name=name, kind=kind, x=x, y=y, facet=facet, z=z,
                    serial=req.get("serial"), dm_id=req.get("id"), note=req.get("note"),
                )
                return {"ok": True, "dockmaster": row, "dockmasters": mem.dockmasters()}
            raise ValueError(f"unknown action {action!r}")


@dataclass
class Sailor:
    """What OceanView keeps of one character."""
    t: float                        # the state's clock at the last request
    profile: "fisher.FisherProfile"
    belief: "ocean_belief.OceanBelief | None" = None
    searched: bool = False          # the belief has seen a Spyglass search
    next_seq: int = 0               # the first feed event the profile hasn't heard


class OceanView:
    """GET /api/ocean/belief: one ocean_belief.OceanBelief and one fisher.FisherProfile per feed (character), fed the
    feed's current state at each request. Everything runs under one lock; the ocean map is loaded once, on the first
    request from aboard a ship."""
    JUMP_S = 600.0      # a clock this far ahead of the last request: another voyage, a new belief

    def __init__(self, om=None):
        self.lock = threading.Lock()
        self.om = om                # ocean_nav.OceanMap
        self.load_error = None      # a map that failed to load is not tried again
        self.sailors: dict = {}     # feed -> Sailor

    def get(self, feed) -> dict:
        try:
            with self.lock:
                return self._get(feed)
        except Exception as e:      # an observer's extra: the page goes on without it, polling every 2 s
            print(f"[viz] ocean belief: {type(e).__name__}: {e}", file=sys.stderr, flush=True)
            return {"available": False}

    def _get(self, feed) -> dict:
        away = {"available": False}
        with feed.lock:
            raw, ring, cursor = feed.state_json, list(feed.ring), feed.cursor
        if raw is None or self.load_error is not None:
            return away
        state = json.loads(raw)
        world = state.get("world") or {}
        me = (world.get("self") or {}).get("serial")
        if me is None:
            return away
        playback = (state.get("viz") or {}).get("playback")
        now = playback["t"] if playback else time.time()
        try:
            import fisher           # both need numpy: only when somebody sails
            import ocean_belief
        except Exception as e:
            self.load_error = e
            raise
        sailor = self.sailors.get(feed)
        if sailor is None or playback and now < sailor.t:   # a replay went back: nothing it had seen has happened yet
            sailor = self.sailors[feed] = Sailor(now, fisher.FisherProfile())
        if now - sailor.t > self.JUMP_S:
            sailor.belief, sailor.searched = None, False
        sailor.t = now
        self._hear(sailor, world, ring, cursor, now)
        ship = next((k for k, b in (world.get("boats") or {}).items() if me in (b.get("passengers") or ())), None)
        if ship is None:
            return away
        try:
            if self.om is None:
                self.om = ocean_belief.OceanMap.load()
        except Exception as e:
            self.load_error = e
            raise
        if sailor.belief is None:
            sailor.belief = ocean_belief.OceanBelief(self.om)
        sailor.searched |= sailor.belief.update(world, now, int(ship, 16))
        seen = {"available": True, **sailor.belief.to_json(now)} if sailor.searched else away
        return {**seen, "fisher": sailor.profile.to_json(now)}

    @staticmethod
    def _hear(sailor: Sailor, world: dict, ring: list, cursor: int, now: float):
        """Give the profile the state and the feed's events since the last request, each at its own time (the first
        request hears the whole ring)."""
        if cursor < sailor.next_seq:                    # the proxy restarted: its events count from 0 again
            sailor.next_seq = 0
        fresh = [e for e in ring if e["seq"] >= sailor.next_seq]
        sailor.next_seq = cursor
        sailor.profile.observe(world, (), now)          # the nets in the pack, which a net's click line is checked against
        if fresh:
            for e in fresh:
                sailor.profile.hear(e["data"], e["t"])
            sailor.profile.observe(world, (), now)      # what is open now outranks what was heard before


class DiscordDB:
    """Captured Discord messages (harness/discord_capture.py) for the Nystul page's source drawer: one
    read-only connection, opened lazily and shared under a lock. Only the capture computer and a restored
    copy have the file. Snowflake ids go out as strings: they exceed a JS number's 2^53."""

    COLS = ("id", "channel_id", "guild_id", "author_id", "author", "ts", "edited_ts", "content", "embed_text",
            "reply_to", "attachments")
    IDS = ("id", "channel_id", "guild_id", "author_id", "reply_to")

    def __init__(self, path: str):
        self.path = path
        self.lock = threading.Lock()
        self.con = None

    def close(self):
        with self.lock:
            if self.con is not None:
                self.con.close()
                self.con = None

    def _view(self, r) -> dict:
        d = dict(zip(self.COLS, r))
        try:
            att = json.loads(d["attachments"] or "[]")
        except ValueError:
            att = []
        # names only: the stored CDN urls are signed and expire; the Discord link shows the files
        d["attachments"] = [{"filename": a.get("filename"), "content_type": a.get("content_type"), "size": a.get("size")}
                            for a in att if isinstance(a, dict)]
        for k in self.IDS:
            if d[k] is not None:
                d[k] = str(d[k])
        d["link"] = f"https://discord.com/channels/{d['guild_id'] or '@me'}/{d['channel_id']}/{d['id']}"
        return d

    def message(self, mid: int) -> dict | None:
        """{message, channel, reply, before, after}; None when the message isn't captured.
        LookupError when there is no discord.db here."""
        sel = f"SELECT {', '.join(self.COLS)} FROM messages"
        with self.lock:
            if self.con is None:
                if not os.path.exists(self.path):
                    raise LookupError("the Discord capture (discord.db) is not on this computer")
                self.con = sqlite3.connect(Path(os.path.abspath(self.path)).as_uri() + "?mode=ro", uri=True,
                                           timeout=10, check_same_thread=False)
            con = self.con
            r = con.execute(sel + " WHERE id=?", (mid,)).fetchone()
            if r is None:
                return None
            ch_id, reply_to = r[1], r[9]
            ch = con.execute("SELECT name FROM channels WHERE id=?", (ch_id,)).fetchone()
            rr = con.execute(sel + " WHERE id=?", (reply_to,)).fetchone() if reply_to is not None else None
            before = con.execute(sel + " WHERE channel_id=? AND id<? ORDER BY id DESC LIMIT ?",
                                 (ch_id, mid, DISCORD_CONTEXT)).fetchall()
            after = con.execute(sel + " WHERE channel_id=? AND id>? ORDER BY id LIMIT ?",
                                (ch_id, mid, DISCORD_CONTEXT)).fetchall()
        return {"message": self._view(r), "channel": ch[0] if ch else None, "reply": self._view(rr) if rr else None,
                "before": [self._view(x) for x in reversed(before)], "after": [self._view(x) for x in after]}


class Handler(BaseHTTPRequestHandler):
    server_version = "uo-viz/1"
    protocol_version = "HTTP/1.1"

    def _feed(self, url):
        """The feed `?char=` names (VizServer.feed_for); the default feed without one."""
        return self.server.feed_for((parse_qs(url.query).get("char") or [None])[0])

    def _paperdoll(self, url):
        import paperdoll
        try:
            spec = paperdoll.from_state(json.loads(self._feed(url).state_body()))
        except ValueError:
            spec = None
        if spec is None:
            self._json(404, {"error": "no player in the current state"})
            return
        srv = self.server
        try:
            with srv.paperdoll_lock:
                if srv.paperdoll is None:
                    srv.paperdoll = paperdoll.Paperdoll()
                data = srv.paperdoll.png(*spec)
        except (OSError, ValueError) as e:
            self._json(404, {"error": f"paperdoll unavailable: {e}"})
            return
        self._send(200, data, "image/png")

    def _item_art(self, spec: str):
        import uoart
        try:
            graphic = int(spec, 0)
        except ValueError:
            self._json(400, {"error": f"bad graphic {spec!r}"})
            return
        srv = self.server
        try:
            with srv.item_art_lock:
                if srv.item_art is None:
                    srv.item_art = uoart.ItemArt()
                data = srv.item_art.png(graphic)
        except (OSError, ValueError) as e:
            self._json(404, {"error": f"item art unavailable: {e}"})
            return
        if data is None:
            self._json(404, {"error": f"no art for graphic {graphic:#x}"})
            return
        self._send(200, data, "image/png")

    # -- live view (harness/liveview.py): the character, cropped from the game window
    def _live_args(self, q):
        import liveview
        def num(key, default, lo, hi):
            try:
                return max(lo, min(hi, int(q.get(key, [default])[0])))
            except ValueError:
                return default
        return (num("zoom", 2, 1, 3), num("fps", 5, 1, 10),
                num("w", liveview.OUT_WIDTH, liveview.MIN_OUT_WIDTH, liveview.MAX_OUT_WIDTH))

    def _live_source(self):
        srv = self.server
        with srv.live_lock:
            if srv.live is None:
                if srv.live_factory is None:
                    return None, "live view disabled"
                try:
                    srv.live = srv.live_factory()
                except Exception as e:  # noqa: BLE001  (missing windows-capture, non-Windows host)
                    srv.live_factory = None
                    return None, f"live view unavailable: {e}"
            return srv.live, None

    def _live_frame(self, q):
        import liveview
        zoom, _fps, width = self._live_args(q)
        src, err = self._live_source()
        img, info = (None, err) if src is None else src.latest()
        if img is None:
            self._json(503, {"error": info})
            return
        self._send(200, liveview.render_jpeg(img, zoom, width), "image/jpeg")

    def _live_stream(self, q):
        """multipart/x-mixed-replace JPEG stream (an <img> plays it); ends when the
        viewer disconnects or the server stops."""
        import liveview
        zoom, fps, width = self._live_args(q)
        src, err = self._live_source()
        img, info = (None, err) if src is None else src.latest()
        if img is None:
            self._json(503, {"error": info})
            return
        boundary = "uoframe"
        self.send_response(200)
        self.send_header("Content-Type", f"multipart/x-mixed-replace; boundary={boundary}")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        if self.command == "HEAD":
            return
        period = 1.0 / fps
        try:
            while not self.server.stopping:
                t0 = time.monotonic()
                img, _age = src.latest()
                if img is not None:
                    data = liveview.render_jpeg(img, zoom, width)
                    self.wfile.write(f"--{boundary}\r\nContent-Type: image/jpeg\r\n"
                                     f"Content-Length: {len(data)}\r\n\r\n".encode() + data + b"\r\n")
                    self.wfile.flush()
                time.sleep(max(0.0, period - (time.monotonic() - t0)))
        except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError, OSError):
            pass

    def _skillnames(self):
        try:
            import uomap
            names = uomap.skill_names()
        except OSError as e:
            self._json(404, {"error": f"skills.mul unavailable: {e}"})
            return
        self._json(200, {"names": names, "source": "client skills.mul"})

    def _cliloc(self, q):
        try:
            numbers = {int(s) for v in q.get("n", []) for s in v.split(",") if s.strip()}
        except ValueError:
            self._json(400, {"error": "n must be comma-separated cliloc numbers"})
            return
        if len(numbers) > CLILOC_MAX:
            self._json(400, {"error": f"at most {CLILOC_MAX} numbers"})
            return
        try:
            table = cliloc.load()
        except OSError as e:
            self._json(404, {"error": f"Cliloc.enu unavailable: {e}"})
            return
        self._json(200, {"texts": {str(n): table[n] for n in sorted(numbers) if n in table}})

    def _multi(self, spec: str):
        try:
            multi_id = int(spec, 0)
        except ValueError:
            self._json(400, {"error": f"bad multi id {spec!r}"})
            return
        try:
            body = multi_footprint(multi_id)
        except OSError as e:
            self._json(404, {"error": f"multi.mul unavailable: {e}"})
            return
        if body is None:
            self._json(404, {"error": f"no multi {multi_id:#x} in multi.mul"})
            return
        self._json(200, body)

    def _sim_traces(self):
        d = self.server.sim_dir
        out = []
        try:
            names = [n for n in os.listdir(d) if SIM_TRACE_NAME.match(n)]
        except OSError:
            names = []
        for n in names:
            p = os.path.join(d, n)
            try:
                st = os.stat(p)
                with gzip.open(p, "rt", encoding="utf-8") as f:
                    head = json.loads(f.readline() or "null")
            except (OSError, EOFError, ValueError):
                head = None
                try:
                    st = os.stat(p)
                except OSError:
                    continue
            out.append({"name": n, "size": st.st_size, "mtime": st.st_mtime, "head": head})
        out.sort(key=lambda r: -r["mtime"])
        self._json(200, {"dir": d, "traces": out})

    def _sim_trace(self, name: str):
        if not SIM_TRACE_NAME.match(name):
            self._json(400, {"error": f"bad trace name {name!r}"})
            return
        p = os.path.join(self.server.sim_dir, name)
        try:
            with open(p, "rb") as f:
                body = f.read()
        except OSError:
            self._json(404, {"error": f"no trace {name} in {self.server.sim_dir}"})
            return
        self.send_response(200)
        self.send_header("Content-Type", "application/x-ndjson")
        self.send_header("Content-Encoding", "gzip")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _sim_map(self, spec: str):
        from sim import viewmap
        try:
            cx, cy = (int(v) for v in spec.split("/"))
        except ValueError:
            self._json(400, {"error": f"bad chunk {spec!r}"})
            return
        try:
            png = viewmap.chunk_png(cx, cy)
        except RuntimeError as e:
            self._json(503, {"error": str(e)})
            return
        if png is None:
            self._json(404, {"error": f"chunk {cx},{cy} is outside the map"})
        else:
            self._send(200, png, "image/png")

    def _sim_los(self, q):
        from sim import viewmap
        try:
            frm = [int(v) for v in q["from"][0].split(",")]
            tos = [[int(v) for v in s.split(",")] for s in q["to"][0].split(";") if s]
            if len(frm) != 3 or any(len(t) != 3 for t in tos) or len(tos) > SIM_LOS_MAX:
                raise ValueError
        except (KeyError, ValueError):
            self._json(400, {"error": f"from=x,y,z&to=x,y,z;... (at most {SIM_LOS_MAX})"})
            return
        try:
            self._json(200, {"see": viewmap.los_many(frm, tos)})
        except RuntimeError as e:
            self._json(503, {"error": str(e)})

    # -- helpers
    def log_message(self, fmt, *args):  # quiet; errors still go through log_error
        pass

    def _send(self, code: int, body: bytes, ctype: str = "application/json"):
        self.send_response(code)
        self.send_header("Content-Type", ctype)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def _json(self, code: int, obj):
        self._send(code, json.dumps(obj).encode())

    # -- routes
    def do_HEAD(self):
        self.do_GET()

    def do_GET(self):
        url = urlsplit(self.path)
        if url.path == "/api/state":
            self._send(200, self._feed(url).state_body().encode())
        elif url.path == "/api/events":
            self._sse(url)
        elif url.path == "/api/walkmem":
            qs = parse_qs(url.query)
            try:
                since = float(qs["since"][0]) if "since" in qs else None
            except ValueError:
                self._json(400, {"error": "since must be unix seconds"})
                return
            body = self.server.walkmem.get(since)
            if body is None:
                self._json(404, {"error": f"no harness memory store at {self.server.walkmem.path}"})
            else:
                self._send(200, body)
        elif url.path == "/api/paperdoll.png":
            self._paperdoll(url)
        elif url.path.startswith("/api/art/") and url.path.endswith(".png"):
            self._item_art(url.path[len("/api/art/"):-len(".png")])
        elif url.path.startswith("/api/multi/"):
            self._multi(url.path[len("/api/multi/"):])
        elif url.path == "/api/live.jpg":
            self._live_frame(parse_qs(url.query))
        elif url.path == "/api/live.mjpeg":
            self._live_stream(parse_qs(url.query))
        elif url.path == "/api/skillnames":
            self._skillnames()
        elif url.path == "/api/cliloc":
            self._cliloc(parse_qs(url.query))
        elif url.path == "/api/sim/traces":
            self._sim_traces()
        elif url.path.startswith("/api/sim/trace/"):
            self._sim_trace(url.path[len("/api/sim/trace/"):])
        elif url.path.startswith("/api/sim/map/") and url.path.endswith(".png"):
            self._sim_map(url.path[len("/api/sim/map/"):-len(".png")])
        elif url.path == "/api/sim/los":
            self._sim_los(parse_qs(url.query))
        elif url.path == "/api/health":
            self._json(200, self._feed(url).health())
        elif url.path == "/api/gate":
            self._gate(None)
        elif url.path == "/api/sessions":
            self._sessions()
        elif url.path == "/api/facet":
            fp = self.server.facet
            self._json(200, fp.meta() if fp else {"available": False, "error": self.server.facet_error})
        elif url.path.startswith("/api/facet/") and url.path.endswith(".png"):
            self._facet_chunk(url.path[len("/api/facet/"):-len(".png")])
        elif url.path == "/api/jobs":
            self._jobs(parse_qs(url.query))
        elif url.path == "/api/jobs/plan":
            job = parse_qs(url.query).get("job", ["lumber"])[0]
            if job not in ("lumber", "mining"):
                self._json(400, {"error": "job must be lumber or mining"})
            else:
                self._send(200, self.server.overseer.plan(job))
        elif url.path == "/api/lumber/grove":
            self._spot_layer(parse_qs(url.query), self.server.overseer.grove)
        elif url.path == "/api/mining/ore":
            self._spot_layer(parse_qs(url.query), self.server.overseer.ore)
        elif url.path == "/api/fos/reapers":
            self._send(200, self.server.overseer.fos_reapers())
        elif url.path == "/api/dockmasters":
            self._json(200, self.server.overseer.dockmasters())
        elif url.path == "/api/fishing/plan":
            self._json(200, self.server.overseer.fishing_plan())
        elif url.path == "/api/ocean/belief":
            self._json(200, self.server.ocean.get(self._feed(url)))
        elif url.path.startswith("/api/sound/") and url.path.endswith(".wav"):
            name = url.path[len("/api/sound/"):-len(".wav")]
            if name not in alerts_mod._BUILDERS:
                self._json(404, {"error": f"unknown sound {name!r}"})
            else:
                self._send(200, alerts_mod.sound_wav(name), "audio/wav")
        elif url.path == "/api/winterlands":
            self._send(200, self.server.winterlands.get())
        elif url.path == "/api/overseer":
            self._overseer(parse_qs(url.query))
        elif url.path == "/api/sim/options":
            self._json(200, self.server.sim_jobs.options())
        elif url.path == "/api/sim/jobs":
            self._json(200, self.server.sim_jobs.listing())
        elif url.path == "/api/captcha":
            self._json(200, self.server.overseer.captcha_mode())
        elif url.path == "/api/nystul":
            self._json(200, self.server.nystul.list())
        elif url.path == "/api/nystul/models":
            self._nystul_models()
        elif url.path.startswith("/api/nystul/"):
            self._nystul_get(url.path[len("/api/nystul/"):])
        elif url.path.startswith("/api/knowledge/"):
            self._knowledge(url.path[len("/api/knowledge/"):])
        elif url.path.startswith("/api/discord/message/"):
            self._discord_message(url.path[len("/api/discord/message/"):])
        elif url.path == "/api/razor":
            self._razor_summary()
        elif url.path == "/api/razor/profile":
            self._razor_profile(parse_qs(url.query))
        elif url.path.startswith("/api/"):
            self._json(404, {"error": f"unknown route {url.path}"})
        else:
            self._static(url.path)

    def _facet_chunk(self, spec: str):
        fp = self.server.facet
        try:
            cx, cy = (int(v) for v in spec.split("/"))
        except ValueError:
            self._json(400, {"error": f"bad chunk {spec!r}"})
            return
        png = fp.chunk_png(cx, cy) if fp else None
        if png is None:
            self._json(404, {"error": "no facet picture" if fp is None else f"chunk {cx},{cy} out of range"})
            return
        self._send(200, png, "image/png")

    def _jobs(self, qs: dict):
        job = qs.get("job", ["lumber"])[0]
        try:
            since = float(qs.get("since", ["0"])[0])
            until = qs.get("until", [None])[0]
            until = None if until in (None, "") else float(until)
            tz = qs.get("tz", [None])[0]
            utc_offset_s = time.localtime().tm_gmtoff if tz is None else int(tz) * 60
        except ValueError:
            self._json(400, {"error": "since/until must be numbers, tz whole minutes east of UTC"})
            return
        if not (0 < len(job) <= 64) or abs(utc_offset_s) > 24 * 3600:
            self._json(400, {"error": "job must be 1..64 chars, |tz| <= 1440"})
            return
        if not math.isfinite(since) or (until is not None and not (math.isfinite(until) and until > since)):
            self._json(400, {"error": "since/until must be finite, until after since"})
            return
        self._send(200, self.server.overseer.jobs(job, since, until, utc_offset_s))

    def _spot_layer(self, qs: dict, view):
        """A map layer of one spot (OverseerDB.grove, .ore): ?spot=<id>, or ?facet=F&x=X&y=Y for the spot there."""
        spot = qs.get("spot", [None])[0] or None
        try:
            facet = int(qs.get("facet", ["0"])[0])
            x, y = (None if qs.get(k, [""])[0] == "" else int(qs[k][0]) for k in ("x", "y"))
        except ValueError:
            self._json(400, {"error": "facet/x/y must be integers"})
            return
        if spot is None and (x is None or y is None):
            self._json(400, {"error": "give spot=<id> or x and y (and facet)"})
            return
        self._json(200, view(spot, facet, x, y))

    def _char_serial(self, raw) -> tuple[bool, int | None]:
        """(ok, serial) of a `char` the overseer routes take: absent/empty → (True, None),
        a serial selector → (True, it); anything else answers 400 and gives (False, None)."""
        if raw is None or (isinstance(raw, str) and not raw.strip()):
            return True, None
        try:
            p = charsel.parse(raw) if isinstance(raw, str) else None
        except ValueError:
            p = None
        if not isinstance(p, int):
            self._json(400, {"ok": False, "error": SERIAL_ONLY})
            return False, None
        return True, p

    def _overseer(self, qs: dict):
        try:
            after_chat = int(qs.get("after_chat", ["0"])[0])
            after_juncture = int(qs.get("after_juncture", ["0"])[0])
        except ValueError:
            self._json(400, {"error": "after_chat / after_juncture must be integers"})
            return
        ok, char_serial = self._char_serial(qs.get("char", [None])[0])
        if ok:
            self._json(200, self.server.overseer.overseer(after_chat, after_juncture, char_serial))

    def _chat(self, req: dict):
        text = req.get("text")
        if not isinstance(text, str) or not (0 < len(text.strip()) <= CHAT_MAX_CHARS):
            self._json(400, {"ok": False, "error": f"text must be a string of 1..{CHAT_MAX_CHARS} characters"})
            return
        ok, char_serial = self._char_serial(req.get("char"))
        if ok:
            self._json(200, {"ok": True, "id": self.server.overseer.post_chat(text.strip(), char_serial)})

    def _captcha(self, req: dict):
        mode = req.get("mode")
        if mode not in memory_mod.Memory.CAPTCHA_MODES:
            self._json(400, {"ok": False, "error": f"mode must be one of {memory_mod.Memory.CAPTCHA_MODES}"})
            return
        self.server.overseer.set_captcha_mode(mode)
        self._json(200, {"ok": True, "mode": mode})

    def _nystul_models(self):
        try:
            self._json(200, {"models": self.server.nystul.list_models(), "levels": list(nystul_mod.THINKING_LEVELS)})
        except nystul_mod.NystulError as e:
            self._json(e.code, {"error": str(e)})

    def _nystul_settings(self, req: dict):
        model, thinking = req.get("model"), req.get("thinking")
        if any(v is not None and not isinstance(v, str) for v in (model, thinking)):
            self._json(400, {"ok": False, "error": "model and thinking must be strings"})
            return
        try:
            out = self.server.nystul.set_settings(model, thinking)
        except nystul_mod.NystulError as e:
            self._json(e.code, {"ok": False, "error": str(e)})
            return
        self._json(200, {"ok": True, **out})

    def _nystul_delete(self, req: dict):
        conv = req.get("conversation")
        if isinstance(conv, bool) or not isinstance(conv, int):
            self._json(400, {"ok": False, "error": "conversation must be an integer"})
            return
        try:
            self.server.nystul.delete(conv)
        except nystul_mod.NystulError as e:
            self._json(e.code, {"ok": False, "error": str(e)})
            return
        self._json(200, {"ok": True})

    def _knowledge(self, spec: str):
        if not SNOWFLAKE.fullmatch(spec):
            self._json(400, {"error": "knowledge id must be a positive integer"})
            return
        try:
            entry = self.server.overseer.knowledge_full(int(spec))
        except LookupError as e:
            self._json(503, {"error": str(e)})
            return
        if entry is None:
            self._json(404, {"error": f"no Codex entry #{spec}"})
        else:
            self._json(200, {"entry": entry})

    def _discord_message(self, spec: str):
        if not SNOWFLAKE.fullmatch(spec):
            self._json(400, {"error": "message id must be a Discord snowflake (digits)"})
            return
        try:
            out = self.server.discord.message(int(spec))
        except LookupError as e:
            self._json(503, {"error": str(e)})
            return
        if out is None:
            self._json(404, {"error": f"message {spec} is not in the Discord capture"})
        else:
            self._json(200, out)

    def _nystul_get(self, spec: str):
        try:
            conv = int(spec)
        except ValueError:
            self._json(400, {"error": "conversation id must be an integer"})
            return
        out = self.server.nystul.get(conv)
        if out is None:
            self._json(404, {"error": "no such conversation"})
        else:
            self._json(200, out)

    def _nystul_ask(self, req: dict):
        conv, text, char = req.get("conversation"), req.get("text"), req.get("char")
        if conv is not None and (isinstance(conv, bool) or not isinstance(conv, int)):
            self._json(400, {"ok": False, "error": "conversation must be an integer or null"})
            return
        if not isinstance(text, str):
            self._json(400, {"ok": False, "error": "text must be a string"})
            return
        if char is not None and not isinstance(char, str):
            self._json(400, {"ok": False, "error": "char must be a string or null"})
            return
        try:
            out = self.server.nystul.ask(conv, text, (char or "").strip() or None)
        except nystul_mod.NystulError as e:
            self._json(e.code, {"ok": False, "error": str(e)})
            return
        self._json(200, {"ok": True, **out})

    def _nystul_approve(self, req: dict):
        pid = req.get("proposal")
        if isinstance(pid, bool) or not isinstance(pid, int):
            self._json(400, {"ok": False, "error": "proposal must be an integer"})
            return
        try:
            result = self.server.nystul.approve(pid)
        except nystul_mod.NystulError as e:
            self._json(e.code, {"ok": False, "error": str(e)})
            return
        self._json(200, {"ok": True, "result": result})

    def _nystul_cancel(self, req: dict):
        conv = req.get("conversation")
        if isinstance(conv, bool) or not isinstance(conv, int):
            self._json(400, {"ok": False, "error": "conversation must be an integer"})
        elif self.server.nystul.cancel(conv):
            self._json(200, {"ok": True})
        else:
            self._json(404, {"ok": False, "error": "nothing running"})

    def do_POST(self):
        url = urlsplit(self.path)
        if url.path not in ("/api/playback", "/api/gate", "/api/chat", "/api/captcha", "/api/nystul/ask",
                            "/api/nystul/cancel", "/api/nystul/approve", "/api/nystul/settings",
                            "/api/nystul/delete", "/api/razor/profile", "/api/sim/jobs", "/api/sim/jobs/cancel",
                            "/api/dockmasters"):
            self._json(404, {"error": f"unknown route {url.path}"})
            return
        n = int(self.headers.get("Content-Length") or 0)
        if n > MAX_BODY:
            self.close_connection = True
            self._json(413, {"error": f"body over {MAX_BODY} bytes"})
            return
        try:
            req = json.loads(self.rfile.read(n) or b"{}")
        except ValueError:
            self._json(400, {"error": "bad json"})
            return
        if not isinstance(req, dict):
            self._json(400, {"error": "body must be a JSON object"})
            return
        if url.path == "/api/gate":
            self._gate(req.get("action"))
        elif url.path == "/api/chat":
            self._chat(req)
        elif url.path == "/api/captcha":
            self._captcha(req)
        elif url.path == "/api/nystul/ask":
            self._nystul_ask(req)
        elif url.path == "/api/nystul/cancel":
            self._nystul_cancel(req)
        elif url.path == "/api/nystul/approve":
            self._nystul_approve(req)
        elif url.path == "/api/nystul/settings":
            self._nystul_settings(req)
        elif url.path == "/api/nystul/delete":
            self._nystul_delete(req)
        elif url.path == "/api/razor/profile":
            self._razor_save(req)
        elif url.path == "/api/sim/jobs":
            self._sim_start(req)
        elif url.path == "/api/sim/jobs/cancel":
            self._sim_cancel(req)
        elif url.path == "/api/dockmasters":
            try:
                self._json(200, self.server.overseer.mutate_dockmaster(req))
            except KeyError as e:
                self._json(404, {"ok": False, "error": str(e)})
            except (TypeError, ValueError) as e:
                self._json(400, {"ok": False, "error": str(e)})
        else:
            self._playback(req)

    def _playback(self, req: dict):
        feed = self.server.feed
        if not isinstance(feed, viz_feed.ReplayDriver):
            self._json(409, {"error": "playback control is replay-only"})
            return
        action = req.get("action")
        try:
            if action == "play":
                feed.play()
            elif action == "pause":
                feed.pause()
            elif action == "step":
                feed.step()
            elif action == "rate":
                feed.set_rate(float(req.get("rate")))
            elif action == "seek":
                feed.seek_async(req.get("t"))
            else:
                self._json(400, {"error": f"unknown action {action!r}"})
                return
        except (TypeError, ValueError) as e:
            self._json(400, {"error": str(e)})
            return
        self._json(200, {"ok": True, **feed.viz()})

    def _sim_start(self, req: dict):
        try:
            job = self.server.sim_jobs.start(req)
        except sim_jobs_mod.BadRequest as e:
            self._json(400, {"error": str(e)})
            return
        except RuntimeError as e:
            self._json(409, {"error": str(e)})
            return
        self._json(200, {"ok": True, "job": job})

    def _sim_cancel(self, req: dict):
        job_id = req.get("id")
        if not isinstance(job_id, int) or isinstance(job_id, bool):
            self._json(400, {"error": "id must be a job number"})
            return
        done = self.server.sim_jobs.cancel(job_id)
        if done is None:
            self._json(404, {"error": f"no job {job_id}"})
        elif not done:
            self._json(409, {"error": f"job {job_id} isn't running"})
        else:
            self._json(200, {"ok": True})

    def _gate(self, action):
        """GET (action None) or POST /api/gate: one gate op on a short-lived state-port
        connection, so the feed's connection and since cursor are untouched."""
        if self.command == "POST" and action not in GATE_ACTIONS:
            self._json(400, {"ok": False, "error": f"unknown gate action {action!r}"
                             + (" (rearm is CLI-only: python harness/agent_gate.py rearm)"
                                if action == "rearm" else "")})
            return
        feed = self.server.feed
        if not isinstance(feed, viz_feed.StatePortPoller):
            self._json(409, {"ok": False, "error": "no gate in replay"})
            return
        try:
            resp = state_request(feed.host, feed.port,
                                 {"op": "gate"} if action is None else {"op": "gate", "action": action})
        except (OSError, ValueError) as e:
            self._json(502, {"ok": False, "error": f"state port unreachable: {type(e).__name__}: {e}"})
            return
        if action is not None:
            for f in self.server.feeds():
                f.wake()   # push the new gate in the next state frame
        self._json(200 if resp.get("ok") else 409, resp)

    def _sessions(self):
        """GET /api/sessions: the proxy's logged-in characters ({"op": "sessions"}) on a
        short-lived state-port connection; replay has none."""
        feed = self.server.feed
        if not isinstance(feed, viz_feed.StatePortPoller):
            self._json(200, {"ok": True, "sessions": []})
            return
        try:
            resp = state_request(feed.host, feed.port, {"op": "sessions"})
        except (OSError, ValueError) as e:
            self._json(502, {"ok": False, "error": f"proxy state port unreachable: {type(e).__name__}: {e}"})
            return
        if not resp.get("ok"):
            self._json(502, {"ok": False, "error": f"proxy: {resp.get('error')}"})
            return
        self._json(200, {"ok": True, "sessions": resp.get("sessions") or []})

    # -- Razor profile hotkeys (harness/razor.py)

    def _razor_sessions(self) -> list | None:
        """The proxy's logged-in characters, or None when they can't be had (replay, proxy down)."""
        feed = self.server.feed
        if not isinstance(feed, viz_feed.StatePortPoller):
            return None
        try:
            resp = state_request(feed.host, feed.port, {"op": "sessions"})
        except (OSError, ValueError):
            return None
        if not resp.get("ok"):
            return None
        return resp.get("sessions") or []

    def _razor_in_use(self) -> razor.InUse:
        d = self.server.razor_dir
        return razor.in_use(razor.chars(d), self.server.razor_clients(), self._razor_sessions())

    def _razor_summary(self):
        """GET /api/razor: the profiles, their lock state and whether the folder is writable."""
        d = self.server.razor_dir
        if not os.path.isdir(os.path.join(d, "Profiles")):
            self._json(404, {"ok": False, "error": f"Razor data unavailable: no Profiles dir under {d}"})
            return
        char_map = razor.chars(d)
        clients = self.server.razor_clients()
        u = razor.in_use(char_map, clients, self._razor_sessions())
        werr = razor.probe_writable(d)
        profiles = []
        for name in razor.profile_names(d):
            try:
                with open(razor.profile_path(d, name), "rb") as f:
                    data = f.read()
            except (OSError, razor.UnknownProfile):
                continue
            try:
                n = len(razor.parse_bindings(data))
            except ValueError:
                n = 0
            reason = razor.lock_reason(u, name)
            profiles.append({"name": name, "version": razor.version(data), "bindings": n,
                             "characters": [f"0x{s:08X}" for s, p in char_map.items() if p == name],
                             "in_use_by": u.by.get(name, []), "locked": reason is not None,
                             "lock_reason": reason})
        self._json(200, {"ok": True, "dir": d, "writable": werr is None, "writable_error": werr,
                         "clients": clients,
                         "in_use": {"known": u.known, "reason": u.reason}, "profiles": profiles})

    def _razor_profile(self, q: dict):
        """GET /api/razor/profile?name=N: one profile's bindings (labelled) and its action catalog."""
        name = (q.get("name") or [None])[0]
        if not name:
            self._json(400, {"ok": False, "error": "name is required"})
            return
        d = self.server.razor_dir
        try:
            with open(razor.profile_path(d, name), "rb") as f:
                data = f.read()
            bindings = razor.parse_bindings(data)
            root = ET.fromstring(data)
        except razor.UnknownProfile:
            self._json(404, {"ok": False, "error": f"no Razor profile {name!r}"})
            return
        except (ValueError, ET.ParseError) as e:
            self._json(400, {"ok": False, "error": f"profile XML unreadable: {e}"})
            return
        except OSError as e:
            self._json(500, {"ok": False, "error": f"can't read the profile: {e}"})
            return
        actions = razor.catalog(d, root, razor.action_skills(), razor.bound_names(d))
        labels = {a["name"]: a["label"] for a in actions}
        tr = razor.lang(d)
        out = []
        for b in bindings:
            label = labels.get(b.name)
            if label is None and b.name.startswith("L:") and b.name[2:].isdigit():
                n = int(b.name[2:])
                label = tr.get(n)
                if label is None:
                    try:
                        label = cliloc.load().get(n)
                    except OSError:
                        pass
            out.append({**b.to_json(), "label": label or b.name, "known": b.name in labels})
        reason = razor.lock_reason(self._razor_in_use(), name)
        self._json(200, {"ok": True, "name": name, "version": razor.version(data),
                         "locked": reason is not None, "lock_reason": reason,
                         "bindings": out, "actions": actions})

    def _razor_save(self, req: dict):
        """POST /api/razor/profile: rewrite one profile's <hotkeys> block (razor.save)."""
        name, ver = req.get("name"), req.get("version")
        if not isinstance(name, str) or not isinstance(ver, str):
            self._json(400, {"ok": False, "error": "name and version must be strings"})
            return
        try:
            bindings = razor.validate(req.get("bindings"))
        except ValueError as e:
            self._json(400, {"ok": False, "error": str(e)})
            return
        d = self.server.razor_dir
        if name not in razor.profile_names(d):
            self._json(404, {"ok": False, "error": f"no Razor profile {name!r}"})
            return
        reason = razor.lock_reason(self._razor_in_use(), name)
        if reason is not None:
            self._json(409, {"ok": False, "error": reason, "locked": True})
            return
        try:
            res = razor.save(d, name, ver, bindings, self.server.razor_backups)
        except razor.UnknownProfile:
            self._json(404, {"ok": False, "error": f"no Razor profile {name!r}"})
        except razor.Stale:
            self._json(409, {"ok": False, "stale": True,
                             "error": "the profile changed on disk since it was loaded (Razor saved it); reload it"})
        except PermissionError:
            self._json(403, {"ok": False, "error": "Windows won't let the harness write the Razor Profiles "
                                                   "folder: run grant_razor_profiles.ps1 once from an elevated "
                                                   "PowerShell"})
        except ValueError as e:
            self._json(409, {"ok": False, "error": str(e)})
        except OSError as e:
            self._json(500, {"ok": False, "error": f"save failed: {e}"})
        else:
            self._json(200, {"ok": True, **res})

    def _sse(self, url):
        feed = self._feed(url)
        since = None
        last_id = self.headers.get("Last-Event-ID")
        qs = parse_qs(url.query)
        try:
            if last_id not in (None, ""):
                since = int(last_id) + 1
            elif "since" in qs:
                since = int(qs["since"][0])
        except ValueError:
            since = None
        self.send_response(200)
        self.send_header("Content-Type", "text/event-stream")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.close_connection = True
        try:
            self.connection.setsockopt(socket.SOL_SOCKET, socket.SO_SNDBUF, SSE_SNDBUF)
        except OSError:
            pass
        sub = feed.subscribe(since)
        try:
            self.wfile.write(b"retry: 1000\n\n")
            self.wfile.flush()
            while not sub.closed and not self.server.stopping:
                self.wfile.write((sub.take(SSE_KEEPALIVE_S) or ": keepalive\n\n").encode())
                self.wfile.flush()
        except (ConnectionError, OSError):
            pass
        finally:
            feed.unsubscribe(sub)

    def _static(self, path: str):
        dist = os.path.realpath(self.server.dist)
        rel = "index.html" if path in ("", "/") else path.lstrip("/")
        full = os.path.realpath(os.path.join(dist, rel))
        try:
            inside = os.path.commonpath([full, dist]) == dist
        except ValueError:  # different drive
            inside = False
        if not inside or not os.path.isfile(full):
            if not os.path.isdir(dist):
                self._send(404, f"frontend not built: {dist} missing (cd viz && bun run build)\n".encode(),
                           "text/plain; charset=utf-8")
            else:
                self._send(404, b"not found\n", "text/plain; charset=utf-8")
            return
        with open(full, "rb") as f:
            body = f.read()
        self._send(200, body, CONTENT_TYPES.get(os.path.splitext(full)[1].lower(), "application/octet-stream"))


def multi_footprint(multi_id: int, root: str | None = None) -> dict | None:
    """GET /api/multi/<id>: the tiles a house's pieces cover (uomap.multi_components),
    as [dx, dy, kind] offsets from the house's own tile. kind is "wall" when an
    impassable piece stands on the ground storey there (dz < STOREY_Z), else "floor":
    foundation, steps, and upper floors. None for an id multi.mul doesn't have."""
    import uomap
    root = root or uomap.INSTALL
    parts = uomap.multi_components(multi_id, root)
    if not parts:
        return None
    td = uomap.tiledata(root)
    tiles = {}
    for dx, dy, dz, g in parts:
        it = td.item(g)
        wall = it is not None and bool(it.flags & uomap.IMPASSABLE) and dz < STOREY_Z
        tiles[(dx, dy)] = tiles.get((dx, dy), False) or wall
    return {"id": multi_id, "source": "client multi.mul",
            "tiles": [[dx, dy, "wall" if w else "floor"] for (dx, dy), w in sorted(tiles.items())]}


def state_request(host: str, port: int, req: dict) -> dict:
    """One request on a fresh state-port connection (the feed's connection and since
    cursor stay untouched)."""
    with socket.create_connection((host, port), timeout=GATE_TIMEOUT_S) as s:
        s.sendall((json.dumps(req) + "\n").encode())
        with s.makefile("rb") as f:
            line = f.readline()
    if not line:
        raise ConnectionResetError("state port closed the connection")
    resp = json.loads(line)
    if not isinstance(resp, dict):
        raise ValueError("state port reply is not a JSON object")
    return resp


class VizServer(ThreadingHTTPServer):
    daemon_threads = True
    allow_reuse_address = False

    def __init__(self, addr, feed, dist: str, memory_db: str, facet_path: str | None = None,
                 live_factory=None, *, state_port: int = 25942, nystul_db: str = nystul_mod.DEFAULT_DB,
                 nystul_model: str = "sonnet", nystul_thinking: str = "medium",
                 razor_dir: str = razor.ASSISTANT_DIR, razor_backups: str = razor.BACKUP_DIR,
                 razor_clients=razor.client_count, sim_dir: str = sim_trace.DEFAULT_DIR,
                 discord_db: str = DISCORD_DB, logdir: str = os.path.join(ROOT, "logs")):
        super().__init__(addr, Handler)
        self.feed = feed
        self.winterlands = winterlands_stats.Stats(logdir)
        self.ocean = OceanView()
        self.char_feeds: dict = {}       # charsel.parse(char) -> StatePortPoller for ?char=
        self.char_feeds_lock = threading.Lock()
        self.dist = dist
        self.sim_dir = sim_dir
        self.sim_jobs = sim_jobs_mod.SimJobs(sim_dir, os.path.abspath(memory_db))
        self.walkmem = WalkMemDB(memory_db)
        self.paperdoll = None            # paperdoll.Paperdoll, created on first use
        self.paperdoll_lock = threading.Lock()
        self.item_art = None             # uoart.ItemArt, created on first use
        self.item_art_lock = threading.Lock()
        self.live = None                 # liveview.LiveCapture, created on first view
        self.live_lock = threading.Lock()
        self.live_factory = live_factory
        self.overseer = OverseerDB(memory_db)
        self.discord = DiscordDB(discord_db)
        self.facet = None
        self.facet_error = "disabled (--no-facet)" if facet_path is None else None
        if facet_path is not None:
            try:
                self.facet = facet_mod.FacetPicture(facet_path, fill=facet_mod.radar_for(facet_path))
            except (OSError, ValueError, struct.error) as e:
                self.facet_error = f"{facet_path}: {e}"
        self.stopping = False
        self.razor_dir = razor_dir
        self.razor_backups = razor_backups
        self.razor_clients = razor_clients
        # Nystul's tools read the store, this server's read routes and ctl's read-only subset
        host = self.server_address[0]
        host = "127.0.0.1" if host in ("", "0.0.0.0", "::") else host
        self.nystul = nystul_mod.Nystul(
            nystul_db, model=nystul_model, thinking=nystul_thinking,
            env={"NYSTUL_MEMORY_DB": os.path.abspath(memory_db),
                 "NYSTUL_VIZ": f"http://{host}:{self.server_address[1]}",
                 "NYSTUL_STATE_PORT": str(state_port)},
            context=lambda: {k: feed.health().get(k) for k in ("mode", "session")},
            lookup=self.overseer.knowledge_entry, apply=self.overseer.apply_proposal)

    def handle_error(self, request, client_address):
        # A browser or phone dropping a keep-alive connection is routine on a LAN; its traceback
        # (one per dropped socket) buried every real error in the log. Everything else still prints.
        if isinstance(sys.exc_info()[1], ConnectionError):
            return
        super().handle_error(request, client_address)

    def feed_for(self, char: str | None):
        """The feed of character `char` (a charsel selector): `self.feed` without one, in
        replay (which has one character), or for a selector that doesn't parse; else a
        StatePortPoller asking the proxy for that character, created and pumped once on
        first use, kept until the server closes."""
        feed = self.feed
        if not char or not isinstance(feed, viz_feed.StatePortPoller):
            return feed
        try:
            key = charsel.parse(char)
        except ValueError:
            return feed
        with self.char_feeds_lock:
            f = self.char_feeds.get(key)
            if f is None:
                f = viz_feed.StatePortPoller(feed.host, feed.port, char=char.strip())
                f.pump()   # the first answer (state or the proxy's error) is there for this request
                f.run()
                self.char_feeds[key] = f
            return f

    def feeds(self) -> list:
        with self.char_feeds_lock:
            return [self.feed, *self.char_feeds.values()]

    def shutdown(self):
        self.stopping = True
        for f in self.feeds():
            for sub in list(f.subscribers):
                sub.close()
        super().shutdown()

    def server_close(self):
        super().server_close()
        with self.char_feeds_lock:
            for f in self.char_feeds.values():
                f.stop()
        self.overseer.close()
        self.sim_jobs.stop_all()
        self.nystul.close()
        self.discord.close()
        with self.live_lock:
            if self.live is not None:
                self.live.stop_locked()


def build_feed(args):
    if args.replay:
        feed = viz_feed.ReplayDriver(args.replay, args.logdir, checkpoints=True)
        feed.set_rate(args.rate)
        if not args.paused:
            feed.play()
    else:
        feed = viz_feed.StatePortPoller(args.state_host, args.state_port)
    feed.run()
    return feed


def main():
    p = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    mode = p.add_mutually_exclusive_group(required=True)
    mode.add_argument("--live", action="store_true", help="poll the running proxy's state port")
    mode.add_argument("--replay", metavar="TAG", help="replay logs/session_TAG.* offline")
    p.add_argument("--state-host", default="127.0.0.1")
    p.add_argument("--state-port", type=int, default=25942)
    p.add_argument("--logdir", default=os.path.join(ROOT, "logs"))
    p.add_argument("--rate", type=float, default=1.0, help="replay speed (1 = real cadence)")
    p.add_argument("--paused", action="store_true", help="replay: start paused at the first packet")
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--port", type=int, default=8080)
    p.add_argument("--dist", default=os.path.join(ROOT, "viz", "dist"))
    p.add_argument("--memory-db", default=memory_mod.DEFAULT_DB,
                   help="harness memory store: walk layer, overseer chat/junctures, job analytics (docs/MEMORY.md)")
    p.add_argument("--facet", default=facet_mod.DEFAULT_PATH,
                   help="facet picture drawn under the map (read-only; install dir facet00.mul)")
    p.add_argument("--no-facet", action="store_true", help="don't load a facet picture")
    p.add_argument("--no-live", action="store_true", help="disable the live game-window view")
    p.add_argument("--nystul-db", default=nystul_mod.DEFAULT_DB, help="Nystul the Wizard's conversations")
    p.add_argument("--nystul-model", default="sonnet", help="omp model for Nystul the Wizard")
    p.add_argument("--nystul-thinking", default="medium", help="omp thinking level for Nystul the Wizard")
    p.add_argument("--discord-db", default=DISCORD_DB,
                   help="captured Discord messages, read-only: the Nystul page's source drawer (harness/discord_capture.py)")
    p.add_argument("--razor-dir", default=razor.ASSISTANT_DIR,
                   help="Razor Assistant data dir (the Razor page reads its profiles and writes their hotkeys)")
    p.add_argument("--sim-dir", default=sim_trace.DEFAULT_DIR, help="simulator traces for the Sim page (sim/trace.py)")
    args = p.parse_args()

    feed = build_feed(args)
    live_factory = None
    if not args.no_live:
        def live_factory():
            import liveview
            return liveview.LiveCapture()
    srv = VizServer((args.host, args.port), feed, os.path.abspath(args.dist), args.memory_db,
                    None if args.no_facet else args.facet, live_factory=live_factory, state_port=args.state_port,
                    nystul_db=args.nystul_db, nystul_model=args.nystul_model, nystul_thinking=args.nystul_thinking,
                    razor_dir=args.razor_dir, sim_dir=args.sim_dir, discord_db=args.discord_db, logdir=args.logdir)
    what = (f"replay {args.replay} ({feed.order} order, {len(feed.items)} items)" if args.replay
            else f"live state port {args.state_host}:{args.state_port}")
    print(f"[viz] {what}; http://{args.host}:{args.port}/", flush=True)
    print(f"[viz] facet: {f'{srv.facet.width}x{srv.facet.height} from {srv.facet.path}' if srv.facet else srv.facet_error}",
          flush=True)
    try:
        srv.serve_forever(poll_interval=0.25)
    except KeyboardInterrupt:
        pass
    finally:
        feed.stop()
        srv.server_close()


if __name__ == "__main__":
    main()
