"""The simulator's result cache: a batch (sim/run.py) whose code, data, arguments and prior rows were simulated before
gives the stored summaries instead of simulating them again.

A run reads the harness's code and data (harness/**: the runner, the simulator, harness/data's kb and scenario files),
the packet table, the install's map files, and with --prior the live store's hunt rows (run.read_prior). The key hashes
all of them with the arguments that change a run (run.main leaves out the ones that only pick how it runs or prints),
so an edit anywhere in harness/ is a miss. The files live in the main checkout's logs/sim_cache, shared by every
worktree, KEEP_DAYS days.
"""
import datetime
import gzip
import hashlib
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.dirname(os.path.dirname(HERE))    # this checkout's root
KEEP_DAYS = 7
_SKIP_SUFFIXES = (".db", ".db-wal", ".db-shm", ".pyc", ".log")


def main_root() -> str:
    """The main checkout's root: from a worktree (whose .git is a file naming <main>/.git/worktrees/<name>), the main
    checkout's; else this checkout's."""
    git = os.path.join(ROOT, ".git")
    if os.path.isfile(git):
        with open(git, encoding="utf-8") as f:
            gitdir = f.read().split("gitdir:", 1)[1].strip()
        return os.path.dirname(os.path.dirname(os.path.dirname(os.path.normpath(os.path.join(ROOT, gitdir)))))
    return ROOT


DIR = os.path.join(main_root(), "logs", "sim_cache")


def _file_hash(path: str) -> bytes:
    with open(path, "rb") as f:
        return hashlib.sha256(f.read()).digest()


def tree_hash(root: str | None = None) -> str:
    """sha256 over every file under <root>/harness and <root>/outlands_packet_table.json (path and content), without
    tests, stores, logs and bytecode."""
    root = root or ROOT
    files = []
    for d, dirs, names in os.walk(os.path.join(root, "harness")):
        dirs[:] = [x for x in dirs if x != "__pycache__"]
        for n in names:
            if n.endswith(_SKIP_SUFFIXES) or (n.startswith("test_") and n.endswith(".py")):
                continue
            p = os.path.join(d, n)
            files.append((os.path.relpath(p, root).replace(os.sep, "/"), p))
    table = os.path.join(root, "outlands_packet_table.json")
    if os.path.isfile(table):
        files.append(("outlands_packet_table.json", table))
    h = hashlib.sha256()
    for rel, p in sorted(files):
        h.update(rel.encode() + b"\0" + _file_hash(p))
    return h.hexdigest()


def install_stamp() -> list:
    """[name, size, mtime_ns] of the install's map files (uomap reads them), sorted; [] without the install."""
    import uomap
    try:
        names = sorted(os.listdir(uomap.INSTALL))
    except OSError:
        return []
    out = []
    for n in names:
        if n.lower().endswith((".uoo", ".mul")):
            st = os.stat(os.path.join(uomap.INSTALL, n))
            out.append([n, st.st_size, st.st_mtime_ns])
    return out


def key(args: dict, extra: list[str], prior_rows) -> str:
    prior = None if prior_rows is None else hashlib.sha256(json.dumps(prior_rows, default=str).encode()).hexdigest()
    blob = {"v": 1, "py": [*sys.version_info[:3], sys.implementation.name], "code": tree_hash(),
            "install": install_stamp(), "prior": prior, "args": args, "extra": list(extra)}
    return hashlib.sha256(json.dumps(blob, sort_keys=True).encode()).hexdigest()


def _path(k: str) -> str:
    return os.path.join(DIR, f"{k}.json.gz")


def load(k: str) -> dict | None:
    """The stored batch {key, created, argv, results}; None when there is none or it doesn't read."""
    try:
        with gzip.open(_path(k), "rt", encoding="utf-8") as f:
            d = json.load(f)
    except (OSError, EOFError, ValueError):
        return None
    return d if isinstance(d, dict) and isinstance(d.get("results"), list) else None


def store(k: str, argv: list[str], results: list[dict]):
    """Write the batch's results (a temp file renamed onto the key's, so a reader never sees half of one), then drop
    the files older than KEEP_DAYS."""
    os.makedirs(DIR, exist_ok=True)
    doc = {"key": k, "created": datetime.datetime.now().isoformat(timespec="seconds"), "argv": list(argv),
           "results": results}
    fd, tmp = tempfile.mkstemp(dir=DIR, suffix=".tmp")
    try:
        with os.fdopen(fd, "wb") as raw, gzip.GzipFile(fileobj=raw, mode="wb") as f:
            f.write(json.dumps(doc).encode())
        os.replace(tmp, _path(k))
    except BaseException:
        os.unlink(tmp)
        raise
    cut = time.time() - KEEP_DAYS * 86400
    for n in os.listdir(DIR):
        p = os.path.join(DIR, n)
        try:
            if os.path.getmtime(p) < cut:
                os.unlink(p)
        except OSError:
            pass
