"""Diagnostic lab for reproducing and quantifying the 3 real-world v1 bugs -> v2 fixes. # [ALIFE-V2-T003]"""

from __future__ import annotations

import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from main import _attach_phase2_plugins


def run_v2_diagnosis(*, ticks: int = 1500, seed: int = 42) -> dict[str, object]:
    """Run deterministic simulation and audit extinction, DIG activity, and ghost-ID folder sync. # [ALIFE-V2-T003]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_diag_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp)
        eng = SimulationEngine(settings, seed=seed)
        _attach_phase2_plugins(eng)

        extinct_tick: int | None = None
        dig_count = 0
        max_level = max((f.level for f in eng.cache.folders.values()), default=1)
        peak_cells = len(eng.cache.live_cell_ids)

        for t in range(1, ticks + 1):
            folders_before = len(eng.cache.folders)
            eng.step()
            if len(eng.cache.folders) > folders_before:
                dig_count += len(eng.cache.folders) - folders_before
            cur_max = max((f.level for f in eng.cache.folders.values()), default=1)
            max_level = max(max_level, cur_max)
            peak_cells = max(peak_cells, len(eng.cache.live_cell_ids))
            if len(eng.cache.live_cell_ids) == 0 and extinct_tick is None:
                extinct_tick = t
                break

        ghost_total = 0
        folder_audit: list[dict[str, object]] = []
        for f in eng.cache.folders.values():
            fset = eng.cache.folder_entities.get(f.folder_id, set())
            actual_cnt = sum(
                1 for eid in fset
                if eid in eng.cache.entities and eng.cache.entities[eid].folder_id == f.folder_id
            )
            ghosts = len(fset) - actual_cnt
            ghost_total += ghosts
            folder_audit.append({
                "rel_path": f.rel_path,
                "level": f.level,
                "reported_file_count": f.file_count,
                "actual_entities": actual_cnt,
                "ghost_ids": ghosts,
            })

        foods_left = sum(1 for e in eng.cache.entities.values() if e.ext == "food")
        audit = eng.run_energy_audit()
        eng.close()
        return {
            "seed": seed,
            "ticks_target": ticks,
            "final_tick": eng.tick,
            "extinct_tick": extinct_tick,
            "live_cells": len(eng.cache.live_cell_ids),
            "peak_cells": peak_cells,
            "foods_left": foods_left,
            "dig_count": dig_count,
            "max_level": max_level,
            "ghost_ids_total": ghost_total,
            "energy_delta": audit.delta,
            "folder_audit": folder_audit,
        }
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    report = run_v2_diagnosis()
    summary = {k: v for k, v in report.items() if k != "folder_audit"}
    print("V2_DIAGNOSE:", summary)
    for item in report["folder_audit"]:  # type: ignore[attr-defined]
        if item["ghost_ids"] or item["actual_entities"] != item["reported_file_count"]:
            print("  DESYNC:", item)
