"""Tests for harness/regear.py: Logan Wolf's kit as the server showed it (capture logs/session_20261213_125400: the
serials, graphics, layers and hues of 12:54:02-12:56:44; the deaths' blessed items in the backpack root, 13:02:48),
the Aspect Mastery gump and the stablemaster's menu and gumps as captured (harness/testdata/regear_gumps.json),
against a fake server: each step's skip/do decision and order, the crook's menu pick, the outfit's memory, the pets'
retrieval decision.

Run: python harness/test_regear.py"""
import json
import os
import sys
import tempfile

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aspects  # noqa: E402
import regear  # noqa: E402
import tamer  # noqa: E402

FAILURES = []
with open(os.path.join(HERE, "testdata", "regear_gumps.json"), encoding="utf-8") as f:
    G = json.load(f)

ME, PACK, BAG, SATCHEL = 0x00104A60, 0x445E9F92, 0x445BD9FB, 0x4C6E0214
HOME, GUILD = (3575, 3251, 6), (4135, 1431, 6)
BOOK, CROOK, DRUM, VET = 0x42235568, 0x445BDA0C, 0x4329999C, 0x445BDA04
BUSSIN, ALA = 0x000EA04F, 0x0026EF56
PIZZA = 0x009F5828
COMMAND, MADNESS, AGAPITE = 1782, 1060, 2425
# serial: (name, graphic, layer, worn hue)
CLOTHES = {0x4045B6D2: ("shimmer blight tunic with sash", 0x55AB, 0x11, 1586),
           0x44E51014: ("shadowspire cathedral draped open vest", 0x7A49, 0x16, 2093),
           0x42924794: ("slim trousers", 0x5567, 0x18, 842),
           0x52D48C07: ("mount petram cloth thigh boots", 0x1711, 0x03, 2089),
           0x43EE3ABC: ("mausoleum winter amulet", 0x11891, 0x3A, 2092)}
ARMOR = {0x445BDA06: ("exceptional agapite platemail chest", 0x1416, 0x0D),
         0x445BDA07: ("exceptional agapite platemail leggings", 0x141A, 0x04),
         0x445BDA08: ("exceptional agapite platemail arms", 0x1417, 0x13),
         0x445BDA09: ("exceptional agapite platemail gloves", 0x1418, 0x07),
         0x445BDA0A: ("exceptional agapite platemail gorget", 0x1413, 0x0A),
         0x445BDA0B: ("exceptional agapite command aspect platemail helm", 0x1412, 0x06)}
HELM = 0x445BDA0B                # its hue stays 0x979 with the aspect on (live 12:56:17.8)
TILE = {g: layer for _, g, layer, *_ in [*CLOTHES.values(), *ARMOR.values()]}
TILE.update({0x0E81: 0x02, 0x0EFA: 0x01})


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name}" + (f" {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def k(s):
    return f"0x{s:08X}"


class Human:
    def wait(self, kind):
        pass


def kit(*, dead=False, lost=(), crook="bag", drum=True, armor_hue=COMMAND, book_hue=MADNESS, pets="here"):
    """Logan's items. dead: back from a death (every blessed item in the backpack root, armor and book plain); `lost`:
    armor serials gone (on the corpse), each replaced by the shelf's new piece in the root; crook: "bag", "hand",
    "root" (the shelf's new one; the old one lost), None; pets: "here", "gone", or a dict serial -> (hits, dead)."""
    items = {k(PACK): {"graphic": 0x0E75, "layer": 0x15, "container": k(ME)},
             k(0x7FBED27F): {"graphic": 0x2044, "layer": 0x0B, "container": k(ME)},
             k(0x7FBED27E): {"graphic": 0x204B, "layer": 0x10, "container": k(ME)},
             k(BAG): {"graphic": 0x0E76, "name": "bag", "container": k(PACK)},
             k(SATCHEL): {"graphic": 0x5EB6, "name": "adventurer's satchel", "container": k(PACK)},
             k(0x41E5CFE7): {"graphic": 0x11891, "name": "tidal tomb winter amulet", "container": k(SATCHEL)},
             k(VET): {"graphic": 0x6496, "name": "veterinary supplies", "amount": 137, "container": k(BAG)}}
    where = {"container": k(PACK)} if dead else {"container": k(ME)}
    for s, (name, g, layer, hue) in CLOTHES.items():
        items[k(s)] = {"name": name, "graphic": g, "hue": hue, **where, **({} if dead else {"layer": layer})}
    for s, (name, g, layer) in ARMOR.items():
        if s in lost:
            items[k(s + 0x1000)] = {"name": name, "graphic": g, "hue": AGAPITE, "container": k(PACK)}
            continue
        hue = AGAPITE if dead or s == HELM else armor_hue
        items[k(s)] = {"name": name, "graphic": g, "hue": hue, **where, **({} if dead else {"layer": layer})}
    items[k(BOOK)] = {"name": "exceptional spellbook", "graphic": 0x0EFA, "hue": 0 if dead else book_hue, **where,
                      **({} if dead else {"layer": 0x01})}
    if crook == "hand":
        items[k(BOOK)] = {**items[k(BOOK)], "container": k(PACK), "layer": None, "hue": 0}
        items[k(CROOK)] = {"name": "exceptional avarwood shepherd's crook", "graphic": 0x0E81, "container": k(ME),
                           "layer": 0x02}
    elif crook == "bag":
        items[k(CROOK)] = {"name": "exceptional avarwood shepherd's crook", "graphic": 0x0E81, "container": k(BAG)}
    elif crook == "root":
        items[k(CROOK + 0x1000)] = {"name": "shepherd's crook", "graphic": 0x0E81, "container": k(PACK)}
    if drum:
        items[k(DRUM)] = {"name": "supremely melodious drums", "graphic": 0x0E9C, "container": k(BAG)}
    mobiles = {}
    if pets != "gone":
        for s, name in ((BUSSIN, "Bussin"), (ALA, "AlaFlambe")):
            hits, ghost = (100, False) if pets == "here" else pets.get(s, (100, False))
            mobiles[k(s)] = {"name": name, "x": HOME[0] + 1, "y": HOME[1], "hits": hits, "hits_max": 100,
                             "dead": ghost, "pet": "bonded", "notoriety": 2}
    return items, mobiles


def full_outfit():
    items, mobiles = kit()
    st = Server(items, mobiles).poll()[0]
    return regear.outfit_of(st, armor_hue=COMMAND, book_hue=MADNESS, pets={BUSSIN: "Bussin", ALA: "AlaFlambe"})


class Server:
    """The house as the server answers: double-clicks wear wearables (cliloc 500119 once for each of `waits`), use
    the vet supplies (a channel: ghosts rise, hits +60) and play instruments; lift/drop/equip move items; the crook's
    and the stablemaster's context menus and the Stablemaster gump as captured."""

    def __init__(self, items, mobiles, waits=(), retrieve=2, active=(CROOK,)):
        self.items, self.mobiles, self.pos = items, mobiles, list(HOME)
        self.active = set(active)        # crooks whose menu shows "Deactivate this item"
        self.labels = {}
        self.queue, self.sent = [], []
        self.waits, self.retrieve, self.away = set(waits), retrieve, {}
        self.follow = False
        self.gumps = 0

    def say(self, text, serial=0xFFFFFFFF):
        self.queue.append({"ev": "speech_heard", "serial": serial, "name": "System", "text": text})

    def gump(self, key):
        self.gumps += 1
        self.queue.append({"ev": "gump_open", "serial": 0x00590000 + self.gumps, "gump_id": regear.STABLE_GUMP,
                           "layout": G[key]["layout"], "lines": G[key]["lines"]})

    def send(self, pkt):
        op = pkt[0]
        if op == 0x06:
            s = int.from_bytes(pkt[1:5], "big")
            it = self.items.get(k(s)) or {}
            if s == VET:
                self.sent.append(("vet",))
                self.say(tamer.TEXT_VET_BEGIN)
                for m in self.mobiles.values():
                    m["dead"], m["hits"] = False, min(100, (0 if m["dead"] else m["hits"]) + 60)
                self.say(tamer.TEXT_VET_FINISH)
            elif it.get("graphic") in TILE and it.get("graphic") not in (0x0E81, 0x0EFA):
                self.sent.append(("wear", s))
                if s in self.waits:
                    self.waits.discard(s)
                    self.queue.append({"ev": "cliloc", "serial": 0xFFFFFFFF, "cliloc": tamer.CLILOC_ACTION_WAIT})
                    return
                it.update(container=k(ME), layer=TILE[it["graphic"]])
                self.queue.append({"ev": "item_seen", "serial": s, "graphic": it["graphic"], "container": ME})
            else:
                self.sent.append(("dclick", s))
        elif op == 0x07:
            self.sent.append(("lift", int.from_bytes(pkt[1:5], "big")))
        elif op == 0x08:
            s, into = int.from_bytes(pkt[1:5], "big"), int.from_bytes(pkt[18:22], "big")
            self.sent.append(("drop", s, into))
            self.items[k(s)].update(container=k(into), layer=None)
        elif op == 0x13:
            s, layer = int.from_bytes(pkt[1:5], "big"), pkt[5]
            self.sent.append(("equip", s, layer))
            self.items[k(s)].update(container=k(ME), layer=layer)
        elif op == 0x09:
            self.sent.append(("click", int.from_bytes(pkt[1:5], "big")))
        elif op == 0xBF:
            sub, s = int.from_bytes(pkt[3:5], "big"), int.from_bytes(pkt[5:9], "big")
            if sub == 0x13:
                self.sent.append(("menu", s))
                entries = G["stable_menu"]["entries"] if s == PIZZA else [
                    {"cliloc": 3006123, "index": 0, "flags": 0},
                    {"cliloc": regear.DEACTIVATE_CLILOC if s in self.active else regear.ACTIVATE_CLILOC, "index": 1,
                     "flags": 0}]
                self.queue.append({"ev": "popup", "serial": s, "entries": entries})
            elif sub == 0x15:
                index = int.from_bytes(pkt[9:11], "big")
                self.sent.append(("pick", s, index))
                if s == PIZZA and index == 3:
                    self.gump("stable_list")
                elif s != PIZZA and index == 1:
                    if s in self.active:
                        self.active.discard(s)
                        self.say("This item has been deactivated.")
                    else:
                        self.active.add(s)
                        self.say("This item has been activated.")
        elif op == 0xB1:
            button = int.from_bytes(pkt[11:15], "big")
            self.sent.append(("gump", button))
            if button == 5:
                self.gump("stable_options")
            elif button == 10:
                self.say(f"You retrieve {self.retrieve} of your followers.")
                if self.retrieve:
                    self.mobiles.update(self.away)
                    for m in self.mobiles.values():
                        m.update(x=self.pos[0] + 1, y=self.pos[1])
                self.gump("stable_retrieved")
        elif op == 0xAD:
            self.sent.append(("say",))
            self.follow = True

    def poll(self):
        evs, self.queue = self.queue, []
        return {"movement": {"self_serial": ME, "pos": list(self.pos)},
                "world": {"items": self.items, "mobiles": self.mobiles, "labels": self.labels,
                          "self": {"serial": k(ME), "name": "Logan Wolf", "map": 0}}}, evs

    # the recall the runner or ctl passes: the stable rune lands in the guild house, None goes home with the
    # following pets
    def recall(self, rune):
        self.sent.append(("recall", rune))
        if rune is not None:
            self.pos = list(GUILD)
            self.mobiles[k(PIZZA)] = {"name": "PizzaParty", "x": 4134, "y": 1435, "notoriety": 7, "graphic": 401}
            self.labels[k(PIZZA)] = "PizzaParty the stablemaster"
        else:
            self.pos = list(HOME)
            self.mobiles.pop(k(PIZZA), None)
            for m in self.mobiles.values():
                m.update(x=HOME[0] + 1, y=HOME[1])
        return {"ok": True}


class Patches:
    """The aspects menu (the captured gump, its charges, activations that re-hue the gear like the server: armor but
    the helm to the Command hue 1782, the book to the Madness hue 1060), the vault (a drum into the backpack root) and
    tiledata layers (TILE), recorded on the server's `sent`."""

    def __init__(self, server, charges=2387, vault_left=True):
        self.s, self.charges, self.vault_left = server, charges, vault_left

    def __enter__(self):
        self.saved = (regear.aspects.read, regear.aspects.activate, regear.vault_mod.withdraw_instrument,
                      regear.tile_layer, regear.LINE_WAIT_S, regear.FOLLOW_WAIT_S)
        s = self.s

        def menu():
            m = aspects.parse(G["aspect"]["layout"], G["aspect"]["lines"])
            m["charges"] = self.charges
            return m

        def read(io, human):
            s.sent.append(("aspect read",))
            return menu()

        def activate(io, section, human, want=None, want_hue=None):
            s.sent.append(("aspect", section))
            s.aspect_wants = getattr(s, "aspect_wants", []) + [(section, want, want_hue)]
            for key, it in s.items.items():
                if it.get("container") == k(ME) and it.get("layer") in aspects.ARMOR_LAYERS and section == "armor" \
                        and int(key, 16) != HELM:
                    it["hue"] = want_hue if want_hue is not None else COMMAND
                if it.get("container") == k(ME) and it.get("layer") == 0x01 and section == "spellbook":
                    it["hue"] = want_hue if want_hue is not None else MADNESS
            aspect = "Command" if section == "armor" else "Madness"
            return {"ok": True, "already": False, "aspect": aspect, "tier": 9, "charges_before": self.charges,
                    "charges": self.charges - 5, "texts": [aspects.CONFIRM_TEXT, f"{aspect} aspect {section} activated."]}

        def withdraw(io, human, vault=None, log=None, **kw):
            s.sent.append(("vault",))
            if not self.vault_left:
                raise regear.vault_mod.VaultError("no supremely melodious instrument left in the vault (its "
                                                  "Supremely rows: none)")
            s.items[k(DRUM + 1)] = {"name": "supremely melodious drums", "graphic": 0x0E9C, "container": k(PACK)}
            return DRUM + 1
        regear.aspects.read, regear.aspects.activate = read, activate
        regear.vault_mod.withdraw_instrument = withdraw
        regear.tile_layer = TILE.get
        regear.LINE_WAIT_S = regear.FOLLOW_WAIT_S = 0.05
        return self

    def __exit__(self, *exc):
        (regear.aspects.read, regear.aspects.activate, regear.vault_mod.withdraw_instrument, regear.tile_layer,
         regear.LINE_WAIT_S, regear.FOLLOW_WAIT_S) = self.saved


def plan(outfit=None, pets=True, bards=True, crook=k(CROOK)):
    return {"outfit": outfit, "bards": bards, "vault": None, "shelf": None, "crook": crook,
            "stable": {"rune": "DTF Loot Chest", "serial": k(PIZZA), "pos": [4134, 1435, 6]},
            "pets": [{"serial": k(BUSSIN), "name": "Bussin"}, {"serial": k(ALA), "name": "AlaFlambe"}] if pets else []}


def run(server, p, **kw):
    lines = []
    with Patches(server, **kw):
        out = regear.regear(server, Human(), p, log=lines.append, recall=server.recall)
    return out, lines


def kinds(sent):
    return [x[0] for x in sent]


def test_nothing_missing():
    print("== the kit whole: nothing to do, nothing sent ==")
    s = Server(*kit())
    p = plan(full_outfit())
    check("needs: none", regear.needs(s.poll()[0], p) == [], regear.needs(s.poll()[0], p))
    out, _ = run(s, p)
    check("regear: no packet, no menu, no recall", s.sent == [] and out["done"] == [], s.sent)


def test_field_death():
    print("== back from a death (capture 13:02:48: every blessed item in the backpack root; the bag kept) ==")
    s = Server(*kit(dead=True))
    p = plan(full_outfit())
    need = regear.needs(s.poll()[0], p)
    check("needs: the clothes, the armor, the book; no instrument, crook or pet need",
          len([n for n in need if n.endswith("not worn")]) == 5 and "no spellbook in hand" in need
          and sum(n.startswith("no armor on") for n in need) == 6
          and not any("instrument" in n or "crook" in n or "pets" in n for n in need), need)
    out, lines = run(s, p)
    wears = [x[1] for x in s.sent if x[0] == "wear"]
    check("(a) the clothes by layer, then the armor in ARMOR_LAYERS order, each by double-click",
          wears == [0x52D48C07, 0x4045B6D2, 0x44E51014, 0x42924794, 0x43EE3ABC,
                    0x445BDA07, 0x445BDA0B, 0x445BDA09, 0x445BDA0A, 0x445BDA06, 0x445BDA08], [hex(w) for w in wears])
    check("(b) the spellbook lifted and equipped on layer 0x01 (a double-click opens it)",
          ("lift", BOOK) in s.sent and ("equip", BOOK, 0x01) in s.sent and ("dclick", BOOK) not in s.sent)
    check("(c) then the menu, the armor aspect and the spellbook's, in that order",
          kinds(s.sent)[-3:] == ["aspect read", "aspect", "aspect"]
          and [x[1] for x in s.sent if x[0] == "aspect"] == ["armor", "spellbook"], s.sent[-4:])
    check("(d)-(f) skipped: the drum in the bag, the crook in the bag, the pets here",
          not {"vault", "menu", "recall", "vet"} & set(kinds(s.sent)), s.sent)
    check("...the log names each step", any("re-gear: wearing mausoleum winter amulet" in ln for ln in lines)
          and any("re-gear: the armor aspect Command: Command aspect armor activated." in ln for ln in lines)
          and any("re-gear: the spellbook 0x42235568 in hand" in ln for ln in lines), lines)
    check("...and the kit is whole after", regear.needs(s.poll()[0], p) == [], regear.needs(s.poll()[0], p))


def test_dungeon_death():
    print("== the 02:19 death: instruments, crook and three armor pieces lost; the shelf's replacements in the pack ==")
    lost = (0x445BDA06, 0x445BDA07, 0x445BDA08)
    s = Server(*kit(dead=True, lost=lost, crook="root", drum=False))
    p = plan(full_outfit())
    need = regear.needs(s.poll()[0], p)
    check("needs: the instrument and the new crook too", "no instrument in the pack" in need
          and "a crook in the backpack" in need, need)
    out, lines = run(s, p)
    wears = [x[1] for x in s.sent if x[0] == "wear"]
    check("(a) the three replacements by their tiledata layer, the saved pieces by serial",
          {0x445BDA06 + 0x1000, 0x445BDA07 + 0x1000, 0x445BDA08 + 0x1000, 0x445BDA09, 0x445BDA0A, HELM} <= set(wears),
          [hex(w) for w in wears])
    order = [x[0] for x in s.sent if x[0] in ("equip", "aspect read", "vault", "dclick", "menu", "pick")]
    check("then the book, the aspects, the vault, the drum played once, the crook's menu: in that order",
          order == ["equip", "aspect read", "vault", "dclick", "menu", "pick"], order)
    check("(d) the drum into the bag, then double-clicked once", ("drop", DRUM + 1, BAG) in s.sent
          and s.sent.index(("drop", DRUM + 1, BAG)) < s.sent.index(("dclick", DRUM + 1))
          and s.sent.count(("dclick", DRUM + 1)) == 1)
    check("(e) the new crook into the bag, a single click, its menu, 'Activate this item' (index 1, not 0)",
          ("drop", CROOK + 0x1000, BAG) in s.sent and ("click", CROOK + 0x1000) in s.sent
          and ("pick", CROOK + 0x1000, 1) in s.sent, s.sent[-4:])
    check("...the server's line logged", any("Activate this item: This item has been activated." in ln
                                              for ln in lines), lines)


def test_crook_in_hand():
    print("== the login state (12:54:02): the crook in the hands, the armor aspected, the book in the pack ==")
    s = Server(*kit(crook="hand"))
    p = plan(full_outfit())
    out, _ = run(s, p)
    check("(b) the crook lifted into the bag, then the book equipped",
          s.sent[:4] == [("lift", CROOK), ("drop", CROOK, BAG), ("lift", BOOK), ("equip", BOOK, 0x01)], s.sent[:4])
    check("(c) only the spellbook's aspect: the armor keeps its Command hue", [x for x in s.sent if x[0] == "aspect"]
          == [("aspect", "spellbook")], s.sent)
    check("(e) a crook in the bag is left alone (no menu)", "menu" not in kinds(s.sent))


def test_armor_short():
    print("== an armor layer neither the pack nor a shelf fills ==")
    s = Server(*kit(dead=True, lost=(0x445BDA09,)))
    del s.items[k(0x445BDA09 + 0x1000)]
    try:
        run(s, plan(full_outfit()))
        check("RegearError", False)
    except regear.RegearError as e:
        check("RegearError naming the gloves (a low_supplies item), the steps before it kept",
              e.item == "armor gloves" and "gloves" in str(e) and any("wearing" in d for d in e.done), f"{e} {e.item}")


def test_no_crook():
    print("== the crook on the corpse and none on the shelf (live 2026-12-13 18:03: the re-gear went in without one) ==")
    import shelf
    s = Server(*kit(dead=True, crook=None))
    need = regear.needs(s.poll()[0], plan(full_outfit()))
    check("needs: no crook", "no crook" in need, need)
    check("no pets in the plan: no crook need", "no crook" not in regear.needs(s.poll()[0], plan(full_outfit(), pets=False)))
    saved = shelf.resupply
    try:
        shelf.resupply = lambda io, human, serial: (s.sent.append(("resupply",)), {"lines": ["Resupplied."]})[1]
        p = {**plan(full_outfit()), "shelf": 0x6CEB65CD}
        try:
            run(s, p)
            check("the shelf brought none: RegearError", False)
        except regear.RegearError as e:
            check("the shelf brought none: one Resupply, then RegearError naming the crook (low_supplies), "
                  "before the pets", e.item == "crook" and kinds(s.sent).count("resupply") == 1
                  and "recall" not in kinds(s.sent), f"{e} {e.item} {kinds(s.sent)}")

        def stocked(io, human, serial):
            s.sent.append(("resupply",))
            s.items[k(CROOK + 0x2000)] = {"name": "shepherd's crook", "graphic": 0x0E81, "container": k(PACK)}
            return {"lines": ["Resupplied."]}
        shelf.resupply = stocked
        s = Server(*kit(dead=True, crook=None))
        out, lines = run(s, {**plan(full_outfit()), "shelf": 0x6CEB65CD})
        check("the shelf brought one: into the bag and activated",
              s.items[k(CROOK + 0x2000)]["container"] == k(BAG) and ("pick", CROOK + 0x2000, 1) in s.sent, s.sent)
    finally:
        shelf.resupply = saved


def test_crook_activation():
    print("== the crook known active: read from its menu (Deactivate), activated only when it offers Activate ==")
    # live 2026-12-13 20:20: the Resupply's new crook straight into the new bag; the looted (active) one back later
    items, mobiles = kit()
    new_bag, new = 0x45A4575F, 0x45A45771
    items[k(new_bag)] = {"graphic": 0x0E76, "name": "bag", "container": k(PACK)}
    items[k(new)] = {"name": "shepherd's crook", "graphic": 0x0E81, "container": k(new_bag)}
    s = Server(items, mobiles)
    p = plan(full_outfit(), crook=None)
    check("needs: no crook known active", "no crook known active" in regear.needs(s.poll()[0], p),
          regear.needs(s.poll()[0], p))
    out, lines = run(s, p)
    check("both: the looted one's menu shows Deactivate: it is kept, nothing picked, the new one a spare",
          out["crook"] == k(CROOK) and "pick" not in kinds(s.sent) and CROOK in s.active and new not in s.active
          and any(f"a spare crook 0x{new:08X}" in ln for ln in lines), (out["crook"], s.sent, lines))
    s = Server(*kit(), active=())
    out, lines = run(s, plan(full_outfit(), crook=None))
    check("only an inactive one in the bag (the Resupply's): 'Activate this item' on it, then known active",
          out["crook"] == k(CROOK) and ("pick", CROOK, 1) in s.sent and CROOK in s.active, s.sent)
    s = Server(*kit())
    out, _ = run(s, plan(full_outfit()))
    check("the saved active crook in the pack: no menu at all", "menu" not in kinds(s.sent)
          and out["crook"] == k(CROOK), s.sent)


def test_death_robe_deleted():
    print("== the death robe the server deletes once it comes off (live 2026-12-13 18:03:44) ==")
    items, mobiles = kit(dead=True)
    robe = 0x44F7AA3C
    items[k(robe)] = {"name": "death robe", "graphic": 0x1F03, "container": k(ME), "layer": 0x16}
    s = Server(items, mobiles)
    send = s.send

    def deleting(pkt):
        send(pkt)
        if pkt[0] == 0x08 and int.from_bytes(pkt[1:5], "big") == robe:
            del s.items[k(robe)]
    s.send = deleting
    out, lines = run(s, plan(full_outfit()))
    check("logged as deleted, not as a failed move; the vest worn after it",
          any("the death robe off 0x44F7AA3C: the server deleted it" in ln for ln in lines)
          and not any("didn't go into" in ln for ln in lines)
          and any(it.get("layer") == 0x16 and it.get("container") == k(ME) for it in s.items.values()), lines)


def test_wait_retry():
    print("== 'You must wait to perform another action.' (cliloc 500119, live 13:03:38.7): the same item again ==")
    s = Server(*kit(dead=True), waits={0x4045B6D2})
    run(s, plan(full_outfit()))
    check("the tunic double-clicked twice, then worn", s.sent.count(("wear", 0x4045B6D2)) == 2
          and s.items[k(0x4045B6D2)].get("layer") == 0x11)


def test_outfit_memory():
    print("== the outfit, saved and read back ==")
    import memory
    outfit = full_outfit()
    check("worn: the clothes and the amulet by layer; no hair, beard, backpack, armor or hands",
          sorted(outfit["worn"]) == ["0x03", "0x11", "0x16", "0x18", "0x3A"]
          and outfit["worn"]["0x3A"]["serial"] == k(0x43EE3ABC), sorted(outfit["worn"]))
    check("armor: six pieces and the aspect hue; the book and its hue; the bag; the pets",
          len(outfit["armor"]) == 6 and outfit["armor_hue"] == COMMAND
          and outfit["spellbook"] == {"serial": k(BOOK), "hue": MADNESS, "aspect": None} and outfit["bag"] == k(BAG)
          and [p["name"] for p in outfit["pets"]] == ["Bussin", "AlaFlambe"], outfit)
    db = os.path.join(tempfile.mkdtemp(prefix="regear_test_"), "harness.db")
    mem = memory.Memory(db)
    try:
        check("saved (new)", regear.save_outfit(mem, ME, outfit))
        check("not saved again when unchanged", not regear.save_outfit(mem, ME, outfit))
        check("read back for the character", regear.load_outfit(mem, ME) == outfit and regear.load_outfit(mem, 1) is None)
        p = regear.plan_for(Server(*kit()).poll()[0], mem, {"vault": {"serial": "0x6264CB96"}})
        check("plan_for: the saved outfit and its pets, the home's vault",
              p["outfit"] == outfit and p["pets"] == outfit["pets"] and p["vault"] == 0x6264CB96, p["pets"])
    finally:
        mem.close()
    s = Server(*kit(armor_hue=2207, book_hue=0))
    need = regear.needs(s.poll()[0], plan(outfit))
    check("the hues read against the saved ones: both aspects off (the essence ran out)",
          need == ["the armor aspect off (no piece in hue 1782)", "the spellbook aspect off (hue 0, not 1060)"], need)
    try:
        run(s, plan(outfit), charges=0)
        check("no essence: RegearError", False)
    except regear.RegearError as e:
        check("no essence: RegearError naming arcane essence, nothing activated",
              e.item == "arcane essence" and ("aspect", "armor") not in s.sent, f"{e} {e.item}")
    # live 2026-12-14 17:40:11-17:54:09: the book worn in hue 2843 (the user's aspect), the menu's spellbook section on
    # Artisan (2096); the outfit took 2096 and the re-gear put Artisan on the book
    st = Server(*kit(book_hue=2843)).poll()[0]
    mine = regear.outfit_of(st, armor_hue=COMMAND, book_hue=2096, book_aspect="Artisan",
                            pets={BUSSIN: "Bussin", ALA: "AlaFlambe"})
    check("the book's own aspect saved, not the menu's (live 17:40:11: hue 2843 worn, the menu on Artisan 2096)",
          mine["spellbook"] == {"serial": k(BOOK), "hue": 2843, "aspect": None}, mine["spellbook"])
    named = regear.outfit_of(st, armor_hue=COMMAND, book_hue=2843, book_aspect="Madness", pets={})
    check("named by the menu only when the menu shows the book's hue", named["spellbook"]["aspect"] == "Madness",
          named["spellbook"])
    plain = regear.outfit_of(Server(*kit(book_hue=0)).poll()[0], armor_hue=COMMAND, book_hue=2096, pets={})
    check("a plain book: no aspect taken from the menu", plain["spellbook"]["hue"] is None, plain["spellbook"])
    s = Server(*kit(book_hue=0))
    run(s, plan(mine))
    check("a plain book: the re-gear steps the menu to the saved hue (2843), not the menu's aspect",
          getattr(s, "aspect_wants", []) == [("spellbook", None, 2843)]
          and s.items[k(BOOK)]["hue"] == 2843, getattr(s, "aspect_wants", None))
    s = Server(*kit(book_hue=2096))
    run(s, plan({**mine, "spellbook": {"serial": k(BOOK), "hue": None, "aspect": None}}))
    check("no aspect known for the book: it stays as it is", ("aspect", "spellbook") not in s.sent, s.sent)
    s = Server(*kit())
    s.items[k(0x43EE3ABC)].update(container=k(SATCHEL), layer=None)
    s.items[k(0x41E5CFE7)].update(container=k(ME), layer=0x3A)
    need = regear.needs(s.poll()[0], plan(outfit))
    check("the user's swap (another amulet on 0x3A, the saved one in the satchel): no need (live 20:10:53)",
          need == [], need)
    s = Server(*kit())
    need = regear.needs(s.poll()[0], plan(None))
    check("no outfit saved: the whole kit needs nothing (no guess at clothes or hues)", need == [], need)
    del s.items[k(0x445BDA0A)]
    need = regear.needs(s.poll()[0], plan(None))
    check("no outfit saved: a suit short of its gorget isn't 'missing' one", need == [], need)
    s = Server(*kit(dead=True))
    del s.items[k(PACK)]
    need = regear.needs(s.poll()[0], plan(full_outfit()))
    check("the backpack unknown to the world model (no login burst yet): nothing is a need", need == [], need)


def test_aspect_keep_users():
    print("== the user's aspect kept, the saved one put back only on plain gear (user 2026-12-15) ==")
    void, fortune, harvest = 2599, 2843, 2086
    # live 2026-12-15 11:35:25 and 20:42:23: the book in the user's Void (2599), the outfit saved with Fortune (2843),
    # and the re-gear put Fortune back (5 essence each, the user's Void levelling lost)
    outfit = {**full_outfit(), "spellbook": {"serial": k(BOOK), "hue": fortune, "aspect": "Fortune"}}
    s = Server(*kit(book_hue=void))
    st = s.poll()[0]
    need = regear.needs(st, plan(outfit))
    check("a book in Void with Fortune saved: no needs line", need == [], need)
    p = plan(outfit)
    out, lines = run(s, p)
    check("no menu, no activation", [x for x in s.sent if x[0].startswith("aspect")] == [], s.sent)
    check("the outfit now Void (2599), the aspect unnamed (no menu read)",
          p["outfit"]["spellbook"] == {"serial": k(BOOK), "hue": void, "aspect": None}, p["outfit"]["spellbook"])
    check("logged as the user's", any("spellbook in hue 2599, not the saved 2843" in ln for ln in lines), lines)
    m = aspects.parse(G["aspect"]["layout"], G["aspect"]["lines"])
    sec = m["sections"]["spellbook"]
    o2 = {**outfit, "spellbook": dict(outfit["spellbook"])}
    regear.adopt(Server(*kit(book_hue=sec["hue"])).poll()[0], o2, menu=m)
    check("named from the menu when it shows the book's hue", o2["spellbook"]["aspect"] == sec["aspect"],
          (o2["spellbook"], sec))
    saved_void = {**full_outfit(), "spellbook": {"serial": k(BOOK), "hue": void, "aspect": "Void"}}
    s = Server(*kit(book_hue=0))
    need = regear.needs(s.poll()[0], plan(saved_void))
    check("a plain book (a death's) with Void saved: the aspect off", need == ["the spellbook aspect off (hue 0, not 2599)"],
          need)
    run(s, plan(saved_void))
    check("Void activated, by name", getattr(s, "aspect_wants", []) == [("spellbook", "Void", None)],
          getattr(s, "aspect_wants", None))
    # the armor the same: Harvest (2086) worn by the user with Command (1782) saved; a plain (agapite 2425) suit
    s = Server(*kit(armor_hue=harvest))
    need = regear.needs(s.poll()[0], plan(full_outfit()))
    check("armor in Harvest with Command saved: no needs line", need == [], need)
    p = plan(full_outfit())
    run(s, p)
    check("no menu, no activation; the outfit's armor aspect now Harvest",
          [x for x in s.sent if x[0].startswith("aspect")] == [] and p["outfit"]["armor_hue"] == harvest,
          (s.sent, p["outfit"]["armor_hue"]))
    saved_harvest = {**full_outfit(), "armor_hue": harvest}
    s = Server(*kit(armor_hue=AGAPITE))
    need = regear.needs(s.poll()[0], plan(saved_harvest))
    check("a plain suit with Harvest saved: the armor aspect off", need == ["the armor aspect off (no piece in hue 2086)"],
          need)
    run(s, plan(saved_harvest))
    check("Harvest activated, stepped to its hue", getattr(s, "aspect_wants", []) == [("armor", None, harvest)]
          and s.items[k(0x445BDA06)]["hue"] == harvest, getattr(s, "aspect_wants", None))
    s = Server(*kit(armor_hue=AGAPITE))
    s.items[k(HELM)]["hue"] = 1700
    check("a piece that never takes the aspect (the old ramshead mask's 1700) doesn't make a plain suit the user's",
          regear.suit_hue(s.poll()[0], full_outfit()) is None)


def test_pets():
    print("== the pets: here, dead, left behind ==")
    s = Server(*kit())
    run(s, plan(full_outfit()))
    check("both here at full: no recall, no vet", not {"recall", "vet"} & set(kinds(s.sent)))
    s = Server(*kit(pets={ALA: (0, True), BUSSIN: (40, False)}))
    need = regear.needs(s.poll()[0], plan(full_outfit()))
    check("a dead pet is a need, a hurt live one alone isn't", need == ["dead pets: AlaFlambe"], need)
    out, lines = run(s, plan(full_outfit()))
    check("a dead pet: the vet supplies until both are alive at full, no recall",
          kinds(s.sent).count("vet") == 2 and "recall" not in kinds(s.sent)
          and all(not m["dead"] and m["hits"] == 100 for m in s.mobiles.values()), s.mobiles)
    s = Server(*kit(pets="gone"))
    s.away = dict(kit()[1])
    for m in s.away.values():
        m["hits"] = 4
    out, lines = run(s, plan(full_outfit()))
    seq = [x for x in s.sent if x[0] in ("recall", "click", "menu", "pick", "gump", "say")]
    check("left behind: 'DTF Loot Chest', the stablemaster's click and menu, Access Stables (index 3), More Options "
          "(5), Retrieve Lost Followers (10), close (0), All Follow Me, home",
          seq == [("recall", "DTF Loot Chest"), ("click", PIZZA), ("menu", PIZZA), ("pick", PIZZA, 3), ("gump", 5),
                  ("gump", 10), ("gump", 0), ("say",), ("recall", None)], seq)
    check("...then the vet supplies to full (retrieved at 4 %)", "vet" in kinds(s.sent)
          and all(m["hits"] == 100 for m in s.mobiles.values() if m.get("pet")), s.mobiles)
    check("...logged", any("You retrieve 2 of your followers." in ln for ln in lines)
          and any("home with Bussin, AlaFlambe" in ln for ln in lines), lines)
    s = Server(*kit(pets="gone"), retrieve=0)
    try:
        run(s, plan(full_outfit()))
        check("none retrieved: RegearError", False)
    except regear.RegearError as e:
        check("none retrieved: RegearError (pets), the recall home made first", e.pets and "You retrieve 0" in str(e)
              and s.sent[-1] == ("recall", None) and tuple(s.pos) == HOME, f"{e} {s.sent[-2:]}")


if __name__ == "__main__":
    test_nothing_missing()
    test_field_death()
    test_dungeon_death()
    test_crook_in_hand()
    test_armor_short()
    test_no_crook()
    test_death_robe_deleted()
    test_crook_activation()
    test_wait_retry()
    test_outfit_memory()
    test_aspect_keep_users()
    test_pets()
    print(f"\n{len(FAILURES)} failure(s)" + (f": {FAILURES}" if FAILURES else ""))
    sys.exit(1 if FAILURES else 0)
