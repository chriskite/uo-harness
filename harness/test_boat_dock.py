"""Offline unit tests for harness/boat_dock.py (Phase F3)."""
import os
import sys
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import boat_dock as bd  # noqa: E402
import combat  # noqa: E402
import fishing_combat as fc  # noqa: E402
import fishing_spot as fs  # noqa: E402
import healing  # noqa: E402
import humanize  # noqa: E402
import ocean_nav  # noqa: E402
import uomap  # noqa: E402

ME = 0x00104A60
PACK = 0x445E9F92
DM_SER = 0x0078D1EF


class FakeIO:
    """Deterministic fake LinkIO driving Dockmaster / Launch / Crate / Dock sequences."""

    def __init__(self, states_and_events):
        self.queue = list(states_and_events)
        self.sent = []
        self.last_st = self.queue[0][0]

    def send(self, pkt: bytes):
        self.sent.append(pkt)

    def poll(self):
        if self.queue:
            st, evs = self.queue.pop(0)
            self.last_st = st
            return st, evs
        return self.last_st, []


def _land_state(gumps=()):
    return {
        "world": {
            "self": {"serial": f"0x{ME:08X}", "x": 4154, "y": 1425, "z": 6, "map": 0},
            "mobiles": {
                f"0x{DM_SER:08X}": {"name": "BigDockEnergy", "x": 4156, "y": 1425, "z": 6, "notoriety": 7},
            },
            "labels": {f"0x{DM_SER:08X}": "BigDockEnergy the dockmaster"},
            "items": {
                f"0x{PACK:08X}": {"graphic": 0x0E75, "container": f"0x{ME:08X}", "layer": 0x15},
            },
            "gumps": list(gumps),
            "boats": {},
        }
    }


REAL_DOCKED_GUMP = {
    "serial": "0x08020001",
    "gump_id": f"0x{bd.GUMP_DOCKMASTER:08X}",
    "open": True,
    "lines": [
        "Guide", "Dockmaster", "Docked Ships on Account", "Infamy", "0",
        "Sort by Ship Value", "Launch", "10", "Prom Night", "Inspect",
        "Medium Dragonship", "Ship Value", "15,600", "Retrieve Deed", "Add Ship Deed to Dock",
    ],
    "layout": (
        "{ button 14 15 2094 2095 1 0 1 }"
        "{ button 41 111 2151 2154 1 0 10 }{ text 90 111 1152 8 }{ text 90 130 2036 10 }{ text 250 130 2036 12 }"
        "{ button 171 142 2118 2117 1 0 20 }{ button 465 111 2151 2154 1 0 30 }"
        "{ button 39 515 4011 4013 1 0 6 }"
    ),
}

REAL_ONBOARD_GUMP = {
    "serial": "0x08020002",
    "gump_id": f"0x{bd.GUMP_DOCKMASTER:08X}",
    "open": True,
    "lines": ["Guide", "Dockmaster", "Docked Ships on Account", "Infamy", "0",
              "Sort by Ship Value", "Add Ship Deed to Dock", "Dock Ship", "Shipping Crate"],
    "layout": (
        "{ button 39 515 4011 4013 1 0 6 }"
        "{ button 241 515 4020 4022 1 0 7 }"
        "{ button 369 515 4029 4031 1 0 8 }"
    ),
}


# BigDockEnergy's context menu as the server sent it (0xBF 0x14; 20261230_173243, serial 0x0078D1EF): entry 1 opens
# the Dockmaster gump. A town Dockmaster's has three more entries after it (same session, serial 0x0011A32F).
REAL_DM_MENU = [
    {"cliloc": 3006123, "index": 0, "flags": 0},
    {"cliloc": 3006328, "index": 1, "flags": 0},
]
# The server's lines after `Shipping Crate` (button 8), each with the gump sent again (20261230_215327 / 233551)
CRATE_SENT = ("You pay 250 gold to have your ship's hold contents transported to your house. The shipping crate is "
              "now at your house's shipping crate tile location (3573, 3249, 6).")
CRATE_EMPTY = "Your ship's hold does not have any items capable of being transported to your house."
CRATE_NOT_STATIONARY = "The ship has not been stationary long enough to use this feature. You must wait 2 seconds."
DOCK_NOT_STATIONARY = "The ship has not been stationary long enough to dock. You must wait 2 seconds."
DOCKED = "You dock the ship at the dockmaster. You may now access this ship in the future at any dockmaster."
LAUNCH_COOLDOWN = "You have traveled too recently and must wait another 2 minutes 50 seconds before you may launch a ship."
SYSTEM = {"serial": 0xFFFFFFFF, "name": "System", "type": 0}


class DockIO:
    """A Dockmaster as the server answers him: the double-click (0x06) and the context-menu pick (0xBF 0x15, after
    its 0xBF 0x13 was answered with `menu`) open `gump`; a gump button is answered with the next of `replies`
    (text, gump sent again?), after `on_button(button)` did what the button does to the world, and the client's own
    close of the gump it answered.
    `save=(clock, seconds)`: a world save begins as the next packet that asks the server something goes out (its
    start line, as the captures have it); the server answers that packet, and any after it, only with the save's
    end line, `seconds` later (the captured saves: 2.9-3.7 s)."""

    def __init__(self, st, *, menu=REAL_DM_MENU, dclick_opens=True, gump=REAL_ONBOARD_GUMP, replies=(),
                 on_button=None, save=None):
        self.st = st
        self.menu = menu
        self.dclick_opens = dclick_opens
        self.gump = gump
        self.replies = list(replies)
        self.on_button = on_button
        self.save = save
        self.saved = False    # the one save has begun
        self.save_end = None
        self.deferred = []    # the server's answers held back by the save
        self.sent = []
        self.pending = []
        self.picked = []      # context-menu entry indexes picked
        self.buttons = []     # gump buttons pressed (0 = closed)

    def poll(self):
        if self.save_end is not None and self.save[0]() >= self.save_end:
            self.save_end = None
            self.pending.append({"ev": "speech_heard", **SYSTEM,
                                 "text": f"World save complete. The entire process took {self.save[1]:.1f} seconds."})
            for answer in self.deferred:
                answer()
            self.deferred = []
        evs, self.pending = self.pending, []
        return self.st, evs

    def _server(self, answer):
        """The server's answer to a packet: at once, or at the end of the save that swallowed the packet."""
        if self.save is not None and not self.saved:
            self.saved = True
            self.save_end = self.save[0]() + self.save[1]
            self.pending.append({"ev": "speech_heard", "text": "The world is saving, please wait.", **SYSTEM})
        if self.save_end is not None:
            self.deferred.append(answer)
        else:
            answer()

    def _open(self):
        self.st["world"]["gumps"] = [self.gump]

    def send(self, pkt: bytes):
        self.sent.append(pkt)
        op = pkt[0]
        if op == 0x06 and self.dclick_opens:
            self._server(self._open)
        elif op == 0xBF:
            sub = int.from_bytes(pkt[3:5], "big")
            if sub == 0x13 and self.menu is not None:
                popup = {"ev": "popup", "serial": int.from_bytes(pkt[5:9], "big"), "entries": self.menu}
                self._server(lambda: self.pending.append(popup))
            elif sub == 0x15:
                self.picked.append(int.from_bytes(pkt[9:11], "big"))
                self._server(self._open)
        elif op == 0xB1:
            button = int.from_bytes(pkt[11:15], "big")
            self.buttons.append(button)
            self.st["world"]["gumps"] = []
            if button:
                self._server(lambda: self._pressed(button))

    def _pressed(self, button: int):
        if self.on_button is not None:
            self.on_button(button)
        if self.replies:
            text, again = self.replies.pop(0)
            self.pending.append({"ev": "speech_heard", "text": text, **SYSTEM})
            if again:
                self._open()

    def subs(self):
        """The 0xBF subcommands sent, in order."""
        return [int.from_bytes(p[3:5], "big") for p in self.sent if p[0] == 0xBF]


class HomeIO:
    """Logan's House as the server answers there: a container's double-click shows its `contents`; a name query
    (0xFF sub 9) is answered with a `names` event from `names`; a lift (0x07) is refused the server's way (its
    line and a 0x27 of reason 5, the item left where it was) while `refuse[serial]` lifts remain, else taken; a
    drop (0x08) moves the item held (into `consumes`: gone, as the Bank Deposit Safe takes it; into `full`: refused
    the server's way, its line and the item sent back, 0x25, in the container it came from). `orphans`: drops
    sent with nothing held, which no client sends. The scissors' double-click raises their cursor (0x9999) as an
    event (`scissors_cursor="event"`), in the state that many polls later (an int), or not at all (None).
    `save=(clock, seconds)`: a world save begins as the next container open or name query goes out, and the
    server answers those only with the save's end line (as DockIO's)."""

    def __init__(self, world, *, contents=None, names=None, refuse=None, consumes=(), full=(),
                 scissors_cursor="event", save=None):
        self.world = world
        self.save = save
        self.saved = False
        self.save_end = None
        self.deferred = []
        self.contents = contents or {}
        self.names = names or {}
        self.refuse = dict(refuse or {})
        self.consumes = set(consumes)
        self.full = set(full)
        self.scissors_cursor = scissors_cursor
        self.cursor_in = None     # polls until the scissors' cursor shows in the state
        self.bounced = []         # serials of the drops the server refused
        self.sent = []
        self.pending = []
        self.held = None
        self.lifts = []
        self.drops = []       # (serial, container) of the drops that moved an item
        self.orphans = []
        self.queried = []     # serials of the name queries
        self.carved = []
        self.cuts = []        # (serial, x, y, z, graphic) of the scissors' targets
        self.on_drop = None

    def poll(self):
        if self.cursor_in is not None:
            self.cursor_in -= 1
            if self.cursor_in <= 0:
                self.cursor_in = None
                self.world["target"] = {"active": True, "cursor_id": 0x9999, "cursor_type": 0}
        if self.save_end is not None and self.save[0]() >= self.save_end:
            self.save_end = None
            self.pending.append({"ev": "speech_heard", **SYSTEM,
                                 "text": f"World save complete. The entire process took {self.save[1]:.1f} seconds."})
            for answer in self.deferred:
                answer()
            self.deferred = []
        evs, self.pending = self.pending, []
        return {"world": self.world, "movement": {"pos": [3575, 3251, 6]}}, evs

    def _server(self, answer):
        """The server's answer to a packet: at once, or at the end of the save that swallowed the packet."""
        if self.save is not None and not self.saved:
            self.saved = True
            self.save_end = self.save[0]() + self.save[1]
            self.pending.append({"ev": "speech_heard", "text": "The world is saving, please wait.", **SYSTEM})
        if self.save_end is not None:
            self.deferred.append(answer)
        else:
            answer()

    def _show(self, key: str):
        if key not in self.world["containers"]:
            self.world["containers"].append(key)
            self.world["items"].update(self.contents[key])

    def _name(self, asked: list):
        entries = [{"serial": s, "name": self.names[s]} for s in asked if s in self.names]
        for e in entries:
            self.world["items"][f"0x{e['serial']:08X}"]["name"] = e["name"]
        if entries:
            self.pending.append({"ev": "names", "count": len(entries), "entries": entries})

    def send(self, pkt: bytes):
        self.sent.append(pkt)
        op, items = pkt[0], self.world["items"]
        ser = int.from_bytes(pkt[1:5], "big")
        key = f"0x{ser:08X}"
        if op == 0x06:
            if key in self.contents and key not in self.world["containers"]:
                self._server(lambda: self._show(key))
            elif (items.get(key) or {}).get("graphic") == fs.SCISSORS_GRAPHIC:
                if self.scissors_cursor == "event":
                    self.pending.append({"ev": "target", "active": True, "cursor_id": 0x9999, "cursor_type": 0})
                elif self.scissors_cursor is not None:
                    self.cursor_in = self.scissors_cursor
            elif (items.get(key) or {}).get("graphic") in fs.CARVABLE_FISH_GRAPHICS:
                self.carved.append(ser)
                items[key]["graphic"] = fs.RAW_FISH_FILLET_GRAPHIC
        elif op == 0xFF:
            asked = [int.from_bytes(pkt[10 + 4 * i:14 + 4 * i], "big") for i in range(int.from_bytes(pkt[8:10], "big"))]
            self.queried += asked
            self._server(lambda: self._name(asked))
        elif op == 0x07:
            self.lifts.append(ser)
            if self.refuse.get(ser, 0) > 0:
                self.refuse[ser] -= 1
                self.pending += [{"ev": "speech_heard", "text": combat.TEXT_LIFT_WAIT, **SYSTEM},
                                 {"ev": "lift_reject", "reason": 5}]
            else:
                self.held = ser
        elif op == 0x08:
            dest = int.from_bytes(pkt[18:22], "big")
            if self.held != ser:
                self.orphans.append(ser)
                return
            self.held = None
            if dest in self.full:
                self.bounced.append(ser)
                self.pending += [
                    {"ev": "speech_heard", "text": "That container cannot hold more items.", **SYSTEM},
                    {"ev": "item_seen", "serial": ser, "graphic": items[key]["graphic"],
                     "container": int(items[key]["container"], 16)},
                ]
                return
            self.drops.append((ser, dest))
            if dest in self.consumes:
                items.pop(key, None)
            else:
                items[key]["container"] = f"0x{dest:08X}"
            if self.on_drop is not None:
                self.on_drop(ser, dest)
        elif op == 0x6C:
            tser = int.from_bytes(pkt[7:11], "big")
            self.cuts.append((tser, int.from_bytes(pkt[11:15], "big"), int.from_bytes(pkt[15:19], "big"),
                              int.from_bytes(pkt[19:23], "big", signed=True), int.from_bytes(pkt[23:27], "big")))
            items[f"0x{tser:08X}"]["graphic"] = fs.RAW_FISH_FILLET_GRAPHIC


def _fake_time(start: float):
    """(clock, sleep) of a clock that only sleeping moves."""
    now = [start]
    return (lambda: now[0]), (lambda dt: now.__setitem__(0, now[0] + dt))


class TestBoatDock(unittest.TestCase):
    def setUp(self):
        # every wait at its fixed floor (humanize's "off" profile); the spread has its own test
        patcher = mock.patch.object(bd, "_HUMAN", humanize.Human("off"))
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_parse_dockmaster_gump_and_wait_seconds(self):
        dg = bd.parse_dockmaster_gump(REAL_DOCKED_GUMP)
        self.assertEqual(dg.infamy, 0)
        self.assertFalse(dg.can_dock)
        self.assertFalse(dg.can_shipping_crate)
        self.assertEqual(len(dg.ships), 1)
        self.assertEqual(dg.ships[0].name, "Prom Night")
        self.assertEqual(dg.ships[0].ship_type, "Medium Dragonship")
        self.assertEqual(dg.ships[0].launch_button, 10)

        og = bd.parse_dockmaster_gump(REAL_ONBOARD_GUMP)
        self.assertTrue(og.can_dock)
        self.assertTrue(og.can_shipping_crate)
        self.assertEqual(og.ships, [])

        self.assertEqual(bd.parse_wait_seconds("You have traveled too recently and must wait another 2 minutes and 15 seconds before you may launch a ship."), 135.0)
        self.assertEqual(bd.parse_wait_seconds("The ship has not been stationary long enough to dock. You must wait 2 seconds."), 2.0)
        self.assertEqual(bd.parse_wait_seconds("You must wait 1 minute before doing that."), 60.0)
        self.assertIsNone(bd.parse_wait_seconds("You launch the ship."))

    def test_resolve_launch_dock_dtf_and_any_tome_dock(self):
        t_dtf = bd.resolve_launch_dock("dtf")
        self.assertEqual(t_dtf.method, "dtf_walk")
        self.assertEqual(t_dtf.dock["id"], "allied_dtf_gh")

        t_wh = bd.resolve_launch_dock("Winter Harbor")
        self.assertEqual(t_wh.method, "dtf_tome_recall")
        self.assertIn("Winter Harbor", t_wh.rune_name)
        self.assertIn(t_wh.tome_title, bd.DTF_DOCK_TOME_TITLES)

        t_sh = bd.resolve_launch_dock("Shelter Island")
        self.assertEqual(t_sh.method, "dtf_tome_recall")
        self.assertEqual(t_sh.dock["id"], "pub_shelter_island")

    def test_launch_handles_cooldown_then_succeeds(self):
        now = [100.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        waits = []
        io = FakeIO([
            (_land_state(), []),                                   # poll before open -> dclick DM
            (_land_state([REAL_DOCKED_GUMP]), []),                 # gump opens -> click launch (btn 10)
            (_land_state(), [{"ev": "speech_heard", "text": "You have traveled too recently and must wait another 3 seconds before you may launch a ship."}]),
            # During cooldown sleep (4s -> 4 polls)
            (_land_state(), []), (_land_state(), []), (_land_state(), []), (_land_state(), []),
            # Retry open & launch -> succeeds!
            (_land_state(), []),
            (_land_state([REAL_DOCKED_GUMP]), []),
            (_land_state(), [{"ev": "speech_heard", "text": "You launch the ship."}]),
        ])
        res = bd.launch_ship(io, "Prom Night", on_wait=lambda r, s, e: waits.append(r), clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        self.assertEqual(res["ship"], "Prom Night")
        self.assertGreater(len(waits), 0)
        # Sent two dclicks (0x06) and two gump responses (0xB1)
        self.assertEqual([p[0] for p in io.sent], [0x06, 0xB1, 0x06, 0xB1])

    def test_launch_answers_0x6c_placement_cursor_and_retries_blocked_tile(self):
        now = [150.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        def _st(gumps=(), cursor_id=None):
            s = _land_state(gumps)
            if cursor_id is not None:
                s["world"]["target"] = {"active": True, "cursor_id": cursor_id, "cursor_type": 0}
            return s

        io = FakeIO([
            (_st([REAL_DOCKED_GUMP]), []),
            (_st(cursor_id=0x02BC9001), []),
            (_st(), [{"ev": "speech_heard", "text": "A ship cannot be placed there. You must try another location."}]),
            (_st([REAL_DOCKED_GUMP]), []),
            (_st(cursor_id=0x02BC9002), []),
            (_st(), [{"ev": "speech_heard", "text": "You launch the ship."}]),
        ])
        res = bd.launch_ship(io, "Prom Night", clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        # B1 Launch -> 6C target_xyz (1st tile) -> B1 Launch -> 6C target_xyz (2nd tile)
        self.assertEqual([p[0] for p in io.sent], [0xB1, 0x6C, 0xB1, 0x6C])
        # The two 0x6C target coordinates must differ!
        t1 = (int.from_bytes(io.sent[1][11:15], "big"), int.from_bytes(io.sent[1][15:19], "big"))
        t2 = (int.from_bytes(io.sent[3][11:15], "big"), int.from_bytes(io.sent[3][15:19], "big"))
        self.assertNotEqual(t1, t2)

    def test_shipping_crate_and_dock_ship_retry_stationary_wait(self):
        now = [200.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        # Shipping crate succeeds on the second press (the ship had just stopped); the gump the server sends back
        # with its answer is used for the second press and closed after the crate went out
        io_crate = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[(CRATE_NOT_STATIONARY, True), (CRATE_SENT, True)])
        r1 = bd.send_shipping_crate(io_crate, clock=clock, sleep=sleep)
        self.assertTrue(r1["ok"])
        self.assertEqual(r1["message"], CRATE_SENT)
        self.assertEqual(io_crate.buttons, [bd.BTN_SHIPPING_CRATE, bd.BTN_SHIPPING_CRATE, 0])
        self.assertEqual([p[0] for p in io_crate.sent], [0xB1, 0xB1, 0xB1])
        self.assertIsNone(bd.find_dockmaster_gump(r1["state"]["world"]))

        # ... and left open for a Dock Ship click that follows at once
        io_keep = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[(CRATE_SENT, True)])
        self.assertTrue(bd.send_shipping_crate(io_keep, keep_open=True, clock=clock, sleep=sleep)["ok"])
        self.assertEqual(io_keep.buttons, [bd.BTN_SHIPPING_CRATE])

        # Dock ship hits 2s stationary wait then succeeds on retry; the server sends the gump back with both
        # answers (20261230_205751 / 215327), and the one after "You dock the ship" is closed, not left for a
        # later open_dockmaster at another Dockmaster to answer
        io_dock = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[(DOCK_NOT_STATIONARY, True), (DOCKED, True)])
        r2 = bd.dock_ship(io_dock, clock=clock, sleep=sleep)
        self.assertTrue(r2["ok"])
        self.assertEqual(r2["message"], DOCKED)
        self.assertEqual(io_dock.buttons, [bd.BTN_DOCK_SHIP, bd.BTN_DOCK_SHIP, 0])
        self.assertIsNone(bd.find_dockmaster_gump(r2["state"]["world"]))

    def test_dockmaster_actions_given_up_close_the_gump_the_server_sent_back(self):
        clock, sleep = _fake_time(220.0)

        # Dock Ship: an answer it doesn't know (the gump back with it) -> DockError, gump closed
        io_dock = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[("The ship cannot be docked right now.", True)])
        with self.assertRaises(bd.DockError):
            bd.dock_ship(io_dock, clock=clock, sleep=sleep)
        self.assertEqual(io_dock.buttons, [bd.BTN_DOCK_SHIP, 0])
        self.assertEqual(io_dock.st["world"]["gumps"], [])
        # ... while "too far away" brings no gump back: nothing to close, the caller closes in and tries again
        io_far = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[("That dockmaster is too far away.", False)])
        with self.assertRaises(bd.DockTooFarError):
            bd.dock_ship(io_far, clock=clock, sleep=sleep)
        self.assertEqual(io_far.buttons, [bd.BTN_DOCK_SHIP])

        # Launch: the ship isn't on the list -> the gump just opened is closed
        io_none = DockIO(_land_state([REAL_DOCKED_GUMP]), gump=REAL_DOCKED_GUMP)
        with self.assertRaises(bd.DockError):
            bd.launch_ship(io_none, "Flying Dutchman", clock=clock, sleep=sleep)
        self.assertEqual(io_none.buttons, [0])
        self.assertEqual(io_none.st["world"]["gumps"], [])
        # Launch: a cooldown longer than the caller's budget (the server's line of 20261230_173243, gump back)
        io_cd = DockIO(_land_state([REAL_DOCKED_GUMP]), gump=REAL_DOCKED_GUMP, replies=[(LAUNCH_COOLDOWN, True)])
        with self.assertRaises(bd.DockError):
            bd.launch_ship(io_cd, "Prom Night", max_cooldown_wait_s=60.0, clock=clock, sleep=sleep)
        self.assertEqual(io_cd.buttons, [10, 0])
        self.assertEqual(io_cd.st["world"]["gumps"], [])

    def test_startup_opens_the_hold_of_our_ship_not_a_nearer_one_alongside(self):
        # The pieces of a Medium Dragonship's multi as the client's multi.mul has them, facing north (0x0C) and
        # south (0x0E): one string a row, '#' a piece; the Hold's hatch stands in the hole at the bow (row -4
        # north, +4 south), the mast in the one at (0, 0)
        north = (-5, ["..#..", ".#.#.", ".###.", ".###.", "#####", ".#.##", "#####", "#####", ".###.", ".###.",
                      ".##..", "..#.."])
        south = (-6, ["..#..", ".#.#.", ".###.", ".###.", "#####", "#####", ".#.##", "#####", "####.", ".###.",
                      ".#.#.", "..#.."])

        def pieces(multi_id, *_a):
            top, rows = {0x0C: north, 0x0E: south}[multi_id]
            return tuple((dx - 2, top + i, 0, 0x3E00) for i, row in enumerate(rows)
                         for dx, c in enumerate(row) if c == "#")

        ship, ours, neighbour, theirs = 0x753A1A16, 0x7F0000A1, 0x7F0000B0, 0x7F0000B1
        me_key = f"0x{ME:08X}"

        def aboard(boats=None):
            """Prom Night at (4200, 1300) facing north, Logan astern at deck (0, +3), her hatch at the bow 7
            tiles from him; a ship moored alongside 5 tiles east facing south, its hatch 5 tiles from him."""
            st = _land_state()
            w = st["world"]
            w["self"].update(x=4200, y=1303, z=-2)
            w["mobiles"] = {}
            w["items"][f"0x{ship:08X}"] = {"graphic": 0x0C, "x": 4200, "y": 1300, "z": -5, "data_type": 2}
            w["items"][f"0x{ours:08X}"] = {"graphic": 0x3EAE, "x": 4200, "y": 1296, "z": -5}
            w["items"][f"0x{neighbour:08X}"] = {"graphic": 0x0E, "x": 4205, "y": 1300, "z": -5, "data_type": 2}
            w["items"][f"0x{theirs:08X}"] = {"graphic": 0x3EB9, "x": 4205, "y": 1304, "z": -5}
            w["boats"] = boats or {}
            return st

        class ShipIO:
            def __init__(self, st):
                self.st, self.sent = st, []

            def poll(self):
                return self.st, []

            def send(self, pkt: bytes):
                self.sent.append(pkt)

            def opened(self):
                return [int.from_bytes(p[1:5], "big") for p in self.sent if p[0] == 0x06]

        clock, sleep = _fake_time(270.0)
        with mock.patch.object(uomap, "multi_components", pieces):
            # Just launched, nothing has moved: no 0xF6 names our ship, her footprint under our feet does
            io = ShipIO(aboard())
            self.assertEqual(fs.find_hold(io.st["world"], None, (4200, 1303)), theirs)   # the nearest: not ours
            res = bd.startup_ship(io, clock=clock, sleep=sleep)
            self.assertEqual(res["hold"], ours)
            self.assertEqual(io.opened(), [ours])

            # Under way: the 0xF6 that carries us lists her hatch
            moved = {f"0x{ship:08X}": {"x": 4200, "y": 1300, "facing": 0, "passengers": [me_key, f"0x{ours:08X}"]},
                     f"0x{neighbour:08X}": {"x": 4205, "y": 1300, "facing": 4, "passengers": [f"0x{theirs:08X}"]}}
            io = ShipIO(aboard(moved))
            res = bd.startup_ship(io, clock=clock, sleep=sleep)
            self.assertEqual((res["hold"], io.opened()), (ours, [ours]))

            # Standing on the pier between them, aboard neither: no Hold is ours, none is opened
            io = ShipIO(aboard())
            io.st["world"]["self"].update(x=4203, y=1308)
            res = bd.startup_ship(io, clock=clock, sleep=sleep)
            self.assertEqual((res["hold"], io.opened()), (None, []))

    def test_startup_and_fish_cutting_gaps_keep_the_floor_and_vary(self):
        now = [260.0]
        clock, sleep = (lambda: now[0]), (lambda dt: now.__setitem__(0, now[0] + dt))
        world = _land_state()["world"]
        pk = f"0x{PACK:08X}"
        for i in range(12):
            world["items"][f"0x4000050{i:X}"] = {"graphic": 0x09CC, "amount": 1, "container": pk}
        sent_t = []

        class TimedIO:
            def poll(self):
                return {"world": world}, []

            def send(self, pkt: bytes):
                sent_t.append((pkt[0], now[0]))

        with mock.patch.object(bd, "_HUMAN", humanize.Human("normal", seed=20261231)):
            bd.startup_ship(TimedIO(), clock=clock, sleep=sleep)
            bd.carve_and_cut_fish_in_pack(TimedIO(), cut_exotic=False, clock=clock, sleep=sleep)
        says = [t for op, t in sent_t if op == 0x03]
        uses = [t for op, t in sent_t if op == 0x06]
        self.assertEqual((len(says), len(uses)), (len(bd.STARTUP_COMMANDS), 12))
        for times, floor in ((says, bd.STARTUP_GAP_S), (uses, bd.ITEM_USE_GAP_S)):
            gaps = [b - a for a, b in zip(times, times[1:])]
            self.assertGreaterEqual(min(gaps), floor)
            self.assertGreater(len({round(g, 3) for g in gaps}), len(gaps) // 2)      # no fixed interval
            self.assertLess(max(gaps), floor + 0.35)

    def test_shipping_crate_empty_hold_and_unknown_answer_are_told_apart(self):
        clock, sleep = _fake_time(250.0)

        # An empty Hold (the server's line of 20261230_215327, the gump sent again): no crate, said so, gump closed
        io_empty = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[(CRATE_EMPTY, True)])
        res = bd.send_shipping_crate(io_empty, clock=clock, sleep=sleep)
        self.assertFalse(res["ok"])
        self.assertTrue(res["empty"])
        self.assertEqual(res["reason"], "empty")
        self.assertEqual(io_empty.buttons, [bd.BTN_SHIPPING_CRATE, 0])
        self.assertIsNone(bd.find_dockmaster_gump(res["state"]["world"]))

        # An answer it doesn't know: the error carries the server's line, and the gump isn't left open
        line = "You must own a house or inn room to use this feature."
        io_odd = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[(line, True)])
        with self.assertRaises(bd.DockError) as cm:
            bd.send_shipping_crate(io_odd, clock=clock, sleep=sleep)
        self.assertNotIsInstance(cm.exception, bd.DockTooFarError)
        self.assertIn(line, str(cm.exception))
        self.assertEqual(io_odd.buttons, [bd.BTN_SHIPPING_CRATE, 0])

        # "too far away" (no gump comes back with it) still asks the caller to close in
        io_far = DockIO(_land_state([REAL_ONBOARD_GUMP]), replies=[("That dockmaster is too far away.", False)])
        with self.assertRaises(bd.DockTooFarError):
            bd.send_shipping_crate(io_far, clock=clock, sleep=sleep)
        self.assertEqual(io_far.buttons, [bd.BTN_SHIPPING_CRATE])

    def test_open_dockmaster_picks_the_menu_entry_only_from_the_servers_menu(self):
        def far_state():
            st = _land_state()
            st["world"]["self"].update(x=4146)        # 10 tiles from BigDockEnergy: beyond the double-click's range
            return st

        # The menu comes: 0x09 + 0xBF 0x13 back to back, then the pick of its Dockmaster entry, and the gump opens
        clock, sleep = _fake_time(300.0)
        io = DockIO(far_state())
        dg, _, evs = bd.open_dockmaster(io, clock=clock, sleep=sleep)
        self.assertTrue(dg.can_shipping_crate)
        self.assertEqual([p[0] for p in io.sent], [0x09, 0xBF, 0xBF])
        self.assertEqual(io.subs(), [0x13, 0x15])
        self.assertEqual(io.picked, [1])
        self.assertTrue(any(e.get("ev") == "popup" for e in evs))
        self.assertGreater(clock(), 300.0 + 0.1)      # the pick waited for the menu and a reader's moment

        # The menu never comes (the Dockmaster went out of reach): no pick of a menu the server never opened
        io_none = DockIO(far_state(), menu=None)
        t0 = clock()
        with self.assertRaises(bd.DockError):
            bd.open_dockmaster(io_none, clock=clock, sleep=sleep)
        self.assertEqual(io_none.subs(), [0x13])
        self.assertEqual(io_none.picked, [])
        self.assertLess(clock() - t0, bd.POPUP_WAIT_S + 1.0)

        # A menu without the Dockmaster entry (another mobile's): nothing is picked by position
        io_other = DockIO(far_state(), menu=[{"cliloc": 3006123, "index": 0, "flags": 0},
                                             {"cliloc": 1095564, "index": 1, "flags": 0}])
        with self.assertRaises(bd.DockError):
            bd.open_dockmaster(io_other, clock=clock, sleep=sleep)
        self.assertEqual(io_other.subs(), [0x13])

        # In reach, a double-click the server didn't answer falls back to the menu, picked the same way
        io_deaf = DockIO(_land_state(), dclick_opens=False)
        bd.open_dockmaster(io_deaf, clock=clock, sleep=sleep)
        self.assertEqual([p[0] for p in io_deaf.sent], [0x06, 0x09, 0xBF, 0xBF])
        self.assertEqual(io_deaf.picked, [1])

    def _aboard_state(self):
        """Logan aboard Prom Night beside the Dockmaster, the onboard gump open: (state, boat key)."""
        st = _land_state([REAL_ONBOARD_GUMP])
        st["world"]["boats"] = {"0x40C0FFEE": {"x": 4150, "y": 1420, "z": -5, "facing": 0,
                                                 "passengers": [f"0x{ME:08X}"]}}
        return st, "0x40C0FFEE"

    def test_dockmaster_waits_hold_through_a_world_save(self):
        # A world save (3.2 s, as every captured one longer than the old 2-3 s waits) swallows the packet; the
        # server answers it with the save's end line, and that answer is what counts
        def far_state():
            st = _land_state()
            st["world"]["self"].update(x=4146)
            return st

        # ... the context-menu request: the menu comes with the save's end and is picked then
        clock, sleep = _fake_time(700.0)
        io = DockIO(far_state(), save=(clock, 3.2))
        dg, _, _ = bd.open_dockmaster(io, clock=clock, sleep=sleep)
        self.assertTrue(dg.can_dock)
        self.assertEqual(io.subs(), [0x13, 0x15])
        self.assertEqual(io.picked, [1])
        self.assertGreaterEqual(clock() - 700.0, 3.2)

        # ... the double-click in reach: its gump comes with the save's end, no second way of opening is tried
        clock, sleep = _fake_time(720.0)
        io = DockIO(_land_state(), save=(clock, 3.2))
        bd.open_dockmaster(io, clock=clock, sleep=sleep)
        self.assertEqual([p[0] for p in io.sent], [0x06])

        # ... the Dock Ship click: the ship is docked at the save's end, and that is the result
        clock, sleep = _fake_time(740.0)
        st, boat = self._aboard_state()
        io = DockIO(st, save=(clock, 3.2), replies=[(DOCKED, True)], on_button=lambda b: st["world"]["boats"].clear())
        res = bd.dock_ship(io, clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        self.assertEqual(res["message"], DOCKED)
        self.assertEqual(io.buttons, [bd.BTN_DOCK_SHIP, 0])

        # ... the Shipping Crate click: the crate went out once, and is reported sent, not asked for again
        clock, sleep = _fake_time(760.0)
        st, _ = self._aboard_state()
        io = DockIO(st, save=(clock, 3.4), replies=[(CRATE_SENT, True)])
        res = bd.send_shipping_crate(io, clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        self.assertEqual(io.buttons, [bd.BTN_SHIPPING_CRATE, 0])

    def test_dock_ship_reads_the_state_before_reporting_a_failure(self):
        # The server's line never reaches us, but the ship we stood on is gone from the water: it is docked
        clock, sleep = _fake_time(800.0)
        st, boat = self._aboard_state()
        io = DockIO(st, on_button=lambda b: st["world"]["boats"].pop(boat))
        res = bd.dock_ship(io, clock=clock, sleep=sleep)
        self.assertTrue(res["ok"])
        self.assertIsNone(res["message"])
        self.assertEqual(io.buttons, [bd.BTN_DOCK_SHIP])

        # No line and the ship still under us: the failure it is
        st2, _ = self._aboard_state()
        io2 = DockIO(st2)
        with self.assertRaises(bd.DockError):
            bd.dock_ship(io2, clock=clock, sleep=sleep)
        self.assertEqual(io2.buttons, [bd.BTN_DOCK_SHIP])

    def test_launch_reads_the_state_before_reporting_a_failure(self):
        """The server's line never reaches us, but the ship lies where it was asked for: given up, it would be left there."""
        clock, sleep = _fake_time(900.0)

        class LaunchIO(DockIO):
            """A launch without a word; `at(tile)`: where a ship shows up for the tile asked for."""

            def __init__(self, at):
                super().__init__(_land_state([REAL_DOCKED_GUMP]), gump=REAL_DOCKED_GUMP, on_button=lambda _b: self.st["world"].update(
                    target={"active": True, "cursor_id": 7, "cursor_type": 0}))
                self.at = at

            def send(self, pkt):
                super().send(pkt)
                if pkt[0] == 0x6C:
                    x, y = self.at((int.from_bytes(pkt[11:15], "big"), int.from_bytes(pkt[15:19], "big")))
                    self.st["world"]["items"]["0x753A1A16"] = {"graphic": 0x0C, "x": x, "y": y, "z": -5, "data_type": 2}
                    self.st["world"]["target"] = {}
        self.assertTrue(bd.launch_ship(LaunchIO(lambda t: t), "Prom Night", clock=clock, sleep=sleep)["ok"])
        # Another's ship come in beside it is not ours
        with self.assertRaises(bd.DockError):
            bd.launch_ship(LaunchIO(lambda t: (t[0] + 6, t[1])), "Prom Night", clock=clock, sleep=sleep)

    def test_open_dockmaster_in_war_mode_never_double_clicks(self):
        clock, sleep = _fake_time(350.0)
        st = _land_state()                            # 2 tiles from the Dockmaster: the double-click's range
        st["world"]["self"]["warmode"] = True
        io = DockIO(st)
        dg, _, _ = bd.open_dockmaster(io, clock=clock, sleep=sleep)
        self.assertTrue(dg.can_dock)
        self.assertNotIn(0x06, [p[0] for p in io.sent])   # in war mode the client's double-click attacks (0x05)
        self.assertNotIn(0x05, [p[0] for p in io.sent])
        self.assertEqual([p[0] for p in io.sent], [0x09, 0xBF, 0xBF])
        self.assertEqual(io.picked, [1])

        # Out of war mode at the same spot: the double-click alone
        io_peace = DockIO(_land_state())
        bd.open_dockmaster(io_peace, clock=clock, sleep=sleep)
        self.assertEqual([p[0] for p in io_peace.sent], [0x06])

    def test_supply_check_and_home_shipping_crates(self):
        st = _land_state()
        w = st["world"]
        pk = f"0x{PACK:08X}"
        w["items"]["0x40000101"] = {"graphic": fs.SPYGLASS_GRAPHIC, "container": pk}
        w["items"]["0x40000102"] = {"graphic": fs.NET_GRAPHIC, "container": pk, "name": "exceptional leather fishing net"}
        w["items"]["0x40000103"] = {"graphic": fc.REPAIR_KIT_GRAPHIC, "container": pk}
        w["items"]["0x40000104"] = {"graphic": fc.BANDAGE_GRAPHIC, "container": pk, "amount": 50}
        w["items"]["0x40000105"] = {"graphic": healing.HEAL_POTION_GRAPHIC, "container": pk, "amount": 15}
        w["items"]["0x40000106"] = {"graphic": healing.CURE_POTION_GRAPHIC, "container": pk, "amount": 10}
        w["items"]["0x40000107"] = {"graphic": fc.HARPOON_GRAPHIC, "container": pk}
        w["items"]["0x76000001"] = {"graphic": 0x0E3C, "x": 3573, "y": 3249, "z": 6, "name": "a shipping crate"}

        rep = bd.supply_check(w, ME)
        self.assertTrue(rep.ok, rep.missing)
        self.assertNotIn("scissors", rep.counts)
        self.assertEqual(bd.find_home_shipping_crates(w), [0x76000001])

        # A shift that cuts exotic fish asks for the scissors too
        rep_cut = bd.supply_check(w, ME, min_scissors=1)
        self.assertFalse(rep_cut.ok)
        self.assertEqual(rep_cut.missing, ["scissors (0<1)"])
        w["items"]["0x40000108"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": pk}
        self.assertTrue(bd.supply_check(w, ME, min_scissors=1).ok)

        # Drop spyglasses to 0 -> triggers home restock
        del w["items"]["0x40000101"]
        rep2 = bd.supply_check(w, ME)
        self.assertFalse(rep2.ok)
        self.assertTrue(any("spyglasses" in m for m in rep2.missing))

    def test_deposit_special_nets_to_chest_pouch_from_pack_and_crate(self):
        clock, sleep = _fake_time(400.0)

        chest = 0x4AE0DD2C
        net_pouch = 0x74D47288
        spy_pouch = 0x74C91A11
        crate = 0x761C3D99
        crate_pouch = 0x757067D2
        c_crate, c_cpouch, c_chest, c_spy, c_net, pk = (
            f"0x{crate:08X}", f"0x{crate_pouch:08X}", f"0x{chest:08X}", f"0x{spy_pouch:08X}", f"0x{net_pouch:08X}",
            f"0x{PACK:08X}",
        )
        home = {"chest": {"serial": c_chest}}  # no hint -> tests auto-discovery!

        w = _land_state()["world"]
        w["containers"] = []
        # Backpack: 1 crafted leather net (must stay!) + 1 special fishing net stack (amt=2), named by an earlier hover
        w["items"]["0x40000201"] = {"graphic": fs.NET_GRAPHIC, "hue": 0, "amount": 1, "container": pk}
        w["items"]["0x40000202"] = {"graphic": fs.NET_GRAPHIC, "hue": 2814, "amount": 2, "container": pk, "name": "special fishing net : 2"}
        # Ground Shipping Crate inside house (at 3574, 3251) holding a special net and a nested pouch with 3 more
        w["items"][c_crate] = {"graphic": 0x0E3D, "x": 3574, "y": 3251, "z": 6, "name": "(13 items)"}
        # Main house chest with two pouches: spyglass pouch (lower serial) + special nets pouch (0x74D47288)
        w["items"][c_chest] = {"graphic": 0x0E43, "x": 3575, "y": 3250, "z": 23}
        io = HomeIO(
            w,
            contents={
                c_crate: {
                    c_cpouch: {"graphic": 0x0E79, "container": c_crate},
                    "0x40000203": {"graphic": fs.NET_GRAPHIC, "hue": 2871, "amount": 1, "container": c_crate},
                },
                c_cpouch: {"0x40000204": {"graphic": fs.NET_GRAPHIC, "hue": 2839, "amount": 3, "container": c_cpouch}},
                c_chest: {
                    c_spy: {"graphic": 0x0E79, "container": c_chest},
                    c_net: {"graphic": 0x0E79, "container": c_chest},
                },
                c_spy: {"0x50000301": {"graphic": fs.SPYGLASS_GRAPHIC, "container": c_spy}},
                c_net: {"0x50000302": {"graphic": fs.NET_GRAPHIC, "hue": 2795, "amount": 1, "container": c_net}},
            },
            # the server's names, as its 0xFF sub 0x15 answers gave them (20261230_*)
            names={
                0x40000201: "exceptional leather fishing net",
                0x40000203: "special fishing net",
                0x40000204: "special fishing net : 3",
                0x50000302: "special fishing net",
            },
        )
        res = bd.deposit_special_nets_to_chest(io, home, clock=clock, sleep=sleep)
        self.assertEqual(res, {"moved": 6, "stacks": 3, "dest": c_net, "used_pouch": True, "failed": []})
        # The nets nothing had named were asked about before any was judged, in one query for the pack and crates
        self.assertEqual(io.queried, [0x40000201, 0x40000203, 0x40000204, 0x50000302])
        self.assertEqual(sum(1 for p in io.sent if p[0] == 0xFF), 2)
        # Every drop went into net_pouch (0x74D47288), and crafted leather net 0x40000201 was NOT lifted!
        self.assertEqual(set(io.lifts), {0x40000202, 0x40000203, 0x40000204})
        self.assertEqual([d for _, d in io.drops], [net_pouch, net_pouch, net_pouch])
        self.assertEqual(io.orphans, [])
        self.assertEqual(w["items"]["0x40000201"]["container"], pk)

    def _nets_home(self, nets: dict, **io_kw):
        """Logan in his house, the main chest's Special Nets pouch known (homes.json's hint) and `nets` (serial ->
        item fields) in his backpack: (io, home, world)."""
        chest, net_pouch = 0x4AE0DD2C, 0x74D47288
        c_chest, c_net, pk = f"0x{chest:08X}", f"0x{net_pouch:08X}", f"0x{PACK:08X}"
        w = _land_state()["world"]
        w["containers"] = []
        w["items"][c_chest] = {"graphic": 0x0E43, "x": 3575, "y": 3250, "z": 23}
        for ser, fields in nets.items():
            w["items"][f"0x{ser:08X}"] = {"graphic": fs.NET_GRAPHIC, "amount": 1, "container": pk, **fields}
        io = HomeIO(w, contents={c_chest: {c_net: {"graphic": 0x0E79, "container": c_chest}}}, **io_kw)
        return io, {"chest": {"serial": c_chest}, "fishing": {"special_nets_pouch": c_net}}, w

    def test_deposit_names_an_unnamed_hued_net_and_leaves_the_crafted_one_in_the_pack(self):
        clock, sleep = _fake_time(420.0)
        # A net tailored from a coloured leather: the special nets' graphic, a hue, one of it, and no name until
        # the client asks (the server's answer of 20261230_*: "exceptional bronzehide fishing net")
        io, home, w = self._nets_home(
            {0x40000211: {"hue": 2118}, 0x40000212: {"hue": 2871}},
            names={0x40000211: "exceptional bronzehide fishing net", 0x40000212: "special fishing net"},
        )
        res = bd.deposit_special_nets_to_chest(io, home, include_crates=False, clock=clock, sleep=sleep)
        self.assertEqual(io.queried, [0x40000211, 0x40000212])
        self.assertEqual(io.lifts, [0x40000212])
        self.assertEqual(res["moved"], 1)
        self.assertEqual(res["failed"], [])
        self.assertEqual(w["items"]["0x40000211"]["container"], f"0x{PACK:08X}")

    def test_lift_refused_on_item_2_of_3_sends_no_drop_and_reports_it_not_moved(self):
        clock, sleep = _fake_time(440.0)
        nets = {s: {"hue": 2814, "amount": a, "name": "special fishing net"}
                for s, a in ((0x40000221, 1), (0x40000222, 4), (0x40000223, 2))}
        pk, net_pouch = f"0x{PACK:08X}", 0x74D47288

        # The second net's lift is refused every time: tried LIFT_TRIES times, never dropped, never counted
        io, home, w = self._nets_home(nets, refuse={0x40000222: 99})
        res = bd.deposit_special_nets_to_chest(io, home, include_crates=False, clock=clock, sleep=sleep)
        self.assertEqual(io.lifts, [0x40000221] + [0x40000222] * bd.LIFT_TRIES + [0x40000223])
        self.assertEqual(io.drops, [(0x40000221, net_pouch), (0x40000223, net_pouch)])
        self.assertEqual(io.orphans, [])
        self.assertEqual([int.from_bytes(p[1:5], "big") for p in io.sent if p[0] == 0x08], [0x40000221, 0x40000223])
        self.assertEqual(res, {"moved": 3, "stacks": 2, "dest": f"0x{net_pouch:08X}", "used_pouch": True,
                               "failed": ["0x40000222"]})
        self.assertEqual(w["items"]["0x40000222"]["container"], pk)

        # Refused once (the lift came too soon for the server): lifted again after the gap, then moved and counted
        io2, home2, _ = self._nets_home(nets, refuse={0x40000222: 1})
        res2 = bd.deposit_special_nets_to_chest(io2, home2, include_crates=False, clock=clock, sleep=sleep)
        self.assertEqual(io2.lifts, [0x40000221, 0x40000222, 0x40000222, 0x40000223])
        self.assertEqual([s for s, _ in io2.drops], [0x40000221, 0x40000222, 0x40000223])
        self.assertEqual(io2.orphans, [])
        self.assertEqual((res2["moved"], res2["stacks"], res2["failed"]), (7, 3, []))

    def test_a_world_save_makes_neither_a_crate_nor_a_name_query_read_as_failed(self):
        chest, net_pouch, crate, net = 0x4AE0DD2C, 0x74D47288, 0x78798DAD, 0x78721262
        c_chest, c_net, c_crate = f"0x{chest:08X}", f"0x{net_pouch:08X}", f"0x{crate:08X}"
        home = {"chest": {"serial": c_chest}, "fishing": {"special_nets_pouch": c_net}}

        # The crate's double-click goes out as a 3.2 s save begins (every captured save outlasts the 2.4 s wait):
        # the server opens it at the save's end, its net is found and moved, and no second click went into the save
        clock, sleep = _fake_time(900.0)
        w = _land_state()["world"]
        w["containers"] = []
        w["items"][c_chest] = {"graphic": 0x0E43, "x": 3575, "y": 3250, "z": 23}
        w["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        io = HomeIO(
            w, save=(clock, 3.2),
            contents={
                c_crate: {f"0x{net:08X}": {"graphic": fs.NET_GRAPHIC, "hue": 0x0B17, "amount": 1,
                                           "container": c_crate, "name": "special fishing net"}},
                c_chest: {c_net: {"graphic": 0x0E79, "container": c_chest}},
            },
        )
        res = bd.deposit_special_nets_to_chest(io, home, clock=clock, sleep=sleep)
        self.assertEqual((res["moved"], res["failed"]), (1, []))
        self.assertEqual(io.drops, [(net, net_pouch)])
        self.assertEqual(sum(1 for p in io.sent if p[0] == 0x06 and int.from_bytes(p[1:5], "big") == crate), 1)

        # The name query goes out as the save begins (it outlasts the 1 s wait for the names): the net is named
        # at the save's end and judged by that name, not left in the pack as a net nobody could name
        clock, sleep = _fake_time(920.0)
        io2, home2, _ = self._nets_home({0x40000241: {"hue": 2871}}, names={0x40000241: "special fishing net"},
                                        save=(clock, 3.2))
        res2 = bd.deposit_special_nets_to_chest(io2, home2, include_crates=False, clock=clock, sleep=sleep)
        self.assertEqual(io2.queried, [0x40000241])
        self.assertEqual((res2["moved"], res2["failed"]), (1, []))
        self.assertEqual(io2.drops, [(0x40000241, net_pouch)])

    def test_drop_refused_by_a_full_container_is_not_counted_as_moved(self):
        clock, sleep = _fake_time(450.0)
        nets = {s: {"hue": 2814, "amount": a, "name": "special fishing net"}
                for s, a in ((0x40000231, 2), (0x40000232, 5))}
        pk, net_pouch = f"0x{PACK:08X}", 0x74D47288

        # The Special Nets pouch holds all it can: the server takes the lift, refuses the drop ("That container
        # cannot hold more items.") and sends the net back into the backpack (20261230_181501 and 114 more)
        io, home, w = self._nets_home(nets, full={net_pouch})
        res = bd.deposit_special_nets_to_chest(io, home, include_crates=False, clock=clock, sleep=sleep)
        self.assertEqual(io.bounced, [0x40000231, 0x40000232])
        self.assertEqual((res["moved"], res["stacks"]), (0, 0))
        self.assertEqual(res["failed"], ["0x40000231", "0x40000232"])
        self.assertEqual(io.lifts, [0x40000231, 0x40000232])      # a full container isn't tried again
        self.assertIsNone(io.held)                                 # and nothing is left on the cursor
        self.assertEqual(io.orphans, [])
        for key in ("0x40000231", "0x40000232"):
            self.assertEqual(w["items"][key]["container"], pk)

        # The helper itself: False for the refused drop, True for the same drag into a container with room
        io2, _, _ = self._nets_home(nets, full={net_pouch})
        self.assertFalse(bd.paced_drag_drop(io2, 0x40000231, 2, net_pouch, clock=clock, sleep=sleep))
        self.assertTrue(bd.paced_drag_drop(io2, 0x40000231, 2, 0x4AE0DD2C, clock=clock, sleep=sleep))
        self.assertEqual(io2.drops, [(0x40000231, 0x4AE0DD2C)])

    def test_fish_is_cut_only_with_the_cursor_the_scissors_raised(self):
        scissors, fish = 0x40000601, 0x40000602
        pk = f"0x{PACK:08X}"

        def home(target, **io_kw):
            w = _land_state()["world"]
            w["containers"] = []
            w["items"][f"0x{scissors:08X}"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": pk}
            w["items"][f"0x{fish:08X}"] = {"graphic": 0xB881, "amount": 1, "container": pk, "x": 44, "y": 65, "z": 0}
            w["target"] = target
            return HomeIO(w, **io_kw)

        def answered(io):
            return [(int.from_bytes(p[2:6], "big"), p[6]) for p in io.sent if p[0] == 0x6C]      # (cursor id, type)

        # A harmful cursor is up (a spell's) and the scissors' double-click raises none (the action delay took
        # it): the fish is not targeted into the other cursor, and not counted as cut
        clock, sleep = _fake_time(620.0)
        io = home({"active": True, "cursor_id": 5, "cursor_type": 1}, scissors_cursor=None)
        res = bd.carve_and_cut_fish_in_pack(io, clock=clock, sleep=sleep)
        self.assertEqual(answered(io), [])
        self.assertEqual(res["exotic_cut"], 0)

        # An older neutral cursor is still up and the scissors' own shows a few polls later: that one is answered
        io = home({"active": True, "cursor_id": 7, "cursor_type": 0}, scissors_cursor=3)
        res = bd.carve_and_cut_fish_in_pack(io, clock=clock, sleep=sleep)
        self.assertEqual(answered(io), [(0x9999, 0)])
        self.assertEqual(io.cuts, [(fish, 44, 65, 0, 0xB881)])
        self.assertEqual(res["exotic_cut"], 1)

    def test_paced_drag_drop_keeps_the_servers_gap_with_a_humans_spread(self):
        now = [460.0]
        lift_t, drop_t = [], []
        world = _land_state()["world"]

        class TimedIO:
            def poll(self):
                return {"world": world}, []

            def send(self, pkt: bytes):
                (lift_t if pkt[0] == 0x07 else drop_t).append(now[0])

        human = humanize.Human("normal", seed=20261231)
        for i in range(40):
            self.assertTrue(bd.paced_drag_drop(
                TimedIO(), 0x40000300 + i, 1, PACK, human=human,
                clock=lambda: now[0], sleep=lambda dt: now.__setitem__(0, now[0] + dt),
            ))
        gaps = [b - a for a, b in zip(lift_t, lift_t[1:])]
        holds = [d - l for l, d in zip(lift_t, drop_t)]
        self.assertGreaterEqual(min(gaps), bd.LIFT_GAP_S)
        self.assertGreaterEqual(min(holds), bd.LIFT_HOLD_MIN_S)
        self.assertGreater(max(gaps) - min(gaps), 0.1)      # no fixed interval
        self.assertGreater(len({round(g, 2) for g in gaps}), 10)
        self.assertLess(sum(gaps) / len(gaps), 1.3)

    def test_paced_drag_drop_holds_the_drop_through_a_world_save(self):
        clock, sleep = _fake_time(480.0)
        world = _land_state()["world"]
        item = 0x40000401

        class SaveIO:
            """The first lift goes out as a world save begins: the server answers it only at the save's end, with
            a refusal (live 2026-12-24 12:45:18-21, combat.lift_action_refused); the second lift is taken."""

            def __init__(self):
                self.sent, self.pending, self.polls_in_save = [], [], None

            def poll(self):
                evs, self.pending = self.pending, []
                if self.polls_in_save is not None:
                    self.polls_in_save += 1
                    if self.polls_in_save == 30:              # ~3 s of silence
                        self.polls_in_save = None
                        evs += [{"ev": "speech_heard", "text": "World save complete. The entire process took 3.1 seconds.", **SYSTEM},
                                {"ev": "cliloc", "cliloc": combat.CLILOC_ACTION_WAIT},
                                {"ev": "lift_reject", "reason": 5}]
                return {"world": world}, evs

            def send(self, pkt: bytes):
                self.sent.append(pkt)
                if pkt[0] == 0x07 and len(self.sent) == 1:
                    self.pending.append({"ev": "speech_heard", "text": "The world is saving, please wait.", **SYSTEM})
                    self.polls_in_save = 0

        io = SaveIO()
        heard = []
        self.assertTrue(bd.paced_drag_drop(io, item, 1, PACK, events=heard, clock=clock, sleep=sleep))
        self.assertEqual([p[0] for p in io.sent], [0x07, 0x07, 0x08])      # no drop for the lift the save swallowed
        self.assertTrue(any(e.get("ev") == "lift_reject" for e in heard))  # the caller gets what was polled here

    @unittest.skipUnless(os.path.exists(os.path.join(uomap.INSTALL, "map0.uoo")), "map0.uoo not installed")
    def test_pick_nearest_dock_excludes_lawless_corpse_creek(self):
        om = ocean_nav.OceanMap.load()
        # Right near Corpse Creek (838, 744) -> excludes lawless Corpse Creek, picks Sunken City or Terran!
        pick = bd.pick_nearest_dock((800, 760), om, exclude_lawless=True)
        self.assertIsNotNone(pick)
        dm, ap = pick
        self.assertNotEqual(dm["id"], "pub_corpse_creek")
        self.assertTrue(om.is_sailable(ap[0], ap[1], 1))

    def test_dtf_launch_stand_and_dm_range_water_candidates(self):
        t = bd.resolve_launch_dock("dtf")
        self.assertEqual(t.method, "dtf_walk")
        self.assertEqual(t.landing, bd.DTF_LAUNCH_STAND)
        om = ocean_nav.OceanMap.load()

        # Every map the launch helpers open is closed again (a read-only mmap of map0.uoo in the client's install)
        opened = []

        class TrackedMap(uomap.UoMap):
            def __init__(self, *a, **kw):
                super().__init__(*a, **kw)
                self.closed = False
                opened.append(self)

            def close(self):
                self.closed = True
                super().close()

        with mock.patch.object(uomap, "UoMap", TrackedMap):
            cands = bd.launch_water_candidates(bd.DTF_LAUNCH_STAND, om, dm_pos=(4156, 1425))
            targets = bd._water_targets([(4153, 1414), (4155, 1412)])
            bd.find_launch_stand_tile((*bd.DTF_LAUNCH_STAND, 0), (4156, 1425), om)
        self.assertEqual(len(opened), 3)
        self.assertTrue(all(m.closed for m in opened))
        self.assertEqual(targets, [(-5, 0x179C), (-5, 0)])
        self.assertGreater(len(cands), 0)
        # Top candidates must stay within Outlands' ~8.5-tile player placement range AND Dockmaster's 13-tile radius!
        top_x, top_y = cands[0]
        self.assertLessEqual(max(abs(top_x - bd.DTF_LAUNCH_STAND[0]), abs(top_y - bd.DTF_LAUNCH_STAND[1])), 8)
        self.assertLessEqual(max(abs(top_x - 4156), abs(top_y - 1425)), 13)
        # Coastal water tile (4153, 1414) has land z=-15 + static 0x179C at z=-5 -> must send static graphic!
        um = uomap.UoMap(0)
        td = uomap.tiledata()
        self.assertEqual(bd._water_target_z_and_graphic(um, td, 4153, 1414), (-5, 0x179C))
        # Open ocean tile (4155, 1412) has land z=-5 and no statics -> graphic 0!
        self.assertEqual(bd._water_target_z_and_graphic(um, td, 4155, 1412), (-5, 0))


    def test_unpack_home_shipping_crates_banks_currency_carves_fish_and_runs_dropoff(self):
        clock, sleep = _fake_time(500.0)

        chest = 0x4AE0DD2C
        net_pouch = 0x74D47288
        bank_safe = 0x431E86F5
        crate = 0x78798DAD
        scissors = 0x40000301
        c_chest, c_net, c_crate, c_pack = (
            f"0x{chest:08X}", f"0x{net_pouch:08X}", f"0x{crate:08X}", f"0x{PACK:08X}"
        )
        home = {
            "chest": {"serial": c_chest},
            "fishing": {"special_nets_pouch": c_net},
            "dropoff": {
                "steps": [
                    {"serial": "0x62645C82", "name": "a resource stockpile", "entry": 3006349, "target": "pack"},
                    {"serial": f"0x{bank_safe:08X}", "name": "a bank deposit safe", "entry": 1095566},
                ]
            },
        }

        # HomeIO simulates live container opens, name answers, lift/drop moves, carving, the scissors' target
        world = _land_state()["world"]
        world["self"]["weight"] = 180
        world["self"]["max_weight"] = 450
        world["containers"] = []
        world["items"][c_chest] = {"graphic": 0x0E41, "x": 3575, "y": 3250, "z": 23}
        world["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        world["items"][f"0x{scissors:08X}"] = {"graphic": fs.SCISSORS_GRAPHIC, "container": c_pack}
        world["items"]["0x40000302"] = {"graphic": fs.NET_GRAPHIC, "hue": 0, "amount": 1, "container": c_pack}
        crate_items_initial = {
            "0x78721262": {"graphic": fs.NET_GRAPHIC, "hue": 0x0B17, "amount": 1, "container": c_crate},
            "0x787260FB": {"graphic": fs.GOLD_GRAPHIC, "amount": 821, "container": c_crate},
            "0x787260FC": {"graphic": fs.DOUBLOON_GRAPHIC, "amount": 706, "container": c_crate},
            "0x786FC9C2": {"graphic": 0x09CC, "amount": 13, "container": c_crate},      # raw large fish (carvable)
            "0x78710152": {"graphic": 0x1E1E, "amount": 9, "container": c_crate},       # raw fish (carvable)
            "0x786FDCDF": {"graphic": 0x44D1, "amount": 14, "container": c_crate},      # raw crab (stockpile)
            "0x787012A1": {"graphic": 0x44D3, "amount": 11, "container": c_crate},      # raw lobster (stockpile)
            # exotic bulletfish (scissors), at its place in the container's gump
            "0x78705555": {"graphic": 0xB881, "amount": 1, "container": c_crate, "x": 44, "y": 65, "z": 0},
        }
        chest_items_initial = {
            c_net: {"graphic": 0x0E79, "container": c_chest},
        }
        io = HomeIO(
            world,
            contents={c_crate: crate_items_initial, c_chest: chest_items_initial},
            names={0x78721262: "special fishing net", 0x40000302: "exceptional leather fishing net"},
            consumes={bank_safe},
        )
        dropoff_calls = []

        def fake_dropoff():
            # Simulate Resource Stockpile sweeping all fillets/crabs/lobsters out of backpack
            swept = [
                k for k, it in list(world["items"].items())
                if it.get("container") == c_pack and it.get("graphic") in fs.RAW_FISH_GRAPHICS
            ]
            for k in swept:
                world["items"].pop(k, None)
            dropoff_calls.append(len(swept))

        res = bd.unpack_home_shipping_crates(
            io, home, cut_exotic=True, dropoff_fn=fake_dropoff, clock=clock, sleep=sleep,
        )
        self.assertEqual(res["nets"], 1)
        self.assertEqual(res["currency_stacks"], 2)
        self.assertEqual(res["crate_items_moved"], 5)
        self.assertEqual(res["carved"], 2)
        self.assertEqual(res["exotic_cut"], 1)
        self.assertEqual(res["batches"], 1)
        self.assertEqual((res["nets_failed"], res["currency_failed"], res["crate_items_failed"]), ([], [], []))
        self.assertEqual(io.orphans, [])
        # Verify destinations: special net -> chest pouch; gold & doubloons -> Bank Deposit Safe; fish/crab/lobster -> pack
        by_ser = dict(io.drops)
        self.assertEqual(by_ser[0x78721262], net_pouch)
        self.assertEqual(by_ser[0x787260FB], bank_safe)
        self.assertEqual(by_ser[0x787260FC], bank_safe)
        for s in (0x786FC9C2, 0x78710152, 0x786FDCDF, 0x787012A1, 0x78705555):
            self.assertEqual(by_ser[s], PACK)
        # Both whole raw fish stacks were double-clicked to carve; exotic bulletfish was cut with scissors
        self.assertEqual(set(io.carved), {0x786FC9C2, 0x78710152})
        # The scissors' target carries the fish's own container-local x/y, z and graphic, as the client sends them
        self.assertEqual(io.cuts, [(0x78705555, 44, 65, 0, 0xB881)])
        # Resource Stockpile swept all 5 seafood stacks (2 carved fillets + 1 exotic fillet + crab + lobster)
        self.assertEqual(dropoff_calls, [5])
        # Crafted leather net stayed untouched in backpack
        self.assertIn("0x40000302", world["items"])

    def test_unpack_does_not_count_or_strand_what_the_server_refused_to_lift(self):
        clock, sleep = _fake_time(550.0)
        chest, net_pouch, bank_safe, crate = 0x4AE0DD2C, 0x74D47288, 0x431E86F5, 0x78798DAD
        c_chest, c_net, c_crate, c_pack = f"0x{chest:08X}", f"0x{net_pouch:08X}", f"0x{crate:08X}", f"0x{PACK:08X}"
        net, gold, crab, lobster = 0x78721262, 0x787260FB, 0x786FDCDF, 0x787012A1
        home = {
            "chest": {"serial": c_chest},
            "fishing": {"special_nets_pouch": c_net},
            "dropoff": {"steps": [{"serial": f"0x{bank_safe:08X}", "name": "a bank deposit safe", "entry": 1095566}]},
        }
        world = _land_state()["world"]
        world["self"].update(weight=180, max_weight=450)
        world["containers"] = []
        world["items"][c_chest] = {"graphic": 0x0E41, "x": 3575, "y": 3250, "z": 23}
        world["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        io = HomeIO(
            world,
            contents={
                c_crate: {
                    f"0x{net:08X}": {"graphic": fs.NET_GRAPHIC, "hue": 0x0B17, "amount": 1, "container": c_crate,
                                     "name": "special fishing net"},
                    f"0x{gold:08X}": {"graphic": fs.GOLD_GRAPHIC, "amount": 821, "container": c_crate},
                    f"0x{crab:08X}": {"graphic": 0x44D1, "amount": 14, "container": c_crate},
                    f"0x{lobster:08X}": {"graphic": 0x44D3, "amount": 11, "container": c_crate},
                },
                c_chest: {c_net: {"graphic": 0x0E79, "container": c_chest}},
            },
            consumes={bank_safe},
            # the net's and the gold's own steps never get their lift; the lobster's lift never goes through at all
            refuse={net: bd.LIFT_TRIES, gold: bd.LIFT_TRIES, lobster: 99},
        )
        res = bd.unpack_home_shipping_crates(io, home, cut_exotic=False, clock=clock, sleep=sleep)

        self.assertEqual(io.orphans, [])                      # no 0x08 ever followed a refused lift
        by_ser = dict(io.drops)
        # The gold the safe step couldn't lift wasn't counted as banked, and went on with the crate's other items
        self.assertEqual(res["currency_stacks"], 0)
        self.assertEqual(res["currency_failed"], [f"0x{gold:08X}"])
        self.assertEqual(by_ser[gold], PACK)
        # The net the chest step couldn't lift got its second try for the pouch and counts only now
        self.assertEqual(by_ser[net], net_pouch)
        self.assertEqual((res["nets"], res["nets_failed"]), (1, []))
        # What never lifted is reported, not counted, and still in the crate
        self.assertEqual(res["crate_items_moved"], 2)
        self.assertEqual(res["crate_items_failed"], [f"0x{lobster:08X}"])
        self.assertNotIn(lobster, by_ser)
        self.assertEqual(world["items"][f"0x{lobster:08X}"]["container"], c_crate)
        self.assertEqual(io.lifts.count(lobster), bd.LIFT_TRIES)
        self.assertEqual(world["items"][f"0x{crab:08X}"]["container"], c_pack)

    def test_unpack_home_shipping_crates_splits_batches_when_heavy(self):
        now = [600.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        crate = 0x78798DAE
        c_crate, c_pack = f"0x{crate:08X}", f"0x{PACK:08X}"
        home = {"chest": {"serial": "0x4AE0DD2C"}, "dropoff": {"steps": []}}

        world = _land_state()["world"]
        world["self"]["weight"] = 300
        world["self"]["max_weight"] = 450
        world["containers"] = [c_crate]
        world["items"][c_crate] = {"graphic": 0x0E3D, "x": 3573, "y": 3249, "z": 6}
        world["items"]["0x78000001"] = {"graphic": 0x44D1, "amount": 100, "container": c_crate}
        world["items"]["0x78000002"] = {"graphic": 0x44D3, "amount": 100, "container": c_crate}

        class HeavyIO:
            def poll(self):
                return {"world": world, "movement": {"pos": [3575, 3251, 6]}}, []

            def send(self, pkt: bytes):
                if pkt[0] == 0x08:
                    ser = int.from_bytes(pkt[1:5], "big")
                    dest = int.from_bytes(pkt[18:22], "big")
                    world["items"][f"0x{ser:08X}"]["container"] = f"0x{dest:08X}"
                    world["self"]["weight"] += 150

        batches = []

        def fake_dropoff():
            swept = [k for k, it in list(world["items"].items()) if it.get("container") == c_pack and it.get("graphic") in fs.RAW_FISH_GRAPHICS]
            for k in swept:
                world["items"].pop(k, None)
            world["self"]["weight"] = 300
            batches.append(len(swept))

        res = bd.unpack_home_shipping_crates(
            HeavyIO(), home, cut_exotic=False, dropoff_fn=fake_dropoff, clock=clock, sleep=sleep,
        )
        self.assertEqual(res["crate_items_moved"], 2)
        self.assertEqual(res["batches"], 2)
        self.assertEqual(batches, [1, 1])

    def test_eject_from_house_matches_cliloc_and_skips_when_outside(self):
        now = [700.0]
        def clock(): return now[0]
        def sleep(dt): now[0] += dt

        # Inside DTF Guild House: popup offers cliloc 1060673 ("Eject") at index 2 -> sends 0xBF 0x15 idx=2 and teleports to (4140, 1453)
        st_in = _land_state()
        st_in["world"]["self"].update(x=4134, y=1429)
        st_out = _land_state()
        st_out["world"]["self"].update(x=4140, y=1453)
        popup_in = {
            "ev": "popup",
            "serial": f"0x{ME:08X}",
            "entries": [
                {"index": 0, "cliloc": 3006123, "flags": 0},
                {"index": 1, "cliloc": 3006145, "flags": 0},
                {"index": 2, "cliloc": bd.CLILOC_EJECT, "flags": 0},
                {"index": 3, "cliloc": 1095564, "flags": 0},
            ],
        }
        io_in = FakeIO([
            (st_in, []),
            (st_in, [popup_in]),
            (st_out, []),
        ])
        res_in = bd.eject_from_house(io_in, clock=clock, sleep=sleep)
        self.assertTrue(res_in["ejected"])
        self.assertEqual(res_in["from"], (4134, 1429))
        self.assertEqual(res_in["to"], (4140, 1453))
        # Sent the right-click as the client does it (0x09 on self, then 0xBF sub 0x13), then 0xBF sub 0x15 with
        # index 2, a reader's moment after the menu
        self.assertEqual([p[0] for p in io_in.sent], [0x09, 0xBF, 0xBF])
        self.assertEqual(int.from_bytes(io_in.sent[0][1:5], "big"), ME)
        self.assertEqual(int.from_bytes(io_in.sent[1][3:5], "big"), 0x13)
        self.assertEqual(int.from_bytes(io_in.sent[2][3:5], "big"), 0x15)
        self.assertEqual(int.from_bytes(io_in.sent[2][9:11], "big"), 2)

        # Outside a house: cliloc 1060673 absent (index 2 is Mastery Chain) -> MUST NOT send 0xBF 0x15!
        popup_out = {
            "ev": "popup",
            "serial": f"0x{ME:08X}",
            "entries": [
                {"index": 0, "cliloc": 3006123, "flags": 0},
                {"index": 1, "cliloc": 3006145, "flags": 0},
                {"index": 2, "cliloc": 1095564, "flags": 0},
            ],
        }
        io_out = FakeIO([
            (st_out, []),
            (st_out, [popup_out]),
        ])
        res_out = bd.eject_from_house(io_out, clock=clock, sleep=sleep)
        self.assertFalse(res_out["ejected"])
        self.assertEqual(res_out["reason"], "not_in_house")
        self.assertEqual([p[0] for p in io_out.sent], [0x09, 0xBF])
        self.assertEqual(int.from_bytes(io_out.sent[1][3:5], "big"), 0x13)

    def test_pick_town_dock_and_friendly_nearby(self):
        class _FakeOceanMap:
            def approach_point(self, pt, **_kw):
                return (int(pt[0]), int(pt[1]) + 2)

        # Corpse Creek is lawless and must be skipped
        self.assertIsNone(bd.pick_town_dock("Corpse Creek", (900, 700), _FakeOceanMap()))
        # Prevalia has multiple docks; returns closest non-lawless one
        res = bd.pick_town_dock("Prevalia", (1640, 1730), _FakeOceanMap())
        self.assertIsNotNone(res)
        dm, ap = res
        self.assertIn("prevalia", dm["name"].lower())
        self.assertEqual(ap, (dm["x"], dm["y"] + 2))

        # Friendly dockmaster nearby requires both NPC mobile in view and non-lawless dock within max_dist
        w = {
            "mobiles": {
                "0x00001234": {"x": dm["x"], "y": dm["y"], "notoriety": 7, "name": "Harrin the dockmaster"},
            },
        }
        near = bd.is_friendly_dockmaster_nearby(w, (dm["x"], dm["y"] + 5), max_dist=14.0)
        self.assertIsNotNone(near)
        self.assertEqual(near["id"], dm["id"])

        # Corpse Creek dockmaster in view must NOT trigger friendly dockmaster nearby
        cc_w = {
            "mobiles": {
                "0x00001235": {"x": 850, "y": 650, "notoriety": 7, "name": "Salty the dockmaster"},
            },
        }
        self.assertIsNone(bd.is_friendly_dockmaster_nearby(cc_w, (850, 655), max_dist=14.0))

        # pick_nearest_dock avoids a dock camped by a recently spotted player ship
        docks = [
            {"id": "pub_terran", "name": "Terran", "x": 678, "y": 1558, "kind": "public", "facet": 0},
            {"id": "pub_andaria", "name": "Andaria South", "x": 1000, "y": 1558, "kind": "public", "facet": 0},
        ]
        pick_clear = bd.pick_nearest_dock((600, 1558), _FakeOceanMap(), dock_list=docks)
        self.assertEqual(pick_clear[0]["id"], "pub_terran")
        pick_avoid = bd.pick_nearest_dock(
            (600, 1558), _FakeOceanMap(), dock_list=docks, avoid_points=[(660, 1550)],
        )
        self.assertEqual(pick_avoid[0]["id"], "pub_andaria")

        # `reachable` (a route planner's verdict on a dock's approach point): candidates are asked in score order
        # and the best-scored dock it refuses is passed over for the next
        asked = []

        def no_route_to_terran(point):
            asked.append(point)
            return point != (678, 1560)

        pick_r = bd.pick_nearest_dock((600, 1558), _FakeOceanMap(), dock_list=docks, reachable=no_route_to_terran)
        self.assertEqual(pick_r[0]["id"], "pub_andaria")
        self.assertEqual(pick_r[1], (1000, 1560))
        self.assertEqual(asked, [(678, 1560), (1000, 1560)])
        self.assertIsNone(bd.pick_nearest_dock((600, 1558), _FakeOceanMap(), dock_list=docks, reachable=lambda p: False))
        # pick_town_dock: Prevalia's closer dock can't be reached -> its other dock
        other = bd.pick_town_dock("Prevalia", (1640, 1730), _FakeOceanMap(), reachable=lambda p: p != ap)
        self.assertIsNotNone(other)
        self.assertIn("prevalia", other[0]["name"].lower())
        self.assertNotEqual(other[0]["id"], dm["id"])

if __name__ == "__main__":
    unittest.main()
