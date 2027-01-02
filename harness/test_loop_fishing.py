"""End-to-end offline tests for harness/loop_fishing.py (Phase F4)."""
import os
import sys
import contextlib
import io as io_mod
import tempfile
import types
import unittest
from unittest import mock

import numpy as np

os.environ["UO_QUIET"] = "1"
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import combat  # noqa: E402
import ctl  # noqa: E402
import fishing_combat as fc  # noqa: E402
import actions  # noqa: E402
import alerts  # noqa: E402
from agent_link import Abort  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
from humanize import Human  # noqa: E402
import loop_fishing as lf  # noqa: E402
from memory import Memory  # noqa: E402
import ocean_nav  # noqa: E402
import speech_guard  # noqa: E402
import task_wrap as tw  # noqa: E402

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


def _ship_state(x=240, y=240, facing=2, *, special_nets=0, spyglasses=2, leather_nets=2, hold_items=10,
                hold_opened=True) -> dict:
    """Aboard Prom Night. The Hold as the captures show it: named plain "ship's hold" (never a count), its
    contents known only as the items the server sent when it was opened (`hold_opened`: world.containers, as
    after a launch's Boat Startup); `hold_items` of them, the special-net stack included."""
    pk = f"0x{PACK:08X}"
    hk = f"0x{HOLD:08X}"
    items = {
        pk: {"graphic": 0x0E75, "container": f"0x{ME:08X}", "layer": 0x15},
        "0x40000001": {"graphic": fc.TRIDENT_GRAPHIC, "container": f"0x{ME:08X}", "layer": 0x02},
        hk: {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": x + 2, "y": y, "z": -5, "name": "ship's hold"},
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
    if hold_opened:
        for i in range(hold_items - (1 if special_nets > 0 else 0)):
            items[f"0x40000A{i:02X}"] = {"graphic": 0x097A, "container": hk, "amount": 20, "name": "raw fish steak"}

    return {
        "movement": {"pos": [x, y, -2, facing]},
        "world": {
            "containers": [hk] if hold_opened else [],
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


def _move_ship(st: dict, x: int, y: int | None = None) -> None:
    """Move the ship with everything aboard, as one 0xF6 does: world.boats, the Hold hatch, world.self and the
    movement truth (the character's own tile, which the server measures ranges from) move together."""
    b = st["world"]["boats"][f"0x{SHIP:08X}"]
    dx, dy = x - b["x"], 0 if y is None else y - b["y"]
    hold = st["world"]["items"][f"0x{HOLD:08X}"]
    for d in (b, hold, st["world"]["self"]):
        d["x"] += dx
        d["y"] += dy
    st["movement"]["pos"][0] += dx
    st["movement"]["pos"][1] += dy


def _runner(io, cfg=None, *, now=None, **kw):
    """A FishingLoop on a fake clock (`now`: a one-element list the sleeps advance), humanizing off."""
    now = now if now is not None else [1000.0]
    return lf.FishingLoop(
        io, kw.pop("om", None) or _synthetic_ocean(), cfg or lf.FishingConfig(),
        clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
        human=Human("off"), **kw,
    )


def _cmds(sent: list[bytes]) -> list[str]:
    """The ship commands among sent packets (C2S 0x03 ASCII speech starting with '[')."""
    out = []
    for p in sent:
        if p[0] == 0x03 and b"[" in p:
            out.append(p[p.index(b"["):].split(b"\x00", 1)[0].decode("ascii"))
    return out


class TestLoopFishing(unittest.TestCase):
    def test_ctl_registers_fishing_task(self):
        self.assertIn("fishing", ctl.TASKS)
        self.assertTrue(os.path.basename(ctl.TASKS["fishing"]) == "loop_ocean.py")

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
        _move_ship(st, 294)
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
                cfg = lf.FishingConfig(max_nets=8)
                runner = lf.FishingLoop(
                    io, om, cfg, mem=mem,
                    clock=lambda: now[0], wall=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
                )
                docked = []

                def crate(io_arg, **kw):
                    # the Dockmaster ships the Hold: its Special Fishing Nets are gone from the world
                    st["world"]["items"].pop("0x40000300", None)
                    return {"ok": True, "message": "Your shipping crate is now at your house.", "state": st}

                def dock(io_arg, **kw):
                    docked.append(1)
                    return {"ok": True, "state": st}

                with mock.patch.object(lf.boat_dock, "send_shipping_crate", crate), \
                        mock.patch.object(lf.boat_dock, "dock_ship", dock), \
                        mock.patch.object(lf.home_mod, "for_character", lambda name: None):
                    # At (240, 240) — 20t from dockmaster, out of 18t dclick sight — stays in to_dock
                    self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
                    # Move within 8t with Dockmaster mobile in view -> enters dock (crate-and-continue!)
                    _move_ship(st, 252)
                    st["world"]["mobiles"]["0x0078D1EF"] = {"x": 260, "y": 240, "z": 0, "notoriety": 7, "name": "Test Dockmaster"}
                    st["world"]["labels"]["0x0078D1EF"] = "Test the dockmaster"
                    now[0] += 1.0
                    p = runner.step_once(st, [], now[0])
                    self.assertEqual(p, "dock")
                    self.assertFalse(runner.want_dock_after_crate)

                    # Unload tick sends Shipping Crate and returns to sail (NOT done!)
                    now[0] += 1.0
                    p_after = runner.step_once(st, [], now[0])
                    self.assertEqual(p_after, "sail")
                    self.assertEqual(runner.stats.crates_sent, 1)
                    self.assertEqual(docked, [])

                    # Now remove all spyglasses -> low supplies forces Dock Ship & returns "done"
                    del st["world"]["items"]["0x40000100"]
                    del st["world"]["items"]["0x40000101"]
                    now[0] += 1.0
                    self.assertEqual(runner.step_once(st, [], now[0]), "dock")
                    self.assertTrue(runner.want_dock_after_crate)
                    now[0] += 1.0
                    self.assertEqual(runner.step_once(st, [], now[0]), "done")
                    self.assertEqual(runner.end_reason, "restock")
                    self.assertEqual(docked, [1])
                jevs = mem.job_events("fishing")
                self.assertEqual(sum(1 for e in jevs if e["kind"] == "shipping_crate"), runner.stats.crates_sent)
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

        # 3. Already-aboard castaway in sail phase triggers delivery automatically; the arrival would piggyback a
        #    Shipping Crate, which a dry run neither sends nor counts
        io_dry = ScriptedIO(st_after)
        runner_dry = lf.FishingLoop(
            io_dry, om, lf.FishingConfig(dry_run=True),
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
            self.assertEqual(runner_dry.stats.crates_sent, 0)
            self.assertEqual(io_dry.sent, [])
            self.assertIn("pub_prevalia_south", runner_dry.last_opportunistic_crate_t)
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

    def test_npc_dodge_lasts_until_the_ship_is_clear_and_a_spot_is_given_up_the_second_time(self):
        """Live 20261231 22:17:00-22:17:35: four dodges in 35 s on the leg to one spot, each over as soon as the
        NPC ship was 22 tiles off, and the leg went back at it under its cannons."""
        st = _aboard_ready(_ship_state(300, 240, facing=6))
        npc = st["world"]["boats"]["0x76B69726"] = {"x": 281, "y": 240, "z": -5, "facing": 0, "moving": 0, "speed": 38}
        st["world"]["tracking"]["arrow"] = {"x": 140, "y": 240, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.last_spy_open_t = now[0]
        runner.phase, runner.target_spot = "to_spot", (140, 240)
        runner.route, runner.route_idx, runner.route_goal = [(200, 240), (150, 240)], 0, (150, 240)

        def drive(seconds):
            for _ in range(int(seconds / lf.TICK_S)):
                s, evs = runner.io.poll()
                runner.step_once(s, evs, now[0])
                now[0] += lf.TICK_S
            return runner.phase

        self.assertEqual(drive(1.0), "sail")                 # 19 tiles off: the leg is broken off
        npc["x"] = 272                                       # 28 tiles off: inside cannon reach still
        self.assertEqual(drive(6.0), "sail")                 # ... so not back onto the leg to the spot
        self.assertEqual(runner.target_spot, (140, 240))
        npc["x"] = 260                                       # 40 tiles off: clear, the spot is sailed for again
        self.assertEqual(drive(6.0), "to_spot")
        npc["x"] = 281                                       # driven off the same leg a second time
        drive(1.0)
        self.assertIsNone(runner.target_spot)
        self.assertIn((140, 240), runner.recent_spots)
        npc["x"] = 200                                       # the NPC ship gone: the arrow's spot is not taken up again
        self.assertEqual(drive(8.0), "sail")

    def test_an_escape_from_a_player_ship_does_not_lead_under_an_npc_ships_cannons(self):
        # live 20270101 00:06:30: a carrack 112 tiles off, an NPC ship at 36: the escape closed to 13 tiles of it
        H = lf.ocean_nav.Hazard
        st = _aboard_ready(_ship_state(240, 240, facing=4))
        now = [1000.0]
        runner = _runner(ScriptedIO(st), now=now)
        player = (240.0, 352.0)
        for npc in ((240.0, 204.0), (214.0, 214.0), (266.0, 214.0)):        # on the way straight out, and either side
            hazards = [H(*player, radius=100.0, weight=120.0, kind="player_unknown"),
                       H(*npc, radius=32.0, weight=60.0, kind="npc_ship")]
            self.assertTrue(runner._plan_escape((240, 240), [player], hazards, now[0], dist=100))
            pts = [(240, 240)] + runner.route
            near = min(lf.ocean_nav.ocean_cheb((a[0] + (b[0] - a[0]) * i / 20, a[1] + (b[1] - a[1]) * i / 20), npc)
                       for a, b in zip(pts, pts[1:]) for i in range(21))
            self.assertGreater(near, 18.0, (npc, runner.route))
            self.assertGreater(lf.ocean_nav.ocean_dist(runner.route[-1], player), 112.0 + 30.0, (npc, runner.route))

    def test_the_ship_turns_its_bow_away_from_a_hull_sixteen_tiles_off(self):
        # live 20270101 00:06:34: facing the NPC ship 14-20 tiles off it fled [Backward at half speed for 33 s
        for d, cmd in ((18, "[Turn"), (13, "[Backward")):
            st = _aboard_ready(_ship_state(240, 240, facing=4))
            runner = _runner(ScriptedIO(st), now=[1000.0])
            runner.own_ship_serial = SHIP
            runner.route, runner.route_idx, runner.route_goal = [(240, 140)], 0, (240, 140)
            hull = lf.ocean_nav.Hazard(240, 240 + d, radius=14.0, weight=250.0, hard=True, kind="ship_hull")
            runner._sail_along_route((240, 240), st["world"]["boats"][f"0x{SHIP:08X}"], [hull], 1000.0)
            self.assertTrue(_cmds(runner.io._inner.sent)[-1].startswith(cmd), (d, _cmds(runner.io._inner.sent)))

    def test_a_run_for_a_dock_dodges_an_npc_ship_until_the_dock_is_near_and_then_goes_on(self):
        # live 20270101 00:25:29: the run for Saltshore sailed beside a tradesman ship, hull 100 -> 85 % in 25 s
        for dock_x, dodges in ((60, True), (270, False)):
            st = _aboard_ready(_ship_state(300, 240, facing=6, special_nets=8))
            npc = st["world"]["boats"]["0x76B69726"] = {"x": 300, "y": 258, "z": -5, "facing": 0, "moving": 0, "speed": 38}
            io = ScriptedIO(st)
            now = [1000.0]
            runner = _runner(io, now=now)
            runner.own_ship_serial = SHIP
            runner.last_spy_open_t = now[0]
            dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": dock_x, "y": 240}
            runner.phase, runner.target_dock = "to_dock", dock
            runner.route, runner.route_idx, runner.route_goal = [(dock_x + 6, 240)], 0, (dock_x + 6, 240)
            with mock.patch.object(lf.dockmasters_mod, "load_dockmasters", return_value=[dict(dock, facet=0)]):
                self.assertEqual(_drive(runner, io, now, 1), "sail" if dodges else "to_dock")
                self.assertEqual(runner._npc_dodging, dodges)
                npc["y"] = 300                                  # clear of it: the run for the dock is taken up again
                _drive(runner, io, now, 24)
                self.assertEqual((runner.phase, runner.target_dock["id"]), ("to_dock", "allied_test"))

    def test_a_spot_in_a_far_player_ships_sight_is_given_up_at_the_first_evasion(self):
        # live 20270101 00:02:17-00:04:18: a carrack lying 112 tiles south of the spot, seen at 118-126 from beside it
        for spot, kept in (((240, 246), False), ((240, 214), True)):
            st = _aboard_ready(_ship_state(240, 240, facing=4))
            now = [1000.0]
            runner = _runner(ScriptedIO(st), now=now)
            runner.own_ship_serial = SHIP
            runner.last_spy_open_t = now[0]
            runner.phase, runner.target_spot = "to_spot", spot
            threat = (240.0, 359.0)
            hz = lf.ocean_nav.Hazard(*threat, radius=100.0, weight=120.0, kind="player_unknown")
            with mock.patch.object(runner, "_collect_hazards_and_threats", return_value=(None, [hz], [threat])):
                self.assertEqual(runner.step_once(st, [], now[0]), "evade")
            self.assertEqual(runner.target_spot, spot if kept else None)
            self.assertEqual(spot in runner.recent_spots, not kept)

    def test_an_npc_ship_is_dodged_before_its_cannons_reach_us_on_the_diagonal_too(self):
        # 118 volleys measured: 21 tiles on the larger axis, so a ship 20 off both ways (28 in a line) hits us
        for dx, dy, dodged in ((20, 20, True), (24, 0, True), (24, 24, True), (28, 0, False)):
            st = _aboard_ready(_ship_state(300, 240, facing=6))
            st["world"]["boats"]["0x76B69726"] = {"x": 300 + dx, "y": 240 + dy, "z": -5, "facing": 0, "moving": 0,
                                                   "speed": 38}
            now = [1000.0]
            runner = _runner(ScriptedIO(st), now=now)
            runner.own_ship_serial = SHIP
            runner.last_spy_open_t = now[0]
            runner.phase = "sail"
            runner.step_once(st, [], now[0])
            self.assertEqual(runner._npc_dodging, dodged, (dx, dy))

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
        runner.last_spy_open_t = now[0]         # the Spyglass was opened on the way here

        # Tick 1: spot items are gone -> sets fisher.fished_out = True
        runner.step_once(st, [], now[0])
        self.assertTrue(runner.fisher.fished_out)
        # Tick 2: MUST transition cleanly out of `fish` to `sail` and increment spots_fished!
        now[0] += 0.25
        phase = runner.step_once(st, [], now[0])
        self.assertEqual(phase, "sail")
        self.assertEqual(runner.stats.spots_fished, 1)
        self.assertIsNone(runner.target_spot)

    def test_boarded_castaway_is_not_asked_again_while_the_stopped_ship_lists_no_passenger(self):
        """Live 20261231 22:28:40: the Castaway answered 'I thank thee!' and came aboard, but a ship stopped at a
        spot sends no 0xF6, so its passenger list did not show him: asked three more times, then skipped."""
        om = _synthetic_ocean()
        st = _ship_state(240, 240, facing=0)
        st["world"]["items"]["0x79000001"] = {
            "graphic": 0x722C, "x": 240, "y": 234, "z": -6, "container": None, "name": "fishing spot",
        }
        st["world"]["mobiles"]["0x008E436C"] = {"name": "Birkita", "x": 241, "y": 234, "z": 4, "notoriety": 7}
        st["world"]["labels"]["0x008E436C"] = "Birkita the castaway"

        class BoardIO(ScriptedIO):
            def send(self, pkt):
                super().send(pkt)
                if pkt and pkt[0] == 0x03 and b"I will take thee" in pkt:
                    if st["world"]["mobiles"]["0x008E436C"]["y"] == 234:
                        st["world"]["mobiles"]["0x008E436C"].update(x=240, y=241)   # onto our deck, no 0xF6
                        self.next_events.append({"ev": "speech_heard", "serial": 0x008E436C,
                                                 "text": "I thank thee! Let us return to Terran!"})
                    else:
                        self.next_events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF, "text":
                                                 "You must wait a moment before you may accept this passenger."})

        io = BoardIO(st)
        now = [1200.0]
        runner = _runner(io, now=now)
        runner.om = om
        runner.own_ship_serial = SHIP
        runner.phase, runner.target_spot = "fish", (240, 234)
        runner._fish_deck_positioned = True
        runner.fish_entered_t = 1190.0
        runner.last_spy_open_t = now[0]
        runner.step_once(st, [{"ev": "speech_heard", "serial": 0x008E436C, "text": "(Terran)"}], now[0])
        now[0] += 5.0
        runner.step_once(st, [{"ev": "speech_heard", "serial": ME, "text": "Something emerges from the water!"}],
                         now[0])
        for _ in range(int(12 / lf.TICK_S)):
            now[0] += lf.TICK_S
            s, evs = runner.io.poll()
            runner.step_once(s, evs, now[0])
        self.assertEqual(sum(1 for p in io.sent if p[0] == 0x03 and b"I will take thee" in p), 1)
        self.assertNotIn(0x008E436C, runner.skipped_castaways)
        self.assertEqual((runner.castaway_serial, runner.castaway_escort_town), (0x008E436C, "Terran"))
        self.assertNotIn("0x008E436C", st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"])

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

    def test_home_steps_start_from_the_landing_tile(self):
        # live 20261231 23:09:33: started two tiles off the landing, the dropoff and the Resupply were skipped
        home = {"landing": [3575, 3251, 6], "dropoff": {"steps": []}}
        unpacked = {"nets": 0, "currency_stacks": 0, "crate_items_moved": 0, "carved": 0, "exotic_cut": 0, "batches": 1}
        for start, walk_error, walks in (((3574, 3253), None, 1), ((3575, 3251), None, 0),
                                         ((3574, 3253), lf.WalkFailed("no route"), 1)):
            st = _ship_state(240, 240, facing=0)
            st["movement"]["pos"] = [*start, 6, 0]
            runner = _runner(ScriptedIO(st), now=[1000.0])
            done = []
            with mock.patch.object(runner, "_walk_land", side_effect=lambda g, r, label: done.append(("walk", g, r))
                                   if walk_error is None else done.append(("walk", g, r)) or self._raise(walk_error)), \
                    mock.patch.object(lf.boat_dock, "unpack_home_shipping_crates",
                                      side_effect=lambda *a, **k: done.append("unpack") or unpacked), \
                    mock.patch.object(lf.shelf_mod, "resupply",
                                      side_effect=lambda *a, **k: done.append("shelf") or {"ok": True}):
                runner._home_unpack_and_dropoff(home)
            self.assertEqual(done, [("walk", (3575, 3251), 0)] * walks + ["unpack", "shelf"], (start, walk_error))

    @staticmethod
    def _raise(e):
        raise e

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


SPOT_SER = 0x74D5E7E6
GATE_OPEN = {"state": "running", "blocked": False, "reason": None, "break_due_at": None,
             "break_starts_in_s": None, "daily_remaining_s": 30000.0}


def _aboard_ready(st: dict) -> dict:
    """The Hold already opened this session (world.containers), as after a launch's Boat Startup."""
    st["world"]["containers"] = [f"0x{HOLD:08X}"]
    return st


def _drive(runner, io, now, ticks: int, dt: float = lf.TICK_S, until=None) -> str:
    """Tick the runner as run() does (poll through its own tapped IO, step, sleep)."""
    res = runner.phase
    for _ in range(ticks):
        st, evs = runner.io.poll()
        res = runner.step_once(st, evs, now[0])
        if res in ("done", "stopped") or (until is not None and until()):
            break
        now[0] += dt
    return res


class TestShipLost(unittest.TestCase):
    """F-02: our ship gone mid-voyage ends the run; a dry run ashore ends at once."""

    def test_ship_vanishes_at_sea_run_ends_ship_sunk_and_sends_nothing_more(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))

        class VanishIO(ScriptedIO):
            polls = 0
            sent_at_vanish = None

            def poll(self):
                self.polls += 1
                if self.polls == 5:
                    # the server's 0x1D for the sunk ship, and the character put ashore
                    self.state["world"]["boats"].clear()
                    self.state["world"]["self"].update(x=240, y=8, z=0)
                    self.state["movement"]["pos"] = [240, 8, 0, 0]
                    self.sent_at_vanish = len(self.sent)
                return super().poll()

        io = VanishIO(st)
        now = [1000.0]
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner = _runner(io, now=now, mem=mem)
                real_sleep = runner.sleep

                def bounded_sleep(dt):
                    real_sleep(dt)
                    if now[0] > 1100.0:
                        raise AssertionError("the run did not end after the ship vanished")

                runner.sleep = bounded_sleep
                res = runner.run()
                self.assertEqual(res["end_reason"], "ship_sunk")
                self.assertGreater(io.sent_at_vanish, 0)            # it was sailing before
                self.assertEqual(io.sent[io.sent_at_vanish:], [])    # no helm, no Spyglass, nothing after
                self.assertEqual(runner.own_ship_serial, SHIP)
                rows = mem.con.execute("SELECT kind, severity FROM junctures").fetchall()
                self.assertIn(("ship_sunk", "urgent"), rows)
                self.assertEqual([e["kind"] for e in mem.job_events("fishing") if e["kind"] == "ship_sunk"],
                                 ["ship_sunk"])
            finally:
                mem.close()
        self.assertEqual(lf.exit_code(res["end_reason"]), 1)

    def test_stationary_turn_gap_and_another_ship_beside_us_are_not_a_loss_or_ours(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertEqual(runner.own_ship_serial, SHIP)
        # one torn read with the ship absent (shorter than the confirmation window): nothing sent, no loss
        boat = st["world"]["boats"].pop(f"0x{SHIP:08X}")
        # another ship's multi lies right beside the character: it must never be adopted as ours
        st["world"]["items"]["0x7A000001"] = {"graphic": 0x0010, "x": 243, "y": 240, "z": -5, "data_type": 2,
                                              "container": None}
        n = len(io.sent)
        now[0] += 0.25
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertEqual(io.sent[n:], [])
        self.assertEqual(runner.own_ship_serial, SHIP)
        # the 0xF3 re-create is back on the next read: the voyage goes on
        st["world"]["boats"][f"0x{SHIP:08X}"] = boat
        now[0] += 0.25
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertEqual(runner.end_reason, "done")
        # gone for good: the neighbour is still not ours, the run ends
        st["world"]["boats"].pop(f"0x{SHIP:08X}")
        res = _drive(runner, io, now, 12)
        self.assertEqual(res, "stopped")
        self.assertEqual(runner.end_reason, "ship_sunk")
        self.assertEqual(runner.own_ship_serial, SHIP)

    def test_character_off_the_ship_mid_voyage_ends_the_run(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        # the ship is still in view, the character stands 30 tiles from it (put ashore)
        st["movement"]["pos"] = [240, 210, 0, 0]
        st["world"]["self"].update(x=240, y=210, z=0)
        n = len(io.sent)
        now[0] += 0.25
        res = _drive(runner, io, now, 12)
        self.assertEqual((res, runner.end_reason), ("stopped", "ship_sunk"))
        self.assertEqual(io.sent[n:], [])

    def test_dry_run_started_ashore_ends_at_once(self):
        st = _ship_state(240, 8, facing=2)
        st["world"]["boats"].clear()
        st["world"]["self"]["z"] = 0
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, lf.FishingConfig(dry_run=True), now=now)
        target = mock.Mock(dock={"name": "Test Dock", "x": 240, "y": 20}, method="walk")
        with mock.patch.object(lf.boat_dock, "resolve_launch_dock", return_value=target):
            res = runner.run()
        self.assertEqual(res["end_reason"], "dry_run_ashore")
        self.assertEqual(io.sent, [])
        self.assertEqual(now[0], 1000.0)          # not one tick slept


class TestMustBeCloser(unittest.TestCase):
    """F-03: "You must be closer" can't bounce the runner between fish and to_spot."""

    def _at_spot(self, cfg=None):
        st = _aboard_ready(_ship_state(240, 240, facing=0))
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 230, "z": -5}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, cfg, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "fish"
        runner.target_spot = (240, 230)
        runner._fish_deck_positioned = True
        runner.fish_entered_t = now[0]
        runner.last_spy_open_t = now[0]         # the Spyglass was opened on the way here
        return st, io, now, runner

    def test_mariners_fortune_press_answers_the_hotbar_open_now(self):
        # live 20261231: the hotbar is re-sent every 3 s under a new serial; a press built from a tick state
        # older than the last refresh named the replaced gump and the server dropped it
        import copy
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata", "ship_gumps.json"),
                  encoding="utf-8") as f:
            g = json.load(f)["abilities_fortune_ready_arrows"]
        st, io, now, runner = self._at_spot()

        def hotbar(serial):
            return {"serial": serial, "gump_id": g["gump_id"], "open": True, "layout": g["layout"], "lines": g["lines"]}

        status = st["world"]["gumps"][0]
        st["world"]["gumps"] = [status, hotbar("0x090CD5A7")]           # what the server shows now
        tick_state = copy.deepcopy(st)
        tick_state["world"]["gumps"] = [status, hotbar("0x090CCFC7")]    # what this tick read a moment ago
        runner.step_once(tick_state, [], now[0])
        presses = [p for p in io.sent if p[0] == 0xB1]
        self.assertEqual([(int.from_bytes(p[3:7], "big"), int.from_bytes(p[11:15], "big")) for p in presses],
                         [(0x090CD5A7, 7)])

    def test_three_refusals_abandon_the_spot_with_bounded_sends(self):
        st, io, now, runner = self._at_spot()
        throws = []

        def refuse(pkt):
            if pkt[0] == 0x06 and int.from_bytes(pkt[1:5], "big") == SPOT_SER:
                throws.append(now[0])
                io.next_events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0,
                                       "text": "You must be closer to that fishing spot to use it."})

        io.on_send = refuse
        phases = []
        for _ in range(400):
            s, evs = runner.io.poll()
            phases.append(runner.step_once(s, evs, now[0]))
            if runner.target_spot is None:
                break
            now[0] += lf.TICK_S
        self.assertIsNone(runner.target_spot, f"spot never abandoned; phases: {phases[-12:]}")
        self.assertEqual(len(throws), lf.CLOSE_IN_MAX)
        self.assertIn((240, 230), runner.recent_spots)
        self.assertEqual(runner.phase, "sail")
        self.assertLess(len(io.sent), 40, _cmds(io.sent))
        # the refused throws are a net cadence apart, not the old 0.5 s bounce
        self.assertTrue(all(b - a >= fs.THROW_CADENCE_S for a, b in zip(throws, throws[1:])), throws)

    def test_close_in_does_not_hand_back_before_the_ship_has_moved(self):
        st, io, now, runner = self._at_spot()
        s, _ = runner.io.poll()
        self.assertEqual(runner.step_once(s, [], now[0]), "fish")                 # throw 1
        now[0] += lf.TICK_S
        refusal = [{"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0,
                    "text": "You must be closer to that fishing spot to use it."}]
        self.assertEqual(runner.step_once(s, refusal, now[0]), "to_spot")
        goal = runner.route_goal
        self.assertGreaterEqual(ocean_nav.ocean_dist((240, 240), goal), lf.CLOSE_IN_MIN_MOVE)
        self.assertLess(ocean_nav.ocean_dist(goal, (240, 230)), 10.0)             # nearer the spot than we are
        self.assertGreaterEqual(ocean_nav.ocean_dist(goal, (240, 230)), lf.SPOT_KEEP_OFF)
        # next tick: the old code saw "arrived" (4 tiles) / "within 9.5" and went straight back to fish
        n = len(io.sent)
        now[0] += lf.TICK_S
        self.assertEqual(runner.step_once(s, [], now[0]), "to_spot")
        moves = [c for c in _cmds(io.sent[n:]) if c != "[Stop"]
        self.assertTrue(moves, f"no helm command toward the closer standoff: {_cmds(io.sent[n:])}")
        # the ship arrives on the standoff: back to fish with the thrower's count kept
        _move_ship(s, goal[0], goal[1])
        s["world"]["items"][f"0x{HOLD:08X}"]["x"] = goal[0] + 2
        now[0] += 1.0
        res = _drive(runner, io, now, 8, until=lambda: runner.phase == "fish")
        self.assertEqual(res, "fish")
        self.assertEqual(runner.fisher.throws, 1)
        self.assertEqual(runner.target_spot, (240, 230))

    def test_spot_props_in_view_but_out_of_the_characters_reach_are_not_fished_out(self):
        # ship origin 8 tiles from the spot's centre, the character at the stern 13 tiles from its only prop
        st, io, now, runner = self._at_spot()
        st["movement"]["pos"] = [240, 243, -2, 0]
        st["world"]["self"].update(x=240, y=243)
        runner.target_spot = (240, 232)
        runner.fisher.throws = 2
        s, _ = runner.io.poll()
        self.assertEqual(runner.step_once(s, [], now[0]), "to_spot")
        self.assertFalse(runner.fisher.fished_out)
        self.assertFalse(any(p[0] == 0x06 and int.from_bytes(p[1:5], "big") == SPOT_SER for p in io.sent))


class TestEvasionWithoutWaypoint(unittest.TestCase):
    """F-04: entering evasion never leaves the previous helm command latched with no route."""

    def _threat_east(self, om=None, cfg=None):
        st = _aboard_ready(_ship_state(240, 240, facing=6))          # bow West
        # an unfriendly player on the water 40 tiles East (seen directly, no Spyglass needed)
        st["world"]["mobiles"]["0x00009999"] = {"name": "Blackbeard", "x": 280, "y": 240, "z": -2,
                                                "graphic": 400, "notoriety": 6, "flags": 0x20}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, cfg, now=now, om=om)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        # under way East, stern first, toward the threat: the stale command the bug left latched
        runner.route = [(300, 240), (400, 240)]
        runner.route_goal = (400, 240)
        runner.helm.active_cmd = "[Backward"
        runner.helm.cmd_t = now[0]
        runner.om.evasion_route = lambda *a, **k: None
        return st, io, now, runner

    def test_no_waypoint_steers_directly_away_from_the_threat(self):
        st, io, now, runner = self._threat_east()
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(_cmds(io.sent), ["[Forward"])               # West, bow first: straight away
        self.assertEqual(runner.helm.active_cmd, "[Forward")
        self.assertLess(runner.route[-1][0], 240)
        self.assertEqual(runner.route[-1][1], 240)
        # and it keeps re-planning while there is no waypoint
        plans = []
        runner.om.evasion_route = lambda *a, **k: plans.append(1)
        now[0] += lf.EVADE_DIRECT_REPLAN_S + 0.1
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(plans, [1])
        self.assertNotIn("[Backward", _cmds(io.sent))

    def test_no_waypoint_and_land_every_way_out_stops_the_ship(self):
        grid = np.ones((120, 120), dtype=np.bool_)
        grid[:, :59] = False                                         # land from x 236 West
        st, io, now, runner = self._threat_east(om=ocean_nav.OceanMap.from_sailable(grid))
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(_cmds(io.sent), ["[Stop"])
        self.assertEqual(runner.helm.active_cmd, "[Stop")
        self.assertEqual(runner.route, [])

    def test_escape_legs_the_planner_gives_are_the_route_sailed(self):
        st, io, now, runner = self._threat_east()
        legs = [(242, 242), (200, 240), (100, 240)]
        runner.om.evasion_route = lambda *a, **k: list(legs)
        runner._plan_route = mock.Mock(side_effect=AssertionError("no route of our own to the legs' end"))
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(runner.route, legs)
        self.assertEqual(runner.helm.active_cmd, "[Forward")

    def test_dry_run_evasion_sends_nothing(self):
        st, io, now, runner = self._threat_east(cfg=lf.FishingConfig(dry_run=True))
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual(io.sent, [])


class TestAgentGate(unittest.TestCase):
    """F-05: the gate's break / budget wind the voyage down; a closed gate is never sent into."""

    def _sailing(self, cfg=None):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["gate"] = dict(GATE_OPEN)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, cfg, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        return st, io, now, runner

    def test_break_due_heads_for_the_dock_and_docks_for_good(self):
        st, io, now, runner = self._sailing()
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
            st["gate"].update(state="break_due", break_due_at=1798000000.0, break_starts_in_s=600.0)
            now[0] += lf.TICK_S
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertTrue(runner.want_dock_after_crate)
        self.assertFalse(runner.enroute_fish_ok)
        self.assertEqual(runner.wind_down, "break due")

        # the break is about to start by itself with us still under way: [Stop, then nothing
        self.assertNotEqual(runner.helm.active_cmd, "[Stop")
        st["gate"]["break_starts_in_s"] = 12.0
        n = len(io.sent)
        now[0] += lf.TICK_S
        self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertEqual(_cmds(io.sent[n:]), ["[Stop"])
        self.assertEqual(len(io.sent), n + 1)
        # the gate is closed for its break: nothing is sent into it (Link.act would block for minutes)
        st["gate"].update(state="break", blocked=True, reason="scheduled break until 12:00:00",
                          break_due_at=None, break_starts_in_s=None)
        for _ in range(5):
            now[0] += lf.TICK_S
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertEqual(len(io.sent), n + 1)
        # open again with the break taken: the wind-down it was for is over (R-12), the ship sails on
        st["gate"] = dict(GATE_OPEN)
        now[0] += lf.TICK_S
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertGreater(len(io.sent), n + 1)
        self.assertIsNone(runner.wind_down)
        self.assertFalse(runner.want_dock_after_crate)

    def test_daily_cap_near_winds_down_and_ends_as_daily_cap(self):
        st, io, now, runner = self._sailing()
        st["gate"]["daily_remaining_s"] = lf.GATE_CAP_MARGIN_S - 1
        st["world"]["mobiles"][f"0x{DM_SER:08X}"] = {"x": 246, "y": 240, "z": 0, "notoriety": 7, "name": "Dockmaster"}
        st["world"]["labels"][f"0x{DM_SER:08X}"] = "Test the dockmaster"
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 246, "y": 240}
        docked = []
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (242, 240))), \
                mock.patch.object(lf.boat_dock, "send_shipping_crate",
                                  lambda io_arg, **kw: {"ok": True, "message": "ok", "state": st}), \
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: docked.append(1) or {"ok": True}), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: None):
            res = _drive(runner, io, now, 6)
        self.assertEqual(res, "done")
        self.assertEqual(docked, [1])
        self.assertEqual(runner.end_reason, "daily_cap")
        self.assertEqual(lf.exit_code(runner.end_reason), 0)

    def test_gate_closed_for_good_ends_the_run_without_a_send(self):
        st, io, now, runner = self._sailing()
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        n = len(io.sent)
        st["gate"].update(state="budget_exhausted", blocked=True, reason="daily agent budget exhausted")
        now[0] += lf.TICK_S
        self.assertEqual(runner.step_once(st, [], now[0]), "stopped")
        self.assertEqual(len(io.sent), n)
        self.assertTrue(runner.end_reason.startswith("abort: agent gate closed"))
        self.assertEqual(lf.exit_code(runner.end_reason), 1)

    def test_ship_gone_over_the_users_pause_is_an_abort_not_a_sinking(self):
        st, io, now, runner = self._sailing()
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        n = len(io.sent)
        st["gate"].update(state="paused", blocked=True, reason="agent paused")
        st["world"]["boats"].clear()                      # the user docked the ship himself
        self.assertEqual(_drive(runner, io, now, 20), "sail")
        st["gate"] = dict(GATE_OPEN)
        self.assertEqual(_drive(runner, io, now, 20), "stopped")
        self.assertTrue(runner.end_reason.startswith("abort:"), runner.end_reason)
        self.assertNotEqual(runner.end_reason, "ship_sunk")
        self.assertEqual(len(io.sent), n)

    def test_abort_inside_run_returns_cleanly_with_stopped_intent_and_closed_job(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))

        class RefusingIO(ScriptedIO):
            def send(self, pkt):
                super().send(pkt)
                raise Abort(f"action 0x{pkt[0]:02X} refused: ERR agent killed")

        io = RefusingIO(st)
        now = [1000.0]
        intents = []
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner = _runner(io, now=now, mem=mem, intent_fn=lambda text, **kw: intents.append((text, kw["kind"])))
                out = io_mod.StringIO()
                with contextlib.redirect_stdout(out):
                    res = runner.run()                        # the handler's own [Stop is refused too
                    code = lf.exit_code(res["end_reason"])
                self.assertTrue(res["end_reason"].startswith("abort: action 0x"), res["end_reason"])
                self.assertEqual(intents[-1][1], "stopped")
                self.assertEqual(len(mem.episodes("fishing")), 1)
                self.assertEqual(code, 1)
                # task_wrap.post_end reads the failure off the log's ABORTED line
                self.assertIn("ABORTED: action 0x", tw.summary_line(out.getvalue().splitlines()))
            finally:
                mem.close()

    def test_abort_with_the_gate_closed_or_ashore_sends_no_stop(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["gate"] = dict(GATE_OPEN, state="paused", blocked=True, reason="agent paused")
        io = ScriptedIO(st)
        runner = _runner(io)
        runner.helm.active_cmd = "[Forward"
        runner._stop_after_abort()
        self.assertEqual(io.sent, [])
        # ashore after a failed launch: no "[Stop" said in town
        st["gate"] = dict(GATE_OPEN)
        st["world"]["boats"].clear()
        runner._stop_after_abort()
        self.assertEqual(io.sent, [])

    def test_exit_codes(self):
        with contextlib.redirect_stdout(io_mod.StringIO()):
            self.assertEqual([lf.exit_code(r) for r in ("dead", "stalled", "ship_sunk", "abort: x")], [1, 1, 1, 1])
            self.assertEqual([lf.exit_code(r) for r in ("done", "restock", "stopped", "break_due", "dry_run_ashore")],
                             [0, 0, 0, 0, 0])


class TestEventSink(unittest.TestCase):
    """F-06: no world event is lost in an inner wait, none is observed twice, staff speech keeps its own time."""

    STAFF_T = 1798681852.5

    def _staff_line(self):
        return {"ev": "speech_heard", "type": 0, "serial": 0x00000777, "name": "Owyn", "hue": 0x3B2,
                "text": "Are you there? Please respond.", "t": self.STAFF_T}

    def test_staff_line_arriving_during_the_bandage_wait_is_seen_by_the_staff_check(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["self"]["hits"] = 80                             # hurt: the sustain bandages and waits for its cursor
        io = ScriptedIO(st)
        now = [1000.0]

        def on_send(pkt):
            if pkt[0] == 0x06 and int.from_bytes(pkt[1:5], "big") == 0x40000011:    # the bandages
                io.next_events.append(self._staff_line())

        io.on_send = on_send
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner = _runner(io, now=now, mem=mem)
                runner.own_ship_serial = SHIP
                runner.phase = "sail"
                seen_t = []
                real = speech_guard.speaker
                with mock.patch.object(speech_guard, "speaker",
                                       side_effect=lambda w, ev, t=None: seen_t.append(t) or real(w, ev, t)):
                    s, evs = runner.io.poll()
                    self.assertEqual(runner.step_once(s, evs, now[0]), "sail")
                    self.assertEqual(io.next_events, [])             # the bandage wait's poll took the line
                    now[0] += lf.TICK_S
                    s, evs = runner.io.poll()
                    self.assertEqual(evs, [])
                    self.assertEqual(runner.step_once(s, evs, now[0]), "stopped")
                self.assertEqual(runner.end_reason, "staff_hold")
                self.assertIn(self.STAFF_T, seen_t)                  # the event's own epoch time, not the tick clock
                kinds = [r[0] for r in mem.con.execute("SELECT kind FROM junctures WHERE severity='urgent'")]
                self.assertEqual(sorted(kinds), ["gm_suspected", "staff_speech"])
                self.assertEqual(len(alerts.open_gm(mem)), 1)
                self.assertIsNotNone(tw.meta_get(mem, alerts.LAST_STAFF_KEY))     # alerts.post_gm's stamp
            finally:
                mem.close()

    def test_spot_cue_polled_inside_a_helper_reaches_the_tick_once(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.target_spot = (240, 230)
        cue = [{"ev": "speech_heard", "serial": ME, "type": 0, "text": "Something emerges from the water!"},
               {"ev": "mobile_death", "serial": 0x85ABBD, "name": "a sea serpent corpse"},
               {"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0,
                "text": "You have completely fished out that location."}]
        io.next_events = list(cue)
        # a boat_dock helper polls the runner's IO in its own wait loop and drops what it reads
        lf.boat_dock._open_container_wait(runner.io, HOLD, clock=runner.clock, sleep=runner.sleep)
        self.assertEqual(runner._spawned_spot_xy, (240, 230))
        self.assertEqual((runner.stats.kills, runner.stats.serpents_killed), (1, 1))
        self.assertTrue(runner.fisher.fished_out)
        # the same events handed in again (a helper's `events` list, the tick's own evs): nothing counted twice
        runner.observe_events(cue)
        runner.step_once(st, cue, now[0])
        self.assertEqual((runner.stats.kills, runner.stats.serpents_killed), (1, 1))


class TestShipUpkeep(unittest.TestCase):
    """F-09: starting aboard brings up hotbars and Hold; the Spyglass is kept up in every at-sea phase."""

    def test_start_aboard_opens_missing_hotbars_and_the_hold(self):
        st = _ship_state(240, 240, facing=2, hold_opened=False)
        st["world"]["gumps"] = []
        io = ScriptedIO(st)
        runner = _runner(io)
        runner._ensure_launched(st)
        self.assertEqual(_cmds(io.sent), ["[ShipHotbars", "[AbilitiesHotbar"])
        self.assertIn(actions.dclick(HOLD), io.sent)
        # hotbars up and the Hold open: nothing is sent again
        st2 = _aboard_ready(_ship_state(240, 240, facing=2))
        io2 = ScriptedIO(st2)
        _runner(io2)._ensure_launched(st2)
        self.assertEqual(io2.sent, [])

    def test_spyglass_reopened_while_fishing_and_hotbars_brought_back_with_backoff(self):
        st = _aboard_ready(_ship_state(240, 240, facing=0))
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "fish"
        runner.target_spot = (240, 232)
        runner._fish_deck_positioned = True
        self.assertEqual(runner.step_once(st, [], now[0]), "fish")
        self.assertIn(actions.dclick(0x40000100), io.sent)           # the Spyglass, outside `sail`
        # the hotbars close mid-voyage: brought back, not said every tick
        st["world"]["gumps"] = []
        st["world"]["items"].pop("0x40000100")
        st["world"]["items"].pop("0x40000101")
        n = len(io.sent)
        _drive(runner, io, now, 20, until=lambda: runner.phase != "fish")
        self.assertEqual(_cmds(io.sent[n:]).count("[ShipHotbars"), 1)

    def test_dry_run_upkeep_sends_nothing(self):
        st = _ship_state(240, 240, facing=2)
        st["world"]["gumps"] = []
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, lf.FishingConfig(dry_run=True), now=now)
        runner._ensure_launched(st)
        runner.phase = "sail"
        _drive(runner, io, now, 40)
        self.assertEqual(io.sent, [])


class TestDockPhase(unittest.TestCase):
    """F-12: must-dock reasons are re-read on the way and at the dock; the crate never blocks a Dock Ship."""

    def _at_dock(self, cfg=None, hold_items=10):
        st = _aboard_ready(_ship_state(240, 240, facing=2, hold_items=hold_items))
        st["world"]["mobiles"][f"0x{DM_SER:08X}"] = {"x": 246, "y": 240, "z": 0, "notoriety": 7, "name": "Dockmaster"}
        st["world"]["labels"][f"0x{DM_SER:08X}"] = "Test the dockmaster"
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, cfg, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "dock"
        runner.target_dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 246, "y": 240}
        return st, io, now, runner

    def _patched(self, crate, docked):
        return (mock.patch.object(lf.boat_dock, "send_shipping_crate", crate),
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: docked.append(1) or {"ok": True}),
                mock.patch.object(lf.home_mod, "for_character", lambda name: None))

    def _step(self, runner, st, now, crate, docked):
        p1, p2, p3 = self._patched(crate, docked)
        with p1, p2, p3:
            return runner.step_once(st, [], now[0])

    def test_crate_error_still_docks_when_we_must_dock(self):
        for outcome in ("raise", "no_gold"):
            st, io, now, runner = self._at_dock()
            runner.want_dock_after_crate = True
            docked, calls = [], []

            def crate(io_arg, **kw):
                calls.append(1)
                if outcome == "raise":
                    raise lf.boat_dock.DockError("no Shipping Crate confirmation from server")
                return {"ok": False, "no_gold": True}

            with tempfile.TemporaryDirectory() as td:
                mem = Memory(os.path.join(td, "test.db"))
                try:
                    runner.mem = mem
                    self.assertEqual(self._step(runner, st, now, crate, docked), "done", outcome)
                    self.assertEqual(mem.job_events("fishing"), [])
                finally:
                    mem.close()
            self.assertEqual((calls, docked), ([1], [1]), outcome)
            self.assertEqual(runner.stats.crates_sent, 0)
            self.assertEqual(runner.end_reason, "restock")

    def test_empty_hold_sends_no_crate_and_an_empty_reply_is_not_counted(self):
        # the Hold's own label says 0 items: the Dockmaster isn't asked
        st, io, now, runner = self._at_dock(hold_items=0)
        runner.want_dock_after_crate = True
        docked, calls = [], []
        self.assertEqual(self._step(runner, st, now, lambda io_arg, **kw: calls.append(1), docked), "done")
        self.assertEqual((calls, docked, runner.stats.crates_sent), ([], [1], 0))
        # the server's "nothing to transport" answer: not a crate either, and no reason to dock
        st, io, now, runner = self._at_dock()
        docked = []
        res = self._step(runner, st, now, lambda io_arg, **kw: {"ok": False, "empty": True}, docked)
        self.assertEqual((res, docked, runner.stats.crates_sent), ("sail", [], 0))

    def test_crate_that_keeps_failing_at_a_crate_only_stop_docks_instead_of_bouncing(self):
        st, io, now, runner = self._at_dock()
        st["world"]["items"]["0x40000300"] = {"graphic": fs.NET_GRAPHIC, "container": f"0x{HOLD:08X}", "hue": 1152,
                                              "amount": 8, "name": "special fishing net"}
        docked, calls = [], []

        def crate(io_arg, **kw):
            calls.append(now[0])
            raise lf.boat_dock.DockError("no Shipping Crate confirmation from server")

        p1, p2, p3 = self._patched(crate, docked)
        with p1, p2, p3:
            res = _drive(runner, io, now, 60)
        self.assertEqual((res, docked), ("done", [1]))
        self.assertEqual(len(calls), lf.CRATE_TRIES)
        self.assertGreaterEqual(calls[1] - calls[0], 2.0)            # not retried on the next tick
        self.assertEqual(runner.stats.crates_sent, 0)

    def test_must_dock_reason_arising_on_the_way_stops_enroute_fishing_and_docks(self):
        st, io, now, runner = self._at_dock()
        _move_ship(st, 200)                                           # 46 tiles out, a crate-only trip
        runner.phase = "to_dock"
        runner.route, runner.route_idx, runner.route_goal = [(242, 240)], 0, (242, 240)
        runner.enroute_fish_ok = True
        runner.want_dock_after_crate = False
        self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertTrue(runner.enroute_fish_ok)
        # cannon fire on the way: hull critical, the repair on cooldown
        st["world"]["tracking"]["arrow"] = {"x": 220, "y": 250, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        now[0] += lf.TICK_S
        with mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True):
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")      # not off to the en-route spot
        self.assertFalse(runner.enroute_fish_ok)
        self.assertTrue(runner.want_dock_after_crate)
        # at the dock: crate, then Dock Ship (not back out to sea)
        _move_ship(st, 240)
        docked = []
        p1, p2, p3 = self._patched(lambda io_arg, **kw: {"ok": True, "message": "ok", "state": st}, docked)
        with p1, p2, p3:
            now[0] += lf.TICK_S
            res = _drive(runner, io, now, 4)
        self.assertEqual((res, docked, runner.stats.crates_sent), ("done", [1], 1))

    def test_dry_run_dock_sends_and_counts_nothing(self):
        # V-13: with or without a Dock Ship to follow, a dry run ends where the real one unloads (it used to go
        # back out and come straight back, for ever)
        for must in (True, False):
            st, io, now, runner = self._at_dock(cfg=lf.FishingConfig(dry_run=True))
            runner.want_dock_after_crate = must
            calls = []
            self.assertEqual(self._step(runner, st, now, lambda io_arg, **kw: calls.append(1), calls), "done")
            self.assertEqual((io.sent, calls, runner.stats.crates_sent), ([], [], 0))
            self.assertEqual((runner.end_reason, lf.exit_code(runner.end_reason)), ("dry_run_dock", 0))

    def test_dock_ship_right_after_the_crate_keeps_the_dockmaster_gump_open(self):
        st, io, now, runner = self._at_dock()
        runner.want_dock_after_crate = True
        seen, docked = [], []

        def crate(io_arg, **kw):
            seen.append(kw.get("keep_open"))
            return {"ok": True, "message": "ok", "state": st}

        self.assertEqual(self._step(runner, st, now, crate, docked), "done")
        self.assertEqual((seen, docked), ([True], [1]))
        # a crate-and-continue stop closes it
        st, io, now, runner = self._at_dock()
        seen.clear()
        self.assertEqual(self._step(runner, st, now, crate, docked), "sail")
        self.assertEqual(seen, [False])

    def test_pack_still_at_its_weight_cap_after_unloading_docks_for_good(self):
        st, io, now, runner = self._at_dock()
        st["world"]["self"].update(weight=300, stats={"weight_max": 450})
        # heavy alone is no reason for a dock: only once an unload at sea has left it heavy
        self.assertEqual(runner._needs_bank(st["world"], ME, now[0])[0], False)
        runner._heavy_unloaded_t = now[0] - lf.HEAVY_SETTLE_S
        self.assertEqual(runner._needs_bank(st["world"], ME, now[0])[:2], (True, False))
        self.assertIn("backpack 300/450", runner._needs_bank(st["world"], ME, now[0])[2])
        st["world"]["self"]["weight"] = 249
        self.assertEqual(runner._needs_bank(st["world"], ME, now[0])[0], False)
        st["world"]["self"]["weight"] = 300
        docked = []
        res = self._step(runner, st, now, lambda io_arg, **kw: {"ok": True, "message": "ok", "state": st}, docked)
        self.assertEqual((res, docked, runner.end_reason), ("done", [1], "restock"))


def _war_mode_io(st: dict) -> ScriptedIO:
    """A fake whose war mode follows the client's 0x72 requests, as the server's echo does."""
    io = ScriptedIO(st)

    def on_send(pkt):
        if pkt[0] == 0x72:
            st["world"]["self"]["warmode"] = bool(pkt[1])

    io.on_send = on_send
    return io


class TestNamesAndLifts(unittest.TestCase):
    """F-07 / F-10: names are asked before nets are classed; a refused lift moves and marks nothing."""

    def test_unnamed_hued_nets_are_named_before_the_net_count_and_asked_once(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2, leather_nets=0))
        pk = f"0x{PACK:08X}"
        nets = [0x40000400 + i for i in range(8)]
        for ser in nets:                                 # as after a login: hued, single, not yet named
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 2419}
        io = ScriptedIO(st)
        now = [1000.0]
        queries = []

        def on_send(pkt):
            if pkt[0] == 0xFF:
                n = int.from_bytes(pkt[8:10], "big")
                asked = [int.from_bytes(pkt[10 + 4 * i:14 + 4 * i], "big") for i in range(n)]
                queries.append(asked)
                for ser in asked:
                    st["world"]["items"][f"0x{ser:08X}"]["name"] = "exceptional bronzehide fishing net"
                io.next_events.append({"ev": "names", "count": n,
                                       "entries": [{"serial": f"0x{s:08X}", "name": "exceptional bronzehide fishing net"}
                                                   for s in asked]})

        io.on_send = on_send
        runner = _runner(io, lf.FishingConfig(max_nets=8), now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", side_effect=AssertionError("no dock trip")):
            self.assertEqual(_drive(runner, io, now, 80), "sail")          # 20 s of ticks
        self.assertEqual(sorted(s for q in queries for s in q), nets)      # each asked about exactly once
        self.assertTrue(all(len(q) <= lf.dropoff_mod.NAME_BATCH for q in queries))
        self.assertEqual(queries[0], nets[:5])
        self.assertEqual(io.sent.count(actions.item_query(*nets[:5])), 1)   # the stock query, sent once

    def test_a_name_the_server_never_gives_is_not_asked_for_every_tick(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["items"]["0x40000400"] = {"graphic": fs.NET_GRAPHIC, "container": f"0x{PACK:08X}", "hue": 2419}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        _drive(runner, io, now, 120)
        self.assertEqual(sum(1 for p in io.sent if p[0] == 0xFF), 1)

    def _corpse_state(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        cser, gold = 0x78C2E55E, 0x40000500
        st["world"]["items"][f"0x{cser:08X}"] = {"graphic": 0x2006, "x": 241, "y": 241, "z": -2, "container": None,
                                                 "name": "a sea serpent corpse"}
        st["world"]["items"][f"0x{gold:08X}"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": f"0x{cser:08X}",
                                                 "amount": 40, "x": 50, "y": 60}
        st["world"]["containers"].append(f"0x{cser:08X}")
        return st, cser, gold

    def test_lift_refused_on_a_corpse_sends_no_drop_and_leaves_the_corpse_unlooted(self):
        st, cser, gold = self._corpse_state()
        io = ScriptedIO(st)
        now = [1000.0]

        def refuse(pkt):
            if pkt[0] == 0x07:
                io.next_events.append({"ev": "lift_reject", "reason": 5})

        io.on_send = refuse
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        self.assertEqual(runner._loot_nearby_corpses(st["world"], ME, (240, 240)), 0)
        lifts = [p for p in io.sent if p[0] == 0x07]
        self.assertEqual(len(lifts), combat.LIFT_TRIES)
        self.assertFalse(any(p[0] == 0x08 for p in io.sent))               # nothing in hand: no orphan drop
        self.assertNotIn(cser, runner.looted_corpses)
        self.assertNotIn(gold, runner.looted_items)
        self.assertEqual(runner.stats.corpses_looted, 0)
        # a later pass on which the server takes the lift finishes the corpse
        io.on_send = None
        io.sent.clear()
        self.assertEqual(runner._loot_nearby_corpses(st["world"], ME, (240, 240)), 1)
        self.assertEqual([p[0] for p in io.sent], [0x07, 0x08])
        self.assertIn(cser, runner.looted_corpses)
        self.assertIn(gold, runner.looted_items)

    def test_a_corpse_whose_lifts_keep_being_refused_is_left_after_a_few_passes(self):
        # one item and five (more than a tick's budget: R-01), outside a tick and inside one with its budget on
        for n_items in (1, 5):
            for in_tick in (False, True):
                st, cser, gold = self._corpse_state()
                for i in range(1, n_items):
                    st["world"]["items"][f"0x{gold + i:08X}"] = dict(st["world"]["items"][f"0x{gold:08X}"])
                io = ScriptedIO(st)
                now = [1000.0]
                io.on_send = lambda pkt: (io.next_events.append({"ev": "lift_reject", "reason": 1})
                                          if pkt[0] == 0x07 else None)
                runner = _runner(io, now=now)
                runner.own_ship_serial = SHIP
                passes = 0
                while cser not in runner.looted_corpses and passes < 40:
                    passes += 1
                    if in_tick:                             # as step_once sets a tick up
                        runner._in_tick, runner._tick_t0 = True, now[0]
                        runner._tick_lifts, runner._loot_cut = lf.LIFTS_PER_TICK, False
                        runner._loot_progress.clear()
                    n = sum(1 for p in io.sent if p[0] == 0x07)
                    runner._loot_nearby_corpses(st["world"], ME, (240, 240))
                    if in_tick:
                        self.assertLessEqual(sum(1 for p in io.sent if p[0] == 0x07) - n, lf.LIFTS_PER_TICK)
                    now[0] += lf.TICK_S
                what = (n_items, in_tick)
                self.assertIn(cser, runner.looted_corpses, what)
                # "not liftable": one lift a try, LIFT_FAILS_MAX tries an item, then it is left
                self.assertEqual(sum(1 for p in io.sent if p[0] == 0x07), n_items * lf.LIFT_FAILS_MAX, what)
                self.assertFalse(any(p[0] == 0x08 for p in io.sent), what)
                self.assertEqual(runner.stats.corpses_looted, 0, what)

    def test_hold_dump_keeps_a_refused_item_for_the_next_pass_and_paces_its_lifts(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        pk = f"0x{PACK:08X}"
        st["world"]["items"]["0x40000600"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": pk, "amount": 12}
        st["world"]["items"]["0x40000601"] = {"graphic": fs.GOLD_GRAPHIC, "container": pk, "amount": 300}
        io = ScriptedIO(st)
        now = [1000.0]
        lifted = []

        def on_send(pkt):
            if pkt[0] == 0x07:
                ser = int.from_bytes(pkt[1:5], "big")
                lifted.append((ser, now[0]))
                if ser == 0x40000601:
                    io.next_events.append({"ev": "lift_reject", "reason": 1})

        io.on_send = on_send
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner._organize_loot(st["world"], ME)
        self.assertEqual([s for s, _ in lifted], [0x40000600, 0x40000601])
        self.assertGreaterEqual(lifted[1][1] - lifted[0][1], lf.boat_dock.LIFT_GAP_S)
        drops = [int.from_bytes(p[1:5], "big") for p in io.sent if p[0] == 0x08]
        self.assertEqual(drops, [0x40000600])                               # the refused gold: no drop
        st["world"]["items"]["0x40000600"]["container"] = f"0x{HOLD:08X}"   # the server moved the doubloons
        for _ in range(lf.LIFT_FAILS_MAX + 2):
            runner._organize_loot(st["world"], ME)
        self.assertEqual(sum(1 for s, _ in lifted if s == 0x40000601), lf.LIFT_FAILS_MAX)

    def test_exotic_fish_go_to_the_hold_when_there_are_no_scissors(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["items"].pop("0x40000014")                              # the scissors
        fish_g = sorted(fs.EXOTIC_FISH_GRAPHICS)[0]
        st["world"]["items"]["0x40000700"] = {"graphic": fish_g, "container": f"0x{PACK:08X}", "name": "a barracuda"}
        io = ScriptedIO(st)
        runner = _runner(io)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner._organize_loot(st["world"], ME)
        self.assertIn(actions.lift(0x40000700, 1), io.sent)
        self.assertEqual(runner.stats.exotic_cut, 0)


class TestStockShapes(unittest.TestCase):
    """F-11 / F-16: clicks, cursors and war mode as the stock client sends them."""

    def test_castaway_click_is_the_stock_pair(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["mobiles"]["0x00810001"] = {"name": "Kelsey the castaway", "x": 244, "y": 240, "z": -5,
                                                "notoriety": 7}
        io = ScriptedIO(st)
        runner = _runner(io)
        ca = fs.find_castaway(st["world"], (240, 240), own_ship_serial=SHIP)
        runner._resolve_castaway_town(ca, st["world"])
        self.assertEqual(io.sent[:2], [actions.single_click(0x00810001), actions.status_request(0x00810001)])
        self.assertEqual(len(io.sent), 2)                                   # its name is known: no 0x98

    def test_exotic_fish_cut_targets_the_fish_as_the_client_knows_it(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        pk = f"0x{PACK:08X}"
        fish_g = sorted(fs.EXOTIC_FISH_GRAPHICS)[0]
        st["world"]["items"]["0x40000700"] = {"graphic": fish_g, "container": pk, "x": 44, "y": 65, "z": 0,
                                              "name": "a barracuda"}
        # one more in a bag the client never opened: not targeted
        st["world"]["items"]["0x40000710"] = {"graphic": 0x0E76, "container": pk, "name": "a bag"}
        st["world"]["items"]["0x40000711"] = {"graphic": fish_g, "container": "0x40000710", "x": 10, "y": 10,
                                              "name": "a barracuda"}
        st["world"]["target"] = {"active": False, "cursor_id": None, "cursor_type": None}
        io = ScriptedIO(st)
        now = [1000.0]
        cursor = [70]

        def on_send(pkt):
            if pkt == actions.dclick(0x40000014):                           # the scissors: their cursor comes up
                cursor[0] += 1
                st["world"]["target"] = {"active": True, "cursor_id": cursor[0], "cursor_type": 0}
            elif pkt[0] == 0x6C:
                st["world"]["target"] = {"active": False, "cursor_id": cursor[0], "cursor_type": 0}
                st["world"]["items"].pop(f"0x{int.from_bytes(pkt[7:11], 'big'):08X}", None)

        io.on_send = on_send
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner._organize_loot(st["world"], ME)
        targets = [p for p in io.sent if p[0] == 0x6C]
        self.assertEqual(targets, [actions.target_object(71, 0x40000700, 44, 65, 0, fish_g, 0)])
        self.assertEqual(runner.stats.exotic_cut, 1)

    def _hurt(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["self"].update(hits=80, body=400)
        st["world"]["target"] = {"active": False, "cursor_id": None, "cursor_type": None}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        return st, io, now, runner

    def test_bandage_answers_only_its_own_new_cursor_with_live_coordinates(self):
        st, io, now, runner = self._hurt()

        def on_send(pkt):
            if pkt == actions.dclick(0x40000011):                           # the bandages
                st["world"]["target"] = {"active": True, "cursor_id": 9, "cursor_type": 0}
                _move_ship(st, 243)                                         # the ship carried us on meanwhile

        io.on_send = on_send
        self.assertTrue(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
        self.assertEqual([p for p in io.sent if p[0] == 0x6C],
                         [actions.target_object(9, ME, 243, 240, -2, 400, 0)])
        self.assertFalse(runner.sustain.bandage_pending)
        self.assertGreater(runner.sustain.bandaging_until, now[0])          # applying: no second bandage

    def test_bandage_never_answers_a_cursor_that_was_already_up_or_a_harmful_one(self):
        for scenario in ("stale", "harmful"):
            st, io, now, runner = self._hurt()
            if scenario == "stale":
                st["world"]["target"] = {"active": True, "cursor_id": 5, "cursor_type": 0}   # up before the click
            else:
                io.on_send = lambda pkt: st["world"].__setitem__(
                    "target", {"active": True, "cursor_id": 9, "cursor_type": 1})
            self.assertTrue(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
            self.assertFalse(any(p[0] == 0x6C for p in io.sent), scenario)
            self.assertFalse(runner.sustain.bandage_pending, scenario)
            self.assertEqual(runner.sustain.bandaging_until, 0.0, scenario)  # no 12 s lock-out

    @staticmethod
    def _ship_gump(name: str) -> dict:
        """A captured ship gump (testdata/ship_gumps.json) as the state port gives it: open."""
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata", "ship_gumps.json"),
                  encoding="utf-8") as f:
            g = json.load(f)[name]
        return {"serial": g["serial"], "gump_id": g["gump_id"], "open": True, "layout": g["layout"],
                "lines": g["lines"]}

    def _hull_at_78(self, kit: str):
        st = _ship_state(240, 240, facing=2)
        st["world"]["gumps"] = [self._ship_gump("status_hull_78"), self._ship_gump("abilities_empty_repair_ready"),
                                self._ship_gump(kit)]
        io = ScriptedIO(st)
        now = [1000.0]
        return st, io, now, _runner(io, now=now)

    def test_hull_repair_is_pressed_on_the_real_kit_gump_and_holds_the_character_still(self):
        st, io, now, runner = self._hull_at_78("kit_ready")
        kit = st["world"]["gumps"][2]
        self.assertTrue(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
        self.assertEqual(io.sent, [actions.gump_reply(0x08198033, fc.GUMP_REPAIR_KIT, fc.REPAIR_BTN_HULL,
                                                      kit["layout"], kit["lines"])])
        self.assertEqual(runner.stats.repairs, 1)
        st["world"]["gumps"].pop()                          # the world model closes a gump on our own 0xB1
        # the repair is at work (it fails when he moves): no deck walk starts, the voyage's one clock says so
        io.link = mock.Mock(state=lambda: st)
        runner.io.poll()
        with mock.patch.object(lf, "Mover") as mover:
            self.assertEqual(runner._step_on_deck_toward((246, 240), max_steps=6), (240, 240))
            mover.assert_not_called()
            # nor is the kit pressed again while it works
            now[0] += 3.0
            self.assertFalse(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
            self.assertEqual(len(io.sent), 1)
            now[0] += fc.REPAIR_HOLD_S
            runner._step_on_deck_toward((246, 240), max_steps=1)
            mover.assert_called_once()

    def test_kit_gump_on_cooldown_is_closed_and_is_no_repair(self):
        st, io, now, runner = self._hull_at_78("kit_cooldown")
        kit = st["world"]["gumps"][2]
        self.assertTrue(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
        self.assertEqual(io.sent, [actions.gump_reply(0x081D8DFD, fc.GUMP_REPAIR_KIT, 0, kit["layout"], kit["lines"])])
        self.assertEqual(runner.stats.repairs, 0)
        self.assertFalse(runner._repair_at_work())                          # a stated cooldown holds no one still
        # no kit is opened again before the cooldown the gump stated is over
        st["world"]["gumps"].pop()
        now[0] += 5.0
        self.assertFalse(runner._run_sustain_and_repair(st["world"], ME, [], now[0]))
        self.assertEqual(len(io.sent), 1)


class TestFight(unittest.TestCase):
    """F-13: a fight that goes nowhere ends; war mode is left when it does (F-11)."""

    SERPENT = "0x0085ABBD"

    def _sailing_with_serpent(self, dist=13, cfg=None):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["mobiles"][self.SERPENT] = {"name": "a sea serpent", "x": 240 + dist, "y": 240, "z": -5,
                                                "graphic": 150, "notoriety": 3, "flags": 0x40, "hits": 100}
        io = _war_mode_io(st)
        now = [1000.0]
        runner = _runner(io, cfg, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "to_spot"
        runner.target_spot = (400, 240)                          # far from where the serpent is
        runner.route, runner.route_idx, runner.route_goal = [(392, 240)], 0, (392, 240)
        return st, io, now, runner

    def test_target_out_of_reach_for_the_timeout_is_left_and_the_phase_resumes(self):
        st, io, now, runner = self._sailing_with_serpent()
        self.assertEqual(runner.step_once(st, [], now[0]), "fight")
        self.assertIn(actions.attack(0x0085ABBD), io.sent)
        self.assertTrue(st["world"]["self"]["warmode"])
        self.assertIsNone(runner._spawned_spot_xy)               # not this spot's spawn: 147 tiles from it
        phases = []
        for _ in range(int((lf.FIGHT_STALL_S + 6) / lf.TICK_S)):
            now[0] += lf.TICK_S
            phases.append(runner.step_once(st, [], now[0]))
        self.assertEqual(phases[-1], "to_spot")
        self.assertEqual(phases[int((lf.FIGHT_STALL_S - 1) / lf.TICK_S)], "fight")
        self.assertIn(0x0085ABBD, runner._fight_ignore)
        self.assertFalse(st["world"]["self"]["warmode"])         # left as a player's own toggle
        self.assertEqual(io.sent.count(actions.war_mode(False)), 1)
        attacks = io.sent.count(actions.attack(0x0085ABBD))
        self.assertLessEqual(attacks, int(lf.FIGHT_STALL_S / 2.5) + 1)
        # under way again toward the spot, not another attack on it
        self.assertTrue(any(c != "[Stop" for c in _cmds(io.sent[-12:])), _cmds(io.sent[-12:]))
        n = len(io.sent)
        for _ in range(20):
            now[0] += lf.TICK_S
            runner.step_once(st, [], now[0])
        self.assertNotIn(actions.attack(0x0085ABBD), io.sent[n:])

    def test_a_fight_that_deals_damage_goes_on(self):
        st, io, now, runner = self._sailing_with_serpent(dist=6)
        res = "fight"
        for i in range(int((lf.FIGHT_STALL_S + 10) / lf.TICK_S)):
            if i % 20 == 0:
                st["world"]["mobiles"][self.SERPENT]["hits"] -= 5
            res = runner.step_once(st, [], now[0])
            now[0] += lf.TICK_S
        self.assertEqual(res, "fight")
        self.assertEqual(runner._fight_ignore, {})

    def test_a_fight_at_the_spot_marks_its_spawn(self):
        st, io, now, runner = self._sailing_with_serpent(dist=6)
        runner.phase = "fish"
        runner.target_spot = (250, 240)
        self.assertEqual(runner.step_once(st, [], now[0]), "fight")
        self.assertEqual(runner._spawned_spot_xy, (250, 240))

    def test_dry_run_fight_sends_nothing(self):
        st, io, now, runner = self._sailing_with_serpent(cfg=lf.FishingConfig(dry_run=True))
        self.assertEqual(_drive(runner, io, now, 8, until=lambda: runner.phase == "fight"), "fight")
        self.assertEqual(io.sent, [])


class TestCaptcha(unittest.TestCase):
    """F-15, V-07, L-3, L-4: while the real harvest captcha is pending nothing of the fishing is sent, what keeps
    ship and character alive is, and only the server's "Captcha successful." ends it."""

    HEAL, CURE, BANDAGE = 0x40000012, 0x40000013, 0x40000011
    OK = {"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0, "text": "Captcha successful."}

    def _only_survival(self, sent, *, bandage=False):
        """Every packet is `[Stop` (once at most), a potion or [Holylight (the bandage and its target only where
        allowed)."""
        allowed = {actions.dclick(self.HEAL), actions.dclick(self.CURE), actions.say_ascii("[Holylight")}
        if bandage:
            allowed.add(actions.dclick(self.BANDAGE))
        rest = [p for p in sent if p not in allowed and not (bandage and p[0] == 0x6C)]
        self.assertLessEqual(len(rest), 1, [p.hex() for p in rest])
        self.assertEqual(_cmds(rest), ["[Stop"] * len(rest))

    @staticmethod
    def _fixture() -> dict:
        import json
        with open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "testdata", "captcha_split.json"),
                  encoding="utf-8") as f:
            return json.load(f)

    def _fishing(self, mem):
        st = _aboard_ready(_ship_state(240, 240, facing=0))
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
        st["world"]["self"]["hits"] = 60                                    # hurt: the sustain would bandage
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now, mem=mem)
        runner.own_ship_serial = SHIP
        runner.phase = "fish"
        runner.target_spot = (240, 232)
        runner._fish_deck_positioned = True
        runner.last_spy_open_t = now[0]         # the Spyglass was opened on the way here
        return st, io, now, runner

    def _captcha_gump(self, serial="0x0000BEEF") -> dict:
        fx = self._fixture()
        return {"serial": serial, "gump_id": "0x00000001", "open": True, "layout": fx["layout"],
                "lines": fx["lines"]}

    def _answer(self, serial=0x0000BEEF) -> bytes:
        fx = self._fixture()
        return actions.gump_reply(serial, 1, fx["button"], fx["layout"], fx["lines"], texts={2: str(fx["answer"])})

    @staticmethod
    def _throws(sent) -> int:
        return sum(1 for p in sent if p[0] == 0x06 and int.from_bytes(p[1:5], "big") == SPOT_SER)

    def test_open_captcha_keeps_only_survival_going_and_resumes_on_the_servers_word(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner = self._fishing(mem)
                # the decoy every harvest opens (same words, a random gump id, no buttons) is not the captcha
                st["world"]["gumps"].append({"serial": "0x0000D0D0", "gump_id": "0x5A17C0DE", "open": True,
                                             "layout": "{ text 10 10 0 0 }", "lines": ["Captcha", "Guide"]})
                self.assertEqual(runner.step_once(st, [], now[0]), "fish")
                self.assertGreater(len(io.sent), 0)
                st["world"]["gumps"].append(self._captcha_gump())
                n = len(io.sent)
                for _ in range(200):                                        # 50 s with it open, at 60 hp
                    now[0] += lf.TICK_S
                    self.assertEqual(runner.step_once(st, [], now[0]), "fish")
                # human mode: heal potions go on, the bandage (a cursor in the user's client) and the net don't
                self._only_survival(io.sent[n:])
                self.assertGreaterEqual(io.sent[n:].count(actions.dclick(self.HEAL)), 2)
                rows = mem.con.execute("SELECT kind, severity, acked_t FROM junctures").fetchall()
                self.assertEqual([(k, s) for k, s, _ in rows], [("captcha", "urgent")])
                self.assertIsNone(rows[0][2])
                # answered in the client: the gump is gone, which is not the server's verdict (L-4)
                st["world"]["gumps"].pop()
                for _ in range(20):
                    now[0] += lf.TICK_S
                    runner.step_once(st, [], now[0])
                self.assertEqual(self._throws(io.sent[n:]), 0)
                self.assertIsNone(mem.con.execute("SELECT acked_t FROM junctures").fetchone()[0])
                # "Captcha successful.": the juncture acked, fishing goes on
                st["world"]["self"]["hits"] = 100
                now[0] += lf.TICK_S
                runner.step_once(st, [dict(self.OK)], now[0])
                for _ in range(8):
                    now[0] += lf.TICK_S
                    runner.step_once(st, [], now[0])
                self.assertGreater(self._throws(io.sent[n:]), 0)
                self.assertIsNotNone(mem.con.execute("SELECT acked_t FROM junctures").fetchone()[0])
                self.assertEqual(runner.captchas, 1)
            finally:
                mem.close()

    def test_captcha_mode_auto_answers_once_and_resumes_only_on_the_servers_word(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                mem.set_captcha_mode("auto")
                st, io, now, runner = self._fishing(mem)
                st["world"]["self"]["hits"] = 100
                st["world"]["gumps"].append(self._captcha_gump())
                answer = self._answer()

                def server(pkt):                            # the world model closes a gump on our own 0xB1
                    if pkt == answer:
                        st["world"]["gumps"].pop()

                io.on_send = server
                for _ in range(40):                         # 10 s: answered, the server slow to say so
                    runner.step_once(st, [], now[0])
                    now[0] += lf.TICK_S
                self.assertEqual(io.sent.count(answer), 1)
                self._only_survival([p for p in io.sent if p != answer])
                self.assertEqual(self._throws(io.sent), 0)                  # gump gone is not "solved"
                runner.step_once(st, [dict(self.OK)], now[0])
                for _ in range(8):
                    now[0] += lf.TICK_S
                    runner.step_once(st, [], now[0])
                self.assertGreater(self._throws(io.sent), 0)
                self.assertEqual(mem.con.execute("SELECT COUNT(*) FROM junctures").fetchone()[0], 0)
            finally:
                mem.close()

    def test_rejected_auto_answers_are_strikes_that_hand_the_captcha_to_the_human(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                mem.set_captcha_mode("auto")
                st, io, now, runner = self._fishing(mem)
                st["world"]["self"]["hits"] = 100
                st["world"]["gumps"].append(self._captcha_gump())
                answers = []

                def server(pkt):                            # every answer is wrong: closed, then a new captcha
                    if pkt[0] == 0xB1:
                        answers.append(int.from_bytes(pkt[3:7], "big"))
                        st["world"]["gumps"].pop()
                        st["world"]["gumps"].append(self._captcha_gump(f"0x0000BE{len(answers):02X}"))

                io.on_send = server
                with mock.patch.object(lf.alerts, "handoff"):
                    for _ in range(400):
                        runner.step_once(st, [], now[0])
                        now[0] += lf.TICK_S
                # one answer a gump, CAPTCHA_MAX_STRIKES rejections tolerated, then the human is asked
                self.assertEqual(len(answers), lf.CAPTCHA_MAX_STRIKES + 1)
                self.assertEqual(len(set(answers)), len(answers))
                self.assertEqual(runner._captcha["mode"], "human")
                self.assertEqual([k for k, in mem.con.execute("SELECT kind FROM junctures")], ["captcha"])
                self.assertEqual(self._throws(io.sent), 0)
            finally:
                mem.close()

    def test_auto_answer_the_server_never_answers_is_handed_to_the_human_not_ended_at_sea(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                mem.set_captcha_mode("auto")
                st, io, now, runner = self._fishing(mem)
                st["world"]["gumps"].append(self._captcha_gump())
                io.on_send = lambda pkt: st["world"]["gumps"].pop() if pkt[0] == 0xB1 else None
                with mock.patch.object(lf.alerts, "handoff") as beep:
                    res = _drive(runner, io, now, int((lf.CAPTCHA_REPLY_WAIT_S + 60) / lf.TICK_S))
                    self.assertEqual(res, "fish")                           # R-13: not ended after 12 s
                    self.assertTrue(beep.called)
                    self.assertEqual([(k, s) for k, s in mem.con.execute("SELECT kind, severity FROM junctures")],
                                     [("captcha", "urgent")])
                    self.assertEqual(sum(1 for p in io.sent if p[0] == 0xB1), 1)    # and not answered again
                    self._only_survival([p for p in io.sent if p[0] != 0xB1], bandage=True)
                    self.assertGreaterEqual(io.sent.count(actions.dclick(self.HEAL)), 2)    # 60 hp: potions go on
                    # the human rail's own limit still ends it
                    now[0] += lf.CAPTCHA_TIMEOUT_S
                    self.assertEqual(_drive(runner, io, now, 2), "stopped")
                self.assertTrue(runner.end_reason.startswith("abort: captcha"), runner.end_reason)
            finally:
                mem.close()

    def test_mode_switched_to_auto_while_a_human_captcha_waits_solves_the_open_one(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner = self._fishing(mem)
                st["world"]["self"]["hits"] = 100
                st["world"]["gumps"].append(self._captcha_gump())
                answer = self._answer()

                def server(pkt):
                    if pkt == answer:
                        st["world"]["gumps"].pop()
                        io.next_events.append(dict(self.OK))

                io.on_send = server
                with mock.patch.object(lf.alerts, "handoff"):
                    _drive(runner, io, now, 20)                             # 5 s in human mode
                    self.assertNotIn(answer, io.sent)
                    mem.set_captcha_mode("auto")                            # the viz header's toggle
                    _drive(runner, io, now, 80)
                self.assertEqual(io.sent.count(answer), 1)
                self.assertGreater(self._throws(io.sent), 0)                # solved: fishing again
                self.assertIsNotNone(mem.con.execute("SELECT acked_t FROM junctures").fetchone()[0])
                self.assertEqual(runner.end_reason, "done")
            finally:
                mem.close()

    def test_captcha_on_a_dock_run_with_a_hostile_player_near_evades_instead_of_stopping(self):
        st, io, now, runner = self._fishing(None)
        st["world"]["self"]["hits"] = 100
        st["world"]["items"].pop(f"0x{SPOT_SER:08X}")
        runner.phase, runner.target_spot = "to_dock", None
        runner.target_dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 240, "y": 140}
        runner.route, runner.route_idx, runner.route_goal = [(240, 144)], 0, (240, 144)
        # a red player 24 tiles astern: the dock run leads away from him, which only helps while we keep sailing
        st["world"]["mobiles"]["0x00007002"] = {"name": "Blackbeard", "x": 240, "y": 264, "z": -2, "graphic": 400,
                                                "notoriety": 6, "flags": 0x20}
        self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")       # no captcha: on to the dock
        self.assertNotEqual(runner.helm.active_cmd, "[Stop")
        st["world"]["gumps"].append(self._captcha_gump())
        with mock.patch.object(lf.alerts, "handoff"):
            now[0] += lf.TICK_S
            res = _drive(runner, io, now, 4)
        self.assertEqual(res, "evade")
        self.assertNotIn(runner.helm.active_cmd, (None, "[Stop"))
        self.assertNotIn("[Stop", _cmds(io.sent))

    def test_captcha_under_way_stops_the_ship_once_and_the_timeout_ends_the_run_stopped(self):
        st, io, now, runner = self._fishing(None)
        st["world"]["self"]["hits"] = 100
        st["world"]["items"].pop(f"0x{SPOT_SER:08X}")
        runner.phase, runner.target_spot = "sail", None
        with mock.patch.object(lf.alerts, "handoff"):
            _drive(runner, io, now, 8)
            self.assertNotIn(runner.helm.active_cmd, (None, "[Stop"))       # under way on its patrol
            st["world"]["gumps"].append(self._captcha_gump())
            n = len(io.sent)
            _drive(runner, io, now, 40)
            self.assertEqual(_cmds(io.sent[n:]), ["[Stop"])
            self.assertEqual(len(io.sent), n + 1)
            now[0] += lf.CAPTCHA_TIMEOUT_S
            self.assertEqual(runner.step_once(st, [], now[0]), "stopped")
        self.assertTrue(runner.end_reason.startswith("abort: captcha"))
        self.assertEqual(runner.helm.active_cmd, "[Stop")
        self.assertEqual(len(io.sent), n + 1)

    def test_attack_during_a_human_captcha_raises_one_urgent_juncture_and_no_fight(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner = self._fishing(mem)
                st["world"]["gumps"].append(self._captcha_gump())
                with mock.patch.object(lf.alerts, "handoff"):
                    runner.step_once(st, [], now[0])
                    st["world"]["mobiles"]["0x0085ABBD"] = {"name": "a sea serpent", "x": 243, "y": 240, "z": -5,
                                                            "graphic": 150, "notoriety": 3, "flags": 0x40,
                                                            "hits": 100}
                    for hits in (50, 40, 30):
                        st["world"]["self"]["hits"] = hits
                        for _ in range(20):
                            now[0] += lf.TICK_S
                            self.assertEqual(runner.step_once(st, [], now[0]), "fish")
                rows = mem.con.execute("SELECT kind, severity, summary FROM junctures ORDER BY id").fetchall()
                self.assertEqual([(k, s) for k, s, _ in rows], [("captcha", "urgent"), ("captcha", "urgent")])
                self.assertIn("attack", rows[1][2])
                self._only_survival(io.sent)
                self.assertFalse(any(p[0] in (0x05, 0x72) for p in io.sent))        # no attack, no war mode
                self.assertFalse(st["world"]["self"]["warmode"])
            finally:
                mem.close()

    def test_critical_hull_during_a_captcha_still_runs_for_the_dock(self):
        st, io, now, runner = self._fishing(None)
        st["world"]["self"]["hits"] = 100
        st["world"]["gumps"].append(self._captcha_gump())
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        with mock.patch.object(lf.alerts, "handoff"), \
                mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True), \
                mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
            res = _drive(runner, io, now, 12)
        self.assertEqual(res, "to_dock")
        self.assertTrue(any(c != "[Stop" for c in _cmds(io.sent)), _cmds(io.sent))
        self.assertEqual(self._throws(io.sent), 0)


class TestSuppliesAndEndings(unittest.TestCase):
    """F-14 and batch 1's own notes: no launch short of supplies; how a run's ending is reported."""

    def _ashore(self, **kw):
        st = _ship_state(240, 8, facing=2, **kw)
        st["world"]["boats"].clear()
        st["world"]["self"]["z"] = 0
        st["world"]["items"].pop(f"0x{HOLD:08X}")
        return st

    def test_short_supplies_at_home_post_out_of_supplies_and_do_not_launch(self):
        st = self._ashore(spyglasses=0)
        io = ScriptedIO(st)
        now = [1000.0]
        target = mock.Mock(dock={"name": "Test Dock", "x": 240, "y": 20}, method="walk", landing=None)
        launched = []
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner = _runner(io, now=now, mem=mem)
                with mock.patch.object(lf.boat_dock, "resolve_launch_dock", return_value=target), \
                        mock.patch.object(lf.home_mod, "for_character", lambda name: None), \
                        mock.patch.object(lf.boat_dock, "launch_ship", lambda *a, **k: launched.append(1)), \
                        contextlib.redirect_stdout(io_mod.StringIO()):
                    res = runner.run()
                    code = lf.exit_code(res["end_reason"])
                self.assertEqual(res["end_reason"], "out_of_supplies")
                self.assertEqual((launched, io.sent, code), ([], [], 1))
                rows = mem.con.execute("SELECT kind, summary FROM junctures").fetchall()
                self.assertEqual([k for k, _ in rows], ["out_of_supplies"])
                self.assertIn("spyglasses", rows[0][1])
                self.assertEqual([e["kind"] for e in mem.job_events("fishing")], ["out_of_supplies"])
            finally:
                mem.close()

    def test_scissors_are_a_supply_only_for_a_shift_that_cuts_exotic_fish(self):
        for cut, expect_launch in ((True, False), (False, True)):
            st = self._ashore()
            st["world"]["items"].pop("0x40000014")                          # no scissors
            io = ScriptedIO(st)
            target = mock.Mock(dock={"name": "Test Dock", "x": 240, "y": 8}, method="walk", landing=None)
            launched = []

            def launch(*a, **k):
                launched.append(1)
                raise lf.boat_dock.DockError("stop here")

            runner = _runner(io, lf.FishingConfig(cut_exotic=cut))
            with mock.patch.object(lf.boat_dock, "resolve_launch_dock", return_value=target), \
                    mock.patch.object(lf.home_mod, "for_character", lambda name: None), \
                    mock.patch.object(lf.home_mod, "library_rune", lambda h: None), \
                    mock.patch.object(lf.boat_dock, "launch_ship", launch), \
                    contextlib.redirect_stdout(io_mod.StringIO()):
                res = runner.run()
            self.assertEqual(bool(launched), expect_launch, cut)
            self.assertEqual(res["end_reason"] == "out_of_supplies", not expect_launch, cut)

    def test_keyboard_interrupt_is_a_stop_not_a_failure(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))

        class StopIO(ScriptedIO):
            polls = 0

            def poll(self):
                self.polls += 1
                if self.polls == 6:
                    raise KeyboardInterrupt
                return super().poll()

        io = StopIO(st)
        runner = _runner(io)
        with contextlib.redirect_stdout(io_mod.StringIO()) as out:
            res = runner.run()
            code = lf.exit_code(res["end_reason"])
        self.assertEqual((res["end_reason"], code), ("stopped", 0))
        self.assertNotIn("ABORTED", out.getvalue())
        self.assertEqual(_cmds(io.sent)[-1], "[Stop")

    def test_staff_hold_is_reported_as_a_failed_task(self):
        with contextlib.redirect_stdout(io_mod.StringIO()) as out:
            self.assertEqual(lf.exit_code("staff_hold"), 1)
        self.assertIn("ABORTED: staff_hold", out.getvalue())


def _ocean_with_pocket() -> ocean_nav.OceanMap:
    """The synthetic ocean with a land-locked pool at tiles (284..303, 228..247): water no route reaches."""
    grid = np.ones((120, 120), dtype=np.bool_)
    grid[:4, :] = False
    grid[-4:, :] = False
    grid[56:63, 70:77] = False          # a block of land, cells 70..76 x 56..62 ...
    grid[57:62, 71:76] = True           # ... hollowed out: the pool
    return ocean_nav.OceanMap.from_sailable(grid)


POOL_DOCK = {"id": "allied_pool", "name": "Pool Dock", "kind": "allied", "x": 294, "y": 238, "facet": 0}
OPEN_DOCK = {"id": "pub_open", "name": "Open Dock", "kind": "public", "x": 360, "y": 240, "facet": 0}


class TestNoBlindSailing(unittest.TestCase):
    """F-08: a dock or spot no route reaches is never sailed at in a straight line."""

    def _loaded(self, docks, mem=None):
        st = _aboard_ready(_ship_state(240, 240, facing=2, special_nets=8))
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, lf.FishingConfig(max_nets=8), now=now, om=_ocean_with_pocket(), mem=mem)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "sail"
        patch = mock.patch.object(lf.boat_dock.dockmasters_mod, "load_dockmasters", return_value=list(docks))
        return st, io, now, runner, patch

    def test_unreachable_best_dock_is_passed_over_for_the_next(self):
        st, io, now, runner, patch = self._loaded([POOL_DOCK, OPEN_DOCK])
        self.assertFalse(runner.om.reachable((240, 240), (294, 238)))     # nearer, and behind land
        with patch:
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertEqual(runner.target_dock["name"], "Open Dock")
        self.assertLess(ocean_nav.ocean_dist(runner.route[-1], (360, 240)), 14)
        self.assertGreater(len(runner.route), 1)                           # a planned way round, not one straight leg
        self.assertFalse(any(280 <= x <= 307 and 224 <= y <= 251 for x, y in runner.route), runner.route)

    def test_no_reachable_dock_stops_the_ship_and_posts_stuck_at_sea(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner, patch = self._loaded([POOL_DOCK], mem=mem)
                runner.helm.active_cmd = "[Forward"
                with patch:
                    self.assertEqual(runner.step_once(st, [], now[0]), "stopped")
                self.assertEqual(runner.end_reason, "stalled")
                self.assertEqual([c for c in _cmds(io.sent)], ["[Stop"])
                self.assertEqual(mem.con.execute("SELECT kind, severity FROM junctures").fetchall(),
                                 [("stuck_at_sea", "attention")])
                self.assertIsNone(runner.target_dock)
            finally:
                mem.close()

    def test_connected_dock_without_a_route_is_waited_for_then_the_run_ends_stuck(self):
        st, io, now, runner, patch = self._loaded([OPEN_DOCK])
        runner.helm.active_cmd = "[Forward"
        asked = []
        runner._plan_route = lambda pos, goal, hazards: asked.append(now[0]) and False
        with patch:
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")       # held, not ended, not sailed blind
            self.assertEqual(_cmds(io.sent), ["[Stop"])
            res = _drive(runner, io, now, int((lf.NO_DOCK_GRACE_S + 10) / lf.TICK_S))
        self.assertEqual((res, runner.end_reason), ("stopped", "stalled"))
        self.assertEqual([c for c in _cmds(io.sent) if c != "[Stop"], [])
        # asked again every few seconds, not every tick
        self.assertLessEqual(len(asked), int(lf.NO_DOCK_GRACE_S / lf.NO_DOCK_RETRY_S) + 2)
        self.assertGreaterEqual(len(asked), 3)

    def test_route_a_soft_zone_spent_the_budget_on_is_planned_round_the_hard_obstacles_only(self):
        st, io, now, runner, patch = self._loaded([OPEN_DOCK])
        real = runner.om.route
        calls = []

        def route(start, goal, *, hazards=(), **kw):
            calls.append((len(hazards), kw.get("min_clearance")))
            return None if any(not hz.hard for hz in hazards) else real(start, goal, hazards=hazards, **kw)

        runner.om.route = route
        soft = ocean_nav.Hazard(340, 240, radius=100.0, weight=140.0, hard=False, kind="player_recent")
        hard = ocean_nav.Hazard(300, 300, radius=5.0, weight=200.0, hard=True, kind="fishing_spot")
        self.assertTrue(runner._plan_route((240, 240), (360, 240), [soft, hard]))
        self.assertEqual(calls, [(2, 2), (1, 2)])                           # one retry, never a clearance-1 pass
        self.assertEqual(runner.route_goal, (360, 240))
        calls.clear()
        self.assertFalse(runner._plan_route((240, 240), (294, 238), [hard]))   # the pool: one call, no retry
        self.assertEqual(calls, [(1, 2)])

    def test_dock_that_became_unreachable_on_the_way_is_dropped_not_sailed_at(self):
        st, io, now, runner, patch = self._loaded([POOL_DOCK, OPEN_DOCK])
        runner.phase = "to_dock"
        runner.target_dock = dict(POOL_DOCK)
        runner.route, runner.route_idx, runner.route_goal = [], 0, (294, 238)
        with patch:
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
            self.assertEqual([c for c in _cmds(io.sent) if c != "[Stop"], [])   # no leg straight at the land
            now[0] += lf.TICK_S
            self.assertEqual(runner.step_once(st, [], now[0]), "to_dock")
        self.assertEqual(runner.target_dock["name"], "Open Dock")

    def test_arrow_on_a_spot_no_route_reaches_is_set_aside_at_once(self):
        st = _aboard_ready(_ship_state(240, 240, facing=2))
        st["world"]["tracking"]["arrow"] = {"x": 294, "y": 238, "z": -5, "text": "[Spyglass] A Fishing Spot"}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now, om=_ocean_with_pocket())
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        plans = []
        real = runner._plan_route
        runner._plan_route = lambda pos, goal, hazards: plans.append(goal) or real(pos, goal, hazards)
        self.assertEqual(_drive(runner, io, now, 12), "sail")
        self.assertIn((294, 238), runner.recent_spots)
        self.assertIsNone(runner.target_spot)
        pool = [g for g in plans if 280 <= g[0] <= 307 and 224 <= g[1] <= 251]
        self.assertEqual(len(pool), 1, plans)                               # planned for once, not every tick


class TestFriendlyShip(unittest.TestCase):
    """F-21: a friend's ship in view is a hull to steer round, not a warship to flee."""

    def _fishing_beside(self, passengers: dict):
        st = _aboard_ready(_ship_state(240, 240, facing=0))
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
        st["world"]["boats"]["0x76B69726"] = {"x": 258, "y": 240, "z": -5, "facing": 0, "moving": 0, "speed": 38,
                                              "passengers": list(passengers)}
        st["world"]["mobiles"].update(passengers)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "fish"
        runner.target_spot = (240, 232)
        runner._fish_deck_positioned = True
        return st, io, now, runner

    def test_friendly_player_ship_causes_no_evasion(self):
        ally = {"0x00007001": {"name": "Guildmate", "x": 258, "y": 241, "z": -2, "graphic": 400,
                               "notoriety": 2, "flags": 0x20}}
        st, io, now, runner = self._fishing_beside(ally)
        kinds = [h.kind for h in runner._in_view_ship_hazards(st["world"], SHIP)]
        self.assertEqual(kinds, ["ship_hull"])
        self.assertEqual(_drive(runner, io, now, 12), "fish")
        self.assertEqual(runner.target_spot, (240, 232))
        self.assertEqual(runner.recent_spots, [])
        self.assertEqual(runner.stats.player_evasions, 0)

    def test_npc_ship_and_a_ship_with_a_hostile_player_keep_the_danger_zone(self):
        st, io, now, runner = self._fishing_beside({})
        self.assertEqual(sorted(h.kind for h in runner._in_view_ship_hazards(st["world"], SHIP)),
                         ["npc_ship", "ship_hull"])
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")           # broke off, steering clear
        self.assertIsNone(runner.target_spot)
        mixed = {"0x00007001": {"name": "Guildmate", "x": 258, "y": 241, "z": -2, "graphic": 400,
                                "notoriety": 2, "flags": 0x20},
                 "0x00007002": {"name": "Blackbeard", "x": 258, "y": 239, "z": -2, "graphic": 400,
                                "notoriety": 6, "flags": 0x20}}
        st, io, now, runner = self._fishing_beside(mixed)
        self.assertIn("npc_ship", [h.kind for h in runner._in_view_ship_hazards(st["world"], SHIP)])


def _server_moves(io: ScriptedIO, st: dict, weights: dict | None = None, log: list | None = None):
    """A server for drag-drops: a drop (0x08) into a container puts the item there, and takes its weight off the
    character when `weights` has one. `log` gets (packet id, serial) of every lift and drop."""
    def on_send(pkt):
        if pkt[0] not in (0x07, 0x08):
            return
        ser = int.from_bytes(pkt[1:5], "big")
        if log is not None:
            log.append((pkt[0], ser))
        if pkt[0] == 0x08:
            it = st["world"]["items"].get(f"0x{ser:08X}")
            if it is not None:
                it["container"] = f"0x{int.from_bytes(pkt[-4:], 'big'):08X}"
            if weights and ser in weights:
                st["world"]["self"]["weight"] -= weights.pop(ser)

    io.on_send = on_send
    return on_send


def _ashore_state(**kw) -> dict:
    """On the shore at (240, 8) with the voyage's kit and no ship."""
    st = _ship_state(240, 8, facing=2, **kw)
    st["world"]["boats"].clear()
    st["world"]["self"]["z"] = 0
    st["world"]["items"].pop(f"0x{HOLD:08X}")
    return st


def _fishing_at_spot(now=None, **kw):
    """Stopped at a Fishing Spot 8 tiles north, in `fish`, the Spyglass already up."""
    st = _ship_state(240, 240, facing=0)
    st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
    io = ScriptedIO(st)
    now = now if now is not None else [1000.0]
    runner = _runner(io, now=now, **kw)
    runner.own_ship_serial = SHIP
    runner.hold_serial = HOLD
    runner.phase = "fish"
    runner.target_spot = (240, 232)
    runner._fish_deck_positioned = True
    runner.fish_entered_t = now[0]
    runner.last_spy_open_t = now[0]
    return st, io, now, runner


def _throws(sent) -> int:
    return sum(1 for p in sent if p[0] == 0x06 and int.from_bytes(p[1:5], "big") == SPOT_SER)


class TestOwnShipAtLaunch(unittest.TestCase):
    """V-01, V-11 and the unopened pack: what happens ashore, before the ship is ours."""

    TARGET = dict(dock={"name": "Test Dock", "x": 240, "y": 8}, method="walk", landing=None)

    def _launch_patches(self, launch, startup=None):
        return (mock.patch.object(lf.boat_dock, "resolve_launch_dock", return_value=mock.Mock(**self.TARGET)),
                mock.patch.object(lf.home_mod, "for_character", lambda name: None),
                mock.patch.object(lf.home_mod, "library_rune", lambda h: None),
                mock.patch.object(lf.boat_dock, "launch_ship", launch),
                mock.patch.object(lf.boat_dock, "startup_ship", startup or (lambda *a, **k: None)))

    def test_another_ship_at_the_launch_dock_is_never_taken_for_ours(self):
        st = _ashore_state()
        other = "0x74C17104"                               # a guildmate's ship, 6 tiles from where we wait
        st["world"]["items"][other] = {"graphic": 0x0010, "x": 244, "y": 18, "z": -5, "data_type": 2,
                                       "container": None}
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)

        def launch(io_arg, name, *, on_wait=None, **kw):
            on_wait(120.0, st, [])                         # the launch cooldown's callback reads the state
            self.assertIsNone(runner.own_ship_serial)
            w = st["world"]
            w["items"].pop(other)                          # it sails off; ours is placed, we stand on its deck
            w["items"][f"0x{SHIP:08X}"] = {"graphic": 0x0011, "x": 240, "y": 20, "z": -5, "data_type": 2,
                                           "container": None}
            w["items"][f"0x{HOLD:08X}"] = {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": 242, "y": 20, "z": -5,
                                           "name": "ship's hold"}
            w["self"].update(x=240, y=20, z=-2)
            st["movement"]["pos"] = [240, 20, -2, 2]
            return {"state": st}

        p = self._launch_patches(launch, lambda io_arg, **kw: {"hold": HOLD, "state": st})
        with p[0], p[1], p[2], p[3], p[4]:
            runner._ensure_launched(st)
        runner.phase = "sail"
        # no 0xF6 has carried us yet (the ship has not moved): the voyage starts all the same
        res = _drive(runner, io, now, 12)
        self.assertEqual((res, runner.end_reason), ("sail", "done"))
        self.assertEqual(runner.own_ship_serial, SHIP)
        self.assertTrue(any(c != "[Stop" for c in _cmds(io.sent)), _cmds(io.sent))
        # the first 0xF6 that carries us confirms it
        st["world"]["boats"][f"0x{SHIP:08X}"] = {"facing": 2, "moving": 2, "speed": 16, "x": 241, "y": 20, "z": -5,
                                                 "passengers": [f"0x{ME:08X}", f"0x{HOLD:08X}"]}
        self.assertEqual(_drive(runner, io, now, 2), "sail")
        self.assertTrue(runner._ship_confirmed)

    def test_break_due_or_budget_nearly_spent_before_the_launch_ends_the_run_ashore(self):
        for gate, reason in ((dict(state="break_due", break_due_at=1798000000.0, break_starts_in_s=600.0), "break_due"),
                             (dict(daily_remaining_s=lf.GATE_CAP_MARGIN_S - 1), "daily_cap")):
            st = _ashore_state()
            st["gate"] = dict(GATE_OPEN, **gate)
            io = ScriptedIO(st)
            launched = []
            runner = _runner(io)
            p = self._launch_patches(lambda *a, **k: launched.append(1))
            with p[0], p[1], p[2], p[3], p[4], contextlib.redirect_stdout(io_mod.StringIO()):
                res = runner.run()
                code = lf.exit_code(res["end_reason"])
            self.assertEqual((res["end_reason"], launched, io.sent, code), (reason, [], [], 0))

    def test_gate_closing_between_the_steps_ashore_is_seen_before_the_launch(self):
        st = _ashore_state()
        st["gate"] = dict(GATE_OPEN)
        io = ScriptedIO(st)
        runner = _runner(io)
        self.assertIs(runner._ashore_guard(), st)
        st["gate"].update(state="break_due", break_due_at=1798000000.0, break_starts_in_s=600.0)
        with self.assertRaises(lf.EndAshore) as cm:
            runner._ashore_guard()
        self.assertEqual(cm.exception.reason, "break_due")
        st["gate"] = dict(GATE_OPEN, state="killed", blocked=True, reason="agent killed")
        with self.assertRaises(Abort):
            runner._ashore_guard()

    def test_backpack_never_opened_this_session_is_opened_not_read_as_empty(self):
        st = _ashore_state()
        pk = f"0x{PACK:08X}"
        w = st["world"]
        inside = {k: it for k, it in w["items"].items() if it.get("container") == pk}
        for k in inside:
            w["items"].pop(k)                               # the server sends a pack's contents when it is opened
        io = ScriptedIO(st)

        def server(pkt):
            if pkt == actions.dclick(PACK):
                w["items"].update(inside)
                w["containers"].append(pk)

        io.on_send = server
        launched = []

        def launch(*a, **k):
            launched.append(1)
            raise lf.boat_dock.DockError("stop here")

        runner = _runner(io)
        p = self._launch_patches(launch)
        with p[0], p[1], p[2], p[3], p[4], contextlib.redirect_stdout(io_mod.StringIO()):
            res = runner.run()
        self.assertEqual(io.sent.count(actions.dclick(PACK)), 1)
        self.assertEqual(launched, [1])
        self.assertNotEqual(res["end_reason"], "out_of_supplies")


class TestHeavyPack(unittest.TestCase):
    """V-02 / L-1: a pack near its weight cap is unloaded at sea first; a dock only when that did not help."""

    FISH = [0x40000800 + i for i in range(4)]

    def _heavy(self, fish=True):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["self"].update(weight=300, stats={"weight_max": 450})
        if fish:
            for ser in self.FISH:
                st["world"]["items"][f"0x{ser:08X}"] = {"graphic": 0x09CC, "container": f"0x{PACK:08X}",
                                                        "name": "a fish"}
        return st, io, now, runner

    def test_heavy_fish_mid_spot_go_to_the_hold_and_the_spot_is_kept(self):
        st, io, now, runner = self._heavy()
        _server_moves(io, st, weights={ser: 40 for ser in self.FISH})
        phases = set()
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", side_effect=AssertionError("no dock trip")):
            for _ in range(60):
                s, evs = runner.io.poll()
                phases.add(runner.step_once(s, evs, now[0]))
                now[0] += lf.TICK_S
        self.assertEqual(phases, {"fish"})
        self.assertEqual(runner.target_spot, (240, 232))
        self.assertEqual(st["world"]["self"]["weight"], 140)
        self.assertTrue(all(st["world"]["items"][f"0x{ser:08X}"]["container"] == f"0x{HOLD:08X}"
                            for ser in self.FISH))
        self.assertGreater(_throws(io.sent), 0)                             # and the fishing went on

    def test_pack_still_heavy_after_the_unload_heads_for_a_dock(self):
        st, io, now, runner = self._heavy(fish=False)                       # nothing in it the Hold takes
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
            self.assertEqual(runner.step_once(st, [], now[0]), "fish")      # looked at first, not left at once
            res = _drive(runner, io, now, int((lf.HEAVY_SETTLE_S + 2) / lf.TICK_S),
                         until=lambda: runner.phase == "to_dock")
        self.assertEqual(res, "to_dock")


class TestFightBounds(unittest.TestCase):
    """V-03: a fight's stall timer is each monster's own, and a fight never starves the dock checks."""

    A, B = "0x0085ABBD", "0x0085ABBE"

    def _two_serpents(self):
        st = _ship_state(240, 240, facing=2)
        for key, (x, y) in ((self.A, (253, 240)), (self.B, (240, 254))):
            st["world"]["mobiles"][key] = {"name": "a sea serpent", "x": x, "y": y, "z": -5, "graphic": 150,
                                           "notoriety": 3, "flags": 0x40, "hits": 100}
        io = _war_mode_io(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "to_spot"
        runner.target_spot = (400, 240)
        runner.route, runner.route_idx, runner.route_goal = [(392, 240)], 0, (392, 240)
        return st, io, now, runner

    def test_two_out_of_reach_monsters_taking_turns_as_target_are_both_left(self):
        st, io, now, runner = self._two_serpents()
        targets = set()
        for i in range(int(90 / lf.TICK_S)):
            # every 10 s the nearer one changes, as they wander
            near_a = (i * lf.TICK_S) % 20 < 10
            st["world"]["mobiles"][self.A]["x"] = 253 if near_a else 255
            st["world"]["mobiles"][self.B]["y"] = 254 if near_a else 252
            res = runner.step_once(st, [], now[0])
            if runner.last_attack_serial is not None:
                targets.add(runner.last_attack_serial)
            if len(runner._fight_ignore) == 2:
                break
            now[0] += lf.TICK_S
        self.assertEqual(targets, {0x0085ABBD, 0x0085ABBE})                 # both were the target in turn
        self.assertEqual(res, "to_spot")                                    # the leg the fight interrupted
        self.assertLessEqual(now[0] - 1000.0, 2 * lf.FIGHT_STALL_S + 1)     # each after its own 20 s, not never
        self.assertEqual(set(runner._fight_ignore), {0x0085ABBD, 0x0085ABBE})
        self.assertLessEqual(sum(1 for p in io.sent if p[0] == 0x05), 2 * (int(lf.FIGHT_STALL_S / 2.5) + 2))

    def test_a_reason_to_dock_takes_over_from_a_fight_with_a_monster_off_the_ship(self):
        st, io, now, runner = self._two_serpents()
        st["world"]["mobiles"].pop(self.B)
        st["world"]["mobiles"][self.A]["x"] = 246
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 300}
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 300))):
            for i in range(40):                             # a fight that deals damage goes on ...
                if i % 8 == 0:
                    st["world"]["mobiles"][self.A]["hits"] -= 2
                self.assertEqual(runner.step_once(st, [], now[0]), "fight")
                now[0] += lf.TICK_S
            n = len(io.sent)
            with mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True):
                for i in range(12):                         # ... until the hull is critical: off to the dock
                    if i % 8 == 0:
                        st["world"]["mobiles"][self.A]["hits"] -= 2
                    res = runner.step_once(st, [], now[0])
                    now[0] += lf.TICK_S
        self.assertEqual(res, "to_dock")
        self.assertTrue(runner.want_dock_after_crate)
        self.assertNotIn(actions.attack(0x0085ABBD), io.sent[n:])
        self.assertTrue(any(c != "[Stop" for c in _cmds(io.sent[n:])), _cmds(io.sent[n:]))


THEIR_HOLD = 0x74C17108


class TestOwnHold(unittest.TestCase):
    """R-02: the Hold is the one on our ship, whatever hatch lies nearest the character."""

    def _two_ships(self, st, ours_hatch=True):
        """Our ship facing North at (240, 24) with us on its stern deck (0, +3), its hatch at the bow (0, -4); a
        neighbour alongside, 5 tiles over and facing South, whose hatch is the nearer one to the character."""
        w = st["world"]
        w["items"][f"0x{SHIP:08X}"] = {"graphic": 0x0010, "x": 240, "y": 24, "z": -5, "data_type": 2,
                                       "container": None}
        if ours_hatch:
            w["items"][f"0x{HOLD:08X}"] = {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": 240, "y": 20, "z": -5,
                                           "name": "ship's hold"}
        w["items"]["0x74C17104"] = {"graphic": 0x0012, "x": 245, "y": 24, "z": -5, "data_type": 2,
                                    "container": None}
        w["items"][f"0x{THEIR_HOLD:08X}"] = {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": 245, "y": 28, "z": -5,
                                             "name": "ship's hold"}
        w["self"].update(x=240, y=27, z=-2)
        st["movement"]["pos"] = [240, 27, -2, 0]

    def test_launch_beside_a_moored_ship_keeps_our_own_hold(self):
        st = _ashore_state()
        st["world"]["containers"] = []
        io = ScriptedIO(st)

        def server(pkt):                                    # a Hold opens when it is double-clicked
            for hold in (HOLD, THEIR_HOLD):
                if pkt == actions.dclick(hold):
                    st["world"]["containers"].append(f"0x{hold:08X}")

        io.on_send = server
        now = [1000.0]
        runner = _runner(io, now=now)

        def launch(io_arg, name, **kw):
            self._two_ships(st)
            return {"state": st}

        target = dict(dock={"name": "Test Dock", "x": 240, "y": 8}, method="walk", landing=None)
        with mock.patch.object(lf.boat_dock, "resolve_launch_dock", return_value=mock.Mock(**target)), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: None), \
                mock.patch.object(lf.home_mod, "library_rune", lambda h: None), \
                mock.patch.object(lf.boat_dock, "launch_ship", launch):
            runner._ensure_launched(st)                     # the real boat_dock.startup_ship
        self.assertEqual(runner.hold_serial, HOLD)
        self.assertIn(actions.dclick(HOLD), io.sent)
        # at sea, the neighbour long out of view: the loot goes to our Hold
        w = st["world"]
        w["items"].pop("0x74C17104")
        w["items"].pop(f"0x{THEIR_HOLD:08X}")
        w["boats"][f"0x{SHIP:08X}"] = {"facing": 0, "moving": 0, "speed": 0, "x": 240, "y": 24, "z": -5,
                                       "passengers": [f"0x{ME:08X}", f"0x{HOLD:08X}"]}
        w["items"]["0x40000600"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": f"0x{PACK:08X}", "amount": 12}
        st["world"]["self"].update(x=240, y=22)
        st["movement"]["pos"] = [240, 22, -2, 0]
        runner._me_and_boat(st)
        runner._organize_loot(w, ME)
        dests = {int.from_bytes(p[-4:], "big") for p in io.sent if p[0] == 0x08}
        self.assertEqual(dests, {HOLD})

    def test_neighbours_hatch_is_never_guessed_and_the_first_0xf6_names_our_hold(self):
        st = _ship_state(240, 24, facing=0)
        w = st["world"]
        boat = w["boats"].pop(f"0x{SHIP:08X}")              # aboard a ship that has not moved in view
        w["items"].pop(f"0x{HOLD:08X}")
        self._two_ships(st, ours_hatch=False)               # our own hatch not in view yet: only theirs is
        io = ScriptedIO(st)
        runner = _runner(io)
        runner._me_and_boat(st)
        self.assertEqual(runner.own_ship_serial, SHIP)
        self.assertIsNone(runner.hold_serial)               # the only hatch about is not on our ship: no guess
        # the first 0xF6 carries us and our Hold
        w["items"][f"0x{HOLD:08X}"] = {"graphic": fs.HOLD_HATCH_GRAPHIC, "x": 240, "y": 20, "z": -5,
                                       "name": "ship's hold"}
        boat.update(x=240, y=24, facing=0, passengers=[f"0x{ME:08X}", f"0x{HOLD:08X}"])
        w["boats"][f"0x{SHIP:08X}"] = boat
        runner._me_and_boat(st)
        self.assertTrue(runner._ship_confirmed)
        self.assertEqual(runner.hold_serial, HOLD)


class TestHoldOpenedOnlyWhenStopped(unittest.TestCase):
    """N4-7: our Hold, found late and never opened, is opened on a tick the ship lies stopped, not under way."""

    def test_unopened_hold_waits_for_a_stop(self):
        st = _ship_state(240, 240, facing=2, hold_opened=False)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        longest = 0.0
        for _ in range(40):                                  # 10 s under way on patrol
            s, evs = runner.io.poll()
            t0 = now[0]
            self.assertEqual(runner.step_once(s, evs, now[0]), "sail")
            longest = max(longest, now[0] - t0)
            now[0] += lf.TICK_S
        self.assertNotIn(runner.helm.active_cmd, (None, "[Stop"))
        self.assertNotIn(actions.dclick(HOLD), io.sent)
        self.assertLess(longest, 0.5)                        # no tick spent waiting on the hatch
        # stopped at a spot: now it is opened, once
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
        runner.phase, runner.target_spot = "fish", (240, 232)
        runner._fish_deck_positioned = True
        io.on_send = lambda pkt: st["world"]["containers"].append(f"0x{HOLD:08X}") if pkt == actions.dclick(HOLD) else None
        _drive(runner, io, now, 40)
        self.assertEqual(io.sent.count(actions.dclick(HOLD)), 1)
        i_stop = max(i for i, p in enumerate(io.sent) if p == actions.say_ascii("[Stop"))
        self.assertLess(i_stop, io.sent.index(actions.dclick(HOLD)))


class TestStoppedTask(unittest.TestCase):
    def test_a_runner_out_before_the_wrapper_polls_the_stop_is_still_reported_as_stopped(self):
        # live 20261231: five of eight `ctl stop`s of this runner were posted as task_done
        with tempfile.TemporaryDirectory() as td:
            db, script = os.path.join(td, "t.db"), os.path.join(td, "runner.py")
            Memory(db).close()
            for asked in (True, False):
                with open(script, "w", encoding="utf-8") as f:       # the stop comes and the runner obeys at once
                    f.write(f"import sys\nsys.path.insert(0, {os.path.dirname(os.path.abspath(lf.__file__))!r})\n"
                            "import task_wrap as tw\nfrom memory import Memory\n"
                            f"m = Memory({db!r})\n" + ("tw.meta_set(m, tw.stop_key('t-1'), '1')\n" if asked else "")
                            + "m.close()\n")
                spec = {"db": db, "task_id": "t-1", "task": "fishing", "script": script, "args": [],
                        "log": os.path.join(td, "t.log")}
                with mock.patch.object(tw, "POLL_S", 4.0):
                    self.assertEqual(tw.run(spec), 0)
                mem = Memory(db)
                try:
                    kind, data = mem.con.execute("SELECT kind, data FROM junctures ORDER BY id DESC LIMIT 1").fetchone()
                    self.assertIsNone(tw.meta_get(mem, tw.stop_key("t-1")))
                finally:
                    mem.close()
                self.assertEqual((kind, '"stopped": true' in data),
                                 ("task_failed", True) if asked else ("task_done", False))


class TestHoldLostOverTheWrap(unittest.TestCase):
    """Live 20261231 23:20:30 and 23:22:36: crossing the ocean wrap, the character's move reached the world model
    before his ship's: the ship, its Hold and all in it were dropped, and the ship came back with no contents."""

    def _with_nets(self):
        st = _ship_state(240, 240, facing=2, hold_items=5)
        hk = f"0x{HOLD:08X}"
        nets = {"graphic": fs.NET_GRAPHIC, "container": hk, "amount": 8, "name": "special fishing net : 8"}
        st["world"]["items"]["0x40000901"] = nets
        now = [1000.0]
        io = ScriptedIO(st)
        runner = _runner(io, now=now)
        runner.own_ship_serial, runner.hold_serial = SHIP, HOLD
        runner.last_spy_open_t = now[0]

        def lose():
            lost = {k: it for k, it in st["world"]["items"].items() if it.get("container") == hk}
            for k in lost:
                del st["world"]["items"][k]
            st["world"]["containers"].remove(hk)
            return lost

        return st, io, now, runner, lose

    def test_the_bank_trigger_outlives_the_loss(self):
        st, io, now, runner, lose = self._with_nets()
        runner._note_hold(st["world"], ME)
        self.assertEqual(runner._needs_bank(st["world"], ME, now[0]), (True, False, "8 special nets (>= 8)"))
        lose()
        runner._note_hold(st["world"], ME)
        self.assertEqual(runner._needs_bank(st["world"], ME, now[0]), (True, False, "8 special nets (>= 8)"))
        runner._crate_left(ME)                                # shipped: nothing is remembered of them
        self.assertFalse(runner._needs_bank(st["world"], ME, now[0])[0])

    def test_the_hold_is_opened_again_at_the_next_spot_each_time_it_is_lost(self):
        st, io, now, runner, lose = self._with_nets()
        st["world"]["items"]["0x40000901"]["amount"] = 2
        st["world"]["items"][f"0x{SPOT_SER:08X}"] = {"graphic": 0x683E, "x": 240, "y": 232, "z": -5}
        runner.phase, runner.target_spot, runner._fish_deck_positioned = "fish", (240, 232), True
        lost = {}

        def reopen(pkt):
            if pkt == actions.dclick(HOLD):
                st["world"]["items"].update(lost)
                st["world"]["containers"].append(f"0x{HOLD:08X}")

        io.on_send = reopen
        for times in (1, 2):
            _drive(runner, io, now, 4)
            lost.update(lose())
            _drive(runner, io, now, 40)
            self.assertEqual(io.sent.count(actions.dclick(HOLD)), times)
        self.assertEqual(runner.stats.special_nets_looted, 0)

    def test_a_stack_coming_back_with_one_net_dropped_on_it_counts_one(self):
        st, io, now, runner, lose = self._with_nets()
        pk, hk = f"0x{PACK:08X}", f"0x{HOLD:08X}"
        runner._track_special_nets_delta(st["world"], ME)
        lose()
        runner._track_special_nets_delta(st["world"], ME)
        st["world"]["items"]["0x40000902"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "amount": 1,
                                               "name": "special fishing net"}
        runner._track_special_nets_delta(st["world"], ME)
        del st["world"]["items"]["0x40000902"]                # dropped on the Hold's stack: 0x25 of the stack, now 9
        st["world"]["items"]["0x40000901"] = {"graphic": fs.NET_GRAPHIC, "container": hk, "amount": 9,
                                               "name": "special fishing net : 9"}
        runner._track_special_nets_delta(st["world"], ME)
        self.assertEqual(runner.stats.special_nets_looted, 1)


class TestBreakTaken(unittest.TestCase):
    """R-12: the wind-down a break announced ends with that break."""

    def test_break_taken_at_sea_lifts_the_wind_down_and_the_voyage_goes_on(self):
        st = _ship_state(240, 240, facing=2)
        st["gate"] = dict(GATE_OPEN)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
            st["gate"].update(state="break_due", break_due_at=1798000000.0, break_starts_in_s=600.0)
            self.assertEqual(_drive(runner, io, now, 2), "to_dock")
            self.assertEqual(runner.wind_down, "break due")
            # the break starts with us still at sea, is taken there, and the gate runs again
            st["gate"].update(state="break", blocked=True, reason="scheduled break until 12:00:00",
                              break_due_at=None, break_starts_in_s=None)
            self.assertEqual(_drive(runner, io, now, 8), "to_dock")
            st["gate"] = dict(GATE_OPEN)
            res = _drive(runner, io, now, 4)
        self.assertIsNone(runner.wind_down)
        self.assertEqual(res, "sail")                       # a fresh interval ahead: back to fishing
        self.assertFalse(runner.want_dock_after_crate)
        self.assertIsNone(runner.target_dock)

    def test_daily_cap_wind_down_is_not_lifted_by_a_break(self):
        st = _ship_state(240, 240, facing=2)
        st["gate"] = dict(GATE_OPEN, daily_remaining_s=lf.GATE_CAP_MARGIN_S - 1)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
            self.assertEqual(_drive(runner, io, now, 2), "to_dock")
            st["gate"].update(state="break", blocked=True, reason="scheduled break")
            _drive(runner, io, now, 4)
            st["gate"].update(state="running", blocked=False, reason=None)
            self.assertEqual(_drive(runner, io, now, 4), "to_dock")
        self.assertEqual(runner.wind_down, "daily cap near")


class _Helm:
    """A BoatHelm stand-in whose every step reports what `acts` yields (a HelmAction-like Mock)."""

    def __init__(self, real, stalled=True):
        self.real = real
        self.stalled = stalled
        self.resets = 0
        self.stall_count = 0
        self.active_cmd = None

    def step(self, pos, facing, wp, **kw):
        if self.stalled:
            self.stall_count += 1
        self.active_cmd = "[Right"
        return mock.Mock(command="[Right" if self.stall_count % 2 else "[BackwardLeft", stalled=self.stalled,
                         arrived=False)

    def reset(self):
        self.resets += 1
        self.stall_count = 0
        self.active_cmd = None

    def stop(self, now=None):
        if self.active_cmd == "[Stop":
            return None
        self.active_cmd = "[Stop"
        return "[Stop"

    def observe(self, *a, **k):
        return False

    def blocked_hazards(self, now):
        return []


class TestStuckShip(unittest.TestCase):
    """N-3 / N-4 / N-5 and the helm's stalls: escapes follow the planner's own legs; a ship that cannot move
    replans its escape, and on patrol says so instead of trying for ever."""

    def _sailing(self):
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        return st, io, now, runner

    def test_escape_follows_the_evasion_routes_legs_not_a_route_of_its_own_to_their_end(self):
        st, io, now, runner = self._sailing()
        legs = [(242, 242), (242, 210), (270, 190), (330, 190)]
        asked = []
        runner.om.evasion_route = lambda pos, threats, **kw: asked.append((pos, tuple(threats), kw)) or list(legs)
        runner.om.route = mock.Mock(side_effect=AssertionError("no route of our own to the end point"))
        self.assertTrue(runner._plan_escape((240, 240), [(240, 280)], [], now[0], dist=180))
        self.assertEqual(runner.route, legs)
        self.assertEqual((runner.route_idx, runner.route_goal), (1, (330, 190)))    # the start cell is behind us
        self.assertEqual(asked[0][2]["dist"], 180)
        self.assertFalse(runner._evade_direct)
        # a stall on the way must not swap the legs for a route to their end either
        runner.helm = _Helm(runner.helm)
        runner._sail_along_route((240, 240), st["world"]["boats"][f"0x{SHIP:08X}"], [], now[0])
        self.assertEqual(runner.route, legs)
        # no escape route: the direct steer-away stays
        runner.om.evasion_route = lambda *a, **k: None
        self.assertTrue(runner._plan_escape((240, 240), [(240, 280)], [], now[0], dist=180))
        self.assertTrue(runner._evade_direct)
        self.assertLess(runner.route[-1][1], 240)

    def test_blocked_ship_in_evade_resets_the_helm_and_plans_its_escape_again(self):
        st, io, now, runner = self._sailing()
        st["world"]["mobiles"]["0x00007002"] = {"name": "Blackbeard", "x": 280, "y": 240, "z": -2, "graphic": 400,
                                                "notoriety": 6, "flags": 0x20}
        helm = runner.helm = _Helm(runner.helm)
        plans = []
        real = runner._plan_escape
        runner._plan_escape = lambda *a, **k: plans.append(now[0]) or real(*a, **k)
        self.assertEqual(_drive(runner, io, now, int(120 / lf.TICK_S)), "evade")
        # 480 stalled steps: an abort every STALL_ABORT_LIMIT of them, each answered by a reset and a new plan
        self.assertGreaterEqual(helm.resets, 480 // lf.STALL_ABORT_LIMIT - 2)
        self.assertGreaterEqual(len(plans), helm.resets)
        self.assertGreater(plans[-1], 1000.0 + 110)         # still planning at the end, not given up at 15 s

    def test_ship_that_never_moves_on_patrol_ends_stuck_at_sea(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner = self._sailing()
                runner.mem = mem
                runner.helm = _Helm(runner.helm)
                res = _drive(runner, io, now, int(600 / lf.TICK_S))
                self.assertEqual((res, runner.end_reason), ("stopped", "stalled"))
                self.assertLess(now[0] - 1000.0, 120.0)
                self.assertEqual(_cmds(io.sent)[-1], "[Stop")
                self.assertEqual(mem.con.execute("SELECT kind, severity FROM junctures").fetchall(),
                                 [("stuck_at_sea", "attention")])
                self.assertEqual(lf.exit_code(runner.end_reason), 1)
            finally:
                mem.close()

    def test_castaway_delivery_that_keeps_stalling_is_given_up_and_the_stuck_ship_says_so(self):
        st, io, now, runner = self._sailing()
        cast = "0x00810002"
        st["world"]["mobiles"][cast] = {"name": "Nora the castaway (Prevalia)", "x": 241, "y": 240, "z": -2,
                                        "notoriety": 7}
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append(cast)
        runner.helm = _Helm(runner.helm)
        dm = {"id": "pub_prevalia_south", "name": "Prevalia South", "kind": "public", "x": 400, "y": 240}
        starts = []
        with mock.patch.object(lf.boat_dock, "pick_town_dock",
                               lambda t, p, o, **kw: starts.append(1) or (dm, (396, 240))):
            res = _drive(runner, io, now, int(600 / lf.TICK_S))
        self.assertEqual((res, runner.end_reason), ("stopped", "stalled"))
        self.assertIn(0x00810002, runner.skipped_castaways)
        self.assertLessEqual(len(starts), 2)

    def _delivering(self):
        """A castaway aboard, the ship 8 tiles from its town's Dockmaster, whose menu brings no castaway home."""
        st, io, now, runner = self._sailing()
        _aboard_ready(st)
        cast = "0x00810002"
        st["world"]["mobiles"][cast] = {"name": "Cynric the castaway (Terran)", "x": 241, "y": 240, "z": -2,
                                        "notoriety": 7}
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append(cast)
        dm = {"id": "pub_terran", "name": "Terran", "kind": "public", "x": 248, "y": 240}
        st["world"]["mobiles"]["0x000805EF"] = {"name": "Wynona the dockmaster", "x": 248, "y": 240, "z": 6,
                                                "notoriety": 7}
        opened = []
        patches = (
            mock.patch.object(lf.boat_dock, "pick_town_dock", lambda t, p, o, **kw: (dm, (244, 240))),
            mock.patch.object(lf.boat_dock, "open_dockmaster", lambda *a, **kw: opened.append(now[0])),
            mock.patch.object(runner, "_piggyback_shipping_crate", lambda *a: False),
            mock.patch.dict(fs.CASTAWAY_LANDINGS, {"Terran": ((300, 240), (340, 240))}),
        )
        return st, io, now, runner, cast, opened, patches

    def test_a_castaway_the_dock_does_not_land_is_sailed_into_the_guard_zone(self):
        # live 20270101 01:12:54-01:13:36: the delivery to Terran was begun anew at the same dock every 4 s
        st, io, now, runner, cast, opened, patches = self._delivering()
        with patches[0], patches[1], patches[2], patches[3]:
            _drive(runner, io, now, 12)
            self.assertEqual((runner.phase, runner.castaway_dest, len(opened)), ("castaway", (300, 240), 1))
            _move_ship(st, 299)
            st["world"]["mobiles"][cast]["x"] = 300
            io.next_events = [{"ev": "speech_heard", "serial": 0x00810002, "name": "Cynric",
                               "text": "Thank the gods, I've arrived home!"}]
            st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].remove(cast)
            del st["world"]["mobiles"][cast]
            _drive(runner, io, now, 12)
        self.assertEqual((runner.stats.castaways_rescued, runner.castaway_serial, len(opened)), (1, None, 1))
        self.assertNotEqual(runner.phase, "castaway")

    def test_a_castaway_no_stop_lands_is_given_up_after_the_last_landing(self):
        st, io, now, runner, cast, opened, patches = self._delivering()
        dests = []
        with patches[0], patches[1], patches[2], patches[3]:
            for _ in range(400):
                _drive(runner, io, now, 1)
                if runner.castaway_dest is not None and runner.castaway_dest not in dests:
                    dests.append(runner.castaway_dest)
                if runner.castaway_dest in ((300, 240), (340, 240)):
                    _move_ship(st, runner.castaway_dest[0])
                    st["world"]["mobiles"][cast]["x"] = runner.castaway_dest[0] + 1
        self.assertEqual(dests, [(244, 240), (300, 240), (340, 240)])
        self.assertEqual((len(opened), runner.stats.castaways_rescued), (1, 0))
        self.assertIn(0x00810002, runner.skipped_castaways)
        self.assertNotEqual(runner.phase, "castaway")

    def test_blocked_legs_at_places_far_apart_are_not_a_stuck_ship(self):
        # N4-2: one blocked leg at each of four places, with good sailing between them
        st, io, now, runner = self._sailing()
        runner.helm = _Helm(runner.helm)
        for x in (240, 300, 360, 420, 300, 240):
            _move_ship(st, x)                               # ... a spot trip later, somewhere else,
            runner.route = []                               # the next patrol leg is planned from here
            for _ in range(lf.STALL_ABORT_LIMIT + 4):       # and given up here (and the one after begun)
                s, evs = runner.io.poll()
                self.assertEqual(runner.step_once(s, evs, now[0]), "sail", x)
                now[0] += lf.TICK_S
            self.assertLessEqual(runner._dead_legs, 2, x)
        self.assertEqual(runner.end_reason, "done")

    def test_dry_run_whose_ship_never_moves_is_not_a_stuck_ship(self):
        # N4-5
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st = _ship_state(240, 240, facing=2)
                io = ScriptedIO(st)
                now = [1000.0]
                runner = _runner(io, lf.FishingConfig(dry_run=True), now=now, mem=mem)
                runner.own_ship_serial = SHIP
                runner.phase = "sail"
                self.assertEqual(_drive(runner, io, now, int(300 / lf.TICK_S)), "sail")
                self.assertEqual((runner.end_reason, io.sent), ("done", []))
                self.assertEqual(mem.con.execute("SELECT COUNT(*) FROM junctures").fetchone()[0], 0)
            finally:
                mem.close()

    def test_deck_step_never_reads_the_stores_walk_memory(self):
        # live 2026-12-31: every deck step toward a corpse loaded the facet's whole walk memory, a minute a tick
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st = _ship_state(240, 240, facing=2)
                io = ScriptedIO(st)
                io.link = types.SimpleNamespace(state=lambda: st, events=[])
                runner = _runner(io, now=[1000.0], mem=mem)
                runner.own_ship_serial = SHIP
                reads = []
                mem.walk_memory = lambda *a, **k: reads.append(a) or lf.nav.WalkMemory()
                me = st["movement"]["pos"]
                self.assertEqual(runner._step_on_deck_toward((me[0] + 1, me[1])), (me[0], me[1]))
                self.assertEqual(reads, [])
            finally:
                mem.close()

    def test_dry_run_whose_ship_lies_still_on_a_dock_leg_has_not_stalled(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st = _ship_state(240, 240, facing=2)
                io = ScriptedIO(st)
                now = [1000.0]
                runner = _runner(io, lf.FishingConfig(dry_run=True), now=now, mem=mem)
                runner.own_ship_serial = SHIP
                runner.phase = "to_dock"
                runner.target_dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 400, "y": 240}
                runner.route, runner.route_idx, runner.route_goal = [(396, 240)], 0, (396, 240)
                self.assertEqual(_drive(runner, io, now, int(120 / lf.TICK_S)), "to_dock")
                self.assertEqual((runner.end_reason, runner.stats.stalls, io.sent), ("done", 0, []))
                self.assertEqual(mem.con.execute("SELECT COUNT(*) FROM junctures").fetchone()[0], 0)
            finally:
                mem.close()

    def test_server_silence_counts_no_stalls_and_ends_no_dock_run(self):
        # N4-6: 36 s without a packet from the server has been seen live; a turn sent into it is not refused
        st, io, now, runner = self._sailing()
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 400, "y": 240}
        runner.phase, runner.target_dock = "to_dock", dock
        runner.route, runner.route_idx, runner.route_goal = [(396, 240)], 0, (396, 240)
        helm = runner.helm = _Helm(runner.helm)
        helm.stalled = False
        self.assertEqual(_drive(runner, io, now, 4), "to_dock")
        helm.stalled = True                                 # nothing the helm sends is confirmed any more
        for i in range(int(40 / lf.TICK_S)):
            st["movement"]["server_quiet_s"] = 2.5 + i * lf.TICK_S
            s, evs = runner.io.poll()
            self.assertEqual(runner.step_once(s, evs, now[0]), "to_dock", i)
            now[0] += lf.TICK_S
        self.assertEqual((runner.stats.stalls, runner.end_reason), (0, "done"))
        # the server speaks again and the ship really is stuck: the count runs from here
        st["movement"]["server_quiet_s"] = 0.2
        self.assertEqual(_drive(runner, io, now, 40), "stopped")
        self.assertEqual(runner.end_reason, "stalled")
        self.assertGreaterEqual(runner.stats.stalls, lf.STALL_ABORT_LIMIT)

    def test_escape_flag_ends_with_the_npc_evasion_and_a_hull_on_its_legs_plans_the_escape_again(self):
        # N4-3
        legs = [(242, 242), (220, 240), (160, 240), (100, 240)]
        asked = []

        def evasion_route(pos, threats, *, hazards=(), **kw):
            asked.append([hz.kind for hz in hazards if hz.hard and (hz.x, hz.y) == (160, 240)])
            return list(legs) if not asked[-1] else [(242, 242), (220, 220), (160, 180), (100, 180)]

        # a player ship seen and lost from view: its escape legs are sailed on while it may still be near
        st, io, now, runner = self._sailing()
        st["world"]["mobiles"]["0x00007002"] = {"name": "Blackbeard", "x": 280, "y": 240, "z": -2, "graphic": 400,
                                                "notoriety": 6, "flags": 0x20}
        runner.om.evasion_route = evasion_route
        self.assertEqual(runner.step_once(st, [], now[0]), "evade")
        self.assertEqual((runner.route, runner._escape_route), (legs, True))
        st["world"]["mobiles"].pop("0x00007002")
        self.assertEqual(_drive(runner, io, now, 4), "evade")
        n_plans = len(asked)
        # a friend's hull comes into view right on a later leg (no Spyglass scan to trigger a plan)
        st["world"]["items"]["0x7A000001"] = {"graphic": 0x0010, "x": 160, "y": 240, "z": -5, "data_type": 2,
                                              "container": None}
        st["world"]["mobiles"]["0x00007001"] = {"name": "Guildmate", "x": 160, "y": 241, "z": -2, "graphic": 400,
                                                "notoriety": 2, "flags": 0x20}
        now[0] += lf.EVADE_DIRECT_REPLAN_S + 0.1
        self.assertEqual(_drive(runner, io, now, 2), "evade")
        self.assertEqual(asked[n_plans:], [["ship_hull"]])                  # planned again, once, the hull known
        self.assertNotIn((160, 240), runner.route)

        # an NPC ship steered clear of: once it is gone and its window over, the route is an ordinary one again
        st, io, now, runner = self._sailing()
        st["world"]["boats"]["0x76B69726"] = {"x": 250, "y": 240, "z": -5, "facing": 0, "moving": 0, "speed": 38}
        asked.clear()
        runner.om.evasion_route = evasion_route
        self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertEqual((runner.route, runner._escape_route), (legs, True))
        st["world"]["boats"].pop("0x76B69726")
        now[0] += 5.0
        self.assertEqual(_drive(runner, io, now, 2), "sail")
        self.assertFalse(runner._escape_route)              # replanned round hulls like any other route (1b)

    def test_aborted_legs_between_which_the_ship_moves_are_no_stuck_ship(self):
        st, io, now, runner = self._sailing()
        runner.helm = _Helm(runner.helm)
        x = 240
        for i in range(int(300 / lf.TICK_S)):
            if i % 4 == 0:
                x = 240 + (x - 240 + 12) % 120              # it does get somewhere between the stalls
                _move_ship(st, x)
            s, evs = runner.io.poll()
            res = runner.step_once(s, evs, now[0])
            self.assertEqual(res, "sail")
            now[0] += lf.TICK_S

    def test_one_stall_of_a_world_save_ends_nothing(self):
        st, io, now, runner = self._sailing()
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 400, "y": 240}
        runner.phase, runner.target_dock = "to_dock", dock
        runner.route, runner.route_idx, runner.route_goal = [(396, 240)], 0, (396, 240)
        helm = runner.helm = _Helm(runner.helm)
        self.assertEqual(_drive(runner, io, now, 2), "to_dock")             # a turn unconfirmed over a save: stalls
        helm.stalled = False
        helm.stall_count = 0                                # the helm clears its count when the ship moves on
        self.assertEqual(_drive(runner, io, now, 40), "to_dock")
        self.assertEqual(runner.end_reason, "done")

    def test_npc_ships_that_turned_the_route_are_not_forgotten_as_the_ship_sails_off(self):
        # live 20261231 23:41:00-23:41:52, the scans as the server sent them (name, distance, compass word)
        st, io, now, runner = self._sailing()

        def scan(t, origin, *ships):
            rows = [fs.SpyglassRow(i, "npc_ship", n, d, c, fs.SPYGLASS_SHIP_ICON, 2102, 100 + i, 200 + i)
                    for i, (n, d, c) in enumerate(ships)]
            spy = fs.SpyglassParsed(serial=1, continuous=True, player_radius=97, other_radius=194, rows=rows)
            return fs.spyglass_hazards(spy, origin)[0] + runner._remember_npc_ships(spy, origin, t, t)

        def at_the_channel(hazards):
            return sum(1 for h in hazards if lf.ocean_nav.ocean_dist((h.x, h.y), (3950, 399)) <= 15)

        two = scan(1000.0, (4070, 399), ("a large lizardman ship", 118, "West"), ("a small ossuarian ship", 125, "West"))
        self.assertEqual((len(two), at_the_channel(two)), (2, 2))
        for t, origin, d in ((1006.0, (4096, 433), (146, 153)), (1012.0, (4099, 459), (149, 156)),
                             (1018.0, (4099, 490), (149, 156)), (1024.0, (4099, 530), (153, 160))):
            far = scan(t, origin, ("a large lizardman ship", d[0], "Northwest"),
                       ("a small ossuarian ship", d[1], "Northwest"))
            self.assertEqual((len(far), at_the_channel(far)), (2, 2), t)
        # the lizardman is listed where it can't be that ship any more: gone from there; the other is out of range
        self.assertEqual(at_the_channel(scan(1030.0, (4099, 530), ("a large lizardman ship", 60, "East"))), 1)
        # back in sight of the place with nothing there: forgotten
        self.assertEqual(at_the_channel(scan(1036.0, (4020, 399))), 0)
        # never seen again: forgotten in time
        scan(1100.0, (4070, 399), ("a small ossuarian ship", 125, "West"))
        self.assertEqual(at_the_channel(scan(1200.0, (4200, 399))), 1)
        self.assertEqual(at_the_channel(scan(1300.0, (4200, 399))), 0)

    def test_each_turn_about_on_the_way_to_one_goal_makes_the_next_wait_longer(self):
        st, io, now, runner = self._sailing()
        west, east = [(240, 240), (200, 240), (100, 240)], [(240, 240), (280, 240), (100, 400)]
        runner.om.route = lambda *a, **k: list(east if runner.route[1][0] < 240 else west)   # always the other way
        runner.route, runner.route_idx, runner.route_goal = list(west), 1, (100, 240)
        turns = []
        for t in range(0, 300, 5):
            before = runner.route[1]
            runner._replan_route((240, 240), (100, 240), [], 1000.0 + t)
            if runner.route[1] != before:
                turns.append(t)
        self.assertEqual(turns, [0, 20, 60, 140])

    def test_replans_turn_the_ship_about_once_not_back_and_forth(self):
        # live 20261231 22:49:52-22:52:17: two ways round an island swapped with every scan; ~130 helm commands
        # within ten tiles of one place
        st, io, now, runner = self._sailing()
        west, south_east = [(240, 240), (200, 240), (100, 240)], [(240, 240), (262, 262), (262, 400), (100, 400)]
        plans = iter([south_east, west, south_east, west, south_east, west, south_east])
        runner.om.route = lambda *a, **k: list(next(plans))
        runner.route, runner.route_idx, runner.route_goal = list(west), 1, (100, 240)
        headings = []
        for dt in (0.0, 2.0, 4.0, 6.0, 8.0, 25.0):
            runner._replan_route((240, 240), (100, 240), [], 1000.0 + dt)
            headings.append("west" if runner.route[1][0] < 240 else "south-east")
        # the first turn about is taken; the four swaps of the next 8 s are not; after 20 s one more is
        self.assertEqual(headings, ["south-east"] * 5 + ["west"])
        # a route in hand that runs within 22 tiles of an NPC ship is left at once, whatever the time
        ship = lf.ocean_nav.Hazard(215, 240, radius=32.0, weight=60.0, kind="npc_ship")
        runner._replan_route((240, 240), (100, 240), [ship], 1026.0)
        self.assertEqual(runner.route, south_east)

    def test_listed_dock_with_no_dockmaster_is_left_out_and_nothing_is_tried_there(self):
        # live 20261231 22:33: pub_sunken_city is open water; two crates and three Dock Ships were tried at the
        # empty place and the run aborted with the ship afloat
        st, io, now, runner = self._sailing()
        dock = {"id": "pub_nobody_home", "name": "Nobody Home", "kind": "public", "x": 244, "y": 240}
        runner.phase, runner.target_dock = "to_dock", dock
        runner.route, runner.route_idx, runner.route_goal = [(240, 240)], 0, (240, 240)
        _drive(runner, io, now, 8)
        self.assertIn("pub_nobody_home", runner._dead_docks)
        self.assertIsNone(runner.target_dock)
        self.assertNotIn(runner.phase, ("dock", "to_dock"))
        self.assertEqual(runner.end_reason, "done")
        self.assertFalse([p for p in io.sent if p[0] in (0xB1, 0xBF)], _cmds(io.sent))   # no menu, no gump button

    def test_route_ending_beside_a_moored_hull_still_docks(self):
        # OceanMap.route with a hull over the approach cell ends on free water beside it, not on the goal
        st, io, now, runner = self._sailing()
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 262, "y": 240}
        st["world"]["mobiles"][f"0x{DM_SER:08X}"] = {"x": 262, "y": 240, "z": 0, "notoriety": 7, "name": "Dockmaster"}
        st["world"]["labels"][f"0x{DM_SER:08X}"] = "Test the dockmaster"
        runner.phase, runner.target_dock = "to_dock", dock
        runner.route, runner.route_idx, runner.route_goal = [], 0, (258, 240)
        real = runner.om.route
        calls = []

        def route(start, goal, **kw):                       # every path stops 6 tiles short of the goal asked for
            calls.append(goal)
            pts = real(start, (goal[0] - 6, goal[1]), **kw)
            return pts

        runner.om.route = route
        _move_ship(st, 246)                                 # 16 tiles from the Dockmaster: out of his range
        self.assertEqual(_drive(runner, io, now, 2), "to_dock")
        _move_ship(st, 250)                                 # arrived where the path ends: 12 tiles off
        res = _drive(runner, io, now, 6, until=lambda: runner.phase == "dock")
        self.assertEqual(res, "dock")
        self.assertLessEqual(len(calls), 3)                 # not planned for again and again


class TestBoarders(unittest.TestCase):
    """R-03 / R-04 / R-07: a boarder is fought while that does any good, also on the way to a dock; an ignored
    monster that comes into reach or hurts us is fought again."""

    SERPENT = 0x0085ABBD
    DOCK = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 300}

    def _boarded(self, dmg: int):
        """Sailing with a sea serpent on our deck; each attack of ours takes `dmg` hits off it."""
        st = _ship_state(240, 240, facing=2)
        key = f"0x{self.SERPENT:08X}"
        st["world"]["mobiles"][key] = {"name": "a sea serpent", "x": 241, "y": 240, "z": -2, "graphic": 150,
                                       "notoriety": 3, "flags": 0x40, "hits": 100}
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append(key)
        io = ScriptedIO(st)

        def server(pkt):
            if pkt[0] == 0x72:
                st["world"]["self"]["warmode"] = bool(pkt[1])
            elif pkt == actions.attack(self.SERPENT) and key in st["world"]["mobiles"]:
                st["world"]["mobiles"][key]["hits"] -= dmg

        io.on_send = server
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        return st, io, now, runner

    def _run(self, runner, io, now, seconds, until=None):
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(self.DOCK, (296, 300))):
            return _drive(runner, io, now, int(seconds / lf.TICK_S), until=until)

    def test_boarder_being_killed_is_fought_on_when_a_dock_reason_comes_up(self):
        st, io, now, runner = self._boarded(dmg=1)
        self.assertEqual(self._run(runner, io, now, 90), "fight")
        n = len(io.sent)
        with mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True):
            self.assertEqual(self._run(runner, io, now, 30), "fight")       # mid-kill: not broken off
            after = io.sent[n:]
            self.assertGreaterEqual(after.count(actions.attack(self.SERPENT)), 8)
            self.assertNotIn(actions.war_mode(False), after)
            # dead: now the dock
            st["world"]["mobiles"].pop(f"0x{self.SERPENT:08X}")
            res = self._run(runner, io, now, 10, until=lambda: runner.phase == "to_dock")
        self.assertEqual(res, "to_dock")

    def test_boarder_we_cannot_hurt_is_attacked_on_the_way_to_the_dock_we_must_reach(self):
        st, io, now, runner = self._boarded(dmg=0)
        with mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True):
            self.assertEqual(self._run(runner, io, now, lf.FIGHT_ABOARD_DOCK_S - 5), "fight")
            res = self._run(runner, io, now, 15, until=lambda: runner.phase == "to_dock")
            self.assertEqual(res, "to_dock")
            n = len(io.sent)
            self.assertEqual(self._run(runner, io, now, 8), "to_dock")
        after = io.sent[n:]
        self.assertGreaterEqual(after.count(actions.attack(self.SERPENT)), 3)   # still defending, under way
        self.assertNotIn(actions.war_mode(False), after)
        self.assertTrue(st["world"]["self"]["warmode"])
        self.assertTrue(any(c != "[Stop" for c in _cmds(after)), _cmds(after))

    def test_boarder_nothing_hurts_does_not_hold_the_run_for_ever(self):
        st, io, now, runner = self._boarded(dmg=0)
        res = self._run(runner, io, now, lf.BOARDER_STALL_S + 10, until=lambda: runner.phase == "to_dock")
        self.assertEqual(res, "to_dock")
        self.assertGreaterEqual(now[0] - 1000.0, lf.BOARDER_STALL_S - 1)
        self.assertTrue(runner.want_dock_after_crate)                       # for good: it rides with us
        n = len(io.sent)
        self.assertEqual(self._run(runner, io, now, 10), "to_dock")
        self.assertGreaterEqual(io.sent[n:].count(actions.attack(self.SERPENT)), 3)

    def test_monster_ignored_while_in_reach_stays_ignored_and_the_spot_is_fished(self):
        # N4-1: within the weapon's reach, yet neither side does damage (behind the mast, not aggressive)
        st, io, now, runner = _fishing_at_spot()
        key = f"0x{self.SERPENT:08X}"
        st["world"]["mobiles"][key] = {"name": "a sea serpent", "x": 248, "y": 240, "z": -5, "graphic": 150,
                                       "notoriety": 3, "flags": 0x40, "hits": 100}
        io.on_send = lambda pkt: st["world"]["self"].__setitem__("warmode", bool(pkt[1])) if pkt[0] == 0x72 else None
        fight_ticks = 0
        for _ in range(int(120 / lf.TICK_S)):
            s, evs = runner.io.poll()
            fight_ticks += runner.step_once(s, evs, now[0]) == "fight"
            now[0] += lf.TICK_S
        self.assertLessEqual(fight_ticks, int((lf.FIGHT_STALL_S + 2) / lf.TICK_S))      # one stall, not a fight for ever
        self.assertIn(self.SERPENT, runner._fight_ignore)
        self.assertLessEqual(io.sent.count(actions.attack(self.SERPENT)), int(lf.FIGHT_STALL_S / 2.5) + 2)
        self.assertGreater(_throws(io.sent), 15)
        # it swims off and comes back into reach: that lifts the ignore
        st["world"]["mobiles"][key]["x"] = 254
        _drive(runner, io, now, 4)
        st["world"]["mobiles"][key]["x"] = 246
        n = len(io.sent)
        self.assertEqual(_drive(runner, io, now, 2), "fight")
        self.assertIn(actions.attack(self.SERPENT), io.sent[n:])

    def test_boarder_is_attacked_on_the_way_to_a_dock_though_a_monster_in_the_water_outranks_it(self):
        # N4-4: pick_sea_target ranks a sea serpent above a hag
        st = _ship_state(240, 240, facing=2)
        hag, serpent = "0x0085AAAA", f"0x{self.SERPENT:08X}"
        st["world"]["mobiles"][hag] = {"name": "a sea hag", "x": 241, "y": 240, "z": -2, "graphic": 78,
                                       "notoriety": 3, "flags": 0x40, "hits": 100}
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append(hag)
        st["world"]["mobiles"][serpent] = {"name": "a sea serpent", "x": 246, "y": 240, "z": -5, "graphic": 150,
                                           "notoriety": 3, "flags": 0x40, "hits": 100}
        self.assertEqual(fc.pick_sea_target(st["world"], ME, own_ship_serial=SHIP)[0], self.SERPENT)
        io = _war_mode_io(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase, runner.target_dock = "to_dock", dict(self.DOCK)
        runner.route, runner.route_idx, runner.route_goal = [(296, 300)], 0, (296, 300)
        self.assertEqual(_drive(runner, io, now, int(8 / lf.TICK_S)), "to_dock")
        self.assertGreaterEqual(io.sent.count(actions.attack(0x0085AAAA)), 3)
        self.assertEqual(io.sent.count(actions.attack(self.SERPENT)), 0)
        self.assertTrue(st["world"]["self"]["warmode"])
        self.assertNotIn(actions.war_mode(False), io.sent)

    def test_dock_trip_for_a_stuck_boarder_is_dropped_when_the_boarder_is_gone(self):
        # N4-8
        st, io, now, runner = self._boarded(dmg=0)
        res = self._run(runner, io, now, lf.BOARDER_STALL_S + 10, until=lambda: runner.phase == "to_dock")
        self.assertEqual((res, runner.want_dock_after_crate), ("to_dock", True))
        st["world"]["mobiles"].pop(f"0x{self.SERPENT:08X}")     # it dies (or jumps off) on the way
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].remove(f"0x{self.SERPENT:08X}")
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", side_effect=AssertionError("no dock trip")):
            res = _drive(runner, io, now, 4)
        self.assertEqual(res, "sail")
        self.assertFalse(runner.want_dock_after_crate)
        self.assertIsNone(runner.target_dock)

    def _ignored_at_13(self):
        st = _ship_state(240, 240, facing=2)
        key = f"0x{self.SERPENT:08X}"
        st["world"]["mobiles"][key] = {"name": "a sea serpent", "x": 253, "y": 240, "z": -5, "graphic": 150,
                                       "notoriety": 3, "flags": 0x40, "hits": 100}
        io = _war_mode_io(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        _drive(runner, io, now, int((lf.FIGHT_STALL_S + 2) / lf.TICK_S))
        self.assertIn(self.SERPENT, runner._fight_ignore)
        return st, io, now, runner, key

    def test_ignored_monster_that_swims_into_reach_is_fought_at_once(self):
        st, io, now, runner, key = self._ignored_at_13()
        n = len(io.sent)
        _drive(runner, io, now, 8)
        self.assertNotIn(actions.attack(self.SERPENT), io.sent[n:])         # still out of reach: left alone
        st["world"]["mobiles"][key]["x"] = 242
        n = len(io.sent)
        self.assertEqual(_drive(runner, io, now, 2), "fight")
        self.assertIn(actions.attack(self.SERPENT), io.sent[n:])
        self.assertNotIn(self.SERPENT, runner._fight_ignore)

    def test_ignored_monster_in_range_when_we_are_hurt_is_fought_again(self):
        st, io, now, runner, key = self._ignored_at_13()
        st["world"]["self"]["hits"] = 80                    # something bit us, and only it is there
        n = len(io.sent)
        self.assertEqual(_drive(runner, io, now, 2), "fight")
        self.assertIn(actions.attack(self.SERPENT), io.sent[n:])


class TestSinkBounds(unittest.TestCase):
    """V-04 / V-05: a staff line is never pushed out of the queue, a big poll is never observed twice."""

    def _sailing(self):
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        return st, io, now, runner

    STAFF = {"ev": "speech_heard", "type": 0, "serial": 0x00000777, "name": "Owyn", "hue": 0x3B2,
             "text": "Are you there? Please respond.", "t": 1798681852.5}

    def test_staff_line_followed_by_thousands_of_events_in_one_poll_still_ends_the_run(self):
        for filler in ({"ev": "mobile_moved", "serial": 0x00000900, "x": 1, "y": 1},
                       {"ev": "speech_heard", "type": 0, "serial": 0x00000901, "name": "a seagull", "text": "*squawk*"}):
            st, io, now, runner = self._sailing()
            io.next_events = [dict(self.STAFF)] + [dict(filler) for _ in range(3000)]
            with mock.patch.object(lf.alerts, "staff"):
                s, evs = runner.io.poll()
                self.assertEqual(runner.step_once(s, evs, now[0]), "stopped", filler["ev"])
            self.assertEqual(runner.end_reason, "staff_hold")

    def test_staff_line_heard_during_a_walk_ashore_is_alerted_at_that_poll(self):
        st, io, now, runner = self._sailing()
        alarms = []
        with mock.patch.object(lf.alerts, "staff", lambda: alarms.append(now[0])):
            runner.io.poll()
            io.next_events = [dict(self.STAFF)]
            now[0] += 5.0
            runner.io.poll()                                # any wait loop's poll, no tick in between
        self.assertEqual(alarms, [1005.0])
        self.assertIsNotNone(runner._staff_reason)

    def test_poll_larger_than_the_seen_window_is_observed_once(self):
        st, io, now, runner = self._sailing()
        io.next_events = ([{"ev": "mobile_death", "serial": 0x00850000 + i, "name": "a sea serpent corpse"}
                           for i in range(5000)]
                          + [{"ev": "speech_heard", "serial": ME, "type": 0, "text": "ok"}])
        s, evs = runner.io.poll()
        self.assertEqual(runner.stats.kills, 5000)
        runner.step_once(s, evs, now[0])                    # the tick hands the same list in
        runner.observe_events(list(evs))                    # and a helper the same events in a list of its own
        self.assertEqual(runner.stats.kills, 5000)


class TestNoDockGrace(unittest.TestCase):
    """V-06: the no-route grace belongs to one need for a dock, not to the next one an hour later."""

    def test_grace_starts_afresh_after_the_need_went_away(self):
        st = _ship_state(240, 240, facing=2, special_nets=8)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, lf.FishingConfig(max_nets=8), now=now, om=_ocean_with_pocket())
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "sail"
        runner._plan_route = lambda pos, goal, hazards: False
        with mock.patch.object(lf.boat_dock.dockmasters_mod, "load_dockmasters", return_value=[OPEN_DOCK]):
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")      # no route now: held
            self.assertEqual(runner._no_dock_since, 1000.0)
            nets = st["world"]["items"].pop("0x40000300")                    # the need goes away
            now[0] += lf.NO_DOCK_RETRY_S + 1
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
            self.assertIsNone(runner._no_dock_since)
            # an hour later the nets are back and one route fails: the grace runs again, the run doesn't end
            st["world"]["items"]["0x40000300"] = nets
            now[0] += 3600.0
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
            self.assertEqual(runner.end_reason, "done")
            self.assertEqual(runner._no_dock_since, now[0])


class TestLootInChunks(unittest.TestCase):
    """V-08: loot moves a few items a tick, with the ship stopped, and never past a stop request."""

    STACKS = [0x40000900 + i for i in range(15)]

    def _fished_out(self, **kw):
        st, io, now, runner = _fishing_at_spot(**kw)
        for ser in self.STACKS:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": 0x09CC, "container": f"0x{PACK:08X}",
                                                    "name": "a fish"}
        st["world"]["items"].pop(f"0x{SPOT_SER:08X}")
        runner.fisher.throws = 3
        runner.fisher.fished_out = True
        return st, io, now, runner

    def test_hold_dump_of_fifteen_stacks_is_spread_over_ticks(self):
        st, io, now, runner = self._fished_out()
        log = []
        _server_moves(io, st, log=log)
        per_tick, longest = [], 0.0
        for _ in range(40):
            s, evs = runner.io.poll()
            n, t0 = len(log), now[0]
            res = runner.step_once(s, evs, now[0])
            per_tick.append(sum(1 for op, _ in log[n:] if op == 0x07))
            longest = max(longest, now[0] - t0)
            if res != "fish":
                break
            now[0] += lf.TICK_S
        self.assertEqual(sum(per_tick), 15)
        self.assertEqual(max(per_tick), lf.LIFTS_PER_TICK)
        self.assertLess(longest, tw.SELF_STOP_S)                             # no tick outlasts a stop request
        self.assertEqual(res, "sail")                                        # the spot is left once it is all stowed
        self.assertEqual(runner.stats.spots_fished, 1)

    def test_stop_request_during_a_dump_ends_it_with_nothing_in_hand(self):
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                st, io, now, runner = self._fished_out(mem=mem, task_id="t-1")
                log = []
                moves = _server_moves(io, st, log=log)

                def server(pkt):
                    moves(pkt)
                    if sum(1 for op, _ in log if op == 0x07) == 4 and pkt[0] == 0x07:
                        tw.meta_set(mem, tw.stop_key("t-1"), "1")           # `ctl stop`, mid-dump
                        mem.con.commit()

                io.on_send = server
                res = _drive(runner, io, now, 40)
                self.assertEqual((res, runner.end_reason), ("stopped", "stopped"))
                self.assertEqual([op for op, _ in log], [0x07, 0x08] * 4)   # the lift in hand dropped, none after
                self.assertEqual(_cmds(io.sent)[-1], "[Stop")
            finally:
                mem.close()

    def test_corpse_in_reach_while_sailing_is_looted_only_after_the_ship_is_stopped(self):
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        _drive(runner, io, now, 8)
        self.assertNotIn(runner.helm.active_cmd, (None, "[Stop"))
        cser = 0x78C2E55E
        st["world"]["items"][f"0x{cser:08X}"] = {"graphic": 0x2006, "x": 241, "y": 241, "z": -2, "container": None,
                                                 "name": "a sea serpent corpse"}
        st["world"]["items"]["0x40000500"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": f"0x{cser:08X}",
                                              "amount": 40, "x": 50, "y": 60}
        st["world"]["containers"].append(f"0x{cser:08X}")
        n = len(io.sent)
        _drive(runner, io, now, 2)
        after = io.sent[n:]
        self.assertIn(actions.lift(0x40000500, 40), after)
        self.assertEqual(_cmds(after[:after.index(actions.lift(0x40000500, 40))])[:1], ["[Stop"])
        self.assertEqual(after[0], actions.say_ascii("[Stop"))


class TestGateMidTick(unittest.TestCase):
    """V-10 / V-12: a pause that began inside a tick; failures that used to leave the ship under way."""

    def _sailing(self, io_cls=ScriptedIO):
        st = _ship_state(240, 240, facing=2)
        st["gate"] = dict(GATE_OPEN)
        io = io_cls(st)
        io.link = mock.Mock(spec=["on_gate_wait"])          # agent_link.Link's hook, which the runner takes
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        return st, io, now, runner

    def test_ship_docked_by_the_user_over_a_pause_that_held_an_action_is_an_abort_not_a_sinking(self):
        st, io, now, runner = self._sailing()
        self.assertEqual(_drive(runner, io, now, 4), "sail")
        io.link.on_gate_wait(240.0)                         # Link.act sat in the user's pause for 4 minutes
        st["world"]["boats"].clear()                        # ... in which he docked the ship himself
        n = len(io.sent)
        self.assertEqual(_drive(runner, io, now, 20), "stopped")
        self.assertTrue(runner.end_reason.startswith("abort:"), runner.end_reason)
        self.assertEqual(io.sent[n:], [])

    def test_an_action_the_users_pause_refuses_at_sea_is_never_sent(self):
        # live 20270101 01:13:37-01:15:51: held through the pause in which he docked and recalled home, the request
        # for Terran's Dockmaster was sent from Logan's House, and the Hold's double-click after it
        st = _ship_state(240, 240, facing=2)
        st["gate"] = dict(GATE_OPEN)
        refused = []

        class PausingIO(ScriptedIO):
            def send(self, pkt):
                if len(self.sent) == 2 and not refused:         # the pause begins inside a tick
                    refused.append(pkt)
                    self.state["gate"] = {"blocked": True, "state": "paused", "reason": "agent paused"}
                    lf.Link.check_pause(self.link, "ERR agent paused")
                    raise AssertionError("held, to be sent when the gate reopens")
                self.sent.append(pkt)

        io = PausingIO(st)
        io.link = mock.Mock(spec=["on_gate_wait", "end_on_pause"], end_on_pause=False)
        now, ticks = [1000.0], []
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP

        def sleep(dt):
            now[0] += dt
            if refused:
                ticks.append(dt)
                if len(ticks) == 20:                            # he has docked her: the ship is gone, the gate opens
                    st["world"]["boats"].clear()
                    st["gate"] = dict(GATE_OPEN)
        runner.sleep = sleep
        res = runner.run()
        self.assertEqual(len(refused), 1)
        self.assertEqual(len(io.sent), 2)
        self.assertTrue(res["end_reason"].startswith("abort: the ship is gone"), res["end_reason"])
        self.assertFalse(io.link.end_on_pause)

    def test_a_pause_between_two_ticks_holds_the_run_and_does_not_end_it(self):
        # live 20270102 12:10:30: the user took the helm from a player ship, the pause came with the poll between two ticks, and
        # the run ended in a traceback, the one started after it as well
        st = _ship_state(240, 240, facing=2)
        st["gate"] = dict(GATE_OPEN)
        polls, sent_at = [], []

        class PausedIO(ScriptedIO):
            def poll(self):
                polls.append(1)
                if 6 <= len(polls) < 30:
                    self.state["gate"] = {"blocked": True, "state": "paused", "reason": "agent paused", "paused": True}
                    if self.link.end_on_pause:                  # (agent_link.Link._query)
                        raise lf.GatePaused("the agent gate was paused (the user took over)")
                elif len(polls) >= 30:
                    self.state["gate"] = dict(GATE_OPEN)
                return super().poll()

            def send(self, pkt):
                sent_at.append(len(polls))
                super().send(pkt)

        io = PausedIO(st)
        io.link = mock.Mock(spec=["on_gate_wait", "end_on_pause"], end_on_pause=False)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        ticks = []

        def sleep(dt):
            now[0] += dt
            ticks.append(dt)
            if len(ticks) > 60:
                raise Abort("enough")
        runner.sleep = sleep
        res = runner.run()
        self.assertEqual(res["end_reason"], "abort: enough")
        self.assertFalse([n for n in sent_at if 6 <= n < 30])
        self.assertTrue([n for n in sent_at if n >= 30])

    def test_a_drop_is_waited_out_and_so_is_everything_in_the_dock_phase(self):
        io = ScriptedIO({})
        io.link = mock.Mock(spec=["end_on_pause"], end_on_pause=False)
        tap = lf._TapIO(io, lambda *a: None)
        seen = []
        io.on_send = lambda pkt: seen.append(io.link.end_on_pause)
        for at_sea in (True, False):
            tap.at_sea = lambda at_sea=at_sea: at_sea
            for pkt in (actions.lift(0x40000500, 1), bytes([0x08]), bytes([0x13])):
                tap.send(pkt)
        self.assertEqual(seen, [True, False, False, False, False, False])

    def test_helm_command_and_route_are_dropped_after_a_pause_that_held_an_action(self):
        st, io, now, runner = self._sailing()
        self.assertEqual(_drive(runner, io, now, 4), "sail")
        self.assertNotIn(runner.helm.active_cmd, (None, "[Stop"))
        old_route = runner.route
        self.assertTrue(old_route)
        with mock.patch.object(runner.helm, "reset", wraps=runner.helm.reset) as reset:
            self.assertEqual(_drive(runner, io, now, 4), "sail")
            reset.assert_not_called()
            io.link.on_gate_wait(240.0)                     # whoever paused us may have sailed the ship
            self.assertEqual(_drive(runner, io, now, 1), "sail")
            reset.assert_called_once()
        self.assertIsNot(runner.route, old_route)           # planned afresh from where the ship is now
        self.assertIsNone(runner._gate_held)

    def test_state_port_failure_ends_the_run_as_an_abort_and_stops_the_ship(self):
        class DyingIO(ScriptedIO):
            polls = 0

            def poll(self):
                self.polls += 1
                if self.polls >= 8:
                    raise TimeoutError("state port timed out")
                return super().poll()

        st, io, now, runner = self._sailing(DyingIO)
        with tempfile.TemporaryDirectory() as td:
            mem = Memory(os.path.join(td, "test.db"))
            try:
                runner.mem = mem
                with contextlib.redirect_stdout(io_mod.StringIO()):
                    res = runner.run()
                    code = lf.exit_code(res["end_reason"])
                self.assertEqual((res["end_reason"], code), ("abort: state port timed out", 1))
                self.assertEqual(mem.episodes("fishing")[0]["end_reason"], res["end_reason"])   # not "done"
            finally:
                mem.close()
        self.assertGreater(len(_cmds(io.sent)), 1)          # it was under way
        self.assertEqual(_cmds(io.sent)[-1], "[Stop")

    def test_stop_after_abort_is_said_whatever_the_helm_believes(self):
        st, io, now, runner = self._sailing()
        runner.helm.active_cmd = "[Stop"                    # a raw [Right nudge went round the helm since
        runner._stop_after_abort()
        self.assertEqual(_cmds(io.sent), ["[Stop"])


class TestCorpseLeg(unittest.TestCase):
    """The ship's move beside a corpse the planner has no route to: short and over water, or not at all."""

    def _runner_at(self, x, y):
        st = _ship_state(x, y, facing=2)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now, om=_ocean_with_pocket())
        runner.own_ship_serial = SHIP
        runner._plan_route = lambda pos, goal, hazards: False        # start or goal inside a spot's hard zone
        return st, io, now, runner

    def test_straight_leg_only_when_short_and_all_water(self):
        st, io, now, runner = self._runner_at(240, 240)
        self.assertTrue(runner._corpse_leg((240, 240), (248, 244), []))
        self.assertEqual((runner.route, runner.route_goal), ([(248, 244)], (248, 244)))
        runner.route = []
        self.assertFalse(runner._corpse_leg((240, 240), (240 + int(lf.CORPSE_DIRECT_MAX) + 4, 240), []))
        self.assertFalse(runner._corpse_leg((272, 238), (283, 238), []))    # 11 tiles, the last four of them land
        self.assertEqual(runner.route, [])

    def test_corpse_no_leg_reaches_is_left_without_a_helm_command(self):
        st, io, now, runner = self._runner_at(266, 238)
        cser = 0x78ED4685
        st["world"]["items"][f"0x{cser:08X}"] = {"graphic": 0x2006, "name": "a sea serpent corpse", "x": 282,
                                                 "y": 238, "z": -4, "container": None}       # on the far shore
        runner.phase = "loot_corpse"
        runner.target_corpse = (cser, (282, 238))
        res = _drive(runner, io, now, 6, until=lambda: runner.phase != "loot_corpse")
        self.assertNotEqual(res, "loot_corpse")
        self.assertIn(cser, runner.looted_corpses)
        self.assertEqual([c for c in _cmds(io.sent) if c != "[Stop"], [])


def _at_test_dock(**ship_kw):
    """Stopped beside the Test Dock's Dockmaster in `dock`."""
    st = _ship_state(240, 240, facing=2, **ship_kw)
    st["world"]["mobiles"][f"0x{DM_SER:08X}"] = {"x": 246, "y": 240, "z": 0, "notoriety": 7, "name": "Dockmaster"}
    st["world"]["labels"][f"0x{DM_SER:08X}"] = "Test the dockmaster"
    io = ScriptedIO(st)
    now = [1000.0]
    runner = _runner(io, now=now)
    runner.own_ship_serial = SHIP
    runner.hold_serial = HOLD
    runner.phase = "dock"
    runner.target_dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 246, "y": 240}
    return st, io, now, runner


class TestDockShipRetry(unittest.TestCase):
    """L-2: a Dockmaster step lost in a world save does not end the run with the ship afloat."""

    CRATE = staticmethod(lambda io_arg, **kw: {"ok": True, "message": "ok"})

    def _dock(self, dock_ship, *, home=None, ticks=1):
        st, io, now, runner = _at_test_dock()
        runner.want_dock_after_crate = True
        recalls = []
        runner._recall_own_rune = lambda s, rune: recalls.append(rune) or s
        with mock.patch.object(lf.boat_dock, "send_shipping_crate", self.CRATE), \
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: dock_ship(st, io)), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: home), \
                mock.patch.object(lf.home_mod, "at_home", lambda *a: False), \
                mock.patch.object(lf.alerts, "staff"):
            try:
                res = _drive(runner, io, now, ticks)
            except lf.boat_dock.DockError as e:
                res = e
        return res, runner, recalls

    def test_dock_ship_that_fails_once_is_clicked_again(self):
        calls = []

        def dock_ship(st, io):
            calls.append(1)
            if len(calls) == 1:
                raise lf.boat_dock.DockError("dockmaster 0x0078D1EF sent no context menu within 2.0s")
            return {"ok": True}

        res, runner, _ = self._dock(dock_ship)
        self.assertEqual((res, runner.end_reason, len(calls)), ("done", "restock", 2))

    def test_ship_the_server_docked_all_the_same_is_not_clicked_again(self):
        for how in ("gone", "heard"):
            calls = []

            def dock_ship(st, io):
                calls.append(1)
                if how == "gone":
                    st["world"]["boats"].clear()            # docked: the ship left the world with the save's end
                else:
                    io.next_events.append({"ev": "speech_heard", "serial": 0xFFFFFFFF, "type": 0,
                                           "text": "You dock the ship at the dockmaster."})
                raise lf.boat_dock.DockError("no Dock Ship confirmation from server")

            res, runner, _ = self._dock(dock_ship)
            self.assertEqual((res, runner.end_reason, len(calls)), ("done", "restock", 1), how)

    def test_dock_ship_that_never_works_is_tried_a_bounded_number_of_times(self):
        calls = []

        def dock_ship(st, io):
            calls.append(1)
            raise lf.boat_dock.DockError("no Dock Ship confirmation from server")

        res, runner, _ = self._dock(dock_ship)
        self.assertIsInstance(res, lf.boat_dock.DockError)                  # run() ends it as an abort
        self.assertEqual(len(calls), lf.DOCK_SHIP_TRIES)

    def test_staff_line_heard_while_docking_ends_the_run_before_the_recall_home(self):
        def dock_ship(st, io):
            io.next_events.append({"ev": "speech_heard", "type": 0, "serial": 0x00000777, "name": "Owyn",
                                   "hue": 0x3B2, "text": "Are you there? Please respond.", "t": 1798681852.5})
            return {"ok": True}

        res, runner, recalls = self._dock(dock_ship, home={"rune": "Home"})
        self.assertEqual((res, runner.end_reason, recalls), ("stopped", "staff_hold", []))
        # with no staff about, the same ending recalls home
        res, runner, recalls = self._dock(lambda st, io: {"ok": True}, home={"rune": "Home"})
        self.assertEqual((res, runner.end_reason, recalls), ("done", "restock", ["Home"]))


class TestUnopenedHold(unittest.TestCase):
    """L-5: a Hold never opened this session is unknown, not empty."""

    def _dock_once(self, opens: bool):
        st, io, now, runner = _at_test_dock(hold_opened=False)
        runner.want_dock_after_crate = True
        hk = f"0x{HOLD:08X}"

        def server(pkt):
            if opens and pkt == actions.dclick(HOLD):
                st["world"]["containers"].append(hk)
                for i in range(3):
                    st["world"]["items"][f"0x40000B0{i}"] = {"graphic": 0x097A, "container": hk, "amount": 20,
                                                             "name": "raw fish steak"}

        io.on_send = server
        calls, docked = [], []
        with mock.patch.object(lf.boat_dock, "send_shipping_crate",
                               lambda io_arg, **kw: calls.append(1) or {"ok": True, "message": "ok"}), \
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: docked.append(1) or {"ok": True}), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: None):
            res = runner.step_once(st, [], now[0])
        return res, calls, docked, io, runner

    def test_unopened_hold_is_opened_and_its_cargo_shipped(self):
        res, calls, docked, io, runner = self._dock_once(opens=True)
        self.assertIn(actions.dclick(HOLD), io.sent)
        self.assertEqual((res, calls, docked, runner.stats.crates_sent), ("done", [1], [1], 1))

    def test_hold_that_will_not_open_leaves_the_answer_to_the_server(self):
        res, calls, docked, io, runner = self._dock_once(opens=False)
        self.assertEqual((res, calls, docked), ("done", [1], [1]))          # asked, not assumed empty

    def test_opened_and_empty_hold_still_sends_no_crate(self):
        st, io, now, runner = _at_test_dock(hold_items=0)
        runner.want_dock_after_crate = True
        calls, docked = [], []
        with mock.patch.object(lf.boat_dock, "send_shipping_crate", lambda io_arg, **kw: calls.append(1)), \
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: docked.append(1) or {"ok": True}), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: None):
            self.assertEqual(runner.step_once(st, [], now[0]), "done")
        self.assertEqual((calls, docked), ([], [1]))


class TestCastawayBounds(unittest.TestCase):
    """L-8 / L-9: the town Dockmaster's gump is closed after a delivery; clicks on a castaway are bounded."""

    CAST = "0x00810002"

    def test_dockmaster_gump_opened_for_a_delivery_with_nothing_to_ship_is_closed(self):
        st = _ship_state(256, 240, facing=2, hold_items=0)
        w = st["world"]
        w["mobiles"][f"0x{DM_SER:08X}"] = {"name": "Dockmaster", "x": 260, "y": 240, "z": 6, "notoriety": 7}
        w["labels"][f"0x{DM_SER:08X}"] = "Roderick the dockmaster"
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        dm = {"id": "pub_prevalia_south", "name": "Prevalia South", "kind": "public", "x": 260, "y": 240}
        runner.phase, runner.castaway_dock, runner.castaway_dest = "castaway", dm, (258, 240)
        runner.castaway_escort_town, runner.castaway_serial = "Prevalia", 0x00810002
        runner.route, runner.route_idx, runner.route_goal = [(258, 240)], 0, (258, 240)
        gump = {"serial": "0x08020002", "gump_id": f"0x{lf.boat_dock.GUMP_DOCKMASTER:08X}", "open": True,
                "layout": "", "lines": []}

        def server(pkt):                                    # the world model closes a gump on our own 0xB1
            if pkt[0] == 0xB1 and gump in w["gumps"]:
                w["gumps"].remove(gump)

        io.on_send = server
        with mock.patch.object(lf.boat_dock, "open_dockmaster", lambda io_arg, **kw: w["gumps"].append(gump)), \
                mock.patch.object(lf.boat_dock, "send_shipping_crate", side_effect=AssertionError("empty Hold")):
            self.assertEqual(runner.step_once(st, [], now[0]), "sail")
        self.assertEqual(runner.stats.castaways_rescued, 1)
        self.assertIsNone(lf.boat_dock.find_dockmaster_gump(w))
        self.assertIn(actions.gump_reply(0x08020002, lf.boat_dock.GUMP_DOCKMASTER, 0, "", ()), io.sent)

    def test_aboard_castaway_that_never_names_a_town_is_clicked_a_few_times_then_left(self):
        st = _ship_state(240, 240, facing=2)
        st["world"]["mobiles"][self.CAST] = {"name": "Nora the castaway", "x": 241, "y": 240, "z": -2,
                                             "notoriety": 7}
        st["world"]["boats"][f"0x{SHIP:08X}"]["passengers"].append(self.CAST)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.phase = "sail"
        _drive(runner, io, now, 160)                        # 40 s and more of ticks
        self.assertEqual(sum(1 for p in io.sent if p[0] == 0x09), lf.TOWN_CLICK_TRIES)
        self.assertIn(0x00810002, runner.skipped_castaways)


class TestOneItemUseATick(unittest.TestCase):
    """L-10: one item use a tick; a throw that waits for it is not counted."""

    def test_potion_spyglass_and_net_are_never_used_in_the_same_tick(self):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["self"]["hits"] = 30                    # a heal potion is due
        runner.last_spy_open_t = -1e9                       # and the Spyglass has to be reopened
        uses = []                                           # (tick, serial) of every item double-click
        tick = [0]
        io.on_send = lambda pkt: uses.append((tick[0], int.from_bytes(pkt[1:5], "big"))) if pkt[0] == 0x06 else None
        for tick[0] in range(40):
            if tick[0] == 4:
                st["world"]["self"]["hits"] = 100
            s, evs = runner.io.poll()
            throws_before = runner.fisher.throws
            runner.step_once(s, evs, now[0])
            mine = [ser for t, ser in uses if t == tick[0]]
            self.assertLessEqual(len(mine), 1, f"tick {tick[0]}: {[hex(x) for x in mine]}")
            self.assertEqual(runner.fisher.throws - throws_before, mine.count(SPOT_SER))
            now[0] += lf.TICK_S
        used = {ser for _, ser in uses}
        self.assertTrue({0x40000012, 0x40000100, SPOT_SER} <= used, [hex(x) for x in used])


def _corpse(st: dict, n_items: int, cser: int = 0x78C2E55E, at=(241, 241)) -> list[int]:
    """An opened sea-serpent corpse within reach holding `n_items` stacks of doubloons; their serials."""
    ck = f"0x{cser:08X}"
    st["world"]["items"][ck] = {"graphic": 0x2006, "x": at[0], "y": at[1], "z": -2, "container": None,
                                "name": "a sea serpent corpse"}
    sers = [0x40000500 + i for i in range(n_items)]
    for ser in sers:
        st["world"]["items"][f"0x{ser:08X}"] = {"graphic": fs.DOUBLOON_GRAPHIC, "container": ck, "amount": 40,
                                                "x": 50, "y": 60}
    st["world"]["containers"].append(ck)
    return sers


def _server_refuses(io: ScriptedIO, st: dict, how: str, log: list | None = None):
    """A server that takes nothing: "bounce" sends every dropped item back where it lay (a full container:
    "That container cannot hold more items."), "reject" refuses every lift (0x27)."""
    def on_send(pkt):
        if pkt[0] not in (0x07, 0x08):
            return
        ser = int.from_bytes(pkt[1:5], "big")
        if log is not None:
            log.append((pkt[0], ser))
        if how == "reject" and pkt[0] == 0x07:
            io.next_events.append({"ev": "lift_reject", "reason": 1})
        elif how == "bounce" and pkt[0] == 0x08:
            it = st["world"]["items"][f"0x{ser:08X}"]
            io.next_events.append({"ev": "item_seen", "serial": f"0x{ser:08X}", "container": it["container"]})

    io.on_send = on_send


class TestRefusedLoot(unittest.TestCase):
    """R-01 / R-11: loot the server refuses is given up in bounded time, and never holds a dock run back."""

    CSER = 0x78C2E55E

    def _fished_out_beside_corpse(self, n_items: int, how: str):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["items"].pop(f"0x{SPOT_SER:08X}")
        runner.fisher.throws = 3
        runner.fisher.fished_out = True
        _corpse(st, n_items)
        log = []
        _server_refuses(io, st, how, log)
        return st, io, now, runner, log

    def test_corpse_whose_every_item_is_refused_is_given_up_inside_the_tick_budget(self):
        for n_items in (1, 3, 5, 8):
            for how in ("bounce", "reject"):
                st, io, now, runner, log = self._fished_out_beside_corpse(n_items, how)
                res = _drive(runner, io, now, 400, until=lambda: runner.phase == "sail")
                what = (n_items, how)
                self.assertIn(self.CSER, runner.looted_corpses, what)
                self.assertEqual(res, "sail", what)                        # the fished-out spot is left
                self.assertLess(now[0] - 1000.0, 60.0, what)
                lifts = [ser for op, ser in log if op == 0x07]
                self.assertEqual(len(set(lifts)), n_items, what)           # every item was tried,
                self.assertLessEqual(len(lifts), n_items * lf.LIFT_FAILS_MAX, what)     # none more than a few times
                self.assertEqual(runner.stats.corpses_looted, 0, what)

    def test_corpse_left_on_the_way_is_given_up_too(self):
        st = _ship_state(240, 240, facing=2)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        _corpse(st, 5)
        _server_refuses(io, st, "bounce")
        runner.phase = "loot_corpse"
        runner.target_corpse = (self.CSER, (241, 241))
        res = _drive(runner, io, now, 400, until=lambda: runner.phase != "loot_corpse")
        self.assertNotEqual(res, "loot_corpse")
        self.assertIn(self.CSER, runner.looted_corpses)
        self.assertLess(now[0] - 1000.0, 60.0)

    def test_refused_corpse_never_keeps_a_must_dock_reason_waiting(self):
        dock = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 300, "y": 240}
        for phase in ("loot_corpse", "fish", "fight"):
            st, io, now, runner, log = self._fished_out_beside_corpse(5, "bounce")
            runner.phase = phase
            if phase == "loot_corpse":
                runner.target_corpse = (self.CSER, (241, 241))
            with mock.patch.object(lf.fc, "emergency_hull_retreat", return_value=True), \
                    mock.patch.object(lf.boat_dock, "pick_nearest_dock", return_value=(dock, (296, 240))):
                res = _drive(runner, io, now, 40, until=lambda: runner.phase == "to_dock")
            self.assertEqual(res, "to_dock", phase)
            self.assertLess(now[0] - 1000.0, 5.0, phase)                   # asked for at once, not after the loot

    def test_lifts_refused_for_coming_too_soon_do_not_stretch_a_tick_past_the_stop_window(self):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["items"].pop(f"0x{SPOT_SER:08X}")
        runner.fisher.throws = 3
        runner.fisher.fished_out = True
        stacks = [0x40000900 + i for i in range(9)]
        for ser in stacks:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": 0x09CC, "container": f"0x{PACK:08X}", "name": "a fish"}
        tries: dict[int, int] = {}

        def server(pkt):                                    # each item's first two lifts come "too soon"
            ser = int.from_bytes(pkt[1:5], "big")
            if pkt[0] == 0x07:
                tries[ser] = tries.get(ser, 0) + 1
                if tries[ser] < 3:
                    io.next_events.append({"ev": "lift_reject", "reason": lf.boat_dock.LIFT_REASON_WAIT})
            elif pkt[0] == 0x08:
                st["world"]["items"][f"0x{ser:08X}"]["container"] = f"0x{HOLD:08X}"

        io.on_send = server
        longest = 0.0
        for _ in range(200):
            s, evs = runner.io.poll()
            t0 = now[0]
            res = runner.step_once(s, evs, now[0])
            longest = max(longest, now[0] - t0)
            if res != "fish":
                break
            now[0] += lf.TICK_S
        self.assertEqual(res, "sail")
        self.assertTrue(all(st["world"]["items"][f"0x{ser:08X}"]["container"] == f"0x{HOLD:08X}" for ser in stacks))
        self.assertLess(longest, tw.SELF_STOP_S - 0.5)


class TestDumpBeforeCrate(unittest.TestCase):
    """R-06 / R-09 / R-10: the crate waits for the whole dump; an uncuttable fish or a full Hold doesn't starve it."""

    NETS = [0x40000C00 + i for i in range(4)]
    FISH = [0x40000C10 + i for i in range(5)]

    def _loaded_pack(self, st):
        pk = f"0x{PACK:08X}"
        for ser in self.NETS:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "hue": 1152,
                                                    "name": "special fishing net"}
        for ser in self.FISH:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": 0x09CC, "container": pk, "name": "a fish"}

    def _in_pack(self, st) -> list[int]:
        pk = f"0x{PACK:08X}"
        return [ser for ser in self.NETS + self.FISH if st["world"]["items"][f"0x{ser:08X}"]["container"] == pk]

    def _crate_patch(self, st, left: list):
        def crate(io_arg, **kw):
            left.append(self._in_pack(st))
            return {"ok": True, "message": "ok"}
        return mock.patch.object(lf.boat_dock, "send_shipping_crate", crate)

    def test_castaway_stop_ships_its_crate_only_once_the_whole_pack_is_in_the_hold(self):
        st = _ship_state(256, 240, facing=2, hold_items=3)
        w = st["world"]
        w["mobiles"][f"0x{DM_SER:08X}"] = {"name": "Dockmaster", "x": 260, "y": 240, "z": 6, "notoriety": 7}
        w["labels"][f"0x{DM_SER:08X}"] = "Roderick the dockmaster"
        self._loaded_pack(st)
        io = ScriptedIO(st)
        _server_moves(io, st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        dm = {"id": "pub_prevalia_south", "name": "Prevalia South", "kind": "public", "x": 260, "y": 240}
        runner.phase, runner.castaway_dock, runner.castaway_dest = "castaway", dm, (258, 240)
        runner.castaway_escort_town, runner.castaway_serial = "Prevalia", 0x00810002
        runner.route, runner.route_idx, runner.route_goal = [(258, 240)], 0, (258, 240)
        runner._prev_special_nets = 0
        left = []
        with self._crate_patch(st, left), mock.patch.object(lf.boat_dock, "open_dockmaster", lambda io_arg, **kw: None):
            res = _drive(runner, io, now, 60, until=lambda: runner.phase != "castaway")
        self.assertEqual(res, "sail")
        self.assertEqual(left, [[]])                                        # one crate, nothing left behind
        self.assertEqual(runner.stats.castaways_rescued, 1)
        self.assertEqual(runner.stats.crates_sent, 1)

    def test_opportunistic_crate_waits_for_the_dump_and_counts_no_net_twice(self):
        st = _ship_state(240, 240, facing=2, hold_items=3)
        self._loaded_pack(st)
        io = ScriptedIO(st)
        now = [1000.0]
        runner = _runner(io, now=now)
        runner.own_ship_serial = SHIP
        runner.hold_serial = HOLD
        runner.phase = "sail"
        dm = {"id": "allied_test", "name": "Test Dock", "kind": "allied", "x": 246, "y": 240}
        left = []

        def crate(io_arg, **kw):                             # the crate takes what is in the Hold
            left.append(self._in_pack(st))
            for k in [k for k, it in st["world"]["items"].items() if it.get("container") == f"0x{HOLD:08X}"]:
                st["world"]["items"].pop(k)
            return {"ok": True, "message": "ok"}

        with mock.patch.object(lf.boat_dock, "send_shipping_crate", crate), \
                mock.patch.object(lf.boat_dock, "is_friendly_dockmaster_nearby", return_value=dm):
            _drive(runner, io, now, 2)
            looted = runner.stats.special_nets_looted
            _server_moves(io, st)
            _drive(runner, io, now, 60, until=lambda: bool(left))
            _drive(runner, io, now, 8)
        self.assertEqual(left, [[]])
        self.assertEqual(runner.stats.special_nets_looted, looted)          # shipped nets are not new loot

    def test_nets_already_in_a_hold_read_for_the_first_time_are_not_counted_as_looted(self):
        # live 20261231 22:43: a run started aboard read its Hold for the first time and its tally jumped by 11
        st = _ship_state(240, 240, facing=2, hold_opened=False)
        hk, pk = f"0x{HOLD:08X}", f"0x{PACK:08X}"
        st["world"]["items"]["0x40000902"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "amount": 3,
                                               "name": "special fishing net : 3"}
        runner = _runner(ScriptedIO(st), now=[1000.0])
        runner.own_ship_serial, runner.hold_serial = SHIP, HOLD
        st["world"]["containers"] = []
        runner._track_special_nets_delta(st["world"], ME)
        runner._track_special_nets_delta(st["world"], ME)
        # the Hold is opened: the server sends what was in it all along
        st["world"]["items"]["0x40000901"] = {"graphic": fs.NET_GRAPHIC, "container": hk, "amount": 11,
                                               "name": "special fishing net : 11"}
        st["world"]["containers"] = [hk]
        runner._track_special_nets_delta(st["world"], ME)
        self.assertEqual(runner.stats.special_nets_looted, 0)
        st["world"]["items"]["0x40000902"].update(amount=4, name="special fishing net : 4")    # one looted
        runner._track_special_nets_delta(st["world"], ME)
        self.assertEqual(runner.stats.special_nets_looted, 1)

    def test_fish_the_scissors_never_cut_go_to_the_hold_uncut(self):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["self"].update(weight=300, stats={"weight_max": 450})
        st["world"]["target"] = {"active": False, "cursor_id": None, "cursor_type": None}
        fish_g = sorted(fs.EXOTIC_FISH_GRAPHICS)[0]
        fish = [0x40000700 + i for i in range(4)]
        for ser in fish:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": fish_g, "container": f"0x{PACK:08X}", "x": 44,
                                                    "y": 65, "z": 0, "name": "a barracuda"}
        cursor = [70]
        cuts = []

        def server(pkt):
            if pkt == actions.dclick(0x40000014):            # the scissors' cursor comes up ...
                cursor[0] += 1
                st["world"]["target"] = {"active": True, "cursor_id": cursor[0], "cursor_type": 0}
            elif pkt[0] == 0x6C:                             # ... and the fish stays whole
                cuts.append(int.from_bytes(pkt[7:11], "big"))
                st["world"]["target"] = {"active": False, "cursor_id": cursor[0], "cursor_type": 0}
            elif pkt[0] == 0x08:
                ser = int.from_bytes(pkt[1:5], "big")
                st["world"]["items"][f"0x{ser:08X}"]["container"] = f"0x{HOLD:08X}"
                st["world"]["self"]["weight"] -= 40

        io.on_send = server
        with mock.patch.object(lf.boat_dock, "pick_nearest_dock", side_effect=AssertionError("no dock trip")):
            _drive(runner, io, now, 240)
        self.assertLessEqual(len(cuts), len(fish) * lf.LIFT_FAILS_MAX)
        self.assertTrue(all(st["world"]["items"][f"0x{ser:08X}"]["container"] == f"0x{HOLD:08X}" for ser in fish))
        self.assertFalse(runner._unloading)
        self.assertEqual(runner.stats.exotic_cut, 0)                        # none was cut: none is counted

    def test_items_a_full_hold_refused_go_in_once_the_crate_has_emptied_it(self):
        st, io, now, runner = _at_test_dock()
        st["world"]["self"].update(weight=300, stats={"weight_max": 450})
        for ser in self.FISH:
            st["world"]["items"][f"0x{ser:08X}"] = {"graphic": 0x09CC, "container": f"0x{PACK:08X}", "name": "a fish"}
        full = [True]

        def server(pkt):
            if pkt[0] != 0x08:
                return
            ser = int.from_bytes(pkt[1:5], "big")
            it = st["world"]["items"][f"0x{ser:08X}"]
            if full[0]:                                      # "That container cannot hold more items."
                io.next_events.append({"ev": "item_seen", "serial": f"0x{ser:08X}", "container": it["container"]})
            else:
                it["container"] = f"0x{HOLD:08X}"
                st["world"]["self"]["weight"] -= 40

        io.on_send = server
        crates, docked = [], []

        def crate(io_arg, **kw):
            crates.append(1)
            full[0] = False
            return {"ok": True, "message": "ok"}

        with mock.patch.object(lf.boat_dock, "send_shipping_crate", crate), \
                mock.patch.object(lf.boat_dock, "dock_ship", lambda io_arg, **kw: docked.append(1) or {"ok": True}), \
                mock.patch.object(lf.home_mod, "for_character", lambda name: None):
            res = _drive(runner, io, now, 200, until=lambda: runner.phase != "dock")
        self.assertEqual((res, crates, docked), ("sail", [1], []))          # unloaded: the voyage goes on
        self.assertTrue(all(st["world"]["items"][f"0x{ser:08X}"]["container"] == f"0x{HOLD:08X}"
                            for ser in self.FISH))


class TestAnchoredFriend(unittest.TestCase):
    """V-09: a friend's ship that has sent no 0xF6 (anchored since it came into view) is no warship."""

    def _beside_anchored(self, crew: dict):
        st, io, now, runner = _fishing_at_spot()
        st["world"]["items"]["0x76B69726"] = {"graphic": 0x0010, "x": 258, "y": 240, "z": -5, "data_type": 2,
                                              "container": None}
        st["world"]["mobiles"].update(crew)
        return st, io, now, runner

    ALLY = {"0x00007001": {"name": "Guildmate", "x": 258, "y": 243, "z": -2, "graphic": 400, "notoriety": 2,
                           "flags": 0x20}}

    def test_ally_standing_on_an_anchored_ship_makes_it_a_hull_to_steer_round_only(self):
        st, io, now, runner = self._beside_anchored(self.ALLY)
        self.assertEqual([h.kind for h in runner._in_view_ship_hazards(st["world"], SHIP)], ["ship_hull"])
        self.assertEqual(_drive(runner, io, now, 12), "fish")
        self.assertEqual((runner.target_spot, runner.recent_spots), ((240, 232), []))

    def test_anchored_ship_with_no_friend_or_with_a_hostile_aboard_keeps_its_danger_zone(self):
        far_ally = {"0x00007001": dict(self.ALLY["0x00007001"], x=270, y=240)}      # ashore beside it, not aboard
        hostile = dict(self.ALLY, **{"0x00007002": {"name": "Blackbeard", "x": 258, "y": 238, "z": -2,
                                                    "graphic": 400, "notoriety": 6, "flags": 0x20}})
        for crew in ({}, far_ally, hostile):
            st, io, now, runner = self._beside_anchored(crew)
            self.assertEqual(sorted(h.kind for h in runner._in_view_ship_hazards(st["world"], SHIP)),
                             ["npc_ship", "ship_hull"], crew)


if __name__ == "__main__":
    unittest.main()
