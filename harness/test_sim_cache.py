"""Tests of the simulator's result cache (harness/sim/cache.py): the key changes with the code and the inputs, never
with tests or stores; a stored batch loads back; a broken file is a miss; old files go.

Run: python harness/test_sim_cache.py
"""
import gzip
import os
import sys
import tempfile
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from sim import cache  # noqa: E402

FAILURES = []


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def put(root, rel, data):
    p = os.path.join(root, *rel.split("/"))
    os.makedirs(os.path.dirname(p), exist_ok=True)
    with open(p, "wb") as f:
        f.write(data)


def test_tree_hash():
    print("== tree_hash: code and data count; tests, stores and bytecode don't ==")
    with tempfile.TemporaryDirectory() as root:
        put(root, "harness/crawl.py", b"x = 1\n")
        put(root, "harness/data/sim/ossuary.json", b"{}")
        put(root, "harness/test_crawl.py", b"assert True\n")
        put(root, "harness/data/harness.db", b"rows")
        put(root, "harness/__pycache__/crawl.cpython-313.pyc", b"\0")
        h0 = cache.tree_hash(root)
        put(root, "harness/test_crawl.py", b"assert False\n")
        put(root, "harness/data/harness.db", b"more rows")
        put(root, "harness/data/harness.db-wal", b"wal")
        put(root, "harness/__pycache__/crawl.cpython-313.pyc", b"\1")
        put(root, "harness/sim/__pycache__/world.cpython-313.pyc", b"\1")
        check("a test, a store, its WAL and bytecode changed: the same hash", cache.tree_hash(root) == h0)
        put(root, "harness/crawl.py", b"x = 2\n")
        h1 = cache.tree_hash(root)
        check("a .py file's bytes changed: another hash", h1 != h0)
        put(root, "harness/data/sim/tidal_tomb.json", b"{}")
        check("a data file added: another hash", cache.tree_hash(root) != h1)
        h2 = cache.tree_hash(root)
        put(root, "outlands_packet_table.json", b"[]")
        check("the packet table counts", cache.tree_hash(root) != h2)


def test_key():
    print("== key: equal for equal inputs, different for any changed one ==")
    args = {"scenario": "ossuary", "level": "3", "seed": 17, "runs": 8, "careers": 4, "set": []}
    rows = ([(1, "hunt", 2.0, "{}", 5)], [], [("gold", 1, 3.0, "x", None)])
    k = cache.key(args, ["--vet-range", "5"], rows)
    check("equal inputs: the same key", k == cache.key(dict(args), ["--vet-range", "5"], rows))
    check("a --set: another key", k != cache.key({**args, "set": ["tamer.FALLBACK_S=0"]}, ["--vet-range", "5"], rows))
    check("another seed: another key", k != cache.key({**args, "seed": 18}, ["--vet-range", "5"], rows))
    check("another runner argument: another key", k != cache.key(args, ["--vet-range", "6"], rows))
    rows2 = (rows[0] + [(2, "hunt", 3.0, "{}", 5)], rows[1], rows[2])
    check("a prior row more: another key", k != cache.key(args, ["--vet-range", "5"], rows2))
    check("no prior: another key", k != cache.key(args, ["--vet-range", "5"], None))


def test_store_load():
    print("== store / load: a batch back as stored; a broken file a miss; old files dropped ==")
    old_dir = cache.DIR
    with tempfile.TemporaryDirectory() as d:
        cache.DIR = d
        try:
            results = [{"seed": 17, "kills": 40, "pets": {"Bussin": 2}}, {"seed": 18, "kills": 31, "pets": {}}]
            cache.store("a" * 64, ["--seed", "17"], results)
            got = cache.load("a" * 64)
            check("load returns the stored results", got is not None and got["results"] == results
                  and got["argv"] == ["--seed", "17"], str(got))
            check("an unknown key: None", cache.load("b" * 64) is None)
            p = os.path.join(d, "c" * 64 + ".json.gz")
            with open(os.path.join(d, "a" * 64 + ".json.gz"), "rb") as f:
                blob = f.read()
            with open(p, "wb") as f:
                f.write(blob[: len(blob) // 2])
            check("a truncated file: None", cache.load("c" * 64) is None)
            with gzip.open(p, "wt") as f:
                f.write("[1, 2]")
            check("a file of another shape: None", cache.load("c" * 64) is None)
            old = time.time() - 8 * 86400
            os.utime(p, (old, old))
            cache.store("d" * 64, [], results)
            check("a file older than 7 days is gone after the next store", not os.path.exists(p)
                  and cache.load("a" * 64) is not None and cache.load("d" * 64) is not None)
            check("no temp file left", not [n for n in os.listdir(d) if n.endswith(".tmp")])
        finally:
            cache.DIR = old_dir


def main():
    for t in (test_tree_hash, test_key, test_store_load):
        t()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
