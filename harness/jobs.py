"""Job analytics for the visualizer's Jobs page (docs/VISUALIZER.md §2.4).

  python harness/jobs.py [--db harness/data/harness.db] [--job lumber] [--since T] [--until T]

`analytics(memory, job, since, until)` folds the memory store's trip rows
(`Memory.episodes(job, since, until)`), job events (`Memory.job_events(job,
since, until)`: death, theft, pk_seen, flee, ...), the `harvest_attempts`
outcomes, the store's `board:<wood>` price history and, when present,
`harness/data/woods.json` (wood names and fallback values) into one JSON-able
dict: per-trip rows, totals, per-day aggregates, a rolling logs/hr series and an
event timeline. `compute(...)` is the pure core over plain lists; it reads no
clock, so equal inputs give equal output.

Conventions
  - range: [since, until) in epoch seconds (until None = open-ended). A trip is
    in it when its t_start is, an event or harvest attempt by its t. A trip
    without t_start shows only in the unbounded range (since <= 0, no until).
    The lumber `plan` ignores the range: the optimizer learns from all history
  - active time = the sum of trip durations (t_end - t_start); idle time between
    runs does not dilute logs/hr
  - a trip belongs to the day (at `utc_offset_s`) its t_start falls on; an event
    to the day of its t
  - deaths by cause: data.cause 'pk' | 'mob', anything else (or none) -> 'other'
  - `store` events (`ctl act stockpile`: boards the overseer put into the Resource Stockpile by
    hand, data.boards) add to stored, stockpiled and stored_ctl of the totals and their day;
    no trip row holds them
  - theft loss: data.amount when numeric, else the item counts summed; data.items
    may be {name: n}, [{name|graphic, amount}] or [name, ...]
  - value: each log of a wood at the price that wood's boards had when the trip
    ended (one log makes one board): the newest `board:<wood>` row of the store's
    prices with t <= the trip's t_end (t_start when t_end is missing). A trip from
    before that wood's first recorded price (or with no time) uses that first
    price; a wood with no recorded price at all uses the woods.json value_gp (an
    undated wiki figure). Each trip row's `board_prices` says which price it used.
    A trip without a `woods` breakdown counts all its logs as DEFAULT_WOOD (the
    Shelter Island loop chops only ordinary trees). Logs of a wood without a
    known value are counted in `value_unpriced_logs`, never priced by guess;
    value is null when no log could be priced.
"""
import argparse
import bisect
import heapq
import json
import os
import re
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
DEFAULT_WOODS = os.path.join(ROOT, "harness", "data", "woods.json")
DEFAULT_WOOD = "ordinary"
ROLLING_WINDOW_S = 3600.0
DEATH_CAUSES = ("pk", "mob", "other")
TIMELINE_KINDS = ("death", "theft", "pk_seen", "flee", "mob_attack", "resurrect")
HARVEST_OUTCOMES = ("success", "fail", "depleted", "unreachable", "not_tree", "nothing_near", "no_harvest")
# one event per Smart Harvest stand (17k of the 21k lumber events on 2026-10-31): counted in each trip's
# `events`, left out of the response's timeline (11 MB of a 12 MB answer), as mining's MINING_PER_STAND_KINDS
LUMBER_PER_STAND_KINDS = ("stand",)
# event data the dashboards' timelines never show: the threat snapshot a flee or death stores (every
# creature and player in view, ~70 KB a flee; 2 of the lumber answer's 5 MB on 2026-10-31)
TIMELINE_DROP_KEYS = ("threats",)


# ------------------------------------------------------------------ inputs
def load_woods(path: str = DEFAULT_WOODS) -> dict | None:
    """woods.json as {name: entry}, or None when absent or unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            doc = json.load(f)
    except (OSError, ValueError):
        return None
    woods = doc.get("woods") if isinstance(doc, dict) else None
    if not isinstance(woods, list):
        return None
    out = {}
    for w in woods:
        if isinstance(w, dict) and isinstance(w.get("name"), str):
            out[w["name"]] = w
    return out


def wood_value(woods: dict | None, name: str):
    """value_gp of a wood, or None when unknown (no file, no entry, null, not a number)."""
    v = (woods or {}).get(name, {}).get("value_gp")
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def price_series(rows: list[dict], prefix: str) -> dict:
    """{name: ([t, ...], [row, ...])}, oldest first, from price rows ({item, price_gp,
    t, source}, e.g. Memory.price_history(prefix)) whose item is <prefix><name>
    ("board:" for woods, "ingot:" for metals); other items and rows without a numeric
    t or price are skipped."""
    out = {}
    ok = [r for r in rows if str(r.get("item", "")).startswith(prefix)
          and _num(r.get("t"), None) is not None and _num(r.get("price_gp"), None) is not None]
    for r in sorted(ok, key=lambda r: r["t"]):
        ts, ps = out.setdefault(r["item"][len(prefix):], ([], []))
        ts.append(r["t"])
        ps.append(r)
    return out


def price_at(series: dict | None, woods: dict | None, name: str, t) -> dict | None:
    """The price of one unit of `name` at time t ({gp, t, source}): the newest row of
    `series` (a price_series()) at or before t; before the first row (or t None) the first
    row; with no row the woods.json value ({gp, t: None, source: "woods.json"}; pass
    woods None for no fallback); else None."""
    ts, ps = (series or {}).get(name, ((), ()))
    if ps:
        i = bisect.bisect_right(ts, t) if t is not None else 0
        p = ps[max(i, 1) - 1]
        return {"gp": p["price_gp"], "t": p["t"], "source": p.get("source")}
    v = wood_value(woods, name)
    return None if v is None else {"gp": v, "t": None, "source": "woods.json"}


def _num(v, default=0):
    return v if isinstance(v, (int, float)) and not isinstance(v, bool) else default


def _rate(n, seconds):
    return round(n * 3600.0 / seconds, 2) if seconds and seconds > 0 else None


def _ratio(n, d):
    return round(n / d, 2) if d else None


def in_range(t, since: float = 0.0, until: float | None = None) -> bool:
    """Whether time t falls in [since, until); a missing t only in the unbounded range."""
    if not isinstance(t, (int, float)) or isinstance(t, bool):
        return since <= 0 and until is None
    return t >= since and (until is None or t < until)


def _day(t: float, utc_offset_s: int) -> str:
    return time.strftime("%Y-%m-%d", time.gmtime(t + utc_offset_s))


def theft_loss(data: dict) -> tuple[int, dict]:
    """(amount, {item name: count}) of one theft event's data."""
    items = {}
    raw = data.get("items")
    if isinstance(raw, dict):
        for k, v in raw.items():
            items[str(k)] = items.get(str(k), 0) + int(_num(v, 1))
    elif isinstance(raw, list):
        for it in raw:
            if isinstance(it, dict):
                name = str(it.get("name") or it.get("graphic") or "?")
                items[name] = items.get(name, 0) + int(_num(it.get("amount"), 1))
            else:
                items[str(it)] = items.get(str(it), 0) + 1
    amount = data.get("amount")
    amount = int(amount) if isinstance(amount, (int, float)) and not isinstance(amount, bool) else sum(items.values())
    return amount, items


def timeline(evs: list[dict], skip_kinds=()) -> list[dict]:
    """The response's `events`: every event but `skip_kinds` (the per-stand / per-kill ones), its
    data without TIMELINE_DROP_KEYS."""
    return [{"id": e.get("id"), "t": e["t"], "kind": e["kind"], "facet": e.get("facet"), "x": e.get("x"),
             "y": e.get("y"), "data": {k: v for k, v in e["data"].items() if k not in TIMELINE_DROP_KEYS}}
            for e in evs if e["kind"] not in skip_kinds]


# ------------------------------------------------------------------ folding
def _blank():
    return {"trips": 0, "logs": 0, "stored": 0, "stockpiled": 0, "stored_ctl": 0, "active_s": 0.0,
            "captchas": 0, "captcha_wait_s": 0.0, "attempts": 0, "successes": 0, "woods": {},
            "deaths": {c: 0 for c in DEATH_CAUSES}, "thefts": {"count": 0, "amount": 0, "items": {}},
            "pk_seen": 0, "flees": 0, "value_gp": None, "value_unpriced_logs": 0}


def _add_trip(agg, trip):
    agg["trips"] += 1
    agg["logs"] += trip["logs"]
    agg["stored"] += trip["stored"]
    agg["stockpiled"] += trip["stockpiled"]
    agg["active_s"] += trip["duration_s"] or 0.0
    agg["captchas"] += trip["captchas"]
    agg["captcha_wait_s"] += trip["captcha_wait_s"]
    agg["attempts"] += trip["attempts"]
    agg["successes"] += trip["successes"]
    for name, n in trip["woods"].items():
        agg["woods"][name] = agg["woods"].get(name, 0) + n
    if trip["value_gp"] is not None:
        agg["value_gp"] = round((agg["value_gp"] or 0) + trip["value_gp"], 2)
    agg["value_unpriced_logs"] += trip["value_unpriced_logs"]


def _add_event(agg, ev):
    kind, data = ev["kind"], ev["data"]
    if kind == "death":
        cause = data.get("cause")
        agg["deaths"][cause if cause in ("pk", "mob") else "other"] += 1
    elif kind == "theft":
        amount, items = theft_loss(data)
        th = agg["thefts"]
        th["count"] += 1
        th["amount"] += amount
        for k, v in items.items():
            th["items"][k] = th["items"].get(k, 0) + v
    elif kind == "pk_seen":
        agg["pk_seen"] += 1
    elif kind == "flee":
        agg["flees"] += 1
    elif kind == "store":
        # boards the overseer put into the Resource Stockpile by hand (`ctl act stockpile`, also via
        # `convert --store`): the logs are in the trip rows of the trips that chopped them
        n = int(_num(data.get("boards")))
        agg["stored"] += n
        agg["stockpiled"] += n
        agg["stored_ctl"] += n


def _finish(agg):
    agg["active_s"] = round(agg["active_s"], 1)
    agg["captcha_wait_s"] = round(agg["captcha_wait_s"], 1)
    agg["active_hours"] = round(agg["active_s"] / 3600.0, 3)
    agg["logs_per_hour"] = _rate(agg["logs"], agg["active_s"])
    agg["gp_per_active_hour"] = _rate(agg["value_gp"], agg["active_s"]) if agg["value_gp"] is not None else None
    agg["logs_per_trip"] = _ratio(agg["logs"], agg["trips"])
    agg["success_rate"] = _ratio(agg["successes"], agg["attempts"])
    agg["deaths"]["total"] = sum(agg["deaths"][c] for c in DEATH_CAUSES)
    return agg


def _trip_row(i, row, woods, boards):
    t0, t1 = row.get("t_start"), row.get("t_end")
    duration = round(t1 - t0, 1) if _num(t0, None) is not None and _num(t1, None) is not None else None
    logs = int(_num(row.get("logs")))
    breakdown = {str(k): int(_num(v)) for k, v in row["woods"].items()} if isinstance(row.get("woods"), dict) else {}
    priced = breakdown or ({DEFAULT_WOOD: logs} if logs else {})
    t_at = _num(t1, None) if _num(t1, None) is not None else _num(t0, None)
    value, unpriced, used = None, 0, {}
    for name, n in priced.items():
        p = used[name] = price_at(boards, woods, name, t_at)
        if p is None:
            unpriced += n
        else:
            value = round((value or 0) + p["gp"] * n, 2)
    phases = row.get("phases_s") if isinstance(row.get("phases_s"), dict) else {}
    # outcome: "stored" (home, boards in the room's chest, since 2026-10-04), "aborted", "hopped" (a leg
    # that carried its logs on to another spot by the rune library, since 2026-10-07), or the bank era's
    # "banked" (rows without an outcome are the oldest bank-era trips; lumber_opt.trip_obs).
    # stored = boards put away (bank, chest or stockpile); stockpiled = only those the Resource
    # Stockpile confirmed taking (rows since 2026-10-05; none before: boards went to the chest)
    return {"n": i + 1, "trip": row.get("trip"), "spot": row.get("spot") or row.get("venue"),
            "outcome": row.get("outcome") or "banked", "why": row.get("why"), "t_start": t0, "t_end": t1,
            "duration_s": duration, "logs": logs, "stored": int(_num(row.get("stored"))),
            "stockpiled": int(_num(row.get("stockpiled"))),
            "logs_per_hour": _rate(logs, duration),
            "captchas": int(_num(row.get("captchas"))), "captcha_wait_s": round(_num(row.get("captcha_wait_s")), 1),
            "attempts": int(_num(row.get("attempts"))), "successes": int(_num(row.get("successes"))),
            "phases_s": {k: v for k, v in phases.items() if _num(v, None) is not None},
            "steps": row.get("steps"), "blocked": row.get("blocked"),
            "woods": breakdown, "value_gp": value, "value_unpriced_logs": unpriced, "board_prices": used,
            "events": {}, **_trip_extra(row, duration, logs)}


def _trip_extra(row: dict, duration, logs) -> dict:
    """What the lumber optimizer learns from a trip row (docs/LUMBER_LOOP.md "What the
    optimizer learns from"): the time split (travel legs, lockout, field time as
    lumber_opt.trip_obs counts it, the rest), field logs/hr, skill, travel legs,
    supplies, crowding, the hatchet. Missing in older rows -> null."""
    import lumber_opt
    obs = lumber_opt.trip_obs(row)
    field = obs["field_s"] if obs else None
    travel = row.get("travel") if isinstance(row.get("travel"), list) else []
    travel_s = _num(row.get("travel_s"), None)
    lockout = _num(row.get("lockout_s"), None)
    split = None
    if duration and field is not None:
        split = {"travel": round(travel_s or 0.0, 1), "lockout": round(lockout or 0.0, 1), "field": round(field, 1)}
        split["other"] = round(max(0.0, duration - sum(split.values())), 1)
    hatchet = row.get("hatchet") if isinstance(row.get("hatchet"), dict) else {}
    return {"field_s": None if field is None else round(field, 1),
            "field_logs_per_hour": _rate(logs, field) if field and field >= 60 else None,
            "place_fail": bool(obs and obs["place_fail"]), "time_split": split,
            "walk_out_s": row.get("walk_out_s"), "chop_s": row.get("chop_s"), "lockout_s": lockout,
            "travel_s": travel_s, "travel": travel,
            "speech_wait_s": round(_num(row.get("speech_wait_s")), 1),
            "stationary_clears": int(_num(row.get("stationary_clears"))) + int(_num(row.get("repositions"))),
            "escapes": int(_num(row.get("escapes"))),
            "creature": row.get("creature") if isinstance(row.get("creature"), dict) else None,
            "skill": _num(row.get("skill"), None), "skill_end": _num(row.get("skill_end"), None),
            "supplies": row.get("supplies") if isinstance(row.get("supplies"), dict) else None,
            "players_seen": _num(row.get("players_seen"), None), "dry": bool(row.get("dry")),
            "hatchet": {k: hatchet.get(k) for k in ("material", "quality", "serial")} if hatchet else None,
            "hatchet_uses_seen": row.get("hatchet_uses_seen")}


def rolling_series(trips: list[dict], window_s: float = ROLLING_WINDOW_S) -> list[dict]:
    """One point per timed trip, at its t_end: logs/hr over the trips that ended
    within the last `window_s` (active time only), and cumulative logs/hr."""
    timed = sorted((t for t in trips if t["duration_s"] and t["t_end"] is not None), key=lambda t: t["t_end"])
    out, cum_logs, cum_s = [], 0, 0.0
    for i, t in enumerate(timed):
        cum_logs += t["logs"]
        cum_s += t["duration_s"]
        win = [u for u in timed[:i + 1] if u["t_end"] > t["t_end"] - window_s]
        out.append({"t": t["t_end"], "n": t["n"],
                    "logs_per_hour": _rate(sum(u["logs"] for u in win), sum(u["duration_s"] for u in win)),
                    "cum_logs_per_hour": _rate(cum_logs, cum_s), "window_trips": len(win)})
    return out


def compute(episodes: list[dict], events: list[dict], attempts: list[tuple] | None = None,
            woods: dict | None = None, job: str = "lumber", since: float = 0.0,
            utc_offset_s: int = 0, window_s: float = ROLLING_WINDOW_S, boards: dict | None = None,
            until: float | None = None) -> dict:
    """Pure core. episodes: trip row dicts; events: job_events dicts
    ({t, kind, data, facet, x, y}); attempts: harvest_attempts rows
    (t, facet, x, y, z, outcome, amount); boards: price_series(..., "board:") of the price history.
    Only what falls in [since, until) counts (module conventions). `events` in the result leaves out
    LUMBER_PER_STAND_KINDS (each trip's `events` counts them)."""
    since = float(since)
    rows = [r for r in episodes if isinstance(r, dict) and in_range(r.get("t_start"), since, until)]
    rows.sort(key=lambda r: _num(r.get("t_start"), 0))
    trips = [_trip_row(i, r, woods, boards) for i, r in enumerate(rows)]
    evs = sorted(({**e, "data": e.get("data") if isinstance(e.get("data"), dict) else {}}
                  for e in events if in_range(_num(e.get("t"), 0), since, until)),
                 key=lambda e: (e["t"], e.get("id") or 0))

    totals, days = _blank(), {}
    for trip in trips:
        _add_trip(totals, trip)
        if trip["t_start"] is not None:
            _add_trip(days.setdefault(_day(trip["t_start"], utc_offset_s), _blank()), trip)
    # each event counts for the first trip (in t_start order) whose [t_start, t_end] holds it: a sweep
    # over the time-sorted events with a heap of the started trips by index, dropping the ended ones
    timed = [(i, tr) for i, tr in enumerate(trips) if tr["t_start"] is not None and tr["t_end"] is not None]
    timed.sort(key=lambda it: it[1]["t_start"])
    started, nxt = [], 0
    for e in evs:
        _add_event(totals, e)
        _add_event(days.setdefault(_day(e["t"], utc_offset_s), _blank()), e)
        while nxt < len(timed) and timed[nxt][1]["t_start"] <= e["t"]:
            heapq.heappush(started, timed[nxt])
            nxt += 1
        while started and started[0][1]["t_end"] < e["t"]:
            heapq.heappop(started)
        if started:
            ev_counts = started[0][1]["events"]
            ev_counts[e["kind"]] = ev_counts.get(e["kind"], 0) + 1
    _finish(totals)
    stamps = [t for trip in trips for t in (trip["t_start"], trip["t_end"]) if t is not None] + [e["t"] for e in evs]
    totals["first_t"] = min(stamps) if stamps else None
    totals["last_t"] = max(stamps) if stamps else None

    harvest = None
    if attempts is not None:
        harvest = {o: 0 for o in HARVEST_OUTCOMES}
        harvest["yield"] = 0
        for row in attempts:
            t, outcome, amount = row[0], row[5], row[6]
            if not in_range(t, since, until):
                continue
            harvest[outcome] = harvest.get(outcome, 0) + 1
            harvest["yield"] += amount or 0
        tried = harvest["success"] + harvest["fail"]
        harvest["success_rate"] = _ratio(harvest["success"], tried)

    # value_gp: the price now (newest board row, else woods.json); total_gp: each trip's logs of
    # that wood at the price the trip used
    totals_gp = {}
    for trip in trips:
        for name, n in trip["woods"].items():
            p = trip["board_prices"].get(name)
            if p is not None:
                totals_gp[name] = round(totals_gp.get(name, 0) + p["gp"] * n, 2)
    names = sorted(set(totals["woods"]) | set(woods or {}))
    wood_rows = []
    for name in names:
        entry = (woods or {}).get(name, {})
        n = totals["woods"].get(name, 0)
        now = price_at(boards, woods, name, float("inf"))
        if n or entry:
            wood_rows.append({"name": name, "logs": n, "value_gp": now and now["gp"],
                              "price_t": now and now["t"], "price_source": now and now["source"],
                              "total_gp": totals_gp.get(name),
                              "min_skill": entry.get("min_skill"), "known": bool(entry)})
    return {
        "job": job, "since": since, "until": until, "utc_offset_s": utc_offset_s, "window_s": window_s,
        "woods_file": woods is not None,
        "trips": trips,
        "totals": totals,
        "days": [{"day": d, **_finish(a)} for d, a in sorted(days.items())],
        "rolling": rolling_series(trips, window_s),
        "events": timeline(evs, LUMBER_PER_STAND_KINDS),
        "woods": wood_rows,
        "harvest": harvest,
        "travel": travel_stats(evs),
        "supplies": supplies_total(trips),
        "time_split": {k: round(sum((t["time_split"] or {}).get(k, 0.0) for t in trips), 1)
                       for k in ("travel", "lockout", "field", "other")},
    }


# ------------------------------------------------------------------ lumber: travel, supplies, spots
TOME_ROW = re.compile(r"^(\d+) - ")


def _leg_book(d: dict) -> tuple[str | None, str | None]:
    """(book serial, Witcher rune id) of a travel/recall event. Rows before 2026-10-03
    name no book: an out leg's tome comes from the rune number in the row name
    ("291 - Hidden Valley ...") and the Cambria library, the only one then."""
    rune = d.get("witcher_rune")
    if rune is None and d.get("leg") == "out":
        m = TOME_ROW.match(d.get("name") or "")
        rune = m[1] if m else None
    book = d.get("book")
    if book is None and rune is not None:
        try:
            import places
            book = places.library_rune(d.get("library") or "cambria", rune)["tome"]
        except (KeyError, OSError, ValueError):
            book = None
    return book, rune


def travel_stats(events: list[dict]) -> dict:
    """Travel legs from the `travel` (out/home) and `recall` (PK escape) job events:
    per leg kind the count, landed, casts, failures by reason, charge/spell use and
    mean seconds; per book (a library tome or our own) the charges it showed over time
    (before each recall) and the runes used."""
    legs, books = {}, {}
    for e in events:
        if e["kind"] not in ("travel", "recall"):
            continue
        d = e["data"]
        leg = d.get("leg") or "escape"
        a = legs.setdefault(leg, {"leg": leg, "n": 0, "ok": 0, "casts": 0, "charge": 0, "spell": 0,
                                  "s": 0.0, "timed": 0, "walk_s": 0.0, "walked": 0, "failures": {}})
        a["n"] += 1
        a["ok"] += 1 if d.get("ok") else 0
        tries = d.get("tries") or ([{"method": d.get("method"), "failure": d.get("failure")}]
                                   if d.get("method") else [])
        a["casts"] += len(tries) if tries else int(_num(d.get("attempts")))
        for t in tries:
            if t.get("method") in ("charge", "spell", "spell_on_book"):
                a["charge" if t["method"] == "charge" else "spell"] += 1
            if t.get("failure"):
                a["failures"][t["failure"]] = a["failures"].get(t["failure"], 0) + 1
        if not tries and d.get("failure"):
            a["failures"][d["failure"]] = a["failures"].get(d["failure"], 0) + 1
        secs = _num(d.get("s"), None) if d.get("s") is not None else _num(d.get("elapsed_s"), None)
        if secs is not None:
            a["s"] += secs
            a["timed"] += 1
        if _num(d.get("walk_s"), None) is not None:
            a["walk_s"] += d["walk_s"]
            a["walked"] += 1
        book, rune = _leg_book(d)
        if book is None:
            continue
        b = books.setdefault(book, {"book": book, "kind": d.get("kind"), "library": d.get("library"),
                                    "own": leg != "out", "uses": 0, "runes": [], "charges": []})
        b["uses"] += 1
        if rune is not None and str(rune) not in b["runes"]:
            b["runes"].append(str(rune))
        if _num(d.get("charges"), None) is not None:
            b["charges"].append([e["t"], d["charges"]])
    for a in legs.values():
        s, walk = a.pop("s"), a.pop("walk_s")
        a["mean_s"] = round(s / a["timed"], 1) if a["timed"] else None
        a["mean_walk_s"] = round(walk / a["walked"], 1) if a["walked"] else None
        del a["timed"], a["walked"]
    for b in books.values():
        b["last_charges"] = b["charges"][-1][1] if b["charges"] else None
        b["last_t"] = b["charges"][-1][0] if b["charges"] else None
        b["min_charges"] = min((c for _, c in b["charges"]), default=None)
    order = {"out": 0, "home": 1, "escape": 2}
    return {"legs": sorted(legs.values(), key=lambda a: order.get(a["leg"], 3)),
            "books": sorted(books.values(), key=lambda b: (b["own"], b["book"]))}


def supplies_total(trips: list[dict]) -> dict:
    """Library and own charges, recall casts and reagents over the trips that record supplies."""
    out = {"trips": 0, "library_charges": 0, "own_charges": 0, "recall_casts": 0, "reagents_used": {}}
    for t in trips:
        s = t.get("supplies")
        if not s:
            continue
        out["trips"] += 1
        for k in ("library_charges", "own_charges", "recall_casts"):
            out[k] += int(_num(s.get(k)))
        for k, n in (s.get("reagents_used") or {}).items():
            out["reagents_used"][k] = out["reagents_used"].get(k, 0) + int(_num(n))
    return out


PLAN_DRAWS = 1000


def recall_cause(data: dict) -> str:
    """'creature' or 'player' for a lumber recall/guard_flight event. Since 2026-10-03 the
    runner writes data.cause; before, only the creature stop (monster_stop) gave a why
    other than a tracking hit's ('tracking: ...'), and its threat was a monster or none."""
    if data.get("cause"):
        return data["cause"]
    why = data.get("why") or ""
    kind = (data.get("threat") or {}).get("kind")
    return "creature" if kind == "monster" or (why and not why.startswith("tracking") and kind is None) else "player"


def _plan_spot_extras(rows: list, spots: dict, runs: list, events: list, default_outcome: str | None) -> None:
    """Adds to each plan row (`rows`, mutated) what the job's run rows and events say beyond the
    model: PK escapes (recall or guard flight), creature recalls (a recall away from a creature,
    data.cause 'creature', since 2026-10-03) and creature hits (monster_hit events), the last run's
    outcome (`default_outcome` when the row has none) and why, the landing rune a run recalls to
    (`reach`) and the spot's pvp flag (`spots`: the job's load_spots). `runs`: [(spot id, row)] in
    insert order; `events`: the job's job_events (an event without data.spot goes to the run
    whose time span, plus 60 s, holds it)."""
    escapes, creature_recalls, creature_hits = {}, {}, {}
    for e in events:
        if e["kind"] in ("recall", "guard_flight", "monster_hit"):
            sid = e["data"].get("spot") or next((s for s, r in reversed(runs) if _num(r.get("t_start"), 0) <= e["t"]
                                                <= _num(r.get("t_end"), 0) + 60), None)
            if sid is None:
                continue
            tally = (creature_hits if e["kind"] == "monster_hit"
                     else creature_recalls if recall_cause(e["data"]) == "creature" else escapes)
            tally[sid] = tally.get(sid, 0) + 1
    for r in rows:
        s = spots.get(r["id"]) or {}
        last = next((row for sid, row in reversed(runs) if sid == r["id"]), None)
        landing = r.get("landing") or {}
        r["pk_escapes"] = escapes.get(r["id"], 0)
        r["creature_recalls"] = creature_recalls.get(r["id"], 0)
        r["creature_hits"] = creature_hits.get(r["id"], 0)
        r["last_outcome"] = None if last is None else (last.get("outcome") or default_outcome)
        r["last_why"] = None if last is None else last.get("why")
        r["reach"] = None if not landing else (
            f"{landing.get('name')} ({landing.get('library') if landing.get('source') == 'library' else 'own book'}, "
            f"{landing.get('dist')} tiles off)")
        r["pvp"] = s.get("pvp", True)


def lumber_plan(memory, now: float) -> dict:
    """`ctl lumber plan` as the dashboard sees it: lumber_opt.plan_from_store with no
    live character (the newest trip row's character and skill; no hatchet options) and
    no new route planning (cached landing routes only, route_check False), seeded by the
    minute so a refresh within the minute shows the same draws; per spot the extras of
    _plan_spot_extras (a trip row without an outcome banked)."""
    import lumber_opt
    out = lumber_opt.plan_from_store(memory, None, None, None, None, seed=int(now // 60), now=now,
                                     route_check=False)
    _plan_spot_extras(out["spots"], lumber_opt.load_spots(memory),
                      [(r.get("spot") or r.get("venue"), r) for r in memory.episodes("lumber")],
                      memory.job_events("lumber"), "banked")
    out.pop("hatchets", None)
    return out


def mining_plan(memory, now: float) -> dict:
    """`ctl mining plan` as the dashboard sees it: mining_opt.plan_from_store with no live character
    (the newest leg row's), cached landing routes only (route_check False), seeded by the minute;
    per spot the lumber dashboard's extras (_plan_spot_extras), and `skill`: the newest leg's
    skill_end, else its skill, else None."""
    import mining_opt
    out = mining_opt.plan_from_store(memory, None, None, None, None, seed=int(now // 60), now=now,
                                     route_check=False)
    legs = memory.episodes("mining")
    _plan_spot_extras(out["spots"], mining_opt.load_spots(memory), [(r.get("spot"), r) for r in legs],
                      memory.job_events("mining"), None)
    out["skill"] = None
    for r in reversed(legs):
        skill = _num(r.get("skill_end"), None)
        skill = _num(r.get("skill"), None) if skill is None else skill
        if skill is not None:
            out["skill"] = skill
            break
    return out


def harvest_rows(memory, since: float = 0.0, until: float | None = None) -> list[tuple]:
    sql, args = "SELECT t, facet, x, y, z, outcome, amount FROM harvest_attempts WHERE t >= ?", [since]
    if until is not None:
        sql, args = sql + " AND t < ?", args + [until]
    return memory.con.execute(sql + " ORDER BY t", args).fetchall()


# ------------------------------------------------------------------ hunt
GOLD_GRAPHIC = 0x0EED
HUNT_PER_KILL_KINDS = ("kill", "loot")   # folded into visits and monsters, not the timeline


def loot_xp(data: dict):
    """Mastery-chain XP of one looted kill, or None when unknown. data.xp (the gold the
    corpse held before looting; loop_hunt records it since 2026-10-02), else the gold
    piles taken (older loot rows), else None."""
    xp = data.get("xp")
    if _num(xp, None) is not None:
        return int(xp)
    items = data.get("items")
    if not isinstance(items, list):
        return None
    total = 0
    for it in items:
        g = it.get("graphic") if isinstance(it, dict) else None
        try:
            gold = int(g, 16) == GOLD_GRAPHIC if isinstance(g, str) else g == GOLD_GRAPHIC
        except ValueError:
            gold = False
        if gold:
            total += int(_num(it.get("amount"), 1))
    return total


def banked_gold(kind: str, data: dict) -> int:
    """Gold one hunt job event put in the bank: a `bank` event's amount (--bank-gold, the banker), or a home
    `dropoff`'s gold carried less the gold left in the pack (the drop-off puts gold into the bank deposit safe;
    a failed one has no `left` and counts 0). Any other event: 0."""
    if kind == "bank":
        return int(_num(data.get("amount")))
    if kind == "dropoff":
        carried, left = data.get("carried"), data.get("left")
        if isinstance(carried, dict) and isinstance(left, dict):
            return max(0, int(_num(carried.get("gold")) - _num(left.get("gold"))))
    return 0


def _hunt_blank():
    return {"visits": 0, "active_s": 0.0, "kills": 0, "gold": 0, "xp": 0, "xp_kills": 0, "looted": 0,
            "hits_lost": 0, "casts": 0, "heals": 0, "potions": 0, "leaves": 0,
            "speech_holds": 0, "speech_wait_s": 0.0, "banked": 0, "deposits": 0, "deaths": {c: 0 for c in DEATH_CAUSES}}


def _hunt_add_visit(agg, v):
    agg["visits"] += 1
    agg["active_s"] += v["duration_s"] or 0.0
    for k in ("hits_lost", "casts", "heals", "potions"):
        agg[k] += v[k]


def _hunt_add_event(agg, e):
    kind, data = e["kind"], e["data"]
    if kind == "kill":
        agg["kills"] += 1
    elif kind == "loot":
        agg["looted"] += 1
        agg["gold"] += int(_num(data.get("gold")))
        xp = loot_xp(data)
        if xp is not None:
            agg["xp"] += xp
            agg["xp_kills"] += 1
    elif kind == "leave":
        agg["leaves"] += 1
    elif kind == "speech_hold":
        agg["speech_holds"] += 1
    elif kind == "speech_clear":
        agg["speech_wait_s"] += _num(data.get("waited_s"), 0.0)
    elif kind == "death":
        cause = data.get("cause")
        agg["deaths"][cause if cause in ("pk", "mob") else "other"] += 1
    elif kind in ("bank", "dropoff"):
        gold = banked_gold(kind, data)
        if gold > 0:
            agg["banked"] += gold
            agg["deposits"] += 1


def _hunt_finish(agg):
    agg["active_s"] = round(agg["active_s"], 1)
    agg["speech_wait_s"] = round(agg["speech_wait_s"], 1)
    agg["active_hours"] = round(agg["active_s"] / 3600.0, 3)
    agg["xp_unknown_kills"] = max(0, agg["kills"] - agg["xp_kills"])
    agg["gold_per_kill"] = _ratio(agg["gold"], agg["looted"])
    agg["xp_per_kill"] = _ratio(agg["xp"], agg["xp_kills"])
    agg["banked_per_active_hour"] = _rate(agg["banked"], agg["active_s"])
    agg["deaths"]["total"] = sum(agg["deaths"][c] for c in DEATH_CAUSES)
    return agg


def _visit_row(i, row):
    t0, t1 = row.get("t_start"), row.get("t_end")
    duration = round(t1 - t0, 1) if _num(t0, None) is not None and _num(t1, None) is not None else None
    return {"n": i + 1, "visit": row.get("visit"), "t_start": t0, "t_end": t1, "duration_s": duration,
            "spot": row.get("spot"), "spell": row.get("spell"), "ended": row.get("ended"),
            "kills": 0, "gold": 0, "xp": 0, "xp_kills": 0, "looted": 0,
            "hits_lost": int(_num(row.get("hits_lost"))), "casts": int(_num(row.get("casts"))),
            "heals": int(_num(row.get("heals"))), "potions": int(_num(row.get("potions"))),
            "events": {}}


def _visit_rates(v):
    d = v["duration_s"]
    v["kills_per_hour"] = _rate(v["kills"], d)
    v["gold_per_hour"] = _rate(v["gold"], d)
    v["xp_per_hour"] = _rate(v["xp"], d)


def hunt_rolling(visits: list[dict], window_s: float = ROLLING_WINDOW_S) -> list[dict]:
    """One point per timed visit, at its t_end: kills/gold/xp per hour over the visits
    that ended within the last `window_s` (active time only), and cumulative."""
    timed = sorted((v for v in visits if v["duration_s"] and v["t_end"] is not None), key=lambda v: v["t_end"])
    out, cum, cum_s = [], {"kills": 0, "gold": 0, "xp": 0}, 0.0
    for i, v in enumerate(timed):
        cum_s += v["duration_s"]
        win = [u for u in timed[:i + 1] if u["t_end"] > v["t_end"] - window_s]
        win_s = sum(u["duration_s"] for u in win)
        p = {"t": v["t_end"], "n": v["n"], "window_visits": len(win)}
        for k in cum:
            cum[k] += v[k]
            p[f"{k}_per_hour"] = _rate(sum(u[k] for u in win), win_s)
            p[f"cum_{k}_per_hour"] = _rate(cum[k], cum_s)
        out.append(p)
    return out


def compute_hunt(episodes: list[dict], events: list[dict], since: float = 0.0, utc_offset_s: int = 0,
                 window_s: float = ROLLING_WINDOW_S, until: float | None = None) -> dict:
    """Pure core of the hunt dashboard. episodes: loop_hunt visit rows; events:
    job_events dicts of the hunt job.

    Kills, gold and XP come from the kill/loot events (written as they happen, so a
    run that ends without its visit row still counts); a visit's own figures are the
    events inside its [t_start, t_end]. Rates are the in-visit figures over active
    time (the sum of visit durations). XP: loot_xp(); a kill that was never looted has
    unknown XP (xp_unknown_kills), never guessed. A loot counts for the monster its
    data.name names, else the kill whose serial is data.mob, else (loot rows before
    2026-10-02 carry neither) the latest earlier kill no loot claimed yet. Banked gold
    (banked, deposits): banked_gold() of the bank/dropoff events in the range, which
    happen at home between visits; banked_per_active_hour is it over the same active time."""
    since = float(since)
    rows = [r for r in episodes if isinstance(r, dict) and in_range(r.get("t_start"), since, until)]
    rows.sort(key=lambda r: _num(r.get("t_start"), 0))
    visits = [_visit_row(i, r) for i, r in enumerate(rows)]
    evs = sorted(({**e, "data": e.get("data") if isinstance(e.get("data"), dict) else {}}
                  for e in events if in_range(_num(e.get("t"), 0), since, until)),
                 key=lambda e: (e["t"], e.get("id") or 0))

    totals, days, monsters = _hunt_blank(), {}, {}
    for v in visits:
        _hunt_add_visit(totals, v)
        if v["t_start"] is not None:
            _hunt_add_visit(days.setdefault(_day(v["t_start"], utc_offset_s), _hunt_blank()), v)
    in_visits = {"kills": 0, "gold": 0, "xp": 0}
    unclaimed = []                           # (serial, name) of kills no loot claimed yet
    for e in evs:
        _hunt_add_event(totals, e)
        _hunt_add_event(days.setdefault(_day(e["t"], utc_offset_s), _hunt_blank()), e)
        kind, data = e["kind"], e["data"]
        if kind == "kill":
            name = str(data.get("name") or "unknown")
            unclaimed.append((data.get("serial"), name))
            monsters.setdefault(name, {"kills": 0, "looted": 0, "gold": 0, "xp": 0, "xp_kills": 0})["kills"] += 1
        elif kind == "loot":
            mob, name = data.get("mob"), data.get("name")
            if mob is not None:
                claim = next((i for i in range(len(unclaimed) - 1, -1, -1) if unclaimed[i][0] == mob), None)
            else:
                claim = len(unclaimed) - 1 if unclaimed and not name else None
            if claim is not None:
                claimed = unclaimed.pop(claim)[1]
                name = name or claimed
            m = monsters.setdefault(str(name or "unknown"), {"kills": 0, "looted": 0, "gold": 0, "xp": 0, "xp_kills": 0})
            m["looted"] += 1
            m["gold"] += int(_num(data.get("gold")))
            xp = loot_xp(data)
            if xp is not None:
                m["xp"] += xp
                m["xp_kills"] += 1
        for v in visits:
            if v["t_start"] is None or v["t_end"] is None or not v["t_start"] <= e["t"] <= v["t_end"]:
                continue
            if kind == "kill":
                v["kills"] += 1
                in_visits["kills"] += 1
            elif kind == "loot":
                v["looted"] += 1
                v["gold"] += int(_num(data.get("gold")))
                in_visits["gold"] += int(_num(data.get("gold")))
                xp = loot_xp(data)
                if xp is not None:
                    v["xp"] += xp
                    v["xp_kills"] += 1
                    in_visits["xp"] += xp
            else:
                v["events"][kind] = v["events"].get(kind, 0) + 1
            break
    for v in visits:
        _visit_rates(v)
    _hunt_finish(totals)
    totals["outside_visits"] = {k: totals[k] - in_visits[k] for k in in_visits}
    for k in in_visits:
        totals[f"{k}_per_hour"] = _rate(in_visits[k], totals["active_s"])
    stamps = [t for v in visits for t in (v["t_start"], v["t_end"]) if t is not None] + [e["t"] for e in evs]
    totals["first_t"] = min(stamps) if stamps else None
    totals["last_t"] = max(stamps) if stamps else None

    day_rows = []
    for d, a in sorted(days.items()):
        _hunt_finish(a)
        day_rows.append({"day": d, **a})
    monster_rows = [{"name": name, **m, "gold_per_kill": _ratio(m["gold"], m["looted"]),
                     "xp_per_kill": _ratio(m["xp"], m["xp_kills"])}
                    for name, m in sorted(monsters.items(), key=lambda kv: (-kv[1]["kills"], kv[0]))]
    return {
        "job": "hunt", "since": since, "until": until, "utc_offset_s": utc_offset_s, "window_s": window_s,
        "visits": visits,
        "totals": totals,
        "days": day_rows,
        "rolling": hunt_rolling(visits, window_s),
        "monsters": monster_rows,
        "events": timeline(evs, HUNT_PER_KILL_KINDS),
    }


# ------------------------------------------------------------------ mining
MINING_PER_STAND_KINDS = ("stand", "smelt")   # folded into the legs' figures, not the timeline
# A gap between two legs this short is the overseer starting the next run (11-86 s live on 2026-10-20) and counts as
# active time; a break, a stop or a death's downtime is longer and doesn't
ACTIVE_GAP_S = 120.0
DEFAULT_METAL = "iron"   # what a leg row without ingots_by_metal / stored_by_metal counts as


def _mine_blank():
    return {"legs": 0, "stored": 0, "hopped": 0, "aborted": 0, "field_s": 0.0, "timed_ore": 0, "ore": 0,
            "ingots_made": 0, "ingots_stored": 0, "attempts": 0, "successes": 0, "doubles": 0, "smelts": 0, "dry": 0,
            "deaths": 0, "sent_home": 0, "value_gp": None, "made_value_gp": None, "value_unpriced_ingots": 0,
            "made_unpriced_ingots": 0, "timed_made_gp": 0.0}


def _add_gp(a, b):
    return a if b is None else round((a or 0) + b, 2)


def _mine_add(agg, leg):
    agg["legs"] += 1
    if leg["outcome"] in ("stored", "hopped", "aborted"):
        agg[leg["outcome"]] += 1
    for k in ("ore", "ingots_made", "ingots_stored", "attempts", "successes", "doubles", "smelts",
              "value_unpriced_ingots", "made_unpriced_ingots"):
        agg[k] += leg[k]
    agg["value_gp"] = _add_gp(agg["value_gp"], leg["value_gp"])
    agg["made_value_gp"] = _add_gp(agg["made_value_gp"], leg["made_value_gp"])
    if leg["field_s"] is not None:
        agg["field_s"] += leg["field_s"]
        agg["timed_ore"] += leg["ore"]
        agg["timed_made_gp"] += leg["made_value_gp"] or 0
    agg["dry"] += leg["dry"]
    agg["deaths"] += leg["died"]
    agg["sent_home"] += leg["sent_home"]


def _mine_finish(agg):
    """Rates: ore and gold (of the ingots made) per field hour over the legs with field time
    (timed_ore, timed_made_gp), the digs' success rate."""
    agg["field_s"] = round(agg["field_s"], 1)
    agg["field_hours"] = round(agg["field_s"] / 3600.0, 3)
    agg["ore_per_hour"] = _rate(agg.pop("timed_ore"), agg["field_s"])
    timed_gp = agg.pop("timed_made_gp")
    agg["gp_per_field_hour"] = _rate(timed_gp, agg["field_s"]) if agg["made_value_gp"] is not None else None
    agg["success_rate"] = _ratio(agg["successes"], agg["attempts"])
    return agg


def _active_s(legs) -> float:
    """The job's active time over `legs`: the legs' own time (t_start to t_end) plus each gap between one leg's
    end and the next one's start of at most ACTIVE_GAP_S. Overlaps count once."""
    total, prev = 0.0, None
    for a, b in sorted((leg["t_start"], leg["t_end"]) for leg in legs
                       if leg["t_start"] is not None and leg["t_end"] is not None):
        if prev is not None:
            if 0 < a - prev <= ACTIVE_GAP_S:
                total += a - prev
            a = max(a, prev)
        total += max(0.0, b - a)
        prev = b if prev is None else max(prev, b)
    return total


def _metals(row, by_key, total_key) -> dict:
    """{metal: ingots} from the leg's by-metal field, else its total counted wholly as iron
    (rows before the by-metal fields)."""
    by = row.get(by_key)
    if isinstance(by, dict):
        return {str(k): int(_num(v)) for k, v in by.items() if int(_num(v))}
    n = int(_num(row.get(total_key)))
    return {DEFAULT_METAL: n} if n else {}


def _value(metals, ingots, t_at, used):
    """(gp, None when nothing could be priced; unpriced ingots); `used` gets each metal's price."""
    value, unpriced = None, 0
    for name, n in metals.items():
        p = used[name] = price_at(ingots, None, name, t_at)
        if p is None:
            unpriced += n
        else:
            value = round((value or 0) + p["gp"] * n, 2)
    return value, unpriced


def _leg_row(i, row, ingots=None, deaths=()):
    import mining_opt
    t0, t1 = row.get("t_start"), row.get("t_end")
    obs = mining_opt.trip_obs(row, deaths)
    field_s = round(obs["field_h"] * 3600.0, 1) if obs is not None else None
    carried = row.get("carried_end") if isinstance(row.get("carried_end"), dict) else {}
    ore = int(_num(row.get("ore")))
    why = row.get("why") or ""
    t_at = _num(t1, None) if _num(t1, None) is not None else _num(t0, None)
    made, stored = _metals(row, "ingots_by_metal", "ingots_made"), _metals(row, "stored_by_metal", "stockpiled")
    used = {}
    value, unpriced = _value(stored, ingots, t_at, used)
    made_value, made_unpriced = _value(made, ingots, t_at, used)
    return {"n": i + 1, "trip": row.get("trip"), "leg": row.get("leg"), "t_start": t0, "t_end": t1,
            "duration_s": round(t1 - t0, 1) if _num(t0, None) is not None and _num(t1, None) is not None else None,
            "spot": row.get("spot"), "outcome": row.get("outcome"), "why": row.get("why"),
            "ore": ore, "ingots_made": int(_num(row.get("ingots_made"))), "ingots_stored": int(_num(row.get("stockpiled"))),
            "metals_made": made, "metals_stored": stored,
            "value_gp": value, "made_value_gp": made_value, "value_unpriced_ingots": unpriced,
            "made_unpriced_ingots": made_unpriced, "ingot_prices": used,
            "smelts": int(_num(row.get("smelts"))),
            "attempts": int(_num(row.get("attempts"))), "successes": int(_num(row.get("successes"))),
            "doubles": int(_num(row.get("doubles"))),
            "field_s": field_s, "ore_per_hour": _rate(ore, field_s),
            "dry": bool(row.get("dry")), "time_up": bool(row.get("time_up")),
            "creature_blocked": bool(row.get("creature_blocked")),
            "died": obs["died"] if obs is not None else why.startswith("died"),
            "sent_home": bool(obs and obs["sent_home"]),
            "ingots_carried": _num(carried.get("ingots"), None),
            "events": {}}


def compute_mining(episodes: list[dict], events: list[dict], since: float = 0.0, utc_offset_s: int = 0,
                   window_s: float = ROLLING_WINDOW_S, until: float | None = None, ingots: dict | None = None) -> dict:
    """Pure core of the mining dashboard. episodes: loop_mining leg rows (one per leg, loop
    `mining`); events: job_events dicts of the mining job.

    Field time is mining_opt.trip_obs's (the harvest phase less walk_out_s and lockout_s, so
    the planner and the dashboard agree); a leg without t_start/t_end has none and stays out
    of the rates. Deaths and sent-home threats are trip_obs's too, read off each leg's why and the
    `death` events among `events` (a death within a leg or DEATH_SLACK_S after it).
    At each trip's end the runner drops the ingots into the room's Resource Stockpile (its Restock
    with the backpack), recorded as the leg's `stockpiled` (`ingots_stored`; 0 when absent). Stand and smelt
    events count per leg; the rest are the timeline. `open_leg` sums the stand and smelt events after the newest
    leg's end: the leg in progress while a run is going (its row is written when it ends).

    Gold: `ingots` is price_series(..., "ingot:") of the store's price history. Each leg values its
    ingots per metal (`ingots_by_metal` / `stored_by_metal`; rows before those fields count their
    `ingots_made` / `stockpiled` wholly as iron) at the newest ingot:<metal> row at or before its
    end (t_start when it has none; before the first row the first row): `value_gp` the ingots
    stored, `made_value_gp` the ingots made, null when nothing could be priced. Metals without
    any row are never guessed: counted in `value_unpriced_ingots` (stored) and
    `made_unpriced_ingots`. `gp_per_field_hour` is the made value over field time. totals.active_s is the
    job's active time (_active_s: the legs and the short gaps between them) and `gp_per_active_hour` the
    stored value over it (what reached the stockpile: a lost load never does). totals.metals: per metal the
    ingots made and stored, the price now (newest row) and the gp at the legs' own prices."""
    since = float(since)
    rows = [r for r in episodes if isinstance(r, dict) and in_range(r.get("t_start"), since, until)]
    rows.sort(key=lambda r: _num(r.get("t_start"), 0))
    deaths = [_num(e.get("t"), 0) for e in events if e.get("kind") == "death"]
    legs = [_leg_row(i, r, ingots, deaths) for i, r in enumerate(rows)]
    evs = sorted(({**e, "data": e.get("data") if isinstance(e.get("data"), dict) else {}}
                  for e in events if in_range(_num(e.get("t"), 0), since, until)),
                 key=lambda e: (e["t"], e.get("id") or 0))

    totals, days, spots = _mine_blank(), {}, {}
    for leg in legs:
        _mine_add(totals, leg)
        if leg["t_start"] is not None:
            _mine_add(days.setdefault(_day(leg["t_start"], utc_offset_s), _mine_blank()), leg)
        s = spots.setdefault(leg["spot"] or "?", {**_mine_blank(), "last_t": None})
        _mine_add(s, leg)
        last = leg["t_end"] if leg["t_end"] is not None else leg["t_start"]
        if last is not None and (s["last_t"] is None or last > s["last_t"]):
            s["last_t"] = last
    stands = 0
    for e in evs:
        stands += e["kind"] == "stand"
        for leg in legs:
            if leg["t_start"] is not None and leg["t_end"] is not None and leg["t_start"] <= e["t"] <= leg["t_end"]:
                leg["events"][e["kind"]] = leg["events"].get(e["kind"], 0) + 1
                break
    _mine_finish(totals)
    totals["stands"] = stands
    totals["active_s"] = round(_active_s(legs), 1)
    totals["gp_per_active_hour"] = (_rate(totals["value_gp"], totals["active_s"])
                                    if totals["value_gp"] is not None else None)
    stamps = [t for leg in legs for t in (leg["t_start"], leg["t_end"]) if t is not None] + [e["t"] for e in evs]
    totals["first_t"] = min(stamps) if stamps else None
    totals["last_t"] = max(stamps) if stamps else None
    totals["metals"] = _metal_rows(legs, ingots)
    last_end = max((t for leg in legs if (t := _num(leg["t_end"], None)) is not None), default=None)
    tail = [e for e in evs if e["kind"] in MINING_PER_STAND_KINDS and (last_end is None or e["t"] > last_end)]
    smelted = [e["data"] for e in tail if e["kind"] == "smelt" and e["data"].get("ok") is not False]
    return {
        "job": "mining", "since": since, "until": until, "utc_offset_s": utc_offset_s, "window_s": window_s,
        "legs": legs,
        "totals": totals,
        "days": [{"day": d, **_mine_finish(a)} for d, a in sorted(days.items())],
        "spots": [{"spot": sid, **_mine_finish(a)}
                  for sid, a in sorted(spots.items(), key=lambda kv: (-kv[1]["ore"], kv[0]))],
        "open_leg": {"since": last_end, "stands": sum(e["kind"] == "stand" for e in tail),
                     "smelts": len(smelted), "ingots_made": int(sum(_num(d.get("ingots")) for d in smelted))},
        "events": timeline(evs, MINING_PER_STAND_KINDS),
    }


def _metal_rows(legs, ingots) -> list[dict]:
    """Per metal (made or stored in the legs, or with a price row), most made first: ingots made and
    stored, the price now (newest row) with its time and source, and the gp of the ingots made and
    stored at each leg's own price."""
    out = {}
    for leg in legs:
        for key, gp_key, metals in (("made", "made_gp", leg["metals_made"]), ("stored", "stored_gp", leg["metals_stored"])):
            for name, n in metals.items():
                r = out.setdefault(name, {"made": 0, "stored": 0, "made_gp": None, "stored_gp": None})
                r[key] += n
                p = leg["ingot_prices"].get(name)
                if p is not None:
                    r[gp_key] = round((r[gp_key] or 0) + p["gp"] * n, 2)
    for name in ingots or {}:
        out.setdefault(name, {"made": 0, "stored": 0, "made_gp": None, "stored_gp": None})
    rows = []
    for name, r in out.items():
        now = price_at(ingots, None, name, float("inf"))
        rows.append({"name": name, **r, "price_gp": now and now["gp"], "price_t": now and now["t"],
                     "price_source": now and now["source"]})
    return sorted(rows, key=lambda r: (-r["made"], -r["stored"], r["name"]))


# ------------------------------------------------------------------ fishing
def _fishing_outcome(end_reason) -> str:
    """Canonical outcome label for a fishing voyage's end_reason."""
    if not isinstance(end_reason, str) or not end_reason.strip():
        return "unknown"
    r = end_reason.strip()
    if r.lower().startswith("abort"):
        return "aborted"
    return r


def _fishing_blank():
    return {"voyages": 0, "active_s": 0.0, "spots": 0, "serpents": 0, "kills": 0,
            "special_nets": 0, "crates": 0, "castaways": 0, "evasions": 0,
            "repairs": 0, "net_breaks": 0, "stalls": 0, "exotic_cut": 0,
            "deaths": 0, "outcomes": {}}


def _fishing_add_voyage(agg, v):
    agg["voyages"] += 1
    agg["active_s"] += v["duration_s"] or 0.0
    for k in ("spots", "serpents", "kills", "special_nets", "crates", "castaways",
              "evasions", "repairs", "net_breaks", "stalls", "exotic_cut"):
        agg[k] += v[k]
    out = v["outcome"]
    agg["outcomes"][out] = agg["outcomes"].get(out, 0) + 1


def _fishing_finish(agg):
    agg["active_s"] = round(agg["active_s"], 1)
    agg["nets_per_hour"] = _rate(agg["special_nets"], agg["active_s"])
    agg["spots_per_hour"] = _rate(agg["spots"], agg["active_s"])
    agg["serpents_per_hour"] = _rate(agg["serpents"], agg["active_s"])
    return agg


def _voyage_row(i, row):
    t0, t1 = row.get("t_start"), row.get("t_end")
    if _num(t0, None) is not None and _num(t1, None) is not None:
        duration = round(max(0.0, t1 - t0), 1)
    else:
        raw_d = _num(row.get("duration_s"), None)
        duration = round(max(0.0, float(raw_d)), 1) if raw_d is not None else None
    spots = int(_num(row.get("spots")))
    serpents = int(_num(row.get("serpents")))
    special_nets = int(_num(row.get("special_nets")))
    end_reason = row.get("end_reason")
    return {
        "n": i + 1,
        "t_start": t0,
        "t_end": t1,
        "duration_s": duration,
        "ship": row.get("ship"),
        "launch_dock": row.get("launch_dock"),
        "end_reason": end_reason,
        "outcome": _fishing_outcome(end_reason),
        "spots": spots,
        "serpents": serpents,
        "kills": int(_num(row.get("kills"))),
        "special_nets": special_nets,
        "crates": int(_num(row.get("crates"))),
        "castaways": int(_num(row.get("castaways"))),
        "evasions": int(_num(row.get("evasions"))),
        "repairs": int(_num(row.get("repairs"))),
        "net_breaks": int(_num(row.get("net_breaks"))),
        "stalls": int(_num(row.get("stalls"))),
        "exotic_cut": int(_num(row.get("exotic_cut"))),
        "nets_per_hour": _rate(special_nets, duration),
        "spots_per_hour": _rate(spots, duration),
        "serpents_per_hour": _rate(serpents, duration),
        "events": {},
    }


def fishing_rolling(voyages: list[dict], window_s: float = ROLLING_WINDOW_S) -> list[dict]:
    """One point per timed voyage, at its t_end: special nets/hr and spots/hr over
    the voyages that ended within the last `window_s` (active time only), and cumulative."""
    timed = sorted((v for v in voyages if v["duration_s"] and v["t_end"] is not None), key=lambda v: v["t_end"])
    out, cum_nets, cum_spots, cum_s = [], 0, 0, 0.0
    for i, v in enumerate(timed):
        cum_nets += v["special_nets"]
        cum_spots += v["spots"]
        cum_s += v["duration_s"]
        win = [u for u in timed[:i + 1] if u["t_end"] > v["t_end"] - window_s]
        win_s = sum(u["duration_s"] for u in win)
        out.append({
            "t": v["t_end"],
            "n": v["n"],
            "window_voyages": len(win),
            "nets_per_hour": _rate(sum(u["special_nets"] for u in win), win_s),
            "cum_nets_per_hour": _rate(cum_nets, cum_s),
            "spots_per_hour": _rate(sum(u["spots"] for u in win), win_s),
            "cum_spots_per_hour": _rate(cum_spots, cum_s),
        })
    return out


def compute_fishing(episodes: list[dict], events: list[dict], since: float = 0.0, utc_offset_s: int = 0,
                    window_s: float = ROLLING_WINDOW_S, until: float | None = None) -> dict:
    """Pure core of the fishing dashboard. episodes: loop_fishing voyage rows; events:
    job_events dicts of the fishing job (shipping_crate, player_ship_evade, castaway_rescued, ...)."""
    since = float(since)
    rows = [r for r in episodes if isinstance(r, dict) and in_range(r.get("t_start"), since, until)]
    rows.sort(key=lambda r: _num(r.get("t_start"), 0))
    voyages = [_voyage_row(i, r) for i, r in enumerate(rows)]
    evs = sorted(({**e, "data": e.get("data") if isinstance(e.get("data"), dict) else {}}
                  for e in events if in_range(_num(e.get("t"), 0), since, until)),
                 key=lambda e: (e["t"], e.get("id") or 0))

    totals, docks, days = _fishing_blank(), {}, {}
    for v in voyages:
        _fishing_add_voyage(totals, v)
        dock_key = v["launch_dock"] or "unknown"
        d_agg = docks.setdefault(dock_key, {
            "dock": dock_key, "voyages": 0, "active_s": 0.0, "spots": 0, "serpents": 0,
            "kills": 0, "special_nets": 0, "crates": 0, "evasions": 0,
        })
        d_agg["voyages"] += 1
        d_agg["active_s"] += v["duration_s"] or 0.0
        for k in ("spots", "serpents", "kills", "special_nets", "crates", "evasions"):
            d_agg[k] += v[k]
        if v["t_start"] is not None:
            day_key = _day(v["t_start"], utc_offset_s)
            day_agg = days.setdefault(day_key, {
                "day": day_key, "voyages": 0, "active_s": 0.0, "spots": 0, "serpents": 0,
                "kills": 0, "special_nets": 0, "crates": 0, "castaways": 0, "evasions": 0,
            })
            day_agg["voyages"] += 1
            day_agg["active_s"] += v["duration_s"] or 0.0
            for k in ("spots", "serpents", "kills", "special_nets", "crates", "castaways", "evasions"):
                day_agg[k] += v[k]

    timed = [(i, v) for i, v in enumerate(voyages) if v["t_start"] is not None and v["t_end"] is not None]
    timed.sort(key=lambda it: it[1]["t_start"])
    started, nxt = [], 0
    death_events = 0
    for e in evs:
        if e["kind"] == "death":
            death_events += 1
        while nxt < len(timed) and timed[nxt][1]["t_start"] <= e["t"]:
            heapq.heappush(started, timed[nxt])
            nxt += 1
        while started and started[0][1]["t_end"] < e["t"]:
            heapq.heappop(started)
        if started:
            ev_counts = started[0][1]["events"]
            ev_counts[e["kind"]] = ev_counts.get(e["kind"], 0) + 1

    totals["deaths"] = death_events + sum(
        1 for v in voyages if v["outcome"] == "dead" and v["events"].get("death", 0) == 0
    )
    _fishing_finish(totals)
    stamps = [t for v in voyages for t in (v["t_start"], v["t_end"]) if t is not None] + [e["t"] for e in evs]
    totals["first_t"] = min(stamps) if stamps else None
    totals["last_t"] = max(stamps) if stamps else None

    dock_rows = []
    for d in sorted(docks.values(), key=lambda x: (-x["special_nets"], -x["spots"], x["dock"])):
        d["active_s"] = round(d["active_s"], 1)
        d["nets_per_hour"] = _rate(d["special_nets"], d["active_s"])
        d["spots_per_hour"] = _rate(d["spots"], d["active_s"])
        dock_rows.append(d)

    day_rows = []
    for day_key in sorted(days):
        a = days[day_key]
        a["active_s"] = round(a["active_s"], 1)
        a["nets_per_hour"] = _rate(a["special_nets"], a["active_s"])
        a["spots_per_hour"] = _rate(a["spots"], a["active_s"])
        day_rows.append(a)

    return {
        "job": "fishing",
        "since": since,
        "until": until,
        "utc_offset_s": utc_offset_s,
        "window_s": window_s,
        "voyages": voyages,
        "totals": totals,
        "docks": dock_rows,
        "days": day_rows,
        "rolling": fishing_rolling(voyages, window_s),
        "events": timeline(evs),
    }


_DEFAULT = object()


def analytics(memory, job: str = "lumber", since: float = 0.0, until: float | None = None, woods=_DEFAULT,
              utc_offset_s: int = 0, window_s: float = ROLLING_WINDOW_S) -> dict:
    """Analytics from a harness.memory.Memory, or empty ones for memory None (no store
    yet), over [since, until) (until None = open-ended); the store reads are bounded
    by the range too (indexes episodes_loop_t, job_events_job_t, harvest_attempts_t).
    `hunt` gets compute_hunt(), `mining` compute_mining(), `fishing` compute_fishing(); every other job
    the trip analytics, logs valued from the store's board:<wood> price history. `woods`: a load_woods()
    dict, None for no fallback values, or default = harness/data/woods.json if present. Harvest
    outcomes come only for the lumber job (harvest_attempts has no job column).
    Lumber: the supplies priced from the store's prices (lumber_opt.supply_gp). The
    optimizer's plan is separate (lumber_plan, all history; the viz serves it on its own
    route because it takes seconds)."""
    since = float(since)
    # no t_start bound when since <= 0: rows without t_start stay in the unbounded range (in_range)
    episodes = memory.episodes(job, since if since > 0 else None, until) if memory is not None else []
    # the trip analytics count stands per trip and read nothing else of them
    bare = () if job in ("hunt", "mining", "fishing") else LUMBER_PER_STAND_KINDS
    events = memory.job_events(job, since, until, bare_kinds=bare) if memory is not None else []
    if job == "hunt":
        return compute_hunt(episodes, events, since, utc_offset_s, window_s, until)
    if job == "mining":
        ingots = price_series(memory.price_history("ingot:"), "ingot:") if memory is not None else None
        return compute_mining(episodes, events, since, utc_offset_s, window_s, until, ingots)
    if job == "fishing":
        return compute_fishing(episodes, events, since, utc_offset_s, window_s, until)
    if woods is _DEFAULT:
        woods = load_woods()
    attempts = harvest_rows(memory, since, until) if memory is not None and job == "lumber" else None
    boards = price_series(memory.price_history("board:"), "board:") if memory is not None else None
    out = compute(episodes, events, attempts, woods, job, since, utc_offset_s, window_s, boards, until)
    if job == "lumber":
        import lumber_opt
        prices = memory.prices() if memory is not None else {}
        gp = [lumber_opt.supply_gp(t["supplies"], prices) for t in out["trips"] if t["supplies"]]
        out["supplies"]["gp"] = round(sum(g for g, _ in gp), 1)
        out["supplies"]["unpriced"] = sum(u for _, u in gp)
    return out


def main(argv=None):
    import memory as memory_mod
    ap = argparse.ArgumentParser(description="job analytics from the harness memory store")
    ap.add_argument("--db", default=memory_mod.DEFAULT_DB)
    ap.add_argument("--job", default="lumber")
    ap.add_argument("--since", type=float, default=0.0)
    ap.add_argument("--until", type=float, default=None)
    a = ap.parse_args(argv)
    m = memory_mod.Memory(a.db)
    try:
        out = analytics(m, a.job, a.since, a.until, utc_offset_s=time.localtime().tm_gmtoff)
    finally:
        m.close()
    keys = {"hunt": ("totals", "days", "monsters"), "mining": ("totals", "days", "spots"),
            "fishing": ("totals", "days", "docks")}.get(
        a.job, ("totals", "days", "harvest"))
    print(json.dumps({k: out[k] for k in keys}, indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
