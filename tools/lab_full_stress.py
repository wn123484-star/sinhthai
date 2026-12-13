"""Lab 4b: 10,000-Tick Parallel Soak Test (Engine + GodEye RO + Snapshot + Energy Audit). # [ALIFE-T055]"""

from __future__ import annotations

import shutil
import sys
import tempfile
import threading
import time
import tracemalloc
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from core.snapshot_mgr import SnapshotManager
from tools.lab_evolution_sim import attach_phase2
from visualizer.queries import GodEyeQueries


def run_full_10k_stress(ticks: int = 10000) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_l4b_"))
    bk = tmp / "backups"
    ws = tmp / "ws"
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=ws, backup_override=bk)
        eng = SimulationEngine(settings, seed=909)
        attach_phase2(eng)
        snap_mgr = SnapshotManager(settings)
        eng.snapshot_hook = lambda e, t: snap_mgr.capture_async(e.warden, e.db, e.cache, t)

        ro_errors: list[str] = []
        ro_reads = 0
        stop_evt = threading.Event()

        def observer_loop() -> None:
            nonlocal ro_reads
            q = GodEyeQueries(settings.db_path)
            try:
                while not stop_evt.is_set():
                    try:
                        q.get_universe_frame(entity_limit=2500)
                        q.get_state_summary()
                        ro_reads += 1
                    except Exception as exc:
                        ro_errors.append(str(exc))
                    time.sleep(0.015)
            finally:
                q.close()

        obs_thread = threading.Thread(target=observer_loop, daemon=True)
        obs_thread.start()

        tracemalloc.start()
        t0 = time.perf_counter()
        peak_files = 0
        try:
            for _ in range(ticks):
                st = eng.step()
                peak_files = max(peak_files, st.total_files)
        finally:
            stop_evt.set()
            obs_thread.join(timeout=5)
            snap_mgr.wait_all(timeout=30)

        elapsed_s = round(time.perf_counter() - t0, 2)
        _, peak_mem_bytes = tracemalloc.get_traced_memory()
        tracemalloc.stop()

        audit = eng.run_energy_audit()
        snapshots = sorted(p.name for p in bk.glob("Ecosystem_Tick_*.zip"))
        eng.close()

        passed = (
            audit.delta == 0
            and len(ro_errors) == 0
            and ro_reads > 10
            and peak_files <= settings.max_files
            and len(snapshots) >= 2
        )
        return {
            "passed": passed,
            "ticks": ticks,
            "elapsed_s": elapsed_s,
            "avg_tick_ms": round((elapsed_s * 1000.0) / max(1, ticks), 3),
            "peak_files": peak_files,
            "ro_reads": ro_reads,
            "ro_errors": ro_errors,
            "snapshots": snapshots,
            "peak_py_mem_mb": round(peak_mem_bytes / (1024 * 1024), 2),
            "energy_delta": audit.delta,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps
        cleanup_temp_path(tmp)
        sweep_stale_lab_temps()


if __name__ == "__main__":
    res = run_full_10k_stress(10000)
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab4b 10k Stress: {res}")
    raise SystemExit(0 if res["passed"] else 1)
