"""Does our map's line of sight keep one caster type's spell off us? Its casts in live captures, each of us near it
counted in its sight or out of it (by our map) and hit or not (docs/NOTES.md "Inferno: dead to a bonfire wisp on the
run through level 2"; docs/NIGHTLY_TODO.md "bonfire-wisp-sight").

    python harness/sim/sight_scan.py --scenario inferno --type "bonfire wisp" --logs <main checkout>/logs TAG [TAG ...]
                                     [--reach N] [--json OUT]

Each capture is replayed through `WorldRuntime`. A cast is the type's animation of its `ranged_observed.cast_action`
(`--action`). "Us": Logan and his pets (green to him). At each cast every one of us alive within `--reach` tiles of
the caster (default the type's `all_r`, else its `range`) is one observation: the caster's sight of him by our map at
the cast (los.Sight on the walk map at the surface z, as sim/shot_scan.py), and whether a "-N" came up over him
LAND_LO_S-LAND_HI_S after the cast (`ranged_observed.cast_s` low - 0.2 to high + 0.25). A number in that window may be
another attacker's: the out-of-sight hits are listed one by one (`out_of_sight_rows`) to be checked against
sim/dmg_scan.py before they count. Those of us farther than the reach are counted apart (`beyond`).
"""
import argparse
import json
import os
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

OURS_NOTO = 2          # our pets are green to us
BEYOND_R = 18          # ...and those of us farther than the reach, up to this, are the `beyond` count
PAD_LO_S, PAD_HI_S = 0.2, 0.25


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n


def scan(base, kind, action, reach, land):
    """The observations of one capture: {t, caster, who, d, sees, nums} per one of us within BEYOND_R at a cast."""
    import los
    import pathfind
    from replay import timed_packets
    from world.runtime import WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    walkers = pathfind.Walkers()
    sight = [None]
    rows = []

    def sees(a, b):
        if sight[0] is None:
            sight[0] = los.sight_for(walkers, st.self.map)
        if sight[0] is None:
            return None
        za = los.surface_z(sight[0].walk, a[0], a[1], a[2] or 0)
        zb = los.surface_z(sight[0].walk, b[0], b[1], b[2] or 0)
        return sight[0].can_see((a[0], a[1], za), (b[0], b[1], zb))

    def team():
        me = st.self
        out = {me.serial: ("Logan", (me.x, me.y, me.z))} if me.x is not None and (me.hits or 0) > 0 else {}
        for o in st.mobiles.values():
            if o.pet and o.notoriety == OURS_NOTO and o.x is not None:
                out[o.serial] = (o.name, (o.x, o.y, o.z))
        return out

    for t, d, _src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "animation" and e["serial"] != st.self.serial and e["action"] == action:
                m = st.mobiles.get(e["serial"])
                if m is None or m.x is None or m.pet or key(m.name) != kind:
                    continue
                src = (m.x, m.y, m.z)
                for serial, (name, at) in team().items():
                    if cheb(src, at) <= max(reach, BEYOND_R):
                        rows.append({"t": round(t, 2), "caster": e["serial"], "src": list(src[:2]), "serial": serial,
                                     "who": name, "at": list(at[:2]), "d": cheb(src, at), "sees": sees(src, at),
                                     "nums": []})
            elif (ev == "damage" and int(e.get("amount") or 0) > 0) or (ev == "speech_heard" and e["type"] == 0):
                if ev == "damage":
                    amt = int(e["amount"])
                else:
                    text = e["text"] or ""
                    if not (text.startswith("-") and text[1:].isdigit()):
                        continue
                    amt = int(text[1:])
                # the latest cast whose landing window holds this number, one cast a number
                for r in reversed(rows[-40:]):
                    if r["serial"] == e["serial"] and land[0] <= t - r["t"] <= land[1]:
                        r["nums"].append(amt)
                        break
    return rows


def summarize(rows, reach):
    """Counts of the observations: within the reach in sight / out of sight (by our map) / sight unknown, and beyond
    it; each {n, hit}, Logan's apart."""
    def cell(rs):
        return {"n": len(rs), "hit": sum(1 for r in rs if r["nums"]),
                "logan_n": sum(1 for r in rs if r["who"] == "Logan"),
                "logan_hit": sum(1 for r in rs if r["who"] == "Logan" and r["nums"])}
    near = [r for r in rows if r["d"] <= reach]
    out = {"casts": len({(r["caster"], r["t"]) for r in rows}), "reach": reach,
           "in_sight": cell([r for r in near if r["sees"] is True]),
           "out_of_sight": cell([r for r in near if r["sees"] is False]),
           "sight_unknown": cell([r for r in near if r["sees"] is None]),
           "beyond": cell([r for r in rows if r["d"] > reach]),
           "out_of_sight_rows": [r for r in near if r["sees"] is False]}
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--scenario", required=True)
    ap.add_argument("--type", required=True)
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--action", type=int, default=None, help="the cast's animation (default ranged_observed.cast_action)")
    ap.add_argument("--reach", type=int, default=None, help="tiles (default the type's all_r, else its range)")
    ap.add_argument("--json", help="write the summary and every observation here")
    a = ap.parse_args(argv)
    with open(os.path.join(HARNESS, "data", "sim", a.scenario + ".json"), encoding="utf-8") as f:
        ro = (json.load(f).get("ranged_observed") or {}).get(a.type) or {}
    action = a.action if a.action is not None else ro.get("cast_action")
    reach = a.reach or ro.get("all_r") or ro.get("range")
    if action is None or not reach:
        ap.error(f"{a.scenario}.json has no ranged_observed cast_action / all_r / range for {a.type!r}: "
                 "give --action and --reach")
    cs = ro.get("cast_s") or [1.0, 1.5]
    land = (cs[0] - PAD_LO_S, cs[1] + PAD_HI_S)
    rows = []
    for tag in a.tags:
        base = os.path.join(a.logs, "session_" + tag)
        if not os.path.exists(base + ".s2c.raw"):
            print(f"{tag}: no capture", file=sys.stderr)
            continue
        try:
            got = scan(base, a.type, action, reach, land)
        except ValueError as e:      # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        rows += [{"tag": tag, **r} for r in got]
    out = {"scenario": a.scenario, "type": a.type, "action": action, "land_s": [round(x, 2) for x in land],
           "tags": a.tags, **summarize(rows, reach)}
    print(json.dumps(out, indent=1))
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump({**out, "rows": rows}, f, indent=1)
    return 0


if __name__ == "__main__":
    sys.exit(main())
