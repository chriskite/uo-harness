"""Offline unit & real-map tests for harness/ocean_nav.py and harness/boat_ctl.py."""
import heapq
import math
import os
import sys
import tempfile
import time
import unittest
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boat_ctl  # noqa: E402
import dockmasters  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402

OPEN_SEA = (4220, 1350)           # mid-ocean off the DTF launch point


class _SearchWork:
    """Counts the A* heap pops made inside the block: 0 means the call searched nothing."""

    def __enter__(self):
        self.pops = 0
        real = heapq.heappop

        def counted(heap):
            self.pops += 1
            return real(heap)

        self._patch = mock.patch.object(ocean_nav.heapq, "heappop", counted)
        self._patch.start()
        return self

    def __exit__(self, *exc):
        self._patch.stop()


def _track_gap(pos, legs, threat) -> float:
    """Closest the ship comes to `threat` sailing from `pos` along `legs` (it starts in the first
    waypoint's cell, so its track runs from where it is to each waypoint after that one)."""
    track = [pos] + list(legs[1:] if len(legs) > 1 else legs)
    gap = math.inf
    for a, b in zip(track, track[1:]):
        dx, dy = ocean_nav.wrap_dx(a[0], b[0]), b[1] - a[1]
        steps = max(1, int(math.hypot(dx, dy)))
        for i in range(steps + 1):
            p = (a[0] + dx * i / steps, a[1] + dy * i / steps)
            gap = min(gap, ocean_nav.ocean_dist(p, threat))
    return gap


def _cove_behind_a_mouth() -> "ocean_nav.OceanMap":
    """Open sea (cells x 5..39) and a 6x6-cell cove (x 44..49) joined by a 2-cell-wide mouth at
    cells x 40..43, y 19..20: a hull moored at (168, 80) plugs it."""
    sailable = np.zeros((40, 60), dtype=np.bool_)
    sailable[5:35, 5:40] = True
    sailable[17:23, 44:50] = True
    sailable[19:21, 40:44] = True
    return ocean_nav.OceanMap.from_sailable(sailable)


def _two_basins(wide_gap: bool) -> "ocean_nav.OceanMap":
    """80x40-cell sea cut by a 4-cell-thick north-south wall. A one-cell-wide channel pierces
    it on the straight line between the basins; `wide_gap` also opens a 10-cell passage south."""
    sailable = np.ones((40, 80), dtype=np.bool_)
    sailable[:, 38:42] = False
    sailable[20, 38:42] = True
    if wide_gap:
        sailable[28:38, 38:42] = True
    return ocean_nav.OceanMap.from_sailable(sailable)


class TestOceanNavSynthetic(unittest.TestCase):
    def test_wrap_math(self):
        # Shortest delta across verified 4699 <-> 31 East-West wrap (width 4668)
        self.assertEqual(ocean_nav.wrap_dx(4690, 40), 18)
        self.assertEqual(ocean_nav.wrap_dx(40, 4690), -18)
        self.assertAlmostEqual(ocean_nav.ocean_dist((4690, 325), (40, 325)), 18.0, places=2)
        self.assertEqual(ocean_nav.ocean_dir((4690, 325), (40, 325)), 2)   # East
        self.assertEqual(ocean_nav.ocean_dir((40, 325), (4690, 325)), 6)   # West

    def test_wrap_math_north_and_south(self):
        """The exact tiles of the crossings in 20270101_182223: 30 -> 6111 bound north, 6112 -> 31 bound south, no tile gained."""
        for a, b in ((30, 6111), (31, 6112)):
            self.assertEqual((ocean_nav.wrap_dy(a, b), ocean_nav.wrap_dy(b, a)), (0, 0))
        self.assertEqual((ocean_nav.wrap_y(29), ocean_nav.wrap_y(30), ocean_nav.wrap_y(6112), ocean_nav.wrap_y(6113)), (6110, 30, 6112, 32))
        self.assertEqual(ocean_nav.ocean_offset((4176, 45), (4180, 6100)), (4, -26))
        self.assertEqual(ocean_nav.ocean_cheb((4690, 45), (40, 6100)), 26)
        self.assertEqual(ocean_nav.ocean_dir((4176, 45), (4176, 6100)), 0)   # North
        self.assertEqual(ocean_nav.ocean_dir((4176, 6100), (4176, 45)), 4)   # South
        self.assertEqual(ocean_nav.wrap_dy(108, 3100), 2992)                 # the long way on our side is the shorter here

    def test_route_detours_around_island_and_npc_hazard(self):
        # 60x40 cell synthetic ocean (240x160 tiles) with an island in the middle
        sailable = np.ones((40, 60), dtype=np.bool_)
        sailable[14:26, 26:34] = False  # island blocking straight east-west line at y=80
        om = ocean_nav.OceanMap.from_sailable(sailable)

        path = om.route((40, 80), (200, 80), allow_wrap=False, min_clearance=2)
        self.assertIsNotNone(path)
        self.assertGreater(len(path), 2)
        # Every waypoint stays on sailable water
        for x, y in path:
            self.assertTrue(om.is_sailable(x, y, 1), f"non-sailable waypoint {(x, y)}")

        # Now place a strong NPC-ship hazard in the middle of open water at (120, 40)
        open_grid = np.ones((40, 60), dtype=np.bool_)
        om_open = ocean_nav.OceanMap.from_sailable(open_grid)
        hz = ocean_nav.Hazard(120, 80, radius=28, weight=80.0, hard=False)
        detour = om_open.route((40, 80), (200, 80), hazards=[hz], allow_wrap=False, min_clearance=2)
        self.assertIsNotNone(detour)
        min_d = min(math.hypot(x - 120, y - 80) for x, y in detour)
        self.assertGreaterEqual(min_d, 22.0, f"route passed too close to NPC ship hazard: {min_d:.1f}t")

    def test_evasion_flees_opposite_player_ship_into_open_water(self):
        sailable = np.ones((120, 120), dtype=np.bool_)
        # Put a continent blocking the whole north half (y < 160 tiles)
        sailable[:40, :] = False
        om = ocean_nav.OceanMap.from_sailable(sailable)

        # Player ship is to our East at (320, 240); we are at (240, 240)
        wp = om.evasion_waypoint((240, 240), [(320, 240)], dist=120, min_clearance=3)
        self.assertIsNotNone(wp)
        # Must move further from the threat and stay in open water
        self.assertGreater(ocean_nav.ocean_dist(wp, (320, 240)), ocean_nav.ocean_dist((240, 240), (320, 240)) + 80)
        self.assertGreaterEqual(om.clearance_tiles(wp[0], wp[1]), 12)

    def test_reachable_is_a_lookup_and_unconnected_water_is_never_searched(self):
        sailable = np.ones((40, 60), dtype=np.bool_)
        sailable[10:20, 10:20] = False
        sailable[13:17, 13:17] = True       # a lake ringed by land
        om = ocean_nav.OceanMap.from_sailable(sailable)
        sea, far_sea, lake = (200, 100), (30, 150), (58, 58)
        self.assertTrue(om.reachable(sea, far_sea))
        self.assertFalse(om.reachable(sea, lake))
        self.assertTrue(om.reachable((54, 54), (66, 66)))    # within the lake
        with _SearchWork() as work:
            self.assertIsNone(om.route(sea, lake))
            self.assertIsNone(om.route(sea, lake, hazards=[ocean_nav.Hazard(100, 100, 30)]))
        self.assertEqual(work.pops, 0)

    def test_one_cell_channel_is_sailed_when_it_is_the_only_way(self):
        om = _two_basins(wide_gap=False)
        path = om.route((40, 82), (280, 82), allow_wrap=False, min_clearance=2, simplify=False)
        self.assertIsNotNone(path, "the only water between the basins is one cell wide: still a route")
        self.assertIn(om.to_world(40, 20), path)             # through the channel
        for x, y in path:
            self.assertTrue(om.is_sailable(x, y, 1), f"non-sailable waypoint {(x, y)}")

    def test_wide_water_is_preferred_to_a_one_cell_channel(self):
        om = _two_basins(wide_gap=True)
        path = om.route((40, 82), (280, 82), allow_wrap=False, min_clearance=2, simplify=False)
        self.assertIsNotNone(path)
        tight = [(x, y) for x, y in path if not om.is_sailable(x, y, 2)]
        self.assertEqual(tight, [], "took the one-cell channel although a 40-tile passage is 60 tiles south")

    def test_failed_search_is_remembered_until_its_inputs_change(self):
        om = _two_basins(wide_gap=False)
        start, goal = (40, 82), (280, 82)
        hull = [ocean_nav.Hazard(160, 82, radius=14.0, weight=250.0, hard=True, kind="ship_hull")]
        self.assertIsNone(om.route(start, goal, hazards=hull, allow_wrap=False))     # channel sealed
        with _SearchWork() as work:
            # Asked again every tick, and with an NPC ship drifting by: the hull still seals it
            self.assertIsNone(om.route(start, goal, hazards=hull, allow_wrap=False))
            drifting = hull + [ocean_nav.Hazard(60, 40, radius=28.0, weight=45.0)]
            self.assertIsNone(om.route(start, goal, hazards=drifting, allow_wrap=False, min_clearance=1))
        self.assertEqual(work.pops, 0)
        self.assertIsNotNone(om.route(start, goal, allow_wrap=False), "hull gone: the channel is open again")

        # A search that ran out of budget is remembered for that budget only
        self.assertIsNone(om.route(start, goal, allow_wrap=False, max_expansions=5))
        with _SearchWork() as work:
            self.assertIsNone(om.route(start, goal, allow_wrap=False, max_expansions=5))
        self.assertEqual(work.pops, 0)
        self.assertIsNotNone(om.route(start, goal, allow_wrap=False))

    def test_route_to_goal_under_heavy_player_zone_stays_cheap(self):
        # A radius-100 player zone over the goal used to cost the search its whole budget
        om = ocean_nav.OceanMap.from_sailable(np.ones((150, 150), dtype=np.bool_))
        zone = [ocean_nav.Hazard(520, 300, radius=100.0, weight=140.0, kind="player_recent")]
        with _SearchWork() as work:
            path = om.route((60, 300), (500, 300), hazards=zone, allow_wrap=False)
        self.assertIsNotNone(path)
        self.assertLess(work.pops, om.w * om.h // 4, "search flooded open water instead of following the block path")

    def test_evasion_in_a_strait_runs_along_it_away_from_the_threat(self):
        # 3-cell-wide east-west strait (12 tiles): every open-water ray hits the shore at once
        sailable = np.zeros((40, 80), dtype=np.bool_)
        sailable[18:21, 5:75] = True
        sailable[5:35, 5:25] = True          # basin at the west end
        om = ocean_nav.OceanMap.from_sailable(sailable)
        pos, threat = (200, 78), (260, 78)
        wp = om.evasion_waypoint(pos, [threat], dist=100)
        self.assertIsNotNone(wp, "a ship in a strait must still be given somewhere to run")
        self.assertLess(wp[0], pos[0], f"fled towards the threat: {wp}")
        self.assertGreater(ocean_nav.ocean_dist(wp, threat), ocean_nav.ocean_dist(pos, threat) + 30)
        self.assertTrue(om.is_sailable(wp[0], wp[1], 1))
        self.assertIsNotNone(om.route(pos, wp, allow_wrap=False))

    def test_evasion_follows_a_bent_creek_no_straight_ray_can(self):
        # One-cell creek: 5 cells west of the ship, then 20 cells south into a pond
        sailable = np.zeros((50, 40), dtype=np.bool_)
        sailable[10, 15:26] = True
        sailable[10:31, 15] = True
        sailable[31:40, 10:21] = True
        om = ocean_nav.OceanMap.from_sailable(sailable)
        pos, threat = (82, 42), (102, 42)    # ship at cell (20, 10), threat 20 tiles east in the creek mouth
        wp = om.evasion_waypoint(pos, [threat], dist=100)
        self.assertIsNotNone(wp)
        self.assertGreater(wp[1], 60, f"expected a point down the creek, got {wp}")
        self.assertGreater(ocean_nav.ocean_dist(wp, threat), ocean_nav.ocean_dist(pos, threat))
        self.assertIsNotNone(om.route(pos, wp, allow_wrap=False))

    def test_evasion_is_none_only_when_boxed_in(self):
        sailable = np.zeros((20, 20), dtype=np.bool_)
        sailable[10, 8:11] = True            # three cells of water in a row
        om = ocean_nav.OceanMap.from_sailable(sailable)
        self.assertIsNone(om.evasion_waypoint((38, 42), [(42, 42)], dist=100))
        self.assertIsNone(om.evasion_route((38, 42), [(42, 42)], dist=100))

    def test_goal_under_a_moored_hull_ends_on_the_free_water_beside_it(self):
        om = ocean_nav.OceanMap.from_sailable(np.ones((60, 60), dtype=np.bool_))
        hull_at, goal = (200, 120), (198, 122)
        hull = [ocean_nav.Hazard(hull_at[0], hull_at[1], radius=14.0, weight=250.0, hard=True, kind="ship_hull")]
        with _SearchWork() as work:
            path = om.route((40, 120), goal, hazards=hull, allow_wrap=False)
        self.assertIsNotNone(path, "a hull moored over the goal made it unroutable")
        end = path[-1]
        self.assertNotEqual(end, om.to_world(*om.to_cell(*goal)), "the caller must see the goal moved")
        self.assertGreater(ocean_nav.ocean_dist(end, hull_at), 14.0 - ocean_nav.CELL)
        self.assertLess(ocean_nav.ocean_dist(end, hull_at), 14.0 + 2 * ocean_nav.CELL, "not the nearest free water")
        self.assertLess(end[0], hull_at[0], "ended on the far side of the hull from the ship")
        self.assertLess(work.pops, 400)

    def test_end_walled_in_by_a_hull_is_refused_without_a_search(self):
        om = _cove_behind_a_mouth()
        sea, cove = (40, 80), (194, 82)
        self.assertIsNotNone(om.route(sea, cove, allow_wrap=False))
        hull = [ocean_nav.Hazard(168, 80, radius=14.0, weight=250.0, hard=True, kind="ship_hull")]
        with _SearchWork() as work:
            # The goal is walled in: whatever moves (the ship, the hull by a tile), no search runs
            self.assertIsNone(om.route(sea, cove, hazards=hull, allow_wrap=False))
            self.assertIsNone(om.route((72, 100), cove, hazards=hull, allow_wrap=False))
            nudged = [ocean_nav.Hazard(169, 80, radius=14.0, weight=250.0, hard=True, kind="ship_hull")]
            self.assertIsNone(om.route((104, 60), cove, hazards=nudged, allow_wrap=False))
            # ... and so is a ship lying in the cove
            self.assertIsNone(om.route(cove, sea, hazards=hull, allow_wrap=False))
        self.assertEqual(work.pops, 0)

    def test_evasion_route_keeps_its_distance_from_every_threat(self):
        om = ocean_nav.OceanMap.from_sailable(np.ones((120, 120), dtype=np.bool_))
        pos = (240, 240)
        threats = [(270, 240), (240, 190), (170, 300)]       # east 30, north 50, south-west 92
        legs = om.evasion_route(pos, threats, dist=100)
        self.assertIsNotNone(legs)
        self.assertEqual(om.evasion_waypoint(pos, threats, dist=100), legs[-1])
        self.assertTrue(om.is_sailable(legs[-1][0], legs[-1][1], 1))
        self.assertGreater(min(ocean_nav.ocean_dist(legs[-1], th) for th in threats), 30 + 8 - 0.01)
        for th in threats:
            self.assertGreaterEqual(_track_gap(pos, legs, th), 0.75 * ocean_nav.ocean_dist(pos, th),
                                    f"escape closes on the threat at {th}: {legs}")

    def test_evasion_stops_short_of_a_hull_that_plugs_the_strait(self):
        # 3-cell strait again; an NPC hull lies across it 60 tiles west, the threat is 60 tiles east
        sailable = np.zeros((40, 80), dtype=np.bool_)
        sailable[18:21, 5:75] = True
        om = ocean_nav.OceanMap.from_sailable(sailable)
        pos, threat, hull_at = (200, 78), (260, 78), (140, 78)
        hull = [ocean_nav.Hazard(hull_at[0], hull_at[1], radius=14.0, weight=250.0, hard=True, kind="ship_hull")]
        legs = om.evasion_route(pos, [threat], hazards=hull, dist=100)
        self.assertIsNotNone(legs, "40 tiles of free strait lie between the ship and the hull")
        self.assertGreater(legs[-1][0], hull_at[0] + 14.0 - ocean_nav.CELL, f"waypoint beyond the hull: {legs[-1]}")
        self.assertGreater(_track_gap(pos, legs, hull_at), 14.0 - ocean_nav.CELL)
        self.assertEqual(om.evasion_waypoint(pos, [threat], hazards=hull, dist=100), legs[-1])

    def test_cache_that_cannot_be_written_leaves_no_temp_file(self):
        om = ocean_nav.OceanMap.from_sailable(np.ones((8, 8), dtype=np.bool_))
        with tempfile.TemporaryDirectory() as folder:
            target = os.path.join(folder, "grid.npz")
            # What Windows does while another process holds the cache file open
            with mock.patch.object(ocean_nav.os, "replace", side_effect=PermissionError("in use")):
                ocean_nav._save_cache(target, om.clearance, om._graph(), (1, 2, 3))
            self.assertEqual(os.listdir(folder), [])
            ocean_nav._save_cache(target, om.clearance, om._graph(), (1, 2, 3))
            self.assertEqual(os.listdir(folder), ["grid.npz"])


class TestBoatHelm(unittest.TestCase):
    def test_relative_commands_and_turning(self):
        # Facing East (2): East -> [Forward, NE -> [ForwardLeft, SE -> [ForwardRight
        self.assertEqual(boat_ctl.relative_command(2, 2, leg_tiles=50), "[Forward")
        self.assertEqual(boat_ctl.relative_command(2, 1, leg_tiles=50), "[ForwardLeft")
        self.assertEqual(boat_ctl.relative_command(2, 3, leg_tiles=50), "[ForwardRight")
        # Long leg North (0) while facing East (2): turn left for 2x forward speed
        self.assertEqual(boat_ctl.relative_command(2, 0, leg_tiles=40, can_turn=True), "[TurnLeft")
        # Short leg North (0) while facing East (2): strafe [Left instead of wasting a turn
        self.assertEqual(boat_ctl.relative_command(2, 0, leg_tiles=10, can_turn=True), "[Left")
        # Tight shoreline (can_turn=False): strafe [Right instead of rotating hull into land
        self.assertEqual(boat_ctl.relative_command(2, 4, leg_tiles=40, can_turn=False), "[Right")

    def test_helm_turn_cruise_brake_and_stall_recovery(self):
        helm = boat_ctl.BoatHelm(stall_s=1.5, block_ttl_s=30.0)
        # Facing North (0), target is 100 tiles East (2) -> issues [TurnRight
        a1 = helm.step((500, 500), 0, (600, 500), now=10.0)
        self.assertEqual(a1.command, "[TurnRight")
        # While server hasn't confirmed facing change yet -> wait without spamming
        a2 = helm.step((500, 500), 0, (600, 500), now=10.4)
        self.assertIsNone(a2.command)
        self.assertTrue(a2.waiting_turn)
        # Facing confirms East (2) -> immediately issues [Forward
        a3 = helm.step((500, 500), 2, (600, 500), now=10.6)
        self.assertEqual(a3.command, "[Forward")
        # Steady progress -> no redundant command spam
        a4 = helm.step((506, 500), 2, (600, 500), now=11.6)
        self.assertIsNone(a4.command)
        # Stall: no movement from (506, 500) for >= 1.5s -> stops, records blocked hazard, enters backoff
        a5 = helm.step((506, 500), 2, (600, 500), now=13.3)
        self.assertTrue(a5.stalled)
        self.assertEqual(a5.command, "[Stop")
        self.assertEqual(len(helm.blocked_hazards(now=13.3)), 1)
        # Next tick issues [Backward backoff
        a6 = helm.step((506, 500), 2, (600, 500), now=13.5)
        self.assertEqual(a6.command, "[Backward")
        # After backoff expires -> stops cleanly
        a7 = helm.step((502, 500), 2, (600, 500), now=14.8)
        self.assertEqual(a7.command, "[Stop")
        # Approaching waypoint at high forward speed brakes early and marks arrived once stopped
        helm.reset()
        a8 = helm.step((590, 500), 2, (600, 500), arrival_r=4.0, speed_tps=6.2, now=20.0)
        self.assertEqual(a8.command, "[Forward")
        a9 = helm.step((595, 500), 2, (600, 500), arrival_r=4.0, speed_tps=6.2, now=20.8)
        self.assertEqual(a9.command, "[Stop")
        a10 = helm.step((597, 500), 2, (600, 500), arrival_r=4.0, speed_tps=0.0, now=21.2)
        self.assertTrue(a10.arrived)

    def test_reset_gives_the_next_leg_a_fresh_stall_budget_and_keeps_known_obstacles(self):
        helm = boat_ctl.BoatHelm(stall_s=1.0)
        t = 10.0
        # Six stalls on the spot, as on a leg the runner abandons at its stall limit
        while helm.stall_count < 6:
            helm.step((100, 100), 0, (100, 20), now=t)
            t += 0.5
        blocked = helm.blocked_hazards(now=t)
        self.assertGreaterEqual(len(blocked), 1)

        helm.reset()
        self.assertEqual(helm.stall_count, 0)
        self.assertEqual(helm.blocked_hazards(now=t), blocked, "the next route must still avoid what blocked this one")
        # The new leg may turn its bow again (a helm that remembers stalls refuses to) ...
        first = helm.step((100, 100), 0, (200, 100), now=t)
        self.assertEqual(first.command, "[TurnRight")
        # ... and its first bump is a first bump: pull straight back, not the repeated-bump side-strafe
        t += 0.2
        helm.step((100, 100), 2, (200, 100), now=t)
        stalled = boat_ctl.HelmAction()
        while not stalled.stalled:
            t += 0.5
            stalled = helm.step((100, 100), 2, (200, 100), now=t)
        self.assertEqual(helm.stall_count, 1)
        self.assertEqual(helm.step((100, 100), 2, (200, 100), now=t + 0.1).command, "[Backward")

    def test_refused_turn_is_a_stall_and_is_not_sent_again(self):
        helm = boat_ctl.BoatHelm()
        pos, facing, waypoint = (500, 500), 0, (600, 500)     # the server never turns or moves the hull
        self.assertEqual(helm.step(pos, facing, waypoint, now=10.0).command, "[TurnRight")
        refused = helm.step(pos, facing, waypoint, now=10.0 + boat_ctl.TURN_WAIT_S + 0.1)
        self.assertTrue(refused.stalled, "an unconfirmed turn must count as a stall")
        self.assertEqual(refused.command, "[Right", "strafe towards the waypoint instead of turning again")

        sent = ["[TurnRight", refused.command]
        t = 11.5
        while t < 60.0 and helm.stall_count < 6:
            act = helm.step(pos, facing, waypoint, now=t)
            if act.command:
                sent.append(act.command)
            t += 0.25
        self.assertGreaterEqual(helm.stall_count, 6, "a hull that can neither turn nor move never reached the stall limit")
        self.assertEqual(sent.count("[TurnRight") + sent.count("[TurnLeft"), 1, f"turn re-sent: {sent}")

        # After a reset the next leg may try one turn; refused again, it is counted again
        helm.reset()
        self.assertEqual(helm.step(pos, facing, waypoint, now=t).command, "[TurnRight")
        again = helm.step(pos, facing, waypoint, now=t + boat_ctl.TURN_WAIT_S + 0.1)
        self.assertTrue(again.stalled)
        self.assertEqual(helm.stall_count, 1)


@unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
class TestOceanNavRealMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t0 = time.perf_counter()
        cls.om = ocean_nav.OceanMap.load()
        cls.load_ms = (time.perf_counter() - t0) * 1000.0

    def _way(self, start, goal, **kw):
        """(tiles of the route by the larger axis, whether it crosses the north seam)."""
        path = self.om.route(start, goal, **kw)
        self.assertIsNotNone(path)
        legs = list(zip(path, path[1:]))
        return sum(ocean_nav.ocean_cheb(a, b) for a, b in legs), any(abs(b[1] - a[1]) > 3000 for a, b in legs)

    def test_the_far_side_is_open_water_to_the_seam_and_the_rows_past_it_show_the_other_side(self):
        tiles = self.om.tiles
        self.assertTrue(tiles[ocean_nav.SOUTH_Y:ocean_nav.WRAP_SOUTH_Y, :4734].all())
        for y, over in ((29, 6110), (0, 6081), (6113, 32), (6143, 62)):
            self.assertTrue((tiles[y] == tiles[over]).all(), y)
        self.assertFalse(tiles[6120, 3750])                     # the shore at 3750,39, which a hull at y 6112 would reach

    def test_a_route_crosses_the_north_seam_where_that_is_shorter_and_not_where_it_is_not(self):
        for start, goal, tiles, over in (
                ((4193, 45), (4193, 6000), 140, True), ((4193, 6000), (4193, 45), 140, True),
                # from Winter Harbor to the north of Outpost; its own bay opens to the south only (test_no_ship_passes_under_a_bridge)
                ((4193, 45), (3140, 400), 1400, True), ((4193, 45), (3092, 573), 3300, False),
                ((200, 500), (200, 4040), 2600, True),
                ((4121, 43), (4400, 60), 300, False),
                # 3,141 tiles on our side, 2,940 over the seam: a near tie stays
                ((200, 900), (200, 4040), 3200, False)):
            with self.subTest(start=start, goal=goal):
                n, crossed = self._way(start, goal)
                self.assertEqual(crossed, over)
                self.assertLess(n, tiles)

    def test_a_ship_in_the_way_along_the_north_edge_is_passed_over_the_seam(self):
        ship = [ocean_nav.Hazard(3300, 58, radius=37.0, weight=10.0)]
        self.assertFalse(self._way((3160, 60), (3420, 40))[1])
        n, crossed = self._way((3160, 60), (3420, 40), hazards=ship)
        self.assertTrue(crossed)
        self.assertLess(n, 300)

    def test_a_hard_hazard_reaches_over_the_north_seam(self):
        wall = [ocean_nav.Hazard(x, 6100, radius=40.0, hard=True) for x in range(2000, 2300, 40)]
        path = self.om.route((2150, 120), (2150, 5950), hazards=wall)
        self.assertTrue(all(ocean_nav.ocean_dist(p, (hz.x, hz.y)) > 36 for p in path for hz in wall))

    def test_an_escape_goes_over_the_north_seam_where_it_gains(self):
        end = self.om.evasion_waypoint((3000, 60), [(3000, 110)])
        self.assertTrue(ocean_nav.far_side(end[1]), end)
        self.assertGreater(ocean_nav.ocean_dist(end, (3000, 110)), 150)
        # from a ship beside us west along our side is as good as north over the seam: it stays
        self.assertFalse(ocean_nav.far_side(self.om.evasion_waypoint((2000, 60), [(2070, 60)])[1]))

    def test_the_way_back_from_the_far_side_is_over_the_nearer_border(self):
        for pos, y in (((4292, 5963), 74), ((2000, 5200), 74), ((4292, 4300), 4090)):
            self.assertEqual(self.om.ways_home(pos)[0][1], y)
            self.assertEqual(self.om.patrol_waypoint(pos)[1], y)

    def test_no_ship_passes_under_a_bridge(self):
        """Live 2027-01-02 12:07:36-12:09:42: two minutes at the Outpost's, whose walls stand at z 58-92 over open water."""
        self.assertFalse(self.om.tiles[483, 3142:3147].any())
        path = self.om.route((3142, 489), (3140, 360), min_clearance=2)
        self.assertTrue(path is None or not any(3136 <= x <= 3150 and 470 <= y <= 486 for x, y in path))

    def test_all_seeded_friendly_dockmasters_have_a_route_from_open_sea(self):
        dms = dockmasters.load_seed()
        self.assertGreaterEqual(len(dms), 29)
        no_approach, no_route, slow = [], [], []
        for dm in dms:
            ap = self.om.approach_point((dm["x"], dm["y"]), min_clearance=2, max_radius=24)
            if ap is None:
                no_approach.append((dm["name"], dm["x"], dm["y"]))
                continue
            t0 = time.perf_counter()
            path = self.om.route(OPEN_SEA, ap, allow_wrap=True, min_clearance=2)
            dt_ms = (time.perf_counter() - t0) * 1000.0
            if not path or path[-1] != self.om.to_world(*self.om.to_cell(*ap)) or not self.om.reachable(OPEN_SEA, ap):
                no_route.append((dm["name"], ap))
            elif not all(self.om.is_sailable(x, y, 1) for x, y in path):
                no_route.append((dm["name"], ap, "crosses land"))
            if dt_ms > 500.0:
                slow.append((dm["name"], round(dt_ms)))
        self.assertEqual(no_approach, [], f"dockmasters without water approach: {no_approach}")
        # (Prevalia West lies up a river behind the town's bridge, 42 high)
        self.assertEqual([n[0] for n in no_route], ["Prevalia West"], f"dockmasters the ship cannot be routed to from {OPEN_SEA}: {no_route}")
        self.assertEqual(slow, [], f"dock routes over 500 ms: {slow}")

    def test_dock_route_survives_the_hazards_met_at_sea(self):
        # NPC ship beside the start, player zone over the dock (Prevalia South)
        dm = next(d for d in dockmasters.load_seed() if d["id"] == "pub_prevalia_south")
        ap = self.om.approach_point((dm["x"], dm["y"]), min_clearance=2, max_radius=24)
        hazards = [
            ocean_nav.Hazard(OPEN_SEA[0] + 40, OPEN_SEA[1], radius=14.0, weight=250.0, hard=True, kind="ship_hull"),
            ocean_nav.Hazard(OPEN_SEA[0] + 40, OPEN_SEA[1], radius=60.0, weight=85.0, kind="npc_ship"),
            ocean_nav.Hazard(ap[0] + 30, ap[1] + 10, radius=100.0, weight=140.0, kind="player_recent"),
        ]
        with _SearchWork() as work:
            path = self.om.route(OPEN_SEA, ap, hazards=hazards, min_clearance=2)
        self.assertIsNotNone(path)
        self.assertLess(work.pops, ocean_nav.ROUTE_MAX_EXPANSIONS // 2)
        hull_gap = min(ocean_nav.ocean_dist(p, (hazards[0].x, hazards[0].y)) for p in path)
        self.assertGreater(hull_gap, 14.0 - ocean_nav.CELL)

    def test_inland_lake_is_unreachable_without_a_search(self):
        lake = (1062, 2106)                 # 40,000-tile lake with no outlet to the sea
        self.assertTrue(self.om.is_sailable(lake[0], lake[1], 1))
        self.assertFalse(self.om.reachable(OPEN_SEA, lake))
        with _SearchWork() as work:
            self.assertIsNone(self.om.route(OPEN_SEA, lake))
        self.assertEqual(work.pops, 0)

    def _assert_escape(self, pos, threat):
        """An escape exists, ends on water farther from the threat, and no leg closes on it."""
        # The hazard the runner gives a player ship: a soft zone, which a plain route may cross
        zone = [ocean_nav.Hazard(threat[0], threat[1], radius=100.0, weight=120.0, kind="player_unknown")]
        legs = self.om.evasion_route(pos, [threat], hazards=zone, dist=100)
        self.assertIsNotNone(legs, "ship left motionless with a hostile ship close by")
        end, start_gap = legs[-1], ocean_nav.ocean_dist(pos, threat)
        self.assertEqual(self.om.evasion_waypoint(pos, [threat], hazards=zone, dist=100), end)
        self.assertTrue(self.om.is_sailable(end[0], end[1], 1), f"{end} is not water")
        self.assertGreater(ocean_nav.ocean_dist(end, threat), start_gap)
        self.assertTrue(all(self.om.is_sailable(x, y, 1) for x, y in legs), f"escape crosses land: {legs}")
        self.assertGreaterEqual(_track_gap(pos, legs, threat), 0.75 * start_gap,
                                f"escape from {pos} passes the threat at {threat}: {legs}")

    def test_evasion_at_coastal_dock_approaches(self):
        # Dock approaches where every open-water ray hits shore within 64 tiles (review F-04)
        approaches = {
            "Abandoned Jungle Dockyards": (4422, 2834),
            "Anchor's Rest": (3762, 446),
            "Shelter Haven": (1650, 2554),
            "Time Island": (3570, 1998),
        }
        for name, pos in approaches.items():
            for dx, dy in ((40, 0), (-40, 0), (0, 40), (0, -40)):
                with self.subTest(dock=name, threat=(pos[0] + dx, pos[1] + dy)):
                    self._assert_escape(pos, (pos[0] + dx, pos[1] + dy))

    def test_evasion_route_does_not_pass_the_threat_it_flees(self):
        # Ship/threat pairs where a route planned afresh to the old waypoint passed 12-16 tiles
        # from the threat, and one whose waypoint rounded onto a land cell
        for name, pos, threat in (
            ("Corpse Creek", (834, 754), (823, 782)),
            ("Corpse Creek", (834, 754), (819, 791)),
            ("Shelter Haven", (1650, 2554), (1661, 2526)),
            ("Horseshoe Bay", (2034, 2154), (2088, 2079)),
        ):
            with self.subTest(dock=name, threat=threat):
                self._assert_escape(pos, threat)

    def test_hull_moored_on_a_dock_approach_still_routes_to_the_dock(self):
        ap = self.om.approach_point((4156, 1425), min_clearance=2, max_radius=24)   # DTF Guild House
        hull_at = (4158, 1402)
        hazards = [
            ocean_nav.Hazard(hull_at[0], hull_at[1], radius=14.0, weight=250.0, hard=True, kind="ship_hull"),
            ocean_nav.Hazard(hull_at[0], hull_at[1], radius=32.0, weight=85.0, kind="npc_ship"),
        ]
        self.assertLess(ocean_nav.ocean_dist(ap, hull_at), 14.0)
        with _SearchWork() as work:
            path = self.om.route(OPEN_SEA, ap, hazards=hazards)
        self.assertIsNotNone(path, "a ship moored by the dock made the dock unroutable")
        end = path[-1]
        self.assertGreater(ocean_nav.ocean_dist(end, hull_at), 14.0 - ocean_nav.CELL)
        self.assertLess(ocean_nav.ocean_dist(end, ap), 32.0, f"route ends at {end}, nowhere near the dock approach {ap}")
        self.assertLess(work.pops, 2000)

    def test_real_east_west_wrap_route_and_coastal_routes(self):
        # 1. Verified live wrap seam (4650, 325) -> (80, 325) must cross East-West wrap (~98t, not 4570t!)
        t0 = time.perf_counter()
        wrap_path = self.om.route((4650, 325), (80, 325), allow_wrap=True, min_clearance=2)
        dt_ms = (time.perf_counter() - t0) * 1000.0
        self.assertIsNotNone(wrap_path)
        self.assertLess(dt_ms, 500.0, f"wrap A* too slow: {dt_ms:.0f} ms")
        crossed_seam = any(
            abs(wrap_path[i + 1][0] - wrap_path[i][0]) > ocean_nav.WRAP_THRESHOLD
            for i in range(len(wrap_path) - 1)
        )
        self.assertTrue(crossed_seam, f"expected East-West wrap crossing, got {wrap_path}")

        # 2. DTF Guild House (4156, 1425) approach -> Southreach Inn (4058, 1399) & Shelter Island (1961, 2637)
        dtf_ap = self.om.approach_point((4156, 1425), min_clearance=2, max_radius=24)
        self.assertIsNotNone(dtf_ap)
        shelter_ap = self.om.approach_point((1961, 2637), min_clearance=2, max_radius=24)
        self.assertIsNotNone(shelter_ap)
        route_shelter = self.om.route(dtf_ap, shelter_ap, allow_wrap=True, min_clearance=2)
        self.assertIsNotNone(route_shelter)
        self.assertGreater(len(route_shelter), 5)

    def test_patrol_and_evasion_on_real_ocean(self):
        # Open ocean off DTF launch point (4220, 1350)
        ev = self.om.evasion_waypoint((4220, 1350), [(4300, 1350)], dist=160, min_clearance=3)
        self.assertIsNotNone(ev)
        self.assertGreater(ocean_nav.ocean_dist(ev, (4300, 1350)), 140)

        p1 = self.om.patrol_waypoint((4220, 1350), visited=[(4220, 1350)])
        self.assertIsNotNone(p1)
        self.assertGreaterEqual(self.om.clearance_tiles(p1[0], p1[1]), 24)
        # Second patrol avoids first
        p2 = self.om.patrol_waypoint((4220, 1350), visited=[(4220, 1350), p1])
        self.assertIsNotNone(p2)
        self.assertGreater(ocean_nav.ocean_dist(p1, p2), 100)


class TestStandoffAndImpactHelm(unittest.TestCase):
    def test_spot_standoff_point_stays_on_clear_ring_on_approach_side(self):
        grid = np.ones((40, 40), dtype=np.bool_)
        om = ocean_nav.OceanMap.from_sailable(grid, cell=4)
        # Approaching Fishing Spot at (80, 80) from west (40, 80) -> standoff tile ~7.5t west of (80, 80)
        hz = [ocean_nav.Hazard(80, 80, radius=5.0, weight=200.0, hard=True, kind="fishing_spot")]
        pt = om.spot_standoff_point((80, 80), min_dist=6.5, max_dist=10.5, ideal_dist=7.5, prefer_from=(40, 80), hazards=hz)
        self.assertIsNotNone(pt)
        d = ocean_nav.ocean_dist(pt, (80, 80))
        self.assertGreaterEqual(d, 6.5)
        self.assertLessEqual(d, 10.5)
        self.assertLess(pt[0], 80, f"expected standoff on approach (west) side, got {pt}")

    def test_intermediate_waypoint_never_brakes_with_stop(self):
        helm = boat_ctl.BoatHelm()
        # Sailing east at 6 tps, 9 tiles from an intermediate waypoint (arrival_r=8, brake_margin=2 -> would stop if is_final=True)
        a1 = helm.step((100, 100), 2, (109, 100), arrival_r=8.0, speed_tps=6.0, is_final=False, now=10.0)
        self.assertEqual(a1.command, "[Forward")
        a2 = helm.step((101, 100), 2, (109, 100), arrival_r=8.0, speed_tps=6.0, is_final=False, now=10.2)
        self.assertNotEqual(a2.command, "[Stop")
        # Final destination DOES brake cleanly at dist <= arrival_r + brake_margin
        a3 = helm.step((101, 100), 2, (109, 100), arrival_r=8.0, speed_tps=6.0, is_final=True, now=10.4)
        self.assertEqual(a3.command, "[Stop")

    def test_observe_impact_reacts_immediately_and_strafes_laterally_on_second_bump(self):
        helm = boat_ctl.BoatHelm(stall_s=5.0)
        # Moving north
        a0 = helm.step((100, 100), 0, (100, 60), is_final=True, now=10.0)
        self.assertEqual(a0.command, "[Forward")
        # Immediate impact message 0.3s later (well before stall_s=5.0) -> stops & schedules [Backward + hard hazard north
        hit = helm.observe([{"ev": "speech_heard", "text": "You impact a nearby fishing spot!"}], (100, 98), 0, now=10.3)
        self.assertTrue(hit)
        self.assertEqual(len(helm.blocked_hazards(10.3)), 1)
        a1 = helm.step((100, 98), 0, (100, 60), side_clearances=(4, 24), now=10.3)
        self.assertTrue(a1.stalled)
        self.assertEqual(a1.command, "[Stop")
        a2 = helm.step((100, 98), 0, (100, 60), side_clearances=(4, 24), now=10.5)
        self.assertEqual(a2.command, "[Backward")
        # After backoff ends (11.6s), resume and bump a 2nd time -> strafes [Right (starboard clearance 24 > port 4)!
        helm.step((100, 101), 0, (100, 60), side_clearances=(4, 24), now=11.7)
        helm.step((100, 101), 0, (100, 60), side_clearances=(4, 24), now=11.8)
        helm.observe([{"ev": "speech_heard", "text": "Ar, we've stopped"}], (100, 100), 0, now=12.0)
        a3 = helm.step((100, 100), 0, (100, 60), side_clearances=(4, 24), now=12.0)
        self.assertTrue(a3.stalled)
        a4 = helm.step((100, 100), 0, (100, 60), side_clearances=(4, 24), now=12.2)
        self.assertEqual(a4.command, "[Right")

    def test_a_wedged_hull_finds_the_one_way_out(self):
        """Seed 3 of the simulated baseline lay 14 minutes between dock posts and an NPC ship, swapping [Left and
        [BackwardRight, with open water to the east all along."""
        for facing in (0, 2, 4, 6):
            for way in range(8):
                for goal in ((500, 400), (600, 500), (500, 600), (400, 500)):
                    with self.subTest(facing=facing, way=way, goal=goal):
                        helm, pos, t, cmd_t, rel = boat_ctl.BoatHelm(), (500, 500), 0.0, 0.0, None
                        while pos == (500, 500) and t < 40.0:
                            act = helm.step(pos, facing, goal, now=t, shore_clearance_tiles=0, side_clearances=(4, 24))
                            if act.command:
                                cmd_t, rel = t, boat_ctl._CMD_TO_REL.get(act.command)
                            t += 0.1
                            if rel is not None and (facing + rel) % 8 == way and t - cmd_t >= 0.5:
                                dx, dy = ocean_nav.DIR_DELTAS[way]
                                pos = (500 + dx, 500 + dy)
                        self.assertNotEqual(pos, (500, 500))
                        self.assertLess(t, 20.0)


if __name__ == "__main__":
    unittest.main()
