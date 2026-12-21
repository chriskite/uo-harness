"""Winterlands 2026 event score per session, for the viz's Events page (docs/VISUALIZER.md §2.24,
GET /api/winterlands).

Sources, read-only:
- **The proxy captures** (logs/session_<tag>.{jsonl,s2c.raw}): the truth for every session, the runner's and the
  user's own. The S2C packets are decoded (uo/s2c.py) and each paired with its jsonl row's time (the proxy writes
  one row per packet in order; rows of packets it made for the client, src "proxy", have no raw packet:
  replay.timed_packets). What counts: the server's lines (winterlands.SCORE / START / LEFT / END, the gift's
  outcome over our head), our position (0x1B, 0x20: winterlands.to_frame names the copy, Normal or Hard), deaths
  (0x2C action 0) and resurrections (our body back from a ghost's), our backpack gold (0x11), and which creature
  died with each score line (0xAF, named by its labels, not one of ours: 0x20 notoriety 1/2).
- **The runner's task logs** (logs/tasks/hunt-*.log whose header has --winterlands): a session the runner's task
  window overlaps is the runner's (task ids), any other is manual; the runner's kill lines count its kills
  including those that pay no score (winterlands.NO_SCORE).

A capture is read incrementally (CaptureScan keeps its decoder and file offsets), so the live one costs only its
new bytes; finished captures' facts are kept in a JSON cache next to the logs (by file sizes), so a restart
doesn't decode hundreds of MB again. Stats.get() never scans: it returns the last result and starts a refresh in
a background thread when the last one is older than REFRESH_S.
"""
from __future__ import annotations

import collections
import glob
import json
import os
import re
import threading
import time
from datetime import datetime, timedelta, timezone

import winterlands as wl
from uo.s2c import PRELUDE_LEN, S2CStream, prelude_keys
from world.parsers import PacketIncomplete, parse_packet
from world.state import GHOST_BODIES

EST = timezone(timedelta(hours=-5))
EVENT = {"id": "winterlands-2026", "name": "Winterlands 2026",
         "start": datetime(2026, 12, 19, 11, 0, tzinfo=EST).timestamp(),     # winterlands.py docstring
         "end": datetime(2026, 12, 27, 0, 0, tzinfo=EST).timestamp()}        # "to 12-26": that day included
REFRESH_S = 15.0
CACHE_NAME = "winterlands_scan.json"
CACHE_VERSION = 1
SETTLED_S = 120.0          # a capture untouched this long is finished: its facts go to the disk cache
JSONL_CHUNK = 4 << 20
RAW_CHUNK = 256 << 10
TIMES_AHEAD = 100_000      # jsonl times read ahead of the packets at most (bounds memory on a big capture)
KILL_DT = 1.5              # a creature's death (0xAF) this close to a score line paid it
GIFT_SCORE_DT = 3.0        # a score line this soon after "The gift contains event score!" is the gift's
FRIENDLY = (1, 2)          # 0x20 notoriety of what isn't a kill of ours: innocents (players, others' pets), our pets
BONDED = "(bonded)"        # a bonded pet's label: ours or a guildmate's (the 0x78 that shows a pet has no notoriety)
# A mirror ice wears its victim's name (a pet's, ours) until it dies, then lies as "mirror ice corpse" (capture
# 20261219_115610, 13:31:01): a dead mobile with one of our names is named by its corpse's label. Only then: a
# winter wolfrider dies as two mobiles, the unnamed one's corpse "a direwolf corpse"
CORPSE = " corpse"
ARTICLE = re.compile(r"^(?:a|an|the)\s+", re.IGNORECASE)
GIFT_LINE = re.compile(r"^The gift (?:is a (trap)|contains (?:an? |a temporary )?(.+?))!$")
RECEIVED = re.compile(r"^You have received an? (.+?)! (?:It|They) ha(?:s|ve) been placed in your backpack")
TICKET_ITEM = "Winterlands ticket"
TASK_HEAD = re.compile(r"^== task (\S+): (.*) \((\d{4}-\d\d-\d\d \d\d:\d\d:\d\d)\)\s*$")
TASK_LINE = re.compile(r"^(\d\d):(\d\d):(\d\d) ")
TASK_KILL = re.compile(r" killed (.+?) 0x[0-9A-Fa-f]+ \(kill \d+\)")
TASK_OVER = re.compile(r" Winterlands session \d+ over \((\w+)\): (\d+) points from (\d+) paid kills, event score (\d+)")
TASK_INSTANCE = re.compile(r"--winterlands\s+(\w+)")


def kind_of(name: str | None) -> str:
    """A creature kind from its name: less the article ("a tree spirit" -> "tree spirit")."""
    return ARTICLE.sub("", name.strip()) if name and name.strip() else "unknown"


class CaptureScan:
    """One capture's Winterlands facts, read incrementally: update() decodes what was appended since the last call.

    facts: time-ordered lists, [kind, t, ...]:
      ["pos", t, instance|None]      our copy changed (None: out of both)
      ["start", t] ["end", t] ["left", t, minutes]   the session clock's lines over our head
      ["score", t, gained, total]    "You increase your [EventScore by N. Current score is M"
      ["gift", t, outcome]           trap / event score / temporary damage bonus / ...
      ["item", t, name]              "You have received a <name>!" (not the dungeons' tickets)
      ["death", t] ["res", t]        0x2C action 0; our body back from a ghost's
      ["af", t, name|None, notoriety|None]   a death (0xAF) seen inside an instance
      ["gold", t, gold]              our backpack gold, inside an instance, when it changes
    """

    def __init__(self, base: str):
        self.base = base
        self.tag = os.path.basename(base)[len("session_"):]
        self.facts: list = []
        self.me: int | None = None
        self.name: str | None = None
        self.sizes = (0, 0)
        self.mtime = 0.0
        self.cached = False         # facts from the disk cache: no decoder to resume, a change rescans
        self._reset()

    def _reset(self):
        self.facts, self.me, self.name, self.cached = [], None, None, False
        self.sizes, self.mtime = (0, 0), 0.0
        self._jsonl_off = self._raw_off = 0
        self._stream: S2CStream | None = None
        self._times: collections.deque = collections.deque()
        self._pkts: collections.deque = collections.deque()
        self._where = None          # the instance we're in, None outside
        self._facet = wl.FACET
        self._ghost = False
        self._gold = None
        self._noto: dict = {}
        self._names: dict = {}
        self._corpses: dict = {}    # corpse serial -> its "af" fact, until the corpse's label names it

    def file_sizes(self) -> tuple[int, int, float]:
        js, rs = os.stat(self.base + ".jsonl"), os.stat(self.base + ".s2c.raw")
        return js.st_size, rs.st_size, max(js.st_mtime, rs.st_mtime)

    def restore(self, entry: dict) -> None:
        self._reset()
        self.facts, self.me, self.name = entry["facts"], entry.get("me"), entry.get("name")
        self.sizes, self.mtime, self.cached = tuple(entry["sizes"]), entry.get("mtime", 0.0), True

    def snapshot(self) -> dict:
        return {"sizes": list(self.sizes), "mtime": self.mtime, "me": self.me, "name": self.name, "facts": self.facts}

    def update(self, pause=None) -> bool:
        """Read what the files gained; True when anything did. `pause()` is called between chunks (the caller's
        chance to yield the GIL to the server's request threads)."""
        js, rs, mtime = self.file_sizes()
        if (js, rs) == self.sizes:
            return False
        if self.cached or js < self.sizes[0] or rs < self.sizes[1]:
            self._reset()
        with open(self.base + ".jsonl", "rb") as fj, open(self.base + ".s2c.raw", "rb") as fr:
            if self._stream is None:
                head = fr.read(PRELUDE_LEN)
                if len(head) < PRELUDE_LEN:
                    return False
                self._stream = S2CStream(prelude_keys(head)[0])
                self._raw_off = PRELUDE_LEN
            fj.seek(self._jsonl_off)
            fr.seek(self._raw_off)
            while True:
                got_j = len(self._times) < TIMES_AHEAD and self._read_jsonl(fj)
                got_r = False
                if self._times:      # raw packets only as far as their times (a packet's row comes first)
                    chunk = fr.read(RAW_CHUNK)
                    if chunk:
                        got_r = True
                        self._raw_off += len(chunk)
                        self._pkts.extend(p for _, p in self._stream.feed(chunk))
                        self._pair()
                if not got_j and not got_r:
                    break
                if pause is not None:
                    pause()
        self.sizes, self.mtime = (js, rs), mtime
        return True

    def _read_jsonl(self, f) -> bool:
        data = f.read(JSONL_CHUNK)
        if not data:
            return False
        end = data.rfind(b"\n") + 1
        if end == 0:                 # one incomplete line (the proxy is writing it): next time
            return False
        self._jsonl_off += end
        f.seek(self._jsonl_off)
        times = self._times
        for line in data[:end].split(b"\n"):
            if b'"dir": "s2c"' in line and b'"src": "proxy"' not in line:
                i = line.rfind(b'"t": ')
                if i >= 0:
                    times.append(float(line[i + 5:line.index(b"}", i)]))
        self._pair()
        return True

    def _pair(self):
        times, pkts = self._times, self._pkts
        while times and pkts:
            self._packet(times.popleft(), pkts.popleft())

    def _at(self, t: float, x: int, y: int):
        where = wl.to_frame(x, y, self._facet)
        inst = where[0] if where else None
        if inst != self._where:
            self._where = inst
            self.facts.append(["pos", t, inst])
            if inst is not None and self._gold is not None:
                self.facts.append(["gold", t, self._gold])

    def _packet(self, t: float, p: bytes):
        pid = p[0]
        try:
            if pid == 0x20:
                d = parse_packet("s2c", p)
                self._noto[d["serial"]] = d["notoriety"]
                if d["serial"] == self.me:
                    ghost = d["graphic"] in GHOST_BODIES
                    if self._ghost and not ghost:
                        self.facts.append(["res", t])
                    self._ghost = ghost
                    self._at(t, d["x"], d["y"])
            elif pid in (0x1C, 0xAE):
                d = parse_packet("s2c", p)
                who = d["serial"]
                if who in wl.SYSTEM or who == self.me:
                    self._line(t, d["text"])
                else:
                    text = d["text"]
                    if d["name"]:
                        self._names[who] = d["name"]
                    if text == BONDED:
                        self._noto[who] = 2
                    elif who in self._corpses and text.endswith(CORPSE):
                        fact = self._corpses.pop(who)
                        if fact[2] is not None and self._impersonated(fact[2]):
                            fact[2] = text[:-len(CORPSE)]
            elif pid == 0xAF:
                if self._where is not None:
                    d = parse_packet("s2c", p)
                    s = d["serial"]
                    if s != self.me:
                        fact = ["af", t, self._names.get(s), self._noto.get(s)]
                        self.facts.append(fact)
                        if len(self._corpses) > 64:
                            self._corpses.clear()
                        self._corpses[d["corpse"]] = fact
            elif pid == 0x11:
                d = parse_packet("s2c", p)
                if d["name"]:
                    self._names[d["serial"]] = d["name"]
                if d["serial"] == self.me:
                    self.name = d["name"] or self.name
                    gold = d.get("gold")
                    if gold is not None and gold != self._gold:
                        self._gold = gold
                        if self._where is not None:
                            self.facts.append(["gold", t, gold])
            elif pid == 0x98:
                d = parse_packet("s2c", p)
                if d["name"]:
                    self._names[d["serial"]] = d["name"]
            elif pid == 0x2C:
                if p[1:2] == b"\x00":
                    self.facts.append(["death", t])
            elif pid == 0x1B:
                d = parse_packet("s2c", p)
                self.me = d["serial"]
                self._at(t, d["x"], d["y"])
            elif pid == 0xBF and p[3:5] == b"\x00\x08" and len(p) > 5:
                self._facet = p[5]
        except PacketIncomplete:     # a short packet: the live client survived it, so do we
            return

    def _impersonated(self, name: str) -> bool:
        """A name that is ours or one of an innocent's or our pets' (what a mirror ice wears)."""
        return name == self.name or any(self._names.get(s) == name for s, n in self._noto.items() if n in FRIENDLY)

    def _line(self, t: float, text: str):
        if text == wl.START:
            self.facts.append(["start", t])
        elif text == wl.END:
            self.facts.append(["end", t])
        elif m := wl.LEFT.match(text):
            self.facts.append(["left", t, int(m.group(1))])
        elif m := wl.SCORE.match(text):
            self.facts.append(["score", t, int(m.group(1).replace(",", "")), int(m.group(2).replace(",", ""))])
        elif m := GIFT_LINE.match(text):
            self.facts.append(["gift", t, "trap" if m.group(1) else m.group(2)])
        elif (m := RECEIVED.match(text)) and m.group(1) != TICKET_ITEM:
            self.facts.append(["item", t, m.group(1)])


class TaskLog:
    """A runner task log's window and Winterlands lines (empty `winterlands` for any other task)."""

    def __init__(self, path: str):
        self.path = path
        self.id = os.path.basename(path)[:-len(".log")]
        self.sig = None
        self.winterlands = False
        self.start = self.end = 0.0
        self.instance = None
        self.exited = False
        self.kills: list = []        # [(t, name)]
        self.claims: list = []       # [(t, instance, points, paid, score)]: "Winterlands session N over"

    def update(self) -> bool:
        st = os.stat(self.path)
        sig = (st.st_size, st.st_mtime)
        if sig == self.sig:
            return False
        self.sig = sig
        with open(self.path, encoding="utf-8", errors="replace") as f:
            head = f.readline()
            m = TASK_HEAD.match(head)
            self.winterlands = bool(m and "--winterlands" in m.group(2))
            if not self.winterlands:
                return True
            args = m.group(2)
            im = TASK_INSTANCE.search(args)
            self.instance = im.group(1) if im else None
            day0 = datetime.strptime(m.group(3), "%Y-%m-%d %H:%M:%S")
            self.start = self.end = day0.timestamp()
            self.kills, self.claims, self.exited = [], [], False
            day, last = day0.replace(hour=0, minute=0, second=0), day0
            for line in f:
                if line.startswith("== exit"):
                    self.exited = True
                    continue
                lm = TASK_LINE.match(line)
                if not lm:
                    continue
                ts = day.replace(hour=int(lm.group(1)), minute=int(lm.group(2)), second=int(lm.group(3)))
                if ts < last - timedelta(hours=1):     # past midnight
                    day += timedelta(days=1)
                    ts += timedelta(days=1)
                last = ts
                t = ts.timestamp()
                self.end = max(self.end, t)
                if km := TASK_KILL.search(line):
                    self.kills.append((t, km.group(1)))
                elif om := TASK_OVER.search(line):
                    self.claims.append((t, om.group(1), int(om.group(2)), int(om.group(3)), int(om.group(4))))
        if not self.exited:
            self.end = max(self.end, st.st_mtime)
        return True


def _session(n: int, t: float, inst, char) -> dict:
    return {"n": n, "char": char, "start": t, "end": None, "deadline": t + wl.SESSION_S, "instance": inst,
            "lines": {"start": False, "end": False}, "scores": [], "gifts": [], "items": [], "deaths": 0,
            "resurrections": 0, "afs": [], "gold": [], "live": False}


def build_sessions(facts: list, char: str | None, now: float, live_capture: bool) -> tuple[list, list]:
    """(sessions, outside score lines) from one character's time-ordered facts, as winterlands.WinterLog sees
    them: a session opens at the START line or on entering a copy, and closes at the END line, on leaving the
    copies (the ejection, a recall), or past its clock (LEFT lines) and LEAVE_GRACE_S. A session still open at
    the last fact of a capture being written is live."""
    sessions, outside = [], []
    cur, inside, ended = None, None, None

    def close(t):
        nonlocal cur, ended
        cur["end"] = t
        sessions.append(cur)
        cur, ended = None, t

    def open_(t):
        nonlocal cur
        cur = _session(len(sessions) + 1, t, inside, char)

    for f in facts:
        kind, t = f[0], f[1]
        if cur is not None and t > cur["deadline"] + wl.LEAVE_GRACE_S:
            close(cur["deadline"])
        if kind == "pos":
            inside = f[2]
            if inside is not None:
                if cur is None and (ended is None or t - ended >= wl.LEAVE_GRACE_S):
                    open_(t)
                elif cur is not None:
                    cur["instance"] = cur["instance"] or inside
            elif cur is not None:
                close(t)
        elif kind == "start":
            if cur is not None and t - cur["start"] > wl.LEAVE_GRACE_S:
                close(t)
            if cur is None:
                open_(t)
            cur["lines"]["start"] = True
            cur["start"], cur["deadline"] = min(cur["start"], t), min(cur["start"], t) + wl.SESSION_S
        elif cur is None:
            if kind == "score":
                outside.append(f)
            continue
        elif kind == "end":
            cur["lines"]["end"] = True
            close(t)
        elif kind == "left":
            cur["deadline"] = t + 60 * f[2] + 1
        elif kind == "score":
            cur["scores"].append(f)
        elif kind == "gift":
            cur["gifts"].append(f)
        elif kind == "item":
            cur["items"].append(f)
        elif kind == "death":
            cur["deaths"] += 1
        elif kind == "res":
            cur["resurrections"] += 1
        elif kind == "af":
            cur["afs"].append(f)
        elif kind == "gold":
            cur["gold"].append(f[2])
    if cur is not None:
        last = facts[-1][1]
        if live_capture and now <= cur["deadline"] + wl.LEAVE_GRACE_S:
            cur["live"] = True
            close(last)
        else:
            close(min(last, cur["deadline"]))
    return sessions, outside


def _attribute(s: dict) -> list:
    """[(score fact, "kill"|"gift", kind)] for a session's score lines: a line just after "The gift contains event
    score!" is the gift's; any other a kill, of the creature (not ours, not an innocent) whose death came closest,
    a named one before an unnamed and one that pays before a brood that doesn't (winterlands.NO_SCORE: a
    wintergrip's tentacles die with it)."""
    # "event score" and "large amount of event score" (+6,000; #19, #26, #33 booked it as a kill of an unknown kind)
    gift_ts = [g[1] for g in s["gifts"] if (g[2] or "").endswith("event score")]
    afs = [a for a in s["afs"] if a[3] not in FRIENDLY]
    used = set()
    out = []
    for sc in s["scores"]:
        t = sc[1]
        if any(0 <= t - g <= GIFT_SCORE_DT for g in gift_ts):
            gift_ts = [g for g in gift_ts if not 0 <= t - g <= GIFT_SCORE_DT]
            out.append((sc, "gift", None))
            continue
        best = None
        for i, a in enumerate(afs):
            dt = abs(a[1] - t)
            if dt <= KILL_DT and i not in used:
                key = (a[2] is None, kind_of(a[2]) in wl.NO_SCORE, dt)
                if best is None or key < best[0]:
                    best = (key, i)
        name = None
        if best is not None:
            used.add(best[1])
            name = afs[best[1]][2]
        out.append((sc, "kill", kind_of(name)))
    return out


def runner_at(tasks: list, t: float) -> bool:
    """A runner task (TaskLog) was playing at `t`: its window holds it (a task the user stopped to take over ends
    at its last line)."""
    return any(tk.start <= t <= tk.end + 2 for tk in tasks)


def summarize(s: dict, tasks: list) -> dict:
    """The API row of one session (build_sessions): who scored each line (runner_at; mode "runner", "manual", or
    "mixed" when the user took over or the runner took over), the runner tasks overlapping it."""
    dur = max(0.0, s["end"] - s["start"])
    attributed = _attribute(s)
    kinds: dict = {}
    for sc, what, kind in attributed:
        if what == "kill":
            k = kinds.setdefault(kind, {"kind": kind, "kills": 0, "points": 0})
            k["kills"] += 1
            k["points"] += sc[2]
    points = sum(sc[2] for sc in s["scores"])
    gift_points = sum(sc[2] for sc, what, _ in attributed if what == "gift")
    mine = [tk for tk in tasks if tk.start <= s["end"] and tk.end >= s["start"]]
    runner_points = sum(sc[2] for sc in s["scores"] if runner_at(mine, sc[1]))
    if not s["scores"]:
        mode = "runner" if mine else "manual"
    else:
        mode = "manual" if runner_points == 0 else "runner" if runner_points == points else "mixed"
    runner_kills = sum(1 for tk in mine for t, _ in tk.kills if s["start"] <= t <= s["end"] + 2)
    claim = next((c for tk in mine for c in tk.claims if s["start"] <= c[0] <= s["end"] + 30), None)
    gold = s["gold"]
    gained_gold = sum(max(0, b - a) for a, b in zip(gold, gold[1:]))
    gifts = collections.Counter(g[2] for g in s["gifts"])
    items = collections.Counter(i[2] for i in s["items"])
    return {
        "n": s["n"], "char": s["char"], "start": round(s["start"], 1), "end": round(s["end"], 1),
        "duration_s": round(dur, 1), "instance": s["instance"], "mode": mode,
        "tasks": [tk.id for tk in mine], "live": s["live"], "clock": s["lines"],
        "points": points, "runner_points": runner_points, "manual_points": points - runner_points,
        "kill_points": points - gift_points, "gift_points": gift_points,
        "paid": len(s["scores"]), "kills": sum(k["kills"] for k in kinds.values()),
        "runner_kills": runner_kills if mine else None,
        "runner_claim": {"points": claim[2], "paid": claim[3], "score": claim[4]} if claim else None,
        "points_per_min": round(points / (dur / 60), 1) if dur >= 30 else None,
        "score_end": s["scores"][-1][3] if s["scores"] else None,
        "deaths": s["deaths"], "resurrections": s["resurrections"],
        "gifts": dict(gifts), "gifts_opened": sum(gifts.values()), "items": dict(items), "gold": gained_gold,
        "kinds": sorted(kinds.values(), key=lambda k: (-k["points"], k["kind"])),
        "curve": [[round(sc[1] - s["start"], 1), c] for sc, c in zip(s["scores"], _cumsum(sc[2] for sc in s["scores"]))],
    }


def _cumsum(vals):
    acc = 0
    for v in vals:
        acc += v
        yield acc


def aggregate(sessions: list, timeline: list, outside: list) -> dict:
    """Totals over the sessions: by runner/manual and copy, deaths, gifts, items, gold, points by creature kind."""
    groups: dict = {}
    for s in sessions:
        g = groups.setdefault((s["mode"], s["instance"] or "unknown"),
                              {"mode": s["mode"], "instance": s["instance"] or "unknown", "sessions": 0, "points": 0,
                               "duration_s": 0.0, "kills": 0, "deaths": 0, "best": 0})
        g["sessions"] += 1
        g["points"] += s["points"]
        g["duration_s"] += s["duration_s"]
        g["kills"] += s["kills"]
        g["deaths"] += s["deaths"]
        g["best"] = max(g["best"], s["points"])
    for g in groups.values():
        g["avg_points"] = round(g["points"] / g["sessions"])
        g["points_per_min"] = round(g["points"] / (g["duration_s"] / 60), 1) if g["duration_s"] >= 30 else None
        g["duration_s"] = round(g["duration_s"], 1)
    kinds: dict = {}
    for s in sessions:
        for k in s["kinds"]:
            a = kinds.setdefault(k["kind"], {"kind": k["kind"], "kills": 0, "points": 0})
            a["kills"] += k["kills"]
            a["points"] += k["points"]
    for a in kinds.values():
        a["avg"] = round(a["points"] / a["kills"]) if a["kills"] else None
    gifts, items = collections.Counter(), collections.Counter()
    for s in sessions:
        gifts.update(s["gifts"])
        items.update(s["items"])
    best = max(sessions, key=lambda s: s["points"], default=None)
    dur = sum(s["duration_s"] for s in sessions)
    pts = sum(s["points"] for s in sessions)
    return {
        "sessions": len(sessions), "points": pts, "outside_points": sum(f[2] for f in outside),
        "runner_points": sum(s["runner_points"] for s in sessions),
        "manual_points": sum(s["manual_points"] for s in sessions),
        "score": timeline[-1][1] if timeline else None, "score_t": timeline[-1][0] if timeline else None,
        "points_per_min": round(pts / (dur / 60), 1) if dur >= 30 else None, "duration_s": round(dur, 1),
        "kills": sum(s["kills"] for s in sessions), "deaths": sum(s["deaths"] for s in sessions),
        "gold": sum(s["gold"] for s in sessions), "gifts": dict(gifts), "items": dict(items),
        "best": {"n": best["n"], "points": best["points"], "start": best["start"]} if best else None,
        "groups": sorted(groups.values(), key=lambda g: (g["mode"], g["instance"])),
        "kinds": sorted(kinds.values(), key=lambda a: (-a["points"], a["kind"])),
    }


def compute(scans: list, tasks: list, now: float, live_tags=()) -> dict:
    """The API answer from capture scans (CaptureScan or anything with tag/me/name/facts) and task logs."""
    by_char: dict = {}
    for sc in scans:
        if sc.facts:
            by_char.setdefault(sc.me, []).append(sc)
    sessions, timeline, outside = [], [], []
    wtasks = [tk for tk in tasks if tk.winterlands]
    for me, group in by_char.items():
        group.sort(key=lambda sc: sc.facts[0][1])
        facts = sorted((f for sc in group for f in sc.facts), key=lambda f: f[1])
        name = next((sc.name for sc in group if sc.name), None) or (f"0x{me:08X}" if me is not None else None)
        live = any(sc.tag in live_tags for sc in group)
        ss, out = build_sessions(facts, name, now, live)
        sessions += [summarize(s, wtasks) for s in ss]
        outside += out
        timeline += [[round(f[1], 1), f[3], 1 if runner_at(wtasks, f[1]) else 0] for f in facts if f[0] == "score"]
    sessions.sort(key=lambda s: s["start"])
    for i, s in enumerate(sessions, 1):
        s["n"] = i
    timeline.sort()
    return {"event": EVENT, "generated": round(now, 1), "characters": sorted({s["char"] for s in sessions if s["char"]}),
            "sessions": sessions, "timeline": timeline, "aggregates": aggregate(sessions, timeline, outside)}


class Stats:
    """The cached answer of GET /api/winterlands: get() returns the last one at once and refreshes in the
    background (one refresh at a time) when it is older than REFRESH_S."""

    def __init__(self, logdir: str, cache_path: str | None = None):
        self.logdir = logdir
        self.cache_path = cache_path or os.path.join(logdir, CACHE_NAME)
        self.scans: dict = {}        # base -> CaptureScan
        self.tasks: dict = {}        # path -> TaskLog
        self.lock = threading.Lock()
        self.body: bytes | None = None
        self.built = 0.0
        self.refreshing = False
        self.error: str | None = None
        self._loaded = False
        self._saved: dict = {}       # tag -> sizes in the disk cache

    def get(self) -> bytes:
        with self.lock:
            stale = time.monotonic() - self.built >= REFRESH_S
            if (self.body is None or stale) and not self.refreshing:
                self.refreshing = True
                threading.Thread(target=self._refresh_bg, daemon=True, name="winterlands-stats").start()
            if self.body is not None:
                return self.body
        return json.dumps({"event": EVENT, "scanning": True, "sessions": [], "timeline": [], "aggregates": None,
                           "characters": [], "error": self.error}).encode()

    def _refresh_bg(self):
        try:
            self.refresh()
            self.error = None
        except Exception as e:      # keep the last answer; the next get() tries again
            self.error = f"{type(e).__name__}: {e}"
            with self.lock:
                self.built = time.monotonic()
        finally:
            with self.lock:
                self.refreshing = False

    def _captures(self) -> list:
        out = []
        for path in glob.glob(os.path.join(self.logdir, "session_*.jsonl")):
            base = path[:-len(".jsonl")]
            try:
                if os.path.getmtime(path) >= EVENT["start"] and os.path.exists(base + ".s2c.raw"):
                    out.append(base)
            except OSError:
                continue
        return sorted(out)

    def _task_logs(self) -> list:
        day0 = datetime.fromtimestamp(EVENT["start"]).strftime("%Y%m%d")
        out = []
        for path in glob.glob(os.path.join(self.logdir, "tasks", "hunt-*.log")):
            parts = os.path.basename(path).split("-")
            if len(parts) > 2 and parts[1] >= day0:
                out.append(path)
        return sorted(out)

    def _load_cache(self) -> dict:
        try:
            with open(self.cache_path, encoding="utf-8") as f:
                data = json.load(f)
            return data.get("captures", {}) if data.get("version") == CACHE_VERSION else {}
        except (OSError, ValueError):
            return {}

    def _save_cache(self, now: float):
        """Write the settled captures' facts when they differ from what the cache holds."""
        settled = {sc.tag: sc for sc in self.scans.values() if sc.sizes != (0, 0) and now - sc.mtime >= SETTLED_S}
        if {tag: sc.sizes for tag, sc in settled.items()} == self._saved:
            return
        tmp = self.cache_path + ".tmp"
        with open(tmp, "w", encoding="utf-8") as f:
            json.dump({"version": CACHE_VERSION, "captures": {tag: sc.snapshot() for tag, sc in settled.items()}},
                      f, separators=(",", ":"))
        os.replace(tmp, self.cache_path)
        self._saved = {tag: sc.sizes for tag, sc in settled.items()}

    def refresh(self) -> bytes:
        """Read what the captures and task logs gained and rebuild the answer (published after each capture
        that changed, so a first scan of a big capture shows the others' sessions meanwhile)."""
        now = time.time()
        bases = self._captures()
        if not self._loaded:
            cached = self._load_cache()
            for base in bases:
                sc = self.scans[base] = CaptureScan(base)
                entry = cached.get(sc.tag)
                try:
                    if entry is not None and list(sc.file_sizes()[:2]) == list(entry["sizes"]):
                        sc.restore(entry)
                        self._saved[sc.tag] = sc.sizes
                except OSError:
                    continue
            self._loaded = True
        for path in self._task_logs():
            tk = self.tasks.get(path) or self.tasks.setdefault(path, TaskLog(path))
            try:
                tk.update()
            except OSError:
                continue
        for base in bases:
            sc = self.scans.get(base) or self.scans.setdefault(base, CaptureScan(base))
            try:
                if sc.update(pause=lambda: time.sleep(0.002)):
                    self._publish(now, scanning=True)
            except OSError:
                continue
        body = self._publish(time.time(), scanning=False)
        try:
            self._save_cache(time.time())
        except OSError:
            pass
        return body

    def _publish(self, now: float, scanning: bool) -> bytes:
        live = {sc.tag for sc in self.scans.values() if now - sc.mtime < SETTLED_S}
        res = compute(list(self.scans.values()), list(self.tasks.values()), now, live)
        res["sources"] = {"captures": [{"tag": sc.tag, "bytes": sum(sc.sizes), "live": sc.tag in live,
                                        "cached": sc.cached} for sc in self.scans.values() if sc.facts],
                          "tasks": sum(1 for tk in self.tasks.values() if tk.winterlands)}
        res["scanning"] = scanning
        body = json.dumps(res, separators=(",", ":")).encode()
        with self.lock:
            self.body, self.built = body, time.monotonic()
        return body
