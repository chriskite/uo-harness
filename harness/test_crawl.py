"""The dungeon crawl's geometry and efficiency model (harness/crawl.py), offline.

Two rooms side by side, a one-tile wall between them with a door at its far end: waypoint
coverage, areas and zones (depth bands, numbered from 1) must follow routes, never the straight
line through the wall. The model must shrink a single bad fight of a well-known creature away but
learn to avoid an unknown one we fled from; every zone is open from the start and one closes after
its survival leaves; the store prior joins loot gold to fights, reads pre-rename rows
(0-based `levels`) as zones from 1, keeps other dungeons' zone stats out and remembers when each
waypoint was last hunted; the next waypoint is the one hunted longest ago, skips closed zones,
depleted and dangerous areas, keeps within reach of the way out and heads back toward it from
beyond; the hunt loop's reach (--timeout) and its hunt home before a planned leave.

Run: python harness/test_crawl.py   (no network, < 1 s)
"""
import json
import os
import random
import sys
import tempfile
import time
import types

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import aggro  # noqa: E402
import crawl  # noqa: E402
import loop_hunt  # noqa: E402
import nav  # noqa: E402
from memory import Memory  # noqa: E402

FAILURES = []


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name}{'' if cond else ' ' + str(detail)}")
    if not cond:
        FAILURES.append(name)


def grid_floor(tiles, exit_tile):
    """A Floor over `tiles` with 8-way steps, diagonals only past two open corners."""
    tiles = set(tiles)
    adj = {}
    for x, y in tiles:
        ns = []
        for dx, dy in nav.DIR_DELTA:
            n = (x + dx, y + dy)
            if n in tiles and (dx == 0 or dy == 0 or ((x + dx, y) in tiles and (x, y + dy) in tiles)):
                ns.append(n)
        adj[(x, y)] = tuple(ns)
    return crawl.Floor(adj, exit_tile)


# room A x 0-9, room B x 11-20 (y 0-9); the wall x = 10 has its door at (10, 9)
ROOMS = {(x, y) for x in range(0, 21) for y in range(0, 10) if x != 10} | {(10, 9)}
EXIT = (9, 0)           # in room A, against the wall: room B is 2 tiles away in a straight line
TELE = [(5, 0)]


def test_geometry():
    print("== waypoints, areas, zones ==")
    floor = grid_floor(ROOMS, EXIT)
    wps = crawl.waypoints(floor, 4, TELE)
    far = max(min(floor.bfs(w).get(t, 1 << 30) for w in wps) for t in ROOMS
              if all(crawl.cheb(t, p) > crawl.TELEPORT_GAP for p in TELE))
    check("every tile (away from the teleporter) within 4 route steps of a waypoint", far <= 4, far)
    check("waypoints in both rooms", any(w[0] < 10 for w in wps) and any(w[0] > 10 for w in wps), wps)
    check("no waypoint within 2 tiles of the teleporter",
          all(crawl.cheb(w, p) > crawl.TELEPORT_GAP for w in wps for p in TELE), wps)
    check("the exit's straight-line neighbour across the wall is 20 route steps out (round by the door)",
          floor.dist_exit[(11, 0)] == 20, floor.dist_exit.get((11, 0)))
    own = crawl.cells(floor, wps)
    check("a tile across the wall belongs to a waypoint in its own room",
          wps[own[(11, 0)]][0] > 10 and wps[own[(9, 1)]][0] < 10, (wps[own[(11, 0)]], wps[own[(9, 1)]]))
    band = 10
    zs = {w: floor.dist_exit[w] // band + 1 for w in wps}
    check("zones by route: room B's waypoints are deeper than room A's (straight line: the other way round)",
          min(v for w, v in zs.items() if w[0] > 10) >= 2 and min(v for w, v in zs.items() if w[0] < 10) == 1, zs)

    mem = nav.WalkMemory()
    for t in ROOMS:
        for n in floor.adj[t]:
            mem.add_step(t, n)
    mem.add_step((30, 30), (31, 30))                 # somewhere else, not connected
    f2 = crawl.floor_from_memory(mem, EXIT, EXIT, TELE)
    check("walk-memory floor: the connected tiles minus the teleporter",
          len(f2) == len(ROOMS) - 1 and (5, 0) not in f2 and (30, 30) not in f2, len(f2))


def test_model():
    print("== efficiency model ==")
    bats = [{"name": "a mongbat", "fight_s": 40.0, "hits": 20, "outcome": "kill", "gold": 20} for _ in range(100)]
    m = crawl.Model(bats)
    m.add_fight("a mongbat", 300.0, 80, "kill")
    check("one bad fight of a well-known type doesn't make it avoided",
          m.avoid("a mongbat", 94, 0.5, 180) is None, m.estimate("a mongbat"))
    check("a type never fought isn't avoided (no evidence)", m.avoid("an ogre", 94, 0.5, 180) is None)
    m.add_fight("an ogre", None, 45, "fled")
    check("one fight we fled from an unknown type: avoided", m.avoid("ogre", 94, 0.5, 180) is not None,
          m.estimate("ogre"))
    for _ in range(3):
        m.add_fight("a troll", 50.0, 70, "kill")
    check("hits per fight against our max hits: avoided at 94 max hits, not at 200",
          m.avoid("troll", 94, 0.5, 180) is not None and m.avoid("troll", 200, 0.5, 180) is None,
          m.estimate("troll"))
    m.add_fight("a slime", 400.0, 0, "kill")
    m.add_fight("a slime", 400.0, 0, "kill")
    check("too slow to kill: avoided", "s per kill" in (m.avoid("slime", 94, 0.5, 180) or ""), m.estimate("slime"))
    e = m.estimate("mongbat")
    check("value per kill shrunk toward the pool", abs(e["value"] - 20) < 0.1, e)


def seek_state(mobs):
    """A state with Logan at (2, 5) in room A, 100 hits, and `mobs` {serial: (name, (x, y))}."""
    return {"world": {"self": {"hits_max": 100}, "labels": {},
                      "mobiles": {f"0x{s:08X}": {"x": x, "y": y, "graphic": 0x32, "notoriety": 3, "name": name}
                                  for s, (name, (x, y)) in mobs.items()}},
            "movement": {"self_serial": 1}}


def test_value_seek():
    print("== value a kill (VALUE_ITEMS): the items count beside the gold, the big drops pooled; the seek follows it ==")
    old = crawl.VALUE_ITEMS
    crawl.VALUE_ITEMS = True
    try:
        _value_seek()
    finally:
        crawl.VALUE_ITEMS = old


def _value_seek():
    fights = [{"name": "a ghoul", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 1000}] * 100 \
        + [{"name": "a wraith", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 400, "items_gp": 900.0}] * 100 \
        + [{"name": "a zombie", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 300}] * 99 \
        + [{"name": "a zombie", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 300, "items_gp": 400000.0,
            "big_gp": 400000.0}] \
        + [{"name": "a skeleton", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 300}] * 100
    m = crawl.Model(fights)
    g, w = m.estimate("ghoul"), m.estimate("wraith")
    check("a wraith's 400 gold and 900 gp of items a kill outweigh a ghoul's 1,000 gold", w["value"] > g["value"] + 250,
          (w["value"], g["value"]))
    check("a zombie's one 400,000 gp drop is pooled over every kill (1,000 a kill): the zombie is worth a skeleton",
          abs(m.estimate("zombie")["value"] - m.estimate("skeleton")["value"]) < 1e-6
          and m.estimate("skeleton")["value"] > 1250, (m.estimate("zombie")["value"], m.estimate("skeleton")["value"]))
    st = seek_state({0x100: ("a ghoul", (12, 5)), 0x101: ("a wraith", (19, 5))})
    hunt = FakeHunt(args())
    hunt.pos = lambda st: (2, 5)
    hunt.wanted = lambda world, key, mob: True
    found = {}
    for on in (False, True):
        crawl.VALUE_ITEMS = on
        c = make_crawl(crawl.Model(fights))
        c.h = hunt
        found[on] = c.seek(st, (2, 5))
    check("the seek walks past the nearer ghoul to the wraith by value a kill (gold coins alone: the ghoul)",
          found[True] is not None and found[True][1] == "wraith" and found[False] is not None
          and found[False][1] == "ghoul", found)
    crawl.VALUE_ITEMS = True
    hunt.theirs = {0x101}
    c = make_crawl(crawl.Model(fights))
    c.h = hunt
    theirs = c.seek(st, (2, 5))
    check("the wraith left to an ally or a hands-off player (HuntLoop.theirs) isn't sought: the ghoul is (live "
          "2026-12-21 16:07: back to the serpent just left to Lord Semtele)",
          theirs is not None and theirs[1] == "ghoul", theirs)


def test_rush():
    print("== hunting home with the pack full for gold (Crawl.rush, loop_hunt.HOME_WEIGHT_RUSH): no patrol toward a "
          "monster in view, its gold no longer fitting ==")
    # live hunt-20261219-144506-d5fc 15:13-15:15: hunting home at 425/450, two more kills, "no room for gold coin" on each
    fights = [{"name": "a ghoul", "fight_s": 30.0, "hits": 5, "outcome": "kill", "gold": 1000}] * 20
    st = seek_state({0x100: ("a ghoul", (12, 5))})
    hunt = FakeHunt(args())
    hunt.pos = lambda st: (2, 5)
    hunt.wanted = lambda world, key, mob: True
    hunt.attackers = lambda st: []
    hunt.leave_reason = lambda st: None
    hunt.pick_target = lambda st: None
    c = make_crawl(crawl.Model(fights))
    c.h = hunt
    normal = c.interrupt(st)
    c.seek_t, c.rush = -1e9, True
    rushed = c.interrupt(st)
    check("a ghoul in view 10 off: the patrol stops for it; rushing home, it walks on",
          normal is not None and "ghoul in view" in normal and rushed is None, (normal, rushed))


def test_look_on():
    print("== a waypoint looked at from 7 tiles with nothing in view (crawl.LOOK_ON): passed without a stand, on to the "
          "next leg; one in view keeps the stand ==")
    # run review hunt-20261219-161551-c22a finding 1: Aegis 3, 32 "stopped (looked at it from 7 tiles)" a run, each then
    # ~2 s standing (the glance, --crawl-dwell 1.5 x 0.6-1.4) with nothing in view, beside 27 "area depleted" stands
    def run(on, ghoul=False, productive=False):
        c = make_crawl(crawl.Model())
        hunt = FakeHunt(args())
        far = next(i for i, w in enumerate(c.wps) if (w[0] - 7, w[1]) in c.floor.adj)
        here = (c.wps[far][0] - 7, c.wps[far][1])                # on the floor, 7 off it
        doings = []
        hunt.pos = lambda st: here
        hunt.mover.locked_doors = []
        hunt.doing = lambda kind, text, at=None: doings.append(text)
        hunt.patrol_hold = lambda st: "held here"               # the walk itself isn't under test: stop at it
        hunt.pets_busy = lambda st: "fighting"
        hunt.totals = {"kills": 0}
        mobs = [{"serial": 0x100, "kind": "ghoul", "pos": (here[0], here[1] + 7, 0), "war": False, "never": False}] \
            if ghoul else []
        view = types.SimpleNamespace(mobs=mobs, pos=(*here, 0),
                                     we_see=lambda m, tile, r: crawl.cheb(m["pos"], tile) <= r)
        hunt.team = types.SimpleNamespace(view=lambda st: view)
        c.h = hunt
        c.in_sight = lambda st, i: True
        c.seek = lambda st, pos: None
        c.shot_tiles = lambda st: (set(), [], [])
        c.kept_tiles = lambda st: (set(), [])
        c.passed_near = lambda st, pos, now: []
        c.left_behind = lambda pos, w, near: None
        c.wp, c.looked, c.leg_t = far, far, time.monotonic() - 10
        if productive:
            c.target_t[far] = time.monotonic() - 1                 # a kill there 1 s ago: the 90 s wait for more
        old = crawl.LOOK_ON
        try:
            crawl.LOOK_ON = on
            c.idle({})
        finally:
            crawl.LOOK_ON = old
        stood = any(t.startswith("Hunting for") for t in doings)
        return stood, c.wp, far, c.depleted.get(far) is not None

    stood, wp, far, _ = run(True)
    check("looked at from 7 tiles, nothing in view: no stand, a next waypoint chosen", not stood and wp not in (None, far),
          (stood, wp, far))
    stood, wp, far, depleted = run(True, productive=True)
    check("...a kill there 1 s ago: no wait for more either, the area depleted and on", not stood and wp != far
          and depleted, (stood, wp, far, depleted))
    stood, wp, far, _ = run(True, ghoul=True)
    check("...a ghoul in our sight 7 off: the glance as before", stood and wp == far, (stood, wp, far))
    stood, wp, far, _ = run(False)
    check("LOOK_ON off: the glance as before", stood and wp == far, (stood, wp, far))


def test_kill_cost():
    print("== the cost of a kill (KILL_COST): the heal potions for its hits lost, the types in our deaths avoided ==")
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    mem = Memory(db)
    t = time.time() - 86400
    for i in range(100):
        for name in ("a lich", "a ghoul"):
            mem.job_event("hunt", "kill", {"serial": f"0x{i:08X}", "name": name}, x=9, y=0)
    for k, name in enumerate(("a lich", "a lich", "a ghoul")):          # PK death aside: the lich 2 of 2, the ghoul 1
        mem.con.execute("INSERT INTO job_events(t, job, kind, x, y, data) VALUES(?, 'hunt', 'death', 9, 0, ?)",
                        (t + k * 3600, json.dumps({"cause": "mob", "attackers": [name]})))
    mem.con.execute("INSERT INTO job_events(t, job, kind, x, y, data) VALUES(?, 'hunt', 'death', 9, 0, ?)",
                    (t + 5 * 3600, json.dumps({"cause": "pk", "attackers": ["a ghoul"]})))
    mem.con.execute("INSERT INTO job_events(t, job, kind, x, y, data) VALUES(?, 'hunt', 'death', 900, 0, ?)",
                    (t + 6 * 3600, json.dumps({"cause": "mob", "attackers": ["a ghoul"]})))     # another place
    mem.con.commit()
    d = crawl.death_avoid(mem.con, (9, 0))
    check("the lich (2 of our 3 deaths here, 2 % a kill against 1.5 %) is listed; the ghoul (1 here, a PK death and "
          "one elsewhere not counted) isn't", set(d) == {"lich"}, d)
    old = crawl.KILL_COST
    try:
        crawl.KILL_COST = True
        m = crawl.load_prior(mem.con, (9, 0))
        on = m.avoid("a lich", 100, 0.5, 180), m.avoid("a ghoul", 100, 0.5, 180)
        crawl.KILL_COST = False
        off = crawl.load_prior(mem.con, (9, 0)).avoid("a lich", 100, 0.5, 180)
    finally:
        crawl.KILL_COST = old
        mem.close()
    check("KILL_COST on: the lich avoided, the ghoul not; off: neither", on[0] and on[1] is None and off is None,
          (on, off))
    m = crawl.Model([{"name": "a troll", "fight_s": 30.0, "hits": 55, "outcome": "kill", "gold": 500}] * 50)
    check("a kill costing 55 hits: two heal potions' worth (20 gp) off its value", abs(m.estimate("troll")["cost"] - 20.0)
          < 1e-6, m.estimate("troll"))


class FakeHunt:
    def __init__(self, args):
        self.args = args
        self.spot = EXIT
        self.memory = types.SimpleNamespace(job_event=lambda *a, **k: None)
        self.human = types.SimpleNamespace(rng=random.Random(1))
        self.mover = types.SimpleNamespace(danger={}, replan_requested=False)
        self.patrolling = False
        self.dead = set()


def args(**kw):
    a = dict(pull_range=4, crawl_dwell=6.0, crawl_depleted_s=90.0, crawl_max_leaves=2,
             crawl_max_hits=0.5, crawl_max_fight_s=180.0, target_name="", crawl_loop=False, leave_gate=None,
             leave_via=None, crawl_avoid=None)
    a.update(kw)
    return types.SimpleNamespace(**a)


def make_crawl(model, **kw):
    c = crawl.Crawl(FakeHunt(args(**kw)), model)
    c.floor = grid_floor(ROOMS, EXIT)
    c.wps = crawl.waypoints(c.floor, 4, TELE)
    c.cell_of = crawl.cells(c.floor, c.wps)
    c.zone = [c.floor.dist_exit[w] // 10 + 1 for w in c.wps]
    c.dist_out = dict(c.floor.dist_exit)
    return c


def test_locked_door():
    print("== a locked cell door (Mover.locked_doors): the waypoints behind it dropped, areas and zones rebuilt ==")
    # live 2026-12-18 21:06-21:29 Time Dungeon 1 (hunt-20261218-212553-f4fb): the patrol to the waypoint (7338, 1164)
    # in a cell, through its door (7338, 1166) that still denied the step after opening it, every 10 min
    hall = {(x, y) for x in range(7334, 7350) for y in range(1167, 1176)}
    cell = {(x, y) for x in range(7336, 7341) for y in range(1162, 1166)}
    exit_tile = (7348, 1175)
    c = crawl.Crawl(FakeHunt(args()), crawl.Model())
    c.h.spot = exit_tile
    c.h.mover.locked_doors = []
    c.floor = grid_floor(hall | cell | {(7338, 1166)}, exit_tile)
    c.wps = crawl.waypoints(c.floor, 4, ())
    c.cell_of = crawl.cells(c.floor, c.wps)
    c.zone = [c.floor.dist_exit[w] // crawl.ZONE_BAND + 1 for w in c.wps]
    c.dist_out = dict(c.floor.dist_exit)
    before = list(c.wps)
    inside = [w for w in before if w in cell]
    outside = [w for w in before if w not in cell]
    now = time.monotonic()
    last = {w: now - i for i, w in enumerate(before)}
    c.visited = {i: last[w] for i, w in enumerate(before)}
    c.wp = before.index(outside[-1])
    c.lock_doors()
    check("nothing locked: nothing dropped", c.wps == before, c.wps)
    c.h.mover.locked_doors.append(((7338, 1166), frozenset({(7338, 1166)})))
    c.lock_doors()
    check("the cell's waypoints are gone, the hall's kept (with their last visits and the one we head to)",
          inside and c.wps == outside and c.wps[c.wp] == outside[-1]
          and all(c.visited[i] == last[w] for i, w in enumerate(c.wps)), (inside, c.wps))
    check("the door and the cell left the floor; every area and zone is the hall's",
          not (cell | {(7338, 1166)}) & c.floor.adj.keys() and set(c.cell_of) == hall
          and len(c.zone) == len(c.wps) and set(c.dist_out) == hall, sorted(set(c.cell_of) - hall)[:5])
    n = len(c.wps)
    c.lock_doors()
    check("the same door twice: nothing more", len(c.wps) == n)


def test_behind_boxes():
    print("== a --crawl-avoid room in the only way to another: the waypoints beyond it go too ==")
    near = {(x, y) for x in range(0, 12) for y in range(0, 6)}
    room = {(x, y) for x in range(12, 20) for y in range(0, 6)}
    far = {(x, y) for x in range(20, 32) for y in range(0, 6)}
    box = [(12, 0, 19, 5)]
    floor = grid_floor(near | room | far, (0, 0))
    wps = [w for w in crawl.waypoints(floor, 4, ()) if w not in room]
    got = crawl.behind_boxes(floor, wps, box)
    check("the far room's dropped, the near one's kept", got and set(got) == {w for w in wps if w in far}, got)
    way_round = {(x, 7) for x in range(0, 32)} | {(0, 6), (31, 6)}
    floor = grid_floor(near | room | far | way_round, (0, 0))
    check("a way round the box: none", crawl.behind_boxes(floor, wps, box) == [], crawl.behind_boxes(floor, wps, box))
    floor = grid_floor(near | room | far, (15, 2))
    check("the way out in the box (the Winterlands' station): none", crawl.behind_boxes(floor, wps, box) == [], "")


def test_zones():
    print("== zones: every one open, closed by its survival leaves ==")
    c = make_crawl(crawl.Model(), crawl_max_hits=5.0)          # hits lost alone never make a type avoided here
    c.model.add_zone(1, s=700.0, hits=7000)                    # 600 hits lost a minute by the arrival
    here = c.wps[0]
    now = time.monotonic()
    for i, z in enumerate(c.zone):
        if z == 1:
            c.visited[i] = now
    picks = {c.zone[c.choose(here)] for _ in range(20)}
    check("no time in any zone and zone 1 costly: the waypoints of the deeper zones are chosen all the same",
          picks and min(picks) >= 2, picks)
    deep = max(c.zone)
    z2 = next(w for w, z in zip(c.wps, c.zone) if z == 2)
    c.on_leave(z2, True)
    one = set(c.closed)
    c.on_leave(z2, False)
    c.on_leave(z2, True)
    picks = {c.zone[i] for i in (c.choose(here) for _ in range(40)) if i is not None}
    check("two survival leaves from zone 2 (a planned one between doesn't count): it is closed, the zones behind "
          "it stay open",
          not one and c.closed == {2} and 2 not in picks and (deep == 2 or deep in picks), (one, c.closed, picks))
    c.on_leave(here, True)
    c.on_leave(here, True)
    check("the arrival's zone never closes", 1 not in c.closed, c.closed)


def test_choose():
    print("== next waypoint ==")
    c = make_crawl(crawl.Model())
    a_side = [i for i, w in enumerate(c.wps) if w[0] < 10]
    here = c.wps[a_side[0]]
    now = time.monotonic()
    for i in a_side:
        if c.zone[i] == 1 and i != c.cell_of[here]:
            c.depleted[i] = now + 100
    nxt = c.choose(here)
    check("depleted areas skipped", nxt is not None and c.depleted.get(nxt, 0) <= now, nxt)
    deep = [i for i in range(len(c.wps)) if c.zone[i] >= 2]
    c.danger[1] = (c.wps[deep[0]], now, "troll", crawl.AVOID_R)
    picks = {c.choose(here) for _ in range(20)}
    check("an avoided creature's area is skipped", deep[0] not in picks, picks)
    c2 = make_crawl(crawl.Model())
    i0, i1 = [i for i in range(len(c2.wps)) if i != c2.cell_of[here]][:2]
    for i in range(len(c2.wps)):
        c2.visited[i] = now
    c2.visited.pop(i1)
    picks = [c2.choose(here) for _ in range(20)]
    check("the stalest area wins over freshly visited ones", picks.count(i1) == 20, picks)
    c2.crowd_t[i1] = now
    c2.visited[i0] = now - 300
    picks = [c2.choose(here) for _ in range(20)]
    check("players or pets seen there: a crowded area loses to a less stale empty one", i1 not in picks, picks)


def test_hunted():
    print("== hunted longest ago, earlier runs included ==")
    wall = time.time()
    probe = make_crawl(crawl.Model())
    here = probe.wps[0]
    others = [i for i in range(len(probe.wps)) if i != probe.cell_of[here]]
    far = max(others, key=lambda i: probe.floor.bfs(here)[probe.wps[i]])        # the farthest by route
    near = min(others, key=lambda i: probe.floor.bfs(here)[probe.wps[i]])
    hunted = {w: wall - 1200.0 for w in probe.wps}                              # every one 20 min ago ...
    hunted[probe.wps[far]] = wall - 3 * 3600.0                                  # ... the farthest three hours ago
    c = make_crawl(crawl.Model(hunted=hunted))
    c.seed_hunted()
    picks = [c.choose(here) for _ in range(20)]
    check("the store's visits count: the waypoint hunted three hours ago, the farthest of all, before every one "
          "hunted 20 minutes ago (before: staleness capped at 10 min, so the nearest)", picks.count(far) == 20,
          (far, picks))
    del hunted[probe.wps[near]]
    c = make_crawl(crawl.Model(hunted=hunted))
    c.seed_hunted()
    picks = [c.choose(here) for _ in range(20)]
    check("one never hunted comes before it", picks.count(near) == 20, (near, picks))
    c.visited[near] = time.monotonic()
    c.seen.add(near)
    row = c.summary()
    key = f"{c.wps[near][0]},{c.wps[near][1]}"
    check("the visit row's `hunted` holds the waypoints hunted this visit with their wall-clock times, once",
          list(row["hunted"]) == [key] and abs(row["hunted"][key] - time.time()) < 5 and c.summary()["hunted"] == {},
          row["hunted"])


def test_reach():
    print("== reach: within `bound` of the way out; from beyond it, back toward it ==")
    c = make_crawl(crawl.Model())
    here = c.wps[0]
    out = [c.dist_out[w] for w in c.wps]
    c.bound = sorted(out)[len(out) // 2]
    picks = {c.choose(here) for _ in range(40)}
    check("no waypoint farther from the way out than the bound is chosen, the stalest of all included",
          picks and all(out[i] <= c.bound for i in picks), (c.bound, sorted(out[i] for i in picks)))
    deep = max(range(len(c.wps)), key=lambda i: out[i])
    start = c.wps[deep]
    c.bound = out[deep] - 1
    dist = c.floor.bfs(start)
    nearer = [i for i in range(len(c.wps)) if out[i] < out[deep]]
    now = time.monotonic()
    for i in nearer:
        c.depleted[i] = now + 100
        c.visited[i] = now
    stride = [i for i in nearer if dist[c.wps[i]] <= crawl.HOME_STRIDE]
    best = min(out[i] for i in stride)
    picks = [c.choose(start) for _ in range(20)]
    check("standing beyond the bound: of the waypoints nearer the way out within HOME_STRIDE route steps the one "
          "nearest it, depleted and just visited or not",
          stride and all(i in stride and out[i] == best for i in picks), (best, [(i, out[i]) for i in picks]))
    c.bound = None
    old = crawl.HOME_STRIDE
    crawl.HOME_STRIDE = 0
    try:
        c.bound = out[deep] - 1
        hop = min(nearer, key=lambda i: dist[c.wps[i]])
        picks = [c.choose(start) for _ in range(20)]
    finally:
        crawl.HOME_STRIDE = old
    check("...none within the stride: the nearest by route of those nearer the way out (within the choice's noise)",
          all(i in nearer and dist[c.wps[i]] <= dist[c.wps[hop]] * 1.36 for i in picks), (hop, picks))
    c.bound = None
    c.boxes = [(11, 0, 20, 9)]                       # room B
    st = {"world": {"labels": {}, "self": {"hits_max": 100}}}
    check("a monster standing in a --crawl-avoid box isn't pulled; one outside it is",
          c.avoid(st, "0x1", {"x": 15, "y": 5, "name": "a mongbat"})
          and not c.avoid(st, "0x2", {"x": 5, "y": 5, "name": "a mongbat"}))


class FakeLoop:
    """What HuntLoop.hunt_home and out_bound read."""
    hunt_home = loop_hunt.HuntLoop.hunt_home
    out_bound = loop_hunt.HuntLoop.out_bound
    walks_out = loop_hunt.HuntLoop.walks_out

    def __init__(self, steps, timeout=0.0, leave_recall=None, leave_gates=((1, 1),)):
        self.steps = steps
        self.crawl = types.SimpleNamespace(floor=object(), nothing_t=None, route_steps=lambda pos: self.steps)
        self.args = types.SimpleNamespace(timeout=timeout, leave_recall=leave_recall)
        self.leave_gates = list(leave_gates)
        self.home_since, self.home_steps, self.home_over = None, None, False
        self.t0 = time.monotonic()
        self.counted = []

    def pos(self, st):
        return (0, 0, 0)

    def count(self, key):
        self.counted.append(key)


def test_hunt_home():
    print("== the hunt loop: hunting home before a planned leave; a timed run's reach ==")
    lp = FakeLoop(steps=200)
    far = lp.hunt_home(None, "taking the loot home")
    lp.steps = 150
    b1 = lp.out_bound(None)
    lp.steps = 170                                   # a fight took us back a little
    b2 = lp.out_bound(None)
    check("a planned leave due 200 route steps from the way out: the hunt goes on, the patrol only to waypoints "
          "nearer it than we have stood (bound 149, also once back at 170)",
          far and lp.counted == ["hunts_home"] and (b1, b2) == (149, 149), (far, b1, b2))
    lp.steps = crawl.HOME_R
    done = lp.hunt_home(None, "taking the loot home")
    lp.steps = 90
    again = lp.hunt_home(None, "taking the loot home")
    check("inside HOME_R the leave starts, and a fight that takes us out again doesn't start it over this visit",
          not done and not again and lp.home_over and lp.out_bound(None) is None, (done, again))
    near = FakeLoop(steps=crawl.HOME_R)
    check("due inside HOME_R: the leave at once, as before", not near.hunt_home(None, "done")
          and near.home_since is None and not near.counted)
    lp = FakeLoop(steps=200)
    lp.hunt_home(None, "done")
    lp.crawl.nothing_t = time.monotonic() - loop_hunt.HOME_STALL_S - 1
    stalled = lp.hunt_home(None, "done")
    lp = FakeLoop(steps=200)
    lp.hunt_home(None, "done")
    lp.home_since -= loop_hunt.HOME_MAX_S + 1
    check("nothing nearer the way out to patrol to for HOME_STALL_S, or HOME_MAX_S of it: the leave from here",
          not stalled and not lp.hunt_home(None, "done"))
    # a walk on from waypoint to waypoint (Crawl.chain) never comes back to the tick (live hunt-20261224-132939-b452
    # 14:07:37: a lap of 15 waypoints from 10 tiles off the exit teleporter): the walk's own stop looks too
    lp = FakeLoop(steps=200)
    lp.hunt_home(None, "done")
    lp.scan_events, lp.lag_watch, lp.team = (lambda st: None), (lambda st: False), None
    lp.args.winterlands, lp.soul_corpse, lp.crawl.interrupt = None, (lambda st: None), (lambda st: None)
    lp.steps = 160
    on, bound = loop_hunt.HuntLoop.patrol_stop(lp, None), lp.crawl.bound
    lp.steps = crawl.HOME_R
    stop = loop_hunt.HuntLoop.patrol_stop(lp, None)
    check("hunting home, a patrol walk: 160 steps off it goes on, its reach nearer (159); inside HOME_R it stops",
          on is None and bound == 159 and stop is not None and "hunting home" in stop, (on, bound, stop))
    # the loot's reason lapsing on the hunt home (GOLD_ROOM_HOME_KILLS: the kills kept for the way home shrink as it
    # nears): the hunt home still ends inside HOME_R with that reason (simulator 2026-12-19: three of 64 runs stood near
    # the way out to --timeout, hunt_home never asked again)
    lp = FakeLoop(steps=200)
    lp.home_reason = None
    why = ("taking the loot home: room for 60 stones of gold, under one kill's here and ~1.6 more", "return")
    reasons = [why]
    lp.return_reason = lambda st: reasons.pop(0) if reasons else None
    loot_home = getattr(loop_hunt.HuntLoop, "loot_home", None)
    first = loot_home(lp, None) if loot_home else "missing"
    lp.steps = crawl.HOME_R - 10
    leave = loot_home(lp, None) if loot_home else "missing"
    check("hunting home for the loot, its reason lapsed: inside HOME_R the leave goes with that reason, not a wait "
          "to --timeout", first is None and leave == why and lp.home_over, (first, leave))
    # live hunt-20261225-153133-56f1 finding 2: 15:57:36 the way home empty, 128/450 stones 120 steps from the way out
    def turned(kills, w):
        lp = FakeLoop(steps=200)
        lp.home_reason, lp.home_turned, lp.gold_room = why, False, 33
        lp.return_reason = lambda st: None
        lp.home_again = types.MethodType(loop_hunt.HuntLoop.home_again, lp)
        was, loop_hunt.HOME_AGAIN_KILLS = loop_hunt.HOME_AGAIN_KILLS, kills
        try:
            out = []
            for _ in range(2):                       # two hunts home in the visit
                lp.hunt_home(None, why[0])
                lp.home_reason, lp.steps = why, crawl.HOME_R
                out.append(loot_home(lp, {"world": {"self": {"weight": w, "stats": {"weight_max": 450}}}}))
                lp.steps = 200
            return out, lp.counted.count("home_again")
        finally:
            loop_hunt.HOME_AGAIN_KILLS = was
    got = turned(3, 128), turned(3, 390), turned(0, 128)
    check("its reason lapsed at 128/450 stones: the hunt goes on, once a visit; at 390, or with HOME_AGAIN_KILLS 0: the "
          "leave", got[0] == ([None, why], 1) and got[1][0][0] == got[2][0][0] == why
          and got[1][1] == got[2][1] == 0, got)
    recall = FakeLoop(steps=200, leave_recall=0x4001, leave_gates=())
    check("a leave by recall from where we stand walks nowhere: no hunting home, no bound",
          not recall.hunt_home(None, "done") and recall.out_bound(None) is None)
    timed = FakeLoop(steps=10, timeout=1800.0)
    b0 = timed.out_bound(None)
    timed.t0 -= 1200.0                               # 10 minutes left
    b10 = timed.out_bound(None)
    timed.t0 -= 590.0                                # 10 seconds left
    check("--timeout 1800: the reach is what the time left covers at HOME_S_PER_STEP a step (450, then 150), never "
          "under HOME_R", abs(b0 - 1800 / crawl.HOME_S_PER_STEP) <= 1 and abs(b10 - 600 / crawl.HOME_S_PER_STEP) <= 1
          and timed.out_bound(None) == crawl.HOME_R, (b0, b10))


def test_consort_spot():
    print("== a waypoint within aggro.STEALTH_CLOSED_R + 1 of a live vampiric consort's spawn spot isn't patrolled to ==")
    # user 2026-10-31 after the Maus 3 death at 11:57: "I'm not going to stand unguarded near where the vampiric consort
    # spawns"; the patrol stops a tile off its waypoint with the pets behind
    c = make_crawl(crawl.Model())
    here = c.wps[0]
    spot = c.wps[-1]
    live = {spot: True}
    c.h.team = types.SimpleNamespace(backspawn={spot: "vampiric consort", (900, 900): "shade wolf"},
                                     spot_live=lambda s: live[tuple(s)] if tuple(s) in live else True)
    near = {i for i, w in enumerate(c.wps) if max(abs(w[0] - spot[0]), abs(w[1] - spot[1]))
            <= aggro.STEALTH_CLOSED_R + 1}
    picks = {c.choose(here) for _ in range(30)}
    closed = all(c.dangerous(i) for i in near)
    live[spot] = False
    opened = not any(c.closed_wp(c.wps[i]) for i in near)
    check("none of its waypoints chosen while live; open again once it isn't (a death seen there)",
          near and not near & picks and closed and opened,
          (sorted(near), sorted(i for i in picks if i is not None), closed, opened))


def test_loop():
    print("== --crawl-loop: every zone, round the floor ==")
    c = make_crawl(crawl.Model(), crawl_loop=True)
    c.order = crawl.tour(c.floor, c.wps)
    check("the tour holds every waypoint once, from the one nearest the exit",
          sorted(c.order) == list(range(len(c.wps)))
          and c.floor.dist_exit[c.wps[c.order[0]]] == min(c.floor.dist_exit[w] for w in c.wps), c.order)
    pos, seen = EXIT, []
    for _ in range(len(c.wps)):
        i = c.choose(pos)
        seen.append(i)
        pos = c.wps[i]
    check("with no zone data at all, one round reaches every waypoint (the far room's zones too)",
          sorted(seen) == list(range(len(c.wps))) and max(c.zone[i] for i in seen) == max(c.zone), (seen, c.zone))
    now = time.monotonic()
    nxt = c.order[(c.order.index(seen[-1]) + 1) % len(c.order)]
    c.depleted[nxt] = now + 100
    i = c.choose(pos)
    check("an area cleared lately is passed over for the one after it", i is not None and i != nxt
          and i == c.order[(c.order.index(nxt) + 1) % len(c.order)], (i, nxt))


def test_prior():
    print("== store prior ==")
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    mem = Memory(db)
    for i in range(4):
        s = f"0x00{i:06X}"
        mem.job_event("hunt", "fight", {"serial": s, "name": "a mongbat", "fight_s": 30.0, "hits_lost": 10,
                                        "outcome": "kill"})
        if i < 2:
            mem.job_event("hunt", "loot", {"mob": s, "name": "a mongbat", "gold": 40})
    mem.price_record("loot:citrine", 20.0, "test")
    mem.price_record("loot:research materials", 25000.0, "test")
    for i, items in enumerate(([{"serial": "0x40000001", "graphic": "0x0F15", "amount": 5, "name": "citrine : 5"}],
                               [{"serial": "0x40000002", "graphic": "0x5F72", "amount": 1}])):
        s = f"0x01{i:06X}"
        mem.job_event("hunt", "fight", {"serial": s, "name": "a lich", "fight_s": 30.0, "hits_lost": 10,
                                        "outcome": "kill"})
        mem.job_event("hunt", "loot", {"mob": s, "name": "a lich", "gold": 100, "items": items})
    # the older loot events' items carry no name: the client's came in a `names` event
    mem.con.execute("INSERT INTO events(session, seq, t, origin, ev, data) VALUES(1, 1, ?, 'proxy', 'names', ?)",
                    (time.time(), json.dumps({"ev": "names", "entries": [{"serial": 0x40000002,
                                                                           "name": "research materials"}]})))
    mem.con.commit()
    mem.job_event("hunt", "fight", {"serial": "0x00FF0000", "name": "an ogre", "fight_s": 12.0,
                                    "hits_lost": 50, "outcome": "fled"})
    t = time.time() - 3600
    mem.episode("hunt", {"t_start": t, "t_end": t + 600, "gold": 100, "hits_lost": 200,
                         "crawl": {"spot": [9, 0], "levels": {"0": {"s": 600.0, "hits": 30, "gold": 50,
                                                                     "kills": 2, "leaves": 0}},
                                   "hunted": {"3,4": t + 100, "15,5": t + 500}}})
    mem.episode("hunt", {"t_start": t + 700, "t_end": t + 1300, "gold": 0, "hits_lost": 0,
                         "crawl": {"spot": [120, 1], "zones": {"1": {"s": 900.0, "hits": 900}},
                                   "hunted": {"3,4": t + 1000, "118,2": t + 1000}}})
    mem.episode("hunt", {"t_start": t + 1400, "t_end": t + 1400, "gold": 0, "hits_lost": 0,
                         "crawl": {"spot": [9, 0], "floor": 1, "zones": {"2": {"s": 120.0, "hits": 6}},
                                   "hunted": {"3,4": t + 1400}}})
    old = crawl.VALUE_ITEMS
    crawl.VALUE_ITEMS = True
    try:
        m = crawl.load_prior(mem.con, (9, 0))
    finally:
        crawl.VALUE_ITEMS = old
    e = m.estimate("mongbat")
    pool = (40 + 40 + 200 + 100) / 6
    check("gold joined by mob serial; kills without a loot count 0 gold (shrunk toward the pool, the big drops a kill "
          "added)", m.value["mongbat"] == [40, 40, 0, 0]
          and abs(e["value"] - ((2 * pool + 80) / 6 + 25000 / 6)) < 1e-6, (m.value["mongbat"], e))
    check("items priced by their own name or the store's names event: the lich's citrines a kill, its research "
          "materials pooled as a big drop", m.value["lich"] == [200, 100] and m.big_gp == 25000.0, (m.value["lich"],
                                                                                                    m.big_gp))
    check("the fled ogre is avoided from the start of the next run", m.avoid("ogre", 94, 0.5, 180) is not None)
    check("zone stats from earlier crawls from starts within 80 tiles only; a pre-rename row's level 0 is zone 1",
          m.zones[1]["s"] == 600.0 and m.zones[1]["hits"] == 30 and m.zones[2]["s"] == 120.0
          and 0 not in m.zones, {k: dict(v) for k, v in m.zones.items()})
    near = crawl.load_prior(mem.con, (15, 0))
    check("a start 6 tiles off is the same floor (live: the Mausoleum arrival varies by a few tiles)",
          dict(near.zones[1]) == dict(m.zones[1]) and dict(near.zones[2]) == dict(m.zones[2]),
          {k: dict(v) for k, v in near.zones.items()})
    check("when each waypoint was last hunted: the latest of this floor's visits, another dungeon's left out",
          m.hunted == {(3, 4): t + 1400, (15, 5): t + 500}, m.hunted)
    mem.close()


def test_fights_from_events():
    print("== fights rebuilt from the event log ==")
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    mem = Memory(db)
    t = time.time() - 7200
    seq = iter(range(1, 1000))

    def ev(at, name, **data):
        mem.con.execute("INSERT INTO events(session, seq, t, origin, ev, data) VALUES(1, ?, ?, 'proxy', ?, ?)",
                        (next(seq), at, name, json.dumps({"ev": name, **data})))

    def intent(at, kind, serial, loop="hunt"):
        ev(at, "agent_intent", intent={"text": "x", "kind": kind, "loop": loop, "target": [1, 2],
                                       "target_serial": f"0x{serial:08X}"})
    me, mob_a, mob_b, mob_c, mob_d = 0x1000, 0x2001, 0x2002, 0x2003, 0x2004
    mem.episode("hunt", {"t_start": t, "t_end": t + 1000})
    ev(t + 5, "swing", attacker=me, defender=mob_a)
    intent(t + 10, "fight", mob_a)                   # not an attack/cast: no start
    intent(t + 20, "attack", mob_a)                  # mob_a's start
    intent(t + 30, "cast", mob_a)                    # later: the first counts
    intent(t + 25, "attack", mob_b, loop="mine")     # another loop's
    intent(t + 40, "cast", mob_b)                    # mob_b's start
    intent(t + 300, "attack", mob_c)                 # after mob_c's kill: no start
    ev(t + 15, "speech_heard", serial=me, text="-50")    # before any start
    ev(t + 20, "speech_heard", serial=me, text="-3")     # at mob_a's start: counted
    ev(t + 45, "speech_heard", serial=me, text="-4")     # in both fights
    ev(t + 46, "speech_heard", serial=0x9999, text="-7")  # not on us
    ev(t + 47, "speech_heard", serial=me, text="-x")     # not a number
    ev(t + 60, "speech_heard", serial=me, text="-5")     # at mob_a's kill: counted
    ev(t + 70, "speech_heard", serial=me, text="-6")     # mob_b's only
    ev(t + 150, "speech_heard", serial=me, text="-100")  # between the fights
    ev(t + 90, "mobile_death", serial=mob_b, corpse=0x40000010)
    ev(t + 91, "mobile_death", serial=0x7777, corpse=0x40000011)
    ev(t + 95, "mobile_death", serial=mob_d, corpse=0x40000011)    # the corpse's newest death names it
    mem.con.commit()
    for at, mob in ((t + 60, mob_a), (t + 80, mob_b), (t + 200, mob_c), (t + 210, mob_d)):
        mem.con.execute("INSERT INTO job_events(t, job, kind, data) VALUES(?, 'hunt', 'kill', ?)",
                        (at, json.dumps({"serial": f"0x{mob:08X}", "name": f"mob {mob:X}"})))
    mem.con.commit()
    mem.job_event("hunt", "loot", {"mob": f"0x{mob_a:08X}", "gold": 40})
    mem.job_event("hunt", "loot", {"corpse": "0x40000010", "gold": 70})
    mem.job_event("hunt", "loot", {"corpse": "0x40000011", "gold": 90})
    got = crawl.fights_from_events(mem.con, crawl._hunt_windows(mem.con))
    want = [{"name": "mob 2001", "fight_s": 40.0, "hits": 3 + 4 + 5, "outcome": "kill", "gold": 40, "items_gp": 0.0,
             "big_gp": 0.0},
            {"name": "mob 2002", "fight_s": 40.0, "hits": 4 + 5 + 6, "outcome": "kill", "gold": 70, "items_gp": 0.0,
             "big_gp": 0.0},
            {"name": "mob 2003", "fight_s": None, "hits": 0, "outcome": "kill", "gold": 0, "items_gp": 0.0,
             "big_gp": 0.0},
            {"name": "mob 2004", "fight_s": None, "hits": 0, "outcome": "kill", "gold": 90, "items_gp": 0.0,
             "big_gp": 0.0}]
    check("a kill's fight from the event log: the first hunt attack/cast at it starts it, the '-N' on us from then "
          "to the kill its hits, the gold by mob or by the corpse's newest death (the store read only there)",
          [{**f, "fight_s": None if f["fight_s"] is None else round(f["fight_s"], 3)} for f in got] == want, got)
    mem.close()


def test_fights_reused_serial():
    print("== a rebuilt fight starts at the intents chained to its kill ==")
    db = os.path.join(tempfile.mkdtemp(), "harness.db")
    mem = Memory(db)
    t = time.time() - 30 * 86400
    seq = iter(range(1, 1000))

    def ev(at, name, **data):
        mem.con.execute("INSERT INTO events(session, seq, t, origin, ev, data) VALUES(1, ?, ?, 'proxy', ?, ?)",
                        (next(seq), at, name, json.dumps({"ev": name, **data})))

    def kill(at, serial):
        mem.con.execute("INSERT INTO job_events(t, job, kind, data) VALUES(?, 'hunt', 'kill', ?)",
                        (at, json.dumps({"serial": f"0x{serial:08X}", "name": "a pincer crab"})))
    me, mob, other, slow = 0x1000, 0x2001, 0x2002, 0x2003
    day, gap = 86400, crawl.FIGHT_GAP_S
    mem.episode("hunt", {"t_start": t, "t_end": t + 1000})
    mem.episode("hunt", {"t_start": t + 20 * day, "t_end": t + 20 * day + 3 * gap})
    ev(t + 5, "swing", attacker=me, defender=mob)
    for serial, at in ((mob, t + 100), (other, t + 100), (mob, t + 20 * day + 500), (slow, t + 20 * day + 1000),
                       (slow, t + 20 * day + 1000 + gap - 1), (slow, t + 20 * day + 1000 + 2 * gap - 2)):
        ev(at, "agent_intent", intent={"kind": "attack", "loop": "hunt", "target_serial": f"0x{serial:08X}"})
    for at in (t + 110, t + 10 * day, t + 20 * day + 510):
        ev(at, "speech_heard", serial=me, text="-10")
    mem.con.commit()
    kill(t + 20 * day + 520, mob)          # the serial's earlier monster was attacked 20 days before
    kill(t + 20 * day + 600, other)        # its only intent 20 days before
    kill(t + 20 * day + 1000 + 2 * gap, slow)    # intents each less than FIGHT_GAP_S after the one before
    mem.con.commit()
    got = [(f["fight_s"] if f["fight_s"] is None else round(f["fight_s"], 3), f["hits"])
           for f in crawl.fights_from_events(mem.con, crawl._hunt_windows(mem.con))]
    check("a reused serial's fight starts at the intent before its kill, not the earlier monster's 20 days before "
          "(none there: no start); a chain of intents under FIGHT_GAP_S apart is one fight",
          got == [(20.0, 10), (None, 0), (2 * gap, 0)], got)
    mem.close()


if __name__ == "__main__":
    test_geometry()
    test_model()
    test_value_seek()
    test_rush()
    test_look_on()
    test_kill_cost()
    test_zones()
    test_locked_door()
    test_behind_boxes()
    test_hunted()
    test_reach()
    test_hunt_home()
    test_choose()
    test_consort_spot()
    test_fights_from_events()
    test_fights_reused_serial()
    test_loop()
    test_prior()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILURES: {FAILURES}"))
    sys.exit(0 if not FAILURES else 1)
