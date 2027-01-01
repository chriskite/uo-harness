"""Host-side Modal dispatcher, asset volume sync, and offline fallback for simulator batches.

Batches of more than `SMALL_RUNS` (2) runs without `--log` or `--trace` run on Modal by default (1 physical CPU core
per career or ocean seed, zero local CPU load, no `batch_guard` wait behind other agents' batches), writing their
summaries into the same local `logs/sim_cache` as local runs. Pass `--local` (or `UO_SIM_LOCAL=1`) to force local
execution, or `--modal` (or `UO_SIM_MODAL=1`) to force Modal even for 1-2 runs. When Modal is chosen automatically
(not `--modal`) and is offline, unauthenticated, or blocked by a sandbox, execution falls back to the local pool.

CLI:
    python harness/sim/modal_run.py sync [--force]
    python harness/sim/modal_run.py status
"""
from __future__ import annotations

import argparse
import hashlib
import io
import json
import os
import sys
import tempfile
import time

HERE = os.path.dirname(os.path.abspath(__file__))
if os.path.dirname(HERE) not in sys.path:
    sys.path.insert(0, os.path.dirname(HERE))

from sim import cache  # noqa: E402

# Read-only Outlands client data files used across map/los/pathfind, multi/boats, skills, speech, cliloc, and radar.
INSTALL_FILES = (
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
    "facet00.mul",
    "hues.mul",
    "radarcol.mul",
    "gumpdata.uoo",
)

MAX_CACHED_PRIORS = 20
SYNC_STATE_PATH = os.path.join(cache.main_root(), "logs", "modal_sync.json")


def should_use_modal(
    *,
    runs: int,
    small_runs: int = 2,
    local: bool = False,
    modal_flag: bool = False,
    log: str | None = None,
    trace: str | None = None,
) -> tuple[bool, bool]:
    """Return `(use_modal, strict)`. `strict=True` raises on Modal failure; `strict=False` falls back to local."""
    if local and modal_flag:
        raise ValueError("pass at most one of --local and --modal")
    force_local = local or os.environ.get("UO_SIM_LOCAL") == "1"
    force_modal = modal_flag or os.environ.get("UO_SIM_MODAL") == "1"
    if force_local and not modal_flag:
        return False, False
    if force_modal:
        if log or trace:
            raise ValueError("--modal cannot be combined with --log or --trace (which write local files); use --local")
        return True, True
    if log or trace or runs <= small_runs:
        return False, False
    return True, False


def prior_hash(prior_rows: tuple) -> str:
    """Content sha256 of `(episodes, job_events, prices)` returned by `sim.run.read_prior`."""
    return hashlib.sha256(json.dumps(prior_rows, default=str).encode()).hexdigest()


def build_prior_db(dst_path: str, prior_rows: tuple) -> int:
    """Materialize `(episodes, job_events, prices)` into a standalone DELETE-journal SQLite database at `dst_path`."""
    import memory

    eps, evs, prices = prior_rows
    if os.path.exists(dst_path):
        os.unlink(dst_path)
    store = memory.Memory(dst_path)
    with store.con:
        store.con.executemany(
            "INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES(?,?,?,?,?)", eps
        )
        store.con.executemany(
            "INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) VALUES(?,?,?,?,?,?,?,?)", evs
        )
        store.con.executemany(
            "INSERT INTO prices(item, price_gp, t, source, note) VALUES(?,?,?,?,?)", prices
        )
    store.con.execute("PRAGMA journal_mode=DELETE")
    store.close()
    return len(eps) + len(evs)


def local_install_manifest(install_dir: str | None = None) -> tuple[str, dict[str, list[int]], str]:
    """`(root_dir, {filename: [size, mtime_ns]}, sha256)` for the install files present locally."""
    import uomap

    root = install_dir or uomap.INSTALL
    manifest: dict[str, list[int]] = {}
    for name in INSTALL_FILES:
        p = os.path.join(root, name)
        if os.path.isfile(p):
            st = os.stat(p)
            manifest[name] = [st.st_size, st.st_mtime_ns]
    if "map0.uoo" not in manifest:
        raise FileNotFoundError(f"map0.uoo not found under {root}")
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return root, manifest, digest


def _load_sync_state() -> dict:
    try:
        with open(SYNC_STATE_PATH, encoding="utf-8") as f:
            d = json.load(f)
        return d if isinstance(d, dict) else {}
    except (OSError, ValueError):
        return {}


def _save_sync_state(state: dict) -> None:
    os.makedirs(os.path.dirname(SYNC_STATE_PATH), exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=os.path.dirname(SYNC_STATE_PATH), suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(state, f, indent=2, sort_keys=True)
        os.replace(tmp, SYNC_STATE_PATH)
    except BaseException:
        try:
            os.unlink(tmp)
        except OSError:
            pass
        raise


def _read_remote_manifest(vol) -> dict[str, list[int]]:
    try:
        raw = b"".join(vol.read_file("install/.manifest.json"))
        d = json.loads(raw.decode("utf-8"))
        return d if isinstance(d, dict) else {}
    except Exception:
        return {}


def _load_modal_app():
    """Import `sim.modal_app`, pre-checking `~/.modal.toml` so offline/sandboxed runs don't print Modal's banner."""
    if not (os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET")):
        cfg = os.environ.get("MODAL_CONFIG_PATH") or os.path.expanduser("~/.modal.toml")
        with open(cfg, "rb") as f:
            if not f.read(1):
                raise RuntimeError(f"Modal config is empty: {cfg}")
    from sim import modal_app

    return modal_app


def sync_install(*, force: bool = False, install_dir: str | None = None) -> dict:
    """Ensure `/vol/install` on Modal matches the local Outlands client files, uploading only missing/changed files."""
    modal_app = _load_modal_app()

    root, local_manifest, digest = local_install_manifest(install_dir)
    state = _load_sync_state()
    if not force and state.get("install_sha") == digest:
        return {"uploaded": [], "bytes": 0, "cached": True, "install_sha": digest}

    vol = modal_app.vol
    remote_manifest = {} if force else _read_remote_manifest(vol)
    to_upload = [
        name for name, meta in sorted(local_manifest.items()) if remote_manifest.get(name) != meta
    ]
    uploaded_bytes = sum(local_manifest[name][0] for name in to_upload)

    if to_upload or remote_manifest != local_manifest:
        if to_upload:
            mb = uploaded_bytes / 1e6
            print(
                f"modal: syncing {len(to_upload)} Outlands data file(s) ({mb:.1f} MB) to volume '{modal_app.VOLUME_NAME}'...",
                file=sys.stderr,
                flush=True,
            )
        t0 = time.perf_counter()
        manifest_bytes = json.dumps(local_manifest, indent=2, sort_keys=True).encode("utf-8")
        with vol.batch_upload(force=True) as batch:
            for name in to_upload:
                batch.put_file(os.path.join(root, name), f"/install/{name}")
            batch.put_file(io.BytesIO(manifest_bytes), "/install/.manifest.json")
        if to_upload:
            dt = time.perf_counter() - t0
            print(f"modal: synced {len(to_upload)} file(s) in {dt:.1f} s", file=sys.stderr, flush=True)

    state["install_sha"] = digest
    _save_sync_state(state)
    return {
        "uploaded": to_upload,
        "bytes": uploaded_bytes,
        "cached": False,
        "install_sha": digest,
    }


def sync_prior(prior_rows: tuple) -> str:
    """Ensure `/vol/priors/<sha>.prior.db` exists on Modal and return its container path."""
    modal_app = _load_modal_app()

    sha = prior_hash(prior_rows)
    rel_name = f"{sha}.prior.db"
    container_path = f"/vol/priors/{rel_name}"
    state = _load_sync_state()
    known: list[str] = list(state.get("priors") or [])
    if sha in known:
        return container_path

    vol = modal_app.vol
    try:
        entries = list(vol.listdir("priors"))
    except Exception:
        entries = []
    existing_names = {os.path.basename(e.path.rstrip("/")) for e in entries}

    if rel_name not in existing_names:
        t0 = time.perf_counter()
        tmp_dir = tempfile.mkdtemp(prefix="modal_prior_")
        tmp_db = os.path.join(tmp_dir, rel_name)
        try:
            n_rows = build_prior_db(tmp_db, prior_rows)
            sz_mb = os.path.getsize(tmp_db) / 1e6
            print(
                f"modal: uploading prior snapshot {sha[:12]} ({n_rows} rows, {sz_mb:.1f} MB)...",
                file=sys.stderr,
                flush=True,
            )
            with vol.batch_upload(force=True) as batch:
                batch.put_file(tmp_db, f"/priors/{rel_name}")
            print(f"modal: prior {sha[:12]} uploaded in {time.perf_counter() - t0:.1f} s", file=sys.stderr, flush=True)
        finally:
            try:
                if os.path.exists(tmp_db):
                    os.unlink(tmp_db)
                os.rmdir(tmp_dir)
            except OSError:
                pass

        # Prune oldest prior files past MAX_CACHED_PRIORS so the volume stays tidy.
        if len(entries) >= MAX_CACHED_PRIORS:
            by_mtime = sorted(entries, key=lambda e: getattr(e, "mtime", 0))
            for old in by_mtime[: len(entries) - MAX_CACHED_PRIORS + 1]:
                if os.path.basename(old.path.rstrip("/")) != rel_name:
                    try:
                        vol.remove_file(old.path)
                    except Exception:
                        pass

    known = [x for x in known if x != sha] + [sha]
    state["priors"] = known[-MAX_CACHED_PRIORS:]
    _save_sync_state(state)
    return container_path


def _rewrite_career_prior(careers: list[tuple], remote_prior: str | None) -> list[tuple]:
    if not remote_prior:
        return careers
    out = []
    for career_id, runs in careers:
        new_runs = []
        for job in runs:
            # job[9] is `prior` in sim/run.py
            if job[9]:
                job = (*job[:9], remote_prior, *job[10:])
            new_runs.append(job)
        out.append((career_id, new_runs))
    return out


def dispatch_hunt(
    careers: list[tuple],
    *,
    prior_rows: tuple | None = None,
    strict: bool = False,
) -> list[dict] | None:
    """Run `sim/run.py` careers on Modal. Returns `None` on setup/connection failure when `strict=False`."""
    total_runs = sum(len(rs) for _, rs in careers)
    try:
        modal_app = _load_modal_app()

        sync_install()
        remote_prior = sync_prior(prior_rows) if prior_rows is not None else None
        payload = _rewrite_career_prior(careers, remote_prior)
        t0 = time.perf_counter()
        print(
            f"modal: running {total_runs} hunt run(s) across {len(payload)} Modal container(s)...",
            file=sys.stderr,
            flush=True,
        )
        with modal_app.app.run():
            results = [r for rs in modal_app.run_hunt_career.map(payload) for r in rs]
        dt = time.perf_counter() - t0
        print(f"modal: {len(results)} hunt run(s) done in {dt:.1f} s", file=sys.stderr, flush=True)
        return results
    except Exception as e:
        if strict:
            raise
        msg = str(e).strip().splitlines()[0] if str(e).strip() else repr(e)
        print(f"modal: unavailable ({type(e).__name__}: {msg}); running locally", file=sys.stderr, flush=True)
        return None


def dispatch_ocean(jobs: list[tuple], *, strict: bool = False) -> list[dict] | None:
    """Run `sim/ocean_run.py` jobs on Modal. Returns `None` on setup/connection failure when `strict=False`."""
    try:
        modal_app = _load_modal_app()

        sync_install()
        t0 = time.perf_counter()
        print(
            f"modal: running {len(jobs)} ocean run(s) on Modal...",
            file=sys.stderr,
            flush=True,
        )
        with modal_app.app.run():
            results = list(modal_app.run_ocean_job.map(jobs))
        dt = time.perf_counter() - t0
        print(f"modal: {len(results)} ocean run(s) done in {dt:.1f} s", file=sys.stderr, flush=True)
        return results
    except Exception as e:
        if strict:
            raise
        msg = str(e).strip().splitlines()[0] if str(e).strip() else repr(e)
        print(f"modal: unavailable ({type(e).__name__}: {msg}); running locally", file=sys.stderr, flush=True)
        return None


def status() -> dict:
    """Report local sync state and remote Modal volume contents."""
    modal_app = _load_modal_app()

    _, local_manifest, digest = local_install_manifest()
    state = _load_sync_state()
    remote_manifest = _read_remote_manifest(modal_app.vol)
    try:
        priors = [os.path.basename(e.path.rstrip("/")) for e in modal_app.vol.listdir("priors")]
    except Exception:
        priors = []
    try:
        caches = [os.path.basename(e.path.rstrip("/")) for e in modal_app.vol.listdir("cache")]
    except Exception:
        caches = []
    return {
        "volume": modal_app.VOLUME_NAME,
        "local_files": len(local_manifest),
        "local_bytes": sum(v[0] for v in local_manifest.values()),
        "local_sha": digest,
        "remote_files": len(remote_manifest),
        "in_sync": remote_manifest == local_manifest,
        "ocean_grid_cached": "ocean_grid_f0.npz" in caches,
        "priors_cached": len(priors),
        "state_file": SYNC_STATE_PATH,
        "state": state,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Manage Modal volume sync for uo-harness simulators")
    sub = ap.add_subparsers(dest="cmd", required=True)
    p_sync = sub.add_parser("sync", help="upload missing/updated Outlands data files to the Modal volume")
    p_sync.add_argument("--force", action="store_true", help="re-upload all install files")
    sub.add_parser("status", help="check local vs remote Modal volume sync state")
    args = ap.parse_args(argv)

    if args.cmd == "sync":
        info = sync_install(force=args.force)
        print(json.dumps(info, indent=2))
        return 0
    if args.cmd == "status":
        print(json.dumps(status(), indent=2))
        return 0
    return 1


if __name__ == "__main__":
    sys.exit(main())
