"""Comprehensive Phase 1 Unit Tests covering [ALIFE-T002] through [ALIFE-T017]. # [ALIFE-T020]"""

from __future__ import annotations

import builtins
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from core.config import load_settings, resolve_storage_mode
from core.engine import ActionIntent, SimulationEngine
from core.os_guardian import OSGuardian
from core.state_db import generate_cell_filename
from core.validator import ValidationError, sign_payload, validate_extension, verify_payload_bytes
from core.warden import CapacityDeniedError, SandboxViolation, TheWarden, WallDeniedError
from entities.base_matter import make_matter_record, tick_down_matter_ttl
from entities.creature import compute_dynamic_bmr, create_cell_record


class Phase1CoreTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_t_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_t002_config_ramdisk_fallback(self) -> None:
        mode, path, fb = resolve_storage_mode("ramdisk", "Z:\\MissingDrive\\Ecosystem", str(self.tmp / "ws"))
        self.assertEqual(mode, "local_sandbox")
        self.assertTrue(fb)
        self.assertTrue(str(path).endswith("ws"))
        s_mem = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "mem")
        self.assertEqual(s_mem.storage_mode, "memory_lab")

    def test_t003_validator_4char_and_sha256_whitespace(self) -> None:
        self.assertEqual(validate_extension(".food"), "food")
        self.assertEqual(validate_extension("virx"), "virx")
        for bad in (".FoOd", ".bat", ".vir", ".toolong", "12ab"):
            with self.assertRaises(ValidationError):
                validate_extension(bad)

        raw = sign_payload({"id": "C1", "energy": 100})
        ok, parsed = verify_payload_bytes(raw)
        self.assertTrue(ok)
        self.assertEqual(parsed["energy"], 100)
        # Single whitespace insertion must fail SHA-256 verification
        tampered = raw.replace(b'"energy":100', b'"energy": 100')
        ok_tamper, _ = verify_payload_bytes(tampered)
        self.assertFalse(ok_tamper)

    def test_t004_warden_traversal_depth_pathlen_and_buffer(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        warden = TheWarden(settings)
        with self.assertRaises(SandboxViolation):
            warden.resolve_folder("../outside")
        with self.assertRaises(SandboxViolation):
            warden.resolve_folder("L1_RUNG\\..\\evil")
        with self.assertRaises(SandboxViolation):
            warden.resolve_folder("L1_BAD$NAME")
        with self.assertRaises(WallDeniedError):
            warden.resolve_folder("L1_A\\L2_B\\L3_C\\L4_D\\L5_E\\L6_F")
        with self.assertRaises(WallDeniedError):
            warden.resolve_folder("A" * 240)

        warden.ensure_folder("L1_RUNG_01_P00")
        with self.assertRaises(CapacityDeniedError):
            warden.check_folder_entry("L1_RUNG_01_P00", 500, current_tick=1)
        warden.activate_survival_buffer("L1_RUNG_01_P00", current_tick=1)
        warden.check_folder_entry("L1_RUNG_01_P00", 999, current_tick=5)
        with self.assertRaises(CapacityDeniedError):
            warden.check_folder_entry("L1_RUNG_01_P00", 500, current_tick=11)

    def test_t005_t006_sqlite_readonly_and_unique_names(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=7)
        names = {generate_cell_filename(12, "C10", "C11", i) for i in range(5000)}
        self.assertEqual(len(names), 5000)

        ro = eng.db.open_readonly_connection()
        try:
            cnt = ro.execute("SELECT COUNT(*) FROM entities").fetchone()[0]
            self.assertGreater(cnt, 0)
            with self.assertRaises(Exception):
                ro.execute("DELETE FROM entities")
        finally:
            ro.close()
            eng.close()

    def test_t007_os_guardian_thresholds(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="ramdisk", workspace_override=self.tmp)
        g = OSGuardian(settings)
        ice, cap = g.evaluate_population(19000)
        self.assertTrue(ice)
        self.assertFalse(cap)
        self.assertEqual(g.current_bmr_multiplier(), 10)
        _, cap2 = g.evaluate_population(20000)
        self.assertTrue(cap2)

        _, _, warn, hib = g.check_disk_space(override_free_pct=4.2, override_free_mb=200, strict_pct_only=True)
        self.assertTrue(warn)
        self.assertTrue(hib)
        _, delay = g.govern_tick_delay_ms(cpu_override=92.0)
        self.assertEqual(delay, settings.cpu_throttle_tick_ms)

    def test_t008_t009_matter_ttl_and_dynamic_bmr(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=1)
        folder = next(iter(eng.cache.folders.values()))
        waste, _ = make_matter_record(eng.cache, folder, ext="dfhd", energy=0, tick=0, physics=settings.physics, rng=eng.rng)
        self.assertEqual(waste.is_inert, 1)
        self.assertGreaterEqual(waste.durability, 3000)
        before_dur = waste.durability
        tick_down_matter_ttl(waste, 100)
        self.assertEqual(waste.durability, before_dur - 100)

        low_dna = {"vision": 0, "max_ap": 1, "digest": [".food"], "efficiency_pct": 20, "brain": ["EAT"], "toxic_hash": ""}
        high_dna = {
            "vision": 3,
            "max_ap": 5,
            "digest": [".food", ".cell", ".dung"],
            "efficiency_pct": 80,
            "brain": ["EAT", "FOLLOW_PHEROMONE", "MOVE_SIDE", "REPRODUCE", "EMIT_PHEROMONE", "RANDOM_WALK"],
            "toxic_hash": "TOX99",
        }
        self.assertGreater(compute_dynamic_bmr(high_dna), compute_dynamic_bmr(low_dna))
        eng.close()

    def test_t010_phase1_zero_disk_io(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="local_sandbox", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=11)
        climate = eng.climate.update(1)
        with mock.patch.object(builtins, "open", side_effect=AssertionError("open called in Phase 1")), \
             mock.patch.object(eng.warden, "read_file", side_effect=AssertionError("read_file called in Phase 1")), \
             mock.patch.object(eng.warden, "write_file", side_effect=AssertionError("write_file called in Phase 1")):
            intents = eng.phase1_scan_plan(climate)
            self.assertGreater(len(intents), 0)
        eng.close()

    def test_t011_contention_no_duplication_and_anti_zombie(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=19)
        folder = next(iter(eng.cache.folders.values()))
        # Reset entities to controlled 2-predator + 1-food + 1-prey scenario
        eng.cache.entities.clear()
        eng.cache.folder_entities[folder.folder_id] = set()
        eng.ledger = eng.ledger.__class__()

        fast_dna = {"vision": 1, "max_ap": 4, "digest": [".food"], "efficiency_pct": 70, "brain": ["EAT"], "toxic_hash": ""}
        slow_dna = {"vision": 1, "max_ap": 1, "digest": [".food"], "efficiency_pct": 70, "brain": ["EAT"], "toxic_hash": ""}
        fast, _ = create_cell_record(eng.cache, folder, dna=fast_dna, energy=100, tick=1, physics=settings.physics, rng=eng.rng, queue_index=1)
        slow, _ = create_cell_record(eng.cache, folder, dna=slow_dna, energy=100, tick=1, physics=settings.physics, rng=eng.rng, queue_index=2)
        food, _ = make_matter_record(eng.cache, folder, ext="food", energy=100, tick=1, physics=settings.physics, rng=eng.rng)
        for rec in (fast, slow, food):
            eng.cache.upsert_entity(rec)
            eng.ledger.record_init(rec.energy)

        intents = [
            ActionIntent(op="EAT", src_id=slow.entity_id, dst_id=food.entity_id, ap_step=1, src_max_ap=1),
            ActionIntent(op="EAT", src_id=fast.entity_id, dst_id=food.entity_id, ap_step=1, src_max_ap=4),
        ]
        eng.phase2_resolve(intents)
        self.assertNotIn(food.entity_id, eng.cache.entities)
        self.assertGreater(fast.energy, 100)  # Fast creature won
        self.assertEqual(slow.energy, 99)     # Slow creature paid 1 AP, gained 0
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Anti-Zombie test: predator eats victim at step 1 -> victim's step 2 REPRODUCE must be cancelled
        pred_dna = {"vision": 1, "max_ap": 3, "digest": [".cell"], "efficiency_pct": 70, "brain": ["EAT"], "toxic_hash": ""}
        prey_dna = {"vision": 0, "max_ap": 1, "digest": [".food"], "efficiency_pct": 50, "brain": ["EAT", "REPRODUCE"], "toxic_hash": ""}
        pred, _ = create_cell_record(eng.cache, folder, dna=pred_dna, energy=150, tick=2, physics=settings.physics, rng=eng.rng, queue_index=3)
        prey, _ = create_cell_record(eng.cache, folder, dna=prey_dna, energy=150, tick=2, physics=settings.physics, rng=eng.rng, queue_index=4)
        eng.cache.upsert_entity(pred)
        eng.cache.upsert_entity(prey)
        eng.ledger.record_init(300)

        before_count = len([e for e in eng.cache.entities.values() if e.ext == "cell"])
        eng.phase2_resolve([
            ActionIntent(op="EAT", src_id=pred.entity_id, dst_id=prey.entity_id, ap_step=1, src_max_ap=3),
            ActionIntent(op="REPRODUCE", src_id=prey.entity_id, dst_id="", ap_step=2, src_max_ap=1),
        ])
        after_cells = [e for e in eng.cache.entities.values() if e.ext == "cell"]
        self.assertEqual(len(after_cells), before_count - 1)  # Prey died; NO zombie child created
        self.assertEqual(eng.run_energy_audit().delta, 0)
        eng.close()

    def test_t012_t013_t014_500ticks_energy_audit_and_cycles(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="local_sandbox", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=99)
        eng.run_ticks(500)
        eng.sync_dirty_cells_to_disk()
        audit = eng.run_energy_audit()
        self.assertEqual(audit.delta, 0)

        # Verify 100% disk <-> SQLite parity for all entities
        for ent in eng.cache.entities.values():
            self.assertTrue(eng.warden.file_exists(ent.rel_path, ent.filename))
        eng.close()

    def test_t015_biome_windows_permissionerror_safe_and_pruning(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp)
        eng = SimulationEngine(settings, seed=5)
        f = eng.biomes.create_folder(eng.cache, parent_id=None, biome="RUNG", pheromone=10)
        with mock.patch.object(eng.warden, "safe_rename_folder", return_value=False):
            decayed, renamed = eng.biomes.decay_and_sync_pheromones(eng.cache)
            self.assertGreater(decayed, 0)
            self.assertEqual(renamed, 0)  # Must not crash when OS locks directory
            self.assertEqual(f.pheromone, 9)
        removed = eng.biomes.prune_empty(eng.cache)
        self.assertIn(f.rel_path, removed)
        eng.close()

    def test_t016_t017_cli_run_and_recover(self) -> None:
        from main import run_universe
        ws = self.tmp / "cli_ws"
        settings_file = self.tmp / "settings_test.json"
        settings_file.write_text(
            Path("settings.json").read_text(encoding="utf-8").replace("./Ecosystem_Workspace", str(ws).replace("\\", "\\\\")),
            encoding="utf-8",
        )
        rc = run_universe(["--config", str(settings_file), "--mode", "local_sandbox", "--ticks", "60", "--fast"])
        self.assertEqual(rc, 0)
        rc2 = run_universe(["--config", str(settings_file), "--mode", "local_sandbox", "--ticks", "40", "--recover", "--fast"])
        self.assertEqual(rc2, 0)


if __name__ == "__main__":
    unittest.main()
