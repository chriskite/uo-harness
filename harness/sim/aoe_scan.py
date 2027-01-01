"""Area and telegraphed hits round Logan in live captures, one JSON row per event (docs/NOTES.md "The Ossuary: the
blightwalker's disease (2026-12-15)"): monster emotes ('*begins rain of death*', '*ignites*', ...), the located
moving effects no mobile sends or receives (the blightwalker's thrown gore, a scorch's wind-up) and the location
effects (a pop, a ring of fire), ground items put down (the embalmer's puddles), the numbers over Logan and his pets,
the system lines to Logan and '*looks violently ill*' over one of us. Each emote, thrown effect and location effect
carries every one of ours' tile then, each number its victim's tile; a monster's emote carries its latest swing's
target (0x2F), and each monster's swing at one of ours is a row.

    python harness/sim/aoe_scan.py --tag 20261215_103515 [--window 2026-12-15T11:35:20/2026-12-15T11:45:00 ...] \
        [--logs DIR] [--area x0,y0,x1,y1] --json OUT.jsonl

The capture is replayed through `WorldRuntime` from its start; every 0xC0 is read from the packets (the runtime keeps
only those near Logan). "Ours": Logan and his pets (green to him). Only events within VIEW_R of Logan.
"""
import argparse
import datetime
import json
import os
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

VIEW_R = 18
OURS_NOTO = 2


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            return n[len(a):]
    return n


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag", required=True)
    ap.add_argument("--window", action="append", default=[])
    ap.add_argument("--area", help="x0,y0,x1,y1: only while Logan is inside")
    ap.add_argument("--json", required=True)
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    a = ap.parse_args()
    windows = [tuple(datetime.datetime.fromisoformat(x).timestamp() for x in w.split("/")) for w in a.window]
    area = [int(v) for v in a.area.split(",")] if a.area else None
    from replay import timed_packets
    from world.parsers import parse_packet
    from world.runtime import S2C, WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    out = open(a.json, "w", encoding="utf-8")
    end = max((hi for _lo, hi in windows), default=None)
    emoted = {}   # serial -> time of its latest emote (each number carries their tiles then)

    def ours():
        me = st.self
        d = {"Logan": [me.x, me.y]}
        for o in st.mobiles.values():
            if o.pet and o.notoriety == OURS_NOTO and o.x is not None:
                d[o.name] = [o.x, o.y]
        return d

    def who(serial):
        if serial == st.self.serial:
            return "Logan"
        m = st.mobiles.get(serial)
        return m.name if m is not None and m.pet and m.notoriety == OURS_NOTO else None

    def emit(t, kind, **kw):
        out.write(json.dumps({"t": round(t, 3), "clock": datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-4],
                              "kind": kind, **kw}) + "\n")

    for t, d, _src, p in timed_packets(os.path.join(a.logs, "session_" + a.tag)):
        now[0] = t
        rt.feed_packet(d, p)
        evs = rt.drain_events()
        if end is not None and t > end:
            break
        me = st.self
        if me.x is None or (windows and not any(lo <= t <= hi for lo, hi in windows)) or (
                area and not (area[0] <= me.x <= area[2] and area[1] <= me.y <= area[3])):
            continue
        mp = (me.x, me.y)
        if d == S2C and p and p[0] == 0xC0:
            f = parse_packet(S2C, p)
            if f["source"] == 0 and f["target"] == 0 and f["type"] in (0, 2) and cheb((f["tx"], f["ty"]), mp) <= VIEW_R:
                src = min(((cheb((m.x, m.y), (f["x"], f["y"])), key(m.name), m.serial) for m in st.mobiles.values()
                           if m.x is not None and not m.pet and m.serial != me.serial and m.notoriety != OURS_NOTO),
                          default=None)
                emit(t, "throw" if f["type"] == 0 else "loc", graphic=f["graphic"], hue=f["hue"],
                     at=[f["x"], f["y"]], to=[f["tx"], f["ty"]], src=list(src) if src and src[0] <= 1 else None,
                     ours=ours())
        for e in evs:
            ev = e["ev"]
            if ev == "damage" and int(e.get("amount") or 0) > 0:
                w = who(e["serial"])
                if w:
                    emit(t, "num", who=w, v=int(e["amount"]), at=ours().get(w),
                         casters={key(m.name): [m.x, m.y] for s, m in ((s, st.mobiles.get(s)) for s, te in
                                  emoted.items() if t - te <= 12) if m is not None and m.x is not None})
            elif ev == "speech_heard" and e["type"] == 0:
                text = e["text"] or ""
                w = who(e["serial"])
                if text.startswith("-") and text[1:].isdigit() and w:
                    emit(t, "num", who=w, v=int(text[1:]), at=ours().get(w),
                         casters={key(m.name): [m.x, m.y] for s, m in ((s, st.mobiles.get(s)) for s, te in
                                  emoted.items() if t - te <= 12) if m is not None and m.x is not None})
                elif text.startswith("*") and text.endswith("*") and len(text) > 2:
                    if w:
                        emit(t, "ours_emote", who=w, text=text, at=ours().get(w))
                    else:
                        m = st.mobiles.get(e["serial"])
                        if m is not None and m.x is not None and not m.pet and cheb((m.x, m.y), mp) <= VIEW_R:
                            sw = st.swings.get(m.serial)
                            tgt = None
                            if sw is not None:
                                tm = who(sw["defender"])
                                tgt = {"who": tm or hex(sw["defender"]), "ago": round(t - sw["t"], 2)}
                            emoted[m.serial] = t
                            emit(t, "emote", who=key(m.name), serial=m.serial, text=text, at=[m.x, m.y],
                                 ours=ours(), target=tgt)
                elif e["serial"] in (0xFFFFFFFF, None, 0) and not text.startswith("(") and len(text) < 120:
                    emit(t, "sys", text=text)
            elif ev == "item_seen" and e.get("container") is None:
                it = st.items.get(e["serial"])
                if it is not None and getattr(it, "x", None) is not None and cheb((it.x, it.y), mp) <= VIEW_R:
                    emit(t, "item", serial=e["serial"], graphic=e["graphic"], at=[it.x, it.y],
                         hue=getattr(it, "hue", None))
            elif ev == "swing" and who(e["defender"]) and not who(e["attacker"]):
                m = st.mobiles.get(e["attacker"])
                if m is not None and m.x is not None and cheb((m.x, m.y), mp) <= VIEW_R:
                    emit(t, "swing", who=key(m.name), serial=m.serial, at=[m.x, m.y], to=who(e["defender"]),
                         ours=ours())
            elif ev == "buff_update" and who(e["serial"]) and e.get("icon_id") in (19, 21, 22):
                emit(t, "buff", who=who(e["serial"]), icon=e["icon_id"])
    out.close()


if __name__ == "__main__":
    main()
