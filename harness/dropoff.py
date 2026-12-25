"""The home drop-off as one deterministic flow: the user's Razor script "New Drop Off" (F5 in
the profile "Logan Wolf Tribard Tamer"; ClassicUO/Data/Plugins/Assistant/Scripts/New Drop Off.razor),
plus what it leaves in the pack (user 2026-10-15: research materials and resource maps, into the home
chest "for now, we'll buy tomes later").

The script is a list of `menu <serial> <index>` lines: each opens that item's context menu (0xBF sub
0x13) and picks an entry (0xBF sub 0x15); the resource stockpile's "Restock" brings a target cursor
answered with the backpack. Live (capture 20261015_210709, 21:29:49-22:45:44, five runs) every step
answered with one system line: "No undecoded …" / "You deposit …" / "N recycled …" / "You add …". The
steps and their entries come from the character's home (harness/data/homes.json `dropoff`); an entry is
picked by its cliloc, not its index, so a menu that changes order can't press the wrong one.

Pace (user 2026-10-17: "My Razor dropoff script finishes like instantly"): Razor sent all eight requests and
picks in 0.12 s (21:29:49.407-.526, 3-4 ms apart, the backpack 94 ms after the stockpile's pick). Here each pick
waits only for its menu (one round trip: the entry is chosen by cliloc) and the stockpile's cursor, nothing
else; a step's line is the system text heard before the next step's menu (the server answers in order).

Then every item in the backpack's top level (never the user's own bags or anything worn) that `to_chest` names goes into
the home chest: lift, a drag pause, drop (the stock drag). A loot bag that is a trapped pouch is emptied into the chest
whole (user 2026-12-17: "We should really be dropping off ALL the loot gathered ... just drop off everything that isn't
our own instrument or crook"; bag_loot): only the kit stays, a crook, our instruments and the pouches. An instrument is
ours unless our loots took it (`looted`, the serials in the hunt's `loot` events): the world model has no names for a
closed pouch's items (live 2026-12-17 the gemshorn 0x489398F0 beside the crook and a looted drum 0x40E8D1F8 beside the
gems were both nameless), and instruments don't stack, so a looted one keeps its serial. When no instrument of ours
would stay in the pack, one looted instrument stays too: a run with none goes to the vault, and the vault can be empty
(live 2026-12-16 21:36:07 "ABORTED: re-gear: no instrument").

The loot bags (`bags`: the trapped pouches our loot went into, pouch.loot_bags; docs/HUNT_LOOP.md "Loot"): the script's
"from backpack" entries take what they take out of it closed, as from the pack's top level (the user's drop-offs,
20261214_103906 8144.4-8144.5: the pouch's aspect cores, gems and gold went with the picks; pouch.py's docstring). What
`to_chest` names stays in it (runes, maps); a closed pouch's items can't be lifted, so the bag is opened as the user
opens it: only then, and only when the world model knows such an item in it or an item it can't name yet (no client
hovers a closed pouch's items: live 2026-12-16 a carpet dye stayed in an opened pouch, nameless), its trap going off
on the first double-click if still live (pouch.open_container); then the nameless ones are named (the item query a
hover sends) and every `to_chest` item lifted and dropped into the chest.

IO-agnostic like shelf.py and stockpile.py: `io` has send(pkt) and poll() -> (state, new world
events) (escape.LinkIO for runners, ctl._CtlIO for ctl)."""

from __future__ import annotations

import re
import time

import actions
import combat
import pouch
import regear
import tamer

EVENT_WAIT_S = 3.0
LINE_WAIT_S = 1.5             # after the last pick: its line (the server's lines come within ~0.1 s live)
RANGE = 2                     # every drop-off item stands within 2 tiles of the home landing tile
NAME_BATCH = 5                # serials in one name query, as the client batches them (actions.item_query)
NAME_WAIT_S = 1.0             # for a name query's answer (sub 0x15; ~0.05 s live)
MERGED_S = 1.0                # a dropped item still nowhere this long after its lift is merged into a stack in the chest: on
#                               the cursor it is nowhere too, and a refused one is back where it was 0.05 s after the drop
REFUSED = re.compile(r"container cannot hold", re.I)   # the server's line for a full chest


class DropoffError(Exception):
    """The drop-off couldn't go on (the message says why)."""


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def _lines(evs: list) -> list[str]:
    return [(e.get("text") or "").strip() for e in evs if e.get("ev") == "speech_heard"
            and _serial(e.get("serial") or 0xFFFFFFFF) == 0xFFFFFFFF]


class _Flow:
    def __init__(self, io):
        self.io, self.heard = io, []

    def wait(self, done, timeout: float, seen: list = ()) -> list:
        """The events until one is `done` or the timeout; a world save doesn't use up the timeout (agent_link.Deadline:
        live 2026-10-29 16:57:47, hunt-20261029-160655-f26a, the shelf's open went out during "The world is saving,
        please wait." and the 3 s wait gave up before the server answered: the run aborted with 41k gp carried)."""
        from agent_link import Deadline
        deadline, got = Deadline(timeout, getattr(self.io, "save_t0", None)), []
        deadline.see(seen)            # a save's start line heard just before the send
        while True:
            _, evs = self.io.poll()
            got += evs
            deadline.see(evs)
            if any(done(e) for e in evs) or deadline.over():
                self.heard += [e for e in got if e.get("ev") in ("speech_heard", "cliloc")]
                return got
            time.sleep(0.05)

    def send_wait(self, pkt: bytes, done, what: str, timeout: float) -> list:
        _, pre = self.io.poll()       # what came since the last look (a previous pick's line) is kept
        try:
            self.io.send(pkt)
        except Exception as e:
            raise DropoffError(f"{what}: {e}")
        self.heard += [e for e in pre if e.get("ev") in ("speech_heard", "cliloc")]
        return pre + self.wait(done, timeout, pre)


def _name_rule(n: str):
    """A to_chest name as whole words, a trailing plural s allowed ("dye" in "mount gear dye", not "dyeing tub");
    lookarounds, not \\b, so a name in brackets ("(sealed)", a sealed paragon chest's whole name) matches too."""
    return re.compile(rf"(?<!\w){re.escape(n.lower())}s?(?!\w)")


def _top_level(state: dict):
    """(serial, item) of the backpack's top level, nothing worn."""
    items = state["world"]["items"]
    pack = combat.backpack(items, state["movement"].get("self_serial"))
    if pack is None:
        return []
    return [(_serial(k), it) for k, it in items.items()
            if it.get("container") is not None and _serial(it["container"]) == pack and not it.get("layer")]


def _graphic_spans(rules: dict) -> list[tuple[int, int]]:
    return [tuple(_serial(v) for v in g.split("-")) if isinstance(g, str) and "-" in g else (_serial(g),) * 2
            for g in rules.get("graphics") or []]


def _instrument(it: dict) -> bool:
    return it.get("graphic") in tamer.INSTRUMENT_GRAPHICS or bool(tamer.INSTRUMENT_NAME.search(it.get("name") or ""))


def _kit(s: int, it: dict, looted) -> bool:
    """What stays in a loot pouch: a crook, an instrument our loots didn't take (`looted`) and the pouches."""
    return it.get("graphic") == pouch.POUCH_GRAPHIC or regear.is_crook(it) or (_instrument(it) and s not in looted)


def sweeps(state: dict, bag: int) -> bool:
    """A loot bag emptied whole (bag_loot): a pouch. Another container the user set as the loot bag keeps `to_chest`."""
    return (state["world"]["items"].get(f"0x{bag:08X}") or {}).get("graphic") == pouch.POUCH_GRAPHIC


def bag_loot(state: dict, bag: int, looted=frozenset()) -> list[tuple[int, dict]]:
    """(serial, item) directly in loot pouch `bag` that go to the chest: everything but the kit (_kit)."""
    return [(s, it) for s, it in pouch.contents(state["world"], bag) if not _kit(s, it, looted)]


def keep_an_instrument(state: dict, todo: list[tuple[int, dict]]) -> list[tuple[int, dict]]:
    """`todo` less one instrument when no other instrument stays in the pack: the run has one to play and needs no
    vault (module docstring)."""
    items = state["world"]["items"]
    pack = combat.backpack(items, state["movement"].get("self_serial"))
    going = {s for s, _ in todo}
    kept = pack is not None and any(_instrument(it) for k, it in combat.pack_items(items, pack)
                                    if _serial(k) not in going)
    spare = None if kept else next((s for s, it in todo if _instrument(it)), None)
    return [(s, it) for s, it in todo if s != spare]


def _in_bags(state: dict, bags):
    """(serial, item) inside the loot bags `bags` at any depth."""
    items = state["world"]["items"]
    return [(_serial(k), it) for k, it in items.items() if any(pouch.in_bag(items, k, b) for b in bags)]


def chest_items(state: dict, rules: dict, bags=()) -> list[tuple[int, dict]]:
    """(serial, item) in the backpack's top level or in the loot bags `bags` (any depth) that `rules` sends to the
    chest: a graphic of rules["graphics"] (a graphic, or an inclusive range "0x9BD1-0x9BEE"), or a name holding one of
    rules["names"] as words (case-blind; _name_rule). Worn items and whatever lies in another bag inside the pack are
    never moved."""
    spans = _graphic_spans(rules)
    names = [_name_rule(n) for n in rules.get("names") or []]
    out = []
    for s, it in _top_level(state) + _in_bags(state, bags):
        name = (it.get("name") or "").lower()
        graphic = _serial(it.get("graphic") or 0)
        if any(lo <= graphic <= hi for lo, hi in spans) or any(n.search(name) for n in names):
            out.append((s, it))
    return out


def unnamed_in(state: dict, rules: dict, bag: int) -> list[int]:
    """Items in loot bag `bag` (any depth) with no name in the world model that no graphic of `rules` takes: a closed
    pouch's items can't be asked about (no client hovers them), so they ride nameless until the bag is opened. Live
    2026-12-16 14:04 (hunt-20261216-134533-0090): the drop-off opened the pouch for a rune and left a carpet dye in it,
    never named, though `to_chest` takes every "dye"."""
    spans = _graphic_spans(rules)
    return [s for s, it in _in_bags(state, (bag,)) if not it.get("name")
            and not any(lo <= _serial(it.get("graphic") or 0) <= hi for lo, hi in spans)]


def unnamed(state: dict, rules: dict) -> list[int]:
    """The pack's top-level items with no name in the world model that no graphic of `rules` takes anyway: their
    names are asked for (item_query) before chest_items. Live the server names an item only when the client asks
    (the 0xFF sub 9 query on a hover or an open), and nothing asks for loot dropped into the pack: on 2026-11-22 a
    sealed paragon chest ("(sealed)", graphic 0x0E7C) and a "mount gear dye" rode through four drop-offs nameless."""
    spans = _graphic_spans(rules)
    return [s for s, it in _top_level(state) if not it.get("name")
            and not any(lo <= _serial(it.get("graphic") or 0) <= hi for lo, hi in spans)]


def ground_item(items: dict, serial: int) -> dict | None:
    """The item on the ground that holds `serial` (itself when it lies there; else the outermost container it
    sits in, e.g. the wooden shelf the user put the tomes on, 2026-10-21): the one whose tile counts for reach.
    None when unknown or carried by a mobile."""
    it, seen = items.get(f"0x{serial:08X}"), set()
    while it is not None and it.get("container") is not None:
        parent = _serial(it["container"])
        if parent in seen:
            return None
        seen.add(parent)
        it = items.get(f"0x{parent:08X}")
    return it if it is not None and it.get("x") is not None else None


def run(io, human, plan: dict, *, timeout: float = EVENT_WAIT_S, bags=(), looted=frozenset()) -> dict:
    """The drop-off `plan` (homes.json `dropoff`: steps [{serial, name, entry (cliloc), target?:
    "pack", in?: container serial}], chest {serial}, to_chest {graphics, names}) from where we stand. Each step: its
    context menu, the entry with that cliloc (refused when missing or disabled), the backpack targeted when
    the step says so, then its line. Then the chest items (chest_items). A step's item may sit in a container
    on the ground (the user's wooden shelf holds the tomes since 2026-10-21): its reach is the container's tile,
    and a container the server hasn't opened for us yet is opened first, outermost first, like a player
    (agent_link.containers_to_open). The client forgets a container's contents when it leaves view (0x1D): back
    from a trip, the tomes in the shelf are unknown until the shelf is opened again (live 2026-10-21 22:32:36, the
    hunt's drop-off after the recall home: "a treasure map tome … isn't in view within 2 tiles"). So a step whose
    item is unknown is reached through the container its `in` names: that one opened, then its item looked for.
    A step whose item (or `in` container) isn't in view within RANGE stops the drop-off before anything is sent.
    `bags`: the loot bags in the pack (module docstring): a pouch's every item but the kit goes to the chest (bag_loot;
    `looted`: the serials our loots took, telling a looted instrument from ours), another bag's `to_chest` items, each
    bag opened first. Returns {ok, steps [{serial, name, lines}], chest [{serial,
    name, amount}], left [serials not moved], error?, heard, opened [the loot bags that had to be opened]}."""
    from agent_link import Deadline, containers_to_open
    st, _ = io.poll()
    items, pos = st["world"]["items"], st["movement"].get("pos")
    shut, unseen = [], []
    for s in plan["steps"]:
        serial = _serial(s["serial"])
        it = ground_item(items, serial)
        box = _serial(s["in"]) if it is None and s.get("in") else None
        if box is not None:
            it = ground_item(items, box)
        if it is None or not pos or max(abs(it["x"] - pos[0]), abs(it["y"] - pos[1])) > RANGE:
            raise DropoffError(f"{s['name']} 0x{serial:08X} isn't in view within {RANGE} tiles: "
                               "stand on the home landing tile")
        if box is None:
            shut += [c for c in containers_to_open(st["world"], serial) if c not in shut]
        else:
            shut += [c for c in containers_to_open(st["world"], box, itself=True) if c not in shut]
            unseen.append(s)
    pack = combat.backpack(items, st["movement"].get("self_serial"))
    flow, done, error = _Flow(io), [], None
    for c in shut:                    # a player opens the shelf before using what's in it
        def opened(e, c=c):
            return e.get("ev") == "container_open" and _serial(e.get("serial")) == c
        human.wait("use")
        got = flow.send_wait(actions.dclick(c), opened, f"opening the container 0x{c:08X}", timeout)
        if not any(opened(e) for e in got):
            raise DropoffError(f"the container 0x{c:08X} holding drop-off items didn't open: {_lines(got)}")
    deadline = Deadline(timeout, getattr(io, "save_t0", None))
    while unseen:                     # its contents come right after the open (0x3C)
        st, evs = io.poll()
        deadline.see(evs)
        unseen = [s for s in unseen if f"0x{_serial(s['serial']):08X}" not in st["world"]["items"]]
        if unseen and deadline.over():
            raise DropoffError(f"{unseen[0]['name']} 0x{_serial(unseen[0]['serial']):08X} isn't in the container "
                               f"0x{_serial(unseen[0]['in']):08X}")
        if unseen:
            time.sleep(0.05)
    human.wait("hotkey")              # the script's hotkey (F5); its lines then run back to back
    for s in plan["steps"]:
        serial = _serial(s["serial"])
        got = flow.send_wait(actions.request_popup(serial),
                             lambda e: e.get("ev") == "popup" and _serial(e.get("serial")) == serial,
                             f"opening the menu of {s['name']}", timeout)
        if done:                      # the previous pick's line came before this menu
            done[-1]["lines"] += _lines(got)
        menu = next((e for e in reversed(got) if e.get("ev") == "popup" and _serial(e.get("serial")) == serial), None)
        entry = next((x for x in (menu or {}).get("entries") or [] if x.get("cliloc") == s["entry"]), None)
        if entry is None or (entry.get("flags") or 0) & 0x01:
            error = (f"{s['name']}: no menu" if menu is None else
                     f"{s['name']}: entry {s['entry']} {'disabled' if entry else 'not offered'}")
            break
        if s.get("target") == "pack":
            got = flow.send_wait(actions.popup_selection(serial, entry["index"]),
                                 lambda e: e.get("ev") == "target" and e.get("active"), f"{s['name']}: the pick", timeout)
            cur = next((e for e in reversed(got) if e.get("ev") == "target" and e.get("active")), None)
            if cur is None or pack is None:
                error = f"{s['name']}: no target cursor after the pick: {_lines(got)}"
                break
            got += flow.send_wait(actions.target_object(cur["cursor_id"], pack, 0, 0, 0, 0x0E75,
                                                        cur.get("cursor_type") or 0),
                                  lambda e: False, f"{s['name']}: targeting the backpack", 0.0)
        else:
            got = flow.send_wait(actions.popup_selection(serial, entry["index"]),
                                 lambda e: False, f"{s['name']}: the pick", 0.0)
        done.append({"serial": f"0x{serial:08X}", "name": s["name"], "lines": _lines(got)})
    if done and error is None and not done[-1]["lines"]:     # the last pick's line, unless it came already
        done[-1]["lines"] += _lines(flow.wait(lambda e: bool(_lines([e])), LINE_WAIT_S))
    moved, left, kept, opened = [], [], [], []
    if error is None and plan.get("chest") and plan.get("to_chest"):
        chest = _serial(plan["chest"]["serial"])
        st, _ = io.poll()

        def ask_names(ask, what):
            for i in range(0, len(ask), NAME_BATCH):   # what the client's hover would ask: the loot's names
                batch = set(ask[i:i + NAME_BATCH])
                flow.send_wait(actions.item_query(*ask[i:i + NAME_BATCH]),
                               lambda e, b=batch: e.get("ev") == "names" and any(
                                   _serial(x.get("serial") or 0) in b for x in e.get("entries") or []),
                               what, min(timeout, NAME_WAIT_S))
            return io.poll()[0] if ask else None
        st = ask_names(unnamed(st, plan["to_chest"]), "asking the pack's item names") or st
        swept = [b for b in bags if sweeps(st, b)]
        todo = chest_items(st, plan["to_chest"], [b for b in bags if b not in swept]) \
            + [kv for b in swept for kv in bag_loot(st, b, looted)]
        for bag in bags:
            inside = [s for s, _ in todo if pouch.in_bag(st["world"]["items"], s, bag)]
            nameless = [] if bag in swept else unnamed_in(st, plan["to_chest"], bag)
            if not inside and not nameless:
                continue
            # what the entries left in a closed loot bag: lifted only through its open gump (the user's way: "open the
            # trapped pouch to pull out any items that aren't grabbed by the tomes/shelf/stockpile"); a nameless item
            # may be bound for the chest too, so it opens the bag as well, and is named once the bag is open
            failed = False
            for c in containers_to_open(io.poll()[0]["world"], (inside or nameless)[0]):
                why = pouch.open_container(io, human, io.poll()[0]["world"], c)
                if why is not None:
                    left += [f"0x{s:08X}" for s in inside]
                    error = f"the loot bag 0x{bag:08X}'s items stay in it: {why}"
                    todo = [(s, it) for s, it in todo if s not in inside]
                    failed = True
                    break
                if c == bag:
                    opened.append(f"0x{c:08X}")
            if failed:
                continue
            if nameless:
                st = ask_names(nameless, f"asking the loot bag 0x{bag:08X}'s item names")
                have = {s for s, _ in todo}
                todo += [(s, it) for s, it in chest_items(st, plan["to_chest"], (bag,)) if s not in have]
        todo = keep_an_instrument(st, todo)
        if todo and f"0x{chest:08X}" not in (io.poll()[0]["world"].get("containers") or {}):
            human.wait("use")              # a player opens the chest before dragging into it
            flow.send_wait(actions.dclick(chest), lambda e: e.get("ev") == "container_open"
                           and _serial(e.get("serial")) == chest, "opening the chest", timeout)
        full = None                    # the server's line refusing an item: the chest is full
        for serial, it in todo:
            human.wait("use")
            flow.send_wait(actions.lift(serial, it.get("amount") or 1), lambda e: False, "lifting", 0.0)
            human.wait("drag")
            evs = flow.send_wait(actions.drop(serial, combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, chest),
                                 lambda e: False, "dropping into the chest", 0.0)
            deadline, t0 = Deadline(timeout, getattr(io, "save_t0", None)), time.monotonic()
            refused = next((x for x in _lines(evs) if REFUSED.search(x)), None)
            while not deadline.over():
                st, evs = io.poll()
                deadline.see(evs)
                refused = refused or next((x for x in _lines(evs) if REFUSED.search(x)), None)
                now = st["world"]["items"].get(f"0x{serial:08X}")
                if now is None:
                    if refused is None and time.monotonic() - t0 >= MERGED_S:
                        break
                elif refused or _serial(now.get("container") or 0) == chest:
                    break
                time.sleep(0.1)
            full = full or refused
            if refused is None and (now is None or _serial(now.get("container") or 0) == chest):   # gone: merged there
                # a nameless item (moved by graphic, never asked: unnamed) by its tiledata name: live 2026-11-23 the
                # log said "into the chest: None, None" for runes and hunting permits, and the Seer told the user none
                moved.append({"serial": f"0x{serial:08X}", "name": combat.item_name(it) or None,
                              "graphic": f"0x{_serial(it.get('graphic') or 0):04X}", "amount": it.get("amount") or 1})
            else:
                left.append(f"0x{serial:08X}")
                kept.append(f"{it.get('amount') or 1} {combat.item_name(it) or 'item'}")
        if left and error is None:
            error = f"not moved into the chest: {', '.join(kept)}" + (f" ({full})" if full else "")
    return {"ok": error is None, "steps": done, "chest": moved, "left": left, "heard": flow.heard, "opened": opened,
            **({"error": error} if error else {})}
