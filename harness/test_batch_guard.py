"""Tests of the simulator's batch guard (harness/sim/run.py batch_gate, count_batches; AGENTS.md: one batch at a time
while a live task plays, at most LIVE_JOBS workers) and its lag governor (harness/sim/governor.py: the workers by lag,
their CPUs).

Run: python harness/test_batch_guard.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cpu_budget  # noqa: E402
from sim import governor as gv  # noqa: E402
from sim import run  # noqa: E402

FAILURES = []
LIVE = [{"task_id": "hunt-20261216-195014-f613", "task": "hunt", "char_serial": 1067616}]
PY = r'"C:\Users\Chris Kite\AppData\Local\Programs\Python\Python313\python.exe"'
VENV = r'"C:\Users\Chris Kite\uo-harness\.venv\Scripts\python.exe"'


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def test_gate():
    print("== batch_gate: a live task makes a batch wait for the others and caps its workers; --force-parallel waits "
          "for the live task instead ==")
    check("no live task: goes with its --jobs, whatever else runs", run.batch_gate([], 3, 13, False) == (False, 13, ""))
    wait, jobs, why = run.batch_gate(LIVE, 1, 13, False)
    check("a live task and another batch: waits, the task named", wait and "hunt-20261216-195014-f613" in why, why)
    many = run.LIVE_JOBS + 5
    wait, jobs, why = run.batch_gate(LIVE, 0, many, False)
    check(f"a live task, alone: goes with --jobs {many} capped at {run.LIVE_JOBS}", not wait and jobs == run.LIVE_JOBS
          and "capped" in why, f"{wait} {jobs} {why}")
    check("a live task, alone, --jobs 2: goes with 2", run.batch_gate(LIVE, 0, 2, False) == (False, 2, ""))
    wait, jobs, why = run.batch_gate(LIVE, 0, 13, True)
    check("--force-parallel with a live task: waits for it to end, alone or not", wait and "--force-parallel" in why
          and run.batch_gate(LIVE, 3, 13, True)[0], why)
    check("--force-parallel, nothing live: goes beside the others with its --jobs",
          run.batch_gate([], 3, 13, True) == (False, 13, ""))
    check("a one-run job beside another batch under a live task: goes, no wait",
          not run.batch_gate(LIVE, 1, 13, False, runs=1)[0])
    check("a three-run batch beside another batch under a live task: waits", run.batch_gate(LIVE, 1, 13, False, runs=3)[0])


def test_shed():
    print("== Shed: 4 workers from 150 ms, none from 500, all again after 20 s under 100 ms ==")
    r = lambda ms, n=11, mx=None: {"ms": ms, "n": n, "max_ms": mx if mx is not None else (ms or 0)}   # noqa: E731
    s = gv.Shed()
    check("149 ms: full", s.update(r(149), 0.0) == "full")
    check("150 ms: floor", s.update(r(150), 2.0) == "floor")
    check("500 ms: stop", s.update(r(500), 4.0) == "stop")
    check("from stop, 120 ms keeps stop", s.update(r(120), 6.0) == "stop")
    s.update(r(99), 10.0)
    check("99 ms for 19.9 s keeps the level", s.update(r(99), 29.9) == "stop")
    check("... and for 20 s gives full", s.update(r(99), 30.0) == "full")
    check("under 5 samples the worst round trip stands: 2500 ms max, stop",
          gv.Shed().update({"ms": None, "n": 3, "max_ms": 2500}, 0.0) == "stop")
    s = gv.Shed()
    s.update(r(200), 0.0)
    s.update({"ms": None, "n": 2, "max_ms": 50}, 1.0)
    check("a 50 ms worst under 5 samples counts as calm", s.update(r(None, 2, 50), 21.0) == "full")
    s = gv.Shed()
    s.update(r(200), 0.0)
    s.update(None, 1.0)
    check("no reading: full after the hold", s.update(None, 20.9) == "floor" and s.update(None, 21.0) == "full")


def with_cores(cores):
    old = cpu_budget._cores
    cpu_budget._cores = cores
    return old


def test_allowed_cpus():
    print("== allowed / live_cpus: 16 workers on both threads of the upper half's cores, 4 under lag, none at 500 ms ==")
    old = with_cores([[2 * k, 2 * k + 1] for k in range(16)])
    try:
        check("no live task: all 29", gv.allowed(29, False, "full") == 29)
        check("live: live_workers()", gv.allowed(29, True, "full") == cpu_budget.live_workers() == 16)
        check("live under lag: 4", gv.allowed(29, True, "floor") == 4)
        check("live, 2 workers: 2", gv.allowed(2, True, "full") == 2)
        check("live, stopped: 0", gv.allowed(29, True, "stop") == 0)
        check("16 cores: the live CPUs are 16-31", cpu_budget.live_cpus() == list(range(16, 32)),
              str(cpu_budget.live_cpus()))
        cpu_budget.LIVE_SMT = False
        try:
            check("LIVE_SMT off: 16, 18, .., 30", cpu_budget.live_cpus() == list(range(16, 31, 2)),
                  str(cpu_budget.live_cpus()))
        finally:
            cpu_budget.LIVE_SMT = True
        check("16 cores: one CPU a core but the first's", cpu_budget.cpus_per_core() == list(range(2, 31, 2)))
        check("mode: 15 workers one a core, 16 on every thread", gv.mode(15, False) == gv.MODE_CORES
              and gv.mode(16, False) == gv.MODE_SMT and gv.mode(2, True) == gv.MODE_LIVE)
        cpu_budget._cores = [[0, 1]]
        check("one core: its two threads", cpu_budget.live_cpus() == [0, 1] and cpu_budget.cpus_per_core() == [0])
    finally:
        cpu_budget._cores = old


def test_governor():
    print("== Governor: a live task's lag sets the workers 8, 4, 0, 8; its end moves them to one CPU a core ==")
    old, old_aff = with_cores([[2 * k, 2 * k + 1] for k in range(16)]), cpu_budget.set_affinity
    set_to = []
    cpu_budget.set_affinity = lambda cpus: set_to.append(list(cpus)) or True     # never this test's own process
    tasks = [LIVE]
    lags = iter([{"ms": 40, "n": 11, "max_ms": 60}, {"ms": 220, "n": 11, "max_ms": 400},
                 {"ms": 650, "n": 11, "max_ms": 900}] + [{"ms": 50, "n": 11, "max_ms": 70}] * 3)
    try:
        g = gv.Governor(8, lambda: tasks[0], lambda: next(lags))
        seen = []
        for now in (0.0, 2.0, 4.0, 6.0, 16.0, 26.0):
            g.step(now)
            seen.append((g.state[0], g.state[1]))
        allowed = [a for i, (a, _) in enumerate(seen) if i == 0 or a != seen[i - 1][0]]
        check("live: 8, 4, 0, then 8 after 20 s calm", allowed == [8, 4, 0, 8], str(seen))
        check("live: on the live CPUs", all(m == gv.MODE_LIVE for _, m in seen) and set_to[0] == list(range(16, 32)))
        check("time at 4 and stopped counted", g.floor_s == 2.0 and g.stop_s == 22.0, f"{g.floor_s} {g.stop_s}")
        tasks[0] = []
        g.step(36.0)
        check("the task ends: 8 workers one a core", (g.state[0], g.state[1]) == (8, gv.MODE_CORES)
              and set_to[-1] == list(range(2, 31, 2)), str(list(g.state)))
    finally:
        cpu_budget._cores, cpu_budget.set_affinity = old, old_aff


def test_governor_others():
    print("== Governor: a task that starts mid-batch stops a batch started after another, until that one ends ==")
    old, old_aff = with_cores([[2 * k, 2 * k + 1] for k in range(16)]), cpu_budget.set_affinity
    cpu_budget.set_affinity = lambda cpus: True                       # never this test's own process
    tasks, others, asked = [[]], [1], []
    calm = {"ms": 40, "n": 11, "max_ms": 60}
    try:
        g = gv.Governor(8, lambda: tasks[0], lambda: calm, lambda: asked.append(1) or others[0])
        g.step(0.0)
        check("no live task: all 8 run beside the other batch, which isn't counted", g.state[0] == 8 and not asked)
        tasks[0] = LIVE
        g.step(10.0)
        check("a task starts with an earlier batch running: none run", g.state[0] == 0, str(list(g.state)))
        others[0] = 0
        g.step(12.0)
        check("counted only with the task list (every TASKS_POLL_S): still none 2 s on", g.state[0] == 0)
        g.step(20.0)
        check("the earlier batch ended: the live share runs", g.state[0] == 8, str(list(g.state)))
        g2 = gv.Governor(8, lambda: LIVE, lambda: calm, lambda: (_ for _ in ()).throw(OSError("no powershell")))
        g2.step(0.0)
        check("the count failing: the batch runs as before", g2.state[0] == 8, str(list(g2.state)))
    finally:
        cpu_budget._cores, cpu_budget.set_affinity = old, old_aff


def test_count():
    print("== count_batches: the batches started before this one, each once; never its own; a mention isn't one ==")
    rows = [
        {"ProcessId": 10, "ParentProcessId": 1, "Created": 100, "CommandLine": f"{PY} harness/sim/run.py --runs 96"},
        {"ProcessId": 11, "ParentProcessId": 10, "Created": 101,
         "CommandLine": f'{PY} -c "from multiprocessing.spawn import spawn_main; spawn_main()" --multiprocessing-fork'},
        # a venv launcher and its interpreter: one batch
        {"ProcessId": 20, "ParentProcessId": 1, "Created": 200,
         "CommandLine": rf'{VENV} "C:\Users\Chris Kite\uo-harness-x\harness\sim\run.py" --runs 16'},
        {"ProcessId": 21, "ParentProcessId": 20, "Created": 201,
         "CommandLine": rf'{VENV} "C:\Users\Chris Kite\uo-harness-x\harness\sim\run.py" --runs 16'},
        {"ProcessId": 30, "ParentProcessId": 1, "Created": 300, "CommandLine": f"{PY} -u -m sim.run --runs 8"},
        {"ProcessId": 40, "ParentProcessId": 1, "Created": 50, "CommandLine": f'{PY} -c "print(\'sim/run.py\')"'},
        {"ProcessId": 41, "ParentProcessId": 1, "Created": 50, "CommandLine": f"{PY} harness/sim/run_hg.py --runs 8"},
        {"ProcessId": 42, "ParentProcessId": 1, "Created": 50, "CommandLine": None},
    ]
    check("the latest (pid 30): the two before it, the venv pair once; pool workers, a -c mention, run_hg not",
          run.count_batches(rows, 30) == 2, str(run.count_batches(rows, 30)))
    check("the venv's interpreter (pid 21) is the batch its launcher is: one before it",
          run.count_batches(rows, 21) == 1, str(run.count_batches(rows, 21)))
    check("the first (pid 10): none before it, so it goes while the others wait",
          run.count_batches(rows, 10) == 0, str(run.count_batches(rows, 10)))
    same = [{**r, "Created": 500} for r in rows if r["ProcessId"] in (10, 30)]
    check("two started in the same tick: the lower pid goes, the other waits for it",
          run.count_batches(same, 10) == 0 and run.count_batches(same, 30) == 1)


def main():
    for t in (test_gate, test_count, test_shed, test_allowed_cpus, test_governor, test_governor_others):
        t()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
