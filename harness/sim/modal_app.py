"""Modal cloud definitions for simulator batch fan-out (harness/sim/modal_run.py).

Imported lazily by `sim.modal_run` only when dispatching to Modal (importing `modal` reads `~/.modal.toml`, which is
absent or unreadable in offline/sandboxed environments). Inside each Linux container:
- `/app/harness` holds this checkout's `harness/` code and JSON data (mounted on container startup, `copy=False`, so
  local edits in any worktree run immediately without rebuilding the container image).
- `/app/outlands_packet_table.json` holds the packet table.
- `/vol/install` holds the read-only Outlands client data files, staged into `/tmp/uo_install` (`UO_INSTALL`): hot
  `mmap` files (`map0.uoo`, tiledata, multis, skills, speech, cliloc) are copied sequentially onto container NVMe so
  random 4 KB `mmap` reads never fault over network FUSE, and auxiliary files (`map1..5.uoo`, `facet*.mul`, `.def`,
  `.txt`) are symlinked in <1 ms.
- `/vol/priors/<sha256>.prior.db` holds pre-seeded `--prior` SQLite snapshots.
"""
from __future__ import annotations

import glob
import os
import shutil
import sqlite3
import tempfile

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(HARNESS_DIR)
PACKET_TABLE = os.path.join(REPO_DIR, "outlands_packet_table.json")

APP_NAME = "uo-harness-sim"
VOLUME_NAME = "uo-harness-sim"

# Hot files copied onto local container NVMe (`/tmp/uo_install`) to avoid random 4 KB FUSE page faults; every other
# file in `/vol/install` (`map1..5.uoo`, `facet*.mul`, `.def`, `.txt`, `.rle`) is symlinked into `/tmp/uo_install`.
HOT_STAGE_FILES = frozenset({
    "map0.uoo",
    "landdata.uoo",
    "artdata.uoo",
    "texmaps.uoo",
    "landtiles.uoo",
    "multi.idx",
    "multi.mul",
    "multi.uoo",
    "Skills.idx",
    "skills.mul",
    "skillgrp.mul",
    "speech.mul",
    "Cliloc.enu",
    "hues.mul",
    "radarcol.mul",
    "gumpdata.uoo",
})

# Exclude SQLite stores, media/captures, bytecode, logs, and test suites (matching sim/cache.py tree_hash).
IGNORES = [
    "**/__pycache__",
    "**/__pycache__/**",
    "**/*.pyc",
    "**/*.db",
    "**/*.db-*",
    "**/*.log",
    "**/test_*.py",
    "data/discord_media",
    "data/discord_media/**",
    "data/discord_profile",
    "data/discord_profile/**",
    "data/triage",
    "data/triage/**",
    "data/ore_nodes.json*",
]

vol = modal.Volume.from_name(VOLUME_NAME, create_if_missing=True)

_base_image = (
    modal.Image.debian_slim(python_version="3.13")
    .pip_install("numpy")
    .env({
        "PYTHONPATH": "/app/harness",
        "UO_INSTALL": "/tmp/uo_install",
        "UO_ALL_CPUS": "1",
    })
    .workdir("/app")
)

if modal.is_local():
    image = _base_image.add_local_dir(HARNESS_DIR, remote_path="/app/harness", copy=False, ignore=IGNORES)
    if os.path.isfile(PACKET_TABLE):
        image = image.add_local_file(PACKET_TABLE, remote_path="/app/outlands_packet_table.json", copy=False)
else:
    image = _base_image

app = modal.App(APP_NAME)
_STAGED = False


def _stage_local_assets() -> None:
    """Stage `/vol/install` into `/tmp/uo_install` once per warm container: copy hot `mmap` files onto local NVMe and
    symlink auxiliary map/table files so every Outlands asset is immediately available."""
    global _STAGED
    if _STAGED:
        return
    os.makedirs("/app/logs", exist_ok=True)
    dst_dir = "/tmp/uo_install"
    os.makedirs(dst_dir, exist_ok=True)
    src_dir = "/vol/install"
    for name in os.listdir(src_dir):
        if name.startswith("."):
            continue
        src = os.path.join(src_dir, name)
        dst = os.path.join(dst_dir, name)
        if os.path.lexists(dst) or not os.path.isfile(src):
            continue
        if name in HOT_STAGE_FILES:
            shutil.copyfile(src, dst)
        else:
            try:
                os.symlink(src, dst)
            except OSError:
                shutil.copyfile(src, dst)
    _STAGED = True


def _sim_tmp_dirs() -> set[str]:
    tmp = tempfile.gettempdir()
    return set(glob.glob(os.path.join(tmp, "sim_*")))


@app.function(
    image=image,
    volumes={"/vol": vol},
    cpu=1.0,
    memory=1024,
    timeout=1800,
    include_source=False,
)
def run_hunt_career(job: tuple) -> list[dict]:
    """Execute one dungeon simulator career (one or more sequential runs sharing a temp SQLite store)."""
    _stage_local_assets()
    from sim import run as simrun

    before = _sim_tmp_dirs()
    try:
        return simrun._career(job)
    finally:
        for p in _sim_tmp_dirs() - before:
            shutil.rmtree(p, ignore_errors=True)


@app.function(
    image=image,
    volumes={"/vol": vol},
    cpu=1.0,
    memory=1024,
    timeout=1800,
    include_source=False,
)
def run_ocean_job(job: tuple) -> dict:
    """Execute one simulated ocean fishing voyage (`sim.ocean_run.run_once`)."""
    _stage_local_assets()
    from sim import ocean_run

    sc, seed, minutes, hunters, log, sets, runner = job
    return ocean_run.run_once(sc, seed, minutes, hunters=hunters, log=log, sets=sets, runner=runner)


@app.function(
    image=image,
    volumes={"/vol": vol},
    cpu=1.0,
    memory=1024,
    timeout=300,
    include_source=False,
)
def verify_remote_assets(prior_paths: list[str] | None = None) -> dict:
    """Smoke-test all staged Outlands assets and synced `--prior` SQLite snapshots inside a live Modal container."""
    _stage_local_assets()
    import ocean_nav
    import uomap
    from uo import cliloc, speech

    staged = sorted(os.listdir("/tmp/uo_install"))
    m0 = uomap.UoMap(0)
    try:
        land_count = m0.tiledata.land_count
        item_count = m0.tiledata.item_count
        map0_size = [m0.width, m0.height]
        sample_land = m0.land(1955, 2589)
    finally:
        m0.close()
    skills = uomap.skill_names()
    sp = speech.load()
    cl = cliloc.load()
    om = ocean_nav.OceanMap.load()

    priors_checked = []
    for p in prior_paths or []:
        con = sqlite3.connect(f"file:{p}?mode=ro", uri=True)
        try:
            qc = con.execute("PRAGMA quick_check").fetchone()[0]
            n_ep = con.execute("SELECT COUNT(*) FROM episodes").fetchone()[0]
            n_ev = con.execute("SELECT COUNT(*) FROM job_events").fetchone()[0]
            n_pr = con.execute("SELECT COUNT(*) FROM prices").fetchone()[0]
        finally:
            con.close()
        priors_checked.append({
            "path": p,
            "quick_check": qc,
            "episodes": n_ep,
            "job_events": n_ev,
            "prices": n_pr,
        })

    ok = (
        map0_size[0] > 0
        and land_count > 0
        and item_count > 0
        and sample_land is not None
        and len(skills) > 0
        and len(sp) > 0
        and len(cl) > 0
        and om.w > 0
        and all(x["quick_check"] == "ok" for x in priors_checked)
    )
    return {
        "ok": ok,
        "staged_files": len(staged),
        "map0_size": map0_size,
        "land_tiles": land_count,
        "item_tiles": item_count,
        "skills": len(skills),
        "speech_entries": len(sp),
        "cliloc_entries": len(cl),
        "ocean_grid_shape": [om.h, om.w],
        "priors": priors_checked,
    }
