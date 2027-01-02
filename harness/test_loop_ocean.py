"""The new ocean fishing runner (harness/loop_ocean.py) at sea in the simulated ocean: spots beside hostile ships, ships
that come for us, narrows, patrols.

    python harness/test_loop_ocean.py
"""
import copy
import math
import os
import random
import sys
import unittest
from dataclasses import replace
from unittest import mock

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import escape  # noqa: E402
from agent_link import WalkFailed  # noqa: E402
import fishing_spot as fs  # noqa: E402
import hull  # noqa: E402
import loop_fishing as lf  # noqa: E402
import castaways  # noqa: E402
import memory  # noqa: E402
import loop_ocean  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402
from boat_ctl import HelmAction  # noqa: E402
from humanize import Human  # noqa: E402
from ocean_belief import Sight  # noqa: E402
from ocean_fields import Chaser, Escape  # noqa: E402
from ocean_pilot import Foe  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import ocean, ocean_run  # noqa: E402
from sim import packets as P  # noqa: E402
from sim.link import SimLink  # noqa: E402

OPEN = (2800, 2000)               # open sea, 300 tiles of it on every side
OM = ocean_nav.OceanMap.load() if os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")) else None


class Voyage:
    """The runner on a sea with just these `ships` (dx, dy, faction, size) and `spots` (dx, dy) round OPEN."""

    def __init__(self, ships=(), spots=(), start=(0, 60), seed=3):
        sc = copy.deepcopy(ocean.load())
        sc["player_ships"]["per_hour"] = 0
        sc["npc_ships"].update(count=max(1, len(ships)), count_far=0)
        sc["spots"].update(count=max(1, len(spots)), count_far=0)
        w = self.w = ocean.OceanWorld(sc, seed=seed, start=(OPEN[0] + start[0], OPEN[1] + start[1]), ocean_map=OM)
        for s, (dx, dy, faction, size) in zip(w.ships, ships):
            z = sc["npc_ships"]["sizes"][size]
            s.name, s.multi, s.cs, s.balls = f"a {size} {faction} ship", z["multi"], z["cs"][0], z["balls"]
            s.hostile = faction not in sc["npc_ships"]["passive"]
            s.x, s.y = OPEN[0] + dx, OPEN[1] + dy
        if not ships:
            w.ships[0].x, w.ships[0].y = 1000, 3900
        for sp, (dx, dy) in zip(w.spots, spots):
            ox, oy = OPEN[0] + dx - sp.x, OPEN[1] + dy - sp.y
            sp.x, sp.y, sp.castaway = sp.x + ox, sp.y + oy, False
            sp.props = [(ser, x + ox, y + oy, g, z) for ser, x, y, g, z in sp.props]
        if not spots:
            w.spots[0].x = 1000
        w._xy = np.array([(s.x, s.y) for s in w.ships], dtype=np.float64)
        w._new_spot = lambda away=0.0, _f=type(w)._new_spot: self._far(_f(w, away))
        self.clock = simclock.SimClock(epoch=ocean_run.EPOCH)
        self.link = SimLink(w, self.clock)
        self.clock.on_advance = w.run_until
        self.intents, self.mem = [], None

    @staticmethod
    def _far(sp):
        """A fished-out spot's successor, out of this test's way."""
        sp.props = [(ser, x - sp.x + 1000, y - sp.y + 3900, g, z) for ser, x, y, g, z in sp.props]
        sp.x, sp.y = 1000, 3900
        return sp

    def brings_up(self, kind):
        """A monster from our net, with the line the game has for it."""
        self.w._sys("Something emerges from the water!")
        return self.w.add_mob(kind)

    def sail(self, seconds, until=None, **cfg):
        """The runner for `seconds`; returns it."""
        c = self.clock
        patched, state = simclock.install(c), random.getstate()
        random.seed(3)
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            run = loop_ocean.OceanLoop(escape.LinkIO(self.link), OM, lf.FishingConfig(**{"max_min": 0, **cfg}), clock=c.monotonic,
                                       wall=c.time, sleep=c.sleep, human=Human("off", seed=3), mem=self.mem,
                                       intent_fn=lambda text, **kw: self.intents.append((text, kw)))
            st, evs = run.io.poll()
            st = run._ensure_launched(st)
            run.phase = "sail"
            t0 = c.monotonic()
            while c.monotonic() - t0 < seconds:
                if run.step_once(st, evs, c.monotonic()) in ("done", "stopped") or (until is not None and until(run)):
                    break
                c.sleep(lf.TICK_S)
                st, evs = run.io.poll()
            return run
        finally:
            sys.stdout.close()
            sys.stdout = out
            random.setstate(state)
            simclock.uninstall(patched)


@unittest.skipUnless(OM is not None, "map0.uoo not installed")
class AtSea(unittest.TestCase):
    def test_a_spot_beside_a_hostile_ship_is_fished_from_its_far_side_unhurt(self):
        """The plan's gate: a hostile ship 16-24 tiles to one side of a spot."""
        for dx, dy in ((16, 0), (20, 0), (24, 0), (-20, 0), (0, 18), (0, -16), (16, 16), (-18, 14)):
            with self.subTest(ship=(dx, dy)):
                v = Voyage(ships=[(dx, dy, "orc", "medium")], spots=[(0, 0)])
                run = v.sail(300, until=lambda r: r.stats.spots_fished >= 1)
                self.assertEqual(run.stats.spots_fished, 1)
                self.assertEqual(v.w.m["volleys"], 0)
                self.assertEqual(v.w.m["npc_engaged"], 0)

    def test_a_fisherman_ship_beside_a_spot_keeps_nobody_away(self):
        v = Voyage(ships=[(9, 0, "fishing", "small")], spots=[(0, 0)])
        run = v.sail(300, until=lambda r: r.stats.spots_fished >= 1)
        self.assertEqual(run.stats.spots_fished, 1)

    def test_a_spot_under_a_hostile_ship_is_left_alone(self):
        v = Voyage(ships=[(6, 4, "orc", "medium")], spots=[(0, 0)])
        v.sail(200)
        self.assertEqual(v.w.m["throws"], 0)
        self.assertEqual(v.w.m["volleys"], 0)

    def test_a_ship_that_comes_for_us_at_a_spot_is_shaken_off(self):
        v = Voyage(ships=[(200, 0, "orc", "medium")], spots=[(0, 0)])
        v.sail(200, until=lambda r: r.fisher.throws >= 2)
        s = v.w.ships[0]
        s.x, s.y = v.w.x + 24, v.w.y            # comes into view beside us, and after us
        v.w._xy[0] = (s.x, s.y)
        v.sail(60)
        self.assertGreater(ocean.cheb(s.x, s.y, v.w.x, v.w.y), 26)
        self.assertLessEqual(v.w.m["volleys"], 1)

    def test_a_captcha_leaves_no_ship_lying_under_fire(self):
        """It stops the ship whatever its phase, so a ship on patrol is no more under way than one at a spot."""
        for patrol in (True, False):
            with self.subTest(patrol=patrol):
                v = Voyage(ships=[(200, 0, "orc", "medium")], spots=() if patrol else [(0, 0)])
                up = []

                def until(r):
                    if not up and (r.route and v.w.m["tiles"] > 40 if patrol else r.fisher.throws >= 2):
                        up.append(v.clock.monotonic())
                        r._captcha = {"mode": "human"}
                        r._captcha_step = lambda *_: "wait"
                        r._captcha_threat = lambda *_: None
                        s = v.w.ships[0]
                        s.x, s.y = v.w.x + 24, v.w.y
                        v.w._xy[0] = (s.x, s.y)
                    return bool(up) and v.clock.monotonic() - up[0] > 60
                v.sail(300, until=until)
                self.assertTrue(up)
                s = v.w.ships[0]
                self.assertGreater(ocean.cheb(s.x, s.y, v.w.x, v.w.y), 26)
                self.assertLessEqual(v.w.m["volleys"], 1)

    def test_a_houseboat_before_a_spot_is_sailed_round_and_its_barrel_left_alone(self):
        """Live 2027-01-01 16:07: she ran up against it and clicked a barrel on its deck for a minute."""
        v = Voyage(spots=[(0, 0)], start=(0, 60))
        house, barrel = 0x51C02EF1, 0x50DEEBD1
        walls, over, clicked, dclick = set(), [], [], v.w._dclick
        v.w._dclick = lambda ser: (clicked.append(ser), dclick(ser))

        def until(r):
            at = v.w.x - OPEN[0], v.w.y - OPEN[1]
            if not walls and r.phase == "to_spot" and max(map(abs, at)) <= 48:
                x, y = OPEN[0] + at[0] // 2, OPEN[1] + at[1] // 2           # right in her way
                v.w.send(ocean.multi_packet(house, 0x12A, x, y), P.ground_item(barrel, 0x0E77, 1, x + 1, y + 2, 3))
                walls.update((x + a, y + b) for a, b in hull.hull_tiles(0x12A))
            mine = hull.hull_tiles(v.w.sc["ship"]["multi"] + (v.w.facing >> 1))
            over.extend(t for t in ((v.w.x + a, v.w.y + b) for a, b in mine) if t in walls)
            return r.stats.spots_fished >= 1
        run = v.sail(200, until=until)
        self.assertTrue(walls)
        self.assertEqual((run.stats.spots_fished, over, barrel in clicked), (1, [], False))

    def test_termites_at_a_spot_make_no_enemy_of_the_fisherman_beside_it(self):
        """The Hull is read off a hotbar that comes every 3 s: the last of the loss shows with the termite dead."""
        v, died = Voyage(ships=[(9, 0, "fishing", "small")], spots=[(0, 0)]), []

        def until(r):
            if not died and r.fisher.throws >= 1 and not v.w.mobs:
                v.brings_up("giant termite")
            if not died and v.w.m["hull_lost"]:
                died.append(v.clock.monotonic())
                v.w.hurt_ship("hull", 150, "termite")
                for m in list(v.w.mobs.values()):
                    v.w.hurt_mob(m, 1e6)
            return bool(r._turned_hostile) or bool(died) and v.clock.monotonic() - died[0] > 5
        run = v.sail(200, until=until)
        self.assertTrue(died)
        self.assertEqual(run._turned_hostile, set())

    def test_damaged_sails_are_reckoned_with_and_their_repair_too(self):
        v, seen = Voyage(spots=()), []
        v.w.g["sails"] = 0.1 * v.w.sc["ship"]["max"]["sails"]

        def until(r):
            if r._tile_s > loop_ocean.TILE_S and not seen:
                seen.append((r.helm.slow, r._tile_s))
                v.w.g["sails"] = v.w.sc["ship"]["max"]["sails"]
            return bool(seen) and r.helm.slow < 1.0
        run = v.sail(60, until=until)
        self.assertAlmostEqual(seen[0][1], 0.19 + 0.02, delta=0.011)        # 15 cs at 77.5 % of the speed
        self.assertAlmostEqual(seen[0][0], seen[0][1] / loop_ocean.TILE_S)
        self.assertLess(run.helm.slow, 1.0)

    def test_a_step_sideways_or_astern_says_nothing_of_our_speed_ahead(self):
        """It takes twice as long: every way would have been reckoned at half our speed after each strafe."""
        r = Voyage().sail(1)
        was = r._tile_s
        for moving in (2, 3, 4, 5, 6):
            r._note_step({"speed": 31, "moving": moving, "facing": 0})
        self.assertEqual((r._tile_s, r.helm.slow), (was, was / loop_ocean.TILE_S))
        r._note_step({"speed": 20, "moving": 7, "facing": 0})
        self.assertAlmostEqual(r._tile_s, 0.22)

    def test_the_nets_fly_on_through_a_fight(self):
        """One monster up, Logan and the ship well: a throw costs him no shot. With a second up the nets wait."""
        for kinds, more in ((("husk crab",), True), (("husk crab", "lost soul"), False)):
            with self.subTest(up=kinds):
                v, at = Voyage(spots=[(0, 0)]), []
                v.w.sc["spots"]["spawn_p"] = 0.0

                def until(r):
                    if not at and r.fisher.throws >= 2:
                        for k in kinds:
                            m = v.brings_up(k)
                            m.hits = 50_000                 # it outlasts the test
                        at.append((v.clock.monotonic(), v.w.m["throws"]))
                    return bool(at) and v.clock.monotonic() - at[0][0] > 15
                run = v.sail(200, until=until)
                self.assertEqual(run.phase, "fight")
                thrown = v.w.m["throws"] - at[0][1]
                (self.assertGreaterEqual if more else self.assertLessEqual)(thrown, 3 if more else 1)

    def test_a_fight_fishes_out_no_spot_with_a_castaway_on_it(self):
        v, at = Voyage(spots=[(0, 0)]), []
        v.w.sc["spots"]["spawn_p"] = 0.0
        v.w.spots[0].castaway = True

        def until(r):
            if not at and r.fisher.throws >= 1:
                v.brings_up("husk crab").hits = 50_000
                at.append((v.clock.monotonic(), v.w.m["throws"]))
            return bool(at) and v.clock.monotonic() - at[0][0] > 20
        v.sail(200, until=until)
        self.assertLessEqual(v.w.m["throws"] - at[0][1], 1)
        self.assertEqual(len(v.w.castaways), 1)

    def test_the_nets_of_a_fight_wait_when_the_voyage_is_over(self):
        v, at = Voyage(spots=[(0, 0)]), []
        v.w.sc["spots"]["spawn_p"] = 0.0

        def until(r):
            if not at and r.fisher.throws >= 2:
                w = v.w
                w.add_mob("husk crab").hits = 50_000        # aboard: it is fought on, dock or no dock
                w.send(ocean.boat_move(w.sc["ship"]["serial"], 16, 0, w.facing, w.x, w.y, w._aboard()))
                r.cfg = replace(r.cfg, max_min=0.01)
                at.append((v.clock.monotonic(), v.w.m["throws"]))
            return bool(at) and v.clock.monotonic() - at[0][0] > 15
        v.sail(200, until=until)
        self.assertLessEqual(v.w.m["throws"] - at[0][1], 1)

    def test_a_heal_potion_due_right_after_a_throw_is_drunk(self):
        """The server takes no item for half a second after a net; taken for drunk, the next potion was 10 s off."""
        v, hurt = Voyage(spots=[(0, 0)]), []
        v.w.sc["spots"]["spawn_p"] = 0.0

        def until(r):
            if not hurt and r.fisher.throws >= 3 and r.fisher.next_throw_t - v.clock.monotonic() > 3.3:
                v.w.hurt(40, "test")
                hurt.append((v.clock.monotonic(), v.w.m["heal_potions"]))
            return bool(hurt) and v.clock.monotonic() - hurt[0][0] > 2
        v.sail(200, until=until)
        self.assertTrue(hurt)
        self.assertEqual(v.w.m["heal_potions"] - hurt[0][1], 1)

    def test_a_spot_begun_is_fished_out_before_the_way_to_a_dock(self):
        """It was left in the middle, found again on the way, and begun anew; one already fished out was sailed to again."""
        v, docking = Voyage(spots=[(0, 0)]), []
        v.w.sc["spots"]["spawn_p"] = 0.0
        given = []

        def until(r):
            if not given and r.fisher.throws >= 3:
                v.w._item(ocean.NET, 40, v.w.hold, name="special fishing net : 40")
                v.w._show(next(reversed(v.w.items)))
                given.append(1)
            if any("Heading to" in text for text, _ in v.intents):
                docking.append((v.w.m["throws"], r.stats.spots_fished))
            return bool(docking)
        v.sail(200, until=until)
        self.assertEqual(docking, [(10, 1)])

    def last_rider(self, v, r):
        """A castaway for Terran aboard, and the voyage's time up."""
        w = v.w
        ser = w._new_castaway(w.spots[0])
        w.castaways[ser].update(town="Terran", aboard=True)
        w._carry()
        w._aboard()
        c = w.castaways[ser]
        w.send(ocean.P.mobile(ser, 400, c["x"], c["y"], -2, noto=7), ocean.P.name(ser, "Nona the castaway (Terran)"))
        r._boarded_castaways.add(ser)
        r.castaway_towns[ser] = "Terran"
        r.cfg = replace(r.cfg, max_min=0.01)
        return ser

    def test_a_castaway_is_taken_home_after_all_once_the_pursuer_is_gone(self):
        """Live 2027-01-01 20:12:41: lost her on the way to a dock, and docked there for good with two aboard. One who keeps
        coming back does not draw the voyage's end out."""
        for resumed, home in ((0, 1), (loop_ocean.ERRANDS_RESUMED_MAX, 0)):
            with self.subTest(resumed=resumed):
                sent, lost = [], []

                def until(v, r, her):
                    if not sent and r._last_st is not None:
                        r._errands_resumed = resumed
                        sent.append(self.last_rider(v, r))
                        v.w._give(ocean.NET, 9, v.w.pack, name="a special fishing net")
                    if not lost and r._flight is not None and r._flight.kind == "dock":
                        lost.append(v.clock.monotonic())
                        v.w.players.remove(her)
                        v.w.near = [s for s in v.w.near if s is not her]
                        v.w._unsee(her)
                        r.belief.tracks.clear()
                    return False
                v, end, _ = self.hunted((4150, 1640), (0, 40), "small", 500, until)
                self.assertTrue(lost)
                self.assertEqual((end, v.w.m["castaways"]), ("docked", home))

    def test_a_voyage_ends_at_the_town_of_the_castaway_aboard(self):
        """200 tiles south of DTF's dock with one bound for Terran aboard: docked at the nearest he would be lost."""
        v, sent = Voyage(start=(4150 - OPEN[0], 1640 - OPEN[1])), []

        def until(r):
            if not sent and r._last_st is not None:
                sent.append(self.last_rider(v, r))
            return False
        with self.assertRaises(ocean.VoyageOver) as e:
            v.sail(400, until=until)
        self.assertEqual(e.exception.why, "docked")
        self.assertEqual(v.w.m["castaways"], 1)

    def test_a_number_of_nets_asked_for_is_kept_to(self):
        """Eight too, which is the legacy's own number when none is asked for."""
        try:
            for argv, given, kept in ((["--max-nets", "8"], 8, 8), (["--max-nets=5"], 5, 5), ([], 8, 10_000)):
                with self.subTest(argv=argv), mock.patch.object(lf, "main", return_value=0):
                    loop_ocean.main(argv)
                    self.assertEqual(Voyage().sail(0.1, max_nets=given).cfg.max_nets, kept)
        finally:
            loop_ocean.OceanLoop.NETS_ASKED = False

    def test_of_two_ways_it_takes_the_one_with_two_spots(self):
        """One spot 70 tiles west; two beside each other 85 tiles east."""
        v = Voyage(spots=[(-70, 0), (85, 0), (100, 12)], start=(0, 0))
        run = v.sail(60, until=lambda r: r.phase == "to_spot")
        self.assertGreater(run.target_spot[0], OPEN[0])
        self.assertEqual(len(run._tour), 3)
        ai = v.intents[-1][1]["ai"]
        self.assertEqual(ai["tour"], run._tour)
        self.assertEqual(len(ai["options"]), 3)

    def test_what_is_aboard_goes_to_a_dock_only_once_it_is_worth_the_way(self):
        """No number of nets: 200 tiles from a dock eleven are not worth it, with a hunter about lately they are."""
        v = Voyage(start=(4150 - OPEN[0], 1640 - OPEN[1]))
        v.w._item(ocean.NET, 11, v.w.hold, name="special fishing net : 11")
        run = v.sail(30)
        self.assertNotIn(run.phase, ("to_dock", "dock"))
        self.assertGreater(run._bank["aboard"], 70_000)
        run._hunters[1], run._bank_t = v.clock.monotonic() - 60.0, -1e9
        need, for_good, why = run._needs_bank(run._last_st["world"], v.w.player.serial, v.clock.monotonic())
        self.assertTrue(need and not for_good, why)

    def hunted(self, at, off, kind, seconds, until=None, no_dock=None):
        """A voyage from `at` with a player ship `off` from it, after us at once; (voyage, runner, her). `until(v, run,
        her)` is asked every tick; `no_dock`: a listed dock where no Dockmaster stands."""
        v = Voyage(start=(at[0] - OPEN[0], at[1] - OPEN[1]))
        v.w.docks = [d for d in v.w.docks if no_dock is None or no_dock not in d["name"]]
        name, size, wake, cs, infamy = next(t for t in v.w.sc["hunters"]["types"] if t[1] == kind)
        her = v.w.add_hunter(name, size, wake, cs, infamy)
        her.x, her.y = at[0] + off[0], at[1] + off[1]
        try:
            run = v.sail(seconds, until=until and (lambda r: until(v, r, her)))
        except ocean.VoyageOver as e:
            return v, str(e), her
        return v, run, her

    def test_a_fast_hunter_is_answered_by_docking_at_the_nearest_dock(self):
        """A ship as fast as ours is not outrun: 40 tiles behind us, 200 from a Dockmaster."""
        v, end, _ = self.hunted((4150, 1610), (0, 40), "small", 200)
        self.assertEqual(end, "docked")
        self.assertGreater(v.w.g["hull"] / v.w.sc["ship"]["max"]["hull"], 0.3)
        said = [kw["ai"]["escape"] for _, kw in v.intents if "escape" in kw["ai"]]
        self.assertTrue(said and all(e["kind"] == "dock" and e["dock"] for e in said))

    def test_a_hunter_alongside_boards_a_ship_with_low_sails_or_guns(self):
        for part, pct, boarded in (("sails", 0.02, True), ("guns", 0.02, True), ("hull", 0.3, False)):
            with self.subTest(low=part):
                v = Voyage()
                v.w.g[part] = pct * v.w.sc["ship"]["max"][part]
                name, size, wake, cs, infamy = v.w.sc["hunters"]["types"][0]
                her = v.w.add_hunter(name, size, wake, cs, infamy)
                her.x, her.y = v.w.x + 8, v.w.y
                her.next_fire = 1e9                     # she only boards
                end = None
                try:
                    v.clock.sleep(1.0)
                except ocean.VoyageOver as e:
                    end = str(e)
                self.assertEqual((end == "boarded", bool(v.w.m["boarded"])), (boarded, boarded))

    def test_a_chase_repairs_sails_before_a_hull_that_lasts_to_the_dock(self):
        """Hull 80, Sails 45: today's order takes the Hull."""
        for policy, first in (("today", "hull"), ("line", "sails")):
            with self.subTest(policy=policy), mock.patch.object(loop_ocean, "HUNTED_REPAIR", policy):
                v = Voyage(start=(4150 - OPEN[0], 1610 - OPEN[1]))
                top = v.w.sc["ship"]["max"]
                v.w.g.update(hull=0.8 * top["hull"], sails=0.45 * top["sails"])
                name, size, wake, cs, infamy = v.w.sc["hunters"]["types"][0]
                her = v.w.add_hunter(name, size, wake, cs, infamy)
                her.x, her.y = v.w.x, v.w.y + 40
                done = []
                repaired = loop_ocean.OceanLoop._repair_at

                def spy(run, *a):
                    got = repaired(run, *a)
                    if run._falls:                      # the damage set above, no hit of hers
                        run._falls = []
                        got = repaired(run, *a)
                    if run._flight is not None and not done and run._gauges["hull"] < 85.0:
                        done.append("hull" if got[0] > run._gauges["hull"] else "sails" if got[1] > run._gauges["sails"] else "guns")
                    return got
                with mock.patch.object(loop_ocean.OceanLoop, "_repair_at", spy):
                    try:
                        v.sail(40, until=lambda r: bool(done))
                    except ocean.VoyageOver:
                        pass
                self.assertEqual(done, [first])

    def test_a_slow_hunter_is_outrun_and_the_voyage_goes_on(self):
        v, run, her = self.hunted(OPEN, (60, 0), "galleon", 100)
        self.assertNotEqual(run, "ship_sunk")
        self.assertEqual(v.w.m["hunter_volleys"], 0)
        self.assertEqual(run.stats.player_evasions, 1)
        self.assertGreater(ocean.cheb(her.x, her.y, v.w.x, v.w.y), 80)

    def test_a_slow_hunter_coming_on_a_slant_is_no_faster_for_it(self):
        """Her course along both axes at once read as 1.4 times her speed, and the ship ran for a dock from a galleon."""
        v, run, _ = self.hunted(OPEN, (90, 90), "galleon", 100)
        said = [kw["ai"]["escape"]["kind"] for _, kw in v.intents if "escape" in kw["ai"]]
        self.assertEqual(set(said), {"open"})
        self.assertEqual(run.stats.player_evasions, 1)

    def test_a_dock_without_its_dockmaster_is_left_for_the_next_one(self):
        v, end, _ = self.hunted((4150, 1610), (0, 40), "small", 300, no_dock="DTF")
        self.assertEqual(end, "docked")
        self.assertGreater(v.w.g["hull"] / v.w.sc["ship"]["max"]["hull"], 0.3)

    def test_steering_commands_come_as_a_hand_gives_them(self):
        """Live 2027-01-01: a quarter of them 0.26 s apart, the loop's beat, and two within 0.01 s."""
        v = Voyage(ships=[(40, -20, "orc", "medium")], spots=[(0, 0), (70, 30), (-60, 50)])
        at, said = [], v.w._command
        v.w._command = lambda text: (at.append(v.w.t) if text[1:5] in ("Forw", "Back", "Left", "Righ", "Turn", "Stop") else None, said(text))
        v.sail(240)
        gaps = np.diff(at)
        self.assertGreater(len(gaps), 20)
        self.assertGreaterEqual(gaps.min(), loop_ocean.HAND_MIN_S - 0.01)
        beat = np.mean(np.abs(gaps / lf.TICK_S - np.round(gaps / lf.TICK_S)) < 0.06)
        self.assertLess(beat, 0.35)                         # (even odds would be 0.12)

    def test_a_strangers_dockmaster_on_the_way_is_passed_by(self):
        """Live 2027-01-01 16:31: 180 tiles short of the guild house she stopped at one and the run ended there."""
        v, seen = Voyage(spots=(), start=(4150 - OPEN[0], 1610 - OPEN[1])), []

        def until(r):
            if r.phase == "to_dock" and not seen:
                seen.append((v.w.x, v.w.y))
                v.w.send(P.mobile(0xBABBB, 400, v.w.x + 4, v.w.y - 6, 0, noto=7), P.name(0xBABBB, "VoidDockma"),
                         P.says(0xBABBB, "VoidDockma", "VoidDockma the dockmaster", kind=6))
            return False
        try:
            v.sail(200, until=until, max_min=0.05)
        except ocean.VoyageOver as e:
            self.assertEqual(str(e), "docked")
        self.assertTrue(seen and v.w.m["docked"])
        self.assertLess(ocean.cheb(v.w.x, v.w.y, 4156, 1425), 20)

    def test_a_corpse_no_deck_tile_reaches_is_not_walked_for(self):
        """Live 2027-01-01 17:44: one 3 tiles off the rail, and he went round the mast for 113 s."""
        v = Voyage(spots=())
        run = v.sail(6)
        run._stop_ship(v.clock.monotonic())
        v.clock.sleep(1.0)
        steps, c2s = [], v.w.c2s
        v.w.c2s = lambda p: (steps.append(p[1]) if p[0] == 0x02 else None, c2s(p))
        beam, far = ocean.rotate(3, 0, v.w.facing), ocean.rotate(5, 0, v.w.facing)     # off the rail: 2 tiles, and 4
        for serial, (dx, dy), walks in ((0x42000001, far, False), (0x42000002, beam, True)):
            x, y = v.w.x + dx, v.w.y + dy
            v.w.send(P.ground_item(serial, 0x2006, 1, x, y, -5))
            st, _ = run.io.poll()
            steps.clear()
            at = run._step_on_deck_toward((x, y))
            self.assertEqual(ocean.cheb(*at, x, y) <= 2, walks)
            if not walks:
                self.assertEqual(steps, [])

    def test_a_monster_is_attacked_once_and_again_only_when_he_stops_swinging(self):
        v, said, up = Voyage(spots=[(0, 0)]), [], []
        v.w.sc["spots"]["spawn_p"] = 0.0
        c2s = v.w.c2s
        v.w.c2s = lambda p: (said.append(v.w.t) if p[0] == 0x05 else None, c2s(p))

        def until(r):
            if not up and r.fisher.throws >= 2:
                v.brings_up("husk crab").hits = 50_000
                up.append(v.w.t)
            if len(up) == 1 and v.w.t - up[0] > 40:
                up.append(len(said))
                v.w.target = None                       # the server has dropped it
            return len(up) == 2 and v.w.t - up[0] > 55
        v.sail(200, until=until)
        self.assertEqual(up[1], 1)
        self.assertEqual(len(said), 2)

    def test_a_full_aspect_is_raised_at_a_spot_and_not_in_a_fight(self):
        v, asked, up = Voyage(spots=[(0, 0)]), [], []
        v.w.sc["spots"]["spawn_p"] = 0.0
        v.w._item(loop_ocean.ASPECT_CORE, 2, v.w.pack, name="Harvest Aspect Core")
        v.w._item(loop_ocean.ASPECT_DISTILLATION, 1, v.w.pack, name="Harvest Aspect Distillation")

        def raised(io, name, human):
            asked.append((name, v.w.t, v.w.rel, bool(v.w.mobs)))
            return {"ok": True, "aspect": name, "tier": 4, "texts": []}

        def until(r):
            if not up and r.fisher.throws >= 2:
                m = v.brings_up("husk crab")
                m.hits = 2_000
                v.w.send(P.says(v.w.player.serial, "Logan Wolf", "(Harvest Aspect 2,500.0/2500 xp)"))
                up.append(v.w.t)
            return bool(asked) and v.w.t - asked[0][1] > 20
        with mock.patch.object(loop_ocean.aspects, "upgrade", raised):
            v.sail(240, until=until)
        self.assertEqual([(a[0], a[2], a[3]) for a in asked], [("Harvest", None, False)])

    def test_a_full_aspect_without_the_cores_ends_the_voyage_at_a_dock(self):
        at = 4150 - OPEN[0], 1610 - OPEN[1]
        v, full = Voyage(start=(at[0], at[1] + 50), spots=[at]), []

        def until(r):
            if not full and r.fisher.throws >= 2:
                v.w.send(P.says(v.w.player.serial, "Logan Wolf", "(Harvest Aspect 3,000.0/3000 xp)"))
                full.append(v.w.t)
            return False
        with self.assertRaises(ocean.VoyageOver) as e:
            v.sail(400, until=until)
        self.assertEqual(e.exception.why, "docked")

    def test_a_full_aspect_is_raised_at_home_with_what_it_takes(self):
        v = Voyage()
        run, did = v.sail(1), []
        sec = {"aspect": "Harvest", "tier": 5, "upgrade": 16, "cost": (3, 2)}
        h = {"dropoff": {"steps": [{"serial": "0x62657BB3", "name": "an aspect item tome", "in": "0x5656B661"}]}}

        def go(up, taken=True):
            did.clear()
            with mock.patch.multiple(loop_ocean.aspects, read=lambda io, human: {"sections": {"armor": {**sec, "upgrade": up}}},
                                     take_from_tome=lambda io, tome, name, cost, human: did.append((tome, name, cost)) or {"ok": taken},
                                     upgrade=lambda io, name, human: did.append(name) or {"ok": True}):
                run._raise_at_home(h)
            return list(did)
        took = (0x62657BB3, "Harvest", (3, 2))
        self.assertEqual((go(None), go(16)), ([], [took, "Harvest"]))
        self.assertEqual(run._aspects_left, set())
        self.assertEqual((go(16, taken=False), run._aspects_left), ([took], {"Harvest"}))     # and the next voyage isn't cut short for it

    def test_a_ship_that_lies_on_what_the_map_has_as_land_has_room_to_leave(self):
        """Live 2027-01-01 21:10:29: "boxed in" on two tiles of a shore the server let her over, she lay there for good."""
        v, mine = Voyage(), copy.copy(OM)
        r = v.sail(5)
        mine._tiles = OM.tiles.copy()
        pos, multi = (v.w.x, v.w.y), 0x0E
        world = {"items": {"0x42FEE593": {"graphic": multi, "data_type": 2, "x": pos[0], "y": pos[1]}}, "boats": {}, "self": {}}
        for dx, dy in ((-1, 1), (-1, 3)):
            mine._tiles[pos[1] + dy, pos[0] + dx] = False
        r._water = r.om = mine
        with mock.patch.object(ocean_nav.OceanMap, "for_hull", lambda om, *a, **kw: om):
            room = r._room(world, 1, 0x42FEE593, pos)
        at = hull.NEAR_TILES
        self.assertTrue(room.free()[2, at - 1:at + 2, at - 1:at + 2].all())         # (what the pilot steers by)

    def test_the_user_is_called_when_the_ship_is_stuck_and_a_player_about(self):
        """Live 2027-01-01 21:10:50: a carrack on the Spyglass, 73 to 108 tiles off for over three minutes, and not a word."""
        for friend, calls in ((False, 2), (True, 0)):
            with self.subTest(friend=friend):
                v, held, said = Voyage(spots=[(0, -60)]), [], []

                def until(r):
                    if not held and v.w.rel is not None:
                        her = ocean.Ship(v.w.serial(), "a carrack", "player", 24, v.w.x + 90, v.w.y, 0, 21)
                        her.radius, her.hue = 400, 68 if friend else v.w.sc["player_ships"]["hue"]
                        v.w.players.append(her)
                        held.append((v.w.x, v.w.y, v.clock.monotonic()))
                        r.mem, r._juncture = mock.Mock(con=None), lambda kind, sev, text, **kw: said.append((kind, sev, text))
                        r._job_event = lambda *a, **kw: None
                    if held:
                        v.w.x, v.w.y = held[0][:2]
                        v.w.rel = None                          # whatever she is told
                    return bool(held) and v.clock.monotonic() - held[0][2] > 30
                with mock.patch.object(loop_ocean.alerts, "mayday") as siren, \
                        mock.patch.object(loop_ocean.OceanLoop, "_keep_log"):
                    v.sail(90, until=until)
                told = [s for s in said if s[0] == "stuck_near_player"]
                self.assertEqual((len(told), siren.call_count), (min(calls, 1), calls))
                if told:
                    self.assertEqual(told[0][1], "urgent")
                    self.assertRegex(told[0][2], r"a carrack is (8|9)\d tiles east")

    def test_sargasso_is_for_a_ship_we_cannot_outrun_and_within_its_reach(self):
        """Live 2027-01-01 22:34:41: pressed 13 tiles off nothing came of it, at 11 it did. It has one clock with Mariner's Fortune,
        and the hotbar shows one of the two."""
        for tps, d, ready, used in ((6.3, 11, True, 1), (6.3, 13, True, 0), (4.5, 11, True, 0), (6.3, 11, False, 0)):
            with self.subTest(tps=tps, tiles=d, ready=ready):
                v = Voyage(spots=[(0, 0)])
                r = v.sail(3)
                her = ocean.Ship(v.w.serial(), "a small dragon ship", "player", 0, v.w.x + d, v.w.y, 0, 15)
                v.w._halt()
                v.w.near = [her]
                v.w.fortune_ready = v.w.t + (0 if ready else 100)
                v.w._bar_abilities()
                for _ in range(40):
                    r.io.poll()
                    r._entangle((v.w.x, v.w.y), [Chaser(float(her.x), float(her.y), tps)], v.clock.monotonic())
                    v.clock.sleep(0.25)
                self.assertEqual((v.w.m["sargassos"], v.w.shows_sargasso), (used, bool(used)))
                self.assertEqual(len(v.w.weed), 12 if used else 0)

    def test_the_fortune_waits_while_a_player_ship_is_about_and_comes_back_after(self):
        v = Voyage(spots=[(0, 0)])
        r = v.sail(3)
        about = [mock.Mock(track=mock.Mock(group="player"), tier="watch")]
        now = v.clock.monotonic()
        v.w.shows_sargasso = True
        v.w._bar_abilities()
        for threats, held, shows in ((about, True, True), ([], False, False)):
            r.threats, r.last_ability_t = threats, now
            r._keep_sargasso(r.io.poll()[0]["world"], now)
            v.clock.sleep(1.0)
            r.io.poll()
            self.assertEqual((r.last_ability_t > now, v.w.shows_sargasso), (held, shows))

    def test_our_own_seaweed_is_kept_off_but_what_lies_under_us_holds_no_ship(self):
        r, (x, y) = Voyage().sail(3), OPEN
        ship = {"0x00000001": {"graphic": 0x0C, "data_type": 2, "x": x, "y": y}}
        weed = lambda dx, dy: {"graphic": loop_ocean.SEAWEED, "data_type": 0, "x": x + dx, "y": y + dy, "container": None}
        self.assertEqual(r._room({"items": {**ship, "0x02": weed(0, 2)}, "boats": {}, "self": {}}, 1, 1, (x, y)).solid, set())
        room = r._room({"items": {**ship, "0x02": weed(0, -14)}, "boats": {}, "self": {}}, 1, 1, (x, y))
        self.assertEqual(room.solid, {(0, -14)})

    def test_the_hold_is_filled_under_way(self):
        """User 2027-01-01: it took 258 s of an hour with the ship lying still."""
        v, put = Voyage(spots=[(0, 0), (0, -150)]), []
        v.w.sc["spots"]["spawn_p"] = 0.0
        drag = loop_ocean.boat_dock.paced_drag_drop

        def spy(io, serial, amount, dest, **kw):
            ok = drag(io, serial, amount, dest, **kw)
            if dest == v.w.hold:
                put.append((v.w.rel is not None, ok))
            return ok

        def until(r):
            if r.fisher.throws == 2 and not v.w.items_given:
                v.w.items_given = [v.w._give(ocean.NET, 1, v.w.pack, name="a special fishing net") for _ in range(5)]
            return len(put) >= 5
        v.w.items_given, v.w.sc["ship"]["crew"] = [], []      # (they stand in his way to the hatch)
        with mock.patch.object(loop_ocean.boat_dock, "paced_drag_drop", spy):
            r = v.sail(200, until=until)
        self.assertEqual(r.stats.spots_fished, 1)
        self.assertEqual(put, [(True, True)] * 5)

    def test_it_is_not_filled_near_a_hostile_ship_or_in_a_flight_or_close_to_the_berth(self):
        v = Voyage(spots=[(0, -150)])
        r = v.sail(60, until=lambda r: r.phase == "to_spot" and v.w.rel is not None and len(r.route) > 0)
        calls = []
        with mock.patch.object(lf.FishingLoop, "_organize_loot", lambda self, w, me: calls.append(1)), \
                mock.patch.object(r, "_last_st", r.io.poll()[0]):
            r.foes, r._item_used = [], False
            r._stow_under_way()
            self.assertEqual(len(calls), 1)
            pos = v.w.x, v.w.y
            for change in (dict(foes=[Foe(pos[0] + 40, pos[1])]), dict(_flight=Escape("open", [pos], 0.0, 0.0)), dict(route=[(pos[0], pos[1] - 10)]),
                           dict(phase="fish"), dict(_item_used=True)):
                with self.subTest(change=list(change)), mock.patch.multiple(r, **change):
                    r._stow_under_way()
                    self.assertEqual(len(calls), 1)

    def test_only_what_our_net_brought_up_is_fought(self):
        """User 2027-01-02: "if a mob didn't spawn from our fishing net we don't need to fight it". Each first seen: with the game's line
        just before or after it, long after one, far off, and aboard."""
        v = Voyage()
        r = v.sail(0)
        w = r.io.poll()[0]["world"]
        me, own = loop_ocean.combat._serial(w["self"]["serial"]), v.w.sc["ship"]["serial"]
        sx, sy, K = w["self"]["x"], w["self"]["y"], "0x00000999"
        boat = next(iter(w["boats"].values()), {})
        t = v.clock.monotonic()
        for line, dx, aboard, fought in ((-0.4, 5, False, True), (0.3, 5, False, True), (-46.0, 8, False, False), (0.0, 18, False, False),
                                         (None, 8, False, False), (None, 1, True, True)):
            with self.subTest(line=line, dx=dx, aboard=aboard):
                r._met, r._looked_t, r.target_spot = {}, t - 0.2, (sx, sy)
                r._emerged.clear()
                if line is not None:
                    r._emerged.append(t + line)
                mob = {"graphic": 47, "name": "a reaper", "notoriety": 3, "hits": 80, "hits_max": 100, "z": -5, "flags": 0, "x": sx + dx, "y": sy}
                seen = {**w, "boats": {f"0x{own:08X}": {**boat, "passengers": [K] if aboard else []}}, "mobiles": {K: mob}}
                r._pick_fight_target(seen, me, own, t)
                near = {**seen, "mobiles": {K: {**mob, "x": sx + min(dx, 8)}}}
                self.assertEqual(r._pick_fight_target(near, me, own, t + 60.0) is not None, fought)
                r.phase = "fish"
                r._pick_fight_target(near, me, own, t + 60.0, hurt=True)
                self.assertEqual(r.target_spot is not None, fought)         # not fought, it is sailed away from

    def test_the_game_says_when_a_net_brings_something_up(self):
        v = Voyage(spots=[(0, 0)])
        v.w.sc["spots"]["spawn_p"] = 1.0
        r = v.sail(200, until=lambda r: r.phase == "fight")
        self.assertEqual((r.phase, len(r._emerged) > 0), ("fight", True))

    def test_a_spot_on_the_way_brings_us_nearer(self):
        """User 2027-01-02: "supposed to be taking a castaway to Terran but it's actually working its way away from Terran"."""
        r = Voyage().sail(0)
        pos, town = OPEN, (OPEN[0], OPEN[1] + 250)
        for spot, on_the_way in (((0, 100), True), ((40, 60), True), ((0, -60), False), ((-60, 0), False), ((60, -10), False), ((-120, 20), False)):
            with self.subTest(spot=spot):
                self.assertEqual(r._detour_s(pos, (OPEN[0] + spot[0], OPEN[1] + spot[1]), town) < math.inf, on_the_way)

    def boss(self, v, dx, dy):
        """The Insatiable Maw in the water (dx, dy) from our ship."""
        m = v.w.add_mob("sea serpent")
        m.x, m.y, m.hits = v.w.x + dx, v.w.y + dy, 100_000
        v.w.send(P.mobile(m.serial, 0x2E6, m.x, m.y, -5, noto=6, flags=0), P.says(m.serial, "The Insatiable Maw", "[Mini Boss]"))
        return m

    def test_a_boss_is_kept_clear_of_and_the_spots_by_it(self):
        """Live 2027-01-02 03:58:04: the runner sailed over The Insatiable Maw and fished 18 tiles from it."""
        v, met, near = Voyage(spots=[(0, 0), (0, -50), (150, 0)]), [], []
        v.w.sc["spots"]["spawn_p"] = 0.0

        def until(r):
            if not met and r.phase == "fish" and r.fisher.throws >= 1:
                met.append((self.boss(v, 10, 10), v.clock.monotonic()))
            if met and v.clock.monotonic() - met[0][1] > 12:
                near.append(ocean_nav.ocean_cheb((v.w.x, v.w.y), (met[0][0].x, met[0][0].y)))
            return bool(met) and r.stats.spots_fished >= 1 and v.clock.monotonic() - met[0][1] > 12
        r = v.sail(300, until=until)
        self.assertGreater(near[-1], 28)
        self.assertGreater(r._char_xy(r.io.poll()[0], None)[0], OPEN[0] + 100)          # the far spot is fished, not the one 50 tiles off
        x, y, seen = r._bosses["The Insatiable Maw"]
        self.assertTrue(r._near_boss((x + 40, y)))
        r._boss_ids.clear()
        with mock.patch.object(r.belief, "tracks", {}):
            r._note_bosses({"mobiles": {}}, (v.w.x, v.w.y), seen + loop_ocean.BOSS_S + 1, [], [])
        self.assertFalse(r._near_boss((x + 40, y)))

    def test_a_boss_on_the_spyglass_is_kept_clear_of_from_afar(self):
        v = Voyage(spots=[(0, 0)])
        r = v.sail(0)
        pos, now, told, hazards = (v.w.x, v.w.y), v.clock.monotonic(), [], []
        r._juncture = lambda kind, *a, **kw: told.append(kind)
        r.belief._note_us(*map(float, pos), v.clock.time())
        for i in range(4):
            r.belief.scan([Sight("boss", "The Insatiable Maw", 120 - 10 * i, 0.0)], (pos[0] + 10.0 * i, float(pos[1])), v.clock.time(), full=False)
            v.clock.sleep(6.0)
        tr = next(t for t in r.belief.tracks.values() if t.kind == "boss")
        with mock.patch.object(type(tr), "spread", lambda self: 5.0):
            for _ in range(2):
                r.target_spot = pos[0] + 110, pos[1] + 20
                r._note_bosses({"mobiles": {}}, pos, now, [], hazards)
        self.assertEqual((told, r.target_spot), (["boss_seen"], None))
        self.assertTrue(hazards and r._near_player_hazard((pos[0] + 100, pos[1]), []))
        self.assertFalse(r._near_player_hazard(pos, []))

    def test_a_patrol_goes_where_a_route_leads(self):
        """Live 2027-01-02 00:18:38, off Anchor's Rest: all but the water behind the wall west of the bay was searched already."""
        v = Voyage(start=(3800 - OPEN[0], 582 - OPEN[1]))
        r = v.sail(0)
        cover = r.belief.coverage
        cover.swept[:] = v.clock.time()
        cover.swept[:, : 3700 // cover.CELL] = -math.inf
        st = r.io.poll()[0]
        pos = r._me_and_boat(st)[1]
        hazards = r._house_hazards()
        self.assertFalse(lf.FishingLoop._plan_route(r, pos, (3620, 582), hazards))       # the wall
        to = r._patrol_to(pos, hazards)
        self.assertTrue(to is not None and r.route and r.route_goal == to)

    def test_with_no_patrol_leg_at_all_the_seer_is_told_once(self):
        v, told = Voyage(), []
        r = v.sail(0)
        r._juncture = lambda kind, *a, **kw: told.append(kind)
        r._plan_route = lambda *a: False
        for _ in range(4):
            self.assertIsNone(r._patrol_to((v.w.x, v.w.y), []))
            v.clock.sleep(15.0)
        self.assertEqual(told, ["stuck_at_sea"])

    def test_a_crash_leaves_no_ship_sailing_on(self):
        v, moving = Voyage(spots=()), []
        run = v.sail(60, until=lambda r: v.w.rel is not None)
        moving.append(v.w.rel)
        run._ensure_launched = lambda st: st
        with mock.patch.object(run, "step_once", side_effect=TypeError("a bug")), self.assertRaises(TypeError):
            run.run()
        self.assertEqual((moving[0] is not None, v.w.rel), (True, None))

    def test_a_captcha_does_not_stop_the_run_for_a_dock(self):
        """It lay still 30 tiles off the berth, where the last of the way was the dock phases' own."""
        up, there = [], []

        def until(v, r, _her):
            if not up and r._flight is not None:
                up.append(v.clock.monotonic())
                r._captcha = {"mode": "human"}
                r._captcha_step = lambda *_: "wait"
                r._captcha_threat = lambda *_: None
            elif up and not there and ocean.cheb(v.w.x, v.w.y, *r._flight.points[-1]) <= 2:
                there.append(v.clock.monotonic())
                r._captcha = None
                del r._captcha_step
        with mock.patch.object(loop_ocean, "SARGASSO_R", -1.0):         # (it ends the chase before the berth)
            _, end, _ = self.hunted((4150, 1610), (0, 40), "small", 300, until)
        self.assertTrue(there)
        self.assertEqual(end, "docked")

    def test_a_hunter_lost_by_the_time_we_lie_at_the_dock_does_not_end_the_voyage(self):
        lost = []

        def until(v, r, her):
            if not lost and r.phase == "dock":
                lost.append(v.clock.monotonic())
                v.w.players.remove(her)
                v.w.near = [s for s in v.w.near if s is not her]
                v.w._unsee(her)
                r.belief.tracks.clear()
            return bool(lost) and r.phase not in ("dock", "to_dock")
        v, run, _ = self.hunted((4150, 1610), (0, 40), "small", 300, until)
        self.assertNotIsInstance(run, str)
        self.assertLess(v.clock.monotonic() - lost[0], 3)

    def test_a_slow_ship_that_only_lies_there_ends_no_voyage(self):
        """In the bay by Terran there is no outlasting her: the ship lies at the dock till she is no danger any more. One
        that comes after all finds it docked."""
        for comes in (False, True):
            with self.subTest(comes=comes):
                v, waited = Voyage(start=(914 - OPEN[0], 1622 - OPEN[1])), []
                her = ocean.Ship(v.w.serial(), "a carrack", "player", 24, 898, 1682, 0, 21)
                her.radius, her.hue, her.crew = 146, v.w.sc["player_ships"]["hue"], [(v.w.serial(), "Corvin")]
                v.w.players.append(her)

                def until(r):
                    if r._wait is not None and not waited:
                        waited.append(v.clock.monotonic())
                        if comes:
                            her.hunter = v.w.t
                            v.w._hunt(her)
                    return bool(waited) and r._wait is None and r._flight is None and r.phase != "dock"
                try:
                    run = v.sail(260, until)
                except ocean.VoyageOver as e:
                    run = str(e)
                self.assertTrue(waited)
                self.assertEqual(run == "docked", comes)
                self.assertEqual(v.w.m["hunter_volleys"], 0)

    def test_a_corpse_bound_for_is_forgotten_in_a_flight(self):
        """Kept, no other corpse was ever looked for again."""
        def until(_v, r, _her):
            if r._flight is None:
                r.phase, r.target_corpse = "loot_corpse", (0x40009999, OPEN)
                r.looted_corpses.clear()
            return r._flight is not None
        _, run, _ = self.hunted(OPEN, (110, 0), "galleon", 60, until)
        self.assertEqual((run._flight.kind, run.target_corpse), ("open", None))

    @mock.patch.multiple("ocean_pilot", HAND_GAP_S=0.001, HAND_HASTE_S=0.001)
    def test_an_npc_ship_is_drawn_off_the_only_spot_when_asked_to(self):
        """(At a hand's pace it comes off in 11 of 15: docs/FISHING_AI.md.)"""
        loop_ocean.LURE = True
        try:
            for dx, dy in ((6, 4), (-9, 3), (2, -10)):
                with self.subTest(ship=(dx, dy)):
                    v = Voyage(ships=[(dx, dy, "orc", "galleon")], spots=[(0, 0)])
                    v.w.sc["spots"]["spawn_p"] = 0.0         # what is lost is lost to the ship
                    run = v.sail(400, until=lambda r: r.stats.spots_fished >= 1)
                    self.assertEqual(run.stats.spots_fished, 1)
                    self.assertGreater(v.w.g["hull"] / v.w.sc["ship"]["max"]["hull"], 0.85)
            # one as fast as we are would catch us at it: its spot is left
            v = Voyage(ships=[(6, 4, "orc", "medium")], spots=[(0, 0)])
            v.sail(200)
            self.assertEqual((v.w.m["throws"], v.w.m["volleys"]), (0, 0))
        finally:
            loop_ocean.LURE = False

    def test_the_intent_carries_the_helm_for_the_live_page(self):
        v = Voyage(spots=[(0, 0)])
        v.sail(12)
        helms = [kw["ai"]["helm"] for _, kw in v.intents if kw["ai"]["helm"]["chosen"]]
        self.assertGreater(len(helms), 5)
        self.assertEqual(len(helms[-1]["pose"]), 3)
        self.assertTrue(all(isinstance(n, int) for p in helms[-1]["chosen"] for n in p))


@unittest.skipUnless(OM is not None, "map0.uoo not installed")
class NorthSeam(unittest.TestCase):
    """Live 2027-01-02 02:12:33 bound for Outpost she crossed the north seam, off the runner's map: it called itself boxed in, and
    what followed cost Logan's life. Now the sea goes on there."""

    @staticmethod
    def off(at):
        return at[0] - OPEN[0], at[1] - OPEN[1]

    def sail_by(self, v, goals, seconds):
        """The runner sent from one of `goals` to the next; (it, each tick's (place, boxed in, tracks known), goals left)."""
        left, log = list(goals), []

        def until(r):
            at = r._helm_pos
            log.append((at, r.helm.boxed_t is not None, {t.name for t in r.belief.tracks.values()}))
            if at is not None and left and ocean_nav.ocean_cheb(at, left[0]) <= 20:
                left.pop(0)
                r.route = []
            return not left
        with mock.patch.object(loop_ocean.OceanLoop, "_patrol_to", lambda _r, pos, _hz: left[0]):
            return v.sail(seconds, until), log, left

    def test_a_ship_sails_over_it_and_back_without_a_halt_and_knows_what_she_left(self):
        v = Voyage(ships=[(*self.off((4330, 100)), "orc", "medium")], start=self.off((4400, 60)))
        run, log, left = self.sail_by(v, [(4193, 45), (4193, 6000), (4193, 60)], 150)
        self.assertEqual((left, v.w.m["seam_crossings"]), ([], 2))
        self.assertEqual((run.stats.stalls, v.w.m["blocked"], any(boxed for _, boxed, _ in log)), (0, 0, False))
        self.assertLess(v.w.t, 110)                     # 530 tiles of way
        over = [known for at, _, known in log if at is not None and ocean_nav.far_side(at[1])]
        self.assertGreater(len(over), 50)
        self.assertTrue(all("a medium orc ship" in known for known in over))
        self.assertIn("a medium orc ship", log[-1][2])

    def test_ships_across_the_way_along_the_north_edge_are_passed_over_the_seam(self):
        """Two abreast: between the seam and the shore at y 100 there is no water out of their reach."""
        for ships in ((), [(*self.off((3300, 45)), "orc", "medium"), (*self.off((3300, 82)), "norse", "large")]):
            with self.subTest(ships=len(ships)):
                v = Voyage(ships=ships, start=self.off((3100, 60)))
                run, _, left = self.sail_by(v, [(3425, 60)], 120)
                self.assertEqual((left, v.w.m["seam_crossings"] > 0), ([], len(ships) > 0))
                self.assertFalse(ocean_nav.far_side(v.w.y))
                self.assertEqual((v.w.m["volleys"], run.stats.stalls), (0, 0))

    def test_an_escape_leads_over_it(self):
        """A pocket of the north coast, land east and south, the galleon at its mouth."""
        v = Voyage(start=self.off((3600, 42)))
        name, size, wake, cs, infamy = next(t for t in v.w.sc["hunters"]["types"] if t[1] == "galleon")
        her = v.w.add_hunter(name, size, wake, cs, infamy)
        her.x, her.y = 3530, 42
        run = v.sail(90)
        self.assertGreater(v.w.m["seam_crossings"], 0)
        self.assertEqual((v.w.m["hunter_volleys"], run.stats.stalls), (0, 0))
        self.assertGreater(ocean_nav.ocean_cheb((v.w.x, v.w.y), (her.x, her.y)), 150)

    def test_a_ship_on_the_far_side_comes_back_by_herself_and_only_then_fishes(self):
        """4292,5963 is where the runner stood helpless."""
        v = Voyage(spots=[self.off((4310, 5925)), self.off((4400, 80))], start=self.off((4292, 5963)))
        bound = set()

        def until(r):
            bound.update(at for at in (r.target_spot, r.route_goal) if at is not None)
            return r.stats.spots_fished >= 1
        run = v.sail(300, until)
        self.assertEqual((run.stats.spots_fished, v.w.m["seam_crossings"], run.stats.stalls), (1, 1, 0))
        self.assertFalse([at for at in bound if ocean_nav.far_side(at[1])])
        self.assertEqual(v.w.spots[0].left, 10)                 # the one beside her was let be


@unittest.skipUnless(OM is not None, "map0.uoo not installed")
class Ashore(unittest.TestCase):
    """Docked from a player ship: where Logan may wait, and out again."""
    DTF, SHELTER = (4150, 1610), (1961, 2637)

    def chased(self, start, seconds, until=None, setup=None, walk=None, **cfg):
        """(voyage, its end, or None) with a fast hunter 40 tiles behind us, who leaves a while after we have docked. `walk`:
        his walks ashore instead of the simulator's."""
        v = Voyage(start=(start[0] - OPEN[0], start[1] - OPEN[1]))
        v.w.land = True
        self.hunter(v)
        if setup:
            setup(v)
        walk = walk or ocean_run.walker(v.w, v.clock.sleep)
        try:
            with mock.patch.object(loop_ocean.OceanLoop, "_walk_land", lambda _r, *a: walk(*a)), \
                    mock.patch.object(loop_ocean.OceanLoop, "_recall_own_rune", ocean_run._gone_home):
                v.run = v.sail(seconds, until and (lambda r: until(v, r)), **cfg)
        except ocean.VoyageOver as e:
            return v, str(e)
        return v, None

    @staticmethod
    def hunter(v):
        name, size, wake, cs, infamy = v.w.sc["hunters"]["types"][0]
        her = None
        while her is None:                              # (no water at the rim of its sight is found now and then)
            her = v.w.add_hunter(name, size, wake, cs, infamy)
        her.x, her.y, her.next_fire = v.w.x, v.w.y + 40, 1e9
        return her

    def test_he_waits_at_the_guild_house_and_sails_again_but_once(self):
        docked, out = [], []

        def until(v, r):
            if v.w.m["relaunches"] and not out:
                out.append(v.w.t)
                docked.append(v.w.docked_t)
            if out and v.w.t - out[0] > 60 and len(docked) == 1:
                docked.append(v.w.m["tiles"])
                self.hunter(v)                          # another comes
            return False
        v, end = self.chased(self.DTF, 900, until)
        self.assertEqual((end, v.w.m["relaunches"]), ("docked", 1))
        self.assertGreaterEqual(out[0] - docked[0], loop_ocean.ASHORE_S)
        self.assertLess(out[0] - docked[0], 300)

    def test_elsewhere_he_waits_only_where_the_docking_brought_him_under_the_guards(self):
        start = OM.approach_point((self.SHELTER[0] + 110, self.SHELTER[1]), min_clearance=4, max_radius=40)
        for guarded in (True, False):
            with self.subTest(guarded=guarded):
                def setup(v, guarded=guarded):
                    v.w.docks = [d for d in v.w.docks if d["id"] == "pub_shelter_island"]
                    v.w.sc["docks"]["guarded"] = ["pub_shelter_island"] if guarded else []
                v, end = self.chased(start, 500, lambda v, r: v.w.m["relaunches"] and v.w.ashore is None, setup)
                self.assertEqual((end, v.w.m["relaunches"]), (None, 1) if guarded else ("docked", 0))

    def test_guards_met_on_the_way_in_are_none_at_a_dock_beyond_them(self):
        """Sailing in to Snake's Eye (20261230_233551) the ship crossed their border 26 tiles from where Logan then stood,
        and left again. Of leaving the server does not always tell."""
        r = Voyage().sail(1)
        dock = {"id": "pub_snakes_eye", "name": "Snake's Eye", "x": 1943, "y": 2886}

        def st(x, y):
            return {**r._last_st, "movement": {}, "world": {**r._last_st["world"], "self": {**r._last_st["world"]["self"], "x": x, "y": y}}}
        r.observe_events([{"ev": "cliloc", "cliloc": 500112}], None, st(1921, 2907))
        self.assertEqual(r._no_second_leg(st(1947, 2885), dock), "no town guards here")
        # Prevalia South (20261230_215327): under them from 17 tiles before the dock on, and no second word at the docking
        r.observe_events([{"ev": "cliloc", "cliloc": 500112}], None, st(2029, 1635))
        self.assertIsNone(r._no_second_leg(st(2012, 1646), {**dock, "id": "pub_prevalia_south"}))
        r.observe_events([{"ev": "cliloc", "cliloc": 500113}], None, st(2012, 1646))
        self.assertEqual(r._no_second_leg(st(2012, 1646), {**dock, "id": "pub_prevalia_south"}), "no town guards here")

    def test_where_no_ship_is_to_be_had_he_goes_home(self):
        """The way to the shore cut, or a launch refused for longer than it is waited for."""
        def no_way(_goal, _radius, label):
            raise WalkFailed(f"{label}: too many blocked moves")
        for why, walk, refused_s in (("walk", no_way, 60), ("launch", None, 2000)):
            with self.subTest(why=why):
                v, end = self.chased(self.DTF, 900, walk=walk, setup=lambda v, s=refused_s: v.w.sc["ship"].update(relaunch_s=s))
                self.assertEqual((end, v.w.m["relaunches"]), ("docked", 0))
                self.assertGreater(v.w.t - v.w.docked_t, loop_ocean.ASHORE_S)

    def test_a_voyage_with_nothing_left_to_do_is_not_gone_on_with(self):
        """Its spots fished, or its time eaten up by the ship that stays."""
        for what, cfg, leave_s, waits in (("spots", {"max_spots": 1}, 20, False), ("time", {"max_min": 17.0}, 400, True)):
            with self.subTest(what=what):
                def setup(v, leave_s=leave_s):
                    v.w.sc["hunters"].update(leave_s=[leave_s, leave_s], give_up_s=5000)

                def until(_v, r):
                    r.stats.spots_fished = int(r._flight is not None)
                    return False
                v, end = self.chased(self.DTF, 1200, until, setup, **cfg)
                self.assertEqual((end, v.w.m["relaunches"]), ("docked", 0))
                self.assertEqual(v.w.t - v.w.docked_t > 60, waits)

    def test_dead_ashore_the_run_ends_as_a_death(self):
        """On the walk to the shore; he was sent home, which a ghost can't go."""
        def killed(_goal, _radius, label):
            pl = v_at[0].w.player
            pl.hits, pl.dead, pl.body = 0.0, True, 0x192
            v_at[0].w.send(b"\x2c\x00", ocean.P.mobile(pl.serial, pl.body, pl.x, pl.y, pl.z, noto=1))
            v_at[0].clock.sleep(0.5)
            raise WalkFailed(f"{label}: too many blocked moves")
        v_at = []
        v, end = self.chased(self.DTF, 900, setup=v_at.append, walk=killed)
        self.assertIsNone(end)
        self.assertEqual(v.run.end_reason, "dead")

    def test_hurt_ashore_he_goes_home(self):
        def setup(v):
            def hit():
                if v.w.ashore is not None and v.w.t - v.w.docked_t > 20:
                    v.w.player.hits -= 30
                    v.w._hits()
                else:
                    v.w.after(1.0, hit)
            v.w.after(1.0, hit)
        v, end = self.chased(self.DTF, 500, setup=setup)
        self.assertEqual((end, v.w.m["relaunches"]), ("docked", 0))
        self.assertLess(v.w.t - v.w.docked_t, 30)

    def test_a_player_ship_that_stays_in_view_sends_him_home(self):
        def setup(v):
            v.w.sc["hunters"].update(leave_s=[5000, 5000], give_up_s=5000)
        v, end = self.chased(self.DTF, 1200, setup=setup)
        self.assertEqual((end, v.w.m["relaunches"]), ("docked", 0))
        self.assertGreater(v.w.t - v.w.docked_t, loop_ocean.ASHORE_MAX_S)

    def test_a_broken_hull_is_mended_at_the_dock_first(self):
        left = []

        def until(v, r):
            if v.w.m["relaunches"] and v.w.rel is not None and not left:
                left.append(v.w.g["hull"] / v.w.sc["ship"]["max"]["hull"])
            return bool(left)

        def setup(v):
            def hit():
                if v.w.ashore is None:
                    v.w.after(0.5, hit)
                else:
                    v.w.g["hull"] = 0.35 * v.w.sc["ship"]["max"]["hull"]
            v.w.after(0.5, hit)
        v, end = self.chased(self.DTF, 900, until, setup)
        self.assertIsNone(end)
        self.assertGreaterEqual(left[0], 0.595)

    def test_what_the_hold_carries_leaves_in_a_crate_before_a_docking_under_her_guns(self):
        """Docking empties the Hold."""
        low = []

        def setup(v):
            v.w._give(ocean.NET, 3, v.w.hold, name="a special fishing net")

        def until(v, r):
            if not low and r._flight is not None and ocean.cheb(v.w.x, v.w.y, *r._flight.points[-1]) <= 40:
                low.append(1)
                v.w.g["hull"] = 0.12 * v.w.sc["ship"]["max"]["hull"]
            for her in v.w.players if low else ():
                her.x, her.y = v.w.x + 10, v.w.y
                v.w._moved(her, 0)
            return v.w.ashore is not None
        v, _ = self.chased(self.DTF, 200, until, setup)
        self.assertTrue(low)
        self.assertEqual(v.w.m["crates"], 1)
        self.assertGreaterEqual(v.w.m["nets_banked"], 3)

    def test_voluntary_touch_and_go_routes_to_guarded_dock_skips_3min_wait_and_repeats(self):
        """Pending salvage locks in via Crate + Dock Ship + ~60 s relaunch at a guarded dock (skipping closer unguarded
        docks and the 3-minute PK ashore hold) without spending the once-a-voyage PK relaunch."""
        start = OM.approach_point((self.SHELTER[0] + 70, self.SHELTER[1]), min_clearance=4, max_radius=40)
        v = Voyage(start=(start[0] - OPEN[0], start[1] - OPEN[1]), spots=[(80, 0), (-80, 0)])
        v.w.land = True
        v.w.sc["spots"]["spawn_p"] = 0.0
        # Keep guarded Shelter Island (70t W) + a closer unguarded dock (35t E, outside 11t opportunistic-crate range)
        shelter = next(d for d in v.w.docks if d["id"] == "pub_shelter_island")
        unguarded_xy = OM.approach_point((start[0] + 35, start[1]), min_clearance=3, max_radius=12)
        unguarded = {**shelter, "id": "pub_saltshore", "name": "Saltshore", "x": unguarded_xy[0], "y": unguarded_xy[1], "seen": False}
        v.w.docks = [unguarded, shelter]
        v.w.sc["docks"]["guarded"] = ["pub_shelter_island"]
        v.w._give(ocean.NET, 6, v.w.hold, name="a special fishing net")
        # Damaged before docking (`_recovering=True`): relaunch clears `_gauges` inside `_work` without KeyError
        v.w.g.update(hull=0.55 * v.w.sc["ship"]["max"]["hull"])

        tng_times: list[tuple[float, float]] = []
        docked_where: list[str] = []
        orig_ashore = v.w._go_ashore
        v.w._go_ashore = lambda k: (docked_where.append(k["id"]), orig_ashore(k))
        seeded = [0]

        def until(r):
            if seeded[0] == 0:
                seeded[0] = 1
                r._hunters[99] = v.clock.monotonic()            # wary risk after a recent contact
                r.observe_events([
                    {"ev": "speech_heard", "text": "2 Crew Contracts added to pending salvage."},
                    {"ev": "speech_heard", "text": "*2 Crew Contracts added to pending salvage*"},
                    {"ev": "speech_heard", "text": "1 Ship Upgrades added to pending salvage."},
                ])
                self.assertEqual((r._pending_contracts, r._pending_upgrades), (2, 1))
            if v.w.m["relaunches"] == seeded[0] and v.w.ashore is None and len(tng_times) < seeded[0]:
                tng_times.append((v.w.docked_t, v.w.t))
                if seeded[0] == 1:
                    seeded[0] = 2
                    r.observe_events([{"ev": "speech_heard", "text": "3 Ship Upgrades added to pending salvage."}])
                else:
                    return True
            return False

        walk = ocean_run.walker(v.w, v.clock.sleep)
        with mock.patch.object(loop_ocean.dockmasters_mod, "load_dockmasters", return_value=[unguarded, shelter]), \
                mock.patch.object(loop_ocean.OceanLoop, "_walk_land", lambda _r, *a: walk(*a)), \
                mock.patch.object(loop_ocean.OceanLoop, "_recall_own_rune", ocean_run._gone_home):
            run = v.sail(700, until, max_min=60.0)
        self.assertEqual(docked_where, ["pub_shelter_island", "pub_shelter_island"])
        self.assertEqual(len(tng_times), 2)
        for t_dock, t_out in tng_times:
            self.assertLess(t_out - t_dock, 110.0)              # ~60 s cooldown, NOT the 180 s PK wait
        self.assertEqual((v.w.m["crates"], v.w.m["nets_banked"]), (1, 6))
        self.assertFalse(run._relaunched)                       # PK once-a-voyage relaunch still available
        self.assertEqual((run._pending_contracts, run._pending_upgrades), (0, 0))


@unittest.skipUnless(OM is not None, "map0.uoo not installed")
class Choices(unittest.TestCase):
    def setUp(self):
        self.run_ = Voyage().sail(1)

    def test_where_we_lie_is_out_of_every_hostile_ships_reach_and_in_reach_of_the_spot(self):
        r = self.run_
        r.foes = [Foe(OPEN[0] + 18, OPEN[1]), Foe(OPEN[0], OPEN[1] - 30)]
        x, y = r._lie_at((OPEN[0] + 60, OPEN[1] + 60), OPEN, ())
        self.assertTrue(all(ocean_nav.ocean_cheb((x, y), (f.x, f.y)) >= loop_ocean.KEEP_R for f in r.foes))
        self.assertLessEqual(ocean_nav.ocean_cheb((x, y), OPEN), loop_ocean.SPOT_FAR)
        r.foes = [Foe(OPEN[0] + dx, OPEN[1] + dy) for dx, dy in ((18, 0), (-18, 0), (0, 18), (0, -18))]
        self.assertIsNone(r._lie_at(OPEN, OPEN, ()))

    def page(self, origin, *places):
        """A Spyglass page with just these spots, each known to the tile."""
        r, rows = self.run_, []
        r.belief.tracks.clear()
        r.belief.pos = origin
        for i, (x, y) in enumerate(places):
            d = int(ocean_nav.ocean_cheb(origin, (x, y)))
            way = ocean.COMPASS[ocean.compass(*origin, x, y)]
            tr = r.belief._new(Sight("fishing_spot", "a fishing spot", d, fs.COMPASS_ANGLES[way.lower()]), origin, r.wall())
            r.belief._pin(tr, float(x), float(y), (0.0, 0.0), r.wall())
            r.belief.tracks[tr.id] = tr
            rows.append(fs.SpyglassRow(i, "fishing_spot", "a fishing spot", d, way, 28837, 2603, 100 + i, 200 + i))
        r._last_st = {**r._last_st, "world": {**r._last_st["world"], "tracking": {}}}
        return fs.SpyglassParsed(1, True, 97, 194, rows)

    def bound(self, town, pos, serial=0x5AC5D):
        """Where the runner takes a castaway aboard for `town` from `pos`: (the place, whether it is a dock), or None."""
        run = self.run_
        ca = fs.CastawayInfo(serial=serial, name="Nona", town=town, x=pos[0], y=pos[1], aboard=True)
        with mock.patch.object(run, "_route_to", return_value=True):
            if not run._start_castaway_delivery(ca, town, pos, []):
                return None
        self.assertEqual(run.phase, "castaway")
        return run.castaway_dest, run.castaway_dock is not None

    def test_a_castaway_goes_straight_to_where_others_went_home(self):
        """User 2027-01-01: Anchor's Rest was tried at the north dock first every time, then sailed round to the south."""
        self.assertEqual(self.bound("Anchor's Rest", (3900, 420)), ((3790, 577), False))
        # of Terran's two the nearer
        self.assertEqual(self.bound("Terran", (700, 1300)), ((660, 1426), False))
        self.assertEqual(self.bound("Terran", (700, 1650)), ((659, 1549), False))

    def test_a_guess_that_was_wrong_is_not_sailed_to_again(self):
        run, pos = self.run_, (2000, 2700)
        first, second = fs.CASTAWAY_LANDINGS["Cambria"]
        self.assertEqual(self.bound("Cambria", pos), (second, False))
        run._castaway_stops[0x5AC5D] = 1                    # he is still aboard after it
        self.assertEqual(self.bound("Cambria", pos), (first, False))
        self.assertEqual(self.bound("Cambria", pos, serial=0x5AC5E), (first, False))      # nor with the next one
        run._castaway_stops[0x5AC5D] = 2
        self.assertTrue(self.bound("Cambria", pos)[1])      # none left: his dock
        run._castaway_stops[0x5AC5D] = 3
        self.assertIsNone(self.bound("Cambria", pos))
        self.assertIn(0x5AC5D, run.skipped_castaways)

    def test_where_a_castaway_went_home_is_kept_for_the_next_voyage(self):
        run, con = self.run_, memory.connect(":memory:")
        x, y = OPEN
        run.castaway_towns[0x5AC5D] = "Cambria"
        run._boarded_castaways.add(0x5AC5D)
        run._helm_pos = (x - 3, y)
        with mock.patch.object(run, "_me_and_boat", return_value=(1, (x, y), 2, {})):
            run.observe_events([{"ev": "speech_heard", "serial": "0x0005AC5D", "name": "Gordy", "text": "Thank the gods, I've arrived home!"}])
        self.assertEqual(self.bound("Cambria", (x + 50, y), serial=0x5AC5E), ((x + 5, y), False))
        run._places.store(con)
        run._places.store(con)                              # (at every keeping of the voyage's log: once each)
        later = castaways.Places(con).of("Cambria")
        self.assertIn(((x + 5, y), True), later)
        self.assertEqual(con.execute("SELECT COUNT(*) FROM castaway_landings").fetchone(), (1,))
        self.assertEqual(castaways.Places().of("Southreach Inn"), [])

    def test_one_that_works_mostly_is_kept(self):
        p = castaways.Places()
        at = fs.CASTAWAY_LANDINGS["Prevalia"][0]
        p.note(1.0, "Prevalia", (at[0] + 4, at[1]), True)
        p.note(2.0, "Prevalia", at, False)
        self.assertEqual(p.of("Prevalia"), [(at, True)])
        p.note(3.0, "Prevalia", at, False)
        p.note(4.0, "Prevalia", at, False)
        self.assertEqual(p.of("Prevalia"), [])

    def test_a_castaway_gone_home_is_not_delivered_again(self):
        """He stands on the deck a moment longer (live 2027-01-01 16:20:23)."""
        self.run_.observe_events([{"ev": "speech_heard", "serial": "0x0005AC5D", "name": "Benton", "text": "Thank the gods, I've arrived home!"}])
        self.assertIn(0x5AC5D, self.run_.skipped_castaways)

    def test_a_barrel_far_from_the_spot_is_none_of_its_props(self):
        world = {"items": {"0x50DEEBD1": {"graphic": 0x0E77, "x": 4333, "y": 419, "z": 3}}}         # live 20270101 16:07
        self.assertIsNone(fs.find_spot_target(world, (4345, 420), spot_pos=(4316, 423)))
        self.assertIsNotNone(fs.find_spot_target(world, (4345, 420), spot_pos=(4331, 421)))

    def test_a_spot_that_was_out_of_reach_is_gone_back_to_nearer(self):
        """Seed 404: a tile short of its berth the ship lay 13.6 tiles from the spot, went back to the same berth, had
        arrived, and after three times in a second left half the spot unfished."""
        r, pos = self.run_, (OPEN[0] - 13, OPEN[1] - 4)
        x, y = r._spot_standoff_goal(pos, OPEN, [])
        self.assertGreater(ocean_nav.ocean_dist((x, y), OPEN), loop_ocean.SPOT_FAR - 1.5)
        r._empty = OPEN, 1
        x, y = r._spot_standoff_goal(pos, OPEN, [])
        self.assertLess(ocean_nav.ocean_dist((x, y), OPEN), loop_ocean.SPOT_FAR - 1.5)

    def test_two_spots_as_far_off_as_each_other_are_two(self):
        r = self.run_
        spots = [(OPEN[0] + 80, OPEN[1] - 25), (OPEN[0] + 80, OPEN[1] + 25)]
        r._pick_spot(self.page(OPEN, *spots), OPEN)
        self.assertEqual(sorted(r._tour), spots)

    def test_the_spot_the_arrow_points_at_is_not_clicked_again(self):
        """A spot the click was for and the caller has a reason to leave was clicked every few seconds till it was passed."""
        r = self.run_
        page = self.page(OPEN, (OPEN[0] + 80, OPEN[1]))
        self.assertIsNotNone(r._pick_spot(page, OPEN))
        r._last_st["world"]["tracking"] = {"arrow": {"x": OPEN[0] + 80, "y": OPEN[1], "text": "[Spyglass] A Fishing Spot"}}
        self.assertIsNone(r._pick_spot(page, OPEN))
        self.assertEqual(r._tour, [(OPEN[0] + 80, OPEN[1])])

    def test_nothing_on_the_far_side_is_sailed_for(self):
        r = self.run_
        here, near, far = (2000, 4080), (2000, 4020), (2000, 4160)
        r._pick_spot(self.page(here, near, far), here)
        self.assertEqual(r._tour, [near])
        r._pick_spot(self.page(here, far), here, toward=(2000, 5000))
        self.assertEqual(r._tour, [])
        r._last_st["world"]["tracking"] = {"arrow": {"x": far[0], "y": far[1], "text": "[Spyglass] A Fishing Spot"}}
        self.assertIsNone(r._arrow())
        # every leg that could be one, and the best of them, from both borders
        for pos in (here, (2000, 70)):
            asked = []
            with mock.patch.object(r, "_plan_route", lambda _p, xy, _h: asked.append(xy)):
                r._patrol_to(pos, [])
            self.assertGreater(len(asked), 20)
            self.assertFalse([xy for xy in asked if ocean_nav.far_side(xy[1])])

    def test_the_far_side_is_dear_while_there_is_fishing_to_do_on_the_way(self):
        """Simulated voyage 3017: a castaway for Cambria from 552,151, 341 s through the far side without a throw."""
        r, here, town = self.run_, (552, 151), (1837, 3164)
        r._last_st["world"]["tracking"] = {}
        far = lambda: any(ocean_nav.far_side(y) for _, y in r.route)      # noqa: E731
        self.assertTrue(r._plan_route(here, town, []))
        self.assertFalse(far())
        self.assertLess(r._detour_s(here, (560, 400), town), 15)            # (the way is ours: a spot south of us is on it)
        r._docking_for_good = True
        self.assertTrue(r._plan_route(here, town, []))
        self.assertTrue(far())
        # Outpost off Winter Harbor is over the seam all the same: 1,480 tiles, not 2,840
        r._docking_for_good = False
        self.assertTrue(r._plan_route((4193, 45), (3092, 573), []))
        self.assertTrue(far())

    def test_a_spot_over_a_headland_is_not_on_the_way(self):
        """Seed 402: 24 s out of the way in a straight line, 230 s by water; the ship took 131 s to get there."""
        r, pos, dest = self.run_, (3927, 505), (3762, 446)
        page = self.page(pos, (3763, 599))
        self.assertIsNone(r._pick_spot(page, pos, toward=dest))
        here = OPEN[0], OPEN[1]
        self.assertIsNotNone(r._pick_spot(self.page(here, (OPEN[0] + 60, OPEN[1] + 10)), here, toward=(OPEN[0] + 200, OPEN[1])))

    def test_what_has_left_in_a_crate_sends_nobody_to_a_dock(self):
        r, now = self.run_, self.run_.clock()
        r._bank, r._bank_t = {"aboard": 200_000, "at": 70_000, "dock_s": 5}, now
        me = int(r._last_st["world"]["self"]["serial"], 16)
        self.assertTrue(r._needs_bank(r._last_st["world"], me, now)[0])
        r._crate_left(me)
        self.assertFalse(r._needs_bank(r._last_st["world"], me, now)[0])

    def test_a_berth_is_on_the_spots_own_side_of_the_seam(self):
        """Nothing is seen across it: the ship lay at 4697 with the spot at 33 and had nothing to throw at."""
        x, _ = self.run_._lie_at((4600, 1400), (36, 1400), ())
        self.assertLess(x, 60)

    def test_a_nearer_spot_without_a_way_leaves_us_bound_for_ours(self):
        r = self.run_
        r.target_spot, r.phase = (OPEN[0], OPEN[1] + 100), "to_spot"
        berth = r._spot_standoff_goal(OPEN, r.target_spot, [])
        self.assertTrue(r._plan_route(OPEN, berth, []))
        other = (OPEN[0] + 60, OPEN[1])
        r._spot_standoff_goal(OPEN, other, [])
        r._unreachable_spot(other)
        self.assertEqual(r._spot_goal, berth)

    def test_a_stall_keeps_the_legs_of_an_escape_from_a_player_ship(self):
        """Each of them keeps off the pursuer; a route planned to their end goes by costs, and may pass it."""
        r = self.run_
        for escape_route, kept in ((True, True), (False, False)):
            with self.subTest(escape_route=escape_route):
                legs = [(OPEN[0], OPEN[1] + 90), (OPEN[0] + 90, OPEN[1] + 90)]
                r.route, r.route_idx, r.route_goal, r._escape_route = list(legs), 0, legs[-1], escape_route
                r.helm.step = lambda *_, **__: HelmAction(stalled=True)
                r._sail_along_route(OPEN, {"facing": 0}, [], 0.0)
                self.assertEqual(r.route == legs, kept)

    def test_a_flights_route_keeps_out_of_her_guns_where_its_way_does(self):
        """The router's own shortest way to the end of it goes round the point she comes round."""
        r, pos = self.run_, (1938, 118)
        plan = r._flee_plan(pos, [Chaser(1938, 184, 4.8)], [], 0.0)
        self.assertEqual((plan.kind, plan.fire_s), ("open", 0.0))
        self.assertTrue(r._plan_route(pos, plan.points[-1], []))
        self.assertGreater(r._waters.under_fire(pos, r.route, r._tile_s)[0], 0)
        self.assertTrue(r._plan_way(pos, plan, []))
        self.assertEqual(r._waters.under_fire(pos, r.route, r._tile_s)[0], 0)
        self.assertLess(ocean_nav.ocean_cheb(r.route[-1], plan.points[-1]), 8)

    def test_an_npc_ship_by_the_dock_turns_no_run_from_a_player_ship_back(self):
        r, dock = self.run_, {"id": "x", "name": "Quay", "x": OPEN[0], "y": OPEN[1] - 30}
        r._flight = Escape("dock", [(OPEN[0], OPEN[1] - 20)], -5.0, 4.0, dock=dock)
        r.phase, r.target_dock = "to_dock", dock
        r.route, r.route_idx = [(OPEN[0], OPEN[1] - 20)], 0
        r.foes = [Foe(OPEN[0] + 8, OPEN[1] - 12), Foe(OPEN[0] - 8, OPEN[1] - 12)]
        self.assertTrue(r._squeezed(OPEN, r.foes))
        self.assertFalse(r._avoid_npcs(OPEN, {"facing": 0}, [], 1000.0))
        self.assertEqual((r.phase, r._dodging, len(r.route)), ("to_dock", False, 1))

    def test_an_escape_ends_out_of_every_leash(self):
        r = self.run_
        r.foes = [Foe(OPEN[0] + 20, OPEN[1]), Foe(OPEN[0] - 15, OPEN[1] + 22)]
        self.assertTrue(r._plan_dodge(OPEN, [], 0.0))
        self.assertTrue(all(ocean_nav.ocean_cheb(r.route[-1], (f.x, f.y)) > loop_ocean.LEASH_R for f in r.foes))

    def test_narrows_with_a_ship_in_them_are_not_entered(self):
        """Seed 33: between an NPC ship and a pier at 4512,2575 our ship was caught for good."""
        r = self.run_
        r.route, r.route_idx = [(4518, 2570), (4506, 2582), (4498, 2582)], 0
        self.assertTrue(r._squeezed((4518, 2557), [Foe(4525, 2582)]))
        r.route = [(OPEN[0], OPEN[1] + 30)]
        self.assertFalse(r._squeezed(OPEN, [Foe(OPEN[0] + 10, OPEN[1] + 20)]))

    def test_the_next_patrol_leg_goes_where_no_search_has_been(self):
        r = self.run_
        now = r.wall()
        r.belief.coverage.swept[:] = now
        r.belief.coverage.sweep((OPEN[0] + 300, OPEN[1]), 190, -1e9)
        to = r._patrol_to(OPEN, [])
        self.assertGreater(to[0], OPEN[0] + 60)

    def test_pending_salvage_waits_for_a_live_castaway_aboard_and_ignores_hold_emotes(self):
        r, now = self.run_, self.run_.clock()
        r.observe_events([
            {"ev": "speech_heard", "text": "1 Crew Contracts added to pending salvage."},
            {"ev": "speech_heard", "text": "*1 Crew Contracts added to pending salvage*"},
            {"ev": "speech_heard", "text": "1 Crew Contracts added to pending salvage"},
            {"ev": "speech_heard", "text": "4 Ship Upgrades added to pending salvage."},
            {"ev": "speech_heard", "text": "*4 Ship Upgrades added to pending salvage*"},
        ])
        self.assertEqual((r._pending_contracts, r._pending_upgrades), (2, 4))
        r._hunters[1] = now
        me = int(r._last_st["world"]["self"]["serial"], 16)
        ca = fs.CastawayInfo(serial=0x5AC5D, name="Nona", town="Prevalia", x=OPEN[0], y=OPEN[1], aboard=True)
        with mock.patch.object(r, "_castaways", return_value=[ca]):
            need, must, _ = r._needs_bank(r._last_st["world"], me, now)
            self.assertEqual((need, must, r._tng_planned), (False, False, False))
        with mock.patch.object(r, "_castaways", return_value=[]):
            need, must, why = r._needs_bank(r._last_st["world"], me, now)
            self.assertEqual((need, must, r._tng_planned), (True, True, True))
            self.assertIn("Touch-and-Go", why)
        r.observe_events([{"ev": "speech_heard", "text": "You dock the ship at the dockmaster."}])
        self.assertEqual((r._pending_contracts, r._pending_upgrades), (0, 0))

    def test_post_flight_repairs_guns_above_boarding_floor_and_holds_spots_until_mended(self):
        """Live 2027-01-01 21:15:47: with Hull 57% and Guns 30% on combat cooldown, she sailed to a spot and later mended
        Hull/Sails four times before Guns."""
        v = Voyage(spots=[(35, 0)])
        v.w.sc["spots"]["spawn_p"] = 0.0
        v.w.sc["ship"]["crew_repair"]["every_s"] = [9999, 9999]
        top = v.w.sc["ship"]["max"]
        v.w.g.update(hull=0.57 * top["hull"], sails=0.72 * top["sails"], guns=0.30 * top["guns"])
        v.w._enter_fray()
        v.w.last_combat = v.w.t - 45.0                          # 15 s of fray left, repair on combat cooldown
        v.w.repair_ready_t = v.w.t + 90.0

        repaired_order: list[str] = []
        fray_cleared: list[float] = []
        orig_done = v.w._repair_done
        v.w._repair_done = lambda part: (repaired_order.append(part), orig_done(part))
        orig_sys = v.w._sys
        v.w._sys = lambda text: (fray_cleared.append(v.w.t) if "clear of the fray" in text.lower() else None, orig_sys(text))

        throws_while_crippled: list[int] = []

        def until(r):
            guns_pct = 100.0 * v.w.g["guns"] / top["guns"]
            hull_pct = 100.0 * v.w.g["hull"] / top["hull"]
            if guns_pct < 45.0 or hull_pct < 60.0:
                throws_while_crippled.append(v.w.m["throws"])
            return v.w.m["throws"] >= 1

        v.sail(260, until)
        self.assertEqual(len(fray_cleared), 1)
        self.assertEqual(throws_while_crippled and max(throws_while_crippled), 0)
        self.assertGreaterEqual(len(repaired_order), 4)
        self.assertEqual(repaired_order[0], "guns")             # Guns 30% -> 52% before routine Hull 57%!
        self.assertGreaterEqual(100.0 * v.w.g["hull"] / top["hull"], 85.0)
        self.assertGreaterEqual(100.0 * v.w.g["guns"] / top["guns"], 74.0)


@unittest.skipUnless(OM is not None, "map0.uoo not installed")
class HullMap(unittest.TestCase):
    def test_the_gap_under_the_pier_is_shore_and_every_dock_stays_in_reach(self):
        """Seed 45: the 4-tile router sent the ship under the pier at Anchor's Rest, 3862,534."""
        import dockmasters
        import hull
        om = OM.for_hull(0xC, [hull.hull_tiles(0xC + f) for f in range(4)], cache_dir=None)
        self.assertTrue(OM.is_sailable(3862, 534))
        self.assertFalse(om.is_sailable(3862, 534))
        sea = (4150, 1406)
        for d in dockmasters.load_dockmasters(None):
            was = OM.approach_point((d["x"], d["y"]), min_clearance=1, max_radius=11)
            if was is None or not OM.reachable(sea, was):
                continue
            ap = om.approach_point((d["x"], d["y"]), min_clearance=1, max_radius=11)
            self.assertTrue(ap is not None and om.reachable(sea, ap), d["name"])


if __name__ == "__main__":
    unittest.main()
