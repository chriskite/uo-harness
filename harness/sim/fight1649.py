"""The 2026-11-30 16:49:55 flight from TAZZY on Tidal Tomb level 2 with a field across the way out
(hunt-20261130-151317-af02, capture session_20261130_151024; docs/NOTES.md "Tidal Tomb level 2: TAZZY's field across
the way out"). Live: at 16:49:55.58 "TAZZY is attacking you!" (a blue, notoriety 1 -> 4 with the line; a mage with an
earth elemental summon at 9/100) 4 tiles NE of Logan at (6953, 2049), both pets beside him off a just-killed clearwater
grouper, an awake soulcatcher and drowned mariner at (6949-6950, 2038) on the harvestman. "LEAVING by the moongate"
to the crimson gate (6913, 2071), 45 steps west; TAZZY's Telekinesis (55.86) and a stuck explosion potion, Vas Ort Flam
(57.86), and at 16:49:59.15 five energy field items (0x3956) across the corridor at (6932, 2056-2060), the only way
west to both gates (no words for it; TAZZY 23 tiles east of it). The flight roped to (6950, 2057), then "no route ...:
a field of energy at (6932, 2060) cuts the way; looking again till it goes; out of their sight meanwhile" between tiles
3-5 apart round (6943-6952, 2055-2061) for 12 s with the pets on 'All Follow Me' and TAZZY 3-8 tiles off (Corp Por at
00.25, 08.33, 10.92), until the user took over at 16:50:11 (up the teleporter to level 1 and back once the field had
gone; user: "this build on Logan doesn't have magery so we have no way to dispel a field").

The replay: level 2's scenario spawns (no respawn, no wander) with the two live awake shooters at their tiles on a pet,
the spawns within SEEN_R of Logan's live tiles of 16:45-16:50 dropped (he had cleared that ground: kills 241-252 there,
and only those two were in view); TAZZY by World.add_red as a blue that turns gray with his line, the mage kit (his live
opener Telekinesis), 120 hits (live), his live tiles to 16:50:00.07 then the kit's own play; the field by his kit's
`wall` at its live tiles and time, ENERGY_FIELD_S 30 s [INFERENCE: RunUO's Energy Field at GM Magery; live it stood
17.4 s+ in view]. The scenario's pets stand in for the live harvestman and volt wisp (not modelled species)
[INFERENCE]; the earth elemental (3-9/100 hits) is left out. The runner starts REACT_S after the line, as live.

Per seed, from the leave (HuntLoop.leave_by_gate "urgent"): dead or through which gate, the walk's seconds, Logan's
lowest hits and damage on him by source, the pets lost or left behind, 'All Kill' at TAZZY, TAZZY's end (dead, his
lowest hits), the seconds Logan stood (no step for 1 s+) in TAZZY's sight within his spell range (STAND_R).

    python harness/sim/fight1649.py <seeds: 1,2,3 or 1-24> [--recast S] [--log] [--trace DIR] [--harness DIR]
        [--set M.N=V]

--recast S (not live): the field laid again S seconds after each one goes. --harness runs another checkout's runner
(a snapshot, with this simulator copied in) for a before/after comparison; --set changes a runner constant for the
runs (as run.py's).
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
from sim import chain as simchain  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim import trace  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load, select_level  # noqa: E402
from sim.world import ENERGY_FIELD_GRAPHIC, World, cheb  # noqa: E402
STAMP = trace.stamp()

for s in SETS:
    name, value = s.split("=", 1)
    mod, attr = name.rsplit(".", 1)
    m = importlib.import_module(mod)
    if not hasattr(m, attr):
        raise SystemExit(f"--set {s}: {mod} has no {attr}")
    setattr(m, attr, ast.literal_eval(value))

START = (6953, 2049, -126)     # 16:49:55.58: 8 tiles from the rope's landing (6950, 2057), 2 from TAZZY at 57.8
PETS = ((6949, 2039), (6954, 2049))           # the harvestman on the soulcatcher (55.55), the volt wisp (54.07)
EXTRA = ["--heal-in-place", "--vet-range", "5"]
# Logan's Mastery Chain that day (the gump 2026-11-22 22:46 to 2026-11-30 21:27: Follower Damage 10 +27.50 %, Effective
# Barding 6 +18.00; tamer/logan_wolf.json `chain.note`), not his chain now: with the 2026-12-12 chain (+19.5, Follower
# Attack Speed +2.75 %) seed 2 dies to TAZZY and the mariner's and soulcatcher's hits (152 on him), where with this one it
# lives at 8 hits; the flight's rules are the same either way
LIVE_CHAIN = "follower_damage=2+7:gold+1:silver, effective_barding=6"
SPELLBOOK = {"hands": [[0x0EFA, 1, 1]]}       # as the other replays' casters (TAZZY cast live)
MATCH_R = 12                                  # a live monster replaces the nearest scenario spawn of its type this near
SEEN_R = 15                                   # a scenario spawn this near Logan's live tiles and not seen live: absent
# (type, (x, y, z), on a pet): the capture's 0x77/0x20 in view 16:49:45-16:50:12 (both awake: war mode)
LIVE = [("soulcatcher", (6949, 2038, -126), True), ("drowned mariner", (6950, 2038, -126), True)]
# Logan's live tiles 16:45-16:50 (the task log: the kills' corpses and his stand-offs, the flight's tiles)
TRACK = [(6922, 2066), (6920, 2066), (6923, 2071), (6926, 2078), (6930, 2083), (6928, 2080), (6923, 2077),
         (6935, 2077), (6925, 2059), (6926, 2054), (6936, 2059), (6924, 2056), (6921, 2062), (6929, 2044),
         (6923, 2049), (6925, 2044), (6945, 2056), (6951, 2060), (6954, 2057), (6956, 2052), (6954, 2048),
         (6953, 2049), (6950, 2057), (6943, 2060), (6947, 2061), (6944, 2060), (6952, 2055)]
# TAZZY: at the line (6954, 2045); then (x, y, seconds after the one before), the capture's 0x77 to 16:50:00.07
TAZZY_AT = (6954, 2045)
TAZZY = [(6955, 2046, 1.94), (6955, 2047, 0.31), (6955, 2048, 1.85), (6955, 2049, 0.17), (6955, 2050, 0.22)]
TAZZY_SPEC = {**SPELLBOOK, "opener": {"tk": 1}, "hits": 120,
              "wall": {"tiles": [[6932, y] for y in range(2056, 2061)], "at_s": 3.57, "graphic": ENERGY_FIELD_GRAPHIC}}
GATE = (6913, 2071)
STILL_S = 1.0
STAND_R = 12                                  # his spell range (sim/reds.py spell_r)
REACT_S = 0.28                                # live: the line 16:49:55.58, "All Follow Me" 55.86


def layout(sc):
    """Level 2's spawns with the live layout over them -> (spawns, [(spawn index, on a pet)])."""
    spawns = [dict(s, respawn_s=[99999, 99999]) for s in sc["spawns"]]
    used, marks = set(), []
    for key, at, on in LIVE:
        cands = [(cheb(s["at"], at), i) for i, s in enumerate(spawns) if s["key"] == key and i not in used
                 and cheb(s["at"], at) <= MATCH_R]
        if cands:
            i = min(cands)[1]
            spawns[i] = {**spawns[i], "at": list(at)}
        else:
            spawns.append({"key": key, "at": list(at), "respawn_s": [99999, 99999]})
            i = len(spawns) - 1
        used.add(i)
        marks.append((i, on))
    keep = [i for i, s in enumerate(spawns) if i in used or min(cheb(s["at"], t) for t in TRACK) > SEEN_R]
    index = {i: n for n, i in enumerate(keep)}
    return [spawns[i] for i in keep], [(index[i], on) for i, on in marks]


def one(seed, recast=None, trace_dir=None, show=False):
    """One run of the flight (seed): its summary, with the runner's log lines (`log`) and Logan's hits by source
    (`hits`). `recast`: --recast."""
    sc = load("tidal_tomb")
    sc["player"]["armor"]["suit"]["aspect_tier"] = 14     # his Command tier that day (15 from 2026-12-19)
    simchain.apply(sc, LIVE_CHAIN)
    simpets.select(sc, "phoenix_gravebug")     # the pets' numbers follow the chain; the simulator has neither live pet
    #                                            (a harvestman, a volt wisp): the scenarios' default team to 2026-12-19
    select_level(sc, "2")
    sc["spawns"], marks = layout(sc)
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0
    sc["player"]["start"] = list(START)
    sc["reds"] = {**sc["reds"], "enabled": False}            # its kits and levels; no arrivals
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    w = World(sc, seed=seed)
    pl = w.player
    pets = list(w.pets())
    for p, xy in zip(pets, PETS):
        p.x, p.y = xy
    link = SimLink(w, clock)
    mobs = [m for m in w.mobs.values() if m.kind == "monster"]
    for i, on in marks:
        at = sc["spawns"][i]["at"]
        m = next(m for m in mobs if m.key == sc["spawns"][i]["key"] and m.pos[:2] == tuple(at[:2]))
        if on:
            m.target, m.threat = pets[0].serial, {pets[0].serial: 50}
            w._warm(m, True)
    tracer = trace.Tracer(w, trace.path_for(trace_dir, STAMP, "fight1649", seed), label="fight1649", seed=seed,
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
    spec = dict(TAZZY_SPEC)
    if recast is not None:
        spec["wall"] = {**spec["wall"], "recast_s": recast}
    red = w.add_red(*TAZZY_AT, name="TAZZY", route=list(TAZZY), spec={**spec, "open_r": 18}, noto=1)
    patched = simclock.install(clock)
    store = memory.Memory(db)
    world_tick, t0 = clock.on_advance, w.t
    low, red_low = [pl.hits], [red.hits]
    still = {"s": 0.0, "run": 0.0, "last": None}
    near = {"d": 99}

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if red.alive:
            red_low[0] = min(red_low[0], red.hits)
            near["d"] = min(near["d"], cheb(red.pos, pl.pos))
        last, still["last"] = still["last"], (w.t, pl.pos)
        seen = red.alive and not pl.ghost and red.serial in w.mobs and cheb(red.pos, pl.pos) <= STAND_R \
            and w.can_see(red, pl)
        dt = w.t - last[0] if last is not None else 0.0
        if last is not None and last[1] == pl.pos and seen:
            still["run"] += dt
        else:
            if still["run"] >= STILL_S:
                still["s"] += still["run"]
            still["run"] = 0.0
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
    alive = pl.alive and not pl.ghost
    result = {"seed": seed, "dead": w.metrics["deaths"],
              "gate": tuple(res.get("gate") or ()) if res.get("ok") and alive else None,
              "why": None if res.get("ok") else (res.get("error") or "")[:60], "walk_s": round(w.t - t0, 1),
              "low": round(low[0]), "taken": sum(h[3] for h in hits),
              "by_monsters": sum(h[3] for h in hits if h[2] == "monster"),
              "by_red": sum(h[3] for h in hits if h[2] == "red"),
              "pets_dead": len(w.metrics["pet_deaths"]), "pets_left": len(w.metrics["pets_left"]),
              "kills_on_red": w.metrics.get("kill_on_reds", 0), "red_dead": not red.alive,
              "red_low": round(red_low[0]), "red_near": near["d"],
              "stood_in_sight_s": round(still["s"] + (still["run"] if still["run"] >= STILL_S else 0.0), 1),
              "blocked": any("blocked (" in ln for ln in logl), "violations": len(w.metrics["violations"]),
              "hob_refused": w.metrics.get("hob_refused", 0),
              "by": dict(sorted(by.items(), key=lambda kv: -kv[1])), "log": logl, "hits": hits}
    if tracer is not None:
        tracer.close({k: v for k, v in result.items() if k not in ("log", "hits")})
    return result


if __name__ == "__main__":
    POS = [a for i, a in enumerate(ARGS) if not a.startswith("--")
           and (i == 0 or ARGS[i - 1] not in ("--harness", "--set", "--trace", "--recast"))]
    SHOW_LOG = "--log" in ARGS
    TRACE = ARGS[ARGS.index("--trace") + 1] if "--trace" in ARGS else None
    RECAST = float(ARGS[ARGS.index("--recast") + 1]) if "--recast" in ARGS else None
    rows = []
    for s in seeds(POS[0]) if POS else [1]:
        r = one(s, recast=RECAST, trace_dir=TRACE)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print(r, flush=True)
        if SHOW_LOG:
            print("    HITS", hl)
            print("\n".join("    " + line[:220] for line in log))
    n = len(rows)
    if n > 1:
        gates = {}
        for r in rows:
            gates[str(r["gate"])] = gates.get(str(r["gate"]), 0) + 1
        through = [r["walk_s"] for r in rows if r["gate"]]
        print(f"all {n}{' (' + ' '.join(SETS) + ')' if SETS else ''}: deaths {sum(r['dead'] for r in rows)}, out by "
              f"{gates}, to the gate s median {sorted(through)[len(through) // 2] if through else None}, "
              f"hits lost {sum(r['taken'] for r in rows)} (monsters {sum(r['by_monsters'] for r in rows)}, TAZZY "
              f"{sum(r['by_red'] for r in rows)}), lowest median {sorted(r['low'] for r in rows)[n // 2]}, under 30 "
              f"{sum(r['low'] < 30 for r in rows)}, pets dead {sum(r['pets_dead'] for r in rows)} left "
              f"{sum(r['pets_left'] for r in rows)}, 'All Kill' at him in {sum(r['kills_on_red'] > 0 for r in rows)}, "
              f"TAZZY dead {sum(r['red_dead'] for r in rows)}, stood in his sight "
              f"{sum(r['stood_in_sight_s'] for r in rows):.1f} s, violations {sum(r['violations'] for r in rows)}")
