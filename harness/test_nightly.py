"""The nightly sim review's pure parts: dungeon_day's classification, stretches, places and weekly status;
nightly_review's window, gate and worktree teardown guard (docs/NOTES.md "Nightly sim review").

Run: python harness/test_nightly.py"""
import datetime
import os
import shutil
import subprocess
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import dungeon_day as dd  # noqa: E402
import nightly_review as nr  # noqa: E402

FAILURES = []
ME, OTHER = 0x104A60, 0x2222
T0 = 1_800_000_000.0
PETRAM_1 = ("petram", "Mount Petram", "1")


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def win(task, start, end, char=ME, task_id=None):
    return {"task_id": task_id or f"{task}-x", "task": task, "args": [], "char_serial": char, "start": start,
            "end": end, "exit_code": 0}


def test_classify():
    print("== who played: a task of this character, else a fresh untracked agent intent, else the user ==")
    t = T0 + 500
    check("another character's hunt window doesn't cover", dd.classify(t, ME, [win("hunt", T0, T0 + 1000, OTHER)], [])
          == "manual")
    check("a running task (no end) covers", dd.classify(t, ME, [win("hunt", T0, None)], []) == "runner")
    check("a mining window: task:mining", dd.classify(t, ME, [win("mining", T0, T0 + 1000)], []) == "task:mining")
    ws = [win("hunt", T0, T0 + 100)]
    check("an untracked hunt intent after the last window: runner",
          dd.classify(t, ME, ws, [(T0 + 400, "hunt", T0 + 390)]) == "runner")
    check("the last intent of a run a window tracks, after the window ended: manual (live 2026-12-13 20:20-20:45)",
          dd.classify(t, ME, ws, [(T0 + 90, "hunt", T0 + 2)]) == "manual")
    check("an untracked hunt intent older than INTENT_STALE_S: manual",
          dd.classify(t, ME, ws, [(t - dd.INTENT_STALE_S - 1, "hunt", None)]) == "manual")
    check("a null intent: manual", dd.classify(t, ME, ws, [(T0 + 400, None, None)]) == "manual")
    check("another loop's fresh intent: task:<loop>", dd.classify(t, ME, [], [(T0 + 400, "lumber", None)])
          == "task:lumber")


def cap(times, place=PETRAM_1, deaths=(), presences=None):
    return {"tag": "20261213_201000", "character": "Logan Wolf", "serial": ME,
            "samples": [(t, place, 5600, 2764) for t in times], "monsters": [], "deaths": list(deaths), "damage": [],
            "presences": presences or []}


def test_stretches():
    print("== stretches: one dungeon and source, gaps up to MERGE_GAP_S, at least MIN_STRETCH_S unless a death ==")
    a = [T0 + i for i in range(0, 200)]
    split = dd.stretches(cap(a + [a[-1] + 150 + i for i in range(150)]), [], [])
    merged = dd.stretches(cap(a + [a[-1] + 100 + i for i in range(150)]), [], [])
    check("a 150 s gap splits", len(split) == 2, str([s["minutes"] for s in split]))
    check("a 100 s gap merges", len(merged) == 1 and merged[0]["levels"] == {"1": 448}, str(merged and merged[0]["levels"]))
    check("a 50 s stretch is dropped", dd.stretches(cap([T0 + i for i in range(51)]), [], []) == [])
    kept = dd.stretches(cap([T0 + i for i in range(51)], deaths=[(T0 + 30, 5518, 2782)]), [], [])
    check("...kept with a death in it", len(kept) == 1 and kept[0]["deaths"][0]["x"] == 5518)
    st = dd.stretches(cap([T0 + i for i in range(300)], deaths=[(T0 + 250, 1, 2)]),
                      [], [win("hunt", T0, T0 + 100.5, task_id="hunt-20261213-201609-79f4")])
    check("a source change splits: runner then manual", [s["source"] for s in st] == ["runner", "manual"]
          and st[0]["task_ids"] == ["hunt-20261213-201609-79f4"] and st[1]["task_ids"] == [], str(st and st[0]["task_ids"]))
    check("deaths attach by time", [len(s["deaths"]) for s in st] == [0, 1])
    unmodeled = dd.stretches(cap([T0 + i for i in range(100)], place=(None, "unmodeled", None)), [], [])
    check("an unmodeled dungeon has no type lists", unmodeled[0]["scenario"] is None
          and unmodeled[0]["unknown_types"] == [] == unmodeled[0]["unspawned_types"])


def test_place_of():
    print("== places: the scenarios' dungeon boxes and level areas; the dungeon side of map 0 otherwise ==")
    check("(5600, 2764) Petram level 1", dd.place_of(5600, 2764, 0) == ("petram", "Mount Petram", "1"),
          str(dd.place_of(5600, 2764, 0)))
    check("(5700, 2800) Petram's default level 3", dd.place_of(5700, 2800, 0) == ("petram", "Mount Petram", "3"),
          str(dd.place_of(5700, 2800, 0)))
    check("(5350, 3177) Cavernam level 4 (the frozen level below level 3)",
          dd.place_of(5350, 3177, 0) == ("cavernam", "Cavernam", "4"), str(dd.place_of(5350, 3177, 0)))
    check("(5000, 100) an unmodeled dungeon", dd.place_of(5000, 100, 0) == (None, "unmodeled", None))
    check("(1400, 1600) the overworld", dd.place_of(1400, 1600, 0) is None)
    check("(5600, 2764) on another facet: no dungeon", dd.place_of(5600, 2764, 1) is None)


def test_week():
    print("== the week: the server's line on entry, a normal week without it, unknown when the capture began inside ==")
    def pres(dungeon, t_in, t_out, entered):
        return {"dungeon": dungeon, "t_in": t_in, "t_out": t_out, "entered": entered}
    ps = dd.week_status([pres("Mount Petram", T0 + 2, T0 + 100, True), pres("the Ossuary", T0 + 200, T0 + 300, True),
                         pres("Mount Petram", T0 + 400, T0 + 450, False), pres("Cavernam", T0 + 500, T0 + 550, False),
                         pres("the Ossuary", T0 + 600, None, True)],
                        [(T0, "challenger"), (T0 + 650, "sanctuary")])
    check("an entry with 'You are entering a challenger dungeon.' 2 s before: challenger", ps[0]["week"] == "challenger")
    check("an entry with no line: normal", ps[1]["week"] == "normal")
    check("a walk back in from an unmodeled stretch: the dungeon's last week", ps[2]["week"] == "challenger")
    check("the capture began inside: unknown", ps[3]["week"] == "unknown")
    check("a Sanctuary refusal during the stay: sanctuary", ps[4]["week"] == "sanctuary")
    check("a stretch's week over its stays", dd.week_of(ps, "Mount Petram", T0, T0 + 500) == "challenger")
    check("across two weeks: mixed", dd.week_of(ps, "the Ossuary", T0, T0 + 700) == "mixed")
    check("no stay: unknown", dd.week_of(ps, "Tidal Tomb", T0, T0 + 700) == "unknown")


def test_task_id():
    print("== task ids: their start in local time ==")
    want = datetime.datetime(2026, 12, 14, 0, 31, 32).timestamp()
    check("hunt-20261214-003132-87b9", dd.task_start("hunt-20261214-003132-87b9") == want)
    check("not a task id", dd.task_start("manual") is None)


def test_window():
    print("== the window: since the last review, at most 7 days back ==")
    now = datetime.datetime(2026, 12, 14, 4, 0).timestamp()
    check("no last review: a day", nr.window(None, None, None, now) == (now - 86400, now))
    check("the last review's end", nr.window(str(now - 3600), None, None, now) == (now - 3600, now))
    check("older than 7 days: clamped", nr.window(str(now - 30 * 86400), None, None, now)
          == (now - nr.MAX_WINDOW_S, now))
    since, until = nr.window(str(now - 3600), "2026-12-13T04:00", "2026-12-14T04:00", now + 999)
    check("--since / --until win", (since, until) == (now - 86400, now), f"{since} {until}")


def test_gate():
    print("== the gate: a check failing on the base too doesn't block, a new one in the same file does; one passing its "
          "rerun is flaky ==")
    hunt, storm = ("== the hunt ==", "the runner came home exit 1 at (1911, 2556)"), ("== storms ==", "off the storm took 249")
    g = nr.gate_result({"a.py": [hunt, storm], "b.py": [hunt], "c.py": [storm]}, {"a.py": [hunt, storm], "b.py": [hunt]},
                       {"a.py": [hunt], "b.py": [hunt]})
    check("a.py failed on the base as well: its new check blocks (before: the file was let through)",
          not g["passed"] and g["new_failures"] == {"a.py": ["== storms ==: off the storm took 249"]}, str(g))
    check("...the check failing there too is pre-existing, the one passing its rerun flaky",
          set(g["preexisting"]) == {"a.py", "b.py"} and set(g["flaky"]) == {"c.py"}, str(g))
    other = ("== the hunt ==", "the runner came home exit 1 at (1702, 2411)")
    check("the same check with other numbers: pre-existing", nr.gate_result({"a.py": [hunt]}, {"a.py": [other]},
                                                                           {"a.py": [other]})["passed"])
    crash, later = ("== the hunt ==", "crashed: KeyError"), ("== storms ==", "crashed: KeyError")
    check("a crash in another test than the base's: new, the tests after it never ran",
          not nr.gate_result({"a.py": [crash]}, {"a.py": [crash]}, {"a.py": [later]})["passed"]
          and nr.gate_result({"a.py": [crash]}, {"a.py": [crash]}, {"a.py": [crash]})["passed"])
    text = ("== one ==\n  [OK] fine 1\n  [FAIL] first check: 12 off {'x': 1}\n== two ==\n  PASS  good\n  FAIL second one\n"
            "Traceback (most recent call last):\n  File \"x.py\", line 3, in f\n    go()\n    ~~^^\n"
            "agent_link.Abort: overall timeout (600s)\nFAILED: ['first check', 'second one']\n")
    got = nr.failing_checks(text)
    check("a file's output read: both forms of a failed check and the crash, each under its test",
          got == [("== one ==", "first check: 12 off {'x': 1}"), ("== two ==", "second one"),
                  ("== two ==", "crashed: agent_link.Abort")], str(got))
    check("...failing without a word: its exit code; a timeout besides what it had",
          nr.failing_checks("== one ==\n  [OK] fine\n", "3") == [("", "rc 3")]
          and nr.failing_checks("  [FAIL] slow\n", "TIMEOUT") == [("", "slow"), ("", "rc TIMEOUT")])
    out = ("3 test files, 3 at a time\nok      1.0s  harness/test_a.py\n\n2/3 files passed in 9.0s\n"
           "FAILED harness/test_b.py (rc 1): logs/tests/test_b.py.txt\n")
    check("run_tests.py's output parsed", nr.parse_tests(out) == (3, {"harness/test_b.py": "1"}), str(nr.parse_tests(out)))
    check("durations", [nr.parse_duration(s) for s in ("3h", "90m", "600")] == [10800, 5400, 600])


def test_todos():
    print("== docs/NIGHTLY_TODO.md: the open items' ids, for the posts' 'TODOs open' line ==")
    text = ("# Nightly TODOs\n\nUnder \"Open\", a heading `### <id>: <title>`.\n\n## Adding an item\n\n"
            "### not-an-item: a heading outside Open\n\n## Open\n\n### wisp-sight: does a wall block it?\n\n"
            "- **Added**: 2026-12-15\n\n### gate-menu: Totem on level 2's gates: yes or no?\n\n- **Added**: x\n\n"
            "## Done\n\n### old-one: closed\n")
    check("the headings under '## Open' only, the id up to the first colon",
          nr.todo_ids(text) == ["wisp-sight", "gate-menu"], str(nr.todo_ids(text)))
    check("no Open section, or an empty one: none",
          nr.todo_ids("# x\n\n## Done\n\n### a: b\n") == [] and nr.todo_ids("## Open\n\n(none)\n\n## Done\n") == [])
    check("the line the posts carry", nr.todo_line(["wisp-sight", "gate-menu"])
          == "TODOs open: 2 (docs/NIGHTLY_TODO.md): wisp-sight, gate-menu"
          and nr.todo_line([]) == "TODOs open: 0 (docs/NIGHTLY_TODO.md)", nr.todo_line(["a"]))


def test_mechanics_gate():
    print("== the Mechanics check: each flagged row at 100+/h and each off parity share needs one verdict line ==")
    inc = lambda sig, n, lvl="3": {"scenario": "cavernam", "level": lvl, "sig": sig, "n": n}   # noqa: E731
    reviews = [{"by_place": {"cavernam 3": 1800, "cavernam 2": 3600},
                "rows": [{"sig": "crag daemon: cast (action 13)", "flags": ["telegraphed", "stood 6/12"]},
                         {"sig": "silicite: shards (action 12)", "flags": ["telegraphed"]},
                         {"sig": "lemura: melee", "flags": []},
                         {"sig": "line: An avalanche carries you off your feet!", "flags": ["new", "beyond radius 3"]}],
                "incidents": [inc("crag daemon: cast (action 13)", 40), inc("crag daemon: cast (action 13)", 30),
                              inc("silicite: shards (action 12)", 45), inc("lemura: melee", 400),
                              inc("line: An avalanche carries you off your feet!", 120, "2"),
                              {"scenario": None, "level": None, "sig": "unknown", "n": 999}]},
               {"by_place": {"cavernam 3": 1800}, "rows": [], "incidents": [inc("silicite: shards (action 12)", 60)]}]
    rows = nr.mechanic_rows(reviews)
    check("flagged at 100/h or more on its level, over both stretches' seconds (crag 70 in 1 h, shards 105, the "
          "avalanche 120 in level 2's hour); unflagged melee and an unmodelled dungeon left out",
          rows == {"cavernam 3: silicite: shards (action 12)": {"per_hour": 105, "flags": ["telegraphed"]},
                   "cavernam 2: line: An avalanche carries you off your feet!":
                       {"per_hour": 120, "flags": ["beyond radius 3", "new"]}}, str(rows))
    shares = nr.share_rows([{"scenario": "cavernam", "level": "3",
                             "live": {"crag daemon": 0.38, "silicite": 0.06, "lemura": 0.02, "unknown": 0.11},
                             "sim": {"crag daemon": 0.21, "silicite": 0.08, "bleed": 0.14, "lemura": 0.04}}])
    check("shares off by more than 1.5 x either way or on one side only, 5 % or more on either side",
          set(shares) == {"cavernam 3: share crag daemon", "cavernam 3: share bleed", "cavernam 3: share unknown"},
          str(shares))

    required = {"cavernam 3: crag daemon wave": {}, "cavernam 3: silicite shards": {}, "cavernam 3: share bleed": {},
                "cavernam 2: avalanche": {}}
    tonight = lambda sha: sha == "aaa9415"                     # noqa: E731
    ancestor = lambda sha: sha in ("aaa9415", "f2c85c7")       # noqa: E731
    has_file = lambda path: path == "harness/test_sim.py"      # noqa: E731
    checks = (tonight, ancestor, has_file, lambda todo: todo == "avalanche-reach")

    def report(*lines):
        return "Runner: x\nMechanics:\n" + "\n".join(lines) + "\nOpen:\n- cavernam 2: avalanche => unavoidable: x\n"
    good = report("- cavernam 3: crag daemon wave => fixed tonight aaa9415 harness/test_sim.py",
                  "- cavernam 3: silicite shards => fixed by f2c85c7: replayed 6 moments, 5 now avoided; under lag "
                  "49.9/h",
                  "- cavernam 3: share bleed => unavoidable: the simulator's bleed is Logan's own; live counts it "
                  "under the hitter",
                  "- cavernam 2: avalanche => unavoidable: it lands on its target's tile from 12 off")
    check("one good line of each form: no problem", nr.mechanics_problems(required, good, *checks) == [],
          str(nr.mechanics_problems(required, good, *checks)))
    for todo, want in (("avalanche-reach", []),
                       ("made-up", ["cavernam 2: avalanche: no open TODO made-up in the branch's docs/NIGHTLY_TODO.md"])):
        p = nr.mechanics_problems(required, good.replace("avalanche => unavoidable:", f"avalanche => open {todo}:"),
                                  *checks)
        check(f"an unsolved one, 'open {todo}: <why>': " + ("answered by its open TODO" if not want else "no such TODO"),
              p == want, str(p))
    p = nr.mechanics_problems(required, good.replace("avalanche => unavoidable:", "avalanche => open:"), *checks)
    check("'open' naming no TODO", len(p) == 1 and "avalanche: not a verdict" in p[0], str(p))
    missing = good.replace("- cavernam 2: avalanche => unavoidable: it lands on its target's tile from 12 off\n", "")
    check("a row with no line (the same key under another section doesn't count)",
          nr.mechanics_problems(required, missing, *checks) == ["cavernam 2: avalanche: no line"],
          str(nr.mechanics_problems(required, missing, *checks)))
    p = nr.mechanics_problems(required, good.replace("=> unavoidable: the sim", "=> left: the sim"), *checks)
    check("a malformed verdict", len(p) == 1 and p[0].startswith("cavernam 3: share bleed: not a verdict"), str(p))
    p = nr.mechanics_problems(required, good.replace("tonight aaa9415", "tonight f2c85c7"), *checks)
    check("'fixed tonight' with a commit not of tonight's branch",
          p == ["cavernam 3: crag daemon wave: f2c85c7 is not a commit of tonight's branch"], str(p))
    p = nr.mechanics_problems(required, good.replace("fixed by f2c85c7", "fixed by 1234567"), *checks)
    check("'fixed by' a commit not on the branch", p == ["cavernam 3: silicite shards: 1234567 is not on the branch"],
          str(p))
    p = nr.mechanics_problems(required, good.replace("test_sim.py", "test_nope.py", 1), *checks)
    check("'fixed tonight' naming a test file the branch hasn't", p == ["cavernam 3: crag daemon wave: no "
                                                                       "harness/test_nope.py on the branch"], str(p))
    p = nr.mechanics_problems(required, good.replace("under lag 49.9/h", "under lag 50/h"), *checks)
    check("'fixed by' still 50/h or more under the live lag: a gap",
          p == ["cavernam 3: silicite shards: still 50/h under lag (>= 50): a gap"], str(p))
    p = nr.mechanics_problems(required, good.replace("6 moments, 5 now", "3 moments, 5 now"), *checks)
    check("'fixed by' with more avoided than replayed", p == ["cavernam 3: silicite shards: replayed 3 moments, 5 "
                                                              "avoided"], str(p))
    dup = good.replace("Mechanics:\n", "Mechanics:\n- cavernam 2: avalanche => unavoidable: twice\n")
    check("two lines for one key", nr.mechanics_problems(required, dup, *checks) == ["cavernam 2: avalanche: 2 lines"])
    check("no Mechanics section: every key", len(nr.mechanics_problems(required, "Runner: x\n", *checks)) == 4)


def test_merge_block():
    print("== the merge: a finished review with a passed test gate, unsolved mechanics or not ==")
    unsolved = "Runner: x\nMechanics:\n- cavernam 2: avalanche => open\n"
    check("a report with an unsolved mechanic: merged", nr.merge_block(unsolved, True, False, False) is None)
    check("tests failed: not", nr.merge_block(unsolved, False, False, False) == "not merged: tests failed")
    check("the agent cut off before its report: not", "did not finish" in (nr.merge_block("", True, False, False) or ""))
    check("a branch deleting captures: not", "logs/" in (nr.merge_block(unsolved, True, False, True) or ""))


def test_teardown_guard():
    print("== teardown refuses a worktree whose logs is a plain directory (never the captures) ==")
    d = tempfile.mkdtemp(prefix="nightly_wt_")
    os.makedirs(os.path.join(d, "logs"))
    open(os.path.join(d, "logs", "session_x.jsonl"), "w").close()
    try:
        nr.teardown(d)
        check("raises", False)
    except RuntimeError as e:
        check("raises", "not a junction" in str(e), str(e))
    check("the directory and its file stay", os.path.exists(os.path.join(d, "logs", "session_x.jsonl")))
    shutil.rmtree(d)


def test_teardown_empty_leftover():
    print("== teardown removes an empty leftover directory, and names a process that holds it ==")
    d = tempfile.mkdtemp(prefix="nightly_wt_")
    holder = subprocess.Popen([sys.executable, "-c", "import time; time.sleep(60)"], cwd=d)
    try:
        nr.teardown(d)
        check("held: raises", False)
    except RuntimeError as e:
        check("held: raises naming the holder", "a process still holds it" in str(e), str(e))
    finally:
        holder.kill()
        holder.wait()
    check("held: the directory stays", os.path.isdir(d))
    nr.teardown(d)
    check("released: the directory goes", not os.path.lexists(d))


def test_remove_db_copies():
    print("== the night's store copies go after the agent; its outputs and anything behind a junction stay ==")
    import sqlite3
    night, live = tempfile.mkdtemp(prefix="nightly_out_"), tempfile.mkdtemp(prefix="nightly_live_")
    try:
        os.makedirs(os.path.join(night, "StoreRead"))
        copy = os.path.join(night, "StoreRead", "store.db")
        con = sqlite3.connect(copy)
        con.execute("PRAGMA journal_mode=WAL")
        con.execute("CREATE TABLE t (x)")
        con.execute("INSERT INTO t VALUES (1)")
        con.commit()
        wal = copy + "-wal"
        check("the copy has its WAL", os.path.exists(wal))
        con.close()
        open(wal, "a").close()                 # closing checkpoints it away; an agent killed at the deadline leaves one
        outputs = [os.path.join(night, "report.txt"), os.path.join(night, "notes.db.txt"),
                   os.path.join(night, "fake.db")]
        for p in outputs:
            with open(p, "w") as f:
                f.write("not a database")
        live_db = os.path.join(live, "harness.db")
        with open(live_db, "wb") as f:         # a SQLite file behind the junction
            f.write(nr.SQLITE_MAGIC)
        link = os.path.join(night, "wt", "logs")
        os.makedirs(os.path.dirname(link))
        subprocess.run(["cmd", "/c", "mklink", "/J", os.path.normpath(link), os.path.normpath(live)],
                       capture_output=True, check=True)
        removed, freed, left = nr.remove_db_copies([night, night, os.path.join(night, "missing")])
        check("the copy and its WAL go", not os.path.exists(copy) and not os.path.exists(wal), str((removed, left)))
        check("counted", removed == 2 and freed > 0 and not left, str((removed, freed, left)))
        check("outputs stay", all(os.path.exists(p) for p in outputs))
        check("the database behind the junction stays", os.path.exists(live_db))
        check("nothing left: nothing to say", nr.remove_db_copies_logged([night]) == "")
    finally:
        link = os.path.join(night, "wt", "logs")
        if os.path.lexists(link):
            os.rmdir(link)
        shutil.rmtree(night)
        shutil.rmtree(live)


def main():
    test_classify()
    test_stretches()
    test_place_of()
    test_week()
    test_task_id()
    test_window()
    test_gate()
    test_todos()
    test_mechanics_gate()
    test_merge_block()
    test_teardown_guard()
    test_teardown_empty_leftover()
    test_remove_db_copies()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
