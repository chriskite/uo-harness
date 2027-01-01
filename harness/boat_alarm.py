"""Player-ship sighting watcher for boating (proxy.SessionTap, docs/BOATING.md).

Detects non-friendly player ships from two live sources:
  1. Spyglass gump (0xAC42384C): ship rows (tilepic 5363) whose text_hue is not NPC (2102)
     and not friendly green (guild/alliance) — e.g. orange 1256 (Unknown Player Ship) or
     red (Infamous/Murderer Player Ship).
  2. Direct visual sighting: another ship multi in view carrying a non-friendly player
     mobile (flags & 0x20, notoriety not 2/7) while self is onboard a ship.

Anti-spam rule: every Spyglass contact is remembered by what its row says (kind + name) and
where it was read, for CLEAR_S (15 s) after its last sighting. A missed ship costs the voyage,
a second ring costs nothing, so the alarm fires for
  - a row that matches no remembered contact: a new ship, also when another left in the same
    scan so the count is unchanged, and a red ship among known orange ones;
  - a known contact coming inside CLOSE_TILES (60), again only after it has been out past
    REARM_TILES (70): one hovering at 60/61 rings once;
  - a contact back after a missed scan when the scan shows more threats than the last one that
    showed any. A lone contact missing one scan and back where it was stays quiet.

Spyglass names are ship types ("a galleon" on 111 of the 132 player-ship rows of captures
20261230_181501..233551), so kind + name alone cannot tell two galleons apart. A remembered
contact only stands for a row it could have sailed to (least_displacement): at most one scan's
travel at MAX_CLOSING_TPS however long ago it was seen, and within REARM_TILES of us, where a
wrong match hides a ship beside us, at most NEAR_JUMP_TILES.
"""
from __future__ import annotations

import math
import re

GUMP_SPYGLASS = 0xAC42384C
SPYGLASS_SHIP_ICON = 5363
SPYGLASS_NPC_HUE = 2102
# viz/src/boating.ts SPYGLASS_FRIENDLY_HUES / SPYGLASS_INFAMOUS_HUES are these same sets.
FRIENDLY_HUES = frozenset({*range(60, 76), *range(2125, 2131), 1436, 2207})
INFAMOUS_HUES = frozenset({*range(32, 41), *range(2113, 2119), 1157, 1645})

CLOSE_TILES = 60
REARM_TILES = 70
CLEAR_S = 15.0
SCAN_S = 6.0                # Continuous Search refreshes every 6 s (the captured scans are 6.0-6.1 s apart)
# Two ships head-on: the fastest hull sails 6.25 tiles/s (Codex #11871), Beat to Quarters adds 15 %
# (#15945) and crew a few percent more, on each side.
MAX_CLOSING_TPS = 16.0
JUMP_SLACK_TILES = 10.0
# The same ship read twice within REARM_TILES moved at most 28 tiles between scans in the captures
# (carrack 39 NW -> 23 SW); another ship in its place reads 40 or more away (50 N -> 55 W).
NEAR_JUMP_TILES = 35
_PLAYER_FLAG = 0x20
_COMPASS_DEG = {"north": 0, "northeast": 45, "east": 90, "southeast": 135,
                "south": 180, "southwest": 225, "west": 270, "northwest": 315}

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


def least_displacement(a: dict, b: dict) -> float:
    """Fewest tiles a ship has moved, relative to us, between Spyglass readings `a` and `b`
    (`distance` tiles, 8-way `direction`). A compass word stands for the bearings within 22.5
    degrees of it, so two words 45 degrees apart may be one bearing; 0.0 when either reading has
    no distance."""
    ra, rb = a.get("distance"), b.get("distance")
    if ra is None or rb is None:
        return 0.0
    da = _COMPASS_DEG.get((a.get("direction") or "").lower())
    db = _COMPASS_DEG.get((b.get("direction") or "").lower())
    if da is None or db is None:
        return float(abs(ra - rb))
    sep = abs(da - db)
    gap = math.radians(max(0, min(sep, 360 - sep) - 45))
    return math.sqrt(max(0.0, ra * ra + rb * rb - 2 * ra * rb * math.cos(gap)))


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
        self.rearm_tiles = close_tiles + (REARM_TILES - CLOSE_TILES)
        # Spyglass contacts not yet forgotten: a hit plus "t", its last sighting, and "armed", whether coming
        # inside close_tiles rings (not again until it has been out past rearm_tiles)
        self._known: list[dict] = []
        self._visual_serials: set[str] = set()

    def _spyglass_alarm(self, hits: list[dict], t: float) -> dict | None:
        """Match one Spyglass scan's threat rows against the remembered contacts; the row to ring
        for (a red one before an orange one, then the nearest), or None."""
        known = [c for c in self._known if t - c["t"] < self.clear_s]
        last_t = max((c["t"] for c in known), default=t)          # the last scan that showed a threat
        last_count = sum(1 for c in known if c["t"] == last_t)
        seen: list[dict] = []
        ring: list[dict] = []
        back: list[dict] = []        # rows matched to a contact that scan did not show
        for h in hits:
            dist = h["distance"]
            near = dist is not None and dist <= self.rearm_tiles
            prev = None
            prev_d = 0.0
            for c in known:
                if c["kind"] != h["kind"] or c["name"] != h["name"]:
                    continue
                reach = MAX_CLOSING_TPS * min(t - c["t"], SCAN_S) + JUMP_SLACK_TILES
                d = least_displacement(c, h)
                if d <= (min(reach, NEAR_JUMP_TILES) if near else reach) and (prev is None or d < prev_d):
                    prev, prev_d = c, d
            armed = True
            if prev is None:
                ring.append(h)
            else:
                known.remove(prev)
                armed = prev["armed"]
                if prev["t"] < last_t:
                    back.append(h)
            if dist is not None:
                if dist <= self.close_tiles:
                    if prev is not None and armed:
                        ring.append(h)
                    armed = False
                elif dist > self.rearm_tiles:
                    armed = True
            seen.append({**h, "t": t, "armed": armed})
        if len(hits) > last_count:
            ring.extend(back)
        self._known = seen + known
        if not ring:
            return None
        top = min(ring, key=lambda h: (h["kind"] != "player_infamous",
                                       h["distance"] if h["distance"] is not None else 9999))
        return {
            "source": "spyglass",
            "kind": top["kind"],
            "name": top["name"],
            "distance": top["distance"],
            "direction": top["direction"],
            "count": len(hits),
        }

    def feed(self, events: list[dict], t: float, st) -> dict | None:
        """Process newly drained world events; returns a sighting dict when the alarm
        should fire, else None."""
        # 1. Check Spyglass gump refreshes
        hit = None
        for ev in events:
            if ev.get("ev") == "gump_open" and ev.get("gump_id") == GUMP_SPYGLASS:
                spy_hits = parse_spyglass_player_ships(ev.get("layout") or "", ev.get("lines") or [])
                hit = self._spyglass_alarm(spy_hits, t) or hit
        if hit is not None:
            return hit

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
