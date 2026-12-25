"""The nightly sim review (docs/NOTES.md "Nightly sim review"): the day's dungeon time reviewed by a headless omp agent
that refreshes the monster data, closes the simulator's gaps against live and fixes runner bugs the day showed; its
report goes to the Seer chat and its commits into main once the test suite passes.

    python harness/nightly_review.py [--since ISO] [--until ISO] [--dry-run] [--no-merge] [--max-time 3h]

Run at 04:00 by the scheduled task "uo-harness nightly review" (register_nightly_task.ps1), from the main checkout.
In order: the digest of the window's dungeon stretches (harness/dungeon_day.py); `omp -p` in a fresh worktree on
branch nightly/YYYYMMDD following the skill nightly-sim-review (.omp/skills/nightly-sim-review/SKILL.md); the test
gate on the branch (a check failing on the branch's base too doesn't block); the report as a `system` chat row (the viz
Seer chat; Telegram silently); the merge into main and the push once no task runs. The window runs from the last
review's end (meta `nightly_review_until`, at most 7 days back) to now. The worktree's `logs` is a junction to the
main checkout's live captures; teardown removes the junction before the worktree and refuses a `logs` that isn't one.
docs/NIGHTLY_TODO.md carries the day's questions to the agent (the skill's "Day TODOs"); the posts name the open ones.
The merge asks for a finished review (a report) and a passed test gate, nothing else (merge_block).
The Mechanics check: before the agent, the damage review over each runner stretch names the mechanics Logan stood in
(out/mechanics/required.json); after it, each of them and each off parity share (the agent's parity.py --shares files)
needs one verdict line in the report's "Mechanics:" section, an unsolved one naming its open TODO; one without is listed
in the post and keeps the window for the next night. It doesn't hold the merge back.
`--check-mechanics OUT` runs that check alone (the agent's, before it ends).
After the agent, every SQLite database left in the night's directory (a copy of the store the agent read from: 10.9 GB
on 2026-12-18) is deleted with its -wal/-shm/-journal; the post says how much went.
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
SQLITE_MAGIC = b"SQLite format 3\x00"
DB_SIDECARS = ("-wal", "-shm", "-journal")
FAILED_LINE = re.compile(r"^FAILED (\S+) \(rc (\w+)\)")
CHECK_FAILED = re.compile(r"^\s*\[?FAIL\]?:?\s+(?P<what>\S.*)")    # a check's line in a test file's output
SECTION = re.compile(r"^== .*")                                    # a test's heading there
RAISED = re.compile(r"^(?P<exc>[A-Za-z_][\w.]*(?:Error|Exception|Abort|Failed|Interrupt|Exit))\b")
SAME_CHECK = 40               # two failing checks alike this far are one: a check's numbers follow its name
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


def failing_checks(text: str, rc: str = "1") -> list[tuple[str, str]]:
    """[(section, check)] of a failing test file's output: each failed check's line under its "== ... ==" heading, and
    an uncaught exception as "crashed: <type>" there (the checks after it never ran). A file failing with neither line:
    ("", "rc <rc>")."""
    out, section, trace = [], "", False
    for ln in text.splitlines():
        if SECTION.match(ln):
            section, trace = ln.strip(), False
        elif m := CHECK_FAILED.match(ln):
            out.append((section, m["what"].strip()))
            trace = False
        elif ln.startswith("Traceback (most recent call last)"):
            trace = True
        elif trace and (m := RAISED.match(ln)):
            out.append((section, f"crashed: {m['exc']}"))
            trace = False
    return list(dict.fromkeys(out)) if out and rc != "TIMEOUT" else [*out, ("", f"rc {rc}")]


def same_check(a: tuple[str, str], b: tuple[str, str]) -> bool:
    """Two failures of one check, whatever their numbers: alike for SAME_CHECK characters, or, a shorter one under the
    same heading, for its first word and more (its name; what follows it differs from run to run)."""
    x, y = (re.sub(r"\d+", "#", c[1]) for c in (a, b))
    if x.startswith("crashed: ") or y.startswith("crashed: "):
        return a[0] == b[0] and x == y
    n = len(os.path.commonprefix([x, y]))
    return n >= SAME_CHECK or (a[0] == b[0] and (x == y or n >= max(8, len(x.split(" ", 1)[0]) + 1)))


def gate_result(branch: dict, again: dict, base: dict) -> dict:
    """The gate from {test file: its failing checks (failing_checks)} on the branch, on a rerun of those files there and on
    the branch's base: a check failing in both branch runs and not on the base blocks, whatever else fails in its file on
    the base (before 2026-12-25 a file failing there was let through whole: ten files, test_sim.py among them). One
    passing its rerun is flaky, one failing on the base too pre-existing."""
    def among(check, checks) -> bool:
        return any(same_check(check, c) for c in checks)
    new, old, flaky = {}, {}, {}
    for f, checks in branch.items():
        for c in checks:
            to = flaky if not among(c, again.get(f, ())) else old if among(c, base.get(f, ())) else new
            to.setdefault(f, []).append(": ".join(x for x in c if x))
    return {"passed": not new, "new_failures": new, "preexisting": old, "flaky": flaky}


def parse_tests(text: str) -> tuple[int, dict]:
    """(files run, {the files that failed: their exit code}) from run_tests.py's output."""
    files, failed = 0, {}
    for ln in text.splitlines():
        if m := PASSED_LINE.match(ln.strip()):
            files = int(m.group(2))
        elif m := FAILED_LINE.match(ln.strip()):
            failed[m.group(1)] = m.group(2)
    return files, failed


def run_tests(cwd: str, patterns: list[str], log_path: str) -> tuple[int, dict]:
    """(files run, {failing file: its failing checks}). The files' outputs are read at once: every checkout's go to the
    same logs/tests (the worktrees' `logs` is a junction)."""
    r = run([python_exe(), "harness/run_tests.py", "-j", str(GATE_JOBS), *patterns], cwd=cwd, timeout=3 * 3600)
    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"== {cwd}: run_tests.py {' '.join(patterns)} (rc {r.returncode})\n{r.stdout}{r.stderr}\n")
    files, failed = parse_tests(r.stdout)
    if not files:
        raise RuntimeError(f"run_tests.py in {cwd} gave no result: {last_line(r.stderr) or last_line(r.stdout)}")
    out = {}
    for rel, rc in failed.items():
        with open(os.path.join(cwd, "logs", "tests", os.path.basename(rel) + ".txt"), encoding="utf-8",
                  errors="replace") as f:
            out[rel] = failing_checks(f.read(), rc)
    return files, out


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


def is_sqlite(path: str) -> bool:
    try:
        with open(path, "rb") as f:
            return f.read(len(SQLITE_MAGIC)) == SQLITE_MAGIC
    except OSError:
        return False


def remove_db_copies(roots: list[str]) -> tuple[int, int, list[str]]:
    """Delete every SQLite database under `roots` (the night's scratch: copies of the store the agent made, never an
    output the report cites) with its -wal/-shm/-journal: (files removed, bytes freed, the paths that would not go).
    Never descends into a junction or symlink (an agent's scratch worktree has `logs` linked to the live captures)."""
    removed, freed, left = 0, 0, []
    for root in dict.fromkeys(os.path.normpath(r) for r in roots):
        if not os.path.isdir(root) or os.path.islink(root) or os.path.isjunction(root):
            continue
        for d, dirs, files in os.walk(root):
            dirs[:] = [x for x in dirs if not (os.path.islink(p := os.path.join(d, x)) or os.path.isjunction(p))]
            for name in files:
                db = os.path.join(d, name)
                if os.path.islink(db) or not is_sqlite(db):
                    continue
                for path in (db, *(db + s for s in DB_SIDECARS)):
                    if not os.path.isfile(path):
                        continue
                    size = os.path.getsize(path)
                    try:
                        os.remove(path)
                    except OSError as e:
                        left.append(f"{path} ({e.strerror})")
                        continue
                    removed, freed = removed + 1, freed + size
    return removed, freed, left


def remove_db_copies_logged(roots: list[str]) -> str:
    """remove_db_copies, logged: the line for the post ('' when there was nothing)."""
    removed, freed, left = remove_db_copies(roots)
    line = f"Scratch: removed {removed} store copy files ({freed / 1e9:.1f} GB)" if removed else ""
    if left:
        line = (line + "; " if line else "Scratch: ") + f"would not delete {', '.join(left)}"
    if line:
        log(line)
    return line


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


def open_todos(ref: str = "main", cwd: str = MAIN) -> list[str]:
    """The open TODO ids as of git `ref` (the nightly branch after the agent, else main) in the checkout `cwd`."""
    r = git("show", f"{ref}:{TODO_FILE}", cwd=cwd)
    return todo_ids(r.stdout) if r.returncode == 0 else []


def todo_line(ids: list[str]) -> str:
    return f"TODOs open: {len(ids)} ({TODO_FILE})" + (": " + ", ".join(ids) if ids else "")


# ------------------------------------------------------------------ the Mechanics check
# Every mechanic Logan stood in gets a verdict (user 2026-12-17, after the crag daemon's wave was noticed two nights and
# left: docs/NOTES.md "Nightly sim review"). Before the agent, the driver runs the damage review over each runner
# stretch itself (mechanics_reviews): each (level, signature) flagged MECH_FLAGS at MECH_PER_H or more an hour is
# required; so is each source of the damage on Logan whose simulated share parity puts off live's by SHARE_RATIO
# (share_rows, from the agent's `parity.py --shares` files). The report's "Mechanics:" section answers each with one line
# `- <key> => <verdict>` (VERDICTS); a key without exactly one good line is named in the post and keeps the window. It
# blocked the merge too till 2026-12-25: seven nights of tested fixes never reached main for want of a verdict on what
# was still unsolved.
MECH_FLAGS = ("telegraphed", "new", "beyond radius")
MECH_PER_H = 100              # damage on Logan an hour on that level
LAG_MAX_PER_H = 50            # a "fixed by" mechanic still this much an hour on Logan under the live lag is still a gap
SHARE_RATIO = 1.5             # simulated share / live share outside [1 / this, this]
SHARE_FLOOR = 0.05            # ...of a source with this share or more on either side
VERDICT_SEP = " => "
VERDICTS = {
    "tonight": re.compile(r"fixed tonight (?P<sha>[0-9a-f]{7,40}) (?P<test>\S+)"),
    "by": re.compile(r"fixed by (?P<sha>[0-9a-f]{7,40}): replayed (?P<n>\d+) moments?, (?P<k>\d+) now avoided; "
                     r"under lag (?P<x>\d+(?:\.\d+)?)/h"),
    "unavoidable": re.compile(r"unavoidable: (?P<why>.*\S.*)"),
    "open": re.compile(r"open (?P<todo>[^\s:]+): (?P<why>.*\S.*)"),
}
VERDICT_FORMS = ("fixed tonight <sha> <test file>", "fixed by <sha>: replayed <n> moments, <k> now avoided; under lag "
                 "<x>/h", "unavoidable: <why>", "open <todo id>: <why>")


def mechanic_rows(reviews: list[dict]) -> dict:
    """{"<scenario> <level>: <signature>": {"per_hour", "flags"}} from damage_review --json outputs (one a runner
    stretch): a signature flagged MECH_FLAGS (in any of them) with MECH_PER_H or more an hour on Logan on that level
    (its numbers there over the seconds there, all stretches together)."""
    secs, dmg, flags = {}, {}, {}
    for r in reviews:
        for place, s in (r.get("by_place") or {}).items():
            secs[place] = secs.get(place, 0) + s
        for row in r.get("rows") or ():
            flags.setdefault(row["sig"], set()).update(f for f in row["flags"] if f.startswith(MECH_FLAGS))
        for i in r.get("incidents") or ():
            if i.get("scenario") is None:
                continue                  # an unmodelled dungeon: nothing to model it in
            key = (f"{i['scenario']} {i['level']}", i["sig"] or "unknown")
            dmg[key] = dmg.get(key, 0) + i["n"]
    out = {}
    for (place, sig), d in sorted(dmg.items()):
        per_h = d * 3600.0 / secs[place] if secs.get(place) else 0.0
        if flags.get(sig) and per_h >= MECH_PER_H:
            out[f"{place}: {sig}"] = {"per_hour": round(per_h), "flags": sorted(flags[sig])}
    return out


def share_rows(shares: list[dict]) -> dict:
    """{"<scenario> <level>: share <source>": {"live", "sim"}} from parity.py --shares files: each source with
    SHARE_FLOOR or more of the damage on Logan on either side whose simulated share is off live's by more than
    SHARE_RATIO (or is on one side only)."""
    out = {}
    for s in shares:
        for src in sorted(set(s["live"]) | set(s["sim"])):
            lv, sv = s["live"].get(src, 0.0), s["sim"].get(src, 0.0)
            if max(lv, sv) >= SHARE_FLOOR and (not lv or not sv or not 1 / SHARE_RATIO <= sv / lv <= SHARE_RATIO):
                out[f"{s['scenario']} {s['level']}: share {src}"] = {"live": lv, "sim": sv}
    return out


def parse_mechanics(text: str) -> dict:
    """{key: [verdict, ...]} from the report's "Mechanics:" section: its `- <key> => <verdict>` lines, up to the next
    section (an unindented line that isn't one); a line without the separator gives its key an empty verdict."""
    out, inside = {}, False
    for ln in text.splitlines():
        if not inside:
            inside = ln.strip() == "Mechanics:"
            continue
        if ln.startswith("- "):
            key, sep, verdict = ln[2:].partition(VERDICT_SEP)
            out.setdefault(key.strip(), []).append(verdict.strip() if sep else "")
        elif ln.strip() and not ln[0].isspace():
            break
    return out


def check_verdict(verdict: str, tonight, ancestor, has_file, has_todo) -> str | None:
    """Why `verdict` doesn't answer its mechanic, None when it does. `tonight(sha)`: a commit of the branch's own;
    `ancestor(sha)`: an ancestor of the branch; `has_file(path)`: on the branch; `has_todo(id)`: an open item of the
    branch's TODO_FILE."""
    if m := VERDICTS["tonight"].fullmatch(verdict):
        if not tonight(m["sha"]):
            return f"{m['sha']} is not a commit of tonight's branch"
        return None if has_file(m["test"]) else f"no {m['test']} on the branch"
    if m := VERDICTS["by"].fullmatch(verdict):
        if not ancestor(m["sha"]):
            return f"{m['sha']} is not on the branch"
        if not 0 < int(m["n"]) or int(m["k"]) > int(m["n"]):
            return f"replayed {m['n']} moments, {m['k']} avoided"
        x = float(m["x"])
        return f"still {x:g}/h under lag (>= {LAG_MAX_PER_H}): a gap" if x >= LAG_MAX_PER_H else None
    if VERDICTS["unavoidable"].fullmatch(verdict):
        return None
    if m := VERDICTS["open"].fullmatch(verdict):
        return None if has_todo(m["todo"]) else f"no open TODO {m['todo']} in the branch's {TODO_FILE}"
    return "no verdict" if not verdict else f"not a verdict ({' | '.join(VERDICT_FORMS)})"


def mechanics_problems(required: dict, report: str, tonight, ancestor, has_file, has_todo) -> list[str]:
    """`<key>: <why>` for each required key without exactly one line answering it (check_verdict) in `report`."""
    got, out = parse_mechanics(report), []
    for key in sorted(required):
        lines = got.get(key, [])
        why = ("no line" if not lines else f"{len(lines)} lines" if len(lines) > 1
               else check_verdict(lines[0], tonight, ancestor, has_file, has_todo))
        if why:
            out.append(f"{key}: {why}")
    return out


def git_checks(branch: str, base: str, cwd: str = MAIN):
    """(tonight, ancestor, has_file, has_todo) for check_verdict on `branch` (its own commits: those not on `base`), in
    the checkout `cwd`."""
    def ancestor(sha):
        return git("merge-base", "--is-ancestor", sha, branch, cwd=cwd).returncode == 0

    def tonight(sha):
        return ancestor(sha) and git("merge-base", "--is-ancestor", sha, base, cwd=cwd).returncode != 0

    def has_file(path):
        return git("cat-file", "-e", f"{branch}:{path.replace(os.sep, '/')}", cwd=cwd).returncode == 0

    def has_todo(todo):
        return todo in open_todos(branch, cwd)
    return tonight, ancestor, has_file, has_todo


def mechanics_reviews(digest: dict, out: str) -> list[dict]:
    """damage_review --json over each runner stretch of the digest (out/mechanics/review_<n>.json), before the agent:
    the driver's own reading, which the agent's edits can't change."""
    d = os.path.join(out, "mechanics")
    os.makedirs(d, exist_ok=True)
    reviews = []
    for n, s in enumerate((s for s in digest["stretches"] if s["source"] == "runner" and s.get("scenario")), 1):
        path = os.path.join(d, f"review_{n}.json")
        cmd = [python_exe(), "harness/damage_review.py", "--window", f"{s['start_local']}/{s['end_local']}",
               "--detail", "0", "--json", path] + (["--tag", s["tag"]] if s.get("tag") else [])
        r = run(cmd, cwd=MAIN, timeout=3600)
        if r.returncode != 0 or not os.path.exists(path):
            raise RuntimeError(f"damage_review on {s['start_local']}/{s['end_local']}: {last_line(r.stderr)}")
        with open(path, encoding="utf-8") as f:
            reviews.append(json.load(f))
    return reviews


def load_shares(out: str) -> list[dict]:
    """The parity.py --shares files the agent wrote into the night's directory."""
    shares = []
    for name in sorted(os.listdir(out)):
        if name.startswith("shares_") and name.endswith(".json"):
            with open(os.path.join(out, name), encoding="utf-8") as f:
                shares.append(json.load(f))
    return shares


def required_mechanics(out: str, rows: dict | None = None) -> dict:
    """The keys the night's report must answer: the driver's damage review rows (`rows`, else out/mechanics/
    required.json, written before the agent) and the share rows of the agent's parity files."""
    if rows is None:
        with open(os.path.join(out, "mechanics", "required.json"), encoding="utf-8") as f:
            rows = json.load(f)["rows"]
    return {**rows, **share_rows(load_shares(out))}


def read_report(out: str) -> str:
    path = os.path.join(out, "report.txt")
    if not os.path.exists(path):
        return ""
    with open(path, encoding="utf-8", errors="replace") as f:
        return f.read()


def check_mechanics(out: str, branch: str = "HEAD", base: str = "main", cwd: str = MAIN) -> list[str]:
    """The check over a night's directory as the driver runs it after the agent (--check-mechanics: the agent's own
    check before it ends, in its worktree)."""
    return mechanics_problems(required_mechanics(out), read_report(out), *git_checks(branch, base, cwd))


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
           "UO_NIGHTLY_REPORT": report, "UO_NIGHTLY_DAY": day, "UO_NIGHTLY_OUT": out,
           "UO_NIGHTLY_MECHANICS": os.path.join(out, "mechanics", "required.json"),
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


def checks_text(checks: dict, most: int = 4, width: int = 110) -> str:
    """{file: [check]} for a post: each file with its first `most` checks, cut to `width`."""
    return "; ".join(f"{os.path.basename(f)}: " + " | ".join(c[:width] for c in cs[:most])
                     + (f" | {len(cs) - most} more" if len(cs) > most else "") for f, cs in sorted(checks.items()))


def gate(base: str, out: str) -> dict:
    """The test suite on the branch; its failing files rerun once, then on the base in a second worktree, there twice
    when a check would block (one that fails there now and then is no new failure)."""
    log_path = os.path.join(out, "tests.log")
    files, failed = run_tests(WT, [], log_path)
    again, on_base = {}, {}
    if failed:
        _, again = run_tests(WT, [os.path.basename(f) for f in failed], log_path)
    if again:
        teardown(BASE_WT)
        make_worktree(BASE_WT, ["--detach", BASE_WT, base])
        try:
            _, on_base = run_tests(BASE_WT, [os.path.basename(f) for f in again], log_path)
            if new := gate_result(failed, again, on_base)["new_failures"]:
                _, more = run_tests(BASE_WT, [os.path.basename(f) for f in new], log_path)
                on_base = {f: [*on_base.get(f, ()), *more.get(f, ())] for f in {*on_base, *more}}
        finally:
            teardown_logged(BASE_WT)
    return {**gate_result(failed, again, on_base), "files": files}


def merge_block(report: str, gate_passed: bool, no_merge: bool, deletes_logs: bool) -> str | None:
    """Why a night's commits don't go into main, None when they do. `report`: the agent's own (empty: it was cut off,
    its last commit perhaps half a change). What it left unsolved is no reason: that is the post's and the TODOs'."""
    if not report.strip():
        return "not merged: the review did not finish (no report)"
    if not gate_passed:
        return "not merged: tests failed"
    if no_merge:
        return "not merged: --no-merge"
    return "not merged: the branch deletes files under logs/" if deletes_logs else None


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
    ap.add_argument("--check-mechanics", metavar="OUT", default=None,
                    help="only the Mechanics check over a night's directory (its mechanics/required.json, shares_*.json "
                         "and report.txt) against this checkout's HEAD; exit 1 with the keys left")
    a = ap.parse_args(argv)
    if a.check_mechanics:
        problems = check_mechanics(a.check_mechanics, cwd=os.getcwd())
        print("\n".join(problems) if problems else "Mechanics: every required key has its verdict")
        return 1 if problems else 0
    parse_duration(a.max_time)
    import cpu_budget
    cpu_budget.confine(idle=False)      # the agent and its tools inherit it: off the game's chiplet (cpu_budget.py)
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
    mech_rows = mechanic_rows(mechanics_reviews(digest, out))
    with open(os.path.join(out, "mechanics", "required.json"), "w", encoding="utf-8") as f:
        json.dump({"rows": mech_rows, "per_hour_min": MECH_PER_H, "flags": MECH_FLAGS}, f, indent=1)
    log(f"mechanics required: {len(mech_rows)}")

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
        scratch = remove_db_copies_logged([out, os.path.join(NIGHTLY_DIR, day)])
    text = report_text(out, day, rc, a.max_time, base, branch)
    todos = todo_line(open_todos(branch))
    # the report the agent wrote, not report_text's stand-in for a missing one
    report = read_report(out)
    unanswered = mechanics_problems(required_mechanics(out, mech_rows), report, *git_checks(branch, base))

    if not commits:
        git("branch", "-D", branch)
        status = "no changes"
    else:
        deletes = git("diff", "--name-only", "--diff-filter=D", f"{base}..{branch}", "--", "logs").stdout.strip()
        status = merge_block(report, result["passed"], a.no_merge, bool(deletes))
    running = alive_tasks() if status is None else []
    if status is None and not running:
        status = merge(branch)
    if result is None:
        tests = "Tests: not run (no commits)"
    else:
        failing = len({*result["new_failures"], *result["preexisting"]})
        tests = f"Tests: {result['files'] - failing}/{result['files']} files passed"
        if result["new_failures"]:
            tests += f"\nNew failures (these block): {checks_text(result['new_failures'])}"
        if result["preexisting"]:
            tests += f"\nFailing on main too: {checks_text(result['preexisting'], 2, 70)}"
    shown = status or f"merging after {', '.join(running)} finish"
    text += (f"\n\n{tests}\nBranch {branch}: {commits} commits — {shown}\n{todos}\n"
             f"Transcript: omp --session-dir \"{os.path.join(NIGHTLY_DIR, 'sessions')}\" --resume {sid}")
    if left:
        text += f"\nTeardown: {left}; the next review can't start while it stays."
    if scratch:
        text += f"\n{scratch}"
    if unanswered:
        text += ("\nMechanics without a verdict (the window is kept for the next review):\n"
                 + "\n".join(f"- {p}" for p in unanswered))
    data = {"nightly": {"day": day, "branch": branch, "base": base, "commits": commits, "session_id": sid,
                        "gate": result, "merge": shown, "mechanics_unanswered": unanswered}}
    post(text, data)
    if status is None:
        status = merge_when_idle(branch)
        post(f"Nightly sim review {day}: {status}", {"nightly": {**data["nightly"], "merge": status}})
    log(f"merge: {status}")
    if rc == 0 and os.path.exists(os.path.join(out, "report.txt")) and not unanswered:
        meta(META_UNTIL, repr(until), write=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
