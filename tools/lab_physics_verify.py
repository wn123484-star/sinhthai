"""Lab 1: Phase 1 Physics, Integer Energy Conservation, Warden & Anti-Zombie Verification. # [ALIFE-T019]"""

from __future__ import annotations

import shutil
import sys
import tempfile
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from core.validator import verify_payload_bytes
from core.warden import SandboxViolation, WallDeniedError


def run_lab_physics(ticks: int = 1000) -> dict[str, object]:
    tmp = Path(tempfile.mkdtemp(prefix="alife_lab1_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="local_sandbox", workspace_override=tmp)
        engine = SimulationEngine(settings, seed=2026)

        t0 = time.perf_counter()
        warmup = min(50, ticks)
        engine.run_ticks(warmup, sleep_governed=False)
        engine.sync_dirty_cells_to_disk()
        cells_t50 = [e for e in engine.cache.entities.values() if e.ext == "cell" and not e.is_dead]
        sha_t50 = sum(1 for c in cells_t50 if verify_payload_bytes(engine.warden.read_file(c.rel_path, c.filename))[0])

        if ticks > warmup:
            engine.run_ticks(ticks - warmup, sleep_governed=False)
        elapsed_ms = (time.perf_counter() - t0) * 1000.0
        engine.sync_dirty_cells_to_disk()
        audit = engine.run_energy_audit()

        # Verify 100% SHA-256 integrity across all living .cell files on disk at end
        cells = [e for e in engine.cache.entities.values() if e.ext == "cell" and not e.is_dead]
        sha_ok = 0
        for cell in cells:
            raw = engine.warden.read_file(cell.rel_path, cell.filename)
            ok, _ = verify_payload_bytes(raw)
            if ok:
                sha_ok += 1

        # Verify Warden blocks traversal, L5 wall, and oversized path
        traversal_blocked = False
        try:
            engine.warden.resolve_folder("..\\Windows")
        except SandboxViolation:
            traversal_blocked = True

        wall_blocked = False
        try:
            engine.warden.resolve_folder("L1_A\\L2_B\\L3_C\\L4_D\\L5_E\\L6_F")
        except WallDeniedError:
            wall_blocked = True

        total_entities = len(engine.cache.entities)
        engine.close()

        avg_tick_ms = round(elapsed_ms / max(1, ticks), 3)
        passed = (
            audit.delta == 0
            and len(cells_t50) > 0
            and sha_t50 == len(cells_t50)
            and sha_ok == len(cells)
            and traversal_blocked
            and wall_blocked
        )
        return {
            "passed": passed,
            "ticks": ticks,
            "elapsed_ms": round(elapsed_ms, 2),
            "avg_tick_ms": avg_tick_ms,
            "energy_expected": audit.expected,
            "energy_actual": audit.actual,
            "energy_delta": audit.delta,
            "live_cells_t50": len(cells_t50),
            "sha_verified_t50": sha_t50,
            "live_cells": len(cells),
            "sha_verified": sha_ok,
            "total_entities": total_entities,
            "traversal_blocked": traversal_blocked,
            "wall_blocked": wall_blocked,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps
        cleanup_temp_path(tmp)
        sweep_stale_lab_temps()


if __name__ == "__main__":
    res = run_lab_physics(1000)
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} Lab1 Physics: {res}")
    raise SystemExit(0 if res["passed"] else 1)
