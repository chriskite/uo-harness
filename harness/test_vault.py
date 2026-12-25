"""Tests for harness/vault.py: the magic item vault's gump exactly as the server sent it (capture
logs/session_20261213_125400, the user's withdrawal 12:56:22-27 and the reopen 13:43:36; harness/testdata/
vault_gumps.json), parsed and driven by a fake vault that answers each press with the next captured gump.

Run: python harness/test_vault.py"""
import json
import os
import re
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

import vault  # noqa: E402

FAILURES = []
with open(os.path.join(HERE, "testdata", "vault_gumps.json"), encoding="utf-8") as f:
    G = json.load(f)
ME, PACK, VAULT = 0x00104A60, 0x445E9F92, 0x6264CB96
DRUM = 0x4329999C               # 'supremely melodious drums', live 12:56:27.2


def check(name, cond, detail=""):
    print(f"  {'PASS' if cond else 'FAIL'} {name}" + (f" {detail}" if detail and not cond else ""))
    if not cond:
        FAILURES.append(name)


def parse(key):
    return vault.parse(G[key]["layout"], G[key]["lines"])


def without_rows(key):
    """The gump with its stock rows taken out: a vault with no item of the filters left."""
    g = dict(G[key])
    g["layout"] = re.sub(r"\{ (tilepic|tilepichue) 7\d\d [^}]*\}|\{ button 790 [^}]*\}|\{ text 826 [^}]*\}", "",
                         g["layout"])
    return g


def test_parse():
    print("== the vault's gump, as captured ==")
    m = parse("open")
    check("page 1: categories 100-109, 100 selected (gumppic 2146), no instruments, next page 4 only",
          [c["button"] for c in m["categories"]] == list(range(100, 110)) and m["categories"][0]["selected"]
          and m["categories"][0]["icon_kind"] == "gump" and m["categories"][1]["icon"] == 0x13B1
          and vault._instruments(m) is None and (m["prev"], m["next"]) == (None, 4), m["categories"][:2])
    check("page 1: the weapon filters, Slayer Group's 25 options under the other columns' x",
          [(f["header"], len(f["options"])) for f in m["filters"]]
          == [("Damage", 6), ("Slayer Group", 25), ("Accuracy", 6), ("Durability", 6), ("Slayer Level", 4)],
          [(f["header"], len(f["options"])) for f in m["filters"]])
    m = parse("page2")
    cat = vault._instruments(m)
    check("page 2: the lute icon 0x0EB3 on button 100, not selected; previous page 3 only",
          cat is not None and cat["button"] == 100 and not cat["selected"] and (m["prev"], m["next"]) == (3, None), cat)
    m = parse("instruments")
    art = next(f for f in m["filters"] if f["header"] == "Artistry")
    check("instruments: Artistry 1000-1005 Regular..Supremely, none selected",
          [(o["button"], o["text"]) for o in art["options"]] == [
              (1000, "Regular"), (1001, "Melodious"), (1002, "Surpassingly"), (1003, "Eminently"),
              (1004, "Exceedingly"), (1005, "Supremely")] and not any(o["selected"] for o in art["options"]), art)
    check("instruments: the whole stock, rows 300-307 by tilepic with hues and counts, more rows (6)",
          [(r["button"], r["graphic"], r["hue"], r["count"]) for r in m["rows"]] == [
              (300, 0x2805, None, 3), (301, 0x0E9C, None, 6), (302, 0x0EB2, None, 1), (303, 0x0EB3, None, 3),
              (304, 0x0E9E, None, 1), (305, 0x4E26, 1882, 6), (306, 0x4E28, 1846, 6), (307, 0x4E2A, 2419, 4)]
          and m["more"] == 6, m["rows"])
    m = parse("supremely")
    art = next(f for f in m["filters"] if f["header"] == "Artistry")
    check("after 1005: Supremely selected (drawn 2154), the flute, drum and vielle x1, no more rows",
          [o["text"] for o in art["options"] if o["selected"]] == ["Supremely"]
          and [(r["button"], r["graphic"], r["count"]) for r in m["rows"]] == [
              (300, 0x2805, 1), (301, 0x0E9C, 1), (302, 0x4E30, 1)] and m["more"] is None, m["rows"])
    m = parse("reopen")
    check("reopened: instruments and Supremely remembered, the flute and the vielle left",
          vault._instruments(m)["selected"] and [r["graphic"] for r in m["rows"]] == [0x2805, 0x4E30])


class Human:
    def wait(self, kind):
        pass


class Vault:
    """The vault's server side, replaying the captured gumps: the double-click opens `first`; 4/3 the category
    pages, 100 on page 2 the instruments, 1005 the Supremely filter, a row press withdraws one item of its graphic into
    the backpack root (unless `dry`) and answers with `after_row`, 0 closes."""

    def __init__(self, first="open", after_row="withdrawn", dry=False, vault_at=(3576, 3249), pages=None):
        self.cur, self.after_row, self.dry = first, after_row, dry
        self.pages = pages or {("open", 4): "page2", ("page2", 3): "open", ("page2", 100): "instruments",
                               ("instruments", 1005): "supremely"}
        self.queue, self.sent, self.n = [], [], 0
        self.items = {f"0x{PACK:08X}": {"graphic": 0x0E75, "layer": 0x15, "container": f"0x{ME:08X}"},
                      f"0x{VAULT:08X}": {"graphic": 0xE0AF, "name": "a magic item vault", "x": vault_at[0],
                                         "y": vault_at[1], "z": 6}}

    def gump(self, key):
        g = G[key] if isinstance(key, str) else key
        self.n += 1
        self.queue.append({"ev": "gump_open", "serial": 0x00574000 + self.n, "gump_id": vault.VAULT_GUMP,
                           "layout": g["layout"], "lines": g["lines"]})

    def send(self, pkt):
        if pkt[0] == 0x06:
            self.sent.append("dclick")
            self.gump(self.cur)
            return
        button = int.from_bytes(pkt[11:15], "big")
        self.sent.append(button)
        if button == 0:
            return
        if 300 <= button < 400:
            g = self.cur if isinstance(self.cur, dict) else G[self.cur]
            row = next(r for r in vault.parse(g["layout"], g["lines"])["rows"] if r["button"] == button)
            if not self.dry:
                self.items[f"0x{DRUM:08X}"] = {"graphic": row["graphic"], "container": f"0x{PACK:08X}",
                                               "name": "supremely melodious drums"}
                self.queue.append({"ev": "item_seen", "serial": DRUM, "graphic": row["graphic"], "container": PACK})
            self.cur = self.after_row
        else:
            if isinstance(self.cur, str):        # a page given whole stays: another filter shows no rows either
                self.cur = self.pages.get((self.cur, button), self.cur)
        self.gump(self.cur)

    def poll(self):
        evs, self.queue = self.queue, []
        return {"movement": {"self_serial": ME, "pos": [3575, 3251, 6]}, "world": {"items": self.items}}, evs


def test_withdraw():
    print("== withdrawing, as the user did it ==")
    s = Vault()
    got = vault.withdraw_instrument(s, Human(), VAULT, want=(0x0E9C,))
    check("from page 1: next page (4), instruments (100), Supremely (1005), the drum's row (301), close (0): the "
          "user's presses", s.sent == ["dclick", 4, 100, 1005, 301, 0], s.sent)
    check("...the new item's serial", got == DRUM, hex(got or 0))
    s = Vault()
    got = vault.withdraw_instrument(s, Human())
    check("any instrument: the first row whose graphic is one (the flute, 300)", s.sent[-2:] == [300, 0], s.sent)
    s = Vault(first="reopen")
    vault.withdraw_instrument(s, Human(), want=(0x4E30,))
    check("reopened on instruments + Supremely: neither pressed again, the vielle's row picked by its graphic (301 "
          "now, 302 before the drum went)", s.sent == ["dclick", 301, 0], s.sent)
    s = Vault(first="supremely")
    vault.withdraw_instrument(s, Human(), want=(0x4E30,))
    check("the selected filter isn't pressed again; the row by graphic, not position (302)",
          s.sent == ["dclick", 302, 0], s.sent)
    s = Vault(first="instruments")
    vault.withdraw_instrument(s, Human(), want=(0x0E9C,))
    check("on instruments with no filter: Supremely (1005) pressed, then the row", s.sent == ["dclick", 1005, 301, 0],
          s.sent)
    empty = without_rows("reopen")
    s = Vault(first="empty")
    G["empty"] = empty
    s.pages[("empty", 1004)] = "supremely"      # the Exceedingly filter's stock: the captured rows stand in for it
    try:
        got = vault.withdraw_instrument(s, Human(), want=(0x0E9C,))
    finally:
        del G["empty"]
    check("Supremely out (user 2026-12-19): Exceedingly (1004) pressed, its drum row (301), closed",
          s.sent == ["dclick", 1004, 301, 0] and got == DRUM, f"{s.sent} {got}")


def test_errors():
    print("== no vault, none left, nothing arrived ==")
    s = Vault(first=without_rows("reopen"))
    try:
        vault.withdraw_instrument(s, Human())
        check("no supremely or exceedingly instrument left: VaultError", False)
    except vault.VaultError as e:
        check("no supremely or exceedingly instrument left: VaultError naming both, Exceedingly (1004) tried, no row "
              "pressed, closed", "no supremely or exceedingly melodious instrument left" in str(e)
              and s.sent == ["dclick", 1004, 0], f"{e} {s.sent}")
    s = Vault(first=without_rows("reopen"))
    try:
        vault.withdraw_instrument(s, Human(), tiers=("Supremely",))
        check("Supremely only, none left: VaultError", False)
    except vault.VaultError as e:
        check("Supremely only, none left: VaultError, Exceedingly never pressed",
              "no supremely melodious instrument left" in str(e) and s.sent == ["dclick", 0], f"{e} {s.sent}")
    s = Vault(first="reopen")
    try:
        vault.withdraw_instrument(s, Human(), want=(0x0E9C,))
        check("no drum among the rows: VaultError", False)
    except vault.VaultError as e:
        check("the drum gone (the flute and vielle only), Exceedingly (1004) tried: VaultError listing what is there",
              "0x2805 x1" in str(e) and "0x4E30 x1" in str(e) and s.sent == ["dclick", 1004, 0], f"{e} {s.sent}")
    s = Vault(vault_at=(3590, 3249))
    try:
        vault.withdraw_instrument(s, Human(), VAULT)
        check("a vault out of reach: VaultError", False)
    except vault.VaultError as e:
        check("a vault beyond 2 tiles: VaultError, nothing sent", "beyond 2 tiles" in str(e) and not s.sent, str(e))
    s = Vault()
    del s.items[f"0x{VAULT:08X}"]
    try:
        vault.withdraw_instrument(s, Human())
        check("no vault in view: VaultError", False)
    except vault.VaultError as e:
        check("no vault in view: VaultError, nothing sent", "no magic item vault in view" in str(e) and not s.sent)
    vault.ARRIVE_S, arrive = 0.2, vault.ARRIVE_S
    try:
        s = Vault(first="supremely", dry=True)
        try:
            vault.withdraw_instrument(s, Human())
            check("nothing arrived: VaultError", False)
        except vault.VaultError as e:
            check("the row pressed but nothing in the pack: VaultError, closed", "nothing arrived" in str(e)
                  and s.sent == ["dclick", 300, 0], f"{e} {s.sent}")
    finally:
        vault.ARRIVE_S = arrive


if __name__ == "__main__":
    test_parse()
    test_withdraw()
    test_errors()
    print(f"\n{len(FAILURES)} failure(s)" + (f": {FAILURES}" if FAILURES else ""))
    sys.exit(1 if FAILURES else 0)
