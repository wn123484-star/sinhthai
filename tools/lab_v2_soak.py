"""Lab v2 Soak Verification: 3,000-Tick Survival/Digging + GeneBank Reset + Inject + Telemetry + Recovery. # [ALIFE-V2-T041]"""

from __future__ import annotations

import argparse
import shutil
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import Settings, load_settings
from core.engine import SimulationEngine
from core.gene_bank import GeneBank
from core.state_db import enqueue_god_command
from main import _attach_phase2_plugins
from visualizer.queries import GodEyeQueries


def _count_ghosts(eng: SimulationEngine) -> int:
    ghosts = 0
    for f in eng.cache.folders.values():
        fset = eng.cache.folder_entities.get(f.folder_id, set())
        actual = sum(1 for eid in fset if eid in eng.cache.entities and eng.cache.entities[eid].folder_id == f.folder_id)
        ghosts += len(fset) - actual
    return ghosts


def _distill_two_species(eng: SimulationEngine, gb: GeneBank) -> list[dict[str, Any]]:
    live_samples: dict[str, dict[str, Any]] = {}
    for eid in eng.cache.live_cell_ids:
        ent = eng.cache.entities[eid]
        if ent.species_hash not in live_samples:
            live_samples[ent.species_hash] = {"dna": ent.get_dna(), "gen": ent.generation}
        if len(live_samples) >= 2:
            break
    if len(live_samples) < 2:
        live_samples["FALLBACK_B"] = {
            "dna": {"vision": 1, "max_ap": 2, "digest": [".dung", ".food"], "efficiency_pct": 70, "brain": ["EAT", "DIG", "REPRODUCE"], "toxic_hash": ""},
            "gen": 1,
        }
    return [
        gb.save_gene(item["dna"], custom_name=f"SoakLineage_{idx + 1}", source_tick=eng.tick, generation_depth=item["gen"])
        for idx, item in enumerate(live_samples.values())
    ]


def _run_parts_3_4(settings: Settings, eng: SimulationEngine, gb_id: str, snap_name: str, expected_tick: int) -> dict[str, Any]:
    target_fid = next(iter(eng.cache.folders))
    enqueue_god_command(settings.db_path, "INJECT_LINEAGE", {"gene_id": gb_id, "folder_id": target_fid, "count": 4})
    eng.run_ticks(500)
    delta_p3 = eng.run_energy_audit().delta

    q = GodEyeQueries(settings.db_path, backup_dir=settings.backup_dir)
    try:
        tele = q.get_telemetry()
        analytics = q.get_analytics()
    finally:
        q.close()

    enqueue_god_command(settings.db_path, "RECOVER_SNAPSHOT", {"zip_filename": snap_name})
    eng.step()
    rec_tick = eng.tick
    rec_cells = len(eng.cache.live_cell_ids)
    delta_p4 = eng.run_energy_audit().delta
    return {
        "delta_p3": delta_p3,
        "delta_p4": delta_p4,
        "engine_ram_mb": tele.get("engine_ram_mb", 0),
        "total_tick_ms": tele.get("total_tick_ms", -1),
        "health_score": analytics.get("health", {}).get("score", 0),
        "recovered_tick": rec_tick,
        "recovered_cells": rec_cells,
        "ok": rec_tick == expected_tick and rec_cells > 0 and tele.get("engine_ram_mb", 0) > 0 and analytics.get("health", {}).get("score", 0) > 0,
    }


def run_v2_soak(*, ticks: int = 3000) -> dict[str, object]:
    """Run full 4-part v2 biological, tunnel, GeneBank, telemetry & recovery soak test. # [ALIFE-V2-T041]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_v2_soak_"))
    try:
        t0 = time.perf_counter()
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp / "ws", backup_override=tmp / "bk")
        eng = SimulationEngine(settings, seed=42)
        _attach_phase2_plugins(eng)

        dig_success = 0
        for _ in range(ticks):
            fb = len(eng.cache.folders)
            eng.step()
            if len(eng.cache.folders) > fb:
                dig_success += len(eng.cache.folders) - fb

        live_3k = len(eng.cache.live_cell_ids)
        max_lvl = max((f.level for f in eng.cache.folders.values()), default=1)
        confirmed_sp = sum(1 for s in eng.cache.species.values() if s.get("is_confirmed"))
        ghosts_3k = _count_ghosts(eng)
        delta_p1 = eng.run_energy_audit().delta

        gb = GeneBank(settings.backup_dir / "gene_bank.sqlite3")
        saved = _distill_two_species(eng, gb)
        gb_ids = [g["gene_id"] for g in saved]
        allowed_hashes = {g["species_hash"] for g in saved}

        enqueue_god_command(settings.db_path, "RESET_UNIVERSE", {
            "auto_backup": True,
            "seed_mode": "gene_bank",
            "gene_ids": gb_ids,
            "seed_count": 12,
        })
        eng.step()
        snap_name = f"Ecosystem_Tick_{ticks}.zip"
        snap_ok = (settings.backup_dir / snap_name).is_file()
        reset_tick = eng.tick
        delta_p2 = eng.run_energy_audit().delta
        post_hashes = {eng.cache.entities[eid].species_hash for eid in eng.cache.live_cell_ids}
        gb_survived = len(gb.list_genes()) == len(saved)

        p34 = _run_parts_3_4(settings, eng, gb_ids[0], snap_name, ticks)
        gb.close()
        eng.close()
        elapsed_s = round(time.perf_counter() - t0, 2)

        passed = (
            live_3k > 0 and max_lvl >= 3 and dig_success > 0 and confirmed_sp >= 3 and ghosts_3k == 0
            and snap_ok and gb_survived and reset_tick == 0 and post_hashes.issubset(allowed_hashes)
            and bool(p34["ok"]) and delta_p1 == 0 and delta_p2 == 0 and p34["delta_p3"] == 0 and p34["delta_p4"] == 0
        )
        return {
            "passed": passed,
            "elapsed_s": elapsed_s,
            "ticks_soak": ticks,
            "live_cells_3k": live_3k,
            "max_level": max_lvl,
            "dig_success": dig_success,
            "confirmed_species": confirmed_sp,
            "ghosts_3k": ghosts_3k,
            "snap_created": snap_name if snap_ok else None,
            "reset_tick": reset_tick,
            "gb_survived": gb_survived,
            "engine_ram_mb": p34["engine_ram_mb"],
            "health_score": p34["health_score"],
            "recovered_tick": p34["recovered_tick"],
            "recovered_cells": p34["recovered_cells"],
            "deltas": [delta_p1, delta_p2, p34["delta_p3"], p34["delta_p4"]],
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path, sweep_stale_lab_temps
        cleanup_temp_path(tmp)
        sweep_stale_lab_temps()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Lab v2 Soak Test")
    parser.add_argument("--strict", action="store_true")
    parser.add_argument("--ticks", type=int, default=3000)
    args = parser.parse_args()
    res = run_v2_soak(ticks=args.ticks)
    tag = "PASS" if res["passed"] else "FAIL"
    print(f"{tag} LabV2 Soak: {res}")
    raise SystemExit(0 if res["passed"] or not args.strict else 1)
