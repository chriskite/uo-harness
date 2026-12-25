"""Offline proof of harness/dropoff.py against a fake home that answers as the live rental room did
(capture 20261015_210709, the user's 'New Drop Off' runs 21:29:49-22:45:44).

Run: python harness/test_dropoff.py"""
import copy
import json
import os
import sys
import time

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import actions  # noqa: E402
import combat  # noqa: E402
import dropoff  # noqa: E402
import home  # noqa: E402

FAILURES = []
ME, PACK, BAG, CHEST = 0x104A60, 0x445E9F92, 0x46E9ABA2, 0x4AE0DD2C


def check(name, cond, extra=""):
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


class NoHuman:
    def wait(self, kind):
        pass


class Room:
    """The room's items and menus; send() answers like the server, poll() hands the events over."""

    def __init__(self, plan, extra_items, names=None):
        self.sent, self.pending = [], []
        self.names = names or {}      # serial -> the name the server's sub 0x15 gives on an item query (0xFF sub 9)
        self.contents = {}            # container serial -> items the server sends when it opens (0x3C)
        self.restock_takes = set()    # graphics the stockpile's Restock takes from the pack at any depth (gems)
        self.menus = {int(s["serial"], 16): s["entry"] for s in plan["steps"]}
        self.target_step = next(int(s["serial"], 16) for s in plan["steps"] if s.get("target"))
        items = {f"0x{PACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{ME:08X}"},
                 f"0x{BAG:08X}": {"graphic": 0x0E76, "container": f"0x{PACK:08X}", "name": "bag"},
                 f"0x{CHEST:08X}": {"graphic": 0x0E40, "x": 404, "y": 922, "z": 2}}
        for s, (x, y) in zip(self.menus, [(404, 923), (403, 924), (404, 924), (404, 925), (405, 923), (405, 924),
                                         (403, 921), (401, 922), (401, 924), (402, 921), (402, 924)], strict=True):
            items[f"0x{s:08X}"] = {"graphic": 0x1234, "x": x, "y": y, "z": 2}
        items.update(extra_items)
        self.state = {"world": {"items": items, "containers": [], "self": {"map": 3}},
                      "movement": {"pos": [403, 923, 1], "self_serial": ME}}

    def say(self, text):
        self.pending.append({"ev": "speech_heard", "serial": 0xFFFFFFFF, "text": text})

    def send(self, pkt):
        self.sent.append(pkt)
        if pkt[0] == 0xBF and pkt[4] == 0x13:
            s = int.from_bytes(pkt[5:9], "big")
            # the unidentified-items container offers three entries, its pick is the second (index 1)
            entries = ([{"cliloc": 1095566, "index": 0, "flags": 0}, {"cliloc": 1095568, "index": 1, "flags": 0},
                        {"cliloc": 1095558, "index": 2, "flags": 0}] if self.menus[s] == 1095568 else
                       [{"cliloc": 3006349, "index": 0, "flags": 0}, {"cliloc": 3006348, "index": 1, "flags": 0}]
                       if self.menus[s] == 3006348 else [{"cliloc": self.menus[s], "index": 0, "flags": 0}])
            self.pending.append({"ev": "popup", "serial": s, "entries": entries})
        elif pkt[0] == 0xBF and pkt[4] == 0x15:
            s = int.from_bytes(pkt[5:9], "big")
            if s == self.target_step:
                self.pending.append({"ev": "target", "cursor_id": 7, "cursor_type": 0, "active": True})
            else:
                self.say("No undecoded treasure maps found in your backpack.")
        elif pkt[0] == 0x6C:
            items = self.state["world"]["items"]
            for k in [k for k, it in items.items() if it.get("graphic") in self.restock_takes]:
                del items[k]
            self.say("You add 3 items to the Resource Stockpile.")
        elif pkt[0] == 0x06:
            s = int.from_bytes(pkt[1:5], "big")
            it = self.state["world"]["items"].get(f"0x{s:08X}") or {}
            if it.get("graphic") == 0x0E79 and it.get("hue") == 38:
                it["hue"] = 0         # a live trapped pouch: the first double-click sets it off, nothing opens
                self.say("You now have 3 trapped pouches remaining.")
                return
            self.state["world"]["containers"].append(f"0x{s:08X}")
            self.state["world"]["items"].update(self.contents.pop(s, {}))
            self.pending.append({"ev": "container_open", "serial": s})
        elif pkt[0] == 0x08:
            s = int.from_bytes(pkt[1:5], "big")
            self.state["world"]["items"][f"0x{s:08X}"]["container"] = f"0x{CHEST:08X}"
        elif pkt[0] == 0xFF and int.from_bytes(pkt[3:7], "big") == 9:
            n = int.from_bytes(pkt[8:10], "big")
            asked = [int.from_bytes(pkt[10 + 4 * i:14 + 4 * i], "big") for i in range(n)]
            entries = [{"serial": s, "name": self.names[s]} for s in asked if s in self.names]
            for e in entries:
                self.state["world"]["items"][f"0x{e['serial']:08X}"]["name"] = e["name"]
            if entries:
                self.pending.append({"ev": "names", "count": len(entries), "entries": entries})

    def poll(self):
        evs, self.pending = self.pending, []
        return self.state, evs


class SavingRoom(Room):
    """A room whose first double-click lands in a world save: "The world is saving, please wait." at once, the
    server's answer only after "World save complete" `save_s` later (NOTES: a save holds the server 2-4 s and it
    answers what came in meanwhile afterwards)."""

    def __init__(self, plan, extra_items, save_s):
        super().__init__(plan, extra_items)
        self.save_s, self.held, self.save_end = save_s, None, None

    def send(self, pkt):
        if pkt[0] == 0x06 and self.save_end is None:
            self.say("The world is saving, please wait.")
            self.save_end = time.monotonic() + self.save_s
            self.sent.append(pkt)
            self.held = pkt
            return
        super().send(pkt)

    def poll(self):
        if self.held is not None and time.monotonic() >= self.save_end:
            self.say("World save complete. The entire process took 2.3 seconds.")
            pkt, self.held = self.held, None
            super().send(pkt)     # the server's answer now; the click itself went out (and was counted) at send
            self.sent.pop()
        return super().poll()


def test_dropoff():
    print("== the user's 'New Drop Off', then research materials, resource maps, paragon chests, runes, cloth and dyes "
          "into the chest ==")
    plan = home.for_character("Logan Wolf")["dropoff"]
    loot = {"0x44100001": {"graphic": 0x5F72, "amount": 2, "container": f"0x{PACK:08X}", "name": "research materials"},
            "0x44100002": {"graphic": 0x14EC, "amount": 1, "container": f"0x{PACK:08X}",
                           "name": "a dullwood lumber resource map"},
            "0x44100003": {"graphic": 0x5F72, "amount": 1, "container": f"0x{BAG:08X}", "name": "research materials"},
            "0x44100004": {"graphic": 0x0F0C, "amount": 20, "container": f"0x{PACK:08X}", "name": "Greater Heal potion"},
            # user 2026-11-17: "drop off paragon chests at home, not keep carrying them back to the dungeon"
            "0x44100005": {"graphic": 0x0E7C, "amount": 1, "container": f"0x{PACK:08X}",
                           "name": "paragon chest (lowtide scavenger)"},
            # user 2026-11-18: ore maps, runes, cloth and dyes too (live they stayed in the pack: "into the chest:
            # nothing"); an unnamed ore map, a Mausoleum rune, cut cloth, a mastery chain dye
            "0x44100006": {"graphic": 0x1120A, "amount": 1, "container": f"0x{PACK:08X}"},
            "0x44100007": {"graphic": 0x9BE1, "amount": 1, "container": f"0x{PACK:08X}"},
            "0x44100008": {"graphic": 0x1766, "amount": 12, "container": f"0x{PACK:08X}"},
            "0x44100009": {"graphic": 0x0E26, "amount": 1, "container": f"0x{PACK:08X}", "name": "mastery chain dye"},
            # kit: the rune tome and a dyeing tub stay
            "0x4410000A": {"graphic": 0x22C5, "amount": 1, "container": f"0x{PACK:08X}", "name": "a rune tome"},
            "0x4410000B": {"graphic": 0x0FAB, "amount": 1, "container": f"0x{PACK:08X}", "name": "a dyeing tub"},
            # user 2026-11-23: every hunting permit in the pack to the chest (5 looted in the Tomb, 0x4D98186A)
            "0x4410000C": {"graphic": 0xF9FF, "amount": 5, "container": f"0x{PACK:08X}"},
            # user 2026-11-23: redline bottles too (the Seer moved a redlightning bottle 0x4E670160 by hand)
            "0x4410000D": {"graphic": 0x630F, "amount": 1, "container": f"0x{PACK:08X}"},
            # user 2026-11-24: collectable cards, each named for itself ("Great Abyssal Hornbeast", "Lodestone", ...)
            "0x4410000E": {"graphic": 0x6BDB, "amount": 1, "container": f"0x{PACK:08X}", "name": "Lodestone"},
            # user 2026-12-18: Winterlands tickets and the event's loot (train coal, engines, cars, track, snowballs);
            # the ticket, the coal and the track as the first run saw them (20261219_115610), the rest by the rares lists
            "0x4410000F": {"graphic": 0xB0CB, "amount": 2, "container": f"0x{PACK:08X}", "name": "winterlands 2026 ticket"},
            "0x44100010": {"graphic": 0x0913, "amount": 3, "container": f"0x{PACK:08X}", "name": "train coal"},
            "0x44100011": {"graphic": 0x4F02, "amount": 1, "container": f"0x{PACK:08X}", "name": "snowball"},
            "0x44100012": {"graphic": 0x4F03, "amount": 1, "container": f"0x{PACK:08X}", "name": "Circus Train Car"},
            "0x44100013": {"graphic": 0x4F04, "amount": 1, "container": f"0x{PACK:08X}", "name": "Caboose"}}
    room = Room(plan, loot)
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    picks = [(int.from_bytes(p[5:9], "big"), int.from_bytes(p[9:11], "big")) for p in room.sent
             if p[0] == 0xBF and p[4] == 0x15]
    want = [(int(s["serial"], 16), 1 if s["entry"] in (1095568, 3006348) else 0) for s in plan["steps"]]
    check("every step's entry picked by its cliloc, in the script's order (the recycler and the shelf: index 1)",
          out["ok"] and picks == want, f"{out.get('error')} {picks}")
    check("each step keeps its own line, heard before the next step's menu (no wait for it in between)",
          [len(s["lines"]) for s in out["steps"]] == [1] * len(plan["steps"])
          and next(s for s in out["steps"] if int(s["serial"], 16) == room.target_step)["lines"]
          == ["You add 3 items to the Resource Stockpile."],
          str([s["lines"] for s in out["steps"]]))
    tgt = next((p for p in room.sent if p[0] == 0x6C), None)
    check("the stockpile's Restock cursor answered with the backpack, as the script's `target 0x445E9F92`",
          tgt == actions.target_object(7, PACK, 0, 0, 0, 0x0E75, 0), str(tgt))
    moved = sorted(c["serial"] for c in out["chest"])
    check("research materials, the resource map, the paragon chest, the ore map, the rune, the cloth, the dye and the "
          "hunting permits, the Winterlands tickets, coal, snowball and train pieces from the pack's top level into the "
          "chest; the one in a bag, the potions, the rune tome and the tub stay",
          moved == ["0x44100001", "0x44100002", "0x44100005", "0x44100006", "0x44100007", "0x44100008",
                    "0x44100009", "0x4410000C", "0x4410000D", "0x4410000E", "0x4410000F", "0x44100010",
                    "0x44100011", "0x44100012", "0x44100013"] and not out["left"], str(out["chest"]))
    drops = [p for p in room.sent if p[0] == 0x08]
    check("each one lifted and dropped into the chest, opened first",
          room.sent.index(actions.dclick(CHEST)) < room.sent.index(drops[0])
          and drops == [actions.drop(int(s, 16), combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, CHEST) for s in moved],
          f"{len(drops)} drops")
    far = Room(plan, {})
    far.state["movement"]["pos"] = [400, 927, 1]
    try:
        dropoff.run(far, NoHuman(), plan, timeout=0.5)
        check("off the landing tile, out of reach: refused", False)
    except dropoff.DropoffError as e:
        check("off the landing tile, out of reach: refused before anything is sent",
              far.sent == [] and "within 2 tiles" in str(e), str(e))

    print("== loot the server never named (live 2026-11-22: a sealed paragon chest and a mount gear dye rode through four "
          "drop-offs): their names asked for first, as the client's hover would; kit named too stays ==")
    sealed, dye, shelf, mute = 0x4AF589DF, 0x4B1BC5A3, 0x41914174, 0x4C6E0214
    nameless = {f"0x{s:08X}": {"graphic": g, "amount": 1, "container": f"0x{PACK:08X}"}
                for s, g in ((sealed, 0x0E7C), (dye, 0x3BC0), (shelf, 0x6B92), (mute, 0x5EB6))}
    # capture 20261122_181713 22:44:07 / 22:45:17: the 0xFF sub 0x15 answers; the wall shelf is Logan's blessed kit
    room = Room(plan, nameless, names={sealed: "(sealed)", dye: "mount gear dye", shelf: "wall shelf"})
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    queries = [p for p in room.sent if p[0] == 0xFF and int.from_bytes(p[3:7], "big") == 9]
    check("one name query for the four, before the chest opens; the chest and the dye moved, the shelf and the item "
          "the server didn't name stay",
          out["ok"] and queries == [actions.item_query(sealed, dye, shelf, mute)]
          and room.sent.index(queries[0]) < room.sent.index(actions.dclick(CHEST))
          and sorted(c["serial"] for c in out["chest"]) == [f"0x{sealed:08X}", f"0x{dye:08X}"],
          f"{out.get('error')} {out['chest']} queries {[q.hex() for q in queries]}")
    # live 2026-12-17 (hunt-20261217-131528-d3a1): a lemura's dungeon antiquity, named by its kind alone, stayed in
    # the pack; the user's 'figurine' kit and an unlisted ring stay
    fig, kit, ring = 0x40D6EFB9, 0x4C6E0215, 0x4C6E0216
    loot = {f"0x{s:08X}": {"graphic": g, "amount": 1, "container": f"0x{PACK:08X}", "name": n}
            for s, g, n in ((fig, 0xB0B4, "purger figurine"), (kit, 0x2D8A, "pet figurine"),
                            (ring, 0x108A, "gold ring"))}
    room = Room(plan, loot)
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    check("a dungeon antiquity ('purger figurine') goes to the chest; other figurines and rings stay",
          out["ok"] and [c["serial"] for c in out["chest"]] == [f"0x{fig:08X}"], f"{out.get('error')} {out['chest']}")
    bare = Room(plan, {})
    dropoff.run(bare, NoHuman(), plan, timeout=0.5)
    check("nothing nameless in the pack: no query",
          not any(p[0] == 0xFF and int.from_bytes(p[3:7], "big") == 9 for p in bare.sent))

    print("== the tomes in a wooden shelf by the landing (the user's house, 2026-10-21) ==")
    shelf_serial = 0x5656B661
    tomes = [int(s["serial"], 16) for s in plan["steps"] if s.get("in") == "0x5656B661"]
    check("the shelf holds the seven tomes (rare cloth and lumber map tomes added 2026-12-11, the arcane rune tome "
          "2026-12-25)", len(tomes) == 7,
          str([hex(t) for t in tomes]))
    inside = {f"0x{shelf_serial:08X}": {"graphic": 0x0A9D, "x": 401, "y": 923, "z": 1, "name": "wooden shelf"},
              **{f"0x{t:08X}": {"graphic": 0x1234, "x": 60, "y": 80, "container": f"0x{shelf_serial:08X}"}
                 for t in tomes}}       # container-local x/y: nowhere near the landing as tiles
    room = Room(plan, inside)
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    first_menu = next(i for i, p in enumerate(room.sent) if p[0] == 0xBF and p[4] == 0x13)
    check("tomes inside a shelf 2 tiles off: reach is the shelf's tile, the shelf opened first, every step picked",
          out["ok"] and room.sent.index(actions.dclick(shelf_serial)) < first_menu
          and len([p for p in room.sent if p[0] == 0xBF and p[4] == 0x15]) == len(plan["steps"]),
          f"{out.get('error')}")
    room = Room(plan, {**inside, f"0x{shelf_serial:08X}": {**inside[f"0x{shelf_serial:08X}"], "x": 399}})
    try:
        dropoff.run(room, NoHuman(), plan, timeout=0.5)
        check("a shelf 4 tiles off: refused", False)
    except dropoff.DropoffError as e:
        check("a shelf 4 tiles off: refused before anything is sent", room.sent == [] and "within 2 tiles" in str(e),
              str(e))

    print("== back from a trip: the client has forgotten the shelf's contents (live 2026-10-21 22:32:36) ==")
    room = Room(plan, {f"0x{shelf_serial:08X}": inside[f"0x{shelf_serial:08X}"]})
    for t in tomes:
        del room.state["world"]["items"][f"0x{t:08X}"]
    room.contents[shelf_serial] = {k: v for k, v in inside.items() if k != f"0x{shelf_serial:08X}"}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    first_menu = next((i for i, p in enumerate(room.sent) if p[0] == 0xBF and p[4] == 0x13), None)
    check("tomes unknown: the shelf their steps name opened first, then every step picked",
          out["ok"] and first_menu is not None and room.sent.index(actions.dclick(shelf_serial)) < first_menu
          and len([p for p in room.sent if p[0] == 0xBF and p[4] == 0x15]) == len(plan["steps"]),
          f"{out.get('error')}")
    room = Room(plan, {f"0x{shelf_serial:08X}": inside[f"0x{shelf_serial:08X}"]})
    for t in tomes:
        del room.state["world"]["items"][f"0x{t:08X}"]
    try:
        dropoff.run(room, NoHuman(), plan, timeout=0.3)
        check("a tome not in the opened shelf: refused", False)
    except dropoff.DropoffError as e:
        check("a tome not in the opened shelf: refused before any menu",
              not any(p[0] == 0xBF for p in room.sent) and "isn't in the container 0x5656B661" in str(e), str(e))

    print("== a world save as the shelf opens (live 2026-10-29 16:57:47, hunt-20261029-160655-f26a) ==")
    room = SavingRoom(plan, {f"0x{shelf_serial:08X}": inside[f"0x{shelf_serial:08X}"]}, save_s=0.8)
    for t in tomes:
        del room.state["world"]["items"][f"0x{t:08X}"]
    room.contents[shelf_serial] = {k: v for k, v in inside.items() if k != f"0x{shelf_serial:08X}"}
    try:
        out = dropoff.run(room, NoHuman(), plan, timeout=0.3)
    except dropoff.DropoffError as e:
        out = {"ok": False, "error": str(e)}
    check("the save outlasts the 0.3 s wait: the shelf's open that comes after 'World save complete' is taken, "
          "one click, every step picked",
          out["ok"] and room.sent.count(actions.dclick(shelf_serial)) == 1
          and len([p for p in room.sent if p[0] == 0xBF and p[4] == 0x15]) == len(plan["steps"]), out.get("error"))


def test_dropoff_air_bubble():
    print("== a bouncing air bubble (~550k, user 2026-12-24) goes into the chest, named or not, from the pack or a loot "
          "bag; live 2026-12-24 20:12:47 the drop-off had its name and left it in the pack ==")
    plan = home.for_character("Logan Wolf")["dropoff"]
    pouch_s = 0x4C302375
    for where, at in (("the pack", PACK), ("the trapped loot pouch", pouch_s)):
        for name in ("bouncing air bubble", None):
            it = {"graphic": 0xDD8F, "amount": 1, "container": f"0x{at:08X}", **({"name": name} if name else {})}
            room = Room(plan, {"0x5595F907": it, f"0x{pouch_s:08X}": {"graphic": 0x0E79, "hue": 38, "amount": 1,
                                                                    "container": f"0x{PACK:08X}"}})
            out = dropoff.run(room, NoHuman(), plan, timeout=0.3, bags=[pouch_s])
            check(f"in {where}, {'named' if name else 'nameless'}: lifted into the chest, nothing left",
                  out["ok"] and [c["serial"] for c in out["chest"]] == ["0x5595F907"] and not out["left"]
                  and actions.drop(0x5595F907, combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, CHEST) in room.sent,
                  f"{out.get('error')} {out['chest']}")


class FullChest(Room):
    """The house chest full (live 2026-12-25 00:53:40): a lifted item is nowhere (0x1D), and after the drop it is back
    in its container with the server's line; one named in `merges` goes into a stack there and stays nowhere."""

    def __init__(self, plan, extra_items, merges=()):
        super().__init__(plan, extra_items)
        self.merges, self.cursor, self.back = merges, {}, None

    def send(self, pkt):
        items, key = self.state["world"]["items"], f"0x{int.from_bytes(pkt[1:5], 'big'):08X}"
        if pkt[0] == 0x07:
            self.sent.append(pkt)
            self.cursor[key] = items.pop(key)
        elif pkt[0] == 0x08:
            self.sent.append(pkt)
            if key not in self.merges:
                self.back = (time.monotonic() + 0.05, key)
        else:
            super().send(pkt)

    def poll(self):
        if self.back and time.monotonic() >= self.back[0]:
            self.state["world"]["items"][self.back[1]] = self.cursor[self.back[1]]
            self.back = None
            self.say("That container cannot hold more items.")
        return super().poll()


def test_dropoff_chest_full():
    print("== a full chest gives an item back: left, with its name and the server's line, not 'into the chest' (live "
          "2026-12-25 00:53:43: research materials, void orbs and a rune logged as stored, all three back in the pouch) ==")
    plan = home.for_character("Logan Wolf")["dropoff"]
    loot = {"0x569745B6": {"graphic": 0x5F72, "amount": 1, "container": f"0x{PACK:08X}", "name": "research materials"},
            "0x5697F273": {"graphic": 0x5740, "amount": 2, "container": f"0x{PACK:08X}", "name": "void orb"}}
    out = dropoff.run(FullChest(plan, loot), NoHuman(), plan)
    check("both refused: left, none called stored, the reason given",
          sorted(out["left"]) == sorted(loot) and out["chest"] == [] and not out["ok"]
          and "1 research materials, 2 void orb" in out["error"] and "cannot hold more items" in out["error"], str(out))
    out = dropoff.run(FullChest(plan, loot, merges=("0x5697F273",)), NoHuman(), plan)
    check("one merging into a stack there is stored, the other left",
          out["left"] == ["0x569745B6"] and [c["serial"] for c in out["chest"]] == ["0x5697F273"], str(out))


def test_dropoff_loot_bag():
    print("== the loot bag (the user's trapped pouch): the entries take from it closed; what to_chest names is lifted "
          "out after opening it, the trap going off first; nothing left for the chest: never opened ==")
    plan = home.for_character("Logan Wolf")["dropoff"]
    pouch_s = 0x4C302375
    bag = {f"0x{pouch_s:08X}": {"graphic": 0x0E79, "hue": 38, "amount": 1, "container": f"0x{BAG:08X}"},
           # 20261214_103906: the pouch's gems went with the Restock; an aggression rune 0x9BD4 stayed for the chest
           "0x48D9F8F5": {"graphic": 0x0F15, "amount": 3, "container": f"0x{pouch_s:08X}"},
           "0x48D9F8F6": {"graphic": 0x9BD4, "amount": 1, "container": f"0x{pouch_s:08X}"},
           "0x48D9F8F7": {"graphic": 0x5F72, "amount": 1, "container": f"0x{PACK:08X}", "name": "research materials"}}
    room = Room(plan, copy.deepcopy(bag))
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s])
    opens = [i for i, p in enumerate(room.sent) if p == actions.dclick(pouch_s)]
    lift = room.sent.index(actions.lift(0x48D9F8F6, 1))
    check("the rune in the pouch and the research materials in the pack into the chest; the citrine taken by the "
          "Restock, never lifted", out["ok"] and sorted(c["serial"] for c in out["chest"]) == ["0x48D9F8F6",
                                                                                            "0x48D9F8F7"]
          and actions.lift(0x48D9F8F5, 3) not in room.sent, f"{out.get('error')} {out['chest']}")
    check("the pouch double-clicked twice (its trap, then the open) after the steps and before the rune's lift; "
          "the rune dropped into the chest", len(opens) == 2 and opens[1] < lift
          and opens[0] > max(i for i, p in enumerate(room.sent) if p[0] == 0xBF and p[4] == 0x15)
          and out["opened"] == [f"0x{pouch_s:08X}"]
          and actions.drop(0x48D9F8F6, combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, CHEST) in room.sent,
          f"{out} {[p.hex() for p in room.sent if p[0] in (0x06, 0x07, 0x08)]}")
    room = Room(plan, {k: dict(v) for k, v in bag.items() if k != "0x48D9F8F6"})
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s])
    check("the entries emptied the pouch of all but nothing for the chest: the pouch never double-clicked",
          out["ok"] and actions.dclick(pouch_s) not in room.sent and not out["opened"], str(out))
    old = 0x4BBC05E7                                  # a loot bag popped earlier (a Paralyze): spent, a map still in it
    two = {**copy.deepcopy(bag),
           f"0x{old:08X}": {"graphic": 0x0E79, "hue": 0, "amount": 1, "container": f"0x{BAG:08X}"},
           "0x4BE8B326": {"graphic": 0x1120A, "amount": 1, "container": f"0x{old:08X}"}}
    room = Room(plan, two)
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[old, pouch_s])
    check("two loot bags (one popped earlier, the one in use): the map and the rune into the chest; the spent one opened "
          "with one double-click, the live one with two",
          out["ok"] and sorted(c["serial"] for c in out["chest"]) == ["0x48D9F8F6", "0x48D9F8F7", "0x4BE8B326"]
          and room.sent.count(actions.dclick(old)) == 1 and room.sent.count(actions.dclick(pouch_s)) == 2
          and out["opened"] == [f"0x{old:08X}", f"0x{pouch_s:08X}"], str(out.get("error")) + str(out["chest"]))
    # live 2026-12-16 14:04 (hunt-20261216-134533-0090): the pouch was opened for the rune and a carpet dye stayed in
    # it, never named (no client hovers a closed pouch's items); to_chest takes every "dye"
    dye = 0x48D9F8F8
    with_dye = {**copy.deepcopy(bag), f"0x{dye:08X}": {"graphic": 0x4C3B, "amount": 1, "container": f"0x{pouch_s:08X}"}}
    room = Room(plan, copy.deepcopy(with_dye), names={dye: "carpet dye"})
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s])
    check("a nameless item left in the pouch: into the chest with the rune, no name needed (the pouch goes whole)",
          out["ok"] and sorted(c["serial"] for c in out["chest"]) == ["0x48D9F8F6", "0x48D9F8F7", f"0x{dye:08X}"]
          and actions.item_query(dye) not in room.sent, f"{out.get('error')} {out['chest']}")
    only_dye = {k: dict(v) for k, v in with_dye.items() if k != "0x48D9F8F6"}
    room = Room(plan, only_dye, names={dye: "carpet dye"})
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s])
    check("only a nameless item left: the pouch opened for it all the same, the dye into the chest",
          out["ok"] and f"0x{dye:08X}" in [c["serial"] for c in out["chest"]] and out["opened"] == [f"0x{pouch_s:08X}"],
          f"{out.get('error')} {out['chest']} {out['opened']}")
    print("== everything in a loot pouch but the kit (user 2026-12-17: 'drop off everything that isn't our own "
          "instrument or crook'; live 2026-12-17 the pouches 0x40C76FBA and 0x49334689) ==")
    gorget, drum, gems, gemshorn, crook, spare = 0x40DF9080, 0x40E8D1F8, 0x40E94D1A, 0x489398F0, 0x489375D8, 0x48A35B5A
    kit_pouch = 0x49334689
    mixed = {f"0x{pouch_s:08X}": {"graphic": 0x0E79, "hue": 38, "amount": 1, "container": f"0x{BAG:08X}"},
             f"0x{kit_pouch:08X}": {"graphic": 0x0E79, "hue": 38, "amount": 1, "container": f"0x{BAG:08X}"},
             f"0x{gorget:08X}": {"graphic": 0x13D6, "amount": 1, "container": f"0x{pouch_s:08X}"},
             f"0x{drum:08X}": {"graphic": 0x0E9C, "amount": 1, "container": f"0x{pouch_s:08X}"},
             f"0x{gems:08X}": {"graphic": 0x0F2D, "amount": 2, "container": f"0x{pouch_s:08X}"},
             f"0x{spare:08X}": {"graphic": 0x0E79, "hue": 38, "amount": 1, "container": f"0x{pouch_s:08X}"},
             f"0x{gemshorn:08X}": {"graphic": 0x4E26, "hue": 1882, "amount": 1, "container": f"0x{kit_pouch:08X}"},
             f"0x{crook:08X}": {"graphic": 0x0E81, "hue": 1763, "amount": 1, "container": f"0x{kit_pouch:08X}"}}
    room = Room(plan, copy.deepcopy(mixed))
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s, kit_pouch], looted={gorget, drum, gems})
    check("the gorget, the looted drum and the gems into the chest, no names asked; the gemshorn, the crook and the "
          "spare pouch stay, and the kit's pouch is never opened",
          out["ok"] and sorted(c["serial"] for c in out["chest"]) == sorted(f"0x{s:08X}" for s in (gorget, drum, gems))
          and actions.dclick(kit_pouch) not in room.sent and not any(p[0] == 0xFF for p in room.sent),
          f"{out.get('error')} {out['chest']}")
    room = Room(plan, {k: dict(v) for k, v in mixed.items() if k != f"0x{gemshorn:08X}"})
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5, bags=[pouch_s, kit_pouch], looted={gorget, drum, gems})
    check("no instrument of ours left in the pack: the looted drum stays to play (the vault may be empty)",
          out["ok"] and sorted(c["serial"] for c in out["chest"]) == sorted(f"0x{s:08X}" for s in (gorget, gems)),
          f"{out.get('error')} {out['chest']}")
    room = Room(plan, copy.deepcopy(bag))
    room.restock_takes = {0x0F15}
    out = dropoff.run(room, NoHuman(), plan, timeout=0.5)
    check("without the bag (as before): the pouch's rune stays, only the pack's top level moves",
          out["ok"] and [c["serial"] for c in out["chest"]] == ["0x48D9F8F7"] and actions.dclick(pouch_s)
          not in room.sent, str(out["chest"]))


def main():
    test_dropoff()
    test_dropoff_air_bubble()
    test_dropoff_chest_full()
    test_dropoff_loot_bag()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {json.dumps(FAILURES)}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
