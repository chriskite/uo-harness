"""Everything around Logan in a capture window, one line per event: the numbers over him (speech '-N' type 0) with
his hits, his and the pets' positions, every hostile in view with its distance and line of sight to him, and before
them the animations, effects (0xC0), sounds near him, speech and clilocs, buffs, poison and the agent's own
actions (docs/NOTES.md "Mount Petram: the witch harpy's burst (2026-12-14)").

        python harness/sim/burst_scan.py --tag 20261214_103906 [--logs DIR] \
        --window 2026-12-14T14:55:25/2026-12-14T14:55:55 [--window ...] [--json OUT.jsonl]

The capture is replayed through `WorldRuntime` from its start (the state in the window is the live one). Line of
sight is the server's (los.Sight on the walk map, both at their surface z); `los` on a hostile line: whether it sees
Logan now.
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
SOUND_R = 12


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def window(s):
    lo, hi = s.split("/")
    return tuple(datetime.datetime.fromisoformat(x).timestamp() for x in (lo, hi))


def clock(t):
    return datetime.datetime.fromtimestamp(t).strftime("%H:%M:%S.%f")[:-4]


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tag", required=True)
    ap.add_argument("--window", action="append", required=True)
    ap.add_argument("--json", help="also write the rows here (one JSON object per line)")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"), help="the captures' directory (default: the repo's)")
    a = ap.parse_args()
    windows = [window(w) for w in a.window]
    import los
    import pathfind
    from replay import timed_packets
    from world.runtime import WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    walkers = pathfind.Walkers()
    sight = None
    out = open(a.json, "w", encoding="utf-8") if a.json else None
    end = max(hi for _lo, hi in windows)

    def sees(m, me):
        nonlocal sight
        if sight is None:
            sight = los.sight_for(walkers, st.self.map)
        if sight is None:
            return None
        za = los.surface_z(sight.walk, m.x, m.y, m.z or 0)
        zb = los.surface_z(sight.walk, me.x, me.y, me.z or 0)
        return sight.can_see((m.x, m.y, za), (me.x, me.y, zb))

    def name(serial):
        m = st.mobiles.get(serial)
        if serial == st.self.serial:
            return "Logan"
        if m is None:
            return f"0x{serial:08X}" if isinstance(serial, int) else str(serial)
        return f"{m.name or '?'}@{m.x},{m.y}"

    def view(me):
        rows = []
        for s, m in st.mobiles.items():
            if m.x is None or s == me.serial or cheb((m.x, m.y), (me.x, me.y)) > VIEW_R:
                continue
            rows.append({"serial": f"0x{s:08X}", "name": m.name, "at": [m.x, m.y, m.z], "d": cheb((m.x, m.y), (me.x, me.y)),
                         "hits": m.hits, "max": m.hits_max, "noto": m.notoriety, "pet": m.pet, "body": m.graphic,
                         "los": sees(m, me) if m.notoriety in (3, 4, 5, 6) and not m.pet else None})
        return sorted(rows, key=lambda r: r["d"])

    def emit(t, kind, **kw):
        row = {"t": round(t, 3), "clock": clock(t), "kind": kind, **kw}
        if out:
            out.write(json.dumps(row) + "\n")
        extra = " ".join(f"{k}={v}" for k, v in kw.items() if k != "view")
        print(f"{row['clock']} {kind} {extra}")
        for v in kw.get("view") or ():
            print(f"      {v['d']:>2} {v['name']} {v['serial']} {v['at']} hits {v['hits']}/{v['max']} noto {v['noto']}"
                  f"{' pet ' + str(v['pet']) if v['pet'] else ''}{'' if v['los'] is None else ' los ' + str(v['los'])}")

    last_view = 0.0
    for t, d, src, p in timed_packets(os.path.join(a.logs, "session_" + a.tag)):
        now[0] = t
        rt.feed_packet(d, p)
        evs = rt.drain_events()
        if t > end:
            break
        if not any(lo <= t <= hi for lo, hi in windows):
            continue
        me = st.self
        mp = (me.x, me.y)
        if t - last_view >= 1.0:
            last_view = t
            emit(t, "view", me=[me.x, me.y, me.z], hits=f"{me.hits}/{me.hits_max}", poisoned=me.poisoned,
                 buffs=sorted(str(b) for b in (st.buffs.get(me.serial) or {})), view=view(me))
        for e in evs:
            ev = e["ev"]
            if ev == "damage" and e["serial"] == me.serial and int(e.get("amount") or 0) > 0:
                emit(t, "DAMAGE", amount=f"-{int(e['amount'])}", hits=f"{me.hits}/{me.hits_max}", me=list(mp),
                     poisoned=me.poisoned, view=view(me))
            elif ev == "speech_heard":
                if e["serial"] == me.serial and e["type"] == 0 and (e["text"] or "").startswith("-"):
                    emit(t, "DAMAGE", amount=e["text"], hits=f"{me.hits}/{me.hits_max}", me=list(mp),
                         poisoned=me.poisoned, view=view(me))
                else:
                    emit(t, "speech", who=name(e["serial"]), type=e["type"], hue=e["hue"], text=e["text"])
            elif ev == "cliloc":
                from uo import cliloc
                try:
                    text = cliloc.render(e["cliloc"], e["args"])
                except Exception:   # noqa: BLE001 - a missing table only loses the text
                    text = e["args"]
                emit(t, "cliloc", who=name(e["serial"]), num=e["cliloc"], text=text)
            elif ev == "animation":
                emit(t, "anim", who=name(e["serial"]), action=e["action"], frames=e["frames"])
            elif ev == "effect":
                emit(t, "effect", type=e["type"], src=name(e["source"]), dst=name(e["target"]), graphic=e["graphic"],
                     hue=e["hue"], at=[e["x"], e["y"]], to=[e["tx"], e["ty"]])
            elif ev == "sound" and cheb((e["x"], e["y"]), mp) <= SOUND_R:
                emit(t, "sound", sound=e["sound"], at=[e["x"], e["y"]])
            elif ev in ("damage", "buff_update", "buff_remove", "mobile_death", "target", "dclick", "speech",
                        "target_response", "swing", "spell_cast"):
                emit(t, ev, **{k: (name(v) if k in ("serial", "target") and isinstance(v, int) else v)
                               for k, v in e.items() if k not in ("ev", "t")})
    if out:
        out.close()


if __name__ == "__main__":
    main()
