"""Phase 1 v2 Unit & Integration Tests ([ALIFE-V2-T006..T018])."""

from __future__ import annotations

import shutil
import tempfile
import unittest
from pathlib import Path

from core.config import load_settings
from core.engine import SimulationEngine
from core.gene_bank import GeneBank
from core.state_db import enqueue_god_command
from entities.base_matter import make_matter_record
from main import _attach_phase2_plugins
from visualizer.queries import GodEyeQueries


class V2Phase1Tests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = Path(tempfile.mkdtemp(prefix="alife_v2p1_"))

    def tearDown(self) -> None:
        shutil.rmtree(self.tmp, ignore_errors=True)

    def test_v2_t006_t008_zero_ghosts_2000_ticks_survival_and_digging(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "ws", backup_override=self.tmp / "bk")
        eng = SimulationEngine(settings, seed=42)
        _attach_phase2_plugins(eng)
        eng.run_ticks(2000)

        # No premature extinction
        self.assertGreater(len(eng.cache.live_cell_ids), 0)
        self.assertEqual(eng.run_energy_audit().delta, 0)

        # Zero ghost IDs across all folders
        for f in eng.cache.folders.values():
            fset = eng.cache.folder_entities.get(f.folder_id, set())
            actual = sum(
                1 for eid in fset
                if eid in eng.cache.entities and eng.cache.entities[eid].folder_id == f.folder_id
            )
            self.assertEqual(f.file_count, actual)
            self.assertEqual(len(fset), actual)

        # Real cave digging >= L3
        max_lvl = max(f.level for f in eng.cache.folders.values())
        self.assertGreaterEqual(max_lvl, 3)

        # Extinction forensics check on manual wipe scenario
        for eid in list(eng.cache.live_cell_ids):
            ent = eng.cache.entities[eid]
            eng.ledger.record_decay_evap(ent.energy)
            eng.cache.remove_entity(eid)
        eng.step()
        events = GodEyeQueries(settings.db_path, backup_dir=settings.backup_dir).get_events(category="EXTINCTION")
        self.assertGreaterEqual(len(events), 1)
        eng.close()

    def test_v2_t009_fair_folder_query_no_empty_nonempty_caves(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "wsq", backup_override=self.tmp / "bkq")
        eng = SimulationEngine(settings, seed=17)
        folders = list(eng.cache.folders.values())
        dense = folders[0]
        sparse = folders[-1]
        # Wipe sparse down to 2 items and bloat dense to 420 items
        for eid in list(eng.cache.folder_entities.get(sparse.folder_id, ())):
            ent = eng.cache.remove_entity(eid)
            if ent and (ent.energy + ent.trapped_energy) > 0:
                eng.ledger.record_decay_evap(ent.energy + ent.trapped_energy)
        for _ in range(2):
            m, _ = make_matter_record(eng.cache, sparse, ext="food", energy=50, tick=1, physics=settings.physics, rng=eng.rng)
            eng.cache.upsert_entity(m)
            eng.ledger.record_spawn(50)
        for _ in range(380):
            m, _ = make_matter_record(eng.cache, dense, ext="food", energy=50, tick=1, physics=settings.physics, rng=eng.rng)
            eng.cache.upsert_entity(m)
            eng.ledger.record_spawn(50)
        eng.db.flush_cache(eng.cache)

        q = GodEyeQueries(settings.db_path, backup_dir=settings.backup_dir)
        import json
        frame = json.loads(q.get_universe_frame_json(entity_limit=200))
        represented = {row[2] for row in frame["entities"]}
        self.assertIn(sparse.folder_id, represented)
        self.assertIn("recent_fx", frame)
        self.assertIn("extinction_alert", frame)
        q.close()
        eng.close()

    def test_v2_t010_t013_gene_bank_reset_inject_reseed_recover_delta_zero(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "ws_gb", backup_override=self.tmp / "bk_gb")
        eng = SimulationEngine(settings, seed=21)
        _attach_phase2_plugins(eng)
        eng.run_ticks(30)

        gb = GeneBank(settings.backup_dir / "gene_bank.sqlite3")
        dna1 = {"vision": 2, "max_ap": 2, "digest": [".food"], "efficiency_pct": 75, "brain": ["EAT", "DIG", "REPRODUCE"], "toxic_hash": ""}
        dna2 = {"vision": 1, "max_ap": 2, "digest": [".dung", ".food"], "efficiency_pct": 70, "brain": ["EAT", "RANDOM_WALK", "REPRODUCE"], "toxic_hash": "TOX_V2"}
        g1 = gb.save_gene(dna1, custom_name="Tien Phong Dao Hang", source_tick=30, is_favorite=True)
        g2 = gb.save_gene(dna2, custom_name="Ve Sinh Doc To", source_tick=30)
        exported = gb.export_gene_json(g1["gene_id"])
        self.assertIsNotNone(exported)
        gb.toggle_favorite(g2["gene_id"], True)
        self.assertEqual(len(gb.list_genes()), 2)

        # 1. Reset with auto_backup + GeneBank seeding
        enqueue_god_command(settings.db_path, "RESET_UNIVERSE", {
            "auto_backup": True,
            "seed_mode": "gene_bank",
            "gene_ids": [g1["gene_id"], g2["gene_id"]],
            "seed_count": 12,
        })
        eng.step()
        self.assertEqual(eng.tick, 0)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        snap_path = settings.backup_dir / "Ecosystem_Tick_30.zip"
        self.assertTrue(snap_path.is_file())
        live_hashes = {eng.cache.entities[eid].species_hash for eid in eng.cache.live_cell_ids}
        self.assertTrue(live_hashes.issubset({g1["species_hash"], g2["species_hash"]}))
        self.assertEqual(len(gb.list_genes()), 2)  # Survived RESET_UNIVERSE

        # 2. Inject Lineage + Update Live Settings + Reseed
        first_fid = next(iter(eng.cache.folders))
        enqueue_god_command(settings.db_path, "INJECT_LINEAGE", {"gene_id": g1["gene_id"], "folder_id": first_fid, "count": 3})
        enqueue_god_command(settings.db_path, "UPDATE_LIVE_SETTINGS", {"tick_rate_ms": 20, "mutation_rate_pct": 5, "food_spawn_per_biome": 4})
        enqueue_god_command(settings.db_path, "RESEED_GENESIS", {"gene_ids": [g2["gene_id"]], "count": 4})
        eng.run_ticks(15)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        self.assertEqual(eng.live_tick_rate_ms, 20)

        # 3. Hot Snapshot Recovery back to Tick 30
        enqueue_god_command(settings.db_path, "RECOVER_SNAPSHOT", {"zip_filename": "Ecosystem_Tick_30.zip"})
        eng.step()
        self.assertEqual(eng.tick, 30)
        self.assertEqual(eng.run_energy_audit().delta, 0)
        gb.close()
        eng.close()

    def test_v2_t014_t017_analytics_and_real_telemetry(self) -> None:
        settings = load_settings("settings.json", storage_mode_override="memory_lab", workspace_override=self.tmp / "ws_t", backup_override=self.tmp / "bk_t")
        eng = SimulationEngine(settings, seed=88)
        _attach_phase2_plugins(eng)
        eng.run_ticks(120)

        q = GodEyeQueries(settings.db_path, backup_dir=settings.backup_dir)
        analytics = q.get_analytics()
        for key in ("shannon", "trophic_pyramid", "dna_complexity", "vital_rates_100t", "depth_and_caves", "waste_and_wasteland", "top_brains", "health", "energy_audit"):
            self.assertIn(key, analytics)
        self.assertEqual(analytics["energy_audit"]["delta"], 0)
        self.assertGreater(analytics["health"]["score"], 0)
        self.assertGreater(len(analytics["top_brains"]), 0)

        tele = q.get_telemetry(ws_kbps=12.5)
        self.assertGreater(tele["engine_ram_mb"], 0)
        self.assertGreater(tele["dashboard_ram_mb"], 0)
        self.assertGreaterEqual(tele["system_cpu_pct"], 0)
        self.assertGreaterEqual(tele["phase1_ms"], 0)
        self.assertGreaterEqual(tele["phase2_ms"], 0)
        self.assertGreaterEqual(tele["phase3_ms"], 0)
        self.assertEqual(tele["ws_kbps"], 12.5)
        q.close()
        eng.close()


if __name__ == "__main__":
    unittest.main()
