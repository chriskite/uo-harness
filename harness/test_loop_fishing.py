"""End-to-end offline tests for harness/loop_fishing.py (Phase F4)."""
import os
import sys
import tempfile
import unittest

import numpy as np

os.environ["UO_QUIET"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boat_dock as bd  # noqa: E402
import ctl  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
import loop_fishing as lf  # noqa: E402
from memory import Memory  # noqa: E402
import ocean_nav  # noqa: E402

ME = 0x00104A60
PACK = 0x445E9F92
SHIP = 0x753A1A16
HOLD = 0x753A1A19
DM_SER = 0x0078D1EF


class ScriptedIO:
    def __init__(self, state: dict):
        self.state = state
        self.sent: list[bytes] = []
        self.next_events: list[dict] = []
        self.on_send = None

    def send(self, pkt: bytes):
        self.sent.append(pkt)
        if self.on_send is not None:
            self.on_send(pkt)

    def poll(self):
        evs, self.next_events = self.next_events, []
        return self.state, evs


def _synthetic_ocean() -> ocean_nav.OceanMap:
    # 120x120 cells = 480x480 tiles of open ocean (small coast at top-left)
    grid = np.ones((120, 120), dtype=np.bool_)
    grid[:4, :] = False
    grid[-4:, :] = False
    return ocean_nav.OceanMap.from_sailable(grid)


def _ship_state(x=240, y=240, facing=2, *, special_nets=0, spyglasses=2, leather_nets=2, hold_items=10) -> dict:
    pk = f"0x{PACK:08X}"
    hk = f"0x{HOLD:08X}"
    items = {
        pk: {"graphic": 0x0E75, "container": f"0x{ME:08X}", "layer": 0x15},
        "0x40000001": {"graphic": fc.TRIDENT_GRAPHIC, "container": f"0x{ME:08X}", "layer": 0x02},
        hk: {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": x + 2, "y": y, "z": -5, "name": f"[{hold_items}/125 items]"},
        "0x40000010": {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": pk},
        "0x40000011": {"graphic": fc.BANDAGE_GRAPHIC, "container": pk, "amount": 50},
        "0x40000012": {"graphic": healing.HEAL_POTION_GRAPHIC, "container": pk, "amount": 15},
        "0x40000013": {"graphic": healing.CURE_POTION_GRAPHIC, "container": pk, "amount": 10},
        "0x40000014": {"graphic": fs.SCISSORS_GRAPHIC, "container": pk},
    }
    for i in range(spyglasses):
        items[f"0x4000010{i}"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": pk, "name": "agapite spyglass"}
    for i in range(leather_nets):
        items[f"0x4000020{i}"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "name": "exceptional leather fishing net"}
    if special_nets > 0:
        items["0x40000300"] = {"graphic": fs.NET_GRAPHIC, "container": hk, "hue": 1152, "amount": special_nets, "name": "special fishing net"}

    return {
        "movement": {"pos": [x, y, -2, facing]},
        "world": {
            "self": {
                "serial": f"0x{ME:08X}", "name": "Logan Wolf", "x": x, "y": y, "z": -2, "map": 0,
                "hits": 100, "hits_max": 100, "stam": 100, "stam_max": 100, "mana": 100, "mana_max": 100,
                "poisoned": False, "dead": False, "warmode": False,
                "skills": {str(fc.CHIVALRY_SKILL_ID): {"value": 1200}},
            },
            "mobiles": {},
            "items": items,
            "labels": {},
            "gumps": [
                {"serial": "0x1", "gump_id": f"0x{fc.GUMP_SHIP_STATUS:08X}", "open": True, "layout": "",
                 "lines": ["Prom Night", "Hull", "3290/3290", "100%", "Sails", "2809/2809", "100%", "Guns", "2869/2869", "100%"]},
                {"serial": "0x2", "gump_id": f"0x{fc.GUMP_SHIP_ABILITIES:08X}", "open": True, "layout": "", "lines": ["Ready"]},
            ],
            "buffs": {f"0x{ME:08X}": {}},
            "tracking": {"hunting": False, "arrow": None, "hits": []},
            "boats": {
                f"0x{SHIP:08X}": {
                    "facing": facing, "moving": facing, "speed": 16, "x": x, "y": y, "z": -5,
                    "passengers": [f"0x{ME:08X}", hk],
                }
            },
        },
    }


class TestLoopFishing(unittest.TestCase):
    def test_ctl_registers_fishing_task(self):
        self.assertIn("fishing", ctl.TASKS)
        self.assertTrue(os.path.basename(ctl.TASKS["fishing"]) == "loop_fishing.py")

    def test_spot_lock_sail_fight_fish_and_player_evasion(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        intents = []
        now = [100.0]
        cfg = lf.FishingConfig(evade_clear_s=5.0)
        runner = lf.FishingLoop(
            io, om, cfg,
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
            intent_fn=lambda text, **kw: intents.append((text, kw)),
        )

        # 1. Exact Spyglass tracking arrow locks Fishing Spot at (300, 240) -> plans route & transitions to to_spot
        st["world"]["tracking"]["arrow"] = {"x": 300, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        p1 = runner.step_once(st, [], now[0])
        self.assertEqual(p1, "to_spot")
        self.assertTrue(len(runner.route) >= 1)

        # 2. Sail step publishes route in intent & issues [Forward
        now[0] += 0.5
        p2 = runner.step_once(st, [], now[0])
        self.assertEqual(p2, "to_spot")
        self.assertTrue(any("route" in kw for _, kw in intents))

        # 3. Arrive beside spot with clickable Fishing Spot item -> transitions to fish & throws net
        st["world"]["boats"][f"0x{SHIP:08X}"]["x"] = 294
        st["world"]["self"]["x"] = 294
        st["world"]["items"]["0x74D5E7E6"] = {"graphic": 0x683E, "x": 300, "y": 240, "z": -5}
        now[0] += 0.5
        self.assertEqual(runner.step_once(st, [], now[0]), "fish")
        now[0] += 0.5
        self.assertEqual(runner.step_once(st, [], now[0]), "fish")
        self.assertEqual(runner.fisher.throws, 1)

        # 4. Sea serpent spawns -> switches to fight, attacks, then death -> returns to fish!
        st["world"]["mobiles"]["0x0085ABBD"] = {"name": "sea serpent", "x": 298, "y": 240, "graphic": 150, "notoriety": 3, "flags": 0x40}
        now[0] += 0.5
        self.assertEqual(runner.step_once(st, [], now[0]), "fight")
        self.assertEqual(runner.last_attack_serial, 0x0085ABBD)
        del st["world"]["mobiles"]["0x0085ABBD"]
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [{"ev": "mobile_death", "serial": 0x85ABBD, "name": "a sea serpent corpse"}], now[0]), "fish")
        self.assertEqual(runner.stats.serpents_killed, 1)

        # 5. Orange player ship appears on Spyglass -> immediately switches to evade!
        st["world"]["gumps"].append({
            "serial": "0x08005555",
            "gump_id": f"0x{fs.GUMP_SPYGLASS:08X}",
            "open": True,
            "lines": ["a galleon", "80 Tiles East", "Player", "82", "Other", "164", "Continuous Search"],
            "layout": "{ tilepichue 145 45 5363 1256 }{ croppedtext 180 45 150 20 1256 0 }{ text 180 63 2036 1 }{ button 221 508 2154 2151 1 0 12 }",
        })
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(runner.stats.player_evasions, 1)

        # 6. Clear player ship from Spyglass -> waits evade_clear_s (5s) then resumes sail (NOT bouncing back into the player's spot!)
        st["world"]["gumps"].pop()
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        now[0] += 6.0
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")

    def test_eight_nets_triggers_shipping_crate_and_continue_then_low_supplies_docks_and_records_episode(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2, special_nets=8)
        io = ScriptedIO(st)
        now = [500.0]

        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                # Seed one friendly dockmaster right on our synthetic ocean at (260, 240)
                mem.upsert_dockmaster(name="Test Dock", kind="allied", x=260, y=240, dm_id="allied_test")
                cfg = lf.FishingConfig(max_nets=8, dry_run=True)
                runner = lf.FishingLoop(
                    io, om, cfg, mem=mem,
                    clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
                )
                # At (240, 240) — 20t from dockmaster, out of 18t dclick sight — stays in to_dock
                self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
                # Move within 8t with Dockmaster mobile in view -> enters dock (crate-and-continue!)
                st["world"]["boats"][f"0x{SHIP:08X}"]["x"] = 252
                st["world"]["self"]["x"] = 252
                st["world"]["mobiles"]["0x0078D1EF"] = {"x": 260, "y": 240, "z": 0, "notoriety": 7, "name": "Test Dockmaster"}
                st["world"]["labels"]["0x0078D1EF"] = "Test the dockmaster"
                now[0] += 1.0
                p = runner.step_once(st, [], now[0])
                self.assertEqual(p, "dock")
                self.assertFalse(runner.want_dock_after_crate)

                # Unload tick sends Shipping Crate and returns to sail (NOT done!)
                now[0] += 1.0
                del st["world"]["items"]["0x40000300"]  # hold emptied by shipping crate
                p_after = runner.step_once(st, [], now[0])
                self.assertEqual(p_after, "sail")
                self.assertEqual(runner.stats.crates_sent, 1)

                # Now remove all spyglasses -> low supplies forces Dock Ship & returns "done"
                del st["world"]["items"]["0x40000100"]
                del st["world"]["items"]["0x40000101"]
                now[0] += 1.0
                self.assertEqual(runner.step_once(st, [], now[0]), "dock")
                self.assertTrue(runner.want_dock_after_crate)
                now[0] += 1.0
                self.assertEqual(runner.step_once(st, [], now[0]), "done")
                self.assertEqual(runner.end_reason, "restock")
                jevs = mem.job_events("fishing")
                self.assertTrue(any(e["kind"] == "shipping_crate" for e in jevs))
            finally:
                mem.close()

    def test_staff_sighting_stops_ship_and_posts_gm_juncture(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2)
        # Invulnerable player (flags 0x20, notoriety 7) -> speech_guard staff_marks!
        st["world"]["mobiles"]["0x00000777"] = {
            "name": "Seer Owyn", "x": 245, "y": 240, "graphic": 400, "notoriety": 7, "flags": 0x20,
        }
        io = ScriptedIO(st)
        now = [600.0]
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner = lf.FishingLoop(
                    io, om, lf.FishingConfig(), mem=mem,
                    clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
                )
                res = runner.step_once(st, [], now[0])
                self.assertEqual(res, "stopped")
                self.assertEqual(runner.end_reason, "staff_hold")
                open_j = mem.con.execute("SELECT kind, severity FROM junctures WHERE acked_t IS NULL").fetchall()
                self.assertEqual(open_j, [("gm_suspected", "urgent")])
            finally:
                mem.close()

    def test_spyglass_track_click_waits_for_humanized_reaction_delay(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2)
        st["world"]["gumps"].append({
            "serial": "0x08007777",
            "gump_id": f"0x{fs.GUMP_SPYGLASS:08X}",
            "open": True,
            "lines": ["A Fishing Spot", "60 Tiles East", "Player", "82", "Other", "164", "Continuous Search"],
            "layout": (
                "{ tilepichue 145 45 28837 2603 }{ croppedtext 180 45 150 20 2603 0 }"
                "{ text 180 63 2036 1 }{ button 355 48 4005 4007 1 0 100 }"
                "{ button 221 508 2154 2151 1 0 12 }"
            ),
        })
        io = ScriptedIO(st)
        now = [100.0]
        from humanize import Human
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
            human=Human("normal", seed=42),
        )
        # First tick when Fishing Spot appears on Spyglass MUST NOT click immediately!
        runner.step_once(st, [], now[0])
        self.assertFalse(any(p[0] == 0xB1 for p in io.sent))
        # Still must not click after only 0.4s (< 0.65s floor)
        now[0] += 0.4
        runner.step_once(st, [], now[0])
        self.assertFalse(any(p[0] == 0xB1 for p in io.sent))
        # After humanized delay (<= 4.8s), click fires with button 100!
        now[0] += 4.6
        runner.step_once(st, [], now[0])
        replies = [p for p in io.sent if p[0] == 0xB1]
        self.assertEqual(len(replies), 1)
        self.assertEqual(int.from_bytes(replies[0][11:15], "big"), 100)

    def test_fishing_spot_lock_routes_to_standoff_and_avoids_spot_for_corpse(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [100.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(dry_run=True),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        # 1. Deck bounds rotate cleanly with ship facing (N/S: +/-1 x +/-4; E/W: +/-4 x +/-1)
        self.assertEqual(runner._deck_bounds({"x": 100, "y": 200, "facing": 0}), (99, 101, 196, 204))
        self.assertEqual(runner._deck_bounds({"x": 100, "y": 200, "facing": 2}), (96, 104, 199, 201))

        # 2. Locking Fishing Spot at (300, 240) picks a standoff route_goal 6.5-10.5t clear of spot center!
        st["world"]["tracking"]["arrow"] = {"x": 300, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        self.assertEqual(runner.step_once(st, [], now[0]), "to_spot")
        self.assertIsNotNone(runner.route_goal)
        d_goal = ocean_nav.ocean_dist(runner.route_goal, (300, 240))
        self.assertGreaterEqual(d_goal, 6.5)
        self.assertLessEqual(d_goal, 10.5)

        # 3. In-view Fishing Spot props become hard hazards, and corpse behind spot routes around instead of nudging into it!
        st["world"]["boats"][f"0x{SHIP:08X}"]["x"] = 294
        st["world"]["self"]["x"] = 294
        st["movement"]["pos"][0] = 294
        st["world"]["items"]["0x74D5E7E6"] = {"graphic": 0x683E, "x": 298, "y": 240, "z": -5}
        st["world"]["items"]["0x74D5E7E7"] = {"graphic": 0x2006, "x": 301, "y": 240, "z": -5}
        _, hazards, _ = runner._collect_hazards_and_threats(st["world"], (294, 240), SHIP, now[0])
        self.assertTrue(any(h.kind == "fishing_spot" and h.hard for h in hazards))

        runner.phase = "loot_corpse"
        runner.target_corpse = (0x74D5E7E7, (301, 240))
        runner.route = []
        now[0] += 1.0
        runner.step_once(st, [], now[0])
        # Direct line crosses the Fishing Spot at (298, 240) -> plans detour route around the spot instead of nudging into it!
        plan = runner._plan_corpse_boat_center((294, 240), 2, (301, 240), st["world"], hazards)
        self.assertIsNotNone(plan)
        self.assertFalse(plan[1])
        self.assertTrue(len(runner.route) >= 1)

    def test_remembered_player_ship_ttl_prevents_bouncing_back_to_same_spot(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [100.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(evade_clear_s=5.0),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        # 1. Tracking arrow points to Fishing Spot at (310, 240)
        st["world"]["tracking"]["arrow"] = {"x": 310, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        self.assertEqual(runner.step_once(st, [], now[0]), "to_spot")

        # 2. Player ship appears 70t East (~310, 240, right on that Fishing Spot) -> evades & remembers player for 120s
        st["world"]["gumps"].append({
            "serial": "0x08005555",
            "gump_id": f"0x{fs.GUMP_SPYGLASS:08X}",
            "open": True,
            "lines": ["a galleon", "70 Tiles East", "Player", "82", "Other", "164", "Continuous Search"],
            "layout": "{ tilepichue 145 45 5363 1256 }{ croppedtext 180 45 150 20 2603 0 }{ text 180 63 2036 1 }{ button 221 508 2154 2151 1 0 12 }",
        })
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(len(runner.player_memory), 1)
        self.assertIsNone(runner.target_spot)

        # 3. Player clears Spyglass and evade_clear_s (5s) passes -> returns to sail, MUST NOT bounce back to (310, 240)!
        st["world"]["gumps"].pop()
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        now[0] += 6.0
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        # Even a fresh spot arrow at (340, 240) (30t from remembered player, outside recent_spots 24t) is rejected within 120s TTL!
        st["world"]["tracking"]["arrow"] = {"x": 340, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertIsNone(runner.target_spot)

        # 4. After 120s TTL expires, player memory clears and (340, 240) becomes selectable again!
        now[0] += 125.0
        self.assertEqual(runner.step_once(st, [], now[0]), "to_spot")
        self.assertEqual(runner.target_spot, (340, 240))

    def test_castaway_single_click_skips_corpse_creek_boards_safe_and_piggybacks_crate(self):
        om = _synthetic_ocean()
        now = [200.0]

        # 1. Single-click reveals Corpse Creek -> MUST skip and NOT say 'I will take thee'!
        st_cc = _ship_state(240, 240, facing=2)
        st_cc["world"]["mobiles"]["0x00810001"] = {"name": "Kelsey the castaway", "x": 244, "y": 240, "z": -5, "notoriety": 7}

        class ClickIO:
            def __init__(self, st, click_reply: str, board_on_say: bool = False):
                self.st = st
                self.click_reply = click_reply
                self.board_on_say = board_on_say
                self.sent = []
                self.evs = []

            def poll(self):
                e = list(self.evs)
                self.evs.clear()
                return self.st, e

            def send(self, pkt: bytes):
                self.sent.append(pkt)
                if pkt[0] == 0x09:
                    ser = int.from_bytes(pkt[1:5], "big")
                    self.st["world"].setdefault("labels", {})[f"0x{ser:08X}"] = self.click_reply
                elif pkt[0] == 0x03 and b"I will take thee" in pkt and self.board_on_say:
                    self.st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append("0x00810002")

        io_cc = ClickIO(st_cc, "Kelsey the castaway (Corpse Creek)")
        runner_cc = lf.FishingLoop(
            io_cc, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        ca_cc = fs.find_castaway(st_cc["world"], (240, 240), own_ship_serial=SHIP)
        boarded, town, _ = runner_cc._try_board_castaway(ca_cc, st_cc, (240, 240), SHIP, st_cc["world"]["boats"][f"0x{SHIP:08X}"], [], now[0])
        self.assertFalse(boarded)
        self.assertEqual(town, "Corpse Creek")
        self.assertIn(0x00810001, runner_cc.skipped_castaways)
        self.assertFalse(any(p[0] == 0x03 and b"I will take thee" in p for p in io_cc.sent))

        # 2. Single-click reveals Prevalia -> boards on 'I will take thee', delivers to Prevalia dock, piggybacks Shipping Crate!
        st_ok = _ship_state(240, 240, facing=2, special_nets=2, hold_items=15)
        st_ok["world"]["mobiles"]["0x00810002"] = {"name": "Nora the castaway", "x": 244, "y": 240, "z": -5, "notoriety": 7}
        io_ok = ClickIO(st_ok, "Nora the castaway (Prevalia)", board_on_say=True)
        runner_ok = lf.FishingLoop(
            io_ok, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        ca_ok = fs.find_castaway(st_ok["world"], (240, 240), own_ship_serial=SHIP)
        boarded2, town2, st_after = runner_ok._try_board_castaway(ca_ok, st_ok, (240, 240), SHIP, st_ok["world"]["boats"][f"0x{SHIP:08X}"], [], now[0])
        self.assertTrue(boarded2)
        self.assertEqual(town2, "Prevalia")
        self.assertTrue(any(p[0] == 0x03 and b"I will take thee" in p for p in io_ok.sent))

        # 3. Already-aboard castaway in sail phase triggers delivery automatically, and arrival piggybacks Shipping Crate!
        runner_dry = lf.FishingLoop(
            ScriptedIO(st_after), om, lf.FishingConfig(dry_run=True),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner_dry.castaway_towns[0x00810002] = "Prevalia"
        # Fake a local Prevalia dockmaster inside our synthetic ocean map
        dm_prev = {"id": "pub_prevalia_south", "name": "Prevalia South", "kind": "public", "x": 260, "y": 240}
        orig_pick = lf.boat_dock.pick_town_dock
        try:
            lf.boat_dock.pick_town_dock = lambda t, p, o, **kw: (dm_prev, (258, 240)) if t == "Prevalia" else None
            self.assertEqual(runner_dry.step_once(st_after, [], now[0]), "castaway")
            self.assertEqual(runner_dry.castaway_escort_town, "Prevalia")
            # Arrive at Prevalia dockmaster -> rescues castaway & piggybacks Shipping Crate!
            st_after["world"]["boats"][f"0x{SHIP:08X}"]["x"] = 256
            st_after["world"]["self"]["x"] = 256
            st_after["movement"]["pos"][0] = 256
            st_after["world"]["mobiles"]["0x0078D1EF"] = {"name": "Dockmaster", "x": 260, "y": 240, "z": 6, "notoriety": 7}
            st_after["world"]["labels"]["0x0078D1EF"] = "Roderick the dockmaster"
            now[0] += 1.0
            self.assertEqual(runner_dry.step_once(st_after, [], now[0]), "sail")
            self.assertEqual(runner_dry.stats.castaways_rescued, 1)
            self.assertEqual(runner_dry.stats.crates_sent, 1)
        finally:
            lf.boat_dock.pick_town_dock = orig_pick

    def test_ossuarian_sightless_seer_monster_does_not_trigger_staff_alarm(self):
        st = _ship_state(x=4260, y=1334)
        st["world"]["mobiles"]["0x008B6156"] = {
            "x": 4268, "y": 1326, "z": 0, "graphic": 0x0190,
            "notoriety": 4, "flags": 0x00, "name": "an ossuarian sightless seer",
        }
        runner = lf.FishingLoop(
            ScriptedIO(st), _synthetic_ocean(), lf.FishingConfig(dry_run=True),
            clock=lambda: 100.0, sleep=lambda dt: None,
        )
        self.assertIsNone(runner._check_staff(st["world"], ME, [], 100.0))

    def test_stationary_turn_0x1d_0xf3_preserves_own_ship_and_facing(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=0)
        # Simulate 0x1D delete + 0xF3 recreate on [TurnLeft: world['boats'] cleared,
        # while world['items'][SHIP] has the rotated West multi graphic 0x000F ((0xF & 3)*2 == 6)!
        st["world"]["boats"] = {}
        st["world"]["items"][f"0x{SHIP:08X}"] = {
            "graphic": 0x000F, "x": 240, "y": 240, "z": -5, "data_type": 2, "container": None,
        }
        io = ScriptedIO(st)
        now = [700.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        me, pos, own_ser, own_boat = runner._me_and_boat(st)
        self.assertEqual(own_ser, SHIP)
        self.assertIsNotNone(own_boat)
        self.assertEqual(own_boat["facing"], 6)
        # Own ship and stilt-house multis (graphic >= 0x60, z=-5) must NEVER be mistaken for NPC ship hazards!
        st["world"]["items"]["0x4B0BDC1F"] = {
            "graphic": 0x00A0, "x": 225, "y": 240, "z": -5, "data_type": 2, "container": None,
        }
        self.assertEqual(runner._in_view_ship_hazards(st["world"], own_ser), [])
        # Heading West toward (180, 240) with facing=6 must send [Forward, NOT [TurnLeft!
        runner.route = [(180, 240)]
        runner.route_idx = 0
        runner.route_goal = (180, 240)
        runner._sail_along_route(pos, own_boat, [], now[0])
        self.assertTrue(any(b"[Forward" in p for p in io.sent), f"expected [Forward, got {io.sent}")
        self.assertFalse(any(b"[Turn" in p for p in io.sent), f"unexpected turn: {io.sent}")

    def test_player_evade_discards_active_dock_route_immediately(self):
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=6)  # heading West toward dock
        io = ScriptedIO(st)
        now = [800.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        # Active dock route heading West toward (100, 240)
        runner.phase = "to_dock"
        runner.target_dock = {"name": "Test West Dock", "x": 100, "y": 240}
        runner.route = [(180, 240), (100, 240)]
        runner.route_idx = 0
        runner.route_goal = (100, 240)

        # Red/unknown player ship spotted directly West at 55 tiles!
        st["world"]["gumps"] = [{
            "serial": "0x08000010",
            "gump_id": f"0x{fs.GUMP_SPYGLASS:08X}",
            "open": True,
            "lines": ["Search", "Continuous Search", "a galleon", "55 Tiles West"],
            "layout": (
                "{ button 10 20 2154 2151 1 0 12 }"
                "{ tilepic 20 120 5363 }{ text 60 120 43 2 }{ text 60 135 2102 3 }"
            ),
        }]
        st["world"]["spyglass_scan"] = {"x": 240, "y": 240, "z": -2, "t": 800.0}

        phase = runner.step_once(st, [], now[0])
        self.assertEqual(phase, "evade")
        self.assertIsNotNone(runner.evade_target)
        # Must discard the West dock route and head EAST (away from West threat)!
        self.assertGreater(runner.evade_target[0], 240)
        self.assertGreater(runner.route[-1][0], 240)

        # Conversely, when heading EAST to a nearby dock (300, 240) and threat is BEHIND us to the West,
        # keep sprinting into the dock (with en-route fishing disabled) instead of diverting!
        runner.phase = "to_dock"
        runner.target_dock = {"name": "Terran", "x": 300, "y": 240}
        runner.route = [(300, 240)]
        runner.route_idx = 0
        runner.route_goal = (300, 240)
        runner.enroute_fish_ok = True
        now[0] += 1.0
        phase2 = runner.step_once(st, [], now[0])
        self.assertEqual(phase2, "to_dock")
        self.assertFalse(runner.enroute_fish_ok)


    def test_hull_aware_corpse_reach_slides_forward_past_fishing_spot(self):
        """Reproduces live 2026-12-31 Prom Night case: ship facing South at (211, 247),
        Fishing Spot at x=204..208 y=253..258, sea serpent corpse at (208, 254).
        Must slide 4 tiles straight South ([Forward) to (211, 251) so west cannon-rail (210, 252)
        reaches the corpse cleanly without ramming SW into the spot or looping."""
        om = _synthetic_ocean()
        st = _ship_state(211, 247, facing=4)  # boat center (211, 247) facing South
        st["world"]["self"]["x"], st["world"]["self"]["y"] = 211, 251  # Logan at bow
        st["movement"]["pos"] = [211, 251, -2, 4]
        # Fishing Spot props west of the ship (x=204..208, y=253..258)
        for idx, (sx, sy) in enumerate([(204, 255), (206, 254), (207, 253), (208, 253), (207, 257)]):
            st["world"]["items"][f"0x77DBB8{idx:02X}"] = {
                "graphic": 0x722C, "x": sx, "y": sy, "z": -6, "container": None, "name": "fishing spot",
            }
        # Floating sea serpent corpse at (208, 254)
        st["world"]["items"]["0x78C2E55E"] = {
            "graphic": 0x2006, "x": 208, "y": 254, "z": -4, "container": None, "name": "a sea serpent corpse",
        }
        io = ScriptedIO(st)
        now = [900.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.phase = "loot_corpse"
        runner.target_corpse = (0x78C2E55E, (208, 254))

        plan = runner._plan_corpse_boat_center((211, 247), 4, (208, 254), st["world"], [])
        self.assertIsNotNone(plan)
        target_bc, is_direct = plan
        self.assertEqual(target_bc, (211, 251))
        self.assertTrue(is_direct)

        # Executing one step must send straight [Forward (South) — NOT [Forward Left into the spot!
        runner.step_once(st, [], now[0])
        cmds = [p for p in io.sent if b"[" in p]
        self.assertTrue(any(b"[Forward\x00" in p or b"[Forward" in p for p in cmds), f"expected [Forward, got {cmds}")
        self.assertFalse(any(b"Left" in p or b"Right" in p for p in cmds), f"unexpected lateral/diagonal ram: {cmds}")


    def test_enroute_dandori_fishing_during_nonurgent_to_dock_and_urgent_override(self):
        """While sailing to a dock for a routine 8-net Shipping Crate, fish Fishing Spots along
        the way (ignoring spots behind us), stay on the en-route spot until done, and beeline
        directly once urgent (e.g. >= max_nets + 4 = 12 nets)."""
        om = _synthetic_ocean()
        st = _ship_state(100, 240, facing=2)  # heading East toward dock at (360, 240)
        # Put 8 Special Fishing Nets in Ship's Hold -> triggers routine non-urgent to_dock
        st["world"]["items"]["0x74D50001"] = {
            "graphic": 0x0DCA, "hue": 2795, "amount": 8, "container": f"0x{HOLD:08X}",
            "name": "special fishing net",
        }
        io = ScriptedIO(st)
        now = [1000.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(max_nets=8),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "to_dock"
        runner.target_dock = {"id": "pub_terran", "name": "Terran", "x": 360, "y": 240, "kind": "public", "facet": 0}
        runner.route = [(360, 240)]
        runner.route_idx = 0
        runner.route_goal = (360, 240)
        runner.enroute_fish_ok = True

        # 1. Spot BEHIND us at (40, 240) must be ignored (keep sailing to Terran!)
        st["world"]["tracking"]["arrow"] = {"x": 40, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertFalse(runner.enroute_spot_active)

        # 2. Spot ALONG THE WAY at (220, 255) -> switches to to_spot and stays there on next tick!
        st["world"]["tracking"]["arrow"] = {"x": 220, "y": 255, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "to_spot")
        self.assertTrue(runner.enroute_spot_active)
        self.assertEqual(runner.target_spot, (220, 255))
        now[0] += 1.0
        self.assertEqual(runner.step_once(st, [], now[0]), "to_spot")

        # 3. Once nets reach max_nets + ENROUTE_EXTRA_NET_CAP (12), banking becomes urgent -> overrides back to to_dock!
        from unittest import mock
        st["world"]["items"]["0x74D50001"]["amount"] = 12
        now[0] += 1.0
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(runner.target_dock, (360, 240))):
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertFalse(runner.enroute_fish_ok)

    def test_deck_bfs_avoids_mast_and_illegal_diagonal_corner_cuts(self):
        """Reproduces live 14:07:34 bug: North-facing Prom Night at (4253, 1337), Logan at
        (4253, 1335), corpse at (4256, 1336). Direct SE diagonal to (4254, 1336) cuts across
        water (4254, 1335) and is rejected by UO; BFS must route orthogonally South then East,
        and must also route cleanly around the main mast at (0, 0)."""
        bx, by = 4253, 1337
        deck_n = {(bx + dx, by + dy) for dx, dy in lf.FishingLoop._deck_offsets(0)}
        # Main mast (0, 0) must NOT be in walkable deck
        self.assertNotIn((bx, by), deck_n)
        # Path from fore deck (4253, 1335) to corpse (4256, 1336): South -> East (no illegal SE diagonal!)
        path = lf.FishingLoop._deck_bfs_path((4253, 1335), (4256, 1336), deck_n, stop_dist=2)
        self.assertEqual(path, [(4253, 1336), (4254, 1336)])
        # Path from fore (4253, 1336) to aft (4253, 1338) must go around the mast (4253, 1337)
        path2 = lf.FishingLoop._deck_bfs_path((4253, 1336), (4253, 1338), deck_n, stop_dist=0)
        self.assertNotIn((bx, by), path2)
        self.assertEqual(path2[-1], (4253, 1338))
        for a, b in zip([(4253, 1336)] + path2, path2):
            dx, dy = b[0] - a[0], b[1] - a[1]
            if dx != 0 and dy != 0:
                self.assertIn((a[0] + dx, a[1]), deck_n)
                self.assertIn((a[0], a[1] + dy), deck_n)

    def test_corpse_deck_walk_failure_shifts_boat_instead_of_abandoning(self):
        """If deck-walk cannot get Logan within 2 tiles of a water corpse (e.g. crew blocking
        the starboard rail), loot_corpse must NOT abandon the corpse — it must record the failed
        pose and immediately shift the boat closer (`[Right`) so Logan's own standing tile reaches it."""
        om = _synthetic_ocean()
        # Boat facing North at (200, 240); Logan standing at fore deck (200, 238); corpse 3t East at (203, 239)
        st = _ship_state(200, 240, facing=0)
        st["movement"]["pos"] = [200, 238, -2, 0]
        cser = 0x78ED4685
        st["world"]["items"][f"0x{cser:08X}"] = {
            "graphic": 0x2006, "name": "a sea serpent corpse", "x": 203, "y": 239, "z": -4, "container": None,
        }
        io = ScriptedIO(st)
        now = [1000.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "loot_corpse"
        runner.target_corpse = (cser, (203, 239))

        # Simulate deck-walk leaving Logan stuck at (200, 238) (3t from corpse)
        runner._step_on_deck_toward = lambda *a, **kw: (200, 238)
        runner._loot_nearby_corpses = lambda *a, **kw: 0

        phase = runner.step_once(st, [], now[0])
        self.assertEqual(phase, "loot_corpse")
        self.assertNotIn(cser, runner.looted_corpses)
        self.assertIn((cser, (200, 240), 0), runner.corpse_deck_walk_failed)
        cmds = [p for p in io.sent if b"[" in p]
        self.assertTrue(any(b"[Right" in p for p in cmds), f"expected [Right hull shift, got {cmds}")

    def test_close_npc_ships_override_active_patrol_route_and_use_live_boat_coords(self):
        """Reproduces live 14:16:11 incident: Prom Night patrolling West on a long `sail` route
        toward (40, 240) when 2 NPC ships appear in `world.boats` (live 0xF6 coords) directly ahead
        at 15t and 21t West. Must use live boat coords (not stale item coords) and immediately
        replace the westward patrol route with an evasion route away from both NPC ships."""
        om = _synthetic_ocean()
        st = _ship_state(260, 240, facing=6)  # heading West
        # Live moving NPC ships in `world.boats` directly ahead to the West (stale item far away)
        st["world"]["items"]["0x76B69726"] = {"graphic": 0x07, "data_type": 2, "x": 100, "y": 100, "z": -5}
        st["world"]["boats"]["0x76B69726"] = {"x": 246, "y": 245, "z": -5, "facing": 0, "moving": 0, "speed": 38}
        st["world"]["boats"]["0x75CBEC45"] = {"x": 240, "y": 248, "z": -5, "facing": 0, "moving": 0, "speed": 38}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "sail"
        # Existing long patrol route pointing straight West through both NPC ships!
        runner.route = [(200, 240), (120, 240), (40, 240)]
        runner.route_idx = 0
        runner.route_goal = (40, 240)

        phase = runner.step_once(st, [], now[0])
        self.assertEqual(phase, "sail")
        # Patrol goal (40, 240) MUST have been replaced by an evasion waypoint moving AWAY from (246, 245)
        self.assertIsNotNone(runner.route_goal)
        self.assertNotEqual(runner.route_goal, (40, 240))
        self.assertGreater(
            lf.ocean_nav.ocean_dist(runner.route_goal, (246, 245)),
            lf.ocean_nav.ocean_dist((260, 240), (246, 245)) + 15.0,
        )

    def test_proactive_npc_route_replan_bends_around_ahead_npc_during_sail(self):
        """When an NPC ship sits 45t straight ahead on an active `sail` route (beyond the 22t
        close-evasion radius), proactive route checking must replan a curved detour around it
        immediately without waiting for a Spyglass refresh."""
        om = _synthetic_ocean()
        st = _ship_state(300, 240, facing=6)  # heading West
        st["world"]["boats"]["0x76B69726"] = {"x": 255, "y": 240, "z": -5, "facing": 0, "moving": 0, "speed": 38}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "sail"
        runner.route = [(280, 240), (255, 240), (200, 240), (140, 240)]
        runner.route_idx = 0
        runner.route_goal = (140, 240)

        runner.step_once(st, [], now[0])
        # Route goal stays (140, 240), but intermediate waypoints must curve well clear of (255, 240)
        self.assertEqual(runner.route_goal, (140, 240))
        min_d = min(lf.ocean_nav.ocean_dist(wp, (255, 240)) for wp in runner.route)
        self.assertGreater(min_d, 14.0, f"expected replanned route to clear NPC ship, got {runner.route}")

    def test_vanished_spot_after_throws_exits_fish_phase_without_deadlock(self):
        """Reproduces live 14:28:54 deadlock: after throwing nets and looting corpses, when all
        Fishing Spot props vanish, setting `self.fisher.fished_out = True` MUST exit `fish`
        phase into `sail` on the next tick instead of deadlocking forever."""
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=0)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "fish"
        runner.target_spot = (232, 240)
        runner.fisher.throws = 3
        runner.fisher.next_throw_t = 0.0

        # Tick 1: spot items are gone -> sets fisher.fished_out = True
        runner.step_once(st, [], now[0])
        self.assertTrue(runner.fisher.fished_out)
        # Tick 2: MUST transition cleanly out of `fish` to `sail` and increment spots_fished!
        now[0] += 0.25
        phase = runner.step_once(st, [], now[0])
        self.assertEqual(phase, "sail")
        self.assertEqual(runner.stats.spots_fished, 1)
        self.assertIsNone(runner.target_spot)

    def test_castaway_boarded_after_first_creature_spawn_before_spot_finishes(self):
        """Live 2026-12-31 bug: finishing a Fishing Spot despawns (0x1D) any unboarded Castaway
        standing on the spot raft. Runner must board the Castaway right after the first creature
        spawn is killed, BEFORE throwing the next net, then finish the spot and deliver them."""
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=0)
        # Active Fishing Spot water prop 6t North + Birkita the castaway on the raft at z=4
        st["world"]["items"]["0x79000001"] = {
            "graphic": 0x722C, "x": 240, "y": 234, "z": -6, "container": None, "name": "fishing spot",
        }
        st["world"]["mobiles"]["0x008E436C"] = {
            "name": "Birkita", "x": 241, "y": 234, "z": 4, "notoriety": 7,
        }
        st["world"]["labels"]["0x008E436C"] = "Birkita the castaway"

        class BoardMidSpotIO(ScriptedIO):
            def send(self, pkt):
                super().send(pkt)
                if pkt and pkt[0] == 0x03 and b"I will take thee" in pkt:
                    # Server moves Birkita onto Prom Night's deck & passengers list
                    st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append("0x008E436C")
                    st["world"]["mobiles"]["0x008E436C"]["x"] = 240
                    st["world"]["mobiles"]["0x008E436C"]["y"] = 240

        io = BoardMidSpotIO(st)
        now = [1200.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        runner.phase = "fish"
        runner.target_spot = (240, 234)
        runner._fish_deck_positioned = True
        runner.fish_entered_t = 1190.0

        # 1. Passive (Terran) overhead speech caches town without needing a second single-click;
        #    before any creature spawns, runner must NOT say "I will take thee" yet!
        evs_arrival = [{"ev": "speech_heard", "serial": 0x008E436C, "text": "(Terran)"}]
        runner.step_once(st, evs_arrival, now[0])
        self.assertEqual(runner.castaway_towns.get(0x008E436C), "Terran")
        self.assertFalse(any(b"I will take thee" in p for p in io.sent))

        # 2. First sea serpent emerges & is cleared -> _spawned_spot_xy matches target_spot!
        #    On the very next fish tick (BEFORE another net throw), runner boards Birkita and
        #    STAYS in phase == "fish" to finish the spot!
        now[0] += 5.0
        io.sent.clear()
        phase = runner.step_once(st, [{"ev": "speech_heard", "serial": ME, "text": "Something emerges from the water!"}], now[0])
        self.assertEqual(phase, "fish")
        self.assertTrue(any(b"I will take thee" in p for p in io.sent), f"expected boarding speech, got {io.sent}")
        self.assertEqual(runner.castaway_escort_town, "Terran")
        self.assertEqual(runner.castaway_serial, 0x008E436C)
        self.assertIn("0x008E436C", st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"])

        # 3. Once the spot finishes, Birkita (safely aboard!) triggers immediate delivery to Terran.
        dm_terran = {"id": "pub_terran", "name": "Terran", "kind": "public", "x": 260, "y": 240}
        orig_pick = lf.boat_dock.pick_town_dock
        try:
            lf.boat_dock.pick_town_dock = lambda t, p, o, **kw: (dm_terran, (258, 240)) if t == "Terran" else None
            now[0] += 5.0
            phase2 = runner.step_once(
                st,
                [{"ev": "speech_heard", "serial": 0xFFFFFFFF, "text": "You have completely fished out that location."}],
                now[0],
            )
            self.assertEqual(phase2, "castaway")
            self.assertEqual(runner.castaway_escort_town, "Terran")
            self.assertEqual(runner.castaway_dock["name"], "Terran")
        finally:
            lf.boat_dock.pick_town_dock = orig_pick

    def test_dock_too_far_nudges_closer_and_retries_shipping_crate(self):
        """Reproduces live 15:08:56 Saltshore Docks failure ('That dockmaster is too far away.' at 14t):
        to_dock must not stop at 14t, and if DockTooFarError fires in dock phase, runner walks toward
        dockmaster, nudges hull closer, and retries cleanly."""
        om = _synthetic_ocean()
        st = _ship_state(240, 226, facing=2)  # 14t north of dockmaster at (240, 240)
        st["world"]["mobiles"]["0x00005AE9"] = {"name": "Shandy", "x": 240, "y": 240, "z": 1, "notoriety": 7}
        st["world"]["labels"]["0x00005AE9"] = "Shandy the dockmaster"
        io = ScriptedIO(st)
        now = [1300.0]
        runner = lf.FishingLoop(
            io, om, lf.FishingConfig(),
            clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        )
        # 1. At 14t, to_dock must NOT stop prematurely into `dock`!
        runner.phase = "to_dock"
        runner.target_dock = {"id": "allied_saltshore", "name": "Saltshore Docks", "kind": "allied", "x": 240, "y": 240}
        runner.route = [(240, 232)]
        runner.route_idx = 0
        runner.route_goal = (240, 232)
        self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")

        # 2. If DockTooFarError happens during dock action, _dock_action_with_close_in nudges South ([Right when facing East) and retries!
        calls = [0]
        def flaky_crate():
            calls[0] += 1
            if calls[0] == 1:
                raise lf.boat_dock.DockTooFarError("That dockmaster is too far away.")
            return {"ok": True}

        io.sent.clear()
        res = runner._dock_action_with_close_in(
            flaky_crate, st, (240, 240), st["world"]["boats"][f"0x{SHIP:08X}"], now[0],
        )
        self.assertTrue(res["ok"])
        self.assertEqual(calls[0], 2)
        self.assertTrue(any(b"[Right" in p for p in io.sent), f"expected [Right nudge South, got {io.sent}")

    def test_home_unpack_runs_final_shelf_restock_and_resupply(self):
        st = _ship_state(240, 240, facing=0)
        io = ScriptedIO(st)
        runner = lf.FishingLoop(
            io, _synthetic_ocean(), lf.FishingConfig(),
            clock=lambda: 100.0, wall=lambda: 100.0, sleep=lambda dt: None,
        )
        calls = []
        orig_unpack = lf.boat_dock.unpack_home_shipping_crates
        orig_resupply = lf.shelf_mod.resupply
        try:
            lf.boat_dock.unpack_home_shipping_crates = lambda *a, **kw: {
                "nets": 2, "currency_stacks": 1, "crate_items_moved": 5, "carved": 1, "exotic_cut": 0, "batches": 1,
            }
            def fake_resupply(io_arg, human_arg, shelf_arg=None, **kw):
                calls.append((shelf_arg, kw.get("restock")))
                return {"ok": True, "restocked": ["4 items were added."], "added": []}
            lf.shelf_mod.resupply = fake_resupply
            runner._home_unpack_and_dropoff({
                "dropoff": {
                    "steps": [{"serial": "0x6CEB65CD", "name": "a storage shelf", "entry": 3006348}],
                },
            })
            self.assertEqual(calls, [(0x6CEB65CD, True)])
        finally:
            lf.boat_dock.unpack_home_shipping_crates = orig_unpack
            lf.shelf_mod.resupply = orig_resupply


if __name__ == "__main__":
    unittest.main()
