"""Lab 3: Catastrophe Stress Suite (Ice Age 19k, SHA Tamper, Buffer, Wasteland, Recovery). # [ALIFE-T033]"""

from __future__ import annotations

import json
import shutil
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from core.config import load_settings
from core.engine import SimulationEngine
from core.snapshot_mgr import SnapshotManager
from entities.base_matter import make_matter_record
from entities.creature import create_cell_record
from tools.lab_evolution_sim import attach_phase2


def test_ice_age_19k_surge() -> dict[str, object]:
    """Pump population past 19,000 files -> Ice Age triggers BMR x10 -> recovers <= 20,000. # [ALIFE-T033]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_l3_ice_"))
    try:
        settings = load_settings(ROOT / "settings.json", storage_mode_override="memory_lab", workspace_override=tmp)
        eng = SimulationEngine(settings, seed=301)
        attach_phase2(eng)

        # Create 45 folders (cap 500 each = 22,500 space) so 19,000+ entities fit cleanly
        folders = list(eng.cache.folders.values())
        while len(folders) < 45:
            parent = eng.rng.choice([f for f in folders if f.level < 4])
            folders.append(eng.biomes.create_folder(eng.cache, parent_id=parent.folder_id, biome=parent.biome))

        # Seed dense fertile herbivores + food up to ~19,200 files
        fast_breed_dna = {
            "vision": 1,
            "max_ap": 2,
            "digest": [".food"],
            "efficiency_pct": 70,
            "brain": ["EAT", "REPRODUCE", "RANDOM_WALK"],
            "toxic_hash": "",
        }
        q = 0
        for idx, fld in enumerate(folders):
            for _ in range(260):
                if len(eng.cache.entities) >= 19250:
                    break
                rec, raw = make_matter_record(eng.cache, fld, ext="food", energy=120, tick=0, physics=settings.physics, rng=eng.rng)
                eng.warden.write_file(fld.rel_path, rec.filename, raw, enforce_capacity=False)
                eng.cache.upsert_entity(rec)
                eng.ledger.record_init(rec.energy)
            for _ in range(180):
                if len(eng.cache.entities) >= 19250:
                    break
                q += 1
                cell, raw_c = create_cell_record(eng.cache, fld, dna=fast_breed_dna, energy=180, tick=0, physics=settings.physics, rng=eng.rng, queue_index=q)
                eng.warden.write_file(fld.rel_path, cell.filename, raw_c, enforce_capacity=False)
                eng.cache.upsert_entity(cell)
                eng.ledger.record_init(cell.energy)

        peak_files = len(eng.cache.entities)
        ice_triggered = False
        ice_recovered = False

        # Step through Ice Age + natural die-off & TTL expiration
        for step_i in range(450):
            st = eng.step()
            peak_files = max(peak_files, st.total_files)
            if st.ice_age_active:
                ice_triggered = True
            if ice_triggered and not st.ice_age_active and len(eng.cache.entities) < settings.ice_age_recover_files:
                ice_recovered = True
                break
            # Accelerate food TTL expiration check after die-off to release disk space cleanly
            if step_i == 220:
                eng._expire_short_ttl(("food", "dung", "virx"))

        if not ice_recovered:
            eng._expire_short_ttl(("food", "dung", "virx"))
            st = eng.step()
            ice_recovered = not st.ice_age_active

        audit = eng.run_energy_audit()
        end_files = len(eng.cache.entities)
        eng.close()
        return {
            "passed": ice_triggered and ice_recovered and peak_files <= settings.max_files and audit.delta == 0,
            "peak_files": peak_files,
            "end_files": end_files,
            "ice_age_triggered": ice_triggered,
            "ice_age_recovered": ice_recovered,
            "energy_delta": audit.delta,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path
        cleanup_temp_path(tmp)


def test_sha256_tamper_10_cells() -> dict[str, object]:
    """Corrupt 1 byte (space) in 10 physical .cell files -> 10/10 detected and decayed to .dung. # [ALIFE-T034]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_l3_tamper_"))
    try:
        raw_cfg = json.loads((ROOT / "settings.json").read_text(encoding="utf-8"))
        raw_cfg["maintenance"]["tamper_sample_pct"] = 100
        cfg_file = tmp / "settings.json"
        cfg_file.write_text(json.dumps(raw_cfg), encoding="utf-8")

        settings = load_settings(cfg_file, storage_mode_override="local_sandbox", workspace_override=tmp / "ws")
        eng = SimulationEngine(settings, seed=302)
        attach_phase2(eng)
        eng.run_ticks(5)
        eng.sync_dirty_cells_to_disk()

        cells = [e for e in eng.cache.entities.values() if e.ext == "cell" and not e.is_dead][:10]
        for cell in cells:
            _, _, path = eng.warden.resolve_file(cell.rel_path, cell.filename)
            raw = path.read_bytes()
            path.write_bytes(raw + b" ")  # Single trailing space tamper!

        decayed = eng._run_tamper_audit_5pct()
        audit = eng.run_energy_audit()
        still_alive = sum(1 for c in cells if c.entity_id in eng.cache.entities)
        eng.close()
        return {
            "passed": decayed == len(cells) and len(cells) == 10 and still_alive == 0 and audit.delta == 0,
            "targeted": len(cells),
            "decayed_to_dung": decayed,
            "remaining_tampered_cells": still_alive,
            "energy_delta": audit.delta,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path
        cleanup_temp_path(tmp)


def test_buffer_wasteland_and_recovery() -> dict[str, object]:
    """Verify 500->1000 10-tick buffer, Wasteland 500 .dfhd unlock, and Sudden Death Recovery. # [ALIFE-T035]"""
    tmp = Path(tempfile.mkdtemp(prefix="alife_l3_res_"))
    try:
        ws = tmp / "ws"
        bk = tmp / "bk"
        settings = load_settings(ROOT / "settings.json", storage_mode_override="local_sandbox", workspace_override=ws, backup_override=bk)
        eng = SimulationEngine(settings, seed=303)
        attach_phase2(eng)

        # 1. Survival Buffer: parent has 300 files, child has 450 files -> collapse -> 750 fits in 1000 for 10 ticks
        parent = next(f for f in eng.cache.folders.values() if f.level == 1)
        child = next(f for f in eng.cache.folders.values() if f.parent_id == parent.folder_id)
        for target, count in ((parent, 280), (child, 420)):
            for _ in range(count):
                w, raw = make_matter_record(eng.cache, target, ext="dfhd", energy=0, tick=eng.tick, physics=settings.physics, rng=eng.rng)
                eng.warden.write_file(target.rel_path, w.filename, raw, enforce_capacity=False)
                eng.cache.upsert_entity(w)

        moved = eng.biomes.collapse_folder(eng.cache, child.folder_id, eng.tick)
        cap_during = eng.warden.get_effective_capacity(parent.rel_path, eng.tick + 5)
        cap_after = eng.warden.get_effective_capacity(parent.rel_path, eng.tick + 11)
        buffer_ok = moved >= 400 and cap_during == 1000 and cap_after == 500

        # 2. Wasteland: 500 .dfhd folder unlocked by mutant pioneer
        dead_f = eng.biomes.create_folder(eng.cache, parent_id=None, biome="SAMAC")
        for _ in range(500):
            w, raw = make_matter_record(eng.cache, dead_f, ext="dfhd", energy=0, tick=eng.tick, physics=settings.physics, rng=eng.rng)
            eng.warden.write_file(dead_f.rel_path, w.filename, raw, enforce_capacity=False)
            eng.cache.upsert_entity(w)
        pioneer_dna = {"vision": 0, "max_ap": 3, "digest": [".dfhd"], "efficiency_pct": 50, "brain": ["EAT", "EAT", "EAT"], "toxic_hash": ""}
        pioneer, raw_p = create_cell_record(eng.cache, dead_f, dna=pioneer_dna, energy=250, tick=eng.tick, physics=settings.physics, rng=eng.rng)
        eng.warden.write_file(dead_f.rel_path, pioneer.filename, raw_p, current_tick=eng.tick, folder_count=dead_f.file_count, is_pioneer_scavenger=True)
        eng.cache.upsert_entity(pioneer)
        eng.ledger.record_init(pioneer.energy)
        eng.run_ticks(3)
        dfhd_left = sum(
            1 for eid in eng.cache.folder_entities.get(dead_f.folder_id, ())
            if eid in eng.cache.entities and eng.cache.entities[eid].ext == "dfhd"
        )
        cells_inside = sum(
            1 for eid in eng.cache.folder_entities.get(dead_f.folder_id, ())
            if eid in eng.cache.entities and eng.cache.entities[eid].ext == "cell"
        )
        wasteland_unlocked = dfhd_left < 500 and (dead_f.file_count < 500 or cells_inside > 1)

        # 3. Sudden Death Recovery
        eng.sync_dirty_cells_to_disk()
        snap_mgr = SnapshotManager(settings)
        zip_path = snap_mgr.capture_async(eng.warden, eng.db, eng.cache, eng.tick, block=True)
        snap_tick = eng.tick
        snap_count = len(eng.cache.entities)
        eng.close()

        shutil.rmtree(ws, ignore_errors=True)
        snap_mgr.restore_from_zip(Path(zip_path))
        eng2 = SimulationEngine(settings, seed=303, recover=True)
        attach_phase2(eng2)
        eng2.run_ticks(15)
        audit = eng2.run_energy_audit()
        recovery_ok = eng2.tick == snap_tick + 15 and audit.delta == 0
        eng2.close()

        return {
            "passed": buffer_ok and wasteland_unlocked and recovery_ok,
            "buffer_moved": moved,
            "cap_during": cap_during,
            "cap_after": cap_after,
            "wasteland_end_files": dead_f.file_count,
            "snap_tick": snap_tick,
            "snap_entities": snap_count,
            "recovered_tick": snap_tick + 15,
            "energy_delta": audit.delta,
        }
    finally:
        from tools.cleanup_lab import cleanup_temp_path
        cleanup_temp_path(tmp)


def run_all_catastrophe_labs() -> dict[str, object]:
    from tools.cleanup_lab import sweep_stale_lab_temps
    ice = test_ice_age_19k_surge()
    tamper = test_sha256_tamper_10_cells()
    resilience = test_buffer_wasteland_and_recovery()
    sweep_stale_lab_temps()
    passed = bool(ice["passed"] and tamper["passed"] and resilience["passed"])
    return {"passed": passed, "ice_age": ice, "sha_tamper": tamper, "resilience": resilience}


if __name__ == "__main__":
    summary = run_all_catastrophe_labs()
    tag = "PASS" if summary["passed"] else "FAIL"
    print(f"{tag} Lab3 Catastrophe: {summary}")
    raise SystemExit(0 if summary["passed"] else 1)
