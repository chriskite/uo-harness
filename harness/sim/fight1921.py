"""The 2026-12-14 19:21 death on the Ossuary's level 2 to three reds (hunt-20261214-185510-e877, capture
session_20261214_173716; docs/NOTES.md "The Ossuary: dead to three reds on level 2"). Live: at 19:21:03.22 Logan at
(5648, 1340, -40) with Bussin and AlaFlambe beside him; Baltic Playboy and HawkerDaemon came into view at (5642, 1322)
and (5643, 1322), 18 tiles north, Sparkus behind them at 19:21:06.23. "LEAVING by the moongate": level 2's only gate,
the crimson (5672, 1277), lies past them ("a dead end: past them at once"), and the way round them is 179-194 steps
west and north. The rope went 7 tiles west to (5641, 1340), the mouth of the corridor they were running down, and the
walk went south along it with them 2-7 tiles behind. Baltic Playboy's An Ex Por (06.73) paralyzed him at (5641, 1347)
08.37 ("held in place; waiting it out"); the three cast Vas Ort Flam (09.50, 09.51, 11.24) and Corp Por (11.97,
12.61) and held them; at 14.38 the first landed (the Paralyze broke, "free to move again after 5.6 s") and five spells
took 100 -> 0 in 0.68 s, one heal potion (+25) between them. Dead 19:21:15.06.

The layout: level 2's scenario spawns (no respawn, no wander), those within SEEN_R of Logan's live track since his
arrival on the level this visit (19:12:37) dropped as cleared or absent, the two monsters live had in view where they
stood (the lich magus at 14 tiles, an ossuarian lion warrior that came to (5642, 1323) at 19:21:07). The reds walk
their live tiles and step times until Logan's rope (19:21:05.59), then come at us with the scenario's mage kit (the
Ossuary's: sim.reds `kits_update`; its Paralyze dump), each its live first spell (Baltic Playboy An Ex Por, the other
two Vas Ort Flam) and its live hands (Sparkus a spellbook, the other two empty). The runner starts REACT_S after the
first sight, as live.

Per seed, from the leave (HuntLoop.leave_by_gate "urgent", the runner's own flight): dead or through the gate, the
walk's seconds, Logan's lowest hits, damage on him by source, the nearest a red came, the seconds he stood paralyzed
(`held_s`) and the Paralyzes, the runner's "held in place" waits, ropes.

    python harness/sim/fight1921.py <seeds: 1,2,3 or 1-24> [--pouch S] [--log] [--trace DIR] [--harness DIR]
        [--set M.N=V]

--pouch S (a what-if, not the runner's): every Paralyze on Logan broken S s in by a 1-hit blast, as a trapped pouch's
pop breaks one (knowledge #1260, #9808); what breaking the hold would be worth. --harness runs another checkout's
runner (a snapshot, with this simulator copied in) for a before/after comparison; --set changes a runner constant for
the runs (as run.py's).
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


import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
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
        raise ValueError(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))

TEAM = "AlaFlambe, Bussin"                    # live: Bussin (incubus) and AlaFlambe (phoenix)
START = (5648, 1340, -40)
PETS = {"Bussin": ((5647, 1340), 1.0), "AlaFlambe": ((5647, 1340), 0.95)}   # one tile W of him, 19:21:03
EXTRA = ["--heal-in-place", "--vet-range", "5"]
SPELLBOOK = [[0x0EFA, 1, 1]]                  # Sparkus held one (layer 1); the other two nothing in hand
SEEN_R = 15                                   # a scenario spawn this near the live track and not seen live: absent
# (type, (x, y, z)): the monsters live had in view in 19:21:03-15 (the capture's 0x77/0x20), asleep
LIVE = [("lich magus", (5662, 1328, -20)),
        ("ossuarian lion warrior", (5642, 1323, -40))]
# Logan's live track on level 2 this visit (19:12:37-19:21:03, a point every 6 tiles), for the spawns live showed absent
TRACK = [(5689, 1248), (5683, 1247), (5679, 1241), (5678, 1235), (5674, 1229), (5678, 1235), (5677, 1241), (5671, 1244),
         (5665, 1243), (5665, 1249), (5665, 1255), (5665, 1261), (5665, 1267), (5663, 1273), (5657, 1278), (5662, 1272),
         (5665, 1266), (5663, 1272), (5658, 1278), (5652, 1278), (5648, 1284), (5646, 1290), (5640, 1296), (5636, 1302),
         (5633, 1308), (5635, 1314), (5629, 1314), (5623, 1314), (5629, 1314), (5633, 1320), (5633, 1326), (5638, 1332),
         (5639, 1338), (5639, 1344), (5639, 1350), (5633, 1353), (5629, 1347), (5633, 1353), (5639, 1352), (5640, 1346),
         (5646, 1342), (5652, 1340), (5646, 1343), (5641, 1349), (5637, 1355), (5631, 1351), (5630, 1345), (5624, 1342),
         (5630, 1344), (5633, 1350), (5639, 1353), (5645, 1356), (5651, 1356), (5657, 1356), (5651, 1354), (5645, 1354),
         (5639, 1356), (5633, 1353), (5627, 1353), (5621, 1353), (5615, 1353), (5621, 1351), (5627, 1351), (5633, 1353),
         (5639, 1354), (5645, 1356), (5651, 1356), (5657, 1356), (5663, 1356), (5669, 1350), (5663, 1355), (5657, 1355),
         (5651, 1355), (5645, 1355), (5640, 1349), (5640, 1343), (5640, 1337), (5642, 1331), (5636, 1329), (5638, 1335),
         (5639, 1341), (5639, 1347), (5638, 1353), (5632, 1352), (5638, 1353), (5640, 1347), (5642, 1341), (5641, 1335),
         (5647, 1332), (5653, 1329), (5659, 1329), (5665, 1329), (5659, 1329), (5653, 1330), (5647, 1330), (5641, 1332),
         (5640, 1338), (5640, 1344), (5640, 1350), (5634, 1353), (5628, 1354), (5622, 1354), (5624, 1348), (5630, 1350),
         (5636, 1354), (5642, 1356), (5639, 1350), (5639, 1344), (5639, 1338), (5645, 1340), (5648, 1340)]
# (x, y, seconds after the one before), single steps; t 0 = 19:21:03.22, Baltic Playboy's first sight. Each to its
# tile at Logan's rope (19:21:05.59); then it comes at us.
BALTIC_AT = (5642, 1322)
BALTIC = [(5642, 1323, 0.21), (5642, 1324, 0.19), (5642, 1325, 0.22), (5641, 1326, 0.29), (5640, 1327, 0.21),
          (5640, 1328, 0.28), (5640, 1329, 0.21), (5640, 1330, 0.21), (5640, 1331, 0.18), (5640, 1332, 0.20),
          (5640, 1333, 0.20)]
HAWKER_T, HAWKER_AT = 0.11, (5643, 1322)
HAWKER = [(5643, 1323, 0.20), (5643, 1324, 0.20), (5643, 1325, 0.20), (5643, 1326, 0.20), (5642, 1327, 0.30),
          (5641, 1328, 0.22), (5640, 1329, 0.18), (5640, 1330, 0.53), (5640, 1331, 0.22), (5640, 1332, 0.18)]
SPARKUS_T, SPARKUS_AT = 3.01, (5642, 1322)    # 19:21:06.23, the AI from there
REACT_S = 0.68                                # live: in view 19:21:03.22, "All Follow Me" 19:21:03.90


def layout(sc):
    """Level 2's spawns without the ones live showed cleared or absent, the live monsters added where they stood."""
    keep = [dict(s, respawn_s=[99999, 99999]) for s in sc["spawns"]
            if min(cheb(s["at"], t) for t in TRACK) > SEEN_R]
    return keep + [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at in LIVE]


def one(seed, trace_dir=None, reds_log=False, pouch_s=None):
    """One run of the flight (seed): its summary, with the runner's log lines (`log`), Logan's hits by source (`hits`)
    and, `reds_log`, each second's tiles of Logan and the reds (`reds`). `pouch_s`: --pouch."""
    sc = load("ossuary")
    select_level(sc, "2")
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = layout(sc)
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = list(START)
    sc["reds"] = {**sc["reds"], "enabled": False}            # its levels and the kits; no arrivals
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    w = World(sc, seed=seed)
    pl = w.player
    for p in w.pets():
        (x, y), frac = PETS[p.name]
        p.x, p.y, p.z = x, y, START[2]
        p.hits = p.hits_max * frac
    link = SimLink(w, clock)
    tracer = trace.Tracer(w, trace.path_for(trace_dir, STAMP, "fight1921", seed), label="fight1921", seed=seed,
                          epoch=simrun.EPOCH) if trace_dir else None
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []                                  # (t, source, kind, amount)
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            src = (by.name if by.kind == "red" else by.key) if by is not None else kind
            hits.append((round(w.t, 2), src, by.kind if by is not None else None, round(before - victim.hits)))
        return r
    w.hurt = hurt
    w.add_red(*BALTIC_AT, name="Baltic Playboy", route=list(BALTIC), spec={"hands": [], "opener": {"para": 1}})
    patched = simclock.install(clock)
    store = memory.Memory(db)
    world_tick, t0, late = clock.on_advance, w.t, {"hawker": False, "sparkus": False}
    low, held, last_t, para_t = [pl.hits], [0.0], [w.t], [None]
    near = {"d": 99, "log": []}

    def watch(now):
        world_tick(now)
        el = w.t - t0
        if not late["hawker"] and el >= HAWKER_T:
            late["hawker"] = True
            w.add_red(*HAWKER_AT, name="HawkerDaemon", route=list(HAWKER), spec={"hands": [], "opener": {"expl": 1}})
        if not late["sparkus"] and el >= SPARKUS_T:
            late["sparkus"] = True
            w.add_red(*SPARKUS_AT, name="Sparkus", spec={"hands": SPELLBOOK, "opener": {"expl": 1}})
        low[0] = min(low[0], pl.hits)
        if w.paralyzed_until > w.t and pl.alive and not pl.ghost:
            held[0] += w.t - last_t[0]
            para_t[0] = w.t if para_t[0] is None else para_t[0]
            if pouch_s is not None and w.t - para_t[0] >= pouch_s:
                w.hurt(pl, 1, None, "pouch")            # its damage breaks the Paralyze (World.hurt)
        else:
            para_t[0] = None
        last_t[0] = w.t
        for r in w.reds.mobs():
            near["d"] = min(near["d"], cheb(r.pos, pl.pos))
        if reds_log and int(el) > len(near["log"]):
            near["log"].append((int(el), pl.pos[:2], [(r.name, r.pos[:2], cheb(r.pos, pl.pos)) for r in w.reds.mobs()]))
    clock.on_advance = watch
    out = io.StringIO()
    res = {}
    try:
        with contextlib.redirect_stdout(tracer.tee(out) if tracer else out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            loop.fleeing = True
            clock.advance(REACT_S)
            try:
                res = loop.leave_by_gate("urgent")
            except Abort as e:
                res = {"ok": False, "error": f"aborted: {str(e)[:60]}"}
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, _k, n in hits:
        by[src] = by.get(src, 0) + n
    result = {"seed": seed, "dead": w.metrics["deaths"],
              "gate": tuple(res.get("gate") or ()) if res.get("ok") and pl.alive and not pl.ghost else None,
              "why": None if res.get("ok") else (res.get("error") or "")[:60], "walk_s": round(w.t - t0, 1),
              "low": round(low[0]), "taken": sum(h[3] for h in hits),
              "by_monsters": sum(h[3] for h in hits if h[2] == "monster"),
              "by_reds": sum(h[3] for h in hits if h[2] == "red"),
              "red_near": near["d"], "held_s": round(held[0], 1), "paralyzes": w.reds.m["paralyzes"],
              "waits": sum("held in place; waiting it out" in ln for ln in logl),
              "ropes": sum("rope to" in ln for ln in logl), "by": dict(sorted(by.items(), key=lambda kv: -kv[1])),
              "log": logl, "hits": hits, "reds": near["log"]}
    if tracer is not None:
        tracer.close({k: v for k, v in result.items() if k not in ("log", "hits")})
    return result


if __name__ == "__main__":
    POS = [a for i, a in enumerate(ARGS) if not a.startswith("--")
           and (i == 0 or ARGS[i - 1] not in ("--harness", "--set", "--trace", "--pouch"))]
    SHOW_LOG = "--log" in ARGS
    TRACE = ARGS[ARGS.index("--trace") + 1] if "--trace" in ARGS else None
    rows = []
    for s in seeds(POS[0]) if POS else [1]:
        r = one(s, trace_dir=TRACE, reds_log=SHOW_LOG,
                pouch_s=float(ARGS[ARGS.index("--pouch") + 1]) if "--pouch" in ARGS else None)
        log, hl, reds = r.pop("log"), r.pop("hits"), r.pop("reds")
        rows.append(r)
        print(r, flush=True)
        if SHOW_LOG:
            print("    HITS", hl)
            print("    REDS", reds)
            print("\n".join("    " + line[:200] for line in log))
    n = len(rows)
    if n > 1:
        tot = {}
        for r in rows:
            for k, v in r["by"].items():
                tot[k] = tot.get(k, 0) + v
        print(f"all {n}{' (' + ' '.join(SETS) + ')' if SETS else ''}: deaths {sum(r['dead'] for r in rows)}, through "
              f"the gate {sum(r['gate'] is not None for r in rows)}, lowest hits median "
              f"{sorted(r['low'] for r in rows)[n // 2]}, under 30 {sum(r['low'] < 30 for r in rows)}, damage on Logan "
              f"{sum(r['taken'] for r in rows)} (monsters {sum(r['by_monsters'] for r in rows)}, reds "
              f"{sum(r['by_reds'] for r in rows)}) {dict(sorted(tot.items(), key=lambda kv: -kv[1]))}, paralyzed "
              f"{sum(r['held_s'] for r in rows):.1f} s in {sum(r['paralyzes'] for r in rows)} Paralyzes, 'held in "
              f"place' waits {sum(r['waits'] for r in rows)}, walk s median {sorted(r['walk_s'] for r in rows)[n // 2]}, "
              f"ropes {sum(r['ropes'] for r in rows)}")
