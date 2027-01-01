"""The witch harpies' casts and numbers in live captures (docs/NOTES.md "Mount Petram: the witch harpy's burst
(2026-12-14)"): how often each casts, whom its numbers land on, how much on Logan and how fast.

    python harness/sim/harpy_scan.py --logs <main checkout>/logs [--since 20261126] [TAG ...] [--json OUT]

Each capture is replayed through `WorldRuntime`. A cast is a witch harpy's animation action 6. A number ('-N', speech
type 0) over Logan or one of his pets is the harpy's when a harpy within RANGE + 1 of it cast CAST_LO_S-CAST_HI_S
before (its cast 1.15 s, its flight 0-0.52 s: `ranged_observed`) and no other hostile animated within 1 of it in the
second before (a melee swing) nor another caster type animated in the same window ("other": not counted). Per
capture: the harpies' cast period (consecutive casts of one harpy under 4 s apart), the numbers on Logan and on the
pets, the numbers on Logan within 0.05 s of a number on a pet (one spell on several: an area), the most harpy damage on
Logan in any 4 s and how many numbers it took, the effects seen on him before a number, and the distance from a harpy
to the one of us its bolt (a moving 0xC0) went to when the bolt left (its reach).
"""
import argparse
import collections
import datetime
import json
import os
import statistics
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

HARPY = "witch harpy"
ACTION = 6
CAST_LO_S, CAST_HI_S = 0.95, 1.95
RANGE = 13
MELEE_S = 1.0
BURST_S = 4.0
AREA_S = 0.05
PERIOD_MAX_S = 4.0
# other casters of level 3 (petram.json ranged_observed): their animation in the window makes a number ambiguous
CASTERS = {"terathan broodwitch", "volt wisp", "fen daemon", "watcher idol", "broken idol"}


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n


def scan(base):
    from replay import timed_packets
    from world.runtime import WorldRuntime
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    anims = collections.deque(maxlen=400)       # (t, serial, key, action, pos)
    effects = collections.deque(maxlen=100)     # (t, type, graphic, hue, src key, dst serial)
    casts = collections.defaultdict(list)       # harpy serial -> [t]
    nums = []                                   # {t, on, v, harpy, d, effect}
    bolts = collections.Counter()               # a harpy's moving effect at one of us: its distance then
    pet_nums = collections.defaultdict(list)    # t rounded -> [(serial, v)]
    for t, d, _src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        me = st.self
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "animation" and e["serial"] != me.serial:
                m = st.mobiles.get(e["serial"])
                if m is None or m.x is None or m.pet:
                    continue
                k = key(m.name)
                anims.append((t, e["serial"], k, e["action"], (m.x, m.y)))
                if k == HARPY and e["action"] == ACTION:
                    casts[e["serial"]].append(t)
            elif ev == "effect":
                src = st.mobiles.get(e["source"])
                effects.append((t, e["type"], e["graphic"], e["hue"], key(src.name) if src else None, e["target"]))
                dst = me if e["target"] == me.serial else st.mobiles.get(e["target"])
                if src is not None and key(src.name) == HARPY and e["type"] == 0 and dst is not None \
                        and (dst is me or dst.pet) and src.x is not None and dst.x is not None:
                    bolts[cheb((src.x, src.y), (dst.x, dst.y))] += 1
            elif (ev == "damage" and int(e.get("amount") or 0) > 0) or (ev == "speech_heard" and e["type"] == 0):
                if ev == "damage":
                    amt = int(e["amount"])
                else:
                    text = e["text"] or ""
                    if not (text.startswith("-") and text[1:].isdigit()):
                        continue
                    amt = int(text[1:])
                s = e["serial"]
                m = st.mobiles.get(s)
                if s == me.serial:
                    on, pos = "Logan", (me.x, me.y)
                elif m is not None and m.pet and m.x is not None:
                    on, pos = m.name, (m.x, m.y)
                else:
                    continue
                win = [a for a in anims if t - CAST_HI_S <= a[0] <= t - CAST_LO_S]
                melee = [a for a in anims if t - MELEE_S <= a[0] <= t and cheb(a[4], pos) <= 1 and a[2] != HARPY]
                harp = [a for a in win if a[2] == HARPY and a[3] == ACTION and cheb(a[4], pos) <= RANGE + 1]
                other = [a for a in win if a[2] in CASTERS]
                who = "harpy" if harp and not melee and not other else "other" if harp else None
                if who is None:
                    continue
                eff = [f"{x[1]}/{x[2]}/{x[3]}" for x in effects if t - 1.0 <= x[0] <= t and x[5] == s]
                nums.append({"t": t, "on": on, "v": amt, "who": who, "harpies": len({a[1] for a in harp}),
                             "d": cheb(harp[-1][4], pos), "effect": eff[-1] if eff else None, "pos": pos,
                             "by": harp[-1][1], "at": harp[-1][4],
                             "team": {**{"Logan": (me.x, me.y)},
                                      **{o.name: (o.x, o.y) for o in st.mobiles.values() if o.pet and o.x is not None}}})
    return casts, nums, bolts


def summarize(tag, casts, nums, bolts):
    gaps = [b - a for ts in casts.values() for a, b in zip(ts, ts[1:]) if b - a <= PERIOD_MAX_S]
    mine = [n for n in nums if n["who"] == "harpy"]
    logan = [n for n in mine if n["on"] == "Logan"]
    pets = [n for n in mine if n["on"] != "Logan"]
    area = sum(1 for n in logan if any(abs(o["t"] - n["t"]) <= AREA_S for o in pets))
    best, best_h = 0, 0
    for n in logan:
        w = [o for o in logan if n["t"] <= o["t"] <= n["t"] + BURST_S]
        s = sum(o["v"] for o in w)
        if s > best:
            best = s
            best_h = len({round(o["t"]) for o in w})
    effs = collections.Counter(n["effect"] for n in logan)

    def q(vs):
        return f"{min(vs)}-{max(vs)} (median {statistics.median(vs):g}, n={len(vs)})" if vs else "-"
    return {"tag": tag, "harpies_casting": len(casts), "casts": sum(len(v) for v in casts.values()),
            "cast_period_s": round(statistics.median(gaps), 2) if gaps else None, "period_n": len(gaps),
            "logan": q([n["v"] for n in logan]), "pets": q([n["v"] for n in pets]), "logan_with_pet_same_tick": area,
            "most_on_logan_4s": best, "numbers_in_it": best_h,
            "effects_on_logan": dict(effs.most_common()), "bolt_distances": dict(sorted(bolts.items())),
            "logan_numbers": [[datetime.datetime.fromtimestamp(n["t"]).strftime("%m-%d %H:%M:%S.%f")[:-4], n["v"],
                               n["d"], n["effect"]] for n in logan]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tags", nargs="*")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--since", default="20261126")
    ap.add_argument("--json")
    a = ap.parse_args()
    tags = a.tags or sorted(f[len("session_"):-len(".jsonl")] for f in os.listdir(a.logs)
                            if f.startswith("session_") and f.endswith(".jsonl") and f[8:16] >= a.since)
    rows = []
    for tag in tags:
        base = os.path.join(a.logs, "session_" + tag)
        if not os.path.exists(base + ".s2c.raw"):
            continue
        try:
            casts, nums, bolts = scan(base)
        except ValueError as e:      # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        if not casts:
            continue
        r = summarize(tag, casts, nums, bolts)
        rows.append(r)
        print(json.dumps({k: v for k, v in r.items() if k != "logan_numbers"}), flush=True)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)


if __name__ == "__main__":
    main()
