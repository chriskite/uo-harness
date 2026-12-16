"""The run review's plumbing (harness/run_review.py, task_wrap.start_review): which task ends start a review, that the
task's end never depends on it, and what the orchestrator posts. The agent itself is not run here."""
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import run_review as rr  # noqa: E402
import task_wrap as tw  # noqa: E402
from memory import Memory  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {'' if cond else extra}")
    if not cond:
        FAILURES.append(name)


class FakePopen:
    calls = []
    fail = False

    def __init__(self, cmd, **kw):
        if FakePopen.fail:
            raise OSError("no interpreter")
        FakePopen.calls.append((cmd, kw))


def test_hook():
    print("== task_wrap starts a review at a hunt task's end only with the store's switch on; never raises ==")
    db = os.path.join(tempfile.mkdtemp(prefix="run_review_"), "harness.db")
    mem = Memory(db)
    spec = {"task_id": "hunt-20261215-113523-b1c8", "task": "hunt", "db": db, "log": "x.log"}
    real, rr.subprocess.Popen = rr.subprocess.Popen, FakePopen
    try:
        FakePopen.calls = []
        check("the switch unset: nothing started", tw.start_review(mem, spec) is None and not FakePopen.calls)
        tw.meta_set(mem, rr.META_ON, "on")
        cmd = tw.start_review(mem, spec)
        check("the switch on, a hunt task: one review of that task against that store",
              cmd is not None and len(FakePopen.calls) == 1 and cmd[-4:] == ["--task", spec["task_id"], "--db", db]
              and cmd[1].endswith("run_review.py"), str(cmd))
        check("...with no stdin and no window of its own",
              FakePopen.calls[0][1].get("stdin") == rr.subprocess.DEVNULL and "creationflags" in FakePopen.calls[0][1])
        FakePopen.calls = []
        check("a lumber or mining task: none",
              tw.start_review(mem, {**spec, "task": "lumber"}) is None
              and tw.start_review(mem, {**spec, "task": "mining"}) is None and not FakePopen.calls)
        FakePopen.fail = True
        check("the process can't be started: None, no exception", tw.start_review(mem, spec) is None)
        FakePopen.fail = False
        tw.meta_set(mem, rr.META_ON, None)
        check("switched off again: nothing started", tw.start_review(mem, spec) is None and not FakePopen.calls)
    finally:
        rr.subprocess.Popen = real
        mem.close()


def test_switch():
    print("== --enable / --disable write the store's switch ==")
    db = os.path.join(tempfile.mkdtemp(prefix="run_review_"), "harness.db")
    Memory(db).close()
    check("off at first", rr.switch(db) is None)
    rr.main(["--enable", "--db", db])
    check("--enable: on", rr.switch(db) == "on" and rr.wanted("hunt", rr.switch(db)))
    rr.main(["--disable", "--db", db])
    check("--disable: off", rr.switch(db) is None and not rr.wanted("hunt", rr.switch(db)))


def test_report():
    print("== what is posted: the agent's review whole; without one, why and the log's tail; files the read-only "
          "reviewer changed ==")
    d = tempfile.mkdtemp(prefix="run_review_")
    report, omp_log = os.path.join(d, "review.md"), os.path.join(d, "omp.log")
    with open(omp_log, "w", encoding="utf-8") as f:
        f.write("line 1\nthe last line\n")
    text = rr.report_text(report, "hunt-x", None, "20m", omp_log)
    check("no review written and the agent killed: 'did not finish (timed out after 20m)' and the log's tail",
          text.startswith("Run review of hunt-x did not finish (timed out after 20m).") and "the last line" in text, text)
    check("...an exit code instead when it ended by itself", "omp exit 3" in rr.report_text(report, "hunt-x", 3, "20m",
                                                                                           omp_log))
    with open(report, "w", encoding="utf-8") as f:
        f.write("Run review hunt-x\n" + "x" * 5000)
    text = rr.report_text(report, "hunt-x", 0, "20m", omp_log)
    check("a long review comes through whole (no length limit; the Telegram bridge splits it)",
          text == "Run review hunt-x\n" + "x" * 5000, str(len(text)))
    before = " M docs/NOTES.md\n?? scratch.txt\n"
    after = " M docs/NOTES.md\n?? scratch.txt\n M harness/tamer.py\n?? logs/reviews/hunt-x/review.md\nMM docs/PLAN.md\n"
    check("files new or newly changed in git status since the review began, logs/ apart",
          rr.changed(before, after) == ["docs/PLAN.md", "harness/tamer.py"], str(rr.changed(before, after)))
    check("nothing changed: none", rr.changed(before, before) == [])


def main():
    test_hook()
    test_switch()
    test_report()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
