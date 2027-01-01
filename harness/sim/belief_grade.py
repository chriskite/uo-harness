"""Grade the ocean belief (harness/ocean_belief.py): docs/FISHING_AI.md Phase 2's gate.

    python harness/sim/belief_grade.py --seeds 1 2 3 [--minutes 60] [--hunters 4]     # against the simulator's true places
    python harness/sim/belief_grade.py --captures logs/session_X [...]                # against live captures

In the simulator the legacy runner sails and the belief only looks on. Errors are the distance from a contact's true
place to the belief's and to the legacy reading (the row's distance along the middle of its compass word), by how many
searches had shown it. In a capture nobody knows a distant contact's true place; a Fishing Spot's shows when its props
come into view, which grades what was believed of it until then.
"""
from __future__ import annotations

import argparse
import collections
import math
import os
import statistics
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

import cpu_budget  # noqa: E402
import fishing_spot as fs  # noqa: E402
import ocean_belief as ob  # noqa: E402
import ocean_nav  # noqa: E402
from ocean_nav import wrap_dx  # noqa: E402

BUCKETS = ((1, 1), (2, 3), (4, 7), (8, 15), (16, 10 ** 6))


def gap(a, b) -> float:
    return math.hypot(wrap_dx(a[0], b[0]), b[1] - a[1])


def _pct(v, p):
    v = sorted(v)
    return round(v[min(len(v) - 1, int(p * len(v)))], 1)


def simulate(seeds, minutes: float, hunters: float) -> dict:
    from sim import ocean, ocean_run
    from sim.link import SimLink
    errors = collections.defaultdict(list)
    players: dict[tuple, dict] = {}
    state = SimLink.state

    def looked(link):
        r = state(link)
        w = link.world
        if not hasattr(link, "belief"):
            link.belief = ob.OceanBelief(w.om, seed=w.seed)
            link.scan_t = None
        t = (r["world"].get("spyglass_scan") or {}).get("t")
        if t == link.scan_t:
            return r
        link.scan_t = t
        b = link.belief
        if not b.update(r["world"], link.clock.time(), w.sc["ship"]["serial"]):
            return r
        sc = r["world"]["spyglass_scan"]
        for dist, name, _hue, icon, obj, way in w.spy_rows:
            cands = [tr for tr in b.tracks.values() if tr.name == name and tr.seen_t >= t and tr.distance == dist]
            if not cands:
                continue
            tr = min(cands, key=lambda c: gap(c.mean(), (obj.x, obj.y)))
            kind = "spot" if icon == fs.SPYGLASS_SPOT_ICON else obj.kind
            a = fs.COMPASS_ANGLES[way.lower()]
            mid = (sc["x"] + math.cos(a) * dist, sc["y"] + math.sin(a) * dist)
            errors[kind, tr.rows].append((gap(tr.mean(), (obj.x, obj.y)), gap(mid, (obj.x, obj.y))))
            if kind == "player":
                p = players.setdefault((w.seed, obj.serial), {"hunter": obj.hunter is not None, "name": name, "t0": t, "d0": dist,
                                                              "evade": None, "nearest": dist})
                p["nearest"] = min(p["nearest"], dist)
                th = b.assess(tr)
                if th.tier == "evade" and p["evade"] is None:
                    p["evade"] = (t - p["t0"], dist, th.why)
        return r
    SimLink.state = looked
    try:
        for s in seeds:
            ocean_run.run_once(ocean.load(), s, minutes, hunters=hunters)
    finally:
        SimLink.state = state
    return {"errors": errors, "players": list(players.values())}


def replay_capture(base: str, om) -> dict:
    """One capture through the belief: its player-ship tracks and the spots whose props came into view."""
    import replay
    from world.runtime import WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    b = ob.OceanBelief(om)
    scan_t, players, spots, done = None, {}, [], set()
    for t, d, _src, p in replay.iter_packets(base):
        now[0] = t
        try:
            rt.feed_packet(d, p)
        except Exception:  # noqa: BLE001 - a packet the model can't read costs the grade nothing
            continue
        rt.drain_events()
        sc = rt.state.spyglass_scan
        if sc is None or sc["t"] == scan_t:
            continue
        scan_t = sc["t"]
        w = rt.state.snapshot()
        me = (w.get("self") or {}).get("serial")
        own = next((int(k, 16) for k, v in (w.get("boats") or {}).items() if me in (v.get("passengers") or ())), None)
        props = [(it["x"], it["y"]) for it in (w.get("items") or {}).values()
                 if it.get("graphic") in fs.FISHING_SPOT_GRAPHICS and it.get("container") is None and it.get("x") is not None
                 and (it.get("z") or 0) <= 3]
        before = {tr.id: (tr.mean(), tr.spread(), tr.rows, tr.distance) for tr in b.spots()}
        b.update(w, t, own)
        for tr in b.spots():
            if tr.id in done or tr.id not in before or tr.distance > ob.SEEN_R:
                continue
            m, spread, rows, _ = before[tr.id]
            near = min(props, key=lambda q: gap(q, tr.mean()), default=None)
            if near is not None and gap(near, tr.mean()) <= 6:
                done.add(tr.id)
                spots.append((gap(m, near), spread, rows))
        for tr in b.tracks.values():
            if tr.group == "player" and tr.kind != "player_friendly":
                th = b.assess(tr)
                q = players.setdefault(tr.id, {"name": tr.name, "nearest": tr.distance, "farthest": tr.distance, "evade": None})
                q.update(infamy=tr.infamy, rows=tr.rows, nearest=min(q["nearest"], tr.distance),
                         farthest=max(q["farthest"], tr.distance))
                if th.tier == "evade" and q["evade"] is None:
                    q["evade"] = th.why
    return {"capture": os.path.basename(base), "players": list(players.values()), "spots": spots}


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--seeds", type=int, nargs="*", default=[])
    ap.add_argument("--minutes", type=float, default=60.0)
    ap.add_argument("--hunters", type=float, default=0.0)
    ap.add_argument("--captures", nargs="*", default=[])
    a = ap.parse_args(argv)
    cpu_budget.confine()
    if a.seeds:
        r = simulate(a.seeds, a.minutes, a.hunters)
        print("contact  searches     n   belief p50 / p90    wedge middle p50 / p90")
        for kind in ("spot", "npc", "player"):
            for lo, hi in BUCKETS:
                v = [e for (k, n), es in r["errors"].items() if k == kind and lo <= n <= hi for e in es]
                if v:
                    print(f"{kind:7s} {lo:>3}-{hi if hi < 10 ** 6 else '':<4} {len(v):>6}   {_pct([x for x, _ in v], .5):>6} / "
                          f"{_pct([x for x, _ in v], .9):<6}     {_pct([y for _, y in v], .5):>6} / {_pct([y for _, y in v], .9)}")
        for hunter in (False, True):
            ps = [p for p in r["players"] if p["hunter"] == hunter]
            ev = [p for p in ps if p["evade"]]
            if ps:
                print(f"{'hunters' if hunter else 'passers-by'}: {len(ps)}, called dangerous {len(ev)} (the legacy rule: all)"
                      + (f"; first called {statistics.median(p['evade'][0] for p in ev):.0f} s after it showed, "
                         f"{statistics.median(p['evade'][1] for p in ev):.0f} tiles off (median)" if ev else ""))
                print("   why:", collections.Counter(p["evade"][2].split(":")[0].rstrip("0123456789 ") if p["evade"][2][0].isalpha()
                                                      else "near" for p in ev).most_common(6))
    if a.captures:
        om = ocean_nav.OceanMap.load()
        rows = [replay_capture(c, om) for c in a.captures]
        players = [p for r in rows for p in r["players"]]
        spots = [s for r in rows for s in r["spots"]]
        print(f"player ships: {len(players)} tracks; called dangerous {sum(p['evade'] is not None for p in players)} (the legacy rule: all)")
        for p in players:
            print(f"   {p['name']:22s} {p['nearest']:>4.0f}-{p['farthest']:<4.0f} tiles, {p['rows']:>3} searches, Infamy >= {p['infamy']}"
                  f" {p['evade'] or ''}")
        for lo, hi in BUCKETS:
            v = [s for s in spots if lo <= s[2] <= hi]
            if v:
                print(f"spots believed before they came into view, {lo}-{hi if hi < 10 ** 6 else ''} searches: n {len(v)}, off by "
                      f"p50 {_pct([x[0] for x in v], .5)} p90 {_pct([x[0] for x in v], .9)} tiles (own estimate p50 {_pct([x[1] for x in v], .5)})")
    return 0


if __name__ == "__main__":
    sys.exit(main())
