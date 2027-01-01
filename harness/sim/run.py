"""Run the hunt runner against the simulator (docs/SIM.md "Running").

    python harness/sim/run.py [--scenario mausoleum] [--level NAME] [--seed 1] [--minutes 30] [--runs 1] [--jobs 4]
                              [--team TEAM] [--bestiary LOADOUT]
                              [--log FILE] [--json] [--trace [DIR]] -- <loop_hunt arguments>

The runner is the real `loop_hunt.HuntLoop` (with `--pets`, `tamer.Team`) in this process, its
`time` replaced by the simulator's virtual clock (sim.clock), its Link by `SimLink`, its memory store
a fresh temporary SQLite file. The character starts at home with its pets (the scenario's first tome
row) and recalls in, as a live trip does; `--at-hunt` starts on the hunting level instead (then the run
ends at the first leave). Defaults added to the runner's arguments unless given: `--pets
--leave-recall <the scenario's tome> --enter-recall <it> --enter-rune <the hunting row> --crawl
--timeout <minutes x 60> --no-drop-off`, and the scenario runner block's `--enter-via` teleporters (with its `--fight-via`
ones) unless any is given (`--no-enter-via`: none, a hunt on the level the recall lands on), its `--leave-gate`s (with
its `--leave-via`) unless any is given, and its `--crawl-avoid` and `--crawl-box` boxes (`--no-crawl-avoid`,
`--no-crawl-box`: none) unless given. A scenario with an `event` (the Winterlands, docs/SIM.md "Winterlands"): no leave
gate, `--winterlands <its instance, normal>` and `--tickets <its ticket.pack>` (run.py `--tickets N`: N tickets in the
pack, N sessions one after another), `--enter-recall` even with `--at-hunt`; the summaries add the event's numbers
(`event_points`, `event_sessions`, `event_points_per_session`, `event_points_per_min`, `event_kills_paid`,
`event_sessions_detail`, ...). `--level NAME`: another of the dungeon's levels (the runner block's `levels`,
scenario.select_level): its area, arrival and ways in and out instead of the scenario's. Several runs (`--runs N`, seeds seed..seed+N-1) go to
a pool of `--jobs` processes; the table (or `--json` lines) lists one summary per run. `--trace` records each run's
trace (sim/trace.py) to DIR (default logs/sim_traces) for the viz Sim page. `--team` / `--bestiary`: Logan's pets and
Taming Bestiary loadout instead of the scenario's (sim/pets.py; docs/SIM.md "Pets, teams and perks"); the runner gets
`--vet-range` as far as his Healer's Codex lets the supplies reach unless given.

Every batch runs on the upper half of the cores (`cpu_budget.cpus()`, off the game's chiplet) at idle priority, live
task or not. While a live task plays (any character's: the store's task list, as `ctl status` reads it) a batch of more
than SMALL_RUNS runs waits for the batches started before it (`batch_guard`, AGENTS.md), and every batch runs at most
`cpu_budget.workers()` workers, fewer under lag (sim/governor.py); `--force-parallel` runs beside other batches, once
no live task plays. A batch simulated
before on the same code, data, prior rows and arguments gives the stored summaries at once (sim/cache.py, the main
checkout's logs/sim_cache, 7 days); `--no-cache` simulates it again, `--log` and `--trace` always do.
"""
from __future__ import annotations

import argparse
import json
import os
import pathlib
import re
import sqlite3
import subprocess
import sys
import tempfile
import time as _wall

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.dirname(HERE))

import cpu_budget  # noqa: E402
from sim import cache  # noqa: E402
from sim import dmg_scan  # noqa: E402
from sim import governor  # noqa: E402
from sim import modal_run  # noqa: E402
from sim import trace as simtrace  # noqa: E402

# game time: after the live-server cut (hunt_return.LIVE_SINCE), so the return rule reads a career's own visits as it
# reads the live store's (from 2026-10-12 21:16:30, the trip's start, it read none: "a death every 80 min", its prior,
# whatever the career had seen), and after every live row a --prior store brings (none later than 2026-10-20)
EPOCH = 1792558800.0          # 2026-10-21 00:00 local
RUN_GAP_S = 600.0             # a career's next run starts this long after the last ended (live: median 685 s between
                              # Logan's pets runs, 43 gaps under 3 h, 2026-10-15..20); not under crawl.RESPAWN_S: the
                              # world starts fresh each run, so the runner mustn't think its last kills' areas still rest
# The batch guard (user 2026-12-16: "There are too many tests running and the CPU was overwhelmed, lag got Logan
# killed": four batches at --jobs 4, 16 workers, the CPU at 76 %, 0.6-2.5 s round trips in the game, Logan dead on
# Ossuary 3 at 20:09:35; harness/lag.py). While a live task plays: one batch of more than SMALL_RUNS runs at a time, at
# most LIVE_JOBS workers (both threads of the upper half of the cores, user 2026-12-19; the lag governor, sim/governor.py,
# runs fewer under lag).
LIVE_JOBS = cpu_budget.workers()
SMALL_RUNS = 2                # a job of this many runs or fewer doesn't wait behind a batch (it shares its CPUs)
GUARD_POLL_S = 30.0           # a waiting batch looks again this often
_TOKEN = re.compile(r'"([^"]*)"|(\S+)')
_OPT_ARG = ("-X", "-W", "-Q")  # interpreter options with an argument of their own
# careers when --careers isn't given: the old --jobs default (CPU count - 1), so a batch's draws (each career one
# memory store) stay those of the batches in docs/NOTES.md, whatever --jobs is now
DEFAULT_CAREERS = max(1, (os.cpu_count() or 2) - 1)


def runner_args(sc: dict, extra: list[str], minutes: float, at_hunt: bool = False) -> list[str]:
    tome = f"0x{sc['recall']['tome']:08X}"
    hunt_row = sc["recall"]["rows"][1]["name"]
    have = set(a for a in extra if a.startswith("--"))
    out = list(extra)
    rn = sc.get("runner") or {}
    # a level's own `timeout` (scenario.select_level) over --minutes: 0 runs as the live runs there, leaving on the
    # runner's other rules (the time limit fences the crawl's reach: loop_hunt out_bound)
    defaults = [("--pets", []), ("--leave-recall", [tome]), ("--timeout", [str(rn.get("timeout", minutes * 60))]),
                ("--no-drop-off", []),   # no home in the scenario
                ("--no-armor-aspect", [])]   # no Aspect Mastery menu: the suit's aspect is the scenario's armor.suit
    ev = sc.get("event")
    if ev is not None:
        # the Winterlands: in by the train conductor (the instance's), out by the session's end, no leave gate; the
        # runner recalls to the Prevalia bank with --enter-recall even from a start inside (loop_hunt winterlands_args)
        defaults += [("--winterlands", [ev.get("instance", "normal")]), ("--tickets", [str(ev["ticket"]["pack"])])]
        if at_hunt:
            defaults += [("--enter-recall", [tome]), ("--enter-rune", [hunt_row])]
    elif rn.get("leave_gates"):
        if "--leave-gate" not in have:
            for x, y in rn["leave_gates"]:
                out += ["--leave-gate", str(x), str(y)]
            if "--leave-via" not in have:
                for x, y in rn.get("leave_via") or []:
                    out += ["--leave-via", str(x), str(y)]
        defaults.append(("--gate-dest", [rn["gate_dest"]]))
    if not at_hunt:
        defaults += [("--enter-recall", [tome]), ("--enter-rune", [hunt_row])]
    for flag, vals in defaults:
        if flag not in have:
            out += [flag, *vals]
    if not at_hunt and "--enter-via" not in have and "--no-enter-via" not in have:
        for x, y in rn.get("enter_via") or []:
            out += ["--enter-via", str(x), str(y)]
        if "--fight-via" not in have:
            for x, y in rn.get("fight_via") or []:
                out += ["--fight-via", str(x), str(y)]
    if rn.get("heal_in_place") and "--heal-in-place" not in have and "--no-heal-in-place" not in have:
        out.append("--heal-in-place")
    if rn.get("crawl_dwell") is not None and "--crawl-dwell" not in have:
        out += ["--crawl-dwell", str(rn["crawl_dwell"])]
    if "--crawl-avoid" not in have and "--no-crawl-avoid" not in have:
        for box in rn.get("crawl_avoid") or []:
            out += ["--crawl-avoid", *map(str, box)]
    if "--crawl-box" not in have and "--no-crawl-box" not in have:
        for box in rn.get("crawl_box") or []:
            out += ["--crawl-box", *map(str, box)]
    out = [a for a in out if a not in ("--no-heal-in-place", "--no-crawl-avoid", "--no-crawl-box", "--no-enter-via")]
    if "--crawl" not in have and "--fight-spot" not in have and "--no-crawl" not in have:
        out.append("--crawl")
    return [a for a in out if a != "--no-crawl"]


def read_prior(prior: str, serial: int) -> tuple[list, list, list]:
    """The hunt history of character `serial` in the store `prior` (the live one), (episodes, job events, prices): the
    hunt episodes and job events the runner learns from (crawl.load_prior's fights, loot and zone stats,
    hunt_return.model's visits, deaths and leaves), rows older than EPOCH only; and the prices (the runner's carried
    value, crawl.kill_loot's item values). A `loot` event's items get the name the client showed them by (the store's
    `names` events, which aren't copied), as the runner records it since 2026-12-16."""
    import hunt_return
    import sqlite3
    src = sqlite3.connect(f"file:{prior}?mode=ro", uri=True)
    eps = src.execute("SELECT loop, t_start, t_end, data, char_serial FROM episodes WHERE loop='hunt' "
                      "AND (char_serial=? OR char_serial IS NULL) AND t_start<?", (serial, EPOCH)).fetchall()
    evs = src.execute("SELECT t, job, kind, facet, x, y, data, char_serial FROM job_events WHERE job='hunt' "
                      "AND (char_serial=? OR char_serial IS NULL) AND t<?", (serial, EPOCH)).fetchall()
    prices = src.execute("SELECT item, price_gp, t, source, note FROM prices").fetchall()
    loot = {i: json.loads(e[6]) for i, e in enumerate(evs) if e[2] == "loot"}
    need = {int(it["serial"], 16) for d in loot.values() for it in d.get("items") or ()
            if not it.get("name") and isinstance(it.get("serial"), str)}
    names = hunt_return.store_names(src, need)
    src.close()
    for i, d in loot.items():
        named = False
        for it in d.get("items") or ():
            s = it.get("serial")
            n = names.get(int(s, 16)) if isinstance(s, str) and not it.get("name") else None
            if n:
                it["name"], named = n, True
        if named:
            evs[i] = (*evs[i][:6], json.dumps(d), evs[i][7])
    return eps, evs, prices


def seed_prior(db: str, prior: str, serial: int) -> int:
    """Copy read_prior's rows of character `serial` from the store `prior` into `db`. The rows read; 0 when none."""
    if prior.endswith(".prior.db"):
        import shutil
        os.makedirs(os.path.dirname(os.path.abspath(db)), exist_ok=True)
        for ext in ("-wal", "-shm"):
            if os.path.exists(db + ext):
                os.unlink(db + ext)
        shutil.copyfile(prior, db)
        con = sqlite3.connect(f"file:{db}?mode=ro", uri=True)
        try:
            n_ep = con.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
            n_ev = con.execute("SELECT COUNT(*) FROM job_events").fetchone()[0]
            return int(n_ep + n_ev)
        finally:
            con.close()
    import memory
    eps, evs, prices = read_prior(prior, serial)
    store = memory.Memory(db)
    with store.con:
        store.con.executemany("INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES(?,?,?,?,?)", eps)
        store.con.executemany("INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) "
                              "VALUES(?,?,?,?,?,?,?,?)", evs)
        store.con.executemany("INSERT INTO prices(item, price_gp, t, source, note) VALUES(?,?,?,?,?)", prices)
    store.close()
    return len(eps) + len(evs)


def live_db() -> str:
    """The live memory store: $UO_MAIN_DB (the nightly's), else the main checkout's harness/data/harness.db (from a
    worktree, whose .git is a file naming <main>/.git/worktrees/<name>, the main checkout's, which the live farm uses)."""
    return os.environ.get("UO_MAIN_DB") or os.path.join(cache.main_root(), "harness", "data", "harness.db")


def live_tasks(db: str) -> list[dict]:
    """The running tasks of every character, as `ctl status` builds its `tasks` list (task_wrap: the store's task
    entries whose wrapper lives), read-only: no lock, no network, a dead entry left for ctl to report."""
    import task_wrap as tw
    if not os.path.exists(db):
        return []
    con = sqlite3.connect(f"{pathlib.Path(db).as_uri()}?mode=ro", uri=True, timeout=30)
    try:
        row = con.execute("SELECT value FROM meta WHERE key=?", (tw.TASKS_KEY,)).fetchone()
    finally:
        con.close()
    return [e for e in (json.loads(row[0]) if row and row[0] else []) if tw.entry_alive(e)]


def is_batch(cmdline: str | None) -> bool:
    """A command line running this script or the ocean's (ocean_run.py): `<python> [options] [...]sim/run.py ...` or
    `<python> -m sim.run ...`."""
    toks = [a or b for a, b in _TOKEN.findall(cmdline or "")][1:]
    while toks and toks[0].startswith("-") and toks[0] not in ("-m", "-c"):
        toks = toks[2:] if toks[0] in _OPT_ARG else toks[1:]
    if not toks:
        return False
    if toks[0] == "-m":
        return toks[1:2] in (["sim.run"], ["harness.sim.run"], ["sim.ocean_run"], ["harness.sim.ocean_run"])
    return re.search(r"(^|[\\/])sim[\\/](ocean_)?run\.py$", toks[0]) is not None


def count_batches(rows: list[dict], me: int) -> int:
    """The other batches started before this one, from Win32_Process rows {ProcessId, ParentProcessId, CommandLine,
    Created}: a python running this script (is_batch) counts once (a match under a match is the same batch: a venv
    launcher's child), never this process's own; only those created before ours (the same tick: the lower pid), so
    batches that start together don't wait on each other and they go one after another."""
    by = {r["ProcessId"]: r for r in rows}
    runs = {p for p, r in by.items() if is_batch(r.get("CommandLine"))}

    def root(p):
        seen = {p}
        while (up := by.get(p, {}).get("ParentProcessId")) in runs and up not in seen:
            p = up
            seen.add(p)
        return p

    mine = root(me)
    order = lambda p: (by.get(p, {}).get("Created") or 0, p)    # noqa: E731
    return sum(1 for p in runs if root(p) == p and p != mine and order(p) < order(mine))


def other_batches() -> int:
    """count_batches over the python processes Get-CimInstance Win32_Process lists (psutil isn't installed). Counts,
    never kills (AGENTS.md)."""
    ps = ("Get-CimInstance Win32_Process -Filter \"Name like 'python%'\" | Select-Object ProcessId,ParentProcessId,"
          "CommandLine,@{n='Created';e={$PSItem.CreationDate.ToFileTimeUtc()}} | ConvertTo-Json -Compress")
    out = subprocess.run(["powershell", "-NoProfile", "-NonInteractive", "-Command", ps], capture_output=True,
                         text=True, timeout=120, check=True).stdout.strip()
    rows = json.loads(out) if out else []
    return count_batches([rows] if isinstance(rows, dict) else rows, os.getpid())


def batch_gate(live: list[dict], others: int, jobs: int, force_parallel: bool,
               runs: int = SMALL_RUNS + 1) -> tuple[bool, int, str]:
    """(wait, jobs, why): what a batch about to start does. No live task: it goes with its --jobs. A live task: a batch
    of more than SMALL_RUNS `runs` waits while `others` batches started before it run, then goes with at most LIVE_JOBS
    workers; --force-parallel (the nightly) waits for the live tasks to end instead and then goes beside the other
    batches with its --jobs."""
    if not live:
        return False, jobs, ""
    names = ", ".join(f"{e.get('task_id') or e.get('task')}" for e in live)
    if force_parallel:
        return True, jobs, f"--force-parallel: waiting for the live task(s) {names} to end"
    if others and runs > SMALL_RUNS:
        return True, jobs, f"{others} other simulator batch(es) running while {names} plays: waiting for them"
    if jobs > LIVE_JOBS:
        return False, LIVE_JOBS, f"{names} plays: --jobs {jobs} capped at {LIVE_JOBS}"
    return False, jobs, ""


def leave_hurt(world, clock, rec: dict) -> int | None:
    """The damage on Logan over a leave's walk (run_once's `leave_events`): the level's numbers on him (World.level_hits)
    from the walk's start (the event's time less its walk_s) to the event. None without a walk_s."""
    walk_s = (rec.get("gate") or {}).get("walk_s")
    if walk_s is None or rec.get("ev_t") is None:
        return None
    t1 = rec["ev_t"] - clock.epoch0
    return round(sum(n for t, _by, n in world.level_hits if t1 - walk_s - 1.0 <= t <= t1 + 1.0))


def batch_guard(jobs: int, force_parallel: bool, runs: int = SMALL_RUNS + 1) -> int:
    """batch_gate on the live store's tasks and the running batches, every GUARD_POLL_S until it goes; a line on stderr
    when it waits (again when the reason changes) and when it caps --jobs. -> the workers to use."""
    db, said = live_db(), None
    while True:
        live = live_tasks(db)
        others = other_batches() if live and not force_parallel and runs > SMALL_RUNS else 0
        wait, n, why = batch_gate(live, others, jobs, force_parallel, runs)
        if not wait:
            if why:
                print(f"batch guard: {why}", file=sys.stderr, flush=True)
            elif said:
                print("batch guard: going", file=sys.stderr, flush=True)
            return n
        if why != said:
            print(f"batch guard: {why}; looking again every {GUARD_POLL_S:.0f} s", file=sys.stderr, flush=True)
            said = why
        _wall.sleep(GUARD_POLL_S)


def run_once(seed: int, extra: list[str], scenario: str = "mausoleum", minutes: float = 30.0,
             at_hunt: bool = False, sets: tuple = (), db: str | None = None, others: bool | None = None,
             eerie: bool = False, epoch: float = EPOCH, prior: str | None = None, reds: bool = False,
             trace: str | None = None, area: tuple | None = None, armor: dict | None = None,
             instrument: str | None = None, team: str | None = None, bestiary: str | None = None,
             levels: tuple = (), links: str | None = None, dungeon_level: str | None = None,
             week: str = "normal") -> dict:
    """One simulated hunt; the summary dict. The runner starts at home and recalls in, or (at_hunt)
    on the hunting level. `sets`: "module.NAME=value" overrides of runner constants for this run
    (experiments, e.g. "tamer.FALLBACK_S=0"; the value is a Python literal). `db`: the runner's
    memory store (a career's, kept across its runs: crawl priors, fights, avoided types, learnt
    teleporters), else a fresh one (with `prior`'s hunt history: seed_prior). `others`: other players on the
    level (the scenario's `others`): True on, False off, None the block's `enabled` (off in every scenario but
    Shadowspire Cathedral's, so earlier batches stay comparable); `eerie`: the Field of
    Souls' eerie corpses (the scenario's `eerie`, off by default too); `reds`: red players (the scenario's `reds`, off
    by default; a number: groups arriving an hour instead of its `arrive_per_h`). `epoch`: the game time it starts at.
    `trace`: record the run's trace (sim/trace.py) to this path.
    `area`: the hunting level's box (x0, y0, x1, y1) for the per-hour numbers instead of the scenario's. `armor`:
    {aspect_tier, ar} over the scenario's `player.armor` (--aspect-tier: the suit's Command tier, so its AR and the
    pets' follower damage, speed and resistance; "off": no aspect active; --armor: the AR itself). `instrument`: the
    instrument quality Logan plays instead of the scenario's `bard.instrument` (--instrument: a key of
    `bard.instrument_bonus`). `team` / `bestiary`:
    Logan's pets (a preset or pet names) and bestiary loadout (a name, "none" or a .json file) instead of the
    scenario's (--team / --bestiary, sim/pets.select); `levels`: "NAME=LEVEL" for pets at another level than their
    Guide's (--pet-level: a past window's). `links`: a Mastery Chain spec instead of Logan's chain (--links,
    sim/chain.py). `dungeon_level`: hunt this level of the dungeon (--level, scenario.select_level) instead of the
    scenario's; `area` still overrides its box. `week`: the dungeon's weekly status (--week: normal, the scenario's
    numbers, or challenger / sanctuary, scaled by scenario.WEEKS)."""
    import ast
    import importlib
    import loop_hunt
    import memory
    import tamer  # noqa: F401 - loaded before the clock is installed
    import crawl  # noqa: F401
    import escape  # noqa: F401
    from agent_link import Abort
    from sim import clock as simclock
    from sim.link import SimLink
    from sim import chain, pets
    from sim.scenario import bard_eff, load, play, select_level
    from sim import world as world_mod
    from sim.world import World

    for s in sets:
        name, value = s.split("=", 1)
        mod, attr = name.rsplit(".", 1)
        m = importlib.import_module(mod)
        if not hasattr(m, attr):
            raise ValueError(f"--set {s}: {mod} has no {attr}")
        setattr(m, attr, ast.literal_eval(value))
    sc = load(scenario, week=week)
    select_level(sc, dungeon_level)
    if sc.get("event") is not None and "--tickets" in extra and int(extra[extra.index("--tickets") + 1]):
        sc["event"]["ticket"]["pack"] = int(extra[extra.index("--tickets") + 1])   # the runner's sessions in the pack
    if not at_hunt:
        sc["player"]["start"] = sc["recall"]["rows"][0]["at"]
    for flag, on in (("others", others), ("eerie", eerie), ("reds", reds)):
        if on:
            if flag not in sc:
                raise ValueError(f"--{flag}: scenario {scenario} has no `{flag}` block")
            sc[flag]["enabled"] = True
    if world_mod.UNSEEN_FILL and sc.get("unseen_fill") and others is not False:
        sc["unseen_on"] = True               # the other hunters' kills out of our view (World._unseen_tick)
    if others is False and "others" in sc:
        sc["others"]["enabled"] = False
    if reds is not True and reds:
        sc["reds"]["arrive_per_h"] = float(reds)   # --reds RATE: groups an hour instead of the scenario's
    for k, v in (armor or {}).items():
        if v is not None:
            (sc["player"]["armor"]["suit"] if k == "aspect_tier" else sc["player"]["armor"])[k] = \
                None if v == "off" else v
    if area:
        sc["area"] = list(area)
    if instrument:
        play(sc, instrument)
    if links:
        chain.apply(sc, links)
    pets.select(sc, team, bestiary, levels)  # after the armor and the chain: they set the pets' numbers
    # the runner's --vet-range is the character's: the supplies' reach with his codex (Without Borders), unless given
    rargs = extra if "--vet-range" in extra else extra + ["--vet-range", str(sc["vet"]["range"])]
    clock = simclock.SimClock(epoch=epoch)
    world = World(sc, seed=seed)
    link = SimLink(world, clock)
    tracer, stdout = None, sys.stdout
    if trace:
        tracer = simtrace.Tracer(world, trace, label=scenario + (f" level {dungeon_level}" if dungeon_level else ""),
                                 seed=seed,
                                 runner_args=runner_args(sc, rargs, minutes, at_hunt), epoch=epoch)
        sys.stdout = tracer.tee(sys.stdout)
    if db is None:
        db = os.path.join(tempfile.mkdtemp(prefix="sim_"), "harness.db")
        if prior:
            seed_prior(db, prior, sc["player"]["serial"])
    args = loop_hunt.arg_parser().parse_args(runner_args(sc, rargs, minutes, at_hunt)
                                             + ["--memory", db, "--seed", str(seed)])
    if args.winterlands:
        loop_hunt.winterlands_args(args)    # what main() adds live: the crawl box, the station kept out, play fast
    patched = simclock.install(clock)
    store = memory.Memory(db)
    # a career's store holds its earlier runs: this run's rows are those past these ids (junctures too: before, a
    # pet left behind in a career's run counted again in each later run of it, the batch's `runs_with_pet_left_behind`)
    first_ep, first_ev, first_j = (store.con.execute(f"SELECT COALESCE(MAX(id), 0) FROM {t}").fetchone()[0]
                                   for t in ("episodes", "job_events", "junctures"))
    wall0, paused0 = _wall.perf_counter(), simclock.PAUSED_S
    outcome, error = "done", None
    loop = None
    try:
        loop = loop_hunt.HuntLoop(link, store, args)
        world.engaged_fn = lambda: loop.engaged
        loop.run()
    except Abort as e:
        outcome, error = "aborted", str(e)
    except Exception as e:  # noqa: BLE001 - a crash is a result too
        import traceback
        outcome, error = "crashed", f"{type(e).__name__}: {e}\n{traceback.format_exc()}"
    finally:
        if loop is not None:
            try:
                loop.end_visit("stopped")
            except Exception:  # noqa: BLE001
                pass
        simclock.uninstall(patched)
        sys.stdout = stdout
    wall = _wall.perf_counter() - wall0 - (simclock.PAUSED_S - paused0)   # less the lag governor's pauses
    juncs = [{"kind": j["kind"], "severity": j["severity"], "summary": j["summary"][:160]}
             for j in store.junctures(after_id=first_j, limit=200)]
    episodes = store.episodes("hunt")
    visits = [json.loads(d) for (d,) in store.con.execute(
        "SELECT data FROM episodes WHERE loop='hunt' AND id>? ORDER BY id", (first_ep,))]
    records = [{"kind": k, "x": x, "y": y, **json.loads(d), "ev_t": t} for k, x, y, t, d in store.con.execute(
        "SELECT kind, x, y, t, data FROM job_events WHERE job='hunt' AND kind IN ('fight', 'death', 'leave', 'oxygen') "
        "AND id>? ORDER BY id", (first_ev,))]
    store.close()
    m = world.metrics
    pl = world.player
    r = {"seed": seed, "level": dungeon_level, "outcome": outcome, "error": error, "sim_s": round(clock.elapsed, 1),
            "wall_s": round(wall, 2), "speed_x": round(clock.elapsed / wall, 1) if wall else None,
            "kills": m["kills"], "kills_unbarded": m.get("kills_unbarded", 0), "kills_by": m["kills_by"],
            "bard_lat": m.get("bard_lat", []),
            "gold_looted": m["gold_looted"], "xp": m.get("xp", 0),
            # banked: what reached home (World._land); lost: what a death left on the corpse
            "gold_banked": m["gold_banked"], "gold_lost": m["gold_looted"] - m["gold_banked"] if m["deaths"] else 0,
            # the loot items' value (World._loot: their `loot:<name>` price), looted and banked; value: gold + items
            "items_looted_gp": m["items_looted_gp"], "items_banked_gp": m["items_banked_gp"],
            "value_banked": m["gold_banked"] + m["items_banked_gp"],
            "hunt_s": round(m["hunt_s"], 1), "place_s": {k: round(v, 1) for k, v in m.get("place_s", {}).items()},
            "kills_per_min": round(m["kills"] / max(clock.elapsed / 60, 1e-9), 2),
            "player_damage_taken": round(m["player_damage_taken"]), "player_hits_end": int(pl.hits), "player_ar": pl.ar,
            "instrument": sc["bard"].get("instrument"), "bard_eff": bard_eff(sc),
            "chain": {k: v["total"] for k, v in sorted(sc["chain"]["links"].items())},
            "chain_links": sum(v["n"] for v in sc["chain"]["links"].values()),
            "team": sc["party"]["team"], "bestiary": sc["party"]["bestiary"], "levels": sc["party"]["levels"],
            "party_warnings": sc["party"]["warnings"],
            "deaths": m["deaths"], "pet_deaths": m["pet_deaths"], "pets_left": m["pets_left"],
            "pets_end": {p.name: p.pct() for p in world.pets()},
            "pet_damage_taken": m["pet_damage_taken"], "player_damage_by": m.get("player_damage_by", {}),
            "player_damage_kind": m.get("player_damage_kind", {}),          # {'<kind>: <attacker>': damage}
            # off the hunting level (the walks in and out): Logan's damage and seconds by the scenario's `transit` box
            "player_damage_off": m.get("player_damage_off", {}),
            "player_damage_off_kind": m.get("player_damage_off_kind", {}),   # {'level 1: <kind>: <attacker>': damage}
            "off_s": {k: round(v, 1) for k, v in m.get("off_s", {}).items()},
            # the worst 4 s windows on Logan on the level, none overlapping, of BURST_HIGH or more: [game s, total, by]
            # (sim/dmg_scan.bursts, as the live scan counts them)
            "bursts": [[round(t, 1), n, by] for t, n, by in dmg_scan.bursts(world.level_hits,
                                                                            least=dmg_scan.BURST_HIGH)],
            "most_4s": max((n for _t, n, _by in dmg_scan.bursts(world.level_hits)), default=0),
            "pet_damage_by": m.get("pet_damage_by", {}), "pet_damage_dealt": m.get("pet_damage_dealt", {}),
            "vet_uses": m["vet_uses"], "potions": m["potions"],
            "bard": m["bard"], "guard_commands": m["guard_commands"], "kill_commands": m["kill_commands"],
            "patrol_commands": m["patrol_commands"],
            "follow_commands": m["follow_commands"], "aggressive_acts": m["aggressive_acts"],
            "recalls": m["recalls"], "steps": m["steps"], "denied_steps": m["denied_steps"],
            "shoves": m["shoves"], "shoves_by": m.get("shoves_by", {}), "refresh_potions": m["refresh_potions"],
            "stam_below_s": round(m["stam_below_s"], 1),
            "on_us_s": {k: round(m.get(f"on_us{s}_s", 0.0), 1)
                        for k, s in (("all", ""), ("undiscorded", "_undiscorded"), ("unbarded", "_unbarded"))},
            "stacks": {k: m.get(k, {}) for k in ("backlash", "pressure_stacks", "bleed_stacks", "festering", "glowmark", "spike_traps")},
            "fizzles": m.get("fizzles", {}),
            "death_causes": m.get("death_causes", []),
            "others": {k: m[k] for k in ("others_arrived", "others_kills", "others_kills_in_view", "others_kills_unseen",
                                         "others_view_s",
                                         "others_dwell", "others_by_level",
                                         "kill_on_others", "blue_corpse_opens", "wait_on_others_s",
                                         "wait_on_others_mobs", "kill_on_allies", "ally_corpse_opens")
                       if k in m} if world.others_on else None,
            "eerie": {k: m.get(k, 0) for k in ("eerie_spawned", "eerie_seen", "soul_jars")} if world.eerie_on else None,
            "reds": world.reds.summary() if world.reds.on else None,
            # Tidal Tomb's: seconds under water, oxygen deprivation damage by victim, the dolphin's refills, the runner's
            # refill legs (its `oxygen` job events); broodlings by type
            "oxygen": {"underwater_s": round(m.get("underwater_s", 0.0), 1), "damage": m.get("oxygen_damage", {}),
                       "dolphin_refills": m.get("dolphin_refills", 0),
                       "legs": [{k: r.get(k) for k in ("refill", "tile", "under_s", "steps", "mobs", "s", "outcome")}
                                for r in records if r["kind"] == "oxygen"]}
            if world.sc.get("oxygen") else None,
            "broodlings": m.get("broodlings", {}),
            # clearwater groupers' bubbles: thrown, and the hits and damage on us and on the pets; ocean bedrocks' spray
            # the same (sprays); lowtide scavengers' large swings and dungeon-nest crabs' digs the same (digs)
            "bubbles": m.get("bubbles", {}), "spray": m.get("spray", {}),
            "mixture": m.get("mixture", {}),          # the Ossuary embalmers' mixtures: thrown, ignited, hits on us, pets
            "large_swing": m.get("large_swing", {}), "dig": m.get("dig", {}),
            "execution": m.get("execution", {}),      # the Ossuary executioners' executions: hits and damage on us, pets
            "pinches": m.get("pinches", {}),          # giant pincer crabs' pinches (World._pinch) by victim
            "dives": m.get("dives", {}),              # voidfins' dives (World._dive) by type
            # respawned vampiric consorts hidden at their spawn (World._lurk) and their bites out of hiding, by type
            "lurk": {"lurkers": m.get("lurkers", {}), "bites": m.get("lurk_bites", {})},
            # a boss's rotation (Marinerbane): its moves by kind, its summons by type, its barrels (thrown, hits and
            # damage on us and on the pets), the players it grew by
            "boss_moves": m.get("boss_moves", {}), "boss_summons": m.get("boss_summons", {}),
            "barrels": m.get("barrels", {}), "boss_size": m.get("boss_size", {}),
            "met": m.get("met", {}),
            # shy monsters' wakes (World._wake_record; sim/wake_scan.py --sim) and their turns to the new nearest
            "wakes": m.get("wakes", []), "retargets_near": m.get("retargets_near", {}),
            **event_fields(world),
            "violations": m["violations"], "junctures": juncs,
            "runner_totals": dict(loop.totals) if loop is not None else None,
            "episodes": len(episodes),
            # the runner's own records, as the live store keeps them (sim/parity.py compares the two)
            "visits": visits, "fights": [{k: r.get(k) for k in ("name", "fight_s", "hits_lost", "outcome")}
                                         for r in records if r["kind"] == "fight"],
            "death_events": [{k: r.get(k) for k in ("x", "y", "cause")} for r in records if r["kind"] == "death"],
            # the leave gate's walk (loop_hunt leave_by_gate): the gate walked to, its steps and seconds, through or not,
            # and the damage on Logan over the walk (`hurt`: the level's numbers on him in its last walk_s before the event)
            "leave_events": [{k: r.get(k) for k in ("x", "y", "why", "hits")} | {"died": "died" in str(r.get("gate"))}
                             | {k: (r.get("gate") or {}).get(k) for k in ("gate", "walk_steps", "walk_s", "ok")}
                             | {"hurt": leave_hurt(world, clock, r)}
                             for r in records if r["kind"] == "leave"]}
    if tracer is not None:
        tracer.close({k: r[k] for k in ("outcome", "kills", "deaths", "player_damage_taken")}
                     | {"pet_deaths": len(r["pet_deaths"])})
        print(f"trace: {trace}", file=sys.stderr)
    return r


def event_fields(world) -> dict:
    """A run's Winterlands numbers (World.event_summary), {} without a scenario `event`: the score lines' points, the
    sessions, points a session and a minute inside one, the paid kills, each session's row, the gifts by outcome, the
    tickets left, the conductor's refusals."""
    ev = world.event_summary()
    if ev is None:
        return {}
    rows = ev["sessions"]
    pts = sum(r["points"] for r in rows)
    mins = sum(r["end_s"] - r["start_s"] for r in rows) / 60
    return {"event_points": pts, "event_sessions": len(rows),
            "event_points_per_session": round(pts / len(rows)) if rows else None,
            "event_points_per_min": round(pts / mins, 1) if mins else None,
            "event_kills_paid": sum(r["kills_paid"] for r in rows), "event_minutes": round(mins, 2),
            "event_sessions_detail": rows, "event_score": ev["score"], "event_gifts": ev["gifts"],
            "event_tickets_left": ev["tickets_left"], "event_refused": ev["refused"]}


def event_summary(ok: list[dict]) -> dict:
    """Across runs, the Winterlands numbers (event_fields): points, sessions, points a session (and their spread over
    the closed sessions), points a minute inside a session, paid kills, deaths in sessions, the gifts by outcome."""
    rows = [s for r in ok for s in r.get("event_sessions_detail") or ()]
    pts = sum(r.get("event_points", 0) for r in ok)
    mins = sum(r.get("event_minutes", 0.0) for r in ok)
    full = sorted(s["points"] for s in rows if not s.get("open"))
    gifts = {}
    for r in ok:
        for k, v in (r.get("event_gifts") or {}).items():
            gifts[k] = gifts.get(k, 0) + v
    mean = sum(full) / len(full) if full else None
    return {"event_points": pts, "event_sessions": len(rows),
            "event_points_per_session": round(pts / len(rows)) if rows else None,
            "event_points_per_full_session": round(mean) if full else None,
            "event_full_session_sd": round((sum((x - mean) ** 2 for x in full) / len(full)) ** 0.5) if full else None,
            "event_full_session_min_max": [full[0], full[-1]] if full else None,
            "event_points_per_min": round(pts / mins, 1) if mins else None,
            "event_kills_paid": sum(r.get("event_kills_paid", 0) for r in ok),
            "event_deaths": sum(s["deaths"] for s in rows), "event_gifts": gifts}


def _pool_run(job):
    """One career in a pool worker: its runs one after another on one memory store (each run's
    log to its `log`, or nowhere), each starting RUN_GAP_S of game time after the last ended, as live (the
    store's times read like the live one's: recent kills, the return rule's visits); their summaries, with
    `career` and `career_run`. With a `prior` store the career's store starts with its hunt history. The career holds
    one of the lag governor's slots while it runs (governor.enter)."""
    governor.enter()
    try:
        return _career(job)
    finally:
        governor.leave()


def _career(job):
    career, runs = job
    db = os.path.join(tempfile.mkdtemp(prefix="sim_career_"), "harness.db")
    out_all = []
    epoch = EPOCH
    for k, (seed, extra, scenario, minutes, log, at_hunt, sets, others, eerie, prior, reds, trace, area,
            armor, instrument, team, bestiary, levels, links, dungeon_level, week) in enumerate(runs):
        if career is not None and k == 0 and prior:
            from sim.scenario import load
            seed_prior(db, prior, load(scenario)["player"]["serial"])
        out = open(log, "w", encoding="utf-8") if log else open(os.devnull, "w")
        old = sys.stdout
        sys.stdout = out
        try:
            r = run_once(seed, extra, scenario, minutes, at_hunt, sets, db=db if career is not None else None,
                         others=others, eerie=eerie, epoch=epoch if career is not None else EPOCH,
                         prior=prior if career is None else None, reds=reds, trace=trace, area=area, armor=armor,
                         instrument=instrument, team=team, bestiary=bestiary, levels=levels, links=links,
                         dungeon_level=dungeon_level, week=week)
        finally:
            sys.stdout = old
            out.close()
        epoch += r.get("sim_s", 0.0) + RUN_GAP_S
        out_all.append({**r, "career": career, "career_run": k})
    return out_all


def arg_parser() -> argparse.ArgumentParser:
    """run.py's options (the viz Sim page offers them: sim/simjobs.py)."""
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--scenario", default="mausoleum")
    ap.add_argument("--level", default=None, metavar="NAME",
                    help="hunt this level of the dungeon instead of the scenario's (the runner block's `levels`: its "
                         "area, arrival and ways in and out; e.g. Tidal Tomb's 2)")
    from sim.scenario import WEEKS
    ap.add_argument("--week", default="normal", choices=sorted(WEEKS),
                    help="the dungeon's weekly status: normal (the scenario's numbers), the week's challenger dungeon "
                         "or its sanctuary dungeon (scenario.WEEKS)")
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--runs", type=int, default=1)
    ap.add_argument("--jobs", type=int, default=cpu_budget.workers(),
                    help=f"worker processes (default {cpu_budget.workers()}: the upper half of the cores' threads, off "
                         f"the game's chiplet, cpu_budget); at most {LIVE_JOBS} while a live task plays, fewer under "
                         "lag (sim/governor.py)")
    ap.add_argument("--force-parallel", action="store_true",
                    help="run beside other simulator batches (the nightly): waits until no live task plays instead "
                         "of for the batches started before it")
    ap.add_argument("--minutes", type=float, default=30.0, help="the runner's --timeout, in game minutes")
    ap.add_argument("--at-hunt", action="store_true", help="start on the hunting level (no recall in)")
    ap.add_argument("--log", default=None, help="the runner's log (one run), or a directory (several)")
    ap.add_argument("--json", action="store_true", help="print the summaries as JSON lines")
    ap.add_argument("--compare", action="store_true",
                    help="also print the runs per hour on the hunting level beside the live trip's (scenario `trip`)")
    ap.add_argument("--set", action="append", default=[], metavar="MODULE.NAME=VALUE",
                    help="override a runner constant for the runs (an experiment), e.g. tamer.FALLBACK_S=0")
    ap.add_argument("--careers", type=int, default=0,
                    help="split the runs into this many careers (default: CPU count - 1), each one after another on "
                         "one memory store, as the live runner keeps its memory between runs")
    ap.add_argument("--fresh", action="store_true", help="every run on a fresh memory store (no careers)")
    ap.add_argument("--others", action="store_const", const=True, default=None,
                    help="other players on the level (the scenario's `others`; off by default but in Shadowspire "
                         "Cathedral, docs/SIM.md)")
    ap.add_argument("--no-others", dest="others", action="store_const", const=False,
                    help="no other players, where the scenario has them on by default (Shadowspire Cathedral)")
    ap.add_argument("--eerie", action="store_true",
                    help="the Field of Souls' eerie corpses on the level, empty soul jars in the pack (the scenario's "
                         "`eerie`; off by default)")
    ap.add_argument("--reds", nargs="?", const=True, default=False, type=float, metavar="RATE",
                    help="red players (player killers): the scenario's `reds`, off by default (docs/SIM.md 'Red "
                         "players'); RATE: groups arriving an hour instead of the scenario's arrive_per_h (a stress test)")
    ap.add_argument("--death-downtime-min", type=float, default=None,
                    help="game minutes a death costs beyond the run (resurrection, resupply, the restart) in "
                         "banked_per_h_net; default: the scenario's reds.death_downtime_s")
    ap.add_argument("--prior", default=None, metavar="DB",
                    help="start every career's memory with this store's hunt history for the scenario's character (the "
                         "live store: the crawl's zone knowledge, the return rule's visits; docs/SIM.md 'Parity')")
    ap.add_argument("--trace", nargs="?", const=simtrace.DEFAULT_DIR, default=None, metavar="DIR",
                    help="record each run's trace for the viz Sim page (sim/trace.py) to DIR (default logs/sim_traces)")
    ap.add_argument("--area", type=int, nargs=4, default=None, metavar=("X0", "Y0", "X1", "Y1"),
                    help="the hunting level's box the per-hour numbers count on (default the scenario's `area`; Tidal "
                         "Tomb's level 2: 6815 1907 6969 2100)")
    ap.add_argument("--armor", type=int, default=None, metavar="AR",
                    help="the player's armor rating instead of the scenario's suit (docs/SIM.md 'Player armor'; Logan's "
                         "eras: 86, 118, 130, 133, 135)")
    ap.add_argument("--aspect-tier", type=lambda s: s if s == "off" else int(s), default=None, metavar="T",
                    help="the suit's Command aspect tier instead of the scenario's: its AR (20 %% + 5 %% a tier) and the "
                         "pets' follower damage, speed and resistance (5 %% + 1.5 %% a tier); 'off': no aspect active "
                         "(after a death until it is activated again, or out of arcane essence)")
    ap.add_argument("--instrument", default=None, metavar="QUALITY",
                    help="the instrument quality Logan plays instead of the scenario's bard.instrument (melodious, "
                         "surpassingly / eminently / exceedingly / supremely melodious: +5 .. +25 effective barding; "
                         "docs/SIM.md 'Barding from the effective skill')")
    ap.add_argument("--links", default=None, metavar="SPEC",
                    help="Mastery Chain links instead of Logan's chain, comma-separated: 'current' (start from his), "
                         "'none', TYPE=N[:MATERIAL][+N:MATERIAL] (bronze unless named; types in "
                         "data/sim/mastery_links.json), e.g. 'current, effective_barding=10' (docs/SIM.md 'Mastery "
                         "Chain links')")
    ap.add_argument("--team", default=None, metavar="TEAM",
                    help="a team preset (widows: the scenarios' default, phoenix_gravebug, nightmare_fire, "
                         "nightmares_minion, earth_fire, mantis_earth, phoenix_incubus) or pet names comma-separated")
    ap.add_argument("--bestiary", default=None, metavar="LOADOUT",
                    help="a Taming Bestiary loadout (Phoenix/Gravebug, Random, Nightmare/Fire), none, or a .json file")
    ap.add_argument("--pet-level", action="append", default=[], metavar="NAME=LEVEL",
                    help="a pet at this level instead of its Guide's (repeatable): a past window's, for a comparison "
                         "with the live runs then (docs/SIM.md 'Recalibrating')")
    ap.add_argument("--tickets", type=int, default=None, metavar="N",
                    help="a scenario with an `event` (the Winterlands): N tickets in the pack and the runner's --tickets "
                         "N (its sessions, one after another), instead of the scenario's ticket.pack")
    ap.add_argument("--no-cache", action="store_true",
                    help="simulate even when this batch's results are cached (sim/cache.py)")
    ap.add_argument("--local", action="store_true",
                    help="run on this machine instead of dispatching batches (>2 runs) to Modal")
    ap.add_argument("--modal", action="store_true",
                    help="force execution on Modal even for 1-2 runs (cannot be combined with --log or --trace)")
    return ap


# run.py's options that pick how a batch runs or prints, not what it simulates: not in the result cache's key
_UNCACHED = ("jobs", "force_parallel", "json", "compare", "log", "trace", "no_cache", "death_downtime_min",
             "local", "modal")


_UNSET = object()


def cache_key(a, extra: list[str], careers: int, prior_rows=_UNSET) -> str | None:
    """The result cache's key of this batch (sim/cache.py); None when the cache is off (--no-cache, --log, --trace:
    those want the runs themselves)."""
    if a.no_cache or a.log or a.trace:
        return None
    from sim.scenario import load
    args = {k: v for k, v in vars(a).items() if k not in _UNCACHED}
    args["careers"] = careers
    rows = (read_prior(a.prior, load(a.scenario)["player"]["serial"]) if a.prior else None) \
        if prior_rows is _UNSET else prior_rows
    return cache.key(args, extra, rows)


def cache_hit(key: str | None) -> list[dict] | None:
    d = cache.load(key) if key else None
    if d is None:
        return None
    print(f"sim cache: {key[:12]} hit: {len(d['results'])} runs from {d['created']} (--no-cache simulates them)",
          file=sys.stderr, flush=True)
    return d["results"]


def main(argv=None):
    argv = sys.argv[1:] if argv is None else argv
    argv_all = list(argv)
    extra = []
    if "--" in argv:
        i = argv.index("--")
        argv, extra = argv[:i], argv[i + 1:]
    ap = arg_parser()
    a = ap.parse_args(argv)
    if a.tickets is not None:
        if "--tickets" in extra:
            ap.error("--tickets: give it to run.py or to the runner (after --), not both")
        extra += ["--tickets", str(a.tickets)]
    if a.level:
        from sim.scenario import load, select_level
        try:
            select_level(load(a.scenario), a.level)     # refused here, not in every pool worker
        except ValueError as e:
            ap.error(f"--level: {e}")
    if a.instrument:
        from sim.scenario import load, play
        try:
            play(load(a.scenario), a.instrument)     # an unknown one fails here, not in every pool worker
        except ValueError as e:
            ap.error(f"--instrument: {e}")
    if a.links:
        from sim import chain
        from sim.scenario import load
        sc0 = load(a.scenario)
        try:
            chain.apply(sc0, a.links)
        except ValueError as e:
            ap.error(f"--links: {e}")
        c = sc0["chain"]
        print(f"chain: {chain.describe(c['links'])}" + (f"; {c['over_limit']} more links than Logan's {c['limit']} slots"
                                                         if c["over_limit"] else ""), file=sys.stderr)
    if a.team or a.bestiary or a.pet_level:
        from sim import pets
        from sim.scenario import load
        try:
            pets.select(load(a.scenario), a.team, a.bestiary, a.pet_level)    # refused here, not in every worker
        except (ValueError, OSError) as e:
            ap.error(f"--team/--bestiary/--pet-level: {e}")
    try:
        use_modal, strict_modal = modal_run.should_use_modal(
            runs=a.runs, small_runs=SMALL_RUNS, local=a.local, modal_flag=a.modal, log=a.log, trace=a.trace
        )
    except ValueError as e:
        ap.error(str(e))
    n = a.runs if a.fresh else max(1, min(a.careers or DEFAULT_CAREERS, a.runs))
    prior_rows = None
    if a.prior and (not (a.no_cache or a.log or a.trace) or use_modal):
        from sim.scenario import load
        prior_rows = read_prior(a.prior, load(a.scenario)["player"]["serial"])
    key = cache_key(a, extra, n, prior_rows=prior_rows)
    results = cache_hit(key)
    was_cached = results is not None
    if results is None and use_modal:
        results = modal_run.dispatch_hunt(build_careers(a, extra, n), prior_rows=prior_rows, strict=strict_modal)
    if results is None:
        batch_guard(a.jobs, a.force_parallel, a.runs)
        results = cache_hit(key)        # the batch it waited for may have been this one
        was_cached = results is not None
    if results is None:
        results = simulate(a, extra, n)
    if not was_cached and key and not any(r.get("outcome") == "crashed" for r in results):
        cache.store(key, argv_all, results)
        print(f"sim cache: {key[:12]} stored", file=sys.stderr, flush=True)
    results.sort(key=lambda r: r["seed"])
    for w in dict.fromkeys(w for r in results for w in r.get("party_warnings") or ()):
        print(f"warning: {w}", file=sys.stderr)
    if a.json:
        for r in results:
            print(json.dumps(r))
        return 0
    print(f"{'seed':>4} {'outcome':>8} {'game min':>8} {'x real':>7} {'kills':>5} {'k/min':>5} {'gold':>6} "
          f"{'banked':>6} {'items':>6} {'value':>6} {'dmg us':>6} {'deaths':>6} {'pet deaths':>10} {'vet':>4} "
          f"{'pots':>4} {'viol':>4}")
    for r in results:
        if "sim_s" not in r:
            print(f"{r['seed']:>4} {r['outcome']}")
            continue
        print(f"{r['seed']:>4} {r['outcome']:>8} {r['sim_s'] / 60:>8.1f} {r['speed_x'] or 0:>7.1f} {r['kills']:>5} "
              f"{r['kills_per_min']:>5} {r['gold_looted']:>6} {r['gold_banked']:>6} {r['items_banked_gp']:>6} "
              f"{r['value_banked']:>6} {r['player_damage_taken']:>6} "
              f"{r['deaths']:>6} {len(r['pet_deaths']):>10} {r['vet_uses']:>4} {r['potions']:>4} {len(r['violations']):>4}")
        if r.get("error"):
            print("      " + r["error"].splitlines()[0][:150])
    from sim.scenario import load
    downtime = a.death_downtime_min * 60 if a.death_downtime_min is not None \
        else (load(a.scenario).get("reds") or {}).get("death_downtime_s", 0.0)
    print("all: " + json.dumps(aggregate(results, downtime)))
    if a.compare:
        print(compare(results, load_trip(a.scenario, a.level), a.week))
    return 0


def build_careers(a, extra: list[str], n: int) -> list[tuple]:
    """The `n` career work-items for this batch, independent of execution backend (local pool or Modal)."""
    seeds = list(range(a.seed, a.seed + a.runs))
    logdir = a.log if a.runs > 1 else None
    if logdir:
        os.makedirs(logdir, exist_ok=True)
    st = simtrace.stamp()
    jobs = [(s, extra, a.scenario, a.minutes, os.path.join(logdir, f"run_{s}.log") if logdir else a.log, a.at_hunt,
             tuple(a.set), a.others, a.eerie, a.prior, a.reds,
             simtrace.path_for(a.trace, st, a.scenario, s) if a.trace else None, tuple(a.area) if a.area else None,
             {"ar": a.armor, "aspect_tier": a.aspect_tier}, a.instrument, a.team, a.bestiary, tuple(a.pet_level),
             a.links, a.level, a.week)
            for s in seeds]
    return [(None if a.fresh else c, jobs[c::n]) for c in range(n)]


def simulate(a, extra: list[str], n: int) -> list[dict]:
    """The batch's runs, in `n` careers, on the lag governor's workers."""
    cpu_budget.confine()
    careers = build_careers(a, extra, n)
    # the pool is --jobs big, live task or not: the governor's `allowed` caps the workers that run, both ways, as a live
    # task starts or ends during the batch
    n_workers = max(1, min(a.jobs, len(careers)))
    db = live_db()
    # a task that starts mid-batch: a batch started after another still running stops until it ends (the start-time
    # batch_guard's rule, kept for the whole batch)
    gov = governor.Governor(n_workers, lambda: live_tasks(db),
                            others_fn=None if a.force_parallel or a.runs <= SMALL_RUNS else other_batches)
    gov.start()
    try:
        if len(careers) == 1 or n_workers <= 1:
            governor.attach(*gov.initargs())
            return [r for c in careers for r in _pool_run(c)]
        from concurrent.futures import ProcessPoolExecutor
        with ProcessPoolExecutor(max_workers=n_workers, initializer=governor.worker_init,
                                 initargs=gov.initargs()) as ex:
            return [r for rs in ex.map(_pool_run, careers) for r in rs]
    finally:
        governor.detach()
        gov.stop()


def bard_latency(ok: list[dict]) -> dict:
    """How soon our first bard skill goes at a monster the pets (or we) fight, over our kills (World.bard_lat): those that
    fought us; of them barded before the fight, barded in it (seconds from its first fight to the skill: median, p75,
    p90; the share within 5 and 10 s) and never (seconds from its first fight to its death: median)."""
    rows = [(a, b, d) for r in ok for _, a, b, d, *_ in r.get("bard_lat") or () if a is not None]
    lat = sorted(b - a for a, b, _ in rows if b is not None and b >= a)
    never = sorted(d - a for a, b, d in rows if b is None)

    def q(xs, p):
        return round(xs[min(len(xs) - 1, int(p * len(xs)))], 1) if xs else None
    n = len(rows) or 1
    return {"fought": len(rows), "before": sum(1 for a, b, _ in rows if b is not None and b < a),
            "in_fight": len(lat), "never": len(never),
            "lat_s": {"p50": q(lat, 0.5), "p75": q(lat, 0.75), "p90": q(lat, 0.9)},
            "within_5s": round(sum(1 for x in lat if x <= 5) / n, 3),
            "within_10s": round(sum(1 for x in lat if x <= 10) / n, 3),
            "never_fight_s_p50": q(never, 0.5)}


def aggregate(results: list[dict], downtime_s: float = 0.0) -> dict:
    """Across runs: game hours, kills per game hour, deaths per game hour, the share of runs with a death, a pet
    death, a pet left behind, a crash or a rule violation; gold looted and gold banked (what reached home) per game
    hour, and banked per hour with `downtime_s` of game time added for each death (banked_per_h_net); the loot items'
    value banked per game hour (World._loot) and the full value banked, gold and items (value_banked_per_h, and
    value_banked_per_h_net with the deaths' downtime); the player's ARs
    and his damage taken on the level per game hour; the clearwater groupers' bubbles', the ocean bedrocks' spray's, the
    lowtide scavengers' large swings' and the nest crabs' digs' totals (thrown, sprayed or dug, hits and damage on us and
    on the pets) when any came; Tidal Tomb's oxygen (oxygen_summary) under water; the pet deaths' readouts
    (pet_death_summary) when a pet died."""
    ok = [r for r in results if "sim_s" in r]
    hours = sum(r["sim_s"] for r in ok) / 3600 or 1e-9
    deaths = sum(r["deaths"] for r in ok)
    left = sum(1 for r in ok if any(j["kind"] == "pet_left_behind" for j in r["junctures"]))
    banked = sum(r.get("gold_banked", 0) for r in ok)
    items = sum(r.get("items_banked_gp", 0) for r in ok)
    return {"runs": len(results), "game_h": round(hours, 2), "kills_per_h": round(sum(r["kills"] for r in ok) / hours, 1),
            # our kills with no bard skill of ours at them (World.barded)
            "kills_unbarded_share": round(sum(r.get("kills_unbarded", 0) for r in ok)
                                          / (sum(r["kills"] for r in ok) or 1), 3),
            "bard_latency": bard_latency(ok),
            "gold_per_h": round(sum(r["gold_looted"] for r in ok) / hours),
            "banked_per_h": round(banked / hours),
            "banked_per_h_net": round(banked / (hours + deaths * downtime_s / 3600)),
            "items_banked_per_h": round(items / hours),
            "value_banked_per_h": round((banked + items) / hours),
            "value_banked_per_h_net": round((banked + items) / (hours + deaths * downtime_s / 3600)),
            "gold_lost": sum(r.get("gold_lost", 0) for r in ok),
            # the scenario's `places`: their share of our time alive on the level
            "place_share": {k: round(sum((r.get("place_s") or {}).get(k, 0) for r in ok)
                                     / (sum(r["hunt_s"] for r in ok) or 1e-9), 3)
                            for k in sorted({k for r in ok for k in (r.get("place_s") or {})})},
            "deaths_per_h": round(deaths / hours, 2),
            "player_ar": sorted({r.get("player_ar") for r in ok}),
            "instrument": sorted({r.get("instrument") for r in ok if r.get("instrument")}),
            "bard_eff": sorted({r.get("bard_eff") for r in ok if r.get("bard_eff") is not None}),
            "chain": sorted({json.dumps(r["chain"], sort_keys=True) for r in ok if "chain" in r}),
            "bard": {k: sum((r.get("bard") or {}).get(k, 0) for r in ok)
                     for k in sorted({k for r in ok for k in (r.get("bard") or {})})},
            "team": sorted({", ".join(r["team"]) for r in ok if r.get("team")}),
            "bestiary": sorted({r.get("bestiary") for r in ok if r.get("bestiary")}),
            "player_damage_per_h": round(sum(r["player_damage_taken"] for r in ok) / hours),
            # 4 s windows with BURST_HIGH or more on Logan (sim/dmg_scan.bursts): their count, and per game hour
            "bursts_60": sum(len(r.get("bursts") or ()) for r in ok),
            "bursts_60_per_h": round(sum(len(r.get("bursts") or ()) for r in ok) / hours, 2),
            "runs_with_death": sum(1 for r in ok if r["deaths"]),
            "runs_with_pet_death": sum(1 for r in ok if r["pet_deaths"]),
            "runs_with_pet_left_behind": left,
            # the world's count: a moongate or a recall that left a live pet of ours behind (World._move_party)
            "runs_with_pets_left": sum(1 for r in ok if r["pets_left"]),
            "pets_left": sum(len(e["pets"]) for r in ok for e in r["pets_left"]),
            "crashed": sum(1 for r in results if r.get("outcome") == "crashed"),
            "violations": sum(len(r["violations"]) for r in ok),
            **({"others": others_summary(ok)} if any(r.get("others") for r in ok) else {}),
            **{key: {k: sum((r.get(key) or {}).get(k, 0) for r in ok)
                     for k in sorted({k for r in ok for k in (r.get(key) or {})})}
               for key in ("bubbles", "spray", "mixture", "large_swing", "dig", "boss_moves", "boss_summons", "barrels")
               if any(r.get(key) for r in ok)},
            **({"oxygen": oxygen_summary(ok)} if any(r.get("oxygen") for r in ok) else {}),
            **({"pet_deaths": pet_death_summary(ok)} if any(r["pet_deaths"] for r in ok) else {}),
            **({"reds": reds_summary(ok)} if any(r.get("reds") for r in ok) else {}),
            **(event_summary(ok) if any("event_sessions" in r for r in ok) else {})}


def pet_death_summary(ok: list[dict]) -> dict:
    """Across runs, the pet deaths' readouts (World.die): how many, with us beyond the vet supplies' reach of the pet,
    with a vet heal on it in its last 15 s, and by the source that did it the most damage in those 15 s."""
    ds = [d for r in ok for d in r["pet_deaths"]]
    top = {}
    for d in ds:
        if hurt := d.get("last_15s"):
            k = max(hurt, key=hurt.get)
            top[k] = top.get(k, 0) + 1
    return {"n": len(ds), "us_out_of_vet_reach": sum(1 for d in ds if d.get("vet_reach") is False),
            "vet_healed_15s": sum(1 for d in ds if (d.get("healed_15s") or {}).get("vet")),
            "most_damage_by": dict(sorted(top.items(), key=lambda kv: -kv[1])[:6])}


def oxygen_summary(ok: list[dict]) -> dict:
    """Across runs: hours under water, the deprivation's damage on Logan and on the pets, the dolphin's refills, the
    runner's refill legs by kind and outcome, their median seconds, and the runs that died during one (an outcome
    "failed: died ..." or "stopped": the leg's job event written on the way out of a death)."""
    legs = [g for r in ok for g in (r.get("oxygen") or {}).get("legs", [])]
    dmg = [(r.get("oxygen") or {}).get("damage", {}) for r in ok]
    return {"underwater_h": round(sum((r.get("oxygen") or {}).get("underwater_s", 0) for r in ok) / 3600, 2),
            "damage_player": sum(d.get("player", 0) for d in dmg),
            "damage_pets": sum(v for d in dmg for k, v in d.items() if k != "player"),
            "runs_deprived": sum(1 for d in dmg if d),
            "dolphin_refills": sum((r.get("oxygen") or {}).get("dolphin_refills", 0) for r in ok),
            "legs": {f"{k} {o}": sum(1 for g in legs if g["refill"] == k and str(g["outcome"]).split(":")[0] == o)
                     for k, o in sorted({(g["refill"], str(g["outcome"]).split(":")[0]) for g in legs})},
            "leg_s_median": _median([g["s"] for g in legs]),
            "runs_dead_in_a_leg": sum(1 for r in ok if r["deaths"] and any(
                g["outcome"] == "stopped" or "died" in str(g["outcome"]) for g in (r.get("oxygen") or {}).get("legs", [])))}


def _median(xs):
    xs = sorted(xs)
    return xs[len(xs) // 2] if xs else None


def red_deaths(r: dict) -> list:
    """A run's deaths with a red's damage in their last 15 s (World.die's death_causes)."""
    return [d for d in r.get("death_causes", []) if d["last_15s"].get("red player")]


EAST_WING = (5224, 655, 5247, 737)      # Maus 3's dead-end wing (docs/NOTES.md "Dead in the east wing's dead end")


def in_box(p, b) -> bool:
    return b[0] <= p[0] <= b[2] and b[1] <= p[1] <= b[3]


def reds_summary(ok: list[dict]) -> dict:
    """Red players across runs, as docs/NOTES.md "Red players met live" measured them: group sightings an hour on the
    fight level and an hour of walk-in, their sizes, attack lines (seconds after first sight, distance), red deaths an
    hour on the level, the share of sightings that ended in our death and first sight to death."""
    rs = [(r, r["reds"]) for r in ok if r.get("reds")]
    level_h = sum(x["level_s"] for _, x in rs) / 3600 or 1e-9
    walk_h = sum(x["walkin_s"] for _, x in rs) / 3600 or 1e-9
    hunt = {x.get("hunt_level") or "maus3" for _, x in rs}     # the scenario's fight level (reds.hunt_level)
    sights = [(r, sg) for r, x in rs for sg in x["sightings"]]
    lv = [(r, sg) for r, sg in sights if sg["level"] in hunt]
    wk = [(r, sg) for r, sg in sights if sg["level"] not in hunt and sg["level"] is not None]
    apps = [a for _, x in rs for a in x["appearances"] if a["level"] in hunt]
    att = [a for a in apps if a["attack_s"] is not None]
    sizes = {}
    for _, sg in lv:
        sizes[sg["seen"]] = sizes.get(sg["seen"], 0) + 1
    to_death, fatal = [], 0
    deaths_level = deaths_walk = 0
    split = {"between": [0, 0], "not_between": [0, 0], "east_wing": [0, 0], "elsewhere": [0, 0]}   # [sightings, fatal]
    for r, x in rs:
        for d in red_deaths(r):
            before = [sg for sg in x["sightings"] if sg["t"] <= d["t"]]
            if before:
                sg = max(before, key=lambda s: s["t"])
                to_death.append(round(d["t"] - sg["t"], 1))
                if sg["level"] in hunt:
                    deaths_level += 1
                else:
                    deaths_walk += 1
        for sg in x["sightings"]:
            if sg["level"] not in hunt:
                continue
            dead = any(0 <= d["t"] - sg["t"] <= 60 for d in red_deaths(r))
            fatal += dead
            keys = ["east_wing" if in_box(sg["at"], EAST_WING) else "elsewhere"]
            if sg.get("between") is not None:
                keys.append("between" if sg["between"] else "not_between")
            for k in keys:
                split[k][0] += 1
                split[k][1] += dead
    n_app = len(apps) or 1
    return {"level_h": round(level_h, 2), "walkin_h": round(walk_h, 2),
            "groups_in_view_per_h": round(len(lv) / level_h, 2), "walkin_groups_per_h": round(len(wk) / walk_h, 2),
            "group_sizes": dict(sorted(sizes.items())),
            "appearances": len(apps), "attacked_share": round(len(att) / n_app, 2),
            "attack_s_median": _median([a["attack_s"] for a in att]),
            "attack_d_median": _median([a["attack_d"] for a in att]),
            "red_deaths": deaths_level + deaths_walk, "red_deaths_per_level_h": round(deaths_level / level_h, 2),
            "walkin_red_deaths": deaths_walk,
            "fatal_share": round(fatal / (len(lv) or 1), 2), "sight_to_death_median": _median(to_death),
            # [sightings, fatal]: a red nearer the leave gate than we were at first sight (live 12 / 7 against 5 / 0);
            # Logan in the east wing (x 5224-5247, y 655-737) at first sight (live 7 / 4)
            "fatal_by_place": split,
            # the share of sightings within 2.6 min of our arrival on the level (live 9 of 24), and of a group met
            # before in the run (live ~2-3 of 20)
            "early_share": round(sum(1 for _, sg in lv if sg.get("since_arrival") is not None
                                     and sg["since_arrival"] <= 156) / (len(lv) or 1), 2),
            "repeat_share": round(sum(sum(1 for i, sg in enumerate(gs) if sg["group"] in {g["group"] for g in gs[:i]})
                                      for gs in ([sg for sg in sorted(x["sightings"], key=lambda s: s["t"])
                                                  if sg["level"] in hunt] for _, x in rs)) / (len(lv) or 1), 2),
            "jumps_per_appearance": round(sum(x["jumps"] for _, x in rs) / n_app, 2),
            # gross damage a second on us from its attack line while in view (live: one caster 12-19, melee 6-7)
            "dps_by_kit": {k: round(sum(a.get("dmg", 0) for a in att if a["kit"] == k)
                                    / (sum(a.get("fight_s", 0) for a in att if a["kit"] == k) or 1e-9), 1)
                           for k in sorted({a["kit"] for a in att})},
            "hamstrings": sum(x["hamstrings"] for _, x in rs), "paralyzes": sum(x["paralyzes"] for _, x in rs),
            "potions_stuck": sum(x["potions_stuck"] for _, x in rs),
            "disturbed_recalls": sum(x["disturbed_recalls"] for _, x in rs),
            "monster_on_red_s_per_h": round(sum(x["monster_on_red_s"] for _, x in rs) / level_h),
            "groups_arrived": sum(x["groups_arrived"] for _, x in rs),
            "gold_lost_to_reds": sum(r.get("gold_lost", 0) for r, _ in rs if red_deaths(r))}


def others_summary(ok: list[dict]) -> dict:
    """Other players across runs: in our view on the level (the share of seconds with one or more, the mean count,
    in-view arrivals an hour and stays: the capture's numbers in docs/NOTES.md), their kills, and the runner's
    dealings with them ("All Kill" at a monster on one, opens of their corpses, seconds engaged on a monster
    fighting one before any of ours hurt it, the runner's own kills lost to their loot rights)."""
    rs = [r["others"] for r in ok if r.get("others")]
    view = {}
    for o in rs:
        for n, s in o["others_view_s"].items():
            view[int(n)] = view.get(int(n), 0) + s
    by_level = {}                        # level -> the share of the seconds there with a player in view
    for k in sorted({k for o in rs for k in o.get("others_by_level", {})}):
        rows = [o["others_by_level"].get(k, {}) for o in rs]
        n = sum(s for r in rows for s in r.values())
        by_level[k] = round(sum(s for r in rows for c, s in r.items() if int(c)) / n, 3) if n else None
    secs = sum(view.values()) or 1e-9
    dwell = sorted(d for o in rs for d in o["others_dwell"])
    return {"view_any": round(sum(s for n, s in view.items() if n) / secs, 3),
            "view_mean": round(sum(n * s for n, s in view.items()) / secs, 2),
            "arrivals_in_view_per_h": round(len(dwell) / (secs / 3600), 1),
            "dwell_q": [dwell[int(p * (len(dwell) - 1))] for p in (0.25, 0.5, 0.75, 0.9)] if dwell else [],
            "arrived": sum(o["others_arrived"] for o in rs), "their_kills": sum(o["others_kills"] for o in rs),
            **({"view_by_level": by_level} if by_level else {}),
            "their_kills_in_view_per_h": round(sum(o.get("others_kills_in_view", 0) for o in rs) / (secs / 3600), 1),
            "kill_on_others": sum(o["kill_on_others"] for o in rs),
            "blue_corpse_opens": sum(o["blue_corpse_opens"] for o in rs),
            "kill_on_allies": sum(o.get("kill_on_allies", 0) for o in rs),
            "ally_corpse_opens": sum(o.get("ally_corpse_opens", 0) for o in rs),
            "wait_on_others_s": round(sum(o["wait_on_others_s"] for o in rs)),
            "wait_on_others_mobs": sum(o["wait_on_others_mobs"] for o in rs),
            "lost_kills": sum((r.get("runner_totals") or {}).get("lost_kills", 0) for r in ok)}


def load_trip(scenario: str, level: str | None = None) -> dict:
    """The live trip the runs compare with: the hunted level's (scenario.select_level), {} for a level without one."""
    from sim.scenario import load, select_level
    sc = load(scenario)
    select_level(sc, level)
    return sc.get("trip") or {}


def compare(results: list[dict], trip: dict, week: str) -> str:
    """A table: per hour on the hunting level, the runs' totals beside the live trip's. `week`: the runs' week; the
    trip's (its `week`, else normal) gold is rescaled to it (scenario.WEEKS), its other rates stay as played."""
    from sim.scenario import WEEKS
    tw = trip.get("week", "normal")
    ok = [r for r in results if "sim_s" in r]
    h = sum(r["hunt_s"] for r in ok) / 3600 or 1e-9
    if not trip.get("hunt_s"):
        return "no live trip for this level to compare with (scenario `trip`, or the level's own)"
    th = trip["hunt_s"] / 3600

    def tot(key, sub=None):
        return sum((r[key].get(sub, 0) if sub else r[key]) for r in ok)
    rows = [("kills", tot("kills") / h, trip.get("kills", 0) / th),
            ("damage to us", tot("player_damage_taken") / h, trip.get("player_damage", 0) / th),
            ("vet supplies", tot("vet_uses") / h, trip.get("vet_uses", 0) / th),
            ("heal potions", tot("potions") / h, trip.get("potions", 0) / th),
            ("provocations", (tot("bard", "provoke_ok") + tot("bard", "provoke_fail")) / h, trip.get("provoke", 0) / th),
            ("gold", tot("gold_looted") / h,
             trip.get("gold", 0) * WEEKS[week].get("gold_x", 1.0) / WEEKS[tw].get("gold_x", 1.0) / th)]
    share = [("discord success", tot("bard", "discord_ok"), tot("bard", "discord_fail"),
              trip.get("discord_ok", 0), trip.get("discord_fail", 0)),
             ("peace success", tot("bard", "peace_ok"), tot("bard", "peace_fail"),
              trip.get("peace_ok", 0), trip.get("peace_fail", 0))]
    out = [f"per hour on the level: sim {h:.2f} h over {len(ok)} runs, trip {th * 60:.1f} min",
           f"{'':>16} {'sim':>8} {'trip':>8}"]
    out += [f"{name:>16} {s:>8.1f} {t:>8.1f}" for name, s, t in rows]
    out += [f"{name:>16} {ok_ / max(1, ok_ + f):>8.2f} {tok / max(1, tok + tf):>8.2f}" for name, ok_, f, tok, tf in share]
    if tw != week:
        out.append(f"the trip was a {tw} week's, the runs a {week} week's: its gold rescaled, the other rates as played")
    if ok and {"GraveRobber", "AlaFlambe"} <= set(ok[0].get("team") or ()):
        # the trip's pets: their split of the monsters' damage beside the trip's
        gb, ph = tot("pet_damage_taken", "GraveRobber"), tot("pet_damage_taken", "AlaFlambe")
        out.append(f"{'gravebug:phoenix':>16} {gb / max(1, ph):>8.1f} "
                   f"{trip.get('gravebug_per_war_min', 0) / max(1, trip.get('phoenix_per_war_min', 1)):>8.1f}"
                   "  (damage taken; the trip's per war-minute)")
    return "\n".join(out)


if __name__ == "__main__":
    sys.exit(main())
