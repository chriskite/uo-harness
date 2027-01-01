"""Host-side Modal dispatcher, repeatable asset/prior volume sync, remote health check, and offline fallback.

Batches of more than `SMALL_RUNS` (2) runs without `--log` or `--trace` run on Modal by default (1 physical CPU core
per career or ocean seed, zero local CPU load, no `batch_guard` wait behind other agents' batches), writing their
summaries into the same local `logs/sim_cache` as local runs. Pass `--local` (or `UO_SIM_LOCAL=1`) to force local
execution, or `--modal` (or `UO_SIM_MODAL=1`) to force Modal even for 1-2 runs. When Modal is chosen automatically
(not `--modal`) and is offline, unauthenticated, or blocked by a sandbox, execution falls back to the local pool.

Repeatable sync & verification CLI (run after an Outlands client patch, on a new machine, or to verify Modal health):
    python harness/sim/modal_run.py sync [--check] [--dry-run] [--force] [--prior DB | --no-prior]
    python harness/sim/modal_run.py status
    python harness/sim/modal_run.py check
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

# Auto-discover top-level read-only Outlands client data files (`uomap.INSTALL`), never descending into `ClassicUO/`
# (which holds `settings.json`, Constraint 3) and skipping executables and giant visual/audio/font archives unused by
# headless simulation. Any new `.uoo`/`.mul`/`.idx`/`.enu`/`.def`/`.txt`/`.rle` data file added by a future client
# patch is picked up automatically.
ALLOWED_INSTALL_EXTS = (".uoo", ".mul", ".idx", ".enu", ".def", ".txt", ".rle")
SKIP_INSTALL_EXACT = frozenset({
    "anim.uoo",
    "art.uoo",
    "gumps.uoo",
    "fonts.uoo",
    "fonts.mul",
    "sound.mul",
    "soundidx.mul",
    "light.mul",
    "lightidx.mul",
})
SKIP_INSTALL_PREFIXES = ("unifont", "outlands.exe", "classicuo.exe", "settings")
REQUIRED_INSTALL_FILES = ("map0.uoo", "landdata.uoo", "artdata.uoo", "texmaps.uoo", "speech.mul", "Cliloc.enu")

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


def discover_install_files(install_dir: str) -> list[str]:
    """Return sorted top-level filenames under `install_dir` eligible for headless simulator sync."""
    out: list[str] = []
    for name in sorted(os.listdir(install_dir)):
        p = os.path.join(install_dir, name)
        if not os.path.isfile(p):
            continue
        low = name.lower()
        if not low.endswith(ALLOWED_INSTALL_EXTS):
            continue
        if low in SKIP_INSTALL_EXACT or low.startswith(SKIP_INSTALL_PREFIXES):
            continue
        out.append(name)
    return out


def local_install_manifest(install_dir: str | None = None) -> tuple[str, dict[str, list[int]], str]:
    """`(root_dir, {filename: [size, mtime_ns]}, sha256)` for all eligible Outlands data files present locally."""
    import uomap

    root = install_dir or uomap.INSTALL
    manifest: dict[str, list[int]] = {}
    for name in discover_install_files(root):
        st = os.stat(os.path.join(root, name))
        manifest[name] = [st.st_size, st.st_mtime_ns]
    missing = [req for req in REQUIRED_INSTALL_FILES if req not in manifest]
    if missing:
        raise FileNotFoundError(f"missing required Outlands file(s) under {root}: {', '.join(missing)}")
    digest = hashlib.sha256(json.dumps(manifest, sort_keys=True).encode()).hexdigest()
    return root, manifest, digest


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


def scenario_player_serials() -> list[int]:
    """Distinct `player.serial` values across every modeled simulator scenario."""
    from sim import scenario, simjobs

    return sorted({int(scenario.load(name)["player"]["serial"]) for name in simjobs.scenarios()})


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


def _remote_prior_names(vol) -> tuple[list, set[str]]:
    try:
        entries = list(vol.listdir("priors"))
    except Exception:
        entries = []
    return entries, {os.path.basename(e.path.rstrip("/")) for e in entries}


def _load_modal_app():
    """Import `sim.modal_app`, pre-checking `~/.modal.toml` so offline/sandboxed runs don't print Modal's banner."""
    if not (os.environ.get("MODAL_TOKEN_ID") and os.environ.get("MODAL_TOKEN_SECRET")):
        cfg = os.environ.get("MODAL_CONFIG_PATH") or os.path.expanduser("~/.modal.toml")
        with open(cfg, "rb") as f:
            if not f.read(1):
                raise RuntimeError(f"Modal config is empty: {cfg}")
    from sim import modal_app

    return modal_app


def sync_install(
    *,
    force: bool = False,
    verify_remote: bool = False,
    dry_run: bool = False,
    install_dir: str | None = None,
) -> dict:
    """Ensure `/vol/install` on Modal matches the local Outlands client files, uploading missing/changed files.

    `verify_remote=False` (used on every batch's hot path) short-circuits via `logs/modal_sync.json` when the local
    install manifest hash hasn't changed. `verify_remote=True` (used by CLI `sync` and automatic recovery) always reads
    `/install/.manifest.json` from the remote Modal volume so a reset or switched volume is healed automatically.
    """
    modal_app = _load_modal_app()

    root, local_manifest, digest = local_install_manifest(install_dir)
    state = _load_sync_state()
    if not force and not verify_remote and not dry_run and state.get("install_sha") == digest:
        return {"uploaded": [], "removed": [], "bytes": 0, "cached": True, "install_sha": digest}

    vol = modal_app.vol
    remote_manifest = {} if force else _read_remote_manifest(vol)
    to_upload = [
        name for name, meta in sorted(local_manifest.items()) if remote_manifest.get(name) != meta
    ]
    to_remove = sorted(set(remote_manifest) - set(local_manifest)) if not force else []
    uploaded_bytes = sum(local_manifest[name][0] for name in to_upload)

    if dry_run:
        return {
            "dry_run": True,
            "volume": modal_app.VOLUME_NAME,
            "local_files": len(local_manifest),
            "to_upload": to_upload,
            "to_remove": to_remove,
            "bytes": uploaded_bytes,
            "in_sync": not to_upload and not to_remove and remote_manifest == local_manifest,
            "install_sha": digest,
        }

    if to_upload or to_remove or remote_manifest != local_manifest:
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
        for stale in to_remove:
            try:
                vol.remove_file(f"install/{stale}")
            except Exception:
                pass
        if to_upload:
            dt = time.perf_counter() - t0
            print(f"modal: synced {len(to_upload)} file(s) in {dt:.1f} s", file=sys.stderr, flush=True)

    state["install_sha"] = digest
    state["volume"] = modal_app.VOLUME_NAME
    _save_sync_state(state)
    return {
        "uploaded": to_upload,
        "removed": to_remove,
        "bytes": uploaded_bytes,
        "cached": False,
        "total_files": len(local_manifest),
        "install_sha": digest,
    }


def sync_prior(prior_rows: tuple, *, force: bool = False, verify_remote: bool = False, dry_run: bool = False) -> str:
    """Ensure `/vol/priors/<sha>.prior.db` exists on Modal and return its container path."""
    modal_app = _load_modal_app()

    sha = prior_hash(prior_rows)
    rel_name = f"{sha}.prior.db"
    container_path = f"/vol/priors/{rel_name}"
    state = _load_sync_state()
    known: list[str] = list(state.get("priors") or [])
    if not force and not verify_remote and not dry_run and sha in known:
        return container_path

    vol = modal_app.vol
    entries, existing_names = _remote_prior_names(vol)
    need_upload = force or rel_name not in existing_names
    if dry_run:
        return container_path

    if need_upload:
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


def sync_live_priors(
    db_path: str | None = None,
    *,
    force: bool = False,
    verify_remote: bool = True,
    dry_run: bool = False,
) -> list[dict]:
    """Extract and sync `--prior` snapshots for every modeled scenario character from `db_path` (default `live_db()`)."""
    from sim import run as simrun

    db = db_path or simrun.live_db()
    if not os.path.isfile(db):
        return []
    modal_app = _load_modal_app()
    _, existing_names = _remote_prior_names(modal_app.vol)
    synced: list[dict] = []
    for serial in scenario_player_serials():
        rows = simrun.read_prior(db, serial)
        sha = prior_hash(rows)
        rel_name = f"{sha}.prior.db"
        already = rel_name in existing_names and not force
        path = f"/vol/priors/{rel_name}" if dry_run else sync_prior(
            rows, force=force, verify_remote=verify_remote, dry_run=dry_run
        )
        synced.append({
            "serial": f"0x{serial:08X}",
            "prior_sha": sha,
            "episodes": len(rows[0]),
            "job_events": len(rows[1]),
            "prices": len(rows[2]),
            "remote_path": path,
            "uploaded": not already,
        })
    return synced


def check_remote(prior_paths: list[str] | None = None) -> dict:
    """Run a live smoke check inside a Modal container verifying staged Outlands assets and synced prior DBs."""
    modal_app = _load_modal_app()
    if prior_paths is None:
        _, names = _remote_prior_names(modal_app.vol)
        prior_paths = [f"/vol/priors/{n}" for n in sorted(names) if n.endswith(".prior.db")][-3:]
    t0 = time.perf_counter()
    with modal_app.app.run():
        res = modal_app.verify_remote_assets.remote(prior_paths)
    res["elapsed_s"] = round(time.perf_counter() - t0, 2)
    return res


def _is_missing_volume_asset(err: BaseException) -> bool:
    msg = str(err)
    return isinstance(err, FileNotFoundError) or (
        ("FileNotFoundError" in msg or "No such file or directory" in msg)
        and ("/vol/" in msg or "/tmp/uo_install" in msg)
    )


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
    """Run `sim/run.py` careers on Modal. Self-heals volume state once if a remote asset is missing; returns `None` on
    setup/connection failure when `strict=False`."""
    total_runs = sum(len(rs) for _, rs in careers)
    try:
        modal_app = _load_modal_app()
        for attempt in range(2):
            verify = attempt > 0
            sync_install(verify_remote=verify)
            remote_prior = sync_prior(prior_rows, verify_remote=verify) if prior_rows is not None else None
            payload = _rewrite_career_prior(careers, remote_prior)
            t0 = time.perf_counter()
            print(
                f"modal: running {total_runs} hunt run(s) across {len(payload)} Modal container(s)...",
                file=sys.stderr,
                flush=True,
            )
            try:
                with modal_app.app.run():
                    results = [r for rs in modal_app.run_hunt_career.map(payload) for r in rs]
                dt = time.perf_counter() - t0
                print(f"modal: {len(results)} hunt run(s) done in {dt:.1f} s", file=sys.stderr, flush=True)
                return results
            except Exception as inner:
                if attempt == 0 and _is_missing_volume_asset(inner):
                    print("modal: remote volume asset missing; re-verifying volume sync and retrying...",
                          file=sys.stderr, flush=True)
                    continue
                raise
    except Exception as e:
        if strict:
            raise
        msg = str(e).strip().splitlines()[0] if str(e).strip() else repr(e)
        print(f"modal: unavailable ({type(e).__name__}: {msg}); running locally", file=sys.stderr, flush=True)
        return None
    return None


def dispatch_ocean(jobs: list[tuple], *, strict: bool = False) -> list[dict] | None:
    """Run `sim/ocean_run.py` jobs on Modal. Self-heals volume state once if a remote asset is missing; returns `None`
    on setup/connection failure when `strict=False`."""
    try:
        modal_app = _load_modal_app()
        for attempt in range(2):
            sync_install(verify_remote=attempt > 0)
            t0 = time.perf_counter()
            print(f"modal: running {len(jobs)} ocean run(s) on Modal...", file=sys.stderr, flush=True)
            try:
                with modal_app.app.run():
                    results = list(modal_app.run_ocean_job.map(jobs))
                dt = time.perf_counter() - t0
                print(f"modal: {len(results)} ocean run(s) done in {dt:.1f} s", file=sys.stderr, flush=True)
                return results
            except Exception as inner:
                if attempt == 0 and _is_missing_volume_asset(inner):
                    print("modal: remote volume asset missing; re-verifying volume sync and retrying...",
                          file=sys.stderr, flush=True)
                    continue
                raise
    except Exception as e:
        if strict:
            raise
        msg = str(e).strip().splitlines()[0] if str(e).strip() else repr(e)
        print(f"modal: unavailable ({type(e).__name__}: {msg}); running locally", file=sys.stderr, flush=True)
        return None
    return None


def status(db_path: str | None = None) -> dict:
    """Report local vs remote Modal volume sync state for both Outlands client files and live `--prior` snapshots."""
    from sim import run as simrun

    modal_app = _load_modal_app()
    _, local_manifest, digest = local_install_manifest()
    state = _load_sync_state()
    remote_manifest = _read_remote_manifest(modal_app.vol)
    missing_or_changed = [
        name for name, meta in sorted(local_manifest.items()) if remote_manifest.get(name) != meta
    ]
    extra_remote = sorted(set(remote_manifest) - set(local_manifest))

    _, remote_priors = _remote_prior_names(modal_app.vol)
    db = db_path or simrun.live_db()
    live_priors = []
    if os.path.isfile(db):
        for serial in scenario_player_serials():
            sha = prior_hash(simrun.read_prior(db, serial))
            live_priors.append({
                "serial": f"0x{serial:08X}",
                "prior_sha": sha,
                "on_remote": f"{sha}.prior.db" in remote_priors,
            })

    return {
        "volume": modal_app.VOLUME_NAME,
        "local_files": len(local_manifest),
        "local_bytes": sum(v[0] for v in local_manifest.values()),
        "local_sha": digest,
        "remote_files": len(remote_manifest),
        "in_sync": not missing_or_changed and not extra_remote and remote_manifest == local_manifest,
        "missing_or_changed": missing_or_changed,
        "extra_remote": extra_remote,
        "priors_cached_total": len(remote_priors),
        "live_priors": live_priors,
        "priors_in_sync": all(p["on_remote"] for p in live_priors),
        "state_file": SYNC_STATE_PATH,
        "state": state,
    }


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description="Sync and verify Outlands data & prior snapshots on Modal")
    sub = ap.add_subparsers(dest="cmd", required=True)

    p_sync = sub.add_parser(
        "sync",
        help="verify remote volume and upload any missing/updated Outlands client files and live --prior snapshots",
    )
    p_sync.add_argument("--force", action="store_true", help="re-upload all install files and prior snapshots")
    p_sync.add_argument("--dry-run", action="store_true", help="report what would be uploaded without modifying Modal")
    p_sync.add_argument("--prior", default=None, metavar="DB", help="sync prior snapshots from DB (default: live_db)")
    p_sync.add_argument("--no-prior", action="store_true", help="skip syncing live --prior SQLite snapshots")
    p_sync.add_argument("--check", action="store_true", help="also run a remote container smoke check after syncing")

    p_status = sub.add_parser("status", help="compare local Outlands files and live priors against the Modal volume")
    p_status.add_argument("--prior", default=None, metavar="DB", help="check prior snapshots against DB (default: live_db)")

    sub.add_parser("check", help="run a live Modal container smoke check opening maps, tiledata, speech, cliloc & priors")

    args = ap.parse_args(argv)

    if args.cmd == "sync":
        install_info = sync_install(force=args.force, verify_remote=True, dry_run=args.dry_run)
        priors_info = (
            []
            if args.no_prior
            else sync_live_priors(args.prior, force=args.force, verify_remote=True, dry_run=args.dry_run)
        )
        out: dict = {"install": install_info, "priors": priors_info}
        if args.check and not args.dry_run:
            out["check"] = check_remote([p["remote_path"] for p in priors_info] or None)
        print(json.dumps(out, indent=2))
        return 0 if (not args.check or args.dry_run or out["check"].get("ok")) else 1

    if args.cmd == "status":
        print(json.dumps(status(args.prior), indent=2))
        return 0

    if args.cmd == "check":
        res = check_remote()
        print(json.dumps(res, indent=2))
        return 0 if res.get("ok") else 1

    return 1


if __name__ == "__main__":
    sys.exit(main())
