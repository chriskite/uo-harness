"""The 17:53 death on Aegis Keep level 2 (hunt-20261219-174942-66fa, a level 3 run's walk in; capture
session_20261219_115610, 2026-12-19) in the simulator (docs/NOTES.md "Aegis Keep: dead dashing for the level 3
teleporter (2026-12-19 17:53)"). The live team (the widows: FlUOrencePugh and ScarletUOhansson), the live command's
runner arguments, the walk in's second leg (HuntLoop.walk_in_legs) to level 2's teleporter (5874, 246) from where
Logan stood at 17:52:42 (the last corpse, 83 route steps out), the pets on follow beside him, and the three monsters
that killed him where the capture had them at 17:53:09-10, idle (they had fought another player's pets there until
he went through the teleporter at 17:53:04, then stood about the stair top): the chaos warrior 0x000A998D on (5878,
232) beside the route's turn down, the skulker on the stair (5874, 236) and the second chaos warrior 0x000A9F78 on it
at (5875, 239). No respawns, no other monsters. Until woken their own wake reaches IDLE_AGGRO_R (live none woke with
him 3-6 off); the first chaos warrior wakes on Logan with him within WAKE_R of it, as live (17:53:10.59, 1 off, 14 route steps from the teleporter); the skulker and the second warrior then at their
live delays (WAKES), each on Logan, if the world hasn't woken them. An error out of the walk goes to HuntLoop.on_error
(the escape), as the runner's main does.

Live: "attacked 14 steps from it; through it now" (dash_blocker passed the two on the stair: in peace then), the dash
down the stair at 1.55 steps a second with both warriors at his back, four chaotic swings (18, 18, 21, 27: each a
bleed stack and a 15-point armor cut) and the skulker's 12, a potion at 14.08 (70 -> 100), on the teleporter at 11
hits with four bleed stacks running, dead on level 3's arrival 2.6 s later.

After the step through the world runs on BLEED_S (a stack's 15 s) with the runner's heal (a potion below --heal-at
when ready) as the hunt's would: the bleed taken through counts.

`--live-pace`: each of the runner's steps goes out later by one of the live dash's own delays over the run cadence
(LIVE_STEP_GAPS, drawn at random): live the 16 steps from the first swing to the step onto the teleporter took 9.5 s,
0.20-1.90 s apart (the first 1.16 s after the swing, 1.41 s round the potion, 1.90 s beside the teleporter), where
the simulator's runner, its thinking free of game time, sends them on the 0.2 s cadence: its dash takes 4.3-4.5 s
against the live 10.0 s from the wake to the teleport.

Per seed: death (and where: level 2 / through), Logan's lowest hits, the damage on him by source, his hits at the
step through, the bleed stacks on him then, the seconds from the first chaos warrior's wake to the teleport, the pets
left on level 2, the runner's pet commands ("G" 'All Guard Me', "F" 'All Follow Me', "K" 'All Kill', "P" 'All Patrol',
seconds from the start), the runner's walk-in lines; then the totals.

    python harness/sim/fight1753.py <seeds> [--log] [--seconds S] [--harness DIR] [-- runner args]

The runner's ways in are aegis.json's level 3 (`select_level`): since 2026-12-19 the leg is fought through
(`--fight-via 5874 246`); `-- --enter-via 5989 163 --enter-via 5874 246` walks it as live (a given --enter-via drops
the level's --fight-via). --harness runs another checkout's runner (a snapshot, with this simulator copied in) for a
before/after comparison.
"""
import contextlib
import io
import os
import sys
import tempfile

ARGS = sys.argv[1:] if __name__ == "__main__" else []
RUNNER_EXTRA = ARGS[ARGS.index("--") + 1:] if "--" in ARGS else []
ARGS = ARGS[:ARGS.index("--")] if "--" in ARGS else ARGS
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
LIVE_PACE = "--live-pace" in ARGS
SECONDS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 240.0

import loop_hunt  # noqa: E402
import memory  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load, select_level  # noqa: E402
from sim.world import World, cheb  # noqa: E402

TEAM = "widows"
AREA = [5849, 222, 5913, 344]                # level 2
# the live level 3 command's arguments; the live runner's human profile ("normal", seeded by --seed)
EXTRA = ["--heal-in-place", "--vet-range", "5", "--human", "normal"]
TELE = (5874, 246)
# 17:52:42: Logan at (5898, 295) on 100 hits by the last corpse, the pets beside him, 'All Follow Me' 0.6 s before
START = (5898, 295, -5)
PETS = {"FlUOrencePugh": ((5898, 294, -5), 1.0), "ScarletUOhansson": ((5898, 294, -5), 1.0)}
SPOKE_AGO_S = 0.6
# where each stood idle at 17:53:09-10 (their last fight, another player's pets, ended 17:53:06)
LAYOUT = [("chaos warrior", (5878, 232, 0)), ("skulker", (5874, 236, -9)), ("chaos warrior", (5875, 239, -22))]
WAKE_R = 1                                   # the first warrior's live war flag with Logan 1 off (17:53:10.59)
IDLE_AGGRO_R = 2                             # until woken their own wake reaches this far: live, idle after their fight,
#                                              none woke with Logan 3-6 off (17:53:07-10, the stair's heights between)
# the others' live war flags, seconds after the first's, on Logan (LAYOUT index, seconds): the skulker 11.83, the second
# warrior 13.37
WAKES = [(1, 1.24), (2, 2.78)]
BLEED_S = 15.0                               # after the step through: a stack's length, the runner's heal meanwhile
# --live-pace: the live dash's step gaps (C2S 0x02, 17:53:11.05 the swing -> 17:53:20.62 the step onto the teleporter)
LIVE_STEP_GAPS = [1.16, 0.20, 0.54, 0.25, 0.25, 1.41, 0.62, 0.25, 0.56, 0.30, 0.39, 0.24, 0.44, 0.65, 0.37, 1.90]
RUN_CADENCE_S = 0.2


class Stop(BaseException):
    """The replay's end (Logan dead, through and BLEED_S on, or SECONDS gone): out through the runner, past its
    excepts."""


def one(seed, extra=(), live_pace=LIVE_PACE):
    sc = load("aegis")
    select_level(sc, "3")
    simpets.select(sc, TEAM, None, None)
    sc["area"] = list(AREA)
    sc["spawns"] = [{"key": k, "at": list(at), "respawn_s": [99999, 99999]} for k, at in LAYOUT]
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
    said = []                                # the runner's pet commands: (t, text)
    speech0 = w._speech

    def speech_seen(p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        if text in ("all guard me", "all follow me", "all kill", "all patrol"):
            said.append((w.t, text))
        speech0(p)
    w._speech = speech_seen
    w.speech_t = w.t - SPOKE_AGO_S
    mobs = sorted((m for m in w.mobs.values() if m.kind == "monster"), key=lambda m: m.spawn)
    for m in mobs:
        key, at = LAYOUT[m.spawn]
        m.x, m.y, m.z = at[0], at[1], w.stand_z(at[0], at[1], at[2])
        m.home = (m.x, m.y, m.z)
    specs = {m.serial: m.spec for m in mobs}               # their own, back once woken (the chase's)
    for m in mobs:
        m.spec = {**m.spec, "aggro_range": IDLE_AGGRO_R}
    first = mobs[0]

    def wake(m):
        m.spec = specs[m.serial]
        m.target, m.threat = pl.serial, {pl.serial: 50}
        w._warm(m, True)
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA + list(extra), 10)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []                                # (t, source, kind, amount)
    pet_hits = {}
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
    low, last, t0, down, at_step, stacks = [pl.hits], [w.t], w.t, [None], [None], [None]
    woke, wakes = [None], list(WAKES)
    world_tick = clock.on_advance

    def on_level2():
        return AREA[0] <= pl.x <= AREA[2] and AREA[1] <= pl.y <= AREA[3]

    def watch(now):
        world_tick(now)
        low[0] = min(low[0], pl.hits)
        if pl.ghost or not pl.alive or w.t - t0 > SECONDS:
            raise Stop()
        if woke[0] is None and first.alive and not first.warmode and cheb(first.pos, pl.pos) <= WAKE_R \
                and on_level2():
            wake(first)
        if woke[0] is None and first.warmode:
            woke[0] = w.t
        for m in mobs:                       # woken by the world (a pull, a hit): its own aggro from then on
            if m.warmode and m.spec is not specs[m.serial]:
                m.spec = specs[m.serial]
        while woke[0] is not None and wakes and w.t - woke[0] >= wakes[0][1]:
            i, _s = wakes.pop(0)
            m = mobs[i]
            if m.alive and not m.warmode and on_level2():
                wake(m)
        if not on_level2():
            if down[0] is None:
                at_step[0] = pl.hits
                stacks[0] = sum(1 for s in pl.bleed_stacks if s[1] > 0)
            down[0] = down[0] or w.t
            if w.t - down[0] > BLEED_S:
                raise Stop()
        last[0] = w.t
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    why = None
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            if live_pace:
                import random
                pace_rng, step0 = random.Random(seed), loop.mover.step

                def live_step(d, run=True, st=None):
                    clock.sleep(pace_rng.choice(LIVE_STEP_GAPS) - RUN_CADENCE_S)
                    return step0(d, run, st)
                loop.mover.step = live_step
            loop.team.setup(loop.state())
            loop.team.said_t = clock.monotonic() - SPOKE_AGO_S
            try:
                try:
                    loop.walk_in_legs([TELE])
                except Abort as e:
                    why = str(e)[:90]
                    loop.on_error(e)
                while True:                  # through, or the runner gone: the world runs on, a potion when due
                    st = loop.state()
                    me = st["world"]["self"]
                    if down[0] is not None and me.get("hits") is not None and loop.frac(me) < args.heal_at:
                        loop.heal(st)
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
    left = [p.name for p in pets.values() if p.alive and not p.ghost and AREA[0] <= p.x <= AREA[2]
            and AREA[1] <= p.y <= AREA[3]] if down[0] is not None else []
    code = {"all guard me": "G", "all follow me": "F", "all kill": "K", "all patrol": "P"}
    keys = ("through it now", "no dash", "the pets guard", "held on", "fought", "teleported", "LEAVING", "escape",
            "ABORT", "lead", "idle")
    return {"seed": seed, "dead": w.metrics["deaths"], "through": down[0] is not None,
            "dead_where": None if not w.metrics["deaths"] else "through" if down[0] is not None else "level 2",
            "s": round((down[0] or w.t) - t0, 1), "low": round(low[0]), "taken": sum(h[3] for h in hits), "by": by,
            "pets": pet_hits, "step_hits": None if at_step[0] is None else round(at_step[0]),
            "stacks_at_step": stacks[0],
            "wake_to_tp": round(down[0] - woke[0], 1) if down[0] is not None and woke[0] is not None else None,
            "left": left, "pets_dead": sum(not p.alive or p.ghost for p in pets.values()),
            "said": " ".join(f"{code[x]}{t - t0:.1f}" for t, x in said),
            "killed": [m.key for m in mobs if not m.alive], "why": why,
            "lines": [ln[9:140] for ln in logl if any(k in ln for k in keys)][:8], "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    thr = [r for r in rows if r["through"]]
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)} (level 2 "
            f"{sum(r['dead_where'] == 'level 2' for r in rows)}, through {sum(r['dead_where'] == 'through' for r in rows)}), "
            f"through {len(thr)}, lowest hits median {sorted(r['low'] for r in rows)[n // 2]} min "
            f"{min(r['low'] for r in rows)} (under 50: {sum(r['low'] < 50 for r in rows)}), "
            f"damage on Logan {sum(r['taken'] for r in rows)} (mean {sum(r['taken'] for r in rows) / n:.0f}), "
            f"hits at the step median {sorted(r['step_hits'] for r in thr)[len(thr) // 2] if thr else None}, "
            f"seconds to the teleport median {sorted(r['s'] for r in thr)[len(thr) // 2] if thr else None}, "
            f"pets left on level 2 {sum(len(r['left']) for r in rows)} (runs {sum(bool(r['left']) for r in rows)}), "
            f"pets dead {sum(r['pets_dead'] for r in rows)}, errors {sum(r['why'] is not None for r in rows)}; "
            f"by source {dict(sorted(tot.items(), key=lambda kv: -kv[1]))}")


if __name__ == "__main__":
    rows = []
    for s in SEEDS:
        r = one(s, RUNNER_EXTRA)
        log, hl = r.pop("log"), r.pop("hits")
        rows.append(r)
        print(r)
        if SHOW_LOG:
            print("    HITS", hl)
            print("\n".join("    " + line[:170] for line in log))
    if len(rows) > 1:
        print(summary(rows))
