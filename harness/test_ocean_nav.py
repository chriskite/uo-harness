"""Offline unit & real-map tests for harness/ocean_nav.py and harness/boat_ctl.py."""
import math
import os
import sys
import time
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boat_ctl  # noqa: E402
import dockmasters  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402


class TestOceanNavSynthetic(unittest.TestCase):
    def test_wrap_math(self):
        # Shortest delta across verified 4699 <-> 31 East-West wrap (width 4668)
        self.assertEqual(ocean_nav.wrap_dx(4690, 40), 18)
        self.assertEqual(ocean_nav.wrap_dx(40, 4690), -18)
        self.assertAlmostEqual(ocean_nav.ocean_dist((4690, 325), (40, 325)), 18.0, places=2)
        self.assertEqual(ocean_nav.ocean_dir((4690, 325), (40, 325)), 2)   # East
        self.assertEqual(ocean_nav.ocean_dir((40, 325), (4690, 325)), 6)   # West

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


@unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
class TestOceanNavRealMap(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        t0 = time.perf_counter()
        cls.om = ocean_nav.OceanMap.load()
        cls.load_ms = (time.perf_counter() - t0) * 1000.0

    def test_all_seeded_friendly_dockmasters_have_water_approach(self):
        dms = dockmasters.load_seed()
        self.assertGreaterEqual(len(dms), 29)
        missing = []
        for dm in dms:
            ap = self.om.approach_point((dm["x"], dm["y"]), min_clearance=2, max_radius=24)
            if ap is None:
                missing.append((dm["name"], dm["x"], dm["y"]))
        self.assertEqual(missing, [], f"dockmasters without water approach: {missing}")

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
        # After backoff ends (11.5s), resume and bump a 2nd time -> strafes [Right (starboard clearance 24 > port 4)!
        helm.step((100, 101), 0, (100, 60), side_clearances=(4, 24), now=11.5)
        helm.step((100, 101), 0, (100, 60), side_clearances=(4, 24), now=11.6)
        helm.observe([{"ev": "speech_heard", "text": "Ar, we've stopped"}], (100, 100), 0, now=11.8)
        a3 = helm.step((100, 100), 0, (100, 60), side_clearances=(4, 24), now=11.8)
        self.assertTrue(a3.stalled)
        a4 = helm.step((100, 100), 0, (100, 60), side_clearances=(4, 24), now=12.0)
        self.assertEqual(a4.command, "[Right")


if __name__ == "__main__":
    unittest.main()
