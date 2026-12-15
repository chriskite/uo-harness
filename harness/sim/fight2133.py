"""The 21:33 death on Mount Petram level 1 (hunt-20261214-212535-2d8f, a level 3 run's walk in; capture
session_20261214_173716, 2026-12-14) in the simulator (docs/NOTES.md "Mount Petram: dead dashing past an amber elemental
(2026-12-14 21:33)"). The live team (phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, the
walk in's first leg (HuntLoop.walk_in_legs) to the north strip (5517, 2780) from where Logan was at 21:33:50.6, the
pets on follow beside him, the four idols round the strip and the amber elemental where the capture had them, idle, no
respawns; the amber elemental at its live 56 % hits, woken (its war flag) only with Logan within AMBER_WAKE_R of it, as
live (at 2, 21:33:55.32: it stood on its ledge at z 10 by the way in, unseen until then; its other live wakes came at
9-10). An error out of the walk goes to HuntLoop.on_error (the escape), as the runner's main does.

Live: the walk on follow down the way in, the amber elemental's war flag 2 tiles off, its swing -23 at (5520, 2784) 4
steps from the strip, "attacked 4 steps from it; through it now" (dash_blocker leaves out a monster beside us), 1.52 s
standing beside it ('All Follow Me' 0.43 s after the hit, the potion 0.66 s later), its shards -32 and the beside broken
idol's volley -15 -15 there, then the three steps to (5517, 2781) and the step onto the strip under two more volleys
(-15 -17, -7): dead on the strip tile 3.0 s after its swing, carried through to level 2.

Every run is the week's Challenger week (scenario.load(week="challenger")); a special takes no week factor in the
simulator (its numbers are the normal week's), so the amber elemental's shards here are its Challenger numbers
(SHARDS_X: the measured Challenger / normal ratio, docs/NOTES.md).

Per seed: death, through the strip (on level 2), Logan's lowest hits, the damage on him by source, his hits at the step
through, the seconds from the amber elemental's first number on him to the teleport, the seconds he stood beside it,
the pets left on level 1, the runner's pet commands on the walk ("G" 'All Guard Me', "F" 'All Follow Me', "K" 'All
Kill', seconds from the start); then the totals.

    python harness/sim/fight2133.py <seeds> [--log] [--seconds S] [--harness DIR]

--harness runs another checkout's runner (a snapshot, with this simulator copied in) for a before/after comparison.
"""
import contextlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:]
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)


def seeds(arg):
    if "-" in arg:
        a, b = arg.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(s) for s in arg.split(",")]


POS = [a for i, a in enumerate(ARGS)
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds"))]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECONDS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 60.0

import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

TEAM = "phoenix_incubus"
WEEK = "challenger"                          # Mount Petram is the week's Challenger dungeon (2026-12-11 to 12-17)
AREA = [5502, 2750, 5643, 2830]              # level 1
# the live command's arguments; the live runner's human profile ("normal", seeded by --seed): its reaction times are
# the live dash's 0.43 s to 'All Follow Me' and the potion's stand (--human off left that stand 0.2 s shorter)
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "normal"]
STRIP = (5517, 2780)
# 21:33:50.61: Logan at (5541, 2790) on 100 hits, the pets beside him on follow (the walk's), the last speech the
# 'All Follow Me' at home 21:33:31; the four idols and the amber elemental idle where the capture had them
START = (5541, 2790, 0)
PETS = {"Bussin": ((5542, 2790, 0), 0.97), "AlaFlambe": ((5542, 2790, 0), 0.98)}
SPOKE_AGO_S = 19.6
IDOLS = [("watcher idol", (5524, 2777, 0), 1.0), ("broken idol", (5519, 2784, 10), 0.89),
         ("broken idol", (5516, 2782, 2), 1.0), ("watcher idol", (5511, 2792, 10), 0.99)]
AMBER = ("amber elemental", (5519, 2784, 10), 0.56)
AMBER_WAKE_R = 2                             # its live war flag with Logan 2 off (21:33:55.32)
# each idol's live war flag, seconds after the amber elemental's, on Logan (IDOLS index, seconds), each woken then if the
# world hasn't: the broken idol beside it 55.84, the strip's west broken idol 56.51, the east watcher idol 57.29 (the
# south-west watcher idol never woke); their first volleys 0.60-0.67 s after each flag, all three early ones
WAKES = [(1, 0.52), (2, 1.19), (0, 1.97)]
SHARDS_X = 1.5                               # its shards' Challenger numbers over the normal week's (docs/NOTES.md)
IDOL_KEYS = ("watcher idol", "broken idol")


class Stop(BaseException):
    """The replay's end (Logan dead, on level 2 a while, or SECONDS gone): out through the runner, past its excepts."""


def one(seed):
    sc = load("petram", week=WEEK)
    simpets.select(sc, TEAM, None, None)
    sc["area"] = list(AREA)
    layout = IDOLS + [AMBER]
    sc["spawns"] = [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at, _f in layout]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = list(START)
    sc["others"] = {**(sc.get("others") or {}), "enabled": False}
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, ((x, y, z), frac) in PETS.items():
        p = pets[name]
        p.x, p.y, p.z = x, y, w.stand_z(x, y, z)
        p.hits = p.hits_max * frac
        p.mode = "follow"
    said = []                                # the runner's pet commands: (t, "G" / "F" / "K")
    speech0 = w._speech

    def speech_seen(p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        if text in ("all guard me", "all follow me", "all kill"):
            said.append((w.t, text))
        speech0(p)
    w._speech = speech_seen
    w.speech_t = w.t - SPOKE_AGO_S
    mobs = [m for m in w.mobs.values() if m.kind == "monster"]
    for m in mobs:
        i = m.spawn
        key, at, frac = layout[i]
        m.x, m.y, m.z = at
        m.home = at
        m.hits = m.spec["hits"] * frac
    amber = next(m for m in mobs if m.key == AMBER[0])
    amber.spec = {**amber.spec, "aggro_range": 0,           # no wake of the world's own: AMBER_WAKE_R's (watch)
                  "specials": [{**sp, "damage_pet": [v * SHARDS_X for v in sp["damage_pet"]],
                                "damage_player": [v * SHARDS_X for v in sp["damage_player"]]}
                               if sp.get("id") == "shards" else sp for sp in amber.spec.get("specials", [])]}
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10) + ["--memory", db, "--seed", str(seed)])
    hits = []                                # (t, source, kind, amount)
    pet_hits = {}                            # pet name -> damage on it
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits)))
        elif victim.kind == "pet" and before != victim.hits:
            pet_hits[victim.name] = pet_hits.get(victim.name, 0) + round(before - victim.hits)
        return r
    w.hurt = hurt
    low, last, t0, down, at_step, beside, nearest = [pl.hits], [w.t], w.t, [None], [None], [0.0], [99]
    woke, wakes = [None], list(WAKES)
    world_tick = clock.on_advance

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if pl.ghost or not pl.alive or w.t - t0 > SECONDS:
            raise Stop()
        if pl.y <= AREA[3]:
            nearest[0] = min(nearest[0], cheb(amber.pos, pl.pos))
        if amber.alive and not amber.warmode and cheb(amber.pos, pl.pos) <= AMBER_WAKE_R and pl.y <= AREA[3]:
            amber.target, amber.threat = pl.serial, {pl.serial: 50}      # live: its war flag 2 off him, on him
            w._warm(amber, True)
            woke[0] = w.t
        while woke[0] is not None and wakes and w.t - woke[0] >= wakes[0][1]:
            i, _s = wakes.pop(0)
            m = next(m for m in mobs if m.spawn == i)
            if m.alive and not m.warmode and pl.y <= AREA[3]:
                m.target, m.threat = pl.serial, {pl.serial: 50}
                w._warm(m, True)
        if pl.y > AREA[3]:
            if down[0] is None:
                at_step[0] = pl.hits
            down[0] = down[0] or w.t
            if w.t - down[0] > 3.0:
                raise Stop()
        elif amber.alive and amber.warmode and cheb(amber.pos, pl.pos) <= 1:
            beside[0] += w.t - last[0]
        last[0] = w.t
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    why = None
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.team.said_t = clock.monotonic() - SPOKE_AGO_S
            try:
                try:
                    loop.walk_in_legs([STRIP])
                except Abort as e:
                    why = str(e)[:90]
                    loop.on_error(e)
                while True:                  # through, or the runner gone: the world runs on to the replay's end
                    clock.advance(0.25)
            except Stop:
                pass
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, kind, n in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    am = [h for h in hits if h[1] == AMBER[0]]
    left = [p.name for p in pets.values() if p.alive and not p.ghost and p.y <= AREA[3]] if down[0] is not None else []
    code = {"all guard me": "G", "all follow me": "F", "all kill": "K"}
    return {"seed": seed, "dead": w.metrics["deaths"], "through": down[0] is not None,
            "s": round((down[0] or w.t) - t0, 1), "low": round(low[0]), "taken": sum(h[3] for h in hits), "by": by,
            "amber": sum(h[3] for h in am), "pets": pet_hits,
            "step_hits": None if at_step[0] is None else round(at_step[0]),
            "amber_to_tp": round(down[0] - am[0][0], 1) if down[0] is not None and am else None,
            "beside_s": round(beside[0], 1), "nearest": nearest[0], "left": left, "pets_dead": sum(not p.alive or p.ghost for p in pets.values()),
            "said": " ".join(f"{code[x]}{t - t0:.1f}" for t, x in said),
            "amber_hits": round(amber.hits / amber.spec["hits"] * 100), "why": why, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    thr = [r for r in rows if r["through"]]
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, through {len(thr)}, "
            f"lowest hits median {sorted(r['low'] for r in rows)[n // 2]} min {min(r['low'] for r in rows)} (under 50: "
            f"{sum(r['low'] < 50 for r in rows)}), "
            f"damage on Logan {sum(r['taken'] for r in rows)} (mean {sum(r['taken'] for r in rows) / n:.0f}), "
            f"from the amber elemental mean {sum(r['amber'] for r in rows) / n:.0f}, "
            f"seconds beside it mean {sum(r['beside_s'] for r in rows) / n:.1f}, "
            f"hits at the step median {sorted(r['step_hits'] for r in thr)[len(thr) // 2] if thr else None}, "
            f"seconds to the teleport median {sorted(r['s'] for r in thr)[len(thr) // 2] if thr else None}, "
            f"pets left on level 1 {sum(len(r['left']) for r in rows)} (runs {sum(bool(r['left']) for r in rows)}), "
            f"pets dead {sum(r['pets_dead'] for r in rows)}, on the pets {sum(sum(r['pets'].values()) for r in rows)}, "
            f"errors {sum(r['why'] is not None for r in rows)}; by source "
            f"{dict(sorted(tot.items(), key=lambda kv: -kv[1]))}")


if __name__ == "__main__":
    rows = []
    for s in SEEDS:
        r = one(s)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print(r)
        if SHOW_LOG:
            print("    HITS", hl)
            print("\n".join("    " + line[:170] for line in log))
    if len(rows) > 1:
        print(summary(rows))
