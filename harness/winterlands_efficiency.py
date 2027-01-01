"""Winterlands efficiency: seconds spent per event point, per creature kind and per map cell.

    python harness/winterlands_efficiency.py [--logs logs] [--instance normal] [--who all|runner|manual]
                                             [--cell 20] [--png logs/reviews/wl_grid.png] [--json out.json]

Sources, read-only: every proxy capture of the event (logs/session_*.{jsonl,s2c.raw}, the same decode as
winterlands_stats.CaptureScan) and the runner's task logs (who played: winterlands_stats.runner_at).

Each second of a session (winterlands_stats.build_sessions) goes to exactly one bucket:
- **dead**: our ghost's time (death to the healer's resurrection);
- **a creature's fight**: damage numbers (the overhead "-N" over a creature) went on creatures within FIGHT_WIN_S of it:
  the second is split
  between them by their share of that damage;
- **a creature's wait**: no number, but a creature we damaged in the last ENGAGED_S is still alive: split between
  those (a tree spirit gone invisible counts here, its `hidden` seconds besides: removed (0x1D) from view
  within VANISH_R of us while alive);
- **free**: anything else (the walks between fights, the loot, the gifts, the station).
A kill's points are its score line's (winterlands_stats._attribute: the death 0xAF beside the line). A creature
we spent time on that paid nothing (another player's kill, a brood, one left alive) keeps its seconds: they are the
kind's cost too. The map grid counts every live second where we stood, and each kill's points where it died.
"""
from __future__ import annotations

import argparse
import bisect
import collections
import glob
import json
import math
import os
import struct
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import winterlands as wl  # noqa: E402
import winterlands_stats as ws  # noqa: E402
from world.parsers import PacketIncomplete, parse_packet  # noqa: E402

FIGHT_WIN_S = 1.5        # a second's damage window each way: pets swing every ~1.5-3 s
ENGAGED_S = 6.0          # a creature damaged this recently and alive holds the second (waiting on it)
VANISH_R = 14            # removed from view this near us while alive: it went invisible, not out of range
WAR = 0x40
HIDDEN = 0x80            # the mobile flag of one hidden/invisible but still sent


class EffScan(ws.CaptureScan):
    """CaptureScan plus our steps, creature damage, positions, removals and deaths with serials."""

    def _reset(self):
        super()._reset()
        self.me_pos: list = []       # [(t, x, y)] in the world frame (steps, 0x20/0x1B of us)
        self.dmg: list = []          # [(t, serial, amount)] inside an instance
        self.mobs: dict = {}         # serial -> {graphic, noto, pos, seen, war, deaths, hidden: [[t0, t1]], name}
        self.kills: list = []        # [(t, serial)] 0xAF inside an instance

    def _read_jsonl(self, f) -> bool:
        data = f.read(ws.JSONL_CHUNK)
        if not data:
            return False
        end = data.rfind(b"\n") + 1
        if end == 0:
            return False
        self._jsonl_off += end
        f.seek(self._jsonl_off)
        times = self._times
        for line in data[:end].split(b"\n"):
            if b'"dir": "s2c"' in line and b'"src": "proxy"' not in line:
                i = line.rfind(b'"t": ')
                if i >= 0:
                    times.append(float(line[i + 5:line.index(b"}", i)]))
            elif line.startswith(b'{"ev": "step"'):
                try:
                    row = json.loads(line)
                    self.me_pos.append((row["t"], row["to"][0], row["to"][1]))
                except (ValueError, KeyError, IndexError):
                    pass
        self._pair()
        return True

    def _mob(self, s: int, t: float) -> dict:
        m = self.mobs.get(s)
        if m is None:
            m = self.mobs[s] = {"graphic": None, "noto": None, "pos": None, "seen": t, "war": None,
                                "hidden": [], "death": None, "death_pos": None, "dmg_first": None}
        return m

    @staticmethod
    def _hide(m: dict, t: float, hidden) -> None:
        """An update of a creature: hidden (the flag) opens an interval, shown closes the open one."""
        open_ = bool(m["hidden"]) and m["hidden"][-1][1] is None
        if hidden and not open_:
            m["hidden"].append([t, None])
        elif not hidden and open_:
            m["hidden"][-1][1] = t

    def _packet(self, t: float, p: bytes):
        super()._packet(t, p)
        pid = p[0]
        try:
            if pid == 0x20:
                d = parse_packet("s2c", p)
                if d["serial"] == self.me:
                    self.me_pos.append((t, d["x"], d["y"]))
                elif self._where is not None:
                    m = self._mob(d["serial"], t)
                    m["graphic"], m["noto"], m["pos"] = d["graphic"], d["notoriety"], (d["x"], d["y"])
                    if d["flags"] & WAR and m["war"] is None:
                        m["war"] = t
                    self._hide(m, t, d["flags"] & HIDDEN)
            elif pid == 0x77 and self._where is not None and len(p) >= 17:
                s, x, y = struct.unpack(">IHH", p[1:5] + p[7:11])
                if s != self.me:
                    m = self._mob(s, t)
                    m["pos"] = (x, y)
                    if p[15] & WAR and m["war"] is None:
                        m["war"] = t
                    self._hide(m, t, p[15] & HIDDEN)
            elif pid == 0x1B:
                d = parse_packet("s2c", p)
                self.me_pos.append((t, d["x"], d["y"]))
            elif pid == 0xFF and self._where is not None and len(p) >= 21 and int.from_bytes(p[3:7], "big") == 0x25:
                d = parse_packet("s2c", p)
                s, amount = d["serial"], d["amount"]
                if d["kind"] not in (8, 14, 15) and amount > 0 and s != self.me and s not in wl.SYSTEM \
                        and self._noto.get(s) not in ws.FRIENDLY:
                    self.dmg.append((t, s, amount))
                    m = self._mob(s, t)
                    if m["dmg_first"] is None:
                        m["dmg_first"] = t
            elif pid in (0x1C, 0xAE) and self._where is not None:
                d = parse_packet("s2c", p)
                s, text = d["serial"], d["text"] or ""
                # a damage number is the server's overhead text "-N" over the creature hit (play_review reads the same)
                if text[:1] == "-" and text[1:].isdigit() and s != self.me and s not in wl.SYSTEM \
                        and self._noto.get(s) not in ws.FRIENDLY:
                    amount = int(text[1:])
                    self.dmg.append((t, s, amount))
                    m = self._mob(s, t)
                    if m["dmg_first"] is None:
                        m["dmg_first"] = t
            elif pid == 0x1D and self._where is not None:
                s = struct.unpack(">I", p[1:5])[0]
                m = self.mobs.get(s)
                if m is not None and m["death"] is None and m["pos"] and self.me_pos:
                    _, mx, my = self.me_pos[-1]
                    if max(abs(m["pos"][0] - mx), abs(m["pos"][1] - my)) <= VANISH_R \
                            and not (m["hidden"] and m["hidden"][-1][1] is None):
                        m["hidden"].append([t, None])
            elif pid == 0xAF and self._where is not None:
                s = struct.unpack(">I", p[1:5])[0]
                if s != self.me:
                    m = self._mob(s, t)
                    m["death"], m["death_pos"] = t, m["pos"]
                    if m["hidden"] and m["hidden"][-1][1] is None:
                        m["hidden"][-1][1] = t
                    self.kills.append((t, s))
        except (PacketIncomplete, struct.error, KeyError):
            return


def scan_all(logs: str) -> list[EffScan]:
    """Every capture with Winterlands play (a 'pos' fact into an instance), decoded."""
    out = []
    for js in sorted(glob.glob(os.path.join(logs, "session_*.jsonl"))):
        base = js[:-len(".jsonl")]
        if not os.path.exists(base + ".s2c.raw") or os.path.basename(base) < "session_20261219_110000":
            continue
        sc = EffScan(base)
        sc.update()
        if any(f[0] == "pos" and f[2] for f in sc.facts):
            out.append(sc)
            print(f"  {sc.tag}: {len(sc.dmg)} damage numbers, {len(sc.kills)} deaths, {len(sc.me_pos)} positions",
                  file=sys.stderr)
    return out


def kind_name(sc: EffScan, s: int) -> str:
    """The creature's kind by its name; a mirror ice wearing ours or a pet's (CaptureScan._impersonated) is one."""
    name = sc._names.get(s)
    if name and sc._impersonated(name):
        return "mirror ice"
    return ws.kind_of(name) or f"graphic 0x{(sc.mobs.get(s) or {}).get('graphic') or 0:04X}"


def analyse(scans: list[EffScan], tasks: list, instance: str, who: str, cell: int) -> dict:
    kinds = collections.defaultdict(lambda: collections.Counter())
    grid = collections.defaultdict(lambda: collections.Counter())
    totals = collections.Counter()
    sessions_used = []
    for sc in scans:
        facts = sorted(sc.facts, key=lambda f: f[1])
        sessions, _ = ws.build_sessions(facts, sc.name, facts[-1][1] + 3600, False)
        dmg_by_s = collections.defaultdict(list)          # whole second -> [(t, serial, amount)]
        for d in sc.dmg:
            dmg_by_s[int(d[0])].append(d)
        pos_i, me_pos = 0, sorted(sc.me_pos)
        stamps = [p[0] for p in me_pos]

        def here_at(t):
            """Our cell at `t` (the last position before it), None outside the instance."""
            i = bisect.bisect_right(stamps, t) - 1
            if i < 0:
                return None
            fr = wl.to_frame(me_pos[i][1], me_pos[i][2])
            return (fr[1] // cell, fr[2] // cell) if fr and fr[0] == instance else None
        deaths = sorted([f[1] for f in facts if f[0] == "death"])
        ress = sorted([f[1] for f in facts if f[0] == "res"])
        for s in sessions:
            if s["instance"] != instance or s["end"] is None:
                continue
            runner = ws.runner_at(tasks, (s["start"] + s["end"]) / 2)
            if who == "runner" and not runner or who == "manual" and runner:
                continue
            attributed = ws._attribute(s)
            pay = {}                                      # serial -> points
            for sco, how, kind in attributed:
                if how == "gift":
                    totals["gift_points"] += sco[2]
                    continue
                # the creature that died nearest the line, a paying kind before a brood that dies with its maker
                best = min(((kind_name(sc, ser) in wl.NO_SCORE, abs(t - sco[1]), ser) for t, ser in sc.kills
                            if abs(t - sco[1]) <= ws.KILL_DT and ser not in pay
                            and sc._noto.get(ser) not in ws.FRIENDLY), default=None)
                if best is not None:
                    pay[best[2]] = sco[2]
                else:
                    totals["unmatched_points"] += sco[2]
            sessions_used.append({"start": s["start"], "end": s["end"], "runner": runner,
                                  "points": sum(sc_[2] for sc_, how, _ in attributed)})
            t0, t1 = int(s["start"]), int(s["end"])
            engaged: dict = {}                            # serial -> last damage t
            for sec in range(t0, t1):
                totals["seconds"] += 1
                while pos_i + 1 < len(me_pos) and me_pos[pos_i + 1][0] <= sec + 0.5:
                    pos_i += 1
                here = None
                if me_pos and me_pos[pos_i][0] <= sec + 0.5:
                    fr = wl.to_frame(me_pos[pos_i][1], me_pos[pos_i][2])
                    if fr and fr[0] == instance:
                        here = (fr[1] // cell, fr[2] // cell)
                dead = any(d <= sec + 0.5 and not any(d < r <= sec + 0.5 for r in ress) for d in deaths
                           if s["start"] - 5 <= d <= sec + 0.5)
                if dead:
                    totals["dead_s"] += 1
                    continue
                if here is not None:
                    grid[here]["seconds"] += 1
                window = [d for k in range(sec - 2, sec + 3) for d in dmg_by_s.get(k, ())
                          if sec - FIGHT_WIN_S <= d[0] < sec + 1 + FIGHT_WIN_S]
                for d in dmg_by_s.get(sec, ()):
                    engaged[d[1]] = d[0]
                if window:
                    share = collections.Counter()
                    for _, ser, amt in window:
                        share[ser] += amt
                    tot = sum(share.values()) or 1
                    for ser, amt in share.items():
                        kinds[kind_name(sc, ser)]["fight_s"] += amt / tot
                    totals["fight_s"] += 1
                    if here is not None:
                        grid[here]["fight_s"] += 1
                    continue
                live = [ser for ser, lt in engaged.items() if sec - lt <= ENGAGED_S
                        and ((sc.mobs.get(ser) or {}).get("death") or 1e18) > sec]
                if live:
                    for ser in live:
                        m = sc.mobs.get(ser) or {}
                        k = kinds[kind_name(sc, ser)]
                        k["wait_s"] += 1 / len(live)
                        if any(h0 <= sec < (h1 or 1e18) for h0, h1 in m.get("hidden", ())):
                            k["hidden_s"] += 1 / len(live)
                    totals["wait_s"] += 1
                    continue
                totals["free_s"] += 1
            # per creature: kills, points, damage
            seen = {d[1] for d in sc.dmg if t0 <= d[0] <= t1}
            for ser in seen:
                k = kinds[kind_name(sc, ser)]
                m = sc.mobs.get(ser) or {}
                k["engaged"] += 1
                k["dmg"] += sum(d[2] for d in sc.dmg if d[1] == ser and t0 <= d[0] <= t1)
                if ser in pay:
                    k["kills"] += 1
                    k["points"] += pay[ser]
                    # where we stood at its death: the same place the seconds are counted by
                    c = here_at(m.get("death") or t1)
                    if c is not None:
                        grid[c]["points"] += pay[ser]
                        grid[c]["kills"] += 1
                elif m.get("death") and t0 <= m["death"] <= t1 + 5:
                    k["died_unpaid"] += 1
                else:
                    k["left_alive"] += 1
            for ser, pts in pay.items():
                if ser not in seen:                       # paid with no number of ours seen on it
                    k = kinds[kind_name(sc, ser)]
                    k["kills"] += 1
                    k["points"] += pts
                    k["no_dmg_seen"] += 1
                    totals["points_no_dmg"] += pts
                    c = here_at((sc.mobs.get(ser) or {}).get("death") or t1)
                    if c is not None:
                        grid[c]["points"] += pts
                        grid[c]["kills"] += 1
    return {"kinds": kinds, "grid": grid, "totals": totals, "sessions": sessions_used}


def report(res: dict, cell: int) -> str:
    T = res["totals"]
    pts = sum(k["points"] for k in res["kinds"].values())
    secs = T["seconds"]
    spent = sum(k["fight_s"] + k["wait_s"] for k in res["kinds"].values())
    lines = [f"{len(res['sessions'])} sessions, {secs / 60:.0f} min, {pts:,} kill points + {T['gift_points']:,} gift "
             f"points; {secs / max(1, pts + T['gift_points']) * 1000:.1f} s per 1,000 points overall, "
             f"{spent / max(1, pts) * 1000:.1f} s of fighting per 1,000 kill points",
             f"time: fight {T['fight_s'] / max(1, secs):.0%}, waiting on a creature {T['wait_s'] / max(1, secs):.0%}, "
             f"free (walks, loot, gifts) {T['free_s'] / max(1, secs):.0%}, dead {T['dead_s'] / max(1, secs):.0%}",
             "", "| kind | kills | engaged | paid nothing | points/kill | fight s/kill | wait s/kill (hidden) | "
             "s per 1,000 pts | pts per fight-min |", "|---|---|---|---|---|---|---|---|---|"]
    rows = []
    for name, k in res["kinds"].items():
        cost = k["fight_s"] + k["wait_s"]
        if cost < 5 and not k["kills"]:
            continue
        rows.append((cost / k["points"] * 1000 if k["points"] and cost >= 1 else math.inf, name, k, cost))
    rows.sort(key=lambda r: r[0])
    for spp, name, k, cost in rows:
        n = k["kills"] or k["engaged"] or 1            # a kind that never paid: its seconds per creature engaged
        ppm = f"{k['points'] / cost * 60:,.0f}" if cost >= 1 else "-"
        lines.append(f"| {name} | {k['kills']} | {k['engaged']} | {k['died_unpaid'] + k['left_alive']} | "
                     f"{k['points'] / n:,.0f} | {k['fight_s'] / n:.1f} | {k['wait_s'] / n:.1f} "
                     f"({k['hidden_s'] / n:.1f}) | {'-' if spp == math.inf else f'{spp:.1f}'} | "
                     f"{ppm} |")
    lines += ["", f"grid ({cell}x{cell} tiles, Normal frame), cells with 60+ s:", "",
              "| cell (x, y) | minutes | fight % | kills | points | s per 1,000 pts |", "|---|---|---|---|---|---|"]
    cells = sorted(((c, g) for c, g in res["grid"].items() if g["seconds"] >= 60),
                   key=lambda cg: cg[1]["seconds"] / max(1, cg[1]["points"]))
    for c, g in cells:
        lines.append(f"| {c[0] * cell}-{c[0] * cell + cell - 1}, {c[1] * cell}-{c[1] * cell + cell - 1} | "
                     f"{g['seconds'] / 60:.1f} | {g['fight_s'] / max(1, g['seconds']):.0%} | {g['kills']} | "
                     f"{g['points']:,} | {g['seconds'] / max(1, g['points']) * 1000:.1f} |")
    return "\n".join(lines)


def png(res: dict, cell: int, path: str) -> None:
    """Points per minute in each cell over the island's radar picture."""
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    import numpy as np
    import facet
    x0, y0, x1, y1 = wl.NORMAL_BOX
    w, h = x1 - x0, y1 - y0
    try:
        rgb = facet.MapRadar(0).rgb(x0, y0, x1, y1)
        bg = np.frombuffer(bytes(rgb), dtype=np.uint8).reshape(h, w, 3)
    except Exception:                                     # no install files: a blank background
        bg = np.zeros((h, w, 3), dtype=np.uint8)
    fig, axes = plt.subplots(1, 2, figsize=(16, 7))
    for ax, what, title in ((axes[0], "ppm", "points per minute spent there"),
                            (axes[1], "min", "minutes spent there (all sessions)")):
        ax.imshow(bg, extent=(x0, x1, y1, y0))
        vals = np.full(((h + cell - 1) // cell, (w + cell - 1) // cell), np.nan)
        for (cx, cy), g in res["grid"].items():
            i, j = cy - y0 // cell, cx - x0 // cell
            if 0 <= i < vals.shape[0] and 0 <= j < vals.shape[1] and g["seconds"] >= 30:
                vals[i, j] = g["points"] / (g["seconds"] / 60) if what == "ppm" else g["seconds"] / 60
        im = ax.imshow(vals, extent=(x0 // cell * cell, x0 // cell * cell + vals.shape[1] * cell,
                                     y0 // cell * cell + vals.shape[0] * cell, y0 // cell * cell),
                       alpha=0.6, cmap="viridis", interpolation="nearest")
        fig.colorbar(im, ax=ax, shrink=0.8)
        ax.set_title(title)
        ax.set_xlim(x0, x1)
        ax.set_ylim(y1, y0)
    fig.tight_layout()
    os.makedirs(os.path.dirname(os.path.abspath(path)), exist_ok=True)
    fig.savefig(path, dpi=90)


def main(argv=None) -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument("--logs", default=os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs"))
    ap.add_argument("--instance", default="normal", choices=("normal", "hard"))
    ap.add_argument("--who", default="all", choices=("all", "runner", "manual"))
    ap.add_argument("--cell", type=int, default=40)
    ap.add_argument("--png")
    ap.add_argument("--json")
    a = ap.parse_args(argv)
    scans = scan_all(a.logs)
    tasks = []
    for path in glob.glob(os.path.join(a.logs, "tasks", "hunt-2026121[89]-*.log")) \
            + glob.glob(os.path.join(a.logs, "tasks", "hunt-202612[23]*.log")):
        tk = ws.TaskLog(path)
        tk.update()
        if tk.winterlands:
            tasks.append(tk)
    res = analyse(scans, tasks, a.instance, a.who, a.cell)
    print(report(res, a.cell))
    if a.png:
        png(res, a.cell, a.png)
    if a.json:
        with open(a.json, "w") as f:
            json.dump({"kinds": res["kinds"], "grid": {f"{c[0]},{c[1]}": g for c, g in res["grid"].items()},
                       "totals": res["totals"], "sessions": res["sessions"]}, f)
    return 0


if __name__ == "__main__":
    sys.exit(main())
