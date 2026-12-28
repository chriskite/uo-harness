"""The 2026-12-27 19:55 death on Tidal Tomb level 3 to a red on the leave up the arrival strip (hunt-20261227-191651-c8d6,
capture session_20261226_112042; docs/NOTES.md "Tidal Tomb level 3: dead to a red on the way to the teleporter up").
Live: at 19:55:12.93 Logan at (7184, 2163, -50), both widows 5 off on a greater razorfin at 8 % hits; Super Razlo Bros
came into view at (7168, 2181) 18 tiles SW, running straight at him. The leave is a level up: onto the --leave-via
teleporter (7161, 2221) first (HuntLoop.leave_up). The walk went 171 steps the long way north round the razorfin, and
when that died (19:55:16.36) it planned again, 70 steps by the short way back south, into the red 12 tiles behind:
beside him at 19:55:19, telekinesis, an explosion potion and two spells, dead at 19:55:25.5, 30 steps on, no rope.

The layout: level 3's scenario spawns (no respawn, no wander), the razorfin and the idle giant combustive zoa at their
live tiles, the scenario spawns within SEEN_R of the live track dropped (live showed none there). The razorfin dies
RAZOR_S after the red's first sight, as live; until then a keep of RAZOR_R round it stands for what sent live's first
route 171 steps the other way (57 without it; [INFERENCE]: fitted, 170 steps with it and 72 from (7181, 2150) once it
is dead). The red takes his live steps for RED_ROUTE's 0.9 s, then comes at us (sim.world.add_red, the mage kit: his
hands were empty).

Per seed, from the leave (HuntLoop.leave_by_gate "urgent", the runner's own flight): dead, or home by the gate; the
walk's seconds, Logan's lowest hits, damage by monsters and by the red, the nearest he came, ropes, pets left behind.

    python harness/sim/fight1955.py <seeds: 1,2,3 or 1-24> [--log] [--trace DIR] [--harness DIR] [--set M.N=V]

--no-keep: without the razorfin's keep. --harness, --set, --trace: as fight2233.
"""
import ast
import contextlib
import importlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:] if __name__ == "__main__" else []
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]


def seeds(arg):
    if "-" in arg:
        a, b = arg.split("-")
        return list(range(int(a), int(b) + 1))
    return [int(s) for s in arg.split(",")]


import crawl  # noqa: E402
import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim import trace  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load, select_level  # noqa: E402
from sim.world import World, cheb  # noqa: E402
STAMP = trace.stamp()

for s in SETS:
    name, value = s.split("=", 1)
    mod, attr = name.rsplit(".", 1)
    m = importlib.import_module(mod)
    if not hasattr(m, attr):
        raise SystemExit(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))

START = (7184, 2163, -50)
PETS = ((7179, 2168), (7179, 2168))
EXTRA = ["--heal-in-place", "--vet-range", "5"]
SEEN_R = 15                                   # a scenario spawn this near the live track: absent
LIVE = [("greater razorfin", (7179, 2169, -50), 0.08, True), ("giant combustive zoa", (7196, 2174, -50), None, False)]
TRACK = [(7184, 2163), (7181, 2150), (7177, 2154), (7182, 2160), (7176, 2171), (7168, 2179)]
RED = "Super Razlo Bros"
RED_AT = (7168, 2181)                         # 19:55:12.93
RED_ROUTE = [(7169, 2180, 0.19), (7170, 2179, 0.21), (7171, 2178, 0.20), (7172, 2177, 0.19), (7173, 2176, 0.21)]
RAZOR_R = 6                                   # the keep round the razorfin while it lives
RAZOR_S = 3.43                                # dead 19:55:16.36
REACT_S = 0.6                                 # live: in view 19:55:12.93, "LEAVING" at 13.5, "All Follow Me" 13.82


def layout(sc):
    """Level 3's spawns with the live two over them -> (spawns, the live ones' indices)."""
    spawns = [dict(s, respawn_s=[99999, 99999]) for s in sc["spawns"]
              if min(cheb(s["at"], t) for t in TRACK) > SEEN_R]
    for key, at, _frac, _on in LIVE:
        spawns.append({"key": key, "at": list(at), "respawn_s": [99999, 99999]})
    return spawns, range(len(spawns) - len(LIVE), len(spawns))


def one(seed, keep=True, trace_dir=None):
    """One run of the flight (seed): its summary, with the runner's log lines (`log`), Logan's hits by source (`hits`)
    and each second's tiles of Logan and the red (`red`)."""
    sc = load("tidal_tomb")
    select_level(sc, "3")
    sc["spawns"], live = layout(sc)
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = list(START)
    sc["reds"] = {**sc["reds"], "enabled": False}            # its levels and the kits; no arrivals
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    w = World(sc, seed=seed)
    pl, pets = w.player, list(w.pets())
    for p, xy in zip(pets, PETS):
        p.x, p.y = xy
    link = SimLink(w, clock)
    for i, (key, at, frac, on) in zip(live, LIVE):
        m = next(m for m in w.mobs.values() if m.kind == "monster" and m.key == key and m.pos[:2] == at[:2])
        if frac is not None:
            m.hits = m.hits_max * frac
        if on:
            razor = m
            m.target, m.threat = pets[0].serial, {pets[0].serial: 50}
            w._warm(m, True)
    tracer = trace.Tracer(w, trace.path_for(trace_dir, STAMP, "fight1955", seed), label="fight1955", seed=seed,
                          epoch=simrun.EPOCH) if trace_dir else None
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    named = [a for p in pets for a in ("--pet", f"0x{p.serial:08X}")]     # 5 off: past the claim at the start
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, EXTRA + named, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits, orig_hurt = [], w.hurt               # (t, source, kind, amount)

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            src = (by.name if by.kind == "red" else by.key) if by is not None else kind
            hits.append((round(w.t - t0, 2), src, by.kind if by is not None else None, round(before - victim.hits)))
        return r
    w.hurt = hurt
    w.add_red(*RED_AT, name=RED, route=list(RED_ROUTE))
    patched = simclock.install(clock)
    store = memory.Memory(db)
    for tp in sc["teleporters"]:               # the live store knows them
        store.teleporter_record(0, tp["from"][0], tp["from"][1], 0, *tp["to"])
    world_tick, t0 = clock.on_advance, w.t
    low, near, track = [pl.hits], [99], []

    def watch(now):
        world_tick(now)
        if razor.alive and w.t - t0 >= RAZOR_S:
            orig_hurt(razor, razor.hits + 1, pets[0])
        if loop is not None and not razor.alive and loop.mover.danger.pop("live", None) is not None:
            loop.mover.replan_requested = True
        low[0] = min(low[0], pl.hits)
        reds = [(r.pos[:2], cheb(r.pos, pl.pos)) for r in w.reds.mobs()]
        near[0] = min([near[0], *(d for _, d in reds)])
        if int(w.t - t0) > len(track):
            track.append((int(w.t - t0), pl.pos[:2], reds))
    clock.on_advance = watch
    out, res, loop = io.StringIO(), {}, None
    try:
        with contextlib.redirect_stdout(tracer.tee(out) if tracer else out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            loop.crawl = crawl.Crawl(loop, crawl.load_prior(store.con, loop.spot))    # its keeps (the razorfin's zone)
            loop.fleeing = True
            loop.crawl.setup(loop.state())
            if keep:
                loop.mover.danger["live"] = (razor.pos[:2], RAZOR_R)
            clock.advance(REACT_S)
            try:
                res = loop.leave_by_gate("urgent")
            except Abort as e:
                res = {"ok": False, "error": f"aborted: {str(e)[:80]}"}
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    log = out.getvalue().splitlines()
    left = w.metrics.get("pets_left", 0)
    result = {"seed": seed, "dead": w.metrics["deaths"],
              "gate": tuple(res.get("gate") or ()) if res.get("ok") and pl.alive and not pl.ghost else None,
              "why": None if res.get("ok") else (res.get("error") or "")[:80], "walk_s": round(w.t - t0, 1),
              "low": round(low[0]), "by_monsters": sum(h[3] for h in hits if h[2] == "monster"),
              "by_red": sum(h[3] for h in hits if h[2] == "red"), "red_near": near[0],
              "up": any("teleported to" in ln for ln in log), "ropes": sum("rope to" in ln for ln in log),
              "pets_left": len(left) if isinstance(left, list) else left, "log": log, "hits": hits, "red": track}
    if tracer is not None:
        tracer.close({k: v for k, v in result.items() if k not in ("log", "hits", "red")})
    return result


if __name__ == "__main__":
    POS = [a for i, a in enumerate(ARGS) if not a.startswith("--")
           and (i == 0 or ARGS[i - 1] not in ("--harness", "--set", "--trace"))]
    TRACE = ARGS[ARGS.index("--trace") + 1] if "--trace" in ARGS else None
    rows = []
    for s in seeds(POS[0]) if POS else [1]:
        r = one(s, keep="--no-keep" not in ARGS, trace_dir=TRACE)
        log, hl, red = r.pop("log"), r.pop("hits"), r.pop("red")
        rows.append(r)
        print(r, flush=True)
        if "--log" in ARGS:
            print("    HITS", hl)
            print("    RED", red)
            print("\n".join("    " + line[:220] for line in log))
    n = len(rows)
    if n > 1:
        def med(k):
            return sorted(r[k] for r in rows)[n // 2]
        print(f"all {n}{' (' + ' '.join(SETS) + ')' if SETS else ''}: deaths {sum(r['dead'] for r in rows)}, out by the "
              f"gate {sum(r['gate'] is not None for r in rows)}, up the teleporter {sum(r['up'] for r in rows)}, lowest "
              f"hits median {med('low')}, damage by monsters {sum(r['by_monsters'] for r in rows)}, by the red "
              f"{sum(r['by_red'] for r in rows)}, walk s median {med('walk_s')}, ropes {sum(r['ropes'] for r in rows)}, "
              f"pets left {sum(r['pets_left'] for r in rows)}")
