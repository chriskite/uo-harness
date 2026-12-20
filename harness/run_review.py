"""The run review (docs/HUNT_LOOP.md "The run review"): after a hunt run, a headless omp agent reads what the run
looked like (the damage review and the play review of its captures, the user's own play beside it) against the
playbook (docs/PLAYBOOK.md) and writes what a good player would have done differently. Its review goes to the Seer
chat and to logs/reviews/<task_id>/, where the shift's session and the nightly review pick its findings up to fix.

    python harness/run_review.py --task hunt-20261215-113523-b1c8 [--max-time 20m] [--dry-run] [--no-post] [--db DB]
    python harness/run_review.py --enable | --disable | --status

Started by task_wrap at the end of every hunt task once enabled (meta `run_review` = "on" in the store; `--enable`
from the main checkout). In order: the pack (harness/damage_review.py and harness/play_review.py over the task's
window, into logs/reviews/<task_id>/); a run with under MIN_S seconds in a dungeon is not reviewed; `omp -p` in the
checkout following the skill run-review (.omp/skills/run-review/SKILL.md), read-only; the review as a `system` chat
row. The agent edits no code: the orchestrator compares `git status` before and after and says so if it did.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import shutil
import subprocess
import sys
import time
import traceback
import uuid

HERE = os.path.dirname(os.path.abspath(__file__))
MAIN = os.path.dirname(HERE)
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import nightly_review as nr  # noqa: E402
import task_wrap  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402

REVIEW_DIR = os.path.join(MAIN, "logs", "reviews")
META_ON = "run_review"       # the store's switch: "on" and task_wrap starts a review at every hunt task's end
MIN_S = 120                  # seconds alive in a dungeon below which a run is not reviewed (a walk in that failed)
COMPARE_DAYS = 7             # the user's manual play of this many days back is the pack's second column
OMP_GRACE_S = 300
TASKS = ("hunt",)            # the task kinds reviewed
PROMPT = ("Run review for the hunt run {task}. Read the skill run-review (skill://run-review, file "
          ".omp/skills/run-review/SKILL.md) and follow it exactly. Inputs are in the UO_REVIEW_* and UO_MAIN* "
          "environment variables; the pack is in {out}, the review goes to {report}, the deadline is {deadline}.")


def log(msg: str) -> None:
    line = f"{datetime.datetime.now().strftime(nr.LOCAL_FMT)} {msg}"
    print(line, flush=True)
    os.makedirs(REVIEW_DIR, exist_ok=True)
    with open(os.path.join(REVIEW_DIR, "reviews.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def wanted(task: str, switch: str | None) -> bool:
    """Whether task_wrap starts a review for a task of kind `task` with the store's switch at `switch`."""
    return task in TASKS and switch == "on"


def start(spec: dict, switch: str | None) -> list[str] | None:
    """Start the review of the ended task `spec` (task_wrap's) as its own windowless process and return its command;
    None when none is wanted. Never raises: the task's end doesn't depend on it."""
    if not wanted(spec.get("task"), switch):
        return None
    cmd = [nr.python_exe(), os.path.join(HERE, "run_review.py"), "--task", spec["task_id"], "--db", spec["db"]]
    try:
        subprocess.Popen(cmd, cwd=MAIN, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=nr.NO_WINDOW | getattr(subprocess, "DETACHED_PROCESS", 0)
                         | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0))
    except OSError:
        return None
    return cmd


def build_pack(task_id: str, out: str, logs: str) -> dict:
    """The pack in `out`: damage.md / damage.json and play.md / play.json. Returns {seconds, damage, telegraphed,
    errors}: the damage review's totals and what failed."""
    info = {"seconds": 0, "damage": 0, "telegraphed": 0, "errors": []}
    tools = (("damage", "damage_review.py", ["--detail", "6"]),
             ("play", "play_review.py", ["--compare-days", str(COMPARE_DAYS)]))
    for name, script, extra in tools:
        path = os.path.join(HERE, script)
        if not os.path.exists(path):
            info["errors"].append(f"{script} missing")
            continue
        r = nr.run([nr.python_exe(), path, "--task", task_id, "--logs", logs,
                    "--json", os.path.join(out, f"{name}.json"), *extra], cwd=MAIN, timeout=900)
        with open(os.path.join(out, f"{name}.md"), "w", encoding="utf-8") as f:
            f.write(r.stdout or "")
        if r.returncode != 0:
            info["errors"].append(f"{script} exit {r.returncode}: {nr.last_line(r.stderr)}")
    try:
        with open(os.path.join(out, "damage.json"), encoding="utf-8") as f:
            d = json.load(f)
        info.update(seconds=d.get("seconds", 0), damage=d.get("damage", 0), telegraphed=d.get("telegraphed", 0))
    except (OSError, ValueError):
        pass
    return info


def changed(before: str, after: str) -> list[str]:
    """The paths whose `git status --porcelain` line appeared or changed between the two outputs (the reviewer is
    read-only: any such line is its doing or someone else's at the same time)."""
    old = set(before.splitlines())
    return sorted(ln[3:].strip() for ln in after.splitlines() if ln not in old and not ln[3:].startswith("logs/"))


def report_text(path: str, task_id: str, rc: int | None, max_time: str, log_path: str) -> str:
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read().strip()
    if text:
        return text
    why = f"timed out after {max_time}" if rc is None else f"omp exit {rc}"
    tail = ""
    try:
        with open(log_path, encoding="utf-8", errors="replace") as f:
            tail = "\n".join(f.read().splitlines()[-12:])
    except OSError:
        pass
    return f"Run review of {task_id} did not finish ({why}).\n{tail}".strip()


def post(db: str, text: str, data: dict) -> None:
    mem = Memory(db)
    try:
        mem.chat_post("system", text, data=data, char_serial=None)
    finally:
        mem.close()
    log(f"posted: {text.splitlines()[0]}")


def switch(db: str, value: str | None = None, write: bool = False):
    mem = Memory(db)
    try:
        if write:
            task_wrap.meta_set(mem, META_ON, value)
            return value
        return task_wrap.meta_get(mem, META_ON)
    finally:
        mem.close()


def review(a) -> int:
    import dungeon_day
    logs = os.path.join(MAIN, "logs")
    if dungeon_day.task_start(a.task) is None or not os.path.exists(os.path.join(logs, "tasks", a.task + ".log")):
        print(f"no such task log: {a.task}")
        return 2
    out = os.path.join(REVIEW_DIR, a.task)
    if os.path.exists(os.path.join(out, "review.md")) and not a.dry_run:
        print(f"already reviewed: {out}")
        return 0
    os.makedirs(out, exist_ok=True)
    info = build_pack(a.task, out, logs)
    log(f"{a.task}: pack in {out}: {info}")
    if info["seconds"] < MIN_S:
        with open(os.path.join(out, "skipped.txt"), "w", encoding="utf-8") as f:
            f.write(f"{info['seconds']} s in a dungeon, under {MIN_S}: not reviewed\n")
        return 0
    if a.dry_run:
        print(f"pack: {out} ({info['seconds']} s, {info['damage']} on Logan, {info['telegraphed']} telegraphed)")
        return 0
    omp = os.environ.get("UO_OMP") or shutil.which("omp")
    if not omp:
        post(a.db, f"Run review of {a.task} failed: omp not found on PATH (set UO_OMP).", {})
        return 1
    sid = str(uuid.uuid4())
    report, findings = os.path.join(out, "review.md"), os.path.join(out, "findings.json")
    deadline = nr.local(time.time() + nr.parse_duration(a.max_time))
    env = {**os.environ, "UO_MAIN": MAIN, "UO_MAIN_DB": a.db, "UO_REVIEW_TASK": a.task, "UO_REVIEW_DIR": out,
           "UO_REVIEW_REPORT": report, "UO_REVIEW_FINDINGS": findings, "UO_REVIEW_DEADLINE": deadline}
    cmd = [omp, "-p", "--cwd", MAIN, "--session-dir", os.path.join(REVIEW_DIR, "sessions"), "--session-id", sid,
           "--thinking", "high", "--max-time", a.max_time, "--auto-approve", "--mode", "text",
           PROMPT.format(task=a.task, out=out, report=report, deadline=deadline)]
    before = nr.git("status", "--porcelain").stdout
    log(f"{a.task}: omp session {sid}, deadline {deadline}")
    omp_log = os.path.join(out, "omp.log")
    with open(omp_log, "w", encoding="utf-8") as f:
        p = subprocess.Popen(cmd, cwd=MAIN, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                             creationflags=nr.NO_WINDOW)
        try:
            rc = p.wait(timeout=nr.parse_duration(a.max_time) + OMP_GRACE_S)
        except subprocess.TimeoutExpired:
            nr.run(["taskkill", "/T", "/F", "/PID", str(p.pid)])
            p.wait()
            rc = None
    touched = changed(before, nr.git("status", "--porcelain").stdout)
    text = report_text(report, a.task, rc, a.max_time, omp_log)
    text += f"\n\nPack and review: {out}"
    if touched:
        text += f"\nFiles changed in the checkout during the review (it is read-only; check them): {', '.join(touched)}"
    text += f"\nTranscript: omp --session-dir \"{os.path.join(REVIEW_DIR, 'sessions')}\" --resume {sid}"
    if not a.no_post:
        post(a.db, text, {"run_review": {"task_id": a.task, "dir": out, "session_id": sid, "exit": rc,
                                         "seconds": info["seconds"], "damage": info["damage"],
                                         "telegraphed": info["telegraphed"], "changed": touched}})
    else:
        print(text)
    return 0 if rc == 0 else 1


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--task", help="the hunt task to review")
    ap.add_argument("--max-time", default="20m", help="the agent's time limit (omp --max-time)")
    ap.add_argument("--dry-run", action="store_true", help="build the pack only; no agent, no post")
    ap.add_argument("--no-post", action="store_true", help="print the review instead of posting it to the chat")
    ap.add_argument("--db", default=DEFAULT_DB)
    ap.add_argument("--enable", action="store_true", help="review every hunt task from now on")
    ap.add_argument("--disable", action="store_true")
    ap.add_argument("--status", action="store_true")
    a = ap.parse_args(argv)
    if a.enable or a.disable:
        switch(a.db, "on" if a.enable else None, write=True)
    if a.enable or a.disable or a.status:
        print(f"run review: {'on' if switch(a.db) == 'on' else 'off'} ({a.db})")
        return 0
    if not a.task:
        ap.error("give --task, or --enable / --disable / --status")
    nr.parse_duration(a.max_time)
    import cpu_budget
    # the pack's tools and the omp agent (and every process it starts) inherit the mask and the priority: off the
    # game's chiplet, below its priority, while the shift's next run plays (harness/cpu_budget.py)
    cpu_budget.confine(idle=False)
    try:
        return review(a)
    except Exception as e:      # started windowless by task_wrap: nothing else would see it
        log(traceback.format_exc())
        try:
            post(a.db, f"Run review of {a.task} failed: {type(e).__name__}: {e}", {})
        except Exception:
            log(traceback.format_exc())
        return 1


if __name__ == "__main__":
    sys.exit(main())
