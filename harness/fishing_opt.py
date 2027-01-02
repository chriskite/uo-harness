"""What the ocean is like, learned over voyages: where Fishing Spots lie thick, where NPC ships and player ships came for us
(docs/FISHING_AI.md §4.5, §6 Phase 6).

    python harness/fishing_opt.py CAPTURE [CAPTURE ...] [--db PATH]     # learn from captures (--db: store it, else print)

Our side of the ocean (ocean_nav.SOUTH_Y; the far side is not fished) is cut into sectors of 256 x 256 tiles. A voyage leaves one row for each it searched (`ocean_sectors`): how much
of its water the Spyglass showed, in whole sectors' worth (the same water again counts in full only after ocean_belief.RENEW_S: till then
it shows the same spots), how many spots that turned up, and how many ships came for us there. Its `source` names the voyage
(`voyage-<start, unix seconds>`; `t` is its end) or the capture, so learning it twice changes nothing. Read together a row's
weight halves every HALF_LIFE_DAYS, as in lumber_opt.

Spots a sector searched are Gamma-Poisson: every sector starts from what the whole ocean shows, and searching that would show
PRIOR_SPOTS there is needed before its own record weighs more. `plan` is what `ctl fishing plan` prints.
"""
from __future__ import annotations

import argparse
import collections
import json
import math
import os
import random
import sys
import time

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fishing_brain as brain  # noqa: E402
from ocean_belief import Coverage  # noqa: E402
from ocean_nav import OCEAN_X_MAX, SOUTH_Y, OceanMap, far_side, ocean_cheb  # noqa: E402

SECTOR = 256
CELLS = SECTOR // Coverage.CELL
HALF_LIFE_DAYS = 14.0
RATE_HALF_LIFE_DAYS = 7.0
PRIOR_RATE_HOURS = 3.0
MIN_VOYAGE_S = 300.0
MEAN_SPOTS = 1.6                # spots a sector's worth of searching, over five captures (242 searched, 392 spots)
PRIOR_SPOTS = 8.0               # their best fit (6-13 as good): sectors differ by 36 % either way (the variance of their richness
                                # 0.13 +- 0.04 between captures 4-24 h apart, when the spots themselves have long changed)
SAME_SPOT_R = 24                # a spot found again this near is the same one: few rows place it no better. (A spot fished out
                                # never came back to its place, 214 of them looked at again for up to a day)
WORTH = (0.5, 2.0)              # how little and how much a sector's water may count against the average's
HUNT_COST = 3.0                 # a hunt a sector searched makes its water worth 1 / (1 + this)
NEAR_HOME_R, NEAR_HOME_DAYS = 400, 2.0      # a player ship after us this near the dock this lately is a warning


class SectorWatch:
    """One voyage's record."""

    def __init__(self, om: OceanMap):
        self.water = water_share(om)
        self.spots: dict[int, tuple[float, float]] = {}
        self.npc: list[tuple[float, float]] = []
        self.hunted: list[tuple[float, float]] = []

    def searched(self, belief) -> None:
        """After every search: the spots it knows, each where it is thought to lie by now."""
        for tr in belief.spots():
            if tr.rows >= 2:
                self.spots[tr.id] = tr.mean()

    def rows(self, looked: np.ndarray) -> list[tuple]:
        """(sx, sy, swept, spots, npc, hunted) of each sector searched. `looked`: Coverage.looked."""
        k = CELLS
        h, w = looked.shape
        part = np.zeros((-(-h // k) * k, -(-w // k) * k))
        part[:h, :w] = looked * self.water[:h]
        swept = part.reshape(part.shape[0] // k, k, part.shape[1] // k, k).sum(axis=(1, 3)) / (k * k)
        found: list[tuple[float, float]] = []
        for at in self.spots.values():
            if all(ocean_cheb(at, f) > SAME_SPOT_R for f in found):
                found.append(at)
        n = [collections.Counter(sector(*at) for at in v if not far_side(at[1])) for v in (found, self.npc, self.hunted)]
        at = {(int(sx), int(sy)) for sy, sx in np.argwhere(swept > 0.01)} | set().union(*n)
        return [(sx, sy, round(float(swept[sy, sx]), 3), *(c[(sx, sy)] for c in n)) for sx, sy in sorted(at)]


def sector(x: float, y: float) -> tuple[int, int]:
    return int(x % OCEAN_X_MAX) // SECTOR, int(min(max(y, 0), SOUTH_Y - 1)) // SECTOR


def water_share(om: OceanMap) -> np.ndarray:
    """The share of water in each of Coverage's 16-tile squares."""
    wet = om.clearance > 0
    h, w = wet.shape
    k = 16 // om.cell
    pad = np.zeros((-(-h // k) * k, -(-w // k) * k), dtype=np.float32)
    pad[:h, :w] = wet
    return pad.reshape(pad.shape[0] // k, k, pad.shape[1] // k, k).mean(axis=(1, 3))


def voyages(con) -> list[tuple[float, float]]:
    """(start, end) of every voyage a runner stored. A capture taken meanwhile holds the same water and the same throws."""
    return [(float(s.removeprefix("voyage-")), t) for s, t in
            con.execute("SELECT DISTINCT source, t FROM ocean_sectors WHERE source LIKE 'voyage-%'")]


def store(con, source: str, t: float, rows) -> None:
    """A voyage's rows, in place of any it left before."""
    with con:
        con.execute("DELETE FROM ocean_sectors WHERE source = ?", (source,))
        con.executemany("INSERT INTO ocean_sectors(source, t, sx, sy, swept, spots, npc, hunted) VALUES(?,?,?,?,?,?,?,?)",
                        [(source, t, *r) for r in rows])


def ocean_mean(swept: float, spots: float) -> float:
    """Spots a sector's worth of searching shows, the ocean over: what is on record, weighed with the captures' figure."""
    return (spots + PRIOR_SPOTS) / (swept + PRIOR_SPOTS / MEAN_SPOTS)


def sectors(con, now: float) -> dict[tuple[int, int], dict]:
    """Every sector on record: what was seen there by weight, and the spots a whole sector's search of it shows (`density`,
    give or take `sd`)."""
    tot: dict[tuple[int, int], list[float]] = {}
    for t, sx, sy, *v in con.execute("SELECT t, sx, sy, swept, spots, npc, hunted FROM ocean_sectors"):
        w = 0.5 ** (max(0.0, now - t) / 86_400.0 / HALF_LIFE_DAYS)
        at = tot.setdefault((sx, sy), [0.0] * 4)
        for i, n in enumerate(v):
            at[i] += w * n
    mean = ocean_mean(sum(v[0] for v in tot.values()), sum(v[1] for v in tot.values()))
    out = {}
    for k, (s, spots, npc, hunted) in tot.items():
        a, b = PRIOR_SPOTS + spots, PRIOR_SPOTS / mean + s
        out[k] = {"swept": s, "spots": spots, "npc": npc, "hunted": hunted, "a": a, "b": b, "density": a / b,
                  "sd": math.sqrt(a) / b, "worth": a / b / mean}
    return out


def richness(known: dict[tuple[int, int], dict], rng: random.Random) -> np.ndarray | None:
    """How much the water of each of Coverage's squares counts for a patrol, against the ocean's average: drawn for each
    sector from what is known of it, so that one little is known of gets its turn. None when nothing is."""
    if not known:
        return None
    mean = ocean_mean(sum(v["swept"] for v in known.values()), sum(v["spots"] for v in known.values()))
    new = {"a": PRIOR_SPOTS, "b": PRIOR_SPOTS / mean, "hunted": 0.0}
    c = Coverage
    h, w = -(-SOUTH_Y // c.CELL), -(-OCEAN_X_MAX // c.CELL)
    drawn = np.empty((-(-h // CELLS), -(-w // CELLS)))
    for (sy, sx), _ in np.ndenumerate(drawn):
        v = known.get((sx, sy), new)
        drawn[sy, sx] = (min(WORTH[1], max(WORTH[0], rng.gammavariate(v["a"], 1.0 / v["b"]) / mean))
                         / (1.0 + HUNT_COST * v["hunted"] / v["b"]))
    return drawn.repeat(CELLS, axis=0).repeat(CELLS, axis=1)[:h, :w]


def market_prices(con) -> tuple[float, float]:
    """(special_net_gp, doubloon_gp) from `prices` when recorded, else `fishing_brain`'s defaults."""
    net_gp, doubloon_gp = brain.NET_GP, brain.DOUBLOON_GP
    for item, price in con.execute(
            "SELECT LOWER(item), price_gp FROM prices WHERE LOWER(item) IN "
            "('special fishing net', 'loot:special fishing net', 'doubloon', 'doubloons', 'loot:doubloon', 'loot:doubloons') "
            "ORDER BY t"):
        if price > 0:
            if "net" in item:
                net_gp = float(price)
            else:
                doubloon_gp = float(price)
    return net_gp, doubloon_gp


def live_rate(con, now: float) -> float:
    """Cross-voyage Hold gold/s (`r_earn`) shrunk toward a 3-hour prior at `fishing_brain`'s yardstick and clamped to
    `RATE_BOUNDS`. Never estimated from the voyage under way: two quick sea serpents would price out every spot."""
    net_gp, doubloon_gp = market_prices(con)
    t_gp = brain.throw_gp(net_gp, doubloon_gp)
    prior = brain.THROWS_PER_S * t_gp
    prior_s = PRIOR_RATE_HOURS * 3600.0
    gp, sec = prior * prior_s, prior_s
    covered: list[tuple[float, float]] = []
    for t0, t1, raw in con.execute("SELECT t_start, t_end, data FROM episodes WHERE loop = 'fishing'"):
        try:
            d = json.loads(raw or "{}")
        except ValueError:
            continue
        dur = float(d.get("duration_s") or ((t1 - t0) if (t0 is not None and t1 is not None) else 0.0))
        spots = int(d.get("spots") or d.get("spots_fished") or 0)
        kills = int(d.get("kills") or 0)
        nets = int(d.get("special_nets") or d.get("special_nets_looted") or 0)
        if dur < MIN_VOYAGE_S or (spots <= 0 and kills <= 0 and nets <= 0):
            continue
        serpents = d.get("serpents")
        if serpents is None:
            serpents = d.get("serpents_killed")
        cap = int(serpents) if serpents is not None else (kills if kills > 0 else nets)
        nets_ok = min(max(0, nets), max(0, cap))
        end_t = float(t1 if t1 is not None else (d.get("t_end") or now))
        start_t = float(t0 if t0 is not None else (d.get("t_start") or (end_t - dur)))
        w = 0.5 ** (max(0.0, now - end_t) / 86_400.0 / RATE_HALF_LIFE_DAYS)
        gp += w * (nets_ok * net_gp + max(0, kills) * brain.KILL_GOLD * (1.0 + doubloon_gp))
        sec += w * dur
        covered.append((start_t - 5.0, end_t + 5.0))
    throws_by = dict(con.execute(
        "SELECT source, COUNT(*) FROM fishing_throws WHERE source LIKE 'voyage-%' GROUP BY source"))
    for src, end_t in con.execute(
            "SELECT source, MAX(t) FROM ocean_sectors WHERE source LIKE 'voyage-%' GROUP BY source"):
        try:
            start_t = float(src.removeprefix("voyage-"))
        except ValueError:
            continue
        dur = float(end_t) - start_t
        n_throws = int(throws_by.get(src, 0))
        if dur < MIN_VOYAGE_S or n_throws <= 0 or any(a <= start_t <= b for a, b in covered):
            continue
        w = 0.5 ** (max(0.0, now - float(end_t)) / 86_400.0 / RATE_HALF_LIFE_DAYS)
        gp += w * (n_throws * t_gp)
        sec += w * dur
    lo, hi = brain.RATE_BOUNDS
    return min(hi, max(lo, gp / sec))


# ------------------------------------------------------------ the plan
def skill_view(con, now: float) -> dict | None:
    """The spot skill as last thrown with, and what each part could still bring (docs/FISHING_AI.md §2)."""
    import fisher
    row = con.execute("SELECT t, skill, fortune, parts FROM fishing_throws WHERE skill IS NOT NULL ORDER BY t DESC LIMIT 1").fetchone()
    if row is None:
        return None
    t, skill, fortune, parts = row
    parts = json.loads(parts or "{}")
    base = skill - fisher.FORTUNE_SKILL * bool(fortune)
    rows = con.execute("SELECT skill, outcome = 'small' FROM fishing_throws WHERE skill IS NOT NULL").fetchall()
    fit = fisher.fit_small(rows)
    need = max(0.0, fisher.TARGET_SKILL - base - fisher.FORTUNE_SKILL)
    best_made = fisher.EXCEPTIONAL_SKILL + fisher.MASTERCRAFTED_SKILL
    fits = [k for k, v in fisher.LEATHERS.items() if v + best_made >= (parts.get("net") or 0) + need]
    prices = dict(con.execute("SELECT item, price_gp FROM prices WHERE item LIKE '%hide' OR item = 'leather' ORDER BY t"))
    # the cheapest a throw of those with a price on record, else the plainest that does
    leather = min((k for k in fits if k in prices), default=fits[0] if fits else None,
                  key=lambda k: prices[k] / (fisher.NET_USES + fisher.NET_USES_A_SKILL * fisher.LEATHERS[k]))
    return {"skill": round(base, 1), "with_fortune": round(base + fisher.FORTUNE_SKILL, 1), "target": fisher.TARGET_SKILL,
            "parts": parts, "age_h": round((now - t) / 3600, 1), "throws": len(rows), "small_zero_at": round(fit[1]) if fit else None,
            "short_by": round(need, 1),
            "leather": leather, "leather_gp": prices.get(leather) if leather else None}


def plan(con, now: float, home: tuple[int, int] | None = None, top: int = 6) -> dict:
    """Where to fish and what to mind, from the store. `home`: the dock the ship leaves from."""
    known = sectors(con, now)
    seen = [(k, v) for k, v in known.items() if v["swept"] >= 0.5]
    at = lambda k: [k[0] * SECTOR + SECTOR // 2, k[1] * SECTOR + SECTOR // 2]      # noqa: E731
    brief = lambda k, v: {"at": at(k), "density": round(v["density"], 2), "sd": round(v["sd"], 2), "worth": round(v["worth"], 2),  # noqa: E731
                          "swept": round(v["swept"], 1), "spots": round(v["spots"], 1), "npc": round(v["npc"], 1),
                          "hunted": round(v["hunted"], 1)}
    best = sorted(seen, key=lambda kv: -(kv[1]["density"] - 0.5 * kv[1]["sd"]))[:top]
    warnings = []
    for t, sx, sy, n in con.execute("SELECT t, sx, sy, hunted FROM ocean_sectors WHERE hunted > 0 AND t > ? ORDER BY t DESC",
                                    (now - NEAR_HOME_DAYS * 86_400,)):
        if home is not None and ocean_cheb(home, at((sx, sy))) <= NEAR_HOME_R:
            warnings.append(f"a player ship was after us near {at((sx, sy))[0]},{at((sx, sy))[1]}, close to the dock the ship "
                            f"leaves from, on the voyage that ended {(now - t) / 3600:.0f} h ago")
    return {"voyages": _sources(con), "sectors": len(known), "rate_gp_s": round(live_rate(con, now), 1),
            "best": [brief(k, v) for k, v in best],
            "hunted": [brief(k, v) for k, v in known.items() if v["hunted"] >= 0.2], "warnings": warnings,
            "skill": skill_view(con, now)}


def _sources(con) -> int:
    return con.execute("SELECT COUNT(DISTINCT source) FROM ocean_sectors").fetchone()[0]


def heat(con, now: float) -> dict:
    """GET /api/fishing/plan: the plan, with every sector for the map."""
    known = sectors(con, now)
    return {"size": SECTOR, "sectors": [[*k, round(v["worth"], 2), round(v["swept"], 2), round(v["npc"], 2), round(v["hunted"], 2)]
                                        for k, v in sorted(known.items())], "voyages": _sources(con)}


def plan_text(p: dict) -> str:
    """The plan in lines a person reads."""
    rate_txt = f", {p['rate_gp_s']:.1f} gp/s" if p.get("rate_gp_s") is not None else ""
    out = [f"{p['voyages']} voyages on record, {p['sectors']} sectors{rate_txt}"]
    out += [f"! {w}" for w in p["warnings"]]
    for b in p["best"]:
        out.append(f"  {b['at'][0]},{b['at'][1]}: {b['density']} spots a sector searched (±{b['sd']}, {b['worth']}x the average; "
                   f"searched {b['swept']}x, {b['npc']:.0f} NPC ships came, {b['hunted']:.0f} player ships)")
    s = p["skill"]
    if s is None:
        out.append("spot skill: no throws on record with all its parts known")
    else:
        out.append(f"spot skill {s['skill']} ({s['with_fortune']} with Mariner's Fortune), {s['age_h']} h ago; "
                   + (f"small fish end at {s['target']:.0f}: {s['short_by']} short" if s["short_by"] else "no small fish with Fortune"))
        if s["small_zero_at"] is not None:
            out.append(f"  by the {s['throws']} throws on record small fish end near {s['small_zero_at']}")
        if s["short_by"] and s["leather"]:
            price = f"{s['leather_gp']:g} gold a hide" if s["leather_gp"] else f"no price on record: ctl lumber price {s['leather']} GP"
            out.append(f"  an exceptional, mastercrafted {s['leather']} net makes up for it ({price})")
        elif s["short_by"]:
            out.append("  no leather makes up for that alone")
        if s["short_by"]:
            out.append("  each Harvest tier brings 1, each leather up 2, a master Fisherman for another of the crew about 1.35")
    return "\n".join(out)


def learn(base: str, sailed=()) -> tuple[float, list[tuple]]:
    """(its end, its rows) of a capture's time at sea. `sailed`: voyages() on record already, passed over."""
    import replay
    from ocean_belief import OceanBelief
    om = OceanMap.load()
    belief, watch = OceanBelief(om), SectorWatch(om)
    now, last = [0.0], 0.0
    rt = replay.ReplayRuntime(clock=lambda: now[0])
    for t, d, _src, p in replay.iter_packets(base):
        now[0] = t
        try:
            rt.feed_packet(d, p)
        except Exception:  # noqa: BLE001 - a packet the model can't read costs the record nothing
            continue
        rt.drain_events()
        if t - last < 0.5 or not rt.state.boats or any(a <= t <= b for a, b in sailed):
            continue
        last = t
        if belief.update(rt.state.snapshot(), t):
            watch.searched(belief)
    return last, watch.rows(belief.coverage.looked)


def main(argv=None) -> int:
    import cpu_budget
    import memory
    cpu_budget.confine()
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("captures", nargs="+", help="a session's path without its suffix")
    ap.add_argument("--db", help="the store to learn them into")
    a = ap.parse_args(argv)
    con = memory.connect(a.db or ":memory:")
    for base in a.captures:
        t, rows = learn(base, voyages(con))
        store(con, os.path.basename(base), t, rows)
        print(f"{os.path.basename(base)}: {len(rows)} sectors, {sum(r[2] for r in rows):.1f} searched, {sum(r[3] for r in rows)} spots")
    print(plan_text(plan(con, time.time())))
    return 0


if __name__ == "__main__":
    sys.exit(main())
