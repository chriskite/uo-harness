"""Dockmaster gump automation, multi-dock launching, Shipping Crate, docking & supply checks (docs/FISHING_LOOP.md §5, §12).

IO-agnostic like `escape.py` and `dropoff.py`: `io` exposes `send(pkt)` and
`poll() -> (state, new_world_events)`. All waits accept injectable `clock` and `sleep`
so unit tests run in milliseconds with zero network.
"""
from __future__ import annotations

import math
import re
import time
from dataclasses import dataclass

import actions
import combat
import dockmasters as dockmasters_mod
import dropoff
import fishing_combat as fc
import fishing_spot as fs
import healing
import home as home_mod
import humanize
import pathfind
import places
import pouch
import uomap
from agent_link import SERVER_HITCH_MAX_S, SERVER_QUIET_S, WORLD_SAVE_MAX_S, world_save
from collections import deque
from ocean_nav import OceanMap, ocean_dist

GUMP_DOCKMASTER = 0xC3F338D5         # 3287496917
BTN_ADD_DEED = 6
BTN_DOCK_SHIP = 7
BTN_SHIPPING_CRATE = 8
DOCKMASTER_RANGE = 18
DOCKMASTER_DCLICK_RANGE = 6          # beyond it Outlands ignores the 0x06; the context menu opens the gump up to 18 tiles
CLILOC_EJECT = 1060673               # self context menu "Eject" (inside a house; observed 20261230_181501/205751)
# The Dockmaster's context-menu entry that opens gump 0xC3F338D5: index 1 in 41 of 41 menus of house and town
# Dockmasters (20261230_173243..233551; the user picked it 0.45-1.7 s after the menu, 0xBF 0x14, came 0.04-0.14 s
# after his click).
CLILOC_DOCKMASTER_MENU = 3006328
POPUP_WAIT_S = 2.5                   # for the server's context menu (0xBF sub 0x14); over SERVER_QUIET_S, so a hitch shows
REPLY_WAIT_S = 3.0                   # for the server's line after a Dockmaster gump button (0.04-0.09 s live)

# Lifts: the server refuses one sooner than ~0.65 s after the last it took (combat.LIFT_GAP_S, commit e1da89fc) with a
# 0x27 of reason 5, 0.04-0.07 s after the 0x07 (20261230_181501..233551), the item left where it was: 346 such
# refusals in the store, 328 with "You must wait another moment ..." or cliloc 500119 beside them. A refused lift has
# nothing to drop.
LIFT_GAP_S = 0.68                    # from a lift the server took to the next lift, at least
LIFT_HOLD_MIN_S = 0.30               # lift -> drop at least: the refusal of the lift is in by then
LIFT_HOLD_MAX_S = 1.2
LIFT_TRIES = combat.LIFT_TRIES
LIFT_REASON_WAIT = 5                 # the 0x27 reason of a lift refused for coming too soon
# A drop the server refuses ("That container cannot hold more items." / "... more weight.", a safe's or a satchel's
# "You may only ..."): the item comes back (0x25) in the container it was lifted from 0.04-0.17 s after the 0x08
# (115 refused drops of sessions 20261216..1231, 114 of 114 with a known origin back in it), nothing left held.
DROP_SETTLE_S = 0.25                 # after the drop, at least: a refused drop's bounce is in by then
_UNKNOWN = object()
_HUMAN = humanize.Human()            # the timing source of this module's waits (reaction(): no sleep of its own)

# Macro-paced sequences (what players run off Razor here), the fastest gaps the captures show the server taking:
# the user's "Boat Startup" macro says its lines 0.25-0.26 s apart (every run of 20261230_*, every line taken),
# his item-use macros double-click 0.60-0.85 s apart (20261230_233551, two runs of ~60; the server's action delay
# is 0.5 s, healing.USE_GAP_S, cliloc 500119 under it).
STARTUP_GAP_S = 0.26
ITEM_USE_GAP_S = 0.60


def _script_gap(floor: float, human=None) -> float:
    """Seconds from one send of a macro-paced sequence to the next: `floor` (the fastest the server is known to
    take) plus a hotkey-scale spread, so no two gaps are the same and none is under the floor."""
    return floor + 0.5 * (human or _HUMAN).reaction("hotkey")


# Shipping Crate replies (button 8). Empty Hold, live 20261230_215327: "Your ship's hold does not have any items
# capable of being transported to your house." (the gump comes back with it). The 250 gold come from the bank box
# (knowledge #11893); no capture of a bank short of it [INFERENCE: the line names gold and the lack of it].
CRATE_EMPTY_TEXT = "does not have any items capable of being transported"
_CRATE_NO_GOLD_RE = re.compile(r"\b(?:not have enough|not enough|lack|cannot afford|insufficient)\b[^.]*\bgold\b", re.I)

HOME_SHIPPING_CRATE_TILE = (3573, 3249)   # observed live 20261230_181501 & 205751 at Logan's House
CRATE_GRAPHICS = frozenset({0x0E3C, 0x0E3D, 0x0E3E, 0x0E3F, 0x0E7E, 0x09A9})

STARTUP_COMMANDS = (
    "[Embark",
    "[EmbarkFollowers",
    "[recallBoarding",
    "[Reload",
    "[ReadyCrew",
    "[ShipHotbars",
    "[AbilitiesHotbar",
)
# Since 2027-01-01 (#17523), server `[command` hotbars open at logout reopen automatically on login.
# Skip re-sending a hotbar startup command when its gump is already open in world["gumps"].
_STARTUP_GUMP_BY_CMD = {
    "[ShipHotbars": 0x492824C5,
    "[AbilitiesHotbar": 0x69C42589,
}

OWN_DOCK_R = 15                   # a dock's Dockmaster stands this near its listed place at most
LAWLESS_DOCK_IDS = frozenset({"pub_corpse_creek"})
DTF_DOCK_TOME_TITLES = ("Public Dockmasters", "Alliance Dockmasters 2")
DTF_LAUNCH_STAND = (4156, 1419)           # outside NE shoreline gap between willow/cedar trees (6t from BigDockEnergy; 38 LOS-clear water tiles)

_TOKEN_RE = re.compile(r"\{\s*([^}]+?)\s*\}")
_WAIT_MIN_SEC_RE = re.compile(r"(?:(\d+)\s*minutes?(?:\s+and\s+)?)?(?:(\d+)\s*seconds?)?", re.I)
_WAIT_CLAUSE_RE = re.compile(r"must wait(?:\s+another)?\s+([^.]+)", re.I)


class DockError(Exception):
    """A Dockmaster launch / Shipping Crate / Dock step could not complete."""


class DockTooFarError(DockError):
    """Server replied 'That dockmaster is too far away.' — caller should close in and retry."""


class _Wait:
    """A wait's deadline, on the caller's clock, that a world save or a server hitch doesn't use up:
    agent_link.Deadline's rule (that one runs on the wall clock) for this module's injectable clocks. `see` what
    each poll brought, then ask `over()`. While a save is under way (its start line seen, or `io.save_t0` set when
    the wait began) or the server is silent (the state's movement.server_quiet_s over SERVER_QUIET_S) the wait goes
    on, for at most WORLD_SAVE_MAX_S / SERVER_HITCH_MAX_S; the end of either adds its part inside the wait to the
    deadline, since the server answers what it got meanwhile only then (every save of the captures took longer,
    2.9-3.7 s, than a 2-3 s wait for an answer that normally comes in 0.1 s)."""

    def __init__(self, io, timeout: float, clock):
        self.clock = clock
        self.t0 = clock()
        self.end = self.t0 + timeout
        self.save_t0 = self.t0 if getattr(io, "save_t0", None) is not None else None
        self.hitch_t0 = None

    def see(self, st: dict | None, evs) -> None:
        now = self.clock()
        for ev in evs:
            kind = world_save(ev)
            if kind == "start" and self.save_t0 is None:
                self.save_t0 = now
            elif kind == "done" and self.save_t0 is not None:
                self.end += now - max(self.save_t0, self.t0)
                self.save_t0 = None
        quiet_s = ((st or {}).get("movement") or {}).get("server_quiet_s")
        if quiet_s is None:
            return
        if quiet_s > SERVER_QUIET_S:
            if self.hitch_t0 is None:
                self.hitch_t0 = now - quiet_s
        elif self.hitch_t0 is not None:
            self.end += max(0.0, now - quiet_s - max(self.hitch_t0, self.t0))
            self.hitch_t0 = None

    @property
    def held(self) -> bool:
        """The server isn't answering now (a save or a hitch): the wait goes on."""
        now = self.clock()
        return ((self.save_t0 is not None and now - self.save_t0 < WORLD_SAVE_MAX_S)
                or (self.hitch_t0 is not None and now - self.hitch_t0 < SERVER_HITCH_MAX_S))

    def over(self) -> bool:
        return not self.held and self.clock() >= self.end


# ---------------------------------------------------------------- Dockmaster gump parsing
@dataclass(frozen=True)
class DockedShip:
    row_idx: int
    name: str
    ship_type: str | None
    value: str | None
    launch_button: int       # 10 + i
    inspect_button: int      # 20 + i
    retrieve_button: int     # 30 + i


@dataclass
class DockmasterGump:
    serial: int
    layout: str
    lines: list[str]
    infamy: int
    ships: list[DockedShip]
    can_dock: bool
    can_shipping_crate: bool


def find_dockmaster_gump(world: dict) -> dict | None:
    for g in reversed(world.get("gumps") or ()):
        if g.get("open") and fs.gump_id_int(g) == GUMP_DOCKMASTER:
            return g
    return None


def parse_dockmaster_gump(gump: dict) -> DockmasterGump:
    """Parse Dockmaster gump `0xC3F338D5`: docked ship rows, Infamy, and Dock/Crate buttons."""
    layout = gump.get("layout") or ""
    lines = list(gump.get("lines") or ())

    infamy = 0
    for i, ln in enumerate(lines):
        if ln.strip().lower() == "infamy" and i + 1 < len(lines):
            try:
                infamy = int(lines[i + 1].replace(",", "").strip())
            except ValueError:
                pass
            break

    buttons: list[tuple[int, int]] = []   # (y, button_id)
    texts: list[tuple[int, int, str]] = []  # (y, x, text)
    for tok in _TOKEN_RE.findall(layout):
        parts = tok.split()
        if not parts:
            continue
        cmd = parts[0].lower()
        try:
            if cmd == "button" and len(parts) >= 8:
                buttons.append((int(parts[2]), int(parts[7])))
            elif cmd == "text" and len(parts) >= 5:
                idx = int(parts[4])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[1]), lines[idx]))
            elif cmd == "croppedtext" and len(parts) >= 7:
                idx = int(parts[6])
                if 0 <= idx < len(lines):
                    texts.append((int(parts[2]), int(parts[1]), lines[idx]))
        except ValueError:
            continue

    btn_ids = {bid for _, bid in buttons}
    can_dock = BTN_DOCK_SHIP in btn_ids
    can_crate = BTN_SHIPPING_CRATE in btn_ids

    # Pair each Launch button (10..19) with ship name/type/value on the same row band
    ships: list[DockedShip] = []
    launch_btns = sorted(((y, bid) for y, bid in buttons if 10 <= bid < 20), key=lambda b: b[1])
    if launch_btns:
        for row_idx, (by, lbid) in enumerate(launch_btns):
            slot = lbid - 10
            row_texts = [t for ty, tx, t in sorted(texts, key=lambda r: (r[0], r[1])) if abs(ty - by) <= 45]
            # Fallback if layout lacks text tokens (e.g. compact test fixtures): slice `lines` after "Launch"
            if not row_texts and "Launch" in lines:
                li = lines.index("Launch")
                row_texts = lines[li + 1 : li + 8]
            skip = {"launch", "inspect", "retrieve deed", "ship value", "add ship deed to dock"}
            cand = [t.strip() for t in row_texts if t.strip() and t.strip().lower() not in skip]
            # Skip numeric crew/slot badge like "10" right before ship name
            name = None
            ship_type = None
            value = None
            for t in cand:
                if re.fullmatch(r"[\d,]+", t):
                    if name is not None and value is None:
                        value = t
                    continue
                if name is None:
                    name = t
                elif ship_type is None:
                    ship_type = t
            if name:
                ships.append(DockedShip(
                    row_idx=row_idx,
                    name=name,
                    ship_type=ship_type,
                    value=value,
                    launch_button=lbid,
                    inspect_button=20 + slot,
                    retrieve_button=30 + slot,
                ))
    elif "Launch" in lines:
        # Layout-less fallback when lines alone are present
        li = lines.index("Launch")
        tail = [t.strip() for t in lines[li + 1 : li + 8] if t.strip()]
        skip = {"inspect", "retrieve deed", "ship value", "add ship deed to dock"}
        non_num = [t for t in tail if t.lower() not in skip and not re.fullmatch(r"[\d,]+", t)]
        if non_num:
            ships.append(DockedShip(
                row_idx=0,
                name=non_num[0],
                ship_type=non_num[1] if len(non_num) > 1 else None,
                value=None,
                launch_button=10,
                inspect_button=20,
                retrieve_button=30,
            ))

    return DockmasterGump(
        serial=combat._serial(gump["serial"]),
        layout=layout,
        lines=lines,
        infamy=infamy,
        ships=ships,
        can_dock=can_dock,
        can_shipping_crate=can_crate,
    )


def parse_wait_seconds(text: str) -> float | None:
    """Parse server wait messages like 'must wait another 2 minutes and 15 seconds' or 'must wait 2 seconds'."""
    m = _WAIT_CLAUSE_RE.search(text or "")
    if not m:
        return None
    clause = m.group(1)
    mins = 0
    secs = 0
    mm = re.search(r"(\d+)\s*minutes?", clause, re.I)
    ms = re.search(r"(\d+)\s*seconds?", clause, re.I)
    if mm:
        mins = int(mm.group(1))
    if ms:
        secs = int(ms.group(1))
    total = mins * 60 + secs
    return float(total) if total > 0 else None


# ---------------------------------------------------------------- Dockmaster & launch target selection
def find_dockmaster_mobile(world: dict, ref_pos: tuple[float, float] | None = None, *, max_range: int = DOCKMASTER_RANGE,
                           of: dict | None = None) -> tuple[int, dict, str] | None:
    """Find the closest Dockmaster NPC (`notoriety 7`, label contains 'dockmaster') within `max_range` tiles. `of`: only that
    dock's own (OWN_DOCK_R), not one of a stranger's house on the way, who serves nobody else (live 20270101 16:31:35)."""
    s = world.get("self") or {}
    if ref_pos is None and s.get("x") is not None and s.get("y") is not None:
        ref_pos = (s["x"], s["y"])
    if ref_pos is None:
        return None
    best = None
    best_d = max_range + 1
    for k, m in (world.get("mobiles") or {}).items():
        if m.get("notoriety") != 7:
            continue
        lbl = (world.get("labels") or {}).get(k) or m.get("name") or ""
        if "dockmaster" not in lbl.lower():
            continue
        x, y = m.get("x"), m.get("y")
        if x is None or y is None:
            continue
        if of is not None and max(abs(x - of["x"]), abs(y - of["y"])) > OWN_DOCK_R:
            continue
        d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
        if d <= max_range and d < best_d:
            best_d = d
            best = (combat._serial(k), m, lbl)
    return best


def _best_dock(cands: list[tuple[float, dict, tuple[int, int]]], reachable) -> tuple[dict, tuple[int, int]] | None:
    """(dock, approach point) of the lowest-scored (score, dock, approach point) candidate; with `reachable`, of the
    lowest-scored one whose approach point it accepts (equal scores keep the list's order)."""
    if reachable is None:
        return min(cands, key=lambda c: c[0])[1:] if cands else None
    for _, dock, ap in sorted(cands, key=lambda c: c[0]):
        if reachable(ap):
            return dock, ap
    return None


def pick_town_dock(
    town: str,
    pos: tuple[float, float],
    ocean_map: OceanMap,
    *,
    mem_con=None,
    exclude_lawless: bool = True,
    reachable=None,
) -> tuple[dict, tuple[int, int]] | None:
    """Pick the closest friendly (non-lawless) Dockmaster serving `town` (e.g. 'Prevalia' picks
    whichever of Prevalia South / Prevalia West is closer) with a valid water approach tile.
    `reachable((x, y)) -> bool`, given a candidate's approach point: the closest one it accepts is picked."""
    if not town:
        return None
    if exclude_lawless and fs.is_lawless_town(town):
        return None
    q = town.strip().lower()
    dms = dockmasters_mod.load_dockmasters(mem_con)
    cands = []
    for d in dms:
        if exclude_lawless and d.get("id") in LAWLESS_DOCK_IDS:
            continue
        if q not in (d.get("name") or "").lower():
            continue
        ap = _dock_approach_point(ocean_map, (d["x"], d["y"]), pos)
        if ap is None:
            continue
        cands.append((ocean_dist(pos, ap), d, ap))
    return _best_dock(cands, reachable)


def is_friendly_dockmaster_nearby(
    world: dict,
    pos: tuple[float, float],
    *,
    mem_con=None,
    max_dist: float = 14.0,
    exclude_lawless: bool = True,
) -> dict | None:
    """Return the nearest non-lawless friendly Dockmaster record when we are within `max_dist`
    tiles AND a Dockmaster NPC mobile is currently in view."""
    if find_dockmaster_mobile(world, pos, max_range=int(max_dist) + 4) is None:
        return None
    dms = dockmasters_mod.load_dockmasters(mem_con)
    best = None
    best_d = max_dist + 1.0
    for d in dms:
        if exclude_lawless and d.get("id") in LAWLESS_DOCK_IDS:
            continue
        dist = ocean_dist(pos, (d["x"], d["y"]))
        if dist <= max_dist and dist < best_d:
            best_d = dist
            best = d
    return best


def _dock_approach_point(
    ocean_map: OceanMap,
    dock_xy: tuple[int, int],
    prefer_from: tuple[float, float],
) -> tuple[int, int] | None:
    """Choose a sailable water tile within Outlands Dockmaster interaction range (<= 11t Chebyshev).
    Prefers min_clearance=2 when <= 11t, falling back to min_clearance=1 so wide piers like
    Saltshore Docks land at 9t instead of 13-14t ('That dockmaster is too far away.')."""
    ap2 = ocean_map.approach_point(dock_xy, min_clearance=2, max_radius=12, prefer_from=prefer_from)
    if ap2 is not None and max(abs(ap2[0] - dock_xy[0]), abs(ap2[1] - dock_xy[1])) <= 11:
        return ap2
    ap1 = ocean_map.approach_point(dock_xy, min_clearance=1, max_radius=12, prefer_from=prefer_from)
    if ap1 is not None:
        return ap1
    return (
        ap2
        or ocean_map.approach_point(dock_xy, min_clearance=1, max_radius=15, prefer_from=prefer_from)
        or ocean_map.approach_point(dock_xy, min_clearance=1, max_radius=20, prefer_from=prefer_from)
    )


def pick_nearest_dock(
    pos: tuple[float, float],
    ocean_map: OceanMap,
    *,
    mem_con=None,
    exclude_lawless: bool = True,
    dock_list: list[dict] | None = None,
    avoid_points: list[tuple[float, float]] | None = None,
    avoid_radius: float = 160.0,
    reachable=None,
) -> tuple[dict, tuple[int, int]] | None:
    """Pick the nearest friendly Dockmaster (owned/allied/public) with a valid water approach,
    penalizing docks near recent player-ship sightings (`avoid_points`).
    `reachable((x, y)) -> bool`, given a candidate's approach point (e.g. a route planner's verdict): the
    best-scored dock it accepts is picked, None when it accepts none."""
    dms = dock_list if dock_list is not None else dockmasters_mod.load_dockmasters(mem_con)
    cands = []
    for dm in dms:
        if dm.get("facet", 0) != 0:
            continue
        if exclude_lawless and dm.get("id") in LAWLESS_DOCK_IDS:
            continue
        ap = _dock_approach_point(ocean_map, (dm["x"], dm["y"]), pos)
        if ap is None:
            continue
        d = ocean_dist(pos, ap)
        # Small preference for owned (-25t) and allied (-15t) over public when close in distance
        kind_bonus = -25.0 if dm.get("kind") == "owned" else (-15.0 if dm.get("kind") == "allied" else 0.0)
        avoid_pen = 0.0
        if avoid_points:
            for ax, ay in avoid_points:
                if ocean_dist(ap, (ax, ay)) < avoid_radius:
                    avoid_pen += 450.0
        cands.append((d + kind_bonus + avoid_pen, dm, ap))
    return _best_dock(cands, reachable)


@dataclass(frozen=True)
class LaunchTarget:
    """How to reach a chosen friendly Dockmaster on land before launching a ship."""
    dock: dict
    method: str              # "dtf_walk" (already at DTF GH) | "dtf_tome_recall" (recall via DTF dock tome)
    tome_serial: str | None = None
    tome_title: str | None = None
    tome_pos: tuple[int, int] | None = None
    rune_name: str | None = None
    landing: tuple[int, int] | None = None


def resolve_launch_dock(query: str | None = None, *, mem_con=None) -> LaunchTarget:
    """Resolve `--dock <name|id|dtf>` to a friendly Dockmaster + DTF library travel plan.

    - `None` / `'dtf'` / `'bigdockenergy'` -> DTF Guild House (`BigDockEnergy` at 4156, 1425).
    - Any other friendly dockmaster name/id (e.g. `'Winter Harbor'`, `'Shelter Island'`,
      `'pub_southreach_inn'`) -> matches the closest rune in DTF's `'Public Dockmasters'` or
      `'Alliance Dockmasters 2'` tomes so Logan can launch from any dockmaster in the library.
    """
    dms = dockmasters_mod.load_dockmasters(mem_con)
    q = (query or "dtf").strip().lower()
    if q in ("dtf", "guild", "bigdockenergy", "allied_dtf_gh"):
        dtf_dm = next((d for d in dms if d["id"] == "allied_dtf_gh"), None)
        if dtf_dm is None:
            raise DockError("DTF Guild House dockmaster (allied_dtf_gh) not found in dockmasters list")
        return LaunchTarget(dock=dtf_dm, method="dtf_walk", landing=DTF_LAUNCH_STAND)

    # Match dockmaster by exact id, exact name, or all query words
    hit = [d for d in dms if d["id"].lower() == q or d["name"].lower() == q]
    if not hit:
        words = q.split()
        hit = [d for d in dms if words and all(w in (d["name"] + " " + d["id"]).lower() for w in words)]
    if not hit:
        raise DockError(f"no friendly dockmaster matches {query!r}")
    if len(hit) > 1:
        # Prefer shortest exact-ish match or raise if genuinely ambiguous
        hit.sort(key=lambda d: len(d["name"]))
    dm = hit[0]
    if dm["id"] == "allied_dtf_gh":
        return LaunchTarget(dock=dm, method="dtf_walk", landing=DTF_LAUNCH_STAND)

    # Match closest rune in DTF's Public Dockmasters / Alliance Dockmasters 2 tomes
    dtf_rows = [r for r in places.runes("dtf") if r.get("tome_title") in DTF_DOCK_TOME_TITLES and r.get("x") is not None]
    best_rune = None
    best_d = 45.0
    for r in dtf_rows:
        d = math.hypot(r["x"] - dm["x"], r["y"] - dm["y"])
        if d < best_d:
            best_d = d
            best_rune = r
    if best_rune is None:
        raise DockError(f"dockmaster {dm['name']!r} ({dm['x']},{dm['y']}) has no matching rune in DTF dock tomes")
    tp = best_rune.get("tome_pos")
    return LaunchTarget(
        dock=dm,
        method="dtf_tome_recall",
        tome_serial=best_rune["tome"],
        tome_title=best_rune["tome_title"],
        tome_pos=(int(tp[0]), int(tp[1])) if tp and len(tp) >= 2 else None,
        rune_name=best_rune["name"],
        landing=(int(best_rune["x"]), int(best_rune["y"])),
    )


# ---------------------------------------------------------------- IO-agnostic Dockmaster flows
def eject_from_house(
    io,
    *,
    timeout_s: float = 2.0,
    human=None,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Exit the current house via self context menu -> Eject (cliloc 1060673), matched by cliloc so it never
    clicks Leave Party / Mastery Chain when already outside.
    At DTF Guild House, ejects straight from inside (4134, 1429) to outside the front steps (4140, 1453).

    The entry is read from the server's menu, so this is the Eject done by hand, and goes out as one: the
    right-click's 0x09 and 0xBF 0x13 back to back (ctl.context_menu_packets), the pick a reader's moment after the
    menu (the user's 5 Ejects by hand, 20261230_*: 0.68-1.10 s). His Eject.razor instead sends a bare 0xBF 0x13
    with the pick 0.04-0.06 s BEFORE the menu comes (18 Ejects, 20261226..1230): a blind index, which is what the
    cliloc match is here to avoid, so its bare request doesn't fit this flow. The waits hold through a world save."""
    human = human or _HUMAN
    st, _ = io.poll()
    w = st["world"]
    s = w.get("self") or {}
    me_ser = s.get("serial")
    if not me_ser:
        return {"ejected": False, "reason": "no_self", "state": st}
    me = combat._serial(me_ser)
    pos0 = (s.get("x"), s.get("y"))

    io.send(actions.single_click(me))
    io.send(actions.request_popup(me))
    wait = _Wait(io, timeout_s, clock)
    menu = None
    while not wait.over():
        sleep(0.1)
        st, evs = io.poll()
        wait.see(st, evs)
        for ev in reversed(evs):
            if ev.get("ev") == "popup" and ev.get("serial") is not None and combat._serial(ev["serial"]) == me:
                menu = ev
                break
        if menu is not None:
            break
    if menu is None:
        return {"ejected": False, "reason": "no_popup", "state": st}

    entry = next(
        (
            e for e in (menu.get("entries") or ())
            if e.get("cliloc") == CLILOC_EJECT and not ((e.get("flags") or 0) & 0x01)
        ),
        None,
    )
    if entry is None:
        return {"ejected": False, "reason": "not_in_house", "state": st}

    sleep(human.reaction("read"))
    io.send(actions.popup_selection(me, int(entry["index"])))
    wait = _Wait(io, timeout_s, clock)
    while not wait.over():
        sleep(0.1)
        st, evs = io.poll()
        wait.see(st, evs)
        s2 = (st.get("world") or {}).get("self") or {}
        pos1 = (s2.get("x"), s2.get("y"))
        if pos1 != pos0 and pos1[0] is not None:
            return {"ejected": True, "from": pos0, "to": pos1, "state": st}
    return {"ejected": False, "reason": "no_teleport", "state": st}


def open_dockmaster(
    io,
    *,
    max_range: int = DOCKMASTER_RANGE,
    timeout_s: float = 4.0,
    human=None,
    clock=time.monotonic,
    sleep=time.sleep,
) -> tuple[DockmasterGump, dict, list[dict]]:
    """Open the nearest Dockmaster NPC's gump `0xC3F338D5` as the stock client does.

    Within DOCKMASTER_DCLICK_RANGE and out of war mode: the double-click (0x06). In war mode the client's
    double-click on a mobile attacks (GameActions.DoubleClick sends 0x05, never 0x06), so there, beyond that range
    (Outlands ignores the 0x06; verified 181501 & 205751) and when the double-click opened nothing, the context menu:
    the right-click's 0x09 and 0xBF 0x13 back to back (ctl.context_menu_packets), then its Dockmaster entry
    (CLILOC_DOCKMASTER_MENU), picked only from the menu the server sent (0xBF 0x14) and at a reader's pace.
    DockError when no Dockmaster is near, no menu came within POPUP_WAIT_S, the menu lacks the entry, or no gump
    opened; a world save or a server hitch under way holds each of these waits until it ends (_Wait)."""
    human = human or _HUMAN
    st, evs = io.poll()
    world = st["world"]
    existing = find_dockmaster_gump(world)
    if existing is not None:
        return parse_dockmaster_gump(existing), st, evs

    dm = find_dockmaster_mobile(world, max_range=max_range)
    if dm is None:
        raise DockError(f"no dockmaster mobile within {max_range} tiles")
    s_me = world.get("self") or {}
    m_pos = (st.get("movement") or {}).get("pos")
    ref_x = m_pos[0] if (m_pos and len(m_pos) >= 2) else s_me.get("x")
    ref_y = m_pos[1] if (m_pos and len(m_pos) >= 2) else s_me.get("y")
    dm_dist = max(abs(dm[1]["x"] - ref_x), abs(dm[1]["y"] - ref_y)) if (ref_x is not None and ref_y is not None) else 0

    t_start = clock()
    all_evs = list(evs)
    menu = None

    def wait_gump(timeout: float, step: float) -> dict | None:
        """The Dockmaster gump once open, polled for `timeout` (a save or a hitch not counted); the Dockmaster's
        context menu seen on the way is kept."""
        nonlocal st, menu
        wait = _Wait(io, timeout, clock)
        while not wait.over():
            sleep(step)
            st, new = io.poll()
            all_evs.extend(new)
            wait.see(st, new)
            g = find_dockmaster_gump(st["world"])
            if g is not None:
                return g
            menu = next(
                (e for e in reversed(new)
                 if e.get("ev") == "popup" and e.get("serial") is not None and combat._serial(e["serial"]) == dm[0]),
                menu,
            )
            if menu is not None:
                return None
        return None

    if dm_dist <= DOCKMASTER_DCLICK_RANGE and not s_me.get("warmode"):
        io.send(actions.dclick(dm[0]))
        g = wait_gump(min(timeout_s, 1.2), 0.15)
        if g is not None:
            return parse_dockmaster_gump(g), st, all_evs

    io.send(actions.single_click(dm[0]))
    io.send(actions.request_popup(dm[0]))
    g = wait_gump(POPUP_WAIT_S, 0.1)
    if g is None and menu is None:
        raise DockError(f"dockmaster {dm[2]!r} sent no context menu within {POPUP_WAIT_S:.1f}s")
    if g is None:
        entry = next(
            (
                e for e in (menu.get("entries") or ())
                if e.get("cliloc") == CLILOC_DOCKMASTER_MENU and not ((e.get("flags") or 0) & 0x01)
            ),
            None,
        )
        if entry is None:
            raise DockError(f"dockmaster {dm[2]!r}: its context menu has no Dockmaster entry ({CLILOC_DOCKMASTER_MENU})")
        sleep(human.reaction("read"))
        io.send(actions.popup_selection(dm[0], int(entry["index"])))
        menu = None
        g = wait_gump(max(1.5, timeout_s - (clock() - t_start)), 0.15)
    if g is not None:
        return parse_dockmaster_gump(g), st, all_evs
    raise DockError(f"dockmaster {dm[2]!r} did not open gump 0x{GUMP_DOCKMASTER:08X} within {timeout_s:.1f}s")


def _build_ground_los_index(world: dict | None, umap: uomap.UoMap) -> dict[tuple[int, int], list[tuple[int, int]]]:
    """Expand dynamic ground items and player house multis (`data_type == 2`) into tile `(graphic, z)`
    lists so `_open_sky_los` sees guild-house walls/roofs just like map statics."""
    if not world:
        return {}
    g_idx: dict[tuple[int, int], list[tuple[int, int]]] = {}
    for x, y, g, z, is_m in pathfind.ground_items((world.get("items") or {}).values()):
        if x is None or g is None:
            continue
        z = z or 0
        if is_m:
            for dx, dy, dz, pg in uomap.multi_components(g, umap.root):
                g_idx.setdefault((x + dx, y + dy), []).append((pg, z + dz))
        else:
            g_idx.setdefault((x, y), []).append((g, z))
    return g_idx


def _water_target_z_and_graphic(umap: uomap.UoMap | None, td, wx: int, wy: int) -> tuple[int, int]:
    """Return `(z, graphic)` for a `0x6C` water target at `(wx, wy)`.
    Coastal water tiles have underwater land at `z=-15` covered by a water static (`0x1796..0x17B2`,
    `WET`, `z=-5`): targeting `graphic=0` hits the `-15` seabed and fails LOS, while sending the
    water static's graphic targets the `-5` surface (verified live 20261230_205751 & 20261231_114611)."""
    if umap is None:
        return -5, 0
    for s in umap.statics(wx, wy):
        it = td.item(s.graphic) if td is not None else None
        is_water = (0x1796 <= s.graphic <= 0x17B2) or (it is not None and bool(it.flags & uomap.WET))
        if is_water:
            return int(s.z), int(s.graphic)
    _, lz = umap.land(wx, wy)
    return int(lz), 0


def _open_sky_los(
    umap: uomap.UoMap,
    td,
    x0: int,
    y0: int,
    x1: int,
    y1: int,
    ground_idx: dict[tuple[int, int], list[tuple[int, int]]] | None = None,
) -> bool:
    """True when no wall, roof, tree (`IMPASSABLE` height >= 8), or non-surface `NOSHOOT` blocker
    in map statics OR live house multis/ground items obstructs `(x0,y0) -> (x1,y1)`."""
    steps = max(abs(x1 - x0), abs(y1 - y0), 1)
    for i in range(0, steps):
        x = int(round(x0 + (x1 - x0) * i / steps))
        y = int(round(y0 + (y1 - y0) * i / steps))
        for s in umap.statics(x, y):
            it = td.item(s.graphic)
            fl = it.flags
            top = s.z + max(it.height, 1)
            if (fl & (uomap.WALL | uomap.ROOF)) and top >= 4:
                return False
            if (fl & uomap.NOSHOOT) and not (fl & uomap.SURFACE) and top >= 4:
                return False
            if i > 0 and (fl & uomap.IMPASSABLE) and not (fl & uomap.WET) and it.height >= 8 and top >= 6:
                return False
        if ground_idx:
            for g, z in ground_idx.get((x, y), ()):
                it = td.item(g)
                if it is None:
                    continue
                fl = it.flags
                top = z + max(it.height, 1)
                if (fl & (uomap.WALL | uomap.ROOF)) and top >= 4:
                    return False
                if (fl & uomap.NOSHOOT) and not (fl & uomap.SURFACE) and top >= 4:
                    return False
                if i > 0 and (fl & uomap.IMPASSABLE) and not (fl & uomap.WET) and it.height >= 8 and top >= 6:
                    return False
    return True


def find_launch_stand_tile(
    pos: tuple[int, int, int],
    dm_pos: tuple[int, int],
    ocean_map: OceanMap | None,
    *,
    world: dict | None = None,
    max_dm_dist: int = 12,
    min_current_hits: int = 10,
) -> tuple[int, int] | None:
    """Find a reachable pier/shore tile within `max_dm_dist` of the Dockmaster that has unobstructed
    static+multi LOS to sailable water within Outlands' ship-placement range (5..8.6 tiles).
    Returns `None` if current `pos` already has >= `min_current_hits` clear in-range water tiles."""
    if ocean_map is None:
        return None
    try:
        walk = pathfind.Walkers().get(
            0,
            ground=pathfind.ground_items((world.get("items") or {}).values()) if world else (),
            inside=(int(pos[0]), int(pos[1]), int(pos[2])),
        )
    except Exception:
        return None
    umap = walk.m            # the one map this search opens; closed when it returns
    try:
        td = walk.td
        g_idx = _build_ground_los_index(world, umap)
        px, py, pz = int(pos[0]), int(pos[1]), int(pos[2])
        dm_x, dm_y = int(dm_pos[0]), int(dm_pos[1])

        def _los_hits(sx: int, sy: int) -> int:
            n = 0
            for wy in range(sy - 8, sy + 9):
                for wx in range(sx - 8, sx + 9):
                    d = max(abs(wx - sx), abs(wy - sy))
                    if d < 5 or math.hypot(wx - sx, wy - sy) > 8.6:
                        continue
                    if ocean_map.is_sailable(wx, wy, 1) and _open_sky_los(umap, td, sx, sy, wx, wy, g_idx):
                        n += 1
            return n

        if _los_hits(px, py) >= min_current_hits:
            return None

        q = deque([(px, py, pz)])
        seen = {(px, py): pz}
        best = None
        best_key = (0, 999)
        while q:
            x, y, z = q.popleft()
            if z >= 0 and max(abs(x - dm_x), abs(y - dm_y)) <= max_dm_dist:
                hits = _los_hits(x, y)
                if hits > 0:
                    key = (-hits, max(abs(x - px), abs(y - py)))
                    if best is None or key < best_key:
                        best_key = key
                        best = (x, y)
            for d in range(8):
                res = walk.can_walk(x, y, z, d)
                if res is None:
                    continue
                nx, ny, nz = res
                if nz < 0 or (nx, ny) in seen or max(abs(nx - dm_x), abs(ny - dm_y)) > max_dm_dist + 2:
                    continue
                seen[(nx, ny)] = nz
                q.append((nx, ny, nz))
        return best
    finally:
        umap.close()


def launch_water_candidates(
    pos: tuple[float, float],
    ocean_map: OceanMap | None,
    *,
    world: dict | None = None,
    dm_pos: tuple[float, float] | None = None,
    min_dist: int = 5,
    max_dist: int = 9,
    max_euclid: float = 8.9,
    max_dm_dist: int = 14,
    limit: int = 24,
) -> list[tuple[int, int]]:
    """Well-spaced static+multi LOS-clear sailable water tiles within Outlands' ship-placement range.
    Live DTF & Saltshore captures verified Outlands rejects placements > ~8.6 tiles from player
    (DTF (4156,1419)->(4155,1412) eu=7.1 and (4157,1420)->(4153,1414) eu=7.2 launched;
    (4158,1423)->(4149..4158,1414) eu=9..12.7 all returned 'That location is too far away.')."""
    px, py = int(round(pos[0])), int(round(pos[1]))
    if ocean_map is None:
        return [(px + dx, py + dy) for dx, dy in (
            (0, -7), (0, 7), (7, 0), (-7, 0), (6, -6), (-6, -6), (6, 6), (-6, 6),
        )]
    umap = None              # the map this call opens (closed below); `los_map`: it, once the LOS data loaded too
    los_map = None
    td = None
    g_idx = None
    try:
        umap = uomap.UoMap(0)
        td = uomap.tiledata()
        g_idx = _build_ground_los_index(world, umap)
        los_map = umap
    except Exception:
        los_map = None
    dmx = int(round(dm_pos[0])) if dm_pos is not None else None
    dmy = int(round(dm_pos[1])) if dm_pos is not None else None
    scored: list[tuple[int, int, int, int, float, int, int, int]] = []
    try:
        for dy in range(-max_dist, max_dist + 1):
            for dx in range(-max_dist, max_dist + 1):
                d = max(abs(dx), abs(dy))
                eu = math.hypot(dx, dy)
                if d < min_dist or d > max_dist or eu > max_euclid:
                    continue
                x, y = px + dx, py + dy
                if not ocean_map.is_sailable(x, y, 1):
                    continue
                # Strictly filter out tiles blocked by walls/roofs/multis when map is available
                if los_map is not None and not _open_sky_los(los_map, td, px, py, x, y, g_idx):
                    continue
                in_sweet_range = 0 if eu <= 8.5 else 1
                dm_tier = 0
                if dmx is not None and dmy is not None:
                    d_dm = max(abs(x - dmx), abs(y - dmy))
                    if d_dm > max_dm_dist:
                        dm_tier = 2
                    elif d_dm > 13:
                        dm_tier = 1
                clr = 3 if ocean_map.is_sailable(x, y, 3) else (2 if ocean_map.is_sailable(x, y, 2) else 1)
                # Prefer sweet range (<=8.5 euclid), within Dockmaster range (<=13t), wider clearance, ~7.2t from player
                scored.append((in_sweet_range, dm_tier, 0 if clr >= 2 else 1, -clr, abs(eu - 7.2), d, x, y))
    finally:
        if umap is not None:
            umap.close()
    scored.sort()
    chosen: list[tuple[int, int]] = []
    for _, _, _, _, _, _, x, y in scored:
        if all(max(abs(x - cx), abs(y - cy)) >= 2 for cx, cy in chosen):
            chosen.append((x, y))
            if len(chosen) >= limit:
                break
    return chosen


def _water_targets(tiles: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """`(z, graphic)` of each water tile's `0x6C` target (_water_target_z_and_graphic), read from one map opened
    and closed here; `(-5, 0)` each when the map can't be read."""
    try:
        umap = uomap.UoMap(0)
    except Exception:
        return [(-5, 0)] * len(tiles)
    try:
        td = uomap.tiledata()
        return [_water_target_z_and_graphic(umap, td, x, y) for x, y in tiles]
    except Exception:
        return [(-5, 0)] * len(tiles)
    finally:
        umap.close()


def launch_ship(
    io,
    ship_name: str = "Prom Night",
    *,
    ocean_map: OceanMap | None = None,
    max_cooldown_wait_s: float = 210.0,
    on_wait=None,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Open the nearby Dockmaster and launch `ship_name`, waiting out the 3-minute post-travel
    cooldown if required and answering the `0x6C` water-placement cursor (cliloc 502482).
    The server closes the gump itself with "You launch the ship." (every launch of 20261230_*); a launch given up
    (DockError) closes the gump the server sent back with its last answer. Before giving up, the state is read once
    more: a ship on the very tile asked for that was not there before is ours (18 of 18 launches of 20261230_* to
    20270101_140933), whatever became of the line. Logan stands on the shore yet: `[Embark` (startup_ship) boards it."""
    want = ship_name.strip().lower()
    asked: list[tuple[int, int]] = []             # the tiles asked for so far
    moored: set[str] = set()                      # the ships that lay there before

    def ships(world: dict) -> dict[str, tuple]:
        return {k: (it.get("x"), it.get("y")) for k, it in (world.get("items") or {}).items()
                if it.get("data_type") == 2 and it.get("container") is None and (it.get("graphic") or 0) < fc.SHIP_MULTI_MAX}

    def gave_up(why: str) -> dict:
        """The result when the ship lies there after all; else DockError(why), the gump closed."""
        st_now = _close_dockmaster_gump(io, clock=clock, sleep=sleep)
        if any(at in asked and k not in moored for k, at in ships(st_now["world"]).items()):
            return {"ok": True, "ship": ship_name, "state": st_now}
        raise DockError(why)

    t_start = clock()
    candidates: list[tuple[int, int]] | None = None
    cand_targets: list[tuple[int, int]] = []      # (z, graphic) of each candidate's 0x6C target
    cand_idx = 0

    while True:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        ship = next((s for s in dm_gump.ships if want in s.name.lower()), None)
        if ship is None:
            names = [s.name for s in dm_gump.ships]
            return gave_up(f"ship {ship_name!r} not in Dockmaster list (found: {names})")

        prev_cur = (st["world"].get("target") or {}).get("cursor_id") if (st["world"].get("target") or {}).get("active") else None
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, ship.launch_button, dm_gump.layout, dm_gump.lines,
        ))
        wait = _Wait(io, 4.5, clock)
        cooldown_s: float | None = None
        targeted_cursor: int | None = prev_cur
        placement_rejected = False
        while not wait.over():
            sleep(0.2)
            st, evs = io.poll()
            wait.see(st, evs)
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                txt = ev.get("text") or ""
                low = txt.lower()
                if "you launch the ship" in low:
                    return {"ok": True, "ship": ship.name, "state": st}
                if "traveled too recently" in low or "must wait" in low:
                    cooldown_s = parse_wait_seconds(txt) or 15.0
                    break
                if targeted_cursor is not None and (
                    "that location" in low or "cannot place" in low or "cannot be placed" in low
                    or "try another location" in low or "blocked" in low
                    or "too far" in low or "line of sight" in low
                ):
                    placement_rejected = True
                    break
            if cooldown_s is not None or placement_rejected:
                break
            # Also succeed if self is now carried inside a boat (0xF6)
            me_key = (st["world"].get("self") or {}).get("serial")
            if me_key and any(me_key in (b.get("passengers") or ()) for b in (st["world"].get("boats") or {}).values()):
                return {"ok": True, "ship": ship.name, "state": st}
            # Answer server's 0x6C ground target cursor ("Where do you wish to place the ship?")
            cur = st["world"].get("target") or {}
            if cur.get("active") and cur.get("cursor_id") is not None and cur["cursor_id"] != targeted_cursor:
                if candidates is None:
                    s_pos = st["world"].get("self") or {}
                    m_pos = (st.get("movement") or {}).get("pos")
                    ref = (m_pos[0], m_pos[1]) if (m_pos and len(m_pos) >= 2) else (s_pos.get("x") or 0, s_pos.get("y") or 0)
                    dm_now = find_dockmaster_mobile(st["world"], ref)
                    dm_xy = (dm_now[1]["x"], dm_now[1]["y"]) if dm_now is not None else None
                    candidates = launch_water_candidates(ref, ocean_map, world=st["world"], dm_pos=dm_xy)
                    cand_targets = _water_targets(candidates) if ocean_map is not None else [(-5, 0)] * len(candidates)
                if cand_idx >= len(candidates):
                    return gave_up(f"all {len(candidates)} water placement tiles rejected for {ship.name!r}")
                wx, wy = candidates[cand_idx]
                wz, wgr = cand_targets[cand_idx]
                cand_idx += 1
                targeted_cursor = cur["cursor_id"]
                if not asked:
                    moored.update(ships(st["world"]))
                asked.append((wx, wy))
                io.send(actions.target_xyz(targeted_cursor, wx, wy, wz, wgr, cur.get("cursor_type") or 0))
                wait.end = max(wait.end, clock() + 3.5)

        if placement_rejected:
            sleep(0.6)
            continue

        if cooldown_s is None:
            return gave_up(f"no launch confirmation or cooldown after clicking Launch ({ship.launch_button})")
        if (clock() - t_start) + cooldown_s > max_cooldown_wait_s:
            return gave_up(f"launch cooldown ({cooldown_s:.0f}s) exceeds budget ({max_cooldown_wait_s:.0f}s)")

        # Wait out cooldown in short slices so caller can run speech_guard / stop checks
        until = clock() + cooldown_s + 1.0
        while clock() < until:
            rem = max(0.0, until - clock())
            sleep(min(1.0, rem))
            st, evs = io.poll()
            if on_wait is not None:
                on_wait(rem, st, evs)


def _ship_footprint(x: int, y: int, multi_id: int) -> set[tuple[int, int]]:
    """The tiles ship multi `multi_id` at (x, y) covers: its pieces (the client's multi.mul,
    uomap.multi_components), each row filled from its first piece to its last. The Hold's hatch and the mast are
    items of their own standing in holes of the piece list (a Medium Dragonship facing north, 0x0C: row -4 has
    pieces at -1 and +1 and the hatch between them), so the pieces alone would leave the hatch off its own ship."""
    rows: dict[int, list[int]] = {}
    for dx, dy, _dz, _g in uomap.multi_components(multi_id):
        rows.setdefault(dy, []).append(dx)
    return {(x + dx, y + dy) for dy, dxs in rows.items() for dx in range(min(dxs), max(dxs) + 1)}


def find_own_hold(world: dict, pos: tuple[int, int] | None = None) -> int | None:
    """The Hold hatch of the ship we are aboard, or None: never merely the nearest hatch. A ship moored alongside
    has a hatch of its own, which can lie nearer than ours (we stand astern, ours is at the bow, 7 tiles off;
    the neighbour's 5), and another captain's Hold is not ours to open.

    The ship is the one whose 0xF6 carries us (_own_boat) and the hatch the one that 0xF6 lists among what it
    carries. A ship that hasn't moved since we boarded has sent no 0xF6: then the ship is the multi whose
    footprint (_ship_footprint) is under `pos` (default: world.self), and the hatch the one lying on that
    footprint. None when we stand on no ship the world model has, or it has no hatch of that ship yet."""
    items = world.get("items") or {}
    boats = world.get("boats") or {}
    labels = world.get("labels") or {}

    def footprint(key: str) -> set[tuple[int, int]] | None:
        it = items.get(key) or {}
        g, at = it.get("graphic"), boats.get(key) or it
        if it.get("container") is not None or it.get("data_type") != 2 or g is None or g >= fc.SHIP_MULTI_MAX:
            return None
        if at.get("x") is None or at.get("y") is None:
            return None
        return _ship_footprint(int(at["x"]), int(at["y"]), int(g))

    ship = _own_boat(world)
    if ship is not None:
        listed = fs.find_hold(world, combat._serial(ship), None)
        if listed is not None:
            return listed
        deck = footprint(ship)
    else:
        if pos is None:
            s = world.get("self") or {}
            pos = (s.get("x"), s.get("y"))
        deck = next((tiles for tiles in map(footprint, list(items)) if tiles and tuple(pos) in tiles), None)
    if not deck:
        return None
    hatches = sorted(
        combat._serial(k) for k, it in items.items()
        if it.get("container") is None and (it.get("x"), it.get("y")) in deck
        and (it.get("graphic") in fs.HOLD_HATCH_GRAPHICS
             or "ship's hold" in (it.get("name") or labels.get(k) or "").lower())
    )
    return hatches[0] if hatches else None


def startup_ship(io, *, gap_s: float = STARTUP_GAP_S, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Run the `Minimum Viable Pooner - Boat Startup` command sequence, open Ship's Hold,
    and verify Spyglass Continuous Search is active. The commands go out at the macro's pace: at least `gap_s`
    apart, with a spread (_script_gap); the Hold's double-click and the Spyglass's an item-use gap apart.
    `hold` in the result is the Hold of the ship we are aboard (find_own_hold), the only one double-clicked;
    None, and no double-click, when that ship or its hatch can't be told yet."""
    st0, _ = io.poll()
    open_gids = {
        combat._serial(g["gump_id"])
        for g in ((st0.get("world") or {}).get("gumps") or ())
        if g.get("open") and g.get("gump_id") is not None
    }
    for cmd in STARTUP_COMMANDS:
        gid = _STARTUP_GUMP_BY_CMD.get(cmd)
        if gid is not None and gid in open_gids:
            continue
        io.send(actions.say_ascii(cmd))
        sleep(_script_gap(gap_s))
    st, _ = io.poll()
    w = st["world"]
    s = w.get("self") or {}
    me = combat._serial(s["serial"]) if s.get("serial") else None
    m_pos = (st.get("movement") or {}).get("pos")
    here = (int(m_pos[0]), int(m_pos[1])) if (m_pos and len(m_pos) >= 2) else None

    # Open Ship's Hold once so contents are populated in StateStore
    hold = find_own_hold(w, here)
    if hold is not None:
        io.send(actions.dclick(hold))
        sleep(_script_gap(ITEM_USE_GAP_S))
        st, _ = io.poll()
        w = st["world"]

    # Ensure Spyglass is open with Continuous Search enabled (button 12)
    spy_g = fs.find_spyglass_gump(w)
    if spy_g is None and me is not None:
        spies = healing.in_pack(w, me, fs.SPYGLASS_GRAPHIC)
        if spies:
            io.send(actions.dclick(spies[0][0]))
            deadline = clock() + 3.0
            while clock() < deadline:
                sleep(0.2)
                st, _ = io.poll()
                spy_g = fs.find_spyglass_gump(st["world"])
                if spy_g is not None:
                    break
    if spy_g is not None:
        parsed = fs.parse_spyglass_gump(spy_g)
        if not parsed.continuous:
            io.send(actions.gump_reply(
                parsed.serial, fs.GUMP_SPYGLASS, parsed.toggle_continuous_button,
                spy_g.get("layout") or "", spy_g.get("lines") or (),
            ))
            sleep(0.35)
            st, _ = io.poll()
    return {"hold": hold, "spyglass_open": spy_g is not None, "state": st}


def _close_dockmaster_gump(io, *, human=None, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Close the Dockmaster gump the server sent back with its answer (it re-sends 0xC3F338D5 with every button's
    reply but "too far away": 20261230_*), as the client's right-click does (0xB1, button 0), so no later
    open_dockmaster answers a gump of a Dockmaster left behind. Returns the state after it."""
    end = clock() + 0.4
    st, _ = io.poll()
    g = find_dockmaster_gump(st["world"])
    while g is None and clock() < end:
        sleep(0.1)
        st, _ = io.poll()
        g = find_dockmaster_gump(st["world"])
    if g is not None:
        sleep((human or _HUMAN).reaction("read"))
        io.send(actions.gump_reply(
            combat._serial(g["serial"]), GUMP_DOCKMASTER, 0, g.get("layout") or "", g.get("lines") or (),
        ))
        st, _ = io.poll()
    return st


def send_shipping_crate(
    io,
    *,
    max_wait_s: float = 18.0,
    keep_open: bool = False,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Click `Shipping Crate` (button 8, 250 gp from the bank box) on the nearby Dockmaster to teleport Ship's
    Hold loot to Logan's House Shipping Crate tile without docking the ship.

    Returns `{"ok": True, "message", "state"}` once the server confirms the crate; `{"ok": False, "empty": True,
    "reason": "empty", ...}` when the Hold has nothing to send (CRATE_EMPTY_TEXT) and `{"ok": False, "no_gold":
    True, "reason": "no_gold", ...}` when the bank can't pay: no crate went out, and the ship is where it was.
    The Dockmaster gump the server sends back with its answer is closed before returning (`keep_open=True` leaves
    it for a Dock Ship click that follows at once). DockTooFarError on "too far away"; DockError, with the
    server's lines, on any other answer or none within REPLY_WAIT_S (a world save under way not counted: the
    server answers the click at its end)."""
    deadline = clock() + max_wait_s

    def done(res: dict) -> dict:
        if not keep_open or not res["ok"]:
            res["state"] = _close_dockmaster_gump(io, clock=clock, sleep=sleep)
        return res

    while clock() < deadline:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        if not dm_gump.can_shipping_crate:
            _close_dockmaster_gump(io, clock=clock, sleep=sleep)
            raise DockError("Dockmaster gump has no Shipping Crate button (not onboard or out of range?)")
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, BTN_SHIPPING_CRATE, dm_gump.layout, dm_gump.lines,
        ))
        wait_s = None
        heard: list[str] = []
        wait = _Wait(io, REPLY_WAIT_S, clock)
        while not wait.over():
            sleep(0.2)
            st, evs = io.poll()
            wait.see(st, evs)
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                txt = ev.get("text") or ""
                low = txt.lower()
                if "shipping crate is now at your house" in low or "hold contents transported" in low:
                    return done({"ok": True, "message": txt, "state": st})
                if CRATE_EMPTY_TEXT in low:
                    return done({"ok": False, "empty": True, "reason": "empty", "message": txt, "state": st})
                system = ev.get("name") in (None, "System")      # not a player's or the guild chat's line
                if system and _CRATE_NO_GOLD_RE.search(txt):
                    return done({"ok": False, "no_gold": True, "reason": "no_gold", "message": txt, "state": st})
                if "too far away" in low or "must be closer" in low:
                    raise DockTooFarError(txt)
                if "must wait" in low:
                    wait_s = parse_wait_seconds(txt) or 2.0
                    break
                if system:
                    heard.append(txt)
            if wait_s is not None:
                break
        if wait_s is not None:
            sleep(min(wait_s + 0.5, max(0.0, deadline - clock())))
            continue
        _close_dockmaster_gump(io, clock=clock, sleep=sleep)
        raise DockError(f"no Shipping Crate confirmation from server (heard: {heard})")
    _close_dockmaster_gump(io, clock=clock, sleep=sleep)
    raise DockError(f"Shipping Crate timed out after {max_wait_s:.0f}s")


def _own_boat(world: dict) -> str | None:
    """The key of the boat the world model has us aboard (world.boats' passengers), None when aboard none."""
    me_key = (world.get("self") or {}).get("serial")
    if not me_key:
        return None
    return next((k for k, b in (world.get("boats") or {}).items() if me_key in (b.get("passengers") or ())), None)


def dock_ship(io, *, max_wait_s: float = 20.0, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Click `Dock Ship` (button 7) on the nearby Dockmaster, waiting out the stationary/combat timer.
    The gump the server sends back with its answer (also with "You dock the ship ...": 20261230_*) is closed on
    every way out, so no later open_dockmaster answers this Dockmaster's gump from somewhere else.

    The server's line is waited for REPLY_WAIT_S, a world save under way not counted (it answers the click at
    the save's end). Before giving up, the state is read once more: the ship we stood on gone from the world
    model is the ship docked, whatever became of the line (`message` None then)."""
    deadline = clock() + max_wait_s
    boat = None

    def docked(message: str | None) -> dict:
        return {"ok": True, "message": message, "state": _close_dockmaster_gump(io, clock=clock, sleep=sleep)}

    def gave_up(why: str) -> dict:
        """The result when the ship we were aboard is gone after all; else DockError(why), the gump closed."""
        st_now, _ = io.poll()
        if boat is not None and boat not in (st_now["world"].get("boats") or {}):
            return docked(None)
        _close_dockmaster_gump(io, clock=clock, sleep=sleep)
        raise DockError(why)

    while clock() < deadline:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        boat = _own_boat(st["world"]) or boat
        if not dm_gump.can_dock:
            return gave_up("Dockmaster gump has no Dock Ship button")
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, BTN_DOCK_SHIP, dm_gump.layout, dm_gump.lines,
        ))
        wait_s = None
        wait = _Wait(io, REPLY_WAIT_S, clock)
        while not wait.over():
            sleep(0.2)
            st, evs = io.poll()
            wait.see(st, evs)
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                txt = ev.get("text") or ""
                low = txt.lower()
                if "you dock the ship at the dockmaster" in low:
                    return docked(txt)
                if "too far away" in low or "must be closer" in low:
                    raise DockTooFarError(txt)
                if "not been stationary long enough" in low or "must wait" in low:
                    wait_s = parse_wait_seconds(txt) or 2.0
                    break
            if wait_s is not None:
                break
        if wait_s is not None:
            sleep(min(wait_s + 0.6, max(0.0, deadline - clock())))
            continue
        return gave_up("no Dock Ship confirmation from server")
    return gave_up(f"Dock Ship timed out after {max_wait_s:.0f}s")


# ---------------------------------------------------------------- Home Shipping Crates & Supply check
def find_home_shipping_crates(world: dict, crate_tile: tuple[int, int] = HOME_SHIPPING_CRATE_TILE, *, max_dist: int = 3) -> list[int]:
    """Find Shipping Crate ground containers sitting inside Logan's House near the Shipping Crate tile."""
    out = []
    for k, it in (world.get("items") or {}).items():
        if it.get("container") is not None or it.get("data_type") == 2:
            continue
        x, y = it.get("x"), it.get("y")
        if x is None or y is None or max(abs(x - crate_tile[0]), abs(y - crate_tile[1])) > max_dist:
            continue
        nm = (it.get("name") or (world.get("labels") or {}).get(k) or "").lower()
        g = it.get("graphic")
        if "shipping crate" in nm or (g in CRATE_GRAPHICS and ("crate" in nm or "item" in nm or not nm)):
            out.append(combat._serial(k))
    return sorted(out)


@dataclass(frozen=True)
class SupplyReport:
    ok: bool
    missing: list[str]
    counts: dict[str, int]


def supply_check(
    world: dict,
    me: int,
    *,
    min_spyglasses: int = 1,
    min_leather_nets: int = 1,
    min_repair_kits: int = 1,
    min_bandages: int = 20,
    min_heal_pots: int = 5,
    min_cure_pots: int = 3,
    min_scissors: int = 0,
) -> SupplyReport:
    """Check whether Logan has enough fishing/survival supplies to continue sailing.
    `min_scissors` > 0 (a shift that cuts exotic fish) also counts the scissors (0x0F9F) in the pack and reports
    them missing below it."""
    def _qty(graphic: int) -> int:
        return sum(int(it.get("amount") or 1) for _, it in healing.in_pack(world, me, graphic))

    counts = {
        "spyglasses": len(healing.in_pack(world, me, fs.SPYGLASS_GRAPHIC)),
        "leather_nets": fs.count_leather_nets(world, me),
        "repair_kits": _qty(fc.REPAIR_KIT_GRAPHIC),
        "bandages": _qty(fc.BANDAGE_GRAPHIC),
        "heal_pots": _qty(healing.HEAL_POTION_GRAPHIC),
        "cure_pots": _qty(healing.CURE_POTION_GRAPHIC),
        "weapon": int(fc.has_weapon_equipped(world, me) or fc.find_fishing_weapon_in_pack(world, me) is not None),
    }
    floors = [
        ("spyglasses", min_spyglasses),
        ("leather_nets", min_leather_nets),
        ("repair_kits", min_repair_kits),
        ("bandages", min_bandages),
        ("heal_pots", min_heal_pots),
        ("cure_pots", min_cure_pots),
        ("weapon", 1),
    ]
    if min_scissors > 0:
        counts["scissors"] = len(healing.in_pack(world, me, fs.SCISSORS_GRAPHIC))
        floors.append(("scissors", min_scissors))
    missing = [f"{k} ({counts[k]}<{lo})" for k, lo in floors if counts[k] < lo]
    return SupplyReport(ok=(len(missing) == 0), missing=missing, counts=counts)


def _open_container_wait(io, serial: int, *, timeout_s: float = 2.4, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Double-click container `serial` and wait until it appears in `world['containers']`,
    re-clicking once after 0.8 s if Outlands' object-use cooldown dropped the first click.
    A world save or a server hitch under way counts for neither time (_Wait): the server opens the container at
    its end, and no second click goes out into it."""
    st, _ = io.poll()
    ck = f"0x{serial:08X}"
    if ck in (st["world"].get("containers") or ()):
        return st
    io.send(actions.dclick(serial))
    wait = _Wait(io, timeout_s, clock)
    reclick = _Wait(io, 0.8, clock)
    retried = False
    while not wait.over():
        sleep(0.15)
        st, evs = io.poll()
        wait.see(st, evs)
        reclick.see(st, evs)
        if ck in (st["world"].get("containers") or ()):
            sleep(0.6)   # respect Outlands ~0.6s object-use cooldown before the next container open
            return st
        if not retried and reclick.over():
            io.send(actions.dclick(serial))
            retried = True
    return st


def paced_drag_drop(
    io,
    serial: int,
    amount: int,
    dest: int,
    *,
    tries: int = LIFT_TRIES,
    human=None,
    events: list | None = None,
    clock=time.monotonic,
    sleep=time.sleep,
) -> bool:
    """Drag `amount` of item `serial` into container `dest` as the stock client does, at a player's pace: the lift
    (0x07), a drag's pause while the server's answer to the lift is watched, the drop (0x08, auto position), and
    the rest of LIFT_GAP_S (plus a human's spread) from the lift, so a caller's next lift is never too soon for the
    server. The one drag-drop of the fishing/boating subsystem: every loop over several items goes through it,
    with no sleep of its own between items.

    True once the lift was taken, the drop sent and DROP_SETTLE_S gone by without the server refusing it. False
    when the server refused the lift (0x27, or its "You must wait another moment ..." line): NO drop goes out for
    a refused lift (the client holds nothing), one refused for coming too soon (reason LIFT_REASON_WAIT) is lifted
    again after the gap, `tries` lifts in all, any other refusal ends it at once. False too when the server
    refused the drop (a full container: "That container cannot hold more items."): it sends the item back into
    the container it came from, which is what is watched for (the item seen again there, not in `dest`); that is
    not tried again. Either way the item is then where it was and nothing is held: the caller must not count
    it, or anything holding it, as moved.
    A world save (its line heard, or `io.save_t0`) holds the lift, and the drop until the save's end shows whether
    the lift was taken. `events`: a list that receives every world event polled here (the caller's speech guard)."""
    human = human or _HUMAN
    saving = getattr(io, "save_t0", None) is not None
    save_end = clock() + WORLD_SAVE_MAX_S
    world: dict = {}
    origin = _UNKNOWN            # the container the item lies in before the lift (None: on the ground)
    dropped = False

    def container_of(holder: dict):
        return None if holder.get("container") is None else combat._serial(holder["container"])

    def watch(until: float) -> str | None:
        """Poll until `until` (and a world save's end): "wait" / "refused" as soon as the server refuses the lift,
        "bounced" as soon as it sends the dropped item back where it came from."""
        nonlocal saving, save_end, world
        while True:
            st, evs = io.poll()
            world = st.get("world") or {}
            if events is not None:
                events.extend(evs)
            for ev in evs:
                kind = world_save(ev)
                if kind == "start":
                    saving, save_end = True, clock() + WORLD_SAVE_MAX_S
                elif kind == "done":       # the server answers what it got during the save right after it
                    saving, until = False, max(until, clock() + LIFT_HOLD_MIN_S)
            rejects = [ev for ev in evs if ev.get("ev") == "lift_reject"]
            too_soon = any(
                ev.get("ev") == "speech_heard" and (ev.get("text") or "").strip() == combat.TEXT_LIFT_WAIT
                for ev in evs
            )
            if too_soon or any(ev.get("reason") == LIFT_REASON_WAIT for ev in rejects):
                return "wait"
            if rejects:
                return "refused"
            if dropped and origin is not _UNKNOWN and origin != dest and any(
                ev.get("ev") == "item_seen" and ev.get("serial") is not None
                and combat._serial(ev["serial"]) == serial and container_of(ev) == origin
                for ev in evs
            ):
                return "bounced"
            rem = until - clock()
            if rem <= 0 and not (saving and clock() < save_end):
                return None
            sleep(0.1 if rem <= 0 else min(0.1, max(rem, 0.02)))

    for attempt in range(1, tries + 1):
        dropped = False
        watch(clock())                    # what came before this lift isn't its answer; a save under way ends first
        item = (world.get("items") or {}).get(f"0x{serial:08X}")
        if item is not None:
            origin = container_of(item)
        io.send(actions.lift(serial, amount))
        t_lift = clock()
        hold = min(max(human.reaction("drag"), LIFT_HOLD_MIN_S), LIFT_HOLD_MAX_S)
        verdict = watch(t_lift + hold)
        if verdict is None:
            io.send(actions.drop(serial, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=dest))
            dropped = True
            verdict = watch(max(t_lift + LIFT_GAP_S + 0.3 * human.reaction("drag"), clock() + DROP_SETTLE_S))
            if verdict is None:
                return True
        if verdict != "wait" or attempt == tries:
            return False
        sleep(LIFT_GAP_S + 0.3 * human.reaction("drag"))
    return False


def _name_unnamed_nets(io, world: dict, roots: list[int], *, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Ask the server for the names of the fishing nets (0x0DCA) under `roots` the world model has none for, as the
    client's hover does (actions.item_query, dropoff.NAME_BATCH serials a query, each answered by a `names` event),
    and return the world with them. The server names an item only when asked, and a crafted net of a coloured
    leather ("exceptional bronzehide fishing net", 20261230_*) shares the graphic and has a hue like a Special
    Fishing Net ("special fishing net", "special fishing net : 3"): only the name tells them apart."""
    items = world.get("items") or {}
    labels = world.get("labels") or {}
    ask = sorted({
        combat._serial(k)
        for root in roots
        for k, it in combat.pack_items(items, root)
        if it.get("graphic") == fs.NET_GRAPHIC and not it.get("name") and not labels.get(k)
    })
    if not ask:
        return world
    for i in range(0, len(ask), dropoff.NAME_BATCH):
        batch = set(ask[i:i + dropoff.NAME_BATCH])
        io.send(actions.item_query(*ask[i:i + dropoff.NAME_BATCH]))
        wait = _Wait(io, dropoff.NAME_WAIT_S, clock)      # a world save holds it: the names come at its end
        answered = False
        while not answered and not wait.over():
            sleep(0.05)
            st, evs = io.poll()
            wait.see(st, evs)
            answered = any(
                ev.get("ev") == "names"
                and any(combat._serial(e.get("serial") or 0) in batch for e in ev.get("entries") or ())
                for ev in evs
            )
    st, _ = io.poll()
    return st["world"]


def deposit_special_nets_to_chest(
    io,
    home: dict,
    *,
    include_crates: bool = True,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Deposit looted Special Fishing Nets (0x0DCA, non-leather) from Logan's backpack and any
    home Shipping Crates into the Special Fishing Nets pouch inside the main house chest
    (0x4AE0DD2C -> pouch 0x74D47288, or auto-discovered pouch holding special fishing nets).

    Crafted Leather Fishing Nets stay untouched in the backpack: nets the world model has no name for are named
    first (_name_unnamed_nets), and only fs.is_special_fishing_net decides. Returns {moved (nets), stacks (moved),
    dest, used_pouch, failed: ["0x..."] the stacks whose lift or drop the server refused (paced_drag_drop: a
    full pouch refuses the drop), left where they were}."""
    st, _ = io.poll()
    w = st["world"]
    me_ser = (w.get("self") or {}).get("serial")
    if not me_ser:
        return {"moved": 0, "stacks": 0, "dest": None, "used_pouch": False, "failed": []}
    me = combat._serial(me_ser)
    pack = combat.backpack(w.get("items") or {}, me)

    # Open home Shipping Crates (and any nested pouches inside them) so their Special Nets are visible
    crate_sers: list[int] = []
    if include_crates:
        st, crate_sers = _open_crates_and_pouches(io, clock=clock, sleep=sleep)
        w = st["world"]

    roots = ([pack] if pack is not None else []) + crate_sers
    w = _name_unnamed_nets(io, w, roots, clock=clock, sleep=sleep)
    items = w.get("items") or {}
    nets: list[tuple[int, int]] = []
    seen: set[int] = set()
    for root in roots:
        for k, it in combat.pack_items(items, root):
            ser = combat._serial(k)
            if ser in seen:
                continue
            if fs.is_special_fishing_net(w, k, it):
                seen.add(ser)
                nets.append((ser, int(it.get("amount") or 1)))
    if not nets:
        return {"moved": 0, "stacks": 0, "dest": None, "used_pouch": False, "failed": []}

    # Open the main house chest and resolve the Special Fishing Nets pouch inside it
    chest = home_mod.chest_serial(home)
    st = _open_container_wait(io, chest, clock=clock, sleep=sleep)
    w = st["world"]
    ck = f"0x{chest:08X}"
    dest = chest

    hint_raw = ((home.get("fishing") or {}).get("special_nets_pouch")) if isinstance(home, dict) else None
    if hint_raw:
        hint_ser = combat._serial(hint_raw)
        hint_it = (w.get("items") or {}).get(f"0x{hint_ser:08X}")
        if hint_it and hint_it.get("container") == ck:
            dest = hint_ser

    if dest == chest:
        pouches = sorted(
            combat._serial(k) for k, it in (w.get("items") or {}).items()
            if it.get("container") == ck and it.get("graphic") == pouch.POUCH_GRAPHIC
        )
        for pser in pouches:
            st = _open_container_wait(io, pser, clock=clock, sleep=sleep)
            w = _name_unnamed_nets(io, st["world"], [pser], clock=clock, sleep=sleep)
            if any(fs.is_special_fishing_net(w, k, it) for k, it in combat.pack_items(w.get("items") or {}, pser)):
                dest = pser
                break

    moved = 0
    stacks = 0
    failed: list[str] = []
    for ser, amt in nets:
        if paced_drag_drop(io, ser, amt, dest, clock=clock, sleep=sleep):
            moved += amt
            stacks += 1
        else:
            failed.append(f"0x{ser:08X}")
    return {"moved": moved, "stacks": stacks, "dest": f"0x{dest:08X}", "used_pouch": dest != chest, "failed": failed}


BANK_CURRENCY_GRAPHICS = frozenset({fs.GOLD_GRAPHIC, fs.DOUBLOON_GRAPHIC})


def bank_deposit_safe_serial(home: dict) -> int | None:
    """Resolve the house's Bank Deposit Safe serial from `home['dropoff']['steps']`."""
    steps = ((home or {}).get("dropoff") or {}).get("steps") or ()
    for step in steps:
        if "bank deposit safe" in (step.get("name") or "").lower() and step.get("serial"):
            return combat._serial(step["serial"])
    return None


def _is_bank_currency(world: dict, serial_key: str, item: dict) -> bool:
    gr = item.get("graphic")
    if gr in BANK_CURRENCY_GRAPHICS:
        return True
    nm = (item.get("name") or (world.get("labels") or {}).get(serial_key) or "").lower()
    return "bank check" in nm or "prevalia coin" in nm


def _open_crates_and_pouches(io, *, clock=time.monotonic, sleep=time.sleep) -> tuple[dict, list[int]]:
    """Open every Shipping Crate on HOME_SHIPPING_CRATE_TILE and any nested pouches inside them."""
    st, _ = io.poll()
    w = st["world"]
    crate_sers = find_home_shipping_crates(w)
    for cser in crate_sers:
        st = _open_container_wait(io, cser, clock=clock, sleep=sleep)
        w = st["world"]
        ck = f"0x{cser:08X}"
        nested_pouches = sorted(
            combat._serial(k) for k, it in (w.get("items") or {}).items()
            if it.get("container") == ck and it.get("graphic") == pouch.POUCH_GRAPHIC
        )
        for pser in nested_pouches:
            st = _open_container_wait(io, pser, clock=clock, sleep=sleep)
            w = st["world"]
    return st, crate_sers


def _await_own_cursor(io, prev_id, timeout_s: float, *, clock=time.monotonic, sleep=time.sleep) -> dict | None:
    """The target cursor our own click raised, within `timeout_s` (the runner's _await_new_cursor rule): one that
    came up after it, by its event or in the state, other than the cursor that was up before (`prev_id`, None
    when none was) and not a harmful one (cursor_type 1: a tool's cursor never is, and nothing of ours may be
    answered into an attack's)."""
    def ours(cur: dict) -> bool:
        return (bool(cur.get("active")) and cur.get("cursor_id") is not None and cur["cursor_id"] != prev_id
                and (cur.get("cursor_type") or 0) != 1)

    end = clock() + timeout_s
    while clock() < end:
        sleep(0.1)
        st, evs = io.poll()
        cur = next((ev for ev in evs if ev.get("ev") == "target" and ours(ev)), None)
        if cur is None:
            up = (st.get("world") or {}).get("target") or {}
            cur = up if ours(up) else None
        if cur is not None:
            return cur
    return None


def carve_and_cut_fish_in_pack(
    io,
    *,
    cut_exotic: bool = True,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Carve regular raw fish (`CARVABLE_FISH_GRAPHICS`: 0x09CC..0x09CF, 0x1E1E) via double-click
    (0x06) and optionally cut exotic fish (`EXOTIC_FISH_GRAPHICS`) with scissors (0x0F9F) in
    Logan's backpack so the Resource Stockpile accepts the resulting fillets and steaks.
    One item use goes out at least ITEM_USE_GAP_S after the last, with a spread (_script_gap).
    A fish is targeted only with the cursor its own scissors' double-click raised (_await_own_cursor): a cursor
    that was up before the click, or a harmful one, is never answered with a fish, which then isn't counted."""
    st, _ = io.poll()
    w = st["world"]
    me_ser = (w.get("self") or {}).get("serial")
    if not me_ser:
        return {"carved": 0, "exotic_cut": 0}
    me = combat._serial(me_ser)
    pack = combat.backpack(w.get("items") or {}, me)
    if pack is None:
        return {"carved": 0, "exotic_cut": 0}

    carved = 0
    carvable = [
        combat._serial(k) for k, it in combat.pack_items(w.get("items") or {}, pack)
        if it.get("graphic") in fs.CARVABLE_FISH_GRAPHICS
    ]
    for fser in carvable:
        io.send(actions.dclick(fser))
        carved += 1
        sleep(_script_gap(ITEM_USE_GAP_S))

    exotic_cut = 0
    if cut_exotic:
        st, _ = io.poll()
        w = st["world"]
        scissors_list = healing.in_pack(w, me, fs.SCISSORS_GRAPHIC)
        if scissors_list:
            sc_ser = scissors_list[0][0]
            exotics = [
                (combat._serial(k), it)
                for k, it in combat.pack_items(w.get("items") or {}, pack)
                if it.get("graphic") in fs.EXOTIC_FISH_GRAPHICS
            ]
            for fser, fish in exotics:
                st, _ = io.poll()
                up = (st.get("world") or {}).get("target") or {}
                prev_id = up.get("cursor_id") if up.get("active") else None
                io.send(actions.dclick(sc_ser))
                cur = _await_own_cursor(io, prev_id, 1.8, clock=clock, sleep=sleep)
                if cur is None:
                    continue
                # the client sends a contained item's container-local x/y, its z and its graphic (actions.target_object)
                io.send(actions.target_object(
                    cur["cursor_id"], fser, fish.get("x") or 0, fish.get("y") or 0, fish.get("z") or 0,
                    int(fish["graphic"]), cur.get("cursor_type") or 0,
                ))
                exotic_cut += 1
                sleep(_script_gap(ITEM_USE_GAP_S))
    return {"carved": carved, "exotic_cut": exotic_cut}


def unpack_home_shipping_crates(
    io,
    home: dict,
    *,
    cut_exotic: bool = True,
    dropoff_fn=None,
    max_batches: int = 8,
    weight_margin: int = 35,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Full Logan's House post-voyage Shipping Crate unpack + dropoff sequence:
      1. Open Shipping Crates on (3573, 3249) and nested pouches.
      2. Move Special Fishing Nets -> main chest Special Nets pouch (0x74D47288).
      3. Drop Gold (0x0EED), Doubloons (0x0F33), Bank Checks directly -> Bank Deposit Safe (0x431E86F5).
      4. In weight-safe batches: pull remaining crate items into backpack, carve whole raw fish
         (0x09CC..0x09CF, 0x1E1E) + cut exotic fish with scissors, then run `dropoff_fn`
         (Tomes, Resource Stockpile, Bank Deposit Safe, Magic Item Recycler, to_chest, Storage Shelf).
      5. Always runs at least one carve/cut + `dropoff_fn` pass even when no Shipping Crate is present.

    Every item moves by paced_drag_drop, and only one whose lift the server took counts as moved. A currency
    stack the safe step couldn't lift goes with the remaining crate items (step 4: into the pack, where
    `dropoff_fn` banks it); nets it couldn't lift are tried for the chest pouch once more after step 4, never
    pulled into the pack. What still didn't move is named in `nets_failed` / `currency_failed` /
    `crate_items_failed` (["0x..."]) and is still in its crate.
    """
    st, crate_sers = _open_crates_and_pouches(io, clock=clock, sleep=sleep)
    w = st["world"]
    me_ser = (w.get("self") or {}).get("serial")
    if not me_ser:
        return {
            "nets": 0, "currency_stacks": 0, "crate_items_moved": 0, "carved": 0, "exotic_cut": 0, "batches": 0,
            "nets_failed": [], "currency_failed": [], "crate_items_failed": [],
        }
    me = combat._serial(me_ser)
    pack = combat.backpack(w.get("items") or {}, me)

    # 1. Special Fishing Nets -> main house chest pouch
    net_res = deposit_special_nets_to_chest(io, home, include_crates=True, clock=clock, sleep=sleep)

    # 2. Gold & Doubloons directly from Shipping Crates -> Bank Deposit Safe (avoids backpack weight)
    currency_stacks = 0
    currency_failed: list[str] = []
    banked: set[int] = set()          # stacks the safe took (step 3 leaves them be while their removal lags)
    safe_ser = bank_deposit_safe_serial(home)
    if safe_ser is not None and crate_sers:
        st, _ = io.poll()
        w = st["world"]
        items = w.get("items") or {}
        currencies: list[tuple[int, int]] = []
        seen_c: set[int] = set()
        for cser in crate_sers:
            for k, it in combat.pack_items(items, cser):
                ser = combat._serial(k)
                if ser in seen_c:
                    continue
                if _is_bank_currency(w, k, it):
                    seen_c.add(ser)
                    currencies.append((ser, int(it.get("amount") or 1)))
        for ser, amt in currencies:
            if paced_drag_drop(io, ser, amt, safe_ser, clock=clock, sleep=sleep):
                currency_stacks += 1
                banked.add(ser)
            else:
                currency_failed.append(f"0x{ser:08X}")

    # 3. Remaining crate items -> backpack in weight-safe batches -> carve/cut fish -> dropoff_fn
    crate_items_moved = 0
    crate_items_failed: list[str] = []
    total_carved = 0
    total_exotic = 0
    batches = 0
    tried: set[int] = set()

    while batches < max_batches:
        st, _ = io.poll()
        w = st["world"]
        items = w.get("items") or {}
        s_now = w.get("self") or {}
        max_w = int(s_now.get("max_weight") or 450)
        moved_this_batch = 0

        if pack is not None and crate_sers:
            pending: list[tuple[int, int]] = []
            seen_p: set[int] = set()
            for cser in crate_sers:
                for k, it in combat.pack_items(items, cser):
                    ser = combat._serial(k)
                    if ser in tried or ser in seen_p:
                        continue
                    # Skip nested pouch containers themselves (their contents are yielded by pack_items)
                    if it.get("graphic") == pouch.POUCH_GRAPHIC:
                        continue
                    # Special nets belong in the chest pouch (step 1; the ones it couldn't lift: after the batches)
                    if fs.is_special_fishing_net(w, k, it):
                        continue
                    # Banked in step 2 (not lifted again while the server's removal lags)
                    if ser in banked:
                        continue
                    seen_p.add(ser)
                    pending.append((ser, int(it.get("amount") or 1)))

            for ser, amt in pending:
                cur_w = int(((st["world"].get("self") or {}).get("weight")) or 0)
                if moved_this_batch > 0 and cur_w >= max_w - weight_margin:
                    break
                tried.add(ser)
                if paced_drag_drop(io, ser, amt, pack, clock=clock, sleep=sleep):
                    moved_this_batch += 1
                    crate_items_moved += 1
                else:
                    crate_items_failed.append(f"0x{ser:08X}")
                st, _ = io.poll()

        fish_res = carve_and_cut_fish_in_pack(io, cut_exotic=cut_exotic, clock=clock, sleep=sleep)
        total_carved += fish_res["carved"]
        total_exotic += fish_res["exotic_cut"]

        if dropoff_fn is not None:
            dropoff_fn()
        batches += 1

        if moved_this_batch == 0:
            break
        # Check if any untried non-pouch items still remain in Shipping Crates
        st, _ = io.poll()
        w_after = st["world"]
        items_after = (w_after.get("items") or {})
        more = any(
            combat._serial(k) not in tried
            and it.get("graphic") != pouch.POUCH_GRAPHIC
            and not fs.is_special_fishing_net(w_after, k, it)
            and combat._serial(k) not in banked
            for cser in crate_sers
            for k, it in combat.pack_items(items_after, cser)
        )
        if not more:
            break

    # Nets step 1 couldn't lift: once more for the chest pouch (they were left out of the batches above)
    nets_moved = net_res["moved"]
    nets_failed = net_res["failed"]
    if nets_failed:
        retry = deposit_special_nets_to_chest(io, home, include_crates=True, clock=clock, sleep=sleep)
        nets_moved += retry["moved"]
        nets_failed = retry["failed"]

    return {
        "nets": nets_moved,
        "currency_stacks": currency_stacks,
        "crate_items_moved": crate_items_moved,
        "carved": total_carved,
        "exotic_cut": total_exotic,
        "batches": batches,
        "nets_failed": nets_failed,
        "currency_failed": currency_failed,
        "crate_items_failed": crate_items_failed,
    }
