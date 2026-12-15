"""A town healer's two offers (docs/NOTES.md "The ghost and the healer's two offers"; capture 20261129_120128, the
user's ghost walk to Sergio at Prevalia 17:17-17:19):

- **Resurrection** (gump 0xB04C9A31, lines "Resurrection", "Do you wish to resurrect at this time?", Accept 1,
  Decline 2): sent on a ghost's step into the healer's range 4 (Chebyshev) from a tile out of it, from any side, but
  not within 2 s of his last offer to anyone (docs/NOTES.md "Jacinda's offer, measured": 71 live offers by Jacinda at
  Totem, 29 on tiles our map puts out of her sight). Moving off after it can make Accept fail ("You have moved too far
  from your original location to be resurrected."; live it still took from 3 tiles off the offer's tile, not from 5),
  so the runner stops at it. Accept: alive at full hits, mana 10.
- **Resurrect Followers** (gump 0x4C1DAFEB, lines "Resurrect Followers", "An offer has been made to", "resurrect these
  followers", "Guide", "Accept", "Decline"): sent when we, alive, with dead bonded pets, move into the healer's range
  (live: 9 tiles off and back; not while standing beside him after our own resurrection). One toggle button per dead
  pet (ids 10, 11, ...; its art 9721 -> 9724 once pressed, the gump re-sent each press), Accept 2, Decline 3, Guide 1.
  Accept with both pressed: "I shall tend to thy creatures.", the pets alive at 10 %.

HEALERS: where a moongate destination's healer stands (the ghost run home walks there from the gate's landing).
"""
from __future__ import annotations

import re

RESURRECT_GUMP_ID, RESURRECT_ACCEPT = 0xB04C9A31, 1
PET_RES_GUMP_ID, PET_RES_ACCEPT, PET_RES_TOGGLE_MIN = 0x4C1DAFEB, 2, 10
# "Report Murder" after a death by players (live 2026-10-03, 2026-10-10, 2026-11-29 15:28:04: Accept 2 / Decline 3).
# User 2026-10-10: always decline.
REPORT_MURDER_GUMP_ID, REPORT_MURDER_DECLINE = 0x1F3940C6, 3
TEXT_MOVED_TOO_FAR = "You have moved too far from your original location to be resurrected."
# Jacinda the healer at Totem (docs/NOTES.md 1465-1469; 2026-10-14 22:18 Logan's own resurrection there 22.4 s after his
# death): a moongate's Totem row lands 6-27 route steps from her, on one of 13 tiles (NOTES "Jacinda's offer, measured")
HEALERS = {"Totem": ((3862, 2883),)}

_BUTTON = re.compile(r"\{\s*button\s+-?\d+\s+-?\d+\s+\d+\s+\d+\s+1\s+0\s+(\d+)\s*\}")


def _serial(v) -> int:
    return int(v, 16) if isinstance(v, str) else int(v)


def opened_since(link, gump_id: int, since: int) -> dict | None:
    """The newest gump `gump_id` opened since link event `since` and still open (the state's row), else None."""
    serials = {_serial(e["serial"]) for e in link.events[since:]
               if e.get("ev") == "gump_open" and _serial(e.get("gump_id") or 0) == gump_id}
    if not serials:
        return None
    for g in reversed(link.state()["world"].get("gumps") or []):
        if g.get("open") and _serial(g["gump_id"]) == gump_id and _serial(g["serial"]) in serials:
            return g
    return None


def pet_toggles(g: dict) -> list[int]:
    """The Resurrect Followers gump's per-pet toggle buttons (ids PET_RES_TOGGLE_MIN and up), in layout order."""
    return [int(b) for b in _BUTTON.findall(g.get("layout") or "") if int(b) >= PET_RES_TOGGLE_MIN]
