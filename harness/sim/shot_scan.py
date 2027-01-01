"""One caster type's casts and what they land on us in live captures (docs/NOTES.md "Mount Petram: the volt wisp's
burst and the day's shots on Logan (2026-12-14)"): how often one casts, at which of us and from how far, the numbers
at its effects' instant (the volt wisp's shock) and after them (the spell), in its sight or not, and the most on Logan
in 4 s.

    python harness/sim/shot_scan.py --logs <main checkout>/logs [--type "volt wisp"] [--since 20261125] [TAG ...]
                                    [--json OUT]

Each capture is replayed through `WorldRuntime`; every 0xC0 effect is read from the packets (the runtime keeps only
those on Logan). A cast is the type's animation `--action` (default its `petram.json` `ranged_observed.cast_action`).
A shot: the effects one of the type sends at us at one instant (within GROUP_S): moving effects (type 0) of its own
graphic and hue (`ranged_observed.effect`; without one any) leaving it for one of us, or lightnings (type 1) on us
CAST_LO_S-CAST_HI_S after one of the type within RANGE + 1 cast and no other caster type of the level animated then.
"Us": Logan and his pets (green to him, OURS_NOTO). A shot's victims are
those of us an effect went to; each of us present is counted targeted or not by his Chebyshev distance from the
caster and by its sight of him (los.Sight on the walk map at the surface z). Its numbers: on each of us within
SHOCK_S of the effects (the instant: the wisp's shock rides it, "You have been shocked and cannot move!") and
LAND_LO_S-LAND_HI_S after them (the spell's landing: a bolt 0.5 s, a lightning 0.2-0.3 s).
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

CAST_LO_S, CAST_HI_S = 0.9, 1.6    # cast action to the effect (cast_scan: 1.15-1.23 s)
GROUP_S = 0.05                     # one caster's effects this close together are one shot
SHOCK_S = 0.06                     # a number this close to the effects is their instant's
LAND_LO_S, LAND_HI_S = 0.15, 0.7   # ...and the spell's landing after them
RANGE = 18
BURST_S = 4.0
PERIOD_MAX_S = 4.0
WAR_FLAG = 0x40                    # a mobile's war mode (0x77/0x78 flags)
SHOCKED = "You have been shocked and cannot move!"
# the level's casters (petram.json ranged_observed): another type animating in the cast window makes a lightning ambiguous
CASTERS = {"terathan broodwitch": 4, "volt wisp": 3, "witch harpy": 6, "fen daemon": 12, "watcher idol": 4,
           "broken idol": 4}
OURS_NOTO = 2                      # our pets are green to us; another player's are blue (an incubus of his: noto 1)
BANDS = ((0, 2), (3, 5), (6, 8), (9, 11), (12, 13), (14, 15), (16, 18), (19, 99))


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def key(name):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n


def band(d):
    return next(f"{lo}-{hi}" if hi < 99 else f"{lo}+" for lo, hi in BANDS if lo <= d <= hi)


def scan(base, kind, action, graphic, hue, reach=RANGE):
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
    casts = collections.defaultdict(list)          # caster serial -> [t]
    anims = collections.deque(maxlen=400)          # (t, serial, key, action, pos)
    shots = []
    shocked = []                                   # t of the shocked line on Logan
    exposure = [0.0]                               # s Logan stood within `reach` of one of the type in war mode
    last = [None]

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
        out = {"Logan": (me.x, me.y, me.z)} if me.x is not None else {}
        for o in st.mobiles.values():
            if o.pet and o.notoriety == OURS_NOTO and o.x is not None:
                out[o.name] = (o.x, o.y, o.z)
        return out

    def ours(serial):
        if serial == st.self.serial:
            return "Logan"
        m = st.mobiles.get(serial)
        return m.name if m is not None and m.pet and m.notoriety == OURS_NOTO else None

    def shot(t, m, victim, how):
        last = shots[-1] if shots else None
        if last is not None and last["caster"] == m.serial and t - last["t"] <= GROUP_S:
            last["victims"].append(victim)
            return
        tm = team()
        src = (m.x, m.y, m.z)
        shots.append({"t": t, "caster": m.serial, "at": src[:2], "victims": [victim], "how": how,
                      "team": {n: list(p[:2]) for n, p in tm.items()}, "dist": {n: cheb(src, p) for n, p in tm.items()},
                      "sight": {n: sees(src, p) for n, p in tm.items()}, "shock": {}, "land": {}})

    for t, d, _src, p in timed_packets(base):
        now[0] = t
        rt.feed_packet(d, p)
        me = st.self
        if last[0] is not None and me.x is not None and t - last[0] <= 1.0 and any(
                o.x is not None and not o.pet and (o.flags or 0) & WAR_FLAG and key(o.name) == kind
                and cheb((o.x, o.y), (me.x, me.y)) <= reach for o in st.mobiles.values()):
            exposure[0] += t - last[0]
        last[0] = t
        if d == S2C and p and p[0] == 0xC0:
            f = parse_packet(S2C, p)
            who = ours(f.get("target"))
            m = st.mobiles.get(f.get("source"))
            if who is None:
                pass
            elif f.get("type") == 0 and m is not None and not m.pet and key(m.name) == kind and m.x is not None \
                    and (graphic is None or f.get("graphic") == graphic) and (hue is None or f.get("hue") == hue):
                shot(t, m, who, "bolt")
            elif f.get("type") == 1:
                at = team().get(who)
                win = [a for a in anims if CAST_LO_S <= t - a[0] <= CAST_HI_S and at is not None]
                mine = [a for a in win if a[2] == kind and a[3] == action and cheb(a[4], at) <= RANGE + 1]
                other = [a for a in win if a[2] in CASTERS and a[2] != kind and a[3] == CASTERS[a[2]]]
                if mine and not other and (m := st.mobiles.get(mine[-1][1])) is not None and m.x is not None:
                    shot(t, m, who, "lightning")
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "animation" and e["serial"] != st.self.serial:
                m = st.mobiles.get(e["serial"])
                if m is None or m.x is None or m.pet:
                    continue
                k = key(m.name)
                anims.append((t, e["serial"], k, e["action"], (m.x, m.y)))
                if k == kind and e["action"] == action:
                    casts[e["serial"]].append(t)
            elif (ev == "damage" and int(e.get("amount") or 0) > 0) or (ev == "speech_heard" and e["type"] == 0):
                if ev == "damage":
                    amt = int(e["amount"])
                else:
                    text = e["text"] or ""
                    if text == SHOCKED:
                        shocked.append(t)
                        continue
                    if not (text.startswith("-") and text[1:].isdigit()):
                        continue
                    amt = int(text[1:])
                who = ours(e["serial"])
                if who is None:
                    continue
                for s in shots[-6:]:
                    dt = t - s["t"]
                    if -SHOCK_S <= dt <= SHOCK_S and who not in s["shock"]:
                        s["shock"][who] = amt
                    elif LAND_LO_S <= dt <= LAND_HI_S and who not in s["land"]:
                        s["land"][who] = amt
    for s in shots:
        s["shocked_line"] = any(abs(x - s["t"]) <= SHOCK_S for x in shocked)
    return casts, shots, exposure[0]


def summarize(tag, casts, shots, exposure_s=0.0):
    gaps = [b - a for ts in casts.values() for a, b in zip(ts, ts[1:]) if b - a <= PERIOD_MAX_S]
    landed = [s for s in shots if s["land"] or s["shock"]]
    reach = collections.defaultdict(lambda: [0, 0, 0, 0])   # band -> [targeted, present, targeted out of sight, out of sight]
    for s in shots:
        for n, dv in s["dist"].items():
            r = reach[band(dv)]
            r[1] += 1
            r[0] += n in s["victims"]
            if s["sight"].get(n) is False:
                r[3] += 1
                r[2] += n in s["victims"]
    logan_land = [s["land"]["Logan"] for s in landed if "Logan" in s["land"]]
    pets_land = [v for s in landed for n, v in s["land"].items() if n != "Logan"]
    shock_logan = [s["shock"]["Logan"] for s in landed if "Logan" in s["shock"]]
    shock_pets = [v for s in landed for n, v in s["shock"].items() if n != "Logan"]
    hits = sorted([(s["t"], v) for s in landed for n, v in s["shock"].items() if n == "Logan"]
                  + [(s["t"] + 0.5, v) for s in landed for n, v in s["land"].items() if n == "Logan"])
    best = max((sum(v for t2, v in hits if t <= t2 < t + BURST_S) for t, _ in hits), default=0)
    by_caster = collections.defaultdict(list)
    for s in shots:
        by_caster[s["caster"]].append(s["t"])
    gaps_us = sorted(b - a for ts in by_caster.values() for a, b in zip(ts, ts[1:]) if b - a <= 10)
    with_logan = [s for s in shots if "Logan" in s["dist"]]

    def q(vs):
        return f"{min(vs)}-{max(vs)} (median {statistics.median(vs):g}, n={len(vs)})" if vs else "-"
    return {"tag": tag, "casting": len(casts), "casts": sum(len(v) for v in casts.values()),
            "cast_period_s": round(statistics.median(gaps), 2) if gaps else None,
            "shots_at_us": len(shots), "landed": len(landed),
            "shot_gap_s": round(statistics.median(gaps_us), 2) if gaps_us else None, "shot_gap_n": len(gaps_us),
            "victims_per_shot": dict(sorted(collections.Counter(len(s["victims"]) for s in shots).items())),
            "logan_targeted": sum("Logan" in s["victims"] for s in with_logan), "logan_present": len(with_logan),
            "logan_alone": sum(s["victims"] == ["Logan"] for s in shots),
            "by": dict(collections.Counter(s["how"] for s in shots)),
            # by distance from the caster: targeted / present, and of them out of its sight by our map
            "targeted_by_distance": {k: f"{v[0]}/{v[1]} (out of sight {v[2]}/{v[3]})" for k, v in
                                     sorted(reach.items(), key=lambda kv: int(kv[0].split("-")[0].rstrip("+")))},
            "shock": {"shots": sum(1 for s in landed if s["shock"]), "logan": q(shock_logan), "pets": q(shock_pets),
                      "line_on_logan": sum(1 for s in shots if s["shocked_line"] and "Logan" in s["shock"])},
            "land_logan": q(logan_land), "land_pets": q(pets_land),
            "logan_hit_out_of_sight": sum(1 for s in landed if ("Logan" in s["land"] or "Logan" in s["shock"])
                                          and s["sight"].get("Logan") is False),
            "most_on_logan_4s": best,
            # Logan within --reach of one of the type in war mode (flags 0x40): the seconds, and its shots at him then
            # (the simulator's every_s with all_r on its fights: one shot every exposure / shots)
            "logan_exposed_s": round(exposure_s), "logan_shots": sum("Logan" in s["victims"] for s in shots),
            "logan_shot_every_s": round(exposure_s / max(1, sum("Logan" in s["victims"] for s in shots)), 1),
            "logan_rows": [[datetime.datetime.fromtimestamp(s["t"]).strftime("%m-%d %H:%M:%S.%f")[:-4], s["how"],
                            sorted(s["victims"]), s["dist"].get("Logan"), s["sight"].get("Logan"),
                            s["shock"].get("Logan"), s["land"].get("Logan"),
                            {n: v for n, v in s["land"].items() if n != "Logan"}]
                           for s in shots if "Logan" in s["dist"] and s["dist"]["Logan"] <= RANGE]}


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("tags", nargs="*")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"))
    ap.add_argument("--since", default="20261125")
    ap.add_argument("--type", default="volt wisp")
    ap.add_argument("--action", type=int, default=None)
    ap.add_argument("--reach", type=int, default=None, help="Logan's exposure: within this of one in war mode "
                    "(default the type's all_r, else its range, else RANGE)")
    ap.add_argument("--json")
    a = ap.parse_args()
    sc = json.load(open(os.path.join(HARNESS, "data", "sim", "petram.json"), encoding="utf-8"))
    ro = (sc.get("ranged_observed") or {}).get(a.type) or {}
    action = a.action if a.action is not None else ro.get("cast_action", CASTERS.get(a.type))
    eff = ro.get("effect") or {}
    tags = a.tags or sorted(f[len("session_"):-len(".jsonl")] for f in os.listdir(a.logs)
                            if f.startswith("session_") and f.endswith(".jsonl") and f[8:16] >= a.since)
    rows = []
    for tag in tags:
        base = os.path.join(a.logs, "session_" + tag)
        if not os.path.exists(base + ".s2c.raw"):
            continue
        try:
            casts, shots, exposed = scan(base, a.type, action, eff.get("graphic"), eff.get("hue"),
                                         a.reach or ro.get("all_r") or ro.get("range") or RANGE)
        except ValueError as e:      # a capture whose rows don't match its raw packets
            print(f"{tag}: skipped ({e})", file=sys.stderr)
            continue
        if not casts:
            continue
        r = summarize(tag, casts, shots, exposed)
        rows.append(r)
        print(json.dumps({k: v for k, v in r.items() if k != "logan_rows"}), flush=True)
    if a.json:
        with open(a.json, "w", encoding="utf-8") as f:
            json.dump(rows, f, indent=1)


if __name__ == "__main__":
    main()
