"""The re-gear at home (user 2026-12-13; docs/HUNT_LOOP.md "The re-gear at home"): after a death the run's kit
is back to what the user re-did by hand (capture logs/session_20261213_125400 12:55:57-12:56:44, docs/NOTES.md "The
re-gear at home"), each step only when something is missing:

(a) the outfit: the saved outfit's clothes, amulet and other worn items found in the pack go back on by
    double-click; then every empty layer of the saved outfit's armor (aspects.ARMOR_LAYERS) gets the saved piece, else
    a pack item whose tiledata layer is that layer (the shelf's replacement; one storage shelf Resupply when none is
    there);
(b) the hands: a crook held goes into the bag; the spellbook is lifted and equipped on layer 0x01;
(c) aspects: the saved armor and spellbook aspects put back on plain gear only (a death's: the book hue 0, the armor
    its material's hue); gear in another aspect's hue is the user's, adopted into the outfit (adopt);
(d) the instrument: none in the pack -> one supremely melodious instrument out of the magic item vault (vault.py),
    an exceedingly melodious one when the vault has no supremely left (vault.TIERS, user 2026-12-19),
    into the bag and double-clicked once (the default instrument: live, a sound and no text);
(e) the crook: one in the backpack root (the shelf's replacement) goes into the bag and gets its context menu's
    "Activate this item" (user 2026-12-13); a crook already in the bag is left alone. With pets and no crook anywhere
    (hand, bag, pack): one storage shelf Resupply, then a RegearError (low_supplies "crook"): live 2026-12-13 18:03 the
    crook went with the 18:00 corpse, the shelf had none, and the re-gear went in without one (user: "Stop the current
    run and send Logan home, we don't have a crook");
(f) pets: the saved roster's pets not in view -> the stablemaster (our book's 'DTF Loot Chest' rune; his context
    menu "Access Stables", "More Options", "Retrieve Lost Followers"; live 20261014_221341 22:19:10-19), then home;
    dead or retrieved pets -> the vet supplies until every pet is alive and at full hits.

The outfit is remembered per character in the store's meta (OUTFIT_KEY, charsel.meta_key): the worn layers, the armor
and its aspect hue, the spellbook and its aspect hue, the bag and the pet roster, saved by the hunt runner at a trip
start with the kit whole (HuntLoop.save_outfit). Without one, only what needs no memory is done.

IO-agnostic like aspects.py and shelf.py: `io` has send(pkt) (raises on a proxy refusal) and poll() -> (state, world
events since the last poll) (escape.LinkIO for runners, ctl._CtlIO for ctl); `human` a humanize.Human."""
from __future__ import annotations

import json
import re
import time

import actions
import aspects
import combat
import healing
import tamer
import vault as vault_mod
from uo import cliloc as cliloc_mod

OUTFIT_KEY = "regear_outfit"            # store meta, per character (charsel.meta_key)
LAYER_ONE_HANDED, LAYER_TWO_HANDED = 0x01, 0x02
HAND_LAYERS = (LAYER_ONE_HANDED, LAYER_TWO_HANDED)
LAYER_ROBE = 0x16
# never part of the outfit: hair, beard, backpack, mount, bank box
SKIP_LAYERS = frozenset({0x0B, 0x10, 0x15, 0x19, 0x1D})
SPELLBOOK_GRAPHIC = 0x0EFA
CROOK_GRAPHICS = (0x0E81, 0x0E82)       # the shepherd's crook (live 0x0E81 'exceptional avarwood shepherd's crook')
BAG_GRAPHIC = 0x0E76                    # Logan's bag 0x445BD9FB in the backpack (live)
DEATH_ROBES = (0x1F03, 0x204E)          # a death robe on the robe layer blocks the vest (ctl.DEATH_ROBES)
# armor with no aspect on wears its material's hue (RunUO CraftResource hues: iron 0, dull copper, shadow iron, copper,
# bronze, gold, agapite, verite, valorite; spined, horned, barbed leather): live every death 2026-12-12..15 left the
# platemail in agapite 2425, the essence's end 2026-10-25 in verite 2207. Every aspect hue seen is outside it (Command
# 1782, Harvest 2086; the book's Madness 1060, Artisan 2096, Void 2599, Fortune 2843).
PLAIN_ARMOR_HUES = frozenset({0, 0x973, 0x966, 0x96D, 0x972, 0x8A5, 0x979, 0x89F, 0x8AB, 0x283, 0x227, 0x1C1})
ACTIVATE_TEXT, ACTIVATE_CLILOC = "Activate this item", 1011034
DEACTIVATE_TEXT, DEACTIVATE_CLILOC = "Deactivate this item", 1011035   # an active crook's menu (user 2026-12-13)
CROOK_KEY = "regear_crook"              # store meta, per character: the crook known active (its menu showed
#                                         Deactivate, or we activated it)
STABLE_ENTRY_TEXT, STABLE_ENTRY_CLILOC = "Access Stables", 3006330   # the stablemaster's menu, index 3 live
STABLE_GUMP = 0x52497509                # "Stablemaster" (live 20261014_221341 22:19:16.4)
MORE_OPTIONS = "More Options"           # its button 5 live
RETRIEVE_LABEL = "Retrieve Lost Followers"   # the options page's button 10 live
RETRIEVED = re.compile(r"^You retrieve (\d+) of your followers\.")
STABLEMASTER = "stablemaster"           # in the click label "PizzaParty the stablemaster"
STABLE_RANGE = 6                        # the user's menu worked from 6 tiles (live 22:19:10)
EQUIP_WAIT_S = 2.0                      # a double-click/equip -> the 0x2E (same burst live)
EQUIP_TRIES = 3                         # cliloc 500119 "You must wait to perform another action." -> again
MOVE_WAIT_S = 3.0
GUMP_WAIT_S = 4.0
LINE_WAIT_S = 1.5                       # the server's line after a menu pick
PETS_WAIT_S = 5.0                       # pets in view after the retrieval / the recall home
HEAL_MAX_S = 180.0                      # the vet loop's bound (a channel is 5 s; a resurrection may fail and repeat)
REPLY_WAIT_S = 1.5
FOLLOW_WAIT_S = 1.5                     # after 'All Follow Me': the pets close up


class RegearError(Exception):
    """A step that leaves the kit short (the message says why). `item`: the low_supplies item it names (instrument,
    armor <layer>, arcane essence, veterinary supplies), `pets`: True when pets are missing or dead."""

    def __init__(self, why: str, item: str | None = None, pets: bool = False):
        super().__init__(why)
        self.item, self.pets = item, pets
        self.done = []                  # the steps done before it (regear fills it in)


def _id(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def _key(s: int) -> str:
    return f"0x{s:08X}"


# ------------------------------------------------------------------ the world, read
def _me(st) -> int:
    return _id(st["movement"]["self_serial"])


def _items(st) -> dict:
    return st["world"].get("items") or {}


def worn(st) -> dict[int, int]:
    """{layer: serial} of what we wear."""
    me = _me(st)
    return {it["layer"]: _id(k) for k, it in _items(st).items()
            if it.get("layer") is not None and it.get("container") is not None and _id(it["container"]) == me}


def backpack(st) -> int | None:
    return combat.backpack(_items(st), _me(st))


def in_pack(st, serial: int) -> bool:
    """`serial` in the backpack at any bag depth."""
    items, pack = _items(st), backpack(st)
    it, depth = items.get(_key(serial)), 0
    while it is not None and it.get("container") is not None and depth < 8:
        c = _id(it["container"])
        if c == pack:
            return True
        it, depth = items.get(_key(c)), depth + 1
    return False


def pack_root(st) -> list[tuple[int, dict]]:
    pack = backpack(st)
    return [(_id(k), it) for k, it in _items(st).items() if pack is not None and it.get("container") is not None
            and _id(it["container"]) == pack and it.get("layer") is None]


def _name(it: dict) -> str:
    return (it.get("name") or "").lower()


def is_crook(it: dict) -> bool:
    return it.get("graphic") in CROOK_GRAPHICS or "crook" in _name(it)


def has_crook(st) -> bool:
    """A crook in hand or anywhere in the backpack (any bag depth)."""
    items, on = _items(st), worn(st)
    if any(is_crook(items.get(_key(on[layer])) or {}) for layer in HAND_LAYERS if layer in on):
        return True
    pack = backpack(st)
    return pack is not None and any(is_crook(it) for _, it in combat.pack_items(items, pack))


def crooks(st) -> list[int]:
    """The crooks in hand or anywhere in the backpack, those in a bag first."""
    items, on, pack = _items(st), worn(st), backpack(st)
    held = [on[layer] for layer in HAND_LAYERS if layer in on and is_crook(items.get(_key(on[layer])) or {})]
    found = [(0 if _id(it["container"]) != pack else 1, _id(k)) for k, it in combat.pack_items(items, pack)
             if is_crook(it)] if pack is not None else []
    return held + [s for _, s in sorted(found)]


def crook_known(st, plan: dict) -> bool:
    """The crook known active (plan `crook`, CROOK_KEY) is in hand or in the pack."""
    saved = plan.get("crook")
    return saved is not None and _id(saved) in crooks(st)


def is_spellbook(it: dict) -> bool:
    return it.get("graphic") == SPELLBOOK_GRAPHIC


def tile_layer(graphic) -> int | None:
    """The tiledata layer of a graphic (combat.tile_layer; a module name the tests replace)."""
    return combat.tile_layer(graphic)


def bag_of(st, outfit: dict | None) -> int | None:
    """The bag the kit goes into: the outfit's bag when it is in the pack, else a bag (0x0E76) directly in the
    backpack, one holding the vet supplies or a crook first; None: the backpack root."""
    saved = (outfit or {}).get("bag")
    if saved is not None and in_pack(st, _id(saved)):
        return _id(saved)
    items = _items(st)
    bags = [s for s, it in pack_root(st) if it.get("graphic") == BAG_GRAPHIC]

    def holds(b):
        return any(it.get("container") is not None and _id(it["container"]) == b
                   and (it.get("graphic") == tamer.VET_SUPPLIES_GRAPHIC or is_crook(it)) for it in items.values())
    return next((b for b in bags if holds(b)), bags[0] if bags else None)


def pets_in_view(st, pets) -> list[dict]:
    """[{serial, name, dead, hits, hits_max}] of the roster's pets in view."""
    mobs = st["world"].get("mobiles") or {}
    out = []
    for p in pets:
        s = _id(p["serial"])
        m = mobs.get(_key(s))
        if m is not None and m.get("x") is not None:
            out.append({"serial": s, "name": m.get("name") or p.get("name") or _key(s), "dead": bool(m.get("dead")),
                        "hits": m.get("hits"), "hits_max": m.get("hits_max")})
    return out


def missing_pets(st, pets) -> list[dict]:
    seen = {p["serial"] for p in pets_in_view(st, pets)}
    return [p for p in pets if _id(p["serial"]) not in seen]


def _full(p) -> bool:
    return not p["dead"] and (p["hits"] is None or p["hits_max"] is None or p["hits"] >= p["hits_max"])


# ------------------------------------------------------------------ the outfit, remembered
def outfit_of(st, *, armor_hue: int | None, book_hue: int | None, pets: dict, book_aspect: str | None = None) -> dict:
    """The kit as worn now: {worn: {layer: {serial, name, graphic}} (clothes, amulet, lantern...: every worn layer but
    the hands, the armor and SKIP_LAYERS), armor: {layer: {serial, name}}, armor_hue, spellbook: {serial, hue, aspect},
    bag, pets: [{serial, name}]}. `armor_hue`: the armor aspect's hue (the menu's), `pets`: {serial: name}.
    The spellbook's hue is the book's own (the aspect it wears; None when plain: the caller carries the last one
    over), its aspect named by the menu's spellbook section (`book_aspect`) only when that shows the same hue
    (`book_hue`): the menu shows whichever aspect it was last stepped to, not the book's. Live 2026-12-14 17:40:11
    (hunt-20261214-174001-302b) the outfit took the menu's Artisan hue 2096 for a book worn in hue 2843 (the user's
    aspect since 10:40), and the re-gear at 17:53:59 put Artisan on it ("the spellbook aspect off (hue 2843, not
    2096)")."""
    items, out = _items(st), {"worn": {}, "armor": {}, "armor_hue": armor_hue, "spellbook": None, "bag": None,
                              "pets": [{"serial": _key(s), "name": n} for s, n in pets.items()]}
    for layer, s in sorted(worn(st).items()):
        it = items.get(_key(s)) or {}
        if layer in SKIP_LAYERS:
            continue
        if layer in aspects.ARMOR_LAYERS:
            out["armor"][f"0x{layer:02X}"] = {"serial": _key(s), "name": it.get("name")}
        elif layer in HAND_LAYERS:
            if is_spellbook(it):
                own = it.get("hue") or None
                out["spellbook"] = {"serial": _key(s), "hue": own,
                                    "aspect": book_aspect if own is not None and own == book_hue else None}
        else:
            out["worn"][f"0x{layer:02X}"] = {"serial": _key(s), "name": it.get("name"), "graphic": it.get("graphic")}
    bag = bag_of(st, None)
    out["bag"] = _key(bag) if bag is not None else None
    return out


def load_outfit(mem, char_serial: int | None) -> dict | None:
    import charsel
    import task_wrap
    raw = task_wrap.meta_get(mem, charsel.meta_key(OUTFIT_KEY, char_serial))
    return json.loads(raw) if raw else None


def save_outfit(mem, char_serial: int | None, outfit: dict) -> bool:
    """Saved; False when it is the one saved already."""
    import charsel
    import task_wrap
    if load_outfit(mem, char_serial) == outfit:
        return False
    task_wrap.meta_set(mem, charsel.meta_key(OUTFIT_KEY, char_serial), json.dumps(outfit))
    return True


def suit_hue(st, outfit: dict | None) -> int | None:
    """The aspect hue the worn armor shows: a hue outside PLAIN_ARMOR_HUES on more than half the worn pieces of the
    saved suit (every worn armor piece with no outfit); None when the suit is plain or nothing is worn. A piece that never
    takes the aspect (the command aspect helm stays agapite 2425, Logan's old ramshead mask 1700) is outvoted."""
    on, items = worn(st), _items(st)
    hues = [(items.get(_key(on[x])) or {}).get("hue") for x in (armor_layers(outfit) or aspects.ARMOR_LAYERS) if x in on]
    tally = {}
    for h in hues:
        if h is not None and h not in PLAIN_ARMOR_HUES:
            tally[h] = tally.get(h, 0) + 1
    best = max(tally, key=tally.get, default=None)
    return best if best is not None and tally[best] * 2 > len(hues) else None


def _held(st) -> dict:
    on = worn(st)
    return _items(st).get(_key(on[LAYER_ONE_HANDED])) or {} if LAYER_ONE_HANDED in on else {}


def adopt(st, outfit: dict | None, menu: dict | None = None) -> list[str]:
    """The user's aspects kept (a user instruction, no playbook principle; user 2026-12-15: "my original instruction
    was to reapply whatever the last aspect was after death"): a hued spellbook in hand (hue not 0/None) whose hue isn't
    the saved one, or a worn suit in an aspect hue (suit_hue) that isn't the saved armor_hue, is the user's choice,
    written into `outfit` (mutated) as the aspect to put back after a death. The book's aspect is named by the menu's
    spellbook section only when that shows the book's hue (as outfit_of). -> one line per aspect adopted."""
    if not outfit or backpack(st) is None:
        return []
    out = []
    book, held = outfit.get("spellbook"), _held(st)
    own = held.get("hue") or None
    if book and own is not None and is_spellbook(held) and own != book.get("hue"):
        sec = ((menu or {}).get("sections") or {}).get("spellbook") or {}
        out.append(f"the spellbook in hue {own}, not the saved {book.get('hue')}: the user's aspect, kept")
        outfit["spellbook"] = {"serial": _key(worn(st)[LAYER_ONE_HANDED]), "hue": own,
                               "aspect": sec.get("aspect") if sec.get("hue") == own else None}
    hue = suit_hue(st, outfit)
    if outfit.get("armor_hue") is not None and hue is not None and hue != outfit["armor_hue"]:
        out.append(f"the armor in hue {hue}, not the saved {outfit['armor_hue']}: the user's aspect, kept")
        outfit["armor_hue"] = hue
    return out


def summary(outfit: dict) -> str:
    book = outfit.get("spellbook") or {}
    return (f"{len(outfit['worn'])} worn ({', '.join(w['name'] or w['serial'] for w in outfit['worn'].values())}), "
            f"{len(outfit['armor'])} armor pieces (aspect hue {outfit.get('armor_hue')}), spellbook "
            f"{book.get('serial')} (hue {book.get('hue')}), bag {outfit.get('bag')}, pets "
            + (", ".join(f"{p['name']} {p['serial']}" for p in outfit["pets"]) or "none"))


# ------------------------------------------------------------------ what is missing
def armor_layers(outfit: dict | None) -> list[int]:
    """The armor layers the saved outfit wears (aspects.ARMOR_LAYERS order); none without an outfit: a suit worn
    short of a piece on purpose is never 'missing' one."""
    saved = (outfit or {}).get("armor") or {}
    return [layer for layer in aspects.ARMOR_LAYERS if f"0x{layer:02X}" in saved]


def needs(st, plan: dict) -> list[str]:
    """Why a re-gear is due (empty: nothing is missing, nothing is opened or sent). `plan`: {outfit, bards, pets}.
    Nothing while the world model doesn't know our backpack (no login burst seen yet: everything would look missing)."""
    outfit, items, on = plan.get("outfit") or {}, _items(st), worn(st)
    out = []
    if backpack(st) is None:
        return out
    for layer, w in (outfit.get("worn") or {}).items():
        held = on.get(int(layer, 16))
        # another item worn there is the user's swap (live 2026-12-13 20:10:53: the Mausoleum amulet on 0x3A for the
        # saved Shadowspire one), left as step_outfit leaves it: no need, no empty re-gear
        if held != _id(w["serial"]) and (held is None or _robe(st, held)) and in_pack(st, _id(w["serial"])):
            out.append(f"{w['name'] or w['serial']} not worn")
    suit = armor_layers(outfit)
    out += [f"no armor on the {aspects.ARMOR_LAYERS[layer]}" for layer in suit if layer not in on]
    if any(is_crook(items.get(_key(on[layer])) or {}) for layer in HAND_LAYERS if layer in on):
        out.append("a crook in hand")
    book = outfit.get("spellbook")
    held = items.get(_key(on[LAYER_ONE_HANDED])) or {} if LAYER_ONE_HANDED in on else {}
    if book and (not held or not is_spellbook(held)):
        out.append("no spellbook in hand")
    # an aspect is off only on plain gear (what a death leaves: the book hue 0, the armor its material's hue); gear in
    # another aspect's hue is the user's choice (adopt), never put back to the saved one
    if outfit.get("armor_hue") is not None and suit and all(layer in on for layer in suit) \
            and not any((items.get(_key(on[layer])) or {}).get("hue") == outfit["armor_hue"] for layer in suit) \
            and suit_hue(st, outfit) is None:
        out.append(f"the armor aspect off (no piece in hue {outfit['armor_hue']})")
    if book and book.get("hue") is not None and held and is_spellbook(held) and not held.get("hue"):
        out.append(f"the spellbook aspect off (hue {held.get('hue')}, not {book['hue']})")
    if plan.get("bards") and tamer.pack_instrument(st["world"], _me(st)) is None:
        out.append("no instrument in the pack")
    if any(is_crook(it) for _, it in pack_root(st)):
        out.append("a crook in the backpack")
    elif plan.get("pets") and not has_crook(st):
        out.append("no crook")
    elif plan.get("pets") and not crook_known(st, plan):
        out.append("no crook known active")
    pets = plan.get("pets") or []
    gone = missing_pets(st, pets)
    if gone:
        out.append("pets not here: " + ", ".join(p.get("name") or p["serial"] for p in gone))
    dead = [p["name"] for p in pets_in_view(st, pets) if p["dead"]]
    if dead:
        out.append("dead pets: " + ", ".join(dead))
    return out


# ------------------------------------------------------------------ the flow
class _Flow:
    def __init__(self, io, human, log):
        self.io, self.human, self.log = io, human, log
        self.done = []
        self.crook = None                # the crook known active after step_crook

    def did(self, line: str):
        self.done.append(line)
        self.log(f"re-gear: {line}")

    def state(self):
        return self.io.poll()[0]

    def send_until(self, pkt, until, timeout: float) -> tuple[dict, list]:
        """Send, then (state, events) until until(state, events) or the timeout."""
        self.io.poll()
        self.io.send(pkt)
        end, got = time.monotonic() + timeout, []
        while True:
            st, new = self.io.poll()
            got += new
            if until(st, got) or time.monotonic() > end:
                return st, got
            time.sleep(0.05)

    def wait(self, until, timeout: float) -> tuple[dict, list]:
        end, got = time.monotonic() + timeout, []
        while True:
            st, new = self.io.poll()
            got += new
            if until(st, got) or time.monotonic() > end:
                return st, got
            time.sleep(0.05)

    def wear(self, serial: int, what: str) -> bool:
        """Double-click a wearable in the pack until it is worn (cliloc 500119 -> again, EQUIP_TRIES)."""
        def on(st, evs):
            it = _items(st).get(_key(serial)) or {}
            return (it.get("layer") is not None and it.get("container") is not None
                    and _id(it["container"]) == _me(st)) or _waited(evs)
        for _ in range(EQUIP_TRIES):
            self.human.wait("use")
            st, evs = self.send_until(actions.dclick(serial), on, EQUIP_WAIT_S)
            it = _items(st).get(_key(serial)) or {}
            if it.get("layer") is not None and _id(it.get("container") or 0) == _me(st):
                self.did(f"wearing {what} 0x{serial:08X} (layer 0x{it['layer']:02X})")
                return True
            if _waited(evs):
                time.sleep(tamer.USE_RETRY_S)
                continue
            break
        self.log(f"re-gear: {what} 0x{serial:08X} didn't go on")
        return False

    def move(self, serial: int, into: int, what: str, gone_ok: bool = False) -> bool:
        """The stock drag: lift, a drag pause, drop into `into`; True once the item sits there, or (`gone_ok`) once
        the server deleted it (a death robe taken off: live 2026-12-13 18:03:44)."""
        st = self.state()
        it = _items(st).get(_key(serial)) or {}
        self.human.wait("use")
        self.io.send(actions.lift(serial, it.get("amount") or 1))
        self.human.wait("drag")
        st, _ = self.send_until(actions.drop(serial, combat.DROP_AUTO, combat.DROP_AUTO, 0, 0, into),
                                lambda s, e: _id((_items(s).get(_key(serial)) or {}).get("container") or 0) == into
                                and (_items(s).get(_key(serial)) or {}).get("layer") is None, MOVE_WAIT_S)
        ok = _id((_items(st).get(_key(serial)) or {}).get("container") or 0) == into
        if ok:
            self.did(f"{what} 0x{serial:08X} into 0x{into:08X}")
        elif gone_ok and _key(serial) not in _items(st):
            self.did(f"{what} 0x{serial:08X}: the server deleted it")
            return True
        else:
            self.log(f"re-gear: {what} 0x{serial:08X} didn't go into 0x{into:08X}")
        return ok

    def equip(self, serial: int, layer: int, what: str) -> bool:
        """Lift + 0x13 equip on `layer` (the spellbook: a double-click opens it, live 13:03:34.9)."""
        self.human.wait("use")
        self.io.send(actions.lift(serial, 1))
        self.human.wait("drag")
        st, _ = self.send_until(actions.equip_request(serial, layer, _me(self.state())),
                                lambda s, e: (_items(s).get(_key(serial)) or {}).get("layer") == layer, EQUIP_WAIT_S)
        ok = (_items(st).get(_key(serial)) or {}).get("layer") == layer
        if ok:
            self.did(f"{what} 0x{serial:08X} in hand (layer 0x{layer:02X})")
        else:
            self.log(f"re-gear: {what} 0x{serial:08X} didn't go in hand")
        return ok

    def menu(self, serial: int) -> list:
        """A right-click as the stock client sends it (0x09 then 0xBF 0x13, ctl.context_menu_packets) -> its entries
        ([] when no menu came)."""
        def popped(st, evs):
            return any(e.get("ev") == "popup" and _id(e.get("serial") or 0) == serial for e in evs)
        self.human.wait("use")
        self.io.poll()
        self.io.send(actions.single_click(serial))
        _, evs = self.send_until(actions.request_popup(serial), popped, REPLY_WAIT_S * 2)
        menu = next((e for e in reversed(evs) if e.get("ev") == "popup" and _id(e.get("serial") or 0) == serial), None)
        return (menu or {}).get("entries") or []

    def menu_pick(self, serial: int, label: str, cliloc: int, what: str, entries: list | None = None) -> list | None:
        """The entry whose text is `label` (its cliloc rendered; else the number `cliloc`) of `serial`'s menu (`entries`
        already read, else a right-click, menu), then the events until a line or a gump (LINE_WAIT_S). None: no such
        entry."""
        if entries is None:
            entries = self.menu(serial)
        entry = _entry(entries, label, cliloc)
        if entry is None:
            self.log(f"re-gear: {what}: no {label!r} in its menu: {[entry_text(x) for x in entries] or 'no menu'}")
            return None
        if tamer.irreversible(entry_text(entry)):
            raise RegearError(f"{what}: the menu entry {entry_text(entry)!r} could give a pet away")
        self.human.wait("menu")
        _, evs = self.send_until(actions.popup_selection(serial, entry["index"]),
                                 lambda s, e: bool(_lines(e)) or any(map(_is_stable, e)), LINE_WAIT_S)
        return evs


def _entry(entries: list, label: str, cliloc: int) -> dict | None:
    return next((x for x in entries if not (x.get("flags") or 0) & 0x01
                 and (x.get("cliloc") == cliloc or entry_text(x).lower() == label.lower())), None)


def entry_text(e: dict) -> str:
    if e.get("text"):
        return e["text"]
    if e.get("cliloc") is None:
        return ""
    import room
    return room._cliloc(e["cliloc"]) or str(e["cliloc"])


def _waited(evs) -> bool:
    return any(e.get("ev") == "cliloc" and e.get("cliloc") == tamer.CLILOC_ACTION_WAIT for e in evs)


def _lines(evs) -> list[str]:
    """The lines heard: speech text, and clilocs rendered (uo/cliloc.py, with their arguments)."""
    out = []
    for e in evs:
        if e.get("ev") == "speech_heard" and e.get("text"):
            out.append(e["text"].strip())
        elif e.get("ev") == "cliloc" and e.get("cliloc") is not None:
            out.append(_cliloc_line(e["cliloc"], e.get("args") or ""))
    return out


_CLILOC = None


def _cliloc_line(number: int, args: str = "") -> str:
    global _CLILOC
    if _CLILOC is None:
        try:
            _CLILOC = cliloc_mod.load()
        except OSError:
            _CLILOC = {}
    return cliloc_mod.translate(_CLILOC, int(number), args) or f"cliloc {number}"


def _is_stable(e) -> bool:
    return e.get("ev") == "gump_open" and e.get("gump_id") is not None and _id(e["gump_id"]) == STABLE_GUMP


def _robe(st, serial: int | None) -> bool:
    it = _items(st).get(_key(serial)) if serial is not None else None
    return bool(it) and (it.get("graphic") in DEATH_ROBES or "death" in _name(it))


# ------------------------------------------------------------------ the steps
def step_outfit(f: _Flow, plan: dict):
    """(a) The saved outfit's worn items found in the pack back on; every empty layer of its armor filled from the pack
    (the saved piece, else one whose tiledata layer is that layer), one shelf Resupply first when the pack has none."""
    outfit = plan.get("outfit") or {}
    for layer_s, w in (outfit.get("worn") or {}).items():
        layer, s = int(layer_s, 16), _id(w["serial"])
        st = f.state()
        on = worn(st)
        if on.get(layer) == s:
            continue
        if not in_pack(st, s):
            f.log(f"re-gear: {w['name'] or w['serial']} {w['serial']} is neither worn nor in the pack")
            continue
        if on.get(layer) is not None:
            if not _robe(st, on[layer]):
                f.log(f"re-gear: not wearing {w['name']} {w['serial']}: layer 0x{layer:02X} holds 0x{on[layer]:08X}")
                continue
            f.move(on[layer], backpack(st), "the death robe off", gone_ok=True)
        f.wear(s, w["name"] or "the outfit's item")
    suit = armor_layers(outfit)
    st = f.state()
    on = worn(st)
    empty = [layer for layer in suit if layer not in on]
    if not empty:
        return
    if empty and any(_armor_piece(st, outfit, layer) is None for layer in empty) and plan.get("shelf"):
        import shelf
        f.log("re-gear: no armor in the pack for the " + ", ".join(aspects.ARMOR_LAYERS[x] for x in empty
                                                                  if _armor_piece(st, outfit, x) is None)
              + ": the storage shelf's Resupply")
        try:
            res = shelf.resupply(f.io, f.human, plan["shelf"])
            f.did("the storage shelf's Resupply: " + ("; ".join(res["lines"]) or "no line"))
        except shelf.ShelfError as e:
            f.log(f"re-gear: the storage shelf's Resupply: {e}")
    for layer in suit:
        st = f.state()
        if layer in worn(st):
            continue
        piece = _armor_piece(st, outfit, layer)
        if piece is not None:
            f.wear(piece, f"the {aspects.ARMOR_LAYERS[layer]} armor")
    st = f.state()
    left = [aspects.ARMOR_LAYERS[layer] for layer in suit if layer not in worn(st)]
    if left:
        raise RegearError(f"no armor for the {', '.join(left)} (none in the pack; the shelf's loadout is the user's)",
                          item=f"armor {', '.join(left)}")


def _armor_piece(st, outfit: dict, layer: int) -> int | None:
    saved = (outfit.get("armor") or {}).get(f"0x{layer:02X}")
    if saved is not None and in_pack(st, _id(saved["serial"])):
        return _id(saved["serial"])
    items, pack = _items(st), backpack(st)
    if pack is None:
        return None
    found = [(depth, _id(k)) for k, it in combat.pack_items(items, pack) if it.get("layer") is None
             and tile_layer(it.get("graphic")) == layer for depth in [0 if _id(it["container"]) == pack else 1]]
    return min(found)[1] if found else None


def step_hands(f: _Flow, plan: dict, bag: int | None):
    """(b) A crook held into the bag; the spellbook (the outfit's, else one in the pack) in hand on layer 0x01."""
    st = f.state()
    on, items = worn(st), _items(st)
    for layer in HAND_LAYERS:
        s = on.get(layer)
        if s is not None and is_crook(items.get(_key(s)) or {}):
            f.move(s, bag or backpack(st), "the crook out of the hand")
    outfit = plan.get("outfit") or {}
    st = f.state()
    on, items = worn(st), _items(st)
    held = items.get(_key(on[LAYER_ONE_HANDED])) if LAYER_ONE_HANDED in on else None
    if held is not None and is_spellbook(held):
        return
    saved = (outfit.get("spellbook") or {}).get("serial")
    book = _id(saved) if saved is not None and in_pack(st, _id(saved)) else None
    if book is None and saved is not None:
        book = next((s for s, it in sorted(_pack_items(st)) if is_spellbook(it)), None)
    if book is None:
        if saved is not None:
            raise RegearError(f"the spellbook {saved} is neither in hand nor in the pack", item="spellbook")
        return
    if any(layer in on for layer in HAND_LAYERS):
        f.log(f"re-gear: the spellbook 0x{book:08X} stays in the pack: the hands hold "
              + ", ".join(f"0x{on[x]:08X}" for x in HAND_LAYERS if x in on))
        return
    if not f.equip(book, LAYER_ONE_HANDED, "the spellbook"):
        raise RegearError(f"the spellbook 0x{book:08X} didn't go in hand", item="spellbook")


def _pack_items(st) -> list[tuple[int, dict]]:
    pack = backpack(st)
    return [] if pack is None else [(_id(k), it) for k, it in combat.pack_items(_items(st), pack)
                                    if it.get("layer") is None]


def step_aspects(f: _Flow, plan: dict, regeared: bool):
    """(c) The armor aspect and the spellbook's: gear in another aspect's hue than the saved one is the user's choice,
    adopted into the outfit (adopt) and left on; plain gear (a death's: the book hue 0, the armor its material's hue)
    gets the saved aspect back, stepped to its hue (aspects.activate). The menu is read only for plain gear, or when
    (a)/(b) put armor or the book on with no outfit known (then the menu's aspect)."""
    outfit = plan.get("outfit") or {}
    st = f.state()
    for line in adopt(st, outfit):
        f.log(f"re-gear: {line}")
    on, items = worn(st), _items(st)
    hue = outfit.get("armor_hue")
    armor = [items.get(_key(on[x])) or {} for x in aspects.ARMOR_LAYERS if x in on]
    plain_suit = bool(armor) and suit_hue(st, outfit) is None
    held = _held(st)
    book_hue = (outfit.get("spellbook") or {}).get("hue")
    off = (hue is not None and plain_suit and not any(it.get("hue") == hue for it in armor)) \
        or (book_hue is not None and is_spellbook(held) and not held.get("hue"))
    if not off and not (regeared and (hue is None or book_hue is None)):
        return
    f.human.wait("read")
    try:
        menu = aspects.read(f.io, f.human)
    except aspects.AspectError as e:
        raise RegearError(f"the Aspect Mastery menu: {e}", item="armor aspect")
    st = f.state()
    chk = aspects.armor_check(menu, st["world"], _me(st))
    if not menu.get("charges"):
        raise RegearError(f"no Arcane Essence ({menu.get('charges')} charges): the aspects stay off",
                          item="arcane essence")
    if hue is not None:
        # the suit's last aspect (the saved hue), the menu stepped to it: only on a plain suit
        if plain_suit and not any(it.get("hue") == hue for it in armor):
            _activate(f, "armor", None, hue=hue)
    elif not chk["ok"] and armor:
        _activate(f, "armor", chk["aspect"])
    sec = (menu.get("sections") or {}).get("spellbook") or {}
    held = _held(f.state())
    if not is_spellbook(held):
        return
    book = outfit.get("spellbook")
    if book is not None:
        # the book's last aspect (its own hue when saved), the menu stepped to it: only on a plain book
        if book.get("hue") is None:
            f.log("re-gear: no spellbook aspect known (the book was plain when the outfit was saved): it stays as is")
        elif not held.get("hue"):
            _activate(f, "spellbook", book.get("aspect"), hue=book["hue"])
    elif sec.get("hue") is not None and held.get("hue") != sec["hue"]:
        # no outfit saved yet: the menu's spellbook aspect
        if sec.get("activate") is None:
            f.log(f"re-gear: the spellbook section shows {sec.get('aspect')} with no Activate: the book stays plain")
        else:
            _activate(f, "spellbook", sec.get("aspect"))


def _activate(f: _Flow, section: str, aspect: str | None, hue: int | None = None):
    """The `section`'s aspect: by name (`aspect`), else stepped to the one shown in `hue`, else the menu's."""
    f.human.wait("read")
    try:
        res = aspects.activate(f.io, section, f.human, want=aspect, want_hue=None if aspect else hue)
    except aspects.AspectError as e:
        raise RegearError(f"the {section} aspect: {e}", item=f"{section} aspect")
    if not res["ok"]:
        if res.get("charges") is not None and res["charges"] < 5:
            raise RegearError(f"the {section} aspect: {res.get('error')}", item="arcane essence")
        raise RegearError(f"the {section} aspect ({aspect}): {res.get('error')}", item=f"{section} aspect")
    line = next((t for t in res["texts"] if aspects.activated_text(t) or aspects.already_text(t)), "")
    f.did(f"the {section} aspect {res['aspect']}: {line} ({res['charges_before']} -> {res['charges']} essence)")


def step_instrument(f: _Flow, plan: dict, bag: int | None):
    """(d) No instrument in the pack: one from the vault, into the bag, double-clicked once (the default)."""
    if not plan.get("bards"):
        return
    st = f.state()
    if tamer.pack_instrument(st["world"], _me(st)) is not None:
        return
    try:
        serial = vault_mod.withdraw_instrument(f.io, f.human, plan.get("vault"), log=lambda m: f.log(f"re-gear: {m}"))
    except vault_mod.VaultError as e:
        raise RegearError(f"no instrument: {e}", item="instrument")
    it = _items(f.state()).get(_key(serial)) or {}
    f.did(f"from the vault: {it.get('name') or 'graphic 0x%04X' % (it.get('graphic') or 0)} 0x{serial:08X}")
    if bag is not None:
        f.move(serial, bag, "the instrument")
    f.human.wait("use")
    f.io.send(actions.dclick(serial))
    f.did(f"played the instrument 0x{serial:08X} once: the default")


def step_crook(f: _Flow, plan: dict, bag: int | None):
    """(e) A crook in the backpack root (the shelf's replacement) goes into the bag. With pets and no crook anywhere:
    one shelf Resupply, then RegearError (item "crook") when it brought none. With pets and the crook known active
    (plan `crook`) not in hand or pack: each crook's menu read, bag first; the one showing "Deactivate this item" is
    the active one (the looted one is kept: user 2026-12-13); none: "Activate this item" on the first (in the bag).
    The active one -> f.crook (saved by the caller, CROOK_KEY); every other crook is a spare, logged and left. Live
    2026-12-13 20:20: the drop-off's Resupply put the new crook straight into the new bag, never activated, while the
    re-gear activated only a crook loose in the root."""
    st = f.state()
    if plan.get("pets") and not has_crook(st):
        if plan.get("shelf"):
            import shelf
            f.log("re-gear: no crook in hand or pack: the storage shelf's Resupply")
            try:
                res = shelf.resupply(f.io, f.human, plan["shelf"])
                f.did("the storage shelf's Resupply: " + ("; ".join(res["lines"]) or "no line"))
            except shelf.ShelfError as e:
                f.log(f"re-gear: the storage shelf's Resupply: {e}")
            st = f.state()
        if not has_crook(st):
            raise RegearError("no crook (none in hand or pack; the shelf's Resupply brought none: the shelf's "
                              "loadout is the user's)", item="crook")
    for s, it in pack_root(st):
        if is_crook(it) and bag is not None:
            f.move(s, bag, "the crook")
    if not plan.get("pets"):
        return
    st = f.state()
    if crook_known(st, plan):
        f.crook = _id(plan["crook"])
        return
    have = crooks(st)
    menus = {}
    for s in have:
        menus[s] = f.menu(s)
        if _entry(menus[s], DEACTIVATE_TEXT, DEACTIVATE_CLILOC) is not None:
            f.crook = s
            f.did(f"the crook 0x{s:08X} is active (its menu: {DEACTIVATE_TEXT})")
            break
    else:
        s = have[0]
        evs = f.menu_pick(s, ACTIVATE_TEXT, ACTIVATE_CLILOC, f"the crook 0x{s:08X}", entries=menus[s])
        if evs is not None:
            f.crook = s
            f.did(f"the crook 0x{s:08X}: {ACTIVATE_TEXT}: " + (" / ".join(_lines(evs)) or "no line"))
    for s in have:
        if s != f.crook:
            f.log(f"re-gear: a spare crook 0x{s:08X} (not the active one): left in the pack")


def step_pets(f: _Flow, plan: dict, recall=None, walk=None):
    """(f) The roster's pets not in view: the stable trip (retrieve_pets); then dead or retrieved pets healed with the
    vet supplies to full (heal_pets)."""
    pets = plan.get("pets") or []
    if not pets:
        return
    st = f.state()
    gone = missing_pets(st, pets)
    if gone:
        retrieve_pets(f, plan, gone, recall, walk)
    st = f.state()
    here = pets_in_view(st, pets)
    if gone or any(p["dead"] for p in here):
        heal_pets(f, pets)


def retrieve_pets(f: _Flow, plan: dict, gone: list, recall, walk=None):
    """The stablemaster's "Retrieve Lost Followers" (live 20261014_221341 22:19:10-19, the user): our book's stable
    rune, the stablemaster in view (his click label names him) within STABLE_RANGE (walk(tile, range) else), his
    menu's "Access Stables", the Stablemaster gump's "More Options", then "Retrieve Lost Followers" ("You retrieve 2
    of your followers."), close, "All Follow Me", the recall home (the book's default rune). RegearError(pets) when a
    leg fails or a pet is still missing at home; a failure at the stable recalls home first."""
    stable = plan.get("stable") or {}
    names = ", ".join(p.get("name") or p["serial"] for p in gone)
    if recall is None or not stable.get("rune"):
        raise RegearError(f"pets not here ({names}) and no stable trip known (homes.json `stable`)", pets=True)
    f.log(f"re-gear: pets not here ({names}): to the stablemaster by {stable['rune']!r}")
    res = recall(stable["rune"])
    if not res.get("ok"):
        raise RegearError(f"the recall to {stable['rune']!r} for the stable failed: {res.get('failure')} "
                          f"{res.get('error') or ''}".strip(), pets=True)
    try:
        line = _stable(f, plan, stable, walk)
    except RegearError as e:
        home = recall(None)
        raise RegearError(f"{e}" + ("" if home.get("ok") else f"; the recall home failed too ({home.get('failure')})"),
                          pets=True)
    f.did(f"the stablemaster: {line}")
    st, _ = f.wait(lambda s, e: not missing_pets(s, gone), PETS_WAIT_S)
    f.human.wait("speak")
    f.io.send(tamer.command("all follow me"))
    f.wait(lambda s, e: False, FOLLOW_WAIT_S)
    res = recall(None)
    if not res.get("ok"):
        raise RegearError(f"the recall home from the stable failed: {res.get('failure')} {res.get('error') or ''}"
                          .strip(), pets=True)
    st, _ = f.wait(lambda s, e: not missing_pets(s, gone), PETS_WAIT_S)
    still = missing_pets(st, gone)
    if still:
        raise RegearError("pets still not here after the stable: "
                          + ", ".join(p.get("name") or p["serial"] for p in still), pets=True)
    f.did("home with " + ", ".join(p["name"] for p in pets_in_view(st, gone)))


def _stable(f: _Flow, plan: dict, stable: dict, walk) -> str:
    st = f.state()
    master = stablemaster(st, stable)
    if master is None:
        raise RegearError("no stablemaster in view", pets=True)
    serial, m = master
    pos = st["movement"].get("pos")
    d = max(abs(m["x"] - pos[0]), abs(m["y"] - pos[1])) if pos else 99
    if d > STABLE_RANGE:
        if walk is None:
            raise RegearError(f"the stablemaster 0x{serial:08X} is {d} tiles off", pets=True)
        walk((m["x"], m["y"]), STABLE_RANGE)
    evs = f.menu_pick(serial, STABLE_ENTRY_TEXT, STABLE_ENTRY_CLILOC, "the stablemaster")
    if evs is None:
        raise RegearError(f"the stablemaster's menu has no {STABLE_ENTRY_TEXT!r}", pets=True)
    import room
    if not any(map(_is_stable, evs)):
        evs += f.wait(lambda s, e: any(map(_is_stable, e)), GUMP_WAIT_S)[1]
    g = next((e for e in reversed(evs) if _is_stable(e)), None)
    if g is None:
        raise RegearError(f"no Stablemaster gump after {STABLE_ENTRY_TEXT!r}: {_lines(evs)}", pets=True)
    heard = []
    try:
        for label in (MORE_OPTIONS, RETRIEVE_LABEL):
            button = room.labelled_button(g, label)
            if button is None:
                raise RegearError(f"the Stablemaster gump has no {label!r}", pets=True)
            f.human.wait("menu")
            last = label == RETRIEVE_LABEL
            _, evs = f.send_until(actions.gump_reply(_id(g["serial"]), STABLE_GUMP, button, g.get("layout") or "",
                                                     g.get("lines") or []),
                                  (lambda s, e: any(RETRIEVED.match(t) for t in _lines(e)) and any(map(_is_stable, e)))
                                  if last else (lambda s, e: any(map(_is_stable, e))), GUMP_WAIT_S)
            g = next((e for e in reversed(evs) if _is_stable(e)), None)
            heard = _lines(evs)
            if g is None and not last:
                raise RegearError(f"no Stablemaster gump after {label!r}", pets=True)
    finally:
        if g is not None:
            f.human.wait("read")
            f.io.send(actions.gump_reply(_id(g["serial"]), STABLE_GUMP, 0, g.get("layout") or "", g.get("lines") or []))
    got = next((t for t in heard if RETRIEVED.match(t)), None)
    if got is None or int(RETRIEVED.match(got).group(1)) == 0:
        raise RegearError(f"{RETRIEVE_LABEL}: {heard or 'no answer'}", pets=True)
    return got


def stablemaster(st, stable: dict) -> tuple[int, dict] | None:
    """(serial, mobile) of the stablemaster in view: homes.json's, else one whose click label or name says so."""
    mobs, labels = st["world"].get("mobiles") or {}, st["world"].get("labels") or {}
    if stable.get("serial"):
        m = mobs.get(_key(_id(stable["serial"])))
        if m is not None and m.get("x") is not None:
            return _id(stable["serial"]), m
    found = [(_id(k), m) for k, m in mobs.items() if m.get("x") is not None
             and STABLEMASTER in f"{labels.get(k) or ''} {m.get('name') or ''} {m.get('title') or ''}".lower()]
    return found[0] if found else None


def heal_pets(f: _Flow, pets: list, timeout: float = HEAL_MAX_S):
    """The vet supplies (the smallest stack, no target: live 13:00:33.2) until every roster pet in view is alive at
    full hits: a channel's begin waits for its finish (tamer.VET_BUSY_S); 'You fail to resurrect…' simply goes again;
    cliloc 500119 or 'You must wait…' waits tamer.USE_RETRY_S; 'do not require healing' ends it. RegearError(pets) when
    a pet is still dead at the end, (item) with no vet supplies."""
    end, channels = time.monotonic() + timeout, 0
    far = False
    while True:
        st = f.state()
        here = pets_in_view(st, pets)
        if all(_full(p) for p in here):
            break
        if time.monotonic() > end:
            break
        stacks = healing.in_pack(st["world"], _me(st), tamer.VET_SUPPLIES_GRAPHIC)
        if not stacks:
            raise RegearError("no veterinary supplies for the pets", item="veterinary supplies")
        f.human.wait("hotkey")
        st, evs = f.send_until(actions.dclick(stacks[0][0]), lambda s, e: any(_vet_reply(x) for x in e),
                               REPLY_WAIT_S)
        reply = next((r for x in evs if (r := _vet_reply(x))), None)
        if reply == "begin":
            channels += 1

            def over(s, e):
                return any(x.get("text") == tamer.TEXT_VET_FINISH or "resurrect" in (x.get("text") or "") for x in e)
            if not over(st, evs):
                f.wait(over, tamer.VET_BUSY_S)
        elif reply == "needless":
            break
        elif reply == "far" and not far:
            far = True
            f.human.wait("speak")
            f.io.send(tamer.command("all follow me"))
            f.wait(lambda s, e: False, FOLLOW_WAIT_S)
        elif reply == "far":
            break
        else:
            time.sleep(tamer.USE_RETRY_S)
    here = pets_in_view(f.state(), pets)
    f.did(f"vet supplies x{channels}: " + ", ".join(
        f"{p['name']} {'dead' if p['dead'] else f'{p['hits']}/{p['hits_max']}'}" for p in here))
    dead = [p["name"] for p in here if p["dead"]]
    if dead:
        raise RegearError(f"pets still dead after the vet supplies: {', '.join(dead)}", pets=True)


def _vet_reply(e) -> str | None:
    if e.get("ev") == "speech_heard":
        return {tamer.TEXT_VET_BEGIN: "begin", tamer.TEXT_VET_NEEDLESS: "needless", tamer.TEXT_VET_FAR: "far",
                tamer.TEXT_ITEM_WAIT: "busy"}.get(e.get("text"))
    if e.get("ev") == "cliloc" and e.get("cliloc") == tamer.CLILOC_ACTION_WAIT:
        return "wait"
    return None


def regear(io, human, plan: dict, *, log=print, recall=None, walk=None) -> dict:
    """The re-gear (module docstring), each step only when its part is missing, in the order (a)-(f). `plan`: {outfit
    (load_outfit, may be None), bards (the bard skills need an instrument), pets [{serial, name}], vault (serial or
    None: the vault in view), shelf (the storage shelf's serial or None), stable (homes.json `stable`)}; `recall(rune
    or None) -> {ok, failure, error}` for the stable trip (None: no trip); `walk(tile, range)`: a walk there. ->
    {ok, done [the lines logged]}. RegearError when a step leaves the kit short."""
    f = _Flow(io, human, log)
    st = f.state()
    bag = bag_of(st, plan.get("outfit"))
    if bag is None:
        log("re-gear: no bag in the backpack: the kit goes into the backpack root")
    before = worn(st)
    try:
        step_outfit(f, plan)
        step_hands(f, plan, bag)
        after = worn(f.state())
        regeared = any(before.get(x) != after.get(x) for x in (*aspects.ARMOR_LAYERS, LAYER_ONE_HANDED))
        step_aspects(f, plan, regeared)
        step_instrument(f, plan, bag)
        step_crook(f, plan, bag)
        step_pets(f, plan, recall, walk)
    except RegearError as e:
        e.done = f.done
        raise
    return {"ok": True, "done": f.done, "crook": _key(f.crook) if f.crook is not None else None}


def regear_field(io, human, plan: dict, *, log=print) -> dict:
    """The re-gear's steps that need no home, (a)-(c): the outfit back on from the pack, the spellbook in hand, the
    armor's and the book's aspects back (a resurrection away from home: the Winterlands' wandering healer, where all we
    carry is blessed and stays in the pack; user 2026-12-20: "the runner needs to re-aspect Logan's armor after he gets
    ressed"). `plan` as regear's (no vault, no shelf: plan_for with no home). -> {ok, done}; RegearError as regear."""
    f = _Flow(io, human, log)
    st = f.state()
    bag = bag_of(st, plan.get("outfit"))
    before = worn(st)
    try:
        step_outfit(f, plan)
        step_hands(f, plan, bag)
        after = worn(f.state())
        step_aspects(f, plan, any(before.get(x) != after.get(x) for x in (*aspects.ARMOR_LAYERS, LAYER_ONE_HANDED)))
    except RegearError as e:
        e.done = f.done
        raise
    return {"ok": True, "done": f.done}


def load_crook(mem, char_serial: int | None) -> str | None:
    import charsel
    import task_wrap
    return task_wrap.meta_get(mem, charsel.meta_key(CROOK_KEY, char_serial)) or None


def save_crook(mem, char_serial: int | None, crook: str | None):
    """The crook known active (regear's `crook`), when it changed."""
    import charsel
    import task_wrap
    if crook and load_crook(mem, char_serial) != crook:
        task_wrap.meta_set(mem, charsel.meta_key(CROOK_KEY, char_serial), crook)


def fetch_pets(io, human, plan: dict, *, log=print, recall=None, walk=None) -> dict:
    """Only (f), the pets (a run's start at home: the roster's pets fetched before the team claims them). -> {ok,
    done}; RegearError as regear."""
    f = _Flow(io, human, log)
    try:
        step_pets(f, plan, recall, walk)
    except RegearError as e:
        e.done = f.done
        raise
    return {"ok": True, "done": f.done}


def plan_for(state, mem, home: dict | None, *, bards: bool = True, pets: dict | None = None) -> dict:
    """The plan for `regear` from the store and the character's home: the saved outfit, the pets (`pets` {serial:
    name}, else the outfit's, else tamer.remembered), the vault, the shelf (the drop-off's storage shelf step) and the
    stable from homes.json."""
    me = _me(state)
    outfit = load_outfit(mem, me)
    if pets:
        roster = [{"serial": _key(s), "name": n} for s, n in pets.items()]
    elif outfit and outfit.get("pets"):
        roster = outfit["pets"]
    else:
        roster = [{"serial": _key(s), "name": None}
                  for s in tamer.remembered(mem, (state["world"].get("self") or {}).get("name"))]
    home = home or {}
    shelf = next((_id(s["serial"]) for s in (home.get("dropoff") or {}).get("steps") or []
                  if "storage shelf" in (s.get("name") or "")), None)
    return {"outfit": outfit, "bards": bards, "pets": roster, "crook": load_crook(mem, me),
            "vault": _id(home["vault"]["serial"]) if home.get("vault") else None, "shelf": shelf,
            "stable": home.get("stable")}
