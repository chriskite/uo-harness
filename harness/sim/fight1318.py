"""The 13:18 broodguard on Mount Petram level 3 (hunt-20261214-125733-04ed, capture session_20261214_103906,
2026-12-14) in the simulator (docs/NOTES.md "Mount Petram: alone with a broodguard (2026-12-14 13:18)"). The live team
(phoenix_incubus: Bussin and AlaFlambe), the live command's runner arguments, Challenger week (Mount Petram is the
week's Challenger dungeon), each of ours and theirs where the capture had it at 13:18:11.2, no respawns.

Live: Logan at (5726, 2866, 15) on 100 hits, backed out of a volt wisp's sight; the pets sent at it ('All Patrol',
13:18:06.5), on it from (5731, 2867) and (5736, 2869), then 'All Guard Me' (13:18:11.15). 13:18:16.9 a terathan
broodguard and a terathan broodwitch came into view 7 and 13 off Logan, idle, new serials in the open [INFERENCE: a
respawn]; here they spawn there 5.7 s in. The broodguard woke on Logan 13:18:20.3, its wave (action 5) took him 100 ->
51 at 6 tiles, it swung from 2 (-32, -30, -18, Deadly Poison twice) for 8 s while the pets stayed on the wisp; 12/100
at the leave (13:18:31). A minotaur battleborne 17-18 off on another player's pets is left out: it never turned to us.

Logan's own swings, as live (the server's: the runner sends no attack with --pets; the simulator has none): a melee
monster on him within OWN_REACH swings him back at it every OWN_SWING_S (0x2F, Logan the attacker), a number on it
OWN_NUMBER_S later and with OWN_SECOND_P another OWN_SECOND_S after the swing, each OWN_DAMAGE (live 13:18:23.90-31.26:
four swings from 2, 2.44-2.47 s apart; -61 -56 -62 -129 -136 -137 on it, 0.14-0.78 s after a swing and twice 1.3-2.0 s
after one with no swing between [INFERENCE: his too]). `--no-own-swings`: without them.

Per seed: death, Logan's lowest hits, his damage by source, the seconds a melee monster swung on him (its target him,
within its reach) with no pet on it, the runner's first 'All Kill' after the broodguard's war flag, the vet channels he
began on himself with a melee monster within its reach of him, the retreats, the leaves; then the totals.

    python harness/sim/fight1318.py <seeds> [--log] [--seconds S] [--no-own-swings] [--harness DIR]
                                    [--set MODULE.NAME=VALUE ...]

--harness runs another checkout's runner (a snapshot, with this simulator and its data copied in) for a before/after
comparison; --set overrides a runner constant as run.py's does (`aggro._REACH` without the broodguard's: the runner's
reach knowledge before the scenario had it).
"""
import ast
import contextlib
import importlib
import io
import os
import random
import sys
import tempfile

ARGS = sys.argv[1:]
HARNESS = os.path.abspath(ARGS[ARGS.index("--harness") + 1]) if "--harness" in ARGS \
    else os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, HARNESS)


def seeds(arg):
    if "-" in arg:
        lo, hi = arg.split("-")
        return list(range(int(lo), int(hi) + 1))
    return [int(s) for s in arg.split(",")]


POS = [a for i, a in enumerate(ARGS)
       if not a.startswith("--") and (i == 0 or ARGS[i - 1] not in ("--harness", "--seconds", "--set"))]
SETS = [ARGS[i + 1] for i, a in enumerate(ARGS) if a == "--set"]
SEEDS = seeds(POS[0]) if POS else [1]
SHOW_LOG = "--log" in ARGS
SECS = float(ARGS[ARGS.index("--seconds") + 1]) if "--seconds" in ARGS else 40.0
OWN_SWINGS = "--no-own-swings" not in ARGS

import loop_hunt  # noqa: E402
import memory  # noqa: E402
import tamer  # noqa: E402
from agent_link import Abort  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import pets as simpets  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim.link import SimLink  # noqa: E402
from sim.scenario import load  # noqa: E402
from sim.world import World, cheb  # noqa: E402

for _s in SETS:
    _name, _value = _s.split("=", 1)
    _mod, _attr = _name.rsplit(".", 1)
    if not hasattr(importlib.import_module(_mod), _attr):
        raise SystemExit(f"--set {_s}: {_mod} has no {_attr}")
    setattr(importlib.import_module(_mod), _attr, ast.literal_eval(_value))

TEAM = "phoenix_incubus"                     # live: Bussin (incubus, body 141) and AlaFlambe (phoenix, body 832)
WEEK = "challenger"
Z = 15
# the live command's; --pet: the live roster (taken at the run's start beside him; here they stand 5 and 10 off)
EXTRA = ["--heal-in-place", "--vet-range", "5", "--crawl-learn-s", "180", "--human", "off",
         "--leave-gate", "5690", "2885", "--pet", "Bussin", "--pet", "AlaFlambe"]
START = (5726, 2866)
PETS = {"Bussin": ((5731, 2867), 1.0), "AlaFlambe": ((5736, 2869), 0.99)}
WISP = ("volt wisp", (5740, 2874), "AlaFlambe", 0.99)   # awake on the pets (its numbers on AlaFlambe live)
# (type, (x, y), seconds in): idle, into view 13:18:16.9, 5.7 s after the layout
LATE = [("terathan broodguard", (5720, 2858), 5.7), ("terathan broodwitch", (5718, 2852), 5.7)]
BROOD = "terathan broodguard"
SPOKE_AGO_S = 0.05                           # the runner's 'All Guard Me' at 13:18:11.15
OWN_REACH = 2                                # Logan's own swings (module docstring): live from 2, as the broodguard's
OWN_SWING_S = 2.45
OWN_NUMBER_S = 0.45
OWN_SECOND_P, OWN_SECOND_S = 0.5, 1.3
OWN_DAMAGE = (56, 137)


def one(seed, secs=SECS, own_swings=OWN_SWINGS):
    sc = load("petram", week=WEEK)
    simpets.select(sc, TEAM, None, None)
    sc["spawns"] = [{"key": WISP[0], "at": [*WISP[1], Z], "respawn_s": [99999, 99999]}]
    sc["defaults"]["spawn_spread"] = sc["defaults"]["wander_per_s"] = 0     # each where the capture had it
    sc["player"]["start"] = [*START, Z]
    sc["others"] = {**(sc.get("others") or {}), "enabled": False}
    w = World(sc, seed=seed)
    clock = simclock.SimClock(epoch=simrun.EPOCH)
    link = SimLink(w, clock)
    pl = w.player
    pets = {p.name: p for p in w.pets()}
    for name, ((x, y), frac) in PETS.items():
        p = pets[name]
        p.x, p.y, p.z = x, y, Z
        p.hits = p.hits_max * frac
    wisp = next(m for m in w.mobs.values() if m.kind == "monster")
    wisp.x, wisp.y, wisp.z = *WISP[1], Z
    wisp.hits = wisp.hits_max * WISP[3]
    on = pets[WISP[2]]
    wisp.target, wisp.threat = on.serial, {on.serial: 50}
    w._warm(wisp, True)
    for p in pets.values():
        p.mode, p.target = "guard", wisp.serial      # on the wisp since the patrol, 'All Guard Me' taken
        w._warm(p, True)
    for k, (x, y), due in LATE:                      # spawned then (World's respawn), never before
        w.spawns.append({"key": k, "at": [x, y, Z], "respawn_s": [99999, 99999], "mob": None})
        w.spawn_due.append((w.t + due, len(w.spawns) - 1))
    w.speech_t = w.t - SPOKE_AGO_S
    said = []                                # the runner's pet commands: (t, text)
    speech0 = w._speech

    def speech_seen(p):
        from world.parsers import parse_packet
        text = (parse_packet("c2s", p).get("text") or "").strip().lower()
        if text.startswith("all "):
            said.append((round(w.t, 2), text))
        speech0(p)
    w._speech = speech_seen
    db = os.path.join(tempfile.mkdtemp(prefix="fight_"), "harness.db")
    args = loop_hunt.arg_parser().parse_args(simrun.runner_args(w.sc, EXTRA, 10, at_hunt=True)
                                             + ["--memory", db, "--seed", str(seed)])
    hits = []                                # (t, source, kind, amount, distance from the source)
    orig_hurt = w.hurt

    def hurt(victim, amount, by, kind="melee", *a, **kw):
        before = victim.hits
        r = orig_hurt(victim, amount, by, kind, *a, **kw)
        if victim is pl and before != victim.hits:
            hits.append((round(w.t, 2), by.key if by is not None else kind, kind, round(before - victim.hits),
                         cheb(by.pos, pl.pos) if by is not None else None))
        return r
    w.hurt = hurt
    t0 = w.t
    low, alone, last, war = [pl.hits], [0.0], [w.t], [None]
    vet_on_us = []                           # (t, the melee monster beside him) at each channel he began on himself
    world_tick = clock.on_advance
    own_rng, own_next, own_due = random.Random(seed), [w.t], []    # Logan's own swings: next swing, (t, serial, n)

    def swinging(m) -> bool:
        return m.kind == "monster" and m.alive and m.warmode and m.target == pl.serial and m.spec.get("melee") \
            and not m.spec.get("ranged") and cheb(m.pos, pl.pos) <= max(1, m.spec.get("melee_reach", 1))

    def own_swing():
        """The server's swing of Logan's at a melee monster on him within OWN_REACH, and its numbers when due."""
        for due in [d for d in own_due if d[0] <= w.t]:
            own_due.remove(due)
            m = w.mobs.get(due[1])
            if m is not None and m.alive and pl.alive and not pl.ghost:
                w.hurt(m, due[2], pl, "melee")
        on = [m for m in w.mobs.values() if swinging(m) and cheb(m.pos, pl.pos) <= OWN_REACH]
        if not on or not pl.alive or pl.ghost:
            own_next[0] = max(own_next[0], w.t)
            return
        if w.t < own_next[0]:
            return
        m = min(on, key=lambda o: cheb(o.pos, pl.pos))
        w.send(bytes([0x2F, 0]) + pl.serial.to_bytes(4, "big") + m.serial.to_bytes(4, "big"))
        own_next[0] = w.t + OWN_SWING_S
        own_due.append((w.t + OWN_NUMBER_S, m.serial, own_rng.randint(*OWN_DAMAGE)))
        if own_rng.random() < OWN_SECOND_P:
            own_due.append((w.t + OWN_SECOND_S, m.serial, own_rng.randint(*OWN_DAMAGE)))

    def watch(now):
        world_tick(now)
        if own_swings:
            own_swing()
        low[0] = min(low[0], pl.hits)
        if war[0] is None and any(m.key == BROOD and m.warmode for m in w.mobs.values()):
            war[0] = w.t
        if pl.alive and not pl.ghost:
            ours = {p.target for p in w.pets() if p.alive and not p.ghost}
            if any(swinging(m) and m.serial not in ours for m in w.mobs.values()):
                alone[0] += w.t - last[0]
        last[0] = w.t
    clock.on_advance = watch
    patched = simclock.install(clock)
    store = memory.Memory(db)
    out = io.StringIO()
    outcome = "done"
    try:
        with contextlib.redirect_stdout(out):
            loop = loop_hunt.HuntLoop(link, store, args)
            loop.team.setup(loop.state())
            loop.team.said_t = clock.monotonic() - SPOKE_AGO_S
            loop.spot = loop.fight_spot = tuple(pl.pos[:2])
            loop.start_visit(loop.state())
            vet0 = loop.team.vet

            def vet(st, *a, **kw):
                mark = len(out.getvalue())
                r = vet0(st, *a, **kw)
                if r and ": us at " in out.getvalue()[mark:] and any(swinging(m) for m in w.mobs.values()):
                    vet_on_us.append(round(w.t - t0, 1))
                return r
            loop.team.vet = vet
            t_end = w.t + secs
            try:
                while w.t < t_end and pl.alive and not pl.ghost:
                    loop.tick()
            except Abort as e:
                outcome = f"aborted: {str(e)[:60]}"
    finally:
        clock.on_advance = world_tick
        store.close()
        simclock.uninstall(patched)
    logl = out.getvalue().splitlines()
    by = {}
    for _, src, kind, n, _d in hits:
        by[f"{src}:{kind}"] = by.get(f"{src}:{kind}", 0) + n
    kills = [t for t, x in said if x == "all kill" and war[0] is not None and t >= war[0]]
    return {"seed": seed, "dead": w.metrics["deaths"], "low": round(low[0]), "taken": sum(h[3] for h in hits),
            "by": by, "alone_s": round(alone[0], 1),
            "brood_war_s": None if war[0] is None else round(war[0] - t0, 1),
            "kill_after_s": round(kills[0] - war[0], 1) if kills else None,
            "vet_on_us": vet_on_us, "retreats": sum(ln[9:].startswith("retreating") for ln in logl),
            "leaves": sum("LEAVING" in ln for ln in logl),
            "said": " ".join(f"{x[4:].replace(' me', '').title()}{t - t0:.1f}" for t, x in said),
            "outcome": outcome, "log": logl, "hits": hits}


def summary(rows) -> str:
    n = len(rows)
    tot = {}
    for r in rows:
        for k, v in r["by"].items():
            tot[k] = tot.get(k, 0) + v
    ks = sorted(r["kill_after_s"] for r in rows if r["kill_after_s"] is not None)
    return (f"all {n}: deaths {sum(r['dead'] for r in rows)}, lowest hits median {sorted(r['low'] for r in rows)[n // 2]} "
            f"min {min(r['low'] for r in rows)} (under 30: {sum(r['low'] < 30 for r in rows)}), damage on Logan "
            f"{sum(r['taken'] for r in rows)} (mean {sum(r['taken'] for r in rows) / n:.0f}), seconds alone with a "
            f"melee monster on him {sum(r['alone_s'] for r in rows):.1f} (mean {sum(r['alone_s'] for r in rows) / n:.1f}, "
            f"max {max(r['alone_s'] for r in rows)}), 'All Kill' after its war flag in {len(ks)} (median "
            f"{ks[len(ks) // 2] if ks else None} s), vet channels on himself beside one {sum(len(r['vet_on_us']) for r in rows)}, "
            f"retreats {sum(r['retreats'] for r in rows)}, leaves {sum(r['leaves'] for r in rows)}; by source "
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
