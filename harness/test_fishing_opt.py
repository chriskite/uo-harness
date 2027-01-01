"""What voyages learn of the ocean (harness/fishing_opt.py), and the new runner's part in it.

    python harness/test_fishing_opt.py
"""
import os
import random
import sys
import tempfile
import unittest

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import fisher  # noqa: E402
import fishing_opt as fo  # noqa: E402
import memory  # noqa: E402
import test_loop_ocean as sea  # noqa: E402

NOW, DAY = 1_798_800_000.0, 86_400.0


class Store(unittest.TestCase):
    def setUp(self):
        self.dir = tempfile.TemporaryDirectory()
        self.mem = memory.Memory(os.path.join(self.dir.name, "t.db"))
        self.con = self.mem.con

    def tearDown(self):
        self.mem.close()
        self.dir.cleanup()

    def test_a_voyage_learned_twice_counts_once_and_an_old_one_less(self):
        fo.store(self.con, "a", NOW, [(3, 4, 2.0, 1, 0, 0)])
        fo.store(self.con, "a", NOW, [(3, 4, 2.0, 5, 1, 0)])
        v = fo.sectors(self.con, NOW)[(3, 4)]
        self.assertEqual((v["swept"], v["spots"], v["npc"]), (2.0, 5.0, 1.0))
        later = fo.sectors(self.con, NOW + fo.HALF_LIFE_DAYS * DAY)[(3, 4)]
        self.assertAlmostEqual(later["spots"], 2.5)

    def test_after_many_voyages_the_densities_are_right_within_what_they_say(self):
        r = random.Random(5)
        true = {(x, y): r.gammavariate(8.0, 1.2 / 8.0) for x in range(10) for y in range(8)}
        for v in range(30):
            rows = []
            for k, lam in true.items():
                if r.random() < 0.5:
                    s = r.uniform(0.3, 2.0)
                    n, t = 0, r.expovariate(lam)
                    while t < s:
                        n, t = n + 1, t + r.expovariate(lam)
                    rows.append((*k, s, n, 0, 0))
            fo.store(self.con, f"v{v}", NOW, rows)
        got = fo.sectors(self.con, NOW)
        within = sum(abs(got[k]["density"] - lam) <= 2 * got[k]["sd"] for k, lam in true.items())
        self.assertGreaterEqual(within, 0.9 * len(true))
        richest = sorted(true, key=true.get)[-8:]
        self.assertGreater(sum(got[k]["worth"] for k in richest) / 8, 1.3)
        best = fo.plan(self.con, NOW)["best"][0]["at"]
        self.assertIn(fo.sector(*best), sorted(true, key=true.get)[-12:])

    def test_the_patrol_counts_rich_water_for_more_and_hunted_water_for_less(self):
        fo.store(self.con, "a", NOW, [(0, 0, 40.0, 100, 0, 0), (1, 0, 40.0, 10, 0, 0), (2, 0, 40.0, 50, 0, 12), (3, 0, 40.0, 50, 0, 0)])
        rich = fo.Richness(fo.sectors(self.con, NOW), random.Random(1))
        worth = [rich.at(256 * i + 10, 10) for i in range(4)]
        self.assertGreater(worth[0], worth[3])
        self.assertGreater(worth[3], worth[1])
        self.assertGreater(worth[3], worth[2])
        self.assertEqual(rich.at(10, 10), worth[0])                 # one draw a voyage
        self.assertTrue(all(fo.WORTH[0] <= rich.at(x * 256, 2000) <= fo.WORTH[1] for x in range(18)))
        self.assertEqual(fo.Richness({}, random.Random(1)).at(5, 5), 1.0)

    def test_the_plan_warns_of_a_hunter_near_the_dock_and_names_the_net_that_helps(self):
        fo.store(self.con, "a", NOW - 3600, [(16, 5, 1.0, 1, 0, 1), (2, 2, 3.0, 6, 0, 1)])
        fo.store(self.con, "b", NOW - 5 * DAY, [(16, 5, 1.0, 1, 0, 1)])
        parts = {"fishing": 120.0, "links": 10.0, "harvest": 6, "ship": 33.8, "net": 12}
        fisher.store(self.con, 7, [fisher.Throw(NOW - 60, 1, 1, 1, "large", 181.8, False, parts)], "a")
        p = fo.plan(self.con, NOW, (4156, 1425))
        self.assertEqual(len(p["warnings"]), 1)
        self.assertIn("1 h ago", p["warnings"][0])
        self.assertEqual(p["skill"]["leather"], "verehide")         # 181.8 + 10 with Fortune: 13.2 short of 205
        self.assertIn("verehide", fo.plan_text(p))

    def test_an_empty_store_makes_a_plan_that_says_so(self):
        p = fo.plan(self.con, NOW, (4156, 1425))
        self.assertEqual((p["voyages"], p["best"], p["warnings"], p["skill"]), (0, [], [], None))
        self.assertIn("0 voyages", fo.plan_text(p))
        self.assertEqual(fo.heat(self.con, NOW)["sectors"], [])


@unittest.skipUnless(sea.OM is not None, "map0.uoo not installed")
class AtSea(unittest.TestCase):
    def test_a_voyage_leaves_its_throws_and_what_it_searched(self):
        with tempfile.TemporaryDirectory() as d:
            mem = memory.Memory(os.path.join(d, "t.db"))
            try:
                v = sea.Voyage(ships=[(200, 0, "orc", "medium")], spots=[(0, 0), (60, -30)])
                v.mem = mem
                run = v.sail(120)
                run._keep_log()
                thrown = mem.con.execute("SELECT x, y, outcome FROM fishing_throws").fetchall()
                self.assertGreaterEqual(len(thrown), v.w.m["throws"] - 1)       # (one may be in the air)
                self.assertTrue(all(abs(x - sea.OPEN[0]) <= 62 and abs(y - sea.OPEN[1]) <= 32 for x, y, _ in thrown))
                got = fo.sectors(mem.con, v.clock.time())
                self.assertEqual(sum(round(s["spots"]) for s in got.values()), 2)
                self.assertTrue(1.0 < sum(s["swept"] for s in got.values()) < 12.0, got)
            finally:
                mem.close()


if __name__ == "__main__":
    unittest.main()
