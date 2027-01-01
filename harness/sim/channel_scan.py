"""A monster's emote and the numbers on us after it in live captures (the hierarch's '*channels ancient fire*', the
colossal blazing beetle's '*charges*'): whom its hits land on, by distance, our map's line of sight and where its
target stood (docs/NOTES.md "The Ossuary: dead to a hierarch's channel 2 off the pets (2026-12-16 14:31)").

    python harness/sim/channel_scan.py --type hierarch --text "*channels ancient fire*" --logs <main checkout>/logs \
        TAG [TAG ...] [--json OUT]

Each capture is replayed through `WorldRuntime`. At each emote of the type, every one of us (Logan and his pets, green
to him) within BEYOND_R of the caster is one observation: his tile, distance and the caster's sight of him by our map
(los.Sight at the surface z) at the emote; then every number over one of us WINDOW_S after it with his tile, distance
and sight then, the caster's tile and facing, and every one of ours' tile (`team`). The caster's own effects (0xC0 with
it as source), its animations, its latest swing target before the emote and the other hostiles in war mode within
OTHERS_R of each of us (a number may be theirs) are kept.
"""
import argparse
import json
import os
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

OURS_NOTO = 2
BEYOND_R = 18
WINDOW_S = 8.0
OTHERS_R = 12


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n


def scan(base, kind, text):
    """The channels of one capture: [{t, serial, src, swing, ours: {name: {at, d, sees, others}}, nums: [...],
    effects: [...], anims: [...]}]."""
    import los
    import pathfind
    from replay import timed_packets
    from world.parsers import parse_packet
    from world.runtime import S2C, WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    walkers = pathfind.Walkers()
    sight = [None]
    out = []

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
        d = {me.serial: ("Logan", (me.x, me.y, me.z))} if me.x is not None else {}
        for o in st.mobiles.values():
            if o.pet and o.notoriety == OURS_NOTO and o.x is not None:
                d[o.serial] = (o.name, (o.x, o.y, o.z))
        return d

    def name_of(serial):
        if serial == st.self.serial:
            return "Logan"
        m = st.mobiles.get(serial)
        if m is not None and m.pet and m.notoriety == OURS_NOTO:
            return m.name
        return hex(serial)

    def others(at, caster):
        return sorted(key(m.name) for m in st.mobiles.values()
                      if m.x is not None and not m.pet and m.serial not in (st.self.serial, caster)
                      and m.notoriety != OURS_NOTO and (m.flags or 0) & 0x40 and cheb((m.x, m.y), at) <= OTHERS_R)

    live = []      # channels still inside WINDOW_S
    for t, d, _src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        live = [c for c in live if t - c["t"] <= WINDOW_S]
        if live and d == S2C and p and p[0] == 0xC0:
            f = parse_packet(S2C, p)
            for c in live:
                if f["source"] == c["serial"]:
                    c["effects"].append({"dt": round(t - c["t"], 2), "type": f["type"], "graphic": f["graphic"],
                                         "to": name_of(f["target"]) if f["target"] else [f["tx"], f["ty"]]})
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "damage" and live and int(e.get("amount") or 0) > 0:
                ours = team()
                if e["serial"] in ours:
                    name, at = ours[e["serial"]]
                    for c in live:
                        m = st.mobiles.get(c["serial"])
                        src = (m.x, m.y, m.z) if m is not None and m.x is not None else tuple(c["src"]) + (0,)
                        c["nums"].append({"dt": round(t - c["t"], 2), "who": name, "v": int(e["amount"]),
                                          "at": list(at[:2]), "d": cheb(src, at), "sees": sees(src, at),
                                          "src": list(src[:2]), "facing": ((m.direction or 0) & 7) if m else None,
                                          "team": {n: list(a[:2]) for n, a in ours.values()}})
            elif ev == "speech_heard" and e["type"] == 0:
                txt = e["text"] or ""
                if txt == text:
                    m = st.mobiles.get(e["serial"])
                    if m is None or m.x is None or m.pet or key(m.name) != kind:
                        continue
                    src = (m.x, m.y, m.z)
                    sw = st.swings.get(m.serial)
                    c = {"t": round(t, 2), "serial": m.serial, "src": list(src[:2]), "facing": (m.direction or 0) & 7,
                         "swing": {"who": name_of(sw["defender"]), "ago": round(t - sw["t"], 2)} if sw else None,
                         "ours": {}, "nums": [], "effects": [], "anims": []}
                    for serial, (name, at) in team().items():
                        if cheb(src, at) <= BEYOND_R:
                            c["ours"][name] = {"at": list(at[:2]), "d": cheb(src, at), "sees": sees(src, at),
                                               "others": others(at, m.serial)}
                    out.append(c)
                    live.append(c)
                elif live and txt.startswith("-") and txt[1:].isdigit():
                    ours = team()
                    if e["serial"] not in ours:
                        continue
                    name, at = ours[e["serial"]]
                    for c in live:
                        m = st.mobiles.get(c["serial"])
                        src = (m.x, m.y, m.z) if m is not None and m.x is not None else tuple(c["src"]) + (0,)
                        c["nums"].append({"dt": round(t - c["t"], 2), "who": name, "v": int(txt[1:]),
                                          "at": list(at[:2]), "d": cheb(src, at), "sees": sees(src, at),
                                          "src": list(src[:2]), "facing": ((m.direction or 0) & 7) if m else None,
                                          "team": {n: list(a[:2]) for n, a in ours.values()}})
            elif ev == "animation" and live:
                for c in live:
                    if e["serial"] == c["serial"]:
                        c["anims"].append({"dt": round(t - c["t"], 2), "action": e["action"]})
    return out


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--type", required=True)
    ap.add_argument("--text", required=True)
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--json", help="write every channel here (JSON lines)")
    a = ap.parse_args(argv)
    n = 0
    sink = open(a.json, "w", encoding="utf-8") if a.json else None
    for tag in a.tags:
        base = os.path.join(a.logs, "session_" + tag)
        if not os.path.exists(base + ".s2c.raw"):
            print(f"{tag}: no capture", file=sys.stderr)
            continue
        try:
            got = scan(base, a.type, a.text)
        except ValueError as e:      # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        n += len(got)
        print(f"{tag}: {len(got)} channel(s)", file=sys.stderr)
        for c in got:
            if sink:
                sink.write(json.dumps({"tag": tag, **c}) + "\n")
    if sink:
        sink.close()
    print(f"{n} channel(s)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
