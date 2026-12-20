"""The viz's Events page backend (harness/winterlands_stats.py, GET /api/winterlands; docs/VISUALIZER.md §2.24) on a
fixture cut from real captures and task logs (harness/testdata/winterlands_sessions.json): the user's Hard session
2026-12-19 13:19 (the start and its first six score lines, then the end), the runner's 22:19 session the user took
over at 22:24 (its task log stops there), and the runner's 23:34 session (its first minutes and its end).

- sessions from the server's lines and our position: copy, start/end, who scored each line (runner / manual / mixed)
  by the task logs' windows, the creature each kill paid for (a slush, not its slush water; a winter wolfrider,
  not its unnamed mount), the event score over time
- the capture read incrementally: half the rows, then the rest, gives what one read of the whole does; rows of
  packets the proxy made for the client (no raw packet) are skipped
- the disk cache: a settled capture's facts come back from it without decoding; a grown file is read again
- the route: GET /api/winterlands answers at once (scanning) and then with the sessions

Run: python harness/test_viz_events.py"""
import json
import os
import shutil
import sys
import tempfile
import threading
import time
import urllib.request

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import winterlands_stats as ws  # noqa: E402
from uo.s2c import encode_packet, prelude_keys  # noqa: E402

FAILURES = []
with open(os.path.join(HERE, "testdata", "winterlands_sessions.json"), encoding="utf-8") as f:
    FIXTURE = json.load(f)
HARD_TAG, RUNNER_TAG = "20261219_115610", "20261219_230549"
TAKEOVER = time.mktime(time.strptime("2026-12-19 22:24:24", "%Y-%m-%d %H:%M:%S"))   # f2ba's last line


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def write_capture(logdir: str, tag: str, rows: list, append: bool = False):
    """logs/session_<tag>.{s2c.raw,jsonl} holding `rows` ([t, packet hex]) as the proxy writes them: the raw packets
    encoded after the prelude, a jsonl row per packet, plus a client packet and a packet the proxy made for the
    client (rows without an S2C raw packet)."""
    cap = FIXTURE["captures"][tag]
    prelude = bytes.fromhex(cap["prelude"])
    key = prelude_keys(prelude)[0]
    base = os.path.join(logdir, f"session_{tag}")
    with open(base + ".s2c.raw", "ab" if append else "wb") as raw, open(base + ".jsonl", "a" if append else "w") as js:
        if not append:
            raw.write(prelude)
            js.write(json.dumps({"ev": "s2c_prelude", "hex": prelude.hex(), "t": rows[0][0]}) + "\n")
        for i, (t, hx) in enumerate(rows):
            pkt = bytes.fromhex(hx)
            raw.write(encode_packet(pkt, key))
            js.write(json.dumps({"dir": "s2c", "id": f"0x{pkt[0]:02X}", "len": len(pkt), "hex": hx[:128], "t": t}) + "\n")
            if i % 50 == 0:
                js.write(json.dumps({"dir": "c2s", "src": "client", "id": "0x06", "len": 5, "hex": "0600000001", "t": t}) + "\n")
                js.write(json.dumps({"dir": "s2c", "src": "proxy", "id": "0x1C", "len": 44, "hex": "1c", "t": t}) + "\n")


def make_logdir() -> str:
    logdir = tempfile.mkdtemp(prefix="wl_viz_")
    os.makedirs(os.path.join(logdir, "tasks"))
    for name, text in FIXTURE["tasks"].items():
        with open(os.path.join(logdir, "tasks", name), "w", encoding="utf-8") as f:
            f.write(text)
    for tag in (HARD_TAG, RUNNER_TAG):
        write_capture(logdir, tag, FIXTURE["captures"][tag]["rows"])
    return logdir


def scores(tag: str, lo: float = 0, hi: float = 1e12) -> list:
    """(gained, total) of the fixture's score lines in [lo, hi], decoded independently of the scanner."""
    from world.parsers import parse_packet
    out = []
    for t, hx in FIXTURE["captures"][tag]["rows"]:
        pkt = bytes.fromhex(hx)
        if pkt[0] == 0xAE and lo <= t <= hi:
            m = ws.wl.SCORE.match(parse_packet("s2c", pkt)["text"])
            if m:
                out.append((int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))))
    return out


def test_sessions(logdir: str) -> dict:
    print("== sessions: copy, clock, who scored, creatures, the event score ==")
    res = json.loads(ws.Stats(logdir).refresh())
    ss = res["sessions"]
    check("three sessions in order", [(s["instance"], s["mode"]) for s in ss]
          == [("hard", "manual"), ("normal", "mixed"), ("normal", "runner")], str([(s["instance"], s["mode"]) for s in ss]))
    hard, mixed, runner = ss
    check("the Hard session: the start and end lines 889 s apart, no task, the character's name",
          hard["clock"] == {"start": True, "end": True} and abs(hard["duration_s"] - 889) < 1 and hard["tasks"] == []
          and hard["char"] == "Logan Wolf", f"{hard['clock']} {hard['duration_s']} {hard['char']}")
    first = scores(HARD_TAG, hi=hard["end"])
    check("its points are its score lines' (212 + 91 + 371 + 1613 + 1038 + 2096), the event score after them 5421",
          hard["points"] == sum(g for g, _ in first) == 5421 and hard["score_end"] == 5421 and hard["paid"] == 6,
          f"{hard['points']} {hard['score_end']} {hard['paid']}")
    kinds = {k["kind"]: k["points"] for k in hard["kinds"]}
    check("each kill named by the creature that paid: the slush (not its slush water), the winter wolfrider (not its "
          "unnamed mount)", kinds == {"tree spirit": 212, "winterlands miscreant": 91, "tundra shaman": 371, "slush": 1613,
                                      "winter wolfrider": 1038, "arctic arachnid": 2096}, str(kinds))
    runner_part = sum(g for g, _ in scores(HARD_TAG, mixed["start"], TAKEOVER + 2))
    check("the 22:19 session: the runner's points up to its task's last line (the user took over), the rest manual",
          mixed["tasks"] == ["hunt-20261219-221815-f2ba"] and 0 < mixed["runner_points"] == runner_part < mixed["points"]
          and mixed["manual_points"] == mixed["points"] - runner_part, f"{mixed['runner_points']}/{mixed['points']}")
    check("its runner kills from the task log (14, the tentacles that pay nothing too)", mixed["runner_kills"] == 14,
          str(mixed["runner_kills"]))
    check("the 23:34 session is the runner's, with its task's own claim (46365 points over the whole session)",
          runner["tasks"] == ["hunt-20261219-233405-b445"] and runner["runner_points"] == runner["points"] > 0
          and runner["runner_claim"] == {"points": 46365, "paid": 57, "score": 291923}, str(runner["runner_claim"]))
    check("closed where the runner recalled out at its clock's end (before the END line), not live (its capture "
          "isn't being written)", not runner["clock"]["end"] and abs(runner["duration_s"] - 889) < 2 and not runner["live"],
          f"{runner['clock']} {runner['duration_s']} {runner['live']}")
    tl = res["timeline"]
    check("the event score over time: every score line, the last one the 23:34 session's score after",
          len(tl) == sum(s["paid"] for s in ss) and tl[-1][1] == runner["score_end"] == res["aggregates"]["score"]
          and [r for t, _, r in tl if t <= TAKEOVER + 2][-1] == 1 and tl[0][2] == 0, f"{len(tl)} {tl[-1]}")
    a = res["aggregates"]
    check("aggregates: the points by who scored add up, the groups by mode and copy",
          a["points"] == a["runner_points"] + a["manual_points"] == sum(s["points"] for s in ss)
          and {(g["mode"], g["instance"]) for g in a["groups"]} == {("manual", "hard"), ("mixed", "normal"), ("runner", "normal")},
          str(a["groups"]))
    return res


def test_incremental(full: dict):
    print("== the capture read incrementally: half the rows, then the rest ==")
    logdir = tempfile.mkdtemp(prefix="wl_viz_inc_")
    try:
        os.makedirs(os.path.join(logdir, "tasks"))
        for name, text in FIXTURE["tasks"].items():
            with open(os.path.join(logdir, "tasks", name), "w", encoding="utf-8") as f:
                f.write(text)
        rows = FIXTURE["captures"][RUNNER_TAG]["rows"]
        half = len(rows) // 2
        write_capture(logdir, RUNNER_TAG, rows[:half])
        st = ws.Stats(logdir)
        early = json.loads(st.refresh())["sessions"]
        write_capture(logdir, RUNNER_TAG, rows[half:], append=True)
        late = json.loads(st.refresh())["sessions"]
        want = full["sessions"][2]
        check("after the first half: the session so far, fewer points", len(early) == 1 and 0 < early[0]["points"] < want["points"],
              str([s["points"] for s in early]))
        check("after the rest: the same session as one read of the whole file",
              len(late) == 1 and {k: v for k, v in late[0].items() if k != "n"} == {k: v for k, v in want.items() if k != "n"},
              str(late[0]["points"]))
    finally:
        shutil.rmtree(logdir, ignore_errors=True)


def test_disk_cache(logdir: str, full: dict):
    print("== the disk cache: settled captures' facts come back without decoding ==")
    settled = ws.SETTLED_S
    ws.SETTLED_S = 0.0
    try:
        st = ws.Stats(logdir)
        st.refresh()
        check("a refresh writes the cache", os.path.exists(st.cache_path))
        again = ws.Stats(logdir)
        res = json.loads(again.refresh())
        check("a new Stats restores both captures from it (no decoder) with the same sessions",
              all(sc.cached for sc in again.scans.values()) and res["sessions"] == full["sessions"],
              str([sc.cached for sc in again.scans.values()]))
        write_capture(logdir, RUNNER_TAG, FIXTURE["captures"][RUNNER_TAG]["rows"][-3:], append=True)
        again.refresh()
        sc = again.scans[os.path.join(logdir, f"session_{RUNNER_TAG}")]
        check("a capture that grew is read again from the start", not sc.cached and sc.sizes[0] > 0)
    finally:
        ws.SETTLED_S = settled


def test_route(logdir: str):
    print("== GET /api/winterlands: at once, then the sessions ==")
    import viz_server

    class NoFeed:                 # the route never touches the feed
        subscribers = ()

    tmp = tempfile.mkdtemp(prefix="wl_viz_srv_")
    srv = viz_server.VizServer(("127.0.0.1", 0), NoFeed(), os.path.join(tmp, "dist"), os.path.join(tmp, "harness.db"),
                               nystul_db=os.path.join(tmp, "nystul.db"), sim_dir=os.path.join(tmp, "sim"),
                               discord_db=os.path.join(tmp, "discord.db"), logdir=logdir)
    threading.Thread(target=srv.serve_forever, kwargs={"poll_interval": 0.05}, daemon=True).start()
    url = f"http://127.0.0.1:{srv.server_address[1]}/api/winterlands"
    try:
        t0 = time.monotonic()
        with urllib.request.urlopen(url, timeout=5) as r:
            first = json.loads(r.read())
        check("the first answer comes at once, saying it is reading", time.monotonic() - t0 < 2 and first["scanning"] is True)
        body = first
        while (body["scanning"] or not body["sessions"]) and time.monotonic() - t0 < 20:
            time.sleep(0.2)
            with urllib.request.urlopen(url, timeout=5) as r:
                body = json.loads(r.read())
        check("then the three sessions", not body["scanning"] and len(body["sessions"]) == 3
              and body["event"]["id"] == "winterlands-2026", str(len(body["sessions"])))
    finally:
        srv.shutdown()
        srv.server_close()
        shutil.rmtree(tmp, ignore_errors=True)


def main():
    logdir = make_logdir()
    try:
        full = test_sessions(logdir)
        test_incremental(full)
        test_route(logdir)
        test_disk_cache(logdir, full)
    finally:
        shutil.rmtree(logdir, ignore_errors=True)
    print("\nALL PASS" if not FAILURES else f"\n{len(FAILURES)} FAILED: {FAILURES}")
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
