"""Main universe orchestrator with Graceful Shutdown (SIGINT/SIGTERM) and CLI. # [ALIFE-T017]"""

from __future__ import annotations

import argparse
import signal
import subprocess
import sys
import time
import webbrowser
from pathlib import Path

from core.config import Settings, load_settings
from core.engine import SimulationEngine


def build_arg_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="A-Life Ecosystem Universe Engine (v1.0.0-alife)")
    parser.add_argument("--config", default="settings.json", help="Path to settings.json")
    parser.add_argument("--mode", choices=["ramdisk", "local_sandbox", "memory_lab"], default=None)
    parser.add_argument("--ticks", type=int, default=0, help="Ticks to run (0 = infinite until Ctrl+C)")
    parser.add_argument("--seed", type=int, default=42, help="Deterministic RNG seed")
    parser.add_argument("--recover", action="store_true", help="Resume from existing manifest.sqlite3")
    parser.add_argument("--auto-recover", action="store_true", help="Resume if manifest.sqlite3 already exists, else start fresh")
    parser.add_argument("--recover-zip", default=None, help="Restore workspace from backup .zip before starting")
    parser.add_argument("--fast", action="store_true", help="Run at full CPU speed without tick sleep delay")
    parser.add_argument("--with-dashboard", action="store_true", help="Launch GodEye Studio alongside engine")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open browser with --with-dashboard")
    return parser


def _install_signal_handlers(engine: SimulationEngine) -> None:
    def _handle_signal(signum: int, _frame: object) -> None:
        if not engine.shutdown_requested:
            print(f"\n[Engine] Signal {signum} received -> completing Phase 3 before hibernation...")
        engine.shutdown_requested = True

    signal.signal(signal.SIGINT, _handle_signal)
    if hasattr(signal, "SIGTERM"):
        signal.signal(signal.SIGTERM, _handle_signal)


def _attach_phase2_plugins(engine: SimulationEngine) -> object | None:
    """Attach genetics, instinct, interaction, speciation, and snapshot modules if present. # [ALIFE-T031]"""
    snap_mgr = None
    try:
        from entities.instinct_parser import parse_creature_instincts
        engine.instinct_hook = parse_creature_instincts
    except ImportError:
        pass
    try:
        from entities.interaction import apply_virx_exposure, handle_eat_interaction
        engine.interaction_hook = handle_eat_interaction
        engine.maintenance_hooks.append(apply_virx_exposure)
    except ImportError:
        pass
    try:
        from entities.biosphere import seed_initial_flora, step_biosphere
        if engine.tick == 0 and not any(e.ext == "flor" for e in engine.cache.entities.values()):
            seed_initial_flora(engine, tick=0)
            engine.cache.pending_meta["ledger"] = engine._ledger_json()
            engine.db.flush_cache(engine.cache)
        engine.maintenance_hooks.append(step_biosphere)
    except ImportError:
        pass
    try:
        from entities.symbiosis import seed_initial_symbiosis, step_symbiosis
        if engine.tick == 0 and not any(e.ext in ("myco", "vent") for e in engine.cache.entities.values()):
            seed_initial_symbiosis(engine, tick=0)
            engine.cache.pending_meta["ledger"] = engine._ledger_json()
            engine.db.flush_cache(engine.cache)
        engine.maintenance_hooks.append(step_symbiosis)
    except ImportError:
        pass
    try:
        from core.autotuner import AutoTuner
        tuner = AutoTuner(
            base_tick_rate_ms=engine.settings.tick_rate_ms,
            base_food_spawn=engine.settings.ecology.food_spawn_per_biome,
            base_mutation_pct=engine.settings.physics.mutation_rate_pct,
        )
        engine.autotuner = tuner
        engine.maintenance_hooks.append(tuner.evaluate)
    except ImportError:
        pass
    try:
        from entities.genetics import handle_reproduction
        engine.reproduce_hook = handle_reproduction
    except ImportError:
        pass
    try:
        from entities.speciation import SpeciationTracker
        tracker = SpeciationTracker(engine.settings)
        engine.speciation_hook = tracker.evaluate_tick
    except ImportError:
        pass
    try:
        from core.homeostasis import HomeostasisGovernor
        if engine.settings.ecology.governor_enabled:
            engine.governor = HomeostasisGovernor()
    except ImportError:
        pass
    try:
        from core.snapshot_mgr import SnapshotManager
        snap_mgr = SnapshotManager(engine.settings)
        snap_mgr.cleanup_stale_temps()
        engine.snapshot_hook = lambda eng, t: snap_mgr.capture_async(eng.warden, eng.db, eng.cache, t)
    except ImportError:
        pass
    return snap_mgr


def _maybe_start_dashboard(args: argparse.Namespace, settings: Settings) -> subprocess.Popen[bytes] | None:
    if not args.with_dashboard:
        return None
    dash_script = Path(__file__).resolve().parent / "dashboard.py"
    if not dash_script.exists():
        print("[Main] dashboard.py not present yet; running headless.")
        return None
    cmd = [
        sys.executable,
        str(dash_script),
        "--db",
        str(settings.db_path),
        "--backup-dir",
        str(settings.backup_dir),
        "--host",
        settings.dashboard.host,
        "--port",
        str(settings.dashboard.port),
    ]
    proc = subprocess.Popen(cmd)
    if not args.no_browser:
        time.sleep(0.9)
        webbrowser.open(f"http://{settings.dashboard.host}:{settings.dashboard.port}")
    return proc


def run_universe(argv: list[str] | None = None) -> int:
    """Boot universe, execute ticks cleanly, and guarantee safe hibernation. # [ALIFE-T017]"""
    args = build_arg_parser().parse_args(argv)
    settings = load_settings(args.config, storage_mode_override=args.mode)

    if args.recover_zip:
        from core.snapshot_mgr import SnapshotManager
        SnapshotManager(settings).restore_from_zip(Path(args.recover_zip))
        args.recover = True
    elif getattr(args, "auto_recover", False) and settings.db_path.is_file():
        args.recover = True

    engine = SimulationEngine(settings, seed=args.seed, recover=args.recover)
    snap_mgr = _attach_phase2_plugins(engine)
    _install_signal_handlers(engine)
    dash_proc = _maybe_start_dashboard(args, settings)

    print(
        f"[A-Life] Mode={settings.storage_mode} (fallback={settings.fallback_used}) "
        f"| Tick={engine.tick} | Entities={len(engine.cache.entities)}"
    )
    ran = 0
    try:
        while not engine.shutdown_requested and not engine.hibernated:
            if args.ticks > 0 and ran >= args.ticks:
                break
            if engine.paused:
                engine._process_god_commands()
                if engine.cache.pending_meta:
                    engine.db.flush_cache(engine.cache)
                time.sleep(0.1)
                continue
            status = engine.step()
            ran += 1
            live_delay = getattr(engine, "live_tick_rate_ms", None)
            delay_ms = int(live_delay) if live_delay is not None else status.tick_delay_ms
            if not args.fast and delay_ms > 0:
                time.sleep((delay_ms / 1000.0) / max(1, engine.speed_multiplier))
    finally:
        engine.close()
        if snap_mgr is not None and hasattr(snap_mgr, "wait_all"):
            snap_mgr.wait_all()
        if dash_proc is not None and dash_proc.poll() is None:
            dash_proc.terminate()
            try:
                dash_proc.wait(timeout=5)
            except subprocess.TimeoutExpired:
                dash_proc.kill()
        print(f"[A-Life] Vu tru da ngu dong an toan tai Tick={engine.tick} (ran={ran}).")
    return 0


if __name__ == "__main__":
    raise SystemExit(run_universe())
