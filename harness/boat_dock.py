"""Dockmaster gump automation, multi-dock launching, Shipping Crate, docking & supply checks (docs/FISHING_LOOP.md §3.3).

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
import fishing_combat as fc
import fishing_spot as fs
import healing
import home as home_mod
import pathfind
import places
import pouch
import uomap
from collections import deque
from ocean_nav import OceanMap, ocean_dist

GUMP_DOCKMASTER = 0xC3F338D5         # 3287496917
BTN_ADD_DEED = 6
BTN_DOCK_SHIP = 7
BTN_SHIPPING_CRATE = 8
DOCKMASTER_RANGE = 18
CLILOC_EJECT = 1060673               # self context menu "Eject" (inside a house; observed 20261230_181501/205751)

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
def find_dockmaster_mobile(world: dict, ref_pos: tuple[float, float] | None = None, *, max_range: int = DOCKMASTER_RANGE) -> tuple[int, dict, str] | None:
    """Find the closest Dockmaster NPC (`notoriety 7`, label contains 'dockmaster') within `max_range` tiles."""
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
        d = max(abs(x - ref_pos[0]), abs(y - ref_pos[1]))
        if d <= max_range and d < best_d:
            best_d = d
            best = (combat._serial(k), m, lbl)
    return best


def pick_town_dock(
    town: str,
    pos: tuple[float, float],
    ocean_map: OceanMap,
    *,
    mem_con=None,
    exclude_lawless: bool = True,
) -> tuple[dict, tuple[int, int]] | None:
    """Pick the closest friendly (non-lawless) Dockmaster serving `town` (e.g. 'Prevalia' picks
    whichever of Prevalia South / Prevalia West is closer) with a valid water approach tile."""
    if not town:
        return None
    if exclude_lawless and fs.is_lawless_town(town):
        return None
    q = town.strip().lower()
    dms = dockmasters_mod.load_dockmasters(mem_con)
    best = None
    best_d = None
    for d in dms:
        if exclude_lawless and d.get("id") in LAWLESS_DOCK_IDS:
            continue
        if q not in (d.get("name") or "").lower():
            continue
        ap = _dock_approach_point(ocean_map, (d["x"], d["y"]), pos)
        if ap is None:
            continue
        dist = ocean_dist(pos, ap)
        if best_d is None or dist < best_d:
            best_d = dist
            best = (d, ap)
    return best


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
) -> tuple[dict, tuple[int, int]] | None:
    """Pick the nearest reachable friendly Dockmaster (owned/allied/public) with a valid water approach,
    penalizing docks near recent player-ship sightings (`avoid_points`)."""
    dms = dock_list if dock_list is not None else dockmasters_mod.load_dockmasters(mem_con)
    best = None
    best_score = math.inf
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
        score = d + kind_bonus + avoid_pen
        if score < best_score:
            best_score = score
            best = (dm, ap)
    return best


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
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Exit the current house via self context menu -> Eject (cliloc 1060673, same as Eject.razor
    but matched by cliloc so it never clicks Leave Party / Mastery Chain when already outside).
    At DTF Guild House, ejects straight from inside (4134, 1429) to outside the front steps (4140, 1453)."""
    st, _ = io.poll()
    w = st["world"]
    s = w.get("self") or {}
    me_ser = s.get("serial")
    if not me_ser:
        return {"ejected": False, "reason": "no_self", "state": st}
    me = combat._serial(me_ser)
    pos0 = (s.get("x"), s.get("y"))

    io.send(actions.request_popup(me))
    deadline = clock() + timeout_s
    menu = None
    while clock() < deadline:
        sleep(0.1)
        st, evs = io.poll()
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

    io.send(actions.popup_selection(me, int(entry["index"])))
    move_deadline = clock() + timeout_s
    while clock() < move_deadline:
        sleep(0.1)
        st, _ = io.poll()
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
    clock=time.monotonic,
    sleep=time.sleep,
) -> tuple[DockmasterGump, dict, list[dict]]:
    """Double-click the nearest Dockmaster NPC and wait for gump `0xC3F338D5`."""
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

    # At ship-docking distance (>6 tiles, up to 18t), double-click 0x06 is ignored by Outlands;
    # the context menu (0xBF sub 0x13 -> sub 0x15 entry 1) opens 0xC3F338D5 from up to 18 tiles (verified 181501 & 205751).
    used_popup = False
    if dm_dist > 6:
        io.send(actions.request_popup(dm[0]))
        sleep(0.25)
        io.send(actions.popup_selection(dm[0], 1))
        used_popup = True
    else:
        io.send(actions.dclick(dm[0]))

    t0 = clock()
    deadline = t0 + timeout_s
    all_evs = list(evs)
    while clock() < deadline:
        sleep(0.15)
        st, evs = io.poll()
        all_evs.extend(evs)
        g = find_dockmaster_gump(st["world"])
        if g is not None:
            return parse_dockmaster_gump(g), st, all_evs
        if not used_popup and (clock() - t0) >= 1.2:
            io.send(actions.request_popup(dm[0]))
            sleep(0.25)
            io.send(actions.popup_selection(dm[0], 1))
            used_popup = True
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
        umap = uomap.UoMap(0)
        walk = pathfind.Walkers().get(
            0,
            ground=pathfind.ground_items((world.get("items") or {}).values()) if world else (),
            inside=(int(pos[0]), int(pos[1]), int(pos[2])),
        ) or pathfind.Walk(umap)
    except Exception:
        return None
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
    umap = None
    td = None
    g_idx = None
    try:
        umap = uomap.UoMap(0)
        td = uomap.tiledata()
        g_idx = _build_ground_los_index(world, umap)
    except Exception:
        umap = None
    dmx = int(round(dm_pos[0])) if dm_pos is not None else None
    dmy = int(round(dm_pos[1])) if dm_pos is not None else None
    scored: list[tuple[int, int, int, int, float, int, int, int]] = []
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
            if umap is not None and not _open_sky_los(umap, td, px, py, x, y, g_idx):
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
    scored.sort()
    chosen: list[tuple[int, int]] = []
    for _, _, _, _, _, _, x, y in scored:
        if all(max(abs(x - cx), abs(y - cy)) >= 2 for cx, cy in chosen):
            chosen.append((x, y))
            if len(chosen) >= limit:
                break
    return chosen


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
    cooldown if required and answering the `0x6C` water-placement cursor (cliloc 502482)."""
    want = ship_name.strip().lower()
    t_start = clock()
    candidates: list[tuple[int, int]] | None = None
    cand_idx = 0

    while True:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        ship = next((s for s in dm_gump.ships if want in s.name.lower()), None)
        if ship is None:
            names = [s.name for s in dm_gump.ships]
            raise DockError(f"ship {ship_name!r} not in Dockmaster list (found: {names})")

        prev_cur = (st["world"].get("target") or {}).get("cursor_id") if (st["world"].get("target") or {}).get("active") else None
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, ship.launch_button, dm_gump.layout, dm_gump.lines,
        ))
        wait_deadline = clock() + 4.5
        cooldown_s: float | None = None
        targeted_cursor: int | None = prev_cur
        placement_rejected = False
        while clock() < wait_deadline:
            sleep(0.2)
            st, evs = io.poll()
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
                if cand_idx >= len(candidates):
                    raise DockError(f"all {len(candidates)} water placement tiles rejected for {ship.name!r}")
                wx, wy = candidates[cand_idx]
                cand_idx += 1
                targeted_cursor = cur["cursor_id"]
                wz, wgr = -5, 0
                if ocean_map is not None:
                    try:
                        _um = uomap.UoMap(0)
                        wz, wgr = _water_target_z_and_graphic(_um, uomap.tiledata(), wx, wy)
                    except Exception:
                        wz, wgr = -5, 0
                io.send(actions.target_xyz(targeted_cursor, wx, wy, wz, wgr, cur.get("cursor_type") or 0))
                wait_deadline = max(wait_deadline, clock() + 3.5)

        if placement_rejected:
            sleep(0.6)
            continue

        if cooldown_s is None:
            raise DockError(f"no launch confirmation or cooldown after clicking Launch ({ship.launch_button})")
        if (clock() - t_start) + cooldown_s > max_cooldown_wait_s:
            raise DockError(f"launch cooldown ({cooldown_s:.0f}s) exceeds budget ({max_cooldown_wait_s:.0f}s)")

        # Wait out cooldown in short slices so caller can run speech_guard / stop checks
        until = clock() + cooldown_s + 1.0
        while clock() < until:
            rem = max(0.0, until - clock())
            sleep(min(1.0, rem))
            st, evs = io.poll()
            if on_wait is not None:
                on_wait(rem, st, evs)


def startup_ship(io, *, gap_s: float = 0.35, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Run the `Minimum Viable Pooner - Boat Startup` command sequence, open Ship's Hold,
    and verify Spyglass Continuous Search is active."""
    for cmd in STARTUP_COMMANDS:
        io.send(actions.say_ascii(cmd))
        sleep(gap_s)
    st, _ = io.poll()
    w = st["world"]
    s = w.get("self") or {}
    me = combat._serial(s["serial"]) if s.get("serial") else None
    ref = (s["x"], s["y"]) if s.get("x") is not None and s.get("y") is not None else None

    # Open Ship's Hold once so contents are populated in StateStore
    hold = fs.find_hold(w, None, ref)
    if hold is not None:
        io.send(actions.dclick(hold))
        sleep(0.4)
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


def send_shipping_crate(io, *, max_wait_s: float = 18.0, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Click `Shipping Crate` (button 8, 250 gp) on the nearby Dockmaster to teleport Ship's Hold
    loot to Logan's House Shipping Crate tile without docking the ship."""
    deadline = clock() + max_wait_s
    while clock() < deadline:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        if not dm_gump.can_shipping_crate:
            raise DockError("Dockmaster gump has no Shipping Crate button (not onboard or out of range?)")
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, BTN_SHIPPING_CRATE, dm_gump.layout, dm_gump.lines,
        ))
        wait_s = None
        reply_end = clock() + 3.0
        while clock() < reply_end:
            sleep(0.2)
            st, evs = io.poll()
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                txt = ev.get("text") or ""
                low = txt.lower()
                if "shipping crate is now at your house" in low or "hold contents transported" in low:
                    return {"ok": True, "message": txt, "state": st}
                if "nothing in your ship's hold" in low or "hold is empty" in low:
                    return {"ok": True, "empty": True, "message": txt, "state": st}
                if "too far away" in low or "must be closer" in low:
                    raise DockTooFarError(txt)
                if "must wait" in low:
                    wait_s = parse_wait_seconds(txt) or 2.0
                    break
            if wait_s is not None:
                break
        if wait_s is not None:
            sleep(min(wait_s + 0.5, max(0.0, deadline - clock())))
            continue
        raise DockError("no Shipping Crate confirmation from server")
    raise DockError(f"Shipping Crate timed out after {max_wait_s:.0f}s")


def dock_ship(io, *, max_wait_s: float = 20.0, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Click `Dock Ship` (button 7) on the nearby Dockmaster, waiting out the stationary/combat timer."""
    deadline = clock() + max_wait_s
    while clock() < deadline:
        dm_gump, st, _ = open_dockmaster(io, clock=clock, sleep=sleep)
        if not dm_gump.can_dock:
            raise DockError("Dockmaster gump has no Dock Ship button")
        io.send(actions.gump_reply(
            dm_gump.serial, GUMP_DOCKMASTER, BTN_DOCK_SHIP, dm_gump.layout, dm_gump.lines,
        ))
        wait_s = None
        reply_end = clock() + 3.0
        while clock() < reply_end:
            sleep(0.2)
            st, evs = io.poll()
            for ev in evs:
                if ev.get("ev") != "speech_heard":
                    continue
                txt = ev.get("text") or ""
                low = txt.lower()
                if "you dock the ship at the dockmaster" in low:
                    return {"ok": True, "message": txt, "state": st}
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
        raise DockError("no Dock Ship confirmation from server")
    raise DockError(f"Dock Ship timed out after {max_wait_s:.0f}s")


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
) -> SupplyReport:
    """Check whether Logan has enough fishing/survival supplies to continue sailing."""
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
    floors = (
        ("spyglasses", min_spyglasses),
        ("leather_nets", min_leather_nets),
        ("repair_kits", min_repair_kits),
        ("bandages", min_bandages),
        ("heal_pots", min_heal_pots),
        ("cure_pots", min_cure_pots),
        ("weapon", 1),
    )
    missing = [f"{k} ({counts[k]}<{lo})" for k, lo in floors if counts[k] < lo]
    return SupplyReport(ok=(len(missing) == 0), missing=missing, counts=counts)


def _open_container_wait(io, serial: int, *, timeout_s: float = 2.4, clock=time.monotonic, sleep=time.sleep) -> dict:
    """Double-click container `serial` and wait until it appears in `world['containers']`,
    re-clicking once after 0.8 s if Outlands' object-use cooldown dropped the first click."""
    st, _ = io.poll()
    ck = f"0x{serial:08X}"
    if ck in (st["world"].get("containers") or ()):
        return st
    io.send(actions.dclick(serial))
    sent_t = clock()
    retried = False
    end = sent_t + timeout_s
    while clock() < end:
        sleep(0.15)
        st, _ = io.poll()
        if ck in (st["world"].get("containers") or ()):
            sleep(0.6)   # respect Outlands ~0.6s object-use cooldown before the next container open
            return st
        if not retried and (clock() - sent_t) >= 0.8:
            io.send(actions.dclick(serial))
            retried = True
    return st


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

    Crafted Leather Fishing Nets stay untouched in the backpack."""
    st, _ = io.poll()
    w = st["world"]
    me_ser = (w.get("self") or {}).get("serial")
    if not me_ser:
        return {"moved": 0, "stacks": 0, "dest": None, "used_pouch": False}
    me = combat._serial(me_ser)
    pack = combat.backpack(w.get("items") or {}, me)

    # Open home Shipping Crates (and any nested pouches inside them) so their Special Nets are visible
    crate_sers: list[int] = []
    if include_crates:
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

    items = w.get("items") or {}
    roots = ([pack] if pack is not None else []) + crate_sers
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
        return {"moved": 0, "stacks": 0, "dest": None, "used_pouch": False}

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
            w = st["world"]
            if any(fs.is_special_fishing_net(w, k, it) for k, it in combat.pack_items(w.get("items") or {}, pser)):
                dest = pser
                break

    moved = 0
    for ser, amt in nets:
        io.send(actions.lift(ser, amt))
        sleep(0.25)
        io.send(actions.drop(ser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=dest))
        sleep(0.3)
        moved += amt
    return {"moved": moved, "stacks": len(nets), "dest": f"0x{dest:08X}", "used_pouch": dest != chest}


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


def carve_and_cut_fish_in_pack(
    io,
    *,
    cut_exotic: bool = True,
    clock=time.monotonic,
    sleep=time.sleep,
) -> dict:
    """Carve regular raw fish (`CARVABLE_FISH_GRAPHICS`: 0x09CC..0x09CF, 0x1E1E) via double-click
    (0x06) and optionally cut exotic fish (`EXOTIC_FISH_GRAPHICS`) with scissors (0x0F9F) in
    Logan's backpack so the Resource Stockpile accepts the resulting fillets and steaks."""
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
        sleep(0.75)

    exotic_cut = 0
    if cut_exotic:
        st, _ = io.poll()
        w = st["world"]
        scissors_list = healing.in_pack(w, me, fs.SCISSORS_GRAPHIC)
        if scissors_list:
            sc_ser = scissors_list[0][0]
            exotics = [
                (combat._serial(k), int(it.get("graphic") or 0))
                for k, it in combat.pack_items(w.get("items") or {}, pack)
                if it.get("graphic") in fs.EXOTIC_FISH_GRAPHICS
            ]
            for fser, fgr in exotics:
                io.send(actions.dclick(sc_ser))
                deadline = clock() + 1.8
                cur = None
                while clock() < deadline:
                    sleep(0.1)
                    st, evs = io.poll()
                    for ev in evs:
                        if ev.get("ev") == "target" and ev.get("active"):
                            cur = ev
                            break
                    if cur is not None:
                        break
                    tcur = (st.get("world") or {}).get("target") or {}
                    if tcur.get("active"):
                        cur = tcur
                        break
                if cur is None:
                    continue
                io.send(actions.target_object(
                    cur["cursor_id"], fser, 0, 0, 0, fgr, cur.get("cursor_type") or 0,
                ))
                exotic_cut += 1
                sleep(0.75)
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
    """
    st, crate_sers = _open_crates_and_pouches(io, clock=clock, sleep=sleep)
    w = st["world"]
    me_ser = (w.get("self") or {}).get("serial")
    if not me_ser:
        return {"nets": 0, "currency_stacks": 0, "crate_items_moved": 0, "carved": 0, "exotic_cut": 0, "batches": 0}
    me = combat._serial(me_ser)
    pack = combat.backpack(w.get("items") or {}, me)

    # 1. Special Fishing Nets -> main house chest pouch
    net_res = deposit_special_nets_to_chest(io, home, include_crates=True, clock=clock, sleep=sleep)

    # 2. Gold & Doubloons directly from Shipping Crates -> Bank Deposit Safe (avoids backpack weight)
    currency_stacks = 0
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
            io.send(actions.lift(ser, amt))
            sleep(0.25)
            io.send(actions.drop(ser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=safe_ser))
            sleep(0.35)
            currency_stacks += 1

    # 3. Remaining crate items -> backpack in weight-safe batches -> carve/cut fish -> dropoff_fn
    crate_items_moved = 0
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
                    # Already handled in Steps 1-2 (avoid re-lifting if server 0x1D removal lags)
                    if fs.is_special_fishing_net(w, k, it):
                        continue
                    if safe_ser is not None and _is_bank_currency(w, k, it):
                        continue
                    seen_p.add(ser)
                    pending.append((ser, int(it.get("amount") or 1)))

            for ser, amt in pending:
                cur_w = int(((st["world"].get("self") or {}).get("weight")) or 0)
                if moved_this_batch > 0 and cur_w >= max_w - weight_margin:
                    break
                tried.add(ser)
                io.send(actions.lift(ser, amt))
                sleep(0.30)
                io.send(actions.drop(ser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=pack))
                sleep(0.38)
                st, evs_mv = io.poll()
                if any(
                    ev.get("ev") == "speech_heard"
                    and "must wait another moment" in (ev.get("text") or "").lower()
                    for ev in evs_mv
                ):
                    sleep(0.65)
                    io.send(actions.lift(ser, amt))
                    sleep(0.30)
                    io.send(actions.drop(ser, combat.DROP_AUTO, combat.DROP_AUTO, 0, container_serial=pack))
                    sleep(0.38)
                    st, _ = io.poll()
                moved_this_batch += 1
                crate_items_moved += 1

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
            and not (safe_ser is not None and _is_bank_currency(w_after, k, it))
            for cser in crate_sers
            for k, it in combat.pack_items(items_after, cser)
        )
        if not more:
            break

    return {
        "nets": net_res.get("moved", 0),
        "currency_stacks": currency_stacks,
        "crate_items_moved": crate_items_moved,
        "carved": total_carved,
        "exotic_cut": total_exotic,
        "batches": batches,
    }
