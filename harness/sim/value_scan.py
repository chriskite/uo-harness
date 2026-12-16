"""What each creature type pays for what it costs, per dungeon level, from the memory store (read-only): the scan of
docs/NIGHTLY_TODO.md "most-gold-an-hour".

python harness/sim/value_scan.py --scenario mausoleum [--level 3] [--since 2026-10-15] [--until 2026-12-16]
    [--db harness/data/harness.db] [--json OUT]

Every kill of the hunt runner (`hunt` job event `kill`, one a serial) whose tile lies on a level of the scenario's
dungeon (dungeon_day.place_of) is joined by its serial to its `fight` events (fight seconds of the kill's fight, hits
lost in every fight with it, the crawl's `zone`) and its `loot` events (`mob`): the gold and the items taken. A kill
whose corpse was refused (another's kill: the runner took its credit back) is left out and counted as `refused`. An
item is valued at its `loot:<name>` price (hunt_return.price): the name the client showed (the store's `names`
events, by the item's serial), else its tiledata name; a blank scroll the runner took was a hued one
(combat.worth_looting takes no plain one), an arcane scroll. Unpriced items count 0 and are listed.

Per type: kills, gold and item value a kill, the items' share, fight seconds (mean of the timed kills), hits lost a
kill, value a fight minute, value an hour by the crawl's seek cost (fight_s + crawl.SEEK_KILL_S, the route's steps
aside), gold only and full; Logan's deaths and the pets' deaths it took part in: a fight with it spanning the death
(or ended DEATH_LINK_S before it) or, for Logan, a hostile monster of its type in the death's threats. Types with
fewer than COUNTED kills are `thin`. The counted types are ranked by gold-only and by full value an hour side by side,
and by the `pooled` value: the type's gold and small items with the level's big drops a kill (BIG_GP) for its own.
Per zone (the crawl's `zone` of the kill's fight): the visit rows' minutes, kills, value, hits lost.
Per level (the hunt visit rows whose spot lies on it): hours, gold, items (the drop-off's `carried.items_gp` after
the visit, priced live by the client's names; and the loot events' as this scan prices them), deaths (Logan's, PK and
monster) and pet deaths an hour.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import datetime
import json
import os
import sqlite3
import sys

REPO = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(REPO, "harness"))
import aggro  # noqa: E402
import combat  # noqa: E402
import dungeon_day  # noqa: E402
import hunt_return  # noqa: E402
from crawl import BIG_GP, SEEK_KILL_S  # noqa: E402
from memory import DEFAULT_DB  # noqa: E402

COUNTED = 30            # a type's row counts with this many kills (the TODO item's Decide)
DEATH_LINK_S = 30.0     # a fight spanning a death, or ended this long before it, took part in it (the death event
#                         comes when the ghost body shows: the fights end 1-30 s before it, the store 2026-10-15..12-13)
RARE_GP = 100_000       # a big drop (crawl.BIG_GP) this dear is a jackpot (the redline bottle, 399,999): left out of the
#                         pool, listed
DEATH_SAME_S = 60.0     # Logan's death events this close are one death (the runner logs a ghost body twice)
PET_SAME_S = 30.0       # a pet's 0xAF deaths this close are one (several captures of one moment)
DROPOFF_AFTER_S = 180.0  # a drop-off this soon after a visit's end carried that visit's loot


def epoch(s: str | None) -> float | None:
    """A local date or date-time (2026-12-15, 2026-12-15T04:00) as epoch seconds."""
    return None if s is None else datetime.datetime.fromisoformat(s).timestamp()


def _rows(con, sql, args=()):
    return [(*r[:-1], json.loads(r[-1])) for r in con.execute(sql, args)]


def _dedupe(ts: list[float], gap: float) -> list[float]:
    out = []
    for t in sorted(ts):
        if not out or t - out[-1] > gap:
            out.append(t)
    return out


def scan(con, scenario: str, level: str | None = None, since: float | None = None, until: float | None = None) -> dict:
    """The scan's result (module doc) from the store connection `con`: {scenario, since, until, levels: {level:
    {types, ranks, zones, live}}}."""
    since = hunt_return.LIVE_SINCE if since is None else since
    until = until if until is not None else float("inf")
    ev = collections.defaultdict(list)
    for t, kind, facet, x, y, d in _rows(con, "SELECT t, kind, facet, x, y, data FROM job_events WHERE job = 'hunt' "
                                         "AND kind IN ('kill', 'fight', 'loot', 'death', 'dropoff') AND t >= ? "
                                         "ORDER BY t, id", (since,)):
        if t < until:
            ev[kind].append({"t": t, "facet": facet, "x": x, "y": y, "d": d})

    def level_of(e):
        p = dungeon_day.place_of(e["x"], e["y"], e["facet"])
        return p[2] if p is not None and p[0] == scenario else None

    def wanted(lv):
        return lv is not None and (level is None or lv == level)

    # kills on the levels asked, one a serial
    kills = {}
    for e in ev["kill"]:
        s = e["d"].get("serial")
        lv = level_of(e)
        if s and s not in kills and wanted(lv):
            kills[s] = {"type": aggro.type_key(e["d"].get("name")), "level": lv, "t": e["t"]}
    fights = collections.defaultdict(list)       # serial -> its fight events
    for e in ev["fight"]:
        fights[e["d"].get("serial")].append(e)
    loots = collections.defaultdict(list)
    for e in ev["loot"]:
        if e["d"].get("mob"):
            loots[e["d"]["mob"]].append(e["d"])
    item_serials = {int(it["serial"], 16) for ls in loots.values() for d in ls for it in d.get("items") or []
                    if it.get("graphic") != f"0x{combat.GOLD_GRAPHIC:04X}" and isinstance(it.get("serial"), str)}
    names, prices = hunt_return.store_names(con, item_serials, since), hunt_return.store_prices(con)

    acc = collections.defaultdict(lambda: collections.defaultdict(lambda: {
        "kills": 0, "refused": 0, "gold": 0, "items_gp": 0.0, "timed": [], "hits": 0, "deaths": 0, "pk_deaths": 0,
        "pet_deaths": 0, "big_n": 0, "big_gp": 0.0, "rare_gp": 0.0, "rare": [], "unpriced": collections.Counter()}))
    zones = collections.defaultdict(lambda: collections.defaultdict(lambda: {
        "kills": 0, "gold": 0, "items_gp": 0.0, "hits": 0, "minutes": 0.0}))
    loot_items = collections.Counter()           # level -> item value of its loot events
    for s, k in kills.items():
        row = acc[k["level"]][k["type"]]
        ls = loots.get(s, [])
        if any(d.get("refused") for d in ls):
            row["refused"] += 1
            continue
        row["kills"] += 1
        gold = sum(d.get("gold") or 0 for d in ls)
        items = 0.0
        for d in ls:
            for it in d.get("items") or []:
                if it.get("graphic") == f"0x{combat.GOLD_GRAPHIC:04X}":
                    continue
                v, unpriced = hunt_return.loot_item_gp(it, names, prices)
                items += v
                each = v / (it.get("amount") or 1)
                if each >= RARE_GP:
                    row["rare_gp"] += v
                    row["rare"].append(round(v))
                elif each >= BIG_GP:
                    row["big_gp"] += v
                    row["big_n"] += it.get("amount") or 1
                if unpriced:
                    row["unpriced"][unpriced] += it.get("amount") or 1
        row["gold"] += gold
        row["items_gp"] += items
        loot_items[k["level"]] += items
        kf = [f for f in fights.get(s, []) if f["d"].get("outcome") == "kill"]
        if kf and kf[-1]["d"].get("fight_s") is not None:
            row["timed"].append(kf[-1]["d"]["fight_s"])
        z = next((f["d"]["zone"] for f in reversed(fights.get(s, [])) if f["d"].get("zone") is not None), None)
        zr = zones[k["level"]][z]
        zr["kills"] += 1
        zr["gold"] += gold
        zr["items_gp"] += items
    # hits lost: every fight with a type on the level, whatever its end
    fight_spans = []                              # (start, end, level, type) of the fights on the levels asked
    for fs in fights.values():
        for f in fs:
            lv = level_of(f)
            if not wanted(lv):
                continue
            ty = aggro.type_key(f["d"].get("name"))
            hits = f["d"].get("hits_lost") or 0
            if ty in acc[lv]:
                acc[lv][ty]["hits"] += hits
            if f["d"].get("zone") is not None or f["d"].get("mode") == "crawl":
                zones[lv][f["d"].get("zone")]["hits"] += hits
            fight_spans.append((f["t"] - (f["d"].get("fight_s") or 0.0), f["t"] + DEATH_LINK_S, lv, ty))

    def spanning(t):
        return {(lv, ty) for a, b, lv, ty in fight_spans if a <= t <= b}

    # Logan's deaths on the levels asked
    deaths = collections.defaultdict(list)       # level -> [(t, cause)]
    last = None
    for e in ev["death"]:
        if last is not None and e["t"] - last <= DEATH_SAME_S:
            continue
        last = e["t"]
        lv = level_of(e)
        if not wanted(lv):
            continue
        cause = e["d"].get("cause") or "unknown"
        deaths[lv].append((e["t"], cause))
        took = {ty for flv, ty in spanning(e["t"]) if flv == lv}
        took |= {aggro.type_key(a if isinstance(a, str) else a.get("name")) for a in e["d"].get("attackers") or []}
        took |= {aggro.type_key(h.get("name")) for h in ((e["d"].get("threats") or {}).get("threats") or [])
                 if h.get("hostile") and h.get("kind") == "monster"}
        for ty in took:
            acc[lv][ty]["deaths"] += 1
            if cause == "pk":
                acc[lv][ty]["pk_deaths"] += 1

    # the visits: minutes and zone minutes, gold, drop-offs, pet deaths
    visits = []
    pets = set()
    for t0, t1, d in _rows(con, "SELECT t_start, t_end, data FROM episodes WHERE loop = 'hunt' AND t_start >= ? "
                                "AND t_end IS NOT NULL ORDER BY t_start", (since,)):
        sp = d.get("spot")
        if t0 >= until or not sp:
            continue
        p = dungeon_day.place_of(sp[0], sp[1], d.get("facet", 0))
        lv = p[2] if p is not None and p[0] == scenario else None
        if not wanted(lv):
            continue
        visits.append((t0, t1, lv, d))
        pets |= {int(k, 16) for k in d.get("pets") or {}}
    pet_t = collections.defaultdict(list)
    if pets and visits:
        for t, d in con.execute("SELECT t, data FROM events WHERE ev = 'mobile_death' AND t BETWEEN ? AND ?",
                                (visits[0][0], visits[-1][1])):
            s = json.loads(d).get("serial")
            if s in pets:
                pet_t[s].append(t)
    pet_deaths = sorted(t for ts in pet_t.values() for t in _dedupe(ts, PET_SAME_S))
    drop_t = [e["t"] for e in ev["dropoff"]]
    live = collections.defaultdict(lambda: {"visits": 0, "hours": 0.0, "kills": 0, "gold": 0, "items_gp": 0,
                                            "deaths": 0, "pk_deaths": 0, "pet_deaths": 0})
    for t0, t1, lv, d in visits:
        r = live[lv]
        r["visits"] += 1
        r["hours"] += (t1 - t0) / 3600.0
        r["kills"] += d.get("kills") or 0
        r["gold"] += d.get("gold") or 0
        i = bisect.bisect_left(drop_t, t1)
        if i < len(drop_t) and drop_t[i] - t1 <= DROPOFF_AFTER_S:
            r["items_gp"] += (ev["dropoff"][i]["d"].get("carried") or {}).get("items_gp") or 0
        for (zk, zv) in ((d.get("crawl") or {}).get("zones") or {}).items():
            zones[lv][int(zk)]["minutes"] += (zv.get("s") or 0) / 60.0
        for t in pet_deaths[bisect.bisect_left(pet_deaths, t0):bisect.bisect_right(pet_deaths, t1)]:
            r["pet_deaths"] += 1
            for ty in {ty for flv, ty in spanning(t) if flv == lv}:
                acc[lv][ty]["pet_deaths"] += 1
    for lv, ds in deaths.items():
        live[lv]["deaths"] = len(ds)
        live[lv]["pk_deaths"] = sum(1 for _, c in ds if c == "pk")

    out = {"scenario": scenario, "level": level, "since": since, "until": None if until == float("inf") else until,
           "seek_kill_s": SEEK_KILL_S, "counted": COUNTED, "levels": {}}
    for lv in sorted(set(acc) | set(live) | set(zones), key=str):
        n = sum(r["kills"] for r in acc[lv].values())
        big = {"n": sum(r["big_n"] for r in acc[lv].values()), "gp": round(sum(r["big_gp"] for r in acc[lv].values())),
               "kills": n, "rare": sorted(v for r in acc[lv].values() for v in r["rare"])}
        big["per_kill"] = round(big["gp"] / n, 1) if n else 0.0
        big["chi2"], big["df"] = _homogeneity(acc[lv])
        types = {ty: _type_row(r, big["per_kill"]) for ty, r in acc[lv].items() if r["kills"] or r["refused"]}
        lr = live[lv]
        if not types and not lr["visits"] and not lr["deaths"]:
            continue                       # a fight or two on a stair (level "other"), nothing to rank
        h = lr["hours"]
        lr.update({"hours": round(h, 2), "items_gp_loot": round(loot_items[lv]),
                   "gold_h": round(lr["gold"] / h) if h else None,
                   "value_h": round((lr["gold"] + lr["items_gp"]) / h) if h else None,
                   "items_share": round(lr["items_gp"] / (lr["gold"] + lr["items_gp"]), 3)
                   if lr["gold"] + lr["items_gp"] else None,
                   "deaths_h": round(lr["deaths"] / h, 3) if h else None,
                   "pet_deaths_h": round(lr["pet_deaths"] / h, 3) if h else None})
        out["levels"][lv] = {"types": types, "ranks": ranks(types), "big_drops": big, "zones": _zone_rows(zones[lv]),
                             "live": lr}
    return out


BIG_MIN_KILLS = 300     # a level with fewer kills draws its big drops from the whole dungeon's kills (loot_table)


def loot_table(con, scenario: str, since: float | None = None, until: float | None = None) -> dict:
    """The simulator's corpse items (World._loot, docs/SIM.md "Loot items on the corpses") from the runner's kills in
    the store: per level of `scenario`, per type with COUNTED+ kills on it (else on the whole dungeon: its kills on
    every level), the items under BIG_GP a piece its kills gave, each {name (the client's, else None: tiledata's),
    graphic, hue, gp (a piece, hunt_return.price now), p (the share of its kills that gave it), amount (the mean when
    it did)}; `pool`: the same over every kill of the level (a thin or never-killed type's); `big`: the big drops over
    every kill of the level (BIG_GP: a chance a kill alike for every type), but the jackpots (RARE_GP: one 399,999 gp
    bottle in 5,020 Maus 3 kills would swing a batch's value by a tenth); a level with fewer than BIG_MIN_KILLS kills
    takes its pool and big drops from the whole dungeon's."""
    since = hunt_return.LIVE_SINCE if since is None else since
    until = until if until is not None else float("inf")
    kills = {}
    for t, facet, x, y, d in _rows(con, "SELECT t, facet, x, y, data FROM job_events WHERE job = 'hunt' AND kind = "
                                        "'kill' AND t >= ? ORDER BY t, id", (since,)):
        p = dungeon_day.place_of(x, y, facet)
        if t < until and p is not None and p[0] == scenario and p[2] not in (None, "other") \
                and d.get("serial") and d["serial"] not in kills:
            kills[d["serial"]] = (p[2], aggro.type_key(d.get("name")))
    loots = collections.defaultdict(list)
    for t, d in _rows(con, "SELECT t, data FROM job_events WHERE job = 'hunt' AND kind = 'loot' AND t >= ?", (since,)):
        if t < until and d.get("mob") in kills:
            loots[d["mob"]].append(d)
    gold_g = f"0x{combat.GOLD_GRAPHIC:04X}"
    need = {int(it["serial"], 16) for ls in loots.values() for d in ls for it in d.get("items") or ()
            if not it.get("name") and it.get("graphic") != gold_g and isinstance(it.get("serial"), str)}
    names, prices = hunt_return.store_names(con, need, since), hunt_return.store_prices(con)
    # level -> type -> kills, and (level, type) -> item key -> [kills with it, amount]
    n = collections.defaultdict(collections.Counter)
    got = collections.defaultdict(lambda: collections.defaultdict(lambda: [0, 0]))
    shown = {}
    for s, (lv, ty) in kills.items():
        ls = loots.get(s, [])
        if any(d.get("refused") for d in ls):
            continue
        n[lv][ty] += 1
        for d in ls:
            for it in d.get("items") or ():
                gp, _ = hunt_return.loot_item_gp(it, names, prices)
                if it.get("graphic") == gold_g or not gp:
                    continue
                g = int(it["graphic"], 16)
                sr = it.get("serial")
                client = it.get("name") or names.get(int(sr, 16) if isinstance(sr, str) else sr)
                x = {"graphic": g, **({"name": client} if client else {})}
                key = (hunt_return.loot_name(x), g)
                amount = it.get("amount") or 1
                shown[key] = (key[0] if client else None, 1 if g in combat.BLANK_SCROLL_GRAPHICS else 0,
                              round(gp / amount))
                row = got[(lv, ty)][key]
                row[0] += 1
                row[1] += amount

    def rows(pairs, kills_n, big):
        acc = collections.defaultdict(lambda: [0, 0])
        for pair in pairs:
            for key, (k, a) in got[pair].items():
                if (shown[key][2] >= BIG_GP) == big and shown[key][2] < RARE_GP:
                    acc[key][0] += k
                    acc[key][1] += a
        return sorted(({"name": shown[key][0], "graphic": key[1], "hue": shown[key][1], "gp": shown[key][2],
                        "p": round(k / kills_n, 5), "amount": round(a / k, 2)} for key, (k, a) in acc.items()),
                      key=lambda r: (-r["p"], r["graphic"]))
    every = [(lv, ty) for lv in n for ty in n[lv]]
    all_n = sum(sum(c.values()) for c in n.values())
    out = {"scenario": scenario, "since": since, "until": None if until == float("inf") else until,
           "counted": COUNTED, "big_gp": BIG_GP, "levels": {}}
    by_type = collections.Counter()
    for c in n.values():
        by_type.update(c)
    for lv in sorted(n, key=str):
        lv_n = sum(n[lv].values())
        mine = [(lv, ty) for ty in n[lv]] if lv_n >= BIG_MIN_KILLS else every
        mine_n = lv_n if lv_n >= BIG_MIN_KILLS else all_n
        types = {}
        for ty in sorted(by_type):
            if n[lv][ty] >= COUNTED:
                types[ty] = {"kills": n[lv][ty], "from": "level", "items": rows([(lv, ty)], n[lv][ty], False)}
            elif by_type[ty] >= COUNTED:
                types[ty] = {"kills": by_type[ty], "from": "dungeon",
                             "items": rows([(v, ty) for v in n if n[v][ty]], by_type[ty], False)}
        out["levels"][lv] = {"kills": lv_n, "from": "level" if lv_n >= BIG_MIN_KILLS else "dungeon",
                             "pool": rows(mine, mine_n, False), "big": rows(mine, mine_n, True), "types": types}
    return out


def _homogeneity(rows: dict) -> tuple[float | None, int]:
    """(Pearson chi-square, degrees of freedom) of the big drops' chance a kill being one for every counted type: a
    value near the df says the types differ no more than chance makes them."""
    cs = [(r["big_n"], r["kills"]) for r in rows.values() if r["kills"] >= COUNTED]
    b, n = sum(c[0] for c in cs), sum(c[1] for c in cs)
    if len(cs) < 2 or not b or b == n:
        return None, max(0, len(cs) - 1)
    p = b / n
    return round(sum((bi - ni * p) ** 2 / (ni * p * (1 - p)) for bi, ni in cs), 1), len(cs) - 1


def _type_row(r: dict, big_kill: float) -> dict:
    k = r["kills"]
    fight_s = sum(r["timed"]) / len(r["timed"]) if r["timed"] else None
    value = r["gold"] + r["items_gp"]
    row = {"kills": k, "refused": r["refused"], "thin": k < COUNTED, "gold": r["gold"],
           "items_gp": round(r["items_gp"]), "gold_kill": round(r["gold"] / k, 1) if k else None,
           "items_kill": round(r["items_gp"] / k, 1) if k else None,
           "items_share": round(r["items_gp"] / value, 3) if value else None,
           "fight_s": round(fight_s, 1) if fight_s is not None else None, "timed": len(r["timed"]),
           "hits_kill": round(r["hits"] / k, 1) if k else None,
           "value_fight_min": round(value / k * 60 / fight_s) if k and fight_s else None,
           "big_n": r["big_n"], "big_gp": round(r["big_gp"]), "rare": r["rare"],
           "value_kill_pooled": None, "items_share_pooled": None,
           "gold_h": None, "value_h": None, "value_h_pooled": None, "deaths": r["deaths"], "pk_deaths": r["pk_deaths"],
           "pet_deaths": r["pet_deaths"], "unpriced": dict(r["unpriced"].most_common())}
    if k:
        # the type's own small items, the level's big drops a kill (BIG_GP), no jackpot
        small = r["items_gp"] - r["big_gp"] - r["rare_gp"]
        pooled = (r["gold"] + small) / k + big_kill
        row["value_kill_pooled"] = round(pooled, 1)
        row["items_share_pooled"] = round((small / k + big_kill) / pooled, 3) if pooled else None
    if k and fight_s is not None:
        per_h = 3600.0 / (fight_s + SEEK_KILL_S)
        row["gold_h"] = round(r["gold"] / k * per_h)
        row["value_h"] = round(value / k * per_h)
        row["value_h_pooled"] = round(row["value_kill_pooled"] * per_h)
    return row


def ranks(types: dict) -> dict:
    """The counted types (COUNTED kills, a timed fight) by gold-only and by full value an hour, the types whose place
    differs, the pairs whose order the items swap, and the types whose items are 25 %+ of their value; the same with
    the level's big drops pooled (`_pooled`)."""
    counted = [ty for ty, r in types.items() if not r["thin"] and r["value_h"] is not None]
    by_gold = sorted(counted, key=lambda ty: -types[ty]["gold_h"])

    def against(key, share):
        by = sorted(counted, key=lambda ty: -types[ty][key])
        pos = {ty: i for i, ty in enumerate(by)}
        swaps = [[a, b] for i, a in enumerate(by_gold) for b in by_gold[i + 1:] if pos[a] > pos[b]]
        rich = [ty for ty in counted if (types[ty][share] or 0) >= 0.25]
        return by, swaps, rich
    by_value, swaps, rich = against("value_h", "items_share")
    by_pooled, swaps_p, rich_p = against("value_h_pooled", "items_share_pooled")
    return {"by_gold": by_gold, "by_value": by_value, "moved": [ty for i, ty in enumerate(by_gold) if by_value[i] != ty],
            "swapped_pairs": swaps, "items_25pct": rich, "items_change_ranking": len(swaps) >= 1 or bool(rich),
            "by_value_pooled": by_pooled, "swapped_pairs_pooled": swaps_p, "items_25pct_pooled": rich_p,
            "items_change_ranking_pooled": len(swaps_p) >= 1 or bool(rich_p),
            "thin": sorted(ty for ty, r in types.items() if r["thin"])}


def _zone_rows(zs: dict) -> dict:
    total_min = sum(z["minutes"] for z in zs.values())
    total_val = sum(z["gold"] + z["items_gp"] for z in zs.values() if z["minutes"])
    floor_h = total_val / (total_min / 60) if total_min else None
    out = {}
    for k in sorted(zs, key=lambda k: (k is None, k if k is not None else 0)):
        z = zs[k]
        val = z["gold"] + z["items_gp"]
        vh = val / (z["minutes"] / 60) if z["minutes"] else None
        out["-" if k is None else str(k)] = {
            "minutes": round(z["minutes"], 1), "kills": z["kills"], "gold": z["gold"], "items_gp": round(z["items_gp"]),
            "hits": z["hits"], "value_h": round(vh) if vh is not None else None,
            "low": bool(vh is not None and floor_h and z["minutes"] >= 60 and vh <= floor_h / 2)}
    return out


def report(res: dict) -> str:
    lines = []
    for lv, L in res["levels"].items():
        lr = L["live"]
        lines.append(f"== {res['scenario']} level {lv}: {lr['visits']} visits, {lr['hours']} h, value "
                     f"{lr['value_h']} an hour (gold {lr['gold_h']}, items {lr['items_share']}), deaths "
                     f"{lr['deaths']} ({lr['pk_deaths']} PK) = {lr['deaths_h']} an hour, pet deaths {lr['pet_deaths']}")
        b = L["big_drops"]
        lines.append(f"big drops (>= {BIG_GP} gp): {b['n']} in {b['kills']} kills, {b['per_kill']} gp a kill; "
                     f"chi-square {b['chi2']} on {b['df']} df; jackpots {b['rare'] or 'none'}")
        lines.append(f"{'type':32} {'kills':>5} {'gp/k':>6} {'it/k':>6} {'it%':>4} {'it%p':>4} {'big':>3} {'fs':>5} "
                     f"{'hits/k':>6} {'gold/h':>7} {'value/h':>7} {'pooled/h':>8} {'deaths':>6} {'pk':>3} {'pets':>4}")
        for ty, r in sorted(L["types"].items(), key=lambda kv: -(kv[1]["value_h"] or 0)):
            lines.append(f"{ty[:32]:32} {r['kills']:>5} {r['gold_kill'] or 0:>6.0f} {r['items_kill'] or 0:>6.0f} "
                         f"{(r['items_share'] or 0) * 100:>3.0f}% {(r['items_share_pooled'] or 0) * 100:>3.0f}% "
                         f"{r['big_n']:>3} {r['fight_s'] or 0:>5.1f} {r['hits_kill'] or 0:>6.1f} {r['gold_h'] or 0:>7} "
                         f"{r['value_h'] or 0:>7} {r['value_h_pooled'] or 0:>8} {r['deaths']:>6} {r['pk_deaths']:>3} "
                         f"{r['pet_deaths']:>4}{'  thin' if r['thin'] else ''}")
        rk = L["ranks"]
        lines.append(f"ranked by gold: {', '.join(rk['by_gold'])}")
        lines.append(f"ranked by value: {', '.join(rk['by_value'])}")
        lines.append(f"ranked by value, big drops pooled: {', '.join(rk['by_value_pooled'])}")
        lines.append(f"swapped pairs: {len(rk['swapped_pairs'])} ({len(rk['swapped_pairs_pooled'])} pooled); "
                     f"items 25 %+: {', '.join(rk['items_25pct']) or 'none'} (pooled: "
                     f"{', '.join(rk['items_25pct_pooled']) or 'none'})")
        for k, z in L["zones"].items():
            lines.append(f"  zone {k}: {z['minutes']} min, {z['kills']} kills, value {z['gold'] + z['items_gp']}, "
                         f"{z['value_h']} an hour, hits {z['hits']}{'  LOW' if z['low'] else ''}")
    return "\n".join(lines)


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", required=True, help="a simulator scenario with a dungeon (mausoleum, ossuary, ...)")
    ap.add_argument("--level", help="one level's name (the scenario's runner levels); default every level")
    ap.add_argument("--since", help="local date/time (default the live server's first run, hunt_return.LIVE_SINCE)")
    ap.add_argument("--until", help="local date/time (default now)")
    ap.add_argument("--db", default=DEFAULT_DB, help="the memory store, opened read-only")
    ap.add_argument("--json", help="write the result here")
    ap.add_argument("--loot-table", action="store_true",
                    help="write the simulator's corpse items, harness/data/sim/<scenario>_loot.json (loot_table), "
                         "instead of the scan")
    a = ap.parse_args(argv)
    if not os.path.exists(a.db):
        raise SystemExit(f"no memory store at {a.db}")
    con = sqlite3.connect("file:" + a.db.replace("\\", "/") + "?mode=ro", uri=True)
    try:
        if a.loot_table:
            res = loot_table(con, a.scenario, epoch(a.since), epoch(a.until))
        else:
            res = scan(con, a.scenario, a.level, epoch(a.since), epoch(a.until))
    finally:
        con.close()
    if a.loot_table:
        path = os.path.join(REPO, "harness", "data", "sim", f"{a.scenario}_loot.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
        for lv, L in res["levels"].items():
            print(f"{a.scenario} level {lv}: {L['kills']} kills, {len(L['types'])} types counted, "
                  f"{sum(r['p'] * r['amount'] * r['gp'] for r in L['pool']):.0f} gp of small items a kill, "
                  f"{sum(r['p'] * r['amount'] * r['gp'] for r in L['big']):.0f} of big drops (pool and big drops "
                  f"from the {L['from']})")
        print(f"wrote {path}")
        return
    if a.json:
        os.makedirs(os.path.dirname(os.path.abspath(a.json)), exist_ok=True)
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(res, f, indent=1)
    print(report(res))


if __name__ == "__main__":
    main()
