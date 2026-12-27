"""Resupply from a Storage Shelf as one deterministic flow (live 2026-10-04, Outland Dan;
docs/NOTES.md "Storage shelves"; wiki Storage_Shelf).

A Storage Shelf holds what players stocked in it; each character has one Loadout, saved per
character and shared by every shelf. Its "Resupply" button (the wiki's "Begin
Resupply") equips the loadout's missing gear and tops the pack's quantities up to the
loadout amounts. What the shelf lacks isn't given: the server says "No resupply: <item>"
once per item. "Restock" brings a target cursor; the user's routine (2026-10-05) answers it
with our own backpack, so the shelf takes everything in the pack it may hold (spent pouches,
spare potions, ...), and then Resupply: we walk away with exactly the loadout. This module
never edits the loadout and never presses Clear.

IO-agnostic like room.py: `io` has send(pkt) and poll() -> (state, new world events)
(escape.LinkIO for runners, ctl._CtlIO for ctl)."""

from __future__ import annotations

import re
import time

import actions
import escape
from agent_link import Deadline, cheb
from combat import CLILOC_ACTION_WAIT
from room import labelled_button
from uo import gumps

SHELF_GUMP_ID = 0xC0B1026D            # "Storage Shelf" (live 2026-10-04; Razor scripts wait for 3232825965)
# Buttons that change the shelf or the loadout [INFERENCE from their labels and the wiki; never
# pressed; live layout 2026-10-04]: never pressed here, and `ctl act gump` refuses them while the
# shelf shows that label.
SHELF_REFUSED = {1000: "Restock", 16: "Clear"}   # Restock only through resupply(restock=True)
RESTOCK_ADDED = re.compile(r"^(\d+) items? (?:were|was) added")   # "1 items were added." (live, a drop)
NOTHING_TO_ADD = "does not contain any items that may be added"   # "That container does not ..." (live)
PARTIAL = re.compile(r"^Partial resupply: (.+)$")   # some of the item given, not the loadout's amount (live)
SHELF_NAME = "storage shelf"          # tiledata name part ("spring storage shelf", "storage shelf")
DROP_AUTO = 0x7FFFFFFF               # drop-into-container auto position (combat.DROP_AUTO)
SHELF_RANGE = 2                       # tiles: the DTF shelf opened from 2 (live)
SECURE_CLILOC = 501647                # "That is secure." (a shelf this character may not use)
MISSING = re.compile(r"^No resupply: (.+)$")   # one per loadout item the shelf couldn't give (live)
NONE_AVAILABLE = "Unable to resupply: no items available."   # nothing it could give (live, both shelves)
BUSY_RETRY_S = 0.6                    # after 500119 "You must wait to perform another action.": the click again
BUSY_TRIES = 4                        # double-clicks in all
EVENT_WAIT_S = 4.0
SETTLE_S = 0.6                        # after the shelf's answer: late item packets and messages
RETRIEVE_GUMP_ID = 0xBEC6217A         # "Retrieve Items": amount entry 1, "Retrieve" button 2 (live 20260930_123206)
RETRIEVE_BUTTON = 2
RETRIEVE_ENTRY = 1
PAGE_BUTTON = 3                       # the stock pane's page arrow ("Page 1/6"; docs/NOTES.md "Storage shelves")
PAGE_TEXT = re.compile(r"^(\d+)/(\d+)$")


class ShelfError(Exception):
    """The resupply couldn't go on (the message says why)."""


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def _tile_name(graphic: int) -> str:
    import uomap
    return uomap.tiledata().item(graphic).name or ""


def is_shelf_gump(e: dict) -> bool:
    return e.get("ev") == "gump_open" and e.get("gump_id") is not None and _serial(e["gump_id"]) == SHELF_GUMP_ID


def find_shelves(state: dict) -> list[tuple[int, int, str]]:
    """[(distance, serial, name)] of the storage shelves the world model has on the ground,
    nearest first (tiledata name holds 'storage shelf')."""
    pos = state["movement"].get("pos")
    out = []
    for key, it in (state["world"].get("items") or {}).items():
        if it.get("container") is not None or it.get("x") is None or it.get("graphic") is None or not pos:
            continue
        name = _tile_name(it["graphic"])
        if SHELF_NAME in name.lower():
            out.append((cheb((it["x"], it["y"]), tuple(pos[:2])), _serial(key), name))
    return sorted(out)


def carried(state: dict) -> dict:
    """{serial: {graphic, hue, amount, worn}} of what we wear and what is in the backpack at any depth."""
    world = state["world"]
    me = state["movement"].get("self_serial")
    pack = escape.backpack(world, me) if me is not None else None
    out = {}
    for key, it in (world.get("items") or {}).items():
        s = _serial(key)
        worn = it.get("layer") is not None and it.get("container") is not None and _serial(it["container"]) == me
        if worn or (pack is not None and s != pack and escape.in_pack(world, s, pack)):
            out[s] = {"graphic": it.get("graphic"), "hue": it.get("hue"), "amount": it.get("amount") or 1,
                      "worn": worn}
    return out


def gained(before: dict, after: dict, labels: dict | None = None) -> list[dict]:
    """What came in: new serials, and stacks that grew (amount added)."""
    labels = labels or {}
    out = []
    for s, it in after.items():
        old = before.get(s)
        n = it["amount"] - (old["amount"] if old else 0)
        if old is None or n > 0:
            amount = n if old else it["amount"]
            name = labels.get(f"0x{s:08X}")
            if name is None and it["graphic"] is not None:
                import uomap
                name = uomap.display_name(_tile_name(it["graphic"]), amount > 1)   # "Black Pearl%s%" -> "Black Pearls"
            out.append({"serial": f"0x{s:08X}", "graphic": None if it["graphic"] is None else f"0x{it['graphic']:04X}",
                        "hue": it["hue"], "name": name, "amount": amount, "worn": it["worn"]})
    return out


def summary(added: list) -> str:
    """'3 pouch, 10 Garlic': the added items by name, amounts summed ('nothing' when none)."""
    total = {}
    for x in added:
        total[x["name"]] = total.get(x["name"], 0) + (x["amount"] or 0)
    return ", ".join(f"{n} {name}" for name, n in total.items()) or "nothing"


class _Flow:
    def __init__(self, io, human):
        self.io, self.human, self.heard = io, human, []

    def wait(self, done, timeout: float) -> list:
        """The events until one is `done` or the timeout, which a world save doesn't use up (agent_link.Deadline)."""
        deadline, got = Deadline(timeout, getattr(self.io, "save_t0", None)), []
        while True:
            _, evs = self.io.poll()
            got += evs
            deadline.see(evs)
            if any(done(e) for e in evs) or deadline.over():
                self.heard += [e for e in got if e.get("ev") in ("speech_heard", "cliloc")]
                return got
            time.sleep(0.05)

    def send_wait(self, pkt: bytes, done, what: str, timeout: float = EVENT_WAIT_S) -> list:
        self.io.poll()
        try:
            self.io.send(pkt)
        except Exception as e:
            raise ShelfError(f"{what}: {e}")
        return self.wait(done, timeout)

    def use(self, serial: int, done, timeout: float) -> list:
        """Double-click the shelf and wait for `done`; refused with 500119 "You must wait to perform another action."
        (another item use just before, or clicks queued through a world save), again after BUSY_RETRY_S. Live
        2026-12-26 (mining-20261226-205143-eaca): 20:51:46.13, 0.4 s after the runebook's double-click, and 20:58:20.34,
        inside a 3.2 s save: refused both times, read as "the shelf didn't open within 4 s", no resupply."""
        def busy(e):
            return e.get("ev") == "cliloc" and e.get("cliloc") == CLILOC_ACTION_WAIT
        for n in range(BUSY_TRIES):
            if n:
                time.sleep(BUSY_RETRY_S)
            got = self.send_wait(actions.dclick(serial), lambda e: done(e) or busy(e),
                                 f"double-clicking the shelf 0x{serial:08X}", timeout)
            if any(done(e) for e in got) or not any(busy(e) for e in got):
                break
        return got

    def reply(self, g: dict, button: int) -> bytes:
        return actions.gump_reply(_serial(g["serial"]), _serial(g["gump_id"]), button,
                                  g.get("layout") or "", g.get("lines") or [])


def resupply(io, human, shelf: int | None = None, *, walk=None, timeout: float = EVENT_WAIT_S,
             restock: bool = False) -> dict:
    """Resupply from `shelf` (a serial), else from the nearest storage shelf in view that this
    character may use ("That is secure." moves on to the next one). A shelf farther than
    SHELF_RANGE is walked to first (walk(serial, SHELF_RANGE), the caller's guarded walker).
    The shelf is double-clicked; with `restock`, "Restock" is pressed and its cursor answered
    with our backpack (the shelf takes what it may hold of the pack; `restocked` its lines,
    `gone` what left the pack); then "Resupply" after a reading pause and the shelf's answer
    read: "No resupply: <item>" per item it couldn't give, then the shelf again, which is
    closed. Returns {ok, shelf, name, missing [item names], none_available ("Unable to
    resupply: no items available.": the shelf had nothing the loadout still wanted), lines [the
    server's lines that mention resupply], added [{serial, graphic, hue, name, amount, worn}],
    partial ["Partial resupply: <item>": some given, short of the loadout's amount; live
    2026-10-05], secure [shelves refused], heard} (+ restocked, gone with `restock`)."""
    flow = _Flow(io, human)
    st, _ = io.poll()
    shelves = find_shelves(st)
    if shelf is not None:
        shelves = [s for s in shelves if s[1] == shelf] or [(None, shelf, None)]
    if not shelves:
        raise ShelfError("no storage shelf in view")
    secure = []
    for dist, serial, name in shelves:
        if dist is not None and dist > SHELF_RANGE:
            if walk is None:
                raise ShelfError(f"the {name or 'shelf'} 0x{serial:08X} is {dist} tiles away and no walker was given")
            walk(serial, SHELF_RANGE)
        human.wait("use")
        got = flow.use(serial, lambda e: is_shelf_gump(e) or e.get("ev") == "cliloc" and e.get("cliloc") == SECURE_CLILOC,
                       timeout)
        g = next((e for e in reversed(got) if is_shelf_gump(e)), None)
        if g is None:
            if any(e.get("ev") == "cliloc" and e.get("cliloc") == SECURE_CLILOC for e in got):
                secure.append(f"0x{serial:08X}")
                continue
            raise ShelfError(f"the shelf 0x{serial:08X} didn't open within {timeout:g} s")
        extra = {}
        if restock:
            g, extra = _restock(flow, io, human, g, timeout)
        button = labelled_button(g, "Resupply")
        if button is None:
            io.send(flow.reply(g, 0))
            raise ShelfError(f"the shelf's menu has no Resupply button: {[t for t in g.get('lines') or [] if t]}")
        st, _ = io.poll()
        before = carried(st)
        human.wait("menu")
        got = flow.send_wait(flow.reply(g, button), is_shelf_gump, "pressing Resupply", timeout)
        got += flow.wait(lambda e: False, SETTLE_S)
        again = next((e for e in reversed(got) if is_shelf_gump(e)), None)
        if again is not None:
            human.wait("read")
            io.send(flow.reply(again, 0))
        st, _ = io.poll()
        said = [(e.get("text") or "").strip() for e in got if e.get("ev") == "speech_heard"]
        missing = [m.group(1).strip() for t in said for m in [MISSING.match(t)] if m]
        partial = [m.group(1).strip() for t in said for m in [PARTIAL.match(t)] if m]
        return {"ok": again is not None, "shelf": f"0x{serial:08X}", "name": name, "missing": missing,
                "partial": partial,
                "none_available": NONE_AVAILABLE in said,
                "lines": [t for t in said if "resupply" in t.lower()],
                "added": gained(before, carried(st), st["world"].get("labels")), "secure": secure,
                "heard": flow.heard, **extra,
                **({} if again is not None else {"error": f"no answer from the shelf within {timeout:g} s"})}
    raise ShelfError(f"every storage shelf in view is secured against this character: {secure}")


def stock_rows(g: dict) -> list[dict]:
    """The stock pane's item rows of shelf gump `g`: [{button, graphic, hue, stock}]. Each row is a tilepic (or
    tilepichue), its button (130-139, 230-239, 330-339: the three columns) and the stock count as the next text
    (fixture harness/testdata/shelf_gumps.json 'dtf': 0x0F0C greater heal at 330, 0x6496 vet supplies at 236)."""
    lines = list(g.get("lines") or [])
    rows, pic, row = [], None, None
    for cmd, rest in gumps._ENTRY.findall(g.get("layout") or ""):
        cmd, n = cmd.lower(), gumps._ints(rest)
        if cmd in ("tilepic", "tilepichue") and len(n) >= 3:
            pic = (n[2], n[3] if cmd == "tilepichue" and len(n) >= 4 else 0)
        elif cmd == "button" and len(n) >= 7 and n[4] == 1 and n[6] >= 100 and 30 <= n[6] % 100 <= 39:
            row = {"button": n[6], "graphic": pic[0] if pic else None, "hue": pic[1] if pic else None, "stock": None}
            rows.append(row)
            pic = None
        elif cmd == "text" and len(n) >= 4 and row is not None and row["stock"] is None:
            t = lines[n[3]].strip() if 0 <= n[3] < len(lines) else ""
            row["stock"] = int(t) if t.isdigit() else None
            row = None
    return rows


def stock_page(g: dict) -> tuple[int, int] | None:
    """(page, pages) of the stock pane: the 'k/N' text on the page arrow's row (PAGE_BUTTON)."""
    for b in gumps.controls(g.get("layout") or "", g.get("lines") or [])["buttons"]:
        if b["id"] == PAGE_BUTTON:
            for t in b.get("near") or []:
                if (m := PAGE_TEXT.match(t["text"])):
                    return int(m.group(1)), int(m.group(2))
    return None


def is_retrieve_gump(e: dict) -> bool:
    return e.get("ev") == "gump_open" and e.get("gump_id") is not None and _serial(e["gump_id"]) == RETRIEVE_GUMP_ID


def retrieve(io, human, shelf: int, graphic: int, amount: int, *, hue: int | None = None,
             timeout: float = EVENT_WAIT_S) -> dict:
    """Take `amount` of `graphic` (and `hue`, when given) out of the shelf's stock, beyond the loadout: double-click the
    shelf (in reach: the caller's walk), page the stock pane (PAGE_BUTTON) to the item's row, press it ("Retrieve
    Items" opens with the stock available), answer it with the amount (at most what's available), and read what came
    into the pack. Returns {ok, got, available, asked, lines, heard}; `error` when the item isn't stocked or a gump
    didn't come. The shelf's gump is closed (0) at the end. Never presses Restock, Clear or Edit Loadout."""
    flow = _Flow(io, human)
    human.wait("use")
    got = flow.use(shelf, is_shelf_gump, timeout)
    g = next((e for e in reversed(got) if is_shelf_gump(e)), None)
    if g is None:
        raise ShelfError(f"the shelf 0x{shelf:08X} didn't open within {timeout:g} s")
    seen = set()
    while True:
        row = next((r for r in stock_rows(g) if r["graphic"] == graphic and (hue is None or r["hue"] == hue)), None)
        page = stock_page(g)
        if row is not None or page is None or page[0] >= page[1] or page in seen:
            break
        seen.add(page)
        human.wait("menu")
        got = flow.send_wait(flow.reply(g, PAGE_BUTTON), is_shelf_gump, "turning the stock page", timeout)
        g = next((e for e in reversed(got) if is_shelf_gump(e)), None)
        if g is None:
            raise ShelfError(f"the shelf didn't show its next stock page within {timeout:g} s")
    if row is None:
        io.send(flow.reply(g, 0))
        return {"ok": False, "got": 0, "available": 0, "asked": 0, "lines": [], "heard": flow.heard,
                "error": f"0x{graphic:04X} isn't stocked on the shelf"}
    human.wait("menu")
    got = flow.send_wait(flow.reply(g, row["button"]), is_retrieve_gump, "opening the item's row", timeout)
    r = next((e for e in reversed(got) if is_retrieve_gump(e)), None)
    if r is None:
        raise ShelfError(f"no 'Retrieve Items' after the row 0x{graphic:04X} within {timeout:g} s")
    rl = [t.strip() for t in r.get("lines") or []]
    avail = next((int(rl[i + 1]) for i, t in enumerate(rl[:-1]) if t == "Available" and rl[i + 1].isdigit()),
                 row["stock"] or 0)
    n = min(amount, avail)
    if n <= 0:
        io.send(flow.reply(r, 0))
        return {"ok": False, "got": 0, "available": avail, "asked": 0, "lines": [], "heard": flow.heard,
                "error": f"none of 0x{graphic:04X} available"}
    st, _ = io.poll()
    before = sum(it["amount"] for it in carried(st).values() if it["graphic"] == graphic and not it["worn"])
    human.wait("read")
    button = labelled_button(r, "Retrieve") or RETRIEVE_BUTTON
    got = flow.send_wait(actions.gump_reply(_serial(r["serial"]), _serial(r["gump_id"]), button,
                                            r.get("layout") or "", r.get("lines") or [], {RETRIEVE_ENTRY: str(n)}),
                         lambda e: is_shelf_gump(e) or e.get("ev") == "speech_heard", "retrieving", timeout)
    got += flow.wait(lambda e: False, SETTLE_S)
    for e in got:
        if is_shelf_gump(e) or is_retrieve_gump(e):
            io.send(flow.reply(e, 0))
    st, _ = io.poll()
    after = sum(it["amount"] for it in carried(st).values() if it["graphic"] == graphic and not it["worn"])
    said = [(e.get("text") or "").strip() for e in got if e.get("ev") == "speech_heard"]
    return {"ok": after > before, "got": after - before, "available": avail, "asked": n, "lines": said,
            "heard": flow.heard}


def restock_item(io, human, shelf: int, item: int, *, timeout: float = EVENT_WAIT_S) -> dict:
    """One item onto `shelf` (within SHELF_RANGE) by drag and drop: lifted from the pack and dropped on the shelf
    (the shelf's serial as the drop container). User 2026-12-16: "Full durability (i.e. it has been repaired) armor
    single pieces can just be dragged and dropped onto the shelf"; the caller repairs it first. The shelf's Restock
    cursor wants a container (live 2026-12-16 aimed at the item: "That is not a container."). Returns {ok (the item
    left the pack), restocked [what the server said], heard}. ShelfError when the shelf is out of reach."""
    flow = _Flow(io, human)
    st, _ = io.poll()
    dist = next((d for d, s, _ in find_shelves(st) if s == shelf), None)
    if dist is not None and dist > SHELF_RANGE:
        raise ShelfError(f"the shelf 0x{shelf:08X} is {dist} tiles away")
    key = f"0x{item:08X}"
    if item not in carried(st):
        raise ShelfError(f"0x{item:08X} isn't in the pack")
    it = st["world"]["items"].get(key) or {}
    human.wait("use")
    got = flow.send_wait(actions.lift(item, it.get("amount") or 1), lambda e: e.get("ev") == "lift_reject",
                         f"lifting 0x{item:08X}", 0.3)
    rejected = any(e.get("ev") == "lift_reject" for e in got)
    if not rejected:
        human.wait("drag")
        got += flow.send_wait(actions.drop(item, DROP_AUTO, DROP_AUTO, 0, 0, shelf),
                              lambda e: e.get("ev") == "lift_reject", f"dropping on the shelf 0x{shelf:08X}", SETTLE_S)
        rejected = any(e.get("ev") == "lift_reject" for e in got)
    st, _ = io.poll()
    said = [(e.get("text") or "").strip() for e in got if e.get("ev") in ("speech_heard", "cliloc") and e.get("text")]
    return {"ok": not rejected and item not in carried(st), "restocked": said, "heard": flow.heard}


def _restock(flow: _Flow, io, human, g: dict, timeout: float) -> tuple[dict, dict]:
    """Restock with our backpack (the user's routine, 2026-10-05): the
    button, its cursor answered with it, the shelf's answer read. Returns (the shelf's gump again,
    {restocked: its lines, gone: [{serial, graphic, hue, amount}] that left the pack})."""
    button = labelled_button(g, "Restock")
    if button is None:
        io.send(flow.reply(g, 0))
        raise ShelfError(f"the shelf's menu has no Restock button: {[t for t in g.get('lines') or [] if t]}")
    st, _ = io.poll()
    world, me = st["world"], st["movement"].get("self_serial")
    pack = escape.backpack(world, me) if me is not None else None
    if pack is None:
        io.send(flow.reply(g, 0))
        raise ShelfError("the backpack isn't known to the world model")
    before = carried(st)
    human.wait("menu")
    got = flow.send_wait(flow.reply(g, button), lambda e: e.get("ev") == "target", "pressing Restock", timeout)
    cur = next((e for e in reversed(got) if e.get("ev") == "target"), None)
    if cur is None:
        again = next((e for e in reversed(got) if is_shelf_gump(e)), None)
        if again is not None:
            io.send(flow.reply(again, 0))
        raise ShelfError(f"no target cursor after Restock: {[e.get('text') for e in got if e.get('ev') == 'speech_heard']}")
    aim = pack
    it = world["items"].get(f"0x{aim:08X}") or {}
    human.wait("aim")
    got = flow.send_wait(actions.target_object(cur["cursor_id"], aim, it.get("x") or 0, it.get("y") or 0,
                                               it.get("z") or 0, it.get("graphic") or 0x0E75,
                                               cur.get("cursor_type") or 0),
                         is_shelf_gump, "targeting the backpack",
                         timeout)
    got += flow.wait(lambda e: False, SETTLE_S)
    again = next((e for e in reversed(got) if is_shelf_gump(e)), None)
    said = [(e.get("text") or "").strip() for e in got if e.get("ev") == "speech_heard"]
    if again is None:
        raise ShelfError(f"the shelf didn't come back after the Restock: {said}")
    st, _ = io.poll()
    after = carried(st)
    gone = [{"serial": f"0x{s:08X}", "graphic": None if it["graphic"] is None else f"0x{it['graphic']:04X}",
             "hue": it["hue"], "amount": it["amount"] - (after[s]["amount"] if s in after else 0)}
            for s, it in before.items() if s not in after or after[s]["amount"] < it["amount"]]
    return again, {"restocked": [t for t in said if RESTOCK_ADDED.match(t) or NOTHING_TO_ADD in t], "gone": gone}
