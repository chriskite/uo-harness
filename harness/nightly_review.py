"""The nightly sim review (docs/NOTES.md "Nightly sim review"): the day's dungeon time reviewed by a headless omp agent
that refreshes the monster data, closes the simulator's gaps against live and fixes runner bugs the day showed; its
report goes to the Seer chat and its commits into main once the test suite passes.

    python harness/nightly_review.py [--since ISO] [--until ISO] [--dry-run] [--no-merge] [--max-time 3h]

Run at 04:00 by the scheduled task "uo-harness nightly review" (register_nightly_task.ps1), from the main checkout.
In order: the digest of the window's dungeon stretches (harness/dungeon_day.py); `omp -p` in a fresh worktree on
branch nightly/YYYYMMDD following the skill nightly-sim-review (.omp/skills/nightly-sim-review/SKILL.md); the test
gate on the branch (a file failing on the branch's base too doesn't block); the report as a `system` chat row (the viz
Seer chat; Telegram silently); the merge into main and the push once no task runs. The window runs from the last
review's end (meta `nightly_review_until`, at most 7 days back) to now. The worktree's `logs` is a junction to the
main checkout's live captures; teardown removes the junction before the worktree and refuses a `logs` that isn't one.
docs/NIGHTLY_TODO.md carries the day's questions to the agent (the skill's "Day TODOs"); the posts name the open ones.
"""
from __future__ import annotations

import argparse
import datetime
import json
import os
import re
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

import task_wrap  # noqa: E402
from memory import DEFAULT_DB, Memory  # noqa: E402

NIGHTLY_DIR = os.path.join(MAIN, "logs", "nightly")
WT = os.path.join(os.path.dirname(MAIN), "uo-harness-nightly")
BASE_WT = WT + "-base"
META_UNTIL = "nightly_review_until"
MAX_WINDOW_S = 7 * 86400
MERGE_WAIT_S = 4 * 3600
POLL_S = 60
GATE_JOBS = 8
OMP_GRACE_S = 900
FETCH_TIMEOUT_S = 120
TODO_FILE = "docs/NIGHTLY_TODO.md"   # the day's questions for the agent (its "Open" items; the skill's "Day TODOs")
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)   # the task runs under pythonw: no console may pop up
LOCAL_FMT = "%Y-%m-%dT%H:%M:%S"
FAILED_LINE = re.compile(r"^FAILED (\S+) \(rc")
PASSED_LINE = re.compile(r"^(\d+)/(\d+) files passed")
PROMPT = ("Nightly simulator review for {day}. Read the skill nightly-sim-review (skill://nightly-sim-review, file "
          ".omp/skills/nightly-sim-review/SKILL.md) and follow it exactly. Inputs are in the UO_NIGHTLY_* and UO_MAIN* "
          "environment variables; the digest is {digest}, the report goes to {report}, the deadline is {deadline}.")


def local(t: float) -> str:
    return datetime.datetime.fromtimestamp(t).strftime(LOCAL_FMT)


def python_exe() -> str:
    """The console python next to this interpreter (pythonw under the scheduled task): children write to pipes."""
    d, b = os.path.split(sys.executable)
    if b.lower() == "pythonw.exe" and os.path.exists(os.path.join(d, "python.exe")):
        return os.path.join(d, "python.exe")
    return sys.executable


def log(msg: str) -> None:
    line = f"{datetime.datetime.now().strftime(LOCAL_FMT)} {msg}"
    print(line, flush=True)
    os.makedirs(NIGHTLY_DIR, exist_ok=True)
    with open(os.path.join(NIGHTLY_DIR, "nightly.log"), "a", encoding="utf-8") as f:
        f.write(line + "\n")


def run(cmd: list[str], cwd: str | None = None, timeout: float | None = None,
        input: str | None = None) -> subprocess.CompletedProcess:
    """A child with no console and no stdin (omp hangs on an open one): its stdout and stderr as text."""
    kw = {"input": input} if input is not None else {"stdin": subprocess.DEVNULL}
    return subprocess.run(cmd, cwd=cwd, timeout=timeout, capture_output=True, text=True, encoding="utf-8",
                          errors="replace", creationflags=NO_WINDOW, **kw)


def git(*args: str, cwd: str = MAIN, timeout: float | None = 600) -> subprocess.CompletedProcess:
    return run(["git", "-C", cwd, *args], timeout=timeout)


def last_line(text: str) -> str:
    lines = [ln for ln in (text or "").splitlines() if ln.strip()]
    return lines[-1].strip() if lines else ""


def parse_duration(s: str) -> float:
    """"3h", "90m", "600" (seconds) -> seconds, as omp's --max-time reads them."""
    m = re.fullmatch(r"\s*(\d+(?:\.\d+)?)\s*([smh]?)\s*", s or "")
    if m is None:
        raise ValueError(f"not a duration: {s!r} (e.g. 3h, 90m, 600)")
    return float(m.group(1)) * {"": 1, "s": 1, "m": 60, "h": 3600}[m.group(2)]


def window(since_meta, since_arg: str | None, until_arg: str | None, now: float) -> tuple[float, float]:
    """(since, until): `until_arg` or now; `since_arg`, else the last review's end (`since_meta`), else a day before
    until; never more than MAX_WINDOW_S before until."""
    until = datetime.datetime.fromisoformat(until_arg).timestamp() if until_arg else now
    if since_arg:
        since = datetime.datetime.fromisoformat(since_arg).timestamp()
    elif since_meta is not None:
        since = float(since_meta)
    else:
        since = until - 86400
    return max(since, until - MAX_WINDOW_S), until


def gate_result(failed_wt: list[str], failed_again: list[str], failed_base: list[str]) -> dict:
    """The gate from the test files failing on the branch, again on a rerun there, and on the branch's base: a file
    failing on the base too is pre-existing, one passing its rerun flaky; the rest block."""
    again, base = set(failed_again), set(failed_base)
    new = [f for f in failed_wt if f in again and f not in base]
    return {"passed": not new, "new_failures": new, "preexisting": [f for f in failed_wt if f in again and f in base],
            "flaky": [f for f in failed_wt if f not in again]}


def parse_tests(text: str) -> tuple[int, list[str]]:
    """(files run, the files that failed) from run_tests.py's output."""
    files, failed = 0, []
    for ln in text.splitlines():
        if m := PASSED_LINE.match(ln.strip()):
            files = int(m.group(2))
        elif m := FAILED_LINE.match(ln.strip()):
            failed.append(m.group(1))
    return files, failed


def run_tests(cwd: str, patterns: list[str], log_path: str) -> tuple[int, list[str]]:
    r = run([python_exe(), "harness/run_tests.py", "-j", str(GATE_JOBS), *patterns], cwd=cwd, timeout=3 * 3600)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"== {cwd}: run_tests.py {' '.join(patterns)} (rc {r.returncode})\n{r.stdout}{r.stderr}\n")
    return parse_tests(r.stdout)


# ------------------------------------------------------------------ worktrees
def make_worktree(path: str, add_args: list[str]) -> None:
    """`git worktree add <add_args>` at `path` with its `logs` a junction to the main checkout's: the few tracked
    files there (fixture captures) marked skip-worktree first, so the branch never records them deleted."""
    r = git("worktree", "add", *add_args)
    if r.returncode != 0:
        raise RuntimeError(f"git worktree add failed: {last_line(r.stderr)}")
    tracked = git("ls-files", "-z", "--", "logs", cwd=path).stdout
    if tracked:
        r = run(["git", "-C", path, "update-index", "--skip-worktree", "-z", "--stdin"], input=tracked)
        if r.returncode != 0:
            raise RuntimeError(f"skip-worktree on logs failed: {last_line(r.stderr)}")
    logs = os.path.join(path, "logs")
    if os.path.lexists(logs):
        if os.path.isjunction(logs) or os.path.islink(logs):
            raise RuntimeError(f"{logs} is already a link")
        shutil.rmtree(logs)          # the fresh checkout's copies of the tracked fixtures, nothing else
    r = run(["cmd", "/c", "mklink", "/J", os.path.normpath(logs), os.path.normpath(os.path.join(MAIN, "logs"))])
    if r.returncode != 0:
        raise RuntimeError(f"logs junction failed: {last_line(r.stderr) or last_line(r.stdout)}")


def teardown(path: str) -> None:
    """Remove worktree `path`: its `logs` junction first (the link only, never the captures behind it), then the
    worktree, then the directory itself when git left it empty (a process held it: 2026-12-17, orphaned simulator pool
    workers with their cwd there) or an earlier run left it behind. RuntimeError, the worktree left, when `logs` is
    not a junction or the removal fails."""
    if os.path.lexists(path):
        logs = os.path.join(path, "logs")
        if os.path.lexists(logs):
            if not os.path.isjunction(logs):
                raise RuntimeError(f"worktree left at {path}: logs is not a junction")
            os.rmdir(logs)           # a junction: removes the link, not its target
            if os.path.lexists(logs):
                raise RuntimeError(f"worktree left at {path}: its logs junction would not go")
        r = git("worktree", "remove", "--force", path)
        if os.path.isdir(path) and not os.listdir(path):
            try:
                os.rmdir(path)
            except OSError as e:
                raise RuntimeError(f"worktree left at {path}, empty: a process still holds it ({e.strerror})") from e
        if os.path.lexists(path):
            raise RuntimeError(f"worktree left at {path}: {last_line(r.stderr)}")
    git("worktree", "prune")


def teardown_logged(path: str) -> str:
    """teardown(path) once the agent's work is on its branch: the error logged and returned ('' when the worktree
    went), never raised, so a held directory costs neither the gate's result nor the report and the merge."""
    try:
        teardown(path)
    except (RuntimeError, OSError) as e:
        log(f"teardown: {e}")
        return str(e)
    return ""


# ------------------------------------------------------------------ the store
def post(text: str, data: dict | None = None) -> None:
    mem = Memory(DEFAULT_DB)
    try:
        mem.chat_post("system", text, data=data, char_serial=None)
    finally:
        mem.close()
    log(f"posted: {text.splitlines()[0]}")


def meta(key: str, value: str | None = None, write: bool = False):
    mem = Memory(DEFAULT_DB)
    try:
        if write:
            task_wrap.meta_set(mem, key, value)
            return value
        return task_wrap.meta_get(mem, key)
    finally:
        mem.close()


def alive_tasks() -> list[str]:
    mem = Memory(DEFAULT_DB)
    try:
        return [e["task_id"] for e in task_wrap.task_entries(mem) if task_wrap.entry_alive(e)]
    finally:
        mem.close()


# ------------------------------------------------------------------ steps
def take_lock():
    """The run's lock (NIGHTLY_DIR/.lock): the open file while held, None when another review holds it."""
    import msvcrt
    os.makedirs(NIGHTLY_DIR, exist_ok=True)
    f = open(os.path.join(NIGHTLY_DIR, ".lock"), "a+")
    try:
        f.seek(0)
        msvcrt.locking(f.fileno(), msvcrt.LK_NBLCK, 1)
    except OSError:
        f.close()
        return None
    return f


def todo_ids(text: str) -> list[str]:
    """The ids of the open items in docs/NIGHTLY_TODO.md's text: the `### <id>: <title>` headings under `## Open`."""
    ids, section = [], None
    for line in text.splitlines():
        if line.startswith("## "):
            section = line[3:].strip().lower()
        elif section == "open" and line.startswith("### "):
            ids.append(line[4:].split(":", 1)[0].strip())
    return ids


def open_todos(ref: str = "main") -> list[str]:
    """The open TODO ids as of git `ref` (the nightly branch after the agent, else main)."""
    r = git("show", f"{ref}:{TODO_FILE}")
    return todo_ids(r.stdout) if r.returncode == 0 else []


def todo_line(ids: list[str]) -> str:
    return f"TODOs open: {len(ids)} ({TODO_FILE})" + (": " + ", ".join(ids) if ids else "")


def out_dir(day: str) -> str:
    path, n = os.path.join(NIGHTLY_DIR, day), 2
    while os.path.exists(path):
        path, n = os.path.join(NIGHTLY_DIR, f"{day}_{n}"), n + 1
    os.makedirs(path)
    return path


def new_branch(day: str) -> str:
    branch, n = f"nightly/{day}", 2
    while git("rev-parse", "--verify", "--quiet", f"refs/heads/{branch}").returncode == 0:
        branch, n = f"nightly/{day}-{n}", n + 1
    return branch


def run_agent(omp: str, day: str, out: str, digest_path: str, since: float, until: float,
              max_time: str) -> tuple[int | None, str]:
    """omp -p in the worktree, its output to out/omp.log: (exit code or None when killed at the deadline, session id)."""
    sid = str(uuid.uuid4())
    deadline = local(time.time() + parse_duration(max_time))
    report = os.path.join(out, "report.txt")
    env = {**os.environ, "UO_MAIN": MAIN, "UO_MAIN_DB": DEFAULT_DB, "UO_NIGHTLY_DIGEST": digest_path,
           "UO_NIGHTLY_REPORT": report, "UO_NIGHTLY_DAY": day,
           "UO_NIGHTLY_SINCE_DAY": datetime.datetime.fromtimestamp(since).strftime("%Y%m%d"),
           "UO_NIGHTLY_SINCE": local(since), "UO_NIGHTLY_UNTIL": local(until), "UO_NIGHTLY_DEADLINE": deadline}
    cmd = [omp, "-p", "--cwd", WT, "--session-dir", os.path.join(NIGHTLY_DIR, "sessions"), "--session-id", sid,
           "--thinking", "high", "--max-time", max_time, "--auto-approve", "--mode", "text",
           PROMPT.format(day=day, digest=digest_path, report=report, deadline=deadline)]
    log(f"omp session {sid}, deadline {deadline}")
    with open(os.path.join(out, "omp.log"), "w", encoding="utf-8") as f:
        p = subprocess.Popen(cmd, cwd=WT, env=env, stdin=subprocess.DEVNULL, stdout=f, stderr=subprocess.STDOUT,
                             creationflags=NO_WINDOW)
        try:
            return p.wait(timeout=parse_duration(max_time) + OMP_GRACE_S), sid
        except subprocess.TimeoutExpired:
            run(["taskkill", "/T", "/F", "/PID", str(p.pid)])
            p.wait()
            return None, sid


def gate(base: str, out: str) -> dict:
    """The test suite on the branch; its failures rerun once, then on the base in a second worktree."""
    log_path = os.path.join(out, "tests.log")
    files, failed = run_tests(WT, [], log_path)
    again = []
    if failed:
        _, again = run_tests(WT, [os.path.basename(f) for f in failed], log_path)
        again = [f for f in again if f in failed]
    on_base = []
    if again:
        teardown(BASE_WT)
        make_worktree(BASE_WT, ["--detach", BASE_WT, base])
        try:
            _, on_base = run_tests(BASE_WT, [os.path.basename(f) for f in again], log_path)
        finally:
            teardown_logged(BASE_WT)
    return {**gate_result(failed, again, on_base), "files": files}


def merge(branch: str) -> str:
    """Merge `branch` into main in the main checkout and push: the outcome in a line."""
    head = git("rev-parse", "--abbrev-ref", "HEAD").stdout.strip()
    if head != "main":
        return f"not merged: main checkout busy ({head})"
    if git("status", "--porcelain", "--untracked-files=no").stdout.strip():
        return "not merged: main checkout busy (uncommitted changes)"
    old = git("rev-parse", "HEAD").stdout.strip()
    if git("merge", "--ff-only", branch).returncode != 0 and git("merge", "--no-edit", branch).returncode != 0:
        git("merge", "--abort")
        return "not merged: conflicts with main"
    new = git("rev-parse", "HEAD").stdout.strip()
    r = git("push", "origin", "main", timeout=FETCH_TIMEOUT_S)
    if r.returncode != 0:
        return f"merged locally; push failed: {last_line(r.stderr)}"
    git("branch", "-d", branch)
    return f"merged and pushed {old[:7]}..{new[:7]}"


def merge_when_idle(branch: str) -> str:
    t0 = time.time()
    while alive_tasks():
        if time.time() - t0 > MERGE_WAIT_S:
            return "not merged: tasks still running"
        time.sleep(POLL_S)
    return merge(branch)


def report_text(out: str, day: str, rc: int | None, max_time: str, base: str, branch: str) -> str:
    path = os.path.join(out, "report.txt")
    text = ""
    if os.path.exists(path):
        with open(path, encoding="utf-8", errors="replace") as f:
            text = f.read().strip()
    if text:
        return text
    why = f"timed out after {max_time}" if rc is None else f"omp exit {rc}"
    commits = git("log", "--oneline", f"{base}..{branch}").stdout.strip() or "(no commits)"
    tail = ""
    try:
        with open(os.path.join(out, "omp.log"), encoding="utf-8", errors="replace") as f:
            tail = "\n".join(f.read().splitlines()[-20:])
    except OSError:
        pass
    return f"Nightly sim review {day} did not finish ({why}).\n{commits}\n{tail}".strip()


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--since", default=None, help="local ISO time (default the last review's end)")
    ap.add_argument("--until", default=None, help="local ISO time (default now)")
    ap.add_argument("--dry-run", action="store_true", help="print the digest's totals; no agent, post or meta change")
    ap.add_argument("--no-merge", action="store_true", help="leave the branch unmerged")
    ap.add_argument("--max-time", default="3h", help="the agent's time limit (omp --max-time: 3h, 90m, 600)")
    a = ap.parse_args(argv)
    parse_duration(a.max_time)
    lock = take_lock()
    if lock is None:
        print("another nightly review is running")
        return 0
    try:
        return review(a)
    except Exception as e:      # under pythonw nothing else would see it
        log(traceback.format_exc())
        try:
            post(f"Nightly sim review failed: {type(e).__name__}: {e}")
        except Exception:
            log(traceback.format_exc())
        return 1
    finally:
        lock.close()


def review(a) -> int:
    import dungeon_day
    since, until = window(meta(META_UNTIL), a.since, a.until, time.time())
    day = datetime.datetime.fromtimestamp(until).strftime("%Y%m%d")
    log(f"window {local(since)} to {local(until)}")
    digest = dungeon_day.build_digest(os.path.join(MAIN, "logs"), DEFAULT_DB, since, until)
    if a.dry_run:
        path = os.path.join(NIGHTLY_DIR, "dry-run-digest.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(digest, f, indent=1)
        print(json.dumps(digest["totals"], indent=1))
        print(f"{len(digest['stretches'])} stretches; weeks {json.dumps(digest['weeks'])}; digest {path}")
        return 0
    if not any(s["source"] in ("runner", "manual") for s in digest["stretches"]):
        waiting = open_todos()
        post(f"Nightly sim review {day}: no dungeon time from {local(since)} to {local(until)}; nothing to review."
             + (f"\n{todo_line(waiting)}, waiting for dungeon time" if waiting else ""))
        meta(META_UNTIL, repr(until), write=True)
        return 0
    out = out_dir(day)
    digest_path = os.path.join(out, "digest.json")
    with open(digest_path, "w", encoding="utf-8") as f:
        json.dump(digest, f, indent=1)

    omp = os.environ.get("UO_OMP") or shutil.which("omp")
    if not omp:
        post(f"Nightly sim review {day} failed: omp not found on PATH (set UO_OMP).")
        return 1
    r = git("fetch", "origin", timeout=FETCH_TIMEOUT_S)
    if r.returncode != 0:
        log(f"git fetch origin failed (going on): {last_line(r.stderr)}")
    branch = new_branch(day)
    try:
        teardown(WT)
        make_worktree(WT, ["-b", branch, WT, "main"])
    except (RuntimeError, OSError, subprocess.SubprocessError) as e:
        post(f"Nightly sim review {day} failed: {e}")
        return 1
    base = git("rev-parse", "main").stdout.strip()
    try:
        rc, sid = run_agent(omp, day, out, digest_path, since, until, a.max_time)
        log(f"omp exit {rc}")
        commits = int(git("rev-list", "--count", f"{base}..{branch}").stdout.strip() or 0)
        result = gate(base, out) if commits else None
    finally:
        left = teardown_logged(WT)
    text = report_text(out, day, rc, a.max_time, base, branch)
    todos = todo_line(open_todos(branch))

    if not commits:
        git("branch", "-D", branch)
        status = "no changes"
    elif not result["passed"]:
        status = "not merged: tests failed"
    elif a.no_merge:
        status = "not merged: --no-merge"
    elif git("diff", "--name-only", "--diff-filter=D", f"{base}..{branch}", "--", "logs").stdout.strip():
        status = "not merged: the branch deletes files under logs/"
    else:
        status = None
    running = alive_tasks() if status is None else []
    if status is None and not running:
        status = merge(branch)
    if result is None:
        tests = "Tests: not run (no commits)"
    else:
        failing = len(result["new_failures"]) + len(result["preexisting"])
        tests = f"Tests: {result['files'] - failing}/{result['files']} files passed"
        if result["preexisting"]:
            tests += f"; failing on main too: {', '.join(result['preexisting'])}"
        if result["new_failures"]:
            tests += f"; new failures: {', '.join(result['new_failures'])}"
    shown = status or f"merging after {', '.join(running)} finish"
    text += (f"\n\n{tests}\nBranch {branch}: {commits} commits — {shown}\n{todos}\n"
             f"Transcript: omp --session-dir \"{os.path.join(NIGHTLY_DIR, 'sessions')}\" --resume {sid}")
    if left:
        text += f"\nTeardown: {left}; the next review can't start while it stays."
    data = {"nightly": {"day": day, "branch": branch, "base": base, "commits": commits, "session_id": sid,
                        "gate": result, "merge": shown}}
    post(text, data)
    if status is None:
        status = merge_when_idle(branch)
        post(f"Nightly sim review {day}: {status}", {"nightly": {**data["nightly"], "merge": status}})
    log(f"merge: {status}")
    if rc == 0 and os.path.exists(os.path.join(out, "report.txt")):
        meta(META_UNTIL, repr(until), write=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
