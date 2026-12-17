"""Tests of the simulator's batch guard (harness/sim/run.py batch_gate, count_batches; AGENTS.md: one batch at a time
while a live task plays, at most LIVE_JOBS workers).

Run: python harness/test_batch_guard.py
"""
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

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
    wait, jobs, why = run.batch_gate(LIVE, 0, 13, False)
    check(f"a live task, alone: goes with --jobs 13 capped at {run.LIVE_JOBS}", not wait and jobs == run.LIVE_JOBS
          and "capped" in why, f"{wait} {jobs} {why}")
    check("a live task, alone, --jobs 2: goes with 2", run.batch_gate(LIVE, 0, 2, False) == (False, 2, ""))
    wait, jobs, why = run.batch_gate(LIVE, 0, 13, True)
    check("--force-parallel with a live task: waits for it to end, alone or not", wait and "--force-parallel" in why
          and run.batch_gate(LIVE, 3, 13, True)[0], why)
    check("--force-parallel, nothing live: goes beside the others with its --jobs",
          run.batch_gate([], 3, 13, True) == (False, 13, ""))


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
    for t in (test_gate, test_count):
        t()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
