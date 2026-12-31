"""Player-ship sighting watcher for boating (proxy.SessionTap, docs/BOATING.md).

Detects non-friendly player ships from two live sources:
  1. Spyglass gump (0xAC42384C): ship rows (tilepic 5363) whose text_hue is not NPC (2102)
     and not friendly green (guild/alliance) — e.g. orange 1256 (Unknown Player Ship) or
     red (Infamous/Murderer Player Ship).
  2. Direct visual sighting: another ship multi in view carrying a non-friendly player
     mobile (flags & 0x20, notoriety not 2/7) while self is onboard a ship.

Anti-spam rule: fires immediately when a player ship first appears (0 -> >=1), when the
spotted count increases, or when the closest player ship crosses inside CLOSE_TILES (60);
re-arms once no player ships have been seen for CLEAR_S (15 s).
"""
from __future__ import annotations

import re

GUMP_SPYGLASS = 0xAC42384C
SPYGLASS_SHIP_ICON = 5363
SPYGLASS_NPC_HUE = 2102
FRIENDLY_HUES = frozenset({*range(60, 76), *range(2125, 2131), 1436, 2207})
INFAMOUS_HUES = frozenset({*range(32, 41), *range(2113, 2119), 1157, 1645})

CLOSE_TILES = 60
CLEAR_S = 15.0
_PLAYER_FLAG = 0x20

_TOKEN_RE = re.compile(r"\{\s*([^}]+?)\s*\}")
_DIST_RE = re.compile(r"(\d+)\s+Tiles?\s+([A-Za-z]+)", re.I)


def classify_ship_hue(hue: int) -> str | None:
    """Return 'player_unknown' or 'player_infamous' for threat player-ship Spyglass hues,
    else None for NPC ships (2102) and friendly/guild ships (green hues)."""
    if hue == SPYGLASS_NPC_HUE or hue in FRIENDLY_HUES:
        return None
    if hue in INFAMOUS_HUES:
        return "player_infamous"
    return "player_unknown"


def parse_spyglass_player_ships(layout: str, lines: list[str]) -> list[dict]:
    """Extract non-friendly player-ship contacts from a Spyglass gump (0xAC42384C)."""
    if not layout or not lines:
        return []
    pics: list[tuple[int, int]] = []
    texts: list[tuple[int, int, str]] = []
    for tok in _TOKEN_RE.findall(layout):
        parts = tok.split()
        if not parts:
            continue
        cmd = parts[0].lower()
        try:
            if cmd in ("tilepic", "tilepichue") and len(parts) >= 4:
                pics.append((int(parts[2]), int(parts[3])))
            elif cmd == "text" and len(parts) >= 5:
                idx = int(parts[4])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[3]), lines[idx]))
            elif cmd == "croppedtext" and len(parts) >= 7:
                idx = int(parts[6])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[5]), lines[idx]))
        except ValueError:
            continue

    hits: list[dict] = []
    for py, icon in pics:
        if icon != SPYGLASS_SHIP_ICON:
            continue
        row = [(ty, hue, txt) for ty, hue, txt in texts if abs(ty - py) <= 20]
        if not row:
            continue
        name = None
        hue = SPYGLASS_NPC_HUE
        dist = None
        direction = None
        for _, h, txt in sorted(row, key=lambda r: r[0]):
            m = _DIST_RE.search(txt)
            if m:
                dist = int(m.group(1))
                direction = m.group(2)
            elif "search" not in txt.lower() and "tiles" not in txt.lower() and name is None:
                name = txt.strip()
                hue = h
        if name is None:
            continue
        kind = classify_ship_hue(hue)
        if kind is not None:
            hits.append({"kind": kind, "name": name, "distance": dist, "direction": direction, "hue": hue})
    hits.sort(key=lambda h: (h["distance"] if h["distance"] is not None else 9999, h["name"]))
    return hits


def _direct_visual_player_ships(st) -> list[dict]:
    """Detect non-friendly player mobiles on water / aboard another ship while self is on a ship."""
    s = st.self
    if s.serial is None or s.x is None or s.y is None:
        return []
    # Only consider visual sightings while self is onboard a ship (in boats or on ocean z <= -2)
    own_boats = {bs for bs, b in st.boats.items() if s.serial in (b.get("passengers") or ())}
    if not own_boats and (s.z is None or s.z > -1):
        return []
    own_passengers = set()
    for bs in own_boats:
        own_passengers.update(st.boats[bs].get("passengers") or ())
    other_boat_passengers = set()
    for bs, b in st.boats.items():
        if bs not in own_boats:
            other_boat_passengers.update(b.get("passengers") or ())

    out = []
    for ser, m in st.mobiles.items():
        if ser == s.serial or ser in own_passengers:
            continue
        if m.x is None or m.y is None:
            continue
        is_player = bool((m.flags or 0) & _PLAYER_FLAG)
        if not is_player:
            continue
        # Skip friendly/guild (notoriety 2) and invulnerable (7)
        if m.notoriety in (2, 7):
            continue
        if ser not in other_boat_passengers and (m.z is None or m.z > -1):
            continue
        dist = max(abs(m.x - s.x), abs(m.y - s.y))
        kind = "player_infamous" if m.notoriety == 6 else "player_unknown"
        name = st.labels.get(ser) or m.name or f"0x{ser:08X}"
        out.append({"kind": kind, "name": name, "distance": dist, "direction": None, "serial": f"0x{ser:08X}"})
    out.sort(key=lambda h: h["distance"])
    return out


class PlayerShipWatch:
    """Stateful per-session player-ship alarm tracker with anti-spam hysteresis."""

    def __init__(self, clear_s: float = CLEAR_S, close_tiles: int = CLOSE_TILES):
        self.clear_s = clear_s
        self.close_tiles = close_tiles
        self._active = False
        self._count = 0
        self._closest: int | None = None
        self._last_seen_t: float | None = None
        self._visual_serials: set[str] = set()

    def feed(self, events: list[dict], t: float, st) -> dict | None:
        """Process newly drained world events; returns a sighting dict when the alarm
        should fire, else None."""
        # 1. Check Spyglass gump refreshes
        spy_checked = False
        spy_hits: list[dict] = []
        for ev in events:
            if ev.get("ev") == "gump_open" and ev.get("gump_id") == GUMP_SPYGLASS:
                spy_checked = True
                spy_hits = parse_spyglass_player_ships(ev.get("layout") or "", ev.get("lines") or [])

        if spy_checked:
            if spy_hits:
                closest = min((h["distance"] for h in spy_hits if h["distance"] is not None), default=None)
                stale_clear = self._last_seen_t is not None and (t - self._last_seen_t) >= self.clear_s
                new_contact = (not self._active) or stale_clear
                more_ships = len(spy_hits) > self._count
                closed_in = (
                    closest is not None
                    and closest <= self.close_tiles
                    and (self._closest is None or self._closest > self.close_tiles)
                )
                self._active = True
                self._count = len(spy_hits)
                self._closest = closest
                self._last_seen_t = t
                if new_contact or more_ships or closed_in:
                    top = spy_hits[0]
                    return {
                        "source": "spyglass",
                        "kind": top["kind"],
                        "name": top["name"],
                        "distance": top["distance"],
                        "direction": top["direction"],
                        "count": len(spy_hits),
                    }
            else:
                if self._last_seen_t is not None and (t - self._last_seen_t) >= self.clear_s:
                    self._active = False
                    self._count = 0
                    self._closest = None
                elif not self._active:
                    self._count = 0
                    self._closest = None

        # 2. Check direct in-view player ships / enemy players on water
        vis_hits = _direct_visual_player_ships(st)
        if vis_hits:
            cur_serials = {h["serial"] for h in vis_hits}
            fresh = cur_serials - self._visual_serials
            self._visual_serials = cur_serials
            if fresh:
                top = vis_hits[0]
                return {
                    "source": "visual",
                    "kind": top["kind"],
                    "name": top["name"],
                    "distance": top["distance"],
                    "direction": None,
                    "count": len(vis_hits),
                }
        else:
            self._visual_serials.clear()
        return None
