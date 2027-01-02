"""Tests for harness/aspects.py: the Aspect Mastery gump exactly as the server sent
it (harness/testdata/aspect_gumps.json, Outland Dan 2026-10-04) and the server's
lines around an activation. No network.

Run: python harness/test_aspects.py
"""
import json
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import aspects  # noqa: E402

FAILURES = []
with open(os.path.join(HERE, "testdata", "aspect_gumps.json"), encoding="utf-8") as f:
    G = json.load(f)


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name}" + (f" {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def parse(key):
    return aspects.parse(G[key]["layout"], G[key]["lines"])


def test_gump():
    print("== the Aspect Mastery gump ==")
    m = parse("before")
    arm = m["sections"].get("armor") or {}
    check("Arcane Essence charges and the warning level from the top row",
          m["charges"] == 429 and m["warn_below"] == 50, m)
    check("three sections top to bottom; the armor one is the one whose Activate (17) the user pressed live",
          list(m["sections"]) == ["weapon", "spellbook", "armor"] and arm["activate"] == 17
          and m["sections"]["weapon"]["activate"] == 8 and m["sections"]["spellbook"]["activate"] == 13, m)
    check("armor: Harvest, Tier 1, 361 of 1000 xp, active tier 1, icon hue 2086 (the aspected armor's hue)",
          (arm["aspect"], arm["tier"], arm["xp"], arm["xp_max"], arm["active_tier"], arm["hue"])
          == ("Harvest", 1, 361, 1000, 1, 2086), arm)
    check("its aspect arrows: left 14, right 15 (the active-tier arrow 24 isn't one)",
          (arm["prev"], arm["next"]) == (14, 15), arm)
    check("after activating, 5 charges fewer", parse("after")["charges"] == 424)


def test_lines():
    print("== the server's lines ==")
    check("activation line", aspects.activated_text("Harvest aspect armor activated."))
    check("not the follow-up bonus lines or the confirm prompt",
          not any(aspects.activated_text(t) for t in ("Harvest skill and yield bonuses become available in 1 Minute.",
                                                      "Harvest skill and yield bonuses are available.",
                                                      aspects.CONFIRM_TEXT)))
    check("already of that aspect (nothing spent)", aspects.already_text("Your armor is already of that aspect.")
          and not aspects.already_text("Harvest aspect armor activated."))


class Human:
    def wait(self, kind):
        pass


ME = 0x0014683F


def armor(hues: dict) -> dict:
    """Dan's six pieces worn (live serials), with the given hue per layer name (None: not worn)."""
    layers = {"chest": (0x46143D1A, 0x0D), "legs": (0x46143D1B, 0x04), "arms": (0x46143D1C, 0x13),
              "helmet": (0x46143D1E, 0x06), "gloves": (0x46143D1F, 0x07), "gorget": (0x46143D20, 0x0A)}
    return {f"0x{s:08X}": {"layer": layer, "container": f"0x{ME:08X}", "hue": hues.get(name, 2086)}
            for name, (s, layer) in layers.items() if hues.get(name, 2086) is not None}


class Server:
    """The server side of the menu, replaying the live gump: "[aspect" opens it, the
    armor right arrow (15) steps the armor aspect on (`armor_aspects`; the live layout
    with the armor title pointed at its own line), Activate (17) asks to confirm and
    then activates (or says the armor already has it), 0 closes."""

    def __init__(self, armor_aspects=("Harvest",), already=False):
        self.aspects, self.i, self.already = list(armor_aspects), 0, already
        self.confirm, self.queue, self.sent, self.charges = False, [], [], 429

    def gump(self):
        g = G["before"]
        lines = list(g["lines"]) + [self.aspects[self.i]]
        lines[3] = str(self.charges)
        layout = g["layout"].replace("{ text 190 385 2208 9 ", f"{{ text 190 385 2208 {len(lines) - 1} ")
        return {"ev": "gump_open", "serial": 0x5400000 + len(self.sent), "gump_id": aspects.ASPECT_GUMP,
                "layout": layout, "lines": lines}

    def say(self, text):
        self.queue.append({"ev": "speech_heard", "name": "System", "text": text})

    def send(self, pkt):
        if pkt[0] == 0xAD:
            self.sent.append("[aspect")
            self.queue.append(self.gump())
            return
        button = int.from_bytes(pkt[11:15], "big")
        self.sent.append(button)
        if button == 15:
            self.i += 1
        elif button == 17 and not self.confirm:
            self.confirm = True
            self.say(aspects.CONFIRM_TEXT)
        elif button == 17:
            self.confirm = False
            if self.already:
                self.say("Your armor is already of that aspect.")
            else:
                self.charges -= 5
                self.say(f"{self.aspects[self.i]} aspect armor activated.")
        if button:
            self.queue.append(self.gump())

    def poll(self):
        evs, self.queue = self.queue, []
        return {"movement": {"self_serial": ME}, "world": {"items": {}}}, evs


class UpgradeServer(Server):
    """The user's own level-up (20261231_213615 22:59:53-23:00:01): Upgrade Tier, confirm, Upgrade Tier."""

    def __init__(self, short=False):
        super().__init__()
        self.up, self.short = False, short

    def gump(self):
        return {"ev": "gump_open", "serial": 0x5400000 + len(self.sent), "gump_id": aspects.ASPECT_GUMP,
                **G["upgraded" if self.up else "upgrade"]}

    def send(self, pkt):
        if pkt[0] == 0xAD:
            return super().send(pkt)
        button = int.from_bytes(pkt[11:15], "big")
        self.sent.append(button)
        if button in (7, 12, 16) and self.short:
            self.say("You do not have the required materials.")
        elif button in (7, 12, 16):
            self.up = self.confirm
            self.say("Harvest aspect tier level increased!" if self.confirm else aspects.CONFIRM_TEXT)
            self.confirm = True
        if button:
            self.queue.append(self.gump())


def test_upgrade():
    print("== a level with all its XP ==")
    check("the line over his head: full, not full, another line",
          [aspects.full(t) for t in ("(Harvest Aspect 2,500.0/2500 xp)", "(Harvest Aspect 2,499.9/2500 xp)", "Harvest aspect activated.")]
          == ["Harvest", None, None])
    s, now_ = parse("upgrade")["sections"], parse("upgraded")["sections"]
    check("its buttons, and none once raised", [s[k]["upgrade"] for k in aspects.SECTIONS] == [7, 12, 16]
          and now_["armor"]["upgrade"] is None and now_["armor"]["tier"] == 4, (s, now_["armor"]))
    check("nor below the full XP", parse("before")["sections"]["armor"]["upgrade"] is None)
    srv = UpgradeServer()
    r = aspects.upgrade(srv, "Harvest", Human())
    check("raised: pressed twice, then closed", r["ok"] and srv.sent == ["[aspect", 16, 16, 0] and r["tier"] == 3, (r, srv.sent))
    srv = UpgradeServer(short=True)
    r = aspects.upgrade(srv, "Harvest", Human())
    check("refused: pressed once, no second time", not r["ok"] and srv.sent == ["[aspect", 16, 0], (r, srv.sent))
    srv = Server()
    r = aspects.upgrade(srv, "Harvest", Human())
    check("not full after all: nothing pressed", not r["ok"] and srv.sent == ["[aspect", 0], (r, srv.sent))


class TomeServer:
    """The aspect item tome (the user's own visit, 20270101_155009 16:46:51): 17 Harvest cores, 57 distillations."""

    def __init__(self, cores=17, distillations=57):
        self.stock, self.page, self.sent, self.queue = [cores, distillations], 0, [], []

    def gump(self):
        g = G[("tome_cores", "tome_distillations")[self.page]]
        lines = list(g["lines"])
        row = next(f.split() for f in aspects._TOKEN.findall(g["layout"]) if f.split()[0:3] == ["text", "250", "367"])
        lines[int(row[4])] = str(self.stock[self.page])
        return {"ev": "gump_open", "serial": 0x5400000 + len(self.sent), "gump_id": aspects.TOME_GUMP, "layout": g["layout"], "lines": lines}

    def send(self, pkt):
        if pkt[0] == 0x06:
            self.sent.append("open")
        else:
            button = int.from_bytes(pkt[11:15], "big")
            self.sent.append(button)
            if button == 0:
                return
            if button == 8:
                self.page = 1
            if button == 114:
                self.stock[self.page] -= 1
        self.queue.append(self.gump())

    def poll(self):
        evs, self.queue = self.queue, []
        return {"movement": {"self_serial": ME}, "world": {"items": {}}}, evs


def test_tome():
    print("== a level's cores and distillations, out of the tome ==")
    check("what the level takes: cores, distillations", [parse("upgrade")["sections"][k]["cost"] for k in aspects.SECTIONS] == [(2, 1)] * 3,
          parse("upgrade")["sections"])
    t = aspects.parse_tome(G["tome_cores"]["layout"], G["tome_cores"]["lines"])
    check("its rows", (t["page"], t["rows"]["Agorawave"], t["rows"]["Harvest"][0], t["item_type"]) == ("Aspect Cores", (100, 4), 114, 8), t)
    s = TomeServer()
    r = aspects.take_from_tome(s, 0x62657BB3, "Harvest", (3, 2), Human())
    check("three cores, the next page, two distillations, closed", r["ok"] and s.sent == ["open", 114, 114, 114, 8, 114, 114, 0]
          and s.stock == [14, 55], (r, s.sent, s.stock))
    s = TomeServer(cores=2)
    r = aspects.take_from_tome(s, 0x62657BB3, "Harvest", (3, 2), Human())
    check("too few: none taken", not r["ok"] and s.sent == ["open", 0] and s.stock[0] == 2, (r, s.sent))


def test_flow():
    print("== reading and activating, as the user did it ==")
    s = Server()
    m = aspects.read(s, Human())
    check("read: open with [aspect, parse, close (0)", s.sent == ["[aspect", 0] and m["charges"] == 429, s.sent)
    s = Server()
    r = aspects.activate(s, "armor", Human(), "harvest")
    check("activate: Activate twice (17, 17), then close: the user's presses",
          s.sent == ["[aspect", 17, 17, 0], s.sent)
    check("activate: ok, 5 charges spent, the server's line kept",
          r["ok"] and not r["already"] and (r["charges_before"], r["charges"]) == (429, 424)
          and "Harvest aspect armor activated." in r["texts"], r)
    s = Server(already=True)
    r = aspects.activate(s, "armor", Human(), "harvest")
    check("already of that aspect: ok, nothing spent", r["ok"] and r["already"] and r["charges"] == 429, r)
    s = Server(armor_aspects=("Fire", "Frost", "Harvest"))
    r = aspects.activate(s, "armor", Human(), "harvest")
    check("another aspect shown: the right arrow (15) until Harvest, then Activate twice",
          s.sent == ["[aspect", 15, 15, 17, 17, 0] and r["ok"] and r["aspect"] == "Harvest", s.sent)
    s = Server(armor_aspects=("Fire",) * 40)
    try:
        aspects.activate(s, "armor", Human(), "harvest")
        missing = False
    except aspects.AspectError:
        missing = True
    check("an aspect never shown: refused after MAX_STEPS, nothing activated, menu closed",
          missing and 17 not in s.sent and s.sent[-1] == 0, s.sent[-3:])


def test_suit():
    print("== the worn suit, by hue ==")
    ok = aspects.suit({"items": armor({})}, ME)
    check("six pieces in the Harvest hue: a suit", ok["ok"] and len(ok["pieces"]) == 6, ok)
    s = aspects.suit({"items": armor({"chest": 2406})}, ME)
    check("the chest back from the ground in its own hue (2406): plain chest",
          not s["ok"] and s["plain"] == ["chest"], s)
    s = aspects.suit({"items": armor({"gloves": None})}, ME)
    check("no gloves worn: missing", not s["ok"] and s["missing"] == ["gloves"] and not s["plain"], s)
    s = aspects.suit({"items": armor({"chest": 1150})}, ME, hue=1150)
    check("a learned suit hue: that piece is fine, the others now aren't", s["plain"] and "chest" not in s["plain"], s)


LOGAN = 0x00104A60


def logan(plate_hue: int) -> dict:
    """Logan Wolf's worn suit (live serials and layers 2026-10-25): five verite platemail pieces in `plate_hue` (1782
    with the Command aspect, 2207 without) and the ramshead mask on the helmet layer, 1700 throughout."""
    plate = {0x67291869: 0x0D, 0x6729186A: 0x04, 0x6729186B: 0x13, 0x6729186C: 0x07, 0x6729186D: 0x0A}
    items = {f"0x{s:08X}": {"layer": layer, "container": f"0x{LOGAN:08X}", "hue": plate_hue} for s, layer in plate.items()}
    items["0x5558A485"] = {"layer": 0x06, "container": f"0x{LOGAN:08X}", "hue": 1700}
    return {"items": items}


def test_armor_check():
    print("== the armor aspect before a trip (Logan, live 2026-10-25) ==")
    out, on = parse("logan_out"), parse("logan_on")
    r = aspects.armor_check(out, logan(2207), LOGAN)
    check("23:14:45, the essence gone and the plate in its own hue: off, for the essence", not r["ok"]
          and "Arcane Essence" in r["why"] and r["charges"] == 0, r)
    r = aspects.armor_check(on, logan(2207), LOGAN)
    check("essence loaded, the armor not activated: off, for the hue", not r["ok"] and "1782" in r["why"], r)
    r = aspects.armor_check(on, logan(1782), LOGAN)
    check("23:18:01, activated: on (the mask's own hue doesn't count against it)", r["ok"] and r["aspect"] == "Command"
          and len(r["aspected"]) == 5 and r["plain"] == ["helmet"], r)
    r = aspects.armor_check(on, {"items": {}}, LOGAN)
    check("no armor worn: off", not r["ok"] and r["why"] == "no armor worn", r)


def test_locked_section():
    print("== a section showing a locked aspect (Logan, live 2026-11-15 19:36) ==")
    m = parse("logan_locked_weapon")
    w, sb, arm = (m["sections"].get(k) or {} for k in aspects.SECTIONS)
    check("the weapon section on Artisan, locked: no Activate (its button 8 unlocks)",
          w.get("aspect") == "Artisan" and w.get("tier") == 0 and w["locked"] and w["activate"] is None, w)
    check("the spellbook section stays the spellbook's", sb.get("aspect") == "Madness" and sb["activate"] == 13
          and not sb["locked"], sb)
    check("the armor section is found: Command Tier 14, Activate 17", arm.get("aspect") == "Command"
          and arm.get("tier") == 14 and arm.get("hue") == 1782 and arm.get("activate") == 17, arm)
    r = aspects.armor_check(m, logan(1782), LOGAN)
    check("19:33:33's refusal ('the menu shows no armor aspect') gone: on", r["ok"] and r["aspect"] == "Command", r)


if __name__ == "__main__":
    test_gump()
    test_lines()
    test_upgrade()
    test_tome()
    test_flow()
    test_suit()
    test_armor_check()
    test_locked_section()
    print("FAILED: " + ", ".join(FAILURES) if FAILURES else "ALL PASS")
    sys.exit(1 if FAILURES else 0)
