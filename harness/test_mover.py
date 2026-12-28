"""Deterministic tests for agent_link.Mover human behaviour on a fake grid world.

The fake Link answers walk packets like the server (confirm or deny, turn
first when the facing changes) and exposes the state-port shape Mover reads.
Human profiles are overridden so the behaviour under test always fires.

Run: python harness/test_mover.py   (no network, ~1 s: the 'off' profile still paces steps, on a
virtual clock that skips each sleep instead of waiting it out)
"""
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import agent_link  # noqa: E402
import nav  # noqa: E402
from agent_link import Abort, Mover  # noqa: E402
from humanize import Human, PROFILES  # noqa: E402

FAILURES = []


class VirtualClock:
    """Sleeping skips ahead instead of blocking: while installed, time.sleep(s) returns at once and
    adds s to an offset that time.monotonic() and time.time() include, so every pacing gap, poll
    deadline and time window (step cadence, STATE_REUSE_S, SHOVE_RETRY_S, MOBILE_WAIT_S ...) sees
    the same elapsed time as a real run, compute time included. Patches the time module itself, so
    it covers humanize, agent_link, travel_guard, threats, memory and this file alike; the code under
    test runs on this one thread (no background threads sleep while it is installed)."""

    def __init__(self):
        self.skipped = 0.0
        self.saved = None

    def sleep(self, seconds):
        if seconds < 0:
            raise ValueError("sleep length must be non-negative")   # as time.sleep
        self.skipped += seconds

    def __enter__(self):
        self.saved = (time.sleep, time.monotonic, time.time)
        _, mono, wall = self.saved
        time.sleep = self.sleep
        time.monotonic = lambda: mono() + self.skipped
        time.time = lambda: wall() + self.skipped
        return self

    def __exit__(self, *exc):
        time.sleep, time.monotonic, time.time = self.saved
        return False


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name}{'' if cond else ' ' + detail}")
    if not cond:
        FAILURES.append(name)


class FakeLink:
    """A grid server: walls deny, doors deny until opened (0x12 0x58 next to them); a `locked`
    door answers the open request with 500024 + 1061637 and stays shut (live 2026-10-11 16:43:37).
    `fields`: {serial: (x, y, graphic)} spell fields on the ground (walls here)."""

    def __init__(self, start, facing, walls=(), doors=(), mobiles=(), can_shove=True, z=0, z_walk=None,
                 teleports=None, deny_teleports=None, gates=None, locked=(), fields=None):
        self.locked = {tuple(d) for d in locked}
        self.fields = dict(fields or {})
        # tile -> (gump serial, gump id, layout) a moongate there opens when stepped onto (sent
        # before the step's confirm, never closed by the server; captures 20260930_100200 ...)
        self.gates = dict(gates or {})
        self.gumps = {}                               # serial -> gump dict (state-port shape)
        self.replies = []                             # every 0xB1 the agent sent
        self.teleports = dict(teleports or {})   # tile -> where stepping onto it puts you
        # tile -> destination for teleporters that deny the step and move you a moment later
        # (the New Player Dungeon exit, live 2026-09-30): the jump shows from the second state poll
        self.deny_teleports = dict(deny_teleports or {})
        self.pending_jump, self.jump_armed = None, False
        self.here = list(start)
        self.facing = facing
        self.walls = set(walls)
        self.doors = {tuple(d): False for d in doors}
        self.mobiles = [list(m) for m in mobiles]     # [x, y, polls left before it walks off]
        self.polls = 0
        self.can_shove = can_shove                    # stamina sufficient for the server's shove rule
        self.shoved = []
        self.denies = []
        self.door_reqs = []                           # where we stood when each open-door request came
        self.events = []
        self.z = z
        self.z_walk = z_walk  # like the proxy's map z (MoveAuthority.z_fn): z after each confirmed step

    def send(self, pkt):
        if pkt[0] == 0x02:
            d = pkt[1] & 7
            if d != self.facing:
                self.facing = d
                return "OK"
            nxt = nav.step(tuple(self.here), d)
            if nxt in self.deny_teleports:
                self.pending_jump, self.jump_armed = self.deny_teleports[nxt], False
                return "OK"
            # a lava pool is walked into live (Logan, 2026-12-14 12:41:56); the spell fields here stand for walls
            if nxt in self.walls or self.doors.get(nxt) is False \
                    or nxt in {f[:2] for f in self.fields.values() if f[2] != agent_link.LAVA_POOL}:
                self.denies.append(nxt)
                return "OK"
            if any((m[0], m[1]) == nxt and m[2] > 0 for m in self.mobiles):
                if not self.can_shove:
                    self.denies.append(nxt)
                    return "OK"
                self.shoved.append(nxt)
            if self.z_walk is not None:
                self.z = self.z_walk.can_walk(self.here[0], self.here[1], self.z, d)[2]
            self.here = list(self.teleports.get(nxt, nxt))
            if tuple(self.here) in self.gates:
                serial, gid, layout = self.gates[tuple(self.here)]
                serial += len(self.gumps)              # a fresh gump each time it's stepped on
                self.gumps[serial] = {"serial": f"0x{serial:08X}", "gump_id": f"0x{gid:08X}",
                                      "layout": layout, "lines": ["Young Player Status"], "open": True}
                self.events.append({"ev": "gump_open", "serial": serial, "gump_id": gid,
                                    "layout": layout, "lines": ["Young Player Status"]})
        elif pkt[0] == 0xB1:
            self.replies.append(pkt)
            g = self.gumps.get(int.from_bytes(pkt[3:7], "big"))
            if g is not None:
                g["open"] = False
        elif pkt[0] == 0x12 and pkt[3] == 0x58:
            self.door_reqs.append((tuple(self.here), self.facing))
            for door in self.doors:
                if nav.chebyshev(door, tuple(self.here)) <= 1:
                    if door in self.locked:
                        self.events += [{"ev": "cliloc", "cliloc": 500024}, {"ev": "cliloc", "cliloc": 1061637}]
                    else:
                        self.doors[door] = True
        return "OK"

    def act(self, pkt):
        self.send(pkt)

    def state(self):
        self.polls += 1
        if self.pending_jump is not None:
            if self.jump_armed:
                self.here, self.pending_jump = list(self.pending_jump), None
            else:
                self.jump_armed = True
        for m in self.mobiles:
            m[2] -= 1
        items = {f"0x{0x40000000 + i:08X}": {"graphic": 0x06AD, "x": d[0], "y": d[1]}
                 for i, d in enumerate(self.doors)}
        items.update({f"0x{0x40001000 + i:08X}": {"graphic": 0x0F6C, "x": g[0], "y": g[1], "z": 0}
                      for i, g in enumerate(self.gates)})
        items.update({f"0x{s:08X}": {"graphic": g, "x": x, "y": y, "z": 0} for s, (x, y, g) in self.fields.items()})
        mobiles = {f"0x{0x100 + i:08X}": {"x": m[0], "y": m[1]} for i, m in enumerate(self.mobiles) if m[2] > 0}
        return {"movement": {"pos": [*self.here, self.z, self.facing], "inflight": 0, "self_serial": 1,
                             "stalled": False, "rejects_in_row": 0},
                "world": {"mobiles": mobiles, "items": items, "gumps": list(self.gumps.values()),
                          "self": {"stam": 50 if self.can_shove else 3, "stam_max": 50}}}

    def wait(self, pred, timeout, poll=0.1, full=True):
        st = self.state()
        return st if pred(st) else None

    def pos(self, st=None):
        return [*self.here, self.z, self.facing]


def test_no_walk_into_known_wall():
    print("== a turn with a known wall straight ahead: turn, never step into the wall ==")
    # The stock client checks each step and sends nothing into a wall it knows
    # (PlayerMobile.Walk -> Pathfinder.CanWalk), so neither may the agent.
    link = FakeLink((0, 0), facing=2, walls={(4, 1), (4, 0), (4, -1)})
    mem = nav.WalkMemory()
    mem.add_blocked((3, 0), 2)
    mv = Mover(link, mem, Human("off"), use_map=False)
    mv.walk_to(lambda: (3, -5), 0, "t")
    check("arrived", tuple(link.here) == (3, -5), str(link.here))
    check("no denies", link.denies == [], str(link.denies))


def test_door():
    print("== closed door on the route: opened ahead, like the client's auto-open, then through ==")
    link = FakeLink((0, 0), facing=2, walls={(2, y) for y in range(-3, 4)} - {(2, 0)},
                    doors=[(2, 0)])
    mv = Mover(link, nav.WalkMemory(), Human("off"), doors=True, use_map=False)
    mv.walk_to(lambda: (4, 0), 0, "t")
    check("arrived through the door", tuple(link.here) == (4, 0), str(link.here))
    check("one open-door request, sent facing the door from the next tile (TryOpenDoors)",
          mv.doors_opened == 1 and link.door_reqs == [((1, 0), 2)], str(link.door_reqs))
    check("never walked into the closed door (walls it didn't know yet may deny)",
          (2, 0) not in link.denies, str(link.denies))
    link = FakeLink((1, 1), facing=4, walls={(2, y) for y in range(-3, 4)} - {(2, 0)},
                    doors=[(2, 0)])
    mv = Mover(link, nav.WalkMemory(), Human("off"), doors=True, use_map=False)
    mv.walk_to(lambda: (3, 0), 0, "t")
    check("a door reached by turning toward it is opened right after the turn",
          link.door_reqs == [((1, 1), 1)] and link.denies == [] and tuple(link.here) == (3, 0),
          f"{link.door_reqs} {link.denies} {link.here}")


class NoTiledata:
    """Stand-in for pathfind.Walk's tiledata: no item graphic known (Mover.shut_by names no ground item)."""

    def item(self, graphic):
        return None


class GridWalk:
    """Stand-in for pathfind.Walk (Mover's map planner): only `open` tiles are walkable."""

    def __init__(self, open_tiles):
        self.open = set(open_tiles)
        self.dynamic = None
        self.td = NoTiledata()

    def set_ground(self, index):
        pass

    def can_walk(self, x, y, z, d):
        nxt = nav.step((x, y), d)
        return (nxt[0], nxt[1], 0) if nxt in self.open else None


def map_mover(link, open_tiles):
    mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk(open_tiles))
    return mv


HALLWAY = {(x, 0) for x in range(0, 7)}        # one tile wide, (0,0) .. (6,0)
OPEN = {(x, y) for x in range(-1, 6) for y in range(-2, 3)}


def walk_msg(mv, goal):
    try:
        mv.walk_to(lambda: goal, 0, "t")
        return "arrived"
    except Abort as e:
        return str(e)


def test_shove_through():
    print("== NPC standing in the only hallway: shove through it (enough stamina) ==")
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)])
    msg = walk_msg(map_mover(link, HALLWAY), (6, 0))
    check("arrived", msg == "arrived" and tuple(link.here) == (6, 0), msg)
    check("shoved through the NPC's tile", link.shoved == [(3, 0)], str(link.shoved))


def test_go_around_when_cheap():
    print("== NPC on the straight line in the open: walk around, don't shove ==")
    link = FakeLink((0, 0), facing=2, mobiles=[(2, 0, 10 ** 9)])
    msg = walk_msg(map_mover(link, OPEN), (4, 0))
    check("arrived without shoving", msg == "arrived" and link.shoved == [], f"{msg} {link.shoved}")


def test_object_arrives_after_plan():
    print("== an object lands on the route after the plan: no step into it, replan around ==")
    # live 20260930_182751: a barrel arrived 1 s after the plan and the Mover walked into it.
    # A hallway with a long detour loop below it, so the first plan goes straight through (3, 0).
    grid = GridWalk(HALLWAY | {(1, 1), (1, 2), (2, 3), (3, 3), (4, 3), (5, 2), (5, 1)})
    link = FakeLink((0, 0), facing=2)
    mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=True)
    mv.walkers.put(0, grid)
    orig = link.state

    def state():
        if tuple(link.here) == (1, 0) and (3, 0) in grid.open:   # the barrel shows up
            grid.open.discard((3, 0))
            link.walls.add((3, 0))
        return orig()
    link.state = state
    msg = walk_msg(mv, (6, 0))
    check("arrived around the object", msg == "arrived" and tuple(link.here) == (6, 0), msg)
    check("never sent a step into the new object (no deny), one step refused before sending",
          link.denies == [] and mv.refused_steps == 1, f"denies {link.denies} refused {mv.refused_steps}")


def test_max_route():
    print("== max_route: a planned route longer than the bound is refused before any step ==")
    # live 2026-10-05 (witcher_58): the way to a tree 28 tiles off was cut and the planner sent Outland Dan on a
    # 255-step detour into a fen daemon and a brackish water. Here the hallway is walled at (3, 0); the only way
    # round is the loop below (8 steps with the diagonals, instead of 6).
    loop = {(1, 1), (1, 2), (2, 3), (3, 3), (4, 3), (5, 2), (5, 1)}
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, (HALLWAY - {(3, 0)}) | loop)
    try:
        mv.walk_to(lambda: (6, 0), 0, "t", max_route=7)
        msg = "arrived"
    except Abort as e:
        msg = str(e)
    check("refused as a detour, nothing walked", "detour" in msg and tuple(link.here) == (0, 0) and mv.steps == 0,
          f"{msg} {link.here} steps {mv.steps}")
    mv = map_mover(link, (HALLWAY - {(3, 0)}) | loop)
    mv.walk_to(lambda: (6, 0), 0, "t", max_route=8)
    check("within the bound: walked round", tuple(link.here) == (6, 0), str(link.here))


def test_danger_replan_on_route_only():
    print("== a new danger zone replans the walk only when it touches the rest of the route ==")
    # live 2026-10-05 (witcher_23): an air dragon wandering 20 tiles off moved its zone every few steps and the
    # walk to a tree replanned 123 times in 2 min, swinging between two routes
    for zone, want in ((((2, 6), 1), 0), (((4, 0), 0), 1)):     # off the route; on it (the goal tile)
        link = FakeLink((0, 0), facing=2)
        mv = map_mover(link, OPEN)
        plans = []
        real_plan, real_fresh = mv.plan, mv.fresh_state

        def plan(st, goal, mobiles=True, max_steps=None, real_plan=real_plan):
            plans.append(1)
            return real_plan(st, goal, mobiles, max_steps)

        def fresh(zone=zone, mv=mv, real_fresh=real_fresh):
            st = real_fresh()
            if tuple(link.here) != (0, 0) and not mv.danger:     # the zone appears after the first step
                mv.danger["seen"] = zone
                mv.replan_requested = True
            return st
        mv.plan, mv.fresh_state = plan, fresh
        mv.walk_to(lambda: (4, 0), 0, "t")
        check(f"zone {zone}: {'a replan' if want else 'no replan'}, arrived",
              len(plans) - 1 == want and tuple(link.here) == (4, 0), f"{len(plans) - 1} replans, at {link.here}")


def test_danger_replan_when_near():
    print("== a zone that moves onto the route far ahead: the walk goes on and replans once it gets near ==")
    # live 2026-10-05 (witcher_46): wolves moving far ahead replanned the walk on every step, swinging it between
    # two routes
    from agent_link import DANGER_LOOKAHEAD
    band = {(x, y) for x in range(0, 30) for y in range(-2, 3)}
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, band)
    plans = []
    real_plan, real_fresh = mv.plan, mv.fresh_state

    def plan(st, goal, mobiles=True, max_steps=None):
        plans.append(tuple(link.here))
        return real_plan(st, goal, mobiles, max_steps)

    def fresh():
        st = real_fresh()
        if tuple(link.here) != (0, 0) and not mv.danger:      # after the first step, a zone across the band at 24
            mv.danger[("seen", 1)] = ((24, 0), 2)
            mv.replan_requested = True
        return st
    mv.plan, mv.fresh_state = plan, fresh
    mv.walk_to(lambda: (28, 0), 0, "t")
    check("one replan, once the zone's edge (x 22) was within DANGER_LOOKAHEAD; arrived",
          len(plans) == 2 and 22 - plans[1][0] <= DANGER_LOOKAHEAD and plans[1][0] > 2
          and tuple(link.here) == (28, 0), f"plans from {plans}, at {link.here}")


def test_no_pause_in_danger():
    print("== walk pauses: none while a creature's zone is set, or while the host's no_idle says so ==")
    # live 2026-10-05 (witcher_23): an 8.9 s walk pause with an air dragon closing in 10 tiles off, then its breath;
    # live 2026-10-17 19:04:08-15: ~7 s still 2 tiles from the Mausoleum's leave gate, an apparition coming on
    for danger, no_idle, want in (({}, None, True), ({("seen", 7): ((20, 20), 13)}, None, False),
                                  ({}, lambda st: True, False), ({}, lambda st: False, True)):
        link = FakeLink((0, 0), facing=2)
        mv = map_mover(link, OPEN)
        paused = []
        mv.human.after_step = lambda: paused.append(1) or 0.0
        mv.danger = dict(danger)
        mv.no_idle = no_idle
        mv.walk_to(lambda: (4, 0), 0, "t")
        check(f"danger {danger}, no_idle {no_idle and no_idle(None)}: {'pauses offered' if want else 'no pause'}",
              bool(paused) == want, f"{len(paused)} pauses")


def swing_walk(drift: int):
    """A walk whose every step asks for a danger replan and whose plans swing east, then west, never nearer the goal
    (40, 0); each swing `drift` tiles further north. Returns (message, plans)."""
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, {(x, y) for x in range(-25, 45) for y in range(-2, 30)})
    mv.danger = {("seen", 1): ((0, 0), 30)}
    plans, flip = [], [1]

    def plan(st, goal, mobiles=True, max_steps=None):
        cur = tuple(link.here)
        flip[0] = -flip[0]                                  # east, then back west: never nearer
        step = (cur[0] + flip[0], cur[1] + drift)
        plans.append(cur)
        return [cur, step, *[(step[0] + flip[0] * k, step[1]) for k in range(1, 20)]], mv.walk_map(st)
    real_fresh = mv.fresh_state

    def fresh():
        st = real_fresh()
        mv.replan_requested = True                          # a creature moved: every step asks for a replan
        return st
    mv.plan, mv.fresh_state = plan, fresh
    try:
        mv.walk_to(lambda: (40, 0), 0, "t")
        return "arrived", plans
    except Abort as e:
        return str(e), plans


def test_boxed_in():
    print("== creatures on every side: a walk replanning round them without getting nearer gives up ==")
    # live 2026-10-05 (witcher_137): 178 danger replans in 4.5 min, the walk swinging between two routes
    from agent_link import DANGER_STALL_REPLANS
    msg, plans = swing_walk(drift=1)
    check("boxed in after DANGER_STALL_REPLANS replans without a shorter route",
          "boxed in" in msg and len(plans) == DANGER_STALL_REPLANS + 1, f"{msg} plans {len(plans)}")


def test_circles():
    print("== a walk back and forth over the same tiles gives up at WALK_REVISITS ==")
    # live 2026-11-02 19:13-19:14 (mining-20261102-185222-6714): the walk to a market forge swung east and back
    # west for a minute, user: "Dan is looping again"
    from agent_link import WALK_REVISITS
    msg, plans = swing_walk(drift=0)
    check("going round in circles once a tile is stood on WALK_REVISITS times",
          "going round in circles" in msg and f"{WALK_REVISITS} times" in msg, f"{msg} plans {len(plans)}")


def test_danger_rims():
    print("== a zone that can't be avoided: the route keeps to its rim, not through the creature ==")
    # user 2026-10-05: "I saw paths Dan could take ... that didn't run straight into mobs"
    band = {(x, y) for x in range(0, 21) for y in range(-3, 4)}
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, band)
    mv.danger = {("seen", 1): ((10, 0), 5)}            # covers the band's whole width from x 5 to 15
    path, _ = mv.plan(link.state(), nav.within((20, 0), 0))
    mid = [t for t in path if t[0] == 10]
    check("through the zone at its edge (|y| 3 at the creature's x), not along y 0",
          path is not None and mid and all(abs(y) == 3 for _, y in mid), str(path))


def test_danger_search_room():
    print("== a zone on the only way out of a wide field: still a route (no 'no route' from the search cap) ==")
    # live 2026-11-01 (mining-20261101-204544-16a2): a wolf's zone by the forge's way made the walk "no route" and
    # the run abort; A* under the zone's costs expands the whole field (~40k tiles) before crossing it
    field = {(x, y) for x in range(-100, 101) for y in range(-100, 101)} | {(x, 0) for x in range(101, 131)}
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, field)
    mv.danger = {("seen", 1): ((103, 0), 5)}           # covers the corridor's first tiles
    path, _ = mv.plan(link.state(), nav.within((130, 0), 0))
    check("the route through the zone down the corridor", path is not None and path[-1] == (130, 0),
          None if path is None else path[-3:])


def test_danger_sticky():
    print("== after a danger replan the route keeps to the side it was on ==")
    # live 2026-10-05 (witcher_36): a wandering wisp swung the walk between two sides every second or two
    band = {(x, y) for x in range(0, 21) for y in range(-8, 6)}
    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, band)
    mv.danger = {("seen", 1): ((10, -3), 3)}           # north round it: y <= -7; south: y >= 1; both 20 steps
    sides = {}
    for side, ys in (("north", range(-8, -6)), ("south", range(1, 6))):
        mv.sticky = {(x, y) for x in range(0, 21) for y in ys} | {(0, 0), (20, 0)}
        path, _ = mv.plan(link.state(), nav.within((20, 0), 0))
        sides[side] = [y for x, y in path if x == 10]
    mv.sticky = set()
    check("the route stays on the side it was on",
          all(y <= -7 for y in sides["north"]) and all(y >= 1 for y in sides["south"]), str(sides))


def test_shove_denied():
    print("== shove denied (low stamina): not a wall; wait, then go once the NPC moves ==")
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 12)], can_shove=False)
    mv = map_mover(link, HALLWAY)
    msg = walk_msg(mv, (6, 0))
    check("arrived after the NPC walked off", msg == "arrived" and tuple(link.here) == (6, 0), msg)
    check("the shove was denied once and not learned as a wall",
          link.denies == [(3, 0)] and not mv.denied, f"{link.denies} {mv.denied}")
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)], can_shove=False)
    saved, agent_link.MOBILE_WAIT_S = agent_link.MOBILE_WAIT_S, 0.0
    try:
        msg = walk_msg(map_mover(link, HALLWAY), (6, 0))
    finally:
        agent_link.MOBILE_WAIT_S = saved
    check("NPC never moves: aborts as 'cut by mobiles', not 'no route'",
          "cut by mobiles" in msg and "no route" not in msg, msg)
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)], can_shove=False)
    mv = map_mover(link, HALLWAY)
    try:
        mv.walk_to(lambda: (6, 0), 0, "retreat", urgent=True, mobile_wait=0)
        msg = "arrived"
    except agent_link.Abort as e:
        msg = str(e)
    check("mobile_wait=0 (a fight's step away): aborts at once, no wait for the NPC (MOBILE_WAIT_S untouched)",
          msg.startswith("retreat: route from") and msg.endswith("cut by mobiles we couldn't shove")
          and tuple(link.here)[0] < 3, f"{msg} at {link.here}")

    class Hurt(FakeLink):              # something hits us while we stand waiting on the NPC
        def state(self):
            st = super().state()
            st["world"]["self"]["hits"] = max(0, 100 - 5 * self.polls)
            return st
    link = Hurt((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)], can_shove=False)
    msg = walk_msg(map_mover(link, HALLWAY), (6, 0))
    check("hurt while waiting on mobiles (a walk, not a flight): the wait ends at once, so the caller's ticks can "
          "heal and leave (sim: 29 of 84 deaths stood 'cut by mobiles ...; waiting')",
          "hurt waiting" in msg and tuple(link.here)[0] < 3, f"{msg} at {link.here}")
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)])
    msg = walk_msg(map_mover(link, HALLWAY), (8, 0))
    check("a goal walls cut off is still 'no route' (mobiles or not)", "no route" in msg, msg)
    link = FakeLink((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)], can_shove=False)
    mv, drank = map_mover(link, HALLWAY), []

    def refresh():                   # the host's stamina potion: full stamina, so the server lets us shove
        drank.append(tuple(link.here))
        link.can_shove = True
        return True
    mv.refresh = refresh
    msg = walk_msg(mv, (6, 0))
    check("short of stamina before an NPC that never moves: one stamina potion, then through it (live 22:57:56)",
          msg == "arrived" and len(drank) == 1 and link.shoved == [(3, 0)], f"{msg} {drank} {link.shoved}")
    class PetOnce(FakeLink):           # the server refuses the step once (a mobile on the tile the world model didn't have yet)
        def send(self, pkt):
            out = super().send(pkt)
            if self.denies:
                self.walls.clear()
            return out
    link = PetOnce((0, 0), facing=2, walls=[(3, 0)])
    msg = walk_msg(map_mover(link, HALLWAY), (6, 0))
    check("a step refused once in the only passage, the map has it walkable: tried again, not a wall for good "
          "(live 2026-10-17 11:12:45, no route anywhere for minutes)",
          msg == "arrived" and link.denies == [(3, 0)] and tuple(link.here) == (6, 0), f"{msg} {link.denies}")


# A one-tile way (5, 0) to the goal (10, 0), 10 steps, and a 70-step loop round it by y 30.
RING = ({(x, 0) for x in range(0, 11)} | {(0, y) for y in range(0, 31)} | {(10, y) for y in range(0, 31)}
        | {(x, 30) for x in range(0, 11)})


def test_detour_wait():
    print("== a mobile cuts a short way and leaves only a long detour: wait for it, then the short way ==")
    # live 2026-12-05 22:44:34 (hunt-20261205-203625-63ab, Ossuary level 2, a flight from a red): a mummy stepped into
    # the way 11 steps from the leave gate, the step was refused at 24/25 stamina, the 210-step replan ran Logan back
    # through three awake lich magi, dead 30 s later; 5 s after the refusal the mummy was off and stamina full

    class Late(FakeLink):              # refuses the pass till 3 s after the first refusal (a mobile the model missed)
        def send(self, pkt):
            out = super().send(pkt)
            if self.denies and getattr(self, "since", None) is None:
                self.since = time.monotonic()
            return out

        def state(self):
            if getattr(self, "since", None) is not None and time.monotonic() - self.since > 3.0:
                self.walls.clear()
            return super().state()
    link = Late((0, 0), facing=2, walls=[(5, 0)])
    mv = map_mover(link, RING)
    try:
        mv.walk_to(lambda: (10, 0), 0, "flee", urgent=True)
        msg = "arrived"
    except Abort as e:
        msg = str(e)
    check("a step refused on the one-tile way (the map has it walkable): waited, then on through it, not the 70-step "
          "loop", msg == "arrived" and tuple(link.here) == (10, 0) and mv.steps < 20 and link.denies[0] == (5, 0),
          f"{msg} steps {mv.steps} denies {link.denies}")

    class Rested(FakeLink):            # short of stamina to shove until 4 s in (it comes back as you stand)
        def state(self):
            if not self.can_shove and time.monotonic() - self.t0 > 4.0:
                self.can_shove = True
            return super().state()
    link = Rested((0, 0), facing=2, mobiles=[(5, 0, 10 ** 9)], can_shove=False)
    link.t0 = time.monotonic()
    mv = map_mover(link, RING)
    msg = walk_msg(mv, (10, 0))
    check("a shove denied short of stamina on the one-tile way: waited for full stamina, then shoved through",
          msg == "arrived" and link.shoved == [(5, 0)] and mv.steps < 20, f"{msg} steps {mv.steps} {link.shoved}")

    class Unseen(FakeLink):            # the mobile shows only after the refusal (the live mummy), stamina short
        def send(self, pkt):
            before = len(self.shoved), len(self.denies)
            out = super().send(pkt)
            if len(self.denies) > before[1] and self.deny_t is None:
                self.deny_t = time.monotonic()
            if len(self.shoved) > before[0]:
                self.shove_t = time.monotonic()
            return out

        def state(self):
            st = super().state()
            if self.deny_t is None:
                st["world"]["mobiles"].clear()
            return st
    link = Unseen((0, 0), facing=2, mobiles=[(5, 0, 10 ** 9)], can_shove=False)
    link.deny_t = link.shove_t = None
    mv, drank = map_mover(link, RING), []

    def refresh():
        drank.append(tuple(link.here))
        link.can_shove = True
        return True
    mv.refresh = refresh
    try:
        mv.walk_to(lambda: (10, 0), 0, "flee", urgent=True)
        msg = "arrived"
    except Abort as e:
        msg = str(e)
    took = None if link.shove_t is None or link.deny_t is None else link.shove_t - link.deny_t
    check("the live shape: a step refused short of stamina into a mobile the world model missed: a stamina potion at "
          "once, then shoved through on the short way (user: 'It should have just drunk to make the shortest path "
          "walkable')", msg == "arrived" and drank == [(4, 0)] and link.shoved == [(5, 0)] and mv.steps < 20
          and took is not None and took < agent_link.DETOUR_RETRY_S, f"{msg} drank {drank} shoved {link.shoved} "
          f"steps {mv.steps} took {took}")

    # the same with a way round only 4 steps longer (down and back by (2..4, 3), far below the detour wait's 2x + 10):
    # still the potion and the shove, not the way round (user: "he should just drink to make the short route walkable,
    # not only in the case that the other way is much longer")
    link = Unseen((0, 0), facing=2, mobiles=[(3, 0, 10 ** 9)], can_shove=False)
    link.deny_t = link.shove_t = None
    mv, drank = map_mover(link, HALLWAY | {(2, 1), (2, 2), (3, 3), (4, 2), (4, 1)}), []
    mv.refresh = refresh
    msg = walk_msg(mv, (6, 0))
    check("a way round a few steps longer: a step refused short of stamina still drinks and shoves through",
          msg == "arrived" and drank == [(2, 0)] and link.shoved == [(3, 0)] and tuple(link.here) == (6, 0),
          f"{msg} drank {drank} shoved {link.shoved} at {link.here}")

    link = FakeLink((0, 0), facing=2, mobiles=[(5, 0, 10 ** 9)], can_shove=False)
    mv = map_mover(link, RING)
    msg = walk_msg(mv, (10, 0))
    check("the mobile never moves and stamina never comes: the detour after DETOUR_WAIT_S",
          msg == "arrived" and tuple(link.here) == (10, 0) and not link.shoved and mv.steps >= 70,
          f"{msg} steps {mv.steps}")


class LayeredWalk:
    """Stand-in for pathfind.Walk with heights: `levels` {(x, y): {z, ...}};
    a step reaches a level on the next tile within 13 z (stairs), like the client."""

    def __init__(self, levels):
        self.levels = levels
        self.dynamic = None

    def set_ground(self, index):
        pass

    def can_walk(self, x, y, z, d):
        nx, ny = nav.step((x, y), d)
        zs = [nz for nz in self.levels.get((nx, ny), ()) if abs(nz - z) <= 13]
        return (nx, ny, min(zs, key=lambda nz: abs(nz - z))) if zs else None


class FallWalk(LayeredWalk):
    """LayeredWalk where a step may also go down any height (off a ledge: a fall), as the client allows."""

    def can_walk(self, x, y, z, d):
        nx, ny = nav.step((x, y), d)
        zs = [nz for nz in self.levels.get((nx, ny), ()) if nz - z <= 13]
        return (nx, ny, min(zs, key=lambda nz: abs(nz - z))) if zs else None


def test_fall():
    print("== a ledge: the way down round it, not the 40 z drop (fall damage); with none, the fall is marked ==")
    # live 2026-11-02 forge_1173_2397: (1215, 2392) z 46 -> (1216, 2392) z 23 cost 5 hits, twice; "taking damage, no
    # creature in view" sent the leg home. Ledge z 40 along y=0 x 0..4, ground z 0 from x 5 (y 0..2); a ramp down
    # (3,1) z 30, (3,2) z 20, (4,3) z 10 to (5,2)
    ledge = {(x, 0): {40} for x in range(5)}
    ground = {(x, y): {0} for x in range(5, 13) for y in range(3)}
    ramp = {(3, 1): {30}, (3, 2): {20}, (4, 3): {10}}
    routes = {}
    for name, levels in (("ramp", {**ledge, **ground, **ramp}), ("no ramp", {**ledge, **ground})):
        walls = {(x, y) for x in range(-1, 14) for y in range(-1, 5)} - set(levels)
        fw = FallWalk(levels)
        link = FakeLink((0, 0), facing=2, walls=walls, z=40, z_walk=fw)
        mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=True)
        mv.walkers.put(0, fw)
        path, _ = mv.plan(link.state(), nav.within((10, 0), 0))
        mv.walk_to(lambda: (10, 0), 0, "t")
        routes[name] = (path, mv.fell, tuple(link.here))
    path, fell, here = routes["ramp"]
    check("a way down exists: the route takes it (no step from (4, 0) to (5, 0))",
          (4, 0) not in path and (4, 3) in path and fell is None and here == (10, 0), f"{path} fell {fell}")
    path, fell, here = routes["no ramp"]
    check("no way down: the walk falls, and the Mover marks it (tile, z dropped) for the runner's damage check",
          here == (10, 0) and fell is not None and fell[1:] == ((5, 0), 40), f"{path} fell {fell}")


def test_height_goal():
    print("== tree above a cave: chop from the tree's level, not from the cave below it ==")
    # cave z -20 along y=0 (x 0..6), stairs at (0,1) z -8, surface z 5 along y=2 (x 0..7).
    # The tree (6,1) z 5 is adjacent to cave tiles (5,0),(6,0) — directly below its level.
    levels = {(x, 0): {-20} for x in range(7)}
    levels[(0, 1)] = {-8}
    levels.update({(x, 2): {5} for x in range(8)})
    walls = {(x, y) for x in range(-1, 9) for y in range(-1, 4)} - set(levels)
    layered = LayeredWalk(levels)
    link = FakeLink((3, 0), facing=2, walls=walls, z=-20, z_walk=layered)
    mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=True)
    mv.walkers.put(0, layered)
    mv.walk_to(lambda: (6, 1), 1, "t", z_ok=agent_link.reach_z(5, 20))
    check("ended beside the tree on the surface, not in the cave below it",
          tuple(link.here) in {(5, 2), (6, 2), (7, 2)} and link.z == 5, f"{link.here} z {link.z}")


def test_not_above():
    print("== a tome on a shelf: walk to its floor, not the shorter way to the floor above it ==")
    # live 2026-10-19 (DTF guild house): the library walk took the stairs and ended at z 26 over tomes at z 7-22;
    # "That cannot be seen." and no tome opened. Here the shelf (6,3) holds a tome at z 19. Ground z 6: along y=0
    # to x 12, down x=12 and back along y=4 to (7,4) beside the shelf, ~21 steps. Stairs at (0,1) z 16 lead to an
    # upper floor z 26 along y=2 whose (5,2) is beside the shelf too, ~7 steps.
    levels = {(x, 0): {6} for x in range(13)}
    levels.update({(12, y): {6} for y in range(1, 5)})
    levels.update({(x, 4): {6} for x in range(7, 12)})
    levels[(0, 1)] = {16}
    levels.update({(x, 2): {26} for x in range(6)})
    walls = {(x, y) for x in range(-1, 14) for y in range(-1, 6)} - set(levels)
    for z_ok, want in ((None, ((5, 2), 26)), (agent_link.not_above(19), ((7, 4), 6))):
        layered = LayeredWalk(levels)
        link = FakeLink((0, 0), facing=2, walls=walls, z=6, z_walk=layered)
        mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=True)
        mv.walkers.put(0, layered)
        mv.walk_to(lambda: (6, 3), 1, "to the rune library", z_ok=z_ok)
        what = ("not_above(19): the long way on the ground floor, beside the shelf at z 6" if z_ok
                else "without it: the short way up the stairs, beside the shelf but on the floor above it (z 26)")
        check(what, (tuple(link.here), link.z) == want, f"{link.here} z {link.z}")
    check("not_above: the floor below (z 6, and Cambria's z 0 under tomes at z 37) yes; the floor above (z 26) no",
          agent_link.not_above(19)(6) and agent_link.not_above(37)(0) and not agent_link.not_above(22)(26))


def test_teleporter():
    print("== invisible teleporter on the route: survive it, remember it, route around it next time ==")
    import tempfile
    import memory
    store = memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    far = (5536, 530)                              # live 2026-09-30: (1912,2557) -> the NPD
    link = FakeLink((0, 0), facing=2, teleports={(3, 0): far})
    # a corridor along y=0 whose short way crosses (3, 0); a longer detour via y=1..2 exists
    open_tiles = {(x, 0) for x in range(-1, 8)} | {(2, 1), (2, 2), (3, 2), (4, 2), (4, 1)} | {far}
    mv = Mover(link, store, Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk(open_tiles))
    msg = walk_msg(mv, (6, 0))
    check("the teleport doesn't crash the walk; it ends in 'no route' from the far side",
          "no route" in msg and tuple(link.here) == far and mv.teleports == 1, f"{msg} at {link.here}")
    check("remembered in the memory store: source tile -> destination",
          store.teleporters(0) == {(3, 0): (None, far[0], far[1], 0)}, str(store.teleporters(0)))
    link2 = FakeLink((0, 0), facing=2, teleports={(3, 0): far})
    mv2 = Mover(link2, store, Human("off"), use_map=True)            # the next goto: a fresh Mover
    mv2.walkers.put(0, GridWalk(open_tiles))
    msg = walk_msg(mv2, (6, 0))
    check("the next walk routes around the teleporter tile and arrives",
          msg == "arrived" and tuple(link2.here) == (6, 0) and mv2.teleports == 0, f"{msg} at {link2.here}")
    link3 = FakeLink((0, 0), facing=2, teleports={(3, 0): far})
    mv3 = Mover(link3, store, Human("off"), use_map=True)
    mv3.walkers.put(0, GridWalk(open_tiles))
    walk_msg(mv3, (3, 0))
    check("walking onto the teleporter on purpose (it is the goal) is allowed", tuple(link3.here) == far,
          str(link3.here))

    print("== a teleporter that denies the step, then moves you (NPD exit) ==")
    store2 = memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    home = (1911, 2556)
    link4 = FakeLink((0, 0), facing=2, deny_teleports={(3, 0): home})
    mv4 = Mover(link4, store2, Human("off"), use_map=True)
    mv4.walkers.put(0, GridWalk(open_tiles | {home}))
    msg = walk_msg(mv4, (6, 0))
    check("the jump after the deny counts as a teleport (not a wall at the source tile)",
          tuple(link4.here) == home and mv4.teleports == 1 and not mv4.denied, f"{msg} {link4.here} {mv4.denied}")
    check("and the teleporter is remembered", store2.teleporters(0) == {(3, 0): (None, home[0], home[1], 0)},
          str(store2.teleporters(0)))


class FacetLink(FakeLink):
    """FakeLink on facet 0 (Felucca), where the Winterlands instances are."""

    def state(self):
        st = super().state()
        st["world"]["self"]["map"] = 0
        return st


def test_winterlands_ejection():
    print("== a Winterlands session's end puts us out of the island mid-step: not a teleporter ==")
    # live hunt-20261222-081415-616d 08:30:13: "(6704, 263) put us at (1570, 1583, 40) ... remembered"; 9 such tiles
    # were walls on the island for the route planner by then
    import tempfile
    import memory
    store = memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    out = (1570, 1583)
    link = FacetLink((6700, 263), facing=2, teleports={(6702, 263): out})
    mv = Mover(link, store, Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk({(x, y) for x in range(6698, 6708) for y in range(261, 266)} | {out}))
    walk_msg(mv, (6705, 263))
    check("put out at the session's end: no teleporter counted or remembered",
          tuple(link.here) == out and mv.teleports == 0 and store.teleporters(0) == {},
          f"{link.here} {mv.teleports} {store.teleporters(0)}")


class SteeredLink(FakeLink):
    """FakeLink whose world log shows a 'walk' event for every walk that goes out, ours and the client's; on our
    `at`-th walk the user, in the client, runs `user_steps` tiles north first (each walk its own event)."""

    def __init__(self, *a, at, user_steps, **kw):
        super().__init__(*a, **kw)
        self.at, self.user_steps, self.ours = at, user_steps, 0

    def send(self, pkt):
        if pkt[0] == 0x02:
            self.ours += 1
            if self.ours == self.at:
                for _ in range(self.user_steps):
                    self.events.append({"ev": "walk", "dir": 0})
                    self.here[1] -= 1
            self.events.append({"ev": "walk", "dir": pkt[1] & 7})
        return super().send(pkt)


def test_user_steering():
    print("== the user walks the character in the client mid-walk: a jump, not a teleporter ==")
    # live 2026-11-03 23:21:14-25 (hunt-20261103-224044-73bd): the user ran Logan north from the cover walk on Maus 2;
    # two of the jumps were remembered as teleporters at (5512, 646) and (5514, 642)
    import tempfile
    import memory
    store = memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    open_tiles = {(x, y) for x in range(-1, 9) for y in range(-6, 3)}
    link = SteeredLink((0, 0), facing=2, at=3, user_steps=3)
    mv = Mover(link, store, Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk(open_tiles))
    msg = walk_msg(mv, (6, 0))
    check("the walk replans from where the user put us and arrives", msg == "arrived" and tuple(link.here) == (6, 0),
          f"{msg} at {link.here}")
    check("no teleporter counted or remembered", mv.teleports == 0 and store.teleporters(0) == {},
          f"{mv.teleports} {store.teleporters(0)}")


def test_user_steering_during_guard():
    print("== the user walks the character while the guard drinks after our step: replan, no step remembered ==")
    # live hunt-20261130-151317-af02 16:50:11: a heal potion after the step, the user running Logan from reds in the
    # client meanwhile; the next look had him 2 tiles from the step's start, "(6946, 2060) -> (6948, 2059) is not a
    # single step" (a ValueError out of WalkMemory.add_step that ended the run)
    import tempfile
    import memory
    link = FakeLink((0, 0), facing=2)
    mv = Mover(link, memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db")), Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk({(x, y) for x in range(-1, 9) for y in range(-2, 3)}))
    real, done = mv.guard, []

    def guard(st):
        real(st)
        if tuple(link.here) == (2, 0) and not done:
            done.append(1)
            link.events.append({"ev": "walk", "dir": 2})
            link.here[0] += 1
            return True                                   # the guard acted: the next look is a new state
        return False

    mv.guard = guard
    try:
        msg = walk_msg(mv, (6, 0))
    except ValueError as e:
        msg = f"ValueError: {e}"
    check("the walk replans from where the user put us and arrives", msg == "arrived" and tuple(link.here) == (6, 0),
          f"{msg} at {link.here}")
    check("the 2-tile move isn't remembered as a step", ((1, 0), (3, 0)) not in mv.mem.edges, str(mv.mem.edges))


def test_step_tiles_steered():
    print("== a pet-first step-in path with the user steering us off it: stop, no crash ==")
    # live hunt-20261130-151317-af02 16:50:16: "front at the earth elemental ...: 4 steps to (6947, 2040)" planned
    # from (6947, 2039), the user had Logan at (6944, 2036) by the first step: "(6944, 2036) -> (6948, 2040) is not a
    # single step"
    import types
    import tamer
    sent = []
    mover = types.SimpleNamespace(pace=lambda *a: None, step=lambda d, run, st=None: sent.append(d) or "moved")
    h = types.SimpleNamespace(mover=mover, state=lambda: {"world": {"mobiles": {}}}, pos=lambda st: [6944, 2036, 0, 0])
    try:
        out = tamer.Team.step_tiles(types.SimpleNamespace(h=h), [(6948, 2040), (6947, 2040)], None)
    except ValueError as e:
        out = f"ValueError: {e}"
    check("step_tiles stops (False) and sends no walk", out is False and not sent, f"{out} {sent}")

def test_step_back_lands_home():
    print("== a step back whose walk crosses another teleporter that puts us back where we were: done, no second ==")
    # live 2026-11-04 21:35:31-33 (hunt-20261104-211543-d101): off the tank onto (5244, 612) put Logan in Maus 3's
    # mini-boss room at (5244, 587); the step back toward (5242, 587) crossed (5243, 587), which put him at (5243, 612)
    # beside where he was, and a second step back through (5242, 612) took him into the room again
    import tempfile
    import memory
    store = memory.Memory(os.path.join(tempfile.mkdtemp(), "harness.db"))
    store.teleporter_record(0, 2, -10, 0, 2, 0, 0)              # the room's known way out
    store.teleporter_record(0, 2, 0, 0, 2, -10, 0)              # and the known way in beside it
    tele = {(4, 0): (4, -10), (3, -10): (3, 0), (2, -10): (2, 0), (2, 0): (2, -10)}
    open_tiles = {(x, y) for x in range(0, 7) for y in (-10, 0, 1, 2)}
    link = FakeLink((4, 2), facing=0, teleports=tele)
    mv = Mover(link, store, Human("off"), use_map=True)
    mv.walkers.put(0, GridWalk(open_tiles))
    msg = walk_msg(mv, (4, 0))
    check("back out of the room after the second teleporter, not into it again",
          link.here[1] >= 0, f"{msg} at {link.here}")



RENOUNCE = 0xE2544541     # the renounce-Young prompt a Shelter moongate opens (20261001_191355)
RENOUNCE_LAYOUT = ("{ resizepic 28 23 11571 401 501 }{ button 22 24 2094 2095 1 0 1 }"
                   "{ text 64 45 2655 2 18 0 1 0 0 0 }{ button 60 460 247 248 1 0 2 }"
                   "{ button 300 460 241 242 1 0 3 }")


def test_gate_pause():
    print("== a step held by a paused agent gate: waited out, its seconds told to the link ==")
    link = FakeLink((0, 0), facing=2)
    held, sent, refusals = [], link.send, [0]

    def send(pkt):
        if tuple(link.here) == (2, 0) and refusals[0] < 6:
            refusals[0] += 1
            return "ERR agent paused"
        return sent(pkt)
    link.send = send
    link.gate_reopened = lambda t0: held.append(time.monotonic() - t0)
    msg = walk_msg(map_mover(link, HALLWAY), (6, 0))
    check("the walk arrives", msg == "arrived" and tuple(link.here) == (6, 0), msg)
    check("one wait of 6 polls told", len(held) == 1 and abs(held[0] - 6 * agent_link.GATE_POLL_S) < 1, f"{held}")


def test_moongate_gumps():
    print("== moongates on the route: close the gump of a gate we only pass over, keep the one we go to ==")
    import actions
    link = FakeLink((0, 0), facing=2, gates={(3, 0): (0x02B3BFD5, RENOUNCE, RENOUNCE_LAYOUT)})
    mv = map_mover(link, HALLWAY)
    msg = walk_msg(mv, (6, 0))
    g = next(iter(link.gumps.values()))
    check("walked on over the gate and arrived", msg == "arrived" and tuple(link.here) == (6, 0), msg)
    check("its gump was closed once, with the stock right-click reply (button 0)",
          link.replies == [actions.gump_reply(0x02B3BFD5, RENOUNCE, 0, RENOUNCE_LAYOUT, g["lines"])]
          and not g["open"] and mv.gate_gumps_closed == 1, f"{[r.hex() for r in link.replies]}")

    link = FakeLink((0, 0), facing=2, gates={(3, 0): (0x02B3BFD5, RENOUNCE, RENOUNCE_LAYOUT)})
    mv = map_mover(link, HALLWAY)
    mv.walk_to(lambda: (3, 0), 0, "t", gate=(3, 0))
    check("a walk that means to use the gate leaves its gump open and sends nothing",
          tuple(link.here) == (3, 0) and link.replies == [] and next(iter(link.gumps.values()))["open"],
          f"{link.here} {link.replies}")

    link = FakeLink((0, 0), facing=2, gates={(3, 0): (0x02B3BFD5, RENOUNCE, "{ noclose }" + RENOUNCE_LAYOUT)})
    walk_msg(map_mover(link, HALLWAY), (6, 0))
    check("a noclose gump is never answered (a stock client can't close it)", link.replies == [],
          f"{[r.hex() for r in link.replies]}")


LOOP = {(1, 1), (1, 2), (2, 3), (3, 3), (4, 3), (5, 2), (5, 1)}     # a detour below HALLWAY's (3, 0)


def test_locked_door():
    print("== a door the server refuses (1061637): no second request, a wall for the walk, round it ==")
    # live 2026-10-11 16:43:37-41: a foreign house's double door on an escape route took two open
    # requests and two denies per leaf (~4 s) while a PK hit Dan
    link = FakeLink((0, 0), facing=2, doors=[(3, 0)], locked=[(3, 0)])
    mv = map_mover(link, HALLWAY | LOOP)
    mv.doors = True
    mv.walk_to(lambda: (6, 0), 0, "t", urgent=True)
    check("arrived round the door", tuple(link.here) == (6, 0), str(link.here))
    check("one open request (the auto-open ahead), no retry after the refusal",
          link.door_reqs == [((2, 0), 2)], str(link.door_reqs))
    check("at most one step sent into the door", link.denies.count((3, 0)) <= 1, str(link.denies))
    check("the door's wall ends with the walk (nothing remembered)", mv.walled == set() and
          not any(m[:2] == (2, 0) for m in mv.denied), f"{mv.walled} {mv.denied}")

    print("== the same door inside a dungeon (a locked cell): a wall for every walk from then on ==")
    # live 2026-12-18 21:06-21:29 Time Dungeon 1: the cell door (7338, 1166) tried on every patrol behind it
    import escape
    old = escape.dungeon_at
    escape.dungeon_at = lambda pos, facet: {"name": "a dungeon"}
    try:
        link = FakeLink((0, 0), facing=2, doors=[(3, 0)], locked=[(3, 0)])
        mv = map_mover(link, HALLWAY | LOOP)
        mv.doors = True
        mv.walk_to(lambda: (6, 0), 0, "t", urgent=True)
        first = list(link.door_reqs)
        link.here = [0, 0]
        mv.walk_to(lambda: (6, 0), 0, "t", urgent=True)
    finally:
        escape.dungeon_at = old
    check("remembered past the walk: the second walk goes round without an open request or a step into it",
          mv.locked_walls == {(3, 0)} and [t for t, _ in mv.locked_doors] == [(3, 0)]
          and link.door_reqs == first and link.denies.count((3, 0)) <= 1 and tuple(link.here) == (6, 0),
          f"{mv.locked_doors} {link.door_reqs} {link.denies} {link.here}")


class HeldLink(FakeLink):
    """FakeLink with an Entangle sprung on stepping onto `trap`: for `polls` state polls every walk is denied with the
    facing unchanged (the server's 0x21 keeps it) and buff icon 20 shows on us until then."""

    def __init__(self, *a, trap, polls, **kw):
        super().__init__(*a, **kw)
        self.trap, self.polls_left, self.sprung = trap, polls, False

    def send(self, pkt):
        if pkt[0] == 0x02 and self.sprung and self.polls_left > 0:
            self.denies.append(nav.step(tuple(self.here), pkt[1] & 7))
            return "OK"
        out = super().send(pkt)
        if tuple(self.here) == self.trap and not self.sprung:
            self.sprung = True
        return out

    def state(self):
        st = super().state()
        if self.sprung and self.polls_left > 0:
            self.polls_left -= 1
            st["world"]["buffs"] = {"0x00000001": {"20": {"icon_id": 20, "ends_t": time.time() + 5}}}
        return st


def test_held_at_door():
    print("== held (Entangle) beside a door: the denial isn't the door's; through it once free ==")
    # live 2026-10-24 00:40:29.17-32 (hunt-20261024-000844-30b5): "Your feet stick to a strange substance!" (icon 20)
    # on the step NW to (5507, 691), the step N into the door at (5507, 690) denied; the open-door retry went out
    # facing NW still and only turned Logan; the door walled, "no route", the walk in aborted on Maus 2
    link = HeldLink((2, 1), facing=7, walls={(x, -1) for x in range(-30, 31)} - {(1, -1)}, doors=[(1, -1)],
                    trap=(1, 0), polls=3)
    mv = Mover(link, nav.WalkMemory(), Human("off"), doors=True, use_map=False)
    try:
        mv.walk_to(lambda: (1, -2), 0, "t", max_moves=12)
        err = None
    except Exception as e:                       # noqa: BLE001 - the failure is what the check reports
        err = e
    check("arrived through the door, nothing walled", tuple(link.here) == (1, -2) and mv.walled == set(),
          f"at {link.here}, walled {mv.walled}, error {err}")


class SavingLink(FakeLink):
    """FakeLink behind the proxy through a world save: its start line `save_at` s in, its end line `save_s` later
    (Link.save_t0 set and cleared from them, as the state port's reader does). A walk sent in it gets no answer: the
    proxy gives it up after `reject_s` (in flight no more, tile and facing unchanged) and the server answers it after
    the end line. Link.wait's own loop (the Deadline) runs the waits."""
    wait = agent_link.Link.wait

    def __init__(self, *a, save_at, save_s, reject_s=3.0, **kw):
        super().__init__(*a, **kw)
        self.t0, self.save_at, self.save_end, self.reject_s = time.monotonic(), save_at, save_at + save_s, reject_s
        self.save_t0, self.held, self.walks, self.phase = None, [], [], 0

    def _now(self):
        return time.monotonic() - self.t0

    def _tick(self):
        if self.phase == 0 and self._now() >= self.save_at:
            self.phase, self.save_t0 = 1, time.monotonic()
            self.events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF, "text": "The world is saving, please wait."})
        if self.phase == 1 and self._now() >= self.save_end:
            self.phase, self.save_t0 = 2, None
            self.events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF,
                                "text": "World save complete. The entire process took 4.2 seconds."})
            for pkt, _ in self.held:
                super().send(pkt)
            self.held = []

    def send(self, pkt):
        self._tick()
        if pkt[0] == 0x02:
            self.walks.append(round(self._now(), 2))
            if self.phase == 1:
                self.held.append((pkt, self._now()))
                return "OK"
        return super().send(pkt)

    def state(self):
        self._tick()
        st = super().state()
        if self.held and self._now() - self.held[-1][1] < self.reject_s:
            st["movement"]["inflight"] = 1
        return st

    movement = state


def test_turn_in_world_save():
    print("== a turn sent in a world save: the step after it goes out once the save is over, not a save later ==")
    # live 2026-11-05 23:37:12.39-16.63 (hunt-20261105-223546-b3bd): the cover walk's turn NW went out 0.06 s into a
    # 4.2 s save, the proxy gave it up at 15.48, the server turned Logan at 16.66; the 0.4 s wait for a teleporter's
    # move from 15.48 had the whole save added at its end (Deadline), and the step went out at 20.33 in two calamities'
    # shot
    link = SavingLink((1, 1), facing=0, save_at=0.0, save_s=4.24)
    mv = map_mover(link, OPEN)
    msg = walk_msg(mv, (0, 0))
    check("arrived", msg == "arrived" and tuple(link.here) == (0, 0), f"{msg} at {link.here}")
    check("the turn in the save, the step within 1 s of its end (live 3.7 s)",
          len(link.walks) == 2 and link.walks[0] < 0.5 and link.walks[1] - 4.24 < 1.0, str(link.walks))


class HeavyLink(FakeLink):
    """Over the weight limit every step is denied with the server's line (live 2026-10-28 20:09-20:11); the state's
    weight may lag it (`shown`)."""

    def __init__(self, *a, weight, shown, **kw):
        super().__init__(*a, **kw)
        self.weight, self.shown = weight, shown

    def send(self, pkt):
        if pkt[0] == 0x02 and self.weight > 450 and (pkt[1] & 7) == self.facing:
            self.denies.append(nav.step(tuple(self.here), pkt[1] & 7))
            self.events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF,
                                "text": f"You are carrying too much weight and are unable to move ({self.weight}/450)."})
            return "OK"
        return super().send(pkt)

    def state(self):
        st = super().state()
        st["world"]["self"].update(weight=self.shown, stats={"weight_max": 450})
        return st


def test_overweight_unload():
    print("== over the weight limit: the host's unload (dropping gold) before the steps the server would deny ==")
    for shown, what in ((462, "the state shows it: unloaded before any step"),
                        (445, "the state lags: the server's line with the first denial, then unloaded")):
        link = HeavyLink((0, 0), facing=2, weight=462, shown=shown)
        mv = Mover(link, nav.WalkMemory(), Human("off"), use_map=False)
        calls = []

        def unload(st, link=link, calls=calls):
            calls.append(st["world"]["self"]["weight"])
            link.weight = link.shown = 449
            return True
        mv.unload = unload
        try:
            mv.walk_to(lambda: (4, 0), 0, "t", max_moves=12)
            err = None
        except Exception as e:                       # noqa: BLE001 - the failure is what the check reports
            err = e
        check(f"{what}; arrived, one unload, no blocked count",
              tuple(link.here) == (4, 0) and len(calls) == 1 and mv.blocked_count == 0
              and len(link.denies) == (0 if shown > 450 else 1),
              f"at {link.here}, unloads {calls}, denies {link.denies}, blocked {mv.blocked_count}, error {err}")



FIELD = 0x40002000


def test_fields():
    print("== spell fields: walls for the planner; dispelled once when one cuts the only route ==")
    td = agent_link.uomap.tiledata()
    names = {"wall of stone", "field of energy", "field of fire", "field of poison", "field of paralysis"}
    bad = sorted(hex(g) for g in agent_link.FIELD_GRAPHICS - {agent_link.LAVA_POOL}
                 if td.item(g) is None or (td.item(g).name or "").lower() not in names)
    check("every FIELD_GRAPHICS art is a field or wall of stone in tiledata (Inferno's lava pool apart: 'fizzle')",
          not bad and (td.item(agent_link.LAVA_POOL).name or "").lower() == "fizzle", str(bad))

    def dispeller(link, vanish=True):
        calls = []

        def dispel(serial, item):
            calls.append((serial, item["x"], item["y"]))
            if vanish:
                link.fields.pop(serial, None)
            return True
        return dispel, calls

    # a Wall of Stone (0x4D1B, live 2026-10-11 16:46:04) across a one-tile corridor
    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, 0x4D1B)})
    mv = map_mover(link, HALLWAY)
    mv.dispel, calls = dispeller(link)
    msg = walk_msg(mv, (6, 0))
    check("the field cutting the corridor is dispelled once and the walk goes on",
          msg == "arrived" and calls == [(FIELD, 3, 0)] and link.denies == [], f"{msg} {calls} {link.denies}")

    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, 0x4D1B)})
    mv = map_mover(link, HALLWAY)
    mv.dispel, calls = dispeller(link, vanish=False)
    msg = walk_msg(mv, (6, 0))
    check("a field still there after its dispel isn't tried again: no route",
          "no route" in msg and calls == [(FIELD, 3, 0)], f"{msg} {calls}")

    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, 0x4D1B)})
    mv = map_mover(link, HALLWAY)
    msg = walk_msg(mv, (6, 0))
    check("no dispel callable: today's failure, nothing sent into the field",
          "no route" in msg and link.denies == [] and tuple(link.here) == (0, 0), f"{msg} {link.denies} {link.here}")

    # a lava pool (agent_link.LAVA_POOL) is no spell field: walked through where there is no way round, never dispelled,
    # and a goal beside it is no route
    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, agent_link.LAVA_POOL)})
    mv = map_mover(link, HALLWAY)
    mv.dispel, calls = dispeller(link)
    msg = walk_msg(mv, (6, 0))
    check("a lava pool cutting the corridor: through it, no dispel",
          msg == "arrived" and calls == [] and link.denies == [], f"{msg} {calls} {link.denies}")
    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, agent_link.LAVA_POOL)})
    mv = map_mover(link, HALLWAY)
    mv.dispel, calls = dispeller(link)
    msg = walk_msg(mv, (4, 0))
    check("a goal beside the pool: no route, no dispel at the pool",
          "no route" in msg and calls == [] and tuple(link.here) == (0, 0), f"{msg} {calls} {link.here}")

    # fire fields (0x398C) are passable to the server and tiledata; the planner still goes round
    link = FakeLink((0, 0), facing=2, fields={FIELD: (2, 0, 0x398C), FIELD + 1: (2, 1, 0x398C)})
    mv = map_mover(link, OPEN)
    mv.dispel, calls = dispeller(link)
    msg = walk_msg(mv, (4, 0))
    check("a way round within the bound: walked round, no dispel",
          msg == "arrived" and calls == [] and link.denies == [], f"{msg} {calls} {link.denies}")

    # the bound decides: a way round longer than max_route (an escape's) is no way round
    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, 0x4D1B)})
    mv = map_mover(link, HALLWAY | LOOP)
    mv.dispel, calls = dispeller(link)
    mv.walk_to(lambda: (6, 0), 0, "t", max_route=6, urgent=True)
    check("the 8-step way round exceeds max_route 6: dispelled, then straight through",
          calls == [(FIELD, 3, 0)] and tuple(link.here) == (6, 0) and mv.steps == 6, f"{calls} {link.here} {mv.steps}")
    link = FakeLink((0, 0), facing=2, fields={FIELD: (3, 0, 0x4D1B)})
    mv = map_mover(link, HALLWAY | LOOP)
    mv.dispel, calls = dispeller(link)
    mv.walk_to(lambda: (6, 0), 0, "t", max_route=8)
    check("within max_route 8: walked round, no dispel", calls == [] and tuple(link.here) == (6, 0), f"{calls}")

    link = FakeLink((0, 0), facing=2)
    mv = map_mover(link, HALLWAY | LOOP)
    orig = link.state

    def state():
        if tuple(link.here) == (1, 0) and not link.fields:      # cast onto the route mid-walk
            link.fields[FIELD] = (3, 0, 0x3946)
        return orig()
    link.state = state
    msg = walk_msg(mv, (6, 0))
    check("a field cast on the route after the plan: replanned round it without stepping in",
          msg == "arrived" and link.denies == [] and mv.refused_steps == 1 and not mv.denied,
          f"{msg} denies {link.denies} refused {mv.refused_steps} denied {mv.denied}")


def test_spin():
    """agent_link.spin: reusable in-place spin over a Link-like object (100 ms cadence, 1-3 octants, no move)."""
    print("== spin: reusable in-place spin at 100 ms cadence ==")
    link = FakeLink(start=(10, 20), facing=2)
    sent_t = []
    orig_send = link.send
    def timed_send(pkt):
        sent_t.append((time.monotonic(), pkt))
        return orig_send(pkt)
    link.send = timed_send
    res = agent_link.spin(link, Human("normal", seed=7), direction="ccw", turns=3)
    gaps = [b[0] - a[0] for a, b in zip(sent_t, sent_t[1:])]
    dirs = [p[1] & 7 for _, p in sent_t]
    steps_ccw = [(a - b) % 8 for a, b in zip([2] + dirs, dirs)]
    check("ccw 3 rev: ok, >= 24 octants, stayed on (10, 20), 1-3 octant ccw steps, ~100 ms cadence",
          res["ok"] and res["direction"] == "ccw" and res["octants"] >= 24
          and link.here == [10, 20] and res["to"][:2] == [10, 20]
          and all(s in (1, 2, 3) for s in steps_ccw)
          and all(0.099 <= g <= 0.105 for g in gaps),
          f"{res} steps={steps_ccw} gaps={[round(g, 4) for g in gaps]}")
    # the real Link: its light movement() read (Link.state takes no argument: spin(Link) raised until 2026-12-28)
    real = agent_link.Link.__new__(agent_link.Link)
    fake, reads = FakeLink(start=(10, 20), facing=2), []
    real.events, real.send = [], fake.send
    real._query = lambda snapshot: reads.append(snapshot) or fake.state()
    res = agent_link.spin(real, Human("off"), turns=1)
    check("over a real Link: spins on light reads only", res["ok"] and reads and not any(reads), f"{res} {reads}")
    asked = []
    res = agent_link.spin(link, Human("off"), cut=lambda: asked.append(1) or (len(asked) > 2 and "under attack"))
    check("cut: the spin ends there and says why",
          (res["ok"], res["turned"], res["stopped"]) == (False, 2, "under attack"), str(res))
    for bad in ({"direction": "north"}, {"turns": 0}, {"turns": 99}):
        try:
            agent_link.spin(link, Human("off"), **bad)
            check(f"bad spin args {bad} raise ValueError", False)
        except ValueError:
            check(f"bad spin args {bad} raise ValueError", True)


def main():
    test_no_walk_into_known_wall()
    test_door()
    test_locked_door()
    test_held_at_door()
    test_turn_in_world_save()
    test_overweight_unload()
    test_fields()
    test_shove_through()
    test_go_around_when_cheap()
    test_object_arrives_after_plan()
    test_max_route()
    test_danger_replan_on_route_only()
    test_danger_replan_when_near()
    test_no_pause_in_danger()
    test_boxed_in()
    test_circles()
    test_fall()
    test_danger_rims()
    test_danger_search_room()
    test_danger_sticky()
    test_detour_wait()
    test_shove_denied()
    test_height_goal()
    test_not_above()
    test_teleporter()
    test_winterlands_ejection()
    test_user_steering()
    test_user_steering_during_guard()
    test_step_tiles_steered()
    test_step_back_lands_home()
    test_moongate_gumps()
    test_gate_pause()
    test_spin()
    print(f"\nmover: {'ALL PASS' if not FAILURES else f'{len(FAILURES)} FAILURES'}")
    return 0 if not FAILURES else 1


if __name__ == "__main__":
    with VirtualClock():
        rc = main()
    sys.exit(rc)
