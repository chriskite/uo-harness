"""Modal cloud definitions for simulator batch fan-out (harness/sim/modal_run.py).

Imported lazily by `sim.modal_run` only when dispatching to Modal (importing `modal` reads `~/.modal.toml`, which is
absent or unreadable in offline/sandboxed environments). Inside each Linux container:
- `/app/harness` holds this checkout's `harness/` code and JSON data (mounted on container startup, `copy=False`, so
  local edits in any worktree run immediately without rebuilding the container image).
- `/app/outlands_packet_table.json` holds the packet table.
- `/vol/install` holds the read-only Outlands `.uoo`/`.mul`/`.idx`/`.enu` files (`UO_INSTALL=/vol/install`).
- `/vol/cache/ocean_grid_f0.npz` holds the precomputed ocean routing grid (`UO_OCEAN_GRID`).
- `/vol/priors/<sha256>.prior.db` holds pre-seeded `--prior` SQLite snapshots.
"""
from __future__ import annotations

import glob
import os
import shutil
import tempfile

import modal

HERE = os.path.dirname(os.path.abspath(__file__))
HARNESS_DIR = os.path.dirname(HERE)
REPO_DIR = os.path.dirname(HARNESS_DIR)
PACKET_TABLE = os.path.join(REPO_DIR, "outlands_packet_table.json")

APP_NAME = "uo-harness-sim"
VOLUME_NAME = "uo-harness-sim"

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
    """Copy volume install files sequentially onto local container NVMe (`/tmp/uo_install`) once per container so
    random 4 KB `mmap` reads never fault across the network FUSE volume, and ensure `/app/logs` exists for local
    `ocean_nav` `.npz` grid caches."""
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
        dst = os.path.join(dst_dir, name)
        if not os.path.exists(dst):
            shutil.copyfile(os.path.join(src_dir, name), dst)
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

