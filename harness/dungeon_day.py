"""The day's time in dungeons, from the captures and the memory store: who stood where, for how long, by hand or by
the hunt runner, with the deaths, the damage taken and the monsters met (docs/NOTES.md "Nightly sim review").

    python harness/dungeon_day.py [--since 2026-12-13T04:00] [--until 2026-12-14T04:00] [--logs logs]
        [--db harness/data/harness.db] [--out digest.json]

`--since` / `--until` are local times (default the last 24 hours). Every capture (logs/session_<tag>.*) that may hold
rows of the window is replayed through WorldRuntime; one sample a second of our position while in a known dungeon's
boxes (a simulator scenario's `dungeon`; on map 0 east of x 4600 an unmodeled one) is classified as the runner's (a
hunt task of that character covers it, else the proxy's agent intent says hunt), another task's (`task:<name>`) or
manual, and runs of samples of one dungeon and source with gaps up to 2 minutes are a stretch. The store is opened
read-only. The output is the JSON digest the nightly review (harness/nightly_review.py) hands its agent.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import glob
import json
import os
import re
import sqlite3
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import aggro  # noqa: E402
import escape  # noqa: E402
import ore_nodes  # noqa: E402
import replay  # noqa: E402
import threats  # noqa: E402
from memory import DEFAULT_DB  # noqa: E402
from sim import calibrate  # noqa: E402
from sim import scenario as scenario_mod  # noqa: E402
from world.runtime import WorldRuntime  # noqa: E402

SAMPLE_S = 1.0          # one position sample a second
MERGE_GAP_S = 120       # samples of one dungeon and source this close are one stretch
MIN_STRETCH_S = 60      # a shorter stretch is a walk past, dropped
TASK_ID = re.compile(r"^([a-z]+)-(\d{8}-\d{6})-[0-9a-f]{4}$")
# The proxy logs an agent intent on change only, and a run's last one stays after it ends (live 2026-12-13: the hunt
# intent of 20:20:00 stood until 20:45 while the task ended at 20:21:31). A hunt intent of a run a task window tracks
# (its `started` within TASK_MATCH_S of the window's start) counts only inside that window; one of an untracked run
# counts for INTENT_STALE_S after it was logged.
TASK_MATCH_S = 120
INTENT_STALE_S = 300
# The dungeon's weekly status (sim/scenario.WEEKS): the server says it over the player on entering the week's
# Challenger or Sanctuary dungeon (live: every Mount Petram entry 2026-12-13/14, every Ossuary entry 2026-11-06), and
# refuses a criminal action in the Sanctuary one. An entry from outside any dungeon with no such line within ENTRY_S
# is a normal week's.
WEEK_TEXT = {"You are entering a challenger dungeon.": "challenger",
             "You are entering a sanctuary dungeon.": "sanctuary",
             "Criminal actions are not permitted in the Sanctuary Dungeon.": "sanctuary"}
ENTRY_S = 15
LOCAL_FMT = "%Y-%m-%dT%H:%M:%S"
TAG_FMT = "%Y%m%d_%H%M%S"

_PLACES = None
_TYPES = {}


def local(t: float | None) -> str | None:
    return None if t is None else datetime.datetime.fromtimestamp(t).strftime(LOCAL_FMT)


def parse_local(s: str) -> float:
    return datetime.datetime.fromisoformat(s).timestamp()


# ------------------------------------------------------------------ the store
def task_start(task_id: str) -> float | None:
    """The start of task `task_id` ("hunt-20261214-003132-87b9": local 2026-12-14 00:31:32) as epoch s, None if the id
    isn't one task_wrap makes."""
    m = TASK_ID.match(task_id or "")
    if m is None:
        return None
    return datetime.datetime.strptime(m.group(2), "%Y%m%d-%H%M%S").timestamp()


def task_windows(con: sqlite3.Connection, since: float, until: float) -> list[dict]:
    """The tasks that ran in [since, until): the ended ones (task_done / task_failed junctures) and the running ones
    (meta `tasks`, end None), each {task_id, task, args, char_serial, start, end, exit_code}, by start."""
    out = {}
    for t, data, char in con.execute("SELECT t, data, char_serial FROM junctures "
                                     "WHERE kind IN ('task_done','task_failed') AND t >= ?", (since,)):
        d = json.loads(data)
        start = task_start(d.get("task_id"))
        if start is None:
            continue
        out[d["task_id"]] = {"task_id": d["task_id"], "task": d.get("task"), "args": d.get("args") or [],
                             "char_serial": char, "start": start, "end": t, "exit_code": d.get("exit_code")}
    row = con.execute("SELECT value FROM meta WHERE key='tasks'").fetchone()
    for e in json.loads(row[0]) if row and row[0] else []:
        start = task_start(e.get("task_id"))
        if start is None or e["task_id"] in out:
            continue
        out[e["task_id"]] = {"task_id": e["task_id"], "task": e.get("task"), "args": e.get("args") or [],
                             "char_serial": e.get("char_serial"), "start": e.get("started") or start, "end": None,
                             "exit_code": None}
    return sorted((w for w in out.values() if w["start"] < until and (w["end"] is None or w["end"] > since)),
                  key=lambda w: w["start"])


def hunt_visits(con: sqlite3.Connection, since: float, until: float) -> list[dict]:
    """The hunt runner's visits (episodes, loop hunt) started in [since, until)."""
    out = []
    for t0, t1, data, char in con.execute("SELECT t_start, t_end, data, char_serial FROM episodes "
                                          "WHERE loop='hunt' AND t_start >= ? AND t_start < ? ORDER BY t_start",
                                          (since, until)):
        d = json.loads(data)
        out.append({"visit": d.get("visit"), "char_serial": char, "t_start_local": local(t0), "t_end_local": local(t1),
                    "spot": d.get("spot"), "kills": d.get("kills"), "gold": d.get("gold"),
                    "hits_lost": d.get("hits_lost"), "ended": d.get("ended"),
                    "pets": sorted((d.get("pets") or {}).values())})
    return out


# ------------------------------------------------------------------ captures
def intents(jsonl_path: str) -> list[tuple[float, str | None, float | None]]:
    """The proxy's agent intents in a capture's jsonl: [(t, loop or None, the run's start or None)] in row order (loop
    None: no intent, or one without a loop)."""
    out = []
    with open(jsonl_path, encoding="utf-8", errors="replace") as f:
        for line in f:
            if '"agent_intent"' not in line:
                continue
            try:
                row = json.loads(line)
            except ValueError:
                continue
            if row.get("ev") != "agent_intent":
                continue
            intent = row.get("intent") if isinstance(row.get("intent"), dict) else {}
            out.append((row["t"], intent.get("loop"), intent.get("started")))
    return out


def places() -> list[dict]:
    """The known dungeons (every simulator scenario with a `dungeon`): {scenario, dungeon, facet, boxes, levels:
    [(name, area)]}, the levels with their own area first, then the default level on the scenario's area."""
    global _PLACES
    if _PLACES is None:
        _PLACES = []
        for sc in aggro.scenarios():
            if not sc.get("dungeon"):
                continue
            lvs = scenario_mod.levels(sc)
            own = [(v["name"], v["area"]) for v in lvs if v.get("area")]
            dflt = next((v for v in lvs if v.get("default") or not v.get("area")), None)
            if dflt is not None and sc.get("area"):
                own.append((dflt["name"], sc["area"]))
            if not lvs and sc.get("area"):
                own = [("default", sc["area"])]
            _PLACES.append({"scenario": sc["name"], "dungeon": sc["dungeon"]["name"],
                            "facet": sc["dungeon"].get("facet", 0), "boxes": sc["dungeon"]["boxes"], "levels": own})
    return _PLACES


def place_of(x, y, facet) -> tuple[str | None, str, str | None] | None:
    """(scenario, dungeon name, level) of (x, y) on `facet`: the level is the first level area holding it, else "other"
    (the walk-in, a level the scenario doesn't hunt). (None, "unmodeled", None) east of the overworld on a facet whose
    dungeon levels lie there (ore_nodes.OVERWORLD_X) but in no known dungeon; None outside every dungeon."""
    if x is None or y is None:
        return None
    facet = facet or 0
    for p in places():
        if p["facet"] == facet and escape.in_boxes((x, y), p["boxes"]):
            lv = next((n for n, a in p["levels"] if a[0] <= x <= a[2] and a[1] <= y <= a[3]), "other")
            return p["scenario"], p["dungeon"], lv
    edge = ore_nodes.OVERWORLD_X.get(facet)
    if edge is not None and x >= edge:
        return None, "unmodeled", None
    return None


def _covers(w: dict, t: float, char_serial) -> bool:
    return (w["start"] <= t and (w["end"] is None or t <= w["end"])
            and (w.get("char_serial") is None or char_serial is None or w["char_serial"] == char_serial))


def classify(t: float, char_serial, windows: list[dict], intent_rows: list[tuple[float, str | None, float | None]],
             intent_times: list[float] | None = None) -> str:
    """Who played at `t`: "runner" (a hunt task of this character covers it), "task:<name>" (another task does), else
    by the last agent intent at or before it ("runner" for loop hunt, "task:<loop>" for another; a stale one, of a run
    a window tracks or older than INTENT_STALE_S, doesn't count), else "manual". `intent_times`: the rows' times, when
    the caller classifies many samples of one capture."""
    cover = [w for w in windows if _covers(w, t, char_serial)]
    if any(w["task"] == "hunt" for w in cover):
        return "runner"
    if cover:
        return f"task:{cover[0]['task']}"
    i = bisect.bisect_right(intent_times if intent_times is not None else [r[0] for r in intent_rows], t)
    if not i:
        return "manual"
    t_in, loop, started = intent_rows[i - 1][:3]
    tracked = started is not None and any(abs(w["start"] - started) <= TASK_MATCH_S for w in windows)
    if tracked or t - t_in > INTENT_STALE_S:
        return "manual"
    if loop == "hunt":
        return "runner"
    if loop:
        return f"task:{loop}"
    return "manual"


def week_status(presences: list[dict], messages: list[tuple[float, str]]) -> list[dict]:
    """Each presence ({dungeon, t_in, t_out, entered}: a stay in one dungeon, `entered` from outside every dungeon) with
    its `week`: the status a WEEK_TEXT line within ENTRY_S of its entry (or a Sanctuary refusal during it) says, else
    "normal" for an entry from outside, else the same dungeon's last status in the capture (a walk through an
    unmodeled stretch between its boxes), else "unknown" (the capture began inside)."""
    last = {}
    for p in presences:
        t_out = p["t_out"] if p["t_out"] is not None else float("inf")
        said = [k for t, k in messages if p["t_in"] - ENTRY_S <= t <= p["t_in"] + ENTRY_S
                or (k == "sanctuary" and p["t_in"] <= t <= t_out)]
        if said:
            p["week"] = said[-1]
        elif p["entered"]:
            p["week"] = "normal"
        else:
            p["week"] = last.get(p["dungeon"], "unknown")
        last[p["dungeon"]] = p["week"]
    return presences


def scan_capture(logs: str, tag: str, since: float, until: float) -> dict:
    """One capture replayed: {tag, character, serial, samples: [(t, place, x, y)] one a SAMPLE_S while in a dungeon,
    monsters: [(t, serial, type)] first sight of each monster while in one (not a player, not a pet), deaths:
    [(t, x, y)] ours in one, damage: [(t, amount)] the overhead "-N" on us in one, presences: the stays in a dungeon
    with their week (week_status) over the whole capture}, rows outside [since, until) fed but not recorded.
    ValueError / OSError from a capture whose raw packets don't match its rows."""
    base = os.path.join(logs, f"session_{tag}")
    packets = replay.timed_packets(base)
    now = [None]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    out = {"tag": tag, "character": None, "serial": None, "samples": [], "monsters": [], "deaths": [], "damage": []}
    pets, seen, next_sample = set(), set(), None
    presences, messages, pos, place, known = [], [], None, None, False
    for t, d, _src, p in packets:
        now[0] = t
        rt.feed_packet(d, p)
        events = rt.drain_events()
        me = st.self
        for e in events:
            if e["ev"] == "speech_heard" and e["serial"] in (me.serial, 0xFFFFFFFF) and e["text"] in WEEK_TEXT:
                messages.append((t, WEEK_TEXT[e["text"]]))
        if (me.x, me.y, me.map) != pos:
            pos = (me.x, me.y, me.map)
            was, place = place, place_of(me.x, me.y, me.map)
            if (was and was[1]) != (place and place[1]):
                if presences and presences[-1]["t_out"] is None:
                    presences[-1]["t_out"] = t
                if place is not None:
                    presences.append({"dungeon": place[1], "t_in": t, "t_out": None, "entered": known and was is None})
            known = known or me.x is not None
        if t < since or t >= until or place is None:
            continue
        for e in events:
            if e["ev"] == "damage" and e["serial"] == me.serial and int(e.get("amount") or 0) > 0:
                out["damage"].append((t, int(e["amount"])))
            elif e["ev"] == "speech_heard" and e["serial"] == me.serial and e["type"] == 0:
                num = calibrate.NUMBER.match(e["text"] or "")
                if num and num.group(1) == "-":
                    out["damage"].append((t, int(num.group(2))))
            elif e["ev"] == "death":
                out["deaths"].append((t, e["x"], e["y"]))
        if next_sample is not None and t < next_sample:
            continue
        next_sample = t + SAMPLE_S
        out["samples"].append((t, place, me.x, me.y))
        for s, m in st.mobiles.items():
            if s in seen or s == me.serial or s in pets or not m.name:
                continue
            if m.pet or m.graphic in threats.HUMAN_BODIES:
                pets.add(s)      # a pet or summon (ours or another's), a player: never a monster
                continue
            if m.notoriety in calibrate.MONSTER_NOTORIETY:
                seen.add(s)
                out["monsters"].append((t, s, calibrate.type_key(m.name)))
    out["serial"], out["character"] = st.self.serial, st.self.name
    out["presences"] = week_status(presences, messages)
    return out


def week_of(presences: list[dict], dungeon: str, start: float, end: float) -> str:
    """The week of the presences in `dungeon` overlapping [start, end]: one status ("unknown" left out when another is
    known), "mixed" for two (a stretch across the Friday reset), "unknown" for none."""
    ws = {p["week"] for p in presences if p["dungeon"] == dungeon and p["t_in"] <= end
          and (p["t_out"] is None or p["t_out"] >= start)}
    known = ws - {"unknown"}
    return known.pop() if len(known) == 1 else "mixed" if known else "unknown"


def _types(scenario: str) -> tuple[set, set]:
    """(the kb's creature types, the types the scenario spawns) of scenario `scenario`."""
    if scenario not in _TYPES:
        sc = next(s for s in aggro.scenarios() if s.get("name") == scenario)
        kb_name = (sc.get("evidence") or {}).get("kb") or f"{scenario}_kb.json"
        with open(os.path.join(aggro.SCENARIO_DIR, kb_name), encoding="utf-8") as f:
            kb = set(json.load(f).get("creatures") or {})
        _TYPES[scenario] = (kb, set(scenario_mod.spawn_types(sc)))
    return _TYPES[scenario]


def stretches(cap: dict, intent_rows: list[tuple[float, str | None]], windows: list[dict]) -> list[dict]:
    """A scanned capture's (scan_capture) samples cut into stretches: consecutive samples of one (scenario, dungeon,
    source) no more than MERGE_GAP_S apart, MIN_STRETCH_S long at least, each with its levels' seconds, the deaths,
    the damage on us and the monsters first seen in it. A shorter stretch with a death of ours is kept."""
    serial = cap["serial"]
    times = [r[0] for r in intent_rows]
    runs, cur = [], None
    for t, place, x, y in cap["samples"]:
        key = (place[0], place[1], classify(t, serial, windows, intent_rows, times))
        if cur is None or key != cur["key"] or t - cur["samples"][-1][0] > MERGE_GAP_S:
            cur = {"key": key, "samples": []}
            runs.append(cur)
        cur["samples"].append((t, place[2], x, y))
    out = []
    for r in runs:
        ss = r["samples"]
        start, end = ss[0][0], ss[-1][0]
        lo, hi = start - SAMPLE_S, end + SAMPLE_S
        deaths = [{"t_local": local(t), "x": x, "y": y} for t, x, y in cap["deaths"] if lo <= t <= hi]
        if end - start < MIN_STRETCH_S and not deaths:
            continue
        scenario, dungeon, source = r["key"]
        lv = collections.Counter()
        for (t, level, _x, _y), nxt in zip(ss, ss[1:]):
            lv[level or "-"] += min(nxt[0] - t, MERGE_GAP_S)
        mons = collections.Counter(k for t, _s, k in cap["monsters"] if lo <= t <= hi)
        kb, spawned = _types(scenario) if scenario else (None, None)
        xs, ys = [s[2] for s in ss], [s[3] for s in ss]
        out.append({
            "character": cap["character"], "serial": None if serial is None else f"0x{serial:08X}", "tag": cap["tag"],
            "scenario": scenario, "dungeon": dungeon, "source": source,
            "task_ids": [w["task_id"] for w in windows
                         if w["start"] <= end and (w["end"] is None or w["end"] >= start)
                         and (w.get("char_serial") is None or serial is None or w["char_serial"] == serial)],
            "start": start, "end": end, "start_local": local(start), "end_local": local(end),
            "minutes": round((end - start) / 60, 1),
            "levels": {k: round(v) for k, v in lv.items()},
            "bbox": [min(xs), min(ys), max(xs), max(ys)],
            "deaths": deaths,
            "damage_taken": sum(a for t, a in cap["damage"] if lo <= t <= hi),
            "week": week_of(cap.get("presences") or [], dungeon, start, end),
            "monsters": dict(sorted(mons.items())),
            "unknown_types": sorted(k for k in mons if k not in kb) if scenario else [],
            "unspawned_types": sorted(k for k in mons if k not in spawned) if scenario else []})
    return out


# ------------------------------------------------------------------ the digest
def candidates(logs: str, since: float, until: float) -> list[str]:
    """The capture tags that may hold rows of [since, until): started by `until`, written to since `since`, with
    server packets."""
    out = []
    for path in sorted(glob.glob(os.path.join(logs, "session_*.jsonl"))):
        tag = os.path.basename(path)[len("session_"):-len(".jsonl")]
        try:
            started = datetime.datetime.strptime(tag[:15], TAG_FMT).timestamp()
            s2c = os.path.getsize(os.path.join(logs, f"session_{tag}.s2c.raw"))
            fresh = os.path.getmtime(path) >= since
        except (ValueError, OSError):
            continue
        if started <= until and fresh and s2c > 0:
            out.append(tag)
    return out


def build_digest(logs: str, db: str, since: float, until: float) -> dict:
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    try:
        windows = task_windows(con, since, until)
        visits = hunt_visits(con, since, until)
    finally:
        con.close()
    caps, errors, all_st, weeks = [], [], [], {}
    for tag in candidates(logs, since, until):
        try:
            cap = scan_capture(logs, tag, since, until)
        except (ValueError, OSError) as e:
            errors.append({"tag": tag, "error": str(e)})
            continue
        if not cap["samples"]:
            continue
        caps.append({"tag": tag, "character": cap["character"],
                     "serial": None if cap["serial"] is None else f"0x{cap['serial']:08X}"})
        all_st += stretches(cap, intents(os.path.join(logs, f"session_{tag}.jsonl")), windows)
        for p in cap["presences"]:
            if p["week"] == "unknown" or p["t_in"] >= until or (p["t_out"] is not None and p["t_out"] < since):
                continue
            w = weeks.setdefault(p["dungeon"], {}).setdefault(p["week"], {"stays": 0, "first": p["t_in"]})
            w["stays"] += 1
            w["last"] = p["t_in"]
    all_st.sort(key=lambda s: s["start"])
    totals = {}
    for s in all_st:
        d = totals.setdefault(s["character"] or "?", {}).setdefault(s["dungeon"], {})
        d[s["source"]] = round(d.get(s["source"], 0) + s["minutes"], 1)
    return {"window": {"since": since, "until": until, "since_local": local(since), "until_local": local(until)},
            "captures": caps, "errors": errors, "stretches": all_st,
            "tasks": [{**w, "start_local": local(w["start"]), "end_local": local(w["end"])}
                      for w in windows if w["task"] == "hunt"],
            "visits": visits, "totals": totals,
            "weeks": {d: {k: {"stays": w["stays"], "first_local": local(w["first"]), "last_local": local(w["last"])}
                          for k, w in ws.items()} for d, ws in sorted(weeks.items())}}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default=None, help="local ISO time (default 24 h before --until)")
    ap.add_argument("--until", default=None, help="local ISO time (default now)")
    ap.add_argument("--logs", default=os.path.join(ROOT, "logs"), help="the captures (session_*.jsonl/.raw)")
    ap.add_argument("--db", default=DEFAULT_DB, help="the memory store, opened read-only")
    ap.add_argument("--out", default=None, help="write the digest here (default stdout)")
    a = ap.parse_args(argv)
    until = parse_local(a.until) if a.until else time.time()
    since = parse_local(a.since) if a.since else until - 86400
    text = json.dumps(build_digest(a.logs, a.db, since, until), indent=1)
    if a.out:
        with open(a.out, "w", encoding="utf-8") as f:
            f.write(text + "\n")
    else:
        print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
