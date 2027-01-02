"""The ocean runner's helm (harness/ocean_pilot.py), sailing a ship that moves by the server's measured rules.

    python harness/test_ocean_pilot.py
"""
import math
import os
import sys
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hull  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402
from boat_ctl import _CMD_TO_REL  # noqa: E402
from ocean_pilot import AHEAD_S, TURNS, Foe, Pilot, time_to  # noqa: E402

PROM_NIGHT = 0xC
TICK = 0.27


def sea(w=100, h=100, land=()):
    """A synthetic ocean of w x h 4-tile cells; `land`: (cx0, cy0, cx1, cy1) blocks."""
    ok = np.ones((h, w), dtype=np.bool_)
    for x0, y0, x1, y1 in land:
        ok[y0:y1, x0:x1] = False
    return ocean_nav.OceanMap.from_sailable(ok)


class Boat:
    """Our ship by the server's rules (docs/NOTES.md, 46,000 live steps): a command's first tile after 0.22 s, a tile
    0.172 s ahead and 0.332 s otherwise, a turn after 0.55 s with the ship sailing on, a blocked ship lying still."""

    def __init__(self, om, x, y, facing, hulls=()):
        self.om, self.x, self.y, self.f, self.hulls = om, x, y, facing, list(hulls)
        self.t, self.rel, self.next_t, self.turns = 100.0, None, None, []
        self.sent = []

    def room(self):
        return hull.HullRoom(self.om, PROM_NIGHT, (self.x, self.y), self.hulls)

    def take(self, cmd):
        self.sent.append(cmd)
        if cmd == "[Stop":
            self.rel = None
        elif cmd in TURNS:
            self.turns.append((self.t + 0.55, TURNS[cmd]))
        else:
            self.rel, self.next_t = _CMD_TO_REL[cmd], self.t + 0.22

    def advance(self, dt):
        end = self.t + dt
        while True:
            due = [(self.turns[0][0], "turn")] if self.turns else []
            due += [(self.next_t, "step")] if self.rel is not None else []
            if not due or min(due)[0] > end:
                break
            self.t, what = min(due)
            if what == "turn":
                f = (self.f + self.turns.pop(0)[1]) & 6
                if self.room().fits(0, 0, f):
                    self.f = f
                continue
            dx, dy = ocean_nav.DIR_DELTAS[(self.f + self.rel) & 7]
            if not self.room().fits(dx, dy, self.f):
                self.rel = None
                continue
            self.x, self.y = self.x + dx, self.y + dy
            self.next_t = self.t + (0.172 if self.rel in (0, 1, 7) else 0.332)
        self.t = end

    def sail(self, pilot, route, *, arrival_r=2.0, foes=(), within=60.0):
        """Follow `route` under `pilot`; the seconds it took, or None."""
        t0, route = self.t, list(route)
        while self.t - t0 < within:
            while len(route) > 1 and max(abs(route[0][0] - self.x), abs(route[0][1] - self.y)) <= 8:
                route.pop(0)
            act = pilot.step((self.x, self.y), self.f, route, arrival_r=arrival_r, final=len(route) == 1, room=self.room(),
                             foes=foes, now=self.t)
            if act.arrived:
                return self.t - t0
            if act.command:
                self.take(act.command)
            self.advance(TICK)
        return None


@unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "multi.mul"))
                     or os.path.exists(os.path.join(uomap.INSTALL, "MultiCollection.uop")), "no multis installed")
class PilotTest(unittest.TestCase):
    def test_every_bearing_is_sailed_near_the_best_time(self):
        om = sea()
        for deg in range(0, 360, 30):
            with self.subTest(bearing=deg):
                goal = 200 + round(70 * math.cos(math.radians(deg))), 200 + round(70 * math.sin(math.radians(deg)))
                boat, pilot = Boat(om, 200, 200, 0), Pilot()
                took = boat.sail(pilot, [goal])
                self.assertIsNotNone(took)
                best = max(abs(goal[0] - 200), abs(goal[1] - 200)) * AHEAD_S
                self.assertLess(took, best + 4.5)           # two turns, a few commands, the last tick
                self.assertEqual(pilot.stall_count, 0)

    def test_waypoints_close_together_are_no_reason_to_wait(self):
        """Seed 20: four waypoints within 16 tiles ended inside the look ahead, and the ship lay there for 20 minutes."""
        boat = Boat(sea(), 200, 200, 0)
        took = boat.sail(Pilot(), [(187, 193), (187, 189), (183, 185), (179, 181), (160, 150), (160, 100)])
        self.assertIsNotNone(took)
        self.assertLess(took, 27.0)

    def test_a_route_that_doubles_back_is_followed(self):
        boat = Boat(sea(), 106, 174, 4)
        self.assertIsNotNone(boat.sail(Pilot(), [(126, 186), (126, 190), (110, 206)], within=20.0))

    def test_a_route_past_a_hostile_ship_is_sailed_not_waited_at(self):
        boat = Boat(sea(), 200, 300, 0)
        took = boat.sail(Pilot(), [(200, 200)], foes=[Foe(215, 250)])
        self.assertIsNotNone(took)
        self.assertLess(took, 18.5)                         # 16.9 s at full speed

    def test_a_gap_between_hostile_ships_is_sailed_through_or_round_not_waited_at(self):
        """What waking them costs can't be put off: the ship went sideways before such a gap until it was called idle."""
        for d in (17, 21, 23):
            with self.subTest(tiles_off=d):
                boat = Boat(sea(), 200, 300, 0)
                took = boat.sail(Pilot(), [(200, 200)], foes=[Foe(200 + d, 250), Foe(200 - d, 250)])
                self.assertIsNotNone(took)
                self.assertLess(took, 21.0)

    def test_a_ship_the_route_brushes_is_sailed_round(self):
        boat, nearest = Boat(sea(), 200, 300, 0), []
        advance = boat.advance
        boat.advance = lambda dt: (advance(dt), nearest.append(ocean_nav.ocean_cheb((boat.x, boat.y), (219, 250))))
        took = boat.sail(Pilot(), [(200, 200)], foes=[Foe(219, 250)])
        self.assertLess(took, 20.0)
        self.assertGreaterEqual(min(nearest), 24)

    def test_a_sleeping_ship_beside_the_way_is_not_woken(self):
        """A berth 27 tiles off an NPC ship: the quickest way in swung three tiles into its reach."""
        boat, nearest = Boat(sea(), 259, 245, 0), [99.0]
        pilot, foe = Pilot(), Foe(200, 184)
        step = pilot.step

        def watched(pos, *a, **kw):
            nearest[0] = min(nearest[0], ocean_nav.ocean_cheb(pos, (foe.x, foe.y)))
            return step(pos, *a, **kw)
        pilot.step = watched
        self.assertIsNotNone(boat.sail(pilot, [(230, 230), (214, 214), (203, 212)], foes=[foe]))
        self.assertGreater(nearest[0], 24)

    def test_it_threads_out_between_two_hulls_while_it_can(self):
        """Seed 26: two ships closing on ours at a dock; it turned its bow instead and lay there for good."""
        om = sea(land=[(40, 40, 46, 60)])
        other = hull.hull_tiles(0)
        boat = Boat(om, 190, 200, 4, [(193, 192, other), (187, 211, other)])
        took = boat.sail(Pilot(), [(230, 206)], foes=[Foe(193, 192), Foe(187, 211)], arrival_r=6.0)
        self.assertIsNotNone(took)

    def test_a_thread_is_not_gone_back_to(self):
        """Ticks come every tile or two: past a bend or its end the ship sailed back for the tile it had missed."""
        boat, pilot = Boat(sea(), 206, 273, 0), Pilot()
        pilot._rel = 0
        pilot._thread = [(208, 275, 0), (207, 274, 0), *((207, y, 0) for y in range(273, 255, -1))]
        self.assertEqual(pilot._along_thread((206, 273), 0, [(207, 200)], 2.0, boat.room(), 0.0), "[ForwardRight")
        pilot._thread = [(206, 275, 0), (206, 274, 0)]
        self.assertIsNone(pilot._along_thread((206, 273), 0, [(207, 200)], 2.0, boat.room(), 0.0))

    def test_a_berth_the_hull_only_fits_one_way_round_is_taken_or_called_near_enough(self):
        """Seed 18: a berth at DTF's dock that wants the ship east-west; it backed and filled there for half an hour."""
        om = sea(land=[(40, 52, 60, 60)])               # a quay along y 208
        for arrival_r in (2.0, 1.0):
            with self.subTest(arrival_r=arrival_r):
                boat = Boat(om, 200, 180, 4)
                self.assertIsNotNone(boat.sail(Pilot(), [(200, 205)], arrival_r=arrival_r, within=25.0))
                self.assertGreaterEqual(boat.y, 199)
        boat = Boat(om, 200, 180, 4)                    # and one it can't reach at all
        self.assertIsNotNone(boat.sail(Pilot(), [(200, 209)], arrival_r=2.0, within=30.0))

    def test_a_ship_with_no_tile_to_go_lies_still_and_looks_again(self):
        om = sea()
        h = hull.hull_tiles(PROM_NIGHT)
        walls = [(200 + dx, 200 + dy, h) for dx, dy in ((-5, 0), (5, 0), (0, -12), (0, 12))]
        boat, pilot = Boat(om, 200, 200, 0, walls), Pilot()
        self.assertIsNone(boat.sail(pilot, [(240, 200)], within=12.0))
        self.assertEqual((boat.x, boat.y), (200, 200))
        self.assertIsNotNone(pilot.boxed_t)
        self.assertEqual(pilot.stall_count, 0)              # nothing was refused: there was nothing to try
        boat.hulls = []
        self.assertIsNotNone(boat.sail(pilot, [(240, 200)], within=20.0))

    def test_boxed_in_by_what_is_not_there_the_server_is_asked(self):
        """Live 2027-01-01 21:10:29: no move fitted by a map that had two tiles of land under the hull, none was tried for four
        minutes, and the first one the user said went."""
        for came in ((0, 1), (1, 1), None):
            with self.subTest(came=came):
                boat, pilot = Boat(sea(), 200, 200, 4), Pilot()
                if came is not None:
                    pilot.step((200 - came[0], 200 - came[1]), 4, [(200, 300)], arrival_r=2.0, final=True, room=boat.room(), now=-3.0)
                for _ in range(int(40 / TICK)):
                    room = boat.room()
                    room.block(200, 200, {(0, 0), (-1, 1)})         # what the runner takes for land
                    act = pilot.step((boat.x, boat.y), boat.f, [(260, 200)], arrival_r=2.0, final=True, room=room, now=boat.t)
                    if act.arrived:
                        break
                    if act.command:
                        boat.take(act.command)
                    boat.advance(TICK)
                moves = [c for c in boat.sent if c != "[Stop"]
                self.assertEqual(moves[0], {(0, 1): "[Backward", (1, 1): "[BackwardRight", None: "[Backward"}[came])
                self.assertTrue(act.arrived)

    def test_in_a_flight_a_plan_is_given_up_only_for_one_that_is_much_better(self):
        """Bow on for 20 s is the plan in hand: a way of 18.5 s is no reason to change it with a player ship after us."""
        for fled, other_s, goes in ((False, 18.5, "[ForwardLeft"), (True, 18.5, "[Forward"), (True, 17.0, "[ForwardLeft")):
            with self.subTest(fled=fled, other_s=other_s):
                pilot, cost = Pilot(), {"[Forward": 20.0, "[ForwardLeft": other_s}
                pilot.fled, pilot._plan = fled, ("[Forward", math.inf, "[Forward")
                with mock.patch.object(pilot, "_weigh", lambda cmd, *a: (cost.get(cmd, 99.0), 1.6, cmd, [(0, 0), (0, -1)])):
                    self.assertEqual(pilot._next((200, 200), 0, [(200, 80)], 2.0, None, (), False, 0.0), goes)

    def test_the_seam_of_the_map_is_no_move(self):
        pilot = Pilot()
        for at in ((ocean_nav.WRAP_WEST_X, 500), (ocean_nav.WRAP_EAST_X, 500)):
            pilot._note(at, 0, 1.0)
        self.assertIsNone(pilot._came)
        pilot = Pilot()
        for at in ((500, 30), (500, 6111)):
            pilot._note(at, 0, 1.0)
        self.assertIsNone(pilot._came)

    def test_boxed_in_for_real_every_way_is_tried_and_none_is_a_stall(self):
        h = hull.hull_tiles(PROM_NIGHT)
        boat, pilot = Boat(sea(), 200, 200, 0, [(200 + dx, 200 + dy, h) for dx, dy in ((-5, 0), (5, 0), (0, -12), (0, 12))]), Pilot()
        self.assertIsNone(boat.sail(pilot, [(240, 200)], within=14.0))
        self.assertEqual(len({c for c in boat.sent if c != "[Stop"}), 8)
        self.assertEqual((boat.x, boat.y, pilot.stall_count), (200, 200, 0))
        self.assertGreater(boat.t - pilot.boxed_t, 12.0)        # (what calls the user)

    def test_a_ship_that_gets_away_by_a_thread_is_boxed_in_no_more(self):
        """The runner calls for help when a ship has been boxed in for 20 s: it did with the ship long under way."""
        h = hull.hull_tiles(PROM_NIGHT)
        walls = [(200 + dx, 200 + dy, h) for dx, dy in ((-5, 0), (5, 0), (0, -12), (0, 12))]
        boat, pilot = Boat(sea(), 200, 200, 0, walls), Pilot()
        foe = [Foe(205, 200)]
        boat.sail(pilot, [(200, 260)], within=3.0, foes=foe)
        self.assertIsNotNone(pilot.boxed_t)
        boat.hulls = walls[:3]
        pilot._thread_none_t = -math.inf                    # a thread is due to be looked for just as the way opens
        boat.sail(pilot, [(200, 260)], within=1.5, foes=foe)
        self.assertGreater(boat.y, 200)
        self.assertIsNone(pilot.boxed_t)

    def test_a_refused_way_is_noticed_and_another_taken(self):
        """Something we can't see blocks the bow: nothing tells us but the ship lying still."""
        om = sea()
        boat, pilot = Boat(om, 200, 200, 0, [(200, 185, hull.hull_tiles(0))]), Pilot()
        stalls, arrived, t0 = 0, False, boat.t
        while not arrived and boat.t - t0 < 40:
            act = pilot.step((boat.x, boat.y), boat.f, [(200, 150)], arrival_r=3.0, final=True,
                             room=hull.HullRoom(om, PROM_NIGHT, (boat.x, boat.y), ()), now=boat.t)
            stalls, arrived = stalls + act.stalled, act.arrived
            if act.command:
                boat.take(act.command)
            boat.advance(TICK)
        self.assertTrue(arrived)
        self.assertGreaterEqual(stalls, 1)

    @unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
    def test_what_refused_her_once_is_gone_round(self):
        """Live 2027-01-02 11:59:43-12:00:18: a wave at 3905,1368, water by the map, refused her eight times in 35 s."""
        om = ocean_nav.OceanMap.load()
        for start in ((3910, 1374), (3913, 1371), (3907, 1375)):
            with self.subTest(start=start):
                boat, pilot = Boat(om, *start, 0, [(3905, 1368, frozenset({(0, 0)}))]), Pilot()
                route, stalls, t0 = om.route(start, (3743, 1292), min_clearance=2), 0, boat.t
                while boat.x > 3880 and boat.t - t0 < 40:
                    while len(route) > 1 and ocean_nav.ocean_cheb(route[0], (boat.x, boat.y)) <= 8:
                        route.pop(0)
                    act = pilot.step((boat.x, boat.y), boat.f, route, arrival_r=3.0, final=False,
                                     room=hull.HullRoom(om, PROM_NIGHT, (boat.x, boat.y), ()), now=boat.t)
                    stalls += act.stalled
                    if act.command:
                        boat.take(act.command)
                    boat.advance(TICK)
                self.assertLessEqual(boat.x, 3880)
                self.assertLessEqual(stalls, 2)
                self.assertLess(boat.t - t0, 25)

    def test_a_pause_for_other_work_is_no_refused_turn(self):
        boat, pilot = Boat(sea(), 200, 200, 0), Pilot()
        act = pilot.step((200, 200), 0, [(200, 260)], arrival_r=2.0, final=True, room=boat.room(), now=boat.t)
        self.assertIn(act.command, TURNS)
        act = pilot.step((200, 200), 0, [(200, 260)], arrival_r=2.0, final=True, room=boat.room(), now=boat.t + 30)
        self.assertFalse(act.stalled)
        self.assertEqual(pilot.stall_count, 0)


class TimeTo(unittest.TestCase):
    def test_a_diagonal_costs_as_much_as_a_straight_line_and_the_bow_decides(self):
        self.assertAlmostEqual(time_to(0, -20, 0), 20 * AHEAD_S)
        self.assertAlmostEqual(time_to(20, -20, 0), 20 * AHEAD_S)
        self.assertGreater(time_to(0, 20, 0), 20 * AHEAD_S)
        self.assertLess(time_to(0, 60, 0), 60 * 0.332)      # far astern: turning beats going backward
        self.assertAlmostEqual(time_to(0, 2, 0), 2 * 0.332)  # two tiles: backing does
        # with a quarter of the speed gone the tiles take longer and the turns don't: it turns sooner
        self.assertAlmostEqual(time_to(0, -20, 0, 4 / 3), 20 * AHEAD_S * 4 / 3)
        backs = [next(n for n in range(1, 60) if time_to(0, n, 0, slow) < n * 0.332 * slow - 1e-9) for slow in (1.0, 4 / 3)]
        self.assertLess(backs[1], backs[0])


class ThreadOverTheSeam(unittest.TestCase):
    def test_a_step_named_from_the_other_side_of_the_map_is_still_ours(self):
        """Seed 5: x 31 and 4699 are one place; taken for two, the ship turned left and right there for an hour."""
        p = Pilot()
        p._thread = [(4699, 1704, 4), (32, 1705, 4)]

        class Room:
            def room(self, *_):
                return 1
        self.assertEqual(p._along_thread((31, 1704), 4, [(38, 1710)], 2.0, Room(), 0.0), "[ForwardLeft")


if __name__ == "__main__":
    unittest.main()
