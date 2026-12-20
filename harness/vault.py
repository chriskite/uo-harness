"""The magic item vault (docs/NOTES.md "The magic item vault"; capture logs/session_20261213_125400, the user's hand
re-gear 12:56:22-12:56:30): a house item whose double-click opens gump 0x37F0A42A, never a container.

The gump (878 x 624): the bottom row holds category buttons 100-109, each with its icon (a tilepic or gumppic) just
left of it, and page arrows 3 (previous, 9909) and 4 (next, 9903); the instruments category is the one with the lute
icon 0x0EB3 (page 2 after one press of 4, live). The left side holds the category's filter columns: a header button
(art 2118) with its title ("Artistry" for instruments) and option buttons (art 9721) each with its text; the selected
option is drawn 2154 and its text hue 63. The right column lists the vault's stock that matches the category and
filters, one row per item kind: a tilepic (graphic, optional hue), a button 300+row (2151) and a text with the count;
a down arrow 6 (9906) when more rows follow. One press of a row's button moves one item of that kind into the backpack
root (0x25, live 12:56:27.2: the supremely melodious drums); every press answers with a fresh gump (new serial). The
vault remembers the last category and filter (reopened at 13:43:36.1 on instruments with Supremely selected).

Row ids are positional: a row is picked by its tilepic graphic, never by a fixed id. A selected filter option is never
pressed again: whether a second press clears it is unknown (never seen live).

The flow runs over an IO like aspects.py's and shelf.py's (`send(pkt)` raises on a proxy refusal; `poll()` ->
(state, world events since the last poll)) and a humanize.Human for the pauses.
"""
from __future__ import annotations

import re
import time

import actions
import combat
from tamer import INSTRUMENT_GRAPHICS

VAULT_GUMP = 0x37F0A42A
VAULT_NAME = "magic item vault"         # its 0xFF sub 0x15 name, "a magic item vault" (capture 20261014_221341)
VAULT_GRAPHIC = 0xE0AF                  # the house's vault 0x6264CB96 (3576, 3249), capture 20261213_125400
INSTRUMENTS_ICON = 0x0EB3               # the lute icon of the instruments category (page 2, live)
# The "Artistry" filter's options tried in order: supremely melodious instruments, then exceedingly (user 2026-12-19
# 18:00, the 17:53 death's corpse lost with the vault out of Supremely: "in the future just grab an 'extremely melodious'
# instrument from the magic item vault"; the vault's tiers are Exceedingly +20 and Supremely +25, know #13809)
TIERS = ("Supremely", "Exceedingly")
TIER_COLUMN = "Artistry"
RANGE = 2                               # tiles: the user opened it from the landing, 2 off (live)
CATEGORY_IDS = range(100, 110)
ROW_BASE = 300
SELECTED_ART = 2154                     # a selected category or filter option (its unselected art is 9721)
HEADER_ART = 2118                       # a filter column's header button
PREV_ART, NEXT_ART, MORE_ART = 9909, 9903, 9906
BOTTOM_Y = 560                          # the category row and its arrows sit below this
ROWS_X = 700                            # the stock rows' buttons sit right of this
WAIT_S = 4.0                            # a press -> the next gump (~0.1 s live)
ARRIVE_S = 4.0                          # a row's press -> the item in the backpack (same packet burst live)
MAX_PAGES = 8                           # category page arrows pressed while looking for the instruments
MAX_MORE = 5                            # "more rows" presses while looking for a wanted row (never pressed live)
_TOKEN = re.compile(r"\{([^}]*)\}")


class VaultError(Exception):
    """The vault flow couldn't be done (the message says why)."""


def _id(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def _tokens(layout: str):
    for t in _TOKEN.findall(layout or ""):
        f = t.split()
        if f:
            yield f[0].lower(), f


def parse(layout: str, lines) -> dict:
    """{categories: [{button, icon, icon_kind ("tile"|"gump"), hue, selected}], prev, next, filters: [{header, button,
    options: [{button, text, selected}]}], rows: [{button, graphic, hue, count}], more} from the vault's gump: every
    button with its gumppic/tilepic/text neighbours (module docstring)."""
    lines = list(lines or [])
    buttons, texts, pics = [], [], []
    for kind, f in _tokens(layout):
        try:
            if kind == "button" and len(f) >= 8:
                buttons.append({"x": int(f[1]), "y": int(f[2]), "art": int(f[3]), "id": int(f[7])})
            elif kind == "text" and len(f) >= 5:
                i = int(f[4])
                texts.append({"x": int(f[1]), "y": int(f[2]), "hue": int(f[3]),
                              "text": lines[i].strip() if i < len(lines) else ""})
            elif kind in ("tilepic", "tilepichue") and len(f) >= 4:
                pics.append({"x": int(f[1]), "y": int(f[2]), "graphic": int(f[3]), "kind": "tile",
                             "hue": int(f[4]) if kind == "tilepichue" and len(f) >= 5 else None})
            elif kind == "gumppic" and len(f) >= 4:
                pics.append({"x": int(f[1]), "y": int(f[2]), "graphic": int(f[3]), "kind": "gump", "hue": None})
        except ValueError:
            continue

    def label(b, dx=60, dy=8):
        near = [t for t in texts if 0 < t["x"] - b["x"] <= dx and abs(t["y"] - b["y"]) <= dy]
        return min(near, key=lambda t: t["x"] - b["x"]) if near else None

    out = {"categories": [], "prev": None, "next": None, "filters": [], "rows": [], "more": None}
    for b in buttons:
        if b["id"] in CATEGORY_IDS and b["y"] >= BOTTOM_Y:
            icons = [p for p in pics if 0 < b["x"] - p["x"] <= 50 and -8 <= p["y"] - b["y"] <= 12]
            icon = max(icons, key=lambda p: p["x"]) if icons else None
            out["categories"].append({"button": b["id"], "icon": icon and icon["graphic"],
                                      "icon_kind": icon and icon["kind"], "hue": icon and icon["hue"],
                                      "selected": b["art"] == SELECTED_ART})
        elif b["art"] == PREV_ART:
            out["prev"] = b["id"]
        elif b["art"] == NEXT_ART:
            out["next"] = b["id"]
        elif b["art"] == MORE_ART:
            out["more"] = b["id"]
        elif b["id"] >= ROW_BASE and b["x"] >= ROWS_X and b["y"] < BOTTOM_Y:
            pic = [p for p in pics if p["kind"] == "tile" and 0 < b["x"] - p["x"] <= 70 and abs(p["y"] - b["y"]) <= 12]
            pic = min(pic, key=lambda p: abs(p["y"] - b["y"])) if pic else None
            t = label(b)
            out["rows"].append({"button": b["id"], "graphic": pic and pic["graphic"], "hue": pic and pic["hue"],
                                "count": int(t["text"]) if t and t["text"].isdigit() else None})
    headers = sorted((b for b in buttons if b["art"] == HEADER_ART and b["y"] < BOTTOM_Y),
                     key=lambda b: (b["x"], b["y"]))
    for h in headers:
        t = label(h)
        out["filters"].append({"header": t["text"] if t else None, "button": h["id"], "x": h["x"], "y": h["y"],
                               "options": []})
    for b in buttons:
        if b["art"] in (HEADER_ART, PREV_ART, NEXT_ART, MORE_ART) or b["y"] >= BOTTOM_Y or b["x"] >= ROWS_X \
                or b["id"] in CATEGORY_IDS or b["id"] < 1000:
            continue
        # the column whose header is the lowest one above the option at or left of its x (the Slayer Group's options
        # run on under the other columns, live: 1408-1424 at x 222-556 below their headers)
        col = [f for f in out["filters"] if f["x"] - b["x"] <= 10 and f["y"] < b["y"]]
        if not col:
            continue
        f = max(col, key=lambda f: (f["y"], f["x"]))
        t = label(b, dx=50)
        f["options"].append({"button": b["id"], "text": t["text"] if t else None,
                             "selected": b["art"] == SELECTED_ART})
    for f in out["filters"]:
        del f["x"], f["y"]
    out["rows"].sort(key=lambda r: r["button"])
    return out


def find_vault(state: dict) -> tuple[int, dict] | None:
    """(serial, item) of the magic item vault on the ground in view (its name, else its graphic), nearest first."""
    pos = state["movement"].get("pos")
    found = []
    for key, it in (state["world"].get("items") or {}).items():
        if it.get("container") is not None or it.get("x") is None:
            continue
        if VAULT_NAME in (it.get("name") or "").lower() or it.get("graphic") == VAULT_GRAPHIC:
            d = max(abs(it["x"] - pos[0]), abs(it["y"] - pos[1])) if pos else 99
            found.append((d, _id(key), it))
    return min(found, key=lambda t: t[0])[1:] if found else None


def _pack_root(state: dict) -> set[int]:
    items = state["world"].get("items") or {}
    pack = combat.backpack(items, state["movement"].get("self_serial"))
    return {_id(k) for k, it in items.items() if pack is not None and it.get("container") is not None
            and _id(it["container"]) == pack and it.get("layer") is None}


class _Vault:
    """One visit to the vault's gump over the IO: the open gump, what the server said."""

    def __init__(self, io, human):
        self.io, self.human, self.g, self.texts = io, human, None, []

    def send(self, pkt, until, timeout: float = WAIT_S) -> list:
        self.io.poll()
        self.io.send(pkt)
        end, got = time.monotonic() + timeout, []
        while True:
            st, new = self.io.poll()
            got += new
            if until(st, got) or time.monotonic() > end:
                break
            time.sleep(0.05)
        self.texts += [e.get("text") for e in got if e.get("ev") == "speech_heard" and e.get("text")]
        g = next((e for e in reversed(got) if _is_vault(e)), None)
        if g is not None:
            self.g = g
        return got

    def menu(self) -> dict:
        return parse(self.g.get("layout"), self.g.get("lines"))

    def press(self, button: int, until=None, timeout: float = WAIT_S) -> dict | None:
        g, self.g = self.g, None
        self.human.wait("menu")
        self.send(actions.gump_reply(_id(g["serial"]), VAULT_GUMP, button, g.get("layout") or "",
                                     g.get("lines") or []), until or (lambda st, evs: any(map(_is_vault, evs))),
                  timeout)
        return self.menu() if self.g is not None else None

    def close(self):
        if self.g is not None:
            g, self.g = self.g, None
            self.human.wait("read")
            self.io.send(actions.gump_reply(_id(g["serial"]), VAULT_GUMP, 0, g.get("layout") or "",
                                            g.get("lines") or []))


def _is_vault(e) -> bool:
    return e.get("ev") == "gump_open" and e.get("gump_id") is not None and _id(e["gump_id"]) == VAULT_GUMP


def _instruments(menu: dict) -> dict | None:
    return next((c for c in menu["categories"] if c["icon_kind"] == "tile" and c["icon"] == INSTRUMENTS_ICON), None)


def withdraw_instrument(io, human, vault: int | None = None, *, want=INSTRUMENT_GRAPHICS, tiers=TIERS,
                        log=None) -> int:
    """One instrument of the first of `tiers` (the "Artistry" filter's options, "Supremely" then "Exceedingly") with a
    wanted row out of the vault into the backpack root, like the user (capture 20261213_125400 12:56:22-27): double-click
    the vault (`vault`, else the vault in view), the category page arrows until the instruments category (the lute icon)
    shows, that category unless it is the selected one, the tier unless it is the selected option, the first stock row
    whose graphic is in `want` (the more-rows arrow while none shows); none: the next tier the same way; then the close
    (0). -> the new item's serial. VaultError: no vault within RANGE, no instruments category, no such tier, no wanted
    row left in any tier (the vault is out of them), or nothing arrived. [INFERENCE: whether a second option press
    adds to the filter or replaces it; either way a tier pressed after an empty one shows its rows]"""
    say = log or (lambda m: None)
    st, _ = io.poll()
    if vault is None:
        found = find_vault(st)
        if found is None:
            raise VaultError("no magic item vault in view")
        vault, it = found
    else:
        it = (st["world"].get("items") or {}).get(f"0x{vault:08X}")
        if it is None or it.get("x") is None:
            raise VaultError(f"the magic item vault 0x{vault:08X} isn't in view")
    pos = st["movement"].get("pos")
    if pos and max(abs(it["x"] - pos[0]), abs(it["y"] - pos[1])) > RANGE:
        raise VaultError(f"the magic item vault 0x{vault:08X} at ({it['x']}, {it['y']}) is beyond {RANGE} tiles "
                         f"of {tuple(pos[:2])}: stand on the home landing tile")
    v = _Vault(io, human)
    try:
        human.wait("use")
        v.send(actions.dclick(vault), lambda s, evs: any(map(_is_vault, evs)))
        if v.g is None:
            raise VaultError(f"the magic item vault 0x{vault:08X} didn't open within {WAIT_S:g} s")
        menu = v.menu()
        way = "next"                    # forward first; at the last page back the other way
        for _ in range(MAX_PAGES):
            if _instruments(menu) is not None:
                break
            if menu[way] is None and way == "next":
                way = "prev"
            if menu[way] is None:
                break
            menu = v.press(menu[way])
            if menu is None:
                raise VaultError("the vault's gump didn't come back after a page arrow")
        cat = _instruments(menu)
        if cat is None:
            raise VaultError(f"no instruments category (icon 0x{INSTRUMENTS_ICON:04X}) on the vault's pages")
        if not cat["selected"]:
            say(f"vault: the instruments category ({cat['button']})")
            menu = v.press(cat["button"])
            if menu is None:
                raise VaultError("the vault's gump didn't come back after the instruments category")
        wanted, row, shown = set(want), None, []
        for tier in tiers:
            col = next((f for f in menu["filters"] if (f["header"] or "").lower() == TIER_COLUMN.lower()), None)
            opt = next((o for o in (col or {}).get("options") or [] if (o["text"] or "").lower() == tier.lower()),
                       None)
            if opt is None:
                raise VaultError(f"the instruments category shows no {TIER_COLUMN} option {tier!r}")
            if not opt["selected"]:
                say(f"vault: the {TIER_COLUMN} filter {tier} ({opt['button']})")
                menu = v.press(opt["button"])
                if menu is None:
                    raise VaultError(f"the vault's gump didn't come back after the {tier} filter")
            for _ in range(MAX_MORE + 1):
                row = next((r for r in menu["rows"] if r["graphic"] in wanted), None)
                if row is not None or menu["more"] is None:
                    break
                menu = v.press(menu["more"])
                if menu is None:
                    raise VaultError("the vault's gump didn't come back after the more-rows arrow")
            if row is not None:
                break
            shown.append(f"{tier}: " + (", ".join(f"0x{r['graphic']:04X} x{r['count']}" for r in menu["rows"]
                                                  if r["graphic"]) or "none"))
            say(f"vault: no {tier.lower()} melodious instrument left")
        if row is None:
            names = " or ".join(t.lower() for t in tiers)
            raise VaultError(f"no {names} melodious instrument left in the vault (its rows: {'; '.join(shown)})")
        st, _ = io.poll()
        before = _pack_root(st)
        arrived = []

        def landed(s, evs):
            arrived[:] = [x for x in _pack_root(s) - before
                          if ((s["world"].get("items") or {}).get(f"0x{x:08X}") or {}).get("graphic") == row["graphic"]]
            return bool(arrived)
        say(f"vault: withdrawing graphic 0x{row['graphic']:04X} (row {row['button']}, {row['count']} in the vault)")
        v.press(row["button"], until=landed, timeout=ARRIVE_S)
        if not arrived:
            raise VaultError(f"nothing arrived in the backpack within {ARRIVE_S:g} s of the vault row {row['button']} "
                             f"(graphic 0x{row['graphic']:04X})" + (f": {v.texts}" if v.texts else ""))
        return arrived[0]
    finally:
        v.close()
