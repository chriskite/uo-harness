"""harness/hull.py: where our hull fits, and the way through water too tight for the route grid.

    python harness/test_hull.py
"""
import os
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import hull  # noqa: E402
import uomap  # noqa: E402
from ocean_nav import OceanMap  # noqa: E402

PROM_NIGHT = 0x0C                 # a medium dragonship facing north: x -2..2, y -5..6


def sea(land=()):
    """200 x 200 tiles of water with the tiles `land` in it."""
    om = OceanMap.from_sailable(np.ones((50, 50), dtype=np.bool_))
    tiles = om.tiles.copy()
    for x, y in land:
        tiles[y, x] = False
    om._tiles = tiles
    # the clearance grid as the map's own build would have it: a cell with land in it is none
    om.clearance = OceanMap.from_sailable(tiles.reshape(50, 4, 50, 4).all(axis=(1, 3))).clearance
    return om


@unittest.skipUnless(os.path.exists(uomap.INSTALL), "no Outlands install")
class Hull(unittest.TestCase):
    def test_room_ends_at_land_hulls_and_props(self):
        pos = (100, 100)
        room = hull.HullRoom(sea([(100, 90)]), PROM_NIGHT, pos, [(108, 100, hull.hull_tiles(0))], [(95, 100)])
        self.assertEqual(room.room(0, 0), 4)        # bow at y 95, land at 90
        self.assertEqual(room.room(0, 2), 3)        # our side at x 102, theirs at 106
        self.assertEqual(room.room(0, 6), 2)        # our side at x 98, the prop at 95
        self.assertEqual(room.room(0, 4), hull.ROOM_MAX)
        self.assertFalse(room.can_turn(0, 2))       # broadside on, the hull would lie over both

    def test_the_room_goes_on_over_the_north_seam(self):
        om = OceanMap.from_sailable(np.ones((1536, 1184), dtype=np.bool_), wrap_west_x=32, wrap_east_x=4700)
        om.clearance = np.minimum(om.clearance, 2)          # (so that the hull's own tiles are looked at)
        free = hull.HullRoom(om, PROM_NIGHT, (500, 33), [])
        self.assertEqual(free.room(0, 0), hull.ROOM_MAX)
        self.assertEqual(free.thread(0, (520, 6108))[-1], (518, 6106, 0))
        # bow at y 28; her stern at 6102, which is 21 as seen from here, or a shore at 6104, which is 23
        self.assertEqual(hull.HullRoom(om, PROM_NIGHT, (500, 33), [(500, 6097, hull.hull_tiles(0))]).room(0, 0), 6)
        om.tiles[6104, 500] = False
        self.assertEqual(hull.HullRoom(om, PROM_NIGHT, (500, 33), []).room(0, 0), 4)

    def test_a_thread_goes_through_a_gap_only_the_turned_hull_fits(self):
        """A wall with a gap 7 wide: a hull lying east-west (13 long) has to come round to pass."""
        wall = [(x, 90) for x in range(60, 141) if not 97 <= x <= 103]
        room = hull.HullRoom(sea(wall), PROM_NIGHT, (100, 100), [], [])
        path = room.thread(2, (100, 75))
        self.assertIsNotNone(path)
        self.assertLessEqual(abs(path[-1][1] - 75), 3)
        self.assertIn(path[-1][2], (0, 4))
        last = (100, 100, 2)
        for x, y, f in path:
            self.assertTrue(room.fits(x - 100, y - 100, f))
            self.assertLessEqual(max(abs(x - last[0]), abs(y - last[1])), 1)
            self.assertTrue(f == last[2] or (x, y) == last[:2])
            last = (x, y, f)

    def test_no_thread_through_a_gap_narrower_than_the_hull(self):
        wall = [(x, 90) for x in range(0, 200) if not 99 <= x <= 102]
        self.assertIsNone(hull.HullRoom(sea(wall), PROM_NIGHT, (100, 100), [], []).thread(0, (100, 75)))


if __name__ == "__main__":
    unittest.main()
