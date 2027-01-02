"""Getting away from a player ship (harness/ocean_fields.py) and drawing an NPC ship off a spot (harness/ocean_lure.py).

    python harness/test_ocean_fields.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import ocean_lure  # noqa: E402
import ocean_nav  # noqa: E402
from ocean_fields import ENOUGH_S, TOP_TPS, Chaser, Waters, chase_tps  # noqa: E402
from ocean_nav import ocean_cheb  # noqa: E402

TILE_S = 0.172


def sea(w=300, h=300, land=()):
    ok = np.ones((h, w), dtype=np.bool_)
    for x0, y0, x1, y1 in land:
        ok[y0:y1, x0:x1] = False
    return ocean_nav.OceanMap.from_sailable(ok)


class Escapes(unittest.TestCase):
    def test_it_runs_away_over_open_water_and_stays_ahead_all_the_way(self):
        e = Waters(sea()).open_water((600, 600), [Chaser(660, 600, 6.5)], tile_s=TILE_S)
        self.assertLess(e.points[-1][0], 560)
        self.assertGreater(e.margin_s, 0)
        for x, y in e.points:
            self.assertLess(ocean_cheb((600, 600), (x, y)) * TILE_S, ocean_cheb((660, 600), (x, y)) / 6.5)

    def test_it_does_not_flee_into_a_bay(self):
        """The straight way away from the chaser is a bay 250 tiles deep; the open sea lies to the side."""
        bay = [(20, 128, 110, 132), (20, 168, 110, 172), (20, 128, 24, 172)]       # mouth at x 440, open to the east
        w = Waters(sea(land=bay))
        pos, hunter = (620, 600), Chaser(690, 600, 6.0)
        e = w.open_water(pos, [hunter], tile_s=TILE_S)
        end = e.points[-1]
        self.assertFalse(end[0] < 440 and 528 <= end[1] <= 672, end)
        # in the bay already, with the hunter at its mouth, there is only the bay: better than lying still
        self.assertLess(w.open_water((400, 600), [Chaser(470, 600, 6.0)], tile_s=TILE_S).points[-1][0], 400)
        self.assertLess(w.open_water((400, 600), [Chaser(470, 600, 6.0)], tile_s=TILE_S).lasts_s, 90)

    def test_a_slow_hunter_is_outrun_and_a_fast_one_drives_us_to_a_dock(self):
        w, docks = Waters(sea()), [({"name": "Quay"}, (400, 600))]
        kw = dict(tile_s=TILE_S)
        self.assertEqual(Waters(sea(w=700)).flee((2000, 600), [Chaser(2060, 600, 4.8)], docks, **kw).kind, "open")
        e = w.flee((600, 600), [Chaser(640, 600, 6.5)], docks, **kw)
        self.assertEqual((e.kind, e.dock["name"], e.points[-1]), ("dock", "Quay", (400, 600)))
        self.assertEqual(w.flee((600, 600), [Chaser(640, 600, 6.5)], [], **kw).kind, "open")
        self.assertLess(w.open_water((600, 600), [Chaser(640, 600, 6.5)], tile_s=TILE_S).lasts_s, ENOUGH_S)

    def test_with_a_slower_ship_alongside_it_is_still_open_water(self):
        """Live 2027-01-01 21:14:25: a carrack at our side, and the ship set out for a dock 57 s off with her behind it."""
        w, docks, kw = Waters(sea(w=700)), [({"name": "Quay"}, (1700, 600))], dict(tile_s=TILE_S)
        for dx, dy in ((6, 1), (-6, 1), (0, 13)):
            with self.subTest(at=(dx, dy)):
                e = w.flee((1400, 600), [Chaser(1400 + dx, 600 + dy, 4.5)], docks, **kw)
                self.assertEqual(e.kind, "open")
                end = e.points[-1]
                self.assertGreaterEqual(ocean_cheb(end, (1400 + dx, 600 + dy)), ocean_cheb(end, (1400, 600)))     # not past her
        self.assertEqual(w.flee((1400, 600), [Chaser(1406, 601, 6.3)], docks, **kw).kind, "dock")      # no getting away from that one

    def test_the_dock_with_less_fire_on_the_way_beats_the_nearest(self):
        w = Waters(sea())
        near, far = {"name": "near"}, {"name": "far"}
        e = w.harbour((600, 600), [Chaser(600, 720, 6.0)], [(near, (690, 690)), (far, (600, 440))], tile_s=TILE_S)
        self.assertIs(e.dock, far)
        self.assertEqual(e.fire_s, 0)
        self.assertGreater(w.harbour((600, 600), [Chaser(600, 720, 6.0)], [(near, (600, 700))], tile_s=TILE_S).fire_s, 0)

    def test_a_hunter_guessed_to_lie_on_land_is_still_one(self):
        e = Waters(sea(land=[(160, 130, 200, 170)])).open_water((600, 600), [Chaser(720, 600, 6.0)], tile_s=TILE_S)
        self.assertLess(e.margin_s, 60)
        self.assertLess(e.points[-1][0], 560)

    def test_a_hunter_guessed_to_lie_on_a_lake_is_still_one(self):
        """No water leads from there to ours: she counted as never coming."""
        ok = np.ones((300, 300), dtype=np.bool_)
        ok[130:170, 160:200] = False
        ok[145:155, 165:175] = True
        e = Waters(ocean_nav.OceanMap.from_sailable(ok)).open_water((600, 600), [Chaser(680, 600, 6.5)], tile_s=TILE_S)
        self.assertLess(e.lasts_s, ENOUGH_S)
        self.assertLess(e.points[-1][0], 560)

    def test_the_way_to_a_dock_keeps_out_of_her_guns_as_long_as_it_can(self):
        """She lies beside the straight way north: round the other side of her reach, not under it from the start."""
        w, her = Waters(sea()), Chaser(546, 600, 4.8)
        e = w.harbour((600, 600), [her], [({"name": "Quay"}, (600, 300))], tile_s=TILE_S)
        self.assertEqual(e.fire_s, 0)
        t, a = 0.0, (600, 600)
        for p in e.points:
            t, a = t + ocean_cheb(a, p) * TILE_S, p
            self.assertLess(t, ocean_cheb(p, (her.x, her.y)) / her.tps)

    def test_over_the_seam_is_a_way_out_like_any(self):
        ok = np.ones((300, 1184), dtype=np.bool_)
        ok[:, 1100:1140] = False                        # land west of us
        om = ocean_nav.OceanMap.from_sailable(ok, wrap_west_x=32, wrap_east_x=4700)
        e = Waters(om).open_water((4660, 600), [Chaser(4620, 600, 6.0)], tile_s=TILE_S)
        self.assertLess(e.points[-1][0], 1000)

    def test_over_the_north_seam_it_goes_where_that_gains_more(self):
        w = Waters(ocean_nav.OceanMap.from_sailable(np.ones((1536, 1184), dtype=np.bool_), wrap_west_x=32, wrap_east_x=4700))
        for pos, her, far in (((2000, 60), (2000, 130), True), ((2000, 6000), (2000, 5930), False), ((2000, 60), (2070, 60), False)):
            e = w.open_water(pos, [Chaser(*her, 6.0)], tile_s=TILE_S)
            self.assertEqual(ocean_nav.far_side(e.points[-1][1]), far, (pos, her))
            self.assertEqual(e.lasts_s, ENOUGH_S)
        # and the way to a dock from there is the short one
        self.assertAlmostEqual(w.sail_s((2000, 6000), (2000, 200), TILE_S), 281 * TILE_S, delta=3)
        self.assertEqual(w.harbour((2000, 6000), [Chaser(2000, 5930, 6.5)], [({"name": "Quay"}, (2000, 200))], tile_s=TILE_S).fire_s, 0)

    def test_a_hull_says_how_fast_it_may_come(self):
        self.assertEqual(chase_tps("a small dragon ship"), TOP_TPS)
        self.assertLess(chase_tps("a galleon"), 5.0)
        self.assertEqual(chase_tps("something"), TOP_TPS)
        self.assertEqual(chase_tps("a galleon", 5.5), 5.5)
        # her own step says it best, but not one she took sideways
        self.assertEqual(chase_tps("a small dragon ship", 5.9), 5.9)
        self.assertEqual(chase_tps("a small dragon ship", 3.1), TOP_TPS)


class Drawn(unittest.TestCase):
    """Our ship and an NPC ship by what the captures showed: seen at 24 tiles it comes, beyond 28 it lets go."""

    def play(self, foe, *, chases=True, foe_tps=4.5):
        spot, foe, t = (0.0, 0.0), list(foe), 0.0
        lure, closest, after = ocean_lure.Lure(spot, tuple(foe), 0.0), 99.0, False
        pos = [foe[0] + 45 * lure.away[0], foe[1] + 45 * lure.away[1]]      # (the runner's route brings it round)
        while lure.stage not in ("done", "off") and t < 200:
            far = any(ocean_cheb(p, foe) >= 26 for p in ((12, 0), (-12, 0), (0, 12), (0, -12)))
            o = lure.step(tuple(pos), tuple(foe), t, far_side_clear=far, hull=1.0)
            if o.to is not None and ocean_cheb(pos, o.to) > 1:        # (the helm is there a tile short)
                self._toward(pos, o.to, 5.8 * 0.25)
            d = ocean_cheb(pos, foe)
            after = (d <= 24 or after) and d <= 28
            if after and chases and d > 7:
                self._toward(foe, pos, foe_tps * 0.25)
            closest, t = min(closest, ocean_cheb(pos, foe)), t + 0.25
        return lure, tuple(foe), closest, t

    @staticmethod
    def _toward(p, to, n):
        for i in (0, 1):
            d = to[i] - p[i]
            p[i] += max(-n, min(n, d))

    def test_a_ship_on_the_spot_is_drawn_off_out_of_its_guns_reach(self):
        for foe in ((6, 4), (-3, 8), (0, 0), (-9, -9)):
            with self.subTest(foe=foe):
                lure, end, closest, t = self.play(foe)
                self.assertEqual(lure.stage, "done", lure.why)
                self.assertGreaterEqual(ocean_cheb(end, (0, 0)), 13)
                self.assertGreater(closest, 21)
                self.assertLess(t, 60)

    def test_one_at_anchor_is_left_alone_soon(self):
        lure, _, closest, t = self.play((6, 4), chases=False)
        self.assertEqual((lure.stage, lure.why), ("off", "it does not come after us"))
        self.assertLess(t, 15)
        self.assertGreater(closest, 21)

    def test_it_is_not_tried_with_a_ship_as_fast_or_another_near(self):
        ok = dict(hull=1.0, our_tps=5.8, its_tps=4.5)
        self.assertIsNone(ocean_lure.Lure.fits((0, 0), (6, 4), [], **ok))
        self.assertIn("slower", ocean_lure.Lure.fits((0, 0), (6, 4), [], **{**ok, "its_tps": 5.5}))
        self.assertIn("another", ocean_lure.Lure.fits((0, 0), (6, 4), [(40, 0)], **ok))
        self.assertIn("hull", ocean_lure.Lure.fits((0, 0), (6, 4), [], **{**ok, "hull": 0.7}))


if __name__ == "__main__":
    unittest.main()
