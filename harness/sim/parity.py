"""Live against simulated: the same measures from Logan Wolf's live pets runs and from a simulator batch, per hour on
the hunting level, with the live 95 % interval (docs/SIM.md "Parity with the live runs").

    python harness/sim/run.py --runs 144 --seed 17 --others --eerie --prior <main checkout>/harness/data/harness.db \
        --json -- --vet-range 5 > sim.jsonl
    python harness/sim/parity.py sim.jsonl [--db harness/data/harness.db] [--logs logs] [--since 2026-10-17T23:08]
        [--until 2026-10-24T19:00] [--team phoenix_gravebug] [--scenario petram] [--level 1]

`--team` keeps the live visits whose pets are exactly that team's (and the capture scan counts the damage on them);
`--until` ends the window; both together compare one team's time with a batch of it as it was then (docs/SIM.md
"Recalibrating"). The last line, the kill-time ratio, sums up the team's damage against live. `--scenario petram
--level 1` compares that scenario's level (default the Mausoleum's default level): with `--level` the live visits are
those whose spot lies in that level's area, without it those in the scenario's dungeon boxes; a scenario without an
eerie block counts no eerie corpses.

Both sides are the runner's own records: the visits (`episodes`, loop hunt, style pets), its `fight`, `death` and
`leave` job events. Live they come from the memory store (the main checkout's), simulated from run.py's `--json`
summaries (`visits`, `fights`, `death_events`, `leave_events`). What the runner doesn't record comes live from the
captures (every overhead "-N" on the pets in the visits' windows; Logan's by the source the simulator names
(`live_sources`: the damage review's reading of it, a Winterlands gift trap's by its line, else the nearest monster
in war mode within 12 tiles; the numbers while Logan stands on the level alone, as the simulator's); each monster's
first sighting on the level; cached in <logs>/parity_live_scan_v<SCAN_V>.json) and
simulated from the world's own accounting (`pet_damage_taken`, `player_damage_by`, `met`); the eerie corpses live from
the proxy's `eerie_corpse` events. The interval is a bootstrap over the live visits (each visit's counts and hours
resampled together), widened for a rare count (200 events or fewer) to its exact Poisson interval; a simulated rate
outside it is marked `<<` or `>>`. Deaths in a visit left for a red or a
hostile player don't count on either side (the simulator has no such players).
"""
from __future__ import annotations

import argparse
import datetime
import json
import math
import os
import random
import re
import sqlite3
import statistics
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS = os.path.dirname(HERE)
ROOT = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

# the first pets run on the live server (docs/NOTES.md "The first run on the live server"); before it the test shard
LIVE_SINCE = "2026-10-15T21:10"
# the crawl that seeks monsters in view (11c884b, 2026-10-17 23:08): before it the live crawl had no such seek and went
# elsewhere, so the visits by the runner the simulator runs start here (docs/SIM.md "Parity with the live runs")
RUNNER_SINCE = "2026-10-17T23:08"
EERIE_SINCE = datetime.datetime(2026, 10, 17).timestamp()   # the Field of Souls event began (docs/NOTES.md)
BOOT = 2000
VIEW = 18          # the client's view range (combat.VIEW_RANGE): a corpse this far off a spot's box was seen from it
# the visit's counters compared, per hour on the level
COUNTS = ["kills", "gold", "hits_lost", "potions", "vet", "standoffs", "retreats", "pull_holds", "soul_jars",
          "lost_kills", "discord_ok", "discord_fail", "calm_ok", "calm_fail"]
NUM = re.compile(r"^([-+])(\d+)$")
HOSTILE = (3, 4, 5, 6)   # notorieties of what may hurt us (a courier, 7, or a player in war mode never does)
GIFT_S = 0.25            # a Winterlands gift trap's number comes with its line (live 20261219_115610: 0-1 ms after)
PRESSURE_LINE = "Pressure released!"   # the server's line as a Pressure stack comes off Logan, with its number


def type_key(name: str | None) -> str:
    n = (name or "?").strip()
    for art in ("a ", "an ", "the "):
        if n.lower().startswith(art):
            return n[len(art):]
    return n


# ---------------------------------------------------------------- live
def live_visits(db: str, since: float, serial: int, box: list, until: float | None = None,
                pets: set | None = None, dungeon: list | None = None) -> tuple[list[dict], list[dict]]:
    """The live pets visits from `since` to `until` (with their deaths and leaves, and `_eerie`: the eerie corpses the
    proxy first saw in them within `box`, its `eerie_corpse` events) and the fights in them. `pets`: only the visits
    with exactly these pet serials (the visit's `pets`); `dungeon`: only those whose spot lies in one of these boxes."""
    con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
    visits = [json.loads(d) for (d,) in con.execute(
        "SELECT data FROM episodes WHERE loop='hunt' AND t_start>=? AND (char_serial=? OR char_serial IS NULL) "
        "ORDER BY t_start", (since, serial))]
    visits = [v for v in visits if v.get("style") == "pets" and v.get("t_end")]
    ev = [(k, t, x, y, json.loads(d)) for k, t, x, y, d in con.execute(
        "SELECT kind, t, x, y, data FROM job_events WHERE job='hunt' AND kind IN ('fight', 'death', 'leave') "
        "AND t>=? AND (char_serial=? OR char_serial IS NULL) ORDER BY t", (since, serial))]
    eerie = [(t, json.loads(d)) for t, d in con.execute("SELECT t, data FROM events WHERE ev='eerie_corpse' AND t>=?",
                                                       (since,))]
    con.close()
    for v in visits:
        v["_eerie"] = sum(1 for t, e in eerie if v["t_start"] <= t <= v["t_end"]
                          and box[0] <= e.get("x", -1) <= box[2] and box[1] <= e.get("y", -1) <= box[3])
    for v in visits:
        v["_deaths"], v["_leaves"], v["_fights"] = [], [], []
    for k, t, x, y, d in ev:
        # a record belongs to the last visit started before it (a death on the walk out comes after the visit's end);
        # every visit takes its records before the filters below, so another team's death never lands on ours
        v = next((v for v in reversed(visits) if v["t_start"] <= t), None)
        if v is None:
            continue
        if k == "fight":
            if t <= v["t_end"]:
                v["_fights"].append(d)
        elif k == "death" and t <= v["t_end"] + 600:
            v["_deaths"].append({"x": x, "y": y, "cause": d.get("cause")})
        elif k == "leave" and t <= v["t_end"] + 60:
            v["_leaves"].append({"why": d.get("why"), "died": "died" in str(d.get("gate"))})
    if until is not None:
        visits = [v for v in visits if v["t_start"] <= until]
    if pets is not None:
        visits = [v for v in visits if {int(s, 16) for s in (v.get("pets") or {})} == pets]
    if dungeon is not None:
        visits = [v for v in visits if v.get("spot") and any(x0 <= v["spot"][0] <= x1 and y0 <= v["spot"][1] <= y1
                                                             for x0, y0, x1, y1 in dungeon)]
    return visits, [f for v in visits for f in v["_fights"]]


def capture_char(cap: str) -> int | None:
    """The serial of the character a capture is of (its first login packets), or None."""
    import replay
    from world.runtime import WorldRuntime
    now = [None]
    rt = WorldRuntime(clock=lambda: now[0])
    for t, d, _src, p in replay.timed_packets(cap):
        now[0] = t
        rt.feed_packet(d, p)
        if rt.state.self.serial:
            return rt.state.self.serial
    return None


def last_row_t(path: str) -> float | None:
    """The time of a capture's last whole row. A PC gone down mid-write leaves NULs after it (20261221_154232: 166 KB of
    them at the end of 22 h of Logan's play, read as a capture with no last row, so 41 of the window's 88 Winterlands
    visits had no live damage in the shares)."""
    with open(path, "rb") as fh:
        end = fh.seek(0, 2)
        while end > 0:
            at = max(0, end - 65536)
            fh.seek(at)
            block = fh.read(end - at).rstrip(b"\0")
            end = at + len(block)
            if not block:
                continue
            for line in reversed(block.decode("utf-8", "ignore").splitlines()[1 if at else 0:]):
                try:
                    if t := json.loads(line).get("t"):
                        return t
                except json.JSONDecodeError:
                    continue
            return None
    return None


def capture_windows(logs: str, visits: list[dict], me_serial: int) -> dict[str, list[list[float]]]:
    """{capture base: [[t_start, t_end], ...]} for the visits: the capture of `me_serial` whose rows span each visit's
    start. Another client's capture can span it too (live 2026-10-18 and 10-19: a second character's day-long
    sessions, 20261018_113327 and two more, overlapped 16 of Logan's visits and were taken for his)."""
    import glob
    spans = {}
    for f in sorted(glob.glob(os.path.join(logs, "session_*.jsonl"))):
        with open(f, encoding="utf-8") as fh:
            first = next((json.loads(line).get("t") for line in fh if '"t"' in line), None)
        if first and (last := last_row_t(f)):
            spans[f[:-len(".jsonl")]] = (first, last)
    out = {}
    chars = {}
    for v in visits:
        cap = None
        for c, (a, b) in spans.items():
            if a <= v["t_start"] <= b:
                if c not in chars:
                    chars[c] = capture_char(c)
                if chars[c] == me_serial:
                    cap = c
                    break
        if cap:
            out.setdefault(cap, []).append([v["t_start"], v["t_end"]])
    return out


# the capture scan's version: a cached window of another is scanned again (5: the area north to 610; 7: Logan's numbers
# by the source the simulator names, live_sources; 8: the numbers on us and the pets with Logan in `area` alone, as
# World.hurt counts them, _on_level: a level 3 visit ends on the walk out through level 2, whose bedrocks and groupers
# were 7 % of "level 3"'s damage on him)
SCAN_V = 10         # 9: a number by the art or effect its monster's strike puts on him (damage_review `hit_marks`); 10: a
#                     bleed's last tick, a charge, another player's gift trap and the spells of nightly 2026-12-26 named
HUMAN_BODIES = (400, 401, 605, 606)


def live_source(inc: dict | None, ours: set) -> str | None:
    """The simulator's `player_damage_by` key for a number on Logan as the damage review read it (damage_review
    classify), or None where it names nothing. A damage-over-time tick: the trap that put its stack on ('blood trap',
    'spike trap': the simulator's bleed kinds), a gift trap's bleed by its line ('gift bleed'), any other bleed 'bleed'
    (the simulator keys a monster's bleed ticks so, not by the monster); a Pressure stack coming off, by its line,
    'pressure' (as the simulator's, whoever's stack it was); a spike trap's hit by its line; else the
    monster the review gives it to (a hostile copy of one of `ours`, the names of Logan and the pets: 'transfixed copy';
    a mirror ice's copy of Logan, live 2026-12-20 22:17:03, read 'logan wolf: melee')."""
    import damage_review as dr
    from sim.world import WL_BLEED_TEXT
    if inc is None or inc.get("cls") == "unknown":
        return None
    if inc.get("cls") == "gift":                     # another player's too: no line over Logan names that one
        return "gift trap"
    d = inc.get("dot")
    if d is not None:
        src = d.get("src") or {}
        traps = {*dr.DOT_LINES.values(), *(v[0] for v in dr.DOT_FX.values()), *(v[0] for v in dr.DOT_ART.values())}
        if inc.get("known") is None and inc.get("owner") in traps:
            return inc["owner"]
        if src.get("line") == WL_BLEED_TEXT:
            return "gift bleed"
        if d.get("what") == "bleed":
            return "bleed"
    if trap := next((dr.DOT_LINES[x] for x in inc.get("lines") or () if x in dr.DOT_LINES), None):
        return trap
    if PRESSURE_LINE in (inc.get("lines") or ()):
        return "pressure"
    owner = inc.get("owner")
    if not owner:
        return None
    return "transfixed copy" if owner in {n.lower() for n in ours} else owner


def live_sources(nums: list, incidents: list[dict], ours: set) -> dict[str, int]:
    """{source: damage} of the numbers on Logan, `nums` [(t, n, the nearest monster in war mode within 12 or None, a
    gift trap's)]: a gift trap's number 'gift trap', else the source the damage review's incident at its instant names
    (live_source; `ours`: the names of Logan and the pets), else that nearest monster, else 'unknown'."""
    read = {}
    for i in incidents:
        read.setdefault((i["t"], i["n"]), i)
    out = {}
    for t, n, near, gift in nums:
        k = "gift trap" if gift else live_source(read.get((t, n)), ours) or near or "unknown"
        out[k] = out.get(k, 0) + n
    return out


def _scan(job) -> list[dict]:
    """One capture replayed (replay.timed_packets through WorldRuntime): per window, with Logan in `area` (the
    simulator counts no other: World._on_level), the overhead "-N" on each pet, Logan's by source (live_sources: the
    damage review's reading of the same capture, a gift trap's line, else the nearest monster in war mode within 12
    tiles), and the monsters met (each serial's first sighting, by name; a hostile copy of a pet counts as a
    transfixed copy; a human body only by a creature type of the scenario's, `kinds`: the souls and knights are
    human-bodied, players too)."""
    import replay
    from sim.world import WL_GIFT_LINES
    from world.runtime import WorldRuntime
    cap, wins, me_serial, pets, area, kinds = job
    now = [None]
    rt = WorldRuntime(clock=lambda: now[0])
    out = [{"v": SCAN_V, "t0": a, "t1": b, "pets": {n: 0 for n in pets.values()}, "us_by": {}, "met": {}}
           for a, b in wins]
    nums = [[] for _ in out]          # per window, Logan's numbers: (t, n, the nearest monster or None, a gift trap's)
    met = set()
    names = {}                        # serial -> the last name it had (a mobile resent with none keeps it)
    gift_t = None                     # a gift trap's line over us: its number comes with it
    for t, d, _src, p in replay.timed_packets(cap):
        now[0] = t
        rt.feed_packet(d, p)
        evs = rt.drain_events()
        wi = next((i for i, o in enumerate(out) if o["t0"] <= t <= o["t1"]), None)
        if wi is None:
            continue
        w = out[wi]
        me = rt.state.self
        on_level = me.x is not None and area[0] <= me.x <= area[2] and area[1] <= me.y <= area[3]
        if on_level:
            for ms, mm in rt.state.mobiles.items():
                if ms in met or mm.x is None or ms in pets or mm.notoriety not in HOSTILE:
                    continue
                name = mm.name or rt.state.labels.get(ms)
                if name is None:
                    continue                  # its name comes a packet later
                met.add(ms)
                k = "transfixed copy" if name in pets.values() else type_key(name)
                if mm.graphic in HUMAN_BODIES and k not in kinds:
                    continue                  # a player
                w["met"][k] = w["met"].get(k, 0) + 1
        for e in evs:
            if e["ev"] == "damage":
                if not on_level or int(e.get("amount") or 0) <= 0:
                    continue
                s, n = e["serial"], int(e["amount"])
            elif e["ev"] != "speech_heard":
                continue
            elif e.get("text") == WL_GIFT_LINES["trap"] and e["serial"] == me_serial:
                gift_t = t
                continue
            elif not on_level or not (m := NUM.match(e.get("text") or "")) or m.group(1) != "-":
                continue
            else:
                s, n = e["serial"], int(m.group(2))
            if s in pets:
                w["pets"][pets[s]] += n
            elif s == me_serial:
                me, best = rt.state.self, None
                for ms, mm in rt.state.mobiles.items():
                    if mm.x is None or ms == me_serial or ms in pets or mm.notoriety not in HOSTILE \
                            or not (mm.flags or 0) & 0x40:
                        continue
                    if mm.name:
                        names[ms] = mm.name
                    name = names.get(ms) or rt.state.labels.get(ms)
                    dd = max(abs(mm.x - me.x), abs(mm.y - me.y))
                    if name and dd <= 12 and (best is None or dd < best[0]):
                        best = (dd, "transfixed copy" if name in pets.values() or name == me.name else type_key(name))
                gift = gift_t is not None and t - gift_t <= GIFT_S
                if gift:
                    gift_t = None             # one number a gift
                nums[wi].append((t, n, best[1] if best else None, gift))
    incidents = []
    if any(nums):
        import damage_review as dr
        incidents, _ = dr.scan(cap, min(a for a, _ in wins), max(b for _, b in wins) + 1.0)
        dr.classify(incidents)
    ours = {*pets.values(), *([rt.state.self.name] if rt.state.self.name else [])}
    for w, ns in zip(out, nums):
        w["us_by"] = live_sources(ns, incidents, ours)
    return out


def live_scan(logs: str, visits: list[dict], me_serial: int, pets: dict[int, str], area: list,
              kinds: set) -> list[dict]:
    """The capture scan for every visit, cached in <logs>/parity_live_scan_v<SCAN_V>.json by window (a file a version:
    main and the night's worktree share the logs); a cached window scanned with other pet names (another team's) is
    scanned again."""
    cache_path = os.path.join(logs, f"parity_live_scan_v{SCAN_V}.json")
    cache = json.load(open(cache_path)) if os.path.exists(cache_path) else {}
    cache = {k: r for k, r in cache.items() if r.get("v") == SCAN_V}
    names = set(pets.values())
    jobs = capture_windows(logs, visits, me_serial)
    todo = {c: [w for w in ws if f"{w[0]:.1f}" not in cache or set(cache[f"{w[0]:.1f}"]["pets"]) != names]
            for c, ws in jobs.items()}
    todo = {c: ws for c, ws in todo.items() if ws}
    if todo:
        from concurrent.futures import ProcessPoolExecutor
        import cpu_budget
        cpu_budget.limit()
        with ProcessPoolExecutor(max_workers=max(1, min(len(todo), cpu_budget.workers() - 1)),
                                 initializer=cpu_budget.worker_init) as ex:
            for res in ex.map(_scan, [(c, ws, me_serial, pets, area, kinds) for c, ws in todo.items()]):
                for r in res:
                    cache[f"{r['t0']:.1f}"] = r
        with open(cache_path, "w") as f:
            json.dump(cache, f)
    return [cache[f"{v['t_start']:.1f}"] for v in visits if f"{v['t_start']:.1f}" in cache]


# ---------------------------------------------------------------- measures
PLAYER_WHY = re.compile(r"\b(red|hostile) player\b|is attacking us \(server notice\)")


def per_visit(v: dict) -> dict:
    """One visit's numbers: hours on the level, its counters, leaves for hits, and the deaths the simulator can have:
    to monsters, on the walk out or not, but none in a visit left for a player (a red, a hostile player: the
    simulator has none; live two deaths to monsters came fleeing one)."""
    leaves = v.get("_leaves", [])
    deaths = v.get("_deaths", [])
    out = {"h": max(v["t_end"] - v["t_start"], 1.0) / 3600, **{k: v.get(k, 0) or 0 for k in COUNTS}}
    out["leaves_hits"] = sum(1 for lv in leaves if str(lv.get("why", "")).startswith("hits "))
    fled = any(PLAYER_WHY.search(str(lv.get("why", ""))) for lv in leaves)
    out["deaths_mob"] = 0 if fled else sum(1 for d in deaths if d.get("cause") != "pk")
    out["deaths_walk_out"] = 0 if fled else sum(1 for lv in leaves if lv.get("died"))
    return out


def rate(rows: list[dict], key: str) -> float:
    h = sum(r["h"] for r in rows)
    return sum(r[key] for r in rows) / h if h else 0.0


def boot(rows: list[dict], key: str, rng: random.Random) -> tuple[float, float]:
    """The 2.5 and 97.5 percentiles of the rate over resampled visits, widened to the exact Poisson interval of the
    count over the hours: with a handful of events (deaths, retreats) the resampled visits can't hold more than the
    few that had one, and the bootstrap alone reads 2 deaths in 3.76 h as 0-1.4 an hour (Poisson 0.06-1.92)."""
    if not rows:
        return (0.0, 0.0)
    rs = sorted(rate([rng.choice(rows) for _ in rows], key) for _ in range(BOOT))
    lo, hi = rs[int(0.025 * BOOT)], rs[int(0.975 * BOOT) - 1]
    n, h = sum(r[key] for r in rows), sum(r["h"] for r in rows)
    if h and n == int(n) and n <= 200:
        plo, phi = poisson_interval(int(n))
        lo, hi = min(lo, plo / h), max(hi, phi / h)
    return lo, hi


def poisson_interval(n: int, alpha: float = 0.05) -> tuple[float, float]:
    """The exact (Garwood) interval of a Poisson mean with `n` events seen, by bisection on the cdf."""
    def cdf(k: int, lam: float) -> float:            # P(X <= k)
        term = total = math.exp(-lam)
        for i in range(1, k + 1):
            term *= lam / i
            total += term
        return total

    def solve(f, lo: float, hi: float) -> float:     # f increasing in lam, root in [lo, hi]
        for _ in range(100):
            mid = (lo + hi) / 2
            lo, hi = (mid, hi) if f(mid) < 0 else (lo, mid)
        return (lo + hi) / 2
    top = n + 10 * math.sqrt(n + 1) + 10
    lower = 0.0 if n == 0 else solve(lambda lam: (1 - cdf(n - 1, lam)) - alpha / 2, 0.0, top)
    upper = solve(lambda lam: alpha / 2 - cdf(n, lam), 0.0, top)
    return lower, upper


def sim_visits(results: list[dict]) -> tuple[list[dict], list[dict], dict]:
    """The batch's visits (with their run's deaths and leaves on its last visit) and fights; world totals: the hours on
    the level, the damage on the pets and on us by source (the world's own accounting), the monsters met by type and
    the eerie corpses seen (runs with them on)."""
    visits, fights = [], []
    world = {"hunt_h": 0.0, "us": 0.0, "pets": {}, "us_by": {}, "met": {}, "eerie_seen": 0, "eerie_h": 0.0}
    for r in results:
        if "sim_s" not in r:
            continue
        vs = [dict(v) for v in r.get("visits") or []]
        for v in vs:
            v["_deaths"], v["_leaves"] = [], []
        if vs:
            # a run's deaths and leaves belong to its visits in order; each leave ends one, a death the last one
            for i, lv in enumerate(r.get("leave_events") or []):
                vs[min(i, len(vs) - 1)]["_leaves"].append(lv)
            vs[-1]["_deaths"].extend(r.get("death_events") or [])
        visits += vs
        fights += r.get("fights") or []
        world["hunt_h"] += r["hunt_s"] / 3600
        world["us"] += r["player_damage_taken"]
        for n, d in (r.get("pet_damage_taken") or {}).items():
            world["pets"][n] = world["pets"].get(n, 0) + d
        for key, src in (("us_by", r.get("player_damage_by")), ("met", r.get("met"))):
            for k, d in (src or {}).items():
                world[key][k] = world[key].get(k, 0) + d
        if r.get("eerie"):
            world["eerie_seen"] += r["eerie"]["eerie_seen"]
            world["eerie_h"] += r["hunt_s"] / 3600
    return visits, fights, world


def zone_shares(visits: list[dict]) -> dict[str, float]:
    """The share of the visits' crawl time in each zone (the crawl summary's `zones`)."""
    z = {}
    for v in visits:
        for k, d in ((v.get("crawl") or {}).get("zones") or {}).items():
            z[k] = z.get(k, 0.0) + d.get("s", 0.0)
    t = sum(z.values()) or 1e-9
    return {k: z[k] / t for k in sorted(z, key=int)}


def kill_times(fights: list[dict]) -> dict[str, list[float]]:
    out = {}
    for f in fights:
        if f.get("outcome") == "kill" and f.get("fight_s") is not None:
            out.setdefault(type_key(f.get("name")), []).append(f["fight_s"])
    return out


def report(live: list[dict], live_fights: list[dict], scan: list[dict], sim: list[dict], sim_fights: list[dict],
           world: dict, seed: int = 1) -> str:
    rng = random.Random(seed)
    L, S = [per_visit(v) for v in live], [per_visit(v) for v in sim]
    hl, hs = sum(r["h"] for r in L), sum(r["h"] for r in S)
    out = [f"live: {len(L)} visits, {hl:.2f} h on the level; sim: {len(S)} visits, {hs:.2f} h",
           f"{'per hour on the level':<24} {'live':>9} {'95 % interval':>19} {'sim':>9}  sim/live"]

    def line(k, rows, sv):
        lv, (lo, hi) = rate(rows, k), boot(rows, k, rng)
        flag = "<<" if sv < lo else ">>" if sv > hi else "  "
        out.append(f"{k:<24} {lv:>9.1f} {lo:>9.1f}-{hi:<9.1f} {sv:>9.1f} {flag} {sv / lv if lv else float('nan'):>5.2f}")
    for k in COUNTS + ["leaves_hits", "deaths_mob", "deaths_walk_out"]:
        line(k, L, rate(S, k))
    if world["eerie_h"]:
        for r, v in zip(L, live):
            r["eerie_seen"] = v.get("_eerie", 0)
        line("eerie_seen", [r for r, v in zip(L, live) if v["t_start"] >= EERIE_SINCE],
             world["eerie_seen"] / world["eerie_h"])
    zl, zs = zone_shares(live), zone_shares(sim)
    out.append("crawl time by zone, share: " + ", ".join(f"{k}: {zl.get(k, 0):.2f} / {zs.get(k, 0):.2f}"
                                                          for k in sorted(set(zl) | set(zs), key=int)) + " (live / sim)")
    if scan:
        # the scan's windows are the visits'; pair them with the visits for the bootstrap
        idx = {f"{v['t_start']:.1f}": i for i, v in enumerate(live)}
        rows = []
        for w in scan:
            i = idx.get(f"{w['t0']:.1f}")
            if i is not None:
                rows.append({"h": L[i]["h"], "us": sum(w["us_by"].values()),
                             **{f"pet:{n}": d for n, d in w["pets"].items()},
                             **{f"met:{k}": n for k, n in w["met"].items()}})
        wh = max(world["hunt_h"], 1e-9)
        keys = {k for r in rows for k in r if k != "h"} | {f"met:{k}" for k in world["met"]}
        for r in rows:
            for k in keys:
                r.setdefault(k, 0)
        out.append("damage on us and the pets (overhead numbers live, which match the status drops: 12,843 numbers to "
                   "12,805 hits lost on 41 visits; the world's accounting simulated), per hour on the level:")
        line("us", rows, world["us"] / wh)
        for k in sorted(k for k in keys if k.startswith("pet:")):
            line(k, rows, world["pets"].get(k[4:], 0) / wh)
        out.append("monsters met on the level (first sightings), per hour:")
        met = sorted((k for k in keys if k.startswith("met:")),
                     key=lambda k: -max(rate(rows, k), world["met"].get(k[4:], 0) / wh))
        for k in met[:24]:
            line(k, rows, world["met"].get(k[4:], 0) / wh)
        sl, ss = source_shares(scan, world)
        top = sorted(set(sl) | set(ss), key=lambda k: -(sl.get(k, 0) + ss.get(k, 0)))
        out.append("damage on us by source, share (live: overhead numbers by the damage review's reading, else the "
                   "nearest monster in war mode; simulated: the world's accounting; the totals are the 'us' row above):")
        out += [f"  {k:<22} {sl.get(k, 0):>9.2f} {'':>19} {ss.get(k, 0):>9.2f}" for k in top[:16]]
    kl, ks = kill_times(live_fights), kill_times(sim_fights)
    out.append("time to kill, median s (n): live / sim")
    for k in sorted(set(kl) & set(ks), key=lambda k: -len(kl[k])):
        if len(kl[k]) >= 5 and len(ks[k]) >= 5:
            out.append(f"  {k:<22} {statistics.median(kl[k]):>6.1f} ({len(kl[k]):>3}) / "
                       f"{statistics.median(ks[k]):>6.1f} ({len(ks[k]):>4})")
    kr = kill_ratio(kl, ks, rng)
    if kr is not None:
        out.append(f"time to kill, sim / live over those types (geometric mean by the live kills, 95 % interval over "
                   f"the live kills resampled): {kr[0]:.2f} ({kr[1]:.2f}-{kr[2]:.2f}), {kr[3]} types")
    return "\n".join(out)


def source_shares(scan: list[dict], world: dict) -> tuple[dict, dict]:
    """({source: share of the damage on us}, the same simulated): live from the capture scan's overhead numbers (named
    as the simulator names them, live_sources), the simulator's from its own accounting (`player_damage_by`)."""
    by_l, by_s = {}, world["us_by"]
    for w in scan:
        for k, d in w["us_by"].items():
            by_l[k] = by_l.get(k, 0) + d
    tl, ts = sum(by_l.values()) or 1e-9, sum(by_s.values()) or 1e-9
    return {k: d / tl for k, d in by_l.items()}, {k: d / ts for k, d in by_s.items()}


def kill_ratio(kl: dict, ks: dict, rng: random.Random, min_n: int = 5, boot_n: int = 500):
    """The simulated kill times over the live ones in one number: the geometric mean of the per-type median ratios,
    each type (min_n kills or more on both sides) weighted by its live kills; with the 2.5 / 97.5 percentiles over the
    live kills resampled within each type. (ratio, lo, hi, types), or None without a type in common."""
    types = [k for k in kl if len(kl[k]) >= min_n and len(ks.get(k) or ()) >= min_n]
    if not types:
        return None
    w = {k: len(kl[k]) for k in types}
    sim_med = {k: statistics.median(ks[k]) for k in types}

    def gm(live_med):
        return math.exp(sum(w[k] * math.log(sim_med[k] / live_med[k]) for k in types) / sum(w.values()))
    point = gm({k: statistics.median(kl[k]) for k in types})
    rs = sorted(gm({k: statistics.median([rng.choice(kl[k]) for _ in kl[k]]) for k in types}) for _ in range(boot_n))
    return point, rs[int(0.025 * boot_n)], rs[int(0.975 * boot_n) - 1], len(types)


def main(argv=None) -> int:
    import memory
    from sim import pets as pet_rules
    from sim.scenario import load, select_level
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("sim", help="run.py --json output (one summary a line)")
    ap.add_argument("--db", default=memory.DEFAULT_DB, help="the live memory store (the main checkout's)")
    ap.add_argument("--logs", default=os.path.join(ROOT, "logs"), help="the live captures (session_*.jsonl/.raw)")
    ap.add_argument("--since", default=RUNNER_SINCE,
                    help="live visits from this local time on (default: the runner the simulator runs; "
                         f"{LIVE_SINCE} for every visit on the live server)")
    ap.add_argument("--until", default=None, help="live visits started up to this local time (default: all)")
    ap.add_argument("--team", default=None,
                    help="only the live visits with exactly this team's pets (a preset or pet names, as run.py "
                         "--team; default the scenario's team); the capture scan counts the damage on these pets")
    ap.add_argument("--no-scan", action="store_true",
                    help="skip the capture scan (damage on the pets and on us by source, monsters met)")
    ap.add_argument("--scenario", default="mausoleum", help="the simulator scenario compared (harness/data/sim)")
    ap.add_argument("--level", default=None, metavar="NAME", help="the scenario's level compared (default its own)")
    ap.add_argument("--shares", default=None, metavar="OUT",
                    help="also write the damage on us by source, live and simulated shares, to this JSON file (the "
                         "nightly driver's Mechanics gate reads $UO_NIGHTLY_OUT/shares_*.json; needs --level)")
    a = ap.parse_args(argv)
    if a.shares and (a.no_scan or not a.level):
        ap.error("--shares needs the capture scan and --level")
    sc = load(a.scenario)
    select_level(sc, a.level)
    if a.team:
        pet_rules.select(sc, a.team)
    me = sc["player"]["serial"]
    pets = {p["serial"]: p["name"] for p in sc["pets"]}
    since = datetime.datetime.fromisoformat(a.since).timestamp()
    until = datetime.datetime.fromisoformat(a.until).timestamp() if a.until else None
    spots = (sc.get("eerie") or {}).get("spots")
    if spots:
        box = [min(s[0] for s in spots) - VIEW, min(s[1] for s in spots) - VIEW,
               max(s[0] for s in spots) + VIEW, max(s[1] for s in spots) + VIEW]
    else:
        box = [0, 0, -1, -1]     # no eerie block: a box nothing lies in, so the eerie count stays 0
    live, live_fights = live_visits(a.db, since, me, box, until, set(pets),
                                    [sc["area"]] if a.level else sc["dungeon"]["boxes"])
    scan = [] if a.no_scan else live_scan(a.logs, live, me, pets, sc["area"], set(sc["creatures"]))
    with open(a.sim, encoding="utf-8") as f:
        results = [json.loads(line) for line in f if line.strip().startswith("{")]
    teams = {tuple(r.get("team") or ()) for r in results if "sim_s" in r}
    if teams and teams != {tuple(sc["party"]["team"])}:
        print(f"warning: the batch's team {sorted(teams)} isn't the one compared ({sc['party']['team']})",
              file=sys.stderr)
    sim, sim_fights, world = sim_visits(results)
    print(report(live, live_fights, scan, sim, sim_fights, world))
    if a.shares:
        live_sh, sim_sh = source_shares(scan, world)
        with open(a.shares, "w", encoding="utf-8") as f:
            json.dump({"scenario": a.scenario, "level": a.level, "sim_file": os.path.abspath(a.sim),
                       "live": {k: round(v, 4) for k, v in sorted(live_sh.items())},
                       "sim": {k: round(v, 4) for k, v in sorted(sim_sh.items())}}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
