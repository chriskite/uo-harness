"""Friendly dockmasters (owned, allied, public): committed seed + harness.db overrides.

Seed rows live in harness/data/dockmasters.json (same convention as lumber_spots.json and
mining_spots.json). Live sessions auto-record any dockmaster whose Dockmaster menu
(0xC3F338D5) opens via `dockmaster_used` events into harness.db's `dockmasters` table;
users and agents can also add, reclassify (owned/allied/public) or hide entries via
Memory / POST /api/dockmasters.
"""
import json
import os
import re
import time

HERE = os.path.dirname(os.path.abspath(__file__))
SEED_PATH = os.path.join(HERE, "data", "dockmasters.json")
KINDS = ("owned", "allied", "public")
MERGE_RADIUS = 24  # tiles: an observed dockmaster within this of a seed updates it instead of duplicating

_seed_cache: tuple[str, float, list[dict]] | None = None


def _hex_serial(v) -> str | None:
    if v is None or v == "":
        return None
    if isinstance(v, int):
        return f"0x{v:08X}"
    try:
        return f"0x{int(str(v), 0):08X}"
    except ValueError:
        return None


def _int_serial(v) -> int | None:
    if v is None or v == "":
        return None
    if isinstance(v, int):
        return v
    try:
        return int(str(v), 0)
    except ValueError:
        return None


def slug_id(name: str, x: int, y: int, kind: str = "allied") -> str:
    slug = re.sub(r"[^a-z0-9]+", "_", (name or "dock").lower()).strip("_")[:32] or "dock"
    return f"{kind}_{slug}_{x}_{y}"


def load_seed(path: str = SEED_PATH) -> list[dict]:
    """Read the committed seed list (cached by path + mtime)."""
    global _seed_cache
    try:
        mtime = os.path.getmtime(path)
    except OSError:
        return []
    if _seed_cache and _seed_cache[0] == path and _seed_cache[1] == mtime:
        return [dict(r) for r in _seed_cache[2]]
    with open(path, encoding="utf-8") as f:
        raw = json.load(f)
    out = []
    for r in raw.get("dockmasters") or []:
        kind = r.get("kind") if r.get("kind") in KINDS else "public"
        out.append({
            "id": str(r["id"]),
            "name": str(r["name"]),
            "kind": kind,
            "facet": int(r.get("facet") or 0),
            "x": int(r["x"]),
            "y": int(r["y"]),
            "z": None if r.get("z") is None else int(r["z"]),
            "serial": _hex_serial(r.get("serial")),
            "source": str(r.get("source") or "seed"),
            "note": r.get("note"),
            "last_used_t": None,
            "hidden": bool(r.get("hidden")),      # a seed row kept for the record but never used (no Dockmaster there)
        })
    _seed_cache = (path, mtime, out)
    return [dict(r) for r in out]


def load_dockmasters(con=None, *, seed_path: str = SEED_PATH, include_hidden: bool = False) -> list[dict]:
    """Merged friendly dockmasters: seed rows overlaid with harness.db rows.

    A DB row with the same `id` overrides the seed row. A DB row whose serial matches a
    seed row, or that lies within MERGE_RADIUS of a seed row on the same facet, enriches
    that seed row's exact tile/serial/last_used_t without duplicating it.
    """
    merged: dict[str, dict] = {r["id"]: r for r in load_seed(seed_path)}
    if con is not None:
        try:
            rows = con.execute(
                "SELECT id, name, kind, facet, x, y, z, serial, source, note, last_used_t, hidden "
                "FROM dockmasters ORDER BY id"
            ).fetchall()
        except Exception:
            rows = []
        for did, name, kind, facet, x, y, z, serial, source, note, last_used_t, hidden in rows:
            shex = _hex_serial(serial)
            rec = {
                "id": did,
                "name": name,
                "kind": kind if kind in KINDS else "allied",
                "facet": int(facet or 0),
                "x": int(x),
                "y": int(y),
                "z": z,
                "serial": shex,
                "source": source or "observed",
                "note": note,
                "last_used_t": last_used_t,
                "hidden": bool(hidden),
            }
            if did in merged:
                merged[did] = rec
                continue
            # Match an auto-observed row to a nearby seed row so we don't show two markers
            matched_id = None
            if source == "observed":
                for sid, srec in merged.items():
                    if srec["facet"] != rec["facet"]:
                        continue
                    if shex and srec.get("serial") == shex:
                        matched_id = sid
                        break
                    if max(abs(srec["x"] - rec["x"]), abs(srec["y"] - rec["y"])) <= MERGE_RADIUS:
                        matched_id = sid
                        break
            if matched_id is not None:
                base = dict(merged[matched_id])
                base["x"], base["y"] = rec["x"], rec["y"]
                if rec["z"] is not None:
                    base["z"] = rec["z"]
                if shex:
                    base["serial"] = shex
                if rec["last_used_t"] is not None:
                    base["last_used_t"] = rec["last_used_t"]
                if rec["hidden"]:
                    base["hidden"] = True
                merged[matched_id] = base
            else:
                merged[did] = rec
    out = [r for r in merged.values() if include_hidden or not r.get("hidden")]
    order = {"owned": 0, "allied": 1, "public": 2}
    out.sort(key=lambda r: (order.get(r["kind"], 3), r["name"].lower()))
    return out


def record_used(cur, data: dict, t: float | None = None, *, seed_path: str = SEED_PATH) -> str | None:
    """Persist an observed `dockmaster_used` event into the `dockmasters` table.

    Never downgrades an existing `owned`/`allied`/`public` kind set by seed or user.
    Returns the row id written, or None if coordinates are missing.
    """
    x, y = data.get("x"), data.get("y")
    if x is None or y is None:
        return None
    x, y = int(x), int(y)
    z = None if data.get("z") is None else int(data["z"])
    facet = int(data.get("facet") or 0)
    serial = _int_serial(data.get("serial"))
    raw_name = str(data.get("name") or "").strip()
    clean_name = re.sub(r"\s+the\s+dockmaster\b.*$", "", raw_name, flags=re.I).strip() or f"Dockmaster ({x},{y})"
    now = float(t if t is not None else time.time())

    # 1. Existing DB row by serial or close proximity?
    existing = None
    if serial is not None:
        existing = cur.execute(
            "SELECT id, name, kind, source, note, first_t, hidden FROM dockmasters WHERE serial = ?",
            (serial,),
        ).fetchone()
    if existing is None:
        existing = cur.execute(
            "SELECT id, name, kind, source, note, first_t, hidden FROM dockmasters "
            "WHERE facet = ? AND abs(x - ?) <= ? AND abs(y - ?) <= ? ORDER BY id LIMIT 1",
            (facet, x, MERGE_RADIUS, y, MERGE_RADIUS),
        ).fetchone()
    if existing is not None:
        did, ename, ekind, esource, enote, efirst, ehidden = existing
        cur.execute(
            "UPDATE dockmasters SET x=?, y=?, z=COALESCE(?, z), serial=COALESCE(?, serial), "
            "last_used_t=? WHERE id=?",
            (x, y, z, serial, now, did),
        )
        return did

    # 2. Seed row match? Keep its curated name & kind, update exact NPC coordinates & serial.
    for s in load_seed(seed_path):
        if s["facet"] != facet:
            continue
        if (serial is not None and _int_serial(s.get("serial")) == serial) or (
            max(abs(s["x"] - x), abs(s["y"] - y)) <= MERGE_RADIUS
        ):
            cur.execute(
                "INSERT OR REPLACE INTO dockmasters"
                "(id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden) "
                "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
                (s["id"], s["name"], s["kind"], facet, x, y, z, serial, "observed", s.get("note"), now, now),
            )
            return s["id"]

    # 3. Brand-new dockmaster the player could open the menu on -> record as allied/observed.
    did = f"obs_{serial:08x}" if serial is not None else slug_id(clean_name, x, y, "allied")
    cur.execute(
        "INSERT OR REPLACE INTO dockmasters"
        "(id, name, kind, facet, x, y, z, serial, source, note, first_t, last_used_t, hidden) "
        "VALUES(?,?,?,?,?,?,?,?,?,?,?,?,0)",
        (did, clean_name, "allied", facet, x, y, z, serial, "observed", None, now, now),
    )
    return did
