"""Recall to the default rune of a runebook or rune tome: the escape a job runs
when a red shows up (docs/PLAN.md "Red sighting: recall at once").

The flows are the ones the Outlands server offers to a player who double-clicks
the book (captured live 2026-10-02 on the Test Shard; docs/NOTES.md "Runebook and
rune tome gumps"):

  runebook  gump 0x5C7DB029. Entry i: 2+6i recall with a charge, 3+6i drop the
            rune, 4+6i set default, 5+6i cast Recall, 6+6i cast Gate. The default
            entry shows art 2360 (others 2361). "Charges: " is followed by the
            count. Pages 2.. show two entries each: name and two sextant lines
            (runebook_entries -> tiles; the text list is interned, so texts
            are tied to entries by layout position).
  runetome  gump 0x09F5976B. Main page row i: 100+i recall with a charge (no
            charge: "That rune tome is out of recall charges."), 200+i the rune's
            detail page. The default row's name is drawn in hue 63 (others 2655).
            The recall charges are the text right of the recall icon (art 2271).
            The detail page shows runes in pairs, each with a recall-spell icon
            button (art 2271): left column = even rune, right = odd.

Charges first (no mana, no reagents), else the spell. No pause is added before
the press (user decision 2026-10-02): the reaction is the book's round trip.
The server holds you still while casting, so nothing else is sent until the
result: arrival (a jump of the own position), or a failure message.

A recall is a 2.0 s cast whether it spends a charge or reagents, and a hit can
disturb it. After a disturbed cast the server refuses the next one ("not yet
recovered") for max(0.2, 1 - sqrt(elapsed / 2.0)) s, elapsed being how far
the cast had got (30 of 30 live retries fit; docs/research/SPELL_INTERRUPTS.md),
so escape() waits exactly that long and keeps recasting until it lands, the
character dies, or ESCAPE_BUDGET_S runs out.

The IO object hides who talks to the proxy: `send(pkt)` raises RecallError when
the proxy refuses; `poll()` returns (full state, world events since the last
poll). LinkIO wraps a runner's agent_link.Link; ctl has its own.
"""

from __future__ import annotations

import json
import math
import os
import re
import time

import actions
import aggro
import combat
import uomap
from agent_link import Deadline, cheb, serial_of

RUNEBOOK_GUMP = 0x5C7DB029
RUNETOME_GUMP = 0x09F5976B
RUNEBOOK_DEFAULT_ART = 2360       # set-default button on the default entry (others 2361)
RUNETOME_DEFAULT_HUE = 63         # the default rune's name on the tome's main page (others 2655)
RECALL_ICON_ART = 2271            # recall-spell icon (both books)
LAYER_BACKPACK = 0x15
RECALL = combat.spell_id("recall")
RECALL_MANA = combat.spell_mana(RECALL)   # 4th circle: 11; TestWorth spent 10 live
GUMP_WAIT_S = 2.0                 # double-click -> the book's gump (48 ms live)
ARRIVE_WAIT_S = 5.0               # press -> arrival (2.05-2.09 s live)
LATE_ARRIVAL_S = 10.0             # after our power words, how long an arrival may still come (5.18 s seen live)
JUMP_TILES = 2                    # an own-position change this large while frozen = arrived
RECLICK_S = 0.6                   # no gump this long after a double-click: click once more...
OPEN_CLICKS = 3                   # ...up to this many clicks in all (_open)
RECALL_CAST_S = 2.0               # power words -> arrival 1.95-2.09 s (34 live recalls)
ESCAPE_BUDGET_S = 20.0            # escape(): recast until this long after the first press
RECOVERY_MARGIN_S = 0.05          # on top of the computed disturb recovery
NOT_RECOVERED_WAIT_S = 0.25       # after a "not yet recovered" refusal
FROZEN_WAIT_S = 0.5               # after "You cannot cast a spell while frozen." / already casting
CAST_RECOVERY_S = 0.2             # Outlands' recovery after a finished or fizzled cast (wiki Magery)
RECALL_SPELL = 32                 # Magery Recall (ClassicUO SpellsMagery.cs), cast with 0xFF sub 4
SPELL_CURSOR_WAIT_S = 4.0         # cast -> the spell's target cursor
RECHARGE_WAIT_S = 1.0             # a book still recharging, Recall not castable: look again after this
SPELL_METHODS = ("spell", "spell_on_book")   # tries cast by the Recall spell: they spend reagents and mana

# Failure messages (cliloc ids from the local Cliloc.enu, docs/research/TRAVEL_DEATH.md §1.2;
# the tome's text seen live). Any of them ends the attempt.
FAIL_CLILOCS = {
    500641: "disturbed",           # Your concentration is disturbed, thus ruining thy spell.
    502632: "fizzled",             # The spell fizzles.
    502630: "reagents",            # More reagents are needed for this spell.
    502625: "mana",                # Insufficient mana for this spell.
    502644: "not recovered",       # You have not yet recovered from casting a spell.
    502643: "frozen",              # You cannot cast a spell while frozen. (not seen live yet)
    502646: "frozen",              # the same text, a second id
    502645: "already casting",     # You are already casting a spell. (not seen live yet)
    1005564: "heat of battle",     # Wouldst thou flee during the heat of battle??
    502412: "no charges",          # There are no charges left on that item.
    502403: "recharging",          # (RunUO's id for the next line; not seen live)
    502406: "recharging",          # This book needs time to recharge. (live 2026-10-05: the runebook,
                                   # double-clicked again ~1 s after a disturbed charge recall)
    501025: "blocked",             # Something is blocking the location.
    501942: "blocked",             # That location is blocked. (live 2026-10-05: DTF rune "Kaern's Manor",
                                   # after each Kal Ort Por, 4.9 s into the wait)
    501803: "unmarked",            # That rune is not yet marked.
    # RunUO SpellHelper.SendInvalidMessage: recalling from a place that forbids it (Outlands:
    # dungeons away from golden gates) / to one. Not seen live: Outlands words it in a System line instead
    # (FAIL_TEXTS "Magical travel ..."); an unknown text ends as "no arrival".
    501802: "restricted",          # Thy spell doth not appear to work...
    1019004: "restricted",         # You are not allowed to travel there.
}
# Refusals that started no cast: they don't count as an escape attempt.
NOT_CAST = ("not recovered", "frozen", "already casting", "no charges", "recharging")
FAIL_TEXTS = {
    "That rune tome is out of recall charges.": "no charges",
    "Your concentration is disturbed, thus ruining thy spell.": "disturbed",
    "The spell fizzles.": "fizzled",
    "More reagents are needed for this spell.": "reagents",
    "Insufficient mana for this spell.": "mana",
    "You have not yet recovered from casting a spell.": "not recovered",
    "You cannot cast a spell while frozen.": "frozen",
    "You are already casting a spell.": "already casting",
    "Thy spell doth not appear to work...": "restricted",
    "You are not allowed to travel there.": "restricted",
    # live 2026-11-03 14:32:06.87 (mining-20261103-141742-4bc0): a recall at the arrival gate of the teleporter at
    # (3523, 1914), (7338, 1220, -55); before it the run cast six recalls, each read as "no arrival" after 5 s
    "Magical travel is not allowed in this location.": "restricted",
    # live 2026-11-04 21:36:28.11 (hunt-20261104-213625-eb1f, --go-home in Maus 3's mini-boss room at (5242, 587)):
    # 0.05 s after the tome's button, each of four tries, each then read as "no arrival" after 5 s; also 2026-10-17
    # 18:28:35 at (5261, 652)
    "Magical travel from inside a dungeon is only possible near golden moongates.": "restricted",
}


# Dungeons where a recall is only allowed beside a gold moongate (user 2026-10-13: "never near a red one"):
# every simulator scenario's `dungeon` (the Mausoleum's, Tidal Tomb's, the Ossuary's boxes and gold gates), shared with the simulator
# (World.recall_allowed).
_DUNGEONS = None


# every moongate the live captures saw inside a known dungeon (harness/sim/gate_scan.py), by dungeon name
MOONGATES_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "data", "moongates.json")
_CAPTURED = None


def captured_gates(dungeon: str) -> list[dict]:
    """The moongates the live captures saw in `dungeon` (by name; MOONGATES_FILE's records: at, hue, name, graphic,
    level, serials, seen_alive, ...)."""
    global _CAPTURED
    if _CAPTURED is None:
        with open(MOONGATES_FILE, encoding="utf-8") as f:
            _CAPTURED = json.load(f)["dungeons"]
    return _CAPTURED.get(dungeon, [])


def _dungeons() -> list[dict]:
    global _DUNGEONS
    if _DUNGEONS is None:
        _DUNGEONS = []
        for sc in aggro.scenarios():
            if not sc.get("dungeon"):
                continue
            # each with every moongate known in it (dungeon_gates), (x, y) -> sent only to a ghost: its scenario's
            # `gates` (gold, crimson) and `death_gates`, and the captures' (moongates.json; seen_alive false: a death
            # gate); seen alive by any of them: not a ghost's only
            gates = {}
            for g in [*(sc.get("gates") or []), *({**g, "seen_alive": False} for g in sc.get("death_gates") or []),
                      *captured_gates(sc["dungeon"]["name"])]:
                t = tuple(g["at"][:2])
                gates[t] = gates.get(t, True) and not g.get("seen_alive", True)
            _DUNGEONS.append({**sc["dungeon"], "moongates": gates})
    return _DUNGEONS


def in_boxes(pos, boxes) -> bool:
    """pos (x, y, ...) inside one of the inclusive (x0, y0, x1, y1) boxes (a dungeon's `boxes`: its levels' regions)."""
    return any(x0 <= pos[0] <= x1 and y0 <= pos[1] <= y1 for x0, y0, x1, y1 in boxes)


def dungeon_at(pos, facet) -> dict | None:
    """The known dungeon (a scenario's `dungeon`: name, boxes, gold gates) whose boxes hold `pos` on `facet`, or None."""
    for d in _dungeons():
        if d.get("facet", 0) == (facet or 0) and in_boxes(pos, d["boxes"]):
            return d
    return None


def recall_forbidden(pos, facet) -> str | None:
    """Why a recall from `pos` on `facet` breaks the dungeon rule (inside a known dungeon box, farther than
    its recall_r from every gold moongate), or None. The user 2026-10-17: "The runner is also trying to recall
    out of the dungeon for some reason, which is not allowed" (live 18:28:29-45, four tries at (5261, 652))."""
    if pos is None or (d := dungeon_at(pos, facet)) is None:
        return None
    r = d.get("recall_r", 2)
    if not any(cheb(pos[:2], g) <= r for g in d.get("gold_gates", [])):
        return (f"no recall from ({pos[0]}, {pos[1]}): inside {d.get('name', 'a dungeon')}, more than {r} tiles "
                f"from a gold moongate")
    return None


def dungeon_gates(pos, facet, ghost: bool = False) -> list[tuple[int, int]]:
    """Every moongate known in the dungeon `pos` stands in, any hue and level (its scenario's `gates` and the captures',
    _dungeons): the gold ones, each level's crimson ones and, for a `ghost`, the death gates the server sends only to
    the dead; [] outside every known dungeon."""
    d = dungeon_at(pos, facet) if pos is not None else None
    return [t for t, only_ghost in d["moongates"].items() if ghost or not only_ghost] if d is not None else []


def gold_gates(pos, facet) -> tuple[list[tuple[int, int]], int]:
    """The gold moongates of the known dungeon `pos` stands in and the radius a recall is allowed within of one
    (recall_forbidden's rule); ([], 0) outside every known dungeon."""
    if pos is None or (d := dungeon_at(pos, facet)) is None:
        return [], 0
    return [tuple(g) for g in d.get("gold_gates", [])], d.get("recall_r", 2)


class RecallError(Exception):
    """The escape can't be tried (no book, no default, refused by the proxy)."""


class BookRecharging(RecallError):
    """The book won't open yet: "This book needs time to recharge." (a use moments before)."""


def book_kind(world: dict, serial: int) -> str | None:
    """'runebook' or 'runetome' by the item's tiledata name, else None."""
    ent = world["items"].get(f"0x{serial:08X}") or {}
    if ent.get("graphic") is None:
        return None
    name = (uomap.tiledata().item(serial_of(ent["graphic"])).name or "").lower().replace(" ", "")
    return name if name in ("runebook", "runetome") else None


def backpack(world: dict, me: int) -> int | None:
    for key, it in world["items"].items():
        if it.get("layer") == LAYER_BACKPACK and it.get("container") is not None \
                and serial_of(it["container"]) == me:
            return serial_of(key)
    return None


def in_pack(world: dict, serial: int, pack: int) -> bool:
    """`serial` sits in the backpack at any bag depth."""
    items, seen = world["items"], set()
    ent = items.get(f"0x{serial:08X}")
    while ent is not None and ent.get("container") is not None:
        parent = serial_of(ent["container"])
        if parent == pack:
            return True
        if parent in seen:
            return False
        seen.add(parent)
        ent = items.get(f"0x{parent:08X}")
    return False


def find_books(world: dict, me: int) -> list[tuple[int, str]]:
    """[(serial, kind)] of the runebooks and rune tomes in the backpack, tomes first
    (more charges), then by serial."""
    pack = backpack(world, me)
    if pack is None:
        return []
    out = []
    for key in world["items"]:
        s = serial_of(key)
        kind = book_kind(world, s)
        if kind and in_pack(world, s, pack):
            out.append((s, kind))
    return sorted(out, key=lambda b: (b[1] != "runetome", b[0]))


def can_cast_recall(world: dict, me: int, mana: int | None) -> bool:
    """Mana for Recall plus its reagents, or a spellstone, in the backpack
    (combat.can_cast). Whether the spellbook holds Recall isn't read: the server
    says so."""
    return combat.can_cast(world, me, RECALL, mana)


# ------------------------------------------------------------ layout parsing
_TOKEN = re.compile(r"\{([^}]*)\}")


def _tokens(layout: str):
    for t in _TOKEN.findall(layout or ""):
        f = t.split()
        if f:
            yield f[0].lower(), f[1:]


def parse_runebook(layout: str, lines) -> dict:
    """{'default': entry index or None, 'charges': int, 'entries': int}."""
    lines = list(lines or [])
    default, ids = None, set()
    for kind, f in _tokens(layout):
        if kind == "button" and len(f) >= 7:
            art, bid = int(f[2]), int(f[6])
            if bid >= 2 and (bid - 2) % 6 == 2 and art == RUNEBOOK_DEFAULT_ART:
                default = (bid - 4) // 6
            if bid >= 2 and (bid - 2) % 6 == 3 and art == RECALL_ICON_ART:
                ids.add((bid - 5) // 6)        # a recall-spell icon = a filled entry
    charges = 0
    if "Charges: " in lines:
        i = lines.index("Charges: ")
        if i + 1 < len(lines) and lines[i + 1].strip().isdigit():
            charges = int(lines[i + 1])
    return {"default": default, "charges": charges, "entries": len(ids)}


# Sextant lines (RunUO Sextant.Format, map 0): longitude across a 5120-tile map and
# latitude across 4096 tiles, both 360 degrees, centred on the Lord British throne
# tile (1323, 1624); east and south are positive, past 180 they wrap to west/north.
# Degrees and minutes are truncated, so a reading's tile is the middle of its minute.
SEXTANT_CENTER = (1323, 1624)
SEXTANT_SIZE = (5120, 4096)
_SEXTANT = re.compile(r"^\s*(\d+)\D*?(\d+)\s*'\s*([NSEW])\s*$", re.I)


def sextant_value(text: str) -> tuple[str, float] | None:
    """("lat"|"lon", signed degrees: south/east positive) of a sextant line like
    "17° 8'N" or "162° 21'W", the minute's middle; None if it isn't one."""
    m = _SEXTANT.match(text or "")
    if not m:
        return None
    deg, mins, hemi = int(m.group(1)), int(m.group(2)), m.group(3).upper()
    v = deg + (mins + 0.5) / 60
    return ("lat" if hemi in "NS" else "lon"), (-v if hemi in "NW" else v)


def sextant_to_tile(lat: str, lon: str) -> tuple[int, int]:
    """The map-0 tile of a latitude and a longitude sextant line: "17° 8'N",
    "162° 21'W" -> (4134, 1429) (Outland Dan's 'DTF Loot Chest' rune, live 2026-10-04)."""
    la, lo = sextant_value(lat), sextant_value(lon)
    if not la or not lo or la[0] != "lat" or lo[0] != "lon":
        raise ValueError(f"not a latitude/longitude pair: {lat!r}, {lon!r}")
    (cx, cy), (w, h) = SEXTANT_CENTER, SEXTANT_SIZE
    return round(cx + lo[1] * w / 360) % w, round(cy + la[1] * h / 360) % h


def tile_to_sextant(x: int, y: int) -> tuple[str, str]:
    """The sextant lines the server shows for a map-0 tile (RunUO Sextant.Format)."""
    (cx, cy), (w, h) = SEXTANT_CENTER, SEXTANT_SIZE
    lon, lat = (x - cx) * 360 / w, (y - cy) * 360 / h
    lon = -180 + lon % 180 if lon > 180 else lon
    lat = -180 + lat % 180 if lat > 180 else lat

    def fmt(v, pos, neg):
        a = abs(v)
        return f"{int(a)}° {int(a % 1 * 60)}'{pos if v >= 0 else neg}"
    return fmt(lat, "S", "N"), fmt(lon, "E", "W")


# Runebook entry name hue -> facet (RunUO RunebookGump.GetMapHue; Ilshenar and Malas share 1102)
RUNEBOOK_MAP_HUES = {81: 0, 10: 1, 1154: 4}


def runebook_entries(layout: str, lines) -> list[dict]:
    """[{i, name, x, y, facet}] of a runebook's filled entries. Pages 2.. hold two
    entries each (left and right column): the entry's button 2+6i (art 2103), its
    name (croppedtext, hue = its facet) and two sextant texts below. The server
    interns the text list (live 2026-10-04: Dan's 11 runes had 21 sextant strings,
    'Shelter Stairs' sharing Khal Draco's longitude line), so every text is tied to
    its entry by where the layout draws it, never by its position in the list. An
    entry without a recall icon (5+6i) is an empty slot."""
    lines = list(lines or [])
    page, cols, texts, filled = 0, {}, [], set()
    for kind, f in _tokens(layout):
        if kind == "page" and f:
            page = int(f[0])
        elif page < 2:
            continue
        elif kind == "button" and len(f) >= 7:
            art, bid = int(f[2]), int(f[6])
            if bid >= 2 and (bid - 2) % 6 == 0 and art == 2103:
                cols[(page, int(f[0]))] = (bid - 2) // 6
            elif bid >= 5 and (bid - 5) % 6 == 0 and art == RECALL_ICON_ART:
                filled.add((bid - 5) // 6)
        elif kind == "croppedtext" and len(f) >= 6:
            texts.append((page, int(f[0]), int(f[1]), "name", int(f[5]), int(f[4])))
        elif kind == "text" and len(f) >= 4:
            texts.append((page, int(f[0]), int(f[1]), "text", int(f[3]), int(f[2])))
    found = {}
    for page, x, y, what, li, hue in texts:
        left = [(cx, i) for (p, cx), i in cols.items() if p == page and cx <= x + 10]
        if not left or li >= len(lines):
            continue
        i = max(left)[1]
        e = found.setdefault(i, {"i": i, "name": None, "x": None, "y": None, "facet": None, "_s": []})
        if what == "name":
            e["name"], e["facet"] = lines[li], RUNEBOOK_MAP_HUES.get(hue)
        else:
            e["_s"].append((y, lines[li]))
    out = []
    for i in sorted(found):
        e = found[i]
        axes = {v[0]: s for _, s in sorted(e.pop("_s")) if (v := sextant_value(s))}
        if i not in filled:
            continue
        if "lat" in axes and "lon" in axes:
            e["x"], e["y"] = sextant_to_tile(axes["lat"], axes["lon"])
        out.append(e)
    return out


def _runetome_row_texts(layout: str) -> dict:
    """{row index: (line index, hue)}: the text on the same line as the row's gem
    button (100 + row), right of it. A full tome draws two columns at the same
    heights, so rows are matched by position, not by height alone."""
    gems, texts = {}, []
    for kind, f in _tokens(layout):
        if kind == "button" and len(f) >= 7 and 100 <= int(f[6]) < 200:
            gems[int(f[6]) - 100] = (int(f[0]), int(f[1]))
        elif kind == "text" and len(f) >= 4:
            texts.append((int(f[0]), int(f[1]), int(f[2]), int(f[3])))
    out = {}
    for row, (bx, by) in gems.items():
        near = [(x - bx, li, hue) for x, y, hue, li in texts if x > bx and abs(y - by) <= 6]
        if near:
            _, li, hue = min(near)
            out[row] = (li, hue)
    return out


def parse_runetome_main(layout: str, lines) -> dict:
    """{'default': row index or None, 'charges': int, 'entries': int} from the
    tome's main page (the one with "Manage Runes")."""
    lines = list(lines or [])
    rows = _runetome_row_texts(layout)
    entries = sum(1 for kind, f in _tokens(layout) if kind == "button" and len(f) >= 7 and 100 <= int(f[6]) < 200)
    default = next((row for row, (li, hue) in sorted(rows.items()) if hue == RUNETOME_DEFAULT_HUE), None)
    texts, icon_x = [], None
    for kind, f in _tokens(layout):
        if kind == "text" and len(f) >= 4:
            texts.append((int(f[0]), int(f[1]), int(f[3])))
        elif kind == "gumppic" and len(f) >= 3 and int(f[2]) == RECALL_ICON_ART:
            icon_x = int(f[0])
    charges = 0
    if icon_x is not None:
        right = [(x, li) for x, y, li in texts if 0 < x - icon_x < 120 and y < 50]
        for _, li in sorted(right):
            m = re.match(r"\s*(\d+)\s*/", lines[li]) if li < len(lines) else None
            if m:
                charges = int(m.group(1))
                break
    return {"default": default, "charges": charges, "entries": entries}


def runetome_rows(layout: str, lines) -> dict:
    """{row index: rune name} from a tome's main page."""
    lines = list(lines or [])
    return {row: lines[li] for row, (li, _) in _runetome_row_texts(layout).items() if li < len(lines)}


def rune_matches(name: str, want: str) -> bool:
    """A tome row named `name` is the wanted rune: the same text (case and outer
    spaces aside: "22A" finds the DTF row "22a", "Blood ele island" its row with a
    trailing space), or a Witcher row "N - Place" for want "N"."""
    n, w = (name or "").strip().lower(), (want or "").strip().lower()
    return n == w or n.startswith(f"{w} - ")


def runetome_cast_button(layout: str, index: int) -> int | None:
    """The tome detail page's Cast Recall button for rune `index` (pairs: even left)."""
    icons = sorted((int(f[0]), int(f[6])) for kind, f in _tokens(layout)
                   if kind == "button" and len(f) >= 7 and int(f[2]) == RECALL_ICON_ART)
    if not icons:
        return None
    col = index % 2
    return icons[col][1] if col < len(icons) else None


def runetome_title(layout: str, lines) -> str | None:
    """The tome's name on its main page: the text top left, above "Manage Runes"
    (live 2026-10-04: "302-327", "Alliance Dockmasters 2")."""
    lines = list(lines or [])
    top = sorted((y, x, li) for kind, f in _tokens(layout) if kind == "text" and len(f) >= 4
                 for x, y, li in [(int(f[0]), int(f[1]), int(f[3]))] if y < 45 and x < 300)
    return lines[top[0][2]] if top and top[0][2] < len(lines) else None


_COORDS = re.compile(r"^\s*\((\d+),\s*(\d+)\)\s*$")


def parse_runetome_detail(layout: str, lines) -> list[dict]:
    """[{col, name, x, y}] of a tome detail page, left column (col 0) first: each
    column's name is the text just above its "(x, y)" line, the nearest one across
    (live 2026-10-04, the DTF guild tomes: name at y 26, tile at y 52; names are
    centred, so a long right-hand name starts ~75 px left of its tile)."""
    lines = list(lines or [])
    texts = [(int(f[0]), int(f[1]), int(f[3])) for kind, f in _tokens(layout) if kind == "text" and len(f) >= 4]
    tiles = sorted((x, y, li) for x, y, li in texts if li < len(lines) and _COORDS.match(lines[li]))
    out = []
    for col, (x, y, li) in enumerate(tiles[:2]):
        above = [(abs(tx - x), tli) for tx, ty, tli in texts if 0 < y - ty <= 40 and tli < len(lines)]
        m = _COORDS.match(lines[li])
        out.append({"col": col, "name": lines[min(above)[1]] if above else None,
                    "x": int(m.group(1)), "y": int(m.group(2))})
    return out


DETAIL_NEXT = 5                   # detail page: the next pair of runes (art 4007, bottom right)


def read_runetome(io, book: int, wait=lambda: time.sleep(0.8)) -> dict:
    """Read a rune tome without recalling: open it, take the main page (title,
    charges, default, row names), then walk its detail pages pair by pair (200 =
    runes 0 and 1, then DETAIL_NEXT) for every rune's tile, and close it. `wait`
    is the pause before each page press (a player reading the page). Works for a
    locked-down library tome within reach. Returns {title, charges, default,
    entries, rows: [{row, name, x, y}]}; a row whose detail page wasn't read (or
    named another rune) keeps x/y None."""
    st, _ = io.poll()
    me = st["movement"]["self_serial"]
    g = _open(io, book, RUNETOME_GUMP, me)
    info = parse_runetome_main(g.get("layout"), g.get("lines"))
    names = runetome_rows(g.get("layout"), g.get("lines"))
    rows = [{"row": i, "name": names.get(i), "x": None, "y": None} for i in range(info["entries"])]
    out = {"title": runetome_title(g.get("layout"), g.get("lines")), **info, "rows": rows}
    if not rows:
        _press(io, g, 0)
        return out
    page, first = g, 0
    wait()
    _press(io, page, 200)
    while True:
        page = _next_gump(io, RUNETOME_GUMP)
        for c in parse_runetome_detail(page.get("layout"), page.get("lines")):
            i = first + c["col"]
            if i < len(rows) and c["name"] == rows[i]["name"]:
                rows[i]["x"], rows[i]["y"] = c["x"], c["y"]
        first += 2
        nxt = DETAIL_NEXT in {int(f[6]) for kind, f in _tokens(page.get("layout")) if kind == "button" and len(f) >= 7}
        if first >= len(rows) or not nxt:
            break
        wait()
        _press(io, page, DETAIL_NEXT)
    wait()
    _press(io, page, 0)
    return out


# ------------------------------------------------------------ the escape
def failure(ev: dict, me: int) -> str | None:
    """The failure an event reports, else None."""
    if ev.get("ev") == "cliloc" and ev.get("cliloc") in FAIL_CLILOCS:
        return FAIL_CLILOCS[ev["cliloc"]]
    if ev.get("ev") == "speech_heard" and ev.get("text") in FAIL_TEXTS:
        return FAIL_TEXTS[ev["text"]]
    return None


class LinkIO:
    """escape IO over a runner's agent_link.Link (Link.act waits out a paused gate)."""

    def __init__(self, link):
        self.link = link
        self.cursor = len(link.events)

    def send(self, pkt: bytes):
        self.link.act(pkt)

    def poll(self):
        st = self.link.state()
        new = self.link.events[self.cursor:]
        self.cursor = len(self.link.events)
        return st, new

    @property
    def save_t0(self):
        """The world save under way (agent_link.Link.save_t0), for Deadline."""
        return self.link.save_t0


def _open(io, book: int, gump_id: int, me: int, timeout: float = GUMP_WAIT_S) -> dict:
    """Double-click the book; the gump_open event of its gump (layout, lines, serial).
    A double-click right after another action is ignored by the server (seen live:
    the escape's click 0.3 s after the readiness check's), so another after each
    RECLICK_S without a gump, OPEN_CLICKS in all, none while a world save is under way.
    Live 2026-11-01 23:20:26-33 (hunt-20261101-222057-09cc): a click went out during a
    3.1 s save, the one more 0.06 s after "World save complete", the server answered the
    queued actions with 500119 "You must wait to perform another action." and no gump;
    with one reclick only the run aborted ("the book's gump ... didn't open").
    "This book needs time to recharge." raises BookRecharging.
    A world save or a server hitch doesn't use up the wait (agent_link.Deadline; the server answers after it):
    live 2026-11-27 23:20:03 (lumber-20261127-231800-2aed) the server went silent for 36 s, three clicks went out
    into the silence, the 2 s wait gave up and the abort's recall home failed; the gump came at 23:20:14."""
    io.poll()
    io.send(actions.dclick(book))
    last, clicks = time.monotonic(), 1
    deadline = Deadline(timeout, getattr(io, "save_t0", None))
    while not deadline.over():
        st, evs = io.poll()
        deadline.see(evs, ((st or {}).get("movement") or {}).get("server_quiet_s"))
        for ev in evs:
            if ev.get("ev") == "gump_open" and serial_of(ev["gump_id"]) == gump_id:
                return ev
            if failure(ev, me) == "recharging":
                raise BookRecharging(f"the book 0x{book:08X} needs time to recharge")
        if clicks < OPEN_CLICKS and not deadline.held and time.monotonic() - last > RECLICK_S:
            io.send(actions.dclick(book))
            last, clicks = time.monotonic(), clicks + 1
        time.sleep(0.03)
    raise RecallError(f"the book's gump 0x{gump_id:08X} didn't open")


def _spell_on_book(io, book: int, me: int, world: dict, not_before: float | None,
                   gate=None) -> tuple[str | None, float | None]:
    """Cast Recall and answer its cursor with the book itself: the spell goes to the book's default
    rune without opening it (live 2026-10-05: Outland Dan, from 16 tiles off, landed on 'DTF Loot
    Chest'; RunUO RecallSpell.OnTarget takes a runebook's Default). The way home while the book is
    recharging. (None, None) once the cursor is answered; else (the failure, seconds into the cast
    when our power words came first): e.g. disturbed before the cursor (live 2026-10-06 16:33, a red's
    Energy Bolt 1.4 s in; it was logged as 'recharging', no cast counted), 'no cursor' when none came."""
    it = world["items"].get(f"0x{book:08X}") or {}
    _ready(not_before, gate)
    io.poll()
    io.send(actions.cast_spell(RECALL_SPELL))
    sent = time.monotonic()
    end, words = sent + SPELL_CURSOR_WAIT_S, None
    while time.monotonic() < end:
        st, evs = io.poll()
        for ev in evs:
            if words is None and ev.get("ev") == "speech_heard" and ev.get("type") == 10 and ev.get("serial") == me:
                words = time.monotonic()
            if why := failure(ev, me):
                return why, None if why in NOT_CAST else round(time.monotonic() - (words or sent), 3)
        cur = st["world"].get("target") or {}
        if cur.get("active") and cur.get("cursor_id") is not None:
            io.send(actions.target_object(cur["cursor_id"], book, it.get("x") or 0, it.get("y") or 0,
                                          it.get("z") or 0, it.get("graphic") or 0, cur.get("cursor_type") or 0))
            return None, None
        time.sleep(0.03)
    return "no cursor", None


def _press(io, g: dict, button: int):
    io.send(actions.gump_reply(serial_of(g["serial"]), serial_of(g["gump_id"]), button,
                               g.get("layout") or "", g.get("lines") or []))


def _next_gump(io, gump_id: int, timeout: float = GUMP_WAIT_S) -> dict:
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        _, evs = io.poll()
        for ev in evs:
            if ev.get("ev") == "gump_open" and serial_of(ev["gump_id"]) == gump_id:
                return ev
        time.sleep(0.03)
    raise RecallError(f"gump 0x{gump_id:08X} didn't come back")


def _hold(not_before: float | None):
    """Sleep until the monotonic time `not_before` (the server's spell recovery)."""
    if not_before is not None and not_before > time.monotonic():
        time.sleep(not_before - time.monotonic())


def _ready(not_before: float | None, gate=None):
    """Right before the press that starts a cast: _hold(not_before), then `gate()` (a caller's
    timing: e.g. the moment a pursuer's shot lands, so the cast fits before its next one)."""
    _hold(not_before)
    if gate is not None:
        gate()


def recall(io, book: int, *, prefer: str = "charge", rune: str | None = None, entry: int | None = None,
           timeout: float = ARRIVE_WAIT_S, not_before: float | None = None, gate=None) -> dict:
    """One recall with `book`: to its default rune, or to the rune named `rune`
    (rune_matches, case-blind: a Witcher number like "286" finds "286 - Midlands
    Ruins 1 (South)"; runebook entries by their runebook_entries name, tome rows by
    their main-page name); the book may be a locked-down library tome within reach.
    The book opens at once; the press that casts waits for `not_before` (the
    monotonic time the server takes a cast again), so a retry loses no round trip.
    `entry` picks the rune by its index instead (runebook entry / tome row, read_book's
    `i`): two runes may share a name. Returns {ok, kind, method, rune, name, from, to,
    elapsed_s, failure, charges, cast_s}; raises RecallError when it can't be tried. `gate`: called
    right before the press that casts (_ready), after the book is open."""
    st, _ = io.poll()
    me = st["movement"]["self_serial"]
    world = st["world"]
    kind = book_kind(world, book)
    if kind is None:
        raise RecallError(f"0x{book:08X} is not a runebook or rune tome")
    mana = (world.get("self") or {}).get("mana")
    start = tuple(st["movement"]["pos"][:2])
    facet = (world.get("self") or {}).get("map")
    if (why := recall_forbidden(start, facet)) is not None:
        raise RecallError(why)
    t0 = time.monotonic()
    name = None
    if kind == "runebook":
        try:
            g = _open(io, book, RUNEBOOK_GUMP, me)
        except BookRecharging:
            return _recharging(io, book, kind, me, world, start, facet, t0, mana, rune, entry, not_before, timeout,
                               gate)
        info = parse_runebook(g.get("layout"), g.get("lines"))
        entries = {e["i"]: e["name"] for e in runebook_entries(g.get("layout"), g.get("lines"))}
        if entry is not None:
            if entry not in entries:
                _press(io, g, 0)
                raise RecallError(f"no entry {entry} in the runebook 0x{book:08X}")
            rune = entry
        elif rune is not None:
            index = next((i for i, n in sorted(entries.items()) if rune_matches(n, rune)), None)
            if index is None:
                _press(io, g, 0)
                raise RecallError(f"no rune {rune!r} in the runebook 0x{book:08X}")
            rune = index
        else:
            rune = info["default"] if info["default"] is not None else (0 if info["entries"] == 1 else None)
            if rune is None:
                _press(io, g, 0)
                raise RecallError("the runebook has no default rune")
        name = entries.get(rune)
        method = "charge" if info["charges"] > 0 and prefer == "charge" else "spell"
        if method == "spell" and not can_cast_recall(world, me, mana) and info["charges"] > 0:
            method = "charge"
        _ready(not_before, gate)
        _press(io, g, 2 + 6 * rune if method == "charge" else 5 + 6 * rune)
    else:
        try:
            g = _open(io, book, RUNETOME_GUMP, me)
        except BookRecharging:
            return _recharging(io, book, kind, me, world, start, facet, t0, mana, rune, entry, not_before, timeout,
                               gate)
        info = parse_runetome_main(g.get("layout"), g.get("lines"))
        rows = runetome_rows(g.get("layout"), g.get("lines"))
        if entry is not None:
            if entry not in rows:
                _press(io, g, 0)
                raise RecallError(f"no row {entry} in the rune tome 0x{book:08X}")
            index = entry
        elif rune is not None:
            index = next((i for i, n in sorted(rows.items()) if rune_matches(n, rune)), None)
            if index is None:
                _press(io, g, 0)
                raise RecallError(f"no rune {rune!r} in the rune tome 0x{book:08X}")
        else:
            index = info["default"] if info["default"] is not None else (0 if info["entries"] == 1 else None)
            if index is None:
                _press(io, g, 0)
                raise RecallError("the rune tome has no default rune")
        rune, name = index, rows.get(index)
        method = "charge" if info["charges"] > 0 and prefer == "charge" else "spell"
        if method == "spell" and not can_cast_recall(world, me, mana) and info["charges"] > 0:
            method = "charge"
        if method == "charge":
            _ready(not_before, gate)
            _press(io, g, 100 + rune)
        else:
            _press(io, g, 200 + rune)
            d = _next_gump(io, RUNETOME_GUMP)
            button = runetome_cast_button(d.get("layout"), rune)
            if button is None:
                _press(io, d, 0)
                raise RecallError("the rune tome's detail page has no Cast Recall button")
            _ready(not_before, gate)
            _press(io, d, button)
    return _arrival(io, me, kind, method, rune, name, start, facet, t0, info["charges"], timeout)


def _recharging(io, book, kind, me, world, start, facet, t0, mana, rune, entry, not_before, timeout,
                gate=None) -> dict:
    """The book won't open ("needs time to recharge", a use moments before: live 2026-10-05, a
    disturbed escape recall, then death). For its default rune: the Recall spell answered with the
    book (_spell_on_book) when we can cast it; a cast that failed before its cursor is that failure
    (a disturbed one counts as a cast and waits its disturb recovery). Else, or for a named rune, or
    when no cursor came, a 'recharging' failure (escape() looks again after RECHARGE_WAIT_S)."""
    if rune is None and entry is None and can_cast_recall(world, me, mana):
        why, cast_s = _spell_on_book(io, book, me, world, not_before, gate)
        if why is None:
            return _arrival(io, me, kind, "spell_on_book", None, None, start, facet, t0, None, timeout)
        if why != "no cursor":
            return {"ok": False, "kind": kind, "method": "spell_on_book", "rune": None, "name": None,
                    "from": list(start), "to": None, "elapsed_s": round(time.monotonic() - t0, 2), "charges": None,
                    "failure": why, "cast_s": cast_s}
    return {"ok": False, "kind": kind, "method": "charge", "rune": rune, "name": None, "from": list(start),
            "to": None, "elapsed_s": round(time.monotonic() - t0, 2), "charges": None,
            "failure": "recharging", "cast_s": None}


def _arrival(io, me, kind, method, rune, name, start, facet, t0, charges, timeout) -> dict:
    """Wait for the recall just pressed (or cast) to land: a position jump of JUMP_TILES or a facet
    change; a failure message ends it, and so does our death (failure "dead": live 2026-10-20 13:14:56 Dan died
    1 s into a recall at the Prevalia Cemetary Crypt, the ghost's position jump read as "arrived", and the run
    logged an escape home). Once our power words are heard the wait runs at least
    LATE_ARRIVAL_S past them: live 2026-10-06 (lumber-20261006-101348-70b3) a recall out landed
    after 5.18 s, read as "no arrival", and the retry from the tome no longer in reach left Dan
    on foot at a hot landing; he died there."""
    pressed = time.monotonic()
    end = pressed + timeout
    why, words = None, None
    while time.monotonic() < end:
        st, evs = io.poll()
        for ev in evs:
            if words is None and ev.get("ev") == "speech_heard" and ev.get("type") == 10 \
                    and ev.get("serial") == me:
                words = time.monotonic()          # our power words: the server started the cast
                end = max(end, words + LATE_ARRIVAL_S)
            why = why or failure(ev, me)
        if (st["world"].get("self") or {}).get("dead"):
            why = "dead"
            break
        pos = st["movement"]["pos"]
        moved = pos is not None and cheb(start, pos[:2]) >= JUMP_TILES
        new_facet = (st["world"].get("self") or {}).get("map")
        if moved or (facet is not None and new_facet not in (None, facet)):
            return {"ok": True, "kind": kind, "method": method, "rune": rune, "name": name, "from": list(start),
                    "to": list(pos[:2]) if pos else None, "elapsed_s": round(time.monotonic() - t0, 2),
                    "press_to_arrival_s": round(time.monotonic() - pressed, 2),
                    "charges": charges, "failure": None, "cast_s": None}
        if why:
            break
        time.sleep(0.05)
    # How far the cast got when it failed (None: no cast started): from our power words,
    # else from the press (a little more, so disturb_recovery errs short; RECOVERY_MARGIN_S).
    cast_s = None if why in NOT_CAST else round(time.monotonic() - (words or pressed), 3)
    return {"ok": False, "kind": kind, "method": method, "rune": rune, "name": name, "from": list(start), "to": None,
            "elapsed_s": round(time.monotonic() - t0, 2), "charges": charges,
            "failure": why or "no arrival", "cast_s": cast_s}


def disturb_recovery(cast_s: float, cast_time: float = RECALL_CAST_S) -> float:
    """Seconds the server refuses the next cast ("not yet recovered") after a cast
    of `cast_time` was disturbed `cast_s` into it: max(0.2, 1 - sqrt(cast_s /
    cast_time)), RunUO's pre-AOS disturb recovery. All 30 live retries after a
    disturbed Recall, Lightning or Greater Heal fit it, e.g. Recall disturbed at
    0.83 s: refused 0.17 s later, taken 0.68 s later (bound 0.36 s)."""
    frac = min(max(cast_s, 0.0) / cast_time, 1.0)
    return max(CAST_RECOVERY_S, 1.0 - math.sqrt(frac))


def retry_wait(res: dict) -> float | None:
    """How long to wait before recasting after the failed recall() `res`, or None
    when another try can't help (the spell itself can't be cast)."""
    why = res["failure"]
    if why in ("heat of battle", "unmarked", "blocked", "reagents", "mana", "restricted", "dead"):
        return None
    if why == "disturbed":
        return disturb_recovery(res["cast_s"] or 0.0) + RECOVERY_MARGIN_S
    if why == "not recovered":
        return NOT_RECOVERED_WAIT_S
    if why in ("frozen", "already casting"):
        return FROZEN_WAIT_S
    if why == "no charges":
        return 0.0
    if why == "recharging":
        return RECHARGE_WAIT_S
    return CAST_RECOVERY_S + RECOVERY_MARGIN_S       # fizzled, no arrival


def escape(io, book: int, *, attempts: int | None = None, budget_s: float = ESCAPE_BUDGET_S,
           log=print, rune: str | None = None, entry: int | None = None, between=None, gate=None) -> dict:
    """Recall until it lands. A disturbed cast is recast as soon as the server
    takes it again (retry_wait / disturb_recovery: a press before that only earns
    'not recovered'); refusals that started no cast (NOT_CAST) are retried after
    a short wait and don't count as casts; out of charges falls back to the
    spell. Stops when it lands, the character is dead, the spell can't be cast
    (heat of battle, unmarked, blocked, reagents, mana, restricted), after `attempts` casts
    (None: no limit), or when the next try would start more than `budget_s`
    after the first press. Keeping on matters: a PK has to land a fresh
    interrupt within every 2 s cast (live 2026-10-03 at Nusero the old three-try
    limit gave up 4.4 s before his first melee hit; SPELL_INTERRUPTS.md).
    `rune` / `entry`: a book's rune by name or index (recall()), else the default. `between(state,
    last)`: called after a failed try (once it isn't death), before the next; it may use an item (a
    potion, a trapped pouch: healing.SelfCare) and returns the monotonic time from which the next item
    use is taken, or None. The next try's book double-click waits until then (one sent within the
    server's action delay is ignored: _open). Returns the last
    recall() result plus 'attempts' (casts made) and 'tries' (every try's method,
    ok, failure, elapsed_s, cast_s and the wait before the next: the travel
    record of what each cast cost). `gate`: recall()'s, before every try's casting press."""
    prefer, last, tries, casts, not_before = "charge", None, [], 0, None
    t0 = time.monotonic()
    while True:
        last = recall(io, book, prefer=prefer, rune=rune, entry=entry, not_before=not_before, gate=gate)
        if last["failure"] not in NOT_CAST:
            casts += 1
        last["attempts"] = casts
        tries.append({k: last[k] for k in ("method", "ok", "failure", "elapsed_s", "cast_s")})
        last["tries"] = tries
        which = last["name"] or (f"#{last['rune'] + 1}" if last["rune"] is not None else "the default")
        log(f"recall try {len(tries)} (cast {casts}): {'arrived' if last['ok'] else last['failure']} "
            f"({last['kind']}, {last['method']}, rune {which}, {last['elapsed_s']} s"
            + (f", {last['cast_s']} s into the cast" if last["cast_s"] is not None else "") + ")")
        if last["ok"]:
            return last
        if last["failure"] in ("no charges", "recharging"):
            prefer = "spell"
        wait = retry_wait(last)
        if wait is None or (attempts is not None and casts >= attempts):
            return last
        if time.monotonic() + wait - t0 > budget_s:
            log(f"recall: giving up, {budget_s:.0f} s escape budget spent")
            return last
        st, _ = io.poll()
        if (st["world"].get("self") or {}).get("dead"):
            last["failure"] = "dead"
            return last
        tries[-1]["wait_s"] = round(wait, 3)
        not_before = time.monotonic() + wait      # recall() opens the book meanwhile
        if between is not None:
            _hold(between(st, last))


def check_ready(io, book: int) -> dict:
    """Open the book and read it (no recall): {kind, default, charges, entries,
    can_cast}. Closes the gump again, as a player glancing at their book."""
    st, _ = io.poll()
    me, world = st["movement"]["self_serial"], st["world"]
    kind = book_kind(world, book)
    if kind is None:
        raise RecallError(f"0x{book:08X} is not a runebook or rune tome")
    g = _open(io, book, RUNEBOOK_GUMP if kind == "runebook" else RUNETOME_GUMP, me)
    info = (parse_runebook if kind == "runebook" else parse_runetome_main)(g.get("layout"), g.get("lines"))
    _press(io, g, 0)
    info["kind"] = kind
    info["can_cast"] = can_cast_recall(world, me, (world.get("self") or {}).get("mana"))
    return info


def read_book(io, book: int, wait=None, tiles: bool = True) -> dict:
    """Read an own runebook or rune tome without recalling: {serial "0x…", kind,
    title, default (entry index or None), default_name, charges, entries, runes:
    [{i, name, x, y, facet}]}. A runebook is one gump (opened, parsed, closed as
    check_ready does; tiles from the sextant lines, facet from the name's hue,
    title = the item's name when the world model has one). A tome with `tiles` is read
    page by page (read_runetome, `wait` before each page press; its runes' facet is
    None); without, only its main page (title, default, charges, row names; x/y None),
    as a player glancing at it before a recall (user 2026-12-16: "it should just click
    the button on the main runebook page for the rune it wants to use")."""
    st, _ = io.poll()
    me, world = st["movement"]["self_serial"], st["world"]
    kind = book_kind(world, book)
    if kind is None:
        raise RecallError(f"0x{book:08X} is not a runebook or rune tome")
    if kind == "runebook":
        g = _open(io, book, RUNEBOOK_GUMP, me)
        info = parse_runebook(g.get("layout"), g.get("lines"))
        runes = runebook_entries(g.get("layout"), g.get("lines"))
        _press(io, g, 0)
        title = (world["items"].get(f"0x{book:08X}") or {}).get("name")
    elif not tiles:
        g = _open(io, book, RUNETOME_GUMP, me)
        info = parse_runetome_main(g.get("layout"), g.get("lines"))
        names = runetome_rows(g.get("layout"), g.get("lines"))
        title = runetome_title(g.get("layout"), g.get("lines"))
        _press(io, g, 0)
        runes = [{"i": i, "name": names.get(i), "x": None, "y": None, "facet": None} for i in range(info["entries"])]
    else:
        t = read_runetome(io, book, **({} if wait is None else {"wait": wait}))
        info = {k: t[k] for k in ("default", "charges", "entries")}
        runes = [{"i": r["row"], "name": r["name"], "x": r["x"], "y": r["y"], "facet": None} for r in t["rows"]]
        title = t["title"]
    default_name = next((r["name"] for r in runes if r["i"] == info["default"]), None)
    return {"serial": f"0x{book:08X}", "kind": kind, "title": title, "default": info["default"],
            "default_name": default_name, "charges": info["charges"], "entries": info["entries"], "runes": runes}
