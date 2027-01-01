"""The new ocean fishing runner (harness/loop_ocean.py) at sea in the simulated ocean: spots beside hostile ships, ships
that come for us, narrows, patrols.

    python harness/test_loop_ocean.py
"""
import copy
import os
import random
import sys
import unittest

import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import escape  # noqa: E402
import loop_fishing as lf  # noqa: E402
import loop_ocean  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402
from boat_ctl import HelmAction  # noqa: E402
from humanize import Human  # noqa: E402
from ocean_fields import Chaser, Escape  # noqa: E402
from ocean_pilot import Foe  # noqa: E402
from sim import clock as simclock  # noqa: E402
from sim import ocean, ocean_run  # noqa: E402
from sim.link import SimLink  # noqa: E402

OPEN = (2800, 2000)               # open sea, 300 tiles of it on every side
OM = ocean_nav.OceanMap.load() if os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")) else None


class Voyage:
    """The runner on a sea with just these `ships` (dx, dy, faction, size) and `spots` (dx, dy) round OPEN."""

    def __init__(self, ships=(), spots=(), start=(0, 60), seed=3):
        sc = copy.deepcopy(ocean.load())
        sc["player_ships"]["per_hour"] = 0
        sc["npc_ships"]["count"] = max(1, len(ships))
        sc["spots"]["count"] = max(1, len(spots))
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

    def sail(self, seconds, until=None):
        """The runner for `seconds`; returns it."""
        c = self.clock
        patched, state = simclock.install(c), random.getstate()
        random.seed(3)
        out, sys.stdout = sys.stdout, open(os.devnull, "w")
        try:
            run = loop_ocean.OceanLoop(escape.LinkIO(self.link), OM, lf.FishingConfig(max_min=0), clock=c.monotonic,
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

    def test_termites_at_a_spot_make_no_enemy_of_the_fisherman_beside_it(self):
        """The Hull is read off a hotbar that comes every 3 s: the last of the loss shows with the termite dead."""
        v, died = Voyage(ships=[(9, 0, "fishing", "small")], spots=[(0, 0)]), []

        def until(r):
            if not died and r.fisher.throws >= 1 and not v.w.mobs:
                v.w.add_mob("giant termite")
            if not died and v.w.m["hull_lost"]:
                died.append(v.clock.monotonic())
                v.w.hurt_ship("hull", 150, "termite")
                for m in list(v.w.mobs.values()):
                    v.w.hurt_mob(m, 1e6)
            return bool(r._turned_hostile) or bool(died) and v.clock.monotonic() - died[0] > 5
        run = v.sail(200, until=until)
        self.assertTrue(died)
        self.assertEqual(run._turned_hostile, set())

    def test_the_nets_fly_on_through_a_fight(self):
        """One monster up, Logan and the ship well: a throw costs him no shot. With a second up the nets wait."""
        for kinds, more in ((("husk crab",), True), (("husk crab", "lost soul"), False)):
            with self.subTest(up=kinds):
                v, at = Voyage(spots=[(0, 0)]), []
                v.w.sc["spots"]["spawn_p"] = 0.0

                def until(r):
                    if not at and r.fisher.throws >= 2:
                        for k in kinds:
                            m = v.w.add_mob(k)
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
                v.w.add_mob("husk crab").hits = 50_000
                at.append((v.clock.monotonic(), v.w.m["throws"]))
            return bool(at) and v.clock.monotonic() - at[0][0] > 20
        v.sail(200, until=until)
        self.assertLessEqual(v.w.m["throws"] - at[0][1], 1)
        self.assertEqual(len(v.w.castaways), 1)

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
        """No number of nets: 200 tiles from a dock nine are not worth it, with a hunter about lately they are."""
        v = Voyage(start=(4150 - OPEN[0], 1640 - OPEN[1]))
        v.w._item(ocean.NET, 9, v.w.hold, name="special fishing net : 9")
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

    def test_a_ship_alongside_does_not_slow_us(self):
        """A way threaded round her hull where it lay was wrong a tile on, as she came along: 2 tiles a second."""
        v, _, _ = self.hunted(OPEN, (45, 45), "galleon", 36)
        self.assertGreater(v.w.m["tiles"], 140)

    def test_a_dock_without_its_dockmaster_is_left_for_the_next_one(self):
        v, end, _ = self.hunted((4150, 1610), (0, 40), "small", 300, no_dock="DTF")
        self.assertEqual(end, "docked")
        self.assertGreater(v.w.g["hull"] / v.w.sc["ship"]["max"]["hull"], 0.3)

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

    def test_an_npc_ship_is_drawn_off_the_only_spot_when_asked_to(self):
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

    def test_her_hull_alongside_is_no_wall_to_a_flights_route(self):
        """She comes along: each plan led round her to the other side. Another ship's hull still is one."""
        r = self.run_
        r._after_us = [Chaser(OPEN[0] + 8, OPEN[1], 5.9)]
        hulls = [ocean_nav.Hazard(OPEN[0] + dx, OPEN[1], radius=11.0, weight=250.0, hard=True, kind="ship_hull") for dx in (8, -30)]
        npc = ocean_nav.Hazard(OPEN[0] - 30, OPEN[1], radius=loop_ocean.RING_R, weight=10.0, hard=False, kind="npc_ship")
        kept = r._raced([*hulls, npc])
        self.assertEqual(kept[0], hulls[1])
        self.assertEqual([(hz.kind, hz.radius) for hz in kept[1:]], [("npc_ship", loop_ocean.NPC_NEAR_R)])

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
