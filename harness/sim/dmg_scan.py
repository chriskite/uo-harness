"""Damage on Logan by attacker in live captures, beside the simulator's `player_damage_by` (docs/SIM.md "Mount Petram:
fixing the gaps (2026-11-27)").

    python harness/sim/dmg_scan.py --scenario petram --tags 20261125_150950,20261127_111908 \
        [--window 2026-11-26T22:21:00/2026-11-26T23:21:00 ...] [--area x0,y0,x1,y1] [--level NAME] [--logs DIR] \
        [--bursts N]
    python harness/sim/dmg_scan.py --sim BATCH.jsonl [--bursts N]   # run.py --json: the simulator's, per hour on the level

Each capture is replayed through `WorldRuntime` (`replay.timed_packets`). Counted: every '-N' (speech type 0) over
Logan while he is alive in the area (`--area`, else the scenario's `area`) and inside a `--window` (none: all of it);
hours: one-second samples of the same. Each number goes to one attacker, the first rule that fits:
- **special:** a scenario special with an `action` whose type's animation came `delay_s` (+- SPECIAL_TOL_S, for a
  `repeat` also each `repeat_s` later) before, by one within its `radius` + `reach` (+ 1) of Logan;
- **shot:** an effect (0xC0) on Logan within SHOT_BEFORE_S before or SHOT_AFTER_S after: a moving one's source's type,
  a lightning's (type 1, no source) the latest caster type within SHOT_R whose cast action (its `ranged`
  `cast_action`) came SHOT_CAST_S before it (since 2026-12-14: the volt wisp's spell lands 0.5 s after its bolt, its
  shock at the bolt's instant, from 11-17 tiles; docs/NOTES.md "Mount Petram: the volt wisp's burst and the day's
  shots on Logan (2026-12-14)");
- **ground:** an item of GROUND's graphics put down within GROUND_R of Logan within GROUND_S before (the fungaloid's
  spores: three ticks 0.76 s apart); or Logan on a lava pool's tile (a POOL item there, put down within POOL_S and
  not deleted since: `pool`, the simulator's name for it), at most one number each POOL_GAP_S (its ticks come 1.02 s
  apart; Inferno, docs/NOTES.md "Inferno: dead in a lava pool");
- **melee:** the latest animation of a hostile within 1 of Logan within MELEE_S before;
- **ranged:** the latest animation of a hostile within RANGED_R within RANGED_S before (an animation spammer, a mobile
  with SPAM_N or more in the last second, skipped: the fungaloid's action 4 comes every 0.05 s);
- **red player:** the same for a player (notoriety 6 or a human body);
- **poison** while he is poisoned, else **unknown**.
The ranged rule is a guess where several hostiles animate at once [INFERENCE]; the table shows the kind of each.
`--bursts N`: the N worst 4 s windows on Logan (`bursts`, none overlapping) with their numbers' attackers, and how
many reach BURST_HIGH.
"""
import argparse
import collections
import datetime
import glob
import json
import os
import sys

HARNESS = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(HARNESS)
sys.path.insert(0, HARNESS)

LOGAN = 0x00104A60
SPECIAL_TOL_S = 0.2
GROUND = {27854: "fungaloid"}      # 0x6CCE: the fungaloid's spore cloud on its target's tile (docs/NOTES.md)
GROUND_R = 2
GROUND_S = 1.9
POOL = 0x3735       # the glow on each tile of a dead lava elemental's pool (agent_link.FIELD_GRAPHICS)
POOL_S = 31.0       # ...which lasts 30-31 s
POOL_GAP_S = 0.6    # ...and ticks 1.02 s apart: a second number sooner is another attacker's
MELEE_S = 1.0
RANGED_R = 12
RANGED_S = 2.5
SHOT_BEFORE_S = 0.7
SHOT_AFTER_S = 0.06
SHOT_CAST_S = (0.9, 1.6)
SHOT_R = 18
SPAM_N = 5
BURST_S = 4.0       # bursts(): the window
BURST_HIGH = 60     # ...and the sum on Logan in it run.py and the scan count (docs/SIM.md "Mount Petram: the volt wisp's burst")
HUMAN = {0x190, 0x191, 0x25D, 0x25E, 0x29A, 0x29B, 0x2EE, 0x2EF}


def cheb(a, b):
    return max(abs(a[0] - b[0]), abs(a[1] - b[1]))


def type_key(name, keys):
    n = (name or "").lower()
    for a in ("a ", "an ", "the "):
        if n.startswith(a):
            n = n[len(a):]
    return n if n in keys else None


def specials_by_action(sc) -> dict:
    """{(type, action): [(delay_s + i * repeat_s, reach)]} for the scenario's specials with an animation."""
    out = collections.defaultdict(list)
    for kind, sps in (sc.get("specials") or {}).items():
        for sp in sps if isinstance(sps, list) else ():
            if sp.get("action") is None:
                continue
            delay = sp.get("delay_s", 0.0)
            delay = sum(delay) / 2 if isinstance(delay, list) else delay
            reach = (sp.get("reach") or 0) + (sp.get("radius") or 0) + 1
            for i in range(sp.get("repeat", 1)):
                out[(kind, sp["action"])].append((delay + i * sp.get("repeat_s", 0.0), reach))
    return out


def scan(tag, keys, specials, area, windows, logs=None, casters=None):
    """(seconds on the level, damage by attacker, numbers by attacker, damage by (attacker, rule), every number
    [(t, attacker, n)]). `casters`: {type: its cast action} for the shot rule's lightnings."""
    from replay import timed_packets
    from world.runtime import WorldRuntime
    from world.state import GHOST_BODIES
    now = [0.0]
    rt = WorldRuntime(clock=lambda: now[0])
    st = rt.state
    anims = collections.deque(maxlen=600)          # (t, serial, who, action, pos)
    ground = collections.deque(maxlen=50)          # (t, who, pos)
    shots = collections.deque(maxlen=50)           # (t, who): an effect on Logan and its caster's type
    pending = []                                   # (t, pos, poisoned, n, on a pool): numbers read SHOT_AFTER_S later
    pools, pool_t = {}, [-1e9]                     # serial -> (t, tile) of the lava pool items up; the last pool number
    every = []                                     # (t, who, n)
    casters = casters or {}
    dmg, nums, kinds = collections.Counter(), collections.Counter(), collections.Counter()
    seconds, nxt = 0, 0.0

    def settle(upto):
        while pending and pending[0][0] < upto:
            t0, pos, poisoned, n, on_pool = pending.pop(0)
            who, kind = attribute(t0, pos, anims, ground, specials, poisoned, shots)
            if on_pool and kind not in ("special", "shot", "ground") and t0 - pool_t[0] >= POOL_GAP_S:
                who, kind, pool_t[0] = "pool", "ground", t0
            dmg[who] += n
            nums[who] += 1
            kinds[(who, kind)] += n
            every.append((t0, who, n))
    for t, _d, _s, p in timed_packets(os.path.join(logs or os.path.join(REPO, "logs"), "session_" + tag)):
        now[0] = t
        rt.feed_packet(_d, p)
        settle(t - SHOT_AFTER_S)
        me = st.self
        alive = me.x is not None and getattr(me, "graphic", None) not in GHOST_BODIES
        on = alive and area[0] <= me.x <= area[2] and area[1] <= me.y <= area[3] \
            and (not windows or any(lo <= t <= hi for lo, hi in windows))
        for e in rt.drain_events():
            ev = e["ev"]
            if ev == "animation" and e["serial"] != me.serial:
                m = st.mobiles.get(e["serial"])
                if m is not None and m.x is not None:
                    # a human body that is one of the scenario's creatures is that creature (Inferno's infernal mages,
                    # soldiers, hexgunners: notoriety 3-4), any other hostile one a red player
                    who = type_key(m.name, keys) if m.notoriety != 6 else None
                    if who is None and (m.notoriety == 6 or (m.graphic in HUMAN and m.notoriety not in (1, 2))):
                        who = "red player"
                    if who:
                        anims.append((t, e["serial"], who, e["action"], (m.x, m.y)))
            elif ev == "effect" and e["target"] == me.serial and e["type"] in (0, 1) and me.x is not None:
                m = st.mobiles.get(e["source"]) if e["source"] != me.serial else None
                who = type_key(m.name, keys) if m is not None and not m.pet else None
                if who is None and e["type"] == 1:
                    cast = [a for a in anims if SHOT_CAST_S[0] <= t - a[0] <= SHOT_CAST_S[1]
                            and casters.get(a[2]) == a[3] and cheb(a[4], (me.x, me.y)) <= SHOT_R]
                    who = cast[-1][2] if cast else None
                if who is not None:
                    shots.append((t, who))
            elif ev == "item_seen" and e.get("graphic") in GROUND:
                it = st.items.get(e.get("serial"))
                if it is not None and getattr(it, "x", None) is not None:
                    # the art in a dungeon without that creature (Inferno's level 2: 3 numbers, 88): "ground"
                    who = GROUND[e["graphic"]]
                    ground.append((t, who if who in keys else "ground", (it.x, it.y)))
            elif ev == "item_seen" and e.get("graphic") == POOL:
                it = st.items.get(e.get("serial"))
                if it is not None and getattr(it, "x", None) is not None:
                    pools[e["serial"]] = (t, (it.x, it.y))
            elif ev == "delete":
                pools.pop(e["serial"], None)
            elif ev == "damage" and on and e["serial"] == me.serial and int(e.get("amount") or 0) > 0:
                pending.append((t, (me.x, me.y), bool(me.poisoned), int(e["amount"]),
                                any(t - at <= POOL_S and tile == (me.x, me.y) for at, tile in pools.values())))
            elif ev == "speech_heard" and on and e["serial"] == me.serial and e["type"] == 0:
                text = e["text"] or ""
                if not (text.startswith("-") and text[1:].isdigit()):
                    continue
                pending.append((t, (me.x, me.y), bool(me.poisoned), int(text[1:]),
                                any(t - at <= POOL_S and tile == (me.x, me.y) for at, tile in pools.values())))
        if on and t >= nxt:
            nxt = t + 1.0
            seconds += 1
    settle(float("inf"))
    return seconds, dmg, nums, kinds, every


def attribute(t, me, anims, ground, specials, poisoned, shots=()):
    recent = [a for a in anims if t - RANGED_S - 3.0 <= a[0] <= t]
    for at, s, who, action, pos in reversed(recent):
        for delay, reach in specials.get((who, action), ()):
            if abs(t - at - delay) <= SPECIAL_TOL_S and cheb(pos, me) <= reach:
                return who, "special"
    for at, who in reversed(shots):
        if -SHOT_AFTER_S <= t - at <= SHOT_BEFORE_S:
            return who, "shot"
    for at, who, pos in reversed(ground):
        if 0 <= t - at <= GROUND_S and cheb(pos, me) <= GROUND_R:
            return who, "ground"
    window = [a for a in recent if t - RANGED_S <= a[0] <= t]
    spam = collections.Counter(s for at, s, *_ in recent if t - 1.0 <= at <= t)
    for at, s, who, action, pos in reversed(window):
        if t - at <= MELEE_S and cheb(pos, me) <= 1:
            return who, "melee"
    for at, s, who, action, pos in reversed(window):
        if spam[s] < SPAM_N and cheb(pos, me) <= RANGED_R:
            return who, "ranged"
    return ("poison", "poison") if poisoned else ("unknown", "unknown")


def bursts(hits, span: float = BURST_S, least: int = 0) -> list:
    """The worst `span`-second windows on Logan, none overlapping: from each number on him the sum of his numbers in
    the `span` s from it, the largest first, each window kept unless it overlaps one kept before (docs/SIM.md "Mount
    Petram: the volt wisp's burst"). `hits`: (t, source, n); [(t, total, {source: n})] of those summing `least` or
    more, the worst first. Live (this module's scan) and simulated (run.py's `bursts`) alike."""
    hs = sorted(hits, key=lambda h: h[0])
    cands = []
    j = 0
    for i, (t, _src, _n) in enumerate(hs):
        j = max(j, i)
        while j < len(hs) and hs[j][0] < t + span:
            j += 1
        tot = sum(h[2] for h in hs[i:j])
        if tot >= least:
            cands.append((tot, t, i, j))
    out, taken = [], []
    for tot, t, i, j in sorted(cands, key=lambda c: (-c[0], c[1])):
        if any(abs(t - a) < span for a in taken):
            continue
        taken.append(t)
        by = collections.Counter()
        for h in hs[i:j]:
            by[h[1]] += h[2]
        out.append((t, tot, dict(by.most_common())))
    return out


def window(s):
    lo, hi = s.split("/")
    return tuple(datetime.datetime.fromisoformat(x).timestamp() for x in (lo, hi))


def captures_in(windows, logs) -> list[str]:
    """The tags of the captures (session_<YYYYmmdd_HHMMSS>.jsonl, open from its tag's time to its last write) that overlap
    one of `windows`."""
    out = []
    for path in sorted(glob.glob(os.path.join(logs, "session_*.jsonl"))):
        tag = os.path.basename(path)[len("session_"):-len(".jsonl")]
        try:
            start = datetime.datetime.strptime(tag, "%Y%m%d_%H%M%S").timestamp()
        except ValueError:
            continue
        if any(start < hi and os.path.getmtime(path) > lo for lo, hi in windows):
            out.append(tag)
    return out


def print_table(seconds, dmg, nums=None, kinds=None):
    """The attacker table; `nums` and `kinds` None for the simulator's (run.py keeps damage only)."""
    tot = sum(dmg.values())
    print(f"{seconds} s ({seconds / 3600:.2f} h) on the level, {tot} on Logan, {round(tot * 3600 / max(seconds, 1))} an hour")
    print(f"| attacker | damage | numbers | an hour | share | by |\n|---|---|---|---|---|---|")
    for who, v in dmg.most_common():
        by = ", ".join(f"{k} {n}" for (w, k), n in sorted((kinds or {}).items(), key=lambda kv: -kv[1]) if w == who)
        n = nums[who] if nums is not None else "-"
        print(f"| {who} | {round(v)} | {n} | {round(v * 3600 / max(seconds, 1))} | {100 * v / tot:.1f} % | {by} |")


def print_bursts(seconds, windows, n, label):
    """The `n` worst of `windows` ([(when, total, {attacker: n})], none overlapping) and the count of BURST_HIGH+."""
    high = [w for w in windows if w[1] >= BURST_HIGH]
    print(f"{len(high)} windows of {BURST_S:g} s with {BURST_HIGH}+ on Logan ({len(high) * 3600 / max(seconds, 1):.2f} "
          f"an hour); the worst {n}:")
    print(f"| {label} | on Logan in {BURST_S:g} s | by |\n|---|---|---|")
    for when, tot, by in sorted(windows, key=lambda w: -w[1])[:n]:
        print(f"| {when} | {tot} | {', '.join(f'{k} {v}' for k, v in by.items())} |")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--scenario")
    ap.add_argument("--tags", help="capture tags, comma-separated (default: every capture overlapping a --window)")
    ap.add_argument("--window", action="append", default=[], help="ISO start/end, e.g. 2026-11-27T11:19/2026-11-27T12:51")
    ap.add_argument("--area", help="x0,y0,x1,y1 (default: the scenario's area)")
    ap.add_argument("--sim", action="append", default=[],
                    help="run.py --json output: the simulator's player_damage_by an hour on the level (repeatable)")
    ap.add_argument("--level", help="the scenario's level (its area; scenario.select_level)")
    ap.add_argument("--logs", default=os.path.join(REPO, "logs"), help="the captures' directory (default: the repo's)")
    ap.add_argument("--bursts", type=int, default=0, metavar="N", help="the N worst 4 s windows on Logan")
    a = ap.parse_args()
    if a.sim:
        runs = [json.loads(line) for f in a.sim for line in open(f, encoding="utf-8") if line.strip()]
        runs = [r for r in runs if r.get("seed") is not None and r.get("player_damage_by") is not None]
        hunt = sum(r["hunt_s"] for r in runs)
        dmg = collections.Counter()
        for r in runs:
            dmg.update(r["player_damage_by"])
        print_table(int(hunt), dmg)
        if a.bursts:
            print_bursts(hunt, [(f"seed {r['seed']} {t:.0f} s", n, by) for r in runs for t, n, by in r.get("bursts") or ()],
                         a.bursts, "run, game time")
        return
    from sim import scenario
    sc = scenario.load(a.scenario)
    scenario.select_level(sc, a.level)
    keys = set(sc["creatures"])
    casters = {k: c["ranged"]["cast_action"] for k, c in sc["creatures"].items()
               if c.get("ranged") and c["ranged"].get("cast_action")}
    area = tuple(map(int, a.area.split(","))) if a.area else tuple(sc["area"])
    windows = [window(w) for w in a.window]
    total = [0, collections.Counter(), collections.Counter(), collections.Counter()]
    every = []
    tags = a.tags.split(",") if a.tags else captures_in(windows, a.logs)
    if not tags:
        ap.error("no capture: give --tags, or a --window that holds one")
    for tag in tags:
        s, d, n, k, ev = scan(tag, keys, specials_by_action(sc), area, windows, a.logs, casters)
        total[0] += s
        every += ev
        for i, c in enumerate((d, n, k), 1):
            total[i].update(c)
    print_table(*total)
    if a.bursts:
        print_bursts(total[0], [(datetime.datetime.fromtimestamp(t).strftime("%m-%d %H:%M:%S"), n, by)
                                for t, n, by in bursts(every)], a.bursts, "start")


if __name__ == "__main__":
    main()
