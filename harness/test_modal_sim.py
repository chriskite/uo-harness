"""Tests for Modal simulator dispatch policy, prior snapshot materialization, cache-key invariance, and fallback.

Run: python harness/test_modal_sim.py
"""
from __future__ import annotations

import os
import sqlite3
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

import cpu_budget  # noqa: E402
import memory  # noqa: E402
from sim import modal_run  # noqa: E402
from sim import run as simrun  # noqa: E402
from sim import simjobs  # noqa: E402

FAILURES: list[str] = []


def check(name: str, cond: bool, extra: str = "") -> None:
    print(f"  [{'OK' if cond else 'FAIL'}] {name} {extra}")
    if not cond:
        FAILURES.append(name)


def test_should_use_modal() -> None:
    print("== should_use_modal: default >2 runs, --local/--modal overrides, --log/--trace stay local ==")
    old_local = os.environ.pop("UO_SIM_LOCAL", None)
    old_modal = os.environ.pop("UO_SIM_MODAL", None)
    try:
        check("1 run defaults to local", modal_run.should_use_modal(runs=1) == (False, False))
        check("2 runs defaults to local", modal_run.should_use_modal(runs=2) == (False, False))
        check("3 runs defaults to auto-Modal (non-strict)", modal_run.should_use_modal(runs=3) == (True, False))
        check("96 runs defaults to auto-Modal (non-strict)", modal_run.should_use_modal(runs=96) == (True, False))
        check("--local forces local on 96 runs", modal_run.should_use_modal(runs=96, local=True) == (False, False))
        check("--modal forces strict Modal on 1 run", modal_run.should_use_modal(runs=1, modal_flag=True) == (True, True))
        check("--log keeps 96 runs local", modal_run.should_use_modal(runs=96, log="out.log") == (False, False))
        check("--trace keeps 96 runs local", modal_run.should_use_modal(runs=96, trace="traces") == (False, False))

        os.environ["UO_SIM_LOCAL"] = "1"
        check("UO_SIM_LOCAL=1 forces local", modal_run.should_use_modal(runs=96) == (False, False))
        os.environ.pop("UO_SIM_LOCAL", None)

        os.environ["UO_SIM_MODAL"] = "1"
        check("UO_SIM_MODAL=1 forces strict Modal on 1 run", modal_run.should_use_modal(runs=1) == (True, True))
        os.environ.pop("UO_SIM_MODAL", None)

        for kwargs, label in (
            ({"runs": 10, "local": True, "modal_flag": True}, "both --local and --modal rejected"),
            ({"runs": 10, "modal_flag": True, "log": "x.log"}, "--modal with --log rejected"),
            ({"runs": 10, "modal_flag": True, "trace": "tr"}, "--modal with --trace rejected"),
        ):
            raised = False
            try:
                modal_run.should_use_modal(**kwargs)
            except ValueError:
                raised = True
            check(label, raised)
    finally:
        if old_local is not None:
            os.environ["UO_SIM_LOCAL"] = old_local
        if old_modal is not None:
            os.environ["UO_SIM_MODAL"] = old_modal


def test_cache_key_and_simjobs() -> None:
    print("== cache_key & simjobs: --local / --modal share identical cache keys and stay out of viz schema ==")
    ap = simrun.arg_parser()
    a_def = ap.parse_args(["--scenario", "mausoleum", "--runs", "16", "--seed", "17"])
    a_loc = ap.parse_args(["--scenario", "mausoleum", "--runs", "16", "--seed", "17", "--local"])
    a_mod = ap.parse_args(["--scenario", "mausoleum", "--runs", "16", "--seed", "17", "--modal"])
    k_def = simrun.cache_key(a_def, [], 16, prior_rows=None)
    k_loc = simrun.cache_key(a_loc, [], 16, prior_rows=None)
    k_mod = simrun.cache_key(a_mod, [], 16, prior_rows=None)
    check("default and --local produce identical cache key", k_def is not None and k_def == k_loc)
    check("default and --modal produce identical cache key", k_def == k_mod)

    schema_flags = {e["flag"] for e in simjobs.parser_schema(ap, simjobs.RUN_OWN)}
    check("--local excluded from viz Sim page schema", "--local" not in schema_flags)
    check("--modal excluded from viz Sim page schema", "--modal" not in schema_flags)

    try:
        from sim import ocean_run
    except ImportError:
        ocean_run = None
    if ocean_run is not None:
        oap = ocean_run.arg_parser()
        oa_def = oap.parse_args(["--runs", "20", "--seed", "601"])
        oa_loc = oap.parse_args(["--runs", "20", "--seed", "601", "--local"])
        oa_mod = oap.parse_args(["--runs", "20", "--seed", "601", "--modal"])
        from sim import cache
        ok_def = cache.key({"sim": "ocean", **{k: v for k, v in vars(oa_def).items() if k not in ocean_run._UNCACHED}}, [], None)
        ok_loc = cache.key({"sim": "ocean", **{k: v for k, v in vars(oa_loc).items() if k not in ocean_run._UNCACHED}}, [], None)
        ok_mod = cache.key({"sim": "ocean", **{k: v for k, v in vars(oa_mod).items() if k not in ocean_run._UNCACHED}}, [], None)
        check("ocean_run default/--local/--modal share identical cache key", ok_def == ok_loc == ok_mod)


def test_prior_db_roundtrip() -> None:
    print("== build_prior_db & seed_prior: .prior.db copy matches direct seed_prior row-for-row ==")
    with tempfile.TemporaryDirectory() as d:
        src_path = os.path.join(d, "live.db")
        src = memory.Memory(src_path)
        serial = 0x12345
        with src.con:
            src.con.execute(
                "INSERT INTO episodes(loop, t_start, t_end, data, char_serial) VALUES(?,?,?,?,?)",
                ("hunt", 1000.0, 1600.0, '{"kills": 12}', serial),
            )
            src.con.execute(
                "INSERT INTO job_events(t, job, kind, facet, x, y, data, char_serial) VALUES(?,?,?,?,?,?,?,?)",
                (1200.0, "hunt", "fight", 0, 5200, 700, '{"name": "skeleton"}', serial),
            )
            src.con.execute(
                "INSERT INTO prices(item, price_gp, t, source, note) VALUES(?,?,?,?,?)",
                ("loot:arcane scroll", 450, 1100.0, "user", None),
            )
        src.close()

        rows = simrun.read_prior(src_path, serial)
        prebuilt = os.path.join(d, "snap.prior.db")
        n_built = modal_run.build_prior_db(prebuilt, rows)
        check("build_prior_db returns episode + event count", n_built == 2, f"got {n_built}")

        db_direct = os.path.join(d, "direct", "harness.db")
        os.makedirs(os.path.dirname(db_direct), exist_ok=True)
        n_direct = simrun.seed_prior(db_direct, src_path, serial)

        db_copied = os.path.join(d, "copied", "harness.db")
        n_copied = simrun.seed_prior(db_copied, prebuilt, serial)
        check("seed_prior(.prior.db) returns same count", n_copied == n_direct == 2)

        c1 = sqlite3.connect(db_direct)
        c2 = sqlite3.connect(db_copied)
        try:
            for table in ("episodes", "job_events", "prices"):
                r1 = c1.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                r2 = c2.execute(f"SELECT * FROM {table} ORDER BY rowid").fetchall()
                check(f"{table} rows identical between direct and .prior.db", r1 == r2, f"{len(r1)} vs {len(r2)}")
        finally:
            c1.close()
            c2.close()


def test_offline_fallback_and_cpu_budget() -> None:
    print("== offline fallback & UO_ALL_CPUS: missing config falls back cleanly without banner ==")
    old_cfg = os.environ.get("MODAL_CONFIG_PATH")
    old_tok = os.environ.pop("MODAL_TOKEN_ID", None)
    old_sec = os.environ.pop("MODAL_TOKEN_SECRET", None)
    try:
        os.environ["MODAL_CONFIG_PATH"] = os.path.join(tempfile.gettempdir(), "nonexistent_modal_toml_12345")
        got = modal_run.dispatch_hunt([(0, [])], strict=False)
        check("non-strict dispatch_hunt returns None when config missing", got is None)
        raised = False
        try:
            modal_run.dispatch_hunt([(0, [])], strict=True)
        except OSError:
            raised = True
        check("strict dispatch_hunt raises when config missing", raised)
    finally:
        if old_cfg is None:
            os.environ.pop("MODAL_CONFIG_PATH", None)
        else:
            os.environ["MODAL_CONFIG_PATH"] = old_cfg
        if old_tok is not None:
            os.environ["MODAL_TOKEN_ID"] = old_tok
        if old_sec is not None:
            os.environ["MODAL_TOKEN_SECRET"] = old_sec

    old_all = os.environ.get("UO_ALL_CPUS")
    try:
        os.environ["UO_ALL_CPUS"] = "1"
        check("UO_ALL_CPUS=1 exposes 0 game_cpus", cpu_budget.game_cpus() == [])
        check("UO_ALL_CPUS=1 exposes all cores to cpus()", len(cpu_budget.cpus()) >= len(cpu_budget.cores()))
    finally:
        if old_all is None:
            os.environ.pop("UO_ALL_CPUS", None)
        else:
            os.environ["UO_ALL_CPUS"] = old_all


def test_discover_install_files_and_recovery() -> None:
    print("== discover_install_files: auto-discovers map/table files, never ClassicUO/settings or huge media ==")
    with tempfile.TemporaryDirectory() as d:
        for keep in ("map0.uoo", "map2.uoo", "landdata.uoo", "artdata.uoo", "texmaps.uoo",
                     "speech.mul", "Cliloc.enu", "Skills.idx", "skills.mul", "doors.txt", "new_patch_table.def"):
            with open(os.path.join(d, keep), "wb") as f:
                f.write(b"ok")
        for skip in ("anim.uoo", "art.uoo", "gumps.uoo", "fonts.uoo", "sound.mul", "unifont12.mul",
                     "Outlands.exe", "Outlands.exe.json", "settings.json", "Cliloc.jpn"):
            with open(os.path.join(d, skip), "wb") as f:
                f.write(b"skip")
        os.makedirs(os.path.join(d, "ClassicUO"))
        with open(os.path.join(d, "ClassicUO", "settings.json"), "wb") as f:
            f.write(b"secret")

        found = modal_run.discover_install_files(d)
        check("discovers required + new patch files", "map0.uoo" in found and "map2.uoo" in found
              and "new_patch_table.def" in found, str(found))
        check("never includes settings.json, executables, or subdirectories",
              not any("settings" in x.lower() or "outlands.exe" in x.lower() or "classicuo" in x.lower() for x in found))
        check("skips giant sprite/audio/font archives and non-enu clilocs",
              not ({"anim.uoo", "art.uoo", "gumps.uoo", "sound.mul", "unifont12.mul", "Cliloc.jpn"} & set(found)))

        root, manifest, sha = modal_run.local_install_manifest(d)
        check("local_install_manifest hashes all discovered files", root == d and len(manifest) == len(found) and len(sha) == 64)

        os.unlink(os.path.join(d, "map0.uoo"))
        missing_raised = False
        try:
            modal_run.local_install_manifest(d)
        except FileNotFoundError:
            missing_raised = True
        check("missing required map0.uoo raises FileNotFoundError", missing_raised)

    check("recognizes missing /vol/ FileNotFoundError for self-healing retry",
          modal_run._is_missing_volume_asset(RuntimeError("FileNotFoundError: [Errno 2] No such file or directory: '/vol/install/map0.uoo'")))
    check("ignores unrelated runtime errors",
          not modal_run._is_missing_volume_asset(ValueError("bad scenario")))


def main() -> int:
    for fn in (
        test_should_use_modal,
        test_cache_key_and_simjobs,
        test_prior_db_roundtrip,
        test_offline_fallback_and_cpu_budget,
        test_discover_install_files_and_recovery,
    ):
        fn()
    print("\n" + ("ALL PASS" if not FAILURES else f"FAILED: {FAILURES}"))
    return 1 if FAILURES else 0


if __name__ == "__main__":
    sys.exit(main())
